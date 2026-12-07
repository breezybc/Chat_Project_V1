# Roadmap

Goal: a multi-character storytelling engine in an easy-to-read, plot-heavy style similar to Harry Potter. Characters have detailed relationships with the user's character and with each other, and those relationships, along with the characters' memories and personalities, evolve as the story goes on. Narration carries the important scenes; everyday scenes use light dialogue and move fast. Everything runs locally on Ollama (`qwen3.5:9b`). A web UI or app is the eventual front end.

This file covers where things stand, what's wrong, and what's next. The detailed history of each phase, with the live test results behind each decision, is in [BUILD_LOG.md](BUILD_LOG.md).

*Last updated Dec 6. 427 offline tests pass.*

## Contents
1. [Status at a glance](#status-at-a-glance)
2. [Known errors and problems](#known-errors-and-problems)
3. [Open tasks, most urgent first](#open-tasks-most-urgent-first)
4. [Hardware and context size](#hardware-and-context-size)
5. [What's built](#whats-built)
6. [Later phases](#later-phases)
7. [Settled decisions](#settled-decisions)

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
| 4.5 | World lore: places | Not started |
| 4.6 | Supporting cast and walk-ons | Steps 1–4 and 7 built. Steps 5–6 open |
| 5 | Style tuning and training data | Not started |
| 6 | Web UI or desktop app | Not started |

## Known errors and problems

Things that are wrong today, or that work worse than they should. Each points to the task that fixes it.

### Setup and repository
1. ~~**The GitHub repo can't run the current app.**~~ **Fixed Dec 6, apart from the push.** You uploaded the current files. The `__pycache__` folders are deleted, and a commit (4984506) is waiting to be pushed from GitHub Desktop. Work since then isn't committed yet.
2. ~~**Two local copies.**~~ **Fixed Dec 6.** The old OneDrive copy's files are in the Recycle Bin. The empty folder couldn't be removed while it was open in another program; delete it after closing VS Code or this session.

### Performance and limits
3. **The model doesn't fully fit on the GPU.**
   - Since task 2, the context is 32k and 19% of the model sits on the CPU.
   - Your other apps use about 1.4 GB of the 8 GB of VRAM before the model loads. Rechecked Dec 6 evening: 1.64 GB, still 19% on the CPU at about 26 tokens a second. About 0.5 GB more would need to be freed for the model to fit.
   - Generation runs at about 25 tokens a second. It would be faster fully on the GPU.
   - → Task 2's optional VRAM step. See [Hardware and context size](#hardware-and-context-size).
4. ~~**The card-size limit contradicts itself.**~~ **Fixed Dec 6 (task 3).**
   - The limit is now about 5,000 characters of text everywhere.
   - `card_size` counts the text the model reads, not the JSON.

### Story packs
5. ~~**Pitch Rivals has no style examples.**~~ **Fixed Dec 6.** Nine examples, three per main character, covering every focus and intensity. `/debug` shows which one is used.
6. ~~**Unknown keys in a pack disappear silently.**~~ **Fixed Dec 6.** The loader warns about unknown keys and suggests the closest known one ("did you mean goals?").

### Model behaviour, seen in live runs
7. **Priya brushes people off.**
   - Originally she opened with "Not now" in about half her answers, even after a prompt rule asking for real answers.
   - Live at 32k on Dec 6: 2 of 2 answers in the first run, then 0 of 5 in the next two runs.
   - **Improved Dec 6:** a rule that her first sentence answers, more answer-shaped voice lines, and the router now always gives a line opened with "Priya, …" to Priya. The long run: 3 of 4 answered. Keep watching.
8. ~~**Eric's reactions written with a pronoun slip through.**~~ **Fixed Dec 6.** "His face reddens" is caught when "his" can only mean Eric: he's the only man present, or the sentence before is about him.
9. **Promise extraction invents promises.** *Improved Dec 6.*
   - Malik's "I'm just here to ensure she doesn't limp" became a promise in 4 of 6 replays. A rule was added.
   - Live at 32k on Dec 6, the first run recorded a promise nobody made: "Maddie promised Eric she would cover his shift on Saturday".
   - **Fixed Dec 6:** a promise's key words must appear in what that person said, and a note that doesn't say anyone promised, or says they refused, is stored as an event. ("Maddie refused Eric's request to cover his shift" had been a promise, then "broken".)
   - ~~**Still open:** real promises get marked broken with no reason.~~ **Fixed Dec 6 evening:** settling a promise now needs "evidence", words from the scene's messages that bear on the promise; without it the promise stays open. A settled promise moves the promisee's trust (kept +10; broken −12 and warmth −4).
10. **Characters sometimes mix up whose fact is whose.** *Dec 6 evening: treated as a story-pack problem, not a code one; see task 8d.* *Rechecked Dec 6: still happens.* Maddie: "less exciting than my ankles", "I'm done hiding my ankles", and "wrapping her own ankle". Memory recorded "Bonnie's left ankle" (it's her right). The secret guard lets "my ankle" through on purpose. A fix needs the meaning checked, not just the words: either a model check or a clean-up rule for "my/her own" plus an injury word from someone else's private fact. → Task 8.
11. **Relationship labels are the least reliable call.** *Re-rated Dec 6: worse than "small events get missed".*
    - Missed events (a quick dig) are the safe failure.
    - **Wrong labels are not.** In the Dec 6 runs:
      - Eric's neutral lines were labelled "mocked": offering to log her injury, reading out her sprint numbers.
      - "Eric asked Bonnie to apologize" became kept_promise (+12 trust).
      - "Bonnie leaned on Malik" became defended (+20 trust and warmth from Malik, and +10 from Maddie as a witness).
    - Because a witness takes half the effect, one wrong positive label moves three relationships.
    - **Improved Dec 6 evening (task 8c):** 12 event types instead of 22, witnesses react only to public events that matter 2, `kept_promise` is gone (memory settles promises), and an event whose own reason is a request is dropped. Replays: "Eric asked Bonnie to apologize" now gives only "Bonnie apologized to Maddie" (was kept_promise; then "Eric helped Bonnie" 10 of 10 until the request check).
12. **qwen3.5 once put a Chinese token in English narration** ("a指尖"). Seen once. If it recurs, reply clean-up could flag non-Latin characters in English stories.
13. **Maddie raises Bonnie's ankle in public.** *Much better since Dec 6; see task 8b.*
    - This happened in 3 of 3 supporting-cast runs on Dec 6, in front of the team and the cameras:
      - "needs a new brace before she tears anything else";
      - "sliding on your bad ankle";
      - "where the cameras don't see you taping that ankle".
    - Rewording her secret ("keeps it to herself, digs included") didn't stop it.
    - Card wording can't hold a secret against a 9B model's urge to use it in trash talk. → Task 8b.
14. ~~**Memories credit people who weren't there.**~~ **Fixed Dec 6.** Someone with no recorded location counts as present for memory only if they spoke or were named in the scene. Most wrong knowers in the first long run came from Eric being left behind by scene headers (error 27), now fixed too.
15. ~~**Token limits cut replies.**~~ **Fixed Dec 6.** The router's reason is capped at one short sentence, and a reply cut off by its limit is trimmed at its last complete sentence. A router reply cut off mid-JSON is salvaged when it names a speaker.
16. **Walk-ons regressed in one run.** *Mostly fixed; rechecked Dec 6 with 3 runs.*
    - "The defender from earlier" was reached again in 3 of 3.
    - ~~1 of 9 walk-on turns lost its only spoken line.~~ **Fixed Dec 6 evening.** The cause wasn't her own name: the line was tagged "she says" right after narration about Eric, and the voice check took "she" for Eric. It now checks the pronoun fits (Eric is "he").
    - ~~One `/continue` made a second freshman instead of reusing the first.~~ **Fixed Dec 6 evening:** a walk-on of the same role who already spoke since your last message comes back instead.
17. ~~**The narrator guessed side characters' genders.**~~ **Fixed Dec 6.** It had called Coach Elena Reyes "his".
    - Supporting-cast entries and walk-on roles now have an optional `pronouns` field. It appears in the cast list and when the narrator speaks for them.
    - Pitch Rivals: Coach, Priya and Dana are she/her and Sam is he/him. Teammates and freshmen are she/her, and student trainers and football players he/him. The camera operator and student fan roles have mixed name pools, so they're left blank.

21. ~~**The router ended a turn before anyone answered you.**~~ **Fixed Dec 6.**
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
22. ~~**Main characters sometimes narrate in the first person.**~~ **Fixed Dec 6.**
    - Maddie: "I kick my foot off Bonnie's thigh…", "I roll my shoulders…". It was the most frequent quality problem (3 times in one 3-run trace), and the prompt's ban on "I" in narration didn't stop it.
    - **Fix:** reply clean-up now rewrites a first-person narration beat in the third person (`third_person.py`), with no extra model call. "I" becomes the name, then the card's pronoun; "my", "me" and "myself" follow; and in a present-tense story the verb takes its -s, including a second verb after "and"/"then".
      - It switches back to the name when someone who could be mistaken for the speaker was mentioned in between (same pronoun, or pronouns not known).
      - Quoted speech inside a beat, and all dialogue, is left alone.
    - **Live check (3 runs, 34 character messages):** one first-person beat, rewritten cleanly ("Maddie glares at Malik, then tosses her phone into her bag so he can't see her checking her step count."). None left in saved narration.
    - **Limits:** a reply with no quotes and no asterisks at all is still left alone (there's no telling speech from narration). In a past-tense story, a present-tense verb after "I" isn't changed.
23. ~~**`/evolve` builds on mix-ups and on single scenes.**~~ **Fixed Dec 6.** A suggestion naming a private fact the character doesn't know is rejected. One touching a private fact, or resting on a single message, is shown with a "? check" caution, and the default answer becomes (r)eject. Live: every ankle-related suggestion carried the caution. The original report:
    - In the warming-up run, it proposed Bonnie "refuses to let Maddie win a point unless Maddie apologizes for the ankle incident". That came from one trivia-night line, which was itself a hamstring-for-ankle mix-up (error 10).
    - It also proposed adding "even if her ankle is bad" to Bonnie's goal, one more ankle mention in her card.
    - You review every suggestion, so rejecting these works today.
    - → Task 8: have `/evolve` mark a suggestion that rests on a single message, and check whose injury or fact a suggestion names.
24. ~~**The scene tracker misses moves written as time skips.**~~ **Fixed Dec 6** (with error 27).
    - "*Next morning, a Breakaway camera finds the two of them stretching…*" left everyone at The Rat, and Dana's beat was set there.
    - Now a scene header that moves the clock ("next morning", "that evening", "later") puts anyone it doesn't place somewhere unknown, which counts as present.
25. ~~**A voiced side character's line can lose its quote but keep its tag.**~~ **Fixed Dec 6.**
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

26. ~~**Spoken invitations moved people.**~~ **Fixed Dec 6.** "Come with me to the bonfire at Crandon Park", with no narration, sent Bonnie and Maddie there while Eric stayed. Only narration can place anyone now, enforced in code. A message with no narration skips the scene call, and a new place must be named in the narration.
27. ~~**Scene headers left Eric behind.**~~ **Fixed Dec 6.** This was the biggest problem found: about 20 of 36 turns in the first long run got no reply. "*That evening at The Rat… Bonnie and Malik arrive*" moved them, not Eric, so everyone he spoke to was "elsewhere". Now a message that opens with a scene header puts Eric there. The second run: every turn answered.
28. ~~**Decisions swallowed new requests and pushed everyone.**~~ **Fixed Dec 6.**
    - While one decision was open, every message counted as a push on it, for every character in it: +8 tension per message.
    - A new request ("apologize to Maddie") was filed under the old one.
    - Now a message that names someone pushes only them, and a proposal with a different subject is a new decision. Skipping training or breaking curfew now counts as significant, not routine.
29. ~~**The person spoken to by name didn't always answer.**~~ **Fixed Dec 6.** "Priya, …" got Coach, "Coach, …" ended the batch, and "Bonnie, …" got Maddie and Malik. Now the first pick after a line opened with someone's name is that person.
30. ~~**Echoes from further back, and a quote cut to bare words.**~~ **Fixed Dec 6.**
    - A reply repeated word for word from ten messages back got past the 8-message window. The speaker's own last 4 replies are now always checked.
    - An echo cut that took both ends of a quote left `To Carter?` without its quote marks.
31. **One motif takes over a scene.** *Improved Dec 6 evening (task 8c): an "OVERUSED LATELY" note in the prompt; the leak path below is fixed.* In the long run, "glitter", "the click" and "spreadsheet" came back in almost every reply, and Maddie picked up Bonnie's "babe". The echo guard only catches repeated sentences, not repeated ideas.
    - The ankle in particular became a public running joke once Bonnie's own narration showed her taped ankle. The actual path: memory turned that narration into "Bonnie has a stiff right ankle", known by everyone present, so the secret guard took everyone for an insider. **Fixed:** a memory touching a private fact nobody said out loud keeps only the people already in on it (and Eric if his own lines mention it).

### Untested
18. **Persuasion outcomes haven't been seen live.** `/evolve` with memories and private facts were played in the Dec 6 long run (see task 7). In `live_agency.py`, the significant proposal was refused and "dug in" worked, but no argument won anyone over, so convinced, reluctant and pressured are covered only by offline tests. A scene built around a softer proposal, aimed at Malik (easygoing), would show them.
19. ~~**Decisions have no tests for scene freezing, `/retry` or `/fork`.**~~ **Fixed Dec 6** (`tests/test_agency.py`, DecisionEngineTests).
20. ~~**The live agency check is missing.**~~ **Fixed Dec 6:** `tools/live/live_agency.py`.

### Fixed during the Dec 6 live runs
- **The echo guard missed trimmed copies.** Maddie said "Two smoothies you owe me now," from her new voice line "That's two smoothies you owe me now."
  - The guard compared the sentence with its speech tag attached. It also only caught an old sentence inside a new one, never a new one cut from an old one.
  - Both are fixed, with tests.
- **The live memory script narrated Bonnie's *left* ankle,** contradicting the story (it's her right). Fixed in `tools/live/live_memory.py`.

## Open tasks, most urgent first

Each task says what "done" looks like. Task numbers are kept as they were, since BUILD_LOG.md and the error list refer to them.

**Most urgent first:**
1. **Commit and push** (task 1). Nothing has been committed since 4984506.
2. **Finish the rivalry checks** (task 8d, "Left"): the guard's "her ankle" gap, coach and sponsor setups read as Eric's proposals, and the share of competition events.
3. **See persuasion succeed live** (error 18): a scene with a softer proposal aimed at Malik, to reach convinced, reluctant and pressured.
4. **Character details on demand** (task 9).
5. **Character state and initiative** (task 10).
6. **Places** (task 11).
7. **The rest of the supporting cast** (task 12).
8. **Optional:** free about 0.5 GB of VRAM so the model fits on the GPU (task 2, step 4).

Keep watching: Priya's brush-offs (error 7) and whose fact is whose (error 10).

### 1. Commit, push and retire the old copy (only this is left; the rest ✅ Dec 6)
**Left:** commit the work since 4984506 (tasks 8b–8d, the outcomes call, the long-play rewrite), push from GitHub Desktop, and delete the empty OneDrive folder once nothing has it open.

Done Dec 6:
- **Move** `pitch_rivals/` to `stories/pitch_rivals/`.
- **Upload** every file listed in error 1.
- **Delete** `__pycache__/`, `character.py` and the old `characters/` folder.
- **Retire the old copy:** archive or delete the OneDrive clone, or re-clone it from GitHub.
- **Done when:** a fresh clone runs `main.py` and the test suite passes.

### 8d. Make Pitch Rivals about the rivalry, not the ankle (applied Dec 6; three checks left)
**Left:**
- **The secret guard misses "her ankle".** Malik said "too lit for a close-up of her ankle" in run 6. Add "her" to the pointing words, but only when the fact's owner is the one being talked about.
- **Setups still read as Eric's proposals.** The armband swap and the Volta shoot were refused as significant proposals (2 refusals, down from 4). Both are decisions made by Coach or a sponsor that Eric only passed on.
- **Competition events are 4 of 11.** The rest are mostly teasing, the rivalry's banter. "Most are competition ones" is only nearly met.

**Live results:**
- **Run 4 (36 turns, old script):** the ankle is down to 0.36 mentions a turn, and Malik never raised it. Maddie mixed it up once and mocked it publicly three times. Since then the secret guard also checks people not in on a fact when they aim it at its owner.
- **Run 6 (38 turns, rewritten script, Dec 6 night):** six competition scenes. A new outcomes call reads the user's narration, so plays like "Bonnie's cross finds Maddie" become `teamed_up` or `beat_fairly`.
  - Events: 3 teased, 3 teamed_up, 2 mocked, 1 beat_fairly, 1 rejected, 1 praised. Mocked fell from 11 to 2.
  - Bonnie and Maddie warmed through the matches: warmth −40 to about −22 and −25.
  - The ankle came up only with Bonnie present, apart from the Malik line above.

The story's goal is the relationships as the characters compete and try to perform. The ankle was in Bonnie's, Maddie's and Malik's cards, three private facts with the same keys, and a walk-on hook ("every player's injury log"). For a 9B model, the word that appears most gets used most, and gets attached to whoever is speaking (error 10).
- **Kept one ankle fact, Bonnie's.** ✅ Maddie's and Malik's "noticed" facts are gone. Maddie's ankle secret became a competition one (she rates Bonnie as the best she's played with, and keeps a notebook on her from film). Malik's ankle note and "watched her limp" knowledge became "comes to her games" and "their best stretches came when Coach played them on the same side". The student trainer walk-on no longer "sees who limps". If anyone learns about the ankle in play, memory and the secret guard handle it. The author notes say how each would act then.
- **Swapped the injury-log hook** ✅ for five competition hooks: the split captain's armband for the home opener, the GPS sprint leaderboard (tied), Friday's pair-graded small-sided game, an FSU captain's podcast jab at both, and a joint Volta skills video. 12 hooks in all.
- **Done when:** in a long play, the ankle comes up only around Bonnie, and most relationship events are competition ones (`beat_fairly`, `impressed`, `teamed_up`).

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
- **Initiative:** characters propose plans through the same decision check. Off-screen they can act alone, as a "Meanwhile…" beat or an off-screen scene, with a cap on solo actions. Hidden actions are known only to the characters who saw them.
- **The automatic evolving system** (tentative), designed in [RELATIONSHIPS_AND_MEMORY.md §4](RELATIONSHIPS_AND_MEMORY.md):
  - a change ledger: noticed, then confirmed, then proposed at a milestone, then accepted;
  - an optional `arc` card field limiting what can change;
  - a `/changes <name>` command.

### 11. Phase 4.5: places
- **What it is:** a `places.json` per pack, as designed in [LORE_PLACES.md](LORE_PLACES.md).
- **How it works:** the list of place names is always sent. The current place gets its full details, and places mentioned recently get a summary.
- **Later:** a story calendar and an in-story clock.

### 12. Phase 4.6: the rest of the supporting cast
- **Step 6, relationships:** side characters become relationship *targets*. The main characters' views of Coach Reyes are tracked, but Coach's views aren't.
- **Step 5, presence:** a light `extras` list per location, so the narrator knows who's actually around.
- **Promotion:** suggest moving a walk-on who keeps coming back into `supporting_cast`.
- **Flirting's side effect:** flirting with someone in a relationship adds tension for their partner. It's in the design but not built.

**Done, kept for reference:**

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

### 8. Fix the live-quality issues (mostly done Dec 6)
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

### 8c. Relationship labels and motif loops ✅ (Dec 6 evening)
The two biggest quality problems left after task 7 (errors 11 and 31). Built as below, except that witnesses react to any public event that matters 2 (not only negative ones), and promises get their evidence in memory rather than in the relationship call. Details in RELATIONSHIPS_AND_MEMORY.md and BUILD_LOG.md.
- **Labels (error 11):**
  - Witnesses take half only of negative public events, or only when "matters" is 2.
  - Positive labels with a big effect (kept_promise, kept_secret, defended) need evidence: kept_promise only when an open promise in memory matches it.
  - The prompt says a request, an order or a plain fact is not "mocked".
  - Recheck with `tools/live/replay_events.py`.
- **Motif loops (error 31):** give the character prompt a short "words this scene keeps using" list (the 3–4 content words repeated most in the last 8 messages) with an instruction not to reuse them. That's cheap and runs without a model call.
- **The secret guard and narration:** a private fact shown only in its owner's narration ("taps her taped ankle") shouldn't count as raised in the open for everyone else. Count only dialogue, and narration written by someone who isn't the fact's subject.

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
  - The router no longer ends a turn before anyone has answered you, or before a `/continue` has produced anything, without asking it a second time (Dec 6).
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
- **Supporting cast and walk-ons (4.6).**
  - The narrator speaks for side characters.
  - Side characters and walk-on roles can have `pronouns` (Dec 6).
  - One-off walk-ons get names, voices and plot hooks.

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
