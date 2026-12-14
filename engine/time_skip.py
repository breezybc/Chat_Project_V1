"""Time skips (ROADMAP task 15): where everyone is after a skip in the user's
narration, and who is up to something (Eric, Dec 7 and Dec 8).

Eric, Dec 7: place people plausibly, don't unplace them. Eric, Dec 8:
initiative runs at a time skip too: at night, someone with something relevant
to do might not go straight to sleep. Eric, Dec 8, 3:27 PM: not on every
skip. Only a night skip offers it, and only to someone away from the user
with a relevant activity (out partying, a plan for tonight) or a serious
concern (see "Initiative at a skip" below).

Detection (detect, no model call). Only the user's own narration starts a
skip: a scene header ("*Next morning, the film room.*", "*Saturday, the home
opener.*"), or an opening time phrase ("*Later that night, ...*", "*Two days
later, ...*"). The decision check's days_passed (agency.py) can add days or
start a skip of its own; the larger count wins. The part of the day comes from
the same words: morning, afternoon, evening or night (None when they don't
say). A skip within the day ("that evening") starts a new scene for memory
without a new story day.

Placement (plan). Python first:
- What the user's message itself established wins: the user, and anyone it
  moves or names.
- Someone who was with the user stays with them, unless the user moved to a
  new place: then nobody follows unless the narration says so.
- Someone unplaced stays unplaced.
- Someone at a resting place (a home, a dorm, an apartment, a hotel room,
  someone's own room) stays there. At night, away from the user and with no
  reason to stay up, they go to sleep (unavailable until morning). A new
  day ends anyone's "unavailable" or "silent"; in the morning everyone wakes.
- People who were together may stay together: the call sees who was with
  whom, and someone it gives no usable answer takes a groupmate's "stayed"
  or "story" place. A home, a routine or a reason to act is each person's
  own: one person going home never sends the others to that home.
- Someone at an activity or transit place (a bar, the stadium, a car,
  "Outside") stays there within the same day; at night or on another day they
  are the model's to place.
The model call (ASK, one, only when someone needs it): those people, and at
a night skip anyone away from the user with a reason to stay up
(night_reasons). It gets the skip, each person's last place and company,
their routine (the card's "routine"), their reasons to stay up and recent
lines, and the known places. It answers, per person, a place, a basis
(stayed, home, routine, story, and at night initiative), what they are doing
and whether they are asleep.
Python checks every answer (_checked): a place on record or in the pack, the
person's own home, or a place their routine names; never a spot in a room;
never the user's new place (the user arrives alone); never words of a private
fact; "story" at most once; "initiative" only at a night skip, for someone
with a reason to stay up, or still out partying where they were (the call's
"doing", checked against night-out words). At night, anyone else who ends up
at a resting place is asleep.
Known places are the places on record now, the places anyone was at earlier
in the thread (conversation.py passes them) and the pack's places.
An answer that fails falls back: within the day they stay, otherwise they are
unplaced (not established until they arrive or are called). Never "everyone
went home".
A place Python or the model guessed is marked "inferred" in the scene state
(scene_manager.place): "probably" in /scene and the router's view, until a
message places the person.

Initiative at a skip (Eric, Dec 8, 3:27 PM: not on every time skip). Only a
night skip offers it, and only to someone away from the user with one of
these (night_reasons, from conversation._reasons_to_act and the scene):
- a plan for tonight: an aim or an open promise that says tonight, a party, a
  night out or drinks;
- a serious concern: an open feeling at strength 4 or 5 ("strongly",
  "deeply") that isn't a warm one (grateful, impressed and the like);
- out partying: at a bar, a pub, a club or a party when night falls (the
  place's name or places.json "kind"), or doing something a night out is.
A plain aim, an ordinary promise, a milder feeling or a card goal lets them
sleep. A morning, afternoon, evening or day-count skip places people with no
initiative and no Meanwhile. Someone who stays up for a reason gets a
Meanwhile cut-away after the user's batch (conversation._skip_meanwhile).
"""

import json
import re

import presence as stage
from scene_manager import COUNT_WORDS, _HEADER_SKIP, _TIME_SKIP, IN_ROOM_SPOTS, SceneManager
from secret_guard import guarded, mentions
from text_utils import time_skip_days

