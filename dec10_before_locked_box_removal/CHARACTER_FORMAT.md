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
| `description` | Live | Role in the story + one visible detail. One line. The narrator's cast list uses it | "Weekend barista at the harbour café; knows everyone's business without seeming to ask." |
| `appearance` | Live | 2 or 3 details the narration can reuse, including one movement or habit | "Sleeves shoved past the elbow, a steam burn on one wrist, hums when thinking." |
| `personality` | Live | 4 or 5 sentences of **"When [trigger], [behaviour]."** End with one contradiction: **"[X], but [Y]."** | "When an argument starts, cracks a joke to stop it, then takes a side later in private." |
| `under_stress` | Live | A ladder: **"Rattled: … Cornered: … Breaking point: …"** | "Rattled: makes tea nobody asked for. Cornered: lies smoothly and in detail. Breaking point: drops the jokes and says everything at once." |
| `speech_style` | Live | Rhythm + vocabulary + one verbal habit + **how emotion shows in their speech** | "Unhurried; answers questions with questions; calls people 'love' when worried; goes formal and uses full names when angry." |
| `voice_lines` | Live | 3 lines: everyday, pushback, under pressure. Write them at the length you want real turns to be, and use a different gesture in each | See section 3 |
| `temperament` | Live | Pick it to contrast with the rest of the cast | |
| `goals` | Live | Active goal first: **target + deadline + obstacle**. Second goal pulls against someone | "Find who is sending the letters before Friday's post, without the others finding out there are letters." |
| `values` | Live | **Ranked.** Write each one as **"[A], even over [B]"** so the model knows which value wins a clash | "Keeping the four of them together, even over telling the truth." |
| `fears` | Live | Specific, and something the plot can press on | "Being the one who saw trouble coming and said nothing." |
| `hard_lines` | Live | 1 or 2, narrow | "Reading a friend's private letters or messages." |
| `persuaded_by` | Live | 2 or 3 argument types, different from every castmate's | "A quiet word in private, never a group vote." |
| `relationships.note` | Live | **"[Feeling] because [event]; [tension]; wants [thing] from them."** Set `trust` to match the note | "Adores Alex and quietly covers Alex's tab; knows about the arcade debt and is waiting for Alex to confess." |
| `secrets` | Live | **"[Secret]; [cost if it comes out]; would admit it only if [trigger]."** | See section 3 |
| `knowledge` | Live | A clue + where it leads. Clues, not trivia | "The stranger who argued with Mr. Hale paid in old round pound coins, the kind the pier arcade still takes." |
| `routine` | Live (time skips only) | One line from the notes' off-screen life: **places by name, with when**. A time skip may put them only at a place on record, their own home, or a place this line names | "Opens the café at 7 on Saturdays and Sundays; sketches boats from the flat's window seat on weekdays; walks the sea wall at dusk." |

### Rules that make a card strong

1. **Say it once.** Each fact appears in one field only. If "protective" appears in personality, values and a voice line, the model plays nothing else.
2. **Phrase positively.** "Goes formal when angry" works better than "never swears". Small models sometimes act out the words in a negation.
3. **Make the cast intersect.** Each card's relationships, secrets and knowledge should touch another character's. In the example below, Taylor knows about Alex's debt and has noticed Jordan acting jumpy. Links like these produce scenes without you.
4. **Write a contradiction.** Characters who are only one thing are predictable in a boring way. One built-in tension, such as "kind to strangers, ruthless for friends", gives the model something to play.
5. **Never script the user.** Write what the character feels about the user character, never what the user character feels or does.
6. **Concrete beats clever.** Use names, objects, places, numbers and times. A 9B model copies surface detail well and infers poorly.

---

## 3. Worked example: Taylor

### Before (the current `taylor.json`)

> "Laid-back, empathetic and socially perceptive. Enjoys humour and keeping conversations light. Attentive to other people's feelings…"

These are adjectives, so the model can't predict a choice from them. There are no values, limits, relationships or stress behaviour. The speech style is one line, and the pronouns are blank.

### After: the card

`stories/locked_box/characters/taylor.json` (about 2,800 characters, roughly 600 tokens. The current card is 870)

