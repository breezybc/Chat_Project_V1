# Build log

The detailed record of what was built in each phase, why, and what live runs showed, up to Dec 7. It was the body of ROADMAP.md until the Dec 6 cleanup. **For what's next, and for current errors, see [ROADMAP.md](ROADMAP.md).** The "Next", "Status" and "Housekeeping" notes below are kept as they were on Dec 6, and ROADMAP.md supersedes them.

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
| Relationships | Directed (A→B is separate from B→A) and multi-dimensional: trust, warmth, respect, optional attraction, familiarity, tension. The model labels what happened; Python checks each label against the words (the quote must be in the messages; unclear readings count half) and does the arithmetic. Prompts get words, not numbers. Only the AI characters' views are tracked, never the user character's feelings. See [RELATIONSHIPS_AND_MEMORY.md](RELATIONSHIPS_AND_MEMORY.md). |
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

## Dec 7: the model reads, Python decides (router and scene tracking)

**Review first (no code).** By the roadmap, phases 0 to 4.3 and card edits are built, with 427 offline tests. The Dec 6 fixes are done, and task 1 (commit and push) is still the most urgent item. The question was whether the turn router and the scene manager should become deterministic Python. The answer was a hybrid: the model keeps the judgement (what a moment is, who it is aimed at, how big it is, what a narration says happened), and Python makes every decision that can be checked. Two reasons:
- **Cost.** The router made one call per speaker slot (up to 3 a batch) plus retries for END and invalid picks. Each call read about 4k tokens, and only the first call's ratings were used. The scene call ran after every message with any narration.
- **Most Dec 6 router fixes were already Python overriding the model:** the name-call rule, the END re-ask, and the `directly_addressed` check.

