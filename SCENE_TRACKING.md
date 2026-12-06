# Scene tracking and dynamic routing

## Responsibilities

- `scene_manager.py` tracks each character's `location` and `participation`.
- `turn_router.py` chooses the next speaker from the candidates supplied by the scene manager.
- `conversation.py` coordinates message generation, scene updates, routing, undo, retry, and continuation.
- `storage.py` saves every message together with the scene state after it, so reloading or undoing restores the scene exactly.

The scene manager does not decide who speaks. The router does not edit locations.

## Character state

Each character has two independent properties:

- `location`: a concise room/place label, or `null` when not established.
- `participation`: `available`, `unavailable`, or `silent`.

`available` characters in the user's active location can be selected normally. A character in another location, or marked `silent`, can be selected only when the latest user message directly calls on them. `unavailable` characters cannot be selected until their state changes.

A character whose location has never been recorded (`null`) is treated as present in the user's scene, so the original group-chat behaviour holds until the story places them somewhere. To keep someone out of a scene, state where they are in narration (for example `*Taylor is at her apartment across town.*`).

## Off-screen scenes

`/continue <place>` runs a batch at a recorded location where the user character isn't present. Only available characters recorded at that place can speak (characters with no location don't count), nobody can be called by direct address, and the router and characters are told the user character isn't there. A plain `/continue` moves off-screen automatically when nobody can speak where the user is, choosing the place where a character spoke most recently. Each message records its scene location (`focus_location`), so `/retry` reruns an off-screen batch in the same place.

## Scene updates

After each user or AI message, a constrained JSON extraction call checks for explicit location or participation changes. Only narration sets locations, either through a completed action ("Alex walks into the kitchen") or a plain statement of where someone is ("Taylor stayed at home today"), and this includes characters who are absent. Spoken dialogue never sets a location, even when it states or guesses one, and the extractor doesn't infer travel from plans or silence from a character simply not speaking. Invalid JSON produces no state change.

## Response length and thinking

The router rates each moment twice: **intensity** (`low`, `medium`, `high`; it defaults to `low`) and **focus** (`dialogue`, `action`, `mixed`). The ratings from the first routing call are fixed for the whole batch. Together they pick a length profile (`LENGTH_PROFILES` and `ACTION_PROFILES` in `conversation.py`) that sets:

- a length instruction at the end of the turn prompt,
- the visible-token budget (`num_predict`),
- a hard trim of narration beats and dialogue sentences, which acts as a backstop when the model ignores the instruction,
- how many characters may respond in the batch (2 for `low`, 3 otherwise),
- which style example from the story pack the character sees.

| Tier | Dialogue or mixed moment | Action moment |
|---|---|---|
| low | 1 beat of 1 sentence; up to 2 spoken sentences | 2 beats of 1 sentence; up to 1 spoken sentence |
| medium | 2 beats of 1 sentence; up to 3 spoken sentences | 3 beats of 2 sentences; up to 2 spoken sentences |
| high | 3 beats of 2 sentences; up to 6 spoken sentences | 4 beats of 3 sentences; up to 2 spoken sentences |

`/length` forces the intensity tier; the focus is always rated automatically.

## Narrator and momentum

When the narrator is on (set per story in `story.json`, or per conversation with `/narrator`), the router may pick "Narrator" for transitions, time passing, changes in the surroundings and events in the wider world, but never twice in a row. The narrator writes narration only, at least two beats, and never decides what the user character does.

After six low-intensity AI messages in a row (`MOMENTUM_THRESHOLD`), the router is told the story has gone quiet and to prefer a character with a reason to act, and that character is asked to move the story forward.

Thinking is set manually and never chosen automatically. When thinking is on, `THINKING_TOKEN_ALLOWANCE` is added to the token budget so the reasoning doesn't consume the reply. A `HIGH` scene with thinking off prints a hint.

Thinking and length settings are saved per conversation. All commands are listed in [README.md](README.md).

## Current limitations

- Scene extraction is LLM-based and can make mistakes. Check `/scene` when a character seems incorrectly placed. `tools/live/live_scene_battery.py` checks it against the local model.
- Location labels are plain text; the app does not yet model nested geography or automatic room aliases.
- The router uses the model to tell a direct call from a mere mention of an out-of-scene character, and must confirm it with `directly_addressed`.
- Characters see the whole transcript, including off-screen scenes they weren't in. Tracking who witnessed what is planned in [ROADMAP.md](ROADMAP.md), Phase 4.
- Scene extraction adds an extra local model call after each message, which adds latency.
