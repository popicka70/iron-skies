#!/usr/bin/env python3
"""Measure the armoured windscreen geometry and over-the-nose sightline of each fighter.

Reads the shipped cockpit GLB (``ArmourPane`` mesh) and exterior LOD0 GLB with a minimal
GLB parser (numpy only), then reports per aircraft:

* the rake of the flat armoured pane (angle of its outward normal above the horizontal,
  i.e. the pane's lean from vertical) and its authored thickness, if modelled as a slab;
* the cockpit eye point used by ``Main.cs`` / ``FighterCockpit.cs``;
* the over-the-nose occlusion angle on the aircraft centreline (highest exterior
  vertex ahead of the windscreen as seen from the eye), and the same angle seen from an
  eye displaced by the armoured-glass lateral ray shift (``ArmoredWindscreenOptics``).

Research aid for ``docs/research/armored-windscreen-refraction.md``; it does not
modify any asset.

Usage: python3 tools/measure_windscreen_geometry.py [--json]

The glass table mirrors ArmoredWindscreenOptics.TryGetSpec; keep them in step.
"""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "game" / "assets" / "aircraft"

# Eye datums (x, y, z) in the aircraft visual frame (Godot: +Y up, -Z forward), mirrored
# from Main.cs UpdateCamera (hero cockpit branch) and FighterCockpit.cs.
EYES: dict[str, tuple[float, float, float]] = {
    "fw190-a8": (0.0, 0.720, 0.05),
    "fw190-d9": (0.0, 0.720, 0.05),
    "bf109-g6": (0.0, 0.720, 0.05),
    "bf109-k4": (0.0, 0.720, 0.05),
    "spitfire-mk9": (0.0, 0.720, 0.05),
    "spitfire-mk14": (0.0, 0.720, 0.05),
    "p51d-25": (0.0, 0.748, 0.10),
    "p47d-25": (0.0, 0.485, 0.16),
    "typhoon-1b": (0.0, 0.660, 0.27),
    "tempest-v": (0.0, 0.737, 0.18),
    "me262-a1a": (0.0, 0.747, 0.56),
    "p38j": (0.0, 0.74, -0.27),
    "bf110-g4": (0.0, 0.905, -1.040),
    "mosquito-fb6": (-0.238, 0.85, -0.905),
}

# Mirror of ArmoredWindscreenOptics.TryGetSpec: (glass m, glass n, outer ply m, outer ply n).
INCH = 0.0254
GLASS: dict[str, tuple[float, float, float, float]] = {
    "fw190-a8": (0.050, 1.52, 0.0, 1.0),
    "fw190-d9": (0.050, 1.52, 0.0, 1.0),
    "bf109-g6": (2.5 * INCH, 1.52, 0.25 * INCH, 1.49),
    "bf109-k4": (2.5 * INCH, 1.52, 0.25 * INCH, 1.49),
    "spitfire-mk9": (1.5 * INCH, 1.52, 0.0, 1.0),
    "spitfire-mk14": (1.5 * INCH, 1.52, 0.0, 1.0),
    "p51d-25": (1.5 * INCH, 1.52, 0.0, 1.0),
    "p47d-25": (1.5 * INCH, 1.52, 0.0, 1.0),
    "typhoon-1b": (1.5 * INCH, 1.52, 0.0, 1.0),
    "tempest-v": (1.75 * INCH, 1.52, 0.0, 1.0),
    "me262-a1a": (0.090, 1.52, 0.0, 1.0),
    "p38j": (1.5 * INCH, 1.52, 0.0, 1.0),
    "bf110-g4": (0.050, 1.52, 0.0, 1.0),
    "mosquito-fb6": (1.5 * INCH, 1.52, 0.0, 1.0),
}

COMPONENT = {5120: ("b", 1), 5121: ("B", 1), 5122: ("h", 2), 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}
NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def load_glb(path: Path) -> tuple[dict, bytes]:
    data = path.read_bytes()
    magic, _version, _length = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF":
        raise ValueError(f"{path} is not a GLB (git-lfs pointer?)")
    offset = 12
    doc: dict = {}
    binary = b""
    while offset < len(data):
        chunk_len, chunk_type = struct.unpack_from("<II", data, offset)
        chunk = data[offset + 8: offset + 8 + chunk_len]
        if chunk_type == 0x4E4F534A:
            doc = json.loads(chunk)
        elif chunk_type == 0x004E4942:
            binary = chunk
        offset += 8 + chunk_len
    return doc, binary


