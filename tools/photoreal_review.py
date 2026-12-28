#!/usr/bin/env python3
"""Compare the game with real photographs (spec 0074).

    photoreal_review.py list  [--set L|W] [--only ID]      ids of the views
    photoreal_review.py args  ID                           game options of one view, one per line
    photoreal_review.py diff  A.png B.png                  mean luma difference, fails above 0.1 of 255
    photoreal_review.py stats DIR [--json FILE]            numbers per view and region
    photoreal_review.py fetch                              reference photographs into reference-photos/
    photoreal_review.py sheet OUT.jpg --new DIR [--old DIR] [--set L|W] [--public]
    photoreal_review.py vote  --old DIR --new DIR --out DIR [--set L|W]

``tools/photoreal_review.sh capture`` makes the DIRs: one ``<view>.png`` and ``<view>.log`` per view.
Statistics warn about regressions. Only the blind vote approves a step (ADR-0040).
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import random
import re
import subprocess
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

TOOLS_DIR = Path(__file__).resolve().parent
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from reference_paths import reference_dir  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
VIEWS = ROOT / "data/photoreal/views.json"
REFERENCES = ROOT / "data/photoreal/references.json"
PHOTOS = reference_dir(ROOT) / "photoreal"
USER_AGENT = "IronSkies-reference-fetch/1.0 (open-source flight sim; contact via repo)"

MAX_REPEAT_LUMA_DIFF = 0.1
CRUSHED = 4.0
CLIPPED = 251.0
DISTANCE_BANDS = 4
WIN_SHARE = 9 / 12
SHEET_MAX_BYTES = 400 * 1024
PUBLIC_LICENCES = ("cc0", "public domain", "cc by 2.0", "cc by 2.5", "cc by 3.0", "cc by 4.0")


def load_views(set_name: str | None = None, only: str | None = None) -> list[dict]:
    views = json.loads(VIEWS.read_text(encoding="utf-8"))["views"]
    chosen = [v for v in views if set_name in (None, v["set"]) and only in (None, v["id"])]
    if not chosen:
        raise SystemExit(f"photoreal_review: no view for set={set_name} only={only}")
    return chosen


def load_references() -> list[dict]:
    return json.loads(REFERENCES.read_text(encoding="utf-8"))["references"] if REFERENCES.exists() else []


def photos_dir() -> Path:
    if os.environ.get("IRON_SKIES_REFERENCE_DIR", "").strip():
        return reference_dir(ROOT) / "photoreal"
    return PHOTOS


def photo_path(ref: dict) -> Path:
    return photos_dir() / ref["view"] / f"{ref['id']}.jpg"


# --- capture -------------------------------------------------------------------------------------

def game_args(view: dict) -> list[str]:
    """Options of the game for one view. No opponents: the picture must repeat."""
    day = date.fromisoformat(view["date"]).timetuple().tm_yday
    args = [
        "--no-fullscreen", "--no-hud", "--theatre", "europe-1944", "--bandits", "0", "--wingmen", "0",
        "--aircraft", view["aircraft"], "--weather", view["weather"], "--mission-date", view["date"],
        "--month-day", str(min(day, 365)), "--time-of-day", str(view["timeUtcHours"]),
        "--frame-dump-start", str(view["frame"]), "--frame-dump-count", "1",
    ]
    if view["airborne"]:
        args += ["--air-start", "--autopilot", "--altitude-agl", str(view["altitudeAglM"]),
                 "--heading", str(view["headingDeg"])]
    if view["start"]:
        args += ["--spawn-lat", str(view["start"]["lat"]), "--spawn-lon", str(view["start"]["lon"])]
    if "airfieldSurface" in view:
        args += ["--airfield-surface", view["airfieldSurface"]]
    camera = view["camera"]
    if camera["mode"] == "fixed":
        args += ["--screenshot-offset-cam", ",".join(map(str, [*camera["offsetM"], camera["fovDeg"]])),
                 "--screenshot-offset-target", ",".join(map(str, camera["targetM"]))]
    elif camera["mode"] == "chase":
        args += ["--camera", "chase", "--chase-yaw", str(camera["yawDeg"]),
                 "--chase-pitch", str(camera["pitchDeg"]), "--chase-distance", str(camera["distanceM"])]
    else:
        args += ["--camera", "cockpit", "--lock-cockpit-look",
                 "--look-yaw", f"{np.radians(camera['yawDeg']):.4f}",
                 "--look-pitch", f"{np.radians(camera['pitchDeg']):.4f}"]
    return args


# --- numbers -------------------------------------------------------------------------------------

def read_rgb(path: Path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGB"), dtype=np.float64)


def luma(rgb: np.ndarray) -> np.ndarray:
    return rgb @ np.array([0.2126, 0.7152, 0.0722])


def luma_difference(a: np.ndarray, b: np.ndarray) -> float:
    if a.shape != b.shape:
        raise SystemExit(f"photoreal_review: sizes differ, {a.shape} and {b.shape}")
    return float(np.abs(luma(a) - luma(b)).mean())


def crop(image: np.ndarray, box: list[float]) -> np.ndarray:
    h, w = image.shape[:2]
    x0, y0, x1, y1 = box
    return image[round(y0 * h):round(y1 * h), round(x0 * w):round(x1 * w)]


def region_stats(rgb: np.ndarray) -> dict:
    y = luma(rgb)
    high, low = rgb.max(axis=2), rgb.min(axis=2)
    saturation = np.where(high > 0, (high - low) / np.maximum(high, 1e-9), 0.0)
    p5, p50, p95 = np.percentile(y, [5, 50, 95])
    return {
        "p5": round(float(p5), 1), "p50": round(float(p50), 1), "p95": round(float(p95), 1),
        "crushed_pct": round(float((y <= CRUSHED).mean() * 100), 2),
        "clipped_pct": round(float((y >= CLIPPED).mean() * 100), 2),
        "saturation_pct": round(float(saturation.mean() * 100), 1),
    }


def zenith_to_horizon(sky: np.ndarray) -> float:
    """Brightness of the lowest tenth of the sky over the highest tenth. A clear sky is above 1."""
    y = luma(sky)
    rows = max(1, y.shape[0] // 10)
    return round(float(y[-rows:].mean() / max(y[:rows].mean(), 1.0)), 2)


def contrast_by_distance(ground: np.ndarray) -> list[float]:
    """Spread of brightness over the mean in bands from far (top) to near (bottom), in per cent."""
    bands = np.array_split(luma(ground), DISTANCE_BANDS, axis=0)
    return [round(float(b.std() / max(b.mean(), 1.0) * 100), 1) for b in bands]


def gpu_ms(log: Path) -> dict | None:
    if not log.exists():
        return None
    text = log.read_text(encoding="utf-8", errors="replace")
    match = re.search(r"\[frame-dump\] gpu_ms p50=([\d.]+) p95=([\d.]+)", text)
    return {"p50": float(match[1]), "p95": float(match[2])} if match else None


def view_stats(view: dict, directory: Path) -> dict | None:
    picture = directory / f"{view['id']}.png"
    if not picture.exists():
        return None
    rgb = read_rgb(picture)
    regions = {name: crop(rgb, box) for name, box in view["regions"].items() if box}
    return {
        "view": view["id"], "set": view["set"],
        "regions": {name: region_stats(pixels) for name, pixels in regions.items()},
        "zenith_to_horizon": zenith_to_horizon(regions["sky"]),
        "contrast_far_to_near_pct": contrast_by_distance(regions["ground"]),
        "gpu_ms": gpu_ms(directory / f"{view['id']}.log"),
    }


def stats_table(rows: list[dict]) -> str:
    lines = [
        "| View | Region | Luma 5/50/95 % | Crushed % | Clipped % | Saturation % | Sky, horizon/zenith "
        "| Contrast far to near % | GPU p50/p95 ms |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in rows:
        for name, s in row["regions"].items():
            gpu = row["gpu_ms"]
            lines.append("| " + " | ".join([
                row["view"], name, f"{s['p5']:.0f} / {s['p50']:.0f} / {s['p95']:.0f}", f"{s['crushed_pct']:.1f}",
                f"{s['clipped_pct']:.1f}", f"{s['saturation_pct']:.0f}",
                f"{row['zenith_to_horizon']:.2f}" if name == "sky" else "",
                " ".join(f"{c:.0f}" for c in row["contrast_far_to_near_pct"]) if name == "ground" else "",
                f"{gpu['p50']:.1f} / {gpu['p95']:.1f}" if gpu and name == "sky" else "",
            ]) + " |")
    return "\n".join(lines)


# --- sheet ---------------------------------------------------------------------------------------

def is_public(ref: dict) -> bool:
    """Whether the photograph may be part of a committed sheet (no share-alike licences)."""
    return ref["licence"].lower().startswith(PUBLIC_LICENCES)


def caption(ref: dict, width: int = 58) -> str:
    """Author and licence in one line. A long author is cut, the licence never."""
    author, room = ref["author"], width - len(ref["licence"]) - 2
    return f"{author if len(author) <= room else author[:room - 3] + '...'}, {ref['licence']}"


def fitted(path: Path | None, size: tuple[int, int], missing: str) -> Image.Image:
    """The picture cut to the cell, or a grey cell with the reason."""
    if path is None or not path.exists():
        cell = Image.new("RGB", size, (60, 60, 60))
        ImageDraw.Draw(cell).text((8, 8), missing, fill=(220, 220, 220), font=ImageFont.load_default(13))
        return cell
    image = Image.open(path).convert("RGB")
    scale = max(size[0] / image.width, size[1] / image.height)
    image = image.resize((max(size[0], round(image.width * scale)), max(size[1], round(image.height * scale))),
                         Image.Resampling.LANCZOS)
    left, top = (image.width - size[0]) // 2, (image.height - size[1]) // 2
    return image.crop((left, top, left + size[0], top + size[1]))


def make_sheet(views: list[dict], references: list[dict], new: Path, old: Path | None, public: bool,
               cell: tuple[int, int] = (400, 225)) -> Image.Image:
    columns = 2 if old is None else 3
    label = 20
    sheet = Image.new("RGB", (columns * cell[0], len(views) * (cell[1] + label)), (20, 20, 20))
    draw, font = ImageDraw.Draw(sheet), ImageFont.load_default(12)
    for row, view in enumerate(views):
        top = row * (cell[1] + label)
        refs = [r for r in references if r["view"] == view["id"] and (is_public(r) or not public)]
        refs.sort(key=lambda r: not photo_path(r).exists())
        ref = refs[0] if refs else None
        credit = caption(ref) if ref else "no photograph"
        cells = [(photo_path(ref) if ref else None, credit)]
        if old is not None:
            cells.append((old / f"{view['id']}.png", f"old: {view['id']}"))
        cells.append((new / f"{view['id']}.png", f"new: {view['id']}" if old else view["id"]))
        for column, (path, text) in enumerate(cells):
            sheet.paste(fitted(path, cell, "no picture"), (column * cell[0], top + label))
            draw.text((column * cell[0] + 5, top + 3), text[:62], fill=(235, 235, 235), font=font)
    return sheet


def save_jpeg(image: Image.Image, path: Path, limit: int = SHEET_MAX_BYTES) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    for quality in range(88, 29, -4):
        image.save(path, quality=quality, optimize=True, progressive=True)
        if path.stat().st_size <= limit:
            return quality
    raise SystemExit(f"photoreal_review: {path} stays above {limit} bytes")


# --- blind vote ----------------------------------------------------------------------------------

def prepare_vote(views: list[dict], old: Path, new: Path, out: Path, rng: random.Random) -> list[dict]:
    """Writes one picture pair per view and the hidden key. File names and pictures tell nothing."""
    ready = [v for v in views if (old / f"{v['id']}.png").exists() and (new / f"{v['id']}.png").exists()]
    if not ready:
        raise SystemExit("photoreal_review: no view exists in both directories")
    out.mkdir(parents=True, exist_ok=True)
    key = {}
    for view in ready:
        new_is_left = rng.random() < 0.5
        key[view["id"]] = "left" if new_is_left else "right"
        left, right = (new, old) if new_is_left else (old, new)
        a, b = (Image.open(d / f"{view['id']}.png").convert("RGB") for d in (left, right))
        pair = Image.new("RGB", (a.width + b.width + 24, max(a.height, b.height)), (0, 0, 0))
        pair.paste(a, (0, 0))
        pair.paste(b, (a.width + 24, 0))
        pair.save(out / f"{view['id']}.pair.jpg", quality=95)
    # Encoded, so that opening the folder or searching it does not show the order by accident.
    (out / ".key").write_bytes(base64.b85encode(json.dumps(key).encode()))
    return ready


def score_vote(answers: dict[str, dict], key: dict[str, str]) -> dict:
    result, wins, worse = {}, 0, []
    for view, answer in answers.items():
        def which(side: str | None, view: str = view) -> str | None:
            return None if side is None else "new" if side == key[view] else "old"
        better = "same" if answer["better"] == "same" else which(answer["better"])
        clearly = which(answer["clearly_worse"])
        wins += better == "new"
        if clearly == "new":
            worse.append(view)
        result[view] = {"better": better, "clearly_worse": clearly}
    needed = int(np.ceil(WIN_SHARE * len(answers) - 1e-9))
    return {"views": result, "new_wins": wins, "wins_needed": needed, "new_clearly_worse": worse,
            "accepted": wins >= needed and not worse}


def ask(prompt: str, allowed: dict[str, str | None], read=input) -> str | None:
    while True:
        reply = read(prompt).strip().lower()
        if reply in allowed:
            return allowed[reply]
        print("  Please answer with one of: " + ", ".join(k or "Enter" for k in allowed))


def run_vote(views: list[dict], out: Path, read=input, show=None) -> dict:
    answers = {}
    references = load_references()
    for number, view in enumerate(views, 1):
        print(f"\n{number}/{len(views)}  {view['title']}")
        for path in [out / f"{view['id']}.pair.jpg",
                     *[photo_path(r) for r in references if r["view"] == view["id"]]]:
            if show and path.exists():
                show(path)
        better = ask("  Which looks more like a photograph? l = left, r = right, s = same: ",
                     {"l": "left", "r": "right", "s": "same"}, read)
        worse = ask("  Is one clearly worse? l = left, r = right, Enter = no: ",
                    {"l": "left", "r": "right", "": None}, read)
        answers[view["id"]] = {"better": better, "clearly_worse": worse}
    key = json.loads(base64.b85decode((out / ".key").read_bytes()))
    result = score_vote(answers, key)
    (out / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


# --- photographs ---------------------------------------------------------------------------------

def fetch_photos() -> int:
    failed = 0
    for ref in load_references():
        path = photo_path(ref)
        if path.exists():
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        request = urllib.request.Request(ref["imageUrl"], headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                data = response.read(40_000_000)
            part = path.with_suffix(".part")
            part.write_bytes(data)
            with Image.open(part) as image:
                image.convert("RGB").save(path, quality=92)
            part.unlink()
            print(f"fetched {ref['id']}")
        except (OSError, ValueError) as error:
            failed += 1
            print(f"FAILED {ref['id']}: {error}", file=sys.stderr)
        time.sleep(1.5)
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)

    def command(name: str, *positional: str, selects: bool = False) -> argparse.ArgumentParser:
        sub = commands.add_parser(name)
        for p in positional:
            sub.add_argument(p, type=str if p == "id" else Path)
        if selects:
            sub.add_argument("--set", choices=["L", "W"])
            sub.add_argument("--only")
        return sub

    command("list", selects=True)
    command("args", "id")
    command("diff", "a", "b")
    command("stats", "dir", selects=True).add_argument("--json", type=Path)
    command("fetch")
    sheet = command("sheet", "out", selects=True)
    sheet.add_argument("--new", type=Path, required=True)
    sheet.add_argument("--old", type=Path)
    sheet.add_argument("--public", action="store_true", help="only photographs that may be committed")
    vote = command("vote", selects=True)
    for option in ("--old", "--new", "--out"):
        vote.add_argument(option, type=Path, required=True)
    o = parser.parse_args(argv)

    if o.command == "list":
        print("\n".join(v["id"] for v in load_views(o.set, o.only)))
    elif o.command == "args":
        print("\n".join(game_args(load_views(only=o.id)[0])))
    elif o.command == "diff":
        difference = luma_difference(read_rgb(o.a), read_rgb(o.b))
        print(f"mean luma difference {difference:.4f} of 255 (limit {MAX_REPEAT_LUMA_DIFF})")
        return 0 if difference <= MAX_REPEAT_LUMA_DIFF else 1
    elif o.command == "stats":
        rows = [r for r in (view_stats(v, o.dir) for v in load_views(o.set, o.only)) if r]
        if o.json:
            o.json.write_text(json.dumps(rows, indent=1) + "\n", encoding="utf-8")
        print(stats_table(rows))
    elif o.command == "fetch":
        return fetch_photos()
    elif o.command == "sheet":
        quality = save_jpeg(make_sheet(load_views(o.set, o.only), load_references(), o.new, o.old, o.public), o.out)
        print(f"{o.out}: {o.out.stat().st_size // 1024} KB, quality {quality}")
    elif o.command == "vote":
        views = prepare_vote(load_views(o.set, o.only), o.old, o.new, o.out, random.SystemRandom())
        result = run_vote(views, o.out, show=lambda p: subprocess.Popen(
            ["xdg-open", str(p)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
