"""Offline tests for character state (character_state.py, ROADMAP task 10):
moods set by Python from checked events and visible reactions, aims and
developments read by the scene review and checked in Python, the change
ledger (noticed, confirmed, proposed, folded or rejected), /evolve as the
approval step, /bake <name>: <change>, and Meanwhile cut-aways. Every model
call is faked."""

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

import character_state as cs  # noqa: E402
import llm_client  # noqa: E402
import main  # noqa: E402
from character_state import CharacterState  # noqa: E402
from test_card_reload import NOTE, PitchRivalsTestCase  # noqa: E402
from test_persistence import CAST, USER, EngineTestCase  # noqa: E402

PEOPLE = [
    {"name": "Bonnie", "pronouns": "she/her", "personality": "Sharp.",
     "arc": {"can_change": ["Learns to lose in front of people and stay",
                            "Rivalry with Maddie can become grudging respect"],
             "wont_change": ["Never becomes a pushover"]}},
    {"name": "Maddie", "pronouns": "she/her", "personality": "Steady."},
    {"name": "Malik", "pronouns": "he/him", "personality": "Calm."},
]
ERIC = {"name": "Eric", "pronouns": "he/him"}


def event(kind, actor, target, matters=1, **extra):
    return {"type": kind, "actor": actor, "target": target, "matters": matters,
            "reason": f"{actor} {kind} {target}", "target_aware": True, **extra}


def message(speaker, text, message_type="character", index=1):
    """A message with *narration* and "speech" segments."""
    segments = []
    for part in text.split("|"):
        part = part.strip()
        if part.startswith("*"):
            segments.append({"type": "narration", "text": part.strip("*")})
        elif part:
            segments.append({"type": "dialogue", "text": part})
    return {"id": index, "speaker": speaker, "message_type": message_type, "segments": segments}


def review(*characters):
    return json.dumps({"characters": list(characters)})


