"""Offline tests for reply_cleanup.py and its use in the engine."""

import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

import conversation as conversation_module  # noqa: E402
from reply_cleanup import (  # noqa: E402
    strip_foreign,
    drop_bare_tags,
    find_user_control,
    is_bare_tag,
    remove_narration,
    repair_segments,
    tidy_dialogue,
)
from test_persistence import EngineTestCase  # noqa: E402

OTHERS = ["Bonnie", "Malik", "Eric"]


def d(text):
    return {"type": "dialogue", "text": text}


def n(text):
    return {"type": "narration", "text": text}


def repair(*segments, speaker="Maddie"):
    return repair_segments(list(segments), speaker, OTHERS)[0]


class RepairTests(unittest.TestCase):
    def test_unmarked_narration_before_speech(self):
        result = repair(d('Maddie crosses her arms, glaring at Bonnie. "Housemates? Please."'))
        self.assertEqual(result, [n("Maddie crosses her arms, glaring at Bonnie."), d('"Housemates? Please."')])

    def test_unmarked_narration_after_speech(self):
        result = repair(d('"Hold that thought." He pushes off the gate.'), speaker="Malik")
        self.assertEqual(result, [d('"Hold that thought."'), n("He pushes off the gate.")])

    def test_speech_tags_stay_with_their_quote(self):
        for text in (
            '"Fine," she says. "Go."',
            '"Fine." she mutters.',
            'She says, "Fine."',
            '"Fine," Maddie snaps, pointing at the tablet.',
        ):
            with self.subTest(text=text):
                self.assertEqual(repair(d(text)), [d(text)])

    def test_a_second_quote_spoken_to_the_speaker_is_dropped(self):
        # dec9f memory layers: Bonnie's reply ended with someone else's line
        # to her, which became "Eric mocked Bonnie".
        text = '"My first touch was perfect." "Oh stop lying, Bonnie; the tablet shows 4.2 seconds slower."'
        self.assertEqual(repair(d(text), speaker="Bonnie"), [d('"My first touch was perfect."')])

    def test_quotes_that_only_mention_the_speaker_stay(self):
        for text in (
            '"Eric, be nice." "I\'m just saying, Bonnie could use a break."',
            '"Bonnie, look." "That was a bounce."',       # the first quote may call herself
            '"Fine." "I told Bonnie already."',
        ):
            with self.subTest(text=text):
                self.assertEqual(repair(d(text), speaker="Bonnie"), [d(text)])

    def test_tag_after_a_full_stop_stays_with_its_quote(self):
        text = '"Fix it on the field." Coach Reyes says.'
        self.assertEqual(repair(d(text), speaker="Coach Elena Reyes"), [d(text)])
        # An action after the quote is still narration.
        self.assertEqual(
            repair(d('"Fine." Maddie laughs.')),
            [d('"Fine."'), n("Maddie laughs.")],
        )

    def test_tag_then_narration_splits(self):
        result = repair(d('"Fine," she says. She turns away.'))
        self.assertEqual(result, [d('"Fine," she says.'), n("She turns away.")])

    def test_narration_inside_quotes(self):
        result = repair(d('"Maddie crosses her arms and smirks at Bonnie." "Durham?"'))
        self.assertEqual(result, [n("Maddie crosses her arms and smirks at Bonnie."), d('"Durham?"')])

    def test_speech_that_names_the_speaker_is_kept(self):
        text = '"Maddie! Over here!"'
        self.assertEqual(repair(d(text)), [d(text)])

    def test_line_tagged_to_another_character_is_dropped(self):
        segments, report = repair_segments(
            [d('"Obviously." "You were slow," Malik calls out. "Anyway."')], "Bonnie", ["Maddie", "Malik", "Eric"]
        )
        self.assertEqual(segments, [d('"Obviously." "Anyway."')])
        self.assertEqual(report["removed"], ['"You were slow," Malik calls out.'])

    def test_line_given_to_the_user_is_dropped(self):
        segments, report = repair_segments([d('"Deal?" "Deal," Eric says.')], "Maddie", OTHERS)
        self.assertEqual(segments, [d('"Deal?"')])
        self.assertTrue(report["removed"])

    def test_a_tag_in_its_own_narration_gives_the_quote_away(self):
        # live, dec10b: Bonnie's reply ended with a line and "*Maddie says,
        # her voice low...*", and the line was read as Bonnie mocking Maddie.
        segments, report = repair_segments(
            [n("Bonnie pivots on the toe of her cleat."), d('"Do not get ahead of yourself, Carter."'),
             d('"I do not care about your ego if you keep feeding me goals like that."'),
             n("Maddie says, her voice low and focused as she resets her stance.")],
            "Bonnie", ["Maddie", "Malik", "Eric"])
        self.assertEqual(segments, [n("Bonnie pivots on the toe of her cleat."),
                                    d('"Do not get ahead of yourself, Carter."')])
        self.assertEqual(len(report["removed"]), 1)
        segments, _ = repair_segments([n("Malik says,"), d('"Not now."'), d('"Fine."')], "Bonnie", ["Malik"])
        self.assertEqual(segments, [d('"Fine."')])
        # Her own tag, or another name that isn't a tag, keeps the line.
        kept = [d('"Fine."'), n("Bonnie says it flatly. Maddie rolls her eyes.")]
        self.assertEqual(repair_segments(kept, "Bonnie", ["Maddie"])[0], kept)
        kept = [d('"Fine."'), n("Maddie stares at her.")]
        self.assertEqual(repair_segments(kept, "Bonnie", ["Maddie"])[0], kept)

    def test_lead_in_tag_for_another_character(self):
        segments = repair(d('"Move." Malik says, "Not now."'))
        self.assertEqual(segments, [d('"Move."')])

    def test_dialogue_without_quotes_is_left_alone(self):
        text = "Maddie shrugs. Fine by me."
        self.assertEqual(repair(d(text)), [d(text)])

    def test_report_counts_narration(self):
        _, report = repair_segments([d('Maddie shrugs. "Fine."')], "Maddie", OTHERS)
        self.assertEqual(report, {"narration": 1, "removed": []})


