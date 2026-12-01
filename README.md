# Story Engine

A terminal storytelling app where you play one character and a local model voices the others. It tracks where every character is, chooses who speaks next, sizes replies to how important the moment is, and saves everything to SQLite. See [ROADMAP.md](ROADMAP.md) for where it's heading.

## Setup

1. Install [Ollama](https://ollama.com) and pull the model: `ollama pull qwen3.5:9b`
2. Create a virtual environment and install the dependencies:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```
3. Run it:
   ```powershell
   .\.venv\Scripts\python.exe main.py
   ```

Conversations are saved in `data/stories.db`, which is git-ignored, and the most recent one resumes on startup. To use a different database file, set `STORY_ENGINE_DB`.

## Playing

Text inside `*asterisks*` is your narration; everything else is your character speaking. Up to three characters respond per turn.

| Command | What it does |
|---|---|
| `/continue` | Let the characters carry on without you saying anything |
| `/retry` | Regenerate the latest AI replies, keeping your message |
| `/undo` | Permanently delete your last turn and every reply to it |
| `/scene` | Show where each character is and whether they can speak |
| `/think [on\|off]` | Toggle the model's thinking (slower, more considered replies) |
| `/length auto\|low\|medium\|high` | Force a reply length, or let the router choose (`/brief`, `/long`, `/auto`) |
| `/threads` | List saved conversations |
| `/new [name]` | Start a new conversation (`/reset` does the same; old ones are kept) |
| `/load <id>` | Switch to a saved conversation |
| `/fork [turn]` | Copy this conversation, optionally only up to a turn, and switch to the copy |
| `/debug` | Show why the router picks each speaker |
| `/help`, `/quit` | |

Prefix a message, `/continue` or `/retry` with `!think` to think for that turn only. Pressing Ctrl+C while characters are replying cancels the turn without saving any of it.

## How it fits together

| File | Role |
|---|---|
| `main.py` | Terminal front end: reads commands and prints engine events |
| `conversation.py` | The engine: routing, generation, length tiers, undo, retry and fork. Reports events and never prints, so a web UI can replace `main.py` |
| `turn_router.py` | Picks the next speaker and rates the scene's intensity |
| `scene_manager.py` | Extracts character locations and participation from each message |
| `storage.py` | SQLite tables for stories, characters, conversations and messages |
| `llm_client.py` | Ollama calls and token budgets |
| `character.py`, `characters/` | Character prompts and the starter cast |

[SCENE_TRACKING.md](SCENE_TRACKING.md) covers scene tracking, routing and length tiers in detail. Characters are loaded from `characters/` on every startup, so edits there take effect next time you run the app.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover tests
```

These run offline with the model calls faked. `tests/live_scene_battery.py` checks scene extraction against the real model; it needs Ollama running.
