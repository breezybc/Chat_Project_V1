"""Offline tests for the voice_lines / under_stress / appearance fields and
for the echo guard that stops characters repeating each other's lines."""

import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

import conversation as conversation_module  # noqa: E402
from echo_guard import find_echoes, remove_sentences  # noqa: E402
from length_profiles import build_profile  # noqa: E402
from prompts import (  # noqa: E402
    build_character_system_prompt,
    build_narrator_system_prompt,
    build_turn_prompt,
)
from story_pack import STORIES_DIR, load_pack, story_settings  # noqa: E402
from test_persistence import EngineTestCase  # noqa: E402


def said(*parts):
    """Segments from ("n", text) narration and ("d", text) dialogue parts."""
    kinds = {"n": "narration", "d": "dialogue"}
    return [{"type": kinds[kind], "text": text} for kind, text in parts]


class FindEchoesTests(unittest.TestCase):
    def test_whole_reply_copied_from_another_character(self):
        earlier = [("Bonnie", said(("n", "Bonnie crosses her arms."), ("d", '"Rooming together? Please."')))]
        reply = said(("n", "Maddie kicks the turf."), ("d", '"Rooming together? Please."'))
        echoes = find_echoes(reply, earlier)
        self.assertEqual([source for _, source in echoes], ["Bonnie", "Bonnie"])

    def test_narration_alone_is_never_an_echo(self):
        earlier = [("Bonnie", said(("n", "She crosses her arms."), ("d", '"No."')))]
        self.assertEqual(find_echoes(said(("n", "She crosses her arms.")), earlier), [])

    def test_long_sentence_copied_inside_a_new_reply(self):
        earlier = [("Bonnie", said(("d", '"Coach is literally out of her mind this time."')))]
        reply = said(("d", '"Whatever. Coach is literally out of her mind this time. I am packing."'))
        echoes = find_echoes(reply, earlier)
        self.assertEqual(len(echoes), 1)
        self.assertIn("out of her mind", echoes[0][0])

    def test_near_copy_counts(self):
        earlier = [("Bonnie", said(("d", '"You are not seriously putting us in one room."')))]
        reply = said(("d", '"You are not seriously putting us in one room!" Maddie says nothing else.'))
        self.assertTrue(find_echoes(reply, earlier))

    def test_different_lines_pass(self):
        earlier = [("Bonnie", said(("d", '"Obviously this is a joke, babe."')))]
        reply = said(("d", '"Cute. I get the bed by the window, Roberts."'))
        self.assertEqual(find_echoes(reply, earlier), [])

    def test_short_shared_line_needs_the_opener_rule(self):
        earlier = [("Bonnie", said(("d", '"Roommates? In Durham?"')))]
        reply = said(("d", '"Roommates? In Durham?" She laughs. "Pass."'))
        # Two words is below the sentence length, but it's the same opener.
        self.assertEqual(find_echoes(reply, earlier), [])
        openers = [("Bonnie", '"Roommates?')]
        echoes = find_echoes(reply, earlier, openers)
        self.assertEqual(echoes, [('"Roommates?', "Bonnie")])

    def test_common_openers_may_repeat(self):
        openers = [("Bonnie", '"Seriously?')]
        reply = said(("d", '"Seriously? Fine, I will take the top bunk then."'))
        self.assertEqual(find_echoes(reply, [], openers), [])

    def test_copying_own_voice_line(self):
        voice = ['*Already lacing her boots.* "Fine. First to ten crossbar hits buys lunch. Unless you\'re scared."']
        reply = said(("d", '"First to ten crossbar hits buys lunch."'))
        self.assertEqual(find_echoes(reply, [], extra_lines=voice), [('"First to ten crossbar hits buys lunch."', None)])

    def test_trimmed_copy_of_a_voice_line(self):
        # Seen live at 32k: Maddie trimmed "That's" off her own sample line.
        voice = ["That's two smoothies you owe me now. I have a spreadsheet."]
        reply = said(("d", '"Two smoothies you owe me now," Maddie says with a grin.'))
        self.assertTrue(find_echoes(reply, [], extra_lines=voice))

    def test_short_common_chunk_of_a_long_line_is_allowed(self):
        earlier = [("Bonnie", said(("d", '"I really do not know what Coach is thinking with these rooming lists this year."')))]
        reply = said(("d", '"I do not know what to say."'))
        self.assertEqual(find_echoes(reply, earlier), [])

    def test_voice_line_gestures_are_ignored(self):
        voice = ['*Tugs the captain\'s armband straight and looks away.* "Pass to me."']
        reply = said(("d", '"Tugs the captain\'s armband straight and looks away, honestly."'))
        self.assertEqual(find_echoes(reply, [], extra_lines=voice), [])


