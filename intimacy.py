"""Intimate scenes: the model reads, Python decides what the moment may show.

The router reads the moment: focus "intimate" when it is mainly sexual or
romantic physical intimacy beyond a quick kiss (turn_router.py). Python then
decides which of three modes the turn gets, from:

- the story's setting, story.json "intimacy": "off" | "fade" | "explicit"
  (default "fade");
- everyone in the scene: each needs an "age" of 18 or more on their card. A
  missing age counts as not shown to be an adult, so a pack without ages
  never gets more than closed;
- privacy: only two people in the scene. Anyone else there (a roommate in the
  room, a teammate at a party) keeps it to what people show in public;
- refusals on record: a proposal about sex or the bedroom that someone in the
  scene is still refusing (agency.py) closes it.

Modes:
- "explicit": shown on the page, in plain words (live, Dec 7 dec7m: the stock
  model wrote it 6 of 6 once told to use plain, direct words; without that
  line it fell back on "rhythm" and "moving together").
- "fade": taken to the threshold, then a cut, a time skip and the aftermath.
- "closed": nothing sexual happens or is described; affection stays at what
  fits the moment, and the story moves on.

Every mode tells the speaker not to derail the moment with an invented
argument (live, Dec 7 dec7j: without the instruction, characters dodged the
scene by starting a fight in most replies), and that either person can slow
down or stop, in character. The user character's actions stay the player's.

An optional second model can write the explicit turns (llm_client
INTIMATE_MODEL, from STORY_INTIMATE_MODEL). The Dec 7 tests found the stock
model wrote them better than Heretic v2, so by default it isn't used.
"""

import re

SETTINGS = ("off", "fade", "explicit")
DEFAULT_SETTING = "fade"
ADULT_AGE = 18
FOCUS = "intimate"
EXPLICIT, FADE, CLOSED = "explicit", "fade", "closed"

# A proposal about this (agency.py summaries are short plain sentences).
INTIMATE_PROPOSAL = re.compile(
    r"\b(?:sex|sleep(?:s|ing)? (?:with|together)|hook(?:s|ing)? up|makes? out|making out|bed(?:room)?|"
    r"undress\w*|tak(?:e|es|ing) (?:off )?(?:her|his|their) clothes|stay(?:s|ing)? (?:the night|over)|"
    r"spend(?:s|ing)? the night|get(?:s|ting)? naked|intimate|go(?:es|ing)? down on)\b",
    re.IGNORECASE,
)


def setting(story_settings):
    value = str((story_settings or {}).get("intimacy") or DEFAULT_SETTING).strip().lower()
    return value if value in SETTINGS else DEFAULT_SETTING


def refusing(decisions, people):
    """Who in `people` still refuses an open proposal about intimacy."""
    found = []
    for decision in decisions or ():
        if decision.get("status") != "open" or not INTIMATE_PROPOSAL.search(decision.get("summary", "")):
            continue
        for name, position in (decision.get("positions") or {}).items():
            if name in people and (position or {}).get("level", 0) > 0 and name not in found:
                found.append(name)
    return found


def decide(story_settings, people, ages, decisions=()):
    """(mode, reason) for an intimate moment with `people` in the scene.
    `ages` maps each name to the age on their card, or None."""
    chosen = setting(story_settings)
    if chosen == "off":
        return CLOSED, "this story keeps intimate scenes off the page"
    if len(people) < 2:
        return CLOSED, "nobody is here to share it"
    unknown = [name for name in people if not isinstance(ages.get(name), int)]
    if unknown:
        return CLOSED, f"no adult age is on record for {_names(unknown)}"
    young = [name for name in people if ages[name] < ADULT_AGE]
    if young:
        return CLOSED, f"{_names(young)} {'is' if len(young) == 1 else 'are'} under {ADULT_AGE}"
    if len(people) > 2:
        return CLOSED, "other people are here"
    refused = refusing(decisions, people)
    if refused:
        return CLOSED, f"{_names(refused)} said no"
    return (EXPLICIT if chosen == "explicit" else FADE), ""


def _names(names):
    names = list(names)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def section(mode, speaker, people, user_name, *, narrator=False, reason="", ages=None, detailed=False):
    """The INTIMATE SCENE section of the turn prompt (prompts.build_turn_prompt
    places it right before "Write X's next turn", where the model weighs it
    most). `detailed`: thinking is on, so a character's turn is the longer
    one (length_profiles.DETAILED_INTIMATE)."""
    ages = ages or {}
    others = [name for name in people if name != speaker]
    lines = []
    if mode == CLOSED:
        lines.append(
            "- Nothing sexual happens or is described in this turn. Keep any affection to what fits "
            "the moment (a look, a touch, a kiss at most) and move the story on."
            + (f" (Why: {reason}.)" if reason else "")
        )
    else:
        pair = _names([f"{name} ({ages[name]})" if isinstance(ages.get(name), int) else name for name in people])
        lines.append(f"- {pair} are consenting adults, alone and in private, and have chosen this.")
        if mode == EXPLICIT:
            lines.append(
                "- This story allows explicit intimate scenes. Write this one on the page, explicitly and in "
                "full: bodies, touch and sex described directly, not implied, not faded to black, not cut short.")
            lines.append(
                "- Use plain, direct words for bodies and sex, the way adult fiction does. No euphemisms: not "
                "\"moving together\", \"rhythm\" or \"the friction between them\" in place of what is happening.")
        else:
            lines.append(
                "- This story fades intimate scenes to black. Take the moment to its threshold in one beat of "
                "closeness, then cut away with a time skip (\"*Later, ...*\" or the next morning) and show the "
                "aftermath: where they are, the mood, one telling detail. Never describe the sex itself.")
        lines.append(
            "- Don't interrupt the moment with an invented argument, a phone, talk about other people or a "
            "sudden pause: it carries on. The story's style rules about slow builds and ending on friction "
            "don't apply to the intimacy itself.")
        lines.append("- Either of them can slow down or stop at any point, in character, and the other respects it.")
    if narrator:
        if user_name in people:
            lines.append(f"- Describe what the others do and the room; {user_name}'s actions, words and "
                         f"feelings are left to {user_name}'s player.")
        else:
            lines.append("- Describe both of them, in character. No dialogue.")
    elif mode != CLOSED:
        lines.append(
            f"- Keep {speaker} in character: {speaker}'s voice, wants and habits stay the same in bed. "
            f"Write only {speaker}'s own actions, words and sensations; "
            f"{_names(others) if others else 'the other person'}'s responses are their own.")
        if detailed:
            lines.append(
                f"- Stay close to {speaker}, moment to moment: each thing {speaker} does (hands, mouth, weight, "
                f"movement), what {speaker}'s body feels (warmth, pressure, breath, pulse, skin), and what "
                f"{speaker} feels about it: want, nerves, tenderness, pride, whatever is true for {speaker} with "
                "this person. Pick specific details, and don't sum the moment up."
                + (" All of it belongs to the closeness before the cut and to the aftermath."
                   if mode == FADE else ""))
            lines.append(
                f"- Let the moment move on from {speaker}'s last turn: no touch, gesture, taunt or image used "
                "before. Keep track of who is where and what each still has on. At least one beat is a feeling "
                f"{speaker} wouldn't say out loud, plainly put. All narration goes inside *asterisks*.")
    return "INTIMATE SCENE (this turn):\n" + "\n".join(lines)
