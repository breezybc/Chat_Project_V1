# Build log

The detailed record of what was built in each phase, why, and what live runs showed, up to Dec 6. It was the body of ROADMAP.md until the Dec 6 cleanup. **For what's next, and for current errors, see [ROADMAP.md](ROADMAP.md).** The "Next", "Status" and "Housekeeping" notes below are kept as they were on Dec 6, and ROADMAP.md supersedes them.

✅ marks work that is built.

## Settled decisions

| Area | Decision |
|---|---|
| Narration voice | Third person, present tense ("*Alex grins and slides into the booth.*") |
| User input | Text inside `*asterisks*` is the user's narration. Text outside asterisks is the user character's speech; the user character is a main character whose words shape the story. Narration is canon for the user character's own actions and for world events ("*the lights go out*"). Anything that decides another character's choice ("*we head out to eat*") is a proposal that character can accept, negotiate or refuse. |
| Showing positions | A character's position shows only through their natural dialogue and behaviour. `/debug` and `/decisions` are for looking behind the scenes. |
| Resistance | Low: hesitation, easily reconsidered or won by a compromise. Medium: opposition, needs a convincing argument. High: firm refusal, conflicts with a value or hard line, can't be argued away in the short term. Low and medium turn firm after two failed attempts; high is firm at once. Every position softens one level as circumstances change or time passes (about 20 messages or a few in-story days). |
| Narrator | A third party, not a character. It has two jobs. **Narration beats** (transitions, time skips, the wider world) are optional (`/narrator on\|off`) and never the main plot driver. **Speaking for side characters** (the supporting cast) happens whenever someone talks to one of them, even with narration beats off. Main characters never voice side characters. |
| Your asterisks | `*text*` from you is **your** narration, not the Narrator's. It is canon for your character's own actions and for world events, and side characters count as part of the world: what you narrate Coach doing or saying happens. Anything that decides a main character's choice or feelings is a proposal they can refuse. To hear a side character answer, talk to them; the Narrator replies for them. |
| Plot | Characters control their own decisions and can change the story's direction from their own motives. The user guides and persuades but doesn't override. |
| Responses per batch | Up to 3. `/continue` runs another batch when the user has nothing to add. |
| Character files | Two files per character: a short card the model sees (`<name>.json`, at most about 3,000 characters) and author notes it never sees (`<name>.notes.md`). See [CHARACTER_FORMAT.md](CHARACTER_FORMAT.md). |
| Relationships | Directed (A→B is separate from B→A) and multi-dimensional: trust, warmth, respect, optional attraction, familiarity, tension. The model labels what happened; Python does the arithmetic. Prompts get words, not numbers. Only the AI characters' views are tracked, never the user character's feelings. See [RELATIONSHIPS_AND_MEMORY.md](RELATIONSHIPS_AND_MEMORY.md). |
| Who knows what | A character's prompt contains only memories and secrets that character witnessed or was told. |
| Personality change | Two layers. **The card file** is the character as you designed them, and every playthrough starts from it. Your edits (from the `inbox`, `/add` or by hand) are stored as a `changes` list inside the card, applied on load, and pinned. They apply to every conversation of the story and aren't removed by `/undo`. The list keeps only current changes: a change to text an earlier change put in updates that entry. The written fields are only rewritten by `/bake`, on your say-so. **A playthrough's development** comes from `/evolve`, on demand or offered at milestones (time skips, chapter ends). You accept, edit or reject each change. Accepted changes belong to that playthrough only, are tied to a message so `/undo` takes them back, and can't touch pinned text. Mood and intentions (Phase 4.4) will sit on top, in per-message state. |
| Undo | Permanently deletes the last turn and everything derived from it: scene, decisions, relationships, character state and memories. No redo. **Rule:** derived state lives either in a snapshot column on the message row it followed, or in a row that references its newest source message `ON DELETE CASCADE`. |
| Other history tools | `/retry` regenerates the last batch. `/fork` copies a conversation, and its derived state, into a new, independent one. No branching tree. |
| Style examples | Original passages written in the target style. No copyrighted excerpts (the repo is public). |
| Storage | SQLite (`data/stories.db`, git-ignored) with plain SQL, so a later move to PostgreSQL stays easy. |

## Status

Phases 0, 1 and 2 are built, and so are Phase 3's decisions and persuasion. The Pitch Rivals pack (Bonnie, Maddie, Malik, Eric) plays live. Card editing is built: the card `inbox` and `changes` list, `/add` and `/bake`. So is character development per playthrough: `/evolve`, milestone reviews and `/card` (Phase 4.4, Dec 6). The card fields `appearance`, `under_stress` and `voice_lines` are loaded, an echo guard stops characters repeating each other's lines, and replies are cleaned up before they're saved (Phase 3, below). Phase 4.1 (context budget) and 4.2 (relationship state) are built (Dec 6), and so is 4.3 (memory, Dec 6). Also built on Dec 6:
- private fixed facts (`known_by`);
- persuasion's effect on trust, now complete;
- a rewritten `tests/test_agency.py`.

Pitch Rivals now opens in the first week of the fall semester. Bonnie is a Nursing major, and she and Malik have been together since the end of last school year.

**Next, in order:**
1. **Housekeeping** (below): fix the GitHub layout and rewrite the live agency battery.
2. **Pitch Rivals examples:** example turns, including a refusal and a negotiation.
3. **Phase 4:** side characters as relationship targets (4.6 step 6), then character state and the automatic evolving system (4.4).

**Change of order:** character initiative was next. It now comes after relationships and memory (Phase 4.4), because detailed relationships are the main goal and initiative's hidden actions need memory anyway.

## Housekeeping

- **GitHub layout (checked Dec 5).** `pitch_rivals/` sits at the repo root on GitHub; it belongs at `stories/pitch_rivals/`, as it is locally. A fresh clone won't find the pack otherwise.
- **Not on GitHub yet:** `LORE_PLACES.md`, `RELATIONSHIPS_AND_MEMORY.md`, `card_edits.py`, `tests/test_card_edits.py`, `tests/test_voice_and_echo.py`, `reply_cleanup.py`, `text_utils.py`, `tests/test_reply_cleanup.py`, `context_budget.py`, `relationships.py`, `tests/test_context_and_relationships.py`, `tests/test_supporting_cast.py`, `walk_ons.py`, `tests/test_walk_ons.py`, `memory.py`, `tests/test_memory.py`, `tests/test_agency.py`, `character_arcs.py`, `tests/test_character_arcs.py`, `length_profiles.py`, `echo_guard.py`, `tools/live/`, and the Dec 5–6 changes to `main.py`, `story_pack.py`, `prompts.py`, `conversation.py`, `agency.py`, `storage.py`, `llm_client.py`, the tests, the cards and the docs.
- **Remove `__pycache__/` from GitHub.** It's in `.gitignore` but was uploaded.
- **Failing test: fixed (Dec 6).** `test_version_1_database_upgrades` now checks against `SCHEMA_VERSION` instead of a hard-coded number.
- **Offline tests are offline again (Dec 6).** The engine tests weren't faking the agency call, so each run quietly called Ollama and took about two minutes. Now they fake it, and the whole suite (289 tests as of Dec 6) runs in under a second.
- **Cleanup (Dec 6).** No function was unused, but several were duplicated or in the wrong place:
  - `conversation.py` went from 1,250 to about 920 lines. Length tiers moved to `length_profiles.py`, the echo guard to `echo_guard.py`, and message parsing and trimming to `reply_cleanup.py`.
  - `character.py` is deleted. Its class only wrapped the card dict; the engine and router use the profiles directly. **Delete it from GitHub too.**
  - One message renderer and one set of JSON readers (`text_utils.py`) replace three copies each. `/evolve`'s transcript now credits a side character's lines to them, not to the narrator.
  - Live scripts live in `tools/live/` instead of a temp folder. `tests/live_scene_battery.py` moved there too.
