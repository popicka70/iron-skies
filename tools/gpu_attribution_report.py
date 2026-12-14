#!/usr/bin/env python3
"""GPU attribution tables for spec 0038 lane L3.

Reads what ``tools/gpu_attribution.sh`` (``tools/pacing_bench.sh`` underneath) left in a directory:

* ``spit-side-london-<scenario>.<quality>.vsync-off.<variant>[-rN][.<WxH>].csv`` — ``--pacing-trace``
  traces (``-rN`` marks the N-th repeat of a variant; repeats are averaged and shown as ``xN``).
  Table 1: main-viewport GPU p50 (``gpu_ms`` column, nearest rank as ``tools/pacing_report.py``) per
  variant and (quality, scenario), with the change against ``base`` in brackets, plus frame p50.
* ``...vsync-off.s-<n>[.<WxH>].log`` — ``[gpu-sweep]`` lines of ``gpu_attribution.sh sweep`` (many variants in
  one process); shown as a second ablation table in the same layout.
* ``...vsync-off.p-<variant>[.<WxH>].log`` — Godot ``--gpu-profile`` output. Table 2: mean GPU ms per
  renderer pass over the stable window (blocks after the ``[spawn] handoff`` line, first ``--skip``
  blocks dropped).

    python3 tools/gpu_attribution_report.py <dir> [--skip 8] [--res 1600x900]

Frame comparison (the "no visible difference" proof; needs numpy and Pillow):

    python3 tools/gpu_attribution_report.py compare <frames-a> <frames-b> [--roi x,y,w,h]   # PSNR of f*.png pairs
    python3 tools/gpu_attribution_report.py sheet <out.png> --crop x,y,w,h --frame f0030.png \
        --label a=<frames-a> --label b=<frames-b>                               # crop sheet, <= 1200 px wide
"""

from __future__ import annotations

import argparse
import math
import re
import sys
from collections import OrderedDict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pacing_report  # noqa: E402

GROUP_ORDER = [("ultra", "clear"), ("ultra", "storm"), ("high", "clear"), ("high", "storm")]
NAME_RE = re.compile(
    r"^spit-side-london-(?P<scenario>[a-z]+)\.(?P<quality>[a-z]+)\.vsync-(?P<vsync>[a-z]+)"
    r"\.(?P<variant>[a-z0-9-]+?)(?:-r(?P<rep>\d+))?(?:\.(?P<res>\d+x\d+))?$")


def parse_name(stem: str) -> dict | None:
    m = NAME_RE.match(stem)
    return m.groupdict() if m else None


def p50(values) -> float:
    return pacing_report.pct(values, 0.5)


def load_runs(directory: Path, res: str | None) -> dict:
    """{(quality, scenario): {variant: {'gpu': p50, 'frame': p50, 'draws': p50, 'n': frames}}}."""
    runs: dict = {}
    for csv in sorted(directory.glob("*.csv")):
        info = parse_name(csv.stem)
        if info is None or info["variant"].startswith(("p-", "f-", "s-")):
            continue
        if (info["res"] or "") != (res or ""):
            continue
        trace = pacing_report.load_trace(csv)
        if "gpu_ms" not in trace or len(trace["gpu_ms"]) == 0:
            continue
        key = (info["quality"], info["scenario"])
        runs.setdefault(key, {}).setdefault(info["variant"], []).append({
            "gpu": p50(trace["gpu_ms"]),
            "frame": p50(trace["frame_ms"]),
            "draws": p50(trace["draw_calls"]) if "draw_calls" in trace else math.nan,
            "n": int(len(trace["gpu_ms"])),
        })
    return runs


SWEEP_RE = re.compile(r"^\[gpu-sweep\] (?P<name>\S+) gpu_p50=(?P<gpu>[\d.]+) gpu_p95=(?P<p95>[\d.]+) "
                      r"frame_p50=(?P<frame>[\d.]+) frames=(?P<n>\d+)")


def load_sweeps(directory: Path, res: str | None) -> dict:
    """Same layout as :func:`load_runs`, from the ``[gpu-sweep]`` lines of the ``s-<n>`` logs."""
    runs: dict = {}
    for log in sorted(directory.glob("*.log")):
        info = parse_name(log.stem)
        if info is None or not info["variant"].startswith("s-") or (info["res"] or "") != (res or ""):
            continue
        for line in log.read_text(errors="replace").splitlines():
            m = SWEEP_RE.match(line)
            if m:
                runs.setdefault((info["quality"], info["scenario"]), {}).setdefault(m["name"], []).append(
                    {"gpu": float(m["gpu"]), "frame": float(m["frame"]), "draws": math.nan, "n": int(m["n"])})
    return runs


