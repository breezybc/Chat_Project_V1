"""Offline tests for the one check every new place goes through
(scene_manager.SceneManager.sensible_place; Eric, Dec 10: "The main issue is
creating a new place that does not make sense").

The places come from the live runs: every place a saved scene state held
that the story's places file doesn't have (24 databases, Dec 7-10).
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from scene_manager import SceneManager  # noqa: E402
import test_scene_events  # noqa: E402
from test_scene_events import NAMES, PITCH_PLACES, PRONOUNS, USER, event, narr  # noqa: E402


class _Harness(unittest.TestCase):
    """SceneEventTests' helpers, without its tests."""

    setUp = test_scene_events.SceneEventTests.setUp
    place = test_scene_events.SceneEventTests.place
    run_message = test_scene_events.SceneEventTests.run_message
    where = test_scene_events.SceneEventTests.where

PITCH = ["Bonnie", "Maddie", "Malik"]
PITCH_PRONOUNS = {"Bonnie": "she/her", "Maddie": "she/her", "Malik": "he/him", "Eric": "he/him"}


class SensiblePlaceTests(unittest.TestCase):
    def setUp(self):
        self.manager = SceneManager(NAMES, USER, pronouns=PRONOUNS)

    def test_the_places_the_live_runs_made_up(self):
        for label, why in [
            ("Scrimmage", "an event"),                  # error 59, dec10b
            ("Small-Sided Game", "an event"),           # dec9a
            ("Home Opener", "an event"),                # dec9a
            ("Volta shoot", "an event"),                # dec9a
            ("Trivia Night", "an event"),
            ("Kitchen Exit", "a spot"),                 # error 85, dec10h
            ("Open Kitchen Door", "a spot"),            # error 75, dec10e
            ("Pike House / Kitchen Door", "a spot"),
            ("Bar Stool", "a spot"),
            ("Defender", "a person"),                   # error 99, dec10r
            ("Concierge", "a person"),                  # error 97, dec10n
            ("Nervous-Looking Freshman", "a person"),
        ]:
            place, reason = self.manager.sensible_place(label)
            self.assertIsNone(place, label)
            self.assertTrue(reason.startswith(why), (label, reason))

    def test_words_tagged_onto_a_name_are_cut(self):
        # Error 71, dec10d: "walks to the balcony overlooking Biscayne Bay".
        self.assertEqual(self.manager.sensible_place("Balcony Overlooking"), ("Balcony", None))
        self.assertEqual(self.manager.sensible_place("Apartment / Balcony Overlooking"), ("Apartment / Balcony", None))

    def test_real_places_pass(self):
        for label in ("Equipment Shed", "Outside", "Parking Lot", "Library", "Student Center", "Training Room",
                      "Film Room", "Apartment / Kitchen", "Hotel Room", "Upper East Side", "Third Floor",
                      "Game Room", "Party Bus"):
            self.assertEqual(self.manager.sensible_place(label), (label, None), label)

    def test_places_on_record_pass_as_they_are(self):
        manager = SceneManager(PITCH, USER, places=PITCH_PLACES, pronouns=PITCH_PRONOUNS)
        # "Desk" is a spot, but the EDITION's Check-In Desk is in the places file.
        desk = "The Miami Beach EDITION / Check-In Desk"
        self.assertEqual(manager.sensible_place(desk), (desk, None))
        manager.place("Malik", "Bench")      # where someone already is
        self.assertEqual(manager.sensible_place("Bench"), ("Bench", None))


class NoPlaceMadeUpTests(_Harness):
    """Through the scene manager: however the words or the scene call name
    a place, a made-up one isn't created, and the person stays put."""

    def test_the_scene_call_naming_a_spot_an_event_or_a_person(self):
        self.place(Eric="Cafe", Alex="Cafe", Jordan="Cafe", Taylor="Cafe")
        for place, quote in (("Kitchen Exit", "Alex turns toward the kitchen exit"),
                             ("Open Kitchen Door", "Alex stands by the open kitchen door"),
                             ("Concierge", "Alex strides toward the concierge"),
                             ("Scrimmage", "Alex heads off to the scrimmage")):
            self.run_message("Alex", [narr(f"{quote}.")], [event("Alex", "arrive", place, ["Alex"], quote)])
            self.assertEqual(self.where("Alex"), "Cafe", place)
        self.assertTrue(any("stays put" in note for note in self.manager.room_changes))
        # A real new place still works.
        self.run_message("Alex", [narr("Alex walks to the library.")],
                         [event("Alex", "arrive", "Library", ["Alex"], "Alex walks to the library")])
        self.assertEqual(self.where("Alex"), "Library")

    def test_the_balcony_overlooking_the_bay(self):
        self.place(Eric="Apartment / Living Room", Jordan="Apartment / Living Room")
        self.run_message("Jordan", [narr("Jordan walks to the balcony overlooking Biscayne Bay.")],
                         [event("Jordan", "arrive", "Balcony Overlooking", ["Jordan"], "walks to the balcony")])
        self.assertIn(self.where("Jordan"), ("Apartment / Balcony", "Balcony"))

    def test_an_event_header_after_a_time_skip(self):
        """Error 59: "*Friday, the scrimmage.*" made a place called
        "Scrimmage". With the places file, an event is where it's held."""
        self.manager = SceneManager(PITCH, USER, places=PITCH_PLACES, pronouns=PITCH_PRONOUNS)
        self.place(Eric="Eric's Apartment", Bonnie="Eric's Apartment", Maddie="Eric's Apartment")
        self.run_message("Eric", [narr("Friday, the scrimmage. Coach puts Bonnie and Maddie on one side.")], [])
        self.assertEqual([self.where(n) for n in ("Eric", "Bonnie", "Maddie")], ["Cobb Stadium"] * 3)
        self.run_message("Eric", [narr("Tuesday, the trivia night. Bonnie and Maddie are already at the big table.")], [])
        self.assertEqual(self.where("Eric"), "The Rat")
        # An event the file doesn't hold: the scene stays where Eric is.
        self.run_message("Eric", [narr("Monday, the Volta shoot. The brand wants a joint skills video.")], [])
        self.assertEqual(self.where("Eric"), "The Rat")

    def test_a_header_with_a_room_and_a_chair_someone_left(self):
        """Live, dec10u: "the empty chair Malik left" in a header brought
        Malik in, and Bonnie walking to the balcony stayed at the building."""
        self.manager = SceneManager(PITCH, USER, places=PITCH_PLACES, pronouns=PITCH_PRONOUNS)
        self.place(Eric="The Rat", Bonnie="The Rat", Maddie="The Rat", Malik="Pike House / Malik's Room")
        self.run_message("Eric", [narr("The next evening, at Eric's apartment. Bonnie walks to the balcony overlooking "
                                       "Biscayne Bay; Maddie takes the empty chair Malik left by the window.")], [])
        self.assertEqual(self.where("Bonnie"), "Eric's Apartment / Balcony")
        self.assertEqual(self.where("Maddie"), "Eric's Apartment")
        self.assertEqual(self.where("Eric"), "Eric's Apartment")    # live, dec10v: not onto the balcony with Bonnie
        self.assertEqual(self.where("Malik"), "Pike House / Malik's Room")


if __name__ == "__main__":
    unittest.main()
