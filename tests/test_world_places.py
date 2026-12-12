"""Offline tests for the world lore (Phase 4.5, ROADMAP task 11, Dec 8):
Pitch Rivals' places.json, rooms sharing a name in different buildings,
owners' homes, and the SETTING section of the turn prompts (setting.py).

Eric's ask (Dec 8, 4:03 PM): his apartment and the Pike frat house laid out
clearly enough for detailed scenes between the characters; the rest of the
places are whatever helps the story. No model calls.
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
import setting  # noqa: E402
import time_skip  # noqa: E402
from perception import CLOSED, HEARD, OPEN  # noqa: E402
from places import Places  # noqa: E402
from length_profiles import build_profile  # noqa: E402
from prompts import build_turn_prompt  # noqa: E402
from reply_cleanup import parse_segments  # noqa: E402
from scene_manager import SceneManager  # noqa: E402
from story_pack import StoryPackError, load_pack, load_places  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "stories" / "pitch_rivals"
USER = "Eric"
CAST = ["Bonnie", "Maddie", "Malik"]
PRONOUNS = {"Bonnie": "she/her", "Maddie": "she/her", "Malik": "he/him", "Eric": "he/him"}

APT = "Eric's Apartment"
HALL, LIVING, KITCHEN = f"{APT} / Hallway", f"{APT} / Living Room", f"{APT} / Kitchen"
ERICS_ROOM, SPARE, BATH, BALCONY = f"{APT} / Eric's Room", f"{APT} / Spare Room", f"{APT} / Bathroom", \
    f"{APT} / Balcony"
PIKE = "Pike House"
MALIKS_PIKE_ROOM, UPSTAIRS = f"{PIKE} / Malik's Room", f"{PIKE} / Upstairs Hallway"


def load_file(data, people=None, warnings=None):
    with tempfile.TemporaryDirectory() as folder:
        Path(folder, "places.json").write_text(json.dumps(data), encoding="utf-8")
        return load_places(folder, people, warnings)


PACK_DATA = load_pack(PACK)
PLACES = Places(PACK_DATA["settings"]["places"])


class PitchRivalsPlacesTests(unittest.TestCase):
    """The pack's own places.json."""

    def test_loads_cleanly(self):
        self.assertEqual(PACK_DATA["warnings"], [])
        raw = json.loads((PACK / "places.json").read_text(encoding="utf-8"))["places"]
        self.assertEqual(len(PLACES.entries), len(raw))
        people = {name.casefold() for name in [*CAST, USER]}
        for entry in PLACES.entries:
            with self.subTest(place=entry["label"]):
                self.assertTrue(entry.get("summary"), "every place has a summary for the prompts")
                if entry.get("owner"):
                    self.assertIn(entry["owner"].casefold(), people)

    def test_erics_apartment_is_laid_out_room_by_room(self):
        self.assertEqual(PLACES.rooms_of(APT), [HALL, LIVING, KITCHEN, ERICS_ROOM, SPARE, BATH, BALCONY])
        doors = {room: PLACES.door_default(room) for room in PLACES.rooms_of(APT)}
        self.assertEqual(doors, {HALL: None, LIVING: None, KITCHEN: None, ERICS_ROOM: "open",
                                 SPARE: "closed", BATH: "closed", BALCONY: "closed"})
        self.assertEqual(PLACES.entry(APT)["owner"], "Eric")
        self.assertEqual(PLACES.entry(ERICS_ROOM)["owner"], "Eric")
        self.assertTrue(perception.in_home(KITCHEN, PLACES))

    def test_the_pike_house_is_laid_out_room_by_room(self):
        rooms = [perception.room_name(room) for room in PLACES.rooms_of(PIKE)]
        self.assertEqual(rooms, ["Front Porch", "Great Room", "Kitchen", "Backyard", "Chapter Room",
                                 "Upstairs Hallway", "Malik's Room", "Upstairs Bathroom"])
        self.assertEqual(PLACES.door_default(MALIKS_PIKE_ROOM), "closed")
        self.assertEqual(PLACES.door_default(f"{PIKE} / Chapter Room"), "closed")
        self.assertEqual(PLACES.entry(MALIKS_PIKE_ROOM)["owner"], "Malik")
        self.assertTrue(perception.in_home(f"{PIKE} / Great Room", PLACES))
        self.assertIn(PLACES.entry(PIKE)["kind"], time_skip.NIGHTLIFE_KINDS)

    def test_venues_have_no_rooms_and_are_not_homes(self):
        for venue in ("Cobb Stadium", "The Rat", "Lake Osceola"):
            with self.subTest(venue=venue):
                self.assertEqual(PLACES.rooms_of(venue), [])
                self.assertFalse(perception.in_home(venue, PLACES))
        self.assertFalse(perception.in_home("Hecht Athletic Center / Training Room", PLACES))
        self.assertFalse(perception.in_home("Durham Team Hotel / Captains' Room", PLACES))

    def test_names_people_will_use(self):
        cases = [
            (("my apartment",), {"speaker": "Eric"}, APT),
            (("Malik's place",), {}, "Malik's Apartment"),
            (("my place",), {"speaker": "Bonnie"}, "Bonnie's Apartment"),     # not her Mustang
            (("the spare room",), {}, SPARE),
            (("the hall",), {"near": KITCHEN}, HALL),
            (("the kitchen",), {"near": LIVING}, KITCHEN),
            (("the kitchen",), {"near": f"{PIKE} / Great Room"}, f"{PIKE} / Kitchen"),
            (("the bathroom",), {"near": f"{PIKE} / Kitchen"}, f"{PIKE} / Upstairs Bathroom"),
            (("my room",), {"speaker": "Malik", "near": f"{PIKE} / Kitchen"}, MALIKS_PIKE_ROOM),
            (("my room",), {"speaker": "Malik"}, "Malik's Apartment / Malik's Bedroom"),
            (("my room",), {"speaker": "Malik", "near": "Cobb Stadium"}, "Malik's Apartment / Malik's Bedroom"),
            (("my dorm",), {"speaker": "Maddie"}, "Lakeside Village / Maddie's Room"),
            (("Pike",), {}, PIKE),
            (("the party",), {}, f"{PIKE} / Great Room"),
            (("the Rat",), {}, "The Rat"),
            (("the training room",), {}, "Hecht Athletic Center / Training Room"),
        ]
        for args, kwargs, expected in cases:
            with self.subTest(text=args[0], **kwargs):
                self.assertEqual(PLACES.canonical(*args, **kwargs), expected)
        self.assertIsNone(PLACES.canonical("the kitchen"))       # four kitchens and no scene to decide

    def test_home_alone_is_their_own(self):
        self.assertEqual(PLACES.canonical("home", speaker="Eric"), APT)
        self.assertEqual(PLACES.canonical("home", speaker="Eric", subject="Malik"), "Malik's Apartment")
        self.assertIsNone(PLACES.canonical("home"))
        self.assertIsNone(PLACES.canonical("home", speaker="Coach"))

    def test_homes(self):
        self.assertEqual(PLACES.home_of("Eric"), APT)
        self.assertEqual(PLACES.home_of("Malik"), "Malik's Apartment")
        self.assertEqual(PLACES.home_of("Bonnie"), "Bonnie's Apartment")        # her Mustang is a car
        self.assertEqual(PLACES.home_of("Maddie"), "Lakeside Village / Maddie's Room")
        self.assertIsNone(PLACES.home_of("Coach"))
        self.assertIsNone(PLACES.home_of(""))


