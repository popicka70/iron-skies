#!/usr/bin/env python3
"""Drawing sheet for a gear.toml: the aircraft from below and in sections, with a grid in builder coordinates (spec 0136).

    python3 tools/gear_probe.py <id> [--third] [--draft] [--x 2.85] [--y 0.4 1.2] [--out probe.png]

Frame of the spec: +X starboard, +Y nose, +Z up, metres. Old gear is orange, wells and doors blue, skin grey.
Panels: from below round the leg; a section along the aircraft at ``--x``; sections across it at each ``--y``.
Without options the sections go through the old wheel and the old trunnion. The sizes of the old parts are printed.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_airframe_skin import ROOT, load  # noqa: E402

BG, GRID, SKIN, GEAR, WELL, OTHER = (250, 250, 252), (205, 212, 222), (60, 66, 74), (225, 95, 10), (40, 110, 200), (175, 178, 184)


def blender(p: np.ndarray) -> np.ndarray:
    return p[..., [0, 2, 1]] * (1, -1, 1)


def section(tri: np.ndarray, axis: int, at: float) -> np.ndarray:
    d = tri[:, :, axis] - at
    out = []
    for i, j in ((0, 1), (1, 2), (2, 0)):
        k = d[:, i] * d[:, j] < 0
        f = np.where(k, d[:, i] / np.where(k, d[:, i] - d[:, j], 1), 0)
        out.append((k, tri[:, i] + (tri[:, j] - tri[:, i]) * f[:, None]))
    segs = []
    for (ka, pa), (kb, pb) in ((out[0], out[1]), (out[1], out[2]), (out[2], out[0])):
        k = ka & kb
        segs.append(np.stack((pa[k], pb[k]), 1))
    return np.concatenate(segs)


class Panel:
    def __init__(self, box: tuple[float, float, float, float], width: int, labels: tuple[str, str], title: str) -> None:
        self.box, self.s = box, width / (box[1] - box[0])
        self.w, self.h = width, int((box[3] - box[2]) * self.s)
        self.im = Image.new("RGB", (self.w, self.h), BG)
        self.d = ImageDraw.Draw(self.im)
        self.labels, self.title = labels, title

    def at(self, a: float, b: float) -> tuple[float, float]:
        return (a - self.box[0]) * self.s, (self.box[3] - b) * self.s

    def grid(self) -> None:
        span = self.box[1] - self.box[0]
        step = next(s for s in (.05, .1, .2, .25, .5, 1.0) if span / s <= 16)
        for k in range(int(self.box[0] / step) - 1, int(self.box[1] / step) + 2):
            x = self.at(k * step, 0)[0]
            self.d.line((x, 0, x, self.h), fill=GRID)
            self.d.text((x + 2, self.h - 11), f"{k * step:g}", fill=(90, 90, 120))
        for k in range(int(self.box[2] / step) - 1, int(self.box[3] / step) + 2):
            y = self.at(0, k * step)[1]
            self.d.line((0, y, self.w, y), fill=GRID)
            self.d.text((2, y + 1), f"{k * step:g}", fill=(90, 90, 120))
        self.d.rectangle((0, 0, len(self.title) * 6 + 6, 12), fill=(255, 255, 255))
        self.d.text((3, 1), self.title, fill=(0, 0, 0))

    def lines(self, segs: np.ndarray, a: int, b: int, colour) -> None:
        for p, q in segs:
            self.d.line((*self.at(p[a], p[b]), *self.at(q[a], q[b])), fill=colour, width=2 if colour != OTHER else 1)


def below(p: Panel, tri: np.ndarray, colour: np.ndarray) -> None:
    """Painter's algorithm from below, shaded by the normal, with height lines every 5 cm."""
    box = p.box
    k = (tri[:, :, 0].max(1) > box[0]) & (tri[:, :, 0].min(1) < box[1]) & (tri[:, :, 1].max(1) > box[2]) & (tri[:, :, 1].min(1) < box[3])
    tri, colour = tri[k], colour[k]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    light = .55 + .45 * np.abs(n @ np.array((.35, .45, -.82)))
    for i in np.argsort(-tri[:, :, 2].mean(1)):
        c = tuple(int(v * light[i]) for v in colour[i])
        p.d.polygon([p.at(v[0], v[1]) for v in tri[i]], fill=c)
    p.d = ImageDraw.Draw(p.im, "RGBA")
    span = box[1] - box[0]
    step = next(s for s in (.05, .1, .2, .25, .5, 1.0) if span / s <= 16)
    for k in range(int(box[0] / step) - 1, int(box[1] / step) + 2):
        x = p.at(k * step, 0)[0]
        p.d.line((x, 0, x, p.h), fill=(255, 255, 255, 110))
        p.d.text((x + 2, p.h - 11), f"{k * step:g}", fill=(255, 255, 120))
    for k in range(int(box[2] / step) - 1, int(box[3] / step) + 2):
        y = p.at(0, k * step)[1]
        p.d.line((0, y, p.w, y), fill=(255, 255, 255, 110))
        p.d.text((2, y + 1), f"{k * step:g}", fill=(255, 255, 120))
    p.d.rectangle((0, 0, len(p.title) * 6 + 6, 12), fill=(255, 255, 255))
    p.d.text((3, 1), p.title, fill=(0, 0, 0))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("aircraft")
    ap.add_argument("--third", action="store_true", help="tail or nose wheel instead of the starboard main leg")
    ap.add_argument("--draft", action="store_true")
    ap.add_argument("--bare", action="store_true", help="leave the old gear out")
    ap.add_argument("--at", type=float, nargs=2, help="centre of the view from below")
    ap.add_argument("--x", type=float)
    ap.add_argument("--y", type=float, nargs="*")
    ap.add_argument("--span", type=float, help="width of the panels in metres")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    model = ROOT / "game/assets/aircraft" / args.aircraft / "model" / f"{args.aircraft}_lod0.glb"
    if args.draft:
        model = ROOT / "build/gear" / args.aircraft / f"{args.aircraft}_lod0.glb"
    tri, culled, names = load(model, skip=("Propeller", "PropBlade", "PropDisc", "Needle"))
    tri = blender(tri)
    size = 1100 if args.bare else 560
    is_gear = np.array([str(n).startswith(("Gear", "TailWheelDoors")) for n in names])
    is_well = np.array([any(s in str(n) for s in ("Well", "GearBay", "wheel_well", "_lining", "_skin")) and not str(n).startswith("Ext") or
                        any(s in str(n) for s in ("WheelWell", "ExteriorWell", "GearBay")) for n in names])
    glass = np.array(["glass" in str(n).lower() for n in names])
    keep = ~glass
    tri, culled, names, is_gear, is_well = tri[keep], culled[keep], names[keep], is_gear[keep], is_well[keep]
    contacts = [c["contact"] for c in json.loads((ROOT / "game/assets/aircraft" / args.aircraft / "aircraft.json").read_text())["gear"]]
    c = contacts[2] if args.third else contacts[1]
    cx, cy, low = c[1], c[0], -c[2]
    wheel = np.array([any(k in str(n) for k in (("GearWheelTail", "GearTailWheel", "GearNoseWheel", "HubTail", "TyreTail", "TailWheelMesh") if args.third
                                                else ("GearWheelR", "GearTyreMainR", "GearTyreHubR", "TyreMeshR", "TyreMesh+1"))) for n in names])
    if wheel.any():
        p = tri[wheel].reshape(-1, 3)
        have = (p.min(0) + p.max(0)) / 2
        print(f"wheel in the model: centre x {have[0]:.3f}, y {have[1]:.3f}, z {have[2]:.3f}, diameter {np.ptp(p[:, 1]):.3f}, bottom z {p[:, 2].min():.3f}")
        cx, cy, low = (0.0 if args.third else have[0]), have[1], p[:, 2].min()
    mine = is_gear & (np.abs(tri.mean(1)[:, 1] - cy) < 2.2) & (np.abs(tri.mean(1)[:, 0] - cx) < 1.6)
    print(f"contact in builder coordinates: x {c[1]:.3f}, y {c[0]:.3f}, ground z {-c[2]:.3f}")
    for n in sorted(set(names[mine])):
        p = tri[mine & (names == n)].reshape(-1, 3)
        a, b = p.min(0), p.max(0)
        print(f"  {n:34s} x {a[0]:6.3f}..{b[0]:6.3f}  y {a[1]:6.3f}..{b[1]:6.3f}  z {a[2]:6.3f}..{b[2]:6.3f}")
    if args.bare:
        tri, culled, names, is_well = tri[~is_gear], culled[~is_gear], names[~is_gear], is_well[~is_gear]
        is_gear, mine = is_gear[~is_gear], mine[~is_gear]
    span = args.span or (2.4 if args.third else max(2.4, 2.2 * abs(low)))
    if args.at:
        cx, cy = args.at
    x_at = args.x if args.x is not None else (0.0 if args.third else cx)
    tops = tri[mine].reshape(-1, 3)
    ys = args.y if args.y else [cy, float(tops[tops[:, 2] > tops[:, 2].max() - .15][:, 1].mean()) if len(tops) else cy + .3]
    colour = np.array([OTHER if not k else (165, 170, 176) for k in culled], float)
    colour[is_gear], colour[is_well] = GEAR, WELL
    base = np.where(is_well, 2, np.where(is_gear, 1, np.where(culled, 0, 3)))
    paint = {0: SKIN, 1: GEAR, 2: WELL, 3: OTHER}
    w = 560
    p1 = Panel(((cx if args.at else x_at) - span / 2, (cx if args.at else x_at) + span / 2, cy - span / 2, cy + span / 2), size, ("x", "y"), "from below: x right (starboard), y up (nose)")
    below(p1, tri, colour)
    if args.bare:
        out = args.out or ROOT / "build/gear" / args.aircraft / "bare.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        p1.im.save(out)
        print(out)
        return
    panels = [p1]
    zc = low + span * .42
    cuts = [(0, x_at, (cy - span / 2, cy + span / 2), 1, f"section at x={x_at:.2f}: y right (nose), z up")]
    cuts += [(1, y, (x_at - span / 2, x_at + span / 2), 0, f"section at y={y:.2f}: x right, z up") for y in ys]
    for axis, at, (lo, hi), across, title in cuts:
        p = Panel((lo, hi, zc - span * .5, zc + span * .5), w, ("", ""), title)
        p.grid()
        for k in (3, 0, 2, 1):
            near = base == k
            p.lines(section(tri[near], axis, at), across, 2, paint[k])
        y = p.at(0, low)[1]
        p.d.line((0, y, p.w, y), fill=(120, 80, 40))
        panels.append(p)
    rows = (len(panels) + 1) // 2
    sheet = Image.new("RGB", (2 * w + 6, rows * (w + 6)), "white")
    for i, p in enumerate(panels):
        sheet.paste(p.im, ((i % 2) * (w + 6), (i // 2) * (w + 6)))
    out = args.out or ROOT / "build/gear" / args.aircraft / ("probe_third.png" if args.third else "probe.png")
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    print(out)


if __name__ == "__main__":
    main()
