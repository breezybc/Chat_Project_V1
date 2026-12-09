# Perception: who perceived what

Built Dec 7 from Eric's "perception.py development guide" (ROADMAP task 17). Plain Python with no new model calls: the router's existing reading gained two fields. The code is `perception.py` (the rules) and `places.py` (a pack's rooms and doors). Tests are in `tests/test_perception.py`.

For every message, perception decides who heard the words, who only saw what happened, who caught a noise, and who got nothing. It is decided once, when the message is saved, and stored on the message row (`perception` column, schema 7):

```json
{"delivery": "whisper", "to": ["Bonnie"], "noise": "", "where": "Apartment / Kitchen",
 "audience": {"Eric": "full", "Bonnie": "full", "Maddie": "saw"}}
```

Because it lives on the row, `/undo`, `/retry` and `/fork` restore it with no extra code, and it is never recomputed from later state.

## Levels

| Level | Meaning | Example |
|---|---|---|
| `full` | Heard the words and saw what happened | Same room, normal talk |
| `saw` | Saw it happen, didn't catch the words | A whisper across the room |
| `heard` | Heard the words, didn't see | A shout through a door, a text |
| `noise` | Knows something loud happened, not what | "*A pan crashes*" next door |
| none | Nothing (not stored) | Normal talk two rooms away |

The speaker is always `full`. In the code, `HEARS` is full or heard, `SEES` is full or saw, and `KNOWS` is any of the three.

## The rules (as built)

`RULES` in `perception.py` holds the guide's table as data, so the tests go through it row by row; the open-door column at home is added on top of it (`OPEN_DOOR`, Eric's choice, Dec 8). Each cell gives what the person the message is meant for gets, then what everyone else there gets.

| Delivery | Same room | Another room at home, no closed door between | Another room behind a closed door, or not a home | Outside the building |
|---|---|---|---|---|
| Normal | full | heard (overheard, word for word) | none | none |
| Whisper to X | X: full, others: saw | none | none | none |
| Shout or call | full | heard | heard | none |
| Text to X | X: full, others: saw | X: heard | X: heard | X: heard |
| Phone call to X | full (the room hears your side) | X: heard; others overhear your side | X: heard | X: heard |
| Loud noise (narration) | full | noise | noise | none |
| Silent action (narration) | full | none | none | none |

