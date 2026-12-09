"""Ad-hoc live check (Dec 7): a character leaves while another is asleep.

Run from the project root:  .venv\\Scripts\\python.exe data\\live_runs\\bonnie_leaves_battery.py [runs]
Same expectation format as tools/live/live_scene_battery.py:
  location substring | False (must end up unplaced) ; unlisted fields must not change.
Does not modify project code.
"""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools", "live"))
sys.path.insert(0, ROOT)

import scene_manager as sm  # noqa: E402

RUNS = int(sys.argv[1]) if len(sys.argv) > 1 else 3
NAMES = ["Bonnie", "Maddie", "Priya"]
USER = "Eric"
PRONOUNS = {"Bonnie": "she/her", "Maddie": "she/her", "Priya": "she/her", "Eric": "he/him"}
ROOM = "Hotel / Room 214"


def state(maddie_asleep=False, **locations):
    chars = {}
    for name in NAMES + [USER]:
        chars[name] = {"location": locations.get(name, ROOM if name != "Priya" else None),
                       "participation": "available"}
    if maddie_asleep:
        chars["Maddie"]["participation"] = "unavailable"
    return {"version": sm.SCENE_STATE_VERSION, "characters": chars}


def narr(text):
    return {"type": "narration", "text": text}


def say(text):
    return {"type": "dialogue", "text": text}


CASES = [
    ("Eric narrates: Maddie asleep, Bonnie leaves the room", state(), USER,
     [narr("Maddie is fast asleep. Bonnie gets up quietly and leaves the room.")],
     {"Bonnie": {"location": False}, "Maddie": {"participation": "unavailable"}}),
    ("Eric narrates: Bonnie leaves, then 'Maddie's still asleep'", state(), USER,
     [narr("Bonnie leaves the room. Maddie's still asleep.")],
     {"Bonnie": {"location": False}, "Maddie": {"participation": "unavailable"}}),
    ("Maddie already asleep; Bonnie slips out", state(maddie_asleep=True), USER,
     [narr("Bonnie slips out of the room, careful not to wake Maddie.")],
     {"Bonnie": {"location": False}}),
    ("Bonnie (AI) narrates her own exit past sleeping Maddie", state(), "Bonnie",
     [narr("I pull the blanket up over Maddie, who's out cold, and slip out of the room.")],
     {"Bonnie": {"location": False}, "Maddie": {"participation": "unavailable"}}),
    ("Bonnie (AI) says goodbye and leaves", state(maddie_asleep=True), "Bonnie",
     [say("Don't wait up."), narr("I ease the door shut behind me.")],
     {"Bonnie": {"location": False}}),
    ("Bonnie leaves with a destination (lobby)", state(), USER,
     [narr("While Maddie sleeps, Bonnie heads down to the hotel lobby.")],
     {"Bonnie": {"location": "lobby"}, "Maddie": {"participation": "unavailable"}}),
    ("Bonnie steps into the hallway (room-level)", state(maddie_asleep=True), USER,
     [narr("Bonnie steps out into the hallway and pulls the door to.")],
     {"Bonnie": {"location": "hallway"}}),
    ("control: Bonnie walks to the window (no move)", state(maddie_asleep=True), USER,
     [narr("Bonnie walks over to the window and watches the car park while Maddie sleeps.")],
     {}),
    ("control: talking about leaving is not leaving", state(maddie_asleep=True), "Bonnie",
     [say("I might go grab ice from the machine down the hall in a bit.")],
     {}),
]


def check(final_state, start_state, expected):
    problems = []
    for name in NAMES + [USER]:
        before = start_state["characters"][name]
        after = final_state["characters"][name]
        want = expected.get(name, {})
        for field in ("location", "participation"):
            target = want.get(field)
            if target is False:
                if after[field] is not None:
                    problems.append(f"{name}.{field}={after[field]!r}, want unplaced")
            elif target is None:
                if after[field] != before[field]:
                    problems.append(f"{name}.{field} changed to {after[field]!r}")
            elif field == "location":
                if not (after[field] and target in after[field].lower()):
                    problems.append(f"{name}.location={after[field]!r}, want ~{target!r}")
            elif after[field] != target:
                problems.append(f"{name}.participation={after[field]!r}, want {target!r}")
    return problems


passed = total = 0
for label, start, speaker, segments, expected in CASES:
    for run in range(RUNS):
        manager = sm.SceneManager(NAMES, USER, pronouns=PRONOUNS)
        manager.restore(start)
        applied = manager.process_message(speaker, segments)
        problems = check(manager.state, start, expected)
        total += 1
        tag = "FAIL " if problems else "ok   "
        if problems:
            print(f"{tag} {label} (run {run + 1}): {'; '.join(problems)}")
        else:
            passed += 1
            print(f"{tag} {label} (run {run + 1})")
        print(f"      applied: {applied!r}")
print(f"\n{passed}/{total} passed")