def read_accessor(doc: dict, binary: bytes, index: int) -> np.ndarray:
    acc = doc["accessors"][index]
    view = doc["bufferViews"][acc["bufferView"]]
    fmt, size = COMPONENT[acc["componentType"]]
    n = NCOMP[acc["type"]]
    start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
    stride = view.get("byteStride", size * n)
    dtype = np.dtype("<" + fmt)
    out = np.empty((acc["count"], n), dtype=np.float64)
    raw = np.frombuffer(binary, dtype=np.uint8)
    for i in range(acc["count"]):
        base = start + i * stride
        out[i] = np.frombuffer(raw[base: base + size * n].tobytes(), dtype=dtype)
    if acc.get("normalized"):
        out /= float(np.iinfo(dtype).max)
    return out


def node_matrix(node: dict) -> np.ndarray:
    if "matrix" in node:
        return np.array(node["matrix"], dtype=np.float64).reshape(4, 4).T
    t = np.array(node.get("translation", [0, 0, 0]), dtype=np.float64)
    x, y, z, w = node.get("rotation", [0, 0, 0, 1])
    r = np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ])
    s = np.array(node.get("scale", [1, 1, 1]), dtype=np.float64)
    m = np.eye(4)
    m[:3, :3] = r * s
    m[:3, 3] = t
    return m


def world_meshes(doc: dict, binary: bytes) -> dict[str, np.ndarray]:
    """Return {node name: world-space vertex array} for every mesh node."""
    out: dict[str, np.ndarray] = {}
    scene = doc["scenes"][doc.get("scene", 0)]

    def visit(idx: int, parent: np.ndarray) -> None:
        node = doc["nodes"][idx]
        m = parent @ node_matrix(node)
        if "mesh" in node:
            pts = []
            for prim in doc["meshes"][node["mesh"]]["primitives"]:
                pos = read_accessor(doc, binary, prim["attributes"]["POSITION"])
                pts.append(pos)
            p = np.vstack(pts)
            hom = np.hstack([p, np.ones((len(p), 1))]) @ m.T
            name = node.get("name", f"node{idx}")
            out[name] = np.vstack([out[name], hom[:, :3]]) if name in out else hom[:, :3]
        for child in node.get("children", []):
            visit(child, m)

    for root in scene["nodes"]:
        visit(root, np.eye(4))
    return out


