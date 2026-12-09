"""Probe (Dec 7): raw scene-model output for the cases that failed live.
Run from the project root: .venv/Scripts/python.exe data/live_runs/scene_probe.py
Changes no project file."""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, ROOT)
import scene_manager as sm  # noqa: E402

raw_seen = []
_generate = sm.generate_scene_update


def generate(system, user):
    raw = _generate(system, user)
    raw_seen.append(raw)
    return raw


sm.generate_scene_update = generate


def st(names, locs, asleep=()):
    return {"version": sm.SCENE_STATE_VERSION, "characters": {
        n: {"location": locs.get(n), "participation": "unavailable" if n in asleep else "available"}
        for n in names + ["Eric"]}}


def n(t):
    return {"type": "narration", "text": t}


def d(t):
    return {"type": "dialogue", "text": t}


N = ["Alex", "Jordan", "Taylor"]
B = ["Bonnie", "Maddie", "Priya", "Malik"]
P = {"Alex": "he/him", "Jordan": "she/her", "Taylor": "she/her", "Eric": "he/him",
     "Bonnie": "she/her", "Maddie": "she/her", "Priya": "she/her", "Malik": "he/him"}
cafe = dict(Alex="Cafe", Jordan="Cafe", Taylor="Cafe", Eric="Cafe")
living = {x: "Apartment / Living Room" for x in N + ["Eric"]}
flat = {x: "Flat / Kitchen" for x in N + ["Eric"]}
hotel = dict(Alex="Hotel / Room 214", Jordan="Hotel / Room 214", Taylor="Home", Eric="Hotel / Room 214")
room = dict(Bonnie="Hotel / Room 214", Maddie="Hotel / Room 214", Eric="Hotel / Room 214")
fence = dict(Bonnie="Training Room", Maddie="Training Room", Priya="Cobb Stadium",
             Malik="Parking Lot Fence", Eric="Parking Lot Fence")
CASES = [
    ("room-level move", N, living, (), "Eric", [n("I get up and walk into the kitchen.")]),
    ("steps out", N, cafe, (), "Eric", [n("Jordan steps outside to take a phone call.")]),
    ("AI drags user to parking lot", N, cafe, (), "Alex",
     [n("I grab Eric's arm and drag him out to the parking lot.")]),
    ("heading for the door", N, flat, (), "Alex",
     [d("We need to go down there tonight!"),
      n("Alex grabs his keys and pushes past everyone, heading for the door.")]),
    ("own exit, third person", N, hotel, (), "Alex",
     [n("Alex grabs his key card and slips out of the room while Jordan sleeps.")]),
    ("Bonnie own exit past sleeping Maddie", B, room, (), "Bonnie",
     [n("I pull the blanket up over Maddie, who's out cold, and slip out of the room.")]),
    ("Bonnie says goodbye and leaves", B, room, ("Maddie",), "Bonnie",
     [d("Don't wait up."), n("I ease the door shut behind me.")]),
    ("Bonnie to the lobby", B, room, (), "Eric",
     [n("While Maddie sleeps, Bonnie heads down to the hotel lobby.")]),
    ("Saturday header", B, fence, (), "Eric",
     [n("Saturday, the home opener. Bonnie wears the captain's armband for the first half; at the break "
        "Miami is up 1-0 and she has to hand it to Maddie in front of the Breakaway cameras."),
      d("Armband swap. Bonnie, your half, your lead.")]),
]

for label, names, locs, asleep, speaker, segments in CASES:
    m = sm.SceneManager(names, "Eric", pronouns=P)
    start = st(names, locs, asleep)
    m.restore(start)
    before = {"version": start["version"],
              "characters": {k: dict(v) for k, v in start["characters"].items()}}
    raw_seen.clear()
    narration = " ".join(s["text"] for s in segments if s["type"] == "narration")
    print(f"\n=== {label} (speaker {speaker})")
    print(f"needs_reading: {m.needs_reading(narration)}")
    original_read = m._read_events

    def read(sp, seg, original_read=original_read, m=m, narration=narration, before=before):
        events = original_read(sp, seg)
        for e in events:
            print(f"  event {e} -> who resolves to {m.resolve_who(e, sp, narration, before)}")
        return events

    m._read_events = read
    applied = m.process_message(speaker, segments)
    print(f"raw: {raw_seen}")
    print(f"applied: {applied}")
