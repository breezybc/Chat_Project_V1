"""Memory (Phase 4.3): what each character remembers, and who knows it.

The recent transcript is only the last few thousand tokens. Everything older
reaches a character through memories: one-sentence notes ("Day 3: Maddie
covered for Bonnie's late arrival in front of Coach Reyes"), each with the
people who know it.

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

Consolidation. Past CONSOLIDATE_AT active memories, or when a story week has
passed since the last summary, one call merges the oldest unimportant ones
(importance 1-3, the same people knowing them all) into a chapter summary.
Promises, secrets and importance 4-5 are never merged.
"""

import json
import re

import perception
from presence import perceivers, same_place as building_same_place
from secret_guard import guarded, mentions
from text_utils import clamp_int, key_words, render_messages

EVERY_MESSAGES = 12          # write memories at least this often within a scene
MAX_SPAN = 30                # most messages one extraction reads
CONTEXT_MESSAGES = 3         # earlier messages shown for context only
MAX_NEW = 5                  # most memories one scene adds
KINDS = ("event", "fact", "promise", "secret")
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

SLOTS = 7                    # remembered events per speaker prompt
PROMISE_SLOTS = 4
SUMMARY_SLOTS = 2
RECENT_TEXT_MESSAGES = 3     # messages whose words count as "on topic"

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
    return f"Day {memory['story_day'] + 1}: {memory['text']}"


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

    def active(self):
        return self.store.load_memories(self.thread_id)

    # ----- scenes ----------------------------------------------------------------

    def _scene_key(self, entry):
        place = entry["focus_location"]
        if place is None:
            place = (entry["scene_state"].get("characters", {}).get(self.user_name) or {}).get("location")
        day = (entry.get("memory_state") or {}).get("day", 0)
        return {"offscreen": entry["focus_location"] is not None, "place": place, "day": day}

    @staticmethod
    def _same_scene(a, b, same_place):
        if a["offscreen"] != b["offscreen"] or a["day"] != b["day"]:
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
        report = {"added": [], "resolved": [], "shared": [], "summary": None}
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
             if memory["kind"] != "summary" and speakers & set(memory["knowers"])
             and here - set(memory["knowers"])),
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
        for item in self._validate(data.get("memories"), present, active, entries, same_place):
            memory_id = self.store.add_memory(
                self.thread_id, item["kind"], item["text"], last_id, item["knowers"],
                participants=item["participants"], importance=item["importance"],
                status="open" if item["kind"] == "promise" else None, **common,
            )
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
                "text": original["text"], "status": status,
                "promiser": _first_named(original["text"], self.people),
                "participants": original["participants"],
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

    def _validate(self, raw, present, active, entries=(), same_place=building_same_place):
        """Clean the model's memories: known kinds and names, no repeats, and
        no promise the person didn't make out loud in `entries`. Knowers
        come from who perceived the messages each note is about
        (_note_knowers); the model's known_by can only narrow them."""
        everyone = {name.casefold(): name for name in self.people + self.supporting}
        here = {name.casefold(): name for name in present}
        seen = [key_words(memory["text"]) for memory in active[-40:]]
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
            memories.append({
                "kind": kind,
                "text": text,
                "participants": participants,
                "importance": clamp_int(item.get("importance"), 1, 5, 2),
                "knowers": self._private_knowers(text, knowers, present, entries),
            })
            seen.append(words)
            if len(memories) == MAX_NEW:
                break
        return memories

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
- Write down only what will matter later: decisions, plans, promises, injuries, reveals, conflicts, favours, and facts learned about people. Skip small talk, greetings and moods. Most scenes leave 1 to 3 notes; a quiet one leaves none.
- "text": one sentence, past tense, third person, names instead of pronouns, at most 30 words. Say who did what to whom.
- "kind": "event" (something happened), "fact" (something is now true about a person or the world), "promise" (someone said, in their own words, that they themselves will do something later; what one person says another will do is not a promise), or "secret" (something kept from others).
- "importance": 1 trivial, 2 minor, 3 notable, 4 major, 5 changes the story.
- "participants": the people involved.
- "known_by": only if not everyone present knows it: everyone who does, always including the person it is about. A whisper between two people: both of them. Something only thought, felt or hidden in narration: only that person.
- "promises": for each OPEN PROMISE the new messages clearly show was kept or broken, its id, "kept" or "broken", and "evidence": the words from the new messages that show it. Not mentioning a promise does not break it. No evidence, no entry.
- "shared": for each THING NOT EVERYONE KNOWS that someone was clearly told in the new messages, its id and who was told.
- Report only from the NEW MESSAGES. Never invent anything.

