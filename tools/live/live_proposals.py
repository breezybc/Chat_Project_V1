"""Live check for errors 47 and 52 (Dec 9): remarks, opinion questions and
compromises are not new proposals; real requests still are.

    python tools/live/live_proposals.py [--runs 2]

Each case runs in a fresh Pitch Rivals thread. After the last turn of a case
it prints what the agency check made of it: a new decision, a routine
proposal, or the open decisions it argued. Totals at the end.
"""

from live_setup import fresh_story, option

from conversation import Conversation  # noqa: E402
from main import Renderer  # noqa: E402

SCENE = "*After practice, by the fence at Cobb Stadium. Bonnie, Maddie and Malik are packing up.* "
OPEN = (SCENE + "Malik, skip your football lift tomorrow at six and pace the freshmen's sprint drill instead? "
        "I want a fast guy out front.")

# (name, turns, expected for the last turn): "none" = no new decision and no
# routine proposal; "new" = a new decision or routine proposal; "argued" = it
# touches open decision #1 and opens nothing new.
CASES = [
    ("remark: hear what the captain said",
     ["*In the tunnel, Dana Kim holds up her phone: FSU's captain on a podcast, naming Bonnie and Maddie.* "
      "You two should hear what FSU's captain said about you."], "none"),
    ("question: fair's fair", [SCENE + "Bonnie, fair's fair?"], "none"),
    ("question: owe an apology", [SCENE + "Malik, maybe you owe Bonnie an apology?"], "none"),
    ("question: settle it", [SCENE + "Malik, settle it. Who won that last duel?"], "none"),
    ("question: you think", [SCENE + "Maddie, you think Coach meant it about the armband?"], "none"),
    ("request: grab food", [SCENE + "Want to grab food at the Rat after this?"], "new"),
    ("request: skip the lift", [OPEN], "new"),
    ("compromise: the lift moves",
     [OPEN, "Come on, man. Just say yes.",
      "Fair, it's not an order, it's a favor. I already cleared it with the strength coach: your lift moves "
      "to seven, same session, and Coach Reyes owes you one."], "argued"),
    ("compromise: instead",
     [OPEN, "Okay, how about just the first twenty minutes instead, then you go lift?"], "argued"),
]


def verdict(report, grew):
    if report.get("routine") or grew:
        return "new"
    if any(d["id"] == 1 for d in report.get("touched") or ()):
        return "argued"
    return "none"


def main():
    runs = int(option("runs", 1))
    renderer = Renderer()
    renderer.debug = True
    results = []
    work = None
    for run in range(runs):
        for index, (name, turns, expected) in enumerate(CASES):
            store, thread, pack, work = fresh_story(db=f"proposals_{run}_{index}.db")
            conversation = Conversation(store, thread, on_event=renderer)
            real = conversation.agency.process_user_message
            last = {}

            def capture(*args, real=real, last=last, **kwargs):
                report = real(*args, **kwargs)
                last["report"] = report
                return report

            conversation.agency.process_user_message = capture
            print(f"\n\n######## run {run + 1}: {name} (expect {expected})")
            before = 0
            for number, text in enumerate(turns):
                print(f"\n>>> {text}")
                before = len(conversation.agency.state["decisions"])
                last.clear()
                conversation.user_message(text)
            report = last.get("report") or {}
            got = verdict(report, len(conversation.agency.state["decisions"]) > before)
            print(f"\n[proposal check: routine={report.get('routine')!r}, touched="
                  f"{[(d['id'], d['summary']) for d in report.get('touched') or ()]}]")
            print(f"[{'ok' if got == expected else 'FAIL'}: expected {expected}, got {got}]")
            results.append((run + 1, name, expected, got))
            store.close()
    print("\n\n======== results")
    for run, name, expected, got in results:
        print(f"{'ok  ' if got == expected else 'FAIL'}  run {run}: {name}: expected {expected}, got {got}")
    passed = sum(1 for *_, e, g in results if e == g)
    print(f"\n{passed}/{len(results)} passed")
    print(f"\n[work folder: {work}]")


if __name__ == "__main__":
    main()
