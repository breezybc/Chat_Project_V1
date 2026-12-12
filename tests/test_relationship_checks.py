"""Offline tests for Python's check of the model's relationship events
(relationships.verify, teasing or mocking, the log, "lately"): ROADMAP task
16, step 2. The Dec 7 evening round was written without tests."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

import evidence  # noqa: E402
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
        # dec8d: a play Eric only suggested was read as Eric teaming up. It's
        # a play for the other two, so he isn't in it at all (dec8f).
        kept, dropped = self.verify([event("Eric", "Bonnie", "teamed_up", "Bonnie overlaps on the left")],
                                    [msg("Eric", '"Idea: Bonnie overlaps on the left and Maddie plays her in early."')])
        self.assertEqual(kept, [])
        self.assertIn("without taking part", dropped[0]["why"])

    def test_an_apology_needs_words_of_one(self):
        # dec9e_memory_layers.txt turn 9: the jab said again was read as
        # Maddie apologizing, and settled Bonnie's hurt.
        kept, dropped = self.verify([event("Maddie", "Bonnie", "apologized", "Fine, fine. That was a left-footed panic attack")],
                                    [msg("Maddie", '"Fine, fine. That was a left-footed panic attack."')])
        self.assertEqual(kept, [])
        self.assertEqual(dropped[0]["why"], "no words of apology")
        for words in ("Fine. I'm sorry about the panic attack thing.", "That crack was out of line, okay?",
                      "Fine. I shouldn't have said that about your first touch."):
            kept, _ = self.verify([event("Maddie", "Bonnie", "apologized", words)], [msg("Maddie", f'"{words}"')])
            self.assertEqual(len(kept), 1, words)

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

    def test_a_reply_inside_a_whispered_exchange_is_private(self):
        """Error 36 (dec7e; Eric, Dec 8): Bonnie's reply to Eric's aside had
        no private words of its own, so it counted as public and Maddie and
        Malik each lost 15 trust in her as witnesses. Perception now
        whispers the reply back, and its record keeps the event private."""
        aside = msg("Eric", '*Quietly, away from the others, I hand Bonnie an ice pack.* "For later."', 1)
        reply = msg("Bonnie", '"That little white bag is a prop from my personal spa day."', 2)
        reply["perception"] = {"delivery": "whisper", "to": ["Eric"]}
        before = {name: self.r.value(name, "Bonnie", "trust") for name in ("Maddie", "Malik")}
        report = self.batch([aside, reply], [
            event("Bonnie", "Eric", "betrayed", "That little white bag is a prop from my personal spa day",
                  matters=2)])
        self.assertFalse(report["events"][0]["public"])
        self.assertEqual({name: self.r.value(name, "Bonnie", "trust") for name in before}, before)
        self.assertTrue(evidence.is_private("Quietly, away from the others, I hand Bonnie an ice pack."))

    def test_only_the_whispered_part_is_private(self):
        """Error 48 (Eric, Dec 9): out loud to the room, then a whisper to
        Malik. A jab out loud is public; praise in the whisper is private,
        and Maddie, who only saw the whisper, isn't a witness to it."""
        def said():
            entry = msg("Bonnie", '"Nice touch, Maddie. Did your shin pass it?" *She leans in close to Malik.* '
                                  '"You were brilliant out there, Malik."', 1)
            entry["perception"] = {"delivery": "normal", "to": [],
                                   "audience": {"Bonnie": "full", "Maddie": "full", "Malik": "full", "Eric": "full"},
                                   "private": {"to": ["Malik"], "segments": [2], "last": True}}
            return entry
        heard = lambda message: message["perception"]["audience"]     # noqa: E731
        report = self.batch([said()], [event("Bonnie", "Malik", "praised", "You were brilliant out there", matters=2)],
                            perceived_by=heard)
        self.assertFalse(report["events"][0]["public"])
        self.assertNotIn("_heard_by", report["events"][0])
        self.assertNotIn("Maddie>Bonnie", self.r.state["pairs"])    # not a witness
        self.assertIn("Malik>Bonnie", self.r.state["pairs"])
        self.r = Relationships(CAST, USER, private_facts=FACTS)
        report = self.batch([said()], [event("Bonnie", "Maddie", "teased", "Did your shin pass it", matters=1)],
                            perceived_by=heard)
        self.assertTrue(report["events"][0]["public"])

    def test_a_remark_on_others_teamwork_is_not_teaming_up(self):
        """Live, dec8f: Eric's "That's two halves, one assist each way" was
        "Eric teamed_up Bonnie"; he only watched."""
        remark = msg("Eric", '"That\'s two halves, one assist each way."', 1)
        report = self.batch([remark], [event("Eric", "Bonnie", "teamed_up", "That's two halves, one assist each way")])
        self.assertEqual(report["events"], [])
        mine = msg("Bonnie", '"We pulled that off together, Maddie."', 2)
        report = self.batch([mine], [event("Bonnie", "Maddie", "teamed_up", "We pulled that off together")])
        self.assertEqual(len(report["events"]), 1)

    def test_talking_about_texts_out_loud_is_public(self):
        """Live, dec8f: "If you want your text notifications louder than our
        footsteps" was said out loud, and counted as private."""
        line = msg("Maddie", '"If you want your text notifications louder than our footsteps, go ahead."', 1)
        line["perception"] = {"delivery": "normal", "to": []}
        report = self.batch([line], [event("Maddie", "Bonnie", "mocked", "If you want your text notifications "
                                                                         "louder than our footsteps")])
        self.assertTrue(report["events"][0]["public"])
        # Without a delivery on record, the words still decide.
        line = msg("Maddie", '"If you want your text notifications louder than our footsteps, go ahead."', 2)
        report = self.batch([line], [event("Maddie", "Bonnie", "mocked", "If you want your text notifications "
                                                                         "louder than our footsteps")])
        self.assertFalse(report["events"][0]["public"])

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


    def test_the_user_is_in_an_outcome_only_if_the_narration_says_so(self):
        """dec8d: Eric's sprint narration came back as "Maddie beat_fairly
        Eric"; Eric wasn't in the race. The one other person his message
        names lost it (dec8f: dropping it left the run with no sprint)."""
        prompts = []

        def ask(system, prompt):
            prompts.append(prompt)
            return json.dumps({"events": [
                {"actor": "Maddie", "target": "Eric", "type": "beat_fairly", "reason": "Maddie beat Eric"}]})
        sprint = msg("Eric", "*Coach Reyes lines them up for one 60-metre sprint. Maddie gets the better start "
                             "and crosses half a stride ahead.* Maddie by a hair. Bonnie, that's still your best time.")
        [found] = self.r.detect_outcomes([sprint], [], ask)
        self.assertEqual((found["actor"], found["target"], found["type"]), ("Maddie", "Bonnie", "beat_fairly"))
        # Nobody else named: dropped.
        alone = msg("Eric", "*Coach Reyes lines them up for one 60-metre sprint. Maddie crosses half a stride ahead.*")
        self.assertEqual(self.r.detect_outcomes([alone], [], ask), [])
        # What Eric says along with it is there to tell who "them" are.
        self.assertIn("Bonnie, that's still your best time", prompts[0].split("NARRATION:")[0])
        mine = msg("Eric", "*I race Maddie to the corner flag and she beats me by a stride.*")
        self.assertEqual(len(self.r.detect_outcomes([mine], [], ask)), 1)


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
        # The sting alone isn't enough (error 37, Eric, Dec 8): the words
        # need an edge too, here a cutting delivery.
        flinch = self.one(event("Maddie", "Bonnie", "teased", "Nice of you to show up", reason="Maddie jabbed Bonnie"),
                          [msg("Maddie", "*Maddie sneers.* " + self.LINE),
                           msg("Bonnie", "*Bonnie flinches and looks away.*")])
        self.assertEqual(flinch["type"], "mocked")
        self.assertTrue(flinch["reason"].endswith("(with an edge)"))
        ankle = self.one(event("Maddie", "Bonnie", "teased", "don't trip over that ankle"),
                         [msg("Maddie", "\"Careful, Bonnie, don't trip over that ankle.\"")])
        self.assertEqual(ankle["type"], "mocked")
        self.assertIn("hits a sore spot; read as mocking", ankle["why"])
        fear = self.one(event("Maddie", "Bonnie", "teased", "your starting spot is mine"),
                        [msg("Maddie", '"Enjoy the bench, Bonnie, your starting spot is mine."')])
        self.assertEqual(fear["type"], "mocked")     # two words of Bonnie's fear

    def test_a_sting_alone_keeps_teasing_teasing(self):
        """Error 37 (dec7f): Eric's praise, read as teasing, turned into
        mocking because Bonnie's answer looked stung. Eric, Dec 8: looking
        stung is teased."""
        flinch = self.one(event("Maddie", "Bonnie", "teased", "Nice of you to show up", reason="Maddie jabbed Bonnie"),
                          [msg("Maddie", self.LINE), msg("Bonnie", "*Bonnie flinches and looks away.*")])
        self.assertEqual(flinch["type"], "teased")
        self.assertIn("Bonnie is stung", flinch["signs"])
        self.assertEqual(flinch["matters"], 1)
        praise = self.one(event("Eric", "Bonnie", "teased", "You two just split the whole back line"),
                          [msg("Eric", '"That\'s the move. You two just split the whole back line."'),
                           msg("Bonnie", "*Bonnie's jaw tightens.* \"Sure. The move.\"")])
        self.assertEqual(praise["type"], "teased")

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


