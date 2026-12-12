"""Offline tests for Eric's car and hotel ask (Dec 10).

The car (car_seats.py): seats in rows, set by Python from the words;
"*X decides where to sit*" invites a choice from the free seats; touching
only within a row. The hotel (the Miami Beach EDITION in places.json): the
default for any hotel; past the room you're in, only a shout or a text
reaches anyone, and eavesdropping works only from the hallway at the door.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import car_seats  # noqa: E402
import perception  # noqa: E402
from perception import FULL, HEARD  # noqa: E402
from places import Places  # noqa: E402
from reply_cleanup import parse_segments  # noqa: E402
from story_pack import STORIES_DIR, load_places  # noqa: E402
from test_persistence import EngineTestCase  # noqa: E402
from scene_manager import SceneManager  # noqa: E402
from test_scene_events import PITCH_PLACES, USER, _Harness, event  # noqa: E402

MUSTANG = "Bonnie's Mustang"
EDITION = "The Miami Beach EDITION"
SUITE, PENTHOUSE = f"{EDITION} / Oceanfront Suite", f"{EDITION} / Penthouse"
HALL, LOBBY, DESK = f"{EDITION} / Hallway", f"{EDITION} / Lobby", f"{EDITION} / Check-In Desk"
PEOPLE = ["Bonnie", "Maddie", "Malik", "Eric"]
PLACES = Places(load_places(STORIES_DIR / "pitch_rivals", {name.casefold(): name for name in PEOPLE}))


class SeatWordsTests(unittest.TestCase):
    def test_where_the_words_put_someone(self):
        for text, wanted in [
            ("Bonnie takes the wheel.", "driver"),
            ("Eric drives Bonnie to practice.", "driver"),
            ("Maddie slides into the passenger seat.", "front"),
            ("Maddie calls shotgun and climbs in.", "front"),
            ("I slide into the back.", "back"),
            ("Malik folds himself into the back seat, behind the driver.", "back left"),
            ("Bonnie sits behind the passenger seat.", "back right"),
        ]:
            self.assertIn(wanted, [found for _, found in car_seats.wanted_in(text)], text)
        self.assertEqual(car_seats.wanted_in("Maddie stares at the back seat."), [])
        self.assertEqual(car_seats.said_seat("Shotgun! Obviously."), "front")
        self.assertEqual(car_seats.said_seat("I'll take the back, whatever."), "back")

    def test_free_seats(self):
        rows = car_seats.DEFAULT_SEATS
        self.assertEqual(car_seats.free_seat("back", rows, set()), "back left")
        self.assertEqual(car_seats.free_seat("back", rows, {"back left", "back right"}), "back middle")
        self.assertEqual(car_seats.free_seat("front", rows, {"driver"}), "passenger")
        self.assertIsNone(car_seats.free_seat("front", rows, {"driver", "passenger"}))
        self.assertEqual(car_seats.layout(MUSTANG, PLACES),
                         {"front": ["driver", "passenger"], "back": ["back left", "back right"]})
        self.assertEqual(car_seats.layout("Eric's Car"), car_seats.DEFAULT_SEATS)
        self.assertIsNone(car_seats.layout("Pike House / Kitchen", PLACES))


class _PitchScene(_Harness, unittest.TestCase):
    """The scene manager with Pitch Rivals' places.json."""

    def setUp(self):
        self.manager = SceneManager(["Bonnie", "Maddie", "Malik"], USER, places=PITCH_PLACES,
                                    pronouns={"Bonnie": "she/her", "Maddie": "she/her", "Malik": "he/him",
                                              "Eric": "he/him"})
        self.calls = []


