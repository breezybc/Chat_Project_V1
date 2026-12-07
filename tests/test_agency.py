"""Offline tests for agency.py: resistance levels, arguments, softening, and
how persuasion outcomes move trust (relationships.py), with the model faked.

Rewritten Dec 6: the original test_agency.py was lost. Still missing: decision
freezing, /retry and /fork (ROADMAP task 6).
"""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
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


class PersuasionOutcomeTests(unittest.TestCase):
    """Which outcome each way of winning (or not winning) someone over reports."""

    def setUp(self):
        self.model = ScriptedModel()
        patch = mock.patch.object(agency_module, "generate_agency_response", self.model)
        patch.start()
        self.addCleanup(patch.stop)
        self.agency = Agency(CAST, USER)
        self.turn = 0

    def message(self, *replies):
        self.model.replies = list(replies)
        self.turn += 1
        return self.agency.process_user_message(
            [{"type": "dialogue", "text": "Come on."}], [],
            turn=self.turn, index=self.turn, present=["Alex", "Jordan"],
        )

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


if __name__ == "__main__":
    unittest.main()
