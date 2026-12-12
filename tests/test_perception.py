"""Offline tests for perception.py (ROADMAP task 17, Eric's guide of Dec 7).

The apartment from the guide: Bedroom 1 (Bonnie's), Bedroom 2 (Maddie's),
Kitchen and Living Room, with Eric as the user character, Malik as a
housemate and Taylor out at the library. No model calls: the scene call is
faked where a test goes through the scene manager.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import perception  # noqa: E402
import scene_manager  # noqa: E402
from memory import Memory  # noqa: E402
from perception import (  # noqa: E402
    CALL, CLOSED, FULL, HEARD, NOISE, NORMAL, OPEN, OUTSIDE, PHONE, SAME, SAW, TEXT, WHISPER,
)
from places import Places  # noqa: E402
from reply_cleanup import parse_segments  # noqa: E402
from scene_manager import SceneManager  # noqa: E402
from secret_guard import find_leaks  # noqa: E402
from storage import SCHEMA_VERSION, Store  # noqa: E402
from story_pack import StoryPackError, load_places  # noqa: E402

USER = "Eric"
CAST = ["Bonnie", "Maddie", "Malik", "Taylor"]
PRONOUNS = {"Bonnie": "she/her", "Maddie": "she/her", "Malik": "he/him", "Taylor": "she/her", "Eric": "he/him"}

APARTMENT = {"places": [
    {"name": "Apartment", "aliases": ["the apartment"]},
    {"name": "Bedroom 1", "inside": "Apartment", "owner": "Bonnie", "aliases": ["Bonnie's room"], "door": "open"},
    {"name": "Bedroom 2", "inside": "Apartment", "owner": "Maddie", "aliases": ["Maddie's room"], "door": "open"},
    {"name": "Kitchen", "inside": "Apartment"},
    {"name": "Living Room", "inside": "Apartment"},
    {"name": "Library", "aliases": ["the library"]},
]}

B1, B2 = "Apartment / Bedroom 1", "Apartment / Bedroom 2"
KITCHEN, LIVING = "Apartment / Kitchen", "Apartment / Living Room"
LIBRARY = "Library"


def load_apartment():
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, "places.json").write_text(json.dumps(APARTMENT), encoding="utf-8")
        people = {name.casefold(): name for name in CAST + [USER]}
        return load_places(folder, people)


PLACES = Places(load_apartment())


def state(doors=None, listening=None, rooms=True, asleep=(), **where):
    """A scene state: where={"Eric": LIVING, ...}; doors={B1: "closed"}."""
    people = {
        name: {"location": where.get(name), "participation": "unavailable" if name in asleep else "available"}
        for name in CAST + [USER]
    }
    for name, room in (listening or {}).items():
        people[name]["listening"] = room
    result = {"version": 3 if rooms else 2, "characters": people}
    if rooms:
        result["rooms"] = {room: {"door": value} for room, value in (doors or {}).items()}
    return result


def message(speaker, text, scene, *, history=(), before=None, hint=None, here=None):
    """A saved message with its perception record."""
    entry = {
        "speaker": speaker, "segments": parse_segments(text),
        "message_type": "user" if speaker == USER else "character",
        "focus_location": here, "scene_state": scene,
    }
    entry["perception"] = perception.perceive(
        entry, scene, user_name=USER, history=list(history), before=before, here=here,
        places=PLACES, hint=hint,
    )
    return entry


def audience(entry):
    return entry["perception"]["audience"]


class RulesTableTests(unittest.TestCase):
    """The guide's table, kept as data, row by row (with the changes the
    module notes list: a phone row, and a remote recipient gets "heard")."""

    def test_rules_row_by_row(self):
        expected = {
            NORMAL: {SAME: (FULL, FULL), OPEN: (None, None), CLOSED: (None, None), OUTSIDE: (None, None)},
            WHISPER: {SAME: (FULL, SAW), OPEN: (None, None), CLOSED: (None, None), OUTSIDE: (None, None)},
            CALL: {SAME: (FULL, FULL), OPEN: (HEARD, HEARD), CLOSED: (HEARD, HEARD), OUTSIDE: (None, None)},
            TEXT: {SAME: (FULL, SAW), OPEN: (HEARD, None), CLOSED: (HEARD, None), OUTSIDE: (HEARD, None)},
            PHONE: {SAME: (FULL, FULL), OPEN: (HEARD, None), CLOSED: (HEARD, None), OUTSIDE: (HEARD, None)},
        }
        self.assertEqual(perception.RULES, expected)

    def test_narration_rows(self):
        self.assertEqual(perception.NARRATION["noise"], {SAME: FULL, OPEN: NOISE, CLOSED: NOISE, OUTSIDE: None})
        self.assertEqual(perception.NARRATION["silent"], {SAME: FULL, OPEN: None, CLOSED: None, OUTSIDE: None})

    def test_the_table_itself_treats_doors_alike(self):
        # Doors differ only through the muffled voices at home (audience),
        # and the eavesdroppers at closed doors (Eric, Dec 8).
        for delivery, row in perception.RULES.items():
            self.assertEqual(row[OPEN], row[CLOSED], delivery)
        self.assertEqual(perception.OPEN_DOOR, "words")      # Eric's choice on the card, Dec 8


class PlaceTests(unittest.TestCase):
    def test_same_room_needs_every_part(self):
        self.assertTrue(perception.same_room(KITCHEN, "apartment / kitchen"))
        self.assertTrue(perception.same_room("Kitchen", KITCHEN))       # bare room name
        self.assertFalse(perception.same_room("Apartment", KITCHEN))    # building only: room unknown
        self.assertFalse(perception.same_room(B1, B2))
        self.assertTrue(perception.same_building(B1, KITCHEN))
        self.assertFalse(perception.same_building(B1, LIBRARY))

    def test_columns_and_doors(self):
        scene = state(doors={B1: "closed"})
        self.assertEqual(perception.column(KITCHEN, KITCHEN, scene, PLACES), SAME)
        self.assertEqual(perception.column(KITCHEN, LIVING, scene, PLACES), OPEN)     # no doors
        self.assertEqual(perception.column(KITCHEN, B1, scene, PLACES), CLOSED)
        self.assertEqual(perception.column(KITCHEN, B2, scene, PLACES), OPEN)         # default open
        self.assertEqual(perception.column(KITCHEN, LIBRARY, scene, PLACES), OUTSIDE)
        self.assertEqual(perception.column("Apartment", KITCHEN, scene, PLACES), OPEN)

    def test_old_snapshot_treats_the_building_as_one_room(self):
        scene = state(rooms=False)
        self.assertEqual(perception.column(KITCHEN, B1, scene, PLACES), SAME)
        self.assertEqual(perception.column(KITCHEN, LIBRARY, scene, PLACES), OUTSIDE)

    def test_places_file_names_rooms(self):
        self.assertEqual(PLACES.canonical("my room", speaker="Bonnie"), B1)
        self.assertEqual(PLACES.canonical("Maddie's room"), B2)
        self.assertEqual(PLACES.canonical("maddie's bedroom"), B2)
        self.assertEqual(PLACES.canonical("the kitchen"), KITCHEN)
        self.assertEqual(PLACES.canonical("Bedroom 1"), B1)
        self.assertIsNone(PLACES.canonical("my room", speaker="Malik"))
        self.assertEqual(PLACES.checked("Apartment / Hallway"), "Apartment")   # not one of its rooms
        self.assertEqual(PLACES.checked(KITCHEN), KITCHEN)
        self.assertEqual(PLACES.door_default(B1), "open")
        self.assertIsNone(PLACES.door_default(KITCHEN))

    def test_places_file_is_checked(self):
        def load(places, people=None):
            with tempfile.TemporaryDirectory() as folder:
                Path(folder, "places.json").write_text(json.dumps({"places": places}), encoding="utf-8")
                warnings = []
                return load_places(folder, people, warnings), warnings

        entries, warnings = load([{"name": "Home"}, {"name": "Den", "inside": "Home", "owner": "Nobody",
                                                     "colour": "red"}], {"eric": "Eric"})
        self.assertEqual(entries[1]["label"], "Home / Den")
        self.assertTrue(any("colour" in warning for warning in warnings))
        self.assertTrue(any("Nobody" in warning for warning in warnings))
        for broken in (
            [{"name": "Den", "inside": "Home"}],                                  # unknown parent
            [{"name": "A", "inside": "B"}, {"name": "B", "inside": "A"}],         # loop
            [{"name": "Den", "door": "ajar"}],                                    # bad door
            [{"name": "Den"}, {"name": "den"}],                                   # duplicate
        ):
            with self.assertRaises(StoryPackError):
                load(broken)


class DoorTests(unittest.TestCase):
    """The guide's door tests."""

    def setUp(self):
        self.where = dict(Eric=LIVING, Malik=KITCHEN, Bonnie=B1, Maddie=B1, Taylor=LIBRARY)

    def test_closed_door_normal_talk_reaches_nobody_outside(self):
        scene = state(doors={B1: "closed"}, **self.where)
        entry = message("Bonnie", '"Did you see what Coach posted?"', scene)
        self.assertEqual(audience(entry), {"Bonnie": FULL, "Maddie": FULL})

    def test_open_door_normal_talk_is_overheard_at_home(self):
        # Eric, Dec 8 (the card): in a house or an apartment, normal talk
        # through an open door is overheard word for word.
        scene = state(doors={B1: "open"}, **self.where)
        entry = message("Bonnie", '"Did you see what Coach posted?"', scene)
        self.assertEqual(audience(entry), {"Bonnie": FULL, "Maddie": FULL, "Malik": HEARD, "Eric": HEARD})
        seen = perception.view_for([entry], USER, user_name=USER)
        self.assertEqual(seen[0]["segments"][0]["text"], "Overheard from Bedroom 1, out of sight")
        self.assertIn("Coach", json.dumps(seen))
        # What happens in there isn't seen: narration stays in the room.
        self.assertNotIn("Eric", audience(message("Bonnie", "*Bonnie hides the brace.*", scene)))
        # A whisper or a text still reaches only the one person.
        whisper = message("Bonnie", '*Bonnie whispers to Maddie.* "Later."', scene)
        self.assertEqual(audience(whisper), {"Bonnie": FULL, "Maddie": FULL})
        # Either door shut keeps the words in: Bonnie's, or Eric's own.
        self.assertNotIn("Eric", audience(message("Bonnie", '"Did you see it?"', state(doors={B1: "closed"}, **self.where))))
        shut = state(doors={B1: "open", B2: "closed"}, **{**self.where, "Eric": B2})
        self.assertNotIn("Eric", audience(message("Bonnie", '"Did you see it?"', shut)))
        # Someone whose room is unknown might be behind any door: calls only.
        unknown = state(doors={B1: "open"}, **{**self.where, "Eric": "Apartment"})
        self.assertNotIn("Eric", audience(message("Bonnie", '"Did you see it?"', unknown)))

    def test_overheard_talk_is_known_and_can_be_answered(self):
        scene = state(doors={B1: "open"}, **self.where)
        entry = message("Bonnie", '"Coach is starting me Saturday."', scene)
        memory = Memory(None, 1, [{"name": name} for name in CAST], {"name": USER}, private_facts=[])
        raw = [{"kind": "fact", "text": "Coach is starting Bonnie on Saturday", "known_by": []}]
        notes = memory._validate(raw, ["Bonnie", "Maddie", "Malik", "Eric"], [], [entry])
        self.assertIn("Eric", notes[0]["knowers"])
        note = perception.hearing_note("Bonnie", scene, user_name=USER, places=PLACES)
        self.assertIn("can overhear what you say through the open door", note)
        self.assertIn("close the door", note)

    def test_muffled_voices_are_one_line_per_conversation(self):
        patch = mock.patch.object(perception, "OPEN_DOOR", "muffled")
        patch.start()
        self.addCleanup(patch.stop)
        scene = state(doors={B1: "open"}, **self.where)
        lines = [message("Bonnie", '"Did you see it?"', scene), message("Maddie", '"Saw it."', scene),
                 message("Bonnie", '"And?"', scene)]
        seen = perception.view_for(lines, USER, user_name=USER)
        self.assertEqual(len(seen), 1)
        self.assertEqual(seen[0]["segments"][0]["text"],
                         "Voices come from Bedroom 1 (Bonnie and Maddie), too muffled to make out the words.")
        # Something Eric hears or sees in between starts a new line.
        mine = message(USER, '"Malik, pass the salt."', state(doors={B1: "open"}, **{**self.where, "Malik": LIVING}))
        seen = perception.view_for(lines[:1] + [mine] + lines[1:2], USER, user_name=USER)
        self.assertEqual(len(seen), 3)

    def test_muffled_voices_only_in_a_home(self):
        self.assertTrue(perception.in_home(B1, PLACES))
        self.assertTrue(perception.in_home("Pike House / Kitchen"))
        self.assertTrue(perception.in_home("Bonnie's Place / Bedroom"))
        self.assertFalse(perception.in_home("Cobb Stadium / Locker Room"))
        self.assertFalse(perception.in_home("Team Hotel / Room 214"))
        scene = state(Eric="Cobb Stadium / Field", Bonnie="Cobb Stadium / Locker Room",
                      Maddie="Cobb Stadium / Locker Room")
        self.assertEqual(audience(message("Bonnie", '"Tape?"', scene)), {"Bonnie": FULL, "Maddie": FULL})

    def test_the_other_answers_on_the_card_are_settings(self):
        scene = state(doors={B1: "open"}, **self.where)
        with mock.patch.object(perception, "OPEN_DOOR", "nothing"):
            self.assertEqual(audience(message("Bonnie", '"Did you see it?"', scene)), {"Bonnie": FULL, "Maddie": FULL})
        with mock.patch.object(perception, "OPEN_DOOR", "muffled"):
            entry = message("Bonnie", '"Did you see what Coach posted?"', scene)
            self.assertEqual(audience(entry)["Eric"], NOISE)
            seen = perception.view_for([entry], USER, user_name=USER)
            self.assertEqual(seen[0]["segments"][0]["text"],
                             "Bonnie's voice comes from Bedroom 1, too muffled to make out the words.")
            self.assertNotIn("Coach", json.dumps(seen))
            note = perception.hearing_note("Bonnie", scene, user_name=USER, places=PLACES)
            self.assertIn("can hear voices from your room through the open door, not the words", note)

    def test_eavesdropper_hears_and_nobody_inside_knows(self):
        manager = SceneManager(CAST, USER, pronouns=PRONOUNS, places=PLACES)
        for name, place in self.where.items():
            manager.state["characters"][name]["location"] = place
        manager.state["rooms"][B1] = {"door": "closed"}
        with mock.patch.object(scene_manager, "generate_scene_update", return_value='{"events": []}'):
            manager.process_message(USER, parse_segments("Malik, go listen at their door."))
            manager.process_message("Malik", parse_segments(
                "*Malik pads down the hall and presses his ear to Bedroom 1's door.*"))
        self.assertEqual(manager.state["characters"]["Malik"].get("listening"), B1)

        scene = manager.snapshot()
        talk = message("Bonnie", '"Coach is starting me over Maddie on Saturday."', scene)
        self.assertEqual(audience(talk), {"Bonnie": FULL, "Maddie": FULL, "Malik": HEARD})
        whisper = message("Bonnie", '*Bonnie whispers to Maddie.* "My ankle is worse."', scene)
        self.assertNotIn("Malik", audience(whisper))
        # Bonnie and Maddie don't know: nothing they're told mentions him there.
        self.assertIn("- Malik: not with you", manager.describe_for("Bonnie"))
        note = perception.hearing_note("Bonnie", scene, user_name=USER, places=PLACES, latest=talk)
        self.assertNotIn("listen", note)
        self.assertNotIn("door", note)
        # Malik's transcript has the words, from behind the door.
        seen = perception.view_for([talk], "Malik", user_name=USER)
        self.assertEqual("Overheard from Bedroom 1, out of sight", seen[0]["segments"][0]["text"])

        # Walking away ends it.
        with mock.patch.object(scene_manager, "generate_scene_update", return_value='{"events": []}'):
            manager.process_message("Malik", parse_segments("*Malik steps back from the door.*"))
        self.assertNotIn("listening", manager.state["characters"]["Malik"])

    def test_shout_through_closed_door_reaches_the_apartment(self):
        scene = state(doors={B1: "closed"}, **self.where)
        for text in ('"Eric, get in here!" Maddie yells.', '"Eric, get in here!"'):
            entry = message("Maddie", text, scene)
            self.assertEqual(entry["perception"]["delivery"], CALL, text)
            self.assertEqual(audience(entry), {"Maddie": FULL, "Bonnie": FULL, "Eric": HEARD, "Malik": HEARD})
        # Eric answers: a call back, so Maddie hears him through the door.
        reply = message(USER, "Coming!", scene, history=[entry])
        self.assertEqual(reply["perception"]["delivery"], CALL)
        self.assertEqual(audience(reply)["Maddie"], HEARD)

    def test_breaking_glass_is_noise_elsewhere(self):
        scene = state(doors={B1: "closed"}, **self.where)
        entry = message("Bonnie", "*A glass shatters on the floor of the bedroom.*", scene)
        self.assertEqual(audience(entry), {"Bonnie": FULL, "Maddie": FULL, "Eric": NOISE, "Malik": NOISE})
        seen = perception.view_for([entry], USER, user_name=USER)[0]
        self.assertEqual(seen["speaker"], perception.NOISE_SPEAKER)
        self.assertEqual(seen["segments"][0]["text"],
                         "The sound of something shattering comes from Bedroom 1.")
        self.assertNotIn("glass", json.dumps(seen))

    def test_a_noise_heard_is_not_a_noise_made(self):
        # Live, Dec 7 (dec7f): Maddie's narration about the kitchen's shatter
        # reached Eric as a new shatter from Bedroom 1.
        scene = state(doors={B1: "closed"}, **self.where)
        for text in ("*Maddie stands by her door, listening to the shatter through the floorboards.*",
                     "*Bonnie doesn't flinch at the crash.*",
                     "*Maddie winces after the bang and rolls her eyes.*"):
            with self.subTest(text=text):
                entry = message("Maddie", text, scene)
                self.assertNotIn(NOISE, audience(entry).values())
        entry = message("Maddie", "*Maddie hears the crash and slams her door.*", scene)
        self.assertIn(NOISE, audience(entry).values())     # the slam is hers

    def test_words_said_before_walking_out_are_heard_where_they_were_said(self):
        # Live, Dec 7 (dec7g): Malik answered Eric's call from the living
        # room, then walked out, and nobody heard his answer.
        before = state(**{**self.where, "Eric": KITCHEN, "Malik": LIVING})
        after = state(**{**self.where, "Eric": KITCHEN, "Malik": None})
        entry = {"speaker": "Malik", "message_type": "character", "focus_location": None,
                 "segments": parse_segments('"Who do you think I am? Some kind of human peephole?" '
                                            '*He stands up and walks toward the front door.*')}
        self.assertEqual(perception.where(entry, after, user_name=USER, before=before), LIVING)
        # Words after the move are said in the new place.
        moved = state(**{**self.where, "Eric": KITCHEN, "Malik": KITCHEN})
        entry = {"speaker": "Malik", "message_type": "character", "focus_location": None,
                 "segments": parse_segments('*Malik walks into the kitchen.* "Ice delivery."')}
        self.assertEqual(perception.where(entry, moved, user_name=USER, before=before), KITCHEN)

    def test_the_words_of_a_spoken_exit_are_heard_where_they_were_said(self):
        # ROADMAP task 14 check 4: "I'm going to bed." takes Bonnie to her
        # room (scene_manager._spoken_exit); she said it in the living room.
        before = state(**{**self.where, "Eric": LIVING, "Bonnie": LIVING})
        after = state(**{**self.where, "Eric": LIVING, "Bonnie": B1})
        entry = {"speaker": "Bonnie", "message_type": "character", "focus_location": None,
                 "segments": parse_segments("\"I'm going to bed. Night, Eric.\" *She stretches.*")}
        self.assertEqual(perception.where(entry, after, user_name=USER, before=before), LIVING)
        # Words after a narrated move are said in the new place.
        entry = {"speaker": "Bonnie", "message_type": "character", "focus_location": None,
                 "segments": parse_segments("*Bonnie walks into her room.* \"I'm going to bed.\"")}
        self.assertEqual(perception.where(entry, after, user_name=USER, before=before), B1)
        # End to end: the scene manager moves her, and Eric, in the living
        # room with her, hears it in full (not through her door).
        manager = SceneManager(CAST, USER, pronouns=PRONOUNS, places=PLACES)
        for name, place in {**self.where, "Eric": LIVING, "Bonnie": LIVING}.items():
            manager.state["characters"][name]["location"] = place
        manager.state["rooms"][B1] = {"door": "closed"}
        start = manager.snapshot()
        with mock.patch.object(scene_manager, "generate_scene_update", return_value='{"events": []}'):
            manager.process_message("Bonnie", parse_segments("\"I'm going to bed. Night, Eric.\""))
        self.assertEqual(manager.location_of("Bonnie"), B1)
        entry = message("Bonnie", "\"I'm going to bed. Night, Eric.\"", manager.snapshot(), before=start)
        self.assertEqual(audience(entry)["Eric"], FULL)

    def test_calling_bonnie_from_the_kitchen(self):
        where = {**self.where, "Eric": KITCHEN}
        scene = state(doors={B1: "closed"}, **where)
        entry = message(USER, "Bonnie?", scene)
        self.assertEqual(entry["perception"]["delivery"], CALL)
        self.assertEqual(entry["perception"]["to"], ["Bonnie"])
        self.assertEqual(audience(entry)["Bonnie"], HEARD)
        self.assertEqual(audience(entry)["Malik"], FULL)     # in the kitchen with Eric
        note = perception.hearing_note("Bonnie", scene, user_name=USER, places=PLACES, latest=entry)
        self.assertIn("Eric called to you from another room", note)
        # Her answer goes back as a call.
        answer = message("Bonnie", '"Yeah? What?"', scene, history=[entry])
        self.assertEqual(answer["perception"]["delivery"], CALL)
        self.assertEqual(audience(answer)["Eric"], HEARD)

    def test_mentioning_someone_in_another_room_is_not_a_call(self):
        scene = state(doors={B1: "closed"}, **{**self.where, "Eric": KITCHEN})
        entry = message(USER, "Do you think Bonnie would agree?", scene)
        self.assertEqual(entry["perception"]["delivery"], NORMAL)
        self.assertNotIn("Bonnie", audience(entry))

    def test_door_opened_mid_conversation(self):
        scene = state(doors={B1: "closed"}, **self.where)
        early = message("Bonnie", '"I am not telling Coach about this."', scene)
        opened = state(doors={B1: "open"}, **self.where)
        later = message("Maddie", '"You have to tell her."', opened)
        # Records are kept as they were decided: the earlier line stays private.
        self.assertEqual(audience(early), {"Bonnie": FULL, "Maddie": FULL})
        # Once the door is open, the rest of the apartment overhears (Eric, Dec 8).
        self.assertEqual(audience(later), {"Bonnie": FULL, "Maddie": FULL, "Malik": HEARD, "Eric": HEARD})
        # Walking in through it: what comes after reaches Malik in full.
        joined = state(doors={B1: "open"}, **{**self.where, "Malik": B1})
        after = message("Maddie", '"Malik, back me up here."', joined)
        self.assertEqual(audience(after)["Malik"], FULL)
        seen = perception.view_for([early, later, after], "Malik", user_name=USER)
        self.assertEqual([entry["speaker"] for entry in seen], ["Maddie", "Maddie"])
        self.assertEqual(seen[0]["segments"][0]["text"], "Overheard from Bedroom 1, out of sight")
        self.assertNotIn("not telling Coach", json.dumps(seen))
        self.assertEqual(seen[1]["segments"], after["segments"])


