# Roadmap

Goal: a multi-character storytelling engine in an easy-to-read, plot-heavy style similar to Harry Potter. Narration carries the important scenes; everyday scenes use light dialogue and move fast. Everything runs locally on Ollama (`qwen3.5:9b`). A web UI or app is the eventual front end.

✅ marks work that is built.

## Settled decisions

| Area | Decision |
|---|---|
| Narration voice | Third person, present tense ("*Alex grins and slides into the booth.*") |
| User input | Text inside `*asterisks*` is the user's narration. Text outside asterisks is the user character's speech; the user character is a main character whose words shape the story. Narration is canon for the user character's own actions and for world events ("*the lights go out*"). Anything that decides another character's choice ("*we head out to eat*") is a proposal that character can accept, negotiate or refuse. |
| Showing positions | A character's position shows only through their natural dialogue and behaviour. `/debug` and `/decisions` are for looking behind the scenes. |
| Resistance | Low: hesitation, easily reconsidered or won by a compromise. Medium: opposition, needs a convincing argument. High: firm refusal, conflicts with a value or hard line, can't be argued away in the short term. Low and medium turn firm after two failed attempts; high is firm at once. Every position softens one level as circumstances change or time passes (about 20 messages or a few in-story days). |
| Narrator | Optional. Used for transitions and time skips, not as the main plot driver. |
| Plot | Characters control their own decisions and can change the story's direction from their own motives. The user guides and persuades but doesn't override. |
| Responses per batch | Up to 3. `/continue` runs another batch when the user has nothing to add. |
| Undo | Permanently deletes the last turn, its scene snapshots and any memory built from it. No redo. |
| Other history tools | `/retry` regenerates the last batch. `/fork` copies a conversation into a new, independent one. No branching tree. |
| Style examples | Original passages written in the target style. No copyrighted excerpts (the repo is public). |
| Storage | SQLite (`data/stories.db`, git-ignored) with plain SQL, so a later move to PostgreSQL stays easy. |

## Status

Phases 0, 1 and 2 are built, and so are Phase 3's decisions and persuasion. Next: finalize the character files against the new fields, then build character initiative (the rest of Phase 3). Style tuning in the story packs (see [STORY_PACKS.md](STORY_PACKS.md)) can continue alongside.

## Phase 0: Groundwork ✅
- `tests/`: offline unit tests (`python -m unittest discover tests`) and a live scene-extraction test set (`tests/live_scene_battery.py`, needs Ollama). ✅
- `.gitignore` and `requirements.txt`. ✅

## Phase 1: Persistence and a separate engine ✅
- SQLite tables for stories, characters, threads (one playthrough each) and messages (each storing its scene snapshot). ✅
- Every user turn is saved in a single transaction, so a crash or Ctrl+C never leaves half a turn saved. ✅
- `/undo` (permanent), `/retry`, `/fork [turn]`, `/threads`, `/new`, `/load`. The latest thread resumes on startup. ✅
- The engine reports events (messages, scene status, notices) instead of printing, so `main.py` is just one front end and a web UI can sit on the same engine. ✅
- Thinking and length settings are saved per thread. ✅

## Phase 2: Story packs, motives and style ✅
- **Scene focus for `/continue`.** Run a batch at a location other than the user's, so characters can move the story forward while the user character is elsewhere. Prompts must say the user character isn't present. ✅
- **Story packs** (`stories/<name>/`): `story.json` (premise, plot outline with fixed facts, narration voice), character files, `style.md`, and example passages for everyday, action and high-stakes scenes. A pack is imported into the database. ✅
- **Characters with motives**: goals, secrets and what they know. Characters can make plot decisions and propose plans for the group, but can't decide the user character's actions. They can't resolve a major plot thread in one turn, or contradict the outline's fixed facts. ✅
- **The user character's weight**: characters must respond to what the user character says. Their stated decisions shape the plot; other characters can push back but not ignore them. ✅
- **Momentum**: the router tracks turns since the last plot development and, when a scene stalls, prefers a character with a motive to act. ✅
- **Focus rating**: the router rates each moment as dialogue, action or mixed, alongside intensity. Each combination gets a length profile: high-stakes action is narration-heavy with little speech. ✅
- **Physical-contact rule**: characters describe what they attempt, never the user character's reaction or the outcome for them. ✅
- **Optional Narrator** for transitions and time skips. ✅
- Narration switches to third person, present tense, set per story. ✅

## Phase 3: Character agency and persuasion (decisions built, initiative next)

Characters own their decisions. The user's speech and narration suggest a direction; each character decides whether to go along, using their motives, their trust in whoever is asking, and how good the argument is. The code is in `agency.py`.

### What stays canon and what becomes a proposal ✅
- **Canon:** the user character's own speech, actions and feelings, and events in the world ("*the lights go out*"). For physical actions on another character, the attempt is canon and that character decides how they react. ✅
- **Proposal:** anything that decides another character's choice, feeling or movement ("*we head out to eat*", "*Alex agrees to come*", "let's move to another city tomorrow"). ✅
- A story can turn this off with `"agency": false` in `story.json`. ✅

### Decision check ✅
- One JSON call per user message finds any proposal and lists the characters it affects. It also reports which open decisions the message argues about or drops, how many days it skips ahead, and whether circumstances behind an objection have changed. ✅
- **Routine** (go eat, move to the kitchen): accepted without further checks. ✅
- **Significant** (break into the shop, tell the police) and **major** (move cities, give up the box for good): a second call rates each affected character. ✅

