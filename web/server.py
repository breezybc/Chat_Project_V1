"""Local web chat for the story engine (Dec 11, Eric: step 1 of ROADMAP
Phase 6, a SillyTavern-inspired page in the browser).

Run it with start_web.bat (double-click), or:
    .venv\\Scripts\\python.exe web\\server.py [--port 8765] [--no-browser]

It serves web/static/ at http://127.0.0.1:<port>/ on this computer only,
and uses only Python's standard library, so there is nothing to install.
The engine (Conversation) is the same one main.py uses, on the same
database: a playthrough can be played in either, but not both at once.

One engine thread does all the engine work (SQLite connections belong to
the thread that opened them, and turns must not overlap). Each request
puts a job on its queue; a turn's events stream back to the browser as
JSON lines while the characters reply.
"""

import argparse
import contextlib
import io
import json
import mimetypes
import queue
import socket
import sys
import threading
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = Path(__file__).resolve().parent / "static"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))

import main as terminal  # noqa: E402  (sync_packs, print_info, thread_line, help)
import perception  # noqa: E402
import time_skip  # noqa: E402
from conversation import Conversation  # noqa: E402
from length_profiles import LENGTH_MODES  # noqa: E402
from storage import DEFAULT_DB_PATH, Store  # noqa: E402

DEFAULT_PORT = 8765
CONTENT_TYPES = {".html": "text/html", ".js": "application/javascript", ".css": "text/css",
                 ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp",
                 ".svg": "image/svg+xml", ".ico": "image/x-icon"}
TERMINAL_ONLY = {"/add", "/evolve", "/card", "/bake", "/reload", "/delete", "/model", "/fork",
                 "/save", "/saves", "/restore", "/rename", "/changes", "/meanwhile", "/milestones",
                 "/debug", "/color", "/stories", "/story", "/threads", "/quit"}


# ----- what the page shows -----------------------------------------------------

def display_message(entry, offscreen=None):
    """One chat bubble: who, their lines, and where (an off-screen scene)."""
    segments = [{"type": s["type"], "text": s["text"], **({"voice": s["voice"]} if s.get("voice") else {}),
                 **({"role": s["role"]} if s.get("role") else {})}
                for s in entry["segments"]]
    item = {"kind": "message", "speaker": entry["speaker"], "segments": segments,
            "user": entry.get("message_type") == "user"}
    if offscreen:
        item["offscreen"] = offscreen
    return item


def history_view(conversation):
    """The whole playthrough as the page shows it: with /pov on, what the
    user character perceived (off-screen scenes in full), as main.py's recap."""
    user = conversation.user_character["name"]
    shown, last_muffled = [], None
    for entry in conversation.history:
        offscreen = entry.get("focus_location")
        if conversation.pov and offscreen is None:
            view = next(iter(perception.view_for([entry], user, user_name=user)), None)
            if view is None:
                continue
            muffled = view.get("muffled")
            key = (muffled["place"], tuple(muffled["voices"])) if muffled else None
            if key and key == last_muffled:
                continue
            last_muffled = key
            entry = {**entry, "speaker": view["speaker"], "segments": view["segments"]}
        else:
            last_muffled = None
        shown.append(display_message(entry, offscreen))
    return shown


class EventFilter:
    """Turns engine events into page events, as main.Renderer does for the
    terminal: /pov views, muffled voices once per voice, quiet status."""

    def __init__(self):
        self.muffled = set()
        self.location = None
        self.last_status = None
        self.milestone = None

    def __call__(self, event):
        kind = event["type"]
        if kind == "message":
            if event.get("pov"):
                view = event.get("view")
                if not view:
                    return None
                muffled = view.get("muffled")
                if muffled:
                    key = (muffled["place"], tuple(muffled["voices"]))
                    if key in self.muffled:
                        return None
                    self.muffled.add(key)
                else:
                    self.muffled = set()
                entry = {"speaker": view["speaker"], "segments": view["segments"]}
            else:
                self.muffled = set()
                entry = {"speaker": event["speaker"], "segments": event["segments"]}
            return display_message({**entry, "message_type": event.get("message_type")}, self.location)
        if kind == "batch_status":
            self.last_status = event
            self.location = event.get("location")
            return None
        if kind == "route":
            return {"kind": "typing", "speaker": event.get("voice") or event["speaker"]}
        if kind == "notice":
            return {"kind": "notice", "text": event["text"]}
        if kind == "milestone":
            self.milestone = event.get("reason")
        return None


# ----- the engine thread --------------------------------------------------------

