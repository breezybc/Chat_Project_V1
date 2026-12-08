import copy
from contextlib import contextmanager

import character_arcs
import context_budget
import intimacy
import perception

from agency import Agency, stance
from echo_guard import ECHO_WINDOW, OWN_ECHO_MESSAGES, dialogue_sentences, find_echoes, remove_sentences
from motif_guard import RECENT_MESSAGES, overused_words
from secret_guard import SECRET_WINDOW, find_leaks, find_narrated_leaks, guarded
from length_profiles import LENGTH_MODES, LENGTH_PROFILES, build_profile
from llm_client import (
    CHARACTER_THINKING, INTIMATE_MODEL, generate_memory_response, generate_outcome_response,
    generate_relationship_response, generate_response,
)
from memory import Memory
from prompts import (
    build_character_system_prompt,
    build_narrator_system_prompt,
    build_turn_prompt,
)
from relationships import Relationships
from reply_cleanup import (
    drop_bare_tags,
    find_user_control,
    keep_voice,
    parse_segments,
    remove_narration,
    repair_segments,
    tidy_dialogue,
    trim_segments,
)
import walk_ons
from scene_manager import SceneManager
from story_pack import (
    NARRATOR_NAME, find_supporting, mentioned_supporting, select_example,
    story_settings, supporting_names,
)
from text_utils import time_skip_days
from third_person import second_person, third_person
from turn_router import TurnRouter, END_INTERACTION


MAX_RESPONSES_PER_BATCH = 3

# After this many consecutive low-intensity AI messages, the router and the
# characters are nudged to move the story forward.
MOMENTUM_THRESHOLD = 6

# Spoken sentences the narrator may give a supporting character it speaks for.
VOICED_SENTENCES = 2
# A walk-on who spoke within this many messages can be talked to again
# without being named ("the defender from earlier").
RECENT_WALK_ON_MESSAGES = 12


def _clip(text, limit=240):
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


