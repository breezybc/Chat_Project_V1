"""A whisper inside a message said out loud (error 48, Eric's rule of Dec 9:
only the whispered part is private).

    python tools/live/live_whisper.py [--work DIR]

The Pike house party: Eric whispers to Maddie, then says something to the
room; Bonnie is asked to whisper to Maddie, then say something out loud.

Read it for, after each message with a whisper:
- "[private part]": the whispered segments and who they were whispered to;
- what Bonnie and Malik (not whispered to) were told of the message: the
  out-loud lines in full, the whisper only as "… whispers something to …".
At the end: each message with a private part, and its audience.
"""

from live_setup import fresh_story

from conversation import Conversation  # noqa: E402
from main import Renderer  # noqa: E402
import perception  # noqa: E402

TURNS = [
    "*Saturday night, the Pike house party. Eric, Maddie, Bonnie and Malik are on the couches in the great room.*",
    "*I lean over and whisper to Maddie* Want to get out of here after this? *Then, out loud to everyone:* Who wants pizza?",
    "/continue",
    "Bonnie, whisper to Maddie what you really think of Malik's shirt, then tell everyone out loud what you want "
    "to drink.",
    "/continue",
    "*Maddie leans in and whispers to me* \"Ten minutes, back door.\" *Then she turns to the room and says out loud* "
    "\"I'm grabbing a soda, anyone want one?\"",
    "/continue",
]


def main():
    renderer = Renderer()
    renderer.debug = True
    store, thread, pack, work = fresh_story(db="whisper.db")
    found = []

    def on_event(event):
        renderer(event)
        if event.get("type") != "message":
            return
        part = perception.private_part(event)
        if part:
            segments = event.get("segments") or []
            whispered = [segments[i]["text"] for i in part.get("segments") or [] if i < len(segments)]
            print(f"\n[private part: to {part.get('to')}: {whispered}]")
            for name in ("Bonnie", "Malik", "Maddie", "Eric"):
                view = perception.view_for([event], name, user_name="Eric")
                if view:
                    print(f"[{name} gets: {' / '.join(s.get('text', '') for s in view[0].get('segments') or [])}]")
                else:
                    print(f"[{name} gets: nothing]")
            found.append((event["speaker"], whispered, (event.get("perception") or {}).get("audience")))

    conversation = Conversation(store, thread, on_event=on_event)
    for number, text in enumerate(TURNS, 1):
        print(f"\n>>> [{number}] {text}")
        if text == "/continue":
            conversation.continue_conversation()
        else:
            conversation.user_message(text)

    print("\n======== summary")
    for speaker, whispered, audience in found:
        print(f"{speaker}: whispered {whispered}; audience of the message {audience}")
    if not found:
        print("no message had a private part")
    store.close()
    print(f"\n[work folder: {work}]")


if __name__ == "__main__":
    main()