class SeatingTests(_PitchScene):
    """The scene manager seats people from the words (Bonnie's Mustang, from
    the Pitch Rivals places file)."""

    def test_who_sits_where(self):
        self.place(Eric=MUSTANG, Bonnie=MUSTANG, Maddie=MUSTANG)
        self.says(USER, "*Bonnie takes the wheel. I slide into the back.*", [])
        self.says("Maddie", "*Maddie climbs in and buckles up.* \"Shotgun, obviously.\"", [])
        self.assertEqual(self.manager.seating(MUSTANG), {"Bonnie": "driver", "Eric": "back left", "Maddie": "passenger"})
        self.assertEqual(self.manager.rows_in_car(MUSTANG), {"Bonnie": "front", "Eric": "back", "Maddie": "front"})
        scene = self.manager.describe_for("Maddie")
        self.assertIn("IN THE CAR (Bonnie's Mustang):", scene)
        self.assertIn("- front row: driver's seat: Bonnie; passenger seat: Maddie", scene)
        self.assertIn("Only people in the same row can touch each other", scene)
        # The front row is full: "in the front" doesn't move anyone; and a
        # bag tossed into the back isn't Maddie moving.
        self.says("Maddie", "*Maddie tosses her bag into the back and stays in the front.*", [])
        self.assertEqual(self.manager.seating(MUSTANG)["Maddie"], "passenger")
        # Out of the car, out of the seat.
        self.says("Maddie", "*Maddie gets out and walks to Cobb.*",
                  [event("Maddie", "leave", "Cobb Stadium", ["Maddie"], "Maddie gets out and walks to Cobb")])
        self.assertNotIn("Maddie", self.manager.seating(MUSTANG))
        self.assertNotIn("seat", self.manager.state["characters"]["Maddie"])

    def test_next_to_someone(self):
        self.place(Eric=MUSTANG, Bonnie=MUSTANG, Malik=MUSTANG)
        self.says(USER, "*Bonnie drives. I sit in the back.*", [])
        self.says("Malik", "*Malik climbs in next to Eric.*", [])
        self.assertEqual(self.manager.seating(MUSTANG)["Malik"], "back right")


class ReachTests(unittest.TestCase):
    NAMES = {"Bonnie": [], "Maddie": [], "Malik": [], "Eric": []}
    ROWS = {"Bonnie": "front", "Maddie": "front", "Eric": "back"}

    def find(self, text, speaker="Maddie"):
        return car_seats.find_reach(parse_segments(text), speaker, self.ROWS, self.NAMES)

    def test_touch_across_rows_is_caught(self):
        self.assertEqual(self.find("*Maddie reaches back and squeezes Eric's knee.*"),
                         [("Maddie reaches back and squeezes Eric's knee.", "Maddie", "Eric")])
        self.assertEqual([found[1:] for found in self.find("*She leans against Eric.*")], [("Maddie", "Eric")])

    def test_same_row_and_no_touch_pass(self):
        self.assertEqual(self.find("*Maddie squeezes Bonnie's hand.*"), [])
        self.assertEqual(self.find("*Maddie takes a sip and glances at Eric in the mirror.*"), [])
        self.assertEqual(self.find("*Maddie holds her phone up so Eric can see.*"), [])
        self.assertEqual(self.find('"Eric, don\'t touch anything."'), [])
        # Live, dec10m: a line about not touching is not a touch.
        self.assertEqual(self.find("*Maddie leans back so she isn't touching Eric.*"), [])


