"""Offline tests for the three memory layers (Eric, Dec 8; schema 9):
episodic (events, conversations, repeats), semantic (facts that supersede
each other per knower) and emotional (feelings.py), with model calls faked."""

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

import feelings  # noqa: E402
import memory as memory_module  # noqa: E402
import storage  # noqa: E402
from memory import Memory  # noqa: E402
from storage import SCHEMA_VERSION, Store  # noqa: E402
from test_memory import CAFE, HOME, PARK, MemoryTestCase, note  # noqa: E402
from test_persistence import CAST, USER  # noqa: E402

SAME = staticmethod(lambda a, b: (a or "").casefold() == (b or "").casefold())


def fact(text, subject, about, importance=3, **extra):
    return note(text, kind="fact", importance=importance, subject=subject, about=about, **extra)


class MigrationTests(unittest.TestCase):
    def test_schema_8_database_keeps_its_memories(self):
        path = Path(tempfile.mkdtemp()) / "v8.db"
        conn = sqlite3.connect(path)
        conn.executescript(storage.SCHEMA.replace(storage.MEMORY_SCHEMA, storage.MEMORY_SCHEMA_V4))
        conn.executescript("""
            INSERT INTO stories (id, title) VALUES (1, 'Old');
            INSERT INTO threads (id, story_id, title) VALUES (1, 1, 'T');
            INSERT INTO messages (thread_id, turn, batch, speaker, message_type, segments, scene_state)
                VALUES (1, 1, 0, 'Eric', 'user', '[]', '{}'), (1, 2, 0, 'Eric', 'user', '[]', '{}');
            INSERT INTO memories (id, thread_id, kind, text, last_message_id, importance)
                VALUES (1, 1, 'fact', 'Jordan works at the bike shop.', 1, 3),
                       (3, 1, 'summary', 'Day 1: A long day.', 2, 3);
            INSERT INTO memories (id, thread_id, kind, text, last_message_id, replaced_by)
                VALUES (2, 1, 'event', 'Alex lent Jordan the car.', 1, 3);
            INSERT INTO memory_knowers VALUES (1, 'Jordan', 1), (1, 'Eric', 1), (2, 'Alex', 1), (3, 'Alex', 2);
            PRAGMA user_version = 8;
        """)
        conn.close()

        store = Store(path)
        self.addCleanup(store.close)
        self.assertEqual(store.conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
        self.assertEqual(store.conn.execute("PRAGMA foreign_keys").fetchone()[0], 1)
        rows = store.load_memories(1, include_replaced=True)
        self.assertEqual([(m["id"], m["kind"], m["layer"], m["times"]) for m in rows], [
            (1, "fact", "semantic", 1), (2, "event", "episodic", 1), (3, "summary", "episodic", 1)])
        self.assertEqual([m["knowers"] for m in rows], [["Jordan", "Eric"], ["Alex"], ["Alex"]])
        self.assertEqual(rows[1]["replaced_by"], 3)
        self.assertEqual(store.conn.execute("PRAGMA foreign_key_check").fetchall(), [])

        # New columns work, and deleting a message still cascades.
        store.add_memory(1, "feeling", "Alex snapped at Jordan.", 2, ["Jordan"], subject="Alex",
                         attribute="hurt by", status="open", source_id=2)
        store.conn.execute("DELETE FROM messages WHERE id = 2")
        rows = store.load_memories(1, include_replaced=True)
        self.assertEqual([m["id"] for m in rows], [1, 2])
        self.assertIsNone(rows[1]["replaced_by"])


class FactTests(MemoryTestCase):
    def test_news_replaces_the_old_fact_until_undone(self):
        self.say(CAFE, "Alex")
        self.models.memory_replies = [{"memories": [fact("Jordan works at the bike shop.", "Jordan", "job")]}]
        self.say(PARK, "Jordan")
        self.models.memory_replies = [{"memories": [
            fact("Jordan quit the bike shop and now bakes bread at the bakery.", "jordan", "the job")]}]
        self.say(HOME)

        [current] = [m for m in self.memories() if m["kind"] == "fact"]
        self.assertEqual(current["text"], "Jordan quit the bike shop and now bakes bread at the bakery.")
        self.assertEqual((current["subject"], current["attribute"], current["layer"]), ("Jordan", "job", "semantic"))
        old = next(m for m in self.memories(include_replaced=True) if "works at" in m["text"])
        self.assertEqual(old["replaced_by"], current["id"])
        event = [e for e in self.events if e["type"] == "memory"][-1]
        self.assertEqual(event["updated"][0]["old"], "Jordan works at the bike shop.")

        self.conv.undo_last_turn()
        self.conv.undo_last_turn()                       # the park scene that brought the news
        self.assertEqual(self.texts(), ["Jordan works at the bike shop."])

    def test_news_under_other_keys_replaces_the_old_fact(self):
        """Live, dec8f: the news was logged as an update, but under other
        keys the old fact stayed, so both were recalled."""
        self.say(CAFE, "Alex")
        self.models.memory_replies = [{"memories": [
            fact("The bus to Durham leaves Friday at 7 a.m.", "bus schedule", "departure time")]}]
        self.say(PARK, "Jordan")
        self.models.memory_replies = [{"memories": [
            fact("Coach changed the bus departure time from 7 a.m. to 9 a.m.", "bus schedule", "time")]}]
        self.say(HOME)
        self.assertEqual(self.texts(), ["Coach changed the bus departure time from 7 a.m. to 9 a.m."])
        self.conv.undo_last_turn()
        self.conv.undo_last_turn()
        self.assertEqual(self.texts(), ["The bus to Durham leaves Friday at 7 a.m."])

    def test_someone_who_missed_the_news_keeps_the_old_fact(self):
        self.say(CAFE, "Alex")
        self.models.memory_replies = [{"memories": [fact("Jordan works at the bike shop.", "Jordan", "job")]}]
        self.say(HOME)                                   # the cafe scene ends; everyone knew
        self.models.route_queue = ["Jordan"]
        self.conv.continue_conversation(location="cafe")
        news = "Jordan quit the bike shop and now bakes bread at the bakery."
        self.models.memory_replies = [{"memories": [fact(news, "Jordan", "job")]}]
        self.say("*I go back to the cafe.* Hi all.", "Alex")    # the off-screen scene ends

        mem = self.conv.memory
        self.assertEqual(len([m for m in self.memories() if m["kind"] == "fact"]), 2)
        self.assertEqual([m["text"] for m in mem.facts({"Eric"}, ["Eric"], "Cafe", [], SAME)],
                         ["Jordan works at the bike shop."])
        self.assertEqual([m["text"] for m in mem.facts({"Alex"}, ["Alex"], "Cafe", [], SAME)], [news])
        self.say("Same.", "Alex")
        self.assertIn(f"What Alex knows:\n- {news}", self.prompt_for("Alex"))
        self.assertNotIn("works at the bike shop", self.prompt_for("Alex"))

        # Told again with Eric there: Eric learns it, and the old fact goes.
        self.models.memory_replies = [{"memories": [fact(news, "Jordan", "job")]}]
        self.say(PARK, "Jordan")
        [current] = [m for m in self.memories() if m["kind"] == "fact"]
        self.assertEqual(current["text"], news)
        self.assertIn("Eric", current["knowers"])

    def test_facts_are_not_repeated_as_events_and_never_merged(self):
        mem = self.conv.memory
        self.say(CAFE)
        message = self.rows()[-1]["id"]
        self.store.add_memory(self.thread_id, "fact", "Jordan is allergic to peanuts.", message,
                              ["Jordan"], subject="Jordan", attribute="allergy")
        [valid] = mem._validate([note("Jordan is allergic to peanuts, it turns out.", kind="fact")],
                                ["Jordan"], mem.active())
        self.assertEqual(valid["same_as"]["text"], "Jordan is allergic to peanuts.")
        # An event in the same words is its own layer.
        [valid] = mem._validate([note("Jordan is allergic to peanuts, it turns out.")], ["Jordan"], mem.active())
        self.assertNotIn("same_as", valid)

    def test_a_new_figure_is_news_not_the_same_fact(self):
        """Dry run, Dec 8: "the bus now leaves at 9" was taken for "the bus
        leaves at 7" told again (the words match, the numbers don't)."""
        mem = self.conv.memory
        self.say(CAFE)
        message = self.rows()[-1]["id"]
        self.store.add_memory(self.thread_id, "fact", "The bus to Durham leaves Friday at 7 a.m.", message,
                              ["Alex", "Eric"], subject="bus to Durham", attribute="departure")
        later = fact("The bus to Durham now leaves Friday at 9 a.m.", "bus to Durham", "departure")
        [valid] = mem._validate([later], ["Alex"], mem.active())
        self.assertEqual(valid["supersedes"]["text"], "The bus to Durham leaves Friday at 7 a.m.")
        again = fact("The bus to Durham leaves Friday at seven a.m.", "bus to Durham", "departure")
        [valid] = mem._validate([again], ["Alex"], mem.active())
        self.assertIn("same_as", valid)                   # seven is 7: told again

    def test_a_claim_does_not_replace_what_was_seen(self):
        mem = self.conv.memory
        self.say(CAFE)
        message = self.rows()[-1]["id"]
        self.store.add_memory(self.thread_id, "fact", "Jordan's ankle buckled during the drill.", message,
                              ["Jordan"], subject="Jordan", attribute="injury")
        cover = fact("Jordan claimed he was just stretching his calf.", "Jordan", "injury")
        [valid] = mem._validate([cover], ["Jordan"], mem.active())
        self.assertNotIn("supersedes", valid)
        # News that isn't a claim still replaces it.
        news = fact("The trainer cleared Jordan's ankle for Friday.", "Jordan", "injury")
        [valid] = mem._validate([news], ["Jordan"], mem.active())
        self.assertEqual(valid["supersedes"]["text"], "Jordan's ankle buckled during the drill.")

    def test_an_unrelated_fact_under_the_same_key_is_not_news(self):
        # live, dec10c: "Bonnie refused Eric's request to call over to the
        # kitchen" replaced "Bonnie told Malik she is tired from clinicals",
        # both filed as "Bonnie / schedule".
        mem = self.conv.memory
        self.say(CAFE)
        message = self.rows()[-1]["id"]
        self.store.add_memory(self.thread_id, "fact", "Jordan told Alex he is tired from clinicals.", message,
                              ["Jordan", "Alex"], subject="Jordan", attribute="schedule")
        other = fact("Jordan refused Eric's request to call over to the kitchen.", "Jordan", "schedule")
        [valid] = mem._validate([other], ["Jordan", "Alex"], mem.active())
        self.assertNotIn("supersedes", valid)
        news = fact("Jordan is done with clinicals for the week.", "Jordan", "schedule")
        [valid] = mem._validate([news], ["Jordan", "Alex"], mem.active())
        self.assertEqual(valid["supersedes"]["text"], "Jordan told Alex he is tired from clinicals.")

    def test_a_claim_on_another_topic_does_not_replace_a_claim(self):
        """Live, dec9f: "Bonnie claimed her touch is never a trick" was
        replaced by "Bonnie claimed she is the only one who knows how to hold
        a drink without spilling it"."""
        mem = self.conv.memory
        self.say(CAFE)
        message = self.rows()[-1]["id"]
        self.store.add_memory(self.thread_id, "fact", "Jordan claimed his touch is never a trick.", message,
                              ["Jordan"], subject="Jordan", attribute="claim")
        drink = fact("Jordan claimed he is the only one who can hold a drink without spilling it.", "Jordan", "claim")
        [valid] = mem._validate([drink], ["Jordan"], mem.active())
        self.assertNotIn("supersedes", valid)
        touch = fact("Jordan claimed his first touch was precision.", "Jordan", "claim")
        [valid] = mem._validate([touch], ["Jordan"], mem.active())
        self.assertEqual(valid["supersedes"]["text"], "Jordan claimed his touch is never a trick.")

    def test_the_same_fact_under_other_keys(self):
        """Live, dec8e: the bus at 7, then 9, came back as "Bus / schedule",
        "bus departure / time" and "bus schedule / time", three facts."""
        mem = self.conv.memory
        self.say(CAFE)
        message = self.rows()[-1]["id"]
        self.store.add_memory(self.thread_id, "fact", "The bus to Durham leaves Friday at 7 a.m.", message,
                              ["Alex", "Eric"], subject="Bus", attribute="schedule")
        told = fact("Owen Patel told Eric the bus leaves Friday at seven.", "bus departure", "time")
        [valid] = mem._validate([told], ["Alex"], mem.active())
        self.assertIn("same_as", valid)
        news = fact("Coach Reyes changed the bus departure time to 9 a.m. on Friday.", "bus schedule", "time")
        [valid] = mem._validate([news], ["Alex"], mem.active())
        self.assertEqual(valid["supersedes"]["text"], "The bus to Durham leaves Friday at 7 a.m.")
        # Another subject that only shares a word isn't the same thing.
        other = fact("Team practice starts at 6 a.m. on Friday.", "team practice", "start time")
        self.store.add_memory(self.thread_id, "fact", "The team bus leaves at 9 a.m.", message,
                              ["Alex", "Eric"], subject="team bus", attribute="departure time")
        [valid] = mem._validate([other], ["Alex"], mem.active())
        self.assertNotIn("supersedes", valid)
        self.assertNotIn("same_as", valid)


class EpisodicTests(MemoryTestCase):
    ARGUMENT = "Alex and Jordan argued about the rent money again."

    def test_the_same_event_elsewhere_is_reinforced_until_undone(self):
        self.say(CAFE, "Alex")
        self.models.memory_replies = [{"memories": [note(self.ARGUMENT)]}]
        self.say(PARK, "Jordan")
        self.models.memory_replies = [{"memories": [note(self.ARGUMENT, importance=4)]}]
        self.say(HOME)                                   # the park scene: another place

        [memory] = self.memories()
        self.assertEqual((memory["times"], memory["importance"], memory["location"]), (2, 4, "Park"))
        self.assertEqual(memory_module.render(memory), f"Day 1: {self.ARGUMENT} (2 times so far)")
        self.assertTrue(any(e["type"] == "memory" and e["reinforced"] for e in self.events))

        self.conv.undo_last_turn()
        self.conv.undo_last_turn()                       # the park scene
        [memory] = self.memories()
        self.assertEqual((memory["times"], memory["location"]), (1, "Cafe"))

    def test_a_repeat_on_the_same_occasion_is_dropped(self):
        mem = self.conv.memory
        self.say(CAFE)
        self.store.add_memory(self.thread_id, "event", self.ARGUMENT, self.rows()[-1]["id"], ["Alex"],
                              location="Cafe")
        same = {"day": 0, "place": "cafe", "offscreen": False}
        self.assertEqual(mem._validate([note(self.ARGUMENT)], ["Alex"], mem.active(), key=same,
                                       same_place=SAME), [])
        [valid] = mem._validate([note(self.ARGUMENT)], ["Alex"], mem.active(), same_place=SAME,
                                key={**same, "day": 2})
        self.assertEqual(valid["repeat_of"]["text"], self.ARGUMENT)

    def test_a_conversation_is_something_its_speaker_said(self):
        self.models.scripted["Alex"] = ['"I will never play for Coach Reyes again. Never."']
        self.say(CAFE, "Alex")
        self.models.memory_replies = [{"memories": [
            note("Alex told Jordan he would never play for Coach Reyes again.", kind="conversation"),
            note("Taylor told Eric that the cafe is haunted at night.", kind="conversation"),
        ]}]
        self.say(PARK, "Jordan")
        kinds = {m["text"]: (m["kind"], m["subject"]) for m in self.memories()}
        self.assertEqual(kinds, {
            "Alex told Jordan he would never play for Coach Reyes again.": ("conversation", "Alex"),
            "Taylor told Eric that the cafe is haunted at night.": ("event", None),   # Taylor said nothing
        })
        self.say("Hm.", "Jordan")
        self.assertIn("never play for Coach Reyes", self.prompt_for("Jordan"))


class FeelingTests(MemoryTestCase):
    def setUp(self):
        super().setUp()
        self.say(CAFE)
        self.message = self.rows()[-1]["id"]
        self.mem = self.conv.memory

    def feel(self, owner="Jordan", about="Alex", feeling="hurt by", text="Alex mocked Jordan's shot.",
             strength=4, **extra):
        return self.mem.add_feeling(owner, about, feeling, text, strength, self.message, **extra)

    def test_a_feeling_belongs_to_its_owner(self):
        written = self.feel()
        [row] = self.memories()
        self.assertEqual((row["kind"], row["layer"], row["knowers"]), ("feeling", "emotional", ["Jordan"]))
        self.assertEqual((row["subject"], row["attribute"], row["importance"], row["status"]),
                         ("Alex", "hurt by", 4, "open"))
        self.assertEqual(written["strength"], 4)
        # Only AI characters feel, about someone else, with a feeling.
        self.assertIsNone(self.feel(owner="Eric"))
        self.assertIsNone(self.feel(about="Jordan"))
        self.assertIsNone(self.feel(about="Nobody"))
        self.assertIsNone(self.feel(feeling="fine"))
        self.assertEqual(feelings.phrase("really jealous"), "jealous about")
        self.assertEqual(feelings.phrase("Feels grateful to"), "grateful to")

    def test_the_same_feeling_again_grows_on_another_occasion_only(self):
        self.feel(strength=3)
        self.assertIsNone(self.feel(strength=4))                  # same day, same place
        self.mem.advance(1)
        again = self.feel(strength=3, place="Park")
        self.assertEqual((again["strength"], again["times"]), (4, 2))
        [row] = self.memories()
        self.assertEqual(row["times"], 2)
        self.store.conn.execute("DELETE FROM memories WHERE id = ?", (row["id"],))
        self.assertEqual([m["importance"] for m in self.memories()], [3])   # the old one is back

    def test_a_changed_view_replaces_the_older_view(self):
        self.feel(feeling="has come to trust", text="Alex covered for Jordan twice.", strength=3)
        self.mem.advance(2)
        self.feel(feeling="has stopped trusting", text="Alex lied about the keys.", strength=3)
        self.feel(feeling="hurt by", strength=3)
        rows = self.memories()
        self.assertEqual([m["attribute"] for m in rows], ["has stopped trusting", "hurt by"])

    def test_feelings_fade_with_story_days(self):
        self.feel(strength=4)
        row = self.memories()[0]
        self.assertEqual(self.mem.strength(row), 4)
        self.mem.advance(3)
        self.assertEqual(self.mem.strength(row), 3)
        self.mem.advance(6)
        self.assertEqual(self.mem.strength(row), 1)
        self.assertEqual(self.mem.feelings("Jordan"), [])          # below SHOWN
        self.feel(feeling="has come to respect", text="Alex played through the pain.", strength=3)
        view = self.memories()[-1]
        self.mem.advance(6)
        self.assertEqual(self.mem.strength(view), 3)               # views last a week a step

    def test_settling_a_feeling_until_undone(self):
        self.feel()
        self.say("Sorry, Jordan.", "Alex")
        message = self.rows()[-1]["id"]
        [settled] = self.mem.settle_matching("Jordan", "Alex", feelings.negative, "Alex apologized", message)
        self.assertEqual(settled["feeling"], "hurt by")
        [row] = self.memories()
        self.assertEqual(row["status"], "resolved")
        self.assertIn("Settled on day 1: Alex apologized.", row["text"])
        self.assertEqual(self.mem.open_feelings(), [])
        self.conv.undo_last_turn()
        self.assertEqual([m["status"] for m in self.memories()], ["open"])

    def test_a_feeling_never_gives_away_a_private_fact(self):
        facts = [{"text": "Alex's knee is injured.", "known_by": ["Alex"], "keys": ["knee", "limp"]}]
        mem = Memory(self.store, self.thread_id, CAST, USER, private_facts=facts)
        self.assertIsNone(mem.add_feeling("Jordan", "Alex", "worried about", "Alex hid a limp.", 3, self.message))
        self.assertIsNotNone(mem.add_feeling("Alex", "Jordan", "worried about", "Jordan saw the limp.", 3,
                                             self.message))

    def test_a_feeling_links_to_its_memory_which_is_then_kept_and_recalled(self):
        add = self.store.add_memory
        low = add(self.thread_id, "event", "Alex mocked Jordan's free kick in front of the team.", self.message,
                  ["Jordan", "Alex"], importance=2)
        wallet = add(self.thread_id, "event", "Jordan found a wallet on the bench.", self.message, ["Jordan"],
                     importance=2)

        def best():
            with mock.patch.object(memory_module, "SLOTS", 1):
                return [m["id"] for m in self.mem.recall({"Jordan"}, ["Jordan"], None, [], SAME)[1]]

        self.assertEqual(best(), [wallet])
        self.feel(text="Alex mocked Jordan's free kick.", scene_ids={self.message})
        self.assertEqual(self.memories()[-1]["source_id"], low)
        self.assertEqual(best(), [low])                             # the significance bonus

    def test_consolidation_keeps_what_someone_still_feels(self):
        add = self.store.add_memory
        ids = [add(self.thread_id, "event", f"Small thing number {n} happened at the cafe today.", self.message,
                   ["Jordan", "Alex"], importance=1) for n in range(5)]
        self.feel(source_id=ids[0])
        self.models.memory_replies = [{"summary": "A run of small things happened at the cafe that week."}]
        with mock.patch.object(memory_module, "MIN_GROUP", 4), mock.patch.object(memory_module, "KEEP_RECENT", 0):
            result = self.mem.consolidate(self.message, self.models.memory, force=True)
        self.assertEqual(result["merged"], 4)
        kept = [m["id"] for m in self.memories() if m["kind"] == "event"]
        self.assertEqual(kept, [ids[0]])


class RecallTests(MemoryTestCase):
    def setUp(self):
        super().setUp()
        self.say(CAFE)
        self.message = self.rows()[-1]["id"]
        self.mem = self.conv.memory

    def add(self, kind, text, knowers, **extra):
        return self.store.add_memory(self.thread_id, kind, text, self.message, knowers, **extra)

    def test_each_layer_has_its_own_part_and_budget(self):
        for name in ("Jordan", "Taylor", "Eric", "Mia"):
            self.add("fact", f"{name} plays the trumpet in the band.", ["Alex"], subject=name,
                     attribute="instrument", importance=2)
        self.add("fact", "The cafe closes at midnight on weekends.", ["Alex", "Eric"], subject="Cafe",
                 attribute="hours", importance=2)
        for name, feeling, strength in (("Jordan", "hurt by", 4), ("Taylor", "grateful to", 3),
                                        ("Eric", "jealous of", 5), ("Jordan", "impressed by", 2)):
            self.mem.add_feeling("Alex", name, feeling, f"Something {name} did on day one.", strength,
                                 self.message)
        self.add("event", "Alex bought new sneakers at the mall.", ["Alex"])
        with mock.patch.object(memory_module, "FACT_SLOTS", 3), mock.patch.object(memory_module, "FEELING_SLOTS", 2):
            block = self.mem.block("Alex", ["Alex", "Taylor", "Eric"], "Cafe", [], SAME)
        self.assertIn("- Day 1: Alex bought new sneakers at the mall.", block)
        known = block.split("What Alex knows:\n", 1)[1].split("\n\n", 1)[0].split("What still")[0]
        self.assertEqual(len([line for line in known.splitlines() if line.startswith("- ")]), 3)
        self.assertIn("Taylor plays the trumpet", known)           # people here
        self.assertIn("Eric plays the trumpet", known)
        self.assertIn("The cafe closes at midnight", known)        # the place here
        felt = block.split("(feelings to act from, never to name):\n", 1)[1].splitlines()
        self.assertEqual(felt, [
            "- Jealous of Eric, deeply: Something Eric did on day one. (since day 1)",
            "- Grateful to Taylor: Something Taylor did on day one. (since day 1)",
        ])                                                          # the people here first

        narrator = self.mem.narrator_block(["Alex", "Eric"], "Cafe", [], SAME)
        self.assertIn("The cafe closes at midnight", narrator)
        self.assertNotIn("Jealous", narrator)
        self.assertNotIn("trumpet", narrator)                      # only Alex knows those

    def test_describe_by_layer(self):
        self.add("event", "Alex bought new sneakers at the mall.", ["Alex"])
        self.add("fact", "Jordan works at the bike shop.", ["Jordan", "Alex"], subject="Jordan", attribute="job")
        self.mem.add_feeling("Alex", "Jordan", "hurt by", "Jordan laughed at the sneakers.", 4, self.message)
        text = self.mem.describe()
        self.assertLess(text.index("What happened:"), text.index("What people know:"))
        self.assertLess(text.index("What people know:"), text.index("Feelings:"))
        self.assertIn("[fact: Jordan / job, importance 2] Day 1: Jordan works at the bike shop.", text)
        self.assertIn("[Alex: hurt by Jordan, open, strength 4] Day 1: Jordan laughed at the sneakers.", text)
        self.assertNotIn("hurt by", self.mem.describe("Jordan"))   # only Alex knows Alex's feelings
        self.mem.advance(3)
        self.assertIn("open, strength 4 (now 3)", self.mem.describe())

    def test_fork_copies_layers_and_links(self):
        event = self.add("event", "Jordan laughed at Alex's sneakers.", ["Alex", "Jordan"])
        self.mem.add_feeling("Alex", "Jordan", "hurt by", "Jordan laughed at the sneakers.", 4, self.message,
                             source_id=event)
        fork = self.conv.fork()
        rows = self.memories(fork)
        self.assertEqual([(m["kind"], m["layer"]) for m in rows], [("event", "episodic"), ("feeling", "emotional")])
        self.assertEqual(rows[1]["source_id"], rows[0]["id"])
        self.assertNotEqual(rows[0]["id"], event)
        self.assertEqual((rows[1]["subject"], rows[1]["attribute"], rows[1]["status"]), ("Jordan", "hurt by", "open"))


if __name__ == "__main__":
    unittest.main()
