"""Offline tests for the motif guard (words recent turns keep repeating)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

from length_profiles import build_profile  # noqa: E402
from main import motif_line  # noqa: E402
from motif_guard import motif_report, overused_words, strip_tics, tics  # noqa: E402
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


class TicTests(unittest.TestCase):
    """Error 31 again (dec9b): Bonnie said "babe" in 17 of her 25 replies."""

    STYLE = "drawn-out 'obviously' and 'literally'; calls people 'babe'; last names ('Roberts')"

    def test_tics_are_the_quoted_words_of_a_speech_style(self):
        self.assertEqual(tics(self.STYLE), ["obviously", "literally", "babe"])
        self.assertEqual(tics("pet names like 'princess' and 'baby girl'"), ["princess", "baby girl"])

    def test_her_own_tic_in_either_of_her_last_two_replies(self):
        own = ['"Pass to me, babe."', '"Nice cross."']
        self.assertEqual(overused_words([], own=own, own_tics=["babe"]), ["babe"])
        self.assertEqual(overused_words([], own=own + ["Okay.", "Fine."], own_tics=["babe"]), [])

    def test_someone_elses_tic_is_flagged_at_once(self):
        texts = ['"Pass to me, babe."']
        self.assertEqual(overused_words(texts, borrowed=["babe"]), ["babe"])
        self.assertEqual(overused_words(texts, borrowed=["babe"], own_tics=["babe"]), [])

    def test_tagged_on_tics_are_cut(self):
        cases = {
            '"Don\'t worry, babe, I won\'t trip."': '"Don\'t worry, I won\'t trip."',
            '"Babe, no. Navy with that?"': '"No. Navy with that?"',
            '"Pass to me, babe. Obviously."': '"Pass to me."',
            '"But babe, if the GPS says so."': '"But if the GPS says so."',
            '"Top speed is cute, obviously."': '"Top speed is cute."',
            '"I literally ran."': '"I literally ran."',
            '"Hi, babe." "Bye, babe."': '"Hi." "Bye."',
        }
        for before, after in cases.items():
            with self.subTest(before=before):
                segments, _ = strip_tics([{"type": "dialogue", "text": before}], ["babe", "obviously", "literally"])
                self.assertEqual(segments, [{"type": "dialogue", "text": after}])
        self.assertEqual(strip_tics([{"type": "dialogue", "text": '"Obviously."'}], ["obviously"]), ([], 1))
        narration = [{"type": "narration", "text": "Babe, she thinks."}]
        self.assertEqual(strip_tics(narration, ["babe"]), (narration, 0))


class MotifEngineTests(EngineTestCase):
    def test_a_tic_used_last_turn_is_cut_this_turn(self):
        self.conv.profile("Alex")["speech_style"] = "Calls people 'babe'."
        self.conv.story["characters"][0]["speech_style"] = "Calls people 'babe'."
        self.models.scripted["Alex"] = ['"Nice pass, babe."', '"Again, babe. Faster."']
        self.say("Hm.", "Alex")
        self.say("Again?", "Alex")
        self.assertEqual(self.conv.history[1]["segments"][-1]["text"], '"Nice pass, babe."')
        self.assertEqual(self.conv.history[-1]["segments"][-1]["text"], '"Again. Faster."')

    def test_the_motifs_reach_debug(self):
        # Error 76 (Eric, Dec 10): the phrase, its uses over the last 20
        # turns and who said it, shown in /debug; nothing is cut for it.
        self.models.scripted["Alex"] = [f'"{line}"' for line in (
            "Quit spinning your football.", "He keeps spinning his football.", "Still spinning the football?")]
        for _ in range(3):
            self.say("Hm.", "Alex")
        self.say("Anyway.", "Alex")
        motifs = [e for e in self.events if e["type"] == "motifs"][-1]
        self.assertEqual(motifs["motifs"][0], {"phrase": "spinning your football", "uses": 3, "by": {"Alex": 3}})
        self.assertEqual(motif_line({**motifs, "motifs": motifs["motifs"][:1]}),
                         '[motifs, last 20 turns: "spinning your football" 3 (Alex 3)]')
        # Measured, not cut: the reply keeps its words.
        self.assertEqual(self.conv.history[5]["segments"][-1]["text"], '"Still spinning the football?"')

    def test_the_report_counts_speakers_and_the_last_20_turns(self):
        lines = [("user", "Eric", "Go.")]
        for who, text in (("Bonnie", "The sticky floor again."), ("Maddie", "Mind the sticky floor."),
                          ("Malik", "This sticky floor, man."), ("Bonnie", "Sticky floor, babe.")):
            lines += [("character", who, text), ("user", "Eric", "Hm.")]
        [found] = motif_report(lines)
        # ("Sticky floor, babe." opens a sentence: a capital could be a name.)
        self.assertEqual((found["phrase"], found["uses"]), ("sticky floor", 3))
        self.assertEqual(found["by"], {"Maddie": 1, "Malik": 1, "Bonnie": 1})
        # Older than 20 turns doesn't count; names never do.
        self.assertEqual(motif_report(lines[:7] + [("user", "Eric", "Hm.")] * 20), [])
        self.assertEqual(motif_report([("character", "Bonnie", "he asks malik again."), ("user", "Eric", ".")] * 5,
                                      exempt="Malik"), [])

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
