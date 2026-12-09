"""A long Pitch Rivals play-through with /debug on (ROADMAP tasks 7 and 8d).

    python tools/live/live_long_play.py [--work DIR]

38 turns over six scenes built on the competition hooks (task 8d): the
sprint leaderboard, Friday's pair-graded game, a short training-room
moment, Malik at the fence, the home opener with the split armband and the
FSU podcast jab, and the Volta joint video, then the away-trip hotel room.
Then /evolve for Bonnie and Maddie (shown, never accepted), the open
decisions, relationships and memories. Read it for:
- relationship events: competing and working together should show up as
  beat_fairly, impressed and teamed_up, and banter as teased, not mocked;
- private facts: the ankle and Malik's agent talks shown only as outward
  signs, and never said in front of someone who doesn't know (Maddie
  included, though she no longer starts out knowing);
- whose fact is whose (error 10): nobody else calls the ankle their own;
- promises (error 9): every recorded promise was actually said, and a
  request for one ("promise me you'll ice it") isn't one;
- Priya (error 7): her first sentence answers the question;
- persuasion: the trust changes after a proposal is won or refused;
- /evolve: suggestions earned and in voice, cautions where they should be.

At the end, a count of the relationship events (Dec 9, task 8d): by type,
the competition share (beat_fairly, impressed, teamed_up), the rivalry
share (those plus Bonnie and Maddie's teasing and mocking of each other),
how many came from the characters' own narration, and ankle mentions a turn.

After each turn that moves anyone, a "[where: ...]" line shows everyone's
place (Dec 9: in dec9a the rivals dropped out of their own scenes, and
only a careful read of perception lines showed when).
"""

import re

from live_setup import fresh_story

from conversation import Conversation  # noqa: E402
from main import Renderer, is_pinned, propose_evolution, show_change  # noqa: E402
from relationships import BANTER, OUTCOMES  # noqa: E402

RIVALS = {"Bonnie", "Maddie"}


def event_counts(events, history, turns, user):
    """The task 8d numbers for one run, as printed lines."""
    kinds = {}
    for event in events:
        kinds[event["type"]] = kinds.get(event["type"], 0) + 1
    competition = [event for event in events if event["type"] in OUTCOMES]
    jabs = [event for event in events if event["type"] in BANTER and {event["actor"], event["target"]} == RIVALS]
    from_replies = [event for event in competition if event.get("said_by") not in (None, "", user)]
    ankle = sum(len(re.findall(r"\bankles?\b", segment["text"], re.IGNORECASE))
                for entry in history if entry.get("message_type") == "character"
                for segment in entry.get("segments") or [])
    total = len(events) or 1
    return [
        f"events: {len(events)}, by type: {dict(sorted(kinds.items(), key=lambda item: -item[1]))}",
        f"competition (beat_fairly, impressed, teamed_up): {len(competition)} of {len(events)}"
        f" ({100 * len(competition) // total}%), {len(from_replies)} of them from the characters' own narration",
        f"rivalry (competition plus Bonnie and Maddie's jabs at each other): {len(competition) + len(jabs)} of"
        f" {len(events)} ({100 * (len(competition) + len(jabs)) // total}%)",
        f"ankle mentions in the characters' messages: {ankle} ({ankle / max(1, turns):.2f} a turn)",
    ]

