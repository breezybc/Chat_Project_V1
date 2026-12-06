"""Live relationship check (Phase 4.2): what the tracker labels each batch,
how long the call takes, and the /relationships matrix at the end.

    python tools/live/live_relationships.py [--work DIR]
"""

import logging
import time

from live_setup import fresh_story, play, show_message

import conversation as conversation_module
from conversation import Conversation

logging.basicConfig(level=logging.WARNING, format="   [log %(name)s] %(message)s")

TURNS = [
    "*After practice, Eric finds Bonnie and Maddie still on the pitch, Malik leaning on the fence.* "
    "Coach said you two are rooming together in Durham this weekend.",
    "/continue",
    "Maddie, honestly, your sprint numbers were the best on the team today. Bonnie's dropped.",
    "/continue",
    "*Eric hands Bonnie an ice pack, quietly, away from the others.* For the ankle. I won't tell Sam. Yet.",
    "/continue",
]

real = conversation_module.generate_relationship_response
timings = []


def timed(system_prompt, prompt):
    start = time.time()
    out = real(system_prompt, prompt)
    timings.append(time.time() - start)
    print(f"   [relationship call {timings[-1]:.1f}s] raw: {out[:400]}")
    return out


conversation_module.generate_relationship_response = timed
store, thread, pack, work = fresh_story(db="relationships.db")


def on_event(event):
    if event["type"] == "message":
        show_message(event)
    elif event["type"] == "relationships":
        for e in event["events"]:
            print(f"   [event] {e['actor']} -> {e['target']}: {e['type']} matters={e['matters']} "
                  f"public={e['public']} ({e['reason']})")
        for c in event["changes"]:
            print(f"   [change] {c['viewer']} on {c['other']}: {c['dimension']} {c['change']:+d}")


conversation = Conversation(store, thread, on_event=on_event)
play(conversation, TURNS)
print("\n=== /relationships ===")
print(conversation.relationships.describe())
print("\n=== Bonnie's feelings block for the next turn ===")
print(conversation.relationships.feelings_block("Bonnie", ["Maddie", "Malik", "Eric"]))
print(f"\nrelationship calls: {len(timings)}, average {sum(timings) / max(1, len(timings)):.1f}s")
store.close()
print(f"work folder: {work}")
