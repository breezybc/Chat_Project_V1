"""Character state (Phase 4.4, ROADMAP task 10): mood, aim, and how each AI
character is changing in this playthrough.

The card says who a character is (and character_arcs.py how they have grown
in this playthrough); this says how they are right now. It is one plain dict
saved with every message (the `character_state` column, schema 8), like the
relationship state, so /undo, /retry and /fork restore it exactly.

Mood. How a character feels right now and why ("stung, because Maddie mocked
her first touch in front of the team"), 1 to 3 strong. Python sets it after
each batch, from what the batch's checked relationship events did to them
(relationships.py: the target of "mocked" is stung, the loser of a fair
contest frustrated, the winner triumphant) and from reactions the narration
shows ("Bonnie slams her locker shut"). So it costs no model call of its own.
A new mood replaces the old one when it is at least as strong; the same mood
again refreshes it. A mood fades a step every MOOD_FADE messages and a step
when the character moves to another place, and a new story day clears it.
It shows in the character's own prompt only, as something to act from,
never to name.

Aim. What the character is set on doing next: a plan they announced, a goal
they are chasing. Read once per scene by the scene review (one JSON call at a
scene's end, review_prompt), checked in Python (the quote must be words the
character said, or narration about them), dropped when the review says it's
done or after AIM_DAYS story days. An aim shows in the character's prompt and
leads their reasons to act (conversation._reasons_to_act: aim, promises,
memories, goals). Initiative comes from the router: on /continue, when
nobody has something to say, its reading may name one character with a
reason, who takes the lead, or, away from the user, gets a "Meanwhile..."
cut-away (at most MEANWHILE_PER_DAY a story day and MEANWHILE_GAP user turns
apart). Eric, Dec 8: the cut-away is shown in full.

The change ledger (RELATIONSHIPS_AND_MEMORY.md section 4). Development backed by
evidence, kept apart from plot memory:
1. noticed: the scene review reports a character starting on one of their
   card's "arc.can_change" lines, or another lasting change, with the words
   that show it; or one of their views of someone (trust, warmth, respect)
   moves by TREND_SHIFT or more within one scene (relationships.py; its
   events are already checked).
2. confirmed: the same development in CONFIRM_SCENES different scenes. It
   then shows in the character's prompt as changing lately, not settled, so
   they start acting on it before the card catches up.
3. proposed: at a milestone (a time skip, a chapter's end), or once
   PROPOSE_AT confirmed entries wait, the engine runs /evolve's proposal step
   with the confirmed entries as its evidence. A proposal that contradicts
   the card's "arc.wont_change" is dropped (the model reads, Python drops).
4. folded or rejected: /evolve reviews the waiting proposals. Accepted ones
   become the playthrough's development (character_arcs.py), and their
   entries are folded: they stop showing as changing lately. Rejected ones
   aren't proposed again unless new evidence arrives.
"""

import copy
import json
import re

import conditions as condition_rules
import evidence
from text_utils import key_words, render_messages

STATE_VERSION = 1

MOOD_FADE = 10            # messages after which a mood loses a step
MOOD_MAX = 3
AIM_DAYS = 4              # story days an aim lasts without being renewed
AIM_LIMIT = 160
CONFIRM_SCENES = 2        # different scenes that confirm a development
PROPOSE_AT = 3            # confirmed entries that trigger proposals without a milestone
TREND_SHIFT = 10          # a view moving this much within one scene is noticed
TREND_DIMENSIONS = ("trust", "warmth", "respect")
LEDGER_KEPT = 30          # entries kept; folded and rejected ones are dropped first
EVIDENCE_KEPT = 3         # quotes kept per entry
SAME_CHANGE = 0.5         # key-word overlap that makes two "other" changes the same
REVIEW_EVERY = 20         # review a scene still going once it has this many new messages
REVIEW_SPAN = 30          # most messages one review reads
MEANWHILE_GAP = 3         # user turns between Meanwhile cut-aways (and only on /continue: the router)
MEANWHILE_PER_DAY = 2
INITIATIVE_GAP = 4        # user turns between one character's own initiatives in the user's scene
INITIATIVE_ANY_GAP = 2    # user turns between anyone's

LEVEL_WORDS = {1: "a little ", 2: "", 3: "very "}
POSITIVE = ("pleased", "grateful", "impressed", "fired up", "triumphant", "touched",
            "flustered", "softened", "amused", "elated")
NEGATIVE = ("frustrated", "rattled", "stung", "hurt", "angry", "embarrassed", "upset", "nervous")
MOODS = POSITIVE + NEGATIVE

# What a checked relationship event (relationships.py) does to the target's
# mood, and to the actor's, at the event's "matters" strength (1 or 2).
EVENT_MOODS = {
    "helped": ("grateful", None),
    "praised": ("pleased", None),
    "impressed": ("impressed", None),     # "rattled" when the target is the actor's rival
    "teamed_up": ("fired up", "fired up"),
    "beat_fairly": ("frustrated", "triumphant"),
    "opened_up": ("touched", None),
    "teased": ("amused", None),
    "flirted": ("flustered", None),
    "apologized": ("softened", None),
    "mocked": ("stung", None),
    "rejected": ("hurt", None),
    "betrayed": ("angry", None),
}
# The most a type can reach: teasing is how rivals get on, not a mood swing.
EVENT_CAP = {"teased": 1}
PAST = {
    "helped": "helped", "praised": "praised", "impressed": "impressed", "teamed_up": "teamed up with",
    "beat_fairly": "beat", "opened_up": "opened up to", "teased": "teased", "flirted": "flirted with",
    "apologized": "apologized to", "mocked": "mocked", "rejected": "turned down", "betrayed": "betrayed",
}

