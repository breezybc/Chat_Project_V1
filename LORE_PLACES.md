# Places lore: brainstorm

Dec 5, 2026. For the Miami soccer story (Bonnie vs Maddie).

## Do you need one?

**Yes, but a small, place-driven one, not a big keyword lorebook.** Reasons specific to this engine:

1. **A 9B model makes up real places.** Without help it will put women's soccer at Hard Rock Stadium, or describe a campus that looks like a generic Ivy League school. Real settings punish errors more than fictional ones.
2. **Location labels drift.** `scene_manager.py` stores free-text labels, so "the Rat", "Rathskeller" and "student center bar" become three places. `/continue <place>` and off-screen scenes need one canonical name. SCENE_TRACKING.md already notes "no automatic room aliases".
3. **Consistency across sessions.** If Bonnie's apartment has a balcony over Brickell on Monday, it should still have one on Thursday.
4. **Characters need somewhere to be.** Off-screen life (Maddie's dusk runs round the lake, Malik's early film sessions) only works if those places exist for the model.

**Why not a classic V2 lorebook:** keyword triggers fire on common words ("field", "lake", "party"). This engine already knows where everyone is, and that's a better trigger.

## Design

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

### What gets sent, and when

| Tier | When | Cost |
|---|---|---|
| **Index** | Always: a one-line list of canonical names | About 300 characters |
| **Current place** | The scene's location (or the `/continue` place) matches a name or alias → `summary` + `details`, plus its parent's summary | About 400 characters |
| **Mentioned places** | A name or alias appears in the last 2 messages → `summary` only, at most 3 | About 300 characters |

Cap the total at about 1,000 characters per turn. That's less than one character card.

### Where it plugs in

1. `story_pack.py`: load and check `places.json` (duplicate names or aliases, and an `inside` that doesn't exist).
2. `scene_manager.py`: give the extraction prompt the index ("use these names when they fit"), and map aliases to the canonical name in `match_location` / `same_place`.
3. `prompts.py`: a `SETTING:` section in the character and narrator prompts, built from the three tiers.
4. Narrator: give it the current place's `details`, so it can describe it consistently.

### Build it in phases

| Phase | What | Code |
|---|---|---|
| A | Write `places.json` and paste the index into `story.json`'s `plot.outline` by hand | None |
| B | Loader + current-place injection | Small |
| C | Alias matching in the scene manager | Small |
| D | Mentioned-place injection; a simple calendar (game days, Trivia Tuesday) | Medium |

Phase A alone fixes most errors about real places. Do B and C once the story is playable.

## Realism policy

- **Use real public landmarks** (stadiums, the lake, neighborhoods) for flavor. Keep their basic facts right.
- **Make up the inside details** (locker rooms, apartments, which table at the Rat) and small businesses. A wrong menu or opening time is worse than an invented one.
- **Real organizations with a history:** Pi Kappa Alpha is real and has had suspensions at UM. Using it is fine for fiction, but a made-up fraternity name avoids the baggage. Your call.

## Starter list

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

## Calendar hooks

Calendar facts give the story stakes and a structure:
- Women's soccer runs from August to November, ending with the ACC tournament. The camp invite is decided after it.
- Football runs from September to December, with home games at Hard Rock Stadium.
- Weekly: Trivia Tuesday at the Rat; game days; practices.

## Sources

- [The Miami Hurricane: iconic landmarks](https://themiamihurricane.com/2025/04/08/the-iconic-landmarks-and-architecture-that-shape-the-u/)
- [UM News: ten photo spots on campus](https://news.miami.edu/admissions/stories/2022/01/ten-spots-for-photo-ops-on-campus.html)
- [Lake Osceola (Wikipedia)](https://en.wikipedia.org/wiki/Lake_Osceola_(Coral_Gables))
- [The Rat (UM events)](https://events.miami.edu/the_rat_766)
- [Cobb Stadium (miamihurricanes.com)](https://miamihurricanes.com/facilities/cobb-stadium/)
- [Carol Soffer Indoor Practice Facility](https://miamihurricanes.com/facilities/carol-soffer-indoor-practice-facility)
- [UM Greek life chapter statuses](https://doso.studentaffairs.miami.edu/units/greek-life/chapter-statuses/index.html)
- [Pike suspended (2013, The Miami Hurricane)](https://themiamihurricane.com/2013/11/14/pi-kappa-alpha-fraternity-suspended-from-campus/)
