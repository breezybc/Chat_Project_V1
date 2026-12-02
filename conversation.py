import re
from contextlib import contextmanager

from agency import Agency, stance
from character import Character
from llm_client import generate_response, CHARACTER_THINKING
from prompts import (
    build_character_system_prompt,
    build_narrator_system_prompt,
    build_turn_prompt,
)
from scene_manager import SceneManager
from story_pack import INTENSITY_LEVELS, NARRATOR_NAME, select_example, story_settings
from turn_router import TurnRouter, END_INTERACTION


MAX_RESPONSES_PER_BATCH = 3

# After this many consecutive low-intensity AI messages, the router and the
# characters are nudged to move the story forward.
MOMENTUM_THRESHOLD = 6

# Response-length tiers. The router rates each batch's intensity (unless the
# user forces a tier with /length), and the tier controls the instruction
# given to the character, the visible-token budget, the hard trim applied
# afterwards, and how many characters may respond in one batch.
LENGTH_PROFILES = {
    "low": {
        "label": "BRIEF",
        "guidance": (
            "This is everyday dialogue or scene progression. Keep it to a single "
            "beat. You may still make a decision or take a small action that "
            "moves the story, in a sentence or two."
        ),
        "narration_beats": 1,
        "narration_sentences": 1,
        "dialogue_sentences": 2,
        "num_predict": 150,
        "max_speakers": 2,
    },
    "medium": {
        "label": "STANDARD",
        "guidance": (
            "Something notable is happening: a disagreement, new information, "
            "or a decision. Respond to it directly, but stay focused on one "
            "clear point."
        ),
        "narration_beats": 2,
        "narration_sentences": 1,
        "dialogue_sentences": 3,
        "num_predict": 260,
        "max_speakers": 3,
    },
    "high": {
        "label": "EXTENDED",
        "guidance": (
            "This is a pivotal moment: a confrontation, revelation, emotional "
            "turning point, or danger. You may write up to two short "
            "paragraphs and give the moment weight, but do not resolve the "
            "whole situation in one turn."
        ),
        "narration_beats": 3,
        "narration_sentences": 2,
        "dialogue_sentences": 6,
        "num_predict": 500,
        "max_speakers": 3,
    },
}

# When the router rates a moment as physical ("action"), narration takes over
# from speech. These values replace the matching tier's.
ACTION_PROFILES = {
    "low": {
        "label": "BRIEF ACTION",
        "guidance": (
            "A small physical moment. Show it through one or two quick, concrete "
            "actions. Speech, if any, is a word or a short line."
        ),
        "narration_beats": 2,
        "narration_sentences": 1,
        "dialogue_sentences": 1,
        "num_predict": 180,
    },
    "medium": {
        "label": "STANDARD ACTION",
        "guidance": (
            "Physical action is driving this moment. Show movement and contact "
            "clearly and concretely, with only short bursts of speech."
        ),
        "narration_beats": 3,
        "narration_sentences": 2,
        "dialogue_sentences": 2,
        "num_predict": 330,
    },
    "high": {
        "label": "EXTENDED ACTION",
        "guidance": (
            "A major physical event: danger, a fight, a chase, an accident. "
            "Narrate it vividly and concretely: movement, contact, sound and "
            "consequence. Keep speech to short, urgent lines. Do not resolve the "
            "whole situation in one turn."
        ),
        "narration_beats": 4,
        "narration_sentences": 3,
        "dialogue_sentences": 2,
        "num_predict": 600,
    },
}

NARRATOR_GUIDANCE = {
    "low": "Narrate a quick transition or small change in the scene. Keep it short.",
    "medium": "Narrate a transition, the passing of time, a change in the surroundings, or an event that moves the story.",
    "high": "Narrate a significant event or change. Give it weight and vivid detail, but do not resolve the whole situation.",
}

LENGTH_MODES = ("auto",) + INTENSITY_LEVELS


