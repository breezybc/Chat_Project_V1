"""Who perceived each message, in plain Python. No model calls.

ROADMAP task 17, built from Eric's "perception.py development guide" (Dec 7).
For every message, perception decides who heard the words, who only saw
what happened, who caught a noise, and who got nothing. It is decided once,
when the message is saved (the message row's "perception" column, schema 7),
and never recomputed from later state, so /undo, /retry and /fork restore it
with the message. Every part of the engine that builds a prompt or records
knowledge goes by it: each character's transcript (view_for), memory
knowers, who the router may pick, the secret guard, relationship witnesses
and each character's scene description.

Levels, one per person per message (the speaker is always "full"):

    full    heard the words and saw what happened   same room, normal talk
    saw     saw it happen, didn't catch the words   a whisper across the room
    heard   heard the words, didn't see             a shout through a door, a text
    noise   knows something loud happened, not what "*A pan crashes*" next door
    (none)  nothing; not stored

Deliveries, how the words of a message travel (detect, then perceive's checks):

    normal   said out loud
    whisper  to one person in the room; the rest of the room sees it happen
    call     shouted or called out: the rest of the building hears the words
    text     a text or DM: the recipient reads it, wherever they are
    phone    a phone or video call: the recipient hears it wherever they are,
             and the speaker's own room hears the speaker's side

Narration is seen by the speaker's room. A loud noise in it ("crashes",
"slams", "shatters") reaches the rest of the building as "noise".

RULES is the guide's table, kept as data so tests can go through it row by
row. Each cell is (what the person it's meant for gets, what everyone else
there gets). Changes from the guide, all in the table or the checks:
- "phone" has its own row: on a call, your room hears your side of it.
- A text or a call reaches a recipient elsewhere as "heard", not "full":
  they get the words, not the sender's narration ("*I glance at Maddie and
  text Taylor*" mustn't tell Taylor about the glance).
- A line counts as calling someone in another room only when it calls them
  by name ("Bonnie?", "Bonnie, …", "…, Bonnie?"), not when it just mentions
  them ("Do you think Bonnie would agree?"); ROADMAP error 34 again.
- A reply keeps the channel it answers: a text is answered by text, a phone
  call on the phone, and a call from another room by calling back, unless
  the reply says otherwise or the two are in the same room by then.
- A character listening at a door (scene state "listening") hears normal
  talk and calls in that room as "heard", but not whispers or narration,
  and the people inside don't know (the guide's eavesdropping test).

Someone with no known location (once the user's is known) hears only a
call by name, a text or a phone call meant for them; called by name, they
answer and join the scene (scene_manager.py, the Dec 7 rule).

Rooms. A location "Building / Room" is a room ("Apartment / Kitchen"). Two
labels are the same room when every part matches; a bare room name stored
without its building ("Locker Room" beside "Cobb Stadium / Locker Room") is
that room too. A building alone ("Apartment") means the room is unknown:
that person is in another room from everyone in a known room, so they hear
calls and noises, not normal talk. Doors are in the scene state's "rooms"
({"Apartment / Bedroom 1": {"door": "closed"}}, scene snapshot version 3),
with defaults from the pack's places.json (places.py). A room without one
has no door. A scene state without "rooms" (saved before version 3) treats
the whole building as one room. While the user's own location is unknown,
everyone is together (presence.py), so everyone gets everything.

Doors (Eric, Dec 8). A closed door lets nothing said inside out but a
shout or a call: the only way to hear normal talk through it is to listen
at it, and the listener stands outside the room (scene_manager.py), where
someone inside opening the door catches them. Inside a house or an
apartment (in_home), normal talk through an open door (or between rooms
with no door) is overheard word for word by the rest of the home, as
"heard" (Eric's choice on the card, Dec 8; OPEN_DOOR). Whispers and texts
still reach only the person they're meant for, and narration is seen only
in the room. The other answers on the card are kept as settings: "muffled"
(who is talking in there, not the words: level "noise", told as "Bonnie's
voice comes from Bedroom 1, too muffled to make out the words.") and
"nothing" (only shouts carry).
"""

import re

from presence import UNAVAILABLE, perceivers as presence_perceivers, place_parts, same_place, spoken_exit

FULL, SAW, HEARD, NOISE = "full", "saw", "heard", "noise"
LEVELS = (FULL, SAW, HEARD, NOISE)
HEARS = frozenset({FULL, HEARD})     # caught the words
SEES = frozenset({FULL, SAW})        # saw what happened
KNOWS = frozenset({FULL, SAW, HEARD})

NORMAL, WHISPER, CALL, TEXT, PHONE = "normal", "whisper", "call", "text", "phone"
DELIVERIES = (NORMAL, WHISPER, CALL, TEXT, PHONE)

SAME, OPEN, CLOSED, OUTSIDE = "same room", "other room, door open", "other room, door closed", "outside"
COLUMNS = (SAME, OPEN, CLOSED, OUTSIDE)

_ROWS = {
    #          same room       other room, open   other room, closed   outside the building
    NORMAL:  ((FULL, FULL),   (None, None),      (None, None),        (None, None)),
    WHISPER: ((FULL, SAW),    (None, None),      (None, None),        (None, None)),
    CALL:    ((FULL, FULL),   (HEARD, HEARD),    (HEARD, HEARD),      (None, None)),
    TEXT:    ((FULL, SAW),    (HEARD, None),     (HEARD, None),       (HEARD, None)),
    PHONE:   ((FULL, FULL),   (HEARD, None),     (HEARD, None),       (HEARD, None)),
}
# By delivery, then column: (to the person it's meant for, to everyone else).
RULES = {delivery: dict(zip(COLUMNS, cells)) for delivery, cells in _ROWS.items()}

# Narration, by column: seen in the room; a loud noise reaches the building.
NARRATION = {
    "silent": dict(zip(COLUMNS, (FULL, None, None, None))),
    "noise": dict(zip(COLUMNS, (FULL, NOISE, NOISE, None))),
}

# Someone listening at the door of the speaker's room: the words of normal
# talk, calls and the speaker's side of a phone call; not a whisper or a text.
EAVESDROP = {NORMAL: HEARD, WHISPER: None, CALL: HEARD, TEXT: None, PHONE: HEARD}

# Normal talk through an open door, inside a house or an apartment (Eric's
# card, Dec 8: "What should an open bedroom door let the next room hear?"):
# he chose "words" (overheard, as at the door). The other answers were
# "muffled" voices (who is talking in there, not the words; level "noise")
# and "nothing" (only shouts carry).
OPEN_DOOR = "words"
MUFFLED = (NORMAL, PHONE)     # said out loud at a speaking voice (a phone call: the speaker's side)
# A building that is someone's home: rooms close enough to hear voices through an open door.
# A stadium's rooms are too far apart, and a hotel's or a dorm's rooms are separate homes.
_HOME = re.compile(r"\b(?:home|house|apartment|apt|flat|condo|townhouse|duplex|cottage|cabin|loft|place)\b",
                   re.IGNORECASE)
HOME_KINDS = {"home", "house", "apartment", "flat", "condo"}

# Who a noise heard from elsewhere is credited to in a transcript.
NOISE_SPEAKER = "Narrator"


