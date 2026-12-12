"""Offline tests for keeping card changes current (merging), /bake, and how
characters develop in one playthrough (character_arcs.py)."""

import datetime
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

from card_edits import (  # noqa: E402
    CardEditError,
    apply_changes,
    bake_card,
    effective_card,
    pinned_texts,
    propose_evolution,
    read_card,
    record_changes,
)
from character_arcs import add_changes, evolve_profile, remembered_lines  # noqa: E402
from test_card_edits import CARD, card_with, fake  # noqa: E402
from test_persistence import CAST, USER, EngineTestCase  # noqa: E402

DAY = datetime.date(2026, 12, 6)


class MergeTests(unittest.TestCase):
    """A change to text an earlier change put in updates that entry."""

    def setUp(self):
        self.path = Path(tempfile.mkdtemp()) / "bonnie.json"
        self.path.write_text(json.dumps(card_with(
            {"id": 1, "by": "engine", "pinned": False, "field": "relationships.Maddie",
             "text": "Distrusts Maddie's motives.", "reason": "The locker room.", "date": "2026-12-01"},
        )), encoding="utf-8")

    def record(self, *changes):
        return record_changes(self.path, list(changes), today=DAY)

    def test_replace_updates_the_earlier_entry(self):
        before = effective_card(read_card(self.path))[0]
        ids = self.record({"by": "engine", "pinned": False, "field": "relationships.Maddie",
                           "action": "replace", "old": "Distrusts Maddie's motives.",
                           "text": "Grudgingly respects Maddie.", "reason": "The sprint."})
        data = read_card(self.path)
        self.assertEqual(ids, [1])
        self.assertEqual(len(data["changes"]), 1)
        entry = data["changes"][0]
        self.assertEqual((entry["id"], entry["text"], entry["reason"], entry["date"]),
                         (1, "Grudgingly respects Maddie.", "The sprint.", "2026-12-06"))
        note = effective_card(data)[0]["relationships"]["Maddie"]["note"]
        self.assertEqual(note, "Rivals since preseason. Grudgingly respects Maddie.")
        self.assertNotEqual(before["relationships"]["Maddie"]["note"], note)

    def test_removing_added_text_removes_the_entry(self):
        ids = self.record({"field": "relationships.Maddie", "action": "remove",
                           "old": "Distrusts Maddie's motives."})
        self.assertEqual(ids, [None])
        data = read_card(self.path)
        self.assertEqual(data["changes"], [])
        self.assertEqual(effective_card(data)[0]["relationships"]["Maddie"]["note"], "Rivals since preseason.")

    def test_your_edit_of_an_engine_change_becomes_yours(self):
        self.record({"field": "relationships.Maddie", "action": "replace",
                     "old": "Distrusts", "text": "Questions", "reason": "your note"})
        entry = read_card(self.path)["changes"][0]
        self.assertEqual((entry["by"], entry["pinned"]), ("user", True))
        self.assertEqual(entry["text"], "Questions Maddie's motives.")

    def test_second_rewrite_of_written_text_keeps_one_entry(self):
        old = "Coasts on anything that bores her."
        self.record({"field": "personality", "action": "replace", "old": old, "text": "Works hard when bored."})
        self.record({"field": "personality", "action": "replace", "old": "Works hard when bored.",
                     "text": "Works hardest when nobody is watching."})
        data = read_card(self.path)
        rewrites = [c for c in data["changes"] if c["field"] == "personality"]
        self.assertEqual(len(rewrites), 1)
        self.assertEqual((rewrites[0]["old"], rewrites[0]["text"]), (old, "Works hardest when nobody is watching."))
        self.assertEqual(data["personality"], CARD["personality"])      # written text untouched
        self.assertIn("Works hardest when nobody is watching.", effective_card(data)[0]["personality"])

    def test_unrelated_change_is_appended(self):
        ids = self.record({"field": "fears", "text": "Deep water."})
        self.assertEqual(ids, [2])
        self.assertEqual(len(read_card(self.path)["changes"]), 2)

    def test_engine_never_merges_into_your_pinned_change(self):
        data = card_with({"id": 1, "field": "fears", "text": "Deep water, since a rafting trip."})
        self.path.write_text(json.dumps(data), encoding="utf-8")
        self.record({"by": "engine", "pinned": False, "field": "fears", "action": "replace",
                     "old": "Deep water", "text": "Open water"})
        data = read_card(self.path)
        self.assertEqual(data["changes"][0]["text"], "Deep water, since a rafting trip.")
        card, warnings = effective_card(data)
        self.assertIn("Deep water, since a rafting trip.", card["fears"])
        self.assertIn("pinned", warnings[0])


class PinnedListTests(unittest.TestCase):
    def test_top_level_pins_are_protected(self):
        data = card_with({"by": "engine", "field": "fears", "action": "remove",
                          "old": "Finishing second to Maddie."},
                         pinned=["Finishing second to Maddie."])
        self.assertEqual(pinned_texts(data), ["Finishing second to Maddie."])
        card, warnings = effective_card(data)
        self.assertEqual(card["fears"], ["Finishing second to Maddie."])
        self.assertIn("pinned", warnings[0])
        self.assertNotIn("pinned", card)


