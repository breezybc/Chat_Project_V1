"""Character details on demand (ROADMAP task 9, details.py)."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import details  # noqa: E402
from story_pack import StoryPackError, load_pack  # noqa: E402
from test_persistence import EngineTestCase  # noqa: E402

BALLET = {"when": ["ballet", "dance"], "text": "Did ballet until 14; still stretches like a dancer."}
CAR = {"when": ["Mustang", "her car"], "text": "Her white Mustang is the one thing she washes herself."}


class MatchingTests(unittest.TestCase):
    def test_a_trigger_word_brings_its_detail(self):
        self.assertEqual(details.matching([BALLET, CAR], "You move like you took ballet."), [BALLET])

    def test_word_forms_match(self):
        for text in ("She was dancing.", "They danced all night.", "Two dances.", "One dance."):
            with self.subTest(text=text):
                self.assertEqual(details.matching([BALLET], text), [BALLET])

    def test_whole_words_only(self):
        self.assertEqual(details.matching([{"when": ["art"], "text": "Paints."}], "Start the party."), [])

    def test_phrases_and_case(self):
        self.assertEqual(details.matching([CAR], "Is HER  CAR outside?"), [CAR])

    def test_latest_mention_first(self):
        self.assertEqual(details.matching([BALLET, CAR], "The Mustang? Forget it. Ballet is harder."),
                         [BALLET, CAR])
        self.assertEqual(details.matching([BALLET, CAR], "Ballet is harder. Nice Mustang."), [CAR, BALLET])

    def test_nothing_touched_gives_no_section(self):
        self.assertEqual(details.block("Bonnie", [BALLET], "Pass the ball."), "")
        self.assertEqual(details.block("Bonnie", [], "ballet"), "")

    def test_the_cap(self):
        many = [{"when": ["drill"], "text": f"Detail {i} " + "x" * 150} for i in range(10)]
        text = details.block("Bonnie", many, "Run the drill.")
        body = text.split("\n", 1)[1]
        self.assertLessEqual(len(body), details.LIMIT)
        self.assertEqual(body.count("- Detail"), 3)
        self.assertTrue(text.startswith("DETAILS ABOUT BONNIE"))


class LoaderTests(unittest.TestCase):
    def pack(self, card_details):
        folder = Path(tempfile.mkdtemp())
        (folder / "characters").mkdir()
        (folder / "story.json").write_text(json.dumps({"title": "T", "premise": "P"}))
        card = {"name": "Alex", "personality": "Bold."}
        if card_details is not None:
            card["details"] = card_details
        (folder / "characters" / "alex.json").write_text(json.dumps(card))
        (folder / "characters" / "eric.json").write_text(json.dumps(
            {"name": "Eric", "personality": "Calm.", "is_user": True}))
        return load_pack(folder)

    def alex(self, pack):
        return next(c for c in pack["characters"] if c["name"] == "Alex")

    def test_loads_and_defaults(self):
        self.assertEqual(self.alex(self.pack([BALLET]))["details"], [BALLET])
        self.assertEqual(self.alex(self.pack(None))["details"], [])
        self.assertEqual(self.alex(self.pack([{"when": "ballet", "text": " Two  spaces "}]))["details"],
                         [{"when": ["ballet"], "text": "Two spaces"}])

    def test_bad_details_are_refused(self):
        for bad in ("ballet", [{"text": "No triggers"}], [{"when": ["x"]}], [{"when": [], "text": "t"}]):
            with self.subTest(bad=bad), self.assertRaises(StoryPackError):
                self.pack(bad)

    def test_the_pitch_rivals_cards_carry_details(self):
        pack = load_pack(Path(__file__).resolve().parents[1] / "stories" / "pitch_rivals")
        for character in pack["characters"]:
            for detail in character["details"]:
                self.assertNotIn("ankle", detail["text"].lower(), character["name"])   # Eric, Dec 7
        self.assertTrue(all(c["details"] for c in pack["characters"] if c["name"] in ("Bonnie", "Maddie", "Malik")))


class TurnPromptTests(EngineTestCase):
    def test_only_the_speaker_whose_detail_is_touched_gets_it(self):
        self.conv.profile("Alex")["details"] = [BALLET]
        self.conv.profile("Jordan")["details"] = [CAR]
        self.say("Alex, did you ever do ballet?", "Alex", "Jordan")
        prompts = {p[1].split("Write ", 1)[1].split("'s", 1)[0]: p[1] for p in self.models.turn_prompts}
        self.assertIn(BALLET["text"], prompts["Alex"])
        self.assertNotIn("DETAILS ABOUT", prompts["Jordan"])

    def test_a_detail_drops_out_when_the_talk_moves_on(self):
        self.conv.profile("Alex")["details"] = [BALLET]
        self.say("Alex, did you ever do ballet?", "Alex")
        for text in ("What's for dinner?", "And tomorrow?"):
            self.say(text, "Alex")
        self.assertNotIn(BALLET["text"], self.models.turn_prompts[-1][1])

    def test_her_own_mention_does_not_keep_it(self):
        # Live, dec9e: Bonnie's own "Mustang" kept the detail in her prompt.
        self.conv.profile("Alex")["details"] = [CAR]
        self.models.scripted["Alex"] = ['"My Mustang is spotless."', '"Sure."']
        self.say("Morning, Alex.", "Alex")
        self.say("Ready?", "Alex")
        self.assertNotIn(CAR["text"], self.models.turn_prompts[-1][1])


if __name__ == "__main__":
    unittest.main()
