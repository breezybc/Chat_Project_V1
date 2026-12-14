"""Secret guard: catch a reply that gives away a private fact out loud.

A private fact (story.json plot.fixed_facts, with "known_by") can carry
"keys": words that would give it away ("ankle", "limp"). A character who
knows the fact and says one of them in dialogue, in front of someone who
doesn't know it, has let it slip. conversation.py regenerates the reply once,
naming the slip; if the retry slips too, the sentences are cut (like the echo
guard). A card can tell a 9B model to keep a secret, but not make it: in the
Dec 6 runs Maddie mentioned Bonnie's ankle in public in 3 runs out of 3.

Who counts as knowing a fact, so it can be said in front of them:
- the people in its known_by;
- the people in the known_by of another private fact with one of the same
  keys (Bonnie knows about her own ankle, so Maddie can raise what she has
  noticed with her in private);
- anyone who holds a memory that mentions a key (they learned it in play).

A fact is already out, for this reply, when someone other than the speaker
named one of its keys in the recent messages: answering "How's the ankle?"
isn't a slip. It is out only for the people who heard it said (perception.py):
a fact whispered in Bedroom 1 is still news to Maddie in the kitchen.
Neither is a key right after "my" ("my ankle", "my left ankle") from someone
the fact isn't about: they're talking about their own body. A fact is about
whoever its text names with "'s" ("Bonnie's right ankle"), and from them "my
ankle" is the secret itself. Narration isn't checked for slips: an outward
sign (a wince, a glance at someone's tape) is how a secret is meant to show.
But narration that *explains* one to the player, who reads all of it, is
(find_narrated_leaks): a key next to a word of concealment ("hidden from
trainers") or a word from the fact's own text. Seen live (Dec 7 dec7l) in 3
of 6 fade-to-black beats.

Someone who isn't in on a fact can still give it away, having seen the
signs in narration: they're checked too, but only with its owner in the
scene and only when the sentence aims a key at the owner ("your ankle",
"that ankle", "her ankle", "Bonnie's ankle"). Ankle talk with Bonnie
elsewhere, or about their own body, is left alone.

A key is about someone else, and never a slip, when the line says whose it
is and that isn't the owner (Dec 7, ROADMAP "her ankle" check): another
person's name with "'s" ("Maddie's ankle"), "her"/"his"/"their" with another
person named just before it ("Coach wants Maddie off her ankle") or with
pronouns that don't fit the owner ("his ankle" about Bonnie), or "your" or
"that" in a line said to someone else by name ("Maddie, rest that ankle").
That needs `people`: every name and alias, with whose they are and their
pronouns (find_leaks).
"""

import re

from echo_guard import dialogue_sentences
from text_utils import split_sentences

SECRET_WINDOW = 8  # recent messages in which someone else naming a key lets it out


def _pattern(key):
    """A key as a whole word or the start of one: "limp" matches "limping"."""
    words = r"\s+".join(re.escape(word) for word in key.split())
    return re.compile(rf"(?<!\w){words}\w*", re.IGNORECASE)


def mentions(text, keys):
    return any(_pattern(key).search(text or "") for key in keys)


def _owns(speaker, fact):
    """Whether the fact is about the speaker: its text says "<speaker>'s"
    ("Bonnie's right ankle")."""
    return re.search(rf"(?<!\w){re.escape(speaker)}['’]s(?!\w)", fact["text"]) is not None


def _gives_away(sentence, speaker, fact, people=None, line="", whose=None):
    """Whether `sentence` names one of the fact's keys in a way that gives it
    away. "My ankle", "my left ankle" from someone the fact isn't about is
    their own body (seen live: Maddie, with her own hamstring cramping, said
    "holding my ankles"). From the person it is about, it's the secret. A
    key the line says is someone else's never is (_someone_elses)."""
    owner = _owns(speaker, fact)
    for key in fact["keys"]:
        for match in _pattern(key).finditer(sentence):
            before = [w.strip('"“”*,').casefold() for w in sentence[:match.start()].split()[-2:]]
            if _someone_elses(sentence, match.start(), whose or _owner(fact), people, line):
                continue
            # "My ankles", plural, from the owner of one sore ankle is a
            # figure of speech ("my ankles are glued to the turf", dec10a,
            # twice), not the secret.
            if owner and "my" in before and _plural_of(match.group(), key) \
                    and not _INJURY.search(sentence):
                # ...unless the sentence says what's done for it ("my ankles
                # aren't the only thing I'm taping today": live, dec10f).
                continue
            # "Your ankles" from the owner is the listener's ("we're trying to
            # break your ankles", to Maddie: live, dec10c), not her own.
            if owner and before and before[-1] == "your":
                continue
            if owner or "my" not in before:
                return True
    return False


