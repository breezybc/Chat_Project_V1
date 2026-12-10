"""Who sits where in a car, and who can reach whom (Eric, Dec 10).

A car is a place whose building is a car: the places file's kind "car"
(Bonnie's Mustang), or a name with a car word in it ("Eric's Car", "the
Uber"). Its seats are in rows: the places file's "seats" ({"front":
["driver", "passenger"], "back": ["back left", "back right"]}), or
DEFAULT_SEATS. Each person in a car has a "seat" in the scene state
(scene_manager.py), set by Python from the words: "*Eric takes the wheel*",
"*Bonnie slides into the back*", "calls shotgun", "behind the driver",
"next to Maddie". "*Bonnie decides where to sit*" invites her to choose
(choice_invite.py): she picks from the free seats, and her own words seat her.

Physical contact (a touch, a nudge, a kiss, a hand held, leaning on someone)
only happens between people in the same row: a character's reply that has
someone touch a person in another row is caught (find_reach), regenerated
once and then cut, like the other checks in conversation._check_reply.
Words, looks and the rear-view mirror cross rows.
"""

import re

from presence import place_parts

DEFAULT_SEATS = {"front": ["driver", "passenger"], "back": ["back left", "back middle", "back right"]}
CAR_KINDS = {"car", "truck", "suv", "van", "taxi"}
_CAR_WORDS = re.compile(r"\b(?:car|truck|suv|jeep|van|mustang|uber|lyft|cab|taxi|sedan|coupe|pickup|minivan)\b",
                        re.IGNORECASE)

# Where the words put someone, in order of how specific they are. Each is
# (pattern, a seat or a row). The seat words need a verb of sitting or
# getting in somewhere in the sentence (_SITS), except driving.
_DRIVES = re.compile(
    r"\b(?:behind|takes?|took|taking|grabs?|grabbed)\s+the\s+wheel\b|\bdriver'?s\s+seat\b"
    r"|\b(?:drives|drove|driving|is\s+driving)\b(?!\s+(?:past|by|off\s+without))"
    r"|\bstarts?\s+the\s+(?:car|engine|ignition)\b|\bturns?\s+the\s+key\b|\bputs?\s+the\s+car\s+in\s+(?:gear|drive)\b",
    re.IGNORECASE)
_SEATS = [
    (re.compile(r"\bbehind\s+the\s+driver(?:'s\s+seat)?\b", re.IGNORECASE), "back left"),
    (re.compile(r"\bbehind\s+the\s+passenger(?:'s)?(?:\s+seat)?\b|\bbehind\s+shotgun\b", re.IGNORECASE), "back right"),
    (re.compile(r"\b(?:middle|center)\s+(?:seat|of\s+the\s+back(?:\s*seat)?)\b|\bin\s+the\s+middle\s+(?:of\s+the\s+back|seat)\b",
                re.IGNORECASE), "back middle"),
    (re.compile(r"\bshotgun\b|\b(?:front\s+)?passenger(?:'s)?\s+seat\b|\bfront\s+seat\b|\bin\s+(?:the\s+)?front\b"
                r"|\bup\s+front\b|\briding\s+shotgun\b", re.IGNORECASE), "front"),
    (re.compile(r"\bback\s*seat\b|\bin\s+the\s+back\b|\binto\s+the\s+back\b|\bthe\s+rear\s+seat\b|\bback\s+row\b",
                re.IGNORECASE), "back"),
]
_NEXT_TO = re.compile(r"\b(?:next\s+to|beside|alongside)\s+(\w+)", re.IGNORECASE)
_SITS = re.compile(
    r"\b(?:sits?|sat|sitting|slides?|slid|sliding|climbs?|climbed|climbing|gets?|got|getting|hops?|hopped|"
    r"drops?|dropped|settles?|settled|takes?|took|taking|piles?|piled|squeezes?|squeezed|crawls?|crawled|"
    r"claims?|claimed|calls?|called|lounges?|sprawls?|sprawled|buckles?|buckled|ducks?|ducked|folds?|folded|"
    r"stays?|stayed|moves?|moved|switches|switched|swaps?|swapped|throws?\s+(?:herself|himself)|collapses?|"
    r"rides?|riding|perches?|perched|is|was|'s)\b",
    re.IGNORECASE)
