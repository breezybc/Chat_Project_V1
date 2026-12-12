"""Offline tests for scene tracking (Dec 7): the model lists events, Python
decides who they concern, and a missing location means "not in the user's
scene" once the user is somewhere."""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

import presence  # noqa: E402
import scene_manager  # noqa: E402
from memory import present_at  # noqa: E402
from places import Places  # noqa: E402
from reply_cleanup import parse_segments  # noqa: E402
from scene_manager import SceneManager  # noqa: E402
from story_pack import load_pack  # noqa: E402

NAMES = ["Alex", "Jordan", "Taylor"]
USER = "Eric"
PRONOUNS = {"Alex": "he/him", "Jordan": "she/her", "Taylor": "she/her", "Eric": "he/him"}


def narr(text):
    return {"type": "narration", "text": text}


def say(text):
    return {"type": "dialogue", "text": text}


def event(who, kind, place=None, names=None, quote=""):
    return {"who": who, "names": names if names is not None else [], "kind": kind,
            "place": place, "quote": quote}


class SceneEventTests(unittest.TestCase):
    def setUp(self):
        self.manager = SceneManager(NAMES, USER, pronouns=PRONOUNS)
        self.calls = []

    def place(self, **locations):
        for name, location in locations.items():
            self.manager.state["characters"][name]["location"] = location

    def run_message(self, speaker, segments, events, **kwargs):
        def fake(system_prompt, user_prompt):
            self.calls.append(user_prompt)
            return events if isinstance(events, str) else json.dumps({"events": events})

        with mock.patch.object(scene_manager, "generate_scene_update", fake):
            return self.manager.process_message(speaker, segments, **kwargs)

    def where(self, name):
        return self.manager.location_of(name)

    # ----- when the model is asked ----------------------------------------------

    def test_narration_without_scene_cues_costs_no_call(self):
        self.place(Eric="Cafe", Alex="Cafe", Jordan="Cafe", Taylor="Cafe")
        self.run_message("Alex", [narr("Alex smirks."), say('"Sure you did."')], [])
        self.assertEqual(self.calls, [])
        self.run_message("Alex", [narr("Alex walks out to the street.")],
                         [event("Alex", "arrive", "Street", ["Alex"])])
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.where("Alex"), "Street")

    def test_a_person_is_not_a_place(self):
        # Live (dec9f walk-ons): "Eric jogs back to the defender from
        # earlier" put Eric alone at "Defender", so nobody heard him.
        self.place(Eric="Practice Field", Alex="Practice Field")
        for text, place in (("Eric jogs back to the defender from earlier.", "Defender"),
                            ("Eric walks over to a nervous-looking freshman.", "the freshman"),
                            ("Eric nods at the guy filming from the sideline.", "guy filming")):
            with self.subTest(text=text):
                self.run_message("Eric", [narr(text)], [event("Eric", "arrive", place, ["Eric"])])
                self.assertEqual(self.where("Eric"), "Practice Field")
        self.run_message("Eric", [narr("Eric walks out to the parking lot.")],
                         [event("Eric", "arrive", "Parking Lot", ["Eric"])])
        self.assertEqual(self.where("Eric"), "Parking Lot")

    def test_a_destination_just_after_the_quote_is_used(self):
        # Live (Dec 7, dec7n): the model quoted only "slip away from the party
        # upstairs" and left the place empty, 3 of 3.
        self.place(Eric="Party", Alex="Party", Jordan="Party", Taylor="Party")
        text = "Alex and Jordan slip away from the party upstairs to the attic and lock the door."
        self.run_message("Eric", [narr(text)], [event(
            "Alex and Jordan", "leave", "", ["Alex", "Jordan"], "slip away from the party upstairs")])
        self.assertEqual((self.where("Alex"), self.where("Jordan")), ("Attic", "Attic"))

    # Live (Dec 7, dec7o): Eric drew Maddie "toward the bedroom", Maddie's
    # reply walked her "into the bedroom" alone, and they ended up apart.
    def test_leading_someone_into_a_room_takes_both(self):
        self.place(Eric="Eric's Apartment", Jordan="Eric's Apartment", Alex="Gym", Taylor="Gym")
        self.run_message("Eric", [narr("I pull my shirt off and draw her toward the bedroom.")], [])
        self.assertEqual((self.where("Eric"), self.where("Jordan")),
                         ("Eric's Apartment / Bedroom", "Eric's Apartment / Bedroom"))

    def test_leading_is_left_to_the_model_when_the_pronoun_is_unclear(self):
        self.place(Eric="Apartment", Jordan="Apartment", Taylor="Apartment", Alex="Gym")
        self.run_message("Eric", [narr("I draw her toward the bedroom.")], [])
        self.assertEqual(self.where("Jordan"), "Apartment")

    def test_into_a_room_of_a_building_with_no_room_on_record(self):
        self.place(Eric="Eric's Apartment", Jordan="Eric's Apartment", Alex="Gym", Taylor="Gym")
        self.run_message("Jordan", [narr("Jordan walks into the bedroom.")],
                         [event("Jordan", "leave", "", ["Jordan"], "Jordan walks into the bedroom")])
        self.assertEqual(self.where("Jordan"), "Eric's Apartment / Bedroom")

    def test_into_the_room_you_are_already_in_moves_nobody(self):
        self.place(Eric="Apartment / Bedroom", Jordan="Apartment / Bedroom", Alex="Gym", Taylor="Gym")
        self.run_message("Jordan", [narr("Jordan walks backward into the bedroom.")],
                         [event("Jordan", "leave", "", ["Jordan"], "walks backward into the bedroom")])
        self.assertEqual(self.where("Jordan"), "Apartment / Bedroom")

    def test_a_later_clause_is_not_a_destination(self):
        self.place(Eric="Party", Alex="Party", Jordan="Party", Taylor="Party")
        text = "Alex slips away, and Jordan heads to the attic."
        self.run_message("Eric", [narr(text)], [event("Alex", "leave", "", ["Alex"], "Alex slips away")])
        self.assertNotEqual(self.where("Alex"), "Attic")

    def test_naming_someone_unplaced_is_worth_a_call(self):
        self.place(Eric="Gym", Alex="Gym")
        self.assertTrue(self.manager.needs_reading("Jordan tosses me a towel."))
        self.assertFalse(self.manager.needs_reading("Alex tosses me a towel."))

    # ----- Python decides who an event concerns --------------------------------

    def test_names_the_narration_does_not_support_are_dropped(self):
        self.place(Eric="Cafe", Alex="Cafe", Jordan="Cafe", Taylor="Home")
        # The model says Taylor arrived, but the narration is about Alex.
        self.run_message("Eric", [narr("Alex walks back in from the street.")],
                         [event("Taylor", "arrive", "Cafe", ["Taylor"])])
        self.assertEqual(self.where("Taylor"), "Home")

    def test_pronouns_are_checked_against_the_scene_and_the_cards(self):
        self.place(Eric="Cafe", Alex="Cafe", Jordan="Cafe", Taylor="Home")
        quote = "she storms out to the parking lot"
        # Taylor isn't here: "she" can't be her. Alex is "he".
        self.run_message("Eric", [narr("She storms out to the parking lot.")],
                         [event("she", "leave", "Parking Lot", ["Taylor"], quote),
                          event("she", "leave", "Parking Lot", ["Alex"], quote)])
        self.assertEqual((self.where("Taylor"), self.where("Alex")), ("Home", "Cafe"))
        self.run_message("Eric", [narr("She storms out to the parking lot.")],
                         [event("she", "leave", "Parking Lot", ["Jordan"], quote)])
        self.assertEqual(self.where("Jordan"), "Parking Lot")

    def test_a_count_must_match(self):
        self.place(Eric="Gym", Alex="Gym", Jordan="Gym", Taylor="Gym")
        self.run_message("Eric", [narr("The two of them head to the locker room.")],
                         [event("The two of them", "arrive", "Locker Room", ["Alex", "Jordan", "Taylor"])])
        self.assertEqual(self.where("Alex"), "Gym")
        self.run_message("Eric", [narr("The two of them head to the locker room.")],
                         [event("The two of them", "arrive", "Locker Room", ["Alex", "Jordan"])])
        self.assertEqual((self.where("Alex"), self.where("Jordan"), self.where("Taylor")),
                         ("Locker Room", "Locker Room", "Gym"))

    def test_we_is_never_the_speaker_alone(self):
        self.place(Eric="Cafe", Alex="Cafe", Jordan="Cafe", Taylor="Home")
        self.run_message("Eric", [narr("We walk to the park.")],
                         [event("We", "arrive", "Park", ["Eric"])])
        self.assertEqual([self.where(n) for n in ("Eric", "Alex", "Jordan", "Taylor")],
                         ["Park", "Park", "Park", "Home"])

    def test_ai_messages_cannot_move_the_user(self):
        self.place(Eric="Cafe", Alex="Cafe", Jordan="Cafe", Taylor="Cafe")
        self.run_message("Alex", [narr("I drag Eric out to the parking lot.")],
                         [event("I", "arrive", "Parking Lot", ["Alex"]),
                          event("Eric", "arrive", "Parking Lot", ["Eric"])])
        self.assertEqual((self.where("Alex"), self.where("Eric")), ("Parking Lot", "Cafe"))

    def test_frozen_characters_stay(self):
        self.place(Eric="Cafe", Alex="Cafe", Jordan="Cafe", Taylor="Cafe")
        self.run_message("Eric", [narr("We all head to the bonfire at Crandon Park.")],
                         [event("We all", "arrive", "Crandon Park", ["Eric", "Alex", "Jordan", "Taylor"])],
                         frozen={"Jordan"})
        self.assertEqual((self.where("Alex"), self.where("Jordan")), ("Crandon Park", "Cafe"))

    def test_invalid_output_changes_nothing_and_the_old_shape_still_works(self):
        self.place(Eric="Cafe", Alex="Cafe", Jordan="Cafe", Taylor="Cafe")
        self.run_message("Eric", [narr("Alex walks out to the street.")], "not json")
        self.assertEqual(self.where("Alex"), "Cafe")
        self.run_message("Eric", [narr("Alex walks out to the street.")],
                         json.dumps({"updates": [{"character": "Alex", "location": "Street"}]}))
        self.assertEqual(self.where("Alex"), "Street")

    # ----- a missing location means "not here" ----------------------------------

    def test_leaving_without_a_destination_is_leaving_the_scene(self):
        self.place(Eric="Cafe", Alex="Cafe", Jordan="Cafe", Taylor="Cafe")
        self.run_message("Eric", [narr("Taylor grabs her bag and leaves.")],
                         [event("Taylor", "leave", None, ["Taylor"])])
        self.assertIsNone(self.where("Taylor"))
        eligible, addressable = self.manager.eligible_characters()
        self.assertNotIn("Taylor", eligible)
        self.assertIn("Taylor", addressable)
        self.assertIn("- Taylor: location not established (not with Eric; can answer only if called by name)",
                      self.manager.describe())

    def test_leaving_while_someone_sleeps(self):
        # Dec 7 request: "Bonnie leaves the room while Maddie is sleeping."
        # Taylor stands in for Bonnie and Jordan for Maddie.
        room = "Hotel / Room 214"
        for speaker, text in (("Eric", "Taylor leaves the room while Jordan is sleeping."),
                              ("Taylor", "Taylor slips out of the room while Jordan sleeps.")):
            with self.subTest(speaker=speaker):
                self.manager = SceneManager(NAMES, USER, pronouns=PRONOUNS)
                self.place(Eric=room, Alex="Home", Jordan=room, Taylor=room)
                self.run_message(speaker, [narr(text)], [
                    event("Taylor", "leave", None, ["Taylor"], text.split(" while")[0]),
                    event("Jordan", "unavailable", None, ["Jordan"]),
                ])
                # Taylor left for somewhere unknown; her own message doesn't
                # put her back. Jordan stays in the room, asleep.
                self.assertIsNone(self.where("Taylor"))
                self.assertEqual(self.where("Jordan"), room)
                self.assertEqual(self.manager.state["characters"]["Jordan"]["participation"], "unavailable")
                eligible, addressable = self.manager.eligible_characters()
                self.assertEqual(eligible, [])
                self.assertIn("Taylor", addressable)
                self.assertNotIn("Jordan", addressable)
        # The model naming the room she left as the "place" changes nothing.
        self.manager = SceneManager(NAMES, USER, pronouns=PRONOUNS)
        self.place(Eric=room, Jordan=room, Taylor=room)
        self.run_message("Eric", [narr("Taylor leaves the room.")], [event("Taylor", "leave", "Room 214", ["Taylor"])])
        self.assertIsNone(self.where("Taylor"))
        # A named destination is kept.
        self.place(Taylor=room)
        self.run_message("Eric", [narr("Taylor leaves the room and heads down to the hotel lobby.")],
                         [event("Taylor", "leave", "Hotel / Lobby", ["Taylor"])])
        self.assertEqual(self.where("Taylor"), "Hotel / Lobby")

    def test_live_patterns_from_dec7_rerun(self):
        # What qwen3.5:9b actually returned in the Dec 7 live probe.
        living = "Apartment / Living Room"
        # "place": null for "walk into the kitchen": the quote names it, and
        # the building is kept.
        self.place(Eric=living, Alex=living, Jordan=living, Taylor=living)
        self.run_message("Eric", [narr("I get up and walk into the kitchen.")],
                         [event("I", "leave", None, ["Eric"], "walk into the kitchen")])
        self.assertEqual(self.where("Eric"), "Apartment / Kitchen")
        self.assertEqual(self.where("Alex"), living)
        # A character's own move, destination only in the quote; the user stays.
        self.manager = SceneManager(NAMES, USER, pronouns=PRONOUNS)
        self.place(Eric="Cafe", Alex="Cafe", Jordan="Cafe", Taylor="Cafe")
        self.run_message("Alex", [narr("I grab Eric's arm and drag him out to the parking lot.")],
                         [event("I", "leave", None, ["Alex"], "drag him out to the parking lot")])
        self.assertEqual(self.where("Alex"), "Parking Lot")
        self.assertEqual(self.where("Eric"), "Cafe")
        # Heading for the door, or going to the window, is not leaving.
        self.place(Alex="Cafe")
        self.run_message("Alex", [narr("Alex grabs his keys and pushes past everyone, heading for the door.")],
                         [event("Alex", "leave", None, ["Alex"], "pushes past everyone, heading for the door")])
        self.assertEqual(self.where("Alex"), "Cafe")
        self.run_message("Taylor", [narr("Taylor walks over to the window.")],
                         [event("Taylor", "leave", "Window", ["Taylor"], "walks over to the window")])
        self.assertEqual(self.where("Taylor"), "Cafe")
        # "Hands it to Jordan" names a person, not a place.
        self.run_message("Eric", [narr("Taylor walks in and hands the ball to Jordan.")],
                         [event("Taylor", "arrive", None, ["Taylor"], "hands the ball to Jordan")])
        self.assertEqual(self.where("Taylor"), "Cafe")

    def test_own_exit_past_someone_asleep(self):
        # The model wrote "Taylor" for Taylor's own "I", with a quote that has
        # no "I" in it, and left out that Jordan is asleep.
        room = "Hotel / Room 214"
        self.place(Eric=room, Alex="Home", Jordan=room, Taylor=room)
        text = "I pull the blanket up over Jordan, who's out cold, and slip out of the room."
        self.run_message("Taylor", [narr(text)], [event("Taylor", "leave", None, ["Taylor"], "slip out of the room")])
        self.assertIsNone(self.where("Taylor"))
        self.assertEqual(self.manager.state["characters"]["Jordan"]["participation"], "unavailable")
        # Closing the door behind you is worth asking about.
        self.assertTrue(self.manager.needs_reading("I ease the door shut behind me."))

    def test_asleep_only_when_the_narration_says_so(self):
        self.place(Eric="Cafe", Alex="Cafe", Jordan="Cafe", Taylor="Cafe")
        for text in ("Jordan isn't asleep, just quiet.", "Jordan can't sleep.", "Jordan says the baby sleeps a lot."):
            with self.subTest(text=text):
                self.run_message("Eric", [narr(text)], [])
                self.assertEqual(self.manager.state["characters"]["Jordan"]["participation"], "available")
        for text in ("Jordan is fast asleep on the couch.", "Alex leaves while Jordan sleeps."):
            with self.subTest(text=text):
                self.manager.state["characters"]["Jordan"]["participation"] = "available"
                self.run_message("Eric", [narr(text)], [])
                self.assertEqual(self.manager.state["characters"]["Jordan"]["participation"], "unavailable")
        # An "available" event in the same message wins over the words.
        self.run_message("Eric", [narr("Jordan was asleep, but she wakes up and sits up.")],
                         [event("Jordan", "available", None, ["Jordan"], "she wakes up")])
        self.assertEqual(self.manager.state["characters"]["Jordan"]["participation"], "available")

    def test_an_event_header_without_a_time_skip_stays_put(self):
        # live, dec10b: "*The scrimmage. Coach puts Bonnie and Maddie on the
        # same side...*" moved Eric and the two rivals to a place called
        # "Scrimmage", and Malik, at the fence of the same stadium, dropped
        # out of the scene. With a time skip it is still a new scene.
        self.manager = SceneManager(["Bonnie", "Maddie", "Malik"], USER, pronouns={
            "Bonnie": "she/her", "Maddie": "she/her", "Malik": "he/him", "Eric": "he/him"})
        self.place(Eric="Cobb Stadium", Bonnie="Cobb Stadium", Maddie="Cobb Stadium", Malik="Cobb Stadium")
        self.run_message("Eric", [narr("The scrimmage. Coach puts Bonnie and Maddie on the same side against the "
                                       "starters. Bonnie's long ball finds Maddie, who scores.")], [])
        for name in ("Eric", "Bonnie", "Maddie", "Malik"):
            self.assertEqual(self.where(name), "Cobb Stadium", name)
        # With a time skip too, an event isn't a place (Eric, Dec 10): with no
        # places file to say where it's held, the scene stays where Eric is.
        self.run_message("Eric", [narr("Friday, the scrimmage. Coach puts Bonnie and Maddie on one side.")], [])
        self.assertEqual(self.where("Eric"), "Cobb Stadium")

    def test_long_play_scene_headers(self):
        # The Dec 7 long play, with the events qwen3.5:9b actually returned.
        # The model reads a scene header as "present, here" or nothing, so
        # the header itself has to place Eric, and the people it names (or
        # "both of them") come with him; nobody else follows.
        self.manager = SceneManager(["Bonnie", "Maddie", "Malik"], USER, pronouns={
            "Bonnie": "she/her", "Maddie": "she/her", "Malik": "he/him", "Eric": "he/him"})
        def state():
            return {name: self.where(name) for name in ("Eric", "Bonnie", "Maddie", "Malik")}
        here = lambda who, names, quote="": event(who, "present", "here", names, quote)

        self.run_message("Eric", [narr("Late afternoon at Cobb Stadium. Eric tapes the GPS sprint leaderboard to the "
                                       "dugout wall: Bonnie and Maddie tied at the top, to the metre.")],
                         [here("Eric", ["Eric"]), here("Bonnie and Maddie", ["Bonnie", "Maddie"])])
        # The opening places only the people it names (Eric, Dec 9, error 49).
        self.assertEqual(state(), {"Eric": "Cobb Stadium", "Bonnie": "Cobb Stadium", "Maddie": "Cobb Stadium",
                                   "Malik": None})
        self.run_message("Eric", [narr("Friday, the small-sided game. Coach puts Bonnie and Maddie on one team "
                                       "against the starting back line and grades them as a pair.")], [])
        # A time skip: Malik, still unplaced, isn't in Eric's new scene. An
        # event isn't a place (Eric, Dec 10): no "Small-Sided Game"; with no
        # places file to say where it's held, it's where Eric was.
        self.assertEqual(state(), {"Eric": "Cobb Stadium", "Bonnie": "Cobb Stadium",
                                   "Maddie": "Cobb Stadium", "Malik": None})
        self.run_message("Eric", [narr("After practice, the training room. Bonnie is on the table, alone with Eric, "
                                       "untying her right boot slowly.")],
                         [here("Bonnie", ["Bonnie"])])
        self.assertEqual(state(), {"Eric": "Training Room", "Bonnie": "Training Room",
                                   "Maddie": "Cobb Stadium", "Malik": None})
        self.run_message("Eric", [narr("Maddie walks in for a band and stops when she sees Bonnie on the table.")],
                         [event("Maddie", "arrive", "here", ["Maddie"], "Maddie walks in for a band"),
                          here("Bonnie", ["Bonnie"])])
        self.assertEqual(self.where("Maddie"), "Training Room")
        self.run_message("Eric", [narr("Outside, by the parking lot fence. Malik is pocketing his phone as Eric comes "
                                       "out with the ice buckets.")],
                         [here("Malik", ["Malik"]), event("I", "arrive", "Outside", ["Eric"], "as Eric comes out")])
        self.assertEqual(state(), {"Eric": "Outside", "Bonnie": "Training Room", "Maddie": "Training Room",
                                   "Malik": "Outside"})
        # Live, the armband swap was refused, so Bonnie and Maddie were frozen
        # for this message; the header still puts them at the home opener.
        self.run_message("Eric", [narr("Saturday, the home opener. Bonnie wears the captain's armband for the first "
                                       "half; at the break Miami is up 1-0 and she has to hand it to Maddie in front "
                                       "of the Breakaway cameras.")], [], frozen={"Bonnie", "Maddie"})
        self.assertEqual(state(), {"Eric": "Outside", "Bonnie": "Outside", "Maddie": "Outside",
                                   "Malik": "Outside"})
        for text in ("Second half. Maddie wins the ball back in midfield and puts Bonnie through for the second "
                     "goal. Miami wins 2-0.",
                     "In the tunnel, Dana Kim holds up her phone: FSU's captain on a podcast, saying Miami's "
                     "midfield \"eats itself\" and naming them both."):
            self.run_message("Eric", [narr(text)], [])
            self.assertEqual(self.where("Eric"), "Outside")
        self.run_message("Eric", [narr("Monday, the Volta shoot. The brand wants a joint skills video and will only "
                                       "use takes where both of them land the trick: a give-and-go into a crossbar "
                                       "hit.")], [])
        self.assertEqual(state(), {"Eric": "Outside", "Bonnie": "Outside", "Maddie": "Outside",
                                   "Malik": "Outside"})
        self.run_message("Eric", [narr("That night, the team hotel in Durham. Coach's roommate rule puts Bonnie and "
                                       "Maddie in one room, and Eric drops off their recovery bands at the door.")],
                         [event("Eric", "arrive", "Hotel Room", ["Eric"],
                                "Eric drops off their recovery bands at the door"),
                          here("Bonnie and Maddie", ["Bonnie", "Maddie"])])
        self.assertEqual(state(), {"Eric": "Hotel Room", "Bonnie": "Hotel Room", "Maddie": "Hotel Room",
                                   "Malik": "Outside"})
        self.run_message("Maddie", [narr("Maddie kicks the duffel bag back toward the door and flops onto her bed.")],
                         [event("Maddie", "leave", None, ["Maddie"], "kicks the duffel bag back toward the door")])
        self.assertEqual(self.where("Maddie"), "Hotel Room")

    def test_a_header_does_not_bring_someone_it_says_is_away(self):
        self.place(Eric="Cafe", Alex="Cafe", Jordan="Cafe", Taylor="Cafe")
        self.run_message("Eric", [narr("Next morning, the film room. Taylor texts that she's running late, and the "
                                       "room feels empty without Jordan.")], [])
        self.assertEqual(self.where("Eric"), "Film Room")
        self.assertEqual([self.where(n) for n in NAMES], ["Cafe", "Cafe", "Cafe"])   # time_skip.py places them
        self.assertEqual(self.manager.eligible_characters()[0], [])
        # Nobody follows the user anywhere unless named or referred to.
        self.place(Alex="Film Room")
        self.run_message("Eric", [narr("After lunch, the library.")], [])
        self.assertEqual((self.where("Eric"), self.where("Alex")), ("Library", "Film Room"))

    def test_shown_here_fills_in_someone_unplaced_only(self):
        self.place(Eric="Film Room", Alex=None, Jordan="Hotel", Taylor="Film Room")
        self.run_message("Eric", [narr("Alex and Jordan are already arguing over the clip.")],
                         [event("Alex and Jordan", "present", "here", ["Alex", "Jordan"])])
        self.assertEqual(self.where("Alex"), "Film Room")
        self.assertEqual(self.where("Jordan"), "Hotel")     # recorded elsewhere: needs an arrive

    def test_a_step_back_is_not_leaving(self):
        """Live, dec8e persuasion: Alex's part was Malik's, who "steps back
        from the fence" and left the scene in the middle of being argued with."""
        for quote in ("steps back from the fence", "takes a step back", "leans away from the table",
                      "edges aside"):
            self.place(Eric="Cobb Stadium", Alex="Cobb Stadium", Jordan="Cobb Stadium")
            self.run_message("Alex", [narr(f"Alex flicks his gold chain and {quote}.")],
                             [event("Alex", "leave", None, ["Alex"], quote)])
            self.assertEqual(self.where("Alex"), "Cobb Stadium", quote)
        # Stepping back out through the gate is still leaving.
        self.run_message("Alex", [narr("Alex steps back out through the gate.")],
                         [event("Alex", "leave", None, ["Alex"], "steps back out through the gate")])
        self.assertNotEqual(self.where("Alex"), "Cobb Stadium")

    def test_people_shown_where_the_user_just_went_are_there(self):
        """Live, dec8e (memory layers, turn 7): the model read the three at
        the bar as present "here", and they stayed at the stadium."""
        self.place(Eric="Training Room", Alex="Stadium", Jordan="Stadium", Taylor="Library")
        self.run_message("Eric", [narr("That evening, Eric walks into the Rat for trivia night. Alex and Jordan have "
                                       "a table near the bar.")],
                         [event("Eric", "arrive", "Rat", ["Eric"], "Eric walks into the Rat"),
                          event("Alex and Jordan", "present", "here", ["Alex", "Jordan"],
                                "Alex and Jordan have a table near the bar")])
        self.assertEqual([self.where(n) for n in ("Eric", *NAMES)], ["Rat", "Rat", "Rat", "Library"])
        # Without the user moving, "present here" still only fills in someone unplaced.
        self.run_message("Eric", [narr("Taylor is reading in the corner.")],
                         [event("Taylor", "present", "here", ["Taylor"], "Taylor is reading in the corner")])
        self.assertEqual(self.where("Taylor"), "Library")

    def test_the_first_location_places_only_the_people_it_names(self):
        # Eric, Dec 9 (error 49): nobody else comes along, even with "we",
        # since nobody is with the user yet.
        self.run_message("Eric", [narr("I walk into the cafe.")], [event("I", "arrive", "Cafe", ["Eric"])])
        self.assertEqual(self.where("Eric"), "Cafe")
        self.assertEqual([self.where(n) for n in NAMES], [None] * 3)
        self.assertEqual(self.manager.eligible_characters()[0], [])
        self.manager = SceneManager(NAMES, USER, pronouns=PRONOUNS)
        self.run_message("Eric", [narr("I walk into the cafe with Alex.")],
                         [event("Alex and I", "arrive", "Cafe", ["Eric", "Alex"], "I walk into the cafe with Alex")])
        self.assertEqual([self.where(n) for n in ("Eric", *NAMES)], ["Cafe", "Cafe", None, None])
        for text, who in (("We walk into the cafe together.", "we"),
                          ("Everyone piles into the cafe.", "everyone"),
                          ("I walk into the cafe. She is already at our table.", "she")):
            with self.subTest(text=text):
                self.manager = SceneManager(NAMES, USER, pronouns=PRONOUNS)
                self.run_message("Eric", [narr(text)],
                                 [event("I" if who == "she" else who, "arrive", "Cafe", ["Eric", *NAMES], text),
                                  event(who, "present", "here", ["Jordan"], text)])
                self.assertEqual(self.where("Eric"), "Cafe")
                self.assertEqual([self.where(n) for n in NAMES], [None] * 3)
        # A header that names nobody: "both of them" brings nobody at the opening.
        self.manager = SceneManager(NAMES, USER, pronouns=PRONOUNS)
        self.run_message("Eric", [narr("Late afternoon at the film room. Both of them are already there.")], [])
        self.assertEqual(self.where("Eric"), "Film Room")
        self.assertEqual([self.where(n) for n in NAMES], [None] * 3)
        # Later, with a place, "we" is the people with the user.
        self.place(Alex="Film Room")
        self.run_message("Eric", [narr("We head out to the parking lot.")],
                         [event("we", "arrive", "Parking Lot", ["Eric", "Alex"], "We head out to the parking lot")])
        self.assertEqual([self.where(n) for n in ("Eric", *NAMES)], ["Parking Lot", "Parking Lot", None, None])
        manager = self.manager = SceneManager(NAMES, USER, pronouns=PRONOUNS)
        self.run_message("Eric", [narr("I walk into the cafe alone. Taylor is at home.")],
                         [event("I", "arrive", "Cafe", ["Eric"]), event("Taylor", "arrive", "Home", ["Taylor"])])
        self.assertEqual([manager.location_of(n) for n in NAMES], [None, None, "Home"])

    def test_an_unplaced_speaker_joins_the_scene(self):
        self.place(Eric="Film Room", Alex="Film Room")
        self.run_message("Jordan", [say('"Morning."')], [])
        self.assertEqual(self.where("Jordan"), "Film Room")
        # Off-screen, they join that scene instead.
        self.run_message("Taylor", [say('"Hey."')], [], here="Hotel")
        self.assertEqual(self.where("Taylor"), "Hotel")

    def test_a_time_skip_header_moves_only_the_user(self):
        # Task 15 replaced the Dec 7 rule (a skip unplaced everyone): the
        # others keep their places here, and time_skip.py places them.
        self.place(Eric="The Rat", Alex="The Rat", Jordan="The Rat", Taylor="Home")
        self.run_message("Eric", [narr("Next morning, the film room.")],
                         [event("", "arrive", "Film Room", ["Eric"])])
        self.assertEqual(self.where("Eric"), "Film Room")
        self.assertEqual([self.where(n) for n in NAMES], ["The Rat", "The Rat", "Home"])
        self.assertEqual(self.manager.eligible_characters()[0], [])
        # A guessed place is "probably" until a message places them.
        self.manager.place("Alex", "Alex's place", inferred=True)
        self.assertIn("- Alex: probably Alex's place (not with Eric", self.manager.describe())
        self.run_message("Eric", [narr("Alex walks into the film room.")],
                         [event("Alex", "arrive", "Film Room", ["Alex"])])
        self.assertFalse(self.manager.inferred("Alex"))

    # ----- saved snapshots ----------------------------------------------------------

    def test_snapshots_from_before_dec_7_keep_who_was_present(self):
        old = {"characters": {
            "Eric": {"location": "Cafe", "participation": "available"},
            "Alex": {"location": None, "participation": "available"},
            "Jordan": {"location": "Home", "participation": "available"},
            "Taylor": {"location": None, "participation": "unavailable"},
        }}
        self.manager.restore(old)
        self.assertEqual([self.where(n) for n in NAMES], ["Cafe", "Home", None])
        # Converted to version 2: an old thread keeps the whole building as
        # one room (perception.py), so it gets no "rooms".
        self.assertEqual(self.manager.state["version"], 2)
        self.assertNotIn("rooms", self.manager.state)
        # A current snapshot is restored exactly.
        current = self.manager.snapshot()
        current["characters"]["Alex"]["location"] = None
        self.manager.restore(current)
        self.assertIsNone(self.where("Alex"))

    def test_memory_counts_the_unplaced_as_absent_in_new_snapshots_only(self):
        same = SceneManager._same_place
        people = {
            "Eric": {"location": "Cafe", "participation": "available"},
            "Alex": {"location": "Cafe", "participation": "available"},
            "Jordan": {"location": None, "participation": "available"},
        }
        self.assertEqual(present_at({"version": 2, "characters": people}, None, "Eric", same), ["Eric", "Alex"])
        self.assertEqual(present_at({"characters": people}, None, "Eric", same), ["Eric", "Alex", "Jordan"])


