# Roadmap

Goal: a multi-character storytelling engine in an easy-to-read, plot-heavy style similar to Harry Potter. Characters have detailed relationships with the user's character and with each other, and those relationships, along with the characters' memories and personalities, evolve as the story goes on. Narration carries the important scenes; everyday scenes use light dialogue and move fast. Everything runs locally on Ollama (`qwen3.5:9b`). A web UI or app is the eventual front end.

This file covers where things stand and what's next: the urgent work, the tests to run, and the work saved for later. Below that are the problems still open, then everything already done. The detailed history of each phase, with the live test results behind each decision, is in [BUILD_LOG.md](BUILD_LOG.md).

*Last updated Dec 7 (night): the remaining offline tests are written and pass, 568 in all (new: presence 22, relationship checks 29, secret guard 4). They found two errors, both fixed: the secret guard flagged someone else's ankle ("Maddie's ankle", "her ankle" about Maddie), and the relationship log showed stray speech marks. The live scripts for tasks 14, 16 and 17 are written and dry-run, but the live runs were stopped before their results were read (Eric left), so they come first next session.*

## Contents
1. [Status at a glance](#status-at-a-glance)
2. [Urgent open tasks](#urgent-open-tasks): do these next
3. [Tests to run](#tests-to-run): written but not yet tested, or not yet seen live
4. [Saved for later](#saved-for-later): waiting on Eric, planned features, and optional work
5. [Later phases](#later-phases)
6. [Open errors and problems](#open-errors-and-problems)
7. [Completed tasks](#completed-tasks)
8. [Fixed errors](#fixed-errors)
9. [Hardware and context size](#hardware-and-context-size)
10. [What's built](#whats-built)
11. [Settled decisions](#settled-decisions)

Each task says what "done" looks like. Task and error numbers are kept as they were, since BUILD_LOG.md and the other notes refer to them, so the numbers here aren't in order.

## Status at a glance

| Phase | What | Status |
|---|---|---|
| 0 | Groundwork: tests, `.gitignore`, requirements | ✅ Built |
| 1 | SQLite persistence, `/undo`, `/retry`, `/fork`, an engine separate from the terminal front end | ✅ Built |
| 2 | Story packs, motives, style examples, the narrator, momentum, reply length | ✅ Built |
| 3 | Character agency and persuasion, echo guard, reply clean-up, private fixed facts | ✅ Built, with a live agency check (`tools/live/live_agency.py`) |
| 4.1 | Context budget, now at 32k | ✅ Built |
| 4.2 | Relationship state, including persuasion → trust | ✅ Built |
| 4.3 | Memory | ✅ Built |
| 4.4 | Card edits, `/evolve`, `/bake` | ✅ Built |
| 4.4 | Character state (mood, intention), initiative, the automatic evolving system | Not started |
| 4.5 | World lore: places | `places.json` loads rooms, aliases and doors for perception (Dec 7). Place details in prompts not started (task 11) |
| 4.6 | Supporting cast and walk-ons | Steps 1–4 and 7 built. The rest is parked as optional (Eric, Dec 7) |
| — | Routing and scene tracking: the model reads, Python decides; no location means not here (Dec 7) | ✅ Built and tested offline. Live check open (task 13) |
| — | Python-first decisions: place matching, presence, relationship event checks (Dec 7 evening) | Built and tested offline (Dec 7 night). Live check open (task 16, step 3) |
| — | `perception.py`: who perceived what (Dec 7, from Eric's guide) | ✅ Built and tested offline. Live check open (task 17) |
| 5 | Style tuning and training data | Not started |
| 6 | Web UI or desktop app | Not started |

## Urgent open tasks

Do these first, in this order:
1. **Commit and push** (task 1). Nothing has been committed since 4984506, so none of the Dec 7 work is on GitHub yet.
2. **Run the live checks** under [Tests to run](#tests-to-run). The offline tests are done (Dec 7 night). The scripts are ready; see "Next live session" there.
3. **Live check of perception** (task 17): the apartment cases in the scene battery, then a long play with `/pov` on. Perception changes what every character's prompt contains, so check it before building on it.
4. **Place people plausibly after a time skip** (task 15). This replaces the Dec 7 rule that a time skip unplaces everyone.
5. **Finish the rivalry fixes** (task 8d). Coach and sponsor setups still read as Eric's proposals, and competition events are still a minority.

### 1. Commit, push and retire the old copy (only this is left; the rest ✅ Dec 6)
**Left:** commit the work since 4984506 (tasks 8b–8d, the outcomes call, the long-play rewrite, the Dec 7 router and scene changes, the Dec 7 evening Python-first, relationship and Pitch Rivals changes, and perception), push from GitHub Desktop, and delete the empty OneDrive folder once nothing has it open. `tests/live_scene_battery.py` is now only a pointer to `tools/live/live_scene_battery.py` and can be deleted.
- **Done when:** a fresh clone runs `main.py` and the test suite passes.

Done Dec 6:
- **Move** `pitch_rivals/` to `stories/pitch_rivals/`.
- **Upload** every file listed in error 1.
- **Delete** `__pycache__/`, `character.py` and the old `characters/` folder.
- **Retire the old copy:** archive or delete the OneDrive clone, or re-clone it from GitHub.

### 15. `process_time_skip`: place people plausibly after a time skip (new, Dec 7)
- **What it is:** a step in `scene_manager.py`, run once per time skip, that decides where everyone is afterwards instead of unplacing them. It replaces the Dec 7 rule and its two tests (`test_time_skip_leaves_the_others_unplaced`, `test_time_skip_leaves_nobody_in_last_nights_place`).
- **Python first, no model call:**
  - The message's own events win.
  - Established locations are kept by default. Someone at a resting place (home, a dorm, a hotel room, an apartment) or asleep stays put.
  - People who were together stay together: one answer per group.
  - Someone unplaced stays unplaced.
  - Nobody joins Eric at a new place unless the narration says so (task 14, check 2).
- **A model call, only for people Python can't settle:** someone at an activity or transit place (a bar, a party, the stadium, a car, "Outside"), travelling, or in the middle of something. It gets the skip ("next morning", "Saturday"), each such person's last location and company, their recent lines and memories, their routine (the `routine` field proposed in the character guide, which `story_pack.py` would need to load), and the known places. It returns, per person, a location, a basis (stayed, went home, routine, story) and a short reason. Never assume everyone returns home.
- **Python validates:** the location is a known place (recorded locations, the pack's places once task 11 lands, or the character's home or routine), not a spot in a room; groups stay together; nobody lands in Eric's new scene unless they were with him and he didn't move; nothing contradicts the fixed facts; and no location gives away a private fact (Malik "at his agent's office").
- **Inferred, not established:** an inferred location is marked as such (a `location_source` of narrated or inferred, snapshot version 3), shown softly in prompts ("probably at the dorm"), and any narration overrides it.
- **Moving the story on:** only through basis "story", at most one per skip, and shown in `/debug`.
- **Detection:** a "time" event in the scene call (no extra call), with the header pattern as a fallback, weekdays included. Only Eric's narration starts one, and later a `/skip` command.
- **Cost:** one extra call, about 2 to 7 seconds, and only when someone needs it.
- **Done when:** offline tests cover each rule, and a live play with a night-to-morning skip shows dorm-mates together in the dorm, a late-night bar group placed plausibly, and nobody in Eric's new scene who wasn't narrated there or with him.

### 8d. Make Pitch Rivals about the rivalry, not the ankle (two fixes left)
**Left:**
- **Setups still read as Eric's proposals.** The armband swap and the Volta shoot were refused as significant proposals (2 refusals, down from 4). Both are decisions made by Coach or a sponsor that Eric only passed on.
- **Competition events are 4 of 11.** The rest are mostly teasing, the rivalry's banter. "Most are competition ones" is only nearly met. Recount after the Dec 7 evening teasing-versus-mocking change (task 16, step 3).
- **Done when:** in a long play, the ankle comes up only around Bonnie, and most relationship events are competition ones (`beat_fairly`, `impressed`, `teamed_up`).

**Moved to [Tests to run](#smaller-checks):** the live check of the Dec 7 evening reframe, and the secret guard's "her ankle" gap.

**Done Dec 7 evening (Eric: frame the story around the rivalry; the ankle a well-kept secret that can get better or worse):**
- **Bonnie's card:**
  - Her personality no longer names the ankle. She deflects "how she's holding up" with a dig at Maddie.
  - The ankle is now her last secret, not her first. It reads as a sore ankle that flares with hard matches and would heal with rest and real treatment.
- **The private fact** says it comes and goes: rest and treatment help, hard matches and playing through it hurt. Its keys are unchanged.
- **A new outline line** frames the season as rounds of Bonnie against Maddie: the opener, Duke, Durham, the ACC tournament.
- **Injury talk in the side voices became rivalry and data talk:** Sam's "If it hurts on the stairs" line, and the student trainer's ice-bath and "it's nothing" lines.
- **The author notes** say how it gets better or worse, and that `/evolve` can rewrite her secret once it changes in play.
- **How it changes over time today:**
  - narration shows it;
  - memory records it;
  - `/evolve` updates the card.
  Tracking it as character state (a condition that drifts with rest and matches) belongs to task 10.

**Done Dec 6:**
The story's goal is the relationships as the characters compete and try to perform. The ankle was in Bonnie's, Maddie's and Malik's cards, three private facts with the same keys, and a walk-on hook ("every player's injury log"). For a 9B model, the word that appears most gets used most, and gets attached to whoever is speaking (error 10).
- **Kept one ankle fact, Bonnie's.** ✅ Maddie's and Malik's "noticed" facts are gone. Maddie's ankle secret became a competition one (she rates Bonnie as the best she's played with, and keeps a notebook on her from film). Malik's ankle note and "watched her limp" knowledge became "comes to her games" and "their best stretches came when Coach played them on the same side". The student trainer walk-on no longer "sees who limps". If anyone learns about the ankle in play, memory and the secret guard handle it. The author notes say how each would act then.
- **Swapped the injury-log hook** ✅ for five competition hooks: the split captain's armband for the home opener, the GPS sprint leaderboard (tied), Friday's pair-graded small-sided game, an FSU captain's podcast jab at both, and a joint Volta skills video. 12 hooks in all.

**Live results:**
- **Run 4 (36 turns, old script):** the ankle is down to 0.36 mentions a turn, and Malik never raised it. Maddie mixed it up once and mocked it publicly three times. Since then the secret guard also checks people not in on a fact when they aim it at its owner.
- **Run 6 (38 turns, rewritten script, Dec 6 night):** six competition scenes. A new outcomes call reads the user's narration, so plays like "Bonnie's cross finds Maddie" become `teamed_up` or `beat_fairly`.
  - Events: 3 teased, 3 teamed_up, 2 mocked, 1 beat_fairly, 1 rejected, 1 praised. Mocked fell from 11 to 2.
  - Bonnie and Maddie warmed through the matches: warmth −40 to about −22 and −25.
  - The ankle came up only with Bonnie present, apart from Malik's "her ankle" line (see [Smaller checks](#smaller-checks)).

## Tests to run

The offline suite passes: 513 tests (Dec 7 late evening, with perception). Eric skipped tests for the Dec 7 evening round only, and normal testing resumed with perception: run the whole suite after each change (`python -m unittest discover -s tests`). Live checks need Ollama running, and their outputs go under `data/live_runs/`.

In order:
**Next live session (scripts ready, Dec 7 night):** on Eric's machine, with outputs in `data\live_runs\`: `tools/live/live_relationships.py`, `live_scene_battery.py 3`, `bonnie_leaves_battery.py 3`, `live_perception.py`, `live_presence.py`, `live_persuasion.py --runs 2`, then the long play through `count_calls.py`. Compare with the Dec 7 afternoon results (battery 72/72, Bonnie-leaves 27/27, long play 38 of 38 answered).

**First results (Dec 7, 4 PM, partial; outputs in `data\live_runs\dec7e_*`):** unit tests 568 OK on Eric's machine, Bonnie-leaves 27/27, scene battery 81/93. Every old battery case passes, but 4 of the 7 new apartment cases fail 3 of 3, so they are real bugs, not model noise. **Fix these first:** "my room" said by its owner leaves Maddie unplaced; a room named by its alias puts Eric in the Living Room; a room the apartment doesn't have gives the Living Room instead of the apartment; shutting a door unplaces Maddie. Relationships: quotes found 13 of 13, 3 ambiguous, 1 private, none relabelled, mocked 4 of 6 banter events (Dec 6: 73 to 92%). Perception ran to the end without errors (transcripts not read yet). Presence, persuasion and the long play didn't run.

1. **Task 16, step 3:** one live relationships run. Step 2 ✅ (Dec 7 night).
2. **Task 17:** the live check of perception.
3. **Task 14:** four scene presence checks to script into the next live plays.
4. **Smaller checks** (below): the rivalry reframe live, the "her ankle" guard test, persuasion succeeding live (error 18), and two errors to keep watching.

### 16. Test the Python-first changes (Dec 7 evening; steps 1 and 2 ✅, step 3 left)
**Dec 7 night:** step 2 is done: `tests/test_presence.py` (22 tests: place labels, statuses, building versus room, `/continue` places) and `tests/test_relationship_checks.py` (29 tests: quotes, doubtful sentences, privacy and witnesses, error 35, teased versus mocked, the log, "lately", silent characters, undo). No logic errors found; the log's speech marks were fixed in `evidence.clip`. Step 3's script, `tools/live/live_relationships.py`, now adds banter turns and prints Python's checks at the end (quotes found, ambiguous, private, relabelled, mocked share).

Written Dec 7 evening with no test runs at all, at Eric's request: only a syntax check (`py_compile`). Step 1 was done the same night, with the perception work. What changed is in BUILD_LOG.md, "Dec 7 evening: Python decides more". In short:
- `presence.py` (new): place labels are normalized (case, "&", punctuation, a leading article), matched to recorded places in three tiers (exact, same place, main word), and new ones tidied ("the parking lot" becomes "Parking Lot"). It also gives each character a status (here, silent, unavailable, elsewhere, unplaced) and who perceives the scene.
- `scene_manager.py`: `match_location` and the new `resolve_location` use it, so one place keeps one label; `eligible_characters`, `presence()` and `perceivers()` come from it. `memory.present_at` now calls it too.
- `evidence.py` (new): finds the sentence behind a model's reading and flags a left-out "not", questions, suggestions and whispers.
- **Later the same evening:** teasing versus mocking is decided by Python from what the messages show, and feelings show a day's movement before a band changes (BUILD_LOG.md).
- `relationships.py`: the events call now asks for `"quote"` and `"ambiguous"` instead of `"public"`. A new Python check (`verify`) drops events whose quote isn't in the messages, stores the supporting sentence and who said it, marks events ambiguous (applied at half strength, no witnesses), makes whispers and texts private, and settles teased-versus-mocked clashes. The target's view changes only if they perceived the message (error 35). The last 20 checked events are kept in the state and shown in `/relationships` and `/debug`.

**Step 1: run the existing suite ✅ (Dec 7 late evening).** The two relationship tests below needed the expected updates (their fake events now carry quotes), and the rest of this round passed unchanged. What was expected to need updating:
- `test_context_and_relationships.py`, `test_bad_events_are_dropped`: parsed events now also carry `"quote"`, `"ambiguous"` and `"sore_spot"`.
- `test_tension_reaches_the_router`: its fake events have no quote or reason, so they now count as ambiguous and apply at half strength, and Alex's tension stays under 30. Give the fakes quotes from the messages.
- Any other test whose fake events have neither a quote nor a reason that matches the messages: same reason.
- Scene tests that expect a lowercase place as the model gave it ("the locker room" is now stored "Locker Room"), or a place string that now resolves to a recorded label ("the stadium" becomes "Cobb Stadium").
- Everything else should pass unchanged: `eligible_characters` and `present_at` were rewritten to give the same lists as before.

**Step 2: new offline tests to write** (a new `tests/test_presence.py`, plus additions to the relationship tests):
- Places:
  - "The Rat", "the rat." and "rat" match; so do "Bonnie’s Room" and "bonnie's room", and "&" and "and".
  - A bare room finds its full label; a building finds the recorded words ("cobb stadium" gives "Cobb Stadium"); "the stadium" finds "Cobb Stadium".
  - "home" never means "Bonnie's Home"; "the park" doesn't match "Park Street Café".
  - With two locker rooms on record, `near` picks the one in the same building, and otherwise there's no match.
  - Resolving: "the parking lot" gives "Parking Lot"; "Cobb Stadium / Tunnel" keeps its new part; "Volta shoot" and "The Rat" stay as written.
  - `/continue stadium` finds "Cobb Stadium".
- Presence:
  - Each status, in the user's scene and off-screen. The user is unplaced, so everyone is together. An old snapshot without "version".
  - Silent characters perceive; unavailable ones don't.
  - `eligible_characters` and `present_at` give the old lists on the existing fixtures.
- Relationship checks:
  - A verbatim quote is not ambiguous, and the sentence and its speaker are stored.
  - A quote that isn't in the messages is dropped and listed in `report["dropped"]`.
  - A quote that only partly matches is ambiguous and applies at half strength.
  - Ambiguous because of who says it or what the sentence is:
    - reported speech (Bonnie says "You lied to me!" for "Maddie betrayed Bonnie");
    - Eric's narration credited to Eric without naming him or saying "I";
    - a quote that leaves out a "not";
    - a question or suggestion for an act.
  - Teased and mocked from the same words: one is kept as ambiguous, the other dropped.
  - A whisper, a text or "alone with" makes the event private, so there are no witnesses.
  - A target who wasn't in the message's scene keeps their view, while witnesses still change (error 35).
  - Someone who walks in halfway through a batch witnesses only what comes after.
  - Ambiguous events never move witnesses.
  - The log keeps 20 events, survives snapshot, restore and `/undo`, and old states without a log still load.
  - `/relationships` shows "Recent events".
  - Outcome events (Eric's narration) keep full strength, with the narration sentence as evidence.
- Teasing or mocking (added Dec 7 evening, also untested):
  - "mocked" with no sign of an edge is held as ambiguous (half strength).
  - "mocked" said with a grin, or taken in good part, is read as "teased", with "(in fun)" added to the reason.
  - "teased" that makes the target flinch, or that names a private fact about them ("your ankle", from the fact's keys) or two words of one of their fears, is read as "mocked".
  - Rivalry alone (Bonnie dislikes Maddie) is not an edge.
  - "mocked" keeps matters 2 only on a sore spot or a visible sting in public; "teased" is never 2.
  - "laughs at her" is an edge; "laughs" is fun.
  - The log and `/debug` show what the model said and the signs.
- Relationship changes showing:
  - A day's +8 of warmth and trust shows as "warming to them lately" (likewise cooling, and more or less impressed) before a band changes. `test_describe_view` should still pass, since the views start with no movement.
  - A silent character in the room is in the speaker's feelings block, and in who hears a secret.

**Step 3: live checks** (Ollama):
- `python tools/live/live_relationships.py` (now prints evidence, ambiguity and dropped events). Measure:
  - how often qwen's quote is really in the messages (aim: at least 9 in 10);
  - how often it says ambiguous;
  - how many events are dropped or halved;
  - the call's time (it was 1.9 s on average).
  The ice pack handed over "quietly, away from the others" should come out private.
  Add rivalry banter to its turns, and count events by type before and after Python's call on teasing versus mocking. The Dec 6 runs had 73 to 92% "mocked"; aim for "mocked" only where the words sting.
- The scene battery (3 passes) and the long play: the same pass rates as Dec 7 (72/72, 38/38), and one label per place in `/scene` (no "Stadium" beside "Cobb Stadium").

**Risks to watch:**
- Pattern words are English-only.
- Ambiguous events are halved, not dropped, so a misread still counts a little.
- A model that paraphrases its quote will have more events halved.

- **Done when:** the suite passes with the updates above, the new tests pass, and in the live relationships run most events carry a quote that's in the messages and the ambiguity marks look right.

### 17. Live check of `perception.py` (built Dec 7 late evening; tested offline)
**Script ready (Dec 7 night):** `tools/live/live_perception.py` (an apartment with Bonnie's and Maddie's bedrooms: a kitchen whisper, a text to Malik, a shut door, glass breaking, Malik listening at the door, then each character's own transcript). Not run yet.

Built from Eric's "perception.py development guide" (Dec 7). How it works, and what changed from the guide and why, is in [PERCEPTION.md](PERCEPTION.md). In short:
- Each message stores who perceived it (full, saw, heard, noise or nothing), worked out by Python from where everyone is and how the words were delivered (normal, whisper, call, text or phone). No new model calls: the router's reading gained `delivery` and `to`, for the user's message only.
- Every prompt and record goes by it: each character's transcript, the narrator, who the router may pick, memory knowers, the secret guard, relationship witnesses and each character's scene description.
- Locations can be rooms (`Apartment / Kitchen`), doors and eavesdroppers are in the scene state (version 3), and a pack can list its rooms in `places.json`.
- The terminal shows what Eric perceives (`/pov`, Eric's decision Dec 7). A `/continue` at another place is a cut-away shown in full.

**Offline:** `tests/test_perception.py`, 60 tests covering every test in the guide. The full suite passes (513).

**Live, with Ollama:**
1. `python tools/live/live_scene_battery.py 3`: the seven new apartment cases (rooms by alias and by owner, a room the apartment lacks, a door closed behind someone leaving, a door that moves nobody, listening at a door, someone whose room was unknown shown in a room), and the old cases at their Dec 7 rates.
2. `python tools/live/live_long_play.py` with `/pov` on (the default): every turn answered, and nobody answers talk they couldn't hear.
3. A short apartment scene, played by hand or scripted: a whisper with someone watching, a shout through a closed door, a text to someone elsewhere and their reply, and Malik listening at a door. Check what each character got in `/debug`.

**Behaviour changes to watch:**
- Someone recorded in another building no longer answers a normal-voice call by name. They need a text, a phone call, or a router reading that says so.
- In new threads a building alone is "room unknown": someone recorded at `Cobb Stadium` doesn't hear normal talk in `Cobb Stadium / Field`. Threads saved before version 3 keep the building as one room. Watch the long play for unanswered turns.
- Agency doesn't use perception yet: someone who only saw a whispered proposal can still be given a position on it.
- Trimming a low-tier reply to one narration beat can cut its delivery word ("whispers"), and then the line counts as normal talk.
- The word lists are English only.

**Open (Eric):** a muffled tier for open doors (see [Saved for later](#saved-for-later)).

- **Done when:** the apartment cases pass 3 of 3, the old battery cases and the long play keep their Dec 7 rates, and no character answers or remembers something they couldn't have perceived.

### 13. Live check of the Dec 7 router and scene changes (steps 1 and 3 ✅; step 2 parked)
Steps 1 and 3 passed Dec 7 (results at the end). Step 2, the supporting-cast and walk-on scripts, is parked with the other side-character work (Eric, Dec 7; see [Saved for later](#saved-for-later)).

What changed is in BUILD_LOG.md, "Dec 7: the model reads, Python decides". Run with Ollama up:
1. `python tools/live/live_scene_battery.py 3`: all 22 cases, including the six new ones (time skip with "the two of them", leaving without a destination, leaving while someone sleeps, a character narrating their own exit, someone unplaced shown in the scene, a pronoun after a name).
2. `python tools/live/live_supporting_cast.py` and `live_walk_ons.py`: "Priya, …" still goes to Priya, and "the defender from earlier" still reaches the same walk-on (the cue hint now asks for her name in `"addressed"`).
3. `python tools/live/live_long_play.py`: every turn answered. Compare the number of router and scene calls per turn, and seconds per turn, with run 6.
4. Things to watch: batches that feel too chatty (a second speaker from `"concerned"`) or too quiet (one answer where two were natural), and characters left out of a scene after a time skip until they're called.
- **Done when:** the battery passes at least as well as before, every long-play turn is answered, and router calls drop to about one per batch.
- **Dec 7 results:** three live passes (`data/live_runs/dec7_*`, `dec7b_*`, `dec7c_*`). After the afternoon fixes: battery 72/72 (24 cases), Bonnie-leaves set 27/27, about 29 s a long-play turn, and the scenes stay apart. Five long-play turns went unanswered (20, 22, 24, 28, 29): Bonnie and Maddie, frozen by a refused proposal, weren't brought to the home opener or the Volta shoot, and "Armband swap. Bonnie, your half" didn't count as calling her. Both were fixed, and the final rerun (`dec7d`) answered all 38 turns. One misread is left: Maddie "treating the hallway like a personal runway" read as leaving the hotel room (see BUILD_LOG.md). Left: step 2 (supporting cast and walk-ons).

### 14. Scene presence checks for future live plays (new, Dec 7)
Four checks to script into the next live plays. For each: what already covers it, and what's left.
1. **An off-scene character stays out of a conversation about them.** Bonnie and Maddie in the hotel room talk about Malik, who is in Miami, and Eric mentions him without calling him. Malik must not answer, and later must not know what was said. (Malik replaces Priya while side characters are parked, Eric, Dec 7.)
   - **Covered:** a character's question to someone off-scene doesn't bring them in (the router's later picks only use the people in the scene), and memory and the secret guard go by who was present (`tests/test_memory.py`, off-screen scene test).
   - **Left:** the live check. Error 33 (the shared transcript) is fixed offline by perception (task 17), 34 (a mention counted as a call) is fixed offline, and 35 (relationship target) is fixed and tested offline (task 16).
   - **Live check (script ready Dec 7 night, not run):** `tools/live/live_presence.py`: the hotel-room talk about Malik, "*I head out to the parking lot.*" (check 2), then Monday at the Pike house where Eric asks Malik what's new, and Bonnie tells him.
   - **Done when:** Malik never speaks in the hotel scene, doesn't refer to what was said there until Bonnie tells him, and his relationship numbers don't move from it.
   - **Keep apart:** not knowing first-hand is different from being told. If Bonnie later tells Malik what was said, Malik should know it from then on.
2. **The user moves without naming anyone, and nobody follows.** Built Dec 7: only the user's first location brings people along.
   - **Covered:** offline (`test_a_move_without_a_time_skip_keeps_the_others`), and live in the battery case "room-level move keeps hierarchy", where nobody else may change.
   - **Live, Dec 7 afternoon:** the battery case and a new "the user moves alone" case pass 3 of 3, and in the long play only the named Malik joined Eric at the fence. Left: a long-play beat with no names at all ("*I head out to the parking lot.*").
   - **Done when:** the battery case passes 3 of 3, and in the long play nobody follows Eric unless the narration or a call brings them.
3. **Time skips place people plausibly.** Bonnie and Maddie asleep in the dorm at night are still together in the dorm in the morning.
   - **Covered:** nothing. Today's rule (Dec 7) is the opposite: a time skip in Eric's scene header unplaces everyone the message doesn't place, except people already at the new place. Weekday headers ("*Saturday, the home opener.*") weren't recognised at all; since the Dec 7 afternoon fixes they place Eric and count as time skips (offline only).
   - → Task 15.
4. **Leaving without a destination gives no known location.** Built Dec 7.
   - **Covered:** offline (`test_leaving_while_someone_sleeps`, `test_own_exit_past_someone_asleep`). Live, when Eric narrates it: 3 of 3 in the battery and the Bonnie-leaves set.
   - **Live, Dec 7 afternoon:** a character narrating their own exit ("*I slip out of the room*", "*I ease the door shut behind me*") now passes 3 of 3, after the fixes (the speaker's name counts for their own "I", closing a door behind you prompts a scene call, and Python marks someone the narration says is asleep as unavailable). ✅
   - **Gap:** an exit said only in dialogue ("I'm heading out." with no narration) moves nobody, because spoken words never make a scene event. Decide whether a character's own spoken exit should count.

### Smaller checks
- **The rivalry reframe, live (task 8d):** a long play in which the ankle comes up only when the narration shows a sign or Bonnie is alone with someone she trusts, and never in front of people who don't know. Count mentions a turn against run 4's 0.36.
- **The secret guard and "her ankle" (task 8d).** Malik said "too lit for a close-up of her ankle" in run 6. "her" is now among the guard's pointing words (`_POINTING` in `secret_guard.py`) for anyone not in on the fact, but no test covers it, and it doesn't check that the fact's owner is the one being talked about. Write a test that catches "her ankle" about Bonnie from someone not in on it, and decide whether "her ankle" about someone else (Maddie's own sore ankle, say) should still pass.
- **Persuasion succeeding live (error 18):** a scene with a softer proposal aimed at Malik (easygoing), to reach convinced, reluctant and pressured.
- **Keep watching:** whose fact is whose (error 10). Priya's brush-offs (error 7) are parked with the side characters.

## Saved for later

Not urgent. First what's waiting on Eric, then planned features in order, then optional work to do only if it turns out to be needed.

**Waiting on Eric:**
- **A muffled tier for open doors** (task 17). In the strict table an open door and a closed one give the same result, so door state changes nothing yet. Decide whether an open door should let pieces of normal talk through to the next room (one more column in `RULES`).

**Planned features, in order:**
1. **Character details on demand** (task 9).
2. **Character state and initiative** (task 10), including Bonnie's ankle as a condition that drifts.
3. **Places** (task 11).
4. Then [Later phases](#later-phases): style tuning (5) and a web UI or app (6).

**Optional: side characters, parked (Eric, Dec 7).** Don't work on the supporting cast or walk-ons yet:
- **The rest of the supporting cast** (task 12).
- **The supporting-cast and walk-on live scripts** (task 13, step 2): "Priya, …" still goes to Priya, and "the defender from earlier" reaches the same walk-on.
- **Priya's brush-offs** (error 7): keep watching when side characters come back.

**Optional, only if needed:**
- **A router shortcut for one-to-one lines** (task 18), only if turns feel too slow.
- **Free about 0.5 GB of VRAM** so the model fits on the GPU (task 2, step 4; error 3).
- **Drop the model's vision part,** which might free up to about 0.9 GB, if VRAM stays tight (see [Hardware and context size](#hardware-and-context-size)).
- **A meaning check for secret slips** that use no key word, or where someone treats Bonnie's ankle as their own (task 8b, error 10). It's a model call costing about a second a reply, so only if those slips keep coming.
- **Flag non-Latin characters** in English replies (error 12), only if it happens again.

### 9. Character details on demand (new)
The way to give characters much more description without overloading a 9B model.
- **What it is:** an optional card field of short facts, each with trigger words:
  ```json
  "details": [{"when": ["ballet", "dance"], "text": "Did ballet until 14; still stretches like a dancer."}]
  ```
- **How it works:** a detail goes into the character's prompt only when its trigger words appear in the recent messages, the way task 11's places will work. So a card can hold pages of background, but each turn carries only what the scene touches.
- **Size cap:** about 600 characters of details per turn.
- **Done when:** offline tests cover matching and the cap, and a live check shows a detail coming up when its topic does.

### 10. Phase 4.4: character state and initiative
- **Character state:** each character's mood and its cause (fading over time), plus their current intention, stored in the per-message snapshot so `/undo` restores them.
  - A physical condition belongs here too, such as Bonnie's ankle (Dec 7, task 8d): better with rest and treatment, worse with matches and playing through it. It would be shown through signs in her prompt, not named.
- **Initiative:** characters propose plans through the same decision check. Off-screen they can act alone, as a "Meanwhile…" beat or an off-screen scene, with a cap on solo actions. Hidden actions are known only to the characters who saw them.
- **The automatic evolving system** (tentative), designed in [RELATIONSHIPS_AND_MEMORY.md §4](RELATIONSHIPS_AND_MEMORY.md):
  - a change ledger: noticed, then confirmed, then proposed at a milestone, then accepted;
  - an optional `arc` card field limiting what can change;
  - a `/changes <name>` command.

### 11. Phase 4.5: places
- **What it is:** a `places.json` per pack, as designed in [LORE_PLACES.md](LORE_PLACES.md).
- **Started Dec 7 (perception):** `places.json` is loaded and checked (`story_pack.load_places`, `places.py`), and its rooms, aliases, owners and doors are used (PERCEPTION.md). Neither pack has one yet. Left: the prompt part below.
- **How it works:** the list of place names is always sent. The current place gets its full details, and places mentioned recently get a summary.
- **Later:** a story calendar and an in-story clock.

### 12. Phase 4.6: the rest of the supporting cast
- **Step 6, relationships:** side characters become relationship *targets*. The main characters' views of Coach Reyes are tracked, but Coach's views aren't.
- **Step 5, presence:** a light `extras` list per location, so the narrator knows who's actually around.
- **Promotion:** suggest moving a walk-on who keeps coming back into `supporting_cast`.
- **Flirting's side effect:** flirting with someone in a relationship adds tension for their partner. It's in the design but not built.

### 18. Router shortcut for one-to-one lines (optional; only if turns feel too slow)
Eric, Dec 7: not needed unless the time per turn feels too long.
- **What:** Python picks the speaker with no router call when all of these hold:
  - thinking is off and it's not a /continue;
  - the user's line opens with one name, and that character is in the scene;
  - there are no group words ("you two", "everyone"), and the user's narration names nobody else;
  - nobody present is tense with that character (the relationship router note).
- **Saves:** about 6.5 s on those turns (the router was 21% of long-play time).
- **Costs:**
  - No reading, so no unprompted second speaker from "concerned". A second speaker comes only if the first reply calls someone by name.
  - Intensity is reused from the last batch, or "low" for short lines.
- **/continue brings the room back:** it always uses the router, which reads the moment, the first reply included, so others can cut in.
- **Before building:** count, in the Dec 7 long-play logs (`data/live_runs/dec7d_*`), how many second speakers came from "concerned" on turns that opened with one name. If it's rare, the shortcut costs little.
- **Done when:** offline tests cover each condition and /continue. A long play is faster on one-to-one turns, with no batch that should have had a second voice.

## Later phases

### Phase 5: Style and model training
- **Example-based tuning (ongoing):** write example turns per pack and refine them with `/reload` and `/retry`.
- **`/keep`:** save a turn you like, or your rewrite of it, to a training set.
- **Regression scenes:** a fixed set of scenes rerun after every style change, including the pressure tests from CHARACTER_FORMAT.md.
- **Fine-tuning (optional):** once a few hundred kept turns exist, and only if prompting stops improving the style, train a LoRA adapter outside Ollama.
  - Check VRAM first: training a 9B in 8 GB is tight.
- **Model choice:** recheck when hardware changes. See the measurements above.

### Phase 6: Web UI or desktop app
- **The server:** a local web server (for example FastAPI with WebSocket streaming) on top of the event-based engine.
- **Streaming text:** needs a small engine change.
- **Pickers and buttons:** a story and conversation picker, plus undo, retry, fork and continue.
- **Side panels:** scene, decisions, relationships (with reasons), and each character's mood and changes.
- **A story-pack editor.**

## Open errors and problems

Problems still open, improved but worth watching, or fixed in code but not yet seen live. Each points to the task that deals with it. Fixed errors are under [Fixed errors](#fixed-errors).

### Performance and limits
- **3. The model doesn't fully fit on the GPU.**
   - Since task 2, the context is 32k and 19% of the model sits on the CPU.
   - Your other apps use about 1.4 GB of the 8 GB of VRAM before the model loads. Rechecked Dec 6 evening: 1.64 GB, still 19% on the CPU at about 26 tokens a second. About 0.5 GB more would need to be freed for the model to fit.
   - Generation runs at about 25 tokens a second. It would be faster fully on the GPU.
   - → Task 2's optional VRAM step. See [Hardware and context size](#hardware-and-context-size).

### Model behaviour, seen in live runs
- **7. Priya brushes people off.**
   - Originally she opened with "Not now" in about half her answers, even after a prompt rule asking for real answers.
   - Live at 32k on Dec 6: 2 of 2 answers in the first run, then 0 of 5 in the next two runs.
   - **Improved Dec 6:** a rule that her first sentence answers, more answer-shaped voice lines, and the router now always gives a line opened with "Priya, …" to Priya. The long run: 3 of 4 answered. Keep watching.
- **10. Characters sometimes mix up whose fact is whose.** *Dec 6 evening: treated as a story-pack problem, not a code one; see task 8d.* *Rechecked Dec 6: still happens.* Maddie: "less exciting than my ankles", "I'm done hiding my ankles", and "wrapping her own ankle". Memory recorded "Bonnie's left ankle" (it's her right). The secret guard lets "my ankle" through on purpose. A fix needs the meaning checked, not just the words: either a model check or a clean-up rule for "my/her own" plus an injury word from someone else's private fact. → Task 8.
- **11. Relationship labels are the least reliable call.** *Re-rated Dec 6: worse than "small events get missed".*
    - Missed events (a quick dig) are the safe failure.
    - **Wrong labels are not.** In the Dec 6 runs:
      - Eric's neutral lines were labelled "mocked": offering to log her injury, reading out her sprint numbers.
      - "Eric asked Bonnie to apologize" became kept_promise (+12 trust).
      - "Bonnie leaned on Malik" became defended (+20 trust and warmth from Malik, and +10 from Maddie as a witness).
    - Because a witness takes half the effect, one wrong positive label moves three relationships.
    - **Improved Dec 6 evening (task 8c):** 12 event types instead of 22, witnesses react only to public events that matter 2, `kept_promise` is gone (memory settles promises), and an event whose own reason is a request is dropped. Replays: "Eric asked Bonnie to apologize" now gives only "Bonnie apologized to Maddie" (was kept_promise; then "Eric helped Bonnie" 10 of 10 until the request check).
- **12. qwen3.5 once put a Chinese token in English narration** ("a指尖"). Seen once. If it recurs, reply clean-up could flag non-Latin characters in English stories.
- **13. Maddie raises Bonnie's ankle in public.** *Much better since Dec 6; see task 8b.*
    - This happened in 3 of 3 supporting-cast runs on Dec 6, in front of the team and the cameras:
      - "needs a new brace before she tears anything else";
      - "sliding on your bad ankle";
      - "where the cameras don't see you taping that ankle".
    - Rewording her secret ("keeps it to herself, digs included") didn't stop it.
    - Card wording can't hold a secret against a 9B model's urge to use it in trash talk. → Task 8b.

*Found in the task 7 live check, Dec 6 evening:*
- **31. One motif takes over a scene.** *Improved Dec 6 evening (task 8c): an "OVERUSED LATELY" note in the prompt; the leak path below is fixed.* In the long run, "glitter", "the click" and "spreadsheet" came back in almost every reply, and Maddie picked up Bonnie's "babe". The echo guard only catches repeated sentences, not repeated ideas.
    - The ankle in particular became a public running joke once Bonnie's own narration showed her taped ankle. The actual path: memory turned that narration into "Bonnie has a stiff right ankle", known by everyone present, so the secret guard took everyone for an insider. **Fixed:** a memory touching a private fact nobody said out loud keeps only the people already in on it (and Eric if his own lines mention it).

### Found in code review (Dec 7)
- **33. A character's prompt shows scenes they weren't in.** *Fixed offline Dec 7 late evening (task 17): each character's transcript is now what they perceived (`perception.view_for`), and the narrator gets the user's view. Not seen live yet.* Every character got the same transcript (`context_budget.transcript`), so Priya's turn includes what Bonnie and Maddie said about her in the hotel room. Only a prompt line ("knows only what they have seen or been told") holds her back. Memory and the secret guard already go by who was present. → Task 14, check 1.
- **34. An off-scene character can answer a mere mention.** *Fixed offline Dec 7: someone elsewhere now needs a call by name or a contact in the narration (`*I text Taylor.*`).* In the router's first pick, someone not in the scene answers when the reading puts them in `"addressed"` and the message names them anywhere ("Do you think Priya would agree?"). A call should need their name opening the line or in a question to them. → Task 14, check 1.
- **35. Relationship changes may reach an absent target.** *Fixed Dec 7 evening and tested offline Dec 7 night (task 16), not seen live: the target's view changes only if the target perceived the message the event came from (`presence.py`, from the scene state saved with it); witnesses still can.* `apply_event` limited witnesses to the people present, but always changed the target's view, so Bonnie mocking Priya behind her back could lower Priya's view of Bonnie. Not yet seen live. → Task 14, check 1.

### Not yet seen live
- **32. The Dec 7 router and scene changes: verified live Dec 7 afternoon.** Scene battery 72/72, the Bonnie-leaves set 27/27, and the final long play answered all 38 turns with scenes kept apart. Not yet run: the supporting-cast and walk-on scripts (task 13, step 2).
- **18. Persuasion outcomes haven't been seen live.** `/evolve` with memories and private facts were played in the Dec 6 long run (see task 7). In `live_agency.py`, the significant proposal was refused and "dug in" worked, but no argument won anyone over, so convinced, reluctant and pressured are covered only by offline tests. A scene built around a softer proposal, aimed at Malik (easygoing), would show them.

## Completed tasks

Done, and kept for reference. The task 1 bullets done on Dec 6 are with task 1 above.

### 2. Raise the context to 32k ✅ (Dec 6, except the optional step 4)
See [Hardware and context size](#hardware-and-context-size) for the measurements.
1. **Two Windows user environment variables are set,** and Ollama has been restarted: ✅
   - `OLLAMA_FLASH_ATTENTION=1`
   - `OLLAMA_KV_CACHE_TYPE=q8_0`
2. **`llm_client.py`:** `NUM_CTX = 32768`. ✅
3. **`context_budget.py`:** `CHARACTER_TRANSCRIPT_TOKENS` raised from 4,000 to 8,000, about 30 ordinary messages, so a long scene stays word for word in view. ✅
4. **Optional, still to do:** in Windows Settings → Display → Graphics, set Firefox, Edge, the Epic Games Launcher and Razer to "Power saving" (Intel graphics). That frees VRAM for the model.

**Checked:**
- Ollama's log shows flash attention on and a q8_0 cache (544 MB at 32k).
- `ollama ps` shows 32768 context, with 81% of the model on the GPU.
- Generation runs at 25.1 tokens a second.

**Not yet checked:** a full Pitch Rivals scene played at 32k. Do it as part of task 7.

### 3. Settle the card size ✅ (Dec 6)
- **The limit:** about 5,000 characters of card text.
  - `CARD_SIZE_GUIDE` warns past 5,500, and `card_size` now counts text, not JSON.
  - CHARACTER_FORMAT.md and the Settled decisions agree.
- **Pitch Rivals' cards are enriched from their author notes:**

  | Card | Text before | Text now | System prompt |
  |---|---|---|---|
  | Bonnie | 3,390 | 4,806 | about 3,600 tokens |
  | Maddie | 2,836 | 4,229 | about 3,400 tokens |
  | Malik | 3,269 | 4,579 | about 3,500 tokens |

- **What was added:**
  - each character's threat, temptation and dilemma answers, as "When X" behaviours;
  - their tells for lying and fondness, and their off-screen routines;
  - a third goal and value from the notes' rankings;
  - two more voice lines each, in new registers;
  - links to the side characters (Priya), and to Eric's role in the training room.
- **Bonnie's Nursing major** now shows up in a goal (clinicals), a voice line and a knowledge clue about her own ankle.
- **For larger amounts of detail, use task 9.**

### 4. Write Pitch Rivals examples ✅ (Dec 6)
Nine examples: for each of Bonnie, Maddie and Malik, one dialogue, one action and one mixed scene, at low, medium and high intensity between them. They include a refusal (Malik's "staff only"), a negotiation (Maddie's retest deal) and a high-stakes on-camera moment (Bonnie). None mentions the ankle or the agents. Live, `/debug` showed each speaker's own example chosen.
- **Add `stories/pitch_rivals/examples/`.** Include an everyday scene, an action scene, a high-stakes scene, a refusal and a negotiation.
- **Give each main character one example in their own voice,** once task 5's `speaker:` line exists.
- **Done when:** `/debug` shows an example chosen for every focus and intensity.

### 5. Pack-loader fixes ✅ (Dec 6; tests in `tests/test_pack_loader.py`)
- **Warn on unknown keys** in `story.json` and character cards.
- **Add an optional `speaker:` line** to an example's front matter, and prefer the current speaker's example when choosing one.
- **Done when:** both have offline tests, and a misspelt field shows a warning on `/reload`.

### 6. Restore the agency checks ✅ (Dec 6)
Offline: DecisionEngineTests in `tests/test_agency.py`. Live: `tools/live/live_agency.py`, which found error 28 and the routine-curfew rating on its first run. What's not yet seen live is in error 18.
- **Add offline tests** for decisions:
  - scene freezing (characters who haven't agreed don't move);
  - `/retry` and `/fork` restoring open decisions.
- **Rewrite the live agency battery** in `tools/live/`: proposal detection, starting positions, and a persuasion sequence with each outcome (convinced, reluctant, pressured, dug in).
- **Do this before task 10 changes `agency.py`.**

### 7. Live check of the Dec 6 work ✅ (Dec 6 evening)
**The 30–40 turn play is done:** two 36-turn runs of `tools/live/live_long_play.py`, plus the agency script and three walk-on runs. Results are in BUILD_LOG.md ("Task 7: long live check"). They found errors 26–31, and 26–30 are fixed. The answers to the questions below:
- **`/evolve`:** earned and in voice, with cautions on everything touching the ankle.
- **Private facts:** Malik's agent talks stayed hidden (the guard fired twice). The ankle leaked as a running joke (error 31).
- **Persuasion:** "dug in" adds tension as it should. The winning outcomes weren't reached live (error 18).
- **Error 10:** still happens. **Error 9:** better, with one gap left (promises marked broken).

The earlier, partial check:
**Done Dec 6, at 32k with the richer cards.** Eight runs of the `tools/live/` scripts, 7.3 minutes for the first five:
- **Scene extraction:** 16 of 16 correct.
- **Relationships:** labels right (Eric's praise of Maddie, Eric keeping Bonnie's secret). Calls took 0.9–2.4 seconds.
- **Supporting cast:** every question to Priya or Coach was answered by the narrator speaking for them.
- **New card details are used, and fit the character:**
  - Bonnie's lying tell (touching her hair while telling Eric the ankle is "dead skin");
  - Maddie's hoodie drawstring and her score-keeping;
  - Bonnie's armband and bracelets.
- **No context warnings.** At 32k nothing came near the limit.
- **Problems found:** errors 13–17. The echo-guard gap is fixed.

**Changing characters mid-story, Dec 6** (`tools/live/live_warming_up.py`: Maddie and Bonnie over five scenes, then every way of changing them):
- **The mechanics work:**
  - `/evolve` changes apply from the next message.
  - `/add` → playthrough lands in this playthrough only, and is pinned.
  - A card edit plus `/reload` reaches the running playthrough: Maddie's warmth toward Bonnie went from −48 to −8, the card's +40 with the −8 earned in play still on top.
  - `/bake Bonnie playthrough` wrote her playthrough version into the card. Reopening that playthrough gave no warnings, and nothing was applied twice.
- **Playing alone didn't make them friendlier.**
  - Their warmth toward each other went from −40 to −48 over four scenes. They stayed in the rivalry their cards describe, and the tracker followed the replies faithfully.
  - Two of the cooperative scenes got no reply at all (error 21, since fixed).
  - `/evolve` did find one real shift: Maddie "relies on Bonnie to physically stabilize her leg when it locks up".
  - Some of its suggestions built on mix-ups (error 23).
- **How to make rivals friendlier over time:** play scenes where they have to cooperate, and run `/evolve` after the ones where it shows, rejecting anything unearned. Use `/add <name>: …` → (p)laythrough to write a turning point yourself. Edit the card only if every playthrough should start warmer.

**Was still to do (done Dec 6 evening, above):** play Pitch Rivals for 30–40 turns, with `/debug` on, and check:
- **`/evolve`:** are its suggestions earned, and in voice?
- **Private facts:** does the narrator keep the ankle and the agent talks quiet, showing only outward signs?
- **Persuasion:** are the trust changes right?
- **Earlier problems:** has Maddie's fact mix-up (error 10) gone? Is the promise rule now strict enough (error 9)?

Record the results in BUILD_LOG.md.

### 8. Fix the live-quality issues ✅ (Dec 6; error 10 moved to task 8d)
- ~~**Priya's brush-offs (error 7)**~~ ✅ improved Dec 6 (3 of 4 answered). Keep watching.
- ~~**Pronoun reactions (error 8)**~~ ✅ Dec 6.
- ~~**Invented promises (error 9)**~~ ✅ Dec 6: the key-word check, the refusal check, and evidence for kept or broken.
- ~~**Absent knowers (error 14)**~~ ✅ Dec 6.
- ~~**Token limits (error 15)**~~ ✅ Dec 6.
- ~~**Walk-ons (error 16)**~~ ✅ Dec 6: returning walk-ons, the pronoun check, and reuse on `/continue`.
- ~~**Side-character pronouns (error 17)**~~ ✅ Dec 6.
- ~~**First-person narration (error 22)**~~ ✅ Dec 6.
- ~~**`/evolve` quality (error 23)**~~ ✅ Dec 6.
- ~~**Dangling voiced tag (error 25)**~~ ✅ Dec 6.
- **Whose fact (error 10):** → task 8d. No new guard: it's a meaning problem, and the cause is how often the ankle appears in the prompts.

### 8b. Secret guard ✅ built Dec 6 (live check below)
Error 13 showed that a card can't make a 9B model keep a secret it enjoys using, so the engine checks, as the echo guard checks for repeats. `secret_guard.py`; how to use it is in STORY_PACKS.md, under fixed facts.
- **Key words:** a private fixed fact can have `"keys"`, the words that would give it away. Pitch Rivals' ankle facts use `["ankle", "limping", "a limp", "favoring"]`. Plain "limp" was dropped in testing because it also catches "go limp".
- **Guarded facts:** the guard works on private fixed facts, not on card `secrets`. What Maddie and Malik had noticed about the ankle was a private fact for each, with the same keys, until task 8d removed both (Dec 6): only Bonnie's fact is left.
- **What counts as a slip:** someone who knows the fact says a key out loud, in front of someone who doesn't. Narration is never checked.
- **Who counts as knowing:**
  - `known_by`;
  - `known_by` of another fact with the same keys (Bonnie, for what Maddie noticed);
  - anyone holding a memory that mentions a key.
- **Not a slip:** someone else raised it in the last 8 messages.
- **On a hit:** one regeneration that names the slip. If it slips again, the sentences are cut. `/debug` shows `[secret: ...]`.
- **Tests:** `tests/test_secret_guard.py` (16).
- **Live check, Dec 6:** 6 runs of `tools/live/live_supporting_cast.py`, plus the warming-up and diagnosis runs.
  - Maddie never named Bonnie's ankle in public, against 3 of 3 runs before.
  - The guard itself never had to fire. The improvement came from the new private facts ("Maddie has noticed…", "only Maddie knows this"), and the guard is the backstop; the offline tests are what show it works.
  - **What it can't catch:**
    - A slip with no key word. Maddie, in front of Eric: "If I'm helping her hide pain…".
    - The mix-up where a character treats the ankle as their own ("my ankle isn't holding water", from Maddie). "My ankle" from someone the fact isn't about is let through on purpose.
  - Both need the meaning checked, not just the words. A model call would cost about a second per reply, so that's for later, if slips like these keep coming.

### 8c. Relationship labels and motif loops ✅ (Dec 6 evening)
The two biggest quality problems left after task 7 (errors 11 and 31). Built as below, except that witnesses react to any public event that matters 2 (not only negative ones), and promises get their evidence in memory rather than in the relationship call. Details in RELATIONSHIPS_AND_MEMORY.md and BUILD_LOG.md.
- **Labels (error 11):**
  - Witnesses take half only of negative public events, or only when "matters" is 2.
  - Positive labels with a big effect (kept_promise, kept_secret, defended) need evidence: kept_promise only when an open promise in memory matches it.
  - The prompt says a request, an order or a plain fact is not "mocked".
  - Recheck with `tools/live/replay_events.py`.
- **Motif loops (error 31):** give the character prompt a short "words this scene keeps using" list (the 3–4 content words repeated most in the last 8 messages) with an instruction not to reuse them. That's cheap and runs without a model call.
- **The secret guard and narration:** a private fact shown only in its owner's narration ("taps her taped ankle") shouldn't count as raised in the open for everyone else. Count only dialogue, and narration written by someone who isn't the fact's subject.

## Fixed errors

Kept for reference, with their original numbers.

### Setup and repository
- **1.** ~~**The GitHub repo can't run the current app.**~~ **Fixed Dec 6, apart from the push.** You uploaded the current files. The `__pycache__` folders are deleted, and a commit (4984506) is waiting to be pushed from GitHub Desktop. Work since then isn't committed yet.
- **2.** ~~**Two local copies.**~~ **Fixed Dec 6.** The old OneDrive copy's files are in the Recycle Bin. The empty folder couldn't be removed while it was open in another program; delete it after closing VS Code or this session.

### Performance and limits
- **4.** ~~**The card-size limit contradicts itself.**~~ **Fixed Dec 6 (task 3).**
   - The limit is now about 5,000 characters of text everywhere.
   - `card_size` counts the text the model reads, not the JSON.

### Story packs
- **5.** ~~**Pitch Rivals has no style examples.**~~ **Fixed Dec 6.** Nine examples, three per main character, covering every focus and intensity. `/debug` shows which one is used.
- **6.** ~~**Unknown keys in a pack disappear silently.**~~ **Fixed Dec 6.** The loader warns about unknown keys and suggests the closest known one ("did you mean goals?").

### Model behaviour, seen in live runs
- **8.** ~~**Eric's reactions written with a pronoun slip through.**~~ **Fixed Dec 6.** "His face reddens" is caught when "his" can only mean Eric: he's the only man present, or the sentence before is about him.
- **9. Promise extraction invents promises.** *Improved Dec 6; every part below fixed by Dec 6 evening.*
   - Malik's "I'm just here to ensure she doesn't limp" became a promise in 4 of 6 replays. A rule was added.
   - Live at 32k on Dec 6, the first run recorded a promise nobody made: "Maddie promised Eric she would cover his shift on Saturday".
   - **Fixed Dec 6:** a promise's key words must appear in what that person said, and a note that doesn't say anyone promised, or says they refused, is stored as an event. ("Maddie refused Eric's request to cover his shift" had been a promise, then "broken".)
   - ~~**Still open:** real promises get marked broken with no reason.~~ **Fixed Dec 6 evening:** settling a promise now needs "evidence", words from the scene's messages that bear on the promise; without it the promise stays open. A settled promise moves the promisee's trust (kept +10; broken −12 and warmth −4).
- **14.** ~~**Memories credit people who weren't there.**~~ **Fixed Dec 6.** Someone with no recorded location counts as present for memory only if they spoke or were named in the scene. Most wrong knowers in the first long run came from Eric being left behind by scene headers (error 27), now fixed too.
- **15.** ~~**Token limits cut replies.**~~ **Fixed Dec 6.** The router's reason is capped at one short sentence, and a reply cut off by its limit is trimmed at its last complete sentence. A router reply cut off mid-JSON is salvaged when it names a speaker.
- **16. Walk-ons regressed in one run.** *Mostly fixed; rechecked Dec 6 with 3 runs. The rest fixed Dec 6 evening.*
    - "The defender from earlier" was reached again in 3 of 3.
    - ~~1 of 9 walk-on turns lost its only spoken line.~~ **Fixed Dec 6 evening.** The cause wasn't her own name: the line was tagged "she says" right after narration about Eric, and the voice check took "she" for Eric. It now checks the pronoun fits (Eric is "he").
    - ~~One `/continue` made a second freshman instead of reusing the first.~~ **Fixed Dec 6 evening:** a walk-on of the same role who already spoke since your last message comes back instead.
- **17.** ~~**The narrator guessed side characters' genders.**~~ **Fixed Dec 6.** It had called Coach Elena Reyes "his".
    - Supporting-cast entries and walk-on roles now have an optional `pronouns` field. It appears in the cast list and when the narrator speaks for them.
    - Pitch Rivals: Coach, Priya and Dana are she/her and Sam is he/him. Teammates and freshmen are she/her, and student trainers and football players he/him. The camera operator and student fan roles have mixed name pools, so they're left blank.

- **21.** ~~**The router ended a turn before anyone answered you.**~~ **Fixed Dec 6.**
    - "*Coach pairs Bonnie and Maddie… they win every round.* That's the first time all preseason you two haven't fought over the ball" ended unanswered in 3 of 4 live tries. The router's reason: "No specific character is addressed directly… no immediate questions".
    - **Fixed Dec 6:**
      - The router prompt now says that a remark or praise aimed at "you two" calls for an answer.
      - If the router picks END before anyone has answered a message with spoken words, and someone here can answer, it's asked once more. A second END stands.
      - The same goes for the first pick of a `/continue` batch. In the supporting-cast runs, `/continue` after Priya's answer often ended at once ("Priya resolved it; a natural pause"), so typing `/continue` gave nothing.
    - **Live recheck:**
      - The drill message was answered in 3 of 3 runs, up from 1 of 3.
      - `/continue` produced a reply 4 times in 9, up from 2 in 9.
    - **The rest was found by tracing every router call:**
      - **Mostly, the scene was emptied.** The narrator, speaking for Priya, wrote "Bonnie storms off toward the locker room while Maddie…". The scene tracker took that as fact. After that only Malik counted as present, and only because he had no location at all (error 14). So every END was the router answering truthfully.
      - **Fix:** a narrator message can no longer move a main character, the same `frozen` mechanism as for a proposal they haven't agreed to. The narrator's prompt also says that where the main characters go is their own choice.
      - **And on `/continue`,** the router reasoned only from your last message ("Eric asked Priya; she answered"). Its first ask now says you typed `/continue` and want the characters to carry on.
      - **After both fixes:** `/continue` replied 8 times in 9. When you speak to Coach or Priya, a main character often joins in after the answer.
    - `live_supporting_cast.py` now prints END reasons and notices.
      - Tests in `tests/test_router.py`. The live recheck is under task 7.
- **22.** ~~**Main characters sometimes narrate in the first person.**~~ **Fixed Dec 6.**
    - Maddie: "I kick my foot off Bonnie's thigh…", "I roll my shoulders…". It was the most frequent quality problem (3 times in one 3-run trace), and the prompt's ban on "I" in narration didn't stop it.
    - **Fix:** reply clean-up now rewrites a first-person narration beat in the third person (`third_person.py`), with no extra model call. "I" becomes the name, then the card's pronoun; "my", "me" and "myself" follow; and in a present-tense story the verb takes its -s, including a second verb after "and"/"then".
      - It switches back to the name when someone who could be mistaken for the speaker was mentioned in between (same pronoun, or pronouns not known).
      - Quoted speech inside a beat, and all dialogue, is left alone.
    - **Live check (3 runs, 34 character messages):** one first-person beat, rewritten cleanly ("Maddie glares at Malik, then tosses her phone into her bag so he can't see her checking her step count."). None left in saved narration.
    - **Limits:** a reply with no quotes and no asterisks at all is still left alone (there's no telling speech from narration). In a past-tense story, a present-tense verb after "I" isn't changed.
- **23.** ~~**`/evolve` builds on mix-ups and on single scenes.**~~ **Fixed Dec 6.** A suggestion naming a private fact the character doesn't know is rejected. One touching a private fact, or resting on a single message, is shown with a "? check" caution, and the default answer becomes (r)eject. Live: every ankle-related suggestion carried the caution. The original report:
    - In the warming-up run, it proposed Bonnie "refuses to let Maddie win a point unless Maddie apologizes for the ankle incident". That came from one trivia-night line, which was itself a hamstring-for-ankle mix-up (error 10).
    - It also proposed adding "even if her ankle is bad" to Bonnie's goal, one more ankle mention in her card.
    - You review every suggestion, so rejecting these works today.
    - → Task 8: have `/evolve` mark a suggestion that rests on a single message, and check whose injury or fact a suggestion names.
- **24.** ~~**The scene tracker misses moves written as time skips.**~~ **Fixed Dec 6** (with error 27).
    - "*Next morning, a Breakaway camera finds the two of them stretching…*" left everyone at The Rat, and Dana's beat was set there.
    - Now a scene header that moves the clock ("next morning", "that evening", "later") puts anyone it doesn't place somewhere unknown, which counts as present.
- **25.** ~~**A voiced side character's line can lose its quote but keep its tag.**~~ **Fixed Dec 6.**
    - Seen once in the error-22 check: the narrator, speaking for Coach Reyes, ended a turn with a bare "Coach Reyes says.". The saved message had no speech at all.
    - **Cause:** two steps together.
      - The model wrote `"…" Coach Reyes says.` with a full stop inside the quote. Clean-up only treated a sentence after a quote as its tag when the quote ended on a comma, so the tag was filed as a narration beat.
      - The quote was then cut, most likely by the echo guard (Coach's voice lines are easy to copy word for word), and the tag stayed.
    - **Fix:**
      - A sentence that is only a speech tag ("Coach Reyes says.", "she adds quietly.") now stays with the quote before it. An action such as "Bonnie laughs." is still narration.
      - When the echo or secret guard cuts a quote, a tag right after it goes too.
      - A last sweep drops any tag left with nothing to tag.
      - Tests in `tests/test_reply_cleanup.py` and `tests/test_voice_and_echo.py`.

**Found in the task 7 live check, Dec 6 evening** (details in BUILD_LOG.md, "Task 7: long live check"):

- **26.** ~~**Spoken invitations moved people.**~~ **Fixed Dec 6.** "Come with me to the bonfire at Crandon Park", with no narration, sent Bonnie and Maddie there while Eric stayed. Only narration can place anyone now, enforced in code. A message with no narration skips the scene call, and a new place must be named in the narration.
- **27.** ~~**Scene headers left Eric behind.**~~ **Fixed Dec 6.** This was the biggest problem found: about 20 of 36 turns in the first long run got no reply. "*That evening at The Rat… Bonnie and Malik arrive*" moved them, not Eric, so everyone he spoke to was "elsewhere". Now a message that opens with a scene header puts Eric there. The second run: every turn answered.
- **28.** ~~**Decisions swallowed new requests and pushed everyone.**~~ **Fixed Dec 6.**
    - While one decision was open, every message counted as a push on it, for every character in it: +8 tension per message.
    - A new request ("apologize to Maddie") was filed under the old one.
    - Now a message that names someone pushes only them, and a proposal with a different subject is a new decision. Skipping training or breaking curfew now counts as significant, not routine.
- **29.** ~~**The person spoken to by name didn't always answer.**~~ **Fixed Dec 6.** "Priya, …" got Coach, "Coach, …" ended the batch, and "Bonnie, …" got Maddie and Malik. Now the first pick after a line opened with someone's name is that person.
- **30.** ~~**Echoes from further back, and a quote cut to bare words.**~~ **Fixed Dec 6.**
    - A reply repeated word for word from ten messages back got past the 8-message window. The speaker's own last 4 replies are now always checked.
    - An echo cut that took both ends of a quote left `To Carter?` without its quote marks.

### Found by tests and live checks
- **19.** ~~**Decisions have no tests for scene freezing, `/retry` or `/fork`.**~~ **Fixed Dec 6** (`tests/test_agency.py`, DecisionEngineTests).
- **20.** ~~**The live agency check is missing.**~~ **Fixed Dec 6:** `tools/live/live_agency.py`.

### Fixed during the Dec 6 live runs
- **The echo guard missed trimmed copies.** Maddie said "Two smoothies you owe me now," from her new voice line "That's two smoothies you owe me now."
  - The guard compared the sentence with its speech tag attached. It also only caught an old sentence inside a new one, never a new one cut from an old one.
  - Both are fixed, with tests.
- **The live memory script narrated Bonnie's *left* ankle,** contradicting the story (it's her right). Fixed in `tools/live/live_memory.py`.

## Hardware and context size

Measured Dec 6 on this machine:
- an RTX 4060 Laptop GPU with 8 GB of VRAM, of which other apps use about 1.4 GB before the model loads;
- 16 GB of system RAM;
- `qwen3.5:9b` at Q4_K_M, which takes 6.6 GB including its vision part.

Each test loaded the model at that context size and ran a prompt filling about 60% of it.

| Context | Ollama settings | On the GPU | Generation (tokens/s) | Prompt reading (tokens/s) |
|---|---|---|---|---|
| 16k (before Dec 6) | default | 84% | 29.9 | 1,425 |
| 24k | default | 79% | 25.8 | 1,634 |
| 32k | default | 76% | 21.5 | 1,479 |
| 48k | default | 70% | 14.8 | 1,285 |
| 64k | default | 64% | 9.4 | 1,137 |
| 16k | flash attention + q8_0 cache | 85% | 29.9 | 1,732 |
| **32k** | **flash attention + q8_0 cache** | **81%** | **25.5** | **1,605** |
| 48k | flash attention + q8_0 cache | 76% | 21.3 | 1,415 |
| 64k | flash attention + q8_0 cache | 72% | 16.0 | 1,238 |

**What the numbers mean**
- **The context memory is cheap; the model weights are the problem.** Going from 16k to 64k adds only about 2 GB. Even at 16k, the weights don't fit in the VRAM your other apps leave free.
- **Flash attention with an 8-bit cache is close to free.** It gives 32k at nearly today's speed. Quality loss from a q8_0 cache is normally too small to notice.
- **48k is possible,** at about 30% slower generation than today. Past 48k, speed drops fast.
- **Reading the prompt is also a cost.** Ollama reads about 1,500 tokens a second, and most calls can't reuse the last prompt, because each character has their own. Every 1,000 tokens added to a card adds about 0.7 seconds to each of that character's turns.

**What fits at 32k** (one character's turn, in tokens):

| Part | Before Dec 6 (16k) | At 32k, with richer cards |
|---|---|---|
| System prompt: card, story and rules | 3,100 | 5,000 (cards at about 5,000 characters, plus about 600 for details on demand) |
| Recent story | up to 4,000 | up to 8,000 |
| Memories, feelings, scene, decisions, example | about 2,000 | about 2,500 |
| Reply, plus a safety margin | about 1,200 | about 1,200 |
| **Total** | **about 10,000 of 16,384** | **about 17,000 of 32,768** |

**Recommendation: task 2 (done Dec 6), then task 3, then task 9.**
- 32k with flash attention and a q8_0 cache makes room for longer cards and twice the recent story, at about 15% slower generation than today.
- The real limit on longer cards is the model, not the memory. A 9B model follows a 3,000-character card more faithfully than a 10,000-character one: details get ignored, or picked up and overused.
- So grow cards modestly (task 3), and put the long tail of background into details on demand (task 9).

**Options that don't help much here**
- **A bigger model** (14B and up) doesn't fit in 8 GB. It would run mostly on the CPU at a few tokens a second.
- **A smaller quantization** of the 9B frees VRAM, but costs writing quality.
- **Dropping the vision part** might free up to about 0.9 GB, if Ollama loads it without images. Worth testing only if VRAM stays tight after task 2.

## What's built

A short summary. For each part's design, numbers and live results, see BUILD_LOG.md.

- **Persistence (Phase 1).**
  - SQLite with one transaction per turn.
  - `/undo` is permanent, with no redo. `/retry` and `/fork` complete the history tools.
  - Everything derived from the story follows the undo rule (see Settled decisions).
- **Story packs (Phase 2).**
  - `story.json`, character cards, `style.md` and examples.
  - Motives, momentum, the optional narrator, and reply length set by focus and intensity.
- **Agency (Phase 3).**
  - Proposals and positions (agree, negotiate, refuse, firmly refuse), with persuasion and softening.
  - Live trust and respect feed both.
  - Each persuasion outcome changes trust: convinced, reluctant, pressured or dug in. This was completed Dec 6, when two scoring problems were fixed.
- **Reply quality (Phase 3).**
  - The echo guard stops repeated lines.
  - The secret guard (Dec 6) stops a private fact being said out loud in front of people who don't know it.
  - Routing (Dec 7): the model reads each moment once per batch (who it speaks to, who it concerns, intensity, focus) and Python picks the speakers. Nothing you say out loud goes unanswered while someone is with you, and `/continue` always produces a reply. With `/think` on, the moment is read again before each later pick.
  - Reply clean-up handles narration vs speech, lines given to other characters, and Eric's reactions. Since Dec 6 it also rewrites first-person narration ("*I kick…*") in the third person.
  - Voice lines and stress responses.
- **Private fixed facts (Phase 3, Dec 6).**
  - `known_by` shows a fact only to the people who know it.
  - The narrator sees every private fact, but is told never to reveal one.
- **Context budget (4.1).**
  - The recent story is fitted to a token budget, with a warning near the context limit.
  - Since Dec 6: a 32k context, with up to 8,000 tokens of recent story per character turn.
- **Relationships (4.2).**
  - Directed, multi-dimensional feelings.
  - The model labels events, and Python does the arithmetic.
  - A "feelings right now" block in each prompt.
- **Memory (4.3).**
  - Scene memories with knowers, promises, tellings and chapter summaries.
  - Each character's prompt gets only what that character knows.
- **Card edits and development (4.4).**
  - The card's `inbox` and `changes` list, and `/add`.
  - `/evolve` for development in one playthrough, offered at milestones.
  - `/card`, and `/bake` to make changes permanent in the card.
  - Since Dec 6:
    - `/add` can write a change for this playthrough only.
    - `/reload` lists what changed and applies it to the running playthrough.
    - All of it is tested end to end on the real Pitch Rivals cards (`tests/test_card_reload.py`).
- **Scene tracking (Dec 7).**
  - The model lists the scene events in a message; Python decides who they concern (names, "I", "we", pronouns, "the two of them") and whether they stand.
  - Narration with no movement, place or participation words costs no model call.
  - A character with no known location isn't in your scene once your location is known. They join when they answer, are shown there, or arrive. Old saved threads load as before.
- **Perception (Dec 7, late evening).**
  - Each message stores who perceived it (heard, saw, a noise, or nothing), decided by Python from where people are and how the words were delivered (whisper, call, text, phone).
  - Each character's transcript and memories, the router, the secret guard and relationship witnesses go by it. Rooms, doors and eavesdroppers are tracked, and a pack can list its rooms in `places.json`.
  - The terminal shows what your character perceives (`/pov`). See [PERCEPTION.md](PERCEPTION.md).
- **Supporting cast and walk-ons (4.6).**
  - The narrator speaks for side characters.
  - Side characters and walk-on roles can have `pronouns` (Dec 6).
  - One-off walk-ons get names, voices and plot hooks.

## Settled decisions

| Area | Decision |
|---|---|
| Narration voice | Third person, present tense ("*Alex grins and slides into the booth.*") |
| User input | Text inside `*asterisks*` is the user's narration. It is canon for the user character's own actions and for world events. Anything that decides another character's choice is a proposal they can accept, negotiate or refuse. Text outside asterisks is the user character's speech. |
| Showing positions | Only through the characters' natural dialogue and behaviour. `/debug` and `/decisions` are for looking behind the scenes. |
| Resistance | **Low:** hesitation, won by a fair point or a compromise. **Medium:** needs a convincing argument. **High:** firm refusal. Low and medium turn firm after two failed attempts. Positions soften one level with time (about 20 messages or 3 story days) or changed circumstances. |
| Narrator | A third party, not a character. It writes optional narration beats (`/narrator on\|off`), and always speaks for side characters when someone talks to them. Main characters never voice side characters. |
| Plot | Characters control their own decisions. The user guides and persuades but doesn't override. |
| Responses per batch | Up to 3. `/continue` runs another batch. |
| Character files | A card the model sees (`<name>.json`) and author notes it never sees (`<name>.notes.md`). See [CHARACTER_FORMAT.md](CHARACTER_FORMAT.md). **Card size: about 5,000 characters of text** (`/add` and `/evolve` warn past 5,500). |
| Relationships | Directed and multi-dimensional. The model labels what happened, and Python does the arithmetic. Prompts get words, not numbers. Only the AI characters' feelings are tracked. |
| Who knows what | A character's prompt contains only the memories, secrets and private facts that character knows. |
| Personality change | **The card** is the character as designed, and every playthrough starts from it. Your edits are pinned changes in the card, and `/undo` doesn't touch them. **A playthrough's development** (`/evolve`, or `/add` → playthrough) belongs to that playthrough only, follows `/undo`, and can't touch pinned text. `/bake` writes either into the card, on your say-so. **One card per character, never one per playthrough:** card fixes reach every playthrough through `/reload`, and copies would drift apart. |
| Undo | Permanently deletes the last turn and everything derived from it. No redo. **Rule:** derived state lives in a snapshot column on the message it followed, or in a row that references its newest source message `ON DELETE CASCADE`. |
| History tools | `/retry` regenerates the last batch. `/fork` copies a conversation into a new, independent one. No branching tree. |
| Style examples | Original passages in the target style. No copyrighted excerpts (the repo is public). |
| Storage | SQLite (`data/stories.db`, git-ignored) with plain SQL, so a later move to PostgreSQL stays easy. |
| Hardware | RTX 4060 Laptop (8 GB VRAM), 16 GB RAM, `qwen3.5:9b` Q4_K_M. Context and model choices are measured against this machine. |
| Context | 32k (`NUM_CTX = 32768`), with Ollama's flash attention and a q8_0 cache. Character turns get up to 8,000 tokens of recent story. |
| Routing and scene tracking (Dec 7) | The model reads (who a moment speaks to and concerns, its intensity and focus; which scene events a message narrates). Python decides who those words mean, who can speak, and who goes next. Model calls for these never use thinking; `/think` makes the router read again before each pick. |
| Perception (Dec 7) | Python decides who perceived each message (full, saw, heard, noise) from where people are and how the words were delivered, once, when the message is saved. The model only reads. Every prompt and record of who knows what goes by it. See [PERCEPTION.md](PERCEPTION.md). |
| What the player sees (Dec 7) | In the user's scene, only what the user character perceives. A `/continue` at another place is a cut-away shown in full. `/pov off` and `/debug` show everything. Saved per thread. |
| No location | Means "not established". While the user's own location is unknown, everyone is together. Once it's known, a character with no location isn't in the user's scene until they answer a call, are shown there, or arrive. After a time skip, people should be placed plausibly rather than unplaced (task 15, to build). |
