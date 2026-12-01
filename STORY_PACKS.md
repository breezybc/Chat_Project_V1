# Writing story packs

Each story is a folder under `stories/`. The app imports every pack when it starts and whenever you type `/reload`, so you can edit files while it's running.

```
stories/locked_box/
  story.json          title, premise, narration voice, plot, narrator
  characters/*.json   one file per character
  style.md            the writing style, described in plain words
  examples/*.md       sample turns written in that style
```

`stories/locked_box` is a working example. Its plot, goals and secrets are placeholders, so replace them freely.

## story.json

```json
{
  "title": "The Locked Box",
  "premise": "Two or three sentences that set up the story.",
  "narration": { "person": "third", "tense": "present" },
  "narrator": true,
  "plot": {
    "outline": ["Where the story stands and what's in play."],
    "fixed_facts": ["Truths the story must never contradict."]
  }
}
```

- **title** links the pack to its saved conversations. If you rename it, the app treats it as a new story; the old conversations keep the previous version.
- **narration.tense** is `present` ("Alex grins") or `past` ("Alex grinned"). Narration is always third person.
- **narrator** turns the optional Narrator on by default. `/narrator on|off` overrides it for one conversation.
- **plot.fixed_facts** are true in the story even when the characters don't know them, such as a hidden culprit or where a key is. The characters won't contradict them, but they can still be surprised by them.

## Characters

```json
{
  "name": "Jordan",
  "pronouns": "",
  "description": "One line on who they are.",
  "personality": "How they think and behave. Required.",
  "speech_style": "How they talk.",
  "goals": ["What they want. Goals drive the decisions they make on their own."],
  "secrets": ["What they hide. Revealed only when the story gives a strong reason."],
  "knowledge": ["Things they know that others may not."]
}
```

Exactly one character has `"is_user": true`; that's you. Only `name` and `personality` are required.

Fill in `pronouns` for every character, yours included; otherwise the model guesses and may switch between replies. Good goals give characters something to do when you're quiet: "Find out who sent the letters" drives more story than "Be curious."

## style.md

Describe the style in plain words: sentence length, pace, how much description, the tone of the humour, how dialogue sounds. A short list of concrete traits works better than adjectives like "engaging" or "immersive". Naming an author is fine, but the example turns teach the style more reliably than the name.

## Example turns (where the style is trained)

Each example file is one turn by one character, written exactly the way you want the model to write:

```
---
focus: action
intensity: high
context: A tall bookshelf starts to topple toward the group.
---
*The shelf groans, tips, and Taylor is already moving...*
"Get out from under it!"
```

- **focus** is `dialogue`, `action` or `mixed`, and **intensity** is `low`, `medium` or `high`. The router rates every moment with these same labels, and the app shows the character the one example that matches best, so give each kind of moment you care about an example.
- **context** is one line saying what happened just before.
- Use `*asterisks*` for narration and quotation marks for speech, in the story's tense.
- Keep each example the length you want that kind of turn to be. The model copies length as much as it copies style.
- Write original text. Don't paste passages from published books, especially into a public repository.

### A quick loop for tuning the style

1. Play until you reach a moment you don't like.
2. Edit `style.md` or an example (or add one).
3. Type `/reload`, then `/retry`. The same moment is regenerated with the new style.

`/debug` shows how the router rated the moment, and so which example was used. `/length` forces a tier when you want to test a specific example.

## Checking a pack

If a pack has a problem (invalid JSON, no user character, an unknown focus), the app says which file and what's wrong when it starts or reloads, and keeps loading the other packs.