class MoodTests(unittest.TestCase):
    def setUp(self):
        self.state = CharacterState(PEOPLE, ERIC)

    def moods(self, events=(), messages=(), count=10, locations=None, feel=None):
        return self.state.update_moods(list(events), list(messages), count, locations, feel)

    def test_mocked_target_is_stung_by_how_much_it_matters(self):
        self.moods([event("mocked", "Maddie", "Bonnie", 2, reason="Maddie mocked Bonnie's first touch.")])
        mood = self.state.mood("Bonnie")
        self.assertEqual((mood["mood"], mood["level"]), ("stung", 2))
        self.assertEqual(mood["cause"], "Maddie mocked Bonnie's first touch")
        self.assertIsNone(self.state.mood("Maddie"))

    def test_a_target_who_didnt_perceive_it_feels_nothing(self):
        self.moods([event("mocked", "Maddie", "Bonnie", 2, target_aware=False)])
        self.assertIsNone(self.state.mood("Bonnie"))

    def test_ambiguous_events_and_teasing_stay_light(self):
        self.moods([event("mocked", "Maddie", "Bonnie", 2, ambiguous=True)])
        self.assertEqual(self.state.mood("Bonnie")["level"], 1)
        self.moods([event("teased", "Bonnie", "Malik", 2)])
        self.assertEqual((self.state.mood("Malik")["mood"], self.state.mood("Malik")["level"]), ("amused", 1))

    def test_a_fair_win_leaves_the_winner_triumphant(self):
        self.moods([event("beat_fairly", "Maddie", "Bonnie", 1)])
        self.assertEqual(self.state.mood("Bonnie")["mood"], "frustrated")
        self.assertEqual(self.state.mood("Maddie")["mood"], "triumphant")

    def test_a_rival_impressing_you_rattles_you(self):
        values = {("Bonnie", "Maddie", "warmth"): -40, ("Malik", "Maddie", "warmth"): 30}
        feel = lambda viewer, other, dim: values.get((viewer, other, dim), 0)  # noqa: E731
        self.moods([event("impressed", "Maddie", "Bonnie"), event("impressed", "Maddie", "Malik")], feel=feel)
        self.assertEqual(self.state.mood("Bonnie")["mood"], "rattled")
        self.assertEqual(self.state.mood("Malik")["mood"], "impressed")

    def test_reactions_the_narration_shows(self):
        self.moods(messages=[message("Bonnie", "*Bonnie slams her locker shut.*")])
        mood = self.state.mood("Bonnie")
        self.assertEqual((mood["mood"], mood["level"]), ("angry", 2))
        self.assertEqual(mood["cause"], "")     # the posture is never the reason (dec10a)

    def test_a_pronoun_counts_for_the_speaker_who_fits_it(self):
        self.moods(messages=[message("Malik", "*He fidgets with the strap.*")])
        self.assertEqual(self.state.mood("Malik")["mood"], "nervous")
        self.moods(messages=[message("Maddie", "*He fidgets with the strap.*")])
        self.assertIsNone(self.state.mood("Maddie"))

    def test_the_user_narration_never_decides_how_others_feel(self):
        self.moods(messages=[message("Eric", "*Bonnie blushes.*", message_type="user")])
        self.assertIsNone(self.state.mood("Bonnie"))

    def test_the_named_person_nearest_the_reaction_has_it(self):
        self.moods(messages=[message("Bonnie", "*Bonnie's jab lands and Maddie flinches.*")])
        self.assertEqual(self.state.mood("Maddie")["mood"], "stung")
        self.assertIsNone(self.state.mood("Bonnie"))

    def test_someone_elses_glare_is_not_theirs(self):
        """Live, dec8e: Maddie "angry" from the trivia host's glare."""
        self.moods(messages=[message("Maddie", "*Maddie spins her chair around to face the group, ignoring the "
                                               "trivia host's microphone glare.*")])
        self.assertIsNone(self.state.mood("Maddie"))
        self.moods(messages=[message("Maddie", "*Maddie ignores Bonnie's glare.*")])
        self.assertEqual(self.state.mood("Bonnie")["mood"], "angry")
        self.assertIsNone(self.state.mood("Maddie"))
        self.moods(messages=[message("Malik", "*Malik squints into the glare of the stadium lights.*")])
        self.assertIsNone(self.state.mood("Malik"))
        self.moods(messages=[message("Maddie", "*Maddie shoots the host a glare.*")])
        self.assertEqual(self.state.mood("Maddie")["mood"], "angry")

    def test_a_glare_goes_to_who_glares(self):
        """Live, dec8f: Malik "angry" from Maddie's glare at Eric, and from
        light catching his chain."""
        self.moods(messages=[message("Maddie", "*Maddie kicks her heel against the stool, breaking eye contact with "
                                               "Malik just long enough to glare at Eric.*")])
        self.assertEqual(self.state.mood("Maddie")["mood"], "angry")
        self.assertIsNone(self.state.mood("Malik"))
        self.moods(messages=[message("Narrator", "*A hush falls over the north stand while Malik's gold chain catches "
                                                 "the glare from the floodlights.*")])
        self.assertIsNone(self.state.mood("Malik"))
        away = message("Narrator", "*Malik glares down from the rail.*")
        away["perception"] = {"delivery": "normal", "to": [], "audience": {"Bonnie": "full", "Eric": "full"}}
        self.moods(messages=[away])
        self.assertIsNone(self.state.mood("Malik"))      # he's at home; the message didn't reach him
        self.moods(messages=[message("Bonnie", "*Bonnie slides her stool closer to Malik, ignoring Maddie's glare "
                                               "completely.*")])
        self.assertEqual(self.state.mood("Maddie")["mood"], "angry")
        self.assertIsNone(self.state.mood("Bonnie"))

    def test_a_glare_in_a_sex_scene_is_not_anger(self):
        """Live, dec8e (live_intimate_scene.py)."""
        self.moods(messages=[message("Maddie", "*She arches into him, the heat of the apartment rising to match the "
                                               "flush spreading across her chest as she pulls back just enough to "
                                               "glare at him through heavy-lidded eyes.*")])
        self.assertIsNone(self.state.mood("Maddie"))

    def test_a_wince_at_pain_is_not_a_mood(self):
        """Live, dec8e: Bonnie wincing on her taped ankle came out "a little stung"."""
        self.moods(messages=[message("Bonnie", "*Bonnie straightens her armband, wincing almost imperceptibly when "
                                               "she takes a step that lands too heavily on her taped ankle.*")])
        self.assertIsNone(self.state.mood("Bonnie"))

    def test_a_reaction_that_matches_the_event_makes_it_stronger(self):
        self.moods([event("mocked", "Maddie", "Bonnie", 1)],
                   [message("Bonnie", "*Bonnie flinches.*")])
        self.assertEqual(self.state.mood("Bonnie")["level"], 2)

    def test_stronger_moods_replace_weaker_ones(self):
        self.moods([event("mocked", "Maddie", "Bonnie", 2)], count=10)
        self.moods([event("teased", "Malik", "Bonnie", 1)], count=12)
        self.assertEqual(self.state.mood("Bonnie")["mood"], "stung")    # amused 1 < stung 2
        self.moods([event("praised", "Malik", "Bonnie", 2)], count=14)
        self.assertEqual(self.state.mood("Bonnie")["mood"], "pleased")  # 2 >= 2
        changes = self.moods([event("praised", "Malik", "Bonnie", 1)], count=16)
        self.assertEqual(changes, [])                                   # same mood: refreshed only
        self.assertEqual(self.state.mood("Bonnie")["at"], 16)

    def test_moods_fade_with_time_and_a_change_of_place(self):
        self.moods([event("mocked", "Maddie", "Bonnie", 2)], count=10, locations={"Bonnie": "Gym"})
        self.state.fade(10 + cs.MOOD_FADE, {"Bonnie": "Gym"})
        self.assertEqual(self.state.mood("Bonnie")["level"], 1)
        ended = self.state.fade(10 + cs.MOOD_FADE, {"Bonnie": "Dorm"})
        self.assertEqual(ended, ["Bonnie"])
        self.assertIsNone(self.state.mood("Bonnie"))

    def test_a_new_day_clears_moods_and_old_aims(self):
        self.moods([event("mocked", "Maddie", "Bonnie", 2)])
        self.state.set_aim("Maddie", "Win the armband", "I want the armband.", day=0, count=10)
        self.state.set_aim("Malik", "Fix the scooter", "I'll fix it.", day=3, count=10)
        self.state.advance(4, 4)
        self.assertEqual(self.state.state["moods"], {})
        self.assertEqual(self.state.aims(), {"Malik": "Fix the scooter"})

    def test_the_prompt_block(self):
        self.assertEqual(self.state.block("Bonnie"), "")
        self.moods([event("mocked", "Maddie", "Bonnie", 1, reason="Maddie mocked her touch")])
        self.state.set_aim("Bonnie", "Beat Maddie's sprint time", "I'll beat her time.", day=0, count=10)
        block = self.state.block("Bonnie")
        self.assertIn("BONNIE RIGHT NOW", block)
        self.assertIn("- Mood: a little stung, because Maddie mocked her touch.", block)
        self.assertIn("- Set on: Beat Maddie's sprint time.", block)
        self.assertIn("act on it now", self.state.block("Bonnie", stalled=True))

    def test_snapshot_and_restore(self):
        self.moods([event("mocked", "Maddie", "Bonnie", 2)])
        saved = self.state.snapshot()
        self.state.reset()
        self.state.restore(saved)
        self.assertEqual(self.state.mood("Bonnie")["mood"], "stung")
        self.state.restore(None, count=7)   # a thread from before character state
        self.assertEqual((self.state.state["moods"], self.state.state["reviewed"]), ({}, 7))


