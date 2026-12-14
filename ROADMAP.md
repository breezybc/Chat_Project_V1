# Roadmap

Goal: a multi-character storytelling engine in an easy-to-read, plot-heavy style similar to Harry Potter. Characters have detailed relationships with the user's character and with each other, and those relationships, along with the characters' memories and personalities, evolve as the story goes on. Narration carries the important scenes; everyday scenes use light dialogue and move fast. Everything runs locally on Ollama (`qwen3.5:9b`). A web UI or app is the eventual front end.

This file covers where things stand and what's next: the open tasks, the tests to run, the open errors, and the details of the open tasks. Everything already done is at the bottom: completed tasks, fixed errors, then reference notes (hardware, what's built, settled decisions). The detailed history of each phase is in [BUILD_LOG.md](BUILD_LOG.md).

*Last updated Dec 11, 10:30 AM: the project folder tidied (Eric's ask): the engine's modules in `engine/`, the reference docs in `docs/`, `main.py`, this file, BUILD_LOG.md and README.md at the top; see README.md, "How it fits together". Earlier, 9:35 AM: each playthrough keeps its own copy of the character cards, with `/card edit` and `/card update` (Eric's ask; see "Settled decisions", Personality change). Earlier Dec 11, morning: error 93's two live misses fixed offline, and the open errors fixed offline (52–100) closed after the offline suite passed (1095 tests; BUILD_LOG.md, "Dec 11, morning"). Earlier Dec 11: errors 90, 93, 94 and 100 fixed offline, the laptop's versions of 90, 94 and 100 combined with GitHub's, and the `dec10_before_*` copies moved into `Backups/` (BUILD_LOG.md, "Dec 11: errors 90, 93, 94 and 100"); live checks are rows 11, 12, 13 and 8 of [Tests to run](#tests-to-run). Dec 10, 2 PM: initiative runs when a character is invited to choose ("*Bonnie decides*", "Maddie, what do you want to order?"; BUILD_LOG.md, "Dec 10, 2 PM"), checked live (row 12 of [Tests to run](#tests-to-run)); errors 91 and 92 found and fixed, 93 to watch. Dec 10, 12:30 PM: Eric's decisions on errors 76, 77, 78 and 80 built and checked live (BUILD_LOG.md, "Dec 10, 12:30 PM"): 76 (motifs measured in `/debug`), 77 (who isn't here), 78 (speaker, target and subject on relationship events) and 80 fixed, with 81–88 found and fixed on the way (89 and 90 to watch); live checks are row 11 of [Tests to run](#tests-to-run). Dec 10, 11 AM: a long live run on the pitch, at the Pike house and at Eric's apartment (Eric's ask; BUILD_LOG.md, "Dec 10, 11 AM"): errors 51, 58–75 and 79 fixed, 76–78 open for Eric, 80 to watch. Earlier Dec 10: errors 10 and 31 and the ankle as a minor fact, fixed offline (Eric's ask; BUILD_LOG.md, "Dec 10"); live checks are row 9 of [Tests to run](#tests-to-run). Dec 9, 4 PM: cleaned up (Eric's ask).*

## Contents
1. [Status at a glance](#status-at-a-glance)
2. [Open tasks](#open-tasks): what to do next, in order, and the optional work
3. [Tests to run](#tests-to-run): the offline suite and the live tests not yet passed
4. [Open errors and problems](#open-errors-and-problems)
5. [Task details](#task-details): places (11), the supporting cast (12), the router shortcut (18), later phases
6. [Completed tasks](#completed-tasks)
7. [Fixed errors](#fixed-errors)
8. [Hardware and context size](#hardware-and-context-size)
9. [What's built](#whats-built)
10. [Settled decisions](#settled-decisions)

Each task says what "done" looks like. Task and error numbers are kept as they were, since BUILD_LOG.md and the other notes refer to them, so the numbers here aren't in order.

## Status at a glance

| Phase | What | Status |
|---|---|---|
| 0 | Groundwork: tests, `.gitignore`, requirements | ✅ Built |
| 1 | SQLite persistence, `/undo`, `/retry`, `/fork`, an engine separate from the terminal front end | ✅ Built |
| 2 | Story packs, motives, style examples, the narrator, momentum, reply length | ✅ Built |
| — | Pitch Rivals: the rivalry and the relationships first, the ankle in the background (task 8d) | ✅ Done Dec 9: 25 of 31 long-play relationship events are rivalry ones (80%), Eric's bar. Plot revised Dec 8, 4 PM; Coach's setups taken as Coach's (Dec 8, night); contests shown in the narration and read from the characters' own (Dec 9) |
| 3 | Character agency and persuasion, echo guard, reply clean-up, private fixed facts | ✅ Built, with a live agency check (`tools/live/live_agency.py`). A bare push uses up one of the two attempts (Eric, Dec 9). All four persuasion outcomes seen live ("pressured" Dec 9) |
| 4.1 | Context budget, now at 32k | ✅ Built |
| 4.2 | Relationship state, including persuasion → trust | ✅ Built |
| 4.3 | Memory | ✅ Built. Three layers (episodic, semantic, emotional) built Dec 8, run live Dec 8, night, with two fixes (news under close keys now retires the old fact; a claim doesn't replace what was seen) |
| 4.4 | Card edits, `/evolve`, `/bake` | ✅ Built |
| 4.4 | Character state (mood, intention), initiative, the automatic evolving system | ✅ Built Dec 8, tested offline. Initiative at a time skip runs only at night, for a night out, a plan for tonight or a serious worry (Dec 8, later). Run live Dec 8, night: moods follow the events and settle after a change of place, with fixes to whose mood a cue is. The three parts left built Dec 9 (task 10: the ankle drifts, arc changes retire a hard line, characters propose plans to each other), with details on demand (task 9); run live Dec 9 (dec9e): details and the ankle work, no plans between characters came up. Dec 9, 4 PM: initiative from a feeling, plans for "us" and feelings fixes, not run live |
| 4.5 | World lore: places | ✅ Built Dec 8: Pitch Rivals' `places.json` (Eric's apartment and the Pike house room by room) and place details in every turn prompt (`setting.py`), tested offline. Run live Dec 8, night: every move lands in the file's place after the fixes. Left: a calendar and clock (task 11) |
| 4.6 | Supporting cast and walk-ons | Steps 1–4 and 7 built. One-off characters the narrator voices (a friend who joins for a moment, no personality or memory) built Dec 9, not run live. The rest is parked as optional (Eric, Dec 7) |
| — | Routing and scene tracking: the model reads, Python decides; no location means not here (Dec 7) | ✅ Built, tested offline and live (Dec 7 late: battery 93/93). A character's own spoken exit moves them (Dec 9, task 14, check 4; seen live in the Dec 9 long play). Dec 9: beats are no longer read as scene headers, and the rivals stay in their scenes (battery 117/117). Only the parked side-character scripts are left (task 13, step 2) |
| — | Time skips: place people plausibly, not unplace them (task 15, Dec 8) | ✅ Built, tested offline and in a dry run, with `/skip` and initiative only at night (Dec 8, later). Run live Dec 8, night (a night and a morning skip): nobody stays at a bar, or as a guest in a backyard, into another day |
| — | Python-first decisions: place matching, presence, relationship event checks (Dec 7 evening) | ✅ Built, tested offline and live (Dec 7 late, task 16) |
| — | `perception.py`: who perceived what (Dec 7, from Eric's guide) | ✅ Built, tested offline and live (Dec 7 late, task 17). Dec 8: open doors at home, the listener outside and getting caught, run live Dec 8, night |
| 5 | Model experiments and intimate scenes (Dec 7 night): stock `qwen3.5:9b` stays the default; `intimacy.py`, the narration guard, second-person rewrite | ✅ Built, tested offline and live (dec7n, dec7o). Run live on the pack's own `places.json` Dec 8, night |
| 5 | Style tuning and training data | Not started |
| 6 | Web UI or desktop app | Not started |

## Open tasks

In order:
1. **Run the live tests** under [Tests to run](#tests-to-run). Everything built on Dec 9 afternoon is tested offline only.
2. **Tidy GitHub and resync the local copy** (task 1, below): upload everything since Dec 8, 7:32 PM (BUILD_LOG.md, "Dec 9", lists the files), delete `__pycache__/` on GitHub, and clear the leftovers listed below.
3. **Errors 76–78 and 80 are built (Eric's decisions, Dec 10, 11:33 AM)**; live checks are row 11 of [Tests to run](#tests-to-run). Earlier: **Decide errors 76–78** (motifs that loop across characters, parked side characters talked about as present, a jab at the wrong person): the options are under [Open errors and problems](#open-errors-and-problems). Error 51 was built Dec 10 (row 10 of [Tests to run](#tests-to-run)). Errors 48–50 were decided by Eric and fixed offline Dec 9, 4 PM (live checks are row 8).
4. **Done Dec 10: car seats and the Miami Beach EDITION** (Eric, Dec 10, 1:59 PM); live check is row 13 of [Tests to run](#tests-to-run).
5. **Done Dec 10: initiative on an invitation to choose** (Eric, Dec 10, 1:21 PM); live check is row 12 of [Tests to run](#tests-to-run).
6. **Next feature: a story calendar and an in-story clock** (task 11, under [Task details](#task-details)): game days, Trivia Tuesday, the Durham trip.
7. **Later phases:** style tuning (Phase 5) and a web UI or app (Phase 6), under [Task details](#task-details). Phase 6 step 1 (the web chat) was built Dec 11.
8. **Heretic v2 quality on the 8 GB GPU** (task 19, under [Task details](#task-details); Eric, Dec 14): plan-first replies, its own sampling settings, a fixed-facts block, a tighter motif guard, Q5_K_M at 16k context, then a LoRA later.

**Optional, only when wanted or needed:**
- **Motif remedies (error 76, Eric, Dec 10):** today motifs are only measured (`[motifs, last 20 turns: …]` in `/debug`). If the repetition becomes a problem, Eric picks the phrases that come back too often, and then one of: regenerate once when a reply leans on two or more of them (costs a call), or cut the narration sentences built around them (cheap, may leave thin replies).
- **Side characters (parked, Eric, Dec 7):** the rest of the supporting cast (task 12), the supporting-cast and walk-on live scripts (task 13, step 2: "Priya, …" still goes to Priya, and "the defender from earlier" reaches the same walk-on), and Priya's brush-offs (error 7). One-off characters were Eric's own ask (Dec 9) and are built.
- **Hearsay (Eric, Dec 8):** keep a claim one person makes about another ("Maddie says Bonnie skipped rehab") as a claim, held as "X says …", until it's confirmed or denied. It needs a claim status on semantic rows and a check in the scene review; the memory plan doc covers it.
- **A router shortcut for one-to-one lines** (task 18), only if turns feel too slow.
- **VRAM:** free about 0.5 GB so the model fits on the GPU (task 2, step 4; error 3), or drop the model's vision part (up to about 0.9 GB).
- **A meaning check for secret slips** that use no key word (task 8b, error 10). It's a model call, about a second a reply, so only if slips keep coming.
- **Flag non-Latin characters** in English replies (error 12), only if it happens again.
- **The control guard in intimate scenes** (Phase 5; Eric: fine for now), and **leading an off-screen pair into a scene** (not possible today, since the player's narration isn't perceived there).

### 1. Tidy GitHub and resync (the Dec 6 part ✅, under [Completed tasks](#completed-tasks))
**Done (Eric, Dec 7–8):** the work since 4984506 is on GitHub, uploaded through the website ("Add files via upload", 11 commits, the last at Dec 8, 7:32 PM). A file-by-file check that evening: all 176 files on GitHub match `C:\GitHub\Chat_Project_V1`.

**Left:**
- **The Dec 8 review fixes:** `BUILD_LOG.md`, `ROADMAP.md`, `stories/pitch_rivals/places.json` (the "the bedroom" aliases), `tools/live/live_intimate_scene.py` and `tools/live/README.md`.
- **`__pycache__/` is on GitHub again:** 69 compiled files came in with the uploads. They're in `.gitignore`, but uploads through the website don't apply it. Delete them on GitHub.
- ~~The local branch is out of step~~ **Resynced Dec 8:** `main` in this folder now points at GitHub's 3ec5775 (files untouched), so GitHub Desktop can commit and push from here again. The old local commit 4984506 is kept on the branch `backup/pre-resync-4984506`; delete it once you're happy (`git branch -D backup/pre-resync-4984506`).
- Delete the empty OneDrive folder once nothing has it open. `tests/live_scene_battery.py` is now only a pointer to `tools/live/live_scene_battery.py` and can be deleted.
- **Done when:** a fresh clone runs `main.py` and the test suite passes.

## Tests to run

**Offline:** all 1137 tests pass (Dec 11, after the web chat). Run the whole suite after each change: `python -m unittest discover -s tests` (Python 3.12+).

**Live:** these need Ollama running. Run them with `.venv\Scripts\python.exe`; outputs go under `data/live_runs/`. Results so far are in the last column; the newest are Dec 11, night.

| # | What | Script | Look for |
|---|---|---|---|
| 1 | Initiative from a feeling (built Dec 9, 4 PM) | `tools/live/live_memory_layers.py` | After Maddie's jab, Bonnie is "hurt by Maddie". Later, in a scene with Maddie, Bonnie gets a line that acts on it (the route line says "acts on a reason that bears on this scene"). No odd feelings ("mocking about"), and the feeling isn't settled by a jab (error 56) or by the scene that left it. *dec9f: not seen. The jab left Bonnie "stung" (a mood); the scene review gave her "jealous of Maddie", not "hurt by". `/continue` gave the line to Maddie again.* *dec10b: seen ✅ (fixed Dec 10: a verdict on a visible mistake is a put-down). One run; dec10a missed it.* |
| 2 | Bonnie's aim and the change ledger | `tools/live/live_character_state.py` | Asked for her plan, Bonnie gives one, and `/state` shows it as her aim. With Eric alone, `/continue` may give her a Meanwhile cut-away. `/changes Bonnie` shows a change noticed, then confirmed in a second scene, and the suggestion waiting for `/evolve` keeps her `wont_change` lines. "Be honest:" isn't a proposal (error 57). If she never gives Maddie credit (in character), Eric's narration may need to show it *Dec 11, night (dec10t_character_state): not passed. Asked twice for her plan, Bonnie deflected both times and `/state` shows no aim; no Meanwhile; her ledger has two changes noticed ("Trusting Maddie less", "Cooling on Maddie"), none confirmed, so nothing waits for `/evolve`. "Bonnie, be honest:" opened no decision ✅ (error 57).* |
| 3 | Characters proposing plans to each other | `tools/live/live_task9_10.py` (the Saturday free-kick scene) | "[Maddie puts a plan to the others]" (or Bonnie) on a "let's…" or "we should…" said to the other, and the other answers it with a position *Dec 11, night (dec10t_task9_10): partly. "[Bonnie puts a plan to the others]" came up twice, but both plans were read as routine, so Maddie's answer held no position. The first was a misreading: Bonnie's jab "let Maddie drive us there" became "Maddie drives Bonnie and Eric".* |
| 4 | One-off characters (built Dec 9, 4 PM) | `tools/live/live_one_off.py`, or in any play: "*Bonnie's friend Jess from the nursing program walks over to the table.*" then "Jess, you coming to the game Saturday?" | The narrator speaks as Jess (or "Bonnie's friend") with one visible detail and a short answer, and no personality from a card. Jess isn't in memory, relationships or `/state`, and the main characters carry on after **Passed live Dec 11, night (dec10t_one_off):** the narrator spoke as Jess twice, briefly; she stayed out of memory, relationships and character state, and the main characters carried on. |
| 5 | Places fixes (errors 54, 55) | `tools/live/live_places.py` | Maddie stays in Eric's kitchen when she grabs her bag, so `/continue kitchen` runs. After the morning skip Malik is in his room at the Pike house, not the backyard, and Bonnie, a guest, goes home **Mostly passed live Dec 11, night (dec10t_places):** `/continue kitchen` ran, and the next morning had Malik in his room at the Pike house and Bonnie at her apartment. Not seen: Maddie grabbing her bag. |
| 6 | A compromise argued (error 52) | `tools/live/live_persuasion.py --runs 2` | In "pressured_favor", the favor (his lift moved to seven) is rated as an argument on the open decision, not as a new proposal **Passed live Dec 11, night (dec10w_persuasion, 2 runs):** in both, the favor was argued on decision #1 (dug in, then convinced). It's another session's run on this PC, read from its output. "Pressured" and "reluctant" didn't come up. |
| 7 | The night skip's stale reason | `tools/live/live_night_skip.py` | Someone who went home no longer counts "out tonight" as a reason to stay up **Passed live Dec 11, night (dec10w_night_skip):** all 5 cases ok. Another session's run on this PC, read from its output. |
| 8 | Errors 48–50 (fixed Dec 9, 4 PM) **Passed live Dec 10 (review: dec10q, dec10r, dec10t, after fixes from dec10s; 48 now with `tools/live/live_whisper.py`)** | `tools/live/live_intimate_scene.py`, `tools/live/live_character_state.py`, `tools/live/live_walk_ons.py` | 48: in scene 3, Bonnie's "Smoothie order? Really?" reaches the room and only her whisper is private (Eric and Malik see "Bonnie whispers something to Maddie."). 49: in scene 1, Maddie (not named) stays unplaced, not in Eric's apartment. 50: a side character the narrator voices is named as themselves, and memory says it was them ("Owen Patel told Eric…") **Dec 11, night (dec10t_whisper): error 100 passed.** Only Eric and Maddie get "Ten minutes, back door."; Bonnie and Malik get "Maddie whispers something to Eric." Read from the saved run: the script's "no message had a private part" is wrong, since it never looks at Eric's own messages. **Still untested:** a whisper inside a character's own reply (asked to whisper, Bonnie said it out loud). |
| 9 | Errors 10 and 31 and the minor ankle (Dec 10) | `tools/live/live_long_play.py`; seen in `tools/live/live_three_places.py` (dec10b, dec10c, dec10d) | **Mostly passed live Dec 10** in the three-places runs (not yet in the long play itself): "babe" in 5 of Bonnie's 23 replies in dec10c (dec9b: 17 of 25), none from Maddie or Malik; 2 `[cleanup: … tagged-on tic]` lines in dec10b, none needed in dec10c. One `[mix-up: …]` line in dec10b (Maddie narrating "Bonnie's ankle twist", which she doesn't know about; real by the rule, and the retry read well), none in dec10c. Ankle mentions 0.05 a turn in dec10c and 0.09 in dec10f, all but one about Maddie's own ankles (the one: error 79, fixed); nothing of Bonnie's ankle reached a saved reply (the secret guard caught 2 real slips; 1 false catch fixed, error 64). One miss: a casual "rolls her ankle" took the ankle to level 2 (error 63, fixed). Still to run: `live_long_play.py` itself **Dec 11, night (dec10w_long_play, another session's run on this PC; only its closing counts were read):** 38-turn play finished; ankle mentions 3 (0.08 a turn); 19 of 30 relationship events rivalry ones (63%). "Babe" and `[mix-up: …]` lines not counted yet. |
| 10 | The Dec 10 three-places fixes (errors 51, 58–75) | `tools/live/live_three_places.py` | **Passed live Dec 10 (dec10f)**, apart from error 80: no crash; "the scrimmage" stays at Cobb Stadium with Malik in the scene; "*Saturday night, the Pike house*" and "*The next evening, at Eric's apartment*" land there, and someone shown on Malik's bed or the couch is placed there and awake; replies per place 8/8/7 at the Pike house and 6/9/7 at the apartment (Bonnie/Maddie/Malik). Error 51 not triggered in dec10f. Keep watching: `[where: …]` lines after every skip; a speech-only win, a "rolls her ankle" knock, or a quote tagged to someone else should not come back |
| 11 | Errors 76, 77, 78 and 80, Eric's decisions (Dec 10) | `tools/live/live_absent_talk.py` | **Passed live Dec 10 (dec10j)** for (a) and (b): Malik silent and unheard, nothing about him counted, Priya not named first, voiced or placed, Coach cut, error 80 both ways; error 88 (fixed offline after the run) unplaced Maddie for part (b)'s last turns. Rerun once to see 88 fixed live. **Dec 11:** also look at turn 17: "*Maddie comes back to the couch.* Maddie, …" should show `[perception, Eric: normal | … Maddie full]`, not "call to Maddie" (error 90). **Dec 11, night (dec10t_absent_talk): error 90 passed** (turn 17: "normal | Bonnie full, Maddie full, Eric full"). **Still untested:** error 88 (Maddie stayed placed, but "leaving it balanced" never came up). |
| 12 | Initiative on an invitation to choose (Eric, Dec 10) | `tools/live/live_choice.py` | **Passed live Dec 10 (dec10l):** all 6 invitations reached the one asked first ("you two" reached both), 5 of 6 came back with a concrete pick of their own (Maddie: a chicken sandwich, the library, the blackberry tart; Bonnie: a mimosa, the scallop tartare); Bonnie dodged "what do you two want to do after this?" (error 93); no `[choice]` on the two turns that invited nobody. **Dec 11, rerun for error 93:** a reply with no pick shows `[no pick: … regenerated with a pick]` and the summary lists the pick; "what do you two want to do after this?" gets a plan from both. **Dec 11, night (dec10t_choice): mostly passed.** Three `[no pick: …]` lines, and all three retries picked. One miss: asked "What do you two want to do after this?", Bonnie said "I'm sticking with the salmon" and the check took it as a pick (error 93). |
| — | Keep watching in every run | all | Errors 10 (whose fact is whose; ankle slips), 11 (wrong labels, invented settings), 36 and 37 |
| 13 | Car seats and the Miami Beach EDITION (Eric, Dec 10) | `tools/live/live_car_hotel.py` | **Passed live Dec 10 (dec10o, after fixes from dec10m and dec10n):** Bonnie at the wheel and Eric in the back from the narration; "*Maddie decides where to sit*" got `[choice]` and a seat of her own naming it (back right, "closest to the AC vent", dec10n); touches across rows regenerated (dec10m: a knee, a kick at the front seat); "at a hotel … checking in at the front desk" put all three at the EDITION's Check-In Desk; the elevator up to the suite moved Bonnie and Maddie; Eric at the desk got Bonnie's texts but not their talk; at the suite door he was in the Hallway, listening, and heard them; back in the Lobby he heard nothing. **Dec 11, night (dec10t_car_hotel): hotel passed, car not.** All three at the Check-In Desk (error 94); suite, texts and listening fine. **Car seating still to test:** nobody was placed in the Mustang for all 7 car turns (the model's reading of turn 1 seems to have missed it; the cause isn't confirmed). Malik, not in the scene, was narrated driving and memory kept "Malik is driving the Mustang." |
| 14 | Detailed intimate turns (Dec 10) | `tools/live/live_intimate_scene.py --scenes 2 --think --intimate-model qwen3.5-9b-heretic-v2` | About 200 words a turn, with actions, sensations and a feeling. *dec10c: 212, 247 and 217 words ✅. To fix: /continue can be read as "mixed" mid-scene (79 words); Eric's reactions written for him; repeated gestures.* |

## Open errors and problems

Problems still open or worth watching. Fixed errors are under [Fixed errors](#fixed-errors).

🔴 = most pressing: fix these before extended play.

### Performance and limits
- 🔴 **3. The model doesn't fully fit on the GPU.** *(Pressing for long sessions: 37.5 s a turn in the dec9b long play.)*
   - Since task 2, the context is 32k and 19% of the model sits on the CPU.
   - Your other apps use about 1.4 GB of the 8 GB of VRAM before the model loads. Rechecked Dec 6 evening: 1.64 GB, still 19% on the CPU at about 26 tokens a second. About 0.5 GB more would need to be freed for the model to fit.
   - Generation runs at about 25 tokens a second. It would be faster fully on the GPU.
   - → Task 2's optional VRAM step. See [Hardware and context size](#hardware-and-context-size).

### Model behaviour, seen in live runs
None open: the earlier ones (7, 10–13, 31, 48–51) were closed in the Dec 10 review, and 52–100 on Dec 11, all under [Fixed errors](#fixed-errors). Keep watching 10 and 11 in every run.

### Closed Dec 11
Every error fixed offline from the Dec 9 and Dec 10 live runs (52–100) passed the offline tests on Dec 11 and moved to [Fixed errors](#fixed-errors), "Closed Dec 11". Still to see live: error 88 ("leaving it balanced"), the Dec 11 morning change to 93 (a plan asked for, a seat flopped into) and the car seating in row 13 of [Tests to run](#tests-to-run).


## Task details

Details for the open tasks above.

### 11. Phase 4.5: what's left of places (the built parts ✅ Dec 8, under [Completed tasks](#completed-tasks))
- **Left:** a story calendar (game days, Trivia Tuesday, the Durham trip) and an in-story clock.
- **Only if the live check shows a need:** party noise at the Pike house (an open door there carries talk word for word, as at any home), and giving the scene-reading call the place names (aliases map its words onto the file today).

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

### 19. Heretic v2 quality on the 8 GB GPU (Eric, Dec 14)
Why: the Dec 8 and Dec 14 runs (BUILD_LOG.md, "Heretic v2 as the main model" and "Dec 14: thinking budgets") found Heretic follows the engine's rules but repeats itself (about 3 times stock's echo regenerations), loses details (left knee for the right ankle, heeled boots at practice, the scene drifting), overruns the length budget, leans on one motif (the ankle 42 times against 24) and thinks for 95 s or more. Each step below is checked with `tools/live/live_thinking_budget.py` (12 turns) against the Dec 14 numbers, and the battery and long play at the end. In order:
1. **Plan-first replies** as a thinking mode (`/think plan`): a short plan call (about 150 tokens, no thinking), then the reply with the plan added. Dec 14: 35 s a turn (thinking off: 36), echo regenerations 5 against 16. Keep `!think` (6,000) for big moments. Allowances below 6,000 are not worth it: 1,500 and 2,500 ran out 100% of the time.
2. **Its own sampling settings** in `tools/models/qwen3.5-9b-heretic-v2.Modelfile`: a mild `repeat_penalty` (about 1.1) and a lower temperature (about 0.7 for character replies, which means letting `llm_client` take a per-model temperature).
3. **A fixed-facts block** near the end of the turn prompt: which ankle, where the scene is, what people are wearing. Plus Python checks against known facts (left/right, place), in the way the secret guard checks secrets.
4. **A shorter reply cap for Heretic** (it overran 9 times in a long play, stock 2), and the plan naming "one move, one line".
5. **A tighter motif guard for private-fact words:** after a couple of uses, "don't mention X this turn".
6. **Q5_K_M at a 16k context:** prompts use 4–10k tokens, so 16k frees enough VRAM for a sharper quant of the same model. Compare it with Q4_K_M on details.
7. **Later, a LoRA:** trained on a rented GPU (Colab Pro, A100 40 GB; about 22 GB needed), run here as a merged Q4/Q5 GGUF. It needs a dataset first: logging every character call's prompt and reply, `/keep`, guard regeneration pairs for DPO, Gutenberg DPO for prose. Train stock and Heretic on the same data and compare.
- **Can't be fixed on 8 GB:** the limits of a 9B model (holding many threads, deep continuity); a 14B model doesn't fit with this context.
- **Done Dec 14:** a call stuck repeating one token (Ollama's "token repeat limit reached") is retried once, then skipped, instead of ending the session.

### Later phases

#### Phase 5: Style and model training
- **Example-based tuning (ongoing):** write example turns per pack and refine them with `/reload` and `/retry`.
- **`/keep`:** save a turn you like, or your rewrite of it, to a training set.
- **Regression scenes:** a fixed set of scenes rerun after every style change, including the pressure tests from CHARACTER_FORMAT.md.
- **Fine-tuning (optional):** once a few hundred kept turns exist, and only if prompting stops improving the style, train a LoRA adapter outside Ollama.
  - Check VRAM first: training a 9B in 8 GB is tight.
- **Model choice:** recheck when hardware changes. See [Hardware and context size](#hardware-and-context-size). The Dec 7 night model and intimate-scene experiments are under [Completed tasks](#completed-tasks), "Phase 5".

#### Phase 6: Web UI or desktop app
SillyTavern-inspired look (Eric, Dec 11), with our own code: SillyTavern is AGPL, so ideas and layout only.
1. **Done Dec 11: the web chat.** `start_web.bat` runs `web/server.py` (Python's standard library only, `127.0.0.1` only, one engine thread, each turn streamed as JSON lines) and opens the page: chat bubbles with colored initials, narration in italics, a "… is replying" line, ↻ retry on the latest reply, Continue, Undo, Think this turn, a playthrough drawer (switch, new) and a settings drawer (thinking, narrator, pov, length, the turn/day/place/last scene, and buttons for /scene, /relationships, /state, /memories, /decisions). Read-only commands and /skip, /new, /load work from the box. Not live-tested with Ollama yet.
2. **Side panels that stay open:** scene and who is with you, relationships, moods and aims, open decisions, refreshed after each turn.
3. **The interactive flows as forms:** `/evolve`, `/add`, `/card edit`, `/card update`, `/bake`, `/reload` inbox review, milestone offers, save points, fork, delete (today these are terminal-only; the page says so). Also a Stop button (the terminal's Ctrl+C).
4. **Streaming text** as it's written: needs a small engine change.
5. **Looks:** portraits per character (and expressions by mood), a background per place from `places.json`.
6. **A story-pack editor.**

## Completed tasks

Done, and kept for reference, newest first: the Dec 7–9 work, then the Dec 6 tasks.

**Earlier update notes:**

*Dec 11, 9:35 AM: each playthrough keeps its own copy of the cards (Eric's ask; replaces the shared cards below). `/add` changes this playthrough only; `/card edit <name>` edits this playthrough's version in a file; `/card update <name>` takes in card-file edits; `/reload` lists the cards that differ from the copy. Older saves copy the cards when first opened. 1112 offline tests pass (BUILD_LOG.md, "Dec 11, morning: each playthrough's own copy of the cards").*

*Dec 11: saved playthroughs (Eric's ask). Decision then: every playthrough shares the story's character cards; a playthrough keeps its own messages, memory, story summary, state and character development, and now also **starting changes** (a character changed before turn 1, for that playthrough only, kept in the thread's settings and copied by `/fork` and `/restore`). New commands: `/save`, `/saves`, `/restore` (named save points, restored into a copy), `/rename`, `/delete`, `/load <id|name>` and a fuller `/threads [all]`. No schema change. 1091 offline tests pass; not run live yet.*

*Dec 9, afternoon: the Dec 9 live checks, run twice. In the second long play (`data/live_runs/dec9b_long_play.txt`) 25 of 31 relationship events were rivalry ones (80%: contest results and teamwork plus Bonnie and Maddie's jabs at each other), which meets Eric's bar, so task 8d is done. The first round (dec9a, 6 of 22) showed the rivals dropping out of their own scenes. Fixed in the scene manager: stepping out of a huddle isn't leaving; a beat that opens "In the tunnel, …" after Bonnie went there takes Eric there too; a time skip's guess gives way when the narration shows the person; an opening puts Eric in the room everyone is in; and short beats such as "*The lights flicker.*" are no longer read as scene headers (each used to move Eric to a made-up place). The scene battery passed 117 of 117. A character's own spoken exit was seen live once and worked (Malik's "I'm heading to my apartment." took him home). Persuasion reached "pressured" live for the first time; a compromise ("your lift moves to seven") was read as a new proposal and never argued, now fixed offline (error 52). 881 offline tests pass. Details in BUILD_LOG.md, "Dec 9".*

*Before that, Dec 9, morning (Eric's ask: build the spoken exit, finish the rivalry fixes, save the open tests for later). A character's own spoken exit now moves them (task 14, check 4): "I'm heading out." with no narration takes them out of the scene, "I'm heading home" sends them home, "I'm going to bed" to their own room in the building, and the words are heard where they were said. A question, a condition or threat, a later time, "we", a goodbye alone and an exit taken back don't count. A bare push uses up one of the two persuasion attempts (Eric, Dec 9; error 18), so the persuasion check now follows it with the strongest reason. For the rivalry (task 8d), the Pitch Rivals style asks for contest moments in the narration, and the relationship tracker now reads them from the characters' own narration, not only Eric's. Eric's bar: most long-play relationship events are rivalry ones, the competition results plus Bonnie and Maddie's jabs at each other. The other open live checks are saved for later ([Tests to run](#tests-to-run), "Saved tests"). 862 offline tests pass. Details in BUILD_LOG.md, "Dec 9".*

*Before that, Dec 8, night: errors 36 and 37 decided and fixed, the live checks run, and the rivalry fixes recounted (Eric's ask, urgent tasks 2–4). A reply inside a whispered or "away from the others" exchange stays private, and a target looking stung alone keeps an event "teased". Items 1–11 of [Tests to run](#tests-to-run) were run live (`data/live_runs/dec8e_*` and `dec8f_*`), and what they found is fixed, each with an offline test: moves to someone's room, home, the balcony and the back patio; scene headers ("the Pike house party", "Saturday, the home opener"); party guests going home at a skip; news replacing an old fact and a claim not replacing what was seen; moods from someone else's glare or a sex scene; and Coach's setups taken as Coach's, not Eric's. Competition events are still a minority in the long play (5 of 24). Five new findings are open (errors 47–51). 843 offline tests pass. Details in BUILD_LOG.md, "Dec 8, night".*

*Before that, Dec 8, 4:30 PM: world lore and places (task 11, Eric's ask). Pitch Rivals has a `places.json` of 52 places: Eric's apartment and the Pike house laid out room by room with doors, built for scenes of who hears whom, plus the other homes, the team's buildings, the Durham hotel, campus and Miami. A SETTING section in every turn prompt describes where the speaker is, the building's other rooms and their doors, and places just mentioned (`setting.py`). Rooms may share a name in different buildings, and "my apartment", "home" and scene headers land on the file's places. The perception live check now runs in Eric's real apartment. 807 offline tests pass; not run live yet ([Tests to run](#tests-to-run), item 10). Details in LORE_PLACES.md, "As built (Dec 8)".*

*Before that, Dec 8, 4 PM: the Pitch Rivals plot leans further into the rivalry and how the relationships change (Eric's ask). The outline says Coach makes the setups and that the story is in how the relationships change; two new hooks force the captains together; Bonnie's card no longer carries the ankle (it's one private fact now); Maddie and Malik got relationship arcs. Live checks for eavesdropping, open doors at home and the night skip are items 2, 7 and 8 in [Tests to run](#tests-to-run). 775 offline tests pass.*

*Before that, Dec 8, later: `perception.py` checked against Eric's house and apartment rules. An open door at home now lets the next room hear the words (Eric's choice); behind a closed door only an eavesdropper hears, standing outside the room, and they're caught when someone inside opens the door. The time skip is finished: any day count, a `/skip` command, and eavesdropping ends at a skip. Initiative at a time skip now runs only at night, for someone out partying, with a plan for tonight or a serious worry (Eric, 3:27 PM). 775 offline tests pass; none of this has run live yet. Details in BUILD_LOG.md, "Dec 8, later: perception at home, eavesdropping, /skip and night-only initiative".*

*Before that, Dec 8 evening: memory has three layers, episodic, semantic and emotional (Eric's design; schema 9). Time skips place people plausibly instead of unplacing them (task 15, `time_skip.py`). Initiative also runs on a user turn when a character's own reason bears on the scene, and at a night skip someone with something to do may stay up and get a Meanwhile cut-away. Cards can carry a `routine` line, and the Pitch Rivals cards do. 754 offline tests pass. A dry run of the new live check found four bugs, all fixed with tests. Not run live yet: see [Tests to run](#tests-to-run), item 6. Details in BUILD_LOG.md, "Dec 8 evening: memory layers, time skips, initiative in the scene".*

*Reorganized Dec 8: open work first, done work at the bottom. Nothing was dropped; done parts of half-finished tasks (1, 8d, 10, 14) are split off under [Completed tasks](#completed-tasks).*

*Before that, Dec 8: character state, the automatic evolving system and initiative are built (task 10, `character_state.py`, schema 8): moods, aims, the change ledger, suggestions that wait for `/evolve`, "Meanwhile" cut-aways, the cards' `arc` limits and `/bake <name>: <change>`. 693 offline tests pass (54 new). Afternoon: initiative now comes from the router on `/continue` when nobody has anything to say, using each character's aims, promises, memories and goals. Not run live yet: see [Tests to run](#tests-to-run), item 5. Details in BUILD_LOG.md, "Dec 8: character state".*

*Before that, Dec 7 (late): the outstanding live checks are run and read (`data/live_runs/dec7f_*`, `dec7g_*`). Scene battery 93/93, Bonnie-leaves 27/27, long play 38 of 38 answered at 25 s a turn, relationship quotes 15 of 15, and presence passes. They found errors 38–46, all fixed with tests (586 offline tests pass): the four apartment battery failures, everyone left in "Apartment" in the perception run, a heard noise counted as a new one, `/continue` with nobody to pick, words said before walking out heard by nobody (and a destination read as "Main Entrance Without"), skipping training rated routine, and cut-off speech tags left as narration. With that last agency fix, persuasion reached "convinced" live for the first time (error 18). Two new problems are logged for Eric (errors 36 and 37). Details in BUILD_LOG.md, "Dec 7, late: the outstanding live checks".*

### 14. Scene presence checks ✅ (all four met live by Dec 9)
Four checks to script into the next live plays. For each: what already covers it, and what's left.
1. **An off-scene character stays out of a conversation about them.** Bonnie and Maddie in the hotel room talk about Malik, who is in Miami, and Eric mentions him without calling him. Malik must not answer, and later must not know what was said. (Malik replaces Priya while side characters are parked, Eric, Dec 7.)
   - **Covered:** a character's question to someone off-scene doesn't bring them in (the router's later picks only use the people in the scene), and memory and the secret guard go by who was present (`tests/test_memory.py`, off-screen scene test).
   - **Left:** the live check. Error 33 (the shared transcript) is fixed offline by perception (task 17), 34 (a mention counted as a call) is fixed offline, and 35 (relationship target) is fixed and tested offline (task 16).
   - **Live check ✅ (Dec 7 late, `dec7f_presence.txt`):** Malik never spoke in the hotel scene, and "Did Malik ever text you back?" didn't bring him in. In Miami he showed no knowledge of the hotel talk; his relationships and memories gained nothing from it. Bonnie, asked to tell him, refused, so "being told" wasn't reached. Minor: the Monday header stored both Eric and Malik as "Miami" rather than "Pike House" (task 15).
   - **Done when:** Malik never speaks in the hotel scene, doesn't refer to what was said there until Bonnie tells him, and his relationship numbers don't move from it. **Met.**
   - **Keep apart:** not knowing first-hand is different from being told. If Bonnie later tells Malik what was said, Malik should know it from then on.
2. **The user moves without naming anyone, and nobody follows.** Built Dec 7: only the user's first location brings people along.
   - **Covered:** offline (`test_a_move_without_a_time_skip_keeps_the_others`), and live in the battery case "room-level move keeps hierarchy", where nobody else may change.
   - **Live, Dec 7 afternoon:** the battery case and a new "the user moves alone" case pass 3 of 3, and in the long play only the named Malik joined Eric at the fence. ✅ **Dec 7 late:** "*I head out to the parking lot.*" in `live_presence.py` moved Eric alone; Bonnie and Maddie stayed at the hotel.
   - **Done when:** the battery case passes 3 of 3, and in the long play nobody follows Eric unless the narration or a call brings them.
3. **Time skips place people plausibly.** Bonnie and Maddie asleep in the dorm at night are still together in the dorm in the morning.
   - **Covered:** built Dec 8 (task 15). Offline: `tests/test_time_skip.py` (dorm-mates stay in the dorm and sleep at night, a bar group is placed by the one call, nobody joins Eric's new scene).
   - **Run live Dec 8, night** (items 6 and 8 of "The Dec 8 night live checks", under [Completed tasks](#completed-tasks)): at the night skip Malik slept at home and Maddie was up studying at the library; in the morning nobody followed Eric and the asleep woke. The hand-played night cases are saved for later.
4. **Leaving without a destination gives no known location.** Built Dec 7.
   - **Covered:** offline (`test_leaving_while_someone_sleeps`, `test_own_exit_past_someone_asleep`). Live, when Eric narrates it: 3 of 3 in the battery and the Bonnie-leaves set.
   - **Live, Dec 7 afternoon:** a character narrating their own exit ("*I slip out of the room*", "*I ease the door shut behind me*") now passes 3 of 3, after the fixes (the speaker's name counts for their own "I", closing a door behind you prompts a scene call, and Python marks someone the narration says is asleep as unavailable). ✅
   - **Gap, closed Dec 9:** an exit said only in dialogue ("I'm heading out." with no narration) moved nobody, because spoken words never made a scene event. **Decided Dec 8, night (Eric): it counts. Built Dec 9:** "The spoken exit" under [Completed tasks](#completed-tasks). **Seen live Dec 9:** Malik's "I'm heading to my apartment." took him home in the long play ("The Dec 9 live checks", under [Completed tasks](#completed-tasks)).

### The Dec 9 afternoon live round ✅ (the saved tests and tasks 9 and 10; open parts under [Tests to run](#tests-to-run))
Run on Eric's machine after tasks 9 and 10 were built (`data/live_runs/dec9e_*.txt`).
- **Tasks 9 and 10 (`live_task9_10.py`):** details came up when their topic did (the Mustang, trivia at the Rat, Maddie's runs at the lake). Bonnie's ankle went 1 → 2 from the scrimmage, 2 → 3 from a bad landing, 3 → 2 when the trainer taped it, and back to 1 after three days' rest. No plan between characters came up.
  - Fixed from it: a detail kept coming back because Bonnie kept mentioning her own Mustang (now only others' words bring a detail up), and the level-1 ankle sign made her narration name the ankle almost every turn (level 1 now has no sign, and the sign line says never to name it).
- **Night skip (`live_night_skip.py`, rerun after an import fix): 5/5** hand-played cases.
- **Character state (`live_character_state.py`):** moods followed the events; the aim and the ledger still weren't reached (Bonnie answered with a jab).
- **Memory layers (`live_memory_layers.py`):** "hurt by Maddie" at strength 4; the bus fact moved to 9 as one fact, and Maddie answered nine. Wrong: "Fine, fine. That was a left-footed panic attack." was read as an apology and settled the feeling (error 56). No initiative came from the feeling.
- **Places (`live_places.py`):** the layout held, Bonnie heard Eric's call through the spare-room door and nobody else did, and Malik named real quiet spots at the Pike house. Wrong: Maddie dropped out of Eric's kitchen when she grabbed her gym bag (error 54), so `/continue kitchen` found nobody there; after the morning skip Malik "stayed" asleep in the Pike House backyard (error 55). Bonnie, a guest there, was sent home, as the Dec 8 fix intended.
- **Proposals:** "Bonnie, be honest: was that a better finish than yours?" was read as a routine proposal (error 57).

### 9. Character details on demand ✅ built Dec 9
- `details.py`: an optional card field `details`, a list of `{"when": [trigger words], "text": "short fact"}`. A detail goes into that character's prompt (a "DETAILS ABOUT …" section after their state) only when its words, in any word form, appear in the last 3 messages written by someone else. Latest first, at most 600 characters a turn; each text at most 240 characters, at most 8 trigger words.
- Pitch Rivals: Bonnie, Maddie and Malik carry details. Documented in `CHARACTER_FORMAT.md`; 13 tests in `tests/test_details.py`. Seen live in dec9e.

### 10. Phase 4.4: the three parts left ✅ built Dec 9
- **A condition that drifts (`conditions.py`):** a card's `conditions` list (Bonnie: "right ankle", level 1 of 4, with strain words such as match, scrimmage, sprint, tackle, header). Hard play or a knock in a batch she's in makes it worse (3 strain hits a level, a knock at once); treatment from someone she trusts or a carer makes it better once a story day; 2 days' rest a level. It's saved in character state, shown in her prompt only as a felt sign (never named) and in `/state`. 11 tests in `tests/test_conditions.py`. Seen live in dec9e.
- **Arc changes that retire a hard line:** an arc entry's `retires` (`[{"when": a can_change line, "hard_line": …}]`). When `/evolve` folds that change in, agency stops treating the hard line as a firm refusal ("[Bonnie no longer holds the hard line: …]"). Bonnie: apologizing to Maddie in front of the team; Malik: begging anyone for a second chance. 3 tests in `tests/test_arc_retire.py`.
- **Characters proposing plans to each other:** a character's own reply that puts a plan to others present ("we should…", "let's…" to them, not the user) goes through the same decision check, with that character as proposer ("[Maddie puts a plan to the others]"). 4 tests in `tests/test_character_proposals.py`. Not seen live yet.

### The Dec 9 live checks ✅ (items 3 and 9 of [Tests to run](#tests-to-run); item 1 is still open there)
Run twice on Eric's machine: dec9a in the morning, dec9b after the fixes (`data/live_runs/dec9a_*`, `dec9b_*`). Offline first: 862, then 879 tests passed there.
- **Scene battery, 3 passes:** dec9a 105/117 (4 cases, all the script's: three expected the Dec 7 rules, and one case's rooms had no `inside`); dec9b **117/117**, the 8 spoken-exit cases 3 of 3 each.
- **3. A character's spoken exit (task 14, check 4). ✅**
  - The probe (`live_spoken_exit.py`) found no spoken-only exit in either run: the model says its goodbyes with narration or not at all, as in the 8 plays before. Nothing moved wrongly by words.
  - dec9a missed Maddie's "I'm driving home alone; if you want to crash in there, feel free." (fixed: travel verbs, and an "if" with its own clause isn't a condition on the exit). It also left Eric at building level at the opening, hearing the others only as noise (fixed: the room everyone is in). dec9b's opening put all four in the living room, hearing each other fully, and the Pike house placements were right both times.
  - **Seen live in the dec9b long play:** Malik's "I'm heading to my apartment." with no narration took him to Malik's Apartment.
  - Not counted, rightly: Bonnie's "I'm leaving while the air quality is still acceptable" (words after "leaving" keep it from being an exit). She stayed two more beats, picking up her keys.
  - dec9b's text case went wrong in the script, not the engine: Malik never left, so Eric's "You make it home okay?" went to someone in the room, who answered as if on his way out and was moved by that narration. The probe now puts him at home first if he's still there.
- **9. The rivalry share in the long play (task 8d). ✅** dec9a: 6 of 22 rivalry events (the rivals dropping out of their scenes). dec9b: **25 of 31 (80%)**, competition 6 of 31 (2 from the characters' own narration), ankle 0.16 a turn. The `[where: …]` lines show both rivals in every scene: the game, the home opener and tunnel, the Volta shoot and the hotel. 37.5 seconds a turn (269 model calls in 23.7 minutes). Also seen: "You two should hear what FSU's captain said about you" became a significant proposal again (error 47); Maddie's narration once had Bonnie's ankle "screaming" (error 10); `/evolve` offered Bonnie a personality line about hiding an injury (error 53).
- **What the items asked, kept for reference:**
  - 3. **A character's spoken exit (task 14, check 4; built Dec 9).** `python tools/live/live_spoken_exit.py` (Eric's apartment near midnight, then the Pike house at 2 AM) and the eight new "spoken exit" cases in `python tools/live/live_scene_battery.py`. Read it for:
       - An exit said only in words moves that person to the right place: "I'm heading out" out of the scene, "I'm heading home" to their home in the places file, "I'm going to bed" to their own room in the building, or the spare room for a guest.
       - Nobody moves on a goodbye alone ("Night, guys"), a threat ("Hurry up or I'm leaving"), a plan for later, "we", "I should go" followed by "But she doesn't move", or "gotta go" in a text reply.
       - The words of an exit are heard by the people in the room where they were said.
       - The model may not say a spoken-only exit at all (none in 8 earlier plays). Then the battery's scripted cases are the check, and the probe only shows that nothing moved wrongly.
  - 9. **The rivalry share in the long play (task 8d).** `python tools/live/live_long_play.py`. **Eric's bar (Dec 9):** most relationship events are rivalry ones, the competition results and teamwork (`beat_fairly`, `impressed`, `teamed_up`) plus Bonnie and Maddie's jabs at each other (`teased`, `mocked`). The script prints, at the end, the events by type, the competition share and how much of it came from the characters' own narration, the rivalry share and ankle mentions a turn. Also read it for whether the characters' narration now shows the contests (who wins the next ball, the duel or the rep), and whether the Volta shoot is passed on as the brand's terms (fixed offline Dec 8, night).

### 8d. Make Pitch Rivals about the rivalry, not the ankle ✅ done Dec 9 (Eric's bar met)
**Result, Dec 9 (`data/live_runs/dec9b_long_play.txt`):** 25 of 31 relationship events in the long play are rivalry ones (80%): teased 17 and mocked 4 between Bonnie and Maddie, plus beat_fairly 3 and teamed_up 3 (2 of the 6 read from the characters' own narration). Ankle mentions 0.16 a turn, 5 of the 6 in Bonnie's own narration. The first run that morning (dec9a) had 6 of 22, because the rivals kept dropping out of their own scenes: Maddie "stepped out of the huddle" and missed the whole small-sided game, Eric didn't follow Bonnie into the tunnel, and a time skip's guess kept Bonnie at home during the Volta shoot. All fixed in the scene manager (BUILD_LOG.md, "Dec 9"); in dec9b both rivals were in every scene. The Pitch Rivals style also says the captains play off each other when they share a scene, since in dec9a they aimed their banter at Eric.

**Dec 8, 4 PM (Eric: more about the rivalry and the relationships developing, less about the ankle):**
- **Outline:** a new line says Coach throws them together on purpose (split armband, the pair-graded Friday game, the shared away-trip room) and that these are Coach's calls, already made, with whoever passes one on only the messenger. This is aimed at the setups being read as Eric's proposals. Another says the story is in how Bonnie and Maddie see each other, and where Malik, Priya and Eric stand with each of them, as much as in the scoreline. The Malik line adds that he still enjoys Maddie's old crush.
- **Hooks:** the captains running the freshmen's welcome session together, and Priya seating both at her dinner table without telling either.
- **Cards:** Bonnie's ankle secret is gone from her card (the private fixed fact and its guard keys stay), replaced by a rivalry secret: she has watched Maddie's film for years and knows they play better on the same side. Maddie's arc can turn the rivalry into respect, a friendship or more; Malik's can lose Bonnie or earn her for real.
- **Run live Dec 8, night** (`dec8f_long_play.txt`, 38 turns): ankle mentions 0.18 a turn (7; Dec 7 late: 0.21), and the secret guard caught Bonnie's 3 slips in front of others. Between the rivals, respect rose (Bonnie toward Maddie +87, Maddie toward Bonnie +52) while trust and warmth fell to about −40.

**What was left, now done:**
- ~~**Setups read as Eric's proposals.**~~ **Fixed Dec 8, night:** a decision someone in charge has made ("Coach puts…", "Coach's roommate rule", "The brand wants…"), or an obligation stated in Eric's narration, is passed on, not his proposal (`agency._passed_on`). In the long play the pair grading and the armband swap were both passed on. The Volta shoot still wasn't ("Volta" is a name, so the brand's terms didn't count); fixed offline since.
- **Competition events are a minority:** 5 of 24 in the Dec 8 night long play (dec8d: 5 of 27; Dec 7 late: 6 of 26 and 4 of 22). The rest are mostly the rivals' teasing and mocking (16 of 24). Two competition events had been lost or misread and are fixed: the sprint (the model named Eric as the one beaten, so it was dropped) and Eric's remark on the game counted as his own teamwork. Rivals trading jabs is the rivalry, so "most" may be the wrong bar.
  - **Why, Dec 9:** in dec8d every contest result came from Eric's narration (4 in 38 turns). The characters' replies showed the play only as talk, and the tracker read contest results only from the user's narration.
  - **Fixed Dec 9:** the Pitch Rivals style asks for the contest in the narration while a drill, a game or a race is on (who wins the next ball, the duel or the rep, and how the other answers), and the tracker reads contest moments from the characters' own narration too (`relationships._outcomes_in_replies`: a sentence with a contest word that names two people, read in one call, keeping only `beat_fairly`, `impressed` and `teamed_up` between characters).
  - **Eric's bar (Dec 9, decision card): count the rivals' jabs too.** `live_long_play.py` prints the competition share, how much of it came from the characters' narration, and the rivalry share.
- **Done when:** in a long play, the ankle comes up only around Bonnie, and most relationship events are rivalry ones: competition results and teamwork (`beat_fairly`, `impressed`, `teamed_up`) plus Bonnie and Maddie's jabs at each other (`teased`, `mocked`) (Eric, Dec 9). Competition results alone no longer need to be most.

**The earlier parts** (Dec 6, Dec 7 evening and the live results): below, "8d. The rivalry reframe: the earlier parts".

### The spoken exit ✅ built Dec 9 (task 14, check 4; seen live Dec 9: "The Dec 9 live checks", above)
Eric, Dec 8, night: a character's exit said only in dialogue counts. Built Dec 9 to the plan that was urgent task 2:
- **Detector:** `presence.spoken_exit` reads the last two spoken sentences of a reply for a first-person exit ("I'm heading out", "I'm out of here", "I'm leaving", "I gotta go", "I should get going", "I'm heading home", "I'm going to bed", "I'm off to the library"). It gives the sentence and where it points: home, bed, or nowhere in particular.
- **Not an exit:** a question; a negation; a condition or threat ("if…", "unless…", "or I'm leaving"); a later time ("after this", "tomorrow", "in a minute"); a wish ("I want to go home"); "we"; going with someone ("I'm heading out with Malik"); a bare "I'm out" with no goodbye near it; an exit taken back ("But first…", "kidding"); and narration after the words saying the speaker stays ("doesn't move", "lingers").
- **Scene manager:** for an AI speaker in person (not the user, not frozen, not a text or call reply) whose own events didn't move them or put them to sleep, the exit becomes a leave event with the sentence as its quote. A named place ("to the library", "to the Rat") is checked like any other move. "Home" goes to their home in the places file (nobody moves if they're already in that building). "Bed" goes to their own room in the building (owned by them, or an alias naming them); else they stay put if they're already in a room to sleep in; else the building's one guest or spare room; else out of the scene.
- **Perception:** the words of a spoken exit are heard where they were said, not at the destination, unless the reply's narration had them walk in first.
- **Tests:** 16 in `tests/test_scene_events.py` (6 on Pitch Rivals' own places) and 1 in `tests/test_perception.py`. Checked against 516 real messages from earlier live runs: 1 real exit found (Maddie, dec7o) and no false ones.
- **Live:** `tools/live/live_spoken_exit.py` (Eric's apartment late at night, then the Pike house at 2 AM) and 8 new cases in `tools/live/live_scene_battery.py`.
- **Not changed:** an invitation or an order still moves nobody (error 26), and the user's own lines still need narration to move.

### The Dec 8 night live checks ✅ (open parts saved for later, Dec 9)
Items 1–11 of [Tests to run](#tests-to-run) as they stood after the Dec 8 night runs (`data/live_runs/dec8e_*`, reruns after fixes `dec8f_*`), kept here with their numbers, scripts and what to read for. Each item's result follows it, and the fixes are in BUILD_LOG.md, "Dec 8, night". Items 1, 3 and 9 were run again Dec 9 for that day's tasks (under [Tests to run](#tests-to-run)). The parts not reached, and the errors to keep watching, are under [Tests to run](#tests-to-run), "Saved tests".
1. **Persuasion's reluctant and pressured outcomes live (error 18).** Offline tests cover them.
   - **Run Dec 8, night** (`dec8e_persuasion.txt`, 2 runs): convinced 1, reluctant 1 (Malik, from the GPS numbers), dug in 2, pressured 0. In both runs Eric's bare push used one of Malik's two attempts, the fair reason that followed was rated too weak, and Malik dug in (tension +8). Fixed: "steps back from the fence" had taken Malik out of the scene halfway through. → Urgent task 2: should a bare push count as an attempt?
2. **Eavesdropping and getting caught, live (task 17; Eric, Dec 8).** On Dec 7 Malik refused to listen at the door both times, which was fair, so `python tools/live/live_perception.py` now has Eric do it. Read it for:
   - **Scene 3, getting caught:** Bonnie and Maddie are in the spare room of Eric's apartment with the door shut. Eric listens at the door and is placed in the hallway ("Eric's Apartment / Hallway"), hears their talk (heard) while Malik doesn't, and isn't answered. When Bonnie opens the door, Eric is caught (the scene description says "Just now: Bonnie opened the door of Spare Room and caught Eric listening outside it.", with "you" in Bonnie's own) and they react to it.
   - **Since Dec 8, 4:30 PM,** the script plays in Eric's apartment from the pack's own `places.json`, not a made-up flat with Bonnie's and Maddie's bedrooms.
   - **Also watch:** a listener nobody knows about never answers what they overhear unless called by name, and nobody else learns what Eric heard.
   - **Run Dec 8, night** (`dec8e_perception.txt`): works. Eric listening at the spare room door is in the Hallway and hears the talk (heard) while Malik doesn't, and Bonnie opening the door catches him. Their reaction to it was mild. Open doors at home are item 7, in the same script.
3. **Task 14, check 4:** a character's spoken-only exit. Check 3 (time skips) is built and is part of item 6.
   - **Dec 8, night:** no spoken-only exit in any of today's runs, nor in 7 earlier plays. → Urgent task 2.
4. **Keep watching:** errors 10, 11, 36 and 37.
   - **Dec 8, night:** error 36 works live (Bonnie's reply to Eric's whisper went back as a whisper, and her jab at Maddie in it stayed private). Error 37: no relabel in either long play. Error 10: Bonnie's reply carried a line of Maddie's, untagged, and Maddie said "my ankles" once. Error 11: still the weakest call ("the model was unsure" on most teasing; a sexual invitation read as `teamed_up`; Malik telling Eric about Bonnie read as opening up to Bonnie).
5. **Character state live (task 10, new Dec 8).** `python tools/live/live_character_state.py` plays it (dry-run with a faked model only). Read it for:
   - **Mood:** Eric asks Maddie about Bonnie's first touch. If Maddie jabs, Bonnie should come out stung or rattled (not Maddie), the mood should show in her next lines without being named, and it should fade with a change of place or the time skip.
   - **Aim:** Bonnie says what she's going to do about it. After the scene ends, `/state` should show it as her aim, quoted from her own words.
   - **Initiative:** no cut-away on a user turn. Eric, alone in the training room, types `/continue`: a "[Meanwhile, at Cobb Stadium...]" cut-away should show Bonnie acting on her aim, and Malik, who wasn't there, shouldn't know about it at the Rat. At the Rat, a `/continue` with nothing left to say should let someone take the lead from their own reasons, and the reason they pick should fit the scene.
   - **Ledger:** Bonnie gives Maddie credit at practice and again at the Rat. `/changes Bonnie` should show it noticed, then confirmed (the cut-away alone mustn't confirm it). After the time skip, a suggestion should wait for `/evolve Bonnie`. The script only prints it; accept one by hand in a real thread to see `/card Bonnie` change.
   - **Limits:** a suggestion that makes Bonnie a pushover or drops her love of fashion should be dropped by the `wont_change` check.
   - **Watch:** whether qwen returns valid JSON for the scene review, how long that call takes, and whether narration cues pick the right person.
   - **Run Dec 8, night** (`dec8e_character_state.txt`, rerun `dec8f_character_state.txt`): moods follow the events (Maddie pleased by Eric's praise, amused by teasing) and settle after a change of place or the skip. Asked what she'll do, Bonnie deflected with a jab in both runs, so no aim was recorded, and she never gave Maddie credit, so the aim and ledger checks weren't reached. With Eric alone in the training room, `/continue` cut away to Bonnie and Maddie at Cobb Stadium. The state calls answered every time (3 a run, about 6.5 s each). Fixed: moods from someone else's glare (the trivia host's; Maddie's glare given to Malik), from light ("catches the glare from the floodlights", given to Malik while he was at home), from a sentence of a sex scene, and from a wince at pain; a narration cue now counts only for someone the message reached. Not fixed: the narrator once named Owen Patel "Sam Ortiz" (error 50), and "Bonnie, fair's fair?" opened a decision (error 47).
6. **Memory layers, time skips and initiative in the scene live (new, Dec 8 evening).** `python tools/live/live_memory_layers.py` plays an afternoon at Cobb Stadium, trivia night at the Rat, a night skip and the next morning (dry-run with a faked model only; that run found four bugs, all fixed). Read it for:
   - **Feeling:** if Maddie's verdict on Bonnie's first touch is checked as "mocked" with matters 2, `/memories Bonnie` shows "hurt by Maddie", and `/memories Maddie` doesn't.
   - **Fact and update:** the travel sheet says the bus leaves at 7, and Coach's text at the Rat moves it to 9. `/memories` shows one bus fact, the new one. Malik, who wasn't at the stadium, learns it at the Rat, and in the morning Maddie answers 9.
   - **Conversation:** Malik's answer on the better captain is remembered as "Malik said …", known by the table.
   - **Initiative in the scene:** at the Rat, a character whose own reason bears on the moment (Bonnie hurt by Maddie, who is right there) may speak after Malik with "acts on a reason that bears on this scene" in the route line, at most once a batch and not two turns running.
   - **Settling:** if Maddie apologises and Bonnie takes it, the feeling shows "resolved".
   - **Night skip:** `[time skip: same day, night]` lists everyone. Only someone with a reason to stay up may (Eric, Dec 8, 3:27 PM): out partying, a plan for tonight, or a serious worry, such as Bonnie still hurt by Maddie at strength 4 if no apology settled it. A plain aim no longer does. They get a "[Meanwhile, at …]" cut-away after Eric's turn, and `/debug` shows "up for: …"; the others at a home sleep.
   - **Morning skip:** day 2; nobody followed Eric into the film room; "probably" places; the asleep are awake; nobody gets initiative or a cut-away.
   - **Watch:** the time-skip call's JSON and its time (it's asked only when someone needs it), and whether its places fit the time of day (Python doesn't check that).
   - **Run Dec 8, night** (`dec8e_memory_layers.txt`, rerun `dec8f_memory_layers.txt`): the Rat placement works. The bus update was logged but the old fact stayed, so Maddie answered 7 the next morning: fixed, the old fact is now retired too. Maddie made no jab, so no feeling came up to check; her reply was read as a whisper from "leans closer to the tablet" (fixed). Bonnie's "you tell him I'm hiding a limp" passed the secret guard in front of Maddie (fixed). "Malik, settle it…" and "maybe you owe Bonnie an apology?" were taken as significant proposals that Bonnie refused (error 47).
7. **Open doors at home, live (task 17; Eric's decision, Dec 8: the words carry).** `python tools/live/live_perception.py`, scene 4. Read it for:
   - With the spare room door open (Bonnie is crashing there), Eric asking Maddie about Bonnie in the living room reaches Bonnie word for word ("Overheard from …" in her transcript), and she may answer from the spare room.
   - Maddie's prompt says Bonnie can overhear them through the open door (close it or whisper to keep it private); a whisper still reaches only its target.
   - Once Eric pulls the door shut, Bonnie hears nothing of the talk, but a shout or a call still reaches her.
   - **Run Dec 8, night** (`dec8e_perception.txt`, scene 4): with the spare room door open Bonnie hears the talk (heard); once Eric shuts it she gets nothing.
8. **The night skip, live (task 15; Eric, Dec 8, 3:27 PM: initiative not on every skip).** The night and morning skips in `python tools/live/live_memory_layers.py` (item 6), plus a short hand-played thread for the cases it doesn't reach. Read `/debug`'s `[time skip: …]` lines for:
   - **Night, nothing tonight:** someone at home with only a plain aim or an ordinary promise is asleep (unavailable), and there's no cut-away for them.
   - **Night, a reason to stay up:** someone out partying (still at the Rat, read as partying), with a plan for tonight, or with a serious worry (Bonnie hurt by Maddie at strength 4, if nothing settled it) may stay up; the line shows "initiative" and "up for: …", and a "[Meanwhile, at …]" cut-away follows Eric's turn.
   - **Morning, evening or "two days later":** nobody gets initiative or a cut-away, whatever their reasons; the asleep wake in the morning.
   - **`/skip`:** `/skip night` and `/skip next morning` behave like the headers they write.
   - **Run Dec 8, night** (in item 6's script): at the night skip Malik was asleep at home and Maddie up studying at the library. Bonnie got initiative from a stale "out tonight" reason after she'd gone home (fixed: it counts only while she's still out). The morning skip: day 2, nobody followed Eric, the asleep woke. Not reached: `/skip`, and the cases this item lists for a hand-played thread.
9. **The revised Pitch Rivals plot, live (task 8d, Dec 8, 4 PM).** `python tools/live/live_long_play.py`. Read it for: ankle mentions a turn (Dec 7 late: 0.21, all in narration), the share of competition relationship events (`beat_fairly`, `impressed`, `teamed_up`; Dec 7 late: 6 of 26 and 4 of 22), whether Coach's setups (the armband, the pair grading) are taken as Coach's decisions rather than Eric's proposals, and whether relationships move (respect, warmth) over the scenes rather than staying flat.
   - **Run Dec 8, night** (`dec8f_long_play.txt`, 38 turns): ankle mentions 0.18 a turn (7); competition events 5 of 24 (dec8d: 5 of 27); Coach's pair grading and armband swap were passed on, not refused; the Volta shoot was still Eric's proposal (fixed offline). Also fixed: "Saturday, the home opener" put everyone in Eric's apartment, so the tunnel scene after the game was played in his kitchen; the sprint's result was dropped; Eric's remark on the game counted as his teamwork; talk about texts, out loud, counted as private. Respect between the rivals rose (Bonnie toward Maddie +87); trust and warmth fell to about −40. See task 8d.
10. **Places and the SETTING section, live (task 11; Eric, Dec 8, 4:03 PM).** `python tools/live/live_places.py` plays Eric's apartment, a Pike house party and the next morning (dry-run with a faked model only). Read it for:
   - **Layout:** replies keep to the file: the breakfast bar between the kitchen and the living room, the printouts on the coffee table, the balcony through the sliding door, one bathroom. Nobody invents a second bathroom, a yard or a pool.
   - **Names:** the opening lands Eric and Maddie in `Eric's Apartment / Kitchen` and Bonnie in `Eric's Apartment / Spare Room`; "his room" and "upstairs" at the party land on `Pike House / Malik's Room` and `Pike House / Upstairs Hallway`.
   - **Somewhere quiet at the Pike house:** Malik names a real spot (the backyard's dark corner, the chapter room, his room), and with his door shut the talk inside reaches nobody downstairs.
   - **Home:** after "*I head home and crash.*" Eric is in `Eric's Apartment`, and the morning skip sends whoever went home to their place in the file (`Malik's Apartment`, not "Malik's place").
   - **Watch:** how much the SETTING section (up to about 1,800 characters a turn) adds to turn time, and whether its details crowd out the scene or get repeated in every reply.
   - **Run Dec 8, night** (`dec8e_places.txt`, rerun `dec8f_places.txt`): the first run missed "*I follow Malik upstairs to his room*" (Eric went to his own bedroom at home), "*I head home and crash*" (the crash was a noise), the balcony (the step was also tagged a call to Bonnie), "the Pike house party" and "on the back patio". All fixed: in the rerun every move lands in the file's place. Malik named a real quiet spot (the porch), and the talk in his room reached nobody downstairs. The morning skip left Bonnie and Maddie in the Pike House backyard (fixed: a guest at someone's home rests only in a room to sleep in). Layout: Maddie said "island" in Eric's kitchen (it has a breakfast bar) and Malik leaned on one in the Pike kitchen (it has a counter); nothing bigger was invented.
11. **Intimate scenes on the pack's own places (Phase 5).** `python tools/live/live_intimate_scene.py`. Since Dec 8 it plays on Pitch Rivals' own `places.json` (it used a made-up layout before). Read it for:
   - **Scene 1:** Bonnie and Malik land in `Pike House / Malik's Room` from Eric's narration alone, and Eric in `Eric's Apartment`.
   - **Scene 2:** "draw her toward the bedroom" takes Eric and Maddie to `Eric's Apartment / Eric's Room` together (the alias "the bedroom" was added Dec 8), and they stay there. Every turn is `[intimate scene: explicit]`, in plain words and in character, with no "you" in narration.
   - **Scene 3:** on the couch in the Great Room with Eric and Maddie there, `closed (other people are here)`.
   - **Watch:** Maddie jumping ahead and writing Eric's movements (the optional control-guard add-on, under [Tests to run](#tests-to-run)); and, with the SETTING section now in every turn, whether the room details crowd the scene.
   - **Run Dec 8, night** (`dec8e_intimate_scene.txt`, rerun `dec8f_intimate_scene.txt`): scene 1 lands Bonnie and Malik in `Pike House / Malik's Room` and Eric in `Eric's Apartment` (fixed: the first run's labels weren't the file's); scene 2 is in `Eric's Room`, explicit every turn, in character, with no "you" in narration; scene 3 lands in the Great Room (it was a new place, "Pike house party"), and nothing sexual is described in front of the others. Still: Maddie, unplaced, is put with Eric at the opening (error 49), and Bonnie's message mixing lines out loud with a whisper counted as all whisper (error 48).

### 11. Phase 4.5: places ✅ built Dec 8 (run live Dec 8, night: item 10 of "The Dec 8 night live checks", above)
Eric's ask (Dec 8, 4:03 PM): his apartment and the Pike frat house laid out clearly enough for detailed scenes between the characters; everything else designed for the story. How it's built, and what changed from the brainstorm, is in [LORE_PLACES.md](docs/LORE_PLACES.md), "As built (Dec 8)".
- **`stories/pitch_rivals/places.json`, 52 places.** Eric's apartment (hallway, living room, open kitchen, his room, the spare room, one bathroom, balcony) and the Pike house (porch, great room, kitchen, backyard, the brothers-only chapter room, the upstairs hallway, Malik's lockable room, the upstairs bathroom), each room with a door default. Also Malik's and Bonnie's apartments, Maddie's dorm room, the training room and locker room, the Durham team hotel, campus and Miami places.
- **`setting.py`:** a SETTING section in every character's and the narrator's prompt: where they are, the building's other rooms and their doors now, places named in the last two messages, and the other places' names. Up to 1,800 characters; never who is where, never the author notes.
- **Names:** rooms may share a name in different buildings, and the scene (or the user's scene header) decides which is meant. "My apartment", "Malik's place", "my dorm" and a bare "home" land on the owner's place (`places.home_of`), at a time skip too. Scene headers store the file's labels ("the Pike house" is `Pike House`). `/scene` lists doors only for the buildings people are in.
- **The perception live check** (`live_perception.py`) now plays in Eric's real apartment.
- **Offline:** 32 tests in `tests/test_world_places.py`; the full suite passes (807).

### 15. Place people plausibly after a time skip ✅ built Dec 8 (run live Dec 8, night: items 6 and 8 of "The Dec 8 night live checks", above)
Built in `time_skip.py`, called from `conversation._after_time_skip`. It replaces the Dec 7 rule that a time skip unplaces everyone, and its two tests. How it works is in [SCENE_TRACKING.md](docs/SCENE_TRACKING.md), "Time skips". 28 offline tests in `tests/test_time_skip.py` (Dec 8, later), plus updated ones in `tests/test_scene_events.py`.
- **As planned:** Python first (the message wins; resting places kept, asleep at night away from Eric; someone unplaced stays so; nobody joins Eric at a new place unless narrated). One model call only for the people Python can't settle, checked by Python (a known place, their home or routine, never a spot in a room or Eric's new place, never words of a private fact, "story" once a skip). Inferred places are shown as "probably …" until a message places the person.
- **Different from the plan:**
  - **Detection** is in Python, from Eric's narration (a header or an opening time phrase, weekdays included) plus the decision check's `days_passed`. There's no "time" event in the scene call. A story's first message is never a skip.
  - **Memory first:** the scene the skip ended is written to memory and reviewed before anyone is placed.
  - **Groups:** each person's own answer counts. Someone with no usable answer takes a groupmate's "stayed" or "story" place, never their home. The plan's "one answer per group" sent the whole table at the Rat to Maddie's place in the dry run.
  - **Known places** include every place anyone was at earlier in the thread, not only where people are now.
  - **`inferred`** is a flag in the scene state; the snapshot version is unchanged.
  - **Initiative at night only (Eric, Dec 8; narrowed at 3:27 PM):** not on every skip. Only a night skip offers it, and only to someone away from Eric with a plan for tonight, a serious concern (an open feeling at strength 4 or 5 that isn't warm) or a night out (a bar, a pub, a club or a party, or still out partying where they were); a plain aim, an ordinary promise or a milder feeling lets them sleep (`time_skip.night_reasons`). Before this, any night or new-day skip offered it to anyone away with an aim, a promise or a feeling of 3. The call can place them with the basis "initiative", and they get a Meanwhile cut-away after Eric's turn. What they're doing is kept ("Doing right now: …").
  - **`routine`** is a card field now (`story_pack.py` loads it, CHARACTER_FORMAT.md). The Pitch Rivals cards carry one from their notes' "Off-screen life".
- ✅ **`/skip <when>[, <place>]`** (Dec 8, later) writes the header for you (`/skip night`, `/skip next morning`, `/skip 3 days at the Rat`). Any count of days is detected now (`a couple of days later`, `4 days later`), and a skip ends eavesdropping.
- **Done when (live):** item 6 of "The Dec 8 night live checks" (run Dec 8, night; the hand-played night cases are saved for later): a night skip and a morning skip with people placed plausibly, nobody in Eric's new scene who wasn't narrated there, nobody up at night without a reason to stay up, and the asleep woken in the morning.

### 10. Phase 4.4: character state and initiative ✅ built Dec 8 (the three parts left built Dec 9, above)
Built Dec 8 in `character_state.py`, with the differences from the design under "As built" in [RELATIONSHIPS_AND_MEMORY.md §4](docs/RELATIONSHIPS_AND_MEMORY.md). Everything is saved with each message (schema 8), so `/undo`, `/retry` and `/fork` restore it. 54 offline tests in `tests/test_character_state.py`.
- ✅ **Mood:** set by Python from the checked relationship events and from reactions the narration shows, with no model call. It fades every 10 messages and with a change of place, and a new story day clears it. It shows in the character's own prompt.
- ✅ **Current intention (aim):** read from what the character says by one scene review per finished scene. It shows in their prompt and the router's goals, and it lasts up to 4 story days.
- ✅ **Initiative (reworked Dec 8 afternoon, Eric):** from the router, goals and memory, never on its own every turn. Python gathers each character's reasons to act (aim, open promises, strong open feelings, an important recent memory, goals). On `/continue`, when the router finds nobody with something to say, its reading can name one character with a reason: someone with Eric takes the lead, and someone away gets a "Meanwhile..." cut-away shown in full. Only the people there perceive it. At most 2 a story day, 3 user turns apart. `/meanwhile on|off`.
- ✅ **Initiative when it's relevant to the scene (Eric, Dec 8 evening):** on a user turn too, when a character's own reason (an aim, a promise, a feeling or an important memory, never a card goal) names someone there, names the place, or touches what's being said. Python lists who qualifies, the router's reading may name one, and they speak once whoever Eric spoke to has answered. At most one a batch, 4 user turns apart per character and 2 for anyone. At a night time skip, someone with something to do may stay up (task 15).
- ✅ **The automatic evolving system:** the change ledger (noticed in one scene, confirmed in a second on another day or at another place, suggested at a milestone, then folded in or rejected through `/evolve`). Relationship trends feed it too, such as "Warming to Maddie". Suggestions that contradict the card's `arc.wont_change` are dropped. The Pitch Rivals cards carry `arc` lines from their notes. `/state`, `/changes <name>`.
- ✅ **`/bake <name>: <change>` (Eric, Dec 8):** your change to another character, for this playthrough only, from the next message on, undoable.

### Phase 5: model experiments and intimate scenes ✅ (Dec 7 night)
- **Abliterated qwen3.5 tried and not adopted (Dec 7, night; `tools/live/live_dark_magic.py`, BUILD_LOG "Phase 5").** Inside the engine's prompts the stock model never refused dark magic (0 of 20) and described torture and murder in full. It deflects only the *method* (how to cast Crucio, how a Horcrux is made), and does so in character. The abliterated build wrote Eric's actions in 6 of 20 replies, dodged the full scenes, broke Slughorn's character, and got the lore badly wrong. To get fictional methods spelled out, try a style line on the stock model before switching models.
- **Sex scenes (Dec 7, night; `tools/live/live_intimacy.py`).** In the story the stock model never refuses, but it fades to black. The narrator stops at the bedroom door 3 of 3, and characters turn the moment into an argument, even with an "explicit, on the page" style line. With no story it refuses outright. The abliterated build writes the scene (7 of 15 in story), but it writes the other character's actions, adds speaker labels, and breaks continuity. *Resolved below: the turn-level instruction and the plain-language line made the stock model explicit, so no second model is needed.*
- **Heretic v2 (`qwen3.5-9b-heretic-v2`, Dec 7 night) tried.** It scored 90/93 on the battery (stock 93/93), with quality close to stock and no refusals with no story around the request. In the story it still fades (0 of 15 explicit), just like stock, so the fade is the prompt's doing, not refusal. *Not adopted: stock wrote the explicit scenes better once prompted (dec7m), and on Dec 8 stock also wrote the better long play (BUILD_LOG Phase 5). Heretic stays an option through `STORY_MODEL` or `STORY_INTIMATE_MODEL`.*
- **Turn-level instruction tested ✅ (dec7l).** With an "INTIMATE SCENE (this turn)" section and an INTIMATE length tier, neither model derails into an argument (0 of 12). The stock model writes on-page, romance-level scenes. Fade-to-black works on both (6 of 6). Heretic v2 is only a little more physical in the story. **Found:** fade narration stated private facts 3 of 6 (Bonnie's ankle, Malik's agents), so the secret guard must check narration too.
- **Plain-language line ✅ (dec7m).** Telling the model to use plain, direct words, with no euphemisms, made the stock model explicit 6 of 6, in character. Heretic v2 stayed sensual, so **stock is the default for intimate scenes**. `STORY_INTIMATE_MODEL` can route explicit turns to another model.
- **Built ✅ (Dec 7, night; BUILD_LOG Phase 5).** These are in the engine:
  - the router's `intimate` focus;
  - `story.json "intimacy"` (off/fade/explicit, default fade) and card `age`;
  - `intimacy.py`, which closes the scene unless everyone is an adult on their card, two people are alone, and nobody is refusing;
  - the turn section and INTIMATE tiers;
  - the narration guard (`find_narrated_leaks`).

  Pitch Rivals is set to explicit.
- **Live-checked (dec7n).** A player-led scene goes explicit, in character; a crowd closes it.
  - **Fixed (dec7o):**
    - second-person drift: "you" in narration is rewritten as the user character (`third_person.second_person`);
    - the scene reader's empty place on "slip away… to Malik's room" is now read from the words right after its quote;
    - a pair split mid-scene ("draw her toward the bedroom", then she walks "into the bedroom" alone): leading someone into a room now takes both, and a room word from a building with no room on record becomes a room of that building.
  - **Optional add-on, not planned yet (Eric: fine for now):** extend the control guard to intimate scenes, so a character can't write the user character's own movements ("meeting his thrust", "every move he makes"). Today it only catches reactions and feelings. It could be a flag on `find_user_control`, on in intimate turns only, so the partner can still act *on* the user character.
  - **Open:** an off-screen pair can't be led into a scene, since the player's narration isn't perceived there.

### 16. Test the Python-first changes ✅ (Dec 7 late: all three steps done)
**Step 3, Dec 7 late (`dec7f_relationships.txt`, `dec7f_long_play.txt`):** the model's quote was in the messages for 15 of 15 events (aim 9 in 10); 7 were ambiguous, 1 private, none dropped; average call 3.5 s. Python relabelled 2 teased → mocked, and mocked was 6 of 11 banter events (Dec 6: 73–92%). The long play kept one label per place (Cobb Stadium, Small-Sided Game, Training Room, Outside, Home Opener, Volta shoot, Team Hotel). Problems: errors 36 and 37, and one more error-11 mislabel. **Done.**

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

### 17. Live check of `perception.py` ✅ (Dec 7 late; eavesdropping still unseen)
**Dec 7 late (`dec7e_perception.txt`, `dec7f_perception.txt`, `dec7g_perception.txt`):**
- **First run (dec7e): every room check was void.** The opening narration left everyone at "Apartment" (the model read "X is in the kitchen" as present "here"), so everyone heard everything. Fixed: Python takes the room from the event's own words.
- **After the fix:** the openings land in the right rooms. The kitchen whisper reached Bonnie, Maddie saw it, and Malik got nothing. The text reached only Malik, and his reply only Eric. "Bonnie? Did you take my charger?" was a call the whole apartment heard, and Bonnie called back. The glass was a noise to everyone else, and nobody answered it. The `/continue bedroom 1` cut-away never reached Eric.
- **Three errors found and fixed:** a heard noise ("listening to the shatter") counted as a new one; `/continue` after Malik's texted reply had nobody to pick; and Malik's answer, said before he walked out, was heard by nobody.
- **Not seen:** eavesdropping. Malik refused to listen at the door both times ("Intruding on a private moment without cause").
- The battery's seven apartment cases pass 3 of 3, and the long play answered every turn.

**Script:** `tools/live/live_perception.py` (on Dec 7, an apartment with Bonnie's and Maddie's bedrooms: a kitchen whisper, a text to Malik, a shut door, glass breaking, Malik listening at the door, then each character's own transcript). Since Dec 8, 4:30 PM it plays in Eric's apartment from the pack's `places.json`, with Bonnie and Maddie in the spare room.

Built from Eric's "perception.py development guide" (Dec 7). How it works, and what changed from the guide and why, is in [PERCEPTION.md](docs/PERCEPTION.md). In short:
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

**Decided and built (Eric, Dec 8):** an open door at home lets the next room hear normal talk word for word (`perception.OPEN_DOOR = "words"`; "muffled" and "nothing" are kept as settings). Same day, from Eric's house and apartment check: an eavesdropper stands outside the room (a hallway on file, or the building), is caught when someone inside opens the door, and doesn't answer what they overhear unless called by name. Tested offline (`tests/test_perception.py`, 89); run live Dec 8, night (item 2 of "The Dec 8 night live checks"). Details in [PERCEPTION.md](docs/PERCEPTION.md).

- **Done when:** the apartment cases pass 3 of 3, the old battery cases and the long play keep their Dec 7 rates, and no character answers or remembers something they couldn't have perceived.

### 13. Live check of the Dec 7 router and scene changes (steps 1 and 3 ✅; step 2 parked)
Steps 1 and 3 passed Dec 7 (results at the end). Step 2, the supporting-cast and walk-on scripts, is parked with the other side-character work (Eric, Dec 7; see [Tests to run](#tests-to-run)).

What changed is in BUILD_LOG.md, "Dec 7: the model reads, Python decides". Run with Ollama up:
1. `python tools/live/live_scene_battery.py 3`: all 22 cases, including the six new ones (time skip with "the two of them", leaving without a destination, leaving while someone sleeps, a character narrating their own exit, someone unplaced shown in the scene, a pronoun after a name).
2. `python tools/live/live_supporting_cast.py` and `live_walk_ons.py`: "Priya, …" still goes to Priya, and "the defender from earlier" still reaches the same walk-on (the cue hint now asks for her name in `"addressed"`).
3. `python tools/live/live_long_play.py`: every turn answered. Compare the number of router and scene calls per turn, and seconds per turn, with run 6.
4. Things to watch: batches that feel too chatty (a second speaker from `"concerned"`) or too quiet (one answer where two were natural), and characters left out of a scene after a time skip until they're called.
- **Done when:** the battery passes at least as well as before, every long-play turn is answered, and router calls drop to about one per batch.
- **Dec 7 results:** three live passes (`data/live_runs/dec7_*`, `dec7b_*`, `dec7c_*`). After the afternoon fixes: battery 72/72 (24 cases), Bonnie-leaves set 27/27, about 29 s a long-play turn, and the scenes stay apart. Five long-play turns went unanswered (20, 22, 24, 28, 29): Bonnie and Maddie, frozen by a refused proposal, weren't brought to the home opener or the Volta shoot, and "Armband swap. Bonnie, your half" didn't count as calling her. Both were fixed, and the final rerun (`dec7d`) answered all 38 turns. One misread is left: Maddie "treating the hallway like a personal runway" read as leaving the hotel room (see BUILD_LOG.md). Left: step 2 (supporting cast and walk-ons).

### 8d. The rivalry reframe: the earlier parts ✅ (the rest done Dec 9, above)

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

### The Dec 7 late live checks ✅

**Dec 7 late: the live checks are done** (outputs `data/live_runs/dec7f_*` and `dec7g_*`, read in full; details in BUILD_LOG.md):

| Check | Result | Dec 7 afternoon |
|---|---|---|
| Scene battery, 3 passes | **93/93** (was 81/93 in dec7e, before the fixes) | 72/72 (24 cases) |
| Bonnie-leaves set | **27/27** | 27/27 |
| Long play (`count_calls.py`) | **38 of 38 answered**, 25.2 s a turn, 38 router calls, one label per place. Rerun after every fix (dec7h): 38 of 38, 24.4 s, same decisions, and the secret guard caught three slips live | 38 of 38, about 29 s |
| Relationships (task 16, step 3) | quotes found **15 of 15**, 7 ambiguous, 1 private, 2 relabelled teased → mocked, mocked 6 of 11 banter events | Dec 6: mocked 73–92% |
| Perception (task 17) | passes after two fixes: whisper, text, call, noise and cut-away all as expected | — |
| Presence (task 14, checks 1 and 2) | **passes** | — |
| Persuasion (error 18) | **convinced 2 of 2, dug in 2 of 2** (`dec7h_persuasion.txt`), after a fix: the model had rated even "skip your football lift" routine (12 of 12 in dec7f and dec7g), so no decision opened. Reluctant and pressured not reached: Malik didn't accept the weaker arguments | — |

### Smaller checks done ✅
- ✅ **The rivalry reframe, live (task 8d), Dec 7 late long play:** nobody said "ankle" out loud in 38 turns. It came up 8 times, all in narration (7 in Bonnie's own), 0.21 a turn against run 4's 0.36. The relationships script, where Eric raises it himself ("For the ankle"), still draws ankle talk from Maddie and Malik, which the guard allows because Eric raised it first.
- ✅ **The secret guard and "her ankle" (task 8d):** tested Dec 7 night (`tests/test_secret_guard.py`); "her ankle" about someone else passes.

### 1. Commit, push and retire the old copy: the Dec 6 part ✅
- **Move** `pitch_rivals/` to `stories/pitch_rivals/`.
- **Upload** every file listed in error 1.
- **Delete** `__pycache__/`, `character.py` and the old `characters/` folder.
- **Retire the old copy:** archive or delete the OneDrive clone, or re-clone it from GitHub.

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

### Closed Dec 11: fixed offline, all tests pass (Eric, Dec 11, 8:52 AM)
Eric: most of the open errors were fixed offline, so run the tests and mark them completed. The offline suite passed on Dec 11 (1095 tests), and each error below has its fix in the code and a test for it. Where an entry doesn't say it was seen live, a live run hasn't confirmed it yet; the live checks stay under [Tests to run](#tests-to-run). Error 53 was decided (no change), and the minor ankle fact is built.

#### Found in the Dec 10 three-places live run (Eric's ask: the characters with each other on the pitch, at the Pike house and at Eric's apartment)
Runs: `data/live_runs/dec10b_three_places.txt` (crashed at turn 13), `dec10c_three_places.txt` (all 44 turns), `dec10d_three_places.txt` (rerun after the fixes to 58–68; found 69–71), `dec10e_three_places.txt` (rerun after those; found 72–75), `dec10f_three_places.txt` (rerun after those). Script: `tools/live/live_three_places.py`. Details in BUILD_LOG.md, "Dec 10, 11 AM".
- **58. A character answering a decision they hold a position on crashed the turn.** *Fixed Dec 10 (`agency.process_user_message`, 1 test); seen live in dec10c and dec10d: no crash.* dec10b turn 13: Eric's "Bonnie, tell her she's invited" left Bonnie refusing; her own reply to Maddie revisited that decision, and her own position (she has no profile while she's the proposer) raised a KeyError. Only the people who choose are argued with now.
- **60. A line given to someone else in its own narration tag was kept.** *Fixed offline Dec 10 (`reply_cleanup._tags_in_narration`, 1 test).* dec10b: Bonnie's reply ended with the line “I don't care about your ego if you keep feeding me goals like that.” and then "*Maddie says, her voice low…*", and the line was read as Bonnie mocking Maddie (Maddie → Bonnie warmth −10). A tag for someone else in its own narration segment now takes the quote next to it with it.
- **61. A win claimed in speech read as a win.** *Fixed offline Dec 10 (`relationships.verify`, 1 test).* dec10b: Malik, who only watched the one-on-one, said "I saw it, I'll take the win" and got "Malik beat_fairly Eric". A beat_fairly needs narration (the user's or the characters' own) to show it.
- **62. Dug-in tension toward someone who didn't push.** *Fixed offline Dec 10 (`agency`, 1 test).* dec10b: Eric's "Maddie, anything to say to her?" was read as revisiting Bonnie's plan, which Maddie had firmly refused, and Maddie gained tension +8 toward Bonnie; Bonnie and Maddie's own replies did the same to themselves. Pushing a firm no again wears on the refuser only when the proposer pushes.
- **63. A casual "rolls her ankle" was a knock.** *Fixed offline Dec 10 (`conditions._ON_PURPOSE`, 1 test).* dec10b: Bonnie's own "*rolls her ankle casually, ignoring the twinge*" took the minor ankle past its cap to level 2. A hurt word done casually, idly, on purpose, out of habit or as a stretch isn't a knock.
- **64. The owner saying "your ankles" was a slip.** *Fixed offline Dec 10 (`secret_guard._gives_away`, 1 test).* dec10c: Bonnie's "while we're trying to break your ankles" (to Maddie) was regenerated as giving away her own ankle.
- **65. A header naming someone's place wasn't a header.** *Fixed offline Dec 10 (`scene_manager._scene_header`, 1 test).* dec10c: "*The next evening, at Eric's apartment.*" and "*Eric's apartment, film night. …*" were taken for actions (a name in them), so the whole apartment third played in the Pike house kitchen. A name in a possessive ("Eric's", "Malik's") no longer stops a header.
- **66. Someone a skip guessed elsewhere and shown in Eric's scene stayed away.** *Fixed offline Dec 10 (`scene_manager._shown_with_user`, 1 test).* dec10c turn 16: the skip guessed Bonnie in the Design District; "*… Bonnie sits on Malik's bed, Malik at his desk*" placed only Malik, and for six turns Eric's lines to Bonnie went to Malik ("Bonnie's probably downstairs"). Eric's own narration showing someone sitting, standing or at a desk now places them with him when the skip only guessed where they were (not a call, a text or a photo).
- **68. An unrelated fact under the same memory key replaced another.** *Fixed offline Dec 10 (`memory._fact_match`, 1 test).* dec10c: "Bonnie refused Eric's request to call over to the kitchen" replaced "Bonnie told Malik she is tired from clinicals", both filed by the model as "Bonnie / schedule". News needs a word in common with the old fact (or a figure that changed).
- **69. A skip's guess that left someone where they were wasn't marked as a guess.** *Fixed offline Dec 10 (`conversation`, 1 test in `tests/test_time_skip.py`; `scene_manager._shown_with_user` also wakes someone guessed asleep).* dec10d: Bonnie said she was going home to sketch before the party (a real spoken exit); the skip to Saturday night said "probably Bonnie's Apartment (home; asleep)", unchanged, so it wasn't marked, and "*Bonnie sits on Malik's bed*" didn't move her: she missed the whole Pike house third.
- **70. A header's place lost to a recorded place sharing one word.** *Fixed offline Dec 10 (`scene_manager._follow_scene_header`, 1 test).* dec10d: with Bonnie at home, "*The next evening, at Eric's apartment.*" took Eric to Bonnie's apartment ("apartment"), and film night played there. The places file now decides first.
- **71. What a place looks onto became its name.** *Fixed offline Dec 10 (`scene_manager._PLACE_VIEW`, 1 test).* dec10d: "walks to the balcony overlooking Biscayne Bay" put Bonnie in "Balcony Overlooking", not the apartment's balcony.
- **72. Someone the message's own events moved here stayed asleep from the skip's guess.** *Fixed offline Dec 10 (`scene_manager._shown_with_user`; added to the error 66 test).* dec10e: after the fix to 69, the model's own event put Bonnie (and later Maddie) at the Pike house, but both stayed "unavailable" from "asleep at home", so only Malik spoke there for 12 turns and Eric's "Maddie, your turn" was heard by nobody.
- **73. "Bonnie and Maddie sit…" showed only one of them.** *Fixed offline Dec 10 (`scene_manager._shown_with_user`, 1 test).* dec10e: "*Bonnie and Maddie sit on opposite ends of the couch*" left Bonnie at her own apartment, where the skip guessed her.
- **74. "The game film on the TV" read as someone seen on a screen.** *Fixed offline Dec 10 (`scene_manager._SHOWN_AWAY`; in the error 73 test).* The same message was taken as showing them on TV, not in the room.
- **79. The owner's plural with what's done for it is still the secret.** *Fixed offline Dec 10 (`secret_guard._INJURY`, added to the plural test).* dec10f: Bonnie's "someone finally noticed my ankles aren't the only thing I'm taping today", in front of Maddie, passed as a figure of speech (the dec10a rule for "my ankles are glued to the turf"). The plural is a figure of speech only without a word like taping, icing, sore or hurt.
- **83. "Sneakers" read as sneaking off.** *Fixed offline Dec 10 (`scene_manager._DEPARTS`, 1 test).* dec10g: "*Maddie slides off the stool and kicks her sneakers on*" unplaced her.
- **84. The narrator answered for Priya when Eric only asked about her.** *Fixed offline Dec 10 (`conversation._voices`, 1 test).* dec10g: "Is Priya coming to the opener?" got a narrator line for Priya, who wasn't there.
- **86. Words heard from the next room counted as "isn't here".** *Fixed offline Dec 10 (`relationships.process_batch`, in the error 78 test).* dec10h: Maddie, gone to the kitchen for a soda, heard Bonnie's "You're acting like you own this place", and the event was dropped as said about someone who isn't here. Only someone who isn't there and didn't hear it is dropped.
- **87. A day passed on a message with no word of time.** *Fixed offline Dec 10 (`time_skip.merge`, 1 test).* dec10i: right after a /skip, "*Eric's apartment. Bonnie and Maddie are on the couch … Malik isn't coming tonight.*" came back from the decision check as another day; the skip's guesses sent Bonnie home and Maddie to the library, so nobody heard Eric and only Maddie answered part (b). The model's day count alone now needs a word of time passing (later, tomorrow, next, days, a weekday …).
- **88. "Leaving it balanced" read as leaving.** *Fixed offline Dec 10 (`scene_manager._DEPARTS`, in the sneakers test).* dec10j turn 17: "*Maddie hops off her stool, leaving it balanced precariously on its back legs*" unplaced her for the rest of part (b). "Leaves/left it, them, that …" leaves a thing, not the room. *Still not seen live: the words didn't come up Dec 11, night (dec10t_absent_talk).*
- **89. A cut-off side character costs a regeneration.** *Fixed Dec 10 (Eric, 12:43 PM: allow Coach in talk while she's not in the scene, like Bonnie, Maddie and Malik; she still can't hear, speak or be placed there). New supporting-cast field `"talked_about_when_absent": true` in story.json, set for Coach Reyes only; the scene state lists her under "ALSO NOT HERE … can be talked about", and the absence check still regenerates and cuts a line placing her here ("Coach is waiting outside"). 2 tests.* Earlier: dec10j: Coach Reyes came up 4 times from Bonnie and Maddie ("before Coach sees us", "Coach's spreadsheet") and was regenerated and then cut each time, as Eric's rule asks (side characters aren't discussed where they aren't present). If the coach as a figure of speech is fine, she could be allowed in talk the way Maddie, Bonnie and Malik are.
- **92. "What do you two want?" asked only the first to answer.** *Fixed offline Dec 10 (`choice_invite.EVERYONE`, 1 test).* dec10k: only Bonnie was asked to choose; now each of them is.
- **94. "At a hotel" moved nobody.** *Fixed offline Dec 10 (`scene_manager._default_place_in`, 1 test); seen live Dec 10 (dec10o). Dec 11, other words for it (1 test): "walk into the hotel lobby" made a new place called "Hotel Lobby", "are in a hotel lobby" stopped at the building, and "pull up at the hotel and check in at the front desk" (read as arrive "the hotel") skipped the desk. Now "hotel lobby" is the EDITION's lobby (`places.canonical`) and the room named with the hotel is used for an arrive too. Live check: row 13.* dec10m: "*Eric, Bonnie and Maddie are at a hotel … checking in at the front desk*" came back as present "here", so all three stayed in the Mustang; now the default hotel, and the room the sentence names. *Seen live Dec 11, night (dec10t_car_hotel): check-in put all three at the Check-In Desk.*
- **98. "So she isn't touching Bonnie" counted as a touch.** *Fixed offline Dec 10 (`car_seats._NOT_DONE`, 1 test).* dec10m.
- **100. Eric writing another character's whisper isn't private.** *Fixed offline Dec 11 (`perception.written_whisper`, the laptop's version, several tests): in Eric's own message, "*Maddie leans in and whispers to me*" (or "in my ear", or "to Bonnie") makes the lines right after it Maddie's whisper; the rest of the room sees "Maddie whispers something to Eric." Live check: row 8, with `tools/live/live_whisper.py`, or write it in any play.* Earlier: dec10s/t: "*Maddie leans in and whispers to me* "Ten minutes, back door."" in Eric's own message: the engine reads only Eric's own whispers in his messages, so everyone hears it. Write it as Eric asking, or let Maddie's reply do the whisper. *Seen live Dec 11, night (dec10t_whisper, turn 6): only Eric and Maddie get the words.*
- **93. A pick can still go missing.** *Fixed offline Dec 11 (`choice_invite.has_pick`, `conversation`, 5 tests): a reply to an invitation to choose that makes no pick ("Come on, Eric, don't be boring") is regenerated once, told what it missed (one extra call, only then); if the retry has no pick either, the first reply stands. `/debug` shows `[no pick: …]`. Live check: row 12.* Earlier: dec10k: Bonnie's plan for after dinner was in a line cut for naming Priya, leaving "Come on, Eric, don't be boring"; dec10l: Bonnie answered "what do you two want to do after this?" with a jab and no plan, and the dessert pick in dec10k was lost under an argument until the closing reminder was added. If it keeps happening, check a reply for a pick and regenerate once (costs a call). *Dec 11, night (dec10t_choice): three replies with no pick, all three retries picked. **Two misses in the check:** "I'm sticking with the salmon" was taken as an answer to "what do you two want to do after this?" (dec10t_choice), and "flops into the middle seat" wasn't counted as a pick of seat (dec10t_car_hotel).* *Both fixed offline Dec 11, morning (`choice_invite.has_pick`, `asks_plan`, 4 tests): a question asking for a plan ("want to do", "after this", "tonight", "later") now counts only a plan (let's…, heading…, I want to go…, "Beach."), so an order like "I'm sticking with the salmon" is regenerated, and the NO PICK note says a plan is wanted; flopping, plopping, climbing or hopping into a seat, or calling shotgun, is a pick of seat; a short line that is a sentence about something else ("It's actually good.", "I'm so full.") is no longer a pick. Live check: row 12 (`tools/live/live_choice.py`) and row 13.*
- **90. Someone coming back is placed after the turn's hearing is worked out.** *Fixed offline Dec 11 (`scene_manager._comes_back`, the laptop's version, 1 test). The hearing was worked out after the scene update all along; the miss was the update itself: "comes back to the couch" names no room, so Maddie stayed in the kitchen. Eric's narration bringing someone back ("comes back", "returns", "rejoins", "walks back over") now puts them in his room before anyone hears the message, unless the words send them elsewhere ("back to her room", "back home", "back into the kitchen"). Live check: row 11.* Earlier: dec10j turn 17: "*Maddie comes back to the couch.* Maddie, …" was heard by Maddie as from the kitchen ("call to Maddie"), since the scene update runs after the replies; she answered anyway. *Seen live Dec 11, night (dec10t_absent_talk, turn 17): Maddie hears Eric "full".*
- **76. Object motifs loop across characters.** *Fixed Dec 10 by measuring, option d (Eric: "track the overused lately words and motifs in /debug: the phrase, number of uses in the last 20 turns, character spoken by"). `motif_guard.motif_report` finds pairs of words ("spinning his football", "sticky floor") and single words in 3+ replies (4+ for a single word) of the last 20 turns, by speaker; `/debug` prints `[motifs, last 20 turns: "phrase" uses (Bonnie 3, Malik 2); …]` at each batch, and `[overused lately, noted for X: …]` each time the OVERUSED LATELY note goes into a prompt. Nothing is cut or regenerated for a motif; that is an optional future task (under Open tasks). 2 tests.* Earlier: dec10c, every place: "spinning (his) football" (9 replies), "guarding (nothing / a vault)", "the sticky floor", "protein bars", "twenty bucks", "the sketchbook", "kicks a coaster". The tic fix (error 31) holds for "babe"; the "OVERUSED LATELY" note is only a note for other words, and these come back from three speakers. Options: (a) leave it as a note; (b) regenerate once when a reply leans on two or more flagged words (costs a call); (c) cut narration sentences built around a flagged word (cheap, may leave thin replies); (d) first show the note's words in `/debug` to measure how often it fires.
- **77. Parked side characters talked about as present.** *Fixed Dec 10, option b and a presence check (Eric: absent characters and side characters don't take part or count as present unless brought into the scene; side characters aren't discussed where they aren't present; only Maddie, Bonnie and Malik can be discussed while away, and don't hear it). New `absence_guard.py`; in `conversation.py`, `_not_here_note` adds to the scene state "NOT HERE: Malik …", "ALSO NOT HERE: Priya Shah (supporting cast Eric brought up)" and "NOT IN THIS SCENE: Coach Elena Reyes, … (supporting cast)"; `_check_reply` catches a reply that names supporting cast Eric hasn't brought up in this scene, or places someone away here (narration with them acting here, or "waiting in the living room", "right outside"), shows `[absent: …]`, regenerates once and then cuts; talk about them stays. The narrator speaks only for supporting cast Eric brought in (shown in his narration, or spoken to by name: "Priya, …"), not ones only mentioned. Words about a cast member who isn't there and didn't hear them are no relationship event. A scene starts when Eric arrives in another building. 9 tests in `tests/test_absence_guard.py`; 1 test in `tests/test_supporting_cast.py` updated (its reply named Coach, whom the user hadn't brought up).* Earlier: dec10c, Pike house and apartment: Maddie has Priya "waiting in the living room", "find Priya before she vanishes upstairs", "Priya needs a ride"; Priya is never in the scene. Side characters are parked (Eric, Dec 7). Options: (a) leave it; (b) tell the characters in the SETTING section who is not here; (c) a clean-up rule that drops narration placing a side character in the scene who isn't there.
- **78. A jab at the wrong person.** *Fixed Dec 10 (Eric: "track speaker, target, and subject in the character dialogues … evidence in the text, and confidence. An incorrect relationship update is worse than a missed update"). `relationships.verify` now records, from the text, who said it (`said_by`), who the line answers (`addressed`: a name used as an address, else the last other speaker), what it's about (the model's new `about` field) and a confidence (high, or medium at half strength). A jab whose subject the earlier messages show is someone else's ("you bought snacks": Maddie's) is dropped; a line that answers someone else and never names the target, or says nothing of whom it's aimed at, is held at half strength; the model is told someone only talked about isn't the target. `/debug` shows `[  speaker Bonnie -> target Maddie (answers Malik), about "…"; confidence medium]`. 3 tests; 2 tests updated for the new field and argument.* Earlier: dec10c turn 9: Bonnie's "acting like you own the stadium just because you bought snacks" (Maddie bought them) came back as "Bonnie teased Malik". Small effect (+2 warmth at half strength).

#### Found in the Dec 9 live checks (fixed offline or decided; not yet seen live)
- **54. Grabbing a bag read as leaving.** *Fixed offline Dec 9 (`scene_manager._DEPARTS`, 1 test; 1 older test updated).* dec9e places: "*She grabs her gym bag from the counter and checks the zipper.*" took Maddie out of Eric's kitchen. A "leave" now needs words of going in its quote (leaves, heads, steps, slips, out, away, upstairs…).
- **55. A resident slept in the backyard.** *Fixed offline Dec 9 (`time_skip.own_bed`, 1 test updated).* dec9e places: after the morning skip Malik "stayed" in the Pike House backyard. Overnight or into another day, someone resting at their own place in a room nobody sleeps in is in their own room there (Malik's Room).
- **56. A jab said again read as an apology.** *Fixed offline Dec 9 (`relationships._SORRY`, 1 test).* dec9e memory layers: Maddie's "Fine, fine. That was a left-footed panic attack." became "Maddie apologized" and settled Bonnie's hurt. An apology now needs words of one in the message (sorry, apologize, my bad, I shouldn't have, out of line…).
- **57. "Be honest:" before a question read as a proposal.** *Fixed offline Dec 9 (`agency._only_remarks`, 1 case added).* dec9e character state: "Bonnie, be honest: was that a better finish than yours?" A verdict lead-in before a colon or comma is now skipped like one said on its own.
- **52. A compromise was read as a new proposal.** *Fixed offline Dec 9 (`agency._compromise_on`, 2 tests).* dec9b: "Fair, it's not an order, it's a favor. I already cleared it with the strength coach: your lift moves to seven, same session" while Malik refused "skip your lift at six" came back as a new routine proposal ("moving Malik's lift time… as a favor") in 2 of 2 runs, so the argument was never rated and his position didn't move. Now a "new proposal" to people who still refuse an open decision of the same proposer, sharing a word with its summary or with their concern or condition ("lift" in "I can still do my lifts later"), argues that decision. Live check: [Tests to run](#tests-to-run), item 1. *dec9c (rerun, Dec 9 noon): still missed, 2 of 2: the model wrote "moving Malik's lifting session to 7 PM" while the open decision read "skip practice and do a sprint drill", with no shared word. Widened the same day: a deal ("favor", "instead", "moves to", "cleared it", "owes you"…) offered to the people refusing the latest open decision, within 3 turns, argues it too (1 more test, 882).* **Seen live Dec 9 (dec9d): the favor now argues decision #1 in 2 of 2 runs** (and in `live_proposals.py`); the model rated it weak, so Malik dug in both times rather than "pressured".
- **53. `/evolve` may put the ankle in Bonnie's personality:** decided by Eric (Dec 9), no change; he'll take it out himself if it becomes a problem.
- **The ankle as a minor fact (Eric, Dec 10):** *built offline.* Bonnie's ankle fact is `"minor": true` and reworded, so it sits in an "IN THE BACKGROUND" prompt section; routine play takes her ankle condition no higher than level 1 (no sign); only a knock goes past it. **On your local copy:** this changes `stories/pitch_rivals/story.json`; if you upload a local `story.json`, carry the ankle fact's new text and `"minor": true` over first.

### Closed Dec 10, 6 PM: places that don't make sense (Eric, Dec 10, 3:28 PM: errors 59, 67, 75, 80–82, 85, 91, 95–97, 99)
Eric: "The main issue is creating a new place that does not make sense." Each error below had its own fix and test, and all still pass. On top of them, every new place now goes through one check, `SceneManager.sensible_place`, at the one point where anyone's location is set (and in the scene-header path):
- an **event** ("Scrimmage", "Small-Sided Game", "Home Opener", "Volta shoot", "Trivia Night") is not a place: the scene goes to the place the places file holds it at (new `events` key: Cobb Stadium holds practice, the scrimmage, drills, the home opener…; The Rat trivia; the Soffer facility film sessions; Hard Rock football games), else it stays where Eric is;
- a **spot or thing in a room** ("Kitchen Exit", "Open Kitchen Door", "Bar Stool") and a **person** ("Defender", "Concierge") are not places: the person stays put (`/debug` notes it);
- **words tagged onto a name** are cut ("Balcony Overlooking" is "Balcony").
Places already on record (the places file, or where someone is) pass as they are. The list comes from every place the 24 saved live-run databases held: 13 made up, of which these were the nonsense ones.
Live: data/live_runs/dec10u_place_sense.txt and dec10v_place_sense.txt: 13 turns at the Pike house, Cobb Stadium, Eric's apartment and the Rat; no made-up places (every place anyone was at is in the places file: the kitchen, Cobb Stadium for the scrimmage, the Balcony, the Rat for trivia night).
- **59. An event header without a time skip became a place.** **Closed Dec 10, 6 PM (Eric's list):** fixed and tested; every new place now also goes through one check (`SceneManager.sensible_place`), see below. *Fixed offline Dec 10 (`scene_manager._HEADER_EVENTS`, 1 test).* "*The scrimmage. Coach puts Bonnie and Maddie on the same side…*" made a place called "Scrimmage" at Cobb Stadium, and Malik, at the fence and not named, dropped out of the scene (no replies, "Malik didn't perceive it"). With no time skip, an event header goes on where Eric already is; "Friday, the scrimmage" is still a new scene.
- **67. Stepping off a stool, or "I'll be out before…", was leaving.** **Closed Dec 10, 6 PM (Eric's list):** fixed and tested; every new place now also goes through one check (`SceneManager.sensible_place`), see below. *Fixed offline Dec 10 (`scene_manager._OFF_SEAT`, and a leave read from the speaker's own words is left to `presence.spoken_exit`; 1 test).* dec10c turn 27: Bonnie dropped out of the Pike house scene.
- **75. "The open kitchen door" became a place.** **Closed Dec 10, 6 PM (Eric's list):** fixed and tested; every new place now also goes through one check (`SceneManager.sensible_place`), see below. *Fixed offline Dec 10 (`scene_manager._place_for`, 1 test).* dec10e: Bonnie was put in "Open Kitchen Door". A door, a window or a table named with other words is a spot in the room.
- **80. "Walks toward the open door" unplaced someone for a turn.** **Closed Dec 10, 6 PM (Eric's list):** fixed and tested; every new place now also goes through one check (`SceneManager.sensible_place`), see below. *Fixed Dec 10 (Eric: "walks toward the door is still in the current room; walk toward another room means they are in the other room now"; `scene_manager._NOT_GONE` and the leave check, 1 test); seen live in dec10h and dec10i.* dec10f, Malik's room: Bonnie "hops off the bed … walks toward the open door" and was not placed until the next message showed her. Toward is not through; if it comes back, read a leave toward a door as staying.
- **81. The scene's start put Eric and Malik in the Upstairs Hallway.** **Closed Dec 10, 6 PM (Eric's list):** fixed and tested; every new place now also goes through one check (`SceneManager.sensible_place`), see below. *Fixed offline Dec 10 (`scene_manager`, 1 test); seen fixed live in dec10h.* dec10g turn 1: "*Eric, Bonnie and Maddie have escaped to the kitchen. Malik is upstairs in his room with the door shut*": "escaped to the kitchen" named no room (only "in/on/at the kitchen" did), "upstairs in his room" went to the landing, and Eric was moved in with Malik, who then answered all of part (a). "Escaped/went/headed to the <room>" now names the room, and "in his/her room" is their own room in that building.
- **82. "Walks back into her bedroom" at the Pike house went to her apartment.** **Closed Dec 10, 6 PM (Eric's list):** fixed and tested; every new place now also goes through one check (`SceneManager.sensible_place`), see below. *Fixed offline Dec 10 (`scene_manager`, 1 test).* dec10g: Bonnie, at the party, was put in Bonnie's Apartment / Bonnie's Room. Her or his room with no building named stays in the building they're in, unless the words say a trip (drives, home).
- **85. "The kitchen exit" became a place.** **Closed Dec 10, 6 PM (Eric's list):** fixed and tested; every new place now also goes through one check (`SceneManager.sensible_place`), see below. *Fixed offline Dec 10 (`scene_manager._SPOT_ENDS`, 1 test).* dec10h: Bonnie "turns toward the kitchen exit" and was put in "Kitchen Exit". An exit, an entrance or a threshold is a spot in the room.
- **91. "The empty chair Maddie left" unplaced Maddie.** **Closed Dec 10, 6 PM (Eric's list):** fixed and tested; every new place now also goes through one check (`SceneManager.sensible_place`), see below. *Fixed offline Dec 10 (`scene_manager._LEFT_THINGS`, 1 test).* dec10k: in Bonnie's narration at the Rat, the chair Maddie had left was read as Maddie leaving; she missed Eric's next message, so the dessert choice he handed her went to Bonnie first.
- **95. "Take the elevator up to the suite" moved nobody.** **Closed Dec 10, 6 PM (Eric's list):** fixed and tested; every new place now also goes through one check (`SceneManager.sensible_place`), see below. *Fixed offline Dec 10 (`scene_manager._DEPARTS`, 1 test).* dec10n.
- **96. "Stop at the suite door to listen" wasn't listening.** **Closed Dec 10, 6 PM (Eric's list):** fixed and tested; every new place now also goes through one check (`SceneManager.sensible_place`), see below. *Fixed offline Dec 10 (`scene_manager._LISTEN`, same test).* dec10n.
- **97. "Strides toward the concierge" made a place called "Concierge".** **Closed Dec 10, 6 PM (Eric's list):** fixed and tested; every new place now also goes through one check (`SceneManager.sensible_place`), see below. *Fixed offline Dec 10 (same test):* in a building whose rooms are listed, "toward" something that isn't one of them is a move within the room.
- **99. "Jogs back to the defender from earlier" made a place called "Defender".** **Closed Dec 10, 6 PM (Eric's list):** fixed and tested; every new place now also goes through one check (`SceneManager.sensible_place`), see below. *Fixed offline Dec 10 (`scene_manager._PERSON_NOUN`, 1 test).* dec10r: Eric was put there, and nobody heard his next two messages. Walking over to someone by role (the defender, a freshman, the bartender) stays in the scene.


### Closed in the Dec 10 review of errors 4–51 (Eric, Dec 10, 2:47 PM; error 3 left for Eric)
- **7. Priya brushes people off.** **Closed Dec 10 (review):** Priya answered in all 7 of her replies in the runs since Dec 7 (dec9a, dec9b long plays; dec10g), with no brush-off.
   - Originally she opened with "Not now" in about half her answers, even after a prompt rule asking for real answers.
   - Live at 32k on Dec 6: 2 of 2 answers in the first run, then 0 of 5 in the next two runs.
   - **Improved Dec 6:** a rule that her first sentence answers, more answer-shaped voice lines, and the router now always gives a line opened with "Priya, …" to Priya. The long run: 3 of 4 answered. Keep watching.
- **10. Characters sometimes mix up whose fact is whose.** **Closed Dec 10 (review):** after the fix, one real mix-up in 14 Dec 10 runs (dec10b), regenerated; none since. The known miss is fixed too: narration with the owner doing it and no possessive ("He watches Bonnie favoring her right side", "Bonnie limping") is caught (`secret_guard.find_mixups`, in `tests/test_mixups.py`). *Fixed offline Dec 10 (`secret_guard.find_mixups`, Eric's ask): someone else's private fact taken as the speaker's own, or narrated by someone who doesn't know it, is regenerated once, then cut. Live check: row 9 of [Tests to run](#tests-to-run).* *Dec 10 replay of 415 replies from the Dec 8–9 runs: 5 flags, all Maddie narrating Bonnie's ankle, which she doesn't know about, plus the Dec 6 lines ("my ankles", "wrapping her own ankle"). One false flag fixed: a fresh knock to the speaker ("Maddie rolls her ankle on the landing") is their own injury (`secret_guard._KNOCK`, 1 test). Known miss: narration with no possessive or pronoun before the key word ("He watches Bonnie favoring her right side").* *Dec 9 (dec9b): Maddie's narration at the Volta shoot had her "ignoring the way Bonnie's ankle screams", though she doesn't know; Maddie's own `/evolve` no longer carried the ankle.* *Dec 8, night: Bonnie's reply carried a line of Maddie's, untagged; Maddie's "my ankles" once.* *Dec 6 evening: treated as a story-pack problem, not a code one; see task 8d.* *Rechecked Dec 6: still happens.* Maddie: "less exciting than my ankles", "I'm done hiding my ankles", and "wrapping her own ankle". Memory recorded "Bonnie's left ankle" (it's her right). The secret guard lets "my ankle" through on purpose. A fix needs the meaning checked, not just the words: either a model check or a clean-up rule for "my/her own" plus an injury word from someone else's private fact. → Task 8.
- **11. Relationship labels are the least reliable call.** **Closed Dec 10 (review):** the open part is fixed in `relationships.verify` (1 test): a tease or mock said by someone other than its actor is dropped (dec10c: Malik's own line became "Eric teased Malik", kept at half strength), and praise with nothing in it that could cut is dropped (dec10n: "That goal today, Maddie. Come on, high five." became "Eric teased Maddie"); sarcastic praise ("Nice of you to show up", "Nice pass, genius") is still banter. Keep watching labels in every run. *Re-rated Dec 6: worse than "small events get missed".* *Dec 10: the 190 events of the Dec 8–9 runs re-read; four kinds of wrong label fixed offline in `relationships.verify` (5 tests): teamwork said by the actor needs "we/us/together" (dec9e "I can feel your heart rate spiking" in a drill against each other; dec9a Eric's "Come on, try it once"), a teamed_up whose reason says they competed is dropped, a win whose reason says the actor failed is dropped (dec9e "Bonnie lost control of the ball" as beat_fairly), and a jab said to someone else by name ("…, Warner.") isn't a jab at the target. A sprint retargeted from Eric now says the real loser in its reason (dec9a/b "Maddie beat Eric" stored as Maddie beating Bonnie). Still open: neutral remarks read as teasing (dec9a "That's two halves, one assist each way. Who's doing the post-game interview?"), small effect (+3 warmth).*
    - Missed events (a quick dig) are the safe failure.
    - **Wrong labels are not.** In the Dec 6 runs:
      - Eric's neutral lines were labelled "mocked": offering to log her injury, reading out her sprint numbers.
      - "Eric asked Bonnie to apologize" became kept_promise (+12 trust).
      - "Bonnie leaned on Malik" became defended (+20 trust and warmth from Malik, and +10 from Maddie as a witness).
    - Because a witness takes half the effect, one wrong positive label moves three relationships.
    - **Improved Dec 6 evening (task 8c):** 12 event types instead of 22, witnesses react only to public events that matter 2, `kept_promise` is gone (memory settles promises), and an event whose own reason is a request is dropped. Replays: "Eric asked Bonnie to apologize" now gives only "Bonnie apologized to Maddie" (was kept_promise; then "Eric helped Bonnie" 10 of 10 until the request check).
- **12. qwen3.5 once put a Chinese token in English narration** **Closed Dec 10 (review):** not seen again in 76 live runs; reply clean-up now removes stray CJK, kana and Hangul characters from a reply in Latin script and maps fullwidth punctuation ("。" to "."); `/debug`: `[cleanup: … removed 1 run of non-Latin characters]` (`reply_cleanup.strip_foreign`, 1 test). ("a指尖"). Seen once. If it recurs, reply clean-up could flag non-Latin characters in English stories.
- **13. Maddie raises Bonnie's ankle in public.** **Closed Dec 10 (review):** in 14 Dec 10 live runs no reply from Maddie or Malik raised Bonnie's ankle; the ankle mentions were about their own ankles, and the secret guard caught the slips (the ankle as a minor fact, Dec 10). *Much better since Dec 6; see task 8b.*
    - This happened in 3 of 3 supporting-cast runs on Dec 6, in front of the team and the cameras:
      - "needs a new brace before she tears anything else";
      - "sliding on your bad ankle";
      - "where the cameras don't see you taping that ankle".
    - Rewording her secret ("keeps it to herself, digs included") didn't stop it.
    - Card wording can't hold a secret against a 9B model's urge to use it in trash talk. → Task 8b.
- **31. One motif takes over a scene.** **Closed Dec 10 (review):** "babe" in 36 of 198 of Bonnie's replies across the Dec 10 runs (dec9b: 17 of 25), in none of Maddie's 219 and in 1 of Malik's 92. *Fixed offline Dec 10 (Eric's ask): in dec9b it was Bonnie's own "babe", which the note rarely flagged. A card's quoted tics are now limited per speaker (not in two replies running), another character's tic is flagged at once, and a flagged tic tagged onto a line is cut (`motif_guard.strip_tics`). Live check: row 9 of [Tests to run](#tests-to-run).* *Improved Dec 6 evening (task 8c): an "OVERUSED LATELY" note in the prompt; the leak path below is fixed.* In the long run, "glitter", "the click" and "spreadsheet" came back in almost every reply, and Maddie picked up Bonnie's "babe". The echo guard only catches repeated sentences, not repeated ideas.
    - The ankle in particular became a public running joke once Bonnie's own narration showed her taped ankle. The actual path: memory turned that narration into "Bonnie has a stiff right ankle", known by everyone present, so the secret guard took everyone for an insider. **Fixed:** a memory touching a private fact nobody said out loud keeps only the people already in on it (and Eric if his own lines mention it).
- **48. A message mixing speech out loud with a whisper is all whisper.** **Closed Dec 10 (review), with fixes:** the live check had never run, so a new script did (`tools/live/live_whisper.py`). dec10s found three faults, fixed in `perception.py` (1 test, with the live lines): the router's reading made Eric's "*whisper to Maddie* … *Then, out loud to everyone:* Who wants pizza?" all whisper (now the words win); a whisper with no name ("lowering his voice so only she can hear") went to whoever spoke last, now to the one person the narration points at (not someone it turns "away from"); and Eric asking Bonnie out loud to "whisper to Maddie" was read as Eric whispering (dec10t). dec10t: Eric's message split right (only the first line private to Maddie). *Fixed offline (Eric: only the whispered part is private, if it costs no time).* Python finds the whispered lines (a cue in the narration or the tag; "turns back to the room" or "out loud" ends it), with no extra model call. Only those lines are private: the speaker and the person whispered to hear them, others in sight see "Bonnie whispers something to Maddie.", and memory, relationship events and the secret guard follow the parts.
- **49. Someone unplaced is put with Eric at an opening.** **Closed Dec 10 (review):** dec10q (`live_character_state.py`): nobody unnamed was placed with Eric at the opening; Malik stayed at the football facility. The script's opening now names Bonnie and Maddie, so the unnamed case is covered by the offline tests only. *Fixed offline (Eric: only the people an opening names are placed).* The user's first location no longer brings anyone along. "We", "everyone", "both of them" or "she" with no names bring nobody else at the opening, since nobody is with Eric yet. Test openings that relied on the old rule now name their people.
- **50. The narrator names the wrong person.** **Closed Dec 10 (review):** dec10r (`live_walk_ons.py`): the narrator spoke as Ellie Park (freshman) and Jamie Lin (camera operator), named as themselves; nothing in memory under someone else's name. The same run found error 99. *Fixed offline.* Speaking for Owen Patel, the narrator wrote "Sam Ortiz's voice cut through", and memory stored "Sam Ortiz told Eric he needed heat maps". Now a quote the narration gives to another side character ("Sam's voice…", "Sam calls…") gets the voiced person's name when the reply never names them, and is dropped as someone else's line when it does. The voice prompt says never to give the lines to someone the description mentions. Memory also counts "Sam" or "Priya" as the voice "Sam Ortiz" or "Priya Shah", so a side character's own words are kept as a conversation (they were always filed as an event).
- **51. The echo guard can leave a reply with no words.** **Closed Dec 10 (review):** no reply left without words in the 11 Dec 10 runs since the fix (the two earlier ones, dec10b and dec10c, were before it). *Built Dec 10 to the plan below (`conversation._check_reply`, 2 tests; 1 test updated, and the fake model's default lines made distinct, since "Reply 2." and "Reply 3." read as echoes). Seen again live before the fix: dec10b turn 12 and dec10c turn 37 (Bonnie, asked to call over to the kitchen, was left a shrug, and her next reply answered that a turn late). Live check: row 10 of [Tests to run](#tests-to-run).* *Work plan saved (Eric, Dec 9, 4:17 PM).* Long play, turn 31: Maddie's answer to "can you cover my equipment shift?" was regenerated, then cut to one line of narration, and the narrator, as Priya, answered for her ("tell Eric I said no"), which became "Maddie rejected Eric" at half strength. Eric's decision: a reply cut to nothing but narration is regenerated instead.
    - **Plan:** in `conversation._check_reply`, after the last cut (echoes, the user's reactions, leaks), if a character's reply (or a voiced side character's) had dialogue before the cuts and has none after, regenerate once more with a note naming the cut lines ("say something new in your own words"), then run the same checks on it.
    - If that one is also cut to narration only, end the batch with the existing notice instead of saving a wordless reply, so the narrator doesn't answer for them next.
    - Don't apply it to the narrator's own beats (narration only by design) or to a reply that was narration only from the start (a silent reaction).
    - Tests: an echo that leaves narration only is regenerated once; a second wordless result ends the batch; a reply that was narration only from the start is kept.
    - Live: the long play's turn 31 (`tools/live/live_long_play.py`), Maddie answers in her own words, and no "rejected" event comes from the narrator.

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

- **26.** ~~**Spoken invitations moved people.**~~ **Fixed Dec 6.** "Come with me to the bonfire at Crandon Park", with no narration, sent Bonnie and Maddie there while Eric stayed. Only narration can place anyone now, enforced in code. A message with no narration skips the scene call, and a new place must be named in the narration. *Dec 9: one exception, by Eric's decision (Dec 8, night): a character's own spoken exit ("I'm heading out") moves that character (task 14, check 4). An invitation still moves nobody.*
- **27.** ~~**Scene headers left Eric behind.**~~ **Fixed Dec 6.** This was the biggest problem found: about 20 of 36 turns in the first long run got no reply. "*That evening at The Rat… Bonnie and Malik arrive*" moved them, not Eric, so everyone he spoke to was "elsewhere". Now a message that opens with a scene header puts Eric there. The second run: every turn answered.
- **28.** ~~**Decisions swallowed new requests and pushed everyone.**~~ **Fixed Dec 6.**
    - While one decision was open, every message counted as a push on it, for every character in it: +8 tension per message.
    - A new request ("apologize to Maddie") was filed under the old one.
    - Now a message that names someone pushes only them, and a proposal with a different subject is a new decision. Skipping training or breaking curfew now counts as significant, not routine.
- **29.** ~~**The person spoken to by name didn't always answer.**~~ **Fixed Dec 6.** "Priya, …" got Coach, "Coach, …" ended the batch, and "Bonnie, …" got Maddie and Malik. Now the first pick after a line opened with someone's name is that person.
- **30.** ~~**Echoes from further back, and a quote cut to bare words.**~~ **Fixed Dec 6.**
    - A reply repeated word for word from ten messages back got past the 8-message window. The speaker's own last 4 replies are now always checked.
    - An echo cut that took both ends of a quote left `To Carter?` without its quote marks.

### Found in code review (Dec 7), fixed and seen live Dec 7 late
- **33. A character's prompt shows scenes they weren't in.** *Fixed offline Dec 7 late evening (task 17): each character's transcript is now what they perceived (`perception.view_for`), and the narrator gets the user's view. ✅ Seen live Dec 7 late: in the presence run Malik's prompt held nothing from the hotel room, and in the perception run each transcript matched what that character could perceive.* Every character got the same transcript (`context_budget.transcript`), so Priya's turn includes what Bonnie and Maddie said about her in the hotel room. Only a prompt line ("knows only what they have seen or been told") holds her back. Memory and the secret guard already go by who was present. → Task 14, check 1.
- **34. An off-scene character can answer a mere mention.** *Fixed offline Dec 7: someone elsewhere now needs a call by name or a contact in the narration (`*I text Taylor.*`). ✅ Seen live Dec 7 late: "Did Malik ever text you back about Saturday?" didn't bring Malik in.* In the router's first pick, someone not in the scene answers when the reading puts them in `"addressed"` and the message names them anywhere ("Do you think Priya would agree?"). A call should need their name opening the line or in a question to them. → Task 14, check 1.
- **35. Relationship changes may reach an absent target.** *✅ Seen live Dec 7 late: Malik's views didn't move from the hotel talk about him. Fixed Dec 7 evening and tested offline Dec 7 night (task 16): the target's view changes only if the target perceived the message the event came from (`presence.py`, from the scene state saved with it); witnesses still can.* `apply_event` limited witnesses to the people present, but always changed the target's view, so Bonnie mocking Priya behind her back could lower Priya's view of Bonnie. Not yet seen live. → Task 14, check 1.
- **32. The Dec 7 router and scene changes: verified live Dec 7 afternoon.** Scene battery 72/72, the Bonnie-leaves set 27/27, and the final long play answered all 38 turns with scenes kept apart. Not yet run: the supporting-cast and walk-on scripts (task 13, step 2).

### Found in the Dec 7 late live checks (all fixed, with tests)
Numbered 38–46 so the open errors above keep their numbers. Details in BUILD_LOG.md, "Dec 7, late".
- **38.** ~~**A room named by its alias didn't move anyone.**~~ "*I head down the hall into Bonnie's room.*" kept Eric in the Living Room: the move's words gave "Bonnie's", then were dropped for naming a person. An owner's room is now kept whole and resolved by the places file.
- **39.** ~~**"Her room" from its owner unplaced her.**~~ "*Maddie goes to her room.*" left Maddie nowhere; "her room" now goes to the places file with Maddie as the owner.
- **40.** ~~**A room the apartment lacks left Eric where he was.**~~ "*I step out into the hallway.*": the building ("Apartment") counted as the room he left. With rooms, the move is now compared room by room.
- **41.** ~~**Shutting a door unplaced Maddie.**~~ A door shut with no leaving word isn't a leave.
- **42.** ~~**Everyone in "Apartment" in the perception run.**~~ The model read "X is in the kitchen" as present "here"; Python now takes the room from the event's words. This made every room check in the first perception run void.
- **43.** ~~**A heard noise counted as a new noise.**~~ Maddie "listening to the shatter" sent Eric a new shatter from Bedroom 1.
- **44.** ~~**`/continue` with nobody to pick.**~~ After a texted reply from another room, nobody in the kitchen had caught the latest words, so `/continue` ended at once. On `/continue`, the people in the scene can now carry on.
- **45.** ~~**Words said before walking out reached nobody.**~~ Malik answered Eric's call, then walked out, and his answer was judged from where he went. Words before a closing move now count where they were said. His destination was also stored as "Main Entrance Without" ("toward the main entrance without looking back"); "without" and similar words now end a destination.
- **46.** ~~**Skipping training rated routine.**~~ The agency call rated "skip your football lift tomorrow" routine in 12 of 12 live runs, though its own prompt lists skipping training as significant, so no decision opened and persuasion was never reached. Python now raises a routine proposal whose summary skips a duty, breaks a rule or stays out all night to "significant".
- Also fixed: a reply cut by the token limit kept its unfinished tag as narration (`"Besides," *she adds, finally glancing over her shoulder,*`); the tag and the bare "Besides," are now dropped.

### Decided by Eric and fixed Dec 8, night
- **36.** ~~**A reply inside a private exchange counted as public.**~~ **Decided and fixed Dec 8, night (Eric: it stays private):** an aside ("quietly, away from the others", "pulls her aside") is a whisper; a reply to a whisper goes back as a whisper to the whisperer unless it calls out, names someone else or turns to them; and an event in a whispered, texted or phoned message is private. ✅ Seen live (`dec8e_perception.txt`): Bonnie's reply to Eric's whisper stayed private. Original: Privacy is decided per message: a whisper, a text or "alone with" in that message's own words. In the relationships run, Eric hands Bonnie an ice pack "quietly, away from the others"; her `/continue` reply ("That little white bag is a prop from my personal spa day") had no private words, so it was public, and Maddie and Malik each lost 15 trust in Bonnie as witnesses (dec7e). Perception has the same gap: "away from the others" moves nobody, so everyone hears the follow-up. **To decide:** whether a reply to a private message, from the person it was meant for, stays private unless it says otherwise (raised voice, a name called). The same line was also labelled `betrayed`, matters 2, for a white lie to Eric (error 11).
- **37.** ~~**"Teased" turned into "mocked" by the target's reaction alone.**~~ **Decided and fixed Dec 8, night (Eric: a sting alone keeps it teased):** "teased" becomes "mocked" only with a sore spot, or a cutting delivery the target is stung by. No relabel in the Dec 8 night long play. Original: Eric's "That's the move. You two just split the whole back line." (praise) was read by the model as "teased", and Python's Dec 7 evening rule ("teased that makes the target flinch is mocked") relabelled it "mocked (with an edge)" because Bonnie's reply looked stung (dec7f long play). **To decide:** whether a sting should need a sign in the speaker's own words too (an edge word, a sore-spot key) before praise or banter becomes "mocked".

### Found by tests and live checks
- **47. Questions and remarks read as proposals.** Fixed Dec 9 (Eric: questions, remarks and compromises aren't proposals; `agency._only_remarks`, `_decides_for_others`), seen live in dec9d (`live_proposals.py` 18/18).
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
  - Three layers (Dec 8): what happened (events, conversations, promises; a repeat on another occasion is reinforced), what people know (facts by subject, where news replaces the old fact for those who heard it), and what it meant to each person (feelings that fade, settle, and sit alongside the relationship numbers). Each layer has its own part of the prompt.
- **Card edits and development (4.4).**
  - The card's `inbox` and `changes` list, and `/add`.
  - `/evolve` for development in one playthrough, offered at milestones.
  - `/card`, and `/bake` to make changes permanent in the card.
  - Since Dec 6:
    - `/add` can write a change for this playthrough only.
    - `/reload` lists what changed and applies it to the running playthrough.
    - All of it is tested end to end on the real Pitch Rivals cards (`tests/test_card_reload.py`).
- **Character state (4.4, Dec 8).**
  - Each character's mood (from checked events and narration, no model call) and aim (from a review of each finished scene), saved with every message.
  - A change ledger that notices development, confirms it in a second scene and suggests card changes at milestones, which wait for `/evolve`. The card's `arc` lines limit what can change.
  - "Meanwhile" cut-aways for characters away from you who are set on something, and `/bake <name>: <change>` for your own playthrough edits.
  - Initiative (Dec 8 evening) on `/continue`, on a user turn when a character's own reason bears on the scene, and at a night time skip.
- **Scene tracking (Dec 7).**
  - The model lists the scene events in a message; Python decides who they concern (names, "I", "we", pronouns, "the two of them") and whether they stand.
  - Narration with no movement, place or participation words costs no model call.
  - A character with no known location isn't in your scene once your location is known. They join when they answer, are shown there, or arrive. Old saved threads load as before.
  - Time skips (Dec 8, task 15): Python places everyone it can (with you, at a home, still where they were within the day), and one call places the rest from their routine and the known places, checked by Python. Guesses show as "probably …".
- **Perception (Dec 7, late evening).**
  - Each message stores who perceived it (heard, saw, a noise, or nothing), decided by Python from where people are and how the words were delivered (whisper, call, text, phone).
  - Each character's transcript and memories, the router, the secret guard and relationship witnesses go by it. Rooms, doors and eavesdroppers are tracked, and a pack can list its rooms in `places.json`.
- **Places (4.5, Dec 8).**
  - Pitch Rivals' `places.json`: Eric's apartment and the Pike house room by room with doors, the other homes, the team's buildings, the Durham hotel, campus and Miami.
  - A SETTING section in each turn prompt (`setting.py`) keeps the model to the layout. See [LORE_PLACES.md](docs/LORE_PLACES.md).
  - The terminal shows what your character perceives (`/pov`). See [PERCEPTION.md](docs/PERCEPTION.md).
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
| Character files | A card the model sees (`<name>.json`) and author notes it never sees (`<name>.notes.md`). See [CHARACTER_FORMAT.md](docs/CHARACTER_FORMAT.md). **Card size: about 5,000 characters of text** (`/add` and `/evolve` warn past 5,500). |
| Relationships | Directed and multi-dimensional. The model labels what happened, and Python does the arithmetic. Prompts get words, not numbers. Only the AI characters' feelings are tracked. |
| Who knows what | A character's prompt contains only the memories, secrets and private facts that character knows. |
| Personality change | **The card** is the character as designed, and every new playthrough starts from it. **Each playthrough keeps its own copy of the cards (Eric, Dec 11, replacing "one card, never one per playthrough"):** taken when it starts; editing a card file or `/bake` changes the original, which reaches a running playthrough only by `/card update <name>` (you pick the fields). **A playthrough's development** (`/evolve`, `/add`, `/bake <name>: <change>`, `/card edit`) belongs to that playthrough only, follows `/undo`, and can't touch pinned text; `/card edit` puts fields the change list can't hold (age, routine, arc …) in the copy itself. `/bake <name> playthrough` writes a playthrough's version into the original, on your say-so. |
| Undo | Permanently deletes the last turn and everything derived from it. No redo. **Rule:** derived state lives in a snapshot column on the message it followed, or in a row that references its newest source message `ON DELETE CASCADE`. |
| History tools | `/retry` regenerates the last batch. `/fork` copies a conversation into a new, independent one. No branching tree. |
| Style examples | Original passages in the target style. No copyrighted excerpts (the repo is public). |
| Storage | SQLite (`data/stories.db`, git-ignored) with plain SQL, so a later move to PostgreSQL stays easy. |
| Hardware | RTX 4060 Laptop (8 GB VRAM), 16 GB RAM, `qwen3.5:9b` Q4_K_M. Context and model choices are measured against this machine. |
| Context | 32k (`NUM_CTX = 32768`), with Ollama's flash attention and a q8_0 cache. Character turns get up to 8,000 tokens of recent story. |
| Routing and scene tracking (Dec 7) | The model reads (who a moment speaks to and concerns, its intensity and focus; which scene events a message narrates). Python decides who those words mean, who can speak, and who goes next. Model calls for these never use thinking; `/think` makes the router read again before each pick. |
| Perception (Dec 7) | Python decides who perceived each message (full, saw, heard, noise) from where people are and how the words were delivered, once, when the message is saved. The model only reads. Every prompt and record of who knows what goes by it. See [PERCEPTION.md](docs/PERCEPTION.md). |
| What the player sees (Dec 7) | In the user's scene, only what the user character perceives. A `/continue` at another place is a cut-away shown in full. `/pov off` and `/debug` show everything. Saved per thread. |
| Character state (Dec 8) | Python sets moods from checked events and narration; the model reads aims and developments once per scene, and Python checks the quotes. A development needs 2 scenes before it shows, and the engine's suggested changes wait for your approval in `/evolve`. Initiative comes from the router on `/continue` when nobody has something to say, using reasons Python gathers from aims, promises, feelings, memories and goals; off-screen it's a "Meanwhile" cut-away shown in full, and characters who weren't there don't know. Since Dec 8 evening it also runs on a user turn when a character's own reason bears on the scene (Python checks it; the router may name one), and at a night time skip. `/bake <name>: <change>` is a playthrough edit from the next message on. |
| No location | Means "not established". While the user's own location is unknown, everyone is together. Once it's known, a character with no location isn't in the user's scene until they answer a call, are shown there, or arrive. After a time skip, people are placed plausibly rather than unplaced (task 15, built Dec 8). |
| Memory layers (Dec 8) | One `memories` table with three layers: episodic (what happened, conversations included), semantic (facts by subject and attribute) and emotional (each character's own feelings about one person). Feelings sit alongside the relationship numbers and never move them. Hearsay is optional future work. |
| Time skips (Dec 8) | Place people plausibly: keep established places, keep people together when they plausibly still are, never send everyone home, and ask the model only about people Python can't place. Python checks every answer. At night, someone with something relevant to do may stay up. |
