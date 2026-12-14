"""Small helpers shared across the engine: sentences, key words, how a
message is rendered for prompts, and reading numbers and flags from model
JSON. Nothing here calls the model."""

import re


def speaker_label(entry):
    """"Narrator (speaking for Priya Shah)" for a voiced side character's turn."""
    voiced = next((segment for segment in entry["segments"] if segment.get("voice")), None)
    if voiced:
        role = f", a {voiced['role']}" if voiced.get("role") else ""
        return f"{entry['speaker']} (speaking for {voiced['voice']}{role})"
    return entry["speaker"]


def segment_text(segment):
    """Narration in *asterisks*, speech as it is."""
    return f"*{segment['text']}*" if segment["type"] == "narration" else segment["text"]


def render_entry(entry):
    """One message for a prompt: the speaker on a line, then each segment."""
    lines = [f"{speaker_label(entry)}:"] + [segment_text(segment) for segment in entry["segments"]]
    return "\n".join(lines) + "\n"


def render_messages(entries):
    return "\n".join(render_entry(entry) for entry in entries)


_NUMBER_WORDS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
    "seven": 7, "eight": 8, "nine": 9, "ten": 10, "a couple of": 2, "a few": 3, "several": 4,
}
_UNITS = {"day": 1, "days": 1, "week": 7, "weeks": 7, "month": 30, "months": 30}
_LATER = re.compile(
    rf"\b({'|'.join(sorted(map(re.escape, _NUMBER_WORDS), key=len, reverse=True))}|\d+)\s+"
    r"(days?|weeks?|months?)\s+(?:later|pass|passed|go by|went by)\b", re.I,
)
_NEXT = re.compile(
    r"\b(?:the\s+)?(?:next|following)\s+(morning|day|afternoon|evening|night|week|month)\b"
    r"|\b(?:the\s+)?(morning|day|week)\s+after\b", re.I,
)


def time_skip_days(narration):
    """Story days that pass in the user's narration ("*The next morning*",
    "*Two weeks later*"), or 0. A text-rule fallback for stories without
    the decision check, which detects time skips with the model."""
    match = _LATER.search(narration)
    if match:
        count = match.group(1).lower()
        count = int(count) if count.isdigit() else _NUMBER_WORDS[count]
        return min(3650, count * _UNITS[match.group(2).lower()])
    match = _NEXT.search(narration)
    if match:
        unit = (match.group(1) or match.group(2)).lower()
        return {"week": 7, "month": 30}.get(unit, 1)
    return 0


def clamp_int(value, low, high, default=0):
    """A whole number from model JSON, kept within low..high."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def as_bool(value, default=False):
    """A flag from model JSON: true/false, or "true"/"false" as text."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str) and value.strip():
        return value.strip().lower() == "true"
    return default

_STOP_WORDS = {
    "about", "after", "again", "their", "there", "these", "this", "that", "with",
    "from", "have", "been", "were", "what", "when", "will", "would", "into", "they",
    "them", "than", "then", "just", "only", "some", "more", "most", "over", "said",
}


def key_words(text):
    """The words that carry meaning: longer than 3 letters, not stop words."""
    return {
        word for word in re.findall(r"[a-z0-9'-]+", text.lower())
        if len(word) > 3 and word not in _STOP_WORDS
    }

# A sentence ends at terminal punctuation (plus any closing quotes/brackets)
# followed by the end of the text or whitespace and a non-lowercase
# character, so "Wait... what?" and '"Really?" she said.' stay whole.
# A trailing fragment with no terminal punctuation is its own "sentence".
_SENTENCE_PATTERN = re.compile(
    r".+?(?:[.!?…]+[\"'”’)\]]*(?=\s+[^a-z\s]|\s*$)|$)",
    re.DOTALL
)

# Words whose full stop doesn't end a sentence ("Mr. Hale", "St. Ives").
ABBREVIATIONS = {
    "mr.", "mrs.", "ms.", "dr.", "st.", "prof.", "sr.", "jr.", "mt.",
    "vs.", "etc.", "e.g.", "i.e.", "no.", "lt.", "capt.", "sgt.",
}


def split_sentences(text):
    pieces = [
        sentence.strip()
        for sentence in _SENTENCE_PATTERN.findall(text.strip())
        if sentence.strip()
    ]
    sentences = []
    for piece in pieces:
        if sentences:
            last_word = sentences[-1].split()[-1].lstrip("\"'“‘(").lower()
            if last_word in ABBREVIATIONS:
                sentences[-1] = f"{sentences[-1]} {piece}"
                continue
        sentences.append(piece)
    return sentences