class LoaderTests(unittest.TestCase):
    TWO_HOUSES = {"places": [
        {"name": "Eric's Apartment", "owner": "Eric"},
        {"name": "Kitchen", "inside": "Eric's Apartment", "aliases": ["the kitchen"]},
        {"name": "Pike House"},
        {"name": "Kitchen", "inside": "Pike House", "aliases": ["the kitchen"]},
    ]}

    def test_two_buildings_may_each_have_a_kitchen(self):
        warnings = []
        entries = load_file(self.TWO_HOUSES, {"eric": "Eric"}, warnings)
        self.assertEqual([entry["label"] for entry in entries],
                         ["Eric's Apartment", "Eric's Apartment / Kitchen", "Pike House", "Pike House / Kitchen"])
        self.assertEqual(warnings, [])             # the same alias in two buildings is fine
        places = Places(entries)
        self.assertEqual(places.canonical("the kitchen", near="Pike House"), "Pike House / Kitchen")
        self.assertEqual(places.canonical("kitchen", near="Eric's Apartment / Kitchen"), "Eric's Apartment / Kitchen")

    def test_an_inside_that_names_two_places_is_an_error(self):
        data = {"places": [*self.TWO_HOUSES["places"], {"name": "Pantry", "inside": "Kitchen"}]}
        with self.assertRaisesRegex(StoryPackError, "more than one place has that name"):
            load_file(data)

    def test_two_places_with_the_same_label_is_an_error(self):
        data = {"places": [{"name": "Pike House"}, {"name": "Kitchen", "inside": "Pike House"},
                           {"name": "kitchen", "inside": "Pike House"}]}
        with self.assertRaisesRegex(StoryPackError, "two places are called 'Pike House / kitchen'"):
            load_file(data)

    def test_an_alias_twice_in_one_building_still_warns(self):
        warnings = []
        load_file({"places": [{"name": "Pike House"}, {"name": "Great Room", "inside": "Pike House",
                                                       "aliases": ["downstairs"]},
                              {"name": "Kitchen", "inside": "Pike House", "aliases": ["downstairs"]}]},
                  warnings=warnings)
        self.assertEqual(len(warnings), 1)
        self.assertIn("'downstairs'", warnings[0])

    def test_kind_summary_and_details_are_kept(self):
        entries = load_file({"places": [{"name": "The Rat", "kind": "bar", "summary": "The pub.",
                                         "details": "Gliders by the lake.", "story_use": "Trivia."}]})
        self.assertEqual({key: entries[0][key] for key in ("kind", "summary", "details", "story_use")},
                         {"kind": "bar", "summary": "The pub.", "details": "Gliders by the lake.",
                          "story_use": "Trivia."})


