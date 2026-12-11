"""Clean up formatting slips in a character's reply.

Small models often blur narration and speech. This module fixes what can be
fixed with plain text rules, so the engine never has to guess:

- repair_segments (before trimming): narration written without asterisks
  next to quoted speech, or inside quotation marks, becomes narration; lines
  the reply puts in another character's mouth ('"...," Malik says.') are
  dropped. Speech tags ('she says') stay with their quote.
- tidy_dialogue (after trimming): drops a speech tag left dangling when the
  trimmer or the token limit cut the text ('"Fine," she'), and closes a quote
  that ends on a comma.
- find_user_control: narration that decides the user character's reactions
  ("Eric flinches", "Eric's flustered face"), which the engine regenerates.
- parse_segments: splits any message into narration (*asterisks*) and
  dialogue segments.
- trim_segments: enforces a length tier's limits (length_profiles.py) when
  the model runs long.
"""

import re

from text_utils import split_sentences
from third_person import pronoun_set

_QUOTE = re.compile(r'"[^"]*(?:"|\Z)|“[^”]*(?:”|\Z)')
_TERMINAL = re.compile(r"[.!?…][\"'”’)\]]*$")
# A quote ending on one of these continues into a speech tag: '"Fine," she says.'
_OPEN_ENDINGS = (",", "—", "–", "-", "…", "...")
SPEECH_VERBS = (
    "says", "said", "asks", "asked", "adds", "added", "calls", "called", "shouts",
    "shouted", "snaps", "snapped", "replies", "replied", "mutters", "muttered",
    "yells", "yelled", "whispers", "whispered", "answers", "answered", "cuts in",
    "fires back", "shoots back", "counters", "countered", "murmurs", "murmured",
    "laughs", "growls", "drawls", "teases", "interrupts", "chimes in", "repeats",
    "repeated", "insists", "insisted", "admits", "admitted", "continues", "offers",
    "protests", "argues", "warns", "explains", "retorts", "scoffs", "jokes",
    "grumbles", "mumbles", "points out", "tells", "told", "sighs",
)


# Speech verbs that are also actions: "Bonnie laughs." alone is narration.
_ACTION_SPEECH_VERBS = {"laughs", "sighs", "scoffs", "growls", "jokes", "teases"}
_SAY = "|".join(
    re.escape(verb) for verb in sorted(SPEECH_VERBS, key=len, reverse=True)
    if verb not in _ACTION_SPEECH_VERBS
)
# A sentence that only says who spoke: "Coach Reyes says.", "she adds
# quietly.", "Sam says to Eric, tapping the tablet."
_BARE_TAG = re.compile(
    rf"^(?:(?:[A-Z][\w'’.-]*\s+){{0,2}}[A-Z][\w'’.-]*|[Hh]e|[Ss]he|[Tt]hey)\s+(?:\w+ly\s+)?(?:{_SAY})"
    rf"(?:\s+\w+ly)?(?:\s+to\s+\w+)?(?:,\s+\w+ing\b[^\"“”]*)?[.!]?$"
)


def is_bare_tag(sentence):
    """True if `sentence` is only a speech tag, with no line of its own."""
    return bool(_BARE_TAG.match(sentence.strip()))


# Words that only lead into the rest of a line; alone, they say nothing.
LEAD_INS = {
    "besides", "and", "but", "also", "plus", "look", "listen", "anyway", "so",
    "and another thing", "oh", "well", "still", "then", "and besides", "except",
}


def _pieces(text):
    """[(kind, text)] where kind is "quote" or "plain", in order."""
    pieces, position = [], 0
    for match in _QUOTE.finditer(text):
        if match.start() > position:
            pieces.append(["plain", text[position:match.start()]])
        pieces.append(["quote", match.group()])
        position = match.end()
    if position < len(text):
        pieces.append(["plain", text[position:]])
    return [piece for piece in pieces if piece[1].strip()]


def _inner(quote):
    return quote.strip().strip('"“”').strip()


def _has_quote(text):
    return '"' in text or "“" in text


