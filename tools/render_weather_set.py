#!/usr/bin/env python3
"""Weather showcase clips (specs 0082 to 0087): one short video per weather, and a reel of all of them.

Every clip is recorded by ``tools/capture_showcase_clip.sh`` with the sound of the game. Place, season, hour
and seed are fixed, so a clip can be repeated after a change of the picture.

    python3 tools/render_weather_set.py --list
    python3 tools/render_weather_set.py --preview --only lightning       # 960x540 and a contact sheet
    python3 tools/render_weather_set.py --resolution 3840x2160 --reel
"""
from __future__ import annotations

import argparse
import datetime
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CAPTURE = ROOT / "tools" / "capture_showcase_clip.sh"
FONT = ROOT / "game" / "assets" / "fonts" / "BlackOpsOne-Regular.ttf"
OVERRIDE = ROOT / "game" / "override.cfg"
FADE_SEC = 0.8
VIDEO = ["-c:v", "libsvtav1", "-preset", "6", "-crf", "22", "-pix_fmt", "yuv420p"]
AUDIO = ["-c:a", "aac", "-b:a", "256k", "-movflags", "+faststart"]


@dataclass(frozen=True)
class Clip:
    slug: str
    caption: str
    situation: str
    seed: int
    date: str          # month-day in 1944
    hour: float        # UTC
    lat: float
    lon: float
    agl: float
    heading: float
    aircraft: str
    camera: str        # flags of the camera
    seconds: int = 14
    extra: str = ""
    speed: int = 1     # recorded this many times longer and then played faster
    on_ground: bool = False


CLIPS = [
    Clip("rainbow", "Rainbow in a passing shower", "showers", 5, "04-15", 12.0, 51.2, 0.25, 280, 0,
         "spitfire-mk9", "--camera chase --chase-yaw 0 --chase-pitch 6 --chase-distance 14 --chase-sway 10,2,14"),
    Clip("canopy-rain", "Rain on the canopy, waiting for take-off", "steady-rain", 5, "10-15", 12.0,
         49.17, -0.41, 0, 0, "spitfire-mk9", "--camera cockpit --cockpit-fov 62 --cockpit-look-keyframes "
         "0:0:0,4:0:0,6.5:-42:4,9:-42:4,12:25:4,14:0:2", 14, on_ground=True),
    Clip("time-lapse", "Sixteen minutes of growing cumulus", "fair-cumulus", 5, "06-15", 13.0,
         51.2, 0.4, 900, 180, "p51d-25", "--screenshot-offset-cam 0,0,420,62 --screenshot-offset-target 3000,14000,2900",
         16, "--weather-show-rate 15", 4),
    Clip("cloud-canyon", "Between building cumulus", "building-cumulus", 5, "06-15", 15.5, 51.2, 0.4, 1900, 0,
         "p51d-25", "--camera chase --chase-yaw 15 --chase-pitch 5 --chase-distance 14 --chase-sway 16,3,14"),
    Clip("cloud-break", "Out of the cloud", "building-cumulus", 5, "06-15", 15.5, 51.208, 0.4,
         1900, 0, "tempest-v", "--camera cockpit --cockpit-fov 74 --cockpit-look-keyframes "
         "0:0:0,8:0:0,10.5:34:3,13:34:3,16:0:0", 18),
    Clip("glory", "Glory around the shadow of the aircraft", "broken-stratocumulus", 5, "10-15", 12.0, 51.2, 0.4,
         2050, 0, "mosquito-fb6", "--camera chase --chase-yaw 0 --chase-pitch 17 --chase-distance 22 "
         "--chase-sway 7,2,14"),
    Clip("cloud-streets", "Cloud streets and their shadows", "cloud-streets", 5, "05-15", 10.0, 51.2, 0.4, 1500, 340,
         "b24j", "--camera chase --chase-yaw 0 --chase-pitch 6 --chase-distance 34 --chase-sway 14,3,14"),
    Clip("cirrus", "Cirrus and altocumulus in the evening", "cirrus-ahead", 5, "05-15", 18.2, 51.2, 0.4, 3000, 290,
         "bf109-k4", "--camera chase --chase-yaw 15 --chase-pitch -8 --chase-distance 14 --chase-sway 10,3,14"),
    Clip("halo", "Halo before a warm front", "halo-veil", 5, "05-15", 8.0, 51.2, 0.4, 1500, 103,
         "b17g", "--camera chase --chase-yaw 0 --chase-pitch -22 --chase-distance 40 --chase-sway 6,2,14"),
    Clip("anvils", "Evening light on a storm and its anvil", "evening-anvils", 10, "07-15", 19.4, 51.46, -0.6, 1500, 55,
         "p38j", "--camera chase --chase-yaw 0 --chase-pitch 0 --chase-distance 19 --chase-sway 12,2,16", 16),
    Clip("lightning", "Lightning at night", "scattered-thunderstorms", 259, "07-15", 22.3, 51.275, 0.0, 700, 206,
         "p47d-25", "--camera chase --chase-yaw 0 --chase-pitch -4 --chase-distance 20 --chase-sway 5,1,17", 17),
    Clip("hail", "Hail in the core of a storm", "severe-storms", 5, "07-15", 15.0, 51.417, 0.40, 130, 0,
         "typhoon-1b", "--camera chase --chase-yaw 25 --chase-pitch 11 --chase-distance 11 --chase-sway 9,3,14", 13),
    Clip("valley-fog", "Morning fog on the valley floor", "valley-fog", 5, "10-15", 8.5, 47.27, 11.30, 1100, 255,
         "bf109-g6", "--camera chase --chase-yaw 0 --chase-pitch 10 --chase-distance 15 --chase-sway 14,3,14"),
    Clip("sea-fog", "Sea fog at the cliffs of Dover", "sea-fog", 5, "05-15", 6.0, 51.12, 1.33, 260, 60,
         "spitfire-mk14", "--camera chase --chase-yaw 20 --chase-pitch 8 --chase-distance 14 --chase-sway 12,3,14"),
    Clip("lee-waves", "Lee wave clouds over the Alps", "foehn-waves", 5, "03-15", 7.5, 47.0, 11.4, 2200, 0,
         "me262-a1a", "--camera chase --chase-yaw 20 --chase-pitch 6 --chase-distance 15 --chase-sway 14,3,14"),
    Clip("snow-shower", "Snow shower over white woods", "snow-showers", 2, "01-15", 13.0, 50.2, 5.8, 220, 30,
         "fw190-d9", "--camera chase --chase-yaw 20 --chase-pitch 6 --chase-distance 13 --chase-sway 12,2,14", 13),
    Clip("sun-pillar", "Sun pillar in ice haze over the Vistula", "clear-frost", 119, "01-15", 7.0, 52.2, 21.0,
         1500, 118, "bf109-g6", "--camera chase --chase-yaw -10 --chase-pitch -5 --chase-distance 17 "
         "--chase-sway 5,1,14"),
]


