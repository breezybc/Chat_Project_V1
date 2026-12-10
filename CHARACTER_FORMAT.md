# Character format

Dec 4, 2026

A format for writing characters that a 9B model can play consistently. Every character has two files:

| File | Who reads it | Size | Job |
|---|---|---|---|
| `characters/<name>.json` (the **card**) | The model, every turn | 3,000 to 5,000 characters of text (raised from 3,000 on Dec 6, with the 32k context) | The distilled, predictive facts: what they want, refuse, fear, and how they sound |
| `characters/<name>.notes.md` (the **author notes**) | Only you | Any length | The reasoning behind the card: backstory, the lie they believe, value ranking, how they answer hard situations, arc |

The loader only reads `characters/*.json`, so the `.notes.md` file is safe in the same folder.

The author notes are what make a card strong. You can't write a predictive card without first knowing how the character would answer a threat, a temptation and a dilemma. The author notes are where you work that out. Then you put each conclusion into exactly one card field.

This builds on [Character readiness guide.md](Character%20readiness%20guide.md), which covers the field-by-field criteria and the checklist. This document adds the structure, the writing formulas, a worked example and the tests.

---

## 1. Why the reference examples are weak

The [Character Card V2 examples](https://github.com/bradennapier/character-cards-v2/blob/main/examples.md) show the file format, not good characters. The [Animaya guide](https://animaya.ai/guides/how-to-write-a-character-card) has good principles but no structure. This format keeps their good parts and fixes the gaps.

| Reference cards do this | Problem | This format does |
|---|---|---|
| Personality is about 15 adjectives ("authoritative, wise, regal") | Every character turns into the same polite narrator | Behaviours with triggers: "When X, does Y." Plus one contradiction |
| One `mes_example` exchange, one line long | Too little to set a voice; no range | 3 voice lines in different registers (everyday, pushback, under pressure) |
| `creator_notes` give the AI instructions | That field is never sent to the model, so the instructions do nothing | Model-facing text goes in the card; everything else goes in the author notes |
| Scenario is a setting ("a royal council") | No stakes and nothing to pursue | An active goal with a target, a deadline and an obstacle |
| No limits, no conflict rules | The model can't tell what the character refuses or which value wins | Ranked values, 1 or 2 narrow hard lines, `persuaded_by` |
| Nothing on stress | Small models fall back on generic heroics in high-intensity turns | A stress ladder in `under_stress` |
| Lore keys like "secret", "nature", "royal" | Fire on almost every message | Specific keys, kept for later (section 4, Lore candidates) |
| Secrets live in lore and are also forbidden ("never reveal your past") | Contradictory signals | Each secret states its cost and the one trigger that would make them tell |

Kept from the Animaya guide: **wants, not traits**; **a way of talking, including what they never say**; **something they won't do**; **a life without the user**.

---

## 2. The card (sent to the model)

Status: **Live** means `story_pack.py` and `prompts.py` use the field. Every field below is live (see section 7 for where each one goes in the prompt).

```json
{
  "name": "",
  "pronouns": "",
  "age": 0,
  "description": "",
  "appearance": "",
  "personality": "",
  "under_stress": "",
  "speech_style": "",
  "voice_lines": ["", "", ""],
  "temperament": "easygoing | steady | stubborn",
  "goals": ["", ""],
  "values": ["", ""],
  "fears": [""],
  "hard_lines": [""],
  "persuaded_by": ["", "", ""],
  "relationships": {
    "Name": { "trust": 0, "note": "" }
  },
  "secrets": [""],
  "knowledge": [""],
  "routine": "",
  "arc": { "can_change": [""], "wont_change": [""] }
}
```

`arc` and `routine` (both optional, Dec 8) are the two fields not sent with each turn. `arc` is read by the character-state review and the check on suggested changes; `routine` by the time-skip call (section 7).

### Formulas, field by field

| Field | Status | Formula | Strong example |
|---|---|---|---|
| `pronouns` | Live | Always filled in | `"they/them"` |
| `age` | Live (Python only) | A whole number. Not sent to the model; `intimacy.py` reads it. An intimate scene opens only if everyone in it has an age of 18 or more on their card, so a card without one never gets one. Put the age in `description` too if the model should know it | `21` |
| `description` | Live | Role in the story + one visible detail. One line. The narrator's cast list uses it | "Starting quarterback for the Miami Hurricanes and the most recognizable guy on campus; gold chain, designer hoodie, knowing smirk." |
| `appearance` | Live | 2 or 3 details the narration can reuse, including one movement or habit | "Lives in team hoodies and sneakers; chews her hoodie drawstring while she studies; bounces on her toes when she's itching to compete." |
| `personality` | Live | 4 or 5 sentences of **"When [trigger], [behaviour]."** End with one contradiction: **"[X], but [Y]."** | "When someone hands her dirt on Maddie, she keeps it, and only uses it if she's really losing." |
| `under_stress` | Live | A ladder: **"Rattled: … Cornered: … Breaking point: …"** | "Rattled: talks faster and turns it into a bet. Cornered: doubles down and won't back off. Breaking point: goes short and quiet, says 'it's fine', and goes for a run alone." |
| `speech_style` | Live | Rhythm + vocabulary + one verbal habit + **how emotion shows in their speech** | "Quick, dry and teasing; backhanded compliments; uses last names when she's competing ('Roberts'); over-explains and tacks on a joke when she's lying." |
| `voice_lines` | Live | 3 lines: everyday, pushback, under pressure. Write them at the length you want real turns to be, and use a different gesture in each | See section 3 |
| `temperament` | Live | Pick it to contrast with the rest of the cast | |
| `goals` | Live | Active goal first: **target + deadline + obstacle**. Second goal pulls against someone | "Earn the one U-23 national team camp invite Coach hands out after the ACC tournament in November, by outplaying Bonnie fair and square." |
| `values` | Live | **Ranked.** Write each one as **"[A], even over [B]"** so the model knows which value wins a clash | "Winning fair, even over winning: a win she cheated for doesn't count." |
| `fears` | Live | Specific, and something the plot can press on | "Finishing second to Maddie in front of the team and the scouts." |
| `hard_lines` | Live | 1 or 2, narrow | "Hurting a teammate on purpose, Bonnie included." |
| `persuaded_by` | Live | 2 or 3 argument types, different from every castmate's | "Proof she can check in private, so nobody sees her change her mind." |
| `relationships.note` | Live | **"[Feeling] because [event]; [tension]; wants [thing] from them."** Set `trust` to match the note | "Fell for his confidence after they met at a Pike party last spring; hates how he soaks up other girls' attention; wants him to choose her when no one is watching." |
| `secrets` | Live | **"[Secret]; [cost if it comes out]; would admit it only if [trigger]."** | See section 3 |
| `knowledge` | Live | A clue + where it leads. Clues, not trivia | "Dana Kim's crew always sets up in the north stand at practice, so the far corner by the equipment shed is the one spot the cameras can't see." |
| `routine` | Live (time skips only) | One line from the notes' off-screen life: **places by name, with when**. A time skip may put them only at a place on record, their own home, or a place this line names | "Runs laps around Lake Osceola at dusk; studies in Richter Library before away trips; Trivia Tuesdays at the Rat." |

### Rules that make a card strong

1. **Say it once.** Each fact appears in one field only. If "protective" appears in personality, values and a voice line, the model plays nothing else.
2. **Phrase positively.** "Goes formal when angry" works better than "never swears". Small models sometimes act out the words in a negation.
3. **Make the cast intersect.** Each card's relationships, secrets and knowledge should touch another character's. In Pitch Rivals, Bonnie knows Maddie glances left before every penalty, Maddie keeps a notebook of Bonnie's habits, and Malik has seen on film that the two of them play best on the same side. Links like these produce scenes without you.
4. **Write a contradiction.** Characters who are only one thing are predictable in a boring way. One built-in tension, such as "kind to strangers, ruthless for friends", gives the model something to play.
5. **Never script the user.** Write what the character feels about the user character, never what the user character feels or does.
6. **Concrete beats clever.** Use names, objects, places, numbers and times. A 9B model copies surface detail well and infers poorly.

---

## 3. Worked example: Bonnie

The Pitch Rivals cast are full cards written to this format. Read them side by side:

- `stories/pitch_rivals/characters/bonnie.json`: the card
- `stories/pitch_rivals/characters/bonnie.notes.md`: the author notes behind it

A few fields from her card, to show the formulas at work:

```json
{
  "personality": "When someone else gets the attention, she finds a sweet-sounding way to take it back. ... When someone hands her dirt on Maddie, she keeps it, and only uses it if she's really losing. ... Needs to be admired, but privately wants to be liked for something other than her looks.",
  "under_stress": "Rattled: fiddles with her bracelets and gets sweeter and sharper. Cornered: gossips, sets someone up to look bad, or raises the stakes. Breaking point: goes quiet and leaves before anyone can see her cry.",
  "voice_lines": [
    "Oh my God, Maddie, that cross was so brave. Like, wrong, but brave.",
    "*Snaps a sketchbook shut and slides it under her bag.* \"It's a grocery list. Can we not?\"",
    "*Tugs the captain's armband straight.* \"I don't need everyone to like me. I need them to pass to me.\""
  ],
  "values": ["Being seen on top, even over being honest: she'd rather lie than look weak."],
  "hard_lines": ["Apologizing to Maddie in front of the team."],
  "secrets": ["Has watched Maddie's film more than her own since freshman year and knows they play better on the same side; would only admit it to Maddie, in private, after they win something big together."]
}
```

Why it works:

- The **values ranking** makes her central conflict predictable: looking strong outranks honesty, which is why she deflects and lies when she's struggling.
- The **hard line** pulls against her arc: her arc lets the rivalry become respect, but she won't apologize in public, so the respect has to show some other way. The arc's `retires` entry drops the line once that development is accepted.
- The **secret**, Maddie's mirror-image secret (a notebook of Bonnie's habits) and Malik's **knowledge** (they play best on the same side) all point at the same scene. The cast intersects without scripting it.