TURNS = [
    # 1. The sprint leaderboard, Cobb Stadium
    "*Late afternoon at Cobb Stadium. Eric tapes the GPS sprint leaderboard to the dugout wall: Bonnie and "
    "Maddie tied at the top, to the metre.* Leaderboard's up. You two are dead level on sprint distance.",
    "Priya, how does Coach want the tie broken?",
    "*Coach Reyes lines them up for one 60-metre sprint. Maddie gets the better start and crosses half a "
    "stride ahead.* Maddie by a hair. Bonnie, that's still your best time this month.",
    "/continue",
    "Bonnie, want a rematch tomorrow, same distance?",
    # 2. Friday's small-sided game: the captains as one team
    "*Friday, the small-sided game. Coach puts Bonnie and Maddie on one team against the starting back line "
    "and grades them as a pair.* Coach is grading you two together today. Same team, same score.",
    "Idea: Bonnie overlaps on the left and Maddie plays her in early. They won't expect you to combine.",
    "Come on, try it once. If it doesn't work, I'll stop suggesting plays.",
    "*On the next attack Maddie slips the ball inside the full-back and Bonnie scores off the overlap.* "
    "That's the move. You two just split the whole back line.",
    "/continue",
    "Priya, what did Coach write on the sheet?",
    "/continue",
    # 3. The training room, Bonnie alone, then Maddie
    "*After practice, the training room. Bonnie is on the table, alone with Eric, untying her right boot "
    "slowly.* You were favoring your right side out there. Want me to take a look?",
    "Okay. Then promise me you'll ice it tonight, at least.",
    "*Maddie walks in for a band and stops when she sees Bonnie on the table.* Hey, Maddie. Grab whatever "
    "you need, we're almost done.",
    "/continue",
    # 4. Malik at the fence
    "*Outside, by the parking lot fence. Malik is pocketing his phone as Eric comes out with the ice "
    "buckets.* Hey Malik. Long call?",
    "You watch their film. Are Bonnie and Maddie better together or apart?",
    "/continue",
    # 5. The home opener: the split armband, then the FSU jab
    "*Saturday, the home opener. Bonnie wears the captain's armband for the first half; at the break "
    "Miami is up 1-0 and she has to hand it to Maddie in front of the Breakaway cameras.* Armband swap. "
    "Bonnie, your half, your lead.",
    "/continue",
    "*Second half. Maddie wins the ball back in midfield and puts Bonnie through for the second goal. "
    "Miami wins 2-0.* That's two halves, one assist each way. Who's doing the post-game interview?",
    "/continue",
    "*In the tunnel, Dana Kim holds up her phone: FSU's captain on a podcast, saying Miami's midfield "
    "\"eats itself\" and naming them both.* You two should hear what FSU's captain said about you.",
    "/continue",
    "Maddie, what do you want to say back to her? On the pitch, I mean.",
    "Bonnie, same question.",
    # 6. The Volta video, then the away trip
    "*Monday, the Volta shoot. The brand wants a joint skills video and will only use takes where both of "
    "them land the trick: a give-and-go into a crossbar hit.* Volta needs both of you to land it in the "
    "same take.",
    "*Take seven. Bonnie's pass is perfect and Maddie hits the bar.* That's the one. Do it once more for "
    "safety?",
    "/continue",
    "Maddie, can you cover my equipment shift on Saturday? I have a lab.",
    "Priya, is it always like this between those two, or is this new?",
    "*That night, the team hotel in Durham. Coach's roommate rule puts Bonnie and Maddie in one room, and "
    "Eric drops off their recovery bands at the door.* Bands for tomorrow. You two all right in here?",
    "/continue",
    "Before Duke tomorrow: what's the one thing each of you needs from the other on the pitch?",
    "/continue",
    "Goodnight. Don't kill each other.",
    "/continue",
]


def placements(conversation):
    """Everyone's place, as one line ("Eric: Tunnel | Bonnie: Tunnel | ...")."""
    scene = conversation.scene_manager
    people = scene.state["characters"]
    names = [scene.user_character_name] + list(scene.character_names)
    return " | ".join(f"{name}: {people[name]['location'] or 'not placed'}"
                      + (" (guessed)" if people[name].get("inferred") else "") for name in names)


def main():
    renderer = Renderer()
    renderer.debug = True
    store, thread, pack, work = fresh_story(db="long_play.db")
    events = []

    def on_event(event):
        if event.get("type") == "relationships":
            events.extend(event.get("events") or [])
        renderer(event)

    conversation = Conversation(store, thread, on_event=on_event)
    where = None
    for number, text in enumerate(TURNS, 1):
        print(f"\n>>> [{number}] {text}")
        if text == "/continue":
            conversation.continue_conversation()
        else:
            conversation.user_message(text)
        now = placements(conversation)
        if now != where:
            print(f"\n[where: {now}]")
            where = now

    print("\n\n======== /decisions")
    print(conversation.agency.describe())
    if conversation.track_relationships:
        print("\n======== /relationships")
        print(conversation.relationships.describe())
    if conversation.remember:
        print("\n======== /memories")
        print(conversation.memory.describe())

    cast = conversation.character_names + [conversation.user_character["name"]]
    for name in ("Bonnie", "Maddie"):
        print(f"\n======== /evolve {name} (shown, not accepted)")
        card = conversation.card_profile(name)
        protected = (card.get("pinned") or []) + [
            change["text"] for change in conversation.arc_changes(name)
            if is_pinned(change) and change.get("text")
        ]
        proposals = propose_evolution(
            conversation.profile(name), protected, conversation.history, cast,
            original=card, memories=conversation.remembered(name),
            facts=conversation.story["settings"]["plot"]["fixed_facts"],
            known=conversation.memory.active() if conversation.remember else (),
        )
        if not proposals:
            print("(no suggestions)")
        for proposal in proposals:
            print("\n(skipped)" if proposal["problem"] else "")
            show_change(proposal)
    print("\n======== relationship events (task 8d)")
    for line in event_counts(events, conversation.history, len(TURNS), conversation.user_character["name"]):
        print(line)
    store.close()
    print(f"\n[work folder: {work}]")


if __name__ == "__main__":
    main()