def _starts_with_name(text, names):
    for name in names:
        match = re.match(rf"{re.escape(name)}\b('s)?\s+(\w+)", text)
        if match and match.group(2)[0].islower():
            return True
    return False


def _calls_by_name(text, name):
    """True when `text` speaks to `name`: the name set off by punctuation
    ("Oh stop lying, Bonnie;", "Bonnie, look."), not "I told Bonnie"."""
    first = name.split()[0]
    return bool(re.search(rf"(?:^|[,;:!?.]\s+)(?:{re.escape(name)}|{re.escape(first)})\s*(?:[,;:!?.]|$)", text))


def _speech_tag_for(text, names):
    """The name that `text` (a speech tag) gives the line to, if one of `names`."""
    lowered = text.lower()
    for name in names:
        if lowered.startswith(name.lower() + " "):
            rest = lowered[len(name) + 1:]
            if rest.startswith(SPEECH_VERBS) or re.match(r"\w+ly (" + "|".join(SPEECH_VERBS) + ")", rest):
                return name
    return None


def repair_segments(segments, speaker, others=()):
    """Separate unmarked narration from speech, and drop lines given to
    `others` (the rest of the cast, the user character, and the supporting
    cast's names and aliases).

    Returns (segments, report) where report is {"narration": n, "removed": [lines]}.
    Dialogue segments with no quotation marks are left alone: without quotes
    there's no telling speech from narration.
    """
    report = {"narration": 0, "removed": []}
    repaired = []
    for segment in segments:
        if segment["type"] != "dialogue" or not _has_quote(segment["text"]):
            repaired.append(segment)
            continue
        parts = _classify(_pieces(segment["text"]), speaker, others, report)
        if parts is None:
            repaired.append(segment)
        else:
            repaired.extend({"type": kind, "text": text} for kind, text in parts)
    return _tags_in_narration(repaired, others, report), report


def _tags_in_narration(segments, others, report):
    """A speech tag for someone else in its own narration segment gives
    them the quote next to it: a line after '*Maddie says, her voice low.*'
    (live, dec10b: Bonnie's reply ended '"I don't care about your ego if
    you keep feeding me goals like that." *Maddie says, her voice low and
    focused as she resets her stance.*', and the line was then read as
    Bonnie mocking Maddie). The quote and the tag go; the rest of the
    narration stays."""
    result = list(segments)
    index = 0
    while index < len(result):
        segment = result[index]
        if segment.get("type") == "narration":
            sentences = split_sentences(segment["text"].strip().strip("*").strip())
            first = sentences[0] if sentences else ""
            owner = _speech_tag_for(first, others) if first else None
            before = result[index - 1] if index > 0 else None
            after = result[index + 1] if index + 1 < len(result) else None
            quote = None
            if owner and first.rstrip().endswith((",", ":")) and len(sentences) == 1                     and after is not None and after.get("type") == "dialogue":
                quote = index + 1               # '*Maddie says,*' "Not now."
            elif owner and before is not None and before.get("type") == "dialogue" and _has_quote(before["text"]):
                quote = index - 1               # "Not now." '*Maddie says, flatly.*'
            if quote is not None:
                report["removed"].append(f"{result[quote]['text'].strip()} *{first}*")
                rest = " ".join(sentences[1:]).strip()
                result[index] = {**segment, "text": rest}
                del result[quote]
                index = quote
                continue
        index += 1
    return [segment for segment in result if segment["text"].strip()]


