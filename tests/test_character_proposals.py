"""Characters proposing plans to each other (ROADMAP task 10)."""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import agency as agency_module  # noqa: E402
from agency import proposes_to_others  # noqa: E402
from test_persistence import EngineTestCase  # noqa: E402


def said(text):
    return [{"type": "dialogue", "text": text}]


class PreCheckTests(unittest.TestCase):
    def test_a_cue_and_a_name_or_the_group(self):
        for text in ("Jordan, let's race to the fence.", "You two should come to the Rat tonight.",
                     "Want to swap spots, Taylor?", "Bet you can't beat me, Jordan."):
            with self.subTest(text=text):
                self.assertTrue(proposes_to_others(said(text), ["Jordan", "Taylor"]))

    def test_no_cue_or_nobody_named(self):
        for text in ("Jordan is fast.", "Let's go, Eric.", "Want to grab food?", "Nice pass, Jordan."):
            with self.subTest(text=text):
                self.assertFalse(proposes_to_others(said(text), ["Jordan", "Taylor"]))
        self.assertFalse(proposes_to_others([{"type": "narration", "text": "Let's go, Jordan."}], ["Jordan"]))

    def test_a_plan_for_us_without_a_name(self):
        # dec9b: Maddie to Bonnie, with no name in it.
        for text in ("Let's go find a spot where the cameras can't see us argue about stats.",
                     "Maybe we can all go back inside before Coach asks about leg day."):
            self.assertTrue(proposes_to_others(said(text), ["Jordan"], user="Eric"), text)
        for text in ("Let's go, Eric.", "Eric, we should leave."):
            self.assertFalse(proposes_to_others(said(text), ["Jordan"], user="Eric"), text)
        self.assertFalse(proposes_to_others(said("Let's go find a spot."), [], user="Eric"))   # nobody else here


class EngineTests(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.calls = []
        patch = mock.patch.object(agency_module, "generate_agency_response", self.agency)
        patch.start()
        self.addCleanup(patch.stop)

    def agency(self, system_prompt, user_prompt, num_predict=0):
        self.calls.append((system_prompt, user_prompt))
        if "DECISION CHECK" in system_prompt and "Message from" not in user_prompt and \
                "LATEST MESSAGE:\nAlex:" in user_prompt and "race" in user_prompt:
            return json.dumps({"proposal": {"found": True, "summary": "race Jordan to the fence after the drill",
                                            "significance": "significant", "affected": ["Jordan", "Alex"]},
                               "revisits": [], "withdrawn": [], "days_passed": 0, "circumstances_changed": []})
        if "TASK A" in system_prompt:
            return json.dumps({"new": {"Jordan": {"motive_fit": -1, "concern": "Wants to rest"}}})
        return json.dumps({"proposal": {"found": False}, "revisits": [], "withdrawn": [],
                           "days_passed": 0, "circumstances_changed": []})

    def test_a_character_proposal_opens_a_decision_for_the_others(self):
        self.models.scripted["Alex"] = ['"Jordan, let\'s race to the fence after this. Loser buys."']
        self.say("Good drill, everyone.", "Alex", "Jordan")
        decisions = self.conv.agency.open_decisions()
        self.assertEqual(len(decisions), 1)
        self.assertEqual(decisions[0]["proposer"], "Alex")
        self.assertEqual(list(decisions[0]["positions"]), ["Jordan"])      # never the proposer
        alex_check = [s for s, u in self.calls if "LATEST MESSAGE:\nAlex:" in u]
        self.assertIn("Alex, an AI character", alex_check[0])
        self.assertNotIn("- Alex (", alex_check[0])                         # not one who chooses
        jordan_prompt = [p[1] for p in self.models.turn_prompts if "Write Jordan's next turn" in p[1]][0]
        self.assertIn("Alex's proposal to race Jordan", jordan_prompt)
        # Saved with Alex's message: undo takes it back.
        self.conv.undo_last_turn()
        self.assertEqual(self.conv.agency.open_decisions(), [])

    def test_a_plain_reply_costs_no_call(self):
        self.say("Good drill, everyone.", "Alex", "Jordan")
        self.assertFalse([u for s, u in self.calls if "LATEST MESSAGE:\nAlex:" in u])
        self.assertEqual(self.conv.agency.user["name"], "Eric")              # restored after any check


if __name__ == "__main__":
    unittest.main()
