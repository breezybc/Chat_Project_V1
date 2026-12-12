"""Offline tests for agency.py: resistance levels, arguments, softening, and
how persuasion outcomes move trust (relationships.py), with the model faked.

Rewritten Dec 6: the original test_agency.py was lost. Decision freezing,
/retry and /fork were added back the same day (ROADMAP task 6).
"""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import agency as agency_module  # noqa: E402
from agency import (  # noqa: E402
    MAX_ATTEMPTS,
    STANCE_AGREE,
    STANCE_FIRM,
    STANCE_RELUCTANT,
    Agency,
    apply_argument,
    initial_level,
    new_position,
    soften,
    stance,
)
from reply_cleanup import parse_segments  # noqa: E402
from test_persistence import EngineTestCase  # noqa: E402

CAST = [
    {"name": "Alex", "temperament": "steady", "hard_lines": ["Stealing."]},
    {"name": "Jordan", "temperament": "stubborn"},
]
USER = {"name": "Eric"}


def detect(proposal=None, revisits=(), **extra):
    return {"proposal": proposal or {"found": False}, "revisits": list(revisits),
            "withdrawn": [], "days_passed": 0, "circumstances_changed": [], **extra}


def propose(summary="Break into the shop", significance="significant", affected=("Alex",)):
    return {"found": True, "summary": summary, "significance": significance, "affected": list(affected)}


def argue(decision, name, strength, meets_condition=False):
    return {"decision": decision, "character": name,
            "argument_strength": strength, "meets_condition": meets_condition}


class ScriptedModel:
    """Answers the decision calls in order: one reply per call."""

    def __init__(self):
        self.replies = []

    def __call__(self, system_prompt, user_prompt, num_predict=0):
        return json.dumps(self.replies.pop(0) if self.replies else detect())


class LevelArithmeticTests(unittest.TestCase):
    def test_initial_level(self):
        self.assertEqual(initial_level(2, 0, "routine"), 0)
        self.assertEqual(initial_level(0, 0, "significant"), 2)          # 0 + 0 - 2
        self.assertEqual(initial_level(0, 2, "significant"), 1)          # trust helps
        self.assertEqual(initial_level(0, 0, "significant", "stubborn"), 2)
        self.assertEqual(initial_level(-2, -2, "major"), 3)
        self.assertEqual(initial_level(2, 2, "routine", crosses_hard_line=True), 3)

    def test_strong_argument_wins_with_room_to_spare(self):
        position = new_position(1, index=0)
        self.assertTrue(apply_argument(position, 2, False, 5))
        self.assertEqual((position["level"], stance(position)), (0, STANCE_AGREE))

    def test_exact_argument_wins_reluctantly(self):
        position = new_position(2, index=0)
        apply_argument(position, 2, False, 5)
        self.assertEqual(stance(position), STANCE_RELUCTANT)

    def test_meeting_the_condition_always_wins(self):
        position = new_position(2, index=0)
        apply_argument(position, 0, True, 5)
        self.assertEqual(position["level"], 0)

    def test_failed_attempts_turn_firm(self):
        position = new_position(2, index=0)
        for _ in range(MAX_ATTEMPTS):
            apply_argument(position, 0, False, 5)
        self.assertTrue(position["locked"])
        self.assertEqual(stance(position), STANCE_FIRM)
        self.assertFalse(apply_argument(position, 2, False, 6))   # can't be argued now

    def test_soften_unlocks_one_level(self):
        position = new_position(3, index=0)
        self.assertTrue(soften(position, 30))
        self.assertEqual((position["level"], position["locked"], position["attempts"]), (2, False, 0))
        low = new_position(1, index=0)
        self.assertFalse(soften(low, 30))          # hesitation never becomes agreement