class ComesBackTests(_PitchScene):
    """Error 90 (live, dec10j): "*Maddie comes back to the couch.* Maddie, …"
    reached her as a call into the kitchen."""
    ROOM, KITCHEN = "Eric's Apartment / Living Room", "Eric's Apartment / Kitchen"

    def back(self, text, events=()):
        self.place(Eric=self.ROOM, Bonnie=self.ROOM, Maddie=self.KITCHEN)
        self.says(USER, text, list(events))
        return self.where("Maddie")

    def test_back_where_the_user_is(self):
        for text in ("*Maddie comes back to the couch.* Maddie, has Priya said anything?", "*Maddie returns.*",
                     "*Maddie comes back with two sodas.*", "*Maddie walks back to the couch.*",
                     "*Maddie rejoins us.*", "*Maddie heads back to the living room.*",
                     "*A minute later Maddie comes back.*", "*Maddie comes back over to Bonnie.*"):
            self.assertEqual(self.back(text), self.ROOM, text)
        self.assertEqual(self.back("*Maddie comes back to the couch.*",
                                   [event("Maddie", "arrive", "couch", ["Maddie"], "comes back to the couch")]), self.ROOM)

    def test_somewhere_else_or_not_yet(self):
        for text in ("*Maddie walks back to the fridge.*", "*Maddie doesn't come back.*",
                     "*I wait until Maddie comes back.*", "*Maddie goes back to her desk.*", "*Maddie steps back.*",
                     "*Maddie comes back to the kitchen.*"):
            self.assertEqual(self.back(text), self.KITCHEN, text)

    def test_the_words_after_it_are_heard_in_the_room(self):
        self.place(Eric=self.ROOM, Bonnie=self.ROOM, Maddie=self.KITCHEN)
        before = self.manager.snapshot()
        text = "*Maddie comes back to the couch.* Maddie, has Priya said anything?"
        self.says(USER, text, [])
        record = perception.perceive({"speaker": USER, "segments": parse_segments(text)}, self.manager.snapshot(),
                                     user_name=USER, before=before, places=PLACES)
        self.assertEqual((record["delivery"], record["audience"]["Maddie"]), ("normal", FULL))


class EngineCarTests(EngineTestCase):
    CAR = "Jordan's Car"

    def setUp(self):
        super().setUp()
        self.models.scene_updates["We get in"] = [
            {"character": n, "location": self.CAR} for n in ("Eric", "Jordan", "Taylor")]
        self.say("*We get in Jordan's car. Jordan takes the wheel and Taylor slides into the back.*", "Jordan")
        self.assertEqual(self.conv.scene_manager.seating(self.CAR), {"Eric": None, "Jordan": "driver",
                                                                  "Taylor": "back left"})

    def test_a_touch_across_rows_is_regenerated(self):
        self.models.scripted["Jordan"] = ['*Jordan reaches back and squeezes Taylor\'s knee.* "Hey."',
                                          '*Jordan glances at Taylor in the mirror.* "Hey."']
        # A medium turn keeps two narration beats ("*Jordan nods.*" is the fake model's own).
        self.say("How's everyone doing?", {"next_speaker": "Jordan", "intensity": "medium"})
        [found] = [e for e in self.events if e["type"] == "reach"]
        self.assertEqual((found["pairs"], found["action"]), (["Jordan and Taylor"], "retried"))
        prompt = self.models.turn_prompts[-1][1]
        self.assertIn("In the car, it had people in different rows touch:", prompt)
        self.assertIn("IN THE CAR (Jordan's Car):", prompt)
        jordan = [e for e in self.conv.history if e["speaker"] == "Jordan"][-1]
        self.assertIn("mirror", " ".join(s["text"] for s in jordan["segments"]))

    def test_deciding_where_to_sit_offers_the_free_seats(self):
        self.say("*I decide to ride in the car too. Eric gets in.* *Taylor decides where to sit.*", "Jordan")
        prompt = next(p for _, p, _ in reversed(self.models.turn_prompts) if "Write Taylor's next turn" in p)
        self.assertIn("CHOICE: Taylor has been asked to make a choice", prompt)
        self.assertIn("The free seats: passenger (front row)", prompt)
        self.assertNotIn("driver (front row)", prompt)