def mean_of(rows: list[dict], field: str) -> float:
    vals = [r[field] for r in rows if not math.isnan(r[field])]
    return sum(vals) / len(vals) if vals else math.nan


def ablation_table(runs: dict) -> str:
    groups = [g for g in GROUP_ORDER if g in runs] + [g for g in runs if g not in GROUP_ORDER]
    variants: "OrderedDict[str, None]" = OrderedDict()
    for g in groups:
        for v in runs[g]:
            variants.setdefault(v, None)
    names = ["base"] + [v for v in variants if v != "base"]
    head = ["variant"] + [f"{q} {s}: GPU p50 ms (change)" for q, s in groups]
    lines = ["| " + " | ".join(head) + " |", "|" + "|".join(["---"] * len(head)) + "|"]
    for v in names:
        cells = [f"`{v}`"]
        for g in groups:
            rows = runs[g].get(v)
            if not rows:
                cells.append("-")
                continue
            gpu = mean_of(rows, "gpu")
            base_rows = runs[g].get("base")
            if v == "base" or not base_rows:
                cell = f"{gpu:.2f}"
            else:
                cell = f"{gpu:.2f} ({gpu - mean_of(base_rows, 'gpu'):+.2f})"
            if len(rows) > 1:
                cell += " x" + str(len(rows))
            cells.append(cell)
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def load_profiles(directory: Path, res: str | None, skip: int) -> dict:
    """{(quality, scenario, variant): OrderedDict(pass -> mean ms)} from the --gpu-profile logs."""
    out: dict = {}
    for log in sorted(directory.glob("*.log")):
        info = parse_name(log.stem)
        if info is None or not info["variant"].startswith("p-") or (info["res"] or "") != (res or ""):
            continue
        blocks: list = []
        cur = None
        seen_handoff = False
        for line in log.read_text(errors="replace").splitlines():
            if line.startswith("[spawn] handoff"):
                seen_handoff = True
                blocks = []
                cur = None
                continue
            m = re.match(r"GPU PROFILE \(total ([\d.]+)ms\)", line)
            if m:
                cur = {"total": float(m.group(1)), "passes": OrderedDict()}
                if seen_handoff:
                    blocks.append(cur)
                continue
            m = re.match(r"\t-(.+): ([\d.]+)ms", line)
            if m and cur is not None and seen_handoff:
                cur["passes"][m.group(1)] = cur["passes"].get(m.group(1), 0.0) + float(m.group(2))
        blocks = blocks[skip:]
        if not blocks:
            continue
        totals: "OrderedDict[str, float]" = OrderedDict()
        for b in blocks:
            for name, ms in b["passes"].items():
                totals[name] = totals.get(name, 0.0) + ms
        mean = OrderedDict((n, t / len(blocks)) for n, t in totals.items())
        mean["(total reported)"] = sum(b["total"] for b in blocks) / len(blocks)
        out[(info["quality"], info["scenario"], info["variant"][2:])] = mean
    return out


def profile_table(profiles: dict) -> str:
    def order(key: tuple) -> tuple:
        q, sc, var = key
        pair = (q, sc)
        return (GROUP_ORDER.index(pair) if pair in GROUP_ORDER else len(GROUP_ORDER), var != "base", var)

    groups = sorted(profiles, key=order)
    names: "OrderedDict[str, None]" = OrderedDict()
    for g in groups:
        for n in profiles[g]:
            if n != "(total reported)":
                names.setdefault(n, None)
    head = ["pass"] + [f"{q} {s}" + ("" if v == "base" else f" {v}") for q, s, v in groups]
    lines = ["| " + " | ".join(head) + " |", "|" + "|".join(["---"] * len(head)) + "|"]
    for n in list(names) + ["(total reported)"]:
        cells = [n] + [f"{profiles[g][n]:.2f}" if n in profiles[g] else "-" for g in groups]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def frame_pairs(dir_a: Path, dir_b: Path) -> list[str]:
    names_a = {p.name for p in dir_a.glob("f*.png")}
    return sorted(n for n in names_a if (dir_b / n).exists())


