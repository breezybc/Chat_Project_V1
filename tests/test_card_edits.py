"""Offline tests for card edits: the change list, the inbox, /add and /evolve."""

import datetime
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

from card_edits import (  # noqa: E402
    MAX_EVOLVE_CHANGES,
    effective_card,
    evolve_cautions,
    inbox_notes,
    pinned_texts,
    propose_evolution,
    read_card,
    record_changes,
    sort_notes,
)
from story_pack import STORIES_DIR, load_pack  # noqa: E402

CARD = {
    "name": "Bonnie",
    "personality": "Insults people in the same tone she compliments them. Coasts on anything that bores her.",
    "fears": ["Finishing second to Maddie."],
    "goals": ["Win the camp invite.", "Make Malik choose her in public."],
    "relationships": {"Maddie": {"trust": -1, "note": "Rivals since preseason."}},
}


def card_with(*changes, **extra):
    return {**json.loads(json.dumps(CARD)), "changes": list(changes), **extra}


def fake(reply):
    """A stand-in for the model that returns `reply` as JSON."""
    calls = []

    def ask(system_prompt, prompt):
        calls.append(prompt)
        return json.dumps(reply)
    ask.calls = calls
    return ask


class ApplyChangesTests(unittest.TestCase):
    def test_text_add_replace_remove(self):
        card, warnings = effective_card(card_with(
            {"field": "personality", "text": "Sketches when nobody is watching."},
            {"field": "personality", "action": "replace",
             "old": "Coasts on anything that bores her.", "text": "Works hardest when bored."},
            {"field": "personality", "action": "remove",
             "old": "Insults people in the same tone she compliments them."},
        ))
        self.assertEqual(warnings, [])
        self.assertEqual(card["personality"], "Works hardest when bored. Sketches when nobody is watching.")

    def test_list_add_replace_remove(self):
        card, _ = effective_card(card_with(
            {"field": "fears", "text": "Deep water."},
            {"field": "goals", "action": "replace", "old": "win the camp invite.",
             "text": "Win the camp invite and the captaincy."},
            {"field": "goals", "action": "replace", "old": "in public", "text": "in front of everyone"},
            {"field": "fears", "action": "remove", "old": "Finishing second to Maddie."},
        ))
        self.assertEqual(card["fears"], ["Deep water."])
        self.assertEqual(card["goals"], [
            "Win the camp invite and the captaincy.",
            "Make Malik choose her in front of everyone.",
        ])

    def test_relationship_note_and_trust(self):
        card, _ = effective_card(card_with(
            {"field": "relationships.Maddie", "text": "Grudgingly respects her now.", "trust": 0},
            {"field": "relationships.Eric", "text": "Owes him a favour."},
        ))
        self.assertEqual(card["relationships"]["Maddie"],
                         {"trust": 0, "note": "Rivals since preseason. Grudgingly respects her now."})
        self.assertEqual(card["relationships"]["Eric"], {"trust": 0, "note": "Owes him a favour."})

    def test_inbox_and_changes_are_not_part_of_the_card(self):
        card, _ = effective_card(card_with(inbox=["note"]))
        self.assertNotIn("inbox", card)
        self.assertNotIn("changes", card)

    def test_stale_change_is_skipped_and_the_rest_apply(self):
        card, warnings = effective_card(card_with(
            {"id": 1, "field": "fears", "action": "replace", "old": "Spiders.", "text": "Snakes."},
            {"id": 2, "field": "fears", "text": "Deep water."},
            {"id": 3, "field": "name", "text": "Bonita"},
        ))
        self.assertEqual(card["fears"], ["Finishing second to Maddie.", "Deep water."])
        self.assertEqual(card["name"], "Bonnie")
        self.assertEqual(len(warnings), 2)
        self.assertIn("change #1 skipped", warnings[0])
        self.assertIn("change #3 skipped", warnings[1])

    def test_engine_change_cannot_alter_a_pinned_change(self):
        card, warnings = effective_card(card_with(
            {"id": 1, "field": "fears", "text": "Deep water, since a rafting trip."},
            {"id": 2, "by": "engine", "field": "fears", "action": "remove", "old": "Deep water"},
        ))
        self.assertIn("Deep water, since a rafting trip.", card["fears"])
        self.assertIn("pinned", warnings[0])

    def test_hand_written_change_is_pinned_by_default(self):
        data = card_with({"field": "fears", "text": "Deep water."},
                         {"by": "engine", "field": "fears", "text": "Losing."})
        self.assertEqual(pinned_texts(data), ["Deep water."])


class FileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.path = self.tmp / "bonnie.json"
        self.path.write_text(json.dumps(card_with(
            {"id": 4, "field": "fears", "text": "Deep water."}, inbox=["keep me", "use me"],
        )), encoding="utf-8")

    def test_record_changes_numbers_dates_and_empties_inbox(self):
        ids = record_changes(
            self.path,
            [{"field": "goals", "text": "Beat Maddie.", "by": "user", "reason": "your note"},
             {"field": "fears", "text": "Losing.", "by": "engine", "pinned": False}],
            consumed_notes=["use me"],
            today=datetime.date(2026, 12, 6),
        )
        self.assertEqual(ids, [5, 6])
        data = read_card(self.path)
        self.assertEqual(inbox_notes(data), ["keep me"])
        self.assertEqual(data["changes"][1], {
            "id": 5, "by": "user", "pinned": True, "field": "goals", "action": "add",
            "text": "Beat Maddie.", "reason": "your note", "date": "2026-12-06",
        })
        self.assertFalse(data["changes"][2]["pinned"])
        self.assertEqual(data["personality"], CARD["personality"])

    def test_pack_loader_applies_changes_and_reports_warnings(self):
        pack_dir = self.tmp / "pack"
        (pack_dir / "characters").mkdir(parents=True)
        (pack_dir / "story.json").write_text(json.dumps({"title": "T"}), encoding="utf-8")
        (pack_dir / "characters" / "me.json").write_text(
            json.dumps({"name": "Me", "personality": "Calm.", "is_user": True}), encoding="utf-8")
        card = card_with({"field": "fears", "text": "Deep water."},
                         {"id": 9, "field": "fears", "action": "remove", "old": "Gone."})
        card["relationships"] = {}
        (pack_dir / "characters" / "bonnie.json").write_text(json.dumps(card), encoding="utf-8")
        pack = load_pack(pack_dir)
        bonnie = pack["characters"][0]
        self.assertEqual(bonnie["fears"], ["Finishing second to Maddie.", "Deep water."])
        self.assertNotIn("changes", bonnie)
        self.assertEqual(pack["card_files"]["Bonnie"], pack_dir / "characters" / "bonnie.json")
        self.assertEqual(len(pack["warnings"]), 1)
        self.assertIn("bonnie.json: change #9 skipped", pack["warnings"][0])

    def test_pitch_rivals_pack_loads(self):
        pack = load_pack(STORIES_DIR / "pitch_rivals")
        self.assertEqual(pack["warnings"], [])
        self.assertEqual(pack["user_character"]["pronouns"], "he/him")


class SortNotesTests(unittest.TestCase):
    def test_places_notes_and_flags_problems(self):
        ask = fake({"changes": [
            {"note": 1, "field": "fears", "action": "add", "text": "Deep water."},
            {"note": 2, "field": "goals", "action": "replace", "old": "Not in the card.",
             "text": "New goal."},
            {"note": 2, "field": "hobbies", "action": "add", "text": "Ballet."},
            {"note": 4, "field": "relationships.Maddie", "action": "add", "text": "Owes her one."},
        ]})
        results = sort_notes(CARD, ["water", "goal", "unplaced", "maddie"], ["Bonnie", "Maddie"], ask=ask)
        self.assertEqual(results[0]["changes"][0]["problem"], "")
        self.assertIn("isn't in the card", results[1]["changes"][0]["problem"])
        self.assertIn("isn't a field", results[1]["changes"][1]["problem"])
        self.assertIn("didn't place", results[2]["changes"][0]["problem"])
        self.assertEqual(results[3]["changes"][0]["problem"], "")
        self.assertIn("1. water", ask.calls[0])

    def test_duplicate_note_comes_back_as_none(self):
        ask = fake({"changes": [{"note": 1, "field": "fears", "action": "none",
                                 "conflict": "Already in fears."}]})
        result = sort_notes(CARD, ["afraid of losing to Maddie"], ask=ask)[0]
        self.assertEqual(result["changes"][0]["action"], "none")
        self.assertEqual(result["changes"][0]["problem"], "")

    def test_bad_model_reply_leaves_notes_unplaced(self):
        results = sort_notes(CARD, ["water"], ask=lambda s, p: "not json")
        self.assertIn("didn't place", results[0]["changes"][0]["problem"])