class WrongLabelTests(CheckTestCase):
    """Error 11, Dec 10: wrong labels found in the Dec 9 live runs."""

    def test_teamwork_said_by_the_actor_needs_them_both_in_it(self):
        """dec9e: a jab in a drill they played against each other became
        "Bonnie teamed_up Maddie"; dec9a: Eric's invitation did too."""
        jab = msg("Bonnie", '"Don\'t pretend you\'re tired, babe; I can feel your heart rate spiking."', 1)
        kept, dropped = self.verify([event("Bonnie", "Maddie", "teamed_up", "I can feel your heart rate spiking")],
                                    [jab])
        self.assertEqual((kept, dropped[0]["why"]), ([], "Bonnie doesn't say they did it together"))
        ask = msg("Eric", '"Come on, try it once. If it doesn\'t work, I\'ll stop suggesting plays."', 2)
        self.assertEqual(self.verify([event("Eric", "Bonnie", "teamed_up", "Come on, try it once")], [ask])[0], [])
        both = msg("Bonnie", '"You and me on the left, Maddie, and we split them."', 3)
        self.one(event("Bonnie", "Maddie", "teamed_up", "You and me on the left, Maddie, and we split them"), [both])

    def test_a_reason_that_says_they_competed_is_not_teamwork(self):
        play = msg("Bonnie", "*Bonnie and Maddie fight for every loose ball in the drill.*", 1)
        kept, dropped = self.verify([event("Bonnie", "Maddie", "teamed_up", "Bonnie and Maddie fight for every loose ball",
                                           reason="Bonnie and Maddie competed in the scrimmage drill")], [play])
        self.assertEqual((kept, dropped[0]["why"]), ([], "its reason says they played against each other"))

    def test_a_reason_that_says_the_actor_failed_is_no_win(self):
        """dec9e: "Bonnie's first touch bounces off her shin and out of play"
        came back as "Bonnie beat_fairly Maddie - Bonnie lost control"."""
        touch = msg("Eric", "*Bonnie's first touch on the last rep bounces off her shin and out of play.*", 1)
        kept, dropped = self.verify([event("Bonnie", "Maddie", "beat_fairly", "",
                                           reason="Bonnie lost control of the ball on her first touch")], [touch])
        self.assertEqual((kept, dropped[0]["why"]), ([], "its reason says Bonnie failed"))
        won = msg("Eric", "*Bonnie beats Maddie to the loose ball and scores.*", 2)
        self.one(event("Bonnie", "Maddie", "beat_fairly", "", reason="Bonnie beat Maddie to the ball and scored"), [won])

    def test_a_win_claimed_in_speech_is_no_win(self):
        """dec10b: Malik, asked who won the drill he only watched, said "I saw
        it, I'll take the win", and it came back as "Malik beat_fairly Eric"."""
        claim = msg("Malik", "\"I saw it, I'll take the win.\"", 1)
        kept, dropped = self.verify([event("Malik", "Eric", "beat_fairly", "I'll take the win",
                                           reason="Malik claimed victory in the one-on-one drill")], [claim])
        self.assertEqual((kept, dropped[0]["why"]), ([], "a win claimed in speech, not one shown"))
        won = msg("Eric", "*Bonnie beats Maddie to the loose ball and scores.*", 2)
        self.one(event("Bonnie", "Maddie", "beat_fairly", "Bonnie beats Maddie to the loose ball"), [won])

    def test_a_jab_said_to_someone_else_by_name_is_not_at_the_target(self):
        """dec9e: Maddie's "Your keys are louder than my last touch, Warner."
        (to Malik) was read as Maddie teasing Bonnie."""
        cast = [{**card, "description": f"{card['name']} {surname}, 21, a player."}
                for card, surname in zip(CAST, ("Roberts", "Carter", "Warner"))]
        self.r = Relationships(cast, USER, private_facts=FACTS)
        keys = msg("Maddie", '"Your keys are louder than my last touch, Warner."', 1)
        kept, dropped = self.verify([event("Maddie", "Bonnie", "teased", "Your keys are louder than my last touch")],
                                    [keys])
        self.assertEqual((kept, dropped[0]["why"]), ([], "the line is said to Malik, not Bonnie"))
        # Naming someone the line is about, not to, is still a jab at the target.
        about = msg("Bonnie", '"You\'re tired because you\'ve been staring at Maddie\'s feet."', 2)
        self.one(event("Bonnie", "Malik", "teased", "You're tired because you've been staring at Maddie's feet"), [about])
        to_her = msg("Maddie", '"Your keys are louder than my touch, Warner, and so is Bonnie."', 3)
        self.one(event("Maddie", "Bonnie", "teased", "Your keys are louder than my touch, Warner, and so is Bonnie"),
                 [to_her])

    def test_praise_and_someone_else_s_words_are_no_jab(self):
        """Error 11's open part (Dec 10): dec10n, Eric's cheer after Maddie's
        goal came back as "Eric teased Maddie"; dec10c, Malik's own line came
        back as "Eric teased Malik" and was kept at half strength."""
        cheer = msg("Eric", '"That goal today, Maddie. Come on, high five."', 1)
        kept, dropped = self.verify([event("Eric", "Maddie", "teased", "That goal today, Maddie. Come on, high five",
                                           reason="Eric asked for a high five after Maddie scored")], [cheer])
        self.assertEqual((kept, dropped[0]["why"]), ([], "praise, with nothing in it that cuts"))
        # Praise with an edge in it is still banter.
        for line in ("Nice pass, genius.", "Great goal. Lucky it bounced.", "Nice of you to finally show up.",
                     "Good job not tripping this time."):
            self.one(event("Bonnie", "Maddie", "teased", line), [msg("Bonnie", f'"{line}"', 2)])
        malik = msg("Malik", '"You got three and I\'m still debating if I want water or something that needs ice."', 3)
        kept, dropped = self.verify([event("Eric", "Malik", "teased", "You got three and I'm still debating",
                                           reason="Eric joked about Malik's drink choice")], [malik])
        self.assertEqual((kept, dropped[0]["why"]), ([], "Malik says it, not Eric"))

    def test_a_retargeted_outcome_names_the_new_target_in_its_reason(self):
        """dec9a and dec9b: "Maddie beat_fairly Bonnie - Maddie beat Eric in a
        60-metre sprint" went into moods and relationship histories."""
        ask = lambda system, prompt: json.dumps({"events": [      # noqa: E731
            {"actor": "Maddie", "target": "Eric", "type": "beat_fairly", "reason": "Maddie beat Eric in a 60-metre sprint"}]})
        sprint = msg("Eric", "*Coach Reyes lines them up for one 60-metre sprint. Maddie gets the better start "
                             "and crosses half a stride ahead.* Maddie by a hair. Bonnie, that's still your best time.")
        [found] = self.r.detect_outcomes([sprint], [], ask)
        self.assertEqual((found["target"], found["reason"]), ("Bonnie", "Maddie beat Bonnie in a 60-metre sprint"))


