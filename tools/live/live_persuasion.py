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
- pressured: a bare push first (it fails), then a fair reason.
/debug shows each position, and the script prints each outcome
("persuasion: ..."). Outcomes depend on the model's rating of each
argument, so a run can miss one.
"""

from live_setup import fresh_story, option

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
    "pressured": [
        (OPEN, "a softer proposal"),
        ("Come on, man. Just say yes.", "a bare push: nobody moves"),
        ("Okay, real reason: Coach is short on staff this week, and you're the only one fast enough to pull "
         "them under twelve seconds.",
         "a fair reason after a failed push: pressured, if it moves him"),
    ],
}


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
