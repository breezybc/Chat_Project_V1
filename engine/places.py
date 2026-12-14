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
makes "my room" (from them) and "Bonnie's room" (from anyone) mean it; on
a building, "my apartment" and "Malik's place". "kind", "summary" and
"details" go into the turn prompts (setting.py); "regulars" and "story_use"
are for the writer and later phases.

    Places(entries).canonical(text, speaker=None, near=None, subject=None)
                               the label a place string means, or None
    Places(entries).checked(label)
                               the label, or its building's label when the
                               building lists its rooms and this isn't one
    Places(entries).door_default(label)
    Places(entries).rooms_of(label)
    Places(entries).home_of(name)
                               where `name` lives: the building they own,
                               or their room in a dorm; None if unclear
"""

import re

from presence import place_parts

DOOR_STATES = ("open", "closed")

# "my room", "her bedroom", "Maddie's dorm": words after an owner that mean
# their room.
_ROOM_WORDS = ("room", "bedroom", "dorm")
# "my apartment", "Malik's place": words after an owner that mean their home
# (a building with an "owner" in the places file).
_HOME_WORDS = ("apartment", "place", "flat", "house", "home", "condo")
# Kinds of place people live in (perception.HOME_KINDS, and dorm). An owned
# building of another kind (Bonnie's Mustang, a car) isn't anyone's home.
_LIVED_IN = {"home", "house", "apartment", "flat", "condo", "dorm"}
# "my room", "her room", "bonnie's bedroom": who (1-3) and what (4).
_OWNER_PHRASE = re.compile(r"(?:(my)|(her|his|their)|([\w-]+)'s)\s+(?:own\s+)?(\w+)")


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
        there (`subject`) owns it, "Bonnie's room" from anyone), or "home"
        (where `subject`, else `speaker`, lives: home_of). `near`
        (where the scene is) decides between rooms with the same name in
        different buildings."""
        wanted = _normal(text)
        if not wanted or not self.entries:
            return None
        if wanted == "home":
            # "heads home": the home of whoever is going (`subject`), else the speaker's
            return self.home_of(subject or speaker or "")
        entry = self.by_label.get(wanted)
        if entry:
            return entry["label"]
        default = self._default_for(wanted, near)
        if default:
            return default
        kind_room = re.fullmatch(r"(?:(?:a|an|the|our|my|their)\s+)?([a-z]+)(?:['’]s)?\s+(.+)", wanted)
        building = self._default_for(kind_room.group(1), near) if kind_room else None
        if building:
            # "the hotel lobby", "a hotel bar": that room of the default
            # hotel (error 94; live, dec10m only had "at a hotel").
            room = self.canonical(kind_room.group(2), speaker=speaker, near=building, subject=subject)
            if room and room != building and place_parts(room)[0] == place_parts(building)[0]:
                return room
        found = []
        for entry in self.entries:
            names = [entry["name"], *entry.get("aliases", [])]
            if wanted in (_normal(name) for name in names):
                found.append(entry["label"])
        owned = self._owned(wanted, speaker, subject)
        if owned:
            found += owned
        choice = _pick(found, near)
        if choice is None and len(owned) > 1 and len(found) == len(owned):
            # Two rooms of theirs and the scene doesn't decide (Malik's room
            # at the frat house and his bedroom at home): the one at home.
            home = self.home_of(self._owner(wanted, speaker, subject) or "")
            choice = _pick(owned, home) if home else None
        return choice

    def event_place(self, text):
        """The place whose "events" list holds the event `text` names ("The
        Scrimmage", "small-sided game", "Saturday's home opener"), or None:
        the longest event name found wins; two places holding it is None."""
        wanted = _normal(text)
        best, found = 0, []
        for entry in self.entries:
            for event in entry.get("events") or ():
                if re.search(rf"\b{re.escape(event)}s?\b", wanted):
                    if len(event) > best:
                        best, found = len(event), [entry["label"]]
                    elif len(event) == best and entry["label"] not in found:
                        found.append(entry["label"])
        return found[0] if len(found) == 1 else None

    def _default_for(self, wanted, near=None):
        """A bare kind ("hotel", "a hotel", "our hotel") means the building
        of that kind the scene is in, else the place marked "default_for"
        it (Eric, Dec 10: the Miami Beach EDITION for any hotel)."""
        match = re.fullmatch(r"(?:a|an|our|my|their|his|her|that|this|some|any|nice|fancy)?\s*([a-z]+?)s?",
                             wanted)
        if not match:
            return None
        kind = match.group(1)
        if not any(kind in (entry.get("default_for") or ()) for entry in self.entries):
            return None     # only kinds with a default ("apartment" keeps its own rules)
        if near:
            building = self.entry(str(near).split("/")[0].strip())
            if building and str(building.get("kind") or "").casefold() == kind:
                return building["label"]
        marked = [entry["label"] for entry in self.entries if kind in (entry.get("default_for") or ())]
        return marked[0] if len(marked) == 1 else None

    def _lived_in(self, entry):
        kind = str(entry.get("kind") or "").casefold()
        return not kind or kind in _LIVED_IN

    @staticmethod
    def _owner(wanted, speaker, subject=None):
        match = _OWNER_PHRASE.fullmatch(wanted)
        if not match:
            return None
        return speaker if match.group(1) else subject if match.group(2) else match.group(3)

    def _owned(self, wanted, speaker, subject=None):
        """Places an owner phrase means: "my room" from the owner, "her room"
        for the owner going there, "bonnie's room" or "bonnie's bedroom"
        from anyone (a room they own); "my apartment", "malik's place" (a
        building they own)."""
        match = _OWNER_PHRASE.fullmatch(wanted)
        if not match or match.group(4) not in _ROOM_WORDS + _HOME_WORDS:
            return []
        owner = self._owner(wanted, speaker, subject)
        if not owner:
            return []
        owner = owner.casefold()
        room = match.group(4) in _ROOM_WORDS
        found = [entry for entry in self.entries
                 if entry.get("owner") and bool(entry.get("inside")) == room
                 and (entry["owner"].casefold() == owner or entry["owner"].split()[0].casefold() == owner)]
        if not room and len(found) > 1:
            found = [entry for entry in found if self._lived_in(entry)] or found
        return [entry["label"] for entry in found]

    def home_of(self, name):
        """Where `name` lives in the places file, or None: the building they
        own (a home, not a car), else their own room in a building nobody
        owns that people live in (Maddie's room in her dorm)."""
        first = name.split()[0].casefold() if name and name.split() else ""
        if not first:
            return None

        def theirs(entry):
            return bool(entry.get("owner")) and entry["owner"].split()[0].casefold() == first

        found = [entry for entry in self.entries if not entry.get("inside") and theirs(entry)]
        if len(found) > 1:
            found = [entry for entry in found if self._lived_in(entry)]
        if len(found) == 1:
            return found[0]["label"]
        if found:
            return None
        rooms = []
        for entry in self.entries:
            if not entry.get("inside") or not theirs(entry):
                continue
            building = self._entry(place_parts(entry["label"])[0])
            if building and not building.get("owner") and building.get("kind") and self._lived_in(building):
                rooms.append(entry["label"])
        return rooms[0] if len(rooms) == 1 else None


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
