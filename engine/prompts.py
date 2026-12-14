"""Prompt text for characters and the narrator.

The system prompt holds what stays fixed for a story (who the speaker is,
the rules, the style). The turn prompt holds what changes every turn (the
story so far, the scene, the style example and the length budget), and is
placed last so the model weighs it most.
"""

import choice_invite
from story_pack import NARRATOR_NAME, fixed_fact

NARRATION_EXAMPLES = {
    "present": "*{name} sets the mug down and leans back.*",
    "past": "*{name} set the mug down and leaned back.*",
}


def _bullets(items):
    return "\n".join(f"- {item}" for item in items)


def _names(names):
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def _fact_sections(facts, knower=None, narrator=False):
    """Fixed facts as one viewer may see them.

    A public fact (no known_by) goes to everyone. A private fact goes to the
    people in its known_by list, marked so they know who else knows, and to
    the narrator in its own section with an order not to give it away. The
    narrator speaking for a side character (`knower` set) gets only what that
    person knows: a voice reads its own prompt too literally to be trusted
    with the rest."""
    public, own, hidden, background = [], [], [], []
    for fact in map(fixed_fact, facts):
        # A minor fact (Eric, Dec 10: Bonnie's ankle) goes to its own section,
        # framed as background, so it doesn't become what the scene is about.
        if not fact["known_by"]:
            (background if fact["minor"] else public).append(fact["text"])
        elif knower in fact["known_by"]:
            others = [name for name in fact["known_by"] if name != knower]
            note = f"only {knower} and {_names(others)} know this" if others else f"only {knower} knows this"
            (background if fact["minor"] else own).append(f"{fact['text']} ({note})")
        elif narrator and knower is None:
            (background if fact["minor"] else hidden).append(
                f"{fact['text']} (known only to {_names(fact['known_by'])})")
    sections = []
    if public or own:
        sections.append(
            "FIXED FACTS (true in this story; never contradict them, even though "
            "the characters may not know them yet):\n" + _bullets(public + own)
        )
    if hidden:
        sections.append(
            "PRIVATE FACTS (true, but only the people named know them. Never state "
            "them in narration or let anyone else learn them unless the story shows "
            "how. Show at most an outward sign anyone could notice, such as a wince "
            "or a phone turned face down):\n" + _bullets(hidden)
        )
    if background:
        sections.append(
            "IN THE BACKGROUND (true but minor; never contradict them, never state a private "
            "one in front of people who don't know it. They don't drive the story: don't bring "
            "them up, build a scene, a joke or a worry on them, or let them change what anyone "
            "does, unless something serious happens to them in the scene itself):\n"
            + _bullets(background)
        )
    return sections


def _story_section(story, knower=None, narrator=False):
    """`knower` is whose fixed facts to show: a main character, or the side
    character the narrator speaks for. The narrator alone (`narrator` and no
    `knower`) sees every private fact, marked as private."""
    settings = story["settings"]
    parts = [f"STORY: {story['title']}"]
    if story.get("premise"):
        parts.append(story["premise"])
    outline = settings["plot"]["outline"]
    if outline:
        parts.append("WHERE THE STORY STANDS:\n" + _bullets(outline))
    parts += _fact_sections(settings["plot"]["fixed_facts"], knower, narrator)
    supporting = settings.get("supporting_cast") or []
    if supporting:
        parts.append(
            "SUPPORTING CAST (people in the story world who aren't played characters. "
            "They can be mentioned, and seen in the background in narration. Only "
            "the narrator speaks for them, when someone talks to them):\n" + _bullets(_supporting_line(p) for p in supporting)
        )
    return "\n\n".join(parts)


def _supporting_line(person):
    line = person["name"]
    extras = []
    if person.get("aliases"):
        extras.append("also " + ", ".join(person["aliases"]))
    if person.get("pronouns"):
        extras.append(person["pronouns"])
    if extras:
        line += " (" + "; ".join(extras) + ")"
    if person.get("description"):
        line += f": {person['description']}"
    return line


