"""Arc changes that retire a hard line (ROADMAP task 10, card arc.retires)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_card_reload import PitchRivalsTestCase  # noqa: E402

RESPECT = "Rivalry with Maddie can become grudging respect, maybe friendship"
APOLOGY = "Apologizing to Maddie in front of the team."


class RetireTests(PitchRivalsTestCase):
    def proposal(self, line_text):
        state = self.conv.character_state
        lines = self.conv.card_profiles["Bonnie"]["arc"]["can_change"]
        line = lines.index(line_text) + 1
        sentence = {"text": "Bonnie admits Maddie earned it.", "speaker": "Bonnie", "index": None}
        for scene, day in (("s1", 0), ("s2", 1)):
            entry, _ = state._notice("Bonnie", scene, day, sentence, [], line=line, text=line_text)
        change = {"field": "personality", "action": "add", "text": "Gives Maddie credit when she earns it."}
        return state.add_proposals("Bonnie", [change], [entry])[0], change

    def test_accepting_the_development_retires_the_hard_line(self):
        self.assertIn(APOLOGY, self.conv.profile("Bonnie")["hard_lines"])
        stored, change = self.proposal(RESPECT)
        self.conv.settle_proposals("Bonnie", [(stored["id"], change)])
        self.assertNotIn(APOLOGY, self.conv.profile("Bonnie")["hard_lines"])
        self.assertIn("Slut-shaming another woman, even Maddie.", self.conv.profile("Bonnie")["hard_lines"])
        retired = [e for e in self.events if e.get("type") == "retired"]
        self.assertEqual(retired[-1]["lines"], [APOLOGY])
        # The agency check no longer lists it.
        self.assertNotIn(APOLOGY, str(self.conv.agency.profiles["Bonnie"].get("hard_lines")))
        # Undo of the turn brings it back.
        self.conv.undo_last_turn()
        self.assertIn(APOLOGY, self.conv.profile("Bonnie")["hard_lines"])

    def test_rejecting_it_or_another_line_keeps_the_hard_line(self):
        stored, _ = self.proposal(RESPECT)
        self.conv.settle_proposals("Bonnie", [(stored["id"], None)])
        self.assertIn(APOLOGY, self.conv.profile("Bonnie")["hard_lines"])
        stored, change = self.proposal("Learns to lose in front of people and stay")
        self.conv.settle_proposals("Bonnie", [(stored["id"], change)])
        self.assertIn(APOLOGY, self.conv.profile("Bonnie")["hard_lines"])

    def test_the_loader_checks_retires(self):
        arc = self.conv.card_profiles["Bonnie"]["arc"]
        self.assertEqual(arc["retires"], [{"when": RESPECT, "hard_line": APOLOGY}])


if __name__ == "__main__":
    unittest.main()
