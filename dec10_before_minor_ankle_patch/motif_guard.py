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

It is a note, not a filter: nothing is cut. Words match on their first
five letters, so "glitter" and "glittery" count as one.
"""

import re
from collections import Counter, defaultdict

RECENT_MESSAGES = 8
MIN_MESSAGES = 3
SIGNATURE_MESSAGES = 4
MOST_WORDS = 4
STEM = 5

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


def overused_words(texts, exempt="", signature=""):
    """Words to warn about, most used first (at most MOST_WORDS).

    `texts` are the recent AI messages' text, oldest first (only the last
    RECENT_MESSAGES count); `exempt` and `signature` are free text whose
    words are never flagged / flagged only at SIGNATURE_MESSAGES uses."""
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
    found = []
    for stem, uses in counts.most_common():
        if stem in skip or stem not in lowercase:
            continue
        if uses >= (SIGNATURE_MESSAGES if stem in card else MIN_MESSAGES):
            found.append(forms[stem].most_common(1)[0][0])
    return found[:MOST_WORDS]
