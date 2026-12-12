"""Offline tests for time skips (time_skip.py, ROADMAP task 15; Eric, Dec 7
and Dec 8): detecting a skip, placing people plausibly instead of unplacing
them, the one model call for the people Python can't place, its checks, and
what the engine does with it (memory, the scene, a Meanwhile for someone up
to something at night, and only then: Eric, Dec 8, 3:27 PM). Every model
call is faked."""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

import time_skip  # noqa: E402
from places import Places  # noqa: E402
from scene_manager import SceneManager  # noqa: E402
from test_persistence import CAST, USER, EngineTestCase  # noqa: E402

NAMES = ["Alex", "Jordan", "Taylor"]


def narr(text):
    return {"type": "narration", "text": text}


def say(text):
    return {"type": "dialogue", "text": text}


class DetectTests(unittest.TestCase):
    def detect(self, *segments):
        return time_skip.detect(list(segments))

    def test_headers_and_opening_phrases(self):
        cases = {
            "The next morning, the film room.": (1, "morning"),
            "Later that night, home.": (0, "night"),
            "That evening at The Rat, the campus bar.": (0, "evening"),
            "Saturday, the home opener.": (1, None),
            "Two days later, everyone meets again at the field.": (2, None),
            "Later that night, Eric texts Bonnie.": (0, "night"),
            "A week later, the team flies to Durham.": (7, None),
        }
        for text, (days, part) in cases.items():
            found = self.detect(narr(text))
            self.assertIsNotNone(found, text)
            self.assertEqual((found["days"], found["part"]), (days, part), text)

    def test_any_count_of_days(self):
        # Dec 8: "Ten days later" and "3 days later" weren't read as skips.
        cases = {"Ten days later.": 10, "3 days later, the Rat.": 3, "A month later.": 30,
                 "A couple of days later.": 2, "Seven days later.": 7}
        for text, days in cases.items():
            found = self.detect(narr(text))
            self.assertIsNotNone(found, text)
            self.assertEqual(found["days"], days, text)

    def test_skip_command_headers(self):
        # /skip (Dec 8) narrates a header for the user, always one detect reads.
        cases = {
            "night": "Later that night", "tonight": "Later that night", "evening": "That evening",
            "afternoon": "Later that afternoon", "next morning": "Next morning", "tomorrow": "Next morning",
            "next day": "The next day", "tomorrow night": "The next night", "a week": "A week later",
            "2 days": "Two days later", "10 days": "Ten days later", "a month": "A month later",
            "two hours": "Two hours later", "Saturday": "Saturday", "saturday morning": "Saturday morning",
            "next morning, the film room": "Next morning, the film room",
            "3 days at the Rat": "Three days later, at the Rat",
            "Saturday, the home opener": "Saturday, the home opener",
            "night, Bonnie's room": "Later that night, at Bonnie's room",
        }
        for argument, header in cases.items():
            self.assertEqual(time_skip.header_for(argument), header, argument)
            self.assertIsNotNone(self.detect(narr(header + ".")), header)
        for argument in ("", "blah", "the Rat", "*"):
            self.assertIsNone(time_skip.header_for(argument), argument)

    def test_what_is_not_a_skip(self):
        self.assertIsNone(self.detect(say('"See you tomorrow."')))
        self.assertIsNone(self.detect(narr("Alex walks to the door.")))
        self.assertIsNone(self.detect(narr("I grab a coffee."), narr("Later, we talk.")))   # not the opening

    def test_the_decision_check_adds_days(self):
        self.assertEqual(time_skip.merge(None, 0), None)
        self.assertEqual(time_skip.merge(None, 2), {"days": 2, "part": None, "phrase": ""})
        found = time_skip.merge(self.detect(narr("Later that night, home.")), 1)
        self.assertEqual((found["days"], found["part"]), (1, "night"))
        # live, dec10i: no word of time passing, no skip from the days alone.
        text = "Eric's apartment. Bonnie and Maddie are on the couch. Malik isn't coming tonight."
        self.assertIsNone(time_skip.merge(None, 1, text))
        self.assertEqual(time_skip.merge(None, 2, "Two days pass.")["days"], 2)
        self.assertEqual(time_skip.merge(None, 1, "We meet up the following afternoon.")["days"], 1)

    def test_resting_places(self):
        for label in ("Dorm", "Bonnie's room", "Team Hotel / Room 214", "Malik's Apartment", "Pike House"):
            self.assertTrue(time_skip.resting(label), label)
        for label in ("The Rat", "Cobb Stadium", "Film Room", "Outside", "Locker Room"):
            self.assertFalse(time_skip.resting(label), label)
        places = Places([{"label": "Hall 4", "name": "Hall 4", "kind": "dorm"},
                         {"label": "Studio", "name": "Studio", "owner": "Alex"}])
        self.assertTrue(time_skip.resting("Hall 4", places))
        self.assertTrue(time_skip.resting("Studio", places))