class _Harness:
    """SceneEventTests' helpers, without its tests."""

    place = SceneEventTests.place
    run_message = SceneEventTests.run_message
    where = SceneEventTests.where

    def says(self, speaker, text, events=(), **kwargs):
        return self.run_message(speaker, parse_segments(text), list(events), **kwargs)


class SpokenExitTests(_Harness, unittest.TestCase):
    """A character's own spoken exit (ROADMAP urgent task 2, task 14 check 4;
    Eric, Dec 8: it counts). Python reads it from their words
    (presence.spoken_exit); the scene manager moves them when nothing else
    in the message did."""

    def setUp(self):
        self.manager = SceneManager(NAMES, USER, pronouns=PRONOUNS)
        self.calls = []

    def test_detector_exits(self):
        cases = {
            "\"I'm heading out.\" *She grabs her bag.*": None,
            "*She grabs her bag.* \"Alright, I'm heading home. Night, guys.\"": "home",
            "Okay. I gotta go.": None,
            "\"Night.\" *He waves.* \"I'm out.\"": None,
            "\"I'm going to bed.\"": "bed",
            "\"Okay, I'm going to bed, I have practice in the morning.\"": "bed",
            "\"Gotta run.\"": None,
            "\"Heading home.\"": "home",
            "\"I think I'll head out.\"": None,
            "\"I really should go.\"": None,
            "\"I'll see myself out.\"": None,
            "\"I'll leave you two to it.\"": None,
            "\"I'm off to the library.\"": None,
            "\"I'm calling it a night.\"": "bed",
            # Live, Dec 9 (dec9a): Maddie at Eric's. The "if" has its own
            # clause ("feel free"), so it isn't a condition on the exit.
            "\"I'm driving home alone; if you want to crash in there, feel free.\"": "home",
            "\"Yeah, I'll walk home. Night, guys.\"": "home",
            "\"I'm gonna drive back to Lakeside.\"": None,
            "\"I'm heading out, if that's okay.\"": None,
            "\"I'm out of here if nobody minds.\"": None,
            "\"That's it, I'm leaving.\"": None,
            "\"I'm heading out, okay?\"": None,
            "\"I'm heading out. You coming?\"": None,
            "\"I can't stay, I gotta go.\"": None,
            "\"Early practice tomorrow, so I'm heading home.\"": "home",
            "\"I'd better get going.\"": None,
            "\"Later, Eric. I'm out.\"": None,
            # Live, Dec 7 (dec7o): Maddie in Eric's room. The "if" is about him.
            ("\"Now get dressed. I'm heading out for laps around Lake Osceola, and if you're staying "
             "tonight, you'll be running my cooldown routine too.\""): None,
        }
        for text, to in cases.items():
            with self.subTest(text=text):
                found = presence.spoken_exit(parse_segments(text))
                self.assertIsNotNone(found)
                self.assertEqual(found["to"], to)
        found = presence.spoken_exit(parse_segments("*She grabs her bag.* \"Alright, I'm heading home. Night, guys.\""))
        self.assertEqual((found["quote"], found["segment"]), ("Alright, I'm heading home.", 1))

    def test_detector_not_exits(self):
        for text in (
            "\"Goodnight.\"", "\"Night, guys.\"",                                  # a goodbye alone
            "\"I'm not leaving.\"", "\"I'm heading out?\"", "\"Do I have to go, though?\"",
            "\"If you're not ready in five, I'm leaving.\"", "\"Hurry up or I'm leaving.\"",
            "\"I'm leaving, unless you want me to stay.\"",
            "\"I'm leaving, if you keep that up.\"", "\"I'm leaving, if you keep that up, Maddie.\"",
            "\"I'll walk you home.\"", "\"I'm driving Bonnie home.\"", "\"I'm driving home after this.\"",
            "\"I'm heading home after this.\"", "\"After practice, I'm heading home.\"",
            "\"I'm leaving in a minute.\"", "\"I'm heading out tomorrow.\"", "\"I'm going home for the weekend.\"",
            "\"I want to go home.\"", "\"Maybe I should go.\"", "\"I might head out.\"",
            "\"We should go.\"", "\"Let's head out.\"", "\"I'm heading home with Maddie.\"",
            "\"I'm heading out. But first, tell me how it went. Did she score?\"",
            "\"I should go. But I don't want to.\"", "\"Before I go, I need to tell you something.\"",
            "\"I should go.\" *She doesn't move.*", "\"I'm heading out.\" *Bonnie lingers by the door.*",
            "\"Nah, I'm out.\"",                                                   # turning down a dare
            "\"I'm out of patience.\"", "\"I'm off duty.\"", "\"I'm leaving the team.\"", "\"I'm leaving you.\"",
            "\"I'm going to the party.\"", "\"I'll go first.\"", "\"I gotta go easy on him.\"",
            "\"She thinks I'm leaving.\"", "\"No way I'm leaving.\"", "\"I'm heading out. Kidding.\"",
            "\"I'm turning in my report.\"", "\"I'm taking off my cleats.\"",
            # Live (dec7b, dec8d): a threat, and a "maybe".
            "\"And if we're talking about numbers again, I'm going home and eating something that isn't a "
            "granola bar.\"",
            "\"But if you two are so busy celebrating stats, maybe I should go tell Sam I'm done here.\"",
        ):
            with self.subTest(text=text):
                self.assertIsNone(presence.spoken_exit(parse_segments(text), "Bonnie"))
        # Closing narration about someone else doesn't keep them.
        self.assertIsNotNone(presence.spoken_exit(
            parse_segments("\"I'm heading out.\" *She waves at Maddie, who stays on the couch.*")))
        self.assertIsNotNone(presence.spoken_exit(
            parse_segments("\"I'm heading out.\" *Maddie lingers by the door.*"), "Bonnie"))

    def test_heading_out_leaves_the_scene_with_no_model_call(self):
        self.place(Eric="Cafe", Alex="Cafe", Jordan="Cafe", Taylor="Cafe")
        applied = self.says("Alex", "\"Alright, I'm heading out.\" *He grabs his keys.*")
        self.assertEqual(self.calls, [])
        self.assertIsNone(self.where("Alex"))
        self.assertEqual(applied, [{"character": "Alex", "location": None}])
        self.assertEqual(self.where("Jordan"), "Cafe")

    def test_a_named_destination(self):
        self.place(Eric="Cafe", Alex="Cafe", Jordan="Cafe", Taylor="Cafe")
        self.says("Jordan", "\"I'm off to the library. Text me.\"")
        self.assertEqual(self.where("Jordan"), "Library")

    def test_not_an_exit_moves_nobody(self):
        self.place(Eric="Cafe", Alex="Cafe", Jordan="Cafe", Taylor="Cafe")
        for text in ("\"Goodnight.\"", "\"I'm heading home after this.\"", "\"Hurry up or I'm leaving.\"",
                     "\"I should go.\" *She doesn't move.*"):
            self.says("Jordan", text)
            self.assertEqual(self.where("Jordan"), "Cafe", text)

    def test_only_an_ai_character_in_person(self):
        self.place(Eric="Cafe", Alex="Cafe", Jordan="Cafe", Taylor="Cafe")
        self.says("Eric", "\"I'm heading out.\"")                      # the user moves by narration
        self.assertEqual(self.where("Eric"), "Cafe")
        self.says("Alex", "\"I'm heading out.\"", frozen=("Alex",))     # frozen by a refusal
        self.assertEqual(self.where("Alex"), "Cafe")
        self.place(Taylor="Gym")
        self.says("Taylor", "\"Sorry, I gotta go.\"", join=False)       # on the phone: it ends the call
        self.assertEqual(self.where("Taylor"), "Gym")

    def test_a_move_in_the_narration_stands(self):
        self.place(Eric="Eric's Apartment / Living Room", Alex="Eric's Apartment / Living Room")
        self.says("Alex", "*Alex walks into the kitchen.* \"Okay, I'm heading out.\"",
                  [event("Alex", "arrive", "Kitchen", ["Alex"], "walks into the kitchen")])
        self.assertEqual(self.where("Alex"), "Eric's Apartment / Kitchen")

    def test_heading_for_the_door_and_saying_so_is_leaving(self):
        # The narration alone keeps them ("heading for the door hasn't left
        # yet"); their own words say they're going.
        self.place(Eric="Cafe", Alex="Cafe")
        self.says("Alex", "*Alex heads for the door.*",
                  [event("Alex", "leave", None, ["Alex"], "heads for the door")])
        self.assertEqual(self.where("Alex"), "Cafe")
        self.says("Alex", "*Alex heads for the door.* \"Later, man. I'm out.\"",
                  [event("Alex", "leave", None, ["Alex"], "heads for the door")])
        self.assertIsNone(self.where("Alex"))

    def test_bed_without_a_places_file_is_out_of_the_scene(self):
        self.place(Eric="Cafe", Alex="Cafe")
        self.says("Alex", "\"I'm going to bed. Night.\"")
        self.assertIsNone(self.where("Alex"))

    def test_an_unplaced_speaker_who_says_they_are_leaving_does_not_join(self):
        self.place(Eric="Cafe", Alex="Cafe", Jordan=None)
        self.says("Jordan", "\"Can't, I'm heading out.\"")
        self.assertIsNone(self.where("Jordan"))


