"""Offline tests for turn routing, with the model call stubbed out."""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import turn_router  # noqa: E402
from turn_router import END_INTERACTION, TurnRouter  # noqa: E402


BASE = dict(
    transcript="",
    user_character_name="Eric",
    used_this_batch=[],
    # Alex and Jordan are in the scene; Taylor is elsewhere (direct-address only).
    eligible_names=["Alex", "Jordan"],
    addressable_names=["Alex", "Jordan", "Taylor"],
    latest_user_message="hi",
    scene_state="{}",
)


class RouterTests(unittest.TestCase):
    def setUp(self):
        self.router = TurnRouter([{"name": "Alex"}, {"name": "Jordan"}, {"name": "Taylor"}])
        self.prompts = {}

    def decide(self, reply, **overrides):
        def fake(system_prompt, user_prompt):
            self.prompts["system"] = system_prompt
            return json.dumps(reply)

        with mock.patch.object(turn_router, "generate_router_response", fake):
            return self.router.decide_next_speaker(**{**BASE, **overrides})

    def test_prompt_shows_disjoint_candidate_lists(self):
        self.assertEqual(self.decide({"next_speaker": "Alex"})["next_speaker"], "Alex")
        self.assertIn('Normal eligible speakers: ["Alex", "Jordan"]', self.prompts["system"])
        self.assertIn('["Taylor"]', self.prompts["system"])
        self.assertNotIn('"Alex", "Jordan", "Taylor"', self.prompts["system"])

    def test_out_of_scene_pick_needs_direct_address(self):
        for reply in ({"next_speaker": "Taylor"},
                      {"next_speaker": "Taylor", "directly_addressed": False}):
            decision = self.decide(reply)
            self.assertEqual(decision["next_speaker"], END_INTERACTION)
            self.assertIn("Taylor", decision["reason"])

    def test_direct_address_accepted_as_bool_or_string(self):
        for flag in (True, "true", "True"):
            reply = {"next_speaker": "Taylor", "directly_addressed": flag}
            self.assertEqual(self.decide(reply)["next_speaker"], "Taylor")

    VOICES = [{"name": "Priya Shah", "aliases": ["Priya"]},
              {"name": "Coach Elena Reyes", "aliases": ["Coach", "Coach Reyes"]}]

    def test_supporting_character_spoken_to_by_name_answers(self):
        # Live: "Priya, what did Coach say…" was answered by Coach, and
        # "Coach, do you want…?" ended with "she is not an AI character".
        for message, reply, who in (
            ("Priya, what did Coach say the pods are for?",
             {"next_speaker": "Narrator", "voice": "Coach", "intensity": "medium"}, "Priya Shah"),
            ("Coach pauses the clip.\nCoach, do you want the GPS numbers?",
             {"next_speaker": "END"}, "Coach Elena Reyes"),
            ("Hey Priya! Over here.", {"next_speaker": "Alex"}, "Priya Shah"),
        ):
            decision = self.decide(reply, latest_user_message=message, voices=self.VOICES)
            self.assertEqual((decision["next_speaker"], decision.get("voice")), ("Narrator", who))
        self.assertEqual(self.decide({"next_speaker": "Narrator", "voice": "Coach", "intensity": "medium"},
                                     latest_user_message="Priya, well?", voices=self.VOICES)["intensity"],
                         "medium")

    def test_main_character_spoken_to_by_name_answers_first(self):
        for reply in ({"next_speaker": "Alex", "intensity": "medium"}, {"next_speaker": "END"}):
            decision = self.decide(reply, latest_user_message="Jordan, nice pass on that one.")
            self.assertEqual(decision["next_speaker"], "Jordan")
        self.assertEqual(self.decide({"next_speaker": "Alex", "intensity": "medium"},
                                     latest_user_message="Jordan, well?")["intensity"], "medium")
        # Out of the scene, a direct call still reaches them.
        decision = self.decide({"next_speaker": "Alex"}, latest_user_message="Taylor, you there?")
        self.assertEqual(decision["next_speaker"], "Taylor")
        # Only the first pick: the second speaker is the model's call.
        decision = self.decide({"next_speaker": "Alex"}, latest_user_message="Jordan, well?",
                               used_this_batch=["Jordan"])
        self.assertEqual(decision["next_speaker"], "Alex")

    def test_naming_someone_mid_sentence_is_not_calling_them(self):
        decision = self.decide({"next_speaker": "Alex"}, voices=self.VOICES,
                               latest_user_message="Coach pauses the clip. What did Priya say?")
        self.assertEqual(decision["next_speaker"], "Alex")
        # Once someone has answered, /continue is the model's call again.
        decision = self.decide({"next_speaker": "Alex"}, voices=self.VOICES,
                               latest_user_message="Priya, well?", responded_to_latest=["Narrator"])
        self.assertEqual(decision["next_speaker"], "Alex")

    def test_invalid_pick_gets_one_corrected_retry(self):
        replies = iter([{"next_speaker": "Taylor"}, {"next_speaker": "Jordan"}])
        prompts = []

        def fake(system_prompt, user_prompt):
            prompts.append((system_prompt, user_prompt))
            return json.dumps(next(replies))

        with mock.patch.object(turn_router, "generate_router_response", fake):
            decision = self.router.decide_next_speaker(**BASE)
        self.assertEqual(decision["next_speaker"], "Jordan")
        self.assertEqual(len(prompts), 2)
        self.assertIn("YOUR PREVIOUS CHOICE WAS REJECTED", prompts[1][1])
        # Taylor is dropped from the direct-address list for the retry.
        self.assertNotIn('["Taylor"]', prompts[1][0])

    def test_unknown_name_retried_then_ends(self):
        calls = []

        def fake(system_prompt, user_prompt):
            calls.append(1)
            return json.dumps({"next_speaker": "Gandalf"})

        with mock.patch.object(turn_router, "generate_router_response", fake):
            decision = self.router.decide_next_speaker(**BASE)
        self.assertEqual(decision["next_speaker"], END_INTERACTION)
        self.assertEqual(len(calls), 2)

    def test_in_scene_pick_needs_no_flag(self):
        reply = {"next_speaker": "Jordan", "directly_addressed": False}
        self.assertEqual(self.decide(reply)["next_speaker"], "Jordan")

    def test_out_of_scene_character_answers_once_per_user_message(self):
        reply = {"next_speaker": "Taylor", "directly_addressed": True}
        decision = self.decide(reply, responded_to_latest=["Taylor"])
        self.assertEqual(decision["next_speaker"], END_INTERACTION)

    def test_eligible_character_can_reply_again_on_continue(self):
        decision = self.decide({"next_speaker": "Alex"}, responded_to_latest=["Alex"])
        self.assertEqual(decision["next_speaker"], "Alex")

    def test_used_speaker_not_readmitted_via_addressable_list(self):
        reply = {"next_speaker": "Alex", "directly_addressed": True}
        decision = self.decide(reply, used_this_batch=["Alex"])
        self.assertEqual(decision["next_speaker"], END_INTERACTION)

    def test_picking_user_character_hands_turn_back(self):
        decision = self.decide({"next_speaker": "Eric", "reason": "Eric should answer."})
        self.assertEqual(decision["next_speaker"], END_INTERACTION)
        self.assertTrue(decision["reason"].startswith("It's Eric's turn."))

    def test_intensity_normalised(self):
        for raw, expected in (("HIGH", "high"), (" medium ", "medium"), (None, "low"), ("extreme", "low")):
            decision = self.decide({"next_speaker": "Alex", "intensity": raw})
            self.assertEqual(decision["intensity"], expected)

    def scripted(self, replies, **overrides):
        """Decide with one router reply per call. Returns (decision, prompts)."""
        replies, prompts = iter(replies), []

        def fake(system_prompt, user_prompt):
            prompts.append(user_prompt)
            return json.dumps(next(replies))

        with mock.patch.object(turn_router, "generate_router_response", fake):
            return self.router.decide_next_speaker(**{**BASE, **overrides}), prompts

    def test_end_before_anyone_answers_the_user_is_asked_again(self):
        # Seen live: "you two" praise, no question, was ended unanswered.
        message = "*After the drill.* That's the first time you two haven't fought over the ball."
        decision, prompts = self.scripted(
            [{"next_speaker": "END"}, {"next_speaker": "Jordan"}], latest_user_message=message)
        self.assertEqual(decision["next_speaker"], "Jordan")
        self.assertIn("nobody has answered yet", prompts[1])

    def test_second_end_stands(self):
        decision, prompts = self.scripted([{"next_speaker": "END"}] * 2)
        self.assertEqual(decision["next_speaker"], END_INTERACTION)
        self.assertEqual(len(prompts), 2)

    def test_end_is_fine_once_someone_answered_or_for_narration_only(self):
        for overrides in ({"used_this_batch": ["Alex"]},
                          {"responded_to_latest": ["Alex"]},
                          {"latest_user_message": "*Eric leaves for the night.*"}):
            with self.subTest(**overrides):
                decision, prompts = self.scripted([{"next_speaker": "END"}] * 2, **overrides)
                self.assertEqual(decision["next_speaker"], END_INTERACTION)
                self.assertEqual(len(prompts), 1)

    def test_continue_gets_one_more_try_before_ending(self):
        # Seen live: /continue after Priya's answer ended as "a natural pause".
        decision, prompts = self.scripted(
            [{"next_speaker": "END"}, {"next_speaker": "Alex"}],
            responded_to_latest=["Narrator"], carry_on=True)
        self.assertEqual(decision["next_speaker"], "Alex")
        self.assertIn("typed /continue", prompts[0])   # said up front, not only on the retry
        self.assertIn("asked the characters to carry on", prompts[1])
        decision, prompts = self.scripted([{"next_speaker": "END"}] * 2, carry_on=True)
        self.assertEqual(decision["next_speaker"], END_INTERACTION)

    def test_invalid_json_ends_safely(self):
        with mock.patch.object(turn_router, "generate_router_response", lambda s, u: "not json"):
            decision = self.router.decide_next_speaker(**BASE)
        self.assertEqual(decision["next_speaker"], END_INTERACTION)



class ParseDecisionTests(unittest.TestCase):
    """ROADMAP error 15: a router reply cut off by its token limit."""

    def test_whole_reply(self):
        from turn_router import parse_decision
        self.assertEqual(parse_decision('{"next_speaker": "Maddie", "reason": "x"}')["next_speaker"], "Maddie")

    def test_cut_off_inside_the_reason_keeps_the_pick(self):
        from turn_router import parse_decision
        raw = ('{"next_speaker": "Maddie", "directly_addressed": false, "intensity": "medium", '
               '"focus": "dialogue", "reason": "Maddie has the strongest stake because Bonnie just')
        decision = parse_decision(raw)
        self.assertEqual(decision, {"next_speaker": "Maddie", "directly_addressed": False,
                                    "intensity": "medium", "focus": "dialogue"})

    def test_nothing_usable(self):
        from turn_router import parse_decision
        self.assertIsNone(parse_decision('{"intensity": "low", "reas'))
        self.assertIsNone(parse_decision("not json"))
        self.assertIsNone(parse_decision('["Maddie"]'))


if __name__ == "__main__":
    unittest.main()
