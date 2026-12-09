"""Rewrite first-person narration into the third person.

The prompt asks a character to narrate themselves by name ("*Maddie kicks
the ball*"), but a small model sometimes writes "*I kick the ball*". The
reply is kept and rewritten with text rules, without another model call:

- "I" becomes the speaker's name, or their pronoun once the beat has named
  them and nobody since could be mistaken for them (someone named who shares
  the pronoun, or whose pronouns aren't known). "my", "me", "mine" follow the
  same rule ("Maddie's", "Maddie"; then "her"), "myself" becomes "herself".
- In a present-tense story the verb after "I" takes its -s ("I kick" →
  "Maddie kicks"), and so does a second verb joined by "and"/"then" when an
  object or the end of the clause follows it ("then pivot my hips" → "then
  pivots her hips").
  "I'm", "I've", "I'll" and "I'd" become "is", "has", "will" and "would"
  (or "had" before a past participle).

Only narration is touched, and quoted speech inside a beat is left alone.
"""

import re

_QUOTE = re.compile(r'"[^"]*(?:"|\Z)|“[^”]*(?:”|\Z)')

PRONOUN_SETS = {
    "she": {"subject": "she", "object": "her", "possessive": "her", "reflexive": "herself", "owned": "hers"},
    "he": {"subject": "he", "object": "him", "possessive": "his", "reflexive": "himself", "owned": "his"},
    "they": {"subject": "they", "object": "them", "possessive": "their", "reflexive": "themselves", "owned": "theirs"},
}

# "I" (with a contraction), then optionally an adverb and the verb.
_SUBJECT = r"I(?:['’](?P<contraction>m|ve|ll|d))?(?:(?P<gap>\s+(?:\w+ly\s+)?)(?P<verb>[a-z]+(?:['’]t)?))?"
_TOKEN = re.compile(
    rf"(?<![\w'’])(?:(?P<subject>{_SUBJECT})|(?P<other>[Mm]yself|[Mm]ine|[Mm]y|[Mm]e))(?![\w'’])"
)
_ROLES = {"myself": "reflexive", "mine": "owned", "my": "possessive", "me": "object"}

# Verbs that look the same whoever does them.
_UNCHANGED = {
    "can", "can't", "can’t", "could", "couldn't", "couldn’t", "will", "won't", "won’t",
    "would", "wouldn't", "wouldn’t", "should", "shouldn't", "shouldn’t", "shall", "might",
    "may", "must", "was", "wasn't", "wasn’t", "had", "hadn't", "hadn’t", "did", "didn't",
    "didn’t", "used", "ought", "just", "still", "also", "never", "always", "only", "even",
    "almost", "barely", "then", "too", "finally", "already", "really",
}
_IRREGULAR = {
    "am": "is", "have": "has", "do": "does", "go": "goes", "don't": "doesn't",
    "don’t": "doesn’t", "haven't": "hasn't", "haven’t": "hasn’t",
}
_THEY = {"am": "are", "was": "were", "wasn't": "weren't", "wasn’t": "weren’t"}

# A word after "and"/"then" is a second verb only if one of these follows it.
_OBJECT_START = (
    r"(?:my|me|her|him|his|their|them|it|its|the|a|an|this|that|up|down|out|off|back|"
    r"away|over|into|onto|to|toward|towards|at|across|through|around|on|in|with|from|"
    r"against|forward|both|one|[A-Z]\w*)"
)
_CONTINUATION = re.compile(
    rf"(?P<lead>,?\s+(?:and then|and|then)\s+)(?P<verb>[a-z]+)(?=\s+{_OBJECT_START}\b|\s*[.!?…,;])"
)
_NOT_VERBS = {
    "the", "a", "an", "her", "his", "my", "their", "its", "this", "that", "these", "those",
    "some", "every", "each", "both", "all", "one", "two", "it", "them", "him", "me", "she",
    "he", "they", "we", "you", "your", "our", "to", "of", "in", "on", "at", "for", "with",
    "as", "by", "from", "into", "onto", "off", "out", "up", "down", "over", "back", "away",
    "not", "no", "so", "or", "but", "and", "then", "just", "still", "also", "even", "only",
    "never", "always", "really", "too", "very", "more", "less", "now", "again", "there",
}
_SENTENCE_START = re.compile(r"(?:^|[.!?…][\"'”’)\]]*\s+)\W*$")


