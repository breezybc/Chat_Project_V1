"""Offline tests for Phase 2: story packs, prompts, off-screen scenes,
the narrator, momentum and action-focused length profiles."""

import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import scene_manager  # noqa: E402
from conversation import MOMENTUM_THRESHOLD  # noqa: E402
from length_profiles import ACTION_PROFILES, build_profile  # noqa: E402
from prompts import (  # noqa: E402
    build_character_system_prompt,
    build_narrator_system_prompt,
    build_turn_prompt,
)
from storage import SCHEMA_VERSION, Store  # noqa: E402
from story_pack import (  # noqa: E402
    STORIES_DIR,
    StoryPackError,
    load_all_packs,
    load_pack,
    select_example,
    story_settings,
)
from test_persistence import CAST, EngineTestCase  # noqa: E402


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = content if isinstance(content, str) else json.dumps(content)
    path.write_text(text, encoding="utf-8")


class StoryPackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.pack = self.tmp / "demo"
        write(self.pack / "story.json", {"title": "Demo", "premise": "A test."})
        write(self.pack / "characters" / "a.json", {"name": "Ann", "personality": "Bold."})
        write(self.pack / "characters" / "me.json",
              {"name": "Me", "personality": "Calm.", "is_user": True})

    def test_starter_pack_loads(self):
        pack = load_pack(STORIES_DIR / "locked_box")
        self.assertEqual(pack["title"], "The Locked Box")
        self.assertEqual([c["name"] for c in pack["characters"]], ["Alex", "Jordan", "Taylor"])
        self.assertEqual(pack["user_character"]["name"], "Eric")
        self.assertEqual(pack["settings"]["narration"]["tense"], "present")
        self.assertTrue(pack["settings"]["narrator"])
        self.assertGreaterEqual(len(pack["settings"]["examples"]), 4)
        self.assertTrue(all(c["goals"] for c in pack["characters"]))

    def test_minimal_pack_gets_defaults(self):
        pack = load_pack(self.pack)
        self.assertEqual(pack["settings"]["narration"], {"person": "third", "tense": "present"})
        self.assertFalse(pack["settings"]["narrator"])
        self.assertEqual(pack["characters"][0]["goals"], [])

    def test_example_header_parsed(self):
        write(self.pack / "examples" / "fight.md",
              "---\nfocus: action\nintensity: high\ncontext: A brawl.\n---\n*Ann ducks.*")
        example = load_pack(self.pack)["settings"]["examples"][0]
        self.assertEqual(
            (example["name"], example["focus"], example["intensity"], example["context"], example["text"]),
            ("fight", "action", "high", "A brawl.", "*Ann ducks.*"),
        )

    def assertPackError(self, fragment):
        with self.assertRaises(StoryPackError) as caught:
            load_pack(self.pack)
        self.assertIn(fragment, str(caught.exception))

    def test_needs_exactly_one_user(self):
        write(self.pack / "characters" / "b.json",
              {"name": "Bo", "personality": "Shy.", "is_user": True})
        self.assertPackError("exactly one")

    def test_narrator_name_is_reserved(self):
        write(self.pack / "characters" / "n.json", {"name": "narrator", "personality": "x"})
        self.assertPackError("reserved")

    def test_bad_example_focus(self):
        write(self.pack / "examples" / "x.md", "---\nfocus: dance\n---\nText.")
        self.assertPackError("focus must be")

    def test_invalid_json_names_file(self):
        write(self.pack / "characters" / "a.json", "{not json")
        self.assertPackError("a.json")

    def test_missing_personality(self):
        write(self.pack / "characters" / "a.json", {"name": "Ann"})
        self.assertPackError("personality")

    def test_broken_pack_does_not_block_others(self):
        broken = self.tmp / "broken"
        write(broken / "story.json", {"title": ""})
        packs, errors = load_all_packs(self.tmp)
        self.assertEqual([p["title"] for p in packs], ["Demo"])
        self.assertEqual(len(errors), 1)

    def test_select_example_prefers_focus_then_intensity(self):
        examples = [
            {"name": "a", "focus": "dialogue", "intensity": "high"},
            {"name": "b", "focus": "action", "intensity": "low"},
            {"name": "c", "focus": "action", "intensity": "high"},
        ]
        self.assertEqual(select_example(examples, "action", "high")["name"], "c")
        self.assertEqual(select_example(examples, "action", "medium")["name"], "b")
        self.assertEqual(select_example(examples, "mixed", "high")["name"], "a")
        self.assertIsNone(select_example([], "action", "high"))