Return JSON only:
{{"memories": [{{"kind": "promise", "text": "Maddie promised Eric she would cover his shift on Saturday.", "participants": ["Maddie", "Eric"], "importance": 3}}], "promises": [{{"id": "P1", "status": "kept", "evidence": "Maddie: Saturday's covered, go."}}], "shared": [{{"id": "K1", "with": ["Bonnie"]}}]}}
If nothing worth remembering happened: {{"memories": [], "promises": [], "shared": []}}"""

    # ----- consolidation -------------------------------------------------------------

    def consolidate(self, message_id, ask, force=False):
        """Merge old unimportant memories into one chapter summary, if due.
        Returns {"text", "merged"} or None. The summary hangs off
        `message_id`, so undoing it brings the originals back."""
        active = self.active()
        events = [memory for memory in active if memory["kind"] != "summary"]
        last_summary_day = max((m["story_day"] for m in active if m["kind"] == "summary"), default=None)
        oldest_day = min((m["story_day"] for m in events), default=self.day)
        week_passed = self.day - (last_summary_day if last_summary_day is not None else oldest_day) >= WEEK
        if not (force or len(events) > CONSOLIDATE_AT or week_passed):
            return None
        mergeable = [
            memory for memory in events[:max(0, len(events) - KEEP_RECENT)]
            if memory["kind"] in ("event", "fact") and memory["importance"] <= MERGE_MAX_IMPORTANCE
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

    def recall(self, knowers, present, location, recent, same_place, exclude_secrets=False):
        """What matters now among the memories any of `knowers` know:
        (summaries, memories, open promises involving them)."""
        knowers = set(knowers)
        known = [
            memory for memory in self.active()
            if knowers & set(memory["knowers"])
            and not (exclude_secrets and memory["kind"] == "secret")
        ]
        summaries = [m for m in known if m["kind"] == "summary"][-SUMMARY_SLOTS:]
        involved = knowers if len(knowers) == 1 else set(present)
        promises = [
            m for m in known
            if m["kind"] == "promise" and m["status"] == "open" and involved & set(m["participants"])
        ][-PROMISE_SLOTS:]
        others = set(present) - knowers
        topic = key_words(" ".join(
            segment["text"] for entry in recent[-RECENT_TEXT_MESSAGES:] for segment in entry["segments"]
        ))
        pool = [m for m in known if m["kind"] != "summary" and m not in promises]
        best = sorted(pool, key=lambda m: (self._score(m, others, location, topic, same_place), m["id"]),
                      reverse=True)[:SLOTS]
        return summaries, sorted(best, key=lambda m: m["id"]), promises

    def block(self, speaker, present, location, recent, same_place):
        """Prompt block of what `speaker` remembers."""
        summaries, memories, promises = self.recall({speaker}, present, location, recent, same_place)
        return self._format(
            f"WHAT {speaker.upper()} REMEMBERS (things {speaker} saw or was told; let them shape "
            "what is said and done when they matter, never recite them)",
            summaries, memories, promises, viewer=speaker,
        )

    def narrator_block(self, present, location, recent, same_place, offscreen=False):
        """The narrator's view, minus secrets: what the user character knows,
        or off-screen, what the people there know. The narrator tells the
        user's story, so it never gets what only one character knows."""
        knowers = set(present) if offscreen else {self.user_name}
        summaries, memories, promises = self.recall(
            knowers, present, location, recent, same_place, exclude_secrets=True
        )
        return self._format(
            "STORY MEMORY (earlier events the people here know about; use them for continuity, "
            "never recite them)",
            summaries, memories, promises, viewer=None,
        )

    def _format(self, title, summaries, memories, promises, viewer):
        if not (summaries or memories or promises):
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
        return "\n".join(parts)

    def describe(self, name=None):
        """Readable list for /memories: everything, or what `name` knows."""
        memories = self.active()
        if name:
            memories = [m for m in memories if name in m["knowers"]]
        if not memories:
            return "No memories yet." if not name else f"{name} doesn't remember anything yet."
        lines = []
        for memory in memories:
            label = memory["kind"] if memory["kind"] != "promise" else f"promise, {memory['status']}"
            lines.append(f"[{label}, importance {memory['importance']}] {render(memory)}")
            if not name:
                lines.append(f"     known by: {', '.join(memory['knowers']) or 'nobody'}")
        return "\n".join(lines)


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
