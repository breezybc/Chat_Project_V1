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

Spoken exits
    spoken_exit(segments, speaker=None)
                           the exit a character states in their own words
                           ("I'm heading out", "Gotta go", "I'm going to
                           bed"), or None: {"quote", "to", "segment"}.
                           scene_manager.py moves them; perception.py counts
                           the words where they were said.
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


# ----- spoken exits ---------------------------------------------------------------

# A character saying they're leaving, in their own words: "I'm heading out",
# "Gotta go", "I'm going to bed". Read by Python (scene_manager.py moves
# them, perception.py counts the words where they were said). Only the last
# two spoken sentences count, so an exit followed by more talk isn't one.

# Words allowed before the exit in its clause: "Okay, so I'm heading out",
# "Alright guys I gotta go", "I think I'll head out". Anything else ("No way
# I'm leaving", "Maybe I should go", "She thinks I'm leaving") isn't an exit.
_LEAD_WORDS = frozenset("""
okay ok alright alrighty all right well so and anyway anyways anyhow welp yeah yep yup look listen
honestly seriously sorry guys man dude bro then now hey oh ugh god gosh actually hmm uh um cool great
fine good perfect whatever nope nah yes no i think guess suppose figure reckon but just jeez geez wow
babe y'all folks everyone everybody right sweet mm mhm haha lol eh also really
""".split())
_ADVERBS = r"(?:(?:just|really|probably|definitely|seriously|honestly|actually|literally|finally|officially|" \
           r"kinda|kind\s+of|prolly|totally|also|now|then|so|gonna\s+have\s+to)\s+)*"
# Who: "I'm", "I gotta", "I should", "I'll"..., or nothing at the start of a
# clause ("Heading out.", "Gotta run."). Group "how": the form the verb takes.
_BARE_LEAD = r"(?:(?:okay|ok|alright|well|so|anyway|anyways|yeah|yep|welp|right|and|but|then|guys|man|dude|bro)\s+)*"
_WHO = re.compile(
    r"\bi(?:'m|\s+am|m)\s+" + _ADVERBS + r"(?P<gonna>(?:gonna|going\s+to|about\s+to)\s+" + _ADVERBS + r")?"
    r"|\bi(?:'ve|\s+have)?\s+" + _ADVERBS + r"(?:gotta|got\s+to)\s+" + _ADVERBS + r"(?P<must1>)"
    r"|\bi\s+" + _ADVERBS + r"(?:have|need)\s+to\s+" + _ADVERBS + r"(?P<must2>)"
    r"|\bi\s*(?:'d|\s+had)?\s+" + _ADVERBS + r"better\s+" + _ADVERBS + r"(?P<should1>)"
    r"|\bi\s+" + _ADVERBS + r"(?:should|must|ought\s+to)\s+" + _ADVERBS + r"(?P<should2>)"
    r"|\bi(?:'ll|\s+will)\s+" + _ADVERBS + r"(?P<will>)"
    r"|^" + _BARE_LEAD + r"(?P<bare_must>(?:gotta|got\s+to)\s+" + _ADVERBS + r")"
    r"|^" + _BARE_LEAD + r"(?P<bare>)",
    re.IGNORECASE,
)
_TO_PLACE = r"(?:to|into|over\s+to|back\s+to|out\s+to|up\s+to|down\s+to)\s+\S"
_JUST_NOW = r"(?:\s+(?:now|right\s+now|too|then|early|for\s+(?:the\s+)?night|for\s+real))*$"
# The exit itself, after "who": (pattern, where to). "home" goes home,
# "bed" to their own room. The form decides which patterns apply: "ing"
# after "I'm", "base" after the rest.
_EXITS = [
    # heading out / home / back / to the library / over to Bonnie's / up to bed
    ("ing", r"heading\s+(?:on\s+)?(?:out|off)(?:\s+of\s+here)?(?:\s+for\s+\w.*)?" + _JUST_NOW, None),
    ("ing", r"heading\s+(?:on\s+|back\s+|straight\s+)?home\b.*", "home"),
    ("ing", r"heading\s+(?:up\s+|off\s+|on\s+)?to\s+(?:bed|sleep)\b.*", "bed"),
    ("ing", r"heading\s+back(?:\s+now)?$", None),
    ("ing", r"heading\s+(?:off\s+|out\s+|on\s+)?" + _TO_PLACE + r".*", None),
    ("base", r"head\s+(?:on\s+)?(?:out|off)(?:\s+of\s+here)?(?:\s+for\s+\w.*)?" + _JUST_NOW, None),
    ("base", r"head\s+(?:on\s+|back\s+|straight\s+)?home\b.*", "home"),
    ("base", r"head\s+(?:up\s+|off\s+|on\s+)?to\s+(?:bed|sleep)\b.*", "bed"),
    ("base", r"head\s+back(?:\s+now)?$", None),
    ("base", r"head\s+(?:off\s+|out\s+|on\s+)?" + _TO_PLACE + r".*", None),
    # going home / to bed / to sleep / back home
    ("ing", r"going\s+(?:back\s+|straight\s+|on\s+)?home\b.*", "home"),
    ("ing", r"going\s+(?:to\s+bed|to\s+sleep|up\s+to\s+bed)\b.*", "bed"),
    ("ing", r"going\s+back\s+to\s+(?:the|my|our)\s+\S.*", None),
    # driving / walking home, driving back to Lakeside (live, Dec 9: Maddie's
    # "I'm driving home alone")
    ("ing", r"(?:driving|walking|biking|cycling|riding|jogging|running)\s+(?:myself\s+)?(?:back\s+|straight\s+)?"
            r"home\b.*", "home"),
    ("base", r"(?:drive|walk|bike|cycle|ride|jog|run)\s+(?:myself\s+)?(?:back\s+|straight\s+)?home\b.*", "home"),
    ("ing", r"(?:driving|walking|biking|cycling|riding)\s+(?:myself\s+)?" + _TO_PLACE + r".*", None),
    ("base", r"(?:drive|walk|bike|cycle|ride)\s+(?:myself\s+)?" + _TO_PLACE + r".*", None),
    # go / go home / go to bed (base): "I gotta go", "I'm gonna go"
    ("base", r"go(?:\s+(?:now|right\s+now|too|then|anyway|for\s+real))*$", None),
    ("base", r"go\s+(?:back\s+|straight\s+|on\s+)?home\b.*", "home"),
    ("base", r"go\s+(?:to\s+bed|to\s+sleep|up\s+to\s+bed|(?:get|grab)\s+some\s+(?:sleep|rest))\b.*", "bed"),
    ("must", r"go\s+(?:back\s+)?to\s+\S.*", None),     # "I gotta go to class", not "I should go to..."
    # leaving / leave
    ("ing", r"leaving(?:\s+(?:now|right\s+now|too|then|early|for\s+(?:home|the\s+night|good|real)|"
            r"you\s+(?:two|guys|all|both)?\s*(?:to\s+it|alone)))*$", None),
    ("base", r"leave(?:\s+(?:now|right\s+now|too|then|early|you\s+(?:two|guys|all|both)?\s*(?:to\s+it|alone)))*$", None),
    # taking off / take off, splitting, bouncing, running
    ("ing", r"(?:taking\s+off|splitting|bouncing)" + _JUST_NOW, None),
    ("base", r"(?:take\s+off|split|bounce|scram|jet|dip)" + _JUST_NOW, None),
    ("must", r"run(?:\s+(?:now|too|then))*$", None),
    # turning in, calling it a night, hitting the sack
    ("ing", r"turning\s+in(?:\s+(?:now|early|too|for\s+the\s+night))*$", "bed"),
    ("base", r"turn\s+in(?:\s+(?:now|early|too|for\s+the\s+night))*$", "bed"),
    ("ing", r"calling\s+it\s+(?:a\s+night|an\s+early\s+night|for\s+(?:the\s+)?night|for\s+tonight)\b.*", "bed"),
    ("base", r"call\s+it\s+(?:a\s+night|an\s+early\s+night|for\s+(?:the\s+)?night|for\s+tonight)\b.*", "bed"),
    ("ing", r"calling\s+it\s+(?:a\s+day|for\s+the\s+day)\b.*", None),
    ("base", r"call\s+it\s+(?:a\s+day|for\s+the\s+day)\b.*", None),
    ("ing", r"hitting\s+the\s+(?:sack|hay)\b.*", "bed"),
    ("base", r"hit\s+the\s+(?:sack|hay)\b.*", "bed"),
    ("ing", r"hitting\s+the\s+road\b.*", None),
    ("base", r"hit\s+the\s+road\b.*", None),
    # getting going / get going / get home / get some sleep
    ("ing", r"getting\s+(?:going|moving|out\s+of\s+here|outta\s+here|on\s+the\s+road|out\s+of\s+your\s+hair)" + _JUST_NOW, None),
    ("ing", r"getting\s+(?:back\s+)?home\b.*", "home"),
    ("base", r"get\s+(?:going|moving|out\s+of\s+here|outta\s+here|on\s+the\s+road|out\s+of\s+your\s+hair)" + _JUST_NOW, None),
    ("base", r"get\s+(?:back\s+)?home\b.*", "home"),
    ("base", r"get\s+(?:to\s+bed|some\s+(?:sleep|rest))\b.*", "bed"),
    # "I should be going", "I'd better be off"
    ("should", r"be\s+(?:going|off|on\s+my\s+way|heading\s+(?:out|off|back))" + _JUST_NOW, None),
    ("should", r"be\s+(?:heading|getting|going)\s+home\b.*", "home"),
    # "I'll see myself out", "I'll leave you to it", "I'll head out" (base, above)
    ("base", r"(?:see|let|show)\s+myself\s+out(?:\s+now)?$", None),
    ("base", r"make\s+(?:a\s+move|tracks)" + _JUST_NOW, None),
    # "I'm out of here", "outta here"; bare "I'm out" / "I'm off" need a goodbye
    ("ing", r"(?:out\s+of\s+here|outta\s+here)" + _JUST_NOW, None),
    ("ing", r"out" + _JUST_NOW, "farewell"),
    ("ing", r"off\s+(?:to\s+bed|to\s+sleep|to\s+get\s+some\s+sleep)\b.*", "bed"),
    ("ing", r"off\s+home\b.*", "home"),
    ("ing", r"off\s+(?:back\s+)?" + _TO_PLACE + r".*", None),
    ("ing", r"off(?:\s+(?:now|then|too))*$", "farewell"),
]
_FORMS = {
    # which pattern forms each kind of "who" takes
    "i_am": ("ing",),
    "gonna": ("base",),
    "must": ("base", "must", "should"),
    "should": ("base", "should"),
    "will": ("base",),
    "bare_must": ("base", "must", "should"),
    "bare": ("ing",),
}
# "I'll go" and "I'm gonna go" alone aren't exits ("Fine, I'll go first");
# "I'll" takes only these.
_WILL_ONLY = re.compile(r"^(?:head|see|let|show|leave|get\s+going|get\s+out|get\s+home|take\s+off|turn\s+in|"
                        r"call\s+it|hit\s+the|make\s+(?:a\s+move|tracks)|go\s+(?:home|to\s+bed|to\s+sleep)|"
                        r"(?:drive|walk|bike|cycle|ride|jog|run)\s+(?:myself\s+)?(?:back\s+|straight\s+)?home)",
                        re.IGNORECASE)
_EXIT_PATTERNS = [(form, re.compile(pattern, re.IGNORECASE), to) for form, pattern, to in _EXITS]
# A time still to come ("after this", "tomorrow", "in a minute"): a plan, not
# an exit now.
_LATER = re.compile(
    r"\b(?:after|afterwards?|later|tomorrow|tonight|soon|eventually|someday|sometime|next|"
    r"weekend|monday|tuesday|wednesday|thursday|friday|saturday|sunday|morning|afternoon|evening|"
    r"noon|midnight|o'clock|when|whenever|once|until|till|til|"
    r"in\s+(?:a|an|one|two|five|ten|fifteen|twenty|thirty|a\s+few|a\s+couple|\d+)\s*"
    r"(?:min|mins|minute|minutes|sec|secs|second|seconds|bit|while|moment|hour|hours|few)|"
    r"at\s+\d|by\s+\d|this\s+(?:week|weekend|summer|semester|year)|"
    r"for\s+(?:the\s+)?(?:weekend|break|holidays?|summer|winter|thanksgiving|christmas|easter|spring\s+break))\b",
    re.IGNORECASE,
)
# A condition or a threat ("if you're not ready, I'm leaving", "or I'm out").
_CONDITION = re.compile(r"\b(?:if|unless|otherwise|or\s+else|whether|in\s+case)\b", re.IGNORECASE)
# A polite "if" isn't a condition ("I'm heading out, if that's okay").
_POLITE_IF = re.compile(r"\bif\s+(?:that's|that\s+is|it's|it\s+is)\s+(?:okay|ok|alright|all\s+right|cool|fine)\b"
                        r"|\bif\s+(?:you|y'all|you\s+guys)\s+don't\s+mind\b|\bif\s+nobody\s+minds\b", re.IGNORECASE)
# A name or a tag after a condition ("..., if you keep that up, Maddie"),
# not a clause of its own.
_ADDRESS = re.compile(
    r"(?:(?:okay|ok|alright|guys|man|dude|bro|babe|everyone|everybody|you\s+two|you\s+guys|y'all|seriously|"
    r"honestly|though|then|too)\s*)+[.!?…]*|[A-Z][\w'’-]*(?:\s+[A-Z][\w'’-]*)?[.!?…]*")


def _condition_after(later):
    """True when the clause after the exit makes it conditional ("I'm
    leaving, if you keep that up", "I'm out, unless..."), not when that "if"
    has a clause of its own after it ("I'm driving home alone; if you want to
    crash in there, feel free": live, Dec 9)."""
    if not later or not re.match(r"\s*(?:if|unless|otherwise|or\s+else)\b", later[0], re.IGNORECASE):
        return False
    if not re.match(r"\s*if\b", later[0], re.IGNORECASE):
        return True
    return all(_ADDRESS.fullmatch(part.strip()) for part in later[1:])
# Leaving with someone ("I'm heading out with Maddie"): a group move, not the
# speaker's own.
_WITH_SOMEONE = re.compile(r"\bwith\s+(?:you|y'all|us|them|him|her|me|[A-Z][a-z])")
# More talk that takes the exit back ("I should go. But I don't want to.",
# "before I go", "actually, wait").
_TAKEN_BACK = re.compile(
    r"\b(?:but\s+(?:first|not|i\s+don't|i\s+can't|i\s+won't|i'm\s+not|i\s+am\s+not|maybe|wait|then|before|one)|"
    r"before\s+i\s+(?:go|leave|head|take\s+off)|hold\s+on|on\s+second\s+thought|never\s*mind|"
    r"or\s+not|i'll\s+stay|i\s+will\s+stay|i'm\s+staying|i\s+am\s+staying|i\s+can\s+stay|i\s+could\s+stay|"
    r"one\s+more|just\s+kidding|kidding|not\s+yet)\b"
    r"|^(?:actually|wait)\b",
    re.IGNORECASE,
)
# A goodbye, for a bare "I'm out" or "I'm off" ("Nah, I'm out" turns down a
# dare; "I'm out. Night, guys." leaves).
_FAREWELL = re.compile(
    r"^(?:(?:okay|ok|alright|well|anyway|so|and)\s+)?(?:good\s*night|g'?night|nite|night|bye(?:-bye)?|goodbye|"
    r"later|laters|see\s+(?:you|ya|y'all)|cya|peace(?:\s+out)?|take\s+care|catch\s+(?:you|ya)|"
    r"have\s+a\s+good\s+(?:night|one|evening|weekend)|sleep\s+well|sweet\s+dreams)\b",
    re.IGNORECASE,
)
# Closing narration that keeps the speaker here: '"I should go." *She doesn't
# move.*' Only a sentence about them (a pronoun or their name first) counts.
_STAYS = re.compile(
    r"\b(?:doesn't|does\s+not|don't|didn't|never|makes\s+no\s+move\s+to)\s+(?:move|leave|go|get\s+up|budge|stand)\b"
    r"|\bmakes\s+no\s+move\b|\bstays?\s+(?:put|where|right\s+where|seated|on|in|at)\b|\bstay(?:s|ed)?\b$"
    r"|\blinger(?:s|ed|ing)?\b|\bsits?\s+(?:back\s+)?down\b|\bsinks?\s+back\b|\bsettles?\s+back\b"
    r"|\bturns?\s+back\b|\bchanges?\s+(?:her|his|their)\s+mind\b|\bisn't\s+going\s+anywhere\b",
    re.IGNORECASE,
)
_OWN_CLAUSE = re.compile(r"^(?:but|then|yet|and|still)\s+(?!who\b|which\b|while\b|whose\b)(?:(?:she|he|they)\b|[a-z])")
_SUBJECT_FIRST = re.compile(r"^(?:(?:but|then|yet|still|and)\s+)?(?:she|he|they|her|his|their)\b", re.IGNORECASE)
_SPEECH_SENTENCE = re.compile(r"[^.!?…\n]+(?:[.!?…]+|$)")
_CLAUSE = re.compile(r"\s*(?:[,;:—–]|\s-\s|\.\.\.)\s*")
_QUOTES = str.maketrans({"“": '"', "”": '"', "’": "'", "‘": "'", "`": "'"})


def _clauses(sentence):
    return [part for part in _CLAUSE.split(sentence) if part.strip()]


def _exit_in(clause):
    """The exit a clause states: (where to, the exit's start), or None."""
    text = clause.strip().rstrip(".!…").strip()
    if not text:
        return None
    for who in _WHO.finditer(text):
        lead = text[:who.start()].strip(" ,")
        if lead and not all(word.casefold().strip("!.,") in _LEAD_WORDS for word in lead.split()):
            continue
        groups = who.groupdict()
        if groups.get("gonna") is not None:
            kind = "gonna"
        elif groups.get("must1") is not None or groups.get("must2") is not None:
            kind = "must"
        elif groups.get("should1") is not None or groups.get("should2") is not None:
            kind = "should"
        elif groups.get("will") is not None:
            kind = "will"
        elif groups.get("bare_must") is not None:
            kind = "bare_must"
        elif groups.get("bare") is not None:
            kind = "bare"
        else:
            kind = "i_am"
        readings = [(kind, text[who.end():].strip())]
        if kind == "gonna":
            readings.append(("i_am", text[who.start("gonna"):].strip()))   # "I'm going to bed"
        for kind, rest in readings:
            if kind == "will" and not _WILL_ONLY.match(rest):
                continue
            for form, pattern, to in _EXIT_PATTERNS:
                if form in _FORMS[kind] and pattern.match(rest):
                    return to, who.start()
    return None


def spoken_exit(segments, speaker=None):
    """The exit a character states in their own words, or None: {"quote":
    the sentence, "to": "home", "bed" or None, "segment": the index of its
    dialogue segment}. "I'm heading out", "I'm heading home", "Gotta go",
    "I'm going to bed", "I'll see myself out", "I'm off to the library".

    Not an exit: a question, a negation, a condition or threat ("if...",
    "or I'm leaving"), a time still to come ("after this", "tomorrow", "in a
    minute"), a wish ("I want to go home", "maybe I should go"), "we", a
    goodbye alone ("Goodnight", which the host says too), an exit taken
    back ("I should go. But I don't want to.", "before I go...") or followed
    by more talk (only the last two spoken sentences count), or closing
    narration that keeps them ('*She doesn't move.*'). A bare "I'm out" or
    "I'm off" counts only with a goodbye ("Nah, I'm out" turns down a dare).
    `speaker` lets closing narration that names them count too."""
    spoken = []
    for index, segment in enumerate(segments or ()):
        if segment.get("type") != "dialogue":
            continue
        text = str(segment.get("text") or "").translate(_QUOTES).replace('"', " ")
        spoken += [(index, sentence.strip()) for sentence in _SPEECH_SENTENCE.findall(text) if sentence.strip()]
    if not spoken:
        return None
    last = spoken[-2:]
    farewell = any(_FAREWELL.match(clause.strip()) for _, sentence in spoken[-3:] for clause in _clauses(sentence))
    found = []
    for position, (index, sentence) in enumerate(last):
        clauses = [part for part in (_POLITE_IF.sub("", clause).strip() for clause in _clauses(sentence))
                   if part.strip(" .!?…")]
        for number, clause in enumerate(clauses):
            hit = _exit_in(clause)
            if not hit:
                continue
            to, start = hit
            ending = number == len(clauses) - 1
            if ending and sentence.rstrip().endswith("?"):
                break   # "I'm heading out?"
            exit_words = clause[start:]
            earlier = " ".join(clauses[:number])
            later = clauses[number + 1:]
            # "If you're not ready, I'm leaving", "I'm leaving, unless...";
            # not "I'm heading out, and if you're staying tonight, ..."
            if _CONDITION.search(clause) or _CONDITION.search(earlier) \
                    or _condition_after(later) \
                    or any(re.match(r"\s*(?:unless|otherwise|or\s+else)\b", part, re.IGNORECASE) for part in later):
                break
            so = re.match(r"\s*(?:so|anyway|anyways|which\s+is\s+why|that's\s+why)\b", clause, re.IGNORECASE)
            if _LATER.search(exit_words) or (earlier and not so and _LATER.search(earlier)):
                break
            if _WITH_SOMEONE.search(exit_words):
                break
            after = [*later, *(s for _, s in last[position + 1:])]
            if any(_TAKEN_BACK.search(part.strip()) for part in after):
                break
            if to == "farewell":
                if not farewell and not re.search(r"for\s+(?:the\s+)?night|of\s+here", exit_words, re.IGNORECASE):
                    break
                to = None
            found.append({"quote": sentence, "to": to, "segment": index})
            break
    if not found:
        return None
    exit_ = next((item for item in found if item["to"]), found[0])
    first = (speaker or "").split()[0] if speaker else ""
    for segment in list(segments)[exit_["segment"] + 1:]:
        if segment.get("type") != "narration":
            continue
        for sentence in re.split(r"(?<=[.!?…])\s+", segment.get("text") or ""):
            about = _SUBJECT_FIRST.match(sentence) or (first and re.match(
                rf"^(?:(?:but|then|yet|still|and)\s+)?{re.escape(first)}\b", sentence, re.IGNORECASE))
            if not about:
                continue
            # Their own clauses: the first, and "but doesn't move"; not
            # "who stays on the couch" (someone else).
            parts = re.split(r"\s*[,;—–]\s*", sentence.strip().rstrip(".!?…"))
            own = [parts[0]] + [part for part in parts[1:] if _OWN_CLAUSE.match(part)]
            if any(_STAYS.search(part) for part in own):
                return None
    return exit_
