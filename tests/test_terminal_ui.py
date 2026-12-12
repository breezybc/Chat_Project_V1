"""Offline tests for terminal_ui.py (Dec 11, Eric's QOL ask): grouped /help,
"did you mean", Tab completion choices, colours, and the per-turn lines
that moved to /debug."""

import contextlib
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))

import main  # noqa: E402
import terminal_ui as ui  # noqa: E402


def printed(call):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        call()
    return out.getvalue()


class HelpTests(unittest.TestCase):
    def test_plain_help_is_short_and_lists_topics(self):
        text = ui.grouped_help(main.HELP, main.HELP_TOPICS)
        self.assertLess(len(text.splitlines()), len(main.HELP.splitlines()) // 2)
        self.assertIn("/continue", text)
        self.assertIn("/help characters", text)
        self.assertNotIn("/bake", text)

    def test_topic_shows_its_commands(self):
        text = ui.grouped_help(main.HELP, main.HELP_TOPICS, "characters")
        for command in ("/card edit", "/card update", "/add", "/evolve", "/bake <name> [playthrough]"):
            self.assertIn(command, text)
        self.assertNotIn("/stories", text)

    def test_one_command_and_all(self):
        self.assertIn("/card update", ui.grouped_help(main.HELP, main.HELP_TOPICS, "/card"))
        self.assertEqual(ui.grouped_help(main.HELP, main.HELP_TOPICS, "all"), main.HELP)
        self.assertIn("Did you mean /scene", ui.grouped_help(main.HELP, main.HELP_TOPICS, "/scnee"))

    def test_every_command_in_a_topic(self):
        grouped = {c for commands in main.HELP_TOPICS.values() for c in commands}
        missing = set(main.KNOWN_COMMANDS) - grouped - {"/reset", "/auto", "/brief", "/long"}
        self.assertEqual(missing, set())


class SuggestTests(unittest.TestCase):
    def test_typos_and_prefixes(self):
        self.assertEqual(ui.suggest("/scnee", main.KNOWN_COMMANDS), "/scene")
        self.assertEqual(ui.suggest("/rel", main.KNOWN_COMMANDS), "/relationships or /reload")
        self.assertEqual(ui.suggest("/mem", main.KNOWN_COMMANDS), "/memories")
        self.assertIsNone(ui.suggest("/xyzzy", main.KNOWN_COMMANDS))


class CompletionTests(unittest.TestCase):
    def setUp(self):
        self.complete = ui.Completer(main.KNOWN_COMMANDS, main.COMMAND_WORDS,
                                     lambda: ["Bonnie", "Maddie", "Malik", "Eric"])

    def test_commands(self):
        self.assertEqual(self.complete.candidates("/ca", "/ca"), ["/card "])

    def test_command_words_then_names(self):
        self.assertEqual(self.complete.candidates("/card e", "e"), ["edit", "Eric"])
        self.assertEqual(self.complete.candidates("/card edit Ma", "Ma"), ["Maddie", "Malik"])
        self.assertEqual(self.complete.candidates("/think o", "o"), ["on", "off"])

    def test_names_in_plain_text(self):
        self.assertEqual(self.complete.candidates("hey bo", "bo"), ["Bonnie"])


class ColourTests(unittest.TestCase):
    def tearDown(self):
        ui.set_colour(False)

    def test_off_means_plain_text(self):
        ui.set_colour(False)
        self.assertEqual(ui.speaker("Maddie"), "Maddie:")
        self.assertEqual(ui.narration("waves"), "*waves*")

    def test_on_colours_speakers_stably(self):
        ui.set_colour(True)
        self.assertIn("\033[", ui.speaker("Maddie"))
        self.assertEqual(ui.name_colour("Maddie"), ui.name_colour("Maddie"))
        self.assertEqual(ui.name_colour("Narrator"), ui.NARRATOR_COLOUR)
        self.assertEqual(ui.name_colour("Eric", "Eric"), ui.USER_COLOUR)


class QuietTurnTests(unittest.TestCase):
    def test_end_and_limit_lines_only_in_debug(self):
        renderer = main.Renderer()
        end = {"type": "end", "reason": "nobody has more to say"}
        limit = {"type": "limit", "count": 3, "tier": "low"}
        self.assertEqual(printed(lambda: (renderer(dict(end)), renderer(dict(limit)))), "")
        renderer.debug = True
        text = printed(lambda: (renderer(dict(end)), renderer(dict(limit))))
        self.assertIn("naturally concluded", text)
        self.assertIn("Response limit reached", text)


if __name__ == "__main__":
    unittest.main()
