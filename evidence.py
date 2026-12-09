"""Finding the words behind a model's reading, in plain Python. No model calls.

The model reads; Python checks. When a model call reports that something
happened (a relationship event), it quotes the words that show it. This
module finds those words in the messages, says how well they match, and
reports what the sentence itself tells us about the reading: a "not" the
quote left out, a question or a suggestion rather than an act, a whisper or
a text that others didn't hear.

    candidates(entries)        the sentences of some messages, each with its
                               speaker, whether it is narration, and which
                               message it came from
    support(quote, found)      the sentence that best supports a quote, and
                               how much of the quote it holds (0..1)
    negation_left_out(...)     "I'm not mocking you" quoted as "mocking you"
    is_question(...), is_proposal(...), is_private(...)

Matching compares content words on their first five letters, so tense and
possessives don't matter ("carried Alex's bag" finds "carries Alex's bag").
English only.
"""

import re

STRONG = 0.75   # share of the quote's words in one sentence: it supports the quote
WEAK = 0.5      # below this the sentence doesn't support it at all
EVIDENCE_LIMIT = 200

_QUOTES = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "`": "'"})
_SENTENCE_END = re.compile(r"(?<=[.!?…])[\"')\]]*\s+|\n+")
_STOP = {
    "the", "and", "you", "your", "yours", "for", "with", "that", "this", "these", "those", "was", "are",
    "but", "his", "her", "hers", "its", "they", "them", "their", "she", "him", "has", "have", "had",
    "just", "what", "all", "out", "get", "got", "about", "into", "from", "then", "than", "there",
    "one", "now", "too", "very", "like", "can", "will", "would", "been", "were", "our", "who", "how",
    "why", "when", "off", "over", "only", "even", "still", "here", "some", "any", "back", "says",
    "said", "say", "asks", "asked", "tells", "told", "goes", "went", "gets", "really",
}
_NEGATIONS = {"not", "never", "no", "nobody", "nothing", "none", "hardly", "barely", "without"}
_PROPOSAL = re.compile(
    r"^\W*(?:let's|let\s+us|can\s+you|could\s+you|would\s+you|will\s+you|you\s+should|we\s+should|"
    r"maybe\s+we|how\s+about|why\s+don't|please|you\s+need\s+to|you\s+have\s+to|you\s+must|"
    r"what\s+if|try\s+(?:it|this|that)|come\s+on,?\s+try)\b"
    # dec8d: "Idea: Bonnie overlaps on the left and Maddie plays her in
    # early" was read as Eric teaming up with Bonnie.
    r"|^\W*(?:idea|plan|suggestion|new\s+plan|here's\s+(?:an?\s+)?(?:idea|plan))\s*[:,—-]",
    re.IGNORECASE,
)
_PRIVATE = re.compile(
    r"\b(?:whisper\w*|murmur\w*|mutter\w*|under\s+(?:his|her|their|my|your)\s+breath|quietly|"
    r"privately|in\s+private|out\s+of\s+earshot|so\s+only\s+\w+\s+(?:can\s+)?hears?|alone\s+with|"
    r"away\s+from\s+(?:the\s+)?(?:others|rest|group|team|table|everyone|everybody)|"
    r"(?:pull|take|draw|step)(?:s|ed|ing)?\s+(?:\w+\s+)?aside|(?:pulled|took|drew|stepped)\s+(?:\w+\s+)?aside|"
    r"texts?|texted|texting|messag(?:e|es|ed|ing)|DMs?|DM'd)\b",
    re.IGNORECASE,
)


def _normal(text):
    text = str(text or "").translate(_QUOTES).casefold()
    text = re.sub(r"[^\w' ]+", " ", text)
    return " ".join(text.split())


def _negation(word):
    return word in _NEGATIONS or word.endswith("n't")


def stems(text):
    """Content words of `text`, on their first five letters."""
    found = set()
    for word in re.findall(r"[a-z0-9]+(?:'[a-z]+)?", _normal(text)):
        word = word.removesuffix("'s")
        if len(word) < 3 or word in _STOP or _negation(word):
            continue
        found.add(word[:5])
    return found


def candidates(entries):
    """Every sentence of `entries` (messages with "speaker" and "segments"),
    plus each segment whole when it has several sentences, so a quote that
    runs over two sentences still matches. Each candidate is a dict: text,
    speaker, narrated (narration rather than speech), index (of the message
    in `entries`)."""
    found = []
    for index, entry in enumerate(entries):
        for position, segment in enumerate(entry.get("segments") or []):
            text = " ".join(str(segment.get("text") or "").split())
            if not text:
                continue
            narrated = segment.get("type") == "narration"
            parts = [part.strip() for part in _SENTENCE_END.split(text) if part and part.strip()]
            for part in parts:
                found.append({"text": part, "speaker": entry.get("speaker"), "narrated": narrated,
                              "index": index, "segment": position})
            if len(parts) > 1:
                found.append({"text": text, "speaker": entry.get("speaker"), "narrated": narrated,
                              "index": index, "segment": position})
    return found


def score(quote, text):
    """How much of `quote` the text holds: 1.0 for the same words in the
    same order, else the share of the quote's content words it contains."""
    quote_normal = _normal(quote)
    if not quote_normal:
        return 0.0
    if quote_normal in _normal(text):
        return 1.0
    wanted = stems(quote)
    if not wanted:
        return 0.0
    return len(wanted & stems(text)) / len(wanted)


def support(quote, found):
    """(the candidate that best supports `quote`, its score); the shorter
    candidate wins a tie. (None, 0.0) when there's nothing to compare."""
    best, best_score = None, 0.0
    for candidate in found:
        value = score(quote, candidate["text"])
        if value > best_score or (value == best_score and best is not None and value > 0
                                  and len(candidate["text"]) < len(best["text"])):
            best, best_score = candidate, value
    return best, best_score


def negation_left_out(quote, sentence):
    """Whether the sentence has a "not" (never, didn't...) just before the
    quoted words that the quote itself leaves out: "I'm not mocking you"
    quoted as "mocking you"."""
    quote_normal, sentence_normal = _normal(quote), _normal(sentence)
    position = sentence_normal.find(quote_normal) if quote_normal else -1
    if position < 0:
        return False
    before = sentence_normal[:position].split()[-3:]
    return any(_negation(word) for word in before) and not any(_negation(word) for word in quote_normal.split())


def is_question(sentence):
    return str(sentence or "").rstrip(" \"'”*)").endswith("?")


def is_proposal(sentence):
    """A suggestion, request or order ("Let's run it again", "You should
    apologize"): saying it is not doing it."""
    return bool(_PROPOSAL.search(str(sentence or "").translate(_QUOTES).lstrip(" \"'*")))


def is_private(text):
    """Words that keep something from the room: a whisper, a text, "alone
    with"."""
    return bool(_PRIVATE.search(str(text or "")))


def names(text, name):
    """Whether `text` names `name` (or their first name)."""
    labels = {name, name.split()[0]} if name and name.split() else set()
    return any(re.search(rf"\b{re.escape(label)}\b", str(text or ""), re.IGNORECASE) for label in labels)


def clip(text):
    """The sentence as shown in the log and /debug: one line, without the
    speech marks around it (a sentence cut from a line of speech keeps only
    one of them), at most EVIDENCE_LIMIT characters."""
    text = " ".join(str(text or "").split()).strip("\"“”").strip()
    return text if len(text) <= EVIDENCE_LIMIT else text[:EVIDENCE_LIMIT - 3].rstrip() + "..."
