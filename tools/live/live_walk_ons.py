"""Live walk-on check (ROADMAP 4.6, step 7): talking to people nobody has
named brings in walk-ons, with names, roles and the story's plot hooks.

    python tools/live/live_walk_ons.py [--work DIR]

Expect a defender (teammate), a freshman and a camera operator to answer,
the defender to be reached again "from earlier", and a hook or two used.
"""

from live_setup import fresh_story, play, show_message

import walk_ons
from conversation import Conversation

TURNS = [
    "*After practice, Eric sits down on the bench next to one of the defenders who is unlacing her boots.* "
    "Hey. You've been on this team longer than me. Is it always this tense between Bonnie and Maddie?",
    "*Eric walks over to a nervous-looking freshman refilling water bottles.* First week going okay?",
    "/continue",
    "*Eric nods at the guy filming from the sideline.* Do you ever get tired of pointing that thing at them?",
    "*Eric jogs back to the defender from earlier.* Hey, what you said before, who told you that?",
    "/continue",
]

store, thread, pack, work = fresh_story(db="walk_ons.db")


def on_event(event):
    if event["type"] == "message":
        show_message(event)
        for segment in event["segments"]:
            if segment.get("hook"):
                print(f"   [hook used] {segment['hook']}")
    elif event["type"] == "route" and event.get("voice"):
        print(f"   [router: Narrator as {event['voice']} - {event['reason'][:160]}]")
    elif event["type"] == "end":
        print(f"   [end: {event['reason'][:160]}]")
    elif event["type"] == "cleanup" and event["removed"]:
        print(f"   [dropped] {event['removed']}")
    elif event["type"] == "notice":
        print(f"   [notice] {event['text']}")


conversation = Conversation(store, thread, on_event=on_event)
play(conversation, TURNS)
settings = conversation.story["settings"]
print("\nwalk-ons:", [(p["name"], p["role"]) for p in walk_ons.appeared(conversation.history, settings)])
print("hooks used:", sorted(walk_ons.spent_hooks(conversation.history)))
store.close()
print(f"work folder: {work}")