def _classify(pieces, speaker, others, report):
    """Turn a dialogue segment's pieces into [(type, text)], or None if
    nothing needed changing."""
    changed = False
    labelled = []          # [type, text] with type dialogue / narration / drop
    for index, (kind, text) in enumerate(pieces):
        stripped = text.strip()
        if kind == "dropped":      # a quote given to another character
            continue
        if kind == "quote":
            inner = _inner(stripped)
            if index > 0 and pieces[index - 1][0] == "quote" and _calls_by_name(inner, speaker):
                # '"Perfect touch." "Oh stop lying, Bonnie; the tablet shows
                # 4.2 seconds slower."' in Bonnie's reply (dec9f): a second
                # quote with no tag that speaks to her is someone else's line.
                report["removed"].append(stripped)
                changed = True
                continue
            if len(inner.split()) >= 5 and _starts_with_name(inner, [speaker]):
                labelled.append(["narration", inner])
                changed = True
            else:
                labelled.append(["dialogue", stripped])
            continue

        previous = pieces[index - 1] if index > 0 else None
        following = pieces[index + 1] if index + 1 < len(pieces) else None
        after_open_quote = (
            previous is not None and previous[0] == "quote"
            and _inner(previous[1]).endswith(_OPEN_ENDINGS)
        )
        sentences = split_sentences(stripped)
        for position, sentence in enumerate(sentences):
            first, last = position == 0, position == len(sentences) - 1
            is_tag = (
                sentence[0].islower()
                or (first and after_open_quote)
                or not _TERMINAL.search(sentence)
                # '"Fix it." Coach Reyes says.': a tag after a full stop is
                # still the quote's tag, not a narration beat.
                or (first and previous is not None and previous[0] == "quote" and is_bare_tag(sentence))
            )
            owner = _speech_tag_for(sentence, others)
            leads_in = last and following is not None and sentence.rstrip().endswith((",", ":"))
            if owner and leads_in:
                # 'Malik says, "Not now."': the next quote is Malik's.
                report["removed"].append(f"{sentence} {following[1].strip()}")
                labelled.append(["drop", sentence])
                pieces[index + 1] = ["dropped", following[1]]
                changed = True
                continue
            if owner and first and previous is not None and previous[0] == "quote" \
                    and labelled and labelled[-1][0] == "dialogue":
                # '"You were slow," Malik calls out.': the last quote is Malik's.
                report["removed"].append(f"{labelled[-1][1]} {sentence}")
                labelled[-1][0] = "drop"
                labelled.append(["drop", sentence])
                changed = True
                continue
            if is_tag:
                labelled.append(["dialogue", sentence])
            else:
                labelled.append(["narration", sentence])
                changed = True
    if not changed:
        return None

    parts = []
    for kind, text in labelled:
        if kind == "drop":
            continue
        if kind == "narration":
            report["narration"] += 1
            text = text.strip().strip("*").strip()
        if parts and parts[-1][0] == kind:
            parts[-1][1] += " " + text
        else:
            parts.append([kind, text])
    return [(kind, text) for kind, text in parts if text.strip()]


_PRONOUN_TAG = re.compile(
    r"^\W*(?:he|she|they)\s+(?:\w+ly\s+)?(?:" + "|".join(re.escape(verb) for verb in SPEECH_VERBS) + r")\b",
    re.I,
)


def _first_named(text, labels):
    """The person named first in `text`, as (label, is the voiced one), or
    None if nobody is named."""
    best = None
    for label, is_voice in labels:
        match = re.search(rf"(?<!\w){re.escape(label)}(?!\w)", text)
        if match and (best is None or match.start() < best[0]):
            best = (match.start(), (label, is_voice))
    return best[1] if best else None


def _could_be(tag, pronouns):
    """Whether a pronoun tag ("she says") can mean someone with `pronouns`
    ("he/him"; "" if unknown, which could be anyone)."""
    word = re.match(r"^\W*(\w+)", tag).group(1).lower()
    return not pronouns or word in pronouns.lower().replace(" ", "").split("/")


