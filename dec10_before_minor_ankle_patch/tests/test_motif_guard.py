"""Offline tests for the motif guard (words recent turns keep repeating)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from length_profiles import build_profile  # noqa: E402
from motif_guard import overused_words  # noqa: E402
from prompts import build_turn_prompt  # noqa: E402
from test_persistence import EngineTestCase  # noqa: E402

LOOP = [
    "*Glitter still on her cheek.* \"Fine, Roberts.\"",
    "\"You've got glitter everywhere, babe.\"",
    "*She flicks a fleck of glittery tape off her boot.* \"Babe, focus.\"",
    "\"Right, the drill. Let's go.\"",
]


class OverusedWordsTests(unittest.TestCase):
    def test_a_word_in_three_messages_is_flagged(self):
        self.assertEqual(overused_words(LOOP), ["glitter"])

    def test_common_words_and_names_are_not(self):
        texts = ["Roberts, look right here.", "Look, Roberts, I know.", "Right, Roberts. I know."]
        self.assertEqual(overused_words(texts), [])

    def test_the_users_own_topic_is_exempt(self):
        self.assertEqual(overused_words(LOOP, exempt="Did the glitter come off?"), [])

    def test_a_card_word_needs_more_uses(self):
        texts = ["My spreadsheet says no.", "Spreadsheet's updated.", "It's in the spreadsheet."]
        signature = "I have a spreadsheet. A real one, with colors."
        self.assertEqual(overused_words(texts), ["spreadsheet"])
        self.assertEqual(overused_words(texts, signature=signature), [])
        self.assertEqual(overused_words(texts + ["Spreadsheet, again."], signature=signature), ["spreadsheet"])

    def test_only_recent_messages_count(self):
        self.assertEqual(overused_words(LOOP[:3] + ["Okay."] * 8), [])

    def test_prompt_section(self):
        prompt = build_turn_prompt("Maddie", "", "", build_profile("low", "mixed"), user_name="Eric",
                                   overused=["glitter", "babe"])
        self.assertIn("OVERUSED LATELY: glitter, babe.", prompt)
        self.assertNotIn("OVERUSED", build_turn_prompt("Maddie", "", "", build_profile("low", "mixed"), user_name="Eric"))


class MotifEngineTests(EngineTestCase):
    def test_the_loop_reaches_the_next_prompt(self):
        self.models.scripted["Alex"] = [f'"{line}"' for line in (
            "That glitter is everywhere.", "Who brought glitter to practice?", "I'm still finding glitter.")]
        for _ in range(3):
            self.say("Hm.", "Alex")
        self.say("Anyway.", "Alex")
        _, prompt, _ = self.models.turn_prompts[-1]
        self.assertIn("OVERUSED LATELY: glitter.", prompt)


if __name__ == "__main__":
    unittest.main()
