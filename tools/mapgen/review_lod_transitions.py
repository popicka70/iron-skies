#!/usr/bin/env python3
"""Capture matched terrain LOD views, with one lock per windowed Godot run."""

import argparse
import os
from pathlib import Path
import re
import statistics
import struct
import subprocess


SITES = {
    "london": (7810, 254922),
    "paris": (201013, -29902),
    "bocage": (-19300, -10600),
}
BANKS = {
    "thames": (-850, 251280, 90, "-322,251280,2"),
    "seine": (191535, -33578, 90, "192136,-33578,28"),
}
FPS = re.compile(r"(?:Project|Editor) FPS:.*?\(([0-9.]+) mspf\)")
RESOLUTION = (1280, 720)


def screenshot_size(screenshot):
    with screenshot.open("rb") as stream:
        header = stream.read(24)
    if len(header) != 24 or header[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR":
        raise ValueError(f"{screenshot}: invalid PNG header")
    return struct.unpack(">II", header[16:])


def capture(project, out, env, name, east, north, alt, heading, camera, extra,
            perf=False, uncapped=False):
    screenshot = out / f"{name}.png"
    log = out / f"{name}.log"
    if (screenshot.is_file() and log.is_file() and valid_log(log)
            and screenshot_size(screenshot) == RESOLUTION):
        return log
    print(name, flush=True)
    resolution = "%dx%d" % RESOLUTION
    window_options = ["--disable-vsync"] if perf or uncapped else []
    if perf:
        window_options.append("--print-fps")
    with log.open("w") as stream:
        result = subprocess.run(["flock", "-E", "75", "-w", "180", "/tmp/iron-skies-gpu.lock",
                        "timeout", "110s", "godot", "--path", str(project),
                        "--resolution", resolution, *window_options, "scenes/Main.tscn",
                        "--", "--theatre", "europe-1944", "--air-start", "--autopilot",
                        "--spawn-east", str(east), "--spawn-north", str(north),
                        "--altitude", str(alt), "--heading", str(heading),
                        "--camera", camera, "--bandits", "0", "--no-hud",
                        "--screenshot", str(screenshot), "--screenshot-delay", "10",
                        *extra], check=False, env=env, stdout=stream, stderr=subprocess.STDOUT)
    if result.returncode == 75:
        subprocess.run(["fuser", "-v", "/tmp/iron-skies-gpu.lock"], check=False)
        raise SystemExit(f"{name}: GPU lock unavailable after 180 s; no window started")
    if result.returncode or not screenshot.is_file() or not screenshot.stat().st_size or not valid_log(log):
        raise SystemExit(f"{name}: no valid capture (exit {result.returncode}); see {log}")
    if (size := screenshot_size(screenshot)) != RESOLUTION:
        raise SystemExit(f"{name}: window capture was {size[0]}x{size[1]}, expected {resolution}; see {log}")
    return log


def valid_log(log):
    text = log.read_text()
    return "Screenshot written" in text and "SHADER ERROR" not in text


def frame_time(log):
    before_capture, _, _ = log.read_text().partition("Screenshot written")
    rows = [float(ms) for ms in FPS.findall(before_capture)]
    if len(rows) < 6:
        raise RuntimeError(f"Too few uncapped timing samples: {log}")
    return statistics.median(rows[-5:])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--data-home", required=True, type=Path)
    parser.add_argument("--mode", choices=("matrix", "banks", "perf"), default="matrix")
    parser.add_argument("--site", choices=SITES, action="append")
    parser.add_argument("--altitude", type=int, choices=(1000, 2743, 4000), action="append")
    parser.add_argument("--heading", type=int, choices=(0, 90, 180, 270), action="append")
    parser.add_argument("--camera", choices=("chase", "cockpit"), action="append")
    parser.add_argument("--uncapped", action="store_true", help="Disable VSync for visual captures.")
    args = parser.parse_args()
    project = args.project.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    args.data_home.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, XDG_DATA_HOME=str(args.data_home.resolve()))
    subprocess.run(["pgrep", "-fa", r"^([^ ]*/)?godot .*europe-1944"], check=False)
    if args.mode == "banks":
        for name, (east, north, heading, target) in BANKS.items():
            for alt in (300, 1000):
                capture(project, out, env, f"{name}-{alt}", east, north, alt, heading,
                        "chase", ["--screenshot-target", target], uncapped=args.uncapped)
        return
    altitudes = args.altitude or ((2743, 1000, 4000) if args.mode == "matrix" else (2743,))
    headings = args.heading or ((270, 90, 0, 180) if args.mode == "matrix" else (270,))
    for alt in altitudes:
        for site in args.site or SITES:
            east, north = SITES[site]
            for camera in args.camera or ("chase", "cockpit"):
                for heading in headings:
                    name = f"{site}-{alt}-{camera}-{heading:03}"
                    perf = args.mode == "perf"
                    log = capture(project, out, env, name, east, north, alt, heading,
                                  camera, [], perf=perf, uncapped=args.uncapped)
                    if perf:
                        print(f"{name}: {frame_time(log):.3f} ms", flush=True)


if __name__ == "__main__":
    main()
