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
    "laon-cathedral": (172, 135, 214),
    "utrecht-dom": (70, 65, 69),
}
LONG = {"tour-eiffel", "cologne-cathedral", "mont-saint-michel-abbey"}
# Close poses: (bearing, camera MSL) per side, then target MSL.
BATCH5_CLOSE = {
    "laon-cathedral": ((105, 273), (224, 273), 212),
    "metz-cathedral": ((14, 287), (228, 287), 223),
    "bayeux-cathedral": ((127, 142), (315, 142), 84),
    "utrecht-dom": ((105, 156), (336, 156), 63),
    "ghent-belfort": ((175, 143), (4, 143), 56),
    "mechelen-st-rumbold": ((103, 147), (284, 147), 54),
    "chenonceau": ((56, 104), (237, 144), 64),
    "rochester-castle": ((183, 119), (15, 119), 32),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("before", "after"))
    parser.add_argument("scratch", type=Path)
    parser.add_argument("--landmarks", nargs="+", choices=sorted(VIEWS.keys() | BATCH5_CLOSE.keys()))
    parser.add_argument("--close-side", choices=("front", "reverse"),
                        help="use a batch-five close pose at 300 m")
    parser.add_argument("--ranges", nargs="+", type=float)
    parser.add_argument("--delay", default=4, type=int)
    args = parser.parse_args()
    if args.close_side and args.ranges:
        parser.error("--close-side fixes the range at 300 m; omit --ranges")
    scratch = args.scratch.resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    models = {}
    for catalogue in sorted((ROOT / "game/assets/terrain").glob("*/structures/landmarks.json")):
        for item in json.loads(catalogue.read_text())["landmarks"]:
            if "model" in item:
                models[item["model"]["id"]] = item["centre"]
    env = dict(os.environ, XDG_DATA_HOME=str(scratch / "data"),
               XDG_CONFIG_HOME=str(scratch / "config"))
    views = BATCH5_CLOSE if args.close_side else VIEWS
    names = args.landmarks or (list(BATCH5_CLOSE) if args.close_side else [
        name for name in VIEWS if name not in BATCH5_CLOSE and name != "dover-castle"])
    if unsupported := set(names) - views.keys():
        parser.error(f"no pose for {', '.join(sorted(unsupported))} in this view set")
    if missing := set(names) - models.keys():
        parser.error(f"no authored placement in local catalogues for {', '.join(sorted(missing))}")
    for name in names:
        target_e, target_n = models[name]
        if args.close_side:
            front, reverse, target_h = BATCH5_CLOSE[name]
            bearing, camera_h = front if args.close_side == "front" else reverse
        else:
            bearing, camera_h, target_h = VIEWS[name]
        angle = math.radians(bearing)
        ranges = args.ranges or ([.3] if args.close_side else
                                 [5, 10, 20, 30] if name in LONG else [5, 10, 20])
        for km in ranges:
            east = target_e - km * 1000 * math.sin(angle)
            north = target_n - km * 1000 * math.cos(angle)
            suffix = args.close_side or f"{km:g}km"
            stem = scratch / f"vis-{name}-{suffix}-{args.phase}"
            png = Path(f"{stem}.png")
            print(stem.name, flush=True)
            with Path(f"{stem}.log").open("w") as log:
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
                            f"{stem}.jpg"], check=True)
            png.unlink()


if __name__ == "__main__":
    main()
