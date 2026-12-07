"""Runs tools/live/live_long_play.py with the scene manager and router logged.

    python data/live_runs/long_play_scene_log.py [--work DIR]

Prints, for every message that goes through the scene manager, the model's
raw events, the changes Python applied and everyone's state afterwards, and
for every router call the eligible and addressable characters and the
model's reading. Nothing in the project changes; this only wraps methods.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "live"))
sys.path.insert(0, str(ROOT))

from scene_manager import SceneManager  # noqa: E402
from turn_router import TurnRouter  # noqa: E402

_read_events = SceneManager._read_events
_process_message = SceneManager.process_message
_decide = TurnRouter.decide_next_speaker


def _state_line(manager):
    return "; ".join(
        f"{name}={info['location']!r}/{info['participation']}"
        for name, info in manager.state["characters"].items()
    )


def read_events(self, speaker, segments):
    events = _read_events(self, speaker, segments)
    print(f"    [scene events for {speaker}] {events}")
    return events


def process_message(self, speaker, segments, frozen=(), here=None):
    narration = " ".join(s["text"] for s in segments if s.get("type") == "narration")
    if narration and not self.needs_reading(narration):
        print(f"    [scene: no cue words in {speaker}'s narration, no model call]")
    applied = _process_message(self, speaker, segments, frozen=frozen, here=here)
    print(f"    [scene applied after {speaker}] {applied}")
    print(f"    [scene now] {_state_line(self)}")
    return applied


def decide_next_speaker(self, *args, **kwargs):
    result = _decide(self, *args, **kwargs)
    eligible = kwargs.get("eligible_names", args[3] if len(args) > 3 else None)
    addressable = kwargs.get("addressable_names")
    print(f"    [router eligible={eligible} addressable={addressable} think={kwargs.get('think', False)}]")
    print(f"    [router reading] {getattr(self, 'reading', None)}")
    return result


SceneManager._read_events = read_events
SceneManager.process_message = process_message
TurnRouter.decide_next_speaker = decide_next_speaker

import live_long_play  # noqa: E402

if __name__ == "__main__":
    live_long_play.main()
