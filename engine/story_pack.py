"""Load story packs: one folder per story under `stories/`.

    stories/<folder>/
      story.json          title, premise, narration voice, plot outline, narrator,
                          relationship tracking ("relationships": {track, pace}),
                          memory ("memory": true|false, default true),
                          side characters ("supporting_cast"), one-off people
                          ("walk_ons": roles, name pools and plot hooks),
                          intimate scenes ("intimacy": off | fade | explicit,
                          default fade; see intimacy.py), character state
                          ("character_state": {moods, evolve, initiative},
                          each default true; see character_state.py)
      characters/*.json   one file per character; exactly one has "is_user": true.
                          A card's "changes" list is applied on load and its
                          "inbox" is sorted by main.py (see card_edits.py). An
                          optional "arc": {"can_change": [...], "wont_change":
                          [...]} limits how the character may change; only the
                          change ledger reads it (character_state.py). An
                          optional "routine" (plain text: where they usually
                          are, and when) helps a time skip place them
                          (time_skip.py); only that call reads it
      places.json         places, the rooms inside them and their doors
                          (optional; see load_places and LORE_PLACES.md)
      style.md            the target writing style, in plain words (optional)
      examples/*.md       sample turns in the target style (optional)

Example files start with a small header that says when to use them:

    ---
    focus: action          dialogue | action | mixed | intimate
    intensity: high        low | medium | high
    context: A shelf begins to topple toward the group.
    ---
    *Taylor lunges for the shelf...*
    "Out of the way!"

Packs are plain files so they're easy to edit and keep in git. The app
imports them into the database at startup and on /reload.
"""

import json
import difflib
import re
from pathlib import Path

import conditions as conditions_module
import details as details_module
from card_edits import effective_card, pinned_texts

STORIES_DIR = Path(__file__).resolve().parents[1] / "stories"   # the project folder, one up from engine/
NARRATOR_NAME = "Narrator"
FOCUS_LEVELS = ("dialogue", "action", "mixed", "intimate")
INTIMACY_SETTINGS = ("off", "fade", "explicit")   # see intimacy.py
INTENSITY_LEVELS = ("low", "medium", "high")
TENSES = ("present", "past")

DEFAULT_SETTINGS = {
    "narration": {"person": "third", "tense": "present"},
    "narrator": False,
    "plot": {"outline": [], "fixed_facts": []},
    "style": "",
    "examples": [],
    "agency": True,
    "memory": True,
    "relationships": {"track": True, "pace": "normal"},
    "supporting_cast": [],
    "walk_ons": {"roles": [], "hooks": []},
    "places": [],
    "intimacy": "fade",
    "character_state": {"moods": True, "evolve": True, "initiative": True},
}

CHARACTER_TEXT_FIELDS = (
    "name", "pronouns", "description", "appearance", "personality", "speech_style",
    "under_stress", "routine",
)
CHARACTER_LIST_FIELDS = (
    "goals", "secrets", "knowledge", "values", "fears", "hard_lines", "persuaded_by",
    "voice_lines",
)
# How readily a character changes course (see agency.py).
TEMPERAMENTS = ("easygoing", "steady", "stubborn")
TRUST_RANGE = range(-2, 3)
RELATIONSHIP_BANDS = ("warmth", "respect", "attraction")    # -2..2, like trust
RELATIONSHIP_LEVELS = ("familiarity", "tension")          # 0..100
RELATIONSHIP_PACES = ("slow", "normal", "fast")

# Every key the loader reads, for warning about the rest (a typo such as
# "goal" for "goals" would otherwise vanish silently). Keys starting with
# "_" are comments and never warned about.
CARD_KEYS = (
    *CHARACTER_TEXT_FIELDS, *CHARACTER_LIST_FIELDS, "temperament", "relationships",
    "is_user", "changes", "inbox", "pinned", "age", "arc", "details", "conditions",
)
ARC_KEYS = ("can_change", "wont_change", "retires")
CHARACTER_STATE_KEYS = ("moods", "evolve", "initiative")
CARD_RELATIONSHIP_KEYS = ("trust", "note", *RELATIONSHIP_BANDS, *RELATIONSHIP_LEVELS)
STORY_KEYS = (
    "title", "premise", "narration", "narrator", "plot", "agency", "memory",
    "relationships", "supporting_cast", "walk_ons", "intimacy", "character_state",
)
STORY_SUBKEYS = {
    "narration": ("person", "tense"),
    "plot": ("outline", "fixed_facts"),
    "relationships": ("track", "pace"),
    "walk_ons": ("roles", "hooks"),
    "character_state": CHARACTER_STATE_KEYS,
}
FACT_KEYS = ("text", "known_by", "keys", "minor")
PLACE_KEYS = ("name", "aliases", "inside", "owner", "door", "kind", "summary", "details", "regulars", "story_use",
              "seats", "default_for", "events")
