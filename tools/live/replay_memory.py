"""Replay the first scene's memory extraction from a live_memory.py run.

    python tools/live/replay_memory.py --work DIR [--runs 5] [--messages 7]

Uses the database live_memory.py left in DIR. Each run copies it, deletes
the memories, and extracts the first `--messages` messages again with the
current prompt, so a prompt change can be checked without replaying the
whole story. A database from before schema 9 is upgraded on the copy; facts
print their subject and what about them, and conversations show as their
own kind.
"""

import shutil
import sys
from pathlib import Path

from live_setup import option

from conversation import Conversation
from llm_client import generate_memory_response
from storage import Store

if option("work") is None:
    sys.exit("Pass --work DIR: the folder a live_memory.py run printed.")
work = Path(option("work"))
runs, messages = int(option("runs", 5)), int(option("messages", 7))
for run in range(runs):
    for suffix in ("", "-wal", "-shm"):
        if (work / f"memory.db{suffix}").exists():
            shutil.copy(work / f"memory.db{suffix}", work / f"replay.db{suffix}")
    store = Store(work / "replay.db")
    conversation = Conversation(store, 1)
    store.conn.execute("DELETE FROM memories")
    history = conversation.history[:messages]
    for entry in history:
        entry["memory_state"] = {**(entry.get("memory_state") or {}), "covered": 0}
    conversation.memory.state["covered"] = 0
    report = conversation.memory.update(history, conversation.scene_manager.same_place, generate_memory_response)
    print(f"--- run {run + 1}")
    for item in report["added"]:
        # Schema 9 layers: a fact says who it is about and what about them.
        about = f" {item.get('subject')} / {item.get('attribute')}" if item["kind"] == "fact" else ""
        print(f"  [{item['kind']} i{item['importance']}{about}] {item['text']} -- known by {item['knowers']}")
    for item in report["reinforced"]:
        print(f"  [again, {item['times']} times] {item['text']}")
    for item in report["updated"]:
        print(f"  [fact updated] {item['old']} -> {item['new']}")
    store.close()