### Positions ✅
- The model rates **motive fit** (−2 to +2, from goals, values and fears) and whether a **hard line** is crossed. Python combines that with **trust** in the proposer (−2 to +2), the **cost** of the decision and the character's **temperament** into a resistance level: none, low, medium or high. ✅
- The level maps to a stance: agree, negotiate (low), refuse (medium) or firmly refuse (high, or after failed attempts). Persuasion can also produce "reluctantly accept". ✅
- The stance and the character's concern go into that character's turn prompt, to be shown only through what they say and do. This is the main defence against the model's habit of agreeing with the user. ✅
- The router lets characters with new or changed positions answer first, and a moment where characters take a stand is at least a medium scene. ✅

### Persuasion ✅
- Open decisions are stored in each message's state snapshot, like scene state, so `/undo`, `/retry` and `/fork` restore them exactly. ✅
- Each later message about an open decision is rated for argument strength (0–2) against that character's concern. Low resistance is won over by almost any fair point or by accepting their compromise; medium needs a convincing argument. ✅
- Two unsuccessful attempts make a low or medium position firm. High is firm at once. ✅
- Every position softens one level after about 20 messages, after three in-story days, or when circumstances change. Softening never turns hesitation into agreement by itself. ✅
- A decision closes when everyone has agreed or when the user drops it. At most five stay open. ✅

### Scene state ✅
- Location changes that come from the user's narration don't apply to characters who haven't agreed, so the group can split. Routine moves apply at once. ✅

### Character initiative (next)
- Each character keeps a current intention, drawn from their goals and concerns and updated after their turns.
- **In the scene:** characters can propose plans. These go through the same decision check for the other characters. When a plan involves the user character, the user always decides for them.
- **Out of the scene:** a character who hasn't mattered for several turns, or who has a pressing concern, can act on their own: leave to investigate, follow a lead, confront someone. This shows as a short "Meanwhile…" Narrator beat, or as an off-screen scene through `/continue`.
- **Limits:** a cap on how often each character acts alone. They still can't resolve a major plot thread in one turn or contradict fixed facts.
- Actions that stay hidden until someone discovers them need memory's record of who witnessed what, so they wait for Phase 4.

### Character profile fields ✅
- `values`, `fears`, `hard_lines`, `persuaded_by`: lists of text. ✅
- `temperament`: easygoing, steady (the default) or stubborn; shifts every reaction one level. ✅
- `relationships`: one entry per other character, with `trust` from −2 to +2 and a `note`. ✅
- Documented in [STORY_PACKS.md](STORY_PACKS.md). ✅

### Tools and tests ✅
- `/debug` shows each decision check and every position. `/decisions` lists open decisions. ✅
- Offline tests cover the level arithmetic, persuasion, softening, scene freezing, undo, retry and fork. ✅
- `tests/live_agency_battery.py` checks proposal detection, positions and a persuasion sequence against the real model. ✅
- **Cost:** one extra model call per user message, plus one evaluation call when a serious proposal is made or argued. ✅

### Deferred
- Trust changing as a result of persuasion (convinced fairly, or pressured) moves to Phase 4 with evolving relationships.
- Proposals made by AI characters to each other aren't checked yet; they come with initiative.

## Phase 4: Memory, relationships and context
- Every 20 new messages, one JSON call summarizes that block into events (importance 1–5), facts, open threads, and `known_by` (who witnessed each event).
- Prompts carry:
  - the premise
  - the memory digest: everything rated 4–5, open threads, and entries involving the current speaker, within a token budget
  - the scene state
  - only the last 8–10 messages word for word
  The router gets less.
- Decisions, promises and refusals, by the user character and by other characters, are stored as facts to prevent plot drift.
- **Evolving relationships:** trust and closeness change with events. Each change records the messages it came from, so undo reverts it.
- **Hidden initiative:** characters' independent actions are known only to those who saw them, until someone finds out.
- Each memory entry records which messages it came from. Undo deletes the memory built from deleted messages, and the block is summarized again once it fills back up.
- Old memories are merged into a running "story so far" without deleting the originals: they're marked as replaced, so undoing past a merge brings them back.

## Phase 5: Style and model training
- **Example-based tuning (ongoing):** write example turns per story pack and refine them with `/reload` and `/retry`. Add examples of refusals and negotiations once Phase 3 is built.
- **Keep good turns:** a `/keep` command saves a turn you like, or your own rewrite of it, to a training set. This is cheap to add early, so the set grows while you play.
- **Regression scenes:** a fixed set of test scenes rerun after every style change, so changes can be compared side by side.
- **Fine-tuning (optional):** once a few hundred kept turns exist, and only if prompting and examples stop improving the style, train a LoRA adapter on them outside Ollama. Load it through a Modelfile `ADAPTER` line. Check GPU memory before committing to this.
- **Model choice:** compare a larger model against `qwen3.5:9b` if the hardware allows.

## Phase 6: Web UI or desktop app
- A local web server (for example FastAPI with WebSocket streaming) on top of the existing event-based engine. The same app can be wrapped as a desktop window later.
- Streaming text as it generates. This needs a small engine change.
- A story and thread picker, plus buttons for undo, retry, fork and continue.
- Side panels for scene state, open decisions and relationships.
- An editor for story packs: characters, style and example turns.
