"""Offline tests for initiative on an invitation to choose (Eric, Dec 10):
"*Bonnie decides*", "*Maddie looks at the menu and chooses what to eat*",
"Maddie, what do you want to order?" have the one asked answer next with a
concrete choice of their own (choice_invite.py, prompts CHOICE)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from choice_invite import EVERYONE, in_narration, in_speech, made_pick  # noqa: E402
from test_persistence import EngineTestCase  # noqa: E402

NAMES = {"Bonnie": ["Bonnie Roberts"], "Maddie": ["Maddie Carter"], "Malik": []}


class DetectTests(unittest.TestCase):
    def test_narration_that_hands_someone_the_choice(self):
        for text, name in [
            ("Bonnie decides.", "Bonnie"),
            ("Maddie chooses what to do.", "Maddie"),
            ("Maddie looks at the menu and chooses what to eat.", "Maddie"),
            ("Bonnie takes a moment and decides where they should go next.", "Bonnie"),
            ("Bonnie makes up her mind.", "Bonnie"),
            ("Maddie picks something off the menu.", "Maddie"),
            ("I let Maddie pick.", "Maddie"),
            ("I ask Maddie to decide.", "Maddie"),
            ("Eric leaves it up to Bonnie.", "Bonnie"),
            ("Bonnie watches Maddie choose.", "Maddie"),
        ]:
            self.assertEqual([found for found, _ in in_narration(text, NAMES)], [name], text)

    def test_narration_that_already_says_the_choice_or_isnt_one(self):
        for text in ("Maddie decides to order the tacos.", "Maddie chooses the burger.", "Bonnie picks up her bag.",
                     "Maddie decided long ago that Bonnie was trouble.", "Bonnie looks at the menu."):
            self.assertEqual(in_narration(text, NAMES), [], text)

    def test_questions_that_ask_for_a_pick(self):
        for text, name in [
            ("Maddie, what do you want to order?", "Maddie"),
            ("What do you want, Malik?", "Malik"),
            ("Your call, Bonnie.", "Bonnie"),
            ("Which one do you want, Maddie?", "Maddie"),
            ("What are you getting?", None),
            ("What do you two want to do tonight?", EVERYONE),
            ("What's your order?", None),
            ("So what should we do?", None),
        ]:
            self.assertEqual([found for found, _ in in_speech(text, NAMES)], [name], text)
        for text in ("I want the tacos.", "What do you want from me, Bonnie?", "I don't know what you want."):
            self.assertEqual(in_speech(text, NAMES), [], text)


class EngineChoiceTests(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.models.scene_updates["at the Rat"] = [
            {"character": n, "location": "The Rat"} for n in ("Eric", "Jordan", "Taylor")
        ] + [{"character": "Alex", "location": "Alex's Dorm"}]
        self.say("*Jordan, Taylor and I sit at the Rat. Alex is back at Alex's Dorm.*", "Jordan")

    def prompts_for(self, name):
        return [prompt for _, prompt, _ in self.models.turn_prompts if f"Write {name}'s next turn" in prompt]

    def test_narration_invites_and_the_one_asked_answers_first(self):
        # Eric's example: "*maddie looks at the menu and chooses what to eat*".
        count = len(self.models.turn_prompts)
        self.say("*Taylor looks at the menu and chooses what to eat.*", "Jordan")
        first = self.models.turn_prompts[count][1]
        self.assertIn("Write Taylor's next turn", first)
        self.assertIn('CHOICE: Taylor has been asked to make a choice ("Taylor looks at the menu and chooses what '
                      'to eat.")', first)
        self.assertIn("Don't hand the choice back", first)
        [event] = [e for e in self.events if e["type"] == "choice"]
        self.assertEqual(event["speaker"], "Taylor")
        # Only Taylor was asked: Jordan, after, gets no CHOICE.
        self.assertFalse(any("CHOICE:" in prompt for prompt in self.prompts_for("Jordan")))

    def test_asked_out_loud_by_name_or_unnamed(self):
        self.say("Taylor, what do you want to order?", "Taylor")
        self.assertIn("CHOICE: Taylor has been asked", self.prompts_for("Taylor")[-1])
        self.say("What are you getting?", "Jordan")
        self.assertIn("CHOICE: Jordan has been asked", self.prompts_for("Jordan")[-1])

    def test_you_two_asks_both(self):
        # live, dec10k: "What do you two want to do after this?" asked only
        # Bonnie, who answered first.
        self.say("What do you two want to do after this?", "Jordan", "Taylor")
        self.assertIn("CHOICE: Jordan has been asked", self.prompts_for("Jordan")[-1])
        self.assertIn("CHOICE: Taylor has been asked", self.prompts_for("Taylor")[-1])
        self.assertIn("This turn, Taylor names the actual pick", self.prompts_for("Taylor")[-1])
        self.assertEqual([e["speaker"] for e in self.events if e["type"] == "choice"], ["Jordan", "Taylor"])

    def test_a_reply_with_no_pick_is_asked_for_once_more(self):
        """Error 93 (live, dec10l): Bonnie answered "What do you two want to
        do after this?" with a jab and no plan."""
        self.models.scripted["Taylor"] = ['"Ask the intern, he does the math."', '"The tacos. Obviously."']
        self.models.choice_replies = [{"pick": "", "quote": ""}, {"pick": "tacos", "quote": "The tacos"}]
        self.say("Taylor, what do you want to order?", "Taylor")
        self.assertIn("tacos", str(self.rows()[-1]["segments"]))
        self.assertIn("never made a pick", self.prompts_for("Taylor")[-1])
        self.assertEqual([e["speaker"] for e in self.events if e["type"] == "no_pick"], ["Taylor"])

    def test_no_pick_twice_keeps_the_first_reply(self):
        self.models.scripted["Taylor"] = ['"Ask the intern, he does the math."', '"You are so boring tonight."']
        self.models.choice_replies = [{"pick": "", "quote": ""}] * 2
        self.say("Taylor, what do you want to order?", "Taylor")
        self.assertIn("does the math", str(self.rows()[-1]["segments"]))
        self.assertEqual(len(self.models.choice_prompts), 2)

    def test_what_counts_as_a_pick(self):
        reply = 'Taylor grins. "The tacos, obviously."'
        self.assertTrue(made_pick('{"pick": "tacos", "quote": "The tacos, obviously."}', reply))
        self.assertFalse(made_pick('{"pick": "", "quote": ""}', reply))
        self.assertFalse(made_pick('{"pick": null}', reply))
        self.assertFalse(made_pick('{"pick": "pizza", "quote": "I want the big pizza tonight"}', reply))
        self.assertTrue(made_pick("not json", reply))     # a bad call never costs a regeneration

    def test_a_character_can_ask_another(self):
        self.models.scripted["Jordan"] = ['"What do you want, Taylor?"']
        self.say("I'm starving.", "Jordan")
        self.assertIn("CHOICE: Taylor has been asked to make a choice (\"What do you want, Taylor?\")",
                      self.prompts_for("Taylor")[-1])

    def test_no_invitation_no_choice(self):
        self.say("*Taylor decides to order the tacos.* Good call.", "Taylor")
        self.say("I want the tacos.", "Jordan")
        self.assertFalse(any("CHOICE:" in prompt for _, prompt, _ in self.models.turn_prompts))
        self.assertEqual([e for e in self.events if e["type"] == "choice"], [])

    def test_someone_who_cant_hear_isnt_brought_in(self):
        # Alex is at the dorm: "*Alex decides*" doesn't make him answer at the Rat.
        self.say("*Alex decides.*", "Jordan")
        self.assertEqual(self.prompts_for("Alex"), [])

    def test_initiative_off_no_choice(self):
        self.conv.initiative = False
        self.say("*Taylor chooses what to eat.*", "Jordan")
        self.assertFalse(any("CHOICE:" in prompt for _, prompt, _ in self.models.turn_prompts))


if __name__ == "__main__":
    unittest.main()
