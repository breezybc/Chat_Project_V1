"""Character agency: proposals, positions and persuasion.

The user's speech and narration suggest a direction; each AI character decides
for themselves whether to go along. For every user message:

1. A DECISION CHECK call looks for a proposal that other characters must choose
   to go along with ("let's move to another city tomorrow", "*we all head to
   the harbour*") and rates how significant it is.
2. Routine proposals are simply accepted. For significant or major ones, a
   DECISION EVALUATION call rates how well the proposal fits each affected
   character's motives, and Python turns that, their trust in the proposer and
   their temperament into a resistance level:

   none    agrees.
   low     hesitates; easily reconsidered, or won over by a compromise.
   medium  opposes; needs a convincing argument.
   high    firmly refuses; it conflicts with a value or hard line, so ordinary
           persuasion doesn't work in the short term.

3. Later messages that argue about an open decision are rated for argument
   strength (0-2), which lowers the resistance level. Low and medium positions
   become firm after MAX_ATTEMPTS unsuccessful attempts; high is firm at once.
4. Every position softens one level as circumstances change or time passes:
   SOFTEN_AFTER_MESSAGES messages, or SOFTEN_AFTER_DAYS in-story days.

The resulting stance is handed to the character as something to play out in
their own voice. The model only rates; the arithmetic lives here, so it stays
predictable and testable.

The whole state is a plain dict, saved with every message like the scene
state, so undo, retry and fork restore it exactly.
"""

import copy
import json
import re

from llm_client import generate_agency_response
from text_utils import as_bool, clamp_int, key_words, split_sentences


SIGNIFICANCE_COST = {"routine": 0, "significant": 1, "major": 2}
# A proposal whose own summary skips a duty or breaks a rule is at least
# "significant" ("skip practice", "miss the lift", "break curfew").
_DUTY_SKIPPED = re.compile(
    r"\b(?:skip\w*|miss(?:es|ed|ing)?|ditch\w*|blow\w*\s+off|bail\w*\s+on)\s+(?:[\w'’-]+\s+){0,3}?"
    r"(?:practice|training|lift|workout|session|class|lecture|lab|clinical|work|shift|meeting|curfew)s?\b"
    r"|\b(?:break\w*|broke|ignor\w*)\s+(?:[\w'’-]+\s+){0,2}?(?:curfew|rule)s?\b"
    r"|\bstay\w*\s+out\s+all\s+night\b",
    re.IGNORECASE,
)
# Someone in charge has already decided it (task 8d, Dec 8): "Coach is
# grading you two together", "Volta needs both of you to land it", "Coach's
# roommate rule puts Bonnie and Maddie in one room". <who> is checked in
# _passed_on: not the user, not a main character, not a pronoun.
_DECIDED_BY = re.compile(
    # A name, or someone in charge by what they are (live, dec8f: "The brand
    # wants a joint skills video and will only use takes where both of them
    # land the trick" was read as Eric's proposal).
    r"(?P<who>\b[A-Z][\w'’-]*(?:\s+[A-Z][\w'’-]*)?|"
    r"\b[Tt]he\s+(?:brand|sponsor|coach|coaches|coaching\s+staff|staff|school|university|league|conference|"
    r"program|club|team|network|producers?|director|crew|athletic\s+department|NCAA|federation|referee|ref))"
    r"(?:['’]s(?:\s+[\w-]+){0,2}?\s+(?:rule|rules|call|orders?|decision|plan|line-?up|terms|policy|contract|schedule))?"
    r"\s+(?:wants?|needs?|requires?|(?:has\s+|have\s+)?decided|decides|"
    r"is\s+(?:making|having|putting|grading|pairing|splitting|starting|benching|moving)|"
    r"makes|made|puts?|assigns?|assigned|grades?|pairs?|paired|splits?|split|says?|said|tells?|told|"
    r"orders?|ordered|insists?|insisted|lines?\s+(?:them|us|you|\w+\s+and\s+\w+)\s+up|lined\s+\w+\s+up|"
    r"will\s+only|only\s+(?:uses?|wants?|takes?))\b"
)
# A set obligation, said in the user's narration as a fact of the world: "at
# the break she has to hand it to Maddie". In speech, "you have to" is the
# user pushing, so it doesn't count there.
_OBLIGED = re.compile(
    r"\b(?:has|have|had)\s+to\b|\bmust\b|\b(?:is|are|was|were)\s+(?:supposed|required|due|set|scheduled)\s+to\b",
    re.IGNORECASE,
)
_NOT_SOMEONE = {
    "i", "we", "you", "they", "he", "she", "it", "everyone", "everybody", "nobody", "somebody", "someone",
    "then", "and", "but", "so", "now", "okay", "ok", "hey", "look", "listen", "idea", "this", "that",
    "there", "here", "who", "what", "which", "maybe", "just", "if", "when", "after", "before",
}

TEMPERAMENT_SHIFT = {"easygoing": 1, "steady": 0, "stubborn": -1}
TEMPERAMENTS = tuple(TEMPERAMENT_SHIFT)
LEVEL_NAMES = ("none", "low", "medium", "high")

# Unsuccessful attempts to persuade a low or medium position before it turns firm.
MAX_ATTEMPTS = 2
# A position softens one level after this many messages without a change ...
SOFTEN_AFTER_MESSAGES = 20
# ... or once the story has skipped ahead this many days.
SOFTEN_AFTER_DAYS = 3
# Older open decisions lapse beyond this many.
MAX_OPEN_DECISIONS = 5
# Messages of recent story shown to the decision calls.
TRANSCRIPT_MESSAGES = 12

DETECT_TOKENS = 300
EVALUATE_TOKENS = 600

STANCE_AGREE = "agree"
STANCE_RELUCTANT = "reluctantly accept"
STANCE_NEGOTIATE = "negotiate"
STANCE_REFUSE = "refuse"
STANCE_FIRM = "firmly refuse"