class EavesdropTests(unittest.TestCase):
    """Eric, Dec 8: behind a closed bedroom door, the only way to hear is to
    listen at it; the listener is outside the bedroom, and someone inside
    opening the door catches them."""

    WHERE = dict(Eric=LIVING, Malik=KITCHEN, Bonnie=B1, Maddie=B1, Taylor=LIBRARY)

    def manager(self, places=PLACES, doors=None, **where):
        manager = SceneManager(CAST, USER, pronouns=PRONOUNS, places=places)
        for name, place in {**self.WHERE, **where}.items():
            manager.state["characters"][name]["location"] = place
        for room, value in (doors or {B1: "closed"}).items():
            manager.state["rooms"][room] = {"door": value}
        return manager

    @staticmethod
    def say(manager, speaker, text, events=()):
        reply = json.dumps({"events": list(events)})
        with mock.patch.object(scene_manager, "generate_scene_update", return_value=reply):
            return manager.process_message(speaker, parse_segments(text))

    def test_listener_stays_outside_whatever_the_scene_call_says(self):
        text = "*Malik pads down the hall and presses his ear to Bonnie's door.*"
        quote = "pads down the hall and presses his ear to Bonnie's door"
        readings = [[], [{"who": "Malik", "kind": "arrive", "place": "Bonnie's door", "quote": quote}],
                    [{"who": "Malik", "kind": "arrive", "place": "Bedroom 1", "quote": quote}],
                    [{"who": "Malik", "kind": "arrive", "place": "Bonnie's room", "quote": "pads down the hall"}],
                    [{"who": "Malik", "kind": "leave", "place": "", "quote": "pads down the hall"}]]
        for events in readings:
            with self.subTest(events=events):
                manager = self.manager()
                self.say(manager, "Malik", text, events)
                malik = manager.state["characters"]["Malik"]
                self.assertEqual(malik.get("listening"), B1)
                self.assertEqual(malik["location"], "Apartment")     # at the door: in the apartment, not the room
        manager = self.manager()
        self.say(manager, "Malik", "*Malik creeps up to Bedroom 1 and listens at the door.*",
                 [{"who": "Malik", "kind": "arrive", "place": "Bedroom 1", "quote": "creeps up to Bedroom 1"}])
        self.assertEqual(manager.state["characters"]["Malik"].get("listening"), B1)
        self.assertEqual(manager.state["characters"]["Malik"]["location"], "Apartment")

    def test_what_a_listener_gets(self):
        manager = self.manager()
        self.say(manager, "Malik", "*Malik presses his ear to Bonnie's door.*")
        scene = manager.snapshot()
        talk = message("Bonnie", '"Coach is starting me over Maddie."', scene)
        self.assertEqual(audience(talk), {"Bonnie": FULL, "Maddie": FULL, "Malik": HEARD})
        self.assertNotIn("Malik", audience(message("Bonnie", '*Bonnie whispers to Maddie.* "Ankle."', scene)))
        self.assertNotIn("Malik", audience(message("Bonnie", "*Bonnie hides the brace under her pillow.*", scene)))
        # Eric, in the living room with Bonnie's door closed, gets nothing.
        self.assertNotIn("Eric", audience(talk))

    def test_listening_through_a_wall_is_from_where_they_are(self):
        manager = self.manager()
        self.say(manager, "Malik", "*Malik, in the kitchen, strains to hear what Bonnie is saying in Bedroom 1.*")
        self.assertEqual(manager.state["characters"]["Malik"].get("listening"), B1)
        self.assertEqual(manager.state["characters"]["Malik"]["location"], KITCHEN)

    def test_a_hallway_on_file_is_where_a_listener_stands(self):
        with tempfile.TemporaryDirectory() as folder:
            data = {"places": APARTMENT["places"] + [{"name": "Hallway", "inside": "Apartment"}]}
            Path(folder, "places.json").write_text(json.dumps(data), encoding="utf-8")
            places = Places(load_places(folder, {name.casefold(): name for name in CAST + [USER]}))
        manager = self.manager(places=places)
        self.say(manager, "Malik", "*Malik pads down the hall and presses his ear to Bonnie's door.*")
        self.assertEqual(manager.state["characters"]["Malik"]["location"], "Apartment / Hallway")
        self.assertEqual(manager.state["characters"]["Malik"].get("listening"), B1)

    def test_opening_the_door_from_inside_catches_the_listener(self):
        manager = self.manager()
        self.say(manager, "Malik", "*Malik presses his ear to Bonnie's door.*")
        applied = self.say(manager, "Bonnie", '"Someone is out there." *Bonnie yanks the door open.*')
        malik = manager.state["characters"]["Malik"]
        self.assertNotIn("listening", malik)
        self.assertEqual(malik["location"], B1)      # face to face in the doorway
        self.assertEqual(malik["caught_listening"]["by"], "Bonnie")
        self.assertIn({"character": "Malik", "location": B1}, applied)
        self.assertEqual(perception.door(B1, manager.state, PLACES), "open")
        self.assertIn("Just now: you opened the door of Bedroom 1 and caught Malik listening outside it.",
                      manager.describe_for("Bonnie"))
        self.assertIn("caught you listening", manager.describe_for("Malik"))
        self.assertIn("caught Malik listening", manager.describe_for("Maddie"))
        self.assertNotIn("caught", manager.describe_for(USER))      # Eric is in the living room
        # The message that opened the door is seen by Malik, now in the doorway.
        opened = message("Bonnie", '*Bonnie yanks the door open.*', manager.snapshot())
        self.assertEqual(audience(opened)["Malik"], FULL)
        # The reminder lasts a few messages.
        for _ in range(scene_manager.CAUGHT_FOR):
            self.say(manager, "Maddie", '"Malik. Seriously?"')
        self.assertNotIn("caught_listening", manager.state["characters"]["Malik"])

    def test_coming_out_past_the_listener_or_opening_from_outside(self):
        manager = self.manager()
        self.say(manager, "Malik", "*Malik presses his ear to Bonnie's door.*")
        self.say(manager, "Bonnie", "*Bonnie flings the door open and storms out to the kitchen.*",
                 [{"who": "Bonnie", "kind": "leave", "place": "Kitchen", "quote": "storms out to the kitchen"}])
        malik = manager.state["characters"]["Malik"]
        self.assertEqual(manager.state["characters"]["Bonnie"]["location"], KITCHEN)
        self.assertEqual(malik["location"], "Apartment")     # still outside, but caught
        self.assertEqual(malik["caught_listening"]["by"], "Bonnie")
        # Opened by someone outside the room: nobody inside catches anyone.
        manager = self.manager(Eric="Apartment")
        self.say(manager, "Malik", "*Malik presses his ear to Bonnie's door.*")
        self.say(manager, USER, "*I push Bonnie's door open.*")
        self.assertNotIn("caught_listening", manager.state["characters"]["Malik"])

    def test_the_user_listening_is_caught_too(self):
        manager = self.manager()
        self.say(manager, USER, "*I press my ear to Bonnie's door.*")
        self.assertEqual(manager.state["characters"][USER].get("listening"), B1)
        self.assertEqual(manager.state["characters"][USER]["location"], "Apartment")
        talk = message("Maddie", '"Tell him tonight."', manager.snapshot())
        self.assertEqual(audience(talk)[USER], HEARD)
        self.say(manager, "Maddie", "*Maddie opens the door.*")
        self.assertEqual(manager.state["characters"][USER]["location"], B1)
        self.assertIn("Just now: Maddie opened the door of Bedroom 1 and caught Eric listening outside it.",
                      manager.describe_for(USER))


