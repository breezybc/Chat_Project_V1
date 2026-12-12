"""Shared setup for the live scripts (they need Ollama running).

Each script plays a short scripted scene against the real model on a
throwaway copy of a story pack and a fresh database, so your own stories
and data/stories.db are never touched. Pass `--work DIR` to choose where the
copy goes (default: a new temp folder); the folder is printed at the end.
"""

import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "engine"))   # the engine's modules (Dec 11 tidy-up)


def option(name, default=None):
    """The value after `--name` on the command line, or `default`."""
    flag = f"--{name}"
    if flag in sys.argv:
        index = sys.argv.index(flag)
        if index + 1 < len(sys.argv):
            return sys.argv[index + 1]
    return default


def fresh_story(pack="pitch_rivals", db="live.db"):
    """(store, thread_id, pack, work_dir): a new thread on a copy of `pack`."""
    from storage import Store
    from story_pack import load_pack

    work = Path(option("work") or tempfile.mkdtemp(prefix="story_live_"))
    work.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(work / pack, ignore_errors=True)
    shutil.copytree(ROOT / "stories" / pack, work / pack)
    for leftover in work.glob(f"{db}*"):
        leftover.unlink()
    loaded = load_pack(work / pack)
    store = Store(work / db)
    return store, store.create_thread(store.sync_pack(loaded)), loaded, work


def play(conversation, turns):
    """Send each turn ("/continue" continues), printing what was sent."""
    for text in turns:
        print(f"\n>>> {text}")
        if text == "/continue":
            conversation.continue_conversation()
        else:
            conversation.user_message(text)


def show_message(event):
    """Print a message event, naming the side character the narrator voices."""
    voiced = next((s for s in event["segments"] if s.get("voice")), None)
    who = event["speaker"]
    if voiced:
        who += f" (as {voiced['voice']}" + (f", {voiced['role']})" if voiced.get("role") else ")")
    print(f"{who}: " + " / ".join(s["text"] for s in event["segments"]))
