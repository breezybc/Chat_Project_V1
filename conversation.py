import re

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
    def __init__(self, characters, user_character, thinking=CHARACTER_THINKING):
        self.characters = characters
        self.user_character = user_character
        self.history = []
        self.next_turn_id = 1
        self.thinking = thinking
        self.length_mode = "auto"
        self.turn_router = TurnRouter(characters)
        self.scene_manager = SceneManager(
            [character.name for character in characters],
            user_character["name"]
        )

    def set_thinking(self, enabled):
        self.thinking = bool(enabled)

    def set_length_mode(self, mode):
        if mode not in LENGTH_MODES:
            raise ValueError(f"Length mode must be one of: {', '.join(LENGTH_MODES)}")
        self.length_mode = mode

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

    def add_message(self, speaker, segments, turn_id, message_type):
        entry = {
            "turn_id": turn_id,
            "speaker": speaker,
            "message_type": message_type,
            "segments": segments
        }
        self.history.append(entry)
        changes = self.scene_manager.process_message(speaker, segments)
        entry["scene_snapshot"] = self.scene_manager.snapshot()
        return changes

    def _restore_scene_from_history(self):
        if self.history and "scene_snapshot" in self.history[-1]:
            self.scene_manager.restore(self.history[-1]["scene_snapshot"])
        else:
            self.scene_manager.reset()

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

    def _print_segments(self, speaker, segments):
        print(f"\n{speaker}:")
        for segment in segments:
            if segment["type"] == "narration":
                print(f"*{segment['text']}*")
            else:
                print(segment["text"])

    def _resolve_tier(self, router_intensity):
        if self.length_mode != "auto":
            return self.length_mode, "manual"
        if router_intensity in LENGTH_PROFILES:
            return router_intensity, "auto"
        return "low", "auto"

    def _print_batch_status(self, tier, source, think):
        status = f"[Scene: {tier.upper()} ({source}) | thinking {'on' if think else 'off'}"
        if tier == "high" and not think:
            status += " | /think on or prefix !think for deeper replies"
        print(f"\n{status}]")

    def _run_response_batch(self, turn_id, think=None):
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
                print("\n[The interaction has naturally concluded.]")
                if decision.get("reason"):
                    print(f"[Router: {decision['reason']}]")
                return

            if tier is None:
                tier, source = self._resolve_tier(decision.get("intensity"))
                profile = LENGTH_PROFILES[tier]
                max_speakers = min(MAX_RESPONSES_PER_BATCH, profile["max_speakers"])
                self._print_batch_status(tier, source, think)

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
                print(f"\n[{character.name} ran out of tokens while thinking; retrying without thinking.]")
                response = generate_response(
                    character.create_system_prompt(self.user_character),
                    prompt,
                    think=False,
                    num_predict=profile["num_predict"]
                )
                character_segments = self.parse_segments(response)

            if not character_segments:
                print(f"\n[{character.name} generated an empty response; ending this batch.]")
                return

            character_segments = trim_segments(character_segments, profile)
            self.add_message(character.name, character_segments, turn_id, "character")
            self._print_segments(character.name, character_segments)
            used_this_batch.append(character.name)

        print(f"\n[Response limit reached: {max_speakers} AI responses for a {tier} scene.]")

    def user_message(self, message, think_once=False):
        """Add a user turn and run a response batch.

        `think_once` turns thinking on for this batch only.
        """
        turn_id = self.next_turn_id
        starting_index = len(self.history)
        segments = self.parse_segments(message)

        try:
            self.add_message(self.user_character["name"], segments, turn_id, "user")
            self._run_response_batch(turn_id, think=True if think_once else None)
        except Exception:
            del self.history[starting_index:]
            self._restore_scene_from_history()
            raise

        self.next_turn_id += 1

    def continue_conversation(self, think_once=False):
        """Run another batch of up to three responses for the latest user turn."""
        last_user_entry = next(
            (entry for entry in reversed(self.history)
             if entry["message_type"] == "user"),
            None
        )
        if last_user_entry is None:
            return False

        starting_index = len(self.history)
        turn_id = last_user_entry["turn_id"]
        try:
            self._run_response_batch(turn_id, think=True if think_once else None)
        except Exception:
            del self.history[starting_index:]
            self._restore_scene_from_history()
            raise
        return True

    def undo_last_turn(self):
        last_user_index = None
        for index in range(len(self.history) - 1, -1, -1):
            if self.history[index]["message_type"] == "user":
                last_user_index = index
                break

        if last_user_index is None:
            return False

        del self.history[last_user_index:]
        self._restore_scene_from_history()

        if self.history:
            self.next_turn_id = max(entry["turn_id"] for entry in self.history) + 1
        else:
            self.next_turn_id = 1
        return True

    def reset(self):
        self.history = []
        self.next_turn_id = 1
        self.scene_manager.reset()
