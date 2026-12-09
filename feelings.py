"""Feelings: the emotional layer of memory (Eric, Dec 8).

Memory has three layers (memory.py): what happened (episodic), what people
know (semantic) and what it meant to each person (emotional). This module
holds the emotional layer's rules; memory.py stores the rows.

A feeling belongs to one character (its owner, the row's only knower) and is
about one person: "hurt by Maddie", "grateful to Malik", "wants a rematch
with Maddie". It has a strength (1 to 5, the row's importance), stays open
until something settles it, and fades by itself: a step every FADE_DAYS
story days (VIEW_FADE_DAYS for a changed view), worked out when it is read,
so nothing is rewritten and undo stays exact. The same feeling again on
another occasion makes it a step stronger (a new row replaces the old one).

Feelings sit alongside the relationship numbers (Eric, Dec 8): they never
move them. Where they come from, all checked in Python:
- Phase B, no model call: a checked relationship event that mattered
  (relationships.py: mocked with matters 2 leaves the target "hurt by" the
  actor, betrayed leaves them "betrayed by"), a broken promise ("let down
  by" the promiser), and a confirmed trend in the change ledger
  (character_state.py), which is a changed view ("has come to respect").
- Phase C, inside the scene review it already makes (character_state.py):
  feelings the scene's words show, with a quote, and open feelings the
  scene settles (an apology accepted, a debt repaid).
Settling in Python: a sincere apology settles the target's hurt, betrayed,
shut-out and let-down feelings about the one apologizing; winning the
rematch settles "wants a rematch with".
"""

import re

FADE_DAYS = 3             # story days for a feeling to lose a step of strength
VIEW_FADE_DAYS = 7        # a changed view lasts longer
SHOWN = 2                 # least strength (after fading) that reaches a prompt
REASON = 3                # least strength that is a reason to act (initiative)
STRENGTH_WORDS = {5: ", deeply", 4: ", strongly", 3: "", 2: ", a little", 1: ", faintly"}

PREPOSITIONS = {"by", "to", "of", "with", "about", "toward", "towards", "for", "on", "at", "from", "over",
                "around", "against", "in"}
FILLER = {"feels", "feeling", "felt", "is", "was", "very", "really", "so", "quite", "still", "a", "bit",
          "little", "deeply", "strongly", "somewhat", "kind", "sort"}
NOT_FEELINGS = {"fine", "okay", "ok", "neutral", "normal", "nothing", "none", "calm", "indifferent",
                # Acts toward someone, not feelings (dec9e: "Bonnie mocking about
                # Maddie" came back from the scene review as a feeling).
                "mocking", "mocked", "teasing", "teased", "joking", "laughing", "flirting", "arguing",
                "talking", "competing", "ignoring", "rejecting", "rejected", "praising", "praised",
                "insulting", "taunting", "needling", "challenging", "teaching", "helping", "telling"}
PHRASE_WORDS = 4
PHRASE_LIMIT = 32

# What a checked relationship event (relationships.py) leaves the target
# feeling about the actor: (phrase, least "matters", strength at matters 1,
# strength at matters 2). A strength of 0 means that level leaves nothing.
EVENT_FEELINGS = {
    "mocked":      ("hurt by", 2, 0, 4),
    "betrayed":    ("betrayed by", 1, 3, 5),
    "rejected":    ("shut out by", 2, 0, 4),
    "helped":      ("grateful to", 2, 0, 4),
    "opened_up":   ("closer to", 2, 0, 3),
    "beat_fairly": ("wants a rematch with", 2, 0, 3),
    "impressed":   ("impressed by", 2, 0, 3),     # "threatened by" between rivals
    "teamed_up":   ("bonded with", 2, 0, 3),      # both ways
}
RIVAL_IMPRESSED = "threatened by"
BROKEN_PROMISE = ("let down by", 3)
# First words of feelings an apology settles.
NEGATIVE = {"hurt", "betrayed", "shut", "let", "angry", "resentful", "bitter", "humiliated", "embarrassed",
            "wronged", "used", "stung", "insulted", "disrespected"}
