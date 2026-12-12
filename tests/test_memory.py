"""Offline tests for memory (Phase 4.3), with all model calls faked."""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

import memory as memory_module  # noqa: E402
from memory import Memory, present_at  # noqa: E402
from scene_manager import SceneManager  # noqa: E402
from test_persistence import CAST, USER, EngineTestCase  # noqa: E402

EVERYONE = ("Eric", "Alex", "Jordan", "Taylor")
CAFE = "*Alex, Jordan, Taylor and I sit in the cafe.*"   # an opening names its people (error 49)
PARK = "*We walk to the park.*"
HOME = "*I head home.*"


def note(text, kind="event", importance=3, **extra):
    return {"kind": kind, "text": text, "importance": importance, **extra}


class MemoryTestCase(EngineTestCase):
    def setUp(self):
        super().setUp()
        updates = self.models.scene_updates
        updates["sit in the cafe"] = [{"character": n, "location": "Cafe"} for n in EVERYONE]
        updates["walk to the park"] = [{"character": n, "location": "Park"} for n in EVERYONE]
        updates["I head home"] = [{"character": "Eric", "location": "Home"}]
        updates["I go back to the cafe"] = [{"character": "Eric", "location": "Cafe"}]

    def memories(self, thread_id=None, include_replaced=False):
        return self.store.load_memories(thread_id or self.thread_id, include_replaced)

    def texts(self, thread_id=None):
        return [m["text"] for m in self.memories(thread_id)]

    def prompt_for(self, name):
        """The latest turn prompt `name` received."""
        return next(p for _, p, _ in reversed(self.models.turn_prompts) if f"Write {name}'s next turn" in p)