- **Doors (Eric, Dec 8).** Behind a closed door, the only way to hear normal talk is to listen at it (below); a shout or a call still carries, which is how you call someone in their room. Inside a house or an apartment, normal talk through an open door, or between rooms with no door, is overheard word for word by the rest of the home (Eric's choice on the decision card, `OPEN_DOOR = "words"`). The card's other answers are kept as settings: `"muffled"` (who is talking in there, not the words: level `noise`, told as "*Bonnie's voice comes from Bedroom 1, too muffled to make out the words.*", one line per conversation) and `"nothing"` (only shouts carry).
- **A home** (`in_home`) is a building whose name says so (apartment, house, flat, condo, "Bonnie's Place") or one the places file marks (a home kind, or a room with an owner). A stadium's rooms are too far apart, and a hotel's or a dorm's rooms are separate homes, so there only calls and noises cross between rooms.
- **Someone listening at the door** of the speaker's room hears normal talk, calls and the speaker's side of a phone call (`heard`), but not whispers, texts or narration. The people inside aren't told, and the listener doesn't answer what they overhear unless someone calls them by name. Someone inside opening the door catches them (see "Rooms and doors").
- **Someone asleep** (unavailable) gets nothing.
- **Before the user is placed,** everyone is together (presence.py), so everyone gets everything.
- **Someone with no known location** (once the user's is known) gets only a call by name, a text or a phone call meant for them. Called by name, they answer and join the scene (the Dec 7 rule). Texted or phoned, they answer from where they are and stay there.
- **Words said on the way out** are heard where they were said, not where the speaker went: words before a closing move ("*She walks out.*", error 45, Dec 7 late), and since Dec 9 a character's own spoken exit ("I'm heading out. Night, guys."), which moves them by the words alone (SCENE_TRACKING.md, "Spoken exits"). If narration before the words had the speaker walk in somewhere, they spoke after arriving, so the new place counts.
- **Someone whose room is unknown** (recorded only as `Apartment`) might be behind any door, so they get calls and noises but don't overhear normal talk, and nobody overhears them.

## How the delivery is found

Python reads the words first, and checks every result:
1. **Word lists**, all at the top of `perception.py`, each with its own test. Words inside quotes don't count, so `"Stop shouting at me!"` isn't a shout.
   - whisper: whispers, murmurs, under her breath, leans in (to someone, not "leans closer to the tablet"), lowers his voice, in her ear, and an aside (Dec 8): away from the others, out of earshot, pulls her aside, says quietly;
   - call: shouts, yells, calls out, from the other room, says through the door;
   - text: texts, messages, DMs, sends a text, types a reply;
   - phone: phones, dials, FaceTimes, calls her phone, picks up the phone, hangs up;
   - noise (narration): crash, slam, shatters, bang, thud, screams, knocks over (not "crashing in the spare room", which is staying over, nor "I head home and crash", which is sleep).
2. **Calling someone by name** who is in another room of the building makes the line a call: `"Bonnie?"`, `"Bonnie, …"`, `"…, Bonnie?"`. Only mentioning them (`"Do you think Bonnie would agree?"`) doesn't.
3. **"calls Bonnie"** with nothing after it is a call across the building if she's in it, otherwise a phone call.
4. **A reply keeps the channel it answers**: a text is answered by text, a phone call on the phone, and a call from another room by calling back, unless the reply says otherwise or the two are in the same room by then. Only words go back on a channel: a message of narration alone answers nobody (live, Dec 8: "*I step out onto the balcony and slide the door shut behind me.*" came out a call to Bonnie, who had just called to Eric).
   - **A reply inside a whispered exchange stays whispered** (error 36, Eric, Dec 8). When the latest message from someone else was whispered to the speaker (or was an aside to them), the answer goes back to the whisperer only, so the room sees it but doesn't catch the words. This holds for the user's answer too. It says otherwise with a call word ("shouts across the room") by calling someone else by name ("Maddie, are you hearing this?"), or with narration that names someone else in the room ("*She turns back to Maddie.*"; live, dec8e). Once someone else speaks out loud, the exchange is over.
5. **The router's reading** (`delivery` and `to`, added to the call it already makes) settles the user's message only when the words leave it open. Python checks the names it gives.

Checks: a whisper needs its target in the speaker's room, or nobody else gets the line. A text or a phone call needs a named recipient, or it counts as normal talk. Narration is seen by the speaker's room, whatever the delivery of the words.

## Rooms and doors

- **Labels.** A location `Building / Room` is a room (`Apartment / Kitchen`). `same_room()` needs every part to match, and a bare room name stored without its building (`Locker Room` beside `Cobb Stadium / Locker Room`) is that room too. `same_building()` compares the first part. Perception never uses presence.py's "a place contains its rooms" match.
- **Room unknown.** Someone recorded only as `Apartment` is in another room from everyone in a known room: they get calls and noises, not normal talk. When the narration shows them in a room, the scene call is asked to place them there.
- **Doors** are in the scene state's `"rooms"`: `{"Apartment / Bedroom 1": {"door": "closed"}}`, scene state version 3. Python reads door changes from the narration: `closes the door`, `slams Bedroom 1's door`, `eases the door shut behind her` (the room she just left), `props it open`. "Doesn't close the door" or "almost shuts it" changes nothing. With a places file, only rooms it gives a door can have one.
- **Eavesdropping.** `presses his ear to Bedroom 1's door`, `listens at the door` or `eavesdrops` gives that character `"listening"` (the room). It ends when they move, stop (`steps back from the door`), walk into that room, or at a time skip.
- **The listener stands outside the room** (Eric, Dec 8), whatever the scene call made of the words: "*presses his ear to Bonnie's door*" can come back as going into the room, as a new place called "Bonnie's door", or as leaving. Python keeps them in the building: at a hallway the places file lists, or else in the building with the room unknown (`Apartment`). Listening through a wall (no door named) is from where they already are.
- **Caught** (Eric, Dec 8). When someone inside the room opens its door, whoever is listening at it is caught: they stop listening, and everyone involved (the listener, the opener and anyone in the room) is told for the next 6 messages: "*Just now: Bonnie opened the door of Bedroom 1 and caught Malik listening outside it.*" If the opener stays in the room, the listener is face to face with them in the doorway and counts as in the room from then on; if the opener came out past them, they stay where they were. Someone outside opening the door catches nobody. The user character can be caught too.
- **Old threads.** A scene state saved before version 3 has no `"rooms"`, and everyone in the same building counts as one room, as before. A message saved before perception goes by the scene state saved with it (presence.py), so old threads also get each character's own transcript.

### A pack's places.json (optional)

`stories/<pack>/places.json` lists the places, the rooms inside them, and their doors. It's the first part of Phase 4.5 ([LORE_PLACES.md](LORE_PLACES.md)), the part perception needs. `story_pack.py` loads and checks it (`load_places`).

```json
{"places": [
  {"name": "Apartment", "aliases": ["the apartment", "the flat"]},
  {"name": "Bedroom 1", "inside": "Apartment", "owner": "Bonnie", "aliases": ["Bonnie's room"], "door": "open"},
  {"name": "Bedroom 2", "inside": "Apartment", "owner": "Maddie", "door": "closed"},
  {"name": "Kitchen", "inside": "Apartment"},
  {"name": "Living Room", "inside": "Apartment", "aliases": ["the lounge"]}
]}
```

- A place's label is its path through `inside`: `Apartment / Bedroom 1`. That's what the scene manager stores.
- `aliases` and `owner` name rooms: `my room` from Bonnie, and `Bonnie's room` or `her room` about her, mean `Apartment / Bedroom 1`.
- `door` is the door's default, `open` or `closed`. A room without one has no door (open plan).
- A room the building doesn't list (`Apartment / Garage`) is stored as the building, so the room is unknown.
- `kind` decides a home (`apartment`, `house`, `dorm`…) and a night out (`bar`, `frat house`); `summary` and `details` go into the turn prompts' SETTING section (`setting.py`); `regulars` and `story_use` are author notes (LORE_PLACES.md, "As built").
- Two buildings may each have a room of the same name (`Eric's Apartment / Kitchen`, `Pike House / Kitchen`); labels must be unique.
- Pitch Rivals has one since Dec 8 (Eric's apartment, the Pike house and the rest). Without one, rooms come from the labels in the narration, and any room can have its door opened or closed.

## Where it's used

| What | Where | How |
|---|---|---|
| Each character's transcript | `conversation.py` | Built per speaker with `view_for()`. What they missed is left out. `saw` shows as "*Bonnie whispers something to Eric.*", `heard` as "*Called out from Kitchen, out of sight*" before the words, and `noise` as "*A crash comes from Bedroom 1.*" (error 33) |
| The narrator | `conversation.py` | Gets the user's view. Off-screen, it gets what the people in that scene perceived |
| Who the router may pick | `conversation.py` | Only people who heard the latest message (full or heard) can react unprompted, including someone in another room who heard a call or overheard through an open door at home. Someone listening at a door in secret doesn't answer unless called by name. Others need to be called |
| Memory knowers | `memory.py` | Per message, not per scene. A note is matched to the messages it's about by key words. If it matches their narration best, the people who saw those messages know it, otherwise the people who heard them. The model's `known_by` can narrow that list, never widen it |
| Secret guard | `secret_guard.py` | Who hears a draft reply comes from its own delivery, so a whispered secret is unheard by the rest of the room. A fact said earlier counts as known only to the people who heard it |
| Relationship witnesses | `relationships.py` | Narrated evidence needs eyes (full or saw), spoken evidence needs ears (full or heard). The target's view changes only if they perceived it (error 35) |
| Scene description | `scene_manager.py` | `describe_for()`: each character is told who is in their room, and the others are only "not with you". Nobody is told about an eavesdropper until they're caught |
| The turn prompt | `prompts.py` | A "WHO CAN HEAR YOU" note when it matters: who is elsewhere in the building and can't hear normal talk (and how to reach them), who can overhear through an open door (and that closing the door or whispering keeps it private), how to whisper, and how the latest message reached them (a text, a phone call, a call from another room) so the reply goes back the same way |
| Already said | `conversation.py` | The echo guard's list of lines already said only holds lines the speaker heard |

## What the player sees (`/pov`)

Eric chose "Eric's view, with cut-aways in full" (Dec 7):
- **In Eric's scene** the terminal shows only what Eric perceives, as Eric perceived it: a whisper he only saw is "*Bonnie whispers something to Maddie.*", a call from another room is marked, and talk he couldn't hear isn't shown.
- **A `/continue` at another place** is a cut-away and shows everything.
- **`/pov off` and `/debug`** show every message. `/debug` also prints each message's delivery and who got what.
- The setting is saved per thread, like thinking. It's on by default.

## Changes from the guide, and why

1. **The phone has its own row.** On a call, the people in your room hear your side of it, which the "text or phone" row (others: saw) didn't allow.
2. **A text or a call reaches someone elsewhere as `heard`, not `full`.** They get the words, not the sender's narration: "*I glance at Maddie and text Taylor*" mustn't tell Taylor about the glance.
3. **A call needs the person's name used to call them**, not just mentioned. "A line that names someone in another room counts as a call" would make "Do you think Bonnie would agree?" a call, which is error 34 again.
4. **Replies keep their channel** (text by text, phone on the phone, a call by calling back). The guide didn't cover replies, and without this a texted reply would be said out loud to an empty room.
5. **Doors come from Python word rules, not new `door_open` and `door_close` events from the scene call.** That needs no prompt change and no extra model reading, and the words are tested. Door words still trigger the scene call for moves.
6. **Eavesdropping is a scene state** (`"listening"`) set from the narration, as the guide's first door test needs.
7. **Unplaced characters** hear a call by name and join, and answer a text or a phone call from where they are, without joining.
8. **Memory knowers go by sight or hearing** depending on the note. A note about something done in silence ("Bonnie hid the brace") is known by the people who saw it, not only those who heard words. With no message to match, the knowers are the people who heard at least half the scene.
9. **Messages saved before perception** go by the scene state saved with them, so old threads get per-character transcripts too.
10. **Open doors at home (Eric, Dec 8).** The guide's strict table gave open and closed doors the same result. Eric chose, on a decision card, that normal talk through an open door in a house or an apartment is overheard word for word.
11. **Getting caught (Eric, Dec 8).** The guide's eavesdropper was never found out. Now the listener stands outside the room, and someone inside opening the door catches them.
12. **A secret listener doesn't answer** what they overhear unless they're called by name, so the router can't give them away.

## Behaviour changes to watch in live play

- **Someone recorded in another building** no longer answers a normal-voice call by name. They need a text, a phone call, or a router reading that says the user is texting or phoning them.
- **In new threads, a building alone is "room unknown".** Someone recorded at `Cobb Stadium` doesn't hear normal talk in `Cobb Stadium / Field`. Threads saved before version 3 keep the building as one room. Watch for unanswered turns in the long play.
- **Agency doesn't use perception yet.** A character who only saw a whispered proposal can still be given a position on it.
- **Trimming can cut delivery words.** If a low-tier reply is trimmed to one narration beat and the cut beat held "whispers", the line counts as normal talk.
- **The word lists are English only.**
- **Open doors at home leak** (Dec 8): whoever overhears through an open door counts as having heard, for memory, the secret guard and relationship witnesses. Characters are told who can overhear them and that closing the door keeps it private; watch whether they do.
- **A listener at a door is in the building with the room unknown** unless the places file has a hallway, so they don't see what happens in the room they left.

## Tests

`tests/test_perception.py` has 94 offline tests: every test in the guide (doors, same room, knowledge, state), plus the word lists, the places file, the scene manager's door rules, engine tests (each character's transcript, the player's view, calls and texts answered in kind, unplaced characters answering), and since Dec 8 the open-door rules at home, where a listener stands, getting caught, and a secret listener not answering. The full offline suite passes: 807 tests (Dec 8, 4:30 PM, after the places work; `tests/test_world_places.py` covers perception in Eric's real apartment and at the Pike house).

Live (Dec 8): `tools/live/live_perception.py` gained two scenes: Eric listening at Bonnie's door and getting caught when she opens it, and an open door at home that Eric then shuts.

Live: seven apartment cases were added to `tools/live/live_scene_battery.py`: a room named by its alias, "my room" from its owner, a room the apartment doesn't have, a door closed behind someone leaving, a door that moves nobody, listening at a door, and someone whose room was unknown shown in a room. They passed against a scripted model offline and haven't been run against qwen yet (ROADMAP task 17).