DOOR_STATES = ("open", "closed")
SUPPORTING_KEYS = ("name", "aliases", "pronouns", "description", "speech_style", "voice_lines",
                   "talked_about_when_absent")
WALK_ON_ROLE_KEYS = ("role", "pronouns", "description", "speech_style", "voice_lines", "cues", "names")
EXAMPLE_KEYS = ("focus", "intensity", "context", "speaker")


def unknown_keys(data, known, where):
    """Warnings for keys in `data` the loader doesn't read, with a guess at
    the key that was meant."""
    if not isinstance(data, dict):
        return []
    warnings = []
    for key in data:
        if key in known or str(key).startswith("_"):
            continue
        guess = difflib.get_close_matches(str(key), known, n=1, cutoff=0.6)
        hint = f" Did you mean '{guess[0]}'?" if guess else ""
        warnings.append(f"{where}: unknown key '{key}' is ignored.{hint}")
    return warnings


def _story_key_warnings(story, story_file):
    """Unknown keys anywhere in story.json."""
    name = story_file.name
    warnings = unknown_keys(story, STORY_KEYS, name)
    for section, known in STORY_SUBKEYS.items():
        warnings += unknown_keys(story.get(section), known, f"{name} {section}")
    plot = story.get("plot") if isinstance(story.get("plot"), dict) else {}
    for index, fact in enumerate(plot.get("fixed_facts") or []):
        warnings += unknown_keys(fact, FACT_KEYS, f"{name} plot.fixed_facts[{index}]")
    for index, person in enumerate(story.get("supporting_cast") or []):
        warnings += unknown_keys(person, SUPPORTING_KEYS, f"{name} supporting_cast[{index}]")
    walk_ons = story.get("walk_ons") if isinstance(story.get("walk_ons"), dict) else {}
    for index, role in enumerate(walk_ons.get("roles") or []):
        warnings += unknown_keys(role, WALK_ON_ROLE_KEYS, f"{name} walk_ons.roles[{index}]")
    return warnings


class StoryPackError(ValueError):
    pass


def fixed_fact(entry):
    """One plot.fixed_facts entry as {"text", "known_by", "keys", "minor"}. A
    plain string (the older format) is a public fact: known_by is empty.
    "keys" are words that would give a private fact away (secret_guard.py);
    "minor" marks a background fact that doesn't drive the story unless
    something serious happens to it (prompts.py, "IN THE BACKGROUND")."""
    if isinstance(entry, dict):
        return {
            "text": str(entry.get("text", "")).strip(),
            "known_by": list(entry.get("known_by") or []),
            "keys": list(entry.get("keys") or []),
            "minor": bool(entry.get("minor")),
        }
    return {"text": str(entry).strip(), "known_by": [], "keys": [], "minor": False}


def story_settings(settings):
    """Fill in defaults for a story's settings (older stories have none)."""
    merged = {**DEFAULT_SETTINGS, **(settings or {})}
    merged["narration"] = {**DEFAULT_SETTINGS["narration"], **merged.get("narration", {})}
    merged["plot"] = {**DEFAULT_SETTINGS["plot"], **merged.get("plot", {})}
    merged["plot"]["fixed_facts"] = [fixed_fact(fact) for fact in merged["plot"]["fixed_facts"]]
    merged["relationships"] = {**DEFAULT_SETTINGS["relationships"], **(merged.get("relationships") or {})}
    merged["walk_ons"] = {**DEFAULT_SETTINGS["walk_ons"], **(merged.get("walk_ons") or {})}
    merged["character_state"] = {**DEFAULT_SETTINGS["character_state"], **(merged.get("character_state") or {})}
    return merged


def _character_state_settings(value, story_file):
    """story.json "character_state": {"moods", "evolve", "initiative"}, each
    true or false (default true)."""
    if value is None:
        return dict(DEFAULT_SETTINGS["character_state"])
    if not isinstance(value, dict):
        raise StoryPackError(f"{story_file}: 'character_state' must be an object.")
    result = dict(DEFAULT_SETTINGS["character_state"])
    for key in CHARACTER_STATE_KEYS:
        if key in value:
            if not isinstance(value[key], bool):
                raise StoryPackError(f"{story_file}: character_state.{key} must be true or false.")
            result[key] = value[key]
    return result