def pronoun_set(pronouns):
    """{"subject", "object", ...} for a card's "she/her"; they/them if unknown."""
    first = (pronouns or "").split("/")[0].strip().lower()
    return PRONOUN_SETS.get(first, PRONOUN_SETS["they"])


def third_person_verb(verb, present=True):
    """"kick" → "kicks", "watch" → "watches", "carry" → "carries"; verbs
    that are already third person, past or modal stay as they are."""
    lowered = verb.lower()
    if lowered in _IRREGULAR:
        return _IRREGULAR[lowered]
    if not present or lowered in _UNCHANGED or not lowered.isalpha():
        return verb
    if lowered.endswith(("ed", "ing")) or (lowered.endswith("s") and not lowered.endswith("ss")):
        return verb
    if lowered.endswith(("ss", "sh", "ch", "x", "z", "o")):
        return verb + "es"
    if len(lowered) > 1 and lowered.endswith("y") and lowered[-2] not in "aeiou":
        return verb[:-1] + "ies"
    return verb + "s"


def _capitalize(word):
    return word[:1].upper() + word[1:]


def rewrite_beat(text, name, pronouns="", others=None, present=True):
    """`text` (one narration beat by `name`) in the third person.
    `others` maps the other people's names to their pronouns ("she/her", or
    "" if unknown): once one who could be mistaken for the speaker is
    mentioned, the next first-person word names the speaker again.
    Returns the text unchanged if it has no first-person words."""
    words = pronoun_set(pronouns)
    plural = words["subject"] == "they"
    quotes = [match.span() for match in _QUOTE.finditer(text)]
    confusable = [
        re.compile(rf"(?<!\w){re.escape(other)}(?!\w)")
        for other, their_pronouns in (others or {}).items()
        if other and other != name
        and (not their_pronouns or pronoun_set(their_pronouns)["subject"] == words["subject"])
    ]
    own_name = re.compile(rf"(?<!\w){re.escape(name)}(?!\w)")

    def quoted(position):
        return any(start <= position < end for start, end in quotes)

    edits = []                # (start, end, replacement) in the original text
    named_at = None           # where the speaker was last referred to
    for match in _TOKEN.finditer(text):
        if quoted(match.start()):
            continue
        # The beat may already name the speaker ("Maddie mutters, ... and I turn").
        written = [found.end() for found in own_name.finditer(text, 0, match.start())]
        last = max((position for position in (named_at, *written[-1:]) if position is not None), default=None)
        since = text[last:match.start()] if last is not None else ""
        use_name = last is None or any(pattern.search(since) for pattern in confusable)
        at_start = bool(_SENTENCE_START.search(text[:match.start()]))

        if match.group("other"):
            role = _ROLES[match.group("other").lower()]
            if use_name and role in ("possessive", "owned"):
                replacement = f"{name}'s"
            elif use_name and role == "object":
                replacement = name
            else:
                replacement = words[role]
                if at_start:
                    replacement = _capitalize(replacement)
            edits.append((match.start(), match.end(), replacement))
            named_at = match.end()
            continue

        subject = name if use_name else (_capitalize(words["subject"]) if at_start else words["subject"])
        they = plural and not use_name
        contraction = match.group("contraction")
        gap, verb = match.group("gap") or "", match.group("verb") or ""
        if contraction:
            following = verb.lower()
            helper = {
                "m": "are" if they else "is",
                "ve": "have" if they else "has",
                "ll": "will",
                "d": "had" if following == "been" or following.endswith("ed") else "would",
            }[contraction]
            replacement = f"{subject} {helper}{gap}{verb}"
        elif verb:
            if they:
                changed = _THEY.get(verb.lower(), verb)
            else:
                changed = third_person_verb(verb, present)
            replacement = f"{subject}{gap}{changed}"
            if present and not they and changed != verb:
                edits.extend(_continuations(text, match.end(), quoted))
        else:
            replacement = subject + gap
        edits.append((match.start(), match.end(), replacement))
        named_at = match.end()

    if not edits:
        return text
    edits.sort()
    result, position = [], 0
    for start, end, replacement in edits:
        if start < position:      # overlapping edits: keep the first
            continue
        result.append(text[position:start])
        result.append(replacement)
        position = end
    result.append(text[position:])
    return "".join(result)


