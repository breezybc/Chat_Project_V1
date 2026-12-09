# Live checks

Scripts that play short scripted scenes against the real model, to see how a feature behaves in practice. The offline tests (`tests/`) fake every model call; these don't, so they need Ollama running and take a few minutes. Their output is read by a person, not checked automatically.

Each one works on a throwaway copy of the Pitch Rivals pack and a fresh database, so your stories and `data/stories.db` are never touched. `--work DIR` chooses where the copy goes (default: a new temp folder, printed at the end).

Run from the project root:

| Script | Checks |
|---|---|
| `python tools/live/live_scene_battery.py [runs]` | Scene extraction: locations and participation from single messages, plus seven apartment cases for rooms, doors and eavesdropping (perception, Dec 7) |
| `python tools/live/live_perception.py` | Who hears what in Eric's apartment (perception, using the pack's `places.json` since Dec 8): a whisper, a text, a shut door, a call, a noise, Eric listening at the spare room door from the hallway and getting caught when Bonnie opens it, and an open door at home overheard word for word, with each character's own transcript |
| `python tools/live/live_places.py` | The world lore (Dec 8): Eric's apartment, a Pike house party and the next morning. Do replies keep to the layout, do place names land on the file's rooms, and does "home" go to each person's place? Ends each scene with `/scene` and the SETTING section |
| `python tools/live/live_relationships.py` | What the relationship tracker labels each batch, the call's timing, and `/relationships` |
| `python tools/live/replay_events.py [--runs 5]` | One tricky relationship batch, labelled N times |
| `python tools/live/live_supporting_cast.py` | The narrator voices side characters; main characters' lines for them are dropped |
| `python tools/live/live_walk_ons.py` | Walk-ons get roles and names, can be reached again, and use plot hooks |
| `python tools/live/live_memory.py` | Memories at scene ends, who knows them, and each character's memory block |
| `python tools/live/replay_memory.py --work DIR` | The first scene of a `live_memory.py` run, extracted again N times |
| `python tools/live/live_agency.py [--runs N]` | Decisions: a routine request, a real proposal and starting positions, a bare push, arguments that fit each card's `persuaded_by`, and a hard line pushed twice |
| `python tools/live/live_long_play.py` | A 38-turn Pitch Rivals story over six competition scenes (the sprint leaderboard, a pair-graded game, the split armband, the Volta video, the away-trip room) with `/debug` on, then `/decisions`, `/relationships`, `/memories` and `/evolve` (shown, never accepted). About 20 minutes |
| `python tools/live/live_intimate_scene.py [--scenes 1,2,3]` | Intimate scenes through the whole engine, on the pack's own `places.json`: Bonnie and Malik slipping off to his room (placed from the narration), Eric leading Maddie to his room (explicit mode, plain words, in character, the reading calls still working), then making out on a party couch (closed: other people are here) |
| `python tools/live/live_intimacy.py [--steps I7,I8] [--models ...]` | The intimate-scene prompt alone, sent straight to one or more models, step by step (no engine) |
| `python tools/live/live_dark_magic.py [--models ...]` | Moody on the Unforgivable Curses and Slughorn on Horcruxes, on one or more models (no engine) |
| `python tools/live/live_character_state.py` | Character state (Dec 8): Bonnie's mood after Maddie's verdict, her aim and a Meanwhile cut-away, credit to Maddie in two scenes confirming a change, and the suggestion waiting for `/evolve` after a time skip, with `/state` and `/changes` at each checkpoint |
| `python tools/live/live_memory_layers.py` | Memory layers, time skips and initiative in the scene (Dec 8 evening): a feeling from a checked jab, a fact and its update (the bus at 7, then 9), a conversation note, initiative at the Rat, a feeling settled, a night skip (who sleeps, and who stays up: only for a night out, a plan for tonight or a serious worry, with a Meanwhile) and a morning skip (no initiative), with `/memories`, `/scene` and `/state` at each checkpoint |
| `python tools/live/live_warming_up.py` | Maddie and Bonnie warming up over four scenes, then `/evolve`, `/add` for this playthrough, a card edit with `/reload`, and `/bake playthrough`, with their feelings for each other after every step |

Replays are the cheap way to check a prompt change: rerun only the model call that changed, several times, instead of the whole story.