def build_profile(tier, focus, narrator=False):
    """The length profile for one turn: the intensity tier, adjusted for an
    action-focused moment and for the narrator (who writes no dialogue)."""
    profile = dict(LENGTH_PROFILES[tier])
    if focus == "action":
        profile.update(ACTION_PROFILES[tier])
    if narrator:
        profile.update(
            label=f"{profile['label']} NARRATION",
            guidance=NARRATOR_GUIDANCE[tier],
            narration_beats=max(2, profile["narration_beats"]),
            narration_sentences=max(2, profile["narration_sentences"]),
            dialogue_sentences=0,
        )
    return profile


# A sentence ends at terminal punctuation (plus any closing quotes/brackets)
# followed by the end of the text or whitespace and a non-lowercase
# character, so "Wait... what?" and '"Really?" she said.' stay whole.
# A trailing fragment with no terminal punctuation is its own "sentence".
_SENTENCE_PATTERN = re.compile(
    r".+?(?:[.!?…]+[\"'”’)\]]*(?=\s+[^a-z\s]|\s*$)|$)",
    re.DOTALL
)
_TERMINAL_PATTERN = re.compile(r"[.!?…][\"'”’)\]]*$")


# Words whose full stop doesn't end a sentence ("Mr. Hale", "St. Ives").
ABBREVIATIONS = {
    "mr.", "mrs.", "ms.", "dr.", "st.", "prof.", "sr.", "jr.", "mt.",
    "vs.", "etc.", "e.g.", "i.e.", "no.", "lt.", "capt.", "sgt.",
}


def split_sentences(text):
    pieces = [
        sentence.strip()
        for sentence in _SENTENCE_PATTERN.findall(text.strip())
        if sentence.strip()
    ]
    sentences = []
    for piece in pieces:
        if sentences:
            last_word = sentences[-1].split()[-1].lstrip("\"'“‘(").lower()
            if last_word in ABBREVIATIONS:
                sentences[-1] = f"{sentences[-1]} {piece}"
                continue
        sentences.append(piece)
    return sentences


def _balance_quotes(text):
    """Close a quotation left open when trimming cut through a quote."""
    if text.count('"') % 2:
        text += '"'
    if text.count("“") > text.count("”"):
        text += "”"
    return text


def trim_segments(segments, profile):
    """Enforce a tier's length limits on parsed segments.

    This is a backstop for when the model ignores the length instruction.
    Narration beats beyond the limit are dropped, each beat is cut to the
    sentence limit, and dialogue stops once the sentence budget is spent.
    An unfinished fragment at the very end of the response (from hitting
    the token limit) is dropped when other content exists.
    """
    narration_left = profile["narration_beats"]
    dialogue_left = profile["dialogue_sentences"]
    trimmed = []
    last_index = len(segments) - 1

    for index, segment in enumerate(segments):
        sentences = split_sentences(segment["text"])
        original_count = len(sentences)
        if (
            index == last_index
            and sentences
            and not _TERMINAL_PATTERN.search(sentences[-1])
            and (len(sentences) > 1 or (segment["type"] == "dialogue" and trimmed))
        ):
            sentences = sentences[:-1]

        if segment["type"] == "narration":
            if narration_left <= 0:
                continue
            kept = sentences[:profile["narration_sentences"]]
            narration_left -= 1
        else:
            if dialogue_left <= 0:
                continue
            kept = sentences[:dialogue_left]
            dialogue_left -= len(kept)

        if kept:
            # Keep the original text (and its line breaks) when nothing was cut.
            text = (
                segment["text"]
                if len(kept) == original_count
                else _balance_quotes(" ".join(kept))
            )
            trimmed.append({"type": segment["type"], "text": text})

    # Never trim a non-empty response down to nothing.
    return trimmed or segments[:1]