def keep_voice(segments, voice_labels, other_labels, pronouns=None):
    """When the narrator speaks for one side character, drop quotes with a
    pronoun tag ('"Log it," he says.') that points at someone else, judged
    by who the sentence before them is about, and whether the pronoun fits
    them (`pronouns`: {label: "he/him"}). A live walk-on line, '"…," she
    says.', after a sentence about Eric was dropped although Eric is "he".
    Lines tagged by name are handled by repair_segments. Returns (segments,
    removed lines)."""
    pronouns = pronouns or {}
    labels = [(label, True) for label in voice_labels] + [(label, False) for label in other_labels]
    removed, result, subject = [], [], None
    for segment in segments:
        if segment["type"] != "dialogue":
            sentences = split_sentences(segment["text"])
            if sentences:
                found = _first_named(sentences[-1], labels)
                subject = subject if found is None else found
            result.append(segment)
            continue
        pieces = _pieces(segment["text"])
        kept = []
        for index, (kind, text) in enumerate(pieces):
            following = pieces[index + 1] if index + 1 < len(pieces) else None
            if kind == "quote":
                tag = following[1] if following and following[0] == "plain" else ""
                if (subject is not None and not subject[1] and _PRONOUN_TAG.match(tag)
                        and _could_be(tag, pronouns.get(subject[0], ""))):
                    sentences = split_sentences(tag.strip())
                    removed.append(f"{text.strip()} {sentences[0]}")
                    pieces[index + 1] = ["plain", " ".join(sentences[1:])]
                    continue
                kept.append(text)
                continue
            if not _PRONOUN_TAG.match(text):
                found = _first_named(text, labels)
                subject = subject if found is None else found
            kept.append(text)
        text = " ".join(" ".join(piece.split()) for piece in kept if piece.strip())
        if text == " ".join(segment["text"].split()):
            result.append(segment)
        elif text:
            result.append({"type": "dialogue", "text": text})
    return result, removed


# "Sam's voice", "Sam Ortiz's sharp voice": the narration giving someone the line.
_VOICE_OF = r"(?:'s|’s)\s+(?:\w+\s+)?voice\b"
_ANY_SAY = "|".join(re.escape(verb) for verb in sorted(SPEECH_VERBS, key=len, reverse=True))


def _gives_voice(text, labels):
    """The label in `labels` that `text` (just before a quote) gives the line
    to: "Sam Ortiz's voice cuts through.", "Sam calls from the door:". The
    last such one wins, or None."""
    best = None
    for label in labels:
        pattern = rf"(?<!\w){re.escape(label)}(?:{_VOICE_OF}|\s+(?:\w+ly\s+)?(?:{_ANY_SAY})\b)"
        for match in re.finditer(pattern, text):
            if best is None or match.start() > best[0]:
                best = (match.start(), label)
    return best[1] if best else None


def _named(text, labels):
    return any(re.search(rf"(?<!\w){re.escape(label)}(?!\w)", text) for label in labels)


def name_the_voice(segments, voice_labels, side_labels):
    """When the narrator speaks for one side character, a quote that the
    words just before it give to another side character by name ("*Sam
    Ortiz's voice cuts through.*", "*Sam calls from the door:*") is the
    voiced person's own line under the wrong name if the reply never names
    the voiced person: that name becomes theirs (live, Dec 8, error 50:
    speaking for Owen Patel, the narrator wrote "Sam Ortiz's voice cut
    through", and memory kept "Sam Ortiz told Eric..."). If the reply does
    name them, the quote is someone else's and goes, like a pronoun line
    (keep_voice). Returns (segments, renamed, removed lines)."""
    voice_name = voice_labels[0]
    first = voice_name.split()[0]
    short = voice_name if "'" in first or "’" in first else first
    others = [label for label in side_labels if label not in voice_labels]
    if not others or not any(segment["type"] == "dialogue" for segment in segments):
        return segments, 0, []
    confused = not any(_named(segment["text"], voice_labels) for segment in segments)

    def rename(text, label):
        replacement = voice_name if " " in label else short
        return re.sub(rf"(?<!\w){re.escape(label)}(?!\w)", replacement, text)

    result, renamed, removed = [], 0, []
    for index, segment in enumerate(segments):
        following = segments[index + 1] if index + 1 < len(segments) else None
        if segment["type"] != "dialogue":
            sentences = split_sentences(segment["text"])
            label = _gives_voice(sentences[-1], others) if sentences else None
            leads = following is not None and following["type"] == "dialogue" \
                and following["text"].lstrip().startswith(('"', "“"))
            if label and leads and not _named(sentences[-1], voice_labels):
                if confused:
                    sentences[-1] = rename(sentences[-1], label)
                    segment = {**segment, "text": " ".join(sentences)}
                    renamed += 1
                else:
                    segments[index + 1] = {**following, "_drop_first": True}
            result.append(segment)
            continue
        pieces = _pieces(segment["text"])
        kept = []
        for position, (kind, text) in enumerate(pieces):
            if kind == "quote":
                before = pieces[position - 1][1] if position else ""
                label = _gives_voice(before, others) if position else None
                if (position == 0 and segment.get("_drop_first")) \
                        or (label and not confused and not _named(before, voice_labels)):
                    removed.append(text.strip())
                    continue
                kept.append(text)
                continue
            following_piece = pieces[position + 1] if position + 1 < len(pieces) else None
            label = _gives_voice(text, others) if following_piece and following_piece[0] == "quote" else None
            if label and confused and not _named(text, voice_labels):
                text = rename(text, label)
                renamed += 1
            kept.append(text)
        text = " ".join(" ".join(piece.split()) for piece in kept if piece.strip())
        if text:
            result.append({key: value for key, value in segment.items() if key != "_drop_first"} | {"text": text})
    return result, renamed, removed


