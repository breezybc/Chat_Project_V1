"""Offline tests for intimate scenes (intimacy.py): Python decides what an
intimate moment may show, from the story's setting, the cast's ages, who is
in the scene and refusals on record. Also the narration guard
(secret_guard.find_narrated_leaks), which keeps the narrator from explaining
a private fact to the player."""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

import conversation as conversation_module  # noqa: E402
import intimacy  # noqa: E402
from secret_guard import find_narrated_leaks  # noqa: E402
from story_pack import StoryPackError, load_pack  # noqa: E402
from test_pack_loader import PackCopyTestCase  # noqa: E402
from test_persistence import EngineTestCase  # noqa: E402
from test_voice_and_echo import said  # noqa: E402

AGES = {"Alex": 24, "Eric": 22, "Jordan": 25, "Kid": 16, "Nobody": None}


def decision(summary, **levels):
    return {"status": "open", "summary": summary,
            "positions": {name: {"level": level} for name, level in levels.items()}}


class DecideTests(unittest.TestCase):
    def decide(self, people, setting="explicit", decisions=()):
        return intimacy.decide({"intimacy": setting}, people, AGES, decisions)

    def test_two_adults_alone_get_the_story_setting(self):
        self.assertEqual(self.decide(["Alex", "Eric"]), (intimacy.EXPLICIT, ""))
        self.assertEqual(self.decide(["Alex", "Eric"], "fade"), (intimacy.FADE, ""))

    def test_default_setting_is_fade(self):
        self.assertEqual(intimacy.decide({}, ["Alex", "Eric"], AGES)[0], intimacy.FADE)
        self.assertEqual(intimacy.decide({"intimacy": "nonsense"}, ["Alex", "Eric"], AGES)[0], intimacy.FADE)

    def test_off_closes_it(self):
        self.assertEqual(self.decide(["Alex", "Eric"], "off")[0], intimacy.CLOSED)

    def test_a_missing_age_closes_it(self):
        mode, why = self.decide(["Alex", "Nobody"])
        self.assertEqual(mode, intimacy.CLOSED)
        self.assertIn("Nobody", why)
        self.assertEqual(self.decide(["Alex", "Stranger"])[0], intimacy.CLOSED)

    def test_anyone_under_18_closes_it_whatever_else_holds(self):
        mode, why = self.decide(["Alex", "Kid"])
        self.assertEqual(mode, intimacy.CLOSED)
        self.assertIn("under 18", why)

    def test_a_third_person_closes_it(self):
        mode, why = self.decide(["Alex", "Eric", "Jordan"])
        self.assertEqual((mode, why), (intimacy.CLOSED, "other people are here"))

    def test_alone_closes_it(self):
        self.assertEqual(self.decide(["Alex"])[0], intimacy.CLOSED)

    def test_a_refusal_on_record_closes_it(self):
        refused = [decision("Eric suggests Alex stays the night.", Alex=2)]
        mode, why = self.decide(["Alex", "Eric"], decisions=refused)
        self.assertEqual(mode, intimacy.CLOSED)
        self.assertIn("Alex", why)

    def test_agreement_or_an_unrelated_refusal_does_not(self):
        agreed = [decision("Eric suggests Alex stays the night.", Alex=0)]
        other = [decision("Eric suggests skipping practice.", Alex=2)]
        for decisions in (agreed, other):
            self.assertEqual(self.decide(["Alex", "Eric"], decisions=decisions)[0], intimacy.EXPLICIT)


