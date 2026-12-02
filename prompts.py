"""Prompt text for characters and the narrator.

The system prompt holds what stays fixed for a story (who the speaker is,
the rules, the style). The turn prompt holds what changes every turn (the
story so far, the scene, the style example and the length budget), and is
placed last so the model weighs it most.
"""

from story_pack import NARRATOR_NAME

NARRATION_EXAMPLES = {
    "present": "*{name} sets the mug down and leans back.*",
    "past": "*{name} set the mug down and leaned back.*",
}


def _bullets(items):
    return "\n".join(f"- {item}" for item in items)


def _story_section(story):
    settings = story["settings"]
    parts = [f"STORY: {story['title']}"]
    if story.get("premise"):
        parts.append(story["premise"])
    outline = settings["plot"]["outline"]
    if outline:
        parts.append("WHERE THE STORY STANDS:\n" + _bullets(outline))
    facts = settings["plot"]["fixed_facts"]
    if facts:
        parts.append(
            "FIXED FACTS (true in this story; never contradict them, even though "
            "the characters may not know them yet):\n" + _bullets(facts)
        )
    return "\n\n".join(parts)


def _person_lines(profile):
    lines = []
    if profile.get("pronouns"):
        lines.append(f"Pronouns: {profile['pronouns']}")
    if profile.get("description"):
        lines.append(f"Description: {profile['description']}")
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
        _story_section(story),
        f"YOUR CHARACTER: {name}\n{_person_lines(profile)}",
    ]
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
  mouth; leave their replies to them.""")
    sections.append(f"""VOICE AND FORMAT:
- Narration goes inside *asterisks*, in the third person and {tense} tense,
  for example: {narration_example}
- Never use "I", "me" or "my" in narration. Write {name}'s name or a pronoun.
- Spoken dialogue goes outside the asterisks, in quotation marks.
- Do not start with your name as a label. Do not repeat earlier lines.""")
    style = story["settings"].get("style")
    if style:
        sections.append("WRITING STYLE:\n" + style)
    return "\n\n".join(sections)


def build_narrator_system_prompt(user, story, cast):
    user_name = user["name"]
    tense, narration_example = _voice_section(story, "The rain")
    cast_lines = "\n".join(
        f"- {profile['name']}: {profile.get('description') or profile['personality']}"
        for profile in cast
    )
    sections = [
        "You are the narrator of a collaborative story. You are not a character.",
        _story_section(story),
        f"CHARACTERS:\n{cast_lines}",
        _user_section(user, story),
        f"""YOUR JOB:
- Narrate what no single character would: scene transitions, time passing,
  weather and surroundings, sounds, arrivals, and events in the wider world.
- You may move the story forward with events and discoveries, but you never
  make the characters' decisions for them, and never decide what {user_name}
  does, says, thinks or feels.
- Do not resolve a major mystery or conflict in a single turn.""",
        f"""VOICE AND FORMAT:
- Write narration only, inside *asterisks*, in the third person and {tense}
  tense, for example: {narration_example}
- No dialogue.""",
    ]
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
):
    sections = [
        f"THE STORY SO FAR:\n{transcript.strip() or '(The story is just beginning.)'}",
        f"CURRENT SCENE STATE:\n{scene_state}",
    ]
    if offscreen_location:
        sections.append(
            f"OFF-SCREEN SCENE: This scene takes place at {offscreen_location}. "
            f"{user_name} is not here. Do not address {user_name} or describe "
            f"{user_name} as present. The characters here act on their own goals."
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
    voice = "" if speaker == NARRATOR_NAME else (
        f" Narration stays in the third person (\"{speaker} ...\", never \"I\")."
    )
    sections.append(f"Write {speaker}'s next turn.{voice}\n\n{build_length_block(profile)}")
    return "\n\n".join(sections)