def drop_bare_tags(segments):
    """Drop speech tags left with no line to tag ("Coach Reyes says."): a
    narration sentence that is only a tag, or one in dialogue with no
    quotes left. A segment emptied this way goes too."""
    result = []
    for segment in segments:
        if segment["type"] == "dialogue" and _has_quote(segment["text"]):
            result.append(segment)
            continue
        sentences = split_sentences(segment["text"])
        kept = [sentence for sentence in sentences if not is_bare_tag(sentence)]
        if len(kept) == len(sentences):
            result.append(segment)
        elif kept:
            result.append({**segment, "text": " ".join(kept)})
    return result


# Error 12 (seen once, Dec 6: "a指尖" in English narration): characters of
# scripts an English story doesn't use (CJK, kana, Hangul), and their stray
# fullwidth punctuation.
_FOREIGN = re.compile(r"[　-〿぀-ヿ㐀-䶿一-鿿가-힯＀-￯]+")
_LATIN = re.compile(r"[A-Za-z]")
_FULLWIDTH = str.maketrans({"。": ".", "，": ",", "、": ",", "！": "!", "？": "?", "：": ":", "；": ";",
                            "（": "(", "）": ")", "「": '"', "」": '"', "『": '"', "』": '"'})


def strip_foreign(segments):
    """Remove stray CJK, kana and Hangul runs from a reply written in Latin
    script (error 12). Returns (segments, count of runs removed). A reply
    mostly in one of those scripts is left alone: that's a story in it."""
    text = " ".join(segment.get("text", "") for segment in segments).translate(_FULLWIDTH)
    runs = _FOREIGN.findall(text)
    if not runs or sum(map(len, runs)) * 4 > len(_LATIN.findall(text)):
        return segments, 0
    cleaned = []
    for segment in segments:
        fixed = segment.get("text", "").translate(_FULLWIDTH)
        fixed = _FOREIGN.sub(" ", fixed)
        fixed = re.sub(r"[ \t]{2,}", " ", fixed)
        fixed = re.sub(r"\s+([,.;:!?])", r"\1", fixed).strip()
        if fixed.strip('"“”*').strip():
            cleaned.append({**segment, "text": fixed})
    return cleaned, len(runs)