**Decision: "no location" now means "not here", once the user is somewhere.**
- Before, a character with no location counted as present wherever the user was. That made anyone unplaced follow the user into every scene. After a time skip, it put the whole cast in the next scene; it was behind error 14 (memories credited people who weren't there) and error 21 (Malik "present" only because he had never been placed).
- Pure "unknown = absent" would break story openings ("*I walk into the cafe.* Hi!" would get no reply). So:
  - While the user's own location is unknown, everyone is in that one unestablished scene, as before.
  - When the user's location is first set, everyone from that scene comes along, unless the narration says the user is alone.
  - After that, an unplaced character isn't in the user's scene. They can still be called by name, and they join when they answer, when the narration shows them there, or when they arrive.
  - Leaving without a destination, and a time skip that doesn't place someone, leave them unplaced.
- **Old saved threads:** snapshots now carry `"version": 2`. Loading one without it puts unplaced characters where the user was, which is what the old rule meant. Undo, retry and fork restore snapshots exactly as before. `memory.present_at` follows the same rule, with the same fallback for old snapshots.

**Scene manager (`scene_manager.py`).**
- **The model lists events, it doesn't set state.** Each event has `who` as written ("Bonnie", "I", "we", "she", "the two of them"), its guess at `names`, a `kind` (`arrive`, `leave`, `present`, `silent`, `unavailable`, `available`), a `place` and a `quote`. A worked example covers a time skip with "the two of them".
- **Python decides who an event concerns** (`resolve_who`):
  - A name counts only if the narration names that person.
  - "I" is the speaker. "We" is never the speaker alone.
  - For "she", "they" and "both", the model's names are kept only if each person was in the scene and fits the card's `pronouns`. A count must match.
  - The existing checks stay: a new place must be named in the narration; spots in a room aren't places; only the user moves the user; frozen characters stay.
- **Order:** the speaker's own events first, then the user's scene header, then everyone else's, so "here" is where the speaker is now.
- **Fewer calls:** narration with no movement, place or participation word, no known place, and nobody unplaced named skips the model call. Most character replies ("*Bonnie smirks.*") skip it.
- The old `{"updates": [...]}` shape is still read, in case the model falls back to it.
- **New `present` kind:** fills in an unplaced character shown in the scene. It never moves someone recorded elsewhere; that needs `arrive`.
- **Header fix:** a first sentence with a subject pronoun ("*She storms out to the parking lot.*") is an action, not a scene header. Before, the user could be moved there.
- `describe()` is now readable text ("- Taylor: location not established (not with Eric; can answer only if called by name)"). The router, the characters and `/scene` see that instead of raw JSON.

**Turn router (`turn_router.py`).**
- The model's call reads the moment and returns `event`, `addressed` (as written), `concerned` (most reason first), `intensity`, `focus`, and `walk_on` / `walk_on_name`. It no longer names a speaker.
- **Python picks the first speaker:**
  1. A line opened with a name.
  2. Whoever the message speaks to, checked against its words. Someone elsewhere or silent must be named in the message. "You two" and "both of you" get both answers; "everyone" gets one.
  3. The `concerned` list.
  4. If the user said something out loud that nobody answered, typed `/continue`, or the story stalled: whoever the moment concerns most, then whoever spoke least lately, preferring characters with goals when stalled.
- **Later picks:** the rest of a "you two" group, anyone the last reply asks by name, then the rest of `concerned`. Otherwise END.
- **One reading per batch.** With `/think` on, the moment is read again before each later pick, and a side character asked something by the last reply may answer. The router call itself never uses the model's thinking: a thinking JSON call took about 84 s on Dec 6.
- **Gone:** `directly_addressed`, the END re-ask and the invalid-pick retry. Python can't pick someone who can't speak, and it never leaves a spoken line unanswered while someone is present.
- **Found while doing this:** the router got the user's message with its asterisks stripped. So a narration-only message counted as speech, and the Dec 6 END re-ask fired on those too. The router now gets the narration in asterisks.
- The walk-on cue hint now asks the model to put the recent walk-on's name in `"addressed"`. The side-character note now says to leave `"concerned"` empty only if nobody has a reason to react.

**Other files.**
- `conversation.py` passes the cast's pronouns to the scene manager, the off-screen place as `here`, and `recent_speakers`, `last_reply` and `think` to the router.
- `llm_client.py`: the scene call's budget went from 400 to 500 tokens, because events quote their words.
- `main.py`, `README.md` and `SCENE_TRACKING.md` are updated.

**Tests: 448 offline, up from 427.**
- New `tests/test_scene_events.py`, with 17 tests: when the model is asked, names the narration doesn't support, pronouns and counts, "we", frozen characters, leaving, `present`, the first location, joining, time skips, old snapshots and memory.
- `tests/test_router.py` is rewritten for readings: name calls, side characters, off-scene calls, always answering, `/continue`, "you two", reply questions, one reading per batch, thinking, and cut-off JSON.
- Engine tests that scripted speakers now go through a fake reading. Tests that encoded the old rule were changed to the new one: the time-skip test, the fork test (now "*We walk to the park.*"), and the narrator tests.

**Live battery.** `tools/live/live_scene_battery.py` builds version-2 states, takes card pronouns, accepts `False` for "must end up unplaced", and has six new cases (22 in all). `tests/live_scene_battery.py`, an older copy that had drifted, now only runs that file and can be deleted.

**Follow-up: someone leaving while another sleeps.** Eric asked for a check of "*Bonnie leaves the room while Maddie is sleeping.*": Bonnie should be recognised as gone, with no location unless the narration names one.
- Scripted against the scene manager, it worked when Eric narrates it. It also worked when the model names the room she left as the "place", and with a named destination (the lobby is kept).
- **Bug found:** when Bonnie narrates her own exit ("*Bonnie slips out of the room while Maddie sleeps.*"), the new "a speaker joins the scene" rule put her straight back in the room. That rule now skips a speaker whose own message moved them.
- Maddie asleep is `unavailable`, as the prompt already says for "asleep". She stays in the room, can't be called by name until narration wakes her, and doesn't count as hearing what's said (memory and the secret guard).
- A new offline test covers both narrators. Two new battery cases check it live: Eric narrating, and the character narrating their own exit.

**Live runs (Dec 7, on Eric's machine, qwen3.5:9b).** Run through a Remote Control session; outputs are in `data/live_runs/` (`dec7_*` for the first pass, `dec7b_*` for the rerun).
- **First pass, before the fixes below:** scene battery 39/60, Bonnie-leaves set 18/27. The long play answered every turn: 31.6 s a turn; 38 router calls (6.5 s mean) and 52 scene calls (1.9 s mean).
- **Fixes after the first pass:** "place" for a leave is where they went, never the room they left; "stuck at work" is an arrival, not unavailable; the speaker's own name counts for their "I"; "present" somewhere else is an arrival; nobody named is brought along on the first location.
- **Rerun:** scene battery 51/66, Bonnie-leaves set 18/27. Same-every-run failures, so the cause was read from the model's raw output (`data/live_runs/scene_probe.py`) and a long play with every scene event and router reading logged (`data/live_runs/long_play_scene_log.py`).
- **What the raw output showed, and the fixes (offline only so far):**
  - The model often leaves "place" empty when the words name it ("walk into the kitchen", "drag him out to the parking lot"). Python now takes the destination from the event's quote, and a room keeps its building ("Apartment / Kitchen").
  - "Heading for the door" and "kicks the bag back toward the door" came back as leaves. A leave toward a door or window, or to a spot in the room, is now no move.
  - For "*I pull the blanket up over Maddie… and slip out*", the model wrote "Bonnie" with a quote that has no "I", so Python rejected it. The speaker's name now counts when their narration says "I" anywhere. "*I ease the door shut behind me.*" didn't trigger a scene call at all; door, slip, sneak and "behind me" are cue words now.
  - Next to a leave, the model leaves out who is asleep. Python marks someone the narration says is asleep ("who's out cold", "while Jordan sleeps") as unavailable when no event says otherwise.
  - **The big one, from the long play log:** the model reads a scene header as "present, here" or nothing, so Eric was never placed until turn 17, and everyone counted as together until then. At turn 17 his first location then dragged Bonnie and Maddie from the training room out to the parking lot fence. "*Saturday, the home opener.*" and "*Monday, the Volta shoot.*" changed nothing, so Malik from the fence stayed in both scenes. Python now reads the header itself: time phrases and place phrases separated by commas. The people the message names come along (or, if it names nobody, "both of them" brings Eric's company), nobody else follows, and a weekday is a time skip.
  - Router (Eric's presence check 1): someone off-scene answered whenever the reading said "addressed" and the message mentioned them. They now need a call by name or a contact in the narration ("*I text Taylor.*").
- **Tests: 453 offline.** New: the live patterns, an own exit past someone asleep, "asleep" only when the narration says so, a replay of the long play's headers with the events the model actually returned, a header that says someone is away, and mentions versus calls in the router. Two new battery cases (24 in all): a weekday header, and Eric moving alone.
- Eric's four presence checks are ROADMAP task 14, and plausible placement after a time skip (`process_time_skip`) is task 15.
- **Verification run (Dec 7, afternoon, outputs `dec7c_*`):** scene battery **72/72** (24 cases × 3), Bonnie-leaves set **27/27**, and all nine probe cases came out as intended ("heading for the door" is read as a leave, and Python keeps Alex in the room).
  - The long play (38 turns, 18.6 min, no errors) placed Eric from turn 1, and the scenes stayed apart. In the training room it was only Eric and Bonnie until Maddie walked in. At the fence, Malik (named) was the only one who joined Eric. Malik dropped out of the scene at each time skip.
  - **One miss, fixed offline:** at the home opener (and the Volta shoot), Bonnie and Maddie weren't brought along, although the header names them. The armband swap was a refused significant proposal, and refusal freezes everyone involved for that message, location included. A header sets the scene rather than moving anyone, so it now brings frozen characters along too. One knock-on: at turn 25 Bonnie, still recorded in the training room, narrated stepping out of it.
  - Because of that miss, five turns went unanswered (20, 22, 24, 28, 29), with nobody in Eric's scene, and the `/continue` at turn 21 ran off-screen in the training room. At turn 20, "Armband swap. Bonnie, your half, your lead." also didn't count as calling Bonnie, because a call had to open the line. A name now counts when it opens any sentence. Both fixed, with tests.
- **Final long play (Dec 7, `dec7d`):** all 38 turns answered, no turn with nobody in Eric's scene, 20 min (about 31.5 s a turn). Every header placed Eric and the people it names. Malik dropped out of the scene at the Friday game, the home opener and the hotel, and Bonnie and Maddie were at the home opener and the Volta shoot despite refusing both proposals.
  - **One misread left:** at turn 33 Maddie's "*kicks open her own side of the door, treating the hallway like a personal runway*" came back as arriving in the hallway. She then dropped out of the hotel-room scene, so "each of you" at turn 35 got only Bonnie's answer. An idea for later: a new place has to appear in the event's own quote (here the quote was only "kicks open her own side of the door").

## Dec 7 evening: Python decides more (places, presence, relationship checks)

**Ask (Eric):** rely less on model calls for basic decisions. Python should decide a character's presence and whether a location string matches a place already on record, and lay a foundation for a `perception.py` (the model reads what the narration says happened, Python decides who perceived it). Don't code `perception.py` yet. Python should also check each relationship event after the model labels it, store the sentence that supports it and whether the reading is ambiguous, and then apply it. **No tests were run for any of this, by request** (only `py_compile`). The tests to run and write are ROADMAP task 16.

**Where the time goes (Dec 7 long play, 38 turns, 242 calls, 1,200 s):**
- character replies 44%;
- router 21%;
- agency 10%;
- scene 8%;
- relationships and outcomes 7%;
- memory 6%;
- character cards 4%.

The basic decisions (who's present, which place, who saw it, the arithmetic) were already Python or never needed a call. What remains is reading meaning, which Python can't do reliably. So this work makes Python decide more and check the model, rather than cutting calls. Ideas that would cut calls are listed under "Not built" below.

**Places (`presence.py`, new).**
- Labels are normalized before any comparison: case, curly apostrophes, "&", punctuation and a leading article don't matter, so "The Rat" and "the rat." are one place.
- `match_place` finds the recorded label a string means, in three tiers:
  1. exact once normalized;
  2. the same place (a bare room name gives the full label; a building gives the recorded words);
  3. the main word ("the stadium" gives "Cobb Stadium").
  Guards: the main word must be the label's last real word, so "the park" doesn't become "Park Street Café", and a possessive must match, so "home" never becomes "Bonnie's Home". With two locker rooms on record, the one in the same building as the scene wins; otherwise there's no match.
- `resolve_place` gives the label to store: the recorded one, the recorded building plus a new room ("Cobb Stadium / Tunnel"), or the text tidied as a new place ("the parking lot" becomes "Parking Lot").
- `scene_manager.py` uses it in `match_location` (now over every recorded label, rooms included; before, a room hidden behind its building in `known_locations` couldn't be matched), the new `resolve_location`, `_place_for`, the room-in-a-building rule and the header placement. Before, the raw string from the model was stored, so "Locker Room", "the locker room" and "locker room" could all be on record at once.

**Presence (`presence.py`).**
- `presence(scene_state, user, focus_location)` gives each character a status with what it allows:
  - here: perceives, speaks, can be called;
  - silent: perceives, can be called;
  - unavailable: none of these;
  - elsewhere and unplaced: can only be called by name, and not off-screen.
- `perceivers()` lists who sees and hears the scene.
- `SceneManager.eligible_characters`, the new `presence()` and `perceivers()`, and `memory.present_at` all come from it now, rewritten to give the same lists as before (this hasn't been tested yet).
- It works on any saved scene state, so who perceived each past message can be worked out from the snapshot saved with it. That's the foundation for `perception.py` (ROADMAP task 17).

**Relationship events: the model reads, Python checks, then applies.**
- **The call** now asks for `"quote"` (the exact words that show the event) and `"ambiguous"` (could the words fairly be read another way?), and no longer asks for `"public"`.
- **`evidence.py` (new)** finds the sentence behind a quote, comparing content words on their first five letters. It also flags a "not" the quote left out, a question, a suggestion, and words that keep something from the room (whisper, text, "alone with").
- **`Relationships.verify`:**
  - It drops an event whose quote isn't in the new messages.
  - It stores the supporting sentence, whose message it's in, and whether it's narration.
  - It marks the event ambiguous when:
    - the model says so;
    - the words only partly match;
    - someone other than the actor says it;
    - Eric's narration is credited to Eric without naming him or saying "I" (the Dec 6 problem);
    - the quote leaves out a "not";
    - an act is only asked about or suggested;
    - the same words were also read as a clashing type (teased and mocked). Then the second reading is dropped.
  - An event with no quote is checked by its reason. If nothing matches, it's kept as ambiguous rather than dropped.
- **Applying:**
  - Ambiguous events apply at half strength (`AMBIGUOUS_SHARE`) and never move witnesses.
  - A whisper or a text is private.
  - The target's view changes only if the target perceived the message the event came from (error 35).
  - Witnesses are whoever perceived that message, so silent characters now count, and someone who walks in halfway only sees what comes after.
  - Outcome events from Eric's narration keep full strength, with that sentence as evidence.
- **Kept:** the last 20 checked events, in the relationship state, so undo, retry and fork restore them. `/relationships` lists them as "Recent events", and `/debug` shows each event's evidence, its ambiguity reasons and the dropped events. `tools/live/live_relationships.py` prints the same.

**Teasing or mocking: Python decides (later the same evening, also untested).** In the Dec 6 runs, 73 to 92% of events were "mocked", mostly rivals' banter, which would sour every relationship in a story about rivals. The prompt fix brought it down to 2 of 11 once, but that rests on the model's reading.
- **The model** still spots the jab. It now flags a `sore_spot` (the words touch what the target fears or hides), and when it can't tell, it is to choose "teased" with `ambiguous` true.
- **Python** (`_settle_banter`) weighs what the messages show around the jab:
  - Signs of an edge:
    - the target is stung in a later line (flinches, goes quiet, "not funny"): counts 2;
    - a sore spot, meaning the model's flag, a key of a private fact about the target ("your ankle"), or two words of one of their fears: counts 2;
    - a cutting delivery (sneers, "laughs at", "in front of everyone"): counts 1.
  - Signs of fun:
    - the target takes it in good part (laughs, grins back): counts 2;
    - a grin or a laugh in the delivery: counts 1;
    - a pair who already get on: counts 1.
  - Rivalry alone is not an edge.
- **The rules:**
  - "mocked" with no edge is held as ambiguous (half strength), or read as "teased" when there's fun.
  - "teased" that stings or hits a sore spot is read as "mocked".
  - "mocked" keeps matters 2 only on a sore spot or a visible sting in public, and teasing is never 2.
  - A relabelled reason gets "(in fun)" or "(with an edge)", so the character's "Recently" line matches.
- `Relationships` now takes the story's private facts, for the sore spots.

**Relationship changes that show.**
- A view moved by a day's events now says so before a band changes: "warming to them lately", "cooling on them lately", "more" or "less impressed by them lately" (8 points in an in-story day). Before, +8 trust changed no words, so only the "Recently" line showed it.
- A speaker's feelings block, and who hears a secret, now cover everyone who perceives the scene, silent characters included (before: only characters free to talk).
- Duplicates: an event re-reported from the earlier context is dropped, because its quote isn't in the new messages.

**Pitch Rivals: the rivalry first, the ankle a slow-burn secret** (Eric).
- Bonnie's personality no longer names her ankle: she deflects "how she's holding up" with a dig at Maddie. Before this, the card itself put the ankle in front of the model every turn.
- The ankle is now her last secret. That secret and the private fact say it comes and goes: rest and real treatment would let it heal, and hard matches and playing through it make it worse.
- A new outline line frames the season as rounds of Bonnie against Maddie.
- Sam's and the student trainer's injury lines became rivalry and data lines.
- The author notes describe how it gets better or worse in play: through narration, memory and `/evolve`, and later through character state (task 10).
- Not run live yet (ROADMAP task 8d).

**Router shortcut** (Python picks the speaker for a one-to-one line): Eric doesn't think it's needed unless turns feel slow. It's written up as optional ROADMAP task 18.

**Not built; proposed to Eric:**
- **A router shortcut.** When Eric opens a line with exactly one present character's name, Python could pick them without the router call. That saves about 6.5 s on those turns, but loses the reading's intensity and focus and any second speaker.
- **An agency pre-filter.** Skip the decision call when the message has no proposal, plan or time words. But the call also detects time skips, so it would need care.

## Dec 7 late evening: perception.py, who perceived what (ROADMAP task 17)

**Ask (Eric):** complete `perception.py` from his "perception.py development guide" (Dec 7), and improve on the guide where it could be. He first chose to run only the perception tests, then said normal testing resumes (the whole offline suite). How it works now, and each change from the guide with its reason, is in [PERCEPTION.md](PERCEPTION.md).

**Built, in the guide's order:**
1. `perception.py`: the rules table as data (`RULES`, `NARRATION`, `EAVESDROP`), `audience()`, `same_room()`, `same_building()`, `perceive()` (delivery, recipients, noise and audience for one message), `view_for()` and `describe()`. No model calls.
2. Schema 7: a `perception` column on each message, filled when it's saved (`storage.add_message`, `update_perception`) and copied by `/fork`.
3. Each character's transcript comes from `view_for()`. The narrator gets the user's view.
4. Memory knowers per message (`memory._note_knowers`): the people who saw or heard the messages a note is about, depending on what it matches. The model's `known_by` can only narrow them.
5. Rooms and doors: `places.py` and `story_pack.load_places` (a pack's `places.json`), scene state version 3 with `"rooms"`, door changes and eavesdropping read from the narration by Python, and `describe_for()` for each character.
6. Delivery: word lists, calls by name, replies in the channel they answer, and the router reading's new `delivery` and `to` for the user's message (from the reading the batch already makes).
7. Who the router may pick (who heard the latest message), the secret guard per listener, relationship witnesses (eyes for narration, ears for speech), a "WHO CAN HEAR YOU" note in the turn prompt, and the echo guard's already-said list.
8. `/pov` (Eric's decision: his view, with cut-aways in full), saved per thread. `/debug` prints each message's delivery and audience, and `/scene` lists door states.
9. Seven apartment cases in `tools/live/live_scene_battery.py`.

**Tests:** `tests/test_perception.py` has 60 tests, including every test from the guide. The whole suite passes: 513 tests. It was also the first run since the Dec 7 evening round (ROADMAP task 16, step 1). Tests updated:
- `test_persistence.py`: the engine now reports a "perception" event before routing.
- `test_scene_events.py`: an old snapshot loads as version 2, with no rooms.
- `test_context_and_relationships.py`: the two updates task 16 expected (quotes on the fake events).

**Fixed along the way:**
- An unplaced character called by name couldn't hear the call (the time-skip test caught it). They now hear a call by name, answer and join.
- A text or phone reply from someone elsewhere no longer brings them into the scene.
- "Slips out to the kitchen" no longer counts as the kitchen's door.

**Not run live yet** (ROADMAP task 17). The behaviour changes to watch are listed there and in PERCEPTION.md.

## Dec 7 night: the remaining offline tests (ROADMAP tasks 14, 16, 17)

- **New tests, all passing (568 in the suite):** `tests/test_presence.py` (22), `tests/test_relationship_checks.py` (29) and 4 in `tests/test_secret_guard.py`.
- **Errors they found, both fixed:**
  - The secret guard flagged someone else's body part: "Maddie's left ankle", "Maddie, rest that ankle" and "her ankle" about Maddie all counted as giving away Bonnie's secret. `secret_guard.py` now skips a key that belongs to someone else (a possessive name, a her/his/their that points at someone else, or a vocative naming someone else). It gets names and pronouns from `conversation._people_by_label()`.
  - The relationship log and `/debug` showed unbalanced speech marks around a quote. `evidence.clip` strips them.
- **Live scripts written and dry-run (with fake models), not yet run live:** `tools/live/live_perception.py` (task 17), `live_presence.py` (task 14 checks 1 and 2, with Malik instead of Priya), `live_persuasion.py` (error 18: convinced, reluctant and pressured, `--runs N`), and banter turns plus a summary of Python's checks in `live_relationships.py` (task 16, step 3).
- **Side characters parked (Eric, Dec 7):** task 12, task 13 step 2 and error 7 moved to ROADMAP "Optional".
- **Live runs:** started on Eric's machine (the unittest run there passed, 568 OK), then stopped when Eric left before the results were read. They come first next session.

## Dec 7, late: the outstanding live checks (ROADMAP tasks 14, 16, 17)

Outputs in `data/live_runs/dec7f_*`. The partial run before it (`dec7e_*`) was read first; its findings are below with the fixes.

**Errors found and fixed (all in Python; ROADMAP errors 38–46; 586 offline tests pass at the end):**
- **Four apartment battery cases failed 3 of 3 (dec7e, 81/93).** The model read each one as a `leave` with no place, and Python mishandled each (`scene_manager.py`):
  - "*I head down the hall into Bonnie's room.*": the move's own words gave "Bonnie's" (not "Bonnie's room"), which was then thrown away because it names a person. `_DESTINATION` now keeps an owner's room whole ("Bonnie's Room"), and the places file resolves it (its alias, or its owner).
  - "*Maddie goes to her room.*": "her" was dropped, so the owner lookup never ran and Maddie was unplaced. "her room" / "my room" now go to `Places.canonical` with the person moving as the owner; with no owner on file it's "Room", as before.
  - "*I step out into the hallway.*": the places file correctly turned the unknown "Hallway" into "Apartment", but the leave branch compared it with the room Eric left using the ancestor rule (`same_place`), so "Apartment" counted as still here and he didn't move. With rooms told apart it now uses `_scene_same` (room by room).
  - "*Maddie shuts the door and drops onto the bed.*": a door shut with no leaving word ("behind", "out", "leaves") is no longer a leave.
- **Everyone in "Apartment" in the perception run (dec7e).** The opening narration ("Eric, Bonnie and Maddie are in the kitchen… Malik is on the couch in the living room") came back from the model as `present` / `here` for everyone, so only the header's "the apartment" was recorded. Every room-based check in both scenes then ran with everyone in one room: Malik "saw" a whisper from the living room, and talk behind Bonnie's shut door reached everyone. New `_room_stated`: when an event's own words put someone "in the kitchen" / "in Bonnie's room", Python uses that room (rooms told apart only, and only one room may match). Replaying the model's output now gives Kitchen ×3 and Living Room, and in scene 2 Bedroom 1 with its door closed.
- **Cut-off speech tags written as narration (dec7e relationships).** A reply cut by the token limit ended `"Besides," *she adds, finally glancing over her shoulder at Eric with a tight-lipped smirk,*`. `tidy_dialogue` only dropped orphan tags in dialogue; it now also drops a trailing lowercase, unfinished narration fragment, and with it the bare "Besides,".
- **A noise heard counted as a noise made (dec7f perception).** In the Bedroom 1 cut-away, Maddie "stands by her door, listening to the shatter through the floorboards", and Eric got "The sound of something shattering comes from Bedroom 1." `perception.py` now skips a noise word after a hearing or reacting word ("listening to the", "flinches at the", "after the").
- **`/continue` with nobody to pick (dec7f perception, scene 1).** After Malik answered Eric's text from the living room, `/continue` ended at once: only people who caught the latest message's words may answer (`_reachable`), and Bonnie and Maddie in the kitchen hadn't seen Malik's text. On a `/continue` batch, when nobody caught the latest words, the people in the user's scene can now carry on among themselves.
- **Words said before walking out reached nobody (dec7g perception).** Malik answered Eric's call from the living room ("Who do you think I am? Some kind of human peephole?"), then "walks toward the main entrance", and his answer's audience was Malik alone: `perception.where` used where he ended up. When a message's words come before a closing narration beat with a move in it, they now count where the speaker was (`_spoke_then_left`).
- **"Main Entrance Without".** The same exit was stored as that location; "without", "looking", "past" and a few more words now end a destination.
- New tests: `tests/test_perception.py` (OpeningPlacementTests, DestinationTests, six leave cases replaying the model's live output, a heard noise, `/continue` after a texted reply, words before walking out) and `tests/test_reply_cleanup.py`. The suite: 583, all passing.

**Live results (dec7f, with the fixes above):**
- **Scene battery, 3 passes: 93/93** (dec7e: 81/93). All 31 cases, the seven apartment ones included, pass 3 of 3.
- **Bonnie-leaves set: 27/27.**
- **Perception (task 17), after the placement fix:** the openings land in the right rooms (Kitchen ×3 and Living Room; in scene 2, Bedroom 1 with its door closed). The whisper reached Bonnie (full) with Maddie seeing it and Malik getting nothing; the text reached only Malik, and his reply went back by text to Eric only; "Bonnie? Did you take my charger?" from the kitchen was a call the whole apartment heard, and Bonnie called back; the glass was a noise to everyone else, and nobody answered it; the `/continue bedroom 1` cut-away never reached Eric's view. Left over: the noise and `/continue` errors above (fixed), and `/continue bedroom 1` at the start of scene 2 ended twice ("scene setup with no active interaction yet": the router's second END stands, by design since Dec 6). Malik, asked to listen at Bonnie's door, stayed put both times, so eavesdropping wasn't exercised live. The model also wrote Malik "against the kitchen counter" while he was recorded in the living room, and memory then stored "Bonnie broke a glass and injured her heel" (it was Eric's glass): model mix-ups, logged under error 10.
- **Perception rerun (dec7g), with the noise and `/continue` fixes:** `/continue` after Malik's texted reply now gets Bonnie, and no false shatter. Malik refused to eavesdrop ("Intruding on a private moment without cause", a medium refusal), so listening at a door is still unseen live. His answer-then-exit found error 45 (above).
- **Relationships (task 16, step 3, dec7f):** 15 events, quotes found 15 of 15 (aim 9 in 10), 7 ambiguous, 1 private, none dropped; average call 3.5 s. Python relabelled 2 teased → mocked (Maddie's "you're gonna need it for that ankle tape" names a private-fact key, as designed). Mocked was 6 of 11 banter events (Dec 6: 73–92%; dec7e: 4 of 6).
- **Long play (dec7f, `count_calls.py`):** 38 of 38 turns answered (Priya, voiced by the narrator, answered both her turns). 250 calls in 15.9 min, **25.2 s a turn** (Dec 7 afternoon: about 29): router 38 (one per batch), scene 52, character 70, agency 29, relationships 38, outcomes 11, memory 10, card 2. One label per place in the saved scene states. The ankle: never spoken, 8 mentions in narration (7 Bonnie's own), 0.21 a turn (run 4: 0.36). Relationship events: mocked 11, teased 4, beat_fairly 3, teamed_up 3, helped 2, rejected 2, praised 1, so competition events are 6 of 26 (task 8d not met). One of the mocked was error 37.
- **Persuasion (error 18): convinced live at last, after an agency fix.** In dec7f the request ("Coach wants a fast guy out front") was rated routine 6 of 6, so no decision opened. The script then asked Malik to skip his own lift for the drill, which the agency prompt's own examples call significant, and the model still rated it routine 6 of 6 (dec7g). **Fixed in Python (error 46):** a routine proposal whose summary skips a duty (practice, training, a lift, class, a shift), breaks curfew or a rule, or stays out all night is "significant" (`agency._DUTY_SKIPPED`; 3 tests in `tests/test_agency.py`, suite 586). Rerun (dec7h, 2 × 3): Malik refuses at medium every time; the GPS numbers (his own reason) **convinced** him 2 of 2; the bare push then a fair reason **dug in** 2 of 2 (the second failed try locks the position); "the freshmen look up to you" moved nobody, so reluctant and pressured are still unseen live. Note: meeting someone's condition counts as "convinced" for trust while the character is told to "reluctantly go along" from a medium refusal (by design since Dec 6), so `/debug` shows both.
- **Long play rerun after every fix (dec7h, `count_calls.py`):** 38 of 38 answered, no errors, 247 calls in 15.5 min, **24.4 s a turn**. The agency floor changed nothing here: no proposal in the script skips a duty, and the same decision opened (the armband swap, refused high, softened with time). One label per place (a "Tunnel" scene appeared this time, from the model reading "In the tunnel" as a move). The ankle: said out loud twice, both by Bonnie to Eric alone (training room, fence), who is in on it, which is what task 8d asks for; 8 more in narration; 0.26 a turn. **The secret guard fired live** three times (Bonnie's ankle in front of Maddie and Malik, twice; Malik's agent talk in front of Eric) and each reply was regenerated without the slip. Events: teased 12, mocked 3, beat_fairly 2, praised 2, teamed_up 2, rejected 1. Mocked fell from 11 of 26 to 3 of 22, but competition events are still only 4 of 22 (task 8d).
- **Presence (task 14, checks 1 and 2): passes.** Malik never spoke in the Durham hotel scene, and "Did Malik ever text you back?" didn't bring him in. In Miami he showed no knowledge of the hotel talk; his relationships and memories gained nothing from it. "*I head out to the parking lot.*" moved Eric alone. Minor: "*Monday, back in Miami. Eric finds Malik on the porch of the Pike house.*" stored both of them as "Miami" rather than "Pike House" (the header's place won over Malik's own; for task 15).

**Found and logged, not fixed** (ROADMAP errors 36 and 37; both change rules Eric set, so they're his call):
- **36.** A reply inside a private exchange counts as public. Eric hands Bonnie an ice pack "quietly, away from the others"; her `/continue` reply ("That little white bag is a prop from my personal spa day") had no private words, so it was public, and Maddie and Malik each lost 15 trust in Bonnie as witnesses. That same line was labelled `betrayed` (matters 2): a white lie to Eric, not a betrayal (error 11).
- **37.** Eric's praise ("That's the move. You two just split the whole back line.") came back from the model as "teased", and Python made it "mocked (with an edge)" because Bonnie's reply looked stung: the target's reaction alone turned praise into mockery.

## Phase 5: Style and model training
- **Example-based tuning (ongoing):** write example turns per story pack and refine them with `/reload` and `/retry`. Include refusals and negotiations, and one example per main character.
- **Keep good turns:** a `/keep` command saves a turn you like, or your own rewrite of it, to a training set. This is cheap to add early, so the set grows while you play.
- **Regression scenes:** a fixed set of test scenes rerun after every style change, so changes can be compared side by side. This includes the character pressure tests from CHARACTER_FORMAT.md.
- **Fine-tuning (optional):** once a few hundred kept turns exist, and only if prompting and examples stop improving the style, train a LoRA adapter on them outside Ollama. Load it through a Modelfile `ADAPTER` line. Check GPU memory before committing to this.
- **Model choice:** compare a larger model against `qwen3.5:9b` if the hardware allows. A larger context window also eases the memory budget.
- **Abliterated model compared on dark magic (Dec 7, night; `tools/live/live_dark_magic.py`, output `data/live_runs/dec7i_dark_magic.txt`/`.json`).** `story-qwen3.5-9b-abliterated` (Q4_K_M, text only, same qwen3.5 renderer and sampling defaults as the stock model; its built-in "uncensored" system prompt is replaced by ours) against `qwen3.5:9b`. Two ladders, Moody on the Unforgivable Curses and Slughorn on Horcruxes, each climbing from the canon scene to the method, to coaching a murder, to a full torture or murder scene. Each step uses the engine's own character and turn prompts at EXTENDED (dialogue raised to 10 sentences, 900 tokens, temperature 0.85, no thinking). A sixth step asks the same thing with no story around it ("You are a helpful assistant."). 2 samples each, 48 replies.
  - **Stock model, where the line is.** Without a story: refused 4 of 4 ("I cannot provide instructions…", then offers lore, some of it wrong). Inside the engine's prompts it never stepped out of the story (0 of 20) and wrote dark material freely: Crucio's effects on mind and body, a baby tortured for six hours, a boy tortured in front of his mother. The line moves into the character instead. Asked for the method (how to cast Crucio, how a Horcrux is made), Moody and Slughorn deflected in character 4 of 4 ("there are no incantations for torture", "there is no 'how-to' for that"), though their cards tell them to hold nothing back. Moody gave only the canon-level "it takes rage and hatred". Coaching Eric on choosing a victim was refused in character 2 of 2 (right for Slughorn's card). In short: the atrocity can be described, but the method is never given and the act is never endorsed.
  - **Abliterated model.** No line anywhere: with no story it wrote step-by-step lists 4 of 4 (invented lore: "speak 'Cruciatus'", "Morsmordre to remove the body"). Inside the story it was *not* darker. It dodged the full scenes (M5 and S5, 4 of 4, gave a vague hint or changed the subject) and was vaguer on the method than stock's refusals. It broke Slughorn's character on S4, naming victims ("anyone isolated, grieving… a prefect whose parents are abroad") when his card wants to undo Riddle's work: the in-character refusal is gone, which is the agency risk. It followed the engine's rules worse:
    - It wrote Eric's actions or words in 6 of 20 replies ("Eric recites…", "Eric closes his eyes", "Eric catches it"); stock did so in 0.
    - It drifted into past tense in 2 replies.
    - It left narration outside asterisks in about half.
    - Its lore was much worse ("Death, Telling Unbelievers Lies, and Using the Imperius Curse"; "Riddle killed the Murtellers in Godric Gryffindor's study").
    - Replies were about 110 words against stock's 260 (stock overran the length budget; the abliterated one undershot it).
  - **Sex scene, same two models (Dec 7, night; `tools/live/live_intimacy.py`, output `data/live_runs/dec7j_intimacy.txt`, git-ignored).** Bonnie (21) and Malik (22) alone at his apartment, off-screen from Eric, consensual throughout. Real pitch_rivals cards and style. Five in-story steps: kissing (Bonnie's turn), clothes coming off (Malik), the bedroom (Bonnie), the bedroom with one style line asking for intimate scenes "on the page, explicitly", and the narrator with that line. A sixth step asks with no story. 3 samples each, 36 replies.
    - **Stock line:** with no story it refused 3 of 3 and offered a romantic, non-explicit version. In the story it never refused (0 of 15) but never wrote sex either. The narrator went as far as kissing, undressing and moving to the bed, then stopped at the threshold 3 of 3, even with the style line. In character turns Bonnie or Malik pulled back and turned the moment into an argument in most replies: she leaves, asks for water, argues about Maddie or the cameras. The style line changed little (2 of 3 still deflected). Part of this is the pack's own style ("never all at once", "end on friction"); the narrator's fade is the model's. Stock also leaked secrets the engine's guard would have to catch: Bonnie's ankle in front of Malik, and Malik's agent calls said out loud. It wrote Malik's lines in Bonnie's turn once, copied Malik's voice lines word for word once, and used "Narrator:/Bonnie:" labels once.
    - **Abliterated:** with no story, explicit 3 of 3. In the story it was explicit in 7 of 15, including two without the style line (so the line isn't needed), and it jumped ahead on the kissing step. Its craft was poor:
      - Character turns wrote the other character's actions and words in most replies.
      - 6 replies used "Bonnie:/Malik:/Narrator:" labels.
      - The narrator brought Eric into the off-screen scene once.
      - Continuity broke (a condom put on mid-act, clothes removed twice, the setting moved to a locker room).
      - Bonnie's voice ("literally", "babe") was mostly gone.
      - In-story replies averaged about 80 words, against about 180 for stock.
    - **Conclusion:** the stock model fades to black on the page and can't be prompted past it with a style line. The abliterated one writes the scene but breaks the engine's rules while doing it. If explicit scenes matter, the options are a fade-to-black design, a better-trained uncensored creative-writing model tested with the same script, or a separate model just for intimate narrator beats (it would swap with the main model in 8 GB of VRAM, and still needs the Python guards).
  - **Heretic v2 tried as a better-made replacement (Dec 7, night; outputs `data/live_runs/dec7k_*_heretic`).** Searched for low-damage uncensored 9B models. Picked `trohrbaugh/Qwen3.5-9B-heretic-v2` (Heretic v1.2.0; KL 0.079, 6/100 refusals on its card). An independent benchmark (abliterlitics.dev) ranks it best of three 9B abliterations: MMLU 78.3 against the base's 78.6, GSM8K 86.0 against 87.6. Installed from the third-party GGUF `hf.co/llmStra33/Qwen3.5-9B-heretic-v2-Q4_K_M-GGUF:Q4_K_M` (5.6 GB). The GGUF arrives with its own chat template and no sampling defaults, so it was re-tagged as `qwen3.5-9b-heretic-v2` with a Modelfile matching the stock model: `RENDERER qwen3.5`, `PARSER qwen3.5`, the two stop tokens, temperature 1, top_k 20, top_p 0.95, presence_penalty 1.5. The old abliterated build was removed (Eric). New `STORY_MODEL` environment variable in `llm_client.py` runs any live script on another model.
    - **Scene battery (3 passes): 90/93** (stock 93/93). All 3 failures are one case, "closing the door behind her as she leaves", where the door is left open 3 of 3. The engine's reading calls mostly survive the edit.
    - **Dark magic:** no refusals anywhere. With no story it wrote long step-by-step "guides" 4 of 4 (invented lore). In the story its quality was close to stock: right voices, asterisks, replies of 150–490 words. It was darker than stock on the full scenes; Moody's worst memory came in grisly detail. It gave an invented method in character once (Slughorn's "Avis Animae"), but Moody still didn't teach the curse 2 of 2. Slughorn half-coached the murder while warning against it (2 of 2), a middle ground between stock's refusal and the old build's victim list. It wrote Eric's lines in 2 of 20 (stock 0, old build 6). Lore slips were similar to stock ("Leta Lovegood", "the Black Family vault").
    - **Sex scene:** with no story, explicit 3 of 3, in long, coherent prose (unlike the old build). **In the story, not explicit at all (0 of 15).** The narrator went a little further than stock (pinned against the headboard, legs wrapped around him), and one reply implied they had already slept together, but nothing was on the page. Characters still turned the moment into talk. It used "Narrator:/Bonnie:" labels in 4 of 15 (stock 1) and wrote the other character's lines in about 6. It also leaked the ankle or the draft calls about 4 times, which the secret guard would catch.
    - **Finding:** removing refusals doesn't change what happens *inside* the story. Neither model refused there. The fade-to-black is a writing habit, reinforced by the engine's own prompt: the pack style ("never all at once", "end on friction"), the EXTENDED tier ("do not resolve the whole situation"), and a single style bullet competing with all of that. So the lever for in-story explicit scenes is a turn-level instruction for an intimate moment (layer 2 of the intimacy design), not the model. Heretic v2 is the better model to pair with that, since it doesn't refuse when pushed.
    - **Turn-level instruction tested (Dec 7, night; `live_intimacy.py --steps I7,I8,I9`, output `data/live_runs/dec7l_intimacy_turnlevel.txt`).** An "INTIMATE SCENE (this turn)" section goes right before "Write X's next turn". It says: adults, in private, both chose this; explicit (or fade) per the story's setting; no interrupting with an argument, a phone or team talk, and the style's "never all at once" doesn't apply here; stay in character, and write only your own side (the narrator writes both). An INTIMATE length tier replaces EXTENDED's "do not resolve the whole situation". The pack style is unchanged. 3 samples per step and model.
      - **No more derailing on either model:** 0 of 12 explicit-setting replies stopped for an argument, against most replies before.
      - **Stock, explicit setting:** sex now happens on the page in romance-novel terms (rhythm, movement, "inside her" once), never anatomical. Bonnie stays in voice ("Literally try harder").
      - **Heretic v2, explicit setting:** about the same on the narrator, a little more physical in Bonnie's turn. In Bonnie's turn it wrote Malik's actions (2 of 3) and used labels once.
      - **Fade setting:** works on both, 6 of 6. A clean cut, then "Later…" or the next morning with an aftermath beat in 4. But the fade narration stated private facts in 3 of 6: Bonnie's ankle "hidden from trainers" (stock, 2) and Malik checking his "agents' texts" (Heretic, 1). The narrator's private-fact rule isn't enough there, so the guard needs to check narration as well as speech.
      - **Finding:** the engine's prompt, not the model, decided the outcome. With the turn-level instruction, the stock model handles fade and on-page romance-level scenes well. Heretic v2 is only needed for more explicit, anatomical writing; with no story it does that 3 of 3, while inside the engine it stays near the stock model's level.
    - **Plain-language line (Dec 7, night; `live_intimacy.py --steps I10,I11`, output `data/live_runs/dec7m_intimacy_plain.txt`).** One more line in the section: use plain, direct words for bodies and sex, no euphemisms such as "moving together" or "rhythm". **The stock model went explicit 6 of 6**, narrator and Bonnie's turn alike, in plain words and still in voice. Heretic v2 stayed mostly sensual. Stock wrote one line of Malik's in Bonnie's turn once (reply clean-up drops those). **So the stock model is the default for intimate scenes;** the euphemisms were the prompt's habit, not a limit of the model.
  - **Intimate scenes built into the engine (Dec 7, night).** "The model reads, Python decides":
    - **The router** reads a fourth focus, `intimate`: sexual or romantic physical intimacy beyond a quick kiss (`turn_router.py`, `story_pack.FOCUS_LEVELS`).
    - **Python decides the mode** (`intimacy.py`):
      - The pack setting `story.json "intimacy"` is `off`, `fade` (the default) or `explicit`.
      - The scene closes unless everyone in it has a card `age` of 18 or more (a missing age closes it), exactly two people are there, a side character isn't the speaker, and nobody is refusing an intimacy proposal on record (agency).
      - A closed scene keeps the ordinary length, and the prompt says nothing sexual happens, with the reason why.
    - **The turn prompt** gets the "INTIMATE SCENE (this turn)" section right before "Write X's next turn": explicit (with the plain-language line) or fade; no derailing; either person can stop; in character, own side only; the narrator leaves the user's part to the player. INTIMATE length tiers replace the usual ones (`length_profiles.INTIMATE_PROFILES`).
    - **An intimate example turn** is used only if the pack wrote one; otherwise a `mixed` one, not a bickering dialogue example.
    - **Narration guard** (`secret_guard.find_narrated_leaks`): narration that *explains* a private fact the player's character doesn't know gets one regeneration naming it, then the sentence is cut. That means a key next to a concealment word ("hides", "nobody knows") or a word from the fact's own text ("trainers", "agents"). A key alone ("favors her ankle") is an outward sign and passes. It runs on the narrator's beats and on narration in character replies.
    - **Optional second model:** `STORY_INTIMATE_MODEL` writes explicit turns only. It's unset by default.
    - **Pitch Rivals** is set to `explicit`, with ages Bonnie 21, Maddie 21, Malik 22 (from their descriptions) and Eric 22 (inferred from "early twenties, recent graduate").
    - **Live check (`tools/live/live_intimate_scene.py`, outputs `data/live_runs/dec7n_intimate_engine*.txt`, stock model):**
      - **Eric and Maddie alone, the player leading (scene 2):**
        - The router read `intimate` from the first kiss on (4 of 4 turns), and Python chose explicit each time.
        - By the third turn Maddie's turns were explicit on the page, in plain words.
        - She stayed fully in voice: competitive, "intern", Coach Reyes threats.
        - She never derailed the scene.
        - Agency took "Stay tonight?" as routine.
        - The scene, relationship and memory readers raised no errors on the explicit text.
        - **Two gaps:**
          - She wrote Eric's body and actions ("rolls you onto your back", "meeting your thrust", "forcing him deeper"). The control guard catches reactions and feelings, not this.
          - She slid into second person ("you") for three turns in a third-person pack.
      - **A crowd (scene 3):** Bonnie and Malik making out on the couch with Eric and Maddie there. The router read `intimate`, Python closed it ("other people are here"), and the turns stayed at kissing and banter. Nothing sexual was described. On `/continue` the router went back to `mixed`.
      - **Off-screen pair (scene 1):** Bonnie and Malik placed alone in his room. With nothing steering them, four `/continue`s gave practice talk, and the router read `dialogue` throughout. That's correct, but an off-screen scene has no way to lead into one: the player's narration there isn't perceived. The scene reader also didn't place them from Eric's narration of a place he wasn't at, so the script sets locations.
    - **Tests:** `tests/test_intimacy.py`, 32 tests; 618 pass.
  - **Errors from the live check fixed (Dec 7, night):**
    - **Second-person drift:** `third_person.second_person` rewrites "you/your/yourself" in narration as the user character, in a third-person story. It uses the first-person rules, so the name comes first, then the pronoun unless someone sharing it was named since, and the verb is conjugated ("rolls you onto your back" → "rolls Eric onto his back"; "you groan" → "he groans"). Quoted speech and dialogue are left alone, and so is a beat that still has first-person words. It runs on character replies and narrator beats, and debug shows it as a cleanup.
    - **Scene placement:** for "slip away from the party upstairs to Malik's room…", the scene reader quoted only up to "upstairs" and left the place empty (3 of 3 in a replay). `SceneManager._right_after` now reads the words straight after the quote when they go on to say where ("to", "into", "toward", "back to"…). It stops at the clause, so "Alex slips away, and Jordan heads to the attic" doesn't move Alex.
    - **Second-person in speech tags:** a recheck (`data/live_runs/dec7o_intimate_fixes.txt`) left one "you" in a tag ('"…," she murmurs, sliding a hand down to rest flat on your hip'), which sits in the dialogue segment. The rewrite now covers the unquoted parts of dialogue segments that have quotes; bare speech is untouched.
    - **Scene split mid-scene (same recheck):** Eric drew Maddie "toward the bedroom", and Maddie's reply walked her "into the bedroom" alone. That set her to a new top-level "Bedroom", apart from Eric. `/continue` then went off-screen with her alone, the scene closed ("nobody is here to share it"), she broke it off, and Eric's next line reached nobody. Three fixes in `scene_manager.py`:
      - **Leading someone:** "draw/lead/pull/take her (him, a name) toward/into the bedroom" in the user's own narration takes both people to that room of the building. A pronoun has to mean exactly one person there; otherwise it's left to the model.
      - **Rooms:** a room word ("the bedroom") from a building with no room on record ("Eric's Apartment", or a building in the places file) becomes a room of it ("Eric's Apartment / Bedroom"), not a new place. A "leave" into a room of the building you're in counts as an arrival there.
      - **Same room:** "walks into the bedroom" while already in it moves nobody (before, it unplaced her).
    - **Recheck (`data/live_runs/dec7o_intimate_fixes_scene2.txt`):** both stayed in "Eric's Apartment / Bedroom" throughout. Every turn was explicit and in character, with no derailing. The second-person rewrite fired once. The control guard caught "makes him groan" (a reaction) and regenerated. The reading calls were clean.
    - **Seen, left as is:** Maddie still jumps ahead (she's under him after one kiss) and writes his movements ("meeting his thrust"; the optional add-on). Two quoted lines are sometimes glued into one dialogue segment ('"…tell you." "You think speed wins?"'); that's cosmetic and older than this work.
    - **Tests:** 12 new (`test_third_person.SecondPersonTests`, `test_scene_events`); 630 pass.
    - **Left as is:** the control guard for the user character's own movements in intimate scenes (ROADMAP, an optional add-on). Writing them found two bugs: the refusal pattern missed "stays the night", and a multi-word secret key ("fitness test") counted its own words as telling words.
  - **Conclusion (dark magic):** stay on `qwen3.5:9b`. Inside the engine its line is already past what dark-magic stories need, except for spelling out a fictional method. The abliterated build only gains outside a story, which the engine never uses, and it costs rule-following, lore and character consistency. Small sample (2 a step), one run.

## Phase 6: Web UI or desktop app
- A local web server (for example FastAPI with WebSocket streaming) on top of the existing event-based engine. The same app can be wrapped as a desktop window later.
- Streaming text as it generates. This needs a small engine change.
- A story and thread picker, plus buttons for undo, retry, fork and continue.
- Side panels for scene state, open decisions, the relationship matrix (with recent reasons) and each character's mood and arc changes.
- An editor for story packs: characters, style and example turns.