class SignificanceFloorTests(unittest.TestCase):
    """Live, Dec 7: "skip your football lift" was rated routine in 6 of 6 runs."""

    def parsed(self, summary, significance="routine"):
        agency = Agency(CAST, USER)
        return agency._parse_proposal(propose(summary, significance), ["Alex"])["significance"]

    def test_a_skipped_duty_or_broken_rule_is_significant(self):
        for summary in ("Eric asks Malik to skip practice and do a sprint drill",
                        "Malik skips his football lift to pace the freshmen",
                        "miss the morning training session", "break curfew for the bonfire",
                        "stay out all night at the party", "blow off the Saturday shift"):
            with self.subTest(summary=summary):
                self.assertEqual(self.parsed(summary), "significant")

    def test_everyday_proposals_stay_routine(self):
        for summary in ("get something to eat", "skip the line at the cafe", "go to practice early",
                        "pace the freshmen's sprint drill"):
            with self.subTest(summary=summary):
                self.assertEqual(self.parsed(summary), "routine")

    def test_the_floor_never_lowers_a_rating(self):
        self.assertEqual(self.parsed("skip practice", "major"), "major")


class PassedOnTests(unittest.TestCase):
    """Task 8d (Dec 7 and 8 long plays): a setup Coach or a sponsor already
    decided, passed on by Eric, was read as Eric's significant proposal and
    refused (the armband swap, the Volta shoot)."""

    ARMBAND = ("*Saturday, the home opener. Bonnie wears the captain's armband for the first half; at the break "
               "Miami is up 1-0 and she has to hand it to Maddie in front of the Breakaway cameras.* Armband swap. "
               "Bonnie, your half, your lead.")

    def setUp(self):
        self.model = ScriptedModel()
        patch = mock.patch.object(agency_module, "generate_agency_response", self.model)
        patch.start()
        self.addCleanup(patch.stop)
        self.agency = Agency([{"name": "Bonnie"}, {"name": "Maddie"}], USER)

    def message(self, text, summary):
        self.model.replies = [detect(propose(summary, "significant", ("Bonnie", "Maddie"))),
                              {"new": {"Bonnie": {"motive_fit": -2}, "Maddie": {"motive_fit": -1}}}]
        return self.agency.process_user_message(parse_segments(text), [], turn=1, index=1,
                                                present=["Bonnie", "Maddie"])

    def test_someone_in_charge_already_decided_it(self):
        for text, summary in (
            (self.ARMBAND, "Eric instructs Bonnie to hand over her captain's armband to Maddie at halftime"),
            ("*Friday, the small-sided game. Coach puts Bonnie and Maddie on one team and grades them as a "
             "pair.* Coach is grading you two together today.", "play on one team for a graded game"),
            ("*Monday, the Volta shoot.* Volta needs both of you to land the trick in the same take.",
             "land the trick together in one take"),
            ("Coach wants you two to swap the armband at half.", "swap the armband at halftime"),
            # Live, dec8f: "Volta" is a name, so it isn't a shared word; the brand's own terms are.
            ("*Monday, the Volta shoot. The brand wants a joint skills video and will only use takes where both "
             "of them land the trick: a give-and-go into a crossbar hit.* Volta needs both of you to land it in "
             "the same take.",
             "Eric proposes Bonnie and Maddie perform a joint Volta skills video where they must land a specific "
             "trick together"),
        ):
            with self.subTest(summary=summary):
                self.setUp()
                report = self.message(text, summary)
                self.assertEqual(report["passed_on"], summary)
                self.assertEqual((report["touched"], report["frozen"]), ([], set()))
                self.assertEqual(len(self.model.replies), 1)     # no evaluation call

    def test_what_eric_adds_is_still_his(self):
        for text, summary in (
            ("Coach wants you two to swap the armband at half. And let's skip the post-game interview.",
             "skip the post-game interview"),
            ("You have to hand the armband to Maddie, Bonnie.", "Bonnie hands the armband to Maddie"),
            ("Maddie wants you to hand her the armband.", "Bonnie hands the armband to Maddie"),
            ("Let's go to the bonfire tonight. Coach said practice is cancelled.", "go to the bonfire tonight"),
        ):
            with self.subTest(summary=summary):
                self.setUp()
                report = self.message(text, summary)
                self.assertIsNone(report["passed_on"])
                self.assertEqual(len(report["touched"]), 1)


