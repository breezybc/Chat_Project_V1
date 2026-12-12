# Writing story packs

Each story is a folder under `stories/`. The app imports every pack when it starts and whenever you type `/reload`, so you can edit files while it's running.

```
stories/pitch_rivals/
  story.json          title, premise, narration voice, plot, narrator
  characters/*.json   one file per character
  style.md            the writing style, described in plain words
  examples/*.md       sample turns written in that style
  places.json         optional: places, the rooms inside them, and their doors
```

`stories/pitch_rivals` is a full working example.

## story.json

```json
{
  "title": "Pitch Rivals",
  "premise": "Two or three sentences that set up the story.",
  "narration": { "person": "third", "tense": "present" },
  "narrator": true,
  "relationships": { "track": true, "pace": "normal" },
  "supporting_cast": [
    { "name": "Coach Elena Reyes", "aliases": ["Coach", "Reyes"], "pronouns": "she/her", "description": "Head coach. Blunt; rewards leadership over flair." }
  ],
  "plot": {
    "outline": ["Where the story stands and what's in play."],
    "fixed_facts": [
      "Truths the story must never contradict.",
      { "text": "A private truth only some people know.", "known_by": ["Bonnie"], "keys": ["ankle", "limping"] }
    ]
  }
}
```

- **title** links the pack to its saved conversations. If you rename it, the app treats it as a new story; the old conversations keep the previous version.
- **narration.tense** is `present` ("Bonnie grins") or `past` ("Bonnie grinned"). Narration is always third person.
- **narrator** turns the optional Narrator on by default. `/narrator on|off` overrides it for one conversation.
- **plot.fixed_facts** are true in the story even when the characters don't know them, such as a hidden culprit or where a key is. The characters won't contradict them, but they can still be surprised by them.
  - A plain string is a **public fact**: every character and the narrator see it.
  - `{"text": ..., "known_by": [names]}` is a **private fact**. Only the people named see it in their prompt, marked "only Bonnie knows this". The narrator also sees it, under a heading that says never to reveal it and to show at most an outward sign (a wince, a phone turned face down). When the narrator speaks for a side character, it sees only that person's private facts.
  - `known_by` can name main characters, the user character and supporting cast members (aliases work). An unknown name stops the pack from loading.
  - Use it for truths the narrator must keep consistent but most of the cast mustn't know: an injury someone hides, who really did it. A small model repeats what's in its prompt, so a private fact keeps it out of the wrong mouths.
  - If the same truth is already in one character's `secrets`, that character sees it twice. That's fine for one fact. Don't let it build up into the same thing in many fields.
  - **keys** (optional, private facts only) are words that would give the fact away: `["ankle", "limping", "a limp", "favoring"]`. They turn on the **secret guard**:
    - If someone who knows the fact says a key out loud in front of someone who doesn't, the reply is regenerated once with a note about the slip. If the retry slips too, those sentences are cut. `/debug` shows each catch.
    - A key matches whole words and their endings: "ankle" catches "ankles", and "limp" wouldn't catch "blimp". Pick words with only the meaning you mean: "limp" would also catch "go limp", so Pitch Rivals uses "limping" and "a limp".
    - **Who counts as knowing:** the people in `known_by`, the people in `known_by` of another private fact with one of the same keys, and anyone who holds a memory that mentions a key (they learned it during play). So once Bonnie tells Eric about her ankle, it can be talked about in front of Eric.
    - **Not a slip:**
      - answering when someone else (you included) raised it in the last 8 messages, about the person it concerns: someone saying "my ankles" about their own doesn't raise it (Dec 8);
      - anything in narration: an outward sign, such as a wince or a glance at the tape, is how a secret should show;
      - "my ankle" from someone the fact isn't about, since they mean their own body.
    - A fact is about whoever its text names with "'s" ("**Bonnie's** right ankle"). From that person, "my ankle" in public is the secret itself, and is caught.
    - To guard what a character has only *noticed*, give them a short private fact of their own with the same keys. Use this sparingly: every card and fact that carries a detail makes the model use it more. Pitch Rivals did this for Maddie and Malik with Bonnie's ankle, and the ankle took over scenes and got attached to the wrong person. Now only Bonnie carries it. Anyone who learns it in play is tracked by memory.
    - A memory touching a private fact that nobody said out loud (a wince shown in narration) is known only by the people already in on it, plus the user if their own lines mention it.