def tidy_dialogue(segments):
    """Remove speech-tag fragments left at the end of dialogue, and close a
    final quote that ends on a comma. Keeps the reply if tidying empties it."""
    original = segments
    segments = list(segments)
    # A tag the token limit cut off at the very end, written as narration:
    # '"Besides," *she adds, finally glancing over her shoulder,*' (live,
    # Dec 7). Lowercase and unfinished, it tags nothing.
    while segments and segments[-1]["type"] == "narration" and len(segments) > 1:
        tail = segments[-1]["text"].strip()
        if tail[:1].islower() and not _TERMINAL.search(tail):
            segments.pop()
        else:
            break
    tidied = []
    for index, segment in enumerate(segments):
        if segment["type"] != "dialogue":
            tidied.append(segment)
            continue
        text = segment["text"].strip()
        if not _has_quote(text):
            # An orphaned tag such as "she" or "she adds, loud enough to carry,".
            if text[:1].islower() and not _TERMINAL.search(text):
                continue
            tidied.append(segment)
            continue
        # Cut an unfinished tag after the last quote: '"Fine," she adds, turning'.
        last_quote = list(_QUOTE.finditer(text))[-1]
        tail = text[last_quote.end():]
        if tail.strip() and not _TERMINAL.search(tail.strip()):
            text = text[:last_quote.end()]
        # A final quote ending on a comma now leads nowhere, unless the next
        # segment carries its tag ('"Fine," *she says, turning away.*'). A
        # bare connector ('"Besides,"') is dropped; anything else is closed.
        following = segments[index + 1] if index + 1 < len(segments) else None
        last_quote = list(_QUOTE.finditer(text))[-1]
        if not (following and following["text"][:1].islower()) \
                and re.search(r",\s*[\"”]$", last_quote.group()):
            if _inner(last_quote.group()).rstrip(",").lower() in LEAD_INS:
                text = text[:last_quote.start()].rstrip()
                if not text:
                    continue
            else:
                text = re.sub(r",(\s*[\"”])$", r".\1", text)
        tidied.append(segment if text == segment["text"].strip() else {"type": "dialogue", "text": text})
    return tidied or original


# ----- the user character's reactions ---------------------------------------

REACTION_VERBS = (
    "flinch", "blush", "flush", "redden", "freeze", "froze", "stiffen", "tense",
    "gasp", "wince", "swallow", "gulp", "stammer", "stutter", "splutter",
    "sputter", "falter", "hesitate", "gape", "squirm", "fidget", "shiver",
    "tremble", "shudder", "laugh", "chuckle", "smile", "grin", "smirk", "nod",
    "shrug", "sigh", "frown", "scowl", "groan", "panic", "relent", "agree",
    "give in", "gives in", "back down", "backs down", "back away", "backs away",
    "step back", "steps back", "look away", "looks away", "look down", "looks down",
    "feel", "felt", "realize", "realise", "decide", "wonder", "turn red", "turns red",
    "go red", "goes red", "go pale", "goes pale", "go quiet", "goes quiet",
    "fall silent", "falls silent", "fell silent",
)
FEELING_WORDS = (
    "flustered", "embarrassed", "nervous", "startled", "stunned", "shocked",
    "surprised", "flushed", "reddening", "blushing", "pale", "guilty", "sheepish",
    "wounded", "panicked", "worried", "confused", "terrified", "scared",
    "frightened", "awkward", "uncomfortable", "reaction", "expression",
    "embarrassment", "discomfort", "surprise", "shock", "confusion", "panic",
    "nerves", "blush", "flinch", "wince",
)
BODY_WORDS = ("face", "cheeks", "ears", "jaw", "eyes", "voice", "hands", "neck")
BODY_CHANGES = (
    "flush", "redden", "burn", "go red", "goes red", "turn red", "turns red",
    "tighten", "drop", "widen", "crack", "shake", "tremble", "pale", "harden",
    "soften", "light up", "lights up", "fall", "falls",
)


def _alternatives(words):
    return "|".join(re.escape(word) for word in sorted(words, key=len, reverse=True))


def _user_patterns(user_name):
    name = re.escape(user_name)
    verbs = _alternatives(REACTION_VERBS)
    return [
        # "Eric flinches", "makes Eric blush", "Eric visibly stiffens"
        re.compile(rf"\b{name}\b(?!'s)\s+(?:\w+ly\s+)?(?:{verbs})(?:s|es|ed|d|ing)?\b", re.I),
        # "Eric's flustered face", "Eric's reaction"
        re.compile(rf"\b{name}['’]s\s+(?:\w+\s+)?(?:{_alternatives(FEELING_WORDS)})\b", re.I),
        # "Eric's cheeks redden"
        re.compile(
            rf"\b{name}['’]s\s+(?:{_alternatives(BODY_WORDS)})\s+(?:\w+ly\s+)?"
            rf"(?:{_alternatives(BODY_CHANGES)})(?:s|es|ed|d|ing)?\b",
            re.I,
        ),
        # "a flustered Eric", "Eric, flustered,"
        re.compile(rf"\b(?:{_alternatives(FEELING_WORDS[:18])})\s+{name}\b", re.I),
        re.compile(rf"\b{name},\s+(?:{_alternatives(FEELING_WORDS[:18])})\b", re.I),
    ]


