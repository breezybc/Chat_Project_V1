"""Live check of the night skip's hand-played cases and /skip (ROADMAP
"Saved tests", item 8 of the Dec 8 night checks; Eric, Dec 8, 3:27 PM:
initiative only for a relevant activity at a night skip).

    python tools/live/live_night_skip.py

Each case is a fresh Pitch Rivals thread. A setup line puts people where the
case needs them and gives them an aim, then the skip is sent the way /skip
sends it (time_skip.header_for). After the skip it prints each person's
place, whether they are asleep, and who got a Meanwhile cut-away, with ok or
FAIL against what the case expects.
"""

from live_setup import fresh_story

import time_skip  # noqa: E402  (live_setup puts the project on the path)

from conversation import Conversation  # noqa: E402
from main import Renderer  # noqa: E402

OPEN = ("*Thursday evening at Eric's apartment. Bonnie, Maddie and Malik are in the living room, "
        "finishing pizza.*")

# (name, setup {name: (place or None, aim or None)}, /skip argument,
#  expected: {"asleep": [...], "up": [...]} where "up" got initiative/cut-away)
CASES = [
    ("night, home with a plain aim: asleep",
     {"Malik": ("Malik's Apartment", "Watch more FSU film this week"),
      "Bonnie": ("Bonnie's Apartment", None), "Maddie": ("Lakeside Village", None)},
     "night", {"asleep": ["Malik"], "up": []}),
    ("night, out at the Rat: up, with a cut-away",
     {"Bonnie": ("The Rat", "Win the drinking game at the Rat tonight"),
      "Malik": ("Malik's Apartment", None), "Maddie": ("Lakeside Village", None)},
     "night", {"asleep": ["Malik"], "up": ["Bonnie"]}),
    ("night, a plan for tonight: up",
     {"Maddie": ("Richter Library", "Finish the marketing deck at Richter tonight before it closes"),
      "Malik": ("Malik's Apartment", None), "Bonnie": ("Bonnie's Apartment", None)},
     "night", {"asleep": ["Malik"], "up": ["Maddie"]}),
    ("next morning: nobody acts, the asleep wake",
     {"Bonnie": ("The Rat", "Win the drinking game at the Rat tonight"),
      "Malik": ("Malik's Apartment", "Watch more FSU film this week")},
     "next morning", {"asleep": [], "up": []}),
    ("two days later: nobody acts",
     {"Maddie": ("Richter Library", "Finish the marketing deck at Richter tonight before it closes")},
     "2 days", {"asleep": [], "up": []}),
]


def main():
    renderer = Renderer()
    renderer.debug = True
    results = []
    work = None
    for index, (name, setup, argument, expected) in enumerate(CASES):
        store, thread, pack, work = fresh_story(db=f"night_skip_{index}.db")
        events = []

        def on_event(event, events=events):
            events.append(event)
            renderer(event)

        conversation = Conversation(store, thread, on_event=on_event)
        print(f"\n\n######## {name}")
        print(f"\n>>> {OPEN}")
        conversation.user_message(OPEN)
        for who, (place, aim) in setup.items():
            if place:
                conversation.scene_manager.place(who, place)
            if aim:
                conversation.character_state.set_aim(who, aim, aim, conversation.memory.day,
                                                     len(conversation.history))
            print(f"[setup: {who} at {place or '(as is)'}" + (f", set on: {aim}" if aim else "") + "]")
        conversation._save_character_state(conversation.history[-1])
        header = f"*{time_skip.header_for(argument)}.*"
        print(f"\n>>> /skip {argument}  ->  {header}")
        events.clear()
        conversation.user_message(header)
        states = conversation.scene_manager.snapshot()["characters"]
        asleep = sorted(n for n, info in states.items() if info.get("participation") == "unavailable")
        up = sorted({e.get("speaker") for e in events if e["type"] == "meanwhile"})
        for skip in (e for e in events if e["type"] == "time_skip"):
            up = sorted(set(up) | {n for n, p in skip["placements"].items() if p.get("acting_on")})
        print("\n[after the skip: " + "; ".join(f"{n} at {info.get('location')}"
                                                 + (" (asleep)" if n in asleep else "")
                                                 for n, info in states.items()) + "]")
        ok = (set(expected["asleep"]) <= set(asleep) and sorted(expected["up"]) == up
              and not (argument != "night" and asleep))
        print(f"[{'ok' if ok else 'FAIL'}: expected asleep {expected['asleep']} and up {expected['up']}; "
              f"got asleep {asleep}, up {up}]")
        results.append((name, ok, asleep, up))
        store.close()
    print("\n\n======== results")
    for name, ok, asleep, up in results:
        print(f"{'ok  ' if ok else 'FAIL'}  {name}: asleep {asleep}, up {up}")
    print(f"\n{sum(1 for _, ok, *_ in results if ok)}/{len(results)} passed")
    print(f"\n[work folder: {work}]")


if __name__ == "__main__":
    main()
