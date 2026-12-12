"""Offline tests for the context budget (4.1) and relationship state (4.2)."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

import context_budget  # noqa: E402
from relationships import (  # noqa: E402
    FADE_MESSAGES, TENSION_FADE, WINDOW_CAP, WINDOW_MESSAGES, Relationships, band, baseline,
)
from story_pack import STORIES_DIR, StoryPackError, load_pack  # noqa: E402
from test_persistence import EngineTestCase  # noqa: E402


def message(speaker, text, number=0):
    return {"id": number, "speaker": speaker, "segments": [{"type": "dialogue", "text": text}]}


# ----- 4.1 context budget ------------------------------------------------------

class ContextBudgetTests(unittest.TestCase):
    def setUp(self):
        self.history = [message("Alex", f"Line {i} " + "word " * 40, i) for i in range(50)]

    def test_window_keeps_newest_messages_within_budget(self):
        kept, omitted = context_budget.recent_window(self.history, 300)
        self.assertEqual(kept[-1]["id"], 49)
        self.assertEqual(len(kept) + omitted, 50)
        used = sum(context_budget.estimate_tokens(context_budget.render_entry(e)) + 1 for e in kept)
        self.assertLessEqual(used, 300)

    def test_window_keeps_a_minimum(self):
        kept, _ = context_budget.recent_window(self.history, 1)
        self.assertEqual(len(kept), context_budget.MIN_MESSAGES)

    def test_transcript_says_what_was_left_out(self):
        text = context_budget.transcript(self.history, 300)
        self.assertIn("earlier messages are not shown", text)
        self.assertNotIn("Line 0 ", text)
        self.assertIn("Line 49 ", text)

    def test_no_budget_means_everything(self):
        text = context_budget.transcript(self.history)
        self.assertIn("Line 0 ", text)
        self.assertNotIn("not shown", text)

    def test_budget_shrinks_with_the_rest_of_the_prompt(self):
        window = int(context_budget.NUM_CTX * context_budget.CHARS_PER_TOKEN)  # the context, in characters
        small = context_budget.transcript_budget("x" * 100, 500)
        big_prompt = context_budget.transcript_budget("x" * int(window * 0.8), 500)
        self.assertEqual(small, context_budget.CHARACTER_TRANSCRIPT_TOKENS)
        self.assertLess(big_prompt, small)
        self.assertEqual(context_budget.transcript_budget("x" * window * 2, 500), 0)

    def test_warning_near_the_limit(self):
        window = int(context_budget.NUM_CTX * context_budget.CHARS_PER_TOKEN)
        with self.assertLogs("story_engine.context", level="WARNING"):
            self.assertFalse(context_budget.check_fits("Alex", "x" * int(window * 0.95), 500))
        self.assertTrue(context_budget.check_fits("Alex", "x" * 1000, 500))


class ContextEngineTests(EngineTestCase):
    def test_long_story_is_windowed_in_character_and_router_prompts(self):
        for i in range(60):
            self.say(f"Message number {i}. " + "Filler words to make it long. " * 25, "Alex")
        _, character_prompt, _ = self.models.turn_prompts[-1]
        self.assertIn("earlier messages are not shown", character_prompt)
        self.assertNotIn("Message number 0.", character_prompt)
        self.assertIn("Message number 59.", character_prompt)
        transcript = character_prompt.split("CURRENT SCENE STATE")[0]
        self.assertLess(context_budget.estimate_tokens(transcript),
                        context_budget.CHARACTER_TRANSCRIPT_TOKENS + 200)


# ----- 4.2 relationships: arithmetic -------------------------------------------

CAST = [
    {"name": "Bonnie", "values": ["Winning"], "fears": ["Losing"], "relationships": {
        "Maddie": {"trust": -1, "warmth": -1, "respect": 2, "familiarity": 80, "note": "Rival."},
        "Malik": {"trust": 2, "warmth": 2, "attraction": 2, "familiarity": 60, "note": "Boyfriend."},
    }},
    {"name": "Maddie", "relationships": {"Bonnie": {"trust": -1, "note": "Rival."}}},
    {"name": "Malik"},
]
USER = {"name": "Eric"}


def event(actor, target, kind, matters=1, public=True, reason=""):
    return {"actor": actor, "target": target, "type": kind, "matters": matters,
            "public": public, "reason": reason}


class RelationshipArithmeticTests(unittest.TestCase):
    def setUp(self):
        self.r = Relationships(CAST, USER)

    def test_bands(self):
        self.assertEqual([band(v) for v in (-100, -60, -59, -20, -19, 0, 19, 20, 59, 60, 100)],
                         [-2, -2, -1, -1, 0, 0, 0, 1, 1, 2, 2])

    def test_baselines_from_cards(self):
        self.assertEqual(self.r.value("Bonnie", "Maddie", "respect"), 75)
        self.assertEqual(self.r.value("Bonnie", "Maddie", "familiarity"), 80)
        self.assertEqual(self.r.value("Maddie", "Bonnie", "familiarity"), 40)   # entry, no familiarity
        self.assertEqual(self.r.value("Malik", "Bonnie", "familiarity"), 0)     # no entry
        self.assertEqual(baseline(None)["trust"], 0)

    def test_only_ai_characters_have_views(self):
        self.assertTrue(self.r.tracks("Bonnie", "Eric"))
        self.assertFalse(self.r.tracks("Eric", "Bonnie"))
        self.r.apply_event(event("Bonnie", "Eric", "mocked"))
        self.assertEqual(self.r.state["pairs"].get("Eric>Bonnie"), None)

    def test_target_view_of_actor_changes(self):
        self.r.apply_event(event("Maddie", "Bonnie", "mocked"))
        self.assertEqual(self.r.value("Bonnie", "Maddie", "warmth"), -45)
        self.assertEqual(self.r.value("Bonnie", "Maddie", "tension"), 8)
        self.assertEqual(self.r.value("Maddie", "Bonnie", "warmth"), 0)   # unchanged

    def test_matters_scales_the_change(self):
        self.r.apply_event(event("Maddie", "Bonnie", "mocked", matters=2))
        self.assertEqual(self.r.value("Bonnie", "Maddie", "tension"), 16)
        r = Relationships(CAST, USER)
        r.apply_event(event("Maddie", "Bonnie", "mocked", matters=0))
        self.assertEqual(r.value("Bonnie", "Maddie", "tension"), 0)
        self.assertEqual(r.value("Bonnie", "Maddie", "familiarity"), 82)  # still got to know them

    def test_witnesses_update_at_half_strength_only_if_public_and_big(self):
        self.r.apply_event(event("Maddie", "Bonnie", "mocked", matters=2), witnesses=["Malik", "Bonnie", "Maddie"])
        self.assertEqual(self.r.value("Malik", "Maddie", "tension"), 8)
        self.assertEqual(self.r.value("Malik", "Maddie", "warmth"), -5)
        r = Relationships(CAST, USER)
        r.apply_event(event("Maddie", "Bonnie", "mocked", matters=2, public=False), witnesses=["Malik"])
        self.assertEqual(r.value("Malik", "Maddie", "tension"), 0)
        # A passing jab (matters 1) doesn't move the room.
        r = Relationships(CAST, USER)
        r.apply_event(event("Maddie", "Bonnie", "mocked"), witnesses=["Malik"])
        self.assertEqual(r.value("Malik", "Maddie", "tension"), 0)
        self.assertEqual(r.value("Bonnie", "Maddie", "tension"), 8)

    def test_teamed_up_changes_both_views(self):
        self.r.apply_event(event("Bonnie", "Maddie", "teamed_up"))
        self.assertEqual(self.r.value("Maddie", "Bonnie", "warmth"), 5)
        self.assertEqual(self.r.value("Bonnie", "Maddie", "warmth"), -35)
        self.assertEqual(self.r.value("Bonnie", "Maddie", "respect"), 79)

    def test_attraction_only_where_the_card_sets_it(self):
        self.r.apply_event(event("Malik", "Bonnie", "flirted"))
        self.r.apply_event(event("Eric", "Maddie", "flirted"))
        # 75 + 8, held to familiarity (60) + 20.
        self.assertEqual(self.r.value("Bonnie", "Malik", "attraction"), 80)
        self.assertEqual(self.r.value("Maddie", "Eric", "attraction"), 0)

    def test_per_day_cap(self):
        for _ in range(5):
            self.r.apply_event(event("Maddie", "Bonnie", "betrayed", matters=2))
        self.assertEqual(self.r.value("Bonnie", "Maddie", "warmth"), -40 - WINDOW_CAP)
        self.r.advance(days=1)        # a new day: the cap resets
        self.r.apply_event(event("Maddie", "Bonnie", "betrayed", matters=2))
        self.assertEqual(self.r.value("Bonnie", "Maddie", "warmth"), -40 - WINDOW_CAP - 12)

    def test_tension_can_spike_past_the_cap(self):
        self.r.apply_event(event("Maddie", "Bonnie", "betrayed", matters=2))
        self.r.apply_event(event("Maddie", "Bonnie", "betrayed", matters=2))
        self.assertEqual(self.r.value("Bonnie", "Maddie", "tension"), 48)
        self.r.advance(days=1)
        self.assertEqual(self.r.value("Bonnie", "Maddie", "tension"), 48 - TENSION_FADE)

    def test_cap_also_resets_after_many_messages(self):
        for _ in range(3):
            self.r.apply_event(event("Eric", "Malik", "helped", matters=2))
        before = self.r.value("Malik", "Eric", "trust")
        self.r.advance(messages=WINDOW_MESSAGES)
        self.r.apply_event(event("Eric", "Malik", "helped", matters=2))
        self.assertGreater(self.r.value("Malik", "Eric", "trust"), before)

    def test_strangers_cant_become_close_fast(self):
        for _ in range(3):
            self.r.advance(days=1)
            self.r.apply_event(event("Eric", "Malik", "helped", matters=2))
        # Three days of big help from a stranger: +16 a day, but held to
        # familiarity + 20 (familiarity grows 2 an event, counted before it).
        self.assertEqual(self.r.value("Malik", "Eric", "familiarity"), 6)
        self.assertEqual(self.r.value("Malik", "Eric", "warmth"), 24)

    def test_cap_never_lowers_a_card_value(self):
        # Bonnie trusts Malik (75) far beyond their familiarity + 20 (80): fine.
        self.r.apply_event(event("Malik", "Bonnie", "helped"))
        self.assertGreaterEqual(self.r.value("Bonnie", "Malik", "trust"), 75)

    def test_tension_fades_with_messages(self):
        self.r.apply_event(event("Maddie", "Bonnie", "mocked", matters=2))
        self.r.advance(messages=FADE_MESSAGES - 1)
        self.assertEqual(self.r.value("Bonnie", "Maddie", "tension"), 16)
        self.r.advance(messages=1)
        self.assertEqual(self.r.value("Bonnie", "Maddie", "tension"), 16 - TENSION_FADE)
        self.r.advance(days=5)
        self.assertEqual(self.r.value("Bonnie", "Maddie", "tension"), 0)

    def test_persuasion(self):
        self.r.apply_persuasion([("Bonnie", "Eric", "convinced")])
        self.assertEqual(self.r.value("Bonnie", "Eric", "trust"), 6)
        self.r.apply_persuasion([("Maddie", "Eric", "pressured")])
        self.assertEqual(self.r.value("Maddie", "Eric", "trust"), -5)
        self.assertEqual(self.r.value("Maddie", "Eric", "tension"), 10)
        self.assertIn("worn down", self.r.reasons("Maddie", "Eric")[0])
        # A reluctant yes, fairly argued, earns respect and costs no trust.
        self.r.apply_persuasion([("Malik", "Eric", "reluctant")])
        self.assertEqual(self.r.value("Malik", "Eric", "trust"), 0)
        self.assertGreater(self.r.value("Malik", "Eric", "respect"), 0)

    def test_reasons_keep_the_last_two(self):
        for reason in ("one", "two", "three"):
            self.r.apply_event(event("Maddie", "Bonnie", "mocked", reason=reason))
        self.assertEqual(self.r.reasons("Bonnie", "Maddie"), ["two (day 1)", "three (day 1)"])

    def test_snapshot_is_independent(self):
        snap = self.r.snapshot()
        self.r.apply_event(event("Maddie", "Bonnie", "mocked"))
        self.r.restore(snap)
        self.assertEqual(self.r.value("Bonnie", "Maddie", "tension"), 0)


class RelationshipWordsTests(unittest.TestCase):
    def setUp(self):
        self.r = Relationships(CAST, USER)

    def test_describe_view(self):
        self.assertEqual(self.r.describe_view("Bonnie", "Maddie"),
                         "doesn't trust, dislikes, rates very highly, knows inside out")
        self.assertEqual(self.r.describe_view("Malik", "Eric"), "barely knows")

    def test_tension_and_shifts_show(self):
        self.r.apply_event(event("Maddie", "Bonnie", "betrayed", matters=2))
        self.r.apply_event(event("Maddie", "Bonnie", "betrayed", matters=2))
        text = self.r.describe_view("Bonnie", "Maddie")
        self.assertIn("tense right now", text)
        self.assertIn("cooler than at the start", text)

    def test_feelings_block(self):
        self.r.apply_event(event("Maddie", "Bonnie", "mocked", reason="Maddie mocked Bonnie's sprint"))
        block = self.r.feelings_block("Bonnie", ["Maddie", "Eric", "Nobody"])
        self.assertIn("BONNIE'S FEELINGS RIGHT NOW", block)
        self.assertIn("- Maddie:", block)
        self.assertIn("Recently: Maddie mocked Bonnie's sprint (day 1).", block)
        self.assertIn("- Eric: barely knows.", block)
        self.assertNotIn("Nobody", block)

    def test_router_note_lists_tension(self):
        self.assertEqual(self.r.router_note(["Bonnie"], ["Maddie"]), "")
        self.r.apply_event(event("Maddie", "Bonnie", "betrayed", matters=2))
        self.r.apply_event(event("Maddie", "Bonnie", "mocked", matters=2))
        self.assertIn("Bonnie is tense with Maddie", self.r.router_note(["Bonnie"], ["Maddie", "Bonnie"]))

    def test_matrix(self):
        text = self.r.describe("Bonnie")
        self.assertIn("-> Maddie:", text)
        self.assertIn("attraction", text.split("-> Malik:")[1])
        self.assertNotIn("attraction", text.split("-> Maddie:")[1].split("-> Malik:")[0])


class EventValidationTests(unittest.TestCase):
    def setUp(self):
        self.r = Relationships(CAST, USER)

    def detect(self, events):
        return self.r.detect_events([message("Maddie", "Hi")], [], ["Bonnie"],
                                    lambda s, p: json.dumps({"events": events}))

    def test_bad_events_are_dropped(self):
        events = self.detect([
            {"actor": "maddie", "target": "Bonnie", "type": "Mocked"},        # kept, names fixed
            {"actor": "Coach", "target": "Bonnie", "type": "mocked"},         # unknown person
            {"actor": "Maddie", "target": "Maddie", "type": "mocked"},        # same person
            {"actor": "Maddie", "target": "Bonnie", "type": "hugged"},        # not an event type
            "nonsense",
        ])
        # "quote", "ambiguous" and "sore_spot" are the model's reading, which
        # verify() checks against the messages (Python-first, Dec 7).
        self.assertEqual(events, [{"actor": "Maddie", "target": "Bonnie", "type": "mocked",
                                   "public": True, "matters": 1, "reason": "",
                                   "quote": "", "ambiguous": False, "sore_spot": False, "about": ""}])

    def test_bad_json_means_no_events(self):
        self.assertEqual(self.r.detect_events([message("Maddie", "Hi")], [], [], lambda s, p: "oops"), [])

    def test_reason_loses_its_full_stop(self):
        events = self.detect([{"actor": "Eric", "target": "Bonnie", "type": "helped",
                               "reason": "Eric gave Bonnie an ice pack."}])
        self.assertEqual(events[0]["reason"], "Eric gave Bonnie an ice pack")

    def test_old_names_map_onto_the_short_list(self):
        events = self.detect([
            {"actor": "Maddie", "target": "Bonnie", "type": "humiliated_publicly", "matters": 1},
            {"actor": "Malik", "target": "Bonnie", "type": "defended"},
            {"actor": "Eric", "target": "Bonnie", "type": "kept_promise"},     # memory.py's job
        ])
        self.assertEqual([(e["type"], e["matters"]) for e in events], [("mocked", 2), ("helped", 1)])

    def entry(self, speaker, *parts):
        return {"speaker": speaker, "segments": [
            {"type": "narration" if p.startswith("*") else "dialogue", "text": p.strip("*")} for p in parts]}

    def test_users_narration_is_its_own_scene_block(self):
        prompts = []
        self.r.detect_events([self.entry("Eric", "*Maddie sets up Bonnie's goal.*", "Nice!")], [], ["Bonnie"],
                             lambda s, p: prompts.append((s, p)) or '{"events": []}')
        self.assertIn("SCENE:\n*Maddie sets up Bonnie's goal.*\n\nEric:\nNice!", prompts[0][1])
        self.assertIn("SCENE lines describe what happens", prompts[0][0])

    def test_outcomes_from_the_users_narration(self):
        goal = [self.entry("Eric", "*Maddie slips the ball inside and Bonnie scores.*", "That's the move.")]
        reply = {"events": [
            {"actor": "Maddie", "target": "Bonnie", "type": "teamed_up", "reason": "Maddie set up Bonnie's goal"},
            {"actor": "Malik", "target": "Bonnie", "type": "impressed"},      # not named in the narration
            {"actor": "Maddie", "target": "Bonnie", "type": "mocked"},        # not an outcome type
        ]}
        events = self.r.detect_outcomes(goal, [], lambda s, p: json.dumps(reply))
        self.assertEqual([(e["actor"], e["type"]) for e in events], [("Maddie", "teamed_up")])

    def test_outcomes_call_only_when_the_narration_names_the_cast(self):
        calls = []
        ask = lambda s, p: calls.append(p) or '{"events": []}'   # noqa: E731
        self.r.detect_outcomes([self.entry("Eric", "*The whistle goes.*", "Again!")], [], ask)
        self.r.detect_outcomes([self.entry("Maddie", "*Maddie scores.*")], [], ask)      # a contest takes two
        self.assertEqual(calls, [])

    def test_outcomes_from_a_characters_own_narration(self):
        # Dec 9 (task 8d): a competition scene's replies gave banter only,
        # since only the user's narrated plays were read for outcomes.
        prompts = []

        def ask(system, prompt):
            prompts.append(prompt)
            return json.dumps({"events": [
                {"actor": "Bonnie", "target": "Maddie", "type": "beat_fairly", "reason": "Bonnie won the ball"},
                {"actor": "Maddie", "target": "Eric", "type": "beat_fairly"},      # never the user's result
                {"actor": "Malik", "target": "Maddie", "type": "impressed"},       # not in the sentence
                {"actor": "Bonnie", "target": "Maddie", "type": "teased"},         # not an outcome type
            ]})
        reply = self.entry("Bonnie", "*She beats Maddie to the loose ball and grins.*", "Too slow, Roberts.")
        [found] = self.r.detect_outcomes([reply], [], ask)
        self.assertEqual((found["actor"], found["target"], found["type"]), ("Bonnie", "Maddie", "beat_fairly"))
        self.assertEqual((found["evidence"], found["said_by"], found["narrated"]),
                         ("She beats Maddie to the loose ball and grins.", "Bonnie", True))
        self.assertIn("Bonnie beats Maddie to the loose ball", prompts[0])    # "She" is the speaker
        # No contest word, or nobody else in it: no call.
        prompts.clear()
        self.r.detect_outcomes([self.entry("Bonnie", "*She rolls her eyes at Maddie.*")], [], ask)
        self.r.detect_outcomes([self.entry("Maddie", "*Maddie scores, then jogs back.*")], [], ask)
        self.assertEqual(prompts, [])

    def test_batch_merges_outcomes_without_doubles(self):
        goal = [self.entry("Eric", "*Maddie slips the ball inside and Bonnie scores.*")]
        outcome = {"actor": "Maddie", "target": "Bonnie", "type": "teamed_up"}
        same_reversed = {"actor": "Bonnie", "target": "Maddie", "type": "teamed_up"}
        report = self.r.process_batch(goal, [], ["Bonnie", "Maddie"],
                                      lambda s, p: json.dumps({"events": [same_reversed]}),
                                      ask_outcomes=lambda s, p: json.dumps({"events": [outcome]}))
        self.assertEqual([(e["actor"], e["type"]) for e in report["events"]], [("Maddie", "teamed_up")])
        self.assertEqual(self.r.value("Maddie", "Bonnie", "warmth"), 5)

    def test_a_request_is_not_an_event(self):
        events = self.detect([
            {"actor": "Eric", "target": "Bonnie", "type": "helped",
             "reason": "Eric told Bonnie to apologize and restart the drill"},
            {"actor": "Eric", "target": "Maddie", "type": "praised",
             "reason": "Eric told Maddie her sprint numbers were the best"},
        ])
        self.assertEqual([e["target"] for e in events], ["Maddie"])

    def test_at_most_four_events(self):
        events = self.detect([{"actor": "Maddie", "target": "Bonnie", "type": "teased"}] * 6)
        self.assertEqual(len(events), 4)

    def test_matters_is_clamped(self):
        events = self.detect([{"actor": "Maddie", "target": "Bonnie", "type": "mocked", "matters": 9}])
        self.assertEqual(events[0]["matters"], 2)


# ----- 4.2 relationships: in the engine ------------------------------------------

HELPED = {"actor": "Eric", "target": "Alex", "type": "helped", "public": True, "matters": 2,
          "reason": "Eric carried Alex's bag"}


class RelationshipEngineTests(EngineTestCase):
    def state(self, conv=None):
        return (conv or self.conv).relationships.snapshot()

    def test_events_apply_after_the_batch_and_are_saved(self):
        self.models.relationship_events = [[HELPED]]
        self.say("*Eric carries Alex's bag.*", "Alex", "Jordan")
        self.assertEqual(self.conv.relationships.value("Alex", "Eric", "trust"), 16)
        self.assertEqual(self.conv.relationships.value("Jordan", "Eric", "trust"), 8)   # witness
        rows = self.rows()
        self.assertEqual(rows[-1]["relationship_state"], self.state())
        self.assertNotEqual(rows[0]["relationship_state"], self.state())   # user row: before
        prompt = self.models.relationship_prompts[0]
        self.assertIn("NEW MESSAGES", prompt)
        self.assertIn("carries Alex's bag", prompt.split("NEW MESSAGES")[1])

    def test_reopened_conversation_keeps_the_state(self):
        self.models.relationship_events = [[HELPED]]
        self.say("*Eric carries Alex's bag.*", "Alex")
        self.assertEqual(self.state(self.open()), self.state())

    def test_undo_restores_relationships(self):
        self.say("Hello.", "Alex")
        before = self.state()
        self.models.relationship_events = [[HELPED]]
        self.say("*Eric carries Alex's bag.*", "Alex")
        self.assertNotEqual(self.state(), before)
        self.conv.undo_last_turn()
        self.assertEqual(self.state(), before)

    def test_retry_recounts_the_user_message_once(self):
        self.models.relationship_events = [[HELPED]]
        self.say("*Eric carries Alex's bag.*", "Alex")
        after_first = self.state()
        self.models.relationship_events = [[HELPED]]
        self.models.route_queue = ["Alex"]
        self.conv.retry()
        self.assertEqual(self.conv.relationships.value("Alex", "Eric", "trust"), 16)
        self.assertEqual(self.state(), after_first)
        # The retried batch was shown the user's message again.
        self.assertIn("carries Alex's bag", self.models.relationship_prompts[-1].split("NEW MESSAGES")[1])

    def test_retry_without_replies_does_not_double_count(self):
        self.models.relationship_events = [[HELPED]]
        self.say("*Eric carries Alex's bag.*")          # nobody replies
        self.models.relationship_events = [[]]
        self.models.route_queue = ["Alex"]
        self.conv.retry()
        self.assertEqual(self.conv.relationships.value("Alex", "Eric", "trust"), 16)
        self.assertNotIn("carries Alex's bag", self.models.relationship_prompts[-1].split("NEW MESSAGES")[1])

    def test_continue_counts_only_its_own_batch(self):
        self.say("*Eric carries Alex's bag.*", "Alex")
        self.models.route_queue = ["Jordan"]
        self.conv.continue_conversation()
        new_part = self.models.relationship_prompts[-1].split("NEW MESSAGES")[1]
        self.assertNotIn("carries Alex's bag", new_part)
        self.assertIn("Jordan", new_part)

    def test_fork_copies_relationships(self):
        self.models.relationship_events = [[HELPED]]
        self.say("*Eric carries Alex's bag.*", "Alex")
        fork = self.open(self.conv.fork())
        self.assertEqual(self.state(fork), self.state())

    def test_feelings_reach_the_next_turn_prompt(self):
        self.models.relationship_events = [[HELPED]]
        self.say("*Eric carries Alex's bag.*", "Alex")
        self.say("Thanks for earlier.", "Alex")
        _, prompt, _ = self.models.turn_prompts[-1]
        self.assertIn("ALEX'S FEELINGS RIGHT NOW", prompt)
        self.assertIn("- Eric:", prompt)
        self.assertIn("Eric carried Alex's bag (day 1)", prompt)

    def test_agency_reads_live_trust(self):
        self.assertEqual(self.conv.agency.trust("Alex", "Eric"), 0)
        self.models.relationship_events = [[HELPED]]
        self.say("*Eric carries Alex's bag.*", "Alex")
        self.assertEqual(self.conv.agency.trust("Alex", "Eric"), 0)    # 16: still neutral
        self.models.relationship_events = [[dict(HELPED, type="kept_secret")]]
        self.conv.relationships.advance(days=1)
        self.say("*Eric keeps Alex's secret.*", "Alex")
        self.assertEqual(self.conv.agency.trust("Alex", "Eric"), 1)

    def test_tension_reaches_the_router(self):
        # verify() holds an event nothing in the messages shows at half
        # strength (Python-first, Dec 7), so the betrayal is said out loud.
        self.models.scripted["Jordan"] = ['"I told Coach your secret, Alex. Deal with it."']
        insult = {"actor": "Jordan", "target": "Alex", "type": "humiliated_publicly", "matters": 2}
        betrayal = {"actor": "Jordan", "target": "Alex", "type": "betrayed", "matters": 2,
                    "quote": "I told Coach your secret, Alex."}
        self.models.relationship_events = [[insult, betrayal]]
        self.say("Go on then.", "Jordan")
        self.say("Well?", "Alex")
        self.assertIn("Alex is tense with Jordan", self.models.router_prompts[-1])


class TrackingOffTests(EngineTestCase):
    STORY_SETTINGS = {"relationships": {"track": False, "pace": "normal"}}

    def test_no_relationship_calls_when_off(self):
        self.say("Hello.", "Alex")
        self.assertEqual(self.models.relationship_prompts, [])
        _, prompt, _ = self.models.turn_prompts[-1]
        self.assertNotIn("FEELINGS RIGHT NOW", prompt)


class LoaderTests(unittest.TestCase):
    def test_pitch_rivals_has_extended_relationships(self):
        pack = load_pack(STORIES_DIR / "pitch_rivals")
        bonnie = next(c for c in pack["characters"] if c["name"] == "Bonnie")
        self.assertIn("respect", bonnie["relationships"]["Maddie"])
        self.assertIn("familiarity", bonnie["relationships"]["Maddie"])
        self.assertEqual(pack["settings"]["relationships"], {"track": True, "pace": "normal"})
        malik = next(c for c in pack["characters"] if c["name"] == "Malik")
        self.assertEqual(malik["relationships"]["Maddie"]["attraction"], 0)   # tracked, starts neutral

    def test_bad_values_are_rejected(self):
        from story_pack import _load_relationships, _relationship_settings
        with self.assertRaises(StoryPackError):
            _load_relationships({"A": {"warmth": 3}}, "card")
        with self.assertRaises(StoryPackError):
            _load_relationships({"A": {"familiarity": 101}}, "card")
        with self.assertRaises(StoryPackError):
            _relationship_settings({"pace": "glacial"}, "story.json")
        self.assertEqual(_load_relationships({"A": {"note": "x"}}, "card"), {"A": {"trust": 0, "note": "x"}})


if __name__ == "__main__":
    unittest.main()