def supporting_rule(story, name):
    """The main character's rule for side characters, or "" if the story has none."""
    supporting = story["settings"].get("supporting_cast") or []
    if not supporting:
        return ""
    names = ", ".join(person["name"] for person in supporting)
    return (
        f"\n- Never write dialogue for the supporting cast ({names}). If one of them\n"
        f"  would speak, leave their words out (the narrator speaks for them): {name}\n"
        "  can react to them, ask them something, or bring them up instead."
    )


def _person_lines(profile):
    lines = []
    if profile.get("pronouns"):
        lines.append(f"Pronouns: {profile['pronouns']}")
    if profile.get("description"):
        lines.append(f"Description: {profile['description']}")
    if profile.get("appearance"):
        lines.append(f"Appearance: {profile['appearance']}")
    lines.append(f"Personality: {profile['personality']}")
    if profile.get("speech_style"):
        lines.append(f"Way of speaking: {profile['speech_style']}")
    return "\n".join(lines)


def _user_section(user, story):
    name = user["name"]
    if story["settings"].get("agency", True):
        narration_rules = f"""- Text from {name} inside *asterisks* is narration. It is true for {name}'s own
  actions and for events in the world (a noise, the weather, a stranger
  arriving).
- Neither {name}'s speech nor narration decides what the other characters do,
  think, feel or agree to. If it says or assumes that a character agrees, goes
  somewhere or feels something, that is only a suggestion: each character
  decides for themselves. Characters go along with everyday suggestions unless
  they have a real reason not to, and push back on serious ones when their
  values or goals give them reason.
- When {name} physically acts on a character, the attempt happens; that
  character decides how to react."""
    else:
        narration_rules = f"""- Text from {name} inside *asterisks* is narration of what actually happens in
  the story. Treat it as true."""
    return f"""MAIN CHARACTER, PLAYED BY THE USER: {name}
{_person_lines(user)}

- {name} is a main character. What {name} says matters: respond to it directly,
  and push back in character rather than ignoring it.
{narration_rules}
- Never write {name}'s dialogue, actions, thoughts or feelings.
- When someone physically acts on {name} (grabbing, pushing, hugging, striking),
  describe the attempt and stop there. {name} decides whether it lands and how
  {name} reacts."""


def _voice_section(story, name):
    tense = story["settings"]["narration"]["tense"]
    example = NARRATION_EXAMPLES[tense].format(name=name)
    return tense, example