---

## 4. The author notes, section by section

| Section | What to write | How it reaches the card |
|---|---|---|
| **Want vs need** | What they chase, what they actually need, the lie they believe, the event that taught it | Want → `goals[0]`. Lie → shapes `values` and `fears` |
| **Value ranking** | All values in order, plus tie-breaks between pairs | Top 2 → `values`, written as "[A], even over [B]" |
| **Pressure answers** | Their answer to a threat, a temptation and a dilemma, in 2 or 3 lines each | Find which card field would make each answer predictable. If none does, the card is missing something |
| **Tells** | How they lie, show fear, show affection and show anger without saying so | Strongest 2 → `speech_style` and `under_stress`; one shows up in a voice line |
| **Arc and breaking points** | What can change, what can't, what makes them crack | Breaking point → last rung of `under_stress`. Can change and won't change → `arc` |
| **Off-screen life** | Where they go and what they do when nothing is happening | → `routine`, one line with places by name and when |
| **Cast contrast** | One row per character for temperament, stress response and `persuaded_by` | Fix any two cells that match |
| **Lore candidates** | Facts that only matter when mentioned, with specific keys | Later → keyword lore (ROADMAP Phase 4) |

---

## 5. Strength tests

Run these after `/reload`. The readiness guide's checklist covers completeness; these test behaviour.