def _load_arc(value, path, warnings=None):
    """A card's optional "arc": what the story may change about the character
    and what it never will (character_state.py, card_edits.check_wont_change)."""
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise StoryPackError(f"{path}: 'arc' must be an object with can_change and wont_change.")
    if warnings is not None:
        warnings.extend(unknown_keys(value, ARC_KEYS, f"{path.name} arc"))
    arc = {key: _string_list(value.get(key), f"{path}: 'arc.{key}'") for key in ("can_change", "wont_change")}
    # "retires": [{"when": a can_change line, "hard_line": a hard line it ends}]
    # (task 10): once /evolve accepts that development, the hard line goes.
    retires = value.get("retires") or []
    if not isinstance(retires, list):
        raise StoryPackError(f"{path}: 'arc.retires' must be a list of {{\"when\", \"hard_line\"}}.")
    arc["retires"] = []
    for number, item in enumerate(retires, 1):
        if not isinstance(item, dict) or not all(isinstance(item.get(k), str) and item[k].strip()
                                                 for k in ("when", "hard_line")):
            raise StoryPackError(f"{path}: arc.retires item {number} needs 'when' and 'hard_line'.")
        when, line = item["when"].strip(), item["hard_line"].strip()
        if when not in arc["can_change"]:
            raise StoryPackError(f"{path}: arc.retires item {number}: 'when' must be one of arc.can_change.")
        arc["retires"].append({"when": when, "hard_line": line})
    if not arc["retires"]:
        del arc["retires"]
    return arc if any(arc.values()) else {}


def _intimacy_setting(value, story_file):
    """story.json "intimacy": "off" | "fade" | "explicit" (default "fade";
    see intimacy.py)."""
    if value is None:
        return DEFAULT_SETTINGS["intimacy"]
    chosen = str(value).strip().lower()
    if chosen not in INTIMACY_SETTINGS:
        raise StoryPackError(f"{story_file}: 'intimacy' must be one of {', '.join(INTIMACY_SETTINGS)}.")
    return chosen


def _relationship_settings(value, story_file):
    """story.json "relationships": {"track": true, "pace": "slow|normal|fast"}."""
    value = value or {}
    if not isinstance(value, dict):
        raise StoryPackError(f"{story_file}: 'relationships' must be an object.")
    pace = str(value.get("pace", "normal")).strip().lower()
    if pace not in RELATIONSHIP_PACES:
        raise StoryPackError(f"{story_file}: relationships.pace must be one of {', '.join(RELATIONSHIP_PACES)}.")
    return {"track": bool(value.get("track", True)), "pace": pace}


def _load_supporting_cast(value, story_file):
    """story.json "supporting_cast": [{"name", "aliases", "pronouns",
    "description", "speech_style", "voice_lines"}].

    Side characters who live in the story world but aren't played: Coach,
    the trainer, a best friend. Only the narrator speaks for them, when
    someone talks to them (ROADMAP 4.6); reply clean-up drops lines a main
    character's reply gives them."""
    if value is None:
        return []
    if not isinstance(value, list):
        raise StoryPackError(f"{story_file}: 'supporting_cast' must be a list.")
    cast = []
    for index, entry in enumerate(value):
        where = f"{story_file}: supporting_cast[{index}]"
        if not isinstance(entry, dict):
            raise StoryPackError(f"{where} must be an object with a 'name'.")
        name = entry.get("name", "")
        if not isinstance(name, str) or not name.strip():
            raise StoryPackError(f"{where}: 'name' is required.")
        person = {"name": name.strip()}
        for field in ("pronouns", "description", "speech_style"):
            text = entry.get(field, "")
            if not isinstance(text, str):
                raise StoryPackError(f"{where}: '{field}' must be text.")
            person[field] = text.strip()
        person["aliases"] = _string_list(entry.get("aliases"), f"{where}: 'aliases'")
        person["voice_lines"] = _string_list(entry.get("voice_lines"), f"{where}: 'voice_lines'")
        # Error 89 (Eric, Dec 10): someone the characters may talk about
        # while they aren't in the scene, like the main characters. They
        # still don't hear, speak or get placed there (absence_guard.py).
        talked_about = entry.get("talked_about_when_absent", False)
        if not isinstance(talked_about, bool):
            raise StoryPackError(f"{where}: 'talked_about_when_absent' must be true or false.")
        if talked_about:
            person["talked_about_when_absent"] = True
        cast.append(person)
    return cast


