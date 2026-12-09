"""Moved to tools/live/live_scene_battery.py (the copy kept up to date).
This file only runs that one; it's safe to delete.

Run from the project root:  python tools/live/live_scene_battery.py [runs]
"""
import runpy
import sys
from pathlib import Path

live = Path(__file__).resolve().parents[1] / "tools" / "live"
sys.path.insert(0, str(live))
runpy.run_path(str(live / "live_scene_battery.py"), run_name="__main__")