def empty_state():
    return {"next_id": 1, "decisions": []}


def initial_level(motive_fit, trust, significance, temperament="steady", crosses_hard_line=False):
    """Resistance level (0-3) for a character's first reaction to a proposal."""
    if crosses_hard_line:
        return 3
    score = (
        2 * motive_fit
        + trust
        - 2 * SIGNIFICANCE_COST.get(significance, 1)
        + TEMPERAMENT_SHIFT.get(temperament, 0)
    )
    if score >= 1:
        return 0
    if score == 0:
        return 1
    if score >= -3:
        return 2
    return 3


def new_position(level, *, index, concern="", condition="", motive_fit=0):
    return {
        "level": level,
        "initial": level,
        "accepted": STANCE_AGREE if level == 0 else None,
        "attempts": 0,
        "locked": level == 3,
        "since": index,
        "days": 0,
        "concern": concern,
        "condition": condition,
        "motive_fit": motive_fit,
        "touched_turn": None,   # the turn this position was last formed or argued
    }


def stance(position):
    level = position["level"]
    if level == 0:
        return position.get("accepted") or STANCE_AGREE
    if position["locked"] or level == 3:
        return STANCE_FIRM
    return STANCE_REFUSE if level == 2 else STANCE_NEGOTIATE


def _subject_stems(summary):
    """Meaningful words of a decision summary, cut to five letters, leaving
    out names (capitalised), which say who, not what."""
    words = {word for word in re.findall(r"[A-Za-z0-9'-]+", summary) if not word[0].isupper()}
    return {word[:5] for word in key_words(" ".join(words))}


def _passed_on(summary, segments, user_name, characters):
    """Whether a proposal only passes on what someone in charge has already
    decided, or what the world already requires: a part of the user's
    message that names that (a coach's call, a sponsor's terms, a rule, or
    in narration "she has to hand it to Maddie") has a sentence sharing at
    least two meaningful words with the summary (all of them, for a
    one-word one).

    Task 8d, Dec 7 and 8: the decision check read "*at the break she has to
    hand it to Maddie*" as "Eric instructs Bonnie to hand over her
    captain's armband" (significant) and both refused, though the prompt
    says a coach's line-up or a sponsor's terms, passed on, isn't the
    user's proposal. What the user adds to it still is."""
    wanted = _subject_stems(summary)
    if not wanted:
        return False
    need = min(2, len(wanted))
    people = {name.casefold() for name in [user_name, *characters] if name}
    people |= {name.split()[0].casefold() for name in [user_name, *characters] if name and name.split()}
    for segment in segments or []:
        for sentence in split_sentences(segment.get("text", "")):
            decided = any(
                match.group("who").casefold().startswith("the ")
                or match.group("who").split()[0].casefold() not in _NOT_SOMEONE | people
                for match in _DECIDED_BY.finditer(sentence)
            )
            obliged = segment.get("type") == "narration" and bool(_OBLIGED.search(sentence))
            if (decided or obliged) and len(wanted & _subject_stems(sentence)) >= need:
                return True
    return False


def _same_subject(a, b):
    """Whether two decision summaries share a meaningful word ("invite them
    to the bonfire" and "skip curfew for the bonfire")."""
    return bool(_subject_stems(a) & _subject_stems(b))


# Words that say what kind of request a summary or a condition is, or fill
# it out, rather than what it's about.
COMPROMISE_TURNS = 3
# A character's words that may put a plan to the others (task 10).
_PLAN_CUE = re.compile(
    r"\b(?:let's|lets|we should|we could|you should|you two should|wanna|want to|how about|what about|"
    r"why don't|come with|join me|help me|can you|could you|will you|would you|you in\b|are you in|"
    r"bet you|i dare you|race you|swap|trade|deal\?|meet me)\b", re.IGNORECASE)
_GROUP = re.compile(r"\b(?:you two|you guys|both of you|y'all|everyone|everybody|guys)\b", re.IGNORECASE)


# A plan for "us" (live, dec9b: Maddie to Bonnie, "let's go find a spot where
# the cameras can't see us argue about stats", with no name in it).
_WE_PLAN = re.compile(
    r"\b(?:let's|lets|we should|we could|we can|we gotta|we've got to|we need to|shall we|why don't we|"
    r"how about we|what if we)\b", re.IGNORECASE)