class SettingBlockTests(unittest.TestCase):
    """setting.block: what the turn prompts are told about the places."""

    def test_in_a_room_of_erics_apartment(self):
        state = {"rooms": {SPARE: {"door": "open"}, ERICS_ROOM: {"door": "closed"}}}
        text = setting.block(PLACES, KITCHEN, state)
        lines = text.splitlines()
        self.assertEqual(lines[0], setting.HEADER)
        self.assertTrue(lines[1].startswith("Here: Eric's Apartment. Eric's two-bedroom apartment"))
        self.assertIn("thin", lines[1])                       # the whole description fits
        self.assertTrue(lines[2].startswith("This room, Kitchen: A galley kitchen"))
        self.assertEqual(lines[3], "Other rooms of Eric's Apartment: Hallway, Living Room, Eric's Room (door "
                                   "closed), Spare Room (door open), Bathroom (door closed), Balcony (door closed).")
        self.assertTrue(lines[-1].startswith("Other places in this story: Pike House, Malik's Apartment"))
        self.assertLessEqual(len(text), setting.LIMIT)

    def test_doors_default_to_the_places_file(self):
        text = setting.block(PLACES, UPSTAIRS)
        self.assertIn("This room, Upstairs Hallway:", text)
        self.assertIn("Malik's Room (door closed)", text)
        self.assertIn("Front Porch (door open)", text)
        self.assertIn("Great Room, Kitchen,", text)          # no door: no state

    def test_places_named_just_now(self):
        text = setting.block(PLACES, KITCHEN, recent="Trivia at the Rat, then Pike is throwing a party.")
        mentioned = [line for line in text.splitlines() if line.startswith("Mentioned just now:")]
        self.assertEqual([line.split(":")[1].strip() for line in mentioned], ["The Rat", "Pike House"])
        index = text.splitlines()[-1]
        self.assertNotIn("The Rat", index)
        self.assertNotIn("Pike House", index)

    def test_mentioned_needs_whole_words_and_skips_here(self):
        self.assertEqual(setting.mentioned(PLACES, "The pikes were biting all morning"), [])
        self.assertEqual([entry["label"] for entry in setting.mentioned(PLACES, "back to Pike for a drink")],
                         [PIKE])
        self.assertEqual(setting.mentioned(PLACES, "Pike's on tonight", skip=[f"{PIKE} / Kitchen"]), [])

    def test_a_venue_without_rooms(self):
        text = setting.block(PLACES, "Cobb Stadium")
        self.assertIn("Here: Cobb Stadium. Home of Miami women's soccer", text)
        self.assertNotIn("This room", text)
        self.assertNotIn("Other rooms", text)

    def test_no_location_yet_lists_the_places(self):
        text = setting.block(PLACES, None)
        self.assertEqual(text.splitlines()[0], setting.HEADER)
        self.assertTrue(text.splitlines()[1].startswith("Other places in this story: Eric's Apartment, Pike House"))

    def test_stays_under_the_limit(self):
        recent = "The Rat, Pike, Lake Osceola, Richter Library, South Beach and the Design District."
        for limit in (700, 1200, setting.LIMIT):
            with self.subTest(limit=limit):
                text = setting.block(PLACES, KITCHEN, recent=recent, limit=limit)
                self.assertTrue(text.startswith(setting.HEADER + "\nHere: Eric's Apartment."))
                if limit >= 1200:
                    self.assertLessEqual(len(text), limit)

    def test_nothing_without_a_places_file(self):
        self.assertEqual(setting.block(Places([]), "Cafe"), "")
        self.assertEqual(setting.block(None, "Cafe"), "")

    def test_author_notes_are_never_sent(self):
        for location in (KITCHEN, UPSTAIRS, "The Rat", None):
            with self.subTest(location=location):
                text = setting.block(PLACES, location, recent="the Rat and Pike")
                for entry in PLACES.entries:
                    if entry.get("story_use"):
                        self.assertNotIn(entry["story_use"], text)

    def test_the_turn_prompt_carries_it(self):
        block = setting.block(PLACES, KITCHEN)
        prompt = build_turn_prompt("Maddie", "", "{}", build_profile("low", "mixed"), user_name="Eric",
                                   setting=block)
        self.assertIn(block, prompt)
        self.assertLess(prompt.index("CURRENT SCENE STATE"), prompt.index("SETTING ("))
        self.assertNotIn("SETTING (", build_turn_prompt("Maddie", "", "{}", build_profile("low", "mixed"),
                                                       user_name="Eric"))


