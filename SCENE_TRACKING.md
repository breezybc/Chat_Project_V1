# Scene tracking and dynamic routing

## Responsibilities

- `scene_manager.py` tracks each character's `location` and `participation`.
- `presence.py` answers questions about that record in plain Python: which recorded place a string means, and who is here, silent, unavailable, elsewhere or unplaced (Dec 7 evening).
- `perception.py` decides, for each message, who heard it, saw it, caught a noise, or got nothing, from where everyone is and how it was delivered (Dec 7 late evening; see [PERCEPTION.md](PERCEPTION.md)). `places.py` answers questions about a pack's rooms and doors.
- `turn_router.py` chooses the next speaker from the candidates supplied by the scene manager: the model reads the moment, Python picks.
- `conversation.py` coordinates message generation, scene updates, routing, undo, retry, and continuation.
- `storage.py` saves every message together with the scene state after it, so reloading or undoing restores the scene exactly.

The scene manager does not decide who speaks. The router does not edit locations.

## Character state

Each character has two independent properties:

- `location`: a concise room/place label, or `null` when not established.
- `participation`: `available`, `unavailable`, or `silent`.

`available` characters in the user's active location can be selected normally. A character in another location, with no location, or marked `silent`, can be selected only when the latest user message directly calls on them. `unavailable` characters cannot be selected until their state changes.

### What "no location" means (changed Dec 7)

`null` means "not established". It counts as present only while the user character's own location is also unknown: at the start of a story, everyone is in that one unestablished scene, so the group-chat behaviour holds until the story places someone.

Once the user is somewhere, a character with no location is **not** in the user's scene. They can still answer when called by name, and they come into the scene when:

- they answer a direct call (whoever speaks in a scene is in it from then on);
- the narration shows them there (`*Malik tosses me a bottle.*`);
- they arrive (`*Bonnie walks in.*`).

A character gets no location when they leave without a destination (`*Bonnie leaves the room while Maddie is sleeping.*`, whoever narrates it) or when a time skip can't place them plausibly (below). Someone asleep is `unavailable`: they stay where they are, can't be called until the narration wakes them, and don't hear what's said. When the user's location is first set (`*I walk into the cafe.*`), only the people the message names are placed (Eric, Dec 9, error 49): "we", "everyone" or "both of them" with no names bring nobody else, since nobody is with the user yet.

**Scene headers.** A user message that opens with a header (`*Late afternoon at Cobb Stadium.*`, `*After practice, the training room.*`, `*Saturday, the home opener.*`) moves the user there even when the model only says "present, here" or nothing, which is what qwen3.5:9b does with headers. A header's first sentence is only time phrases and place phrases separated by commas; a clause (`*In the tunnel, Dana holds up her phone: …*`) makes it an ordinary beat, with one exception below. The characters the message names come along (not `without Jordan` or `Taylor texts…`); when it names nobody, `both of them`, `they` or `everyone` brings the people who were with the user before the message, even when the user's own "I head to the tunnel" already moved them. Nobody else follows the user to a new place.

- **What a header's place can be (Dec 9).** A place part that opens with where (`at the Rat`, `back in Miami`, `In the tunnel`, any case) is a place. Without "at" or "in", it must end in a place or an event the story treats as one (`the film room`, `the home opener`, `the Volta shoot`) or carry a name (`Hecht` after a time). So `*The lights flicker.*`, `*Rain.*`, `*Back with the group.*` and `*Finally, the whistle.*` are beats: each used to move Eric to a made-up place of that name, away from everyone. A bare "Back" is never a place (`*Monday, back in Miami.*` used to give one called "Back"). Openers that name no place (`In the meantime`, `At last`, `At the break`, `In silence`) and `Meanwhile`, a cut-away, make the sentence a beat.
- **A beat that opens with a known place (Dec 9).** From the user, a beat that opens with "in", "at" or "inside" and a place the story knows (on record now, or in `places.json`) puts the user there like a header: `*In the tunnel, Dana Kim holds up her phone: …*` right after Bonnie headed for the tunnel. Live (dec9a), that beat left Eric on the pitch and Bonnie missed the next nine turns. Only the opening phrase counts as the place, not one the rest of the sentence names. It doesn't apply to another room of the building the user is in (`*In the kitchen, the kettle whistles.*` from the living room is what they hear), to a spot (`at the counter`), or to a place nobody has been to yet. A weekday at the start of a header is a time skip, like `next morning` or `that night`, except in a story's first message, which only sets the scene. A header no longer unplaces anyone: see "Time skips" below.