PARTS = ("morning", "afternoon", "evening", "night")
_PART_WORDS = {
    "morning": r"morning|dawn|sunrise|daybreak|breakfast",
    "afternoon": r"afternoon|noon|midday|lunch(?:time)?",
    "evening": r"evening|dusk|sunset|dinner|supper",
    "night": r"night|midnight|bedtime|small\s+hours",
}
_WEEKDAY = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
# A time phrase that opens the user's narration: "Later that night, ...".
_OPENING = re.compile(
    r"^(?:(?:the|on|by|at|early|late|later|that|this|next|following|same)\s+)*"
    r"(?:(?:next|following)\s+(?:morning|day|afternoon|evening|night|week|weekend|month)"
    r"|(?:that|this)\s+(?:afternoon|evening|night)"
    rf"|(?:{COUNT_WORDS}\s+)?(?:hours?|days?|weeks?|months?)\s+later"
    r"|later(?:\s+(?:that|this)\s+(?:day|morning|afternoon|evening|night))?"
    rf"|{_WEEKDAY}(?:\s+(?:morning|afternoon|evening|night))?"
    r"|tomorrow|the\s+day\s+after|overnight|hours\s+pass|time\s+passes)\b",
    re.IGNORECASE,
)
# Words in a place's label that make it somewhere people rest and sleep.
_RESTING = re.compile(r"\b(?:home|house|apartment|apt|flat|dorms?|bedroom|hotel|motel|suite|condo|"
                      r"residence|cabin|lodge|bunk(?:s|house)?)\b", re.IGNORECASE)
_OWNED = re.compile(r"\b[A-Z][\w-]*'s\s+(?:room|place|bed|bedroom)\b")
RESTING_KINDS = {"home", "house", "apartment", "flat", "dorm", "dormitory", "bedroom", "hotel", "hotel room",
                 "residence", "room"}
_BARE_HOME = re.compile(r"^(?:(?:at|back|in)\s+)*(?:(?:his|her|their|my|own)\s+)*"
                        r"(?:home|place|apartment|flat|dorm(?:\s+room)?|room|house)$", re.IGNORECASE)
_FILLER = {"the", "a", "an", "at", "in", "on", "back", "his", "her", "their", "own", "of", "to"}
BASES = ("stayed", "home", "routine", "story", "initiative")
# Initiative at a night skip (Eric, Dec 8, 3:27 PM): night_reasons.
PLANS = ("set on:", "promised:", "waiting on a promise:")     # aims and open promises
_TONIGHT = re.compile(r"\b(?:tonight|to-night|this\s+evening|later\s+that\s+night|part(?:y|ies)|"
                      r"night\s+out|drinks|clubbing|after-?party)\b", re.IGNORECASE)
# What someone out at night is doing, and the places people go out to.
_NIGHT_OUT = re.compile(r"\b(?:part(?:y|ies|ying|ied)|drinks?|drinking|beers?|shots|dancing|clubbing|"
                        r"celebrat\w*|karaoke|bar-?hopping|night\s+out)\b", re.IGNORECASE)
_NIGHTLIFE = re.compile(r"\b(?:bar|pub|club|nightclub|lounge|tavern|saloon|disco|karaoke|party|frat)\b",
                        re.IGNORECASE)
NIGHTLIFE_KINDS = {"bar", "pub", "club", "nightclub", "lounge", "tavern", "party", "frat house", "fraternity"}
SERIOUS = (", strongly", ", deeply")    # a feeling at strength 4 or 5 (feelings.STRENGTH_WORDS)
# Feelings that are no worry, however strong.
_WARM = {"grateful", "thankful", "closer", "bonded", "impressed", "proud", "fond", "happy", "glad", "relieved"}
RECENT_LINES = 2
TEXT_LIMIT = 120
KNOWN_SHOWN = 30          # known places in the prompt: on record now, then the most recent, then the pack's