# ----- word lists (all of them here, with their own tests) -------------------------

WHISPER_WORDS = re.compile(
    r"\b(?:whisper\w*|murmur\w*|under\s+(?:his|her|their|my|your)\s+breath|"
    # Leaning in to someone, not to a thing (live, dec8f: "*Maddie leans
    # closer to the tablet*" was a whisper to Eric).
    r"lean(?:s|ed|ing)?\s+(?:in|close|closer)\b(?!\s+(?:to|toward|towards|over|across|into)\s+(?:the|a|an|its)\b)|"
    r"lower(?:s|ed|ing)?\s+(?:his|her|their|my)\s+voice|"
    r"in(?:to)?\s+(?:[\w-]+['’]s|his|her|their|my)\s+ear\b|"
    r"so\s+only\s+[\w-]+\s+(?:can\s+)?hears?|"
    # An aside (error 36, Eric, Dec 8): "quietly, away from the others".
    r"away\s+from\s+(?:the\s+)?(?:others|rest|group|team|table|everyone|everybody)\b|"
    r"out\s+of\s+earshot|"
    r"(?:pull|take|draw|step)(?:s|ed|ing)?\s+(?:[\w-]+\s+)?aside\b|"
    r"(?:pulled|took|drew|stepped|taken|drawn)\s+(?:[\w-]+\s+)?aside\b|"
    r"(?:says?|said|asks?|asked|tells?|told|adds?|added|answers?|answered|repl(?:y|ies|ied))\s+quietly\b|"
    r"quietly\s+(?:says?|said|asks?|asked|tells?|told|adds?|added|answers?|answered|repl(?:y|ies|ied))\b)",
    re.IGNORECASE,
)
CALL_WORDS = re.compile(
    r"\b(?:shout\w*|yell\w*|holler\w*|bellow\w*|"
    r"scream(?:s|ed|ing)?\s+(?:at|to|for|after|back)\b|"
    r"call(?:s|ed|ing)?\s+(?:out|after|over|across|up|down|back|to)\b|"
    r"rais(?:es|ed|ing|e)\s+(?:his|her|their|my)\s+voice|"
    r"from\s+the\s+other\s+room|"
    r"(?:says?|said|asks?|asked|answers?|answered|repl(?:y|ies|ied))\s+through\s+the\s+(?:door|wall))",
    re.IGNORECASE,
)
TEXT_WORDS = re.compile(
    r"\b(?:text(?:s|ed|ing)?|messag(?:e|es|ed|ing)|DMs?|DM['’]d|"
    r"sends?\s+(?:[\w-]+\s+)?(?:a|another)\s+(?:text|message|DM)|"
    r"types?\s+(?:out\s+)?(?:a\s+)?(?:reply|message|text))\b",
    re.IGNORECASE,
)
PHONE_WORDS = re.compile(
    r"\b(?:phon(?:es|ed|ing)|(?<=\bI\s)phone|on\s+the\s+phone|dial(?:s|ed|led|ing)?|"
    r"facetim\w*|video[- ]?call\w*|ring(?:s|ing)?\s+[\w-]+\s+up|"
    r"call(?:s|ed|ing)?\s+(?:[\w-]+['’]s|his|her|their|my)\s+(?:phone|cell|mobile|number)|"
    r"(?:picks?|picked)\s+up\s+(?:the\s+|her\s+|his\s+|their\s+|my\s+)?(?:phone|call)|"
    r"answer(?:s|ed|ing)?\s+(?:the\s+|her\s+|his\s+|their\s+|my\s+)?(?:phone|call)|"
    r"(?:into|over)\s+the\s+phone|hangs?\s+up)\b",
    re.IGNORECASE,
)
# "calls Bonnie" with nothing after: a call across the building if she's in
# it, otherwise a phone call. The name must be capitalized.
PLAIN_CALL = re.compile(
    r"\b(?i:call(?:s|ed|ing)?)\s+(?P<name>[A-Z][\w-]*)\b"
    r"(?!\s+(?i:over|out|in|back\s+over|across|after))"
)
NOISE_WORDS = re.compile(
    # "crashing in the spare room" is staying over, not a noise (live, dec8e).
    r"\b(crash(?!(?:es|ed|ing)?\s+(?:in|at|on|here|there|with|over|for|out|early|hard)\b)|"
    r"slam|shatter|smash|bang|thud|clatter|explod|explosion|gunshot|scream|shriek|"
    r"thunder|boom|knocks?\s+over|kicks?\s+over|topple)\w*",
    re.IGNORECASE,
)
# Words before a noise word that make it one heard or reacted to, not made
# ("listening to the shatter", "flinches at the crash", "after the bang"):
# live, Dec 7, Maddie's "listening to the shatter" sent a new shatter to Eric.
_HEARD_NOISE = re.compile(
    r"\b(?:hear\w*|listen\w*(?:\s+to)?|flinch\w*\s+at|jump\w*\s+at|startled\s+by|woken\s+by|"
    r"at|after|about|over|from|of|by)\s+(?:the|a|an|that|this)\s+(?:[\w-]+\s+)?$",
    re.IGNORECASE,
)
# "crash" after going home or to bed is sleep.
_SLEEP_BEFORE = re.compile(r"\b(?:home|bed|couch|sofa|exhausted|tired|wiped)\b[^.!?]*$", re.IGNORECASE)
# What a noise sounds like from elsewhere: "{phrase} comes from {room}."
_NOISE_PHRASES = {
    "crash": "A crash", "slam": "A slam", "shatter": "The sound of something shattering",
    "smash": "The sound of something smashing", "bang": "A bang", "thud": "A thud",
    "clatter": "A clatter", "explod": "An explosion", "explosion": "An explosion", "gunshot": "A gunshot",
    "scream": "A scream", "shriek": "A shriek", "thunder": "Thunder", "boom": "A boom",
    "topple": "The thud of something falling over", "knock": "The thud of something falling over",
    "kick": "The thud of something falling over",
}

_SENTENCE_END = re.compile(r"(?<=[.!?…])[\"'”)\]]*\s+|\n+")
_QUOTED = re.compile(r'"[^"]*"|“[^”]*”')
_TITLES = {"the", "coach", "dr", "mr", "ms", "mrs"}


# ----- places -----------------------------------------------------------------------

def same_room(a, b):
    """Whether two location labels are the same room: every part matches once
    normalized, or a bare room name stored without its building is that
    building's room ("Locker Room", "Cobb Stadium / Locker Room"). One place
    inside the other ("Apartment", "Apartment / Kitchen") is not the same
    room: perception never uses presence.same_place's ancestor match."""
    parts_a, parts_b = place_parts(a), place_parts(b)
    if not parts_a or not parts_b:
        return False
    if parts_a == parts_b:
        return True
    shorter, longer = sorted((parts_a, parts_b), key=len)
    return len(shorter) == 1 and len(longer) > 1 and shorter[0] == longer[-1]


def same_building(a, b):
    """Whether two labels are in the same building: the same first part (or
    the same room)."""
    parts_a, parts_b = place_parts(a), place_parts(b)
    if not parts_a or not parts_b:
        return False
    return parts_a[0] == parts_b[0] or same_room(a, b)


