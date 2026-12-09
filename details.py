'''Character details on demand (ROADMAP task 9). No model calls.

A card may carry "details": short facts, each with trigger words:

    "details": [{"when": ["ballet", "dance"], "text": "Did ballet until 14."}]

A detail goes into that character's turn prompt only when one of its
trigger words appears in the recent messages, the way setting.py adds the
places named lately. So a card can hold pages of background, and each turn
carries only what the scene touches, at most LIMIT characters.

Matching: a trigger matches as a whole word or phrase, case ignored, and a
one-word trigger also matches its plural or -ing/-ed forms ("dance" matches
"dancing", "danced", "dances"). The most recently mentioned details come
first; a detail that doesn't fit in what is left of LIMIT is skipped.
'''

import re

LIMIT = 600           # characters of details a turn
TEXT_LIMIT = 240      # one detail's text
WHEN_LIMIT = 8        # trigger words a detail


def load(value, where):
    """The card's "details" list, checked: [{"when": [...], "text": ...}].
    Raises ValueError with a readable message."""
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(f"{where}: 'details' must be a list of {{\"when\": [...], \"text\": ...}}.")
    details = []
    for number, entry in enumerate(value, 1):
        if not isinstance(entry, dict):
            raise ValueError(f"{where}: details item {number} must be an object.")
        text = entry.get("text")
        when = entry.get("when")
        if isinstance(when, str):
            when = [when]
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"{where}: details item {number} needs a 'text'.")
        if not isinstance(when, list) or not when or not all(isinstance(w, str) and w.strip() for w in when):
            raise ValueError(f"{where}: details item {number} needs 'when': a list of trigger words.")
        details.append({"when": [w.strip() for w in when][:WHEN_LIMIT],
                        "text": " ".join(text.split())[:TEXT_LIMIT]})
    return details


def _pattern(trigger):
    words = [re.escape(word) for word in trigger.split()]
    if len(words) == 1:
        stem = words[0][:-1] if trigger.lower().endswith("e") and len(trigger) > 3 else words[0]
        body = rf"(?:{words[0]}|{stem})(?:s|es|ing|ed|d)?"
    else:
        body = r"\s+".join(words)
    return re.compile(rf"(?<![\w']){body}(?![\w])", re.IGNORECASE)


def matching(details, recent):
    """The details whose trigger words appear in `recent`, latest mention first."""
    found = []
    for index, detail in enumerate(details or ()):
        last = -1
        for trigger in detail["when"]:
            for match in _pattern(trigger).finditer(recent or ""):
                last = max(last, match.start())
        if last >= 0:
            found.append((-last, index, detail))
    return [detail for _, _, detail in sorted(found)]


def block(name, details, recent, limit=LIMIT):
    """The DETAILS section for `name`'s turn prompt, or ""."""
    lines, used = [], 0
    for detail in matching(details, recent):
        line = f"- {detail['text']}"
        if used + len(line) + 1 > limit:
            continue
        lines.append(line)
        used += len(line) + 1
    if not lines:
        return ""
    return (f"DETAILS ABOUT {name.upper()} (background the scene just touched; use one only if it fits "
            f"naturally, and don't recite them):\n" + "\n".join(lines))