class TidyTests(unittest.TestCase):
    def test_dangling_tag_after_token_cut(self):
        self.assertEqual(tidy_dialogue([d('"Keep it on the pitch," she')]), [d('"Keep it on the pitch."')])
        self.assertEqual(
            tidy_dialogue([d('"Keep it on the pitch," she adds, loud enough to carry,')]),
            [d('"Keep it on the pitch."')],
        )

    def test_lone_lead_in_is_dropped(self):
        segments = [d('"Go ice it." "Besides,"')]
        self.assertEqual(tidy_dialogue(segments), [d('"Go ice it."')])
        self.assertEqual(tidy_dialogue([d('"Fine," she')]), [d('"Fine."')])

    def test_orphan_tag_segment_is_dropped(self):
        self.assertEqual(tidy_dialogue([n("Maddie shrugs."), d("she")]), [n("Maddie shrugs.")])

    def test_cut_off_narration_tag_at_the_end_is_dropped(self):
        # Live, Dec 7 (dec7e relationships): the token limit cut the tag.
        segments = [n("Maddie doesn't even look at Eric."),
                    d('"Stop treating the data like it owns our reputation." "Besides,"'),
                    n("she adds, finally glancing over her shoulder at Eric with a tight-lipped smirk,")]
        self.assertEqual(tidy_dialogue(segments), [
            n("Maddie doesn't even look at Eric."),
            d('"Stop treating the data like it owns our reputation."')])
        segments = [d('"It\'s worthless."'), n("she says, turning back to Eric with a dismissive shrug,")]
        self.assertEqual(tidy_dialogue(segments), [d('"It\'s worthless."')])

    def test_comma_kept_when_the_next_segment_is_the_tag(self):
        segments = [d('"Exactly,"'), n("she adds, loud enough for the cameras.")]
        self.assertEqual(tidy_dialogue(segments), segments)

    def test_complete_lines_are_unchanged(self):
        segments = [d('"One." "Two."'), d('"Fine," she says.'), d("Plain speech without quotes.")]
        self.assertEqual(tidy_dialogue(segments), segments)

    def test_never_empties_a_reply(self):
        segments = [d("she")]
        self.assertEqual(tidy_dialogue(segments), segments)