SYSTEM = """You place the people of a story after a time skip. You do not write story.

Decide where each person under PEOPLE TO PLACE most plausibly is now, from what the story
shows, their routine and the time of day.
- People listed together were together before the skip. Keep them together if they
  plausibly still are (a couple at home, friends still at the party); otherwise each goes
  their own way.
- Don't send everyone home by default. Someone can still be where they were, be at home,
  be somewhere from their routine, or (at most one person) be somewhere the story moves on to.
{initiative}
- Never put anyone at {user}'s new place: {user} arrives there alone.
- "location": a place under KNOWN PLACES, a place their routine names, or "home".
- "basis": {bases}.
- "doing": what they are doing there, a few words ("asleep", "sketching in the studio").
- "asleep": true only if they are asleep now.
- "reason": one short sentence.

Return JSON only:
{{"people": [{{"name": "Maddie", "location": "Richter Library", "basis": "routine", "doing": "studying before the away trip", "asleep": false, "reason": "She studies there before away trips."}}]}}"""
NIGHT_RULE = ("- It is night. People away from {user} wind down or go to sleep, unless they have REASONS\n"
              "  TO STAY UP (out partying, a plan for tonight, a serious worry) or are still out at a party,\n"
              "  a bar or a club: then they may be up to something that fits (\"basis\": \"initiative\").")
DAY_RULE = ("- Nobody acts on their own at this skip: place people by where they were, their home, "
            "their routine or the story.")
NIGHT_BASES = '"stayed", "home", "routine", "story" or "initiative" (staying up for a reason)'
DAY_BASES = '"stayed", "home", "routine" or "story"'


# /skip (Eric, Dec 8): shorthand for the header the command narrates.
_SKIP_SHORTHAND = (
    (r"(?:later\s+)?(?:to)?night|(?:later\s+)?(?:that|this)\s+night|late\s+night", "Later that night"),
    (r"(?:later\s+)?(?:(?:that|this)\s+)?evening", "That evening"),
    (r"(?:later\s+)?(?:(?:that|this)\s+)?afternoon", "Later that afternoon"),
    (r"(?:next|tomorrow)\s+morning|morning|tomorrow|overnight", "Next morning"),
    (r"(?:the\s+)?next\s+day", "The next day"),
    (r"(?:the\s+)?next\s+(afternoon|evening|night)|tomorrow\s+(afternoon|evening|night)", "The next {}"),
    (r"(?:a|one)\s+week|next\s+week", "A week later"),
)
_SKIP_COUNT = re.compile(rf"^({COUNT_WORDS})\s+(hours?|days?|weeks?|months?)(?:\s+later)?$", re.IGNORECASE)
_NUMBER_NAMES = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight",
                 9: "nine", 10: "ten"}
_PLACE_OPENER = re.compile(r"^(?:the|a|an|at|in|inside|outside|by|near|on|back)\b", re.IGNORECASE)


def header_for(argument):
    """The scene header /skip narrates for the user: "night" gives "Later
    that night", "next morning, the film room" gives "Next morning, the film
    room", "2 days at the Rat" gives "Two days later, at the Rat", "Saturday"
    stays. None when the result wouldn't read as a time skip (detect)."""
    text = " ".join(str(argument or "").split()).strip(" .*")
    if not text:
        return None
    when, place = text, ""
    if "," in text:
        when, place = (part.strip() for part in text.split(",", 1))
    else:
        match = re.match(r"^(.*?)\s+(at|in)\s+(.+)$", text, re.IGNORECASE)
        if match:
            when, place = match.group(1), f"{match.group(2).lower()} {match.group(3)}"
    header = None
    for pattern, phrase in _SKIP_SHORTHAND:
        match = re.fullmatch(pattern, when, re.IGNORECASE)
        if match:
            header = phrase.format(*(group for group in match.groups() if group))
            break
    if header is None:
        match = _SKIP_COUNT.match(when)
        if match:
            count, unit = match.group(1).lower(), match.group(2).lower().rstrip("s")
            if count.isdigit():
                count = _NUMBER_NAMES.get(int(count), count)
            header = f"{count} {unit}{'' if count in ('a', 'an', 'one', '1') else 's'} later"
    header = header or when
    header = header[0].upper() + header[1:]
    if place:
        proper = all(word[0].isupper() for word in place.split() if word.casefold() not in {"of", "the", "and", "&"})
        header += f", {place if proper or _PLACE_OPENER.match(place) else 'at ' + place}"
    if detect([{"type": "narration", "text": header + "."}]) is None:
        return None
    return header


