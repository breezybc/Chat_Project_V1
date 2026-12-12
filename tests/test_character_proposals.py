"""Characters proposing plans to each other (ROADMAP task 10)."""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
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


class OwnDecisionTests(unittest.TestCase):
    def test_a_character_revisiting_their_own_position_is_not_argued_with(self):
        # live, dec10b: Eric's "Bonnie, tell her she's invited" left Bonnie
        # refusing; her own reply to Maddie revisited that decision, and her
        # position (she has no profile while she's the proposer) crashed the
        # check with a KeyError.
        agency = agency_module.Agency([{"name": "Bonnie"}, {"name": "Maddie"}], {"name": "Eric"})
        agency.state["decisions"].append({
            "id": 1, "proposer": "Eric", "summary": "Bonnie invites Maddie to the party",
            "significance": "significant", "turn": 1, "updated_turn": 1, "status": "open",
            "positions": {"Bonnie": agency_module.new_position(2, index=0)}})
        agency.state["next_id"] = 2
        calls = []

        def model(system_prompt, user_prompt, num_predict=0):
            calls.append(system_prompt)
            return json.dumps({"proposal": {"found": False}, "revisits": [1], "withdrawn": [],
                               "days_passed": 0, "circumstances_changed": []})
        with mock.patch.object(agency_module, "generate_agency_response", model):
            report = agency.process_character_message(
                "Bonnie", said("Maddie, you should come to the party tonight."), [],
                turn=2, index=3, present=["Bonnie", "Maddie"])
        self.assertEqual(len(calls), 1)                                   # the check only, no evaluation
        self.assertEqual(report["persuasion"], [])
        self.assertEqual(agency.state["decisions"][0]["positions"]["Bonnie"]["level"], 2)
        self.assertEqual(agency.user["name"], "Eric")                     # restored

    def test_only_the_proposer_pushing_again_wears_on_a_firm_no(self):
        # live, dec10b: Eric's "Maddie, anything to say to her?" was read as
        # revisiting Bonnie's plan, which Maddie had firmly refused, and
        # Maddie dug in against Bonnie (tension +8), who had said nothing.
        def build(proposer):
            agency = agency_module.Agency([{"name": "Bonnie"}, {"name": "Maddie"}], {"name": "Eric"})
            position = agency_module.new_position(2, index=0)
            position["locked"] = True
            agency.state["decisions"].append({
                "id": 1, "proposer": proposer, "summary": "Malik watches Bonnie run laps",
                "significance": "significant", "turn": 1, "updated_turn": 1, "status": "open",
                "positions": {"Maddie": position}})
            agency.state["next_id"] = 2
            return agency

        def model(system_prompt, user_prompt, num_predict=0):
            return json.dumps({"proposal": {"found": False}, "revisits": [1], "withdrawn": [],
                               "days_passed": 0, "circumstances_changed": []})
        with mock.patch.object(agency_module, "generate_agency_response", model):
            report = build("Bonnie").process_user_message(
                said("Maddie, anything to say to her?"), [], turn=2, index=3, present=["Bonnie", "Maddie"])
            self.assertEqual(report["persuasion"], [])
            report = build("Eric").process_user_message(
                said("Maddie, come on, just let him watch."), [], turn=2, index=3, present=["Bonnie", "Maddie"])
            self.assertEqual(report["persuasion"], [("Maddie", "Eric", "dug_in")])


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
