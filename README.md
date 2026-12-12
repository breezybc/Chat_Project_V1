# Story Engine

A terminal storytelling app where you play one character and a local model voices the others. Characters act on their own goals, an optional narrator handles transitions, and replies are sized to the moment: brisk for everyday talk, narration-heavy for action and big events. Stories come from editable story packs, and everything is saved to SQLite. See [ROADMAP.md](ROADMAP.md) for where it's heading.

## Setup

1. Install [Ollama](https://ollama.com) and pull the model: `ollama pull qwen3.5:9b`
   - The app uses a 32k context (`NUM_CTX` in `engine/llm_client.py`). To keep that fast on an 8 GB GPU, set two Windows user environment variables, then quit Ollama from the tray and start it again:
     ```powershell
     [Environment]::SetEnvironmentVariable("OLLAMA_FLASH_ATTENTION", "1", "User")
     [Environment]::SetEnvironmentVariable("OLLAMA_KV_CACHE_TYPE", "q8_0", "User")
     ```
     Without them it still works, about 15% slower. See ROADMAP, "Hardware and context size".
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

### Web chat (Dec 11)

Double-click **`start_web.bat`** in the project folder. A console window opens with the server, and your browser opens the chat at `http://127.0.0.1:8765/`. Keep that window open while you play; close it to stop. Nothing extra to install, and the page is reachable from this computer only. (Without the .bat: `.\.venv\Scripts\python.exe web\server.py`, with `--port <n>` or `--no-browser`.)

- **The chat:** each speaker has a colored avatar and name; narration is in italics; "Maddie is replying…" shows who the engine picked while they write. Enter sends, Shift+Enter starts a new line, Up/Down recall what you sent. `*asterisks*` work as in the terminal.
- **Buttons:** **↻ retry** on the latest reply (`/retry`), **Continue** (`/continue`), **Undo** (`/undo`, asks first), **Think this turn** (like `!think`).
- **☰ Playthroughs:** every saved playthrough by story; click one to switch, or start a new one with an optional name.
- **⚙ Settings:** thinking, narrator, pov and reply length; this playthrough's turn, story day, place and last scene; buttons for Scene, Relationships, Moods & aims, Memories and Decisions.
- **Commands in the box:** `/continue [place]`, `/retry`, `/undo`, `/skip`, `/scene`, `/info`, `/decisions`, `/relationships`, `/memories`, `/state`, `/think`, `/length`, `/narrator`, `/pov`, `/new`, `/load`, `/help`.
- **Still in the terminal app** for now: card and character work (`/add`, `/card`, `/evolve`, `/bake`, `/reload`), save points, `/fork`, `/delete`, `/model` and `/debug`. Both apps use the same database, so you can switch between them, but don't run both at once.

**In the terminal (Dec 11):**
- **Up arrow** recalls earlier lines, kept between runs in `data/input_history.txt`. **Tab** completes commands, their words (`/card ed` → `/card edit`, `/think o` → `on`/`off`) and character names, in commands and in your own text. On Windows this needs `pyreadline3`, which `requirements.txt` installs; without it the app runs as before, with the console's own up-arrow history.
- **Colors:** each speaker's name has its own color, narration is dimmed italics, and the app's own `[notes]` are dimmed. `/color off` turns this off for the run. Colors are off by themselves when `NO_COLOR` is set or the output goes to a file.
- **Quieter turns:** the status line (turn, scene effort, thinking), "[The interaction has naturally concluded.]" and "[Response limit reached ...]" no longer print after each turn. `/info` shows the status; `/debug` prints all three as before.
- **A mistyped command** gets a suggestion: `/scnee` → "Did you mean /scene?", `/rel` → "/relationships or /reload?".

## Playing

Text inside `*asterisks*` is your narration; everything else is your character speaking. Your narration is true for your own character's actions and for events in the world ("*the lights go out*"). Anything that decides for another character ("*we all head to the harbour*", "let's move to Edinburgh") is only a suggestion. Each character goes along, hesitates, pushes back or refuses, depending on their motives, how much they trust you, and how serious it is. You can try to talk them round. Everyday suggestions are simply accepted. Up to three characters respond per turn.

Your asterisks are your own narration, not the Narrator's. The **Narrator** is a separate voice outside the cast. It writes transitions and world events when narration is on (`/narrator`). It also speaks for the story's side characters (its `supporting_cast`, such as a coach or a teammate) whenever you or a character talk to one of them, even with narration off. Talk to someone nobody has named ("*Eric asks one of the defenders*") and the Narrator brings in a one-off **walk-on** from the story's `walk_ons` roles, gives them a name, and answers for them. They stay the same person if you talk to them again. The main characters never speak for side characters. You can also narrate what a side character does or says yourself, and it happens.

**Who hears what.** Characters only know what they perceived. Normal talk reaches the people in your room. A whisper (`*I whisper to Bonnie*`) reaches only that person, and the rest of the room just sees it happen. To reach someone in another room, call out (`*I call out to Maddie*`, or `"Maddie?"`), and to reach someone farther away, text or phone them (`*I text Malik*`). A loud noise carries through the building. At home (a house or an apartment), an open door lets the next room overhear normal talk, so close the door or whisper to keep it private. Behind a closed door, only someone listening at it hears what's said: they stand outside, and they're caught if someone inside opens the door. The screen shows only what your character perceives (`/pov`). [PERCEPTION.md](docs/PERCEPTION.md) has the details.

In the app, `/help` shows the most used commands. `/help play`, `/help settings`, `/help inspect`, `/help characters` and `/help story` show one group, `/help all` the whole list below, and `/help /card` one command. Commands aren't case-sensitive, and names (`/card maddie`) aren't either.

### Playing a turn

| Command | What it does |
|---|---|
| *(any text)* | Your turn: speech, or `*narration*`, or both. Up to three characters reply |
| `/continue [place]` | Let the characters carry on without you. With a place (`/continue bookshop`), run an off-screen scene there. If nobody is with your character, it moves off-screen automatically |
| `/skip <when>[, <place>]` | Skip ahead in time: writes the scene header for you (`/skip night` is `*Later that night.*`; also `/skip next morning`, `/skip 3 days at the Rat`). Everyone is placed as with a header you write yourself |
| `/retry` | Regenerate the latest replies, keeping your message (and undoing anything derived from the old replies, including `/evolve` changes accepted after them) |
| `/undo` | Permanently delete your last turn, every reply to it, and everything that turn changed: scene, decisions, relationships, memories, moods and aims, and `/evolve` changes. There is no redo |
| `!think <message>` | Think for this one turn only. Also works before `/continue` and `/retry` |

Pressing Ctrl+C while characters are replying cancels the turn without saving any of it.

### Settings for this conversation

| Command | What it does |
|---|---|
| `/think [on\|off]` | Turn the model's thinking on or off: slower, more considered replies. With thinking on, the router also rereads the scene before each speaker after the first. With no argument, it toggles |
| `/length auto\|low\|medium\|high` | Force a reply length, or let the router choose. Shortcuts: `/brief` (low), `/long` (high), `/auto` |
| `/narrator [on\|off]` | Turn the narrator's narration beats on or off. It still answers for side characters you talk to |
| `/model [name]` | Show the models in use and those installed, or switch every model call to another installed Ollama model. It applies from the next message, for this run only (`STORY_MODEL` sets the starting one). The new model loads straight away (about 15–20 s). `/model intimate <name\|off>` picks the model for explicit turns only (`STORY_INTIMATE_MODEL`) |
| `/pov [on\|off]` | Show only what your character perceives (on, the default), or every message (off). A `/continue` at another place always shows everything, and so does `/debug` |
| `/milestones [on\|off]` | Offer a character review (`/evolve`) at time skips and chapter ends. On by default |
| `/meanwhile [on\|off]` | On `/continue`, when nobody with you has anything to say, let a character who is away from you act on their reasons in a "Meanwhile..." cut-away shown in full. At most twice a story day. On by default |
| `/color [on\|off]` | Colored speaker names, dimmed narration and notes. For this run; on by default in a terminal |
| `/debug` | Toggle a behind-the-scenes view: why each speaker was picked, how each message reached people, each decision check, relationship change and new memory, each fix to a reply, and the per-turn status, end-of-batch and response-limit lines |

### Looking behind the scenes
These show what's normally hidden. In play, all of it comes through only in what the characters say and do. `/memories` in particular shows secrets your character hasn't learned.

| Command | What it does |
|---|---|
| `/info` | The turn, story day, where you are, the last scene's effort (LOW / MEDIUM / HIGH) and thinking, and every setting (length, narrator, pov, meanwhile, milestones, debug, model). Since Dec 11 these no longer print after every turn; an off-screen scene still says where it is, and `/debug` still shows the full status line |
| `/scene` | Where each character is, and whether they're with you, plus door states and anyone listening at a door. A character with no known location isn't with you once your own location is known; call them by name to bring them in |
| `/decisions` | Open decisions, and where each character stands on them |
| `/relationships [name]` | How each character feels about everyone right now, and the last reasons why |
| `/memories [name]` | Everything the story remembers, by layer (what happened, what people know, feelings), and who knows each thing; or only what one person knows and feels |
| `/card <name>` | A character as they are in this playthrough, with your pinned text marked and this playthrough's changes (yours marked `[yours, pinned]`) |
| `/state [name]` | Each character's mood and why, what they're set on, and how they've been changing lately |
| `/changes <name>` | A character's change ledger: what the engine noticed, confirmed, suggested or folded in, with the quotes and days behind each |

### Changing characters

| Command | What it does |
|---|---|
| `/evolve [name]` | Review how the characters have changed in this playthrough, or only one of them: the changes the engine has suggested from what it noticed, or, with none waiting, a fresh read of the story. You accept, edit or reject each suggestion. See [Developing characters with /evolve](#developing-characters-with-evolve) |
| `/add <name>: <note>` | Add something to a character in this playthrough only, in your own words (`/add Bonnie: terrified of deep water`); before turn 1, it's how they start in it. The model files it into the right field, and you accept, edit or reject it. To change the story's card itself, edit the card file or its `"inbox"` |
| `/card edit <name>` | Edit this playthrough's version of a character as a file; only this playthrough changes. Text, lists, relationship notes and trust become changes `/undo` can take back; other fields go into this playthrough's copy of the card |
| `/card update <name>` | Take in edits made to the story's card file since this playthrough copied it; you pick the fields |
| `/reload` | Re-read the story packs after you edit them by hand, and sort any notes waiting in a card's `"inbox"` (you approve each one). New playthroughs start from the cards as they now are; for this one, it lists the cards that now differ from its copy (`/card update <name>` takes them in) and whether `story.json` changed (that applies here from the next message) |
| `/bake <name> [playthrough]` | Fold a card's change list into its written fields. With `playthrough`, this playthrough's changes (from `/evolve` and `/add`) go in too, so every new playthrough starts from that version (running ones keep their copy until `/card update`). Shows each field before and after, and keeps a `.bak` copy |
| `/bake <name>: <change>` | Change another character for this playthrough only, from the next message on (`/bake Bonnie: admits Maddie is faster`). It's filed into the right field, you approve it, and `/undo` of your last turn takes it back. The card file isn't touched |

### Stories and conversations

| Command | What it does |
|---|---|
| `/stories` | List the story packs |
| `/story <id\|title>` | Switch to a story, resuming its latest conversation |
| `/threads [all]` | List this story's saved playthroughs: turns, story day, who starts changed, save points. `all` lists every story's |
| `/new [name]` | Start a new playthrough of this story. `/reset` does the same. Old ones are kept |
| `/load <id\|name>` | Switch to a saved playthrough (ids and names are in `/threads`) |
| `/rename <name>` | Rename this playthrough |
| `/delete <id\|name>` | Permanently delete another playthrough, after you type its name. Copies made from it are kept |
| `/fork [turn]` | Copy this playthrough, or only up to a turn, and switch to the copy. The original is untouched |
| `/save <name>` | Name a save point at this moment. Saving the same name again moves it; `/undo` past it removes it |
| `/saves` | List this playthrough's save points |
| `/restore <name>` | Copy this playthrough as it was at a save point and switch to the copy. The original is untouched |
| `/help [topic\|/command]` | The most used commands, a group (`play`, `settings`, `inspect`, `characters`, `story`), `all`, or one command |
| `/quit` | |

## Playthroughs and character cards

A **playthrough** is one run of a story: its own messages, memories and story summary, moods and relationships, save points, and its own copy of every character card. You can keep as many as you like and switch between them (`/threads`, `/load`, `/new`, `/fork`).

**Each playthrough has its own copy of the cards (Dec 11).** The card files in `stories/<pack>/characters/` are the originals. When a playthrough first opens, it copies every card, your own character's too, and from then on it plays from that copy. So:

- **Changing a character in this playthrough** (`/add`, `/card edit`, `/evolve`, `/bake <name>: <change>`) changes only this playthrough. Other playthroughs and the card file are untouched.
- **Editing a card file** (by hand or through its `"inbox"`, then `/reload`) changes the original. New playthroughs start from it. A playthrough already running keeps its copy until you type `/card update <name>` there.
- **`/bake <name> playthrough`** writes this playthrough's changes into the card file, so every new playthrough starts from that version. You won't need it often.
- `story.json` (the story's setting and side characters) is not copied: an edit to it reaches every playthrough from its next message.

| Command | What it does to this playthrough |
|---|---|
| `/card <name>` | Shows the character as they are in this playthrough |
| `/add <name>: <note>` | Adds a note in your own words (`/add Bonnie: terrified of deep water`). The model files it into the right field and you accept, edit or reject it. It no longer asks "card or playthrough": it is always this playthrough |
| `/card edit <name>` | Opens this playthrough's version of the card as a file (`data/card_edits/playthrough_<id>/<name>.json`). Save it, come back and press Enter (or type `cancel`). The app shows what changed and asks before applying. Text, lists, relationship notes and trust become changes `/undo` can take back; other fields go into the copy itself. The name can't be changed here |
| `/card update <name>` | Shows each field where the card file now differs from this playthrough's copy, and asks (y)es, (n)o or (a)ll for each. Use it after editing a card file you also want in a running playthrough |
| `/reload` | Re-reads the packs after a hand edit. For this playthrough it lists new or removed characters, which cards now differ from its copy (`/card update <name>` takes them in), and whether `story.json` changed |
| `/evolve [name]` | Reviews how characters have developed from what happened in this playthrough (see below) |
| `/bake <name>: <change>` | A quick one-line change for this playthrough only, from the next message on |
| `/bake <name> [playthrough]` | Folds a card's change list into its written fields; with `playthrough`, this playthrough's changes go into the card file too |

**Starting a playthrough with someone already different** (say Bonnie and Maddie already friends): `/new`, then before your first message use `/add Bonnie: <note>`, `/bake Bonnie: <change>` or `/card edit Bonnie`. A starting change stays for the whole playthrough (`/undo` doesn't remove it) and `/fork` copies keep it.

**Older playthroughs** made before Dec 11 take their copy the first time they open after the update, from the card files as they are then.

## Developing characters with /evolve

Characters start every playthrough as their card file describes them, and each playthrough plays from its own copy. `/evolve` lets them change over the course of one playthrough, based on what actually happened in it: Maddie warming up to Eric, Bonnie getting more reckless about her ankle.

**What it looks at.** For each character, the model reads:
- the last 40 messages;
- the 12 most important memories that character has;
- their current card, plus the card as you wrote it, so they don't drift too far from it.

It suggests up to 3 small changes per character. Each one names the event that earned it. The rules it follows:
- One mood or one scene isn't enough.
- It must never make someone nicer or blander than the evidence shows.
- It should reword an existing line rather than pile on new ones.

**Running it.**
1. Play for a while first. Under 20 messages it warns you that it may read too much into a single scene.
2. Type `/evolve` to review every AI character, or `/evolve Maddie` for one. Each review takes one model call per character.
3. Each suggestion shows the field, the action, the old text (`-`), the new text (`+`) and the reason:
   ```
   Maddie:
     relationships.Eric | replace
       - Tests Eric with teasing and small bets; how Eric takes a jab decides whether she warms up.
       + Still teases Eric, but has started checking her numbers with him before big sessions.
       why: Maddie asked Eric for her sprint data twice after he covered for her with Sam.
     (a)ccept, (e)dit text, (r)eject [a]:
   ```
   (An illustration. Real suggestions depend on your story.)
4. Choose for each one:
   - `a` accepts it. **Pressing Enter also accepts.**
   - `e` lets you type your own wording.
   - `r` rejects it.
   - Ctrl+C stops the review. Changes already accepted for earlier characters are kept.
5. Accepted changes apply from your next message. `/card <name>` shows the result.

**What it can change.**
- **Fields:** personality, way of speaking, goals, values, fears, hard lines, what persuades them, secrets, what they know, and relationship notes.
- **Off limits:**
  - their description and appearance;
  - anything you pinned (your `/add` and inbox edits);
  - your own character.
- Suggestions that break these rules are shown as "skipped" with the reason, and can't be accepted.

**Where changes live.**
- **This playthrough only.** They change this playthrough's copy of the card; other playthroughs and the card file are unchanged.
- **`/undo` and `/retry` take them back.** Changes are tied to the latest message when you accept them. Undoing that turn, or regenerating that batch, brings back the earlier version. So run `/evolve` after you're happy with a turn, not before you retry it.
- **`/fork`** copies them into the copy.
- **To make them permanent**, `/bake <name> playthrough` writes this playthrough's changes into the card file, so every new playthrough starts from that version.
- **Your own changes for one playthrough:** `/add <name>: <note>`, or `/card edit <name>` to edit the whole card in a file. They're pinned, so `/evolve` can't reword them.
- **Card or playthrough?** A change for every new playthrough goes in the card file; a change for this story only stays in the playthrough. [Playthroughs and character cards](#playthroughs-and-character-cards) above, and STORY_PACKS.md under [Card or playthrough](docs/STORY_PACKS.md#card-or-playthrough-where-a-change-belongs), explain where each goes.

**Milestones.** You don't have to remember to run it. When a turn skips time ("*The next morning…*") or the story writes a chapter summary, the app asks: "Review now? (y)es, (n)ot now".
- It asks at most once every 20 messages.
- Either answer resets that count. So does running `/evolve` yourself.
- `/milestones off` stops the offers for this conversation.
- With the automatic system below (on by default), it asks only when suggested changes are waiting.

**The automatic system (Dec 8).** The engine also watches how each character changes, so `/evolve` can work from evidence instead of only the last 40 messages:
- **Noticed:** when a scene ends, one review reads it for a character starting on one of their card's `arc.can_change` lines, or changing in another lasting way, with the words that show it. A view of someone (trust, warmth or respect) moving a lot in one scene counts too ("Warming to Maddie").
- **Confirmed:** the same change in a second scene, on another day or at another place. The character starts acting on it right away, as "changing lately, not settled".
- **Suggested:** at a milestone, or once 3 confirmed changes wait, the engine drafts card changes from them, drops any that contradict the card's `arc.wont_change`, and tells you "[Bonnie: 2 suggested changes from how Bonnie has been changing wait for /evolve Bonnie.]"
- **Approved:** `/evolve Bonnie` shows each one with the scenes behind it. A rejected change comes back only with new evidence. `/changes Bonnie` lists the whole ledger.

Characters also get a **mood** from what just happened (stung when mocked, triumphant after a fair win), which fades over about 10 messages, and an **aim** when they say what they're set on. `/state` shows both. On `/continue`, when nobody has anything to say, a character can take the lead from their aim, a promise, a feeling, an important memory or a goal, or, if they're away from you, act on it in a "Meanwhile" cut-away. On your own turns, a character whose reason bears on the scene (the person they're hurt by is standing right there, or you've just mentioned what they're set on) may bring it up once whoever you spoke to has answered. After a night time skip, someone stays up only for a night out (a party, a bar), a plan for tonight or a serious worry, and you see what they do in a cut-away. Other time skips never do this.

**Memory has three layers.** What happened (events, promises, and things people said that may matter later), what people know (facts, where news replaces the old fact for whoever heard it), and what it meant to each character (feelings such as "hurt by Maddie" that fade with time, can be settled by an apology, and sit alongside the relationship numbers without moving them). `/memories` shows all three.

**Places.** A pack can describe its places in `places.json` (Pitch Rivals does: Eric's apartment and the Pike house room by room, the other homes, the team's buildings, the Durham hotel, campus and Miami). Each turn prompt gets a short SETTING section about where the speaker is, so the model keeps to the layout and doesn't invent rooms. See [LORE_PLACES.md](docs/LORE_PLACES.md).

**Time skips** (`*The next morning, the film room.*`, `*Later that night, ...*`) place everyone plausibly: people with you stay with you unless you moved, people at a home stay there (asleep at night), and one model call places the rest from where they were, their card's `routine` line and the places the story knows. Guesses show as "probably ..." in `/scene`.

**Tips.**
- **Reject generously.** A small model tends to read a single good scene as a change of heart. Accept only what you'd agree the story has earned. A rejected suggestion costs nothing and may come back later with better evidence.
- **Use `e` to keep the voice.** If the idea is right but the wording is flat, rewrite it in the character's register.
- **`/evolve` vs `/add`.** Use `/evolve` for development *in this story*: "Maddie trusts Eric now". Use `/add` or `/card edit` for your own change in this playthrough. For something that should be true of the character *in every playthrough* ("Maddie is allergic to peanuts"), edit the card file or its inbox, then `/reload` (and `/card update Maddie` in playthroughs already running).
- **Watch card size.** Each accepted change grows the card. If `/card` starts to look long, prefer suggestions that replace a line over ones that add one.

## How it fits together

**Folders (Dec 11 tidy-up):**

| Folder | What's in it |
|---|---|
| (top) | `main.py` (the terminal app), `start_web.bat` (the web chat), `requirements.txt`, and this README, `ROADMAP.md` and `BUILD_LOG.md` |
| `web/` | The web chat: `server.py` and the page in `static/` |
| `engine/` | The engine's modules, listed below. `main.py`, the tests and the live scripts put this folder on Python's path, so imports stay as they were (`import conversation`) |
| `stories/` | The story packs (one folder each) |
| `docs/` | The reference docs: story packs, the character format and readiness guide, relationships and memory, scene tracking, perception, places |
| `tests/` | The offline tests: `python -m unittest discover -s tests` |
| `tools/live/` | The live scripts (they need Ollama); `tools/models/` holds the Modelfiles |
| `data/` | Your database (`stories.db`), live-run outputs and `/card edit` files; not in git |
| `Backups/` | Copies of files from before each change, by date |

| File (in `engine/` unless it says otherwise) | Role |
|---|---|
| `main.py` (top folder) | Terminal front end: reads commands and prints engine events |
| `terminal_ui.py` | The terminal's comforts for `main.py`: colors, command history and Tab completion, the grouped `/help`, and "did you mean" |
| `web/server.py` (web folder) | The web chat's local server: one engine thread, each turn streamed to the page as JSON lines. `start_web.bat` runs it |
| `web/static/` | The web chat page: `index.html`, `style.css`, `app.js` |
| `conversation.py` | The engine: runs each batch (routing, generation, checks), off-screen scenes, undo, retry and fork. Reports events and never prints, so a web UI can replace `main.py` |
| `prompts.py` | All prompt text for characters and the narrator |
| `length_profiles.py` | Response-length tiers: how long a turn may be for each intensity and focus |
| `reply_cleanup.py` | Splits messages into narration and speech, trims replies to their length tier, and fixes formatting slips: narration written as speech, lines given to other characters, dangling speech tags, and narration that decides the user character's reactions |
| `third_person.py` | Rewrites narration a character wrote as "I" in the third person, using the card's pronouns ("I kick my cleat" → "Maddie kicks her cleat") |
| `echo_guard.py` | Catches a reply that repeats lines already said, so it can be regenerated or cut |
| `secret_guard.py` | Catches a reply that says a private fact out loud in front of people who don't know it, so it can be regenerated or cut |
| `text_utils.py` | Small shared helpers: sentences, key words, rendering messages for prompts, reading model JSON, and time skips in your narration |
| `turn_router.py` | The model reads each moment (who it speaks to, who it concerns, intensity, focus); Python picks the speakers from that |
| `agency.py` | Character agency: spots proposals in your messages, works out each character's position, and handles persuasion |
| `relationships.py` | Relationship state: the model labels what happened between people after each batch, Python checks each label against the words, then updates how each character feels about the others |
| `evidence.py` | Finds the sentence behind a model's reading (its quote), and flags a left-out "not", questions, suggestions and whispers |
| `memory.py` | Memory in three layers (what happened, what people know, what it meant to each character): when a scene ends, writes down what happened and who knows it; gives each character the memories they know, so secrets don't leak |
| `feelings.py` | The emotional layer's rules: which checked events leave which feelings, how feelings fade and settle |
| `time_skip.py` | Time skips: spots them in your narration, places everyone plausibly (Python first, one model call for the rest, checked by Python), and finds who is up to something at night |
| `walk_ons.py` | One-off people the narrator speaks for: picks a role and name when someone talks to a person nobody has named, and hands out the story's plot hooks |
| `context_budget.py` | Fits the recent conversation into each prompt's token budget, so long stories don't overflow the model's context |
| `scene_manager.py` | The model lists the scene events in each message; Python decides who they concern and updates locations and participation |
| `presence.py` | Plain Python: which recorded place a place string means (one place, one label), and who is here, silent, unavailable, elsewhere or unplaced |
| `perception.py` | Plain Python: who perceived each message (heard the words, saw it, caught a noise, or nothing), from where people are and how it was said (whisper, call, text, phone), and each character's own view of the story |
| `places.py` | A pack's `places.json`: its places and rooms, their aliases and owners ("my room", "my apartment", "home"), and their doors |
| `setting.py` | The SETTING section of each turn prompt: where the speaker is, the building's other rooms and doors, and places just mentioned, from `places.json` |
| `story_pack.py` | Loads and checks story packs from `stories/` |
| `card_edits.py` | Character card edits: applies each card's `changes` (keeping only current ones), sorts its `inbox`, drafts `/add` and `/evolve` proposals, and `/bake` |
| `character_arcs.py` | How each character develops in one playthrough: `/evolve`'s accepted changes, applied on top of the card |
| `character_state.py` | How each character is right now: mood (from checked events and the narration, no model call), what they're set on, and the change ledger that feeds `/evolve`'s suggestions |
| `storage.py` | SQLite tables for stories, characters, conversations, messages (with who perceived each and each character's state), memories and who knows them, and each playthrough's character changes |
| `llm_client.py` | Ollama calls and token budgets |
| `stories/` | Story packs: characters, plot, style and example turns |
| `tools/live/` | Live checks that play short scenes against the real model (see its README) |

[STORY_PACKS.md](docs/STORY_PACKS.md) explains how to write a story pack and tune its writing style. [SCENE_TRACKING.md](docs/SCENE_TRACKING.md) covers scene tracking, routing and length profiles in detail, and [PERCEPTION.md](docs/PERCEPTION.md) covers who perceives what.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover tests
```

These run offline with the model calls faked. Scripts that check behaviour against the real model are in [tools/live/](tools/live/README.md) and need Ollama running: scene extraction, relationships, the supporting cast, walk-ons and memory. (A live check for proposals and persuasion, the old `tests/live_agency_battery.py`, is still missing; see ROADMAP task 6. Its offline counterpart, `tests/test_agency.py`, has been rewritten.)