def room_name(label):
    """A label's last part as written ("Kitchen" for "Apartment / Kitchen")."""
    parts = [" ".join(part.split()) for part in str(label or "").split("/") if part.strip()]
    return parts[-1] if parts else ""


def in_home(label, places=None):
    """Whether `label` is in a house or an apartment: its building's name
    ("Apartment", "Pike House", "Bonnie's Place"), or the places file (a
    home kind, or a room with an owner)."""
    building = str(label or "").split("/")[0].strip()
    if not building:
        return False
    if places:
        entry = places.entry(building)
        if entry and str(entry.get("kind") or "").casefold() in HOME_KINDS:
            return True
        if any((places.entry(room) or {}).get("owner") for room in places.rooms_of(building)):
            return True
    return bool(_HOME.search(building))


# Buildings too big to hear across (Eric, Dec 10, the Miami Beach EDITION):
# from another room, only a shout or a text reaches anyone, and eavesdropping
# works only from the hallway outside a room's door. Normal talk between
# rooms of a building that isn't a home already carries nothing (_overhears).
LARGE_KINDS = {"hotel"}
_HALLWAY = re.compile(r"\b(?:hall|hallway|corridor|landing|passage)\b", re.IGNORECASE)


def in_large_building(label, places=None):
    """Whether `label` is in a building of a LARGE_KINDS kind (places file)."""
    building = str(label or "").split("/")[0].strip()
    entry = places.entry(building) if places and building else None
    return bool(entry) and str(entry.get("kind") or "").casefold() in LARGE_KINDS


def talk_reaches(origin, place, scene_state, places=None):
    """What someone at `place` gets of normal talk said at `origin`: FULL
    (the same room), HEARD or NOISE (through an open door at home,
    OPEN_DOOR), or None."""
    spot = column(place, origin, scene_state, places)
    if spot == SAME:
        return FULL
    if spot == OPEN and _overhears(origin, place, places):
        return HEARD if OPEN_DOOR == "words" else NOISE
    return None


def _overhears(origin, place, places=None):
    """Whether normal talk at `origin` carries to `place`, another room of
    the same home with no closed door between them (the caller checks the
    doors): both rooms known (someone whose room is unknown might be behind
    any door), the building a home, and OPEN_DOOR not "nothing"."""
    return (OPEN_DOOR != "nothing" and len(place_parts(place)) > 1 and len(place_parts(origin)) > 1
            and in_home(origin, places))


def door(label, scene_state, places=None):
    """A room's door: "open", "closed", or None (no door, open plan): the
    scene state's "rooms" first, then the places file's default."""
    if not label:
        return None
    for room, info in (scene_state.get("rooms") or {}).items():
        if same_room(room, label):
            value = (info or {}).get("door")
            if value in ("open", "closed"):
                return value
    return places.door_default(label) if places else None


def column(listener, speaker, scene_state, places=None):
    """Where someone at `listener` is from a speaker at `speaker`: SAME,
    OPEN or CLOSED (another room of the same building, by the doors of the
    two rooms) or OUTSIDE. Without "rooms" in the scene state (a snapshot
    from before version 3), the whole building is one room."""
    if not listener or not speaker:
        return OUTSIDE
    if same_room(listener, speaker):
        return SAME
    if not same_building(listener, speaker):
        return OUTSIDE
    if "rooms" not in scene_state:
        return SAME
    doors = (door(listener, scene_state, places), door(speaker, scene_state, places))
    return CLOSED if "closed" in doors else OPEN


# ----- people -------------------------------------------------------------------------

def _people(scene_state):
    return (scene_state or {}).get("characters", {}) or {}


def _location(name, scene_state):
    return (_people(scene_state).get(name) or {}).get("location") or None


def _together(scene_state, user_name, here):
    """While the user's location is unknown (and the scene isn't off-screen),
    everyone is together (presence.py)."""
    return here is None and _location(user_name, scene_state) is None


def actor(entry):
    """Whose words a message carries: a side character the narrator speaks
    for, or the speaker."""
    voice = next((segment.get("voice") for segment in entry.get("segments") or [] if segment.get("voice")), None)
    return voice or entry.get("speaker")


def where(entry, scene_state, *, user_name, before=None, here=None):
    """Where a message was said: the speaker's location after it, or before
    it when the message took them away ("*Bonnie slips out.*"), or None when
    nobody knows where they are (someone unplaced answering a text); for
    the narrator and the side characters it speaks for, the scene's place
    (an off-screen /continue location, or the user's)."""
    speaker = entry.get("speaker")
    if speaker in _people(scene_state):
        after = _location(speaker, scene_state)
        was = _location(speaker, before) if before else None
        segments = entry.get("segments") or []
        if was and after != was and (_spoke_then_left(segments) or _left_by_words(segments, speaker)):
            # '"Not my job." *He walks toward the front door.*': the words
            # were said where they were, before the move (live, Dec 7: Malik
            # answered Eric's call, walked out, and nobody heard the answer).
            # So were the words of a spoken exit ("I'm heading out."), which
            # moved them itself (scene_manager._spoken_exit).
            return was
        return after or was
    here = here if here is not None else entry.get("focus_location")
    return here or _location(user_name, scene_state)


_MOVE_WORDS = re.compile(
    r"\b(?:walk|head|leav|left|step|storm|slip|go|goes|went|exit|stride|strode|march|wander|run|ran|"
    r"hurr|stalk|disappear|out\s+(?:of|the|to|into))\w*",
    re.IGNORECASE,
)


# Narration that takes someone somewhere: "walks into the kitchen", "comes
# in". Before a spoken exit's words, it means they spoke after moving.
_ARRIVED = re.compile(
    r"\b(?:walk|step|come|came|head|go|goes|went|wander|stride|strode|slip|hurr|run|ran|storm|duck|pad|stroll|"
    r"march|burst|sweep|swept)\w*\s+(?:(?:back|out|over|up|down|right|straight)\s+)?"
    r"(?:in|into|inside|out|outside|through|to|toward|towards|onto|upstairs|downstairs|home)\b",
    re.IGNORECASE,
)


def _left_by_words(segments, speaker=None):
    """Whether a message's own spoken exit moved the speaker ('"I'm heading
    out." *She grabs her bag.*'): an exit, with no narrated move before its
    words (after one, the words were said at the new place)."""
    found = spoken_exit(segments, speaker)
    if not found:
        return False
    return not any(segment.get("type") == "narration" and _ARRIVED.search(segment.get("text") or "")
                   for segment in list(segments)[:found["segment"]])


def _spoke_then_left(segments):
    """Whether a message's words come before narration that moves the
    speaker: spoken, then a closing narration beat with a move in it."""
    if not segments or segments[-1].get("type") != "narration":
        return False
    if not any(segment.get("type") == "dialogue" for segment in segments[:-1]):
        return False
    return bool(_MOVE_WORDS.search(segments[-1].get("text", "")))


def _labels(name):
    labels = [name]
    first = name.split()[0] if " " in name else None
    if first and first.casefold() not in _TITLES:
        labels.append(first)
    return labels


def _mentions(text, name):
    return any(re.search(rf"(?<!\w){re.escape(label)}(?!\w)", text or "", re.IGNORECASE) for label in _labels(name))


