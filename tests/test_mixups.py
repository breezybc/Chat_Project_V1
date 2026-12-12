"""Offline tests for whose fact is whose (secret_guard.find_mixups, error 10):
a character who takes someone else's private fact as their own, or narrates
one they don't know, gets one regeneration, then the sentences are cut."""

import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

import conversation as conversation_module  # noqa: E402
from secret_guard import find_mixups  # noqa: E402
from test_persistence import EngineTestCase  # noqa: E402

ANKLE = {"text": "Bonnie's right ankle is a little sore.", "known_by": ["Bonnie"],
         "keys": ["ankle", "limping", "favoring"]}
PEOPLE = {
    "Bonnie": {"name": "Bonnie", "pronouns": "she/her"},
    "Maddie": {"name": "Maddie", "pronouns": "she/her"},
    "Malik": {"name": "Malik", "pronouns": "he/him"},
    "Eric": {"name": "Eric", "pronouns": "he/him"},
}


def n(text):
    return {"type": "narration", "text": text}


def d(text):
    return {"type": "dialogue", "text": text}


def kinds(segments, speaker="Maddie", **kwargs):
    return [kind for _, _, _, kind in find_mixups(segments, speaker, [ANKLE], PEOPLE, **kwargs)]


class FindMixupsTests(unittest.TestCase):
    def test_someone_elses_fact_as_my_own(self):
        # Seen live: Maddie, Dec 6 and Dec 8.
        self.assertEqual(kinds([d('"That was less exciting than my ankles."')]), ["own"])
        self.assertEqual(kinds([d('"I\'m done hiding my ankles."')]), ["own"])
        self.assertEqual(kinds([n("Maddie kneels, wrapping her own ankle.")]), ["own"])
        self.assertEqual(kinds([n("Maddie rubs her ankle and grimaces.")]), ["own"])
        self.assertEqual(kinds([n("Malik rubs his ankle.")], "Malik"), ["own"])

    def test_narrating_what_only_the_owner_knows(self):
        # dec9b: Maddie doesn't know.
        line = "She plants her foot, ignoring the way Bonnie's ankle screams."
        self.assertEqual(kinds([n(line)]), ["unknown"])
        self.assertEqual(kinds([n("Bonnie lands. Her ankle buckles.")]), ["unknown"])
        # Error 10's known miss (Dec 10): the owner doing it, with no possessive.
        self.assertEqual(kinds([n("He watches Bonnie favoring her right side.")], "Malik"), ["unknown"])
        self.assertEqual(kinds([n("Maddie notices Bonnie limping toward the bench.")]), ["unknown"])
        self.assertEqual(kinds([n("Maddie watches Bonnie favoring her right side.")], "Bonnie"), [])
        self.assertEqual(kinds([n("Bonnie favoring her right side, Maddie notes.")],
                               memories=[{"text": "Bonnie told Maddie about her ankle.",
                                          "knowers": ["Bonnie", "Maddie"]}]), [])

    def test_the_owner_and_those_in_on_it_are_fine(self):
        self.assertEqual(kinds([n("Bonnie's ankle aches."), d('"My ankle is fine."')], "Bonnie"), [])
        memories = [{"text": "Bonnie told Maddie about her ankle.", "knowers": ["Bonnie", "Maddie"]}]
        self.assertEqual(kinds([n("Maddie glances at Bonnie's ankle.")], memories=memories), [])

    def test_their_own_condition_or_someone_asking_them(self):
        self.assertEqual(kinds([d('"My ankle is fine."')], own_conditions=["ankle"]), [])
        asked = [("Eric", [{"type": "dialogue", "text": "Maddie, how's your ankle?", "user": True}])]
        self.assertEqual(kinds([d('"My ankle is fine."')], earlier=asked), [])

    def test_other_peoples_bodies_and_posture_pass(self):
        self.assertEqual(kinds([n("She glances at the tape on Maddie's ankle.")], "Malik"), [])
        self.assertEqual(kinds([n("Maddie leans back, crossing her ankles.")]), [])
        self.assertEqual(kinds([n("Malik grabs Maddie's arm. His ankle rolls.")], "Maddie"), [])
        # Dialogue aimed at Bonnie is the secret guard's (find_leaks), not this.
        self.assertEqual(kinds([d('"Careful on that ankle."')]), [])

    def test_a_knock_of_their_own_is_their_own_injury(self):
        """Dec 10 replay: a fresh knock to the speaker isn't Bonnie's fact."""
        self.assertEqual(kinds([n("Maddie rolls her ankle on the landing and winces.")]), [])
        self.assertEqual(kinds([d('"I just twisted my ankle, give me a second."')]), [])
        # Taking over the fact itself still counts.
        self.assertEqual(kinds([n("Maddie sits on the bench, wrapping her own ankle.")]), ["own"])
        self.assertEqual(kinds([d('"I\'m done hiding my ankles."')]), ["own"])


class MixupEngineTests(EngineTestCase):
    """Alex's knee is Alex's; Jordan doesn't know about it."""

    STORY_SETTINGS = {"plot": {"fixed_facts": [
        {"text": "Alex's left knee is a little sore.", "known_by": ["Alex"], "keys": ["knee"], "minor": True},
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

    def mixups(self):
        return [event for event in self.events if event["type"] == "mixup"]

    def test_a_mixup_is_regenerated(self):
        self.jordan_replies = [
            '*Jordan rubs his own knee.* "Long day."',
            '*Jordan rolls his shoulders.* "Long day."',
        ]
        self.say("Morning, everyone.", "Jordan")
        self.assertEqual(self.conv.history[-1]["segments"][0]["text"], "Jordan rolls his shoulders.")
        self.assertIn("mixed up whose fact is whose", self.prompts[-1])
        self.assertIn("that is Alex's, not Jordan's", self.prompts[-1])
        self.assertEqual([e["action"] for e in self.mixups()], ["retried"])

    def test_it_is_cut_when_the_retry_mixes_it_up_too(self):
        self.jordan_replies = [
            '"My knee is killing me."',
            '"Nice shoes. My knee is killing me."',
        ]
        self.say("Morning, everyone.", "Jordan")
        self.assertEqual(self.conv.history[-1]["segments"], [{"type": "dialogue", "text": '"Nice shoes."'}])
        self.assertEqual([e["action"] for e in self.mixups()], ["retried", "removed"])


if __name__ == "__main__":
    unittest.main()