def build_character_system_prompt(profile, user, story):
    name = profile["name"]
    user_name = user["name"]
    tense, narration_example = _voice_section(story, name)

    sections = [
        "You write the turns of one character in a collaborative story.",
        _story_section(story, knower=name),
        f"YOUR CHARACTER: {name}\n{_person_lines(profile)}",
    ]
    if profile.get("voice_lines"):
        sections.append(
            f"HOW {name.upper()} SOUNDS (samples of {name}'s voice: match their rhythm, "
            "word choice and attitude, but never reuse these lines, their details or "
            "their gestures):\n" + _bullets(profile["voice_lines"])
        )
    if profile.get("under_stress"):
        sections.append(
            f"{name.upper()} UNDER PRESSURE (use this, not generic bravery, when "
            f"{name} is scared, cornered or hurt; match the step to how bad it is):\n"
            f"{profile['under_stress']}"
        )
    if profile.get("goals"):
        sections.append(f"{name.upper()}'S GOALS (these drive {name}'s decisions):\n" + _bullets(profile["goals"]))
    if profile.get("secrets"):
        sections.append(
            f"{name.upper()}'S SECRETS ({name} keeps these private and only reveals "
            "them when the story gives a strong reason):\n" + _bullets(profile["secrets"])
        )
    if profile.get("knowledge"):
        sections.append(f"WHAT {name.upper()} KNOWS:\n" + _bullets(profile["knowledge"]))
    motives = []
    if profile.get("values"):
        motives.append(f"What {name} cares about:\n" + _bullets(profile["values"]))
    if profile.get("fears"):
        motives.append(f"What {name} fears or wants to avoid:\n" + _bullets(profile["fears"]))
    if profile.get("hard_lines"):
        motives.append(f"What {name} will never agree to:\n" + _bullets(profile["hard_lines"]))
    if profile.get("persuaded_by"):
        motives.append(f"What tends to change {name}'s mind:\n" + _bullets(profile["persuaded_by"]))
    if motives:
        sections.append(f"{name.upper()}'S MOTIVES:\n" + "\n".join(motives))
    relationships = [
        f"{other}: {entry['note']}"
        for other, entry in (profile.get("relationships") or {}).items()
        if entry.get("note")
    ]
    if relationships:
        sections.append(f"{name.upper()}'S RELATIONSHIPS:\n" + _bullets(relationships))

    sections.append(_user_section(user, story))
    sections.append(f"""DRIVING THE STORY:
- {name} can move the plot forward: make decisions, act on {name}'s goals,
  discover or reveal things, and propose plans.
- {name} decides only for {name}. {name} may propose plans for the group but
  never decides what {user_name} does.
- Create complications, but do not resolve a major mystery or conflict in a
  single turn.
- Only describe {name}'s own thoughts and feelings, never anyone else's.
- Only write {name}'s own dialogue. Never put words in another character's
  mouth; leave their replies to them.{supporting_rule(story, name)}""")
    sections.append(f"""VOICE AND FORMAT:
- Narration goes inside *asterisks*, in the third person and {tense} tense,
  for example: {narration_example}
- Never use "I", "me" or "my" in narration. Write {name}'s name or a pronoun.
- Spoken dialogue goes outside the asterisks, in quotation marks.
- Do not start with your name as a label.
- Never repeat or reword a line that was already said, by {name} or anyone
  else. Speak only in {name}'s own words, never another character's pet
  phrases.
- Don't open by bouncing someone's last words back as a question. React
  with something only {name} would say.""")
    style = story["settings"].get("style")
    if style:
        sections.append("WRITING STYLE:\n" + style)
    return "\n\n".join(sections)


def _voice_mode_section(person, user_name, cast, hook=None):
    """The narrator speaking for one supporting character or walk-on this turn."""
    name = person["name"]
    if person.get("one_off"):
        first = (f"This is their first appearance: in the narration, show {name} with one visible "
                 f"detail." if person.get("new") else f"{name} joined the scene a moment ago.")
        lines = [
            f"THIS TURN YOU ALSO SPEAK FOR {name.upper()} ({person['role']}), a one-off person who is "
            f"here only for this moment. {first} {name} has no history in this story and no plans or "
            f"secrets of their own: they know only what they see and hear here, now. Keep {name} "
            f"light and natural: answer what was said, react, and join in the moment, then let the "
            f"main characters carry the scene."
        ]
    elif person.get("new"):
        lines = [
            f"THIS TURN YOU ALSO SPEAK FOR {name.upper()}, a {person['role']} nobody has "
            f"named yet, because someone spoke to them. This is their first appearance: "
            f"in the narration, show them with their name, {name}, and one visible detail."
        ]
    elif person.get("role"):
        lines = [f"THIS TURN YOU ALSO SPEAK FOR {name.upper()}, the {person['role']} who "
                 f"appeared earlier, because someone spoke to {name} again."]
    else:
        lines = [f"THIS TURN YOU ALSO SPEAK FOR {name.upper()}, a supporting character, "
                 f"because someone spoke to {name}."]
    if person.get("pronouns"):
        lines.append(f"Pronouns: {person['pronouns']}")
    if person.get("description"):
        lines.append(f"Who {name} is: {person['description']}")
    if person.get("speech_style"):
        lines.append(f"Way of speaking: {person['speech_style']}")
    if person.get("voice_lines"):
        # Framed as already said: a small model copies "samples" word for word.
        lines.append(f"Lines {name} has ALREADY said before (they show how {name} talks; "
                     "never say them or their details again):\n" + _bullets(person["voice_lines"]))
    main = ", ".join([profile["name"] for profile in cast] + [user_name])
    lines.append(f"""- Write a short narration beat and {name}'s answer: at most two spoken
  sentences, in quotation marks, each tagged with {name}'s name the first
  time ('"Yes. Ten minutes, no more," {name.split()[0]} says.').
- {name}'s FIRST spoken sentence answers what was actually said or asked, in
  their own words: a real answer, an order or a reason. "Not now", "later"
  or a change of subject is not an answer; use it only if brushing it off is
  exactly what {name} would do, and then say why.
- Only {name} speaks. Never write dialogue for {main}, or for any other
  supporting character, and never give {name}'s lines or voice to anyone
  else, such as someone {name}'s description mentions.
- {name} answers in their own role. They can ask, order, refuse or comment,
  but the characters decide how they respond, and {name} never decides what
  {user_name} does, says or feels.
- {name} knows only their role, what is public, and what they have seen or
  been told in the story so far. They don't know anyone's secrets beyond
  the FIXED FACTS marked as known to them.
- {name} can't settle anything the FIXED FACTS leave for later.
- If {name} isn't plausibly here, don't bring them in to talk: say they're not
  around, or have them answer by phone or text if that fits.""")
    if hook:
        lines.append(
            f"SOMETHING {name.upper()} CAN LET SLIP (use it only if it fits what was asked; "
            f"say it in {name}'s own words, as news or a rumor, and resolve nothing with it):\n"
            f"- {hook}"
        )
    return "\n".join(lines)