def part_of_day(text):
    """"morning", "afternoon", "evening", "night" or None, from a time phrase."""
    for part in PARTS:
        if re.search(rf"\b(?:{_PART_WORDS[part]})\b", text or "", re.IGNORECASE):
            return part
    return None


def detect(segments):
    """The time skip the user's message narrates: {"days", "part", "phrase"},
    or None. Days come from the words ("next morning" is 1; "that night" 0;
    a weekday header at least 1); merge() adds the decision check's."""
    first = next((segment for segment in segments if segment.get("type") == "narration"), None)
    if first is None:
        return None
    text = " ".join(str(first.get("text") or "").split())
    sentence = re.split(r"(?<=[.!?])\s", text, maxsplit=1)[0]
    phrase, days = None, 0
    header = SceneManager._parse_header(sentence) if segments[0] is first else None
    if header is not None and (header[1] or _TIME_SKIP.search(sentence)):
        phrase = sentence.rstrip(".!?")
        if _HEADER_SKIP.match(sentence.strip()):
            days = 1            # "Saturday, the home opener": another day
    else:
        match = _OPENING.match(text)
        if match:
            phrase = match.group(0)
    if phrase is None:
        return None
    return {"days": max(days, time_skip_days(phrase)), "part": part_of_day(phrase), "phrase": phrase.strip(" ,")}


_TIME_WORDS = re.compile(
    r"\b(?:later|tomorrow|next|following|after|days?|weeks?|months?|years?|weekend|"
    r"mondays?|tuesdays?|wednesdays?|thursdays?|fridays?|saturdays?|sundays?)\b", re.IGNORECASE)


def merge(skip, days, text=None):
    """`skip` (detect's) with the decision check's `days` (the larger count
    wins), a skip of its own when only the days say so, or None. With the
    message's `text`, the days alone need a word of time passing in it
    (live, dec10i: "*Eric's apartment. … Malik isn't coming tonight.*",
    right after a /skip, came back as another day, and the skip's guesses
    put Bonnie and Maddie back home while Eric's words had them on his couch)."""
    days = max(0, int(days or 0))
    if skip is None:
        if text is not None and not _TIME_WORDS.search(text):
            return None
        return {"days": days, "part": None, "phrase": ""} if days else None
    return {**skip, "days": max(skip["days"], days)}


_SLEEPING_ROOM = re.compile(r"\b(?:bed\s*rooms?|spare|guest|bunk\w*|suite)\b", re.IGNORECASE)


def _guest(label, places, name):
    """Whether `name` is only a guest at `label`, somewhere people live
    (places.json: an owner or regulars) that isn't theirs, outside a room to
    sleep in. Live, dec8f: Bonnie and Maddie "stayed" in the Pike House
    backyard into the next morning, as if they lived there."""
    parts = stage.place_parts(label)
    building = places.entry(parts[0]) if parts else None
    if not building or not name:
        return False
    first = name.split()[0].casefold()
    residents = [building.get("owner") or "", *(building.get("regulars") or [])]
    if not any(resident.split() for resident in residents):
        return False        # a hotel, a dorm block: everyone there sleeps there
    if any(resident.split() and resident.split()[0].casefold() == first for resident in residents):
        return False
    room = places.entry(label) if len(parts) > 1 else None
    return not (room and (room.get("owner") or _SLEEPING_ROOM.search(parts[-1])))


def own_bed(label, places, name):
    """`name`'s own room in the building `label` is in, when they're a
    resident resting somewhere in it that isn't a room to sleep in, else
    None. Live, dec9e: Malik "stayed" in the Pike House backyard into the
    next morning; he keeps a room upstairs."""
    parts = stage.place_parts(label)
    if not places or not name or not parts:
        return None
    if len(parts) > 1:
        room = places.entry(label)
        if _SLEEPING_ROOM.search(parts[-1]) or (room and room.get("owner")):
            return None
    first = name.split()[0].casefold()
    owned = [room for room in places.rooms_of(parts[0])
             if [word.casefold() for word in str((places.entry(room) or {}).get("owner") or "").split()[:1]] == [first]]
    return owned[0] if len(owned) == 1 else None


