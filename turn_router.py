"""LLM-based speaker selection, constrained by scene eligibility."""

import json
import re

from llm_client import generate_router_response
from story_pack import FOCUS_LEVELS, INTENSITY_LEVELS, NARRATOR_NAME


END_INTERACTION = "END"
DEFAULT_INTENSITY = "low"
DEFAULT_FOCUS = "mixed"
# An invalid pick gets one corrected retry before the batch ends.
ROUTING_ATTEMPTS = 2

_FIELD = re.compile(r'"(\w+)"\s*:\s*("(?:[^"\\]|\\.)*"|true|false|null|-?\d+)')


def parse_decision(raw):
    """The router's JSON object, or None. A reply cut off by its token
    limit (usually inside a long "reason") still gives the fields that were
    complete, as long as "next_speaker" is one of them (ROADMAP error 15)."""
    try:
        decision = json.loads(raw)
        return decision if isinstance(decision, dict) else None
    except (json.JSONDecodeError, TypeError):
        pass
    decision = {}
    for key, value in _FIELD.findall(raw or ""):
        try:
            decision[key] = json.loads(value)
        except json.JSONDecodeError:
            continue
    return decision if "next_speaker" in decision else None


def _has_speech(message):
    """Whether a user message says something out loud: words outside its
    *narration*."""
    spoken = re.sub(r"\*[^*]*\*?", " ", message or "")
    return bool(re.search(r"[^\W\d_]", spoken))


def _normalise_intensity(value):
    value = str(value or "").strip().lower()
    return value if value in INTENSITY_LEVELS else DEFAULT_INTENSITY


def _normalise_focus(value):
    value = str(value or "").strip().lower()
    return value if value in FOCUS_LEVELS else DEFAULT_FOCUS


def _match_voice(value, voices):
    """The name of the supporting cast entry `value` refers to, or None."""
    label = str(value or "").strip().casefold()
    if not label or label in ("null", "none"):
        return None
    for person in voices:
        if label in (name.casefold() for name in [person["name"], *person.get("aliases", [])]):
            return person["name"]
    return None


def _called_voice(message, voices):
    """The supporting character a user message opens a line by speaking to
    ("Priya, is it always like this?", "Coach, do you want…"), or None."""
    return _called(message, [(name, person["name"]) for person in voices
                             for name in [person["name"], *person.get("aliases", [])]])


def _called(message, names):
    """Who a user message opens a line by speaking to. `names` are
    (name as written, who it means) pairs."""
    names = sorted(names, key=lambda pair: len(pair[0]), reverse=True)
    for line in (message or "").splitlines():
        line = line.strip().lstrip("\"“'")
        for name, person in names:
            if re.match(rf"(?:(?:hey|okay|ok|so)\b[,\s]*)?{re.escape(name)}\s*[,:!?]", line, re.IGNORECASE):
                return person
    return None


def _match_role(value, roles):
    """The walk-on role label `value` refers to, or None."""
    label = str(value or "").strip().casefold()
    if not label or label in ("null", "none"):
        return None
    for role in roles:
        if role["role"].casefold() == label:
            return role["role"]
    for role in roles:
        if label in role["role"].casefold() or role["role"].casefold() in label:
            return role["role"]
    return None


