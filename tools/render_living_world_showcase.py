#!/usr/bin/env python3
"""Render 6 showcase videos demonstrating Living World & Tactical Systems (Specs 0062-0068).

Wraps ``tools/capture_showcase_clip.sh`` to record 1080p60 MP4s with audio, 1280x720
thumbnails, and 4x2 contact sheets (<= 1200 px wide) under
``build/youtube-clips/living-world-showcase/``.

Usage:
    python3 tools/render_living_world_showcase.py --list
    python3 tools/render_living_world_showcase.py --calibration
    python3 tools/render_living_world_showcase.py --only 2,4
    python3 tools/render_living_world_showcase.py
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CAPTURE_SCRIPT = ROOT / "tools" / "capture_showcase_clip.sh"
DEFAULT_OUT_DIR = ROOT / "build" / "youtube-clips" / "living-world-showcase"


@dataclass(frozen=True)
class ShowcaseClip:
    index: int
    slug: str
    title: str
    seconds: int
    extra_args: tuple[str, ...]
    thumb_at: float | None = None


CLIPS: tuple[ShowcaseClip, ...] = (
    ShowcaseClip(
        index=1,
        slug="01-tactical-formations",
        title="12-Ship B-17G Combat Box & Flak Weave (Spec 0067 / ADR-0031)",
        seconds=16,
        extra_args=(
            "--theatre", "europe-1944",
            "--aircraft", "b17g",
            "--bombers",
            "--formation", "combat-box",
            "--formation-size", "12",
            "--formation-type", "b17g",
            "--flak",
            "--weather", "clear-summer",
            "--bandits", "0",
            "--wingmen", "0",
            "--spawn-east", "1400",
            "--spawn-north", "6000",
            "--altitude-agl", "1200",
            "--heading", "0",
            "--sun-elevation", "19",
            "--camera", "chase",
            "--living-world-showcase", "formations",
        ),
    ),
    ShowcaseClip(
        index=2,
        slug="02-railway-train-busting",
        title="Articulated Steam Train Interdiction & Derailment (Specs 0062-0063 / ADRs 0032-0033)",
        seconds=16,
        thumb_at=4.2,
        extra_args=(
            "--theatre", "europe-1944",
            "--aircraft", "mosquito-fb6",
            "--weather", "clear-summer",
            "--bandits", "0",
            "--wingmen", "0",
            "--spawn-east", "-4200",
            "--spawn-north", "2500",
            "--altitude-agl", "220",
            "--heading", "0",
            "--sun-elevation", "21",
            "--camera", "chase",
            "--living-world-showcase", "train-busting",
        ),
    ),
    ShowcaseClip(
        index=3,
        slug="03-ground-convoy-interdiction",
        title="Mixed WW2 Road Convoy Attack & Scatter (Spec 0063 / ADR-0033)",
        seconds=16,
        thumb_at=1.2,
        extra_args=(
            "--theatre", "europe-1944",
            "--aircraft", "p47d-25",
            "--weather", "clear-summer",
            "--bandits", "0",
            "--wingmen", "0",
            "--spawn-east", "-2400",
            "--spawn-north", "2600",
            "--altitude-agl", "210",
            "--heading", "0",
            "--sun-elevation", "22",
            "--camera", "chase",
            "--release-at", "2.0",
            "--living-world-showcase", "convoy-strike",
        ),
    ),
    ShowcaseClip(
        index=4,
        slug="04-maritime-convoy-and-uboat",
        title="Coastal Convoy Strike & Type VIIC U-Boat Crash Dive (Spec 0064 / ADR-0034)",
        seconds=18,
        thumb_at=3.8,
        extra_args=(
            "--theatre", "europe-1944",
            "--aircraft", "mosquito-fb6",
            "--weather", "breezy",
            "--bandits", "0",
            "--wingmen", "0",
            "--spawn-east", "1400",
            "--spawn-north", "26000",
            "--altitude-agl", "195",
            "--heading", "0",
            "--sun-elevation", "20",
            "--camera", "chase",
            "--living-world-showcase", "maritime-uboat",
        ),
    ),
    ShowcaseClip(
        index=5,
        slug="05-integrated-aaa-and-radars",
        title="Dusk Raid on Integrated Radar/Flak/Searchlight Battery (Spec 0065 / ADR-0035)",
        seconds=16,
        extra_args=(
            "--theatre", "europe-1944",
            "--aircraft", "lancaster-b1",
            "--loadout", "cookie+12x500lb",
            "--weather", "clear-summer",
            "--bandits", "0",
            "--wingmen", "0",
            "--spawn-east", "-5670",
            "--spawn-north", "-5600",
            "--altitude-agl", "260",
            "--heading", "0",
            "--sun-elevation", "-1.2",
            "--flak",
            "--searchlights",
            "--camera", "chase",
            "--release-at", "2.0",
            "--living-world-showcase", "aaa-raid",
        ),
    ),
    ShowcaseClip(
        index=6,
        slug="06-strategic-refinery-and-ammo-cascades",
        title="Synthetic Oil Refinery BLEVE & Ammo Depot Cook-Offs (Spec 0066 / ADR-0037)",
        seconds=20,
        extra_args=(
            "--theatre", "europe-1944",
            "--aircraft", "lancaster-b1",
            "--loadout", "cookie+12x500lb",
            "--release-mode", "train",
            "--release-interval", "0.35",
            "--bomb-bay-open",
            "--weather", "clear-summer",
            "--bandits", "0",
            "--wingmen", "0",
            "--spawn-east", "-5080",
            "--spawn-north", "-5900",
            "--altitude-agl", "240",
            "--heading", "0",
            "--sun-elevation", "17",
            "--camera", "chase",
            "--release-at", "1.6",
            "--living-world-showcase", "strategic-refinery",
        ),
    ),
)


def parse_only(raw: str | None) -> set[int] | None:
    if not raw:
        return None
    picked: set[int] = set()
    for part in raw.split(","):
        p = part.strip()
        if not p:
            continue
        if "-" in p:
            lo, hi = p.split("-", 1)
            picked.update(range(int(lo), int(hi) + 1))
        else:
            picked.add(int(p))
    return picked


def probe_mp4(mp4: Path) -> dict:
    proc = subprocess.run(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate",
            "-of", "json", str(mp4),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(proc.stdout)
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    return {
        "width": int(video.get("width", 0)),
        "height": int(video.get("height", 0)),
        "fps": video.get("r_frame_rate", ""),
        "codec": video.get("codec_name", ""),
        "has_audio": audio is not None,
        "duration": float(data.get("format", {}).get("duration", 0.0)),
        "size_mb": int(data.get("format", {}).get("size", 0)) / (1024.0 * 1024.0),
    }


def make_thumbnail(mp4: Path, out_jpg: Path, at_sec: float) -> None:
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{max(0.0, at_sec):.2f}",
            "-i", str(mp4),
            "-frames:v", "1",
            "-update", "1",
            "-vf", "scale=1280:720:flags=lanczos",
            "-q:v", "2",
            str(out_jpg),
        ],
        check=True,
    )


def make_contact_sheet(mp4: Path, out_jpg: Path, duration: float) -> None:
    out_jpg.parent.mkdir(parents=True, exist_ok=True)
    # 4x2 grid of 296x168 tiles => <= 1200 px wide JPEG (<= 1200 px inspection rule).
    step = max(0.5, duration / 8.0)
    vf = (
        f"fps=1/{step:.3f},"
        "scale=296:166,"
        "pad=300:168:(ow-iw)/2:(oh-ih)/2,"
        "tile=4x2:margin=4:padding=4:color=black"
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(mp4),
            "-frames:v", "1",
            "-vf", vf,
            "-q:v", "4",
            str(out_jpg),
        ],
        check=True,
    )


def render_clip(clip: ShowcaseClip, out_dir: Path, resolution: str, fps: int, calibration: bool) -> bool:
    suffix = "-cal" if calibration else ""
    mp4 = out_dir / f"{clip.slug}{suffix}.mp4"
    thumb = out_dir / f"{clip.slug}{suffix}-thumb.jpg"
    sheet = out_dir / "contact-sheets" / f"{clip.slug}{suffix}.jpg"
    secs = min(clip.seconds, 14) if calibration else clip.seconds

    cmd = [
        str(CAPTURE_SCRIPT),
        "--preset", "custom",
        "--resolution", resolution,
        "--fps", str(fps),
        "--seconds", str(secs),
        "--out", str(mp4),
        "--thumbnail", str(thumb),
        "--codec", "auto",
        "--crf", "26" if calibration else "22",
        "--",
        *clip.extra_args,
    ]
    print(f"\n=== [{clip.index}/6] {clip.title} ({resolution}@{fps}, {secs}s) ===", flush=True)
    res = subprocess.run(cmd, cwd=ROOT)
    if res.returncode != 0 or not mp4.is_file():
        print(f"FAIL [{clip.index}] returncode={res.returncode} mp4={mp4}", file=sys.stderr)
        return False

    info = probe_mp4(mp4)
    if clip.thumb_at is not None:
        hero_ts = min(clip.thumb_at, max(0.0, info["duration"] - 0.25))
        make_thumbnail(mp4, thumb, hero_ts)
    make_contact_sheet(mp4, sheet, info["duration"])
    print(
        f"OK [{clip.index}] {mp4.name}: {info['width']}x{info['height']} {info['fps']} "
        f"codec={info['codec']} audio={info['has_audio']} dur={info['duration']:.2f}s "
        f"size={info['size_mb']:.2f} MiB sheet={sheet.name}",
        flush=True,
    )
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="List showcase clips and exit")
    parser.add_argument("--only", default=None, help="Comma/range list of clip numbers, e.g. 1,3-5")
    parser.add_argument("--calibration", action="store_true", help="Render fast 1280x720@30 calibration clips")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    args = parser.parse_args(argv)

    if args.list:
        for c in CLIPS:
            print(f"{c.index}: {c.slug} ({c.seconds}s) — {c.title}")
        return 0

    only = parse_only(args.only)
    selected = [c for c in CLIPS if only is None or c.index in only]
    if not selected:
        print("No clips matched --only.", file=sys.stderr)
        return 2

    args.out_dir.mkdir(parents=True, exist_ok=True)
    resolution = "1280x720" if args.calibration else "1920x1080"
    fps = 30 if args.calibration else 60

    failures = 0
    for clip in selected:
        if not render_clip(clip, args.out_dir, resolution, fps, args.calibration):
            failures += 1

    print(f"\nDONE: {len(selected) - failures}/{len(selected)} clips succeeded in {args.out_dir}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