class SceneBoundaryTests(MemoryTestCase):
    def test_finished_scene_is_remembered_by_everyone_there(self):
        self.say(CAFE, "Alex")
        self.assertEqual(self.models.memory_prompts, [])     # the scene is still going
        self.models.memory_replies = [{"memories": [note("Alex told Jordan the cafe is closing next month.")]}]
        self.say(PARK, "Jordan")

        self.assertEqual(len(self.models.memory_prompts), 1)
        system, prompt = self.models.memory_prompts[0]
        new_part = prompt.split("NEW MESSAGES", 1)[1]
        self.assertIn("sit in the cafe", new_part)
        self.assertNotIn("walk to the park", new_part)
        self.assertIn("PRESENT IN THIS SCENE: Alex, Jordan, Taylor, Eric", system)

        [memory] = self.memories()
        self.assertEqual(memory["knowers"], ["Alex", "Jordan", "Taylor", "Eric"])
        self.assertEqual(memory["location"], "Cafe")
        self.assertEqual(memory["participants"], ["Alex", "Jordan"])
        rows = self.rows()
        self.assertEqual(memory["last_message_id"], rows[1]["id"])
        self.assertEqual([r["memory_state"]["covered"] for r in rows], [0, 2, 2, 2])
        self.assertTrue(any(e["type"] == "memory" for e in self.events))

    def test_memories_reach_prompts(self):
        self.say(CAFE, "Alex")
        self.models.memory_replies = [{"memories": [note("Alex told Jordan the cafe is closing next month.")]}]
        self.say(PARK, "Jordan")
        self.say("So, the cafe?", "Taylor")
        prompt = self.prompt_for("Taylor")
        self.assertIn("WHAT TAYLOR REMEMBERS", prompt)
        self.assertIn("Day 1: Alex told Jordan the cafe is closing next month.", prompt)
        self.assertLess(prompt.index("REMEMBERS"), prompt.index("THE STORY SO FAR"))

    def test_private_memory_reaches_only_its_knower(self):
        self.say(CAFE, "Alex")
        self.models.memory_replies = [{"memories": [
            note("Taylor noticed that Alex's hands were shaking.", known_by=["Taylor"]),
        ]}]
        self.say(PARK, "Jordan")
        self.assertEqual(self.memories()[0]["knowers"], ["Taylor"])
        self.say("Hey.", "Alex", "Taylor")
        self.assertNotIn("hands were shaking", self.prompt_for("Alex"))
        self.assertIn("hands were shaking", self.prompt_for("Taylor"))

    def test_long_scene_is_remembered_every_few_messages(self):
        with mock.patch.object(memory_module, "EVERY_MESSAGES", 6):
            self.models.memory_replies = [{"memories": [note("Alex and Jordan agreed to split the bill.")]}]
            self.say(CAFE, "Alex", "Jordan")
            self.assertEqual(self.models.memory_prompts, [])
            self.say("And then?", "Alex", "Jordan")      # 6 messages, one scene
        self.assertEqual(len(self.models.memory_prompts), 1)
        self.assertEqual(self.texts(), ["Alex and Jordan agreed to split the bill."])

    def test_time_skip_starts_a_new_scene(self):
        self.say(CAFE, "Alex")
        self.models.memory_replies = [{}, {"memories": [note("Jordan brought croissants for everyone.")]}]
        self.say("*The next morning.* Morning!", "Jordan")
        self.assertEqual(len(self.models.memory_prompts), 1)
        with mock.patch.object(memory_module, "EVERY_MESSAGES", 2):
            self.conv.continue_conversation()
        self.assertEqual(self.memories()[0]["story_day"], 1)

    def test_off_screen_scene_is_not_known_by_the_user(self):
        self.say(CAFE, "Alex")
        self.say(HOME)                                     # the cafe scene ends
        self.models.route_queue = ["Jordan"]
        self.conv.continue_conversation(location="cafe")
        self.models.memory_replies = [{"memories": [
            note("Jordan admitted to Alex that Jordan broke the espresso machine.", importance=4),
        ]}]
        self.say("*I go back to the cafe.* Hi all.", "Alex")    # the off-screen scene ends

        memory = next(m for m in self.memories() if "espresso" in m["text"])
        self.assertEqual(memory["knowers"], ["Alex", "Jordan", "Taylor"])
        off_screen_prompt = self.models.memory_prompts[-1][0]
        self.assertIn("off-screen: Eric is not there", off_screen_prompt)
        self.models.route_queue = ["Narrator", "Alex"]
        self.conv.set_narrator(True)
        self.conv.user_message("What did I miss?")
        self.assertNotIn("espresso", self.prompt_for("Narrator"))
        self.assertIn("espresso", self.prompt_for("Alex"))

    def test_time_skip_without_agency_uses_text_rules(self):
        self.store.sync_story("Test Story", CAST, USER, settings={"agency": False})
        conv = self.open()
        self.say(CAFE, "Alex", conv=conv)
        self.say('"See you tomorrow."', "Alex", conv=conv)        # speech, not a skip
        self.assertEqual(conv.memory.day, 0)
        self.say("*Two days later, everyone meets again.*", "Jordan", conv=conv)
        self.assertEqual(conv.memory.day, 2)
        self.assertEqual(len(self.models.memory_prompts), 1)       # the day-0 scene ended
        self.assertEqual(conv.relationships.state["day"], 2)

    def test_time_skip_days(self):
        from text_utils import time_skip_days
        cases = {
            "The next morning, Eric wakes early.": 1,
            "The following week, practice resumes.": 7,
            "Two weeks later.": 14,
            "A few days later, the bus leaves.": 3,
            "3 days pass.": 3,
            "The day after, nobody mentions it.": 1,
            "Later that night, Eric texts Bonnie.": 0,
            "Eric walks into the next room.": 0,
        }
        for text, days in cases.items():
            self.assertEqual(time_skip_days(text), days, text)

    def test_memory_off(self):
        self.store.sync_story("Test Story", CAST, USER, settings={"memory": False})
        conv = self.open()
        self.say(CAFE, "Alex", conv=conv)
        self.say(PARK, "Jordan", conv=conv)
        self.assertEqual(self.models.memory_prompts, [])
        self.assertNotIn("REMEMBERS", self.prompt_for("Jordan"))