class PersuasionOutcomeTests(unittest.TestCase):
    """Which outcome each way of winning (or not winning) someone over reports."""

    def setUp(self):
        self.model = ScriptedModel()
        patch = mock.patch.object(agency_module, "generate_agency_response", self.model)
        patch.start()
        self.addCleanup(patch.stop)
        self.agency = Agency(CAST, USER)
        self.turn = 0

    def message(self, *replies, text="Come on."):
        self.model.replies = list(replies)
        self.turn += 1
        return self.agency.process_user_message(
            [{"type": "dialogue", "text": text}], [],
            turn=self.turn, index=self.turn, present=["Alex", "Jordan"],
        )

    def open_to_both(self):
        """Turn 1: Alex and Jordan both firmly refuse (locked from the start)."""
        self.message(
            detect(propose(affected=("Alex", "Jordan"))),
            {"new": {"Alex": {"motive_fit": 2, "crosses_hard_line": True},
                     "Jordan": {"motive_fit": 2, "crosses_hard_line": True}}},
        )

    def test_a_push_named_to_one_person_pushes_only_them(self):
        # Live: "Maddie, your recovery scores…" added tension with Bonnie too.
        self.open_to_both()
        report = self.message(detect(revisits=[1]), text="Jordan, one night won't hurt.")
        self.assertEqual(report["persuasion"], [("Jordan", "Eric", "dug_in")])
        report = self.message(detect(revisits=[1]), text="Come on, both of you.")
        self.assertEqual(sorted(report["persuasion"]),
                         [("Alex", "Eric", "dug_in"), ("Jordan", "Eric", "dug_in")])
        report = self.message(detect(revisits=[1]), text="Alex and Jordan: please.")
        self.assertEqual(len(report["persuasion"]), 2)

    def test_a_different_proposal_is_not_a_revisit(self):
        # Live: "apologize to Maddie" while "go to the bonfire" was open was
        # filed under the bonfire and never became a decision.
        self.open_refusal()
        report = self.message(
            detect(propose("Apologize to Jordan in front of everyone"), revisits=[1]),
            {"new": {"Alex": {"motive_fit": 0}}},
        )
        self.assertEqual([d["id"] for d in report["touched"]], [2])
        self.assertEqual(report["persuasion"], [])

    def test_the_same_proposal_again_is_a_revisit(self):
        self.open_refusal()
        report = self.message(
            detect(propose("break into the shop tonight"), revisits=[1]),
            {"arguments": [argue(1, "Alex", 2)]},
        )
        self.assertEqual([d["id"] for d in report["touched"]], [1])
        self.assertEqual(report["persuasion"], [("Alex", "Eric", "reluctant")])

    def test_a_compromise_on_an_open_decision_argues_it(self):
        # Live, Dec 9 (dec9b): "your lift moves to seven, same session" while
        # Malik refused "skip your lift at six" came back as a new routine
        # proposal in 2 of 2 runs, so the argument was never rated.
        self.message(
            detect(propose("Eric asks Alex to skip practice and do a sprint drill instead")),
            {"new": {"Alex": {"motive_fit": 0, "concern": "Undermining my own training routine",
                              "condition": "Only if the drill is hard and I can still do my lifts later"}}},
        )
        report = self.message(
            detect(propose("Eric proposes moving Alex's lift time from 6 AM to 7 AM as a favor", "routine")),
            {"arguments": [argue(1, "Alex", 2)]},
            text="Fair, it's a favor. Your lift moves to seven, same session.",
        )
        self.assertIsNone(report["routine"])
        self.assertEqual([d["id"] for d in report["touched"]], [1])
        self.assertEqual(report["persuasion"], [("Alex", "Eric", "reluctant")])

    def test_a_deal_on_the_latest_refusal_argues_it_with_no_shared_word(self):
        # Live, dec9c: "skip practice and do a sprint drill" and "moving
        # Malik's lifting session to 7 PM as a favor" share no word.
        self.message(
            detect(propose("Eric asks Alex to skip practice and do a sprint drill")),
            {"new": {"Alex": {"motive_fit": 0, "concern": "Disrupts my training schedule"}}},
        )
        report = self.message(
            detect(propose("Eric proposes moving Alex's session to 7 PM as a favor", "significant")),
            {"arguments": [argue(1, "Alex", 2)]},
            text="Fair, it's a favor. I cleared it: your lift moves to seven, same session.",
        )
        self.assertEqual([d["id"] for d in report["touched"]], [1])
        self.assertEqual(len(self.agency.open_decisions()), 0)

    def test_remarks_and_opinion_questions_are_not_proposals(self):
        # Error 47 (Eric, Dec 9): questions and remarks aren't proposals.
        for text in ("You two should hear what FSU's captain said about you.", "Alex, fair's fair?",
                     "Maybe you owe Jordan an apology?", "Alex, settle it. Who won?", "You think she meant it?",
                     # dec9e: a verdict lead-in before a colon
                     "That's clean, Jordan. Alex, be honest: was that a better finish than yours?"):
            report = self.message(detect(propose("hear what the captain said", "significant")), text=text)
            self.assertEqual(report["touched"], [], text)
            self.assertIsNone(report["routine"], text)
        self.assertEqual(self.agency.open_decisions(), [])

    def test_requests_are_still_proposals(self):
        from agency import _only_remarks
        for text in ("Skip practice.", "Want to grab food?", "Let's go.", "Come on, man. Just say yes.",
                     "Alex, skip your lift tomorrow and pace the sprint drill instead?", "Jordan, apologize to Alex.", "Alex, Jordan, you two need a ride?"):
            self.assertFalse(_only_remarks(text, ["Alex", "Jordan", "Eric"]), text)

    def test_a_remark_after_scene_narration_is_not_a_proposal(self):
        # The live line (dec9b turn 24) came with narration that decides nothing.
        report = self.agency.process_user_message(
            [{"type": "narration", "text": "In the tunnel, Dana holds up her phone: a podcast naming them both."},
             {"type": "dialogue", "text": "You two should hear what FSU's captain said about you."}], [],
            turn=1, index=1, present=["Alex", "Jordan"]) if not setattr(self.model, "replies",
            [detect(propose("listen to the podcast", "significant"))]) else None
        self.assertEqual(report["touched"], [])
        from agency import _decides_for_others
        self.assertTrue(_decides_for_others("Alex agrees to come along.", ["Alex"]))

    def test_a_new_proposal_to_someone_else_or_on_something_else_stays_new(self):
        self.message(
            detect(propose("Eric asks Alex to skip practice and do a sprint drill instead")),
            {"new": {"Alex": {"motive_fit": 0, "condition": "Only if I can still do my lifts later"}}},
        )
        # Jordan holds no position on it: a new proposal, even about the lift.
        report = self.message(detect(propose("Eric asks Jordan to spot his lift", "routine", ("Jordan",))))
        self.assertEqual(report["routine"], "Eric asks Jordan to spot his lift")
        # Alex, on another subject: new too.
        report = self.message(detect(propose("Eric asks Alex to grab dinner after", "routine")))
        self.assertEqual(report["routine"], "Eric asks Alex to grab dinner after")
        self.assertEqual(report["persuasion"], [])

    def open_refusal(self, **rating):
        """Turn 1: Alex refuses a significant proposal (medium resistance)."""
        report = self.message(detect(propose()), {"new": {"Alex": {"motive_fit": 0, **rating}}})
        self.assertEqual(report["touched"][0]["positions"]["Alex"]["level"], 2)
        self.assertEqual(report["persuasion"], [])

    def test_meeting_the_condition_convinces(self):
        self.open_refusal(condition="Only if nobody gets hurt.")
        report = self.message(detect(revisits=[1]), {"arguments": [argue(1, "Alex", 0, True)]})
        self.assertEqual(report["persuasion"], [("Alex", "Eric", "convinced")])

    def test_first_reluctant_yes_is_not_pressure(self):
        self.open_refusal()
        report = self.message(detect(revisits=[1]), {"arguments": [argue(1, "Alex", 2)]})
        self.assertEqual(report["persuasion"], [("Alex", "Eric", "reluctant")])

    def test_reluctant_yes_after_a_failed_push_is_pressure(self):
        self.open_refusal()
        report = self.message(detect(revisits=[1]), {"arguments": [argue(1, "Alex", 1)]})
        self.assertEqual(report["persuasion"], [])                      # down to low, not won
        report = self.message(detect(revisits=[1]), {"arguments": [argue(1, "Alex", 1)]})
        self.assertEqual(report["persuasion"], [("Alex", "Eric", "pressured")])

    def test_a_bare_push_uses_one_of_the_two_attempts(self):
        # Eric, Dec 9: a bare push ("Come on, man. Just say yes.") uses one
        # of the two attempts; a reason that then wins exactly is "pressured".
        self.open_refusal()
        report = self.message(detect(revisits=[1]), {"arguments": [argue(1, "Alex", 0)]})
        position = report["touched"][0]["positions"]["Alex"]
        self.assertEqual((position["level"], position["attempts"], position["locked"]), (2, 1, False))
        self.assertEqual(report["persuasion"], [])
        report = self.message(detect(revisits=[1]), {"arguments": [argue(1, "Alex", 2)]})
        self.assertEqual(report["persuasion"], [("Alex", "Eric", "pressured")])

    def test_pushing_after_a_firm_no_keeps_adding_tension(self):
        self.open_refusal()
        self.message(detect(revisits=[1]), {"arguments": [argue(1, "Alex", 0)]})
        report = self.message(detect(revisits=[1]), {"arguments": [argue(1, "Alex", 0)]})
        self.assertEqual(report["persuasion"], [("Alex", "Eric", "dug_in")])   # turned firm
        # Locked now: no evaluation call, but every further push still counts.
        report = self.message(detect(revisits=[1]))
        self.assertEqual(report["persuasion"], [("Alex", "Eric", "dug_in")])

    def test_pushing_on_a_hard_line(self):
        report = self.message(detect(propose()), {"new": {"Alex": {"motive_fit": 2, "crosses_hard_line": True}}})
        self.assertEqual(report["persuasion"], [])
        report = self.message(detect(revisits=[1]))
        self.assertEqual(report["persuasion"], [("Alex", "Eric", "dug_in")])

    def test_respect_lookup_weighs_the_argument(self):
        self.agency.respect_lookup = lambda name, other: 2
        self.open_refusal()
        report = self.message(detect(revisits=[1]), {"arguments": [argue(1, "Alex", 1)]})
        # A partial point (1) from someone Alex rates very highly counts as 2,
        # enough to win a medium refusal.
        self.assertEqual(report["persuasion"], [("Alex", "Eric", "reluctant")])