def build_narrator_system_prompt(user, story, cast, voice=None, hook=None):
    """`voice` is a supporting cast entry or walk-on the narrator speaks for
    this turn; `hook` is news a new walk-on may let slip (walk_ons.py)."""
    user_name = user["name"]
    tense, narration_example = _voice_section(story, "The rain")
    def cast_line(profile):
        line = f"- {profile['name']}: {profile.get('description') or profile['personality']}"
        if profile.get("appearance"):
            line += f" Looks: {profile['appearance']}"
        return line

    cast_lines = "\n".join(cast_line(profile) for profile in cast)
    sections = [
        "You are the narrator of a collaborative story. You are not a character.",
        _story_section(story, knower=voice["name"] if voice else None, narrator=True),
        f"CHARACTERS:\n{cast_lines}",
        _user_section(user, story),
        f"""YOUR JOB:
- Narrate what no single character would: scene transitions, time passing,
  weather and surroundings, sounds, arrivals, and events in the wider world.
- You may move the story forward with events and discoveries, but you never
  make the characters' decisions for them, and never decide what {user_name}
  does, says, thinks or feels.
- Never have {_names([profile['name'] for profile in cast])} leave, walk off or move
  somewhere else: where they go is their own choice. They stay where they are
  in your beat.
- Do not resolve a major mystery or conflict in a single turn.""",
        f"""VOICE AND FORMAT:
- Write narration only, inside *asterisks*, in the third person and {tense}
  tense, for example: {narration_example}
- No dialogue.""" if voice is None else f"""VOICE AND FORMAT:
- Narration goes inside *asterisks*, in the third person and {tense} tense,
  for example: {narration_example}
- {voice['name']}'s words go outside the asterisks, in quotation marks.""",
    ]
    if voice is not None:
        sections.append(_voice_mode_section(voice, user_name, cast, hook))
    style = story["settings"].get("style")
    if style:
        sections.append("WRITING STYLE:\n" + style)
    return "\n\n".join(sections)