# Reactions the narration shows: (mood, pattern, level). A sentence counts
# for the character it names before the cue, or for the speaker of the
# message when it opens with a pronoun that fits them.
_POSSESSIVE = r"(?:her|his|their|my)"
CUES = (
    ("angry", re.compile(
        r"\b(?:slams?|slammed|slamming|storms?\s+(?:off|out|away)|stormed\s+(?:off|out|away)|snaps?\s+at|"
        rf"snapped\s+at|glares?|glared|glaring|clenches\s+{_POSSESSIVE}\s+(?:fists?|jaw)|fists?\s+clench\w*)\b",
        re.IGNORECASE), 2),
    ("embarrassed", re.compile(
        r"\b(?:blush\w*|flush(?:es|ed)\b|cheeks?\s+(?:burn\w*|redden\w*|go(?:es)?\s+(?:red|pink))|"
        r"ears?\s+go(?:es)?\s+red)", re.IGNORECASE), 1),
    ("upset", re.compile(
        r"\b(?:tears?\s+(?:well|spill|fill|sting)\w*|eyes?\s+(?:well|glisten|sting)\w*|chokes?\s+up|"
        r"voice\s+(?:cracks|breaks|wobbles))\b", re.IGNORECASE), 2),
    ("elated", re.compile(
        r"\b(?:beams?|beaming|whoops?|whooping|punch(?:es)?\s+the\s+air|fist[- ]pumps?|lights?\s+up)\b",
        re.IGNORECASE), 1),
    ("nervous", re.compile(
        rf"\b(?:fidget\w*|(?:chews?|bites?|chewing|biting)\s+{_POSSESSIVE}\s+lip|bounces?\s+{_POSSESSIVE}\s+knee|"
        rf"wrings?\s+{_POSSESSIVE}\s+hands|picks?\s+at\s+{_POSSESSIVE}\s+nails)\b", re.IGNORECASE), 1),
    ("stung", re.compile(
        r"\b(?:flinch\w*|winc\w*|face\s+falls|goes\s+(?:quiet|still|pale)|swallows\s+hard|stiffen\w*)\b",
        re.IGNORECASE), 1),
)
_SENTENCES = re.compile(r"(?<=[.!?…])[\"')\]]*\s+|\n+")
# A wince or a flinch at the body's own pain isn't being stung (live, dec8e:
# "wincing almost imperceptibly when she takes a step that lands too heavily
# on her taped ankle" made Bonnie "a little stung").
# A cue that is someone else's ("the trivia host's microphone glare") or a
# thing's ("the glare of the lights"): not the person named before it (live,
# dec8e: that host's glare made Maddie "angry").
_THEIRS = re.compile(r"\b([\w-]+)['’]s\s+(?:[\w-]+\s+)?$", re.IGNORECASE)
_OF_THING = re.compile(r"^\s+(?:of|from|off)\b", re.IGNORECASE)
# Light, not a look: "catches the glare from the floodlights" (live, dec8f:
# Malik "angry" from his gold chain, while he was at home).
_THE_GLARE = re.compile(r"\bthe\s+$", re.IGNORECASE)
# A name after one of these is who the cue is aimed at or near, not who
# reacts: "breaking eye contact with Malik just long enough to glare at
# Eric" is Maddie's glare (live, dec8f: Malik came out "angry").
_OBJECT_OF = re.compile(
    r"\b(?:with|at|to|toward|towards|from|for|past|behind|beside|near|by|over|under|into|onto|around|about|"
    r"between|against|on|off|of|like|than)\s+$", re.IGNORECASE)
# A sentence of a sex scene: its glares and flinches aren't moods (live,
# dec8e: "pulls back just enough to glare at him through heavy-lidded eyes"
# made Maddie "angry" in the middle of one).
_INTIMATE = re.compile(
    r"\b(?:moan\w*|kiss\w*|arch(?:es|ed|ing)?\s+(?:into|against|up)|heavy-lidded|thrust\w*|grind(?:s|ing)?|"
    r"breath\s+hitch\w*|tangled\s+in\s+the\s+sheets|against\s+(?:his|her|their)\s+(?:lips|mouth|neck|skin))\b",
    re.IGNORECASE,
)
_BODILY = re.compile(
    r"\b(?:ankle|knee|foot|feet|leg|hamstring|calf|shoulder|wrist|back|ribs?|bruise\w*|blister\w*|cramp\w*|"
    r"pain|ache\w*|sore|tape[ds]?|ice\s+pack|needle|stitch\w*)\b",
    re.IGNORECASE,
)
_PRONOUNS = {"she": "she/her", "he": "he/him", "they": "they/them"}

TREND_WORDS = {
    ("trust", 1): "Trusting {other} more", ("trust", -1): "Trusting {other} less",
    ("warmth", 1): "Warming to {other}", ("warmth", -1): "Cooling on {other}",
    ("respect", 1): "Respecting {other} more", ("respect", -1): "Respecting {other} less",
}

REVIEW_SYSTEM = """You read one scene of a story and report what it shows about the main
characters listed under CHARACTERS. Report only what the scene's own words show; never guess.

For each character:
- "aim": what they are now set on doing next, when this scene shows them deciding or
  announcing it: a plan, a goal they are chasing, something they mean to get, prove or fix.
  One short line in the third person ("Wants to beat Maddie's sprint time at Friday's
  practice"), or "" when the scene shows none. A wish someone else has for them is not
  their aim.
- "aim_quote": the exact words from the scene (at most 15) that show the aim.
- "aim_done": true if the scene shows them achieving or giving up the aim listed for
  them under CURRENT AIMS.
- "change": the number of the line under their POSSIBLE CHANGES that this scene shows
  them starting on, by acting against how they usually are, or 0. Ordinary behaviour, a
  mood or a one-off reaction is not a change.
- "other_change": a short line if the scene shows the start of a lasting change that
  isn't listed, else "".
- "change_quote": the exact words from the scene (at most 15) that show the change.

Reply with JSON only:
{"characters": [{"name": "Bonnie", "aim": "", "aim_quote": "", "aim_done": false,
"change": 0, "other_change": "", "change_quote": ""}]}"""

