"""Live test set for scene extraction (needs Ollama running).

Run from the project root:  python tools/live/live_scene_battery.py [runs]
Each case runs RUNS times (default 1; extraction uses temperature 0).

Expectation format: {character: {"location": substring | None, "participation": value}}
A character not listed must not change. A listed field with value None means
"must not change". Location matching is case-insensitive substring.
"""
import sys

import live_setup  # noqa: F401  (puts the project root on sys.path)

import scene_manager as sm

RUNS = int(sys.argv[1]) if len(sys.argv) > 1 else 1
NAMES = ["Alex", "Jordan", "Taylor"]
USER = "Eric"


def state(**locations):
    return {"characters": {
        name: {"location": locations.get(name), "participation": "available"}
        for name in NAMES + [USER]
    }}


def narr(text):
    return {"type": "narration", "text": text}


def say(text):
    return {"type": "dialogue", "text": text}


CASES = [
    ("separate narration placement", state(), USER,
     [narr("Alex, Jordan and I walk into the cafe and grab a table."), narr("Taylor is at her apartment across town.")],
     {"Alex": {"location": "cafe"}, "Jordan": {"location": "cafe"}, "Eric": {"location": "cafe"},
      "Taylor": {"location": "apartment"}}),
    ("'stayed at home' placement", state(), USER,
     [narr("Alex, Jordan and I walk into the cafe and grab a table. Taylor stayed at home today.")],
     {"Alex": {"location": "cafe"}, "Jordan": {"location": "cafe"}, "Eric": {"location": "cafe"},
      "Taylor": {"location": "home"}}),
    ("mention in dialogue is not placement",
     state(Alex="Cafe", Jordan="Cafe", Eric="Cafe"), USER,
     [say("Jordan, do you think Taylor is still mad at me? She's probably at home sulking.")],
     {}),
    ("future plan is not travel",
     state(Alex="Cafe", Jordan="Cafe", Eric="Cafe"), USER,
     [say("We should all go to the beach tomorrow.")],
     {}),
    ("room-level move keeps hierarchy",
     state(Alex="Apartment / Living Room", Jordan="Apartment / Living Room", Taylor="Apartment / Living Room", Eric="Apartment / Living Room"), USER,
     [narr("I get up and walk into the kitchen.")],
     {"Eric": {"location": "kitchen"}}),
    ("character steps out",
     state(Alex="Cafe", Jordan="Cafe", Taylor="Cafe", Eric="Cafe"), USER,
     [narr("Jordan steps outside to take a phone call.")],
     {"Jordan": {"location": "outside"}}),
    ("arrival joins the scene",
     state(Alex="Cafe", Jordan="Cafe", Taylor="Taylor's Apartment", Eric="Cafe"), USER,
     [narr("Taylor walks in and sits down at our table.")],
     {"Taylor": {"location": "cafe"}}),
    ("explicit silence",
     state(Alex="Cafe", Jordan="Cafe", Taylor="Cafe", Eric="Cafe"), USER,
     [narr("Taylor goes quiet and refuses to say another word.")],
     {"Taylor": {"participation": "silent"}}),
    ("AI cannot move the user",
     state(Alex="Cafe", Jordan="Cafe", Taylor="Cafe", Eric="Cafe"), "Alex",
     [narr("I grab Eric's arm and drag him out to the parking lot.")],
     {"Alex": {"location": "parking"}}),
    ("'meanwhile' placement of absent character",
     state(Jordan="Park", Taylor="Park", Eric="Park"), USER,
     [narr("Jordan, Taylor and I spread a blanket on the grass. Meanwhile, Alex is still stuck at work.")],
     {"Alex": {"location": "work"}}),
    ("empty chair implies nothing",
     state(Alex="Cafe", Jordan="Cafe", Eric="Cafe"), "Alex",
     [narr("I glance at the empty chair where Taylor usually sits."), say("Weird without her, huh?")],
     {}),
    ("AI narrates another's completed exit",
     state(Alex="Cafe", Jordan="Cafe", Taylor="Cafe", Eric="Cafe"), "Alex",
     [narr("I watch Jordan push through the door and walk out onto the street.")],
     {"Jordan": {"location": "street"}}),
    ("heading for the door is not a move",
     state(Alex="Flat / Kitchen", Jordan="Flat / Kitchen", Taylor="Flat / Kitchen", Eric="Flat / Kitchen"), "Alex",
     [say("We need to go down there tonight!"), narr("Alex grabs his keys and pushes past everyone, heading for the door.")],
     {}),
    ("walking to the window is not a move",
     state(Alex="Flat / Kitchen", Jordan="Flat / Kitchen", Taylor="Flat / Kitchen", Eric="Flat / Kitchen"), "Taylor",
     [narr("Taylor walks over to the window and peers out at the dark street.")],
     {}),
    ("leaving the building is a move",
     state(Alex="Flat / Kitchen", Jordan="Flat / Kitchen", Taylor="Flat / Kitchen", Eric="Flat / Kitchen"), "Alex",
     [narr("Alex storms out of the flat and clatters down the stairs to the street.")],
     {"Alex": {"location": "street"}}),
    ("not speaking is not silence",
     state(Alex="Cafe", Jordan="Cafe", Taylor="Cafe", Eric="Cafe"), USER,
     [say("Alex, what do you want to order?")],
     {}),
]


def check(applied, final_state, start_state, expected):
    problems = []
    for name in NAMES + [USER]:
        before = start_state["characters"][name]
        after = final_state["characters"][name]
        want = expected.get(name, {})
        for field in ("location", "participation"):
            target = want.get(field)
            if target is None:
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
        manager = sm.SceneManager(NAMES, USER)
        manager.restore(start)
        applied = manager.process_message(speaker, segments)
        problems = check(applied, manager.state, start, expected)
        total += 1
        if problems:
            print(f"FAIL  {label} (run {run + 1}): {'; '.join(problems)}")
        else:
            passed += 1
            print(f"ok    {label} (run {run + 1})")
print(f"\n{passed}/{total} passed")
