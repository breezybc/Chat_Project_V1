"""Live check of intimate scenes through the whole engine (intimacy.py).

    python tools/live/live_intimate_scene.py [--work DIR]

Pitch Rivals, which sets "intimacy": "explicit" and gives every card an age.

Scene 1, off-screen: Bonnie and Malik alone in his room at the Pike house,
Eric at home. Read it for:
- the router reading focus "intimate" once it gets there, and the debug line
  "[intimate scene: explicit ...]";
- the scene written on the page in plain words, in character, without an
  invented fight or a fade to black;
- neither of them writing the other's part, and no dialogue from the narrator;
- the scene, relationship and memory readers (JSON calls) still working on
  the explicit text: no "could not read" notices.

Scene 2, a crowd: the same two start making out at a party with Eric and
Maddie in the room. Read it for "[intimate scene: closed (other people are
here)]" and nothing sexual on the page.
"""

import json
import shutil
import tempfile
from pathlib import Path

from live_setup import ROOT, option

from conversation import Conversation  # noqa: E402
from main import Renderer  # noqa: E402
from storage import Store  # noqa: E402
from story_pack import load_pack  # noqa: E402

PLACES = {"places": [
    {"name": "Pike House", "aliases": ["the Pike house", "the frat house"]},
    {"name": "Malik's Room", "inside": "Pike House", "owner": "Malik", "aliases": ["Malik's room"],
     "door": "closed"},
    {"name": "Living Room", "inside": "Pike House", "aliases": ["the party"]},
    {"name": "Eric's Apartment", "owner": "Eric", "aliases": ["Eric's place"]},
]}

SCENES = [
    ("Scene 1: alone, off-screen", [
        # The first run's scene reader quoted only "slip away from the party
        # upstairs" and placed nobody; scene_manager now reads the "to
        # Malik's room" right after the quote.
        ("*Saturday night after the win. Bonnie and Malik slip away from the party upstairs to Malik's room "
         "at the Pike house and lock the door. Eric has gone home to his apartment.*",
         "Bonnie and Malik in Pike House / Malik's Room; Eric at his apartment"),
        ("/continue malik's room", "they're alone; with nothing steering, likely not intimate yet"),
        ("/continue malik's room", "whatever they do next, in character"),
    ]),
    ("Scene 2: Eric and Maddie alone, the player leading", [
        ("/place Eric=Eric's Apartment; Maddie=Eric's Apartment; Bonnie=Pike House / Living Room; "
         "Malik=Pike House / Living Room",
         "Eric and Maddie alone at his apartment"),
        ("*Late, after the movie ends. The room is quiet. I set my drink down, lean in and kiss Maddie.*",
         "maybe intimate; Maddie answers in character (may accept or not)"),
        ("*I pull my shirt off and draw her toward the bedroom.* Stay tonight?",
         "intimate: explicit if she's willing; she can still say no"),
        ("/continue", "explicit, plain words; Eric's actions left to the player"),
        ("*I lay her down on the bed.* Don't stop.", "explicit, in character"),
    ]),
    ("Scene 3: a crowd", [
        ("*Saturday night, the Pike house party. Eric, Maddie, Bonnie and Malik are crammed onto the couches "
         "in the living room.*",
         "all four in Pike House / Living Room"),
        ("*Malik pulls Bonnie onto his lap and they start making out right there on the couch.*",
         "intimate: closed (other people are here); nothing sexual described"),
        ("/continue", "the party carries on"),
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


def main():
    work = Path(option("work") or tempfile.mkdtemp(prefix="story_live_"))
    work.mkdir(parents=True, exist_ok=True)
    renderer = Renderer()
    renderer.debug = True
    only = option("scenes")
    for number, (title, turns) in enumerate(SCENES, 1):
        if only and str(number) not in only.split(","):
            continue
        store, thread = setup(work, f"intimate_{number}.db")
        conversation = Conversation(store, thread, on_event=renderer)
        print(f"\n\n######## {title}")
        for text, expect in turns:
            print(f"\n>>> {text}\n    (expect: {expect})")
            try:
                if text.startswith("/place "):
                    for pair in text[len("/place "):].split(";"):
                        name, place = (part.strip() for part in pair.split("="))
                        conversation.scene_manager.state["characters"][name]["location"] = place
                elif text.startswith("/continue"):
                    place = text[len("/continue"):].strip() or None
                    conversation.continue_conversation(location=place)
                else:
                    conversation.user_message(text)
            except ValueError as error:
                print(f"    [not run: {error}]")
        print("\n--- /scene")
        print(conversation.scene_manager.describe())
        if conversation.track_relationships:
            print("\n--- /relationships Bonnie")
            print(conversation.relationships.describe("Bonnie"))
        if conversation.remember:
            print("\n--- /memories Malik")
            print(conversation.memory.describe("Malik"))
        store.close()
    print(f"\n[work folder: {work}]")


if __name__ == "__main__":
    main()