**Python fallbacks for what the model leaves out** (from the Dec 7 live probe): a move with no `place` takes its destination from the event's own words (`walk into the kitchen`, `drag him out to the parking lot`, and since Dec 9 `turns to head for the tunnel`, `sets off for the library`), and a room keeps its building (`Apartment / Kitchen`); a leave toward the door or the window isn't a leave; and someone the narration says is asleep (`Maddie, who's out cold`, `while Jordan sleeps`) is marked unavailable when no event says otherwise.

**Fixes from the Dec 9 live round (dec9a):**

- **Out of a group or a spot isn't leaving.** "*Maddie steps out of the huddle*" (read as a leave) took her out of the small-sided game for six turns. Stepping out of the huddle, the line, the circle, the drill or the frame, with nothing after it that goes out or away, keeps them in the scene. Spots on a pitch (the huddle, the touchline, the box, the corner flag, the bench) are spots in the scene, like the door or the window.
- **A guessed place gives way.** Someone a time skip only guessed somewhere else ("probably Bonnie's Apartment") whom the narration shows here (`*Bonnie's pass is perfect*` at the Volta shoot) is here. A place a message showed still isn't overridden by "present". Naming someone guessed elsewhere also makes the scene call run.
- **An opening in a building puts the user in the room everyone is in.** `*Thursday night at my apartment. Bonnie, Maddie and Malik are in the living room…*` left Eric in "Eric's Apartment" with the room unknown, so he only heard them as noise and `/continue` found nobody with him. When the user's own message puts them in a building and the others in exactly one room of it, the user is there too. Not a bedroom, bathroom, closet or spare room, not a room someone owns (`*Maddie is in her room.*`), and not when the others are in two rooms.

Why: under the old rule ("no location = present"), anyone unplaced followed the user into every new scene. After a time skip, that put the whole cast in the next scene; memories credited people who weren't there (error 14); and in error 21 Malik counted as present only because he had never been placed.

Saved threads keep working. A snapshot saved before Dec 7 has no `version`, and loading it puts each unplaced character where the user was, which is what the old rule meant. Undo, retry and fork still restore snapshots exactly. Snapshots are now version 3 (rooms and doors, below); a version 2 snapshot, or an older one, loads without rooms, so its buildings stay one room each.

## Place labels and presence (Python only, Dec 7 evening)

