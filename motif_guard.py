"""Motif guard: spot words the characters keep coming back to.

A 9B model latches onto an image and replays it: in the Dec 6 long run it was
"glitter", "click" and "spreadsheet" turn after turn, and Maddie picked up
"babe" from Bonnie. The echo guard doesn't see it, because no sentence is
copied: only one word comes back. So before each reply, the recent AI
messages are scanned for content words used in at least MIN_MESSAGES of the
last RECENT_MESSAGES, and the prompt asks the speaker to leave them out this
turn (prompts.py, "OVERUSED LATELY").

Never flagged:
- common words ("know", "right", "eyes"; COMMON_WORDS) and proper nouns
  (a word never seen in lowercase is a name or a place);
- `exempt` words: names, places, the story's premise, and what the user
  said lately (when the user keeps talking about the ball, so may everyone).
A word from the speaker's own card (`signature`: voice lines, speech style)
is part of how they talk, so it takes SIGNATURE_MESSAGES uses, not
MIN_MESSAGES: Maddie may mention her spreadsheet, not in every line.

Words match on their first five letters, so "glitter" and "glittery" count
as one.

Verbal tics (Dec 10, error 31 again): the quoted words in a card's speech
style ('babe', 'obviously', 'princess') are how a character talks, but the
dec9b long play had Bonnie say "babe" in 17 of her 25 replies, and the
note above never fired: four characters share the window, so her own tic
rarely reached SIGNATURE_MESSAGES there. So, besides the window:
- a speaker's own tic is flagged when they used it in either of their own
  last OWN_RECENT messages (`own`), so it comes at most every third reply
  (replayed on dec9b: Bonnie's "babe" from 15 replies to 8);
- another character's tic is flagged for the speaker as soon as it is in the
  window (`borrowed`): Maddie picking up Bonnie's "babe" is a mix-up, not
  her voice.
A note alone doesn't hold a 9B model, so a flagged tic used as a tag-on
(", babe.", "Obviously, ...", "Babe, no.") is also cut from the reply
(strip_tics). A tic inside a sentence's grammar ("I literally ran") stays,
as do all other words: for them it is a note, not a filter.
"""

import re
from collections import Counter, defaultdict

RECENT_MESSAGES = 8
MIN_MESSAGES = 3
SIGNATURE_MESSAGES = 4
MOST_WORDS = 4
STEM = 5
OWN_RECENT = 2
OWN_TIC_MESSAGES = 1

COMMON_WORDS = set("""
about above across actually after again against almost alone along already also always another
anyone anything around asks away back because been before behind being below best better between
both bring call came can't cannot come comes coming could couldn't didn't does doesn't doing done
don't down each enough even ever every everyone everything exactly face feel feels fine first
from gets getting give given gives glance glances going gonna good gotta guess hand hands hard
have head hear here hers herself himself hold honestly into it's just keep keeps kind know knows
last least leave left let's like little long look looked looking looks made make makes many maybe
mean means might mine moment more most much must myself need needs never next nice nothing okay
once only other ours over pretty quite rather real really right said same says seems shall
she's should shoulder shoulders side since small some someone something sorry still such sure
take takes talk tell than thank thanks that that's their theirs them then there there's these
they they're thing things think this those though through time today tonight told totally
toward towards turn turns under until upon very voice wait want wanted wants wasn't watch
we're well went were what what's when where which while who's whole will with without won't
word words would wouldn't yeah years you'd you'll you're your yours yourself
eyes nods nod shrug shrugs smile smiles says breath beat
""".split())

_WORD = re.compile(r"[A-Za-z][A-Za-z'’-]*")


def _words(text):
    """(word, lowercase form) pairs, possessives dropped ("Roberts's")."""
    for match in _WORD.finditer(text or ""):
        word = match.group().replace("’", "'").strip("'-")
        if word.lower().endswith("'s"):
            word = word[:-2]
        if len(word) > 3 and "'" not in word:
            yield word, word.lower()


