"""Count and time every llm_client._chat call during live_long_play.py.

Run from the project root:  .venv\\Scripts\\python.exe data\\live_runs\\count_calls.py
Does not modify project code; patches llm_client._chat in memory only.
"""
import os
import runpy
import sys
import time
from collections import defaultdict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
LIVE = os.path.join(ROOT, "tools", "live")
sys.path.insert(0, LIVE)
sys.path.insert(0, ROOT)

import llm_client  # noqa: E402

TURNS = 38
calls = defaultdict(int)
seconds = defaultdict(float)
_original_chat = llm_client._chat


def counted_chat(*args, **kwargs):
    label = kwargs.get("label", "?")
    start = time.perf_counter()
    try:
        return _original_chat(*args, **kwargs)
    finally:
        calls[label] += 1
        seconds[label] += time.perf_counter() - start


llm_client._chat = counted_chat


def report(wall):
    print("\n=== Model calls (count_calls.py) ===")
    print(f"{'label':<14}{'calls':>7}{'total s':>10}{'mean s':>9}")
    order = ["router", "scene", "character", "agency", "relationships", "outcomes", "memory", "card"]
    labels = order + sorted(k for k in calls if k not in order)
    total_calls = 0
    total_secs = 0.0
    for label in labels:
        n = calls.get(label, 0)
        s = seconds.get(label, 0.0)
        total_calls += n
        total_secs += s
        mean = s / n if n else 0.0
        print(f"{label:<14}{n:>7}{s:>10.1f}{mean:>9.1f}")
    print(f"{'all':<14}{total_calls:>7}{total_secs:>10.1f}")
    print(f"Wall time: {wall:.1f} s ({wall / 60:.1f} min)")
    print(f"Seconds per turn ({TURNS} turns): {wall / TURNS:.1f}")


start = time.perf_counter()
sys.argv = [os.path.join(LIVE, "live_long_play.py")]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
finally:
    sys.stdout.flush()
    report(time.perf_counter() - start)
