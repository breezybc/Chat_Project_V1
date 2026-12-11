"""Offline tests for the database-backed engine, with all model calls faked."""

import hashlib
import json
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import agency as agency_module  # noqa: E402
import conversation as conversation_module  # noqa: E402
import scene_manager  # noqa: E402
import turn_router  # noqa: E402
from conversation import Conversation  # noqa: E402
from storage import Store  # noqa: E402

CAST = [
    {"name": "Alex", "personality": "Outgoing."},
    {"name": "Jordan", "personality": "Skeptical."},
    {"name": "Taylor", "personality": "Empathetic."},
]
USER = {"name": "Eric", "description": "A graduate.", "personality": "Curious."}


class FakeModels:
    """Scripted stand-ins for the router, character and scene-extraction calls."""

    def __init__(self):
        # Names to pick, in order (END when empty). An entry may also be a dict,
        # e.g. {"next_speaker": "Alex", "focus": "action"}; router() turns the
        # queue into the model's reading ("concerned" in this order).
        self.route_queue = []
        self.scene_updates = {}        # message substring -> list of updates
        self.fail_on_reply = None      # (exception, reply number) to raise
        self.replies = 0
        self.router_prompts = []       # system prompts the router received
        self.initiative = None         # the next reading's "initiative" (a name)
        self.turn_prompts = []         # (system prompt, turn prompt, num_predict)
        self.relationship_events = []  # one list of events per relationship call
        self.relationship_prompts = []
        self.outcome_events = []       # one list per outcomes call (user narration naming the cast)
        self.outcome_prompts = []
        self.memory_replies = []       # one dict per memory call (extraction or summary)
        self.scripted = {}             # name -> lines a character says next, one per turn
        self.memory_prompts = []       # (system prompt, prompt)
        self.state_replies = []        # one dict per scene review (character_state.py)
        self.state_prompts = []        # (system prompt, prompt)
        self.choice_replies = []       # one dict per check for a pick (error 93)
        self.choice_prompts = []
        self.time_skip_replies = []    # one dict per time-skip call (time_skip.py)
        self.time_skip_prompts = []    # (system prompt, prompt)

    def memory(self, system_prompt, user_prompt):
        self.memory_prompts.append((system_prompt, user_prompt))
        reply = self.memory_replies.pop(0) if self.memory_replies else {}
        return json.dumps(reply)

    def state(self, system_prompt, user_prompt):
        self.state_prompts.append((system_prompt, user_prompt))
        reply = self.state_replies.pop(0) if self.state_replies else {"characters": []}
        return json.dumps(reply)

    def time_skip(self, system_prompt, user_prompt):
        self.time_skip_prompts.append((system_prompt, user_prompt))
        reply = self.time_skip_replies.pop(0) if self.time_skip_replies else {"people": []}
        return json.dumps(reply)

    def agency(self, system_prompt, user_prompt, num_predict=0):
        return json.dumps({"proposal": {"found": False}, "revisits": [], "withdrawn": [],
                           "days_passed": 0, "circumstances_changed": []})

    def choice(self, system_prompt, user_prompt):
        self.choice_prompts.append(user_prompt)
        return json.dumps(self.choice_replies.pop(0) if self.choice_replies else {"pick": "something", "quote": ""})

    def relationships(self, system_prompt, user_prompt):
        self.relationship_prompts.append(user_prompt)
        events = self.relationship_events.pop(0) if self.relationship_events else []
        return json.dumps({"events": events})

    def outcomes(self, system_prompt, user_prompt):
        self.outcome_prompts.append(user_prompt)
        events = self.outcome_events.pop(0) if self.outcome_events else []
        return json.dumps({"events": events})

    def router(self, system_prompt, user_prompt):
        """The router's reading of the moment. The queued speakers become
        "concerned", in order; a queued "voice" becomes "addressed" and a
        queued "walk_on" is passed through. The router reads once per batch,
        so the whole queue goes into one reading."""
        self.router_prompts.append(system_prompt)
        queue, self.route_queue = self.route_queue, []
        reading = {"intensity": "low", "reason": "test", "addressed": [], "concerned": []}
        for i, entry in enumerate(queue):
            if isinstance(entry, str):
                entry = {"next_speaker": entry}
            if i == 0:
                reading.update({key: entry[key] for key in ("intensity", "focus") if key in entry})
            if entry.get("voice"):
                reading["addressed"].append(entry["voice"])
            elif entry.get("walk_on"):
                reading.update(walk_on=entry["walk_on"], walk_on_name=entry.get("walk_on_name"))
            elif entry.get("next_speaker") not in (None, "END"):
                reading["concerned"].append(entry["next_speaker"])
        if self.initiative:
            # The reading's "initiative": on /continue, or on a user turn
            # when someone's own reason bears on the scene (character state).
            reading["initiative"], self.initiative = self.initiative, None
        return json.dumps(reading)

    def character(self, system_prompt, conversation_prompt, *, think=False, num_predict=0):
        self.replies += 1
        self.turn_prompts.append((system_prompt, conversation_prompt, num_predict))
        if self.fail_on_reply and self.fail_on_reply[1] == self.replies:
            raise self.fail_on_reply[0]
        name = re.search(r"Write (\w+)'s next turn", conversation_prompt).group(1)
        if self.scripted.get(name):
            return f'*{name} nods.* {self.scripted[name].pop(0)}'
        # A different line each time: "Reply 2." and "Reply 3." read as echoes
        # of each other, and since error 51 (Dec 10) a reply cut to narration
        # only twice ends the batch instead of being saved.
        tag = hashlib.md5(str(self.replies).encode()).hexdigest()[:10]
        return f'*{name} nods.* "Reply {self.replies}, {tag}."'

    def scene(self, system_prompt, user_prompt):
        message = user_prompt.split("LATEST MESSAGE:", 1)[1]
        for needle, updates in self.scene_updates.items():
            if needle in message:
                return json.dumps({"updates": updates})
        return json.dumps({"updates": []})


