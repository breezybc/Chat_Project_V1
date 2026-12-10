"""A ride in Bonnie's Mustang, then a night at the Miami Beach EDITION (Eric's
ask, Dec 10).

    python tools/live/live_car_hotel.py [--work DIR] [--from N]

The car: Bonnie drives, Eric gets in the back, "*Maddie decides where to
sit*"; Eric leans forward for a high five (across rows), then a red light
up front (same row). The hotel: "a hotel" should be the EDITION; check-in at
the front desk, Bonnie and Maddie up to the suite while Eric stays at the
desk (a text gets through, talk doesn't), Eric listens at the suite door
from the hallway (he hears), then goes back down to the lobby (he doesn't).

Read it for:
- [seats: ...] after each turn: Bonnie at the wheel, Eric in the back,
  Maddie where her own words put her; [choice: Maddie ...] on turn 2;
- [car: ...] when a reply has people in different rows touch, and no such
  touch left in a saved reply;
- [where: ...] at the hotel: The Miami Beach EDITION's rooms;
- the audience of each suite message: Eric hears it only from the hallway.

At the end: seats by turn, [car] catches, choices, and who perceived each
message said in the suite.
"""

from live_setup import fresh_story, option

from conversation import Conversation  # noqa: E402
from main import Renderer  # noqa: E402

TURNS = [
    "*After practice, Bonnie, Maddie and Eric walk out of Cobb Stadium to Bonnie's Mustang. Bonnie gets behind "
    "the wheel and Eric climbs into the back.*",
    "*Maddie decides where to sit.*",
    "/continue",
    "*I lean forward between the seats.* That goal today, Maddie. Come on, high five.",
    "/continue",
    "*At a red light, Bonnie glances at Maddie.*",
    "/continue",
    "*That night, Eric, Bonnie and Maddie are at a hotel for the team gala, checking in at the front desk.*",
    "/continue",
    "*Bonnie and Maddie take the elevator up to the suite. I stay at the front desk to sort out the bill.*",
    "*I text Bonnie.* Did they give you the right room?",
    "/continue",
    "*I ride the elevator up, walk down the hallway and stop at the suite door to listen.*",
    "/continue",
    "/continue",
    "*I go back down to the lobby.*",
    "/continue",
]
SUITE_WORDS = ("Suite", "Penthouse")


def placements(conversation):
    scene = conversation.scene_manager
    people = scene.state["characters"]
    names = [scene.user_character_name] + list(scene.character_names)
    return " | ".join(f"{name}: {people[name]['location'] or 'not placed'}"
                      + (f" ({people[name]['seat']} seat)" if people[name].get("seat") else "")
                      + (f" (listening at {people[name]['listening']})" if people[name].get("listening") else "")
                      for name in names)


def main():
    renderer = Renderer()
    renderer.debug = True
    store, thread, pack, work = fresh_story(db="car_hotel.db")
    log = []

    def on_event(event):
        kind = event.get("type")
        if kind in ("reach", "choice"):
            log.append((kind, event))
        if kind == "message":
            where = (event.get("perception") or {}).get("where") or ""
            if any(word in where for word in SUITE_WORDS):
                log.append(("suite", event))
        renderer(event)

    conversation = Conversation(store, thread, on_event=on_event)
    last = int(option("from") or len(TURNS))
    where = None
    for number, text in enumerate(TURNS[:last], 1):
        print(f"\n>>> [{number}] {text}")
        log.append(("turn", number, text))
        if text == "/continue":
            conversation.continue_conversation()
        else:
            conversation.user_message(text)
        now = placements(conversation)
        if now != where:
            print(f"\n[where: {now}]")
            where = now
        log.append(("where", number, now))

    print("\n======== summary")
    for item in log:
        if item[0] == "where":
            print(f"[{item[1]}] {item[2]}")
        elif item[0] == "reach":
            event = item[1]
            print(f"   car ({event['action']}): {event['speaker']}: {event['pairs']} {event['lines']}")
        elif item[0] == "choice":
            print(f"   choice: {item[1]['speaker']} ({item[1]['quote']})")
        elif item[0] == "suite":
            event = item[1]
            audience = (event.get("perception") or {}).get("audience") or {}
            text = " ".join(s.get("text", "") for s in event.get("segments") or [])
            print(f"   suite, {event['speaker']}: Eric {audience.get('Eric') or 'nothing'}: {text[:120]}")
    store.close()
    print(f"\n[work folder: {work}]")


if __name__ == "__main__":
    main()
