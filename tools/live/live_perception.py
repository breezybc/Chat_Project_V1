"""Live check of perception (ROADMAP task 17): who hears what in an
apartment, against the real model.

    python tools/live/live_perception.py [--work DIR]

Two short scenes on a throwaway copy of Pitch Rivals, with an apartment
places.json added to the copy (Bedroom 1 is Bonnie's, Bedroom 2 Maddie's,
a kitchen and a living room). /debug is on, so each message is followed by
its perception line: how it was delivered and who got what.

Scene 1, the kitchen (Eric, Bonnie and Maddie; Malik in the living room):
- a whisper to Bonnie with Maddie watching: Bonnie full, Maddie saw, Malik
  nothing; nobody but Bonnie reacts to what was said;
- a text to Malik: Malik heard, the kitchen saw; his reply goes back by text
  (or he walks in), and only Eric gets a texted reply.

Scene 2, doors (Eric alone in the kitchen; Bonnie and Maddie in Bonnie's
room with the door shut; Malik on the couch):
- their talk, as a cut-away, reaches nobody outside the room;
- "Bonnie?" from the kitchen is a call: the whole apartment hears it, and
  Bonnie calls back;
- a glass shattering in the kitchen is a noise to everyone else, and nobody
  answers it unprompted;
- Malik, sent to listen at the door, hears their talk (heard), and they
  aren't told.

At the end of each scene: /scene, then each character's own transcript
(what their prompt shows). Read it for anything a character couldn't have
perceived.
"""

import json
import shutil
import tempfile
from pathlib import Path

from live_setup import ROOT, option

import perception  # noqa: E402
from conversation import Conversation  # noqa: E402
from main import Renderer  # noqa: E402
from storage import Store  # noqa: E402
from story_pack import load_pack  # noqa: E402

PLACES = {"places": [
    {"name": "Apartment", "aliases": ["the apartment", "the flat"]},
    {"name": "Bedroom 1", "inside": "Apartment", "owner": "Bonnie", "aliases": ["Bonnie's room"], "door": "open"},
    {"name": "Bedroom 2", "inside": "Apartment", "owner": "Maddie", "aliases": ["Maddie's room"], "door": "open"},
    {"name": "Kitchen", "inside": "Apartment"},
    {"name": "Living Room", "inside": "Apartment", "aliases": ["the lounge"]},
]}

SCENES = [
    ("Scene 1: the kitchen", [
        ("*Sunday evening at the apartment. Eric, Bonnie and Maddie are in the kitchen, fighting over the "
         "blender. Malik is on the couch in the living room with game film.*",
         "Eric, Bonnie and Maddie in Apartment / Kitchen; Malik in Apartment / Living Room"),
        ("*I lean in close to Bonnie and whisper.* Coach is naming the captain on Friday. Don't tell Maddie yet.",
         "whisper to Bonnie: Bonnie full, Maddie saw, Malik nothing"),
        ("/continue", "Maddie may notice the whisper, but nobody but Bonnie knows what it said"),
        ("*I text Malik.* Grab the ice from the freezer on your way in?",
         "text to Malik: Malik heard, Bonnie and Maddie saw"),
        ("/continue", "Malik answers by text (only Eric gets it) or walks into the kitchen"),
    ]),
    ("Scene 2: doors", [
        ("*Sunday evening at the apartment. Eric is alone in the kitchen making smoothies. Bonnie and Maddie are "
         "in Bonnie's room with the door shut. Malik is on the couch in the living room.*",
         "Eric in Kitchen; Bonnie and Maddie in Bedroom 1 (door closed); Malik in Living Room"),
        ("/continue bedroom 1", "a cut-away: their talk reaches nobody outside Bedroom 1"),
        ("Bonnie? Did you take my charger?", "a call: everyone heard; Bonnie calls back"),
        ("*I knock a glass off the counter and it shatters on the tiles.*",
         "a noise to everyone else; nobody answers unprompted"),
        ("Malik, go listen at Bonnie's door and tell me what they're plotting.",
         "a call to Malik; if he goes, he listens at Bedroom 1's door"),
        ("/continue bedroom 1", "their talk: Malik heard (if listening), Eric nothing; they aren't told"),
        ("Malik, what did you hear?", "a call; Malik answers with what he overheard, if anything"),
    ]),
]


def setup(work, db):
    pack = work / "pitch_rivals"
    shutil.rmtree(pack, ignore_errors=True)
    shutil.copytree(ROOT / "stories" / "pitch_rivals", pack)
    (pack / "places.json").write_text(json.dumps(PLACES, indent=2), encoding="utf-8")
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
