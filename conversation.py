import re
from contextlib import contextmanager

from character import Character
from llm_client import generate_response, CHARACTER_THINKING
from scene_manager import SceneManager
from turn_router import TurnRouter, END_INTERACTION, INTENSITY_LEVELS


MAX_RESPONSES_PER_BATCH = 3

# Response-length tiers. The router rates each batch's intensity (unless the
# user forces a tier with /length), and the tier controls the instruction
# given to the character, the visible-token budget, the hard trim applied
# afterwards, and how many characters may respond in one batch.
LENGTH_PROFILES = {
    "low": {
        "label": "BRIEF",
        "guidance": (
            "This is everyday dialogue or scene progression. React only to "
            "the latest message with a single beat. Do not summarise, "
            "explain, or advance the plot beyond your own immediate action."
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

LENGTH_MODES = ("auto",) + INTENSITY_LEVELS

# A sentence ends at terminal punctuation (plus any closing quotes/brackets)
# followed by the end of the text or whitespace and a non-lowercase
# character, so "Wait... what?" and '"Really?" she said.' stay whole.
# A trailing fragment with no terminal punctuation is its own "sentence".
_SENTENCE_PATTERN = re.compile(
    r".+?(?:[.!?…]+[\"'”’)\]]*(?=\s+[^a-z\s]|\s*$)|$)",
    re.DOTALL
)
_TERMINAL_PATTERN = re.compile(r"[.!?…][\"'”’)\]]*$")


def split_sentences(text):
    return [
        sentence.strip()
        for sentence in _SENTENCE_PATTERN.findall(text.strip())
        if sentence.strip()
    ]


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


def build_length_block(profile):
    return f"""
RESPONSE LENGTH FOR THIS TURN: {profile['label']}
{profile['guidance']}
- Narration: at most {profile['narration_beats']} beat(s) in *asterisks*, each at most {profile['narration_sentences']} sentence(s).
- Dialogue: at most {profile['dialogue_sentences']} spoken sentence(s) in total.
- Stop as soon as your turn is delivered. Do not add a closing summary.
"""


class Conversation:
    """The story engine for one thread, backed by the database.

    The engine never prints. Everything a front end should show is reported
    through `on_event(event)`, where `event` is a dict with a "type" key:

    - "message":      {"speaker", "segments", "message_type", "turn"}
    - "route":        {"speaker", "reason", "intensity"} (router's pick; for debugging)
    - "batch_status": {"turn", "tier", "source", "thinking"}
    - "end":          {"reason"}  the router chose to stop
    - "limit":        {"count", "tier"}  the batch hit its speaker limit
    - "notice":       {"text"}  anything else worth telling the user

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
        self.story = story
        self.characters = [Character(profile) for profile in story["characters"]]
        self.user_character = story["user_character"]

        settings = thread["settings"]
        self.thinking = bool(settings.get("thinking", CHARACTER_THINKING))
        self.length_mode = settings.get("length_mode", "auto")
        if self.length_mode not in LENGTH_MODES:
            self.length_mode = "auto"

        self.turn_router = TurnRouter(self.characters)
        self.scene_manager = SceneManager(
            [character.name for character in self.characters],
            self.user_character["name"]
        )
        self._reload()

    # ----- state ------------------------------------------------------------

    def _reload(self):
        """Rebuild in-memory history and scene state from the database."""
        self.history = self.store.load_messages(self.thread_id)
        self._restore_scene_from_history()

    def _restore_scene_from_history(self):
        if self.history:
            self.scene_manager.restore(self.history[-1]["scene_state"])
        else:
            self.scene_manager.reset()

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
        self.store.update_thread_settings(
            self.thread_id,
            {"thinking": self.thinking, "length_mode": self.length_mode}
        )

    @property
    def current_turn(self):
        return self.history[-1]["turn"] if self.history else 0

    def set_thinking(self, enabled):
        self.thinking = bool(enabled)
        self._save_settings()

    def set_length_mode(self, mode):
        if mode not in LENGTH_MODES:
            raise ValueError(f"Length mode must be one of: {', '.join(LENGTH_MODES)}")
        self.length_mode = mode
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

    def add_message(self, speaker, segments, turn, batch, message_type, tier=None):
        """Update the scene, then save and record the message."""
        changes = self.scene_manager.process_message(speaker, segments)
        scene_state = self.scene_manager.snapshot()
        message_id = self.store.add_message(
            self.thread_id, turn, batch, speaker, message_type,
            segments, scene_state, tier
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

    # ----- generation -------------------------------------------------------

    def _resolve_tier(self, router_intensity):
        if self.length_mode != "auto":
            return self.length_mode, "manual"
        if router_intensity in LENGTH_PROFILES:
            return router_intensity, "auto"
        return "low", "auto"

    def _run_response_batch(self, turn, batch, think=None):
        """Dynamically select and generate up to three distinct speakers.

        The scene tier is fixed from the first routing decision so response
        length stays consistent within a batch.
        """
        think = self.thinking if think is None else think
        used_this_batch = []
        character_by_name = {character.name: character for character in self.characters}
        tier = None
        profile = None
        max_speakers = MAX_RESPONSES_PER_BATCH

        while len(used_this_batch) < max_speakers:
            latest_user_message = self._latest_user_message()
            eligible_names, addressable_names = self.scene_manager.eligible_characters()
            decision = self.turn_router.decide_next_speaker(
                transcript=self.get_transcript(),
                user_character_name=self.user_character["name"],
                used_this_batch=used_this_batch,
                eligible_names=eligible_names,
                addressable_names=addressable_names,
                latest_user_message=latest_user_message,
                scene_state=self.scene_manager.describe(),
                responded_to_latest=self._responders_since_latest_user_message()
            )

            speaker_name = decision["next_speaker"]
            if speaker_name == END_INTERACTION:
                self._emit("end", reason=decision.get("reason", ""))
                return

            self._emit(
                "route",
                speaker=speaker_name,
                reason=decision.get("reason", ""),
                intensity=decision.get("intensity")
            )

            if tier is None:
                tier, source = self._resolve_tier(decision.get("intensity"))
                profile = LENGTH_PROFILES[tier]
                max_speakers = min(MAX_RESPONSES_PER_BATCH, profile["max_speakers"])
                self._emit("batch_status", turn=turn, tier=tier, source=source, thinking=think)

            character = character_by_name[speaker_name]
            prompt = f"""
Here is the story and conversation so far:

{self.get_transcript()}

CURRENT SCENE STATE:
{self.scene_manager.describe()}

Write {character.name}'s next turn.

Narration inside single asterisks describes completed actions, expressions,
movement, and observable surroundings. Spoken dialogue stays outside asterisks.
Respect the user's narrative directions and the established scene. Do not
control the user character or invent their dialogue, actions, thoughts, or
feelings. Do not repeat existing dialogue or narration.

SCENE CONSISTENCY:
- Respect each character's recorded location and participation state.
- Do not describe yourself as physically present in a location where the scene
  state places you elsewhere unless the story explicitly depicts your arrival.
- Do not move another character unless the user or the scene explicitly
  establishes that movement.
- A character marked silent should not be made to speak unless the user
  explicitly calls on them. The router should only select you when eligible.
{build_length_block(profile)}"""

            response = generate_response(
                character.create_system_prompt(self.user_character),
                prompt,
                think=think,
                num_predict=profile["num_predict"]
            )
            character_segments = self.parse_segments(response)

            if not character_segments and think:
                # Thinking can consume the whole token budget and leave no
                # visible reply. Retry once without thinking.
                self._emit(
                    "notice",
                    text=f"{character.name} ran out of tokens while thinking; retrying without thinking."
                )
                response = generate_response(
                    character.create_system_prompt(self.user_character),
                    prompt,
                    think=False,
                    num_predict=profile["num_predict"]
                )
                character_segments = self.parse_segments(response)

            if not character_segments:
                self._emit(
                    "notice",
                    text=f"{character.name} generated an empty response; ending this batch."
                )
                return

            character_segments = trim_segments(character_segments, profile)
            self.add_message(character.name, character_segments, turn, batch, "character", tier)
            self._emit(
                "message",
                speaker=character.name,
                segments=character_segments,
                message_type="character",
                turn=turn
            )
            used_this_batch.append(character.name)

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
            self.add_message(self.user_character["name"], segments, turn, 0, "user")
            self._run_response_batch(turn, 1, think=True if think_once else None)
        return True

    def continue_conversation(self, think_once=False):
        """Run another batch of up to three responses for the latest turn."""
        if not self.history:
            return False
        with self._atomic():
            turn = self.current_turn
            batch = self._last_batch_number(turn) + 1
            self._run_response_batch(turn, batch, think=True if think_once else None)
        return True

    def retry(self, think_once=False):
        """Regenerate the latest AI response batch, keeping the user's message.

        If the latest turn has no AI replies yet, this runs its first batch.
        The old batch is only gone once the new one succeeds.
        """
        if not self.history:
            return False
        with self._atomic():
            turn = self.current_turn
            batch = self._last_batch_number(turn)
            if batch == 0:
                batch = 1
            else:
                self.store.delete_batch(self.thread_id, turn, batch)
                self.history = [
                    entry for entry in self.history
                    if not (entry["turn"] == turn and entry["batch"] == batch)
                ]
                self._restore_scene_from_history()
            self._run_response_batch(turn, batch, think=True if think_once else None)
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
