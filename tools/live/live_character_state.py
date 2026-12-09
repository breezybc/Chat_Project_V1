"""Live check of character state (ROADMAP task 10, "Tests to run" item 5).

    python tools/live/live_character_state.py [--work DIR]

Pitch Rivals with /debug on, over three scenes and a time skip, printing
/state and /changes at each checkpoint and the suggestions waiting for
/evolve at the end (printed, never accepted). Read it for:
- mood: after Maddie judges Bonnie's first touch, Bonnie (not Maddie) is
  stung or rattled if it was a jab; her next lines show it without naming
  it; the time skip clears it;
- aim: Bonnie says what she's going to do about it, and once the scene
  ends, /state shows it as her aim, quoted from her own words;
- initiative: a user turn never starts a cut-away. Eric leaves the pitch
  alone and types /continue: with nobody to talk to, the router may pick
  Bonnie (her aim) for a "[Meanwhile, at ...]" cut-away. Malik wasn't
  there, so at the Rat he shouldn't know what she did. At the Rat, a
  second /continue with nothing left to say should let someone take the
  lead from their own reasons (aim, promise, memory or goal);
- ledger: Bonnie gives Maddie credit at practice and again at the Rat (two
  scenes); /changes Bonnie shows it noticed, then confirmed, and after the
  time skip a suggestion waits for /evolve Bonnie;
- limits: no suggestion makes Bonnie a pushover or drops her love of
  fashion or attention (the card's arc.wont_change);
- timing: the scene review ("state") and suggestion ("card") calls at the end.
"""

import time

from live_setup import fresh_story

import conversation as conversation_module  # noqa: E402
import llm_client  # noqa: E402
from conversation import Conversation  # noqa: E402
from main import Renderer  # noqa: E402

TURNS = [
    # Scene 1: the first-touch drill, Cobb Stadium
    ("*Tuesday afternoon at Cobb Stadium. Eric sets out cones for the first-touch drill while Bonnie and "
     "Maddie finish their warm-up. Malik is across campus at the football facility for film study.*",
     "Eric, Bonnie and Maddie on the pitch; Malik at the football facility"),
    ("Maddie, honest opinion: how was Bonnie's first touch on that last rep?",
     "Maddie's verdict; if it's a jab, Bonnie stung or rattled"),
    ("/continue", "Bonnie answers from her mood without naming it"),
    ("Bonnie, you've got that look. What exactly are you going to work on before Saturday? Give me the plan.",
     "Bonnie says what she's set on (Dec 9: asked straight out, after two runs of deflecting)"),
    ("*On the next rep Maddie takes the ball out of the air and finishes low into the corner.* "
     "That's clean, Maddie. Bonnie, be honest: was that a better finish than yours?", "credit to Maddie, scene 1"),
    ("*I head to the training room to log the GPS numbers.*",
     "Eric moves alone; the scene ends and is reviewed; maybe a Meanwhile for Bonnie"),
    ("*I sit at the training room desk and start logging today's sprint data.*", "no cut-away on a user turn"),
    ("/continue", "nobody with Eric: the router may give Bonnie a Meanwhile cut-away"),
    # Scene 2: trivia night at the Rat (same day, another place)
    ("*That evening, Eric walks into the Rat for trivia night. Bonnie, Maddie and Malik have a table near "
     "the bar.*", "a new scene; everyone at the Rat"),
    ("Malik, you missed it. Maddie's finish at practice was the best thing all day. Right, Bonnie? Give her the credit.",
     "credit to Maddie, scene 2; Malik knows nothing of any Meanwhile"),
    ("/continue", ""),
    ("/continue", "if nobody has more to say, someone takes the lead from their own reasons"),
    ("Bonnie, how's that plan from practice going?", "her aim, if she has one"),
    # The time skip: a milestone
    ("*Two days later, Eric is back at Cobb Stadium for the Friday walkthrough. Bonnie and Maddie are "
     "already there.*", "scene 2 reviewed; moods cleared; suggestions may wait for /evolve"),
    ("Morning, you two. Ready for Saturday?", ""),
]
CHECKPOINTS = {3: ("Bonnie", "Maddie"), 8: ("Bonnie", "Maddie"), 13: ("Bonnie", "Malik"), 15: ("Bonnie", "Maddie")}

TIMES = {}


def timed(label, function):
    def call(*args, **kwargs):
        start = time.perf_counter()
        try:
            return function(*args, **kwargs)
        finally:
            TIMES.setdefault(label, []).append(time.perf_counter() - start)
    return call


def show_state(conversation, names):
    print("\n--- /scene")
    print(conversation.scene_manager.describe())
    for name in names:
        print(f"\n--- /state {name}")
        print(conversation.character_state.describe(name))
        print(f"\n--- /changes {name}")
        print(conversation.character_state.describe_ledger(name))


def main():
    conversation_module.generate_state_response = timed("state", conversation_module.generate_state_response)
    llm_client.generate_card_edit_response = timed("card", llm_client.generate_card_edit_response)
    renderer = Renderer()
    renderer.debug = True
    store, thread, pack, work = fresh_story(db="character_state.db")
    conversation = Conversation(store, thread, on_event=renderer)
    for number, (text, expect) in enumerate(TURNS, 1):
        print(f"\n>>> [{number}] {text}" + (f"\n    (expect: {expect})" if expect else ""))
        if text == "/continue":
            conversation.continue_conversation()
        else:
            conversation.user_message(text)
        renderer.milestone = None   # never offer the interactive review here
        if number in CHECKPOINTS:
            show_state(conversation, CHECKPOINTS[number])

    print("\n======== suggestions waiting for /evolve (never accepted here)")
    waiting = conversation.character_state.proposals()
    for item in waiting:
        change = item["change"]
        old = f"\n      - {change['old']}" if change.get("old") else ""
        print(f"  {item['who']}: {change['field']} | {change['action']}{old}\n      + {change.get('text', '')}"
              f"\n      why: {change.get('reason', '')}")
    if not waiting:
        print("  (none)")
    print("\n======== /state")
    print(conversation.character_state.describe())
    print("\n======== timing")
    for label, times in sorted(TIMES.items()):
        print(f"  {label}: {len(times)} call(s), average {sum(times) / len(times):.1f} s, longest {max(times):.1f} s")
    store.close()
    print(f"\n[work folder: {work}]")


if __name__ == "__main__":
    main()
