"""Offline tests for the secret guard (secret_guard.py): a character who
says a private fact out loud in front of people who don't know it gets one
regeneration, then the sentences are cut."""

import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

import conversation as conversation_module  # noqa: E402
from secret_guard import aware, find_leaks, mentions  # noqa: E402
from story_pack import StoryPackError, _load_fixed_facts  # noqa: E402
from test_persistence import EngineTestCase  # noqa: E402
from test_voice_and_echo import said  # noqa: E402

KEYS = ["ankle", "limp", "favoring"]
ANKLE = {"text": "Bonnie's right ankle is hurt.", "known_by": ["Bonnie"], "keys": KEYS}
NOTICED = {"text": "Maddie has noticed Bonnie favoring her ankle.", "known_by": ["Maddie"], "keys": KEYS}
PUBLIC = {"text": "Coach decides the invite.", "known_by": [], "keys": []}
FACTS = [PUBLIC, ANKLE, NOTICED]
SLIP = said(("n", "Maddie smirks."), ("d", '"Careful on that ankle, Captain. Nice pass though."'))


class MentionTests(unittest.TestCase):
    def test_whole_words_and_their_endings(self):
        self.assertTrue(mentions("She's limping again.", ["limp"]))
        self.assertTrue(mentions("Both ANKLES taped.", ["ankle"]))
        self.assertFalse(mentions("A blimp over the stadium.", ["limp"]))

    def test_multiword_key(self):
        self.assertTrue(mentions("He met an NFL  agent.", ["NFL agent"]))


class AwareTests(unittest.TestCase):
    def test_knower_of_a_fact_with_the_same_keys(self):
        # Bonnie knows her own ankle, so she's aware of what Maddie noticed.
        self.assertTrue(aware("Bonnie", NOTICED, FACTS))
        self.assertFalse(aware("Eric", NOTICED, FACTS))

    def test_a_memory_that_mentions_a_key(self):
        memories = [{"text": "Bonnie admitted her ankle hurts.", "knowers": ["Bonnie", "Eric"]}]
        self.assertTrue(aware("Eric", NOTICED, FACTS, memories))
        self.assertFalse(aware("Malik", NOTICED, FACTS, memories))


