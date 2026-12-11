"""Relationship state (Phase 4.2): how each AI character feels about everyone.

Each directed pair (Bonnie -> Maddie is separate from Maddie -> Bonnie) has
six measures:

    trust        -100..100  can rely on them and believe them
    warmth       -100..100  liking, affection
    respect      -100..100  rates their ability or strength
    attraction   -100..100  romantic interest; only for pairs whose card sets it
    familiarity     0..100  how well they know each other; only rises
    tension         0..100  short-term heat after conflict; fades

Only the AI characters' views are tracked. The user character's feelings
belong to the user and are never recorded.

How it changes: after each response batch, one JSON call labels what
happened between people, from the fixed EVENTS list (who did what to whom,
how much it matters to the target, 0-2, the words that show it, and whether
those words could fairly be read another way). The model only reads; Python
checks each event, then does the arithmetic, so it stays predictable:

    change = EVENTS[type][measure] x MATTERS[matters] x pace (x 0.5 if ambiguous)

- Checking (verify(), Dec 7): the quote must be in the new messages
  (evidence.py finds the sentence; an event whose quote isn't there is
  dropped). The sentence is stored with the event, with who said it.
  The event is AMBIGUOUS when the model says so, the words only partly
  match, someone other than the actor says it ("you lied to me"), the
  narration doesn't show the actor, the quote leaves out a "not", the
  sentence is a question or a suggestion, or the same words were also read
  as a clashing type (teased and mocked). Ambiguous events apply at
  AMBIGUOUS_SHARE and never move witnesses. A whisper, a text or "alone
  with" makes an event private.
- The target's view of the actor changes, if the target perceived it
  (presence.py: here or silent in that message's scene; error 35). "teamed_up"
  is mutual: both views change. Witnesses (AI characters who perceived it)
  change their view of the actor at half strength, but only for a public,
  unambiguous event that matters 2: a passing jab doesn't move the whole room.
- The last LOG_KEPT checked events are kept in the state with their
  evidence, for /relationships and later tuning.
- The catalog is short on purpose (12 types). With 22, a 9B model reached for
  near-misses: "Eric asked Bonnie to apologize" became kept_promise, twice.
  Old names the model may still use map onto the new ones (ALIASES).
  Promises are settled by memory.py, which checks the evidence, not here.
- Each measure except tension moves at most WINDOW_CAP per pair per in-story
  day (a day ends at a time skip, or after WINDOW_MESSAGES messages). Tension
  can spike in one scene; it fades instead.
- Trust, warmth and attraction can't rise above familiarity + 20 (or the
  card's starting value, if higher): strangers don't become close in a day.
- Tension fades by TENSION_FADE per in-story day or per FADE_MESSAGES messages.
- Persuasion feeds in too: being won over fairly raises trust; being
  pressured into giving in costs trust and adds tension (agency.py reports it).

The state stores changes from the cards' starting values, never absolute
values, so tuning a card mid-story still takes effect. It is a plain dict
saved with every message like the scene state, so /undo, /retry and /fork
restore it exactly.
"""

import copy
import json
import re

import evidence
from text_utils import as_bool, clamp_int, render_messages, split_sentences

DIMENSIONS = ("trust", "warmth", "respect", "attraction", "familiarity", "tension")
# Card values for these use the -2..2 bands.
BANDED = ("trust", "warmth", "respect", "attraction")
BAND_CENTERS = {-2: -75, -1: -40, 0: 0, 1: 40, 2: 75}
RANGES = {dim: (-100, 100) for dim in BANDED} | {"familiarity": (0, 100), "tension": (0, 100)}

# Familiarity for a card relationship entry that doesn't set one: the card
# describes them, so they know each other somewhat.
DEFAULT_FAMILIARITY = 40
PACE = {"slow": 0.5, "normal": 1.0, "fast": 1.5}
MATTERS = {0: 0.0, 1: 1.0, 2: 2.0}
WITNESS_SHARE = 0.5
WINDOW_CAP = 25
WINDOW_MESSAGES = 40
TENSION_FADE = 15
FADE_MESSAGES = 20
FAMILIARITY_PER_EVENT = 2
LIKING_ABOVE_FAMILIARITY = 20
REASONS_KEPT = 2
MAX_EVENTS = 4
CONTEXT_MESSAGES = 4
AMBIGUOUS_SHARE = 0.5   # an event the words don't clearly show applies at half strength
LOG_KEPT = 20           # checked events kept in the state, newest last
LATELY_SHIFT = 8        # change in one in-story day that shows as "warming to them lately"

# What each event does to the TARGET's view of the ACTOR, at matters = 1.
# Built around a team that competes: on the pitch, in training, for places.
EVENTS = {
    "helped":      {"trust": 8, "warmth": 6},
    "praised":     {"warmth": 6, "respect": 3},
    "impressed":   {"respect": 8},
    "teamed_up":   {"warmth": 5, "respect": 4},
    "beat_fairly": {"respect": 6, "tension": 6},
    "opened_up":   {"warmth": 8, "trust": 6, "familiarity": 5},
    "teased":      {"warmth": 3, "familiarity": 2},
    "flirted":     {"attraction": 8, "familiarity": 2},
    "apologized":  {"tension": -20, "trust": 3},
    "mocked":      {"warmth": -5, "tension": 8},
    "rejected":    {"warmth": -6, "tension": 6},
    "betrayed":    {"trust": -15, "warmth": -6, "tension": 12},
}
EVENT_HINTS = {
    "helped": "did something real for them, at some effort: backed them up, covered for them, stood up for them (telling them what to do, or stepping in to stop them, is not helping them)",
    "praised": "complimented them sincerely",
    "impressed": "showed skill or nerve they noticed (a goal, a save, a hard run)",
    "teamed_up": "worked with them toward the same goal (a move, a drill, a plan); counts both ways",
    "beat_fairly": "beat them in a fair contest or won the spot they wanted",
    "opened_up": "told them something personal and true",
    "teased": "teasing or trash talk that's part of how they get on, not meant to wound",
    "flirted": "flirted with them",
    "apologized": "apologized sincerely",
    "mocked": "made fun of them or insulted them, with a real edge",
    "rejected": "turned them down, shut them out or left them out",
    "betrayed": "broke their trust: lied, cheated, told a secret, worked against them",
}
# A reason that only reports a request: "<Name> told/asked/urged <someone> to ...".
_REQUEST = re.compile(
    r"^\s*\w+\s+(?:\w+ly\s+)?(?:told|asked|ordered|urged|instructed|reminded|wanted|demanded|"
    r"requested|encouraged|begged|suggested)\s+(?:\w+\s+){1,2}to\b",
    re.I,
)
# Types the narrow outcomes call may report (detect_outcomes).
OUTCOMES = {"beat_fairly", "teamed_up", "impressed"}
# A contest moment in a character's own narration ("*Bonnie beats Maddie to
# the loose ball*", "*She nutmegs Maddie*"), worth the outcomes call too.
_CONTEST = re.compile(
    r"\b(?:beat(?:s|ing)?|outpac\w*|outr[au]n\w*|outjump\w*|outmuscl\w*|out-?sprint\w*|"
    r"(?:wins?|won|winning)\s+(?:the\s+|every\s+|her\s+|his\s+|their\s+)?(?:\w+\s+)?"
    r"(?:ball|header|race|duel|sprint|rep|challenge|tackle|point|drill|battle|footrace|game|round)|"
    r"scor(?:e|es|ed|ing)|sav(?:e|es|ed)\s+(?:it|the\s+shot|her\s+shot|his\s+shot)|tackl(?:e|es|ed)|"
    r"strip(?:s|ped)\s+(?:her|him|the\s+ball)|ste(?:als?|ole)\s+the\s+ball|intercept\w*|nutmeg\w*|"
    r"megs?\s+(?:her|him)|first\s+to\s+the\s+ball|half\s+a\s+stride|buries\s+it|slots?\s+(?:it|home)|"
    r"threads?|volley\w*|crossbar|(?:hits?|off)\s+the\s+bar|header)\b",
    re.IGNORECASE,
)
# "She" or "He" opening a character's narration is the speaker.
_LEAD_PRONOUN = re.compile(r"^(?:she|he)\s+", re.IGNORECASE)
# The label the user's narration gets in the events prompt (_split_scene).
SCENE = "SCENE"
# Events that change both views (actor -> target as well as target -> actor).
MUTUAL = {"teamed_up"}
# Two readings of the same words that can't both be right.
CLASHES = {
    frozenset({"teased", "mocked"}), frozenset({"teased", "flirted"}), frozenset({"praised", "mocked"}),
    frozenset({"helped", "betrayed"}), frozenset({"apologized", "mocked"}),
}
# Types where a question or a suggestion is not the act ("Did you cover for
# her?", "Let's run it together").
ACTS = {"helped", "teamed_up", "apologized", "beat_fairly", "betrayed", "impressed", "opened_up"}
_SELF = re.compile(r"\b(?:i|me|my|myself)\b", re.IGNORECASE)
# An apology has words of one somewhere in the message. Live, dec9e: "Fine,
# fine. That was a left-footed panic attack." (the jab said again) was read
# as Maddie apologizing, and settled Bonnie's hurt.
_SORRY = re.compile(
    r"\b(?:sorry|apolog\w*|my\s+(?:bad|fault|mistake)|i\s+was\s+(?:wrong|out\s+of\s+line|a\s+jerk|harsh|unfair)|"
    r"(?:shouldn['’]t|should\s+not|should\s+never)\s+have|(?:didn['’]t|did\s+not)\s+mean|forgive|pardon|"
    r"take\s+(?:it|that)\s+back|took\s+(?:it|that)\s+back|out\s+of\s+line|regret\w*|too\s+far|"
    r"that\s+was\s+(?:low|unfair|harsh|cheap|wrong|mean|uncalled\s+for)|uncalled\s+for|amends)\b",
    re.IGNORECASE,
)
# Contests and teamwork the actor takes part in: said by the actor, the words
# have them in it ("we", "me"), or it's only a remark about others.
TOGETHER = {"teamed_up", "beat_fairly"}
_US = re.compile(r"\b(?:i|me|my|myself|we|us|our|ours|ourselves|let['’]s)\b", re.IGNORECASE)
# Teamwork said by the actor needs the two of them in it, not just "I" (live,
# dec9e: "Don't pretend you're tired, babe; I can feel your heart rate
# spiking" became "Bonnie teamed_up Maddie", for a drill they played against
# each other; dec9a: Eric's "Come on, try it once" was an invitation).
_WE = re.compile(r"\b(?:we|us|our|ours|ourselves|let['’]s|together|with\s+me|you\s+and\s+(?:i|me))\b", re.IGNORECASE)
# The model's own reason says they played against each other.
_AGAINST = re.compile(r"\b(?:compet\w*|against|versus|vs|battled|rivals?|dueled|duelled)\b", re.IGNORECASE)
# The model's own reason says the actor failed (live, dec9e: "Bonnie's first
# touch on the last rep bounces off her shin and out of play" came back as
# "Bonnie beat_fairly Maddie - Bonnie lost control of the ball").
_FAILED = re.compile(
    r"\b(?:lost|loses|losing|missed|misses|failed|fails|fumbled|fumbles|botched|mishit|shanked|"
    r"out\s+of\s+play|gave\s+(?:it|the\s+ball)\s+away)\b",
    re.IGNORECASE,
)
_YOU = re.compile(r"\b(?:you|your|yours|yourself)\b", re.IGNORECASE)

