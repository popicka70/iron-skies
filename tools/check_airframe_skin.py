#!/usr/bin/env python3
"""Find holes and inside-out skin on an aircraft's LOD0, seen the way the game draws it.

The runtime culls back faces of every ``airframe`` material, so a patch wound the wrong way is a hole
in the game even though Blender shows it. The model is drawn from six sides with a depth buffer:

* inside-out: the nearest airframe surface faces away from the viewer (glass counts as opaque, so
  the cockpit behind it is not judged);
* hole: background that is enclosed by the airframe outline (side view only; from above and ahead
  the gaps between wing, tail and nacelles are real).

    python3 tools/check_airframe_skin.py [--aircraft il2m3 ...] [--glb file.glb]

Exit 1 when an aircraft of ``LIMITS_CM2`` exceeds its limit. Spec 0119.
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np  # no Pillow: skin_closure.py imports this file inside Blender, whose Python has none

ROOT = Path(__file__).resolve().parents[1]
AIRCRAFT = ROOT / "game/assets/aircraft"
SCALE = 80  # pixels per metre
MIN_PATCH_CM2 = 80.0
LIMITS_CM2 = {a: 150.0 for a in ("la5fn", "yak3", "yak9", "il2m3", "pe2", "p39q", "yak1")}
# Closed by tools/blender/skin_closure.py: no patch at all.
LIMITS_CM2 |= dict.fromkeys((
    "b24j", "bf109-g6", "fw190-a8", "fw190-d9", "he111-h16", "hs129", "hurricane-mk2b", "i16", "il4", "ju52-3m",
    "ju87d", "lancaster-b1", "mosquito-fb6", "p47b", "p47d-25", "p51d-25", "tempest-v", "typhoon-1b",
    "wellington-bx", "a6m2", "a6m5", "he177", "d3a1", "g4m1", "mc202", "sm79", "cr42", "ki43",
), MIN_PATCH_CM2)
SKIP = ("Needle", "Cockpit", "Fallback", "Propeller", "Prop")
DTYPE = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}
VIEWS = {"above": (0, 2, 1, 1), "below": (0, 2, 1, -1), "port": (2, 1, 0, -1), "starboard": (2, 1, 0, 1),
         "front": (0, 1, 2, -1), "rear": (0, 1, 2, 1)}


def _local(node: dict) -> np.ndarray:
    if "matrix" in node:
        return np.array(node["matrix"], float).reshape(4, 4).T
    x, y, z, w = node.get("rotation", (0, 0, 0, 1))
    m = np.eye(4)
    m[:3, :3] = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                          [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                          [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) * node.get("scale", (1, 1, 1))
    m[:3, 3] = node.get("translation", (0, 0, 0))
    return m


def load(path: Path, skip: tuple[str, ...] = SKIP, skip_tree: tuple[str, ...] = (),
         glass: bool = True) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """World triangles, culled flag, node name per triangle; ``skip_tree`` also drops the children, ``glass=False`` what is clear."""
    raw = path.read_bytes()
    if raw[:4] != b"glTF":
        raise ValueError(f"{path} is not a GLB; if it is a Git LFS pointer, run `git lfs pull`")
    size = struct.unpack_from("<I", raw, 12)[0]
    gltf = json.loads(raw[20:20 + size])
    blob = raw[28 + size:]

    def accessor(i: int) -> np.ndarray:
        a = gltf["accessors"][i]
        v = gltf["bufferViews"][a["bufferView"]]
        n = WIDTH[a["type"]]
        return np.frombuffer(blob, DTYPE[a["componentType"]], a["count"] * n,
                             v.get("byteOffset", 0) + a.get("byteOffset", 0)).reshape(-1, n)

    tris, culled, names = [], [], []

    def visit(i: int, parent: np.ndarray) -> None:
        node = gltf["nodes"][i]
        world = parent @ _local(node)
        name = node.get("name", "")
        if any(s in name for s in skip_tree):
            return
        if "mesh" in node and not any(s in name for s in skip):
            for prim in gltf["meshes"][node["mesh"]]["primitives"]:
                mat = gltf["materials"][prim["material"]] if "material" in prim else {}
                if not glass and (mat.get("alphaMode") == "BLEND" or "glass" in mat.get("name", "").lower()):
                    continue
                v = accessor(prim["attributes"]["POSITION"]) @ world[:3, :3].T + world[:3, 3]
                t = v[accessor(prim["indices"]).reshape(-1, 3)]
                tris.append(t)
                culled.append(np.full(len(t), "airframe" in mat.get("name", "").lower()))
                names.append(np.full(len(t), name, dtype=object))
        for child in node.get("children", ()):
            visit(child, world)

    for r in gltf["scenes"][gltf.get("scene", 0)]["nodes"]:
        visit(r, np.eye(4))
    return np.concatenate(tris), np.concatenate(culled), np.concatenate(names)


def _core(mask: np.ndarray) -> np.ndarray:
    """Drop one-pixel slivers."""
    c = np.zeros_like(mask)
    c[1:-1, 1:-1] = mask[1:-1, 1:-1] & mask[:-2, 1:-1] & mask[2:, 1:-1] & mask[1:-1, :-2] & mask[1:-1, 2:]
    return c


def draw(tri: np.ndarray, view: str, scale: float = SCALE) -> tuple[np.ndarray, np.ndarray]:
    """Index of the nearest triangle per pixel (-1: none), and per triangle whether it faces the viewer."""
    ax, ay, az, sign = VIEWS[view]
    front = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])[:, az] * sign >= 0
    lo = tri.min((0, 1))
    hi = tri.max((0, 1))
    w, h = (int((hi[a] - lo[a]) * scale) + 12 for a in (ax, ay))
    px = np.stack([(tri[:, :, ax] - lo[ax]) * scale + 5, (tri[:, :, ay] - lo[ay]) * scale + 5], -1)
    depth = tri[:, :, az] * sign
    zbuf = np.full((h, w), -1e9)
    face = np.full((h, w), -1)
    for i, (a, b, c) in enumerate(px):
        d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-6:
            continue
        x0, y0 = np.floor(px[i].min(0)).astype(int)
        x1, y1 = np.ceil(px[i].max(0)).astype(int)
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
        u = ((b[1] - c[1]) * (gx - c[0]) + (c[0] - b[0]) * (gy - c[1])) / d
        v = ((c[1] - a[1]) * (gx - c[0]) + (a[0] - c[0]) * (gy - c[1])) / d
        z = u * depth[i, 0] + v * depth[i, 1] + (1 - u - v) * depth[i, 2]
        inside = (u >= 0) & (v >= 0) & (u + v <= 1)
        old = zbuf[gy, gx]
        ok = inside & (z > old + 1e-4)
        if front[i]:  # of two coincident surfaces the game draws the one that faces the viewer
            ok |= inside & (z > old - 1e-4) & ~front[face[gy, gx]]
        zbuf[gy[ok], gx[ok]] = z[ok]
        face[gy[ok], gx[ok]] = i
    return face, front


def _regions(mask: np.ndarray) -> np.ndarray:
    """Number (from 1) of the 4-connected region of every set pixel; 0 where the mask is not set."""
    label = np.zeros(mask.shape, int)
    parent = [0]

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for y, row in enumerate(mask):
        edges = np.flatnonzero(np.diff(np.concatenate(([0], row.astype(np.int8), [0]))))
        for x0, x1 in edges.reshape(-1, 2):
            touching = {root(i) for i in np.unique(label[y - 1, x0:x1]) if i} if y else set()
            own = min(touching, default=len(parent))
            if own == len(parent):
                parent.append(own)
            for i in touching:
                parent[i] = own
            label[y, x0:x1] = own
    return np.array([root(i) for i in range(len(parent))])[label]


def find_patches(tri: np.ndarray, culled: np.ndarray, names: np.ndarray, view: str, min_cm2: float = MIN_PATCH_CM2,
                 drawn: tuple[np.ndarray, np.ndarray] | None = None) -> list[tuple[str, float, str, np.ndarray, np.ndarray]]:
    """(kind, area cm2, where, triangles seen, box) for every patch of at least ``min_cm2``."""
    ax, ay, _, _ = VIEWS[view]
    face, front = drawn or draw(tri, view)
    lo = tri.min((0, 1))
    seen = face >= 0
    found: list[tuple[str, float, str, np.ndarray, np.ndarray]] = []

    def patches(mask: np.ndarray, kind: str) -> None:
        region = _regions(mask)
        for number in dict.fromkeys(region[_core(mask)].tolist()):
            blob = region == number
            area = blob.sum() / SCALE ** 2 * 1e4
            if area < min_cm2:
                continue
            ys, xs = np.nonzero(blob)
            faces = np.unique(face[ys, xs]) if kind != "hole" else np.empty(0, int)
            owner = "" if kind == "hole" else " " + ",".join(sorted(set(names[faces])))
            box = np.array([[xs.min(), xs.max()], [ys.min(), ys.max()]]) - 5.0
            box = box / SCALE + [[lo[ax]], [lo[ay]]]
            where = " ".join(f"{'xyz'[a]}[{p:.2f},{q:.2f}]" for a, (p, q) in zip((ax, ay), box))
            found.append((kind, area, where + owner, faces, box))

    patches(seen & culled[np.maximum(face, 0)] & ~front[np.maximum(face, 0)], "inside-out")
    if view == "port":
        background = _regions(~seen)
        # Gear, mast wire and tailplane can enclose real background; only gaps inside the hull count.
        hull = np.zeros_like(seen)
        body = np.array(["Fuselage" in n for n in names])
        hull |= seen & body[np.maximum(face, 0)]
        above = np.maximum.accumulate(hull, axis=0)
        below = np.maximum.accumulate(hull[::-1], axis=0)[::-1]
        patches(~seen & (background != background[0, 0]) & above & below, "hole")
    return found


def scan(job: tuple[str, str]) -> list[tuple[str, str, float, str]]:
    """(view, kind, area cm2, where) for every patch over MIN_PATCH_CM2."""
    path, view = job
    found = find_patches(*load(Path(path)), view)
    return sorted(((view, kind, area, where) for kind, area, where, *_ in found), key=lambda f: -f[2])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--aircraft", nargs="*", default=sorted(LIMITS_CM2))
    ap.add_argument("--all", action="store_true", help="the whole fleet (report only outside LIMITS_CM2)")
    ap.add_argument("--glb", type=Path, help="check one file instead")
    args = ap.parse_args()
    ids = sorted(p.parent.name for p in AIRCRAFT.glob("*/aircraft.json")) if args.all else args.aircraft
    files = {args.glb.stem: args.glb} if args.glb else {a: AIRCRAFT / a / "model" / f"{a}_lod0.glb" for a in ids}
    failed = False
    with ProcessPoolExecutor(8) as pool:
        results = list(pool.map(scan, [(str(f), v) for f in files.values() for v in VIEWS]))
    for i, name in enumerate(files):
        rows = [r for part in results[i * len(VIEWS):(i + 1) * len(VIEWS)] for r in part]
        over = [r for r in rows if r[2] > LIMITS_CM2.get(name, 1e9)]
        failed |= bool(over)
        print(f"{'FAIL' if over else 'ok  '} {name}: {len(rows)} patch(es) over {MIN_PATCH_CM2:.0f} cm2")
        for view, kind, area, where in rows[:8]:
            print(f"       {view:9s} {kind:10s} {area:6.0f} cm2  {where}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