PITCH_RIVALS = load_pack(Path(__file__).resolve().parents[1] / "stories" / "pitch_rivals")
PITCH_PLACES = Places(PITCH_RIVALS["settings"]["places"])


class SpokenExitPlacesTests(_Harness, unittest.TestCase):
    """Spoken exits in Pitch Rivals' places.json: home, and bed."""

    def setUp(self):
        self.manager = SceneManager(["Bonnie", "Maddie", "Malik"], USER, places=PITCH_PLACES,
                                    pronouns={"Bonnie": "she/her", "Maddie": "she/her", "Malik": "he/him",
                                              "Eric": "he/him"})
        self.calls = []

    def test_going_to_bed_is_their_own_room_in_the_building(self):
        self.place(Eric="Pike House / Great Room", Malik="Pike House / Great Room")
        self.says("Malik", "\"I'm calling it a night, man.\"")
        self.assertEqual(self.where("Malik"), "Pike House / Malik's Room")
        self.place(Maddie="Lakeside Village / Suite Common Room")
        self.says("Maddie", "\"I'm going to bed.\"")
        self.assertEqual(self.where("Maddie"), "Lakeside Village / Maddie's Room")
        # The team hotel: the room its alias gives the captains.
        self.place(Bonnie="Durham Team Hotel / Hotel Lobby")
        self.says("Bonnie", "\"Off to bed. Don't wait up.\"")
        self.assertEqual(self.where("Bonnie"), "Durham Team Hotel / Captains' Room")

    def test_a_header_naming_someones_place_is_still_a_header(self):
        # live, dec10c: "*The next evening, at Eric's apartment.*" and then
        # "*Eric's apartment, film night. ...*" weren't headers (a name in
        # them), and the apartment scenes played in the Pike house kitchen.
        self.place(Eric="Pike House / Kitchen", Maddie="Pike House / Kitchen", Malik="Pike House / Kitchen")
        self.says(USER, "*The next evening, at Eric's apartment.*")
        self.assertEqual(self.where(USER), "Eric's Apartment")
        self.says(USER, "*Eric's apartment, film night. Bonnie and Maddie sit on opposite ends of the couch in the "
                        "living room with the game film on the TV; Malik is in the kitchen raiding the fridge.* Okay, "
                        "film from today's scrimmage.",
                  [event("Bonnie and Maddie", "present", "living room", ["Bonnie", "Maddie"],
                         "Bonnie and Maddie sit on opposite ends of the couch in the living room"),
                   event("Malik", "present", "kitchen", ["Malik"], "Malik is in the kitchen raiding the fridge")])
        self.assertEqual(self.where("Bonnie"), "Eric's Apartment / Living Room")
        self.assertEqual(self.where("Malik"), "Eric's Apartment / Kitchen")
        # Someone acting is still not a header.
        self.place(Eric="Cobb Stadium", Bonnie="Cobb Stadium")
        self.says(USER, "*Eric steps outside.*", [event("Eric", "leave", "outside", ["Eric"], "Eric steps outside")])
        self.assertNotEqual(self.where(USER), "Eric's Apartment")

    def test_someone_a_skip_guessed_elsewhere_and_shown_here_is_here(self):
        # live, dec10c turn 16: the skip guessed Bonnie in the Design
        # District, the model read nothing for her in "Bonnie sits on Malik's
        # bed", and Eric's lines to her went to Malik for six turns.
        text = ("*Upstairs in Malik's room at the Pike house, the bass from the party thumping through the floor. "
                "Bonnie sits on Malik's bed, Malik at his desk, Eric in the doorway with three drinks.* Brought drinks.")
        self.place(Eric="Pike House")
        self.manager.place("Bonnie", "Design District", inferred=True)
        self.manager.place("Maddie", "Richter Library", inferred=True)
        self.manager.place("Malik", "Malik's Apartment", inferred=True)
        self.says(USER, text)
        self.assertEqual((self.where("Bonnie"), self.where("Malik")), ("Pike House", "Pike House"))
        self.assertEqual(self.where("Maddie"), "Richter Library")              # not shown
        # A call or a text isn't being here; a place a message showed stays.
        self.manager.place("Maddie", "Richter Library", inferred=True)
        self.says(USER, "*Maddie is sitting in the library, texting Eric a photo of her notes.*")
        self.assertEqual(self.where("Maddie"), "Richter Library")
        self.manager.place("Maddie", "Lakeside Village")
        self.says(USER, "*Maddie sits on her bed and stares at the ceiling.*")
        self.assertEqual(self.where("Maddie"), "Lakeside Village")
        # live, dec10d: the skip guessed Bonnie asleep at home; shown here,
        # she is here and awake.
        self.manager.place("Bonnie", "Bonnie's Apartment / Bonnie's Room", inferred=True)
        self.manager.set_participation("Bonnie", "unavailable")
        self.says(USER, text)
        self.assertEqual(self.where("Bonnie"), "Pike House")
        self.assertEqual(self.manager.state["characters"]["Bonnie"]["participation"], "available")
        # live, dec10e: the model's own event moved her, so she was "moved"
        # and stayed asleep; she is awake too.
        self.manager.place("Bonnie", "Bonnie's Apartment / Bonnie's Room", inferred=True)
        self.manager.set_participation("Bonnie", "unavailable")
        self.says(USER, text, [event("Bonnie", "arrive", "Pike House", ["Bonnie"], "Bonnie sits on Malik's bed")])
        self.assertEqual(self.where("Bonnie"), "Pike House")
        self.assertEqual(self.manager.state["characters"]["Bonnie"]["participation"], "available")

    def test_what_a_place_looks_onto_is_not_its_name(self):
        # live, dec10d: Bonnie "walks to the balcony overlooking Biscayne
        # Bay" and was put in a place called "Balcony Overlooking".
        self.place(Eric="Bonnie's Apartment / Kitchen", Bonnie="Bonnie's Apartment / Kitchen")
        self.says("Bonnie", "*Bonnie walks to the balcony overlooking Biscayne Bay.*",
                  [event("Bonnie", "arrive", "balcony overlooking Biscayne Bay", ["Bonnie"],
                         "Bonnie walks to the balcony overlooking Biscayne Bay")])
        self.assertEqual(self.where("Bonnie"), "Bonnie's Apartment / Balcony")

    def test_two_people_shown_sitting_together_are_both_here(self):
        # live, dec10e: "Bonnie and Maddie sit on opposite ends of the couch"
        # left Bonnie at her own apartment, where the skip guessed her.
        self.place(Eric="Eric's Apartment")
        self.manager.place("Bonnie", "Bonnie's Apartment", inferred=True)
        self.manager.place("Maddie", "Lakeside Village", inferred=True)
        self.says(USER, "*Eric's apartment, film night. Bonnie and Maddie sit on opposite ends of the couch "
                        "with the game film on the TV.*")
        self.assertEqual(self.where("Bonnie"), "Eric's Apartment")
        self.assertEqual(self.where("Maddie"), "Eric's Apartment")

    def test_a_door_is_a_spot_not_a_place(self):
        # live, dec10e: "stepping toward the open kitchen door" made a place
        # called "Open Kitchen Door".
        self.place(Eric="Eric's Apartment / Kitchen", Bonnie="Eric's Apartment / Kitchen")
        self.says("Bonnie", "*Bonnie steps toward the open kitchen door.*",
                  [event("Bonnie", "arrive", "open kitchen door", ["Bonnie"],
                         "Bonnie steps toward the open kitchen door")])
        self.assertEqual(self.where("Bonnie"), "Eric's Apartment / Kitchen")

    def test_a_header_names_the_places_file_place_before_a_word_match(self):
        # live, dec10d: with Bonnie at home, "*The next evening, at Eric's
        # apartment.*" took Eric to Bonnie's apartment ("apartment" matched).
        self.place(Eric="Pike House / Kitchen", Malik="Pike House / Kitchen",
                   Bonnie="Bonnie's Apartment / Bonnie's Room")
        self.says(USER, "*The next evening, at Eric's apartment.*")
        self.assertEqual(self.where(USER), "Eric's Apartment")

    def test_stepping_off_a_stool_or_saying_later_is_not_leaving(self):
        # live, dec10c turn 27: after "*Bonnie steps off the stool...*" and
        # "I'll be out before the bass gets loud enough...", Bonnie was out of
        # the Pike house scene.
        here = "Pike House / Kitchen"
        self.place(Eric=here, Bonnie=here, Maddie=here, Malik=here)
        self.says("Bonnie", "*Bonnie steps off the stool, her heeled boots clicking sharply on the tile.*",
                  [event("Bonnie", "leave", None, ["Bonnie"], "Bonnie steps off the stool")])
        self.assertEqual(self.where("Bonnie"), here)
        self.says("Bonnie", "*She tucks the sketchbook under her arm.* \"I'll be out before the bass gets loud "
                            "enough to drown out your spin.\"",
                  [event("Bonnie", "leave", None, ["Bonnie"],
                         "I'll be out before the bass gets loud enough to drown out your spin")])
        self.assertEqual(self.where("Bonnie"), here)
        # Off the stool and out the door is a move.
        self.says("Bonnie", "*Bonnie steps off the stool and heads out the back door.*",
                  [event("Bonnie", "leave", None, ["Bonnie"], "Bonnie steps off the stool and heads out the back door")])
        self.assertNotEqual(self.where("Bonnie"), here)

    def test_toward_a_door_stays_and_toward_a_room_moves(self):
        # Error 80 (Eric, Dec 10; live, dec10f: Bonnie "walks toward the open
        # door" of Malik's room and was unplaced). Toward a door is still in
        # the room; toward another room is in that room now.
        here = "Pike House / Malik's Room"
        self.place(Eric=here, Bonnie=here, Malik=here)
        self.says("Bonnie", "*She hops off the bed and walks toward the open door.*",
                  [event("Bonnie", "leave", None, ["Bonnie"], "walks toward the open door")])
        self.assertEqual(self.where("Bonnie"), here)
        self.says("Bonnie", "*Bonnie walks toward the open door.*",
                  [event("Bonnie", "leave", "open door", ["Bonnie"], "Bonnie walks toward the open door")])
        self.assertEqual(self.where("Bonnie"), here)
        self.place(Eric="Eric's Apartment / Living Room", Bonnie="Eric's Apartment / Living Room")
        self.says("Bonnie", "*Bonnie walks toward the kitchen.*",
                  [event("Bonnie", "leave", None, ["Bonnie"], "Bonnie walks toward the kitchen")])
        self.assertEqual(self.where("Bonnie"), "Eric's Apartment / Kitchen")

    def test_dec10g_kitchen_and_his_room(self):
        # live, dec10g turn 1: "Eric, Bonnie and Maddie have escaped to the
        # kitchen. Malik is upstairs in his room" put Malik, then Eric, in the
        # Upstairs Hallway, and Bonnie and Maddie in no room.
        self.place(Eric="Pike House", Bonnie="Pike House", Maddie="Pike House", Malik="Pike House")
        text = ("*Saturday night at the Pike house. The party is loud in the great room; Eric, Bonnie and Maddie "
                "have escaped to the kitchen. Malik is upstairs in his room with the door shut.*")
        self.says(USER, text, [
            event(n, "present", "here", [n], f"{n}... have escaped to the kitchen") for n in ("Eric", "Bonnie", "Maddie")
        ] + [event("Malik", "arrive", "Upstairs", ["Malik"], "Malik is upstairs in his room with the door shut")])
        self.assertEqual([self.where(n) for n in ("Eric", "Bonnie", "Maddie", "Malik")],
                         ["Pike House / Kitchen"] * 3 + ["Pike House / Malik's Room"])

    def test_her_bedroom_is_in_the_building_she_is_in(self):
        # live, dec10g turn 6: at the Pike house, Bonnie "walks back into her
        # bedroom" and was put in her own apartment across town.
        here = "Pike House / Upstairs Hallway"
        self.place(Eric=here, Bonnie=here)
        self.says("Bonnie", "*Bonnie walks back into her bedroom.*",
                  [event("Bonnie", "leave", None, ["Bonnie"], "Bonnie walks back into her bedroom")])
        self.assertEqual(self.where("Bonnie"), here)

    def test_the_kitchen_exit_is_a_spot(self):
        # live, dec10h: "*She turns toward the kitchen exit*" made a place
        # called "Kitchen Exit".
        kitchen = "Pike House / Kitchen"
        self.place(Eric=kitchen, Bonnie=kitchen)
        for kind, place in (("arrive", "kitchen exit"), ("leave", "kitchen exit"), ("leave", None)):
            self.place(Eric=kitchen, Bonnie=kitchen)
            self.says("Bonnie", "*Bonnie steps back from Malik's door.* \"Tell him.\" *She turns toward the kitchen "
                                "exit, eyes narrowing as the bass thumps through the floorboards.*",
                      [event("Bonnie", kind, place, ["Bonnie"], "She turns toward the kitchen exit")])
            self.assertEqual(self.where("Bonnie"), kitchen, (kind, place))

    def test_the_chair_she_left_is_not_her_leaving(self):
        # live, dec10k: Bonnie "refusing to look at the empty chair Maddie
        # left" unplaced Maddie at the Rat, so she missed Eric's next message.
        self.place(Eric="The Rat", Bonnie="The Rat", Maddie="The Rat")
        for quote in ("the empty chair Maddie left", "Maddie left"):
            self.says("Bonnie", "*Bonnie sets her water bottle down, refusing to look at the empty chair Maddie left.*",
                      [event("Maddie", "leave", None, ["Maddie"], quote)])
            self.assertEqual(self.where("Maddie"), "The Rat", quote)
        self.says("Bonnie", "*After the fight Maddie left.*",
                  [event("Maddie", "leave", None, ["Maddie"], "After the fight Maddie left")])
        self.assertIsNone(self.where("Maddie"))

    def test_sneakers_are_not_sneaking_off(self):
        # live, dec10g turn 16.
        kitchen = "Eric's Apartment / Kitchen"
        self.place(Eric=kitchen, Maddie=kitchen)
        self.says("Maddie", "*Maddie slides off the stool and kicks her sneakers on.*",
                  [event("Maddie", "leave", None, ["Maddie"], "Maddie slides off the stool and kicks her sneakers on")])
        self.assertEqual(self.where("Maddie"), kitchen)
        # live, dec10j turn 17: "leaving it balanced" is the stool, not the room.
        self.says("Maddie", "*Maddie hops off her stool, leaving it balanced precariously on its back legs.*",
                  [event("Maddie", "leave", None, ["Maddie"],
                         "Maddie hops off her stool, leaving it balanced precariously on its back legs")])
        self.assertEqual(self.where("Maddie"), kitchen)
        # Leaving the kitchen is still leaving.
        self.says("Maddie", "*Maddie leaves the kitchen.*",
                  [event("Maddie", "leave", None, ["Maddie"], "Maddie leaves the kitchen")])
        self.assertNotEqual(self.where("Maddie"), kitchen)

    def test_coming_back_to_the_couch_is_back_in_the_scene(self):
        # Error 90, live dec10j turn 17: "*Maddie comes back to the couch.*
        # Maddie, ..." left Maddie in the kitchen (the model read the couch
        # as the place), so she heard Eric as a call from the next room.
        living, kitchen = "Eric's Apartment / Living Room", "Eric's Apartment / Kitchen"
        text = "*Maddie comes back to the couch.* Maddie, has Priya said anything about the two of you lately?"
        for events in ([event("Maddie", "arrive", "couch", ["Maddie"], "Maddie comes back to the couch")],
                       [event("Maddie", "arrive", None, ["Maddie"], "Maddie comes back to the couch")], []):
            self.place(Eric=living, Bonnie=living, Maddie=kitchen)
            self.says(USER, text, events)
            self.assertEqual(self.where("Maddie"), living, events)
        for text in ("*Maddie finally comes back from the kitchen with two sodas.*", "*Maddie returns.*"):
            self.place(Eric=living, Bonnie=living, Maddie=kitchen)
            self.says(USER, text)
            self.assertEqual(self.where("Maddie"), living, text)
        # Back somewhere else, or only on the phone: not here.
        for text in ("*Maddie comes back into the kitchen with a soda.*", "*Maddie heads back to her room.*",
                     "*Maddie walks back home.*", "*Maddie texts that she's coming back.*"):
            self.place(Eric=living, Bonnie=living, Maddie="Eric's Apartment / Balcony")
            self.says(USER, text)
            self.assertEqual(self.where("Maddie"), "Eric's Apartment / Balcony", text)

    def test_a_guest_going_to_bed_takes_the_spare_room(self):
        self.place(Eric="Eric's Apartment / Living Room", Bonnie="Eric's Apartment / Living Room")
        self.says("Bonnie", "\"I'm going to bed. Night, Eric.\"")
        self.assertEqual(self.where("Bonnie"), "Eric's Apartment / Spare Room")

    def test_going_to_bed_with_nowhere_to_sleep_there_is_out_of_the_scene(self):
        self.place(Eric="Pike House / Great Room", Bonnie="Pike House / Great Room")
        self.says("Bonnie", "\"I'm going to bed. Night, boys.\"")
        self.assertIsNone(self.where("Bonnie"))

    def test_going_to_bed_where_they_sleep_moves_nobody(self):
        self.place(Eric="Eric's Apartment / Eric's Room", Bonnie="Eric's Apartment / Eric's Room")
        self.says("Bonnie", "\"I'm going to sleep.\"")
        self.assertEqual(self.where("Bonnie"), "Eric's Apartment / Eric's Room")
        self.place(Malik="Pike House / Malik's Room")
        self.says("Malik", "\"I'm turning in.\"")
        self.assertEqual(self.where("Malik"), "Pike House / Malik's Room")

    def test_driving_home_is_their_home(self):
        # Live, Dec 9 (dec9a_spoken_exit.txt): Maddie's answer at midnight
        # moved nobody before travel verbs counted.
        self.place(Eric="Eric's Apartment / Living Room", Maddie="Eric's Apartment / Living Room",
                   Bonnie="Eric's Apartment / Living Room")
        self.says("Maddie", "\"I'm driving home alone; if you want to crash in there, feel free.\"")
        self.assertEqual(self.where("Maddie"), "Lakeside Village / Maddie's Room")
        self.assertEqual(self.where("Bonnie"), "Eric's Apartment / Living Room")
        self.place(Malik="Eric's Apartment / Living Room")
        self.says("Malik", "\"I'll walk home. Night, guys.\"")
        self.assertEqual(self.where("Malik"), "Malik's Apartment")
        self.place(Maddie="Eric's Apartment / Living Room")
        self.says("Maddie", "\"I'm gonna drive back to Lakeside.\"")
        self.assertEqual(self.where("Maddie"), "Lakeside Village")

    def test_heading_home_is_their_home(self):
        self.place(Eric="Eric's Apartment / Kitchen", Bonnie="Eric's Apartment / Kitchen")
        self.says("Bonnie", "\"Okay, I'm off home. Thanks for dinner.\"")
        self.assertEqual(self.where("Bonnie"), "Bonnie's Apartment")
        # Already home: nothing moves.
        self.place(Malik="Malik's Apartment / Living Room")
        self.says("Malik", "\"I'm heading home.\"")
        self.assertEqual(self.where("Malik"), "Malik's Apartment / Living Room")

    def test_a_place_on_file_by_name_and_a_room_of_the_building(self):
        self.place(Eric="Cobb Stadium", Maddie="Cobb Stadium")
        self.says("Maddie", "\"I'm heading to the Rat. Coming?\"")
        self.assertEqual(self.where("Maddie"), "The Rat")
        self.place(Eric="Eric's Apartment / Living Room", Bonnie="Eric's Apartment / Living Room")
        self.says("Bonnie", "\"I need to go to the bathroom.\"")
        self.assertEqual(self.where("Bonnie"), "Eric's Apartment / Bathroom")