**One place, one label.** Every place string, from the model, a header or `/continue <place>`, goes through `presence.py` before it's stored or compared:
- **Normalized:** case, curly apostrophes, `&`, punctuation and a leading article don't matter (`The Rat` = `the rat.`).
- **Matched against every recorded label** (`match_place`), in three tiers:
  1. the same words;
  2. the same place: a bare room name gives the full label (`locker room` gives `Cobb Stadium / Locker Room`), and a building gives the recorded words;
  3. the main word: `the stadium` gives `Cobb Stadium`. The word must be the label's last real word (`the park` is not `Park Street Café`), and a possessive must match (`home` is never `Bonnie's Home`).
- **Two rooms with the same name:** the one in the scene's building wins; otherwise nothing matches.
- **A new place is tidied** (`tidy_label`): `the parking lot` becomes `Parking Lot`, and `The Rat` and `Volta shoot` stay as written. A room inside a recorded place keeps the recorded building (`Cobb Stadium / Tunnel`).

**Presence.** `presence(scene_state, user, focus_location)` gives each character a status, and `SceneManager.eligible_characters`, `perceivers()` and `memory.present_at` all read it:

| Status | In the scene | Perceives | Speaks | Can be called by name |
|---|---|---|---|---|
| here | yes | yes | yes | yes |
| silent | yes | yes | no | yes (not off-screen) |
| unavailable | | no | no | no |
| elsewhere | no | no | no | yes (not off-screen) |
| unplaced | no | no | no | yes (not off-screen) |

- It works on any saved scene state, so who perceived a past message comes from the snapshot saved with it. Relationship witnesses use this.
- Presence is not perception: a whisper, someone asleep in the room, a shout from next door. `perception.py` handles those (next section).
- The offline suite runs over these changes since Dec 7 late evening (ROADMAP task 16, step 1). Their own tests are still to write (task 16, step 2).

## Rooms, doors and perception (Dec 7 late evening)

How perception decides who perceived each message is in [PERCEPTION.md](PERCEPTION.md). What the scene manager adds for it:
- **Rooms.** A location `Building / Room` is a room. Two labels are the same room only when every part matches (`perception.same_room`). A building alone (`Apartment`) means the room is unknown: that person hears calls and noises from the rooms, not normal talk. When the narration shows someone whose room is unknown in a room, the scene call runs to place them there.
- **Doors** are in the snapshot's `"rooms"`: `{"Apartment / Bedroom 1": {"door": "closed"}}`. Python reads door changes from the narration (`closes the door`, `slams Bedroom 1's door`, `eases the door shut behind her`), with no model call. A sentence that names the room's door changes that door; otherwise it's the actor's room, or the room they just left. "Doesn't close the door" changes nothing. Closing a door moves nobody. In a house or an apartment, an open door lets the next room overhear normal talk word for word, and a closed one keeps it in (Eric, Dec 8; PERCEPTION.md).
- **Eavesdropping.** `presses his ear to Bedroom 1's door`, `listens at the door` or `eavesdrops` gives that character `"listening"` (the room). They stand outside that room: in a hallway on file, or else in the building ("Apartment"), never inside it; listening through a wall keeps them where they are. It ends when they move, stop (`steps back from the door`) or walk into that room, and at a time skip. If someone inside opens that door, or comes out past them, they're caught (`caught_listening`, for 6 messages): the listener, the opener and anyone in that room are told who opened it and who was listening. Opening it from outside catches nobody. A listener nobody knows about doesn't answer what they overhear unless someone calls them by name.
- **A pack's `places.json`** (optional; see PERCEPTION.md and LORE_PLACES.md) lists places and their rooms, their aliases and owners (`my room` from Bonnie means her bedroom, `my apartment` from Eric his apartment, a bare `home` the person's own place), and door defaults. Place strings go through it first, scene headers included (`*Friday night at the Pike house.*` stores `Pike House`), and a room the building doesn't list is stored as the building. Two buildings may each have a `Kitchen`: the scene decides which is meant, and for the user's own move a header naming a building does (`*Saturday at my apartment. Maddie and I are in the kitchen.*`). `/scene` lists doors only for the buildings people are in. Pitch Rivals has one since Dec 8.
- **What each character is told.** `describe_for(viewer)` gives each character the people in their own room, and everyone else only as "not with you", so nobody learns where others are by being told, and nobody is told about an eavesdropper.
- **Who joins.** Someone with no known location who is called by name answers and joins the scene. Someone answering a text or a phone call stays where they are.

## Off-screen scenes

`/continue <place>` runs a batch at a recorded location where the user character isn't present. Only available characters recorded at that place can speak (characters with no location don't count), nobody can be called by direct address, and the router and characters are told the user character isn't there. A plain `/continue` moves off-screen automatically when nobody can speak where the user is, choosing the place where a character spoke most recently. Each message records its scene location (`focus_location`), so `/retry` reruns an off-screen batch in the same place.

## Scene updates: the model lists events, Python decides who

After each user or AI message with narration, there are two steps:

1. **The model reads the message** (`generate_scene_update`, JSON, no thinking) and lists the scene events it narrates: `arrive` (someone is now at a place), `leave` (left the scene, to a named place or not), `present` (shown here, in this message's scene), `silent`, `unavailable`, `available`. Each event gives `who` as the message wrote it ("Bonnie", "I", "we", "she", "the two of them"), the model's guess at `names`, a `place`, and a `quote`.
2. **Python decides who each event concerns** (`SceneManager.resolve_who`) and whether it stands:
   - A name counts only if the narration names that person. Spoken dialogue never places anyone, except a character's own spoken exit (Dec 9, [below](#spoken-exits-built-dec-9-roadmap-task-14-check-4)).
   - "I" means the speaker. "We" is the speaker plus the speaker's company, never the speaker alone.
   - "She", "they", "both" and "the two of them": the model's names are kept only if each person was in the scene and fits the card's pronouns. A count ("the two of them") must match.
   - A new place must be named in the narration, unless it's a place already recorded. Spots inside a room (door, window, counter) aren't places.
   - Only the user's own messages move the user character. Frozen characters (who haven't agreed to a proposal, or anyone main when the narrator speaks) don't move.
   - The speaker's own events are applied first, then the user's scene header, then everyone else's, so "here" means where the speaker is now.
   - **Where a move goes, from the words (Dec 8, night, from the live checks):**
     - "Follow" leads like "lead" and "draw": "*I follow Malik upstairs to his room*" takes both there.
     - "His room", "her place", "his apartment" belong to the nearest person named before the word whom the pronoun fits, the mover included: Malik's room in that line, Eric's own apartment in "Eric has gone home to his apartment". In the user's first-person narration "his" is never the user; with nobody else named, the room is left unknown.
     - A bare "Apartment" or "place" from the model is re-read from the quote's own words.
     - A room named with its building ("to Malik's room at the Pike house") is looked for in that building.
     - Going home with no "to" ("*I head home and crash*") is their home in `places.json`.
     - When the model quotes only a door ("slide the door shut behind me"), the user's own first-person move in the narration ("I step out onto the balcony") still counts, if it names one room of the building they're in.
     - A step back or away from something ("steps back from the fence", "takes a step back") isn't leaving, unless it goes out, through or into somewhere.
     - A room is stated by "in", "inside", "on" or "at" its name or alias ("on the back patio" is the Pike house Backyard), but not "at the bathroom door".

Narration with nothing that could change the scene costs no model call. That means no movement, place or participation word, no known place, and nobody unplaced named. Most character replies (`*Bonnie smirks.*`) skip the call. A message with no narration never calls it. Invalid JSON produces no state change. The older `{"updates": [...]}` shape is still read, in case the model falls back to it.

A scene header from the user (`*That evening at The Rat, the campus bar.*`) puts the user there. A header is the first sentence with no character name and no subject pronoun. When the header's phrase as a whole isn't a place on file, the longest run of its words that is one counts ("the Pike house party" is the Pike House; a run never starts with "the", crosses a comma, or is a lone "home": "Saturday, the home opener" isn't Eric's home), and a sentence naming the user can then put them in a room of that building ("crammed onto the couches in the living room" is its Great Room). After a time skip ("next morning", "that evening"), where everyone else is comes from the time-skip rules below.

## Spoken exits (built Dec 9, ROADMAP task 14 check 4)

Eric, Dec 8, night: a character's exit said only in dialogue counts. It's the one case where spoken words move anyone, and only the speaker. Python reads it, with no model call, so it works on a reply with no narration too.

