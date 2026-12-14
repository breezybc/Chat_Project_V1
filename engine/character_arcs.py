"""How each character develops in one playthrough.

The card file is the character as the author wrote them. Each playthrough
keeps its own copy of the cards, taken when it starts (Eric, Dec 11;
conversation.py, `cards`), so editing a card file changes new playthroughs
only, and a running one by /card update. What happens in one playthrough
changes the people in it, and only there. /evolve (on your choice, or offered at a milestone)
proposes changes; the ones you accept become that playthrough's version of
the character, from the next message on.

The changes use the card's change-list format (card_edits.py) and are
applied on top of the card at load time:

- They're stored per thread in `character_arcs` (storage.py), as a snapshot
  of the character's whole change list, tied to the newest message when you
  accepted them. /undo of that message, or /retry of its batch, brings back
  the version from before; /fork copies them.
- The list keeps only what is current: a change to text an earlier change
  put in updates that entry (card_edits.merge_change).
- Pinned card text can't be touched. Text the card file already has (after
  /bake took this playthrough's version in) is skipped quietly.
- They're applied on top of the playthrough's copy of the card; /card update
  can bring a card file's edits into that copy, with these still on top.
"""

import datetime

from card_edits import apply_changes, make_entry, merge_change, next_change_id

# Most memories shown to /evolve: the most important ones the character knows.
EVOLVE_MEMORIES = 12


def evolve_profile(card_profile, changes):
    """The character as they are in this playthrough: their card profile with
    the playthrough's changes applied. Returns (profile, warnings)."""
    return apply_changes(card_profile, changes, card_profile.get("pinned") or [], lenient=True)


def add_changes(card_profile, changes, accepted, today=None):
    """The playthrough's change list with `accepted` proposals added (or
    merged into the entries they update). Returns the new list."""
    date = (today or datetime.date.today()).isoformat()
    pins = card_profile.get("pinned") or []
    changes = list(changes)
    for proposal in accepted:
        entry = make_entry(proposal, next_change_id(changes), date)
        changes, _ = merge_change(card_profile, changes, entry, pins)
    return changes


def remembered_lines(memories, name, limit=EVOLVE_MEMORIES):
    """What `name` knows from the memory store, most important first, as
    "Day N: text" lines for /evolve."""
    known = [m for m in memories if name in (m.get("knowers") or [])]
    known.sort(key=lambda m: (-m.get("importance", 2), -m["id"]))
    lines = []
    for memory in sorted(known[:limit], key=lambda m: m["id"]):
        text = memory["text"]
        if memory.get("layer") == "emotional":
            # Their own feeling (memory.py's emotional layer): "feels hurt by Maddie: ..."
            felt = "feels" if memory.get("status") == "open" else "felt"
            text = f"{felt} {memory.get('attribute') or ''} {memory.get('subject') or ''}: {text}"
        lines.append(f"Day {(memory.get('story_day') or 0) + 1}: {text}")
    return lines


def describe_changes(changes):
    """One line per change, for /card."""
    lines = []
    for change in changes:
        action = change.get("action", "add")
        where = change.get("field", "?")
        if action == "add":
            what = f"+ {change.get('text', '')}"
        elif action == "replace":
            what = f"{change.get('old', '')}  ->  {change.get('text', '')}"
        else:
            what = f"- {change.get('old', '')}"
        reason = f"  (why: {change['reason']})" if change.get("reason") else ""
        yours = "  [yours, pinned]" if change.get("by") == "user" else ""
        lines.append(f"  #{change.get('id', '?')} {where}: {what}{reason}{yours}")
    return lines