class BakeTests(unittest.TestCase):
    def test_bake_folds_changes_into_the_written_fields(self):
        data = card_with(
            {"id": 1, "field": "fears", "text": "Deep water."},
            {"id": 2, "by": "engine", "pinned": False, "field": "personality", "action": "replace",
             "old": "Coasts on anything that bores her.", "text": "Works hardest when bored."},
            inbox=["later"],
        )
        baked, differences = bake_card(data)
        self.assertEqual(effective_card(baked)[0], effective_card(data)[0])   # the model sees no change
        self.assertEqual(baked["changes"], [])
        self.assertEqual(baked["inbox"], ["later"])
        self.assertEqual(baked["pinned"], ["Deep water."])
        self.assertIn("Works hardest when bored.", baked["personality"])
        self.assertEqual(sorted(field for field, _, _ in differences), ["fears", "personality"])
        self.assertEqual(list(baked)[:2], list(data)[:2])                 # key order kept

    def test_bake_refuses_when_a_change_no_longer_fits(self):
        data = card_with({"id": 7, "field": "fears", "action": "remove", "old": "Spiders."})
        with self.assertRaises(CardEditError) as caught:
            bake_card(data)
        self.assertIn("change #7", str(caught.exception))

    def test_bake_with_a_playthrough(self):
        arc = [{"id": 1, "by": "engine", "pinned": False, "field": "relationships.Maddie",
                "text": "Has started trading notes with Maddie."}]
        baked, _ = bake_card(card_with(), arc)
        self.assertIn("trading notes", baked["relationships"]["Maddie"]["note"])
        # That playthrough's changes are then already in the card: no repeats.
        again, warnings = apply_changes(effective_card(baked)[0], arc, lenient=True)
        self.assertEqual(warnings, [])
        self.assertEqual(again["relationships"]["Maddie"]["note"].count("trading notes"), 1)

    def test_dropped_pin_is_not_kept(self):
        data = card_with({"id": 1, "field": "fears", "text": "Deep water."},
                         {"id": 2, "field": "fears", "action": "remove", "old": "Deep water."})
        baked, _ = bake_card(data)
        self.assertNotIn("pinned", baked)


class ArcHelperTests(unittest.TestCase):
    def test_add_changes_merges_and_evolve_profile_applies(self):
        card = {"name": "Alex", "personality": "Outgoing.", "fears": [], "pinned": []}
        first = add_changes(card, [], [{"by": "engine", "field": "fears", "text": "Being left out."}], DAY)
        second = add_changes(card, first, [{"by": "engine", "field": "fears", "action": "replace",
                                            "old": "Being left out.", "text": "Being left behind."}], DAY)
        self.assertEqual(len(second), 1)
        profile, warnings = evolve_profile(card, second)
        self.assertEqual((profile["fears"], warnings), (["Being left behind."], []))
        self.assertEqual(card["fears"], [])          # the card itself is untouched

    def test_remembered_lines_pick_what_they_know(self):
        memories = [
            {"id": 1, "text": "Low.", "importance": 1, "story_day": 0, "knowers": ["Alex"]},
            {"id": 2, "text": "Secret.", "importance": 5, "story_day": 2, "knowers": ["Jordan"]},
            {"id": 3, "text": "Big.", "importance": 4, "story_day": 1, "knowers": ["Alex", "Jordan"]},
        ]
        self.assertEqual(remembered_lines(memories, "Alex", limit=1), ["Day 2: Big."])
        self.assertEqual(remembered_lines(memories, "Alex"), ["Day 1: Low.", "Day 2: Big."])

    def test_evolve_prompt_has_the_original_card_and_memories(self):
        ask = fake({"changes": []})
        current = {**CARD, "personality": "Changed."}
        propose_evolution(current, [], [], ["Bonnie"], ask=ask, original=CARD, memories=["Day 1: X."])
        prompt = ask.calls[0]
        self.assertIn("ORIGINAL CARD", prompt)
        self.assertIn("WHAT BONNIE REMEMBERS FROM EARLIER:\n- Day 1: X.", prompt)
        propose_evolution(CARD, [], [], ask=ask, original=CARD)
        self.assertNotIn("ORIGINAL CARD", ask.calls[1])   # nothing has changed yet


