"""Offline end-to-end tests of changing characters mid-story, on a copy of
the real Pitch Rivals pack: edit a card file and /reload, /card update and
/card edit, /add (this playthrough only), and /bake (main.py's handlers,
with the model and your typed answers scripted).

Each playthrough keeps its own copy of the cards (Eric, Dec 11): an edited
card file reaches new playthroughs, and a running one only by /card update."""

import contextlib
import io
import json
import shutil
import sys
import tempfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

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

    def add_to_card(self, field, text):
        """A change written into Maddie's card file by hand (what /add to the
        card used to do), then the packs re-read."""
        data = self.card()
        data.setdefault("changes", []).append({"field": field, "text": text})
        self.write_card(data)
        self.packs = self.sync()

    def run_card_command(self, handler, argument, answers):
        """/card edit or /card update, then reopen as main.py does."""
        with mock.patch("builtins.input", side_effect=list(answers)), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            result = handler(self.conv, argument)
        if result:
            self.conv = self.open()
        return result, out.getvalue()


class ReloadTests(PitchRivalsTestCase):
    def test_edited_card_reaches_new_playthroughs_not_this_one(self):
        data = self.card()
        data["personality"] += " Hums off-key when she's nervous."
        self.write_card(data)
        report = self.reload()
        self.assertIn("Maddie's card differs from this playthrough's copy (personality): "
                      "/card update Maddie takes it in.", report)
        self.assertNotIn("Hums off-key", self.conv.profile("Maddie")["personality"])
        fresh = self.open(self.store.create_thread(self.story_id))
        self.assertIn("Hums off-key", fresh.profile("Maddie")["personality"])

    def test_card_update_takes_the_edit_in(self):
        data = self.card()
        data["personality"] += " Hums off-key when she's nervous."
        self.write_card(data)
        self.reload()
        changed, out = self.run_card_command(main.update_card_copy, "Maddie", ["y"])
        self.assertTrue(changed)
        self.assertIn("Hums off-key", self.conv.profile("Maddie")["personality"])
        self.say("You ready?", "Maddie")
        self.assertIn("Hums off-key", self.models.turn_prompts[-1][0])
        self.assertEqual(self.reload(), [])
        changed, out = self.run_card_command(main.update_card_copy, "Maddie", [])
        self.assertFalse(changed)
        self.assertIn("matches this playthrough's copy", out)

    def test_card_update_keeps_this_playthroughs_changes_on_top(self):
        self.sort_replies = [{"changes": [{"note": 1, "field": "fears", "action": "add", "text": "Being benched."}]}]
        self.run_command(main.handle_add, "Maddie: benched", ["a"])
        data = self.card()
        data["personality"] += " Hums off-key when she's nervous."
        data["fears"] = [*data.get("fears", []), "Thunderstorms."]
        self.write_card(data)
        self.reload()
        # Take the personality, leave the fears.
        fields = [field for field, _, _ in self.conv.card_differences("Maddie")]
        answers = ["y" if field == "personality" else "n" for field in fields]
        self.run_card_command(main.update_card_copy, "Maddie", answers)
        profile = self.conv.profile("Maddie")
        self.assertIn("Hums off-key", profile["personality"])
        self.assertIn("Being benched.", profile["fears"])
        self.assertNotIn("Thunderstorms.", profile["fears"])

    def test_a_fork_keeps_its_copy(self):
        data = self.card()
        data["personality"] += " Hums off-key when she's nervous."
        self.write_card(data)
        self.reload()
        fork = self.open(self.conv.fork())
        self.assertNotIn("Hums off-key", fork.profile("Maddie")["personality"])

    def test_no_changes_says_so(self):
        self.assertEqual(self.reload(), [])

    def test_starting_feelings_shift_the_current_value(self):
        data = self.card()
        entry = data["relationships"]["Bonnie"]
        before = self.conv.relationships.value("Maddie", "Bonnie", "warmth")
        old_band = entry.get("warmth", 0)
        entry["warmth"] = old_band - 1 if old_band >= 2 else old_band + 1
        self.write_card(data)
        report = self.reload()
        self.assertTrue(any("relationships.Bonnie" in line for line in report))
        self.assertEqual(self.conv.relationships.value("Maddie", "Bonnie", "warmth"), before)
        self.run_card_command(main.update_card_copy, "Maddie", ["y"])
        after = self.conv.relationships.value("Maddie", "Bonnie", "warmth")
        self.assertEqual(after - before, BAND_CENTERS[entry["warmth"]] - BAND_CENTERS[old_band])

    def test_story_file_edit_is_reported(self):
        story = self.root / "pitch_rivals" / "story.json"
        data = json.loads(story.read_text(encoding="utf-8"))
        data["plot"]["outline"].append("The team bus leaves for Durham on Friday.")
        story.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        self.assertIn("story.json changed (it applies here from the next message).", self.reload())


