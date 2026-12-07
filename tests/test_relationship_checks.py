"""Offline tests for Python's check of the model's relationship events
(relationships.verify, teasing or mocking, the log, "lately"): ROADMAP task
16, step 2. The Dec 7 evening round was written without tests."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from relationships import LOG_KEPT, Relationships  # noqa: E402
from reply_cleanup import parse_segments  # noqa: E402
from test_persistence import EngineTestCase  # noqa: E402

CAST = [
    {"name": "Bonnie", "values": ["Winning"], "fears": ["Losing her starting spot to Maddie"], "relationships": {
        "Maddie": {"trust": -1, "warmth": -1, "respect": 2, "familiarity": 80, "note": "Rival."},
        "Malik": {"trust": 2, "warmth": 2, "familiarity": 60, "note": "Friend."},
    }},
    {"name": "Maddie", "relationships": {
        "Bonnie": {"trust": -1, "familiarity": 80, "note": "Rival."},
        "Malik": {"trust": 1, "warmth": 1, "familiarity": 60, "note": "Teammate."},
    }},
    {"name": "Malik", "relationships": {
        "Maddie": {"familiarity": 60}, "Bonnie": {"familiarity": 60},
    }},
]
USER = {"name": "Eric"}
FACTS = [{"text": "Bonnie's right ankle is worse than she admits.", "known_by": ["Bonnie"],
          "keys": ["ankle", "limp"]}]


def msg(speaker, text, number=0):
    """A message from `text` written as in play: *narration* and speech."""
    return {"id": number, "speaker": speaker, "segments": parse_segments(text)}


def event(actor, target, kind, quote="", matters=1, public=True, reason="", **extra):
    return {"actor": actor, "target": target, "type": kind, "matters": matters, "public": public,
            "reason": reason, "quote": quote, "ambiguous": False, "sore_spot": False, **extra}


class CheckTestCase(unittest.TestCase):
    def setUp(self):
        self.r = Relationships(CAST, USER, private_facts=FACTS)

    def verify(self, events, messages):
        return self.r.verify(events, messages)

    def one(self, kind_event, messages):
        kept, dropped = self.verify([kind_event], messages)
        self.assertEqual(dropped, [])
        self.assertEqual(len(kept), 1)
        return kept[0]

    def batch(self, messages, events, present=("Bonnie", "Maddie", "Malik", "Eric"), perceived_by=None,
              outcomes=None):
        ask = lambda system, prompt: json.dumps({"events": events})      # noqa: E731
        ask_outcomes = (lambda system, prompt: json.dumps({"events": outcomes})) if outcomes is not None else None
        return self.r.process_batch(messages, [], list(present), ask, ask_outcomes, perceived_by)


class QuoteTests(CheckTestCase):
    def test_a_verbatim_quote_is_not_ambiguous(self):
        found = self.one(event("Maddie", "Bonnie", "praised", "Nice pass, Bonnie"),
                         [msg("Maddie", '"Nice pass, Bonnie. Really."')])
        self.assertFalse(found["ambiguous"])
        self.assertEqual(found["why"], [])
        self.assertEqual(found["evidence"], "Nice pass, Bonnie.")
        self.assertEqual((found["said_by"], found["narrated"]), ("Maddie", False))

    def test_a_quote_that_isnt_there_is_dropped(self):
        messages = [msg("Maddie", '"Nice pass, Bonnie."')]
        kept, dropped = self.verify([event("Maddie", "Bonnie", "mocked", "You were useless today")], messages)
        self.assertEqual(kept, [])
        self.assertEqual(dropped[0]["why"], "its quote isn't in the new messages")
        report = self.batch(messages, [event("Maddie", "Bonnie", "mocked", "You were useless today")])
        self.assertEqual(report["events"], [])
        self.assertEqual([item["type"] for item in report["dropped"]], ["mocked"])
        self.assertEqual(report["changes"], [])

    def test_a_partial_quote_is_ambiguous_and_counts_half(self):
        messages = [msg("Maddie", '"Nice pass, Bonnie."')]
        found = self.one(event("Maddie", "Bonnie", "praised", "Nice pass Bonnie, best of the season"), messages)
        self.assertTrue(found["ambiguous"])
        self.assertIn("the words only partly match", found["why"])
        self.batch(messages, [event("Maddie", "Bonnie", "praised", "Nice pass Bonnie, best of the season")])
        self.assertEqual(self.r.value("Bonnie", "Maddie", "warmth"), -40 + 3)      # 6 at half strength
        full = Relationships(CAST, USER)
        full.process_batch(messages, [], [], lambda s, p: json.dumps(
            {"events": [event("Maddie", "Bonnie", "praised", "Nice pass, Bonnie")]}))
        self.assertEqual(full.value("Bonnie", "Maddie", "warmth"), -40 + 6)

    def test_no_quote_is_checked_by_its_reason(self):
        messages = [msg("Eric", "*Eric carries Alex's bag up the stairs.*")]
        found = self.one(event("Maddie", "Bonnie", "helped", reason="Maddie carried Bonnie's kit bag"), messages)
        self.assertTrue(found["ambiguous"])     # the reason only partly matches, and Maddie isn't shown


class SentenceDoubtTests(CheckTestCase):
    def test_reported_speech_is_not_the_act(self):
        found = self.one(event("Maddie", "Bonnie", "betrayed", "You lied to me"),
                         [msg("Bonnie", '"You lied to me!"')])
        self.assertIn("Bonnie says it, not Maddie", found["why"])
        self.assertTrue(found["ambiguous"])

    def test_the_users_narration_needs_to_name_them(self):
        found = self.one(event("Eric", "Bonnie", "teamed_up", "Maddie slips the ball inside and Bonnie scores"),
                         [msg("Eric", "*Maddie slips the ball inside and Bonnie scores.*")])
        self.assertIn("the narration doesn't show Eric doing it", found["why"])
        shown = self.one(event("Eric", "Bonnie", "teamed_up", "I slip the ball inside"),
                         [msg("Eric", "*I slip the ball inside and Bonnie scores.*")])
        self.assertFalse(shown["ambiguous"])

    def test_a_left_out_not(self):
        found = self.one(event("Maddie", "Bonnie", "praised", "proud of you, Bonnie"),
                         [msg("Maddie", "\"I'm not proud of you, Bonnie.\"")])
        self.assertIn('the quote leaves out a "not"', found["why"])

    def test_a_question_or_a_suggestion_is_not_the_act(self):
        asked = self.one(event("Malik", "Bonnie", "helped", "Should I cover for Bonnie"),
                         [msg("Malik", '"Should I cover for Bonnie at practice?"')])
        self.assertIn("it's a question", asked["why"])
        offered = self.one(event("Malik", "Maddie", "teamed_up", "run the drill together"),
                           [msg("Malik", "\"Let's run the drill together, Maddie.\"")])
        self.assertIn("it's a suggestion or request, not the act", offered["why"])

    def test_clashing_readings_of_the_same_words(self):
        messages = [msg("Maddie", '"Nice of you to finally show up, Bonnie."')]
        kept, dropped = self.verify([
            event("Maddie", "Bonnie", "teased", "Nice of you to finally show up"),
            event("Maddie", "Bonnie", "mocked", "Nice of you to finally show up"),
        ], messages)
        self.assertEqual([item["type"] for item in kept], ["teased"])
        self.assertTrue(kept[0]["ambiguous"])
        self.assertIn("the same words were also read as mocked", kept[0]["why"])
        self.assertEqual(dropped[0]["why"], "the same words were already read as teased")


class PrivacyAndWitnessTests(CheckTestCase):
    def test_whispers_texts_and_alone_with_are_private(self):
        for text in ('*Bonnie whispers to Malik.* "You were brilliant out there, Malik."',
                     '*Bonnie texts Malik.* "You were brilliant out there, Malik."',
                     '*Alone with Malik in the tunnel, Bonnie lets the grin show.* "You were brilliant out there, Malik."'):
            r = Relationships(CAST, USER)
            report = r.process_batch([msg("Bonnie", text)], [], ["Bonnie", "Maddie", "Malik"], lambda s, p: json.dumps(
                {"events": [event("Bonnie", "Malik", "praised", "You were brilliant out there", matters=2)]}))
            self.assertFalse(report["events"][0]["public"], text)
            self.assertNotIn("Maddie>Bonnie", r.state["pairs"], text)   # Maddie's view of Bonnie: untouched
            self.assertIn("Malik>Bonnie", r.state["pairs"], text)

    def test_an_absent_target_keeps_their_view(self):
        """Error 35: Maddie tells Malik Bonnie's secret while Bonnie is
        elsewhere. Bonnie's view of Maddie doesn't move; Malik's does."""
        messages = [msg("Maddie", "\"Bonnie's ankle is wrecked, and she hides it from Coach.\"")]
        report = self.batch(messages, [event("Maddie", "Bonnie", "betrayed", "Bonnie's ankle is wrecked", matters=2)],
                            present=["Maddie", "Malik"], perceived_by=lambda entry: ["Maddie", "Malik"])
        self.assertFalse(report["events"][0]["target_aware"])
        self.assertEqual(self.r.value("Bonnie", "Maddie", "trust"), -40)
        self.assertEqual(self.r.value("Malik", "Maddie", "trust"), -15)       # a witness, at half of matters 2
        self.assertIn("behind Bonnie's back", self.r.describe_event(self.r.recent_events()[-1]))

    def test_walking_in_halfway_witnesses_only_what_comes_after(self):
        messages = [
            msg("Maddie", "*Maddie throws herself in front of the shot meant for Bonnie's face.*", 1),
            msg("Malik", "*Malik jogs over from the far touchline.*", 2),
            msg("Bonnie", "*Bonnie hauls Maddie up off the turf.*", 3),
        ]
        seen = {1: ["Bonnie", "Maddie"], 2: ["Bonnie", "Maddie", "Malik"], 3: ["Bonnie", "Maddie", "Malik"]}
        self.batch(messages, [
            event("Maddie", "Bonnie", "helped", "throws herself in front of the shot meant for Bonnie's face", matters=2),
            event("Bonnie", "Maddie", "helped", "Bonnie hauls Maddie up off the turf", matters=2),
        ], perceived_by=lambda entry: seen[entry["id"]])
        self.assertEqual(self.r.value("Malik", "Maddie", "trust"), 0)        # missed it
        self.assertEqual(self.r.value("Malik", "Bonnie", "trust"), 8)        # saw it

    def test_ambiguous_events_never_move_witnesses(self):
        self.r.apply_event({**event("Maddie", "Bonnie", "betrayed", matters=2), "ambiguous": True},
                           witnesses=["Malik"])
        self.assertEqual(self.r.value("Malik", "Maddie", "trust"), 0)
        self.assertLess(self.r.value("Bonnie", "Maddie", "trust"), -40)     # the target, at half strength

    def test_outcomes_keep_full_strength_with_the_narration_as_evidence(self):
        messages = [msg("Eric", "*The whistle goes. Maddie crosses half a stride ahead of Bonnie.*")]
        report = self.batch(messages, [], outcomes=[
            {"actor": "Maddie", "target": "Bonnie", "type": "beat_fairly", "reason": "Maddie beat Bonnie in the sprint"}])
        found = report["events"][0]
        self.assertEqual(found["evidence"], "Maddie crosses half a stride ahead of Bonnie.")
        self.assertEqual((found["said_by"], found["narrated"], found["ambiguous"]), ("Eric", True, False))
        self.assertEqual(self.r.value("Bonnie", "Maddie", "respect"), 75 + 6)


