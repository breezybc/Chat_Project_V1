"""Who is where, in plain Python: place labels and presence. No model calls.

The scene manager (scene_manager.py) records where each character is and
whether they take part. This module answers the questions the rest of the
engine asks about that record, the same way everywhere.

Places
    place_parts(label)     normalized parts: "The Rat / Back Room" gives
                           ["rat", "back room"] (case, "&", punctuation and a
                           leading article don't matter)
    same_place(a, b)       the same place: equal, one inside the other
                           ("Cobb Stadium" and "Cobb Stadium / Locker Room"),
                           or a bare room name ("Locker Room")
    match_place(text, labels, near=None)
                           the recorded label a place string means, or None
    resolve_place(text, labels, near=None)
                           the label to store: a recorded one when the text
                           means it, otherwise a tidied new one
    tidy_label(text)       "the parking lot" gives "Parking Lot"

Presence
    presence(scene_state, user, focus_location=None)
                           each character's status in a scene
    perceivers(...)        who sees and hears what happens there

    status       in the scene  perceives  speaks  can be called by name
    here         yes           yes        yes     yes
    silent       yes           yes        no      yes (not off-screen)
    unavailable  -             no         no      no   (asleep, out cold)
    elsewhere    no            no         no      yes (not off-screen)
    unplaced     no            no         no      yes (not off-screen)

The scene is the user character's location, or an off-screen focus location
(/continue at a place), where nobody can be called because the user isn't
there. While the user's location is unknown, everyone is in that one
unestablished scene. In a snapshot saved before Dec 7 (no "version"), a
missing location meant "with the user". The user character is always in
their own scene.

Presence is not perception. Someone "here" may miss what happens behind
their back or in a whisper; someone next door may hear a shout.
perception.py decides who perceived each message, from where people are and
how it was delivered; for a message saved before it, these statuses stand
in.
"""

import re

HERE = "here"
SILENT = "silent"
UNAVAILABLE = "unavailable"
ELSEWHERE = "elsewhere"
UNPLACED = "unplaced"
IN_SCENE = (HERE, SILENT)

# Words in a location label that don't name the place ("The Rat", "Bonnie's
# Room"): matching one of them proves nothing.
FILLER = frozenset({"the", "and", "her", "his", "their", "room", "area"})

_ARTICLES = ("the ", "a ", "an ")
_APOSTROPHES = str.maketrans({"’": "'", "‘": "'", "`": "'"})
_SMALL_WORDS = {"of", "and", "the", "a", "an", "at", "in", "on", "by", "to"}


# ----- places --------------------------------------------------------------------

def _normal(segment):
    text = segment.translate(_APOSTROPHES).casefold().replace("&", " and ")
    text = re.sub(r"[^\w' -]+", " ", text)
    text = " ".join(text.split()).strip(" '-")
    for article in _ARTICLES:
        if text.startswith(article) and len(text) > len(article):
            return text[len(article):]
    return text


def _segments(label):
    """(raw, normalized) for each part of a label, empty parts dropped."""
    pairs = []
    for raw in str(label or "").split("/"):
        normal = _normal(raw)
        if normal:
            pairs.append((" ".join(raw.split()), normal))
    return pairs


def place_parts(label):
    """Normalized hierarchical parts of a location label."""
    return [normal for _, normal in _segments(label)]


def same_place(a, b):
    """Whether two labels are the same place: equal, one inside the other,
    or a bare room name matching the other's last part."""
    parts_a, parts_b = place_parts(a), place_parts(b)
    if not parts_a or not parts_b:
        return False
    shorter, longer = (parts_a, parts_b) if len(parts_a) <= len(parts_b) else (parts_b, parts_a)
    return longer[:len(shorter)] == shorter or (len(shorter) == 1 and shorter[0] == longer[-1])


def tidy_label(text):
    """A clean label for a new place: spaces and stray punctuation gone, a
    lowercase leading article dropped, all-lowercase words capitalized
    ("the parking lot" gives "Parking Lot"; "The Rat" stays)."""
    parts = []
    for raw in str(text or "").split("/"):
        part = " ".join(raw.split()).strip(" .,;:!?\"'*")
        if not _normal(part):
            continue
        for article in _ARTICLES:
            rest = part[len(article):]
            if part.casefold().startswith(article) and rest and (part[0].islower() or rest == rest.lower()):
                part = rest
                break
        if part == part.lower():
            words = part.split()
            part = " ".join(word if index and word in _SMALL_WORDS else word[:1].upper() + word[1:]
                            for index, word in enumerate(words))
        parts.append(part)
    return " / ".join(parts)


def _words(normal):
    return [word for word in normal.split() if word not in FILLER]