def _load_walk_ons(value, story_file):
    """story.json "walk_ons": {"roles": [...], "hooks": [...]}.

    One-off people the narrator can bring in when someone talks to a person
    nobody has named ("one of the freshmen", "a reporter"). Each role has a
    `role` label, optional `pronouns`, a `description`, a `speech_style`, a few `voice_lines`,
    a pool of `names`, and optional `cues`: words that point at the role in
    a message ("defender", "keeper" for a teammate). `hooks` are small pieces of news a walk-on can
    let slip to move the plot along, each used at most once (walk_ons.py)."""
    if value is None:
        return {"roles": [], "hooks": []}
    if not isinstance(value, dict):
        raise StoryPackError(f"{story_file}: 'walk_ons' must be an object with 'roles' and 'hooks'.")
    roles = []
    raw_roles = value.get("roles") or []
    if not isinstance(raw_roles, list):
        raise StoryPackError(f"{story_file}: walk_ons.roles must be a list.")
    for index, entry in enumerate(raw_roles):
        where = f"{story_file}: walk_ons.roles[{index}]"
        if not isinstance(entry, dict):
            raise StoryPackError(f"{where} must be an object with a 'role'.")
        role = {}
        for field in ("role", "pronouns", "description", "speech_style"):
            text = entry.get(field, "")
            if not isinstance(text, str):
                raise StoryPackError(f"{where}: '{field}' must be text.")
            role[field] = text.strip()
        if not role["role"]:
            raise StoryPackError(f"{where}: 'role' is required.")
        role["voice_lines"] = _string_list(entry.get("voice_lines"), f"{where}: 'voice_lines'")
        role["cues"] = _string_list(entry.get("cues"), f"{where}: 'cues'")
        role["names"] = _string_list(entry.get("names"), f"{where}: 'names'")
        if not role["names"]:
            raise StoryPackError(f"{where}: give at least one name in 'names'.")
        roles.append(role)
    labels = [role["role"].casefold() for role in roles]
    if len(set(labels)) != len(labels):
        raise StoryPackError(f"{story_file}: two walk-on roles share a name.")
    return {"roles": roles, "hooks": _string_list(value.get("hooks"), f"{story_file}: walk_ons.hooks")}


def _load_fixed_facts(value, story_file):
    """story.json plot.fixed_facts: each entry is a string (a public fact) or
    {"text": "...", "known_by": ["Name", ...]} (a private one), optionally
    with "keys": ["word", ...] that would give it away (secret_guard.py)
    and "minor": true for a background fact (story_pack.fixed_fact).
    Names are checked against the cast once the characters are loaded."""
    if value is None:
        return []
    if not isinstance(value, list):
        raise StoryPackError(f"{story_file}: plot.fixed_facts must be a list.")
    facts = []
    for index, entry in enumerate(value):
        where = f"{story_file}: plot.fixed_facts[{index}]"
        if isinstance(entry, str):
            if entry.strip():
                facts.append({"text": entry.strip(), "known_by": [], "keys": [], "minor": False})
            continue
        if not isinstance(entry, dict):
            raise StoryPackError(f"{where} must be text or an object with 'text' and 'known_by'.")
        text = entry.get("text", "")
        if not isinstance(text, str) or not text.strip():
            raise StoryPackError(f"{where}: 'text' is required.")
        known_by = _string_list(entry.get("known_by"), f"{where}: 'known_by'")
        if "known_by" in entry and not known_by:
            raise StoryPackError(f"{where}: 'known_by' must name at least one person; leave it out for a public fact.")
        keys = _string_list(entry.get("keys"), f"{where}: 'keys'")
        if keys and not known_by:
            raise StoryPackError(f"{where}: 'keys' guard a private fact; add 'known_by'.")
        minor = entry.get("minor", False)
        if not isinstance(minor, bool):
            raise StoryPackError(f"{where}: 'minor' must be true or false.")
        facts.append({"text": text.strip(), "known_by": known_by, "keys": keys, "minor": minor})
    return facts


def _resolve_knowers(facts, labels, story_file):
    """Swap each known_by name for the canonical name of the character or
    supporting cast member it names. `labels` maps casefolded names and
    aliases to canonical names."""
    for index, fact in enumerate(facts):
        resolved = []
        for name in fact["known_by"]:
            canonical = labels.get(name.casefold())
            if canonical is None:
                raise StoryPackError(
                    f"{story_file}: plot.fixed_facts[{index}] is known_by '{name}', who isn't "
                    "a character or in the supporting cast."
                )
            resolved.append(canonical)
        fact["known_by"] = list(dict.fromkeys(resolved))


def supporting_names(settings, exclude=None):
    """Every name and alias of the supporting cast (but `exclude`'s)."""
    names = []
    for person in (settings or {}).get("supporting_cast") or []:
        if person["name"] != exclude:
            names += [person["name"], *person.get("aliases", [])]
    return names


def find_supporting(settings, label):
    """The supporting cast entry a name or alias refers to, or None."""
    label = str(label or "").strip().casefold()
    for person in (settings or {}).get("supporting_cast") or []:
        if label in (name.casefold() for name in [person["name"], *person.get("aliases", [])]):
            return person
    return None