class AddTests(PitchRivalsTestCase):
    def sorted_note(self, field="relationships.Bonnie"):
        return {"changes": [{"note": 1, "field": field, "action": "add", "text": NOTE}]}

    def test_add_for_this_playthrough_only(self):
        before = self.maddie.read_text(encoding="utf-8")
        self.sort_replies = [self.sorted_note()]
        changed, out = self.run_command(main.handle_add, f"Maddie: {NOTE}", ["a"])
        self.assertFalse(changed)                     # the card file wasn't touched
        self.assertEqual(self.maddie.read_text(encoding="utf-8"), before)
        self.assertIn(NOTE, self.conv.profile("Maddie")["relationships"]["Bonnie"]["note"])
        change = self.conv.arc_changes("Maddie")[0]
        self.assertEqual((change["by"], change["pinned"]), ("user", True))
        other = self.open(self.store.create_thread(self.story_id))
        self.assertNotIn(NOTE, other.profile("Maddie")["relationships"]["Bonnie"]["note"])
        self.assertIn("this playthrough only", out)

    def test_add_on_your_own_character_changes_only_your_copy(self):
        before = (self.root / "pitch_rivals" / "characters" / "eric.json").read_text(encoding="utf-8")
        self.sort_replies = [{"changes": [{"note": 1, "field": "personality", "action": "add",
                                           "text": "Hates losing at FIFA."}]}]
        changed, _ = self.run_command(main.handle_add, "Eric: hates losing at FIFA", ["a"])
        self.assertFalse(changed)
        self.assertEqual((self.root / "pitch_rivals" / "characters" / "eric.json").read_text(encoding="utf-8"),
                         before)
        self.assertIn("Hates losing at FIFA.", self.open().user_character["personality"])
        other = self.open(self.store.create_thread(self.story_id))
        self.assertNotIn("Hates losing at FIFA.", other.user_character["personality"])

    def test_evolve_cannot_reword_your_playthrough_change(self):
        self.sort_replies = [self.sorted_note()]
        self.run_command(main.handle_add, f"Maddie: {NOTE}", ["a"])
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
        self.add_to_card("fears", "Being the reason the team loses.")
        changed, out = self.run_command(main.handle_bake, "Maddie", ["y"])
        self.assertTrue(changed)
        data = self.card()
        self.assertEqual(data["changes"], [])
        self.assertIn("Being the reason the team loses.", data["fears"])
        self.assertIn("Being the reason the team loses.", data["pinned"])
        self.assertTrue(self.maddie.with_name("maddie.json.bak").exists())
        report = self.reload()
        # Not "pinned", which the model never reads; this playthrough keeps its copy.
        self.assertEqual(report, ["Maddie's card differs from this playthrough's copy (fears): "
                                  "/card update Maddie takes it in."])
        self.run_card_command(main.update_card_copy, "Maddie", ["y"])
        self.assertEqual(self.conv.arc_warnings, [])
        self.assertEqual(self.conv.profile("Maddie")["fears"].count("Being the reason the team loses."), 1)

    def test_bake_with_this_playthrough(self):
        self.sort_replies = [{"changes": [{"note": 1, "field": "relationships.Bonnie",
                                           "action": "add", "text": NOTE}]}]
        self.run_command(main.handle_add, f"Maddie: {NOTE}", ["a"])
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
        self.add_to_card("fears", "Being benched.")
        before = self.maddie.read_text(encoding="utf-8")
        changed, _ = self.run_command(main.handle_bake, "Maddie", ["n"])
        self.assertFalse(changed)
        self.assertEqual(self.maddie.read_text(encoding="utf-8"), before)