class PrivateFactTests(unittest.TestCase):
    """plot.fixed_facts entries with known_by reach only the people who know them."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.pack = self.tmp / "demo"
        write(self.pack / "characters" / "a.json", {"name": "Ann", "personality": "Bold."})
        write(self.pack / "characters" / "b.json", {"name": "Bo", "personality": "Shy."})
        write(self.pack / "characters" / "me.json",
              {"name": "Me", "personality": "Calm.", "is_user": True})

    def load(self, facts, **story):
        write(self.pack / "story.json", {
            "title": "Demo", "plot": {"fixed_facts": facts},
            "supporting_cast": [{"name": "Sam Ortiz", "aliases": ["Sam"]}], **story,
        })
        return load_pack(self.pack)

    def prompts(self, pack):
        story = {"title": pack["title"], "premise": "", "settings": pack["settings"]}
        user, (ann, bo) = pack["user_character"], pack["characters"]
        return {
            "Ann": build_character_system_prompt(ann, user, story),
            "Bo": build_character_system_prompt(bo, user, story),
            "Narrator": build_narrator_system_prompt(user, story, [ann, bo]),
            "Sam": build_narrator_system_prompt(
                user, story, [ann, bo], voice=pack["settings"]["supporting_cast"][0]),
        }

    def test_loader_normalizes_and_resolves_names(self):
        pack = self.load(["The bus leaves at six.",
                          {"text": "Ann's knee is hurt.", "known_by": ["ann", "Sam"]}])
        self.assertEqual(pack["settings"]["plot"]["fixed_facts"], [
            {"text": "The bus leaves at six.", "known_by": [], "keys": [], "minor": False},
            {"text": "Ann's knee is hurt.", "known_by": ["Ann", "Sam Ortiz"], "keys": [], "minor": False},
        ])

    def test_unknown_knower_is_an_error(self):
        with self.assertRaises(StoryPackError) as caught:
            self.load([{"text": "A secret.", "known_by": ["Zed"]}])
        self.assertIn("Zed", str(caught.exception))

    def test_empty_known_by_is_an_error(self):
        with self.assertRaises(StoryPackError):
            self.load([{"text": "A secret.", "known_by": []}])

    def test_each_prompt_gets_only_its_facts(self):
        prompts = self.prompts(self.load([
            "The bus leaves at six.",
            {"text": "Ann's knee is hurt.", "known_by": ["Ann", "Sam"]},
            {"text": "Bo is quitting.", "known_by": ["Bo"]},
        ]))
        for prompt in prompts.values():
            self.assertIn("The bus leaves at six.", prompt)
        self.assertIn("Ann's knee is hurt. (only Ann and Sam Ortiz know this)", prompts["Ann"])
        self.assertNotIn("Bo is quitting", prompts["Ann"])
        self.assertIn("Bo is quitting. (only Bo knows this)", prompts["Bo"])
        self.assertNotIn("knee", prompts["Bo"])
        # The narrator sees both, under the do-not-reveal heading ...
        self.assertIn("PRIVATE FACTS", prompts["Narrator"])
        self.assertIn("Bo is quitting. (known only to Bo)", prompts["Narrator"])
        # ... but speaking for Sam, only what Sam knows.
        self.assertIn("Ann's knee is hurt. (only Sam Ortiz and Ann know this)", prompts["Sam"])
        self.assertNotIn("Bo is quitting", prompts["Sam"])
        self.assertNotIn("PRIVATE FACTS", prompts["Sam"])

    def test_a_minor_fact_is_background(self):
        """John, Dec 10: Bonnie's ankle is a minor fact, not the story."""
        prompts = self.prompts(self.load([
            {"text": "Ann's knee is a little sore.", "known_by": ["Ann"], "minor": True},
            {"text": "Bo is quitting.", "known_by": ["Bo"]},
        ]))
        self.assertIn("IN THE BACKGROUND", prompts["Ann"])
        self.assertIn("Ann's knee is a little sore. (only Ann knows this)", prompts["Ann"])
        self.assertNotIn("FIXED FACTS", prompts["Ann"])
        self.assertNotIn("knee", prompts["Bo"])
        # The narrator sees it as background, not among the private facts.
        narrator = prompts["Narrator"]
        self.assertIn("Ann's knee is a little sore. (known only to Ann)", narrator)
        self.assertLess(narrator.index("Bo is quitting"), narrator.index("IN THE BACKGROUND"))
        self.assertGreater(narrator.index("Ann's knee"), narrator.index("IN THE BACKGROUND"))
        with self.assertRaises(StoryPackError):
            self.load([{"text": "x", "known_by": ["Ann"], "minor": "yes"}])

    def test_pitch_rivals_ankle_is_minor(self):
        pack = load_pack(Path(__file__).resolve().parents[1] / "stories" / "pitch_rivals")
        ankle = next(f for f in pack["settings"]["plot"]["fixed_facts"] if "ankle" in f["keys"])
        self.assertTrue(ankle["minor"])

    def test_old_string_facts_still_work(self):
        settings = story_settings({"plot": {"fixed_facts": ["The cat did it."]}})
        self.assertEqual(settings["plot"]["fixed_facts"], [{"text": "The cat did it.", "known_by": [], "keys": [], "minor": False}])

    def test_pitch_rivals_keeps_secrets_private(self):
        pack = load_pack(STORIES_DIR / "pitch_rivals")
        story = {"title": pack["title"], "premise": pack["premise"], "settings": pack["settings"]}
        cast = {profile["name"]: profile for profile in pack["characters"]}
        maddie = build_character_system_prompt(cast["Maddie"], pack["user_character"], story)
        narrator = build_narrator_system_prompt(pack["user_character"], story, list(cast.values()))
        self.assertNotIn("talking to NFL agents", maddie)
        self.assertIn("talking to NFL agents", narrator)