def mentioned_supporting(settings, text):
    """Supporting cast entries named (by name or alias) in `text`."""
    found = []
    for person in (settings or {}).get("supporting_cast") or []:
        for label in [person["name"], *person.get("aliases", [])]:
            if re.search(rf"(?<!\w){re.escape(label)}(?!\w)", text, re.I):
                found.append(person)
                break
    return found


def _read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except json.JSONDecodeError as error:
        raise StoryPackError(f"{path}: invalid JSON ({error.msg}, line {error.lineno}).") from None


def load_places(folder, people=None, warnings=None):
    """A pack's places.json, checked: [{"name", "label", "aliases", "inside",
    "owner", "door", ...}], or [] without the file.

        {"places": [
          {"name": "Apartment", "aliases": ["the apartment"]},
          {"name": "Bedroom 1", "inside": "Apartment", "owner": "Bonnie",
           "aliases": ["Bonnie's room"], "door": "open"},
          {"name": "Kitchen", "inside": "Apartment"}
        ]}

    "label" is the place's path through "inside" ("Apartment / Bedroom 1"),
    the label the scene manager stores. "door" is the default for the room's
    door ("open" or "closed"); a room without one has no door. "owner" makes
    "my room" (from them) and "Bonnie's room" mean it; `people` maps lowercase
    names to the cast's names, to check it. Two rooms may share a name in
    different buildings (every house has a kitchen): labels must be unique,
    and an "inside" must name one place. "kind", "summary" and "details"
    reach the prompts (setting.py); "regulars" and "story_use" are author
    notes, kept as written and never sent."""
    path = Path(folder) / "places.json"
    if not path.exists():
        return []
    data = _read_json(path)
    raw = data.get("places") if isinstance(data, dict) else None
    if not isinstance(raw, list):
        raise StoryPackError(f"{path}: must be an object with a \"places\" list.")
    warnings = warnings if warnings is not None else []
    if isinstance(data, dict):
        warnings += unknown_keys(data, ("places",), path.name)
    entries = []
    for index, item in enumerate(raw):
        where = f"{path.name} places[{index}]"
        if not isinstance(item, dict):
            raise StoryPackError(f"{path}: places[{index}] must be an object.")
        warnings += unknown_keys(item, PLACE_KEYS, where)
        name = " ".join(str(item.get("name") or "").split())
        if not name or "/" in name:
            raise StoryPackError(f"{path}: places[{index}] needs a \"name\" (without \"/\").")
        door = item.get("door")
        if door is not None and door not in DOOR_STATES:
            raise StoryPackError(f"{path}: {name}'s \"door\" must be \"open\" or \"closed\" (or left out).")
        inside = item.get("inside")
        if inside is not None and not (isinstance(inside, str) and inside.strip()):
            raise StoryPackError(f"{path}: {name}'s \"inside\" must be a place name.")
        owner = item.get("owner")
        if owner is not None:
            owner = " ".join(str(owner).split())
            if people is not None and owner.casefold() not in people:
                warnings.append(f"{where}: owner '{owner}' isn't a character or supporting character.")
            elif people is not None:
                owner = people[owner.casefold()]
        seats = item.get("seats")
        if seats is not None and not (
                isinstance(seats, dict) and seats
                and all(isinstance(row, str) and isinstance(names, list) and names
                        and all(isinstance(seat, str) and seat.strip() for seat in names)
                        for row, names in seats.items())):
            raise StoryPackError(f"{path}: {name}'s \"seats\" must map each row to a list of seat names "
                                 "({\"front\": [\"driver\", \"passenger\"], \"back\": [...]}).")
        default_for = item.get("default_for")
        if default_for is not None and not (isinstance(default_for, list)
                                            and all(isinstance(kind, str) and kind.strip() for kind in default_for)):
            raise StoryPackError(f"{path}: {name}'s \"default_for\" must be a list of kinds (\"hotel\").")
        events = item.get("events")
        if events is not None and not (isinstance(events, list)
                                       and all(isinstance(event, str) and event.strip() for event in events)):
            raise StoryPackError(f"{path}: {name}'s \"events\" must be a list of events held there (\"scrimmage\").")
        entries.append({
            **{key: item[key] for key in ("kind", "summary", "details", "regulars", "story_use") if key in item},
            **({"seats": {row: [" ".join(seat.split()) for seat in names] for row, names in seats.items()}}
               if seats else {}),
            **({"default_for": [kind.strip().casefold() for kind in default_for]} if default_for else {}),
            **({"events": [" ".join(event.casefold().split()) for event in events]} if events else {}),
            "name": name,
            "aliases": _string_list(item.get("aliases"), f"{path}: {name}'s aliases"),
            "inside": " ".join(inside.split()) if isinstance(inside, str) else None,
            "owner": owner or None,
            "door": door,
        })

    by_name = {}
    for entry in entries:
        by_name.setdefault(entry["name"].casefold(), []).append(entry)
    for entry in entries:
        chain, current = [entry], entry
        while current["inside"]:
            parents = by_name.get(current["inside"].casefold(), [])
            if not parents:
                raise StoryPackError(f"{path}: {current['name']} is inside '{current['inside']}', "
                                     "which isn't in places.json.")
            if len(parents) > 1:
                raise StoryPackError(f"{path}: {current['name']} is inside '{current['inside']}', and more "
                                     "than one place has that name. Give the building its own name.")
            parent = parents[0]
            if any(parent is link for link in chain):
                raise StoryPackError(f"{path}: places inside each other in a loop: "
                                     f"{' / '.join([link['name'] for link in chain] + [parent['name']])}.")
            chain.append(parent)
            current = parent
        entry["label"] = " / ".join(link["name"] for link in reversed(chain))
    labels = {}
    for entry in entries:
        key = entry["label"].casefold()
        if key in labels:
            raise StoryPackError(f"{path}: two places are called '{entry['label']}'.")
        labels[key] = entry
    # An alias may repeat in different buildings ("the kitchen"): the scene
    # decides which one is meant (places.Places.canonical, `near`).
    seen = {}
    for entry in entries:
        building = entry["label"].split(" / ")[0] if entry["inside"] else None
        for alias in entry["aliases"]:
            other = seen.setdefault((alias.casefold(), building), entry["label"])
            if other != entry["label"]:
                warnings.append(f"{path.name}: alias '{alias}' is used by both {other} and {entry['label']}.")
    return entries