class UndoTests(MemoryTestCase):
    def setUp(self):
        super().setUp()
        self.models.scripted["Alex"] = ['"Fine, I\'ll bring you my notes on Friday."',
                                        '*Alex slaps a folder on the bench.* "There. The notes, as promised."']
        self.say(CAFE, "Alex")
        self.models.memory_replies = [{"memories": [
            note("Alex promised Eric to bring the notes on Friday.", kind="promise"),
            note("Alex secretly entered the poetry contest.", kind="secret", known_by=["Alex"]),
        ]}]
        self.say(PARK, "Alex")

    def test_undo_keeps_memories_whose_messages_remain(self):
        self.conv.undo_last_turn()
        self.assertEqual(len(self.memories()), 2)
        self.say(PARK, "Alex")                              # no second extraction of the cafe
        self.assertEqual(len(self.models.memory_prompts), 1)
        self.assertEqual(len(self.memories()), 2)

    def test_undo_past_the_source_deletes_memories(self):
        self.conv.undo_last_turn()
        self.conv.undo_last_turn()
        self.assertEqual(self.memories(include_replaced=True), [])
        self.assertEqual(self.conv.memory.state["covered"], 0)

    def test_retry_leaves_no_duplicates(self):
        with mock.patch.object(memory_module, "EVERY_MESSAGES", 4):
            self.models.memory_replies = [{"memories": [note("Jordan dared Alex to swim in the pond.")]}]
            self.say("Nice park.", "Jordan")                # park scene: 4 messages
            self.assertIn("Jordan dared Alex to swim in the pond.", self.texts())
            self.models.memory_replies = [{"memories": [note("Jordan bet Alex five dollars on the race.")]}]
            self.models.route_queue = ["Jordan"]
            self.conv.retry()
        texts = self.texts()
        self.assertNotIn("Jordan dared Alex to swim in the pond.", texts)
        self.assertEqual(texts.count("Jordan bet Alex five dollars on the race."), 1)

    def test_kept_promise_replaces_the_open_one_until_undone(self):
        self.models.memory_replies = [{"promises": [
            {"id": "P1", "status": "kept", "evidence": "Alex: There. The notes, as promised."}]}]
        self.say(HOME)
        self.assertIn("OPEN PROMISES:\nP1: Day 1: Alex promised Eric", self.models.memory_prompts[-1][1])
        promise = next(m for m in self.memories() if m["kind"] == "promise")
        self.assertEqual(promise["status"], "kept")
        self.assertIn("(kept on day 1)", promise["text"])
        self.assertEqual(len(self.memories(include_replaced=True)), 3)

        self.conv.undo_last_turn()
        self.conv.undo_last_turn()                          # the park scene that kept it
        promise = next(m for m in self.memories() if m["kind"] == "promise")
        self.assertEqual(promise["status"], "open")
        self.assertIsNone(promise["replaced_by"])

    def test_a_promise_needs_evidence(self):
        self.models.memory_replies = [{"promises": [
            {"id": "P1", "status": "broken"},                                    # no evidence
            {"id": "P1", "status": "broken", "evidence": "Eric goes home early"},  # not in the scene
        ]}]
        self.say(HOME)
        promise = next(m for m in self.memories() if m["kind"] == "promise")
        self.assertEqual(promise["status"], "open")
        self.models.memory_replies = []
        memory = self.conv.memory
        entries = [{"speaker": "Alex", "segments": [{"type": "dialogue", "text": "The weather is great today."}]}]
        # Quoted from the scene, but nothing to do with the notes.
        self.assertFalse(memory._evidence_holds("the weather is great", promise["text"], entries))

    def test_a_settled_promise_moves_trust_until_undone(self):
        before = self.conv.relationships.snapshot()
        report = {"added": [], "shared": [], "summary": None, "resolved": [{
            "text": "Jordan promised Alex a lift.", "status": "broken",
            "promiser": "Jordan", "participants": ["Jordan", "Alex"]}]}
        with mock.patch.object(self.conv.memory, "update", return_value=report):
            self.say(HOME)
        self.assertEqual(self.conv.relationships.value("Alex", "Jordan", "trust"), -12)
        self.assertEqual(self.rows()[-1]["relationship_state"], self.conv.relationships.snapshot())
        self.assertTrue(any(e["type"] == "relationships" and e["changes"] for e in self.events))
        self.conv.undo_last_turn()
        self.assertEqual(self.conv.relationships.snapshot(), before)

    def test_telling_someone_adds_a_knower_until_undone(self):
        self.models.memory_replies = [{"shared": [{"id": "K1", "with": ["Jordan"]}]}]
        self.say(HOME)
        prompt = self.models.memory_prompts[-1][1]
        self.assertIn("THINGS NOT EVERYONE PRESENT KNOWS YET:\nK1: Day 1: Alex secretly entered", prompt)
        secret = next(m for m in self.memories() if m["kind"] == "secret")
        self.assertEqual(secret["knowers"], ["Alex", "Jordan"])
        self.assertTrue(any(e["type"] == "memory" and e["shared"] for e in self.events))

        self.conv.undo_last_turn()
        self.conv.undo_last_turn()
        self.say(PARK)                                      # same scene again, nobody tells
        secret = next(m for m in self.memories() if m["kind"] == "secret")
        self.assertEqual(secret["knowers"], ["Alex"])

    def test_secret_is_marked_for_its_knower_and_hidden_from_narrator(self):
        self.conv.set_narrator(True)
        self.say("Hm.", "Alex", "Narrator")
        self.assertIn("(secret: only Alex knows)", self.prompt_for("Alex"))
        self.assertIn("Alex promised Eric", self.prompt_for("Narrator"))
        self.assertNotIn("poetry", self.prompt_for("Narrator"))

    def test_fork_copies_memories_with_new_ids(self):
        self.models.memory_replies = [{
            "promises": [{"id": "P1", "status": "broken", "evidence": "the notes, as promised"}],
            "shared": [{"id": "K1", "with": ["Taylor"]}],
        }]
        self.say(HOME)
        fork_id = self.conv.fork()
        old = self.memories(include_replaced=True)
        new = self.memories(fork_id, include_replaced=True)
        self.assertEqual([m["text"] for m in new], [m["text"] for m in old])
        self.assertEqual([m["knowers"] for m in new], [m["knowers"] for m in old])
        fork_messages = {m["id"] for m in self.rows(fork_id)}
        self.assertTrue(all(m["last_message_id"] in fork_messages for m in new))
        new_ids = {m["id"] for m in new}
        replaced = [m for m in new if m["replaced_by"]]
        self.assertEqual(len(replaced), 1)
        self.assertIn(replaced[0]["replaced_by"], new_ids)

        # The park scene (turn 2) broke the promise and told Taylor, so a
        # fork through turn 1 has the promise open and only Alex knowing.
        early = self.conv.fork(up_to_turn=1)
        promise = next(m for m in self.memories(early) if m["kind"] == "promise")
        self.assertEqual(promise["status"], "open")
        self.assertIsNone(promise["replaced_by"])
        secret = next(m for m in self.memories(early) if m["kind"] == "secret")
        self.assertEqual(secret["knowers"], ["Alex"])
        # Undoing in the fork leaves the original alone.
        self.open(early).undo_last_turn()
        self.assertEqual(self.memories(early, include_replaced=True), [])
        self.assertEqual(len(self.memories(include_replaced=True)), 3)