- **What counts** (`presence.spoken_exit`): a first-person exit in the last two spoken sentences of the reply, such as "I'm heading out", "I'm out of here", "I'm leaving", "I gotta go", "I should get going", "I'll see myself out", "I'm heading home", "I'm going to bed", "Calling it a night", "I'm off to the library". It gives the sentence and where it points: home, bed, or nowhere in particular.
- **What doesn't:** a question; a negation or a wish (only a few lead words may come before the exit in its clause, so "Okay, so I'm heading out" counts and "Maybe I should go" doesn't); a condition or threat ("If you start that again, I'm leaving", "Hurry up or I'm leaving"); a time still to come ("after this", "tomorrow", "in a minute"); "we"; going with someone ("I'm heading out with Malik"); an exit taken back after it ("I should go. But first…", "kidding", "one more round"); a bare "I'm out" or "I'm off" with no goodbye in the last three spoken sentences ("Nah, I'm out" turns down a dare); and narration after the words that says the speaker stays ("*But she doesn't move.*", "lingers", "sinks back"), read only in the speaker's own clauses. A goodbye alone ("Night, everyone") moves nobody, since the host says it too.
- **Who it moves** (`SceneManager._spoken_exit`, after the model's events): an AI speaker in person, not the user, not frozen, and not replying by text or phone. If their own events already moved them or put them to sleep, the narration wins and the words add nothing.
- **Where to:**
  - Nowhere named: out of the scene (no location), like a narrated exit with no destination.
  - A named place ("I'm off to the library", "I'm heading to the Rat"): checked like any move. The words count as naming it for the new-place rule.
  - Home: their home in `places.json`. If they're already in that building, nobody moves.
  - Bed: their own room in the building (they own it, or an alias names them: "Bonnie and Maddie's room" at the hotel); else they stay put if they're already in a room to sleep in; else the building's one guest or spare room (a guest at Eric's goes to his spare room); else out of the scene (Bonnie going to bed at the Pike house leaves it).
- **Where the words are heard:** where they were said, not where the speaker went (`perception.where`, `_left_by_words`), unless narration before the words had them walk in somewhere.

## Time skips (built Dec 8, ROADMAP task 15)

Eric's rules (Dec 7 and Dec 8): place people plausibly, don't unplace them; keep people together when they plausibly still are; never assume everyone went home; and at night, someone with something relevant to do might not go straight to sleep. Since Dec 8, 3:27 PM that means a relevant activity such as partying, or a serious concern, and never on every skip (below). Code: `time_skip.py`, called from `conversation._after_time_skip`.

- **Detection, no model call.** Only the user's narration starts a skip: a scene header (`*Next morning, the film room.*`, `*Saturday, the home opener.*`) or an opening time phrase (`*Later that night, …*`, `*Two days later, …*`). The decision check's `days_passed` can add days, and the larger count wins. The same words give the part of the day: morning, afternoon, evening or night. A skip within the day (`that evening`) is a new scene for memory without a new story day. A story's first message is never a skip, though a day count in its words still moves the clock. Any count works (`a couple of days later`, `4 days later`, `several weeks later`). `/skip <when>[, <place>]` writes the header for you: `/skip night` is `*Later that night.*`, `/skip next morning` is `*Next morning.*`, `/skip 3 days at the Rat` is `*Three days later, at the Rat.*`. Anything it can't turn into a skip prints its usage.
- **Memory first.** Before anyone is placed, the scene the skip ended is closed: its memory notes and its scene review (aims, feelings) are written, so what was said and felt there counts.
- **Python's rules:**
  - What the user's message itself says wins: the user, and anyone it moves or names.
  - Someone with the user stays with them, unless the user moved to a new place; then nobody follows unless the narration says so.
  - Someone unplaced stays unplaced.
  - Someone at a resting place (a home, a dorm, an apartment, a hotel room, someone's own room, or a `places.json` place with an owner or a home kind) stays there. At night, away from the user and with no reason to stay up (below), they're asleep (unavailable until morning). A new day, or a morning, wakes everyone. Someone else's home is a resting place for a guest only in a room to sleep in (a spare room, someone's own room): after the Pike House party Bonnie and Maddie aren't left in the backyard overnight, while Malik, who lives there, is (live, Dec 8). A hotel is everyone's.
  - Someone at an activity or transit place (a bar, the stadium, "Outside") stays there within the same day, as a guess. On another day the model is asked, and its "stayed" there is refused: nobody stays at a bar for two days (live, Dec 8: "probably The Rat" two days on). Without a usable answer, someone with a home in `places.json` is placed at home.
- **One model call, only when needed** (`generate_time_skip_response`, about 600 tokens out): for the people Python can't place (at an activity place at night or on another day), and, at a night skip only, for anyone away from the user with a reason to stay up (below). It gets the skip, each person's last place and company, their `routine` (a card field, CHARACTER_FORMAT.md), their reasons to stay up and their latest lines, and the known places. It answers, per person, a place, a basis (stayed, home, routine, story, and at night initiative), what they're doing and whether they're asleep. At any other skip its instructions say nobody acts on their own.
- **Python checks every answer.** The place must be on record now, seen earlier in the thread, in the pack's places, the person's own home ("home" becomes their home in `places.json`, such as `Malik's Apartment`, else "Bonnie's place") or a place their routine names. It can't be a spot in a room, the user's new place (the user arrives alone), or words of a private fact. "Story" (somewhere the story moves on to) is allowed for one person a skip. "Initiative" is only at a night skip, for someone with a reason to stay up or still out partying where they were (the call's "doing", checked against night-out words); they're never asleep. Being out partying is a reason only while they're still there: someone the call sends home acts on another reason or sleeps (live, Dec 8: Bonnie, placed at home "sketching", acted on "out tonight: at The Rat"). At night anyone else who ends up at a home is asleep. Each person's own answer counts. Someone without a usable answer takes a groupmate's "stayed" or "story" place, but never their home. If nothing holds, they stay put within the day; otherwise they're unplaced until they arrive or are called.
- **Guesses are marked.** A place Python or the model guessed is `inferred` in the scene state. `/scene` and the router show it as "probably the Rat" until a message places the person. What they're doing ("sketching in the studio", "asleep") is kept in the character state and shown in their own prompt ("Doing right now: …") while they stay there and awake.
- **Initiative at night only (Eric, Dec 8, 3:27 PM).** Initiative doesn't run on every skip. A morning, afternoon, evening or day-count skip offers it to nobody. At a night skip, Python lists who has a reason to stay up (`time_skip.night_reasons`): a plan for tonight (an aim or an open promise about tonight, a party or a night out), a serious concern (an open feeling at strength 4 or 5 that isn't a warm one, such as "hurt by Maddie, strongly"), or being out partying (at a bar, a pub, a club or a party, by the place's name or `places.json` kind, or doing something a night out is). A plain aim, an ordinary promise, a milder feeling or a card goal lets them sleep. Someone placed with the "initiative" basis away from the user gets a Meanwhile cut-away right after the user's turn, when initiative and Meanwhile are on and the caps allow (2 a story day, 3 turns apart). If the user later walks in on them, what they're doing counts as relevant to the scene, so they may bring it up (RELATIONSHIPS_AND_MEMORY.md, section 4).
- **Undo and retry.** The placements are saved with the user's message, so `/undo` takes them back and `/retry` keeps them without asking the model again. `/retry` after a night cut-away runs the cut-away again.
- **Eavesdropping ends.** Nobody is still at a door after a skip, and a "caught" reminder ends, unless the skip's own message says otherwise.
- **`/debug`** prints `[time skip: 1 day later, morning; asked the model about …]` with one line per person (where, why, what they're doing, and "up for: …" for someone who stayed up) and any answer Python refused.

## Choosing who speaks: the model reads, Python picks

The router's model call no longer names a speaker. It **reads the moment** and returns:

- `event`: question, request, remark, news, action, transition or none;
- `addressed`: who the latest user message speaks to, as written ("Bonnie", "you two", "Coach", "the defender");
- `concerned`: who has a reason to respond now, most reason first (may include "Narrator");
- `intensity`, `focus`, and `walk_on` / `walk_on_name` when someone outside the cast is spoken to.

Python then picks (`TurnRouter.decide_next_speaker`):

1. Someone the user opens a line to by name ("Priya, …", "Maddie, …").
2. Whoever the message speaks to, by the reading, checked against the message's own words. A character elsewhere or silent must be reached by the message: called by name (`Taylor, you there?`, `What do you think, Taylor?`) or contacted in the narration (`*I text Taylor.*`). Talking about them (`Do you think Taylor would agree?`) isn't enough. A side character must be named, or be a recent walk-on that the cue hints point to. "You two" and "both of you" get both answers, while "everyone" gets one.
3. The people the moment concerns, in the model's order.
4. If the user said something out loud that nobody has answered, typed `/continue`, or the story has stalled, someone always answers: whoever the moment concerns most, then who has spoken least lately. A narration-only message can end with no reply.
5. Later picks in the batch: the rest of a "you two" group, then anyone the last reply asks something by name, then the others the moment concerns. Otherwise the batch ends.

**One reading per batch.** With thinking off, later picks reuse the first reading. This replaces up to three router calls per batch, plus the END re-asks and invalid-pick retries. **With `/think` on**, the moment is read again before each later pick, so those picks follow what was just said. A side character asked something by the last reply may then answer too. The router call itself never uses the model's thinking.

## Response length and thinking

The router's reading rates each moment twice: **intensity** (`low`, `medium`, `high`; it defaults to `low`) and **focus** (`dialogue`, `action`, `mixed`). The ratings from the batch's first reading are fixed for the whole batch. Together they pick a length profile (`LENGTH_PROFILES` and `ACTION_PROFILES` in `conversation.py`) that sets:

- a length instruction at the end of the turn prompt,
- the visible-token budget (`num_predict`),
- a hard trim of narration beats and dialogue sentences, which acts as a backstop when the model ignores the instruction,
- how many characters may respond in the batch (2 for `low`, 3 otherwise),
- which style example from the story pack the character sees.

| Tier | Dialogue or mixed moment | Action moment |
|---|---|---|
| low | 1 beat of 1 sentence; up to 2 spoken sentences | 2 beats of 1 sentence; up to 1 spoken sentence |
| medium | 2 beats of 1 sentence; up to 3 spoken sentences | 3 beats of 2 sentences; up to 2 spoken sentences |
| high | 3 beats of 2 sentences; up to 6 spoken sentences | 4 beats of 3 sentences; up to 2 spoken sentences |

`/length` forces the intensity tier; the focus is always rated automatically.

## Narrator and momentum

When the narrator is on (set per story in `story.json`, or per conversation with `/narrator`), the router's reading may list "Narrator" among those concerned, for transitions, time passing, changes in the surroundings and events in the wider world. It is never picked twice in a row. The narrator writes narration only, at least two beats, and never decides what the user character does.

After six low-intensity AI messages in a row (`MOMENTUM_THRESHOLD`), the router's reading is told the story has gone quiet and to put first a character with a reason to act. Python then picks someone even if nobody was spoken to, preferring characters with goals, and that character is asked to move the story forward.

Thinking is set manually and never chosen automatically. When thinking is on, `THINKING_TOKEN_ALLOWANCE` is added to the token budget so the reasoning doesn't consume the reply. A `HIGH` scene with thinking off prints a hint.

Thinking and length settings are saved per conversation. All commands are listed in [README.md](README.md).

## Current limitations

- Scene events are read by the model and can be wrong; Python's checks catch wrong people, not every wrong event. Check `/scene` when a character seems incorrectly placed. `tools/live/live_scene_battery.py` checks both steps against the local model (22 cases, 6 of them new on Dec 7).
- The Dec 7 router and scene changes are tested offline only. They still need a live run (see ROADMAP).
- Time skips (Dec 8) are tested offline and in a dry run with a faked model, not yet live (`tools/live/live_memory_layers.py`). The time-skip call doesn't check the time of day against a routine ("lifting early in the morning" can still be answered at night). The night-only initiative rule and `/skip` (Dec 8, later) are offline only too. "The Rat" doesn't say bar, so being there counts as a night out through Pitch Rivals' `places.json`, which gives it a bar kind (and the Pike house a frat-house kind, so anyone there at night counts as out partying).
- Location labels are plain text with `/` for nesting. `presence.py` matches labels by their words, not by meaning: `the bar` won't find `The Rat`. A pack's `places.json` can give places and rooms aliases; Pitch Rivals has one (Dec 8).
- Pronoun checks need `pronouns` on the cards; without them, "she" can mean anyone who was in the scene.
- Each character's transcript holds only what they perceived (Dec 7 late evening, error 33). This is tested offline and not yet live (ROADMAP task 17).
- Door state matters only at home (a house or an apartment; Eric, Dec 8): an open door lets normal talk through word for word, and a closed one keeps it in except from someone listening at it. Elsewhere an open door and a closed one give the same result, and a shout carries through a closed door either way.
- Delivery words (whisper, shout, text) and door words are English only, and trimming a reply can cut them.
