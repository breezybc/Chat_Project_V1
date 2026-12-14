"""Memory (Phase 4.3): what each character remembers, and who knows it.

The recent transcript is only the last few thousand tokens. Everything older
reaches a character through memories: one-sentence notes ("Day 3: Maddie
covered for Bonnie's late arrival in front of Coach Reyes"), each with the
people who know it.

Three layers (Eric, Dec 8; schema 9). All are rows of one table, so knowers,
undo and forks work the same for each:
- Episodic, what happened: events, conversations (something said that
  someone may hold them to: a claim, a position, a refusal), promises,
  secrets and chapter summaries. The same event again on another occasion
  makes the memory a step stronger ("2 times so far") instead of being
  dropped as a repeat.
- Semantic, what people know: facts, each with a subject and what about
  them ("Maddie" / "position"). A newer fact about the same thing replaces
  the older one for everyone who learns it; someone who never heard the
  news keeps the old fact. Facts are never merged into summaries.
- Emotional, what it meant to each person: feelings and changed views,
  known only by their owner, open until something settles them, fading
  with story days (feelings.py has the rules). They sit alongside the
  relationship numbers and never move them.
Each layer has its own part of a speaker's prompt, with its own budget:
what happened (SLOTS memories, PROMISE_SLOTS open promises, SUMMARY_SLOTS
summaries), what they know (FACT_SLOTS facts about the people and the place
here) and what still matters to them (FEELING_SLOTS open feelings, people
here first). A memory an open feeling points at is recalled more readily
and never merged into a summary.

When memories are written. After each response batch, the messages not yet
covered are split into scenes: a scene ends when the user's location
changes, when a time skip starts a new story day, or when the story moves to
or from an off-screen /continue. Each finished scene, and the current scene
once it reaches EVERY_MESSAGES, goes to one extraction call that returns:

    memories  new events, facts, promises and secrets
    promises  open promises that were kept or broken in this scene
    shared    things some people knew that someone present was just told

Who knows what. Knowers are decided per message, not per scene
(perception.py, Eric's guide): a note's knowers are the people who perceived
the messages it is about (the ones whose words it shares most): who saw
them, for something that happened in narration, or who heard them, for
something said. Someone who walked in at the end doesn't know the start; a
whisper is known by the two people in it. The model's "known_by" can narrow
that list, never widen it. Messages saved before perception go by who was
in their scene. When someone is told later (and heard someone who knew),
they are added as a knower at that message.
A character's prompt only ever contains memories they know, so Maddie can't
mention Bonnie's ankle unless she saw it or was told.

Undo. Every row hangs off the newest message it came from (see storage.py),
so /undo and /retry delete it with its messages. A kept or broken promise is
a new row that marks the open one replaced; a chapter summary marks the
events it absorbed. Deleting the new row clears the mark, so the originals
come back. Which messages are already covered, and the story day, are a
snapshot on each message like the scene state.

Consolidation. Past CONSOLIDATE_AT active episodic memories, or when a story
week has passed since the last summary, one call merges the oldest
unimportant events and conversations (importance 1-3, the same people
knowing them all) into a chapter summary. Promises, secrets, importance 4-5,
facts, feelings and anything an open feeling points at are never merged.
"""

import json
import re

import feelings as feeling_rules
import perception
from presence import perceivers, same_place as building_same_place
from secret_guard import aware, guarded, mentions
from text_utils import clamp_int, key_words, render_messages

EVERY_MESSAGES = 12          # write memories at least this often within a scene
MAX_SPAN = 30                # most messages one extraction reads
CONTEXT_MESSAGES = 3         # earlier messages shown for context only
MAX_NEW = 5                  # most memories one scene adds
KINDS = ("event", "conversation", "fact", "promise", "secret")
EPISODIC_KINDS = ("event", "conversation", "secret")   # recalled by score (promises and summaries apart)
SUBJECT_LIMIT = 40
ATTRIBUTE_WORDS = 3
# Words every promise note uses, which prove nothing about what was said.
PROMISE_WORDS = {
    "promised", "promise", "promises", "swore", "vowed", "agreed", "pledged", "would",
    "will", "later", "next", "told", "said", "make", "sure",
}
_PROMISE_VERB = re.compile(r"\b(?:promis\w*|swore|sworn|vow\w*|pledg\w*|agree\w*|committed|gave (?:his|her|their) word)\b", re.I)
# Not "won't"/"would not": "promised he would not tell" is still a promise.
_REFUSAL = re.compile(r"\b(?:refus\w*|declin\w*|reject\w*|turned down|did not agree|didn't agree)\b", re.I)
# "Eric asked Bonnie to promise she would ice it" is a request, not her promise.
_ASKED_TO = re.compile(r"\b(?:asked|wanted|told|begged|urged)\b[^.]*?\bto (?:promise|swear|vow|agree)\b", re.I)
# In the promiser's own words: asking for a promise, and giving one.
_ASKED_FOR = re.compile(r"\b(?:promise|swear(?: to)?) me\b", re.I)
_GAVE = re.compile(r"\bI(?:'ll| will| promise| swear)\b", re.I)
TEXT_LIMIT = 220
DUPLICATE_SHARE = 0.75       # key-word overlap that makes a new memory a repeat
SHARE_CANDIDATES = 8         # things-not-everyone-knows offered to the extraction
PROMISE_CANDIDATES = 6

SLOTS = 5                    # remembered events and conversations per speaker prompt
PROMISE_SLOTS = 3
SUMMARY_SLOTS = 2
FACT_SLOTS = 4               # facts per speaker prompt, the people and place here first
FEELING_SLOTS = 3            # open feelings per speaker prompt, the people here first
RECENT_TEXT_MESSAGES = 3     # messages whose words count as "on topic"
SIGNIFICANT = 2              # recall bonus for a memory one of the speaker's feelings points at

CONSOLIDATE_AT = 60          # active memories that trigger a summary
WEEK = 7                     # story days between summaries
MERGE_MAX_IMPORTANCE = 3
MIN_GROUP = 5                # fewest memories worth one summary
KEEP_RECENT = 10             # the newest memories are never merged


def empty_state():
    return {"covered": 0, "day": 0}


def present_at(scene_state, focus_location, user_name, same_place):
    """Who can see and hear what happens in a message's scene. Silent
    characters still hear; unavailable ones don't. Once the user's location
    is known, someone with no location isn't there (scene_manager.py); in a
    snapshot from before Dec 7 (no "version"), no location meant present.
    The rules live in presence.py; the user character comes first."""
    names = perceivers(scene_state, user_name, focus_location, same_place)
    if focus_location is None:
        return [user_name] + [name for name in names if name != user_name]
    return names


def _clean_text(value):
    text = " ".join(str(value or "").split())
    text = re.sub(r"^(?:day|days)\s+\d+(?:\s*[-–]\s*\d+)?\s*[:,.-]\s*", "", text, flags=re.I)
    if len(text) > TEXT_LIMIT:
        text = text[:TEXT_LIMIT].rsplit(" ", 1)[0].rstrip(",;:") + "..."
    return text


