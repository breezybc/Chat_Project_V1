"""Speaker selection: the model reads the moment, Python picks who speaks.

A routing call doesn't ask the model to name the next speaker. It asks it to
READ the latest moment and say:
- what kind of event it is ("event": a question, a remark, an action...),
- who the latest message speaks to, in the message's own words ("addressed":
  "Bonnie", "you two", "Coach", "one of the defenders"),
- who the moment concerns, most reason first ("concerned"),
- how much it needs ("intensity") and what kind of moment it is ("focus"),
- how the user's message reached people ("delivery": normal, whisper, call,
  text or phone) and who it was for ("to"). perception.py reads the words
  first; this is its fallback, checked by Python (Eric's guide, Dec 7).

Python then decides who those words mean, whether they can speak here, and
who goes next (see TurnRouter.decide_next_speaker). One reading serves the
whole batch; with thinking on, the moment is read again before each later
pick, so those picks follow what was just said.
"""

import json
import re

from llm_client import generate_router_response
from story_pack import FOCUS_LEVELS, INTENSITY_LEVELS, NARRATOR_NAME


END_INTERACTION = "END"
DEFAULT_INTENSITY = "low"
DEFAULT_FOCUS = "mixed"
EVENT_TYPES = ("question", "request", "remark", "news", "action", "transition", "none")

_FIELD = re.compile(r'"(\w+)"\s*:\s*("(?:[^"\\]|\\.)*"|true|false|null|-?\d+)')
_LIST_FIELD = re.compile(r'"(\w+)"\s*:\s*(\[[^\[\]]*\])')

# Speaking to everyone here at once.
_GROUP = re.compile(
    r"\b(?:you\s+two|you\s+both|both\s+of\s+you|you\s+three|all\s+of\s+you|you\s+guys|"
    r"you\s+all|y'all|everyone|everybody|guys|team|ladies)\b",
    re.IGNORECASE,
)
_GROUP_SIZE = re.compile(r"\b(two|both|three)\b", re.IGNORECASE)


def parse_reading(raw):
    """The model's reading as a dict ({} when nothing is usable). A reply cut
    off by its token limit still gives the fields that were complete
    (ROADMAP error 15)."""
    try:
        reading = json.loads(raw)
        return reading if isinstance(reading, dict) else {}
    except (json.JSONDecodeError, TypeError):
        pass
    reading = {}
    for pattern in (_FIELD, _LIST_FIELD):
        for key, value in pattern.findall(raw or ""):
            try:
                reading[key] = json.loads(value)
            except json.JSONDecodeError:
                continue
    return reading


def _spoken(message):
    """The words of a message said out loud: everything outside *narration*."""
    return re.sub(r"\*[^*]*\*?", " ", message or "")


def _has_speech(message):
    """Whether a user message says something out loud."""
    return bool(re.search(r"[^\W\d_]", _spoken(message)))


def _normalise_intensity(value):
    value = str(value or "").strip().lower()
    return value if value in INTENSITY_LEVELS else DEFAULT_INTENSITY


def _normalise_focus(value):
    value = str(value or "").strip().lower()
    return value if value in FOCUS_LEVELS else DEFAULT_FOCUS


def _as_list(value):
    if isinstance(value, str):
        return [value] if value.strip() and value.strip().lower() not in ("null", "none") else []
    if isinstance(value, list):
        return [str(item) for item in value if isinstance(item, (str, int)) and str(item).strip()]
    return []


def _labels(person):
    return [person["name"], *person.get("aliases", [])]


def _match_voice(value, voices):
    """The name of the supporting cast entry `value` refers to, or None."""
    label = str(value or "").strip().casefold()
    if not label or label in ("null", "none"):
        return None
    for person in voices:
        if label in (name.casefold() for name in _labels(person)):
            return person["name"]
    return None


def _named(text, label):
    return bool(re.search(rf"\b{re.escape(label)}\b", text or "", re.IGNORECASE))


_CONTACT = r"(?:text|call|phone|ring|message|dial|shout|yell|wave|facetime|video[- ]?call|buzz)\w*"