class HotelTests(unittest.TestCase):
    def test_the_edition_is_the_default_hotel(self):
        for text in ("the hotel", "a hotel", "hotel", "our hotel"):
            self.assertEqual(PLACES.canonical(text), EDITION, text)
        # Already at another hotel, "the hotel" is that one.
        self.assertEqual(PLACES.canonical("the hotel", near="Durham Team Hotel / Hotel Lobby"), "Durham Team Hotel")
        for text, label in (("the front desk", DESK), ("the penthouse", PENTHOUSE), ("the lobby", LOBBY),
                            ("the hallway", HALL), ("the suite", SUITE), ("the elevator", f"{EDITION} / Elevator")):
            self.assertEqual(PLACES.canonical(text, near=LOBBY), label, text)
        self.assertEqual(PLACES.rooms_of(EDITION), [DESK, LOBBY, f"{EDITION} / Elevator", HALL, SUITE, PENTHOUSE])

    def hears(self, text, speaker, where, listening=None, listener="Maddie"):
        people = {name: {"location": where.get(name), "participation": "available"} for name in PEOPLE}
        for name, room in (listening or {}).items():
            people[name]["listening"] = room
        scene = {"version": 3, "characters": people, "rooms": {}}
        entry = {"speaker": speaker, "segments": parse_segments(text), "message_type": "character",
                 "focus_location": None, "scene_state": scene}
        record = perception.perceive(entry, scene, user_name="Eric", history=[], places=PLACES)
        return record["audience"].get(listener)

    def test_rooms_apart_hear_nothing_but_a_shout_or_a_text(self):
        where = {"Bonnie": SUITE, "Maddie": LOBBY, "Eric": SUITE}
        self.assertIsNone(self.hears('"Did you see her face?"', "Bonnie", where))
        self.assertEqual(self.hears('*Bonnie shouts.* "MADDIE, GET UP HERE!"', "Bonnie", where), HEARD)
        self.assertEqual(self.hears('*Bonnie texts Maddie.* "Get up here."', "Bonnie", where), HEARD)
        # The lobby and the front desk are rooms apart too; the elevator is one room.
        self.assertIsNone(self.hears('"Room 1204, please."', "Bonnie", {"Bonnie": DESK, "Maddie": LOBBY, "Eric": DESK}))
        lift = f"{EDITION} / Elevator"
        self.assertEqual(self.hears('"Twelve, please."', "Bonnie", {"Bonnie": lift, "Maddie": lift, "Eric": lift}), FULL)

    def test_eavesdropping_only_from_the_hallway(self):
        self.assertEqual(self.hears('"Did you see her face?"', "Bonnie", {"Bonnie": SUITE, "Maddie": HALL, "Eric": SUITE},
                                    listening={"Maddie": SUITE}), HEARD)
        self.assertIsNone(self.hears('"Did you see her face?"', "Bonnie", {"Bonnie": SUITE, "Maddie": LOBBY, "Eric": SUITE},
                                     listening={"Maddie": SUITE}))