_SAID_SHOTGUN = re.compile(r"\bdibs\s+on\s+shotgun\b|(?:^|[\"“\s])shotgun\s*[!,.]|\bcalling\s+shotgun\b"
                           r"|\bi(?:'ll|'m|\s+will|\s+am)?\s+(?:take|taking|get|getting|call|calling|ride|riding)\s+"
                           r"(?:the\s+)?(?:shotgun|front|passenger\s+seat)\b", re.IGNORECASE)
_SAID_BACK = re.compile(r"\bi(?:'ll|'m|\s+will|\s+am)?\s+(?:take|taking|sit|sitting|ride|riding|get|getting)\s+"
                        r"(?:in\s+)?(?:the\s+)?back(?:\s*seat)?\b", re.IGNORECASE)

# Touching someone: the verb, then the person within a few words.
_CONTACT = re.compile(
    r"\b(?:touch(?:es|ed|ing)?|kiss(?:es|ed|ing)?|hug(?:s|ged|ging)?|nudg(?:e|es|ed|ing)|elbows?|elbowed|"
    r"pok(?:e|es|ed|ing)|taps?|tapped|tapping|pats?|patted|squeez(?:e|es|ed|ing)|grab(?:s|bed|bing)?|"
    r"grips?|gripped|brush(?:es|ed|ing)?|strok(?:e|es|ed|ing)|caress(?:es|ed|ing)?|punch(?:es|ed|ing)?|"
    r"shov(?:e|es|ed|ing)|pinch(?:es|ed|ing)?|tickl(?:e|es|ed|ing)|smack(?:s|ed|ing)?|slap(?:s|ped|ping)?|"
    r"ruffl(?:e|es|ed|ing)|high-fives?|fist-bumps?|holds?|held|holding|takes?|took|laces?|laced|"
    r"leans?\s+(?:on|against|into)|leaned\s+(?:on|against|into)|rests?\s+(?:her|his|their)\s+head\s+on|"
    r"wraps?\s+(?:her|his|their)\s+arms?\s+around|wrapped\s+(?:her|his|their)\s+arms?\s+around|"
    r"reach(?:es|ed)?\s+back\s+(?:to|and)\s+\w+|kicks?|kicked)\b",
    re.IGNORECASE)
_NOT_DONE = re.compile(r"(?:\bnot|n't|\bnever|\bwithout|\bavoid\w*|\bno\s+longer|\bbarely)\s+(?:[\w']+\s+){0,2}$",
                       re.IGNORECASE)
_HANDS = re.compile(r"\b(?:holds?|held|holding|takes?|took|laces?|laced)\b", re.IGNORECASE)
_HAND_WORDS = re.compile(r"\b(?:hands?|fingers|wrist|arm)\b", re.IGNORECASE)


def layout(label, places=None):
    """{row: [seats]} when `label` is in a car, else None."""
    parts = place_parts(label)
    if not parts:
        return None
    building = str(label).split("/")[0].strip()
    entry = places.entry(building) if places else None
    if entry:
        if str(entry.get("kind") or "").casefold() in CAR_KINDS:
            return {row: list(seats) for row, seats in (entry.get("seats") or DEFAULT_SEATS).items()}
        return None
    return {row: list(seats) for row, seats in DEFAULT_SEATS.items()} if _CAR_WORDS.search(building) else None


def row_of(seat, rows):
    """The row `seat` is in, or None."""
    return next((row for row, seats in (rows or {}).items() if seat in seats), None)


def wanted_in(sentence):
    """[(start, seat or row)]: where `sentence` (narration) puts someone, in
    order: "driver" for driving, a seat, a row ("front", "back"), or
    ("next to", name word)."""
    found = []
    for match in _DRIVES.finditer(sentence):
        found.append((match.start(), "driver"))
    if _SITS.search(sentence):
        taken = []
        for pattern, seat in _SEATS:
            for match in pattern.finditer(sentence):
                if any(start <= match.start() < end for start, end in taken):
                    continue    # "behind the passenger seat" isn't the passenger seat too
                taken.append((match.start(), match.end()))
                found.append((match.start(), seat))
        for match in _NEXT_TO.finditer(sentence):
            found.append((match.start(), ("next to", match.group(1))))
    return sorted(found, key=lambda item: item[0])


