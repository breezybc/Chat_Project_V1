# Relationships, memory and story setup: design

Dec 5, 2026. [ROADMAP.md](ROADMAP.md) Phase 4 points here. **Built Dec 6:** the context budget (section 6, step 1) and the relationship system (section 2), with the differences listed under "As built" in section 2. **Built Dec 6:** memory (section 3), with its differences under "As built" there. **Built Dec 8:** character state (section 4: mood, current intention, the change ledger), with its differences under "As built" there.

Main goal: detailed relationship strength between the user's character and each AI character, and between the AI characters themselves. Relationships should change with what happens in the story, characters should remember the right things, personalities should evolve, and `/undo` must restore everything exactly as it was.

---

## 0. What the code did before Phase 4

As of Dec 6, the first two rows are fixed: prompts get a token-budgeted recent window (`context_budget.py`), and relationships change during the story (`relationships.py`).

| Area | Before | Why it matters |
|---|---|---|
| Prompt history | `get_transcript()` sends the **whole** conversation every turn | With `NUM_CTX = 16384`, a long story overflows within a few hundred messages. Ollama then silently drops text, and you lose either the early story or the instructions. Memory has to fix this first |
| Relationships | `trust` (−2..2) and `note` come from the character cards and **never change**. Only `agency.py` reads `trust` | A static number can't express "rivals who respect each other", and nothing that happens moves it |
| Derived state | Each message row stores `scene_state` and `agency_state` as JSON snapshots. Undo deletes the turn, and state is restored from the row that's now last | This is the right pattern. Everything below extends it |
| Fork | Copies message rows into a new thread. **The rows get new ids** | Any memory that refers to message ids must be remapped when it's copied |

---

## 1. Creating the story.json

**Done (Dec 5):** the pack is now `stories/pitch_rivals/`, with the `story.json` and Eric's card described here. The steps below are kept as a guide for future packs.

```
stories/pitch_rivals/
  story.json
  characters/  bonnie.json, maddie.json, malik.json, eric.json  (+ .notes.md files)
  style.md
  examples/*.md
  places.json          (later; see LORE_PLACES.md)
```

### Steps, in order

1. **Decide Eric's role first.** Every other choice depends on it. Eric needs a reason to be around all three characters and a stake in the outcome. Options:
   - **Performance-staff intern** for women's soccer (a kinesiology student). He's at every practice and in the training room, and he can be the one who notices Bonnie's ankle. **Recommended**: it puts Eric in the middle of the central secret.
   - **Sports reporter** for the campus paper. Everyone wants good coverage from him, which is leverage, but he's more of an observer.
   - **Malik's roommate or Pike brother.** Close to Malik and Bonnie, an outsider to Maddie, and further from the soccer story.

   Then update `eric.json`: `description`, `personality` and **pronouns** (still blank).
2. **Write the premise** in 2 or 3 sentences: the prize, the deadline, the two rivals, and Eric's position.
3. **Write the outline as where things stand**, not a script. 3 to 5 lines covering the situation, what's in play, and the calendar.
4. **Write fixed facts.** Public truths are plain strings. A private truth gets `{"text", "known_by"}`, so only the people who know it, and the narrator, see it (built Dec 6; see STORY_PACKS.md). Pitch Rivals now has Bonnie's ankle and Malik's agent calls as private facts.
5. **Name the supporting cast in the outline.** Coach, head trainer and one or two teammates, each with a single detail. The narrator voices them.
6. **Plan the first message** so it says where everyone is. The scene tracker treats anyone without a recorded location as present.
7. **Write `style.md` and examples.** Include one refusal and one negotiation, plus one example per main character once examples can name a speaker.
8. **Test it:** `/reload`, play 10 turns, then `/retry` the same moment 3 times.

### Draft (current fields only; ready to adapt)

```json
{
  "title": "Pitch Rivals",
  "premise": "It is August preseason at the University of Miami. Coach Elena Reyes has one invitation to the U-23 national team camp in January and will award it after the ACC tournament in November; the only real contenders are captain Bonnie Roberts and midfielder Maddie Carter, rivals since their first scrimmage. Eric has just started as the women's soccer team's performance-staff intern, which puts him at every practice, in the training room, and in the middle of it.",
  "narration": { "person": "third", "tense": "present" },
  "narrator": true,
  "agency": true,
  "plot": {
    "outline": [
      "Preseason, late August: Coach Reyes has just announced the single camp invite, and the whole team knows it is Bonnie or Maddie.",
      "Bonnie and Malik Warner, the Hurricanes' quarterback, are the campus's most-watched couple, and Malik's attention wanders.",
      "The season runs through October with home games at Cobb Stadium; the ACC tournament in early November decides the invite.",
      "Supporting cast: Coach Elena Reyes (blunt, values leadership); head trainer Sam Ortiz (thorough, misses nothing twice); teammate Priya Shah (Maddie's best friend, Bonnie's vice-captain)."
    ],
    "fixed_facts": [
      "Coach Reyes alone decides the camp invite, after the ACC tournament, and weighs leadership as much as goals.",
      "Bonnie and Malik have been dating since a Pike party at the start of the academic year."
    ]
  }
}
```

The coach, trainer and teammate are made up. Rename or replace them freely.

### Future story.json sections (once the systems below exist)

```json
{
  "start": { "day": 1, "date": "2026-08-18", "time": "07:30", "locations": { "Bonnie": "Cobb Stadium", "Maddie": "Cobb Stadium", "Malik": "Carol Soffer Indoor Practice Facility" } },
  "calendar": [
    { "day": 12, "event": "Season opener at Cobb Stadium" },
    { "day": 80, "event": "ACC tournament quarter-final" }
  ],
  "relationships": { "pace": "slow" }
}
```

- `start` sets the scene state and the in-story clock at message 1.
- `calendar` gives the narrator and the characters fixed beats to aim for.
- `relationships.pace` (`slow`, `normal` or `fast`) scales how quickly relationships can change.