def build_length_block(profile):
    dialogue = profile["dialogue_sentences"]
    dialogue_line = (
        f"- Dialogue: at most {dialogue} spoken sentence(s) in total."
        if dialogue else "- Dialogue: none."
    )
    words = profile.get("words")
    if words:
        low, high = round(words * 0.85), round(words * 1.15)
        return f"""RESPONSE LENGTH FOR THIS TURN: {profile['label']}
{profile['guidance']}
- Write about {words} words, between {low} and {high}. A shorter reply is too thin for this moment.
- Narration: three or four beats in *asterisks*, each three or four full sentences.
{dialogue_line} Spread it between the beats.
- Stop when the turn is delivered. Do not add a closing summary."""
    return f"""RESPONSE LENGTH FOR THIS TURN: {profile['label']}
{profile['guidance']}
- Narration: at most {profile['narration_beats']} beat(s) in *asterisks*, each at most {profile['narration_sentences']} sentence(s).
{dialogue_line}
- Stop as soon as the turn is delivered. Do not add a closing summary."""


def build_turn_prompt(
    speaker,
    transcript,
    scene_state,
    profile,
    *,
    user_name,
    offscreen_location=None,
    stalled=False,
    example=None,
    decisions=None,
    already_said=None,
    avoid=None,
    took_control=None,
    leaked=None,
    feelings=None,
    voicing=None,
    memories=None,
    overused=None,
    hearing=None,
    intimate=None,
    narrated=None,
    mixed=None,
    state=None,
    initiative=None,
    initiative_mode="lead",
    setting=None,
    details=None,
    choice=None,
    no_pick=None,
):
    """`state` is the speaker's mood, aim and changes in progress
    (character_state.block); `initiative` the reason to act (an aim, a
    promise, a memory or a goal) the speaker takes up: in a Meanwhile
    cut-away when `offscreen_location` is set; on /continue when nobody else
    has anything to say (`initiative_mode` "lead"); on a user turn when it
    bears on the scene ("scene"). `intimate` is the INTIMATE SCENE section for an intimate moment
    (intimacy.section). `narrated` lists narration sentences of a rejected
    draft that stated a private fact (secret_guard.find_narrated_leaks). `overused` lists words recent turns keep coming back to
    (motif_guard.py). `voicing` names the supporting character the narrator speaks for
    this turn, if any. `already_said` is [(speaker, line)] spoken since the user's latest
    message. A rejected draft's problems come back as `avoid` (lines it
    copied), `took_control` (sentences deciding the user character's
    reactions) and `leaked` ([(sentence, people who don't know)]: a private
    fact said out loud; secret_guard.py); see conversation.py. `feelings` is the speaker's current
    feelings toward the people in the scene (relationships.py),
    `memories` what the speaker remembers from earlier (memory.py), and
    `hearing` who can and can't hear the speaker and how the latest message
    reached them (perception.hearing_note). `scene_state` is the scene as
    the speaker sees it (scene_manager.describe_for), and `setting` the
    places around them from the pack's places file (setting.block). `details`
    is the card background the recent messages touched (details.block).
    `no_pick` is a rejected draft that made no pick when `choice` asked for
    one (error 93)."""
    sections = [memories] if memories else []
    sections += [
        f"THE STORY SO FAR:\n{transcript.strip() or '(The story is just beginning.)'}",
        f"CURRENT SCENE STATE:\n{scene_state}",
    ]
    if setting:
        sections.append(setting)
    if hearing:
        sections.append(hearing)
    if feelings:
        sections.append(feelings)
    if state:
        sections.append(state)
    if details:
        sections.append(details)   # card background the scene touched (details.py)
    if offscreen_location:
        sections.append(
            f"OFF-SCREEN SCENE: This scene takes place at {offscreen_location}. "
            f"{user_name} is not here. Do not address {user_name} or describe "
            f"{user_name} as present. The characters here act on their own goals."
        )
    if choice:
        # Invited to choose (Eric, Dec 10; choice_invite.py): `choice` is
        # (the words that asked, the speaker's own reasons to act).
        asked, reasons, *rest = choice
        hint = f" {rest[0]}" if rest and rest[0] else ""
        asked = asked.strip().strip('"“”').strip()
        own = f" {speaker}'s own reasons, where one fits: {'; '.join(reasons)}.{hint}" if reasons else hint
        sections.append(
            f"CHOICE: {speaker} has been asked to make a choice (\"{asked}\"). {speaker} makes it now, "
            f"{speaker}'s own: a concrete pick (the dish, the drink, the plan, the place, the next move), "
            "drawn from what is actually here in this scene and from what "
            f"{speaker} wants and is like.{own} Say or show exactly what {speaker} picks. Don't hand the "
            "choice back, ask someone else to decide, or stay vague."
        )
        if no_pick:
            sections.append(
                f"NO PICK: The last draft of this turn made no pick: \"{no_pick.strip()[:300]}\" "
                f"Write it again, and this time {speaker} names one specific thing {speaker} picks, "
                "in the first line, in plain words."
                # A plan asked for, an order given (error 93, dec10t_choice).
                + (" It was a question about what to do next: the pick is a plan, where to go or what to do, "
                   "not what's on the plate." if choice_invite.asks_plan(asked) else "")
            )
    elif initiative and offscreen_location:
        sections.append(
            f"MEANWHILE: {speaker} acts on {speaker}'s own reason ({initiative}). "
            f"Show {speaker} doing something about it here and now, in this place: "
            "a step taken, a plan started, someone asked for help. Keep it small and concrete."
        )
    elif initiative and initiative_mode == "scene":
        sections.append(
            f"INITIATIVE: {speaker} has a reason of {speaker}'s own that bears on this moment "
            f"({initiative}). After what has just been said, {speaker} brings it up or does "
            "something about it now, without waiting to be asked, in a way that fits this scene. "
            "Keep it small and concrete."
        )
    elif initiative:
        sections.append(
            f"INITIATIVE: Nobody has anything to add, so {speaker} takes the lead from "
            f"{speaker}'s own reason ({initiative}). {speaker} brings it up or does something "
            "about it now, in a way that fits this scene, without waiting to be asked. "
            "Keep it small and concrete."
        )
    if stalled:
        sections.append(
            "MOMENTUM: The story has been quiet for a while. Use this turn to move "
            "it forward: make a decision, act on a goal, or discover or reveal "
            "something."
        )
    sections.append("""SCENE CONSISTENCY:
- Respect each character's recorded location and participation state.
- Do not place anyone somewhere the scene state contradicts unless this turn
  shows them arriving.
- Do not move another character unless the scene explicitly establishes that
  movement.
- A character marked silent should not speak unless the user calls on them.""")
    if decisions:
        sections.append(decisions)
    if example:
        context = f"Context: {example['context']}\n" if example.get("context") else ""
        sections.append(
            "STYLE EXAMPLE (one sample turn showing the voice, pace and mix of "
            "narration and speech to aim for; do not copy its events, details or "
            f"wording):\n{context}{example['text']}"
        )
    who_speaks = voicing or speaker
    if already_said and (speaker != NARRATOR_NAME or voicing):
        lines = _bullets(f"{who}: {line}" for who, line in already_said)
        sections.append(
            f"ALREADY SAID SINCE {user_name.upper()}'S LAST MESSAGE:\n{lines}\n"
            f"{who_speaks} has {who_speaks}'s own reaction. Answer what was just said or "
            "move things on, in your own words. Do not repeat, reword or echo these "
            "lines, and do not open the same way they do."
        )
    if overused:
        sections.append(
            f"OVERUSED LATELY: {', '.join(overused)}. These keep coming back in recent turns. "
            "Leave them out this turn, even a pet name or catchphrase your card gives you, and "
            "don't borrow another character's: find something new to say, notice or do."
        )
    rejected = []
    if avoid:
        rejected.append(
            "It repeated lines already said:\n" + _bullets(f'"{line}"' for line in avoid)
            + f"\nUse new words that only {who_speaks} would say."
        )
    if took_control:
        rejected.append(
            f"It decided how {user_name} reacts or feels:\n"
            + _bullets(f'"{line}"' for line in took_control)
            + f"\nOnly {user_name}'s player decides that. Show what {who_speaks} does and "
            f"says, and leave {user_name}'s reaction open."
        )
    if leaked:
        unaware = sorted({person for _, people in leaked for person in people})
        rejected.append(
            f"It gave away something private, out loud, in front of {_names(unaware)}, "
            "who don't know it:\n" + _bullets(f'"{line}"' for line, _ in leaked)
            + f"\n{who_speaks} keeps that to themselves here: don't name it or hint at it "
            "in what is said. Say something else that fits the moment."
        )
    if narrated:
        rejected.append(
            "Its narration stated something private that the reader isn't meant to know yet:\n"
            + _bullets(f'"{line}"' for line in narrated)
            + "\nLeave it out of the narration. Show at most an outward sign anyone could notice, "
            "such as a wince, without explaining it."
        )
    reach = [(line, pair) for line, pair, kind in mixed or () if kind == "reach"]
    absent = [(line, name, kind) for line, name, kind in mixed or () if kind in ("side", "away")]
    mixed = [item for item in mixed or () if item[2] not in ("side", "away", "reach")]
    if reach:
        # In a car, touching only within a row (Eric, Dec 10; car_seats.py).
        rejected.append(
            "In the car, it had people in different rows touch:\n"
            + _bullets(f'"{line}" ({pair} aren\'t in the same row)' for line, pair in reach)
            + "\nOnly people in the same row can touch (see IN THE CAR). Across rows: words, looks, "
            "the rear-view mirror. Write something else that fits the moment."
        )
    if absent:
        # Error 77 (Eric, Dec 10): absence_guard.py.
        lines = []
        for line, name, kind in absent:
            why = (f"{name} isn't part of this scene" if kind == "side"
                   else f"{name} isn't here")
            lines.append(f'"{line}" ({why})')
        rejected.append(
            "It treated someone who isn't here as present:\n" + _bullets(lines)
            + f"\nKeep to the people in this place. Don't bring up supporting cast who aren't part of the "
            "scene; anyone else who isn't here can be talked about, but not shown here, heard here or said "
            "to be nearby. Write something else that fits the moment."
        )
    if mixed:
        lines = []
        for line, owner, kind in mixed:
            why = (f"that is {owner}'s, not {who_speaks}'s" if kind == "own"
                   else f"only {owner} knows that; {who_speaks} doesn't")
            lines.append(f'"{line}" ({why})')
        rejected.append(
            "It mixed up whose fact is whose:\n" + _bullets(lines)
            + f"\nKeep to {who_speaks}'s own life and to what {who_speaks} could see or has been "
            "told. Leave it out and write something else that fits the moment."
        )
    if rejected:
        sections.append("YOUR LAST DRAFT WAS REJECTED. " + "\n".join(rejected))
    if intimate:
        # Last before the instruction, where a small model weighs it most:
        # as one style bullet it lost to everything else (Dec 7, dec7j).
        sections.append(intimate)
    if voicing:
        voice = (
            f" Speak for {voicing} only: a short narration beat in *asterisks* and "
            f"{voicing}'s answer in quotation marks, tagged with {voicing}'s name. "
            f"Don't describe {user_name}'s reactions or feelings."
        )
    elif speaker == NARRATOR_NAME:
        voice = ""
    else:
        voice = (
            f" Narration stays in the third person (\"{speaker} ...\", never \"I\"), "
            f"inside *asterisks*. Don't describe {user_name}'s reactions or feelings."
        )
    if choice:
        # Last, so the pick isn't lost under the scene's drama (live, dec10k:
        # Maddie, handed the dessert menu, only argued with Bonnie).
        voice += f" This turn, {speaker} names the actual pick (see CHOICE), even in passing."
    sections.append(f"Write {speaker}'s next turn.{voice}\n\n{build_length_block(profile)}")
    return "\n\n".join(sections)