# Teasing or mocking (Dec 7 evening). In the Dec 6 runs, 73 to 92% of events
# were "mocked", mostly rivals' banter, which would sour every relationship
# in a story about rivals. The model still spots the jab; Python decides
# which it is from what the messages show around it: how it was said, how
# the target took it, and whether it hit a sore spot (the target's fears, or
# a private fact about them). Rivalry alone is not an edge.
_PLAYFUL = re.compile(
    r"\b(?:grin\w*|smirk\w*|laugh(?:s|ed|ing)?(?!\s+at\b)|chuckl\w*|giggl\w*|wink\w*|nudg\w*|elbows?|"
    r"bump\w*|jok(?:e|es|ed|ing|ingly)|kidding|teas\w*|playful\w*|haha\w*|lol|banter\w*|ribbing)\b",
    re.IGNORECASE,
)
_CUTTING = re.compile(
    r"\b(?:sneer\w*|scoff\w*|cold(?:ly)?|icy|flat(?:ly)?|snap(?:s|ped)?|spits?|contempt\w*|scorn\w*|"
    r"disgust\w*|cruel\w*|laugh(?:s|ed|ing)?\s+at|loud\s+enough\s+for|"
    r"in\s+front\s+of\s+(?:everyone|the\s+(?:team|cameras|scouts))|pathetic|loser|useless|worthless)\b",
    re.IGNORECASE,
)
_HURT = re.compile(
    r"\b(?:flinch\w*|stiffen\w*|winc\w*|jaw\s+(?:tightens|clenches|sets)|face\s+falls|goes\s+(?:quiet|still|pale)|"
    r"swallows\s+hard|stung|that's\s+not\s+funny|not\s+funny|shut\s+up|storms?\s+off)\b",
    re.IGNORECASE,
)
BANTER = {"teased", "mocked"}
# Error 11 (Dec 10, the open part): a line of praise or a cheer read as a
# jab (dec10n: Eric's "That goal today, Maddie. Come on, high five." came back
# as "Eric teased Maddie"). Praise with nothing in it that could cut (a
# question, a "but", sarcasm, a comparison, a "not") isn't banter.
_PRAISE = re.compile(
    r"\b(?:nice|great|good\s+(?:job|goal|pass|game|work|run|touch|save|one)|well\s+(?:done|played)|"
    r"congrat\w*|proud\s+of|high[\s-]five|fist[\s-]bump|amazing|incredible|beautiful|brilliant|awesome|"
    r"(?:killed|crushed|nailed)\s+it|what\s+a\s+(?:goal|pass|save|shot|game|run|finish)|"
    r"that\s+(?:goal|pass|save|shot|finish|assist)|love\s+(?:it|that)|thank\w*|you\s+earned\s+it)\b",
    re.IGNORECASE,
)
_COULD_CUT = re.compile(
    r"\?|\b(?:but|though|cute|sure|genius|obviously|wow|really|finally|for\s+once|than|not|never|just|even|"
    r"another|lucky|whatever|maybe|try|trying|slow|loser|princess|rookie|hero|babe|sweetheart|honey|"
    r"apparently|somehow|almost|barely|i\s+guess|(?:nice|good|great|kind|sweet)\s+of\s+you|show(?:ed|s)?\s+up)\b"
    r"|n['’]t\b",
    re.IGNORECASE,
)
# A verdict on someone's mistake (Eric, Dec 10). Live, dec10a: Bonnie's first
# touch bounced out of play, and Maddie, asked, put it down in front of
# everyone ("just loud enough to be noticed when she over-committed"); the
# model called that teasing, so nothing hurt. Python reads it as a put-down
# that matters when the user's narration shows the mistake, the words run
# down the play, and the target fears failing in public.
_MISPLAY = re.compile(
    r"\b(?:bounc\w*\s+(?:off|away)|out\s+of\s+play|miss(?:es|ed)|shank\w*|skies|skied|scuff\w*|fumbl\w*|"
    r"botch\w*|misplay\w*|mishit\w*|los(?:es|t)\s+the\s+ball|over\s+the\s+(?:bar|fence)|goes\s+wide|sails\s+wide|"
    r"gives\s+the\s+ball\s+away|trips\s+over)\b", re.IGNORECASE)
_PLAY = re.compile(
    r"\b(?:touch\w*|foot(?:ed)?|feet|finish\w*|pass(?:es|ed|ing)?|shot|shots|rep|reps|ball|header|sprint\w*|"
    r"deflection|drill)\b", re.IGNORECASE)
_RUN_DOWN = re.compile(
    r"\b(?:heav(?:y|ier)|loud|panic\w*|fluke|over-?commit\w*|sloppy|clums\w+|terrible|awful|ugly|embarrass\w*|"
    r"disaster|mess|messy|brick|garbage|trash|joke|pathetic|shaky|chok(?:e|es|ed)|deflection|bad|weak|slow)\b",
    re.IGNORECASE)
_ABOUT_THEM = re.compile(r"\b(?:she|her|he|his|him|that)\b", re.IGNORECASE)
_NOT_JUST_BEFORE = re.compile(r"(?:\b(?:not|never|isn['’]t|wasn['’]t|nothing)\b|n['’]t)\s+(?:\w+\s+)?$", re.IGNORECASE)
_FEARS_FAILING = re.compile(
    r"\b(?:fail\w*|second|los(?:e|ing)|weak\w*|embarrass\w*|humiliat\w*|overlooked|underestimated)\b", re.IGNORECASE)
# Who a contest's own reason says lost it ("Bonnie lost the rep to Eric").
_LOST = r"(?:lost|loses|missed|misses|failed|fails|fumbled|botched|misplayed|was\s+beaten|got\s+beaten|came\s+second|finished\s+second)\b"
_WON = r"(?:beat|beats|won|wins|outran|outpaced|outsprinted|edged)\b"
# perception.py deliveries that keep the words from the room.
PRIVATE_DELIVERIES = {"whisper", "text", "phone"}
# Older names (and near-misses) the model may still return: new type, and the
# least "matters" it implies. None drops the event (promises are memory.py's).
ALIASES = {
    "defended": ("helped", 1), "kept_secret": ("helped", 1),
    "shared_vulnerable": ("opened_up", 1), "confided": ("opened_up", 1),
    "teased_playfully": ("teased", 1),
    "insulted": ("mocked", 1), "threatened": ("mocked", 1),
    "humiliated_publicly": ("mocked", 2), "humiliated": ("mocked", 2),
    "excluded": ("rejected", 1),
    "broke_promise": ("betrayed", 1), "lied_caught": ("betrayed", 1),
    "betrayed_confidence": ("betrayed", 1), "cheated": ("betrayed", 1),
    "sabotaged": ("betrayed", 1),
    "cooperated": ("teamed_up", 1), "worked_together": ("teamed_up", 1),
    "kept_promise": (None, 0),
}
# Persuasion outcomes (agency.py): the persuaded character's view of the proposer.
PERSUASION = {
    "convinced": {"trust": 6, "respect": 3},
    "reluctant": {"respect": 2},
    "pressured": {"trust": -5, "tension": 10},
    "dug_in":    {"tension": 8},
}
# A promise memory.py settled, with evidence: the promisee's view of the promiser.
PROMISES = {
    "kept":   {"trust": 10},
    "broken": {"trust": -12, "warmth": -4},
}