def resting(label, places=None, name=None):
    """Whether people rest and sleep at `label`: a home, a dorm, a hotel
    room, someone's own room (places.json: an owner, or a "kind" such as
    home or dorm). With `name`, a guest at someone else's home rests only in
    a room to sleep in (_guest)."""
    if not label:
        return False
    if places and name and _guest(label, places, name):
        return False
    if places:
        parts = stage.place_parts(label)
        for candidate in (label, parts[0] if parts else None):
            entry = places.entry(candidate) if candidate else None
            if entry and (entry.get("owner") or str(entry.get("kind") or "").casefold() in RESTING_KINDS):
                return True
    return bool(_RESTING.search(label) or _OWNED.search(label))


def nightlife(label, places=None):
    """Whether `label` is somewhere people go out at night: a bar, a pub,
    a club or a party (its name, or places.json's "kind")."""
    if not label:
        return False
    if places:
        parts = stage.place_parts(label)
        for candidate in (label, parts[0] if parts else None):
            entry = places.entry(candidate) if candidate else None
            if entry and str(entry.get("kind") or "").casefold() in NIGHTLIFE_KINDS:
                return True
    return bool(_NIGHTLIFE.search(label))


def serious(line):
    """Whether a reason to act is a serious concern: an open feeling at
    strength 4 or 5 ("feels hurt by Maddie, strongly: ...") that isn't a
    warm one."""
    if not line.startswith("feels "):
        return False
    head = line.split(":", 1)[0]
    words = head.split()
    return head.endswith(SERIOUS) and len(words) > 1 and words[1].casefold() not in _WARM


def night_reasons(reasons, place=None, doing="", places=None):
    """What may keep someone up at a night skip (Eric, Dec 8, 3:27 PM), in
    this order: a plan for tonight (an aim or open promise about tonight, a
    party, a night out), a serious concern (serious()), and being out
    partying at `place` (nightlife(), or `doing` is a night out). [] for
    anyone else: they go to sleep. `reasons` are conversation's reasons to
    act; a plain aim, an ordinary promise, a milder feeling or a card goal
    is none of these."""
    reasons = list(reasons or ())
    found = [line for line in reasons if line.startswith(PLANS) and _TONIGHT.search(line)]
    found += [line for line in reasons if serious(line)]
    doing = "" if doing == "asleep" else _clean(doing, 60)
    if place and (nightlife(place, places) or (doing and _NIGHT_OUT.search(doing))):
        found.append(f"out tonight: {doing + ' ' if doing else ''}at {place}")
    return found


def _clean(text, limit=TEXT_LIMIT):
    text = " ".join(str(text or "").split()).strip(" .\"'")
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0]


def _spot(label):
    """Whether a label ends in a spot inside a room ("Cafe / counter")."""
    return (stage.place_parts(label) or [""])[-1].removeprefix("the ") in IN_ROOM_SPOTS


