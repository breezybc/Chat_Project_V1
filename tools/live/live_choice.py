"""Initiative on an invitation to choose (Eric's ask, Dec 10).

    python tools/live/live_choice.py [--work DIR] [--from N]

Eric, Bonnie and Maddie at the Rat after practice. Eric hands out choices
in narration ("*Maddie looks at the menu and chooses what to eat.*",
"*Bonnie decides.*", "*I let Maddie pick.*") and out loud ("Bonnie, what do
you want to order?", "What do you two want to do after this?"); Bonnie asks
Maddie once herself. Two control turns invite nobody.

Read it for:
- [choice: X was asked to choose ...] before the one asked answers, and that
  they answer first;
- each choice concrete and their own (a dish, a drink, a plan), fitting the
  Rat and the character, not handed back ("whatever you want") or vague;
- no [choice ...] on the control turns.

At the end: each [choice] line with the reply that followed it.
"""

from live_setup import fresh_story, option

from conversation import Conversation  # noqa: E402
from main import Renderer  # noqa: E402

TURNS = [
    "*Tuesday evening at the Rat, after practice. Eric, Bonnie and Maddie grab a booth by the window; "
    "a waiter drops off menus.* I'm starving.",
    "*Maddie looks at the menu and chooses what to eat.*",
    "/continue",
    "Bonnie, what do you want to order?",
    "/continue",
    "*The food arrives. Eric eats in silence for a minute.*",      # control: nobody invited
    "What do you two want to do after this?",
    "/continue",
    "*Bonnie decides.*",
    "/continue",
    "*I slide the dessert menu across the table and let Maddie pick.*",
    "/continue",
    "That was a good practice today.",                               # control
    "/continue",
]


def main():
    renderer = Renderer()
    renderer.debug = True
    store, thread, pack, work = fresh_story(db="choice.db")
    log = []    # ("choice", event) and ("reply", speaker, text), in order

    def on_event(event):
        kind = event.get("type")
        if kind in ("choice", "no_pick"):
            log.append((kind, event))
        if kind == "message" and event.get("speaker") != "Eric":
            text = " ".join(s.get("text", "") for s in event.get("segments") or [])
            log.append(("reply", event["speaker"], text))
        renderer(event)

    conversation = Conversation(store, thread, on_event=on_event)
    last = int(option("from") or len(TURNS))
    for number, text in enumerate(TURNS[:last], 1):
        print(f"\n>>> [{number}] {text}")
        log.append(("turn", number, text))
        if text == "/continue":
            conversation.continue_conversation()
        else:
            conversation.user_message(text)

    print("\n======== choices")
    turn = None
    for index, item in enumerate(log):
        if item[0] == "turn":
            turn = item
        if item[0] == "no_pick":
            print(f"     [no pick, {item[1]['action']}: {item[1]['reply'][:200]}]")
        if item[0] != "choice":
            continue
        reply = next((other for other in log[index + 1:] if other[0] == "reply"), None)
        event = item[1]
        print(f"[{turn[1]}] {event['speaker']} asked by: {event['quote']}")
        if reply:
            print(f"     -> {reply[1]}: {reply[2][:300]}")
    store.close()
    print(f"\n[work folder: {work}]")


if __name__ == "__main__":
    main()
