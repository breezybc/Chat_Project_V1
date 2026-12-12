"""Offline tests for /info (Dec 11, Eric: the turn, story day, scene effort
and thinking show only when /info is run, not on every turn)."""

import contextlib
import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import main  # noqa: E402
from test_card_reload import PitchRivalsTestCase  # noqa: E402

STATUS = {"type": "batch_status", "turn": 4, "tier": "high", "focus": "talk",
          "source": "auto", "thinking": False, "location": None}


def printed(call):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        call()
    return out.getvalue()


class InfoTests(PitchRivalsTestCase):
    def test_turn_status_is_not_printed_each_turn(self):
        renderer = main.Renderer()
        self.assertEqual(printed(lambda: renderer(dict(STATUS))), "")
        self.assertEqual(renderer.last_status["turn"], 4)

    def test_off_screen_scene_still_says_where(self):
        renderer = main.Renderer()
        text = printed(lambda: renderer(dict(STATUS, location="Pike House / Kitchen")))
        self.assertIn("Off-screen: Pike House / Kitchen", text)
        self.assertNotIn("Turn", text)

    def test_debug_still_shows_the_full_line(self):
        renderer = main.Renderer()
        renderer.debug = True
        self.assertIn("Turn 4 | Scene: HIGH (auto) | thinking off", printed(lambda: renderer(dict(STATUS))))

    def test_info_shows_turn_day_and_settings(self):
        renderer = main.Renderer()
        renderer(dict(STATUS))
        text = printed(lambda: main.print_info(self.conv, renderer))
        self.assertIn(f"Turn {self.conv.current_turn} | story day {self.conv.memory.day + 1}", text)
        self.assertIn("Last scene: Turn 4 | Scene: HIGH (auto) | thinking off", text)
        self.assertIn("Thinking off", text)
        self.assertIn("length ", text)
        self.assertIn("Model ", text)

    def test_opening_a_playthrough_prints_no_settings_line(self):
        renderer = main.Renderer()
        text = printed(lambda: main.open_conversation(self.store, self.thread_id, renderer))
        self.assertNotIn("| turn", text)
        self.assertNotIn("[thinking", text)
        self.assertIn("/info", text)


if __name__ == "__main__":
    import unittest
    unittest.main()