WORDS = {
    "trust": {2: "trusts completely", 1: "trusts", -1: "doesn't trust", -2: "deeply distrusts"},
    "warmth": {2: "adores", 1: "likes", -1: "dislikes", -2: "can't stand"},
    "respect": {2: "rates very highly", 1: "respects", -1: "looks down on", -2: "has no respect for"},
    "attraction": {2: "is strongly drawn to", 1: "is attracted to", -1: "is put off by", -2: "is repelled by"},
}


def _same_event(event):
    """A key that matches the same event reported twice (teamed_up either way)."""
    people = (event["actor"], event["target"])
    if event["type"] in MUTUAL:
        people = tuple(sorted(people))
    return (*people, event["type"])


def band(value):
    """-100..100 to the -2..2 bands that prompts and agency use."""
    if value <= -60:
        return -2
    if value <= -20:
        return -1
    if value < 20:
        return 0
    if value < 60:
        return 1
    return 2


def _clamp(dim, value):
    low, high = RANGES[dim]
    return max(low, min(high, value))


def baseline(entry):
    """Starting values for one card relationship entry (None: no entry)."""
    values = {dim: 0 for dim in DIMENSIONS}
    if entry is None:
        return values
    for dim in BANDED:
        if dim in entry:
            values[dim] = BAND_CENTERS[entry[dim]]
    values["familiarity"] = entry.get("familiarity", DEFAULT_FAMILIARITY)
    values["tension"] = entry.get("tension", 0)
    return values


def empty_state():
    return {"day": 0, "messages": 0, "window_start": 0, "faded_at": 0, "pairs": {}, "log": []}


def _key(viewer, other):
    return f"{viewer}>{other}"