class FindLeaksTests(unittest.TestCase):
    def test_the_owners_plural_is_a_figure_of_speech(self):
        # dec10a: Bonnie, twice.
        for line in ('"My ankles are glued to the turf."', '"Trip me over my own ankles, why not."'):
            with self.subTest(line=line):
                self.assertEqual(find_leaks(said(("d", line)), "Bonnie", FACTS, ["Bonnie", "Eric"]), [])
        self.assertEqual(len(find_leaks(said(("d", '"My ankle hurts."')), "Bonnie", FACTS, ["Bonnie", "Eric"])), 1)
        # live, dec10f: the plural with what's done for it is the secret.
        line = '"Someone finally noticed my ankles are not the only thing I am taping today."'
        self.assertEqual(len(find_leaks(said(("d", line)), "Bonnie", FACTS, ["Bonnie", "Eric"])), 1)

    def test_the_owner_saying_your_means_the_listener(self):
        # dec10c: Bonnie to Maddie, regenerated as a slip.
        line = '"Don’t waste my time being polite while we’re trying to break your ankles."'
        self.assertEqual(find_leaks(said(("d", line)), "Bonnie", FACTS, ["Bonnie", "Malik", "Eric"]), [])
        self.assertEqual(len(find_leaks(said(("d", '"Your ankle? Mine is fine."')), "Bonnie", FACTS,
                                        ["Bonnie", "Malik"])), 0)
        self.assertEqual(len(find_leaks(said(("d", '"Stop staring at my ankle."')), "Bonnie", FACTS,
                                        ["Bonnie", "Malik"])), 1)

    def test_slip_in_front_of_someone_who_does_not_know(self):
        leaks = find_leaks(SLIP, "Maddie", FACTS, ["Maddie", "Bonnie", "Eric"])
        self.assertEqual(len(leaks), 1)
        sentence, fact, unaware = leaks[0]
        self.assertIn("ankle", sentence)
        self.assertEqual(fact, NOTICED["text"])
        self.assertEqual(unaware, ["Eric"])

    def test_private_scene_with_only_people_who_know(self):
        self.assertEqual(find_leaks(SLIP, "Maddie", FACTS, ["Maddie", "Bonnie"]), [])

    def test_narration_is_not_checked(self):
        hint = said(("n", "Maddie glances at Bonnie's taped ankle."), ("d", '"Nice pass."'))
        self.assertEqual(find_leaks(hint, "Maddie", FACTS, ["Maddie", "Eric"]), [])

    def test_someone_not_in_on_it_is_checked_only_around_the_owner(self):
        # Bonnie isn't there: just a word.
        self.assertEqual(find_leaks(SLIP, "Malik", FACTS, ["Malik", "Eric"]), [])
        # Live: Maddie (no longer starting out in on it) to Bonnie, in front of the team.
        jab = said(("d", '"Your ankle\'s throbbing loud enough to hear across campus, Roberts."'))
        self.assertEqual(len(find_leaks(jab, "Malik", FACTS, ["Malik", "Bonnie", "Eric"])), 1)
        # Not aimed at her: their own body, or ankles in general.
        for line in ('"My ankle is fine."', '"Ankles are the worst part of preseason."'):
            self.assertEqual(find_leaks(said(("d", line)), "Malik", FACTS, ["Malik", "Bonnie", "Eric"]), [])
        # Only Bonnie hears it: nobody to give it away to.
        self.assertEqual(find_leaks(jab, "Malik", FACTS, ["Malik", "Bonnie"]), [])

    def test_talking_about_your_own_body_is_not_a_slip(self):
        own = said(("d", '"Grab my ankles, not the calf. And mind my left ankle."'))
        self.assertEqual(find_leaks(own, "Maddie", FACTS, ["Maddie", "Eric"]), [])
        mixed = said(("d", '"My ankle is fine. Unlike your ankle, Captain."'))
        self.assertEqual(len(find_leaks(mixed, "Maddie", FACTS, ["Maddie", "Eric"])), 1)

    def test_my_ankle_from_the_person_it_is_about_is_the_secret(self):
        # Seen live: Bonnie, in public: "...a press conference about my ankle."
        reply = said(("d", '"Let\'s not turn trivia into a press conference about my ankle."'))
        self.assertTrue(find_leaks(reply, "Bonnie", FACTS, ["Bonnie", "Eric"]))
        self.assertEqual(find_leaks(reply, "Bonnie", FACTS, ["Bonnie", "Maddie"]), [])

    def test_answering_when_someone_else_raised_it(self):
        earlier = [("Eric", [{"type": "dialogue", "text": "How's the ankle?", "user": True}])]
        self.assertEqual(find_leaks(SLIP, "Maddie", FACTS, ["Maddie", "Eric"], earlier), [])

    def test_raising_it_again_yourself_still_counts(self):
        earlier = [("Maddie", said(("d", '"That ankle again?"')))]
        self.assertTrue(find_leaks(SLIP, "Maddie", FACTS, ["Maddie", "Eric"], earlier))

    def test_someone_talking_about_their_own_body_does_not_let_it_out(self):
        """Live, dec8f (memory layers): Maddie's "predict my ankles breaking"
        counted as the secret out, so Bonnie's "you tell him I'm hiding a
        limp" passed in front of her."""
        earlier = [("Maddie", said(("d", "\"If you're trying to predict my ankles breaking, you can stop now.\"")))]
        reply = said(("d", "\"If you tell Coach I'm hiding a limp, I'll break that tablet.\""))
        self.assertTrue(find_leaks(reply, "Bonnie", FACTS, ["Bonnie", "Maddie", "Eric"], earlier))
        # Said about Bonnie, it is out.
        earlier = [("Maddie", said(("d", "\"You're limping again, Roberts.\"")))]
        self.assertEqual(find_leaks(reply, "Bonnie", [PUBLIC, ANKLE], ["Bonnie", "Maddie"], earlier), [])

    def test_narration_by_someone_else_does_not_let_it_out(self):
        earlier = [("Narrator", said(("n", "Bonnie favors her right ankle.")))]
        self.assertTrue(find_leaks(SLIP, "Maddie", FACTS, ["Maddie", "Eric"], earlier))


PEOPLE = {
    "Bonnie": {"name": "Bonnie", "pronouns": "she/her"}, "Maddie": {"name": "Maddie", "pronouns": "she/her"},
    "Malik": {"name": "Malik", "pronouns": "he/him"}, "Eric": {"name": "Eric", "pronouns": "he/him"},
    "Coach Elena Reyes": {"name": "Coach Elena Reyes", "pronouns": "she/her"},
    "Coach": {"name": "Coach Elena Reyes", "pronouns": "she/her"},
}
HERE = ["Malik", "Bonnie", "Eric"]