def _pronoun_patterns(words):
    """The reaction patterns with the user's pronouns in place of the name:
    "he flinches", "makes him blush", "his flustered face", "his cheeks
    redden". Each match's start is the pronoun."""
    verbs = _alternatives(REACTION_VERBS)
    person = rf"(?:{words['subject']}|{words['object']})"
    possessive = words["possessive"]
    return [
        re.compile(rf"\b{person}\b\s+(?:\w+ly\s+)?(?:{verbs})(?:s|es|ed|d|ing)?\b", re.I),
        re.compile(rf"\b{possessive}\s+(?:\w+\s+)?(?:{_alternatives(FEELING_WORDS)})\b", re.I),
        re.compile(
            rf"\b{possessive}\s+(?:{_alternatives(BODY_WORDS)})\s+(?:\w+ly\s+)?"
            rf"(?:{_alternatives(BODY_CHANGES)})(?:s|es|ed|d|ing)?\b",
            re.I,
        ),
    ]


def _means_user(before, user_name, rivals):
    """Whether a pronoun after the text `before` can only mean the user:
    nobody else here shares it, or the user is the last of those who do to
    be named before it."""
    if not rivals:
        return True
    last, position = None, -1
    for name in [user_name, *rivals]:
        for match in re.finditer(rf"(?<!\w){re.escape(name)}(?!\w)", before):
            if match.start() > position:
                last, position = name, match.start()
    return last == user_name


def _user_wrote(match, user_name, user_text):
    """Whether the user's own message already narrated this reaction: it
    names them and uses the same reaction word ("*Eric's face reddens*")."""
    stem = match.group(0).split()[-1].lower()[:5]
    return user_name.lower() in user_text and re.search(rf"\b{re.escape(stem)}", user_text) is not None


def find_user_control(segments, user_name, latest_user_message="", user_pronouns="", others=None):
    """Narration sentences that decide `user_name`'s reactions or feelings.

    A reaction the user already narrated ("*Eric laughs*") may be restated.
    With `user_pronouns` ("he/him") and `others` (everyone else here,
    speaker included, mapped to their pronouns), a reaction written with a
    pronoun ("his face reddens") counts too, when the pronoun can only mean
    the user (ROADMAP error 8).
    Returns the offending sentences.
    """
    patterns = _user_patterns(user_name)
    words = pronoun_set(user_pronouns) if user_pronouns else None
    pronoun_patterns = _pronoun_patterns(words) if words and words["subject"] != "they" else []
    rivals = [
        name for name, pronouns in (others or {}).items()
        if name != user_name and (not pronouns or pronoun_set(pronouns)["subject"] == (words or {}).get("subject"))
    ]
    user_text = latest_user_message.lower()
    found = []
    for segment in segments:
        if segment["type"] != "narration":
            continue
        previous = ""
        for sentence in split_sentences(segment["text"]):
            flagged = False
            for pattern in patterns:
                match = pattern.search(sentence)
                if not match:
                    continue
                if _user_wrote(match, user_name, user_text):
                    continue
                flagged = True
                break
            for pattern in [] if flagged else pronoun_patterns:
                match = pattern.search(sentence)
                if not match or not _means_user(previous + " " + sentence[:match.start()], user_name, rivals):
                    continue
                if _user_wrote(match, user_name, user_text):
                    continue
                flagged = True
                break
            if flagged:
                found.append(sentence)
            previous = sentence
    return found


