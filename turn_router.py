"""LLM-based speaker selection, constrained by scene eligibility."""

import json

from llm_client import generate_router_response


END_INTERACTION = "END"
INTENSITY_LEVELS = ("low", "medium", "high")
DEFAULT_INTENSITY = "low"


def _normalise_intensity(value):
    value = str(value or "").strip().lower()
    return value if value in INTENSITY_LEVELS else DEFAULT_INTENSITY


class TurnRouter:
    def __init__(self, characters):
        self.character_names = [character.name for character in characters]

    def decide_next_speaker(
        self,
        transcript,
        user_character_name,
        used_this_batch,
        eligible_names,
        addressable_names=None,
        latest_user_message="",
        scene_state="",
        responded_to_latest=None
    ):
        """Return one eligible speaker or END_INTERACTION, plus a scene
        intensity rating ("low", "medium" or "high") used to size replies.

        `eligible_names` are normally in the active scene. `addressable_names`
        may also include characters outside the scene or marked silent; they
        may speak only when the latest user message directly calls on them,
        and only once per user message (`responded_to_latest` lists who has
        already replied to it, including in earlier /continue batches).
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
        # router sees two disjoint lists.
        addressable_only = [
            name for name in addressable_names
            if name in self.character_names
            and name not in eligible_names
            and name not in used
            and name not in already_responded
        ]
        candidate_names = eligible + addressable_only

        if not candidate_names:
            return {
                "next_speaker": END_INTERACTION,
                "reason": "No characters are currently eligible to participate.",
                "intensity": DEFAULT_INTENSITY
            }

        system_prompt = f"""
You are the turn router for a fictional multi-character storytelling app.
Your ONLY task is to decide which AI character, if any, should speak next.
Do not write dialogue or narration.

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
- Never select anyone outside these two lists.
- Never select a character who already spoke in this response batch.

DECISION PRIORITY:
1. Follow explicit user instructions about who should speak or remain silent.
2. Honour direct questions or direct address in the latest user message.
3. Prefer characters physically present in the active scene.
4. Consider who is involved in the current exchange, personality, motivation,
   and whether another response would improve the scene.
5. Avoid repetitive reactions, redundant agreement, and forced group responses.
6. A character does not need to react to every statement, action, or event.
7. Choose END when nobody has a natural, meaningful reason to speak.
8. Never select {user_character_name}. If it is the user's turn to respond,
   choose END.

SCENE INTENSITY:
Also rate how much the current moment needs from the next speaker:
- "low": everyday talk, small talk, logistics, moving between places,
  routine reactions. MOST TURNS ARE LOW.
- "medium": a disagreement, important new information, or a decision
  being made.
- "high": a confrontation, a major revelation, an emotional turning point,
  or danger.
Default to "low" unless the latest messages clearly raise the stakes.

SCENE STATE:
{scene_state}

OUTPUT:
Return valid JSON only, with exactly these keys:
{{"next_speaker": "character name or END", "directly_addressed": true or false, "intensity": "low|medium|high", "reason": "brief explanation"}}
Use an exact character name from the candidate lists, or END.
Set "directly_addressed" to true only if the latest user message speaks
directly to the chosen character or explicitly instructs them to respond.
"""
        user_prompt = f"""
LATEST USER MESSAGE:
{latest_user_message}

CHARACTERS ALREADY SELECTED IN THIS RESPONSE BATCH:
{json.dumps(used_this_batch, ensure_ascii=False)}

CONVERSATION SO FAR:
{transcript}

Choose the next speaker, or END if the interaction should stop.
"""

        raw_response = generate_router_response(system_prompt, user_prompt)
        try:
            decision = json.loads(raw_response)
            if not isinstance(decision, dict):
                raise TypeError("Router output is not a JSON object.")
        except (json.JSONDecodeError, TypeError):
            return {
                "next_speaker": END_INTERACTION,
                "reason": "The router returned invalid JSON. Ending this batch safely.",
                "intensity": DEFAULT_INTENSITY
            }

        next_speaker = decision.get("next_speaker")
        reason = str(decision.get("reason", "No reason supplied."))
        intensity = _normalise_intensity(decision.get("intensity"))
        if next_speaker == END_INTERACTION:
            return {"next_speaker": END_INTERACTION, "reason": reason, "intensity": intensity}
        if next_speaker == user_character_name:
            return {
                "next_speaker": END_INTERACTION,
                "reason": f"It's {user_character_name}'s turn. {reason}",
                "intensity": intensity
            }
        if next_speaker not in candidate_names:
            return {
                "next_speaker": END_INTERACTION,
                "reason": (
                    f"The router selected {next_speaker!r}, who can't speak right now "
                    "(out of scene, already replied, or not a character). Ending safely."
                ),
                "intensity": intensity
            }

        # An out-of-scene/silent character is valid only when the user directly
        # called on them in the latest message. The LLM judges this from the
        # actual wording (rather than a brittle name-mention regex), but it
        # must say so explicitly; the prompt alone is not trusted.
        directly_addressed = decision.get("directly_addressed")
        if isinstance(directly_addressed, str):
            directly_addressed = directly_addressed.strip().lower() == "true"
        if next_speaker in addressable_only and directly_addressed is not True:
            return {
                "next_speaker": END_INTERACTION,
                "reason": (
                    f"The router chose {next_speaker}, who is outside the scene "
                    "or silent, without a direct call from the user. Ending safely."
                ),
                "intensity": intensity
            }

        return {"next_speaker": next_speaker, "reason": reason, "intensity": intensity}