def _first_named(text, names):
    """The person in `names` that `text` names first, or None."""
    found = []
    for name in names:
        positions = [match.start() for label in _labels(name)
                     for match in re.finditer(rf"(?<!\w){re.escape(label)}(?!\w)", text or "", re.IGNORECASE)]
        if positions:
            found.append((min(positions), name))
    return min(found)[1] if found else None


def resolve(label, names):
    """The person in `names` that `label` means (full or first name), or None."""
    label = " ".join(str(label or "").split()).strip(" .,!?\"'").casefold()
    if not label:
        return None
    for name in names:
        if label in (item.casefold() for item in _labels(name)):
            return name
    return None


def _resolve_all(labels, names):
    if isinstance(labels, str):
        labels = [labels]
    found = [resolve(label, names) for label in labels or () if isinstance(label, str)]
    return list(dict.fromkeys(name for name in found if name))


# ----- delivery: Python reads the words first -----------------------------------------

def _sentences(text):
    return [part.strip() for part in _SENTENCE_END.split(" ".join(str(text or "").split())) if part and part.strip()]


def _tags(text):
    """The words of a dialogue segment outside its quotes (its speech tags:
    'she whispers'). A segment with no quotes has none."""
    if '"' not in text and "“" not in text:
        return ""
    return _QUOTED.sub(" ", text)


def _by_actor(sentence, start, who, others, first_person):
    """Whether the delivery word at `start` is the actor's own act: their
    name (or "I" in the user's narration) before it, or nobody else's.
    "Taylor texts that she's running late" isn't Eric texting."""
    before = sentence[:start]
    if _mentions(before, who) or (first_person and re.search(r"\b(?:I|we)\b", before)):
        return True
    return not any(_mentions(before, other) for other in others)


def detect(segments, who, others, *, first_person=False):
    """What a message's own words say about how it was delivered:
    ([(delivery, target as written or None), ...] most specific first, the
    noise its narration makes or ""). `who` is whose words they are, `others`
    everyone else who could be a target. Delivery words count in narration
    and in speech tags, and only for the actor's own act. "plain call" is
    "calls Bonnie" (perceive decides: a call across the building, or a
    phone call)."""
    narration = [segment.get("text", "") for segment in segments if segment.get("type") == "narration"]
    tags = [_tags(segment.get("text", "")) for segment in segments if segment.get("type") == "dialogue"]
    sentences = [sentence for text in narration + tags for sentence in _sentences(text)]
    found = []
    for delivery, pattern in ((PHONE, PHONE_WORDS), (TEXT, TEXT_WORDS), (WHISPER, WHISPER_WORDS),
                              (CALL, CALL_WORDS), ("plain call", PLAIN_CALL)):
        for sentence in sentences:
            for match in pattern.finditer(sentence):
                if not _by_actor(sentence, match.start(), who, others, first_person):
                    continue
                target = _first_named(sentence[match.start():], others)
                if delivery == "plain call" and target is None:
                    continue
                found.append((delivery, target))
    noise = ""
    for text in narration:
        for match in NOISE_WORDS.finditer(text):
            if _HEARD_NOISE.search(text[:match.start()]):
                continue    # "listening to the shatter": a noise heard, not made
            if match.group(1).casefold().startswith("crash") and _SLEEP_BEFORE.search(text[:match.start()]):
                continue    # "I head home and crash": sleep (live, dec8e)
            noise = match.group(1).casefold().split()[0]
            noise = noise[:-1] if noise in ("knocks", "kicks") else noise
            break
        if noise:
            break
    return found, noise


# ----- a whisper inside a message (error 48, Eric, Dec 9) --------------------------------
# Only the whispered part of a message is private: "Smoothie order? Really?"
# to the room, then *She leans in to Maddie* and a line only Maddie hears.
# Python reads it from the words, with no model call.

# Narration or a speech tag that ends an aside: back to the room.
_ASIDE_END = re.compile(
    r"\b(?:turns?|turned|turning)\s+(?:back|around|to|toward|towards)\b|\bstraighten\w*|"
    r"\b(?:pulls?|pulled|pulling|leans?|leaned|leaning|draws?|drew|steps?|stepped|stepping|sits?|sat)\s+back\b|"
    r"\bout\s+loud\b|\baloud\b|\bloud(?:er|ly)?\b|\brais(?:es|ed|ing|e)\s+(?:his|her|their|my)\s+voice\b|"
    r"\bannounc\w*|\bcalls?\s+out\b|\bnormal\s+voice\b|"
    r"\b(?:to|at|for)\s+(?:the\s+)?(?:room|table|group|others|rest\b|team|everyone|everybody|whole\s+\w+)\b",
    re.IGNORECASE,
)
# A whisper word that says how the words just before it were said ("*she
# whispers to Maddie*" right after the line); a lean or a step aside only
# sets up what comes next.
_SAID_QUIETLY = re.compile(
    r"\b(?:whisper\w*|murmur\w*|under\s+(?:his|her|their|my|your)\s+breath|"
    r"lower(?:s|ed|ing)?\s+(?:his|her|their|my)\s+voice|quietly)\b",
    re.IGNORECASE,
)


def _whisper_in(segment, who, others, first_person):
    """(True, target as written or None) when this segment's narration or
    speech tags say the actor whispers, else None."""
    found, _ = detect([segment], who, others, first_person=first_person)
    whispers = [target for delivery, target in found if delivery == WHISPER]
    if not whispers:
        return None
    return True, next((target for target in whispers if target), None)


def whisper_span(segments, who, others, *, first_person=False):
    """(target as written or None, [indices of the dialogue segments said in
    a whisper]). A whisper word in narration covers the lines after it until
    narration or a speech tag takes the speaker back to the room ("turns
    back to the table", "out loud"); one in a line's own speech tag covers
    that line; "*she whispers*" right after the last line, with no line
    after it, covers that line. Lines before any whisper word are out loud."""
    span, target, active = [], None, False
    last_dialogue = None
    for index, segment in enumerate(segments or ()):
        kind = segment.get("type")
        if kind == "narration":
            cue = _whisper_in(segment, who, others, first_person)
            if cue:
                target = target or cue[1]
                later = any(other.get("type") == "dialogue" for other in segments[index + 1:])
                if later:
                    active = True
                elif last_dialogue is not None and last_dialogue == index - 1 \
                        and _SAID_QUIETLY.search(segment.get("text", "")) and last_dialogue not in span:
                    span.append(last_dialogue)
            elif active and _ASIDE_END.search(segment.get("text", "")):
                active = False
            continue
        if kind != "dialogue":
            continue
        last_dialogue = index
        tags = _tags(segment.get("text", ""))
        cue = _whisper_in(segment, who, others, first_person) if tags else None
        if cue:
            target = target or cue[1]
            span.append(index)
        elif active and not (tags and _ASIDE_END.search(tags)):
            span.append(index)
        elif tags and _ASIDE_END.search(tags):
            active = False
    return target, sorted(span)


