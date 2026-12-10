"""No made-up places (Eric, Dec 10: "The main issue is creating a new place
that does not make sense").

    python tools/live/live_place_sense.py [--work DIR]

Pitch Rivals, with the phrases that made up places in earlier runs: an event
header after a time skip ("Friday, the scrimmage"), the kitchen exit and the
open kitchen door, the balcony overlooking the bay, the empty chair someone
left, the defender and the concierge, "toward the door", "her room" at the
Pike house, and plenty of /continue for the characters' own moves.

Read it for: [where: …] after each turn, and "stays put" notes in /debug.
At the end: every place anyone was at, and the ones the places file
doesn't have (there should be none, or only real ones).
"""

from live_setup import fresh_story

from conversation import Conversation  # noqa: E402
from main import Renderer  # noqa: E402

TURNS = [
    "*Saturday night, the Pike house party. Eric, Bonnie, Maddie and Malik have escaped to the kitchen.*",
    "*Bonnie turns toward the kitchen exit, then stops by the open kitchen door.*",
    "/continue",
    "*Maddie walks back into her bedroom.* Hey, Malik, who's the defender everyone keeps talking about?",
    "/continue",
    "*Friday, the scrimmage. Coach puts Bonnie and Maddie on the same side.*",
    "*I jog over to the defender from earlier.* Good game today.",
    "/continue",
    "*The next evening, at Eric's apartment. Bonnie walks to the balcony overlooking Biscayne Bay; Maddie takes the "
    "empty chair Malik left by the window.*",
    "/continue",
    "*Tuesday, the trivia night. Bonnie, Maddie and Malik are at the big table.*",
    "*Bonnie walks toward the door, then toward the bartender.*",
    "/continue",
]


def main():
    renderer = Renderer()
    renderer.debug = True
    store, thread, pack, work = fresh_story(db="place_sense.db")
    conversation = Conversation(store, thread, on_event=renderer)
    scene = conversation.scene_manager
    seen = {}
    where = None
    for number, text in enumerate(TURNS, 1):
        print(f"\n>>> [{number}] {text}")
        if text == "/continue":
            conversation.continue_conversation()
        else:
            conversation.user_message(text)
        now = {name: info.get("location") for name, info in scene.state["characters"].items()}
        for name, place in now.items():
            if place:
                seen.setdefault(place, number)
        if now != where:
            print(f"\n[where: {' | '.join(f'{n}: {p or chr(45)}' for n, p in now.items())}]")
            where = now
        for note in scene.room_changes:
            if "stays put" in note or " is an event" in note:
                print(f"[place check: {note}]")

    print("\n======== places")
    places = scene.places
    for place, number in seen.items():
        known = bool(places and (places.entry(place) or places.canonical(place)))
        print(f"{'   ' if known else 'NEW'} {place} (first at turn {number})")
    store.close()
    print(f"\n[work folder: {work}]")


if __name__ == "__main__":
    main()
