# Story Engine

A terminal storytelling app where you play one character and a local model voices the others. Characters act on their own goals, an optional narrator handles transitions, and replies are sized to the moment: brisk for everyday talk, narration-heavy for action and big events. Stories come from editable story packs, and everything is saved to SQLite. See [ROADMAP.md](ROADMAP.md) for where it's heading.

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

Text inside `*asterisks*` is your narration; everything else is your character speaking. Your narration is true for your own character's actions and for events in the world ("*the lights go out*"). Anything that decides for another character ("*we all head to the harbour*", "let's move to Edinburgh") is only a suggestion. Each character goes along, hesitates, pushes back or refuses, depending on their motives, how much they trust you, and how serious it is. You can try to talk them round. Everyday suggestions are simply accepted. Up to three characters respond per turn.

| Command | What it does |
|---|---|
| `/continue [place]` | Let the characters carry on without you. With a place (`/continue bookshop`), run an off-screen scene there; if nobody is with your character, it moves off-screen automatically |
| `/retry` | Regenerate the latest AI replies, keeping your message |
| `/undo` | Permanently delete your last turn and every reply to it |
| `/scene` | Show where each character is and whether they can speak |
| `/decisions` | Show open decisions and where each character stands (behind the scenes; in play, positions show only in what characters say and do) |
| `/think [on\|off]` | Toggle the model's thinking (slower, more considered replies) |
| `/length auto\|low\|medium\|high` | Force a reply length, or let the router choose (`/brief`, `/long`, `/auto`) |
| `/narrator [on\|off]` | Turn the narrator on or off for this conversation |
| `/stories`, `/story <id\|title>` | List stories, or switch to one (resumes its latest conversation) |
| `/reload` | Re-read the story packs after editing them |
| `/threads` | List saved conversations |
| `/new [name]` | Start a new conversation in this story (`/reset` does the same; old ones are kept) |
| `/load <id>` | Switch to a saved conversation |
| `/fork [turn]` | Copy this conversation, optionally only up to a turn, and switch to the copy |
| `/debug` | Show why the router picks each speaker, and each decision check |
| `/help`, `/quit` | |

Prefix a message, `/continue` or `/retry` with `!think` to think for that turn only. Pressing Ctrl+C while characters are replying cancels the turn without saving any of it.

## How it fits together

| File | Role |
|---|---|
| `main.py` | Terminal front end: reads commands and prints engine events |
| `conversation.py` | The engine: routing, generation, length profiles, off-screen scenes, undo, retry and fork. Reports events and never prints, so a web UI can replace `main.py` |
| `prompts.py` | All prompt text for characters and the narrator |
| `turn_router.py` | Picks the next speaker and rates each moment's intensity and focus |
| `agency.py` | Character agency: spots proposals in your messages, works out each character's position, and handles persuasion |
| `scene_manager.py` | Extracts character locations and participation from each message |
| `story_pack.py` | Loads and checks story packs from `stories/` |
| `storage.py` | SQLite tables for stories, characters, conversations and messages |
| `llm_client.py` | Ollama calls and token budgets |
| `stories/` | Story packs: characters, plot, style and example turns |

[STORY_PACKS.md](STORY_PACKS.md) explains how to write a story pack and tune its writing style. [SCENE_TRACKING.md](SCENE_TRACKING.md) covers scene tracking, routing and length profiles in detail.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover tests
```

These run offline with the model calls faked. Two scripts check behaviour against the real model and need Ollama running:
- `tests/live_scene_battery.py` checks scene extraction.
- `tests/live_agency_battery.py` checks proposal detection, character positions and persuasion.