class PromptTests(unittest.TestCase):
    def setUp(self):
        self.story = {
            "title": "Demo", "premise": "A test premise.",
            "settings": story_settings({
                "style": "Write plainly.",
                "plot": {"outline": ["The key is missing."], "fixed_facts": ["The cat did it."]},
            }),
        }
        self.alex = {**CAST[0], "goals": ["Find the key."], "secrets": ["Owes money."],
                     "knowledge": [], "pronouns": "he/him"}
        self.user = {"name": "Eric", "personality": "Curious.", "description": ""}

    def test_character_prompt_has_motives_voice_and_rules(self):
        prompt = build_character_system_prompt(self.alex, self.user, self.story)
        for expected in (
            "Find the key.", "Owes money.", "Pronouns: he/him", "The cat did it.",
            "third person and present tense", "*Alex sets the mug down",
            'Never use "I"', "Eric is a main character",
            "describe the attempt and stop there", "Write plainly.",
            "never decides what Eric does",
        ):
            self.assertIn(expected, prompt)

    def test_past_tense_voice(self):
        self.story["settings"]["narration"]["tense"] = "past"
        prompt = build_character_system_prompt(self.alex, self.user, self.story)
        self.assertIn("*Alex set the mug down", prompt)

    def test_narrator_prompt(self):
        prompt = build_narrator_system_prompt(self.user, self.story, [self.alex])
        self.assertIn("You are not a character", prompt)
        self.assertIn("No dialogue.", prompt)
        self.assertIn("- Alex:", prompt)

    def test_turn_prompt_optional_sections(self):
        profile = build_profile("low", "mixed")
        plain = build_turn_prompt("Alex", "", "{}", profile, user_name="Eric")
        self.assertNotIn("OFF-SCREEN", plain)
        self.assertNotIn("MOMENTUM", plain)
        self.assertNotIn("STYLE EXAMPLE", plain)
        self.assertTrue(plain.rstrip().endswith("closing summary."))
        self.assertIn("Write Alex's next turn.", plain)

        full = build_turn_prompt(
            "Alex", "", "{}", profile, user_name="Eric", offscreen_location="Cafe",
            stalled=True, example={"context": "A storm.", "text": "*Rain.*"},
        )
        self.assertIn("This scene takes place at Cafe. Eric is not here.", full)
        self.assertIn("MOMENTUM", full)
        self.assertIn("Context: A storm.\n*Rain.*", full)

    def test_profiles(self):
        self.assertEqual(build_profile("high", "action")["num_predict"], ACTION_PROFILES["high"]["num_predict"])
        self.assertEqual(build_profile("high", "dialogue")["dialogue_sentences"], 6)
        narrator = build_profile("low", "mixed", narrator=True)
        self.assertEqual(narrator["dialogue_sentences"], 0)
        self.assertIn("Dialogue: none.", build_turn_prompt("Narrator", "", "{}", narrator, user_name="E"))