class _Plan:
    """One time skip's placements (plan() builds and returns it as a dict)."""

    def __init__(self, skip, manager, before, moved, reasons, person, private, known=(), initiative=True):
        self.skip = skip
        self.manager = manager
        self.before = before["characters"]
        self.now = manager.state["characters"]
        self.user = manager.user_character_name
        self.moved = set(moved)
        self.person = person or (lambda name: {})
        self.private = guarded(private or ())
        self.same = manager.same_place
        user_before, self.user_now = self.before[self.user].get("location"), self.now[self.user].get("location")
        self.user_before = user_before
        self.user_moved = bool(self.user_now) and not (user_before and self.same(user_before, self.user_now))
        self.night = skip.get("part") == "night"
        self.new_day = skip.get("days", 0) >= 1
        # Only a night skip offers initiative, to someone with a reason to stay
        # up (Eric, Dec 8, 3:27 PM): {name: [reasons]}, nobody otherwise.
        self.initiative = bool(initiative) and self.night
        self.reasons = {}
        for name in manager.character_names if self.initiative else ():
            found = night_reasons((reasons or {}).get(name), self.before.get(name, {}).get("location"),
                                  (self.person(name) or {}).get("doing", ""), manager.places)
            if found:
                self.reasons[name] = found
        self.placements, self.dropped = {}, []
        pack = [label for label in manager.places.labels() if " / " not in label] if manager.places else []
        earlier = [label for label in reversed(list(known)) if label]     # the most recent first
        self.known = list(dict.fromkeys([*manager.recorded_locations(), *earlier, *pack]))

    # ----- Python's rules ----------------------------------------------------------

    def _with_user(self, location):
        return bool(location and self.user_before and self.same(location, self.user_before))

    def groups(self):
        """The AI characters to place, in groups of people who were together
        (same place before the skip): [[names]]."""
        groups = []
        for name in self.manager.character_names:
            if name in self.moved:
                continue
            location = self.before[name].get("location")
            for group in groups:
                other = self.before[group[0]].get("location")
                if location and other and self.same(location, other):
                    group.append(name)
                    break
            else:
                groups.append([name])
        return groups

    def settle(self, name):
        """Python's answer for one person, or None when the model should be
        asked: {"location", "basis", "doing", "asleep", "inferred"}."""
        location = self.before[name].get("location")
        away = not (self._with_user(location) and not self.user_moved)
        candidate = away and bool(self.reasons.get(name))     # only at a night skip
        if location is None:
            return {"location": None, "basis": "unplaced", "doing": "", "asleep": False, "inferred": False}
        if not away:
            return {"location": location, "basis": "with the user", "doing": "", "asleep": False, "inferred": False}
        if candidate:
            return None
        if resting(location, self.manager.places, name):
            location = self._to_bed(location, name)
            return {"location": location, "basis": "stayed", "doing": "asleep" if self.night else "",
                    "asleep": self.night, "inferred": False}
        if not self.new_day and not self.night:
            return {"location": location, "basis": "stayed", "doing": "", "asleep": False, "inferred": True}
        return None

    def _to_bed(self, location, name):
        """Overnight or into another day, a resident resting at home in a
        room nobody sleeps in (the backyard) is in their own room there."""
        if not (self.night or self.new_day):
            return location
        return own_bed(location, self.manager.places, name) or location

    def fallback(self, name):
        """When the model gave nothing usable: someone at a resting place stays
        (asleep at night), anyone else stays within the day, else unplaced."""
        location = self.before[name].get("location")
        if resting(location, self.manager.places, name):
            location = self._to_bed(location, name)
            return {"location": location, "basis": "stayed", "doing": "asleep" if self.night else "",
                    "asleep": self.night, "inferred": False}
        if not self.new_day and not self.night:
            return {"location": location, "basis": "stayed", "doing": "", "asleep": False, "inferred": True}
        home = self.manager.places.home_of(name) if self.manager.places and self.new_day else None
        if home:
            # A day or more on, someone out somewhere has been home since.
            return {"location": home, "basis": "home", "doing": "", "asleep": False, "inferred": True}
        return {"location": None, "basis": "unplaced", "doing": "", "asleep": False, "inferred": False}

    # ----- the model's answers ---------------------------------------------------------

    def prompt(self, names, groups):
        skip = self.skip
        when = (f"{skip['days']} day{'s' if skip['days'] != 1 else ''} later" if skip["days"]
                else "the same day")
        part = f"; it is now {skip['part']}" if skip.get("part") else ""
        phrase = f'"{skip["phrase"]}" ' if skip.get("phrase") else ""
        user_line = (f"{self.user} IS NOW AT: {self.user_now} (just arrived there)" if self.user_moved
                     else f"{self.user} IS AT: {self.user_now or 'not established'}")
        known = self.known[:KNOWN_SHOWN]
        lines = []
        for group in groups:
            for name in [member for member in group if member in names]:
                company = [other for other in group if other != name]
                info = self.person(name) or {}
                parts = [f"- {name}" + (f" (with {', '.join(company)})" if company else "")
                         + f": was at {self.before[name].get('location')}."]
                if info.get("routine"):
                    parts.append(f"Routine: {info['routine']}")
                if self.reasons.get(name):
                    parts.append("REASONS TO STAY UP: " + "; ".join(self.reasons[name]))
                if info.get("lines"):
                    parts.append("Recent lines: " + " | ".join(f'"{line}"' for line in info["lines"]))
                lines.append(" ".join(parts))
        sections = [f"TIME SKIP: {phrase}({when}{part})", user_line,
                    "KNOWN PLACES: " + (", ".join(known) or "(none yet)"),
                    "PEOPLE TO PLACE:\n" + "\n".join(lines)]
        system = SYSTEM.format(
            user=self.user, initiative=NIGHT_RULE.format(user=self.user) if self.initiative else DAY_RULE,
            bases=NIGHT_BASES if self.initiative else DAY_BASES)
        return system, "\n\n".join(sections)

    def _home(self, name, text):
        """`text` as `name`'s own home ("home" is "Bonnie's place"), or None."""
        first = name.split()[0]
        if _BARE_HOME.match(text):
            # Their home in the places file, if it has one ("Malik's Apartment").
            return (self.manager.places.home_of(name) if self.manager.places else None) or f"{first}'s place"
        if re.match(rf"^(?:{re.escape(name)}|{re.escape(first)})'s\s+\w+", text, re.IGNORECASE) \
                and resting(text, self.manager.places):
            return text[0].upper() + text[1:]
        if self.manager.places:
            entry = self.manager.places.entry(text) or self.manager.places.entry(
                self.manager.places.canonical(text, subject=name) or "")
            if entry and entry.get("owner") == name:
                return entry["label"]
        return None

    def _routine_place(self, name, text):
        """Whether `text` is a place `name`'s routine names (compared on the
        words' first five letters, so "football facility" is in "film study
        at the football facilities")."""
        def stems(words):
            return {word[:5] for word in re.findall(r"[a-z0-9]+", words.casefold())
                    if word not in _FILLER and len(word) >= 3}
        routine = stems(str((self.person(name) or {}).get("routine") or ""))
        wanted = stems(text)
        return bool(routine and wanted and wanted <= routine)

    def _known_place(self, text):
        """The known place (on record, seen earlier in the thread or in the
        pack) `text` means, or None."""
        folded = " ".join(text.casefold().removeprefix("the ").split())
        for label in self.known:
            if " ".join(label.casefold().removeprefix("the ").split()) == folded:
                return label
        return next((label for label in self.known if self.same(text, label)), None)

    def checked(self, name, item, story_used):
        """One answer, checked; (placement, why it was refused)."""
        text = _clean(item.get("location"), 60)
        if not text:
            return None, "no place"
        if _spot(text):
            return None, f"{text} is a spot in a room"
        location = self._home(name, text)
        if location is None:
            location = self.manager.match_location(text) or self._known_place(text)
        if location is None and self.manager.places:
            location = self.manager.places.canonical(text, subject=name)
        if location is None and self._routine_place(name, text):
            location = self.manager.resolve_location(text)
        last = self.before[name].get("location")
        if location is None and last and self.same(text, last):
            location = last
        if location is None:
            return None, f"{text} isn't a known place, their home or in their routine"
        if _spot(location):
            return None, f"{location} is a spot in a room"
        if self.user_now and self.user_moved and self.same(location, self.user_now):
            return None, f"{location} is where {self.user} just arrived"
        doing = _clean(item.get("doing"), 80)
        for fact in self.private:
            if mentions(f"{location} {doing}", fact["keys"]):
                return None, "it gives away a private fact"
        basis = str(item.get("basis") or "").strip().lower()
        basis = basis if basis in BASES else "routine"
        if basis == "stayed" and self.new_day and last and self.same(location, last) \
                and not resting(location, self.manager.places, name):
            # Live, dec8e: "2 days later", Malik "probably The Rat (stayed;
            # finishing his drink)". Nobody stays at a bar into another day.
            return None, f"nobody stays at {location} into another day"
        acting_on = self._acting_on(name, location, doing) if basis == "initiative" else ""
        if basis == "initiative" and not acting_on:
            basis = "routine"
        if basis == "story":
            if story_used:
                return None, "only one person a skip may move the story on"
        # At night, anyone not up to something is asleep at a resting place.
        asleep = self.night and basis != "initiative" and (
            item.get("asleep") is True or resting(location, self.manager.places, name))
        return {"location": location, "basis": basis, "doing": "asleep" if asleep and not doing else doing,
                "asleep": asleep, "inferred": True, "reason": _clean(item.get("reason")),
                "acting_on": acting_on}, None

    def _acting_on(self, name, location, doing):
        """The reason `name` stays up on at a night skip, or "" (no
        initiative): their first reason to stay up, or the call's reading
        that they are still out partying where they were."""
        if not self.initiative:
            return ""
        last = self.before[name].get("location")
        stayed_out = bool(last and self.same(location, last))
        # Being out partying is a reason only while they're still out (live,
        # dec8f: Bonnie, placed at home "sketching", acted on "out tonight:
        # at The Rat").
        usable = [reason for reason in self.reasons.get(name, ())
                  if stayed_out or not reason.startswith("out tonight:")]
        if usable:
            return usable[0]
        if last and self.same(location, last) and doing and _NIGHT_OUT.search(doing):
            return f"out tonight: {doing} at {location}"
        return ""

    def apply_answers(self, raw, names, groups):
        try:
            data = json.loads(raw) if isinstance(raw, str) else raw
        except (json.JSONDecodeError, TypeError):
            data = {}
        items = data.get("people") if isinstance(data, dict) else None
        found = {}
        lookup = {name.casefold(): name for name in names}
        lookup.update({name.split()[0].casefold(): name for name in names})
        story_used = False
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict):
                continue
            name = lookup.get(str(item.get("name") or "").strip().casefold())
            if name is None or name in found:
                continue
            placement, why = self.checked(name, item, story_used)
            if placement is None:
                self.dropped.append((name, why))
                continue
            story_used = story_used or placement["basis"] == "story"
            found[name] = placement
        # Each person's own answer counts. Someone without a usable one stays
        # with their group when a groupmate "stayed" or went where the story
        # moves on; a home, a routine or a reason to act is each person's own.
        for group in groups:
            members = [name for name in group if name in names]
            shared = next((found[name] for name in members
                           if name in found and found[name]["basis"] in ("stayed", "story")), None)
            for name in members:
                if name in found:
                    self.placements[name] = found[name]
                elif shared is not None:
                    self.placements[name] = dict(shared, doing="", reason="", acting_on="")
        return found