class ApartmentPerceptionTests(unittest.TestCase):
    """Eric's house rules (Dec 8) in his real apartment."""

    def manager(self, doors=None, **where):
        manager = SceneManager(CAST, USER, pronouns=PRONOUNS, places=PLACES)
        for name, place in where.items():
            manager.state["characters"][name]["location"] = place
        for room, value in (doors or {}).items():
            manager.state["rooms"][room] = {"door": value}
        return manager

    @staticmethod
    def say(manager, speaker, text, events=()):
        reply = json.dumps({"events": list(events)})
        with mock.patch.object(scene_manager, "generate_scene_update", return_value=reply):
            return manager.process_message(speaker, parse_segments(text))

    def test_listening_at_the_spare_room_is_from_the_hallway(self):
        manager = self.manager(Eric=KITCHEN, Bonnie=SPARE, Maddie=SPARE, Malik=LIVING)
        self.say(manager, USER, "*I creep down the hall and press my ear to the spare room door.*")
        eric = manager.state["characters"]["Eric"]
        self.assertEqual(eric.get("listening"), SPARE)
        self.assertEqual(eric["location"], HALL)
        self.say(manager, "Bonnie", "*Bonnie yanks the door open.*")
        eric = manager.state["characters"]["Eric"]
        self.assertNotIn("listening", eric)
        self.assertEqual(eric["caught_listening"]["by"], "Bonnie")

    def test_the_spare_room_door_starts_shut(self):
        state = self.manager().snapshot()
        self.assertEqual(perception.column(LIVING, SPARE, state, PLACES), CLOSED)
        self.assertIsNone(perception.talk_reaches(LIVING, SPARE, state, PLACES))
        self.assertEqual(perception.column(LIVING, ERICS_ROOM, state, PLACES), OPEN)
        self.assertEqual(perception.talk_reaches(LIVING, ERICS_ROOM, state, PLACES), HEARD)

    def test_an_open_door_carries_the_words(self):
        manager = self.manager(Eric=LIVING, Maddie=LIVING, Bonnie=SPARE, Malik=KITCHEN)
        self.say(manager, USER, "*Bonnie has left the spare room door open.*")
        state = manager.snapshot()
        self.assertEqual(perception.door(SPARE, state, PLACES), "open")
        self.assertEqual(perception.talk_reaches(LIVING, SPARE, state, PLACES), HEARD)
        self.say(manager, USER, "*I get up and pull the spare room door shut.*")
        self.assertIsNone(perception.talk_reaches(LIVING, SPARE, manager.snapshot(), PLACES))

    def test_listening_at_maliks_door_at_the_pike_house(self):
        manager = self.manager(Eric=f"{PIKE} / Great Room", Bonnie=MALIKS_PIKE_ROOM, Malik=MALIKS_PIKE_ROOM,
                               Maddie=f"{PIKE} / Kitchen")
        self.say(manager, "Maddie", "*Maddie slips upstairs and presses her ear to Malik's door.*")
        maddie = manager.state["characters"]["Maddie"]
        self.assertEqual(maddie.get("listening"), MALIKS_PIKE_ROOM)
        self.assertEqual(maddie["location"], UPSTAIRS)


