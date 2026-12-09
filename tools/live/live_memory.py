"""Live memory check (Phase 4.3): scenes end, memories are written, and the
right people know them.

    python tools/live/live_memory.py [--work DIR]

Pitch Rivals: a promise asked for in the locker room, a whispered question
about Bonnie's ankle, a move to the field, an off-screen /continue, then the
next morning. Prints every memory as it's written, /memories at the end,
and what Maddie, Malik and Bonnie each remember. Then replay the first
extraction with tools/live/replay_memory.py --work DIR.
"""

from live_setup import fresh_story, play, show_message

from conversation import Conversation

TURNS = [
    "*In the locker room before practice, Eric sits down between Bonnie and Maddie.* Coach is naming the "
    "captain for the Duke game on Friday. Maddie, if it's you, promise me Bonnie still takes the penalty kicks?",
    "*Eric notices Bonnie wincing as she tapes her right ankle, and leans in so only she can hear.* "
    "Is your ankle okay? I won't tell anyone.",
    "*Eric heads out to the practice field with the team.* Okay, let's see these drills.",
    "/continue",
    "*The next morning, Eric finds Malik at the campus coffee cart.* Did you hear who Coach picked as captain?",
    "*Eric jogs over to Maddie by the team bus.* So, about that promise yesterday. Penalty kicks?",
]

store, thread, pack, work = fresh_story(db="memory.db")


def on_event(event):
    if event["type"] == "message":
        show_message(event)
    elif event["type"] == "memory":
        for item in event["added"]:
            print(f"   [MEMORY {item['kind']} i{item['importance']}] {item['text']}  -- known by {item['knowers']}")
        for item in event["resolved"]:
            print(f"   [PROMISE {item['status']}] {item['text']}")
        for item in event["shared"]:
            print(f"   [TOLD {item['with']}] {item['text']}")
        if event["summary"]:
            print(f"   [SUMMARY] {event['summary']}")
    elif event["type"] == "notice":
        print(f"   [notice] {event['text']}")


conversation = Conversation(store, thread, on_event=on_event)
for text in TURNS:
    play(conversation, [text])
    memory = conversation.memory
    print(f"   [scene: Eric at {conversation.scene_manager.active_location()}, day {memory.day + 1}, "
          f"covered {memory.state['covered']}/{len(conversation.history)}]")

print("\n===== /memories =====")
print(conversation.memory.describe())
everyone = conversation.character_names + [conversation.user_character["name"]]
for name in ("Maddie", "Malik", "Bonnie"):
    print(f"\n===== {name}'s block =====")
    print(conversation.memory.block(name, everyone, None, conversation.history, conversation.scene_manager.same_place))
store.close()
print(f"\nwork folder: {work}")