class PlaythroughTests(EngineTestCase):
    ADD = {"by": "engine", "pinned": False, "field": "personality",
           "text": "Has started covering for Jordan.", "reason": "The cafe."}

    def system_prompt_for(self, name):
        return next(s for s, p, _ in reversed(self.models.turn_prompts) if f"Write {name}'s next turn" in p)

    def test_accepted_change_reaches_the_next_turn(self):
        self.say("Hi", "Alex")
        self.conv.accept_arc_changes("Alex", [self.ADD])
        self.say("Again", "Alex")
        self.assertIn("Has started covering for Jordan.", self.system_prompt_for("Alex"))
        self.assertEqual(self.conv.card_profile("Alex")["personality"], "Outgoing.")
        self.assertIn("covering", self.open().profile("Alex")["personality"])   # saved

    def test_other_playthroughs_are_unchanged(self):
        self.say("Hi", "Alex")
        self.conv.accept_arc_changes("Alex", [self.ADD])
        other = self.open(self.store.create_thread(self.story_id))
        self.assertEqual(other.profile("Alex")["personality"], "Outgoing.")

    def test_undo_takes_the_change_back(self):
        self.say("Hi", "Alex")
        self.say("Again", "Alex")
        self.conv.accept_arc_changes("Alex", [self.ADD])
        self.conv.undo_last_turn()
        self.assertEqual(self.conv.profile("Alex")["personality"], "Outgoing.")
        self.assertEqual(self.conv.arc_changes("Alex"), [])

    def test_later_review_replaces_the_older_change(self):
        self.say("Hi", "Alex")
        self.conv.accept_arc_changes("Alex", [self.ADD])
        self.say("Again", "Alex")
        changes = self.conv.accept_arc_changes("Alex", [{
            **self.ADD, "action": "replace", "old": "Has started covering for Jordan.",
            "text": "Covers for Jordan without being asked.", "reason": "The park."}])
        self.assertEqual(len(changes), 1)
        self.assertEqual(self.conv.profile("Alex")["personality"], "Outgoing. Covers for Jordan without being asked.")
        self.conv.undo_last_turn()        # back to the first review's version
        self.assertEqual(self.conv.profile("Alex")["personality"], "Outgoing. Has started covering for Jordan.")

    def test_fork_copies_the_development(self):
        self.say("Hi", "Alex")
        self.say("Again", "Alex")
        self.conv.accept_arc_changes("Alex", [self.ADD])
        whole = self.open(self.conv.fork())
        self.assertIn("covering", whole.profile("Alex")["personality"])
        early = self.open(self.conv.fork(up_to_turn=1))
        self.assertEqual(early.profile("Alex")["personality"], "Outgoing.")

    def test_pinned_card_text_cannot_change(self):
        cast = [dict(CAST[0], fears=["Losing the cafe."], pinned=["Losing the cafe."]), *CAST[1:]]
        self.store.sync_story("Test Story", cast, USER)
        conv = self.open(self.store.create_thread(self.story_id))
        self.say("Hi", "Alex", conv=conv)
        conv.accept_arc_changes("Alex", [{"by": "engine", "field": "fears", "action": "remove",
                                          "old": "Losing the cafe."}])
        self.assertEqual(conv.profile("Alex")["fears"], ["Losing the cafe."])
        self.assertIn("pinned", conv.arc_warnings[0])

    def test_card_changes_reach_a_playthrough_by_update(self):
        # Each playthrough keeps its own copy of the cards (Eric, Dec 11).
        self.say("Hi", "Alex")
        self.conv.accept_arc_changes("Alex", [self.ADD])
        self.store.sync_story("Test Story", [dict(CAST[0], personality="Loud."), *CAST[1:]], USER)
        conv = self.open()
        self.assertEqual(conv.profile("Alex")["personality"], "Outgoing. Has started covering for Jordan.")
        self.assertEqual(conv.card_differences("Alex"), [("personality", "Outgoing.", "Loud.")])
        conv.update_card_copy("Alex", ["personality"])
        self.assertEqual(self.open().profile("Alex")["personality"], "Loud. Has started covering for Jordan.")
        self.assertEqual(self.open().card_differences("Alex"), [])

    def test_router_and_agency_see_the_new_version(self):
        self.say("Hi", "Alex")
        self.conv.accept_arc_changes("Alex", [{"by": "engine", "field": "goals", "text": "Win back Jordan."}])
        self.assertEqual(self.conv.turn_router.goals["Alex"], ["Win back Jordan."])
        self.assertEqual(self.conv.agency.profiles["Alex"]["goals"], ["Win back Jordan."])

    def test_time_skip_is_a_milestone(self):
        self.store.sync_story("Test Story", CAST, USER, settings={"agency": False})
        conv = self.open()
        self.say("*Two days later, everyone meets again.*", "Alex", conv=conv)
        milestones = [e["reason"] for e in self.events if e["type"] == "milestone"]
        self.assertEqual(milestones, ["a time skip to day 3"])

    def test_review_bookkeeping_is_saved(self):
        self.say("Hi", "Alex")
        self.assertEqual(self.conv.messages_since_review, 2)
        self.conv.mark_reviewed()
        self.conv.set_milestones(False)
        reopened = self.open()
        self.assertEqual((reopened.messages_since_review, reopened.milestones), (0, False))

    def test_before_the_story_a_change_sets_how_they_start(self):
        # Saved playthroughs (Dec 11): before turn 1 it is a starting change.
        self.conv.accept_arc_changes("Alex", [self.ADD])
        self.assertIn("covering", self.open().profile("Alex")["personality"])
        self.assertEqual(self.store.load_arcs(self.thread_id), {})


if __name__ == "__main__":
    unittest.main()