class PartyMovesTests(ApartmentPerceptionTests):
    """Live, dec8e (tools/live/live_places.py), with the events the model gave."""

    def test_following_malik_to_his_room(self):
        manager = self.manager(Eric=f"{PIKE} / Kitchen", Malik=f"{PIKE} / Kitchen",
                               Bonnie=f"{PIKE} / Great Room", Maddie=f"{PIKE} / Great Room")
        self.say(manager, USER, "*I follow Malik upstairs to his room, and he shuts the door on the noise.*", [
            {"who": "I", "names": ["Eric"], "kind": "leave", "place": None,
             "quote": "follow Malik upstairs to his room"},
            {"who": "Malik", "names": ["Malik"], "kind": "leave", "place": None,
             "quote": "he shuts the door on the noise"}])
        self.assertEqual((manager.location_of("Eric"), manager.location_of("Malik")),
                         (MALIKS_PIKE_ROOM, MALIKS_PIKE_ROOM))
        self.assertEqual(manager.location_of("Bonnie"), f"{PIKE} / Great Room")

    def test_his_room_in_a_move_is_the_named_owners(self):
        manager = self.manager(Eric=f"{PIKE} / Kitchen", Malik=MALIKS_PIKE_ROOM)
        # In Eric's own narration "his" is never Eric: nobody else named, nobody's room.
        self.say(manager, USER, "*I go up to his room.*", [
            {"who": "I", "names": ["Eric"], "kind": "arrive", "place": None, "quote": "go up to his room"}])
        self.assertEqual(manager.location_of("Eric"), f"{PIKE} / Kitchen")
        # Named earlier in the narration than the quote.
        self.say(manager, USER, "*I find Malik and go up to his room.*", [
            {"who": "I", "names": ["Eric"], "kind": "arrive", "place": None, "quote": "go up to his room"}])
        self.assertEqual(manager.location_of("Eric"), MALIKS_PIKE_ROOM)

    def test_stepping_out_onto_the_balcony(self):
        """The model quoted only the door: "slide the door shut behind me"."""
        manager = self.manager(Eric=KITCHEN, Maddie=KITCHEN, Bonnie=SPARE, Malik=PIKE)
        self.say(manager, USER, "*I step out onto the balcony and slide the door shut behind me.*", [
            {"who": "I", "names": ["Eric"], "kind": "leave", "place": None,
             "quote": "slide the door shut behind me"}])
        self.assertEqual(manager.location_of("Eric"), f"{APT} / Balcony")
        self.assertEqual(manager.location_of("Maddie"), KITCHEN)
        # Not someone else's move, and not "toward".
        manager = self.manager(Eric=KITCHEN, Maddie=KITCHEN)
        self.say(manager, USER, "*Maddie steps out onto the balcony and I slide the door shut.*", [
            {"who": "I", "names": ["Eric"], "kind": "leave", "place": None, "quote": "I slide the door shut"}])
        self.assertEqual(manager.location_of("Eric"), KITCHEN)
        self.say(manager, USER, "*I drift toward the balcony and slide the door open.*", [
            {"who": "I", "names": ["Eric"], "kind": "leave", "place": None, "quote": "slide the door open"}])
        self.assertEqual(manager.location_of("Eric"), KITCHEN)

    def test_heading_home_goes_home(self):
        manager = self.manager(Eric=f"{PIKE} / Backyard", Malik=f"{PIKE} / Backyard")
        self.say(manager, USER, "*I head home and crash.*", [
            {"who": "I", "names": ["Eric"], "kind": "leave", "place": None, "quote": "head home"}])
        self.assertEqual(manager.location_of("Eric"), APT)
        self.assertEqual(manager.location_of("Malik"), f"{PIKE} / Backyard")
        # Crashing at home is sleep, not a noise.
        found, noise = perception.detect(parse_segments("*I head home and crash.*"), USER, CAST, first_person=True)
        self.assertEqual(noise, "")

    def test_whose_room_and_whose_apartment(self):
        """Live, dec8e (live_intimate_scene.py): "to Malik's room at the Pike
        house" was ambiguous (his Pike house room or his own bedroom), and
        the model's "Apartment" for Eric going home to his apartment was
        nobody's."""
        manager = SceneManager(CAST, USER, pronouns=PRONOUNS, places=PLACES)
        self.say(manager, USER, "*Saturday night after the win. Bonnie and Malik slip away from the party upstairs "
                                "to Malik's room at the Pike house and lock the door. Eric has gone home to his "
                                "apartment.*", [
            {"who": "Bonnie and Malik", "names": ["Bonnie", "Malik"], "kind": "leave", "place": None,
             "quote": "slip away from the party upstairs"},
            {"who": "Eric", "names": ["Eric"], "kind": "arrive", "place": "Apartment",
             "quote": "Eric has gone home to his apartment"}])
        self.assertEqual((manager.location_of("Bonnie"), manager.location_of("Malik")),
                         (MALIKS_PIKE_ROOM, MALIKS_PIKE_ROOM))
        self.assertEqual(manager.location_of("Eric"), APT)
        # "her place" from Maddie, about Bonnie: Bonnie's.
        manager = self.manager(Eric=APT, Maddie=APT)
        self.say(manager, "Maddie", "*Maddie drives Bonnie back to her place.*", [
            {"who": "Maddie", "names": ["Maddie"], "kind": "leave", "place": "place",
             "quote": "drives Bonnie back to her place"}])
        self.assertEqual(manager.location_of("Maddie"), "Bonnie's Apartment")

    def test_the_pike_house_party_in_the_living_room(self):
        """Live, dec8e: "*Saturday night, the Pike house party. ... crammed
        onto the couches in the living room.*" became "Pike house party"."""
        manager = SceneManager(CAST, USER, pronouns=PRONOUNS, places=PLACES)
        quote = "Eric, Maddie, Bonnie and Malik are crammed onto the couches in the living room"
        self.say(manager, USER, "*Saturday night, the Pike house party. Eric, Maddie, Bonnie and Malik are crammed "
                                "onto the couches in the living room.*",
                 [{"who": name, "names": [name], "kind": "present", "place": "here", "quote": quote}
                  for name in ("Eric", *CAST)])
        self.assertEqual({manager.location_of(name) for name in ("Eric", *CAST)}, {f"{PIKE} / Great Room"})

    def test_on_the_back_patio_is_the_backyard(self):
        manager = SceneManager(CAST, USER, pronouns=PRONOUNS, places=PLACES)
        quote = "Eric, Bonnie, Maddie and Malik are on the back patio"
        self.say(manager, USER, "*Friday night at the Pike house. Eric, Bonnie, Maddie and Malik are on the back "
                                "patio by the fire pit as the party winds down.*",
                 [{"who": name, "names": [name], "kind": "present", "place": "here", "quote": quote}
                  for name in ("Eric", *CAST)])
        self.assertEqual({manager.location_of(name) for name in ("Eric", *CAST)}, {f"{PIKE} / Backyard"})