def node_triangles(doc: dict, binary: bytes, name: str) -> np.ndarray | None:
    """World-space triangle soup (n, 3, 3) of the named mesh node, or None."""
    scene = doc["scenes"][doc.get("scene", 0)]
    found: list[np.ndarray] = []

    def visit(idx: int, parent: np.ndarray) -> None:
        node = doc["nodes"][idx]
        m = parent @ node_matrix(node)
        if node.get("name") == name and "mesh" in node:
            for prim in doc["meshes"][node["mesh"]]["primitives"]:
                pos = read_accessor(doc, binary, prim["attributes"]["POSITION"])
                pos = (np.hstack([pos, np.ones((len(pos), 1))]) @ m.T)[:, :3]
                if "indices" in prim:
                    idx_arr = read_accessor(doc, binary, prim["indices"]).astype(int).ravel()
                else:
                    idx_arr = np.arange(len(pos))
                found.append(pos[idx_arr[: len(idx_arr) // 3 * 3]].reshape(-1, 3, 3))
        for child in node.get("children", []):
            visit(child, m)

    for root in scene["nodes"]:
        visit(root, np.eye(4))
    return np.vstack(found) if found else None


def runtime_normal(tris: np.ndarray) -> np.ndarray:
    """Same fit as ArmoredWindscreenOptics.FitPane: forward-oriented, area-weighted face
    normals, then a second pass keeping faces within ~37 deg of the first estimate."""
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    n[n[:, 2] > 0] *= -1.0  # orient along forward (-Z)
    ref = n.sum(axis=0)
    ref /= np.linalg.norm(ref)
    area2 = np.linalg.norm(n, axis=1)
    keep = (area2 > 0) & ((n @ ref) >= 0.8 * area2)
    out = n[keep].sum(axis=0)
    return out / np.linalg.norm(out)


def pane_plane(points: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """Least-squares plane: (centroid, outward normal pointing forward -Z, thickness)."""
    c = points.mean(axis=0)
    _, s, vt = np.linalg.svd(points - c)
    normal = vt[2]
    if normal[2] > 0:  # make it point forward (-Z), away from the pilot
        normal = -normal
    dist = (points - c) @ normal
    return c, normal, float(dist.max() - dist.min())


def slab_shift(t: float, n: float, incidence: float) -> float:
    """Perpendicular lateral shift of a ray through a plane-parallel slab (metres)."""
    s = math.sin(incidence) / n
    c = math.sqrt(1.0 - s * s)
    return t * (math.sin(incidence) - math.cos(incidence) * s / c)


def spec_shift(aid: str, incidence: float) -> float:
    t, n, t2, n2 = GLASS[aid]
    return slab_shift(t, n, incidence) + (slab_shift(t2, n2, incidence) if t2 > 0 else 0.0)


def over_nose(exterior: dict[str, np.ndarray], eye: np.ndarray, pane_z: float,
              half_width: float = 0.06) -> tuple[float, float]:
    """Highest occluding exterior elevation (deg, negative = below horizon) ahead of the pane
    within a narrow centreline strip, and the distance to that point (m)."""
    best = -90.0
    dist = 0.0
    for name, pts in exterior.items():
        lname = name.lower()
        if any(k in lname for k in ("prop", "spinner", "blade", "disc", "canopy", "glass", "hood", "pilot")):
            continue
        mask = (np.abs(pts[:, 0] - eye[0]) < half_width) & (pts[:, 2] < pane_z - 0.05)
        if not mask.any():
            continue
        sel = pts[mask]
        horiz = eye[2] - sel[:, 2]
        elev = np.degrees(np.arctan2(sel[:, 1] - eye[1], horiz))
        i = int(np.argmax(elev))
        if elev[i] > best:
            best = float(elev[i])
            dist = float(math.hypot(horiz[i], sel[i, 1] - eye[1]))
    return best, dist


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", action="store_true", help="emit JSON rows")
    args = ap.parse_args()
    rows = []
    for aid, eye_t in EYES.items():
        cockpit = MODEL_DIR / aid / "model" / f"{aid}_cockpit.glb"
        lod0 = MODEL_DIR / aid / "model" / f"{aid}_lod0.glb"
        try:
            cdoc, cbin = load_glb(cockpit)
            cm = world_meshes(cdoc, cbin)
        except (OSError, ValueError) as exc:
            print(f"{aid}: {exc}", file=sys.stderr)
            continue
        pane = cm.get("ArmourPane")
        if pane is None:
            print(f"{aid}: no ArmourPane", file=sys.stderr)
            continue
        eye = np.array(eye_t)
        c, normal, thick = pane_plane(pane)
        tris = node_triangles(cdoc, cbin, "ArmourPane")
        if tris is not None:
            normal = runtime_normal(tris)
        # Rake: lean of the pane from vertical = elevation of its normal above horizontal.
        rake = math.degrees(math.asin(max(-1.0, min(1.0, normal[1]))))
        to_pane = c - eye
        dist_pane = float(np.linalg.norm(to_pane))
        lowest = pane[np.argmin(pane[:, 1])]
        level_inc = math.acos(max(-1.0, min(1.0, float(np.array([0.0, 0.0, -1.0]) @ normal))))
        row = {
            "id": aid,
            "glass_mm": round((GLASS[aid][0] + GLASS[aid][2]) * 1000.0, 1),
            "level_shift_mm": round(spec_shift(aid, level_inc) * 1000.0, 1),
            "pane_rake_from_vertical_deg": round(rake, 1),
            "pane_authored_thickness_mm": round(thick * 1000.0, 1),
            "pane_centre": [round(float(v), 3) for v in c],
            "pane_dist_m": round(dist_pane, 3),
            "pane_lowest_y": round(float(lowest[1]), 3),
        }
        try:
            edoc, ebin = load_glb(lod0)
            em = world_meshes(edoc, ebin)
            occ, occ_dist = over_nose(em, eye, float(pane[:, 2].min()))
            # Ray at the occlusion angle: incidence on the pane = angle between ray and normal.
            ray = np.array([0.0, math.sin(math.radians(occ)), -math.cos(math.radians(occ))])
            inc = math.acos(max(-1.0, min(1.0, float(ray @ normal))))
            d = spec_shift(aid, inc)
            # Shift direction: perpendicular to ray, in the incidence plane, toward the normal.
            perp = normal - (normal @ ray) * ray
            perp /= np.linalg.norm(perp)
            occ_shift, _ = over_nose(em, eye + perp * d, float(pane[:, 2].min()))
            row.update({
                "over_nose_deg": round(occ, 2),
                "cowl_edge_dist_m": round(occ_dist, 2),
                "incidence_deg": round(math.degrees(inc), 1),
                "shift_mm": round(d * 1000.0, 1),
                "over_nose_shifted_deg": round(occ_shift, 2),
                "gain_deg": round(occ - occ_shift, 2),
            })
        except (OSError, ValueError) as exc:
            print(f"{aid}: lod0 {exc}", file=sys.stderr)
        rows.append(row)
    if args.json:
        print(json.dumps(rows, indent=1))
        return 0
    hdr = ("id", "glass mm", "rake°", "level Δ mm", "pane m", "nose°", "edge m", "inc°", "Δ mm", "nose'°", "gain°")
    print(" | ".join(hdr))
    for r in rows:
        print(" | ".join(str(x) for x in (
            r["id"], r["glass_mm"], r["pane_rake_from_vertical_deg"], r["level_shift_mm"], r["pane_dist_m"],
            r.get("over_nose_deg"), r.get("cowl_edge_dist_m"), r.get("incidence_deg"), r.get("shift_mm"),
            r.get("over_nose_shifted_deg"), r.get("gain_deg"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