# The words of a whisper written out ("whispers to me"), not one only told
# about ("whispers something to Bonnie").
_TOLD_ABOUT = re.compile(r"\b(?:something|anything|about|whether|that)\b", re.IGNORECASE)
_NOT_WHISPERED = re.compile(r"\b(?:not|never|stops?|without)\b|n['’]t\b", re.IGNORECASE)
_QUOTE_OPENS = re.compile(r"^\s*[\"“]")


def written_whisper(segments, user_name, others):
    """The user writing someone else's whisper (error 100; live, dec10s:
    '*Maddie leans in and whispers to me* "Ten minutes, back door."' in
    Eric's own message reached the whole room). (whisperer, target, [indices
    of the dialogue segments whispered]), or None. The line after the
    narration is the whisperer's when it's in quotation marks, or the
    narration leads straight into it; one that calls the whisperer by name
    is the user's own."""
    segments = list(segments or ())

    def cue(text):
        """(whisperer, target, leads straight into the next line)."""
        sentences = _sentences(text)
        sentence = sentences[-1] if sentences else ""
        match = WHISPER_WORDS.search(sentence)
        if not match:
            return None
        before, after = sentence[:match.start()], sentence[match.start():]
        if _NOT_WHISPERED.search(before) or re.search(r"\b(?:I|we)\b", before) or _mentions(before, user_name) \
                or _TOLD_ABOUT.search(after):
            return None
        named = [(found.start(), name) for name in others for label in _labels(name)
                 for found in re.finditer(rf"(?<!\w){re.escape(label)}(?!\w|['’]s)", before, re.IGNORECASE)]
        if not named:
            return None
        who = max(named)[1]
        target = None
        if not re.search(r"\b(?:me|my)\b", after, re.IGNORECASE) and not _mentions(after, user_name):
            target = _first_named(after, [name for name in others if name != who])
        leads = bool(re.search(r"\b(?:whisper|murmur)", after, re.IGNORECASE)) \
            and not re.search(r"[.!?…][\"”]?$", sentence)
        return who, target or user_name, leads

    for index, segment in enumerate(segments):
        if segment.get("type") != "narration":
            continue
        found = cue(segment.get("text", ""))
        if not found:
            continue
        who, target, leads = found
        span, quoted = [], False
        for later in range(index + 1, len(segments)):
            text = segments[later].get("text", "")
            if segments[later].get("type") == "narration":
                if _ASIDE_END.search(text) or re.search(r"\bI\b", text) or _mentions(text, user_name) \
                        or _first_named(text, [name for name in others if name != who]):
                    break
                continue
            if not span:
                quoted = bool(_QUOTE_OPENS.match(text))
                if not (quoted or leads):
                    break
            elif quoted and not _QUOTE_OPENS.match(text):
                break
            if vocative([segments[later]], [who]):
                break
            span.append(later)
        if not span and index and index == len(segments) - 1 and segments[index - 1].get("type") == "dialogue" \
                and _QUOTE_OPENS.match(segments[index - 1].get("text", "")) \
                and _SAID_QUIETLY.search(segment.get("text", "")) \
                and not vocative([segments[index - 1]], [who]):
            span = [index - 1]      # '"Ten minutes." *Maddie whispers to me.*'
        if span:
            return who, target, span
    return None


def private_part(entry):
    """{"to", "segments", "last"} for a message only part of which was
    whispered (error 48), else None."""
    part = (entry.get("perception") or {}).get("private")
    return part if isinstance(part, dict) and part.get("segments") else None


def split(entry):
    """A message as the parts people perceived differently: [entry] for most
    messages; for one only part of which was whispered, [the part said out
    loud, the whispered part]. The whispered part's perception record is a
    whisper: its words reach the speaker and the people it was whispered
    to; everyone else who saw the message saw them whisper."""
    part = private_part(entry)
    if not part:
        return [entry]
    record = entry.get("perception") or {}
    inside = set(part["segments"])
    segments = entry.get("segments") or []
    keep = {entry.get("speaker"), *part.get("to", []), part.get("from")}
    found = record.get("audience") or {}
    whispered = {}
    for name, level in found.items():
        if name in keep:
            whispered[name] = level
        elif level in SEES:
            whispered[name] = SAW
    public = {**entry, "segments": [segment for index, segment in enumerate(segments) if index not in inside],
              "perception": {**record, "private": None}}
    private = {**entry, "segments": [segment for index, segment in enumerate(segments) if index in inside],
               "perception": {**record, "delivery": WHISPER, "to": list(part.get("to", [])),
                              "audience": whispered, "private": None}}
    return [public, private]


def _hide_private(entry, level):
    """A message with a whispered part, as someone it wasn't whispered to
    perceived it: the whisper is "*Bonnie whispers something to Maddie.*" in
    the room (`level` "full"), and gone from what was overheard elsewhere."""
    part = private_part(entry)
    inside = set(part["segments"])
    who = part.get("from") or actor(entry)
    to = _joined(part.get("to") or [])
    line = f"{who} whispers something to {to}." if to else f"{who} whispers something."
    segments, marked = [], False
    for index, segment in enumerate(entry.get("segments") or []):
        if index not in inside:
            segments.append(segment)
        elif level == FULL and not marked:
            mark = {key: segment[key] for key in ("voice", "role") if segment.get(key)}
            segments.append({"type": "narration", "text": line, **mark})
            marked = True
    return {**entry, "segments": segments}


def _spoken(segments):
    return " ".join(segment.get("text", "") for segment in segments if segment.get("type") == "dialogue")


def vocative(segments, names):
    """Who the speech calls by name: a name opening a line or sentence and
    followed by a comma, colon, "?" or "!" ("Bonnie?", "Eric, get in here!"),
    or closing a sentence after a comma ("You coming, Bonnie?"). A mention
    ("Do you think Bonnie would agree?") doesn't count."""
    spoken = _spoken(segments).strip()
    if not spoken:
        return None
    for name in sorted(names, key=len, reverse=True):
        for label in _labels(name):
            label = re.escape(label)
            if re.search(rf"(?:^|[.!?…]\s+|\n)\s*[\"“']?(?:(?:hey|okay|ok|so|yo)\b[,\s]*)?{label}\b\s*[,:!?]",
                         spoken, re.IGNORECASE):
                return name
            if re.search(rf",\s*{label}\s*[?!.]", spoken, re.IGNORECASE):
                return name
    return None


def _room_mates(origin, scene_state, user_name, here, skip):
    """People in the room `origin` (everyone, while the user is unplaced),
    available, other than `skip`."""
    together = _together(scene_state, user_name, here)
    return [
        name for name, info in _people(scene_state).items()
        if name not in skip and (info or {}).get("participation") != UNAVAILABLE
        and (together or column((info or {}).get("location"), origin, scene_state) == SAME)
    ]


def _carried(who, history, scene_state, origin, user_name, here, places):
    """The channel a reply goes back on: answering a text or phone call from
    someone not in the room, or a call from another room of the building.
    (delivery, [sender]) or None. `history` is the messages since the user's
    latest one (inclusive), oldest first."""
    people = _people(scene_state)
    for entry in reversed(list(history or [])):
        record = entry.get("perception") or {}
        delivery = record.get("delivery")
        if delivery not in (TEXT, PHONE, CALL) or who not in (record.get("to") or []):
            continue
        sender = actor(entry)
        if sender == who or sender not in people:
            continue
        place = _location(sender, scene_state) or record.get("where")
        if _together(scene_state, user_name, here) or (place and same_room(place, origin)):
            return None
        if delivery == CALL:
            return (CALL, [sender]) if place and same_building(place, origin) else None
        return delivery, [sender]
    return None


