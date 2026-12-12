"""Offline tests for the supporting cast (ROADMAP 4.6, step 4): side
characters are listed in prompts, and nobody but them gets their lines."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

import conversation as conversation_module  # noqa: E402
from prompts import build_character_system_prompt, build_narrator_system_prompt  # noqa: E402
from reply_cleanup import keep_voice, name_the_voice, repair_segments  # noqa: E402
from story_pack import STORIES_DIR, StoryPackError, load_pack, story_settings, supporting_names  # noqa: E402
from test_persistence import CAST, USER, EngineTestCase  # noqa: E402

SUPPORTING = [
    {"name": "Coach Elena Reyes", "aliases": ["Coach", "Reyes"], "description": "Head coach. Blunt."},
    {"name": "Priya Shah", "aliases": ["Priya"], "description": "Vice-captain."},
]


def d(text):
    return {"type": "dialogue", "text": text}


def n(text):
    return {"type": "narration", "text": text}


class LoaderTests(unittest.TestCase):
    def write_pack(self, folder, supporting):
        (folder / "characters").mkdir(parents=True)
        story = {"title": "T", "supporting_cast": supporting}
        (folder / "story.json").write_text(json.dumps(story), encoding="utf-8")
        for name, is_user in (("Alex", False), ("Eric", True)):
            card = {"name": name, "personality": "Calm.", "is_user": is_user}
            (folder / "characters" / f"{name.lower()}.json").write_text(json.dumps(card), encoding="utf-8")

    def load(self, supporting):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "pack"
            self.write_pack(folder, supporting)
            return load_pack(folder)

    def test_pitch_rivals_has_its_supporting_cast(self):
        pack = load_pack(STORIES_DIR / "pitch_rivals")
        names = [person["name"] for person in pack["settings"]["supporting_cast"]]
        self.assertEqual(names, ["Coach Elena Reyes", "Sam Ortiz", "Priya Shah", "Dana Kim"])
        self.assertIn("Coach", supporting_names(pack["settings"]))
        self.assertFalse(any("Supporting cast" in line for line in pack["settings"]["plot"]["outline"]))

    def test_loads_and_defaults(self):
        pack = self.load([{"name": " Priya ", "aliases": ["P"]}])
        self.assertEqual(pack["settings"]["supporting_cast"], [
            {"name": "Priya", "pronouns": "", "description": "", "speech_style": "", "aliases": ["P"], "voice_lines": []}
        ])
        self.assertEqual(story_settings({})["supporting_cast"], [])
        self.assertEqual(supporting_names({}), [])

    def test_bad_entries_are_rejected(self):
        for bad in (
            {"supporting_cast": "Priya"},
            [{"aliases": ["P"]}],                       # no name
            [{"name": "Alex"}],                         # a main character
            [{"name": "Coach Eric", "aliases": ["eric"]}],   # the user character
            [{"name": "Narrator"}],
            [{"name": "Sam"}, {"name": "Samuel", "aliases": ["Sam"]}],  # alias used twice
            [{"name": "Priya", "aliases": "P"}],
        ):
            with self.subTest(bad=bad), self.assertRaises(StoryPackError):
                self.load(bad if isinstance(bad, list) else bad["supporting_cast"])


class PromptTests(unittest.TestCase):
    def story(self, supporting):
        return {"title": "T", "premise": "", "settings": story_settings({"supporting_cast": supporting})}

    def test_character_prompt_lists_them_and_forbids_their_lines(self):
        prompt = build_character_system_prompt(CAST[0], USER, self.story(SUPPORTING))
        self.assertIn("SUPPORTING CAST", prompt)
        self.assertIn("- Coach Elena Reyes (also Coach, Reyes): Head coach. Blunt.", prompt)
        self.assertIn("Never write dialogue for the supporting cast (Coach Elena Reyes, Priya Shah)", prompt)

    def test_narrator_prompt_lists_them(self):
        prompt = build_narrator_system_prompt(USER, self.story(SUPPORTING), CAST)
        self.assertIn("- Priya Shah (also Priya): Vice-captain.", prompt)

    def test_pronouns_are_shown_in_the_list_and_when_voiced(self):
        sam = {"name": "Sam Ortiz", "aliases": ["Sam"], "pronouns": "he/him", "description": "Head trainer."}
        story = self.story([sam])
        prompt = build_character_system_prompt(CAST[0], USER, story)
        self.assertIn("- Sam Ortiz (also Sam; he/him): Head trainer.", prompt)
        voiced = build_narrator_system_prompt(USER, story, CAST, voice=story["settings"]["supporting_cast"][0])
        self.assertIn("Pronouns: he/him", voiced)

    def test_pitch_rivals_pronouns(self):
        pack = load_pack(STORIES_DIR / "pitch_rivals")
        pronouns = {p["name"]: p["pronouns"] for p in pack["settings"]["supporting_cast"]}
        self.assertEqual(pronouns["Sam Ortiz"], "he/him")
        self.assertEqual(pronouns["Dana Kim"], "she/her")

    def test_nothing_added_without_a_supporting_cast(self):
        prompt = build_character_system_prompt(CAST[0], USER, self.story([]))
        self.assertNotIn("SUPPORTING CAST", prompt)
        self.assertNotIn("supporting cast", prompt)
        self.assertNotIn("SPEAK FOR", build_narrator_system_prompt(USER, self.story(SUPPORTING), CAST))


class CleanupTests(unittest.TestCase):
    OTHERS = ["Jordan", "Eric"] + supporting_names({"supporting_cast": SUPPORTING})

    def repair(self, *segments):
        return repair_segments(list(segments), "Alex", self.OTHERS)

    def test_tagged_line_is_dropped(self):
        for text, kept in (
            ('"Again!" Coach shouts. "Fine," Alex mutters.', '"Fine," Alex mutters.'),
            ('"You two, stop," Priya says. "Make me."', '"Make me."'),
            ('"Laps," Coach Elena Reyes says. "Ugh."', '"Ugh."'),
            ('Priya says, "Leave it." "No."', '"No."'),
        ):
            with self.subTest(text=text):
                segments, report = self.repair(d(text))
                self.assertEqual(segments, [d(kept)])
                self.assertEqual(len(report["removed"]), 1)

    def test_voice_mode_drops_a_pronoun_line_for_someone_else(self):
        voice, others = ["Priya Shah", "Priya"], ["Sam Ortiz", "Sam", "Alex", "Eric"]
        # The live case: Sam walks in and "he says" a line while voicing Priya.
        segments = [
            n("The door swings open, revealing Sam Ortiz holding a clipboard."),
            d('"Coach wants that logged," he says, eyes on Eric. "Not now," Priya says.'),
        ]
        result, removed = keep_voice(segments, voice, others)
        self.assertEqual(result, [segments[0], d('"Not now," Priya says.')])
        self.assertEqual(len(removed), 1)

    def test_voice_mode_checks_the_pronoun_fits(self):
        # The live case: Jess (a walk-on) answers after narration about Eric.
        voice, others = ["Jess Alvarez", "Jess"], ["Eric", "Sam"]
        pronouns = {"Eric": "he/him", "Sam": "he/him", "Jess Alvarez": "she/her"}
        segments = [
            n("The lights hum over the turf where Eric waits with his tablet."),
            d('"Not exactly normal, but ask Jess Alvarez," she says.'),
        ]
        self.assertEqual(keep_voice(segments, voice, others, pronouns), (segments, []))
        # "he says" after Eric could be Eric: still dropped.
        segments[1] = d('"Log it," he says.')
        self.assertEqual(len(keep_voice(segments, voice, others, pronouns)[1]), 1)

    def test_voice_mode_keeps_the_voiced_persons_pronoun_lines(self):
        voice, others = ["Priya Shah", "Priya"], ["Sam", "Alex", "Eric"]
        for segments in (
            [n("Priya turns to Eric."), d('"Fine," she says.')],
            [d('"Fine," Priya says, looking at Eric. "Go," she adds.')],
            [n("The whistle goes."), d('"Fine," she says.')],       # nobody named: keep
            [d('"Fine."')],
        ):
            with self.subTest(segments=segments):
                self.assertEqual(keep_voice(segments, voice, others), (segments, []))

    def test_the_voice_given_to_someone_else(self):
        # Error 50 (live, Dec 8): speaking for Owen Patel, the narrator gave
        # his line to Sam Ortiz. Never named, Owen gets his line back.
        voice, side = ["Owen Patel", "Owen"], ["Sam Ortiz", "Sam", "Priya Shah", "Priya", "Owen Patel", "Owen"]
        segments = [n("Sam Ortiz's voice cuts through the hum of the training room."),
                    d('"Eric, I need the heat maps by six."')]
        result, renamed, removed = name_the_voice(segments, voice, side)
        self.assertEqual(result, [n("Owen Patel's voice cuts through the hum of the training room."), segments[1]])
        self.assertEqual((renamed, removed), (1, []))
        result, renamed, _ = name_the_voice([d('Sam calls from the door: "Heat maps, Eric."')], voice, side)
        self.assertEqual((result, renamed), ([d('Owen calls from the door: "Heat maps, Eric."')], 1))
        # Owen is in the reply: Sam's line is someone else's, and goes.
        segments = [n("Owen looks up from the tablet. Sam's voice carries from the office."),
                    d('"Heat maps by six."'), d('"On it," Owen says.')]
        result, renamed, removed = name_the_voice(segments, voice, side)
        self.assertEqual(result, [segments[0], segments[2]])
        self.assertEqual((renamed, removed), (0, ['"Heat maps by six."']))
        # A mention that gives nobody a line stays.
        segments = [n("Sam Ortiz left the clipboard on the table."), d('"He wants heat maps."')]
        self.assertEqual(name_the_voice(segments, voice, side), (segments, 0, []))

    def test_mentions_and_background_narration_stay(self):
        segments, report = self.repair(n("Coach blows the whistle."), d('"Coach will kill us," Alex says.'))
        self.assertEqual(segments, [n("Coach blows the whistle."), d('"Coach will kill us," Alex says.')])
        self.assertEqual(report["removed"], [])


class EngineTests(EngineTestCase):
    STORY_SETTINGS = {"supporting_cast": SUPPORTING}

    def setUp(self):
        super().setUp()
        self.replies = []
        patch = mock.patch.object(conversation_module, "generate_response", self.character)
        patch.start()
        self.addCleanup(patch.stop)

    def character(self, system_prompt, prompt, *, think=False, num_predict=0):
        self.system_prompts.append(system_prompt)
        return self.replies.pop(0)

    system_prompts = None

    def test_reply_loses_the_coachs_line(self):
        self.system_prompts = []
        self.replies = ['*Alex jogs over.* "Run it again," Coach shouts. "Yes, Coach."']
        # The user brings Coach up (error 77: otherwise she isn't part of the scene).
        self.say("Alex, Priya's vice-captain and she'd back me up. Coach is watching.", "Alex")
        self.assertEqual(self.conv.history[-1]["segments"], [n("Alex jogs over."), d('"Yes, Coach."')])
        cleanup = [event for event in self.events if event["type"] == "cleanup"]
        self.assertIn("Coach shouts", cleanup[0]["removed"][0])
        self.assertIn("Never write dialogue for the supporting cast", self.system_prompts[0])


PRIYA = {"next_speaker": "Narrator", "voice": "priya"}


class VoicedTurnTests(EngineTests):
    """The narrator speaks for a side character someone talks to."""

    def setUp(self):
        super().setUp()
        self.system_prompts = []
        self.prompts = []

    def character(self, system_prompt, prompt, *, think=False, num_predict=0):
        self.prompts.append(prompt)
        return super().character(system_prompt, prompt)

    def test_narrator_beat_cannot_move_main_characters(self):
        # Seen live: Priya's beat had Bonnie "storm off toward the locker
        # room", which emptied the scene for every /continue after it.
        self.models.scene_updates = {
            "storms off": [{"character": "Alex", "location": "Locker Room", "participation": "available"}],
        }
        self.replies = ['*Alex storms off toward the locker room.* "Not my fight," Priya says.']
        self.say("Priya, back me up.", PRIYA)
        self.assertIsNone(self.conv.scene_manager.location_of("Alex"))
        self.assertIn("Never have Alex, Jordan and Taylor leave", self.system_prompts[0])

    def test_narrator_answers_for_priya(self):
        self.replies = [
            '*Priya looks up from her clipboard.* "Not my fight," Priya says. "She\'s right," Alex says.',
            '*Alex shrugs.* "Fair enough."',
        ]
        self.say("Priya, you're vice-captain. Back me up.", PRIYA, "Alex")
        narrator, alex = self.conv.history[-2:]
        self.assertEqual(narrator["speaker"], "Narrator")
        self.assertEqual(narrator["segments"], [
            {"type": "narration", "text": "Priya looks up from her clipboard.", "voice": "Priya Shah"},
            {"type": "dialogue", "text": '"Not my fight," Priya says.', "voice": "Priya Shah"},
        ])
        self.assertEqual(alex["speaker"], "Alex")
        # The narrator was told whom it speaks for; the router saw only Priya.
        self.assertIn("THIS TURN YOU ALSO SPEAK FOR PRIYA SHAH", self.system_prompts[0])
        self.assertIn("Write Narrator's next turn. Speak for Priya Shah only", self.prompts[0])
        self.assertIn("SUPPORTING CAST WHO MAY ANSWER", self.models.router_prompts[0])
        self.assertNotIn("- Coach Elena Reyes", self.models.router_prompts[0].split("WHO MAY ANSWER")[1])
        # Alex's prompt shows whose words they were.
        self.assertIn("Narrator (speaking for Priya Shah):", self.prompts[1])
        message_events = [event for event in self.events if event["type"] == "message"]
        self.assertEqual(message_events[0]["voice"], "Priya Shah")
        # Saved with the voice, so a reopened story keeps it.
        self.assertEqual(self.open().history[-2]["segments"][1]["voice"], "Priya Shah")

    def test_router_hears_that_a_side_character_spoke(self):
        self.replies = ['"Not my fight," Priya says.']
        self.say("Priya, back me up.", PRIYA)
        self.assertNotIn("A SIDE CHARACTER JUST SPOKE", self.models.router_prompts[0])
        # The next reading (one per batch) is told she just spoke.
        self.replies = ['"Fine."']
        self.models.route_queue = ["Alex"]
        self.conv.continue_conversation()
        self.assertIn("A SIDE CHARACTER JUST SPOKE: Priya Shah", self.models.router_prompts[1])

    def test_works_with_narration_beats_off(self):
        self.assertFalse(self.conv.narrator_enabled)
        self.replies = ['"Laps. Now," Coach says.']
        self.say("Coach, what's next?", {"next_speaker": "Narrator", "voice": "Coach"})
        self.assertEqual(self.conv.history[-1]["segments"][0]["voice"], "Coach Elena Reyes")

    def test_no_voices_unless_named(self):
        self.replies = ['"Sure."']
        self.say("Morning, everyone.", "Alex")
        self.assertNotIn("SUPPORTING CAST WHO MAY ANSWER", self.models.router_prompts[0])
        self.assertEqual(self.conv._voices(), [])

    def test_one_question_one_answer(self):
        self.replies = ['"Not my fight," Priya says.']
        self.say("Priya, back me up.", PRIYA)
        self.assertEqual(self.conv._voices(), [])
        # Named again after answering: may answer again. (With thinking off,
        # a character's question to her doesn't bring her in by itself.)
        self.replies = ['"Priya, seriously?" Alex says.']
        self.models.route_queue = ["Alex"]
        self.conv.continue_conversation()
        self.assertEqual(self.conv.history[-1]["speaker"], "Alex")
        self.assertEqual([p["name"] for p in self.conv._voices()], ["Priya Shah"])

    def test_undo_removes_the_voiced_turn(self):
        self.replies = ['"Not my fight," Priya says.']
        self.say("Priya, back me up.", PRIYA)
        self.conv.undo_last_turn()
        self.assertEqual(self.rows(), [])


class RouterVoiceTests(unittest.TestCase):
    """The router's reading names who was spoken to; Python checks a side
    character was actually named before the narrator speaks for them."""

    def decide(self, reading, narrator=False, voices=SUPPORTING[1:], message="", used=()):
        from turn_router import TurnRouter

        with mock.patch("turn_router.generate_router_response", lambda s, p: json.dumps(reading)):
            return TurnRouter([{"name": "Alex"}]).decide_next_speaker(
                transcript="", user_character_name="Eric", used_this_batch=list(used),
                eligible_names=["Alex"], narrator_available=narrator, voices=voices,
                latest_user_message=message,
            )

    def test_voice_by_alias(self):
        result = self.decide({"addressed": ["PRIYA"]}, message="What do you think, priya?")
        self.assertEqual((result["next_speaker"], result["voice"]), ("Narrator", "Priya Shah"))

    def test_voice_not_offered_is_ignored(self):
        result = self.decide({"addressed": ["Dana"], "concerned": ["Alex"]}, message="Dana, hi.")
        self.assertEqual(result["next_speaker"], "Alex")

    def test_plain_narration_when_on(self):
        result = self.decide({"concerned": ["Narrator"]}, narrator=True, message="*Eric waits.*")
        self.assertEqual(result["next_speaker"], "Narrator")
        self.assertNotIn("voice", result)
        result = self.decide({"concerned": ["Narrator", "Alex"]}, message="*Eric waits.*")
        self.assertEqual(result["next_speaker"], "Alex")     # narration beats are off

    def test_no_voices_after_the_narrator_spoke(self):
        result = self.decide({"addressed": ["Priya"]}, voices=SUPPORTING, message="Priya?",
                             used=["Narrator"])
        self.assertEqual(result["next_speaker"], "END")


if __name__ == "__main__":
    unittest.main()
