"""A long Pitch Rivals run in three places, the main characters talking to
each other (Eric's ask, Dec 10).

    python tools/live/live_three_places.py [--work DIR] [--from N]

About forty turns: a third on the pitch at Cobb Stadium (a passing drill,
Bonnie against Maddie in a one-on-one contest, a scrimmage, Malik watching
from the fence), a third at the Pike house (Malik's room with Bonnie, then
the party downstairs when Maddie arrives), a third at Eric's apartment
(all three over for film night, the kitchen and the living room). Eric
mostly sets up scenes and turns the characters to each other ("Bonnie,
tell Maddie..."), with a /skip between places. Side characters stay out.

Read it for (ROADMAP row 9 and the "keep watching" row):
- relationship events between the AI characters: competing and working
  together as beat_fairly, impressed and teamed_up, banter as teased;
- [mix-up: ...] lines, each a real mix-up; [cleanup: ... tagged-on tic]
  lines; "babe" from Bonnie only, and fewer than dec9b's 17 in 25 replies;
- the ankle: mentions a turn below dec9b's 0.16, none outside Bonnie's own
  narration unless she takes a knock;
- everyone in the right place after each move ([where: ...] lines), lines
  given to the right person, nobody speaking for another or for Eric.

At the end: the relationship events by pair, "babe" and ankle counts by
speaker, and how many replies each main character got in each place.
`--from N` stops after turn N (for a short rerun of the start).
"""

import re

from live_setup import fresh_story, option

import time_skip  # noqa: E402  (live_setup puts the project on the path)
from conversation import Conversation  # noqa: E402
from main import Renderer  # noqa: E402

MAINS = ("Bonnie", "Maddie", "Malik")

PITCH = [
    "*Late afternoon at Cobb Stadium, the last practice before the opener. Coach Reyes sets up a passing "
    "drill and pairs Bonnie with Maddie. Malik leans on the fence by the bleachers, still in his football "
    "shorts, watching.* Passing pairs. You two are together, Coach's orders.",
    "Bonnie, tell Maddie what you want from her passes. She's the one feeding you.",
    "/continue",
    "*Coach calls a one-on-one: Maddie attacks, Bonnie defends, first to three. Maddie beats her twice "
    "down the right; Bonnie steals the third and scores the fourth.* Two-two. Next one wins it.",
    "*Bonnie wins the ball cleanly and pokes it past the cone.* Bonnie takes it, three-two. Maddie, "
    "anything to say to her?",
    "/continue",
    "*Water break. Malik walks over from the fence to the bench where both of them are drinking.* Malik, "
    "you saw that one-on-one. Who won it, honestly?",
    "Maddie, you've got an opinion on that, I can tell.",
    "/continue",
    "*The scrimmage. Coach puts Bonnie and Maddie on the same side against the starters. Bonnie's long "
    "ball finds Maddie, who scores.* That's the goal. Bonnie, say something nice to her. Just once.",
    "/continue",
    "*Practice ends. Bonnie unlaces her boots on the bench next to Maddie while Malik waits with Bonnie's "
    "bag.* Malik, are you two coming to the party tonight?",
    "Maddie, you should come too. Bonnie, tell her she's invited.",
    "/continue",
]

PIKE = [
    "/skip Saturday night, the Pike house",
    "*Upstairs in Malik's room at the Pike house, the bass from the party thumping through the floor. "
    "Bonnie sits on Malik's bed, Malik at his desk, Eric in the doorway with three drinks.* Brought "
    "drinks. Malik, Bonnie said you had something to tell her.",
    "/continue",
    "Bonnie, ask him straight: is he going to be downstairs all night with the football guys?",
    "/continue",
    "*Malik's phone buzzes on the desk and he flips it face down.*",
    "/continue",
    "*Downstairs in the great room, Maddie comes in through the front door and spots them at the foot of "
    "the stairs. Bonnie and Malik come down with Eric.* Maddie made it. Malik, say hi to her.",
    "/continue",
    "Bonnie, you and Maddie in the same room off the pitch. Tell her one thing you liked today.",
    "/continue",
    "Maddie, your turn. Tell Bonnie something.",
    "/continue",
    "*Malik offers Maddie a drink, a little too warmly. Bonnie watches.*",
    "/continue",
]