def _whispered_back(who, segments, history, scene_state, origin, user_name, here):
    """A reply inside a whispered exchange (error 36, Eric, Dec 8): when the
    latest message from someone else was whispered to `who`, `who`'s answer
    goes back the same way, to the whisperer, unless it says otherwise (a
    call word is caught before this; here, a name called that isn't the
    whisperer's, or narration that names someone else in the scene: live,
    dec8e, "*She turns back to Maddie*" opened the exchange up).
    (WHISPER, [sender]) or None."""
    people = _people(scene_state)
    for entry in reversed(list(history or [])):
        sender = actor(entry)
        if sender == who:
            continue
        record = entry.get("perception") or {}
        part = private_part(entry)
        whispered = record.get("to") if record.get("delivery") == WHISPER else \
            (part.get("to") if part and part.get("last") else None)
        if whispered and part and part.get("from"):
            # The user wrote someone else's whisper (error 100): the two of
            # them answer each other.
            if who == part["from"]:
                whispered, sender = [who], part["to"][0]
            else:
                sender = part["from"]
        if not whispered or who not in whispered or sender not in people:
            return None
        place = _location(sender, scene_state) or record.get("where")
        if not (_together(scene_state, user_name, here) or (place and origin and same_room(place, origin))):
            return None
        others = [name for name in people if name not in (who, sender)]
        called = vocative(segments, others)
        narration = " ".join(segment.get("text", "") for segment in segments if segment.get("type") == "narration")
        if called or any(_mentions(narration, name) for name in others):
            return None
        return WHISPER, [sender]
    return None


_AWAY_FROM = re.compile(r"\b(?:away\s+from|past|behind|ignoring|instead\s+of)\s+$", re.IGNORECASE)
_TO_THEM = re.compile(r"\b(?:only\s+(?:she|he|they)\s+(?:can\s+|could\s+)?hears?|to\s+(?:her|him|them)\b|"
                      r"(?:her|his|their)\s+ear|close\s+to\s+(?:her|him|them)|closer\s+to\s+(?:her|him|them)|"
                      r"brushes\s+(?:hers|his|theirs)|face\s+(?:her|him|them))", re.IGNORECASE)


def _whispered_to_by_narration(segments, who, others):
    """Error 48 (live, dec10s): "*stepping closer to her and lowering his
    voice so only she can hear*" names nobody; the one person the message's
    narration names (not someone it turns "away from") is who it's to.
    None when that isn't one person, or the narration doesn't point at one."""
    narration = " ".join(segment.get("text", "") if segment.get("type") == "narration"
                         else _tags(segment.get("text", "")) for segment in segments)
    if not _TO_THEM.search(narration):
        return None
    named = set()
    for name in others:
        for label in _labels(name):
            for match in re.finditer(rf"(?<!\w){re.escape(label)}(?:['’]s)?(?!\w)", narration, re.IGNORECASE):
                if not _AWAY_FROM.search(narration[:match.start()]):
                    named.add(name)
    return next(iter(named)) if len(named) == 1 else None


def _settle(delivery, target, segments, who, people, origin, scene_state, user_name, here, history, places,
            context=None):
    """Python's checks on one possible delivery. (delivery, to) or None when
    it doesn't hold. A whisper needs someone to whisper to (named, called
    by name, the person just answered, or the only other person in the
    room); a text or phone call needs a named recipient (Eric's guide)."""
    others = [name for name in people if name != who]
    to = [target] if target else []
    if delivery == "plain call":
        if not to:
            return None
        place = _location(to[0], scene_state)
        delivery = CALL if place and same_building(place, origin) else PHONE
    if delivery in (TEXT, PHONE) and not to:
        called = vocative(segments, others)
        to = [called] if called else []
        if not to:
            return None
    if delivery == WHISPER and not to:
        mates = _room_mates(origin, scene_state, user_name, here, {who})
        called = vocative(segments, others)
        last = actor(history[-1]) if history else None
        pointed = _whispered_to_by_narration(context or segments, who, others)
        if called:
            to = [called]
        elif pointed and pointed in mates:
            to = [pointed]
        elif last in mates:
            to = [last]
        elif len(mates) == 1:
            to = mates
        else:
            return None
    return delivery, to


def perceive(entry, scene_state, *, user_name, history=(), before=None, here=None, places=None, hint=None):
    """The perception record for one message, decided when it is saved:
    {"delivery", "to", "noise", "where", "audience"}.

    `scene_state` is the scene after the message, `before` the scene before
    it, `here` the off-screen /continue place (None: with the user),
    `history` the messages since the user's latest one (for replies that
    keep a channel), `places` the pack's places (places.Places) and `hint`
    the router's reading of a user message ({"delivery", "to"}), used only
    when the words themselves say nothing."""
    segments = entry.get("segments") or []
    who = actor(entry)
    people = list(_people(scene_state))
    here = here if here is not None else entry.get("focus_location")
    origin = where(entry, scene_state, user_name=user_name, before=before, here=here)
    history = list(history or [])
    others = [name for name in people if name != who]
    found, noise = detect(segments, who, others, first_person=who == user_name)
    private = None
    dialogue = [index for index, segment in enumerate(segments) if segment.get("type") == "dialogue"]
    if dialogue and any(delivery == WHISPER for delivery, _ in found):
        # Error 48 (Eric, Dec 9): only the whispered lines are private.
        target, span = whisper_span(segments, who, others, first_person=who == user_name)
        if span != dialogue:
            found = [item for item in found if item[0] != WHISPER]
            settled = _settle(WHISPER, target, [segments[index] for index in span], who, people, origin,
                              scene_state, user_name, here, history, places, context=segments) if span else None
            if settled:
                private = {"to": settled[1], "segments": span, "last": span[-1] == dialogue[-1]}

    if private is None and who == user_name and dialogue:
        written = written_whisper(segments, user_name, others)
        if written:
            private = {"to": [written[1]], "segments": written[2], "last": written[2][-1] == dialogue[-1],
                       "from": written[0]}

    chosen = None
    for delivery, target in found:
        chosen = _settle(delivery, target, segments, who, people, origin, scene_state, user_name, here,
                         history, places)
        if chosen:
            break
    delivery, to = chosen or (NORMAL, [])
    together = _together(scene_state, user_name, here)
    if delivery == NORMAL and not together:
        # A line that calls someone in another room of the building by name,
        # or someone whose whereabouts aren't known: they answer and join the
        # scene (the Dec 7 rule for unplaced characters).
        called = vocative(segments, others)
        place = _location(called, scene_state) if called else None
        if place and origin and same_building(place, origin) and not same_room(place, origin):
            delivery, to = CALL, [called]
        elif called and place is None and origin \
                and (_people(scene_state).get(called) or {}).get("participation") != UNAVAILABLE:
            delivery, to = CALL, [called]
    # Only words go back on a channel: narration alone answers nobody (live,
    # dec8e: "*I step out onto the balcony and slide the door shut behind
    # me.*" came out "call to Bonnie", after Bonnie had called to Eric).
    speaks = bool(_spoken(segments).strip())
    if delivery == NORMAL and speaks:
        carried = _carried(who, history, scene_state, origin, user_name, here, places)
        if carried and (who != user_name or carried[0] == CALL):
            delivery, to = carried
    if delivery == NORMAL and speaks:
        delivery, to = _whispered_back(who, segments, history, scene_state, origin, user_name, here) \
            or (delivery, to)
    out_loud = private or any(segment.get("type") == "narration" and _ASIDE_END.search(segment.get("text", ""))
                              and re.search(r"\b(?:out\s+loud|aloud|to\s+(?:the\s+room|everyone|everybody|the\s+group))\b",
                                            segment.get("text", ""), re.IGNORECASE)
                              for segment in segments)
    if delivery == NORMAL and hint and not out_loud:
        # Not when the words themselves say part of it was out loud (live,
        # dec10s: "*whisper to Maddie* … *Then, out loud to everyone:* Who
        # wants pizza?" became all whisper from the router's reading).
        hinted = str(hint.get("delivery") or "").strip().lower()
        spoken_only = re.search(r"\bwhisper\w*", _spoken(segments), re.IGNORECASE) and not any(
            re.search(r"\bwhisper\w*", segment.get("text", "") if segment.get("type") == "narration"
                      else _tags(segment.get("text", "")), re.IGNORECASE) for segment in segments)
        if hinted == WHISPER and spoken_only:
            # "Bonnie, whisper to Maddie what you think…" (live, dec10t): Eric
            # asking someone else to whisper, said out loud.
            hinted = ""
        if hinted in (WHISPER, CALL, TEXT, PHONE):
            names = _resolve_all(hint.get("to"), others)
            settled = _settle(hinted, names[0] if names else None, segments, who, people, origin,
                              scene_state, user_name, here, history, places)
            if settled:
                delivery, to = settled
    record = {"delivery": delivery, "to": to, "noise": noise, "where": origin}
    record["audience"] = audience(entry, scene_state, delivery, to, user_name=user_name, noise=noise,
                                  here=here, before=before, places=places)
    if private and delivery != WHISPER:
        record["private"] = private
        if private.get("from") and private["segments"] == dialogue:
            # Nothing was said out loud: the rest of the room saw it happen.
            inside = {who, private["from"], *private["to"]}
            record["audience"] = {name: SAW if level == FULL and name not in inside else level
                                  for name, level in record["audience"].items()
                                  if name in inside or level != HEARD}
    return record