def _loose(text_parts, label):
    """The part of `label` that a one-part place string names by its main
    word ("the stadium" names "Cobb Stadium" in "Cobb Stadium / Locker
    Room"), or None. The string's last real word must be that part's last
    real word, every word must appear in the label, and a possessive in the
    label must be in the string too, so "home" never means "Bonnie's Home"."""
    if len(text_parts) != 1:
        return None
    words = _words(text_parts[0])
    if not words:
        return None
    segments = _segments(label)
    seen = []
    for index, (_, normal) in enumerate(segments):
        seen += normal.split()
        own = _words(normal)
        if not own or own[-1] != words[-1]:
            continue
        if not set(words) <= set(seen):
            continue
        if any(word.endswith("'s") and word not in words for word in own):
            continue
        return " / ".join(raw for raw, _ in segments[:index + 1])
    return None


def _related(text, label):
    """`label` written for what `text` names, when the two are the same
    place: the full label for a bare room ("locker room"), the label's own
    words for a building ("cobb stadium" in "Cobb Stadium / Locker Room"),
    and the label plus the new part for a place inside it."""
    text_segments, label_segments = _segments(text), _segments(label)
    text_parts = [normal for _, normal in text_segments]
    label_parts = [normal for _, normal in label_segments]
    if len(text_parts) == 1 and len(label_parts) > 1 and text_parts[0] == label_parts[-1]:
        return label
    if label_parts[:len(text_parts)] == text_parts:
        return " / ".join(raw for raw, _ in label_segments[:len(text_parts)])
    if text_parts[:len(label_parts)] == label_parts:
        extra = [tidy_label(raw) for raw, _ in text_segments[len(label_parts):]]
        return " / ".join([raw for raw, _ in label_segments] + extra)
    return tidy_label(text)


def _pick(found, near):
    """One of several matches: the only one, or the only one in the same
    building as `near`. None when it stays ambiguous."""
    found = list(dict.fromkeys(found))
    if len(found) == 1:
        return found[0]
    if near and found:
        building = place_parts(near)[:1]
        close = [label for label in found if place_parts(label)[:1] == building]
        if len(close) == 1:
            return close[0]
    return None


def _matches(text, labels, near):
    """(recorded label, how) for the place string `text`: "exact" (same
    words once normalized), "related" (same place: a building, a room in
    it, a bare room name) or "loose" (named by its main word). (None, None)
    when nothing matches or it's ambiguous ("locker room" with two locker
    rooms on record and nothing nearby to decide)."""
    parts = place_parts(text)
    labels = [label for label in dict.fromkeys(labels) if label]
    if not parts or not labels:
        return None, None
    for label in labels:
        if place_parts(label) == parts:
            return label, "exact"
    found = [label for label in labels if same_place(text, label)]
    if found:
        return _pick(found, near), "related"
    found = [match for match in (_loose(parts, label) for label in labels) if match]
    if found:
        return _pick(found, near), "loose"
    return None, None


def match_place(text, labels, near=None):
    """The recorded label (one of `labels`) that the place string `text`
    means, or None. `near` (usually where the scene is) decides between two
    places with the same room name."""
    return _matches(text, labels, near)[0]


def resolve_place(text, labels, near=None):
    """The label to store for the place string `text`: a recorded label, or
    the recorded words of the building it's in, when it means one; otherwise
    `text` tidied as a new place."""
    label, how = _matches(text, labels, near)
    if label is None:
        return tidy_label(text) or None
    if how == "related":
        return _related(text, label)
    return label


# ----- presence -------------------------------------------------------------------

def presence(scene_state, user_name, focus_location=None, same=same_place):
    """Each character's presence in one scene: {name: {"status", "location",
    "perceives", "speaks", "callable"}}, in the scene state's order.

    `focus_location` makes the scene an off-screen place instead of the
    user's. `same` compares two location labels (same_place by default)."""
    people = scene_state.get("characters", {}) or {}
    legacy = not scene_state.get("version")
    offscreen = focus_location is not None
    scene = focus_location if offscreen else (people.get(user_name) or {}).get("location")
    result = {}
    for name, info in people.items():
        info = info or {}
        place = info.get("location") or None
        participation = info.get("participation") or "available"
        if name == user_name:
            in_scene = not offscreen
        elif offscreen:
            in_scene = bool(place) and same(place, focus_location)
        elif scene is None:
            in_scene = True     # the user isn't placed yet: everyone is together
        elif place is None:
            in_scene = legacy   # before Dec 7, no location meant "with the user"
        else:
            in_scene = same(place, scene)
        if name != user_name and participation == UNAVAILABLE:
            status = UNAVAILABLE
        elif in_scene:
            status = SILENT if name != user_name and participation == SILENT else HERE
        else:
            status = UNPLACED if place is None else ELSEWHERE
        speaks = status == HERE
        result[name] = {
            "status": status,
            "location": place,
            "perceives": status in IN_SCENE,
            "speaks": speaks,
            "callable": speaks if offscreen else status != UNAVAILABLE,
        }
    return result


def perceivers(scene_state, user_name, focus_location=None, same=same_place):
    """Who sees and hears what happens in the scene (here or silent), in the
    scene state's order. Includes the user character in their own scene."""
    return [name for name, info in presence(scene_state, user_name, focus_location, same).items()
            if info["perceives"]]