def _reached(message, label):
    """Whether a message reaches someone who isn't in the scene: narration
    that contacts them ("*I text Taylor.*", "*I call out to Taylor*"), or
    speech that calls them by name ("Taylor, you there?", "What do you
    think, Taylor?"). Talking about them ("Do you think Taylor would
    agree?") doesn't."""
    name = re.escape(label)
    for narration in re.findall(r"\*([^*]+)\*?", message or ""):
        if re.search(rf"\b{_CONTACT}\b[^.!?]*\b{name}\b", narration, re.IGNORECASE):
            return True
    spoken = _spoken(message)
    # The name opening a sentence ("Armband swap. Bonnie, your half."), or
    # closing one after a comma ("What do you think, Taylor?").
    if re.search(rf"(?:^|[.!?]\s+|\n)\s*[\"“']?(?:(?:hey|okay|ok|so)\b[,\s]*)?{name}\b\s*[,:!?]",
                 spoken.strip(), re.IGNORECASE):
        return True
    return bool(re.search(rf",\s*{name}\s*[?!.]", spoken, re.IGNORECASE))


def _called_voice(message, voices):
    """The supporting character a user message opens a line by speaking to
    ("Priya, is it always like this?", "Coach, do you want…"), or None."""
    return _called(message, [(name, person["name"]) for person in voices for name in _labels(person)])


def _called(message, names):
    """Who a message opens a line by speaking to. `names` are (name as
    written, who it means) pairs."""
    names = sorted(names, key=lambda pair: len(pair[0]), reverse=True)
    for line in (message or "").splitlines():
        line = line.strip().lstrip("\"“'")
        for name, person in names:
            if re.match(rf"(?:(?:hey|okay|ok|so)\b[,\s]*)?{re.escape(name)}\s*[,:!?]", line, re.IGNORECASE):
                return person
    return None


def _asked(text, names):
    """Who a reply asks something by name: a question that names them, or a
    line opened with their name. `names` are (name as written, who) pairs."""
    opened = _called(text, names)
    if opened:
        return opened
    for sentence in re.findall(r"[^.!?]*\?", text or ""):
        for name, person in sorted(names, key=lambda pair: len(pair[0]), reverse=True):
            if _named(sentence, name):
                return person
    return None


def _match_role(value, roles):
    """The walk-on role label `value` refers to, or None."""
    label = str(value or "").strip().casefold()
    if not label or label in ("null", "none"):
        return None
    for role in roles:
        if role["role"].casefold() == label:
            return role["role"]
    for role in roles:
        if label in role["role"].casefold() or role["role"].casefold() in label:
            return role["role"]
    # Someone who fits no role ("Bonnie's friend"): a one-off the narrator
    # speaks for (walk_ons.one_off_role; Eric, Dec 9).
    return " ".join(str(value).split())[:40]


