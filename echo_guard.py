"""Echo guard: catch a reply that repeats lines already said.

A reply's dialogue is checked against recent messages and the speaker's own
voice_lines. conversation.py regenerates a copied reply once; if the retry
copies too, the copied sentences are cut with remove_sentences."""

import re
from difflib import SequenceMatcher

from text_utils import split_sentences

ECHO_WINDOW = 8              # recent messages a reply is checked against
ECHO_SENTENCE_WORDS = 4      # shorter sentences ("Fine.", "Seriously?") may repeat
ECHO_SENTENCE_RATIO = 0.9
ECHO_MESSAGE_RATIO = 0.85
# Openers too common to count as copying when two characters share one.
COMMON_OPENERS = {
    "yeah", "yes", "no", "nope", "what", "fine", "okay", "ok", "oh", "please",
    "wait", "right", "sure", "really", "seriously", "hey", "well", "um", "uh",
    "huh", "hmm", "god", "oh my god", "whatever", "thanks", "sorry",
}


def plain_words(text):
    """Lowercase words only, for comparing lines."""
    return " ".join(re.sub(r"[^\w\s']", " ", text.lower().replace("’", "'")).split())


def dialogue_sentences(segments):
    return [
        sentence
        for segment in segments if segment["type"] == "dialogue"
        for sentence in split_sentences(segment["text"])
        if plain_words(sentence)
    ]


def _similar(a, b):
    return SequenceMatcher(None, a, b).ratio()


def find_echoes(segments, earlier, openers=(), extra_lines=()):
    """Dialogue sentences in `segments` that repeat an earlier line.

    `earlier` is a list of (speaker, segments). A reply whose whole dialogue
    matches an earlier message's is an echo as a whole; otherwise a sentence
    of ECHO_SENTENCE_WORDS or more words is an echo if it (nearly) matches an
    earlier sentence or one of `extra_lines`. A reply that opens with the
    same short line as one of `openers` (the first lines of recent replies)
    is an echo too. Returns [(sentence, speaker)], where
    speaker is who said it first (None for `extra_lines`).
    """
    sentences = dialogue_sentences(segments)
    if not sentences:
        return []
    whole = plain_words(" ".join(sentences))
    old_sentences = []
    for speaker, old_segments in earlier:
        old = dialogue_sentences(old_segments)
        old_whole = plain_words(" ".join(old))
        if len(whole.split()) >= 2 and old_whole and _similar(whole, old_whole) >= ECHO_MESSAGE_RATIO:
            # Mostly a copy: flag the copied sentences, keeping anything new.
            copied = [
                (sentence, speaker) for sentence in sentences
                if f" {plain_words(sentence)} " in f" {old_whole} "
            ]
            return copied or [(sentence, speaker) for sentence in sentences]
        old_sentences.extend((plain_words(sentence), speaker) for sentence in old)
    for line in extra_lines:
        # Voice lines mix narration and speech; compare their spoken parts.
        spoken = re.sub(r"\*[^*]*\*", " ", line)
        old_sentences.extend((plain_words(sentence), None) for sentence in split_sentences(spoken))

    echoes = []
    for index, sentence in enumerate(sentences):
        plain = plain_words(sentence)
        source = _copied_from(plain, old_sentences)
        if source is None and index == 0 and plain not in COMMON_OPENERS:
            source = next(
                ((speaker,) for speaker, opener in openers if plain_words(opener) == plain),
                None,
            )
        if source is not None:
            echoes.append((sentence, source[0]))
    return echoes


def _copied_from(plain, old_sentences):
    """(speaker,) for the earlier sentence `plain` copies, or None."""
    if len(plain.split()) < ECHO_SENTENCE_WORDS:
        return None
    for old, speaker in old_sentences:
        if len(old.split()) >= ECHO_SENTENCE_WORDS and (
            old == plain
            or _similar(plain, old) >= ECHO_SENTENCE_RATIO
            # A whole earlier sentence inside a longer one: '"Don't look at
            # the lens," Jamie says, adjusting his zoom.'
            or f" {old} " in f" {plain} "
        ):
            return (speaker,)
    return None


def _fix_quotes(text):
    """Re-pair quotation marks after sentences were cut out of a line."""
    if text.count('"') % 2:
        text = text + '"' if text.startswith('"') else '"' + text
    opens, closes = text.count("“"), text.count("”")
    if opens > closes:
        text += "”"
    elif closes > opens:
        text = "“" + text
    return text


def remove_sentences(segments, unwanted):
    """Drop the `unwanted` dialogue sentences. Narration is kept."""
    unwanted = {plain_words(sentence) for sentence in unwanted}
    kept_segments = []
    for segment in segments:
        if segment["type"] != "dialogue":
            kept_segments.append(segment)
            continue
        sentences = split_sentences(segment["text"])
        kept = [s for s in sentences if plain_words(s) not in unwanted]
        if len(kept) == len(sentences):
            kept_segments.append(segment)
        elif kept:
            kept_segments.append({"type": "dialogue", "text": _fix_quotes(" ".join(kept))})
    return kept_segments