class HotelArrivalTests(_PitchScene):
    def test_at_a_hotel_puts_them_at_the_edition(self):
        """Live, dec10m: "are at a hotel ... checking in at the front desk" came
        back as present "here" and left everyone in the car."""
        self.place(Eric=MUSTANG, Bonnie=MUSTANG, Maddie=MUSTANG)
        quote = "Eric, Bonnie and Maddie are at a hotel"
        self.says(USER, "*That night, Eric, Bonnie and Maddie are at a hotel for the team gala, "
                        "checking in at the front desk.*",
                  [event(name, "present", "here", [name], quote) for name in ("Eric", "Bonnie", "Maddie")])
        self.assertEqual([self.where(n) for n in ("Eric", "Bonnie", "Maddie")], [DESK] * 3)
        self.assertNotIn("Maddie", self.manager.seating(MUSTANG))

    def test_other_ways_of_getting_to_the_hotel(self):
        """Error 94, other words for it: the room named with the hotel, or
        right after "hotel"."""
        everyone = ["Eric", "Bonnie", "Maddie"]
        for text, who, kind, place, quote, room in (
            ("*We pull up at the hotel and check in at the front desk.*", "We", "arrive", "the hotel",
             "We pull up at the hotel", DESK),
            ("*Eric, Bonnie and Maddie walk into the hotel lobby.*", "Eric, Bonnie and Maddie", "arrive",
             "hotel lobby", "walk into the hotel lobby", LOBBY),
            ("*Eric, Bonnie and Maddie are in a hotel lobby.*", "Eric, Bonnie and Maddie", "present", "here",
             "are in a hotel lobby", LOBBY),
            ("*We get to the hotel.*", "We", "arrive", "hotel", "We get to the hotel", EDITION),
            ("*Later, the three of us check into a hotel downtown.*", "the three of us", "arrive", None,
             "the three of us check into a hotel", EDITION),
        ):
            self.place(Eric=MUSTANG, Bonnie=MUSTANG, Maddie=MUSTANG)
            self.says(USER, text, [event(who, kind, place, everyone, quote)])
            self.assertEqual([self.where(n) for n in everyone], [room] * 3, text)


    def test_at_a_hotel_when_the_model_misses_people(self):
        """Error 94: the reading names only some of them, or nobody."""
        text = ("*That night, Eric, Bonnie and Maddie are at a hotel for the team gala, "
                "checking in at the front desk.*")
        quote = "Eric, Bonnie and Maddie are at a hotel"
        for events in ([], [event("Eric", "present", "here", ["Eric"], quote)],
                       [event(name, "present", "here", [name], "checking in at the front desk")
                        for name in ("Eric", "Bonnie", "Maddie")]):
            self.place(Eric=MUSTANG, Bonnie=MUSTANG, Maddie=MUSTANG)
            self.says(USER, text, events)
            self.assertEqual([self.where(n) for n in ("Eric", "Bonnie", "Maddie")], [DESK] * 3, events)
        for text in ("*We check into a hotel.*", "*We pull up to a hotel.*"):
            self.place(Eric=MUSTANG, Bonnie=MUSTANG, Maddie=MUSTANG)
            self.says(USER, text, [])
            self.assertEqual([self.where(n) for n in ("Eric", "Bonnie", "Maddie")], [EDITION] * 3, text)

    def test_talk_of_a_hotel_moves_nobody(self):
        for text in ("*We aren't at a hotel yet.*", "*Bonnie wishes she were at a hotel.*",
                     "*I wonder if we are at a hotel.*"):
            self.place(Eric=MUSTANG, Bonnie=MUSTANG, Maddie=MUSTANG)
            self.says(USER, text, [])
            self.assertEqual([self.where(n) for n in ("Eric", "Bonnie", "Maddie")], [MUSTANG] * 3, text)

    def test_up_to_the_suite_and_listening_at_its_door(self):
        """Live, dec10n: "take the elevator up to the suite" moved nobody,
        "stop at the suite door to listen" wasn't listening, and "strides
        toward the concierge" made a place called "Concierge"."""
        self.place(Eric=DESK, Bonnie=DESK, Maddie=DESK)
        self.says(USER, "*Bonnie and Maddie take the elevator up to the suite. I stay at the front desk.*",
                  [event("Bonnie and Maddie", "leave", None, ["Bonnie", "Maddie"], "take the elevator up to the suite"),
                   event("I", "present", "here", ["Eric"], "I stay at the front desk")])
        self.assertEqual([self.where(n) for n in ("Eric", "Bonnie", "Maddie")], [DESK, SUITE, SUITE])
        self.says(USER, "*I ride the elevator up, walk down the hallway and stop at the suite door to listen.*", [])
        info = self.manager.state["characters"]["Eric"]
        self.assertEqual((info["location"], info.get("listening")), (HALL, SUITE))
        self.place(Bonnie=LOBBY)
        self.says("Bonnie", "*Bonnie strides toward the concierge, ignoring the line.*",
                  [event("Bonnie", "leave", None, ["Bonnie"], "Bonnie strides toward the concierge")])
        self.assertEqual(self.where("Bonnie"), LOBBY)


class HotelListeningTests(_PitchScene):
    def test_listening_at_the_suite_door_puts_her_in_the_hallway(self):
        self.place(Eric=SUITE, Bonnie=SUITE, Maddie=HALL)
        self.says("Maddie", "*Maddie presses her ear to the suite door and listens.*", [])
        info = self.manager.state["characters"]["Maddie"]
        self.assertEqual((info["location"], info.get("listening")), (HALL, SUITE))

    def test_no_listening_through_the_walls_from_the_lobby(self):
        self.place(Eric=SUITE, Bonnie=SUITE, Maddie=LOBBY)
        self.says("Maddie", "*Maddie listens for Bonnie's voice from the lobby.*", [])
        self.assertNotIn("listening", self.manager.state["characters"]["Maddie"])


if __name__ == "__main__":
    unittest.main()