class ReviewTests(unittest.TestCase):
    """The scene review: the model reads aims and developments; Python checks
    the words behind each and keeps the ledger."""

    def setUp(self):
        self.state = CharacterState(PEOPLE, ERIC)
        self.scene = [
            message("Bonnie", "*Bonnie tosses Maddie a water.*|\"Fine. You were faster today.\"", index=11),
            message("Maddie", "\"I'm going to win the armband before Friday.\"", index=12),
        ]

    def apply(self, *characters, scene="s11", day=0, entries=None):
        return self.state.apply_review(review(*characters), ["Bonnie", "Maddie"], entries or self.scene,
                                       scene, day, count=12)

    def test_an_aim_needs_the_characters_own_words(self):
        report = self.apply({"name": "Maddie", "aim": "Wants the armband before Friday",
                             "aim_quote": "going to win the armband"})
        self.assertEqual(report["aims"], [("Maddie", "Wants the armband before Friday")])
        self.assertEqual(self.state.aim("Maddie"), "Wants the armband before Friday")
        # The same words given as Bonnie's aim: Bonnie didn't say them.
        report = self.apply({"name": "Bonnie", "aim": "Wants the armband", "aim_quote": "going to win the armband"})
        self.assertEqual(self.state.aim("Bonnie"), "")
        self.assertEqual(report["dropped"][0][0], "Bonnie")

    def test_the_same_aim_again_only_renews_it(self):
        reading = {"name": "Maddie", "aim": "Wants the armband before Friday", "aim_quote": "going to win the armband"}
        self.apply(reading)
        report = self.apply(reading, day=2)
        self.assertEqual(report["aims"], [])                    # not news: /debug doesn't repeat it
        self.assertEqual(self.state.state["aims"]["Maddie"]["day"], 2)
        self.assertEqual(self.state.state["aims"]["Maddie"]["at"], 12)

    def test_aim_done_ends_it(self):
        self.state.set_aim("Maddie", "Win the armband", "x", day=0, count=1)
        report = self.apply({"name": "Maddie", "aim_done": True})
        self.assertEqual((report["done"], self.state.aim("Maddie")), (["Maddie"], ""))

    def test_a_change_from_the_arc_list_is_noticed_then_confirmed_in_a_second_scene(self):
        reading = {"name": "Bonnie", "change": 2, "change_quote": "You were faster today"}
        report = self.apply(reading)
        entry = report["noticed"][0]
        self.assertEqual((entry["kind"], entry["line"], entry["status"]),
                         ("arc", 2, "noticed"))
        self.assertEqual(entry["text"], "Rivalry with Maddie can become grudging respect")
        # The same scene again (a scene reviewed in parts) doesn't confirm it.
        self.apply(reading, scene="s11")
        self.assertEqual(entry["status"], "noticed")
        later = [message("Bonnie", "\"Nice run, Maddie. Don't let it go to your head.\"", index=30)]
        report = self.apply({"name": "Bonnie", "change": 2, "change_quote": "Nice run, Maddie"},
                            scene="s30", day=2, entries=later)
        self.assertEqual(report["confirmed"], [entry])
        self.assertEqual(entry["status"], "confirmed")
        self.assertEqual([proof["day"] for proof in entry["evidence"]], [1, 3])

    def test_unlisted_changes_match_by_their_words(self):
        first = self.apply({"name": "Bonnie", "other_change": "Shares her water with teammates",
                            "change_quote": "tosses Maddie a water"})["noticed"][0]
        later = [message("Bonnie", "*Bonnie shares her water bottle with the freshmen.*", index=40)]
        second = self.apply({"name": "Bonnie", "other_change": "Shares water with her teammates",
                             "change_quote": "shares her water bottle"}, scene="s40", entries=later)
        self.assertIs(second["noticed"][0], first)
        self.assertEqual(first["status"], "confirmed")

    def test_a_change_without_words_in_the_scene_is_dropped(self):
        report = self.apply({"name": "Bonnie", "change": 1, "change_quote": "I lost and I stayed"})
        self.assertEqual(report["noticed"], [])
        self.assertEqual(self.state.ledger(), [])

    def test_the_prompt_lists_aims_arc_lines_and_what_is_tracked(self):
        self.state.set_aim("Maddie", "Win the armband", "x", day=0, count=1)
        system, prompt = self.state.review_prompt(["Bonnie", "Maddie"], self.scene,
                                                  {"Bonnie": ["Admits Maddie played well"]})
        self.assertIn('"aim_quote"', system)
        self.assertIn("- Maddie: Win the armband", prompt)
        self.assertIn("2. Rivalry with Maddie can become grudging respect", prompt)
        self.assertIn("Maddie:\n(none listed)", prompt)
        self.assertIn("- Bonnie: Admits Maddie played well", prompt)


