#!/usr/bin/env python3
"""Find exterior normal maps with the wrong sign: panel lines that look like ridges.

A glTF normal map is OpenGL style: green points up in the picture, while the rows of an array run down. A builder that forgets
this turns the lines along one texture axis into ridges, and no other check sees it (Il-2, 2026-12-27).

Two measurements on the maps inside every ``<id>_lod0.glb``:

``curl``   The relief is the slope of one height field, so d(slope u)/dv equals d(slope v)/du. +1 when both axes fit together,
           -1 when one of them is inverted. It needs no paint, only rivets and corners, and is clear on every aircraft.
``u, v``   How often relief and paint go down together along each axis (dirt in a panel line makes it dark), from -1 to +1. It
           tells which axis is wrong, and finds a map with both inverted. Where the paint does not follow the relief the value
           is small: such an axis is reported as ``?`` and never counted for or against the map. Lines painted brighter than
           the skin would read as ridges on both axes: look at the picture before you turn a map with ``curl`` +1 around.

    python3 tools/check_normal_maps.py [--aircraft il2m3 ...] [--glb lod0.glb]

Exit 1 when a map is inverted.
"""

from __future__ import annotations

import argparse
import io
import json
import struct
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
AIRCRAFT = ROOT / "game" / "assets" / "aircraft"
MIN_CURL = 0.8       # the fleet has 0.89 to 1.00
MIN_AGREE = 0.4      # below this the paint does not follow the relief closely enough to tell
MIN_PIXELS = 5000    # with fewer pixels a measurement says nothing
RELIEF = 0.03        # slope of a panel line or rivet; flatter pixels are noise
STEP = 0.5           # a larger step in log brightness is the edge of a marking
STRIP = 256          # rows at a time: fits the processor cache


@dataclass
class Relief:
    curl: float | None
    u: float | None
    v: float | None

    @property
    def problems(self) -> list[str]:
        out = []
        if self.curl is None:
            out.append("too little relief to measure")
        elif self.curl < MIN_CURL:
            out.append("one texture axis is inverted against the other")
        out += [f"lines across {axis} are ridges" for axis, value in (("u", self.u), ("v", self.v)) if clear(value) and value < 0]
        return out


def clear(value: float | None) -> bool:
    return value is not None and abs(value) >= MIN_AGREE


def measure(normal: Image.Image, albedo: Image.Image) -> Relief:
    """Signs of a normal map (OpenGL, as glTF wants it) against itself and against the paint."""
    if albedo.size != normal.size:
        albedo = albedo.resize(normal.size, Image.Resampling.BILINEAR)
    rgb = np.asarray(normal.convert("RGB"))
    light = np.log(np.arange(256, dtype=np.float32) + 8)[np.asarray(albedo.convert("L"))]
    ab = aa = bb = 0.0
    curl_pixels, agree, pixels = 0, np.zeros(2), np.zeros(2, int)
    for top in range(0, rgb.shape[0] - 2, STRIP):
        part = rgb[top:top + STRIP + 2].astype(np.float32) / 127.5 - 1
        up = np.maximum(part[..., 2], 0.2)
        along_u, along_v = -part[..., 0] / up, part[..., 1] / up  # height per pixel to the right and down
        a, b = along_u[2:, 1:-1] - along_u[:-2, 1:-1], along_v[1:-1, 2:] - along_v[1:-1, :-2]
        used = np.abs(a) + np.abs(b) > RELIEF
        a, b = a[used], b[used]
        curl_pixels += a.size
        ab, aa, bb = ab + float(a @ b), aa + float(a @ a), bb + float(b @ b)
        shade = light[top:top + STRIP + 2]
        for axis, slope, step in ((0, along_u, shade[1:-1, 2:] - shade[1:-1, :-2]), (1, along_v, shade[2:, 1:-1] - shade[:-2, 1:-1])):
            slope = slope[1:-1, 1:-1]
            used = (np.abs(slope) > RELIEF) & (np.abs(step) < 2 * STEP)  # no step in the paint counts as no answer
            agree[axis] += np.sign(slope[used] * step[used]).sum()
            pixels[axis] += used.sum()
    curl = ab / np.sqrt(aa * bb) if curl_pixels >= MIN_PIXELS and aa * bb > 0 else None
    return Relief(curl, *(float(s / n) if n >= MIN_PIXELS else None for s, n in zip(agree, pixels)))


def maps(glb: Path) -> list[tuple[str, Image.Image, Image.Image]]:
    """Name, normal map and albedo of every material that has both."""
    data = glb.read_bytes()
    size = struct.unpack_from("<I", data, 12)[0]
    doc, start = json.loads(data[20:20 + size]), 28 + size

    def picture(texture: dict) -> tuple[int, Image.Image]:
        source = doc["textures"][texture["index"]]["source"]
        view = doc["bufferViews"][doc["images"][source]["bufferView"]]
        at = start + view.get("byteOffset", 0)
        return source, Image.open(io.BytesIO(data[at:at + view["byteLength"]]))

    found = {}
    for m in doc.get("materials", ()):
        paint = m.get("pbrMetallicRoughness", {}).get("baseColorTexture")
        if paint and "normalTexture" in m:
            if m["normalTexture"].get("scale", 1.0) <= 0:
                raise ValueError(f"{glb.name}: {m['name']} turns its normal map around with a negative scale")
            source, normal = picture(m["normalTexture"])
            found.setdefault(source, (m["name"], normal, picture(paint)[1]))
    return list(found.values())


def check(glb: Path) -> tuple[Path, list[tuple[str, Relief]]]:
    return glb, [(name, measure(normal, albedo)) for name, normal, albedo in maps(glb)]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--aircraft", nargs="*")
    parser.add_argument("--glb", type=Path, nargs="*")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    names = args.aircraft or sorted(p.name for p in AIRCRAFT.iterdir() if (p / "model" / f"{p.name}_lod0.glb").exists())
    files = args.glb or [AIRCRAFT / n / "model" / f"{n}_lod0.glb" for n in names]
    bad = 0
    with ProcessPoolExecutor(args.jobs) as pool:
        for glb, found in pool.map(check, files):
            name = glb.stem.removesuffix("_lod0")
            if not found:
                print(f"FAIL {name}: no material with a normal map and an albedo")
                bad += 1
            for material, r in found:
                values = " ".join(f"{k} {'none' if x is None else format(x, '+.2f')}{'' if k == 'curl' or clear(x) else '?'}"
                                  for k, x in (("curl", r.curl), ("u", r.u), ("v", r.v)))
                print(f"{'FAIL' if r.problems else 'ok  '} {name:15} {material:12} {values}  {'; '.join(r.problems)}".rstrip())
                bad += bool(r.problems)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