class BareTagTests(unittest.TestCase):
    def test_what_counts_as_a_bare_tag(self):
        for sentence in ("Coach Reyes says.", "she adds quietly.", "Sam says to Eric, tapping the tablet.",
                         "Coach Elena Reyes snaps."):
            with self.subTest(sentence=sentence):
                self.assertTrue(is_bare_tag(sentence))
        for sentence in ("Bonnie laughs.", "Coach Reyes says nothing.", "Maddie tells Bonnie to move.",
                         '"Fine," she says.'):
            with self.subTest(sentence=sentence):
                self.assertFalse(is_bare_tag(sentence))

    def test_the_live_case_is_dropped(self):
        voiced = {"voice": "Coach Elena Reyes"}
        segments = [{**n("Malik watches them, smirking."), **voiced}, {**n("Coach Reyes says."), **voiced}]
        self.assertEqual(drop_bare_tags(segments), segments[:1])

    def test_tags_with_their_quote_stay(self):
        segments = [n("Maddie shrugs. She says."), d('"Fine." Coach Reyes says.'), d("Coach Reyes says.")]
        self.assertEqual(drop_bare_tags(segments), [n("Maddie shrugs."), d('"Fine." Coach Reyes says.')])


class UserControlTests(unittest.TestCase):
    def test_reactions_are_found(self):
        for sentence in (
            "Maddie grins as Eric flinches.",
            "She laughs at Eric's flustered face.",
            "Eric's cheeks redden under her stare.",
            "She winks at a flustered Eric.",
            "Bonnie's jab makes Eric visibly stiffen.",
            "Eric looks away first.",
        ):
            with self.subTest(sentence=sentence):
                self.assertEqual(find_user_control([n(sentence)], "Eric"), [sentence])

    def test_ordinary_mentions_pass(self):
        for sentence in (
            "She taps Eric's tablet.",
            "She glances at Eric's hands.",
            "Eric holds the GPS vests, so she grabs one.",
            "She waits for Eric to answer.",
        ):
            with self.subTest(sentence=sentence):
                self.assertEqual(find_user_control([n(sentence)], "Eric"), [])

    def test_dialogue_is_not_checked(self):
        self.assertEqual(find_user_control([d('"Eric blushes at everything."')], "Eric"), [])

    def test_reaction_the_user_already_wrote_may_be_restated(self):
        reply = [n("Maddie catches the vest as Eric laughs.")]
        self.assertEqual(find_user_control(reply, "Eric", "*Eric laughs and tosses Maddie a vest.*"), [])

    def test_pronoun_reactions_that_can_only_mean_the_user(self):
        # ROADMAP error 8.
        women = {"Maddie": "she/her", "Bonnie": "she/her"}
        with_malik = {**women, "Malik": "he/him"}
        cases = [
            ("Maddie smirks. His face reddens.", women, ["His face reddens."]),
            ("Maddie tosses Eric the ball and he flinches.", with_malik,
             ["Maddie tosses Eric the ball and he flinches."]),
            ("Malik grins and he laughs at Bonnie.", with_malik, []),
            ("Eric holds out the tablet. Malik shrugs. He laughs.", with_malik, []),
            ("She taps his tablet.", women, []),
            ("Her cheeks redden.", women, []),
        ]
        for text, others, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(find_user_control([n(text)], "Eric", "", "he/him", others), expected)

    def test_pronoun_reaction_the_user_wrote_is_allowed(self):
        found = find_user_control([n("His face reddens.")], "Eric", "*Eric's face reddens.*", "he/him", {})
        self.assertEqual(found, [])
        found = find_user_control([n("Eric's face reddens.")], "Eric", "*Eric's face reddens.*")
        self.assertEqual(found, [])

    def test_remove_narration(self):
        segments = [n("Maddie grins. Eric flinches."), d('"Too slow."'), n("Eric blushes.")]
        result = remove_narration(segments, ["Eric flinches.", "Eric blushes."])
        self.assertEqual(result, [n("Maddie grins."), d('"Too slow."')])