class Relationships:
    def __init__(self, characters, user, pace="normal", private_facts=()):
        """`private_facts` (story.json plot.fixed_facts): a fact with "keys"
        about a character ("Bonnie's right ankle") is a sore spot for them."""
        self.profiles = {profile["name"]: profile for profile in characters}
        self.viewers = list(self.profiles)
        self.user_name = user["name"]
        self.people = self.viewers + [self.user_name]
        # Other names a card's description gives ("Malik Warner, 22, ...",
        # 'Madison "Maddie" Carter, 21, ...'), for lines that call someone by
        # their surname ("Your keys are louder than my last touch, Warner").
        self.labels = {name: {name, name.split()[0]} for name in self.people}
        for name, profile in self.profiles.items():
            lead = re.match(r'\s*((?:[A-Z][\w\'-]*|"[^"]+")(?:\s+(?:[A-Z][\w\'-]*|"[^"]+")){0,3})\s*,',
                            str(profile.get("description") or ""))
            if lead and name.split()[0] in lead.group(1).replace('"', " ").split():
                self.labels[name] |= set(lead.group(1).replace('"', " ").split())
        self.pace = PACE.get(pace, 1.0)
        self.baselines, self.attraction_on = {}, set()
        for viewer, profile in self.profiles.items():
            cards = profile.get("relationships") or {}
            for other in self.people:
                if other == viewer:
                    continue
                entry = cards.get(other)
                self.baselines[(viewer, other)] = baseline(entry)
                if entry and "attraction" in entry:
                    self.attraction_on.add((viewer, other))
        self.sore_keys = {}
        for fact in private_facts or ():
            if isinstance(fact, dict) and fact.get("keys"):
                owner = re.search(r"\b([A-Z][\w-]*)['\u2019]s\b", str(fact.get("text") or ""))
                if owner and owner.group(1) in self.profiles:
                    self.sore_keys.setdefault(owner.group(1), []).extend(fact["keys"])
        self.state = empty_state()

    # ----- state -------------------------------------------------------------

    def reset(self):
        self.state = empty_state()

    def restore(self, state):
        self.state = copy.deepcopy(state) if state else empty_state()

    def snapshot(self):
        return copy.deepcopy(self.state)

    def _pair(self, viewer, other):
        return self.state["pairs"].setdefault(
            _key(viewer, other), {"delta": {}, "window": {}, "reasons": []}
        )

    def value(self, viewer, other, dim):
        base = self.baselines.get((viewer, other))
        if base is None:
            return 0
        pair = self.state["pairs"].get(_key(viewer, other), {})
        return _clamp(dim, base[dim] + pair.get("delta", {}).get(dim, 0))

    def band(self, viewer, other, dim):
        return band(self.value(viewer, other, dim))

    def tracks(self, viewer, other):
        return (viewer, other) in self.baselines

    # ----- arithmetic ----------------------------------------------------------

    def _change(self, viewer, other, dim, amount):
        """Apply one change with every cap. Returns what was actually applied."""
        if not amount or not self.tracks(viewer, other):
            return 0
        if dim == "attraction" and (viewer, other) not in self.attraction_on:
            return 0
        if dim == "familiarity" and amount < 0:
            return 0
        pair = self._pair(viewer, other)
        window = pair["window"].get(dim, 0)
        if dim != "tension":    # tension is short-term heat: it spikes, then fades
            amount = max(-WINDOW_CAP - window, min(WINDOW_CAP - window, amount))
        current = self.value(viewer, other, dim)
        target = _clamp(dim, current + amount)
        if dim in ("trust", "warmth", "attraction") and amount > 0:
            limit = max(
                self.baselines[(viewer, other)][dim],
                self.value(viewer, other, "familiarity") + LIKING_ABOVE_FAMILIARITY,
            )
            target = max(current, min(target, limit))
        applied = target - current
        if applied:
            pair["delta"][dim] = pair["delta"].get(dim, 0) + applied
            pair["window"][dim] = window + applied
        return applied

    def _apply(self, viewer, other, effects, factor, reason):
        changes = []
        for dim, base_amount in effects.items():
            scale = 1.0 if dim == "familiarity" else factor
            applied = self._change(viewer, other, dim, int(round(base_amount * scale)))
            if applied:
                changes.append({"viewer": viewer, "other": other, "dimension": dim, "change": applied})
        if reason and changes:
            reasons = self._pair(viewer, other)["reasons"]
            reasons.append(reason)
            del reasons[:-REASONS_KEPT]
        return changes

    def apply_event(self, event, witnesses=()):
        """Apply one validated event. Returns the changes made.

        An "ambiguous" event applies at AMBIGUOUS_SHARE and moves no
        witnesses. With "target_aware" False (the target didn't perceive
        it), only witnesses change: nobody gets to know someone through a
        remark they never heard."""
        actor, target, kind = event["actor"], event["target"], event["type"]
        ambiguous = bool(event.get("ambiguous"))
        factor = MATTERS[event["matters"]] * self.pace * (AMBIGUOUS_SHARE if ambiguous else 1.0)
        reason = self._reason(event)
        effects = EVENTS[kind]
        changes = []
        aware = event.get("target_aware", True)
        if target in self.profiles and aware:
            changes += self._apply(
                target, actor, {**effects, "familiarity": max(FAMILIARITY_PER_EVENT, effects.get("familiarity", 0))},
                factor, reason,
            )
        if actor in self.profiles and aware:
            if kind in MUTUAL:
                changes += self._apply(
                    actor, target, {**effects, "familiarity": FAMILIARITY_PER_EVENT}, factor, reason,
                )
            else:
                changes += self._apply(actor, target, {"familiarity": FAMILIARITY_PER_EVENT}, 1.0, None)
        if event["public"] and event["matters"] == 2 and not ambiguous:
            seen = {dim: amount for dim, amount in effects.items() if dim not in ("familiarity", "attraction")}
            for witness in witnesses:
                if witness in (actor, target) or witness not in self.profiles:
                    continue
                changes += self._apply(witness, actor, seen, factor * WITNESS_SHARE, reason)
        return changes

    def _reason(self, event):
        text = event.get("reason") or f"{event['actor']} {EVENT_HINTS[event['type']]} {event['target']}"
        return f"{text} (day {self.state['day'] + 1})"

    def apply_persuasion(self, outcomes):
        """`outcomes` from agency.py: [(name, proposer, outcome)]."""
        changes = []
        for name, proposer, outcome in outcomes:
            effects = PERSUASION.get(outcome)
            if effects and self.tracks(name, proposer):
                reason = {
                    "convinced": f"{proposer} won {name} over fairly",
                    "reluctant": f"{proposer} talked {name} round, against {name}'s first instinct",
                    "pressured": f"{name} felt worn down into agreeing with {proposer}",
                    "dug_in": f"{proposer} kept pushing {name} after a clear no",
                }[outcome]
                changes += self._apply(name, proposer, effects, self.pace, f"{reason} (day {self.state['day'] + 1})")
        return changes

    def apply_promises(self, resolved):
        """`resolved` from memory.py's report: {"status", "promiser",
        "participants"}. Each AI participant who was promised something
        changes their view of the one who promised it."""
        changes = []
        for item in resolved:
            promiser, effects = item.get("promiser"), PROMISES.get(item.get("status"))
            if not promiser or not effects:
                continue
            for name in item.get("participants") or []:
                if name != promiser and self.tracks(name, promiser):
                    reason = f"{promiser} {item['status']} a promise to {name} (day {self.state['day'] + 1})"
                    changes += self._apply(name, promiser, effects, self.pace, reason)
        return changes

    def advance(self, messages=0, days=0):
        """Move the clock: tension fades and the per-day caps reset."""
        state = self.state
        state["messages"] += messages
        fades = days
        while state["messages"] - state["faded_at"] >= FADE_MESSAGES:
            state["faded_at"] += FADE_MESSAGES
            fades += 1
        if days:
            state["faded_at"] = state["messages"]
        if fades:
            for viewer, other in self.baselines:
                if self.value(viewer, other, "tension") > 0:
                    pair = self._pair(viewer, other)
                    current = self.value(viewer, other, "tension")
                    pair["delta"]["tension"] = pair["delta"].get("tension", 0) - min(current, TENSION_FADE * fades)
        if days or state["messages"] - state["window_start"] >= WINDOW_MESSAGES:
            state["window_start"] = state["messages"]
            for pair in state["pairs"].values():
                pair["window"] = {}
        state["day"] += days

    # ----- the events call -----------------------------------------------------

    def detect_events(self, new_messages, earlier, present, ask):
        """Ask the model what happened between people in `new_messages`.
        Returns validated events."""
        system_prompt = self._events_system_prompt(present)
        prompt = (
            "EARLIER (context only; don't report events from here):\n"
            f"{render_messages(self._split_scene(earlier)) or '(nothing)'}\n\n"
            f"NEW MESSAGES (report events from these only):\n{render_messages(self._split_scene(new_messages))}"
        )
        try:
            data = json.loads(ask(system_prompt, prompt))
        except (json.JSONDecodeError, TypeError):
            return []
        events = data.get("events") if isinstance(data, dict) else None
        return self._validate(events if isinstance(events, list) else [])

    def _split_scene(self, entries):
        """The user's narration as its own SCENE entries. Under the user's
        name, the model credited the user with whatever it described:
        "*Maddie slips the ball inside and Bonnie scores*" from Eric became
        "Eric teamed_up Maddie", and Maddie's sprint win was never reported
        (Dec 6 replays, 3 of 3 each)."""
        result = []
        for entry in entries:
            if entry.get("speaker") != self.user_name:
                result.append(entry)
                continue
            for segment in entry["segments"]:
                speaker = SCENE if segment["type"] == "narration" else self.user_name
                if result and result[-1]["speaker"] == speaker and result[-1].get("split"):
                    result[-1]["segments"].append(segment)
                else:
                    result.append({"speaker": speaker, "segments": [segment], "split": True})
        return result

    def _validate(self, raw_events):
        names = {name.casefold(): name for name in self.people}
        events = []
        for item in raw_events:
            if not isinstance(item, dict):
                continue
            actor = names.get(str(item.get("actor", "")).strip().casefold())
            target = names.get(str(item.get("target", "")).strip().casefold())
            kind = str(item.get("type", "")).strip().lower().replace(" ", "_").replace("-", "_")
            least = 0
            if kind in ALIASES:
                kind, least = ALIASES[kind]
            if not actor or not target or actor == target or kind not in EVENTS:
                continue
            if _REQUEST.match(str(item.get("reason") or "")):
                # The model's own reason says it was a request ("Eric told
                # Bonnie to apologize"), which the rules say is no event. Seen
                # 10 of 10 as "helped" in the replay even with the rule stated.
                continue
            if kind == "beat_fairly":
                settled = self._who_won(actor, target, str(item.get("reason") or ""))
                if settled is None:
                    continue
                actor, target = settled
            events.append({
                "actor": actor,
                "target": target,
                "type": kind,
                "public": as_bool(item.get("public"), True),
                "matters": max(least, clamp_int(item.get("matters"), 0, 2, 1)),
                "reason": " ".join(str(item.get("reason") or "").split())[:120].rstrip(" .;"),
                "quote": " ".join(str(item.get("quote") or "").split())[:evidence.EVIDENCE_LIMIT].strip(" \"'*"),
                "ambiguous": as_bool(item.get("ambiguous"), False),
                "sore_spot": as_bool(item.get("sore_spot"), False),
                # Error 78: what the words are about ("the snacks Maddie bought").
                "about": " ".join(str(item.get("about") or "").split())[:80].rstrip(" ."),
            })
        return events[:MAX_EVENTS]

    def _who_won(self, actor, target, reason):
        """(winner, loser) of a "beat_fairly", by its own reason, or None
        when that only says its actor failed. Live, dec10a: "Bonnie
        beat_fairly Maddie - Bonnie lost the rep to Eric"; dec9e: "Bonnie
        lost control of the ball on her first touch"."""
        reason = " ".join(reason.split())
        first = re.escape(actor.split()[0])
        lost = re.match(rf"{first}\s+(?:\w+ly\s+)?{_LOST}(?P<rest>.*)", reason, re.IGNORECASE)
        if lost and not re.search(rf"\b(?:and|but|then)\b.*\b{_WON}", lost.group("rest"), re.IGNORECASE):
            for person in self.people:
                if person != actor and re.search(rf"\b(?:to|by|against|behind)\s+{re.escape(person.split()[0])}\b",
                                                 lost.group("rest"), re.IGNORECASE):
                    return person, actor
            return None
        if re.match(rf"{re.escape(target.split()[0])}\s+(?:\w+ly\s+)?{_WON}.*\b{first}\b", reason, re.IGNORECASE):
            return target, actor
        return actor, target

    def _verdicts(self, new_messages):
        """{(actor, target): the sentence} for each character's put-down of a
        mistake the user's narration has just shown (see _MISPLAY)."""
        found, failed = {}, set()
        for entry in new_messages:
            speaker = entry.get("speaker")
            for segment in entry.get("segments") or []:
                for sentence in split_sentences(segment.get("text") or ""):
                    if speaker == self.user_name:
                        if segment.get("type") == "narration" and _MISPLAY.search(sentence):
                            named = [name for name in self.viewers if evidence.names(sentence, name)]
                            if len(named) == 1 and any(_FEARS_FAILING.search(str(fear)) for fear in
                                                       self.profiles[named[0]].get("fears") or ()):
                                failed.add(named[0])
                        continue
                    if segment.get("type") != "dialogue" or speaker not in self.profiles or not _PLAY.search(sentence):
                        continue
                    if not any(not _NOT_JUST_BEFORE.search(sentence[:word.start()])
                               for word in _RUN_DOWN.finditer(sentence)):
                        continue
                    named = {name for name in self.people if evidence.names(sentence, name)}
                    for target in failed - {speaker}:
                        if target in named or (not named and _ABOUT_THEM.search(sentence)):
                            found.setdefault((speaker, target), sentence)
        return found

    # ----- Python's check of the model's events -----------------------------------

    def verify(self, events, new_messages, earlier=()):
        """Check the model's events against the new messages. Returns
        (kept, dropped). A kept event gains "evidence" (the sentence that
        shows it), "said_by" (whose message it is in), "narrated" (narration
        rather than speech), "why" (the reasons it is ambiguous, if any) and
        "ambiguous"; "public" turns False for a whisper or a text. Error 78
        (Eric, Dec 10): each also gains "addressed" (who the line answers)
        and "confidence" ("high", or "medium" when held at half strength);
        `earlier` (the messages before) says whose a subject is. A dropped
        event gains "why", a string. "_at" (the message's index in
        `new_messages`) is for process_batch, which removes it."""
        found = evidence.candidates(new_messages)
        kept, dropped = [], []
        verdicts = self._verdicts(new_messages)
        events = list(events)
        # One the model missed altogether.
        for (actor, target), sentence in verdicts.items():
            if not any((e["actor"], e["target"]) == (actor, target) and e["type"] in BANTER for e in events):
                events.append({"actor": actor, "target": target, "type": "mocked", "public": True, "matters": 1,
                               "reason": f"{actor} ran down {target}'s play after a mistake",
                               "quote": sentence, "ambiguous": False, "sore_spot": False})
        for event in events:
            event = dict(event)
            verdict = verdicts.get((event["actor"], event["target"])) if event["type"] in BANTER else None
            if verdict:
                # Python has the words, so the model's doubts don't count.
                event.update(quote=verdict, ambiguous=False, verdict=True)
            why = ["the model was unsure"] if event.get("ambiguous") else []
            quote = event.get("quote") or ""
            best, value = evidence.support(quote, found) if quote else (None, 0.0)
            by_quote = value >= evidence.WEAK
            if not by_quote and event.get("reason"):
                best, value = evidence.support(event["reason"], found)
                if quote and value >= evidence.WEAK:
                    why.append("its quote isn't in the messages (matched by its reason)")
            if value < evidence.WEAK:
                if quote:
                    dropped.append({**event, "why": "its quote isn't in the new messages"})
                    continue
                best = None
                why.append("no sentence found that shows it")
            elif value < evidence.STRONG:
                why.append("the words only partly match")
            if best is not None and event["type"] in TOGETHER and not best["narrated"] \
                    and best["speaker"] == event["actor"] and not _US.search(best["text"]):
                # Live, dec8f: Eric's "That's two halves, one assist each
                # way" became "Eric teamed_up Bonnie"; he only watched.
                dropped.append({**event, "why": f"{event['actor']} only remarks on it, without taking part"})
                continue
            if event["type"] == "teamed_up" and _AGAINST.search(event.get("reason") or ""):
                dropped.append({**event, "why": "its reason says they played against each other"})
                continue
            if best is not None and event["type"] == "teamed_up" and not best["narrated"] \
                    and best["speaker"] == event["actor"] and not _WE.search(best["text"]):
                dropped.append({**event, "why": f"{event['actor']} doesn't say they did it together"})
                continue
            if best is not None and event["type"] == "beat_fairly" and not best["narrated"]:
                # A win is shown, not claimed (live, dec10b: Malik, asked who
                # won the drill he watched, said "I'll take the win", and it
                # came back as "Malik beat_fairly Eric"). Contests come from
                # narration: the user's, or the characters' own.
                dropped.append({**event, "why": "a win claimed in speech, not one shown"})
                continue
            turned = re.match(rf"{re.escape(event['target'].split()[0])}\s+(?:\w+ly\s+)?{_LOST}",
                              event.get("reason") or "", re.IGNORECASE)   # the target lost it (_who_won)
            if event["type"] in OUTCOMES - {"teamed_up"} and not turned and _FAILED.search(event.get("reason") or ""):
                dropped.append({**event, "why": f"its reason says {event['actor']} failed"})
                continue
            if best is not None and event["type"] in BANTER and not best["narrated"]:
                other = self._called(best["text"], event)
                if other:
                    dropped.append({**event, "why": f"the line is said to {other}, not {event['target']}"})
                    continue
            # Error 78 (Eric, Dec 10): speaker, target and subject, each from
            # the text; "an incorrect relationship update is worse than a
            # missed update", so a conflict drops the event and a guess is
            # held at half strength.
            addressed = self._addressee(best, new_messages, earlier) if best is not None and not best["narrated"] else None
            owner = self._subject_owner(event, best, new_messages, earlier) if best is not None else None
            if owner:
                dropped.append({**event, "addressed": addressed or "",
                                "why": f"what it's about ({event['about']}) is {owner}'s, not {event['target']}'s"})
                continue
            if best is not None and not verdict and not best["narrated"] and event["type"] in BANTER | {"praised"} \
                    and not self._names_target(best["text"], event["target"]):
                if addressed and addressed not in (event["target"], event["actor"]) \
                        and not self._names_target(self._message_text(new_messages[best["index"]]), event["target"]):
                    # It answers someone else and never names the target: a
                    # guess at best, held at half strength.
                    why.append(f"the line answers {addressed}, and never names {event['target']}")
                elif not addressed:
                    why.append(f"the line doesn't say it's aimed at {event['target']}")
            if best is not None and event["type"] == "apologized" and not _SORRY.search(" ".join(
                    segment.get("text", "") for segment in new_messages[best["index"]]["segments"])):
                dropped.append({**event, "why": "no words of apology"})
                continue
            if best is not None and event["type"] in BANTER and not best["narrated"] \
                    and best["speaker"] != event["actor"]:
                # dec10c: Malik's own "You got three and I'm still debating…"
                # came back as "Eric teased Malik" (held at half strength).
                dropped.append({**event, "why": f"{best['speaker']} says it, not {event['actor']}"})
                continue
            if best is not None and event["type"] in BANTER and not best["narrated"] \
                    and _PRAISE.search(best["text"]) and not _COULD_CUT.search(best["text"]):
                dropped.append({**event, "why": "praise, with nothing in it that cuts"})
                continue
            if best is not None:
                why += self._sentence_doubts(event, best, quote if by_quote else "")
                narration = " ".join(segment.get("text", "") for segment in new_messages[best["index"]]["segments"]
                                     if segment.get("type") == "narration")
                record = new_messages[best["index"]].get("perception") or {}
                delivery = record.get("delivery")
                # With the message's delivery on record (perception.py), what
                # the words talk about doesn't make them private (live, dec8f:
                # "If you want your text notifications louder than our
                # footsteps" was a "private" mocking, said out loud).
                worded = evidence.is_private(best["text"]) if not record else False
                part = record.get("private") if isinstance(record.get("private"), dict) else None
                if part:
                    # Only part of the message was whispered (error 48): words
                    # from that part are private, heard only by the people they
                    # were whispered to; the rest was said out loud.
                    if best.get("segment") in set(part.get("segments") or ()):
                        event["public"] = False
                        event["_heard_by"] = [name for name in (best["speaker"], part.get("from"), *(part.get("to") or []))
                                               if name]
                    elif delivery in PRIVATE_DELIVERIES:
                        event["public"] = False
                elif worded or evidence.is_private(narration) or delivery in PRIVATE_DELIVERIES:
                    # A reply inside a whispered exchange is whispered back
                    # (perception.py), so it stays private (error 36).
                    event["public"] = False
                if event["type"] in BANTER:
                    why += self._settle_banter(event, best, new_messages)
            event.update({
                "evidence": evidence.clip(best["text"]) if best else "",
                "said_by": best["speaker"] if best else "",
                "narrated": bool(best and best["narrated"]),
                "addressed": addressed or "",
                "why": why,
                "ambiguous": bool(why),
                # high: nothing against it; medium: held at half strength.
                "confidence": "medium" if why else "high",
                "_at": best["index"] if best else None,
            })
            kept.append(event)
        return self._settle_clashes(kept, dropped)

    def _names_target(self, text, target):
        """Whether `text` names `target` (any of their labels)."""
        return any(re.search(rf"\b{re.escape(label)}\b", text or "", re.IGNORECASE)
                   for label in self.labels.get(target, {target}))

    @staticmethod
    def _message_text(message):
        return " ".join(segment.get("text", "") for segment in message.get("segments") or ())

    def _addressee(self, best, new_messages, earlier=()):
        """Who a spoken line answers (error 78): the person it names as an
        address (", Maddie." or "Maddie, ..."), else whoever spoke last
        before it, when that was one other person. None when unclear."""
        message = new_messages[best["index"]]
        text = self._message_text(message)
        for name in self.people:
            if name == best["speaker"]:
                continue
            for label in self.labels.get(name, {name}):
                word = re.escape(label)
                if re.search(rf"(?:^|[,;]\s*|[\"“]){word}\s*(?:[.!?,]|$)|(?:^|[\"“*]\s*){word}\s*,", text):
                    return name
        before = [*earlier, *new_messages[:best["index"]]]
        for entry in reversed(before):
            speaker = entry.get("speaker")
            if speaker and speaker != best["speaker"] and speaker in self.people:
                return speaker
            if speaker == best["speaker"]:
                continue
        return None

    def _subject_owner(self, event, best, new_messages, earlier=()):
        """Someone other than the target whose doing the event's subject is,
        when the line aims it at the target with "you" (error 78; live,
        dec10c: "acting like you own the stadium just because you bought
        snacks" came back as Bonnie teasing Malik; Maddie bought them).
        None when the subject is the target's, or can't be told."""
        about = event.get("about") or ""
        if not about or not _YOU.search(best["text"]) or event["type"] not in BANTER | {"praised"}:
            return None
        named = [name for name in self.people if self._names_target(about, name)]
        if named:
            others = [name for name in named if name not in (event["target"], event["actor"])]
            return others[0] if len(others) == 1 and event["target"] not in named else None
        wanted = {stem for stem in evidence.stems(about)} - {
            stem for name in self.people for label in self.labels.get(name, {name})
            for stem in evidence.stems(label)}
        if not wanted:
            return None
        before = [*earlier, *new_messages[:best["index"] + 1]]
        for entry in reversed(before):
            for segment in reversed(entry.get("segments") or []):
                text = segment.get("text", "")
                if not wanted <= evidence.stems(text) or text == best["text"] or best["text"] in text:
                    continue
                if segment.get("type") == "narration":
                    doers = [name for name in self.people if self._names_target(text, name)]
                    doer = doers[0] if len(doers) == 1 else None
                elif _SELF.search(text):
                    doer = entry.get("speaker")
                else:
                    doer = None
                if doer and doer not in (event["target"], event["actor"]):
                    return doer
                if doer:
                    return None
        return None

    def _called(self, text, event):
        """Someone else the line speaks to by name, when it says "you" and
        never names the target: "Your keys are louder than my last touch,
        Warner." (live, dec9e) was read as Maddie teasing Bonnie. Only a name
        said as an address counts (", Warner." or "Warner, ..."), not one the
        line is about ("staring at Maddie's feet")."""
        if not _YOU.search(text) or any(re.search(rf"\b{re.escape(label)}\b", text, re.IGNORECASE)
                                        for label in self.labels.get(event["target"], {event["target"]})):
            return None
        for name in self.people:
            if name in (event["actor"], event["target"]):
                continue
            for label in self.labels.get(name, {name}):
                word = re.escape(label)
                if re.search(rf"(?:^|[,;]\s*){word}\s*(?:[.!?,]|$)|^\W*{word}\s*,", text):
                    return name
        return None

    def _sentence_doubts(self, event, best, quote):
        """What the supporting sentence itself says against the reading."""
        actor, kind, text = event["actor"], event["type"], best["text"]
        doubts = []
        speaker = best["speaker"]
        if not best["narrated"]:
            if speaker != actor:
                doubts.append(f"{speaker} says it, not {actor}")
        else:
            shown = evidence.names(text, actor)
            if actor == self.user_name:
                # The user's narration describes the scene; the user did
                # something only if it names them or says "I" (Dec 6:
                # "Maddie slips the ball inside" was credited to Eric).
                shown = shown or (speaker == actor and bool(_SELF.search(text)))
            elif speaker == actor:
                shown = True    # a character's narration in their own message is about them
            if not shown:
                doubts.append(f"the narration doesn't show {actor} doing it")
        if quote and evidence.negation_left_out(quote, text):
            doubts.append("the quote leaves out a \"not\"")
        if kind in ACTS and evidence.is_question(text):
            doubts.append("it's a question")
        elif kind in ACTS and not best["narrated"] and evidence.is_proposal(text):
            doubts.append("it's a suggestion or request, not the act")
        return doubts

    def _settle_banter(self, event, best, new_messages):
        """Decide teased or mocked from what the messages show, changing
        `event` in place. Returns ambiguity reasons. See _PLAYFUL above.

        Edge: a hurt reaction from the target, or a sore spot, counts 2; a
        cutting delivery (a sneer, "in front of everyone") counts 1.
        Fun: the target taking it in good part counts 2; a grin or a laugh in
        the delivery, or a pair who get on, counts 1.
        - "mocked" with no edge at all is held as ambiguous (half strength),
          or read as teasing when there's fun.
        - "teased" is read as mocking only when the speaker's own words show
          an edge too (a sore spot, or a cutting delivery the target is
          stung by), and edge outweighs fun. The target looking stung alone
          keeps it teasing (error 37, Eric, Dec 8): praise or banter someone
          takes badly isn't a put-down.
        - "mocked" keeps the model's matters 2 only when it hits a sore spot
          or visibly stings in public; teasing never counts 2.
        - a verdict on a mistake just seen (_verdicts) is a sore spot, and
          as mocking it counts 2."""
        actor, target, kind = event["actor"], event["target"], event["type"]
        message = new_messages[best["index"]]
        delivery = " ".join([best["text"]] + [segment.get("text", "") for segment in message["segments"]
                                              if segment.get("type") == "narration"])
        reaction = []
        for later in new_messages[best["index"] + 1:]:
            for segment in later["segments"]:
                text = segment.get("text", "")
                if later.get("speaker") == target or (segment.get("type") == "narration"
                                                     and evidence.names(text, target)):
                    reaction.append(text)
        reaction = " ".join(reaction)
        verdict = bool(event.pop("verdict", False)) and event.get("public", True)
        sore = verdict or self._sore_spot(event, best["text"])
        hurt = bool(_HURT.search(reaction))
        cutting = bool(_CUTTING.search(delivery))
        edge = fun = 0
        signs = []
        for shown, weight, side, sign in (
            (hurt, 2, "edge", f"{target} is stung"),
            (sore, 2, "edge", f"a verdict on {target}'s mistake, out loud" if verdict else "it hits a sore spot"),
            (cutting, 1, "edge", "said with an edge"),
            (not hurt and bool(_PLAYFUL.search(reaction)), 2, "fun", f"{target} takes it in good part"),
            (not cutting and bool(_PLAYFUL.search(delivery)), 1, "fun", "said with a grin or a laugh"),
            (self.tracks(target, actor) and self.band(target, actor, "warmth") >= 1
             and self.value(target, actor, "tension") < 15, 1, "fun", f"{target} and {actor} get on"),
        ):
            if not shown:
                continue
            signs.append(sign)
            if side == "edge":
                edge += weight
            else:
                fun += weight
        event["signs"] = signs
        why = []
        if kind == "mocked":
            if not edge and fun:
                self._relabel(event, "teased")
                if fun < 2:
                    why.append("nothing shows an edge; read as teasing")
            elif not edge:
                why.append("nothing shows an edge")
            elif fun > edge:
                self._relabel(event, "teased")
                why.append("more fun than edge; read as teasing")
        elif (sore or (hurt and cutting)) and edge > fun:
            self._relabel(event, "mocked")
            if not hurt and not verdict:
                why.append("hits a sore spot; read as mocking")
        if event["type"] == "teased" or not (sore or (hurt and event.get("public", True))):
            event["matters"] = min(event["matters"], 1)
        else:
            event["matters"] = 2 if verdict else max(event["matters"], 1)
        return why

    @staticmethod
    def _relabel(event, kind):
        event["relabelled_from"] = event["type"]
        event["type"] = kind
        if event.get("reason"):
            event["reason"] += " (in fun)" if kind == "teased" else " (with an edge)"

    def _sore_spot(self, event, text):
        """Whether the words hit something the target fears or hides: the
        model says so, a key of a private fact about them is named ("your
        ankle"), or two content words of one of their fears are."""
        if event.get("sore_spot") and event["target"] in self.profiles:
            return True
        target = event["target"]
        if any(re.search(rf"(?<!\w){re.escape(key)}", text, re.IGNORECASE) for key in self.sore_keys.get(target, ())):
            return True
        names = set().union(*(evidence.stems(name) for name in self.people))
        words = evidence.stems(text) - names
        fears = (self.profiles.get(target) or {}).get("fears") or []
        return any(len(words & (evidence.stems(str(fear)) - names)) >= 2 for fear in fears)

    @staticmethod
    def _settle_clashes(kept, dropped):
        """Two clashing types for the same pair from the same words (teased
        and mocked): keep the first, marked ambiguous, and drop the other."""
        result = []
        for event in kept:
            clash = next((
                earlier for earlier in result
                if earlier["evidence"] and earlier["evidence"] == event["evidence"]
                and {earlier["actor"], earlier["target"]} == {event["actor"], event["target"]}
                and frozenset({earlier["type"], event["type"]}) in CLASHES
            ), None)
            if clash is None:
                result.append(event)
                continue
            clash["why"] = clash["why"] + [f"the same words were also read as {event['type']}"]
            clash["ambiguous"] = True
            dropped.append({**event, "why": f"the same words were already read as {clash['type']}"})
        return result, dropped

    def detect_outcomes(self, new_messages, earlier, ask):
        """Contest results and teamwork the user's narration describes, and
        the contest moments the characters' own narration shows between two
        of them (_outcomes_in_replies).

        The events call never reported them: in Dec 6 replays, "Maddie
        crosses half a stride ahead" (a sprint) and "Maddie slips the ball
        inside and Bonnie scores" gave no beat_fairly or teamed_up in 3 of 3,
        whatever the rules said; a long prompt about speech acts reads
        narration as background. This narrow call reads only that narration
        and got 14 of 14 sample lines right. It runs only when the user's
        narration names an AI character."""
        return self._outcomes_in_narration(new_messages, earlier, ask) + self._outcomes_in_replies(new_messages, ask)

    def _outcomes_in_narration(self, new_messages, earlier, ask):
        narration = " ".join(
            segment["text"] for entry in new_messages if entry.get("speaker") == self.user_name
            for segment in entry["segments"] if segment["type"] == "narration"
        )
        if not narration or not any(re.search(rf"\b{re.escape(name)}\b", narration) for name in self.viewers):
            return []
        # BEFORE: the message before, and what the user says along with the
        # narration ("Maddie by a hair. Bonnie, that's still your best
        # time"), which tells who "them" are.
        said = [{"speaker": self.user_name, "segments": [segment]} for entry in new_messages
                if entry.get("speaker") == self.user_name
                for segment in entry["segments"] if segment["type"] == "dialogue"]
        before = render_messages(self._split_scene(earlier[-1:]) + said) or "(nothing)"
        try:
            data = json.loads(ask(self._outcomes_system_prompt(), f"BEFORE:\n{before}\nNARRATION:\n{narration}"))
        except (json.JSONDecodeError, TypeError):
            return []
        raw = data.get("events") if isinstance(data, dict) else None
        # The user takes part only if the narration names them or says "I"
        # (dec8d: "Maddie gets the better start and crosses half a stride
        # ahead" came back as "Maddie beat_fairly Eric").
        user_in_it = evidence.names(narration, self.user_name) or bool(_SELF.search(narration))
        whole = " ".join([narration, *(segment["text"] for entry in said for segment in entry["segments"])])
        events = []
        for event in self._validate(raw if isinstance(raw, list) else []):
            # Only these types, and the actor must be named in the narration.
            if event["type"] not in OUTCOMES or not re.search(rf"\b{re.escape(event['actor'])}\b", narration):
                continue
            if self.user_name in (event["actor"], event["target"]) and not user_in_it:
                if event["actor"] == self.user_name:
                    continue
                # The other side is the one other person the message names
                # (live, dec8f: the sprint came back as "Maddie beat_fairly
                # Eric" 1 of 3, and was dropped, so the run had none).
                others = [name for name in self.viewers if name not in (event["actor"], self.user_name)
                          and re.search(rf"\b{re.escape(name.split()[0])}\b", whole)]
                if len(others) != 1:
                    continue
                # The reason names the new target too (live, dec9a and dec9b:
                # "Maddie beat_fairly Bonnie - Maddie beat Eric in a 60-metre
                # sprint" went into both moods and relationship histories).
                reason = re.sub(rf"\b{re.escape(self.user_name)}\b", others[0], event.get("reason") or "")
                event = {**event, "target": others[0], "reason": reason}
            events.append(self._narration_evidence(event, new_messages))
        return events

    def _outcomes_in_replies(self, new_messages, ask):
        """Contest moments in the AI characters' own narration: "*Bonnie beats
        Maddie to the loose ball*" (Dec 9, task 8d: only the plays the user
        narrated were counted, so a competition scene's replies gave banter
        and nothing else). Only a sentence with a contest word that names
        another character (a leading "She" or "He" is the speaker), and never
        the user's own result: a reply doesn't decide what the user does."""
        found = []
        for index, entry in enumerate(new_messages):
            speaker = entry.get("speaker")
            if speaker == self.user_name or speaker not in self.viewers:
                continue
            for segment in entry.get("segments") or []:
                if segment.get("type") != "narration":
                    continue
                for sentence in split_sentences(segment.get("text") or ""):
                    if not _CONTEST.search(sentence):
                        continue
                    text = _LEAD_PRONOUN.sub(f"{speaker} ", sentence, count=1)
                    named = {name for name in self.viewers if evidence.names(text, name)}
                    if len(named | {speaker}) >= 2:
                        found.append((index, speaker, sentence, text))
        if not found:
            return []
        lines = "\n".join(text for _, _, _, text in found)
        try:
            data = json.loads(ask(self._outcomes_system_prompt(), f"BEFORE:\n(nothing)\nNARRATION:\n{lines}"))
        except (json.JSONDecodeError, TypeError):
            return []
        raw = data.get("events") if isinstance(data, dict) else None
        events = []
        for event in self._validate(raw if isinstance(raw, list) else []):
            if event["type"] not in OUTCOMES or self.user_name in (event["actor"], event["target"]):
                continue
            # Both people in one of the sentences read.
            source = next((item for item in found if evidence.names(item[3], event["actor"])
                           and evidence.names(item[3], event["target"])), None)
            if source is None:
                continue
            index, speaker, sentence, _ = source
            why = ["the model was unsure"] if event.get("ambiguous") else []
            events.append({**event, "evidence": evidence.clip(sentence), "said_by": speaker, "narrated": True,
                           "why": why, "ambiguous": bool(why), "_at": index})
        return events

    def _narration_evidence(self, event, new_messages):
        """The user's narration sentence behind an outcome: the one naming
        the actor that best fits the reason. The outcomes call only reads
        that narration, so there is nothing else to check."""
        found = [candidate for candidate in evidence.candidates(new_messages)
                 if candidate["narrated"] and candidate["speaker"] == self.user_name]
        pool = [candidate for candidate in found if evidence.names(candidate["text"], event["actor"])] or found
        best, _ = evidence.support(event.get("reason") or event["actor"], pool)
        best = best or (pool[0] if pool else None)
        why = ["the model was unsure"] if event.get("ambiguous") else []
        return {**event, "evidence": evidence.clip(best["text"]) if best else "", "said_by": self.user_name,
                "narrated": True, "why": why, "ambiguous": bool(why), "_at": best["index"] if best else None}

    def _outcomes_system_prompt(self):
        return f"""You read one piece of narration from a sports story and list what it says happened between named people. You do not write story.

PEOPLE: {", ".join(self.people)}
TYPES:
- beat_fairly: actor and target were on OPPOSITE sides and target lost: a race, a duel, a drill, a place in the team
- teamed_up: actor and target were on the SAME side and made something work together: one passes and the other scores, a give-and-go, a trick they both land
- impressed: actor made a standout play that target saw up close

Only what the NARRATION says happened, between two PEOPLE. Use BEFORE only to tell who "they" or "them" are. Plans, orders, line-ups and what someone asks for are not events: being put on the same team is not teamed_up until they pull off a play. Most narration has none.
"reason": what happened, in at most 12 words, with names, past tense.
Return JSON only: {{"events": [{{"actor": "Name", "target": "Name", "type": "beat_fairly", "reason": "..."}}]}} or {{"events": []}}"""

    def process_batch(self, new_messages, earlier, present, ask, ask_outcomes=None, perceived_by=None):
        """Label, check and apply one batch's events, then move the clock.

        The model reads (detect_outcomes, if `ask_outcomes` is given, then
        detect_events); Python checks (verify) and applies. `present` is who
        perceives the scene (presence.py); `perceived_by(message)`, if
        given, says who perceived one message, so someone who walked in
        halfway only witnesses what came after: a list of names, or
        perception.py's {name: level}, where narrated evidence is witnessed
        by the people who saw it ("full", "saw") and spoken evidence by the
        people who heard it ("full", "heard"). Returns {"events": [...],
        "changes": [...], "dropped": [...]}."""
        events = self.detect_outcomes(new_messages, earlier, ask_outcomes) if ask_outcomes else []
        read = self.detect_events(new_messages, earlier[-CONTEXT_MESSAGES:], present, ask)
        checked, dropped = self.verify(read, new_messages, earlier[-CONTEXT_MESSAGES:])
        seen = {_same_event(event) for event in events}
        for event in checked:
            if _same_event(event) not in seen:
                seen.add(_same_event(event))
                events.append(event)
        events = events[:MAX_EVENTS]
        changes, gone = [], []
        for event in events:
            at = event.pop("_at", None)
            heard_by = event.pop("_heard_by", None)
            seen_by = list(present or [])
            if perceived_by is not None and at is not None:
                message = new_messages[at]
                found = perceived_by(message)
                if isinstance(found, dict):
                    wanted = ("full", "saw") if event.get("narrated") else ("full", "heard")
                    found = [name for name, level in found.items() if level in wanted]
                seen_by = list(dict.fromkeys([*found, message.get("speaker")]))
            seen_by = [name for name in seen_by if name]
            if heard_by:
                # Words from a whispered part: only the people it was whispered to.
                seen_by = [name for name in seen_by if name in heard_by] or list(heard_by)
            # Nobody listed means we can't tell: assume the target was there.
            event["target_aware"] = not seen_by or event["target"] not in self.profiles or event["target"] in seen_by
            if present and event["target"] in self.profiles and event["target"] not in present \
                    and event["target"] not in seen_by and not event.get("narrated") and event["type"] != "betrayed":
                # Error 77/78 (Eric, Dec 10): words about someone who isn't
                # there, and didn't hear them, aren't aimed at them ("saying
                # something about someone who isn't there is not an event",
                # the model's own rule). Live, dec10h: "Maddie mocked Malik",
                # upstairs with his door shut. Someone in the next room who
                # heard it still counts (Maddie in the kitchen, same run).
                gone.append(event)
                dropped.append({**event, "why": f"said about {event['target']}, who isn't here"})
                continue
            witnesses = [name for name in seen_by if name in self.profiles]
            made = self.apply_event(event, witnesses)
            changes += made
            # Where in the thread it happened (the message's position, which
            # undo and forks keep): the scene review finds a scene's events
            # by it, for the feelings they leave (feelings.py).
            self._log(event, made, None if at is None else len(earlier) + at)
        for event in dropped:
            event.pop("_at", None)
            event.pop("_heard_by", None)
        self.advance(messages=len(new_messages))
        events = [event for event in events if not any(event is other for other in gone)]
        return {"events": events, "changes": changes, "dropped": dropped}

    def _log(self, event, changes, index=None):
        log = self.state.setdefault("log", [])
        log.append({
            "day": self.state["day"] + 1,
            "actor": event["actor"], "target": event["target"], "type": event["type"],
            "matters": event["matters"], "public": event["public"],
            "ambiguous": bool(event.get("ambiguous")), "why": list(event.get("why") or []),
            "evidence": event.get("evidence", ""), "said_by": event.get("said_by", ""),
            "narrated": bool(event.get("narrated")),
            "relabelled_from": event.get("relabelled_from", ""), "signs": list(event.get("signs") or []),
            "reason": event.get("reason", ""), "target_aware": event.get("target_aware", True),
            "changed": len(changes), "index": index,
        })
        del log[:-LOG_KEPT]

    def recent_events(self, name=None, limit=8):
        """The newest checked events (involving `name`, if given), oldest first."""
        log = self.state.get("log") or []
        if name:
            log = [item for item in log if name in (item["actor"], item["target"])]
        return log[-limit:]

    @staticmethod
    def describe_event(item):
        """One line for a logged or reported event."""
        text = f"day {item['day']}: " if item.get("day") else ""
        text += f"{item['actor']} {item['type']} {item['target']} (matters {item['matters']}"
        text += ", public" if item.get("public") else ", private"
        if item.get("target_aware") is False:
            text += f", behind {item['target']}'s back"
        text += ")"
        if item.get("evidence"):
            source = item.get("said_by") or "?"
            if item.get("narrated"):
                source += "'s narration"
            text += f' - "{item["evidence"]}" ({source})'
        elif item.get("reason"):
            text += f" - {item['reason']}"
        if item.get("relabelled_from"):
            text += f"; the model said {item['relabelled_from']}"
        if item.get("signs"):
            text += f"; signs: {', '.join(item['signs'])}"
        if item.get("ambiguous"):
            text += f"; ambiguous: {'; '.join(item.get('why') or []) or 'yes'}"
        return text

    def _events_system_prompt(self, present):
        catalog = "\n".join(f"- {kind}: {hint}" for kind, hint in EVENT_HINTS.items())
        cast = []
        for name, profile in self.profiles.items():
            cares = "; ".join(profile.get("values", [])[:2]) or "not stated"
            fears = "; ".join(profile.get("fears", [])[:2]) or "not stated"
            cast.append(f"- {name}: cares about {cares}. Fears {fears}.")
        here = ", ".join(present) if present else "unknown"
        return f"""You label what happened between people in a story, for a relationship tracker. You do not write story.

PEOPLE: {", ".join(self.people)} ({self.user_name} is played by the user)
AI CHARACTERS (what each cares about and fears):
{chr(10).join(cast)}
PRESENT IN THE SCENE: {here}

EVENT TYPES (actor does this to target):
{catalog}

RULES:
- Report only things that clearly happen in the NEW MESSAGES, between two people from PEOPLE. Ignore people not listed.
- Ordinary chat, small talk and plain disagreement are not events. Most batches have 0 to 2 events.
- Saying something is not doing it: a request, an order, a suggestion, a question, or reading out a fact or a number is not an event by itself. "Eric asked Bonnie to apologize" is no event; Bonnie apologizing is. (What SCENE lines say happened did happen.)
- "mocked" needs a real edge: scorn, a put-down meant to sting. Blunt honesty, coaching or a neutral remark is not mocking. Trash talk and banter between rivals or teammates, the everyday back-and-forth of people who compete, is "teased", or no event at all. If you can't tell teasing from mocking, choose "teased" and set "ambiguous": true.
- Actions in narration count: who wins a race, sets up a goal or combines on a play is often only in narration. {SCENE} lines describe what happens; the people they name are the actors ({self.user_name} only if named there).
- Competing: winning a race, a duel or a spot against someone is "beat_fairly" (winner to loser). Setting up a teammate's goal, or two people pulling off a play together, is "teamed_up". A standout play someone sees up close is "impressed".
- Pick the closest type from the list. If none fits well, it is not an event.
- One event per action. If two people trade insults, that is two events, one each way. "teamed_up" counts both ways already: report it once.
- Judge an action by what the actor actually said or did, not by how others took it. Praising one person can be a jab at another: report each separately.
- Something a character only thinks, or says about someone who isn't there, is not an event (unless it's a betrayal of a confidence).
- "matters": how much it matters to the target, judged by what the target cares about and fears: 0 shrugs it off, 1 normal, 2 cuts deep or means a lot. Use 2 rarely: only 2 changes how onlookers see the actor.
- "quote": the exact words from the NEW MESSAGES that show it, copied, at most 15 words.
- "ambiguous": true if those words could fairly be read another way (joking or serious, teasing or mocking, sarcasm); otherwise false.
- "sore_spot" (teased and mocked only): true if the words touch something the target fears or hides; otherwise false.
- "reason": what happened, in at most 12 words, with names, past tense.
- "target": who the words or the act are aimed at: who is spoken to, or who it is done to. Someone only talked about is not the target.
- "about": what the words or the act are about, in a few words, with whose it is if it says ("the snacks Maddie bought", "Bonnie's pass").

Return JSON only:
{{"events": [{{"actor": "Maddie", "target": "Bonnie", "type": "teamed_up", "matters": 1, "quote": "Maddie threads it through and Bonnie finishes", "ambiguous": false, "about": "the through ball", "reason": "Maddie set up Bonnie's goal with a through ball"}}, {{"actor": "Bonnie", "target": "Maddie", "type": "teased", "matters": 1, "quote": "Nice of you to finally show up", "ambiguous": true, "sore_spot": false, "about": "Maddie being late", "reason": "Bonnie joked that Maddie was late"}}]}}
(The names and events above only show the format: report what the NEW MESSAGES show.)
If nothing relationship-relevant happened: {{"events": []}}"""

    # ----- words for prompts and commands ----------------------------------------

    def describe_view(self, viewer, other):
        parts = []
        for dim in BANDED:
            if dim == "attraction" and (viewer, other) not in self.attraction_on:
                continue
            words = WORDS[dim].get(self.band(viewer, other, dim))
            if words:
                parts.append(words)
        familiarity = self.value(viewer, other, "familiarity")
        if familiarity < 15:
            parts.append("barely knows")
        elif familiarity >= 80:
            parts.append("knows inside out")
        text = ", ".join(parts) if parts else "neutral about"
        tension = self.value(viewer, other, "tension")
        if tension >= 60:
            text += "; furious right now"
        elif tension >= 30:
            text += "; tense right now"
        elif tension >= 15:
            text += "; a little on edge"
        lately = self._lately(viewer, other)
        if lately:
            text += f"; {lately}"
        shifts = self._shifts(viewer, other)
        if shifts:
            text += f" ({shifts} than at the start)"
        return text

    def _lately(self, viewer, other):
        """How the view moved in this in-story day, so a change shows in the
        prompt before it's big enough to change a band (a +8 of trust alone
        changed no words before)."""
        window = self.state["pairs"].get(_key(viewer, other), {}).get("window", {})
        found = []
        liking = window.get("warmth", 0) + window.get("trust", 0)
        if liking >= LATELY_SHIFT:
            found.append("warming to them lately")
        elif liking <= -LATELY_SHIFT:
            found.append("cooling on them lately")
        respect = window.get("respect", 0)
        if respect >= LATELY_SHIFT:
            found.append("more impressed by them lately")
        elif respect <= -LATELY_SHIFT:
            found.append("less impressed by them lately")
        return ", ".join(found)

    def _shifts(self, viewer, other):
        words = {"trust": ("more trusting", "less trusting"),
                 "warmth": ("warmer", "cooler"),
                 "respect": ("more respectful", "less respectful")}
        found = []
        for dim, (up, down) in words.items():
            start = band(self.baselines[(viewer, other)][dim])
            now = self.band(viewer, other, dim)
            if now != start:
                found.append(up if now > start else down)
        return ", ".join(found)

    def reasons(self, viewer, other):
        return list(self.state["pairs"].get(_key(viewer, other), {}).get("reasons", []))

    def feelings_block(self, viewer, others):
        """Prompt block: the viewer's current feelings toward `others`."""
        lines = []
        for other in others:
            if not self.tracks(viewer, other):
                continue
            line = f"- {other}: {self.describe_view(viewer, other)}."
            recent = self.reasons(viewer, other)
            if recent:
                line += " Recently: " + "; ".join(recent) + "."
            lines.append(line)
        if not lines:
            return ""
        return (
            f"{viewer.upper()}'S FEELINGS RIGHT NOW (let them shape tone and choices; "
            "show them through behaviour, never name them):\n" + "\n".join(lines)
        )

    def router_note(self, eligible, present):
        """Tension the router should know about: who is likely to speak up."""
        lines = []
        for viewer in eligible:
            for other in present:
                if other != viewer and self.tracks(viewer, other):
                    tension = self.value(viewer, other, "tension")
                    if tension >= 30:
                        heat = "furious with" if tension >= 60 else "tense with"
                        lines.append(f"{viewer} is {heat} {other}")
        if not lines:
            return ""
        return ("TENSION RIGHT NOW (a character with tension toward someone present is "
                "likely to speak up or push back): " + "; ".join(lines) + ".")

    def describe(self, name=None):
        """Readable matrix for /relationships."""
        viewers = [name] if name else self.viewers
        out = []
        for viewer in viewers:
            out.append(f"{viewer}:")
            for other in self.people:
                if other == viewer or not self.tracks(viewer, other):
                    continue
                numbers = ", ".join(
                    f"{dim} {self.value(viewer, other, dim):+d}" if dim in BANDED
                    else f"{dim} {self.value(viewer, other, dim)}"
                    for dim in DIMENSIONS
                    if dim != "attraction" or (viewer, other) in self.attraction_on
                )
                out.append(f"  -> {other}: {self.describe_view(viewer, other)}")
                out.append(f"     {numbers}")
                for reason in self.reasons(viewer, other):
                    out.append(f"     - {reason}")
        recent = self.recent_events(name)
        if recent:
            out.append("Recent events, as checked (newest last):")
            out += [f"  - {self.describe_event(item)}" for item in recent]
        return "\n".join(out)