class PersuasionTrustEngineTests(EngineTestCase):
    """End to end: a persuasion outcome moves trust, lands in the user
    message's snapshot, and /undo takes it back."""

    def setUp(self):
        super().setUp()
        self.model = ScriptedModel()
        patch = mock.patch.object(agency_module, "generate_agency_response", self.model)
        patch.start()
        self.addCleanup(patch.stop)

    def say_with(self, text, *replies):
        self.model.replies = list(replies)
        self.say(text)

    def trust(self):
        return self.conv.relationships.value("Alex", "Eric", "trust")

    def test_convincing_raises_trust_and_undo_restores_it(self):
        self.say_with("Let's break into the shop.",
                      detect(propose()), {"new": {"Alex": {"motive_fit": 0}}})
        before = self.trust()
        self.say_with("Nobody gets hurt, I promise.",
                      detect(revisits=[1]), {"arguments": [argue(1, "Alex", 0, True)]})
        self.assertGreater(self.trust(), before)
        self.assertTrue(any(e["type"] == "relationships" and e["changes"] for e in self.events))
        reopened = self.open()
        self.assertEqual(reopened.relationships.value("Alex", "Eric", "trust"), self.trust())

        self.conv.undo_last_turn()
        self.assertEqual(self.trust(), before)

    def test_badgering_a_firm_no_builds_tension(self):
        self.say_with("Let's steal the box.",
                      detect(propose()), {"new": {"Alex": {"crosses_hard_line": True}}})
        for _ in range(2):
            self.say_with("Come on, just do it.", detect(revisits=[1]))
        self.assertGreater(self.conv.relationships.value("Alex", "Eric", "tension"), 0)


