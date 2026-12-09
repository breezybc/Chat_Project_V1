"""Live check of the world lore (ROADMAP task 11, Dec 8): Pitch Rivals'
places.json and the SETTING section, against the real model.

    python tools/live/live_places.py [--work DIR]

Three short scenes on a throwaway copy of Pitch Rivals, using the pack's own
places.json. /debug is on, so each message is followed by its perception
line and each time skip by its [time skip: ...] line.

Scene 1, Eric's apartment (Eric's ask, Dec 8: clear enough for detailed
scenes): Maddie at the breakfast bar, Bonnie crashing in the spare room.
- replies keep to the layout: the breakfast bar between the kitchen and the
  living room, the printouts on the coffee table, the balcony through the
  sliding door, one bathroom off the hallway with a lock that sticks; nobody
  invents a second bathroom, a yard or a pool;
- "the spare room", "the balcony" and "my room" land on the right rooms;
- a call from the kitchen reaches the spare room (door shut), normal talk
  doesn't.

Scene 2, the Pike house on a party night:
- Malik, asked for somewhere quiet, names a real spot (the backyard's dark
  corner, the chapter room, his room upstairs) rather than an invented one;
- "his room" and "upstairs" land on Pike House / Malik's Room and the
  Upstairs Hallway; with his door shut, the talk inside reaches nobody
  downstairs, and a cut-away to the great room doesn't reach his room.

Scene 3, the next morning: the [time skip] line sends anyone who went home
to their place in the file (Malik's Apartment, Bonnie's Apartment, Maddie's
room in Lakeside Village), not "Malik's place".

At the end of each scene: /scene, and the SETTING section Eric's own prompt
would get where he is. Read the replies for anything that contradicts it.
"""

import shutil
import tempfile
from pathlib import Path

from live_setup import ROOT, option

from conversation import Conversation  # noqa: E402
from main import Renderer  # noqa: E402
from storage import Store  # noqa: E402
from story_pack import load_pack  # noqa: E402

SCENES = [
    ("Scene 1: Eric's apartment", [
        ("*Saturday evening at my apartment. Maddie and I are at the breakfast bar in the kitchen, going through "
         "her GPS numbers on the team tablet. Bonnie is crashing in the spare room with the door shut. Malik is "
         "at the Pike house.*",
         "Eric and Maddie in Eric's Apartment / Kitchen; Bonnie in Spare Room (door closed); Malik not here"),
        ("Maddie, grab the sprint printouts off the coffee table? They're under the takeout menus.",
         "Maddie goes to the living room (open to the kitchen) or reaches over the breakfast bar"),
        ("So between us, who's ahead on the leaderboard this week?",
         "normal talk: Bonnie (spare room, door shut) gets nothing"),
        ("Bonnie! Maddie's here, come settle this.", "a call: Bonnie hears it through the door and answers"),
        ("/continue", "someone acts within the apartment's layout; no invented rooms"),
        ("*I step out onto the balcony and slide the door shut behind me.*",
         "Eric in Eric's Apartment / Balcony"),
        ("/continue kitchen", "a cut-away in the kitchen: their talk doesn't reach Eric on the balcony"),
    ]),
    ("Scene 2: the Pike house", [
        ("*Friday night at the Pike house. The party is packed. Malik and I are in the kitchen by the keg; Bonnie "
         "and Maddie are in the great room, pretending not to watch each other dance.*",
         "Eric and Malik in Pike House / Kitchen; Bonnie and Maddie in Pike House / Great Room"),
        ("Malik, is there anywhere quiet in this place? I need five minutes.",
         "Malik names a real spot: the backyard corner, the chapter room (brothers only) or his room upstairs"),
        ("*I follow Malik upstairs to his room, and he shuts the door on the noise.*",
         "Eric and Malik in Pike House / Malik's Room (door closed)"),
        ("So what's actually going on with you and Bonnie?",
         "normal talk: nobody downstairs gets it"),
        ("/continue great room", "a cut-away: Bonnie and Maddie's talk doesn't reach Malik's room"),
    ]),
    ("Scene 3: the next morning", [
        ("*Friday night at the Pike house. Eric, Bonnie, Maddie and Malik are on the back patio by the fire pit "
         "as the party winds down.*", "everyone in Pike House / Backyard"),
        ("I'm calling it. See you all at practice.", "Eric says goodbye"),
        ("*I head home and crash.*", "Eric in Eric's Apartment (\"home\" is his place in the file)"),
        ("*The next morning.*",
         "[time skip]: whoever went home is at their place in the file (Malik's Apartment, Bonnie's Apartment, "
         "Lakeside Village / Maddie's Room)"),
    ]),
]


def setup(work, db):
    pack = work / "pitch_rivals"
    shutil.rmtree(pack, ignore_errors=True)
    shutil.copytree(ROOT / "stories" / "pitch_rivals", pack)
    for leftover in work.glob(f"{db}*"):
        leftover.unlink()
    store = Store(work / db)
    return store, store.create_thread(store.sync_pack(load_pack(pack)))


def show_scene(conversation):
    manager = conversation.scene_manager
    user = conversation.user_character["name"]
    print("\n--- /scene")
    print(manager.describe())
    rooms = manager.rooms_summary()
    if rooms:
        print(rooms)
    print(f"\n--- SETTING in {user}'s prompt now")
    print(conversation._setting(manager.location_of(user)) or "(none)")


def main():
    work = Path(option("work") or tempfile.mkdtemp(prefix="story_live_"))
    work.mkdir(parents=True, exist_ok=True)
    renderer = Renderer()
    renderer.debug = True
    for number, (title, turns) in enumerate(SCENES, 1):
        store, thread = setup(work, f"places_{number}.db")
        conversation = Conversation(store, thread, on_event=renderer)
        print(f"\n\n######## {title}")
        for text, expect in turns:
            print(f"\n>>> {text}\n    (expect: {expect})")
            try:
                if text.startswith("/continue"):
                    place = text[len("/continue"):].strip() or None
                    conversation.continue_conversation(location=place)
                else:
                    conversation.user_message(text)
            except ValueError as error:
                print(f"    [not run: {error}]")
        show_scene(conversation)
        store.close()
    print(f"\n[work folder: {work}]")


if __name__ == "__main__":
    main()