class RemoveSentencesTests(unittest.TestCase):
    def test_cut_keeps_narration_and_rebalances_quotes(self):
        segments = said(("n", "Maddie shrugs."), ("d", '"Rooming together? Please. I call the window."'))
        result = remove_sentences(segments, ['"Rooming together?', "Please."])
        self.assertEqual(result, said(("n", "Maddie shrugs."), ("d", '"I call the window."')))

    def test_speech_tag_of_a_cut_quote_goes_too(self):
        segments = said(("d", '"Fix it on the field, not in my office." Coach Reyes says. "Now."'))
        result = remove_sentences(segments, ["Fix it on the field, not in my office."])
        self.assertEqual(result, said(("d", '"Now."')))
        # A tag after a quote that stays is kept.
        segments = said(("d", '"Now." Coach Reyes says. "Fix it on the field, not in my office."'))
        result = remove_sentences(segments, ["Fix it on the field, not in my office."])
        self.assertEqual(result, said(("d", '"Now." Coach Reyes says.')))

    def test_cutting_both_ends_of_a_quote_keeps_its_marks(self):
        # Live: Bonnie's echo cut left a bare "To Carter?" that read as narration.
        segments = said(("d", "\"Apologize? To Carter? Please, tell me you're joking, Eric.\""))
        result = remove_sentences(segments, ['"Apologize?', "Please, tell me you're joking, Eric.\""])
        self.assertEqual(result, said(("d", '"To Carter?"')))
        segments = said(("d", "“Apologize? To Carter? Please.”"))
        result = remove_sentences(segments, ["“Apologize?", "Please.”"])
        self.assertEqual(result, said(("d", "“To Carter?”")))

    def test_a_kept_tag_is_not_quoted(self):
        segments = said(("d", '"Fix it." Coach Reyes says, arms folded.'))
        result = remove_sentences(segments, ['"Fix it."'])
        self.assertNotIn('"Coach', " ".join(s["text"] for s in result))

    def test_fully_copied_dialogue_segment_is_dropped(self):
        segments = said(("n", "Maddie shrugs."), ("d", '"Rooming together? Please."'))
        result = remove_sentences(segments, ['"Rooming together?', 'Please."'])
        self.assertEqual(result, said(("n", "Maddie shrugs.")))