# ----- the audience ---------------------------------------------------------------------

def _combine(words, sight, has_words):
    """One level from what reached someone of the words (a RULES cell) and
    of what happened (a NARRATION cell)."""
    sees = sight == FULL or words in SEES
    hears = has_words and words in HEARS
    if sees:
        return FULL if hears or not has_words else SAW
    if hears:
        return HEARD
    return NOISE if sight == NOISE else None


def audience(entry, scene_state, delivery=NORMAL, to=(), *, user_name, noise="", here=None, before=None,
             places=None):
    """{name: level} for one message: the main characters and the user
    character who perceived it (nobody else is tracked). The speaker is
    always "full"; unavailable people (asleep) get nothing."""
    segments = entry.get("segments") or []
    speaker = entry.get("speaker")
    here = here if here is not None else entry.get("focus_location")
    has_words = any(segment.get("type") == "dialogue" for segment in segments)
    delivery = delivery if delivery in RULES else NORMAL
    origin = where(entry, scene_state, user_name=user_name, before=before, here=here)
    together = _together(scene_state, user_name, here)
    sight_row = NARRATION["noise" if noise else "silent"]
    targets = set(to or ())
    result = {}
    for name, info in _people(scene_state).items():
        info = info or {}
        if name == speaker:
            result[name] = FULL
            continue
        if info.get("participation") == UNAVAILABLE:
            continue
        place = info.get("location") or None
        spot = SAME if together else column(place, origin, scene_state, places)
        if place is None and not together and delivery == CALL and name in targets:
            spot = OPEN     # called by name, whereabouts unknown: within earshot
        listening = info.get("listening")
        if listening and spot in (OPEN, CLOSED) and in_large_building(origin, places) \
                and not _HALLWAY.search(room_name(place)):
            listening = None    # a hotel: only from the hallway at the door (Eric, Dec 10)
        if spot in (OPEN, CLOSED) and listening and same_room(listening, origin):
            words = EAVESDROP[delivery] if has_words else None
            sight = NOISE if noise else None
        else:
            words = RULES[delivery][spot][0 if name in targets else 1] if has_words else None
            sight = sight_row[spot]
            if spot == OPEN and has_words and words is None and delivery in MUFFLED \
                    and _overhears(origin, place, places):
                # Talk through an open door at home: voices, or with "words" the words.
                if OPEN_DOOR == "words":
                    words = HEARD
                elif sight is None:
                    sight = NOISE
        level = _combine(words, sight, has_words)
        if level:
            result[name] = level
    return result


# ----- reading saved messages ----------------------------------------------------------

def levels(entry, *, user_name, same=same_place):
    """{name: level} for a saved message: its perception record, or for one
    saved before perception (schema 6), everyone its scene state shows
    perceiving the scene (presence.py) at "full". None when there is no way
    to tell (no record, no scene state): treat that as everyone."""
    record = entry.get("perception")
    if isinstance(record, dict) and isinstance(record.get("audience"), dict):
        return dict(record["audience"])
    state = entry.get("scene_state")
    if not state:
        return None
    result = {name: FULL for name in presence_perceivers(state, user_name, entry.get("focus_location"), same)}
    if entry.get("speaker") in _people(state):
        result[entry["speaker"]] = FULL
    return result


def level_of(entry, name, *, user_name):
    """What `name` perceived of a saved message (None: nothing)."""
    if name == entry.get("speaker"):
        return FULL
    found = levels(entry, user_name=user_name)
    return FULL if found is None else found.get(name)


def perceivers_of(entry, wanted, *, user_name, everyone=()):
    """The people whose level for a saved message is in `wanted` (HEARS,
    SEES, KNOWS); the speaker always. `everyone` stands in when the message
    can't tell."""
    found = levels(entry, user_name=user_name)
    if found is None:
        names = list(everyone)
    else:
        names = [name for name, level in found.items() if level in wanted]
    speaker = entry.get("speaker")
    if speaker and speaker not in names and (found is None or speaker in found):
        names.append(speaker)
    return names


def _parts(level):
    """(sees, hears, noise) for a level."""
    return (level in SEES, level in HEARS, level == NOISE)


def _union(found):
    sees = any(part[0] for part in found)
    hears = any(part[1] for part in found)
    if sees and hears:
        return FULL
    if sees:
        return SAW
    if hears:
        return HEARD
    return NOISE if any(part[2] for part in found) else None


