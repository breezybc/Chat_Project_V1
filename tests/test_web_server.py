"""Offline tests for the web chat (web/server.py, Dec 11): the page's state,
a turn streamed as JSON lines, retry, undo, commands, settings and
playthroughs, through a real local server with the model calls faked."""

import json
import shutil
import sys
import tempfile
import threading
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import server as web  # noqa: E402
from test_persistence import EngineTestCase  # noqa: E402


class WebServerTests(EngineTestCase):
    def setUp(self):
        super().setUp()  # starts the fake models
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.engine = web.Engine(self.dir / "web.db", quiet=True).start()
        self.server = web.make_server(self.engine, 0)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=20) as response:
            return response.read().decode("utf-8")

    def post(self, path, **body):
        request = urllib.request.Request(self.base + path, data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=30) as response:
            return [json.loads(line) for line in response.read().decode("utf-8").splitlines() if line.strip()]

    def say(self, text, *speakers):
        self.models.route_queue = list(speakers)
        return self.post("/api/act", action="say", text=text)

    def done(self, items):
        return next(item for item in items if item["kind"] == "done")

    def test_state_and_page(self):
        data = json.loads(self.get("/api/state"))
        self.assertEqual(data["state"]["story"], "Pitch Rivals")
        self.assertEqual(data["state"]["user"], "Eric")
        self.assertEqual(data["messages"], [])
        self.assertIn("<title>Story Engine</title>", self.get("/"))
        self.assertIn("function send", self.get("/app.js"))

    def test_files_outside_static_are_not_served(self):
        with self.assertRaises(urllib.error.HTTPError):
            self.get("/../server.py")
        with self.assertRaises(urllib.error.HTTPError):
            self.get("/%2e%2e/server.py")

    def test_a_turn_streams_typing_then_the_reply(self):
        items = self.say("Morning, Maddie. *I wave.*", "Maddie")
        kinds = [item["kind"] for item in items]
        self.assertEqual(kinds[0], "typing")
        message = next(item for item in items if item["kind"] == "message")
        self.assertEqual(message["speaker"], "Maddie")
        self.assertFalse(message["user"])
        self.assertEqual(kinds[-1], "done")
        self.assertEqual(self.done(items)["state"]["turn"], 1)
        history = json.loads(self.get("/api/state"))["messages"]
        self.assertEqual([m["speaker"] for m in history], ["Eric", "Maddie"])
        self.assertTrue(history[0]["user"])
        self.assertEqual(history[0]["segments"][1], {"type": "narration", "text": "I wave."})

    def test_retry_and_undo_send_the_history_back(self):
        self.say("Morning, Maddie.", "Maddie")
        first = json.loads(self.get("/api/state"))["messages"][-1]["segments"]
        self.models.route_queue = ["Maddie"]
        done = self.done(self.post("/api/act", action="retry"))
        self.assertEqual([m["speaker"] for m in done["messages"]], ["Eric", "Maddie"])
        self.assertNotEqual(done["messages"][-1]["segments"], first)
        done = self.done(self.post("/api/act", action="undo"))
        self.assertEqual(done["messages"], [])
        self.assertEqual(done["state"]["turn"], 0)

    def test_commands_in_the_box(self):
        self.say("Morning, Maddie.", "Maddie")
        scene = self.done(self.say("/scene"))
        self.assertIn("Maddie", scene["text"])
        info = self.done(self.say("/info"))
        self.assertIn("story day 1", info["text"])
        self.assertIn("terminal app", self.done(self.say("/evolve"))["note"])
        self.assertIn("Did you mean /scene", self.done(self.say("/scnee"))["note"])
        self.assertIn("terminal app", self.done(self.say("/help"))["text"])

    def test_settings(self):
        done = self.done(self.post("/api/settings", thinking=True, length="low"))
        self.assertTrue(done["state"]["settings"]["thinking"])
        self.assertEqual(done["state"]["settings"]["length"], "low")
        done = self.done(self.post("/api/settings", pov=False))
        self.assertFalse(done["state"]["settings"]["pov"])
        self.assertIn("messages", done)
        self.assertTrue(self.done(self.say("/narrator off"))["state"]["settings"]["narrator"] is False)

    def test_new_and_load_playthroughs(self):
        self.say("Morning, Maddie.", "Maddie")
        first = json.loads(self.get("/api/state"))["state"]["thread_id"]
        done = self.done(self.post("/api/new", title="Second try"))
        self.assertEqual(done["state"]["thread"], "Second try")
        self.assertEqual(done["messages"], [])
        threads = json.loads(self.get("/api/threads"))["threads"]
        self.assertEqual({t["title"] for t in threads} >= {"Second try"}, True)
        self.assertTrue(next(t for t in threads if t["title"] == "Second try")["current"])
        done = self.done(self.post("/api/load", thread_id=first))
        self.assertEqual(done["state"]["thread_id"], first)
        self.assertEqual(len(done["messages"]), 2)

    def test_an_engine_error_is_reported_and_the_page_resyncs(self):
        self.models.fail_on_reply = (RuntimeError("Ollama is not running"), 1)
        items = self.say("Morning, Maddie.", "Maddie")
        self.assertIn("Ollama is not running", next(i for i in items if i["kind"] == "error")["text"])
        self.assertIn("messages", self.done(items))


class EventFilterTests(EngineTestCase):
    def test_status_is_kept_not_shown_and_off_screen_is_marked(self):
        events = web.EventFilter()
        self.assertIsNone(events({"type": "batch_status", "turn": 2, "tier": "low", "focus": "talk",
                                  "source": "auto", "thinking": False, "location": "Pike House / Kitchen"}))
        shown = events({"type": "message", "speaker": "Malik", "pov": False,
                        "segments": [{"type": "dialogue", "text": "Hey."}]})
        self.assertEqual(shown["offscreen"], "Pike House / Kitchen")
        self.assertEqual(events.last_status["turn"], 2)
        self.assertIsNone(events({"type": "end", "reason": ""}))
        self.assertIsNone(events({"type": "message", "speaker": "Malik", "pov": True, "view": None,
                                  "segments": []}))


if __name__ == "__main__":
    import unittest
    unittest.main()