_INJURY = re.compile(
    r"\b(?:tap(?:e|es|ed|ing)|hurts?|hurting|sore|ic(?:e|es|ed|ing)|sprain\w*|twist\w*|brac(?:e|ed|es|ing)|"
    r"wrap(?:s|ped|ping)?|swollen|swelling|throb\w*|ache|aches|aching|injur\w*|limp\w*)\b",
    re.IGNORECASE,
)


def _plural_of(word, key):
    """Whether `word` is the plural of a one-word key ("ankles" for "ankle")."""
    return " " not in key and word.casefold() in (key.casefold() + "s", key.casefold() + "es")


_POINTING = {"your", "her", "his", "their", "that", "those"}
# The pronoun a pointing word needs the owner to have: "her ankle" isn't
# about someone who is he/him.
_PRONOUN_NEEDS = {"her": "her", "his": "his", "their": "their"}
_FITS = {"she/her": {"her"}, "he/him": {"his"}, "they/them": {"their"}}


def _labels_in(text, people):
    """[(position, label)] of every name or alias of `people` in `text`."""
    found = []
    for label in people or {}:
        for match in re.finditer(rf"(?<!\w){re.escape(label)}(?!\w)", text):
            found.append((match.start(), label))
    return sorted(found)


def _someone_elses(sentence, start, owner, people, line=""):
    """Whether the key at `start` in `sentence` is, by the line's own words,
    someone else's than the fact's `owner` (see the module notes). `line` is
    the whole dialogue segment the sentence is in, for a name said just
    before it ("Maddie rolled hers. Coach wants her ankle iced.")."""
    if not people or not owner:
        return False
    whose = {label: (info.get("name") or label) for label, info in people.items()}
    lead = sentence[:start]
    words = [w.strip('"“”*,.!?').casefold() for w in lead.split()[-3:]]
    # "Maddie's ankle", "Maddie's left ankle".
    for label, name in whose.items():
        if re.search(rf"(?<!\w){re.escape(label)}['’]s(?:\s+[\w-]+)?\s*$", lead) and name != owner:
            return True
    pointing = next((word for word in reversed(words) if word in _POINTING), None)
    if pointing is None:
        return False
    if pointing in _PRONOUN_NEEDS:
        pronouns = str((people.get(owner) or {}).get("pronouns") or "").casefold()
        if pronouns in _FITS and pointing not in _FITS[pronouns]:
            return True
        # The nearest person named before it, in this line.
        context = (line[:line.find(sentence)] if sentence in line else "") + lead
        named = _labels_in(context, people)
        if named:
            return whose[named[-1][1]] != owner
        return False
    # "your ankle", "that ankle": said to someone else by name.
    vocative = re.match(r"^\W*([A-Z][\w-]*(?:\s+[A-Z][\w-]*)?)\s*,", sentence) or \
        re.search(r",\s*([A-Z][\w-]*(?:\s+[A-Z][\w-]*)?)\W*$", sentence)
    if vocative and vocative.group(1) in whose:
        return whose[vocative.group(1)] != owner
    return False


def _owner(fact, facts=()):
    """Whoever the fact is about: the first name with "'s" in its text, or
    else the owner of another private fact with one of the same keys ("Maddie
    has noticed Bonnie favoring her ankle" is about Bonnie's ankle)."""
    match = re.search(r"\b([A-Z][\w-]*)['’]s\b", fact["text"])
    if match:
        return match.group(1)
    keys = {key.casefold() for key in fact.get("keys") or ()}
    for other in guarded(facts):
        if other is not fact and keys & {key.casefold() for key in other["keys"]}:
            found = re.search(r"\b([A-Z][\w-]*)['’]s\b", other["text"])
            if found:
                return found.group(1)
    return None


def _points_at(sentence, fact, owner, people=None, line=""):
    """For someone not in on a fact: whether `sentence` aims one of its keys
    at the owner ("your ankle", "that ankle", "her ankle", "Bonnie's ankle"),
    as in the Dec 6 run where Maddie, who no longer starts out knowing,
    mocked Bonnie's ankle in front of the team three times, and run 6's "too
    lit for a close-up of her ankle". Not when the line says the key is
    someone else's (_someone_elses)."""
    for key in fact["keys"]:
        for match in _pattern(key).finditer(sentence):
            before = [w.strip('"“”*,').casefold() for w in sentence[:match.start()].split()[-2:]]
            if _someone_elses(sentence, match.start(), owner, people, line):
                continue
            if _POINTING & set(before) or re.search(rf"(?<!\w){re.escape(owner)}(?!\w)", sentence):
                return True
    return False


