import copy
import re
from contextlib import contextmanager

import card_edits
import character_arcs
import context_budget
import feelings as feeling_rules
import intimacy
import time_skip
import llm_client
import perception
import setting as world
import details as details_module
import conditions as conditions_module

from agency import Agency, stance
from echo_guard import ECHO_WINDOW, OWN_ECHO_MESSAGES, dialogue_sentences, find_echoes, remove_sentences
from motif_guard import REPORT_TURNS, RECENT_MESSAGES, motif_report, overused_words, strip_tics, tics
from secret_guard import SECRET_WINDOW, find_leaks, find_mixups, find_narrated_leaks, guarded
from length_profiles import LENGTH_MODES, LENGTH_PROFILES, build_profile
from llm_client import (
    CHARACTER_THINKING, generate_memory_response, generate_outcome_response,
    generate_relationship_response, generate_response, generate_state_response,
    generate_time_skip_response,
)
from card_edits import check_wont_change, is_pinned, propose_evolution
from character_state import REVIEW_EVERY, REVIEW_SPAN, CharacterState, arc_lines
from presence import ELSEWHERE
from memory import Memory, _first_named as first_named
from prompts import (
    build_character_system_prompt,
    build_narrator_system_prompt,
    build_turn_prompt,
)
from relationships import Relationships
from reply_cleanup import (
    strip_foreign,
    drop_bare_tags,
    find_user_control,
    keep_voice,
    name_the_voice,
    parse_segments,
    remove_narration,
    repair_segments,
    tidy_dialogue,
    trim_segments,
)
import walk_ons
import absence_guard
import car_seats
import choice_invite
import presence as stage
from scene_manager import SceneManager
from story_pack import (
    NARRATOR_NAME, find_supporting, mentioned_supporting, select_example,
    story_settings, supporting_names,
)
from text_utils import key_words, split_sentences, time_skip_days
from third_person import second_person, third_person
from turn_router import TurnRouter, END_INTERACTION


MAX_RESPONSES_PER_BATCH = 3

# After this many consecutive low-intensity AI messages, the router and the
# characters are nudged to move the story forward.
MOMENTUM_THRESHOLD = 6

# Spoken sentences the narrator may give a supporting character it speaks for.
VOICED_SENTENCES = 2
# Most speakers in a Meanwhile cut-away (character_state.py): a short beat.
MEANWHILE_SPEAKERS = 2
REASONS_SHOWN = 4         # reasons to act per character, for the router and initiative
REASON_LIMIT = 160
MIND_DAYS = 2             # story days an important memory stays a reason to act
FEELING_REASONS = 2       # open feelings (strength feelings.REASON or more) among the reasons
OPEN_FEELINGS_SHOWN = 8   # open feelings the scene review is shown, to settle
VIEW_STRENGTH = 3         # a changed view from a confirmed trend (feelings.py)
# Reasons to act that can move someone in the user's scene on a user turn
# (initiative when it's relevant to the scene); card goals never do.
SCENE_REASONS = ("set on:", "promised:", "waiting on a promise:", "feels ", "remembers:")
# Reasons strong enough that Python gives the character a line of their own
# when the router's reading names nobody (live, dec9e: Bonnie, hurt by
# Maddie, sat through a whole scene with her, never acting on it).
STRONG_REASONS = ("set on:", "promised:", "feels ")
# Words too common to tie a reason to what's being said.
_COMMON_STEMS = {"promi", "wants", "going", "could", "shoul", "reall", "somet", "never", "alway", "still",
                 "told", "says", "tell", "know", "think", "like", "make", "made", "back", "time"}
# notice_trends' stand-in when no event gave words ("trust +12 in one scene").
_TREND_FIGURE = re.compile(r"\w+ [+-]\d+ in one scene")
# A walk-on who spoke within this many messages can be talked to again
# without being named ("the defender from earlier").
RECENT_WALK_ON_MESSAGES = 12