class EngineTestCase(unittest.TestCase):
    def setUp(self):
        self.models = FakeModels()
        patches = [
            mock.patch.object(turn_router, "generate_router_response", self.models.router),
            mock.patch.object(conversation_module, "generate_response", self.models.character),
            mock.patch.object(scene_manager, "generate_scene_update", self.models.scene),
            mock.patch.object(agency_module, "generate_agency_response", self.models.agency),
            mock.patch.object(conversation_module, "generate_relationship_response", self.models.relationships),
            mock.patch.object(conversation_module, "generate_outcome_response", self.models.outcomes),
            mock.patch.object(conversation_module, "generate_choice_response", self.models.choice),
            mock.patch.object(conversation_module, "generate_memory_response", self.models.memory),
            mock.patch.object(conversation_module, "generate_state_response", self.models.state),
            mock.patch.object(conversation_module, "generate_time_skip_response", self.models.time_skip),
        ]
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)

        self.store = Store(":memory:")
        self.addCleanup(self.store.close)
        self.story_id = self.store.sync_story(
            "Test Story", CAST, USER, settings=getattr(self, "STORY_SETTINGS", None)
        )
        self.thread_id = self.store.create_thread(self.story_id)
        self.events = []
        self.conv = self.open()

    def open(self, thread_id=None):
        return Conversation(self.store, thread_id or self.thread_id, on_event=self.events.append)

    def say(self, text, *speakers, conv=None):
        self.models.route_queue = list(speakers)
        (conv or self.conv).user_message(text)

    def rows(self, thread_id=None):
        return self.store.load_messages(thread_id or self.thread_id)


class PersistenceTests(EngineTestCase):
    def test_turn_is_saved_and_reloaded(self):
        # An opening places only the people it names (Eric, Dec 9, error 49).
        self.models.scene_updates["walk into the cafe"] = [
            {"character": name, "location": "Cafe"} for name in ("Eric", "Alex", "Jordan")]
        self.say("*I walk into the cafe. Alex and Jordan wave me over.* Hi!", "Alex", "Jordan")

        reopened = self.open()
        self.assertEqual(
            [(m["speaker"], m["turn"], m["batch"]) for m in reopened.history],
            [("Eric", 1, 0), ("Alex", 1, 1), ("Jordan", 1, 1)],
        )
        self.assertEqual(reopened.scene_manager.active_location(), "Cafe")
        self.assertEqual(reopened.current_turn, 1)

    def test_events_are_emitted_in_order(self):
        self.say("Hi", "Alex")
        # "perception": how the user's message reached people (perception.py).
        self.assertEqual(
            [event["type"] for event in self.events],
            ["perception", "route", "batch_status", "message", "end"],
        )
        self.assertEqual(self.events[3]["speaker"], "Alex")

    def test_settings_persist_per_thread(self):
        self.conv.set_thinking(True)
        self.conv.set_length_mode("high")
        reopened = self.open()
        self.assertTrue(reopened.thinking)
        self.assertEqual(reopened.length_mode, "high")

    def test_sync_story_replaces_cast(self):
        self.store.sync_story("Test Story", CAST[:2], USER)
        story = self.store.load_story(self.story_id)
        self.assertEqual([c["name"] for c in story["characters"]], ["Alex", "Jordan"])
        self.assertEqual(story["user_character"]["name"], "Eric")

    def test_foreign_keys_cascade(self):
        self.say("Hi", "Alex")
        self.store.conn.execute("DELETE FROM threads WHERE id = ?", (self.thread_id,))
        count = self.store.conn.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        self.assertEqual(count, 0)


