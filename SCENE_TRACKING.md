# Scene tracking and dynamic routing

## Responsibilities

- `scene_manager.py` tracks each character's `location` and `participation`.
- `turn_router.py` chooses the next speaker from the candidates supplied by the scene manager.
- `conversation.py` coordinates message generation, scene updates, routing, undo, and continuation.

The scene manager does not decide who speaks. The router does not edit locations.

## Character state

Each character has two independent properties:

- `location`: a concise room/place label, or `null` when not established.
- `participation`: `available`, `unavailable`, or `silent`.

`available` characters in the user's active location can be selected normally. A character in another location, or marked `silent`, can be selected only when the latest user message directly calls on them. `unavailable` characters cannot be selected until their state changes.

A character whose location has never been recorded (`null`) is treated as present in the user's scene, so the original group-chat behaviour holds until the story places them somewhere. To keep someone out of a scene, state where they are in narration (for example `*Taylor is at her apartment across town.*`).

## Scene updates

After each user or AI message, a constrained JSON extraction call checks for explicit location or participation changes. Only narration sets locations, either through a completed action ("Alex walks into the kitchen") or a plain statement of where someone is ("Taylor stayed at home today"), and this includes characters who are absent. Spoken dialogue never sets a location, even when it states or guesses one, and the extractor doesn't infer travel from plans or silence from a character simply not speaking. Invalid JSON produces no state change.

## Response length and thinking

The router also rates each batch's scene intensity (`low`, `medium`, `high`; it defaults to `low`). The rating from the first routing call fixes the tier for the whole batch. The tier (defined in `LENGTH_PROFILES` in `conversation.py`) sets:

- a length instruction at the end of the character prompt,
- the visible-token budget (`num_predict`),
- a hard trim of narration beats and dialogue sentences, which acts as a backstop when the model ignores the instruction,
- how many characters may respond in the batch (2 for `low`, 3 otherwise).

| Tier | Narration | Dialogue | Max speakers |
|---|---|---|---|
| low | 1 beat, 1 sentence | up to 2 sentences | 2 |
| medium | 2 beats, 1 sentence each | up to 3 sentences | 3 |
| high | 3 beats, 2 sentences each | up to 6 sentences | 3 |

Thinking is set manually and never chosen automatically. When thinking is on, `THINKING_TOKEN_ALLOWANCE` is added to the token budget so the reasoning doesn't consume the reply. A `HIGH` scene with thinking off prints a hint.

## Commands

- `/think [on|off]` toggles character thinking (persistent).
- `!think <message>` or `!think /continue` turns thinking on for that batch only.
- `/length auto|low|medium|high` forces a tier or returns to automatic rating. `/brief`, `/long`, and `/auto` are aliases.
- `/scene` prints the current scene state.
- `/continue` starts another batch of up to three AI responses.
- `/undo` removes the last user turn and restores the scene snapshot from before it.
- `/reset` clears both conversation history and scene state.

## Current limitations

- Scene extraction is LLM-based and can make mistakes. Check `/scene` when a character seems incorrectly placed.
- Location labels are plain text; the app does not yet model nested geography or automatic room aliases.
- The router uses the model to distinguish a direct call from a mere mention of an out-of-scene character. It is constrained by candidate lists but still needs real-model testing.
- Scene extraction adds an additional local model call after each message, so response latency will increase.
- Actual inference with the user's local Ollama instance has not been tested from this development environment.
