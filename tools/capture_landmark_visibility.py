#!/usr/bin/env python3
"""Capture matched in-game landmark views; run each Godot launch under the GPU lock."""

import argparse
import json
import math
import os
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[1]
# Approach bearing (toward the landmark), camera MSL, target MSL.
VIEWS = {
    "tour-eiffel": (40, 390, 160),
    "notre-dame-de-paris": (105, 350, 73),
    "st-pauls-cathedral": (80, 330, 64),
    "elizabeth-tower": (310, 330, 64),
    "cologne-cathedral": (90, 370, 140),
    "mont-saint-michel-abbey": (20, 350, 100),
    "amiens-cathedral": (55, 370, 95),
    "antwerp-cathedral": (90, 350, 65),
    "chambord": (150, 400, 105),
    "strasbourg-cathedral": (75, 470, 240),
    "dover-castle": (110, 290, 109),
}
LONG = {"tour-eiffel", "cologne-cathedral", "mont-saint-michel-abbey"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("before", "after"))
    parser.add_argument("scratch", type=Path)
    parser.add_argument("--landmarks", nargs="+", choices=VIEWS,
                        default=[name for name in VIEWS if name != "dover-castle"])
    parser.add_argument("--ranges", nargs="+", type=float)
    parser.add_argument("--delay", default=4, type=int)
    args = parser.parse_args()
    scratch = args.scratch.resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    models = {}
    for catalogue in sorted((ROOT / "game/assets/terrain").glob("*/structures/landmarks.json")):
        for item in json.loads(catalogue.read_text())["landmarks"]:
            if "model" in item:
                models[item["model"]["id"]] = item["centre"]
    env = dict(os.environ, XDG_DATA_HOME=str(scratch / "data"),
               XDG_CONFIG_HOME=str(scratch / "config"))
    for name in args.landmarks:
        target_e, target_n = models[name]
        bearing, camera_h, target_h = VIEWS[name]
        angle = math.radians(bearing)
        ranges = args.ranges or ([5, 10, 20, 30] if name in LONG else [5, 10, 20])
        for km in ranges:
            east = target_e - km * 1000 * math.sin(angle)
            north = target_n - km * 1000 * math.cos(angle)
            stem = scratch / f"vis-{name}-{km:g}km-{args.phase}"
            png = stem.with_suffix(".png")
            print(stem.name, flush=True)
            with stem.with_suffix(".log").open("w") as log:
                subprocess.run(["pgrep", "-fa", "godot.*europe-1944"],
                               stdout=subprocess.DEVNULL, check=False)
                subprocess.run([
                    "flock", "--no-fork", "/tmp/iron-skies-gpu.lock", "godot", "--path", "game",
                    "--resolution", "1280x720", "--disable-vsync", "scenes/Main.tscn",
                    "--", "--no-fullscreen", "--theatre", "europe-1944", "--weather", "calm",
                    "--air-start", "--no-hud", "--telemetry", "--perf-trace",
                    "--spawn-east", f"{east:.3f}", "--spawn-north", f"{north:.3f}",
                    "--heading", str(bearing), "--altitude", str(camera_h),
                    "--screenshot-target", f"{target_e},{target_n},{target_h}",
                    "--screenshot", str(png), "--screenshot-delay", str(args.delay),
                ], cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, check=True,
                    timeout=180)
            subprocess.run(["magick", str(png), "-quality", "82",
                            str(stem.with_suffix(".jpg"))], check=True)
            png.unlink()


if __name__ == "__main__":
    main()