class TurnRouter:
    def __init__(self, characters):
        """`characters` are the AI characters' profiles (card dicts)."""
        self.character_names = [profile["name"] for profile in characters]
        self.goals = {profile["name"]: list(profile.get("goals") or []) for profile in characters}
        # What each character is set on right now (character_state.py); set
        # by the conversation. Shown first among their goals, and when the
        # story goes quiet a character with one is picked first (initiative).
        self.aims = {}
        # Each character's reasons to act, strongest first (conversation.py:
        # their aim, open promises and important memories, then card goals).
        # Shown in place of the goals when set.
        self.reasons = {}
        self.reading = {}      # the latest reading of the moment
        self._group = []       # people the user spoke to together this batch

    def _goals_section(self, names):
        lines = []
        for name in names:
            if self.reasons.get(name):
                parts = list(self.reasons[name])
            else:
                parts = [f"now set on: {self.aims[name]}"] if self.aims.get(name) else []
                parts += list(self.goals.get(name) or [])
            if parts:
                lines.append(f"- {name}: {'; '.join(parts)}")
        if not lines:
            return ""
        title = ("REASONS TO ACT (each character's own aims, promises, memories and goals, strongest first)"
                 if any(self.reasons.get(name) for name in names) else "CHARACTER GOALS")
        return f"{title}:\n" + "\n".join(lines)

    def _away_section(self, away):
        lines = [f"- {name} (at {info['place']}): {'; '.join(info['reasons'])}"
                 for name, info in away.items()]
        return ("AWAY FROM THIS SCENE (they can't speak here, but one of them may act where they are, "
                "through \"initiative\"):\n" + "\n".join(lines)) if lines else ""

    def _cast_name(self, label, names):
        """The character in `names` that `label` means (full or first name)."""
        label = str(label or "").strip().casefold()
        if not label:
            return None
        for name in names:
            if label == name.casefold() or label == name.split()[0].casefold():
                return name
        return None

    def decide_next_speaker(
        self,
        transcript,
        user_character_name,
        used_this_batch,
        eligible_names,
        addressable_names=None,
        latest_user_message="",
        scene_state="",
        responded_to_latest=None,
        narrator_available=False,
        user_present=True,
        quiet_messages=0,
        stalled=False,
        decision_note="",
        voices=None,
        walk_on_roles=None,
        walk_on_hint=None,
        carry_on=False,
        recent_speakers=None,
        last_reply="",
        think=False,
        reuse_reading=False,
        away=None,
        relevant=None,
    ):
        """Return the next speaker (a character, the Narrator, or END) plus
        two ratings used to size replies: intensity (low/medium/high) and
        focus (dialogue/action/mixed/intimate; intimacy.py decides what an
        intimate moment may show).

        The model reads the moment (one call for the first pick of a batch;
        before every pick when `think` is on). Python picks, in this order:

        First pick of a batch:
        1. Someone the user opens a line to by name ("Priya, …", "Maddie, …").
        2. Whoever the latest user message speaks to, by the model's reading,
           checked against the message's own words: a main character here, a
           character elsewhere or silent (only if the message names them), a
           supporting character the narrator voices (`voices`), a group ("you
           two": the people here), or a walk-on role (`walk_on_roles`).
        3. The people the moment concerns, in the model's order. "Narrator"
           counts when `narrator_available`.
        4. Initiative (below): on /continue, someone with a reason to act; on
           a user turn, someone whose own reason bears on the scene.
        5. If the user said something nobody has answered, typed /continue
           (`carry_on`), or the story has stalled, someone answers anyway:
           whoever the moment concerns most, then who spoke least lately
           (`recent_speakers`, oldest first).
        6. Otherwise END.

        Later picks: the rest of a group the user spoke to, then anyone the
        last reply (`last_reply`, its spoken words) asks by name, then the
        others the moment concerns, then (a user turn) someone whose own
        reason bears on the scene; otherwise END.

        `eligible_names` are normally in the active scene. `addressable_names`
        may also include characters outside the scene or marked silent; they
        may speak only when the latest user message directly calls on them,
        and only once per user message (`responded_to_latest` lists who has
        already replied to it, including in earlier /continue batches).

        Choosing the Narrator with "voice" returns that person's name; with
        "walk_on", the role and "walk_on_name" (a name the message used).

        `reuse_reading` picks again from the last reading, with no model
        call: conversation.py does this when the reading's "delivery" changed
        who caught the user's words (perception.py).

        Initiative (Eric, Dec 8): on /continue (`carry_on`), when the reading
        finds nobody with something to say about what just happened, its
        "initiative" may name one character with a reason to act (their
        REASONS TO ACT: aim, promises, memories, goals). Someone here speaks
        first, with "initiative" set in the result. Someone in `away`
        ({name: {"place", "reasons"}}, the characters elsewhere who may act
        now) ends this batch with "meanwhile" set: conversation.py runs a
        Meanwhile cut-away at their place. Only then does the old rule pick
        someone anyway.

        Initiative when it's relevant to the scene (Eric, Dec 8): on a user
        turn, `relevant` ({name: reason}) lists the characters here whose
        own reason to act bears on the scene (Python's check:
        conversation._scene_initiative). The reading may name one of them in
        "initiative"; they speak once whoever the user spoke to and whoever
        the moment concerns have, with "initiative" set in the result. At
        most one a batch.
        """
        addressable_names = addressable_names or eligible_names
        used = set(used_this_batch)
        already_responded = set(responded_to_latest or [])
        eligible = [
            name for name in eligible_names
            if name in self.character_names and name not in used
        ]
        # Characters who are NOT normal speakers (out of scene or silent) but
        # may still answer a direct call. Off-screen, nobody can be called.
        addressable_only = [] if not user_present else [
            name for name in addressable_names
            if name in self.character_names
            and name not in eligible_names
            and name not in used
            and name not in already_responded
        ]
        narrator = narrator_available and NARRATOR_NAME not in used
        voices = [] if NARRATOR_NAME in used else list(voices or [])
        roles = [] if NARRATOR_NAME in used else list(walk_on_roles or [])

        away = dict(away or {}) if carry_on and not used_this_batch else {}
        if not eligible and not addressable_only and not voices and not roles and not away:
            return self._result(
                END_INTERACTION, "No characters are currently eligible to participate."
            )

        first = not used_this_batch
        if first:
            self._led = False
        # Initiative on a user turn: the characters here (not yet picked)
        # whose own reason bears on the scene, until one has taken the lead.
        relevant = {} if carry_on or getattr(self, "_led", False) else {
            name: reason for name, reason in (relevant or {}).items() if name in eligible}
        if (first or think) and not (reuse_reading and hasattr(self, "reading")):
            self.reading = self._read(
                transcript, user_character_name, used_this_batch, latest_user_message, last_reply,
                carry_on and first,
                dict(
                    eligible=eligible, addressable_only=addressable_only, narrator=narrator,
                    voices=voices, roles=roles, hint=walk_on_hint if roles else None,
                    user_character_name=user_character_name, scene_state=scene_state,
                    user_present=user_present, quiet_messages=quiet_messages, stalled=stalled,
                    decision_note=decision_note, away=away, initiative=carry_on and first,
                    relevant=relevant,
                ),
            )
        reading = self.reading
        intensity = _normalise_intensity(reading.get("intensity"))
        focus = _normalise_focus(reading.get("focus"))
        concerned = _as_list(reading.get("concerned"))
        note = str(reading.get("reason") or "").strip()

        def result(speaker, reason, **extra):
            return {**self._result(speaker, reason, intensity, focus), **extra}

        if first:
            self._group = []
            if user_present and not already_responded:
                pick = self._first_pick(
                    reading, latest_user_message, eligible, addressable_only, voices, roles,
                    concerned, recent_speakers, result,
                )
                if pick:
                    return pick
            pick = self._concerned_pick(concerned, eligible, narrator, result, note)
            if pick:
                return pick
            if carry_on:
                pick = self._initiative_pick(reading.get("initiative"), eligible, away, result)
                if pick:
                    return pick
            pick = self._scene_pick(reading.get("initiative"), relevant, result)
            if pick:
                return pick
            owed = user_present and not already_responded and _has_speech(latest_user_message)
            if eligible and (owed or carry_on or stalled):
                name = self._rotation(eligible, concerned, recent_speakers, prefer_goals=stalled)
                why = ("nobody has answered the user yet" if owed
                       else "the user asked the characters to carry on" if carry_on
                       else "the story has gone quiet")
                return result(name, f"{name} has the most reason to speak; {why}.")
            return result(END_INTERACTION, note or "Nobody has a reason to speak.")

        # Later picks in the batch.
        rest = [name for name in self._group if name in eligible]
        if rest:
            return result(rest[0], f"{rest[0]} was spoken to along with the others.")
        asked = _asked(last_reply, [(label, name) for name in eligible
                                    for label in dict.fromkeys([name, name.split()[0]])])
        if asked:
            return result(asked, f"The last reply asked {asked} something.")
        if think:
            # With thinking on, a side character asked something by the last
            # reply may answer too.
            voice = _asked(last_reply, [(label, person["name"]) for person in voices for label in _labels(person)])
            if voice:
                return result(NARRATOR_NAME, f"The last reply asked {voice} something.", voice=voice)
            role = _match_role(reading.get("walk_on"), roles)
            if role:
                return result(NARRATOR_NAME, note or "Someone outside the cast was spoken to.",
                              walk_on=role, walk_on_name=reading.get("walk_on_name"))
        pick = self._concerned_pick(concerned, eligible, narrator, result, note)
        if pick:
            return pick
        pick = self._scene_pick(reading.get("initiative"), relevant, result)
        if pick:
            return pick
        return result(END_INTERACTION, "Nobody else needs to answer.")

    def _first_pick(self, reading, message, eligible, addressable_only, voices, roles,
                    concerned, recent_speakers, result):
        """Steps 1 and 2: whoever the user's message speaks to."""
        called = _called_voice(message, voices)
        if called:
            return result(NARRATOR_NAME, f"{called} was spoken to by name.", voice=called)
        called_main = _called(message, [(label, name) for name in eligible + addressable_only
                                        for label in dict.fromkeys([name, name.split()[0]])])
        if called_main:
            return result(called_main, f"{called_main} was spoken to by name.")

        spoken = _spoken(message)
        addressed = _as_list(reading.get("addressed")) + _as_list(reading.get("voice"))
        for label in addressed:
            voice = _match_voice(label, voices)
            person = next((p for p in voices if p["name"] == voice), None)
            # A side character must be named in the message; a walk-on who
            # spoke recently may be meant by their role ("the defender from
            # earlier"), which the walk-on hints point out.
            if person and (person.get("role") or any(_named(message, alias) for alias in _labels(person))):
                return result(NARRATOR_NAME, f"{voice} was spoken to.", voice=voice)
            name = self._cast_name(label, eligible + addressable_only)
            if name and (name in eligible or _reached(message, name) or _reached(message, name.split()[0])):
                # Someone elsewhere or silent answers only when the message
                # itself reaches them (a call by name, a text): the reading
                # alone isn't enough, and neither is a mention.
                return result(name, f"{name} was spoken to.")
            if _GROUP.search(label) and eligible:
                break
        # "you two", "both of you", "everyone": the people here, in order of
        # who the moment concerns most, then who has spoken least lately.
        group_label = next((label for label in addressed if _GROUP.search(label)), None)
        group_match = _GROUP.search(spoken)
        if (group_label or group_match) and len(eligible) > 1:
            size_word = _GROUP_SIZE.search(group_label or group_match.group(0))
            size = {"two": 2, "both": 2, "three": 3}.get(size_word.group(1).lower()) if size_word else None
            ordered = sorted(eligible, key=lambda n: self._rank(n, concerned, recent_speakers))
            # "You two" and "both of you" want both answers; "everyone" or
            # "guys" wants an answer, so one speaks and the rest is the
            # reading's call.
            self._group = ordered[:size] if size else ordered[:1]
            return result(self._group[0], f"{self._group[0]} answers for the group spoken to.")
        role = _match_role(reading.get("walk_on"), roles)
        if role:
            return result(NARRATOR_NAME, str(reading.get("reason") or "") or "Someone outside the cast was spoken to.",
                          walk_on=role, walk_on_name=reading.get("walk_on_name"))
        return None

    def _concerned_pick(self, concerned, eligible, narrator, result, note):
        for label in concerned:
            if label.strip().casefold() == NARRATOR_NAME.casefold():
                if narrator:
                    return result(NARRATOR_NAME, note or "The moment calls for narration.")
                continue
            name = self._cast_name(label, eligible)
            if name:
                return result(name, note or f"The moment concerns {name}.")
        return None

    def _initiative_pick(self, label, eligible, away, result):
        """The reading's "initiative", checked: a character here with reasons
        to act speaks first; one away gets a Meanwhile cut-away. None if the
        name is nobody who may act now."""
        if isinstance(label, list):
            label = label[0] if label else ""
        here = [name for name in eligible if self.reasons.get(name) or self.goals.get(name)]
        name = self._cast_name(label, here)
        if name:
            return result(name, f"Nobody had anything to add; {name} acts on their own reasons.",
                          initiative=True)
        name = self._cast_name(label, list(away))
        if name:
            return result(END_INTERACTION, f"Nobody here had anything to add; {name} acts elsewhere.",
                          meanwhile=name)
        return None

    def _scene_pick(self, label, relevant, result):
        """The reading's "initiative" on a user turn, checked: one of the
        characters here whose own reason bears on the scene (`relevant`).
        None if it names nobody there."""
        if isinstance(label, list):
            label = label[0] if label else ""
        name = self._cast_name(label, list(relevant))
        if not name:
            return None
        self._led = True
        return result(name, f"{name} acts on a reason of their own that bears on this scene.", initiative=True)

    def _rank(self, name, concerned, recent_speakers, prefer_goals=False):
        """Lower ranks go first: concerned by the moment, (when stalled) set
        on an aim, then has goals, then spoke longest ago, then card order."""
        labels = [label.casefold() for label in concerned]
        try:
            concern = labels.index(name.casefold())
        except ValueError:
            concern = len(labels)
        recent = list(recent_speakers or [])
        last = max((i for i, who in enumerate(recent) if who == name), default=-1)
        if not prefer_goals:
            goals = 0
        else:
            has_reasons = bool(self.reasons.get(name) or self.goals.get(name))
            goals = 0 if self.aims.get(name) else 1 if has_reasons else 2
        return (concern, goals, last, self.character_names.index(name))

    def _rotation(self, eligible, concerned, recent_speakers, prefer_goals=False):
        return min(eligible, key=lambda n: self._rank(n, concerned, recent_speakers, prefer_goals))

    def _read(self, transcript, user_character_name, used_this_batch, latest_user_message,
              last_reply, carry_on, context):
        """One model call that reads the moment. {} when the reply is unusable."""
        user_prompt = f"""
LATEST USER MESSAGE:
{latest_user_message}

ALREADY SELECTED IN THIS RESPONSE BATCH:
{json.dumps(used_this_batch, ensure_ascii=False)}

CONVERSATION SO FAR:
{transcript}

Read the latest moment.
"""
        if used_this_batch and last_reply:
            user_prompt += f"\nTHE LAST REPLY SAID: {last_reply}\n"
        if carry_on:
            user_prompt += (
                f"\n{user_character_name} typed /continue: they want the characters to carry on "
                "from what just happened, even if their latest message has already been "
                "answered. Put whoever has something to say about what just happened in "
                "\"concerned\". If nobody does, leave it empty and name in \"initiative\" the one "
                "character whose REASONS TO ACT give them a reason to do something now.\n"
            )
        return parse_reading(generate_router_response(self._system_prompt(**context), user_prompt))

    def _system_prompt(self, eligible, addressable_only, narrator, *, user_character_name,
                       scene_state, user_present, quiet_messages, stalled,
                       decision_note="", voices=(), roles=(), hint=None, away=None, initiative=False,
                       relevant=None):
        sections = [f"""You read scenes for a fictional multi-character storytelling app.
Your ONLY task is to describe the latest moment: what kind of event it is, who
it speaks to, who it concerns, and how much it needs. You do not choose who
speaks, and you do not write dialogue or narration.

AI characters: {', '.join(self.character_names)}
User-controlled character: {user_character_name}

PEOPLE IN THE SCENE: {json.dumps(eligible, ensure_ascii=False)}
NOT HERE OR SILENT (they answer only if the latest user message speaks
directly to them): {json.dumps(addressable_only, ensure_ascii=False)}"""]

        if narrator:
            sections.append(f"""NARRATOR:
- Put "{NARRATOR_NAME}" in "concerned" for a scene transition, time passing, a
  change in the surroundings, or an event in the wider world that no character
  would naturally describe. Never for ordinary conversation.""")

        if voices:
            people = "\n".join(
                f"- {person['name']}"
                + (f" (also {', '.join(person['aliases'])})" if person.get("aliases") else "")
                + (f", the {person['role']} who spoke earlier" if person.get("role") else "")
                + (f": {person['description']}" if person.get("description") else "")
                for person in voices
            )
            sections.append(f"""SUPPORTING CAST WHO MAY ANSWER (side characters named just now or who spoke
recently; they are not AI characters, and the narrator speaks for them):
{people}
- If the latest message speaks directly to one of them (by name, or as "the
  defender from earlier" and so on), asks them something, or tells someone to
  ask them, put that person's name first in "addressed".
- Merely mentioning or talking about them ("Coach will kill us") is NOT
  speaking to them.""")

        if roles:
            role_lines = "\n".join(
                f"- {role['role']}" + (f": {role['description']}" if role.get("description") else "")
                for role in roles
            )
            hint_line = "".join(f"\n- HINT: {line}." for line in hint or [])
            sections.append(f"""WALK-ONS (one-off people the narrator can speak for):
{role_lines}
- Anyone in the story world CAN answer, even if they are not an AI character.
  When the latest message speaks directly to someone who is NOT an AI
  character and not in any list above ("one of the freshmen", "*Eric asks a
  defender*", "hey, you with the camera"), set "walk_on" to the closest role
  above. If the message gives that person a name, put it in "walk_on_name".
- A one-off person who fits none of these roles can answer too: someone the
  scene just brought in for a moment, such as a character's friend who walks
  up and joins the group, or a passer-by spoken to. Set "walk_on" to a few
  words saying who they are ("Bonnie's friend", "the bartender") and
  "walk_on_name" to their name if the messages give one. Pick them when they
  were spoken to, or when the latest message just brought them over to the
  group and they would naturally say something.
- Only when someone is actually spoken to or just joined and should answer;
  not for crowds in the background, and never for anyone already listed.{hint_line}""")

        if not user_present:
            sections.append(f"""OFF-SCREEN SCENE:
- {user_character_name} is not present. "concerned" lists characters here
  with their own reasons to act; leave it empty when nobody has one.""")

        sections.append(f"""READING:
- "event": what the latest message does: {', '.join(EVENT_TYPES)}.
- "addressed": who the latest user message speaks to, copied as written: a
  name, "you two", "everyone", "the defender". Empty when it speaks to nobody
  in particular. Mentioning someone, or talking about them to someone else,
  is NOT speaking to them.
- "concerned": who has a reason to respond now, most reason first. Usually
  one; add more only when the moment really involves them (they were asked,
  accused, praised, or their goal or a proposal is at stake). Characters
  drive the story from their own goals, not only by reacting. Never
  {user_character_name}. Empty when nobody has a natural reason to speak.
- "delivery": how the latest user message reaches people. "normal": said
  out loud to whoever is around (most messages). "whisper": quietly, to one
  person. "call": shouted or called out to someone in another room. "text":
  a text or message. "phone": a phone or video call.
- "to": who a whisper, call, text or phone call is for, copied as written.
  Empty for "normal".""")

        goals = self._goals_section(eligible)
        if goals:
            sections.append(goals)
        if initiative:
            if away:
                sections.append(self._away_section(away))
            sections.append(f"""INITIATIVE:
- "initiative": only when "concerned" is empty because nobody has something
  to say about what just happened: the one character{' (here or away)' if away else ''} whose
  REASONS TO ACT give them a reason to do something now. Empty ("") if nobody
  has. Never {user_character_name}.""")
        elif relevant:
            lines = "\n".join(f"  - {name}: {reason}" for name, reason in relevant.items())
            sections.append(f"""INITIATIVE:
- "initiative": one of these characters, only if their reason bears on this
  moment so much that they would bring it up or act on it now, on their own,
  once anyone answering {user_character_name} has. Empty ("") if not; most
  moments, nobody does. Never {user_character_name}.
{lines}""")

        if decision_note:
            sections.append(decision_note)

        if stalled:
            sections.append(f"""MOMENTUM:
- The story has been quiet for {quiet_messages} messages. Put first in
  "concerned" a character whose goals give them a reason to act now{f', or "{NARRATOR_NAME}" to bring in an event' if narrator else ''}.""")

        sections.append("""RATINGS:
Rate how much the current moment needs from the next speaker ("intensity"):
- "low": everyday talk, small talk, logistics, moving between places,
  routine reactions. MOST TURNS ARE LOW.
- "medium": a disagreement, important new information, or a decision.
- "high": a confrontation, a major revelation, an emotional turning point,
  or danger.
Default to "low" unless the latest messages clearly raise the stakes.

Rate what kind of moment it is ("focus"):
- "dialogue": mainly people talking.
- "action": mainly physical: movement, fights, chases, accidents, handling
  objects, physical contact.
- "mixed": both.
- "intimate": mainly sexual or romantic physical intimacy beyond a quick
  kiss: making out, undressing, sex, or someone plainly heading there.""")

        sections.append(f"""SCENE STATE:
{scene_state}

OUTPUT:
Return valid JSON only, with exactly these keys:
{{"event": "{'|'.join(EVENT_TYPES)}", "addressed": ["as written"], "concerned": ["names, most reason first"], "intensity": "low|medium|high", "focus": "dialogue|action|mixed|intimate", "delivery": "normal|whisper|call|text|phone", "to": ["as written"]{', "initiative": "name or empty"' if initiative or relevant else ''}, "reason": "one short sentence, at most 20 words"{', "walk_on": "role or null", "walk_on_name": "name from the message or null"' if roles else ''}}}""")

        return "\n\n".join(sections)

    @staticmethod
    def _result(speaker, reason, intensity=DEFAULT_INTENSITY, focus=DEFAULT_FOCUS):
        return {"next_speaker": speaker, "reason": reason, "intensity": intensity, "focus": focus}
