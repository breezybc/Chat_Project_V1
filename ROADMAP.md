# Roadmap

Goal: a multi-character storytelling engine in an easy-to-read, plot-heavy style similar to Harry Potter. Narration carries the important scenes; everyday scenes use light dialogue and move fast. Everything runs locally on Ollama (`qwen3.5:9b`). A web UI or app is the eventual front end.

## Settled decisions

| Area | Decision |
|---|---|
| Narration voice | Third person, present tense ("*Alex grins and slides into the booth.*") |
| User input | Text inside `*asterisks*` is the user's narration and is canon. Text outside asterisks is the user character's speech; the user character is a main character whose words shape the story. |
| Narrator | Optional. Used for transitions and time skips, not as the main plot driver. |
| Plot | Characters may advance the plot and make decisions from their own motives. The user guides but doesn't have to drive. |
| Responses per batch | Up to 3. `/continue` runs another batch when the user has nothing to add. |
| Undo | Permanently deletes the last turn, its scene snapshots and any memory built from it. No redo. |
| Other history tools | `/retry` regenerates the last batch. `/fork` copies a conversation into a new, independent one. No branching tree. |
| Style examples | Original passages written in the target style. No copyrighted excerpts (the repo is public). |
| Storage | SQLite (`data/stories.db`, git-ignored) with plain SQL, so a later move to PostgreSQL stays easy. |

## Status

Phases 0, 1 and 2 are built. Next: tune the writing style in the story packs (see [STORY_PACKS.md](STORY_PACKS.md)), then Phase 3.

## Phase 0: Groundwork
- `tests/`: offline unit tests (`python -m unittest discover tests`) and a live scene-extraction test set (`tests/live_scene_battery.py`, needs Ollama).
- `.gitignore` and `requirements.txt`.

## Phase 1: Persistence and a separate engine
- SQLite tables for stories, characters, threads (one playthrough each) and messages (each storing its scene snapshot).
- Every user turn is saved in a single transaction, so a crash or Ctrl+C never leaves half a turn saved.
- `/undo` (permanent), `/retry`, `/fork [turn]`, `/threads`, `/new`, `/load`. The latest thread resumes on startup.
- The engine reports events (messages, scene status, notices) instead of printing, so `main.py` is just one front end and a web UI can sit on the same engine.
- Thinking and length settings are saved per thread.

## Phase 2: Story packs, motives and style
- **Scene focus for `/continue`.** Run a batch at a location other than the user's, so characters can move the story forward while the user character is elsewhere. Prompts must say the user character isn't present.
- **Story packs** (`stories/<name>/`): `story.json` (premise, plot outline with fixed facts, narration voice), character files, `style.md`, and example passages for everyday, action and high-stakes scenes. A pack is imported into the database.
- **Characters with motives**: goals, secrets and what they know. Characters can make plot decisions and propose plans for the group, but can't decide the user character's actions. They can't resolve a major plot thread in one turn, or contradict the outline's fixed facts.
- **The user character's weight**: characters must respond to what the user character says. Their stated decisions shape the plot; other characters can push back but not ignore them.
- **Momentum**: the router tracks turns since the last plot development and, when a scene stalls, prefers a character with a motive to act.
- **Focus rating**: the router rates each moment as dialogue, action or mixed, alongside intensity. Each combination gets a length profile: high-stakes action is narration-heavy with little speech.
- **Physical-contact rule**: characters describe what they attempt, never the user character's reaction or the outcome for them.
- **Optional Narrator** for transitions and time skips.
- Narration switches to third person, present tense, set per story.

## Phase 3: Memory and context
- Every 20 new messages, one JSON call summarizes that block into events (importance 1–5), facts, open threads, and `known_by` (who witnessed each event).
- Prompts carry the premise, the memory digest (everything rated 4–5, open threads, and entries involving the current speaker, within a token budget), the scene state, and only the last 8–10 messages word for word. The router gets less.
- Decisions by the user character and by other characters are stored as facts, to prevent plot drift.
- Each memory entry records which messages it came from. Undo deletes the memory built from deleted messages, and the block is summarized again once it fills back up.
- Old memories are merged into a running "story so far" without deleting the originals: they're marked as replaced, so undoing past a merge brings them back.