class OffScreenTests(EngineTestCase):
    def setUp(self):
        super().setUp()
        self.models.scene_updates["sit in the cafe"] = [
            {"character": name, "location": "Cafe"} for name in ("Eric", "Alex", "Jordan", "Taylor")
        ]
        self.models.scene_updates["I head home"] = [{"character": "Eric", "location": "Home"}]
        self.say("*Alex, Jordan, Taylor and I sit in the cafe.*", "Alex")
        self.say("*I head home.*")  # nobody is home with Eric

    def test_continue_at_named_place_runs_off_screen(self):
        self.models.route_queue = ["Jordan"]
        self.conv.continue_conversation(location="cafe")
        last = self.rows()[-1]
        self.assertEqual((last["speaker"], last["focus_location"]), ("Jordan", "Cafe"))
        self.assertIn("OFF-SCREEN SCENE", self.models.router_prompts[-1])
        self.assertIn("Eric is not here", self.models.turn_prompts[-1][1])
        status = [e for e in self.events if e["type"] == "batch_status"][-1]
        self.assertEqual(status["location"], "Cafe")

    def test_unknown_place_raises_and_saves_nothing(self):
        before = self.rows()
        with self.assertRaises(ValueError) as caught:
            self.conv.continue_conversation(location="the moon")
        self.assertIn("Cafe", str(caught.exception))
        self.assertEqual(self.rows(), before)

    def test_continue_moves_off_screen_when_nobody_is_with_user(self):
        self.models.route_queue = ["Taylor"]
        self.conv.continue_conversation()
        self.assertEqual(self.rows()[-1]["focus_location"], "Cafe")
        self.assertTrue(any("Continuing at Cafe" in e.get("text", "") for e in self.events))

    def test_retry_reruns_off_screen_batch_in_same_place(self):
        self.models.route_queue = ["Jordan"]
        self.conv.continue_conversation(location="Cafe")
        self.models.route_queue = ["Alex"]
        self.conv.retry()
        last = self.rows()[-1]
        self.assertEqual((last["speaker"], last["focus_location"]), ("Alex", "Cafe"))

    def test_user_message_returns_scene_to_user(self):
        self.say("*I make tea.*")
        self.assertNotIn("OFF-SCREEN SCENE", self.models.router_prompts[-1])


class NarratorTests(EngineTestCase):
    STORY_SETTINGS = {"narrator": True}

    def test_narrator_offered_and_writes_narration_only(self):
        self.say("Hello", "Narrator")
        self.assertIn('Put "Narrator" in "concerned"', self.models.router_prompts[0])
        last = self.rows()[-1]
        self.assertEqual(last["speaker"], "Narrator")
        self.assertTrue(all(s["type"] == "narration" for s in last["segments"]))
        self.assertIn("You are not a character", self.models.turn_prompts[-1][0])

    def test_narrator_not_offered_twice_in_a_row(self):
        self.say("*The lights flicker.*", "Narrator")
        self.models.route_queue = ["Narrator", "Alex"]
        self.conv.continue_conversation()
        # Right after the narrator: not offered, so Alex goes first; after
        # Alex the narrator may speak again.
        self.assertNotIn('Put "Narrator" in "concerned"', self.models.router_prompts[-1])
        self.assertEqual([r["speaker"] for r in self.rows()[-2:]], ["Alex", "Narrator"])
        self.models.route_queue = ["Alex"]
        self.conv.continue_conversation()
        self.assertNotIn('Put "Narrator" in "concerned"', self.models.router_prompts[-1])

    def test_narrator_toggle_persists(self):
        self.conv.set_narrator(False)
        self.assertFalse(self.open().narrator_enabled)
        self.say("Hello", "Alex")
        self.assertNotIn('Put "Narrator" in "concerned"', self.models.router_prompts[-1])