def _clip(text, limit=240):
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def _stems(text, names=()):
    """Key words on their first five letters, names and common words aside,
    with "free-kick" and "band's" split into their words."""
    skip = {part.casefold() for name in names for part in name.split()}
    return {word[:5] for token in key_words(text) for word in re.split(r"[-'’]", token)
            if len(word) > 3 and word not in skip and word[:5] not in _COMMON_STEMS}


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
    - "motifs":       {"turns", "motifs": [{"phrase", "uses", "by"}]} phrases and words
                      the replies of the last `turns` turns keep coming back to
                      (motif_guard.motif_report; for /debug, error 76)
    - "overused":     {"speaker", "words"} the OVERUSED LATELY note in this speaker's prompt
    - "reach":        {"speaker", "lines", "pairs", "action"} in a car, a reply had people in
                      different rows touch (car_seats.py; Eric, Dec 10)
    - "choice":       {"speaker", "quote", "reasons"} the speaker was invited to choose
                      ("*Bonnie decides*", "what do you want?") and makes a pick of
                      their own (choice_invite.py; Eric, Dec 10)
    - "no_pick":      {"speaker", "reply", "action"} a reply to an invitation to choose
                      made no pick (choice_invite.has_pick, error 93); "action" is
                      "retried" (the regenerated reply picked) or "kept" (it didn't
                      either, so the first reply stands)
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
    - "mixup":        {"speaker", "lines", "owners", "kinds", "action"} a reply
                      took someone else's private fact as the speaker's own
                      ("own") or narrated one the speaker doesn't know
                      ("unknown"; secret_guard.find_mixups); same actions
    - "relationships": {"events", "changes"} what happened between people in a
                      batch, and the relationship changes it made (relationships.py)
    - "memory":       {"added", "resolved", "shared", "summary", "reinforced",
                      "updated"} memories written at a scene's end (memory.py):
                      new notes, promises kept or broken, who was told what, a
                      chapter summary if one was made, events remembered again
                      and facts that replaced older ones
    - "feelings":     {"felt", "settled"} feelings written or settled (memory.py's
                      emotional layer, feelings.py): from a scene's checked
                      relationship events, a broken promise, a confirmed trend,
                      or the scene review (for /debug)
    - "example":      {"speaker", "name"} the style example chosen for a
                      character's turn (story_pack.select_example; for debugging)
    - "cleanup":      {"speaker", "narration", "removed", "first_person"}
                      unmarked narration was separated from speech
                      ("narration" is a count), lines given to other
                      characters were dropped, or narration beats written as
                      "I" were rewritten in the third person (a count); "tics" (a count) and "words": overused
                      verbal tics cut where tagged on (motif_guard.strip_tics)
    - "milestone":    {"reason"} a natural break (a time skip, a chapter
                      summary): a good moment to review how the characters
                      have changed (/evolve). Only offered; nothing changes
    - "state":        {"moods", "ended", "aims", "done", "noticed", "confirmed",
                      "dropped"} what a batch changed in the characters' state
                      (character_state.py): moods set ([name, before, after])
                      or faded out, aims set or finished, and developments
                      noticed or confirmed in the change ledger (for /debug)
    - "proposals":    {"proposals"} changes to characters the engine suggests
                      from confirmed ledger entries, waiting for /evolve
    - "meanwhile":    {"speaker", "location", "aim"} a character away from the
                      user acts on their aim off-screen: the batch that
                      follows is a cut-away there, shown in full
    - "time_skip":    {"days", "part", "phrase", "placements", "asked",
                      "dropped"} where everyone is after a time skip in the
                      user's narration (time_skip.py): each person's place,
                      basis, what they are doing and whether they are asleep,
                      who the model was asked about, and answers refused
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
        settings = thread["settings"]
        # This playthrough's own copy of the cards (Eric, Dec 11): taken from
        # the story's cards when the playthrough is first opened, and only
        # changed here (/add, /card edit, /card update). Editing a card file
        # or /bake changes the original, which new playthroughs start from.
        # The originals as the story pack has them now stay in
        # `original_cards`. A character new to the story gets a copy the
        # first time a playthrough opens after they were added.
        self.original_cards = {profile["name"]: copy.deepcopy(profile)
                               for profile in [*story["characters"], story["user_character"]]}
        self.cards = {name: profile for name, profile in (settings.get("cards") or {}).items()
                      if isinstance(profile, dict)}
        self.new_card_copies = [name for name in self.original_cards if name not in self.cards]
        for name in self.new_card_copies:
            self.cards[name] = copy.deepcopy(self.original_cards[name])
        for profile in story["characters"]:
            copied = copy.deepcopy(self.cards[profile["name"]])
            profile.clear()
            profile.update(copied)
        story["user_character"] = copy.deepcopy(self.cards[story["user_character"]["name"]])
        # The AI characters as they are in this playthrough: their copied
        # cards plus how they've developed here (character_arcs.py). The
        # copies as they stand stay in `card_profiles`. Everything below
        # shares these dicts, which _apply_arcs updates in place.
        self.characters = story["characters"]
        self.card_profiles = {profile["name"]: copy.deepcopy(profile) for profile in self.characters}
        self.character_names = [profile["name"] for profile in self.characters]
        self.arc_warnings = []
        self.user_character = story["user_character"]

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
        # This playthrough's starting version of the characters: changes made
        # before turn 1 ({name: change list}), the base its development
        # builds on. And its named save points (save_point()).
        self.start_changes = dict(settings.get("start_changes") or {})
        self.save_points = list(settings.get("save_points") or [])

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
        # Moods, aims and the change ledger (character_state.py).
        state_settings = story["settings"].get("character_state") or {}
        self.track_moods = bool(state_settings.get("moods", True))
        self.track_changes = bool(state_settings.get("evolve", True))
        self.initiative = bool(state_settings.get("initiative", True))
        # Meanwhile cut-aways: a character away from the user acting on their
        # aim (Eric, Dec 8: shown in full). /meanwhile turns them off.
        self.meanwhile = bool(settings.get("meanwhile", True))
        self.character_state = CharacterState(story["characters"], self.user_character)
        self._initiative = None   # (name, reason) of the Meanwhile batch running now
        self._pending_meanwhile = None   # (name, place, reason) the router chose on /continue
        self._reload()
        if self.new_card_copies:
            self._save_settings()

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
            # Threads from before character state start with nobody's mood set.
            self.character_state.restore(self.history[-1].get("character_state"), len(self.history))
        else:
            self.scene_manager.reset()
            self.agency.reset()
            self.relationships.reset()
            self.character_state.reset()
        self.memory.restore(self.history)
        self._router_aims()

    def _apply_arcs(self):
        """Put this playthrough's character development on top of the cards.
        The profile dicts are updated in place, so the router, agency and
        relationships see the same version."""
        arcs = self.store.load_arcs(self.thread_id)
        self.arc_warnings = []
        for profile in self.characters:
            name = profile["name"]
            changes = self._changes_in_force(arcs, name)
            evolved, warnings = character_arcs.evolve_profile(self.card_profiles[name], changes)
            self.arc_warnings += [f"{name}: {warning}" for warning in warnings]
            profile.clear()
            profile.update(evolved)
        self.turn_router.goals = {
            profile["name"]: list(profile.get("goals") or []) for profile in self.characters
        }

    def _router_aims(self):
        """What each character is set on now, and their reasons to act, for
        the router (initiative: a character with a reason speaks up when it
        goes quiet, or acts when nobody has anything to say on /continue)."""
        self.turn_router.aims = self.character_state.aims() if self.initiative else {}
        self.turn_router.reasons = self._reasons_to_act() if self.initiative else {}

    def _reasons_to_act(self):
        """{name: [reasons]}, strongest first, at most REASONS_SHOWN each:
        what the character is set on (character_state.py), open promises
        they made or are waiting on, open feelings strong enough to act on
        (memory.py's emotional layer: "feels hurt by Maddie, strongly", with
        its strength in the prompts' words; a changed view is not an urge),
        an important recent memory that involves them
        (only what they know), then their goals. Python gathers them; the
        router decides whether one moves someone now."""
        known = self.memory.active() if self.remember else []
        day = self.memory.day
        reasons = {}
        for name in self.character_names:
            lines = []
            aim = self.character_state.aim(name)
            if aim:
                lines.append(f"set on: {aim}")
            mine = [m for m in known if name in m["knowers"] and m.get("layer", "episodic") == "episodic"
                    and m["kind"] != "summary"]
            felt = [(row, now) for row, now in self.memory.feelings(name, rows=known, limit=len(known),
                                                                     least=feeling_rules.REASON)
                    if not feeling_rules.is_view(row["attribute"])][:FEELING_REASONS]
            for memory in mine:
                if memory["kind"] != "promise" or memory["status"] != "open":
                    continue
                if first_named(memory["text"], self.memory.people) == name:
                    lines.append(f"promised: {memory['text']}")
                elif name in memory["participants"]:
                    lines.append(f"waiting on a promise: {memory['text']}")
            lines += [f"feels {row['attribute']} {row['subject']}"
                      f"{feeling_rules.STRENGTH_WORDS.get(max(1, min(5, now)), '')}: {row['text']}"
                      for row, now in felt]
            recent = [m for m in mine if m["kind"] != "promise" and name in m["participants"]
                      and m["importance"] >= 4 and day - m["story_day"] <= MIND_DAYS]
            if recent:
                lines.append(f"remembers: {recent[-1]['text']}")
            lines += [f"goal: {goal}" for goal in self.profile(name).get("goals") or []]
            reasons[name] = [_clip(line, REASON_LIMIT) for line in lines[:REASONS_SHOWN]]
        return reasons

    def _initiative_away(self, turn):
        """{name: {"place", "reasons"}}: the characters away from the user
        who may act off-screen now (initiative and Meanwhile on, the user
        placed, the caps allow, and they have a reason to act)."""
        if not (self.initiative and self.meanwhile) or not self.history:
            return {}
        if self.scene_manager.active_location() is None:
            return {}   # while the user isn't placed, everyone is together
        away = self._away()
        reasons = self.turn_router.reasons
        names = self.character_state.meanwhile_candidates(away, self.memory.day, turn, reasons)
        return {name: {"place": away[name],
                       "reasons": reasons.get(name) or [f"set on: {self.character_state.aim(name)}"]}
                for name in names}

    def _scene_initiative(self, eligible, turn):
        """{name: reason}: the characters here whose own reason to act bears
        on the scene now (Eric, Dec 8: initiative also runs when it's
        relevant to the scene, not only on /continue). Python's check, on a
        user turn: an aim, a promise or an open feeling that names someone
        here (the user included), or any of those or an important memory
        that names this place, shares a word with the last two messages or
        with what a time skip found them doing here. Card goals never count.
        The router's reading may name one of them (turn_router.py); they
        speak once whoever the user spoke to has. character_state.py spaces
        them out: INITIATIVE_GAP user turns for one character,
        INITIATIVE_ANY_GAP for anyone."""
        if not (self.initiative and self.history):
            return {}
        user = self.user_character["name"]
        people = self.character_names + [user]
        place = self.scene_manager.active_location() or ""
        talk = _stems(" ".join(segment["text"] for entry in self.history[-2:] for segment in entry["segments"]),
                      people)
        found = {}
        for name in eligible:
            if name not in self.character_names or not self.character_state.initiative_ready(name, turn):
                continue
            others = [person for person in eligible + [user] if person != name]
            doing = self.character_state.doing(name)
            near = talk | (_stems(doing, people) if doing and doing != "asleep" else set())
            for reason in self.turn_router.reasons.get(name) or []:
                if not reason.startswith(SCENE_REASONS):
                    continue
                text = reason.split(":", 1)[1]
                named = not reason.startswith("remembers:") and self.scene_manager._names_in(reason, others)
                if named or (place and self.scene_manager._named_in(place, text)) or _stems(text, people) & near:
                    found[name] = reason
                    break
        return found

    # ----- character development (character_arcs.py) -------------------------

    def card_profile(self, name):
        """`name` as this playthrough's copy of the card describes them,
        before the changes made in it."""
        return self.card_profiles[name]

    def original_card(self, name):
        """`name`'s card as the story pack has it now (what new playthroughs
        start from), or None if they're no longer in the story."""
        return self.original_cards.get(name)

    def card_differences(self, name):
        """The fields where the story's card for `name` now differs from this
        playthrough's copy: [(field, copy's value, card's value)]."""
        original = self.original_cards.get(name)
        if original is None:
            return []
        return card_edits.field_differences(self.cards.get(name) or {}, original)

    def update_card_copy(self, name, fields):
        """Take `fields` (from card_differences) of the story's card into this
        playthrough's copy of `name`. The changes made in this playthrough
        stay on top; any that no longer fit show up in `arc_warnings`. Not
        undone by /undo. Returns the fields taken."""
        original = self.original_cards.get(name)
        if original is None or name not in self.cards:
            raise ValueError(f"{name} has no card in this story.")
        copied = self.cards[name]
        for field in fields:
            card_edits.set_field(copied, field, card_edits.get_field(original, field))
        self._set_card_copy(name, copied)
        return list(fields)

    def edit_card_copy(self, name, edited):
        """Make `edited` (the whole profile, as /card edit wrote it out and you
        changed it) `name`'s profile in this playthrough. What the change
        list covers (the text fields, the lists, relationship notes and
        trust) becomes changes made in this playthrough: from the next
        message on, and /undo takes them back with the turn (before turn 1,
        starting changes). Anything else (age, routine, arc, details …) is
        written into this playthrough's copy of the card. Returns
        (changes, copied_fields)."""
        if name not in self.cards:
            raise ValueError(f"{name} has no card in this story.")
        if name == self.user_character["name"]:
            current = self.cards[name]
        else:
            current = self.profile(name)
        changes, other = card_edits.changes_between(current, edited)
        if name == self.user_character["name"]:
            # You aren't changed by the story: the whole edit goes in the copy.
            copied = copy.deepcopy(edited)
            copied["name"] = name
            self._set_card_copy(name, copied)
            return [], card_edits.field_differences(current, copied)
        copied_fields = []
        if other:
            copied = self.cards[name]
            for field, before, value in other:
                entry = card_edits.get_field(copied, field)
                if field.startswith(card_edits.RELATIONSHIP_PREFIX) and isinstance(before, dict) \
                        and isinstance(value, dict) and isinstance(entry, dict):
                    # Only the keys the change list can't hold (warmth …).
                    for key in before:
                        if key not in value:
                            entry.pop(key, None)
                    entry.update(value)
                    value = entry
                card_edits.set_field(copied, field, value)
                copied_fields.append(field)
            self._set_card_copy(name, copied)
        if changes:
            self.accept_arc_changes(name, changes)
        return changes, copied_fields

    def _set_card_copy(self, name, profile):
        profile = copy.deepcopy(profile)
        self.cards[name] = profile
        if name == self.user_character["name"]:
            self.user_character.clear()
            self.user_character.update(copy.deepcopy(profile))
        else:
            self.card_profiles[name] = copy.deepcopy(profile)
        self._save_settings()
        self._apply_arcs()

    def profile(self, name):
        """`name` as they are now, in this playthrough."""
        return next(profile for profile in self.characters if profile["name"] == name)

    def arc_changes(self, name):
        return self._changes_in_force(self.store.load_arcs(self.thread_id), name)

    def _changes_in_force(self, arcs, name):
        """`name`'s change list in this playthrough: the latest snapshot, or
        the starting changes before the first one. Every snapshot starts
        from the list in force, so it already holds the starting changes."""
        if name in arcs:
            return arcs[name].get("changes") or []
        return self.start_changes.get(name) or []

    def remembered(self, name):
        """What `name` remembers, for /evolve (empty if memory is off)."""
        if not self.remember:
            return []
        return character_arcs.remembered_lines(self.store.load_memories(self.thread_id), name)

    def accept_arc_changes(self, name, accepted):
        """Make accepted /evolve changes part of `name` in this playthrough,
        from the next message on. They hang off the newest message, so undo
        takes them back with it. Before turn 1 they become the playthrough's
        starting changes instead, which stay for the whole playthrough.
        Returns the character's new change list."""
        if not self.history:
            changes = character_arcs.add_changes(
                self.card_profiles[name], self.arc_changes(name), accepted)
            self.start_changes[name] = changes
            self._save_settings()
            self._apply_arcs()
            return changes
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
        # The change ledger proposes at the end of the batch (character_state.py).
        # Kept in the state, so a retried batch proposes again.
        self.character_state.state["milestone"] = reason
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
            "meanwhile": self.meanwhile,
        }
        if self._narrator_override is not None:
            settings["narrator"] = self._narrator_override
        if self.start_changes:
            settings["start_changes"] = self.start_changes
        if self.save_points:
            settings["save_points"] = self.save_points
        settings["cards"] = self.cards
        self.store.update_thread_settings(self.thread_id, settings)

    # ----- saved playthroughs -------------------------------------------------

    def rename(self, title):
        title = " ".join(str(title).split())
        if not title:
            raise ValueError("A playthrough needs a name.")
        self.store.rename_thread(self.thread_id, title)
        self.thread_title = title

    def live_save_points(self):
        """Save points whose message is still in the story, oldest first.
        /undo past one removes it (message ids are never reused)."""
        ids = {entry["id"] for entry in self.history}
        return [point for point in self.save_points if point.get("message_id") in ids]

    def save_point(self, label):
        """Name the story as it stands now, to come back to with
        restore_point(). Saving a name again moves it here. Returns it."""
        label = " ".join(str(label).split())
        if not label:
            raise ValueError("A save point needs a name.")
        if not self.history:
            raise ValueError("There is nothing to save yet: the story hasn't started.")
        point = {"label": label, "turn": self.current_turn, "day": self.memory.day,
                 "message_id": self.history[-1]["id"]}
        self.save_points = [p for p in self.live_save_points()
                            if p["label"].casefold() != label.casefold()] + [point]
        self._save_settings()
        return point

    def find_save_point(self, label):
        wanted = " ".join(str(label).split()).casefold()
        return next((p for p in reversed(self.live_save_points())
                     if p["label"].casefold() == wanted), None)

    def restore_point(self, label, title=None):
        """Copy this playthrough as it stood at a save point into a new one
        (this one is unchanged). Returns the new thread id."""
        point = self.find_save_point(label)
        if point is None:
            raise ValueError(f"No save point called '{label}'.")
        title = title or f"{self.thread_title} ({point['label']})"
        return self.store.fork_thread(self.thread_id, title=title, up_to_message=point["message_id"])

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
        character_state = self.character_state.snapshot()
        message_id = self.store.add_message(
            self.thread_id, turn, batch, speaker, message_type,
            segments, scene_state, tier, focus_location, agency_state, relationship_state,
            memory_state, record, character_state,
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
            "character_state": character_state,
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
        record = latest.get("perception") or {}
        called = record.get("delivery") == perception.CALL and record.get("to") or []
        reached = [
            name for name in self.character_names
            if (name in eligible_names and found.get(name) in perception.HEARS)
            or (found.get(name) == perception.HEARD and name in addressable_names
                and people.get(name, {}).get("participation") == "available"
                # Someone listening at a door is there in secret: they hear, they don't answer, unless called.
                and (not people.get(name, {}).get("listening") or name in called))
        ]
        if carry_on and not reached:
            reached = [name for name in eligible_names
                       if people.get(name, {}).get("participation") == "available"]
        callable_ = [name for name in addressable_names
                     if (found.get(name) in perception.HEARS
                         and (not people.get(name, {}).get("listening") or name in called))
                     or name in reached]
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

    def _open_choice(self):
        """(name, quote, answered): who the user's latest message, or a
        reply since, invited to make a choice of their own and hasn't
        answered yet (choice_invite.open_invitation; Eric, Dec 10); None
        when nobody was. Needs initiative on."""
        if not self.initiative:
            return None
        start = next((index for index in range(len(self.history) - 1, -1, -1)
                      if self.history[index]["message_type"] == "user"), None)
        if start is None:
            return None
        entries = self.history[start:]
        names = {profile["name"]: profile.get("aliases", []) for profile in self.characters}
        return choice_invite.open_invitation(
            entries, names, lambda index: [entry["speaker"] for entry in entries[index + 1:]])

    def _choice_reasons(self, name):
        """Up to two of `name`'s own reasons to act (aims, promises,
        feelings, goals), for a choice they've been asked to make."""
        return list((self.turn_router.reasons.get(name) or [])[:2])

    def _seat_hint(self, name, quote):
        """For a choice of where to sit in a car ("*Bonnie decides where to
        sit*"): the free seats to pick from, or "" (car_seats.py)."""
        place = self.scene_manager.location_of(name)
        rows = car_seats.layout(place, self.scene_manager.places) if place else None
        if not rows or not re.search(r"\b(?:sit|sits|seat|seats|ride|front|back|shotgun)\b", quote, re.IGNORECASE):
            return ""
        taken = {seat for other, seat in self.scene_manager.seating(place).items() if seat and other != name}
        free = [f"{seat} ({row} row)" for row, seats in rows.items() for seat in seats if seat not in taken]
        if not free:
            return ""
        return (f"The free seats: {', '.join(free)}. Show {name} taking one, in words that name it "
                "(\"slides into the passenger seat\", \"climbs into the back, behind the driver\").")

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
        name = (card or {}).get("name")
        own = [text(e) for e in self.history if e["message_type"] != "user" and name
               and (e["speaker"] == name or any(s.get("voice") == name for s in e["segments"]))]
        borrowed = [tic for other in self.story["characters"] if other.get("name") != name
                    for tic in tics(other.get("speech_style", ""))]
        return overused_words(ai, exempt, signature, own=own,
                              own_tics=tics((card or {}).get("speech_style", "")), borrowed=borrowed)

    def _emit_motifs(self):
        """Error 76 (Eric, Dec 10): the phrases and words the replies keep
        coming back to over the last 20 turns, with who said them, for
        /debug. A measure only (motif_guard.motif_report)."""
        def text(entry):
            return " ".join(segment["text"] for segment in entry["segments"])

        exempt = " ".join([
            *(c["name"] for c in self.story["characters"]), self.user_character["name"],
            *supporting_names(self.story["settings"]), *self.scene_manager.known_locations(),
        ])
        entries = [(e["message_type"], e["speaker"], text(e)) for e in self.history]
        found = motif_report(entries, exempt)
        if found:
            self._emit("motifs", turns=REPORT_TURNS, motifs=found)

    def _tics_to_cut(self, overused):
        """The verbal tics among `overused` (any card's quoted speech-style
        words): strip_tics cuts them where they're only tagged on."""
        every = {tic for card in self.story["characters"] for tic in tics(card.get("speech_style", ""))}
        return [word for word in overused or () if word.lower() in every]

    def _cut_tics(self, speaker, segments, overused):
        words = self._tics_to_cut(overused)
        segments, cuts = strip_tics(segments, words)
        if cuts:
            self._emit("cleanup", speaker=speaker, narration=0, removed=0, first_person=0,
                       tics=cuts, words=words)
        return segments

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
        # Error 77 (Eric, Dec 10): only supporting cast the user has brought
        # up in this scene; a character naming someone else's friend doesn't
        # bring her in (live, dec10c: Priya "waiting in the living room").
        _, here = self._side_cast_in_scene()
        supporting = (
            [person for person in self.story["settings"].get("supporting_cast") or []
             if person["name"] in here]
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

    def _scene_entries(self):
        """The messages of the user's current scene: since the user came to
        the building they're in now (by the scene state saved with each user
        message). Error 77: what was brought into the scene is counted from
        there."""
        user = self.user_character["name"]
        def building(location):
            parts = stage.place_parts(location) if location else []
            return parts[0] if parts else None
        here = building(self.scene_manager.location_of(user))
        start = 0
        for index in range(len(self.history) - 1, -1, -1):
            state = (self.history[index].get("scene_state") or {}).get("characters") or {}
            if user in state and building(state[user].get("location")) != here:
                start = index + 1
                break
        return self.history[start:]

    def _side_cast_in_scene(self):
        """Error 77 (Eric, Dec 10): ({name}, {name}) of the supporting cast
        the user has brought up in this scene (they may be talked about), and
        of those brought in (shown here in the user's narration, or who have
        spoken here). Anyone else of the supporting cast isn't part of the
        scene: not named, not placed here, not spoken for."""
        named, here = set(), set()
        cast = self.story["settings"].get("supporting_cast") or []
        for entry in self._scene_entries():
            for segment in entry["segments"]:
                if segment.get("voice") in {person["name"] for person in cast}:
                    named.add(segment["voice"])
                    here.add(segment["voice"])
                if entry["message_type"] != "user":
                    continue
                for person in mentioned_supporting({"supporting_cast": cast}, segment["text"]):
                    named.add(person["name"])
                    labels = [person["name"], person["name"].split()[0], *person.get("aliases", [])]
                    if segment.get("type") != "narration" and any(
                            re.search(rf"(?:^|[.!?]\s+|[\"“]){re.escape(label)}\s*,|,\s*{re.escape(label)}\s*[.!?]",
                                      segment["text"]) for label in labels):
                        # Spoken to by name ("Priya, are you coming?"): brought in.
                        # Only talked about ("Is Priya coming?"): not (live, dec10g:
                        # the narrator answered for Priya, who wasn't there).
                        here.add(person["name"])
                    if segment.get("type") == "narration" and any(
                            absence_guard.placed_here(sentence, label, True)
                            for sentence in split_sentences(segment["text"]) or [segment["text"]]
                            for label in [person["name"], person["name"].split()[0], *person.get("aliases", [])]):
                        here.add(person["name"])
        return named, here

    def _absent_for(self, speaker, focus_location=None):
        """Who `speaker` must not treat as present (absence_guard.py), as
        ({name: aliases} away, side cast out of the scene, side cast only
        talked about). Played characters count as here when they're in the
        speaker's building; with no location on record, nobody is away."""
        user = self.user_character["name"]
        cast = self.story["settings"].get("supporting_cast") or []
        aliases = {person["name"]: person.get("aliases", []) for person in cast}
        named, here = self._side_cast_in_scene() if focus_location is None else (set(), set())
        # Error 89 (Eric, Dec 10): story.json can let the characters talk
        # about a side character who isn't here ("before Coach sees us"),
        # as about Bonnie, Maddie and Malik; still not placed here.
        talkable = {person["name"] for person in cast if person.get("talked_about_when_absent")}
        side_out = {name: aliases[name] for name in aliases
                    if name not in named and name not in talkable and name != speaker}
        side_away = {name: aliases[name] for name in aliases
                     if (name in named or name in talkable) and name not in here and name != speaker}
        where = focus_location or self.scene_manager.location_of(
            speaker if speaker in self.character_names else user)
        away = {}
        if where:
            building = stage.place_parts(where)[:1]
            for name in self.character_names:
                if name == speaker:
                    continue
                theirs = self.scene_manager.location_of(name)
                if not theirs or stage.place_parts(theirs)[:1] != building:
                    profile = next((c for c in self.characters if c["name"] == name), {})
                    away[name] = profile.get("aliases", [])
        return away, side_out, side_away

    def _not_here_note(self, speaker, focus_location=None):
        """Error 77, option b (Eric, Dec 10): the scene state says who isn't
        here, so the model doesn't bring them in."""
        away, side_out, side_away = self._absent_for(speaker, focus_location)
        lines = []
        if away:
            lines.append(
                f"NOT HERE: {', '.join(away)}. They can be talked about, but they aren't in this place: "
                "they don't hear what's said here, and nobody describes them here, has them speak or act "
                "here, or says they're nearby (waiting, in the next room, outside).")
        if side_away:
            named, _ = self._side_cast_in_scene() if focus_location is None else (set(), set())
            brought = [name for name in side_away if name in named]
            others = [name for name in side_away if name not in named]
            if brought:
                lines.append(
                    f"ALSO NOT HERE: {', '.join(brought)} (supporting cast {self.user_character['name']} "
                    "brought up). They can be talked about, not placed here or spoken for.")
            if others:
                lines.append(
                    f"ALSO NOT HERE: {', '.join(others)} (supporting cast). They can be talked about, "
                    "not placed here or spoken for.")
        if side_out:
            lines.append(
                f"NOT IN THIS SCENE: {', '.join(side_out)} (supporting cast). Don't mention them, "
                "place them here or speak for them.")
        return "\n".join(lines)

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
            if not str(role_label or "").strip():
                return None
            role = walk_ons.one_off_role(role_label)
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
            # The voice given to another side character by name (error 50).
            segments, _, removed = name_the_voice(segments, voice_labels, self._side_names())
            report["removed"] += removed
        segments, report["first_person"] = third_person(
            segments, speaker, pronouns.get(speaker, ""),
            {label: value for label, value in pronouns.items() if label != speaker},
            present=self.story["settings"]["narration"]["tense"] == "present",
        )
        segments, report["second_person"] = self._second_person(segments, speaker)
        segments, report["foreign"] = strip_foreign(segments)
        if report["narration"] or report["removed"] or report["first_person"] or report["second_person"] \
                or report["foreign"]:
            self._emit("cleanup", speaker=speaker, narration=report["narration"],
                       removed=report["removed"], first_person=report["first_person"],
                       second_person=report["second_person"], foreign=report["foreign"])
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
        # A message only part of which was whispered counts as its two parts
        # (perception.split, error 48).
        heard = [
            (part["speaker"], [
                {**segment, "user": True} if part["message_type"] == "user" else segment
                for segment in part["segments"]
            ], self._hearers(part))
            for entry in self.recent_messages(SECRET_WINDOW)
            for part in perception.split(entry)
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

        def part_leaks(reply):
            # Each part of the reply against the people its words reach: a
            # line whispered to someone in on the secret isn't a slip (error 48).
            found, seen = [], set()
            for part, listeners in self._draft_parts(speaker, reply, focus_location, present):
                for leak in find_leaks(part, who, facts, listeners, heard, memories, people):
                    if leak[0] not in seen:
                        seen.add(leak[0])
                        found.append(leak)
            return found

        own_conditions = [c["name"] for c in character_profile.get("conditions") or ()]
        # Error 77 (Eric, Dec 10): someone absent treated as present, or a
        # supporting character who isn't part of the scene brought up. Found
        # with the mix-ups (kinds "away" and "side"), so they share the one
        # regeneration and then the cut.
        away, side_out, side_away = self._absent_for(who, focus_location)
        # In a car (Eric, Dec 10): touching only within a row (car_seats.py).
        car_rows = self.scene_manager.rows_in_car(self.scene_manager.location_of(who)) \
            if who in self.character_names and focus_location is None else {}
        everyone = {profile["name"]: profile.get("aliases", []) for profile in self.characters}
        everyone[user_name] = self.user_character.get("aliases", [])

        def problems(reply):
            absent = [(sentence, None, name, kind) for sentence, name, kind
                      in absence_guard.find_absent(reply, who, away, side_out, side_away)]
            if car_rows:
                absent += [(sentence, None, f"{actor} and {target}", "reach") for sentence, actor, target
                           in car_seats.find_reach(reply, who, car_rows, everyone)
                           if sentence not in {line for line, _, _, _ in absent}]
            mixups = find_mixups(reply, who, facts, people, own_conditions, heard, memories)
            taken = {line for line, _, _, _ in mixups}
            return (
                find_echoes(reply, earlier, openers, voice_lines),
                find_user_control(reply, user_name, latest, user_pronouns, nearby),
                part_leaks(reply),
                self._narrated_leaks(reply, heard, memories),
                mixups + [item for item in absent if item[0] not in taken],
            )

        def report(echoes, control, leaks, narrated, mixed, action):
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
            reach = [item for item in mixed if item[3] == "reach"]
            mixups = [item for item in mixed if item[3] not in absence_guard.KINDS and item[3] != "reach"]
            absent = [item for item in mixed if item[3] in absence_guard.KINDS]
            if reach:
                self._emit("reach", speaker=who, lines=[s for s, _, _, _ in reach],
                           pairs=[pair for _, _, pair, _ in reach], action=action)
            if mixups:
                self._emit("mixup", speaker=who, lines=[s for s, _, _, _ in mixups],
                           owners=[owner for _, _, owner, _ in mixups],
                           kinds=[kind for _, _, _, kind in mixups], action=action)
            if absent:
                self._emit("absent", speaker=who, lines=[s for s, _, _, _ in absent],
                           names=[name for _, _, name, _ in absent],
                           kinds=[kind for _, _, _, kind in absent], action=action)

        echoes, control, leaks, narrated, mixed = problems(segments)
        if not echoes and not control and not leaks and not narrated and not mixed:
            return segments
        report(echoes, control, leaks, narrated, mixed, "retried")
        retry = produce(
            [s for s, _ in echoes] or None, control or None,
            [(s, people) for s, _, people in leaks] or None,
            [s for s, _, _ in narrated] or None,
            [(s, owner, kind) for s, _, owner, kind in mixed] or None,
        )
        if retry:
            echoes, control, leaks, narrated, mixed = problems(retry)
            if not echoes and not control and not leaks and not narrated and not mixed:
                return retry
            segments = retry
        report(echoes, control, leaks, narrated, mixed, "removed")

        def cut(reply, echoes, control, leaks, narrated, mixed):
            mixed_lines = [s for s, _, _, _ in mixed]
            reply = remove_sentences(reply, [s for s, _ in echoes] + [s for s, _, _ in leaks] + mixed_lines)
            return drop_bare_tags(remove_narration(
                reply, list(control) + [s for s, _, _ in narrated] + mixed_lines))

        def spoken(reply):
            return any(segment.get("type") == "dialogue" for segment in reply or ())

        had_words = spoken(segments)
        result = cut(segments, echoes, control, leaks, narrated, mixed)
        if result and had_words and not spoken(result):
            # Error 51 (Eric, Dec 9): a reply cut to nothing but narration is
            # regenerated once more, naming the cut lines; if that one is cut
            # to narration too, the batch ends rather than saving a wordless
            # reply that the narrator then answers for (live, dec10c turn 37:
            # Bonnie, asked to call over to the kitchen, was left a shrug,
            # and her next reply answered that request a turn late).
            self._emit("notice", text=f"{speaker}'s reply was cut to narration only; regenerating once more.")
            again = produce(
                [s for s, _ in echoes] or None, control or None,
                [(s, people) for s, _, people in leaks] or None,
                [s for s, _, _ in narrated] or None,
                [(s, owner, kind) for s, _, owner, kind in mixed] or None,
            )
            if not again:
                return []
            found = problems(again)
            if any(found):
                report(*found, "removed")
                again = cut(again, *found)
            return again if spoken(again) else []
        return result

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

    def _draft_parts(self, speaker, segments, focus_location, present):
        """[(segments, the people who would catch their words)] for a draft
        reply: one part, or two when only part of it is whispered (error 48)."""
        entry = {"speaker": speaker, "segments": segments, "message_type": "character",
                 "focus_location": focus_location}
        entry["perception"] = self._perceive(entry, self.scene_manager.snapshot(), None, self._carry_history())
        parts = []
        for part in perception.split(entry):
            audience = part["perception"]["audience"]
            parts.append((part["segments"],
                          [name for name, level in audience.items() if level in perception.HEARS] or list(present)))
        return parts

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

    def _run_response_batch(self, turn, batch, think=None, focus_location=None, carry_on=False):
        """Dynamically select and generate up to three distinct speakers.

        The tier and focus are fixed from the first routing decision so
        response length stays consistent within a batch. `focus_location`
        runs the batch as an off-screen scene at that place. `carry_on` marks
        a /continue (so do batches after the first in a turn).
        """
        think = self.thinking if think is None else think
        user_name = self.user_character["name"]
        profile_by_name = {profile["name"]: profile for profile in self.characters}
        used_this_batch = []
        tier = focus = None
        max_speakers = MAX_RESPONSES_PER_BATCH
        carry_on = carry_on or batch > 1
        self._router_aims()   # memories and aims change between batches
        # Initiative (Eric, Dec 8): on /continue with the user, a character
        # away may act off-screen if nobody here has anything to say.
        away = self._initiative_away(turn) if carry_on and focus_location is None and not self._initiative \
            else {}
        lead = None   # (name, reason, pick): a character here taking the lead from their own reasons
        # On a user turn: {name: reason} for the characters here whose own
        # reason bears on the scene (Eric, Dec 8), set at the first pick.
        relevant = None

        while len(used_this_batch) < max_speakers:
            in_scene, callable_names = self.scene_manager.eligible_characters(focus_location)
            # Only people who caught the latest message's words can answer
            # (perception.py); anyone else needs a call.
            eligible_names, addressable_names = self._reachable(in_scene, callable_names, focus_location,
                                                                carry_on=carry_on)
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
            if relevant is None:
                # On /continue too (Python's own use, below): the router reads
                # it only on a user turn.
                relevant = self._scene_initiative(eligible_names, turn) \
                    if focus_location is None and not self._initiative else {}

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
                    # /continue, and batches after the first in a turn.
                    carry_on=carry_on,
                    recent_speakers=self._recent_speakers(),
                    last_reply=self._last_reply(used_this_batch),
                    think=think,
                    reuse_reading=reuse,
                    away=away if not used_this_batch else None,
                    relevant=relevant,
                )

            decision = decide(eligible_names, callable_names if open_delivery else addressable_names)
            if open_delivery:
                changed = self._refine_user_perception(getattr(self.turn_router, "reading", None))
                eligible_names, addressable_names = self._reachable(in_scene, callable_names, focus_location,
                                                                    carry_on=carry_on)
                picked = decision["next_speaker"]
                if changed or (picked in self.character_names
                               and picked not in eligible_names + addressable_names):
                    decision = decide(eligible_names, addressable_names, reuse=True)
            if first_reply:
                self._emit("perception", speaker=user_name, record=self.history[-1].get("perception"))
                if decision["next_speaker"] == END_INTERACTION:
                    self._notice_unheard()
            if decision.get("meanwhile") in away and not used_this_batch:
                # Nobody here had anything to say: someone away acts where
                # they are. continue_conversation runs the cut-away.
                name = decision["meanwhile"]
                self._pending_meanwhile = (name, away[name]["place"], away[name]["reasons"][0])
                return
            if self._initiative and not used_this_batch and self._initiative[0] in eligible_names:
                # A Meanwhile cut-away opens with the character acting on their
                # reason: Python's pick, whatever the reading says.
                name, why = self._initiative
                decision = {**decision, "next_speaker": name, "voice": None, "walk_on": None,
                            "reason": f"Meanwhile: {name} acts on {why}"}
            elif decision.get("initiative") and carry_on and not used_this_batch \
                    and decision["next_speaker"] in self.character_names:
                name = decision["next_speaker"]
                why = (self.turn_router.reasons.get(name) or [f"goal: {g}" for g in
                                                              self.profile(name).get("goals") or []] or [""])[0]
                if why:
                    lead = (name, why, 0)
                    decision = {**decision, "reason": f"Nobody had anything to add; {name} takes the lead: {why}"}
            elif decision.get("initiative") and not carry_on and decision["next_speaker"] in relevant:
                # A user turn: their own reason bears on the scene.
                name = decision["next_speaker"]
                lead = (name, relevant[name], len(used_this_batch))
                decision = {**decision, "reason": f"{name} acts on a reason that bears on this scene: "
                                                  f"{relevant[name]}"}
            elif lead is None and relevant and used_this_batch and focus_location is None \
                    and not self._initiative:
                # Python's part (dec9e): once someone has answered, a character
                # the router picks anyway, whose own reason bears on the scene,
                # speaks with it; and when the reading names nobody, the one
                # with a strong reason (an aim, a promise, a feeling) who hasn't
                # spoken gets the last line, if the scene has room.
                picked = decision["next_speaker"]
                strong = [name for name, reason in relevant.items() if reason.startswith(STRONG_REASONS)
                          and name in eligible_names and name not in used_this_batch]
                if picked in relevant and picked not in used_this_batch:
                    lead = (picked, relevant[picked], len(used_this_batch), "scene")
                    decision = {**decision, "reason": f"{picked} acts on a reason that bears on this scene: "
                                                      f"{relevant[picked]}"}
                elif picked == END_INTERACTION and strong and tier is not None \
                        and len(used_this_batch) < max_speakers:
                    name = strong[0]
                    lead = (name, relevant[name], len(used_this_batch), "scene")
                    decision = {**decision, "next_speaker": name, "voice": None, "walk_on": None,
                                "reason": f"{name} acts on a reason that bears on this scene: {relevant[name]}"}

            # Invited to choose (Eric, Dec 10): "*Bonnie decides*", "Maddie,
            # what do you want to order?". Python's pick: the one asked
            # answers next, if they can hear it, and makes a choice of their own.
            invite = self._open_choice() if focus_location is None and not self._initiative else None
            if invite and invite[0] in eligible_names \
                    and decision["next_speaker"] != invite[0]:
                decision = {**decision, "next_speaker": invite[0], "voice": None, "walk_on": None,
                            "reason": f"{invite[0]} was asked to choose: {invite[1]}"}
                lead = None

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
                if self._initiative and focus_location is not None:
                    max_speakers = min(max_speakers, MEANWHILE_SPEAKERS)
                self._emit(
                    "batch_status", turn=turn, tier=tier, focus=focus, source=source,
                    thinking=think, location=focus_location,
                )
                if focus_location is None:
                    self._emit_motifs()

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
                    model = llm_client.INTIMATE_MODEL   # read now: /model can change it
                intimate_section = intimacy.section(
                    mode, speaker, people_here, user_name, narrator=is_narrator, reason=why, ages=ages,
                    detailed=think)
            # With thinking on, a character's intimate turn is the longer one.
            profile = build_profile(tier, profile_focus, narrator=is_narrator, detailed=think)
            # ... written straight out: live (dec10b) the thinking itself ran
            # out of tokens on every one (6,700 of them, about 3 minutes), so
            # the reply always came from the retry without it.
            reply_think = think and not profile.get("words")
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
                state_note = None
                memories = self.memory.narrator_block(
                    people_here, place, seen, self.scene_manager.same_place,
                    offscreen=focus_location is not None,
                ) if self.remember else None
                scene_text = self.scene_manager.describe_for(
                    user_name if focus_location is None else None, focus_location)
                not_here = self._not_here_note(voiced["name"] if voiced else user_name, focus_location)
                if not_here:
                    scene_text += "\n" + not_here   # error 77, option b
                setting_note = self._setting(focus_location or self.scene_manager.location_of(user_name))
                details_note = None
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
                # Mood, aim and changes in progress (character_state.py).
                state_note = self.character_state.block(speaker, stalled)
                scene_text = self.scene_manager.describe_for(speaker, focus_location)
                not_here = self._not_here_note(speaker, focus_location)
                if not_here:
                    scene_text += "\n" + not_here   # error 77, option b
                setting_note = self._setting(self.scene_manager.location_of(speaker) or focus_location)
                details_note = self._details(speaker)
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
            if overused:
                self._emit("overused", speaker=voiced["name"] if voiced else speaker, words=overused)
            if focus_location is not None:
                chosen = self._initiative if not used_this_batch else None
            else:
                chosen = lead if lead and lead[2] == len(used_this_batch) else None
            initiative = chosen[1] if chosen and chosen[0] == speaker else None
            initiative_mode = chosen[3] if chosen and len(chosen) > 3 else ("lead" if carry_on else "scene")
            choice = None
            if not voiced and speaker in self.character_names and choice_invite.asked(invite, speaker):
                # Their own choice, from the scene and their own reasons.
                choice = (invite[1], self._choice_reasons(speaker), self._seat_hint(speaker, invite[1]))
                initiative = None
                self._emit("choice", speaker=speaker, quote=invite[1], reasons=choice[1])

            def produce(avoid=None, took_control=None, leaked=None, narrated=None, mixed=None, no_pick=None):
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
                        mixed=mixed,
                        state=state_note,
                        initiative=initiative,
                        initiative_mode=initiative_mode,
                        choice=choice,
                        no_pick=no_pick,
                        setting=setting_note,
                        details=details_note,
                    )

                # Fit the story so far into what the context window has left.
                reply_tokens = context_budget.output_tokens(profile["num_predict"], reply_think)
                budget = context_budget.transcript_budget(
                    system_prompt + turn_prompt(""), reply_tokens
                )
                prompt = turn_prompt(self.get_transcript(budget, viewer=viewer))
                context_budget.check_fits(speaker, system_prompt + prompt, reply_tokens)
                segments = self._generate(speaker, system_prompt, prompt, reply_think, profile, model)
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
                return self._cut_tics(speaker, self._clean_reply(speaker, segments, profile), overused)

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
                if choice and not choice_invite.has_pick(segments, choice[0]):
                    # Asked to choose, and no pick came back (error 93, dec10k
                    # and dec10l: a jab, or the pick cut with a line naming
                    # Priya): regenerate once, told so. Costs one call.
                    missed = " ".join(s["text"] for s in segments)
                    retry = produce(no_pick=missed)
                    if retry:
                        retry = self._check_reply(speaker, retry, voice_profile,
                                                  lambda **kw: produce(no_pick=missed, **kw),
                                                  people_here, focus_location)
                    picked = bool(retry) and choice_invite.has_pick(retry, choice[0])
                    self._emit("no_pick", speaker=speaker, reply=missed,
                               action="retried" if picked else "kept")
                    if picked:
                        segments = retry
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
            if not is_narrator and not voiced and self.agency_enabled:
                # A character putting a plan to the others (task 10); lands in
                # this message's snapshot, so undo takes it back.
                self._check_character_proposal(speaker, segments, turn, people_here)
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
            if initiative and focus_location is None:
                # Spaces out their next lead in the user's scene (character_state.py).
                self.character_state.took_initiative(speaker, turn)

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
            think = True if think_once else None
            before = self.scene_manager.snapshot()
            if self.agency_enabled:
                frozen, days = self._check_decisions(segments, turn)
            else:
                # No decision check to count the days: use the text rules.
                frozen, days = set(), time_skip_days(" ".join(
                    segment["text"] for segment in segments if segment["type"] == "narration"))
            # A story's opening header ("*Tuesday afternoon at Cobb Stadium.*")
            # sets the scene: only a day count in its words ("Two days
            # later") moves the clock, and nobody is placed before it.
            opening = not self.history
            skip = time_skip.merge(None if opening else time_skip.detect(segments), days,
                                   " ".join(str(segment.get("text") or "") for segment in segments))
            self._pass_time(skip)
            self.add_message(self.user_character["name"], segments, turn, 0, "user", frozen=frozen)
            meanwhile = self._after_time_skip(skip, before, turn) if skip and not opening else None
            self._run_response_batch(turn, 1, think=think)
            self._after_batch(turn, 1, include_user=True)
            if meanwhile:
                # Someone away was up to something at the skip (Eric, Dec 8).
                self._run_meanwhile(*meanwhile, turn=turn, think=think)
        return True

    def _after_time_skip(self, skip, before, turn):
        """Where everyone is after a time skip, and who is up to something
        (time_skip.py), before anyone answers. Memory and the scene review
        close the scene the skip ended first, so what was said and felt
        there counts. The placements are saved with the user message, so
        /undo takes them back and /retry keeps them. Returns a Meanwhile to
        run after the batch, (name, place, reason), or None."""
        entry = self.history[-1]
        self._update_memory()
        self._emit_reviews(self._review_scenes())
        self._router_aims()
        now = self.scene_manager.state["characters"]
        for name, info in now.items():
            # Nobody is still at a door after a time skip (unless this message says so).
            old = before["characters"].get(name) or {}
            if info.get("listening") and info.get("listening") == old.get("listening"):
                info.pop("listening", None)
            if old.get("caught_listening"):
                info.pop("caught_listening", None)
        narration = " ".join(s["text"] for s in entry["segments"] if s["type"] == "narration")
        moved = set(self.scene_manager._names_in(narration, self.character_names)) | {
            name for name in self.character_names
            if (now[name].get("location"), now[name].get("participation"))
            != (before["characters"][name].get("location"), before["characters"][name].get("participation"))
        }
        earlier = [info.get("location") for old in self.history
                   for info in ((old.get("scene_state") or {}).get("characters") or {}).values()]
        report = time_skip.plan(
            skip, self.scene_manager, before, moved, self.turn_router.reasons if self.initiative else {},
            ask=generate_time_skip_response, person=self._skip_person,
            private=self.story["settings"]["plot"]["fixed_facts"], known=earlier, initiative=self.initiative,
        )
        day = self.memory.day
        for name in moved:
            self.character_state.set_doing(name, "", None, day)
        for name, placement in report["placements"].items():
            if placement["location"] != now[name].get("location") or placement["inferred"]:
                # A guess that leaves someone where they were is still a guess
                # (live, dec10d: "probably Bonnie's Apartment (home; asleep)"
                # wasn't marked, so Eric's "Bonnie sits on Malik's bed" didn't
                # move her, and she missed the whole Pike house scene).
                self.scene_manager.place(name, placement["location"], inferred=placement["inferred"])
            if placement["asleep"]:
                self.scene_manager.set_participation(name, "unavailable")
            elif skip["days"] or skip.get("part") == "morning":
                self.scene_manager.set_participation(name, "available")   # a new day: awake and about
            self.character_state.set_doing(name, placement["doing"], placement["location"], day)
        snapshot = self.scene_manager.snapshot()
        self.store.update_scene_state(entry["id"], snapshot)
        entry["scene_state"] = snapshot
        self._emit("time_skip", days=skip["days"], part=skip.get("part"), phrase=skip.get("phrase", ""),
                   placements=report["placements"], asked=report["asked"], dropped=report["dropped"])
        return self._skip_meanwhile(report["placements"], turn)

    def _details(self, name):
        """The card details (details.py, task 9) that the last three messages
        touch, for `name`'s turn prompt. Only what others wrote counts: live
        (dec9e), Bonnie's own mention of her Mustang kept its detail in her
        prompt turn after turn, until she was leaning on the car inside
        Eric's apartment."""
        found = self.profile(name).get("details") or []
        if not found:
            return ""
        recent = " ".join(segment["text"] for entry in self.history[-3:] if entry["speaker"] != name
                          for segment in entry["segments"])
        return details_module.block(name, found, recent)

    def _setting(self, location):
        """The SETTING section (setting.py) for someone at `location`: the
        place and its rooms from the pack's places file, the doors' states
        now, and the places named in the last two messages."""
        recent = " ".join(segment["text"] for entry in self.history[-2:] for segment in entry["segments"])
        return world.block(self.scene_manager.places, location, self.scene_manager.snapshot(), recent)

    def _skip_person(self, name):
        """What the time-skip call is told about one person: their routine
        (the card's "routine") and their latest lines, and what the last
        skip found them doing (time_skip.night_reasons reads a night out
        from it)."""
        lines = []
        for entry in reversed(self.history):
            if entry["speaker"] == name and entry["message_type"] == "character":
                said = dialogue_sentences(entry["segments"])
                if said:
                    lines.append(_clip(" ".join(said[-2:]), 140))
            if len(lines) >= time_skip.RECENT_LINES:
                break
        return {"routine": self.profile(name).get("routine", ""), "lines": list(reversed(lines)),
                "doing": self.character_state.doing(name)}

    def _skip_meanwhile(self, placements, turn):
        """At a time skip, someone away from the user who is up to something
        (basis "initiative": only at a night skip, for someone out partying,
        with a plan for tonight or a serious concern, time_skip.night_reasons)
        gets a Meanwhile cut-away after the user's batch, when initiative and
        Meanwhile are on and the caps allow (character_state.py). The first
        in card order."""
        if not (self.initiative and self.meanwhile):
            return None
        if not self.character_state.meanwhile_allowed(self.memory.day, turn):
            return None
        here = self.scene_manager.active_location()
        for name in self.character_names:
            placement = placements.get(name)
            if not placement or placement["basis"] != "initiative" or not placement["location"]:
                continue
            if here and self.scene_manager.scene_same(placement["location"], here):
                continue
            why = placement.get("acting_on") or placement.get("reason") or placement["doing"]
            if placement["doing"] and placement["doing"] not in why:
                why = f"{why} (now: {placement['doing']})"
            return name, placement["location"], why
        return None

    def _emit_reviews(self, reviews):
        """The "state" and "feelings" events for scene reviews run outside a
        batch's bookkeeping (at a time skip)."""
        found = {key: [] for key in ("aims", "done", "noticed", "confirmed", "dropped")}
        felt = {"felt": [], "settled": []}
        for review in reviews:
            for key in found:
                found[key] += review[key]
            felt["felt"] += review.get("feelings", [])
            felt["settled"] += review.get("settled", [])
        if any(found.values()):
            self._emit("state", moods=[], ended=[], **found)
        if felt["felt"] or felt["settled"]:
            self._emit("feelings", **felt)

    def _after_batch(self, turn, batch, include_user=False, focus_location=None):
        """Bookkeeping once a batch is written, inside its transaction."""
        report = self._update_relationships(turn, batch, include_user, focus_location)
        self._update_memory()
        self._update_character_state(turn, batch, include_user, report)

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
        felt = self._feel_broken_promises(report["resolved"])
        if felt:
            self._emit("feelings", felt=felt, settled=[])
        if report.get("summary"):
            self._milestone("the end of a chapter")

    def _feel_broken_promises(self, resolved):
        """A broken promise leaves each AI character it was made to "let
        down by" the promiser (feelings.py), linked to the memory that says
        it was broken and hanging off the same message, so undo treats both
        alike."""
        felt = []
        phrase, strength = feeling_rules.BROKEN_PROMISE
        for item in resolved:
            promiser = item.get("promiser")
            if item.get("status") != "broken" or not promiser:
                continue
            for name in item.get("participants") or []:
                if name == promiser or name not in self.character_names:
                    continue
                found = self.memory.add_feeling(
                    name, promiser, phrase, f"{item['text'].rstrip('.')}, and broke it.", strength,
                    item.get("message") or self.history[-1]["id"], day=item.get("day"),
                    place=item.get("place"), source_id=item.get("id"),
                )
                if found:
                    felt.append(found)
        return felt

    def _update_relationships(self, turn, batch, include_user=False, focus_location=None):
        """Label and apply what happened between people in one batch (see
        relationships.py), and save the result on the batch's last message,
        so undo and retry restore the state from before it.

        `include_user` counts the turn's user message too: its snapshot was
        taken before this turn's events, so it hasn't been counted yet."""
        if not self.track_relationships:
            return None
        new = self._batch_messages(turn, batch, include_user)
        if not new:
            return None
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
        return report

    def _batch_messages(self, turn, batch, include_user=False):
        """One batch's messages, with the turn's user message if `include_user`."""
        return [
            entry for entry in self.history
            if entry["turn"] == turn and (entry["batch"] == batch or (include_user and entry["batch"] == 0))
        ]

    # ----- character state (character_state.py) ----------------------------------

    def _trusted(self, name):
        """The people `name` trusts enough for their care to count (conditions.py)."""
        if not self.track_relationships:
            return []
        people = [p["name"] for p in self.characters if p["name"] != name] + [self.user_character["name"]]
        return [other for other in people
                if self.relationships.value(name, other, "trust") >= conditions_module.TRUST_MIN]

    def _in_batch_scene(self, messages):
        """Who was in the scene of a batch: its speakers and everyone at the
        place of its first character message (or the user's place)."""
        speakers = {entry["speaker"] for entry in messages}
        locations = self._locations()
        where = next((locations.get(entry["speaker"]) for entry in messages
                      if entry["speaker"] in locations), None) or locations.get(self.user_character["name"])
        here = {name for name, place in locations.items()
                if where is None or (place and self.scene_manager.same_place(place, where))}
        return speakers | here

    def _locations(self):
        return {name: (info or {}).get("location")
                for name, info in (self.scene_manager.snapshot().get("characters") or {}).items()}

    def _save_character_state(self, entry):
        snapshot = self.character_state.snapshot()
        self.store.update_character_state(entry["id"], snapshot)
        entry["character_state"] = snapshot

    def _update_character_state(self, turn, batch, include_user=False, report=None):
        """Moods, aims and the change ledger after one batch, saved on the
        batch's last message like the relationship state, so undo and retry
        restore the state from before it."""
        new = self._batch_messages(turn, batch, include_user)
        if not new:
            return
        state = self.character_state
        count = len(self.history)
        if state.state.get("doing"):
            # What a time skip found them doing lasts while they stay there (and awake).
            awake = [name for name, info in self.scene_manager.state["characters"].items()
                     if info.get("participation") != "unavailable"]
            state.clear_doing(self._locations(), self.scene_manager.same_place, awake)
        found = {"moods": [], "ended": [], "aims": [], "done": [], "noticed": [], "confirmed": [], "dropped": [],
                 "conditions": []}
        felt = {"felt": [], "settled": []}
        if self.track_moods:
            locations = self._locations()
            found["ended"] = state.fade(count, locations)
            feel = self.relationships.value if self.track_relationships else None
            found["moods"] = state.update_moods((report or {}).get("events"), new, count, locations, feel)
        if any(profile.get("conditions") for profile in self.characters):
            found["conditions"] = state.update_conditions(new, self._in_batch_scene(new), self._trusted,
                                                          self.memory.day)
        for review in self._review_scenes():
            for key in ("aims", "done", "noticed", "confirmed", "dropped"):
                found[key] += review[key]
            felt["felt"] += review.get("feelings", [])
            felt["settled"] += review.get("settled", [])
        proposals = self._propose_changes()
        self._save_character_state(new[-1])
        self._router_aims()
        if any(found.values()):
            self._emit("state", **found)
        if felt["felt"] or felt["settled"]:
            self._emit("feelings", **felt)
        if proposals:
            self._emit("proposals", proposals=proposals)

    def _review_scenes(self):
        """The scene review (character_state.py): one call per finished scene
        not yet reviewed, and for the scene still going once it has
        REVIEW_EVERY new messages. It reads aims and developments; Python
        checks them, and notices relationship trends from the same scene.
        With memory on it also keeps the scene's feelings (feelings.py).
        Returns one report per review."""
        if not (self.track_changes or self.initiative or self.remember):
            return []
        state = self.character_state
        same = self.scene_manager.same_place
        reviewed = min(state.state["reviewed"], len(self.history))
        groups = self.memory.scenes(self.history[reviewed:], same)
        if not groups:
            return []
        finished = groups if len(groups[-1][1]) >= REVIEW_EVERY else groups[:-1]
        reports = []
        for index, (key, entries) in enumerate(finished):
            going = index == len(groups) - 1
            # A scene reviewed in parts keeps one id, so its parts never count
            # as two scenes for confirming a change.
            earlier = state.state.get("scene")
            if index == 0 and earlier and self.memory._same_scene(earlier["key"], key, same):
                scene = earlier["id"]
            else:
                scene = state.scene_id(entries[0]["id"])
            state.state["scene"] = {"id": scene, "key": key} if going else None
            present = [name for name in self.memory.present(entries, same) if name in self.character_names]
            if present:
                reports.append(self._review_scene(present, entries, key, scene, start=reviewed))
            reviewed += len(entries)
            state.state["reviewed"] = reviewed
        return reports

    def _review_scene(self, present, entries, key, scene, start=None):
        """One scene's review. `start` is the scene's first message's
        position in the thread, which finds its relationship events."""
        state = self.character_state
        day = key.get("day", 0)
        place = key.get("place")
        felt, settled = self._feel_from_events(entries, key, start) if start is not None else ([], [])
        span = entries[-REVIEW_SPAN:]
        tracked = {name: state.tracked_changes(name) + [
            change.get("text") for change in self.arc_changes(name) if change.get("text")
        ] for name in present}
        # The open feelings of the people here, for the review to settle.
        labels = {}
        if self.remember:
            # Not a feeling this same scene just left (dec9e: Maddie's "shut out
            # by Bonnie", from this scene, was "settled" by her own next jab).
            new = {item["id"] for item in felt if item.get("id") is not None}
            shown = [(row, self.memory.strength(row)) for row in self.memory.open_feelings(present)
                     if row["id"] not in new]
            shown = [(row, now) for row, now in shown if now >= feeling_rules.SHOWN][-OPEN_FEELINGS_SHOWN:]
            labels = {f"F{n}": pair for n, pair in enumerate(shown, 1)}
        lines = [f"{label}: {row['knowers'][0]}: {feeling_rules.line(row, now)}"
                 for label, (row, now) in labels.items()] if self.remember else None
        system_prompt, prompt = state.review_prompt(present, span, tracked, feelings=lines)
        try:
            raw = generate_state_response(system_prompt, prompt)
        except KeyboardInterrupt:
            raise
        except Exception as error:   # moods and relationships carry on without it
            self._emit("notice", text=f"The scene review failed ({error}); aims and changes skip this scene.")
            raw = "{}"
        report = state.apply_review(raw, present, span, scene, day, len(self.history),
                                    aims=self.initiative, changes=self.track_changes, place=place,
                                    feelings=self.remember)
        readings, settles = report.pop("feelings"), report.pop("settle")
        if self.remember and self.history:
            message = self.history[-1]["id"]
            for item in settles:
                row = (labels.get(item["id"]) or (None, 0))[0]
                if row is None or row["knowers"][:1] != [item["owner"]] or row["replaced_by"] is not None:
                    continue
                how = f'{item["speaker"]}: "{item["quote"]}"' if item["speaker"] else f'"{item["quote"]}"'
                settled.append(self.memory.settle_feeling(row, how, message, day, place))
                row["replaced_by"] = True       # settled once
            # Python's reading of the checked events comes first: the review
            # adds feelings about other people, or from words, not a second
            # one about the same event.
            taken = {(item["owner"], item["about"]) for item in felt}
            for item in readings:
                about = self.memory._person(item["about"])
                if (item["owner"], about) in taken:
                    continue
                written = self.memory.add_feeling(
                    item["owner"], about, item["feeling"], item["text"], item["strength"], message,
                    day=day, place=place, first_message_id=entries[0]["id"],
                    scene_ids={entry["id"] for entry in entries},
                )
                if written:
                    felt.append(written)
                    taken.add((written["owner"], written["about"]))
        report["feelings"], report["settled"] = felt, settled
        if self.track_relationships and self.track_changes:
            people = present + [name for name in self.memory.present(entries, self.scene_manager.same_place)
                                if name == self.user_character["name"]]
            for entry, confirmed in state.notice_trends(
                    present, people, self.relationships.value, scene, day, span,
                    self.relationships.state.get("log", []), place=place):
                report["noticed"].append(entry)
                if confirmed:
                    report["confirmed"].append(entry)
                    view = self._feel_view(entry, day, place)
                    if view:
                        report["feelings"].append(view)
        return report

    def _feel_from_events(self, entries, key, start):
        """The feelings a scene's checked relationship events left, and the
        ones they settled (feelings.py: "mocked" that mattered leaves the
        target hurt by the actor; an apology settles it). Python only, no
        model call, alongside the relationship numbers, never moving them.
        The rows hang off the newest message, where the review is saved, so
        undo and retry take them back with it. ([written], [settled])"""
        if not (self.remember and self.track_relationships) or not self.history:
            return [], []
        end = start + len(entries)
        log = [item for item in self.relationships.state.get("log") or []
               if item.get("index") is not None and start <= item["index"] < end]
        day, place = key.get("day", 0), key.get("place")
        message = self.history[-1]["id"]
        scene_ids = {entry["id"] for entry in entries}

        def rivals(viewer, other):
            return CharacterState._rivals(viewer, other, self.relationships.value)

        felt, settled = [], []
        for item in log:
            found, settles = feeling_rules.from_event(item, self.character_names, rivals)
            for owner, about, test, how in settles:
                settled += self.memory.settle_matching(owner, about, test, how, message, day, place)
            for feeling in found:
                written = self.memory.add_feeling(
                    feeling["owner"], feeling["about"], feeling["feeling"], feeling["text"],
                    feeling["strength"], message, day=day, place=place, first_message_id=entries[0]["id"],
                    scene_ids=scene_ids,
                )
                if written:
                    felt.append(written)
        return felt, settled

    def _feel_view(self, entry, day, place):
        """A confirmed trend in the change ledger (character_state.py) is a
        changed view of someone ("has come to trust Maddie"), kept as a
        feeling that fades slowly (feelings.VIEW_FADE_DAYS). None with
        memory off."""
        if not self.remember or not entry.get("relation") or not self.history:
            return None
        other, dim, sign = entry["relation"]
        phrase = feeling_rules.VIEWS.get((dim, sign))
        if not phrase:
            return None
        quotes = [item["quote"] for item in entry["evidence"] if not _TREND_FIGURE.fullmatch(item["quote"])]
        why = f"seen over {CharacterState.occasions(entry)} scenes"
        if quotes:
            why += f', lately: "{quotes[-1]}"'
        return self.memory.add_feeling(entry["who"], other, phrase, why, VIEW_STRENGTH, self.history[-1]["id"],
                                       day=day, place=place)

    def _propose_changes(self):
        """At a milestone, or once enough confirmed changes wait, ask /evolve's
        proposal step for card changes backed by the ledger. They wait for
        your review in /evolve. Returns the stored proposals."""
        state = self.character_state
        milestone = bool(state.state.get("milestone"))
        state.state["milestone"] = None
        if not self.track_changes:
            return []
        stored = []
        for name in state.due(milestone):
            stored += self.propose_from_ledger(name)
        return stored

    def propose_from_ledger(self, name):
        """Run the proposal step for `name` with their confirmed ledger entries
        as evidence, drop what contradicts the card's arc.wont_change, and
        store the rest for /evolve. Returns the stored proposals."""
        state = self.character_state
        entries = state.waiting(name)
        if not entries:
            return []
        card = self.card_profile(name)
        current = self.profile(name)
        cast = self.character_names + [self.user_character["name"]]
        protected = (card.get("pinned") or []) + [
            change["text"] for change in self.arc_changes(name) if is_pinned(change) and change.get("text")
        ]
        ids = {item["message"] for entry in entries for item in entry["evidence"] if item.get("message")}
        messages = [entry for entry in self.history if entry["id"] in ids]
        try:
            proposals = propose_evolution(
                current, protected, messages, cast, original=card, memories=self.remembered(name),
                facts=self.story["settings"]["plot"]["fixed_facts"],
                known=self.memory.active() if self.remember else (),
                evidence=state.evidence_lines(entries), arc=card.get("arc"),
            )
            usable = [proposal for proposal in proposals if not proposal["problem"]]
            wont = arc_lines(card, "wont_change")
            if usable and wont:
                clashes = check_wont_change(name, usable, wont)
                usable = [proposal for n, proposal in enumerate(usable) if n not in clashes]
        except KeyboardInterrupt:
            raise
        except Exception as error:
            self._emit("notice", text=f"Couldn't suggest changes for {name} ({error}); "
                                      "the engine tries again at the next milestone.")
            return []
        if not usable:
            # Nothing the card can take: don't ask again until new evidence comes.
            for entry in entries:
                entry["status"] = "rejected"
                entry["rejected_at"] = len(entry["evidence"])
            return []
        return state.add_proposals(name, usable, entries)

    def propose_now(self, name):
        """/evolve: propose from the ledger now, saved on the newest message."""
        if not self.history:
            return []
        with self._atomic():
            stored = self.propose_from_ledger(name)
            self._save_character_state(self.history[-1])
        return stored

    def settle_proposals(self, name, answers):
        """/evolve's review of waiting proposals: `answers` is [(proposal id,
        the change to accept, or None to reject)]. Accepted changes become
        `name`'s development in this playthrough (character_arcs.py); the
        ledger marks their entries folded in. All of it hangs off the newest
        message, so /undo of that turn takes it back."""
        if not self.history:
            raise ValueError("There is no story yet for a character to change in.")
        with self._atomic():
            accepted = [change for _, change in answers if change]
            if accepted:
                self.accept_arc_changes(name, accepted)
            folded = []
            for proposal_id, change in answers:
                item = self.character_state.settle(proposal_id, change is not None)
                if item and change is not None:
                    folded += item["entries"]
            retired = self._retire_hard_lines(name, folded)
            if retired:
                self.accept_arc_changes(name, retired)
                self._emit("retired", name=name, lines=[change["old"] for change in retired])
            self._save_character_state(self.history[-1])

    def _retire_hard_lines(self, name, entry_ids):
        """Task 10: the card's arc.retires links a can_change line to a hard
        line it ends. When /evolve folds in a development on that line, the
        hard line is removed for this playthrough, so agency stops treating
        it as a firm refusal. Returns the engine's remove changes."""
        card = self.card_profiles[name]
        lines = arc_lines(card, "can_change")
        retires = (card.get("arc") or {}).get("retires") or []
        current = self.profile(name).get("hard_lines") or []
        changes = []
        for entry in self.character_state.state["ledger"]:
            if entry["id"] not in entry_ids or entry.get("who") != name or not entry.get("line"):
                continue
            if not 1 <= entry["line"] <= len(lines):
                continue
            development = lines[entry["line"] - 1]
            for item in retires:
                if item["when"] == development and item["hard_line"] in current \
                        and item["hard_line"] not in [c["old"] for c in changes]:
                    changes.append({"field": "hard_lines", "action": "remove", "old": item["hard_line"],
                                    "text": "", "by": "engine", "pinned": False,
                                    "reason": f"retired by the development: {development}"})
        return changes

    def set_meanwhile(self, enabled):
        self.meanwhile = bool(enabled)
        self._save_settings()

    def _away(self):
        """{name: place} for the AI characters elsewhere, with a known place."""
        return {name: info["location"] for name, info in self.scene_manager.presence().items()
                if name in self.character_names and info["status"] == ELSEWHERE and info.get("location")}

    def _run_meanwhile(self, name, place, reason, *, turn, think=None):
        """A Meanwhile cut-away (Eric, Dec 8): on /continue, the router found
        nobody with the user who had anything to say, and `name`, away at
        `place`, has a reason to act (`reason`: an aim, a promise, a memory
        or a goal). One batch at their place, opened by them. At most
        MEANWHILE_PER_DAY a story day, MEANWHILE_GAP user turns apart. Only
        the people there perceive it (perception.py); the player sees it in
        full."""
        day = self.memory.day
        batch = self._last_batch_number(turn) + 1
        self.character_state.record_meanwhile(name, day, turn, len(self.history), reason=reason, batch=batch)
        self._emit("meanwhile", speaker=name, location=place, aim=reason)
        self._initiative = (name, reason)
        try:
            self._run_response_batch(turn, batch, think=think, focus_location=place)
        finally:
            self._initiative = None
        self._after_batch(turn, batch, focus_location=place)

    def _pass_time(self, skip):
        """A time skip (time_skip.py), before the user message is saved: a
        new scene for memory, and when days pass, a new story day: tension
        fades, moods clear, old aims end. All of it lands in the user
        message's snapshot, so undo takes it back."""
        if not skip:
            return
        days = skip["days"]
        if not days:
            self.memory.mark_skip()     # later the same day: a new scene, the same day
            return
        self.memory.advance(days)
        if self.track_relationships:
            self.relationships.advance(days=days)
        self.character_state.advance(days, self.memory.day)
        self._milestone(f"a time skip to day {self.memory.day + 1}")

    def _check_character_proposal(self, speaker, segments, turn, people_here):
        report = self.agency.process_character_message(
            speaker, segments, self.history, turn=turn, index=len(self.history),
            present=[name for name in people_here if name in self.character_names],
        )
        if not report:
            return
        if report["routine"] or report["touched"] or report["withdrawn"]:
            self._emit(
                "decision", routine=report["routine"], passed_on=report.get("passed_on"), proposer=speaker,
                decisions=[{"id": d["id"], "summary": d["summary"], "significance": d["significance"],
                            "positions": {name: {"stance": stance(p), "level": p["level"], "concern": p["concern"]}
                                          for name, p in d["positions"].items()}}
                           for d in report["touched"]],
                softened=report["softened"], withdrawn=report["withdrawn"],
            )
        if self.track_relationships and report["persuasion"]:
            changes = self.relationships.apply_persuasion(report["persuasion"])
            if changes:
                self._emit("relationships", events=[], changes=changes)

    def _check_decisions(self, segments, turn):
        """Run the decision check on a user message. Returns (the characters
        the message can't move, because they haven't agreed to it, the
        story days it says pass)."""
        report = self.agency.process_user_message(
            segments,
            self.history,
            turn=turn,
            index=len(self.history),
            present=self.scene_manager.eligible_characters()[0],
        )
        if report["routine"] or report.get("passed_on") or report["touched"] or report["softened"] \
                or report["withdrawn"]:
            self._emit(
                "decision",
                routine=report["routine"],
                passed_on=report.get("passed_on"),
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
        if self.track_relationships:
            # Persuasion moves trust. It lands in the user message's
            # snapshot, so undo takes it back.
            changes = self.relationships.apply_persuasion(report["persuasion"])
            if changes:
                self._emit("relationships", events=[], changes=changes)
        return report["frozen"], report["days_passed"]

    def continue_conversation(self, think_once=False, location=None):
        """Run another batch of up to three responses for the latest turn.

        `location` runs it as an off-screen scene there (the user character
        isn't present). Without it, the batch runs wherever the user is, or
        moves off-screen automatically if nobody is with the user.
        Raises ValueError if `location` doesn't match a recorded place.
        """
        if not self.history:
            return False
        think = True if think_once else None
        # Alone, with someone away who may act: stay, so the router can
        # choose initiative (a Meanwhile) before moving to where people are.
        self._router_aims()
        alone_with_initiative = location is None and not self.scene_manager.eligible_characters()[0] \
            and bool(self._initiative_away(self.current_turn))
        focus_location = None if alone_with_initiative else self._resolve_focus_location(location)
        with self._atomic():
            turn = self.current_turn
            batch = self._last_batch_number(turn) + 1
            count = len(self.history)
            self._pending_meanwhile = None
            self._run_response_batch(turn, batch, think=think, focus_location=focus_location, carry_on=True)
            pending, self._pending_meanwhile = self._pending_meanwhile, None
            if pending:
                self._run_meanwhile(*pending, turn=turn, think=think)
                return True
            self._after_batch(turn, batch, focus_location=focus_location)
            if alone_with_initiative and len(self.history) == count:
                # Nobody away took it up: carry on where people are, as before.
                place = self._resolve_focus_location(None)
                if place:
                    self._run_response_batch(turn, batch, think=think, focus_location=place, carry_on=True)
                    self._after_batch(turn, batch, focus_location=place)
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
            rerun = None
            if batch == 0:
                batch = 1
            else:
                old = [e for e in self.history if e["turn"] == turn and e["batch"] == batch]
                focus_location = old[0]["focus_location"] if old else None
                # A Meanwhile cut-away runs again as one, opened by the same person.
                seen = ((old[-1].get("character_state") or {}).get("meanwhile") or {}) if old else {}
                if focus_location and seen.get("name") and (seen.get("turn"), seen.get("batch")) == (turn, batch):
                    rerun = (seen["name"], focus_location, seen.get("reason") or "")
                self.store.delete_batch(self.thread_id, turn, batch)
                self.history = [
                    entry for entry in self.history
                    if not (entry["turn"] == turn and entry["batch"] == batch)
                ]
                self._restore_scene_from_history()
            if rerun:
                self._run_meanwhile(*rerun, turn=turn, think=True if think_once else None)
                return True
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
