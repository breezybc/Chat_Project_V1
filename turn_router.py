"""LLM-based speaker selection, constrained by scene eligibility."""

import json

from llm_client import generate_router_response
from story_pack import FOCUS_LEVELS, INTENSITY_LEVELS, NARRATOR_NAME


END_INTERACTION = "END"
DEFAULT_INTENSITY = "low"
DEFAULT_FOCUS = "mixed"
# An invalid pick gets one corrected retry before the batch ends.
ROUTING_ATTEMPTS = 2


def _normalise_intensity(value):
    value = str(value or "").strip().lower()
    return value if value in INTENSITY_LEVELS else DEFAULT_INTENSITY


def _normalise_focus(value):
    value = str(value or "").strip().lower()
    return value if value in FOCUS_LEVELS else DEFAULT_FOCUS


class TurnRouter:
    def __init__(self, characters):
        self.character_names = [character.name for character in characters]
        self.goals = {
            character.name: list(getattr(character, "goals", []) or [])
            for character in characters
        }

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
    ):
        """Return the next speaker (a character, the Narrator, or END) plus
        two ratings used to size replies: intensity (low/medium/high) and
        focus (dialogue/action/mixed).

        `eligible_names` are normally in the active scene. `addressable_names`
        may also include characters outside the scene or marked silent; they
        may speak only when the latest user message directly calls on them,
        and only once per user message (`responded_to_latest` lists who has
        already replied to it, including in earlier /continue batches).

        If the model picks someone who can't speak, it's told why and asked
        once more without them, so one bad pick doesn't end the batch.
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

        if not eligible and not addressable_only:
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
        context = dict(
            user_character_name=user_character_name,
            scene_state=scene_state,
            user_present=user_present,
            quiet_messages=quiet_messages,
            stalled=stalled,
            decision_note=decision_note,
        )

        rejection = None
        for _ in range(ROUTING_ATTEMPTS):
            system_prompt = self._system_prompt(eligible, addressable_only, narrator, **context)
            prompt = user_prompt
            if rejection:
                prompt += (
                    f"\nYOUR PREVIOUS CHOICE WAS REJECTED: {rejection}\n"
                    "Choose again from the lists above, or END.\n"
                )
            result, rejected_name = self._ask(
                system_prompt, prompt, user_character_name,
                eligible, addressable_only, narrator,
            )
            if rejected_name is None:
                return result
            rejection = result["reason"]
            if rejected_name in addressable_only:
                addressable_only = [name for name in addressable_only if name != rejected_name]
            if not eligible and not addressable_only:
                break
        return result

    def _ask(self, system_prompt, user_prompt, user_character_name,
             eligible, addressable_only, narrator):
        """One routing call. Returns (result, rejected_name); rejected_name is
        set when the pick was invalid and worth one retry."""
        raw_response = generate_router_response(system_prompt, user_prompt)
        try:
            decision = json.loads(raw_response)
            if not isinstance(decision, dict):
                raise TypeError("Router output is not a JSON object.")
        except (json.JSONDecodeError, TypeError):
            return self._result(
                END_INTERACTION, "The router returned invalid JSON. Ending this batch safely."
            ), None

        next_speaker = decision.get("next_speaker")
        reason = str(decision.get("reason", "No reason supplied."))
        intensity = _normalise_intensity(decision.get("intensity"))
        focus = _normalise_focus(decision.get("focus"))
        candidate_names = eligible + addressable_only + ([NARRATOR_NAME] if narrator else [])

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
                       decision_note=""):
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

        if not user_present:
            sections.append(f"""OFF-SCREEN SCENE:
- {user_character_name} is not present. Choose characters who have their own
  reasons to act here, and choose END when nobody does.""")

        sections.append(f"""DECISION PRIORITY:
1. Follow explicit user instructions about who should speak or remain silent.
2. Honour direct questions or direct address in the latest user message.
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
{{"next_speaker": "name or END", "directly_addressed": true or false, "intensity": "low|medium|high", "focus": "dialogue|action|mixed", "reason": "brief explanation"}}
Use an exact name from the candidate lists, or END.
Set "directly_addressed" to true only if the latest user message speaks
directly to the chosen character or explicitly instructs them to respond.""")

        return "\n\n".join(sections)

    @staticmethod
    def _result(speaker, reason, intensity=DEFAULT_INTENSITY, focus=DEFAULT_FOCUS):
        return {"next_speaker": speaker, "reason": reason, "intensity": intensity, "focus": focus}
