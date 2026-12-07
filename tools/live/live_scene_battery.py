"""Live test set for scene extraction (needs Ollama running).

Run from the project root:  python tools/live/live_scene_battery.py [runs]
Each case runs RUNS times (default 1; extraction uses temperature 0).

Expectation format: {character: {"location": substring | None | False, "participation": value}}
A character not listed must not change. A listed field with value None means
"must not change"; a location of False means "must end up unplaced" (no
known location: not in the user's scene). Location matching is
case-insensitive substring.

Since Dec 7 the model only lists events and Python decides who they concern
(scene_manager.py), so this checks both together.

APARTMENT_CASES (perception.py, Eric's guide) run in the guide's apartment,
with its places file and doors: rooms named by alias or owner, a room the
apartment doesn't have, doors, and listening at a door. There a location
starting with "=" must match exactly (case-insensitive), "rooms" gives door
states that must hold afterwards, and "listening" the room someone must be
listening at (False: not listening).
"""
import sys

import live_setup  # noqa: F401  (puts the project root on sys.path)

import scene_manager as sm

RUNS = int(sys.argv[1]) if len(sys.argv) > 1 else 1
NAMES = ["Alex", "Jordan", "Taylor"]
USER = "Eric"


def state(**locations):
    return {"version": sm.SCENE_STATE_VERSION, "characters": {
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
    # Dec 7: events resolved by Python, and "no location" meaning "not here".
    ("time skip: 'the two of them' come along, the rest are unplaced",
     state(Alex="The Rat", Jordan="The Rat", Taylor="Home", Eric="The Rat"), USER,
     [narr("Next morning, the film room. The two of them are already stretching when I get there.")],
     {"Eric": {"location": "film"}, "Alex": {"location": "film"}, "Jordan": {"location": "film"},
      "Taylor": {"location": False}}),
    ("leaving without a destination leaves the scene",
     state(Alex="Cafe", Jordan="Cafe", Taylor="Cafe", Eric="Cafe"), USER,
     [narr("Taylor grabs her bag and leaves without a word.")],
     {"Taylor": {"location": False}}),
    ("someone unplaced shown in the scene is here",
     state(Alex="Gym", Eric="Gym"), USER,
     [narr("Jordan is already on the treadmill, earbuds in.")],
     {"Jordan": {"location": "gym"}}),
    ("leaving while someone sleeps: unplaced, the sleeper unavailable",
     state(Alex="Hotel / Room 214", Jordan="Hotel / Room 214", Taylor="Home", Eric="Hotel / Room 214"), USER,
     [narr("Alex leaves the room while Jordan is sleeping.")],
     {"Alex": {"location": False}, "Jordan": {"participation": "unavailable"}}),
    ("a character narrates their own exit",
     state(Alex="Hotel / Room 214", Jordan="Hotel / Room 214", Taylor="Home", Eric="Hotel / Room 214"), "Alex",
     [narr("Alex grabs his key card and slips out of the room while Jordan sleeps.")],
     {"Alex": {"location": False}, "Jordan": {"participation": "unavailable"}}),
    ("a weekday header places the user and the people it names",
     state(Alex="Cafe", Jordan="Cafe", Taylor="Cafe", Eric="Cafe"), USER,
     [narr("Saturday, the home opener. Alex wears the armband for the first half and hands it to Jordan at the break.")],
     {"Eric": {"location": "home opener"}, "Alex": {"location": "home opener"},
      "Jordan": {"location": "home opener"}, "Taylor": {"location": False}}),
    ("the user moves alone: nobody follows",
     state(Alex="Cafe", Jordan="Cafe", Taylor="Cafe", Eric="Cafe"), USER,
     [narr("After lunch, the library.")],
     {"Eric": {"location": "library"}}),
    ("a pronoun after a name",
     state(Alex="Cafe", Jordan="Cafe", Taylor="Cafe", Eric="Cafe"), USER,
     [narr("Jordan sighs. She gets up and walks out to the street.")],
     {"Jordan": {"location": "street"}}),
]

PRONOUNS = {"Alex": "he/him", "Jordan": "she/her", "Taylor": "she/her", "Eric": "he/him"}


def check(applied, final_state, start_state, expected):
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


# ----- the guide's apartment (perception.py) -------------------------------------

FLATMATES = ["Bonnie", "Maddie", "Malik", "Taylor"]
FLAT_PRONOUNS = {"Bonnie": "she/her", "Maddie": "she/her", "Malik": "he/him", "Taylor": "she/her",
                 "Eric": "he/him"}
B1, B2 = "Apartment / Bedroom 1", "Apartment / Bedroom 2"
KITCHEN, LIVING = "Apartment / Kitchen", "Apartment / Living Room"
FLAT_PLACES = [
    {"name": "Apartment", "label": "Apartment", "aliases": ["the apartment"]},
    {"name": "Bedroom 1", "label": B1, "aliases": ["Bonnie's room"], "owner": "Bonnie", "door": "open"},
    {"name": "Bedroom 2", "label": B2, "aliases": ["Maddie's room"], "owner": "Maddie", "door": "open"},
    {"name": "Kitchen", "label": KITCHEN, "aliases": []},
    {"name": "Living Room", "label": LIVING, "aliases": []},
]


def flat(doors=None, **locations):
    return {"version": sm.SCENE_STATE_VERSION, "rooms": {room: {"door": d} for room, d in (doors or {}).items()},
            "characters": {name: {"location": locations.get(name), "participation": "available"}
                           for name in FLATMATES + [USER]}}


APARTMENT_CASES = [
    ("a room named by its alias",
     flat(Eric=LIVING, Bonnie=LIVING, Maddie=KITCHEN, Malik=KITCHEN), USER,
     [narr("I head down the hall into Bonnie's room.")],
     {"Eric": {"location": "=apartment / bedroom 1"}}),
    ("'my room' from its owner",
     flat(Eric=LIVING, Bonnie=LIVING, Maddie=LIVING, Malik=KITCHEN), "Maddie",
     [narr("Maddie gets up and goes to her room.")],
     {"Maddie": {"location": "=apartment / bedroom 2"}}),
    ("a room the apartment doesn't have is the apartment",
     flat(Eric=LIVING, Bonnie=LIVING, Maddie=KITCHEN, Malik=KITCHEN), USER,
     [narr("I step out into the hallway.")],
     {"Eric": {"location": "=apartment"}}),
    ("closing the door behind her as she leaves",
     flat(Eric=KITCHEN, Bonnie=B1, Maddie=B1, Malik=KITCHEN), "Bonnie",
     [narr("Bonnie slips out to the kitchen and pulls the door shut behind her.")],
     {"Bonnie": {"location": "kitchen"}, "rooms": {B1: "closed"}}),
    ("shutting a door moves nobody",
     flat(Eric=LIVING, Bonnie=B2, Maddie=B2, Malik=KITCHEN), "Maddie",
     [narr("Maddie shuts the door and drops onto the bed.")],
     {"rooms": {B2: "closed"}}),
    ("listening at a door",
     flat(doors={B1: "closed"}, Eric=LIVING, Bonnie=B1, Maddie=B1, Malik=KITCHEN), "Malik",
     [narr("Malik creeps down the hall and presses his ear to Bedroom 1's door.")],
     {"Malik": {"listening": B1}}),
    ("someone whose room was unknown, shown here",
     flat(Eric=LIVING, Taylor="Apartment", Malik=KITCHEN), USER,
     [narr("Taylor is curled up on the couch, scrolling her phone.")],
     {"Taylor": {"location": "=apartment / living room"}}),
]


def check_flat(final_state, start_state, expected):
    problems = []
    for name in FLATMATES + [USER]:
        before, after = start_state["characters"][name], final_state["characters"][name]
        want = expected.get(name, {})
        target = want.get("location")
        if isinstance(target, str) and target.startswith("="):
            if (after["location"] or "").casefold() != target[1:]:
                problems.append(f"{name}.location={after['location']!r}, want {target[1:]!r}")
        elif target is not None:
            if not (after["location"] and target in after["location"].lower()):
                problems.append(f"{name}.location={after['location']!r}, want ~{target!r}")
        elif after["location"] != before["location"]:
            problems.append(f"{name}.location changed to {after['location']!r}")
        if "listening" in want and (after.get("listening") or False) != want["listening"]:
            problems.append(f"{name}.listening={after.get('listening')!r}, want {want['listening']!r}")
    for room, door in (expected.get("rooms") or {}).items():
        got = sm.perception.door(room, final_state, sm.Places(FLAT_PLACES))
        if got != door:
            problems.append(f"{room} door={got!r}, want {door!r}")
    return problems


passed = total = 0
for label, start, speaker, segments, expected in APARTMENT_CASES:
    for run in range(RUNS):
        manager = sm.SceneManager(FLATMATES, USER, pronouns=FLAT_PRONOUNS, places=FLAT_PLACES)
        manager.restore(start)
        manager.process_message(speaker, segments)
        problems = check_flat(manager.state, start, expected)
        total += 1
        if problems:
            print(f"FAIL  apartment: {label} (run {run + 1}): {'; '.join(problems)}")
        else:
            passed += 1
            print(f"ok    apartment: {label} (run {run + 1})")

for label, start, speaker, segments, expected in CASES:
    for run in range(RUNS):
        manager = sm.SceneManager(NAMES, USER, pronouns=PRONOUNS)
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