def remove_narration(segments, unwanted):
    """Drop the `unwanted` narration sentences; empty beats go too."""
    unwanted = set(unwanted)
    kept_segments = []
    for segment in segments:
        if segment["type"] != "narration":
            kept_segments.append(segment)
            continue
        sentences = split_sentences(segment["text"])
        kept = [sentence for sentence in sentences if sentence not in unwanted]
        if len(kept) == len(sentences):
            kept_segments.append(segment)
        elif kept:
            kept_segments.append({"type": "narration", "text": " ".join(kept)})
    return kept_segments


# ----- parsing and trimming -------------------------------------------------------

_QUOTED_LINE = re.compile(r'"[^"\n]*"|“[^”\n]*”')
_EMPHASIS = re.compile(r"(?<!\*)\*(?!\*)([^*\n]+?)(?<!\*)\*(?!\*)")


def _unstar_emphasis(text):
    """Remove the asterisks from short emphasis inside closed quotations.
    Only words without closing punctuation count, so a narration beat
    caught between unbalanced quotes ('*She waves.*') is left alone."""
    def unstar(match):
        inner = match.group(1)
        if len(inner.split()) <= 4 and not _TERMINAL.search(inner.strip()):
            return inner
        return match.group(0)

    return _QUOTED_LINE.sub(lambda quote: _EMPHASIS.sub(unstar, quote.group(0)), text)


def parse_segments(text):
    """Separate single-asterisk narration from ordinary dialogue.

    Short *emphasis* inside a quotation ('"Unlike *some people*, I..."')
    is speech, not narration: its asterisks are dropped first."""
    text = _unstar_emphasis(text)
    segments = []
    pattern = r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)"
    last_position = 0

    for match in re.finditer(pattern, text, re.DOTALL):
        dialogue = text[last_position:match.start()].strip()
        if dialogue:
            segments.append({"type": "dialogue", "text": dialogue})

        narration = match.group(1).strip()
        if narration:
            segments.append({"type": "narration", "text": narration})

        last_position = match.end()

    remaining = text[last_position:].strip()
    if remaining:
        segments.append({"type": "dialogue", "text": remaining})

    if not segments and text.strip():
        segments.append({"type": "dialogue", "text": text.strip()})

    return segments


def _balance_quotes(text):
    """Close a quotation left open when trimming cut through a quote."""
    if text.count('"') % 2:
        text += '"'
    if text.count("“") > text.count("”"):
        text += "”"
    return text


def trim_segments(segments, profile):
    """Enforce a tier's length limits on parsed segments.

    This is a backstop for when the model ignores the length instruction.
    Narration beats beyond the limit are dropped, each beat is cut to the
    sentence limit, and dialogue stops once the sentence budget is spent.
    An unfinished fragment at the very end of the response (from hitting
    the token limit) is dropped when other content exists. A profile with a
    "word_limit" also ends at the sentence that would pass it.
    """
    words_left = profile.get("word_limit")
    narration_left = profile["narration_beats"]
    dialogue_left = profile["dialogue_sentences"]
    trimmed = []
    last_index = len(segments) - 1

    for index, segment in enumerate(segments):
        sentences = split_sentences(segment["text"])
        original_count = len(sentences)
        if (
            index == last_index
            and sentences
            and not _TERMINAL.search(sentences[-1])
            and (len(sentences) > 1 or (segment["type"] == "dialogue" and trimmed))
        ):
            sentences = sentences[:-1]

        if segment["type"] == "narration":
            if narration_left <= 0:
                continue
            kept = sentences[:profile["narration_sentences"]]
            narration_left -= 1
        else:
            if dialogue_left <= 0:
                continue
            kept = sentences[:dialogue_left]
            dialogue_left -= len(kept)

        if words_left is not None:
            fitting = []
            for sentence in kept:
                words_left -= len(sentence.split())
                if words_left < 0:
                    break
                fitting.append(sentence)
            kept = fitting

        if kept:
            # Keep the original text (and its line breaks) when nothing was cut.
            text = (
                segment["text"]
                if len(kept) == original_count
                else _balance_quotes(" ".join(kept))
            )
            trimmed.append({"type": segment["type"], "text": text})
        if words_left is not None and words_left < 0:
            break

    # Never trim a non-empty response down to nothing.
    return trimmed or segments[:1]
