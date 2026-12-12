import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

from third_person import pronoun_set, rewrite_beat, second_person, third_person, third_person_verb  # noqa: E402

OTHERS = {"Bonnie": "she/her", "Sam": "he/him", "Eric": "he/him", "Coach": ""}


def maddie(text, present=True):
    return rewrite_beat(text, "Maddie", "she/her", OTHERS, present)


class VerbTests(unittest.TestCase):
    def test_regular_and_spelling_rules(self):
        cases = {
            "kick": "kicks", "watch": "watches", "push": "pushes", "carry": "carries",
            "play": "plays", "go": "goes", "have": "has", "am": "is", "don't": "doesn't",
        }
        for verb, expected in cases.items():
            self.assertEqual(third_person_verb(verb), expected, verb)

    def test_forms_that_stay(self):
        for verb in ("can", "won't", "was", "kicked", "kicks", "pass", "running"):
            expected = "passes" if verb == "pass" else verb
            self.assertEqual(third_person_verb(verb), expected, verb)

    def test_past_tense_story_keeps_verbs(self):
        self.assertEqual(third_person_verb("ran", present=False), "ran")
        self.assertEqual(third_person_verb("kick", present=False), "kick")


class RewriteTests(unittest.TestCase):
    def test_live_example(self):
        self.assertEqual(
            maddie("I kick my foot off Bonnie's thigh with a sharp push."),
            "Maddie kicks her foot off Bonnie's thigh with a sharp push.",
        )

    def test_name_first_then_pronoun(self):
        self.assertEqual(
            maddie("I roll my shoulders. I glare at the turf."),
            "Maddie rolls her shoulders. She glares at the turf.",
        )

    def test_someone_with_the_same_pronoun_brings_the_name_back(self):
        self.assertEqual(
            maddie("I glare at Sam, then pivot my hips so Bonnie has to grip my ankles."),
            "Maddie glares at Sam, then pivots her hips so Bonnie has to grip Maddie's ankles.",
        )

    def test_unknown_pronouns_count_as_confusable(self):
        self.assertEqual(maddie("I nod at Coach and I jog off."), "Maddie nods at Coach and Maddie jogs off.")

    def test_possessive_and_object_before_any_name(self):
        self.assertEqual(maddie("My hands shake."), "Maddie's hands shake.")
        self.assertEqual(maddie("Bonnie shoves me."), "Bonnie shoves Maddie.")

    def test_reflexive_and_second_verb(self):
        self.assertEqual(maddie("I catch myself and grin."), "Maddie catches herself and grins.")

    def test_second_verb_needs_an_object_or_clause_end(self):
        self.assertEqual(maddie("I grab the ball and cleats."), "Maddie grabs the ball and cleats.")
        self.assertEqual(maddie("I nod, and Bonnie laughs and turns."), "Maddie nods, and Bonnie laughs and turns.")

    def test_contractions(self):
        self.assertEqual(
            maddie("I'm done. I've had enough. I'll go. I'd been waiting. I'd rather not."),
            "Maddie is done. She has had enough. She will go. She had been waiting. She would rather not.",
        )

    def test_adverb_before_the_verb(self):
        self.assertEqual(maddie("I slowly push back."), "Maddie slowly pushes back.")

    def test_name_already_written_in_the_beat(self):
        self.assertEqual(maddie("Maddie shrugs and I turn away."), "Maddie shrugs and she turns away.")

    def test_quoted_speech_inside_narration_is_left_alone(self):
        self.assertEqual(
            maddie('Maddie mutters, "I hate my cleats," and I turn away.'),
            'Maddie mutters, "I hate my cleats," and she turns away.',
        )

    def test_third_person_text_is_unchanged(self):
        text = "Maddie laughs and turns away. Bonnie rolls her eyes."
        self.assertEqual(maddie(text), text)

    def test_past_tense_story(self):
        self.assertEqual(maddie("I kicked my cleat. I was tired.", present=False),
                         "Maddie kicked her cleat. She was tired.")

    def test_they_them(self):
        self.assertEqual(
            rewrite_beat("I'm late. I am here and I kick it.", "Alex", "", {}),
            "Alex is late. They are here and they kick it.",
        )
        self.assertEqual(pronoun_set("he/him")["possessive"], "his")


class SegmentTests(unittest.TestCase):
    def test_only_narration_changes_and_beats_are_counted(self):
        segments = [
            {"type": "narration", "text": "I roll my shoulders."},
            {"type": "dialogue", "text": '"I am fine."'},
            {"type": "narration", "text": "Maddie grins."},
        ]
        rewritten, count = third_person(segments, "Maddie", "she/her", OTHERS)
        self.assertEqual(count, 1)
        self.assertEqual([s["text"] for s in rewritten], ["Maddie rolls her shoulders.", '"I am fine."', "Maddie grins."])


class SecondPersonTests(unittest.TestCase):
    """"you" in a third-person story's narration is the user character
    (live, Dec 7, dec7n: "rolls you onto your back" for three turns)."""

    CAST = {"Maddie": "she/her", "Bonnie": "she/her", "Malik": "he/him"}

    def rewrite(self, text, kind="narration"):
        segments, count = second_person([{"type": kind, "text": text}], "Eric", "he/him", self.CAST)
        return segments[0]["text"], count

    def test_object_and_possessive(self):
        self.assertEqual(
            self.rewrite("Maddie watches you, then rolls you onto your back and straddles your waist."),
            ("Maddie watches Eric, then rolls him onto his back and straddles his waist.", 1))

    def test_subject_takes_the_verb(self):
        self.assertEqual(self.rewrite("Her hips snap forward. You are breathing hard and you groan.")[0],
                         "Her hips snap forward. Eric is breathing hard and he groans.")
        self.assertEqual(self.rewrite("You're grinning.")[0], "Eric is grinning.")

    def test_name_again_when_another_he_is_mentioned(self):
        self.assertEqual(self.rewrite("Malik shoves your shoulder.")[0], "Malik shoves Eric's shoulder.")
        self.assertEqual(self.rewrite("She grabs your wrist; Malik laughs at you.")[0],
                         "She grabs Eric's wrist; Malik laughs at Eric.")

    def test_quoted_speech_and_dialogue_are_left_alone(self):
        self.assertEqual(self.rewrite('She leans in. "You think you can keep up?" she asks.'),
                         ('She leans in. "You think you can keep up?" she asks.', 0))
        self.assertEqual(self.rewrite('"Your move."', kind="dialogue"), ('"Your move."', 0))
        self.assertEqual(self.rewrite("You think you can keep up?", kind="dialogue")[1], 0)

    def test_a_speech_tag_around_quoted_words(self):
        # Live (Dec 7, dec7o): the tag stayed in the dialogue segment.
        self.assertEqual(
            self.rewrite('"You\'re lucky I like you," she murmurs, sliding a hand down to rest on your hip.',
                         kind="dialogue")[0],
            '"You\'re lucky I like you," she murmurs, sliding a hand down to rest on Eric\'s hip.')

    def test_a_beat_with_first_person_left_is_not_touched(self):
        text = "I pull you closer."
        self.assertEqual(self.rewrite(text), (text, 0))


if __name__ == "__main__":
    unittest.main()