def guarded(facts):
    """The private facts that have keys."""
    return [fact for fact in facts if fact.get("known_by") and fact.get("keys")]


def aware(person, fact, facts, memories=()):
    """Whether `person` knows `fact` (see the module notes)."""
    keys = {key.casefold() for key in fact["keys"]}
    for other in guarded(facts):
        if person in other["known_by"] and keys & {key.casefold() for key in other["keys"]}:
            return True
    return any(
        person in (memory.get("knowers") or []) and mentions(memory.get("text", ""), fact["keys"])
        for memory in memories
    )


def _said_by_others(fact, speaker, earlier, listener=None, people=None):
    """Whether someone other than `speaker` named one of the fact's keys in
    `earlier` ([(speaker, segments)] or [(speaker, segments, hearers)]): out
    loud, or in the user's own lines. With `listener`, only lines that
    listener heard count (a message with hearers None counts for anyone).
    A mention counts only the way it would give the secret away itself:
    "my ankles" from someone the fact isn't about is their own body, and
    "Maddie's ankle" someone else's (live, Dec 8: Maddie's "predict my
    ankles breaking" counted as the secret out, and Bonnie's "you tell him
    I'm hiding a limp" in front of her then passed the guard)."""
    owner = _owner(fact)
    for item in earlier:
        who, segments = item[0], item[1]
        hearers = item[2] if len(item) > 2 else None
        if listener is not None and hearers is not None and listener not in hearers:
            continue
        for segment in segments:
            voice = segment.get("voice") or who
            if voice == speaker:
                continue
            if segment["type"] != "dialogue" and not segment.get("user"):
                continue
            if not mentions(segment["text"], fact["keys"]):
                continue
            for sentence in split_sentences(segment["text"]) or [segment["text"]]:
                if _gives_away(sentence, voice, fact, people, segment["text"], owner):
                    return True
    return False


def find_leaks(segments, speaker, facts, present, earlier=(), memories=(), people=None):
    """Dialogue sentences in `segments` where `speaker` gives away a private
    fact they know in front of someone who doesn't.

    `facts` are the story's fixed facts (story_pack.fixed_fact form, with
    "keys"), `present` the people who would hear the reply, `earlier` the
    recent messages as [(speaker, segments)] or [(speaker, segments,
    hearers)] (the user's segments marked "user": True; hearers, who caught
    each message's words) and `memories` the thread's memories. `people`
    maps every name and alias to {"name", "pronouns"}, so a key the line
    says is someone else's isn't a slip. Returns [(sentence, fact text,
    [people who don't know])]."""
    leaks, flagged = [], set()
    # Facts the speaker knows first: a slip is reported against their own.
    for fact in sorted(guarded(facts), key=lambda fact: speaker not in fact["known_by"]):
        knows = speaker in fact["known_by"]
        owner = _owner(fact, facts)
        if not knows and (owner is None or owner == speaker or owner not in present):
            continue
        unaware = [
            person for person in present
            if person != speaker and not aware(person, fact, facts, memories)
            and not _said_by_others(fact, speaker, earlier, person, people)
        ]
        if not unaware:
            continue
        for sentence, line in _sentences_with_lines(segments):
            hit = (_gives_away(sentence, speaker, fact, people, line, owner) if knows
                   else _points_at(sentence, fact, owner, people, line))
            if sentence not in flagged and hit:
                flagged.add(sentence)
                leaks.append((sentence, fact["text"], unaware))
    return leaks


# Narration that explains a secret instead of showing a sign of it: a key with
# one of these in the same sentence ("her ankle, usually hidden from
# trainers", "tucked where Malik can't see it swell": live, Dec 7 dec7l).
_CONCEALED = re.compile(
    r"\b(?:hid(?:es|den|ing)?|hide|secret(?:ly|s)?|keeps? (?:it |them )?(?:from|hidden|quiet)|"
    r"kept (?:it |them )?(?:from|hidden|quiet)|nobody knows|no one knows|without telling|"
    r"(?:hasn't|has not|doesn't|does not|never) (?:told|tell)|can(?:'|’|no)t see|out of sight|"
    r"behind (?:her|his|their) back)\b",
    re.IGNORECASE,
)
_COMMON = {
    "because", "through", "herself", "himself", "themselves", "others", "something", "anyone",
    "everyone", "nobody", "really", "always", "before", "after", "while", "would", "could", "should",
}


