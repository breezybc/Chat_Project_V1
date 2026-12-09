"""Live check for ROADMAP tasks 9 and 10 (Dec 9): character details on demand,
Bonnie's ankle as a drifting condition, and characters proposing plans to
each other.

    python tools/live/live_task9_10.py

Read it for:
- details: after "Bonnie, is that Mustang yours?" a "[details: Bonnie: ...]"
  line shows the Mustang detail in her prompt (and maybe in her reply);
  after the talk moves on, it no longer shows. Same for Maddie and trivia.
- the ankle: "[condition: ...]" lines as the scrimmage goes on (worse after
  STRAIN_STEP batches of play, or a knock), better after the trainer tapes
  it, and after "Three days later" (rest). "/state Bonnie" prints the level.
  Bonnie's narration should show it only through behaviour, and nobody else
  should name her ankle (errors 10 and 11).
- plans between characters: "[Bonnie puts a plan to the others]" (or Maddie)
  and a decision with the other's position, when one dares or invites the
  other; then the other's reply should fit that position.
Arc changes that retire a hard line need /evolve's accept step, so they are
covered by offline tests only (tests/test_arc_retire.py).
"""

from live_setup import fresh_story

from conversation import Conversation  # noqa: E402
from main import Renderer  # noqa: E402

TURNS = [
    "*Tuesday afternoon, the parking lot behind Cobb Stadium. Bonnie, Maddie and Malik are walking to their cars "
    "after practice.* Bonnie, is that white Mustang yours?",
    "Maddie, are you going to the Rat for trivia tonight?",
    "Malik, what are you doing tonight?",
    "*Wednesday, Cobb Stadium. Coach sets up a scrimmage, Bonnie and Maddie on opposite sides, and Eric runs the "
    "touchline.* Let's go, full speed!",
    "*The scrimmage goes on. Maddie and Bonnie go shoulder to shoulder for every loose ball.* Keep it going!",
    "*Another sprint drill, then the scrimmage again.* Last ten minutes!",
    "*Bonnie lands awkwardly after a header, gets up fast and waves everyone off.* Bonnie, you good?",
    "*After the scrimmage, the training room. The trainer tapes Bonnie properly and hands her an ice pack.* "
    "Take it easy tonight.",
    "*Three days later, a rest weekend. Saturday morning at Eric's apartment, Bonnie and Maddie are in the "
    "living room.* So, you two. Free kicks at practice Monday: who takes them? Settle it between you.",
    "/continue",
]


def main():
    store, thread, pack, work = fresh_story(db="task9_10.db")
    renderer = Renderer()
    renderer.debug = True
    conversation = Conversation(store, thread, on_event=renderer)
    real_details = conversation._details

    def details(name, real=real_details):
        text = real(name)
        if text:
            print(f"\n[details: {name}: " + " | ".join(line[2:] for line in text.splitlines()[1:]) + "]")
        return text

    conversation._details = details
    plans = []
    real_check = conversation.agency.process_character_message

    def check(speaker, *args, real=real_check, **kwargs):
        report = real(speaker, *args, **kwargs)
        if report and (report["touched"] or report["routine"]):
            plans.append((speaker, report["routine"], [d["summary"] for d in report["touched"]]))
        return report

    conversation.agency.process_character_message = check
    for text in TURNS:
        print(f"\n>>> {text}")
        if text == "/continue":
            conversation.continue_conversation()
        else:
            conversation.user_message(text)
        ankle = [line.strip() for line in conversation.character_state.describe("Bonnie").splitlines()
                 if "ankle:" in line]
        print(f"[{ankle[0]}]" if ankle else "")
    print("\n\n======== summary")
    print(conversation.character_state.describe("Bonnie"))
    print(f"plans between characters: {plans or 'none'}")
    print(f"\n[work folder: {work}]")
    store.close()


if __name__ == "__main__":
    main()