class EchoGuardEngineTests(EngineTestCase):
    """Alex speaks first; Jordan's replies come from `self.jordan_replies`."""

    def setUp(self):
        super().setUp()
        self.jordan_replies = []
        self.prompts = []
        patch = mock.patch.object(conversation_module, "generate_response", self.character)
        patch.start()
        self.addCleanup(patch.stop)

    def character(self, system_prompt, prompt, *, think=False, num_predict=0):
        self.prompts.append(prompt)
        name = re.search(r"Write (\w+)'s next turn", prompt).group(1)
        if name == "Jordan":
            return self.jordan_replies.pop(0)
        if self.alex_replies:
            return self.alex_replies.pop(0)
        return '*Alex grins.* "Road trip to Durham, everybody pack light."'

    alex_replies = ()

    def test_own_line_from_beyond_the_window_is_still_an_echo(self):
        # Live: Maddie's reply came back word for word ten messages later,
        # past the eight-message window.
        self.jordan_replies = ['*Jordan leans back.* "Don\'t threaten me with glitter, that\'s a weapon."']
        self.say("Glitter?", "Jordan")
        self.alex_replies = ['"The bus leaves at six."', '"Bring a jacket, Durham gets cold."',
                             '"Coach wants the bags labelled."', '"Snacks are on me this time."',
                             '"Somebody wake Taylor up."', '"Last one on buys dinner."']
        for i in range(6):
            self.say(f"Next point {i}.", "Alex")
        self.jordan_replies = [
            '*Jordan leans back.* "Don\'t threaten me with glitter, that\'s a weapon."',
            '*Jordan laughs.* "Fine, you win this one."',
        ]
        self.say("Jordan?", "Jordan")
        self.assertEqual(self.last_reply()[1]["text"], '"Fine, you win this one."')
        self.assertEqual(self.echo_events()[0]["sources"], ["Jordan"])

    def echo_events(self):
        return [event for event in self.events if event["type"] == "echo"]

    def last_reply(self):
        return self.conv.history[-1]["segments"]

    def test_second_speaker_is_shown_what_was_already_said(self):
        self.jordan_replies = ['*Jordan sighs.* "I am not packing light."']
        self.say("We leave at six.", "Alex", "Jordan")
        alex_prompt, jordan_prompt = self.prompts
        self.assertNotIn("ALREADY SAID", alex_prompt)
        self.assertIn("ALREADY SAID SINCE ERIC'S LAST MESSAGE", jordan_prompt)
        self.assertIn('Alex: "Road trip to Durham, everybody pack light."', jordan_prompt)
        # It sits near the end, just before the instruction to write.
        self.assertLess(jordan_prompt.index("ALREADY SAID"), jordan_prompt.index("Write Jordan's next turn"))
        self.assertEqual(self.echo_events(), [])

    def test_copied_reply_is_regenerated(self):
        self.jordan_replies = [
            '*Jordan shrugs.* "Road trip to Durham, everybody pack light."',
            '*Jordan shrugs.* "Six in the morning? Hard pass."',
        ]
        self.say("We leave at six.", "Alex", "Jordan")
        self.assertEqual(self.last_reply()[1]["text"], '"Six in the morning? Hard pass."')
        self.assertIn("YOUR LAST DRAFT WAS REJECTED", self.prompts[-1])
        self.assertIn("Road trip to Durham, everybody pack light.", self.prompts[-1].split("REJECTED")[1])
        self.assertEqual([e["action"] for e in self.echo_events()], ["retried"])

    def test_copied_lines_are_cut_when_the_retry_copies_too(self):
        self.jordan_replies = [
            '*Jordan shrugs.* "Road trip to Durham, everybody pack light."',
            '*Jordan shrugs.* "Road trip to Durham, everybody pack light. Not me."',
        ]
        self.say("We leave at six.", "Alex", "Jordan")
        self.assertEqual(self.last_reply(), said(("n", "Jordan shrugs."), ("d", '"Not me."')))
        self.assertEqual([e["action"] for e in self.echo_events()], ["retried", "removed"])
        self.assertEqual(self.echo_events()[1]["sources"], ["Alex"])

    def test_cut_copy_takes_its_speech_tag_along(self):
        # Seen live (error 25): the copied quote was cut and "Coach Reyes
        # says." was left on its own.
        self.jordan_replies = [
            '*Jordan shrugs.* "Road trip to Durham, everybody pack light." Jordan says.',
            '*Jordan shrugs.* "Road trip to Durham, everybody pack light." Jordan says.',
            '*Jordan shrugs.* "Road trip to Durham, everybody pack light." Jordan says.',
        ]
        self.say("We leave at six.", "Alex", "Jordan")
        # Cut to narration only twice (error 51): the batch ends.
        self.assertEqual([entry["speaker"] for entry in self.conv.history], ["Eric", "Alex"])
        self.assertFalse(any("Jordan says" in s["text"] for e in self.conv.history for s in e["segments"]))

    def test_a_reply_cut_to_narration_only_is_regenerated_once_more(self):
        # Error 51 (Eric, Dec 9; live, dec10c turn 37): Bonnie's reply was cut
        # to a shrug, and her next one answered the request a turn late.
        copy = '"Road trip to Durham, everybody pack light."'
        self.jordan_replies = [f"*Jordan shrugs.* {copy}", f"*Jordan shrugs.* {copy}",
                               '*Jordan shrugs.* "Fine. I\'ll pack the cooler."']
        self.say("We leave at six.", "Alex", "Jordan")
        self.assertEqual(self.last_reply(), said(("n", "Jordan shrugs."), ("d", '"Fine. I\'ll pack the cooler."')))
        self.assertEqual(len([p for p in self.prompts if "Write Jordan's next turn" in p]), 3)
        self.assertTrue(any("cut to narration only" in e.get("text", "") for e in self.events))

    def test_a_reply_that_was_narration_only_from_the_start_is_kept(self):
        self.jordan_replies = ["*Jordan shrugs and keeps packing.*"]
        self.say("We leave at six.", "Alex", "Jordan")
        self.assertEqual(self.last_reply(), said(("n", "Jordan shrugs and keeps packing.")))
        self.assertEqual(len([p for p in self.prompts if "Write Jordan's next turn" in p]), 1)

    def test_repeating_own_opener_on_continue_is_regenerated(self):
        self.jordan_replies = [
            '"Convenient?" *Jordan kicks a pebble.*',
            '"Convenient?" *Jordan snorts.* "It is a hostage situation."',
            '*Jordan snorts.* "It is a hostage situation."',
        ]
        self.say("You two are rooming together.", "Jordan")
        self.models.route_queue = ["Jordan"]
        self.conv.continue_conversation()
        self.assertEqual(self.last_reply()[1]["text"], '"It is a hostage situation."')
        self.assertEqual(self.echo_events()[0]["sources"], ["Jordan"])

    def test_batch_ends_if_nothing_but_copies_is_left(self):
        copy = '"Road trip to Durham, everybody pack light."'
        self.jordan_replies = [copy, copy]
        self.say("We leave at six.", "Alex", "Jordan")
        self.assertEqual([entry["speaker"] for entry in self.conv.history], ["Eric", "Alex"])
        self.assertIn("nothing left after removing repeated lines", self.events[-1]["text"])


class CardFieldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pack = load_pack(STORIES_DIR / "pitch_rivals")
        cls.story = {
            "title": cls.pack["title"], "premise": cls.pack["premise"],
            "settings": story_settings(cls.pack["settings"]),
        }
        cls.bonnie = next(c for c in cls.pack["characters"] if c["name"] == "Bonnie")

    def test_loader_keeps_new_fields(self):
        self.assertGreaterEqual(len(self.bonnie["voice_lines"]), 3)
        self.assertTrue(self.bonnie["under_stress"].startswith("Rattled:"))
        self.assertIn("teal eyes", self.bonnie["appearance"])

    def test_character_prompt_uses_new_fields(self):
        prompt = build_character_system_prompt(self.bonnie, self.pack["user_character"], self.story)
        self.assertIn("Appearance: Tall and athletic", prompt)
        self.assertIn("HOW BONNIE SOUNDS", prompt)
        self.assertIn("never reuse these lines", prompt)
        self.assertIn(self.bonnie["voice_lines"][0], prompt)
        self.assertIn("BONNIE UNDER PRESSURE", prompt)
        self.assertIn("Breaking point:", prompt)

    def test_user_voice_and_stress_stay_out_of_prompts(self):
        user = {**self.pack["user_character"], "appearance": "Lanyard, tablet, sunburnt neck.",
                "voice_lines": ["Eric says something."], "under_stress": "Rattled: jokes."}
        prompt = build_character_system_prompt(self.bonnie, user, self.story)
        self.assertIn("Appearance: Lanyard, tablet, sunburnt neck.", prompt)
        self.assertNotIn("Eric says something.", prompt)
        self.assertNotIn("Rattled: jokes.", prompt)

    def test_narrator_sees_appearance(self):
        prompt = build_narrator_system_prompt(self.pack["user_character"], self.story, self.pack["characters"])
        self.assertIn("Looks: Tall and athletic", prompt)

    def test_cards_without_new_fields_still_work(self):
        plain = {"name": "Alex", "personality": "Outgoing."}
        user = {"name": "Eric", "personality": "Curious."}
        prompt = build_character_system_prompt(plain, user, self.story)
        self.assertNotIn("SOUNDS", prompt)
        self.assertNotIn("UNDER PRESSURE", prompt)
        self.assertNotIn("Appearance:", prompt)

    def test_turn_prompt_without_extras_is_unchanged(self):
        profile = build_profile("low", "mixed")
        prompt = build_turn_prompt("Bonnie", "", "{}", profile, user_name="Eric")
        self.assertNotIn("ALREADY SAID", prompt)
        self.assertNotIn("REJECTED", prompt)


if __name__ == "__main__":
    unittest.main()
