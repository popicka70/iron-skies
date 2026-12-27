#!/usr/bin/env python3
"""Find aircraft exterior and cockpit normal maps with the wrong sign.

A glTF normal map is OpenGL style: green points up in the picture, while the rows of an array run down. A builder that forgets
this turns relief along one texture axis inside out, and no other check sees it (Il-2 exterior & 40 cockpits, 2026-12-27).

Two measurements on the maps inside every ``<id>_lod0.glb`` and ``<id>_cockpit.glb``:

``curl``   The relief is the slope of one height field, so d(slope u)/dv equals d(slope v)/du. +1 when both axes fit together,
           -1 when one of them is inverted. It needs no paint, only rivets, crackle or corners, and is clear on every map.
``u, v``   How often relief and paint go down together along each axis (dirt in a panel line or shading in crackle/leather makes
           recesses dark), from -1 to +1. It tells which axis is wrong, and finds a map with both inverted. Where the paint does
           not follow the relief (or a material has no base-color texture) the value is small/none: such an axis is reported as
           ``?`` and never counted for or against the map. Lines painted brighter than the skin would read as ridges on both axes:
           look at the picture before you turn a map with ``curl`` +1 around.

    python3 tools/check_normal_maps.py [--aircraft il2m3 ...] [--kind all|exterior|cockpit] [--glb path.glb ...]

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
MIN_PIXELS = 5000    # cap for 4K skins; smaller 512x512 cockpit maps scale down proportionally
MIN_PIXELS_SMALL = 500
RELIEF = 0.03        # slope of a panel line, rivet or paint grain; flatter pixels are noise
STEP = 0.5           # a larger step in log brightness is the edge of a marking
STRIP = 256          # rows at a time: fits the processor cache
# Legacy cockpits whose builders author only solid PBR materials + dial atlas (no normalTexture).
# If normal maps are later added to any of them, maps() picks them up and checks them automatically.
NO_NORMAL_COCKPITS = frozenset({"p51d-25", "spitfire-mk2a", "spitfire-mk9"})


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


def min_pixels_for(width: int, height: int) -> int:
    """Scale pixel quorum with texture area: 5000 on 4K skins, 512 on 512x512 cockpit maps."""
    return min(MIN_PIXELS, max(MIN_PIXELS_SMALL, (width * height) // 512))


def measure(normal: Image.Image, albedo: Image.Image | None) -> Relief:
    """Signs of a normal map (OpenGL, as glTF wants it) against itself and against the paint."""
    rgb = np.asarray(normal.convert("RGB"))
    light = None
    if albedo is not None:
        if albedo.size != normal.size:
            albedo = albedo.resize(normal.size, Image.Resampling.BILINEAR)
        light = np.log(np.arange(256, dtype=np.float32) + 8)[np.asarray(albedo.convert("L"))]
    quorum = min_pixels_for(rgb.shape[1], rgb.shape[0])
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
        if light is not None:
            shade = light[top:top + STRIP + 2]
            for axis, slope, step in ((0, along_u, shade[1:-1, 2:] - shade[1:-1, :-2]), (1, along_v, shade[2:, 1:-1] - shade[:-2, 1:-1])):
                slope = slope[1:-1, 1:-1]
                used = (np.abs(slope) > RELIEF) & (np.abs(step) < 2 * STEP)  # no step in the paint counts as no answer
                agree[axis] += np.sign(slope[used] * step[used]).sum()
                pixels[axis] += used.sum()
    curl = ab / np.sqrt(aa * bb) if curl_pixels >= quorum and aa * bb > 0 else None
    return Relief(curl, *(float(s / n) if n >= quorum else None for s, n in zip(agree, pixels)))


def maps(glb: Path) -> list[tuple[str, Image.Image, Image.Image | None]]:
    """Name, normal map and optional albedo of every material that has a normal map."""
    data = glb.read_bytes()
    size = struct.unpack_from("<I", data, 12)[0]
    doc, start = json.loads(data[20:20 + size]), 28 + size

    def picture(texture: dict) -> tuple[int, Image.Image]:
        source = doc["textures"][texture["index"]]["source"]
        view = doc["bufferViews"][doc["images"][source]["bufferView"]]
        at = start + view.get("byteOffset", 0)
        return source, Image.open(io.BytesIO(data[at:at + view["byteLength"]]))

    found: dict[int, tuple[str, Image.Image, Image.Image | None]] = {}
    for m in doc.get("materials", ()):
        if "normalTexture" in m:
            if m["normalTexture"].get("scale", 1.0) <= 0:
                raise ValueError(f"{glb.name}: {m['name']} turns its normal map around with a negative scale")
            source, normal = picture(m["normalTexture"])
            paint = m.get("pbrMetallicRoughness", {}).get("baseColorTexture")
            albedo = picture(paint)[1] if paint else None
            if source not in found or (found[source][2] is None and albedo is not None):
                found[source] = (m["name"], normal, albedo)
    return list(found.values())


def check(glb: Path) -> tuple[Path, list[tuple[str, Relief]]]:
    return glb, [(name, measure(normal, albedo)) for name, normal, albedo in maps(glb)]


def target_glbs(names: list[str], kind: str) -> list[Path]:
    files: list[Path] = []
    for n in names:
        model_dir = AIRCRAFT / n / "model"
        if kind in ("all", "exterior"):
            files.append(model_dir / f"{n}_lod0.glb")
        if kind in ("all", "cockpit"):
            cockpit = model_dir / f"{n}_cockpit.glb"
            if cockpit.exists():
                files.append(cockpit)
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--aircraft", nargs="*")
    parser.add_argument("--kind", choices=("all", "exterior", "cockpit"), default="all")
    parser.add_argument("--glb", type=Path, nargs="*")
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    names = args.aircraft or sorted(p.name for p in AIRCRAFT.iterdir() if (p / "model" / f"{p.name}_lod0.glb").exists())
    files = args.glb or target_glbs(names, args.kind)
    bad = 0
    with ProcessPoolExecutor(args.jobs) as pool:
        for glb, found in pool.map(check, files):
            is_cockpit = glb.stem.endswith("_cockpit")
            name = glb.stem if is_cockpit else glb.stem.removesuffix("_lod0")
            if not found:
                if is_cockpit and name.removesuffix("_cockpit") in NO_NORMAL_COCKPITS:
                    print(f"skip {name:22} {'-':26} no normal map")
                else:
                    print(f"FAIL {name}: no material with a normal map")
                    bad += 1
            for material, r in found:
                values = " ".join(f"{k} {'none' if x is None else format(x, '+.2f')}{'' if k == 'curl' or clear(x) else '?'}"
                                  for k, x in (("curl", r.curl), ("u", r.u), ("v", r.v)))
                print(f"{'FAIL' if r.problems else 'ok  '} {name:22} {material:26} {values}  {'; '.join(r.problems)}".rstrip())
                bad += bool(r.problems)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