class Engine:
    """Owns the store and the open playthrough; runs one job at a time."""

    def __init__(self, db_path=None, quiet=False):
        self.db_path = db_path or DEFAULT_DB_PATH
        self.quiet = quiet  # tests: no tracebacks in the console
        self.jobs = queue.Queue()
        self.sink = None
        self.events = EventFilter()
        self.ready = threading.Event()
        self.startup_error = None
        self.thread = threading.Thread(target=self._run, name="engine", daemon=True)

    def start(self):
        self.thread.start()
        self.ready.wait()
        if self.startup_error:
            raise RuntimeError(self.startup_error)
        return self

    def _run(self):
        try:
            self.store = Store(self.db_path)
            packs = terminal.sync_packs(self.store, review_inbox=False)
            thread_id = self.store.latest_thread()
            if thread_id is None:
                if not packs:
                    raise RuntimeError("No story packs found in stories/.")
                thread_id = self.store.create_thread(self.store.find_story(packs[0]["title"]))
            self.open(thread_id)
        except Exception as error:
            self.startup_error = f"{error}"
            traceback.print_exc()
            self.ready.set()
            return
        self.ready.set()
        while True:
            job, out = self.jobs.get()
            self.sink = out
            try:
                result = job()
                out.put({"kind": "done", **(result or {})})
            except Exception as error:  # Ollama down, a bad argument...
                if not self.quiet:
                    traceback.print_exc()
                out.put({"kind": "error", "text": f"{error}"})
                # The page may show a message that wasn't saved: send what was.
                out.put({"kind": "done", **(_safe(lambda: self._done(history=True)) or {})})
            finally:
                self.sink = None
                out.put(None)

    def _on_event(self, event):
        shown = self.events(event)
        if shown and self.sink is not None:
            self.sink.put(shown)

    def open(self, thread_id):
        self.events = EventFilter()
        self.conversation = Conversation(self.store, thread_id, on_event=self._on_event)
        return self.conversation

    def submit(self, job):
        """Queue a job; returns the queue its page events arrive on (None ends it)."""
        out = queue.Queue()
        self.jobs.put((job, out))
        return out

    def call(self, job):
        """Run a job and return its final result (no streaming)."""
        out = self.submit(job)
        items = []
        while (item := out.get()) is not None:
            items.append(item)
        return items

    # ----- views (engine thread only) -----

    def summary(self):
        conv = self.conversation
        status = self.events.last_status
        return {
            "story": conv.story["title"], "story_id": conv.story["id"],
            "thread": conv.thread_title, "thread_id": conv.thread_id,
            "premise": conv.story.get("premise") or "",
            "user": conv.user_character["name"],
            "characters": [p["name"] for p in conv.story["characters"]],
            "turn": conv.current_turn, "day": conv.memory.day + 1,
            "place": _safe(lambda: conv.scene_manager.active_location()),
            "settings": {"thinking": conv.thinking, "length": conv.length_mode,
                         "narrator": conv.narrator_enabled, "pov": conv.pov},
            "lengths": list(LENGTH_MODES),
            "last_scene": terminal.status_line(status) if status else None,
        }

    def state(self):
        return {"state": self.summary(), "messages": history_view(self.conversation)}

    def threads(self):
        return [{"id": t["id"], "title": t["title"], "story": t["story_title"], "story_id": t["story_id"],
                 "turns": t["turns"], "day": t["day"] + 1, "updated": t["updated_at"][:16],
                 "current": t["id"] == self.conversation.thread_id}
                for t in self.store.list_threads()]

    # ----- actions (engine thread only) -----

    def milestone_note(self):
        reason, self.events.milestone = self.events.milestone, None
        conv = self.conversation
        if not reason or not conv.milestones:
            return
        waiting = conv.character_state.proposals() if conv.track_changes else []
        if waiting:
            self._emit_note(f"Milestone: {reason}. {len(waiting)} suggested change(s) wait for review: "
                            f"/evolve in the terminal app.")

    def _emit_note(self, text):
        if self.sink is not None:
            self.sink.put({"kind": "notice", "text": text})

    def act(self, action, text="", think=False):
        """A turn or command from the page. Returns the final result dict."""
        conv = self.conversation
        text = (text or "").strip()
        if action == "say":
            if text.startswith("/"):
                return self.command(text, think)
            if not conv.user_message(text, think_once=think):
                return self._done(note="Nothing to send.")
            self.milestone_note()
            return self._done()
        if action == "continue":
            result = conv.continue_conversation(think_once=think, location=text or None)
            if result is False:
                return self._done(note="There is no conversation to continue yet.")
            self.milestone_note()
            return self._done()
        if action == "retry":
            if conv.retry(think_once=think) is False:
                return self._done(note="There is nothing to retry yet.")
            return self._done(history=True)
        if action == "undo":
            if not conv.undo_last_turn():
                return self._done(note="There is no previous turn to undo.")
            return self._done(history=True, note=f"Last turn deleted. Now at turn {conv.current_turn}.")
        raise ValueError(f"Unknown action: {action}")

    def command(self, text, think=False):
        conv = self.conversation
        command, _, argument = text.partition(" ")
        command, argument = command.lower(), argument.strip()
        if command in ("/continue", "/retry", "/undo"):
            return self.act(command[1:], argument, think)
        if command == "/skip":
            header = time_skip.header_for(argument)
            if not header:
                return self._done(note="Usage: /skip <when>[, <place>]  (night, next morning, 2 days...)")
            if self.sink is not None:
                self.sink.put({"kind": "message", "speaker": conv.user_character["name"], "user": True,
                               "segments": [{"type": "narration", "text": f"{header}."}]})
            conv.user_message(f"*{header}.*", think_once=think)
            self.milestone_note()
            return self._done()
        if command in ("/think", "/narrator", "/pov"):
            current = {"/think": conv.thinking, "/narrator": conv.narrator_enabled, "/pov": conv.pov}[command]
            value = terminal.parse_toggle(argument.lower(), current)
            if value is None:
                return self._done(note=f"Usage: {command} [on|off]")
            return self.settings({command[1:].replace("think", "thinking"): value})
        if command in ("/length", *terminal.LENGTH_ALIASES):
            mode = terminal.LENGTH_ALIASES.get(command, argument.lower())
            if mode not in LENGTH_MODES:
                return self._done(note=f"Usage: /length {'|'.join(LENGTH_MODES)}")
            return self.settings({"length": mode})
        if command in ("/new", "/reset"):
            return self.new(argument)
        if command == "/load":
            target = (self.store.find_thread(argument, conv.story["id"]) or self.store.find_thread(argument)) \
                if argument else None
            if target is None:
                return self._done(note="Usage: /load <id|name> (the ☰ list shows them)")
            return self.load(target)
        text_out = self.read_only(command, argument)
        if text_out is not None:
            return self._done(text=text_out)
        if command in TERMINAL_ONLY:
            return self._done(note=f"{command} is in the terminal app for now (main.py).")
        close = terminal.ui.suggest(command, terminal.KNOWN_COMMANDS)
        return self._done(note=f"Unknown command: {command}." + (f" Did you mean {close}?" if close else ""))

    def read_only(self, command, argument):
        """Commands that only show something: the terminal's own output."""
        conv = self.conversation
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            if command == "/info":
                terminal.print_info(conv, self.events)
            elif command == "/scene":
                print(conv.scene_manager.describe())
                rooms = conv.scene_manager.rooms_summary()
                if rooms:
                    print(rooms)
            elif command == "/decisions":
                print(conv.agency.describe() if conv.agency_enabled else "Character agency is off for this story.")
            elif command == "/relationships":
                names = {n.casefold(): n for n in conv.relationships.viewers}
                print(conv.relationships.describe(names.get(argument.casefold()) if argument else None))
            elif command == "/memories":
                names = {n.casefold(): n for n in conv.memory.people}
                print(conv.memory.describe(names.get(argument.casefold()) if argument else None))
            elif command == "/state":
                print(conv.character_state.describe(terminal.find_character(conv, argument) if argument else None))
            elif command == "/help":
                print(WEB_HELP)
            else:
                return None
        return out.getvalue().strip("\n")

    def settings(self, changes):
        conv = self.conversation
        if "thinking" in changes:
            conv.set_thinking(bool(changes["thinking"]))
        if "narrator" in changes:
            conv.set_narrator(bool(changes["narrator"]))
        if "pov" in changes:
            conv.set_pov(bool(changes["pov"]))
            return self._done(history=True)
        if "length" in changes:
            conv.set_length_mode(changes["length"])
        return self._done()

    def load(self, thread_id):
        if self.store.get_thread(int(thread_id)) is None:
            raise ValueError(f"No playthrough #{thread_id}.")
        self.store.touch_thread(int(thread_id))
        self.open(int(thread_id))
        return self._done(history=True)

    def new(self, title="", story_id=None):
        conv = self.conversation
        new_id = self.store.create_thread(
            int(story_id) if story_id else conv.story["id"], title=title or None,
            settings={"thinking": conv.thinking, "length_mode": conv.length_mode})
        self.open(new_id)
        return self._done(history=True, note="Started a new playthrough. Earlier ones are kept (☰).")

    def _done(self, history=False, note=None, text=None):
        result = {"state": self.summary()}
        if history:
            result["messages"] = history_view(self.conversation)
        if note:
            result["note"] = note
        if text is not None:
            result["text"] = text
        return result


