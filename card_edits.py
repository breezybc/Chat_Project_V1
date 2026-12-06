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

The baseline fields are never rewritten, so deleting an entry from
"changes" (then /reload) takes that change back. Changes live in the card
file, so they apply to every conversation of the story and /undo doesn't
remove them.
"""

import copy
import datetime
import json
from pathlib import Path

from text_utils import segment_text, speaker_label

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
# Card size (the formatted card with its changes applied) above which /add and
# /evolve warn. The Pitch Rivals cards start at about 3,500-4,000 characters.
CARD_SIZE_GUIDE = 4500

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
    return [
        change["text"] for change in data.get("changes") or []
        if isinstance(change, dict) and is_pinned(change) and isinstance(change.get("text"), str)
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


def effective_card(data):
    """The card with its change list applied. Returns (card, warnings).
    Changes that no longer fit are skipped with a warning."""
    card = copy.deepcopy(data)
    changes = card.pop("changes", None) or []
    card.pop("inbox", None)
    warnings = []
    if not isinstance(changes, list):
        return card, ["'changes' must be a list; ignored."]
    protected = []
    for number, change in enumerate(changes, 1):
        label = change.get("id", number) if isinstance(change, dict) else number
        try:
            apply_change(card, change, protected)
        except CardEditError as error:
            warnings.append(f"change #{label} skipped: {error}.")
            continue
        if is_pinned(change) and change.get("text"):
            protected.append(change["text"])
    return card, warnings


def card_size(card):
    return len(json.dumps(card, ensure_ascii=False, indent=2))


# ----- writing ---------------------------------------------------------------

def record_changes(path, changes, consumed_notes=(), today=None):
    """Append accepted changes to a card file and take handled notes out of
    its inbox. Returns the ids given to the new changes."""
    path = Path(path)
    data = read_card(path)
    existing = data.get("changes") or []
    next_id = max([c.get("id", 0) for c in existing if isinstance(c.get("id"), int)] + [0]) + 1
    date = (today or datetime.date.today()).isoformat()
    ids = []
    for change in changes:
        by = change.get("by", "user")
        entry = {
            "id": next_id,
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
        existing.append(entry)
        ids.append(next_id)
        next_id += 1

    inbox = inbox_notes(data)
    for note in consumed_notes:
        if note in inbox:
            inbox.remove(note)
    data["inbox"] = inbox
    data["changes"] = existing
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return ids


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
- Keep their voice, edge and contradictions. Never make them nicer, blander or
  more generic than the evidence shows.
- Prefer replacing one sentence or item over adding new ones.
- Never change, reword or remove anything listed under PINNED.
- For "replace" and "remove", copy the existing text exactly into "old".
- "reason" says in one sentence what happened in the story that shows it.
- If nothing has really changed, reply {{"changes": []}}.

Reply with JSON only:
{{"changes": [{{"field": "personality", "action": "add|replace|remove", "old": "", "text": "...", "reason": "..."}}]}}"""


def render_transcript(messages):
    """One line per message. A side character's lines are labelled as
    theirs, so /evolve doesn't credit them to the narrator."""
    return "\n".join(
        f"{speaker_label(entry)}: {' '.join(segment_text(s) for s in entry['segments'])}"
        for entry in messages
    )


def propose_evolution(card, protected, messages, cast_names=(), ask=None):
    """Ask the model for evidence-based card updates from recent messages.
    Returns proposals with field, action, old, text, reason and problem."""
    ask = ask or _ask_model
    others = [name for name in cast_names if name != card.get("name")]
    pinned = "\n".join(f"- {text}" for text in protected) or "(none)"
    prompt = (
        f"CHARACTER: {card.get('name', '')}\n"
        f"OTHER CHARACTERS: {', '.join(others) or 'none'}\n\n"
        f"CURRENT CARD:\n{_card_view(card)}\n\n"
        f"PINNED (the author's own changes; never alter these):\n{pinned}\n\n"
        f"RECENT STORY:\n{render_transcript(messages[-EVOLVE_MESSAGES:])}"
    )
    reply = _json_object(ask(EVOLVE_SYSTEM, prompt))
    allowed = tuple(f for f in SORT_FIELDS if f not in ENGINE_LOCKED_FIELDS)
    proposals = []
    for item in (reply.get("changes") or [])[:MAX_EVOLVE_CHANGES]:
        if not isinstance(item, dict):
            continue
        proposal = _proposal(item, ACTIONS)
        proposal["reason"] = str(item.get("reason") or "").strip()
        proposal["problem"] = _check(card, proposal, allowed, others, protected)
        proposals.append(proposal)
    return proposals
