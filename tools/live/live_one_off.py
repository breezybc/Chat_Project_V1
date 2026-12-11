"""Live one-off character check (ROADMAP "Tests to run", row 4; built Dec 9,
4 PM): someone the story has no role for walks over, and the narrator
voices them briefly.

    python tools/live/live_one_off.py [--work DIR]

Expect the narrator to answer as Jess (or "Bonnie's friend") with one
visible detail and a short answer, no card personality; Jess kept out of
memory, relationships and character state; Bonnie, Maddie and Malik
carrying on after.
"""

import json

from live_setup import fresh_story, play, show_message

import walk_ons
from conversation import Conversation

TURNS = [
    "*Friday night at the Rat. Eric slides into the booth across from Bonnie, Maddie and Malik.* "
    "Okay, who's buying the first round?",
    "*Bonnie's friend Jess from the nursing program walks over to the table.*",
    "Jess, you coming to the game Saturday?",
    "/continue",
    "*Jess heads back to her own table.* So. Saturday. Who's starting up top?",
]

store, thread, pack, work = fresh_story(db="one_off.db")


def on_event(event):
    if event["type"] == "message":
        show_message(event)
    elif event["type"] == "route" and event.get("voice"):
        print(f"   [router: Narrator as {event['voice']} - {event['reason'][:160]}]")
    elif event["type"] == "cleanup" and event["removed"]:
        print(f"   [dropped] {event['removed']}")
    elif event["type"] == "notice":
        print(f"   [notice] {event['text']}")


conversation = Conversation(store, thread, on_event=on_event)
play(conversation, TURNS)
settings = conversation.story["settings"]
print("\nwalk-ons:", [(p["name"], p["role"]) for p in walk_ons.appeared(conversation.history, settings)])
for label, part in (("memory", conversation.memory.snapshot()),
                    ("relationships", conversation.relationships.snapshot()),
                    ("character state", conversation.character_state.snapshot())):
    text = json.dumps(part, ensure_ascii=False, default=str)
    print(f"Jess in {label}: {'yes' if 'Jess' in text else 'no'}")
store.close()
print(f"work folder: {work}")
