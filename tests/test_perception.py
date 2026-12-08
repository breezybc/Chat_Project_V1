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

    def test_strict_table_doors_make_no_difference_yet(self):
        # The guide's muffled tier would be the one column that differs.
        for delivery, row in perception.RULES.items():
            self.assertEqual(row[OPEN], row[CLOSED], delivery)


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

    def test_open_door_normal_talk_still_reaches_nobody(self):
        scene = state(doors={B1: "open"}, **self.where)
        entry = message("Bonnie", '"Did you see what Coach posted?"', scene)
        self.assertEqual(audience(entry), {"Bonnie": FULL, "Maddie": FULL})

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
        self.assertIn("through the door", seen[0]["segments"][0]["text"])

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
        # Strict table: an open door alone doesn't carry normal talk.
        self.assertEqual(audience(later), {"Bonnie": FULL, "Maddie": FULL})
        # Walking in through it does: only what comes after reaches Malik.
        joined = state(doors={B1: "open"}, **{**self.where, "Malik": B1})
        after = message("Maddie", '"Malik, back me up here."', joined)
        self.assertEqual(audience(after)["Malik"], FULL)
        seen = perception.view_for([early, later, after], "Malik", user_name=USER)
        self.assertEqual([entry["speaker"] for entry in seen], ["Maddie"])
        self.assertEqual(seen[0]["segments"], after["segments"])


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
        self.assertEqual(audience(entry), {"Eric": FULL, "Bonnie": FULL, "Maddie": FULL})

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
        self.assertIn(WHISPER, self.detect('"Later," I say under my breath.')[0])
        self.assertIn(CALL, self.detect('*I shout down the hall.* "Dinner!"')[0])
        self.assertIn(CALL, self.detect('"Dinner!" I call out.')[0])
        self.assertIn(TEXT, self.detect('*I DM Taylor.* "You up?"')[0])
        self.assertIn(PHONE, self.detect('*I phone Taylor.* "Pick up."')[0])
        self.assertIn(PHONE, self.detect('*I call Taylor\'s phone.* "Pick up."')[0])
        self.assertEqual(self.detect("*A door slams somewhere.*")[1], "slam")
        self.assertEqual(self.detect("*Bonnie screams.*", who="Bonnie")[1], "scream")
        self.assertEqual(self.detect('"I could scream," Bonnie says.', who="Bonnie"), ([], ""))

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

    def test_late_arrival_does_not_know_the_start(self):
        scene = state(Eric=LIVING, Bonnie=LIVING, Maddie=LIVING, Malik=KITCHEN)
        arrived = state(Eric=LIVING, Bonnie=LIVING, Maddie=LIVING, Malik=LIVING)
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
        self.assertNotIn("Taylor", audience(message(USER, '"Dinner is almost ready."', scene)))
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
        bedroom = state(Eric=B1, Bonnie=B1, Maddie=KITCHEN)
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
        engine.verify = lambda read, messages: (read, [])
        scene = state(Eric=LIVING, Bonnie=LIVING, Maddie=LIVING, Malik=KITCHEN)
        heard = {"Bonnie": FULL, "Maddie": SAW, "Malik": HEARD, "Eric": FULL}
        base = {"actor": "Bonnie", "target": "Maddie", "type": "mocked", "matters": 1, "public": True}
        for narrated in (True, False):
            engine.verify = lambda read, messages, narrated=narrated: (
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
        self.assertEqual(SCHEMA_VERSION, 7)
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
        note = perception.hearing_note("Malik", self.manager.snapshot(), user_name=USER, places=PLACES)
        self.assertIn("elsewhere in Apartment and can't hear you talk normally", note)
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
        self.assertIsNone(manager.location_of("Bonnie"))   # a leave with no place: out of the scene, as before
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
        # Bonnie answers it. Bonnie's answer is out loud, so Maddie can follow.
        self.assertEqual([row["speaker"] for row in rows], [USER, "Bonnie", "Maddie"])
        self.assertNotIn("outside after this", self.prompt_of("Maddie"))
        self.assertIn("Eric whispers something to Bonnie.", self.prompt_of("Maddie"))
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

    def test_nobody_hears_eric_alone(self):
        self.place(Eric=KITCHEN, Bonnie=B1, Maddie=B2, Malik=LIVING, Taylor=LIBRARY)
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