def stems(text):
    """The STEM-letter stems of the content words in `text`."""
    return {low[:STEM] for _, low in _words(text) if low not in COMMON_WORDS}


_TIC = re.compile(r"['‘]([A-Za-z][A-Za-z ]*?)['’]")


def tics(speech_style):
    """The quoted words of a card's speech style ('babe', 'baby girl'),
    lowercase. Longer quotes are examples of a manner, and capitalized ones
    names ('Roberts'), not tics."""
    return [match.group(1).lower() for match in _TIC.finditer(speech_style or "")
            if len(match.group(1).split()) <= 2 and not match.group(1)[0].isupper()]


def _uses(text, tic):
    return re.search(rf"(?<![\w'’]){re.escape(tic)}(?![\w'’])", text or "", re.IGNORECASE) is not None


def overused_words(texts, exempt="", signature="", own=(), own_tics=(), borrowed=()):
    """Words to warn about, most used first (at most MOST_WORDS).

    `texts` are the recent AI messages' text, oldest first (only the last
    RECENT_MESSAGES count); `exempt` and `signature` are free text whose
    words are never flagged / flagged only at SIGNATURE_MESSAGES uses.
    `own` are the speaker's own recent messages, `own_tics` the speaker's
    tics and `borrowed` other characters' tics (see the module notes): those
    come first in the list."""
    found = []
    for tic in own_tics:
        if sum(_uses(text, tic) for text in list(own)[-OWN_RECENT:]) >= OWN_TIC_MESSAGES:
            found.append(tic)
    mine = {tic.lower() for tic in own_tics}
    for tic in borrowed:
        if tic.lower() not in mine and tic not in found and any(
                _uses(text, tic) for text in texts[-RECENT_MESSAGES:]):
            found.append(tic)
    counts, forms, lowercase = Counter(), defaultdict(Counter), set()
    for text in texts[-RECENT_MESSAGES:]:
        seen = set()
        for word, low in _words(text):
            if low in COMMON_WORDS:
                continue
            stem = low[:STEM]
            forms[stem][low] += 1
            if word == low:
                lowercase.add(stem)
            if stem not in seen:
                seen.add(stem)
                counts[stem] += 1
    skip, card = stems(exempt), stems(signature)
    flagged = {tic[:STEM] for tic in found}
    for stem, uses in counts.most_common():
        if stem in skip or stem not in lowercase:
            continue
        if stem in flagged:
            continue
        if uses >= (SIGNATURE_MESSAGES if stem in card else MIN_MESSAGES):
            found.append(forms[stem].most_common(1)[0][0])
    return found[:MOST_WORDS]


# The motif report (error 76, Eric, Dec 10: "track the overused lately words
# and motifs in /debug: the phrase, number of uses in the last 20 turns, the
# character who said it"). Measuring only: nothing is cut or regenerated for
# a motif (that is an optional future task in ROADMAP). Live, dec10c: "spinning
# (his) football" came back in 9 replies from three speakers, "the sticky
# floor", "guarding", "twenty bucks"; the OVERUSED LATELY note named words one
# at a time, and only for the next speaker.
REPORT_TURNS = 20
REPORT_MIN_MESSAGES = 3
REPORT_MOST = 8
# Short words that may sit inside a motif ("spinning his football").
_LINKS = {"his", "her", "their", "the", "a", "an", "my", "your", "its", "of", "on", "in"}


def _phrases(text, skip):
    """The motif candidates of one message: content-word stems, and pairs of
    content words next to each other (with at most one short word between:
    "spinning his football"), as {key: surface form}."""
    found = {}
    tokens = [(m.group(), m.group().lower()) for m in re.finditer(r"[A-Za-z][A-Za-z'’-]*", text or "")]
    content = []   # (position, word, low) of content words
    for index, (word, low) in enumerate(tokens):
        low = low.replace("’", "'")
        if low.endswith("'s"):
            low, word = low[:-2], word[:-2]
        if len(low) <= 3 or "'" in low or low in COMMON_WORDS or low[:STEM] in skip or word != word.lower():
            continue
        content.append((index, word, low))
        found.setdefault(low[:STEM], low)
    for (i, _, a), (j, _, b) in zip(content, content[1:]):
        gap = [tokens[k][1] for k in range(i + 1, j)]
        if j - i == 1 or (j - i == 2 and gap[0] in _LINKS):
            key = f"{a[:STEM]} {b[:STEM]}"
            found.setdefault(key, " ".join([a, *gap, b]))
    return found