class ConsolidationTests(MemoryTestCase):
    def test_summary_replaces_old_memories_until_undone(self):
        notes = [
            note("Alex ordered a huge slice of carrot cake.", importance=2),
            note("Jordan complained about the slow wifi signal.", importance=2),
            note("Taylor sketched the barista on a napkin.", importance=1),
            note("Alex promised to pay for coffee tomorrow.", kind="promise"),
        ]
        summary = "At the cafe Alex ate cake, Jordan grumbled about wifi and Taylor sketched the barista."
        patches = (
            mock.patch.object(memory_module, "CONSOLIDATE_AT", 2),
            mock.patch.object(memory_module, "MIN_GROUP", 2),
            mock.patch.object(memory_module, "KEEP_RECENT", 0),
        )
        for patch in patches:
            patch.start()
            self.addCleanup(patch.stop)
        self.models.scripted["Alex"] = ['"Coffee tomorrow is on me."']
        self.say(CAFE, "Alex")
        self.models.memory_replies = [{"memories": notes}, {"summary": summary}]
        self.say(PARK, "Jordan")

        kinds = sorted(m["kind"] for m in self.memories())
        self.assertEqual(kinds, ["promise", "summary"])     # promises are never merged
        merged = next(m for m in self.memories() if m["kind"] == "summary")
        self.assertEqual(merged["text"], f"Day 1: {summary}")
        self.assertEqual(merged["last_message_id"], self.rows()[-1]["id"])
        event = next(e for e in self.events if e["type"] == "memory")
        self.assertEqual(event["summary"]["merged"], 3)

        self.say("Hm.", "Taylor")
        self.assertIn(f"Earlier chapters:\n- Day 1: {summary}", self.prompt_for("Taylor"))

        self.conv.undo_last_turn()
        self.conv.undo_last_turn()                          # the turn that made the summary
        self.assertEqual(len(self.memories()), 4)
        self.assertTrue(all(m["replaced_by"] is None for m in self.memories()))