def _string_list(value, where):
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise StoryPackError(f"{where} must be a list of strings.")
    return [item.strip() for item in value if item.strip()]


def _load_character(path, warnings=None):
    data = _read_json(path)
    if not isinstance(data, dict):
        raise StoryPackError(f"{path}: must be a JSON object.")
    if warnings is not None:
        warnings.extend(unknown_keys(data, CARD_KEYS, path.name))
        for other, entry in (data.get("relationships") or {}).items() if isinstance(data.get("relationships"), dict) else ():
            warnings.extend(unknown_keys(entry, CARD_RELATIONSHIP_KEYS, f"{path.name} relationships.{other}"))
    # Apply the card's "changes" list on top of its written fields (see card_edits.py).
    # Pinned text travels with the profile, so a playthrough's development
    # (character_arcs.py) can't reword it either.
    pinned = pinned_texts(data)
    data, card_warnings = effective_card(data)
    if warnings is not None:
        warnings.extend(f"{path.name}: {warning}" for warning in card_warnings)
    profile = {}
    for field in CHARACTER_TEXT_FIELDS:
        value = data.get(field, "")
        if not isinstance(value, str):
            raise StoryPackError(f"{path}: '{field}' must be text.")
        profile[field] = value.strip()
    for field in CHARACTER_LIST_FIELDS:
        profile[field] = _string_list(data.get(field), f"{path}: '{field}'")
    if not profile["name"]:
        raise StoryPackError(f"{path}: 'name' is required.")
    if not profile["personality"]:
        raise StoryPackError(f"{path}: 'personality' is required.")
    if profile["name"].casefold() == NARRATOR_NAME.casefold():
        raise StoryPackError(f"{path}: '{NARRATOR_NAME}' is reserved and can't be a character name.")
    temperament = data.get("temperament", "steady")
    if not isinstance(temperament, str) or temperament.strip().lower() not in TEMPERAMENTS:
        raise StoryPackError(f"{path}: 'temperament' must be one of {', '.join(TEMPERAMENTS)}.")
    profile["temperament"] = temperament.strip().lower()
    profile["relationships"] = _load_relationships(data.get("relationships"), path)
    profile["is_user"] = bool(data.get("is_user", False))
    profile["pinned"] = pinned
    profile["arc"] = _load_arc(data.get("arc"), path, warnings)
    # Background shown only when the scene touches it (details.py, task 9).
    try:
        profile["details"] = details_module.load(data.get("details"), str(path))
        profile["conditions"] = conditions_module.load(data.get("conditions"), str(path))
    except ValueError as error:
        raise StoryPackError(str(error)) from None
    # Whole years, or None. Intimate scenes need every person in them to be
    # on record as 18 or over (intimacy.py); a missing age never counts.
    age = data.get("age")
    if age is not None and (not _whole_number(age) or not 0 < age < 200):
        raise StoryPackError(f"{path}: 'age' must be a whole number of years.")
    profile["age"] = age
    return profile