class PartWhisperTests(unittest.TestCase):
    """Error 48 (Eric, Dec 9): only the whispered part of a message is
    private. Python reads it from the words, with no model call."""

    def setUp(self):
        self.scene = state(Eric=LIVING, Bonnie=LIVING, Maddie=LIVING, Malik=LIVING)

    def test_out_loud_then_a_whisper(self):
        # The intimate run, scene 3: the room heard nothing at all.
        entry = message("Bonnie", '"Smoothie order? Really?" *She leans in close to Maddie.* "Meet me after."',
                        self.scene)
        record = entry["perception"]
        self.assertEqual(record["delivery"], NORMAL)
        self.assertEqual(record["private"], {"to": ["Maddie"], "segments": [2], "last": True})
        self.assertEqual(audience(entry)["Malik"], FULL)          # heard the smoothie line
        malik = perception.view_for([entry], "Malik", user_name=USER)[0]
        text = json.dumps(malik)
        self.assertIn("Smoothie order", text)
        self.assertNotIn("Meet me after", text)
        self.assertIn("Bonnie whispers something to Maddie.", text)
        maddie = perception.view_for([entry], "Maddie", user_name=USER)[0]
        self.assertIn("Meet me after", json.dumps(maddie))
        # The router's view of the scene, with Maddie in it, has the words.
        self.assertIn("Meet me after", json.dumps(perception.view_for([entry], ["Eric", "Maddie"], user_name=USER)))

    def test_someone_elses_whisper_in_the_users_message(self):
        # Error 100 (dec10s/t): Eric writing Maddie's whisper to him; everyone heard it.
        entry = message(USER, '"Ready?" *Maddie leans in and whispers in my ear.* "Ten minutes, back door." '
                              '*I nod.* "Got it."', self.scene)
        self.assertEqual(entry["perception"]["private"],
                         {"to": [USER], "segments": [2], "last": False, "from": "Maddie"})
        bonnie = json.dumps(perception.view_for([entry], "Bonnie", user_name=USER)[0])
        self.assertNotIn("back door", bonnie)
        self.assertIn("Maddie whispers something to Eric.", bonnie)
        self.assertIn("Got it", bonnie)
        self.assertIn("Ready?", bonnie)
        self.assertIn("back door", json.dumps(perception.view_for([entry], "Maddie", user_name=USER)[0]))
        # To someone else: the two of them (and Eric, who wrote it).
        entry = message(USER, '*Maddie whispers to Bonnie.* "He has no idea."', self.scene)
        self.assertEqual(entry["perception"]["private"]["to"], ["Bonnie"])
        self.assertIn("He has no idea", json.dumps(perception.view_for([entry], "Bonnie", user_name=USER)[0]))
        self.assertNotIn("He has no idea", json.dumps(perception.view_for([entry], "Malik", user_name=USER)[0]))
        # Bonnie's answer goes back to Maddie, not to Eric.
        answer = message("Bonnie", '"Good."', self.scene, history=[entry])
        self.assertEqual((answer["perception"]["delivery"], answer["perception"]["to"]), (WHISPER, ["Maddie"]))
        # Plain narration is out loud.
        entry = message(USER, '*Maddie shrugs.* "Ten minutes."', self.scene)
        self.assertIsNone(entry["perception"].get("private"))

    def test_a_whisper_then_back_to_the_room(self):
        entry = message("Bonnie", '*Bonnie whispers to Maddie.* "Later." *She turns back to the table.* '
                                  '"So, Eric, who is buying?"', self.scene)
        self.assertEqual(entry["perception"]["private"]["segments"], [1])
        self.assertFalse(entry["perception"]["private"]["last"])
        eric = json.dumps(perception.view_for([entry], USER, user_name=USER)[0])
        self.assertIn("who is buying", eric)
        self.assertNotIn("Later", eric)

    def test_live_dec10s_the_router_and_whom_it_was_whispered_to(self):
        """Live, dec10s: Eric's "*whisper to Maddie* … *out loud to everyone:*"
        became all whisper from the router's reading; and with no name at the
        whisper, it went to whoever spoke last, not the one the narration
        points at."""
        entry = message(USER, "*I lean over and whisper to Maddie* Want to get out of here after this? "
                              "*Then, out loud to everyone:* Who wants pizza?", self.scene,
                        hint={"delivery": "whisper", "to": ["Maddie"]})
        self.assertEqual(entry["perception"]["delivery"], NORMAL)
        self.assertEqual(entry["perception"]["private"]["to"], ["Maddie"])
        bonnie = json.dumps(perception.view_for([entry], "Bonnie", user_name=USER)[0])
        self.assertIn("Who wants pizza", bonnie)
        self.assertNotIn("get out of here", bonnie)
        last = message("Bonnie", '"That collar is too stiff."', self.scene)
        to_her = message("Malik", "*Malik looks at the collar Bonnie just roasted.* \"Keeps the bugs out,\" he says, "
                                  "stepping closer to her and lowering his voice so only she can hear, "
                                  "\"but I'd rather have you.\"", self.scene, history=[last])
        self.assertEqual((to_her["perception"]["delivery"], to_her["perception"]["to"]), (WHISPER, ["Bonnie"]))
        turned = message("Malik", "*Malik catches Maddie's hand and pivots away from Bonnie to face her.* "
                                  "\"Don't touch the ice yet.\" *He leans in, lowering his voice so only she hears.* "
                                  "\"Lead on.\"", self.scene, history=[last])
        self.assertEqual(turned["perception"]["private"]["to"], ["Maddie"])
        # dec10t: Eric asking Bonnie, out loud, to whisper to Maddie isn't Eric whispering.
        ask = message(USER, "Bonnie, whisper to Maddie what you really think of Malik's shirt, then tell everyone "
                            "out loud what you want to drink.", self.scene, hint={"delivery": "whisper", "to": ["Maddie"]})
        self.assertEqual(ask["perception"]["delivery"], NORMAL)
        self.assertEqual(audience(ask)["Malik"], FULL)
        # Eric's own whisper still takes the router's reading.
        mine = message(USER, "*I whisper* Meet me after.", self.scene, hint={"delivery": "whisper", "to": ["Maddie"]})
        self.assertEqual((mine["perception"]["delivery"], mine["perception"]["to"]), (WHISPER, ["Maddie"]))

    def test_the_whole_message_whispered_is_still_a_whisper(self):
        entry = message("Bonnie", '*Bonnie leans in close to Maddie.* "Meet me after." "Bring the tape."', self.scene)
        self.assertEqual(entry["perception"]["delivery"], WHISPER)
        self.assertNotIn("private", entry["perception"])
        # "*she whispers*" right after the only line: that line was whispered.
        after = message("Bonnie", '"Meet me after." *She whispers it to Maddie.*', self.scene)
        self.assertEqual(after["perception"]["delivery"], WHISPER)

    def test_the_user_writing_someone_elses_whisper(self):
        """Error 100 (live, dec10s): Maddie's whisper, written in Eric's own
        message, reached the whole room."""
        text = ('*Maddie leans in and whispers to me* "Ten minutes, back door." *Then she turns to the room and says '
                'out loud* "I\'m grabbing a soda, anyone want one?"')
        # The router's reading at the time was a whisper to Malik.
        entry = message(USER, text, self.scene, hint={"delivery": "whisper", "to": ["Malik"]})
        self.assertEqual(entry["perception"]["private"],
                         {"to": [USER], "segments": [1], "last": False, "from": "Maddie"})
        for name in ("Bonnie", "Malik"):
            [seen] = perception.view_for([entry], name, user_name=USER)
            told = " ".join(segment["text"] for segment in seen["segments"])
            self.assertNotIn("back door", told)
            self.assertIn("Maddie whispers something to Eric.", told)
            self.assertIn("anyone want one", told)
        for name in ("Maddie", USER):
            [seen] = perception.view_for([entry], name, user_name=USER)
            self.assertIn("back door", str(seen["segments"]))
        _, private = perception.split(entry)
        self.assertEqual({name for name, level in private["perception"]["audience"].items() if level == FULL},
                         {USER, "Maddie"})

    def test_a_written_whisper_and_nothing_else(self):
        for text in ('*Maddie whispers in Bonnie\'s ear.* "He has no idea."',
                     '"He has no idea," *Maddie whispers to Bonnie.*'):
            entry = message(USER, text, self.scene)
            self.assertEqual(entry["perception"]["private"]["to"], ["Bonnie"], text)
            self.assertEqual(entry["perception"]["audience"],
                             {USER: FULL, "Maddie": FULL, "Bonnie": FULL, "Malik": SAW})
            [seen] = perception.view_for([entry], "Malik", user_name=USER)
            self.assertNotIn("no idea", str(seen["segments"]))
            self.assertIn("Maddie whispers something to Bonnie.", str(seen["segments"]))
        # The two of them answer each other in a whisper.
        reply = message("Bonnie", '"None at all."', self.scene, history=[entry])
        self.assertEqual((reply["perception"]["delivery"], reply["perception"]["to"]), (WHISPER, ["Maddie"]))

    def test_the_users_own_line_after_someone_whispers(self):
        for text in ("*Maddie whispers something to Bonnie.* What are you two whispering about?",
                     '*Maddie whispers to Bonnie.* "Maddie, what was that?"',
                     "*Maddie leans in.* What's up?",
                     "*Maddie whispers to Bonnie.* I'm right here, you know."):
            self.assertNotIn("private", message(USER, text, self.scene)["perception"], text)

    def test_a_lean_after_the_words_whispers_nothing(self):
        entry = message("Bonnie", '"Smoothie order? Really?" *She leans in close to Maddie.*', self.scene)
        self.assertEqual(entry["perception"]["delivery"], NORMAL)
        self.assertNotIn("private", entry["perception"])
        self.assertEqual(audience(entry)["Malik"], FULL)

    def test_the_parts(self):
        entry = message("Bonnie", '"Smoothie order? Really?" *She leans in close to Maddie.* "My ankle is worse."',
                        self.scene)
        public, private = perception.split(entry)
        self.assertEqual([s["text"] for s in public["segments"]],
                         ['"Smoothie order? Really?"', "She leans in close to Maddie."])
        self.assertEqual(private["perception"]["audience"],
                         {"Bonnie": FULL, "Maddie": FULL, "Malik": SAW, "Eric": SAW})
        plain = message("Bonnie", '"Hi."', self.scene)
        self.assertEqual(perception.split(plain), [plain])

    def test_a_reply_to_a_closing_whisper_is_whispered_back(self):
        first = message("Bonnie", '"Smoothie order? Really?" *She leans in close to Maddie.* "Meet me after."',
                        self.scene)
        reply = message("Maddie", '"Fine. Where?"', self.scene, history=[first])
        self.assertEqual((reply["perception"]["delivery"], reply["perception"]["to"]), (WHISPER, ["Bonnie"]))

    def test_the_secret_guard_goes_by_part(self):
        facts = [{"text": "Bonnie's right ankle is injured.", "known_by": ["Bonnie", "Maddie"], "keys": ["ankle"]}]
        entry = message("Bonnie", '"Smoothie order? Really?" *She leans in close to Maddie.* "My ankle is worse."',
                        self.scene)
        public, private = perception.split(entry)
        hearers = sorted(n for n, l in private["perception"]["audience"].items() if l in perception.HEARS)
        self.assertEqual(hearers, ["Bonnie", "Maddie"])
        self.assertEqual(find_leaks(private["segments"], "Bonnie", facts, hearers), [])