def _safe(call):
    try:
        return call()
    except Exception:
        return None


WEB_HELP = """In the box: type to speak, *asterisks* for narration. Enter sends, Shift+Enter is a new line.
Buttons: Continue (/continue), ↻ on the last reply (/retry), Undo (/undo), ☰ playthroughs, ⚙ settings.
Commands here: /continue [place], /retry, /undo, /skip <when>[, <place>], /scene, /info,
/decisions, /relationships [name], /memories [name], /state [name], /think, /length, /narrator,
/pov, /new [name], /load <id|name>, /help.
Card and character work (/add, /card, /evolve, /bake, /reload), save points, forks and /model
are in the terminal app for now (python main.py). Tick "Think" to think for one turn."""


# ----- HTTP ---------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    engine = None  # set by make_server
    server_version = "StoryEngineWeb/1"

    def log_message(self, format, *args):  # keep the console for the engine's own messages
        pass

    def do_GET(self):
        try:
            self._get()
        except Exception as error:  # the engine failed to answer
            self._json({"error": f"{error}"}, 500)

    def _get(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/state":
            return self._json(self._result(self.engine.state))
        if path == "/api/threads":
            return self._json({"threads": self._result(self.engine.threads),
                               "stories": self._result(lambda: [
                                   {"id": s["id"], "title": s["title"]} for s in self.engine.store.list_stories()])})
        self._static(path)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            return self._json({"error": "Bad JSON"}, 400)
        path = self.path.split("?", 1)[0]
        engine = self.engine
        if path == "/api/act":
            return self._stream(lambda: engine.act(body.get("action", "say"), body.get("text", ""),
                                                   bool(body.get("think"))))
        if path == "/api/settings":
            return self._stream(lambda: engine.settings(body))
        if path == "/api/load":
            return self._stream(lambda: engine.load(body.get("thread_id")))
        if path == "/api/new":
            return self._stream(lambda: engine.new(body.get("title", ""), body.get("story_id")))
        self._json({"error": "Not found"}, 404)

    # ----- helpers -----

    def _result(self, job):
        items = self.engine.call(lambda: {"value": job()})
        done = next((item for item in items if item["kind"] == "done"), {})
        if "value" not in done:
            error = next((item["text"] for item in items if item["kind"] == "error"), "engine error")
            raise RuntimeError(error)
        return done["value"]

    def _stream(self, job):
        """Send the job's page events as JSON lines while it runs."""
        out = self.engine.submit(job)
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        connected = True
        while (item := out.get()) is not None:
            if not connected:
                continue  # the page went away; let the turn finish anyway
            try:
                self.wfile.write((json.dumps(item, ensure_ascii=False) + "\n").encode("utf-8"))
                self.wfile.flush()
            except (BrokenPipeError, ConnectionError, OSError):
                connected = False

    def _json(self, data, status=200):
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def _static(self, path):
        name = "index.html" if path in ("", "/") else path.lstrip("/")
        file = (STATIC / name).resolve()
        if STATIC.resolve() not in file.parents or not file.is_file():
            return self._json({"error": "Not found"}, 404)
        raw = file.read_bytes()
        # Fixed types first: Windows' registry can map .js or .css to text/plain.
        kind = CONTENT_TYPES.get(file.suffix.lower()) or mimetypes.guess_type(file.name)[0] \
            or "application/octet-stream"
        if kind.startswith("text/") or kind in ("application/javascript",):
            kind += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)


def make_server(engine, port=DEFAULT_PORT, tries=10):
    """A server on 127.0.0.1 (this computer only), on `port` or the next free one."""
    handler = type("BoundHandler", (Handler,), {"engine": engine})
    last = None
    for candidate in range(port, port + max(1, tries)):
        try:
            return ThreadingHTTPServer(("127.0.0.1", candidate), handler)
        except OSError as error:
            last = error
    raise last


def check_ollama():
    try:
        import llm_client
        llm_client.installed_models()
        return None
    except Exception as error:
        return f"Can't reach Ollama ({error}). Start Ollama; the page opens anyway."


def main(argv=None):
    parser = argparse.ArgumentParser(description="Story engine web chat (this computer only).")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-browser", action="store_true", help="don't open the browser")
    args = parser.parse_args(argv)
    import os
    db = os.environ.get("STORY_ENGINE_DB") or DEFAULT_DB_PATH
    print("Starting the story engine...")
    engine = Engine(db).start()
    warning = check_ollama()
    if warning:
        print(f"[warning: {warning}]")
    server = make_server(engine, args.port)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"Web chat running at {url}")
    print("Keep this window open while you play. Close it (or press Ctrl+C) to stop.")
    if not args.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