Starting relationship values stay in the **character cards**, because each card already describes its own view of the others.

---

## 2. Relationship system

### Principles

1. **Directed pairs.** Bonnie→Maddie and Maddie→Bonnie are separate. Feelings are rarely symmetric.
2. **Several dimensions, not one trust number.** Rivals can respect each other and still dislike each other.
3. **The model labels events, Python does the arithmetic.** This is the same split `agency.py` already uses. A 9B model is reliable at "what happened" and unreliable at "add 7 points".
4. **Words, not numbers, in prompts.** "Respects her game, doesn't like her, tense right now" beats `respect: 64`.
5. **Only witnesses update.** A character's view changes only from events they saw or were told about.
6. **Never track the user's feelings.** Track each AI character's view of Eric, never Eric's view of them; that belongs to the user.
7. **Everything is in the per-message snapshot**, so undo, retry and fork are automatically correct (section 5).

### Dimensions (per directed pair, stored as −100..100 unless noted)

| Dimension | Meaning | Used for |
|---|---|---|
| `trust` | "I can rely on them and believe them" | Agency (replaces the static card trust); whether they share secrets |
| `warmth` | Liking, affection | Tone, favors, routine agreement |
| `respect` | How highly they rate the other's ability or strength | How much that person's arguments count in persuasion; rivalry |
| `attraction` | Romantic or physical interest. **Opt-in per pair**: off unless a card sets it | Romance arcs |
| `familiarity` | 0..100, how well they know each other. Only rises | Limits how far the others can move (strangers can't become best friends in a day) |
| `tension` | 0..100, short-term heat after conflict. Fades with time | Snark, confrontations, the router's choice of speaker |

**Bands for prompts and agency:** ≤ −60 → −2, −59..−20 → −1, −19..19 → 0, 20..59 → +1, ≥ 60 → +2. This keeps `agency.py`'s −2..2 arithmetic unchanged.

**Example descriptors:** warmth +2 "adores", +1 "likes", 0 "neutral about", −1 "dislikes", −2 "can't stand". Respect +2 "rates highly", −2 "has no respect for". Tension above 60 "furious right now".

**Store differences from the card, not absolute values.** The live value is the card's baseline plus the change. That way you can still tune a card's starting relationship mid-playthrough and it takes effect.

### Cards: extended relationship entries

```json
"relationships": {
  "Maddie": { "trust": -1, "warmth": -1, "respect": 2, "familiarity": 80, "note": "Rivals since freshman preseason, when Maddie nutmegged her in their first scrimmage..." },
  "Malik":  { "trust": 2, "warmth": 2, "respect": 1, "attraction": 2, "familiarity": 60, "note": "..." },
  "Eric":   { "trust": 0, "warmth": 0, "respect": 0, "familiarity": 0, "note": "..." }
}
```

Card values use the −2..2 bands for easy writing; the loader converts them to the center of each band. Fields you leave out default to 0, and `attraction` defaults to off. The loader must keep accepting today's `{trust, note}` entries.

### Relationship events (one JSON call per response batch)

After each batch (the user's message plus up to three replies), one call lists what happened between people. The model picks from a fixed catalog:

| Event | Main effect on the **target's** view of the **actor** |
|---|---|
| `helped`, `defended` | trust +, warmth + |
| `praised_sincerely` | warmth +, small respect + |
| `kept_secret`, `kept_promise` | trust ++ |
| `broke_promise`, `lied_caught`, `betrayed_confidence` | trust −−, warmth − |
| `mocked`, `insulted` | warmth −, tension + |
| `humiliated_publicly` | warmth −−, tension ++, trust − |
| `beat_fairly` | respect +, tension + |
| `cheated`, `sabotaged` | respect −−, trust −−, tension ++ |
| `apologized` | tension −−, small trust + |
| `shared_vulnerable` | warmth +, trust +, familiarity + |
| `flirted_with` | attraction + (if enabled), and tension + for the target's partner if they witnessed it |
| `rejected`, `excluded` | warmth −, tension + |

Each event the model reports includes: `actor`, `target`, `type`, `public` (true/false), `witnesses` (from the scene state), and **`matters`**: 0 (shrugs it off), 1 (normal) or 2 (cuts deep or means a lot), judged against the target's values and fears. Python then applies the deltas:

```
delta = base_delta[type][dimension] × matters × pace
```

- Every event also adds familiarity.
- **Witnesses** update their own view of the actor at half strength. Public humiliation of Bonnie changes how the whole team sees whoever did it.
- **Hearsay:** when someone is told about an event later, they update at half strength.
- **Caps:** at most ±25 per dimension per pair per in-story day. Warmth, trust and attraction can't go beyond familiarity + 20.
- **Fading:** tension drops by 15 per in-story day (or every 20 messages without a time skip). Other dimensions don't fade by themselves.
- **Persuasion feeds trust** (deferred from Phase 3; built): being convinced (agreeing outright, or having their condition met) gives trust + and respect +. Being argued into a reluctant yes on the first try gives respect + only. A reluctant yes that came only after earlier pushes failed counts as being worn down: trust − and tension +. Every push after a firm no (including on a hard line) adds tension.

Each pair keeps its **last two reasons**, for example "Maddie covered for her in front of Coach (day 3)", stored in the snapshot with the message id they came from.

**As built (Dec 6), where it differs from the design above:**
- **Familiarity:** a card entry that doesn't set `familiarity` starts at 40, since the card describes them. A pair with no card entry at all starts at 0.
- **Days:** a "day" for the caps is a time skip or 40 messages, whichever comes first.
- **Tension** has no per-day cap. With the ±25 cap, "tense" (30 or more) was unreachable in one scene, because tension starts at 0. It fades instead.
- **The liking cap** uses familiarity from before the event, and never lowers a value the card set above it.
- **Event names (simplified Dec 6, evening):** the catalog went from 22 types to 12, built around a team that competes. With 22, the 9B model picked near-misses ("Eric asked Bonnie to apologize" became `kept_promise`, twice). Older names the model still returns are mapped onto the new ones, and `kept_promise` is dropped: promises are settled by memory, with evidence (below).

  | Event | Effect on the target's view of the actor (matters 1) |
  |---|---|
  | `helped` (was also `defended`, `kept_secret`) | trust +8, warmth +6 |
  | `praised` | warmth +6, respect +3 |
  | `impressed` | respect +8 |
  | `teamed_up` (both views change) | warmth +5, respect +4 |
  | `beat_fairly` | respect +6, tension +6 |
  | `opened_up` (was `shared_vulnerable`) | warmth +8, trust +6, familiarity +5 |
  | `teased` | warmth +3, familiarity +2 |
  | `flirted` | attraction +8, familiarity +2 |
  | `apologized` | tension −20, trust +3 |
  | `mocked` (was also `insulted`, `threatened`; `humiliated_publicly` is `mocked` at matters 2) | warmth −5, tension +8 |
  | `rejected` (was also `excluded`) | warmth −6, tension +6 |
  | `betrayed` (was `broke_promise`, `lied_caught`, `betrayed_confidence`, `cheated`, `sabotaged`) | trust −15, warmth −6, tension +12 |

  At most 4 events per batch. A request, order, suggestion, question or stated number is not an event, and an event whose own reason reads as a request ("Eric told Bonnie to apologize") is dropped. The partner-tension side effect of flirting isn't built.
- **Witnesses** are the AI characters present at the scene's location; the model doesn't list them. They react only to a public event that matters 2: a passing jab doesn't move the whole room. Hearsay ("told about it later") needs memory and comes with section 3.
- **Promises:** when memory settles an open promise as kept or broken, it must quote evidence from the scene's messages that bears on the promise; without it the promise stays open. A settled promise changes each AI promisee's view of the promiser: kept trust +10; broken trust −12, warmth −4.
- **Reasons** are stored as text with the day, without a message id; the snapshot itself is per message.
- **Persuasion:** "dug_in" (a proposer keeps pushing after a firm no) adds tension.
- **The events call** sees the batch's new messages plus the 4 messages before them, for context only.

**Checked by Python before applying (Dec 7 evening; not tested yet, ROADMAP task 16).** The model still reads what happened, and Python now checks each event against the words before any numbers move (`Relationships.verify`, with `evidence.py`):
- **The call asks for** `quote` (the exact words that show it, at most 15) and `ambiguous` (could they fairly be read another way: joking or serious, teasing or mocking). It no longer asks for `public`; Python decides that.
- **Evidence:** Python finds the sentence the quote comes from, comparing content words on their first five letters. It stores the sentence, whose message it's in, and whether it's narration or speech.
  - A quote that isn't in the new messages drops the event.
  - Teaming up or beating someone, from the actor's own words with no "I", "we" or "let's" in them, drops the event: it's a remark on others ("That's two halves, one assist each way" isn't Eric teaming up; live, Dec 8).
  - An event with no quote is checked by its reason; if nothing matches, it is kept as ambiguous.
- **Ambiguous** when:
  - the model says so;
  - the words only partly match;
  - someone other than the actor says it ("You lied to me!" from the target);
  - the user's narration is credited to the user without naming them or saying "I";
  - the quote leaves out a "not";
  - an act (helped, teamed up, apologized...) is only asked about or suggested ("Let's…", "What if…", "Idea: …");
  - the same words were also read as a clashing type (teased and mocked). Then the second reading is dropped.
- **Applying:**
  - An ambiguous event applies at half strength and never moves witnesses.
  - A whisper, a text, an aside ("away from the others") or "alone with" makes it private, and so does the message's own delivery in its perception record: a reply inside a whispered exchange is whispered back, so it stays private too (error 36, Eric, Dec 8). With a delivery on record, the spoken words don't decide it: "If you want your text notifications louder" said out loud is public (live, Dec 8). The narration's words still count.
  - The target's view changes only if the target perceived the message it came from (from the audience saved with it, `perception.py`; a message saved before perception goes by its scene state, `presence.py`).
  - Witnesses are the AI characters who perceived that message, so silent characters count, and someone who walks in halfway sees only what comes after. Narrated evidence needs eyes (full or saw) and spoken evidence needs ears (full or heard): someone in the next room who only heard a shout witnesses the words, not the shove (Dec 7 late evening).
  - Outcome events (contest results and teamwork in the user's narration) keep full strength, with that sentence as evidence. The outcomes call also sees what the user says with the narration, to tell who "them" are, and the user is in an outcome only if the narration names them or says "I" (Dec 8). When the call puts the user in anyway, the one other person the message names takes their place ("Maddie by a hair. Bonnie, that's still your best time" makes Bonnie the one beaten), and with nobody or several named it's dropped.
  - **Outcomes in the characters' own narration (Dec 9, task 8d):** the replies' narration is read too, since the contests the characters play out ("*She beats Maddie to the ball by half a stride.*") had counted for nothing. Only sentences with a contest word (beat, outpace, wins the ball or the header, scores, saves, tackles, strips, steals, intercepts, nutmegs, "first to the ball", "half a stride", a volley, the crossbar) that name two people go to one call, with a leading "She" or "He" read as the speaker. Only `beat_fairly`, `impressed` and `teamed_up` between characters are kept, never the user, with that sentence as evidence. Pitch Rivals' style asks for these moments while a drill, a game or a race is on.
- **Kept:** the last 20 checked events, with their evidence and ambiguity reasons, in the relationship state, so undo, retry and fork restore them. `/relationships` lists them under "Recent events"; `/debug` also shows dropped events.
- **Teasing or mocking is Python's call.** The model spots the jab and flags a `sore_spot`. Python weighs the signs:
  - **Edge:** the target is stung (2); a sore spot, meaning a private fact's key about the target or two words of one of their fears (2); a cutting delivery (1).
  - **Fun:** the target takes it in good part (2); a grin or a laugh in the delivery (1); a pair who already get on (1).
  - **The rules:**
    - "mocked" with no edge counts half, or becomes "teased" when there's fun;
    - "teased" becomes "mocked" only when the words show an edge too: a sore spot, or a cutting delivery the target is stung by. The target looking stung alone keeps it "teased" (error 37, Eric, Dec 8: praise or banter someone takes badly isn't a put-down);
    - only a sore spot or a visible public sting keeps "mocked" at matters 2;
    - rivalry alone is not an edge.
- **Showing in prompts:** a day's movement of 8 points shows as "warming to them lately", "cooling on them lately", or more or less impressed, before a band changes. Feelings cover everyone in the room, silent characters included.

### What reaches the prompts

In each character's prompt, for the people in the scene plus Eric:

```
BONNIE'S FEELINGS RIGHT NOW:
- Maddie: rates her highly as a player, dislikes her, doesn't trust her; tense right now (Maddie scored on her in scrimmage today).
- Eric: neutral; barely knows him.
```

The card's `note` stays as the backstory, and this block adds the current state. Agency uses the trust band instead of the card's fixed trust, and adds respect to argument strength. The router gets only tension, to decide who's likely to speak up.

### Tools

- `/relationships [name]` shows the matrix in bands, with the last reasons.
- `/debug` shows each batch's events and deltas.
- A web-UI panel comes later (Phase 6).

---

## 3. Memory system

Goal: the right facts in front of the right character, inside a fixed token budget, without leaking secrets, and fully undoable.

### Layers

| Layer | Contents | Stored as | Undo |
|---|---|---|---|
| Recent window | The newest messages, word for word, within a token budget. Built at 6,000 tokens for now (about 25–40 messages); lower it to about 10 to 14 messages once memories carry the rest | `messages` | Already works |
| Scene state | Locations, participation | Snapshot column | Already works |
| Relationship state | Section 2 | Snapshot column `relationship_state` | Automatic |
| Character state | Mood and its cause, current intention, active arc changes (section 4) | Snapshot column `character_state` | Automatic |
| Episodic memories | One-sentence events: who, where, when, how important, who knows | `memories` table | Cascade (section 5) |
| Canon ledger | Promises (open, kept or broken), decisions, refusals, revealed secrets, established facts | `memories` table, different `kind` | Cascade |
| Story so far | Chapter summaries that replace old low-importance events | `memories` table, `kind = summary` | Cascade plus SET NULL |

### Memory entry

| Column | Notes |
|---|---|
| `id`, `thread_id` | |
| `kind` | `event`, `fact`, `promise`, `secret`, `summary`, `arc_change` |
| `text` | One sentence, third person, past tense, names instead of pronouns, with the day: "Day 3: At Cobb Stadium, Maddie covered for Bonnie's late arrival in front of Coach Reyes." |
| `participants`, `location`, `story_day` | For retrieval |
| `importance` | 1 to 5. 4 and 5 are never merged into summaries |
| `status` | For promises: open, kept or broken |
| `first_message_id` | The oldest message it came from |
| `last_message_id` | **The newest message it came from. `REFERENCES messages(id) ON DELETE CASCADE`** |
| `replaced_by` | **`REFERENCES memories(id) ON DELETE SET NULL`**. Set when a summary absorbs this entry |

**Who knows what:** a separate table, `memory_knowers(memory_id, character, via_message_id REFERENCES messages ON DELETE CASCADE)`. Witnesses are added when the memory is created. When someone is told later, a new row is added pointing at the message where they were told. Undoing that message takes the knowledge away again.

**Knowers per message (Dec 7 late evening, `perception.py`):** a note's knowers come from the messages it's about, not from everyone in the scene. The note is matched to the scene's messages by key words. When it matches their narration best, the people who saw those messages know it; otherwise the people who heard them. With several equally good matches, only the people who perceived all of them; with no match, the people who heard at least half the scene. The model's `known_by` can narrow that list, never widen it, so a whispered note is known by the two people in the whisper even if the model adds a third. Someone counts as told only if they heard a message from someone who already knew.

### When memories are written

- **At scene boundaries** (location change, time skip, an off-screen `/continue`), or every 12 to 16 messages, whichever comes first. A scene is a natural unit, and summaries come out better than with fixed blocks.
- One extraction call returns events, facts, promises and secret reveals as JSON. It runs **inside the same transaction as the batch that triggered it**. A crash, Ctrl+C or failed call then rolls back the whole turn, as it already does.

### What each character gets (about 1,500 tokens, assembled per speaker)

1. **Story so far:** public summaries only (about 250 tokens).
2. **Feelings toward** the people present and Eric (about 250).
3. **Their own state:** mood, current intention, how they've changed (about 150).
4. **Memories they know:** filtered by `memory_knowers`, scored as `2×importance + recency + overlap`, where overlap means people present, same location, or names and keywords from the last 3 messages. Top 6 to 8 (about 600).
5. **Open promises and threads** involving them (about 150).

The recent story in each prompt is that character's own view of it (`perception.view_for`): what they didn't perceive is left out, and a whisper they only saw shows as "*Bonnie whispers something to Eric.*" The narrator gets the user's view.

The narrator gets public memories and the scene; the router gets almost nothing. Filtering by who knows what is the main defence against leaks: Maddie's prompt never contains Bonnie's ankle unless Maddie knows about it.

### Consolidation

When more than about 60 memories are active, or a story week passes, one call merges old entries of importance 1 to 3 into a chapter summary. The originals are kept and marked `replaced_by`. Open promises and importance 4 and 5 are never merged.

**Later, if retrieval misses things:** add embeddings using an Ollama embedding model. Scoring by participants, location and keywords is enough to start with.

**As built (Dec 6), where it differs from the design above:**
- **Which messages are covered** is a snapshot (`memory_state` on each message: a count of covered messages, and the story day). A count, not a message id, so forks keep it without remapping. When a scene is written, every message from its last one to the newest is marked, so undoing a later turn never makes the same scene get written twice.
- **Scenes:** every 12 messages within one scene. A scene of any length ends at a change of your location, a time skip, or a move to or from an off-screen scene. A scene is written once the next one has started, so it lands one batch late.
- **Kept and broken promises** are new rows, not edits to the open one. The new row marks the open promise `replaced_by`, so undo reopens it with the same SET NULL rule as summaries. A promise's knowers carry over and everyone present is added.
- **Tellings:** the extraction call is shown up to 8 things that someone speaking in the scene knows and someone present doesn't (ids K1, K2…), and reports which were told and to whom.
- **Summaries** merge one knower group at a time (the largest group of old importance 1–3 events and facts the same people know), so a summary never leaks anything to someone who didn't know all of it. The newest 10 notes, promises and secrets are never merged. A summary hangs off the latest message, not its sources.
- **Narrator:** gets what Eric knows (off-screen, what the people there know), minus secrets. Not "public" in the sense of everyone knowing it.
- **Prompt size:** about 700 tokens, not 1,500, because feelings (4.2) are their own block and character state (4.4) doesn't exist yet.
- **The character transcript budget** went from 6,000 to 4,000 tokens.

### Three layers: built (Dec 8, 2026)

Eric's design (Dec 8): **episodic** memory (what happened: events, conversations, promises), **semantic** memory (what people know: facts learned about people, places and the world) and **emotional** memory (what it meant to each person: unresolved feelings and changed views). Plan: the "memory plan" Claude Doc. Built in phases A to D; 754 offline tests pass; not yet run live (live check below).

- **Storage:** the one `memories` table, with a `layer` column (schema 9) and `subject`, `attribute`, `times` and `source_id`. Knowers, undo (cascade and SET NULL), retry and forks work as before. Older databases migrate with every row in its natural layer.
- **Episodic** (`event`, `conversation`, `promise`, `secret`, `summary`):
  - `conversation` (Eric: remember conversations) is something someone said that may matter later: a claim, an opinion, a position, a boast, a warning or a refusal ("Malik said Bonnie is the better captain"). It's kept only if the person it starts with spoke in that scene; otherwise it's filed as an event.
  - The same event or conversation again on **another occasion** (another day or place) reinforces the memory: a new row with the count raised replaces the old one ("3 times so far"). On the same occasion it's dropped as a repeat.
- **Semantic** (`fact`): each fact has a subject and what it's about ("Jordan / job", "bus to Durham / departure").
  - News about the same subject and attribute replaces the old fact, but only once everyone who knew the old one knows the new one. Someone who missed the news keeps recalling the old fact: each person is shown their newest fact for each subject and attribute.
  - Facts with different figures are never the same fact: "the bus now leaves at 9" is news after "the bus leaves at 7", even though the words match (found in the Dec 8 dry run).
  - The model doesn't always use the same keys for one thing (live, Dec 8: "Bus / schedule", "bus departure / time" and "bus schedule / time" for one bus). When a fact has a figure, a fact on file with close keys (one subject's words inside the other's, and the attributes sharing a word or both about time) and a figure of its own is the same fact if the figures match, and news if they don't.
  - Someone's claim doesn't replace what was seen: "Bonnie claimed she was recalibrating her center of gravity" is kept beside "Bonnie's ankle shifted under her cleat", though the model filed both as "Bonnie / injury" (live, Dec 8). News that isn't a claim still replaces it.
- **Emotional** (`feeling`): one character's feeling about one person ("hurt by Maddie", "grateful to Malik", "wants a rematch with Maddie", "has come to respect Maddie"). The owner is the only knower. Strength 1 to 5. Open until something settles it.
  - **Fading** is worked out when a feeling is read, so nothing is rewritten and undo stays exact: a step every 3 story days, and every 7 for a changed view. A feeling reaches the prompt from strength 2 and is a reason to act (initiative) from strength 3. The same feeling on another occasion grows a step.
  - **Feelings sit alongside the relationship numbers (Eric) and never move them.**
  - **Phase B, no model call:** a checked relationship event that mattered leaves a feeling in its target. Mocked with matters 2 gives "hurt by", betrayed gives "betrayed by", rejected "shut out by", helped "grateful to", opened up "closer to", beat fairly "wants a rematch with", impressed "impressed by" ("threatened by" between rivals), teamed up "bonded with" both ways. A broken promise leaves the person waiting on it "let down by" the promiser (strength 3). A trend the change ledger confirms becomes a changed view.
  - **Phase C, inside the scene review it already makes:** the review reports feelings the scene's words show, each with a quote Python checks against the scene. It also settles the scene's open feelings by label (F1, F2…; only the owner's own). In Python, a sincere apology settles the target's hurt, betrayed, shut-out and let-down feelings about the person apologising. Settling writes a resolved row that replaces the open one, so undo reopens it.
- **Recall:** each layer has its own part and budget in the speaker's block: up to 5 remembered events and conversations, 3 open promises, 4 facts ("What Bonnie knows", the people and place here first) and 3 open feelings ("What still matters to Bonnie (feelings to act from, never to name)"). The narrator gets no feelings.
- **Initiative:** open feelings of strength 3 or more are among a character's reasons to act ("feels hurt by Maddie: ..."), after their aim and promises.
- **Tools:** `/memories` lists the layers. `/debug` prints memories remembered again, facts updated, and feelings felt and settled.
- **Not built (ROADMAP "Optional"):** hearsay, where "X says ..." is held as a claim until it's confirmed.
- **Live check:** `tools/live/live_memory_layers.py` (ROADMAP "Tests to run"), so far only dry-run with a faked model.

---

## 4. Evolving personalities

The **card is the baseline identity, and the engine never edits it.** Change is a layer of state on top of the card:

| Layer | Lifetime | Example | Where |
|---|---|---|---|
| Mood | Until the scene ends or a day passes | "Rattled: Coach praised Maddie's leadership" | `character_state` snapshot |
| Current intention | Until it's done or replaced | "Get Sam to clear her ankle without a scan" | `character_state` snapshot (Phase 3 initiative) |
| Arc changes | Durable, at most 3 active | "Has started admitting, in private, when Maddie plays well" | `memories`, `kind = arc_change` |
| Relationships | Durable | Section 2 | `relationship_state` snapshot |

**Arc changes need limits.** Add an optional card field, read only by the arc check and never sent every turn:

```json
"arc": {
  "can_change": ["Learns to lose in front of people and stay", "Rivalry with Maddie can become grudging respect"],
  "wont_change": ["Loves fashion and attention", "Never becomes a pushover"]
}
```

These come straight from each `.notes.md` file. The arc check runs during consolidation, not every turn. It reads the character's recent memories, plus their `arc` and active changes, and proposes **at most one** of three things: a new change, a stronger version of an existing one, or reversing one. It needs evidence from **at least 2 events in 2 different scenes**, so a single scene can't flip someone's personality. Anything that contradicts `wont_change` is rejected in Python.

Active changes appear in the character's prompt as "HOW BONNIE HAS CHANGED SO FAR". Later, an arc change can retire a hard line ("can now apologize to Maddie in front of the team"), and agency stops treating that line as a firm refusal.

### Card edits: built (Dec 5, 2026)

The decision: **changes are stored as small edits inside the card file**, in a list kept separate from the fields you wrote. The full format is in [STORY_PACKS.md](STORY_PACKS.md#editing-cards-inbox-changes-add-bake-and-evolve).

**Updated Dec 6, 2026:** the card file is now only the character as you designed them. How a character develops in a playthrough is stored with that playthrough (next section), so one playthrough's events never change another's characters.

- **Two keys in every card:**
  - `"inbox"`: notes in your own words.
  - `"changes"`: the edits, applied in order on top of your fields every time the pack loads.
- **Each change records:** who made it (`by`: `user` or `engine`), whether it's `pinned`, the field, the action (`add`, `replace` or `remove`), the old and new text, the reason and the date.
- **Your changes are pinned.** `/evolve` can't reword or remove a pinned change, and a stray engine edit to one is skipped with a warning when the card loads.
- **Only current changes are kept.** A change to text an earlier change put in updates that entry instead of stacking on it.
- **The written fields are only rewritten by `/bake`**, which folds the change list into them when you ask (keeping a `.bak` copy). Otherwise deleting an entry from `changes` and typing `/reload` takes that edit back cleanly.
- **Commands:** `/reload` sorts the inbox, `/add <name>: <note>` sorts a single note, and you review each placement: accept, edit, reject or keep for later.
  - Once a story has started, `/add` asks whether the note goes in the card (every playthrough) or this playthrough only. A playthrough note is pinned like a card edit.
  - `/reload` lists what changed for each character. A card edit reaches the current playthrough from the next message, under that playthrough's own changes.
  - Starting relationship values on a card shift the current values by the same amount, since a playthrough stores how far each feeling has moved from the card.
- **Trade-off you chose:** edits live in the files, so they apply to every conversation of the story, and `/undo` doesn't remove them. Your backups and git history cover the original wording.

### Development in a playthrough: built (Dec 6, 2026)

Code in `character_arcs.py`.

- **`/evolve [name]`** proposes up to 3 changes per character, and you accept, edit or reject each one. It reads three things:
  - the last 40 messages;
  - the most important memories the character knows;
  - the card as written, as an anchor against drift.

  Each change must name the event behind it.
- **Accepted changes belong to the playthrough.** They're stored in a `character_arcs` table (schema version 6): each row is the character's whole current change list, tied to the newest message when you accepted it, `ON DELETE CASCADE`. The latest row is in force.
  - `/undo` and `/retry` bring back the earlier version.
  - `/fork` copies the rows.
  - Other playthroughs and the card file are untouched.
- **Applied on top of the card** at load time, in the card's change format. A later change to the same text updates the earlier entry. Pinned card text can't be touched. Text the card already has (after `/bake <name> playthrough`) is skipped quietly. Card edits made mid-story still take effect underneath.
- **Milestones:** a time skip or a chapter summary offers a review after the batch, at most once every 20 messages. `/milestones off` stops the offers.
- **`/card <name>`** shows the character as they are in this playthrough and what changed.

### The automatic system: built (Dec 8, 2026)

This is the full version from your design. It adds automation on top of the playthrough development above: the ledger replaces raw transcript as `/evolve`'s evidence, and the milestones above become the proposal step.

**Two lists, kept apart:**

| List | Contents | Used for |
|---|---|---|
| **Change ledger** (per character) | Development backed by evidence: "Admitted Maddie played well, in private (day 9, day 14)" | Proposing card edits at milestones |
| **Plot memory** (section 3) | Events, facts, promises, who knows what | Each turn's prompt, filtered to what that character knows |

Plot memory never goes into the card. The card says who someone is; memory says what happened.

**How a change moves through the ledger:**
1. **Noticed.** After each batch, the relationship-events call (section 2) can also report a possible change ("Bonnie praised Maddie, out of character"). It's written to the ledger with the message it came from, and the model doesn't see it.
2. **Confirmed.** When the same development appears in at least 2 different scenes, it's confirmed and shows in the character's prompt as a short "how Bonnie has changed" line, so she starts acting on it before the card catches up.
3. **Proposed at a milestone.** At a time skip, the end of a chapter, or when 3 or more changes are confirmed, the engine runs the same proposal step as `/evolve`. It uses the confirmed ledger entries as evidence instead of raw transcript, and checks the card's `arc.wont_change`.
4. **Accepted.** You review it exactly like `/evolve`. Accepted edits become the playthrough's development (`character_arcs`, built), never the card file. Their ledger entries are marked as folded in, so the prompt doesn't say the same thing twice. Rejected ones are marked so they aren't proposed again unless new evidence appears.

**Undo and the ledger.** Ledger entries, the "how they've changed" lines and accepted development all live in the database, tied to their messages, so `/undo` and `/retry` remove them (section 5). Only `/bake`, which you run on purpose, writes a playthrough's development into the card file.

**Command:** `/changes <name>`: the ledger, showing noticed, confirmed, proposed and folded-in changes, with the scenes behind each one. (`/card <name>` is built.)

**As built (Dec 8), where it differs from the design above.** Code in `character_state.py`. The whole state (moods, aims, the ledger, waiting suggestions) is one dict in the `character_state` column (schema 8), saved with the batch's last message like the relationship state, so `/undo`, `/retry` and `/fork` restore it exactly.
- **Mood costs no model call.** Python sets it after each batch from what it already has:
  - the checked relationship events (section 2): the target of `mocked` is stung, the loser of `beat_fairly` frustrated and the winner triumphant, and a rival who `impressed` you leaves you rattled;
  - reactions the narration shows ("Bonnie slams her locker shut" is angry, "his face falls" is stung), counted for the character named before the cue, not one after a preposition ("breaking eye contact with Malik to glare at Eric" is Maddie's glare), for the owner of a possessive ("ignoring Maddie's glare" is Maddie's), or the speaker when the sentence opens with a pronoun that fits them. Only someone the message reached counts: a character named in a scene they aren't in isn't reacting there. Your own narration never decides how someone else feels. Not counted (live, Dec 8): a wince or a flinch at the body's own pain ("wincing when a step lands on her taped ankle"), someone else's reaction ("ignoring the trivia host's glare") or a thing's ("the glare of the stadium lights", "catches the glare from the floodlights"), and anything in a sentence of a sex scene ("glares at him through heavy-lidded eyes").

  A mood is 1 to 3 strong, and an equal or stronger one replaces it. It fades a step every 10 messages and a step when the character changes place, and a new story day clears it. It shows only in that character's own prompt ("BONNIE RIGHT NOW"), as something to act from, not to name.
- **Noticed comes from a scene review, not the relationship-events call.** The events call reads one batch and is already the busiest call, while a change shows across a scene. So one JSON call reads each finished scene once (or every 20 messages of a long one). It reports, per character, an aim and a possible change (one of their `arc.can_change` lines, or another lasting change), each with a quote. Python keeps a quote only when it's the character's own words or narration that names them.
- **Relationships feed the ledger directly, with no call.** When one of a character's views of someone (trust, warmth or respect) moves by 10 or more within one scene, that's noticed as "Warming to Maddie" or "Trusting Malik less", with the checked events as evidence. The same trend in a second scene confirms it.
- **Two scenes count as different only on another story day or at another place.** A Meanwhile cut-away right after a scene, with the same people at the same place, can't confirm what that scene showed. A scene reviewed in parts keeps one id for the same reason.
- **The ledger lives in the snapshot,** not in database rows. Fork remaps its message ids. It keeps at most 30 entries (folded and rejected ones go first), with 3 quotes each.
- **Confirmed changes** show in the character's prompt as "Changing lately (not settled yet): …", under their mood and aim. Accepted development already reaches the prompt through the playthrough's card view (`character_arcs`), so there's no separate "HOW BONNIE HAS CHANGED SO FAR" block.
- **Proposed:** at a time skip or a chapter summary, or once 3 confirmed entries wait, the engine runs `/evolve`'s proposal step with the confirmed entries and their quotes as evidence, instead of the last 40 messages. The suggestions wait for you: "[Bonnie: 2 suggested changes from how Bonnie has been changing wait for /evolve Bonnie.]" With the automatic system on, the milestone offer appears only when suggestions wait.
- **`wont_change` is read by the model and enforced by Python.** Python can't tell whether a sentence contradicts "Never becomes a pushover", so one small JSON call lists the suggestions that break one of the card's `arc.wont_change` lines, and Python drops those. It runs only for a card with limits.
- **Accepted or rejected:** `/evolve <name>` reviews the waiting suggestions (accept, edit, reject or leave for later). If none wait but confirmed entries do, it proposes from those first. With nothing confirmed, it reads the story as before (Dec 6). If the proposal step returns nothing usable, the entries are marked rejected and come back only with new evidence.
- **Current intention (aim):** read by the same scene review, with the character's own words as proof. It lasts until the review says it's done, a new aim replaces it, or 4 story days pass. It shows in the character's prompt ("Set on: …") and leads their reasons to act (below).
- **Initiative (reworked Dec 8 afternoon, Eric): from the router, goals and memory, never on its own every turn.**
  - **Reasons to act** are gathered by Python for each character, strongest first, at most 4: their aim, open promises they made ("promised: …") or are waiting on ("waiting on a promise: …"), up to 2 open feelings of strength 3 or more ("feels hurt by Maddie: …", section 3), an importance 4–5 memory from the last 2 story days that involves them, then their card goals. Only memories the character knows count. The router's prompt shows them as "REASONS TO ACT" in place of the plain goals.
  - **On a user turn, when it's relevant to the scene (Eric, Dec 8, 12:17 PM).** Python first lists the characters with you whose own reason bears on this scene. That means an aim, a promise or an open feeling that names someone here (you included), or any of those or an important memory that names this place, shares a word with the last two messages, or shares one with what a time skip found them doing. Card goals never count. Only if someone qualifies does the router's reading get an "INITIATIVE" field listing them with that reason. The reading may name one; Python checks the name. They speak once whoever you spoke to (and whoever the moment concerns) has answered, or first when nobody was spoken to, with an "INITIATIVE" line in their prompt ("Bonnie has a reason of Bonnie's own that bears on this moment (…)"). At most one a batch. The same character waits 4 of your turns before doing it again, and anyone 2 (character_state.py `INITIATIVE_GAP`, `INITIATIVE_ANY_GAP`). A lead on `/continue` counts too. A character with reasons is still ranked first when the scene has stalled, as before.
  - **At a time skip (Eric, Dec 8; narrowed at 3:27 PM):** only at a night skip, and only for someone away from you with a relevant activity or a serious concern (`time_skip.night_reasons`): a plan for tonight (an aim or an open promise about tonight, a party or a night out), being out partying (at a bar, a pub, a club or a party, or still out where they were, with the call reading them as partying), or an open feeling at strength 4 or 5 that isn't a warm one. A plain aim, an ordinary promise, a milder feeling or a card goal lets them sleep, and a morning, afternoon, evening or day-count skip offers nobody initiative. Feelings in the reasons to act carry their strength in words ("feels hurt by Maddie, strongly: …"), which the router sees too. The time-skip call (SCENE_TRACKING.md, "Time skips") can place them where they act on it, and they get a Meanwhile cut-away right after your turn, within its caps. If you later walk in on them, what they're doing counts as relevant to the scene (above).
  - **On `/continue`,** the router's reading has one more field, "initiative". It's used only when "concerned" is empty, meaning nobody has something to say about what just happened. It names one character whose reasons give them a reason to act now. Python checks the name against the characters who have reasons.
    - Someone with you speaks first, with an "INITIATIVE" line in their prompt naming their top reason.
    - Someone away gets a "[Meanwhile, at <place>...]" cut-away shown in full, opened by them, with up to 2 speakers. Only the people there perceive it (perception.py), so characters who weren't there don't know. At most 2 a story day and 3 of your turns apart; `/meanwhile off` stops them.
    - With no initiative pick, `/continue` carries on as before (someone answers anyway, or, if nobody is with you, it moves to where people are).
- **`/bake <name>: <change>` (Eric, Dec 8):** your own change to another character for this playthrough only. It's sorted into their fields like `/add`, you approve it, and it's a pinned playthrough change from the next message on, so the engine's suggestions can't reword it and `/undo` of your last turn takes it back. Plain `/bake <name> [playthrough]` still folds changes into the card file.
- **Story settings:** `"character_state": {"moods": true, "evolve": true, "initiative": true}` in story.json turns each part off or on (all on by default). `/state [name]` shows moods, aims and changes in progress.
- **Not built yet:** an arc change retiring a hard line (agency still treats every hard line as firm), the agency decision check suggesting changes between characters, and physical conditions that drift over time (Bonnie's ankle stays with narration, memory and `/evolve`).

---

## 5. Undo, retry and fork: the guarantee

**Rule:** every piece of derived state is in exactly one of two places:
1. a **JSON snapshot column on the message row** it followed (scene, agency, relationships, character state), or
2. a **row whose `last_message_id` (or `via_message_id`) references the newest message it came from, `ON DELETE CASCADE`**, with "replaced" links as `ON DELETE SET NULL`.

`PRAGMA foreign_keys = ON` is already set in `storage.py`, so SQLite enforces both. What follows:

| Action | What happens |
|---|---|
| `/undo` | `delete_turn` removes the turn's messages. Memories, knowers and arc changes built from them are deleted with them. Summaries built from them go too, which un-replaces the entries they had absorbed. `_restore_scene_from_history()` restores scene, agency, relationships and character state from the row that's now last. **The story is exactly as it was after the previous message.** |
| `/retry` | Same, for one batch. If that batch triggered a memory write, the write is undone and runs again with the new batch. |
| `/fork [turn]` | `fork_thread` must also copy memories and knowers whose source messages are at or before the fork point, **remapping old message ids to new ones.** Both copies are in id order, so the mapping is a zip of the two id lists. |
| Crash or Ctrl+C | Everything runs inside `_atomic()`, so the whole turn rolls back, memory writes included. |

**Old threads:** schema version 7 (Dec 7) adds a `perception` column to each message: who perceived it, decided once when it's saved, so undo, retry and fork restore it with the row. Messages saved before it go by the scene state saved with them. Schema version 4 (built) adds the `relationship_state` column. Threads that started before it begin from the card baselines. Schema version 8 (Dec 8) adds the `character_state` column. Threads that started before it begin with no moods, aims or ledger, and their earlier scenes count as already reviewed. Schema version 9 (Dec 8) adds the memory layer columns (`layer`, `subject`, `attribute`, `times`, `source_id`; section 3). Older facts become the semantic layer and everything else the episodic layer. The `memories` and `memory_knowers` tables came with memory (section 3).

**Tests to write first** (offline, fake model):
- Play N turns, copy all state, play one more, undo. All state equals the copy.
- Undo past a consolidation: the merged entries come back.
- Retry the batch that triggered a memory write: no duplicate or orphaned memories.
- Fork at turn K: the copy holds exactly the memories built from turns up to K, with valid ids.
- Telling someone a secret, then undoing: they no longer know it.

---

## 6. Build order and cost

1. **Context budget.** Use a recent window plus a token count, so long stories stop overflowing. This is needed before anything else. ✅ Built Dec 6.
2. **Relationship state.** Snapshot column, loader, event call, arithmetic, prompt block, agency switching to live trust, `/relationships`, plus the undo tests. ✅ Built Dec 6.
3. **Memory store.** Tables, extraction at scene boundaries, who-knows-what, retrieval, consolidation, the fork remap. ✅ Built Dec 6.
4. **Character state.** Mood, then current intention (Phase 3 initiative), then arc changes. ✅ Built Dec 8.

**Model calls per user turn:** today there's 1 decision check, up to 4 router calls, up to 4 scene updates and up to 3 replies. This adds **one relationship-events call per batch**, plus a memory extraction at scene boundaries (about every 12 to 16 messages). Consolidation and arc checks are rare. In return, prompts stop growing without limit, so long stories get faster, not slower.

**As built (Dec 8), character state adds:** one scene-review call per finished scene (or per 20 messages of a long one), and, only at a milestone when confirmed changes wait, one proposal call per character plus one `wont_change` check for a card with limits. Initiative adds no call: it's one more field in the `/continue` reading, and a Meanwhile cut-away is one extra batch, at most twice a story day. Moods add no call.