class PlanTests(unittest.TestCase):
    """Python's rules, the one call, and its checks."""

    def setUp(self):
        self.manager = SceneManager(NAMES, "Eric")
        self.calls = []
        self.answer = {"people": []}

    def place(self, **locations):
        for name, location in locations.items():
            self.manager.state["characters"][name]["location"] = location

    def ask(self, system, prompt):
        self.calls.append((system, prompt))
        return json.dumps(self.answer)

    def plan(self, text, eric=None, moved=(), reasons=None, private=(), routine=None, doing=None):
        before = self.manager.snapshot()
        if eric:
            self.manager.state["characters"]["Eric"]["location"] = eric
        skip = time_skip.detect([narr(text)])
        person = (lambda name: {"routine": (routine or {}).get(name, ""), "lines": [],
                                "doing": (doing or {}).get(name, "")})
        return time_skip.plan(skip, self.manager, before, moved, reasons or {}, ask=self.ask, person=person,
                              private=private)["placements"]

    def test_python_settles_the_easy_cases_without_a_call(self):
        self.place(Eric="Cafe", Alex="Cafe", Jordan="Taylor's Dorm", Taylor="Taylor's Dorm")
        found = self.plan("Later that evening.")
        self.assertEqual(self.calls, [])
        self.assertEqual(found["Alex"]["basis"], "with the user")          # the user didn't move
        self.assertEqual((found["Jordan"]["location"], found["Jordan"]["basis"]), ("Taylor's Dorm", "stayed"))
        self.assertFalse(found["Jordan"]["asleep"])

    def test_at_night_people_resting_away_from_the_user_sleep(self):
        self.place(Eric="Cafe", Alex="Cafe", Jordan="Jordan's Apartment", Taylor=None)
        found = self.plan("Later that night.")
        self.assertTrue(found["Jordan"]["asleep"])
        self.assertEqual(found["Jordan"]["doing"], "asleep")
        self.assertFalse(found["Alex"]["asleep"])                          # with the user
        self.assertEqual((found["Taylor"]["location"], found["Taylor"]["basis"]), (None, "unplaced"))

    def test_within_the_day_an_activity_place_is_kept_as_a_guess(self):
        self.place(Eric="Cafe", Alex="Cobb Stadium")
        found = self.plan("Later that afternoon.")
        self.assertEqual((found["Alex"]["location"], found["Alex"]["inferred"]), ("Cobb Stadium", True))
        self.assertEqual(self.calls, [])

    def test_overnight_the_model_places_each_person(self):
        self.place(Eric="The Rat", Alex="The Rat", Jordan="The Rat", Taylor="Library")
        self.answer = {"people": [
            {"name": "Alex", "location": "Cobb Stadium", "basis": "routine", "doing": "early lifting"},
            {"name": "Jordan", "location": "Jordan's place", "basis": "home"},
            {"name": "Taylor", "location": "Narnia", "basis": "story"},
        ]}
        found = self.plan("The next morning, the film room.", eric="Film Room",
                          routine={"Alex": "Lifts at Cobb Stadium early in the morning."})
        system, prompt = self.calls[0]
        self.assertIn("Never put anyone at Eric's new place", system)
        self.assertIn("Eric IS NOW AT: Film Room (just arrived there)", prompt)
        self.assertIn("- Alex (with Jordan): was at The Rat. Routine: Lifts at Cobb Stadium", prompt)
        # Together at the bar, each goes their own way.
        self.assertEqual([found[name]["location"] for name in ("Alex", "Jordan")], ["Cobb Stadium", "Jordan's place"])
        self.assertTrue(found["Alex"]["inferred"])
        # Narnia is no known place: overnight, not established.
        self.assertEqual((found["Taylor"]["location"], found["Taylor"]["basis"]), (None, "unplaced"))

    def test_a_group_keeps_a_place_they_stayed_at_but_not_a_home(self):
        """Dry run, Dec 8: Maddie going home sent Bonnie and Malik to
        "Maddie's place" too."""
        self.place(Eric="Cafe", Alex="The Rat", Jordan="The Rat", Taylor="The Rat")
        self.answer = {"people": [{"name": "Alex", "location": "The Rat", "basis": "stayed",
                                   "doing": "closing the bar down"}]}
        found = self.plan("Later that night.")
        self.assertEqual([found[name]["location"] for name in NAMES], ["The Rat"] * 3)
        self.assertEqual(found["Jordan"]["doing"], "")                   # Alex's doing is his own
        self.calls = []
        self.answer = {"people": [{"name": "Alex", "location": "home", "basis": "home", "asleep": True}]}
        found = self.plan("Later that night.")
        self.assertEqual(found["Alex"]["location"], "Alex's place")
        self.assertEqual([found[name]["location"] for name in ("Jordan", "Taylor")], [None, None])

    def test_a_place_seen_earlier_and_one_the_routine_names_are_known(self):
        """Dry run, Dec 8: "Cobb Stadium" was refused at night because
        nobody was there any more, and "Football Facility" because the
        routine says "football facilities"."""
        self.place(Eric="Cafe", Alex="The Rat", Jordan="Library", Taylor="Outside")
        self.answer = {"people": [
            {"name": "Alex", "location": "Cobb Stadium", "basis": "stayed"},
            {"name": "Jordan", "location": "Football Facility", "basis": "routine"},
        ]}
        before = self.manager.snapshot()
        skip = time_skip.detect([narr("Two days later.")])
        person = (lambda name: {"routine": "Film study at the football facilities early." if name == "Jordan"
                                else "", "lines": []})
        found = time_skip.plan(skip, self.manager, before, (), {}, ask=self.ask, person=person,
                               known=["Cobb Stadium", None, "The Rat"])["placements"]
        self.assertIn("KNOWN PLACES: The Rat, Library, Outside, Cafe, Cobb Stadium", self.calls[0][1])
        self.assertEqual((found["Alex"]["location"], found["Jordan"]["location"]),
                         ("Cobb Stadium", "Football Facility"))

    def test_nobody_stays_at_a_bar_into_another_day(self):
        """Live, dec8e: "Two days later", Malik "probably The Rat (stayed;
        finishing his drink)"."""
        self.place(Eric="Cafe", Alex="The Rat", Jordan="Library", Taylor="Outside")
        self.answer = {"people": [{"name": "Alex", "location": "The Rat", "basis": "stayed"}]}
        before = self.manager.snapshot()
        result = time_skip.plan(time_skip.detect([narr("Two days later.")]), self.manager, before, (), {},
                                ask=self.ask, person=lambda name: {"routine": "", "lines": []})
        self.assertIsNone(result["placements"]["Alex"]["location"])
        # Later the same day, staying on is fine.
        self.answer = {"people": [{"name": "Alex", "location": "The Rat", "basis": "stayed"}]}
        result = time_skip.plan(time_skip.detect([narr("An hour later.")]), self.manager, before, (), {},
                                ask=self.ask, person=lambda name: {"routine": "", "lines": []})
        self.assertEqual(result["placements"]["Alex"]["location"], "The Rat")

    def test_answers_are_checked(self):
        self.place(Eric="The Rat", Alex="The Rat", Jordan="Library", Taylor="Outside")
        self.answer = {"people": [
            {"name": "Alex", "location": "Film Room", "basis": "story"},          # where Eric just arrived
            {"name": "Jordan", "location": "home", "basis": "home", "asleep": True},
            {"name": "Taylor", "location": "her agent's office", "basis": "story"},
        ]}
        private = [{"text": "Taylor has an agent.", "known_by": ["Taylor"], "keys": ["agent"]}]
        found = self.plan("The next morning, the film room.", eric="Film Room", private=private)
        self.assertIsNone(found["Alex"]["location"])
        self.assertEqual(found["Jordan"]["location"], "Jordan's place")
        self.assertFalse(found["Jordan"]["asleep"])                        # mornings wake everyone
        self.assertIsNone(found["Taylor"]["location"])

    def test_a_spot_in_a_room_and_a_second_story_move_are_refused(self):
        self.place(Eric="Cafe", Alex="The Rat", Jordan="Library", Taylor="Outside")
        self.answer = {"people": [
            {"name": "Alex", "location": "Library", "basis": "story"},
            {"name": "Jordan", "location": "The Rat", "basis": "story"},
            {"name": "Taylor", "location": "Cafe / counter", "basis": "routine"},
        ]}
        found = self.plan("Two days later.")
        self.assertEqual(found["Alex"]["location"], "Library")
        self.assertIsNone(found["Jordan"]["location"])                     # only one story move a skip
        self.assertIsNone(found["Taylor"]["location"])

    def test_someone_with_something_to_do_may_stay_up(self):
        """Eric, Dec 8: at night someone with something relevant to do might
        not go straight to sleep. Eric, 3:27 PM: that is a relevant activity
        or a serious concern at home, here a strong feeling."""
        self.place(Eric="Cafe", Alex="Dorm", Jordan="Dorm", Taylor="Dorm")
        self.answer = {"people": [
            {"name": "Alex", "location": "Cobb Stadium", "basis": "initiative",
             "doing": "shooting free kicks under the lights", "asleep": True},
            {"name": "Jordan", "location": "Dorm", "basis": "initiative", "doing": "texting"},
        ]}
        reasons = {"Alex": ["set on: Beat Jordan's free-kick record",
                            "feels humiliated by Jordan, strongly: Jordan beat his record in front of the team",
                            "goal: Win"],
                   "Jordan": ["set on: Win the starting spot", "goal: Win"]}
        found = self.plan("Later that night.", reasons=reasons,
                          routine={"Alex": "Practises free kicks at Cobb Stadium."})
        system, prompt = self.calls[0]
        self.assertIn("- Alex (with Jordan, Taylor): was at Dorm. Routine: Practises free kicks at Cobb Stadium. "
                      "REASONS TO STAY UP: feels humiliated by Jordan, strongly: Jordan beat his record", prompt)
        self.assertNotIn("free-kick record", prompt)                      # a plain aim keeps nobody up
        self.assertNotIn("goal: Win", prompt)                             # nor does a card goal
        self.assertNotIn("- Jordan", prompt)                              # nothing tonight: Python puts them to bed
        self.assertIn("It is night.", system)
        self.assertIn('"initiative" (staying up for a reason)', system)
        self.assertEqual((found["Alex"]["location"], found["Alex"]["basis"], found["Alex"]["asleep"]),
                         ("Cobb Stadium", "initiative", False))
        self.assertTrue(found["Alex"]["acting_on"].startswith("feels humiliated by Jordan, strongly"))
        self.assertTrue(found["Jordan"]["asleep"] and found["Taylor"]["asleep"])
        self.assertEqual(found["Jordan"]["acting_on"], "")

    def test_nothing_tonight_means_sleep(self):
        """Eric, Dec 8, 3:27 PM: initiative doesn't run on every night skip.
        A plain aim, an ordinary promise, a milder feeling, a warm one however
        strong, or a card goal: they go to sleep, and nobody is asked."""
        self.place(Eric="Cafe", Alex="Alex's Dorm", Jordan="Jordan's Apartment", Taylor="Taylor's Dorm")
        reasons = {"Alex": ["set on: Beat Jordan's free-kick record", "promised: Bring Taylor the stats sheet"],
                   "Jordan": ["feels hurt by Alex: Alex laughed at his miss",
                              "feels grateful to Taylor, strongly: Taylor covered for him"],
                   "Taylor": ["remembers: Alex scored twice", "goal: Make the national team"]}
        found = self.plan("Later that night.", reasons=reasons)
        self.assertEqual(self.calls, [])
        self.assertEqual([(found[name]["basis"], found[name]["asleep"]) for name in NAMES], [("stayed", True)] * 3)
        self.assertTrue(time_skip.serious("feels betrayed by Alex, deeply: he told the coach"))
        self.assertFalse(time_skip.serious("feels impressed by Alex, deeply: that goal"))

    def test_out_tonight_holds_only_while_still_out(self):
        """Live, dec8f: Bonnie, out at the Rat, was placed at home
        "sketching" and still acted on "out tonight: at The Rat"."""
        self.place(Eric="Cafe", Alex="Alex's Dorm", Jordan="Pike Party", Taylor="Library")
        self.answer = {"people": [
            {"name": "Jordan", "location": "Jordan's Apartment", "basis": "initiative", "doing": "sketching"}]}
        found = self.plan("Later that night.")
        self.assertEqual(found["Jordan"]["acting_on"], "")
        self.assertNotEqual(found["Jordan"]["basis"], "initiative")
        self.assertTrue(found["Jordan"]["asleep"])

    def test_a_plan_for_tonight_or_a_night_out(self):
        """Eric, Dec 8, 3:27 PM: a relevant activity such as partying: a
        plan for tonight, being out at a party, a bar or a club, or still out
        partying where they were (the call's reading, checked)."""
        self.place(Eric="Cafe", Alex="Alex's Dorm", Jordan="Pike Party", Taylor="The Rat")
        reasons = {"Alex": ["promised: Meet Jordan at the Pike party tonight"]}
        self.answer = {"people": [
            {"name": "Alex", "location": "Pike Party", "basis": "initiative", "doing": "looking for Jordan"},
            {"name": "Jordan", "location": "Pike Party", "basis": "initiative", "doing": "dancing on a table"},
            {"name": "Taylor", "location": "The Rat", "basis": "initiative", "doing": "still partying with the team"},
        ]}
        found = self.plan("Later that night.", reasons=reasons)
        prompt = self.calls[0][1]
        self.assertIn("- Alex: was at Alex's Dorm. REASONS TO STAY UP: promised: Meet Jordan at the Pike party "
                      "tonight", prompt)
        self.assertIn("- Jordan: was at Pike Party. REASONS TO STAY UP: out tonight: at Pike Party", prompt)
        self.assertIn("- Taylor: was at The Rat.", prompt)                # out at night: the call places her
        self.assertNotIn("The Rat. REASONS", prompt)                      # "The Rat" doesn't say bar
        self.assertEqual([found[name]["basis"] for name in NAMES], ["initiative"] * 3)
        self.assertEqual(found["Taylor"]["acting_on"], "out tonight: still partying with the team at The Rat")
        self.assertFalse(any(found[name]["asleep"] for name in NAMES))
        # What the last skip found them doing counts too.
        self.assertEqual(time_skip.night_reasons([], "Outside", "bar-hopping with the team"),
                         ["out tonight: bar-hopping with the team at Outside"])
        # Up late somewhere that is no night out, with nothing tonight: no initiative.
        self.calls = []
        self.place(Alex="Alex's Dorm", Jordan="Jordan's Apartment", Taylor="Library")
        self.answer = {"people": [{"name": "Taylor", "location": "Library", "basis": "initiative",
                                   "doing": "studying late"}]}
        found = self.plan("Later that night.")
        self.assertEqual((found["Taylor"]["basis"], found["Taylor"]["acting_on"]), ("routine", ""))

    def test_only_a_night_skip_offers_initiative(self):
        """Eric, Dec 8, 3:27 PM: initiative doesn't run on every time skip.
        A morning, an evening or a day count places people with no
        initiative, whatever their reasons."""
        reasons = {"Alex": ["feels betrayed by Jordan, deeply: Jordan told the coach",
                            "promised: Meet Taylor at the party tonight"],
                   "Jordan": ["feels hurt by Alex, strongly: Alex laughed at him"]}
        for text in ("The next morning.", "That evening.", "Two days later.", "Saturday afternoon, the gym."):
            self.calls = []
            self.place(Eric="Cafe", Alex="The Rat", Jordan="Jordan's Apartment", Taylor="Library")
            self.answer = {"people": [{"name": "Alex", "location": "The Rat", "basis": "initiative",
                                       "doing": "drinking alone"}]}
            found = self.plan(text, reasons=reasons)
            with self.subTest(text):
                self.assertEqual([found[name]["acting_on"] for name in NAMES], [""] * 3)
                self.assertNotIn("initiative", [found[name]["basis"] for name in NAMES])
                self.assertNotIn("Jordan", [prompt.split(":")[0] for _, prompt in self.calls])
                for system, prompt in self.calls:
                    self.assertNotIn("REASONS TO STAY UP", prompt)
                    self.assertNotIn('"initiative"', system)
                    self.assertIn("Nobody acts on their own at this skip", system)

    def test_the_message_itself_wins(self):
        self.place(Eric="The Rat", Alex="The Rat", Jordan="The Rat")
        found = self.plan("The next morning, the film room.", eric="Film Room", moved=["Alex"])
        self.assertNotIn("Alex", found)