def _whole_number(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _load_relationships(value, path):
    """{"Name": {"trust": -2..2, "note": "...", ...}}. Trust defaults to 0.

    Optional, for relationship tracking (relationships.py): "warmth",
    "respect" and "attraction" (-2..2; attraction is only tracked for pairs
    that set it), "familiarity" and "tension" (0..100)."""
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise StoryPackError(f"{path}: 'relationships' must be an object keyed by character name.")
    relationships = {}
    for name, entry in value.items():
        where = f"{path}: relationships.{name}"
        if not isinstance(entry, dict):
            raise StoryPackError(f"{where} must be an object with 'trust' and 'note'.")
        trust = entry.get("trust", 0)
        if not _whole_number(trust) or trust not in TRUST_RANGE:
            raise StoryPackError(f"{where}.trust must be a whole number from -2 to 2.")
        note = entry.get("note", "")
        if not isinstance(note, str):
            raise StoryPackError(f"{where}.note must be text.")
        loaded = {"trust": trust, "note": note.strip()}
        for field in RELATIONSHIP_BANDS:
            if field in entry:
                if not _whole_number(entry[field]) or entry[field] not in TRUST_RANGE:
                    raise StoryPackError(f"{where}.{field} must be a whole number from -2 to 2.")
                loaded[field] = entry[field]
        for field in RELATIONSHIP_LEVELS:
            if field in entry:
                if not _whole_number(entry[field]) or not 0 <= entry[field] <= 100:
                    raise StoryPackError(f"{where}.{field} must be a whole number from 0 to 100.")
                loaded[field] = entry[field]
        relationships[name.strip()] = loaded
    return relationships


def _parse_example(path, warnings=None):
    """One examples/*.md file: a '---' header (focus, intensity, context and
    an optional speaker, the character whose voice it shows), then the turn."""
    text = path.read_text(encoding="utf-8-sig").strip()
    meta = {}
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) < 3:
            raise StoryPackError(f"{path}: the header starts with '---' but never closes.")
        for line in parts[1].strip().splitlines():
            if not line.strip():
                continue
            key, sep, value = line.partition(":")
            if not sep:
                raise StoryPackError(f"{path}: header line '{line.strip()}' needs 'key: value'.")
            meta[key.strip().lower()] = value.strip()
        text = parts[2].strip()
    if not text:
        raise StoryPackError(f"{path}: the example has no text.")
    if warnings is not None:
        warnings.extend(unknown_keys(meta, EXAMPLE_KEYS, f"examples/{path.name}"))

    focus = meta.get("focus", "mixed").lower()
    intensity = meta.get("intensity", "low").lower()
    if focus not in FOCUS_LEVELS:
        raise StoryPackError(f"{path}: focus must be one of {', '.join(FOCUS_LEVELS)}.")
    if intensity not in INTENSITY_LEVELS:
        raise StoryPackError(f"{path}: intensity must be one of {', '.join(INTENSITY_LEVELS)}.")
    return {
        "name": path.stem,
        "focus": focus,
        "intensity": intensity,
        "context": meta.get("context", ""),
        "speaker": meta.get("speaker", ""),
        "text": text,
    }