class BanterTests(CheckTestCase):
    LINE = '"Nice of you to show up, Bonnie."'

    def test_mocked_with_no_edge_counts_half(self):
        found = self.one(event("Maddie", "Bonnie", "mocked", "Nice of you to show up"), [msg("Maddie", self.LINE)])
        self.assertEqual(found["type"], "mocked")
        self.assertIn("nothing shows an edge", found["why"])
        self.r.apply_event(found)
        self.assertEqual(self.r.value("Bonnie", "Maddie", "tension"), 4)      # 8 at half strength

    def test_mocked_with_a_grin_or_taken_well_is_teasing(self):
        grin = self.one(event("Maddie", "Bonnie", "mocked", "Nice of you to show up", reason="Maddie needled Bonnie"),
                        [msg("Maddie", "*Maddie grins.* " + self.LINE)])
        self.assertEqual((grin["type"], grin["relabelled_from"]), ("teased", "mocked"))
        self.assertTrue(grin["reason"].endswith("(in fun)"))
        self.assertIn("said with a grin or a laugh", grin["signs"])
        taken = self.one(event("Maddie", "Bonnie", "mocked", "Nice of you to show up"),
                         [msg("Maddie", self.LINE), msg("Bonnie", '*Bonnie laughs.* "Bite me, Maddie."')])
        self.assertEqual(taken["type"], "teased")
        self.assertIn("Bonnie takes it in good part", taken["signs"])
        self.assertFalse(taken["ambiguous"])

    def test_teasing_that_stings_is_mocking(self):
        flinch = self.one(event("Maddie", "Bonnie", "teased", "Nice of you to show up", reason="Maddie jabbed Bonnie"),
                          [msg("Maddie", self.LINE), msg("Bonnie", "*Bonnie flinches and looks away.*")])
        self.assertEqual(flinch["type"], "mocked")
        self.assertTrue(flinch["reason"].endswith("(with an edge)"))
        ankle = self.one(event("Maddie", "Bonnie", "teased", "don't trip over that ankle"),
                         [msg("Maddie", "\"Careful, Bonnie, don't trip over that ankle.\"")])
        self.assertEqual(ankle["type"], "mocked")
        self.assertIn("hits a sore spot; read as mocking", ankle["why"])
        fear = self.one(event("Maddie", "Bonnie", "teased", "your starting spot is mine"),
                        [msg("Maddie", '"Enjoy the bench, Bonnie, your starting spot is mine."')])
        self.assertEqual(fear["type"], "mocked")     # two words of Bonnie's fear

    def test_rivalry_alone_is_not_an_edge(self):
        self.assertEqual(self.r.band("Maddie", "Bonnie", "trust"), -1)
        teased = self.one(event("Bonnie", "Maddie", "teased", "Nice of you to show up"),
                          [msg("Bonnie", '"Nice of you to show up, Maddie."')])
        self.assertEqual(teased["type"], "teased")
        self.assertEqual(teased["signs"], [])

    def test_matters_two_needs_a_sore_spot_or_a_public_sting(self):
        sneer = self.one(event("Maddie", "Bonnie", "mocked", "Nice of you to show up", matters=2),
                         [msg("Maddie", "*Maddie sneers.* " + self.LINE)])
        self.assertEqual((sneer["type"], sneer["matters"]), ("mocked", 1))
        sore = self.one(event("Maddie", "Bonnie", "mocked", "don't trip over that ankle", matters=2),
                        [msg("Maddie", "\"Careful, Bonnie, don't trip over that ankle.\"")])
        self.assertEqual(sore["matters"], 2)
        stung = self.one(event("Maddie", "Bonnie", "mocked", "Nice of you to show up", matters=2),
                         [msg("Maddie", self.LINE), msg("Bonnie", "*Bonnie flinches.*")])
        self.assertEqual(stung["matters"], 2)
        whispered = self.one(event("Maddie", "Bonnie", "mocked", "Nice of you to show up", matters=2),
                             [msg("Maddie", "*Maddie whispers.* " + self.LINE), msg("Bonnie", "*Bonnie flinches.*")])
        self.assertEqual(whispered["matters"], 1)                             # stung, but not in public
        teased = self.one(event("Maddie", "Bonnie", "teased", "Nice of you to show up", matters=2),
                          [msg("Maddie", "*Maddie grins.* " + self.LINE)])
        self.assertEqual(teased["matters"], 1)

    def test_laughs_at_is_an_edge_and_laughs_is_fun(self):
        at = self.one(event("Maddie", "Bonnie", "mocked", "Nice of you to show up"),
                      [msg("Maddie", "*Maddie laughs at her.* " + self.LINE)])
        self.assertEqual(at["type"], "mocked")
        self.assertEqual(at["signs"], ["said with an edge"])
        plain = self.one(event("Maddie", "Bonnie", "mocked", "Nice of you to show up"),
                         [msg("Maddie", "*Maddie laughs.* " + self.LINE)])
        self.assertEqual(plain["type"], "teased")

    def test_the_log_shows_what_the_model_said_and_the_signs(self):
        self.batch([msg("Maddie", "*Maddie grins.* " + self.LINE)],
                   [event("Maddie", "Bonnie", "mocked", "Nice of you to show up")])
        item = self.r.recent_events()[-1]
        self.assertEqual((item["type"], item["relabelled_from"]), ("teased", "mocked"))
        line = self.r.describe_event(item)
        self.assertIn("the model said mocked", line)
        self.assertIn("signs: said with a grin or a laugh", line)