class Conversation:
    """The story engine for one thread, backed by the database.

    The engine never prints. Everything a front end should show is reported
    through `on_event(event)`, where `event` is a dict with a "type" key:

    - "message":      {"speaker", "segments", "message_type", "turn", "voice",
                      "perception", "view", "pov"}: "perception" is who perceived
                      it (perception.py), "view" how the user character
                      perceived it ({"speaker", "segments"}, or None when they
                      didn't), and "pov" whether to show the view instead of the
                      message (the thread's /pov setting, off in a cut-away)
    - "perception":   {"speaker", "record"} how the user's own message reached
                      people, once the router's reading has settled it (for /debug)
    - "route":        {"speaker", "reason", "intensity", "focus"} (router's pick; for debugging)
    - "batch_status": {"turn", "tier", "focus", "source", "thinking", "location"}
                      ("location" is set for an off-screen scene)
    - "end":          {"reason"}  the router chose to stop
    - "limit":        {"count", "tier"}  the batch hit its speaker limit
    - "notice":       {"text"}  anything else worth telling the user
    - "echo":         {"speaker", "lines", "sources", "action"} a reply repeated
                      earlier lines; "action" is "retried" (regenerated) or
                      "removed" (the retry repeated too, so the lines were cut)
    - "control":      {"speaker", "lines", "action"} a reply's narration decided
                      the user character's reactions; same actions as "echo"
    - "secret":       {"speaker", "lines", "facts", "unaware", "action"} a reply
                      said a private fact out loud in front of people who
                      don't know it (secret_guard.py); same actions as "echo"
    - "relationships": {"events", "changes"} what happened between people in a
                      batch, and the relationship changes it made (relationships.py)
    - "memory":       {"added", "resolved", "shared", "summary"} memories written
                      at a scene's end (memory.py): new notes, promises kept or
                      broken, who was told what, and a chapter summary if one
                      was made
    - "example":      {"speaker", "name"} the style example chosen for a
                      character's turn (story_pack.select_example; for debugging)
    - "cleanup":      {"speaker", "narration", "removed", "first_person"}
                      unmarked narration was separated from speech
                      ("narration" is a count), lines given to other
                      characters were dropped, or narration beats written as
                      "I" were rewritten in the third person (a count)
    - "milestone":    {"reason"} a natural break (a time skip, a chapter
                      summary): a good moment to review how the characters
                      have changed (/evolve). Only offered; nothing changes
    - "decision":     {"routine", "decisions", "softened", "withdrawn"} the
                      decision check's result for a user message (for debugging;
                      "decisions" lists {"id", "summary", "significance",
                      "positions": {name: {"stance", "level", "concern"}}})

    Each public action runs in one database transaction. If anything fails,
    including Ctrl+C, the database rolls back and the in-memory state is
    reloaded, so a half-finished turn is never kept.
    """

    def __init__(self, store, thread_id, on_event=None):
        self.store = store
        self.thread_id = thread_id
        self.on_event = on_event

        thread = store.get_thread(thread_id)
        if thread is None:
            raise KeyError(f"No thread with id {thread_id}.")
        self.thread_title = thread["title"]
        story = store.load_story(thread["story_id"])
        story["settings"] = story_settings(story["settings"])
        self.story = story
        # The AI characters as they are in this playthrough: their cards plus
        # how they've developed here (character_arcs.py). The cards as
        # written stay in `card_profiles`. Everything below shares these
        # dicts, which _apply_arcs updates in place.
        self.characters = story["characters"]
        self.card_profiles = {profile["name"]: copy.deepcopy(profile) for profile in self.characters}
        self.character_names = [profile["name"] for profile in self.characters]
        self.arc_warnings = []
        self.user_character = story["user_character"]

        settings = thread["settings"]
        self.thinking = bool(settings.get("thinking", CHARACTER_THINKING))
        self.length_mode = settings.get("length_mode", "auto")
        if self.length_mode not in LENGTH_MODES:
            self.length_mode = "auto"
        # None means "follow the story's setting".
        self._narrator_override = settings.get("narrator")
        # Offer a character review at milestones, and how many messages the
        # story had at the last review (so the offer doesn't come too often).
        self.milestones = bool(settings.get("milestones", True))
        self.last_review = int(settings.get("last_review", 0))
        # Show the player what the user character perceives (perception.py).
        self.pov = bool(settings.get("pov", True))

        self.turn_router = TurnRouter(self.characters)
        self.scene_manager = SceneManager(
            self.character_names,
            self.user_character["name"],
            pronouns={person["name"]: person.get("pronouns", "")
                      for person in [*self.characters, self.user_character]},
            places=story["settings"].get("places"),
        )
        self.agency = Agency(story["characters"], self.user_character)
        relationship_settings = story["settings"]["relationships"]
        self.relationships = Relationships(
            story["characters"], self.user_character, relationship_settings["pace"],
            private_facts=story["settings"]["plot"]["fixed_facts"],
        )
        self.track_relationships = bool(relationship_settings["track"])
        if self.track_relationships:
            # Agency reads live trust, and weighs arguments by respect.
            self.agency.trust_lookup = lambda name, other: self.relationships.band(name, other, "trust")
            self.agency.respect_lookup = lambda name, other: self.relationships.band(name, other, "respect")
        self.remember = bool(story["settings"]["memory"])
        self.memory = Memory(
            store, thread_id, story["characters"], self.user_character,
            supporting_names(story["settings"]),
            private_facts=story["settings"]["plot"]["fixed_facts"],
        )
        self._reload()

    # ----- state ------------------------------------------------------------

    def _reload(self):
        """Rebuild in-memory history and scene state from the database."""
        self.history = self.store.load_messages(self.thread_id)
        self._restore_scene_from_history()

    def _restore_scene_from_history(self):
        """Scene and decision state as they stood after the latest message."""
        self._apply_arcs()
        if self.history:
            self.scene_manager.restore(self.history[-1]["scene_state"])
            self.agency.restore(self.history[-1].get("agency_state"))
            # Threads from before relationship tracking start from the cards.
            self.relationships.restore(self.history[-1].get("relationship_state"))
        else:
            self.scene_manager.reset()
            self.agency.reset()
            self.relationships.reset()
        self.memory.restore(self.history)

    def _apply_arcs(self):
        """Put this playthrough's character development on top of the cards.
        The profile dicts are updated in place, so the router, agency and
        relationships see the same version."""
        arcs = self.store.load_arcs(self.thread_id)
        self.arc_warnings = []
        for profile in self.characters:
            name = profile["name"]
            changes = arcs.get(name, {}).get("changes") or []
            evolved, warnings = character_arcs.evolve_profile(self.card_profiles[name], changes)
            self.arc_warnings += [f"{name}: {warning}" for warning in warnings]
            profile.clear()
            profile.update(evolved)
        self.turn_router.goals = {
            profile["name"]: list(profile.get("goals") or []) for profile in self.characters
        }

    # ----- character development (character_arcs.py) -------------------------

    def card_profile(self, name):
        """`name` as the card describes them, before this playthrough."""
        return self.card_profiles[name]

    def profile(self, name):
        """`name` as they are now, in this playthrough."""
        return next(profile for profile in self.characters if profile["name"] == name)

    def arc_changes(self, name):
        return self.store.load_arcs(self.thread_id).get(name, {}).get("changes") or []

    def remembered(self, name):
        """What `name` remembers, for /evolve (empty if memory is off)."""
        if not self.remember:
            return []
        return character_arcs.remembered_lines(self.store.load_memories(self.thread_id), name)

    def accept_arc_changes(self, name, accepted):
        """Make accepted /evolve changes part of `name` in this playthrough,
        from the next message on. They hang off the newest message, so undo
        takes them back with it. Returns the character's new change list."""
        if not self.history:
            raise ValueError("There is no story yet for a character to change in.")
        with self._atomic():
            changes = character_arcs.add_changes(
                self.card_profiles[name], self.arc_changes(name), accepted)
            self.store.save_arc(self.thread_id, name, changes, self.history[-1]["id"])
            self._apply_arcs()
        return changes

    @property
    def messages_since_review(self):
        return max(0, len(self.history) - self.last_review)

    def mark_reviewed(self):
        self.last_review = len(self.history)
        self._save_settings()

    def set_milestones(self, enabled):
        self.milestones = bool(enabled)
        self._save_settings()

    def _milestone(self, reason):
        self._emit("milestone", reason=reason)

    @contextmanager
    def _atomic(self):
        try:
            with self.store.transaction():
                yield
        except BaseException:
            self._reload()
            raise

    def _emit(self, event_type, **data):
        if self.on_event is not None:
            self.on_event({"type": event_type, **data})

    def _save_settings(self):
        settings = {
            "thinking": self.thinking,
            "length_mode": self.length_mode,
            "milestones": self.milestones,
            "last_review": self.last_review,
            "pov": self.pov,
        }
        if self._narrator_override is not None:
            settings["narrator"] = self._narrator_override
        self.store.update_thread_settings(self.thread_id, settings)

    @property
    def current_turn(self):
        return self.history[-1]["turn"] if self.history else 0

    @property
    def agency_enabled(self):
        return bool(self.story["settings"].get("agency", True))

    @property
    def narrator_enabled(self):
        if self._narrator_override is None:
            return bool(self.story["settings"]["narrator"])
        return bool(self._narrator_override)

    def set_thinking(self, enabled):
        self.thinking = bool(enabled)
        self._save_settings()

    def set_length_mode(self, mode):
        if mode not in LENGTH_MODES:
            raise ValueError(f"Length mode must be one of: {', '.join(LENGTH_MODES)}")
        self.length_mode = mode
        self._save_settings()

    def set_narrator(self, enabled):
        self._narrator_override = bool(enabled)
        self._save_settings()

    def set_pov(self, enabled):
        """Show the player only what the user character perceives (on), or
        every message (off). Off-screen /continue scenes always show in full."""
        self.pov = bool(enabled)
        self._save_settings()

    # ----- messages ---------------------------------------------------------

    def parse_segments(self, text):
        """Split a message into narration (*asterisks*) and dialogue
        segments (see reply_cleanup.parse_segments)."""
        return parse_segments(text)

    def add_message(self, speaker, segments, turn, batch, message_type,
                    tier=None, focus_location=None, frozen=()):
        """Update the scene, then save and record the message.

        `frozen` characters can't be moved by this message (they haven't
        agreed to what it proposes). Who perceived the message is decided
        here, once (perception.py), and saved with it."""
        before = self.scene_manager.snapshot()
        entry = {"speaker": speaker, "segments": segments, "message_type": message_type,
                 "focus_location": focus_location}
        history = self._carry_history()
        # Someone answering a text or a call on the phone stays where they are.
        remote = message_type == "character" and \
            self._perceive(entry, before, before, history)["delivery"] in (perception.TEXT, perception.PHONE)
        changes = self.scene_manager.process_message(speaker, segments, frozen, here=focus_location,
                                                     join=not remote)
        scene_state = self.scene_manager.snapshot()
        record = self._perceive(entry, scene_state, before, history)
        agency_state = self.agency.snapshot()
        relationship_state = self.relationships.snapshot()
        memory_state = self.memory.snapshot()
        message_id = self.store.add_message(
            self.thread_id, turn, batch, speaker, message_type,
            segments, scene_state, tier, focus_location, agency_state, relationship_state,
            memory_state, record,
        )
        self.history.append({
            "id": message_id,
            "turn": turn,
            "batch": batch,
            "speaker": speaker,
            "message_type": message_type,
            "segments": segments,
            "tier": tier,
            "scene_state": scene_state,
            "focus_location": focus_location,
            "agency_state": agency_state,
            "relationship_state": relationship_state,
            "memory_state": memory_state,
            "perception": record,
        })
        return changes

    # ----- perception (perception.py) --------------------------------------------

    def _perceive(self, entry, scene_state, before, history, hint=None):
        return perception.perceive(
            entry, scene_state, user_name=self.user_character["name"], history=history,
            before=before, here=entry.get("focus_location"), places=self.scene_manager.places, hint=hint,
        )

    def _carry_history(self, upto=None):
        """The messages a new message may be answering, for perception's
        channel carry-over (a text answered by text): from the latest user
        message on, oldest first. `upto` stops before that index."""
        entries = self.history if upto is None else self.history[:upto]
        found = []
        for entry in reversed(entries):
            found.append(entry)
            if entry["message_type"] == "user":
                break
        return found[::-1]

    def _view(self, viewer, entries=None):
        """`entries` (the whole story by default) as `viewer` perceived them:
        a name, or a list of names for what any of them perceived."""
        return perception.view_for(self.history if entries is None else entries, viewer,
                                   user_name=self.user_character["name"])

    def _heard_by(self, entry, name):
        return perception.level_of(entry, name, user_name=self.user_character["name"]) in perception.HEARS

    def _scene_viewer(self, focus_location):
        """Whose view the narrator tells a scene from: the user character's,
        or off-screen, the people there."""
        if focus_location is None:
            return self.user_character["name"]
        return self.scene_manager.perceivers(focus_location) or [self.user_character["name"]]

    def _reachable(self, eligible_names, addressable_names, focus_location, carry_on=False):
        """Who can answer now (perception.py, Eric's guide): in the user's
        scene, only people who caught the words of the scene's latest message
        ("full" or "heard"). Someone in the room who only saw it (a whisper)
        or someone elsewhere must be called first. People in another room
        who heard it from there (a call, a text) count; people elsewhere who
        only heard it as part of their own room's talk don't. Off-screen
        scenes keep the scene's own lists.

        `carry_on` (a /continue batch): when nobody caught the latest words
        (a texted reply from someone elsewhere), the people in the user's
        scene can still carry on among themselves, so /continue isn't left
        with nobody (live, Dec 7: Malik's text reply ended the batch)."""
        if focus_location is not None:
            return eligible_names, addressable_names
        latest = next((entry for entry in reversed(self.history) if entry.get("focus_location") is None), None)
        if latest is None:
            return eligible_names, addressable_names
        user = self.user_character["name"]
        found = perception.levels(latest, user_name=user, same=self.scene_manager.scene_same)
        if found is None:
            return eligible_names, addressable_names
        people = self.scene_manager.state["characters"]
        reached = [
            name for name in self.character_names
            if (name in eligible_names and found.get(name) in perception.HEARS)
            or (found.get(name) == perception.HEARD and name in addressable_names
                and people.get(name, {}).get("participation") == "available")
        ]
        if carry_on and not reached:
            reached = [name for name in eligible_names
                       if people.get(name, {}).get("participation") == "available"]
        callable_ = [name for name in addressable_names if found.get(name) in perception.HEARS or name in reached]
        return reached, callable_

    def _refine_user_perception(self, reading):
        """The router's reading settles a delivery the user's words left open
        ("Taylor, you there?" read as a text to Taylor). Python checks it
        (perception.perceive with the hint) and replaces the message's
        record. True when the record changed."""
        if not self.history or not reading:
            return False
        entry = self.history[-1]
        record = entry.get("perception") or {}
        hinted = str(reading.get("delivery") or "").strip().lower()
        if entry["message_type"] != "user" or record.get("delivery") != perception.NORMAL \
                or hinted not in perception.DELIVERIES or hinted == perception.NORMAL:
            return False
        before = self.history[-2]["scene_state"] if len(self.history) > 1 else None
        new = self._perceive(entry, entry["scene_state"], before, self._carry_history(len(self.history) - 1),
                             hint={"delivery": hinted, "to": reading.get("to")})
        if new == record:
            return False
        self.store.update_perception(entry["id"], new)
        entry["perception"] = new
        return True

    def _notice_unheard(self):
        """Tell the player when nobody caught the user's spoken words."""
        entry = self.history[-1] if self.history else None
        user = self.user_character["name"]
        if not entry or entry["message_type"] != "user" or entry.get("focus_location") is not None:
            return
        if not any(segment["type"] == "dialogue" for segment in entry["segments"]):
            return
        if self.scene_manager.active_location() is None:
            return  # everyone is together
        found = perception.levels(entry, user_name=user) or {}
        if any(name != user and level in perception.HEARS for name, level in found.items()):
            return
        self._emit(
            "notice",
            text=f"Nobody heard what {user} said. To reach someone in another room, call out to them "
                 f"by name (*{user} calls out to ...*); farther away, text or call them.",
        )

    def get_transcript(self, token_budget=None, viewer=None):
        """The story so far: the newest messages that fit `token_budget`
        (see context_budget.py), or the whole story if it's None. With
        `viewer` (a name, or a list of names), only what they perceived, as
        they perceived it (perception.view_for)."""
        history = self.history if viewer is None else self._view(viewer)
        return context_budget.transcript(history, token_budget)

    def recent_messages(self, count):
        return self.history[-count:] if count > 0 else []

    def _latest_user_message(self, marked=False):
        """The latest user message's text. `marked` puts its narration back
        in *asterisks*, so the router can tell it from speech."""
        entry = next(
            (item for item in reversed(self.history)
             if item["message_type"] == "user"),
            None
        )
        if entry is None:
            return ""
        return "\n".join(
            f"*{segment['text']}*" if marked and segment["type"] == "narration" else segment["text"]
            for segment in entry["segments"]
        )

    def _responders_since_latest_user_message(self):
        """Characters who already replied to the latest user message,
        including in earlier /continue batches."""
        names = []
        for entry in reversed(self.history):
            if entry["message_type"] == "user":
                break
            names.append(entry["speaker"])
        return list(dict.fromkeys(names))

    def _said_since_user(self):
        """AI messages since the latest user message, oldest first."""
        entries = []
        for entry in reversed(self.history):
            if entry["message_type"] == "user":
                break
            entries.append(entry)
        return entries[::-1]

    def _overused(self, card=None):
        """Words recent AI turns keep repeating (motif_guard.py), for the
        prompt. `card` is the speaker's profile: its own voice may repeat a
        little more."""
        def text(entry):
            return " ".join(segment["text"] for segment in entry["segments"])

        ai = [text(e) for e in self.history if e["message_type"] != "user"][-RECENT_MESSAGES:]
        users = [text(e) for e in self.history if e["message_type"] == "user"][-3:]
        exempt = " ".join([
            *(c["name"] for c in self.story["characters"]), self.user_character["name"],
            *supporting_names(self.story["settings"]), *self.scene_manager.known_locations(),
            self.story.get("premise") or "", *users,
        ])
        signature = " ".join([*(card or {}).get("voice_lines", []), (card or {}).get("speech_style", "")])
        return overused_words(ai, exempt, signature)

    def _voiced_note(self):
        """Router note after a side character spoke: the exchange isn't over
        just because nobody new was addressed."""
        if not self.history:
            return ""
        voice = next((s["voice"] for s in self.history[-1]["segments"] if s.get("voice")), None)
        if not voice:
            return ""
        return (
            f"A SIDE CHARACTER JUST SPOKE: {voice} (spoken for by the narrator). Characters "
            f"present who are affected by what {voice} said, or who were talked about, "
            "usually react. Leave \"concerned\" empty only if nobody has a reason to."
        )

    def _walk_on_hints(self, voices):
        """Router hints from role cues in the latest user message: a recent
        walk-on with that role is probably who's meant; otherwise a new one."""
        hints = []
        for role, cue in walk_ons.cued_roles(self.story["settings"], self._latest_user_message()):
            known = [person for person in voices if person.get("role") == role]
            if known:
                hints.append(
                    f'the latest message (it says "{cue}") probably means {known[-1]["name"]}, '
                    f'the {role} who spoke earlier: if so, put "{known[-1]["name"]}" in "addressed"'
                )
            else:
                hints.append(f'the latest message mentions a possible walk-on: {role} (it says "{cue}")')
        return hints

    def _voices(self):
        """Supporting cast and walk-ons the narrator may speak for now: those
        named since the latest user message (by anyone), and named again
        after their last answer, so one question gets one answer. Walk-ons
        who spoke recently are offered without being named, since the user
        may not know their name."""
        supporting = (
            (self.story["settings"].get("supporting_cast") or [])
            + walk_ons.appeared(self.history, self.story["settings"])
        )
        if not supporting:
            return []
        since = []
        for entry in reversed(self.history):
            since.append(entry)
            if entry["message_type"] == "user":
                break
        since.reverse()
        def spoke(person, entries):
            return any(
                segment.get("voice") == person["name"]
                for entry in entries for segment in entry["segments"]
            )

        recent = self.history[-RECENT_WALK_ON_MESSAGES:]
        voices = []
        for person in supporting:
            later = since
            for index, entry in enumerate(since):
                if spoke(person, [entry]):
                    later = since[index + 1:]
            text = "\n".join(segment["text"] for entry in later for segment in entry["segments"])
            if mentioned_supporting({"supporting_cast": [person]}, text):
                voices.append(person)
            elif person.get("role") and spoke(person, recent) and not spoke(person, since):
                # A walk-on from just now, whose name the user may not know
                # ("the defender from earlier").
                voices.append(person)
        return voices

    def _side_names(self, exclude=None):
        """Names and aliases of the supporting cast and of every walk-on so
        far (but `exclude`'s)."""
        names = supporting_names(self.story["settings"], exclude=exclude)
        for person in walk_ons.appeared(self.history, self.story["settings"]):
            if person["name"] != exclude:
                names += [person["name"], *person["aliases"]]
        return names

    def _people_by_label(self):
        """Every name and alias, with whose it is and their pronouns ("" if
        unknown): the cast, the user character, the supporting cast and
        walk-ons. {label: {"name", "pronouns"}}."""
        people = [*self.characters, self.user_character]
        people += self.story["settings"].get("supporting_cast", [])
        people += walk_ons.appeared(self.history, self.story["settings"])
        return {
            label: {"name": person["name"], "pronouns": person.get("pronouns", "")}
            for person in people
            for label in [person["name"], *person.get("aliases", [])]
        }

    def _pronouns_by_name(self):
        """Everyone's names and aliases with their pronouns ("" if unknown)."""
        return {label: info["pronouns"] for label, info in self._people_by_label().items()}

    def _find_voice(self, label):
        """The supporting character or earlier walk-on `label` names."""
        person = find_supporting(self.story["settings"], label)
        if person or not label:
            return person
        label = str(label).strip().casefold()
        for person in walk_ons.appeared(self.history, self.story["settings"]):
            if label in (name.casefold() for name in [person["name"], *person["aliases"]]):
                return person
        return None

    def _bring_on(self, role_label, name=None):
        """A walk-on for the role the router chose, or None. A walk-on of
        that role who already spoke since the user's latest message comes
        back instead of a new one, unless the router names someone else: on
        /continue the router asked for "a teammate" again and a second one
        appeared mid-exchange. A new user message ("And you?") can still
        bring in someone new."""
        role = walk_ons.find_role(self.story["settings"], role_label)
        if role is None:
            return None
        for person in reversed(walk_ons.appeared(self._said_since_user(), self.story["settings"])):
            labels = {label.casefold() for label in [person["name"], *person["aliases"]]}
            if person["role"] == role["role"] and (not name or str(name).strip().casefold() in labels):
                return person
        taken = {name.casefold() for name in self.character_names}
        taken.add(self.user_character["name"].casefold())
        taken.update(label.casefold() for label in self._side_names())
        person = walk_ons.new_walk_on(role, taken, name)
        if person is None:
            self._emit("notice", text=f"No unused names left for a walk-on {role['role']}; add more to story.json.")
            return None
        return {**person, "new": True}

    def _clean_reply(self, speaker, segments, length_profile, others=None, voice_labels=None):
        """Separate unmarked narration from speech and drop lines given to
        other characters, rewrite first-person narration in the third
        person, then trim to the length profile and tidy the cut.
        `voice_labels` (the narrator speaking for a side character) also
        drops lines a pronoun tag gives someone else."""
        if others is None:
            others = (
                [name for name in self.character_names if name != speaker]
                + [self.user_character["name"]]
                + self._side_names()
            )
        segments, report = repair_segments(segments, speaker, others)
        pronouns = self._pronouns_by_name()
        if voice_labels:
            segments, removed = keep_voice(segments, voice_labels, others, pronouns)
            report["removed"] += removed
        segments, report["first_person"] = third_person(
            segments, speaker, pronouns.get(speaker, ""),
            {label: value for label, value in pronouns.items() if label != speaker},
            present=self.story["settings"]["narration"]["tense"] == "present",
        )
        segments, report["second_person"] = self._second_person(segments, speaker)
        if report["narration"] or report["removed"] or report["first_person"] or report["second_person"]:
            self._emit("cleanup", speaker=speaker, narration=report["narration"],
                       removed=report["removed"], first_person=report["first_person"],
                       second_person=report["second_person"])
        if not segments:
            return []
        # Tidy before trimming too, so a line cut off mid-tag by the token
        # limit ('"Fine," she') is kept instead of dropped as unfinished.
        # A speech tag whose quote was dropped ("Coach Reyes says.") goes too.
        return drop_bare_tags(tidy_dialogue(trim_segments(tidy_dialogue(segments), length_profile)))

    def _second_person(self, segments, speaker):
        """"you" in narration is the user character, in a third-person story
        (third_person.second_person). Returns (segments, beats rewritten)."""
        user = self.user_character
        pronouns = self._pronouns_by_name()
        return second_person(
            segments, user["name"], user.get("pronouns", ""),
            {label: value for label, value in pronouns.items() if label != user["name"]},
            present=self.story["settings"]["narration"]["tense"] == "present",
        )

    def _check_reply(self, speaker, segments, character_profile, produce, present=(), focus_location=None):
        """Catch a reply that repeats a recent line (find_echoes), decides
        the user character's reactions (find_user_control) or gives away a
        private fact in front of people who don't know it (find_leaks;
        `present` is who is in the scene). It gets one regeneration naming
        the problem lines; whatever is still wrong after that is cut.

        The secret guard goes by perception (perception.py): a slip counts
        only in front of the people who would hear the reply (not across the
        room from a whisper), and a fact is out only for the people who
        heard someone else say it."""
        user_name = self.user_character["name"]
        latest = self._latest_user_message()
        recent = self.recent_messages(ECHO_WINDOW)
        # A character repeating themselves is checked further back: the
        # window counts everyone's messages, and live, Maddie's reply from
        # ten messages earlier came back word for word.
        own = [entry for entry in self.history
               if entry["speaker"] == speaker and entry not in recent][-OWN_ECHO_MESSAGES:]
        earlier = [(entry["speaker"], entry["segments"]) for entry in own + recent]
        # For the secret guard, the user's own lines count as said out loud,
        # and each line was heard only by the people who caught its words.
        heard = [
            (entry["speaker"], [
                {**segment, "user": True} if entry["message_type"] == "user" else segment
                for segment in entry["segments"]
            ], self._hearers(entry))
            for entry in self.recent_messages(SECRET_WINDOW)
        ]
        facts = self.story["settings"]["plot"]["fixed_facts"]
        memories = self.memory.active() if self.remember and guarded(facts) else []
        who = character_profile.get("name", speaker)
        # Opening lines of recent replies, the speaker's own included.
        openers = [
            (entry["speaker"], dialogue_sentences(entry["segments"])[0])
            for entry in recent
            if entry["message_type"] == "character" and dialogue_sentences(entry["segments"])
        ]
        voice_lines = character_profile.get("voice_lines", [])
        # Who else a "he" or "his" could mean: everyone here and the speaker.
        people = self._people_by_label()
        pronouns = {label: info["pronouns"] for label, info in people.items()}
        nearby = {name: pronouns.get(name, "") for name in [*present, who] if name != user_name}
        user_pronouns = self.user_character.get("pronouns", "")

        def problems(reply):
            listeners = self._draft_hearers(speaker, reply, focus_location, present)
            return (
                find_echoes(reply, earlier, openers, voice_lines),
                find_user_control(reply, user_name, latest, user_pronouns, nearby),
                find_leaks(reply, who, facts, listeners, heard, memories, people),
                self._narrated_leaks(reply, heard, memories),
            )

        def report(echoes, control, leaks, narrated, action):
            if echoes:
                self._emit("echo", speaker=speaker, lines=[s for s, _ in echoes],
                           sources=[source for _, source in echoes], action=action)
            if control:
                self._emit("control", speaker=speaker, lines=control, action=action)
            for found in (leaks, narrated):
                if found:
                    self._emit("secret", speaker=who, lines=[s for s, _, _ in found],
                               facts=[fact for _, fact, _ in found],
                               unaware=sorted({p for _, _, people in found for p in people}),
                               action=action)

        echoes, control, leaks, narrated = problems(segments)
        if not echoes and not control and not leaks and not narrated:
            return segments
        report(echoes, control, leaks, narrated, "retried")
        retry = produce(
            [s for s, _ in echoes] or None, control or None,
            [(s, people) for s, _, people in leaks] or None,
            [s for s, _, _ in narrated] or None,
        )
        if retry:
            echoes, control, leaks, narrated = problems(retry)
            if not echoes and not control and not leaks and not narrated:
                return retry
            segments = retry
        report(echoes, control, leaks, narrated, "removed")
        segments = remove_sentences(segments, [s for s, _ in echoes] + [s for s, _, _ in leaks])
        return drop_bare_tags(remove_narration(segments, list(control) + [s for s, _, _ in narrated]))

    def _narrated_leaks(self, segments, heard=None, memories=None):
        """Narration in `segments` that explains a private fact to the
        player, who reads all narration (secret_guard.find_narrated_leaks)."""
        facts = self.story["settings"]["plot"]["fixed_facts"]
        if not guarded(facts):
            return []
        if heard is None:
            heard = [(entry["speaker"], [
                {**segment, "user": True} if entry["message_type"] == "user" else segment
                for segment in entry["segments"]
            ], self._hearers(entry)) for entry in self.recent_messages(SECRET_WINDOW)]
        if memories is None:
            memories = self.memory.active() if self.remember else []
        return find_narrated_leaks(segments, facts, self.user_character["name"], heard, memories,
                                   names=list(self._people_by_label()))

    def _check_narration(self, segments, produce):
        """The narrator's own beat: narration that explains a secret gets one
        regeneration naming it; whatever is still there after that is cut."""
        found = self._narrated_leaks(segments)
        if not found:
            return segments

        def report(leaks, action):
            self._emit("secret", speaker=NARRATOR_NAME, lines=[s for s, _, _ in leaks],
                       facts=[fact for _, fact, _ in leaks],
                       unaware=sorted({p for _, _, people in leaks for p in people}), action=action)

        report(found, "retried")
        retry = produce(narrated=[s for s, _, _ in found])
        if retry:
            found = self._narrated_leaks(retry)
            if not found:
                return retry
            segments = retry
        report(found, "removed")
        return remove_narration(segments, [s for s, _, _ in found])

    def _hearers(self, entry):
        """Who caught a saved message's words, or None when it can't tell."""
        found = perception.levels(entry, user_name=self.user_character["name"])
        if found is None:
            return None
        return {name for name, level in found.items() if level in perception.HEARS} | {entry["speaker"]}

    def _draft_hearers(self, speaker, segments, focus_location, present):
        """Who would catch the words of a draft reply, in the scene as it is:
        the people its delivery reaches (a whisper reaches one person, a call
        the next room). `present` stands in if the scene can't tell."""
        record = self._perceive(
            {"speaker": speaker, "segments": segments, "message_type": "character",
             "focus_location": focus_location},
            self.scene_manager.snapshot(), None, self._carry_history(),
        )
        audience = record["audience"]
        return [name for name, level in audience.items() if level in perception.HEARS] or list(present)

    def _last_batch_number(self, turn):
        return max(
            (entry["batch"] for entry in self.history if entry["turn"] == turn),
            default=0
        )

    def _recent_speakers(self, count=12):
        """The AI speakers of the latest messages, oldest first, for the
        router's rotation."""
        return [entry["speaker"] for entry in self.history[-count:]
                if entry["message_type"] == "character"]

    def _last_reply(self, used_this_batch):
        """The spoken words of the latest reply in this batch, or ""."""
        if not used_this_batch or not self.history:
            return ""
        entry = self.history[-1]
        if entry["message_type"] != "character":
            return ""
        return " ".join(s["text"] for s in entry["segments"] if s["type"] == "dialogue")

    def _quiet_messages(self):
        """How many of the latest AI messages in a row were low-intensity."""
        count = 0
        for entry in reversed(self.history):
            if entry["message_type"] != "character":
                continue
            if entry["tier"] != "low":
                break
            count += 1
        return count

    # ----- generation -------------------------------------------------------

    def _resolve_tier(self, router_intensity):
        if self.length_mode != "auto":
            return self.length_mode, "manual"
        if router_intensity in LENGTH_PROFILES:
            return router_intensity, "auto"
        return "low", "auto"

    def _resolve_focus_location(self, location):
        """Where a /continue batch takes place. None means with the user.

        An explicit `location` must match a recorded place. Without one, the
        scene is wherever the user is, unless nobody can speak there, in which
        case it moves to where a character most recently spoke.
        """
        user_location = self.scene_manager.active_location()
        if location:
            match = self.scene_manager.match_location(location)
            if match is None:
                known = ", ".join(self.scene_manager.known_locations()) or "none yet"
                raise ValueError(f"No one is recorded at '{location}'. Known places: {known}.")
            if user_location and self.scene_manager.scene_same(match, user_location):
                return None
            return match

        if self.scene_manager.eligible_characters()[0]:
            return None
        for entry in reversed(self.history):
            if entry["speaker"] not in self.character_names:
                continue
            place = self.scene_manager.location_of(entry["speaker"])
            if not place or (user_location and self.scene_manager.scene_same(place, user_location)):
                continue
            if self.scene_manager.eligible_characters(place)[0]:
                self._emit(
                    "notice",
                    text=f"Nobody is with {self.user_character['name']}. Continuing at {place}."
                )
                return place
        return None

    def _generate(self, speaker, system_prompt, prompt, think, profile, model=None):
        # Only named when set, so a stand-in for generate_response (the
        # tests' fakes) needs no "model" argument.
        routed = {"model": model} if model else {}
        response = generate_response(
            system_prompt, prompt, think=think, num_predict=profile["num_predict"], **routed
        )
        segments = self.parse_segments(response)
        if not segments and think:
            # Thinking can consume the whole token budget and leave no
            # visible reply. Retry once without thinking.
            self._emit(
                "notice",
                text=f"{speaker} ran out of tokens while thinking; retrying without thinking."
            )
            response = generate_response(
                system_prompt, prompt, think=False, num_predict=profile["num_predict"], **routed
            )
            segments = self.parse_segments(response)
        return segments

    def _run_response_batch(self, turn, batch, think=None, focus_location=None):
        """Dynamically select and generate up to three distinct speakers.

        The tier and focus are fixed from the first routing decision so
        response length stays consistent within a batch. `focus_location`
        runs the batch as an off-screen scene at that place.
        """
        think = self.thinking if think is None else think
        user_name = self.user_character["name"]
        profile_by_name = {profile["name"]: profile for profile in self.characters}
        used_this_batch = []
        tier = focus = None
        max_speakers = MAX_RESPONSES_PER_BATCH

        while len(used_this_batch) < max_speakers:
            in_scene, callable_names = self.scene_manager.eligible_characters(focus_location)
            # Only people who caught the latest message's words can answer
            # (perception.py); anyone else needs a call.
            eligible_names, addressable_names = self._reachable(in_scene, callable_names, focus_location,
                                                                carry_on=batch > 1)
            quiet = self._quiet_messages()
            stalled = quiet >= MOMENTUM_THRESHOLD
            last_speaker = self.history[-1]["speaker"] if self.history else None
            responded = self._responders_since_latest_user_message()
            # The user's own words may leave open how they reached people
            # ("Taylor, you there?"): the router's reading settles it, so the
            # first reading sees everyone the message could be meant for.
            first_reply = (
                not used_this_batch and batch == 1 and focus_location is None and bool(self.history)
                and self.history[-1]["message_type"] == "user"
            )
            open_delivery = first_reply and \
                (self.history[-1].get("perception") or {}).get("delivery") == perception.NORMAL
            voices = self._voices()
            router_viewers = [user_name, *eligible_names] if focus_location is None \
                else self.scene_manager.perceivers(focus_location)

            def decide(eligible, addressable, reuse=False):
                return self.turn_router.decide_next_speaker(
                    transcript=self.get_transcript(context_budget.ROUTER_TRANSCRIPT_TOKENS,
                                                   viewer=router_viewers or None),
                    user_character_name=user_name,
                    used_this_batch=used_this_batch,
                    eligible_names=eligible,
                    addressable_names=addressable,
                    latest_user_message=self._latest_user_message(marked=True),
                    scene_state=self.scene_manager.describe(),
                    responded_to_latest=responded,
                    narrator_available=self.narrator_enabled and last_speaker != NARRATOR_NAME,
                    user_present=focus_location is None,
                    quiet_messages=quiet,
                    stalled=stalled,
                    decision_note="\n\n".join(note for note in (
                        self._voiced_note(),
                        self.agency.router_note(turn, eligible, responded),
                        self.relationships.router_note(
                            eligible, eligible + ([user_name] if focus_location is None else [])
                        ) if self.track_relationships else "",
                    ) if note),
                    voices=voices,
                    walk_on_roles=self.story["settings"]["walk_ons"]["roles"],
                    walk_on_hint=self._walk_on_hints(voices),
                    # Batches after the first in a turn come from /continue.
                    carry_on=batch > 1,
                    recent_speakers=self._recent_speakers(),
                    last_reply=self._last_reply(used_this_batch),
                    think=think,
                    reuse_reading=reuse,
                )

            decision = decide(eligible_names, callable_names if open_delivery else addressable_names)
            if open_delivery:
                changed = self._refine_user_perception(getattr(self.turn_router, "reading", None))
                eligible_names, addressable_names = self._reachable(in_scene, callable_names, focus_location,
                                                                    carry_on=batch > 1)
                picked = decision["next_speaker"]
                if changed or (picked in self.character_names
                               and picked not in eligible_names + addressable_names):
                    decision = decide(eligible_names, addressable_names, reuse=True)
            if first_reply:
                self._emit("perception", speaker=user_name, record=self.history[-1].get("perception"))
                if decision["next_speaker"] == END_INTERACTION:
                    self._notice_unheard()

            speaker = decision["next_speaker"]
            voiced = self._find_voice(decision.get("voice"))
            hook = None
            if decision.get("walk_on"):
                # The pack's cues outrank the router's guess: "one of the
                # defenders" is a teammate even if the router says otherwise.
                cued = [role for role, _ in walk_ons.cued_roles(
                    self.story["settings"], self._latest_user_message())]
                role = decision["walk_on"] if not cued or decision["walk_on"] in cued else cued[0]
                voiced = self._bring_on(role, decision.get("walk_on_name"))
                if voiced is None:
                    self._emit("end", reason="No walk-on could be brought in.")
                    return
                if voiced.get("new"):
                    hook = walk_ons.next_hook(self.story["settings"], self.history)
            if speaker == END_INTERACTION:
                self._emit("end", reason=decision.get("reason", ""))
                return

            self._emit(
                "route",
                speaker=speaker,
                voice=voiced["name"] if voiced else None,
                reason=decision.get("reason", ""),
                intensity=decision.get("intensity"),
                focus=decision.get("focus"),
            )

            if tier is None:
                tier, source = self._resolve_tier(decision.get("intensity"))
                if source == "auto" and tier == "low" and self.agency.has_fresh_positions(turn):
                    # Characters taking a stand on a proposal is at least a
                    # medium moment, with room for everyone involved to answer.
                    tier = "medium"
                focus = decision.get("focus") or "mixed"
                max_speakers = min(MAX_RESPONSES_PER_BATCH, LENGTH_PROFILES[tier]["max_speakers"])
                self._emit(
                    "batch_status", turn=turn, tier=tier, focus=focus, source=source,
                    thinking=think, location=focus_location,
                )

            is_narrator = speaker == NARRATOR_NAME
            if not is_narrator:
                voiced = None
            # Everyone in the scene, for feelings and memories: whoever
            # perceives it, silent characters included (presence.py), so a
            # speaker's feelings toward someone standing there quietly show.
            people_here = [name for name in self.scene_manager.perceivers(focus_location)
                           if name != user_name] + ([user_name] if focus_location is None else [])
            # An intimate moment: the router read it, Python decides what it
            # may show (intimacy.py). A closed one keeps the ordinary length.
            intimate_section, model, profile_focus = None, None, focus
            if focus == intimacy.FOCUS:
                ages = {person["name"]: person.get("age") for person in [*self.characters, self.user_character]}
                mode, why = intimacy.decide(self.story["settings"], people_here, ages,
                                            self.agency.open_decisions())
                if voiced:
                    mode, why = intimacy.CLOSED, "a side character is speaking"
                if not used_this_batch:
                    self._emit("intimacy", mode=mode, reason=why, people=people_here)
                if mode == intimacy.CLOSED:
                    profile_focus = "mixed"
                elif mode == intimacy.EXPLICIT:
                    model = INTIMATE_MODEL
                intimate_section = intimacy.section(
                    mode, speaker, people_here, user_name, narrator=is_narrator, reason=why, ages=ages)
            profile = build_profile(tier, profile_focus, narrator=is_narrator)
            if voiced:
                # Speaking for a side character: a beat plus their answer.
                profile.update(
                    label=f"{profile['label']} + {voiced['name'].upper()}",
                    dialogue_sentences=VOICED_SENTENCES,
                )
            place = focus_location or self.scene_manager.active_location()
            # What this speaker perceived (perception.py): the narrator tells
            # the scene from the user character's side, or off-screen, from
            # the people there.
            viewer = self._scene_viewer(focus_location) if is_narrator else speaker
            seen = self._view(viewer)
            if is_narrator:
                system_prompt = build_narrator_system_prompt(
                    self.user_character, self.story, self.story["characters"], voice=voiced, hook=hook
                )
                example = None
                decisions = None
                feelings = None
                memories = self.memory.narrator_block(
                    people_here, place, seen, self.scene_manager.same_place,
                    offscreen=focus_location is not None,
                ) if self.remember else None
                scene_text = self.scene_manager.describe_for(
                    user_name if focus_location is None else None, focus_location)
                hearing = ""
            else:
                system_prompt = build_character_system_prompt(
                    profile_by_name[speaker], self.user_character, self.story
                )
                examples = self.story["settings"]["examples"]
                # An intimate moment uses an intimate example only if the pack
                # wrote one; otherwise a "mixed" one, not a bickering dialogue.
                example_focus = focus if focus != intimacy.FOCUS or any(
                    e["focus"] == focus for e in examples) else "mixed"
                example = select_example(examples, example_focus, tier, speaker)
                if example:
                    self._emit("example", speaker=speaker, name=example["name"])
                decisions = self.agency.speaker_note(
                    speaker, turn, fresh=speaker not in responded
                )
                # Feelings toward everyone else in the scene, the user included.
                feelings = (
                    self.relationships.feelings_block(
                        speaker, [name for name in people_here if name != speaker])
                    if self.track_relationships else None
                )
                memories = self.memory.block(
                    speaker, people_here + [speaker], place, seen, self.scene_manager.same_place,
                ) if self.remember else None
                scene_text = self.scene_manager.describe_for(speaker, focus_location)
                hearing = perception.hearing_note(
                    speaker, self.scene_manager.snapshot(), user_name=user_name,
                    places=self.scene_manager.places, latest=self.history[-1] if self.history else None,
                )
            listener = speaker if not is_narrator else (user_name if focus_location is None else None)
            already_said = [] if is_narrator and not voiced else [
                (entry["speaker"], _clip(" ".join(dialogue_sentences(entry["segments"]))))
                for entry in self._said_since_user()
                if dialogue_sentences(entry["segments"])
                and (listener is None or self._heard_by(entry, listener))
            ]
            overused = self._overused(voiced if voiced else profile_by_name.get(speaker))

            def produce(avoid=None, took_control=None, leaked=None, narrated=None):
                """Generate a reply and clean it up (see reply_cleanup.py)."""
                def turn_prompt(transcript):
                    return build_turn_prompt(
                        speaker,
                        transcript,
                        scene_text,
                        profile,
                        user_name=user_name,
                        offscreen_location=focus_location,
                        hearing=hearing,
                        stalled=stalled,
                        example=example,
                        decisions=decisions,
                        already_said=already_said[-4:],
                        avoid=avoid,
                        took_control=took_control,
                        leaked=leaked,
                        feelings=feelings,
                        voicing=voiced["name"] if voiced else None,
                        memories=memories,
                        overused=overused,
                        intimate=intimate_section,
                        narrated=narrated,
                    )

                # Fit the story so far into what the context window has left.
                reply_tokens = context_budget.output_tokens(profile["num_predict"], think)
                budget = context_budget.transcript_budget(
                    system_prompt + turn_prompt(""), reply_tokens
                )
                prompt = turn_prompt(self.get_transcript(budget, viewer=viewer))
                context_budget.check_fits(speaker, system_prompt + prompt, reply_tokens)
                segments = self._generate(speaker, system_prompt, prompt, think, profile, model)
                if voiced:
                    # Only the voiced person may speak: lines tagged to the
                    # cast, the user or another side character are dropped.
                    others = (
                        self.character_names + [user_name]
                        + self._side_names(exclude=voiced["name"])
                    )
                    return self._clean_reply(
                        voiced["name"], segments, profile, others,
                        voice_labels=[voiced["name"], *voiced.get("aliases", [])],
                    )
                if is_narrator:
                    # The narrator writes narration only, even without asterisks.
                    segments = [{"type": "narration", "text": s["text"]} for s in segments]
                    segments, rewritten = self._second_person(segments, speaker)
                    if rewritten:
                        self._emit("cleanup", speaker=speaker, narration=0, removed=0, first_person=0,
                                   second_person=rewritten)
                    return trim_segments(segments, profile)
                return self._clean_reply(speaker, segments, profile)

            segments = produce()
            if not segments:
                self._emit("notice", text=f"{speaker} generated an empty response; ending this batch.")
                return
            if not is_narrator or voiced:
                voice_profile = voiced if voiced else profile_by_name[speaker]
                segments = self._check_reply(speaker, segments, voice_profile, produce, people_here,
                                             focus_location)
                if not segments:
                    self._emit(
                        "notice",
                        text=f"{speaker}'s reply had nothing left after removing repeated lines, "
                             f"{user_name}'s reactions and secrets given away; ending this batch.",
                    )
                    return
            else:
                segments = self._check_narration(segments, produce)
                if not segments:
                    self._emit("notice", text="The narrator's beat had nothing left after removing "
                                              "private facts it gave away; ending this batch.")
                    return
            if voiced:
                # Mark whose words these are, for the transcript and display.
                # A walk-on's lines also carry their role, and the first line
                # carries the hook they passed on; walk_ons.py reads both back.
                # Narration is marked too, so a walk-on whose lines were all
                # cut still counts as having appeared.
                mark = {"voice": voiced["name"]}
                if voiced.get("role"):
                    mark["role"] = voiced["role"]
                segments = [{**segment, **mark} for segment in segments]
                if hook and walk_ons.hook_used(hook, segments):
                    first = next(i for i, s in enumerate(segments) if s["type"] == "dialogue")
                    segments[first] = {**segments[first], "hook": hook}
            # The narrator can't move the main characters: where they go is
            # their own choice. (Seen live: Priya's beat had Bonnie "storm off
            # toward the locker room", which emptied the scene.)
            frozen = self.character_names if is_narrator else ()
            self.add_message(speaker, segments, turn, batch, "character", tier, focus_location,
                             frozen=frozen)
            saved = self.history[-1]
            shown = self._view(user_name, [saved])
            self._emit(
                "message",
                speaker=speaker,
                segments=segments,
                message_type="character",
                turn=turn,
                voice=voiced["name"] if voiced else None,
                perception=saved.get("perception"),
                view={"speaker": shown[0]["speaker"], "segments": shown[0]["segments"]} if shown else None,
                pov=self.pov and focus_location is None,
            )
            used_this_batch.append(speaker)

        self._emit("limit", count=max_speakers, tier=tier)

    # ----- actions ----------------------------------------------------------

    def user_message(self, message, think_once=False):
        """Add a user turn and run a response batch.

        `think_once` turns thinking on for this batch only.
        """
        segments = self.parse_segments(message)
        if not segments:
            return False
        with self._atomic():
            turn = self.current_turn + 1
            if self.agency_enabled:
                frozen = self._check_decisions(segments, turn)
            else:
                # No decision check to spot time skips: use the text rules.
                frozen = set()
                self._pass_time(time_skip_days(" ".join(
                    segment["text"] for segment in segments if segment["type"] == "narration")))
            self.add_message(self.user_character["name"], segments, turn, 0, "user", frozen=frozen)
            self._run_response_batch(turn, 1, think=True if think_once else None)
            self._after_batch(turn, 1, include_user=True)
        return True

    def _after_batch(self, turn, batch, include_user=False, focus_location=None):
        """Bookkeeping once a batch is written, inside its transaction."""
        self._update_relationships(turn, batch, include_user, focus_location)
        self._update_memory()

    def _update_memory(self):
        """Write memories for any scene that just ended (see memory.py)."""
        if not self.remember:
            return
        report = self.memory.update(self.history, self.scene_manager.same_place, generate_memory_response)
        if any(report.values()):
            self._emit("memory", **report)
        if report["resolved"] and self.track_relationships and self.history:
            # A promise kept or broken (with evidence, memory.py checks it)
            # moves trust. Saved on the last message like a batch's events.
            changes = self.relationships.apply_promises(report["resolved"])
            if changes:
                snapshot = self.relationships.snapshot()
                self.store.update_relationship_state(self.history[-1]["id"], snapshot)
                self.history[-1]["relationship_state"] = snapshot
                self._emit("relationships", events=[], changes=changes)
        if report.get("summary"):
            self._milestone("the end of a chapter")

    def _update_relationships(self, turn, batch, include_user=False, focus_location=None):
        """Label and apply what happened between people in one batch (see
        relationships.py), and save the result on the batch's last message,
        so undo and retry restore the state from before it.

        `include_user` counts the turn's user message too: its snapshot was
        taken before this turn's events, so it hasn't been counted yet."""
        if not self.track_relationships:
            return
        new = [
            entry for entry in self.history
            if entry["turn"] == turn and (entry["batch"] == batch or (include_user and entry["batch"] == 0))
        ]
        if not new:
            return
        earlier = [entry for entry in self.history if entry["id"] < new[0]["id"]]
        # Who perceived each message is its perception record (perception.py):
        # {name: level}, so relationships.py takes narrated evidence from the
        # people who saw it and spoken evidence from those who heard it.
        # Messages saved before perception go by their scene state.
        present = self.scene_manager.perceivers(focus_location)
        user = self.user_character["name"]
        same = self.scene_manager.same_place

        def perceived_by(entry):
            found = perception.levels(entry, user_name=user, same=same)
            return present if found is None else found

        report = self.relationships.process_batch(
            new, earlier, present, generate_relationship_response, ask_outcomes=generate_outcome_response,
            perceived_by=perceived_by,
        )
        snapshot = self.relationships.snapshot()
        self.store.update_relationship_state(new[-1]["id"], snapshot)
        new[-1]["relationship_state"] = snapshot
        if report["events"] or report["changes"] or report.get("dropped"):
            self._emit("relationships", events=report["events"], changes=report["changes"],
                       dropped=report.get("dropped", []))

    def _pass_time(self, days):
        """A time skip, before the user message is saved: a new story day
        (and scene) for memory, and tension fades. Both land in the user
        message's snapshot, so undo takes them back."""
        if not days:
            return
        self.memory.advance(days)
        if self.track_relationships:
            self.relationships.advance(days=days)
        self._milestone(f"a time skip to day {self.memory.day + 1}")

    def _check_decisions(self, segments, turn):
        """Run the decision check on a user message. Returns the characters
        the message can't move, because they haven't agreed to it."""
        report = self.agency.process_user_message(
            segments,
            self.history,
            turn=turn,
            index=len(self.history),
            present=self.scene_manager.eligible_characters()[0],
        )
        if report["routine"] or report["touched"] or report["softened"] or report["withdrawn"]:
            self._emit(
                "decision",
                routine=report["routine"],
                decisions=[
                    {
                        "id": decision["id"],
                        "summary": decision["summary"],
                        "significance": decision["significance"],
                        "positions": {
                            name: {
                                "stance": stance(position),
                                "level": position["level"],
                                "concern": position["concern"],
                            }
                            for name, position in decision["positions"].items()
                        },
                    }
                    for decision in report["touched"]
                ],
                softened=report["softened"],
                withdrawn=report["withdrawn"],
            )
        self._pass_time(report["days_passed"])
        if self.track_relationships:
            # Persuasion moves trust. It lands in the user message's
            # snapshot, so undo takes it back.
            changes = self.relationships.apply_persuasion(report["persuasion"])
            if changes:
                self._emit("relationships", events=[], changes=changes)
        return report["frozen"]

    def continue_conversation(self, think_once=False, location=None):
        """Run another batch of up to three responses for the latest turn.

        `location` runs it as an off-screen scene there (the user character
        isn't present). Without it, the batch runs wherever the user is, or
        moves off-screen automatically if nobody is with the user.
        Raises ValueError if `location` doesn't match a recorded place.
        """
        if not self.history:
            return False
        focus_location = self._resolve_focus_location(location)
        with self._atomic():
            turn = self.current_turn
            batch = self._last_batch_number(turn) + 1
            self._run_response_batch(
                turn, batch, think=True if think_once else None, focus_location=focus_location
            )
            self._after_batch(turn, batch, focus_location=focus_location)
        return True

    def retry(self, think_once=False):
        """Regenerate the latest AI response batch, keeping the user's message.

        The batch reruns in the same place (with the user or off-screen). If
        the latest turn has no AI replies yet, this runs its first batch. The
        old batch is only gone once the new one succeeds.
        """
        if not self.history:
            return False
        with self._atomic():
            turn = self.current_turn
            batch = self._last_batch_number(turn)
            focus_location = None
            # Retrying the first batch re-counts the user's message, unless it
            # had no replies: then its own snapshot already holds its events.
            include_user = batch == 1
            if batch == 0:
                batch = 1
            else:
                old = [e for e in self.history if e["turn"] == turn and e["batch"] == batch]
                focus_location = old[0]["focus_location"] if old else None
                self.store.delete_batch(self.thread_id, turn, batch)
                self.history = [
                    entry for entry in self.history
                    if not (entry["turn"] == turn and entry["batch"] == batch)
                ]
                self._restore_scene_from_history()
            self._run_response_batch(
                turn, batch, think=True if think_once else None, focus_location=focus_location
            )
            self._after_batch(turn, batch, include_user, focus_location)
        return True

    def undo_last_turn(self):
        """Permanently delete the latest user turn and every reply to it."""
        if not self.history:
            return False
        with self._atomic():
            self.store.delete_turn(self.thread_id, self.current_turn)
        self._reload()
        return True

    def fork(self, up_to_turn=None, title=None):
        """Copy this thread (optionally through `up_to_turn`) into a new
        thread. Returns the new thread id; this conversation is unchanged."""
        if up_to_turn is not None and not 1 <= up_to_turn <= self.current_turn:
            raise ValueError(f"Turn must be between 1 and {self.current_turn}.")
        return self.store.fork_thread(self.thread_id, up_to_turn, title)