# With memory on, the review also reads feelings (feelings.py, Eric, Dec 8:
# the emotional layer). Python checks each quote; the feeling goes to memory
# and never moves the relationship numbers.
REVIEW_FEELINGS = """- "feelings": what this scene leaves them feeling about one particular person, only
  when the scene's words show it and it will still matter tomorrow: hurt, grateful,
  jealous, suspicious, protective, embarrassed in front of them, out to prove something to
  them. Not a passing mood, not a guess. Each one: {"about": "a name", "feeling": "the
  words before the name, such as jealous of, grateful to, suspicious of", "strength": 1
  (a little), 2 (clearly) or 3 (deeply), "why": "one short line", "quote": "the exact
  words from the scene (at most 15) that show it"}. Usually none; at most two.
- "settled": the ids of THEIR OWN lines under OPEN FEELINGS that this scene clearly
  settles: an apology accepted, a debt repaid, a grudge let go, a rematch won. Usually [].
- "settled_quote": the exact words from the scene (at most 15) that settle it."""
REVIEW_FEELINGS_JSON = ', "feelings": [], "settled": [], "settled_quote": ""'
FEELINGS_PER_REVIEW = 2   # feelings one character may take from one scene review
# The review's 1-3 as feeling strength (feelings.py's 1-5).
REVIEW_STRENGTH = {1: 2, 2: 3, 3: 4}


def review_system(feelings=False):
    """The scene review's system prompt, with the feelings part when memory is on."""
    if not feelings:
        return REVIEW_SYSTEM
    return REVIEW_SYSTEM.replace(
        '\n\nReply with JSON only:', "\n" + REVIEW_FEELINGS + '\n\nReply with JSON only:'
    ).replace('"change_quote": ""}]}', '"change_quote": ""' + REVIEW_FEELINGS_JSON + '}]}')


def empty_state():
    return {
        "version": STATE_VERSION,
        "moods": {},        # name -> {"mood", "cause", "level", "at", "where"}
        "aims": {},         # name -> {"aim", "quote", "day", "at", "pushed"}
        "ledger": [],       # change ledger entries (see the module notes)
        "proposals": [],    # proposals waiting for /evolve: {"id", "who", "change", "entries"}
        "next_id": 1,
        "reviewed": 0,      # messages the scene review has covered
        "scene": None,      # [first message id, messages reviewed] of a scene still going
        "marks": {},        # "viewer>other" -> views at the last review, for trends
        "meanwhile": {"day": -1, "count": 0, "turn": 0},
        "doing": {},        # name -> {"text", "where", "day"}: what a time skip found them doing
        "initiative": {},   # name -> the user turn they last took the lead on their own reasons
        "conditions": {},   # name -> {condition name -> record} (conditions.py)
    }


def _json_object(raw):
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        start, end = (raw or "").find("{"), (raw or "").rfind("}")
        if start < 0 or end <= start:
            return {}
        try:
            data = json.loads(raw[start:end + 1])
        except json.JSONDecodeError:
            return {}
    return data if isinstance(data, dict) else {}


def _count(number, word):
    return f"{number} {word}{'' if number == 1 else 's'}"


def _clean(text, limit):
    text = " ".join(str(text or "").split()).strip().strip("\"'")
    return text if len(text) <= limit else text[:limit - 3].rstrip() + "..."


def _words(text, names=()):
    """Key words on their first five letters, names aside, for matching
    two descriptions of the same change."""
    skip = {part.casefold() for name in names for part in name.split()}
    return {word[:5] for word in key_words(text) if word not in skip}


def _overlap(a, b):
    return len(a & b) / min(len(a), len(b)) if a and b else 0.0


def valence(mood):
    return 1 if mood in POSITIVE else -1 if mood in NEGATIVE else 0


def arc_lines(profile, key):
    """A card's "arc" list: "can_change" or "wont_change" (story_pack.py)."""
    return list(((profile or {}).get("arc") or {}).get(key) or [])