def proposes_to_others(segments, others, user=None):
    """Python's pre-check for process_character_message: a proposal cue in
    the speaker's words, and a name of another character present (or the
    group) in the same words; or a plan for "us" in a sentence that doesn't
    name the user (`user`), with another character there. The decision
    check then reads who it is for."""
    spoken = " ".join(s.get("text", "") for s in segments if s.get("type") == "dialogue")
    if user and others:
        first = re.escape(user.split()[0])
        for sentence in re.split(r"(?<=[.!?])\s+", spoken):
            if _WE_PLAN.search(sentence) and not re.search(rf"(?<!\w){first}(?!\w)", sentence, re.IGNORECASE):
                return True
    if not _PLAN_CUE.search(spoken):
        return False
    if _GROUP.search(spoken) and others:
        return True
    return any(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", spoken) for name in others)

# A question that asks someone to do something, not what they think.
_REQUEST_START = re.compile(
    r"^(?:can|could|will|would|wanna|want to|do you want|should we|shall we|how about|what about|"
    r"why don't|why not|let's|please|you in|are you in|who's in|up for|"
    r"(?:do )?(?:you two |you guys |you )?(?:need|want))\b", re.IGNORECASE)
# Openings of a question about facts or opinions.
_OPINION_START = re.compile(
    r"^(?:is|isn't|are|aren't|was|wasn't|were|do|does|did|don't|doesn't|have|has|had|what|who|"
    r"whose|when|where|which|why|how|right|really|seriously|maybe|fair|you think|think|"
    r"don't you think|isn't it|ever|any)\b", re.IGNORECASE)
# A remark about something worth hearing or knowing, not a request.
_REMARK = re.compile(
    r"\b(?:should|gotta|got to|need to|have to|must) (?:hear|know|see|have seen|have heard)\b"
    r"(?! (?:it|this) through)", re.IGNORECASE)


def _decides_for_others(narration, names):
    """Narration that has an AI character (or "we", "everyone") agree, go
    along or move ("*Alex agrees to come*", "*we all leave*")."""
    who = r"\b(?:we|everyone|they|" + "|".join(re.escape(n) for n in names if n) + r")\b"
    return bool(re.search(who + r"[^.!?]*\b(?:agree|follow|come|go|goes|went|leave|join|decide|nod|accept|"
                          r"say yes|says yes|head|walk|drive|skip)", narration or "", re.IGNORECASE))


def _only_remarks(spoken, names):
    """True when every sentence spoken is a remark ("you two should hear
    what…") or a question asking for information or an opinion, with no
    request among them."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", spoken or "") if s.strip()]
    if not sentences:
        return False
    lead = re.compile(r"^(?:(?:hey|so|and|but|ok(?:ay)?|look|well|come on|man|guys|you two|"
                      + "|".join(re.escape(n) for n in names if n) + r")\b[,\s]*)+", re.IGNORECASE)
    for sentence in sentences:
        body = lead.sub("", sentence).strip(" ,")
        # "Bonnie, be honest: was that better than yours?" (live, dec9e)
        body = re.sub(r"^(?:settle (?:it|this)|be honest|honestly|tell (?:me|us)|admit it|real talk)\s*[:,—–-]\s*",
                      "", body, flags=re.IGNORECASE) or body
        if re.fullmatch(r"(?:settle (?:it|this)|be honest|tell (?:me|us)|admit it|real talk)[.!]?", body, re.IGNORECASE):
            continue          # asks for a verdict, said before the question
        if _REQUEST_START.match(body):
            return False
        if sentence.endswith("?"):
            if _OPINION_START.match(body) or len(body.split()) <= 3:
                continue
            return False
        if _REMARK.search(body) and not re.search(r"\b(?:let's|we should|come|go|skip|meet)\b", body, re.IGNORECASE):
            continue
        if re.match(r"(?:the|a|an|he|she|it|it's|they|that|that's|this|there|i|i'm|i've|my|his|her|their|"
                    + "|".join(re.escape(n) for n in names if n) + r")\b", body, re.IGNORECASE) \
                and not re.search(r"\b(?:you|let's|we)\b", body, re.IGNORECASE):
            continue          # a plain statement about the world
        return False
    return True

# Words that offer a deal or a softer version rather than a new request.
_COMPROMISE_CUE = re.compile(
    r"\b(?:favou?r|instead|how about|what if|compromise|deal|meet (?:you|me) halfway|"
    r"moves? to|moved to|push(?:ed)? (?:it|that|your \w+) to|cleared it|in exchange|"
    r"i'?ll (?:cover|owe|make it up)|owes? you)\b", re.IGNORECASE)

_FILLER_WORDS = {
    "proposes", "propose", "proposed", "suggests", "suggest", "suggested", "asks", "asked", "asking",
    "wants", "wanted", "offers", "offer", "offered", "tells", "told", "invites", "invite", "instead",
    "favor", "favour", "could", "should", "still", "later", "even", "also", "really", "much", "very",
    "need", "needs", "make", "makes", "does", "doing", "done", "take", "takes", "give", "gives", "able",
    "your", "yours", "someone", "something", "everyone", "anyone", "anything", "everything", "time",
    "times", "unless", "long", "before", "feel", "feels", "like", "yourself", "myself", "himself", "herself",
}


_OPENERS = r"(?:(?:hey|look|listen|okay|ok|so|and)\b[,\s]*)?"


def addressed_names(segments, names):
    """The names a message opens by speaking to ("Bonnie, …", "Bonnie and
    Maddie: …"), or None when it opens with no one's name (said to everyone)."""
    names = sorted(set(names), key=len, reverse=True)
    speech = next((s["text"] for s in segments if s.get("type") == "dialogue"), "")
    speech = speech.strip().lstrip("\"“'")
    if not names or not speech:
        return None
    name = "(?:" + "|".join(re.escape(n) for n in names) + r")\b"
    match = re.match(
        rf"{_OPENERS}({name}(?:\s*(?:,|and|&)\s*{name})*)\s*[,:!—-]", speech, re.IGNORECASE
    )
    if not match:
        return None
    said = match.group(1).casefold()
    return {n for n in names if re.search(rf"\b{re.escape(n.casefold())}\b", said)}


def apply_argument(position, strength, meets_condition, index):
    """Apply one persuasion attempt. Returns True if the position changed."""
    level = position["level"]
    if level == 0 or position["locked"]:
        return False
    if meets_condition:
        position.update(
            level=0, since=index,
            accepted=STANCE_AGREE if level == 1 else STANCE_RELUCTANT,
        )
        return True
    remaining = level - strength
    if remaining <= 0:
        position.update(
            level=0, since=index,
            accepted=STANCE_AGREE if remaining < 0 else STANCE_RELUCTANT,
        )
        return True
    if remaining < level:
        position.update(level=remaining, since=index)
    position["attempts"] += 1
    if position["attempts"] >= MAX_ATTEMPTS:
        position.update(locked=True, since=index)
    return True


def soften(position, index):
    """Lower a position one level (never below low) and clear its attempts.
    Returns True if it changed."""
    if position["level"] == 0 or (position["level"] == 1 and not position["locked"]):
        return False
    position.update(
        level=max(1, position["level"] - 1), locked=False, attempts=0, since=index, days=0
    )
    return True


def _text(value, limit=200):
    return " ".join(str(value or "").split())[:limit]


def _json_object(raw):
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return {}
    return data if isinstance(data, dict) else {}


def _bullets(items):
    return "; ".join(items) if items else "none listed"


def render_messages(messages):
    lines = []
    for entry in messages:
        lines.append(f"{entry['speaker']}:")
        for segment in entry["segments"]:
            text = segment["text"]
            lines.append(f"*{text}*" if segment["type"] == "narration" else text)
    return "\n".join(lines)


class Agency:
    """Tracks open decisions for one thread and talks to the decision model."""

    def __init__(self, characters, user):
        self.profiles = {profile["name"]: profile for profile in characters}
        self.user = user
        self.state = empty_state()
        # Live relationship bands (-2..2) from relationships.py, when tracked:
        # (name, other) -> band. Without them, trust comes from the card.
        self.trust_lookup = None
        self.respect_lookup = None
        # Who the message being checked is from (task 10: characters propose
        # to each other through the same check, process_character_message).
        self.author_role = "the user's character"

    # ----- state ------------------------------------------------------------

    def reset(self):
        self.state = empty_state()

    def restore(self, state):
        self.state = copy.deepcopy(state) if state else empty_state()

    def snapshot(self):
        return copy.deepcopy(self.state)

    def open_decisions(self):
        return [d for d in self.state["decisions"] if d["status"] == "open"]

    def _decision(self, decision_id):
        return next(
            (d for d in self.open_decisions() if d["id"] == decision_id), None
        )

    def trust(self, name, other):
        if self.trust_lookup is not None:
            return clamp_int(self.trust_lookup(name, other), -2, 2)
        relationship = (self.profiles.get(name, {}).get("relationships") or {}).get(other)
        return clamp_int((relationship or {}).get("trust", 0), -2, 2)

    def weigh_argument(self, name, proposer, strength):
        """Arguments count for more from someone the character rates highly,
        and for less from someone they have no respect for."""
        if self.respect_lookup is None or strength <= 0:
            return strength
        respect = self.respect_lookup(name, proposer)
        if respect >= 2:
            return min(2, strength + 1)
        if respect <= -2:
            return strength - 1
        return strength

    @staticmethod
    def _refresh_status(decision):
        if all(p["level"] == 0 for p in decision["positions"].values()):
            decision["status"] = "resolved"

    # ----- the decision check ------------------------------------------------

    def process_character_message(self, speaker, segments, recent_messages, *, turn, index, present):
        """Task 10: an AI character's reply that proposes a plan to other AI
        characters with them goes through the same decision check, with the
        speaker as proposer and the others as the ones who choose. Python
        runs it only when the speaker's words carry a proposal cue and name
        another character present, or speak to the group
        (`proposes_to_others`), so most replies cost no call. Returns the
        report of process_user_message, or None when not run."""
        others = [name for name in present if name != speaker and name in self.profiles]
        if speaker not in self.profiles or not others \
                or not proposes_to_others(segments, others, user=self.user["name"]):
            return None
        saved = self.user, self.profiles, self.author_role
        self.user = {"name": speaker}
        self.profiles = {name: profile for name, profile in saved[1].items() if name != speaker}
        self.author_role = "an AI character, speaking to the other characters"
        try:
            return self.process_user_message(segments, recent_messages, turn=turn, index=index, present=others)
        finally:
            self.user, self.profiles, self.author_role = saved

    def process_user_message(self, segments, recent_messages, *, turn, index, present):
        """Check one user message (its parsed segments) for proposals and
        persuasion.

        `recent_messages` are the messages before this one, `index` is how many
        messages the thread holds before it, and `present` lists the AI
        characters in the user's scene. Returns a report:

            {"routine": summary or None,
             "touched": [decision, ...]   decisions created or argued this turn,
             "softened": [(decision id, name), ...],
             "withdrawn": [decision id, ...],
             "passed_on": summary or None  a "proposal" that only passes on
                                          what someone in charge decided
                                          (a coach's call), so not one,
             "frozen": {names}            characters this message can't move,
             "days_passed": n             in-story days the message skips,
             "persuasion": [(name, proposer, outcome)]  outcome is "convinced"
                                          (won over), "reluctant" (argued into a
                                          reluctant yes), "pressured" (a reluctant
                                          yes after earlier failed pushes) or
                                          "dug_in" (turned firm, or pushed again
                                          after a firm no)}
        """
        user_name = self.user["name"]
        report = {"routine": None, "passed_on": None, "touched": [], "softened": [], "withdrawn": [],
                  "frozen": set(), "days_passed": 0, "persuasion": []}

        # Decisions settled or dropped on earlier turns no longer matter.
        self.state["decisions"] = self.open_decisions()

        transcript = render_messages(recent_messages[-TRANSCRIPT_MESSAGES:])
        latest = render_messages([{"speaker": user_name, "segments": segments}])
        detected = _json_object(generate_agency_response(
            self._detect_system_prompt(present),
            self._user_prompt(transcript, latest),
            num_predict=DETECT_TOKENS,
        ))

        open_ids = {d["id"] for d in self.open_decisions()}

        def ids(key):
            values = detected.get(key) or []
            if not isinstance(values, list):
                return []
            return [i for i in (clamp_int(v, 0, 10 ** 9, -1) for v in values) if i in open_ids]

        for decision_id in ids("withdrawn"):
            self._decision(decision_id)["status"] = "withdrawn"
            report["withdrawn"].append(decision_id)

        # Time and changed circumstances soften positions before anything is argued.
        days = clamp_int(detected.get("days_passed"), 0, 3650)
        report["days_passed"] = days
        changed = set(ids("circumstances_changed"))
        for decision in self.open_decisions():
            for name, position in decision["positions"].items():
                if position["level"] == 0:
                    continue
                position["days"] += days
                if (
                    decision["id"] in changed
                    or index - position["since"] >= SOFTEN_AFTER_MESSAGES
                    or position["days"] >= SOFTEN_AFTER_DAYS
                ):
                    if soften(position, index):
                        report["softened"].append((decision["id"], name))

        revisits = [self._decision(i) for i in dict.fromkeys(ids("revisits"))]
        revisits = [d for d in revisits if d is not None]

        # A message that argues about an open decision is about that decision;
        # the model sometimes also reports it as a fresh proposal. But a
        # proposal about something else ("apologize to Maddie" while "go to
        # the bonfire" is open) is new, and the revisit is the mistake.
        proposal = self._parse_proposal(detected.get("proposal"), present)
        spoken = " ".join(s.get("text", "") for s in segments if s.get("type") == "dialogue")
        narration = " ".join(s.get("text", "") for s in segments if s.get("type") != "dialogue")
        if proposal and not _decides_for_others(narration, [*self.profiles]) \
                and not _COMPROMISE_CUE.search(spoken) and _only_remarks(spoken, [*self.profiles, user_name]):
            # Error 47 (live Dec 7-9): "You two should hear what FSU's captain
            # said about you", "Bonnie, fair's fair?" and "maybe you owe
            # Bonnie an apology?" opened decisions. Remarks and questions that
            # ask for an opinion aren't proposals (Eric, Dec 9).
            proposal = None
        compromise = self._compromise_on(proposal, user_name, spoken, turn) if proposal else None
        if compromise is not None:
            # A compromise offered to the people refusing an open decision
            # argues that decision (live, Dec 9, dec9b: "your lift moves to
            # seven, same session" while Malik refused "skip your lift at
            # six" was read as a new routine proposal, so nothing was argued).
            proposal = None
            revisits = revisits + [compromise] if compromise not in revisits else revisits
        if proposal and revisits:
            if any(_same_subject(proposal["summary"], d["summary"]) for d in revisits):
                proposal = None
            else:
                revisits = []
        if proposal and _passed_on(proposal["summary"], segments, user_name, list(self.profiles)):
            # Someone in charge already decided it; the user only passed it
            # on. Nobody's choice is asked for, so nobody is frozen by it.
            report["passed_on"] = proposal["summary"]
            proposal = None
        if proposal and proposal["significance"] == "routine":
            report["routine"] = proposal["summary"]
            proposal = None

        # A message that speaks to someone by name ("Maddie, your scores…")
        # argues with them only: the others aren't being pushed.
        addressed = addressed_names(segments, [n for d in revisits for n in d["positions"]])

        def pushed(name):
            # Only those who choose are pushed: an AI character revisiting a
            # decision they hold a position on isn't arguing with themselves
            # (live, dec10b: Bonnie, refusing Eric's "tell her she's invited",
            # answered it herself, and her own position crashed the check
            # with a KeyError, since the proposer has no profile here).
            if name not in self.profiles:
                return False
            return addressed is None or name in addressed

        to_argue = [
            (decision, name)
            for decision in revisits
            for name, position in decision["positions"].items()
            if position["level"] > 0 and not position["locked"] and pushed(name)
        ]

        evaluation = {}
        if proposal or to_argue:
            evaluation = _json_object(generate_agency_response(
                self._evaluate_system_prompt(proposal, to_argue),
                self._user_prompt(transcript, latest),
                num_predict=EVALUATE_TOKENS,
            ))

        if proposal:
            decision = self._create_decision(proposal, evaluation.get("new"), turn, index)
            report["touched"].append(decision)

        arguments = evaluation.get("arguments") or []
        if not isinstance(arguments, list):
            arguments = []
        rated = {}
        for item in arguments:
            if isinstance(item, dict):
                key = (clamp_int(item.get("decision"), 0, 10 ** 9, -1), str(item.get("character", "")))
                rated[key] = item
        by_position = len(arguments) == len(to_argue)
        for position_index, (decision, name) in enumerate(to_argue):
            item = rated.get((decision["id"], name))
            if item is None:
                # Mislabelled but complete answers still line up in order.
                item = arguments[position_index] if by_position else {}
                item = item if isinstance(item, dict) else {}
            position = decision["positions"][name]
            before = (position["level"], position["locked"])
            failed_before = position["attempts"]
            meets_condition = as_bool(item.get("meets_condition"))
            apply_argument(
                position,
                self.weigh_argument(name, decision["proposer"], clamp_int(item.get("argument_strength"), 0, 2)),
                meets_condition,
                index,
            )
            position["touched_turn"] = turn
            position["changed"] = (position["level"], position["locked"]) != before
            if before[0] > 0 and position["level"] == 0:
                # Getting their condition met, or an argument with room to
                # spare, is winning them over. A bare reluctant yes is a lost
                # argument, fairly argued, unless it came only after earlier
                # pushes had failed: then they were worn down. (Pure pressure
                # rates 0 and never moves anyone, so "pressured" can't mean that.)
                if meets_condition or position["accepted"] == STANCE_AGREE:
                    outcome = "convinced"
                else:
                    outcome = "pressured" if failed_before else "reluctant"
                report["persuasion"].append((name, decision["proposer"], outcome))
            elif position["locked"] and not before[1]:
                report["persuasion"].append((name, decision["proposer"], "dug_in"))
        # Arguing again with someone who already firmly refused (a locked
        # position, or a hard line from the start) can't move them, but it
        # still wears on them: each push adds tension (relationships.py).
        # Only the proposer's own push: the tension is toward them (live,
        # dec10b: Eric's "Maddie, anything to say to her?" was read as
        # revisiting Bonnie's plan, and Maddie gained tension toward Bonnie).
        for decision in revisits:
            if decision["proposer"] != user_name:
                continue
            for name, position in decision["positions"].items():
                if (position["locked"] and position["level"] > 0 and pushed(name)
                        and (decision, name) not in to_argue):
                    report["persuasion"].append((name, decision["proposer"], "dug_in"))
        for decision in revisits:
            decision["updated_turn"] = turn
            self._refresh_status(decision)
            if decision not in report["touched"]:
                report["touched"].append(decision)

        for decision in report["touched"]:
            report["frozen"].update(
                name for name, position in decision["positions"].items() if position["level"] > 0
            )

        open_now = self.open_decisions()
        if len(open_now) > MAX_OPEN_DECISIONS:
            for decision in open_now[:-MAX_OPEN_DECISIONS]:
                decision["status"] = "lapsed"
        return report

    def _parse_proposal(self, proposal, present):
        if not isinstance(proposal, dict) or ("found" in proposal and not as_bool(proposal["found"])):
            return None
        summary = _text(proposal.get("summary"), 120)
        if not summary:
            return None
        significance = str(proposal.get("significance", "")).strip().lower()
        if significance not in SIGNIFICANCE_COST:
            significance = "routine"
        if significance == "routine" and _DUTY_SKIPPED.search(summary):
            # The prompt calls skipping training or a duty, or breaking a
            # rule, "significant", but the model rated "skip your football
            # lift" routine in 6 of 6 live runs (Dec 7): Python holds the line.
            significance = "significant"
        affected = proposal.get("affected")
        affected = [
            name for name in (affected if isinstance(affected, list) else [])
            if name in self.profiles
        ]
        if not affected:
            affected = [name for name in present if name in self.profiles]
        if not affected:
            return None
        return {"summary": summary, "significance": significance,
                "affected": list(dict.fromkeys(affected))}

    def _create_decision(self, proposal, ratings, turn, index):
        ratings = ratings if isinstance(ratings, dict) else {}
        proposer = self.user["name"]       # the author: the user, or a character (task 10)
        positions = {}
        for name in proposal["affected"]:
            rating = ratings.get(name)
            rating = rating if isinstance(rating, dict) else {}
            motive_fit = clamp_int(rating.get("motive_fit"), -2, 2)
            level = initial_level(
                motive_fit,
                self.trust(name, proposer),
                proposal["significance"],
                self.profiles[name].get("temperament") or "steady",
                as_bool(rating.get("crosses_hard_line")),
            )
            positions[name] = new_position(
                level, index=index, motive_fit=motive_fit,
                concern=_text(rating.get("concern")),
                condition=_text(rating.get("condition")),
            )
            positions[name].update(touched_turn=turn, changed=True)
        decision = {
            "id": self.state["next_id"],
            "proposer": proposer,
            "summary": proposal["summary"],
            "significance": proposal["significance"],
            "turn": turn,
            "updated_turn": turn,
            "status": "open",
            "positions": positions,
        }
        self.state["next_id"] += 1
        self._refresh_status(decision)
        self.state["decisions"].append(decision)
        return decision

    def _compromise_on(self, proposal, proposer, spoken="", turn=None):
        """The open decision a "new proposal" only adjusts, or None: one the
        same person proposed, that everyone the new one affects still
        refuses (open, not firm), sharing a word with its summary or with
        their concern or condition ("lift" in "moving Malik's lift to
        seven" and "I can still do my lifts later")."""
        affected = set(proposal.get("affected") or ())
        wanted = self._stems(proposal.get("summary"))
        if not affected or not wanted:
            return None
        for decision in reversed(self.open_decisions()):
            positions = decision["positions"]
            if decision["proposer"] != proposer or not affected <= set(positions):
                continue
            if not all(positions[name]["level"] > 0 and not positions[name]["locked"] for name in affected):
                continue
            texts = [decision["summary"]] + [positions[name].get(key) or "" for name in affected
                                             for key in ("concern", "condition")]
            if any(wanted & self._stems(text) for text in texts):
                return decision
            # Live, dec9c: "your lift moves to seven" against "skip practice and
            # do a sprint drill" shares no word. Offered as a deal on the latest
            # open decision, within a few turns, it is still an argument on it.
            recent = turn is None or turn - decision.get("updated_turn", decision["turn"]) <= COMPROMISE_TURNS
            if recent and decision is self.open_decisions()[-1] and _COMPROMISE_CUE.search(spoken or ""):
                return decision
        return None

    def _stems(self, text):
        """Meaningful words cut to four letters, so "lift", "lifts" and
        "lifting" meet, without the cast's names or filler words."""
        names = {name.casefold() for name in [*self.profiles, self.user["name"]]}
        words = [word for word in re.findall(r"[A-Za-z0-9'’-]+", text or "")
                 if word.casefold().removesuffix("'s").removesuffix("’s") not in names]
        return {word[:4] for word in key_words(" ".join(words)) if word not in _FILLER_WORDS}

    # ----- prompts for the decision calls ------------------------------------

    def _user_prompt(self, transcript, latest):
        return f"""RECENT STORY:
{transcript or '(The story is just beginning.)'}

LATEST MESSAGE:
{latest}
"""

    def _describe_open(self):
        lines = []
        for decision in self.open_decisions():
            positions = "; ".join(
                f"{name} {stance(p)}" + (f" ({p['concern']})" if p["concern"] else "")
                for name, p in decision["positions"].items()
            )
            lines.append(
                f"#{decision['id']}: {decision['proposer']} proposed \"{decision['summary']}\" "
                f"({decision['significance']}). Positions: {positions}"
            )
        return "\n".join(lines) or "(none)"

    def _detect_system_prompt(self, present):
        user = self.user["name"]
        cast = "\n".join(
            f"- {name} ({'present' if name in present else 'not in the scene'}). "
            f"Hard lines: {_bullets(profile.get('hard_lines'))}"
            for name, profile in self.profiles.items()
        )
        return f"""You are the DECISION CHECK for a collaborative story app. You analyse the
latest message from {user}, {self.author_role}. Do not write story content.

In this story every AI character makes their own choices. {user}'s speech and
*narration* can suggest what the others do, but never decides it for them.

AI CHARACTERS:
{cast}

OPEN DECISIONS:
{self._describe_open()}

TASKS:
1. "proposal": does the latest message propose, ask for, or assume something
   that AI characters must choose to go along with? For example: going
   somewhere together, a plan, a risky action, a commitment, or narration that
   decides what another character does, agrees to or feels ("*Alex agrees to
   come*", "*we all leave for the station*").
   NOT proposals: {user}'s own actions ("*{user} opens the box*"), events in
   the world ("*the lights go out*"), questions that only ask for information
   or an opinion ("fair's fair?", "you think she meant it?"), remarks
   ("you two should hear what the captain said"), and ordinary conversation.
   A compromise or new offer on an OPEN DECISION ("fine, your lift moves to
   seven instead") argues that decision: put it in "revisits". Also not: what someone else in
   charge has already decided or set up (a coach's line-up, drill or rule, a
   referee's call, a sponsor's terms), a match or drill already under way,
   and {user} passing that on ("*Coach puts them on one team*", "Coach wants
   you two to swap the armband at half"). Only what {user} adds to it is
   {user}'s proposal.
   If the message repeats, or argues for or against, an OPEN DECISION, do not
   make a new proposal: put that decision's number in "revisits".
2. "significance" of a new proposal:
   - "routine": everyday, low-risk, easy to undo. Eating, moving to another
     room, going for a walk, opening a door, waiting, looking around.
   - "significant": risky, costly or hard to undo. Breaking into a building,
     calling the police, confronting a dangerous person, staying out all
     night, revealing a secret, skipping work, training or another duty,
     breaking a rule they live under (a curfew, a team or house rule).
   - "major": life-changing or permanent. Moving to another city, ending a
     relationship, giving up a goal for good, putting someone in serious danger.
   If it would cross an affected character's hard line, it is at least
   "significant".
3. "affected": the AI characters whose own choices the proposal decides. If it
   is put to the whole group, list everyone present.
4. "withdrawn": numbers of open decisions that {user} clearly drops or replaces.
5. "days_passed": whole days the latest message explicitly skips ahead
   ("three days later" = 3). 0 if none.
6. "circumstances_changed": numbers of open decisions where the latest message
   materially changes the situation behind an objection (new danger, new
   evidence, the problem being solved). Arguments alone do not count.

Suggestions count even when they are casual ("let's grab food") or written as
narration of fact ("*Riley agrees to drive*"): any time the message decides or
asks for another character's choice, "found" is true.

EXAMPLES (illustrative names; here the user's character is Sam, and Riley and
Morgan are AI characters who are present):
Message from Sam: *Sam opens the window and looks out.*
{{"proposal": {{"found": false}}, "revisits": [], "withdrawn": [], "days_passed": 0, "circumstances_changed": []}}

Message from Sam: "Let's grab something to eat."
{{"proposal": {{"found": true, "summary": "get something to eat", "significance": "routine", "affected": ["Riley", "Morgan"]}}, "revisits": [], "withdrawn": [], "days_passed": 0, "circumstances_changed": []}}

Message from Sam: *Riley agrees to drive Sam to the airport.*
{{"proposal": {{"found": true, "summary": "drive Sam to the airport", "significance": "routine", "affected": ["Riley"]}}, "revisits": [], "withdrawn": [], "days_passed": 0, "circumstances_changed": []}}

Message from Sam: "We should tell the police about the letters."
{{"proposal": {{"found": true, "summary": "tell the police about the letters", "significance": "significant", "affected": ["Riley", "Morgan"]}}, "revisits": [], "withdrawn": [], "days_passed": 0, "circumstances_changed": []}}

OUTPUT: valid JSON only, with exactly these keys:
{{"proposal": {{"found": true or false, "summary": "short phrase", "significance": "routine|significant|major", "affected": ["Name"]}}, "revisits": [], "withdrawn": [], "days_passed": 0, "circumstances_changed": []}}"""

    def _character_block(self, name):
        profile = self.profiles[name]
        lines = [f"## {name}", f"Personality: {profile.get('personality', '')}"]
        if profile.get("goals"):
            lines.append(f"Goals: {_bullets(profile['goals'])}")
        lines.append(f"Values: {_bullets(profile.get('values'))}")
        lines.append(f"Fears: {_bullets(profile.get('fears'))}")
        lines.append(f"Hard lines (never agrees to these): {_bullets(profile.get('hard_lines'))}")
        lines.append(f"Won over by: {_bullets(profile.get('persuaded_by'))}")
        return "\n".join(lines)

    def _evaluate_system_prompt(self, proposal, to_argue):
        user = self.user["name"]
        names = list(proposal["affected"]) if proposal else []
        names += [name for _, name in to_argue if name not in names]
        characters = "\n\n".join(self._character_block(name) for name in names)
        tasks = []
        if proposal:
            tasks.append(f"""TASK A, NEW PROPOSAL: {user} proposes "{proposal['summary']}" ({proposal['significance']}).
Under "new", rate it for each of: {', '.join(proposal['affected'])}.
Do not favour {user}: characters are free to disagree, and most people resist
serious changes.
- "motive_fit": -2 to 2, from their goals, values and fears only (not their
  friendships, which are counted separately). +2 clearly serves what they
  want; 0 neutral or mixed; -2 clearly threatens it.
- "crosses_hard_line": true only if it clearly crosses one of their hard lines.
- "concern": their main reservation, as a short phrase ("" if none).
- "condition": a compromise that would win them over ("" if none).""")
        if to_argue:
            listed = "\n".join(
                f"- decision {decision['id']} (\"{decision['summary']}\"), {name}: "
                f"concern \"{decision['positions'][name]['concern'] or 'unstated'}\""
                + (f", condition \"{decision['positions'][name]['condition']}\""
                   if decision['positions'][name]['condition'] else "")
                for decision, name in to_argue
            )
            tasks.append(f"""TASK B, ARGUMENTS: the latest message argues about open decisions.
Under "arguments", rate the latest message ONLY, for each of:
{listed}
Judge fairly: a point that speaks to their concern earns credit even if it
doesn't fully settle it.
- "argument_strength":
  0 = no new reason: it repeats, pressures, insists, or ignores their concern.
  1 = a reasonable point that partly answers their concern or appeals to
      something they value.
  2 = convincing: directly answers their concern, brings new evidence, or
      appeals strongly to what wins them over.
- "meets_condition": true only if it clearly accepts or meets their condition.""")
        # A filled-in skeleton with the real names and numbers keeps a small
        # model from inventing keys or rating the wrong person.
        skeleton = {}
        if proposal:
            skeleton["new"] = {
                name: {"motive_fit": 0, "crosses_hard_line": False, "concern": "", "condition": ""}
                for name in proposal["affected"]
            }
        if to_argue:
            skeleton["arguments"] = [
                {"decision": decision["id"], "character": name,
                 "argument_strength": 0, "meets_condition": False}
                for decision, name in to_argue
            ]
        return f"""You are the DECISION EVALUATION for a collaborative story app. You judge
how each AI character honestly feels, from that character's own point of view.
Do not write story content. {user} is {self.author_role}; never rate {user}.

CHARACTERS:
{characters}

{chr(10).join(tasks)}

OUTPUT: valid JSON only, exactly this structure with your ratings in place of
the placeholder values. Keep every name and decision number as given:
{json.dumps(skeleton, ensure_ascii=False)}"""

    # ----- notes for the router and the characters ----------------------------

    def has_fresh_positions(self, turn):
        """True if any position was formed or argued on this turn."""
        return any(
            p.get("touched_turn") == turn
            for d in self.state["decisions"] for p in d["positions"].values()
        )

    def router_note(self, turn, eligible, responded):
        """Who has just formed or changed a position and hasn't shown it yet."""
        changed, holding = [], []
        for decision in self.state["decisions"]:
            for name, p in decision["positions"].items():
                if p.get("touched_turn") != turn or name not in eligible or name in responded:
                    continue
                entry = f"{name} ({stance(p)} \"{decision['summary']}\")"
                (changed if p.get("changed") else holding).append(entry)
        if not changed and not holding:
            return ""
        lines = ["DECISIONS: these characters have just made up their minds about a "
                 "proposal and haven't responded yet. Let them respond in this batch."]
        if changed:
            lines.append("- Choose these first (new or changed positions): " + ", ".join(changed))
        if holding:
            lines.append("- Then: " + ", ".join(holding))
        return "\n".join(lines)

    def speaker_note(self, name, turn, fresh):
        """Decision instructions for one character's turn. `fresh` is False
        once the character has already responded to the latest user message."""
        lines = []
        for decision in self.state["decisions"]:
            position = decision["positions"].get(name)
            if position is None:
                continue
            what = f"{decision['proposer']}'s proposal to {decision['summary']}"
            current = stance(position)
            concern = position["concern"]
            if fresh and position.get("touched_turn") == turn:
                lines.append(self._fresh_line(name, what, current, concern, position["condition"]))
            elif decision["status"] == "open" and position["level"] > 0:
                why = f" ({concern})" if concern else ""
                lines.append(
                    f"- {name} still {'firmly refuses' if current == STANCE_FIRM else 'resists'} "
                    f"{what}{why}. Stay consistent with this unless something changes "
                    f"{name}'s mind, and don't repeat what {name} has already said about it."
                )
        if not lines:
            return ""
        return (
            f"{name.upper()}'S DECISIONS (these are {name}'s own choices; show them only "
            f"through what {name} says and does, never as rules or explanations):\n"
            + "\n".join(lines)
        )

    @staticmethod
    def _fresh_line(name, what, current, concern, condition):
        worry = f" {name}'s concern: {concern}." if concern else ""
        if current == STANCE_AGREE:
            return f"- {name} agrees to {what}. Show it in {name}'s own way."
        if current == STANCE_RELUCTANT:
            return (
                f"- {name} reluctantly goes along with {what}. {name} clearly says yes, "
                f"but voices the doubt that remains.{worry}"
            )
        if current == STANCE_NEGOTIATE:
            offer = f" {name} suggests a compromise: {condition}." if condition else ""
            return (
                f"- {name} hesitates over {what}.{worry} {name} doesn't agree outright "
                f"yet but could be won over.{offer}"
            )
        if current == STANCE_REFUSE:
            return (
                f"- {name} is against {what}.{worry} {name} pushes back and does not "
                "agree in this turn."
            )
        return (
            f"- {name} firmly refuses {what}.{worry} It goes against what {name} cares "
            f"about, and {name} won't be talked out of it now. Do not agree, give in or soften."
        )

    def describe(self):
        """Readable summary of open decisions, for /decisions."""
        decisions = self.open_decisions()
        if not decisions:
            return "No open decisions."
        lines = []
        for decision in decisions:
            lines.append(
                f"#{decision['id']} {decision['proposer']}: \"{decision['summary']}\" "
                f"({decision['significance']}, turn {decision['turn']})"
            )
            for name, position in decision["positions"].items():
                detail = LEVEL_NAMES[position["level"]]
                if position["level"] and not position["locked"]:
                    detail += f", {position['attempts']}/{MAX_ATTEMPTS} attempts"
                concern = f" - {position['concern']}" if position["concern"] else ""
                lines.append(f"   {name}: {stance(position)} ({detail}){concern}")
        return "\n".join(lines)