class Conversation:
    """The story engine for one thread, backed by the database.

    The engine never prints. Everything a front end should show is reported
    through `on_event(event)`, where `event` is a dict with a "type" key:

    - "message":      {"speaker", "segments", "message_type", "turn"}
    - "route":        {"speaker", "reason", "intensity", "focus"} (router's pick; for debugging)
    - "batch_status": {"turn", "tier", "focus", "source", "thinking", "location"}
                      ("location" is set for an off-screen scene)
    - "end":          {"reason"}  the router chose to stop
    - "limit":        {"count", "tier"}  the batch hit its speaker limit
    - "notice":       {"text"}  anything else worth telling the user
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
        self.characters = [Character(profile) for profile in story["characters"]]
        self.user_character = story["user_character"]

        settings = thread["settings"]
        self.thinking = bool(settings.get("thinking", CHARACTER_THINKING))
        self.length_mode = settings.get("length_mode", "auto")
        if self.length_mode not in LENGTH_MODES:
            self.length_mode = "auto"
        # None means "follow the story's setting".
        self._narrator_override = settings.get("narrator")

        self.turn_router = TurnRouter(self.characters)
        self.scene_manager = SceneManager(
            [character.name for character in self.characters],
            self.user_character["name"]
        )
        self.agency = Agency(story["characters"], self.user_character)
        self._reload()

    # ----- state ------------------------------------------------------------

    def _reload(self):
        """Rebuild in-memory history and scene state from the database."""
        self.history = self.store.load_messages(self.thread_id)
        self._restore_scene_from_history()

    def _restore_scene_from_history(self):
        """Scene and decision state as they stood after the latest message."""
        if self.history:
            self.scene_manager.restore(self.history[-1]["scene_state"])
            self.agency.restore(self.history[-1].get("agency_state"))
        else:
            self.scene_manager.reset()
            self.agency.reset()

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
        settings = {"thinking": self.thinking, "length_mode": self.length_mode}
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

    # ----- messages ---------------------------------------------------------

    def parse_segments(self, text):
        """Separate single-asterisk narration from ordinary dialogue."""
        segments = []
        pattern = r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)"
        last_position = 0

        for match in re.finditer(pattern, text, re.DOTALL):
            dialogue = text[last_position:match.start()].strip()
            if dialogue:
                segments.append({"type": "dialogue", "text": dialogue})

            narration = match.group(1).strip()
            if narration:
                segments.append({"type": "narration", "text": narration})

            last_position = match.end()

        remaining = text[last_position:].strip()
        if remaining:
            segments.append({"type": "dialogue", "text": remaining})

        if not segments and text.strip():
            segments.append({"type": "dialogue", "text": text.strip()})

        return segments

    def add_message(self, speaker, segments, turn, batch, message_type,
                    tier=None, focus_location=None, frozen=()):
        """Update the scene, then save and record the message.

        `frozen` characters can't be moved by this message (they haven't
        agreed to what it proposes)."""
        changes = self.scene_manager.process_message(speaker, segments, frozen)
        scene_state = self.scene_manager.snapshot()
        agency_state = self.agency.snapshot()
        message_id = self.store.add_message(
            self.thread_id, turn, batch, speaker, message_type,
            segments, scene_state, tier, focus_location, agency_state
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
        })
        return changes

    def get_transcript(self):
        transcript = ""
        for entry in self.history:
            transcript += f"\n{entry['speaker']}:\n"
            for segment in entry["segments"]:
                if segment["type"] == "narration":
                    transcript += f"*{segment['text']}*\n"
                else:
                    transcript += f"{segment['text']}\n"
        return transcript

    def recent_messages(self, count):
        return self.history[-count:] if count > 0 else []

    def _latest_user_message(self):
        entry = next(
            (item for item in reversed(self.history)
             if item["message_type"] == "user"),
            None
        )
        if entry is None:
            return ""
        return "\n".join(segment["text"] for segment in entry["segments"])

    def _responders_since_latest_user_message(self):
        """Characters who already replied to the latest user message,
        including in earlier /continue batches."""
        names = []
        for entry in reversed(self.history):
            if entry["message_type"] == "user":
                break
            names.append(entry["speaker"])
        return list(dict.fromkeys(names))

    def _last_batch_number(self, turn):
        return max(
            (entry["batch"] for entry in self.history if entry["turn"] == turn),
            default=0
        )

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
            if user_location and self.scene_manager.same_place(match, user_location):
                return None
            return match

        if self.scene_manager.eligible_characters()[0]:
            return None
        names = {character.name for character in self.characters}
        for entry in reversed(self.history):
            if entry["speaker"] not in names:
                continue
            place = self.scene_manager.location_of(entry["speaker"])
            if not place or (user_location and self.scene_manager.same_place(place, user_location)):
                continue
            if self.scene_manager.eligible_characters(place)[0]:
                self._emit(
                    "notice",
                    text=f"Nobody is with {self.user_character['name']}. Continuing at {place}."
                )
                return place
        return None

    def _generate(self, speaker, system_prompt, prompt, think, profile):
        response = generate_response(
            system_prompt, prompt, think=think, num_predict=profile["num_predict"]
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
                system_prompt, prompt, think=False, num_predict=profile["num_predict"]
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
        character_by_name = {character.name: character for character in self.characters}
        used_this_batch = []
        tier = focus = None
        max_speakers = MAX_RESPONSES_PER_BATCH

        while len(used_this_batch) < max_speakers:
            eligible_names, addressable_names = self.scene_manager.eligible_characters(focus_location)
            quiet = self._quiet_messages()
            stalled = quiet >= MOMENTUM_THRESHOLD
            last_speaker = self.history[-1]["speaker"] if self.history else None
            responded = self._responders_since_latest_user_message()
            decision = self.turn_router.decide_next_speaker(
                transcript=self.get_transcript(),
                user_character_name=user_name,
                used_this_batch=used_this_batch,
                eligible_names=eligible_names,
                addressable_names=addressable_names,
                latest_user_message=self._latest_user_message(),
                scene_state=self.scene_manager.describe(),
                responded_to_latest=responded,
                narrator_available=self.narrator_enabled and last_speaker != NARRATOR_NAME,
                user_present=focus_location is None,
                quiet_messages=quiet,
                stalled=stalled,
                decision_note=self.agency.router_note(turn, eligible_names, responded),
            )

            speaker = decision["next_speaker"]
            if speaker == END_INTERACTION:
                self._emit("end", reason=decision.get("reason", ""))
                return

            self._emit(
                "route",
                speaker=speaker,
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
            profile = build_profile(tier, focus, narrator=is_narrator)
            if is_narrator:
                system_prompt = build_narrator_system_prompt(
                    self.user_character, self.story, self.story["characters"]
                )
                example = None
                decisions = None
            else:
                system_prompt = build_character_system_prompt(
                    character_by_name[speaker].profile, self.user_character, self.story
                )
                example = select_example(self.story["settings"]["examples"], focus, tier)
                decisions = self.agency.speaker_note(
                    speaker, turn, fresh=speaker not in responded
                )
            prompt = build_turn_prompt(
                speaker,
                self.get_transcript(),
                self.scene_manager.describe(),
                profile,
                user_name=user_name,
                offscreen_location=focus_location,
                stalled=stalled,
                example=example,
                decisions=decisions,
            )

            segments = self._generate(speaker, system_prompt, prompt, think, profile)
            if not segments:
                self._emit("notice", text=f"{speaker} generated an empty response; ending this batch.")
                return
            if is_narrator:
                # The narrator writes narration only, even without asterisks.
                segments = [{"type": "narration", "text": s["text"]} for s in segments]

            segments = trim_segments(segments, profile)
            self.add_message(speaker, segments, turn, batch, "character", tier, focus_location)
            self._emit(
                "message",
                speaker=speaker,
                segments=segments,
                message_type="character",
                turn=turn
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
            frozen = self._check_decisions(segments, turn) if self.agency_enabled else set()
            self.add_message(self.user_character["name"], segments, turn, 0, "user", frozen=frozen)
            self._run_response_batch(turn, 1, think=True if think_once else None)
        return True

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
