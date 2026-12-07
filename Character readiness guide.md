# Character readiness guide

Dec 2, 2026 · @Eric Zhang

## 1. Cleanup: the old characters/ folder

You did delete it on your computer. `C:\Users\EricZhang\Project_v1` has no `characters/` folder, and no code there imports from it. It is still on GitHub, because deleting a file locally doesn't remove it from the repo when you upload by hand.

On GitHub (breezybc/Chat\_Project\_V1) these are left over and safe to delete:

- `characters/` (character\_a.py, character\_b.py, character\_c.py, user\_character.py and its `__pycache__`)
- `__pycache__/` at the top level (compiled files; your `.gitignore` already excludes them locally)

To delete a folder on github.com: open the folder, click the **...** menu at the top right of the file list, choose **Delete directory**, then **Commit changes**. I couldn't do it for you because this project has no GitHub account connected.

The repo also lags your computer. `agency.py`, `tests/test_agency.py` and `tests/live_agency_battery.py` exist only locally, and README, ROADMAP, STORY\_PACKS and most .py files are newer locally. Upload those so the repo matches.

## 2. Fix these before writing real personalities

Four fixes matter before you write characters, because they change what you write. The rest can follow during initiative work.

**Do first**

| Gap | What happens now | Fix |
| --- | --- | --- |
| Unknown fields vanish silently | `story_pack.py` copies only the fields it knows. A typo like `"goal"` or a new field you add is dropped with no warning. | Warn on unknown keys when a pack loads, then add new fields to the loader on purpose. |
| No per-character voice examples | The `examples/` turns are shared and matched by focus and intensity, not by speaker. Alex, Jordan and Taylor get the same sample, so they drift toward one voice. | Add an optional `speaker:` line to example front matter and prefer the current speaker's example. Or add a `voice_lines` field (below). |
| Every character sees all fixed facts | `_story_section` puts `plot.fixed_facts` ("Mr. Hale is alive and hiding") in every character's prompt. A 9B model leaks what it's told. | Show fixed facts only to the narrator and the agency checker, or give each fact a `known_by` list and show characters only their own. **Built Dec 6:** `known_by` on fixed facts (STORY_PACKS.md). |
| Pronouns are blank | All four starter characters have `"pronouns": ""`. The model guesses and may switch. | Fill them in, or make the loader warn when empty. |

**Next, with initiative**

- Goals are a flat list. The router and agency can't tell the urgent goal from the background one. Put the active goal first, or add `current_intention` (section 4).
- `trust` numbers feed the agency arithmetic but never reach the character prompt; only the `note` does. Keep each note consistent with its number.
- `persuaded_by` and `hard_lines` reach the agency checker but there's no example turn of a refusal or a negotiation. Add one of each to `examples/` (ROADMAP Phase 5 already plans this).
- The user character's profile only sends name, pronouns, description and personality. That's fine: don't give Eric goals or secrets, since the model could start acting for him.
- The narrator's cast list uses `description`, so each description has to say who the person is in one line, not only how they look.

**Token check.** A full profile like Alex's adds about 400 to 500 tokens, and the whole character system prompt is roughly 1,500 to 2,000. With `NUM_CTX = 16384` that leaves room, but each extra field costs every turn, for every character.

## 3. Criteria for a robust character

A robust character is one the model can predict: given any moment, the fields say what this person wants, what they'd refuse, and how they'd sound. Six tests cover it.

1. **Behaviour, not adjectives.** "Cracks a joke when the room goes quiet" beats "funny". Adjectives make every character the same helpful narrator.
2. **A want that creates scenes.** At least one goal that pulls against another character's goal or the user's plans.
3. **A real limit.** One or two hard lines and one fear that the plot can press on.
4. **A distinct voice you can hear.** Speech style plus 2 or 3 sample lines nobody else in the cast would say.
5. **A tie to everyone.** A relationship note for each other character, with a reason, not just a label.
6. **Something to hide.** One secret with a cost if it comes out, and a hint of what would make them tell.

**Field by field**

