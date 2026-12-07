"""Tracks explicit character locations and participation states."""

import copy
import json
import re

from llm_client import generate_scene_update


PARTICIPATION_STATES = {"available", "unavailable", "silent"}

# Words in a location label that don't name the place ("The Rat", "Bonnie's
# Room"): matching one of them in the narration proves nothing.
_LABEL_FILLER = {"the", "and", "her", "his", "their", "room", "area"}

# A scene header that moves the clock on, not just the camera.
_TIME_SKIP = re.compile(
    r"\b(?:next|following)\s+(?:morning|day|evening|night|week|afternoon)\b"
    r"|\b(?:that|this)\s+(?:evening|night)\b"
    r"|\b(?:later|tomorrow)\b"
    r"|\b(?:hours|days|weeks)\s+later\b",
    re.IGNORECASE,
)

# Spots inside a room. A "location" whose last part is one of these is a
# position within the scene, not a new scene, so it's ignored.
IN_ROOM_SPOTS = {
    "door", "doorway", "front door", "back door", "threshold", "window",
    "windowsill", "counter", "table", "desk", "chair", "sofa", "couch", "bed",
    "shelf", "bookshelf", "fireplace", "sink", "stove", "corner",
}


class SceneManager:
    """Maintains scene state separately from conversational speaker selection.

    Locations are only changed when the scene-update model identifies an
    explicit, completed event in the latest message. Unknown locations are represented as present.
    """

    def __init__(self, character_names, user_character_name):
        self.user_character_name = user_character_name
        self.character_names = list(character_names)
        self.all_character_names = self.character_names + [user_character_name]
        self.reset()

    def reset(self):
        self.state = {
            "characters": {
                name: {"location": None, "participation": "available"}
                for name in self.all_character_names
            }
        }

    def snapshot(self):
        return copy.deepcopy(self.state)

    def restore(self, snapshot):
        self.state = copy.deepcopy(snapshot)

    @staticmethod
    def _render_segments(speaker, segments):
        parts = [f"Speaker: {speaker}"]
        for segment in segments:
            if segment["type"] == "narration":
                parts.append(f"*{segment['text']}*")
            else:
                parts.append(segment["text"])
        return "\n".join(parts)

    def process_message(self, speaker, segments, frozen=()):
        """Apply only explicit scene changes stated in one new message.

        Characters in `frozen` keep their state whatever the message says:
        they haven't agreed to what it proposes (see agency.py).

        Rule 6 of the prompt (only narration places anyone) is also enforced
        here, because the model doesn't always keep it: a message with no
        narration changes nothing and costs no call, and a new place must be
        named in the narration, unless it's a place already in the scene
        ("Taylor walks in and sits down at our table")."""
        narration = " ".join(s["text"] for s in segments if s.get("type") == "narration")
        if not narration.strip():
            return []
        message = self._render_segments(speaker, segments)
        system_prompt = f"""
You are a state-extraction component for a fictional group-story application.
Your job is ONLY to identify explicit changes to character locations or
participation states in the latest message. Do not write story content.

Known characters: {json.dumps(self.all_character_names, ensure_ascii=False)}
Valid participation states: available, unavailable, silent

RULES:
1. Return only changes explicitly established by the latest message.
2. Do not infer that characters are together just because they are in the same
   conversation. Do not infer travel from intentions, suggestions, or future plans.
3. A location is set when the message explicitly establishes where a character
   is now. That can be a completed action ("Alex walks into the kitchen") or a
   plain statement of where they are ("Jordan is waiting in the lobby",
   "Taylor is at home", "Taylor stayed at home today"). Statements about
   characters who are absent from the scene count exactly the same way: they
   are how the story records that someone is elsewhere.
4. Resolve group language such as "we all enter the kitchen" only when the
   message clearly identifies who "we" includes. If ambiguous, make no update.
5. Use concise, stable location labels. Preserve an existing location label
   when referring to the same place. Use room-level precision when established
   (for example, "Apartment / Kitchen").
6. Only narration (text inside *asterisks*) can establish a location. Spoken
   dialogue never does, even when it states or guesses where someone is
   ("She's probably at home"), because characters can be wrong or lying.
7. Participation changes must be explicit (for example, "Jordan stays quiet"
   means silent; "Alex leaves and is unavailable" means unavailable).
8. Do not infer silence from a character simply not speaking in this message.
9. Never change a character's participation state based only on personality.
10. The user controls {self.user_character_name}; update their location only
    from explicit user-authored directions/actions, not from an AI character's
    assumptions. An AI message may update another character only if it clearly
    narrates an observable completed action involving them.
11. Never create or rename characters. Do not output unchanged values.
12. If there are no explicit changes, return an empty updates array.
13. Check EVERY known character separately. One message often places several
    characters in different places; include an update for each of them.
14. "I", "me" and "my" in narration refer to the speaker of the message.
15. Moving toward something, or to a spot inside the same room (heading for
    the door, walking over to the window, crossing to the counter), is NOT a
    location change. Record a new location only when a character actually
    arrives in a different room or place, or has clearly left for one.

EXAMPLES (illustrative names, not the current story):
Speaker: Sam
*Riley and I head into the bar. Morgan is still at the office.*
Output:
{{"updates": [{{"character": "Riley", "location": "Bar"}}, {{"character": "Sam", "location": "Bar"}}, {{"character": "Morgan", "location": "Office"}}]}}

Speaker: Sam
Riley, is Morgan still at the office? He's probably at the gym by now.
Output:
{{"updates": []}}

Speaker: Riley
"Come on, let's go!" *Riley grabs a coat and hurries toward the door.*
Output:
{{"updates": []}}

OUTPUT: Return valid JSON only, with this exact structure:
{{"updates": [{{"character": "Name", "location": "Location", "participation": "available|unavailable|silent"}}]}}
Each update may include location, participation, or both. Omit a field if it
is not changing. Never use null as a value.
"""
        user_prompt = f"""
CURRENT SCENE STATE:
{json.dumps(self.state, ensure_ascii=False)}

LATEST MESSAGE:
{message}

Extract only explicit state changes from this message.
"""
        raw = generate_scene_update(system_prompt, user_prompt)
        try:
            payload = json.loads(raw)
            updates = payload.get("updates", [])
            if not isinstance(updates, list):
                return []
        except (json.JSONDecodeError, TypeError, AttributeError):
            return []

        applied = []
        for update in updates:
            if not isinstance(update, dict):
                continue
            name = update.get("character")
            if name not in self.state["characters"] or name in frozen:
                continue
            # Enforce user-character ownership in Python, not just in the
            # extraction prompt: AI messages can never move or reclassify the
            # user-controlled character.
            if name == self.user_character_name and speaker != self.user_character_name:
                continue

            character_state = self.state["characters"][name]
            change = {"character": name}

            location = update.get("location")
            location = " ".join(location.split()) if isinstance(location, str) else ""
            parts = self._location_parts(location)
            if parts and parts[-1].removeprefix("the ") in IN_ROOM_SPOTS:
                location = ""
            if location and not self.match_location(location) and not self._named_in(location, narration):
                location = ""  # a place only talked about, not one anyone went to
            if location:
                if location != character_state["location"]:
                    character_state["location"] = location
                    change["location"] = location

            participation = update.get("participation")
            if participation in PARTICIPATION_STATES:
                if participation != character_state["participation"]:
                    character_state["participation"] = participation
                    change["participation"] = participation

            if len(change) > 1:
                applied.append(change)

        if speaker == self.user_character_name:
            applied += self._follow_scene_header(segments, applied, frozen)
        return applied

    def _follow_scene_header(self, segments, applied, frozen):
        """The user narrates their own scene. A message that opens with a
        scene header ("*That evening at The Rat, the campus bar.*", "*Next
        morning, the film room.*") puts the user there, even when it only
        says who else is there. After a time skip ("next morning", "that
        evening"), anyone the message doesn't place is somewhere unknown
        rather than still where the last scene left them."""
        first = segments[0] if segments else {}
        if first.get("type") != "narration":
            return []
        header = re.split(r"(?<=[.!?])\s", first["text"].strip(), maxsplit=1)[0]
        names = [name.casefold() for name in self.all_character_names]
        if any(re.search(rf"\b{re.escape(name)}\b", header.casefold()) for name in names):
            return []  # "Jordan steps outside…" is an action, not a header
        place = next(
            (c["location"] for c in applied if c.get("location") and self._named_in(c["location"], header)),
            None,
        )
        if place is None:
            place = next((loc for loc in self.known_locations() if self._named_in(loc, header)), None)
        if place is None:
            return []
        changes = []
        user = self.user_character_name
        moved = {c["character"] for c in applied if c.get("location")}
        if user not in moved and not self._same_place(self.state["characters"][user]["location"] or "", place):
            self.state["characters"][user]["location"] = place
            changes.append({"character": user, "location": place})
        if _TIME_SKIP.search(header):
            for name in self.character_names:
                location = self.state["characters"][name]["location"]
                if name in moved or name in frozen or location is None or self._same_place(location, place):
                    continue
                self.state["characters"][name]["location"] = None
                changes.append({"character": name, "location": None})
        return changes

    @staticmethod
    def _named_in(label, narration):
        """Whether a word of the location label appears in the narration
        (compared on their first five letters, so "stadium's" counts)."""
        def stems(text):
            words = re.findall(r"[a-z]+", text.casefold())
            return {word[:5] for word in words if len(word) >= 3 and word not in _LABEL_FILLER}
        return bool(stems(label) & stems(narration))

    @staticmethod
    def _location_parts(label):
        """Split a location label into normalized hierarchical parts."""
        return [
            " ".join(part.split()).casefold()
            for part in label.split("/")
            if part.strip()
        ]

    @staticmethod
    def _same_place(a, b):
        """Match equal, ancestor, or bare-room location labels."""
        parts_a = SceneManager._location_parts(a)
        parts_b = SceneManager._location_parts(b)
        if not parts_a or not parts_b:
            return False

        shorter, longer = (
            (parts_a, parts_b)
            if len(parts_a) <= len(parts_b)
            else (parts_b, parts_a)
        )
        return (
            longer[:len(shorter)] == shorter
            or (len(shorter) == 1 and shorter[0] == longer[-1])
        )

    def same_place(self, a, b):
        return self._same_place(a, b)

    def active_location(self):
        return self.state["characters"][self.user_character_name]["location"]

    def known_locations(self):
        """Distinct recorded locations, in the order characters are listed."""
        locations = []
        for name in self.all_character_names:
            location = self.state["characters"][name]["location"]
            if location and not any(self._same_place(location, seen) for seen in locations):
                locations.append(location)
        return locations

    def match_location(self, text):
        """Return the recorded location label matching `text`, or None."""
        for location in self.known_locations():
            if self._same_place(text, location):
                return location
        return None

    def location_of(self, name):
        return self.state["characters"][name]["location"]

    def eligible_characters(self, focus_location=None):
        """Return normal speakers and characters callable by direct address.

        By default the scene is wherever the user character is. Characters
        outside it, or marked silent, are excluded from normal routing but
        remain addressable by an explicit user request. Unavailable characters
        are excluded from both lists.

        With `focus_location`, the scene is an off-screen location instead:
        only available characters recorded there can speak, and nobody is
        addressable, since the user isn't present to call on anyone.
        """
        if focus_location is not None:
            eligible = [
                name for name in self.character_names
                if self.state["characters"][name]["participation"] == "available"
                and self.state["characters"][name]["location"]
                and self._same_place(self.state["characters"][name]["location"], focus_location)
            ]
            return eligible, list(eligible)

        active_location = self.active_location()
        eligible = []
        addressable = []

        for name in self.character_names:
            character_state = self.state["characters"][name]
            participation = character_state["participation"]
            if participation == "unavailable":
                continue

            addressable.append(name)
            character_location = character_state["location"]
            same_scene = (
                active_location is None
                or character_location is None
                or self._same_place(character_location, active_location)
            )
            if same_scene and participation == "available":
                eligible.append(name)

        return eligible, addressable

    def describe(self):
        """Compact, prompt-ready state summary."""
        return json.dumps(self.state, ensure_ascii=False, indent=2)