class SpeakerTargetSubjectTests(CheckTestCase):
    """Error 78 (Eric, Dec 10): who said it, who it's aimed at and what it's
    about, each from the text, with a confidence. "An incorrect relationship
    update is worse than a missed update.\""""

    SNACKS = '"Acting like you own the stadium just because you bought snacks."'

    def test_a_jab_about_someone_elses_doing_is_not_at_the_target(self):
        # live, dec10c turn 9: the snacks were Maddie's; it came back as
        # "Bonnie teased Malik".
        earlier = [msg("Eric", "*Maddie drops a bag of snacks on the bench for everyone.*", 1)]
        jab = msg("Bonnie", self.SNACKS, 2)
        for about in ("the snacks", "the snacks Maddie bought"):
            with self.subTest(about=about):
                kept, dropped = self.r.verify(
                    [event("Bonnie", "Malik", "teased", "just because you bought snacks", about=about)],
                    [jab], earlier)
                self.assertEqual(kept, [])
                self.assertEqual(dropped[0]["why"], f"what it's about ({about}) is Maddie's, not Malik's")
        # Aimed at Maddie, whose snacks they were, it stands.
        [found], dropped = self.r.verify(
            [event("Bonnie", "Maddie", "teased", "just because you bought snacks", about="the snacks")],
            [jab], earlier)
        self.assertEqual(dropped, [])
        # Whose snacks they were, when nothing says: no conflict.
        [found], _ = self.r.verify(
            [event("Bonnie", "Malik", "teased", "just because you bought snacks", about="the snacks")], [jab], [])

    def test_a_line_answering_someone_else_is_held_at_half_strength(self):
        malik = msg("Malik", '"I could run that drill blind."', 1)
        jab = msg("Bonnie", '"Sure you could, and I could fly."', 2)
        found = self.one(event("Bonnie", "Maddie", "teased", "Sure you could, and I could fly"), [malik, jab])
        self.assertEqual((found["addressed"], found["confidence"], found["ambiguous"]), ("Malik", "medium", True))
        self.assertIn("the line answers Malik, and never names Maddie", found["why"])
        # Aimed at the one it answers: high confidence.
        found = self.one(event("Bonnie", "Malik", "teased", "Sure you could, and I could fly"), [malik, jab])
        self.assertEqual((found["addressed"], found["confidence"]), ("Malik", "high"))
        # By name, to the target: high, whoever spoke last.
        named = msg("Bonnie", '"Sure you could, Maddie, and I could fly."', 3)
        found = self.one(event("Bonnie", "Maddie", "teased", "Sure you could, Maddie, and I could fly"),
                         [malik, named])
        self.assertEqual((found["addressed"], found["confidence"]), ("Maddie", "high"))

    def test_talk_about_someone_who_isnt_here_is_no_event(self):
        # Eric's live test (a): Bonnie and Maddie on Malik, who isn't here.
        about = msg("Bonnie", '"Malik has been hiding upstairs like a coward all night."', 1)
        report = self.batch([about], [event("Bonnie", "Malik", "mocked", "Malik has been hiding upstairs like a coward")],
                            present=("Bonnie", "Maddie", "Eric"))
        self.assertEqual(report["events"], [])
        self.assertEqual(report["dropped"][0]["why"], "said about Malik, who isn't here")
        self.assertEqual(report["changes"], [])
        # live, dec10h: Maddie, gone to the kitchen, heard Bonnie's "You're
        # acting like you own this place": aimed at her, and it counts.
        jab = msg("Bonnie", '"You\'re acting like you own this place."', 2)
        report = self.batch([jab], [event("Bonnie", "Maddie", "teased", "You're acting like you own this place")],
                            present=("Bonnie", "Eric"),
                            perceived_by=lambda message: {"Bonnie": "full", "Eric": "full", "Maddie": "heard"})
        self.assertEqual([(e["actor"], e["target"]) for e in report["events"]], [("Bonnie", "Maddie")])
        self.assertEqual(report["dropped"], [])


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


