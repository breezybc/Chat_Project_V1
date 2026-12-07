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

A character gets no location when they leave without a destination (`*Bonnie leaves the room while Maddie is sleeping.*`, whoever narrates it) or after a time skip that doesn't place them. Someone asleep is `unavailable`: they stay where they are, can't be called until the narration wakes them, and don't hear what's said. When the user's location is first set (`*I walk into the cafe.*`), everyone who was in the unestablished scene comes along, unless the narration says the user is alone.

**Scene headers.** A user message that opens with a header (`*Late afternoon at Cobb Stadium.*`, `*After practice, the training room.*`, `*Saturday, the home opener.*`) moves the user there even when the model only says "present, here" or nothing, which is what qwen3.5:9b does with headers. A header's first sentence is only time phrases and place phrases separated by commas; a clause (`*In the tunnel, Dana holds up her phone: …*`) makes it an ordinary beat. The characters the message names come along (not `without Jordan` or `Taylor texts…`); when it names nobody, `both of them`, `they` or `everyone` brings the people who were with the user. Nobody else follows the user to a new place. A weekday at the start of a header is a time skip, like `next morning` or `that night`. (Time skips are to place people plausibly instead of unplacing them: ROADMAP task 15.)

**Python fallbacks for what the model leaves out** (from the Dec 7 live probe): a move with no `place` takes its destination from the event's own words (`walk into the kitchen`, `drag him out to the parking lot`), and a room keeps its building (`Apartment / Kitchen`); a leave toward the door or the window isn't a leave; and someone the narration says is asleep (`Maddie, who's out cold`, `while Jordan sleeps`) is marked unavailable when no event says otherwise.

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
- **Doors** are in the snapshot's `"rooms"`: `{"Apartment / Bedroom 1": {"door": "closed"}}`. Python reads door changes from the narration (`closes the door`, `slams Bedroom 1's door`, `eases the door shut behind her`), with no model call. A sentence that names the room's door changes that door; otherwise it's the actor's room, or the room they just left. "Doesn't close the door" changes nothing. Closing a door moves nobody.
- **Eavesdropping.** `presses his ear to Bedroom 1's door`, `listens at the door` or `eavesdrops` gives that character `"listening"` (the room). It ends when they move, stop (`steps back from the door`) or walk into that room.
- **A pack's `places.json`** (optional; see PERCEPTION.md) lists rooms, their aliases and owners (`my room` from Bonnie means her bedroom), and door defaults. Place strings go through it first, and a room the building doesn't list is stored as the building.
- **What each character is told.** `describe_for(viewer)` gives each character the people in their own room, and everyone else only as "not with you", so nobody learns where others are by being told, and nobody is told about an eavesdropper.
- **Who joins.** Someone with no known location who is called by name answers and joins the scene. Someone answering a text or a phone call stays where they are.

## Off-screen scenes

`/continue <place>` runs a batch at a recorded location where the user character isn't present. Only available characters recorded at that place can speak (characters with no location don't count), nobody can be called by direct address, and the router and characters are told the user character isn't there. A plain `/continue` moves off-screen automatically when nobody can speak where the user is, choosing the place where a character spoke most recently. Each message records its scene location (`focus_location`), so `/retry` reruns an off-screen batch in the same place.

## Scene updates: the model lists events, Python decides who

After each user or AI message with narration, there are two steps:

1. **The model reads the message** (`generate_scene_update`, JSON, no thinking) and lists the scene events it narrates: `arrive` (someone is now at a place), `leave` (left the scene, to a named place or not), `present` (shown here, in this message's scene), `silent`, `unavailable`, `available`. Each event gives `who` as the message wrote it ("Bonnie", "I", "we", "she", "the two of them"), the model's guess at `names`, a `place`, and a `quote`.
2. **Python decides who each event concerns** (`SceneManager.resolve_who`) and whether it stands:
   - A name counts only if the narration names that person. Spoken dialogue never places anyone.
   - "I" means the speaker. "We" is the speaker plus the speaker's company, never the speaker alone.
   - "She", "they", "both" and "the two of them": the model's names are kept only if each person was in the scene and fits the card's pronouns. A count ("the two of them") must match.
   - A new place must be named in the narration, unless it's a place already recorded. Spots inside a room (door, window, counter) aren't places.
   - Only the user's own messages move the user character. Frozen characters (who haven't agreed to a proposal, or anyone main when the narrator speaks) don't move.
   - The speaker's own events are applied first, then the user's scene header, then everyone else's, so "here" means where the speaker is now.

Narration with nothing that could change the scene costs no model call. That means no movement, place or participation word, no known place, and nobody unplaced named. Most character replies (`*Bonnie smirks.*`) skip the call. A message with no narration never calls it. Invalid JSON produces no state change. The older `{"updates": [...]}` shape is still read, in case the model falls back to it.

A scene header from the user (`*That evening at The Rat, the campus bar.*`) puts the user there. A header is the first sentence with no character name and no subject pronoun. After a time skip ("next morning", "that evening"), anyone the message doesn't place is left unplaced.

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
- Location labels are plain text with `/` for nesting. `presence.py` matches labels by their words, not by meaning: `the bar` won't find `The Rat`. A pack's `places.json` can give rooms aliases; neither pack has one yet.
- Pronoun checks need `pronouns` on the cards; without them, "she" can mean anyone who was in the scene.
- Each character's transcript holds only what they perceived (Dec 7 late evening, error 33). This is tested offline and not yet live (ROADMAP task 17).
- Door state changes nothing yet: in the strict table an open door and a closed one give the same result, until a "muffled" tier is added (an open question).
- Delivery words (whisper, shout, text) and door words are English only, and trimming a reply can cut them.