- **Missing tests (half done Dec 6).** The original `tests/test_agency.py` and `tests/live_agency_battery.py` were on the other computer (`C:\Users\EricZhang\Project_v1`).
  - `tests/test_agency.py` is rewritten (14 tests).
  - The live battery is still missing. Recover it, or rewrite it in `tools/live/`, before Phase 4.4 changes `agency.py`.
- **Two local copies.** `C:\GitHub\Chat_Project_V1` is the up-to-date one. `C:\Users\ericr\OneDrive\Documents\GitHub\Chat_Project_V1` is an older clone of the same repo.

## Phase 0: Groundwork ✅
- `tests/`: offline unit tests (`python -m unittest discover tests`) and a live scene-extraction test set (now `tools/live/live_scene_battery.py`, needs Ollama). ✅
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

## Phase 3: Character agency and persuasion (decisions, card fields, echo guard and reply clean-up built)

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

### Character profile fields
- `values`, `fears`, `hard_lines`, `persuaded_by`: lists of text. ✅
- `temperament`: easygoing, steady (the default) or stubborn; shifts every reaction one level. ✅
- `relationships`: one entry per other character, with `trust` from −2 to +2 and a `note`. ✅
- Documented in [STORY_PACKS.md](STORY_PACKS.md). ✅
- `appearance`, `under_stress` (text) and `voice_lines` (list): loaded and in the character prompt. The user character's `appearance` is shown to the others; their voice lines and stress ladder are not, since the model never writes them. ✅