- **agency** (default `true`) lets characters accept, negotiate or refuse what you propose. Set it to `false` to treat your narration as fact for everyone, as before.
- **intimacy** (default `"fade"`) decides how far sexual intimacy goes on the page, when the router reads a moment as intimate (making out, undressing, sex):
  - `"explicit"`: written on the page, in plain words.
  - `"fade"`: taken to the threshold, then a cut to later and the aftermath.
  - `"off"`: nothing sexual is described; affection stays at a look, a touch or a kiss.
  - **Python checks four things first** (`intimacy.py`), whatever the setting. If any fails, the turn gets the `"off"` treatment and the story moves on:
    - everyone in the scene has an `age` of 18 or more on their card (no age, no scene);
    - exactly two people are in the scene;
    - a side character isn't the one speaking;
    - nobody in the scene is still refusing a proposal about it (agency).
  - The prompt also tells the speaker not to derail the moment with an invented argument, and that either person can slow down or stop, in character. Your character's actions stay yours.
  - To have a second model write the explicit turns, set the environment variable `STORY_INTIMATE_MODEL` (for example `qwen3.5-9b-heretic-v2`). The Dec 7 tests found the stock model wrote them better, so it's off by default.
- **memory** (default `true`): when a scene ends, the story writes down what happened and who saw it, and each character's prompt gets the memories they know. Set it to `false` to turn it off. `/memories` shows what's stored.
- **relationships** (optional): `track` (default `true`) turns relationship tracking on. `pace` is `slow`, `normal` (the default) or `fast`, and sets how quickly feelings move. See [Relationships that change](#relationships-that-change).
- **character_state** (optional): `{"moods": true, "evolve": true, "initiative": true}`, all on by default. See [How characters change in a playthrough](#how-characters-change-in-a-playthrough-evolve-and-milestones).
  - `moods`: each character gets a mood from what just happened to them.
  - `evolve`: the engine keeps a change ledger and suggests changes for `/evolve`.
  - `initiative`: characters pick up aims from what they say, and on `/continue`, when nobody has anything to say, one may act on their aims, promises, memories or goals, including in Meanwhile cut-aways.
- **supporting_cast** (optional) lists side characters who live in the story but aren't played, such as a coach, a trainer or a best friend.
  - **Fields:** each has a `name`, optional `aliases` (other names the story uses for them), `pronouns`, a one-line `description`, and optionally `speech_style` and a couple of `voice_lines`. Names and aliases can't match a character's name or each other. Fill in `pronouns`; otherwise the model guesses from the name and the role, and can get it wrong (it once called Coach Reyes "he").
  - **In prompts:** they're listed in every prompt, so the characters know who they are.
  - **Talk while they're away:** a side character you haven't brought into the scene isn't mentioned at all; a reply that names them is regenerated, then the line is cut. Set `"talked_about_when_absent": true` on one to let the characters talk about them while they're away ("before Coach sees us"), as about the main characters. They still don't hear it, speak or get placed in the scene. Pitch Rivals sets it for Coach Reyes.
  - **Who speaks for them:** when you or a character talk to one of them ("Priya, back me up", "Coach, now or after film?"), the **Narrator** answers for them with a short beat and at most two lines. This works even with `/narrator off`, which only turns off narration beats.
  - **Main characters never voice them:** a main character's line tagged to one of them ('"Again!" Coach shouts.') is dropped.
  - **In your own narration:** you can narrate what side characters do or say in `*asterisks*`, and it stands as part of the world.
- **walk_ons** (optional) covers everyone else: one-off people nobody has named. See [Walk-ons](#walk-ons-one-off-people).

## Walk-ons: one-off people

When you or a character talk to someone who isn't in the cast or the supporting cast ("*Eric asks one of the defenders*", "hey, you with the camera"), the Narrator brings in a **walk-on** and answers for them.

```json
"walk_ons": {
  "roles": [
    {
      "role": "teammate",
      "pronouns": "she/her",
      "description": "A player outside the main cast. Hears all the locker-room gossip.",
      "speech_style": "Quick and gossipy; picks a side, then pretends she didn't.",
      "voice_lines": ["Okay, I didn't hear this from me, but...", "If Coach asks, I was stretching."],
      "cues": ["player", "defender", "keeper"],
      "names": ["Jess Alvarez", "Kayla Brooks", "Tori Nguyen"]
    }
  ],
  "hooks": [
    "A U-23 national-team scout is supposed to be at the Duke game, and nobody knows who invited them."
  ]
}
```

How it works:
1. **Picking a role:** the router picks the closest **role** for the person spoken to. **cues** are words that point at a role ("defender", "keeper" for a teammate). When your message contains one, the router is told which role it suggests, and the cue wins if the router picks a different role. Without cues, a small model often misses that "one of the defenders" means "teammate". Keep each cue specific to one role.
2. **Naming them:** the engine names them from that role's **names** pool. If your message used a name ("Lena, got a second?"), it uses that name instead. Names can't clash with the cast or the supporting cast.
3. **Their first lines:** the narrator introduces them with their name and one visible detail, and speaks for them in the role's **speech_style**, using its **voice_lines** as samples.
4. **Hooks:** a brand-new walk-on is offered the next unused **hook**, which they may let slip if it fits what was asked. A hook counts as used once a reply repeats enough of its key words, and it's never offered again. A hook the walk-on didn't use stays available.
5. **Remembering them:** they stay the same person. Talk to them by name later ("Jess, what did you mean?") and the narrator speaks for the same Jess, as with a supporting character. For 12 messages after they speak, you can also reach them without their name ("the defender from earlier"). Their lines are saved with their name, role and any hook, so `/undo` forgets them and puts the hook back, and `/fork` keeps them.
6. **Main characters never voice them**, just like supporting characters.

If a role's name pool runs out, the turn ends with a notice to add more names.

### Writing walk-ons that move the plot

A walk-on gets one or two lines, so every line has to carry something. Write roles and hooks with that in mind.

- **Roles are vantage points, not people.** Choose roles that **see something the main cast doesn't**:
  - the student trainer sees who limps;
  - the camera operator knows what Dana wants to catch;
  - the football player hears what Malik won't say.
  
  A role whose description says what it can see gives the model something to work with. "A fan" alone gives it nothing.
- **Give each role an angle on the main conflict.** "Picks a side, then pretends she didn't" gives a teammate a reason to talk about the feud. Without an angle, walk-ons answer politely and say nothing.
- **Voice lines show a voice, not a script.** The narrator sees them as lines the person has already said. A walk-on has little else to go on, and the small model copied them word for word when they were labelled samples. The echo guard regenerates any copy, even one buried inside a longer sentence. Aim for:
  - three lines per role, each in a different mood: gossip, nerves, a joke;
  - short lines (walk-ons are brief) in plain everyday words;
  - lines that don't belong to a particular scene, since walk-ons turn up anywhere;
  - no main character's pet phrases.
- **Hooks are where the plot moves.** Each hook is one piece of news or a rumor that creates pressure without resolving anything:
  - something coming ("a scout at the Duke game");
  - something being watched or scored ("Coach is grading the two captains as a pair on Friday");
  - something that forces rivals to work together ("Volta will only use takes where both of them land the trick"). In a relationship story these drive the most change, because they create events like `teamed_up` and `beat_fairly`;
  - something odd ("Malik took a call in the parking lot").
  
  Make each one concrete, with a name, a place or a time, so the main characters have something to react to and argue about. Keep hooks consistent with `plot.fixed_facts`.
- **Mind your secrets.** A hook that points at a main character's secret, like the sketchbook on the bus, moves that thread toward discovery. That's fine if you want pressure on it, but never write a hook that *reveals* the secret outright. A walk-on spilling it would take the reveal away from the characters.
- **Order hooks by when you want them.** They're used in order, so put the gentle ones first and the sharper ones later.
- **Name pools fit the setting.** Give 4 to 8 names per role, varied, with no two sharing a first name with each other or with the cast. A walk-on can be called by their first name later.
- **Promote anyone who keeps coming back.** If a walk-on becomes important, move them into `supporting_cast` with their own description and lines, and write voice lines in their own voice.

## places.json: rooms and doors (optional)

Characters only hear what's said in their room, unless someone calls out, texts or phones them (see [PERCEPTION.md](PERCEPTION.md)). A `places.json` tells the engine which rooms a place has, what people call them, and which have doors:

```json
{"places": [
  {"name": "Apartment", "aliases": ["the apartment", "the flat"]},
  {"name": "Bedroom 1", "inside": "Apartment", "owner": "Bonnie", "aliases": ["Bonnie's room"], "door": "open"},
  {"name": "Bedroom 2", "inside": "Apartment", "owner": "Maddie", "door": "closed"},
  {"name": "Kitchen", "inside": "Apartment"},
  {"name": "Living Room", "inside": "Apartment", "aliases": ["the lounge"]}
]}
```

- **name** is the place's own name, without `/`. Its full label is its path through `inside`: `Apartment / Bedroom 1`. That's what `/scene` shows and the engine stores.
- **inside** is the place it's in, by name. It must be in the file, and places can't be inside each other in a loop.
- **aliases** are other words for it. **owner** (a character or supporting character) makes `my room` from them, and `Bonnie's room` or `her room` about them, mean it.
- **door** is the door's default state, `open` or `closed`. Leave it out for a room with no door (open plan). The narration opens and closes doors as the story goes.
- **seats** (a car, `"kind": "car"`) lists its seats by row: `{"front": ["driver", "passenger"], "back": ["back left", "back right"]}`. Without it, a car (or any place with a car word in its name, like "Eric's Car") has a driver and a passenger in front and three seats in the back. The engine seats people from the narration ("*Bonnie takes the wheel*", "*slides into the back*", "Shotgun!", "next to Eric"); "*Maddie decides where to sit*" has her pick one of the free seats. Only people in the same row can touch; a reply with a touch across rows is regenerated once, then the line is cut.
- **default_for** names kinds this place is the default for: `["hotel"]` on the Miami Beach EDITION makes "a hotel", "the hotel" and "our hotel" mean it, unless the scene is already at another hotel.
- **events** names the events held at a place: `["practice", "scrimmage", "home opener"]` on Cobb Stadium makes "*Friday, the scrimmage.*" a scene there. An event is never a place of its own: with no place holding it, the scene stays where Eric is. Likewise a spot in a room ("the kitchen exit"), a person ("the defender") or words tagged onto a name ("the balcony overlooking the bay") never become a new place (Eric, Dec 10).
- **A hotel** (`"kind": "hotel"`) is too big to hear across: from another room only a shout or a text gets through, and listening in works only from the hallway at a room's door.
- Once a building lists its rooms, a room it doesn't list (`the hallway`) is stored as the building, so that person's room counts as unknown: they hear calls and noises, not normal talk.
- The other fields from [LORE_PLACES.md](LORE_PLACES.md) (`kind`, `summary`, `details`, `regulars`, `story_use`) are accepted and kept, but nothing uses them yet (ROADMAP task 11).
- Without a `places.json`, rooms come from the labels in the narration, and any room can have a door.

## Characters

```json
{
  "name": "Maddie",
  "pronouns": "",
  "age": 21,
  "description": "One line on who they are.",
  "appearance": "2 or 3 visible details the narration can reuse.",
  "personality": "How they think and behave. Required.",
  "under_stress": "Rattled: ... Cornered: ... Breaking point: ...",
  "speech_style": "How they talk.",
  "voice_lines": ["2 or 3 sample lines in their voice. Samples, not script."],
  "goals": ["What they want. Goals drive the decisions they make on their own."],
  "secrets": ["What they hide. Revealed only when the story gives a strong reason."],
  "knowledge": ["Things they know that others may not."],

  "temperament": "stubborn",
  "values": ["What they care about."],
  "fears": ["What they want to avoid."],
  "hard_lines": ["Things they will never agree to."],
  "persuaded_by": ["What tends to change their mind: evidence, loyalty, a dare..."],
  "arc": {
    "can_change": ["What the story may change about them, such as learning to ask for help"],
    "wont_change": ["What it never will, such as their sense of humor"]
  },
  "relationships": {
    "Eric": { "trust": 1, "familiarity": 10, "note": "Trusts Eric's numbers more than Bonnie's word." },
    "Bonnie": { "trust": -1, "warmth": -1, "respect": 2, "familiarity": 85, "note": "Rivals since freshman preseason; respects her game, trusts her not at all." }
  }
}
```

Exactly one character has `"is_user": true`; that's you. Only `name` and `personality` are required.

Fill in `pronouns` for every character, yours included; otherwise the model guesses and may switch between replies. `age` (a whole number) isn't sent to the model; it only decides whether an intimate scene can open (see **intimacy** above), so write the age into `description` too if it matters to the story. Good goals give characters something to do when you're quiet: "Find out who sent the letters" drives more story than "Be curious."

**arc** (optional) is what the story may change about the character and what it never will. Take it from the arc in your notes. It's never sent with a turn. The scene review watches for the `can_change` lines, and a suggested change that contradicts a `wont_change` line is dropped before you see it. Keep each line short, and keep secrets out of it: a detail that appears in more places gets raised more.

**voice_lines** are the strongest lever for keeping characters from sounding alike on a small model. The model is told to match their rhythm and attitude but never reuse them, and a reply that copies one is regenerated, so write lines that show a voice rather than lines you want said. **under_stress** is used when the character is scared, cornered or hurt, instead of generic bravery. **appearance** also goes into the narrator's cast list. For your own character only `appearance` is used; the model never writes your lines or feelings.

### Echo guard

Every reply is checked against the last 8 messages and the speaker's own voice lines. A reply that repeats an earlier line (most of a message, a sentence of 4 or more words, or the same opening line as a recent reply) is regenerated once with the copied lines named. If the retry copies too, the copied sentences are cut and the rest is kept. Short common openers ("Yeah.", "Seriously?") are allowed to repeat. Turn on `/debug` to see each catch.

Narration that decides how your character reacts or feels ("Eric flinches", "Eric's flustered face") is handled the same way: one regeneration, then the sentence is cut. A reaction you narrated yourself may be restated.

### Reply clean-up

Before a reply is trimmed and saved, `reply_cleanup.py` fixes the model's formatting slips. Narration written without asterisks next to quoted speech, or inside quotation marks, becomes narration; speech tags ("she says") stay with their quote. Lines the reply gives to another character or to you ('"Deal," Eric says.') are dropped. Narration a character writes in the first person ("*I roll my shoulders*") is rewritten in the third person (`third_person.py`): "Maddie rolls her shoulders". The pronouns come from the `pronouns` field on each card, so fill it in. Without it the engine uses they/them, and switches back to the character's name whenever someone else has just been mentioned. After trimming, a dangling tag (`"Fine," she`) is cut and the quote closed, a lone lead-in ("Besides,") is dropped, and so is a speech tag whose quote was cut ("Coach Reyes says." on its own). This works best when your example turns keep narration in *asterisks* and speech in "quotes", so the model copies that habit.

### How characters decide

The second group of fields decides how a character reacts when you propose something that's theirs to choose. Everyday suggestions ("let's get food") are simply accepted. For serious ones, each character ends up at one of four resistance levels:

| Level | Behaviour | How to change their mind |
|---|---|---|
| None | Agrees | - |
| Low | Hesitates, may suggest a compromise | Almost any fair point, or accepting their compromise |
| Medium | Pushes back | A convincing argument that answers their concern |
| High | Firmly refuses: it conflicts with a value or hard line | Not in the short term |

- **values, fears, goals** decide whether a proposal suits them. The model rates this, and the rest is plain arithmetic in `agency.py`.
- **hard_lines** go straight to high. Keep them few and specific ("Breaking the law in a way that could get anyone arrested"), or the character refuses everything.
- **temperament** is `easygoing`, `steady` (the default) or `stubborn`, and shifts every reaction one level.
- **relationships.trust** runs from -2 to 2, and is how much they trust that character's proposals. **note** describes the relationship and shapes how they talk to that character.
- **persuaded_by** tells the model which arguments count as convincing for this character.

After two unsuccessful attempts, a low or medium position becomes firm. Every position softens one level after about 20 messages, after the story skips ahead three days, or when the situation behind it changes.

Positions only show through what the characters say and do. `/debug` shows each decision check as it happens, and `/decisions` lists where everyone stands.

### Relationships that change

A relationship entry sets where a relationship starts. The story moves it from there. All fields except `note` are optional:

| Field | Range | Meaning |
|---|---|---|
| `trust` | -2 to 2 | Can rely on them and believe them. Used when deciding on their proposals |
| `warmth` | -2 to 2 | Liking, affection |
| `respect` | -2 to 2 | Rates their ability or strength. At ±2, their arguments count for more or less |
| `attraction` | -2 to 2 | Romantic interest. **Tracked only if the entry sets it**, even to 0, so romance stays opt-in per pair |
| `familiarity` | 0 to 100 | How well they know each other. Default 40 when the entry exists, 0 for someone with no entry. Feelings can't rise past familiarity + 20, so strangers don't become close in a day |
| `tension` | 0 to 100 | Heat between them right now. Usually left at 0; it rises after conflict and fades by itself |

After each batch of replies, one model call labels what happened between people (helped, mocked, kept a secret, humiliated in public…), and the engine works out the changes. Characters who saw something happen in public change their view too, at half strength. Being won over fairly raises trust; being pressured into agreeing costs it. Each character's prompt gets a short "feelings right now" summary in words, never numbers. `/relationships [name]` shows the current state, and `/debug` shows each change as it happens. Only the AI characters' feelings are tracked, never yours.

### Editing cards: inbox, changes, /add, /bake and /evolve

There are two layers:

- **The card file** is the character as you designed them, and is where every new playthrough starts. You change it with the inbox, hand edits and `/bake`.
- **A playthrough's copy** (Eric, Dec 11): when a playthrough starts, it copies every card. From then on it changes only with what happens in it and what you do in it (`/evolve`, `/add`, `/bake <name>: <change>`, `/card edit`), and editing the card file doesn't reach it until you type `/card update <name>` there (see "Card or playthrough", below).

Every card can have two extra keys. The fields you wrote stay as they are (the baseline), and edits are applied on top of them each time the pack loads:

```json
"inbox": [
  "Terrified of deep water since a rafting trip flipped when she was 12"
],
"changes": [
  {
    "id": 1,
    "by": "user",
    "pinned": true,
    "field": "fears",
    "action": "add",
    "text": "Deep water, since a rafting trip flipped when she was 12.",
    "reason": "your note: \"Terrified of deep water since a rafting trip flipped when she was 12\"",
    "date": "2026-12-05"
  },
  {
    "id": 2,
    "by": "engine",
    "pinned": false,
    "field": "relationships.Maddie",
    "action": "replace",
    "old": "can't stop watching her.",
    "text": "can't stop watching her, and has started saying so in private.",
    "reason": "Praised Maddie after the Duke match and again on the bus home.",
    "date": "2026-12-05"
  }
]
```

**inbox**: write notes in your own words, then `/reload`. The model files each note into the right field and rewrites it in card style, then shows you the result. You choose (a)ccept, (e)dit the text, (r)eject (drops the note) or (k)eep it in the inbox for later. Accepted notes become changes and leave the inbox. `/add Bonnie: <note>` does the same for one note without editing the file. Once a story has started, `/add` first asks where the change goes: (c)ard, for every playthrough, or (p)laythrough, for this one only (see [Card or playthrough](#card-or-playthrough-where-a-change-belongs)).

**changes**: one entry per edit, applied in order.

| Key | Meaning |
|---|---|
| `by` | `user` for your changes, `engine` for ones the engine wrote (a playthrough's changes taken in by `/bake`). **This is how your changes are marked.** |
| `pinned` | Defaults to true for yours. `/evolve` can't reword or remove pinned text. Set it to `false` if you want the engine free to revise one |
| `field` | `personality`, `speech_style`, `description`, `goals`, `values`, `fears`, `hard_lines`, `persuaded_by`, `secrets`, `knowledge`, or `relationships.<Name>` (that relationship's note; add `"trust": -2..2` to change trust too) |
| `action` | `add` appends a sentence or list item; `replace` swaps `old` for `text`; `remove` deletes `old` |
| `old` | For `replace` and `remove`: the exact text, as it currently reads in the card |
| `reason`, `date`, `id` | A record of why and when, filled in for you |

- **Only current changes are kept.** A new change that rewrites or removes text an earlier change put in updates that earlier entry (new text, author, reason and date) instead of being added after it. Removing text a change added deletes that entry. So each piece of text has at most one entry, showing its latest version.
- **Writing a change by hand:** only `field` and `text` are needed, and it counts as yours.
- **Taking a change back:** delete its entry and `/reload`. Your written fields weren't altered, so nothing else moves.
- **Changes that no longer fit:** if you edit the written fields so a change's `old` text is gone, that change is skipped and the app prints a warning on load.

**When edits take effect:** from the next message, in **every** conversation of this story, because they live in the card file. `/undo` doesn't remove them.

The app also gives the edited card's size after each edit, and warns above about 5,500 characters.

**"pinned"**: an optional top-level list of text `/evolve` may never reword or remove, on top of your pinned changes. You can add your own written sentences to it.

**/bake <name>** folds the card's change list into its written fields, so the file reads as the character is now:

- It shows each field before and after, and asks before writing.
- It clears `changes`, keeps `inbox`, and moves the text of pinned changes into `"pinned"`, so `/evolve` still can't touch it.
- What the model sees doesn't change.
- If any change no longer fits, it stops and lists them, so nothing is dropped unseen.
- The old file is saved as `<name>.json.bak`. Your original wording is then only in that backup and in git, so commit first if you want to keep it.

**/bake <name> playthrough** also folds in how the character has developed in this playthrough. New playthroughs of the story then start from that version, so use it only when you want that to be the official character. Playthroughs already started keep their own copy (`/card update <name>` takes it in).

**/bake <name>: <change>** changes another character in **this playthrough only**, from the next message on, for example `/bake Bonnie: admits Maddie is faster over 40 yards`.

- The change is filed into the right field like `/add`, and you approve it.
- It's pinned, so the engine's suggestions can't reword it.
- `/undo` of your last turn takes it back, and the card file isn't touched.
- Your own character can't be changed this way, since you decide who they are as you write.

### How characters change in a playthrough: /evolve and milestones

**/evolve [name]** reviews the story and suggests up to 3 changes per character (or only the one you name). You accept, edit or reject each one. It reads:

- the last 40 messages;
- the most important memories the character knows;
- the card as you wrote it, so the character doesn't drift into someone blander.

Each change must name what happened in the story to cause it. It never changes `description`, `appearance` or pinned text. With fewer than 20 messages of story, it warns that it may read too much into one scene.

Accepted changes belong to **this playthrough only**:

- They apply from the next message, on top of this playthrough's copy of the card. A later edit to the card file doesn't reach it unless you take it in with `/card update <name>`; these changes then stay on top.
- Other playthroughs and the card file are unchanged.
- They're tied to the newest message when you accepted them, so `/undo` of that turn, or `/retry` of that batch, takes them back. `/fork` copies them.
- As in the card file, a later change to the same text updates the earlier entry instead of adding another.

**Milestones.** At a time skip or the end of a chapter (when memory writes a chapter summary), the app offers a review after the batch finishes: answer `y` to run `/evolve` for everyone, or `n` to skip. It only offers once at least 20 messages have passed since the last review. `/milestones off` stops the offers for this conversation. With `character_state.evolve` on (the default), the offer appears only when suggested changes are waiting (below).

**The automatic system (built Dec 8).** The engine watches how each character changes, and `/evolve` approves what it suggests:

1. **Noticed.** When a scene ends, one review reads it and reports any character who starts on one of their `arc.can_change` lines, or changes in another lasting way, with the words that show it. A quote only counts if it's the character's own words or narration that names them. A character's view of someone (trust, warmth or respect) moving by 10 or more in one scene is noticed too, as "Warming to Maddie" or "Trusting Malik less".
2. **Confirmed.** The same change in a second scene, on another day or at another place, confirms it. The character's prompt then lists it as changing lately, not settled, so they start acting on it.
3. **Suggested.** At a milestone, or once 3 confirmed changes wait, the engine suggests card changes for that character from the confirmed ones and the quotes behind them. Anything that contradicts `arc.wont_change` is dropped. You're told "[Bonnie: 2 suggested changes from how Bonnie has been changing wait for /evolve Bonnie.]"
4. **Approved.** `/evolve Bonnie` shows each suggestion with the scenes behind it: (a)ccept, (e)dit, (r)eject or leave it for (l)ater. Accepted ones become this playthrough's changes, as above. Rejected ones come back only with new evidence. With nothing waiting, `/evolve` suggests from the confirmed changes, or reads the story as before when there are none.

All of it is saved with each message, so `/undo`, `/retry` and `/fork` keep it exact.

- **Mood.** After each batch, a character can get a mood from what just happened: stung when mocked, triumphant after a fair win, rattled when a rival impresses, or what the narration shows ("Bonnie slams her locker shut"). It costs no extra model call, shows only in that character's own prompt, fades over about 10 messages or with a change of place, and a new story day clears it. Your own narration never decides how someone else feels.
- **Aims.** When a character says what they're set on ("I'm going to win trivia night"), the scene review records it as their aim for up to 4 story days. It shows in their prompt.
- **Initiative.** Each character has reasons to act: their aim, promises they made or are waiting on, an important recent memory, and their goals. Nothing extra happens on your own turns. When you type `/continue` and nobody has anything to say about what just happened, the router can pick one character with a reason to act:
  - someone with you takes the lead and brings it up or does something about it;
  - someone away gets a cut-away, "[Meanwhile, at the cafe...]", one batch shown in full. Only the people there know what happened. It happens at most twice a story day and 3 of your turns apart. `/meanwhile off` stops cut-aways for this conversation.
- **`/state [name]`** shows each character's mood, aim and changes in progress. **`/changes <name>`** shows the change ledger with the quotes and days behind each entry.

**/card <name>** shows the character as they are in this playthrough, with pinned text marked, and lists this playthrough's changes and the reason for each. Changes you wrote are marked `[yours, pinned]`.

### Card or playthrough: where a change belongs

There are two layers, and every change goes into one of them:

| | The card file (`characters/<name>.json`) | This playthrough |
|---|---|---|
| What it is | Who the character is at the start of **every new** playthrough | Its own copy of the card, taken when it started, and how they've developed in **this** one |
| How you change it | Edit the file or its inbox, then `/reload`; `/bake` | `/evolve`, `/add`, `/bake <name>: <change>`, `/card edit <name>`; `/card update <name>` takes in the card file's edits |
| Where it's stored | The card's `changes` list (or its written fields, after `/bake`) | The database, with this playthrough |
| `/undo` | Doesn't touch it | Takes back the changes with the turn they hang off (not `/card update`, or what `/card edit` puts in the copy itself) |
| Other playthroughs | New ones start from it; running ones only with `/card update` | Never see it |

- **Use the card** for who the character *is* at the start of any story: a habit you forgot, a fact about their past, a fix to how they talk. Then `/card update <name>` in any playthrough already running that should have it too.
- **Use the playthrough** for what *happened* here, or for trying a different version of someone in this playthrough only: Maddie and Bonnie becoming friends, a grudge, a secret shared, a Bonnie who's a year older.
- **When one playthrough's version should become the official character,** `/bake <name> playthrough` writes it into the card. That playthrough keeps working, since its changes are already there and aren't applied twice. New playthroughs then start from the new version.

**/card edit <name>** writes the character as they are in this playthrough to a file (`data/card_edits/playthrough_<id>/<name>.json`, opened in your editor on Windows). Edit and save it, press Enter, check what changed and answer `y`. Text fields, lists, relationship notes and trust become changes made in this playthrough: pinned as yours, from the next message on, and `/undo` of your last turn takes them back (before turn 1, they're how the character starts). Everything else (age, routine, arc, details, a relationship's warmth or respect) goes into this playthrough's copy of the card, which `/undo` doesn't change. The name can't be changed. Your own character can be edited too; that goes into the copy.

**/card update <name>** lists each field where the card file now differs from this playthrough's copy, with both versions, and you take each in with (y)es, leave it with (n)o, or take (a)ll the rest. This playthrough's own changes stay on top; if one no longer fits, a warning says so and it's skipped. Starting relationship values taken in move this playthrough's current values by the same amount, because what happened in the story is stored as a difference from the card.

**/reload** re-reads every pack (and sorts any inbox notes). New playthroughs start from the cards as they now are. For this playthrough it lists:

- characters new to the story (this playthrough gets a copy of their card now) or no longer in it;
- each card that now differs from this playthrough's copy, and the fields ("Maddie's card differs from this playthrough's copy (personality): /card update Maddie takes it in.");
- whether `story.json` changed. The story file isn't copied: its edits apply to every playthrough from the next message.

Playthroughs saved before Dec 11 copy the cards as they are the first time they're opened.

## style.md

Describe the style in plain words: sentence length, pace, how much description, the tone of the humour, how dialogue sounds. A short list of concrete traits works better than adjectives like "engaging" or "immersive". Naming an author is fine, but the example turns teach the style more reliably than the name.

## Example turns (where the style is trained)

Each example file is one turn by one character, written exactly the way you want the model to write:

```
---
speaker: Bonnie
focus: action
intensity: high
context: A tall bookshelf starts to topple toward the group.
---
*The shelf groans, tips, and Bonnie is already moving...*
"Get out from under it!"
```

- **focus** is `dialogue`, `action` or `mixed`, and **intensity** is `low`, `medium` or `high`. The router rates every moment with these same labels, and the app shows the character the one example that matches best, so give each kind of moment you care about an example.
- **context** is one line saying what happened just before.
- **speaker** (optional) is the character whose voice the example shows. A character is shown their own examples first, then ones with no speaker, and another character's only if there's nothing else, because a small model copies the voice it's shown: Bonnie's "babe" and "literally" would leak into Maddie's lines. With a speaker on every example, give each character one example per focus (dialogue, action, mixed). Pitch Rivals does this with three each, at different intensities.
- Use `*asterisks*` for narration and quotation marks for speech, in the story's tense.
- Keep each example the length you want that kind of turn to be. The model copies length as much as it copies style.
- Write original text. Don't paste passages from published books, especially into a public repository.

### A quick loop for tuning the style

1. Play until you reach a moment you don't like.
2. Edit `style.md` or an example (or add one).
3. Type `/reload`, then `/retry`. The same moment is regenerated with the new style.

`/debug` shows how the router rated the moment and which example each character was given (`[example for Maddie: maddie_trivia_scoresheet]`). `/length` forces a tier when you want to test a specific example.

## Checking a pack

If a pack has a problem (invalid JSON, no user character, an unknown focus), the app says which file and what's wrong when it starts or reloads, and keeps loading the other packs.

A key the loader doesn't know, in `story.json`, a card, a card's `relationships` entry, an example's header or a place in `places.json`, is ignored with a warning that guesses what you meant:

```
[Story pack warning (Pitch Rivals): maddie.json: unknown key 'goal' is ignored. Did you mean 'goals'?]
```

Keys starting with `_` (`"_comment": "..."`) are treated as comments and never warned about.
