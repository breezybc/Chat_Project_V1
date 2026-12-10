"""Physical conditions that drift (ROADMAP task 10, conditions.py)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import conditions  # noqa: E402
from character_state import CharacterState  # noqa: E402
from story_pack import load_pack  # noqa: E402
from test_persistence import EngineTestCase  # noqa: E402

ANKLE = conditions.load([{
    "name": "ankle", "start": 1,
    "signs": ["", "A dull ache.", "Stiff when cutting.", "Sharp pain planting.", "Barely takes weight."],
    "strain": ["match", "sprint", "drill"], "hurt": ["lands awkwardly", "goes down"],
    "treat": ["ice", "tape", "brace"], "carers": ["trainer"],
}], "test")[0]


def message(speaker, narration="", dialogue=""):
    segments = []
    if narration:
        segments.append({"type": "narration", "text": narration})
    if dialogue:
        segments.append({"type": "dialogue", "text": dialogue})
    return {"speaker": speaker, "segments": segments}


def read(*messages, present=True, trusted=()):
    return conditions.read_batch(ANKLE, "Bonnie", list(messages), present, list(trusted), ["Bonnie", "Maddie"])


class ReadingTests(unittest.TestCase):
    def test_play_in_her_scene_is_strain(self):
        self.assertEqual(read(message("Eric", "The sprint drill starts."))["strain"], 1)
        self.assertEqual(read(message("Eric", "The sprint drill starts."), present=False)["strain"], 0)
        self.assertEqual(read(message("Eric", dialogue="Want to watch the match later?"))["strain"], 0)

    def test_a_knock_names_her(self):
        self.assertTrue(read(message("Maddie", "Bonnie lands awkwardly after the header."))["hurt"])
        self.assertFalse(read(message("Maddie", "Maddie lands awkwardly."))["hurt"])
        self.assertTrue(read(message("Bonnie", "She goes down hard and gets up fast."))["hurt"])

    def test_treatment_counts_from_someone_she_trusts_or_a_trainer(self):
        self.assertFalse(read(message("Maddie", "Maddie hands Bonnie an ice pack."))["treated"])
        self.assertTrue(read(message("Maddie", "Maddie hands Bonnie an ice pack."), trusted=["Maddie"])["treated"])
        self.assertTrue(read(message("Eric", "The trainer tapes Bonnie up properly."))["treated"])
        self.assertTrue(read(message("Malik", "He kneels and helps Bonnie with the ice."), trusted=["Malik"])["treated"])


class DriftTests(unittest.TestCase):
    def setUp(self):
        self.record = conditions.new_record(ANKLE)

    def test_strain_adds_up(self):
        for _ in range(conditions.STRAIN_STEP - 1):
            self.assertIsNone(conditions.apply(self.record, {"strain": 1, "hurt": None, "treated": None}, 0))
        self.assertEqual(conditions.apply(self.record, {"strain": 1, "hurt": None, "treated": None}, 0), (1, 2))

    def test_a_knock_and_a_cap(self):
        for _ in range(6):
            conditions.apply(self.record, {"strain": 0, "hurt": "x", "treated": None}, 0)
        self.assertEqual(self.record["level"], conditions.MAX_LEVEL)

    def test_treatment_once_a_day(self):
        self.record["level"] = 3
        conditions.apply(self.record, {"strain": 0, "hurt": None, "treated": "ice"}, 2)
        conditions.apply(self.record, {"strain": 0, "hurt": None, "treated": "ice"}, 2)
        self.assertEqual(self.record["level"], 2)
        conditions.apply(self.record, {"strain": 0, "hurt": None, "treated": "ice"}, 3)
        self.assertEqual(self.record["level"], 1)

    def test_rest_heals_quiet_days(self):
        self.record["level"] = 3
        self.assertEqual(conditions.rest(self.record, 1), None)
        self.assertEqual(conditions.rest(self.record, 4), (3, 1))
        conditions.apply(self.record, {"strain": 1, "hurt": None, "treated": None}, 4)
        self.assertIsNone(conditions.rest(self.record, 5))

    def test_bad_cards_are_refused(self):
        for bad in ([{"name": "x", "signs": ["a"]}], [{"signs": [""] * 5}], "ankle",
                    [{"name": "x", "signs": [""] * 5, "start": 9}]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                conditions.load(bad, "test")


class StateTests(unittest.TestCase):
    def test_signs_show_in_her_own_prompt_only_and_state_shows_the_level(self):
        state = CharacterState([{"name": "Bonnie", "conditions": [ANKLE]}, {"name": "Maddie"}], {"name": "Eric"})
        self.assertIn("- Body: A dull ache.", state.block("Bonnie"))
        self.assertNotIn("ankle", state.block("Bonnie"))
        self.assertEqual(state.block("Maddie"), "")
        self.assertIn("ankle: level 1 of 4", state.describe("Bonnie"))
        state.state["conditions"]["Bonnie"]["ankle"]["level"] = 0
        self.assertNotIn("Body", state.block("Bonnie"))

    def test_the_pitch_rivals_ankle_never_names_itself(self):
        pack = load_pack(Path(__file__).resolve().parents[1] / "stories" / "pitch_rivals")
        bonnie = next(c for c in pack["characters"] if c["name"] == "Bonnie")
        self.assertEqual(len(bonnie["conditions"]), 1)
        for sign in bonnie["conditions"][0]["signs"]:
            self.assertNotIn("ankle", sign.lower())


class EngineTests(EngineTestCase):
    def test_play_wears_it_down_and_undo_restores_it(self):
        self.conv.profile("Alex")["conditions"] = [ANKLE]
        self.conv.character_state.profiles["Alex"]["conditions"] = [ANKLE]
        for _ in range(conditions.STRAIN_STEP):
            self.say("*The sprint drill goes on.* Again!", "Alex")
        self.assertEqual(self.conv.character_state.state["conditions"]["Alex"]["ankle"]["level"], 2)
        self.assertTrue(self.conv.undo_last_turn())
        self.assertEqual(self.conv.character_state.state["conditions"]["Alex"]["ankle"]["strain"], 2)


if __name__ == "__main__":
    unittest.main()