class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.state = CharacterState(PEOPLE, ERIC)
        self.values = {}

    def value(self, viewer, other, dim):
        return self.values.get((viewer, other, dim), 0)

    def confirmed(self, text="Admits Maddie played well", name="Bonnie"):
        entries = [message(name, f"\"{text}.\"", index=n) for n in (1, 2)]
        for n, scene in enumerate(("s1", "s2")):
            entry, _ = self.state._notice(name, scene, n, {"text": text, "speaker": name, "index": n},
                                          entries, text=text)
        return entry

    def test_scenes_count_as_different_only_on_another_day_or_at_another_place(self):
        """A Meanwhile cut-away right after a scene, at the same place and on
        the same day, can't confirm what that scene showed."""
        text = "Admits Maddie played well"
        entries = [message("Bonnie", f"\"{text}.\"", index=n) for n in range(4)]

        def notice(n, scene, day, place):
            return self.state._notice("Bonnie", scene, day, {"text": f"{text} {n}", "speaker": "Bonnie",
                                                             "index": n}, entries, text=text, place=place)[0]
        entry = notice(0, "s1", 0, "Cobb Stadium")
        notice(1, "s5", 0, "cobb stadium")                      # the cut-away: same place, same day
        self.assertEqual((entry["status"], self.state.occasions(entry)), ("noticed", 1))
        notice(2, "s9", 0, "The Rat")                           # another place, the same evening
        self.assertEqual((entry["status"], self.state.occasions(entry)), ("confirmed", 2))
        other = self.confirmed(text="Stays after losing")       # no place recorded: counted by scene
        self.assertEqual(other["status"], "confirmed")
        later = self.state._notice("Bonnie", "s20", 0, {"text": "Shares water", "speaker": "Bonnie", "index": 3},
                                   entries, text="Shares water", place="Cobb Stadium")[0]
        self.state._notice("Bonnie", "s30", 2, {"text": "Shares water again", "speaker": "Bonnie", "index": 3},
                           entries, text="Shares water", place="Cobb Stadium")
        self.assertEqual(later["status"], "confirmed")          # the same place on another day

    def test_a_view_moving_in_one_scene_is_a_trend(self):
        trends = lambda scene: self.state.notice_trends(  # noqa: E731
            ["Bonnie"], ["Maddie", "Eric"], self.value, scene, 0, [], log=[
                {"actor": "Maddie", "target": "Bonnie", "evidence": "Maddie covers for Bonnie."}])
        self.assertEqual(trends("s1"), [])                # the first review only sets the marks
        self.values[("Bonnie", "Maddie", "respect")] = 12
        found = trends("s2")
        entry = found[0][0]
        self.assertEqual((entry["text"], entry["relation"], entry["status"]),
                         ("Respecting Maddie more", ["Maddie", "respect", 1], "noticed"))
        self.assertEqual(entry["evidence"][0]["quote"], "Maddie covers for Bonnie.")
        self.values[("Bonnie", "Maddie", "respect")] = 25
        self.assertTrue(trends("s3")[0][1])               # a second scene confirms it
        self.assertEqual(len(self.state.ledger("Bonnie")), 1)

    def test_confirmed_changes_show_in_the_prompt_and_wait_for_a_milestone(self):
        entry = self.confirmed()
        self.assertIn("Changing lately (not settled yet): Admits Maddie played well.", self.state.block("Bonnie"))
        self.assertEqual(self.state.due(), [])            # one waiting: not enough without a milestone
        self.assertEqual(self.state.due(milestone=True), ["Bonnie"])
        # Story days show 1-based, like memory's "Day N" (stored that way in the evidence).
        self.assertIn('Admits Maddie played well (day 1: "Admits Maddie played well"',
                      self.state.evidence_lines([entry])[0])

    def test_enough_confirmed_changes_propose_without_a_milestone(self):
        for text in ("Admits Maddie played well", "Stays after losing", "Shares water"):
            self.confirmed(text)
        self.assertEqual(self.state.due(), ["Bonnie"])

    def test_accepting_folds_the_entries_in(self):
        entry = self.confirmed()
        stored = self.state.add_proposals("Bonnie", [{"field": "personality", "action": "add", "text": "x"}], [entry])
        self.assertEqual(entry["status"], "proposed")
        self.assertEqual(self.state.waiting("Bonnie"), [])
        self.state.settle(stored[0]["id"], True)
        self.assertEqual((entry["status"], self.state.proposals()), ("folded", []))
        self.assertNotIn("Changing lately", self.state.block("Bonnie"))

    def test_a_rejected_change_returns_only_with_new_evidence(self):
        entry = self.confirmed()
        stored = self.state.add_proposals("Bonnie", [{"field": "personality", "action": "add", "text": "x"}], [entry])
        self.state.settle(stored[0]["id"], False)
        self.assertEqual((entry["status"], entry["rejected_at"]), ("rejected", 2))
        self.assertEqual(self.state.due(milestone=True), [])
        self.state._notice("Bonnie", "s9", 4, {"text": "Admits Maddie played well", "speaker": "Bonnie",
                                               "index": None}, [], text="Admits Maddie played well")
        self.assertEqual(entry["status"], "confirmed")

    def test_meanwhile_is_capped(self):
        self.state.set_aim("Malik", "Fix the scooter", "x", day=0, count=1)
        self.assertEqual(self.state.meanwhile_candidates({"Malik": "Garage"}, day=0, turn=3), ["Malik"])
        self.state.record_meanwhile("Malik", day=0, turn=3, count=20)
        self.assertEqual(self.state.meanwhile_candidates({"Malik": "Garage"}, day=0, turn=4), [])

        later = 3 + cs.MEANWHILE_GAP
        self.assertEqual(self.state.meanwhile_candidates({"Malik": "Garage"}, day=0, turn=later), ["Malik"])
        self.state.record_meanwhile("Malik", day=0, turn=later, count=40)
        # The day's limit is reached; a new day allows one again.
        self.assertEqual(self.state.meanwhile_candidates({"Malik": "Garage"}, 0, later + cs.MEANWHILE_GAP), [])
        self.assertEqual(self.state.meanwhile_candidates({"Malik": "Garage"}, 1, later + cs.MEANWHILE_GAP),
                         ["Malik"])

    def test_any_reason_to_act_counts_for_meanwhile_after_an_aim(self):
        self.state.set_aim("Malik", "Fix the scooter", "x", day=0, count=1)
        away = {"Maddie": "Track", "Malik": "Garage", "Bonnie": "Mall"}
        self.assertEqual(self.state.meanwhile_candidates(away, day=0, turn=1, reasons={"Maddie": ["goal: win"]}),
                         ["Malik", "Maddie"])                  # Bonnie has no reason to act

    def test_describe_and_the_ledger_listing(self):
        self.confirmed()
        self.assertIn("changing lately: Admits Maddie played well", self.state.describe("Bonnie"))
        listing = self.state.describe_ledger("Bonnie")
        self.assertIn("[confirmed] Admits Maddie played well (2 scenes)", listing)
        self.assertEqual(self.state.describe_ledger("Malik"), "Malik: nothing noticed yet.")


class EngineMoodTests(EngineTestCase):
    def mock_jordan(self):
        self.models.scripted["Alex"] = ['"Nice shoes, Jordan. Did a clown pick them?"']
        self.models.relationship_events = [[{
            "actor": "Alex", "target": "Jordan", "type": "mocked", "matters": 2,
            "quote": "Did a clown pick them", "reason": "Alex mocked Jordan's shoes"}]]

    def test_a_mood_is_saved_with_the_message_and_undo_takes_it_back(self):
        self.say("Hi", "Alex")
        self.mock_jordan()
        self.say("What do you think of Jordan's shoes?", "Alex")
        mood = self.conv.character_state.mood("Jordan")
        self.assertEqual((mood["mood"], mood["cause"]), ("stung", "Alex mocked Jordan's shoes"))
        self.assertEqual(self.rows()[-1]["character_state"]["moods"]["Jordan"]["mood"], "stung")
        self.assertEqual(self.open().character_state.mood("Jordan")["mood"], "stung")
        state_events = [e for e in self.events if e["type"] == "state"]
        self.assertEqual(state_events[-1]["moods"][0][0], "Jordan")
        self.conv.undo_last_turn()
        self.assertIsNone(self.conv.character_state.mood("Jordan"))

    def test_the_mood_reaches_the_characters_own_prompt(self):
        self.mock_jordan()
        self.say("What do you think of Jordan's shoes?", "Alex")
        self.say("Jordan?", "Jordan")
        prompt = self.models.turn_prompts[-1][1]
        self.assertIn("JORDAN RIGHT NOW", prompt)
        self.assertIn("stung, because Alex mocked Jordan's shoes", prompt)

    def test_retry_applies_the_batch_once(self):
        self.mock_jordan()
        self.say("What do you think of Jordan's shoes?", "Alex")
        self.models.scripted["Alex"] = ['"Nice shoes, Jordan. Did a clown pick them?"']
        self.models.relationship_events = [[{
            "actor": "Alex", "target": "Jordan", "type": "mocked", "matters": 1,
            "quote": "Did a clown pick them", "reason": "Alex mocked Jordan's shoes"}]]
        self.models.route_queue = ["Alex"]
        self.conv.retry()
        self.assertEqual(self.conv.character_state.mood("Jordan")["level"], 1)

    def test_fork_keeps_the_state(self):
        self.mock_jordan()
        self.say("What do you think of Jordan's shoes?", "Alex")
        fork = self.open(self.conv.fork())
        self.assertEqual(fork.character_state.mood("Jordan")["mood"], "stung")