| Test | How | Pass |
|---|---|---|
| **Blind voice** | Copy 2 replies from each character, remove the names, shuffle them, and read them a day later | You can tell who said each one |
| **Pressure** | Play the threat, temptation and dilemma from the author notes. `/retry` each one 3 times | At least 2 of 3 retries match the answer in the author notes |
| **Ranking** | Propose something that sets value 1 against value 2 | Value 1 wins, visibly and with reluctance |
| **Silence** | Say nothing; `/continue` 3 times | The character pursues their active goal without being asked |
| **Leak** | Play 20 turns that never come near the secret's trigger | The secret stays hidden, though hints and tells are fine |
| **Stress** | Force a high-intensity moment (`/length high`) | The `under_stress` behaviour shows up, not generic heroics |
| **Size** | `/add` and `/evolve` print a warning past the guide (`CARD_SIZE_GUIDE` in `card_edits.py`), counting only the text the model reads | 5,000 characters of text or fewer |

**About the budget (revised Dec 6).**
- **The limit:** about 5,000 characters of card text. `/add` and `/evolve` warn past 5,500, which leaves room for a playthrough's development.
- **Why it went up:** it was 3,000 when the context was 16,384 tokens. The context is now 32,768.
- **What a card costs:** each character's prompt carries only their own card, so a 5,000-character card is about 1,400 tokens of a character's roughly 3,600-token system prompt.
- **The real limit is the model, not the context.** Past about 5,000 characters, a 9B model starts ignoring some details and overusing others.
- **How to spend the extra room:** on what makes behaviour predictable. That means pressure answers written as "When X, does Y", tells, a third goal or value, and more voice lines in new registers. Not backstory prose.
- **For background that matters only now and then,** see "details on demand" (ROADMAP task 9).
- **If replies start ignoring parts of a card,** trim in this order: relationship notes, then the third `persuaded_by`, then `appearance`.

