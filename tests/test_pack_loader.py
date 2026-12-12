"""Offline tests for task 5: unknown-key warnings, the examples' speaker
line and how an example is chosen, plus Pitch Rivals' example coverage."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

from story_pack import (  # noqa: E402
    FOCUS_LEVELS, INTENSITY_LEVELS, STORIES_DIR, StoryPackError, load_pack, select_example,
)


class PackCopyTestCase(unittest.TestCase):
    """A temporary copy of the Pitch Rivals pack to break on purpose."""

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.pack = self.root / "pitch_rivals"
        shutil.copytree(STORIES_DIR / "pitch_rivals", self.pack)

    def edit_json(self, relative, change):
        path = self.pack / relative
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        change(data)
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def write_example(self, name, header, text='*Bonnie shrugs.* "Fine."'):
        (self.pack / "examples" / name).write_text(f"---\n{header}\n---\n{text}\n", encoding="utf-8")


class UnknownKeyTests(PackCopyTestCase):
    def test_shipped_packs_have_no_warnings(self):
        for folder in ("pitch_rivals",):
            self.assertEqual(load_pack(STORIES_DIR / folder)["warnings"], [], folder)

    def test_coach_may_be_talked_about_while_away(self):
        # Error 89 (Eric, Dec 10): a story.json flag, true or false.
        cast = load_pack(STORIES_DIR / "pitch_rivals")["settings"]["supporting_cast"]
        self.assertEqual([p["name"] for p in cast if p.get("talked_about_when_absent")], ["Coach Elena Reyes"])
        self.edit_json("story.json", lambda data: data["supporting_cast"][1].update(talked_about_when_absent="yes"))
        with self.assertRaises(StoryPackError):
            load_pack(self.pack)

    def test_misspelt_card_field_is_named_with_a_guess(self):
        self.edit_json("characters/bonnie.json", lambda card: card.update(goal=["Win."]))
        warnings = load_pack(self.pack)["warnings"]
        self.assertEqual(warnings, ["bonnie.json: unknown key 'goal' is ignored. Did you mean 'goals'?"])

    def test_relationship_entry_keys_are_checked(self):
        self.edit_json("characters/bonnie.json",
                       lambda card: card.setdefault("relationships", {}).update(Maddie={"trust": 1, "warmht": 1}))
        warnings = load_pack(self.pack)["warnings"]
        self.assertIn("bonnie.json relationships.Maddie: unknown key 'warmht' is ignored. Did you mean 'warmth'?",
                      warnings)

    def test_story_json_keys_are_checked_at_every_level(self):
        def change(story):
            story["premis"] = "x"
            story["narration"]["tence"] = "past"
            story["plot"]["fixed_facts"] = [{"text": "A fact.", "known_by": ["Bonnie"], "key": ["fact"]}]
        self.edit_json("story.json", change)
        warnings = load_pack(self.pack)["warnings"]
        self.assertIn("story.json: unknown key 'premis' is ignored. Did you mean 'premise'?", warnings)
        self.assertIn("story.json narration: unknown key 'tence' is ignored. Did you mean 'tense'?", warnings)
        self.assertIn("story.json plot.fixed_facts[0]: unknown key 'key' is ignored. Did you mean 'keys'?",
                      warnings)

    def test_comment_keys_and_unguessable_keys(self):
        self.edit_json("characters/bonnie.json", lambda card: card.update(_comment="notes", zodiac="Leo"))
        self.assertEqual(load_pack(self.pack)["warnings"], ["bonnie.json: unknown key 'zodiac' is ignored."])

    def test_example_header_keys_are_checked(self):
        self.write_example("typo.md", "focus: dialogue\nintensty: low")
        warnings = load_pack(self.pack)["warnings"]
        self.assertEqual(warnings, ["examples/typo.md: unknown key 'intensty' is ignored. Did you mean 'intensity'?"])


class SpeakerTests(PackCopyTestCase):
    def test_speaker_is_matched_to_the_character_name(self):
        self.write_example("bonnie_line.md", "speaker: bonnie\nfocus: dialogue")
        self.write_example("anyone.md", "focus: dialogue")
        examples = {e["name"]: e for e in load_pack(self.pack)["settings"]["examples"]}
        self.assertEqual(examples["bonnie_line"]["speaker"], "Bonnie")
        self.assertEqual(examples["anyone"]["speaker"], "")

    def test_unknown_speaker_is_an_error(self):
        self.write_example("ghost.md", "speaker: Casper")
        with self.assertRaises(StoryPackError):
            load_pack(self.pack)


def example(name, focus, intensity, speaker=""):
    return {"name": name, "focus": focus, "intensity": intensity, "speaker": speaker, "context": "", "text": "."}


class SelectExampleTests(unittest.TestCase):
    EXAMPLES = [
        example("general_exact", "action", "high"),
        example("alex_dialogue", "dialogue", "low", "Alex"),
        example("alex_action", "action", "low", "Alex"),
        example("jordan_action_high", "action", "high", "Jordan"),
    ]

    def pick(self, focus, intensity, speaker):
        return select_example(self.EXAMPLES, focus, intensity, speaker)["name"]

    def test_own_example_with_the_right_focus_wins(self):
        self.assertEqual(self.pick("action", "high", "Alex"), "alex_action")

    def test_someone_elses_example_is_never_preferred(self):
        # Jordan's exact match loses to a general one for Taylor.
        self.assertEqual(self.pick("action", "high", "Taylor"), "general_exact")
        self.assertEqual(self.pick("action", "high", "Jordan"), "jordan_action_high")

    def test_other_voices_only_when_nothing_else(self):
        only = [example("jordan_only", "dialogue", "low", "Jordan")]
        self.assertEqual(select_example(only, "action", "high", "Alex")["name"], "jordan_only")

    def test_without_a_speaker_it_works_as_before(self):
        examples = [example("a", "dialogue", "low"), example("b", "action", "high")]
        self.assertEqual(select_example(examples, "action", "high")["name"], "b")


class PitchRivalsExampleTests(unittest.TestCase):
    def setUp(self):
        self.pack = load_pack(STORIES_DIR / "pitch_rivals")
        self.examples = self.pack["settings"]["examples"]

    # Intimate moments have no example turns of their own: they borrow a
    # "mixed" one (conversation.py), so the pack covers the other three.
    STYLE_FOCUSES = [f for f in FOCUS_LEVELS if f != "intimate"]

    def test_every_focus_and_intensity_is_covered_once(self):
        pairs = sorted((e["focus"], e["intensity"]) for e in self.examples)
        self.assertEqual(pairs, sorted((f, i) for f in self.STYLE_FOCUSES for i in INTENSITY_LEVELS))

    def test_each_character_gets_their_own_voice_for_every_moment(self):
        for profile in self.pack["characters"]:
            name = profile["name"]
            for focus in self.STYLE_FOCUSES:
                for intensity in INTENSITY_LEVELS:
                    chosen = select_example(self.examples, focus, intensity, name)
                    self.assertEqual(chosen["speaker"], name)
                    self.assertEqual(chosen["focus"], focus)

    def test_examples_keep_clear_of_the_private_facts(self):
        keys = {key for fact in self.pack["settings"]["plot"]["fixed_facts"] for key in fact["keys"]}
        for item in self.examples:
            text = (item["text"] + " " + item["context"]).lower()
            for key in keys:
                self.assertNotIn(key.lower(), text, f"{item['name']} mentions '{key}'")


if __name__ == "__main__":
    unittest.main()