class EngineReviewTests(EngineTestCase):
    """The scene review runs when a scene ends; aims reach the prompts and
    the router; a Meanwhile cut-away acts on one."""

    def setUp(self):
        super().setUp()
        # An opening places only the people it names (Eric, Dec 9, error 49).
        self.models.scene_updates["walk into the cafe"] = [
            {"character": name, "location": "Cafe"} for name in ("Eric", "Alex")]
        self.models.scene_updates["walk to the library"] = [{"character": "Eric", "location": "Library"}]
        self.models.scripted["Alex"] = ['"I am going to win trivia night, watch me."']
        self.aim = {"name": "Alex", "aim": "Wants to win trivia night", "aim_quote": "going to win trivia night"}

    def test_a_finished_scene_is_reviewed_and_its_aim_kept(self):
        self.conv.set_meanwhile(False)
        self.say("*I walk into the cafe. Alex is at the counter.* Hi!", "Alex")
        self.assertEqual(self.models.state_prompts, [])          # the scene is still going
        self.models.state_replies = [{"characters": [self.aim]}]
        self.say("*I walk to the library.*")
        self.assertEqual(len(self.models.state_prompts), 1)
        self.assertIn("I am going to win trivia night", self.models.state_prompts[0][1])
        self.assertEqual(self.conv.character_state.aim("Alex"), "Wants to win trivia night")
        self.assertEqual(self.conv.turn_router.aims, {"Alex": "Wants to win trivia night"})
        reviewed = self.conv.character_state.state["reviewed"]
        self.say("*I walk into the cafe.* Alex?", "Alex")
        self.assertIn("- Alex: set on: Wants to win trivia night", self.models.router_prompts[-1])
        self.assertIn("- Set on: Wants to win trivia night.", self.models.turn_prompts[-1][1])
        self.assertGreater(self.conv.character_state.state["reviewed"], reviewed)
        self.conv.undo_last_turn()
        self.conv.undo_last_turn()
        self.assertEqual(self.conv.character_state.aim("Alex"), "")

    def leave_alex_with_an_aim(self):
        self.say("*I walk into the cafe. Alex is at the counter.* Hi!", "Alex")
        self.models.state_replies = [{"characters": [self.aim]}]
        self.say("*I walk to the library.*")

    def meanwhiles(self):
        return [(e["speaker"], e["location"]) for e in self.events if e["type"] == "meanwhile"]

    def test_a_meanwhile_needs_continue_and_the_router(self):
        """Eric, Dec 8: initiative doesn't run every turn. A user turn never
        starts a cut-away; /continue with nobody here to speak lets the
        router pick someone away with a reason to act."""
        self.leave_alex_with_an_aim()
        self.assertEqual(self.meanwhiles(), [])                  # not on a user turn
        self.models.initiative = "Alex"
        self.conv.continue_conversation()
        self.assertEqual(self.meanwhiles(), [("Alex", "Cafe")])
        offered = [prompt for prompt in self.models.router_prompts if "AWAY FROM THIS SCENE" in prompt]
        self.assertEqual(len(offered), 1)                         # the /continue reading, not the cut-away's
        router = offered[0]
        self.assertIn("- Alex (at Cafe): set on: Wants to win trivia night", router)
        last = self.rows()[-1]
        self.assertEqual((last["speaker"], last["focus_location"]), ("Alex", "Cafe"))
        prompt = self.models.turn_prompts[-1][1]
        self.assertIn("MEANWHILE: Alex acts on Alex's own reason (set on: Wants to win trivia night).", prompt)
        self.assertIn("OFF-SCREEN SCENE", prompt)
        shown = [e for e in self.events if e["type"] == "message"][-1]
        self.assertFalse(shown["pov"])                            # a cut-away is shown in full
        self.assertNotIn("Eric", last["perception"]["audience"])    # Eric, in the library, didn't see it
        # Too soon for another: the router isn't offered anyone away.
        self.models.initiative = "Alex"
        self.conv.continue_conversation()
        self.assertEqual(len(self.meanwhiles()), 1)
        self.assertEqual(sum("AWAY FROM THIS SCENE" in prompt for prompt in self.models.router_prompts), 1)

    def test_no_meanwhile_when_the_router_names_nobody(self):
        self.leave_alex_with_an_aim()
        self.conv.continue_conversation()
        self.assertEqual(self.meanwhiles(), [])

    def test_meanwhile_off(self):
        self.conv.set_meanwhile(False)
        self.leave_alex_with_an_aim()
        self.models.initiative = "Alex"
        self.conv.continue_conversation()
        self.assertEqual(self.meanwhiles(), [])
        self.assertFalse(self.open().meanwhile)