class LogTests(CheckTestCase):
    def test_the_log_keeps_the_last_twenty(self):
        for number in range(LOG_KEPT + 5):
            self.batch([msg("Maddie", f'"Nice pass number {number}, Bonnie."')],
                       [event("Maddie", "Bonnie", "praised", f"Nice pass number {number}")])
        log = self.r.state["log"]
        self.assertEqual(len(log), LOG_KEPT)
        self.assertIn("number 24", log[-1]["evidence"])

    def test_snapshot_and_restore_keep_the_log(self):
        self.batch([msg("Maddie", '"Nice pass, Bonnie."')], [event("Maddie", "Bonnie", "praised", "Nice pass, Bonnie")])
        copy = Relationships(CAST, USER)
        copy.restore(self.r.snapshot())
        self.assertEqual(len(copy.recent_events()), 1)
        self.assertEqual(copy.recent_events(), self.r.recent_events())

    def test_an_old_state_without_a_log_loads(self):
        state = self.r.snapshot()
        state.pop("log", None)
        self.r.restore(state)
        self.assertEqual(self.r.recent_events(), [])
        self.assertNotIn("Recent events", self.r.describe())

    def test_relationships_command_lists_recent_events(self):
        self.batch([msg("Maddie", '"Nice pass, Bonnie."')], [event("Maddie", "Bonnie", "praised", "Nice pass, Bonnie")])
        text = self.r.describe()
        self.assertIn("Recent events, as checked (newest last):", text)
        self.assertIn('Maddie praised Bonnie (matters 1, public) - "Nice pass, Bonnie." (Maddie)', text)


