"""Offline tests for initiative on an invitation to choose (Eric, Dec 10):
"*Bonnie decides*", "*Maddie looks at the menu and chooses what to eat*",
"Maddie, what do you want to order?" have the one asked answer next with a
concrete choice of their own (choice_invite.py, prompts CHOICE)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

from choice_invite import EVERYONE, has_pick, in_narration, in_speech  # noqa: E402
from reply_cleanup import parse_segments  # noqa: E402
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


class PickTests(unittest.TestCase):
    def test_a_reply_that_picks(self):
        # The picks seen live in dec10k and dec10l.
        for text in ('*Maddie flips the menu closed, pointing to a spicy chicken sandwich.* "Whatever."',
                     '"I\'m getting the mimosa; obviously, I need the bubbles."',
                     '"I\'m grabbing a textbook and heading to the library."',
                     '"I\'ll take the scallop tartare."',
                     '"Tart. If you want something, order yourself the pita."',
                     '"Let\'s hit the beach after this."',
                     '"Back right. Closest to the AC vent."',
                     '*Bonnie slides into the passenger seat.*'):
            self.assertTrue(has_pick(parse_segments(text)), text)

    def test_a_reply_with_no_pick(self):
        # Error 93: dec10k's "Come on, Eric, don't be boring" and dec10l's jab.
        for text in ('*Bonnie leans back against the booth cushion.* "Come on, Eric, don\'t be boring."',
                     '*Bonnie checks her reflection in the window.* "Since you\'re so good at math, intern, tell '
                     'Coach Reyes exactly how much we spent."',
                     '"You pick."', '"Whatever you want, Eric."', '"Don\'t look at me."',
                     '*She shrugs.* "Why are you asking me?"'):
            self.assertFalse(has_pick(parse_segments(text)), text)

    def test_a_seat_taken_by_flopping_into_it(self):
        # Error 93, live dec10t_car_hotel: "flops into the middle seat" wasn't a pick.
        for text in ('*Maddie flops into the middle seat.*', '*Maddie plops down into the back seat.*',
                     '*Bonnie climbs into the front.*', '*Maddie calls shotgun.*',
                     '"I\'m sticking with the salmon."'):
            self.assertTrue(has_pick(parse_segments(text)), text)
        self.assertFalse(has_pick(parse_segments('*Maddie flops onto the couch.*')))

    def test_a_plan_asked_for_needs_a_plan(self):
        # Error 93, live dec10t_choice: asked "What do you two want to do after
        # this?", Bonnie's "I'm sticking with the salmon" counted as her plan.
        question = "What do you two want to do after this?"
        for text in ('*Bonnie spears another bite.* "I\'m sticking with the salmon. It\'s actually good."',
                     '"I\'ll have another mimosa."', '*She points at the dessert menu.*',
                     '"I\'m so full."', '"Still the salmon."'):
            self.assertFalse(has_pick(parse_segments(text), question), text)
        for text in ('"Let\'s hit the beach after this."', '"I\'m heading home. Early practice."',
                     '"Beach."', '"I want to catch the late movie."', '"We should get drinks at the Rat."',
                     '*Bonnie grabs her keys and heads for the door.*'):
            self.assertTrue(has_pick(parse_segments(text), question), text)
        # An order still answers an order.
        self.assertTrue(has_pick(parse_segments('"I\'ll have another mimosa."'), "What are you getting?"))

    def test_a_sentence_about_something_else_is_not_a_short_pick(self):
        for text in ('"It\'s actually good."', '"I\'m so full."', '"That\'s gross."', '"So loud in here."'):
            self.assertFalse(has_pick(parse_segments(text)), text)
        for text in ('"Tart."', '"Back right."', '"The scallops!"'):
            self.assertTrue(has_pick(parse_segments(text)), text)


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

    def test_no_pick_regenerates_once(self):
        # Error 93: a reply with no pick is regenerated once, told so.
        self.models.scripted["Taylor"] = ['"Come on, Eric, don\'t be boring."', '"I\'ll take the fish tacos."']
        self.say("Taylor, what do you want to order?", "Taylor")
        prompts = self.prompts_for("Taylor")
        self.assertIn("NO PICK: The last draft of this turn made no pick", prompts[-1])
        self.assertIn("don't be boring", prompts[-1])
        [event] = [e for e in self.events if e["type"] == "no_pick"]
        self.assertEqual((event["speaker"], event["action"]), ("Taylor", "retried"))
        said = [e for e in self.events if e["type"] == "message" and e["speaker"] == "Taylor"][-1]
        self.assertIn("fish tacos", " ".join(s["text"] for s in said["segments"]))

    def test_no_pick_twice_keeps_the_first(self):
        self.models.scripted["Taylor"] = ['"Come on, Eric, don\'t be boring."', '"Why are you asking me?"']
        self.say("Taylor, what do you want to order?", "Taylor")
        [event] = [e for e in self.events if e["type"] == "no_pick"]
        self.assertEqual(event["action"], "kept")
        said = [e for e in self.events if e["type"] == "message" and e["speaker"] == "Taylor"][-1]
        self.assertIn("boring", " ".join(s["text"] for s in said["segments"]))

    def test_an_order_does_not_answer_a_plan(self):
        # Error 93, live dec10t_choice: the plan asked for, the salmon given.
        self.models.scripted["Taylor"] = ['"I\'m sticking with the salmon."', '"Let\'s hit the beach."']
        self.say("Taylor, what do you want to do after this?", "Taylor")
        prompts = self.prompts_for("Taylor")
        self.assertIn("NO PICK: The last draft of this turn made no pick", prompts[-1])
        self.assertIn("the pick is a plan", prompts[-1])
        [event] = [e for e in self.events if e["type"] == "no_pick"]
        self.assertEqual(event["action"], "retried")

    def test_a_pick_costs_no_retry(self):
        self.models.scripted["Taylor"] = ['"I\'ll have the burger."']
        count = len(self.prompts_for("Taylor"))
        self.say("Taylor, what do you want to order?", "Taylor")
        self.assertEqual(len(self.prompts_for("Taylor")), count + 1)
        self.assertEqual([e for e in self.events if e["type"] == "no_pick"], [])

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
