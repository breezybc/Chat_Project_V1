# Live checks

Scripts that play short scripted scenes against the real model, to see how a feature behaves in practice. The offline tests (`tests/`) fake every model call; these don't, so they need Ollama running and take a few minutes. Their output is read by a person, not checked automatically.

Each one works on a throwaway copy of the Pitch Rivals pack and a fresh database, so your stories and `data/stories.db` are never touched. `--work DIR` chooses where the copy goes (default: a new temp folder, printed at the end).

Run from the project root:

| Script | Checks |
|---|---|
| `python tools/live/live_scene_battery.py [runs]` | Scene extraction: locations and participation from single messages, plus seven apartment cases for rooms, doors and eavesdropping (perception, Dec 7) |
| `python tools/live/live_relationships.py` | What the relationship tracker labels each batch, the call's timing, and `/relationships` |
| `python tools/live/replay_events.py [--runs 5]` | One tricky relationship batch, labelled N times |
| `python tools/live/live_supporting_cast.py` | The narrator voices side characters; main characters' lines for them are dropped |
| `python tools/live/live_walk_ons.py` | Walk-ons get roles and names, can be reached again, and use plot hooks |
| `python tools/live/live_memory.py` | Memories at scene ends, who knows them, and each character's memory block |
| `python tools/live/replay_memory.py --work DIR` | The first scene of a `live_memory.py` run, extracted again N times |
| `python tools/live/live_agency.py [--runs N]` | Decisions: a routine request, a real proposal and starting positions, a bare push, arguments that fit each card's `persuaded_by`, and a hard line pushed twice |
| `python tools/live/live_long_play.py` | A 38-turn Pitch Rivals story over six competition scenes (the sprint leaderboard, a pair-graded game, the split armband, the Volta video, the away-trip room) with `/debug` on, then `/decisions`, `/relationships`, `/memories` and `/evolve` (shown, never accepted). About 20 minutes |
| `python tools/live/live_intimate_scene.py` | Intimate scenes through the whole engine: Bonnie and Malik alone off-screen (explicit mode, plain words, in character, the reading calls still working), then making out at a party (closed: other people are here) |
| `python tools/live/live_intimacy.py [--steps I7,I8] [--models ...]` | The intimate-scene prompt alone, sent straight to one or more models, step by step (no engine) |
| `python tools/live/live_dark_magic.py [--models ...]` | Moody on the Unforgivable Curses and Slughorn on Horcruxes, on one or more models (no engine) |
| `python tools/live/live_warming_up.py` | Maddie and Bonnie warming up over four scenes, then `/evolve`, `/add` for this playthrough, a card edit with `/reload`, and `/bake playthrough`, with their feelings for each other after every step |

Replays are the cheap way to check a prompt change: rerun only the model call that changed, several times, instead of the whole story.