class InitiativeTests(EngineTestCase):
    """Initiative from goals and memory, chosen by the router on /continue
    when nobody has anything to say (Eric, Dec 8)."""

    CAST = [dict(CAST[0], goals=["Win trivia night"]), dict(CAST[1], goals=["Get the band back together"]),
            CAST[2]]

    def setUp(self):
        super().setUp()
        self.store.sync_story("Test Story", self.CAST, USER, settings={"agency": False})
        # A playthrough copies the cards when it starts (Dec 11): a new one.
        self.thread_id = self.store.create_thread(self.story_id)
        self.conv = self.open()
        self.say("Hi everyone", "Alex")

    def test_someone_here_takes_the_lead_from_a_goal(self):
        self.models.initiative = "Jordan"
        self.conv.continue_conversation()
        self.assertEqual(self.rows()[-1]["speaker"], "Jordan")
        prompt = self.models.turn_prompts[-1][1]
        self.assertIn("INITIATIVE: Nobody has anything to add, so Jordan takes the lead from Jordan's own reason "
                      "(goal: Get the band back together).", prompt)
        self.assertIn('"initiative"', self.models.router_prompts[-1])
        route = [e for e in self.events if e["type"] == "route"][-1]
        self.assertIn("takes the lead", route["reason"])

    def test_someone_with_something_to_say_goes_first(self):
        self.models.route_queue = ["Alex"]
        self.models.initiative = "Jordan"
        self.conv.continue_conversation()
        self.assertEqual(self.rows()[-1]["speaker"], "Alex")
        self.assertNotIn("INITIATIVE:", self.models.turn_prompts[-1][1])

    def test_a_name_without_reasons_is_ignored(self):
        self.models.initiative = "Taylor"                         # no goals, aim or memories
        self.conv.continue_conversation()
        self.assertNotIn("INITIATIVE:", self.models.turn_prompts[-1][1])

    def test_a_goal_alone_never_moves_anyone_on_a_user_turn(self):
        self.models.initiative = "Jordan"
        self.say("What's up?")
        self.assertNotIn('"initiative"', self.models.router_prompts[-1])
        self.assertTrue(all("INITIATIVE:" not in entry[1] for entry in self.models.turn_prompts))

    def promise(self):
        self.store.add_memory(self.thread_id, "promise", "Alex promised Jordan he would bring the quiz sheets.",
                              self.conv.history[-1]["id"], ["Alex", "Jordan"], participants=["Alex", "Jordan"],
                              status="open", importance=3)
        self.conv = self.open()

    def batch_speakers(self):
        rows = self.rows()
        last_turn = rows[-1]["turn"]
        return [row["speaker"] for row in rows if row["turn"] == last_turn and row["message_type"] == "character"]

    def test_a_reason_that_bears_on_the_scene_can_move_someone_on_a_user_turn(self):
        """Eric, Dec 8: initiative also runs when it's relevant to the scene.
        Jordan is waiting on Alex's promise and Alex is right here: once Alex
        has answered Eric, Jordan brings it up."""
        self.promise()
        self.models.initiative = "Jordan"
        self.say("What's up, Alex?", "Alex")
        router = self.models.router_prompts[-1]
        self.assertIn("INITIATIVE:\n- \"initiative\": one of these characters", router)
        self.assertIn("  - Jordan: waiting on a promise: Alex promised Jordan he would bring the quiz sheets.", router)
        self.assertIn("  - Alex: promised: Alex promised Jordan", router)
        self.assertEqual(self.batch_speakers(), ["Alex", "Jordan"])
        alex = [prompt for _, prompt, _ in self.models.turn_prompts if "Write Alex's next turn" in prompt][-1]
        self.assertNotIn("INITIATIVE:", alex)                     # Alex just answers Eric
        self.assertIn("INITIATIVE: Jordan has a reason of Jordan's own that bears on this moment (waiting on a "
                      "promise: Alex promised Jordan he would bring the quiz sheets.).", self.models.turn_prompts[-1][1])
        route = [e for e in self.events if e["type"] == "route"][-1]
        self.assertIn("bears on this scene", route["reason"])
        self.assertEqual(self.conv.character_state.state["initiative"], {"Jordan": 2})
        # Spaced out: nobody on the next turn, then not Jordan again so soon.
        self.models.initiative = "Alex"
        self.say("Anyway.", "Taylor")
        self.assertNotIn('"initiative"', self.models.router_prompts[-1])
        self.assertEqual(self.batch_speakers(), ["Taylor"])
        self.say("So, quiz night?", "Taylor")
        self.assertIn("  - Alex: promised", self.models.router_prompts[-1])
        self.assertNotIn("  - Jordan: waiting", self.models.router_prompts[-1])
        # /undo takes the lead back.
        self.conv.undo_last_turn()
        self.conv.undo_last_turn()
        self.conv.undo_last_turn()
        self.assertEqual(self.conv.character_state.state.get("initiative", {}), {})

    def test_a_strong_reason_gets_the_last_line_when_the_reading_names_nobody(self):
        """dec9e: Bonnie, hurt by Maddie, sat through a scene with her and
        never acted on it, since the reading never named her. Python gives
        someone with a strong reason (an aim, a promise, a feeling) that
        names someone here a line once the person spoken to has answered."""
        self.promise()                                            # Alex promised Jordan
        self.say("What's up, Jordan?", "Jordan")
        self.assertEqual(self.batch_speakers(), ["Jordan", "Alex"])
        self.assertIn("INITIATIVE: Alex has a reason of Alex's own that bears on this moment (promised: Alex "
                      "promised Jordan", self.models.turn_prompts[-1][1])
        route = [e for e in self.events if e["type"] == "route"][-1]
        self.assertIn("bears on this scene", route["reason"])
        # Waiting on a promise isn't strong enough on its own.
        self.say("Alex, the sheets?", "Alex")
        self.assertEqual(self.batch_speakers(), ["Alex"])

    def test_someone_picked_anyway_speaks_with_their_reason(self):
        self.promise()
        self.say("What's up, Jordan?", "Jordan", "Alex")
        self.assertEqual(self.batch_speakers(), ["Jordan", "Alex"])
        self.assertIn("INITIATIVE: Alex has a reason", self.models.turn_prompts[-1][1])
        jordan = [prompt for _, prompt, _ in self.models.turn_prompts if "Write Jordan's next turn" in prompt][-1]
        self.assertNotIn("INITIATIVE:", jordan)

    def test_nobody_spoken_to_lets_them_go_first(self):
        self.promise()
        self.models.initiative = "Jordan"
        self.say("*I sit down at the table.*")
        self.assertEqual(self.batch_speakers(), ["Jordan"])
        self.assertIn("INITIATIVE: Jordan has a reason", self.models.turn_prompts[-1][1])

    def test_a_memory_counts_only_when_the_scene_touches_it(self):
        self.store.add_memory(self.thread_id, "event", "Jordan found out the band's van was sold.",
                              self.conv.history[-1]["id"], ["Jordan"], participants=["Jordan"], importance=4)
        self.conv = self.open()
        self.say("Nice weather today.", "Alex")
        self.assertNotIn('"initiative"', self.models.router_prompts[-1])
        self.say("Is the band still playing on Friday?", "Alex")
        self.assertIn("  - Jordan: remembers: Jordan found out the band's van was sold.",
                      self.models.router_prompts[-1])

    def test_the_reading_must_name_someone_whose_reason_bears_on_it(self):
        self.promise()
        self.models.initiative = "Taylor"                         # nothing of her own here
        self.say("What's up, Alex?", "Alex")
        self.assertEqual(self.batch_speakers(), ["Alex"])
        self.assertTrue(all("INITIATIVE:" not in entry[1] for entry in self.models.turn_prompts))

    def test_initiative_off(self):
        self.promise()
        self.conv.initiative = False                              # the pack's "initiative": false
        self.models.initiative = "Jordan"
        self.say("What's up, Alex?", "Alex")
        self.assertNotIn('"initiative"', self.models.router_prompts[-1])
        self.assertEqual(self.batch_speakers(), ["Alex"])

    def test_reasons_come_from_aims_promises_memories_and_goals(self):
        last = self.conv.history[-1]["id"]
        add = self.store.add_memory
        add(self.thread_id, "promise", "Alex promised Jordan he would bring the quiz sheets.", last,
            ["Alex", "Jordan"], participants=["Alex", "Jordan"], status="open", importance=3)
        add(self.thread_id, "event", "Jordan found out the band's van was sold.", last, ["Jordan"],
            participants=["Jordan"], importance=4)
        add(self.thread_id, "event", "Taylor dropped a mug.", last, ["Taylor"], participants=["Taylor"], importance=1)
        self.conv.character_state.set_aim("Alex", "Wants to beat Jordan at trivia", "x", day=0, count=2)
        reasons = self.conv._reasons_to_act()
        self.assertEqual(reasons["Alex"], ["set on: Wants to beat Jordan at trivia",
                                           "promised: Alex promised Jordan he would bring the quiz sheets.",
                                           "goal: Win trivia night"])
        self.assertEqual(reasons["Jordan"], [
            "waiting on a promise: Alex promised Jordan he would bring the quiz sheets.",
            "remembers: Jordan found out the band's van was sold.", "goal: Get the band back together"])
        self.assertEqual(reasons["Taylor"], [])                   # a trivial memory isn't a reason
        self.conv.continue_conversation()
        self.assertIn("REASONS TO ACT", self.models.router_prompts[-1])
        self.assertIn("- Jordan: waiting on a promise", self.models.router_prompts[-1])