class EvolveTests(unittest.TestCase):
    messages = [{"speaker": "Bonnie", "segments": [{"type": "dialogue", "text": "Nice goal, Carter."}]}]

    def test_valid_proposal_passes(self):
        ask = fake({"changes": [{"field": "relationships.Maddie", "action": "add",
                                 "text": "Has started praising her, quietly.", "reason": "Twice now."}]})
        proposals = propose_evolution(CARD, [], self.messages, ["Bonnie", "Maddie"], ask=ask)
        self.assertEqual(proposals[0]["problem"], "")
        self.assertEqual(proposals[0]["reason"], "Twice now.")
        self.assertIn("Bonnie: Nice goal, Carter.", ask.calls[0])

    def test_locked_and_pinned_text_are_refused(self):
        ask = fake({"changes": [
            {"field": "description", "action": "add", "text": "Now nicer."},
            {"field": "fears", "action": "remove", "old": "Finishing second to Maddie."},
        ]})
        proposals = propose_evolution(CARD, ["Finishing second to Maddie."], self.messages, ask=ask)
        self.assertIn("isn't a field", proposals[0]["problem"])
        self.assertIn("pinned", proposals[1]["problem"])

    def test_bare_relationships_field_is_repaired(self):
        ask = fake({"changes": [{"field": "relationships", "action": "replace",
                                 "old": "Maddie: \"Rivals since preseason.\"",
                                 "text": "Maddie: \"Rivals who now trade notes.\""}]})
        proposal = propose_evolution(CARD, [], self.messages, ["Bonnie", "Maddie"], ask=ask)[0]
        self.assertEqual(proposal["field"], "relationships.Maddie")
        self.assertEqual(proposal["old"], "Rivals since preseason.")
        self.assertEqual(proposal["text"], "Rivals who now trade notes.")
        self.assertEqual(proposal["problem"], "")

    def test_replace_that_only_appends_becomes_add(self):
        old = "Coasts on anything that bores her."
        ask = fake({"changes": [{"field": "personality", "action": "replace", "old": old,
                                 "text": f"{old} Dismisses any plan that puts her near Maddie."}]})
        proposal = propose_evolution(CARD, [], self.messages, ask=ask)[0]
        self.assertEqual((proposal["action"], proposal["old"]), ("add", ""))
        self.assertEqual(proposal["text"], "Dismisses any plan that puts her near Maddie.")

    def test_at_most_three_proposals(self):
        ask = fake({"changes": [{"field": "fears", "text": f"Fear {i}."} for i in range(6)]})
        self.assertEqual(len(propose_evolution(CARD, [], self.messages, ask=ask)), MAX_EVOLVE_CHANGES)


class EvolveCautionTests(unittest.TestCase):
    """ROADMAP error 23: /evolve building on mix-ups and single scenes."""

    FACTS = [
        {"text": "Bonnie's right ankle is hurt.", "known_by": ["Bonnie"], "keys": ["ankle"]},
        {"text": "Maddie has noticed Bonnie favoring her ankle.", "known_by": ["Maddie"], "keys": ["ankle"]},
    ]

    @staticmethod
    def said(speaker, text):
        return {"speaker": speaker, "segments": [{"type": "dialogue", "text": text}]}

    def check(self, name, text, messages, reason=""):
        proposal = {"field": "fears", "action": "add", "old": "", "text": text, "reason": reason}
        return evolve_cautions(name, proposal, messages, ["Bonnie", "Maddie", "Malik"], self.FACTS)

    def test_someone_who_doesnt_know_the_fact_is_refused(self):
        problem, _ = self.check("Malik", "Worries about Bonnie's ankle before games.", [])
        self.assertIn("doesn't know", problem)

    def test_a_knower_gets_a_caution_not_a_refusal(self):
        messages = [self.said("Bonnie", "My ankle is fine, stop asking about the ankle tape.")] * 2
        problem, cautions = self.check("Bonnie", "Snaps when anyone asks about the ankle tape.", messages)
        self.assertEqual(problem, "")
        self.assertEqual(len(cautions), 1)
        self.assertIn("private fact", cautions[0])

    def test_single_message_support_is_marked(self):
        once = [self.said("Maddie", "Trivia nights are war, and I keep the scoresheet."),
                self.said("Maddie", "Pass the fries.")]
        _, cautions = self.check("Maddie", "Treats trivia nights like war and keeps the scoresheet.", once)
        self.assertEqual(cautions, ["only one recent message supports this"])
        twice = once + [self.said("Maddie", "Trivia is war. Scoresheet's mine again.")]
        _, cautions = self.check("Maddie", "Treats trivia nights like war and keeps the scoresheet.", twice)
        self.assertEqual(cautions, [])

    def test_propose_evolution_fills_in_cautions(self):
        ask = fake({"changes": [{"field": "fears", "action": "add", "text": "Fears Malik's agents."}]})
        proposal = propose_evolution(CARD, [], EvolveTests.messages, ["Bonnie", "Maddie"], ask=ask)[0]
        self.assertEqual(proposal["problem"], "")
        self.assertEqual(proposal["cautions"], ["only one recent message supports this"])


if __name__ == "__main__":
    unittest.main()