ROUTINE_CAST = [dict(CAST[0], routine="Lifts at Cobb Stadium early in the morning; shoots free kicks there at night."),
                CAST[1], CAST[2]]


class EngineTimeSkipTests(EngineTestCase):
    STORY_SETTINGS = {"agency": False}

    def setUp(self):
        super().setUp()
        self.store.sync_story("Test Story", ROUTINE_CAST, USER, settings={"agency": False})
        # A playthrough copies the cards when it starts (Dec 11): a new one.
        self.thread_id = self.store.create_thread(self.story_id)
        self.conv = self.open()
        updates = self.models.scene_updates
        updates["meet at the Rat"] = [{"character": n, "location": "The Rat"} for n in ("Eric", "Alex", "Jordan")] \
            + [{"character": "Taylor", "location": "Taylor's Dorm"}]
        self.say("*Alex, Jordan and I meet at the Rat. Taylor stays back at Taylor's Dorm.*", "Alex")
        self.manager = self.conv.scene_manager
        self.assertEqual(self.manager.location_of("Taylor"), "Taylor's Dorm")

    def skips(self):
        return [e for e in self.events if e["type"] == "time_skip"]

    def test_night_to_morning(self):
        self.models.time_skip_replies = [{"people": [
            {"name": "Alex", "location": "Cobb Stadium", "basis": "routine", "doing": "early lifting"}]}]
        self.say("*The next morning, the film room.* Anyone?")
        manager = self.manager
        self.assertEqual(manager.location_of("Eric"), "Film Room")
        # Jordan, with no answer of his own, isn't established overnight.
        self.assertEqual([manager.location_of(n) for n in NAMES], ["Cobb Stadium", None, "Taylor's Dorm"])
        self.assertTrue(manager.inferred("Alex"))
        self.assertFalse(manager.inferred("Taylor"))                     # established, kept
        self.assertEqual(manager.eligible_characters()[0], [])           # nobody followed Eric
        self.assertIn("- Alex: probably Cobb Stadium", manager.describe())
        self.assertEqual(self.conv.memory.day, 1)
        [event] = self.skips()
        self.assertEqual((event["days"], event["part"], event["asked"]), (1, "morning", ["Alex", "Jordan"]))
        self.assertEqual(self.rows()[-1]["scene_state"], manager.snapshot())   # saved with the user message
        self.assertEqual(self.conv.character_state.doing("Alex"), "early lifting")

        self.conv.retry()                                                 # keeps the placements, no new call
        self.assertEqual(len(self.models.time_skip_prompts), 1)
        self.assertEqual(manager.location_of("Alex"), "Cobb Stadium")
        self.conv.undo_last_turn()
        self.assertEqual(self.manager.location_of("Alex"), "The Rat")
        self.assertEqual(self.conv.memory.day, 0)

    def test_a_guess_that_keeps_someone_where_they_were_is_still_a_guess(self):
        # live, dec10d: "probably Bonnie's Apartment (home; asleep)" left her
        # where she was, unmarked, so Eric's narration showing her at the Pike
        # house didn't move her.
        self.models.time_skip_replies = [{"people": [
            {"name": "Jordan", "location": "The Rat", "basis": "routine", "doing": "closing shift"}]}]
        self.say("*The next morning, the film room.* Anyone?")
        self.assertEqual(self.manager.location_of("Jordan"), "The Rat")
        self.assertTrue(self.manager.inferred("Jordan"))

    def test_a_skip_ends_eavesdropping(self):
        # Nobody is still pressed to a door the next morning, or still being
        # reminded they were caught at one (perception, Dec 8).
        people = self.manager.state["characters"]
        people["Jordan"]["listening"] = "The Rat / Back Room"
        people["Alex"]["caught_listening"] = {"room": "The Rat / Back Room", "by": "Taylor", "left": 6}
        self.say("*The next morning, the film room.* Anyone?")
        self.assertNotIn("listening", self.manager.state["characters"]["Jordan"])
        self.assertNotIn("caught_listening", self.manager.state["characters"]["Alex"])
        self.assertNotIn("listening", self.rows()[-1]["scene_state"]["characters"]["Jordan"])

    def test_a_skip_closes_the_scene_for_memory_first(self):
        self.models.memory_replies = [{"memories": [{"kind": "event", "importance": 3,
                                                     "text": "Alex bet Jordan a round on the trivia final."}]}]
        self.say("*The next morning, the film room.* Anyone?")
        self.assertEqual(len(self.models.memory_prompts), 1)
        self.assertLess(self.events.index(next(e for e in self.events if e["type"] == "memory")),
                        self.events.index(self.skips()[0]))
        self.assertIn("Alex bet Jordan", self.conv.memory.describe())

    def test_someone_up_to_something_at_night_gets_a_cut_away(self):
        self.conv.character_state.set_aim("Alex", "Wants to beat Jordan's free-kick record tonight", "x",
                                          day=0, count=2)
        self.conv._save_character_state(self.conv.history[-1])
        self.models.time_skip_replies = [{"people": [
            {"name": "Alex", "location": "Cobb Stadium", "basis": "initiative",
             "doing": "shooting free kicks under the lights", "reason": "He wants that record."},
            {"name": "Jordan", "location": "Jordan's place", "basis": "home", "doing": "asleep", "asleep": True},
        ]}]
        self.say("*Later that night, home.*")
        self.assertEqual(self.manager.location_of("Eric"), "Home")
        self.assertEqual(self.manager.location_of("Jordan"), "Jordan's place")
        self.assertEqual(self.manager.state["characters"]["Jordan"]["participation"], "unavailable")
        self.assertEqual(self.conv.memory.day, 0)
        self.assertIn("REASONS TO STAY UP: set on: Wants to beat Jordan's free-kick record tonight",
                      self.models.time_skip_prompts[0][1])
        meanwhile = [e for e in self.events if e["type"] == "meanwhile"]
        self.assertEqual([(e["speaker"], e["location"]) for e in meanwhile], [("Alex", "Cobb Stadium")])
        last = self.rows()[-1]
        self.assertEqual((last["speaker"], last["focus_location"]), ("Alex", "Cobb Stadium"))
        prompt = self.models.turn_prompts[-1][1]
        self.assertIn("- Doing right now: shooting free kicks under the lights.", prompt)
        self.assertIn("MEANWHILE: Alex acts on Alex's own reason (set on: Wants to beat Jordan's free-kick record "
                      "tonight", prompt)
        # /retry runs the cut-away again, opened by Alex.
        self.conv.retry()
        self.assertEqual([e["speaker"] for e in self.events if e["type"] == "meanwhile"], ["Alex", "Alex"])
        self.assertEqual(self.rows()[-1]["speaker"], "Alex")
        # The morning wakes Jordan.
        self.say("*The next morning.*")
        self.assertEqual(self.manager.state["characters"]["Jordan"]["participation"], "available")

    def test_what_they_stayed_up_for_comes_up_when_the_user_finds_them(self):
        """Initiative when it's relevant to the scene (Eric, Dec 8): Eric
        finds Alex at the stadium that night, still at it, and Alex brings
        it up without being asked."""
        self.conv.character_state.set_aim("Alex", "Wants to beat Jordan's free-kick record tonight", "x",
                                          day=0, count=2)
        self.conv._save_character_state(self.conv.history[-1])
        self.models.time_skip_replies = [{"people": [
            {"name": "Alex", "location": "Cobb Stadium", "basis": "initiative",
             "doing": "shooting free kicks under the lights"},
            {"name": "Jordan", "location": "Jordan's place", "basis": "home", "asleep": True},
        ]}]
        self.say("*Later that night, home.*")
        self.models.scene_updates["head over to Cobb Stadium"] = [{"character": "Eric", "location": "Cobb Stadium"}]
        self.models.initiative = "Alex"
        self.say("*I can't sleep, so I head over to Cobb Stadium.* Hello?")
        self.assertIn("  - Alex: set on: Wants to beat Jordan's free-kick record tonight",
                      self.models.router_prompts[-1])
        last = self.rows()[-1]
        self.assertEqual((last["speaker"], last["focus_location"]), ("Alex", None))
        prompt = self.models.turn_prompts[-1][1]
        self.assertIn("- Doing right now: shooting free kicks under the lights.", prompt)
        self.assertIn("INITIATIVE: Alex has a reason of Alex's own that bears on this moment "
                      "(set on: Wants to beat Jordan's free-kick record tonight).", prompt)

    def test_initiative_does_not_run_on_every_skip(self):
        """Eric, Dec 8, 3:27 PM: a night skip doesn't run initiative for a
        plain aim, and a morning skip never does."""
        self.conv.character_state.set_aim("Alex", "Wants to beat Jordan's free-kick record", "x", day=0, count=2)
        self.conv._save_character_state(self.conv.history[-1])
        self.models.time_skip_replies = [
            {"people": [{"name": "Alex", "location": "Cobb Stadium", "basis": "initiative",
                         "doing": "shooting free kicks under the lights"},
                        {"name": "Jordan", "location": "Jordan's place", "basis": "home", "asleep": True}]},
            {"people": [{"name": "Alex", "location": "Cobb Stadium", "basis": "initiative",
                         "doing": "early lifting"}]},
        ]
        self.say("*Later that night, home.*")
        system, prompt = self.models.time_skip_prompts[0]
        self.assertNotIn("REASONS TO STAY UP", prompt)
        self.assertEqual(self.manager.location_of("Alex"), "Cobb Stadium")    # placed by his routine
        self.assertEqual(self.skips()[-1]["placements"]["Alex"]["basis"], "routine")
        self.assertEqual([e for e in self.events if e["type"] == "meanwhile"], [])
        self.say("*The next morning.*")
        system, prompt = self.models.time_skip_prompts[1]
        self.assertIn("Nobody acts on their own at this skip", system)
        self.assertEqual(self.skips()[-1]["placements"]["Alex"]["basis"], "routine")
        self.assertEqual([e for e in self.events if e["type"] == "meanwhile"], [])

    def test_a_serious_worry_keeps_someone_up_at_home(self):
        """Eric, Dec 8, 3:27 PM: "a serious concern at home": a strong
        feeling keeps Taylor up in her dorm, and she gets the cut-away."""
        self.conv.memory.add_feeling("Taylor", "Alex", "hurt by", "Alex laughed at her miss in front of the team.",
                                     4, self.conv.history[-1]["id"])
        self.models.time_skip_replies = [{"people": [
            {"name": "Taylor", "location": "Taylor's Dorm", "basis": "initiative",
             "doing": "typing and deleting a text to Alex"},
            {"name": "Alex", "location": "Alex's place", "basis": "home", "asleep": True},
            {"name": "Jordan", "location": "Jordan's place", "basis": "home", "asleep": True},
        ]}]
        self.say("*Later that night, home.*")
        self.assertIn("- Taylor: was at Taylor's Dorm. REASONS TO STAY UP: feels hurt by Alex, strongly",
                      self.models.time_skip_prompts[0][1])
        self.assertEqual(self.manager.state["characters"]["Taylor"]["participation"], "available")
        self.assertEqual(self.manager.state["characters"]["Alex"]["participation"], "unavailable")
        meanwhile = [e for e in self.events if e["type"] == "meanwhile"]
        self.assertEqual([(e["speaker"], e["location"]) for e in meanwhile], [("Taylor", "Taylor's Dorm")])
        self.assertIn("MEANWHILE: Taylor acts on Taylor's own reason (feels hurt by Alex, strongly",
                      self.models.turn_prompts[-1][1])

    def test_the_opening_header_sets_the_scene_without_a_skip(self):
        """Dry run, Dec 8: "*Tuesday afternoon at Cobb Stadium.*" as a
        story's first message counted as a day passing."""
        conv = self.open(self.store.create_thread(self.story_id))
        self.events.clear()
        conv.user_message("*Tuesday afternoon at the Rat.*")
        self.assertEqual(conv.memory.day, 0)
        self.assertEqual(self.skips(), [])
        conv.user_message("*Wednesday, the film room.*")             # now it is one
        self.assertEqual(conv.memory.day, 1)
        self.assertEqual(len(self.skips()), 1)

    def test_a_skip_within_the_day_is_a_new_scene_only(self):
        self.say("*Later that evening.* Still here?", "Alex")
        self.assertEqual(self.conv.memory.day, 0)
        self.assertEqual(self.conv.memory.state.get("skip"), 1)
        self.assertEqual(self.models.time_skip_prompts, [])               # Alex is with Eric; Taylor resting
        self.assertEqual(self.manager.location_of("Alex"), "The Rat")


if __name__ == "__main__":
    unittest.main()
