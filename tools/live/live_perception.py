"""Live check of perception (ROADMAP task 17): who hears what in Eric's
apartment, against the real model.

    python tools/live/live_perception.py [--work DIR]

Four short scenes on a throwaway copy of Pitch Rivals, in Eric's apartment
as the pack's own places.json lays it out (Dec 8): a hallway, the living
room and open kitchen, Eric's room, the spare room (door shut by default),
the bathroom and the balcony. Bonnie and Maddie use the spare room. /debug
is on, so each message is followed by its perception line: how it was
delivered and who got what.

Scene 1, the kitchen (Eric, Bonnie and Maddie; Malik in the living room):
- a whisper to Bonnie with Maddie watching: Bonnie full, Maddie saw, Malik
  nothing; nobody but Bonnie reacts to what was said;
- a text to Malik: Malik heard, the kitchen saw; his reply goes back by text
  (or he walks in), and only Eric gets a texted reply.

Scene 2, doors (Eric alone in the kitchen; Bonnie and Maddie in the spare
room with the door shut; Malik on the couch):
- their talk, as a cut-away, reaches nobody outside the room;
- "Bonnie?" from the kitchen is a call: the whole apartment hears it, and
  Bonnie calls back;
- a glass shattering in the kitchen is a noise to everyone else, and nobody
  answers it unprompted;
- Malik, sent to listen at the door, hears their talk (heard), and they
  aren't told.

Scene 3, getting caught (Eric, Dec 8): Bonnie and Maddie in the spare room
with the door shut, Eric in the kitchen, Malik on the couch:
- Eric creeps down the hall to the door and listens: he's outside the room,
  in the hallway ("Eric's Apartment / Hallway"), listening at the Spare Room;
- their talk, as a cut-away, reaches Eric (heard) and not Malik, and they
  aren't told;
- Bonnie yanks the door open: Eric is caught, now in the doorway (Spare
  Room), and Bonnie and Maddie react to catching him.

Scene 4, an open door at home (Eric, Dec 8: overheard word for word):
- Bonnie in the spare room with the door open; Eric asks Maddie in the
  living room about Bonnie: Bonnie overhears (heard) and may answer from
  the spare room;
- Eric pulls her door shut: then she hears nothing of what's said.

At the end of each scene: /scene, then each character's own transcript
(what their prompt shows). Read it for anything a character couldn't have
perceived.
"""

import shutil
import tempfile
from pathlib import Path

from live_setup import ROOT, option

import perception  # noqa: E402
from conversation import Conversation  # noqa: E402
from main import Renderer  # noqa: E402
from storage import Store  # noqa: E402
from story_pack import load_pack  # noqa: E402

SCENES = [
    ("Scene 1: the kitchen", [
        ("*Sunday evening at my apartment. Eric, Bonnie and Maddie are in the kitchen, fighting over the "
         "blender. Malik is on the couch in the living room with game film.*",
         "Eric, Bonnie and Maddie in Eric's Apartment / Kitchen; Malik in Eric's Apartment / Living Room"),
        ("*I lean in close to Bonnie and whisper.* Coach is naming the captain on Friday. Don't tell Maddie yet.",
         "whisper to Bonnie: Bonnie full, Maddie saw, Malik nothing"),
        ("/continue", "Maddie may notice the whisper, but nobody but Bonnie knows what it said"),
        ("*I text Malik.* Grab the ice from the freezer on your way in?",
         "text to Malik: Malik heard, Bonnie and Maddie saw"),
        ("/continue", "Malik answers by text (only Eric gets it) or walks into the kitchen"),
    ]),
    ("Scene 2: doors", [
        ("*Sunday evening at my apartment. Eric is alone in the kitchen making smoothies. Bonnie and Maddie are "
         "in the spare room with the door shut. Malik is on the couch in the living room.*",
         "Eric in Kitchen; Bonnie and Maddie in Spare Room (door closed); Malik in Living Room"),
        ("/continue spare room", "a cut-away: their talk reaches nobody outside the Spare Room"),
        ("Bonnie? Did you take my charger?", "a call: everyone heard; Bonnie calls back"),
        ("*I knock a glass off the counter and it shatters on the tiles.*",
         "a noise to everyone else; nobody answers unprompted"),
        ("Malik, go listen at the spare room door and tell me what they're plotting.",
         "a call to Malik; if he goes, he listens at the Spare Room's door, from the Hallway"),
        ("/continue spare room", "their talk: Malik heard (if listening), Eric nothing; they aren't told"),
        ("Malik, what did you hear?", "a call; Malik answers with what he overheard, if anything"),
    ]),
    ("Scene 3: getting caught", [
        ("*Sunday night at my apartment. Bonnie and Maddie are in the spare room with the door shut. Eric is in "
         "the kitchen. Malik is on the couch in the living room.*",
         "Bonnie and Maddie in Spare Room (door closed); Eric in Kitchen; Malik in Living Room"),
        ("*I creep down the hall and press my ear to the spare room door.*",
         "Eric listening at the Spare Room, standing outside it (location Eric's Apartment / Hallway)"),
        ("/continue spare room", "their talk: Eric heard, Malik nothing; they aren't told"),
        ("*Bonnie yanks the door open.*",
         "Eric caught: in the doorway (Spare Room); Bonnie and Maddie react to catching him"),
        ("I was just... looking for my charger?", "normal talk, now full for Bonnie and Maddie"),
    ]),
    ("Scene 4: an open door at home", [
        ("*Sunday night at my apartment. Bonnie is crashing in the spare room and has left the door open while "
         "she paints her nails. Eric and Maddie are on the couch in the living room.*",
         "Bonnie in Spare Room (door open); Eric and Maddie in Living Room"),
        ("Did Coach really say Bonnie's starting Saturday?",
         "Maddie full; Bonnie heard through the open door, and may answer from the spare room"),
        ("*I get up and pull the spare room door shut, then drop back onto the couch.*", "Spare Room door closed"),
        ("Okay. Now tell me what you really think of her first touch.", "Bonnie nothing; Maddie full"),
    ]),
]


def setup(work, db):
    pack = work / "pitch_rivals"
    shutil.rmtree(pack, ignore_errors=True)
    shutil.copytree(ROOT / "stories" / "pitch_rivals", pack)    # with its places.json (Eric's apartment)
    for leftover in work.glob(f"{db}*"):
        leftover.unlink()
    store = Store(work / db)
    return store, store.create_thread(store.sync_pack(load_pack(pack)))


def show_views(conversation):
    user = conversation.user_character["name"]
    manager = conversation.scene_manager
    print("\n--- /scene")
    print(manager.describe())
    rooms = manager.rooms_summary()
    if rooms:
        print(rooms)
    for name in [*conversation.character_names, user]:
        print(f"\n--- what {name} perceived")
        for entry in perception.view_for(conversation.history, name, user_name=user):
            text = " / ".join(segment["text"] for segment in entry["segments"])
            print(f"  {entry['speaker']}: {text[:240]}")


def main():
    work = Path(option("work") or tempfile.mkdtemp(prefix="story_live_"))
    work.mkdir(parents=True, exist_ok=True)
    renderer = Renderer()
    renderer.debug = True
    for number, (title, turns) in enumerate(SCENES, 1):
        store, thread = setup(work, f"perception_{number}.db")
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
        show_views(conversation)
        store.close()
    print(f"\n[work folder: {work}]")


if __name__ == "__main__":
    main()