class SceneHeaderTests(unittest.TestCase):
    """A header or a move names a place of the file by its label."""

    def opening(self, text, events=()):
        manager = SceneManager(CAST, USER, pronouns=PRONOUNS, places=PLACES)
        reply = json.dumps({"events": list(events)})
        with mock.patch.object(scene_manager, "generate_scene_update", return_value=reply):
            manager.process_message(USER, parse_segments(text))
        return manager

    def test_headers_use_the_files_labels(self):
        cases = [("*Saturday evening at my apartment.*", APT),
                 ("*Friday night at the Pike house.*", PIKE),
                 ("*Tuesday night at the Rathskeller.*", "The Rat"),
                 ("*Monday morning, Hecht.*", "Hecht Athletic Center")]
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(self.opening(text).location_of(USER), expected)

    def test_a_home_game_is_not_anyones_home(self):
        """Live, dec8f: "Home" in the parsed header "Home Opener" was Eric's
        apartment, and the whole team went there for the game."""
        manager = self.opening("*Late afternoon at Cobb Stadium.*")
        with mock.patch.object(scene_manager, "generate_scene_update", return_value=json.dumps({"events": []})):
            manager.process_message(USER, parse_segments(
                "*Saturday, the home opener. Bonnie wears the captain's armband.* Armband swap."))
        self.assertNotIn(APT, manager.location_of(USER))
        self.assertEqual(manager._listed_within("Saturday, the Pike house party", USER, None), PIKE)

    def test_rooms_from_the_opening(self):
        manager = self.opening(
            "*Saturday evening at my apartment. Maddie and I are in the kitchen. Bonnie is crashing in the "
            "spare room.*",
            [{"who": "Maddie", "kind": "arrive", "place": "kitchen", "quote": "Maddie and I are in the kitchen"},
             {"who": "Eric", "kind": "arrive", "place": "kitchen", "quote": "Maddie and I are in the kitchen"},
             {"who": "Bonnie", "kind": "arrive", "place": "spare room", "quote": "Bonnie is crashing in the spare room"}])
        self.assertEqual(manager.location_of(USER), KITCHEN)
        self.assertEqual(manager.location_of("Maddie"), KITCHEN)
        self.assertEqual(manager.location_of("Bonnie"), SPARE)

    def test_a_header_decides_which_kitchen(self):
        manager = self.opening("*Friday night at the Pike house.*")
        manager.state["characters"][USER]["location"] = f"{PIKE} / Kitchen"
        reply = json.dumps({"events": [{"who": "Eric", "kind": "arrive", "place": "the kitchen",
                                        "quote": "I'm in the kitchen"}]})
        with mock.patch.object(scene_manager, "generate_scene_update", return_value=reply):
            manager.process_message(USER, parse_segments("*Later that night at my apartment. I'm in the kitchen.*"))
        self.assertEqual(manager.location_of(USER), KITCHEN)

    def test_heading_home(self):
        manager = self.opening("*Friday night at the Pike house.*")
        reply = json.dumps({"events": [{"who": "Malik", "kind": "leave", "place": "home",
                                        "quote": "Malik heads home"}]})
        with mock.patch.object(scene_manager, "generate_scene_update", return_value=reply):
            manager.process_message(USER, parse_segments("*Malik heads home.*"))
        self.assertEqual(manager.location_of("Malik"), "Malik's Apartment")

    def test_the_door_summary_covers_the_buildings_people_are_in(self):
        manager = self.opening("*Saturday evening at my apartment.*")
        self.assertEqual(manager.rooms_summary(),
                         "Doors (Eric's Apartment): Eric's Room open, Spare Room closed, Bathroom closed, "
                         "Balcony closed")
        manager.state["characters"]["Malik"]["location"] = f"{PIKE} / Kitchen"
        self.assertIn("Doors (Pike House): Front Porch open,", manager.rooms_summary())
        self.assertNotIn("Captains'", manager.rooms_summary())


