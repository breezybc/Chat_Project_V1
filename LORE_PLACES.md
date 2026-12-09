# Places lore

Dec 5, 2026 (brainstorm), built Dec 8. For the Miami soccer story (Bonnie vs Maddie).

## As built (Dec 8)

Eric's ask (Dec 8, 4:03 PM): work on the world lore and places. His only preference for buildings is that **his apartment and the Pike frat house are laid out clearly enough for detailed scenes between the characters**. Everything else is designed for the story. The brainstorm below is kept as written; where the build differs, this section wins.

**The file:** `stories/pitch_rivals/places.json`, 52 places. Each has a `summary` (one line) and most have `details` (looks, layout, what's in it) and a `story_use` note for the writer.

**Eric's apartment** (`Eric's Apartment`, kind `apartment`, owner Eric). Two bedrooms on the third floor of a low-rise off Ponce de Leon Boulevard in Coral Gables, ten minutes from campus, rented furnished in August, thin walls.

| Room | Door | Why it's there |
|---|---|---|
| Hallway | none | The only way between the living room and the bedrooms. Where a listener stands (perception puts an eavesdropper here) |
| Living Room | none | Couch, TV, coffee table of GPS printouts; a sliding door to the balcony |
| Kitchen | none | Open to the living room over a breakfast bar, so talk in one is heard in the other |
| Eric's Room | open | Eric's own room (owner Eric: "my room" from him) |
| Spare Room | closed | Empty since the roommate he advertised for never showed. Whoever crashes at Eric's sleeps here. Shares a wall with Eric's room |
| Bathroom | closed | The only one; the lock sticks |
| Balcony | closed | For calls nobody else should hear |

**The Pike house** (`Pike House`, kind `frat house`; aliases "the Pike house", "the frat house", "Pike"). Two storeys. On party nights the front door is propped open and a brother at the foot of the stairs keeps guests out of the upstairs.

| Room | Door | Why it's there |
|---|---|---|
| Front Porch | open | Arrivals, smokers, people leaving |
| Great Room | none | The dance floor (aliases "the party", "the living room") |
| Kitchen | none | The keg; where people talk over the noise |
| Backyard | open | Fire pit and string lights; the dark corner by the fence is where people go not to be seen |
| Chapter Room | closed | Brothers only, shut during parties: the one private room downstairs |
| Upstairs Hallway | none | Brothers' bedroom doors; a listener at an upstairs door stands here |
| Malik's Room | closed | The room Malik keeps for weekends; the door locks (owner Malik) |
| Upstairs Bathroom | closed | The one bathroom upstairs, with a line on party nights |

**Everything else, designed for the story:**
- **Homes with rooms:** Malik's apartment (living room, kitchen, his bedroom, bathroom), Bonnie's apartment in Brickell (living room, kitchen, her room, bathroom, balcony), and Maddie's room and the suite common room in Lakeside Village.
- **The team:** Cobb Stadium (no rooms; Breakaway's cameras set up in the north stand, and the far corner by the equipment shed is the one spot they can't see), and the Hecht Athletic Center's training room (Sam Ortiz's, with Eric's GPS station; no cameras) and locker room (the captains' lockers side by side).
- **The away trip:** the Durham team hotel. The captains' room, its bathroom (the only door either can shut on the other), the hallway (coaches walk it at curfew) and the lobby. Koskinen Stadium at Duke.
- **Campus:** the Carol Soffer Indoor Practice Facility (Malik), Lake Osceola, the Shalala Student Center, the Rat (kind `bar`), the Rock plaza and Richter Library.
- **Miami:** Hard Rock Stadium, the Design District, Coconut Grove, South Beach. Also Bonnie's Mustang (kind `car`).
- Nothing in the file mentions Bonnie's ankle (pitch-rivals framing, Dec 8).

**What changed from the brainstorm, and why:**
- **`kind` drives behaviour now.** `apartment`, `house`, `dorm` and the like make a home (perception's open-door rules, resting at a time skip), `bar` and `frat house` count as a night out at a night skip, and `car` is never anyone's home. The brainstorm's `campus`, `miami` and `private` still work as plain labels.
- **Rooms may share a name in different buildings** (every home has a Kitchen). A place's label is its path ("Pike House / Kitchen"), labels must be unique, and an `inside` must name exactly one place. The scene decides which kitchen is meant; a scene header decides it for the user's own move ("*Saturday at my apartment. Maddie and I are in the kitchen.*").
- **Owners' homes.** "My apartment" from Eric, "Malik's place", "my dorm" from Maddie and a bare "home" all land on the owner's place (`places.home_of`). With two rooms of his ("my room" from Malik), the scene's building decides, else the one at home. A time skip's "home" goes there too, instead of a made-up "Malik's place".
- **Venues have no rooms** on purpose. A building that lists rooms turns any other room into "somewhere in the building", which is wrong for a stadium.

**The SETTING section** (`setting.py`). Every character's and the narrator's turn prompt gets, right after the scene state:
- **Here:** the building's summary and details, and the room's own when they're in a room;
- **Other rooms of the building,** with each door as it is now;
- **Places named in the last two messages:** the summary only, at most 3;
- **The names of the other places,** so the model uses them instead of inventing a bar.

It's capped at 1,800 characters (one place's text at 560), cutting the name list first, then the mentioned places. It never says who is where (that stays with each character's own scene view), and `regulars` and `story_use` are never sent. No model calls.

**Known limits:**
- Party noise isn't modelled: at the Pike house an open door still lets normal talk through word for word, as at any home.
- Anyone at the Rat or the Pike house at a night skip counts as out partying.
- A listener at a downstairs door of the Pike house is placed in the Upstairs Hallway, the only hallway on file.
- The hotel isn't a home, so an open door there carries only calls and noises. Lakeside Village counts as one through Maddie's room.
- The scene-reading call isn't given the place names. Aliases map its words onto the file instead.
- No calendar or in-story clock yet (Phase D below).

Tests: `tests/test_world_places.py`. Live check: `python tools/live/live_places.py` (ROADMAP "Tests to run", item 10).

## The Dec 5 brainstorm

### Do you need one?

**Yes, but a small, place-driven one, not a big keyword lorebook.** Reasons specific to this engine:

1. **A 9B model makes up real places.** Without help it will put women's soccer at Hard Rock Stadium, or describe a campus that looks like a generic Ivy League school. Real settings punish errors more than fictional ones.
2. **Location labels drift.** `scene_manager.py` stores free-text labels, so "the Rat", "Rathskeller" and "student center bar" become three places. `/continue <place>` and off-screen scenes need one canonical name. SCENE_TRACKING.md already notes "no automatic room aliases".
3. **Consistency across sessions.** If Bonnie's apartment has a balcony over Brickell on Monday, it should still have one on Thursday.
4. **Characters need somewhere to be.** Off-screen life (Maddie's dusk runs round the lake, Malik's early film sessions) only works if those places exist for the model.

**Why not a classic V2 lorebook:** keyword triggers fire on common words ("field", "lake", "party"). This engine already knows where everyone is, and that's a better trigger.

### Design

One file per pack: `stories/<pack>/places.json`.

```json
{
  "places": [
    {
      "name": "Cobb Stadium",
      "aliases": ["Cobb", "the soccer stadium", "home pitch"],
      "kind": "campus",
      "inside": null,
      "summary": "Women's soccer and track stadium on San Amaro Drive, just south of the Hecht Athletic Center.",
      "details": "Soccer pitch inside an eight-lane rubber track; small stands; floodlights for evening games; the team locker room is a short walk away.",
      "regulars": ["Bonnie", "Maddie"],
      "story_use": "Home games, scrimmages, the camp-invite decision."
    }
  ]
}
```

| Field | Job |
|---|---|
| `name` | Canonical label. The scene manager saves this one |
| `aliases` | Other words that mean this place. Used to normalize labels and spot mentions |
| `kind` | `campus`, `miami` or `private` (someone's apartment or car) |
| `inside` | Parent place, for nesting: The Rat is inside the Shalala Student Center |
| `summary` | One line, used when the place is mentioned |
| `details` | 2 or 3 sensory facts, used only when a scene is happening there |
| `regulars` | Who goes there; ties into each character's off-screen life |
| `story_use` | Author note, never sent |

#### What gets sent, and when

| Tier | When | Cost |
|---|---|---|
| **Index** | Always: a one-line list of canonical names | About 300 characters |
| **Current place** | The scene's location (or the `/continue` place) matches a name or alias → `summary` + `details`, plus its parent's summary | About 400 characters |
| **Mentioned places** | A name or alias appears in the last 2 messages → `summary` only, at most 3 | About 300 characters |

Cap the total at about 1,000 characters per turn. That's less than one character card.

#### Where it plugs in

1. `story_pack.py`: load and check `places.json` (duplicate names or aliases, and an `inside` that doesn't exist).
2. `scene_manager.py`: give the extraction prompt the index ("use these names when they fit"), and map aliases to the canonical name in `match_location` / `same_place`.
3. `prompts.py`: a `SETTING:` section in the character and narrator prompts, built from the three tiers.
4. Narrator: give it the current place's `details`, so it can describe it consistently.

#### Build it in phases

| Phase | What | Code |
|---|---|---|
| A | Write `places.json` and paste the index into `story.json`'s `plot.outline` by hand | None |
| B | Loader + current-place injection | Small |
| C | Alias matching in the scene manager | Small |
| D | Mentioned-place injection; a simple calendar (game days, Trivia Tuesday) | Medium |

Phase A alone fixes most errors about real places. Do B and C once the story is playable.

### Realism policy

- **Use real public landmarks** (stadiums, the lake, neighborhoods) for flavor. Keep their basic facts right.
- **Make up the inside details** (locker rooms, apartments, which table at the Rat) and small businesses. A wrong menu or opening time is worse than an invented one.
- **Real organizations with a history:** Pi Kappa Alpha is real and has had suspensions at UM. Using it is fine for fiction, but a made-up fraternity name avoids the baggage. Your call.

### Starter list

These facts were checked on Dec 5, 2026, unless marked *(general knowledge, please verify)*.

**Campus (Coral Gables)**

| Place | Summary | Regulars / use |
|---|---|---|
| Cobb Stadium | Home of women's soccer and track, on San Amaro Drive south of the Hecht Athletic Center; pitch inside an eight-lane track | Bonnie, Maddie: games and scrimmages |
| Hecht Athletic Center | Athletics building just north of Cobb (the training room inside is made up) | The trainers' room, where Bonnie's ankle could come out |
| Lake Osceola | Man-made lake at the center of campus; swimming in it means expulsion | Maddie's dusk runs; late-night talks |
| Shalala Student Center | Overlooks the lake; lounges, a piano, events | Social scenes |
| The Rathskeller ("the Rat") | Student pub and restaurant inside the student center; lake-view gliders outside, live bands, Trivia Tuesdays | Rivalry trivia nights; team hangouts |
| The Rock Plaza | The U statue, a popular photo spot | Bonnie's photo moments; public confrontations |
| Richter Library | Main library | Maddie studying |
| Miami Herbert Business School | Oak-shaded courtyard | Maddie's marketing classes |
| Student Housing Village | Newer housing on the shore of the lake | Where some of the cast lives |
| Carol Soffer Indoor Practice Facility | Football's indoor practice facility | Malik's practices and film sessions |

**Miami** *(general knowledge, please verify)*

| Place | Use |
|---|---|
| Hard Rock Stadium, Miami Gardens | Hurricanes football home games; Bonnie in the stands |
| Coconut Grove / CocoWalk | Dates and team dinners near campus |
| Miracle Mile, Coral Gables | Shopping and dinner close to campus |
| Venetian Pool, Coral Gables | A memorable date or team-bonding scene |
| Brickell | Bars, apartments and nightlife |
| Wynwood (Wynwood Walls) | Murals and photos; Bonnie's sketching |
| Design District | High-end fashion; Bonnie's natural habitat |
| South Beach / Ocean Drive | Beach days and clubs; Malik's nightlife |
| Little Havana / Calle Ocho | Food, music, Domino Park |
| Key Biscayne / Crandon Park | Beach runs and a quieter escape |

**Private** (made up; add details as the story establishes them): Bonnie's apartment, Malik's apartment (where he cooks), the Pike house, the team locker room, Bonnie's Mustang.

### Calendar hooks

Calendar facts give the story stakes and a structure:
- Women's soccer runs from August to November, ending with the ACC tournament. The camp invite is decided after it.
- Football runs from September to December, with home games at Hard Rock Stadium.
- Weekly: Trivia Tuesday at the Rat; game days; practices.

### Sources

- [The Miami Hurricane: iconic landmarks](https://themiamihurricane.com/2025/04/08/the-iconic-landmarks-and-architecture-that-shape-the-u/)
- [UM News: ten photo spots on campus](https://news.miami.edu/admissions/stories/2022/01/ten-spots-for-photo-ops-on-campus.html)
- [Lake Osceola (Wikipedia)](https://en.wikipedia.org/wiki/Lake_Osceola_(Coral_Gables))
- [The Rat (UM events)](https://events.miami.edu/the_rat_766)
- [Cobb Stadium (miamihurricanes.com)](https://miamihurricanes.com/facilities/cobb-stadium/)
- [Carol Soffer Indoor Practice Facility](https://miamihurricanes.com/facilities/carol-soffer-indoor-practice-facility)
- [UM Greek life chapter statuses](https://doso.studentaffairs.miami.edu/units/greek-life/chapter-statuses/index.html)
- [Pike suspended (2013, The Miami Hurricane)](https://themiamihurricane.com/2013/11/14/pi-kappa-alpha-fraternity-suspended-from-campus/)