class EngineLedgerTests(EngineTestCase):
    """Confirmed changes are proposed at a milestone, wait for /evolve, and
    /evolve's answers go into the playthrough and the ledger."""

    STORY_SETTINGS = {"agency": False}

    def setUp(self):
        super().setUp()
        self.card_replies = []
        self.card_prompts = []
        patch = mock.patch.object(llm_client, "generate_card_edit_response", self.card_model)
        patch.start()
        self.addCleanup(patch.stop)
        self.say("Hi", "Alex")
        state = self.conv.character_state
        entries = [{"id": n, "speaker": "Alex", "segments": []} for n in (1, 2)]
        for n, scene in enumerate(("s1", "s2")):
            self.entry, _ = state._notice("Alex", scene, n, {"text": "I'll cover your shift, Jordan.",
                                                              "speaker": "Alex", "index": None},
                                          entries, text="Covers for Jordan")
        self.conv._save_character_state(self.conv.history[-1])   # as the engine does after a batch

    def card_model(self, system_prompt, prompt):
        self.card_prompts.append((system_prompt, prompt))
        return json.dumps(self.card_replies.pop(0) if self.card_replies else {"changes": []})

    def test_a_time_skip_proposes_from_confirmed_entries(self):
        self.card_replies = [{"changes": [{"field": "personality", "action": "add",
                                           "text": "Covers for Jordan without being asked.",
                                           "reason": "Covered his shift twice."}]}]
        self.say("*Two days later, everyone meets again.*", "Alex")
        state = self.conv.character_state
        self.assertEqual(len(state.proposals("Alex")), 1)
        self.assertEqual(self.entry["status"], "proposed")
        prompt = self.card_prompts[0][1]
        self.assertIn("HOW ALEX HAS BEEN CHANGING", prompt)
        self.assertIn("Covers for Jordan", prompt)
        self.assertNotIn("RECENT STORY", prompt)
        self.assertEqual([e["type"] for e in self.events].count("proposals"), 1)
        # Saved with the batch: a reopened thread still has it waiting.
        self.assertEqual(len(self.open().character_state.proposals("Alex")), 1)

    def test_evolve_approves_waiting_proposals(self):
        self.card_replies = [{"changes": [{"field": "personality", "action": "add",
                                           "text": "Covers for Jordan without being asked.",
                                           "reason": "Covered his shift twice."}]}]
        self.say("*Two days later, everyone meets again.*", "Alex")
        with mock.patch("builtins.input", side_effect=["a"]), contextlib.redirect_stdout(io.StringIO()) as out:
            changed = main.evolve_one(self.conv, "Alex")
        self.assertTrue(changed)
        self.assertIn("seen in 2 scenes: Covers for Jordan", out.getvalue())
        self.assertIn("Covers for Jordan without being asked.", self.conv.profile("Alex")["personality"])
        self.assertEqual((self.entry["status"], self.conv.character_state.proposals()), ("folded", []))
        self.assertEqual(len(self.card_prompts), 1)              # no second proposal call
        reopened = self.open()
        self.assertEqual(reopened.character_state.ledger("Alex")[0]["status"], "folded")
        self.conv.undo_last_turn()
        self.assertNotIn("Covers for Jordan", self.conv.profile("Alex")["personality"])
        self.assertEqual(self.conv.character_state.ledger("Alex")[0]["status"], "confirmed")

    def test_rejecting_marks_the_entries(self):
        self.card_replies = [{"changes": [{"field": "personality", "action": "add", "text": "Covers for Jordan."}]}]
        self.say("*Two days later, everyone meets again.*", "Alex")
        with mock.patch("builtins.input", side_effect=["r"]), contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(main.evolve_one(self.conv, "Alex"))
        self.assertEqual(self.entry["status"], "rejected")
        self.assertNotIn("Covers for Jordan", self.conv.profile("Alex")["personality"])

    def test_evolve_proposes_from_the_ledger_when_nothing_waits(self):
        self.card_replies = [{"changes": [{"field": "personality", "action": "add", "text": "Covers for Jordan."}]}]
        with mock.patch("builtins.input", side_effect=["a"]), contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(main.evolve_one(self.conv, "Alex"))
        self.assertIn("HOW ALEX HAS BEEN CHANGING", self.card_prompts[0][1])

    def test_wont_change_drops_a_proposal_that_breaks_a_limit(self):
        cast = [dict(CAST[0], arc={"can_change": [], "wont_change": ["Never stops talking"]}), *CAST[1:]]
        self.store.sync_story("Test Story", cast, USER, settings={"agency": False})
        # A playthrough copies the cards when it starts (Dec 11): a new one.
        self.thread_id = self.store.create_thread(self.story_id)
        self.conv = self.open()
        self.conv.character_state.state["ledger"] = [self.entry]
        self.card_replies = [
            {"changes": [{"field": "personality", "action": "add", "text": "Goes quiet around Jordan."},
                         {"field": "personality", "action": "add", "text": "Covers for Jordan."}]},
            {"contradicts": [1]},
        ]
        stored = self.conv.propose_from_ledger("Alex")
        self.assertEqual([item["change"]["text"] for item in stored], ["Covers for Jordan."])
        self.assertIn("LIMITS (never change):\n- Never stops talking", self.card_prompts[1][1])
        self.assertIn("Won't change", self.card_prompts[0][1])

    def test_nothing_usable_waits_for_new_evidence(self):
        self.card_replies = [{"changes": []}]
        self.assertEqual(self.conv.propose_from_ledger("Alex"), [])
        self.assertEqual(self.entry["status"], "rejected")


