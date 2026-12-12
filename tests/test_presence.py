"""Offline tests for presence.py: place labels and presence (ROADMAP task 16,
step 2). The Dec 7 evening round was written without tests; these pin down
what it does."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

import memory  # noqa: E402
import presence  # noqa: E402
from presence import (  # noqa: E402
    ELSEWHERE, HERE, SILENT, UNAVAILABLE, UNPLACED, match_place, place_parts, resolve_place, same_place,
    tidy_label,
)
from scene_manager import SceneManager  # noqa: E402
from test_persistence import EngineTestCase  # noqa: E402

CAST = ["Bonnie", "Maddie", "Malik", "Alex"]
USER = "Eric"


def state(version=3, **people):
    """A scene state: name=location, or name=(location, participation)."""
    characters = {}
    for name in CAST + [USER]:
        value = people.get(name)
        location, participation = value if isinstance(value, tuple) else (value, "available")
        characters[name] = {"location": location, "participation": participation}
    result = {"characters": characters}
    if version:
        result["version"] = version
    return result


class PlaceLabelTests(unittest.TestCase):
    def test_normalized_spellings_match(self):
        self.assertEqual(place_parts("The Rat / Back Room"), ["rat", "back room"])
        for text in ("The Rat", "the rat.", "rat", "THE RAT!"):
            self.assertEqual(match_place(text, ["The Rat"]), "The Rat", text)
        self.assertEqual(match_place("bonnie's room", ["Bonnie’s Room"]), "Bonnie’s Room")
        self.assertEqual(match_place("Bonnie’s Room", ["bonnie's room"]), "bonnie's room")
        self.assertEqual(match_place("Salt and Lime", ["Salt & Lime"]), "Salt & Lime")
        self.assertEqual(match_place("salt & lime", ["Salt and Lime"]), "Salt and Lime")

    def test_same_place(self):
        self.assertTrue(same_place("Cobb Stadium", "Cobb Stadium / Locker Room"))
        self.assertTrue(same_place("locker room", "Cobb Stadium / Locker Room"))
        self.assertFalse(same_place("Cobb Stadium / Field", "Cobb Stadium / Locker Room"))
        self.assertFalse(same_place("", "Cobb Stadium"))

    def test_a_bare_room_finds_its_full_label(self):
        labels = ["Cobb Stadium / Locker Room", "The Rat"]
        self.assertEqual(match_place("locker room", labels), "Cobb Stadium / Locker Room")
        self.assertEqual(match_place("the locker room", labels), "Cobb Stadium / Locker Room")

    def test_a_building_finds_the_recorded_words(self):
        labels = ["Cobb Stadium / Locker Room"]
        self.assertEqual(match_place("cobb stadium", labels), "Cobb Stadium / Locker Room")
        self.assertEqual(resolve_place("cobb stadium", labels), "Cobb Stadium")

    def test_the_main_word_finds_the_place(self):
        self.assertEqual(match_place("the stadium", ["Cobb Stadium"]), "Cobb Stadium")
        self.assertEqual(match_place("stadium", ["Cobb Stadium / Locker Room"]), "Cobb Stadium")

    def test_guards_on_the_main_word(self):
        self.assertIsNone(match_place("home", ["Bonnie's Home"]))
        self.assertIsNone(match_place("the park", ["Park Street Café"]))
        self.assertIsNone(match_place("the room", ["Bonnie's Room"]))      # filler words prove nothing
        self.assertEqual(match_place("bonnie's home", ["Bonnie's Home"]), "Bonnie's Home")

    def test_two_locker_rooms_need_a_nearby_building(self):
        labels = ["Cobb Stadium / Locker Room", "Hecht Center / Locker Room"]
        self.assertEqual(match_place("locker room", labels, near="Cobb Stadium / Field"),
                         "Cobb Stadium / Locker Room")
        self.assertEqual(match_place("locker room", labels, near="Hecht Center"), "Hecht Center / Locker Room")
        self.assertIsNone(match_place("locker room", labels))
        self.assertIsNone(match_place("locker room", labels, near="The Rat"))

    def test_resolving_new_places(self):
        self.assertEqual(resolve_place("the parking lot", ["Cobb Stadium"]), "Parking Lot")
        self.assertEqual(resolve_place("Cobb Stadium / Tunnel", ["Cobb Stadium"]), "Cobb Stadium / Tunnel")
        self.assertEqual(resolve_place("cobb stadium / the tunnel", ["Cobb Stadium"]), "Cobb Stadium / Tunnel")
        self.assertEqual(resolve_place("Volta shoot", []), "Volta shoot")
        self.assertEqual(resolve_place("The Rat", []), "The Rat")
        self.assertEqual(resolve_place("the rat", ["The Rat"]), "The Rat")
        self.assertIsNone(resolve_place("  ", []))

    def test_tidy_label(self):
        self.assertEqual(tidy_label("the parking lot"), "Parking Lot")
        self.assertEqual(tidy_label("  the  bank of the river. "), "Bank of the River")
        self.assertEqual(tidy_label("The Rat"), "The Rat")
        self.assertEqual(tidy_label("apartment / kitchen"), "Apartment / Kitchen")


class PresenceTests(unittest.TestCase):
    def statuses(self, scene, focus=None):
        return {name: info["status"] for name, info in presence.presence(scene, USER, focus).items()}

    def test_each_status_in_the_users_scene(self):
        scene = state(Eric="Cafe", Bonnie="Cafe", Maddie=("Cafe", "silent"), Malik="Gym",
                      Alex=("Cafe", "unavailable"))
        self.assertEqual(self.statuses(scene), {
            "Bonnie": HERE, "Maddie": SILENT, "Malik": ELSEWHERE, "Alex": UNAVAILABLE, "Eric": HERE,
        })
        unplaced = state(Eric="Cafe", Bonnie="Cafe")
        self.assertEqual(self.statuses(unplaced)["Maddie"], UNPLACED)

    def test_what_each_status_allows(self):
        scene = state(Eric="Cafe", Bonnie="Cafe", Maddie=("Cafe", "silent"), Malik="Gym",
                      Alex=("Cafe", "unavailable"))
        seen = presence.presence(scene, USER)
        self.assertEqual({name: (info["perceives"], info["speaks"], info["callable"]) for name, info in seen.items()}, {
            "Bonnie": (True, True, True),
            "Maddie": (True, False, True),      # silent: perceives, can be called
            "Malik": (False, False, True),      # elsewhere: can be called by name
            "Alex": (False, False, False),      # asleep: nothing
            "Eric": (True, True, True),
        })
        self.assertEqual(presence.perceivers(scene, USER), ["Bonnie", "Maddie", "Eric"])

    def test_off_screen_nobody_can_be_called(self):
        scene = state(Eric="Cafe", Bonnie="Gym", Maddie=("Gym", "silent"), Malik="Gym", Alex=None)
        seen = presence.presence(scene, USER, focus_location="Gym")
        self.assertEqual({name: info["status"] for name, info in seen.items()}, {
            "Bonnie": HERE, "Maddie": SILENT, "Malik": HERE, "Alex": UNPLACED, "Eric": ELSEWHERE,
        })
        self.assertEqual([name for name, info in seen.items() if info["callable"]], ["Bonnie", "Malik"])
        self.assertEqual(presence.perceivers(scene, USER, "Gym"), ["Bonnie", "Maddie", "Malik"])

    def test_everyone_is_together_before_the_user_is_placed(self):
        scene = state(Bonnie="Gym", Maddie=None, Alex=(None, "unavailable"))
        self.assertEqual(self.statuses(scene), {
            "Bonnie": HERE, "Maddie": HERE, "Malik": HERE, "Alex": UNAVAILABLE, "Eric": HERE,
        })

    def test_old_snapshot_without_version(self):
        scene = state(version=None, Eric="Cafe", Bonnie=None, Malik="Gym")
        self.assertEqual(self.statuses(scene)["Bonnie"], HERE)       # no location meant "with the user"
        self.assertEqual(self.statuses(scene)["Malik"], ELSEWHERE)
        self.assertEqual(self.statuses(state(version=2, Eric="Cafe"))["Bonnie"], UNPLACED)

    def test_rooms_count_as_the_building_by_default(self):
        scene = state(Eric="Cobb Stadium / Locker Room", Bonnie="Cobb Stadium", Maddie="Locker Room")
        statuses = self.statuses(scene)
        self.assertEqual((statuses["Bonnie"], statuses["Maddie"]), (HERE, HERE))


class SceneManagerPresenceTests(unittest.TestCase):
    def manager(self, snapshot):
        manager = SceneManager(CAST, USER)
        manager.restore(snapshot)
        return manager

    def test_eligible_and_addressable_lists(self):
        manager = self.manager(state(Eric="Cafe", Bonnie="Cafe", Maddie=("Cafe", "silent"), Malik="Gym",
                                     Alex=("Cafe", "unavailable")))
        self.assertEqual(manager.eligible_characters(), (["Bonnie"], ["Bonnie", "Maddie", "Malik"]))
        self.assertEqual(manager.eligible_characters("Gym"), (["Malik"], ["Malik"]))
        self.assertEqual(manager.perceivers(), ["Bonnie", "Maddie", "Eric"])

    def test_unplaced_characters_can_be_called(self):
        manager = self.manager(state(Eric="Cafe", Bonnie="Cafe"))
        eligible, addressable = manager.eligible_characters()
        self.assertEqual(eligible, ["Bonnie"])
        self.assertEqual(addressable, ["Bonnie", "Maddie", "Malik", "Alex"])

    def test_before_the_user_is_placed_everyone_speaks(self):
        manager = self.manager(state(Alex=(None, "unavailable")))
        self.assertEqual(manager.eligible_characters(), (["Bonnie", "Maddie", "Malik"],) * 2)

    def test_a_building_alone_is_another_room_in_new_threads(self):
        """Version 3 (rooms): "Cobb Stadium" alone means the room is unknown,
        so that person isn't in the locker room scene. Version 2 threads keep
        the building as one place."""
        places = dict(Eric="Cobb Stadium / Locker Room", Bonnie="Cobb Stadium", Maddie="Cobb Stadium / Locker Room")
        new = self.manager({**state(**places), "rooms": {}})
        self.assertEqual(new.eligible_characters()[0], ["Maddie"])
        self.assertIn("Bonnie", new.eligible_characters()[1])      # can still be called
        old = self.manager(state(version=2, **places))
        self.assertEqual(old.eligible_characters()[0], ["Bonnie", "Maddie"])

    def test_match_location_uses_every_recorded_label(self):
        manager = self.manager(state(Eric="Cobb Stadium", Bonnie="Cobb Stadium / Locker Room", Malik="The Rat"))
        self.assertEqual(manager.match_location("the locker room"), "Cobb Stadium / Locker Room")
        self.assertEqual(manager.match_location("stadium"), "Cobb Stadium")
        self.assertEqual(manager.match_location("rat"), "The Rat")
        self.assertIsNone(manager.match_location("the park"))
        self.assertEqual(manager.resolve_location("the parking lot"), "Parking Lot")
        self.assertEqual(manager.resolve_location("cobb stadium / the tunnel"), "Cobb Stadium / Tunnel")

    def test_present_at_matches_presence(self):
        scene = state(Eric="Cafe", Bonnie="Cafe", Maddie=("Cafe", "silent"), Malik="Gym",
                      Alex=("Cafe", "unavailable"))
        self.assertEqual(memory.present_at(scene, None, USER, same_place), ["Eric", "Bonnie", "Maddie"])
        self.assertEqual(memory.present_at(scene, "Gym", USER, same_place), ["Malik"])
        self.assertEqual(memory.present_at(state(version=None, Eric="Cafe"), None, USER, same_place),
                         ["Eric", "Bonnie", "Maddie", "Malik", "Alex"])


class ContinuePlaceTests(EngineTestCase):
    def test_continue_stadium_finds_cobb_stadium(self):
        self.conv.scene_manager.state["characters"]["Eric"]["location"] = "Cafe"
        self.conv.scene_manager.state["characters"]["Alex"]["location"] = "Cobb Stadium"
        self.conv.scene_manager.state["characters"]["Jordan"]["location"] = "Cobb Stadium / Locker Room"
        self.assertEqual(self.conv._resolve_focus_location("stadium"), "Cobb Stadium")
        self.assertEqual(self.conv._resolve_focus_location("the locker room"), "Cobb Stadium / Locker Room")
        with self.assertRaises(ValueError):
            self.conv._resolve_focus_location("the park")


if __name__ == "__main__":
    unittest.main()