class LatelyTests(CheckTestCase):
    def test_a_days_movement_shows_before_a_band_changes(self):
        self.r.apply_event(event("Malik", "Maddie", "helped"))               # trust 8, warmth 6
        self.assertEqual(self.r.band("Maddie", "Malik", "trust"), 1)        # no band change
        self.assertIn("warming to them lately", self.r.describe_view("Maddie", "Malik"))
        self.r.advance(days=1)
        self.assertNotIn("lately", self.r.describe_view("Maddie", "Malik"))

    def test_cooling_and_impressed(self):
        self.r.apply_event(event("Maddie", "Malik", "mocked"))
        self.r.apply_event(event("Maddie", "Malik", "rejected"))
        self.assertIn("cooling on them lately", self.r.describe_view("Malik", "Maddie"))
        self.r.apply_event(event("Bonnie", "Malik", "impressed"))
        self.assertIn("more impressed by them lately", self.r.describe_view("Malik", "Bonnie"))
        self.r.state["pairs"]["Malik>Bonnie"]["window"]["respect"] = -8
        self.assertIn("less impressed by them lately", self.r.describe_view("Malik", "Bonnie"))


class SilentCharacterTests(EngineTestCase):
    def test_a_silent_character_is_in_the_feelings_block_and_hears_secrets(self):
        people = self.conv.scene_manager.state["characters"]
        for name in ("Eric", "Alex", "Jordan", "Taylor"):
            people[name]["location"] = "Cafe"
        people["Taylor"]["participation"] = "silent"
        self.say("Morning, everyone.", "Alex")
        system, conversation, _ = self.models.turn_prompts[-1]
        feelings = (system + conversation).split("ALEX'S FEELINGS RIGHT NOW", 1)[1]
        self.assertIn("- Taylor:", feelings)
        hearers = self.conv._draft_hearers("Alex", parse_segments('"Jordan cheated on the test."'), None, [])
        self.assertIn("Taylor", hearers)
        whisper = self.conv._draft_hearers("Alex", parse_segments(
            '*Alex whispers to Jordan.* "Taylor cheated on the test."'), None, [])
        self.assertNotIn("Taylor", whisper)


class UndoKeepsTheLogTests(EngineTestCase):
    def test_undo_takes_the_logged_event_back(self):
        self.say("Hello.", "Alex")
        self.models.relationship_events = [[{"actor": "Eric", "target": "Alex", "type": "helped", "matters": 1,
                                            "quote": "Eric carries Alex's bag", "reason": "Eric carried Alex's bag"}]]
        self.say("*Eric carries Alex's bag.*", "Alex")
        self.assertEqual(len(self.conv.relationships.recent_events()), 1)
        self.conv.undo_last_turn()
        self.assertEqual(self.conv.relationships.recent_events(), [])


if __name__ == "__main__":
    unittest.main()