def _telling_words(fact, names=()):
    """Words of a fact's own text, beyond its keys and people's names, that
    would explain it if narration used them next to a key ("trainers",
    "workouts", "Draft")."""
    # Each word of a key counts as the key ("fitness" of "fitness test").
    keys = {part.casefold() for key in fact["keys"] for part in re.findall(r"[A-Za-z]+", key)}
    skip = _COMMON | {part.casefold() for name in names for part in re.findall(r"[A-Za-z]+", name)}
    words = {word.casefold() for word in re.findall(r"[A-Za-z]{6,}", fact["text"])}
    return {word for word in words if word not in skip and not any(word.startswith(k) for k in keys)}


def find_narrated_leaks(segments, facts, reader, earlier=(), memories=(), names=()):
    """Narration sentences that state a private fact `reader` (the user
    character, whose player reads all narration) doesn't know: a key next to
    a word of concealment or a word from the fact's own text (`names`, every
    person's name and alias, don't count as such words). A key alone is an
    outward sign, which is how a secret is meant to show, and is left alone.
    Returns [(sentence, fact text, [reader])]."""
    leaks, flagged = [], set()
    for fact in guarded(facts):
        # Out once anyone, the reader included, has named it where they heard it.
        if aware(reader, fact, facts, memories) or _said_by_others(fact, None, earlier, reader):
            continue
        telling = _telling_words(fact, names)
        for segment in segments:
            if segment.get("type") == "dialogue":
                continue
            for sentence in split_sentences(segment["text"]):
                if sentence in flagged or not mentions(sentence, fact["keys"]):
                    continue
                words = {word.casefold() for word in re.findall(r"[A-Za-z]+", sentence)}
                if _CONCEALED.search(sentence) or words & telling:
                    flagged.add(sentence)
                    leaks.append((sentence, fact["text"], [reader]))
    return leaks


def _sentences_with_lines(segments):
    """(sentence, the dialogue segment it's in) for each dialogue sentence,
    in the order dialogue_sentences gives them."""
    lines = [segment["text"] for segment in segments if segment.get("type") == "dialogue"]
    result = []
    for sentence in dialogue_sentences(segments):
        line = next((text for text in lines if sentence in text), sentence)
        result.append((sentence, line))
    return result


# ----- whose fact is whose (error 10) ---------------------------------------------
#
# The secret guard above catches a fact said in front of the wrong people. A
# mix-up is different: the speaker takes someone else's private fact as their
# own ("I'm done hiding my ankles", Maddie, Dec 6; "wrapping her own ankle";
# "my ankles", Dec 8), or their own narration shows what only the owner knows
# ("ignoring the way Bonnie's ankle screams", Maddie, dec9b, who doesn't
# know). Both come from a 9B model attaching the most-seen word to whoever is
# speaking. Read in Python, with no model call:
# - "own": a key after "my" in the speaker's dialogue, or after "her own",
#   "<speaker>'s" or a pronoun pointing back at the speaker in their own
#   narration. Not when the speaker has a condition of that name on their
#   own card, or someone else just tied the key to the speaker ("Maddie,
#   how's your ankle?", "Maddie's ankle").
# - "unknown": a key aimed at the owner (by name, or by a pronoun whose
#   nearest named person is the owner) in the narration of someone not in
#   on the fact. Dialogue is the secret guard's (find_leaks).

_OWN_POINTERS = {"her", "his", "their"}
# A knock happening to the speaker right now is their own new injury, not
# someone else's fact taken over (Dec 10 replay: "Maddie rolls her ankle on
# the landing and winces" was flagged as Bonnie's ankle).
_KNOCK = re.compile(
    r"\b(?:roll(?:s|ed|ing)?|twist(?:s|ed|ing)?|turn(?:s|ed|ing)?|jar(?:s|red|ring)?|tweak(?:s|ed|ing)?)\s+"
    r"(?:her|his|their|my)\s+(?:own\s+)?(?:left\s+|right\s+)?\w+|"
    r"\b(?:lands?|landed|landing)\s+(?:awkwardly|badly|wrong)|\btak(?:es|ing|e)\s+a\s+knock\b|"
    r"\b(?:gets?|got)\s+(?:clipped|stamped\s+on|caught)\b",
    re.IGNORECASE,
)
# Posture, not the fact: "crossing her ankles" (seen in 3 of the old runs).
_POSTURE = re.compile(r"\bcross(?:es|ed|ing)?\s+(?:her|his|their|my)\s+(?:legs\s+at\s+the\s+)?ankles\b",
                      re.IGNORECASE)


