"""Live check of the three memory layers, time skips and initiative in the
scene (Eric, Dec 8: memory phase D, ROADMAP task 15).

    python tools/live/live_memory_layers.py [--work DIR]

Pitch Rivals with /debug on: an afternoon at Cobb Stadium, trivia night at
the Rat, a night skip and the next morning. Prints /memories, /scene and
/state at each checkpoint, and the time each new kind of call took. Read it
for:
- feeling (phase B): Maddie's jab at Bonnie's first touch, if the
  relationship check reads it as "mocked" with matters 2, leaves Bonnie
  "hurt by Maddie" (strength 4), owner-only: in /memories Bonnie, not
  /memories Maddie;
- fact and update (semantic): the travel sheet says the bus leaves Friday at
  7; Coach's text at the Rat moves it to 9. /memories shows one fact for
  the bus, the new one; Malik (not at the stadium) learns it at the Rat, and
  in the morning Maddie answers 9, not 7;
- conversation: Malik's answer on who's the better captain is remembered as
  a conversation note ("Malik said ..."), known by the people at the table;
- initiative in the scene: at the Rat, after Malik answers, the router may
  name Bonnie (hurt by Maddie, who is right there; or her aim) in
  "initiative"; the route line then says "acts on a reason that bears on
  this scene". At most one a batch, and not again two turns running;
- settling (phase C): if Maddie apologises and Bonnie takes it, the scene
  review settles the feeling: /memories Bonnie shows it "resolved";
- night skip: Eric goes home; [time skip: same day, night] lists where
  everyone is. Only someone with a reason to stay up may (Eric, Dec 8,
  3:27 PM): out partying (still at the Rat, read as partying), a plan for
  tonight, or a serious worry (Bonnie hurt by Maddie at strength 4, if no
  apology settled it). A plain aim doesn't. They get a "[Meanwhile, at
  ...]" cut-away after Eric's turn, and /debug shows "up for: ..."; the
  rest at a home sleep, and someone still at the Rat is placed by the call;
- morning skip: day 2. Nobody follows Eric into the film room; Malik may be
  "probably" at the football facility (his routine: film and lifting early
  in the morning); the asleep wake up; nobody gets initiative or a Meanwhile;
- timing: the memory, scene review ("state") and time-skip calls.
"""

import time

from live_setup import fresh_story

import conversation as conversation_module  # noqa: E402
from conversation import Conversation  # noqa: E402
from main import Renderer  # noqa: E402

TURNS = [
    # Scene 1: Cobb Stadium, Tuesday afternoon
    ("*Tuesday afternoon at Cobb Stadium. Eric sets out cones for the first-touch drill while Bonnie and "
     "Maddie finish their warm-up. Malik is across campus at the football facility for film study.*",
     "Eric, Bonnie and Maddie on the pitch; Malik at the football facility"),
    ("*Coach tapes the travel sheet to the fence: the bus to Durham leaves Friday at 7 a.m.* "
     "Seven a.m., you two. Don't be late.", "a fact about the bus, known by the three at the stadium"),
    # Dec 9: the plain question drew no jab in two runs, so it now invites one.
    ("*Bonnie's first touch on the last rep bounces off her shin and out of play.* Maddie, honest opinion, and don't be nice about it: how was Bonnie's first touch on that last rep?",
     "Maddie's verdict; if it's a checked jab, Bonnie is hurt by Maddie"),
    ("/continue", "Bonnie answers; the feeling shows without being named"),
    ("Bonnie, you've got that look. What are you going to do about it?", "Bonnie says what she's set on"),
    ("*I head to the training room to log the GPS numbers.*",
     "scene 1 ends: memory notes, scene review (aim, feelings)"),
    # Scene 2: the Rat, that evening
    ("*That evening, Eric walks into the Rat for trivia night. Bonnie, Maddie and Malik have a table near "
     "the bar.*", "a time skip within the day: a new scene, no new day"),
    ("Malik, settle it for us: who's the better captain, Bonnie or Maddie?",
     "Malik takes a side (a conversation note); Bonnie may take the lead on her own reason after him"),
    ("*A text from Coach lights up every phone at the table: the bus now leaves Friday at 9 a.m., not 7.*",
     "the bus fact is updated, and Malik learns it"),
    ("Maddie, maybe you owe Bonnie an apology for that crack about her first touch?",
     "if Maddie apologises and Bonnie takes it, the feeling may settle"),
    ("/continue", ""),
    # The night skip
    ("*Later that night, Eric is back in his dorm, staring at the ceiling.*",
     "night: who sleeps; only a night out, a plan for tonight or a serious worry keeps someone up (maybe a Meanwhile)"),
    # The morning skip
    ("*The next morning, Eric is in the film room at Cobb Stadium.* Anyone else up?",
     "day 2: nobody followed Eric; placements shown; the asleep wake"),
    ("*Eric texts Maddie.* Quick one: when does the bus leave Friday?", "9 a.m., from the updated fact"),
]
CHECKPOINTS = {6: ("Bonnie", "Maddie"), 11: ("Bonnie", "Malik"), 12: (), 14: ("Bonnie", "Maddie", "Malik")}

TIMES = {}


def timed(label, function):
    def call(*args, **kwargs):
        start = time.perf_counter()
        try:
            return function(*args, **kwargs)
        finally:
            TIMES.setdefault(label, []).append(time.perf_counter() - start)
    return call


def show(conversation, names):
    print("\n--- /scene")
    print(conversation.scene_manager.describe())
    print(f"(day {conversation.memory.day + 1})")
    for name in names:
        print(f"\n--- /memories {name}")
        print(conversation.memory.describe(name))
        print(f"\n--- /state {name}")
        print(conversation.character_state.describe(name))


def main():
    for label, attribute in (("memory", "generate_memory_response"), ("state", "generate_state_response"),
                             ("time skip", "generate_time_skip_response")):
        setattr(conversation_module, attribute, timed(label, getattr(conversation_module, attribute)))
    renderer = Renderer()
    renderer.debug = True
    store, thread, pack, work = fresh_story(db="memory_layers.db")
    conversation = Conversation(store, thread, on_event=renderer)
    for number, (text, expect) in enumerate(TURNS, 1):
        print(f"\n>>> [{number}] {text}" + (f"\n    (expect: {expect})" if expect else ""))
        if text == "/continue":
            conversation.continue_conversation()
        else:
            conversation.user_message(text)
        renderer.milestone = None   # never offer the interactive review here
        if number in CHECKPOINTS:
            show(conversation, CHECKPOINTS[number])

    print("\n======== /memories (everything)")
    print(conversation.memory.describe())
    print("\n======== initiative taken in Eric's scene (user turn of each)")
    print(conversation.character_state.state.get("initiative") or "(none)")
    print("\n======== timing")
    for label, times in sorted(TIMES.items()):
        print(f"  {label}: {len(times)} call(s), average {sum(times) / len(times):.1f} s, longest {max(times):.1f} s")
    store.close()
    print(f"\n[work folder: {work}]")


if __name__ == "__main__":
    main()