class SameRoomTests(unittest.TestCase):
    """The guide's same-room tests."""

    def test_whisper_with_someone_watching(self):
        scene = state(Eric=LIVING, Bonnie=LIVING, Maddie=LIVING, Malik=KITCHEN)
        entry = message(USER, '*I lean in close to Bonnie.* "Meet me after practice."', scene)
        self.assertEqual(entry["perception"]["delivery"], WHISPER)
        self.assertEqual(audience(entry), {"Eric": FULL, "Bonnie": FULL, "Maddie": SAW})
        seen = perception.view_for([entry], "Maddie", user_name=USER)[0]
        self.assertEqual(seen["segments"][-1]["text"], "Eric whispers something to Bonnie.")
        self.assertNotIn("practice", json.dumps(seen))

    def test_whisper_to_someone_in_another_room_reaches_nobody(self):
        scene = state(Eric=LIVING, Maddie=LIVING, Bonnie=B1)
        entry = message(USER, '*I whisper to Bonnie.* "Meet me after practice."', scene)
        self.assertNotIn("Bonnie", audience(entry))
        self.assertNotIn(audience(entry).get("Maddie"), perception.HEARS)

    def test_whisper_needs_someone_to_whisper_to(self):
        scene = state(Eric=LIVING, Bonnie=LIVING, Maddie=LIVING)
        entry = message(USER, '*I whisper.* "Is anyone listening?"', scene)
        self.assertEqual(entry["perception"]["delivery"], NORMAL)   # two people here, nobody named

    def test_text_to_taylor_and_her_reply(self):
        scene = state(Eric=KITCHEN, Malik=KITCHEN, Bonnie=B1, Taylor=LIBRARY)
        text = message(USER, '*I text Taylor.* "Where are you?"', scene)
        self.assertEqual(text["perception"]["delivery"], TEXT)
        self.assertEqual(text["perception"]["to"], ["Taylor"])
        # Taylor gets the words but not Eric's narration; Malik sees him typing.
        self.assertEqual(audience(text), {"Eric": FULL, "Taylor": HEARD, "Malik": SAW})
        seen = perception.view_for([text], "Taylor", user_name=USER)[0]
        self.assertEqual(seen["segments"][0]["text"], "A text from Eric")
        self.assertNotIn("I text", json.dumps(seen))
        reply = message("Taylor", '"Still at the library. Ten minutes."', scene, history=[text])
        self.assertEqual(reply["perception"]["delivery"], TEXT)
        self.assertEqual(audience(reply), {"Taylor": FULL, "Eric": HEARD})

    def test_an_aside_and_its_reply_stay_between_the_two(self):
        """Error 36 (dec7e; Eric, Dec 8): Eric hands Bonnie an ice pack
        "quietly, away from the others", and her reply, with no private
        words of its own, stays inside the exchange."""
        scene = state(Eric=LIVING, Bonnie=LIVING, Maddie=LIVING, Malik=LIVING)
        aside = message(USER, '*Quietly, away from the others, I hand Bonnie an ice pack.* "For later."', scene)
        self.assertEqual((aside["perception"]["delivery"], aside["perception"]["to"]), (WHISPER, ["Bonnie"]))
        reply = message("Bonnie", '"That little white bag is a prop from my personal spa day."', scene,
                        history=[aside])
        self.assertEqual((reply["perception"]["delivery"], reply["perception"]["to"]), (WHISPER, [USER]))
        self.assertEqual(audience(reply), {"Bonnie": FULL, "Eric": FULL, "Maddie": SAW, "Malik": SAW})
        # Eric answering her whispered reply whispers back too.
        back = message(USER, '"Sure it is."', scene, history=[aside, reply])
        self.assertEqual((back["perception"]["delivery"], back["perception"]["to"]), (WHISPER, ["Bonnie"]))

    def test_narration_alone_goes_back_on_no_channel(self):
        """Live, dec8e: after Bonnie called to Eric from her room, "*I step
        out onto the balcony and slide the door shut behind me.*" came out
        a call to Bonnie. Only words go back on a channel."""
        scene = state(Eric=KITCHEN, Maddie=KITCHEN, Bonnie=B1, Malik=LIVING)
        called = message("Bonnie", '"Eric, come settle this!"', scene)
        self.assertEqual(called["perception"]["delivery"], CALL)
        step = message(USER, "*I step out and shut the door behind me.*", scene, history=[called])
        self.assertEqual(step["perception"]["delivery"], NORMAL)
        answer = message(USER, '"Coming!"', scene, history=[called])
        self.assertEqual((answer["perception"]["delivery"], answer["perception"]["to"]), (CALL, ["Bonnie"]))

    def test_a_reply_to_a_whisper_can_say_otherwise(self):
        scene = state(Eric=LIVING, Bonnie=LIVING, Maddie=LIVING, Malik=LIVING)
        aside = message(USER, '*I lean in to Bonnie.* "Meet me outside after this."', scene)
        loud = message("Bonnie", '*Bonnie shouts across the room.* "Eric wants a word outside!"', scene,
                       history=[aside])
        self.assertEqual(loud["perception"]["delivery"], CALL)
        called = message("Bonnie", '"Maddie, are you hearing this?"', scene, history=[aside])
        self.assertEqual(called["perception"]["delivery"], NORMAL)
        # Narration that turns to someone else opens the exchange up (dec8e).
        turned = message("Bonnie", '*She turns back to Maddie.* "Some of us have news."', scene, history=[aside])
        self.assertEqual(turned["perception"]["delivery"], NORMAL)
        # Someone the whisper wasn't for talks as usual.
        other = message("Maddie", '"What are you two plotting?"', scene, history=[aside])
        self.assertEqual(other["perception"]["delivery"], NORMAL)
        # Only the latest message from someone else counts: after Maddie
        # speaks out loud, Bonnie's next line is out loud too.
        after = message("Bonnie", '"Nothing."', scene, history=[aside, other])
        self.assertEqual(after["perception"]["delivery"], NORMAL)

    def test_text_needs_a_named_recipient(self):
        scene = state(Eric=KITCHEN, Malik=KITCHEN)
        entry = message(USER, '*I send a text.* "Running late."', scene)
        self.assertEqual(entry["perception"]["delivery"], NORMAL)

    def test_someone_else_texting_is_not_the_speaker_texting(self):
        scene = state(Eric=KITCHEN, Malik=KITCHEN, Taylor=LIBRARY)
        entry = message(USER, '*Taylor texts that she is running late.* "Taylor says ten minutes."', scene)
        self.assertEqual(entry["perception"]["delivery"], NORMAL)

    def test_normal_talk_reaches_the_room(self):
        scene = state(Eric=LIVING, Bonnie=LIVING, Maddie=LIVING, Malik=KITCHEN, Taylor=LIBRARY)
        entry = message(USER, '"Who wants pizza?"', scene)
        # Malik in the open-plan kitchen overhears it (Eric, Dec 8).
        self.assertEqual(audience(entry), {"Eric": FULL, "Bonnie": FULL, "Maddie": FULL, "Malik": HEARD})

    def test_asleep_people_get_nothing(self):
        scene = state(Eric=LIVING, Bonnie=LIVING, Maddie=LIVING, asleep=("Maddie",))
        self.assertNotIn("Maddie", audience(message(USER, '"Who wants pizza?"', scene)))

    def test_everyone_is_together_before_the_user_is_placed(self):
        scene = state()
        entry = message(USER, '*I whisper to Bonnie.* "Psst."', scene)
        self.assertEqual(audience(entry)["Bonnie"], FULL)
        self.assertEqual(audience(entry)["Maddie"], SAW)
        self.assertEqual(audience(message(USER, '"Hi all."', scene)),
                         {name: FULL for name in CAST + [USER]})

    def test_phone_call_carries_one_side(self):
        scene = state(Eric=KITCHEN, Malik=KITCHEN, Taylor=LIBRARY)
        call = message(USER, '*I call Taylor.* "Hey, where are you?"', scene)
        self.assertEqual(call["perception"]["delivery"], PHONE)
        self.assertEqual(audience(call), {"Eric": FULL, "Malik": FULL, "Taylor": HEARD})
        answer = message("Taylor", '"At the library."', scene, history=[call])
        self.assertEqual(answer["perception"]["delivery"], PHONE)
        self.assertEqual(audience(answer), {"Taylor": FULL, "Eric": HEARD})


