'''Physical conditions that drift (ROADMAP task 10; Eric, Dec 7: Bonnie's
ankle gets better with rest and treatment from someone she trusts, worse
with hard matches and playing through it). No model calls.

A card may carry "conditions":

    "conditions": [{
      "name": "ankle",                    # for /state and the log; never shown to the model
      "start": 1,                         # level 0 (fine) .. 4 (bad) at the story's start
      "signs": ["", "a faint twinge...", ...],   # what the character feels at each level
      "strain": ["match", "sprint", ...], # play that wears on it when they're in it
      "hurt": ["lands awkwardly", ...],   # a knock that makes it worse at once
      "treat": ["ice", "tape", ...],      # treatment, from someone they trust or a trainer
      "carers": ["trainer", "physio"],    # people whose treatment always counts
      "known_by": ["Bonnie"],             # who may see the level in their prompt (the owner)
      "strain_cap": 1                     # optional: how far routine play alone can take it
    }]

How it drifts, in Python, after each batch (CharacterState.update_conditions):
- strain: a batch that shows play (a "strain" word in narration) while the
  character is in that scene adds one; STRAIN_STEP of them raise the level a
  step, but only up to the condition's strain cap (STRAIN_CAP, level 1, by
  default). Being named with a "hurt" word raises it a step at once, past
  the cap: that's the "something serious". Once it's past the cap, playing
  on it wears it down again. (Eric, Dec 10: the ankle is a minor fact that
  doesn't affect the story unless something serious happens. Before, three
  hard sessions took it to level 2, where its sign showed every turn.)
- treatment: a sentence that names the character (or her own narration about
  herself) with a "treat" word lowers it a step, when it also names someone
  she trusts (her trust in them at least TRUST_MIN) or one of the "carers",
  at most once a story day.
- rest: each REST_DAYS story days passed with no strain since lowers it a
  step (CharacterState.advance).
The level shows only in the owner's own prompt, as that level's signs, in
the "RIGHT NOW" section: felt, not named. Saved with every message in the
character state, so undo and retry restore it.
'''

import re

MAX_LEVEL = 4
STRAIN_STEP = 3        # batches of play that raise the level a step
REST_DAYS = 2          # quiet story days that lower it a step
STRAIN_CAP = 1         # routine play alone takes a condition no higher than this
TRUST_MIN = 1
# A "hurt" word done on purpose or idly isn't a knock (live, dec10b: Bonnie's
# own "*Bonnie rolls her ankle casually, ignoring the twinge*", a stretch,
# took the minor ankle past its cap to level 2).
_ON_PURPOSE = re.compile(
    r"\b(?:casually|absently|idly|lazily|loosely|deliberately|on purpose|"
    r"out of habit|testing|tests|to test|stretch(?:es|ing)?|flex(?:es|ing)?|loosen(?:s|ing)?|"
    r"warm(?:s|ing)? (?:it|up))\b",
    re.IGNORECASE,
)


def load(value, where):
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(f"{where}: 'conditions' must be a list.")
    found = []
    for number, entry in enumerate(value, 1):
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str) or not entry["name"].strip():
            raise ValueError(f"{where}: conditions item {number} needs a 'name'.")
        signs = entry.get("signs")
        if not isinstance(signs, list) or len(signs) != MAX_LEVEL + 1 or not all(isinstance(s, str) for s in signs):
            raise ValueError(f"{where}: conditions item {number} needs 'signs': {MAX_LEVEL + 1} texts, levels 0-{MAX_LEVEL}.")
        start = entry.get("start", 0)
        if not isinstance(start, int) or not 0 <= start <= MAX_LEVEL:
            raise ValueError(f"{where}: conditions item {number}: 'start' must be 0-{MAX_LEVEL}.")
        lists = {}
        for key in ("strain", "hurt", "treat", "carers"):
            items = entry.get(key) or []
            if not isinstance(items, list) or not all(isinstance(i, str) and i.strip() for i in items):
                raise ValueError(f"{where}: conditions item {number}: '{key}' must be a list of words.")
            lists[key] = [i.strip() for i in items]
        cap = entry.get("strain_cap", STRAIN_CAP)
        if not isinstance(cap, int) or isinstance(cap, bool) or not 0 <= cap <= MAX_LEVEL:
            raise ValueError(f"{where}: conditions item {number}: 'strain_cap' must be 0-{MAX_LEVEL}.")
        found.append({"name": entry["name"].strip(), "start": start, "signs": [s.strip() for s in signs],
                      "strain_cap": cap, **lists})
    return found


def _words(items):
    if not items:
        return None
    body = "|".join(re.escape(item).replace(r"\ ", r"\s+") for item in sorted(items, key=len, reverse=True))
    return re.compile(rf"(?<![\w'])(?:{body})(?:s|es|ed|ing)?(?![\w])", re.IGNORECASE)