| Field | Robust when | Weak | Strong |
| --- | --- | --- | --- |
| `description` | One line: role in the story plus one visible detail. The narrator uses it. | "Eric's friend." | "Eric's oldest friend; always in a borrowed jacket, always first through the door." |
| `personality` | 3 to 5 behaviours, including what they do under stress. One contradiction. | "Outgoing, confident, impulsive." | "Talks first and thinks later. Teases the people Alex likes. Goes quiet and sulky when ignored. Brave for others, a coward about their own problems." |
| `speech_style` | Rhythm, word choice, one verbal habit. | "Casual." | "Short bursts, nicknames for everyone, swears mildly ('bloody'), never finishes an apology." |
| `goals` | Concrete, with a target and ideally a deadline. Active goal first. | "Be curious." | "Get the box open before Thursday." |
| `values` | What they protect, phrased so it can clash with a proposal. | "Kindness." | "Never leaves a friend to face trouble alone." |
| `fears` | Specific and pressable by the plot. | "Failure." | "Being the one who gets everyone caught." |
| `hard_lines` | 1 or 2, narrow and specific. Too many and they refuse everything. | "Anything risky." | "Breaking in anywhere a person could get hurt." |
| `persuaded_by` | 2 or 3 argument types that work on this person and not on others. | "Good arguments." | "A dare. Proof on paper. Eric asking as a friend." |
| `temperament` | Picked to contrast with the cast. Don't make everyone steady. |  |  |
| `relationships` | Every other character, trust number plus a note with a reason and a tension. | "Friends." | "Trusts Jordan's brains, not Jordan's nerve, since the fire drill." |
| `secrets` | A cost if revealed, and who'd be hurt. | "Has a past." | "Owes forty pounds to the pier arcade owner and is dodging him." |
| `knowledge` | Facts that only this character can bring to the plot. Clues, not trivia. | "Knows the town." | "Mr. Hale paid Alex to carry boxes up from the cellar." |

The starter Alex already passes most of these except `personality` (adjective list) and `speech_style` (thin).

## 4. New fields to add

Add three fields now and three with initiative. Each needs a loader change in `story_pack.py` and a line in `prompts.py`, or it is silently ignored (section 2).

| Field | Type | When | What it does | Character Card V2 equivalent |
| --- | --- | --- | --- | --- |
| `voice_lines` | 2 to 3 strings | Now | Short sample lines in the character's own voice, shown in their system prompt. The single biggest lever for distinct voices on a small model. | `mes_example` |
| `appearance` | text, 1 line | Now | Two or three visible details the narration can reuse (a scar, a coat, how they move). Keeps physical description consistent. | part of `description` |
| `under_stress` | text, 1 line | Now | What they do when scared or cornered. Feeds high-intensity turns, where 9B models fall back on generic heroics. | part of `personality` |
| `current_intention` | text, 1 line | With initiative | What they're trying to do right now, e.g. "Search the shop cellar tonight without telling Jordan." The pack sets a starting one; the engine updates it after their turns and stores it in the state snapshot so undo restores it. | none (runtime state) |
| `initiative` | low / medium / high | With initiative | How readily they act alone. Separate from temperament: a stubborn character can still be passive. Sets the cap on solo actions. | none |
| `routine` | text, 1 line | With initiative | What they do when nothing is happening (where they go, what they fiddle with). Gives off-screen scenes and "Meanwhile..." beats something true to draw on. | `scenario` (loosely) |

Not worth adding: V2's `first_mes` and `alternate_greetings` (your story opens from the premise, not a greeting), `creator_notes` and `tags` (not sent to the model). V2's `character_book` (keyword-triggered lore) is worth revisiting in Phase 4 for town lore, not for characters.

**Secrets** stay a list of strings, but write the reveal condition into the sentence: "...and would only admit it if the arcade owner turns up." That gives the model a trigger without a new field.

## 5. What works for a 9B model

Keep each character file to about **300 to 500 tokens** (roughly 1,200 to 2,000 characters of JSON). Character-card guides aim for 500 to 1,000 tokens on large hosted models; a 9B model forgets parts of a long card at random, and your engine sends every character's full profile on every turn.

