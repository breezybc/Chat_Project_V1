"""Replay one relationship-labelling batch N times (no database needed).

    python tools/live/replay_events.py [--runs 5] [--full]

The batch is the one an early live run mislabelled ("Eric mocked Maddie"
for praising her sprint numbers). Every run should report Eric's jab at
Bonnie and Maddie's dig at Bonnie, and nothing for Eric's praise of Maddie.
`--full` uses the longer, unedited replies.
"""

import sys

from live_setup import ROOT, option

from llm_client import generate_relationship_response
from relationships import Relationships
from story_pack import load_pack


def msg(speaker, *parts):
    return {"speaker": speaker, "segments": [
        {"type": "narration" if p.startswith("*") else "dialogue", "text": p.strip("*")} for p in parts]}


earlier = [
    msg("Bonnie", "*Bonnie tugs her jersey hem to hide a wince in her right ankle, then steps between Malik and Maddie with a dazzling smile.*",
        "\"Don't look at me like that, babe. We're roomies now.\""),
    msg("Maddie", "*Maddie snatches her water bottle from the grass and tosses the cap toward Eric, bouncing it off his knee.*",
        "\"If we're roomies, I'm sleeping on the floor. You want in on that?\""),
]
new = [
    msg("Eric", "Maddie, honestly, your sprint numbers were the best on the team today. Bonnie's dropped."),
    msg("Bonnie", "*Bonnie's expression freezes into a mask of polite confusion.*",
        "\"Oh my God, Eric, look at you trying to play referee for my campaign.\""),
    msg("Maddie", "\"Don't get cute with me, Eric. Your 'sprint numbers' are just noise while you're trying to micromanage my life.\"",
        "*She points a sneaker at Bonnie's ankle, then looks away.*", "\"If she's hiding an injury, that's Coach Reyes' problem.\""),
]
if "--full" in sys.argv:
    new = [
        msg("Eric", "Maddie, honestly, your sprint numbers were the best on the team today. Bonnie's dropped."),
        msg("Bonnie", "*Bonnie watches the bottle cap bounce off Eric's knee, her expression freezing into a mask of polite confusion before she straightens her jersey hem.*",
            "\"You think that little toss counts as a win? Cute.\" \"Oh my God, Eric, look at you trying to play referee for my campaign.\"",
            "*She steps closer to Malik, planting a hand on his chest while her right ankle twitches under the fabric.*"),
        msg("Maddie", "*Maddie catches the bottle cap with one hand, spinning it once before tossing it back toward Eric's feet.*",
            "\"Don't get cute with me, Eric. Your 'sprint numbers' are just noise while you're trying to micromanage my life.\"",
            "*She points a sneaker at Bonnie's ankle, then looks away, pretending the wince didn't register.*",
            "\"If she's hiding an injury, that's Coach Reyes' problem.\""),
    ]

pack = load_pack(ROOT / "stories" / "pitch_rivals")
for run in range(int(option("runs", 5))):
    tracker = Relationships(pack["characters"], pack["user_character"])
    events = tracker.detect_events(new, earlier, ["Bonnie", "Maddie", "Malik", "Eric"], generate_relationship_response)
    print(run + 1, [(e["actor"], e["type"], e["target"], e["matters"]) for e in events])
