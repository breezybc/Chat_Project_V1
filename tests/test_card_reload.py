"""Offline end-to-end tests of changing characters mid-story, on a copy of
the real Pitch Rivals pack: edit a card file and /reload, /add for every
playthrough or this one only, and /bake (main.py's handlers, with the model
and your typed answers scripted)."""

import contextlib
import io
import json
import shutil
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import card_edits  # noqa: E402
import main  # noqa: E402
from card_edits import bake_card, read_card  # noqa: E402
from conversation import Conversation  # noqa: E402
from relationships import BAND_CENTERS  # noqa: E402
from story_pack import STORIES_DIR, load_all_packs  # noqa: E402
from test_persistence import EngineTestCase  # noqa: E402

NOTE = "Has started to like Bonnie, grudgingly, since the rondo drill."


class PitchRivalsTestCase(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        shutil.copytree(STORIES_DIR / "pitch_rivals", self.root / "pitch_rivals",
                        ignore=shutil.ignore_patterns("*.bak"))
        self.maddie = self.root / "pitch_rivals" / "characters" / "maddie.json"
        self.packs = self.sync()
        self.story_id = self.store.find_story("Pitch Rivals")
        self.thread_id = self.store.create_thread(self.story_id)
        self.conv = self.open()
        self.say("Morning. Rondo drill first.", "Maddie")
        self.sort_replies = []
        patch = mock.patch.object(card_edits, "_ask_model", self.sort_model)
        patch.start()
        self.addCleanup(patch.stop)

    def sync(self):
        packs, errors = load_all_packs(self.root)
        self.assertEqual(errors, [])
        for pack in packs:
            self.store.sync_pack(pack)
        return packs

    def reload(self):
        """What /reload does: re-import the packs and reopen the thread."""
        old = self.conv
        self.packs = self.sync()
        self.conv = self.open()
        return main.reload_report(old, self.conv)

    def sort_model(self, system_prompt, prompt):
        return json.dumps(self.sort_replies.pop(0))

    def run_command(self, handler, argument, answers):
        """Run a main.py handler with `answers` typed at its prompts."""
        with mock.patch("builtins.input", side_effect=list(answers)), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            result = handler(self.packs, self.conv, argument)
        return result, out.getvalue()

    def card(self):
        return json.loads(self.maddie.read_text(encoding="utf-8"))

    def write_card(self, data):
        self.maddie.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


class ReloadTests(PitchRivalsTestCase):
    def test_edited_card_reaches_this_playthrough(self):
        data = self.card()
        data["personality"] += " Hums off-key when she's nervous."
        self.write_card(data)
        report = self.reload()
        self.assertIn("Maddie: personality changed.", report)
        self.assertIn("Hums off-key", self.conv.profile("Maddie")["personality"])
        self.say("You ready?", "Maddie")
        system_prompt = self.models.turn_prompts[-1][0]
        self.assertIn("Hums off-key", system_prompt)

    def test_no_changes_says_so(self):
        self.assertEqual(self.reload(), [])

    def test_starting_feelings_shift_the_current_value(self):
        data = self.card()
        entry = data["relationships"]["Bonnie"]
        before = self.conv.relationships.value("Maddie", "Bonnie", "warmth")
        old_band = entry.get("warmth", 0)
        entry["warmth"] = min(2, old_band + 1)
        self.write_card(data)
        report = self.reload()
        after = self.conv.relationships.value("Maddie", "Bonnie", "warmth")
        self.assertEqual(after - before, BAND_CENTERS[entry["warmth"]] - BAND_CENTERS[old_band])
        self.assertTrue(any("starting feelings toward Bonnie" in line for line in report))

    def test_story_file_edit_is_reported(self):
        story = self.root / "pitch_rivals" / "story.json"
        data = json.loads(story.read_text(encoding="utf-8"))
        data["plot"]["outline"].append("The team bus leaves for Durham on Friday.")
        story.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        self.assertIn("story.json changed.", self.reload())


class AddTests(PitchRivalsTestCase):
    def sorted_note(self, field="relationships.Bonnie"):
        return {"changes": [{"note": 1, "field": field, "action": "add", "text": NOTE}]}

    def test_add_for_this_playthrough_only(self):
        before = self.maddie.read_text(encoding="utf-8")
        self.sort_replies = [self.sorted_note()]
        changed, out = self.run_command(main.handle_add, f"Maddie: {NOTE}", ["p", "a"])
        self.assertFalse(changed)                     # the card file wasn't touched
        self.assertEqual(self.maddie.read_text(encoding="utf-8"), before)
        self.assertIn(NOTE, self.conv.profile("Maddie")["relationships"]["Bonnie"]["note"])
        change = self.conv.arc_changes("Maddie")[0]
        self.assertEqual((change["by"], change["pinned"]), ("user", True))
        other = self.open(self.store.create_thread(self.story_id))
        self.assertNotIn(NOTE, other.profile("Maddie")["relationships"]["Bonnie"]["note"])
        self.assertIn("this playthrough only", out)

    def test_add_to_the_card_reaches_every_playthrough(self):
        self.sort_replies = [self.sorted_note()]
        changed, _ = self.run_command(main.handle_add, f"Maddie: {NOTE}", ["c", "a"])
        self.assertTrue(changed)
        self.assertEqual(self.card()["changes"][0]["text"], NOTE)
        self.reload()
        other = self.open(self.store.create_thread(self.story_id))
        for conv in (self.conv, other):
            self.assertIn(NOTE, conv.profile("Maddie")["relationships"]["Bonnie"]["note"])

    def test_evolve_cannot_reword_your_playthrough_change(self):
        self.sort_replies = [self.sorted_note()]
        self.run_command(main.handle_add, f"Maddie: {NOTE}", ["p", "a"])
        self.sort_replies = [{"changes": [{
            "field": "relationships.Bonnie", "action": "replace", "old": NOTE,
            "text": "Can't stand Bonnie.", "reason": "test",
        }]}]
        with contextlib.redirect_stdout(io.StringIO()):
            changed = main.evolve_one(self.conv, "Maddie")
        self.assertFalse(changed)
        self.assertIn(NOTE, self.conv.profile("Maddie")["relationships"]["Bonnie"]["note"])


class BakeTests(PitchRivalsTestCase):
    def test_real_cards_bake_cleanly(self):
        for path in (self.root / "pitch_rivals" / "characters").glob("*.json"):
            bake_card(read_card(path))   # raises if any change no longer fits

    def test_bake_card_changes(self):
        self.sort_replies = [{"changes": [{"note": 1, "field": "fears", "action": "add",
                                           "text": "Being the reason the team loses."}]}]
        self.run_command(main.handle_add, "Maddie: scared of costing the team", ["c", "a"])
        self.packs = self.sync()
        changed, out = self.run_command(main.handle_bake, "Maddie", ["y"])
        self.assertTrue(changed)
        data = self.card()
        self.assertEqual(data["changes"], [])
        self.assertIn("Being the reason the team loses.", data["fears"])
        self.assertIn("Being the reason the team loses.", data["pinned"])
        self.assertTrue(self.maddie.with_name("maddie.json.bak").exists())
        report = self.reload()
        self.assertEqual(report, ["Maddie: fears changed."])   # not "pinned", which the model never reads
        self.assertEqual(self.conv.arc_warnings, [])
        self.assertEqual(self.conv.profile("Maddie")["fears"].count("Being the reason the team loses."), 1)

    def test_bake_with_this_playthrough(self):
        self.sort_replies = [{"changes": [{"note": 1, "field": "relationships.Bonnie",
                                           "action": "add", "text": NOTE}]}]
        self.run_command(main.handle_add, f"Maddie: {NOTE}", ["p", "a"])
        changed, _ = self.run_command(main.handle_bake, "Maddie playthrough", ["y"])
        self.assertTrue(changed)
        self.assertIn(NOTE, self.card()["relationships"]["Bonnie"]["note"])
        self.reload()
        # This playthrough's change is now in the card: skipped quietly, not doubled.
        self.assertEqual(self.conv.arc_warnings, [])
        self.assertEqual(self.conv.profile("Maddie")["relationships"]["Bonnie"]["note"].count(NOTE), 1)
        fresh = self.open(self.store.create_thread(self.story_id))
        self.assertIn(NOTE, fresh.profile("Maddie")["relationships"]["Bonnie"]["note"])

    def test_saying_no_changes_nothing(self):
        self.sort_replies = [{"changes": [{"note": 1, "field": "fears", "action": "add",
                                           "text": "Being benched."}]}]
        self.run_command(main.handle_add, "Maddie: benched", ["c", "a"])
        before = self.maddie.read_text(encoding="utf-8")
        changed, _ = self.run_command(main.handle_bake, "Maddie", ["n"])
        self.assertFalse(changed)
        self.assertEqual(self.maddie.read_text(encoding="utf-8"), before)
