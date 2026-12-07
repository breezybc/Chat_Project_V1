# Roadmap

Goal: a multi-character storytelling engine in an easy-to-read, plot-heavy style similar to Harry Potter. Characters have detailed relationships with the user's character and with each other, and those relationships, along with the characters' memories and personalities, evolve as the story goes on. Narration carries the important scenes; everyday scenes use light dialogue and move fast. Everything runs locally on Ollama (`qwen3.5:9b`). A web UI or app is the eventual front end.

This file covers where things stand, what's wrong, and what's next. The detailed history of each phase, with the live test results behind each decision, is in [BUILD_LOG.md](BUILD_LOG.md).

*Last updated Dec 6. 289 offline tests pass.*

## Contents
1. [Status at a glance](#status-at-a-glance)
2. [Known errors and problems](#known-errors-and-problems)
3. [Open tasks, in order](#open-tasks-in-order)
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
| 3 | Character agency and persuasion, echo guard, reply clean-up, private fixed facts | ✅ Built. Three small pack-loader items open (tasks 4–5) |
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
1. **The GitHub repo can't run the current app.**
   - `pitch_rivals/` sits at the repo root instead of under `stories/`.
   - Most files from Dec 5–6 were never uploaded. That includes `memory.py`, `relationships.py`, `card_edits.py`, `character_arcs.py`, `walk_ons.py`, `echo_guard.py`, `length_profiles.py`, `reply_cleanup.py`, `text_utils.py`, `context_budget.py`, `tools/live/` and most tests.
   - `__pycache__/`, the deleted `character.py` and the old `characters/` folder are still on GitHub.
   - A fresh clone fails. → Task 1.
2. **Two local copies.** `C:\GitHub\Chat_Project_V1` is current. `C:\Users\ericr\OneDrive\Documents\GitHub\Chat_Project_V1` is an older clone with no memory system, and it's easy to edit the wrong one by mistake. → Task 1.

### Performance and limits
3. **The model doesn't fully fit on the GPU.**
   - Since task 2, the context is 32k and 19% of the model sits on the CPU.
   - Your other apps use about 1.4 GB of the 8 GB of VRAM before the model loads.
   - Generation runs at about 25 tokens a second. It would be faster fully on the GPU.
   - → Task 2's optional VRAM step. See [Hardware and context size](#hardware-and-context-size).
4. ~~**The card-size limit contradicts itself.**~~ **Fixed Dec 6 (task 3).**
   - The limit is now about 5,000 characters of text everywhere.
   - `card_size` counts the text the model reads, not the JSON.

### Story packs
5. **Pitch Rivals has no style examples.** The pack has no `examples/` folder, so its scenes run with no sample turn: no voice, pacing or refusal to imitate. Locked Box has four. → Task 4.
6. **Unknown keys in a pack disappear silently.** A typo like `"goal"` instead of `"goals"`, or a field the loader doesn't know, is dropped without a warning. → Task 5.

### Model behaviour, seen in live runs
7. **Priya brushes people off.**
   - Originally she opened with "Not now" in about half her answers, even after a prompt rule asking for real answers.
   - Live at 32k on Dec 6: 2 of 2 answers in the first run, then 0 of 5 in the next two runs.
   - Better, but keep watching. → Task 8.
8. **Eric's reactions written with a pronoun slip through.**
   - Reply clean-up catches "Eric flinches", but not "his face reddens".
   - A line written for another character with no speech tag isn't caught either.
   - → Task 8.
9. **Promise extraction invents promises.**
   - Malik's "I'm just here to ensure she doesn't limp" became a promise in 4 of 6 replays. A rule was added.
   - Live at 32k on Dec 6, the first run recorded a promise nobody made: "Maddie promised Eric she would cover his shift on Saturday".
   - The second run was close to what she said.
   - → Task 8.
10. **Characters sometimes mix up whose fact is whose.** Maddie once called Bonnie's ankle her own. Memory and private facts should help, but this hasn't been rechecked since they were built. → Task 7.
11. **Small relationship events get missed,** such as a quick dig. Missing an event is the safer failure, so it's low priority.
12. **qwen3.5 once put a Chinese token in English narration** ("a指尖"). Seen once. If it recurs, reply clean-up could flag non-Latin characters in English stories.
13. **Maddie raises Bonnie's ankle in public.** *Much better since Dec 6; see task 8b.*
    - This happened in 3 of 3 supporting-cast runs on Dec 6, in front of the team and the cameras:
      - "needs a new brace before she tears anything else";
      - "sliding on your bad ankle";
      - "where the cameras don't see you taping that ankle".
    - Rewording her secret ("keeps it to herself, digs included") didn't stop it.
    - Card wording can't hold a secret against a 9B model's urge to use it in trash talk. → Task 8b.
14. **Memories credit people who weren't there.**
    - In both memory runs, Malik "knows" a promise Maddie made in the locker room, although he wasn't there.
    - The scene tracker counts anyone without a recorded location as present, so the knowers include them.
    - → Task 8.
15. **Token limits cut replies.**
    - The router hit its 400-token output limit once in six runs, forcing a retry. Its "reason" field runs long.
    - One of Maddie's replies hit its limit and repeated its speech tag ("Maddie says … Maddie replies").
    - → Task 8.
16. **Walk-ons regressed in one run.**
    - Eric's question to the freshman got narration but no spoken line.
    - "The defender from earlier" was refused: the router ended the batch, saying walk-ons aren't AI characters.
    - The Dec 6 run before this one got both right. → Task 8.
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
23. **`/evolve` builds on mix-ups and on single scenes.**
    - In the warming-up run, it proposed Bonnie "refuses to let Maddie win a point unless Maddie apologizes for the ankle incident". That came from one trivia-night line, which was itself a hamstring-for-ankle mix-up (error 10).
    - It also proposed adding "even if her ankle is bad" to Bonnie's goal, one more ankle mention in her card.
    - You review every suggestion, so rejecting these works today.
    - → Task 8: have `/evolve` mark a suggestion that rests on a single message, and check whose injury or fact a suggestion names.
24. **The scene tracker misses moves written as time skips.**
    - "*Next morning, a Breakaway camera finds the two of them stretching…*" left everyone at The Rat, and Dana's beat was set there.
    - → Task 11 (places), or a scene-extraction rule for "next morning"/"later" plus a new activity.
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

### Untested
18. **Some of the newest work hasn't been played live:**
    - `/evolve` suggestions with memories and the anchor card;
    - private fixed facts (does the narrator keep them quiet?);
    - Dec 6's persuasion fixes.
    The 32k context and the richer cards *have* been run live (see task 7). → Task 7.
19. **Decisions have no tests for scene freezing, `/retry` or `/fork`.** The lost `tests/test_agency.py` covered them. The rewrite covers the arithmetic, persuasion and undo only. → Task 6.
20. **The live agency check is missing.** `tests/live_agency_battery.py` (proposal detection, positions, a persuasion sequence) was on the other computer. → Task 6.

### Fixed during the Dec 6 live runs
- **The echo guard missed trimmed copies.** Maddie said "Two smoothies you owe me now," from her new voice line "That's two smoothies you owe me now."
  - The guard compared the sentence with its speech tag attached. It also only caught an old sentence inside a new one, never a new one cut from an old one.
  - Both are fixed, with tests.
- **The live memory script narrated Bonnie's *left* ankle,** contradicting the story (it's her right). Fixed in `tools/live/live_memory.py`.

## Open tasks, in order

Each task says what "done" looks like.

### 1. Sync GitHub and retire the old copy
- **Move** `pitch_rivals/` to `stories/pitch_rivals/`.
- **Upload** every file listed in error 1.
- **Delete** `__pycache__/`, `character.py` and the old `characters/` folder.
- **Retire the old copy:** archive or delete the OneDrive clone, or re-clone it from GitHub.
- **Done when:** a fresh clone runs `main.py` and the test suite passes.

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

### 4. Write Pitch Rivals examples
- **Add `stories/pitch_rivals/examples/`.** Include an everyday scene, an action scene, a high-stakes scene, a refusal and a negotiation.
- **Give each main character one example in their own voice,** once task 5's `speaker:` line exists.
- **Done when:** `/debug` shows an example chosen for every focus and intensity.

### 5. Pack-loader fixes
- **Warn on unknown keys** in `story.json` and character cards.
- **Add an optional `speaker:` line** to an example's front matter, and prefer the current speaker's example when choosing one.
- **Done when:** both have offline tests, and a misspelt field shows a warning on `/reload`.

### 6. Restore the agency checks
- **Add offline tests** for decisions:
  - scene freezing (characters who haven't agreed don't move);
  - `/retry` and `/fork` restoring open decisions.
- **Rewrite the live agency battery** in `tools/live/`: proposal detection, starting positions, and a persuasion sequence with each outcome (convinced, reluctant, pressured, dug in).
- **Do this before task 10 changes `agency.py`.**

### 7. Live check of the Dec 6 work (partly done)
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

**Still to do:** play Pitch Rivals for 30–40 turns, with `/debug` on, and check:
- **`/evolve`:** are its suggestions earned, and in voice?
- **Private facts:** does the narrator keep the ankle and the agent talks quiet, showing only outward signs?
- **Persuasion:** are the trust changes right?
- **Earlier problems:** has Maddie's fact mix-up (error 10) gone? Is the promise rule now strict enough (error 9)?

Record the results in BUILD_LOG.md.

### 8. Fix the live-quality issues
- **Priya's brush-offs (error 7):** try a voice-mode rule that her first sentence must answer the question, and add more answer-shaped `voice_lines`.
- **Pronoun reactions (error 8):** extend the reply clean-up check to sentences where "he", "his" or "him" can only mean Eric (Eric is the only man present, or the sentence before is about Eric).
- **Invented promises (error 9):** have validation check that a promise's key words appear in what that person actually said in the scene. Otherwise drop it.
- **Absent knowers (error 14):** count only characters with a recorded location in the scene as present for memory, or have the extraction call confirm who was there.
- **Token limits (error 15):**
  - Cap the router's "reason" field at one short sentence.
  - When a character reply is cut off by its limit, trim it at the last complete sentence instead of keeping the cut text.
- **Walk-ons (error 16):** rerun `tools/live/live_walk_ons.py` 3 times. If "the defender from earlier" is refused again, add the router hint for returning walk-ons to the system prompt, not only the user prompt.
- ~~**Side-character pronouns (error 17)**~~ ✅ Dec 6.
- ~~**First-person narration (error 22)**~~ ✅ Dec 6.
- ~~**Dangling voiced tag (error 25)**~~ ✅ Dec 6.
- **`/evolve` quality (error 23):** mark a suggestion whose reason cites a single message. Reject one that credits someone else's injury or fact to the character (the injury words from the cards and private facts, matched against whose fact they are).

### 8b. Secret guard ✅ built Dec 6 (live check below)
Error 13 showed that a card can't make a 9B model keep a secret it enjoys using, so the engine checks, as the echo guard checks for repeats. `secret_guard.py`; how to use it is in STORY_PACKS.md, under fixed facts.
- **Key words:** a private fixed fact can have `"keys"`, the words that would give it away. Pitch Rivals' ankle facts use `["ankle", "limping", "a limp", "favoring"]`. Plain "limp" was dropped in testing because it also catches "go limp".
- **Guarded facts:** the guard works on private fixed facts, not on card `secrets`. What Maddie and Malik have noticed about the ankle is now a short private fact for each, with the same keys.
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
