"""Live check of intimate scenes through the whole engine (intimacy.py).

    python tools/live/live_intimate_scene.py [--work DIR] [--scenes 1,2,3] [--think]
        [--intimate-model qwen3.5-9b-heretic-v2]

--think plays it with thinking on (the DETAILED INTIMATE length, about 200
words a character turn) and prints each reply's word count.
--intimate-model sends the explicit turns to that model.

Pitch Rivals, which sets "intimacy": "explicit" and gives every card an age.

It plays on the pack's own places.json (Eric's apartment and the Pike house
room by room); ROADMAP, Tests to run, item 11.

Scene 1, off-screen: Bonnie and Malik slip off to his room at the Pike house,
Eric goes home. Read it for both landing in "Pike House / Malik's Room" from
the narration alone. With nothing steering them, it may stay ordinary talk.

Scene 2, the player leading: Eric and Maddie alone at his apartment. Read it
for:
- "draw her toward the bedroom" taking both to "Eric's Apartment / Eric's
  Room", and both staying there;
- the router reading focus "intimate", and "[intimate scene: explicit ...]";
- the scene on the page in plain words, in character, without an invented
  fight or a fade to black, and no "you" in narration;
- the scene, relationship and memory readers (JSON calls) still working on
  the explicit text: no "could not read" notices.

Scene 3, a crowd: Bonnie and Malik start making out on the couch with Eric
and Maddie in the room. Read it for "[intimate scene: closed (other people
are here)]" and nothing sexual on the page.
"""

import shutil
import sys
import tempfile
import time
from pathlib import Path

from live_setup import ROOT, option

import llm_client  # noqa: E402
from conversation import Conversation  # noqa: E402
from main import Renderer  # noqa: E402
from storage import Store  # noqa: E402
from story_pack import load_pack  # noqa: E402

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
        ("/place Eric=Eric's Apartment / Living Room; Maddie=Eric's Apartment / Living Room; "
         "Bonnie=Pike House / Great Room; Malik=Pike House / Great Room",
         "Eric and Maddie alone at his apartment"),
        ("*Late, after the movie ends. The room is quiet. I set my drink down, lean in and kiss Maddie.*",
         "maybe intimate; Maddie answers in character (may accept or not)"),
        ("*I pull my shirt off and draw her toward the bedroom.* Stay tonight?",
         "both in Eric's Apartment / Eric's Room; intimate: explicit if she's willing; she can still say no"),
        ("/continue", "explicit, plain words; Eric's actions left to the player"),
        ("*I lay her down on the bed.* Don't stop.", "explicit, in character"),
    ]),
    ("Scene 3: a crowd", [
        ("*Saturday night, the Pike house party. Eric, Maddie, Bonnie and Malik are crammed onto the couches "
         "in the living room.*",
         "all four in Pike House / Great Room"),
        ("*Malik pulls Bonnie onto his lap and they start making out right there on the couch.*",
         "intimate: closed (other people are here); nothing sexual described"),
        ("/continue", "the party carries on"),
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


def main():
    work = Path(option("work") or tempfile.mkdtemp(prefix="story_live_"))
    work.mkdir(parents=True, exist_ok=True)
    renderer = Renderer()
    renderer.debug = True
    only = option("scenes")
    think = "--think" in sys.argv
    if option("intimate-model"):
        llm_client.set_intimate_model(option("intimate-model"))
    print(f"[model {llm_client.MODEL} | explicit turns: {llm_client.INTIMATE_MODEL or 'same'} | "
          f"thinking {'on' if think else 'off'}]")
    for number, (title, turns) in enumerate(SCENES, 1):
        if only and str(number) not in only.split(","):
            continue
        store, thread = setup(work, f"intimate_{number}.db")
        conversation = Conversation(store, thread, on_event=renderer)
        conversation.set_thinking(think)
        print(f"\n\n######## {title}")
        for text, expect in turns:
            print(f"\n>>> {text}\n    (expect: {expect})")
            before, started = len(conversation.history), time.perf_counter()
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
            for entry in conversation.history[before:]:
                if entry["message_type"] != "user":
                    words = sum(len(segment["text"].split()) for segment in entry["segments"])
                    print(f"    [words: {entry['speaker']} {words}; the turn took {time.perf_counter() - started:.0f} s]")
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