class HerAnkleTests(unittest.TestCase):
    """ROADMAP smaller check: "her ankle" about Bonnie from someone not in on
    it is a slip (run 6: Malik, "too lit for a close-up of her ankle"), and
    "her ankle" the line says is someone else's isn't (decided Dec 7)."""

    def leaks(self, line, speaker="Malik", people=PEOPLE):
        return find_leaks(said(("d", line)), speaker, FACTS, HERE, people=people)

    def test_her_ankle_about_bonnie_is_caught(self):
        for people in (None, PEOPLE):
            self.assertTrue(self.leaks('"Too lit for a close-up of her ankle."', people=people))
            self.assertTrue(self.leaks('"Bonnie looked sharp. Her ankle held up, though."', people=people))
        self.assertTrue(self.leaks('"Your ankle\'s throbbing loud enough to hear across campus, Roberts."'))

    def test_someone_elses_ankle_passes(self):
        for line in (
            '"Coach wants Maddie off her ankle for a day."',
            '"Maddie rolled it in the sprint. Coach wants her ankle iced."',
            '"Maddie\'s left ankle is swollen."',
            '"Maddie, rest that ankle tonight."',
            '"Rest that ankle tonight, Maddie."',
            '"How is his ankle holding up?"',                 # Bonnie is she/her
        ):
            self.assertEqual(self.leaks(line), [], line)

    def test_without_names_it_stays_careful(self):
        # No people given: the old rule, any pointing word with Bonnie there.
        self.assertTrue(self.leaks('"Coach wants Maddie off her ankle for a day."', people=None))

    def test_someone_in_on_it_talking_about_another_body(self):
        line = said(("d", '"Coach wants Malik off his ankle for a day."'))
        self.assertEqual(find_leaks(line, "Maddie", FACTS, ["Maddie", "Malik", "Eric"], people=PEOPLE), [])
        self.assertTrue(find_leaks(said(("d", '"Careful on that ankle, Captain."')), "Maddie", FACTS,
                                   ["Maddie", "Bonnie", "Eric"], people=PEOPLE))


class LoadKeysTests(unittest.TestCase):
    def test_keys_load_with_a_private_fact(self):
        facts = _load_fixed_facts([{"text": "Secret.", "known_by": ["Bonnie"], "keys": ["ankle"]}], "story.json")
        self.assertEqual(facts[0]["keys"], ["ankle"])

    def test_keys_need_known_by(self):
        with self.assertRaises(StoryPackError):
            _load_fixed_facts([{"text": "Public.", "keys": ["ankle"]}], "story.json")


class SecretGuardEngineTests(EngineTestCase):
    """Jordan knows Alex's secret; Eric and Taylor don't."""

    STORY_SETTINGS = {"plot": {"fixed_facts": [
        {"text": "Alex failed the fitness test.", "known_by": ["Alex"], "keys": ["fitness test"]},
        {"text": "Jordan saw Alex fail the fitness test.", "known_by": ["Jordan"], "keys": ["fitness test"]},
    ]}}

    def setUp(self):
        super().setUp()
        self.jordan_replies = []
        self.prompts = []
        patch = mock.patch.object(conversation_module, "generate_response", self.character)
        patch.start()
        self.addCleanup(patch.stop)

    def character(self, system_prompt, prompt, *, think=False, num_predict=0):
        self.prompts.append(prompt)
        name = re.search(r"Write (\w+)'s next turn", prompt).group(1)
        if name == "Jordan":
            return self.jordan_replies.pop(0)
        return '*Alex stretches.* "Big week."'

    def secret_events(self):
        return [event for event in self.events if event["type"] == "secret"]

    def test_slip_is_regenerated(self):
        self.jordan_replies = [
            '*Jordan smirks.* "Hope the fitness test went better this time."',
            '*Jordan smirks.* "Big week for some of us."',
        ]
        self.say("Morning, everyone.", "Jordan")
        self.assertEqual(self.conv.history[-1]["segments"][1]["text"], '"Big week for some of us."')
        self.assertIn("gave away something private", self.prompts[-1])
        events = self.secret_events()
        self.assertEqual([e["action"] for e in events], ["retried"])
        self.assertIn("Eric", events[0]["unaware"])

    def test_sentence_is_cut_when_the_retry_slips_too(self):
        self.jordan_replies = [
            '"Hope the fitness test went better this time."',
            '"Nice shoes. Hope the fitness test went better this time."',
        ]
        self.say("Morning, everyone.", "Jordan")
        self.assertEqual(self.conv.history[-1]["segments"], said(("d", '"Nice shoes."')))
        self.assertEqual([e["action"] for e in self.secret_events()], ["retried", "removed"])

    def test_answering_the_user_is_fine(self):
        self.jordan_replies = ['"The fitness test? Ask Alex, not me."']
        self.say("How did the fitness test go?", "Jordan")
        self.assertEqual(self.secret_events(), [])


if __name__ == "__main__":
    unittest.main()