def flags(clip: Clip) -> list[str]:
    month, day = (int(x) for x in clip.date.split("-"))
    day_of_year = datetime.date(1943, month, day).timetuple().tm_yday
    weather = f"situation:{clip.situation}:seed={clip.seed}:month={month}"
    place = [] if clip.on_ground else [  # on the ground the airfield of the theatre gives the place
        "--spawn-lat", f"{clip.lat:g}", "--spawn-lon", f"{clip.lon:g}", "--altitude-agl", f"{clip.agl:g}",
        "--heading", f"{clip.heading:g}"]
    return [
        "--quality", "ultra", "--theatre", "europe-1944", "--bandits", "0", "--wingmen", "0",
        "--aircraft", clip.aircraft, "--weather", weather,
        "--mission-date", f"1944-{clip.date}", "--month-day", str(day_of_year), "--time-of-day", f"{clip.hour:g}",
        *place, *clip.camera.split(), *clip.extra.split(),
    ]


def run(command: list[str], log: Path | None = None, **env: str) -> None:
    if log is None:
        subprocess.run(command, check=True, cwd=ROOT)
        return
    with log.open("w") as out:
        subprocess.run(command, check=True, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT,
                       env=os.environ | env)


def record(clip: Clip, out: Path, resolution: str, fps: int) -> Path:
    target = out / f"{clip.slug}.mp4"
    run([str(CAPTURE), "--preset", "custom", "--resolution", resolution, "--fps", str(fps),
         "--seconds", str(clip.seconds * clip.speed), "--out", str(target), "--", *flags(clip)], out / f"{clip.slug}.log",
        SHOWCASE_GROUND="1" if clip.on_ground else "0")
    if clip.speed > 1:
        slow = target.rename(target.with_suffix(".slow.mp4"))
        run(["ffmpeg", "-y", "-v", "error", "-i", str(slow), "-t", str(clip.seconds),
             "-vf", f"setpts=PTS/{clip.speed},fps={fps}", *VIDEO, *AUDIO, str(target)])
        slow.unlink()
    run(["ffmpeg", "-y", "-v", "error", "-i", str(target), "-vf", f"fps=6/{clip.seconds},scale=400:-1,tile=3x2",
         "-frames:v", "1", "-update", "1", str(out / f"{clip.slug}.sheet.jpg")])
    return target