class VerdictTests(unittest.TestCase):
    """A put-down of a mistake just seen hurts (live, dec10a and dec9e:
    memory layers, Bonnie's first touch)."""

    MISTAKE = ("*Bonnie's first touch on the last rep bounces off her shin and out of play.* Maddie, honest "
               "opinion, and don't be nice about it: how was Bonnie's first touch on that last rep?")
    DEC10A = ('"Her first touch wasn\'t bad; it was just loud enough to be noticed when she over-committed to '
              'the shot."')
    DEC9E = '"Don\'t lie to me; she dragged that ball out of the air with a left-footed panic attack."'

    def setUp(self):
        cast = [{**CAST[0], "fears": ["Being seen trying her hardest and still failing; effort in public feels "
                                      "like weakness."]}, *CAST[1:]]
        self.r = Relationships(cast, USER)

    def read(self, events, *messages):
        kept, _ = self.r.verify(events, list(messages))
        return [(e["actor"], e["type"], e["target"], e["matters"], e["ambiguous"]) for e in kept]

    MOCKED = [("Maddie", "mocked", "Bonnie", 2, False)]

    def test_the_jab_the_model_called_teasing(self):
        found = self.read([event("Maddie", "Bonnie", "teased", "Her first touch wasn't bad", ambiguous=True)],
                          msg("Eric", self.MISTAKE), msg("Maddie", self.DEC10A))
        self.assertEqual(found, self.MOCKED)

    def test_the_jab_the_model_missed(self):
        for jab in (self.DEC10A, self.DEC9E):
            self.assertEqual(self.read([], msg("Eric", self.MISTAKE), msg("Maddie", jab)), self.MOCKED, jab)

    def test_it_leaves_her_hurt(self):
        import feelings
        kept, _ = self.r.verify([], [msg("Eric", self.MISTAKE), msg("Maddie", self.DEC10A)])
        felt, _ = feelings.from_event(kept[0], ["Bonnie", "Maddie", "Malik"])
        self.assertEqual([(f["owner"], f["feeling"], f["about"], f["strength"]) for f in felt],
                         [("Bonnie", "hurt by", "Maddie", 4)])

    def test_a_kind_verdict_is_not_a_put_down(self):
        for line in ('"Her touch wasn\'t sloppy, the pass was hard."', '"It happens. Next rep, Bonnie."',
                     '"Eric, you are slow with that ball."'):
            self.assertEqual(self.read([], msg("Eric", self.MISTAKE), msg("Maddie", line)), [], line)

    def test_no_mistake_no_verdict(self):
        self.assertEqual(self.read([], msg("Eric", "*Bonnie jogs back.*"), msg("Maddie", self.DEC10A)), [])

    def test_she_laughs_it_off(self):
        found = self.read([event("Maddie", "Bonnie", "teased", "Her first touch wasn't bad")],
                          msg("Eric", self.MISTAKE), msg("Maddie", self.DEC10A), msg("Bonnie", "*Bonnie laughs.*"))
        self.assertEqual(found[0][1], "teased")

    def test_only_someone_who_fears_failing(self):
        self.r.profiles["Bonnie"]["fears"] = ["Spiders."]
        self.assertEqual(self.read([], msg("Eric", self.MISTAKE), msg("Maddie", self.DEC10A)), [])