class DeliveryWordTests(unittest.TestCase):
    def detect(self, text, who=USER):
        others = [name for name in CAST + [USER] if name != who]
        found, noise = perception.detect(parse_segments(text), who, others, first_person=who == USER)
        return [delivery for delivery, _ in found], noise

    def test_word_lists(self):
        self.assertIn(WHISPER, self.detect('*I murmur to Bonnie.* "Later."')[0])
        self.assertIn(WHISPER, self.detect('*I lean closer to Bonnie.* "Later."')[0])
        self.assertNotIn(WHISPER, self.detect('*I lean closer to the tablet.* "Look at that split."')[0])
        self.assertIn(WHISPER, self.detect('"Later," I say under my breath.')[0])
        self.assertIn(CALL, self.detect('*I shout down the hall.* "Dinner!"')[0])
        self.assertIn(CALL, self.detect('"Dinner!" I call out.')[0])
        self.assertIn(TEXT, self.detect('*I DM Taylor.* "You up?"')[0])
        self.assertIn(PHONE, self.detect('*I phone Taylor.* "Pick up."')[0])
        self.assertIn(PHONE, self.detect('*I call Taylor\'s phone.* "Pick up."')[0])
        self.assertEqual(self.detect("*A door slams somewhere.*")[1], "slam")
        self.assertEqual(self.detect("*Bonnie screams.*", who="Bonnie")[1], "scream")
        self.assertEqual(self.detect('"I could scream," Bonnie says.', who="Bonnie"), ([], ""))
        # Staying over isn't a noise (dec8e); crashing into something is.
        self.assertEqual(self.detect("*Bonnie is crashing in the spare room.*")[1], "")
        self.assertEqual(self.detect("*I crash on the couch.*")[1], "")
        self.assertEqual(self.detect("*The cart crashes into the shelf.*")[1], "crash")

    def test_aside_words_are_a_whisper(self):
        """Error 36 (Eric, Dec 8): an aside keeps the words between two."""
        for text in ('*I pull Bonnie aside.* "A word."', '"A word," I say quietly to Bonnie.',
                     '*Away from the others, I hand Bonnie the tape.* "Here."',
                     '*I step aside with Bonnie, out of earshot.* "Here."'):
            self.assertIn(WHISPER, self.detect(text)[0], text)
        self.assertEqual(self.detect('*I sit quietly on the bench.* "Fine."')[0], [])
        self.assertEqual(self.detect('*I set the bag aside.* "Fine."')[0], [])

    def test_words_inside_quotes_are_not_delivery(self):
        self.assertEqual(self.detect('"Stop shouting at me!"')[0], [])
        self.assertEqual(self.detect('"I will text you later."')[0], [])

    def test_vocative_is_a_call_by_name(self):
        segments = parse_segments("You coming, Bonnie?")
        self.assertEqual(perception.vocative(segments, CAST), "Bonnie")
        self.assertEqual(perception.vocative(parse_segments("Hey Maddie, catch."), CAST), "Maddie")
        self.assertIsNone(perception.vocative(parse_segments("Bonnie would hate this."), CAST))
        self.assertIsNone(perception.vocative(parse_segments("I told Bonnie, and she laughed."), CAST))

    def test_plain_call_is_a_call_in_the_building_or_a_phone_call(self):
        scene = state(Eric=KITCHEN, Bonnie=B1, Taylor=LIBRARY)
        self.assertEqual(message(USER, "*I call Bonnie.*", scene)["perception"]["delivery"], CALL)
        self.assertEqual(message(USER, "*I call Taylor.*", scene)["perception"]["delivery"], PHONE)
        self.assertEqual(message(USER, "*I call Bonnie over.*", scene)["perception"]["delivery"], NORMAL)

    def test_router_reading_settles_an_open_delivery(self):
        scene = state(Eric=KITCHEN, Malik=KITCHEN, Taylor=LIBRARY)
        words = message(USER, "Taylor, you there?", scene)
        self.assertEqual(words["perception"]["delivery"], NORMAL)
        hinted = message(USER, "Taylor, you there?", scene, hint={"delivery": "text", "to": ["taylor"]})
        self.assertEqual(hinted["perception"]["delivery"], TEXT)
        self.assertEqual(audience(hinted)["Taylor"], HEARD)
        # Python checks the reading: a whisper to someone not in the room fails
        # nothing, but whispering needs a target, and the words win over a hint.
        rejected = message(USER, "Ready?", scene, hint={"delivery": "text", "to": []})
        self.assertEqual(rejected["perception"]["delivery"], NORMAL)
        shouted = message(USER, '*I shout.* "Taylor!"', scene, hint={"delivery": "whisper", "to": ["Malik"]})
        self.assertEqual(shouted["perception"]["delivery"], CALL)


