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

Your asterisks are your own narration, not the Narrator's. The **Narrator** is a separate voice outside the cast. It writes transitions and world events when narration is on (`/narrator`). It also speaks for the story's side characters (its `supporting_cast`, such as a coach or a teammate) whenever you or a character talk to one of them, even with narration off. Talk to someone nobody has named ("*Eric asks one of the defenders*") and the Narrator brings in a one-off **walk-on** from the story's `walk_ons` roles, gives them a name, and answers for them. They stay the same person if you talk to them again. The main characters never speak for side characters. You can also narrate what a side character does or says yourself, and it happens.

| Command | What it does |
|---|---|
| `/continue [place]` | Let the characters carry on without you. With a place (`/continue bookshop`), run an off-screen scene there; if nobody is with your character, it moves off-screen automatically |
| `/retry` | Regenerate the latest AI replies, keeping your message |
| `/undo` | Permanently delete your last turn and every reply to it |
| `/scene` | Show where each character is and whether they can speak |
| `/decisions` | Show open decisions and where each character stands (behind the scenes; in play, positions show only in what characters say and do) |
| `/relationships [name]` | Show how each character currently feels about everyone, and why (behind the scenes) |
| `/memories [name]` | Show what the story remembers and who knows each thing, or what one person knows (behind the scenes) |
| `/think [on\|off]` | Toggle the model's thinking (slower, more considered replies) |
| `/length auto\|low\|medium\|high` | Force a reply length, or let the router choose (`/brief`, `/long`, `/auto`) |
| `/narrator [on\|off]` | Turn the narrator's narration beats on or off for this conversation (it still answers for side characters you talk to) |
| `/stories`, `/story <id\|title>` | List stories, or switch to one (resumes its latest conversation) |
| `/reload` | Re-read the story packs after editing them, and sort any notes waiting in a card's `"inbox"` (you approve each one) |
| `/add <name>: <note>` | Add something to a character card. The model files it into the right field; you accept, edit or reject it |
| `/evolve [name]` | Suggest how characters have changed in this playthrough, each with a reason; you accept, edit or reject each one. Accepted changes apply to this playthrough only |
| `/milestones [on\|off]` | Offer `/evolve` at time skips and chapter ends (on by default) |
| `/card <name>` | Show a character as they are in this playthrough, and what has changed |
| `/bake <name> [playthrough]` | Fold a card's change list into its written fields; with `playthrough`, this playthrough's changes too, so every playthrough starts from that version. Keeps a `.bak` copy |
| `/threads` | List saved conversations |
| `/new [name]` | Start a new conversation in this story (`/reset` does the same; old ones are kept) |
| `/load <id>` | Switch to a saved conversation |
| `/fork [turn]` | Copy this conversation, optionally only up to a turn, and switch to the copy |
| `/debug` | Show why the router picks each speaker, each decision check, each relationship change, each new memory, and each fix to a reply (repeated lines, your character's reactions, formatting) |
| `/help`, `/quit` | |

Prefix a message, `/continue` or `/retry` with `!think` to think for that turn only. Pressing Ctrl+C while characters are replying cancels the turn without saving any of it.

## How it fits together

| File | Role |
|---|---|
| `main.py` | Terminal front end: reads commands and prints engine events |
| `conversation.py` | The engine: runs each batch (routing, generation, checks), off-screen scenes, undo, retry and fork. Reports events and never prints, so a web UI can replace `main.py` |
| `prompts.py` | All prompt text for characters and the narrator |
| `length_profiles.py` | Response-length tiers: how long a turn may be for each intensity and focus |
| `reply_cleanup.py` | Splits messages into narration and speech, trims replies to their length tier, and fixes formatting slips: narration written as speech, lines given to other characters, dangling speech tags, and narration that decides the user character's reactions |
| `echo_guard.py` | Catches a reply that repeats lines already said, so it can be regenerated or cut |
| `text_utils.py` | Small shared helpers: sentences, key words, rendering messages for prompts, reading model JSON, and time skips in your narration |
| `turn_router.py` | Picks the next speaker and rates each moment's intensity and focus |
| `agency.py` | Character agency: spots proposals in your messages, works out each character's position, and handles persuasion |
| `relationships.py` | Relationship state: labels what happened between people after each batch and updates how each character feels about the others |
| `memory.py` | Memory: when a scene ends, writes down what happened and who knows it; gives each character the memories they know, so secrets don't leak |
| `walk_ons.py` | One-off people the narrator speaks for: picks a role and name when someone talks to a person nobody has named, and hands out the story's plot hooks |
| `context_budget.py` | Fits the recent conversation into each prompt's token budget, so long stories don't overflow the model's context |
| `scene_manager.py` | Extracts character locations and participation from each message |
| `story_pack.py` | Loads and checks story packs from `stories/` |
| `card_edits.py` | Character card edits: applies each card's `changes` (keeping only current ones), sorts its `inbox`, drafts `/add` and `/evolve` proposals, and `/bake` |
| `character_arcs.py` | How each character develops in one playthrough: `/evolve`'s accepted changes, applied on top of the card |
| `storage.py` | SQLite tables for stories, characters, conversations, messages, memories and who knows them, and each playthrough's character changes |
| `llm_client.py` | Ollama calls and token budgets |
| `stories/` | Story packs: characters, plot, style and example turns |
| `tools/live/` | Live checks that play short scenes against the real model (see its README) |

[STORY_PACKS.md](STORY_PACKS.md) explains how to write a story pack and tune its writing style. [SCENE_TRACKING.md](SCENE_TRACKING.md) covers scene tracking, routing and length profiles in detail.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover tests
```

These run offline with the model calls faked. Scripts that check behaviour against the real model are in [tools/live/](tools/live/README.md) and need Ollama running: scene extraction, relationships, the supporting cast, walk-ons and memory. (`tests/live_agency_battery.py`, for proposals and persuasion, is still missing; see ROADMAP Housekeeping.)
