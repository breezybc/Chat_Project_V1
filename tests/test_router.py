"""Offline tests for turn routing, with the model call stubbed out.

The model only reads the moment ("addressed", "concerned", ratings); these
tests check how Python turns that reading into speakers."""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

import turn_router  # noqa: E402
from turn_router import END_INTERACTION, TurnRouter, parse_reading  # noqa: E402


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
        self.router = TurnRouter([{"name": "Alex"}, {"name": "Jordan", "goals": ["Win the armband"]},
                                  {"name": "Taylor"}])
        self.prompts = []

    def decide(self, reading, **overrides):
        """One routing decision with the model's reading stubbed. `reading`
        may be a dict or raw text."""
        def fake(system_prompt, user_prompt):
            self.prompts.append((system_prompt, user_prompt))
            return reading if isinstance(reading, str) else json.dumps(reading)

        with mock.patch.object(turn_router, "generate_router_response", fake):
            return self.router.decide_next_speaker(**{**BASE, **overrides})

    def test_prompt_shows_disjoint_candidate_lists_and_asks_for_a_reading(self):
        self.decide({"concerned": ["Alex"]})
        system = self.prompts[0][0]
        self.assertIn('PEOPLE IN THE SCENE: ["Alex", "Jordan"]', system)
        self.assertIn('directly to them): ["Taylor"]', system)
        self.assertNotIn('"Alex", "Jordan", "Taylor"]', system)
        self.assertIn('"addressed"', system)
        self.assertIn("You do not choose who", system)

    def test_concerned_order_picks_the_speaker(self):
        self.assertEqual(self.decide({"concerned": ["Jordan", "Alex"]})["next_speaker"], "Jordan")

    def test_out_of_scene_character_needs_to_be_named_in_the_message(self):
        # The reading alone can't bring Taylor in: "hi" doesn't name her.
        decision = self.decide({"addressed": ["Taylor"], "concerned": ["Taylor"]})
        self.assertNotEqual(decision["next_speaker"], "Taylor")
        for message in ("Taylor, you there?", "*I text Taylor.* Are you coming tonight?",
                        "*I call Taylor.* Hey, where are you?", "What do you think, Taylor?",
                        "*Saturday, the home opener.* Armband swap. Taylor, your half, your lead."):
            decision = self.decide({"addressed": ["Taylor"]}, latest_user_message=message)
            self.assertEqual(decision["next_speaker"], "Taylor", message)
        # Talking about someone who isn't here doesn't reach them, even when
        # the reading says so (ROADMAP task 14, check 1).
        for message in ("Do you think Taylor would agree?", "*I think about Taylor.* She'd hate this."):
            decision = self.decide({"addressed": ["Taylor"], "concerned": ["Alex"]}, latest_user_message=message)
            self.assertNotEqual(decision["next_speaker"], "Taylor", message)

    VOICES = [{"name": "Priya Shah", "aliases": ["Priya"]},
              {"name": "Coach Elena Reyes", "aliases": ["Coach", "Coach Reyes"]}]

    def test_supporting_character_spoken_to_by_name_answers(self):
        # Live: "Priya, what did Coach say…" was answered by Coach, and
        # "Coach, do you want…?" ended with "she is not an AI character".
        for message, reading, who in (
            ("Priya, what did Coach say the pods are for?",
             {"addressed": ["Coach"], "intensity": "medium"}, "Priya Shah"),
            ("*Coach pauses the clip.*\nCoach, do you want the GPS numbers?", {}, "Coach Elena Reyes"),
            ("Hey Priya! Over here.", {"concerned": ["Alex"]}, "Priya Shah"),
            ("What do you think, Priya?", {"addressed": ["PRIYA"]}, "Priya Shah"),
        ):
            decision = self.decide(reading, latest_user_message=message, voices=self.VOICES)
            self.assertEqual((decision["next_speaker"], decision.get("voice")), ("Narrator", who), message)
        self.assertEqual(self.decide({"intensity": "medium"}, latest_user_message="Priya, well?",
                                     voices=self.VOICES)["intensity"], "medium")

    def test_side_character_only_talked_about_does_not_answer(self):
        decision = self.decide({"addressed": ["Coach"], "concerned": ["Alex"]},
                               latest_user_message="Alex, Jordan: we're late.", voices=self.VOICES)
        self.assertEqual(decision["next_speaker"], "Alex")
        decision = self.decide({"addressed": ["Dana"], "concerned": ["Jordan"]},
                               latest_user_message="Ready?", voices=self.VOICES)
        self.assertEqual(decision["next_speaker"], "Jordan")

    def test_main_character_spoken_to_by_name_answers_first(self):
        for reading in ({"concerned": ["Alex"], "intensity": "medium"}, {}):
            decision = self.decide(reading, latest_user_message="Jordan, nice pass on that one.")
            self.assertEqual(decision["next_speaker"], "Jordan")
        self.assertEqual(self.decide({"concerned": ["Alex"], "intensity": "medium"},
                                     latest_user_message="Jordan, well?")["intensity"], "medium")
        # Out of the scene, a direct call still reaches them.
        decision = self.decide({"concerned": ["Alex"]}, latest_user_message="Taylor, you there?")
        self.assertEqual(decision["next_speaker"], "Taylor")

    def test_naming_someone_mid_sentence_is_not_calling_them(self):
        decision = self.decide({"concerned": ["Alex"]}, voices=self.VOICES,
                               latest_user_message="*Coach pauses the clip.* What did Priya say?")
        self.assertEqual(decision["next_speaker"], "Alex")
        # Once someone has answered, /continue goes by the reading again.
        decision = self.decide({"concerned": ["Alex"]}, voices=self.VOICES,
                               latest_user_message="Priya, well?", responded_to_latest=["Narrator"])
        self.assertEqual(decision["next_speaker"], "Alex")

    def test_unknown_and_user_names_are_ignored(self):
        for concerned in (["Gandalf"], ["Eric"]):
            decision = self.decide({"concerned": concerned}, latest_user_message="*Eric yawns.*")
            self.assertEqual(decision["next_speaker"], END_INTERACTION)

    def test_someone_always_answers_the_user(self):
        # Seen live: "you two" praise, no question, was ended unanswered. Now
        # nothing the user says out loud goes unanswered while someone is here.
        message = "*After the drill.* That's the first time you've stopped fighting over the ball."
        decision = self.decide({"concerned": []}, latest_user_message=message,
                               recent_speakers=["Jordan", "Alex", "Jordan"])
        self.assertEqual(decision["next_speaker"], "Alex")       # spoke least lately
        self.assertIn("nobody has answered", decision["reason"])

    def test_end_is_fine_for_narration_only_or_once_answered(self):
        for overrides in ({"latest_user_message": "*Eric leaves for the night.*"},
                          {"responded_to_latest": ["Alex"]}):
            with self.subTest(**overrides):
                self.assertEqual(self.decide({"concerned": []}, **overrides)["next_speaker"], END_INTERACTION)

    def test_continue_always_gets_someone(self):
        # Seen live: /continue after Priya's answer ended as "a natural pause".
        decision = self.decide({"concerned": []}, responded_to_latest=["Narrator"], carry_on=True)
        self.assertIn(decision["next_speaker"], ("Alex", "Jordan"))
        self.assertIn("typed /continue", self.prompts[-1][1])

    def test_invalid_json_still_answers_the_user(self):
        self.assertIn(self.decide("not json")["next_speaker"], ("Alex", "Jordan"))
        self.assertEqual(self.decide("not json", latest_user_message="*Eric sits.*")["next_speaker"],
                         END_INTERACTION)

    def test_intensity_and_focus_normalised(self):
        for raw, expected in (("HIGH", "high"), (" medium ", "medium"), (None, "low"), ("extreme", "low")):
            decision = self.decide({"concerned": ["Alex"], "intensity": raw})
            self.assertEqual(decision["intensity"], expected)
        self.assertEqual(self.decide({"concerned": ["Alex"], "focus": "ACTION"})["focus"], "action")
        self.assertEqual(self.decide({"concerned": ["Alex"], "focus": "dance"})["focus"], "mixed")

    def test_eligible_character_can_reply_again_on_continue(self):
        decision = self.decide({"concerned": ["Alex"]}, responded_to_latest=["Alex"])
        self.assertEqual(decision["next_speaker"], "Alex")

    def test_out_of_scene_character_answers_once_per_user_message(self):
        decision = self.decide({"addressed": ["Taylor"]}, latest_user_message="Taylor?",
                               responded_to_latest=["Taylor"])
        self.assertNotEqual(decision["next_speaker"], "Taylor")

    def test_stalled_story_prefers_someone_with_goals(self):
        decision = self.decide({"concerned": []}, latest_user_message="*Eric waits.*", stalled=True,
                               quiet_messages=6)
        self.assertEqual(decision["next_speaker"], "Jordan")
        self.assertIn("MOMENTUM", self.prompts[-1][0])

    # ----- later picks in a batch ---------------------------------------------

    def batch(self, reading, picks, think=False, **overrides):
        """Run picks the way a batch does. `picks` are the last replies'
        spoken words after each pick. Returns the speakers and the number of
        model calls."""
        used, speakers = [], []
        last = ""
        for reply in picks:
            decision = self.decide(reading, used_this_batch=list(used), last_reply=last, think=think,
                                   **overrides)
            if decision["next_speaker"] == END_INTERACTION:
                break
            speakers.append(decision["next_speaker"])
            used.append(decision["next_speaker"])
            last = reply
        return speakers, len(self.prompts)

    def test_one_reading_per_batch(self):
        speakers, calls = self.batch({"concerned": ["Jordan", "Alex"]}, ["Sure.", "Fine.", "x"])
        self.assertEqual(speakers, ["Jordan", "Alex"])
        self.assertEqual(calls, 1)

    def test_thinking_reads_again_before_each_pick(self):
        speakers, calls = self.batch({"concerned": ["Jordan"]}, ["Sure.", "x"], think=True)
        self.assertEqual(speakers, ["Jordan"])
        self.assertEqual(calls, 2)
        self.assertIn("THE LAST REPLY SAID: Sure.", self.prompts[-1][1])

    def test_you_two_gets_both_answers(self):
        speakers, _ = self.batch({"addressed": ["you two"], "concerned": ["Jordan"]}, ["a", "b", "c"],
                                 latest_user_message="Nice work, you two.")
        self.assertEqual(speakers, ["Jordan", "Alex"])

    def test_everyone_gets_one_answer_unless_more_are_concerned(self):
        speakers, _ = self.batch({"addressed": ["everyone"]}, ["a", "b"],
                                 latest_user_message="Morning, everyone.")
        self.assertEqual(len(speakers), 1)

    def test_a_reply_that_asks_someone_gets_their_answer(self):
        speakers, _ = self.batch({"concerned": ["Alex"]}, ["Jordan, you in?", "x"])
        self.assertEqual(speakers, ["Alex", "Jordan"])
        speakers, _ = self.batch({"concerned": ["Alex"]}, ["Nice shot.", "x"])
        self.assertEqual(speakers, ["Alex"])

    def test_used_speaker_not_picked_again(self):
        decision = self.decide({"concerned": ["Alex"]}, used_this_batch=["Alex"],
                               latest_user_message="Alex, Taylor?")
        self.assertEqual(decision["next_speaker"], END_INTERACTION)

    RELEVANT = {"Jordan": "feels hurt by Alex: Alex laughed at Jordan's miss.", "Taylor": "promised: x"}

    def test_scene_initiative_comes_after_whoever_the_moment_concerns(self):
        """Initiative when it's relevant to the scene (Eric, Dec 8): on a
        user turn the reading may name someone whose own reason bears on
        the scene; they go once the people spoken to or concerned have, and
        only one a batch."""
        reading = {"concerned": ["Alex"], "initiative": "Jordan"}
        speakers, _ = self.batch(reading, ["Sure.", "x", "y"], relevant=self.RELEVANT,
                                 latest_user_message="Alex, ready?")
        self.assertEqual(speakers, ["Alex", "Jordan"])
        system = self.prompts[0][0]
        self.assertIn("  - Jordan: feels hurt by Alex", system)
        self.assertNotIn("Taylor: promised", system)               # not here
        self.assertIn('"initiative": "name or empty"', system)
        decision = self.decide({"initiative": "Jordan"}, relevant=self.RELEVANT, latest_user_message="*I sit.*")
        self.assertEqual((decision["next_speaker"], decision.get("initiative")), ("Jordan", True))

    def test_scene_initiative_needs_a_relevant_name_and_no_continue(self):
        self.assertEqual(self.decide({"initiative": "Alex"}, relevant=self.RELEVANT,
                                     latest_user_message="*I sit.*")["next_speaker"], END_INTERACTION)
        self.decide({"concerned": ["Alex"]})
        self.assertNotIn('"initiative"', self.prompts[-1][0])     # nobody's reason bears on it
        self.decide({}, relevant=self.RELEVANT, carry_on=True)
        self.assertNotIn("one of these characters", self.prompts[-1][0])


class ParseReadingTests(unittest.TestCase):
    """ROADMAP error 15: a router reply cut off by its token limit."""

    def test_whole_reply(self):
        self.assertEqual(parse_reading('{"concerned": ["Maddie"], "reason": "x"}')["concerned"], ["Maddie"])

    def test_cut_off_inside_the_reason_keeps_the_rest(self):
        raw = ('{"event": "remark", "addressed": ["Bonnie"], "concerned": ["Maddie", "Bonnie"], '
               '"intensity": "medium", "focus": "dialogue", "reason": "Maddie has the strongest stake because')
        self.assertEqual(parse_reading(raw), {"event": "remark", "addressed": ["Bonnie"],
                                              "concerned": ["Maddie", "Bonnie"],
                                              "intensity": "medium", "focus": "dialogue"})

    def test_nothing_usable(self):
        self.assertEqual(parse_reading("not json"), {})
        self.assertEqual(parse_reading('["Maddie"]'), {})


if __name__ == "__main__":
    unittest.main()