def _named_before(text, people):
    """The person (canonical name) named last in `text`, or None."""
    found = _labels_in(text, people)
    return (people[found[-1][1]].get("name") or found[-1][1]) if found else None


def _labels_of(name, people):
    return [label for label, info in (people or {}).items() if (info.get("name") or label) == name] or [name]


def _tied_to(speaker, fact, earlier, people):
    """Whether someone else's recent line ties one of the fact's keys to
    `speaker` ("Maddie's ankle", "Maddie, how's your ankle?")."""
    labels = _labels_of(speaker, people)
    for item in earlier:
        who, segments = item[0], item[1]
        for segment in segments:
            if (segment.get("voice") or who) == speaker:
                continue
            for sentence in split_sentences(segment.get("text", "")) or [segment.get("text", "")]:
                if mentions(sentence, fact["keys"]) and any(
                        re.search(rf"(?<!\w){re.escape(label)}(?!\w)", sentence) for label in labels):
                    return True
    return False


def find_mixups(segments, speaker, facts, people=None, own_conditions=(), earlier=(), memories=()):
    """Sentences in `speaker`'s reply that mix up whose private fact is
    whose (see the notes above). `people` maps every name and alias to
    {"name", "pronouns"}, `own_conditions` are the condition names on the
    speaker's own card, `earlier` the recent messages as for find_leaks.
    Returns [(sentence, fact text, owner, kind)], kind "own" or "unknown"."""
    people = people or {}
    labels = _labels_of(speaker, people)
    pronouns = str((people.get(speaker) or {}).get("pronouns") or "").casefold()
    fits = _FITS.get(pronouns)
    found, flagged = [], set()
    for fact in guarded(facts):
        owner = _owner(fact, facts)
        if not owner or owner == speaker:
            continue
        has_own = any(part.casefold().startswith(tuple(k.casefold() for k in fact["keys"]))
                      or any(k.casefold() in part.casefold() for k in fact["keys"])
                      for part in own_conditions)
        check_own = not has_own and not _tied_to(speaker, fact, earlier, people)
        knows = speaker in fact["known_by"] or aware(speaker, fact, facts, memories) \
            or _said_by_others(fact, speaker, earlier, speaker, people)
        for segment in segments:
            narration = segment.get("type") != "dialogue"
            text = segment.get("text", "")
            for sentence in split_sentences(text) or [text]:
                if sentence in flagged or _POSTURE.search(sentence):
                    continue
                for key in fact["keys"]:
                    kind = None
                    for match in _pattern(key).finditer(sentence):
                        lead = sentence[:match.start()]
                        words = [w.strip('"“”*,.!?').casefold() for w in lead.split()[-3:]]
                        context = (text[:text.find(sentence)] if sentence in text else "") + lead
                        if not narration:
                            if check_own and "my" in words[-2:]:
                                kind = "own"
                            continue
                        # Narration: whose is it?
                        if check_own and ("own" in words[-2:] and _OWN_POINTERS & set(words[-3:])
                                          or any(re.search(rf"(?<!\w){re.escape(label)}['’]s(?:\s+[\w-]+)?\s*$", lead)
                                                 for label in labels)):
                            kind = "own"
                        elif re.search(rf"(?<!\w)(?:{'|'.join(map(re.escape, _labels_of(owner, people)))})['’]s(?:\s+[\w-]+)?\s*$", lead):
                            kind = None if knows else "unknown"
                        elif re.search(rf"(?<!\w)(?:{'|'.join(map(re.escape, _labels_of(owner, people)))})"
                                       rf"\s+(?:(?:is|was|keeps|kept|starts|started|still|slightly|barely)\s+){{0,2}}$",
                                       lead, re.IGNORECASE) and not re.match(r"\s*['’]?s\b", sentence[match.end():]):
                            # "He watches Bonnie favoring her right side" (error 10's
                            # known miss, Dec 10): the owner doing it, no possessive.
                            kind = None if knows else "unknown"
                        else:
                            pointer = next((w for w in reversed(words) if w in _OWN_POINTERS), None)
                            if pointer is None:
                                continue
                            named = _named_before(context, people)
                            if named in (None, speaker):
                                if check_own and (fits is None or pointer in fits):
                                    kind = "own"
                            elif named == owner and not knows:
                                kind = "unknown"
                        if kind:
                            break
                    if kind == "own" and _KNOCK.search(sentence):
                        kind = None
                    if kind:
                        flagged.add(sentence)
                        found.append((sentence, fact["text"], owner, kind))
                        break
    return found