- **Concrete beats abstract.** Small models copy surface detail well and infer poorly. Write actions, objects, names and numbers.
- **Show the voice, don't describe it.** Example lines steer tone and length more than any description. Write them at the length you want real turns to be.
- **Vary the examples.** Repeated gestures in examples ("grins", "grins") become tics. Use a different action in each.
- **Say it once.** Each fact in one field only. Repeating a trait across personality, values and speech style over-weights it.
- **Positive phrasing.** "Answers questions with a question" works better than "doesn't give straight answers"; small models sometimes act out the negated words.
- **Few, narrow limits.** One or two hard lines. Every extra one makes agreement less likely across the board.
- **Contrast the cast.** Give each character a different temperament, speech rhythm and `persuaded_by`. Side by side, a 9B model blurs similar characters together.
- **Never script the user.** Don't describe what Eric does or feels in another character's file. Models read that as permission to write the user's actions.
- **Test with /retry.** After editing a character, `/reload` then `/retry` the same moment 3 times. If the three turns sound alike and in character, the card works.

## 6. Template and checklist

Copy this into `stories/<pack>/characters/<name>.json`. Fields marked NEW need the loader change from section 4 first; until then, leave them out.

```json
{
  "name": "",
  "pronouns": "she/her | he/him | they/them",
  "description": "Role in the story + one visible detail, one line.",
  "appearance": "NEW. 2-3 visible details the narration can reuse.",
  "personality": "3-5 behaviours incl. one contradiction. 'Does X when Y.'",
  "under_stress": "NEW. What they do when scared or cornered.",
  "speech_style": "Rhythm, word choice, one verbal habit.",
  "voice_lines": [
    "NEW. A line only this character would say.",
    "A line showing how they push back.",
    "A line showing how they joke or comfort."
  ],
  "temperament": "easygoing | steady | stubborn",
  "goals": ["Active, concrete goal with a deadline (first).", "Longer-term goal."],
  "values": ["What they protect, phrased so a proposal can clash with it."],
  "fears": ["A specific fear the plot can press on."],
  "hard_lines": ["One narrow thing they will never do."],
  "persuaded_by": ["Argument type 1", "Argument type 2"],
  "relationships": {
    "OtherName": {"trust": 0, "note": "Feeling + the reason + one tension."}
  },
  "secrets": ["The secret, its cost, and what would make them tell."],
  "knowledge": ["A clue only they can bring to the plot."]
}
```

**Before you call a character done**

- [ ] Pronouns filled in
- [ ] Description names their role and one visible detail
- [ ] Personality is behaviours, not adjectives, and includes one contradiction
- [ ] Speech style has a habit you could spot without the name tag
- [ ] 2 or 3 voice lines nobody else in the cast would say
- [ ] Active goal is first, concrete, and pulls against someone
- [ ] At most 2 hard lines, each narrow
- [ ] persuaded\_by differs from every other character's
- [ ] Temperament differs from at least one castmate's
- [ ] A relationship entry for every other character, trust matching the note
- [ ] One secret with a cost and a reveal trigger
- [ ] No lines describing what the user character does or feels
- [ ] File is about 1,200 to 2,000 characters
- [ ] Passed the /reload + 3x /retry test

**Pack-level checks**

- [ ] One example turn per character in their voice (once `speaker:` is supported)
- [ ] One example of a refusal and one of a negotiation
- [ ] Fixed facts hidden from characters who shouldn't know them

## Sources

- [Character Card V2 examples (bradennapier)](https://github.com/bradennapier/character-cards-v2/blob/main/examples.md): the V2 field set (description, personality, scenario, first\_mes, mes\_example, system\_prompt, post\_history\_instructions, character\_book)
- [SillyTavern: character design](https://docs.sillytavern.app/usage/core-concepts/characterdesign): which fields are permanent, why example dialogue sets voice, token budget relative to context
- [MinimALIstic (Ali:Chat Lite) guide](https://rentry.org/kingbri-chara-guide): about 600-token cards, 2 to 3 short examples, vary repeated actions, keep lore out of the card
- [pixi's practical modern botmaking](https://rentry.org/pixiguide): 500 to 1,000 tokens per card, long cards get forgotten at random, give a speech quirk, never describe the user's actions
- Your local code at `C:\Users\EricZhang\Project_v1` (prompts.py, story\_pack.py, agency.py, llm\_client.py), read on 2 Dec 2026