def load_pack(folder):
    """Read and validate one story pack. Raises StoryPackError on problems."""
    folder = Path(folder)
    story_file = folder / "story.json"
    if not story_file.exists():
        raise StoryPackError(f"{folder}: missing story.json.")
    story = _read_json(story_file)
    if not isinstance(story, dict):
        raise StoryPackError(f"{story_file}: must be a JSON object.")

    title = str(story.get("title", "")).strip()
    if not title:
        raise StoryPackError(f"{story_file}: 'title' is required.")

    narration = story.get("narration", {}) or {}
    tense = str(narration.get("tense", "present")).lower()
    if tense not in TENSES:
        raise StoryPackError(f"{story_file}: narration tense must be 'present' or 'past'.")
    if str(narration.get("person", "third")).lower() != "third":
        raise StoryPackError(f"{story_file}: only third-person narration is supported.")

    plot = story.get("plot", {}) or {}
    settings = {
        "narration": {"person": "third", "tense": tense},
        "narrator": bool(story.get("narrator", False)),
        "plot": {
            "outline": _string_list(plot.get("outline"), f"{story_file}: plot.outline"),
            "fixed_facts": _load_fixed_facts(plot.get("fixed_facts"), story_file),
        },
        "style": "",
        "examples": [],
        "agency": bool(story.get("agency", True)),
        "memory": bool(story.get("memory", True)),
        "relationships": _relationship_settings(story.get("relationships"), story_file),
        "supporting_cast": _load_supporting_cast(story.get("supporting_cast"), story_file),
        "walk_ons": _load_walk_ons(story.get("walk_ons"), story_file),
        "intimacy": _intimacy_setting(story.get("intimacy"), story_file),
        "character_state": _character_state_settings(story.get("character_state"), story_file),
    }

    style_file = folder / "style.md"
    if style_file.exists():
        settings["style"] = style_file.read_text(encoding="utf-8-sig").strip()

    warnings = _story_key_warnings(story, story_file)
    examples_dir = folder / "examples"
    if examples_dir.is_dir():
        settings["examples"] = [
            _parse_example(path, warnings) for path in sorted(examples_dir.glob("*.md"))
        ]

    character_files = sorted((folder / "characters").glob("*.json"))
    if not character_files:
        raise StoryPackError(f"{folder}: no character files in characters/.")
    profiles = [_load_character(path, warnings) for path in character_files]

    names = [profile["name"].casefold() for profile in profiles]
    duplicates = {name for name in names if names.count(name) > 1}
    if duplicates:
        raise StoryPackError(f"{folder}: duplicate character names: {', '.join(sorted(duplicates))}.")

    known = {profile["name"].casefold(): profile["name"] for profile in profiles}
    for profile in profiles:
        fixed = {}
        for name, entry in profile["relationships"].items():
            if name.casefold() not in known:
                raise StoryPackError(
                    f"{folder}: {profile['name']} has a relationship with unknown character '{name}'."
                )
            fixed[known[name.casefold()]] = entry
        profile["relationships"] = fixed

    for example in settings["examples"]:
        if example["speaker"]:
            if example["speaker"].casefold() not in known:
                raise StoryPackError(
                    f"{folder}: examples/{example['name']}.md has speaker '{example['speaker']}', "
                    "who isn't one of the characters."
                )
            example["speaker"] = known[example["speaker"].casefold()]

    taken = set(known) | {NARRATOR_NAME.casefold()}
    for person in settings["supporting_cast"]:
        for label in [person["name"], *person["aliases"]]:
            if label.casefold() in taken:
                raise StoryPackError(
                    f"{story_file}: supporting cast name or alias '{label}' is already used "
                    "by a character, the Narrator or another supporting character."
                )
            taken.add(label.casefold())
    for role in settings["walk_ons"]["roles"]:
        for name in role["names"]:
            if name.casefold() in taken:
                raise StoryPackError(
                    f"{story_file}: walk-on name '{name}' is already a character's or "
                    "supporting character's name or alias."
                )

    labels = dict(known)
    for person in settings["supporting_cast"]:
        for label in [person["name"], *person["aliases"]]:
            labels[label.casefold()] = person["name"]
    _resolve_knowers(settings["plot"]["fixed_facts"], labels, story_file)
    people = dict(labels)
    for name in list(known.values()) + [person["name"] for person in settings["supporting_cast"]]:
        people.setdefault(name.split()[0].casefold(), name)
    settings["places"] = load_places(folder, people, warnings)

    users = [profile for profile in profiles if profile["is_user"]]
    if len(users) != 1:
        raise StoryPackError(
            f"{folder}: exactly one character needs \"is_user\": true (found {len(users)})."
        )

    return {
        "folder": folder.name,
        "title": title,
        "premise": str(story.get("premise", "")).strip(),
        "settings": settings,
        "characters": [profile for profile in profiles if not profile["is_user"]],
        "user_character": users[0],
        "card_files": {
            profile["name"]: path for profile, path in zip(profiles, character_files)
        },
        "warnings": warnings,
    }


def load_all_packs(root=STORIES_DIR):
    """Load every pack under `root`. Returns (packs, errors); one broken pack
    doesn't stop the others loading."""
    packs, errors = [], []
    root = Path(root)
    if not root.is_dir():
        return packs, [f"No stories folder at {root}."]
    for folder in sorted(path for path in root.iterdir() if path.is_dir()):
        if not (folder / "story.json").exists():
            continue
        try:
            packs.append(load_pack(folder))
        except StoryPackError as error:
            errors.append(str(error))
    titles = [pack["title"].casefold() for pack in packs]
    for pack in list(packs):
        if titles.count(pack["title"].casefold()) > 1:
            errors.append(f"Two packs use the title '{pack['title']}'; skipping {pack['folder']}.")
            packs.remove(pack)
            titles.remove(pack["title"].casefold())
    return packs, errors


def select_example(examples, focus, intensity, speaker=None):
    """Pick the example that best matches the moment.

    The speaker's own examples come first, then examples written for nobody
    in particular; within those, focus and intensity both, then focus, then
    intensity. Another character's example is used only if there is nothing
    else, since a model copies the voice it is shown."""
    if not examples:
        return None

    def score(example):
        owner = example.get("speaker") or ""
        if not owner:
            voice = 0
        elif owner == speaker:
            voice = 3
        else:
            voice = -10
        return voice + (example["focus"] == focus) * 2 + (example["intensity"] == intensity)

    return max(examples, key=score)