def sentences(text):
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+|\n+", text or "") if part.strip()]


def about(sentence, name, own, pronouns=("she", "her", "herself")):
    """True when `sentence` is about `name`: it names her, or it is her own
    message's narration about herself."""
    if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", sentence, re.IGNORECASE):
        return True
    return own and bool(re.search(r"(?<!\w)(?:" + "|".join(pronouns) + r")(?!\w)", sentence, re.IGNORECASE))


def _last_named(text, names):
    """The last of `names` that `text` mentions, or None."""
    found = [(match.start(), person) for person in names
             for match in re.finditer(rf"(?<!\w){re.escape(person)}(?!\w)", text, re.IGNORECASE)]
    return max(found)[1] if found else None


def _knocked(sentence, knock, name, names):
    """Whether the "hurt" word at `knock` happens to `name`: she is the last
    person named before it, or the one it lands on ("clatters into Bonnie").
    Live, dec9f: "Maddie twists her ponytail…, avoiding Bonnie's glare" was
    Bonnie's knock."""
    if _last_named(sentence[:knock.start()], names) in (name, None):
        return True
    return bool(re.match(rf"\w*\s+(?:(?:into|on|onto|over|through|down\s+on|by)\s+)?{re.escape(name)}(?!\w)",
                         sentence[knock.end():], re.IGNORECASE))


def read_batch(condition, name, messages, present, trusted, others):
    """What one batch did to `name`'s condition: {"strain": 0/1, "hurt": bool,
    "treated": quote or None}. `present` says whether she was in the batch's
    scene, `trusted` lists people she trusts, `others` everyone's names."""
    strain_words, hurt_words, treat_words = (_words(condition[key]) for key in ("strain", "hurt", "treat"))
    carers = [*condition.get("carers", []), *trusted]
    result = {"strain": 0, "hurt": None, "treated": None}
    for entry in messages:
        own = entry.get("speaker") == name
        for segment in entry.get("segments") or ():
            for sentence in sentences(segment.get("text")):
                narration = segment.get("type") != "dialogue"
                if narration and present and strain_words and strain_words.search(sentence):
                    result["strain"] = 1
                if not about(sentence, name, own and narration):
                    continue
                if narration and hurt_words and not _ON_PURPOSE.search(sentence) \
                        and any(_knocked(sentence, knock, name, others) for knock in hurt_words.finditer(sentence)):
                    result["hurt"] = sentence
                if treat_words and treat_words.search(sentence):
                    carer = next((c for c in carers if re.search(rf"(?<!\w){re.escape(c)}(?!\w)", sentence,
                                                                     re.IGNORECASE)), None)
                    if carer is None and entry.get("speaker") in trusted and narration:
                        carer = entry["speaker"]          # the carer's own narration
                    if carer:
                        result["treated"] = sentence
    return result


def apply(record, reading, day, cap=MAX_LEVEL):
    """Move one condition record ({"level", "strain", "quiet_since",
    "treated_day", "log"}) by a batch reading. Strain alone doesn't raise it
    to `cap` or past it from below (the condition's strain_cap). Returns
    (before, after) or None."""
    before = record["level"]
    if reading["strain"]:
        record["strain"] += 1
        record["quiet_since"] = day
    if reading["hurt"]:
        record["level"] = min(MAX_LEVEL, record["level"] + 1)
        record["log"].append(f"day {day + 1}: worse, a knock: {reading['hurt'][:120]}")
        record["quiet_since"] = day
    if record["strain"] >= STRAIN_STEP:
        record["strain"] = 0
        if record["level"] != cap:
            record["level"] = min(MAX_LEVEL, record["level"] + 1)
            record["log"].append(f"day {day + 1}: worse, from playing on it")
    if reading["treated"] and record.get("treated_day") != day and record["level"] > 0:
        record["level"] -= 1
        record["treated_day"] = day
        record["log"].append(f"day {day + 1}: better, treated: {reading['treated'][:120]}")
    record["log"] = record["log"][-8:]
    return (before, record["level"]) if record["level"] != before else None


def rest(record, day):
    """A time skip to `day`: quiet days since the last strain heal it."""
    quiet = day - record.get("quiet_since", day)
    before = record["level"]
    while quiet >= REST_DAYS and record["level"] > 0:
        record["level"] -= 1
        quiet -= REST_DAYS
        record["quiet_since"] = day - quiet
        record["log"].append(f"day {day + 1}: better, from rest")
    record["log"] = record["log"][-8:]
    return (before, record["level"]) if record["level"] != before else None


def new_record(condition, day=0):
    return {"level": condition["start"], "strain": 0, "quiet_since": day, "treated_day": None, "log": []}
