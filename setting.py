"""World lore for the prompts: the SETTING section (Phase 4.5, ROADMAP task
11; LORE_PLACES.md). No model calls.

A pack's places.json (story_pack.load_places, places.py) gives each place a
"summary" (one line) and "details" (what it looks like, its layout, what is
in it). Each speaker's turn prompt, and the narrator's, gets:
- Here: the place they are in, its building's summary and details, and the
  room's own when they are in a room;
- the building's other rooms, with each door's state now (scene state
  version 3, perception.door), so a character knows where the hallway, the
  bathroom and the balcony are and which doors are shut;
- places named in the last two messages: the summary only, at most
  MENTIONED;
- the names of the story's other places, so the model uses them instead of
  inventing a stadium or a bar.
Only places are described, never who is in them: where people are stays
with the scene description (scene_manager.describe_for), which goes by what
each character perceived. "regulars" and "story_use" are author notes and
are never sent. The section stays under LIMIT characters; the index of
names is cut first, then the mentioned places.
"""

import re

import perception
from presence import place_parts

LIMIT = 1800          # characters in the whole section
MENTIONED = 3         # places named in the last messages, summary only
TEXT_LIMIT = 560      # one place's summary and details together
HEADER = ("SETTING (the story's own places; keep to their layout and details, and don't invent rooms, "
          "landmarks or furniture that contradict them):")


def _clip(text, limit=TEXT_LIMIT):
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + "…"


def _describe(entry):
    return _clip(" ".join(part for part in (entry.get("summary"), entry.get("details")) if part))


def _building(label):
    return str(label or "").split("/")[0].strip()


def _top_level(places):
    return [entry for entry in places.entries if not entry.get("inside")]


def mentioned(places, text, skip=()):
    """The top-level places `text` names (their name or an alias, as whole
    words), in the order they first appear, without the buildings in
    `skip`."""
    if not places or not text:
        return []
    skipped = {_building(label).casefold() for label in skip if label}
    found = []
    for entry in _top_level(places):
        if entry["name"].casefold() in skipped:
            continue
        positions = []
        for name in [entry["name"], *entry.get("aliases", [])]:
            name = re.sub(r"^the\s+", "", name or "", flags=re.IGNORECASE)
            match = re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.IGNORECASE) if name else None
            if match:
                positions.append(match.start())
        if positions:
            found.append((min(positions), entry))
    return [entry for _, entry in sorted(found, key=lambda pair: pair[0])]


def _room_line(label, scene_state, places):
    name = perception.room_name(label)
    door = perception.door(label, scene_state or {}, places)
    return f"{name} (door {door})" if door else name


def block(places, location, scene_state=None, recent="", limit=LIMIT):
    """The SETTING section for someone at `location` (a label, or None when
    it isn't established), or "" without a places file. `scene_state` gives
    the doors' states now; `recent` is the text of the last messages, for
    the places named in it."""
    if not places:
        return ""
    must, extra = [], []
    building = places.entry(_building(location)) if location else None
    if building:
        must.append(f"Here: {building['label']}. {_describe(building)}".rstrip())
        room = places.entry(location) if len(place_parts(location)) > 1 else None
        if room is not None and room is not building:
            must.append(f"This room, {perception.room_name(room['label'])}: {_describe(room)}".rstrip())
        others = [label for label in places.rooms_of(building["label"])
                  if not (room is not None and perception.same_room(label, room["label"]))]
        if others:
            must.append(f"Other rooms of {building['label']}: "
                        + ", ".join(_room_line(label, scene_state, places) for label in others) + ".")
    named = mentioned(places, recent, skip=[location] if location else ())[:MENTIONED]
    for entry in named:
        extra.append(f"Mentioned just now: {entry['label']}: {_clip(entry.get('summary') or '', 200)}".rstrip(": "))
    shown = {entry["label"] for entry in named} | ({building["label"]} if building else set())
    index = [entry["label"] for entry in _top_level(places) if entry["label"] not in shown]
    lines = [HEADER, *must]
    for line in extra:
        if len("\n".join(lines + [line])) <= limit:
            lines.append(line)
    if index:
        room_left = limit - len("\n".join(lines)) - len("\nOther places in this story: .")
        names = []
        for label in index:
            if len(", ".join(names + [label])) > room_left:
                break
            names.append(label)
        if names:
            lines.append("Other places in this story: " + ", ".join(names) + ".")
    return "\n".join(lines) if len(lines) > 1 else ""