def plan(skip, manager, before, moved=(), reasons=None, ask=None, person=None, private=(), known=(),
         initiative=True):
    """Where everyone is after `skip` (detect/merge's), as a report:
    {"placements": {name: {"location", "basis", "doing", "asleep",
    "inferred", "reason", "acting_on"}}, "asked": [names], "dropped":
    [(name, why)], "prompt": (system, prompt) or None}. "acting_on" is the
    reason someone stays up on (basis "initiative"), else "".

    `manager` is the SceneManager after the user's message; `before` the
    scene state before it; `moved` the AI characters the message itself
    moved or named (left as it put them); `reasons` {name: [reasons to
    act]} (conversation._reasons_to_act; night_reasons keeps the ones that
    keep someone up at a night skip); `ask(system, prompt)` the model call,
    or None for Python only; `person(name)` {"routine", "lines", "doing"}
    for the prompt; `private` the story's fixed facts; `known` the places
    anyone was at earlier in the thread; `initiative` False: nobody stays
    up (initiative is off)."""
    state = _Plan(skip, manager, before, moved, reasons, person, private, known, initiative)
    groups = state.groups()
    needed = []
    for group in groups:
        for name in group:
            answer = state.settle(name)
            if answer is None:
                needed.append(name)
            else:
                state.placements[name] = {**answer, "reason": "", "acting_on": ""}
    prompt = None
    if needed and ask is not None:
        prompt = state.prompt(needed, groups)
        try:
            raw = ask(*prompt)
        except KeyboardInterrupt:
            raise
        except Exception as error:   # placing people carries on without it
            state.dropped.append(("", f"the time-skip call failed ({error})"))
            raw = "{}"
        state.apply_answers(raw, needed, groups)
    for name in needed:
        if name not in state.placements:
            state.placements[name] = {**state.fallback(name), "reason": "", "acting_on": ""}
    return {"placements": state.placements, "asked": needed if ask is not None else [],
            "dropped": state.dropped, "prompt": prompt}
