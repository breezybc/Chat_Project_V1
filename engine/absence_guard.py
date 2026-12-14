"""Absence guard: replies that treat someone who isn't here as present.

Error 77 (Eric, Dec 10): "Characters and side characters who are physically
absent should not participate or be treated as present unless explicitly
brought into the scene. Side characters should not be discussed in the
conversation where they are not present; only Maddie, Bonnie and Malik can be
discussed despite not being present (they should not hear the
conversation)." Live, dec10c: Maddie had Priya "waiting in the living room",
"Priya needs a ride", while Priya was never in the scene.

The model reads; Python checks. The prompt says who isn't here (option b:
conversation.py adds a NOT HERE line to the scene state). This module finds
the sentences of a draft that break it, for _check_reply's one regeneration
and then the cut:

- "side": a sentence naming a supporting character who isn't part of this
  scene at all (the user hasn't brought them up or in since the scene began);
- "away": a sentence that places someone absent in the scene: narration with
  them doing something here ("*Malik leans on the counter*", "*Priya laughs*"),
  or words saying they are here or close by ("Malik's waiting in the living
  room", "Priya is right outside"). Talking about them is fine: "Malik would
  hate this", "Malik's been weird all week".

Not a claim of presence: a text, a call, a photo or a screen ("Malik texts
her"), or something imagined, remembered or wished ("she pictures Malik
laughing"). English only; names match whole words, case as written.
"""

import re

from text_utils import split_sentences

KINDS = ("side", "away")

# Narration: the absent person as the one doing something. Verbs that are not
# physical presence ("Malik has a game", "Malik needs space") don't count.
_NOT_PRESENCE_VERBS = {
    "has", "had", "does", "did", "needs", "needed", "wants", "wanted", "thinks", "thought", "knows",
    "knew", "likes", "liked", "hates", "hated", "loves", "loved", "seems", "seemed", "means", "meant",
    "deserves", "owes", "owed", "texts", "texted", "calls", "called", "messages", "messaged", "emails",
    "emailed", "posts", "posted", "sends", "sent", "plays", "played", "lives", "lived", "works", "worked",
    "goes", "went", "left", "leaves", "wishes", "hopes", "hoped", "decided", "decides", "remembers",
    "forgets", "forgot", "promised", "promises", "used", "uses", "is", "was", "always", "never",
}
# "is/was ..." words that put someone here.
_HERE_STATE = (
    r"(?:(?:still|just|already|right|now|probably)\s+)*"
    r"(?:here|right\s+here|over\s+there|there\s+by|waiting|standing|sitting|leaning|lying|hovering|"
    r"perched|sprawled|watching|listening|in\s+the\s+(?:kitchen|living\s+room|hallway|hall|bathroom|"
    r"next\s+room|other\s+room|backyard|yard|great\s+room|lobby|doorway|den|corner)|"
    r"downstairs|upstairs|outside|next\s+door|at\s+the\s+door|by\s+the\s+door|on\s+(?:the|her|his)\s+way\s+in|"
    r"behind\s+(?:you|me|us|her|him)|next\s+to\s+(?:you|me|us|her|him)|with\s+us)\b"
)
# Elsewhere, imagined or on a device: not here.
_AWAY = re.compile(
    r"\b(?:texts?|texted|texting|calls?|called|calling|phone|facetime|video|screen|photo|picture[sd]?|"
    r"pictures|imagin\w*|remember\w*|thinks?\s+of|thought\s+of|dream\w*|wish\w*|would|could|might|"
    r"if|when|whenever|once|yesterday|last\s+(?:night|week|time)|earlier|tomorrow|later)\b",
    re.IGNORECASE,
)


def _labels(names):
    """{label: name} from {name: [aliases]}, longest labels first."""
    found = {}
    for name, aliases in names.items():
        for label in [name, name.split()[0], *(aliases or ())]:
            if label and label not in found:
                found[label] = name
    return dict(sorted(found.items(), key=lambda item: -len(item[0])))


def _named(sentence, label):
    return re.search(rf"(?<![\w'’]){re.escape(label)}(?![\w])", sentence) is not None


def placed_here(sentence, label, narration):
    """Whether `sentence` shows the person `label` names in the scene: as
    the subject of a physical verb in narration, or with words that put
    them here ("is waiting in the kitchen", "'s right outside")."""
    name = re.escape(label)
    if _AWAY.search(sentence):
        return False
    stated = re.search(rf"(?<![\w'’]){name}(?:\s+(?:is|was)|['’]s)\s+{_HERE_STATE}", sentence, re.IGNORECASE)
    if stated:
        return True
    if not narration:
        return False
    for match in re.finditer(
            rf"(?:^|[.;:,—–-]\s*|\b(?:and|while|as|then|with)\s+|\*\s*){name}\s+(?:[a-z]+ly\s+)?([a-z]+)\b",
            sentence):
        verb = match.group(1)
        if verb in _NOT_PRESENCE_VERBS or not (verb.endswith("s") or verb.endswith("ed")):
            continue
        return True
    return False


def find_absent(segments, speaker, away, side_out, side_away=None):
    """Sentences of a draft that treat someone absent as present.

    `away` is {name: [aliases]} of played characters who aren't here (they
    may be talked about, not placed here); `side_out` the same for supporting
    cast who aren't part of this scene at all (not to be named); `side_away`
    for supporting cast the user has brought up but who aren't here (talked
    about only). Returns [(sentence, name, kind)], kind "side" or "away"."""
    found, seen = [], set()
    out_labels, away_labels = _labels(side_out or {}), _labels({**(away or {}), **(side_away or {})})
    for segment in segments:
        narration = segment.get("type") == "narration"
        if segment.get("voice"):
            continue
        for sentence in split_sentences(segment.get("text", "")) or [segment.get("text", "")]:
            if sentence in seen:
                continue
            hit = next(((name, "side") for label, name in out_labels.items() if _named(sentence, label)), None)
            if hit is None:
                hit = next(((name, "away") for label, name in away_labels.items()
                            if name != speaker and _named(sentence, label) and placed_here(sentence, label, narration)),
                           None)
            if hit:
                seen.add(sentence)
                found.append((sentence, *hit))
    return found