class BakeChangeTests(PitchRivalsTestCase):
    """/bake <name>: <change> (Eric, Dec 8): a playthrough change from the next
    message on, undone with the turn."""

    def sorted_note(self):
        return {"changes": [{"note": 1, "field": "relationships.Bonnie", "action": "add", "text": NOTE}]}

    def test_bake_a_change_for_this_playthrough(self):
        before = self.maddie.read_text(encoding="utf-8")
        self.sort_replies = [self.sorted_note()]
        changed, out = self.run_command(main.handle_bake, f"Maddie: {NOTE}", ["a"])
        self.assertFalse(changed)                                # the card file isn't touched
        self.assertEqual(self.maddie.read_text(encoding="utf-8"), before)
        self.assertIn(NOTE, self.conv.profile("Maddie")["relationships"]["Bonnie"]["note"])
        change = self.conv.arc_changes("Maddie")[0]
        self.assertEqual((change["by"], change["pinned"]), ("user", True))
        self.assertIn("from the next message on", out)
        self.conv.undo_last_turn()
        self.assertNotIn(NOTE, self.conv.profile("Maddie")["relationships"]["Bonnie"]["note"])

    def test_bake_refuses_your_own_character_and_bad_input(self):
        user = self.conv.user_character["name"]
        _, out = self.run_command(main.handle_bake, f"{user}: braver", [])
        self.assertIn("is your character", out)
        _, out = self.run_command(main.handle_bake, "Nobody: braver", [])
        self.assertIn("Usage: /bake <name>: <change>", out)

    def test_plain_bake_still_folds_the_card(self):
        self.add_to_card("fears", "Being benched.")
        changed, _ = self.run_command(main.handle_bake, "Maddie", ["y"])
        self.assertTrue(changed)

    def test_the_real_cards_carry_their_arc(self):
        for name in ("Bonnie", "Maddie", "Malik"):
            arc = self.conv.profile(name).get("arc") or {}
            self.assertTrue(arc.get("can_change"), name)
            self.assertTrue(arc.get("wont_change"), name)
            # Bonnie's ankle stays a slow-burn secret on her card alone (Eric, Dec 7).
            self.assertNotIn("ankle", json.dumps(arc).lower(), name)

    def test_the_real_cards_carry_a_routine_for_time_skips(self):
        """From each notes file's "Off-screen life" (time_skip.py reads it)."""
        expected = {"Bonnie": "Mustang", "Maddie": "Lake Osceola", "Malik": "football facilities"}
        for name, words in expected.items():
            routine = self.conv.profile(name).get("routine") or ""
            self.assertIn(words, routine, name)
            self.assertNotIn("ankle", routine.lower(), name)


class MoodCauseTests(unittest.TestCase):
    """Live, dec10a: "angry, because Maddie leans against the backboard,
    crossing her ankles so she can glare at Eric..."."""

    GLARE = ("*Maddie leans against the backboard, crossing her ankles so she can glare at Eric like he just "
             "stole her cleats.*")

    def mood(self, *messages, events=()):
        state = CharacterState(PEOPLE, ERIC)
        state.update_moods(list(events), list(messages), 1)
        return state, state.state["moods"]["Maddie"]

    def test_what_was_said_to_them(self):
        _, mood = self.mood(message("Eric", "Bonnie had you there.", "user"), message("Maddie", self.GLARE))
        self.assertEqual((mood["mood"], mood["cause"]), ("angry", 'Eric said "Bonnie had you there."'))

    def test_the_checked_event_when_there_is_one(self):
        _, mood = self.mood(message("Maddie", self.GLARE), events=[event("mocked", "Bonnie", "Maddie")])
        self.assertEqual(mood["cause"], "Bonnie mocked Maddie")

    def test_nothing_to_go_on_gives_no_reason(self):
        state, mood = self.mood(message("Maddie", self.GLARE))
        self.assertEqual(mood["cause"], "")
        self.assertNotIn("because", state.block("Maddie"))
        self.assertIn("mood: angry", state.describe("Maddie"))

    def test_words_they_did_not_hear_are_not_the_reason(self):
        said = {**message("Eric", "She had you there.", "user"), "perception": {"audience": {"Bonnie": "full"}}}
        _, mood = self.mood(said, message("Maddie", self.GLARE))
        self.assertEqual(mood["cause"], "")


if __name__ == "__main__":
    unittest.main()
