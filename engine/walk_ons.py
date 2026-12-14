"""Walk-ons: one-off people the narrator speaks for (ROADMAP 4.6, step 7).

When someone talks to a person nobody has named ("one of the freshmen",
"*Eric asks a defender*"), the router picks the Narrator with a walk-on
role from the story's `walk_ons.roles`. The engine gives that person a
name from the role's pool (or the name the message used), and the narrator
speaks for them like a supporting character, in the role's voice.

To move the plot along, a walk-on may be offered one of the story's
`walk_ons.hooks`: a small piece of news they can let slip. Each hook is
used at most once.

Nothing is stored apart from the messages: a walk-on's lines carry
"voice" (their name) and "role", and a line that used a hook carries
"hook". Who has appeared, and which hooks are spent, is read back from the
history, so /undo, /retry and /fork stay exact without a new column.
"""

import re

from text_utils import key_words

HOOK_MATCH_SHARE = 0.4      # share of a hook's key words a reply must reuse


def find_role(settings, label):
    """The walk-on role `label` names (exact, then partial match), or None."""
    label = str(label or "").strip().casefold()
    if not label or label in ("null", "none"):
        return None
    roles = ((settings or {}).get("walk_ons") or {}).get("roles") or []
    for role in roles:
        if role["role"].casefold() == label:
            return role
    for role in roles:
        if label in role["role"].casefold() or role["role"].casefold() in label:
            return role
    return None


def cued_roles(settings, text):
    """[(role label, the word that matched)] for roles whose label or cues
    appear in `text`, so the router gets a hint."""
    found = []
    for role in ((settings or {}).get("walk_ons") or {}).get("roles") or []:
        for cue in [role["role"], *role.get("cues", [])]:
            if re.search(rf"(?<!\w){re.escape(cue)}(?:s|es)?(?!\w)", text, re.I):
                found.append((role["role"], cue))
                break
    return found


def one_off_role(label):
    """A one-off person the scene brings in who fits none of the story's
    roles ("Bonnie's friend", Eric, Dec 9): no description, way of speaking
    or lines, so no personality, and nothing about them is remembered. The
    narrator speaks for them only to answer and join the moment."""
    label = " ".join(str(label or "").split())[:40] or "passer-by"
    return {"role": label, "description": "", "speech_style": "", "voice_lines": [], "names": [],
            "one_off": True}


def person_for(role, name):
    """A voice entry (like a supporting cast entry) for a named walk-on."""
    first = name.split()[0]
    return {
        "name": name,
        "aliases": [first] if first != name else [],
        "pronouns": role.get("pronouns", ""),
        "description": role["description"],
        "speech_style": role["speech_style"],
        "voice_lines": role["voice_lines"],
        "role": role["role"],
        "one_off": bool(role.get("one_off")),
    }


def appeared(history, settings):
    """Walk-ons who have spoken so far, as voice entries, oldest first."""
    people, seen = [], set()
    for entry in history:
        for segment in entry["segments"]:
            name, role_label = segment.get("voice"), segment.get("role")
            if not name or not role_label or name in seen:
                continue
            seen.add(name)
            role = find_role(settings, role_label) or one_off_role(role_label)
            people.append(person_for(role, name))
    return people


def clean_name(value):
    """A name the router read from the message, if it looks like one."""
    name = " ".join(str(value or "").split()).strip(" .,!?\"'")
    if not name or name.casefold() in ("null", "none") or len(name) > 40:
        return None
    if not re.fullmatch(r"[A-Za-z][A-Za-z'\-]*(?: [A-Za-z][A-Za-z'\-]*){0,2}", name):
        return None
    return " ".join(part[:1].upper() + part[1:] for part in name.split())


def new_walk_on(role, taken, name=None):
    """A new walk-on in `role`. Uses `name` if it's free, else the role's
    first unused name. `taken` holds every name already in the story
    (casefolded). Returns None when the pool is used up."""
    name = clean_name(name)
    if name and name.casefold() not in taken:
        return person_for(role, name)
    if role.get("one_off"):
        # Unnamed: called by who they are ("Bonnie's friend").
        label = role["role"][:1].upper() + role["role"][1:]
        for candidate in [label] + [f"{label} {n}" for n in range(2, 6)]:
            if candidate.casefold() not in taken:
                return person_for(role, candidate)
        return None
    for candidate in role["names"]:
        if candidate.casefold() not in taken:
            return person_for(role, candidate)
    return None


def spent_hooks(history):
    return {
        segment["hook"]
        for entry in history
        for segment in entry["segments"]
        if segment.get("hook")
    }


def next_hook(settings, history):
    """The first hook nobody has used yet, or None."""
    spent = spent_hooks(history)
    for hook in ((settings or {}).get("walk_ons") or {}).get("hooks") or []:
        if hook not in spent:
            return hook
    return None


def hook_used(hook, segments):
    """Whether a reply passed on `hook`: it reuses enough of its key words."""
    words = key_words(hook)
    if not words:
        return False
    said = key_words(" ".join(segment["text"] for segment in segments))
    return len(words & said) / len(words) >= HOOK_MATCH_SHARE
