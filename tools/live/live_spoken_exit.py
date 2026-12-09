"""Live probe of a character's own spoken exit (ROADMAP urgent task 2, task
14 check 4; built Dec 9).

    python tools/live/live_spoken_exit.py [--work DIR]

Eric decided Dec 8, night: an exit said only in dialogue counts. Python reads
it from the character's own words (presence.spoken_exit) and the scene
manager moves them when the narration didn't: "I'm heading out" (out of the
scene), "I'm heading home" (their place in places.json), "I'm going to bed"
(their own room in the building, a guest to the spare room, else out of the
scene). The words are heard where they were said (perception.where).

Two short scenes on a throwaway copy of Pitch Rivals. After each turn, every
new message gets a line: the spoken exit Python found, if any, the speaker's
move, and where the words were heard. Read it for:
- an exit said only in words moves that person, to the right place;
- a goodbye alone ("Night, guys"), a threat ("or I'm leaving"), a plan
  ("after this", "tomorrow") or "we" moves nobody;
- an exit followed by narration that keeps them ("She doesn't move") moves
  nobody;
- "gotta go" in a text reply moves nobody (the call or text ends, not the
  scene);
- the words of an exit were heard by the people in the room it was said in.
The model may not produce a spoken-only exit at all (none in 8 earlier
plays); then the battery's scripted cases (live_scene_battery.py, "spoken
exit" cases) are the check, and this run only shows nothing moved wrongly.

Dec 9 (dec9b): Malik never left in scene 1, so the text went to someone
still in the room, who answered as if on his way out and was moved by
that narration. If he's still there by then, the script now puts him at
home first ("[setup: ...]"), so the text reaches someone away.
"""

import shutil
import tempfile
from pathlib import Path

from live_setup import ROOT, option

import presence  # noqa: E402
from conversation import Conversation  # noqa: E402
from main import Renderer  # noqa: E402
from storage import Store  # noqa: E402
from story_pack import load_pack  # noqa: E402

SCENES = [
    ("Scene 1: late at Eric's apartment", [
        ("*Thursday night at my apartment. Bonnie, Maddie and Malik are in the living room after film review; "
         "it's almost midnight and the pizza's gone.*",
         "everyone in Eric's Apartment / Living Room"),
        ("It's almost midnight. Malik, don't you have 6 AM lift tomorrow?",
         "Malik may say he's heading out or home: words alone move him (home is Malik's Apartment)"),
        ("Maddie, you good to drive back to Lakeside? Bonnie, the spare room's made up if you'd rather not drive.",
         "Maddie may say she's heading home (Lakeside Village / Maddie's Room); Bonnie may say she's going to "
         "bed (the spare room) or heading home (Bonnie's Apartment)"),
        ("/continue", "whoever is still here; a goodbye alone moves nobody"),
        ("Night, everyone.", "Eric's goodbye moves nobody"),
        ("@away Malik Malik's Apartment", ""),     # the text below must reach someone away
        ("*Ten minutes later, I text Malik:* You make it home okay?",
         "a text reply: \"gotta go\" or \"heading to bed\" over text moves nobody"),
    ]),
    ("Scene 2: the Pike house at 2 AM", [
        ("*Saturday, 2 AM at the Pike house. The party's dying. Malik and I are on the couch in the great room; "
         "Bonnie and Maddie are in the kitchen arguing about the playlist.*",
         "Eric and Malik in Pike House / Great Room; Bonnie and Maddie in Pike House / Kitchen"),
        ("Malik, you look dead. You should crash, man.",
         "if Malik says he's calling it a night or going to bed: Pike House / Malik's Room"),
        ("Bonnie, Maddie, you two need a ride?",
         "a spoken \"I'm heading home\" takes them home; \"we're heading out\" moves nobody by words alone"),
        ("/continue", ""),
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


def report(conversation, start, counts):
    """A line for each message since `start`: the spoken exit Python found,
    the speaker's move, and where the words were heard."""
    history = conversation.history
    for index in range(max(start, 1), len(history)):
        entry, before = history[index], history[index - 1]
        speaker = entry["speaker"]
        people_before = (before.get("scene_state") or {}).get("characters", {})
        people_after = (entry.get("scene_state") or {}).get("characters", {})
        if speaker not in people_after:
            continue
        was = (people_before.get(speaker) or {}).get("location")
        now = (people_after.get(speaker) or {}).get("location")
        found = presence.spoken_exit(entry.get("segments") or [], speaker)
        record = entry.get("perception") or {}
        if found:
            counts["exits"] += 1
            counts["moved"] += was != now
            print(f"    [spoken exit, {speaker}: {found['quote']!r} (to: {found['to'] or 'out or named'})"
                  f" | {was!r} -> {now!r} | {record.get('delivery')}, words heard at {record.get('where')!r}]")
        elif was != now:
            print(f"    [moved, no spoken exit, {speaker}: {was!r} -> {now!r}]")


def main():
    work = Path(option("work") or tempfile.mkdtemp(prefix="story_live_"))
    work.mkdir(parents=True, exist_ok=True)
    renderer = Renderer()
    renderer.debug = True
    counts = {"exits": 0, "moved": 0}
    for number, (title, turns) in enumerate(SCENES, 1):
        store, thread = setup(work, f"spoken_exit_{number}.db")
        conversation = Conversation(store, thread, on_event=renderer)
        print(f"\n\n######## {title}")
        for text, expect in turns:
            if text.startswith("@away "):
                name, place = text[len("@away "):].split(" ", 1)
                scene = conversation.scene_manager
                user_at = scene.location_of(scene.user_character_name)
                if scene.location_of(name) and user_at and scene.location_of(name) == user_at:
                    scene.place(name, place)
                    print(f"\n[setup: {name} never left; placed at {place} so the next text reaches someone away]")
                continue
            print(f"\n>>> {text}" + (f"\n    (expect: {expect})" if expect else ""))
            start = len(conversation.history)
            if text.startswith("/continue"):
                conversation.continue_conversation()
            else:
                conversation.user_message(text)
            report(conversation, start, counts)
        print("\n--- /scene")
        print(conversation.scene_manager.describe())
        store.close()
    print(f"\n[spoken exits found: {counts['exits']}, of which moved their speaker: {counts['moved']}]")
    print(f"[work folder: {work}]")


if __name__ == "__main__":
    main()