def render(memory):
    """One memory as a prompt line, with its story day."""
    if memory["kind"] == "summary":
        return memory["text"]
    if memory.get("layer") == "emotional":
        return f"Day {memory['story_day'] + 1}: {memory.get('attribute') or 'feels about'} " \
               f"{memory.get('subject') or '?'}: {memory['text']}"
    times = memory.get("times") or 1
    again = f" ({times} times so far)" if times > 1 else ""
    return f"Day {memory['story_day'] + 1}: {memory['text']}{again}"


_NUMBER_WORDS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
                 "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12", "noon": "12"}


def _figures(text):
    """The numbers in a text, words as digits ("seven" is 7; "7:30" stays
    whole), for telling news from a fact told again."""
    found = set(re.findall(r"\d+(?:[:.]\d+)?", text or ""))
    found |= {_NUMBER_WORDS[word] for word in re.findall(r"[a-z]+", (text or "").casefold()) if word in _NUMBER_WORDS}
    return found


_REPORT_WORDS = {"told", "tells", "said", "says", "asked", "asks", "would", "will", "she's", "he's"}


def _shares_a_word(a, b):
    """Whether two facts share a word of what they say: not a name (a word
    written with a capital), not "told" or "said"."""
    def words(text):
        names = {word.casefold() for word in re.findall(r"\b[A-Z][a-z'’]+", text or "")}
        return {word[:5] for word in key_words(text or "") if word not in names and word not in _REPORT_WORDS}
    return bool(words(a) & words(b))


# What-time words: "schedule", "departure time" and "time" are one attribute
# when a figure changes (live, dec8e: the bus at 7, then 9, filed under
# "Bus / schedule", "bus departure / time" and "bus schedule / time").
_TIME_WORDS = {"time", "times", "schedule", "departure", "when", "date", "day", "hour", "start", "kickoff",
               "kick-off", "leaves", "leaving", "arrival", "meeting", "call"}


# A fact that reports what someone says rather than what is so.
_CLAIM = re.compile(
    r"\b(?:claim(?:s|ed)?|insist(?:s|ed)?|pretend(?:s|ed)?|lie[sd]?|lying|swear(?:s)?|swore|"
    r"brush(?:es|ed)\s+(?:it|this|that)\s+off|play(?:s|ed)\s+(?:it|this|that)\s+off|denie[sd]|deny|"
    r"cover(?:s|ed)?\s+(?:it|for)|excuse|blame[sd]?\s+(?:it|the))\b",
    re.IGNORECASE,
)


def _subject_words(subject):
    return {word for word in re.findall(r"[a-z0-9'-]+", str(subject or "").casefold())
            if len(word) >= 3 and word not in ("the", "and")}


def _close_subjects(a, b):
    """The same subject in other words: equal, or one's words all in the
    other's ("bus" and "bus schedule"; not "team bus" and "team practice")."""
    a_words, b_words = _subject_words(a), _subject_words(b)
    return bool(a_words and b_words) and (a_words <= b_words or b_words <= a_words)


def _close_attributes(a, b):
    a_words, b_words = set(str(a or "").split()), set(str(b or "").split())
    return bool(a_words & b_words) or bool(a_words & _TIME_WORDS and b_words & _TIME_WORDS)


def _shared_topic(text, other, subject):
    """True when two facts share a word (by its first five letters) beyond
    their subject's name and the words of claiming."""
    skip = {word[:5] for word in re.findall(r"[a-z]+", (subject or "").casefold())}

    def stems(value):
        return {word.split("'")[0][:5] for word in key_words(value)
                if not _CLAIM.fullmatch(word)} - skip

    return bool(stems(text) & stems(other))


def _attribute(value):
    """What a fact is about ("position", "home"), lower case, a few words."""
    words = re.findall(r"[a-z0-9][a-z0-9'-]*", str(value or "").casefold())
    words = [word for word in words if word not in ("the", "a", "an", "his", "her", "their", "its")]
    return " ".join(words[:ATTRIBUTE_WORDS]) or None


