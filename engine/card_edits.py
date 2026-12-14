"""Edits to character cards: the inbox, the change list, /add and /evolve.

A card file keeps the fields you wrote as its baseline, plus two keys:

    "inbox":   ["Notes you want added, in your own words. Sorted on /reload."]
    "changes": [{...}, ...]    applied in order on top of the baseline

A change looks like this:

    {
      "id": 1,
      "by": "user",           "user" (yours) or "engine" (from /evolve)
      "pinned": true,         pinned changes can't be altered by /evolve
      "field": "fears",       a card field, or "relationships.<Name>"
      "action": "add",        add | replace | remove
      "old": "",              replace/remove: the exact text being changed
      "text": "Deep water, ever since a rafting trip flipped at twelve.",
      "reason": "...",        where it came from
      "date": "2026-12-06"
    }

You can also write one by hand; only "field" and "text" are required, and a
hand-written change counts as yours ("by": "user", pinned).

The list holds only what is current. A new change that rewrites or removes
text an earlier change put in is merged into that earlier entry instead of
being stacked after it (`merge_change`), so each piece of text has at most
one entry, and it shows the latest version.

The baseline fields are only rewritten by /bake, which folds the change list
into them (`bake_card`). Otherwise deleting an entry from "changes" (then
/reload) takes that change back. Changes live in the card file, so they
reach every playthrough started after them (a running one keeps its own
copy of the card until /card update) and /undo doesn't remove them.

A card can also have a top-level "pinned" list: text that /evolve may never
reword or remove. /bake moves the text of pinned changes there.

How a character develops in one playthrough is not stored here: /evolve's
accepted changes belong to that playthrough (see character_arcs.py), in the
same change format, applied on top of the card.
"""

import copy
import datetime
import json
from pathlib import Path

from secret_guard import aware, guarded, mentions
from text_utils import key_words, segment_text, speaker_label

TEXT_FIELDS = ("description", "personality", "speech_style", "appearance", "under_stress")
LIST_FIELDS = (
    "goals", "values", "fears", "hard_lines", "persuaded_by", "secrets",
    "knowledge", "voice_lines",
)
RELATIONSHIP_PREFIX = "relationships."
ACTIONS = ("add", "replace", "remove")

# Fields the engine currently sends to the model; sorting only targets these.
SORT_FIELDS = (
    "description", "personality", "speech_style", "goals", "values", "fears",
    "hard_lines", "persuaded_by", "secrets", "knowledge",
)
# /evolve may not touch who the character is on the surface.
ENGINE_LOCKED_FIELDS = ("description", "appearance")
MAX_EVOLVE_CHANGES = 3
EVOLVE_MESSAGES = 40
# Below this many messages, /evolve warns that it may over-read a single scene.
EVOLVE_MIN_MESSAGES = 20
# Characters of card text (what the model reads, with changes applied) above
# which /add and /evolve warn. Raised from about 3,000 when the context went to
# 32k (Dec 6): past this, a 9B model starts dropping or overusing details.
CARD_SIZE_GUIDE = 5500

FIELD_GUIDE = """- personality: behaviours with triggers ("When X, does Y."). Likes, habits and
  interests go here, written as something the character does.
- speech_style: how they talk: rhythm, words, verbal habits.
- goals: concrete wants. Keep any target or deadline the note gives; never invent one.
- values: what they protect. Use "[A], even over [B]" only if the note says which wins.
- fears: specific fears the story can press on.
- hard_lines: things they will never agree to. Only when the note says never or refuses.
- persuaded_by: kinds of argument that change their mind.
- secrets: things they hide; keep any cost or reveal trigger the note gives.
- knowledge: facts they know that others may not.
- description: who they are, in one line. Only for a change of role or identity.
- relationships.<Name>: how they feel about another character."""


class CardEditError(ValueError):
    pass


# ----- reading and applying --------------------------------------------------