class CardEditTests(PitchRivalsTestCase):
    """/card edit <name> (Eric, Dec 11): edit this playthrough's version of a
    character in a file; only this playthrough changes."""

    def setUp(self):
        super().setUp()
        patch = mock.patch.object(main, "DEFAULT_DB_PATH", self.root / "data" / "stories.db")
        patch.start()
        self.addCleanup(patch.stop)

    def edit(self, name, change, answers=("y",)):
        """Run /card edit, with `change(data)` done to the file when asked to
        press Enter; then `answers`."""
        path = main.card_edit_path(self.conv, name)

        def typed(prompt):
            if "Press Enter" in prompt and change is not None:
                data = json.loads(path.read_text(encoding="utf-8"))
                result = change(data)
                path.write_text(result if isinstance(result, str) else json.dumps(data), encoding="utf-8")
                return ""
            return answers_left.pop(0)

        answers_left = list(answers)
        with mock.patch("builtins.input", side_effect=typed), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            result = main.edit_card_copy(self.conv, name)
        if result:
            self.conv = self.open()
        return result, out.getvalue()

    def test_edit_changes_this_playthrough_only(self):
        card_before = self.maddie.read_text(encoding="utf-8")

        def change(data):
            data["personality"] += " Hums off-key when she's nervous."
            data["fears"] = [*data.get("fears", []), "Thunderstorms."]
            data["age"] = 22
            data["relationships"]["Bonnie"]["warmth"] = 1
            data["relationships"]["Bonnie"]["note"] += " Lately, a grudging truce."

        changed, out = self.edit("Maddie", change)
        self.assertTrue(changed)
        profile = self.conv.profile("Maddie")
        self.assertIn("Hums off-key", profile["personality"])
        self.assertIn("Thunderstorms.", profile["fears"])
        self.assertEqual(profile["age"], 22)
        self.assertEqual(profile["relationships"]["Bonnie"]["warmth"], 1)
        self.assertIn("grudging truce", profile["relationships"]["Bonnie"]["note"])
        # Text, lists and notes are changes made here, yours and pinned; age and
        # warmth are in the copy of the card.
        fields = {change["field"] for change in self.conv.arc_changes("Maddie")}
        self.assertEqual(fields, {"personality", "fears", "relationships.Bonnie"})
        self.assertTrue(all(c["by"] == "user" and c["pinned"] for c in self.conv.arc_changes("Maddie")))
        self.assertEqual(self.conv.card_profile("Maddie")["age"], 22)
        self.assertEqual(self.maddie.read_text(encoding="utf-8"), card_before)
        other = self.open(self.store.create_thread(self.story_id))
        self.assertNotIn("Hums off-key", other.profile("Maddie")["personality"])
        self.assertNotEqual(other.profile("Maddie").get("age"), 22)
        self.say("You ready?", "Maddie")
        self.assertIn("Hums off-key", self.models.turn_prompts[-1][0])

    def test_undo_takes_back_the_text_changes(self):
        def change(data):
            data["personality"] += " Hums off-key when she's nervous."
            data["age"] = 22

        self.edit("Maddie", change)
        self.conv.undo_last_turn()
        profile = self.open().profile("Maddie")
        self.assertNotIn("Hums off-key", profile["personality"])
        self.assertEqual(profile["age"], 22)   # the copy of the card keeps it

    def test_before_turn_one_it_sets_how_they_start(self):
        self.thread_id = self.store.create_thread(self.story_id)
        self.conv = self.open()
        self.edit("Maddie", lambda data: data.__setitem__("personality", data["personality"] + " Shy at first."))
        self.say("Morning.", "Maddie")
        self.conv.undo_last_turn()
        self.assertIn("Shy at first.", self.open().profile("Maddie")["personality"])

    def test_cancel_and_no_changes(self):
        changed, out = self.edit("Maddie", None, answers=("cancel",))
        self.assertFalse(changed)
        changed, out = self.edit("Maddie", lambda data: None)
        self.assertFalse(changed)
        self.assertIn("No changes.", out)
        self.assertEqual(self.conv.arc_changes("Maddie"), [])

    def test_saying_no_changes_nothing(self):
        changed, _ = self.edit("Maddie", lambda data: data.__setitem__("age", 30), answers=("n",))
        self.assertFalse(changed)
        self.assertNotEqual(self.open().profile("Maddie").get("age"), 30)

    def test_a_broken_file_is_asked_again(self):
        calls = []

        def change(data):
            calls.append(1)
            if len(calls) == 1:
                return "{ not json"
            data["age"] = 23

        path = main.card_edit_path(self.conv, "Maddie")

        def typed(prompt):
            if "Press Enter" in prompt:
                data = json.loads(main.json.dumps(self.conv.card_profile("Maddie")))
                result = change(data)
                path.write_text(result if isinstance(result, str) else json.dumps(data), encoding="utf-8")
                return ""
            return "y"

        with mock.patch("builtins.input", side_effect=typed), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertTrue(main.edit_card_copy(self.conv, "Maddie"))
        self.assertIn("isn't valid JSON", out.getvalue())
        self.assertEqual(self.open().profile("Maddie")["age"], 23)

    def test_renaming_is_refused(self):
        calls = []

        def change(data):
            calls.append(1)
            data["name"] = "Madison" if len(calls) == 1 else "Maddie"
            data["age"] = 24

        changed, out = self.edit("Maddie", change)
        self.assertIn("Renaming isn't possible", out)
        self.assertTrue(changed)
        self.assertEqual(self.open().profile("Maddie")["age"], 24)

    def test_your_own_character(self):
        changed, _ = self.edit("Eric", lambda data: data.__setitem__("age", 23))
        self.assertTrue(changed)
        self.assertEqual(self.open().user_character["age"], 23)
        self.assertNotEqual(self.open(self.store.create_thread(self.story_id)).user_character.get("age"), 23)

