"""Live relationship check (Phase 4.2): what the tracker labels each batch,
how long the call takes, and the /relationships matrix at the end.

    python tools/live/live_relationships.py [--work DIR]

ROADMAP task 16, step 3 (Dec 7): the turns include rivalry banter, and the
end prints what Python's checks did: how often the model's quote was really
in the messages (aim: at least 9 in 10), how often an event was ambiguous,
how many were dropped or halved, and the event types before and after
Python's call on teasing versus mocking. The ice pack handed over quietly,
away from the others, should come out private.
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
    # Rivalry banter (task 16): teasing, not mocking, unless the words sting.
    "*Back with the group.* Loser of tomorrow's sprint buys smoothies for the whole back line. "
    "Trash talk starts now. Maddie, you first.",
    "/continue",
    "Bonnie, your comeback?",
    "/continue",
    "*Maddie bumps Bonnie's shoulder on the way to the bench, grinning.* Okay, okay. Save it for the track.",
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


STATS = {"kept": 0, "quote_found": 0, "ambiguous": 0, "halved": 0, "dropped": 0, "private": 0,
         "model_types": {}, "final_types": {}, "relabelled": {}}
_NOT_FOUND = ("isn't in the messages", "only partly match", "no sentence found")


def count(e):
    STATS["kept"] += 1
    if e.get("evidence") and not any(any(part in why for part in _NOT_FOUND) for why in e.get("why") or []):
        STATS["quote_found"] += 1
    if e.get("ambiguous"):
        STATS["ambiguous"] += 1
        STATS["halved"] += 1     # an ambiguous event applies at half strength
    if not e.get("public", True):
        STATS["private"] += 1
    said = e.get("relabelled_from") or e["type"]
    STATS["model_types"][said] = STATS["model_types"].get(said, 0) + 1
    STATS["final_types"][e["type"]] = STATS["final_types"].get(e["type"], 0) + 1
    if e.get("relabelled_from"):
        key = f"{e['relabelled_from']} -> {e['type']}"
        STATS["relabelled"][key] = STATS["relabelled"].get(key, 0) + 1


def on_event(event):
    if event["type"] == "message":
        show_message(event)
    elif event["type"] == "relationships":
        for e in event["events"]:
            count(e)
            print(f"   [event] {e['actor']} -> {e['target']}: {e['type']} matters={e['matters']} "
                  f"public={e['public']} ({e['reason']})")
            print(f"      evidence ({e.get('said_by')}, narrated={e.get('narrated')}): {e.get('evidence')!r}")
            print(f"      ambiguous={e.get('ambiguous')} {e.get('why')}; target_aware={e.get('target_aware')}")
            if e.get("relabelled_from") or e.get("signs"):
                print(f"      model said {e.get('relabelled_from') or e['type']}; signs: {e.get('signs')}")
        for e in event.get("dropped", []):
            STATS["dropped"] += 1
            print(f"   [dropped] {e['actor']} -> {e['target']}: {e['type']} ({e.get('why')})")
        for c in event["changes"]:
            print(f"   [change] {c['viewer']} on {c['other']}: {c['dimension']} {c['change']:+d}")


conversation = Conversation(store, thread, on_event=on_event)
play(conversation, TURNS)
print("\n=== /relationships ===")
print(conversation.relationships.describe())
print("\n=== Bonnie's feelings block for the next turn ===")
print(conversation.relationships.feelings_block("Bonnie", ["Maddie", "Malik", "Eric"]))
print(f"\nrelationship calls: {len(timings)}, average {sum(timings) / max(1, len(timings)):.1f}s")
read = STATS["kept"] + STATS["dropped"]
print("\n=== Python's checks (task 16) ===")
print(f"events the model reported: {read}; kept {STATS['kept']}, dropped {STATS['dropped']}")
print(f"quote found in the messages: {STATS['quote_found']} of {read} "
      f"({100 * STATS['quote_found'] / max(1, read):.0f}%; aim 90%)")
print(f"ambiguous (applied at half strength): {STATS['ambiguous']} of {STATS['kept']}")
print(f"private (no witnesses): {STATS['private']}")
print(f"types as the model said them: {STATS['model_types']}")
print(f"types after Python's checks:  {STATS['final_types']}")
print(f"relabelled: {STATS['relabelled'] or 'none'}")
mocked = STATS["final_types"].get("mocked", 0)
banter = mocked + STATS["final_types"].get("teased", 0)
print(f"mocked share of banter: {mocked} of {banter}")
store.close()
print(f"work folder: {work}")