class EngineCleanupTests(EngineTestCase):
    """Jordan's replies come from `self.jordan_replies`."""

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
        return self.jordan_replies.pop(0) if name == "Jordan" else '*Alex nods.* "Sure."'

    def reply(self):
        return self.conv.history[-1]["segments"]

    def of_kind(self, kind):
        return [event for event in self.events if event["type"] == kind]

    def test_emphasis_inside_a_quote_stays_speech(self):
        parse = self.conv.parse_segments
        self.assertEqual(
            parse('*Bonnie smirks.* "Unlike *some people*, I win."'),
            [n("Bonnie smirks."), d('"Unlike some people, I win."')],
        )
        # A full narration beat between quotes is still narration.
        self.assertEqual(
            parse('"Fine." *She turns away.* "Go."'),
            [d('"Fine."'), n("She turns away."), d('"Go."')],
        )

    def test_unmarked_narration_is_saved_as_narration(self):
        self.jordan_replies = ['Jordan crosses her arms. "Six is too early. Make it seven."']
        self.say("We leave at six.", "Jordan")
        self.assertEqual(self.reply(), [n("Jordan crosses her arms."), d('"Six is too early. Make it seven."')])
        self.assertEqual(self.of_kind("cleanup")[0]["narration"], 1)

    def test_stray_non_latin_characters_are_removed(self):
        """Error 12 (Dec 6, seen once): "a指尖" in English narration."""
        self.jordan_replies = ['*Jordan runs a指尖 along the table edge.* "Six is too early。"']
        self.say("We leave at six.", "Jordan")
        self.assertEqual(self.reply(), [n("Jordan runs a along the table edge."), d('"Six is too early."')])
        self.assertEqual(self.of_kind("cleanup")[0]["foreign"], 1)
        # A reply written in one of those scripts is left alone.
        self.assertEqual(strip_foreign([d("「六時は早すぎる。」")]), ([d("「六時は早すぎる。」")], 0))

    def test_first_person_narration_is_rewritten(self):
        # Jordan's card has no pronouns, so they/them is used after the name.
        self.jordan_replies = ['*I cross my arms and glare at Alex.* "Six is too early."']
        self.say("We leave at six.", "Jordan")
        self.assertEqual(self.reply(), [n("Jordan crosses their arms and glares at Alex."), d('"Six is too early."')])
        self.assertEqual(self.of_kind("cleanup")[0]["first_person"], 1)

    def test_unmarked_first_person_narration_is_rewritten_too(self):
        self.jordan_replies = ['I shrug. "Fine. Seven."']
        self.say("We leave at six.", "Jordan")
        self.assertEqual(self.reply(), [n("Jordan shrugs."), d('"Fine. Seven."')])

    def test_first_person_speech_is_left_alone(self):
        self.jordan_replies = ['*Jordan shrugs.* "I think my alarm can manage six."']
        self.say("We leave at six.", "Jordan")
        self.assertEqual(self.reply(), [n("Jordan shrugs."), d('"I think my alarm can manage six."')])
        self.assertEqual(self.of_kind("cleanup"), [])

    def test_user_reaction_is_regenerated(self):
        self.jordan_replies = ['*Jordan grins as Eric blushes.* "Gotcha."', '*Jordan grins.* "Gotcha."']
        self.say("Very funny.", "Jordan")
        self.assertEqual(self.reply(), [n("Jordan grins."), d('"Gotcha."')])
        self.assertIn("decided how Eric reacts", self.prompts[-1])
        self.assertIn('"Jordan grins as Eric blushes."', self.prompts[-1])
        self.assertEqual([e["action"] for e in self.of_kind("control")], ["retried"])

    def test_user_reaction_is_cut_if_the_retry_repeats_it(self):
        self.jordan_replies = [
            '*Jordan grins as Eric blushes.* "Gotcha."',
            '*Jordan grins as Eric blushes.* "Got you."',
        ]
        self.say("Very funny.", "Jordan")
        self.assertEqual(self.reply(), [d('"Got you."')])
        self.assertEqual([e["action"] for e in self.of_kind("control")], ["retried", "removed"])

    def test_turn_prompt_reminds_about_the_user(self):
        self.jordan_replies = ['*Jordan grins.* "Sure."']
        self.say("Hi.", "Jordan")
        self.assertIn("Don't describe Eric's reactions or feelings.", self.prompts[0])


if __name__ == "__main__":
    unittest.main()