def _continuations(text, start, quoted):
    """Edits that conjugate "and/then <verb>" in the rest of the sentence."""
    end_match = re.search(r"[.!?…]", text[start:])
    # The sentence's own full stop is included, so "and grin." can see it.
    end = start + end_match.end() if end_match else len(text)
    edits = []
    for match in _CONTINUATION.finditer(text, start, end):
        verb = match.group("verb")
        if quoted(match.start("verb")) or verb in _NOT_VERBS or verb.endswith("ly"):
            continue
        changed = third_person_verb(verb)
        if changed != verb:
            edits.append((match.start("verb"), match.end("verb"), changed))
    return edits


# Second person: "you" in narration. Live (Dec 7, dec7n): Maddie's intimate
# turns slid into "rolls you onto your back" for three turns in a
# third-person story. There "you" can only be the user character, so it is
# rewritten as them, by way of the first-person rules above.
_YOU = re.compile(
    r"(?<![\w'’])(?P<word>[Yy]ou(?:['’](?:re|ve|ll|d))?|[Yy]ourself|[Yy]ours|[Yy]our)(?![\w'’])"
)
_FIRST_PERSON_LEFT = re.compile(r"(?<![\w'’])(?:I|[Mm]e|[Mm]y|[Mm]ine|[Mm]yself)(?![\w'’])")
# "you" is the subject after one of these (or at the start of a clause).
_CLAUSE_LEAD = re.compile(
    r"(?:^|[.!?…;:,—–(]\s*|\b(?:and|but|or|so|then|while|as|when|until|because|if|though|although|"
    r"since|once|where|whenever|that)\s+)$",
    re.IGNORECASE,
)
_BE = {"are": "am", "were": "was", "aren't": "am not", "aren’t": "am not", "weren't": "wasn't",
       "weren’t": "wasn’t"}


def _as_first_person(text, quoted):
    """`text` with its unquoted second-person words in the first person,
    so rewrite_beat can turn them into the user character."""
    edits = []
    for match in _YOU.finditer(text):
        if quoted(match.start()):
            continue
        word = match.group("word")
        lowered = word.lower().replace("’", "'")
        if lowered == "your":
            new = "my"
        elif lowered == "yours":
            new = "mine"
        elif lowered == "yourself":
            new = "myself"
        elif lowered != "you":
            new = "I" + word[3:]                      # you're → I're, fixed below
            new = {"I're": "I'm", "I’re": "I’m"}.get(new, new)
        else:
            after = re.match(r"\s+([\w'’]+)", text[match.end():])
            subject = bool(_CLAUSE_LEAD.search(text[:match.start()])) and after is not None
            if subject and after.group(1).lower() in _BE:
                edits.append((match.end() + after.start(1), match.end() + after.end(1),
                              _BE[after.group(1).lower()]))
            new = "I" if subject else "me"
        if word[0].isupper() and new != "I":
            new = new[0].upper() + new[1:]
        edits.append((match.start(), match.end(), new))
    result, position = [], 0
    for start, end, replacement in sorted(edits):
        result.append(text[position:start])
        result.append(replacement)
        position = end
    result.append(text[position:])
    return "".join(result)


def second_person(segments, user_name, user_pronouns="", others=None, present=True):
    """Rewrite "you" in narration beats, and in the speech tags of quoted
    lines, as `user_name`, for a third-person story. Quoted words are never
    touched. A beat that still has first-person words is left alone, so the
    two can't be mixed up. Returns (segments, count of beats rewritten)."""
    rewritten, count = [], 0
    for segment in segments:
        text = segment["text"]
        quotes = [match.span() for match in _QUOTE.finditer(text)]
        # Narration, and a speech tag around quoted words ('"...," she
        # murmurs, sliding a hand to your hip'); bare speech is left alone.
        if (segment["type"] == "narration" or quotes) and _YOU.search(text):

            def quoted(position):
                return any(start <= position < end for start, end in quotes)

            first = [m for m in _FIRST_PERSON_LEFT.finditer(text) if not quoted(m.start())]
            if not first:
                new = rewrite_beat(_as_first_person(text, quoted), user_name, user_pronouns, others, present)
                if new != text:
                    count += 1
                    segment = {**segment, "text": new}
        rewritten.append(segment)
    return rewritten, count


def third_person(segments, name, pronouns="", others=None, present=True):
    """Rewrite first-person narration beats in `segments`.
    Returns (segments, count of beats rewritten)."""
    rewritten, count = [], 0
    for segment in segments:
        if segment["type"] == "narration":
            text = rewrite_beat(segment["text"], name, pronouns, others, present)
            if text != segment["text"]:
                count += 1
                segment = {**segment, "text": text}
        rewritten.append(segment)
    return rewritten, count