class PromiseCheckTests(MemoryTestCase):
    """ROADMAP error 9: the extraction model invented a promise nobody made."""

    def promise(self, text):
        return note(text, kind="promise")

    def test_invented_promise_is_dropped_and_a_real_one_kept(self):
        self.models.scripted["Alex"] = ['"Relax. I\'ll cover your shift on Saturday."']
        self.say(CAFE, "Alex")
        self.models.memory_replies = [{"memories": [
            self.promise("Alex promised Eric he would cover his shift on Saturday."),
            self.promise("Alex promised Jordan to drive everyone to the beach."),
        ]}]
        self.say(PARK, "Jordan")
        self.assertEqual(self.texts(), ["Alex promised Eric he would cover his shift on Saturday."])

    def test_a_promise_from_someone_who_said_nothing_is_dropped(self):
        self.say(CAFE, "Alex")
        self.models.memory_replies = [{"memories": [self.promise("Taylor promised Eric to repaint the flat.")]}]
        self.say(PARK, "Jordan")
        self.assertEqual(self.texts(), [])

    def test_a_refusal_filed_as_a_promise_is_an_event(self):
        # Live: "Maddie refused Eric's request to cover his equipment shift on
        # Saturday" was a promise, then "broken".
        self.models.scripted["Alex"] = ['"Cover your shift? Don\'t be stupid."']
        self.say(CAFE, "Alex")
        self.models.memory_replies = [{"memories": [
            self.promise("Alex refused Eric's request to cover his shift on Saturday."),
        ]}]
        self.say(PARK, "Jordan")
        kinds = {m["text"]: m["kind"] for m in self.conv.memory.active()}
        self.assertEqual(kinds, {"Alex refused Eric's request to cover his shift on Saturday.": "event"})

    def test_asking_for_a_promise_is_an_event(self):
        # Live: "Eric asked Bonnie to promise she would ice her ankle tonight."
        self.models.scripted["Alex"] = ['"Ice it? Sure, whatever."']
        self.say(CAFE, "Alex")
        self.models.memory_replies = [{"memories": [
            self.promise("Eric asked Alex to promise he would ice his knee tonight."),
        ]}]
        self.say(PARK, "Jordan")
        self.assertEqual([m["kind"] for m in self.conv.memory.active()], ["event"])

    def test_a_promise_turned_round_from_a_request_is_dropped(self):
        # Live: Eric said "promise me you'll ice it"; the note became "Eric promised Bonnie she would".
        self.models.scripted["Alex"] = ['"Fine. Ice. Tonight."']
        self.say(CAFE, "Alex")
        self.conv.user_message("Okay. Then promise me you'll ice the knee tonight, at least.")
        self.models.memory_replies = [{"memories": [
            self.promise("Eric promised Alex he would ice his knee tonight."),
        ]}]
        self.say(PARK, "Jordan")
        self.assertEqual([m["kind"] for m in self.conv.memory.active()], [])

    def test_a_promise_not_to_do_something_is_a_promise(self):
        self.models.scripted["Alex"] = ['"Fine. I won\'t tell Taylor about the dent."']
        self.say(CAFE, "Alex")
        self.models.memory_replies = [{"memories": [
            self.promise("Alex promised Eric he would not tell Taylor about the dent."),
        ]}]
        self.say(PARK, "Jordan")
        self.assertEqual([m["kind"] for m in self.conv.memory.active()], ["promise"])

    def test_other_kinds_are_not_checked(self):
        self.say(CAFE, "Alex")
        self.models.memory_replies = [{"memories": [note("Taylor decided to repaint the flat.")]}]
        self.say(PARK, "Jordan")
        self.assertEqual(self.texts(), ["Taylor decided to repaint the flat."])