class HomeAtATimeSkipTests(unittest.TestCase):
    """time_skip sends "home" to the owner's place in the places file."""

    def plan(self, answer, **where):
        manager = SceneManager(CAST, USER, pronouns=PRONOUNS, places=PLACES)
        where = where or dict(Eric=KITCHEN, Bonnie="The Rat", Maddie="The Rat", Malik="The Rat")
        for name, place in where.items():
            manager.state["characters"][name]["location"] = place
        before = manager.snapshot()
        skip = time_skip.detect([{"type": "narration", "text": "The next morning."}])
        person = lambda name: {"routine": "", "lines": [], "doing": ""}
        result = time_skip.plan(skip, manager, before, (), {}, ask=lambda system, prompt: json.dumps(answer),
                                person=person)
        return result["placements"]

    def test_home_is_their_place_in_the_file(self):
        found = self.plan({"people": [
            {"name": "Bonnie", "location": "home", "basis": "home"},
            {"name": "Malik", "location": "home", "basis": "home"},
            {"name": "Maddie", "location": "home", "basis": "home"},
        ]})
        self.assertEqual(found["Bonnie"]["location"], "Bonnie's Apartment")
        self.assertEqual(found["Malik"]["location"], "Malik's Apartment")
        self.assertEqual(found["Maddie"]["location"], "Lakeside Village / Maddie's Room")

    def test_guests_do_not_sleep_in_the_backyard(self):
        """Live, dec8f: after the Pike House party, Bonnie, Maddie and Malik
        "stayed" in the backyard into the next morning. Guests go home;
        someone who lives there, or a guest in a room to sleep in, stays."""
        backyard = f"{PIKE} / Backyard"
        found = self.plan({"people": []}, Eric=APT, Bonnie=backyard, Maddie=backyard, Malik=backyard)
        self.assertEqual(found["Bonnie"]["location"], "Bonnie's Apartment")
        self.assertEqual(found["Maddie"]["location"], "Lakeside Village / Maddie's Room")
        # dec9e: Malik lives there, so he's in his own room upstairs.
        self.assertEqual(found["Malik"]["location"], MALIKS_PIKE_ROOM)
        self.assertEqual(time_skip.own_bed(backyard, PLACES, "Malik"), MALIKS_PIKE_ROOM)
        self.assertIsNone(time_skip.own_bed(MALIKS_PIKE_ROOM, PLACES, "Malik"))
        self.assertIsNone(time_skip.own_bed(backyard, PLACES, "Bonnie"))
        self.assertTrue(time_skip.resting(SPARE, PLACES, "Bonnie"))
        self.assertTrue(time_skip.resting(MALIKS_PIKE_ROOM, PLACES, "Bonnie"))
        self.assertFalse(time_skip.resting(KITCHEN, PLACES, "Bonnie"))
        self.assertTrue(time_skip.resting(KITCHEN, PLACES, "Eric"))
        self.assertTrue(time_skip.resting("Durham Team Hotel / Hotel Lobby", PLACES, "Bonnie"))


if __name__ == "__main__":
    unittest.main()
