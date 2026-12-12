"""Offline tests for walk-ons: one-off people the narrator speaks for."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

import conversation as conversation_module  # noqa: E402
import walk_ons  # noqa: E402
from story_pack import StoryPackError, load_pack, story_settings  # noqa: E402
from test_persistence import EngineTestCase  # noqa: E402

TEAMMATE = {
    "role": "teammate", "description": "A player outside the main cast.",
    "speech_style": "Gossipy.", "voice_lines": ["Okay, I didn't hear this from me."],
    "names": ["Jess Alvarez", "Kayla Brooks"],
}
REPORTER = {"role": "student reporter", "description": "", "speech_style": "",
            "voice_lines": [], "names": ["Avery Stone"]}
HOOKS = ["A national-team scout is coming to the Duke game.", "The hotel lost the rooming list."]
SETTINGS = {"walk_ons": {"roles": [TEAMMATE, REPORTER], "hooks": HOOKS},
            "supporting_cast": [{"name": "Priya Shah", "aliases": ["Priya"], "description": ""}]}


def d(text, **extra):
    return {"type": "dialogue", "text": text, **extra}


def n(text):
    return {"type": "narration", "text": text}


class LoaderTests(unittest.TestCase):
    def load(self, walk, supporting=None):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "pack"
            (folder / "characters").mkdir(parents=True)
            story = {"title": "T", "walk_ons": walk, "supporting_cast": supporting or []}
            (folder / "story.json").write_text(json.dumps(story), encoding="utf-8")
            for name, is_user in (("Alex", False), ("Eric", True)):
                card = {"name": name, "personality": "Calm.", "is_user": is_user}
                (folder / "characters" / f"{name.lower()}.json").write_text(json.dumps(card), encoding="utf-8")
            return load_pack(folder)

    def test_loads(self):
        pack = self.load({"roles": [{"role": " teammate ", "names": ["Jess"]}], "hooks": ["News."]})
        self.assertEqual(pack["settings"]["walk_ons"], {
            "roles": [{"role": "teammate", "pronouns": "", "description": "", "speech_style": "",
                       "voice_lines": [], "cues": [], "names": ["Jess"]}],
            "hooks": ["News."],
        })
        self.assertEqual(story_settings({})["walk_ons"], {"roles": [], "hooks": []})

    def test_bad_entries_are_rejected(self):
        for walk, supporting in (
            ("teammates", None),
            ({"roles": [{"names": ["Jess"]}]}, None),                       # no role
            ({"roles": [{"role": "teammate"}]}, None),                      # no names
            ({"roles": [{"role": "a", "names": ["X"]}, {"role": "A", "names": ["Y"]}]}, None),
            ({"roles": [{"role": "teammate", "names": ["Alex"]}]}, None),   # a character
            ({"roles": [{"role": "teammate", "names": ["Priya"]}]},         # a side character
             [{"name": "Priya Shah", "aliases": ["Priya"]}]),
        ):
            with self.subTest(walk=walk), self.assertRaises(StoryPackError):
                self.load(walk, supporting)


class HelperTests(unittest.TestCase):
    def test_find_role(self):
        settings = SETTINGS
        self.assertEqual(walk_ons.find_role(settings, "Teammate")["role"], "teammate")
        self.assertEqual(walk_ons.find_role(settings, "reporter")["role"], "student reporter")
        self.assertIsNone(walk_ons.find_role(settings, "pilot"))
        self.assertIsNone(walk_ons.find_role(settings, None))

    def test_names(self):
        self.assertEqual(walk_ons.new_walk_on(TEAMMATE, set())["name"], "Jess Alvarez")
        self.assertEqual(walk_ons.new_walk_on(TEAMMATE, {"jess alvarez"})["name"], "Kayla Brooks")
        self.assertIsNone(walk_ons.new_walk_on(TEAMMATE, {"jess alvarez", "kayla brooks"}))
        # A name from the message wins, if it's free and looks like a name.
        self.assertEqual(walk_ons.new_walk_on(TEAMMATE, set(), "number nine")["name"], "Number Nine")
        self.assertEqual(walk_ons.new_walk_on(TEAMMATE, set(), "lena")["name"], "Lena")
        self.assertEqual(walk_ons.new_walk_on(TEAMMATE, {"lena"}, "Lena")["name"], "Jess Alvarez")
        self.assertEqual(walk_ons.new_walk_on(TEAMMATE, set(), "the girl in #9!")["name"], "Jess Alvarez")
        person = walk_ons.new_walk_on(TEAMMATE, set())
        self.assertEqual((person["aliases"], person["role"]), (["Jess"], "teammate"))

    def test_hooks(self):
        history = [{"segments": [d('"Scout at Duke," Jess says.', hook=HOOKS[0])]}]
        self.assertEqual(walk_ons.next_hook(SETTINGS, []), HOOKS[0])
        self.assertEqual(walk_ons.next_hook(SETTINGS, history), HOOKS[1])
        self.assertTrue(walk_ons.hook_used(HOOKS[0], [d('"There\'s a national-team scout at the Duke game."')]))
        self.assertFalse(walk_ons.hook_used(HOOKS[0], [d('"No idea, sorry."')]))

    def test_cues(self):
        settings = {"walk_ons": {"roles": [dict(TEAMMATE, cues=["defender", "keeper"]), REPORTER]}}
        self.assertEqual(walk_ons.cued_roles(settings, "*Eric sits by one of the defenders.*"),
                         [("teammate", "defender")])
        self.assertEqual(walk_ons.cued_roles(settings, "A student reporter waves."),
                         [("student reporter", "student reporter")])
        self.assertEqual(walk_ons.cued_roles(settings, "Nice save, Bonnie."), [])

    def test_appeared(self):
        history = [
            {"segments": [d('"Hi," Jess says.', voice="Jess Alvarez", role="teammate")]},
            {"segments": [d('"Laps," Priya says.', voice="Priya Shah")]},
            {"segments": [d('"Again," Jess says.', voice="Jess Alvarez", role="teammate")]},
        ]
        people = walk_ons.appeared(history, SETTINGS)
        self.assertEqual([p["name"] for p in people], ["Jess Alvarez"])
        self.assertEqual(people[0]["voice_lines"], TEAMMATE["voice_lines"])


TEAMMATE_ROUTE = {"next_speaker": "Narrator", "walk_on": "teammate"}


class EngineTests(EngineTestCase):
    STORY_SETTINGS = SETTINGS

    def setUp(self):
        super().setUp()
        self.replies, self.system_prompts = [], []
        patch = mock.patch.object(conversation_module, "generate_response", self.character)
        patch.start()
        self.addCleanup(patch.stop)

    def character(self, system_prompt, prompt, *, think=False, num_predict=0):
        self.system_prompts.append(system_prompt)
        return self.replies.pop(0)

    def last(self):
        return self.conv.history[-1]["segments"]

    def test_a_walk_on_answers_and_lets_a_hook_slip(self):
        self.replies = ['*A midfielder with a taped wrist, Jess Alvarez, looks up.* '
                        '"Heard a national-team scout is coming to the Duke game," Jess says.']
        self.say("*Eric asks one of the defenders.* Anything I should know?", TEAMMATE_ROUTE)
        self.assertEqual(self.last()[1], d(
            '"Heard a national-team scout is coming to the Duke game," Jess says.',
            voice="Jess Alvarez", role="teammate", hook=HOOKS[0],
        ))
        prompt = self.system_prompts[0]
        self.assertIn("JESS ALVAREZ, a teammate nobody has named yet", prompt)
        self.assertIn("Okay, I didn't hear this from me.", prompt)
        self.assertIn(HOOKS[0], prompt)
        self.assertIn("WALK-ONS", self.models.router_prompts[0])
        # The next walk-on gets a new name and the next hook.
        self.replies = ['"No clue," Kayla says.']
        self.say("*Eric turns to another player.* You?", TEAMMATE_ROUTE)
        self.assertEqual(self.last()[0]["voice"], "Kayla Brooks")
        self.assertIn(HOOKS[1], self.system_prompts[1])
        self.assertNotIn("hook", self.last()[0])     # unused: still available
        self.assertEqual(walk_ons.next_hook(SETTINGS, self.conv.history), HOOKS[1])

    def test_a_walk_on_stays_the_same_person(self):
        self.replies = ['"Sure," Jess says.']
        self.say("Hey, you, the defender.", TEAMMATE_ROUTE)
        # Named again: offered to the router like a side character.
        self.replies = ['"Told you," Jess says.']
        self.say("Jess, what did you mean?", {"next_speaker": "Narrator", "voice": "jess"})
        router = self.models.router_prompts[-1]     # one reading per batch
        self.assertIn("- Jess Alvarez (also Jess), the teammate who spoke earlier: A player outside the main cast.", router)
        self.assertIn("JESS ALVAREZ, the teammate who appeared earlier", self.system_prompts[-1])
        self.assertNotIn(HOOKS[1], self.system_prompts[-1])
        self.assertEqual(self.last()[0]["voice"], "Jess Alvarez")

    def test_recent_walk_on_can_be_asked_again_without_a_name(self):
        self.replies = ['"Sure," Jess says.']
        self.say("Hey, you, the defender.", TEAMMATE_ROUTE)
        self.assertEqual(self.conv._voices(), [])          # just answered
        self.models.route_queue = []
        self.replies = ['"Coach did," Jess says.']
        self.conv.user_message("*Eric goes back to the defender from earlier.* Who told you?")
        self.assertIn("Jess Alvarez (also Jess), the teammate who spoke earlier",
                      self.models.router_prompts[-1])

    def test_router_gets_a_cue_hint(self):
        self.conv.story["settings"]["walk_ons"]["roles"][0]["cues"] = ["defender"]
        self.models.route_queue = []
        self.replies = ['"Long one," Alex says.']
        self.conv.user_message("*Eric sits by one of the defenders.* Long day?")
        self.assertIn('HINT: the latest message mentions a possible walk-on: teammate (it says "defender")',
                      self.models.router_prompts[-1])
        # Once a teammate has spoken, the same cue points at her.
        self.replies = ['"Sure," Jess says.']
        self.say("Hey, you, the defender.", TEAMMATE_ROUTE)
        self.models.route_queue = []
        self.replies = ['"Coach did," Jess says.']
        self.conv.user_message("*Eric goes back to the defender from earlier.* Who told you?")
        self.assertIn('probably means Jess Alvarez, the teammate who spoke earlier: if so, put "Jess Alvarez" in "addressed"',
                      self.models.router_prompts[-1])

    def test_cues_outrank_the_routers_role(self):
        self.conv.story["settings"]["walk_ons"]["roles"][0]["cues"] = ["defender"]
        self.replies = ['"Long day," Jess says.']
        self.say("*Eric sits by one of the defenders.* Long day?",
                 {"next_speaker": "Narrator", "walk_on": "student reporter"})
        self.assertEqual(self.last()[0]["role"], "teammate")

    def test_a_walk_on_with_only_narration_left_still_appeared(self):
        self.replies = ['*A camera operator, Jess Alvarez, lowers the rig.*']
        self.say("Hey, you, the defender.", TEAMMATE_ROUTE)
        self.assertEqual([p["name"] for p in walk_ons.appeared(self.conv.history, SETTINGS)], ["Jess Alvarez"])

    def test_voice_line_inside_a_longer_sentence_is_an_echo(self):
        self.replies = [
            '"Okay, I didn\'t hear this from me," Jess says, leaning in.',
            '"Fine, ask Coach," Jess says.',
        ]
        self.say("Hey, you, the defender.", TEAMMATE_ROUTE)
        self.assertEqual(self.last()[0]["text"], '"Fine, ask Coach," Jess says.')
        self.assertTrue(any(e["type"] == "echo" for e in self.events))

    def test_name_from_the_message(self):
        self.replies = ['"Yeah?" Lena says.']
        self.say("Lena, got a second?", dict(TEAMMATE_ROUTE, walk_on_name="Lena"))
        self.assertEqual(self.last()[0]["voice"], "Lena")

    def test_main_characters_cant_voice_a_walk_on(self):
        self.replies = ['"Sure," Jess says.']
        self.say("Hey, you, the defender.", TEAMMATE_ROUTE)
        self.replies = ['"Ignore her," Jess says. "Fine," Alex says.']
        self.say("Alex?", "Alex")
        self.assertEqual(self.last(), [d('"Fine," Alex says.')])

    def test_undo_forgets_the_walk_on_and_the_hook(self):
        self.replies = ['"A national-team scout is coming to the Duke game," Jess says.']
        self.say("Hey, you, the defender.", TEAMMATE_ROUTE)
        self.conv.undo_last_turn()
        self.assertEqual(walk_ons.appeared(self.conv.history, SETTINGS), [])
        self.assertEqual(walk_ons.next_hook(SETTINGS, self.conv.history), HOOKS[0])

    def test_continue_brings_back_the_same_walk_on(self):
        self.replies = ['"Sure," Jess says.', '"And another thing," Jess says.']
        self.say("Hey, you, the defender.", TEAMMATE_ROUTE)
        self.models.route_queue = [TEAMMATE_ROUTE]
        self.conv.continue_conversation()
        self.assertEqual(self.last()[0]["voice"], "Jess Alvarez")
        self.assertEqual([p["name"] for p in walk_ons.appeared(self.conv.history, SETTINGS)], ["Jess Alvarez"])

    def test_pool_used_up_ends_the_batch(self):
        self.replies = ['"One," Jess says.', '"Two," Kayla says.']
        self.say("You there.", TEAMMATE_ROUTE)
        self.say("And you.", TEAMMATE_ROUTE)
        self.say("And you?", TEAMMATE_ROUTE)
        self.assertEqual(self.conv.history[-1]["message_type"], "user")
        self.assertTrue(any("No unused names" in e.get("text", "") for e in self.events))


class RouterTests(unittest.TestCase):
    def decide(self, reading, used=(), message="*Eric turns to the reporter.* Got a minute?", voices=()):
        from turn_router import TurnRouter

        with mock.patch("turn_router.generate_router_response", lambda s, p: json.dumps(reading)):
            return TurnRouter([{"name": "Alex"}]).decide_next_speaker(
                transcript="", user_character_name="Eric", used_this_batch=list(used),
                eligible_names=["Alex"], walk_on_roles=[TEAMMATE, REPORTER],
                latest_user_message=message, voices=list(voices),
            )

    def test_walk_on_role(self):
        result = self.decide({"walk_on": "Reporter", "walk_on_name": "Lena"})
        self.assertEqual((result["next_speaker"], result["walk_on"], result["walk_on_name"]),
                         ("Narrator", "student reporter", "Lena"))

    def test_someone_outside_the_roles_is_a_one_off(self):
        # Eric, Dec 9: a friend who joins for a moment can speak, through the
        # narrator, with no personality or memory.
        result = self.decide({"walk_on": "Bonnie's friend", "walk_on_name": "Jess"})
        self.assertEqual((result["next_speaker"], result["walk_on"], result["walk_on_name"]),
                         ("Narrator", "Bonnie's friend", "Jess"))
        self.assertNotEqual(self.decide({"walk_on": "null"})["next_speaker"], "Narrator")

    def test_a_one_off_has_no_personality(self):
        role = walk_ons.one_off_role("Bonnie's friend")
        person = walk_ons.new_walk_on(role, set(), "Jess")
        self.assertEqual((person["name"], person["description"], person["voice_lines"], person["one_off"]),
                         ("Jess", "", [], True))
        unnamed = walk_ons.new_walk_on(role, set())
        self.assertEqual(unnamed["name"], "Bonnie's friend")
        self.assertEqual(walk_ons.new_walk_on(role, {"bonnie's friend"})["name"], "Bonnie's friend 2")
        from prompts import _voice_mode_section
        text = _voice_mode_section({**person, "new": True}, "Eric", [{"name": "Bonnie"}])
        self.assertIn("a one-off person who is here only for this moment", text)
        self.assertNotIn("Who Jess is", text)

    def test_walk_on_from_earlier_named_by_the_reading(self):
        # The cue hint tells the model who "the defender from earlier" is; it
        # names her in "addressed", and a recent walk-on needs no name check.
        jess = {"name": "Jess Alvarez", "aliases": ["Jess"], "role": "teammate"}
        result = self.decide({"addressed": ["Jess Alvarez"]}, voices=[jess],
                             message="*Eric goes back to the defender from earlier.* Who told you?")
        self.assertEqual((result["next_speaker"], result.get("voice")), ("Narrator", "Jess Alvarez"))

    def test_no_walk_ons_after_the_narrator_spoke(self):
        result = self.decide({"walk_on": "teammate"}, used=["Narrator"])
        self.assertEqual(result["next_speaker"], "END")


if __name__ == "__main__":
    unittest.main()