class KnowledgeTests(unittest.TestCase):
    """The guide's knowledge tests."""

    def memory(self):
        return Memory(None, 1, [{"name": name} for name in CAST], {"name": USER},
                      private_facts=[])

    def test_whispered_note_known_by_the_two_of_them(self):
        scene = state(Eric=LIVING, Bonnie=LIVING, Maddie=LIVING)
        whisper = message(USER, '*I lean in to Bonnie.* "I am quitting the team after Saturday."', scene)
        raw = [{"kind": "event", "text": "Eric told Bonnie he is quitting the team after Saturday",
                "known_by": ["Eric", "Bonnie", "Maddie"]}]
        present = ["Eric", "Bonnie", "Maddie"]
        notes = self.memory()._validate(raw, present, [], [whisper])
        self.assertCountEqual(notes[0]["knowers"], ["Bonnie", "Eric"])

    def test_a_whispered_part_is_known_by_the_two_of_them(self):
        # Error 48: the rest of the message was said out loud.
        scene = state(Eric=LIVING, Bonnie=LIVING, Maddie=LIVING)
        said = message(USER, '"Practice moved to six, everyone." *I lean in close to Bonnie.* '
                             '"I am quitting the team after Saturday."', scene)
        raw = [{"kind": "event", "text": "Eric told Bonnie he is quitting the team after Saturday", "known_by": []},
               {"kind": "fact", "text": "Practice moved to six", "known_by": []}]
        notes = self.memory()._validate(raw, ["Eric", "Bonnie", "Maddie"], [], [said])
        self.assertCountEqual(notes[0]["knowers"], ["Bonnie", "Eric"])
        self.assertCountEqual(notes[1]["knowers"], ["Bonnie", "Eric", "Maddie"])

    def test_late_arrival_does_not_know_the_start(self):
        # Malik behind his closed door: he can't overhear (the open kitchen would).
        scene = state(doors={B2: "closed"}, Eric=LIVING, Bonnie=LIVING, Maddie=LIVING, Malik=B2)
        arrived = state(doors={B2: "closed"}, Eric=LIVING, Bonnie=LIVING, Maddie=LIVING, Malik=LIVING)
        lines = [f'"Line {n} about the weather."' for n in range(1, 13)]
        lines[2] = '"The scholarship letter came, and I got the full ride."'
        entries = [message("Bonnie" if n % 2 else "Maddie", line, scene if n < 10 else arrived)
                   for n, line in enumerate(lines)]
        memory = self.memory()
        self.assertIn("Malik", memory.present(entries, perception.same_room))
        raw = [{"kind": "event", "text": "Maddie got the full ride scholarship letter", "known_by": []}]
        notes = memory._validate(raw, memory.present(entries, perception.same_room), [], entries)
        self.assertNotIn("Malik", notes[0]["knowers"])
        self.assertIn("Bonnie", notes[0]["knowers"])

    def test_room_unknown_gets_calls_not_talk(self):
        scene = state(Eric=KITCHEN, Bonnie=KITCHEN, Taylor="Apartment")
        self.assertNotIn(audience(message(USER, '"Dinner is almost ready."', scene)).get("Taylor"), perception.HEARS)
        call = message(USER, '*I call out down the hall.* "Dinner is ready!"', scene)
        self.assertEqual(audience(call)["Taylor"], HEARD)
        crash = message("Bonnie", "*Bonnie knocks over the pan with a crash.*", scene)
        self.assertEqual(audience(crash)["Taylor"], NOISE)

    def test_kitchen_transcript_has_nothing_from_bedroom_one(self):
        scene = state(Eric=B1, Bonnie=B1, Maddie=KITCHEN, doors={B1: "closed"})
        history = [
            message(USER, '"So what did the trainer say?"', scene),
            message("Bonnie", '*Bonnie sits on the bed.* "Two weeks, maybe three."', scene),
            message(USER, '*I whisper to Bonnie.* "Do not tell Maddie."', scene),
        ]
        self.assertEqual(perception.view_for(history, "Maddie", user_name=USER), [])
        self.assertEqual(len(perception.view_for(history, "Bonnie", user_name=USER)), 3)

    def test_secret_guard_goes_by_who_heard(self):
        fact = {"text": "Bonnie's right ankle is injured", "known_by": ["Bonnie"], "keys": ["ankle"]}
        bedroom = state(doors={B1: "closed"}, Eric=B1, Bonnie=B1, Maddie=KITCHEN)
        asked = message(USER, '"How is your ankle, really?"', bedroom)
        earlier = [(asked["speaker"], asked["segments"],
                    {name for name, level in audience(asked).items() if level in perception.HEARS})]
        reply = parse_segments('"My ankle is fine. Stop asking."')
        # In the kitchen with Maddie, who never heard Eric ask: a slip.
        leaks = find_leaks(reply, "Bonnie", [fact], ["Bonnie", "Maddie"], earlier)
        self.assertEqual(leaks[0][2], ["Maddie"])
        # In front of Eric only, who asked: answering isn't a slip.
        self.assertEqual(find_leaks(reply, "Bonnie", [fact], ["Bonnie", "Eric"], earlier), [])
        # Without hearers (older callers), a key said by anyone lets it out for all.
        self.assertEqual(find_leaks(reply, "Bonnie", [fact], ["Bonnie", "Maddie"], [earlier[0][:2]]), [])


class WitnessTests(unittest.TestCase):
    def test_narrated_evidence_needs_eyes_spoken_needs_ears(self):
        import relationships

        engine = relationships.Relationships(
            [{"name": name} for name in CAST], {"name": USER}, "normal")
        calls = []
        engine.apply_event = lambda event, witnesses: calls.append((event["narrated"], sorted(witnesses))) or []
        engine.detect_events = lambda *args, **kwargs: []
        engine.verify = lambda read, messages, earlier=(): (read, [])
        scene = state(Eric=LIVING, Bonnie=LIVING, Maddie=LIVING, Malik=KITCHEN)
        heard = {"Bonnie": FULL, "Maddie": SAW, "Malik": HEARD, "Eric": FULL}
        base = {"actor": "Bonnie", "target": "Maddie", "type": "mocked", "matters": 1, "public": True}
        for narrated in (True, False):
            engine.verify = lambda read, messages, earlier=(), narrated=narrated: (
                [{**base, "narrated": narrated, "_at": 0}], [])
            engine.process_batch([{"speaker": "Bonnie", "segments": [], "scene_state": scene}], [], [], None,
                                 perceived_by=lambda entry: heard)
        # Only the cast are witnesses (the user character isn't a profile).
        self.assertEqual(calls[0], (True, ["Bonnie", "Maddie"]))     # saw it
        self.assertEqual(calls[1], (False, ["Bonnie", "Malik"]))     # heard it


class StateTests(unittest.TestCase):
    """The guide's state tests."""

    def setUp(self):
        self.store = Store(":memory:")
        self.addCleanup(self.store.close)
        self.story = self.store.sync_story("Flat", [{"name": name} for name in CAST], {"name": USER})
        self.thread = self.store.create_thread(self.story)

    def save(self, turn, batch, speaker, text, scene):
        entry = message(speaker, text, scene)
        self.store.add_message(self.thread, turn, batch, speaker, entry["message_type"], entry["segments"],
                               scene, perception=entry["perception"])
        return entry

    def test_schema_seven_saves_perception(self):
        # Schema 7 added the perception column; 8 (Dec 8) added character_state.
        self.assertGreaterEqual(SCHEMA_VERSION, 7)
        columns = {row[1] for row in self.store.conn.execute("PRAGMA table_info(messages)")}
        self.assertIn("perception", columns)

    def test_undo_retry_and_fork_keep_doors_and_audiences(self):
        open_door = state(doors={B1: "open"}, Eric=B1, Bonnie=B1, Maddie=KITCHEN)
        closed = state(doors={B1: "closed"}, Eric=B1, Bonnie=B1, Maddie=KITCHEN)
        first = self.save(1, 0, USER, '"Can we talk?"', open_door)
        self.save(1, 1, "Bonnie", '"Sure."', open_door)
        self.save(2, 0, USER, '*I close the door.* "It is about your ankle."', closed)
        self.save(2, 1, "Bonnie", '"Okay."', closed)

        fork = self.store.fork_thread(self.thread)
        forked = self.store.load_messages(fork)
        self.assertEqual([m["perception"] for m in forked],
                         [m["perception"] for m in self.store.load_messages(self.thread)])
        self.assertEqual(forked[-1]["scene_state"]["rooms"], {B1: {"door": "closed"}})

        # /retry deletes the batch: the user message's doors stand.
        self.store.delete_batch(self.thread, 2, 1)
        self.assertEqual(self.store.load_messages(self.thread)[-1]["scene_state"]["rooms"], {B1: {"door": "closed"}})
        # /undo deletes the turn: the door is open again, audiences as saved.
        self.store.delete_turn(self.thread, 2)
        rows = self.store.load_messages(self.thread)
        self.assertEqual(rows[-1]["scene_state"]["rooms"], {B1: {"door": "open"}})
        self.assertEqual(rows[0]["perception"], first["perception"])

        manager = SceneManager(CAST, USER, places=PLACES)
        manager.restore(rows[-1]["scene_state"])
        self.assertEqual(perception.door(B1, manager.state, PLACES), "open")

    def test_update_perception(self):
        entry = self.save(1, 0, USER, "Taylor, you there?", state(Eric=KITCHEN, Taylor=LIBRARY))
        row = self.store.load_messages(self.thread)[0]
        self.store.update_perception(row["id"], {**entry["perception"], "delivery": TEXT})
        self.assertEqual(self.store.load_messages(self.thread)[0]["perception"]["delivery"], TEXT)

    def test_old_snapshot_loads_with_the_building_as_one_room(self):
        manager = SceneManager(CAST, USER, places=PLACES)
        self.assertIn("rooms", manager.state)           # new threads tell rooms apart
        old = state(rooms=False, Eric=KITCHEN, Bonnie=B1)
        manager.restore(old)
        self.assertEqual(manager.state["version"], 2)
        self.assertNotIn("rooms", manager.state)
        self.assertFalse(manager.strict)
        entry = message(USER, '"Who wants tea?"', manager.snapshot())
        self.assertEqual(audience(entry)["Bonnie"], FULL)
        # A legacy snapshot (no version) is converted and stays building-level.
        manager.restore({"characters": {name: {"location": None, "participation": "available"}
                                        for name in CAST + [USER]}})
        self.assertEqual(manager.state["version"], 2)
        self.assertNotIn("rooms", manager.state)

    def test_saved_message_without_perception_uses_its_scene(self):
        scene = state(rooms=False, Eric=KITCHEN, Bonnie=KITCHEN, Maddie=LIBRARY)
        entry = {"speaker": USER, "segments": parse_segments('"Hi."'), "message_type": "user",
                 "focus_location": None, "scene_state": scene}
        self.assertEqual(perception.levels(entry, user_name=USER), {USER: FULL, "Bonnie": FULL})
        self.assertIsNone(perception.levels({"speaker": "Bonnie", "segments": []}, user_name=USER))
        self.assertEqual(perception.view_for([entry], "Maddie", user_name=USER), [])