class TurnRouter:
    def __init__(self, characters):
        """`characters` are the AI characters' profiles (card dicts)."""
        self.character_names = [profile["name"] for profile in characters]
        self.goals = {profile["name"]: list(profile.get("goals") or []) for profile in characters}

    def _goals_section(self, names):
        lines = [
            f"- {name}: {'; '.join(self.goals[name])}"
            for name in names
            if self.goals.get(name)
        ]
        return "CHARACTER GOALS:\n" + "\n".join(lines) if lines else ""

    def decide_next_speaker(
        self,
        transcript,
        user_character_name,
        used_this_batch,
        eligible_names,
        addressable_names=None,
        latest_user_message="",
        scene_state="",
        responded_to_latest=None,
        narrator_available=False,
        user_present=True,
        quiet_messages=0,
        stalled=False,
        decision_note="",
        voices=None,
        walk_on_roles=None,
        walk_on_hint=None,
        carry_on=False,
    ):
        """Return the next speaker (a character, the Narrator, or END) plus
        two ratings used to size replies: intensity (low/medium/high) and
        focus (dialogue/action/mixed).

        `voices` are supporting cast entries the Narrator may speak for this
        time (named since the user's latest message). Choosing the Narrator
        with "voice" set to one of them returns "voice": that person's name;
        this works even when narration beats are off.

        `walk_on_hint` is a list of hint lines from role cues in the latest
        message. `walk_on_roles` are the story's walk-on roles: choosing the Narrator
        with "walk_on" set to one returns "walk_on" (the role) and
        "walk_on_name" (a name the message used, if any) so the narrator can
        bring in a one-off person someone spoke to.

        `eligible_names` are normally in the active scene. `addressable_names`
        may also include characters outside the scene or marked silent; they
        may speak only when the latest user message directly calls on them,
        and only once per user message (`responded_to_latest` lists who has
        already replied to it, including in earlier /continue batches).

        If the model picks someone who can't speak, it's told why and asked
        once more without them, so one bad pick doesn't end the batch.

        An END as the batch's first pick is also asked once more when the
        user is owed a reply: they said something nobody has answered yet,
        or (`carry_on`) they typed /continue to let the characters carry on.
        """
        addressable_names = addressable_names or eligible_names
        used = set(used_this_batch)
        already_responded = set(responded_to_latest or [])
        eligible = [
            name for name in eligible_names
            if name in self.character_names and name not in used
        ]
        # Characters who are NOT normal speakers (out of scene or silent) but
        # may still answer a direct call. Eligible names are excluded so the
        # router sees two disjoint lists. Off-screen, nobody can be called.
        addressable_only = [] if not user_present else [
            name for name in addressable_names
            if name in self.character_names
            and name not in eligible_names
            and name not in used
            and name not in already_responded
        ]
        narrator = narrator_available and NARRATOR_NAME not in used
        voices = [] if NARRATOR_NAME in used else list(voices or [])
        roles = [] if NARRATOR_NAME in used else list(walk_on_roles or [])

        if not eligible and not addressable_only and not voices and not roles:
            return self._result(
                END_INTERACTION, "No characters are currently eligible to participate."
            )

        user_prompt = f"""
LATEST USER MESSAGE:
{latest_user_message}

ALREADY SELECTED IN THIS RESPONSE BATCH:
{json.dumps(used_this_batch, ensure_ascii=False)}

CONVERSATION SO FAR:
{transcript}

Choose the next speaker, or END if the interaction should stop.
"""
        if carry_on and not used_this_batch:
            user_prompt += (
                f"\n{user_character_name} typed /continue: they want the characters to carry on "
                "from what just happened, even if their latest message has already been "
                "answered. Pick someone with a reason to act or speak now.\n"
            )
        context = dict(
            user_character_name=user_character_name,
            scene_state=scene_state,
            user_present=user_present,
            quiet_messages=quiet_messages,
            stalled=stalled,
            decision_note=decision_note,
        )

        # The user spoke to the people here and nobody has answered yet, or
        # typed /continue: an END now gives them nothing. Seen live: "That's
        # the first time all preseason you two haven't fought over the ball"
        # was ended as "no question, nobody addressed", and /continue after
        # Priya's answer as "Priya resolved it; a natural pause".
        spoken_to = user_present and not already_responded and _has_speech(latest_user_message)
        must_answer = not used_this_batch and bool(eligible) and (carry_on or spoken_to)
        # Speaking to a supporting character by name gets them, whoever the
        # model picks. Seen live: "Priya, what did Coach say…" answered by
        # Coach, and "Coach, do you want me to pull the GPS numbers?" ended as
        # "she is not an AI character". The call still rates intensity and focus.
        # The same for a main character: "Maddie, nice pass" was answered by
        # Bonnie first, and "Bonnie, the numbers have you three percent down"
        # by Maddie and Malik but never Bonnie.
        first_pick = user_present and not used_this_batch and not already_responded
        called = _called_voice(latest_user_message, voices) if first_pick else None
        called_main = None
        if first_pick and not called:
            called_main = _called(latest_user_message, [(n, n) for n in eligible + addressable_only])
        must_answer = must_answer and not (called or called_main)

        def answer(result):
            if called and result.get("voice") != called:
                result = {**self._result(NARRATOR_NAME, f"{called} was spoken to by name.",
                                         result["intensity"], result["focus"]), "voice": called}
            elif called_main and result["next_speaker"] != called_main:
                result = self._result(called_main, f"{called_main} was spoken to by name.",
                                      result["intensity"], result["focus"])
            return result
        rejection = None
        for _ in range(ROUTING_ATTEMPTS):
            system_prompt = self._system_prompt(
                eligible, addressable_only, narrator, voices=voices, roles=roles,
                hint=walk_on_hint if roles else None, **context
            )
            prompt = user_prompt
            if rejection:
                prompt += (
                    f"\nYOUR PREVIOUS CHOICE WAS REJECTED: {rejection}\n"
                    "Choose again from the lists above, or END.\n"
                )
            result, rejected_name = self._ask(
                system_prompt, prompt, user_character_name,
                eligible, addressable_only, narrator, voices, roles,
            )
            if must_answer and rejected_name is None and result["next_speaker"] == END_INTERACTION:
                must_answer = False  # ask once; a second END stands
                if spoken_to:
                    rejection = (
                        f"{user_character_name} just said something to the people here and nobody "
                        "has answered yet. A remark, praise or news aimed at them (\"you two\", "
                        "\"both of you\", a name) calls for an answer even without a question. "
                        f"Choose who answers: {', '.join(eligible)}."
                    )
                else:
                    rejection = (
                        f"{user_character_name} asked the characters to carry on, so someone acts "
                        "or speaks now, from their own goals or what just happened. "
                        f"Choose who: {', '.join(eligible)}."
                    )
                continue
            if rejected_name is None or called or called_main:
                return answer(result)
            rejection = result["reason"]
            if rejected_name in addressable_only:
                addressable_only = [name for name in addressable_only if name != rejected_name]
            if not eligible and not addressable_only:
                break
        return answer(result)

    def _ask(self, system_prompt, user_prompt, user_character_name,
             eligible, addressable_only, narrator, voices=(), roles=()):
        """One routing call. Returns (result, rejected_name); rejected_name is
        set when the pick was invalid and worth one retry."""
        raw_response = generate_router_response(system_prompt, user_prompt)
        decision = parse_decision(raw_response)
        if decision is None:
            return self._result(
                END_INTERACTION, "The router returned invalid JSON. Ending this batch safely."
            ), None

        next_speaker = decision.get("next_speaker")
        reason = str(decision.get("reason", "No reason supplied."))
        intensity = _normalise_intensity(decision.get("intensity"))
        focus = _normalise_focus(decision.get("focus"))
        candidate_names = eligible + addressable_only + (
            [NARRATOR_NAME] if narrator or voices or roles else []
        )

        if next_speaker == NARRATOR_NAME and (voices or roles):
            voice = _match_voice(decision.get("voice"), voices)
            if voice:
                result = self._result(NARRATOR_NAME, reason, intensity, focus)
                result["voice"] = voice
                return result, None
            role = _match_role(decision.get("walk_on"), roles)
            if role:
                result = self._result(NARRATOR_NAME, reason, intensity, focus)
                result["walk_on"] = role
                result["walk_on_name"] = decision.get("walk_on_name")
                return result, None
            if not narrator:
                return self._result(
                    END_INTERACTION,
                    f'The router chose "{NARRATOR_NAME}" without a valid "voice"; plain '
                    "narration isn't available right now.",
                    intensity, focus,
                ), NARRATOR_NAME

        if next_speaker == END_INTERACTION:
            return self._result(END_INTERACTION, reason, intensity, focus), None
        if next_speaker == user_character_name:
            return self._result(
                END_INTERACTION, f"It's {user_character_name}'s turn. {reason}", intensity, focus
            ), None
        if next_speaker not in candidate_names:
            return self._result(
                END_INTERACTION,
                f"The router selected {next_speaker!r}, who can't speak right now "
                "(out of scene, already replied, or not a character). Ending safely.",
                intensity, focus,
            ), str(next_speaker)

        # An out-of-scene/silent character is valid only when the user directly
        # called on them in the latest message. The LLM judges this from the
        # actual wording (rather than a brittle name-mention regex), but it
        # must say so explicitly; the prompt alone is not trusted.
        directly_addressed = decision.get("directly_addressed")
        if isinstance(directly_addressed, str):
            directly_addressed = directly_addressed.strip().lower() == "true"
        if next_speaker in addressable_only and directly_addressed is not True:
            return self._result(
                END_INTERACTION,
                f"The router chose {next_speaker}, who is outside the scene or "
                "silent, without a direct call from the user. Ending safely.",
                intensity, focus,
            ), next_speaker

        return self._result(next_speaker, reason, intensity, focus), None

    def _system_prompt(self, eligible, addressable_only, narrator, *, user_character_name,
                       scene_state, user_present, quiet_messages, stalled,
                       decision_note="", voices=(), roles=(), hint=None):
        sections = [f"""You are the turn router for a fictional multi-character storytelling app.
Your ONLY task is to decide who, if anyone, speaks next. Do not write dialogue
or narration.

Available AI characters: {', '.join(self.character_names)}
User-controlled character: {user_character_name}

ROUTING CONSTRAINTS:
- Normal eligible speakers: {json.dumps(eligible, ensure_ascii=False)}
- Direct-address-only speakers (outside the scene or marked silent):
  {json.dumps(addressable_only, ensure_ascii=False)}
- A direct-address-only speaker may be selected ONLY if the latest user
  message speaks directly to that character or explicitly instructs them to
  respond. Merely mentioning them, or talking about them to someone else,
  does NOT count.
- Never select anyone outside these lists.
- Never select anyone who already spoke in this response batch."""]

        if narrator:
            sections.append(f"""NARRATOR:
- You may select "{NARRATOR_NAME}" for a scene transition, time passing, a change
  in the surroundings, or an event in the wider world that no character would
  naturally describe. Never select "{NARRATOR_NAME}" for ordinary conversation.""")

        if voices:
            people = "\n".join(
                f"- {person['name']}"
                + (f" (also {', '.join(person['aliases'])})" if person.get("aliases") else "")
                + (f", the {person['role']} who spoke earlier" if person.get("role") else "")
                + (f": {person['description']}" if person.get("description") else "")
                for person in voices
            )
            sections.append(f"""SUPPORTING CAST WHO MAY ANSWER (side characters named just now or who spoke
recently; they are not AI characters, and the narrator speaks for them):
{people}
- If the latest message speaks directly to one of them (by name, or as "the
  defender from earlier" and so on), asks them something, or tells someone
  to ask them, select "{NARRATOR_NAME}" and set "voice" to that person's
  name, so they answer. Do this before other speakers.
- If a character in this batch asked them something directly, you may do
  the same.
- Merely mentioning or talking about them ("Coach will kill us") is NOT a
  reason. Don't use "voice" for anyone else.""")

        if roles:
            role_lines = "\n".join(
                f"- {role['role']}" + (f": {role['description']}" if role.get("description") else "")
                for role in roles
            )
            hint_line = "".join(f"\n- HINT: {line}." for line in hint or [])
            sections.append(f"""WALK-ONS (one-off people the narrator can speak for):
{role_lines}
- Anyone in the story world CAN answer, even if they are not an AI
  character: the narrator speaks for them. So when the latest message (or a
  character in this batch) speaks directly to someone who is NOT an AI
  character and not in any list above ("one of the freshmen", "*Eric asks a
  defender*", "hey, you with the camera"), select "{NARRATOR_NAME}" and set
  "walk_on" to the closest role above. If the message gives that person a
  name, put it in "walk_on_name". Do this before other speakers.
- Example: "*Eric sits next to one of the defenders.* How long have you
  played here?" -> {{"next_speaker": "{NARRATOR_NAME}", "walk_on": "<closest role>", "walk_on_name": null, ...}}
- Only when someone is actually spoken to and should answer; not for crowds
  in the background, and never for anyone already listed.{hint_line}""")

        if not user_present:
            sections.append(f"""OFF-SCREEN SCENE:
- {user_character_name} is not present. Choose characters who have their own
  reasons to act here, and choose END when nobody does.""")

        sections.append(f"""DECISION PRIORITY:
1. Follow explicit user instructions about who should speak or remain silent.
2. Honour direct questions or direct address in the latest user message.
   Speaking to the people here ("you two", "both of you", a name), even with
   praise, news or a remark and no question, calls for someone to answer.
3. Prefer characters physically present in the active scene.
4. Characters drive the story from their own goals, not only by reacting.
   Prefer someone with a reason to act or a stake in what is happening.
5. Avoid repetitive reactions, redundant agreement, and forced group responses.
6. A character does not need to react to every statement, action, or event.
7. Choose END when nobody has a natural, meaningful reason to speak.
8. Never select {user_character_name}. If it is the user's turn to respond,
   choose END.""")

        goals = self._goals_section(eligible)
        if goals:
            sections.append(goals)

        if decision_note:
            sections.append(decision_note)

        if stalled:
            sections.append(f"""MOMENTUM:
- The story has been quiet for {quiet_messages} messages. Prefer a character
  whose goals give them a reason to act now{f', or "{NARRATOR_NAME}" to bring in an event' if narrator else ''}.""")

        sections.append("""RATINGS:
Rate how much the current moment needs from the next speaker ("intensity"):
- "low": everyday talk, small talk, logistics, moving between places,
  routine reactions. MOST TURNS ARE LOW.
- "medium": a disagreement, important new information, or a decision.
- "high": a confrontation, a major revelation, an emotional turning point,
  or danger.
Default to "low" unless the latest messages clearly raise the stakes.

Rate what kind of moment it is ("focus"):
- "dialogue": mainly people talking.
- "action": mainly physical: movement, fights, chases, accidents, handling
  objects, physical contact.
- "mixed": both.""")

        sections.append(f"""SCENE STATE:
{scene_state}

OUTPUT:
Return valid JSON only, with exactly these keys:
{{"next_speaker": "name or END", "directly_addressed": true or false, "intensity": "low|medium|high", "focus": "dialogue|action|mixed", "reason": "one short sentence, at most 20 words"{', "voice": "supporting character name or null"' if voices else ''}{', "walk_on": "role or null", "walk_on_name": "name from the message or null"' if roles else ''}}}
Use an exact name from the candidate lists, or END.
Set "directly_addressed" to true only if the latest user message speaks
directly to the chosen character or explicitly instructs them to respond.""")

        return "\n\n".join(sections)

    @staticmethod
    def _result(speaker, reason, intensity=DEFAULT_INTENSITY, focus=DEFAULT_FOCUS):
        return {"next_speaker": speaker, "reason": reason, "intensity": intensity, "focus": focus}
