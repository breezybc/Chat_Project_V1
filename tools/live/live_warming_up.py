"""Live check of characters changing over a playthrough: Maddie and Bonnie
warming up to each other.

Plays scenes where the rivals have to work together, then runs each way of
changing a character mid-story, printing their feelings toward each other
after every step:

1. play: a drill, an injury scare, a win two weeks later, trivia night;
2. /evolve for both, accepting every usable suggestion (this playthrough);
3. /add Bonnie ... -> (p)laythrough: a hand-written change, this playthrough only;
4. a card-file edit and /reload (Maddie's starting warmth toward Bonnie);
5. two more turns, to see how they talk to each other now;
6. /bake Bonnie playthrough, then reload: the card takes this playthrough's
   version, nothing is applied twice.

    python tools/live/live_warming_up.py [--work DIR]
"""

import json
import logging

from live_setup import fresh_story, play, show_message

from card_edits import bake_card, is_pinned, propose_evolution, read_card, sort_notes, write_card
from character_arcs import describe_changes
from conversation import Conversation
from main import reload_report
from story_pack import load_pack

logging.basicConfig(level=logging.WARNING, format="   [log %(name)s] %(message)s")

SCENES = [
    "*Coach pairs Bonnie and Maddie for the two-v-two finishing drill, and they win every "
    "round.* That's the first time all preseason you two haven't fought over the ball. Coach noticed.",
    "/continue",
    "*In the training room after practice, Maddie's hamstring locks up on the table. Bonnie is "
    "the only other player there.* Bonnie, can you hold her leg straight while I grab Sam?",
    "/continue",
    "*Two weeks later, after the win at Duke, where Maddie's assist set up Bonnie's winner.* "
    "Great game, both of you. That assist was unreal.",
    "/continue",
    "*Trivia night at the Rat. Priya has put Bonnie and Maddie on the same team.* So which one "
    "of you is captain tonight?",
    "/continue",
]
AFTER = [
    "*Next morning, a Breakaway camera finds the two of them stretching side by side.* Dana "
    "wants a shot of the big rivalry. Are you two still rivals?",
    "/continue",
]
PAIR = ("Maddie", "Bonnie")
DIMS = ("trust", "warmth", "respect", "tension")
HAND_NOTE = "Has started saving Maddie a seat on the team bus, and pretends it's a coincidence."

store, thread, pack, work = fresh_story(db="warming.db")
cast = [c["name"] for c in pack["characters"]] + [pack["user_character"]["name"]]


def on_event(event):
    kind = event["type"]
    if kind == "message":
        show_message(event)
    elif kind == "relationships":
        for change in event["changes"]:
            if (change["viewer"], change["other"]) in (PAIR, PAIR[::-1]):
                print(f"   [change] {change['viewer']} on {change['other']}: "
                      f"{change['dimension']} {change['change']:+d}")
    elif kind == "secret":
        print(f"   [secret guard] {event['speaker']} ({event['action']}): {event['lines']} "
              f"in front of {event['unaware']}")
    elif kind == "echo":
        print(f"   [echo] {event['speaker']} ({event['action']}): {event['lines']}")
    elif kind == "end":
        print(f"   [end] {event.get('reason', '')}")
    elif kind in ("notice", "limit"):
        print(f"   [{kind}] {event.get('text') or event}")


def feelings(conv, label):
    rel = conv.relationships
    print(f"\n--- {label} ---")
    for viewer, other in (PAIR, PAIR[::-1]):
        values = ", ".join(f"{dim} {rel.value(viewer, other, dim):+d}" for dim in DIMS)
        print(f"   {viewer} -> {other}: {values}")
    for viewer, other in (PAIR, PAIR[::-1]):
        print(f"   {viewer}'s note on {other}: "
              f"{conv.profile(viewer)['relationships'].get(other, {}).get('note', '')}")


def reopen():
    return Conversation(store, thread, on_event=on_event)


def reload(conv):
    """What /reload does: re-read the pack, re-import it, reopen the thread."""
    store.sync_pack(load_pack(work / "pitch_rivals"))
    new = reopen()
    print("\n[/reload report]")
    for line in reload_report(conv, new) or ["(no changes)"]:
        print(f"   {line}")
    for warning in new.arc_warnings:
        print(f"   [playthrough change warning] {warning}")
    return new


conversation = reopen()
feelings(conversation, "start (the cards as written)")

print("\n=== 1. Scenes ===")
for index in range(0, len(SCENES), 2):
    play(conversation, SCENES[index:index + 2])
    feelings(conversation, f"after scene {index // 2 + 1}")

print("\n=== 2. /evolve Maddie, Bonnie (accept every usable suggestion) ===")
for name in PAIR:
    card = conversation.card_profile(name)
    protected = (card.get("pinned") or []) + [
        c["text"] for c in conversation.arc_changes(name) if is_pinned(c) and c.get("text")
    ]
    proposals = propose_evolution(
        conversation.profile(name), protected, conversation.history, cast,
        original=card, memories=conversation.remembered(name),
    )
    for proposal in proposals:
        print(f"   {name}: {json.dumps(proposal, ensure_ascii=False)}")
    usable = [{**p, "by": "engine", "pinned": False} for p in proposals if not p["problem"]]
    if usable:
        conversation.accept_arc_changes(name, usable)
feelings(conversation, "after /evolve")

print("\n=== 3. /add Bonnie: ... -> (p)laythrough ===")
result = sort_notes(conversation.profile("Bonnie"), [HAND_NOTE], cast)[0]
for change in result["changes"]:
    print(f"   sorted: {json.dumps(change, ensure_ascii=False)}")
usable = [
    {**c, "by": "user", "pinned": True, "reason": f'your note: "{HAND_NOTE}"'}
    for c in result["changes"] if c["action"] != "none" and not c["problem"]
]
if usable:
    conversation.accept_arc_changes("Bonnie", usable)
for name in PAIR:
    print(f"\n   /card {name}, changed in this playthrough:")
    for line in describe_changes(conversation.arc_changes(name)):
        print(f"   {line}")

print("\n=== 4. Edit maddie.json (warmth toward Bonnie +1 band) and /reload ===")
maddie_path = work / "pitch_rivals" / "characters" / "maddie.json"
data = read_card(maddie_path)
entry = data["relationships"]["Bonnie"]
entry["warmth"] = min(2, entry.get("warmth", 0) + 1)
write_card(maddie_path, data)
conversation = reload(conversation)
feelings(conversation, "after the card edit")

print("\n=== 5. Two more turns ===")
play(conversation, AFTER)
feelings(conversation, "after the last scene")

print("\n=== 6. /bake Bonnie playthrough, then /reload ===")
bonnie_path = work / "pitch_rivals" / "characters" / "bonnie.json"
baked, differences = bake_card(read_card(bonnie_path), conversation.arc_changes("Bonnie"))
for field, before, after in differences:
    print(f"   {field}\n      was: {before}\n      now: {after}")
write_card(bonnie_path, baked)
conversation = reload(conversation)
print(f"   playthrough warnings after bake: {conversation.arc_warnings or 'none'}")
fresh = Conversation(store, store.create_thread(store.find_story("Pitch Rivals")))
note = fresh.profile("Bonnie")["relationships"]["Maddie"]["note"]
print(f"   a new playthrough starts with Bonnie's note on Maddie: {note}")

store.close()
print(f"\nwork folder: {work}")