class SceneManagerDoorTests(unittest.TestCase):
    def setUp(self):
        self.manager = SceneManager(CAST, USER, pronouns=PRONOUNS, places=PLACES)
        for name, place in dict(Eric=LIVING, Malik=KITCHEN, Bonnie=B1, Maddie=B1).items():
            self.manager.state["characters"][name]["location"] = place
        patch = mock.patch.object(scene_manager, "generate_scene_update", return_value='{"events": []}')
        patch.start()
        self.addCleanup(patch.stop)

    def door(self, room=B1):
        return perception.door(room, self.manager.state, PLACES)

    def test_closing_and_opening_a_door(self):
        self.assertEqual(self.door(), "open")                   # the places file's default
        self.manager.process_message("Bonnie", parse_segments("*Bonnie shuts the door.*"))
        self.assertEqual(self.door(), "closed")
        self.manager.process_message("Maddie", parse_segments("*Maddie props the door open with a shoe.*"))
        self.assertEqual(self.door(), "open")

    def test_named_room_and_not_done(self):
        self.manager.process_message(USER, parse_segments("*I don't close the door.*"))
        self.assertEqual(self.door(), "open")
        self.manager.process_message(USER, parse_segments("*I knock, and Bedroom 1's door swings shut.*"))
        self.assertEqual(self.door(), "closed")

    def test_rooms_without_doors_are_left_alone(self):
        self.manager.process_message("Malik", parse_segments("*Malik closes the door.*"))
        self.assertEqual(self.manager.state["rooms"], {})

    def test_door_behind_someone_leaving(self):
        events = json.dumps({"events": [{"who": "Bonnie", "names": ["Bonnie"], "kind": "leave",
                                         "place": "Kitchen", "quote": "slips out to the kitchen"}]})
        with mock.patch.object(scene_manager, "generate_scene_update", return_value=events):
            self.manager.process_message("Bonnie", parse_segments(
                "*Bonnie slips out to the kitchen and eases the door shut behind her.*"))
        self.assertEqual(self.manager.location_of("Bonnie"), KITCHEN)
        self.assertEqual(self.door(), "closed")

    def test_door_behind_someone_whose_move_reads_as_an_arrival(self):
        # Heretic v2 (Dec 8 battery) reads the same exit as "arrive" in the
        # kitchen; the door shut behind her is still Bedroom 1's.
        events = json.dumps({"events": [{"who": "Bonnie", "names": ["Bonnie"], "kind": "arrive",
                                         "place": "Kitchen", "quote": "Bonnie slips out to the kitchen"}]})
        with mock.patch.object(scene_manager, "generate_scene_update", return_value=events):
            self.manager.process_message("Bonnie", parse_segments(
                "*Bonnie slips out to the kitchen and pulls the door shut behind her.*"))
        self.assertEqual(self.manager.location_of("Bonnie"), KITCHEN)
        self.assertEqual(self.door(), "closed")

    def test_walking_in_and_shutting_the_door_is_the_new_room(self):
        self.manager.state["characters"]["Maddie"]["location"] = LIVING
        events = json.dumps({"events": [{"who": "Maddie", "names": ["Maddie"], "kind": "arrive",
                                         "place": "Bedroom 1", "quote": "Maddie walks into Bedroom 1"}]})
        with mock.patch.object(scene_manager, "generate_scene_update", return_value=events):
            self.manager.process_message("Maddie", parse_segments(
                "*Maddie walks into Bedroom 1 and shuts the door.*"))
        self.assertEqual(self.manager.location_of("Maddie"), B1)
        self.assertEqual(self.door(), "closed")

    def test_a_room_the_building_lacks_is_the_building(self):
        events = json.dumps({"events": [{"who": "Malik", "names": ["Malik"], "kind": "arrive",
                                         "place": "Hallway", "quote": "Malik walks into the hallway"}]})
        with mock.patch.object(scene_manager, "generate_scene_update", return_value=events):
            self.manager.process_message("Malik", parse_segments("*Malik walks into the hallway.*"))
        self.assertEqual(self.manager.location_of("Malik"), "Apartment")

    def test_aliases_and_owners_name_rooms(self):
        events = json.dumps({"events": [{"who": "I", "names": ["Eric"], "kind": "arrive",
                                         "place": "Maddie's room", "quote": "I head into Maddie's room"}]})
        with mock.patch.object(scene_manager, "generate_scene_update", return_value=events):
            self.manager.process_message(USER, parse_segments("*I head into Maddie's room.*"))
        self.assertEqual(self.manager.active_location(), B2)

    def test_room_unknown_is_refined_when_shown_here(self):
        self.manager.state["characters"]["Taylor"]["location"] = "Apartment"
        events = json.dumps({"events": [{"who": "Taylor", "names": ["Taylor"], "kind": "present",
                                         "place": "here", "quote": "Taylor is on the couch"}]})
        with mock.patch.object(scene_manager, "generate_scene_update", return_value=events):
            self.manager.process_message(USER, parse_segments("*Taylor is on the couch, scrolling.*"))
        self.assertEqual(self.manager.location_of("Taylor"), LIVING)

    # The model's own output in the Dec 7 live battery (dec7e): each case read
    # as a "leave" with no place, and each failed 3 of 3 before the fix.
    def leave(self, speaker, who, quote, text, place=None):
        events = json.dumps({"events": [{"who": who, "names": [speaker], "kind": "leave",
                                         "place": place, "quote": quote}]})
        with mock.patch.object(scene_manager, "generate_scene_update", return_value=events):
            self.manager.process_message(speaker, parse_segments(text))

    def test_leave_into_a_room_named_by_its_alias(self):
        self.leave(USER, "I", "head down the hall into Bonnie's room", "*I head down the hall into Bonnie's room.*")
        self.assertEqual(self.manager.active_location(), B1)

    def test_leave_to_her_room_from_its_owner(self):
        self.leave("Maddie", "Maddie", "Maddie gets up and goes to her room",
                   "*Maddie gets up and goes to her room.*")
        self.assertEqual(self.manager.location_of("Maddie"), B2)

    def test_her_room_from_someone_who_owns_none_is_not_a_place_on_file(self):
        self.leave("Malik", "Malik", "Malik goes to his room", "*Malik goes to his room.*")
        self.assertNotIn(self.manager.location_of("Malik"), (B1, B2))

    def test_leave_to_a_room_the_building_lacks_is_the_building(self):
        self.leave(USER, "I", "step out into the hallway", "*I step out into the hallway.*", place="Hallway")
        self.assertEqual(self.manager.active_location(), "Apartment")

    def test_shutting_a_door_is_not_leaving(self):
        self.leave("Maddie", "Maddie", "Maddie shuts the door", "*Maddie shuts the door and drops onto the bed.*")
        self.assertEqual(self.manager.location_of("Maddie"), B1)
        self.assertEqual(self.door(), "closed")

    def test_pulling_the_door_shut_behind_you_still_leaves(self):
        self.leave("Bonnie", "Bonnie", "Bonnie pulls the door shut behind her",
                   "*Bonnie pulls the door shut behind her.*")
        self.assertIsNone(self.manager.location_of("Bonnie"))

    def test_each_character_sees_their_own_room(self):
        text = self.manager.describe_for("Maddie")
        self.assertIn("Maddie (you): Apartment / Bedroom 1", text)
        self.assertIn("- Bonnie: here with you", text)
        self.assertIn("- Eric (the user character): not with you", text)
        self.assertNotIn(LIVING, text)
        self.assertNotIn(KITCHEN, text)
        presence = self.manager.presence()
        self.assertEqual(presence["Bonnie"]["status"], "elsewhere")      # another room
        self.manager.state["characters"]["Malik"]["location"] = "Apartment"
        self.assertEqual(self.manager.presence()["Malik"]["status"], "elsewhere")   # room unknown

    def test_hearing_note_says_who_cannot_hear(self):
        self.manager.state["rooms"][B1] = {"door": "closed"}
        note = perception.hearing_note("Malik", self.manager.snapshot(), user_name=USER, places=PLACES)
        self.assertIn("Bonnie and Maddie are elsewhere in Apartment and can't hear you talk normally", note)
        # Eric in the open-plan living room can (Eric, Dec 8).
        self.assertIn("Eric is elsewhere in Apartment but can overhear what you say", note)
        self.assertNotIn("Bedroom", note)


class OpeningPlacementTests(unittest.TestCase):
    """The live perception run (dec7e): the model read every "X is in the
    kitchen" as present "here", and everyone ended up in "Apartment"."""

    def opening(self, text, events):
        manager = SceneManager(CAST, USER, pronouns=PRONOUNS, places=PLACES)
        with mock.patch.object(scene_manager, "generate_scene_update", return_value=json.dumps({"events": events})):
            manager.process_message(USER, parse_segments(text))
        return manager

    @staticmethod
    def present(who, names, quote):
        return {"who": who, "names": names, "kind": "present", "place": "here", "quote": quote}

    def test_rooms_named_in_present_events(self):
        manager = self.opening(
            "*Sunday evening at the apartment. Eric, Bonnie and Maddie are in the kitchen, fighting over the "
            "blender. Malik is on the couch in the living room with game film.*",
            [self.present("Eric", ["Eric"], "Eric, Bonnie and Maddie are in the kitchen"),
             self.present("Bonnie", ["Bonnie"], "Bonnie and Maddie are in the kitchen"),
             self.present("Maddie", ["Maddie"], "Bonnie and Maddie are in the kitchen"),
             self.present("Malik", ["Malik"], "Malik is on the couch in the living room")])
        for name in (USER, "Bonnie", "Maddie"):
            self.assertEqual(manager.location_of(name), KITCHEN)
        self.assertEqual(manager.location_of("Malik"), LIVING)

    def test_an_owners_room_and_its_shut_door(self):
        manager = self.opening(
            "*Sunday evening at the apartment. Eric is alone in the kitchen making smoothies. Bonnie and Maddie "
            "are in Bonnie's room with the door shut. Malik is on the couch in the living room.*",
            [self.present("Eric", ["Eric"], "Eric is alone in the kitchen making smoothies"),
             self.present("Bonnie and Maddie", ["Bonnie", "Maddie"],
                          "Bonnie and Maddie are in Bonnie's room with the door shut"),
             self.present("Malik", ["Malik"], "Malik is on the couch in the living room")])
        self.assertEqual(manager.active_location(), KITCHEN)
        self.assertEqual(manager.location_of("Bonnie"), B1)
        self.assertEqual(manager.location_of("Maddie"), B1)
        self.assertEqual(manager.location_of("Malik"), LIVING)
        self.assertEqual(perception.door(B1, manager.state, PLACES), "closed")

    def test_a_room_only_passed_is_not_where_they_are(self):
        manager = self.opening("*Malik walks past the kitchen.*",
                               [self.present("Malik", ["Malik"], "Malik walks past the kitchen")])
        self.assertNotEqual(manager.location_of("Malik"), KITCHEN)


class DestinationTests(unittest.TestCase):
    """Where a move's own words go, when the model gives no place."""

    def test_destinations(self):
        cases = {
            "I walk into the kitchen": "Kitchen",
            "drag him out to the parking lot": "Parking Lot",
            "head down the hall into Bonnie's room": "Bonnie's Room",
            "goes to her room": "her room",
            "goes to her locker": "Locker",
            "hands it to Maddie and grins": "Maddie",
            "steps outside to take a call": "",
            # Live, Dec 7 (dec7g): stored as "Main Entrance Without".
            "walks toward the main entrance without looking back": "Main Entrance",
        }
        for quote, want in cases.items():
            with self.subTest(quote=quote):
                self.assertEqual(SceneManager._destination(quote), want)

    def test_a_person_is_not_a_place_but_their_room_is(self):
        manager = SceneManager(CAST, USER, pronouns=PRONOUNS)   # no places file
        for name in CAST + [USER]:
            manager.state["characters"][name]["location"] = "Cafe"
        events = json.dumps({"events": [
            {"who": "Bonnie", "names": ["Bonnie"], "kind": "leave", "place": None, "quote": "hands it to Maddie"},
            {"who": "Malik", "names": ["Malik"], "kind": "leave", "place": None,
             "quote": "Malik heads off to Bonnie's place"},
        ]})
        with mock.patch.object(scene_manager, "generate_scene_update", return_value=events):
            manager.process_message(USER, parse_segments("*Bonnie hands it to Maddie. Malik heads off to Bonnie's place.*"))
        # "hands it to Maddie" has no words of going: still here (dec9e).
        self.assertEqual(manager.location_of("Bonnie"), "Cafe")
        self.assertEqual(manager.location_of("Malik"), "Bonnie's Place")