class UnitTests(MemoryTestCase):
    def test_validation(self):
        mem = self.conv.memory
        raw = [
            note("Day 3: Alex lent Jordan the car for the weekend.", kind="gossip"),
            note("Alex lent Jordan the car for the whole weekend."),        # repeat
            note("Too short."),
            note("Ghost and Alex argued about the rent money.", participants=["Ghost", "alex"], importance=9),
            "not a dict",
        ]
        valid = mem._validate(raw, ["Alex", "Jordan"], [])
        self.assertEqual([m["text"] for m in valid], [
            "Alex lent Jordan the car for the weekend.", "Ghost and Alex argued about the rent money.",
        ])
        self.assertEqual(valid[0]["kind"], "event")
        self.assertEqual(valid[0]["participants"], ["Alex", "Jordan"])
        self.assertEqual(valid[1]["participants"], ["Alex"])
        self.assertEqual(valid[1]["importance"], 5)
        self.assertEqual(valid[1]["knowers"], ["Alex", "Jordan"])

    def test_the_person_a_private_note_is_about_knows_it(self):
        raw = [note("Bonnie has a left ankle injury she is hiding.", kind="fact", known_by=["Eric"])]
        [valid] = self.conv.memory._validate(raw, ["Alex", "Eric"], [])
        self.assertEqual(valid["knowers"], ["Eric"])          # Bonnie isn't in this scene
        [valid] = self.conv.memory._validate(raw, ["Alex", "Eric", "Bonnie"], [])
        self.assertEqual(valid["knowers"], ["Bonnie", "Eric"])

    def test_recall_prefers_important_and_on_topic(self):
        self.say(CAFE)
        message = self.rows()[-1]["id"]
        add = self.store.add_memory
        add(self.thread_id, "event", "Alex broke his wrist at practice.", message, ["Alex"], importance=5)
        add(self.thread_id, "event", "Alex bought new sneakers yesterday.", message, ["Alex"], importance=2)
        add(self.thread_id, "event", "Alex lost the library book about volcanoes.", message, ["Alex"], importance=2)
        recent = [{"segments": [{"type": "dialogue", "text": "Where is that volcanoes book?"}]}]
        with mock.patch.object(memory_module, "SLOTS", 2):
            _, best, _ = self.conv.memory.recall({"Alex"}, ["Alex"], "Cafe", recent, lambda a, b: a == b)
        self.assertEqual([m["text"] for m in best], [
            "Alex broke his wrist at practice.", "Alex lost the library book about volcanoes.",
        ])

    def test_present_at(self):
        same = SceneManager._same_place
        state = {"characters": {
            "Eric": {"location": "Cafe", "participation": "available"},
            "Alex": {"location": "Cafe", "participation": "silent"},
            "Jordan": {"location": "Park", "participation": "available"},
            "Taylor": {"location": None, "participation": "unavailable"},
        }}
        self.assertEqual(present_at(state, None, "Eric", same), ["Eric", "Alex"])
        self.assertEqual(present_at(state, "Park", "Eric", same), ["Jordan"])

    def test_unplaced_people_count_only_if_seen_or_heard(self):
        # ROADMAP error 14: Malik "knew" a locker-room promise he wasn't at.
        same = SceneManager._same_place
        state = {"characters": {
            "Eric": {"location": "Locker room", "participation": "available"},
            "Alex": {"location": "Locker room", "participation": "available"},
            "Jordan": {"location": None, "participation": "available"},
            "Taylor": {"location": None, "participation": "available"},
        }}

        def entry(speaker, *segments):
            return {"speaker": speaker, "scene_state": state, "focus_location": None,
                    "segments": [{"type": kind, "text": text} for kind, text in segments]}

        entries = [
            entry("Eric", ("narration", "Eric shuts the locker-room door."), ("dialogue", '"Jordan would hate this."')),
            entry("Alex", ("narration", "Alex glances at Taylor, stretching on the bench."), ("dialogue", '"I promise."')),
        ]
        memory = self.open().memory
        # Taylor is in the narration; Jordan is only talked about.
        self.assertEqual(memory.present(entries, same), ["Alex", "Taylor", "Eric"])
        entries.append(entry("Jordan", ("dialogue", '"Heard that."')))
        self.assertEqual(memory.present(entries, same), ["Alex", "Jordan", "Taylor", "Eric"])

    def test_old_thread_starts_remembering_from_now(self):
        self.say(CAFE, "Alex")
        self.store.conn.execute("UPDATE messages SET memory_state = NULL")
        conv = self.open()
        self.assertEqual(conv.memory.state, {"covered": 2, "day": 0})
        self.say(PARK, "Jordan", conv=conv)
        self.assertEqual(self.models.memory_prompts, [])

    def test_describe(self):
        mem = Memory(self.store, self.thread_id, CAST, USER)
        self.assertEqual(mem.describe(), "No memories yet.")
        self.say(CAFE)
        self.store.add_memory(self.thread_id, "fact", "Jordan is allergic to peanuts.",
                              self.rows()[-1]["id"], ["Jordan", "Eric"], importance=4)
        self.assertIn("[fact, importance 4] Day 1: Jordan is allergic to peanuts.", mem.describe())
        self.assertIn("known by: Jordan, Eric", mem.describe())
        self.assertEqual(mem.describe("Alex"), "Alex doesn't remember anything yet.")

    def test_a_secret_shown_in_narration_stays_with_the_insiders(self):
        facts = [
            {"text": "Alex's knee is injured.", "known_by": ["Alex"], "keys": ["knee", "limp"]},
            {"text": "Jordan noticed Alex limping.", "known_by": ["Jordan"], "keys": ["knee", "limp"]},
        ]
        mem = Memory(self.store, self.thread_id, CAST, USER, private_facts=facts)
        everyone = ["Alex", "Jordan", "Taylor", "Eric"]

        def entry(speaker, kind, text):
            return {"speaker": speaker, "segments": [{"type": kind, "text": text}]}

        shown = [entry("Alex", "narration", "Alex hides a limp behind the bench.")]
        self.assertEqual(mem._private_knowers("Alex has a stiff knee.", everyone, everyone, shown),
                         ["Alex", "Jordan"])
        noticed = shown + [entry("Eric", "narration", "I spot the limp.")]
        self.assertEqual(mem._private_knowers("Alex has a stiff knee.", everyone, everyone, noticed),
                         ["Alex", "Jordan", "Eric"])
        said = shown + [entry("Jordan", "dialogue", "How's the knee?")]
        self.assertEqual(mem._private_knowers("Alex has a stiff knee.", everyone, everyone, said), everyone)
        self.assertEqual(mem._private_knowers("Alex won the race.", everyone, everyone, shown), everyone)


if __name__ == "__main__":
    unittest.main()