def compare(dir_a: Path, dir_b: Path, roi: tuple[int, int, int, int] | None = None) -> dict:
    """Pixel difference of the f*.png frames two runs produced on the same fixed-timestep path
    (or the same paused view); ``roi`` = x, y, w, h restricts the comparison to one region."""
    import numpy as np
    from PIL import Image

    luma = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
    names = frame_pairs(dir_a, dir_b)
    if not names:
        raise SystemExit(f"no common f*.png frames in {dir_a} and {dir_b}")

    def psnr(mse: float) -> float:
        return math.inf if mse <= 0.0 else 10.0 * math.log10(255.0 * 255.0 / mse)

    luma_psnr, rgb_psnr, max_abs, mae = [], [], 0.0, 0.0
    for n in names:
        with Image.open(dir_a / n) as ia, Image.open(dir_b / n) as ib:
            a = np.asarray(ia.convert("RGB"), dtype=np.float32)
            b = np.asarray(ib.convert("RGB"), dtype=np.float32)
        if a.shape != b.shape:
            raise SystemExit(f"{n}: size mismatch {a.shape} vs {b.shape}")
        if roi is not None:
            x, y, w, h = roi
            a, b = a[y:y + h, x:x + w], b[y:y + h, x:x + w]
        d = a - b
        rgb_psnr.append(psnr(float(np.mean(d * d))))
        dl = d @ luma
        luma_psnr.append(psnr(float(np.mean(dl * dl))))
        max_abs = max(max_abs, float(np.max(np.abs(d))))
        mae += float(np.mean(np.abs(dl)))
    return {"frames": len(names), "luma_psnr_min": min(luma_psnr), "luma_psnr_mean": sum(luma_psnr) / len(names),
            "rgb_psnr_min": min(rgb_psnr), "luma_mae": mae / len(names), "max_abs_diff": max_abs}


def sheet(out: Path, frame: str, crop: tuple[int, int, int, int], labels: list[tuple[str, Path]],
          max_width: int = 1200) -> tuple[int, int]:
    """Crop the same region of one frame from several runs and tile the crops side by side."""
    from PIL import Image, ImageDraw

    x, y, w, h = crop
    count = len(labels)
    scale = min(1.0, (max_width - 4 * (count - 1)) / (count * w))
    tw, th = max(1, int(w * scale)), max(1, int(h * scale))
    canvas = Image.new("RGB", (count * tw + 4 * (count - 1), th + 16), (20, 20, 20))
    draw = ImageDraw.Draw(canvas)
    for i, (label, directory) in enumerate(labels):
        with Image.open(directory / frame) as im:
            tile = im.convert("RGB").crop((x, y, x + w, y + h)).resize((tw, th), Image.LANCZOS)
        canvas.paste(tile, (i * (tw + 4), 16))
        draw.text((i * (tw + 4) + 3, 2), label, fill=(255, 255, 255))
    out.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out)
    return canvas.size


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv and argv[0] == "compare":
        cp = argparse.ArgumentParser(prog="gpu_attribution_report.py compare")
        cp.add_argument("a", type=Path)
        cp.add_argument("b", type=Path)
        cp.add_argument("--roi", help="x,y,w,h in frame pixels")
        ca = cp.parse_args(argv[1:])
        roi = tuple(int(v) for v in ca.roi.split(",")) if ca.roi else None
        res = compare(ca.a, ca.b, roi)
        print(f"frames={res['frames']} luma PSNR min {res['luma_psnr_min']:.2f} dB "
              f"mean {res['luma_psnr_mean']:.2f} dB, RGB PSNR min {res['rgb_psnr_min']:.2f} dB, "
              f"luma MAE {res['luma_mae']:.4f}, max |diff| {res['max_abs_diff']:.0f}/255")
        return 0
    if argv and argv[0] == "sheet":
        sp = argparse.ArgumentParser(prog="gpu_attribution_report.py sheet")
        sp.add_argument("out", type=Path)
        sp.add_argument("--frame", required=True)
        sp.add_argument("--crop", required=True, help="x,y,w,h in frame pixels")
        sp.add_argument("--label", action="append", required=True, metavar="NAME=DIR")
        sa = sp.parse_args(argv[1:])
        x, y, w, h = (int(v) for v in sa.crop.split(","))
        labels = [(kv.split("=", 1)[0], Path(kv.split("=", 1)[1])) for kv in sa.label]
        size = sheet(sa.out, sa.frame, (x, y, w, h), labels)
        print(f"{sa.out} {size[0]}x{size[1]}")
        return 0
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("directory", type=Path)
    ap.add_argument("--skip", type=int, default=8, help="--gpu-profile blocks to drop after the hand-off")
    ap.add_argument("--res", default=None, help="only runs with this resolution tag (default: untagged)")
    args = ap.parse_args(argv)
    res = None if args.res in (None, "none") else args.res
    runs = load_runs(args.directory, res)
    sweeps = load_sweeps(args.directory, res)
    if runs:
        print("One process per variant (trace gpu_ms p50):")
        print(ablation_table(runs))
    if sweeps:
        print()
        print("One process per quality/scenario, variants applied in turn (--gpu-sweep, gpu p50):")
        print(ablation_table(sweeps))
    profiles = load_profiles(args.directory, res, args.skip)
    if profiles:
        print()
        print(profile_table(profiles))
    if not runs and not sweeps and not profiles:
        print(f"no traces or profiles for resolution tag {res!r} in {args.directory}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