class WhoWonTests(CheckTestCase):
    """dec10a: "Bonnie beat_fairly Maddie - Bonnie lost the rep to Eric"."""

    def settle(self, actor, target, reason):
        return [(e["actor"], e["target"]) for e in self.r._validate(
            [{"actor": actor, "target": target, "type": "beat_fairly", "reason": reason}])]

    def test_the_reason_decides(self):
        for reason, expected in (
            ("Bonnie lost the rep to Eric", [("Eric", "Bonnie")]),
            ("Bonnie lost the sprint to Maddie", [("Maddie", "Bonnie")]),
            ("Maddie outsprinted Bonnie", [("Maddie", "Bonnie")]),
            ("Bonnie lost control of the ball on her first touch", []),
            ("Bonnie outsprinted Maddie", [("Bonnie", "Maddie")]),
            ("Bonnie lost her marker and beat Maddie", [("Bonnie", "Maddie")]),
        ):
            self.assertEqual(self.settle("Bonnie", "Maddie", reason), expected, reason)

    def test_the_live_one_is_dropped(self):
        report = self.batch(
            [msg("Eric", VerdictTests.MISTAKE)], [], outcomes=[
                {"actor": "Bonnie", "target": "Maddie", "type": "beat_fairly", "reason": "Bonnie lost the rep to Eric"}])
        self.assertEqual(report["events"], [])


if __name__ == "__main__":
    unittest.main()