class CharacterState:
    """Moods, aims and the change ledger for one thread's AI characters."""

    def __init__(self, characters, user):
        # The live profile dicts (conversation.py updates them in place).
        self.profiles = {profile["name"]: profile for profile in characters}
        self.cast = [profile["name"] for profile in characters]
        self.user_name = user["name"]
        self.pronouns = {profile["name"]: str(profile.get("pronouns") or "").strip().lower()
                         for profile in [*characters, user]}
        self.state = empty_state()

    # ----- state ---------------------------------------------------------------

    def reset(self):
        self.state = empty_state()

    def restore(self, saved, count=0):
        """The state saved with the latest message. A thread from before
        character state starts empty, with its old messages counted as
        reviewed (they aren't read again)."""
        if saved:
            self.state = {**empty_state(), **copy.deepcopy(saved)}
        else:
            self.state = empty_state()
            self.state["reviewed"] = count

    def snapshot(self):
        return copy.deepcopy(self.state)

    def _next_id(self):
        value = self.state["next_id"]
        self.state["next_id"] = value + 1
        return value

    # ----- mood ------------------------------------------------------------------

    def mood(self, name):
        return self.state["moods"].get(name)

    def _set_mood(self, name, mood, level, cause, count, where):
        """Apply one new mood to `name`: the same mood again refreshes it (and
        keeps the stronger level); another replaces it if at least as strong.
        Returns the change as (name, before, after), or None."""
        level = max(1, min(MOOD_MAX, int(level)))
        current = self.state["moods"].get(name)
        before = copy.deepcopy(current)
        if current and current["mood"] == mood:
            current.update(level=max(current["level"], level), cause=cause, at=count, where=where)
        elif current is None or level >= current["level"]:
            self.state["moods"][name] = {"mood": mood, "cause": cause, "level": level, "at": count,
                                         "where": where}
        else:
            return None
        after = self.state["moods"][name]
        if before and (before["mood"], before["level"]) == (after["mood"], after["level"]):
            return None
        return (name, before, copy.deepcopy(after))

    def fade(self, count, locations=None):
        """Moods lose a step every MOOD_FADE messages, and a step when the
        character has moved to another place. Returns the names whose mood
        ended."""
        ended = []
        for name, mood in list(self.state["moods"].items()):
            steps = max(0, (count - mood["at"]) // MOOD_FADE)
            if steps:
                mood["level"] -= steps
                mood["at"] += steps * MOOD_FADE
            where = (locations or {}).get(name)
            if where and mood.get("where") and where != mood["where"]:
                mood["level"] -= 1
                mood["where"] = where
            elif where and not mood.get("where"):
                mood["where"] = where
            if mood["level"] <= 0:
                del self.state["moods"][name]
                ended.append(name)
        return ended

    def update_moods(self, events, new_messages, count, locations=None, feel=None):
        """Set moods from one batch: its checked relationship events
        (relationships.py) and the reactions its narration shows. `feel(viewer,
        other, dim)` reads a relationship value (to tell a rival from a
        friend). Returns [(name, before, after)] for the moods that changed."""
        candidates = {}   # name -> [(order, mood, level, cause)]
        order = 0
        for event in events or []:
            moods = EVENT_MOODS.get(event.get("type"))
            if not moods:
                continue
            matters = int(event.get("matters") or 0)
            if matters <= 0:
                continue
            level = min(matters, EVENT_CAP.get(event["type"], MOOD_MAX))
            if event.get("ambiguous"):
                level = 1
            actor, target = event.get("actor"), event.get("target")
            cause = self._event_cause(event)
            target_mood, actor_mood = moods
            if target_mood and target in self.profiles and event.get("target_aware", True):
                if event["type"] == "impressed" and feel and actor and self._rivals(target, actor, feel):
                    target_mood = "rattled"
                order += 1
                candidates.setdefault(target, []).append((order, target_mood, level, cause))
            if actor_mood and actor in self.profiles:
                order += 1
                candidates.setdefault(actor, []).append((order, actor_mood, level, cause))
        for name, mood, level, cause in self._cues(new_messages):
            # What happened to them, if anything was checked; never the
            # posture that showed it (live, dec10a: "angry, because Maddie
            # leans against the backboard, crossing her ankles").
            for event in events or []:
                if event.get("target") == name and event.get("target_aware", True) \
                        and valence((EVENT_MOODS.get(event.get("type")) or ("",))[0]) == valence(mood):
                    cause = self._event_cause(event)
            order += 1
            candidates.setdefault(name, []).append((order, mood, level, cause))
        changes = []
        for name, found in candidates.items():
            pick = self._strongest(found)
            change = self._set_mood(name, pick[1], pick[2], pick[3], count, (locations or {}).get(name))
            if change:
                changes.append(change)
        return changes

    @staticmethod
    def _rivals(viewer, other, feel):
        try:
            return feel(viewer, other, "warmth") < 0 or feel(viewer, other, "tension") >= 30
        except (KeyError, TypeError):
            return False

    @staticmethod
    def _strongest(found):
        """The mood to keep from one batch's candidates: the strongest, the
        latest on a tie. Another candidate of the same kind of feeling (a
        flinch after a jab, a second jab) makes it a step stronger."""
        best = max(found, key=lambda item: (item[2], item[0]))
        boost = any(item is not best and valence(item[1]) == valence(best[1]) != 0 for item in found)
        level = min(MOOD_MAX, best[2] + (1 if boost else 0))
        return best[0], best[1], level, best[3]

    @staticmethod
    def _event_cause(event):
        reason = _clean(event.get("reason"), 140).rstrip(".")
        if reason:
            return reason
        verb = PAST.get(event.get("type"), event.get("type", ""))
        quote = _clean(event.get("evidence") or event.get("quote"), 100)
        cause = f"{event.get('actor')} {verb} {event.get('target')}"
        return f"{cause}: \"{quote}\"" if quote else cause

    def _cues(self, messages):
        """(name, mood, level, cause) for each reaction the narration of the
        AI characters' and the narrator's messages shows. The user's own
        narration doesn't decide how anyone else feels. The cause is the
        last line someone else said to them before it, or ""."""
        found = []
        messages = list(messages or [])
        for index, entry in enumerate(messages):
            if entry.get("message_type") == "user":
                continue
            speaker = entry.get("speaker")
            # Who the message reached (perception.py). Someone it didn't
            # reach isn't there to react in it (live, dec8f: the narrator
            # put Malik's chain in the stands while he was at home).
            audience = (entry.get("perception") or {}).get("audience")
            for segment in entry.get("segments") or []:
                if segment.get("type") != "narration":
                    continue
                text = " ".join(str(segment.get("text") or "").split())
                for sentence in _SENTENCES.split(text):
                    sentence = sentence.strip()
                    if not sentence:
                        continue
                    for mood, pattern, level in CUES:
                        match = pattern.search(sentence)
                        if not match:
                            continue
                        if mood == "stung" and _BODILY.search(sentence):
                            break   # pain, not a feeling
                        if _INTIMATE.search(sentence):
                            break   # part of a sex scene, not a mood
                        theirs = _THEIRS.search(sentence[:match.start()])
                        if (theirs and not self._is_person(theirs.group(1))) \
                                or _OF_THING.match(sentence[match.end():]) \
                                or (mood == "angry" and _THE_GLARE.search(sentence[:match.start()])):
                            continue    # someone else's glare, or "the glare of the lights"
                        # "ignoring Maddie's glare": the glare is Maddie's.
                        owner = self._named(theirs.group(1)) if theirs else None
                        who = owner if owner in self.profiles else self._subject(sentence, match.start(), speaker)
                        if who and (not isinstance(audience, dict) or not audience or who in audience):
                            found.append((who, mood, level, self._said_before(messages[:index], who)))
                        break
        return found

    @staticmethod
    def _said_before(messages, who):
        """The last thing someone else said out loud that `who` heard, as a
        mood's cause, or "" (nothing to go on)."""
        for entry in reversed(messages):
            if entry.get("speaker") == who:
                continue
            record = entry.get("perception") or {}
            audience = record.get("audience")
            if record.get("private") or (isinstance(audience, dict) and audience
                                         and audience.get(who) not in ("full", "heard")):
                continue
            said = [segment.get("text", "") for segment in entry.get("segments") or []
                    if segment.get("type") == "dialogue"]
            if said:
                return f"{entry.get('speaker')} said \"{_clean(said[-1], 100).strip(chr(34) + '“”')}\""
        return ""

    def _is_person(self, word):
        return self._named(word) is not None

    def _named(self, word):
        """The cast member or user `word` names (a full or first name), or None."""
        return next((name for name in [*self.cast, self.user_name]
                     if word.casefold() in (name.casefold(), name.split()[0].casefold())), None)

    def _subject(self, sentence, position, speaker):
        """Whose reaction a sentence shows: the AI character named nearest
        before the cue, not after a preposition ("with Malik"), or the
        speaker when the sentence opens with a pronoun that fits them."""
        before = sentence[:position]
        best, where = None, -1
        for name in [*self.cast, self.user_name]:
            for label in dict.fromkeys([name, name.split()[0]]):
                for match in re.finditer(rf"\b{re.escape(label)}\b", before):
                    if _OBJECT_OF.search(before[:match.start()]):
                        continue
                    if match.start() > where:
                        best, where = name, match.start()
        if best is not None:
            return best if best in self.profiles else None
        first = (re.match(r"\W*(\w+)", sentence) or [None, ""])[1].casefold()
        if speaker in self.profiles and first in _PRONOUNS:
            fits = self.pronouns.get(speaker, "")
            if not fits or fits.startswith(first):
                return speaker
        return None

    def advance(self, days, day):
        """A time skip to story day `day` (0-based, memory.py's): a new day
        clears every mood, and aims older than AIM_DAYS end."""
        if not days:
            return
        self.state["moods"] = {}
        self.expire_aims(day)
        self.rest_conditions(day)

    # ----- physical conditions (conditions.py) -----------------------------------

    def _conditions(self, name, day=0):
        records = self.state.setdefault("conditions", {}).setdefault(name, {})
        for condition in self.profiles.get(name, {}).get("conditions") or ():
            records.setdefault(condition["name"], condition_rules.new_record(condition, day))
        return records

    def update_conditions(self, messages, present, trusted, day):
        """One batch's strain, knocks and treatment. `present` lists who was in
        the batch's scene, `trusted(name)` the people `name` trusts. Returns
        [(name, condition, before, after)]."""
        changes = []
        for name, profile in self.profiles.items():
            for condition in profile.get("conditions") or ():
                record = self._conditions(name, day)[condition["name"]]
                reading = condition_rules.read_batch(condition, name, messages, name in present,
                                                     trusted(name), list(self.profiles))
                moved = condition_rules.apply(record, reading, day,
                                              condition.get("strain_cap", condition_rules.STRAIN_CAP))
                if moved:
                    changes.append((name, condition["name"], *moved))
        return changes

    def rest_conditions(self, day):
        for name, profile in self.profiles.items():
            for condition in profile.get("conditions") or ():
                condition_rules.rest(self._conditions(name, day)[condition["name"]], day)

    def condition_signs(self, name):
        signs = []
        for condition in self.profiles.get(name, {}).get("conditions") or ():
            record = self._conditions(name)[condition["name"]]
            # At or under the strain cap it's minor: nothing to feel or show
            # (Eric, Dec 10: it doesn't affect the story unless something
            # serious happens).
            if record["level"] <= condition.get("strain_cap", condition_rules.STRAIN_CAP):
                continue
            text = condition["signs"][record["level"]]
            if text:
                signs.append(text)
        return signs

    # ----- aims ------------------------------------------------------------------

    def aim(self, name):
        found = self.state["aims"].get(name)
        return found["aim"] if found else ""

    def set_aim(self, name, text, quote, day, count):
        """Set `name`'s aim. The same aim again only renews it (its day and
        quote). Returns True if the aim is new or different."""
        text = _clean(text, AIM_LIMIT)
        current = self.state["aims"].get(name)
        if current and current["aim"].casefold() == text.casefold():
            current.update(quote=evidence.clip(quote), day=max(current["day"], day))
            return False
        self.state["aims"][name] = {"aim": text, "quote": evidence.clip(quote),
                                    "day": day, "at": count, "pushed": count}
        return True

    def clear_aim(self, name):
        return self.state["aims"].pop(name, None)

    def expire_aims(self, day):
        """Drop aims set more than AIM_DAYS story days before `day`."""
        for name, aim in list(self.state["aims"].items()):
            if day - aim["day"] >= AIM_DAYS:
                del self.state["aims"][name]

    def aims(self):
        return {name: aim["aim"] for name, aim in self.state["aims"].items()}

    # ----- Meanwhile cut-aways -------------------------------------------------------

    def meanwhile_allowed(self, day, turn):
        seen = self.state["meanwhile"]
        if seen.get("turn") and turn - seen["turn"] < MEANWHILE_GAP:
            return False
        return seen.get("day") != day or seen.get("count", 0) < MEANWHILE_PER_DAY

    def meanwhile_candidates(self, away, day, turn, reasons=None):
        """Characters who may act off-screen now, if the caps allow: `away`
        is {name: location} for the AI characters elsewhere with a known
        place, `reasons` {name: [reasons to act]} (conversation.py). Someone
        with an aim first (oldest pushed first), then anyone with reasons."""
        if not self.meanwhile_allowed(day, turn):
            return []
        reasons = reasons or {}
        found = [((0, self.state["aims"][name]["pushed"]) if name in self.state["aims"] else (1, 0), name)
                 for name in away if name in self.state["aims"] or reasons.get(name)]
        return [name for _, name in sorted(found)]

    def record_meanwhile(self, name, day, turn, count, reason=None, batch=None):
        """Count a cut-away against the caps, and remember whose it was and
        why (`batch`: its batch number), so /retry can run it again."""
        seen = self.state["meanwhile"]
        seen["count"] = seen.get("count", 0) + 1 if seen.get("day") == day else 1
        seen.update(day=day, turn=turn, name=name, reason=reason, batch=batch)
        if name in self.state["aims"]:
            self.state["aims"][name]["pushed"] = count

    # ----- what a time skip found them doing (time_skip.py) ---------------------------

    def set_doing(self, name, text, where, day):
        """What `name` is doing after a time skip ("sketching in the studio",
        "asleep"), at `where`. Shown in their prompt while they are there."""
        text = _clean(text, AIM_LIMIT)
        if text:
            self.state.setdefault("doing", {})[name] = {"text": text, "where": where, "day": day}
        else:
            self.state.setdefault("doing", {}).pop(name, None)

    def doing(self, name):
        found = self.state.get("doing", {}).get(name)
        return found["text"] if found else ""

    def clear_doing(self, locations, same_place, awake=()):
        """Forget what someone was doing once they are somewhere else
        (`locations` {name: location}), and "asleep" once they are `awake`.
        Returns the names cleared."""
        cleared = []
        for name, found in list(self.state.get("doing", {}).items()):
            here = locations.get(name)
            if not (here and found.get("where") and same_place(here, found["where"])) \
                    or (found["text"] == "asleep" and name in awake):
                del self.state["doing"][name]
                cleared.append(name)
        return cleared

    # ----- initiative when it's relevant to the scene ------------------------------------

    def took_initiative(self, name, turn):
        """`name` took the lead from their own reason in the user's scene on
        user turn `turn` (on a user turn, or on /continue)."""
        self.state.setdefault("initiative", {})[name] = turn

    def initiative_ready(self, name, turn, gap=INITIATIVE_GAP, any_gap=INITIATIVE_ANY_GAP):
        """Whether `name` may take the lead on their own reasons on a user
        turn: at least `gap` user turns since they last did, and `any_gap`
        since anyone did."""
        taken = self.state.get("initiative", {})
        last = taken.get(name)
        if last is not None and turn - last < gap:
            return False
        latest = max(taken.values(), default=None)
        return latest is None or turn - latest >= any_gap

    # ----- the scene review -------------------------------------------------------

    def scene_id(self, first_id):
        return f"s{first_id}"

    def review_prompt(self, present, entries, earlier_changes=None, feelings=None):
        """(system prompt, prompt) for the scene review of `entries`, a scene
        the AI characters in `present` were in. `feelings` (memory on): the
        open feelings of the people here, as "F1: Bonnie: hurt by Maddie
        ..." lines; it adds feelings to what the review reads."""
        aims = [f"- {name}: {self.aim(name)}" for name in present if self.aim(name)]
        changes = []
        for name in present:
            lines = arc_lines(self.profiles.get(name), "can_change")
            numbered = "\n".join(f"{n}. {line}" for n, line in enumerate(lines, 1)) or "(none listed)"
            changes.append(f"{name}:\n{numbered}")
        settled = []
        for name in present:
            for text in (earlier_changes or {}).get(name, []):
                settled.append(f"- {name}: {text}")
        sections = [f"CHARACTERS: {', '.join(present)}"]
        sections.append("CURRENT AIMS:\n" + ("\n".join(aims) if aims else "(none)"))
        sections.append("POSSIBLE CHANGES:\n" + "\n".join(changes))
        if settled:
            sections.append("ALREADY CHANGED OR BEING TRACKED (don't report these again):\n" + "\n".join(settled))
        if feelings is not None:
            sections.append("OPEN FEELINGS (ids for \"settled\"; don't report these again as feelings):\n"
                            + ("\n".join(feelings) if feelings else "(none)"))
        sections.append(f"SCENE:\n{render_messages(entries)}")
        return review_system(feelings is not None), "\n\n".join(sections)

    def apply_review(self, raw, present, entries, scene, day, count, aims=True, changes=True, place=None,
                     feelings=False):
        """Check the scene review's answer and apply it: aims set or done (if
        `aims`), and developments noticed in the ledger (if `changes`).
        `place` is where the scene happened (see occasions()).
        Returns a report: {"aims": [(name, aim)], "done": [names], "noticed":
        [entry], "confirmed": [entry], "dropped": [(name, what, why)]}.
        With `feelings` (memory on) it also checks the feelings read, for
        conversation.py to keep in memory: "feelings" [{"owner", "about",
        "feeling", "strength", "text", "quote"}] and "settle" [{"owner",
        "id", "quote", "speaker"}], each backed by words from the scene."""
        report = {"aims": [], "done": [], "noticed": [], "confirmed": [], "dropped": [],
                  "feelings": [], "settle": []}
        reply = _json_object(raw)
        found = evidence.candidates(entries)
        names = {name.casefold(): name for name in present}
        for item in reply.get("characters") or []:
            if not isinstance(item, dict):
                continue
            name = names.get(str(item.get("name") or "").strip().casefold())
            if not name:
                continue
            if aims and item.get("aim_done") is True and self.aim(name):
                self.clear_aim(name)
                report["done"].append(name)
            aim = _clean(item.get("aim"), AIM_LIMIT) if aims else ""
            if aim:
                sentence = self._backed(name, item.get("aim_quote"), found)
                if sentence is None:
                    report["dropped"].append((name, f"aim: {aim}", "its words aren't in the scene"))
                elif self.set_aim(name, aim, sentence["text"], day, count):
                    report["aims"].append((name, aim))
            if feelings:
                self._feelings_reading(name, item, found, report)
            line, text = self._change_reading(name, item) if changes else (0, "")
            if line or text:
                sentence = self._backed(name, item.get("change_quote"), found)
                if sentence is None:
                    report["dropped"].append((name, f"change: {text}", "its words aren't in the scene"))
                    continue
                entry, confirmed = self._notice(name, scene, day, sentence, entries, line=line, text=text,
                                                place=place)
                report["noticed"].append(entry)
                if confirmed:
                    report["confirmed"].append(entry)
        return report

    def _feelings_reading(self, name, item, found, report):
        """The review's feelings and settled ids for `name`, kept only with
        words from the scene: theirs, the other person's, or narration about
        either of them."""
        kept = 0
        for reading in item.get("feelings") or []:
            if not isinstance(reading, dict) or kept == FEELINGS_PER_REVIEW:
                continue
            about = self._person(reading.get("about"))
            feeling = _clean(reading.get("feeling"), 40)
            if not about or not feeling:
                continue
            sentence = self._backed(name, reading.get("quote"), found, also=about)
            if sentence is None:
                report["dropped"].append((name, f"feeling: {feeling} {about}", "its words aren't in the scene"))
                continue
            try:
                level = int(reading.get("strength") or 1)
            except (TypeError, ValueError):
                level = 1
            why = _clean(reading.get("why"), AIM_LIMIT) or evidence.clip(sentence["text"])
            report["feelings"].append({"owner": name, "about": about, "feeling": feeling,
                                       "strength": REVIEW_STRENGTH[max(1, min(3, level))], "text": why,
                                       "quote": evidence.clip(sentence["text"])})
            kept += 1
        ids = item.get("settled") or []
        ids = [ids] if isinstance(ids, str) else ids
        ids = [str(label).strip().upper() for label in ids if str(label).strip()]
        if ids:
            sentence = self._backed(name, item.get("settled_quote"), found, also="*")
            if sentence is None:
                report["dropped"].append((name, f"settled: {', '.join(ids)}", "its words aren't in the scene"))
                return
            for label in ids:
                report["settle"].append({"owner": name, "id": label, "quote": evidence.clip(sentence["text"]),
                                         "speaker": sentence.get("speaker") or ""})
    def _change_reading(self, name, item):
        lines = arc_lines(self.profiles.get(name), "can_change")
        try:
            line = int(item.get("change") or 0)
        except (TypeError, ValueError):
            line = 0
        if 1 <= line <= len(lines):
            return line, lines[line - 1]
        text = _clean(item.get("other_change"), AIM_LIMIT)
        return 0, text

    def _person(self, label):
        """The AI character or user `label` names (full or first name, any
        case), else the label as given."""
        label = " ".join(str(label or "").split())
        for person in self.cast + [self.user_name]:
            if label.casefold() in (person.casefold(), person.split()[0].casefold()):
                return person
        return label

    def _backed(self, name, quote, found, also=None):
        """The sentence of the scene that holds `quote`, if it is something
        `name` said or narration about them. `also` widens that to what
        another person said, or narration about them; "*" to anything in
        the scene."""
        quote = str(quote or "").strip()
        if not quote:
            return None
        people = [name] + ([also] if also and also != "*" else [])
        mine = [c for c in found if also == "*" or c["speaker"] in people
                or (c["narrated"] and any(evidence.names(c["text"], person) for person in people))]
        best, score = evidence.support(quote, mine)
        return best if best is not None and score >= evidence.WEAK else None

    # ----- the change ledger -------------------------------------------------------

    def ledger(self, name=None, statuses=None):
        return [entry for entry in self.state["ledger"]
                if (name is None or entry["who"] == name)
                and (statuses is None or entry["status"] in statuses)]

    def _match(self, name, line=0, text="", relation=None):
        for entry in self.state["ledger"]:
            if entry["who"] != name or entry["status"] == "folded":
                continue
            if relation is not None:
                if entry.get("relation") == relation:
                    return entry
            elif line:
                if entry.get("line") == line:
                    return entry
            elif entry["kind"] == "other" and _overlap(_words(entry["text"], self.cast),
                                                       _words(text, self.cast)) >= SAME_CHANGE:
                return entry
        return None

    def _notice(self, name, scene, day, sentence, entries, line=0, text="", relation=None, place=None):
        """Add one piece of evidence to the ledger. Returns (entry, whether it
        just became confirmed)."""
        message = entries[sentence["index"]]["id"] if sentence.get("index") is not None else None
        # "day" is the story day as shown (1-based), like memory's "Day N".
        proof = {"scene": scene, "message": message, "day": day + 1, "place": place or "",
                 "quote": evidence.clip(sentence["text"]), "said_by": sentence.get("speaker") or ""}
        entry = self._match(name, line, text, relation)
        if entry is None:
            kind = "relation" if relation is not None else "arc" if line else "other"
            entry = {"id": self._next_id(), "who": name, "kind": kind, "line": line, "text": text,
                     "relation": relation, "evidence": [], "status": "noticed"}
            self.state["ledger"].append(entry)
        before = entry["status"]
        if not any(item["scene"] == scene and item["quote"] == proof["quote"] for item in entry["evidence"]):
            entry["evidence"].append(proof)
            del entry["evidence"][:-EVIDENCE_KEPT]
        scenes = self.occasions(entry)
        if entry["status"] == "rejected" and len(entry["evidence"]) > entry.get("rejected_at", 0) \
                and scenes >= CONFIRM_SCENES:
            entry["status"] = "confirmed"
        elif entry["status"] == "noticed" and scenes >= CONFIRM_SCENES:
            entry["status"] = "confirmed"
        self._prune()
        return entry, entry["status"] == "confirmed" and before != "confirmed"

    @staticmethod
    def occasions(entry):
        """How many different scenes back a ledger entry. Scenes count as
        different only on another story day or at another place, so a
        Meanwhile cut-away right after a scene, at the same place, can't
        confirm what that scene showed. Evidence with no place counts by
        its scene."""
        return len({(item["day"], (item.get("place") or "").casefold() or item["scene"])
                    for item in entry["evidence"]})

    def notice_trends(self, viewers, others, value, scene, day, entries, log=(), place=None):
        """Compare each viewer's views of the others with the marks left at the
        last review; a move of TREND_SHIFT or more in one direction is noticed.
        `value(viewer, other, dim)` reads relationships.py; `log` is its
        checked events, for the words behind a trend. Returns [(entry,
        confirmed)]."""
        found = []
        marks = self.state["marks"]
        for viewer in viewers:
            for other in others:
                if other == viewer:
                    continue
                key = f"{viewer}>{other}"
                try:
                    now = {dim: value(viewer, other, dim) for dim in TREND_DIMENSIONS}
                except (KeyError, TypeError):
                    continue
                before = marks.get(key)
                marks[key] = now
                if before is None:
                    continue
                for dim in TREND_DIMENSIONS:
                    shift = now[dim] - before.get(dim, now[dim])
                    if abs(shift) < TREND_SHIFT:
                        continue
                    sign = 1 if shift > 0 else -1
                    text = TREND_WORDS[(dim, sign)].format(other=other)
                    quote = next((item.get("evidence") for item in reversed(list(log))
                                  if item.get("target") == viewer and item.get("actor") == other
                                  and item.get("evidence")), "") or f"{dim} {shift:+d} in one scene"
                    sentence = {"text": quote, "speaker": "", "index": None}
                    found.append(self._notice(viewer, scene, day, sentence, entries, text=text,
                                              relation=[other, dim, sign], place=place))
        return found

    def mark_views(self, viewers, others, value):
        """Set the trend marks without noticing anything (a thread's first review)."""
        for viewer in viewers:
            for other in others:
                if other != viewer:
                    try:
                        self.state["marks"][f"{viewer}>{other}"] = {
                            dim: value(viewer, other, dim) for dim in TREND_DIMENSIONS}
                    except (KeyError, TypeError):
                        continue

    def _prune(self):
        ledger = self.state["ledger"]
        while len(ledger) > LEDGER_KEPT:
            old = next((entry for entry in ledger if entry["status"] in ("folded", "rejected")), None)
            ledger.remove(old if old is not None else ledger[0])

    def waiting(self, name=None):
        """Confirmed entries not yet proposed."""
        return self.ledger(name, ("confirmed",))

    def due(self, milestone=False):
        """The characters whose confirmed entries should be proposed now: at a
        milestone, anyone with one; otherwise anyone with PROPOSE_AT."""
        names = []
        for name in self.cast:
            count = len(self.waiting(name))
            if count and (milestone or count >= PROPOSE_AT):
                names.append(name)
        return names

    def evidence_lines(self, entries):
        """The confirmed entries as evidence for /evolve's proposal step."""
        lines = []
        for entry in entries:
            proofs = "; ".join(f"day {item['day']}: \"{item['quote']}\"" for item in entry["evidence"])
            lines.append(f"{entry['text']} ({proofs})")
        return lines

    def add_proposals(self, name, changes, entries):
        """Store proposals for /evolve and mark the entries behind them
        proposed. Returns the stored proposals."""
        ids = [entry["id"] for entry in entries]
        stored = []
        for change in changes:
            item = {"id": self._next_id(), "who": name, "change": copy.deepcopy(change), "entries": ids}
            self.state["proposals"].append(item)
            stored.append(item)
        for entry in entries:
            entry["status"] = "proposed"
        return stored

    def proposals(self, name=None):
        return [item for item in self.state["proposals"] if name is None or item["who"] == name]

    def settle(self, proposal_id, accepted):
        """/evolve's answer to one waiting proposal. Accepted: its entries are
        folded in. Rejected: they aren't proposed again until new evidence
        comes. An entry another waiting proposal still uses stays proposed."""
        item = next((p for p in self.state["proposals"] if p["id"] == proposal_id), None)
        if item is None:
            return None
        self.state["proposals"].remove(item)
        still = {entry_id for other in self.state["proposals"] for entry_id in other["entries"]}
        for entry in self.state["ledger"]:
            if entry["id"] in item["entries"] and entry["id"] not in still:
                if accepted:
                    entry["status"] = "folded"
                elif entry["status"] != "folded":
                    entry["status"] = "rejected"
                    entry["rejected_at"] = len(entry["evidence"])
        return item

    def tracked_changes(self, name):
        """What the scene review shouldn't report again: changes being tracked
        or already folded in."""
        return [entry["text"] for entry in self.ledger(name) if entry["kind"] != "relation"]

    # ----- prompts and commands ------------------------------------------------------

    def block(self, name, stalled=False):
        """The speaker's own state for their turn prompt, or ""."""
        lines = []
        mood = self.mood(name)
        if mood:
            lines.append(f"- Mood: {LEVEL_WORDS.get(mood['level'], '')}{mood['mood']}"
                         + (f", because {mood['cause']}." if mood["cause"] else "."))
        aim = self.aim(name)
        if aim:
            push = (" The scene is quiet: act on it now." if stalled
                    else " When the moment allows, act on it yourself: suggest it, start it, or ask for what you need.")
            lines.append(f"- Set on: {aim}.{push}")
        doing = self.doing(name)
        if doing:
            lines.append(f"- Doing right now: {doing}.")
        for sign in self.condition_signs(name):
            lines.append(f"- Body: {sign} (felt; let it show only when it changes what {name} does, "
                         "and never name it)")
        changing = [entry["text"] for entry in self.ledger(name, ("confirmed", "proposed"))
                    if entry["kind"] != "relation"]
        if changing:
            lines.append("- Changing lately (not settled yet): " + "; ".join(changing) + ".")
        if not lines:
            return ""
        return (f"{name.upper()} RIGHT NOW (let it shape what {name} does; show it through behaviour, "
                "never announce it):\n" + "\n".join(lines))

    def describe(self, name=None):
        """/state: each character's mood, aim and confirmed changes."""
        names = [name] if name else self.cast
        out = []
        for who in names:
            mood = self.mood(who)
            aim = self.state["aims"].get(who)
            parts = [f"{who}:"]
            parts.append(f"  mood: {LEVEL_WORDS.get(mood['level'], '')}{mood['mood']}"
                         + (f" ({mood['cause']})" if mood["cause"] else "") if mood else "  mood: settled")
            parts.append(f"  set on: {aim['aim']} (since day {aim['day'] + 1})" if aim
                         else "  set on: nothing in particular")
            changing = self.ledger(who, ("confirmed", "proposed"))
            if changing:
                parts.append("  changing lately: " + "; ".join(entry["text"] for entry in changing))
            for condition in self.profiles.get(who, {}).get("conditions") or ():
                record = self._conditions(who)[condition["name"]]
                parts.append(f"  {condition['name']}: level {record['level']} of {condition_rules.MAX_LEVEL}"
                             + (f" ({record['log'][-1]})" if record["log"] else ""))
            waiting = self.proposals(who)
            if waiting:
                parts.append(f"  waiting for /evolve: {_count(len(waiting), 'suggested change')}")
            out.append("\n".join(parts))
        return "\n\n".join(out)

    def describe_ledger(self, name):
        """/changes <name>: the change ledger, newest last."""
        entries = self.ledger(name)
        if not entries:
            return f"{name}: nothing noticed yet."
        out = [f"{name}'s change ledger:"]
        for entry in entries:
            scenes = self.occasions(entry)
            out.append(f"  #{entry['id']} [{entry['status']}] {entry['text']} "
                       f"({scenes} scene{'s' if scenes != 1 else ''})")
            for item in entry["evidence"]:
                said = f"{item['said_by']}: " if item.get("said_by") else ""
                out.append(f"      day {item['day']}: {said}\"{item['quote']}\"")
        waiting = self.proposals(name)
        if waiting:
            out.append(f"  {_count(len(waiting), 'suggested change')} "
                       f"{'waits' if len(waiting) == 1 else 'wait'} for /evolve {name}.")
        return "\n".join(out)