```json
{
  "name": "Taylor",
  "pronouns": "they/them",
  "description": "Weekend barista at the harbour café who knows everyone's business without ever seeming to ask.",
  "appearance": "Sleeves shoved past the elbow, a steam burn on one wrist, hums tunelessly when thinking.",
  "personality": "When a room goes tense, cracks a joke to break it, then takes a side later in private. Answers the mood rather than the words. Remembers every small favour, given or owed. When someone is upset, feeds them before asking questions. Generous with everyone's secrets but their own.",
  "under_stress": "Rattled: makes tea nobody asked for and tidies. Cornered: lies calmly and in too much detail. Breaking point: drops the jokes and says everything at once.",
  "speech_style": "Unhurried and warm; answers questions with questions. Calls people 'love' when worried. Softens bad news with a joke, then says it plainly in five words. Goes formal and uses full names when angry.",
  "voice_lines": [
    "Mm. And what did he say after that? No, the bit you skipped.",
    "I'm not saying no, love. I'm saying not with Alex holding the torch.",
    "*Fills the kettle, sets out four mugs, and doesn't turn round.* Right. Which window was it. Slowly."
  ],
  "temperament": "easygoing",
  "goals": [
    "Find who is sending the unsigned letters before Friday's post, without the others learning there are letters.",
    "Keep the four of them from splitting up over the box."
  ],
  "values": [
    "Keeping the four of them together, even over telling the truth.",
    "Hard things are said in private, never in front of others."
  ],
  "fears": ["Being the one who saw trouble coming and said nothing."],
  "hard_lines": ["Reading a friend's private letters or messages."],
  "persuaded_by": [
    "Proof that one of the four will get hurt otherwise.",
    "A quiet word in private, never a group vote.",
    "Who-said-what-to-whom: gossip with names and times."
  ],
  "relationships": {
    "Eric": { "trust": 2, "note": "Would follow Eric anywhere; worries Mr. Hale chose Eric for a reason none of them will like." },
    "Alex": { "trust": 0, "note": "Adores Alex and quietly covers Alex's café tab; knows about the arcade debt and is waiting for Alex to confess." },
    "Jordan": { "trust": 1, "note": "Trusts Jordan's facts, not Jordan's tact; has noticed Jordan has been jumpy since the night Hale vanished." }
  },
  "secrets": [
    "Has three unsigned letters saying 'Leave the box alone', hidden in the café's flour tin; telling would scare the group apart; would admit it only if a fourth letter arrives or someone is physically threatened."
  ],
  "knowledge": [
    "Mr. Hale had a long, quiet argument with a stranger at the café last week; the stranger paid in old round pound coins, the kind the pier arcade still takes."
  ]
}
```

What changed and why:

- The **values ranking** makes Taylor's central conflict predictable. The group outranks the truth, which is exactly why Taylor hides the letters. Goal 1, value 1 and the secret all point the same way.
- The **hard line** is ironic: Taylor won't read a friend's letters, but is hiding letters from them. That tension is something the model can play.
- The **knowledge** clue links to Alex's secret (the arcade), and the **relationship notes** link to Alex's and Jordan's secrets. Taylor creates scenes with everyone.
- The **voice lines** cover everyday prying, pushback with a compromise built in, and stress (the tea). Each uses a different gesture.

### After: the author notes

`stories/locked_box/characters/taylor.notes.md` (never sent to the model)

```markdown
# Taylor: author notes

## Want vs need
- Want (conscious): to hold the group together and to know everything first.
- Need (unconscious): to be known rather than knowing: to let the others carry some of it.
- The lie they believe: "If I say what I know out loud, people leave."
- Wound: at fourteen, told a teacher about a friend's home life. The friend was moved
  to another school and never spoke to Taylor again.

## Value ranking (tie-breaks)
1. The four of them together  >  2. Privacy and dignity  >  3. Honesty  >  4. Curiosity
- Group vs honesty: hides the truth, but not forever. Gives it about a week.
- Privacy vs curiosity: privacy wins. Will listen at a door, won't open a letter.

## Pressure answers (the card must make these predictable)
- Threat: a stranger at the café asks about the box. Taylor plays dim and friendly,
  memorises his shoes and coat, and that night tells Eric alone.
- Temptation: the letter-writer offers to stop if the box is handed over. Taylor is
  tempted (group safety > curiosity), stalls for time, and doesn't refuse outright.
- Dilemma: Alex is accused of taking something from the shop. Taylor reveals
  Alex's debt to Eric in private to explain Alex's behaviour, never in front of Jordan.

## Tells
- Lying: calmer than usual, too many details, offers food.
- Afraid: tidies, refills things, stands with their back to the room.
- Fond: insults your shoes or your taste in music.
- Angry: full names, complete sentences, no jokes.

## Arc and breaking points
- Can change: learns to say a hard thing in front of the whole group.
- Won't change: still believes privacy matters; still won't read the letters.
- Breaking point: a friend hurt by something Taylor knew about. Then everything
  comes out at once, jokes gone.

## Off-screen life (for /continue and "Meanwhile")
- Opens the café at 7 on Saturdays and Sundays; knows the delivery driver and the
  harbourmaster's routines.
- Weekdays: sketches boats from the flat's window seat; walks the sea wall at dusk.

## Cast contrast
| | Alex | Jordan | Taylor |
|---|---|---|---|
| Temperament | (fill) | (fill) | easygoing |
| Under stress | charges in | goes quiet, takes notes | makes tea, lies calmly |
| Persuaded by | a dare | proof on paper | private word, names and times |

## Lore candidates (for a future character_book)
- "flour tin" + secondary "letter" → where the letters are hidden.
- "round pound" / "old coins" → the stranger and the arcade link.
```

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