class UndoTests(EngineTestCase):
    def test_undo_deletes_turn_permanently_and_restores_scene(self):
        self.models.scene_updates["cafe"] = [{"character": name, "location": "Cafe"} for name in ("Eric", "Alex")]
        self.models.scene_updates["park"] = [{"character": "Eric", "location": "Park"}]
        self.say("*I walk into the cafe. Alex is at the counter.*", "Alex")
        self.say("*I walk to the park.*", "Jordan")
        self.assertEqual(self.conv.scene_manager.active_location(), "Park")

        self.assertTrue(self.conv.undo_last_turn())
        self.assertEqual(self.conv.current_turn, 1)
        self.assertEqual(self.conv.scene_manager.active_location(), "Cafe")

        reopened = self.open()
        self.assertEqual(len(reopened.history), 2)
        self.assertEqual(reopened.scene_manager.active_location(), "Cafe")

    def test_undo_removes_continue_batches_too(self):
        self.say("Hi", "Alex")
        self.models.route_queue = ["Jordan"]
        self.conv.continue_conversation()
        self.conv.undo_last_turn()
        self.assertEqual(self.rows(), [])
        self.assertIsNone(self.conv.scene_manager.active_location())

    def test_undo_with_nothing_returns_false(self):
        self.assertFalse(self.conv.undo_last_turn())


class RollbackTests(EngineTestCase):
    def test_error_mid_batch_discards_whole_turn(self):
        self.say("First", "Alex")
        before = self.rows()
        self.models.fail_on_reply = (RuntimeError("ollama down"), 3)
        with self.assertRaises(RuntimeError):
            self.say("Second", "Jordan", "Taylor")
        self.assertEqual(self.rows(), before)
        self.assertEqual(self.conv.history, before)

    def test_ctrl_c_discards_whole_turn(self):
        self.models.fail_on_reply = (KeyboardInterrupt(), 1)
        with self.assertRaises(KeyboardInterrupt):
            self.say("Hi", "Alex")
        self.assertEqual(self.rows(), [])
        self.assertEqual(self.conv.current_turn, 0)


class ContinueAndRetryTests(EngineTestCase):
    def test_continue_adds_next_batch(self):
        self.say("Hi", "Alex")
        self.models.route_queue = ["Jordan"]
        self.assertTrue(self.conv.continue_conversation())
        self.assertEqual([(m["speaker"], m["batch"]) for m in self.rows()],
                         [("Eric", 0), ("Alex", 1), ("Jordan", 2)])

    def test_retry_replaces_only_latest_batch(self):
        self.say("Hi", "Alex")
        self.models.route_queue = ["Jordan"]
        self.conv.continue_conversation()
        old_alex = self.rows()[1]

        self.models.route_queue = ["Taylor"]
        self.assertTrue(self.conv.retry())
        rows = self.rows()
        self.assertEqual([(m["speaker"], m["batch"]) for m in rows],
                         [("Eric", 0), ("Alex", 1), ("Taylor", 2)])
        self.assertEqual(rows[1], old_alex)
        self.assertEqual(self.conv.history, rows)

    def test_failed_retry_keeps_old_replies(self):
        self.say("Hi", "Alex")
        before = self.rows()
        self.models.route_queue = ["Jordan"]
        self.models.fail_on_reply = (RuntimeError("ollama down"), 2)
        with self.assertRaises(RuntimeError):
            self.conv.retry()
        self.assertEqual(self.rows(), before)
        self.assertEqual(self.conv.history, before)

    def test_retry_with_no_replies_runs_first_batch(self):
        self.say("Hi")  # router ends immediately: no replies
        self.models.route_queue = ["Alex"]
        self.conv.retry()
        self.assertEqual([(m["speaker"], m["batch"]) for m in self.rows()],
                         [("Eric", 0), ("Alex", 1)])


class ForkTests(EngineTestCase):
    def test_fork_copies_up_to_turn_and_is_independent(self):
        self.models.scene_updates["cafe"] = [
            {"character": name, "location": "Cafe"} for name in ("Eric", "Alex", "Jordan", "Taylor")]
        self.models.scene_updates["park"] = [{"character": "Eric", "location": "Park"}]
        self.say("*I walk into the cafe. Alex, Jordan and Taylor are at a table.*", "Alex")
        self.say("*We walk to the park.*", "Jordan")

        fork_id = self.conv.fork(up_to_turn=1)
        fork = self.open(fork_id)
        self.assertEqual(fork.current_turn, 1)
        self.assertEqual(fork.scene_manager.active_location(), "Cafe")
        self.assertEqual(self.store.get_thread(fork_id)["forked_from"], self.thread_id)

        self.say("Something new", "Taylor", conv=fork)
        self.assertEqual(len(self.rows(fork_id)), 4)
        self.assertEqual(len(self.rows()), 4)
        self.assertEqual(self.rows()[-1]["speaker"], "Jordan")

    def test_fork_whole_thread_by_default(self):
        self.say("Hi", "Alex")
        fork_id = self.conv.fork()
        self.assertEqual(
            [m["speaker"] for m in self.rows(fork_id)],
            [m["speaker"] for m in self.rows()],
        )

    def test_fork_rejects_out_of_range_turn(self):
        self.say("Hi", "Alex")
        for bad in (0, 2):
            with self.assertRaises(ValueError):
                self.conv.fork(up_to_turn=bad)


if __name__ == "__main__":
    unittest.main()