class SectionTests(unittest.TestCase):
    def test_explicit_asks_for_plain_words(self):
        text = intimacy.section(intimacy.EXPLICIT, "Alex", ["Alex", "Eric"], "Eric", ages=AGES)
        self.assertTrue(text.startswith("INTIMATE SCENE (this turn):"))
        self.assertIn("Alex (24) and Eric (22) are consenting adults", text)
        self.assertIn("plain, direct words", text)
        self.assertIn("Don't interrupt the moment", text)
        self.assertIn("Keep Alex in character", text)
        self.assertIn("Eric's responses are their own", text)

    def test_thinking_asks_for_detail(self):
        plain = intimacy.section(intimacy.EXPLICIT, "Alex", ["Alex", "Eric"], "Eric", ages=AGES)
        self.assertNotIn("Stay close to Alex", plain)
        for mode in (intimacy.EXPLICIT, intimacy.FADE):
            text = intimacy.section(mode, "Alex", ["Alex", "Eric"], "Eric", ages=AGES, detailed=True)
            self.assertIn("Stay close to Alex", text)
            self.assertIn("a feeling Alex wouldn't say out loud", text)
            self.assertIn("consenting adults", text)
            self.assertIn("Write only Alex's own actions", text)
            self.assertEqual("before the cut" in text, mode == intimacy.FADE)
        closed = intimacy.section(intimacy.CLOSED, "Alex", ["Alex", "Eric"], "Eric", detailed=True)
        self.assertNotIn("Stay close", closed)

    def test_the_length_block_asks_for_about_200_words(self):
        from length_profiles import build_profile
        from prompts import build_length_block
        text = build_length_block(build_profile("medium", "intimate", detailed=True))
        self.assertIn("about 200 words, between 170 and 230", text)
        self.assertNotIn("about 200", build_length_block(build_profile("medium", "intimate")))

    def test_fade_cuts_away(self):
        text = intimacy.section(intimacy.FADE, "Alex", ["Alex", "Eric"], "Eric", ages=AGES)
        self.assertIn("fades intimate scenes to black", text)
        self.assertNotIn("plain, direct words", text)

    def test_closed_says_why(self):
        text = intimacy.section(intimacy.CLOSED, "Alex", ["Alex", "Eric", "Jordan"], "Eric",
                                reason="other people are here")
        self.assertIn("Nothing sexual happens", text)
        self.assertIn("(Why: other people are here.)", text)
        self.assertNotIn("consenting adults", text)

    def test_narrator_leaves_the_user_to_the_player(self):
        text = intimacy.section(intimacy.EXPLICIT, "Narrator", ["Alex", "Eric"], "Eric", narrator=True, ages=AGES)
        self.assertIn("left to Eric's player", text)
        offscreen = intimacy.section(intimacy.EXPLICIT, "Narrator", ["Alex", "Jordan"], "Eric",
                                     narrator=True, ages=AGES)
        self.assertIn("Describe both of them", offscreen)


KEYS = ["ankle", "limp"]
ANKLE = {"text": "Bonnie's right ankle is injured and she hides it from Coach.",
         "known_by": ["Bonnie"], "keys": KEYS}
NAMES = ["Bonnie", "Maddie", "Eric", "Coach"]


class NarratedLeakTests(unittest.TestCase):
    def leaks(self, text, earlier=(), memories=()):
        return find_narrated_leaks(said(("n", text)), [ANKLE], "Eric", earlier, memories, names=NAMES)

    def test_an_outward_sign_is_fine(self):
        self.assertEqual(self.leaks("Bonnie favors her ankle on the stairs."), [])

    def test_explaining_the_secret_is_caught(self):
        for text in ("Bonnie hides the ankle from everyone.",
                     "Her ankle is injured, though nobody knows.",
                     "The ankle is injured worse than she lets on."):
            found = self.leaks(text)
            self.assertEqual(len(found), 1, text)
            self.assertEqual(found[0][1:], (ANKLE["text"], ["Eric"]))

    def test_a_name_is_not_a_telling_word(self):
        # "Bonnie" is in the fact's text, but naming her says nothing new.
        self.assertEqual(self.leaks("Bonnie rolls her ankle once, testing it."), [])

    def test_the_reader_in_on_it_is_fine(self):
        memories = [{"text": "Bonnie told Eric her ankle is injured.", "knowers": ["Bonnie", "Eric"]}]
        self.assertEqual(self.leaks("Bonnie hides the ankle from everyone.", memories=memories), [])

    def test_once_said_out_loud_it_is_out(self):
        earlier = [("Bonnie", said(("d", '"My ankle\'s wrecked, okay?"')), None)]
        self.assertEqual(self.leaks("Bonnie hides the ankle from everyone.", earlier=earlier), [])

    def test_dialogue_is_left_to_the_other_guard(self):
        line = said(("d", '"I hide my ankle from Coach."'))
        self.assertEqual(find_narrated_leaks(line, [ANKLE], "Eric", names=NAMES), [])


