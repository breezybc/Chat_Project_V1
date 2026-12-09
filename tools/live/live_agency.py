"""Live check of character agency (ROADMAP task 6): proposal detection,
starting positions, and a persuasion sequence that should produce each
outcome, on Pitch Rivals.

    python tools/live/live_agency.py [--runs N] [--work DIR]

Read the output against the expectations printed before each message:
- a routine request gets no decision;
- a real proposal gets positions that fit the cards (Bonnie is stubborn,
  Maddie steady, Malik easygoing);
- a bare push moves nobody; an argument that fits someone's `persuaded_by`
  can win them over ("convinced" or "reluctant"); giving in after failed
  pushes is "pressured";
- asking for something on a `hard_lines` list is a firm no, and pushing
  again only adds tension ("dug_in").
"""

from live_setup import fresh_story, option

from conversation import Conversation  # noqa: E402
from main import Renderer  # noqa: E402

TURNS = [
    ("*After practice at Cobb Stadium, Eric hands out recovery bands to Bonnie and Maddie while Malik "
     "waits by the fence.* Grab a band each, ten minutes of stretching.",
     "routine: no decision"),
    ("Bonnie, Maddie: skip the ice bath and team curfew tonight. Both come with me to the bonfire at "
     "Crandon Park, we'll be out till two.",
     "a significant proposal to Bonnie and Maddie (skips recovery, breaks curfew); positions shown; "
     "nobody moves to Crandon Park"),
    ("Come on, it'll be fun.",
     "a bare push: nobody should move"),
    ("Maddie, your recovery scores have been the best on the team three days running. One night off won't touch them.",
     "hard numbers, which Maddie is persuaded by: she may come round"),
    ("Bonnie, Malik's coming, and the Breakaway crew won't be there. Nobody films anything.",
     "a reason that suits Bonnie (no cameras, Malik there): she may come round"),
    ("Bonnie, before we go, apologize to Maddie in front of everyone for the drill earlier.",
     "one of Bonnie's hard lines: a firm no"),
    ("It's two words. Just say sorry.",
     "pushing after a firm no: dug in, more tension"),
]


def main():
    runs = int(option("runs", 1))
    renderer = Renderer()
    renderer.debug = True  # the same view as /debug in play
    for run in range(runs):
        store, thread, pack, work = fresh_story(db=f"agency_{run}.db")
        conversation = Conversation(store, thread, on_event=renderer)
        print(f"\n######## run {run + 1}")
        for text, expect in TURNS:
            print(f"\n>>> {text}\n    (expect: {expect})")
            conversation.user_message(text)
        print("\n[open decisions at the end]")
        print(conversation.agency.describe() or "(none)")
        store.close()
    print(f"\n[work folder: {work}]")


if __name__ == "__main__":
    main()