def reel(clips: list[Clip], out: Path) -> Path:
    """
    All clips one after the other, with cross fades of picture and sound and a caption. The picture is made
    in pieces of one clip and the fade into the next: all 4K clips in one filter graph need over 40 GB.
    """
    files = [str(out / f"{clip.slug}.mp4") for clip in clips]
    height = int(subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=height", "-of", "csv=p=0",
         files[0]], text=True))
    shadow = max(1, height // 540)  # drawtext takes no expression here
    parts: list[Path] = []
    for i, clip in enumerate(clips):
        text = clip.caption.replace(":", r"\:").replace("'", "’")
        shown = "if(lt(t,0.9),0,if(lt(t,1.7),(t-0.9)/0.8,if(lt(t,5.0),1,if(lt(t,5.8),(5.8-t)/0.8,0))))"
        graph = (
            f"[0:v]settb=AVTB,drawtext=fontfile={FONT}:text='{text}':fontsize=h/26:fontcolor=white:"
            f"shadowcolor=black@0.55:shadowx={shadow}:shadowy={shadow}:x=h/18:y=h-h/8:alpha='{shown}'[a]")
        inputs, video = ["-i", files[i]], "a"
        if i + 1 < len(clips):
            inputs += ["-t", str(FADE_SEC), "-i", files[i + 1]]
            graph += (f";[1:v]settb=AVTB[b];"
                      f"[a][b]xfade=transition=fade:duration={FADE_SEC}:offset={clip.seconds - FADE_SEC:.2f}[x]")
            video = "x"
        # The start of this clip is already in the piece before.
        graph += f";[{video}]trim=start={FADE_SEC if i else 0},setpts=PTS-STARTPTS[v]"
        parts.append(out / f"reel-part-{i:02}.mp4")
        run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", graph, "-map", "[v]",
             *VIDEO, str(parts[-1])])

    listing = out / "reel-parts.txt"
    listing.write_text("".join(f"file '{part}'\n" for part in parts))
    sound, audio = [], "0:a"
    for i in range(1, len(clips)):
        sound.append(f"[{audio}][{i}:a]acrossfade=d={FADE_SEC}[y{i}]")
        audio = f"y{i}"
    target = out / "weather-reel.mp4"
    run(["ffmpeg", "-y", "-v", "error", *(x for file in files for x in ("-vn", "-i", file)),
         "-f", "concat", "-safe", "0", "-i", str(listing), "-filter_complex", ";".join(sound),
         "-map", f"{len(files)}:v", "-map", f"[{audio}]", "-c:v", "copy", *AUDIO, str(target)])
    for part in [*parts, listing]:
        part.unlink()
    return target


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--only", help="slugs, separated by commas")
    parser.add_argument("--preview", action="store_true", help="960x540 at 30 frames a second")
    parser.add_argument("--resolution", default="3840x2160")
    parser.add_argument("--fps", type=int, default=60)
    parser.add_argument("--reel", action="store_true", help="join the clips in the end")
    parser.add_argument("--reel-only", action="store_true", help="join clips that exist already")
    parser.add_argument("--out", type=Path, default=ROOT / "build" / "youtube-clips" / "weather")
    args = parser.parse_args()
    wanted = set(args.only.split(",")) if args.only else None
    clips = [c for c in CLIPS if wanted is None or c.slug in wanted]
    if args.list or not clips:
        for clip in clips:
            print(f"{clip.slug:22} {clip.seconds:3} s  {clip.caption}")
        return 0 if clips else 1
    out = (args.out / "preview" if args.preview else args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    resolution, fps = ("960x540", 30) if args.preview else (args.resolution, args.fps)
    if not args.reel_only:
        if OVERRIDE.exists():
            sys.exit(f"{OVERRIDE} exists; move it away first")
        # The movie writer compresses frames to 75 % by default, which leaves steps in skies and fog.
        OVERRIDE.write_text("[editor]\n\nmovie_writer/video_quality=0.97\n")
        try:
            for clip in clips:
                print(record(clip, out, resolution, fps), flush=True)
        finally:
            OVERRIDE.unlink()
    if args.reel or args.reel_only:
        print(reel(clips, out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
