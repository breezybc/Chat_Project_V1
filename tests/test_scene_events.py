"""Offline tests for scene tracking (Dec 7): the model lists events, Python
decides who they concern, and a missing location means "not in the user's
scene" once the user is somewhere."""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import scene_manager  # noqa: E402
from memory import present_at  # noqa: E402
from scene_manager import SceneManager  # noqa: E402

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
        self.assertEqual(state(), {"Eric": "Cobb Stadium", "Bonnie": "Cobb Stadium", "Maddie": "Cobb Stadium",
                                   "Malik": "Cobb Stadium"})   # the first location brings everyone
        self.run_message("Eric", [narr("Friday, the small-sided game. Coach puts Bonnie and Maddie on one team "
                                       "against the starting back line and grades them as a pair.")], [])
        # A time skip: Malik keeps his place here; time_skip.py then places
        # him plausibly (task 15). He isn't in Eric's new scene either way.
        self.assertEqual(state(), {"Eric": "Small-Sided Game", "Bonnie": "Small-Sided Game",
                                   "Maddie": "Small-Sided Game", "Malik": "Cobb Stadium"})
        self.run_message("Eric", [narr("After practice, the training room. Bonnie is on the table, alone with Eric, "
                                       "untying her right boot slowly.")],
                         [here("Bonnie", ["Bonnie"])])
        self.assertEqual(state(), {"Eric": "Training Room", "Bonnie": "Training Room",
                                   "Maddie": "Small-Sided Game", "Malik": "Cobb Stadium"})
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
        self.assertEqual(state(), {"Eric": "Home Opener", "Bonnie": "Home Opener", "Maddie": "Home Opener",
                                   "Malik": "Outside"})
        for text in ("Second half. Maddie wins the ball back in midfield and puts Bonnie through for the second "
                     "goal. Miami wins 2-0.",
                     "In the tunnel, Dana Kim holds up her phone: FSU's captain on a podcast, saying Miami's "
                     "midfield \"eats itself\" and naming them both."):
            self.run_message("Eric", [narr(text)], [])
            self.assertEqual(self.where("Eric"), "Home Opener")
        self.run_message("Eric", [narr("Monday, the Volta shoot. The brand wants a joint skills video and will only "
                                       "use takes where both of them land the trick: a give-and-go into a crossbar "
                                       "hit.")], [])
        self.assertEqual(state(), {"Eric": "Volta shoot", "Bonnie": "Volta shoot", "Maddie": "Volta shoot",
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

    def test_first_location_brings_the_unestablished_scene_along(self):
        self.run_message("Eric", [narr("I walk into the cafe.")], [event("I", "arrive", "Cafe", ["Eric"])])
        self.assertEqual([self.where(n) for n in NAMES], ["Cafe"] * 3)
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


if __name__ == "__main__":
    unittest.main()