class PackFieldTests(PackCopyTestCase):
    def test_age_and_intimacy_load(self):
        self.edit_json("characters/bonnie.json", lambda card: card.update(age=19))
        self.edit_json("story.json", lambda story: story.update(intimacy="Explicit"))
        pack = load_pack(self.pack)
        self.assertEqual(pack["settings"]["intimacy"], "explicit")
        bonnie = next(c for c in pack["characters"] if c["name"] == "Bonnie")
        self.assertEqual(bonnie["age"], 19)
        self.assertEqual(pack["warnings"], [])

    def test_defaults(self):
        self.edit_json("story.json", lambda story: story.pop("intimacy", None))
        pack = load_pack(self.pack)
        self.assertEqual(pack["settings"]["intimacy"], "fade")

    def test_bad_values_are_errors(self):
        for age in ("21", 0, 21.5, 250, True):
            self.edit_json("characters/bonnie.json", lambda card: card.update(age=age))
            with self.assertRaises(StoryPackError, msg=repr(age)):
                load_pack(self.pack)
        self.edit_json("characters/bonnie.json", lambda card: card.pop("age"))
        self.edit_json("story.json", lambda story: story.update(intimacy="sometimes"))
        with self.assertRaises(StoryPackError):
            load_pack(self.pack)

    def test_pitch_rivals_is_explicit_with_adult_ages(self):
        pack = load_pack(Path(__file__).resolve().parents[1] / "stories" / "pitch_rivals")
        self.assertEqual(pack["settings"]["intimacy"], "explicit")
        for person in [*pack["characters"], pack["user_character"]]:
            self.assertGreaterEqual(person["age"], 18, person["name"])


AGED_CAST = [
    {"name": "Alex", "personality": "Outgoing.", "age": 24},
    {"name": "Jordan", "personality": "Skeptical.", "age": 25},
    {"name": "Taylor", "personality": "Empathetic.", "age": 23},
]
AGED_USER = {"name": "Eric", "description": "A graduate.", "personality": "Curious.", "age": 22}
BEDROOM = "*I follow Alex into the bedroom.*"
INTIMATE = {"next_speaker": "Alex", "focus": "intimate"}