class Memory:
    def __init__(self, store, thread_id, characters, user, supporting=(), private_facts=()):
        self.store = store
        self.thread_id = thread_id
        self.cast = [profile["name"] for profile in characters]
        self.user_name = user["name"]
        self.people = self.cast + [self.user_name]
        # Supporting cast can be in a memory, but only main characters know.
        self.supporting = list(supporting)
        # Private facts with give-away keys (secret_guard.py): who may learn them.
        self.private = guarded(private_facts)
        self.state = empty_state()

    # ----- state ---------------------------------------------------------------

    def reset(self):
        self.state = empty_state()

    def restore(self, history):
        if not history:
            self.state = empty_state()
            return
        saved = history[-1].get("memory_state")
        # A thread from before memory starts remembering from where it is.
        self.state = {**empty_state(), **saved} if saved else {"covered": len(history), "day": 0}

    def snapshot(self):
        return dict(self.state)

    @property
    def day(self):
        return self.state["day"]

    def advance(self, days):
        """A time skip: later messages belong to a new story day (and scene)."""
        self.state["day"] += max(0, int(days or 0))

    def mark_skip(self):
        """A time skip within the day ("that night"): later messages are a new
        scene even at the same place."""
        self.state["skip"] = self.state.get("skip", 0) + 1

    def active(self):
        return self.store.load_memories(self.thread_id)

    # ----- scenes ----------------------------------------------------------------

    def _scene_key(self, entry):
        place = entry["focus_location"]
        if place is None:
            place = (entry["scene_state"].get("characters", {}).get(self.user_name) or {}).get("location")
        saved = entry.get("memory_state") or {}
        return {"offscreen": entry["focus_location"] is not None, "place": place,
                "day": saved.get("day", 0), "skip": saved.get("skip", 0)}

    @staticmethod
    def _same_scene(a, b, same_place):
        if a["offscreen"] != b["offscreen"] or a["day"] != b["day"] or a.get("skip", 0) != b.get("skip", 0):
            return False
        if a["place"] is None or b["place"] is None:
            return a["place"] is None and b["place"] is None
        return same_place(a["place"], b["place"])

    def scenes(self, entries, same_place):
        """Split messages into scenes: [(key, [entries])]."""
        groups = []
        for entry in entries:
            key = self._scene_key(entry)
            if groups and self._same_scene(groups[-1][0], key, same_place):
                groups[-1][1].append(entry)
            else:
                groups.append((key, [entry]))
        return groups

    def present(self, entries, same_place):
        """Everyone who was there for any of `entries`, in cast order.

        Someone with no recorded place counts only if they spoke in the
        scene or its narration mentions them: the scene tracker leaves
        people without a place until narration puts them somewhere, and
        routing treats them as around, but a memory shouldn't credit Malik
        with a locker-room talk nobody saw him at (ROADMAP error 14)."""
        speakers = {entry["speaker"] for entry in entries}
        narration = " ".join(
            segment["text"] for entry in entries for segment in entry["segments"]
            if segment["type"] == "narration"
        )
        names = set(speakers)
        for entry in entries:
            people = entry["scene_state"].get("characters", {})
            for name in self._perceivers(entry, perception.KNOWS, same_place):
                unplaced = name != self.user_name and not (people.get(name) or {}).get("location")
                if unplaced and name not in speakers and not _named(name, narration):
                    continue
                names.add(name)
        return [name for name in self.people if name in names]

    def _perceivers(self, entry, wanted, same_place):
        """Who perceived one message at a level in `wanted` (perception.py's
        HEARS, SEES or KNOWS), in cast order, the speaker included. A message
        saved before perception goes by who was in its scene (presence.py)."""
        if not entry.get("perception"):
            names = present_at(entry["scene_state"], entry["focus_location"], self.user_name, same_place)
        else:
            found = perception.levels(entry, user_name=self.user_name, same=same_place) or {}
            names = [name for name, level in found.items() if level in wanted]
        names = set(names) | {entry["speaker"]}
        return [name for name in self.people if name in names]

    def _note_knowers(self, text, entries, same_place):
        """Who can know what a note says, from the messages it is about: the
        ones whose words share the most key words with it. The people who
        saw them when the note matches their narration better than their
        speech, otherwise the people who heard them; with several equally
        good messages, the people who perceived all of them. With no message
        to go by, the people who heard at least half the scene."""
        if not entries:
            return []
        # A message only part of which was whispered counts as its two parts
        # (perception.split, error 48): the whispered words reach only the
        # people they were whispered to.
        entries = [part for entry in entries for part in perception.split(entry)]
        names = {part.casefold() for name in self.people + self.supporting for part in name.split()}
        words = {word.split("'")[0][:5] for word in key_words(text) if word.split("'")[0] not in names}
        scored = []
        for entry in entries:
            narrated = {word[:5] for segment in entry["segments"] if segment["type"] == "narration"
                        for word in key_words(segment["text"])}
            spoken = {word[:5] for segment in entry["segments"] if segment["type"] == "dialogue"
                      for word in key_words(segment["text"])}
            seen, said = len(words & narrated), len(words & spoken)
            scored.append((max(seen, said), seen > said, entry))
        best = max((score for score, _, _ in scored), default=0)
        if best >= 2 or (best == 1 and len(words) <= 2):
            groups = [set(self._perceivers(entry, perception.SEES if narrated else perception.HEARS, same_place))
                      for score, narrated, entry in scored if score == best]
            known = set.intersection(*groups)
            if known:
                return [name for name in self.people if name in known]
        counts = {}
        for entry in entries:
            for name in self._perceivers(entry, perception.HEARS, same_place):
                counts[name] = counts.get(name, 0) + 1
        return [name for name in self.people if counts.get(name, 0) * 2 >= len(entries)]

    # ----- writing memories ---------------------------------------------------------

    def update(self, history, same_place, ask):
        """Write memories for every finished scene not yet covered (and the
        current scene, once it is long enough), then consolidate if due.
        Marks the covered messages in `history` and the database."""
        report = {"added": [], "resolved": [], "shared": [], "summary": None, "reinforced": [], "updated": []}
        covered = min(self.state["covered"], len(history))
        groups = self.scenes(history[covered:], same_place)
        if not groups:
            return report
        finished = groups if len(groups[-1][1]) >= EVERY_MESSAGES else groups[:-1]
        for key, entries in finished:
            start = covered
            covered += len(entries)
            self._extract(history[max(0, start - CONTEXT_MESSAGES):start], entries[-MAX_SPAN:],
                          key, self.present(entries, same_place), ask, report, same_place)
            self.state["covered"] = covered
            self.store.mark_memory_covered(self.thread_id, entries[-1]["id"], covered)
            for entry in history[covered - 1:]:
                entry["memory_state"] = {**(entry.get("memory_state") or {}), "covered": covered}
        if finished:
            report["summary"] = self.consolidate(history[-1]["id"], ask)
        return report

    def _extract(self, earlier, entries, key, present, ask, report, same_place=building_same_place):
        active = self.active()
        here = set(present)
        speakers = {entry["speaker"] for entry in entries}
        promises = [
            memory for memory in active
            if memory["kind"] == "promise" and memory["status"] == "open"
            and here & set(memory["participants"])
        ][-PROMISE_CANDIDATES:]
        # Things someone speaking here knows and someone present doesn't.
        shareable = sorted(
            (memory for memory in active
             if memory["kind"] != "summary" and memory.get("layer") != "emotional"
             and speakers & set(memory["knowers"]) and here - set(memory["knowers"])),
            key=lambda memory: (memory["importance"], memory["id"]), reverse=True,
        )[:SHARE_CANDIDATES]
        promise_ids = {f"P{n}": memory for n, memory in enumerate(promises, 1)}
        share_ids = {f"K{n}": memory for n, memory in enumerate(shareable, 1)}

        system_prompt = self._extract_system_prompt(present, key)
        sections = []
        if promise_ids:
            sections.append("OPEN PROMISES:\n" + "\n".join(
                f"{label}: {render(memory)}" for label, memory in promise_ids.items()))
        if share_ids:
            sections.append("THINGS NOT EVERYONE PRESENT KNOWS YET:\n" + "\n".join(
                f"{label}: {render(memory)} (known by {', '.join(memory['knowers'])})"
                for label, memory in share_ids.items()))
        sections.append("EARLIER (context only; don't report from here):\n"
                        + (render_messages(earlier) or "(nothing)"))
        sections.append("NEW MESSAGES (report from these only):\n" + render_messages(entries))
        try:
            data = json.loads(ask(system_prompt, "\n\n".join(sections)))
        except (json.JSONDecodeError, TypeError):
            return
        if not isinstance(data, dict):
            return

        first_id, last_id = entries[0]["id"], entries[-1]["id"]
        common = {"location": key["place"], "story_day": key["day"], "first_message_id": first_id}
        for item in self._validate(data.get("memories"), present, active, entries, same_place, key):
            same, repeat, older = item.pop("same_as", None), item.pop("repeat_of", None), item.pop("supersedes", None)
            if same is not None:
                # A fact told again: whoever didn't know it learns it here,
                # and an older fact about the same thing goes once everyone
                # who knew it knows this one.
                told = [name for name in item["knowers"] if name not in same["knowers"]]
                for name in told:
                    self.store.add_knower(same["id"], name, last_id)
                if told:
                    same["knowers"] = same["knowers"] + told
                    self._retire_older(same, active)
                continue
            if repeat is not None:
                memory_id = self._reinforce(repeat, item, last_id, common)
                report["reinforced"].append({**item, "id": memory_id, "times": repeat.get("times", 1) + 1})
                continue
            memory_id = self.store.add_memory(
                self.thread_id, item["kind"], item["text"], last_id, item["knowers"],
                participants=item["participants"], importance=item["importance"],
                status="open" if item["kind"] == "promise" else None,
                subject=item.get("subject"), attribute=item.get("attribute"), **common,
            )
            if older is not None:
                # The newer fact replaces the older one once everyone who knew
                # the old one knows the new one; until then each person's
                # newest fact is the one recalled (facts()).
                self._retire_older({**item, "id": memory_id}, active, also=older)
                report["updated"].append({"old": older["text"], "new": item["text"], "id": memory_id})
            report["added"].append({**item, "id": memory_id})

        for item in _items(data.get("promises")):
            original = promise_ids.pop(str(item.get("id", "")).strip().upper(), None)
            status = str(item.get("status", "")).strip().lower()
            if original is None or status not in ("kept", "broken"):
                continue
            if not self._evidence_holds(_clean_text(item.get("evidence")), original["text"], entries):
                # Live runs marked promises broken with nothing in the scene
                # about them. Without words from the messages that bear on
                # the promise, it stays open.
                continue
            memory_id = self.store.add_memory(
                self.thread_id, "promise", f"{original['text']} ({status} on day {key['day'] + 1})",
                last_id, list(dict.fromkeys(original["knowers"] + present)),
                participants=original["participants"], importance=original["importance"],
                status=status, **common,
            )
            self.store.replace_memories([original["id"]], memory_id)
            report["resolved"].append({
                "id": memory_id, "text": original["text"], "status": status,
                "promiser": _first_named(original["text"], self.people),
                "participants": original["participants"],
                "message": last_id, "day": key["day"], "place": key["place"],
            })

        names = {name.casefold(): name for name in present}
        for item in _items(data.get("shared")):
            memory = share_ids.get(str(item.get("id", "")).strip().upper())
            if memory is None:
                continue
            told = [names[str(name).strip().casefold()] for name in _list(item.get("with"))
                    if str(name).strip().casefold() in names]
            told = [name for name in dict.fromkeys(told) if name not in memory["knowers"]]
            # Told means heard it from someone who knew (perception.py).
            told = [name for name in told
                    if any(entry["speaker"] in memory["knowers"]
                           and name in self._perceivers(entry, perception.HEARS, same_place)
                           for entry in entries)]
            for name in told:
                self.store.add_knower(memory["id"], name, last_id)
            if told:
                memory["knowers"] = memory["knowers"] + told
                report["shared"].append({"text": memory["text"], "with": told})

    def _validate(self, raw, present, active, entries=(), same_place=building_same_place, key=None):
        """Clean the model's memories: known kinds and names, no repeats, and
        no promise the person didn't make out loud in `entries`. Knowers
        come from who perceived the messages each note is about
        (_note_knowers); the model's known_by can only narrow them.

        Repeats are judged within a layer. An event or conversation already
        remembered is dropped, unless it happened again on another occasion
        (another day or place than `key`, the scene's): then it is marked
        "repeat_of" the old memory, which it reinforces. A fact gets its
        subject and what it is about; one about the same thing as a fact
        already known is marked "same_as" it (told again) or "supersedes" it
        (news). A conversation must be words its speaker said here."""
        everyone = {name.casefold(): name for name in self.people + self.supporting}
        here = {name.casefold(): name for name in present}
        episodic = [memory for memory in active[-60:] if memory.get("layer", "episodic") == "episodic"
                    and memory["kind"] in ("event", "conversation", "secret", "promise")]
        semantic = [memory for memory in active if memory.get("layer") == "semantic"]
        seen = []
        memories = []
        for item in _items(raw):
            text = _clean_text(item.get("text"))
            words = key_words(text)
            if len(text.split()) < 4 or not words:
                continue
            if any(len(words & old) / len(words) >= DUPLICATE_SHARE for old in seen if old):
                continue
            kind = str(item.get("kind", "event")).strip().lower()
            kind = kind if kind in KINDS else "event"
            if kind == "conversation" and entries and not self._spoke(text, entries):
                # Words nobody said here are something that happened, at most.
                kind = "event"
            if kind == "promise" and (_REFUSAL.search(text) or _ASKED_TO.search(text)
                                      or not _PROMISE_VERB.search(text)):
                # "Maddie refused to cover Eric's shift" was filed as a promise
                # (and later "broken"). A note that doesn't say anyone promised
                # is something that happened.
                kind = "event"
            if kind == "promise" and entries and not self._promise_was_said(text, entries):
                continue
            participants = [everyone[str(name).strip().casefold()] for name in _list(item.get("participants"))
                            if str(name).strip().casefold() in everyone]
            participants += [name for name in everyone.values()
                             if re.search(rf"\b{re.escape(name)}\b", text)]
            participants = list(dict.fromkeys(participants))
            known_by = [here[str(name).strip().casefold()] for name in _list(item.get("known_by"))
                        if str(name).strip().casefold() in here]
            if not known_by and kind == "secret":
                known_by = [name for name in participants if name in present]
            # Who perceived what the note is about; the model can only narrow it.
            perceived = [name for name in self._note_knowers(text, entries, same_place) if name in present] \
                if entries else list(present)
            perceived = perceived or list(present)
            if known_by:
                # Whoever the note is about knows it ("Bonnie hid her ankle
                # injury" is known by Bonnie), even when the model forgets,
                # if they perceived it.
                subject = _first_named(text, present)
                if subject and subject not in known_by and subject in perceived:
                    known_by.insert(0, subject)
            knowers = [name for name in dict.fromkeys(known_by) if name in perceived] or perceived
            note = {
                "kind": kind,
                "text": text,
                "participants": participants,
                "importance": clamp_int(item.get("importance"), 1, 5, 2),
                "knowers": self._private_knowers(text, knowers, present, entries),
            }
            if kind == "fact":
                note["subject"], note["attribute"] = self._fact_key(item, text)
                match, row = self._fact_match(note, words, semantic)
                if match:
                    note["same_as" if match == "same" else "supersedes"] = row
            else:
                if kind == "conversation":
                    note["subject"] = _first_named(text, self.people + self.supporting)
                old = next((memory for memory in reversed(episodic)
                            if len(words & key_words(memory["text"])) / len(words) >= DUPLICATE_SHARE), None)
                if old is not None:
                    if key is None or kind not in ("event", "conversation") or old["kind"] != kind \
                            or not self._other_occasion(old, key, same_place):
                        continue   # already remembered
                    note["repeat_of"] = old
            memories.append(note)
            seen.append(words)
            if len(memories) == MAX_NEW:
                break
        return memories

    def _spoke(self, text, entries):
        """Whether the person a note names first said something in `entries`
        (a side character through the narrator's voice counts)."""
        speaker = _first_named(text, self.people + self.supporting)
        if speaker is None:
            return False
        # "Sam" or "Priya" is the voice "Sam Ortiz" or "Priya Shah" (error 50:
        # a side character's own words were always filed as an event).
        return any(
            segment["type"] == "dialogue" and (
                (segment.get("voice") and speaker in (segment["voice"], *segment["voice"].split()))
                or (not segment.get("voice") and entry["speaker"] == speaker))
            for entry in entries for segment in entry["segments"]
        )

    def _person(self, label):
        """The person `label` names (full or first name), or None."""
        label = str(label or "").strip().casefold()
        if not label:
            return None
        for name in self.people + self.supporting:
            if label in (name.casefold(), name.split()[0].casefold()):
                return name
        return None

    def _fact_key(self, item, text):
        """(subject, attribute) for a fact: who or what it is about, and what
        about them, from the model's "subject" and "about", or the first
        person the text names."""
        subject = str(item.get("subject") or "").strip()
        subject = self._person(subject) or (_clean_text(subject)[:SUBJECT_LIMIT].strip() if subject else "")
        subject = subject or _first_named(text, self.people + self.supporting)
        return subject or None, _attribute(item.get("about") or item.get("attribute"))

    @staticmethod
    def _fact_match(note, words, semantic):
        """("same", row) for a fact already known in other words, ("newer",
        row) for news about the same subject and attribute, else (None, None).
        Two facts with different figures are never the same: "the bus leaves
        at 9" is news after "the bus leaves at 7", though the words match."""
        subject, attribute = (note.get("subject") or "").casefold(), note.get("attribute")
        figures = _figures(note["text"])

        def same(row):
            return len(words & key_words(row["text"])) / len(words) >= DUPLICATE_SHARE \
                and _figures(row["text"]) == figures

        if subject and attribute:
            for row in reversed(semantic):
                if (row.get("subject") or "").casefold() == subject and row.get("attribute") == attribute:
                    if not same(row) and _CLAIM.search(note["text"]) and not _CLAIM.search(row["text"]):
                        # Someone's claim doesn't replace what was seen
                        # (live, dec8e: "Bonnie claimed she was recalibrating
                        # her center of gravity" replaced "Bonnie's ankle
                        # shifted under her cleat", both "Bonnie / injury").
                        return None, None
                    if not same(row) and not figures and not _shares_a_word(note["text"], row["text"]):
                        # The same key on two unrelated facts is the model's
                        # label, not news (live, dec10c: "Bonnie refused
                        # Eric's request to call over to the kitchen"
                        # replaced "Bonnie told Malik she is tired from
                        # clinicals", both "Bonnie / schedule").
                        continue
                    if not same(row) and _CLAIM.search(note["text"]) and _CLAIM.search(row["text"]) \
                            and not _shared_topic(note["text"], row["text"], subject):
                        # Two claims on different things aren't news of each
                        # other (live, dec9f: "her touch is never a trick"
                        # was replaced by "the only one who can hold a drink
                        # without spilling it", both "Bonnie" claims).
                        return None, None
                    return ("same" if same(row) else "newer"), row
            if figures:
                # The same subject and attribute in other words, with a
                # figure on both sides: the figure says whether it's news.
                for row in reversed(semantic):
                    if _close_subjects(subject, row.get("subject")) \
                            and _close_attributes(attribute, row.get("attribute")) and _figures(row["text"]):
                        return ("same" if _figures(row["text"]) == figures else "newer"), row
        for row in reversed(semantic):
            if same(row):
                return "same", row
        return None, None

    @staticmethod
    def _other_occasion(memory, key, same_place):
        """Whether a scene (`key`) is another occasion than a memory's own:
        another story day, or another place."""
        if memory["story_day"] != key["day"]:
            return True
        a, b = memory.get("location"), key.get("place")
        if a is None or b is None:
            return (a is None) != (b is None)
        return not same_place(a, b)

    def _reinforce(self, old, item, last_id, common):
        """The same event (or conversation) on another occasion: a new row
        with the count raised replaces the old one, keeping who knew it and
        adding who saw it this time. Undoing it brings the old row back."""
        knowers = self.store.memory_knowers(old["id"])
        known = {name for name, _ in knowers}
        knowers += [(name, None) for name in item["knowers"] if name not in known]
        memory_id = self.store.add_memory(
            self.thread_id, old["kind"], old["text"], last_id, knowers,
            participants=list(dict.fromkeys(old["participants"] + item["participants"])),
            importance=max(old["importance"], item["importance"]), status=old.get("status"),
            location=common["location"], story_day=common["story_day"],
            first_message_id=old.get("first_message_id") or common["first_message_id"],
            layer=old.get("layer"), subject=old.get("subject"), attribute=old.get("attribute"),
            times=(old.get("times") or 1) + 1,
        )
        self.store.replace_memories([old["id"]], memory_id)
        return memory_id

    def _retire_older(self, newer, active, also=None):
        """Mark older facts about the same subject and attribute as `newer`
        replaced by it, once everyone who knew them knows `newer`; `also`,
        the fact the match found under close keys, goes the same way (live,
        dec8f: "bus schedule / time" was logged as the news after "bus
        schedule / departure time", but the old one stayed, and Maddie
        answered 7 the next morning). Undoing `newer` (or the telling)
        brings them back."""
        subject, attribute = (newer.get("subject") or "").casefold(), newer.get("attribute")
        if not subject or not attribute:
            return
        known = set(newer["knowers"])
        found = (also or {}).get("id")
        old = [row["id"] for row in active
               if row.get("layer") == "semantic" and row["id"] < newer["id"] and row.get("replaced_by") is None
               and (((row.get("subject") or "").casefold() == subject and row.get("attribute") == attribute)
                    or row["id"] == found)
               and set(row["knowers"]) <= known]
        if old:
            self.store.replace_memories(old, newer["id"])

    def _promise_was_said(self, text, entries):
        """True if the person a promise names first said, in these messages,
        something with its key words ("cover", "shift", "Saturday"). The
        extraction model sometimes invents promises nobody made (ROADMAP
        error 9); one with no words in common with the promiser's own lines
        is dropped."""
        promiser = _first_named(text, self.people)
        if promiser is None:
            return False
        said = " ".join(
            segment["text"] for entry in entries if entry["speaker"] == promiser
            for segment in entry["segments"] if segment["type"] == "dialogue"
        )
        if _ASKED_FOR.search(said) and not _GAVE.search(said):
            # They asked for the promise ("promise me you'll ice it"); the
            # note turned it round into "Eric promised Bonnie she would ice
            # her ankle" (Dec 6 long play).
            return False
        names = {word.casefold() for name in self.people + self.supporting for word in name.split()}
        wanted = {
            word[:5] for word in key_words(text)
            if word not in names and word not in PROMISE_WORDS
        }
        return bool(wanted & {word[:5] for word in key_words(said)})

    def _private_knowers(self, text, knowers, present, entries):
        """Narrow a note's knowers when it touches a private fact nobody said
        out loud. In a live run Bonnie's own narration ("hiding the stiff
        angle of her right ankle") became "Bonnie has a stiff right ankle",
        known by everyone present, and from then on the secret guard took
        everyone for an insider. A secret shown in narration is a sign, not
        news: only the people already in on it, and the user if their own
        lines mention it (they saw it), keep the note."""
        keys = [key for fact in self.private if mentions(text, fact["keys"]) for key in fact["keys"]]
        if not keys:
            return knowers
        segments = [(entry["speaker"], segment) for entry in entries for segment in entry["segments"]]
        if any(segment["type"] == "dialogue" and mentions(segment["text"], keys) for _, segment in segments):
            return knowers          # said out loud: everyone there heard it
        insiders = {name for fact in self.private if set(fact["keys"]) & set(keys) for name in fact["known_by"]}
        if any(who == self.user_name and mentions(segment["text"], keys) for who, segment in segments):
            insiders.add(self.user_name)
        narrowed = [name for name in knowers if name in insiders]
        return narrowed or [name for name in present if name in insiders] or knowers

    def _evidence_holds(self, evidence, promise_text, entries):
        """True if `evidence` (the model's quote for a kept or broken
        promise) comes from these messages and bears on the promise: most of
        its key words appear in them, and at least one is a word of the
        promise itself ("notes", "Friday"), not a name or "promised"."""
        names = {word.casefold() for name in self.people + self.supporting for word in name.split()}
        quoted = {word[:5] for word in key_words(evidence) if word not in names}
        if not quoted:
            return False
        said = {
            word[:5] for entry in entries for segment in entry["segments"]
            for word in key_words(segment["text"])
        }
        if len(quoted & said) * 2 < len(quoted):
            return False
        topic = {word[:5] for word in key_words(promise_text) if word not in names and word not in PROMISE_WORDS}
        return bool(quoted & topic)

    def _extract_system_prompt(self, present, key):
        where = key["place"] or "unknown"
        if key["offscreen"]:
            where += f" (off-screen: {self.user_name} is not there)"
        supporting = f"\nSIDE CHARACTERS: {', '.join(self.supporting)}" if self.supporting else ""
        return f"""You keep a story's memory: short notes the characters will remember later. You do not write story.

PEOPLE: {", ".join(self.people)} ({self.user_name} is played by the user){supporting}
PRESENT IN THIS SCENE: {", ".join(present) or "unknown"}
PLACE: {where}

RULES:
- Write down only what will matter later: decisions, plans, promises, injuries, reveals, conflicts, favours, things said that someone may hold them to, and facts learned about people. Skip small talk, greetings, moods and feelings (feelings are tracked elsewhere). Most scenes leave 1 to 3 notes; a quiet one leaves none.
- "text": one sentence, past tense, third person, names instead of pronouns, at most 30 words. Say who did what to whom.
- "kind": "event" (something happened), "conversation" (something someone said that may matter later: a claim, an opinion, a position, a boast, a warning or a refusal; start with who said it: "Malik told Bonnie he would never play for Coach Reyes again"), "fact" (something is now true about a person, a place or the world), "promise" (someone said, in their own words, that they themselves will do something later; what one person says another will do is not a promise), or "secret" (something kept from others).
- For a "fact" also give "subject": who or what it is about (a name, a place or a thing), and "about": what about them, in one to three words ("position", "home", "girlfriend", "knee"). A fact that changes an earlier one uses the same subject and "about".
- "importance": 1 trivial, 2 minor, 3 notable, 4 major, 5 changes the story.
- "participants": the people involved.
- "known_by": only if not everyone present knows it: everyone who does, always including the person it is about. A whisper between two people: both of them. Something only thought, felt or hidden in narration: only that person.
- "promises": for each OPEN PROMISE the new messages clearly show was kept or broken, its id, "kept" or "broken", and "evidence": the words from the new messages that show it. Not mentioning a promise does not break it. No evidence, no entry.
- "shared": for each THING NOT EVERYONE KNOWS that someone was clearly told in the new messages, its id and who was told.
- Report only from the NEW MESSAGES. Never invent anything.

Return JSON only:
{{"memories": [{{"kind": "promise", "text": "Maddie promised Eric she would cover his shift on Saturday.", "participants": ["Maddie", "Eric"], "importance": 3}}, {{"kind": "fact", "text": "Maddie moved from left wing to centre midfield.", "subject": "Maddie", "about": "position", "participants": ["Maddie"], "importance": 3}}], "promises": [{{"id": "P1", "status": "kept", "evidence": "Maddie: Saturday's covered, go."}}], "shared": [{{"id": "K1", "with": ["Bonnie"]}}]}}
If nothing worth remembering happened: {{"memories": [], "promises": [], "shared": []}}"""

    # ----- consolidation -------------------------------------------------------------

    def consolidate(self, message_id, ask, force=False):
        """Merge old unimportant memories into one chapter summary, if due.
        Returns {"text", "merged"} or None. The summary hangs off
        `message_id`, so undoing it brings the originals back."""
        active = self.active()
        events = [memory for memory in active
                  if memory.get("layer", "episodic") == "episodic" and memory["kind"] != "summary"]
        # What someone still feels strongly about stays a memory of its own.
        linked = {memory["source_id"] for memory in active if memory.get("layer") == "emotional"
                  and memory.get("status") == "open" and memory.get("source_id")}
        last_summary_day = max((m["story_day"] for m in active if m["kind"] == "summary"), default=None)
        oldest_day = min((m["story_day"] for m in events), default=self.day)
        week_passed = self.day - (last_summary_day if last_summary_day is not None else oldest_day) >= WEEK
        if not (force or len(events) > CONSOLIDATE_AT or week_passed):
            return None
        mergeable = [
            memory for memory in events[:max(0, len(events) - KEEP_RECENT)]
            if memory["kind"] in ("event", "conversation") and memory["importance"] <= MERGE_MAX_IMPORTANCE
            and memory["id"] not in linked
        ]
        groups = {}
        for memory in mergeable:
            groups.setdefault(frozenset(memory["knowers"]), []).append(memory)
        group = max(groups.values(), key=len, default=[])
        if len(group) < MIN_GROUP:
            return None
        system_prompt = (
            "You merge a story's old memory notes into one short chapter summary. You do not write story.\n"
            "Write 2 to 4 sentences, past tense, third person, names instead of pronouns, at most 80 words. "
            "Keep who did what to whom and anything that could matter later; drop small details. "
            "Use only what the notes say.\n"
            'Return JSON only: {"summary": "..."}'
        )
        try:
            data = json.loads(ask(system_prompt, "NOTES:\n" + "\n".join(render(m) for m in group)))
        except (json.JSONDecodeError, TypeError):
            return None
        text = " ".join(str(data.get("summary", "") if isinstance(data, dict) else "").split())
        if len(text.split()) < 6:
            return None
        first_day, last_day = group[0]["story_day"] + 1, group[-1]["story_day"] + 1
        days = f"Day {first_day}" if first_day == last_day else f"Days {first_day}-{last_day}"
        participants = list(dict.fromkeys(name for m in group for name in m["participants"]))
        summary_id = self.store.add_memory(
            self.thread_id, "summary", f"{days}: {text}", message_id, sorted(group[0]["knowers"]),
            participants=participants, story_day=group[-1]["story_day"], importance=3,
            first_message_id=group[0]["first_message_id"],
        )
        self.store.replace_memories([m["id"] for m in group], summary_id)
        return {"text": f"{days}: {text}", "merged": len(group)}

    # ----- reading memories --------------------------------------------------------------

    def _score(self, memory, others, location, topic, same_place):
        recency = max(0, 3 - (self.day - memory["story_day"]))
        overlap = min(3, len(others & set(memory["participants"])))
        if location and memory["location"] and same_place(location, memory["location"]):
            overlap += 1
        overlap += min(2, len(topic & key_words(memory["text"])))
        return 2 * memory["importance"] + recency + overlap

    @staticmethod
    def _topic(recent):
        return key_words(" ".join(
            segment["text"] for entry in recent[-RECENT_TEXT_MESSAGES:] for segment in entry["segments"]
        ))

    def recall(self, knowers, present, location, recent, same_place, exclude_secrets=False, rows=None):
        """What happened (the episodic layer) that matters now, among the
        memories any of `knowers` know: (summaries, memories, open promises
        involving them). A memory one of their own feelings points at counts
        SIGNIFICANT more."""
        knowers = set(knowers)
        rows = self.active() if rows is None else rows
        known = [
            memory for memory in rows
            if memory.get("layer", "episodic") == "episodic" and knowers & set(memory["knowers"])
            and not (exclude_secrets and memory["kind"] == "secret")
        ]
        summaries = [m for m in known if m["kind"] == "summary"][-SUMMARY_SLOTS:]
        involved = knowers if len(knowers) == 1 else set(present)
        promises = [
            m for m in known
            if m["kind"] == "promise" and m["status"] == "open" and involved & set(m["participants"])
        ][-PROMISE_SLOTS:]
        others = set(present) - knowers
        topic = self._topic(recent)
        felt = {memory["source_id"] for memory in rows if memory.get("layer") == "emotional"
                and memory.get("source_id") and knowers & set(memory["knowers"])}
        pool = [m for m in known if m["kind"] != "summary" and m not in promises]
        best = sorted(pool, key=lambda m: (self._score(m, others, location, topic, same_place)
                                           + (SIGNIFICANT if m["id"] in felt else 0), m["id"]),
                      reverse=True)[:SLOTS]
        return summaries, sorted(best, key=lambda m: m["id"]), promises

    def facts(self, knowers, present, location, recent, same_place, rows=None, limit=None):
        """What they know (the semantic layer) that matters now: each
        person's newest fact about each subject and attribute (someone who
        never heard the news keeps the old fact), facts about the people
        here and this place first, then on-topic and important ones."""
        knowers = set(knowers)
        rows = self.active() if rows is None else rows
        live, loose = {}, []
        for memory in rows:
            if memory.get("layer") != "semantic" or not knowers & set(memory["knowers"]):
                continue
            if memory.get("subject") and memory.get("attribute"):
                live[(memory["subject"].casefold(), memory["attribute"])] = memory   # newest wins
            else:
                loose.append(memory)
        here = {name.casefold() for name in present}
        topic = self._topic(recent)

        def score(memory):
            subject = (memory.get("subject") or "").casefold()
            value = 2 * memory["importance"] + min(2, len(topic & key_words(memory["text"])))
            if subject and subject in here:
                value += 3
            if location and memory.get("location") and same_place(location, memory["location"]):
                value += 1
            if location and subject and subject in location.casefold():
                value += 2
            return value + max(0, 2 - (self.day - memory["story_day"]))

        limit = FACT_SLOTS if limit is None else limit
        best = sorted(list(live.values()) + loose, key=lambda m: (score(m), m["id"]), reverse=True)[:limit]
        return sorted(best, key=lambda m: m["id"])

    def strength(self, row, day=None):
        """A feeling's strength now, after fading (feelings.py)."""
        return feeling_rules.strength(row, self.day if day is None else day)

    def open_feelings(self, owners=None, rows=None):
        """Open feeling rows (the emotional layer), oldest first, of `owners`
        (names) or everyone."""
        rows = self.active() if rows is None else rows
        wanted = None if owners is None else set(owners)
        return [memory for memory in rows if memory.get("layer") == "emotional" and memory.get("status") == "open"
                and (wanted is None or wanted & set(memory["knowers"]))]

    def feelings(self, owner, present=(), rows=None, limit=None, least=None):
        """What still matters to `owner` (the emotional layer): their open
        feelings at strength `least` or more after fading, about the people
        here first, then the strongest. [(row, strength now)]."""
        here = set(present)
        least = feeling_rules.SHOWN if least is None else least
        found = [(row, self.strength(row)) for row in self.open_feelings([owner], rows)]
        found = [(row, now) for row, now in found if now >= least]
        found.sort(key=lambda pair: (pair[0]["subject"] not in here, -pair[1], -pair[0]["id"]))
        return found[:FEELING_SLOTS if limit is None else limit]

    def block(self, speaker, present, location, recent, same_place):
        """Prompt block of what `speaker` remembers: what happened, what they
        know and what still matters to them."""
        rows = self.active()
        summaries, memories, promises = self.recall({speaker}, present, location, recent, same_place, rows=rows)
        return self._format(
            f"WHAT {speaker.upper()} REMEMBERS (things {speaker} saw or was told; let them shape "
            "what is said and done when they matter, never recite them)",
            summaries, memories, promises, viewer=speaker,
            facts=self.facts({speaker}, present, location, recent, same_place, rows=rows),
            feelings=self.feelings(speaker, present, rows=rows),
        )

    def narrator_block(self, present, location, recent, same_place, offscreen=False):
        """The narrator's view, minus secrets and feelings: what the user
        character knows, or off-screen, what the people there know. The
        narrator tells the user's story, so it never gets what only one
        character knows or feels."""
        knowers = set(present) if offscreen else {self.user_name}
        rows = self.active()
        summaries, memories, promises = self.recall(
            knowers, present, location, recent, same_place, exclude_secrets=True, rows=rows,
        )
        return self._format(
            "STORY MEMORY (earlier events the people here know about; use them for continuity, "
            "never recite them)",
            summaries, memories, promises, viewer=None,
            facts=self.facts(knowers, present, location, recent, same_place, rows=rows),
        )

    def _format(self, title, summaries, memories, promises, viewer, facts=(), feelings=()):
        if not (summaries or memories or promises or facts or feelings):
            return ""
        parts = [title + ":"]
        if summaries:
            parts.append("Earlier chapters:\n" + "\n".join(f"- {render(m)}" for m in summaries))
        if memories:
            lines = []
            for memory in memories:
                line = f"- {render(memory)}"
                if memory["kind"] == "secret" and viewer:
                    others = [name for name in memory["knowers"] if name != viewer]
                    line += f" (secret: {'only ' + viewer + ' knows' if not others else 'known only to ' + ', '.join([viewer] + others)})"
                lines.append(line)
            parts.append("\n".join(lines))
        if promises:
            parts.append("Open promises:\n" + "\n".join(f"- {render(m)}" for m in promises))
        if facts:
            who = f"What {viewer} knows" if viewer else "What is known"
            parts.append(f"{who}:\n" + "\n".join(f"- {m['text']}" for m in facts))
        if feelings:
            parts.append(f"What still matters to {viewer} (feelings to act from, never to name):\n" + "\n".join(
                f"- {feeling_rules.line(row, now)} (since day {row['story_day'] + 1})" for row, now in feelings))
        return "\n".join(parts)

    def describe(self, name=None):
        """Readable list for /memories, by layer: everything, or what `name`
        knows (and feels)."""
        memories = self.active()
        if name:
            memories = [m for m in memories if name in m["knowers"]]
        if not memories:
            return "No memories yet." if not name else f"{name} doesn't remember anything yet."
        sections = []
        for layer, heading in (("episodic", "What happened"), ("semantic", "What people know"),
                               ("emotional", "Feelings")):
            rows = [m for m in memories if m.get("layer", "episodic") == layer]
            if not rows:
                continue
            lines = [f"{heading}:"]
            for memory in rows:
                if layer == "emotional":
                    owner = memory["knowers"][0] if memory["knowers"] else "?"
                    now = self.strength(memory)
                    state = memory["status"] if memory["status"] != "open" else (
                        f"open, strength {memory['importance']}" + (f" (now {now})" if now != memory["importance"] else ""))
                    lines.append(f"[{owner}: {memory['attribute']} {memory['subject']}, {state}] "
                                 f"Day {memory['story_day'] + 1}: {memory['text']}")
                    continue
                label = memory["kind"] if memory["kind"] != "promise" else f"promise, {memory['status']}"
                if memory["kind"] == "fact" and memory.get("subject") and memory.get("attribute"):
                    label = f"fact: {memory['subject']} / {memory['attribute']}"
                lines.append(f"[{label}, importance {memory['importance']}] {render(memory)}")
                if not name:
                    lines.append(f"     known by: {', '.join(memory['knowers']) or 'nobody'}")
            sections.append("\n".join(lines))
        return "\n\n".join(sections)

    # ----- feelings (the emotional layer, feelings.py) -------------------------------------

    def add_feeling(self, owner, about, feeling, text, strength, last_message_id, *, day=None, place=None,
                    first_message_id=None, source_id=None, scene_ids=None):
        """Write one feeling `owner` has about `about` ("hurt by", "grateful
        to", or a changed view), with why (`text`) and how strong (1 to 5).
        Returns what was written, or None. Python checks it:
        - only an AI character has feelings, about someone else in the story;
        - a feeling whose words give away a private fact the owner isn't in
          on is dropped (the secret guard would take them for an insider);
        - the same feeling again: on the same occasion (day and place) it is
          dropped; on another it replaces the old row a step stronger; a
          changed view replaces the older view of the same kind.
        `scene_ids` (message ids) link it to the episodic memory of that
        scene it is about, unless `source_id` is given."""
        feeling = feeling_rules.phrase(feeling)
        text = _clean_text(text)
        about = self._person(about) or None
        if not feeling or not text or owner not in self.cast or about is None or about == owner:
            return None
        rows = self.active()
        for fact in self.private:
            if mentions(text, fact["keys"]) and owner not in fact["known_by"] \
                    and not aware(owner, fact, self.private, rows):
                return None
        day = self.day if day is None else day
        strength = max(1, min(5, int(strength)))
        family = feeling_rules.family(feeling)
        old = next((row for row in reversed(self.open_feelings([owner], rows))
                    if row["subject"] == about and feeling_rules.family(row["attribute"]) == family), None)
        times = 1
        if old is not None and old["attribute"] == feeling:
            if old["story_day"] == day and (old.get("location") or "") == (place or ""):
                return None         # the same occasion: already felt
            strength = min(5, max(self.strength(old, day), strength) + 1)
            times = (old.get("times") or 1) + 1
        # A view the other way ("has stopped trusting" after "has come to
        # trust") replaces the old one at its own strength.
        if source_id is None and scene_ids:
            source_id = self._link(owner, text, rows, scene_ids)
        memory_id = self.store.add_memory(
            self.thread_id, "feeling", text, last_message_id, [owner], participants=[owner, about],
            subject=about, attribute=feeling, location=place, story_day=day, importance=strength,
            status="open", times=times, source_id=source_id, first_message_id=first_message_id,
        )
        if old is not None:
            self.store.replace_memories([old["id"]], memory_id)
        return {"id": memory_id, "owner": owner, "about": about, "feeling": feeling, "text": text,
                "strength": strength, "times": times, "replaced": old["id"] if old else None}

    def _link(self, owner, text, rows, scene_ids):
        """The episodic memory of a scene (its messages `scene_ids`) that a
        feeling is about: the one the owner knows that shares the most key
        words with it, or None."""
        names = {part.casefold() for name in self.people + self.supporting for part in name.split()}
        words = {word[:5] for word in key_words(text) if word not in names}
        best, found = 0, None
        for memory in rows:
            if memory.get("layer", "episodic") != "episodic" or memory["kind"] == "summary" \
                    or owner not in memory["knowers"] or memory["last_message_id"] not in scene_ids:
                continue
            shared = len(words & {word[:5] for word in key_words(memory["text"]) if word not in names})
            if shared > best:
                best, found = shared, memory["id"]
        return found

    def settle_feeling(self, row, how, last_message_id, day=None, place=None):
        """Mark an open feeling settled (`how`: "Maddie apologized"): a new,
        resolved row replaces it, so undoing the message that settled it
        brings it back open."""
        day = self.day if day is None else day
        how = _clean_text(how).rstrip(".")
        end = "" if how.endswith(('"', "!", "?")) else "."
        memory_id = self.store.add_memory(
            self.thread_id, "feeling", f"{row['text'].rstrip('.')}. Settled on day {day + 1}: {how}{end}",
            last_message_id, list(row["knowers"]), participants=row["participants"], subject=row["subject"],
            attribute=row["attribute"], location=place, story_day=day, importance=row["importance"],
            status="resolved", times=row.get("times") or 1, source_id=row.get("source_id"),
            first_message_id=row.get("first_message_id"),
        )
        self.store.replace_memories([row["id"]], memory_id)
        return {"id": memory_id, "owner": row["knowers"][0] if row["knowers"] else None,
                "about": row["subject"], "feeling": row["attribute"], "how": how}

    def settle_matching(self, owner, about, test, how, last_message_id, day=None, place=None):
        """Settle `owner`'s open feelings about `about` whose phrase passes
        `test` (feelings.from_event's settles). Returns what was settled."""
        settled = []
        for row in self.open_feelings([owner]):
            if row["subject"] == about and test(row["attribute"]):
                settled.append(self.settle_feeling(row, how, last_message_id, day, place))
        return settled


def _named(name, text):
    """True if `name` appears in `text` as a whole word."""
    return bool(re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text))


def _first_named(text, names):
    """The name in `names` that appears first in `text`, or None."""
    found = [(match.start(), name) for name in names
             if (match := re.search(rf"\b{re.escape(name)}\b", text))]
    return min(found)[1] if found else None


def _items(value):
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _list(value):
    if isinstance(value, list):
        return value
    if isinstance(value, str) and value.strip():
        return [part for part in re.split(r"\s*,\s*|\s+and\s+", value) if part]
    return []