class LiveDec9SceneTests(_Harness, unittest.TestCase):
    """What the Dec 9 live round (dec9a) showed, in Pitch Rivals'
    places.json: the user in the room everyone is in at an opening, Maddie
    stepping out of a huddle, a time skip's guess giving way to a message,
    Eric following Bonnie into the tunnel, and beats read as headers."""

    def setUp(self):
        self.manager = SceneManager(["Bonnie", "Maddie", "Malik"], USER, places=PITCH_PLACES,
                                    pronouns={"Bonnie": "she/her", "Maddie": "she/her", "Malik": "he/him",
                                              "Eric": "he/him"})
        self.calls = []

    # ----- an opening in a building --------------------------------------------

    def test_an_opening_puts_the_user_in_the_room_everyone_is_in(self):
        # dec9a_spoken_exit.txt: Eric stayed in "Eric's Apartment", heard
        # them only as noise, and /continue found nobody with him.
        self.says(USER, "*Thursday night at my apartment. Bonnie, Maddie and Malik are in the living room "
                        "after film review; it's almost midnight and the pizza's gone.*",
                  [event("Bonnie, Maddie and Malik", "present", "living room", ["Bonnie", "Maddie", "Malik"],
                         "Bonnie, Maddie and Malik are in the living room")])
        for name in (USER, "Bonnie", "Maddie", "Malik"):
            self.assertEqual(self.where(name), "Eric's Apartment / Living Room", name)

    def test_not_into_a_bathroom(self):
        self.says(USER, "*Saturday night at my apartment. Bonnie is in the bathroom.*",
                  [event("Bonnie", "present", "bathroom", ["Bonnie"], "Bonnie is in the bathroom")])
        self.assertEqual(self.where("Bonnie"), "Eric's Apartment / Bathroom")
        self.assertEqual(self.where(USER), "Eric's Apartment")

    def test_not_into_someone_elses_room(self):
        self.says(USER, "*Friday night at Lakeside Village. Maddie is in her room.*",
                  [event("Maddie", "present", "her room", ["Maddie"], "Maddie is in her room")])
        self.assertEqual(self.where("Maddie"), "Lakeside Village / Maddie's Room")
        self.assertEqual(self.where(USER), "Lakeside Village")

    def test_two_rooms_leave_the_user_in_the_building(self):
        self.says(USER, "*Saturday night at my apartment. Bonnie is in the kitchen and Malik is in the "
                        "living room.*",
                  [event("Bonnie", "present", "kitchen", ["Bonnie"], "Bonnie is in the kitchen"),
                   event("Malik", "present", "living room", ["Malik"], "Malik is in the living room")])
        self.assertEqual(self.where(USER), "Eric's Apartment")

    # ----- staying in the scene ------------------------------------------------

    def test_stepping_out_of_the_huddle_stays_in_the_game(self):
        # dec9a_long_play.txt turn 6: Maddie missed the whole small-sided game.
        self.place(Eric="Small-Sided Game", Bonnie="Small-Sided Game", Maddie="Small-Sided Game")
        for place in (None, "huddle"):
            self.says("Maddie", "*Maddie steps out of the huddle, her eyes locked on the starting line.* "
                                "\"If you move with me, Coach thinks it's teamwork.\"",
                      [event("Maddie", "leave", place, ["Maddie"], "Maddie steps out of the huddle")])
            self.assertEqual(self.where("Maddie"), "Small-Sided Game", place)
        # Out of the huddle and off somewhere is still a move.
        self.says("Maddie", "*Maddie steps out of the huddle and jogs off to the locker room.*",
                  [event("Maddie", "leave", None, ["Maddie"],
                         "Maddie steps out of the huddle and jogs off to the locker room")])
        self.assertEqual(self.where("Maddie"), "Hecht Athletic Center / Locker Room")

    def test_grabbing_a_bag_is_not_leaving(self):
        # dec9e_places.txt turn 4: "*She grabs her gym bag from the counter
        # and checks the zipper.*" unplaced Maddie from Eric's kitchen.
        kitchen = "Eric's Apartment / Kitchen"
        self.place(Eric=kitchen, Maddie=kitchen)
        self.says("Maddie", "*Maddie grabs her gym bag from the counter and checks the zipper.*",
                  [event("Maddie", "leave", None, ["Maddie"], "Maddie grabs her gym bag from the counter")])
        self.assertEqual(self.where("Maddie"), kitchen)
        self.says("Maddie", "*Maddie grabs her gym bag and heads out.*",
                  [event("Maddie", "leave", None, ["Maddie"], "Maddie grabs her gym bag and heads out")])
        self.assertNotEqual(self.where("Maddie"), kitchen)

    def test_a_time_skip_guess_gives_way_to_a_message(self):
        # dec9a_long_play.txt turn 28: the skip guessed Bonnie somewhere
        # else, and "Bonnie's pass is perfect" at the shoot left her there.
        self.place(Eric="Volta Shoot", Maddie="Volta Shoot")
        self.manager.place("Bonnie", "Cobb Stadium", inferred=True)
        self.assertTrue(self.manager.needs_reading("Bonnie's pass is perfect."))
        self.says(USER, "*Take seven. Bonnie's pass is perfect and Maddie hits the bar.* That's the one.",
                  [event("Bonnie", "present", "here", ["Bonnie"], "Bonnie's pass is perfect")])
        self.assertEqual(self.where("Bonnie"), "Volta Shoot")
        self.assertFalse(self.manager.inferred("Bonnie"))

    def test_a_place_a_message_showed_is_kept(self):
        self.place(Eric="Volta Shoot", Maddie="Volta Shoot", Bonnie="Cobb Stadium")
        self.assertFalse(self.manager.needs_reading("Bonnie's pass is perfect."))
        self.says(USER, "*Take seven. Bonnie's pass is perfect and Maddie hits the bar.* That's the one.",
                  [event("Bonnie", "present", "here", ["Bonnie"], "Bonnie's pass is perfect")])
        self.assertEqual(self.where("Bonnie"), "Cobb Stadium")

    # ----- a beat that opens with a place --------------------------------------

    def test_following_bonnie_into_the_tunnel(self):
        # dec9a_long_play.txt turns 23-24: Bonnie headed for the tunnel, and
        # Eric's beat there wasn't a header, so she missed nine turns.
        self.place(Eric="Home Opener", Bonnie="Home Opener", Maddie="Home Opener")
        self.says("Bonnie", "\"Sure, babe.\" *Bonnie adjusts her jacket as she turns to head for the tunnel.*",
                  [event("Bonnie", "leave", "", ["Bonnie"], "she turns to head for the tunnel")])
        self.assertEqual(self.where("Bonnie"), "Tunnel")
        self.says(USER, "*In the tunnel, Dana Kim holds up her phone: FSU's captain on a podcast, saying "
                        "Miami's midfield \"eats itself\" and naming them both.* You two should hear this.")
        for name in (USER, "Bonnie", "Maddie"):
            self.assertEqual(self.where(name), "Tunnel", name)

    def test_the_two_of_them_come_along_after_the_users_own_move(self):
        self.place(Eric="Home Opener", Bonnie="Tunnel", Maddie="Home Opener")
        self.says(USER, "*In the tunnel, Dana Kim holds up her phone, naming them both.* You two should hear this.",
                  [event("I", "arrive", "tunnel", [USER], "In the tunnel")])
        self.assertEqual(self.where(USER), "Tunnel")
        self.assertEqual(self.where("Maddie"), "Tunnel")

    def test_a_lead_that_is_no_place_the_story_knows_moves_nobody(self):
        self.place(Eric="Home Opener", Bonnie="Home Opener", Maddie="Home Opener")
        for text in ("*In the meantime, the rain picks up.*", "*At last, the whistle goes.*",
                     "*In the tunnel, Dana Kim holds up her phone.*"):     # nobody has gone there
            self.says(USER, text)
            self.assertEqual(self.where(USER), "Home Opener", text)

    def test_a_lead_naming_another_room_is_what_they_hear(self):
        self.place(Eric="Eric's Apartment / Living Room", Bonnie="Eric's Apartment / Living Room")
        self.says(USER, "*In the kitchen, the kettle starts to whistle.*")
        self.assertEqual(self.where(USER), "Eric's Apartment / Living Room")

    def test_a_lead_from_the_places_file(self):
        self.place(Eric="Cobb Stadium", Bonnie="Cobb Stadium", Maddie="Cobb Stadium")
        self.says(USER, "*At the Rat, the quiz has already started and both of them want the buzzer.*")
        for name in (USER, "Bonnie", "Maddie"):
            self.assertEqual(self.where(name), "The Rat", name)

    def test_only_the_lead_is_the_place(self):
        self.place(Eric="Home Opener", Maddie="Home Opener", Bonnie="Tunnel")
        self.says(USER, "*In the tunnel, Dana mentions the Rat.*")
        self.assertEqual(self.where(USER), "Tunnel")

    def test_heading_for_somewhere_is_where_they_went(self):
        self.assertEqual(SceneManager._destination("she turns to head for the tunnel"), "Tunnel")
        self.assertEqual(SceneManager._destination("Maddie heads for the locker room"), "Locker Room")
        self.assertEqual(SceneManager._destination("she waits for the bus"), "")

    # ----- headers -------------------------------------------------------------

    def test_beats_are_not_headers(self):
        # Each of these put Eric in a place of that name, away from everyone.
        for beat in ("The lights flicker.", "A door slams somewhere.", "Rain.", "The shelf topples!",
                     "Back with the group.", "Finally, the whistle.", "In the meantime, the rain picks up.",
                     "Meanwhile, the locker room.", "At last, the whistle goes."):
            self.assertIsNone(SceneManager._parse_header(beat), beat)
        self.place(Eric="Cobb Stadium", Bonnie="Cobb Stadium")
        self.says(USER, "*The lights flicker.* Did you see that?")
        self.assertEqual(self.where(USER), "Cobb Stadium")

    def test_headers_that_open_with_where(self):
        parse = SceneManager._parse_header
        self.assertEqual(parse("Monday, back in Miami."), ("Miami", True))     # was "Back"
        self.assertEqual(parse("Back at my apartment."), ("My Apartment", False))
        self.assertEqual(parse("In the tunnel."), ("Tunnel", False))
        self.assertEqual(parse("Saturday, the home opener."), ("Home Opener", True))
        self.assertEqual(parse("Monday morning, Hecht."), ("Hecht", True))
        self.assertEqual(parse("That evening at The Rat, the campus bar."), ("The Rat", True))
        self.assertEqual(parse("Outside, by the parking lot fence."), ("Outside", False))
        self.assertEqual(parse("Second half."), ("", False))
        self.place(Eric="Cobb Stadium", Bonnie="Cobb Stadium", Maddie="Cobb Stadium")
        self.says(USER, "*Back at my apartment. Bonnie and Maddie are on the couch.* Okay, film time.")
        for name in (USER, "Bonnie", "Maddie"):
            self.assertEqual(self.where(name), "Eric's Apartment", name)



class OverToSomeoneTests(_Harness, unittest.TestCase):
    """Error 99 (live, dec10r): "*Eric jogs back to the defender from
    earlier.*" put Eric in a place called "Defender", and nobody heard him."""

    def setUp(self):
        self.manager = SceneManager(NAMES, USER, pronouns=PRONOUNS)
        self.calls = []

    def test_over_to_someone_by_role_stays_in_the_scene(self):
        self.place(Eric="Cobb Stadium", Jordan="Cobb Stadium")
        for line in ("Eric jogs back to the defender from earlier", "Eric walks over to a nervous-looking freshman",
                     "Eric heads to the bartender"):
            self.says(USER, f"*{line}.* Hey.", [event("Eric", "leave", None, ["Eric"], line)])
            self.assertEqual(self.where("Eric"), "Cobb Stadium", line)
        # A place is still a place.
        self.says(USER, "*Eric walks to the parking lot.*",
                  [event("Eric", "leave", None, ["Eric"], "Eric walks to the parking lot")])
        self.assertEqual(self.where("Eric"), "Parking Lot")


if __name__ == "__main__":
    unittest.main()
