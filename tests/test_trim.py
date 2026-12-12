"""Offline tests for sentence splitting and length trimming."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

from length_profiles import DETAILED_INTIMATE, LENGTH_PROFILES, build_profile  # noqa: E402
from reply_cleanup import trim_segments  # noqa: E402
from text_utils import split_sentences  # noqa: E402

LOW = LENGTH_PROFILES["low"]
HIGH = LENGTH_PROFILES["high"]


def dialogue(text):
    return {"type": "dialogue", "text": text}


def narration(text):
    return {"type": "narration", "text": text}


class SplitSentencesTests(unittest.TestCase):
    def test_splits_quoted_sentences_and_keeps_fragment(self):
        self.assertEqual(
            split_sentences('"I think we should leave." He sighs. "Right now!" And then'),
            ['"I think we should leave."', "He sighs.", '"Right now!"', "And then"],
        )

    def test_abbreviations_do_not_end_sentences(self):
        self.assertEqual(
            split_sentences('"And Mr. Hale left." Dr. Lee nods. "St. Ives, no doubt."'),
            ['"And Mr. Hale left."', "Dr. Lee nods.", '"St. Ives, no doubt."'],
        )

    def test_ellipsis_and_speech_tags_stay_whole(self):
        self.assertEqual(
            split_sentences('Wait... what? "Really?" she said.'),
            ["Wait... what?", '"Really?" she said.'],
        )


class TrimSegmentsTests(unittest.TestCase):
    def test_untrimmed_text_keeps_line_breaks(self):
        segments = [dialogue('"Grab him that coffee."\n"Then sit down."')]
        self.assertEqual(trim_segments(segments, LOW), segments)

    def test_cut_closes_open_quote(self):
        self.assertEqual(
            trim_segments([dialogue('"One. Two. Three."')], LOW),
            [dialogue('"One. Two."')],
        )

    def test_low_tier_limits_beats_and_sentences(self):
        segments = [
            narration("Alex grins and slaps the table. The cups rattle."),
            dialogue('"Come on. It will be fun. Trust me."'),
            narration("He leans in closer."),
        ]
        self.assertEqual(
            trim_segments(segments, LOW),
            [narration("Alex grins and slaps the table."), dialogue('"Come on. It will be fun."')],
        )

    def test_drops_unfinished_final_dialogue_fragment(self):
        trimmed = trim_segments(
            [narration("He nods."), dialogue('"Sure." "And then we')], HIGH
        )
        self.assertEqual(trimmed[-1], dialogue('"Sure."'))

    def test_keeps_unpunctuated_narration(self):
        segments = [narration("He shrugs")]
        self.assertEqual(trim_segments(segments, LOW), segments)

    def test_never_trims_to_nothing(self):
        segments = [dialogue("no punctuation at all")]
        self.assertEqual(trim_segments(segments, LOW), segments)


class DetailedIntimateTests(unittest.TestCase):
    def test_only_intimate_with_thinking(self):
        self.assertEqual(build_profile("low", "intimate", detailed=True)["label"], "DETAILED INTIMATE")
        self.assertEqual(build_profile("high", "intimate")["label"], "EXTENDED INTIMATE")
        for tier in LENGTH_PROFILES:
            self.assertEqual(build_profile(tier, "mixed", detailed=True), build_profile(tier, "mixed"))
        self.assertIn("NARRATION", build_profile("high", "intimate", narrator=True, detailed=True)["label"])

    def test_two_hundred_words_survive_however_they_are_split(self):
        sentence = "She leans in slowly and lets the quiet hold them there. "      # 11 words
        for beats, each in ((1, 10), (4, 5), (7, 3)):
            segments = [narration((sentence * each).strip()) for _ in range(beats)]
            words = sum(len(s["text"].split()) for s in segments)
            if beats == 1:
                segments += [narration((sentence * 10).strip())]
                words += 110
            kept = trim_segments(segments, DETAILED_INTIMATE)
            self.assertEqual(sum(len(s["text"].split()) for s in kept), words)

    def test_a_runaway_reply_ends_at_the_word_limit(self):
        sentence = "She leans in slowly and lets the quiet hold them there. "
        kept = trim_segments([narration((sentence * 9).strip()) for _ in range(6)], DETAILED_INTIMATE)
        words = sum(len(s["text"].split()) for s in kept)
        self.assertTrue(250 <= words <= DETAILED_INTIMATE["word_limit"], words)
        self.assertTrue(kept[-1]["text"].endswith("."))


if __name__ == "__main__":
    unittest.main()