def _joined(names):
    names = list(names)
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def _as_perceived(entry, level):
    """A copy of a message as someone who perceived it at `level` would tell
    it, for their transcript."""
    record = entry.get("perception") or {}
    delivery = record.get("delivery") or NORMAL
    who = actor(entry)
    place = room_name(record.get("where")) or "nearby"
    segments = entry.get("segments") or []
    narration = [segment for segment in segments if segment.get("type") == "narration"]
    dialogue = [segment for segment in segments if segment.get("type") == "dialogue"]
    if level == SAW:
        to = _joined(record.get("to") or [])
        if delivery == WHISPER:
            line = f"{who} whispers something to {to}." if to else f"{who} whispers something."
        elif delivery == TEXT:
            line = f"{who} types a message on their phone."
        else:
            line = f"{who} says something you can't make out."
        mark = {key: dialogue[0][key] for key in ("voice", "role") if dialogue and dialogue[0].get(key)}
        return {**entry, "segments": narration + [{"type": "narration", "text": line, **mark}]}
    if level == HEARD:
        lead = {
            CALL: f"Called out from {place}, out of sight",
            TEXT: f"A text from {who}",
            PHONE: f"{who}, on the phone",
        }.get(delivery, f"Overheard from {place}, out of sight")
        return {**entry, "segments": [{"type": "narration", "text": lead}] + dialogue}
    if not record.get("noise"):
        # Talk through an open door at home: whose voice, not the words.
        return {**entry, "speaker": NOISE_SPEAKER, "message_type": "character",
                "muffled": {"place": place, "voices": [who]},
                "segments": [{"type": "narration", "text": _voices_line([who], place)}]}
    phrase = _NOISE_PHRASES.get(str(record.get("noise") or "").split()[0], "A loud noise")
    return {**entry, "speaker": NOISE_SPEAKER, "message_type": "character",
            "segments": [{"type": "narration", "text": f"{phrase} comes from {place}."}]}


def _voices_line(voices, place):
    if len(voices) == 1:
        return f"{voices[0]}'s voice comes from {place}, too muffled to make out the words."
    return f"Voices come from {place} ({_joined(voices)}), too muffled to make out the words."


def view_for(history, viewer, *, user_name):
    """The messages `viewer` perceived, as they perceived them, oldest first:
    what they missed is left out, and the rest is told from where they
    were ("*Bonnie whispers something to Eric.*", "*Called out from Kitchen,
    out of sight*", "*A crash comes from Bedroom 1.*"). `viewer` can be a list:
    then a message shows as much as any of them perceived (the router's
    view of a scene). Messages saved before perception go by the scene
    state saved with them (presence.py)."""
    viewers = [viewer] if isinstance(viewer, str) else [name for name in viewer if name]
    seen = []
    for entry in history:
        if entry.get("speaker") in viewers:
            seen.append(entry)
            continue
        found = levels(entry, user_name=user_name)
        if found is None:
            seen.append(entry)
            continue
        level = _union([_parts(found.get(name)) for name in viewers])
        part = private_part(entry)
        if part and level in KNOWS and not any(name in (*part.get("to", []), part.get("from")) for name in viewers):
            if level == SAW and part.get("from"):
                level = FULL    # every word of it was the whisper (error 100): they saw the rest
            if level in (FULL, HEARD):
                entry = _hide_private(entry, level)
        if level == FULL:
            seen.append(entry)
        elif level:
            told = _as_perceived(entry, level)
            last = seen[-1].get("muffled") if seen else None
            if told.get("muffled") and last and last["place"] == told["muffled"]["place"]:
                # One line for a muffled conversation, not one per message.
                voices = list(dict.fromkeys(last["voices"] + told["muffled"]["voices"]))
                told = {**told, "muffled": {"place": last["place"], "voices": voices},
                        "segments": [{"type": "narration", "text": _voices_line(voices, last["place"])}]}
                seen[-1] = told
            else:
                seen.append(told)
    return seen


def hearing_note(viewer, scene_state, *, user_name, places=None, latest=None):
    """A few lines for a character's turn prompt, when they matter: who else
    is in the building but can't hear them talk normally, and how to reach
    them; how to say something to one person in the room; and how the latest
    message reached them (a call from another room, a text, a phone call),
    so the reply goes back the same way. "" when there's nothing to say.
    Nobody's room is named, and eavesdroppers are never mentioned."""
    people = _people(scene_state)
    me = _location(viewer, scene_state)
    lines = []
    if me and _location(user_name, scene_state) and "rooms" in (scene_state or {}):
        around = [name for name, info in people.items()
                  if name != viewer and (info or {}).get("participation") != UNAVAILABLE
                  and (info or {}).get("location")]
        elsewhere = [name for name in around
                     if same_building(people[name]["location"], me) and not same_room(people[name]["location"], me)]
        here = [name for name in around if same_room(people[name]["location"], me)]
        reach = {name: talk_reaches(me, people[name]["location"], scene_state, places) for name in elsewhere}
        deaf = [name for name in elsewhere if reach[name] is None]
        overhear = [name for name in elsewhere if reach[name] == HEARD]
        voices = [name for name in elsewhere if reach[name] == NOISE]
        building = room_name(str(me).split("/")[0])
        if deaf:
            lines.append(
                f"{_joined(deaf)} {'is' if len(deaf) == 1 else 'are'} elsewhere in {building} and "
                f"can't hear you talk normally. To reach them, call out in narration (*{viewer} calls out "
                f"to {deaf[0]}*) or go to them."
            )
        if overhear:
            lines.append(
                f"{_joined(overhear)} {'is' if len(overhear) == 1 else 'are'} elsewhere in {building} but "
                f"can overhear what you say through the open door. To talk privately, close the door "
                f"(in narration) or whisper."
            )
        if voices:
            lines.append(
                f"{_joined(voices)} can hear voices from your room through the open door, not the words."
            )
        if len(here) > 1:
            lines.append(f"A whisper in narration (*{viewer} whispers to {here[0]}*) reaches only that person.")
    record = (latest or {}).get("perception") or {}
    if latest and viewer in (record.get("to") or []) and actor(latest) != viewer:
        sender = actor(latest)
        level = level_of(latest, viewer, user_name=user_name)
        if record.get("delivery") == TEXT and level == HEARD:
            lines.append(f"{sender} texted you. Your answer goes back by text unless you say otherwise.")
        elif record.get("delivery") == PHONE and level == HEARD:
            lines.append(f"{sender} is on the phone with you. Your answer goes over the phone.")
        elif record.get("delivery") == CALL and level == HEARD:
            lines.append(f"{sender} called to you from another room. Call back, or go to them.")
    if not lines:
        return ""
    return "WHO CAN HEAR YOU:\n" + "\n".join(f"- {line}" for line in lines)


def describe(record, *, user_name=None):
    """One line for /debug: how a message was delivered and who got what."""
    if not record:
        return ""
    how = record.get("delivery") or NORMAL
    if record.get("to"):
        how += f" to {_joined(record['to'])}"
    if record.get("noise"):
        how += f", a noise ({record['noise']})"
    order = {FULL: 0, HEARD: 1, SAW: 2, NOISE: 3}
    audience_ = record.get("audience") or {}
    got = ", ".join(f"{name} {level}" for name, level in sorted(audience_.items(), key=lambda item: order.get(item[1], 9)))
    return f"{how} | {got or 'nobody'}"
