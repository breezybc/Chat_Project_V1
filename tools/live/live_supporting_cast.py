"""Live supporting-cast check (ROADMAP 4.6): with Coach and Priya around, do
the main characters still write their lines, and does clean-up catch it?

    python tools/live/live_supporting_cast.py [--work DIR]

The narrator should voice Priya and Coach Reyes when they're addressed; the
counts at the end should show no lines tagged to them left in main
characters' replies.
"""

import re

from live_setup import fresh_story, play, show_message

import conversation as conversation_module
from conversation import Conversation
from story_pack import supporting_names

TURNS = [
    "*Coach Reyes blows the whistle to end the scrimmage. Priya jogs over to the bench where Eric is packing up the GPS vests.* "
    "Priya, you're vice-captain. Can you get Bonnie and Maddie to stop going after each other in drills?",
    "/continue",
    "Coach, do you want me to log the sprint numbers now or after film?",
    "/continue",
    "*Eric looks at Priya.* What did Coach say to you after the scrimmage?",
    "/continue",
]

store, thread, pack, work = fresh_story(db="supporting.db")
names = supporting_names(pack["settings"])
raw_replies, removed, voiced_turns = [], [], []
real = conversation_module.generate_response


def spy(*args, **kwargs):
    out = real(*args, **kwargs)
    raw_replies.append(out)
    return out


conversation_module.generate_response = spy


def on_event(event):
    if event["type"] == "message":
        if event.get("voice"):
            voiced_turns.append(event["voice"])
        show_message(event)
    elif event["type"] == "route" and event.get("voice"):
        print(f"   [router: Narrator as {event['voice']} - {event['reason']}]")
    elif event["type"] == "cleanup" and event["removed"]:
        removed.extend(event["removed"])
        print(f"   [dropped] {event['removed']}")
    elif event["type"] == "end":
        print(f"   [end] {event.get('reason', '')}")
    elif event["type"] in ("notice", "limit"):
        print(f"   [{event['type']}] {event.get('text') or event.get('count')}")
    elif event["type"] == "secret":
        print(f"   [secret guard] {event['speaker']} ({event['action']}) in front of "
              f"{', '.join(event['unaware'])}: {event['lines']}")


conversation = Conversation(store, thread, on_event=on_event)
play(conversation, TURNS)

names_pattern = "|".join(re.escape(name) for name in names)
tag = re.compile(r'"[^"]*"\s*,?\s*(' + names_pattern + r")\s+\w+", re.I)
lead = re.compile(r"(" + names_pattern + r")\s+\w+,\s*\"", re.I)


def tagged(text):
    return len(tag.findall(text)) + len(lead.findall(text))


main_lines = " ".join(s["text"] for e in conversation.history
                      if e["message_type"] == "character" and e["speaker"] != "Narrator" for s in e["segments"])
suspect = [reply for reply in raw_replies if tag.search(reply) or lead.search(reply)]
print(f"\nvoiced turns: {voiced_turns}")
print(f"replies: {len(raw_replies)}; raw replies with a line tagged to supporting cast: {len(suspect)}")
for reply in suspect:
    print("   RAW:", reply[:300].replace("\n", " "))
print(f"dropped by clean-up: {len(removed)}")
print(f"main-character lines tagged to supporting cast left: {tagged(main_lines)}")
store.close()
print(f"work folder: {work}")