def read_card(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        raise CardEditError(f"{path}: invalid JSON ({error.msg}, line {error.lineno}).") from None
    if not isinstance(data, dict):
        raise CardEditError(f"{path}: must be a JSON object.")
    return data


def inbox_notes(data):
    inbox = data.get("inbox") or []
    if isinstance(inbox, str):
        inbox = [inbox]
    return [note.strip() for note in inbox if isinstance(note, str) and note.strip()]


def is_pinned(change):
    return bool(change.get("pinned", change.get("by", "user") == "user"))


def pinned_texts(data):
    """Text /evolve may not touch: the card's "pinned" list, then the text of
    every pinned change."""
    pinned = [text for text in data.get("pinned") or [] if isinstance(text, str) and text.strip()]
    return pinned + [
        change["text"] for change in data.get("changes") or []
        if isinstance(change, dict) and is_pinned(change)
        and isinstance(change.get("text"), str) and change["text"].strip()
    ]


def _touches(text, protected):
    """Whether `text` overlaps any protected (pinned) text."""
    folded = text.casefold().strip()
    if not folded:
        return False
    return any(
        folded in item.casefold() or item.casefold().strip() in folded
        for item in protected if item.strip()
    )


def _tidy(text):
    return " ".join(text.split())


def _edit_text(value, action, old, text):
    if action == "add":
        return _tidy(f"{value} {text}") if value.strip() else text
    if not old or old not in value:
        raise CardEditError(f"the text to {action} isn't in the card any more: \"{old}\"")
    return _tidy(value.replace(old, text if action == "replace" else "", 1))


def _edit_list(items, action, old, text):
    items = list(items)
    if action == "add":
        if text not in items:
            items.append(text)
        return items
    if not old:
        raise CardEditError(f"'{action}' needs the old text")
    folded = old.casefold().strip()
    whole = [i for i, item in enumerate(items) if item.casefold().strip() == folded]
    if whole:
        if action == "replace":
            items[whole[0]] = text
        else:
            del items[whole[0]]
        return items
    partial = [i for i, item in enumerate(items) if old in item]
    if len(partial) != 1:
        raise CardEditError(f"the text to {action} isn't in the card any more: \"{old}\"")
    index = partial[0]
    edited = _tidy(items[index].replace(old, text if action == "replace" else "", 1))
    if edited:
        items[index] = edited
    else:
        del items[index]
    return items


def apply_change(data, change, protected=()):
    """Apply one change to `data` (a card dict) in place. Raises CardEditError."""
    if not isinstance(change, dict):
        raise CardEditError("must be an object")
    field = str(change.get("field", "")).strip()
    action = str(change.get("action", "add")).strip().lower()
    old = change.get("old") or ""
    text = change.get("text") or ""
    if not isinstance(old, str) or not isinstance(text, str):
        raise CardEditError("'old' and 'text' must be text")
    old, text = old.strip(), text.strip()
    if action not in ACTIONS:
        raise CardEditError(f"action must be one of {', '.join(ACTIONS)}")
    if action != "remove" and not text and "trust" not in change:
        raise CardEditError("'text' is empty")
    if change.get("by") == "engine" and action != "add" and _touches(old, protected):
        raise CardEditError("it would change one of your pinned changes")

    if field in TEXT_FIELDS:
        value = data.get(field) or ""
        if not isinstance(value, str):
            raise CardEditError(f"'{field}' must be text")
        data[field] = _edit_text(value, action, old, text)
    elif field in LIST_FIELDS:
        value = data.get(field) or []
        if not isinstance(value, list):
            raise CardEditError(f"'{field}' must be a list")
        data[field] = _edit_list(value, action, old, text)
    elif field.startswith(RELATIONSHIP_PREFIX):
        name = field[len(RELATIONSHIP_PREFIX):].strip()
        if not name:
            raise CardEditError("relationship field needs a name: relationships.<Name>")
        relationships = data.setdefault("relationships", {})
        if not isinstance(relationships, dict):
            raise CardEditError("'relationships' must be an object")
        entry = relationships.setdefault(name, {"trust": 0, "note": ""})
        if text or action == "remove":
            entry["note"] = _edit_text(entry.get("note") or "", action, old, text)
        if "trust" in change:
            trust = change["trust"]
            if not isinstance(trust, int) or isinstance(trust, bool) or not -2 <= trust <= 2:
                raise CardEditError("'trust' must be a whole number from -2 to 2")
            entry["trust"] = trust
    else:
        raise CardEditError(f"'{field}' can't be changed this way")


def already_applied(card, change):
    """Whether `change` would change nothing because its result is already in
    the card: its added text is there, or the text it replaces or removes is
    gone and any new text is present. Used when one playthrough's changes are
    applied on top of a card that already took them in (after /bake)."""
    if not isinstance(change, dict):
        return False
    field = str(change.get("field", "")).strip()
    current = _field_text(card, field)
    action = str(change.get("action", "add")).strip().lower()
    old = (change.get("old") or "").strip() if isinstance(change.get("old"), str) else ""
    text = (change.get("text") or "").strip() if isinstance(change.get("text"), str) else ""
    if action == "add":
        return bool(text) and text in current
    if action == "replace":
        return bool(old) and old not in current and bool(text) and text in current
    if action == "remove":
        return bool(old) and old not in current
    return False


def apply_changes(base, changes, protected=(), lenient=False):
    """`base` (a card dict, left untouched) with `changes` applied in order.
    Returns (card, warnings). Changes that no longer fit are skipped with a
    warning; with `lenient`, a change whose result is already in the card is
    skipped silently. `protected` is text engine changes may not touch, on
    top of the text of pinned changes earlier in the list."""
    card = copy.deepcopy(base)
    warnings = []
    if not isinstance(changes, list):
        return card, ["'changes' must be a list; ignored."]
    protected = list(protected)
    for number, change in enumerate(changes, 1):
        label = change.get("id", number) if isinstance(change, dict) else number
        if lenient and already_applied(card, change):
            continue
        try:
            apply_change(card, change, protected)
        except CardEditError as error:
            warnings.append(f"change #{label} skipped: {error}.")
            continue
        if is_pinned(change) and change.get("text"):
            protected.append(change["text"])
    return card, warnings


def baseline(data):
    """The card's written fields: everything but its inbox, changes and pins."""
    return {key: value for key, value in data.items() if key not in ("changes", "inbox", "pinned")}


def effective_card(data):
    """The card with its change list applied. Returns (card, warnings).
    Changes that no longer fit are skipped with a warning."""
    pinned = [text for text in data.get("pinned") or [] if isinstance(text, str)]
    return apply_changes(baseline(data), data.get("changes") or [], pinned)


CARD_BOOKKEEPING = ("inbox", "changes", "pinned", "is_user", "temperament")


# ----- a playthrough's copy of a card (Eric, Dec 11) -------------------------
# Fields are named as the change list names them, with each relationship on
# its own: "personality", "goals", "relationships.Maddie".

def get_field(card, field):
    """`field` of `card` (a copy), or None when it isn't there."""
    if field.startswith(RELATIONSHIP_PREFIX):
        entry = (card.get("relationships") or {}).get(field[len(RELATIONSHIP_PREFIX):])
        return copy.deepcopy(entry)
    return copy.deepcopy(card.get(field))


def set_field(card, field, value):
    """Set `field` of `card` in place; None removes it."""
    if field.startswith(RELATIONSHIP_PREFIX):
        name = field[len(RELATIONSHIP_PREFIX):]
        relationships = card.setdefault("relationships", {})
        if value is None:
            relationships.pop(name, None)
        else:
            relationships[name] = copy.deepcopy(value)
        return
    if value is None:
        card.pop(field, None)
    else:
        card[field] = copy.deepcopy(value)


def field_differences(before, after):
    """[(field, before's value, after's value)] for the fields that differ,
    each relationship on its own; the name and bookkeeping left out."""
    found = []
    for key in dict.fromkeys([*before, *after]):
        if key in CARD_BOOKKEEPING or key == "name":
            continue
        old, new = before.get(key), after.get(key)
        if key == "relationships" and isinstance(old or {}, dict) and isinstance(new or {}, dict):
            old, new = old or {}, new or {}
            found += [(f"{RELATIONSHIP_PREFIX}{other}", copy.deepcopy(old.get(other)), copy.deepcopy(new.get(other)))
                      for other in dict.fromkeys([*old, *new]) if old.get(other) != new.get(other)]
        elif old != new:
            found.append((key, copy.deepcopy(old), copy.deepcopy(new)))
    return found


def changes_between(current, edited):
    """How `edited` differs from `current` (a character as they are in a
    playthrough), split in two: (changes, other). `changes` are change-list
    proposals for what the change list can say (text fields, list items,
    relationship notes and trust), yours and pinned; `other` is
    [(field, current value, edited value)] for everything else (age,
    routine, arc, a relationship's warmth …)."""
    changes, other = [], []
    reason = "your edit (/card edit)"

    def text_change(field, old, new):
        old, new = (old or "").strip(), (new or "").strip()
        if old == new:
            return None
        if not old:
            return {"field": field, "action": "add", "text": new}
        if not new:
            return {"field": field, "action": "remove", "old": old}
        return {"field": field, "action": "replace", "old": old, "text": new}

    for field, old, new in field_differences(current, edited):
        if field in TEXT_FIELDS and isinstance(old or "", str) and isinstance(new or "", str):
            changes.append({**text_change(field, old, new), "by": "user", "pinned": True, "reason": reason})
        elif field in LIST_FIELDS and isinstance(old or [], list) and isinstance(new or [], list) \
                and all(isinstance(item, str) for item in [*(old or []), *(new or [])]):
            old, new = old or [], new or []
            changes += [{"field": field, "action": "remove", "old": item, "by": "user", "pinned": True,
                         "reason": reason} for item in old if item not in new]
            changes += [{"field": field, "action": "add", "text": item, "by": "user", "pinned": True,
                         "reason": reason} for item in new if item not in old]
        elif field.startswith(RELATIONSHIP_PREFIX) and isinstance(old, dict) and isinstance(new, dict):
            rest_old = {k: v for k, v in old.items() if k not in ("note", "trust")}
            rest_new = {k: v for k, v in new.items() if k not in ("note", "trust")}
            change = text_change(field, old.get("note"), new.get("note"))
            trust = new.get("trust")
            if old.get("trust") != trust and isinstance(trust, int) and not isinstance(trust, bool) \
                    and -2 <= trust <= 2:
                change = change or {"field": field, "action": "add", "text": ""}
                change["trust"] = trust
            elif old.get("trust") != trust:
                rest_old["trust"], rest_new["trust"] = old.get("trust"), trust
            if change:
                changes.append({**change, "by": "user", "pinned": True, "reason": reason})
            if rest_old != rest_new:
                # The numbers the change list can't hold (warmth, respect …)
                # go in the copy: only these keys of the entry.
                other.append((field, rest_old, rest_new))
        else:
            other.append((field, old, new))
    return changes, other


def card_size(card):
    """Characters of text the model reads: every string in the card, keys and
    bookkeeping fields (inbox, changes, pinned) left out."""
    def text(value):
        if isinstance(value, str):
            return len(value)
        if isinstance(value, list):
            return sum(text(item) for item in value)
        if isinstance(value, dict):
            return sum(text(item) for item in value.values())
        return 0
    return sum(text(value) for key, value in card.items() if key not in CARD_BOOKKEEPING)


# ----- writing ---------------------------------------------------------------

def make_entry(change, change_id, date):
    """A change-list entry in the stored format, from an accepted proposal."""
    by = change.get("by", "user")
    entry = {
        "id": change_id,
        "by": by,
        "pinned": change.get("pinned", by == "user"),
        "field": change["field"],
        "action": change.get("action", "add"),
    }
    if change.get("old"):
        entry["old"] = change["old"]
    entry["text"] = change.get("text", "")
    if "trust" in change:
        entry["trust"] = change["trust"]
    if change.get("reason"):
        entry["reason"] = change["reason"]
    entry["date"] = date
    return entry


def next_change_id(changes):
    return max([c.get("id", 0) for c in changes if isinstance(c, dict) and isinstance(c.get("id"), int)] + [0]) + 1


def _merge_target(changes, entry):
    """The index of the earlier entry whose text `entry` rewrites or removes,
    or None."""
    if entry["action"] not in ("replace", "remove") or not entry.get("old"):
        return None
    for index in range(len(changes) - 1, -1, -1):
        earlier = changes[index]
        if not isinstance(earlier, dict) or earlier.get("field") != entry["field"]:
            continue
        if earlier.get("action", "add") == "remove":
            continue
        if entry["old"] in (earlier.get("text") or ""):
            return index
    return None


def _merged(changes, index, entry):
    """`changes` with `entry` folded into the earlier entry at `index`."""
    earlier = dict(changes[index])
    if entry["by"] == "engine" and is_pinned(earlier):
        return None  # your own change stays as you wrote it
    text = earlier.get("text") or ""
    new_text = _tidy(text.replace(entry["old"], entry["text"] if entry["action"] == "replace" else "", 1))
    merged = list(changes)
    if not new_text:
        if earlier.get("action", "add") == "add":
            del merged[index]  # added, then removed: nothing left to record
            return merged
        # It replaced written text and now that text goes altogether.
        earlier["action"] = "remove"
    earlier["text"] = new_text
    for key in ("by", "pinned", "date"):
        earlier[key] = entry[key]
    if entry.get("reason"):
        earlier["reason"] = entry["reason"]
    if "trust" in entry:
        earlier["trust"] = entry["trust"]
    merged[index] = earlier
    return merged


def merge_change(base, changes, entry, protected=()):
    """Add `entry` (from make_entry) to a change list on top of `base`.

    When the entry rewrites or removes text that an earlier entry put in, the
    earlier entry is updated in place (new text, author, reason and date)
    instead, so out-of-date changes don't pile up. The merge is only used if
    it gives exactly the same card as stacking would; otherwise the entry is
    appended. Returns (changes, id of the entry that holds the change)."""
    stacked = list(changes) + [entry]
    index = _merge_target(changes, entry)
    if index is None:
        return stacked, entry["id"]
    merged = _merged(changes, index, entry)
    if merged is None:
        return stacked, entry["id"]
    expected, _ = apply_changes(base, stacked, protected)
    result, warnings = apply_changes(base, merged, protected)
    if warnings or result != expected:
        return stacked, entry["id"]
    if len(merged) < len(changes):
        return merged, None  # it cancelled out the earlier change
    return merged, changes[index].get("id", entry["id"])


def write_card(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def record_changes(path, changes, consumed_notes=(), today=None):
    """Save accepted changes in a card file and take handled notes out of its
    inbox. A change to text an earlier change put in updates that entry
    (merge_change). Returns the ids of the entries that hold the changes
    (None for a change that cancelled out an earlier one)."""
    path = Path(path)
    data = read_card(path)
    existing = [c for c in data.get("changes") or []]
    base = baseline(data)
    pins = [text for text in data.get("pinned") or [] if isinstance(text, str)]
    date = (today or datetime.date.today()).isoformat()
    ids = []
    for change in changes:
        entry = make_entry(change, next_change_id(existing), date)
        existing, kept = merge_change(base, existing, entry, pins)
        ids.append(kept)

    inbox = inbox_notes(data)
    for note in consumed_notes:
        if note in inbox:
            inbox.remove(note)
    data["inbox"] = inbox
    data["changes"] = existing
    write_card(path, data)
    return ids


# ----- /bake -----------------------------------------------------------------

def _all_text(card):
    parts = []
    for key, value in card.items():
        if isinstance(value, str):
            parts.append(value)
        elif isinstance(value, list):
            parts.extend(item for item in value if isinstance(item, str))
        elif key == "relationships" and isinstance(value, dict):
            parts.extend(entry.get("note", "") for entry in value.values() if isinstance(entry, dict))
    return "\n".join(parts)


def bake_card(data, extra_changes=()):
    """Fold a card's change list into its written fields, so the file reads
    as the character is now. `extra_changes` (one playthrough's development,
    from character_arcs.py) are folded in on top.

    Returns (baked card data, differences), where differences lists
    (field, before, after) for each field that changed. Raises CardEditError
    if any change no longer fits, so nothing is dropped unseen. Pinned text
    that is still in the card moves to the top-level "pinned" list, so /evolve
    still can't touch it. The inbox is kept."""
    card, warnings = effective_card(data)
    pins = pinned_texts(data)
    if extra_changes:
        card, more = apply_changes(card, list(extra_changes), pins, lenient=True)
        warnings += [f"playthrough {warning}" for warning in more]
        pins += [c["text"] for c in extra_changes if is_pinned(c) and c.get("text")]
    if warnings:
        raise CardEditError("fix or delete these first: " + " ".join(warnings))

    everything = _all_text(card)
    kept_pins = []
    for text in pins:
        if text.strip() and text in everything and text not in kept_pins:
            kept_pins.append(text)

    baked = {}
    for key, value in data.items():
        if key == "changes":
            baked[key] = []
        elif key == "inbox":
            baked[key] = value
        elif key == "pinned":
            continue
        elif key in card:
            baked[key] = card[key]
    for key, value in card.items():
        baked.setdefault(key, value)
    baked.setdefault("inbox", [])
    baked.setdefault("changes", [])
    if kept_pins:
        baked["pinned"] = kept_pins

    differences = []
    for key, after in card.items():
        before = data.get(key)
        if key == "relationships" and isinstance(after, dict):
            before = before if isinstance(before, dict) else {}
            for name, entry in after.items():
                if before.get(name) != entry:
                    differences.append((
                        f"relationships.{name}",
                        (before.get(name) or {}).get("note", ""),
                        entry.get("note", "") + (
                            f" (trust {entry.get('trust')})"
                            if (before.get(name) or {}).get("trust") != entry.get("trust") else ""
                        ),
                    ))
        elif before != after:
            differences.append((key, before, after))
    return baked, differences


# ----- model calls -----------------------------------------------------------

def _ask_model(system_prompt, prompt):
    from llm_client import generate_card_edit_response  # imported late: tests fake it
    return generate_card_edit_response(system_prompt, prompt)


def _json_object(raw):
    try:
        data = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        start, end = (raw or "").find("{"), (raw or "").rfind("}")
        if start < 0 or end <= start:
            return {}
        try:
            data = json.loads(raw[start:end + 1])
        except json.JSONDecodeError:
            return {}
    return data if isinstance(data, dict) else {}


def _card_view(card):
    """The card as the model sees it here, keyed by the exact field names a
    change must use (relationships appear as "relationships.<Name>")."""
    keep = ("name", "description", "personality", "speech_style") + SORT_FIELDS[3:]
    view = {key: card[key] for key in keep if card.get(key)}
    for name, entry in (card.get("relationships") or {}).items():
        if isinstance(entry, dict) and entry.get("note"):
            view[f"{RELATIONSHIP_PREFIX}{name}"] = entry["note"]
    return json.dumps(view, ensure_ascii=False, indent=2)


def _field_text(card, field):
    if field.startswith(RELATIONSHIP_PREFIX):
        entry = (card.get("relationships") or {}).get(field[len(RELATIONSHIP_PREFIX):], {})
        return entry.get("note", "") if isinstance(entry, dict) else ""
    value = card.get(field)
    if isinstance(value, list):
        return "\n".join(item for item in value if isinstance(item, str))
    return value if isinstance(value, str) else ""


def _check(card, proposal, allowed_fields, cast_names, protected=()):
    """Return a problem description, or "" if the proposal can be applied."""
    field = proposal["field"]
    if proposal["action"] == "none":
        return ""
    known = (
        field in allowed_fields
        or (field.startswith(RELATIONSHIP_PREFIX) and field[len(RELATIONSHIP_PREFIX):] in cast_names)
    )
    if not known:
        return f"'{field}' isn't a field this can go in"
    if not proposal["text"] and proposal["action"] != "remove":
        return "the suggested text is empty"
    if proposal["action"] in ("replace", "remove"):
        if not proposal["old"] or proposal["old"] not in _field_text(card, field):
            return "the text it wants to change isn't in the card"
        if protected and _touches(proposal["old"], protected):
            return "it would change one of your pinned changes"
    try:
        apply_change(copy.deepcopy(card), {**proposal, "by": "check"})
    except CardEditError as error:
        return str(error)
    return ""


def _strip_name(text, name):
    """'Eric: "Sizes him up..."' -> 'Sizes him up...' (a common model slip)."""
    text = text.strip()
    if text.casefold().startswith(f"{name.casefold()}:"):
        text = text[len(name) + 1:].strip()
    return text.strip('"').strip()


def _proposal(item, actions):
    action = str(item.get("action", "add")).strip().lower()
    proposal = {
        "field": str(item.get("field", "")).strip(),
        "action": action if action in actions else "add",
        "old": str(item.get("old") or "").strip(),
        "text": str(item.get("text") or "").strip(),
    }
    # The model sometimes writes field "relationships" and puts the name in the text.
    if proposal["field"] == "relationships":
        name, sep, _ = (proposal["old"] or proposal["text"]).partition(":")
        if sep and name.strip() and " " not in name.strip():
            name = name.strip()
            proposal["field"] = f"{RELATIONSHIP_PREFIX}{name}"
            proposal["old"] = _strip_name(proposal["old"], name)
            proposal["text"] = _strip_name(proposal["text"], name)
    # A "replace" that only appends to the old text is really an "add".
    old, text = proposal["old"], proposal["text"]
    if proposal["action"] == "replace" and old and text.startswith(old) and text != old:
        proposal.update(action="add", old="", text=text[len(old):].strip())
    return proposal


SORT_SYSTEM = f"""You file notes into a character card for a story engine.
Each note is something the author wants added to the character. Put each note
in the field it belongs to and rewrite it to fit that field, matching the style
of the text already there. Keep the note's meaning; add no new facts.

FIELDS:
{FIELD_GUIDE}

RULES:
- A note can become more than one change if it covers more than one field.
- If the card already says the same thing, use action "none" and say where in
  "conflict".
- If the note contradicts text already in the card, use action "replace", copy
  the existing text exactly into "old", and explain in "conflict".
- Otherwise use action "add" with an empty "old".

Reply with JSON only:
{{"changes": [{{"note": 1, "field": "fears", "action": "add|replace|none", "old": "", "text": "...", "conflict": ""}}]}}"""


def sort_notes(card, notes, cast_names=(), ask=None):
    """Ask the model where each note belongs. Returns one entry per note:
    {"note": text, "changes": [proposal, ...]}, where each proposal has
    field, action, old, text, conflict and problem."""
    ask = ask or _ask_model
    numbered = "\n".join(f"{i}. {note}" for i, note in enumerate(notes, 1))
    others = [name for name in cast_names if name != card.get("name")]
    prompt = (
        f"CHARACTER: {card.get('name', '')}\n"
        f"OTHER CHARACTERS: {', '.join(others) or 'none'}\n\n"
        f"CURRENT CARD:\n{_card_view(card)}\n\nNOTES:\n{numbered}"
    )
    reply = _json_object(ask(SORT_SYSTEM, prompt))
    results = [{"note": note, "changes": []} for note in notes]
    for item in reply.get("changes") or []:
        if not isinstance(item, dict):
            continue
        try:
            index = int(item.get("note", 0)) - 1
        except (TypeError, ValueError):
            continue
        if not 0 <= index < len(notes):
            continue
        proposal = _proposal(item, ("add", "replace", "none"))
        proposal["conflict"] = str(item.get("conflict") or "").strip()
        proposal["problem"] = _check(card, proposal, SORT_FIELDS, others)
        results[index]["changes"].append(proposal)
    for result in results:
        if not result["changes"]:
            result["changes"].append({
                "field": "", "action": "none", "old": "", "text": "",
                "conflict": "", "problem": "the model didn't place this note",
            })
    return results


EVOLVE_SYSTEM = f"""You review a character's recent scenes and suggest small updates to their
character card, so the card keeps up with how the character has changed.

FIELDS YOU MAY CHANGE:
{FIELD_GUIDE.replace("- description: who they are, in one line. Only for a change of role or identity.", "").strip()}

RULES:
- Suggest 0 to {MAX_EVOLVE_CHANGES} changes. Only for real development shown by what the character
  said or did, ideally more than once. One mood or one scene is not enough.
- Every change must come from something that happened in this story: what the
  character did, or what someone did to them or with them. "reason" names it.
- Keep their voice, edge and contradictions. Never make them nicer, blander or
  more generic than the evidence shows. If ORIGINAL CARD is given, that is the
  character as the author wrote them: change who they are only as far as the
  story has earned, and keep the voice and the edge.
- Prefer replacing one sentence or item over adding new ones.
- Never change, reword or remove anything listed under PINNED.
- For "replace" and "remove", copy the existing text exactly into "old".
- "reason" says in one sentence what happened in the story that shows it.
- If nothing has really changed, reply {{"changes": []}}.

Reply with JSON only:
{{"changes": [{{"field": "personality", "action": "add|replace|remove", "old": "", "text": "...", "reason": "..."}}]}}"""


def _arc_section(name, arc):
    """The card's "arc" limits as a prompt section, or ""."""
    arc = arc or {}
    can, wont = list(arc.get("can_change") or []), list(arc.get("wont_change") or [])
    if not can and not wont:
        return ""
    lines = [f"HOW {name.upper()} MAY CHANGE (the author's limits):"]
    if can:
        lines.append("Can change:\n" + "\n".join(f"- {line}" for line in can))
    if wont:
        lines.append("Won't change (never suggest anything against these):\n"
                     + "\n".join(f"- {line}" for line in wont))
    return "\n".join(lines)


WONT_SYSTEM = """You check suggested changes to a story character against the author's limits:
things about the character that must never change.

For each numbered suggestion, decide whether it contradicts a limit: whether it would make
the character stop being something a limit says they always are, or become its opposite.
A change that leaves every limit true does not contradict it, even if it touches the same
subject.

Reply with JSON only, listing the numbers of the suggestions that contradict a limit:
{"contradicts": []}"""


def check_wont_change(name, proposals, limits, ask=None):
    """The numbers (0-based) of `proposals` that contradict the card's
    arc.wont_change `limits`. The model reads; the caller drops them."""
    ask = ask or _ask_model
    limits = [line for line in limits or [] if str(line).strip()]
    if not proposals or not limits:
        return set()
    numbered = []
    for n, proposal in enumerate(proposals, 1):
        old = f"\"{proposal['old']}\" -> " if proposal.get("old") else ""
        numbered.append(f"{n}. {proposal['field']} ({proposal['action']}): {old}\"{proposal.get('text', '')}\"")
    prompt = (f"CHARACTER: {name}\nLIMITS (never change):\n" + "\n".join(f"- {line}" for line in limits)
              + "\n\nSUGGESTIONS:\n" + "\n".join(numbered))
    reply = _json_object(ask(WONT_SYSTEM, prompt))
    found = set()
    for item in reply.get("contradicts") or []:
        try:
            index = int(item) - 1
        except (TypeError, ValueError):
            continue
        if 0 <= index < len(proposals):
            found.add(index)
    return found


def render_transcript(messages):
    """One line per message. A side character's lines are labelled as
    theirs, so /evolve doesn't credit them to the narrator."""
    return "\n".join(
        f"{speaker_label(entry)}: {' '.join(segment_text(s) for s in entry['segments'])}"
        for entry in messages
    )


def _support(proposal, messages, names):
    """How many of `messages` share at least two key words (names aside,
    compared by their first five letters) with a proposal's text and reason."""
    wanted = {word[:5] for word in key_words(f"{proposal['text']} {proposal.get('reason', '')}") - names}
    count = 0
    for entry in messages:
        said = " ".join(segment["text"] for segment in entry["segments"])
        if len(wanted & {word[:5] for word in key_words(said)}) >= 2:
            count += 1
    return count


def evolve_cautions(name, proposal, messages, cast_names, facts=(), known=()):
    """Checks on one /evolve suggestion (ROADMAP error 23). Returns
    (problem, cautions): a problem rejects it; cautions are shown so the
    author looks twice.

    - A suggestion that names a private fact's key words ("ankle") when
      `name` doesn't know that fact would put it in their card: rejected.
    - One that touches a private fact `name` does know is marked, since
      it's the kind of detail a mix-up grows from.
    - One that only a single recent message supports is marked.
    `known` are the memories used to tell who knows what (secret_guard.aware)."""
    text = f"{proposal['text']} {proposal.get('old', '')}"
    cautions = []
    touched = [fact for fact in guarded(facts) if mentions(text, fact["keys"])]
    for fact in touched:
        if not aware(name, fact, facts, known):
            return f"it mentions something {name} doesn't know ({fact['text']})", []
    if touched:
        cautions.append(f"touches a private fact ({touched[0]['text']}): check it's earned and not a mix-up")
    names = {word.casefold() for other in [name, *cast_names] for word in other.split()}
    if proposal["action"] != "remove" and _support(proposal, messages, names) <= 1:
        cautions.append("only one recent message supports this")
    return "", cautions


def propose_evolution(card, protected, messages, cast_names=(), ask=None, *,
                      original=None, memories=(), facts=(), known=(), evidence=None, arc=None):
    """Ask the model for evidence-based card updates from recent messages.
    `card` is the character as they are now; `original`, if it differs, is
    the card as written, shown as an anchor against drift. `memories` are
    lines the character remembers from earlier in the story (memory.py).
    `facts` (the story's fixed facts) and `known` (memories) feed
    evolve_cautions.
    `evidence`, from the change ledger (character_state.py), replaces the
    recent story: confirmed developments, each with the words that showed
    it, and `messages` are then only the moments behind them. `arc` is the
    card's {"can_change", "wont_change"}, the author's limits.
    Returns proposals with field, action, old, text, reason, problem and
    cautions."""
    ask = ask or _ask_model
    name = card.get("name", "")
    others = [other for other in cast_names if other != name]
    pinned = "\n".join(f"- {text}" for text in protected) or "(none)"
    sections = [
        f"CHARACTER: {name}\nOTHER CHARACTERS: {', '.join(others) or 'none'}",
    ]
    if original is not None and _card_view(original) != _card_view(card):
        sections.append(f"ORIGINAL CARD (as the author wrote {name}):\n{_card_view(original)}")
    sections += [
        f"CURRENT CARD:\n{_card_view(card)}",
        f"PINNED (the author's own changes; never alter these):\n{pinned}",
    ]
    limits = _arc_section(name, arc)
    if limits:
        sections.append(limits)
    if memories:
        sections.append(f"WHAT {name.upper()} REMEMBERS FROM EARLIER:\n"
                        + "\n".join(f"- {line}" for line in memories))
    if evidence:
        sections.append(
            f"HOW {name.upper()} HAS BEEN CHANGING (each seen in at least two scenes; base every "
            "change on these):\n" + "\n".join(f"- {line}" for line in evidence))
        if messages:
            sections.append(f"THE MOMENTS BEHIND THEM:\n{render_transcript(messages[-EVOLVE_MESSAGES:])}")
    else:
        sections.append(f"RECENT STORY:\n{render_transcript(messages[-EVOLVE_MESSAGES:])}")
    prompt = "\n\n".join(sections)
    reply = _json_object(ask(EVOLVE_SYSTEM, prompt))
    allowed = tuple(f for f in SORT_FIELDS if f not in ENGINE_LOCKED_FIELDS)
    proposals = []
    for item in (reply.get("changes") or [])[:MAX_EVOLVE_CHANGES]:
        if not isinstance(item, dict):
            continue
        proposal = _proposal(item, ACTIONS)
        proposal["reason"] = str(item.get("reason") or "").strip()
        proposal["problem"] = _check(card, proposal, allowed, others, protected)
        proposal["cautions"] = []
        if not proposal["problem"]:
            proposal["problem"], proposal["cautions"] = evolve_cautions(
                name, proposal, messages[-EVOLVE_MESSAGES:], others, facts, known)
        proposals.append(proposal)
    return proposals
