"""Offline tests for feelings (the emotional layer of memory, feelings.py):
what checked relationship events, broken promises and confirmed trends
leave each character feeling, how they settle, and where they show. Every
model call is faked."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

import feelings  # noqa: E402
from character_arcs import remembered_lines  # noqa: E402
from character_state import CharacterState  # noqa: E402
from test_character_state import ERIC, PEOPLE, message, review  # noqa: E402
from test_memory import CAFE, HOME, PARK, MemoryTestCase, note  # noqa: E402
from test_persistence import CAST as PROFILES, USER  # noqa: E402

CAST = ["Alex", "Jordan", "Taylor"]


def logged(kind, actor, target, matters=2, **extra):
    return {"type": kind, "actor": actor, "target": target, "matters": matters,
            "reason": f"{actor} {kind} {target}", "target_aware": True, **extra}


class FromEventTests(unittest.TestCase):
    def test_what_an_event_leaves(self):
        found, settles = feelings.from_event(logged("mocked", "Alex", "Jordan"), CAST)
        self.assertEqual(found, [{"owner": "Jordan", "about": "Alex", "feeling": "hurt by", "strength": 4,
                                  "text": "Alex mocked Jordan"}])
        self.assertEqual(settles, [])
        # A light jab, an unclear one, or one behind the target's back leaves nothing.
        self.assertEqual(feelings.from_event(logged("mocked", "Alex", "Jordan", 1), CAST), ([], []))
        self.assertEqual(feelings.from_event(logged("mocked", "Alex", "Jordan", ambiguous=True), CAST), ([], []))
        self.assertEqual(feelings.from_event(logged("mocked", "Alex", "Jordan", target_aware=False), CAST),
                         ([], []))
        # Only AI characters have feelings.
        self.assertEqual(feelings.from_event(logged("mocked", "Alex", "Eric"), CAST)[0], [])
        # A betrayal always counts.
        [found] = feelings.from_event(logged("betrayed", "Alex", "Jordan", 1), CAST)[0]
        self.assertEqual((found["feeling"], found["strength"]), ("betrayed by", 3))

    def test_an_act_is_not_a_feeling(self):
        # dec9e: "Bonnie mocking about Maddie" came back as a feeling.
        for act in ("mocking about", "mocking", "teasing", "flirting with"):
            self.assertEqual(feelings.phrase(act), "", act)
        self.assertEqual(feelings.phrase("hurt by"), "hurt by")
        self.assertEqual(feelings.phrase("jealous"), "jealous about")

    def test_both_ways_rivals_and_settling(self):
        found, _ = feelings.from_event(logged("teamed_up", "Alex", "Jordan"), CAST)
        self.assertEqual([(f["owner"], f["about"]) for f in found], [("Jordan", "Alex"), ("Alex", "Jordan")])
        found, _ = feelings.from_event(logged("impressed", "Alex", "Jordan"), CAST, rivals=lambda a, b: True)
        self.assertEqual(found[0]["feeling"], "threatened by")
        _, settles = feelings.from_event(logged("apologized", "Alex", "Jordan", 1), CAST)
        [(owner, about, test, how)] = settles
        self.assertEqual((owner, about, how), ("Jordan", "Alex", "Alex apologized"))
        self.assertTrue(test("hurt by") and test("let down by") and not test("grateful to"))
        found, settles = feelings.from_event(logged("beat_fairly", "Alex", "Jordan"), CAST)
        self.assertEqual(found[0]["feeling"], "wants a rematch with")
        self.assertEqual(settles[0][:2], ("Alex", "Jordan"))      # the winner's own rematch wish goes
        self.assertTrue(settles[0][2]("wants a rematch with"))


class ReviewFeelingTests(unittest.TestCase):
    """The scene review reads feelings (Phase C); Python keeps only those
    backed by words from the scene."""

    def setUp(self):
        self.state = CharacterState(PEOPLE, ERIC)
        self.scene = [message("Bonnie", "*Bonnie glares at Maddie.*|\"You took my spot. Again.\"", index=11),
                      message("Maddie", "\"Coach picked me. Deal with it.\"", index=12)]

    def apply(self, *characters, feelings=True):
        return self.state.apply_review(review(*characters), ["Bonnie", "Maddie"], self.scene, "s11", 0, 12,
                                       feelings=feelings)

    def test_a_feeling_needs_words_from_the_scene(self):
        report = self.apply({"name": "Bonnie", "feelings": [
            {"about": "Maddie", "feeling": "jealous of", "strength": 3, "why": "Maddie took her spot",
             "quote": "You took my spot"},
            {"about": "Maddie", "feeling": "afraid of", "strength": 2, "why": "x", "quote": "I am scared of her"},
            {"about": "Maddie", "feeling": "stung by", "strength": 1, "why": "", "quote": "Deal with it"},
        ]})
        self.assertEqual([(f["feeling"], f["strength"]) for f in report["feelings"]],
                         [("jealous of", 4), ("stung by", 2)])   # Maddie's own words count too
        self.assertEqual(report["feelings"][1]["text"], "Deal with it.")
        self.assertEqual(report["dropped"], [("Bonnie", "feeling: afraid of Maddie", "its words aren't in the scene")])
        self.assertEqual(self.apply({"name": "Bonnie", "feelings": [
            {"about": "Maddie", "feeling": "jealous of", "quote": "You took my spot"}]}, feelings=False)["feelings"],
            [])

    def test_settling_needs_words_from_the_scene(self):
        report = self.apply({"name": "Bonnie", "settled": ["f1"], "settled_quote": "Coach picked me"})
        self.assertEqual(report["settle"], [{"owner": "Bonnie", "id": "F1", "quote": "Coach picked me.",
                                             "speaker": "Maddie"}])
        report = self.apply({"name": "Bonnie", "settled": "F1", "settled_quote": "We hugged it out"})
        self.assertEqual(report["settle"], [])

    def test_the_prompt_asks_for_feelings_only_with_memory_on(self):
        system, prompt = self.state.review_prompt(["Bonnie"], self.scene,
                                                  feelings=["F1: Bonnie: Hurt by Maddie: she laughed"])
        self.assertIn('"feelings"', system)
        self.assertIn('"settled_quote": ""}]}', system)
        self.assertIn("OPEN FEELINGS (ids for \"settled\"; don't report these again as feelings):\n"
                      "F1: Bonnie: Hurt by Maddie: she laughed", prompt)
        system, prompt = self.state.review_prompt(["Bonnie"], self.scene)
        self.assertNotIn('"feelings"', system)
        self.assertNotIn("OPEN FEELINGS", prompt)


class EngineFeelingTests(MemoryTestCase):
    STORY_SETTINGS = {"agency": False}
    MOCK = "Nice shoes, Jordan. Did a clown pick them?"

    def mock_jordan(self, matters=2):
        """Alex mocks Jordan's shoes, and Jordan visibly minds (a hurt
        reaction in public keeps matters 2: relationships.py)."""
        self.models.scripted["Alex"] = [f'"{self.MOCK}"']
        self.models.scripted["Jordan"] = ['"That\'s not funny, Alex."']
        self.models.relationship_events = [[{
            "actor": "Alex", "target": "Jordan", "type": "mocked", "matters": matters,
            "quote": "Did a clown pick them", "reason": "Alex mocked Jordan's shoes"}]]

    def feelings(self, status="open"):
        return [m for m in self.memories() if m["layer"] == "emotional" and m["status"] == status]

    def test_a_slight_that_mattered_leaves_a_feeling_when_the_scene_ends(self):
        self.mock_jordan()
        self.say(CAFE, "Alex", "Jordan")
        self.assertEqual(self.feelings(), [])                    # the scene is still going
        warmth = self.conv.relationships.value("Jordan", "Alex", "warmth")
        self.models.memory_replies = [{"memories": [note("Alex mocked Jordan's shoes in front of everyone.")]}]
        self.say(PARK, "Jordan")

        [row] = self.feelings()
        self.assertEqual((row["knowers"], row["subject"], row["attribute"], row["importance"]),
                         (["Jordan"], "Alex", "hurt by", 4))
        self.assertEqual(row["text"], "Alex mocked Jordan's shoes")
        episode = next(m for m in self.memories() if m["kind"] == "event")
        self.assertEqual(row["source_id"], episode["id"])
        self.assertEqual(row["last_message_id"], self.rows()[-1]["id"])
        event = [e for e in self.events if e["type"] == "feelings"][-1]
        self.assertEqual(event["felt"][0]["feeling"], "hurt by")
        # Alongside the numbers, never moving them.
        self.assertEqual(self.conv.relationships.value("Jordan", "Alex", "warmth"), warmth)

        # Its strength in words, as in the prompts (a night skip reads it: time_skip.serious).
        self.assertIn("feels hurt by Alex, strongly: Alex mocked Jordan's shoes",
                      self.conv._reasons_to_act()["Jordan"])
        self.say("Jordan?", "Jordan")
        self.assertIn("What still matters to Jordan (feelings to act from, never to name):\n"
                      "- Hurt by Alex, strongly: Alex mocked Jordan's shoes (since day 1)", self.prompt_for("Jordan"))
        self.say("Alex?", "Alex")
        self.assertNotIn("Hurt by", self.prompt_for("Alex"))      # only Jordan feels it

        self.conv.undo_last_turn()
        self.conv.undo_last_turn()
        self.conv.undo_last_turn()                                # the turn whose review wrote it
        self.assertEqual(self.feelings(), [])
        self.assertEqual(self.conv.character_state.state["reviewed"], 0)

    def test_a_light_jab_leaves_only_a_mood(self):
        self.mock_jordan(matters=1)
        self.say(CAFE, "Alex", "Jordan")
        self.say(PARK, "Jordan")
        self.assertEqual(self.feelings(), [])

    def test_an_apology_in_a_later_scene_settles_it(self):
        self.mock_jordan()
        self.say(CAFE, "Alex", "Jordan")
        self.say(PARK, "Jordan")
        self.models.scripted["Alex"] = ['"Jordan, I\'m sorry about the shoes thing."']
        self.models.relationship_events = [[{
            "actor": "Alex", "target": "Jordan", "type": "apologized", "matters": 1,
            "quote": "I'm sorry about the shoes thing", "reason": "Alex apologized for the shoes jab"}]]
        self.say("Alex, anything to say?", "Alex")
        self.assertEqual(len(self.feelings()), 1)                 # the park scene is still going
        self.say(HOME)
        self.assertEqual(self.feelings(), [])
        [row] = self.feelings("resolved")
        self.assertIn("Settled on day 1: Alex apologized.", row["text"])
        event = [e for e in self.events if e["type"] == "feelings"][-1]
        self.assertEqual(event["settled"][0]["about"], "Alex")
        self.conv.undo_last_turn()
        self.assertEqual(len(self.feelings()), 1)                 # open again

    def test_a_broken_promise_lets_them_down(self):
        self.models.scripted["Alex"] = ['"Fine, Jordan, I\'ll bring you my notes on Friday."',
                                        '"I forgot the notes. Sorry, Jordan."']
        self.say(CAFE, "Alex")
        self.models.memory_replies = [{"memories": [
            note("Alex promised Jordan to bring the notes on Friday.", kind="promise")]}]
        self.say(PARK, "Alex")
        self.models.memory_replies = [{"promises": [
            {"id": "P1", "status": "broken", "evidence": "I forgot the notes"}]}]
        self.say(HOME)

        [row] = self.feelings()
        self.assertEqual((row["knowers"], row["subject"], row["attribute"], row["importance"]),
                         (["Jordan"], "Alex", "let down by", 3))
        self.assertEqual(row["text"], "Alex promised Jordan to bring the notes on Friday, and broke it.")
        broken = next(m for m in self.memories() if m["kind"] == "promise")
        self.assertEqual((row["source_id"], row["last_message_id"]), (broken["id"], broken["last_message_id"]))
        reasons = self.conv._reasons_to_act()["Jordan"]
        self.assertIn("feels let down by Alex: Alex promised Jordan to bring the notes on Friday, and broke it.",
                      reasons)

    def test_a_confirmed_trend_is_a_changed_view(self):
        self.say(CAFE, "Alex")
        state = self.conv.character_state
        entries = [{"id": n, "speaker": "Alex", "segments": []} for n in (1, 2)]
        for day, scene in enumerate(("s1", "s2")):
            entry, confirmed = state._notice("Jordan", scene, day, {"text": "I've got you, Jordan.", "speaker": "",
                                                                    "index": None},
                                             entries, text="Trusting Alex more", relation=["Alex", "trust", 1])
        self.assertTrue(confirmed)
        view = self.conv._feel_view(entry, 1, "Park")
        self.assertEqual((view["owner"], view["about"], view["feeling"], view["strength"]),
                         ("Jordan", "Alex", "has come to trust", 3))
        self.assertEqual(view["text"], 'seen over 2 scenes, lately: "I\'ve got you, Jordan."')
        # A changed view isn't an urge to act.
        self.assertFalse(any("trust" in line for line in self.conv._reasons_to_act()["Jordan"]))

    def test_the_scene_review_adds_and_settles_feelings(self):
        self.models.scripted["Alex"] = ['"Jordan, you were amazing out there today."']
        self.say(CAFE, "Alex")
        self.models.scripted["Jordan"] = ['"Thanks, Alex. I owe you one, seriously."']
        self.models.state_replies = [{"characters": [{"name": "Jordan", "feelings": [
            {"about": "alex", "feeling": "grateful to", "strength": 2, "why": "Alex praised Jordan's game",
             "quote": "you were amazing out there"}]}]}]
        self.say(PARK, "Jordan")
        self.assertIn('"feelings"', self.models.state_prompts[-1][0])
        [row] = self.feelings()
        self.assertEqual((row["knowers"], row["subject"], row["attribute"], row["importance"], row["text"]),
                         (["Jordan"], "Alex", "grateful to", 3, "Alex praised Jordan's game"))

        self.models.state_replies = [{"characters": [{"name": "Jordan", "settled": ["F1"],
                                                      "settled_quote": "I owe you one"}]}]
        self.say(HOME)
        self.assertIn("F1: Jordan: Grateful to Alex: Alex praised Jordan's game", self.models.state_prompts[-1][1])
        self.assertEqual(self.feelings(), [])
        [row] = self.feelings("resolved")
        self.assertEqual(row["text"], 'Alex praised Jordan\'s game. Settled on day 1: Jordan: "I owe you one, seriously."')

    def test_a_scene_does_not_settle_the_feeling_it_left(self):
        # dec9e: "shut out by Bonnie", left by this scene's events, was
        # settled in the same review by Maddie's own next jab.
        self.mock_jordan()
        self.say(CAFE, "Alex", "Jordan")
        self.models.state_replies = [{"characters": [{"name": "Jordan", "settled": ["F1"],
                                                      "settled_quote": "That's not funny"}]}]
        self.say(PARK)
        self.assertNotIn("F1: Jordan: Hurt by Alex", self.models.state_prompts[-1][1])
        [row] = self.feelings()
        self.assertEqual(row["attribute"], "hurt by")

    def test_the_review_adds_nothing_twice(self):
        self.mock_jordan()
        self.say(CAFE, "Alex", "Jordan")
        self.models.state_replies = [{"characters": [{"name": "Jordan", "feelings": [
            {"about": "Alex", "feeling": "humiliated by", "strength": 3, "why": "the shoes jab",
             "quote": "Did a clown pick them"}]}]}]
        self.say(PARK, "Jordan")
        self.assertEqual([m["attribute"] for m in self.feelings()], ["hurt by"])   # Python's reading first

    def test_memory_off_keeps_no_feelings(self):
        self.store.sync_story("Test Story", PROFILES, USER, settings={"agency": False, "memory": False})
        # A playthrough copies the cards when it starts (Dec 11): a new one.
        self.thread_id = self.store.create_thread(self.story_id)
        self.conv = self.open()
        self.mock_jordan()
        self.say(CAFE, "Alex", "Jordan")
        self.say(PARK, "Jordan")
        self.assertEqual(self.store.load_memories(self.thread_id), [])

    def test_evolve_sees_their_own_feelings(self):
        self.mock_jordan()
        self.say(CAFE, "Alex", "Jordan")
        self.say(PARK, "Jordan")
        lines = remembered_lines(self.store.load_memories(self.thread_id), "Jordan")
        self.assertIn("Day 1: feels hurt by Alex: Alex mocked Jordan's shoes", lines)
        self.assertEqual(remembered_lines(self.store.load_memories(self.thread_id), "Alex"), [])


if __name__ == "__main__":
    unittest.main()