class DecisionEngineTests(EngineTestCase):
    """Open decisions in the running engine: who a message can move, and
    what /retry and /fork do with them."""

    EVERYONE = ("Eric", "Alex", "Jordan", "Taylor")

    def setUp(self):
        super().setUp()
        self.model = ScriptedModel()
        patch = mock.patch.object(agency_module, "generate_agency_response", self.model)
        patch.start()
        self.addCleanup(patch.stop)
        self.models.scene_updates["walk to the park"] = [
            {"character": name, "location": "Park"} for name in self.EVERYONE]

    def say_with(self, text, *replies, speakers=()):
        self.model.replies = list(replies)
        self.say(text, *speakers)

    def propose_park(self, **speakers):
        # An opening places only the people it names (Eric, Dec 9, error 49).
        self.say_with(
            "*Alex, Jordan, Taylor and I all walk to the park.*",
            detect(propose("Walk to the park", affected=("Alex", "Jordan"))),
            {"new": {"Alex": {"motive_fit": 0, "concern": "It's about to rain."},
                     "Jordan": {"motive_fit": 2}}},
            **speakers,
        )

    def test_someone_who_refused_is_not_moved(self):
        self.propose_park()
        where = self.conv.scene_manager.location_of
        self.assertEqual(where("Eric"), "Park")
        self.assertEqual(where("Jordan"), "Park")      # agreed
        self.assertEqual(where("Taylor"), "Park")      # not asked
        self.assertNotEqual(where("Alex"), "Park")     # refused: frozen
        [decision] = self.conv.agency.open_decisions()
        self.assertGreater(decision["positions"]["Alex"]["level"], 0)
        self.assertEqual(decision["positions"]["Jordan"]["level"], 0)

    def test_retry_keeps_the_decision_without_asking_again(self):
        self.propose_park(speakers=("Alex",))
        before = self.conv.agency.snapshot()
        self.model.replies = ["unused"]
        self.models.route_queue = ["Alex"]
        self.assertTrue(self.conv.retry())
        self.assertEqual(self.model.replies, ["unused"])          # no new decision call
        self.assertEqual(self.conv.agency.snapshot(), before)
        self.assertEqual(len(self.conv.agency.open_decisions()), 1)
        self.assertNotEqual(self.conv.scene_manager.location_of("Alex"), "Park")
        # And it survives reopening the thread.
        self.assertEqual(self.open().agency.snapshot(), before)

    def test_fork_copies_open_decisions_as_of_its_turn(self):
        self.say_with("Morning.", detect())
        self.propose_park()
        whole = self.open(self.conv.fork()).agency
        self.assertEqual(whole.snapshot(), self.conv.agency.snapshot())
        early = self.open(self.conv.fork(up_to_turn=1)).agency
        self.assertEqual(early.open_decisions(), [])
        # Arguing in the fork leaves the original's decision alone.
        fork = self.open(self.conv.fork())
        self.model.replies = [detect(revisits=[1]), {"arguments": [argue(1, "Alex", 0, True)]}]
        self.say("It'll clear up, I checked.", conv=fork)
        self.assertEqual(fork.agency.open_decisions(), [])           # Alex won over: settled
        self.assertEqual(len(self.conv.agency.open_decisions()), 1)  # the original still waits


if __name__ == "__main__":
    unittest.main()