REMATCH = "wants a rematch with"

# Changed views, from a confirmed trend in the change ledger: (dimension,
# direction) -> the phrase before the person's name.
VIEWS = {
    ("trust", 1): "has come to trust", ("trust", -1): "has stopped trusting",
    ("warmth", 1): "is warming to", ("warmth", -1): "is cooling on",
    ("respect", 1): "has come to respect", ("respect", -1): "has lost respect for",
}
VIEW_FAMILY = {phrase: dimension for (dimension, _), phrase in VIEWS.items()}


def phrase(text):
    """A feeling as the words before a person's name ("hurt by", "jealous
    of"), or "" when it isn't one. A bare feeling gets "about"."""
    if text in VIEW_FAMILY:
        return text
    words = re.findall(r"[a-z][a-z'-]*", str(text or "").casefold())
    while words and words[0] in FILLER:
        words.pop(0)
    words = words[:PHRASE_WORDS]
    if not words or words[0] in NOT_FEELINGS:
        return ""
    if words[-1] not in PREPOSITIONS:
        words = words[:PHRASE_WORDS - 1] + ["about"]
    result = " ".join(words)
    return result if len(result) <= PHRASE_LIMIT else ""


def is_view(feeling):
    return feeling in VIEW_FAMILY


def family(feeling):
    """Feelings that are the same thing: a changed view of one dimension is
    one family (the newer view replaces the older); any other feeling is
    its own."""
    return VIEW_FAMILY.get(feeling, feeling)


def strength(row, day):
    """How strong a feeling row is on story day `day`, after fading."""
    fade = VIEW_FADE_DAYS if is_view(row.get("attribute")) else FADE_DAYS
    return row["importance"] - max(0, day - row["story_day"]) // fade


def negative(feeling):
    return (feeling or "").split(" ")[0] in NEGATIVE


def line(row, now):
    """A feeling for its owner's prompt: 'Hurt by Maddie, strongly: <why>'."""
    words = f"{row['attribute']} {row['subject']}"
    return f"{words[0].upper()}{words[1:]}{STRENGTH_WORDS.get(max(1, min(5, now)), '')}: {row['text']}"


def _reason(item):
    text = " ".join(str(item.get("reason") or "").split())
    text = re.sub(r"\s*\((?:with an edge|in fun)\)\s*$", "", text).strip().rstrip(".")
    if text:
        return text
    quote = " ".join(str(item.get("evidence") or "").split())
    return f"{item['actor']} {item['type'].replace('_', ' ')} {item['target']}" + (f': "{quote}"' if quote else "")


def from_event(item, cast, rivals=None):
    """What one logged relationship event (relationships.py) leaves people
    feeling, and what it settles. `cast` are the AI characters (only they
    have feelings); `rivals(viewer, other)` tells rivals apart.
    Returns (feelings, settles): feelings are dicts with owner, about,
    feeling, strength and text; settles are (owner, about, test, how)."""
    feelings, settles = [], []
    if item.get("ambiguous") or item.get("target_aware") is False:
        return feelings, settles
    actor, target, kind = item.get("actor"), item.get("target"), item.get("type")
    matters = int(item.get("matters") or 0)
    why = _reason(item)
    if kind == "apologized" and target in cast:
        settles.append((target, actor, negative, f"{actor} apologized"))
    if kind == "beat_fairly" and actor in cast:
        settles.append((actor, target, lambda feeling: feeling == REMATCH, f"{actor} beat {target}"))
    found = EVENT_FEELINGS.get(kind)
    if not found or matters < found[1]:
        return feelings, settles
    feeling, _, weak, strong = found
    level = strong if matters >= 2 else weak
    if not level:
        return feelings, settles
    owners = [(target, actor)]
    if kind == "teamed_up":
        owners.append((actor, target))
    for owner, about in owners:
        if owner not in cast or not about or about == owner:
            continue
        name = feeling
        if kind == "impressed" and rivals and rivals(owner, about):
            name = RIVAL_IMPRESSED
        feelings.append({"owner": owner, "about": about, "feeling": name, "strength": level, "text": why})
    return feelings, settles