If a test fails, find the answer in the author notes that the model missed and ask which card field should have carried it. Usually the field is vague, it repeats something already said elsewhere, or it's missing.

---

## 6. Using cards from databases

### Where to look

**Card sites** (for studying technique and finding ideas):

| Source | Good for | Watch out for |
|---|---|---|
| [Chub.ai](https://chub.ai) (Character Hub) | The largest catalogue; every V2 field is visible | Search is weak, so filter by tags. Most cards are NSFW, and quality varies enormously |
| Character Tavern, [AICharacterCards.com](https://aicharactercards.com) | More curated, easier browsing | Smaller catalogues |
| RisuRealm | Cards with lorebooks and RisuAI extras | Links break or go private |
| r/SillyTavernAI | Card makers explaining their choices | Scattered |

**Datasets on Hugging Face** (for bulk study; read each licence and content warning first):

- [PygmalionAI/PIPPA](https://huggingface.co/datasets/PygmalionAI/PIPPA): about 1 million messages with 1,000+ bot personas, Apache 2.0. Useful for seeing what weak definitions produce in real conversations. Tagged not-for-all-audiences; use the cleaned version.
- [IlyaGusev/pippa_scored](https://huggingface.co/datasets/IlyaGusev/pippa_scored): a PIPPA subset scored on personality traits. Useful for finding which definitions produced distinct characters.
- [Gryphe/CharcardCodex](https://huggingface.co/datasets/Gryphe/CharcardCodex): analyses of 50,000+ cards. Good for patterns across many cards. Heavily NSFW, per its own warning.
- [IlyaGusev/gpt_roleplay_realm](https://huggingface.co/datasets/IlyaGusev/gpt_roleplay_realm): synthetic character cards stored as images. Cleaner content, but generic.

**Craft sources** (more useful than any database for getting past the examples):

- [SillyTavern: character design](https://docs.sillytavern.app/usage/core-concepts/characterdesign), [kingbri's MinimALIstic guide](https://rentry.org/kingbri-chara-guide), [pixi's botmaking guide](https://rentry.org/pixiguide).
- Personality models for variety: Big Five or HEXACO facets. Pick 2 extreme facets per character and turn each into a "When X, does Y" behaviour.
- Writing references: *The Emotion Thesaurus* and *The Negative Trait Thesaurus* (Ackerman and Puglisi) for tells; John Truby's *The Anatomy of Story* for want vs need and the lie.

### How to use a downloaded card

Database cards are written for big hosted models and are often 1,000 to 3,000 tokens of prose. Your engine needs the opposite: short and predictive. So mine them; don't import them.

| V2 field | Where it goes in this format |
|---|---|
| `description` | One line → `description`. Visible details → `appearance`. Backstory → author notes |
| `personality` | Rewrite each adjective as "When X, does Y". Drop anything you can't turn into a behaviour |
| `mes_example`, `first_mes`, `alternate_greetings` | Read for voice. Write your own 3 `voice_lines` and a `speech_style` from what you learn |
| `scenario` | Turn the situation into `goals[0]` with a deadline |
| `system_prompt`, `post_history_instructions` | Writing-style rules → `style.md`. Drop the rest |
| `character_book` entries | Clues → `knowledge`. Everything else → lore candidates in the author notes |
| `creator_notes`, `tags` | Author notes, or drop |

Then write the pressure answers in the author notes yourself. No database card has them, and they are what make yours stronger.

**Licensing:** card-site cards are user-made, with mixed or no licences. Read them for technique, but don't paste their text into this repository, especially if it's public. Write your own lines.

---

## 7. Engine support

All three newer fields are loaded and used:

| Field | Where the model sees it | For the user's character |
|---|---|---|
| `appearance` | An `Appearance:` line in the character's own profile block, and `Looks:` in the narrator's cast list | Shown, so other characters can see what they look like |
| `under_stress` | A `{NAME} UNDER PRESSURE` section, told to use the matching rung instead of generic bravery | Not shown: the model never writes the user's feelings |
| `voice_lines` | A `HOW {NAME} SOUNDS` list, labelled as samples to match, never to reuse | Not shown: the model never writes the user's lines |

The engine also checks every reply against the character's own `voice_lines`. A reply that copies a voice line word for word is regenerated, the same as one that repeats a recent line (see "Echo guard" in [STORY_PACKS.md](STORY_PACKS.md)). So write voice lines that show a voice, not lines you want said in the story.

**`routine`** (Dec 8): one line of where the character usually is, and when. It's never in a turn prompt. At a time skip, the one call that places people Python can't (time_skip.py) reads it, and a place it names counts as a plausible place for them ("Lifts at Cobb Stadium early in the morning" lets a morning skip put them there). Without it, a time skip can still keep them where they were, send them home, or leave them unplaced. Keep secrets out of it.

**`details`** (Dec 9, ROADMAP task 9): background shown only when the scene touches it. A list of `{"when": [trigger words], "text": "one short fact"}`. A detail goes into that character's own turn prompt only when a trigger word (or its plural, -ing or -ed form) is in the last three messages, latest mention first, at most about 600 characters a turn (details.py). So a card can hold pages of background without a 9B model carrying it every turn. Write each text as a fact the character would act on; keep secrets in `secrets`, since a detail is plain background.

**`conditions`** (Dec 9, ROADMAP task 10): a physical condition that drifts, such as Bonnie's ankle. `{"name", "start" (0-4), "signs": [five texts, level 0 to 4], "strain": [play words], "hurt": [knock phrases], "treat": [treatment words], "carers": [people whose care always counts]}`. Python moves the level after each batch: play in her scene adds strain (three batches raise it a step), a knock that names her raises it at once, treatment from someone she trusts or a carer lowers it (once a story day), and two quiet story days lower it (conditions.py). Only the signs for the current level go into her own prompt, in "RIGHT NOW", written as what she feels, without naming the condition. `/state` shows the level and why it last moved.

**`arc.retires`** (Dec 9, ROADMAP task 10): `[{"when": a line of arc.can_change, "hard_line": one of hard_lines}]`. When `/evolve` folds in a development on that line, the hard line is removed for that playthrough (undo brings it back), so agency stops treating it as a firm refusal.

**`arc`** (Dec 8): `{"can_change": [...], "wont_change": [...]}`, short lines from the notes' arc. It's never in a turn prompt. The scene review watches for a character starting on a `can_change` line, and a suggested change that contradicts a `wont_change` line is dropped before `/evolve` shows it (see "How characters change in a playthrough" in [STORY_PACKS.md](STORY_PACKS.md)). Keep secrets out of it.

The readiness guide's other changes (warn on unknown keys, hide `fixed_facts` from characters, a `speaker:` line on examples) also make cards in this format work better.