### Echo guard ✅
- **The bug:** in a live Pitch Rivals scene, Bonnie and Maddie both said "Rooming together? Please." Replaying the scene showed Maddie copying the line in 3 of 6 runs. The second speaker was given the whole transcript and then only "Write Maddie's next turn", so the small model reused the freshest line; the "don't repeat" rule sat far away in the system prompt. With no voice samples loaded, the characters also drifted into one voice (Maddie borrowed Bonnie's "babe").
- **Prompt:** the turn prompt now lists what was already said since the user's message, right before the instruction to write, and tells the character to react in their own words and not open the same way. The system prompt bans repeating or rewording earlier lines, borrowing other characters' pet phrases, and opening by bouncing someone's words back as a question. ✅
- **Check:** each reply's dialogue is compared with the last 8 messages and the speaker's own voice lines: a near-copy of a whole message, a copied sentence of 4+ words, or the same opening line as a recent reply. A copy gets one regeneration that names the copied lines; if the retry copies too, the copied sentences are cut and the rest kept. `/debug` shows each catch. ✅
- **Result:** 0 copies in 8 replays of the same scene and in two 4-turn conversations. The check rarely needs to fire; it's the backstop. In a later live run it caught Maddie copying Bonnie's last two lines word for word, and the regeneration was clean.

### Reply clean-up ✅
`reply_cleanup.py`, run on every character reply before it's trimmed and saved.
- **The bugs:** in about a third of replies the model writes narration without asterisks next to quoted speech ('Maddie crosses her arms. "Housemates? Please, I'd rather…"'). The engine took that whole line as speech, so trimming spent the speech budget on narration and cut Maddie's real line down to "Housemates?". Some replies put narration inside quotes, put lines in another character's mouth ('"…," Malik calls out.'), or wrote Eric's dialogue. Trimming and the token limit left dangling tags (`she`, `she adds, loud enough…,`) and lone lead-ins (`"Besides,"`).
- **Narration vs speech:** inside a dialogue segment that has quotation marks, complete sentences outside the quotes become narration; speech tags ('she says', '"Fine," Maddie snaps') stay with their quote. A quote that starts with the speaker's own name and reads as narration ('"Maddie crosses her arms…"') becomes narration. Short *emphasis* inside a quote stays speech. Dialogue with no quotation marks is left alone. ✅
- **Other people's lines:** a quote tagged to another character or to Eric ('"Deal," Eric says.') is dropped. ✅
- **Tidying the cut:** a dangling tag after the last quote is removed, a final quote ending on a comma is closed with a full stop, and a lone lead-in ("Besides,", "And,") is dropped. This runs before trimming too, so a line cut off mid-tag by the token limit is kept instead of thrown away. ✅
- **Eric's reactions:** narration that decides how Eric reacts or feels ("Eric flinches", "Eric's flustered face", "Eric's cheeks redden", "a flustered Eric") gets the same treatment as a repeated line: one regeneration naming the sentence, then the sentence is cut. A reaction Eric already narrated ("*Eric laughs*") may be restated. The turn prompt's last line now says to keep narration in asterisks and not describe Eric's reactions. ✅
- `/debug` shows each fix. Live: across 56 replies in four conversations, every unmarked narration line was separated, two lines written for other characters were dropped, and no reply was kept with Eric's reactions in it.
- **Not handled:** the user's reactions written with a pronoun ("his face reddens"); a reply that writes another character's line without a tag. Characters still mix up facts sometimes (Maddie calling Bonnie's ankle her own); that's for memory and context work in Phase 4.
- **Next:** warn about unknown keys when a pack loads, so typos and unsupported fields don't vanish.
- **Next:** an optional `speaker:` line in example front matter, so each character gets an example in their own voice.
- **Private fixed facts (built Dec 6).** A `plot.fixed_facts` entry can be `{"text", "known_by": [names]}`. ✅
  - Only the people named see it, marked "only Bonnie knows this". The narrator sees every private fact under an order never to reveal it, showing at most an outward sign.
  - When the narrator speaks for a side character, it sees only that person's private facts. `known_by` can name main characters, the user character or supporting cast (aliases resolve to the name), and an unknown name is a load error.
  - Plain strings stay public, and older saved stories still load.
  - Pitch Rivals has two: Bonnie's ankle (Bonnie) and Malik's talks with NFL agents (Malik). Before this, the narrator didn't know about the ankle at all.
  - Tests: `PrivateFactTests` in `tests/test_story_features.py`.

### Tools and tests ✅
- `/debug` shows each decision check and every position. `/decisions` lists open decisions. ✅
- Offline tests cover the level arithmetic, persuasion, softening, scene freezing, undo, retry and fork. ✅ *(The original file was lost. `tests/test_agency.py` was rewritten on Dec 6 and covers the level arithmetic, arguments, softening, every persuasion outcome, the respect bonus, and persuasion moving trust through the engine, with undo. Scene freezing, retry and fork for decisions still have no test.)*
- `tests/live_agency_battery.py` checks proposal detection, positions and a persuasion sequence against the real model. ✅ *(Missing; see Housekeeping.)*
- **Cost:** one extra model call per user message, plus one evaluation call when a serious proposal is made or argued. ✅

### Deferred
- AI characters' proposals to each other aren't checked yet. They come with initiative (Phase 4.4).
- Trust changing as a result of persuasion: built in Phase 4.2, and completed Dec 6 (see 4.2's Persuasion line). ✅

## Phase 4: Context, relationships, memory and evolving characters

Full design: [RELATIONSHIPS_AND_MEMORY.md](RELATIONSHIPS_AND_MEMORY.md). Every step must keep the undo rule from Settled decisions, and add offline tests proving `/undo`, `/retry` and `/fork` restore state exactly.

### 4.1 Context budget ✅
Code in `context_budget.py`.
- **The problem:** `get_transcript()` sent the whole conversation every turn. At `NUM_CTX = 16384`, a long story overflowed, and Ollama silently dropped text from the start of the prompt, which is where the character card is.
- **The fix:** each prompt now gets the newest messages that fit a token budget, estimated at 3.5 characters a token. ✅
  - **Character turns:** at most 4,000 tokens (6,000 until memory landed). The budget shrinks if the card, scene and other blocks are long, so that the prompt, the reply and a 600-token margin always fit.
  - **Router:** at most 2,500 tokens.
  - At least 4 messages are always sent.
  - A note at the top says how many earlier messages are left out.
  - Memory (4.3) now carries older content, so the window only has to hold the current scene: about 15 ordinary messages. Memories are written at least every 12 messages, so nothing falls out of the window before it's remembered.
- **Warnings:** a warning is logged when a character prompt is estimated at over 90% of the context. A second warning is logged when Ollama's own count (`prompt_eval_count`) says a prompt used over 90%. ✅
- Tests: `tests/test_context_and_relationships.py`. ✅

### 4.2 Relationship state ✅
Code in `relationships.py`; the design is in [RELATIONSHIPS_AND_MEMORY.md](RELATIONSHIPS_AND_MEMORY.md).
- **Storage:** directed pairs with trust, warmth, respect, optional attraction, familiarity and tension. They're stored as changes from the card's starting values in a new `relationship_state` snapshot column (schema version 4), so `/undo`, `/retry` and `/fork` restore them exactly, and tuning a card mid-story still takes effect. ✅
- **Cards:** extended relationship entries (`warmth`, `respect`, `attraction` from −2 to 2; `familiarity` and `tension` from 0 to 100). Today's `{trust, note}` is still accepted. Attraction is tracked only for pairs whose card sets it, even to 0. Pitch Rivals' cards now use the extended fields. ✅
- **The events call:** one JSON call after each batch labels what happened between people, using a fixed list of 22 event types. Each event has an actor and a target, says whether it was public, and rates how much it matters to the target (0–2), judged by the target's values and fears. Names are checked, and unknown types are dropped. ✅
- **The arithmetic:** Python does it. ✅
  - The target's view of the actor changes. AI characters who witness a public event change their view of the actor at half strength.
  - Each measure moves at most 25 per pair per in-story day. A day ends at a time skip or after 40 messages.
  - Trust, warmth and attraction can't rise above familiarity + 20, or the card value if that's higher.
  - Tension isn't capped per day, so one bad scene can make someone furious. It fades 15 a day, or every 20 messages.
- **Persuasion:** the persuaded character's view of whoever asked changes. ✅
  - **Convinced** (agreed outright, or their condition was met): trust +6, respect +3.
  - **Reluctant** (argued into a reluctant yes on the first try): respect +2.
  - **Pressured** (a reluctant yes only after earlier pushes failed): trust −5, tension +10.
  - **Dug in** (turned firm, and again on every later push after a firm no, hard lines included): tension +8.
  - **Fixed Dec 6:**
    - Every reluctant yes used to count as "pressured". But the evaluator scores pure pressure as 0, which never moves anyone, so you lost trust for persuading well.
    - Pushing again after a firm no cost nothing, because locked positions aren't sent for evaluation. Now each push adds tension.
  - Changes land in the user message's snapshot, so `/undo` takes them back (tested).
- **Prompts:** each speaker's turn prompt gets a "feelings right now" block, in words, for the people present, with the last two reasons. The router hears about tension of 30 or more. Agency uses the live trust band, and a respect band of ±2 raises or lowers argument strength by one. ✅
- **Commands:** `/relationships [name]` shows the matrix, and `/debug` shows events and changes. `story.json` can set `"relationships": {"track": true, "pace": "normal"}`; pace is slow, normal or fast. ✅
- **Cost:** one extra JSON call per batch. Live, it took 1–5 seconds (2.6 on average).
- **Live (Dec 6, 6 batches of Pitch Rivals):** the run labelled the ice pack Eric slipped Bonnie as private help (Bonnie's trust in Eric rose) and labelled Maddie's digs at Bonnie's ankle. The feelings block read naturally.
  - In one batch, the model called Eric's praise of Maddie's sprint numbers "Eric mocked Maddie". It had read Maddie's sharp reply as the meaning. A rule now says to judge an action by what the actor did, not how others took it. Replaying that batch 10 times gave the right labels every time (Eric's jab at Bonnie, Maddie's dig at Bonnie).
  - Small or obvious events get missed sometimes, such as Bonnie's dig at Eric. Missing an event is the safer failure.
- **Seen in passing:** qwen3.5 once dropped a Chinese token into narration ("a指尖"). If it recurs, reply clean-up could flag non-Latin characters in English stories.
- Tests: `tests/test_context_and_relationships.py` covers the arithmetic, caps, fading, witnesses, persuasion, validation, the prompt blocks, undo, retry, fork and the loader. ✅

### 4.3 Memory store ✅
Code in `memory.py`; the design is in [RELATIONSHIPS_AND_MEMORY.md](RELATIONSHIPS_AND_MEMORY.md) §3.
- **Storage (schema version 5):** ✅
  - A `memories` table: events, facts, promises, secrets and summaries (`arc_change` is reserved for 4.4). Each row references its newest source message `ON DELETE CASCADE`.
  - A `memory_knowers` table: who knows each memory, each row tied to the message where they learned it, so undoing a telling takes the knowledge away.
  - A `memory_state` snapshot column on messages: how many messages are covered, and the story day.
- **When memories are written:** after each batch, the uncovered messages are split into scenes. A scene ends when your location changes, when a time skip starts a new story day, or when the story moves to or from an off-screen scene. Each finished scene, and the current one once it reaches 12 messages, gets one JSON call, inside the batch's transaction. ✅
- **What the call returns:** ✅
  - Up to 5 new notes, each with kind, importance (1–5) and participants. Repeats of existing notes are dropped.
  - Open promises that were kept or broken. The resolution is a new row that marks the open promise replaced, so undo reopens it.
  - Things not everyone knew that someone present was just told. Each adds a knower at that message.
- **Who knows:** everyone present (Eric included, unless the scene was off-screen), unless the model marks a note `known_by` a few people: a private thought, a whisper. Secrets default to their participants. ✅
- **Prompts:** ✅
  - Each speaker gets a "what X remembers" block before the transcript: up to 2 chapter summaries, the top 7 memories they know (scored 2×importance + recency + overlap with the people present, the place and the last 3 messages' key words), and up to 4 open promises involving them. A secret is marked "only X knows".
  - The narrator gets what Eric knows (or, off-screen, what the people there know), never secrets.
- **Consolidation:** past 60 active memories, or a story week after the last summary, one call merges the largest group of old notes with importance 1–3 that the same people know. The newest 10 notes, promises and secrets are never merged. The summary hangs off the latest message, so undoing it brings the originals back. ✅
- **Commands:** `/memories [name]` lists everything and who knows it, or what one person knows. `/debug` shows new notes, kept and broken promises, tellings and summaries. `"memory": false` in `story.json` turns it off. ✅
- `fork_thread` copies memories and knowers, mapping old message and memory ids to new ones. ✅
- **Cost:** one extra JSON call per finished scene (and per 12 messages in a long scene), plus one per summary.
- **Live (Dec 6, Pitch Rivals: locker room, practice field, an off-screen `/continue`, the next morning):**
  - Scene ends were caught on the move to the field and on "the next morning" (day 2, from the decision check's time skip).
  - The whispered ankle question became a note known only to Eric and Bonnie. At first the model listed only Eric. The prompt now says the person a note is about always knows it, and validation adds them. 6 of 6 replays were then right.
  - Maddie dodged Eric's "promise me", and no promise was recorded for her: correct.
  - Malik's "I'm just here to ensure she doesn't limp" was recorded as a promise (importance 2) in 4 of 6 replays. It's borderline. A rule now says only what someone says they themselves will do counts.
  - Maddie's next-day prompt carried the memory block, and she answered the promise question in character.
- **Seen in passing:** the router's 250-token output cut off some decisions once it could also name a voice and a walk-on, forcing a retry. Raised to 400.
- **Time skips:** the decision check spots them. With `"agency": false`, text rules read your narration instead ("*The next morning*", "*Two weeks later*"). ✅
- **Limits:** supporting cast and walk-ons can be in a memory but don't know anything yet (their prompts are the narrator's).
- Tests: `tests/test_memory.py` covers scene boundaries, knowers, private notes, off-screen scenes, promises, tellings, consolidation, undo, retry, fork, validation and scoring. ✅

### 4.4 Character state, initiative and evolving personalities
- `character_state` snapshot: mood and its cause (fades), and current intention.
- **Initiative** (moved from Phase 3): characters propose plans in the scene through the same decision check; off-scene they can act alone as a "Meanwhile…" beat or an off-screen scene, with a cap on solo actions. Hidden actions are known only to the characters who saw them (4.3).

**Card edits (built Dec 5) ✅** Code in `card_edits.py`; format in [STORY_PACKS.md](STORY_PACKS.md).
- Every card has an `"inbox"` (your notes, in your own words) and a `"changes"` list (small edits applied in order on top of the written fields at load time). ✅
- Each change records `by` (`user` or `engine`), `pinned`, `field` (a card field or `relationships.<Name>`), `action` (`add`, `replace` or `remove`), `old`, `text`, `reason` and `date`. A hand-written change needs only `field` and `text`, and counts as yours. ✅
- Your changes are pinned: engine edits can't reword or remove them. A change that no longer fits (its old text is gone) is skipped with a warning on load. ✅
- `/reload` (and startup) sorts each inbox: the model files every note into the right field in card style, flags duplicates and contradictions, and you choose accept, edit, reject or keep for later. ✅
- `/add <name>: <note>` does the same for one note, without editing a file. ✅
- Edits apply from the next message, in every conversation of the story. `/undo` doesn't remove them; delete the entry and `/reload`. ✅
- Tests: `tests/test_card_edits.py`. ✅

**Current changes only, `/bake`, and development per playthrough (built Dec 6) ✅** Code in `card_edits.py` and `character_arcs.py`; format in [STORY_PACKS.md](STORY_PACKS.md).
- **The problem:** `/evolve` wrote into the card file, so one playthrough's events changed the characters in every other playthrough. Replacements also stacked on top of the changes they replaced, so the file stopped showing who the character is.
- **Merging:** a change that rewrites or removes text an earlier change put in updates that entry in place. It's only used when it gives the same card as stacking would. ✅
- **`/bake <name> [playthrough]`:** folds the change list (and, optionally, this playthrough's development) into the written fields, after showing each field before and after. It moves pinned text to a top-level `"pinned"` list, keeps a `.bak` copy, and refuses while a change no longer fits. ✅
- **Development per playthrough:** `/evolve` now writes to a `character_arcs` table (schema version 6), never to the file. Each row is the character's whole current change list, tied to the newest message `ON DELETE CASCADE`, so `/undo` and `/retry` restore the earlier version and `/fork` copies it. ✅
  - The profile dicts are updated in place, so the router, agency and relationships all see the new version.
  - Pinned card text is protected.
  - Text the card already has is skipped quietly.
- **`/evolve`'s evidence:** the last 40 messages, the top 12 memories the character knows, and the card as written as an anchor against drift. Every change must name the event behind it. ✅
- **Milestones:** a time skip or a chapter summary offers a review after the batch, at most once every 20 messages (`/milestones on|off`). ✅
- **`/card <name>`:** the character as they are in this playthrough, with pinned text marked, plus this playthrough's changes. ✅
- Tests: `tests/test_character_arcs.py` (25). Not tried live yet: the quality of `/evolve`'s proposals with memories and the anchor.

**The automatic evolving system (tentative, not built).** Full description: [RELATIONSHIPS_AND_MEMORY.md §4](RELATIONSHIPS_AND_MEMORY.md).
- **Two lists:** a per-character change ledger (development backed by evidence) and plot memory (4.3). Plot facts never go into the card.
- **Stages:** noticed (from the per-batch relationship-events call, hidden from the model) → confirmed (seen in 2 or more scenes; shown as a "how X has changed" line) → proposed at a milestone (time skip, end of a chapter, or 3 or more confirmed changes) → accepted into the playthrough's development (`character_arcs`, built) or rejected.
- **Limits:** the optional card field `arc` (`can_change`, `wont_change`) bounds what can change. At most 3 confirmed changes are shown at once. Later: an accepted change can retire a hard line.
- **Undo:** ledger entries live in the database tied to their messages, so `/undo` removes them, as it removes accepted development. Only `/bake` writes into the card file.
- **Command (tentative):** `/changes <name>` shows the ledger and the scenes behind each change. (`/card <name>` is built.)

### 4.5 World lore: places
- `places.json` per pack (canonical name, aliases, parent place, summary, details). The index is always sent; the current place gets its full details; places mentioned recently get their summaries. About 1,000 characters at most. Alias matching in `scene_manager.py`. See [LORE_PLACES.md](LORE_PLACES.md).
- Later: a story calendar (game days, events) and an in-story clock set by `story.json` `start`.

### 4.6 Supporting cast: who speaks for side characters (steps 1–4 built; 5–8 still advice)

**Built Dec 6 (steps 1–3), the narrator speaking for side characters:**
- **Entries:** supporting cast entries can also have `speech_style` and `voice_lines`. ✅
- **Who may answer:** the engine works out which side characters were named since the user's latest message, by the user or by a character in the batch. Only they are offered to the router. Someone who already answered must be named again before answering again, so one question gets one answer. ✅
- **Routing:** the router picks `Narrator` with `"voice": "<name>"` (aliases accepted) when someone speaks to one of them, asks them something, or asks a character to ask them. Merely mentioning them doesn't count. This works even with narration beats off, and the narrator still speaks at most once per batch. ✅
- **Voice mode:** in voice mode the narrator writes a short beat plus at most two spoken sentences for that one person, tagged with their name.
  - They answer in role, know only public facts and what they've seen, can't decide anything for the main characters or Eric, and can't settle what the fixed facts leave open.
  - If they aren't plausibly there, the narrator says so, or has them answer by phone or text.
  - Lines given to anyone else are dropped, and the echo and user-reaction checks apply as for characters. ✅
- **Storage:** a voiced line's dialogue segments carry `"voice": "<name>"`, so no schema change was needed. The transcript shows "Narrator (speaking for Priya Shah):", the terminal shows "Narrator (as Priya Shah):", and `/debug` shows the routing. `/undo`, `/retry` and `/fork` treat it like any other message. ✅
- **After a side character speaks**, the router is told that characters affected by it usually react. Without this note, it often ended the batch because nobody new had been addressed. ✅
- **Voice-mode clean-up:** a quote with a pronoun tag ("he says") is dropped when the sentence before it is about someone other than the voiced person. ✅
- **Live (Dec 6, Pitch Rivals practice scene, 4 runs):**
  - All 9 direct questions to Priya or Coach were routed to the narrator speaking for the right person.
  - Main characters left no lines for side characters.
  - In the first run, the narrator slipped Sam a line while speaking for Priya. The pronoun check now drops that.
  - Priya opened with "Not now" in about half her answers, even after a prompt rule asking for real answers. Her later answers were real ("Coach wants the footage for the film review by six"). Watch this; per-person `voice_lines` should help.
  - With the router note, Bonnie and Maddie react after Priya in both runs checked.

**Built Dec 6 (step 7, as "walk-ons"):** one-off people for anyone nobody has named. Code in `walk_ons.py`; format and writing advice in [STORY_PACKS.md](STORY_PACKS.md#walk-ons-one-off-people).
- **The pack side:** `story.json` `walk_ons` has `roles` (role, description, speech_style, voice_lines and a pool of names) and `hooks` (small pieces of news that move the plot). ✅
- **Bringing one in:** the router can pick `Narrator` with `"walk_on": "<role>"` and, if the message named the person, `"walk_on_name"`. The engine names them from the pool or uses the message's name. The narrator introduces them with one visible detail and answers in the role's voice. ✅
- **Hooks:** a new walk-on is offered the next unused hook. It counts as used only if the reply repeats enough of its key words (40%). ✅
- **Cues:** optional per-role `cues` ("defender", "keeper") let Python tell the router which role a message points at, and they outrank the router's own pick. The router prompt also has a worked example. ✅
- **Asking again:** walk-ons who spoke in the last 12 messages are offered to the router without being named, so "the defender from earlier" reaches the same person. When a cue matches a recent walk-on's role, the hint names that person. ✅
- **Sample lines:** they're shown to the narrator as lines the person has *already said*. As plain "samples", the small model copied them word for word. ✅
- **A walk-on's narration is marked too**, so a walk-on whose lines were all cut still counts as having appeared. ✅
- **Live (Dec 6, Pitch Rivals, 3 runs of the same 5-turn scene):**
  - **Run 1** had neither cues nor the example. The router refused the defender and the freshman, saying they were "not an AI character". The camera operator copied two sample lines inside longer sentences, and the echo guard missed them.
  - **Run 2** had cues and the example. The defender became Jess and the freshman Ellie, and Ellie let the scout hook slip ("Is it true they're bringing a national-team scout to Duke?"), which Maddie reacted to. The camera operator's lines were cut as copies. "The defender from earlier" was refused.
  - **Run 3** had the "already said" framing and returning-walk-on hints. All four turns aimed at people outside the cast were answered, there was no copying, and "the defender from earlier" reached the same walk-on. The router cast the defender as a football player, so cues now outrank its pick. No hook came up in run 3: hooks are offered, not forced.
- **Echo guard:** a whole earlier sentence (4+ words) inside a longer new one now counts as a copy. In the same live run, the camera operator repeated two of his sample lines word for word inside longer sentences, and the old whole-sentence comparison missed them. ✅
- **Remembering them:** the walk-on is recorded on their own lines (`voice`, `role`, `hook`), so no schema change was needed. They stay the same person if named again, main characters can't voice them, and `/undo` forgets them and puts the hook back. ✅
- **Pitch Rivals:**
  - Six roles: teammate, freshman, student trainer, football player, camera operator and student fan.
  - Eight hooks.
  - Voice lines for Coach Reyes, Sam Ortiz, Priya Shah and Dana Kim. ✅
- Tests: `tests/test_walk_ons.py`. ✅
- **Not yet:**
  - Side characters as relationship targets (step 6). The events call currently ignores them.
  - Presence tracking (5) and who-knows-what (8). Those come with memory, 4.3.
  - Walk-ons who keep coming back aren't yet suggested for promotion to `supporting_cast`.

**Built Dec 6 (step 4, plus the list from step 1):**
- `story.json` has an optional `supporting_cast` list: name, aliases and a one-line description. Names and aliases can't clash with the cast, the Narrator or each other. ✅
- Character and narrator prompts list the supporting cast. Main characters are told never to write their dialogue; they can react to them or bring them up instead. ✅
- Reply clean-up drops a line tagged to a supporting character or an alias. ✅
- Pitch Rivals' "Supporting cast:" outline line moved into the list (Coach Elena Reyes, Sam Ortiz, Priya Shah, Dana Kim). ✅
- Tests: `tests/test_supporting_cast.py`. ✅
- **Live (Dec 6, a short practice scene with Coach and Priya present):** no reply tried to voice them, and nothing needed dropping (3 replies, a small sample). The run also shows the gap steps 2–3 close: when Eric spoke to Coach, or asked Priya what Coach said, the router chose nobody, and both turns got no answer.
- Still to come: `voice_lines`/`speech_style` per entry, and the narrator voicing them (steps 2–3).

**The problem.** Stories name people who aren't AI characters. Pitch Rivals has Coach Reyes, Sam Ortiz, Priya Shah and Dana Kim in its outline, and scenes add more ("a teammate", "another girl on the team"). When Eric talks to one of them ("Priya, you're vice-captain, back me up"), nobody can answer:
- The router can only choose a main character or the narrator.
- The narrator's prompt says "No dialogue."
- Main characters are told to write only their own lines. Even so, a main character can write '"Come on," Priya says.', and it survives. Reply clean-up only drops lines tagged to the main cast or Eric, so the side character ends up voiced by whoever spoke last, in their voice, with whatever facts they invent.

**Recommendation: the narrator voices the supporting cast, and main characters never do.** Side characters don't get full cards or their own turns: each one would cost a model call, crowd the router, and grow the cast list in every prompt. The narrator already exists, is outside the cast, and doesn't drift into a main character's voice.

1. **`supporting_cast` in `story.json`.** Each entry has a name, aliases ("Coach", "Reyes", "Coach Reyes"), a role, one line of personality, a way of speaking, and optionally one or two sample lines. Keep each to about 200 characters. Pitch Rivals' "Supporting cast:" outline line moves here.
2. **Routing.** When the latest message speaks to a supporting character, asks them something, or tells someone to ask them, the router picks the Narrator with a new field, `"voice": "Priya"`.
   - Python matches names and aliases in the latest message and passes the router a hint, as it does for direct address.
   - Just mentioning someone isn't address ("Coach will kill us"), so the narrator stays out.
   - A voiced line counts toward the batch's 3 responses.
3. **Narrator prompt in voice mode.** Only the voiced person's entry is added. The narrator may write at most two spoken sentences, for that one person only, plus narration. The ban on dialogue for main characters and Eric stays.
   - The voiced person can't decide anything that belongs to a main character. They can't decide anything the outline fixes either: Coach can comment on the camp invite, but can't award it.
4. **Main characters.** Add a prompt rule: "Don't write lines for supporting characters; mention or react to them instead."
   - Add the supporting cast's names and aliases to `others` in `reply_cleanup.repair_segments`, so a tagged line like '"…," Priya says' is dropped like any other borrowed line.
   - This part is small and can land on its own before the rest.
5. **Presence.** A supporting character is in the scene only when narration puts them there. The scene state gets a light `extras` list per location, filled by the same extraction call. When someone not present is addressed, the narrator says they aren't there, or has them answer by phone or text if that fits.
6. **Relationships (4.2).** Supporting characters are **targets only**: the main characters' views of Coach Reyes are tracked, but Coach Reyes' views are not.
   - Events where they act count ("Coach benched Bonnie in front of everyone" → humiliated_publicly).
   - Cards can give them relationship entries in the same format.
   - In code, they join `Relationships.people`, but not `viewers`.
7. **Unnamed extras** ("a teammate", "the trainer on duty").
   - The first time one speaks or acts in a way that matters, the narrator gives them a name and one detail. They're stored in a thread-level `extras` list in the message snapshot, so `/undo` removes them and `/fork` copies them. Later references to "the teammate from warm-up" then reach the same person.
   - A recurring extra (3 or more scenes) is suggested for promotion. A review like `/add` writes them into `supporting_cast`.
   - A supporting character who becomes central can later become a full card and an AI character.
8. **Who knows what (4.3).** A voiced side character knows only their role, public facts, and what they witnessed: Sam Ortiz doesn't know about Bonnie's ankle until someone tells him or he sees it. Their lines become memories with knowers like any other message. `known_by` on fixed facts covers the rest (built Dec 6: a side character named in `known_by` sees that fact when the narrator speaks for them). ✅
9. **Cost.** There's no extra model call: a voiced narrator turn replaces a main character's turn.
10. **Tests.**
    - "Priya, back me up" routes to the narrator with `voice: Priya`, and the narrator prompt contains Priya's entry and the two-sentence limit.
    - A main character's line tagged to Priya is dropped.
    - `/undo` removes a named extra, and `/fork` copies it.

**When.** Step 4 (the clean-up and prompt rule) can go in any time. Steps 1–3 and 6 belong after 4.2 and before 4.3. Steps 5, 7 and 8 come with 4.3, because they need memory and knowers.

## Task 7: long live check (Dec 6, evening)

Qwen3.5 9B at 32k, Pitch Rivals with the new examples. Scripts: `tools/live/live_long_play.py` (36 turns over five scenes: practice, the training room, Malik at the fence, trivia night at The Rat, film the next morning; then `/decisions`, `/relationships`, `/memories` and `/evolve` for Bonnie and Maddie), `tools/live/live_agency.py` (new, ROADMAP task 6) and `tools/live/live_walk_ons.py` ×3. Each long run took about 20 minutes.

**First long run: most of the story went unanswered.** About 20 of 36 turns got no reply, or a reply from the wrong place. The saved scene states showed why:
- **Scene headers left Eric behind.** "*After practice, the training room. Bonnie is on the table, alone with Eric…*" moved Bonnie and left Eric at the stadium; the same happened at the parking-lot fence and at The Rat. From then on the people he spoke to were "elsewhere": the router ended with "Bonnie can't speak right now", and `/continue` said "Nobody is with Eric. Continuing at The Rat."
- **Time skips left everyone else behind** (error 24). After "*Next morning, the film room.*", Bonnie, Maddie and Malik stayed at The Rat; Maddie, spoken to in the film room, talked about "this date".
- **Fix (`scene_manager.py`):** a user message whose first narration sentence is a scene header (it names a place and no character) puts the user there. If the header moves the clock ("next morning", "that evening", "later"), anyone the message doesn't place is somewhere unknown, which counts as present, instead of where the last scene left them.

**The agency script found two more scene and decision problems:**
- **An invitation moved people.** "Come with me to the bonfire at Crandon Park" (pure dialogue) sent Bonnie and Maddie to Crandon Park while Eric stayed at the stadium. The prompt's rule 6 (only narration places anyone) is now enforced in code: a message with no narration changes nothing and costs no call, and a new place must be named in the narration unless it's a place already in the scene.
- **Skipping recovery and curfew was "routine".** The significance examples were all crime and danger. "Skipping work, training or another duty" and "breaking a rule they live under" are now significant examples. After the fix: Bonnie refused (medium), Maddie firmly refused ("breaking team rules undermines fair play").
- **Every later message counted as a push on that decision,** for everyone. "Maddie, your recovery scores…" added +8 tension with Bonnie too, and "Bonnie, apologize to Maddie" was filed under the bonfire, so the apology (one of Bonnie's hard lines) never became a decision. Now a message that opens by naming someone pushes only them, and a proposal about something else (no shared meaningful word) is a new decision, not a revisit.
- **Persuasion outcomes weren't reached live.** The arguments the script tries didn't move anyone (Maddie started at "firmly refuse"), so convinced, reluctant and pressured are covered by the offline tests only. "Dug in" works: pushing after a firm no added tension each time.

**Second long run, with the scene and decision fixes: every turn got a reply,** in the right place. Bonnie, Maddie and Malik followed Eric to the training room, The Rat and the film room.

**What the second run showed:**
- **Private facts:** the secret guard fired 5 times, correctly: Bonnie ("My ankles are fine"), Maddie twice ("limping" in front of Eric), and Malik twice ("checking if any agents decided to stop by", "calling an agent"). Malik's draft talk stayed hidden all run. The ankle did not: from turn 6 it became the scene's running joke ("Your ankle clicks loud enough to be heard in Miami Beach"). The guard let that through because Bonnie's own narration had shown her taped ankle a message earlier, which counts as raised. Sam and Coach (voiced by the narrator) then ordered Eric to "log the click".
- **Whose fact (error 10): still happens.** Maddie: "less exciting than my ankles", "I'm done hiding my ankles" (a walk-on run), "wrapping her own ankle" (an agency run). Memory recorded "Bonnie's left ankle is taped" (it's her right).
- **Promises (error 9): better, not solved.** Before the fix, "Maddie refused Eric's request to cover his shift" was stored as a promise and then "broken". Now a promise note must say someone promised, and not that they refused. Two real promises from Maddie ("I'll call your odds on that bet") were then marked broken a scene later with no reason.
- **Priya (error 7):** answered 3 of 4 questions ("Not always. Today's just the baseline noise."). Her new "log it now" voice line was paraphrased as a brush-off in the first run, so it was replaced with an answer-shaped line.
- **Who answers:** "Priya, what did Coach say…" was answered by Coach, and "Coach, do you want the GPS numbers?" ended with "she is not an AI character". Main characters spoken to by name were often skipped: "Maddie, nice pass" got Bonnie first, and "Bonnie, the numbers have you three percent down…" got Maddie and Malik, never Bonnie. **Fix (`turn_router.py`):** when the user opens a line by speaking to someone by name, the first pick is that person (or the narrator in their voice). The model call still sets intensity and focus.
- **Echoes:** Maddie repeated a reply from ten messages back word for word. The 8-message window counts Eric's messages too. The speaker's own last 4 replies are now checked whatever the window. An echo cut that took both ends of a quote also left "To Carter?" without its quote marks, so it read as narration; fixed.
- **Relationships: labels are the weak point.** Eric's neutral lines were labelled "mocked" (offering to log her injury, reading out her sprint numbers). In the agency runs, "Eric asked Bonnie to apologize" became kept_promise (+12 trust), and "Bonnie leaned on Malik" became defended (+20 trust from Malik, and +10 from Maddie as a witness).
- **Repetition across a scene:** one motif takes over a scene ("glitter", "the click", "spreadsheet"). Maddie picks up Bonnie's "babe".
- **`/evolve`:** the suggestions were earned and in voice, and each one touching the ankle carried the new "? check" caution. Maddie's suggested hard line ("letting anyone log Bonnie's ankle click without Maddie knowing first") is overreach, the kind you'd reject.

**Walk-ons (error 16), 3 runs:** "the defender from earlier" was reached again in 3 of 3. One of 9 walk-on turns lost its only spoken line, because clean-up dropped a line where Jess named herself ("ask Jess Alvarez"). One `/continue` made a second freshman instead of reusing the first. Hooks were used in 1 of 3 runs.

**Final check after all fixes** (`live_supporting_cast.py` and `live_agency.py`, one run each):
- Lines opened with "Priya, …", "Coach, …", "Maddie, …" and "Bonnie, …" all went to that person.
- Priya answered 2 of 2.
- The apology demand became its own decision (#2, Bonnie: firmly refuse).
- "Maddie, your recovery scores…" pushed only Maddie, and "Just say sorry" added tension only on the apology.
- The secret guard caught 3 slips (Bonnie "before the ankle actually gives out", Maddie and Malik "limping").
- Still wrong: "Eric asked Bonnie to apologize" was labelled kept_promise again (+12 trust), the same mislabel as before. It's reproducible, which makes it a good first case for task 8c.

**Tests:** 405 offline tests (up from 385): the scene guards, scene headers and time skips (`test_story_features.py`), push targeting and new-versus-revisit (`test_agency.py`), callers by name (`test_router.py`), the own-echo window and quote repair (`test_voice_and_echo.py`), and refusals filed as promises (`test_memory.py`).

## Task 8c: simpler relationships, motif loops, promise evidence (Dec 6, late evening)

**Why:** the code wasn't bloated, but each turn makes about ten model calls, and the relationship call was the least reliable. A 22-type catalog gave a 9B model room for near-misses, and witnesses multiplied every wrong label by three.

**Relationships (`relationships.py`):**
- 12 event types instead of 22, built for a team that competes: helped, praised, impressed, teamed_up (both views change), beat_fairly, opened_up, teased, flirted, apologized, mocked, rejected, betrayed. Old names the model still returns map onto them (`humiliated_publicly` is `mocked` at matters 2); `kept_promise` is dropped.
- Witnesses react only to a public event that matters 2.
- At most 4 events per batch. The prompt says a request, order, suggestion, question or stated number is no event, and "mocked" needs a real edge.
- The model's own reason is checked: "Eric told Bonnie to apologize" as a reason means a request, so the event is dropped. Without this, the replay below gave "Eric helped Bonnie" 10 times in 10, with the rule in the prompt.

**Promises (`memory.py`):** kept or broken needs "evidence", words from the scene that bear on the promise (most of its key words appear in the messages, and at least one is a word of the promise itself). Otherwise the promise stays open. A settled promise moves each AI promisee's view of the promiser: kept trust +10, broken trust −12 and warmth −4, saved with the batch's snapshot so undo takes it back.

**Motif loops (`motif_guard.py`, new):** before each reply, content words used in 3 of the last 8 AI messages go into an "OVERUSED LATELY" note in the prompt. Names, places, the premise, the user's own recent words and common words are exempt, and a word from the speaker's own card needs 4 uses (Maddie may mention her spreadsheet, not in every line). No model call.

**The ankle leak (error 31):** the real path was memory, not the guard's "raised" rule. Bonnie's narration ("hiding the stiff angle of her right ankle") became the memory "Bonnie has a stiff right ankle", known by everyone present, and the secret guard counts memory knowers as insiders. Now a memory touching a private fact that nobody said out loud keeps only the people already in on it, plus Eric if his own lines mention it.

**Walk-ons (error 16):**
- The dropped line wasn't about her own name. Jess's `"…ask Jess Alvarez," she says.` came right after narration about Eric, and the voice check read "she" as Eric. It now checks the pronoun fits the person.
- A walk-on of the same role who already spoke since your last message comes back on `/continue`, instead of a new one.

**Replays (qwen3.5:9b, 32k):**
- `replay_events.py`, 8 runs: Eric's jab at Bonnie and Maddie's dig at Eric, every time; Eric's praise of Maddie not mislabelled.
- A new apology batch ("Eric: Apologize to Maddie" / Bonnie: "Sorry, Carter" / Maddie sets up a drill), 7 runs: before the request check, "Eric helped Bonnie" plus "Bonnie apologized to Maddie" every time; after it, only "Bonnie apologized to Maddie". No kept_promise in any run.

**Error 10 (whose fact):** no new guard. It's a meaning problem caused by the ankle's weight in the pack: three cards, three private facts and a hook. Task 8d in ROADMAP.md proposes keeping only Bonnie's fact and adding competition hooks.

**Long play (`live_long_play.py`), stopped at turn 21 of 36:** Ollama hit "CUDA error: out of memory" because GTA V was running on the same GPU; later calls ran at about 1.5 tokens a second. What the 21 turns showed:
- Every turn was answered.
- Motif loops per turn, against the previous 36-turn run: "click" 0.92 → 0.05, "spreadsheet" 0.42 → 0.14, "glitter" 0.92 → 0 (it may simply not have come up), the ankle 0.83 → 0.38. "babe" 0.64 → 0.52, all of it Bonnie's own (it's in her speech style); Maddie no longer copies it.
- The secret guard caught one slip (Maddie). The ankle memories went to Bonnie, Maddie and Eric only: Maddie is in on it, and Eric's own lines asked about it.
- **Found:** 12 of 13 relationship events were "mocked" at matters 1, mostly rivals' banter. That would slowly sour every relationship in a story about rivals. The prompt now files trash talk between rivals or teammates as "teased" (or nothing), keeping "mocked" for put-downs meant to sting. **Not yet rechecked live.**
- **Found:** "Eric asked Bonnie to promise she would ice her ankle tonight" was stored as a promise. A note saying someone asked, told or urged another *to promise* is now an event.
- Witnesses never fired (no event mattered 2), so no wrong label spread to the room.

**Tests:** 422 offline tests (up from 405).

## Task 8d: Pitch Rivals rebalanced toward the rivalry (Dec 6, late evening)

**Pack changes:** only Bonnie carries the ankle now (her card and one private fact). Removed: Maddie's and Malik's "noticed" private facts, Maddie's ankle secret (now: she rates Bonnie as the best she's played with, and keeps a notebook on her from film), Malik's ankle note and "watched her limp" knowledge (now: he comes to her games, and has seen that their best stretches came when Coach played them on the same side), and the student trainer's "sees who limps". The injury-log hook became five competition hooks: the split captain's armband, the tied GPS sprint leaderboard, Friday's pair-graded game, an FSU podcast jab at both, and a joint Volta skills video. Author notes say how Maddie and Malik would act if they learn about the ankle in play.

**Long play, all 36 turns** (rebalanced pack, banter rule, GPU free this time):
- Every turn was answered.
- The ankle: 13 mentions (0.36 a turn, from 0.83 two runs ago). Eric's own scripted turn 8 raises it ("You were favoring your right side"), so it comes up legitimately. Malik never mentioned it in play. Maddie did 4 times: once as her own ("Don't worry about my ankle", error 10, once in 36 turns), and three times mocking Bonnie's ankle in front of the team.
- **Found and fixed:** the secret guard only checked people in a fact's `known_by`, so removing Maddie's "noticed" fact took her out of it. Now someone not in on a fact is checked too, but only with its owner in the scene and only when the sentence aims a key at her ("your ankle", "that ankle", "Bonnie's ankle"). All three of Maddie's public jabs match. **Not yet rechecked live.**
- Relationship events: 16 mocked, 4 teased, 2 praised (mocked 73%, down from 92%). No competition events (`teamed_up`, `beat_fairly`, `impressed`), because the script's 36 turns were written for the old pack: none of them sets up a competition scene, and the new hooks only reach play through walk-ons. The armband showed up in narration.
- Repeated words per turn: "click" 0.11, "glitter" 0.06, "spreadsheet" 0.19. "babe" 0.5, all Bonnie's own.

## Long play rewritten around competition (Dec 6, night)

**Script:** `tools/live/live_long_play.py` now has 38 turns across six competition scenes:
- the tied GPS sprint leaderboard and a sprint;
- Friday's pair-graded game and a suggested play;
- the training room (Eric sees Bonnie favoring her leg, says "promise me you'll ice it", and Maddie walks in);
- Malik at the fence ("better together or apart?");
- the home opener (the split armband, an assist, the FSU podcast in the tunnel);
- the Volta shoot, then the Durham hotel room.

**Run 5 (before the fixes below):**
- Events: 11 mocked and 3 teased, again with no competition events.
- When Eric's narration says "Bonnie's cross finds Maddie, who scores", the events call still read only the dialogue. Changing the prompt rules didn't help, and neither did a new example. Thinking mode did report the outcomes but took about 84 s a call and ran past the token limit.
- A coach's line-up and a sponsor shoot that Eric passed on were taken as Eric's own significant proposals. Four were refused.
- "Promise me you'll ice it" was stored as Eric's promise.

**Fixes:**
- **Outcomes call** (`relationships.detect_outcomes`, about 1 s, json, no thinking). It runs only when the user's narration names someone in the cast. It reads that narration plus the line before it and returns only `beat_fairly`, `teamed_up` and `impressed`, with the actor named in the narration. Its results go first, then the main events (deduped, max 4). Scored 14 of 14 on sample lines. A narrow question gets the 9B model's full attention, where a long rule list doesn't.
- **SCENE lines:** the user's narration reaches the events call as `SCENE` entries, so "Eric passes to Maddie" isn't read as something Eric said.
- **Events prompt example:** changed to `teamed_up` and `teased`, with a note that the names in it only show the format (the old example's types were copied).
- **Promises:** "promise me…" or "swear to me…" from the person who'd be the promiser, without an "I'll" or "I promise" of their own, no longer counts as their promise (`_ASKED_FOR` / `_GAVE` in memory.py).
- **Agency:** something already decided or set up by someone else in charge (a coach's line-up, drill or rule, a referee, a sponsor), or a match or drill already under way, isn't a proposal. Neither is Eric passing it on.

**Run 6, all 38 turns, every turn answered:**
- **Events:** 3 teased, 3 teamed_up, 2 mocked, 1 beat_fairly, 1 rejected, 1 praised. Mocked dropped from 11 to 2, and competition events now come up (4 of 11). Teasing is the rivalry's banter. So most events come from competing, though only 4 of 11 are strictly competition types.
- **Bonnie and Maddie warmed through competing:**
  - Bonnie toward Maddie: warmth −40 → −22, respect 75 → 93.
  - Maddie toward Bonnie: warmth −40 → −25, respect 40 → 52.
- **Decisions:** 17. Most setups are routine now. The armband swap and the Volta shoot were still taken as Eric's significant proposals and refused (both softened later). Down from 4.
- **Promises:** "Bonnie promises to ice her ankle" became a routine decision, not a wrong memory. One real promise was kept ("Maddie promised Eric she would not drink his water").
- **The ankle:** 19 lines in 38 turns, mostly Bonnie narrating her own tape.
  - Maddie mentions it only with Bonnie present: in the training room, where she inspects it herself, and once later in the same room. Ankle memories are known by Bonnie and Eric only.
  - One Malik line ("too lit for a close-up of her ankle") wasn't caught. The guard's pointing words are "your / that / Bonnie's", not "her".
- **The secret guard** caught one Bonnie slip.
- **Small glitch:** one narration line had Maddie grab "Maddie's" bottle.

**Tests:** 427 offline tests.

## Phase 5: Style and model training
- **Example-based tuning (ongoing):** write example turns per story pack and refine them with `/reload` and `/retry`. Include refusals and negotiations, and one example per main character.
- **Keep good turns:** a `/keep` command saves a turn you like, or your own rewrite of it, to a training set. This is cheap to add early, so the set grows while you play.
- **Regression scenes:** a fixed set of test scenes rerun after every style change, so changes can be compared side by side. This includes the character pressure tests from CHARACTER_FORMAT.md.
- **Fine-tuning (optional):** once a few hundred kept turns exist, and only if prompting and examples stop improving the style, train a LoRA adapter on them outside Ollama. Load it through a Modelfile `ADAPTER` line. Check GPU memory before committing to this.
- **Model choice:** compare a larger model against `qwen3.5:9b` if the hardware allows. A larger context window also eases the memory budget.

## Phase 6: Web UI or desktop app
- A local web server (for example FastAPI with WebSocket streaming) on top of the existing event-based engine. The same app can be wrapped as a desktop window later.
- Streaming text as it generates. This needs a small engine change.
- A story and thread picker, plus buttons for undo, retry, fork and continue.
- Side panels for scene state, open decisions, the relationship matrix (with recent reasons) and each character's mood and arc changes.
- An editor for story packs: characters, style and example turns.
