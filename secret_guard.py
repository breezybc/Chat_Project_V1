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
isn't a slip. Neither is a key right after "my" ("my ankle", "my left
ankle") from someone the fact isn't about: they're talking about their own
body. A fact is about whoever its text names with "'s" ("Bonnie's right
ankle"), and from them "my ankle" is the secret itself. Narration is never
checked: an outward sign (a wince, a glance at someone's tape) is how a
secret is meant to show.

Someone who isn't in on a fact can still give it away, having seen the
signs in narration: they're checked too, but only with its owner in the
scene and only when the sentence aims a key at the owner ("your ankle",
"that ankle", "Bonnie's ankle"). Ankle talk with Bonnie elsewhere, or about
their own body, is left alone.
"""

import re

from echo_guard import dialogue_sentences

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


def _gives_away(sentence, speaker, fact):
    """Whether `sentence` names one of the fact's keys in a way that gives it
    away. "My ankle", "my left ankle" from someone the fact isn't about is
    their own body (seen live: Maddie, with her own hamstring cramping, said
    "holding my ankles"). From the person it is about, it's the secret."""
    owner = _owns(speaker, fact)
    for key in fact["keys"]:
        for match in _pattern(key).finditer(sentence):
            before = [w.strip('"“”*,').casefold() for w in sentence[:match.start()].split()[-2:]]
            if owner or "my" not in before:
                return True
    return False


_POINTING = {"your", "her", "his", "their", "that", "those"}


def _owner(fact):
    """Whoever the fact is about: the first name with "'s" in its text."""
    match = re.search(r"\b([A-Z][\w-]*)['’]s\b", fact["text"])
    return match.group(1) if match else None


def _points_at(sentence, fact, owner):
    """For someone not in on a fact: whether `sentence` aims one of its keys
    at the owner ("your ankle", "that ankle", "Bonnie's ankle"), as in the
    Dec 6 run where Maddie, who no longer starts out knowing, mocked
    Bonnie's ankle in front of the team three times."""
    for key in fact["keys"]:
        for match in _pattern(key).finditer(sentence):
            before = [w.strip('"“”*,').casefold() for w in sentence[:match.start()].split()[-2:]]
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


def _said_by_others(fact, speaker, earlier):
    """Whether someone other than `speaker` named one of the fact's keys in
    `earlier` ([(speaker, segments)]): out loud, or in the user's own lines."""
    for who, segments in earlier:
        for segment in segments:
            voice = segment.get("voice") or who
            if voice == speaker:
                continue
            if segment["type"] != "dialogue" and not segment.get("user"):
                continue
            if mentions(segment["text"], fact["keys"]):
                return True
    return False


def find_leaks(segments, speaker, facts, present, earlier=(), memories=()):
    """Dialogue sentences in `segments` where `speaker` gives away a private
    fact they know in front of someone who doesn't.

    `facts` are the story's fixed facts (story_pack.fixed_fact form, with
    "keys"), `present` the people in the scene, `earlier` the recent messages
    as [(speaker, segments)] (the user's segments marked "user": True) and
    `memories` the thread's memories. Returns [(sentence, fact text,
    [people who don't know])]."""
    leaks, flagged = [], set()
    # Facts the speaker knows first: a slip is reported against their own.
    for fact in sorted(guarded(facts), key=lambda fact: speaker not in fact["known_by"]):
        knows = speaker in fact["known_by"]
        owner = _owner(fact)
        if not knows and (owner is None or owner == speaker or owner not in present):
            continue
        unaware = [
            person for person in present
            if person != speaker and not aware(person, fact, facts, memories)
        ]
        if not unaware or _said_by_others(fact, speaker, earlier):
            continue
        for sentence in dialogue_sentences(segments):
            hit = _gives_away(sentence, speaker, fact) if knows else _points_at(sentence, fact, owner)
            if sentence not in flagged and hit:
                flagged.add(sentence)
                leaks.append((sentence, fact["text"], unaware))
    return leaks
