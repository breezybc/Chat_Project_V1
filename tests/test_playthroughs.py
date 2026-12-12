"""Offline tests for saved playthroughs (Dec 11): starting changes, save
points, /restore, and renaming, finding, listing and deleting playthroughs.

Every playthrough of a story shares the story's character cards. What makes
one its own is kept with it: its messages, memories and state, how the
characters have developed in it, its starting changes (made before turn 1)
and its named save points."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

from test_persistence import CAST, USER, EngineTestCase  # noqa: E402

FRIENDS = {"by": "user", "pinned": True, "field": "personality",
           "text": "Already close friends with Jordan.", "reason": "your note"}
COVERING = {"by": "engine", "pinned": False, "field": "personality",
            "text": "Has started covering for Jordan.", "reason": "The cafe."}


class StartingChangeTests(EngineTestCase):
    def start_friends(self, conv=None):
        (conv or self.conv).accept_arc_changes("Alex", [FRIENDS])

    def test_starting_change_applies_from_turn_one_and_is_saved(self):
        self.start_friends()
        self.assertIn("Already close friends", self.conv.profile("Alex")["personality"])
        self.say("Hi", "Alex")
        reopened = self.open()
        self.assertIn("Already close friends", reopened.profile("Alex")["personality"])
        self.assertEqual(reopened.card_profile("Alex")["personality"], "Outgoing.")

    def test_other_playthroughs_start_from_the_card(self):
        self.start_friends()
        other = self.open(self.store.create_thread(self.story_id))
        self.assertEqual(other.profile("Alex")["personality"], "Outgoing.")

    def test_undo_keeps_the_starting_change(self):
        self.start_friends()
        self.say("Hi", "Alex")
        self.conv.undo_last_turn()
        self.assertEqual(self.conv.current_turn, 0)
        self.assertIn("Already close friends", self.open().profile("Alex")["personality"])

    def test_development_builds_on_the_starting_change(self):
        self.start_friends()
        self.say("Hi", "Alex")
        self.say("Again", "Alex")
        changes = self.conv.accept_arc_changes("Alex", [COVERING])
        self.assertEqual([c["text"] for c in changes],
                         ["Already close friends with Jordan.", "Has started covering for Jordan."])
        personality = self.open().profile("Alex")["personality"]
        self.assertIn("Already close friends", personality)
        self.assertIn("covering", personality)
        # Undoing the turn the development hangs off goes back to the start.
        self.conv.undo_last_turn()
        self.assertEqual(self.conv.arc_changes("Alex"), [changes[0]])
        self.assertNotIn("covering", self.conv.profile("Alex")["personality"])

    def test_forks_keep_the_starting_change(self):
        self.start_friends()
        self.say("Hi", "Alex")
        fork = self.open(self.conv.fork())
        self.assertIn("Already close friends", fork.profile("Alex")["personality"])

    def test_other_settings_keep_the_starting_change(self):
        self.start_friends()
        self.conv.set_milestones(False)
        self.assertIn("start_changes", self.store.get_thread(self.thread_id)["settings"])


class SavePointTests(EngineTestCase):
    def test_save_point_needs_a_story_and_a_name(self):
        with self.assertRaises(ValueError):
            self.conv.save_point("start")
        self.say("Hi", "Alex")
        with self.assertRaises(ValueError):
            self.conv.save_point("   ")

    def test_save_point_is_kept_with_the_playthrough(self):
        self.say("Hi", "Alex")
        point = self.conv.save_point("  before   the race ")
        self.assertEqual((point["label"], point["turn"]), ("before the race", 1))
        self.say("Again", "Alex")
        reopened = self.open()
        self.assertEqual([p["label"] for p in reopened.live_save_points()], ["before the race"])
        self.assertEqual(reopened.find_save_point("BEFORE THE RACE")["turn"], 1)

    def test_saving_a_name_again_moves_it(self):
        self.say("Hi", "Alex")
        self.conv.save_point("here")
        self.say("Again", "Alex")
        self.conv.save_point("Here")
        points = self.conv.live_save_points()
        self.assertEqual([(p["label"], p["turn"]) for p in points], [("Here", 2)])

    def test_undo_past_a_save_point_removes_it(self):
        self.say("Hi", "Alex")
        self.say("Again", "Alex")
        self.conv.save_point("late")
        self.conv.undo_last_turn()
        self.say("Something else", "Alex")      # turn 2 again, new messages
        self.assertEqual(self.conv.live_save_points(), [])
        self.assertIsNone(self.conv.find_save_point("late"))

    def test_restore_copies_the_story_as_it_was_and_keeps_the_original(self):
        self.say("Hi", "Alex")
        self.conv.save_point("first")
        saved_messages = len(self.conv.history)
        self.say("Again", "Alex")
        self.conv.accept_arc_changes("Alex", [COVERING])
        self.say("Third", "Alex")

        copy_id = self.conv.restore_point("first")
        copy = self.open(copy_id)
        self.assertEqual(len(copy.history), saved_messages)
        self.assertEqual(copy.current_turn, 1)
        self.assertNotIn("covering", copy.profile("Alex")["personality"])
        self.assertEqual(copy.thread_title, f"{self.conv.thread_title} (first)")
        self.assertEqual(self.store.get_thread(copy_id)["forked_from"], self.thread_id)
        # The copy keeps the save point, pointing at its own message.
        self.assertEqual(copy.find_save_point("first")["message_id"], copy.history[-1]["id"])
        # The original is untouched.
        self.assertEqual(self.open().current_turn, 3)

    def test_restore_keeps_only_batches_from_before_the_save(self):
        self.say("Hi", "Alex")
        self.conv.save_point("mid")
        saved = [m["id"] for m in self.conv.history]
        self.models.route_queue = ["Jordan"]
        self.conv.continue_conversation()               # same turn, a later batch
        self.assertEqual(self.conv.current_turn, 1)
        self.assertGreater(len(self.conv.history), len(saved))
        copy = self.open(self.conv.restore_point("mid"))
        self.assertEqual(len(copy.history), len(saved))

    def test_unknown_save_point(self):
        self.say("Hi", "Alex")
        with self.assertRaises(ValueError):
            self.conv.restore_point("nope")

    def test_fork_drops_save_points_it_did_not_copy(self):
        self.say("Hi", "Alex")
        self.conv.save_point("one")
        self.say("Again", "Alex")
        self.conv.save_point("two")
        early = self.open(self.conv.fork(up_to_turn=1))
        self.assertEqual([p["label"] for p in early.live_save_points()], ["one"])
        self.assertEqual(len(early.save_points), 1)


class PlaythroughListTests(EngineTestCase):
    def test_rename(self):
        self.conv.rename("  Friends   route ")
        self.assertEqual(self.open().thread_title, "Friends route")
        with self.assertRaises(ValueError):
            self.conv.rename(" ")

    def test_find_by_id_or_name(self):
        self.conv.rename("Rivals route")
        other = self.store.create_thread(self.story_id, title="Friends route")
        self.assertEqual(self.store.find_thread("friends ROUTE"), other)
        self.assertEqual(self.store.find_thread(f"#{other}"), other)
        self.assertEqual(self.store.find_thread(str(self.thread_id)), self.thread_id)
        self.assertIsNone(self.store.find_thread("missing"))
        other_story = self.store.sync_story("Other", [], {"name": "Eric"})
        self.assertIsNone(self.store.find_thread("Friends route", other_story))

    def test_list_shows_progress_and_what_makes_it_its_own(self):
        self.conv.accept_arc_changes("Alex", [FRIENDS])
        self.say("Hi", "Alex")
        self.conv.save_point("start")
        other_story = self.store.sync_story("Other", [], {"name": "Eric"})
        self.store.create_thread(other_story)
        listed = self.store.list_threads(self.story_id)
        self.assertEqual(len(listed), 1)
        thread = listed[0]
        self.assertEqual((thread["turns"], thread["day"]), (1, 0))
        self.assertEqual(list(thread["settings"]["start_changes"]), ["Alex"])
        self.assertEqual(len(self.store.list_threads()), 2)

        import main
        line = main.thread_line(thread, self.thread_id)
        self.assertIn("starts changed: Alex", line)
        self.assertIn("1 save point", line)
        self.assertTrue(line.startswith("*"))

    def test_delete_removes_everything_but_keeps_copies(self):
        self.say("Hi", "Alex")
        self.say("Again", "Alex")
        self.conv.accept_arc_changes("Alex", [COVERING])
        copy_id = self.conv.fork()
        self.assertTrue(self.store.delete_thread(self.thread_id))
        self.assertIsNone(self.store.get_thread(self.thread_id))
        self.assertEqual(self.store.load_messages(self.thread_id), [])
        self.assertEqual(self.store.load_arcs(self.thread_id), {})
        copy = self.open(copy_id)
        self.assertEqual(copy.current_turn, 2)
        self.assertIn("covering", copy.profile("Alex")["personality"])
        self.assertIsNone(self.store.get_thread(copy_id)["forked_from"])
        self.assertFalse(self.store.delete_thread(self.thread_id))



class CardCopyTests(EngineTestCase):
    """Each playthrough's own copy of the cards (Eric, Dec 11): taken when it
    first opens; the story's cards then change only new playthroughs."""

    def test_the_copy_is_saved_with_the_playthrough(self):
        cards = self.store.get_thread(self.thread_id)["settings"]["cards"]
        self.assertEqual(sorted(cards), ["Alex", "Eric", "Jordan", "Taylor"])
        self.assertEqual(cards["Alex"]["personality"], "Outgoing.")

    def test_editing_the_story_card_leaves_a_started_playthrough(self):
        self.say("Hi", "Alex")
        self.store.sync_story("Test Story", [dict(CAST[0], personality="Loud."), *CAST[1:]],
                              dict(USER, personality="Grumpy."))
        same = self.open()
        self.assertEqual(same.profile("Alex")["personality"], "Outgoing.")
        self.assertEqual(same.user_character["personality"], "Curious.")
        self.assertEqual(same.original_card("Alex")["personality"], "Loud.")
        self.assertEqual(same.card_differences("Eric"), [("personality", "Curious.", "Grumpy.")])
        fresh = self.open(self.store.create_thread(self.story_id))
        self.assertEqual(fresh.profile("Alex")["personality"], "Loud.")
        self.assertEqual(fresh.user_character["personality"], "Grumpy.")

    def test_an_older_save_gets_its_copy_when_first_opened(self):
        settings = self.store.get_thread(self.thread_id)["settings"]
        settings.pop("cards")
        self.store.update_thread_settings(self.thread_id, settings)
        self.store.sync_story("Test Story", [dict(CAST[0], personality="Loud."), *CAST[1:]], USER)
        older = self.open()
        self.assertEqual(older.profile("Alex")["personality"], "Loud.")   # today's card
        self.assertIn("cards", self.store.get_thread(self.thread_id)["settings"])
        self.store.sync_story("Test Story", CAST, USER)
        self.assertEqual(self.open().profile("Alex")["personality"], "Loud.")   # kept from then on

    def test_someone_new_to_the_story_joins_with_a_copy(self):
        self.store.sync_story("Test Story", [*CAST, {"name": "Sam", "personality": "Quiet."}], USER)
        conv = self.open()
        self.assertIn("Sam", conv.character_names)
        self.assertEqual(conv.new_card_copies, ["Sam"])
        self.assertEqual(self.open().new_card_copies, [])

    def test_someone_no_longer_in_the_story_leaves(self):
        self.store.sync_story("Test Story", CAST[:2], USER)
        self.assertEqual(self.open().character_names, ["Alex", "Jordan"])

    def test_forks_and_restores_keep_the_copy(self):
        self.say("Hi", "Alex")
        self.conv.save_point("start")
        self.store.sync_story("Test Story", [dict(CAST[0], personality="Loud."), *CAST[1:]], USER)
        conv = self.open()
        conv.update_card_copy("Alex", ["personality"])
        for copy_id in (conv.fork(), conv.restore_point("start")):
            self.assertEqual(self.open(copy_id).profile("Alex")["personality"], "Loud.")


if __name__ == "__main__":
    unittest.main()