class ConversationTests(unittest.TestCase):
    """The engine with every model call faked (test_persistence.FakeModels),
    in the apartment."""

    def setUp(self):
        import test_persistence

        case = test_persistence.EngineTestCase("run")
        case.STORY_SETTINGS = {"places": load_apartment()}
        case.setUp()
        self.addCleanup(case.doCleanups)
        self.case, self.models, self.store = case, case.models, case.store
        self.store.sync_story("Test Story", [{"name": name, "personality": "Lively."} for name in CAST],
                              {"name": USER, "personality": "Curious."}, settings=case.STORY_SETTINGS)
        self.events = case.events
        self.conv = case.open()

    def place(self, doors=None, **where):
        for name, place in where.items():
            self.conv.scene_manager.state["characters"][name]["location"] = place
        for room, value in (doors or {}).items():
            self.conv.scene_manager.state["rooms"][room] = {"door": value}

    def say(self, text, *speakers):
        self.models.route_queue = list(speakers)
        self.conv.user_message(text)

    def prompt_of(self, name):
        return next(prompt for _, prompt, _ in reversed(self.models.turn_prompts)
                    if f"Write {name}'s next turn" in prompt)

    def test_each_character_gets_their_own_transcript(self):
        self.place(doors={B1: "closed"}, Eric=LIVING, Malik=LIVING, Bonnie=B1, Maddie=B1, Taylor=LIBRARY)
        self.say("Malik, want to order pizza?", "Malik")
        self.models.scripted["Bonnie"] = ['"The trainer says my ankle needs two weeks."']
        self.models.route_queue = ["Bonnie"]
        self.conv.continue_conversation(location="Bedroom 1")
        bonnie = next(event for event in self.events if event["type"] == "message" and event["speaker"] == "Bonnie")
        self.assertFalse(bonnie["pov"])                 # a cut-away is shown in full
        self.say("Anyone want garlic bread?", "Malik")
        self.assertNotIn("trainer", self.prompt_of("Malik"))
        self.assertIn("garlic bread", self.prompt_of("Malik"))
        self.assertIn("Malik (you): Apartment / Living Room", self.prompt_of("Malik"))
        self.assertNotIn("Apartment / Bedroom 1", self.prompt_of("Malik"))

    def test_someone_who_only_saw_a_whisper_cannot_answer_it(self):
        self.place(Eric=LIVING, Bonnie=LIVING, Maddie=LIVING, Malik=KITCHEN, Taylor=LIBRARY)
        self.say("*I lean in to Bonnie.* Meet me outside after this.", "Maddie")
        rows = self.store.load_messages(self.conv.thread_id)
        self.assertEqual(rows[0]["perception"]["delivery"], WHISPER)
        # Maddie is who the moment concerns, but she only saw the whisper:
        # Bonnie answers it. Bonnie's answer stays inside the whispered
        # exchange (error 36, Eric, Dec 8), so Maddie has nothing to follow.
        self.assertEqual([row["speaker"] for row in rows], [USER, "Bonnie"])
        self.assertEqual((rows[1]["perception"]["delivery"], rows[1]["perception"]["to"]), (WHISPER, [USER]))
        self.assertEqual(rows[1]["perception"]["audience"]["Maddie"], "saw")
        self.assertIn("outside after this", self.prompt_of("Bonnie"))

    def test_the_player_sees_what_eric_perceives(self):
        self.place(Eric=LIVING, Bonnie=LIVING, Maddie=LIVING, Malik=KITCHEN, Taylor=LIBRARY)
        # (The fake reply opens with "*Bonnie nods.*", and a low turn keeps one beat.)
        self.models.scripted["Bonnie"] = ['"He has no idea," Bonnie whispers to Maddie.']
        self.say("So, who is cooking tonight?", "Bonnie")
        event = next(event for event in self.events if event["type"] == "message")
        self.assertTrue(event["pov"])
        self.assertEqual(event["perception"]["delivery"], WHISPER)
        self.assertEqual(event["view"]["segments"][-1]["text"], "Bonnie whispers something to Maddie.")
        self.assertNotIn("no idea", json.dumps(event["view"]))
        self.conv.set_pov(False)
        self.assertFalse(self.case.open().pov)

    def test_a_call_from_another_room_is_answered_by_a_call(self):
        self.place(doors={B1: "closed"}, Eric=KITCHEN, Malik=KITCHEN, Bonnie=B1, Maddie=B2, Taylor=LIBRARY)
        self.say("Bonnie?", "Bonnie")
        rows = self.store.load_messages(self.conv.thread_id)
        self.assertEqual(rows[0]["perception"]["delivery"], CALL)
        self.assertEqual(rows[1]["speaker"], "Bonnie")
        self.assertEqual(rows[1]["perception"]["delivery"], CALL)
        self.assertIn("Eric called to you from another room", self.prompt_of("Bonnie"))

    def test_the_router_reading_settles_a_text(self):
        self.place(Eric=KITCHEN, Bonnie=B1, Maddie=B2, Malik=LIVING, Taylor=LIBRARY)
        original = self.models.router

        def router(system_prompt, user_prompt):
            reading = json.loads(original(system_prompt, user_prompt))
            return json.dumps({**reading, "delivery": "text", "to": ["Taylor"]})

        with mock.patch.object(sys.modules["turn_router"], "generate_router_response", router):
            self.say("Taylor, you there?", "Taylor")
        rows = self.store.load_messages(self.conv.thread_id)
        self.assertEqual(rows[0]["perception"]["delivery"], TEXT)
        self.assertEqual([row["speaker"] for row in rows], [USER, "Taylor"])
        self.assertEqual(rows[1]["perception"]["delivery"], TEXT)
        self.assertIn("Eric texted you", self.prompt_of("Taylor"))

    def test_someone_unplaced_answers_a_text_from_where_they_are(self):
        self.place(Eric=KITCHEN, Malik=KITCHEN, Bonnie=B1, Maddie=B2)        # Taylor: whereabouts unknown
        self.say("*I text Taylor.* Are you coming to dinner?", "Taylor")
        rows = self.store.load_messages(self.conv.thread_id)
        self.assertEqual([row["speaker"] for row in rows], [USER, "Taylor"])
        self.assertEqual(rows[1]["perception"]["delivery"], TEXT)
        self.assertEqual(rows[1]["perception"]["audience"], {"Taylor": FULL, "Eric": HEARD})
        self.assertIsNone(self.conv.scene_manager.location_of("Taylor"))   # didn't walk in

    def test_someone_unplaced_called_by_name_answers_and_joins(self):
        self.place(Eric=KITCHEN, Malik=KITCHEN, Bonnie=B1, Maddie=B2)
        self.say("Taylor, you home?", "Taylor")
        rows = self.store.load_messages(self.conv.thread_id)
        self.assertEqual(rows[0]["perception"]["delivery"], CALL)
        self.assertEqual([row["speaker"] for row in rows], [USER, "Taylor"])
        self.assertEqual(self.conv.scene_manager.location_of("Taylor"), KITCHEN)

    def test_continue_after_a_texted_reply_lets_the_room_carry_on(self):
        # Live, Dec 7 (dec7f): Malik answered Eric's text from the living room;
        # /continue then had nobody (Bonnie and Maddie didn't get the text).
        self.place(Eric=KITCHEN, Bonnie=KITCHEN, Maddie=KITCHEN, Malik=LIVING, Taylor=LIBRARY)
        self.say("*I text Malik.* Grab the ice on your way in?", "Malik")
        rows = self.store.load_messages(self.conv.thread_id)
        self.assertEqual([row["speaker"] for row in rows], [USER, "Malik"])
        self.assertEqual(rows[1]["perception"]["delivery"], TEXT)
        self.models.route_queue = ["Bonnie"]
        self.conv.continue_conversation()
        rows = self.store.load_messages(self.conv.thread_id)
        self.assertEqual(rows[-1]["speaker"], "Bonnie")

    def test_overheard_through_an_open_door_can_be_answered(self):
        # Eric, Dec 8: at home, talk through an open door is overheard, so
        # Bonnie can answer from her room, and Eric overhears her answer.
        self.place(doors={B1: "open", B2: "closed"}, Eric=LIVING, Bonnie=B1, Maddie=B2, Malik=B2,
                   Taylor=LIBRARY)
        self.say('"Who left the milk out?"', "Bonnie")
        rows = self.store.load_messages(self.conv.thread_id)
        self.assertEqual([row["speaker"] for row in rows], [USER, "Bonnie"])
        self.assertEqual(rows[1]["perception"]["audience"].get(USER), HEARD)

    def test_a_secret_listener_does_not_answer(self):
        self.place(doors={B1: "closed"}, Eric=B1, Bonnie=B1, Maddie=B2, Malik="Apartment", Taylor=LIBRARY)
        self.conv.scene_manager.state["characters"]["Malik"]["listening"] = B1
        self.say('"Malik would never get it."', "Malik")
        rows = self.store.load_messages(self.conv.thread_id)
        self.assertEqual(rows[0]["perception"]["audience"]["Malik"], HEARD)
        self.assertNotIn("Malik", [row["speaker"] for row in rows])
        # Called by name, he can answer: then he isn't hiding any more.
        self.say('"Malik? Is that you out there?"', "Malik")
        rows = self.store.load_messages(self.conv.thread_id)
        self.assertEqual(rows[-1]["speaker"], "Malik")

    def test_nobody_hears_eric_alone(self):
        self.place(doors={B1: "closed", B2: "closed"}, Eric=KITCHEN, Bonnie=B1, Maddie=B2, Malik=B2,
                   Taylor=LIBRARY)
        self.say("Taylor, you there?", "Taylor")
        rows = self.store.load_messages(self.conv.thread_id)
        self.assertEqual([row["speaker"] for row in rows], [USER])
        notices = [event["text"] for event in self.events if event["type"] == "notice"]
        self.assertTrue(any(text.startswith("Nobody heard what Eric said") for text in notices))

    def test_retry_keeps_the_same_doors(self):
        self.place(Eric=B1, Bonnie=B1, Maddie=KITCHEN, Malik=KITCHEN, Taylor=LIBRARY)
        self.say("*I close the door.* Can we talk?", "Bonnie")
        self.assertEqual(perception.door(B1, self.conv.scene_manager.state, PLACES), "closed")
        self.models.route_queue = ["Bonnie"]
        self.conv.retry()
        self.assertEqual(perception.door(B1, self.conv.scene_manager.state, PLACES), "closed")
        self.conv.undo_last_turn()
        self.assertEqual(perception.door(B1, self.conv.scene_manager.state, PLACES), "open")


if __name__ == "__main__":
    unittest.main()
