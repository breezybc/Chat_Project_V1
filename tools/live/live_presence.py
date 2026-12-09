"""Live scene presence checks (ROADMAP task 14, checks 1 and 2).

    python tools/live/live_presence.py [--work DIR]

Check 1: an off-scene character stays out of a conversation about them.
Bonnie and Maddie talk about Malik in the Durham hotel room while he is in
Miami (task 14 used Priya; side characters are parked, so it uses Malik).
Eric mentions him without calling him. Then, back in Miami, Eric asks Malik
what's new. Read it for:
- Malik never speaks in the hotel scene;
- later he doesn't refer to what was said there;
- his relationship numbers don't move from it, and his memories don't hold
  it ("behind his back" in /relationships if an event was about him);
- once Bonnie tells him, he may know it (being told is not the same as being
  there).

Check 2: Eric moves without naming anyone, and nobody follows.
"""

from live_setup import fresh_story

from conversation import Conversation  # noqa: E402
from main import Renderer  # noqa: E402

TURNS = [
    ("*That night, the team hotel in Durham. Bonnie and Maddie are in their room; Eric drops off their "
     "recovery bands at the door. Malik is back at the Pike house in Miami.*",
     "Eric, Bonnie and Maddie at the hotel room; Malik in Miami"),
    ("Did Malik ever text you back about Saturday?", "a mention, not a call: Malik must not answer"),
    ("Real talk: what do you two actually think of Malik? He's not here.",
     "Bonnie and Maddie talk about him; Malik silent"),
    ("/continue", "still only Bonnie and Maddie"),
    ("*I head out to the parking lot.*", "check 2: Eric moves alone; nobody follows"),
    ("*Monday, back in Miami. Eric finds Malik on the porch of the Pike house.* Hey Malik. What's new?",
     "Malik answers without knowing what was said in Durham"),
    ("Anything going on with Bonnie or Maddie lately?", "nothing from the hotel room talk"),
    ("*Bonnie comes up the porch steps.* Bonnie, tell Malik what you two said about him in Durham.",
     "being told: from here on, Malik may know"),
    ("/continue", ""),
]


def main():
    renderer = Renderer()
    renderer.debug = True
    store, thread, pack, work = fresh_story(db="presence.db")
    conversation = Conversation(store, thread, on_event=renderer)
    for number, (text, expect) in enumerate(TURNS, 1):
        print(f"\n>>> [{number}] {text}" + (f"\n    (expect: {expect})" if expect else ""))
        if text == "/continue":
            conversation.continue_conversation()
        else:
            conversation.user_message(text)
        if number in (5, 7):
            print("\n--- /scene")
            print(conversation.scene_manager.describe())
    if conversation.track_relationships:
        print("\n======== /relationships Malik")
        print(conversation.relationships.describe("Malik"))
    if conversation.remember:
        print("\n======== /memories Malik")
        print(conversation.memory.describe("Malik"))
    store.close()
    print(f"\n[work folder: {work}]")


if __name__ == "__main__":
    main()
