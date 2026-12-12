"""Offline tests for error 77 (Eric, Dec 10): someone who isn't here isn't
treated as present. Played characters who are away can be talked about, not
placed here; supporting cast who aren't part of the scene aren't brought up at
all; the scene state says who isn't here (option b); the narrator doesn't
speak for a side character only another character named."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

from absence_guard import find_absent, placed_here  # noqa: E402
from prompts import build_turn_prompt  # noqa: E402
from reply_cleanup import parse_segments  # noqa: E402
from length_profiles import build_profile  # noqa: E402
from test_persistence import EngineTestCase  # noqa: E402

PROFILE = build_profile("low", "mixed")

SIDE = {"Priya Shah": ["Priya"], "Coach Elena Reyes": ["Coach", "Reyes", "Coach Reyes"]}
SUPPORTING = [
    {"name": "Coach Elena Reyes", "aliases": ["Coach", "Reyes", "Coach Reyes"], "description": "Head coach."},
    {"name": "Priya Shah", "aliases": ["Priya"], "description": "Taylor's best friend."},
]


class FindAbsentTests(unittest.TestCase):
    def test_placing_someone_away_here(self):
        # live, dec10c: Maddie had Priya "waiting in the living room".
        reply = parse_segments('*Jordan leans on the counter.* "Priya is waiting in the living room. '
                               'Alex is waiting downstairs." *Alex laughs from the doorway.*')
        found = find_absent(reply, "Jordan", {"Alex": []}, {}, {"Priya Shah": ["Priya"]})
        self.assertEqual([(name, kind) for _, name, kind in found],
                         [("Priya Shah", "away"), ("Alex", "away"), ("Alex", "away")])

    def test_talking_about_someone_away_is_fine(self):
        reply = parse_segments('"Alex would hate this. Alex has been weird all week. Alex texts me later." '
                               '*She pictures Alex laughing.*')
        self.assertEqual(find_absent(reply, "Jordan", {"Alex": []}, {}), [])
        self.assertFalse(placed_here("Alex has a game tomorrow.", "Alex", True))
        self.assertTrue(placed_here("Alex leans against the fridge.", "Alex", True))

    def test_side_cast_out_of_the_scene_is_not_brought_up(self):
        reply = parse_segments('"Priya needs a ride." "Coach Reyes would bench you." "Fine."')
        found = find_absent(reply, "Jordan", {}, SIDE)
        self.assertEqual([(line, name, kind) for line, name, kind in found], [
            ('"Priya needs a ride."', "Priya Shah", "side"),
            ('"Coach Reyes would bench you."', "Coach Elena Reyes", "side"),
        ])

    def test_the_regeneration_note(self):
        prompt = build_turn_prompt("Jordan", "", "", PROFILE, user_name="Eric",
                                   mixed=[('"Priya needs a ride."', "Priya Shah", "side"),
                                          ("Alex laughs from the doorway.", "Alex", "away")])
        self.assertIn("It treated someone who isn't here as present:", prompt)
        self.assertIn("(Priya Shah isn't part of this scene)", prompt)
        self.assertIn("(Alex isn't here)", prompt)
        self.assertNotIn("whose fact is whose", prompt)


class EngineAbsenceTests(EngineTestCase):
    STORY_SETTINGS = {"supporting_cast": SUPPORTING}

    def setUp(self):
        super().setUp()
        self.models.scene_updates["at the Rat"] = [
            {"character": n, "location": "The Rat"} for n in ("Eric", "Jordan", "Taylor")
        ] + [{"character": "Alex", "location": "Alex's Dorm"}]
        self.say("*Jordan, Taylor and I sit at the Rat. Alex is back at Alex's Dorm.*", "Jordan")
        self.assertEqual(self.conv.scene_manager.location_of("Alex"), "Alex's Dorm")

    def prompt(self):
        return self.models.turn_prompts[-1][1]

    def test_the_scene_state_says_who_is_not_here(self):
        # Option b (Eric, Dec 10).
        self.say("So, Alex.", "Jordan")
        prompt = self.prompt()
        self.assertIn("NOT HERE: Alex.", prompt)
        self.assertIn("NOT IN THIS SCENE: Coach Elena Reyes, Priya Shah (supporting cast).", prompt)
        self.say("Has Priya said anything to you?", "Taylor")
        prompt = self.prompt()
        self.assertIn("ALSO NOT HERE: Priya Shah (supporting cast Eric brought up).", prompt)
        self.assertIn("NOT IN THIS SCENE: Coach Elena Reyes (supporting cast).", prompt)

    def test_a_reply_placing_alex_here_is_regenerated_and_talk_about_him_kept(self):
        # Eric's live test (a): Taylor and Jordan talk about Alex, who isn't here.
        self.models.scripted["Jordan"] = ['"Alex is waiting downstairs."', '"Alex would hate this place."']
        self.say("What do you two make of Alex lately?", "Jordan")
        [event] = [e for e in self.events if e["type"] == "absent"]
        self.assertEqual((event["names"], event["kinds"], event["action"]), (["Alex"], ["away"], "retried"))
        self.assertTrue(any("It treated someone who isn't here as present" in prompt
                            for _, prompt, _ in self.models.turn_prompts))
        jordan = [e for e in self.conv.history if e["speaker"] == "Jordan"][-1]
        self.assertEqual(jordan["segments"][-1]["text"], '"Alex would hate this place."')

    def test_a_side_character_nobody_brought_up_is_cut(self):
        # Eric's live test (b), with Priya: she can't come up unless Eric
        # brings her up, and is never placed here.
        self.models.scripted["Jordan"] = ['"Priya needs a ride." "Sure."', '"Priya needs a ride later." "Sure."']
        self.say("Anyone need anything?", "Jordan")
        self.assertEqual(self.conv.history[-1]["segments"][-1]["text"], '"Sure."')
        removed = [e for e in self.events if e["type"] == "absent" and e["action"] == "removed"]
        self.assertEqual(removed[0]["names"], ["Priya Shah"])
        # Once Eric brings her up, she can be talked about, not placed here.
        self.models.scripted["Jordan"] = ['"Priya is waiting in the living room." "Sure."',
                                          '"Priya has been quiet all week."']
        self.say("Is Priya okay?", "Jordan")
        self.assertEqual(self.conv.history[-1]["segments"][-1]["text"], '"Priya has been quiet all week."')

    def test_the_narrator_does_not_speak_for_someone_only_a_character_named(self):
        self.models.scripted["Jordan"] = ['"Coach yelled at me today."']
        self.say("*I wave at the room.*", "Jordan")
        self.assertEqual(self.conv._voices(), [])
        # Jordan's "Coach yelled at me today." named someone not in the scene.
        self.assertEqual([e["names"] for e in self.events if e["type"] == "absent"][0], ["Coach Elena Reyes"])
        # Eric talking to Priya brings her in: the narrator answers for her.
        self.say("Priya, are you coming to the game?")
        self.assertEqual(self.conv.history[-1]["speaker"], "Narrator")
        self.assertEqual(self.conv._side_cast_in_scene(), ({"Priya Shah"}, {"Priya Shah"}))

    def test_coach_can_be_talked_about_while_away(self):
        # Error 89 (Eric, Dec 10): "talked_about_when_absent" in story.json
        # lets Coach come up in talk (live, dec10j: "before Coach sees us" was
        # regenerated and cut four times); she still isn't placed here.
        self.conv.story["settings"]["supporting_cast"][0]["talked_about_when_absent"] = True
        self.models.scripted["Jordan"] = ['"Let\'s go before Coach sees us."']
        self.say("Anyone need anything?", "Jordan")
        self.assertEqual([e for e in self.events if e["type"] == "absent"], [])
        self.assertEqual(self.conv.history[-1]["segments"][-1]["text"], '"Let\'s go before Coach sees us."')
        prompt = self.prompt()
        self.assertIn("ALSO NOT HERE: Coach Elena Reyes (supporting cast). They can be talked about", prompt)
        self.assertIn("NOT IN THIS SCENE: Priya Shah (supporting cast).", prompt)
        self.models.scripted["Jordan"] = ['"Coach is waiting outside." "Sure."', '"Coach is waiting outside." "Sure."']
        self.say("Anyone else?", "Jordan")
        [event] = [e for e in self.events if e["type"] == "absent" and e["action"] == "retried"]
        self.assertEqual((event["names"], event["kinds"]), (["Coach Elena Reyes"], ["away"]))
        self.assertEqual(self.conv.history[-1]["segments"][-1]["text"], '"Sure."')
        self.assertEqual(self.conv._voices(), [])

    def test_asking_about_priya_does_not_bring_her_in(self):
        # live, dec10g: "Is Priya coming to the opener?" had the narrator
        # answer for Priya, who wasn't there.
        self.say("Is Priya coming to the opener?", "Jordan")
        self.assertEqual(self.conv._side_cast_in_scene(), ({"Priya Shah"}, set()))
        self.assertEqual(self.conv._voices(), [])


if __name__ == "__main__":
    unittest.main()