def said_seat(text):
    """A seat or row the speaker claims out loud ("Shotgun!", "I'll take the
    back"), or None."""
    if _SAID_SHOTGUN.search(text):
        return "front"
    if _SAID_BACK.search(text):
        return "back"
    return None


def free_seat(wanted, rows, taken):
    """The seat `wanted` (a seat, a row, "front" meaning the passenger side)
    gives, if one is free, else None. `taken` is the seats in use."""
    if wanted in ("front", "back"):
        seats = [seat for seat in rows.get(wanted, []) if seat != "driver"]
        # Outer seats first: nobody takes the middle when a window is free.
        seats.sort(key=lambda seat: "middle" in seat)
        return next((seat for seat in seats if seat not in taken), None)
    if row_of(wanted, rows) and wanted not in taken:
        return wanted
    return None


def seating_note(people, here, rows, user_name):
    """The IN THE CAR lines for a turn prompt: who sits in which row and
    seat, the free seats, and the rule about touching. `people` is {name:
    seat or None} for everyone in this car."""
    lines = []
    taken = {seat: name for name, seat in people.items() if seat}
    for row, seats in rows.items():
        cells = []
        for seat in seats:
            who = taken.get(seat)
            label = "driver's seat" if seat == "driver" else f"{seat} seat" if "seat" not in seat else seat
            cells.append(f"{label}: {who + (' (the user character)' if who == user_name else '') if who else 'empty'}")
        lines.append(f"- {row} row: " + "; ".join(cells))
    unseated = [name for name, seat in people.items() if not seat]
    if unseated:
        lines.append(f"- No seat yet: {', '.join(unseated)} (their own words decide where they sit).")
    return (f"IN THE CAR ({here}):\n" + "\n".join(lines) + "\n"
            "Only people in the same row can touch each other (a hand, a nudge, a kiss, leaning on someone). "
            "Across rows it's words, looks and the rear-view mirror. Nobody changes seats unless the "
            "narration shows them moving.")


def _labels(names):
    found = []
    for name, aliases in names.items():
        for label in {name, name.split()[0], *(aliases or [])}:
            if label:
                found.append((label, name))
    return sorted(found, key=lambda pair: -len(pair[0]))


def _named(text, names):
    """[(start, name)] for each name in `text`."""
    found = []
    for label, name in _labels(names):
        for match in re.finditer(rf"\b{re.escape(label)}(?:'s)?\b", text):
            if not any(start <= match.start() < start + 1 for start, _ in found):
                found.append((match.start(), name))
    return sorted(found)


def find_reach(segments, speaker, rows_of, names):
    """[(sentence, actor, target)]: narration in a reply where someone
    touches a person in another row of the car. `rows_of` is {name: row}
    for the people in the speaker's car with a seat; `names` {name:
    aliases} for everyone who can be named. The actor is the person named
    before the verb, else the speaker; the target a person named within a
    few words after it."""
    from text_utils import split_sentences

    found = []
    for segment in segments:
        if segment.get("type") != "narration":
            continue
        for sentence in split_sentences(str(segment.get("text") or "")):
            for match in _CONTACT.finditer(sentence):
                if _HANDS.fullmatch(match.group(0)) and not _HAND_WORDS.search(sentence[match.end():match.end() + 40]):
                    continue    # "takes a sip", "holds her phone"
                if _NOT_DONE.search(sentence[:match.start()]):
                    continue    # "so she isn't touching Bonnie" (live, dec10m)
                before = _named(sentence[:match.start()], names)
                actor = before[-1][1] if before else speaker
                after = [name for start, name in _named(sentence[match.end():match.end() + 60], names)
                         if name != actor]
                if not after:
                    continue
                target = after[0]
                if actor in rows_of and target in rows_of and rows_of[actor] != rows_of[target]:
                    found.append((sentence, actor, target))
                    break
    return found