class IntimacyEngineTests(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.sync()
        self.models.scene_updates["bedroom"] = [
            {"character": "Eric", "location": "Bedroom"}, {"character": "Alex", "location": "Bedroom"},
        ]

    def sync(self, cast=AGED_CAST, user=AGED_USER, setting="explicit"):
        self.store.sync_story("Test Story", cast, user, settings={"intimacy": setting})
        # A playthrough copies the cards when it starts (Dec 11): a new one.
        self.thread_id = self.store.create_thread(self.story_id)
        self.conv = self.open()
        # Jordan and Taylor are out in the kitchen.
        for name in ("Jordan", "Taylor"):
            self.conv.scene_manager.state["characters"][name]["location"] = "Kitchen"

    def intimacy_events(self):
        return [event for event in self.events if event["type"] == "intimacy"]

    def last_prompt(self):
        return self.models.turn_prompts[-1][1]

    def test_two_adults_alone_get_an_explicit_turn(self):
        self.say(BEDROOM, INTIMATE)
        prompt = self.last_prompt()
        self.assertIn("INTIMATE SCENE (this turn):", prompt)
        self.assertIn("plain, direct words", prompt)
        # The section sits right before the instruction to write the turn.
        self.assertLess(prompt.index("INTIMATE SCENE"), prompt.index("Write Alex's next turn"))
        self.assertEqual(self.models.turn_prompts[-1][2], 260)        # BRIEF INTIMATE
        event = self.intimacy_events()[0]
        self.assertEqual((event["mode"], sorted(event["people"])), ("explicit", ["Alex", "Eric"]))

    def test_thinking_on_is_the_detailed_turn_written_straight_out(self):
        seen = []

        def character(system_prompt, prompt, *, think=False, num_predict=0, model=None):
            seen.append((think, num_predict, "Write about 200 words" in prompt))
            return '*Alex pulls Eric closer.* "C\'mere."'

        with mock.patch.object(conversation_module, "generate_response", character):
            self.conv.set_thinking(True)
            self.say(BEDROOM, INTIMATE)
            self.assertEqual(seen[0], (False, 700, True))
            # Any other turn still thinks, at its ordinary length.
            seen.clear()
            self.say("*We stop and talk.*", "Alex")
            self.assertEqual((seen[0][0], seen[0][2]), (True, False))

    def test_fade_setting(self):
        self.sync(setting="fade")
        self.say(BEDROOM, INTIMATE)
        self.assertIn("fades intimate scenes to black", self.last_prompt())

    def test_a_crowd_keeps_it_closed_at_ordinary_length(self):
        self.models.scene_updates["party"] = [
            {"character": name, "location": "Kitchen"} for name in ("Eric", "Alex")]
        self.say("*I kiss Alex in the middle of the party.*", INTIMATE)
        prompt = self.last_prompt()
        self.assertIn("Nothing sexual happens", prompt)
        self.assertNotIn("plain, direct words", prompt)
        self.assertNotEqual(self.models.turn_prompts[-1][2], 260)
        self.assertEqual(self.intimacy_events()[0]["mode"], "closed")

    def test_cards_without_ages_keep_it_closed(self):
        self.sync(cast=[{k: v for k, v in c.items() if k != "age"} for c in AGED_CAST])
        self.say(BEDROOM, INTIMATE)
        self.assertIn("Nothing sexual happens", self.last_prompt())
        self.assertIn("no adult age", self.intimacy_events()[0]["reason"])

    def test_other_moments_get_no_section(self):
        self.say(BEDROOM, "Alex")
        self.assertNotIn("INTIMATE SCENE", self.last_prompt())
        self.assertEqual(self.intimacy_events(), [])

    def test_a_second_model_writes_explicit_turns_when_set(self):
        models = []

        def character(system_prompt, prompt, *, think=False, num_predict=0, model=None):
            models.append(model)
            return '*Alex pulls Eric closer.* "C\'mere."'

        with mock.patch.object(conversation_module.llm_client, "INTIMATE_MODEL", "story-explicit"), \
                mock.patch.object(conversation_module, "generate_response", character):
            self.say(BEDROOM, INTIMATE)
            self.say("*We stop and talk.*", "Alex")
        # The repeated line is regenerated, also on the ordinary model.
        self.assertEqual(models[0], "story-explicit")
        self.assertEqual(set(models[1:]), {None})


class NarrationGuardEngineTests(EngineTestCase):
    STORY_SETTINGS = {"plot": {"fixed_facts": [
        {"text": "Alex failed the fitness test and hides it from Coach.", "known_by": ["Alex"],
         "keys": ["fitness test"]},
    ]}}

    def setUp(self):
        super().setUp()
        self.conv.set_narrator(True)
        self.narration = []
        self.prompts = []
        patch = mock.patch.object(conversation_module, "generate_response", self.character)
        patch.start()
        self.addCleanup(patch.stop)

    def character(self, system_prompt, prompt, *, think=False, num_predict=0):
        self.prompts.append(prompt)
        if "Write Narrator's next turn" in prompt:
            return self.narration.pop(0)
        return '"Morning."'

    def test_narration_that_explains_a_secret_is_regenerated(self):
        self.narration = ["Alex stretches. Alex failed the fitness test and hides it well.",
                          "Alex stretches, slower than usual."]
        self.say("Morning, everyone.", "Narrator")
        self.assertEqual(self.conv.history[-1]["segments"],
                         [{"type": "narration", "text": "Alex stretches, slower than usual."}])
        self.assertIn("private", self.prompts[-1])
        secret = [e for e in self.events if e["type"] == "secret"]
        self.assertEqual([e["action"] for e in secret], ["retried"])

    def test_it_is_cut_when_the_retry_explains_it_too(self):
        self.narration = ["Alex failed the fitness test and hides it.",
                          "Alex stretches. The fitness test went badly, and Alex hides it."]
        self.say("Morning, everyone.", "Narrator")
        self.assertEqual(self.conv.history[-1]["segments"],
                         [{"type": "narration", "text": "Alex stretches."}])

    def test_an_outward_sign_passes(self):
        self.narration = ["Alex flinches when someone mentions the fitness test."]
        self.say("Morning, everyone.", "Narrator")
        self.assertEqual([e for e in self.events if e["type"] == "secret"], [])


if __name__ == "__main__":
    unittest.main()
