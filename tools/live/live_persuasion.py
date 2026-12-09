"""Live check of persuasion outcomes (ROADMAP error 18): a softer proposal
aimed at Malik (easygoing), three ways, to reach "convinced", "reluctant"
and "pressured".

    python tools/live/live_persuasion.py [--runs N] [--work DIR]

The Dec 6 agency run refused its significant proposal and "dug in" worked,
but no argument won anyone over, so convinced, reluctant and pressured were
only covered offline. Each sequence here starts a fresh thread at the
fence after practice with the same request (pace the freshmen's sprint
drill at 6 a.m.), then argues differently:
- convinced: numbers, which Malik's card says persuade him;
- reluctant: a fair reason that isn't one of his;
- pressured: a bare push first (it fails, and uses one of his two attempts:
  Eric, Dec 9), then the numbers argument that won him over in 3 of 3
  earlier runs. Won exactly, after the failed push, it's "pressured"; won
  with room to spare or by meeting his condition, it's "convinced";
- pressured_favor: the same push, then a strong reason that isn't numbers
  (his lift is moved, and it's a favor, not an order). Live, Dec 9
  (dec9a): the numbers met his condition in 2 of 2 runs, so "pressured"
  came out "convinced"; this one should win at full strength without
  meeting it.
/debug shows each position, and the script prints each outcome
("persuasion: ...") and, after every turn, each position with its
attempts and the condition the model gave it ("position: ..."), so a
"convinced" in place of "pressured" shows whether the condition was met.
Outcomes depend on the model's rating of each argument, so a run can miss
one.
"""

from live_setup import fresh_story, option

from agency import MAX_ATTEMPTS, stance  # noqa: E402
from conversation import Conversation  # noqa: E402
from main import Renderer  # noqa: E402

# Dec 7 (dec7f): the first wording ("Coach wants a fast guy out front") was
# rated routine in 6 of 6 runs, so no decision opened and nothing could be
# argued. Skipping his own lift for it is a duty skipped: "significant" by
# the agency prompt's own examples, and still no hard line for Malik.
OPEN = ("*After practice, by the fence at Cobb Stadium. Malik is pocketing his phone.* "
        "Malik, skip your football lift tomorrow at six and pace the freshmen's sprint drill instead? "
        "I want a fast guy out front.")

SEQUENCES = {
    "convinced": [
        (OPEN, "a softer proposal: Malik hesitates or negotiates, no hard line"),
        ("Last time a football guy paced them, their thirty-metre splits dropped two tenths. I have the GPS "
         "sheet right here. One morning, and the numbers do the rest.",
         "film and numbers (his persuaded_by): convinced"),
    ],
    "reluctant": [
        (OPEN, "a softer proposal"),
        ("The freshmen look up to you. It would mean a lot to them, and to me.",
         "a fair reason that isn't one of his: reluctant, if it moves him"),
    ],
    # Dec 8, night (dec8e): the fair reason used here before ("Coach is short
    # on staff this week...") was rated too weak in 2 of 2 runs after the
    # bare push, and Malik dug in. Eric, Dec 9: a bare push does use one of
    # the two attempts, so the second argument has to be strong: his own.
    "pressured": [
        (OPEN, "a softer proposal"),
        ("Come on, man. Just say yes.", "a bare push: nobody moves, one of his two attempts used"),
        ("Okay, real reason. Last time a football guy paced them, their thirty-metre splits dropped two "
         "tenths. I have the GPS sheet right here. One morning, and the numbers do the rest.",
         "his own kind of argument after a failed push: pressured if it wins exactly, convinced with room "
         "to spare"),
    ],
    # Dec 9 (dec9a): the numbers met his condition both times, so the run
    # above came out "convinced". A strong reason that answers his concern
    # (his lift and film routine; "feels like an order") without being his
    # condition should wear him down instead.
    "pressured_favor": [
        (OPEN, "a softer proposal"),
        ("Come on, man. Just say yes.", "a bare push: nobody moves, one of his two attempts used"),
        ("Fair, it's not an order, it's a favor. I already cleared it with the strength coach: your lift "
         "moves to seven, same session, and Coach Reyes owes you one.",
         "a strong reason that isn't his condition, after a failed push: pressured"),
    ],
}


def positions(agency):
    """Every position on record after a turn: stance, level, attempts and
    the condition the model gave it (it differs run to run)."""
    lines = []
    for decision in agency.state["decisions"]:
        for name, position in decision["positions"].items():
            lock = ", locked" if position["locked"] else ""
            lines.append(f"[position: {name} on #{decision['id']} ({decision['status']}): {stance(position)}, "
                         f"level {position['level']}, {position['attempts']}/{MAX_ATTEMPTS} attempts{lock}; "
                         f"condition: {position.get('condition') or '(none)'}]")
    return "\n".join(lines) or "[position: none open]"


def main():
    runs = int(option("runs", 1))
    renderer = Renderer()
    renderer.debug = True
    outcomes = []
    collected = []
    for run in range(runs):
        for name, turns in SEQUENCES.items():
            store, thread, pack, work = fresh_story(db=f"persuasion_{name}_{run}.db")
            collected.clear()
            conversation = Conversation(store, thread, on_event=renderer)
            real = conversation.agency.process_user_message

            def capture(*args, real=real, **kwargs):
                report = real(*args, **kwargs)
                if report.get("persuasion"):
                    collected.extend(report["persuasion"])
                    print(f"\n[persuasion: {report['persuasion']}]")
                return report

            conversation.agency.process_user_message = capture
            print(f"\n\n######## run {run + 1}: aiming for {name}")
            for text, expect in turns:
                print(f"\n>>> {text}\n    (expect: {expect})")
                conversation.user_message(text)
                print(positions(conversation.agency))
            print("\n[open decisions]")
            print(conversation.agency.describe() or "(none)")
            outcomes.append((run + 1, name, list(collected)))
            store.close()
    print("\n\n======== outcomes")
    for run, aim, found in outcomes:
        print(f"run {run}, aiming for {aim}: {found or 'no persuasion outcome'}")
    print(f"\n[work folder: {work}]")


if __name__ == "__main__":
    main()
