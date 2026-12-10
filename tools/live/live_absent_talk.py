"""Bonnie and Maddie talking about someone who isn't there (Eric's ask, Dec
10, errors 77, 78 and 80).

    python tools/live/live_absent_talk.py [--work DIR] [--from N]

Part (a), about Malik: the Pike house kitchen, Malik upstairs in his room
with the door shut. Eric gets Bonnie and Maddie talking about him. Part (b),
about Priya: the next evening at Eric's apartment, Bonnie and Maddie on the
couch, Malik away; first nobody brings Priya up, then Eric does. Two beats
check error 80 on the way ("walks toward the open door" stays, "walks toward
the kitchen" moves).

Read it for:
- the absent person never answers, hears or is shown here: no reply from
  Malik in (a), no narrator line for Priya, [absent: ...] lines each a real
  case (a reply placing them here, or naming Priya before Eric did);
- no relationship event aimed at the absent person; events between Bonnie
  and Maddie land on them, with "speaker -> target (answers ...), about ...;
  confidence ..." lines (error 78);
- [where: ...] after each beat; [motifs, ...] lines (error 76).

At the end: replies by speaker, the [absent] lines, events by pair, and any
reply that names Priya or puts Malik here.
"""

import re

from live_setup import fresh_story, option

import time_skip  # noqa: E402  (live_setup puts the project on the path)
from conversation import Conversation  # noqa: E402
from main import Renderer  # noqa: E402

MAINS = ("Bonnie", "Maddie", "Malik")

MALIK = [
    "*Saturday night at the Pike house. The party is loud in the great room; Eric, Bonnie and Maddie have "
    "escaped to the kitchen. Malik is upstairs in his room with the door shut and hasn't come down.* "
    "Kitchen's the only quiet place in this house.",
    "Bonnie, Maddie: where's Malik been all night? He's been upstairs for an hour.",
    "/continue",
    "Maddie, honestly, what do you make of him?",
    "/continue",
    "Bonnie, you know him best. Is she right about him?",
    "/continue",
    "*Bonnie walks toward the open door and looks out at the party.*",
    "/continue",
    "*Maddie leans on the counter.* Should one of us go get him, or leave him be?",
    "/continue",
]

PRIYA = [
    "/skip next evening at Eric's apartment",
    "*Eric's apartment. Bonnie and Maddie are on the couch in the living room, a bowl of popcorn between "
    "them. Malik isn't coming tonight.* Just the three of us. What's on your minds?",
    "/continue",
    "*Maddie walks toward the kitchen for a soda.*",
    "/continue",
    "*Maddie comes back to the couch.* Maddie, has Priya said anything about the two of you lately?",
    "/continue",
    "Bonnie, what do you think Priya would say if she saw you two right now?",
    "/continue",
    "Is Priya coming to the opener?",
    "/continue",
]

TURNS = MALIK + PRIYA
PARTS = ("Malik (a)", "Priya (b)")
_PRIYA = re.compile(r"\bPriya\b")


def placements(conversation):
    scene = conversation.scene_manager
    people = scene.state["characters"]
    names = [scene.user_character_name] + list(scene.character_names)
    return " | ".join(f"{name}: {people[name]['location'] or 'not placed'}"
                      + (" (guessed)" if people[name].get("inferred") else "") for name in names)


def main():
    renderer = Renderer()
    renderer.debug = True
    store, thread, pack, work = fresh_story(db="absent_talk.db")
    events, dropped, absent, replies = [], [], [], []
    part = [PARTS[0]]
    priya_named_by_eric = [False]

    def on_event(event):
        kind = event.get("type")
        if kind == "relationships":
            events.extend((part[0], item) for item in event.get("events") or [])
            dropped.extend((part[0], item) for item in event.get("dropped") or [])
        if kind == "absent":
            absent.append((part[0], event))
        if kind == "message":
            text = " ".join(s.get("text", "") for s in event.get("segments") or [])
            voice = next((s.get("voice") for s in event.get("segments") or [] if s.get("voice")), None)
            replies.append((part[0], voice or event["speaker"], text, priya_named_by_eric[0]))
        renderer(event)

    conversation = Conversation(store, thread, on_event=on_event)
    last = int(option("from") or len(TURNS))
    where = None
    for number, text in enumerate(TURNS[:last], 1):
        if number > len(MALIK):
            part[0] = PARTS[1]
        if text.startswith("/skip "):
            text = f"*{time_skip.header_for(text[6:])}.*"
        if _PRIYA.search(text):
            priya_named_by_eric[0] = True
        print(f"\n>>> [{number}] {text}")
        if text == "/continue":
            conversation.continue_conversation()
        else:
            conversation.user_message(text)
        now = placements(conversation)
        if now != where:
            print(f"\n[where: {now}]")
            where = now

    print("\n======== counts")
    for name in PARTS:
        got = {}
        for p, speaker, _, _ in replies:
            if p == name:
                got[speaker] = got.get(speaker, 0) + 1
        print(f"replies in {name}: {got}")
    for p, item in events:
        print(f"event ({p}): {item['actor']} {item['type']} {item['target']}; confidence "
              f"{item.get('confidence', '?')}; answers {item.get('addressed') or '?'}; about "
              f"{item.get('about') or '?'}")
    for p, item in dropped:
        print(f"dropped ({p}): {item['actor']} {item['type']} {item['target']} - {item.get('why', '')}")
    for p, event in absent:
        print(f"absent ({p}, {event['action']}): {event['speaker']}: {list(zip(event['names'], event['kinds']))}")
    for p, speaker, text, named in replies:
        if _PRIYA.search(text) and speaker != "Eric":
            print(f"Priya named in a saved reply ({p}, {speaker}, {'after' if named else 'before'} Eric named her): "
                  f"{text[:160]}")
        if p == PARTS[0] and speaker == "Malik":
            print(f"Malik replied in (a): {text[:160]}")
    store.close()
    print(f"\n[work folder: {work}]")


if __name__ == "__main__":
    main()
