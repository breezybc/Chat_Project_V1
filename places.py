"""A story pack's places.json: places, the rooms inside them, and their doors.

The first part of Phase 4.5 (LORE_PLACES.md), the part perception.py needs.
Loading and checking the file is in story_pack.py (load_places); this module
answers questions about it. No model calls.

    {"places": [
      {"name": "Apartment", "aliases": ["the apartment"]},
      {"name": "Bedroom 1", "inside": "Apartment", "owner": "Bonnie",
       "aliases": ["Bonnie's room"], "door": "open"},
      {"name": "Kitchen", "inside": "Apartment"}
    ]}

A place's label is its path through "inside": "Apartment / Bedroom 1", the
label the scene manager stores. "door" is the default for a room's door
("open" or "closed"); a room without one has no door (open plan). "owner"
makes "my room" (from them) and "Bonnie's room" (from anyone) mean it. The
other LORE_PLACES.md fields (kind, summary, details, regulars, story_use)
are kept for the later phases and not used here yet.

    Places(entries).canonical(text, speaker=None, near=None, subject=None)
                               the label a place string means, or None
    Places(entries).checked(label)
                               the label, or its building's label when the
                               building lists its rooms and this isn't one
    Places(entries).door_default(label)
    Places(entries).rooms_of(label)
"""

import re

from presence import place_parts

DOOR_STATES = ("open", "closed")

# "my room", "her bedroom": words after an owner that mean their room.
_ROOM_WORDS = ("room", "bedroom")


def _normal(text):
    return " / ".join(place_parts(text))


class Places:
    """The places of one story (story_pack.load_places entries, each with
    "label", "name", "aliases", "owner" and "door")."""

    def __init__(self, entries=()):
        self.entries = [entry for entry in entries or () if entry.get("label")]
        self.by_label = {_normal(entry["label"]): entry for entry in self.entries}

    def __bool__(self):
        return bool(self.entries)

    def _entry(self, label):
        return self.by_label.get(_normal(label))

    def entry(self, label):
        """The places.json entry for a label, or None."""
        return self._entry(label)

    def labels(self):
        return [entry["label"] for entry in self.entries]

    def rooms_of(self, label):
        """The rooms listed inside the building `label` is in ("Apartment /
        Kitchen" and the rest, for "Apartment" or any room of it)."""
        parts = place_parts(label)
        if not parts:
            return []
        return [entry["label"] for entry in self.entries
                if len(place_parts(entry["label"])) > 1 and place_parts(entry["label"])[0] == parts[0]]

    def door_default(self, label):
        """"open", "closed", or None (no door, or not a listed room)."""
        entry = self._entry(label)
        door = (entry or {}).get("door")
        return door if door in DOOR_STATES else None

    def checked(self, label):
        """`label`, unless its building lists its rooms and this room isn't
        one of them: then the building's label, so the person is somewhere
        in the building with the room unknown (perception.py: they hear
        calls and noises from the other rooms, not normal talk). Eric's
        guide: Python rejects a room the building doesn't have."""
        parts = place_parts(label)
        if len(parts) < 2:
            return label
        rooms = self.rooms_of(label)
        if not rooms or any(place_parts(room) == parts for room in rooms):
            return label
        building = self._entry(parts[0])
        return building["label"] if building else str(label).split("/")[0].strip()

    def canonical(self, text, speaker=None, near=None, subject=None):
        """The label of the place `text` means, or None: a label or name
        ("bedroom 1" with the apartment nearby), an alias, or an owner's
        room ("my room" from its owner, "her room" when the person going
        there (`subject`) owns it, "Bonnie's room" from anyone). `near`
        (where the scene is) decides between rooms with the same name in
        different buildings."""
        wanted = _normal(text)
        if not wanted or not self.entries:
            return None
        entry = self.by_label.get(wanted)
        if entry:
            return entry["label"]
        found = []
        for entry in self.entries:
            names = [entry["name"], *entry.get("aliases", [])]
            if wanted in (_normal(name) for name in names):
                found.append(entry["label"])
        owned = self._owned(wanted, speaker, subject)
        if owned:
            found += owned
        return _pick(found, near)

    def _owned(self, wanted, speaker, subject=None):
        """Rooms an owner phrase means: "my room" from the owner, "her room"
        for the owner going there, "bonnie's room" or "bonnie's bedroom"
        from anyone."""
        match = re.fullmatch(r"(?:(my)|(her|his|their)|([\w-]+)'s)\s+(?:own\s+)?(\w+)", wanted)
        if not match or match.group(4) not in _ROOM_WORDS:
            return []
        owner = speaker if match.group(1) else subject if match.group(2) else match.group(3)
        if not owner:
            return []
        owner = owner.casefold()
        return [entry["label"] for entry in self.entries
                if entry.get("owner") and (entry["owner"].casefold() == owner
                                           or entry["owner"].split()[0].casefold() == owner)]


def _pick(found, near):
    """One label: the only one, or the only one in `near`'s building."""
    found = list(dict.fromkeys(found))
    if len(found) == 1:
        return found[0]
    if near and found:
        building = place_parts(near)[:1]
        close = [label for label in found if place_parts(label)[:1] == building]
        if len(close) == 1:
            return close[0]
    return None