class MomentumAndFocusTests(EngineTestCase):
    def test_momentum_flag_after_quiet_stretch(self):
        for i in range(MOMENTUM_THRESHOLD // 2):
            self.say(f"Small talk {i}", "Alex", "Jordan")
        self.assertNotIn("MOMENTUM", self.models.turn_prompts[-1][1])
        self.say("More small talk", "Taylor")
        self.assertIn("MOMENTUM", self.models.router_prompts[-1])
        self.assertIn("MOMENTUM", self.models.turn_prompts[-1][1])

    def test_medium_scene_resets_momentum(self):
        for i in range(MOMENTUM_THRESHOLD // 2):
            self.say(f"Small talk {i}", "Alex", "Jordan")
        self.models.route_queue = [{"next_speaker": "Taylor", "intensity": "medium"}]
        self.conv.user_message("Big news")
        self.say("And then", "Alex")
        self.assertNotIn("MOMENTUM", self.models.turn_prompts[-1][1])

    def test_action_focus_uses_action_profile(self):
        self.models.route_queue = [{"next_speaker": "Alex", "intensity": "high", "focus": "action"}]
        self.conv.user_message("*The shelf topples!*")
        self.assertEqual(self.models.turn_prompts[-1][2], ACTION_PROFILES["high"]["num_predict"])
        status = [e for e in self.events if e["type"] == "batch_status"][-1]
        self.assertEqual(status["focus"], "action")


class SceneSpotTests(EngineTestCase):
    def test_spot_inside_a_room_is_not_a_location(self):
        self.models.scene_updates["kitchen"] = [
            {"character": name, "location": "Flat / Kitchen"} for name in ("Eric", "Alex")
        ]
        self.models.scene_updates["door"] = [{"character": "Alex", "location": "Flat / Doorway"}]
        self.models.scene_updates["street"] = [{"character": "Alex", "location": "Street"}]
        self.models.scene_updates["number"] = [{"character": "Alex", "location": 42}]
        self.say("*Alex and I sit in the kitchen.*")
        for text in ("*Alex heads for the door.*", "*number*"):
            self.say(text)
            self.assertEqual(self.conv.scene_manager.location_of("Alex"), "Flat / Kitchen")
        self.say("*Alex walks out to the street.*")
        self.assertEqual(self.conv.scene_manager.location_of("Alex"), "Street")


class SceneNarrationGuardTests(EngineTestCase):
    """Only narration places anyone, whatever the extraction model returns
    (live: an invitation "come with me to the bonfire at Crandon Park"
    moved two characters there)."""

    def setUp(self):
        super().setUp()
        self.models.scene_updates["cafe"] = [
            {"character": name, "location": "Cafe"} for name in ("Eric", "Alex", "Jordan")
        ]
        self.say("*Alex, Jordan and I sit down in the cafe.*")   # an opening names its people (error 49)

    def test_dialogue_alone_moves_nobody(self):
        self.models.scene_updates["bonfire"] = [
            {"character": name, "location": "Crandon Park"} for name in ("Alex", "Jordan")
        ]
        self.say("Alex, Jordan: come with me to the bonfire at Crandon Park tonight.")
        self.assertEqual(self.conv.scene_manager.location_of("Alex"), "Cafe")
        self.assertEqual(self.conv.scene_manager.location_of("Jordan"), "Cafe")

    def test_place_named_only_in_dialogue_is_not_a_move(self):
        self.models.scene_updates["Crandon"] = [{"character": "Alex", "location": "Crandon Park"}]
        self.say('*Alex leans back in his chair.* "Crandon Park? Maybe."')
        self.assertEqual(self.conv.scene_manager.location_of("Alex"), "Cafe")

    def test_place_named_in_narration_is_a_move(self):
        self.models.scene_updates["Crandon"] = [{"character": "Alex", "location": "Crandon Park"}]
        self.say("*Alex drives off to Crandon Park.*")
        self.assertEqual(self.conv.scene_manager.location_of("Alex"), "Crandon Park")

    def test_known_place_needs_no_name(self):
        self.models.scene_updates["street"] = [{"character": "Jordan", "location": "Street"}]
        self.say("*Jordan steps out to the street.*")
        self.models.scene_updates["walks back in"] = [{"character": "Jordan", "location": "Cafe"}]
        self.say("*Jordan walks back in and sits down.*")
        self.assertEqual(self.conv.scene_manager.location_of("Jordan"), "Cafe")

    def test_scene_header_puts_the_user_there(self):
        # Live: "*That evening at The Rat… Bonnie and Malik arrive*" moved them
        # and left Eric at the stadium, so nobody could answer him there.
        self.models.scene_updates["The Rat"] = [
            {"character": name, "location": "The Rat"} for name in ("Alex", "Jordan")
        ]
        self.say("*That evening at The Rat, the campus bar. Alex and Jordan hold a table.* Over here!")
        self.assertEqual(self.conv.scene_manager.location_of("Eric"), "The Rat")

    def test_header_sentence_must_not_be_an_action(self):
        self.models.scene_updates["steps outside"] = [{"character": "Jordan", "location": "Outside"}]
        self.say("*Jordan steps outside to take a call.* See you in a bit.")
        self.assertEqual(self.conv.scene_manager.location_of("Eric"), "Cafe")
        self.assertEqual(self.conv.scene_manager.location_of("Jordan"), "Outside")

    def test_time_skip_leaves_nobody_in_last_nights_place(self):
        # Live: "*Next morning, the film room.*" left everyone else at the bar.
        self.models.scene_updates["film room"] = [{"character": "Eric", "location": "Film Room"}]
        self.say("*Next morning, the film room. Coach pauses the clip.* Ready?")
        manager = self.conv.scene_manager
        self.assertEqual(manager.location_of("Eric"), "Film Room")
        self.assertIsNone(manager.location_of("Alex"))
        # Not established means not in the new scene (Dec 7), but still
        # callable by name: nobody from last night answers "Ready?".
        eligible, addressable = manager.eligible_characters()
        self.assertNotIn("Alex", eligible)
        self.assertIn("Alex", addressable)
        self.assertEqual(self.rows()[-1]["speaker"], "Eric")
        # Called by name, Alex answers, and is in the film room from then on.
        self.say("Alex, you coming?", "Alex")
        self.assertEqual(self.rows()[-1]["speaker"], "Alex")
        self.assertEqual(manager.location_of("Alex"), "Film Room")

    def test_a_move_without_a_time_skip_keeps_the_others(self):
        self.models.scene_updates["parking lot"] = [{"character": "Eric", "location": "Parking Lot"}]
        self.say("*Outside, by the parking lot fence.* Anyone here?")
        self.assertEqual(self.conv.scene_manager.location_of("Alex"), "Cafe")

    def test_no_narration_makes_no_call(self):
        calls = []
        original = self.models.scene
        self.models.scene = lambda *args: calls.append(args) or original(*args)
        with mock.patch.object(scene_manager, "generate_scene_update", self.models.scene):
            self.say("Hi, everyone.")
        self.assertEqual(calls, [])


class MigrationTests(unittest.TestCase):
    def test_version_1_database_upgrades(self):
        path = Path(tempfile.mkdtemp()) / "old.db"
        conn = sqlite3.connect(path)
        conn.executescript("""
            CREATE TABLE stories (id INTEGER PRIMARY KEY, title TEXT NOT NULL UNIQUE,
                premise TEXT NOT NULL DEFAULT '', settings TEXT NOT NULL DEFAULT '{}',
                created_at TEXT);
            CREATE TABLE characters (id INTEGER PRIMARY KEY, story_id INTEGER, name TEXT,
                is_user INTEGER, position INTEGER, profile TEXT);
            CREATE TABLE threads (id INTEGER PRIMARY KEY, story_id INTEGER, title TEXT,
                settings TEXT DEFAULT '{}', forked_from INTEGER, created_at TEXT, updated_at TEXT);
            CREATE TABLE messages (id INTEGER PRIMARY KEY AUTOINCREMENT, thread_id INTEGER,
                turn INTEGER, batch INTEGER, speaker TEXT, message_type TEXT, segments TEXT,
                tier TEXT, scene_state TEXT, created_at TEXT);
            INSERT INTO stories (id, title) VALUES (1, 'Old');
            INSERT INTO threads (id, story_id, title) VALUES (1, 1, 'T');
            INSERT INTO messages (thread_id, turn, batch, speaker, message_type, segments, scene_state)
                VALUES (1, 1, 0, 'Eric', 'user', '[]', '{}');
            PRAGMA user_version = 1;
        """)
        conn.close()

        store = Store(path)
        self.addCleanup(store.close)
        self.assertEqual(store.conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
        messages = store.load_messages(1)
        self.assertEqual(len(messages), 1)
        self.assertIsNone(messages[0]["focus_location"])
        self.assertIsNone(messages[0]["agency_state"])
        self.assertIsNone(messages[0]["relationship_state"])
        self.assertIsNone(messages[0]["memory_state"])
        self.assertEqual(store.load_memories(1), [])


if __name__ == "__main__":
    unittest.main()