APARTMENT = [
    "/skip next evening at Eric's apartment",
    "*Eric's apartment, film night. Bonnie and Maddie sit on opposite ends of the couch in the living room "
    "with the game film on the TV; Malik is in the kitchen raiding the fridge.* Okay, film from today's "
    "scrimmage. Bonnie, walk Maddie through the goal you set up.",
    "/continue",
    "Malik, you're in the kitchen. Can you hear them from there? Who's right?",
    "/continue",
    "*Maddie gets up and goes to the kitchen for water, where Malik is.* Maddie, ask Malik what he "
    "actually thinks of your game.",
    "/continue",
    "*Bonnie calls from the couch.* Bonnie, call over to the kitchen. You heard all that.",
    "/continue",
    "*Everyone is back in the living room. Eric pauses the film on the one-on-one.* Last question tonight. "
    "Bonnie, Maddie: what does each of you need from the other before the opener?",
    "/continue",
    "Malik, settle it. Are they better together or apart?",
    "/continue",
    "*It's late. Maddie picks up her bag at the door; Bonnie and Malik are staying a bit longer.* "
    "Maddie, say goodnight to them.",
    "/continue",
]

TURNS = PITCH + PIKE + APARTMENT
PLACES = ("pitch", "Pike house", "apartment")


def placements(conversation):
    """Everyone's place, as one line ("Eric: Living Room | Bonnie: ...")."""
    scene = conversation.scene_manager
    people = scene.state["characters"]
    names = [scene.user_character_name] + list(scene.character_names)
    return " | ".join(f"{name}: {people[name]['location'] or 'not placed'}"
                      + (" (guessed)" if people[name].get("inferred") else "") for name in names)


def counts(events, replies, turns):
    """The end-of-run numbers, as printed lines."""
    lines = []
    pairs = {}
    for event in events:
        pair = f"{event['actor']}->{event['target']}"
        pairs.setdefault(pair, {}).setdefault(event["type"], 0)
        pairs[pair][event["type"]] += 1
    lines.append(f"relationship events: {len(events)}")
    for pair, kinds in sorted(pairs.items()):
        lines.append(f"  {pair}: {kinds}")
    for word, pattern in (("babe", r"\bbabe\b"), ("ankle", r"\bankles?\b")):
        by_speaker = {}
        for place, speaker, text in replies:
            found = len(re.findall(pattern, text, re.IGNORECASE))
            if found:
                by_speaker[speaker] = by_speaker.get(speaker, 0) + found
        total = sum(by_speaker.values())
        lines.append(f"'{word}' in the replies: {total} ({total / max(1, turns):.2f} a turn), by speaker: {by_speaker}")
    babe_replies = sum(1 for _, speaker, text in replies
                       if speaker == "Bonnie" and re.search(r"\bbabe\b", text, re.IGNORECASE))
    bonnie = sum(1 for _, speaker, _ in replies if speaker == "Bonnie")
    lines.append(f"Bonnie replies with 'babe': {babe_replies} of {bonnie}")
    for place in PLACES:
        got = {name: sum(1 for p, s, _ in replies if p == place and s == name) for name in MAINS}
        lines.append(f"replies at the {place}: {got}")
    return lines


def main():
    renderer = Renderer()
    renderer.debug = True
    store, thread, pack, work = fresh_story(db="three_places.db")
    events = []
    replies = []
    place = [PLACES[0]]

    def on_event(event):
        if event.get("type") == "relationships":
            events.extend(event.get("events") or [])
        if event.get("type") == "message" and event.get("speaker") in MAINS:
            text = " ".join(s.get("text", "") for s in event.get("segments") or [])
            replies.append((place[0], event["speaker"], text))
        renderer(event)

    conversation = Conversation(store, thread, on_event=on_event)
    last = int(option("from") or len(TURNS))
    where = None
    for number, text in enumerate(TURNS[:last], 1):
        if number > len(PITCH) + len(PIKE):
            place[0] = PLACES[2]
        elif number > len(PITCH):
            place[0] = PLACES[1]
        if text.startswith("/skip "):
            text = f"*{time_skip.header_for(text[6:])}.*"
        print(f"\n>>> [{number}] {text}")
        if text == "/continue":
            conversation.continue_conversation()
        else:
            conversation.user_message(text)
        now = placements(conversation)
        if now != where:
            print(f"\n[where: {now}]")
            where = now

    if conversation.track_relationships:
        print("\n======== /relationships")
        print(conversation.relationships.describe())
    if conversation.remember:
        print("\n======== /memories")
        print(conversation.memory.describe())
    print("\n======== counts")
    for line in counts(events, replies, last):
        print(line)
    store.close()
    print(f"\n[work folder: {work}]")


if __name__ == "__main__":
    main()