def motif_report(messages, exempt="", turns=REPORT_TURNS):
    """Phrases and words the AI replies keep coming back to.

    `messages` are the thread's entries as (message_type, speaker, text),
    oldest first; the AI replies of the last `turns` user turns count.
    Returns [{"phrase", "uses", "by": {speaker: uses}}], most used first:
    a pair of words in REPORT_MIN_MESSAGES replies or more, and a single
    word in that many replies that no listed pair already covers. Names,
    places and `exempt` words never count."""
    window, users = [], 0
    for kind, speaker, text in reversed(list(messages)):
        if kind == "user":
            users += 1
            if users >= turns:
                break
            continue
        window.append((speaker, text))
    window.reverse()
    skip = stems(exempt)
    uses, by, forms = Counter(), defaultdict(Counter), defaultdict(Counter)
    for speaker, text in window:
        for key, form in _phrases(text, skip).items():
            uses[key] += 1
            by[key][speaker] += 1
            forms[key][form] += 1
    pairs = [key for key in uses if " " in key and uses[key] >= REPORT_MIN_MESSAGES]
    covered = {part for key in pairs for part in key.split()}
    words = [key for key in uses if " " not in key and uses[key] >= REPORT_MIN_MESSAGES + 1
             and key not in covered]
    keys = sorted(pairs + words, key=lambda key: (-uses[key], " " not in key, key))[:REPORT_MOST]
    return [{"phrase": forms[key].most_common(1)[0][0], "uses": uses[key], "by": dict(by[key].most_common())}
            for key in keys]


def strip_tics(segments, words):
    """Cut the tics in `words` from dialogue where they are only tagged on:
    ", babe." -> ".", "Babe, no." -> "No.", "Sure, babe, but" -> "Sure, but",
    "Obviously." alone -> gone. A segment left with no words goes too.
    Returns (segments, number of cuts)."""
    if not words:
        return segments, 0
    body = "|".join(re.escape(word) for word in sorted(words, key=len, reverse=True))
    trailing = re.compile(rf",\s*(?:{body})(?=\s*[,.!?;:…—-]|\s*[\"”]|\s*$)", re.IGNORECASE)
    leading = re.compile(rf"(^|[\"“]|[.!?…]\s+|\b(?:but|and|so|look|oh|okay|well)\s+)(?:{body}),\s*(\w)",
                         re.IGNORECASE)
    alone = re.compile(rf"(^|[\"“]|[.!?…]\s+)(?:{body})[.!?]+(?:\s+|(?=[\"”])|$)", re.IGNORECASE)
    result, cuts = [], 0
    for segment in segments:
        if segment.get("type") != "dialogue":
            result.append(segment)
            continue
        text = segment["text"]
        text, n1 = trailing.subn("", text)
        text, n2 = alone.subn(lambda m: m.group(1), text)

        def lead(match):
            head, first = match.group(1), match.group(2)
            starts = not head.strip() or head.strip() in '"“' or head.strip()[-1] in ".!?…"
            return head + (first.upper() if starts else first)
        text, n3 = leading.subn(lead, text)
        if n1 + n2 + n3 == 0:
            result.append(segment)
            continue
        cuts += n1 + n2 + n3
        text = re.sub(r"(^|\s)(?:\"\s*\"|“\s*”)(?=\s|$)", r"\1", text).strip()
        text = re.sub(r"\s{2,}", " ", text)
        text = re.sub(r"\s+([\"”])(?=\s|$)", r"\1", text)
        if re.search(r"[A-Za-z]", text):
            result.append({**segment, "text": text})
    return result, cuts
