#!/usr/bin/env python3
"""Measure the armoured windscreen geometry and the gunsight boreline of each fighter.

Reads the shipped cockpit GLB and the exterior LOD0 GLB with a minimal GLB parser
(numpy only). For every aircraft with a modelled armoured windscreen
(``ArmoredWindscreenOptics.AircraftIds``) it reports two tables.

Exterior over-nose table:

* the rake of the flat armoured pane (``ArmourPane``), i.e. the elevation of its outward
  normal above the horizontal (the pane's lean from vertical), its glass thickness and the
  lateral ray shift for a level look;
* the over-the-nose occlusion angle on the aircraft centreline: the highest exterior
  vertex ahead of the windscreen as seen from the hero eye. Positive means the hull
  rises above the level 0 deg gunsight boreline. The same angle is also reported seen
  through the glass, from an eye displaced by the Snell's-law ray shift
  (``ArmoredWindscreenOptics``), together with the gain.

Boreline table:

* the hero pilot eye datum (``SpitfireCockpitMotionModel.GetHeroPilotEyeDatum``);
* roof headroom: clear distance straight up from the eye to the hood;
* reflector alignment: the ``ReflectorPane`` centroid height relative to the eye, and
  whether the level boreline passes through the reflector glass (so the collimated
  reticle is drawn at 0 deg);
* interior occluders: the nearest opaque interior part on the centreline below the boreline
  (top of the glare shield / crash pad / sight housing silhouette) and above it (frames),
  inside the windscreen. Part names come from the gate copy under ``build/cockpit_parts/``
  when it matches the shipped GLB;
* the ``ArmoredWindscreenOptics.ComputeEyeShift`` weight as the runtime evaluates it (0.10 m
  band outside the glass, ``FrameEdgeBlendOutsetM``) for the level boreline and for a -2 deg
  nose-down aim, plus how far inside the pane border each ray passes.

``--check`` exits 1 unless every fighter, seen through the glass, has the nose at least
1 deg below the boreline, both weights at 1, the level boreline on the reflector glass and
no opaque interior part on the centreline crosshair (+-0.75 deg). Interior parts inside the
reticle ring only (1.375 deg classic, 1.72 deg K-14 gyro) are printed as warnings.

This is a research aid for ``docs/research/armored-windscreen-refraction.md``; it does
not modify any asset.

Usage::

    python3 tools/measure_windscreen_geometry.py [--json] [--check] [--eye ID=X,Y,Z ...]

The glass table mirrors ``ArmoredWindscreenOptics.TryGetSpec``. The eye table mirrors
``SpitfireCockpitMotionModel.GetHeroPilotEyeDatum``, and
``tests/python/test_hero_eye_datum.py`` keeps the two in step.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import math
import struct
import sys
import tomllib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "game" / "assets" / "aircraft"
GATE_DIR = ROOT / "build" / "cockpit_parts"

# Hero pilot eye datums (x, y, z) in the aircraft visual frame (Godot: +Y up, -Z forward).
# Mirror of SpitfireCockpitMotionModel.GetHeroPilotEyeDatum, the single runtime source used
# by Main.cs, MultiplayerMain.cs, FighterCockpit.cs and the Spitfire/Tempest cockpits.
EYES: dict[str, tuple[float, float, float]] = {
    "fw190-a8": (0.0, 0.762, 0.05),
    "fw190-d9": (0.0, 0.783, 0.20),
    "bf109-f2": (0.0, 0.720, 0.05),
    "bf109-g6": (0.0, 0.720, 0.05),
    "bf109-k4": (0.0, 0.720, 0.05),
    "spitfire-mk9": (0.0, 0.731, 0.05),
    "me163-b1a": (0.0, 0.70, -0.88),
    "ho229-v3": (0.0, 0.90, -2.50),
    "hurricane-mk2b": (0.0, 0.920, 0.02),
    "yak9": (0.0, 0.720, 0.400),
    "yak1": (0.0, 0.720, 0.520),
    "il2m3": (0.0, 0.900, 0.740),
    "spitfire-mk2a": (0.0, 0.731, 0.05),
    "spitfire-mk14": (0.0, 0.680, -0.205),
    "p51d-25": (0.0, 0.595, -0.540),
    "p47b": (0.0, 1.015, 1.020),
    "p47d-25": (0.0, 0.305, 0.140),
    "typhoon-1b": (0.0, 0.660, -0.450),
    "tempest-v": (0.0, 0.737, -0.02),
    "me262-a1a": (0.0, 0.720, 0.44),
    "p38j": (0.0, 0.740, -0.080),
    "p39q": (0.0, 0.635, -0.160),
    "bf110-g4": (0.0, 0.905, -1.040),
    "ju87d": (0.0, 0.935, 0.450),
    "mosquito-fb6": (-0.238, 0.820, -0.905),
    "la5fn": (0.0, 0.785, 1.160),
    "la7": (0.0, 0.765, 1.080),
    "yak3": (0.0, 0.680, 0.295),
    "pe2": (0.0, 1.045, -2.080),
    "il4": (0.0, 1.380, -0.920),
    "tu2": (0.0, 0.855, -2.240),
    "hs129": (0.0, 0.735, -0.850),
    "mc202": (0.0, 0.855, 0.840),
    "a6m5": (0.0, 0.815, 0.560),
}

# Remaining 12 non-armoured/bomber/transport flyable aircraft from
# SpitfireCockpitMotionModel.GetHeroPilotEyeDatum.
NON_ARMORED_EYES: dict[str, tuple[float, float, float]] = {
    "ar234-b2": (0.0, 0.220, -3.500),
    "a20g": (0.0, 1.120, -1.900),
    "ju88-a4": (-0.220, 1.815, -2.080),
    "b25j": (-0.270, 1.135, -2.550),
    "b26b": (-0.270, 0.840, -3.170),
    "he111-h16": (-0.285, 0.715, -2.260),
    "c47": (-0.340, 1.220, -4.480),
    "b17g": (-0.420, 0.345, -2.250),
    "b24j": (-0.410, 1.080, -3.400),
    "lancaster-b1": (-0.340, 1.445, -3.860),
    "halifax-b3": (-0.300, 1.120, -4.300),
    "wellington-bx": (-0.310, 0.450, -5.920),
    "ju52-3m": (-0.310, 1.290, -2.160),
    "i16": (0.0, 0.765, 1.340),
    "po2": (0.0, 0.720, 0.140),
    "fokker-dr1": (0.0, 0.720, 0.730),
    "albatros-dva": (0.0, 0.775, 0.890),
    "nieuport-17": (0.0, 0.715, 0.450),
    "sopwith-triplane": (0.0, 0.675, 0.520),
    "sopwith-camel": (0.0, 0.770, 0.460),
    "a6m2": (0.0, 0.790, 0.320),
    "d3a1": (0.0, 0.765, 0.340),
    "g4m1": (-0.360, 1.360, -2.720),
    "ki43": (0.0, 0.835, 0.600),
    "sm79": (-0.200, 1.075, -1.040),
    "cr42": (0.0, 0.873, 1.560),
    "he177": (-0.280, 0.220, -6.980),
}
ALL_EYES: dict[str, tuple[float, float, float]] = {**EYES, **NON_ARMORED_EYES}

# Mirror of ArmoredWindscreenOptics.TryGetSpec: (glass m, glass n, outer ply m, outer ply n).
INCH = 0.0254
GLASS: dict[str, tuple[float, float, float, float]] = {
    "fw190-a8": (0.050, 1.52, 0.0, 1.0),
    "fw190-d9": (0.050, 1.52, 0.0, 1.0),
    "bf109-f2": (2.5 * INCH, 1.52, 0.25 * INCH, 1.49),
    "bf109-g6": (2.5 * INCH, 1.52, 0.25 * INCH, 1.49),
    "bf109-k4": (2.5 * INCH, 1.52, 0.25 * INCH, 1.49),
    "spitfire-mk9": (1.5 * INCH, 1.52, 0.0, 1.0),
    "hurricane-mk2b": (1.5 * INCH, 1.52, 0.0, 1.0),
    "yak9": (0.064, 1.52, 0.0, 1.0),
    "yak1": (0.064, 1.52, 0.0, 1.0),
    "il2m3": (0.064, 1.52, 0.0, 1.0),
    "spitfire-mk2a": (1.5 * INCH, 1.52, 0.0, 1.0),
    "spitfire-mk14": (1.5 * INCH, 1.52, 0.0, 1.0),
    "p51d-25": (1.5 * INCH, 1.52, 0.0, 1.0),
    "p47b": (1.5 * INCH, 1.52, 0.0, 1.0),
    "p47d-25": (1.5 * INCH, 1.52, 0.0, 1.0),
    "typhoon-1b": (1.5 * INCH, 1.52, 0.0, 1.0),
    "tempest-v": (1.75 * INCH, 1.52, 0.0, 1.0),
    "me262-a1a": (0.090, 1.52, 0.0, 1.0),
    "ho229-v3": (0.050, 1.52, 0.0, 1.0),
    "me163-b1a": (0.090, 1.52, 0.0, 1.0),
    "p38j": (1.5 * INCH, 1.52, 0.0, 1.0),
    "p39q": (1.5 * INCH, 1.52, 0.0, 1.0),
    "bf110-g4": (0.050, 1.52, 0.0, 1.0),
    "ju87d": (0.050, 1.52, 0.0, 1.0),
    "mosquito-fb6": (1.5 * INCH, 1.52, 0.0, 1.0),
    "la5fn": (0.055, 1.52, 0.0, 1.0),
    "la7": (0.055, 1.52, 0.0, 1.0),
    "yak3": (0.064, 1.52, 0.0, 1.0),
    "pe2": (0.055, 1.52, 0.0, 1.0),
    "il4": (0.055, 1.52, 0.0, 1.0),
    "tu2": (0.055, 1.52, 0.0, 1.0),
    "hs129": (0.075, 1.52, 0.0, 1.0),
    "mc202": (0.050, 1.52, 0.0, 1.0),
    "a6m5": (0.045, 1.52, 0.0, 1.0),
}

# ArmoredWindscreenOptics.DefaultEdgeBlendM and the runtime FrameEdgeBlendOutsetM
# (ArmoredWindscreenView: the fade lies entirely outside the glass).
EDGE_BLEND_M = 0.10
EDGE_BLEND_OUTSET_M = 0.5 * EDGE_BLEND_M
# Aim lines checked for the eye-shift weight and interior occluders (deg; negative = nose down).
AIM_DEG = (0.0, -2.0)
# Interior centreline scan from the boreline down to INTERIOR_SCAN_BELOW_DEG and up to
# INTERIOR_SCAN_ABOVE_DEG.
INTERIOR_SCAN_BELOW_DEG = -30.0
INTERIOR_SCAN_ABOVE_DEG = 10.0
INTERIOR_SCAN_STEP_DEG = 0.05
# Interior parts count as occluders up to this far beyond the armour pane plane (rebate channel).
REBATE_DEPTH_M = 0.03
# Reticle extents (cockpit_glass.gdshader): the classic stadia cross reaches 0.013 rad, the
# classic ring sits at 0.024 rad and the K-14 gyro diamonds (P-51D, Tempest) at 0.030 rad.
RETICLE_CROSS_DEG = math.degrees(0.013)
RETICLE_RING_DEG = {"p51d-25": math.degrees(0.030), "p47b": math.degrees(0.030), "p47d-25": math.degrees(0.030), "tempest-v": math.degrees(0.030)}
CLASSIC_RING_DEG = math.degrees(0.024)
# --check acceptance.
MAX_NOSE_THROUGH_GLASS_DEG = -1.0

COMPONENT = {5120: ("b", 1), 5121: ("B", 1), 5122: ("h", 2), 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}
NCOMP = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}
# Glazing drawn with the in-game glass shader (FighterCockpit material overrides) and
# shadow-only proxies: neither occludes the pilot's view.
SEE_THROUGH_NODES = ("ArmourPane", "ReflectorPane", "HoodPane", "QuarterPanes", "GaugeGlazing")
SHADOW_PROXY_PREFIX = "CabinShadow"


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
    count = acc["count"]
    if count == 0:
        return np.empty((0, n), dtype=np.float64)
    strided = np.ndarray((count, n), dtype=dtype, buffer=binary, offset=start, strides=(stride, size))
    out = strided.astype(np.float64)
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


def scene_nodes(doc: dict):
    """Yield (node, world matrix) for every node of the default scene, depth first."""
    scene = doc["scenes"][doc.get("scene", 0)]
    stack = [(idx, np.eye(4)) for idx in reversed(scene["nodes"])]
    while stack:
        idx, parent = stack.pop()
        node = doc["nodes"][idx]
        m = parent @ node_matrix(node)
        yield node, m
        for child in reversed(node.get("children", [])):
            stack.append((child, m))


def _transform(points: np.ndarray, m: np.ndarray) -> np.ndarray:
    return points @ m[:3, :3].T + m[:3, 3]


def world_meshes(doc: dict, binary: bytes) -> dict[str, np.ndarray]:
    """Return {node name: world-space vertex array} for every mesh node."""
    out: dict[str, np.ndarray] = {}
    for idx, (node, m) in enumerate(scene_nodes(doc)):
        if "mesh" not in node:
            continue
        pts = [read_accessor(doc, binary, prim["attributes"]["POSITION"])
               for prim in doc["meshes"][node["mesh"]]["primitives"]]
        p = _transform(np.vstack(pts), m)
        name = node.get("name", f"node{idx}")
        out[name] = np.vstack([out[name], p]) if name in out else p
    return out


class Primitive:
    """World-space triangle soup of one mesh primitive."""

    def __init__(self, node: str, tris: np.ndarray, blend: bool, part_ids: np.ndarray | None) -> None:
        self.node = node
        self.tris = tris
        self.blend = blend
        self.part_ids = part_ids


def primitives(doc: dict, binary: bytes) -> list[Primitive]:
    """Every triangle primitive of the default scene in world space, with its blend mode and
    (gate copies only) the per-triangle ``_PART_ID``."""
    out: list[Primitive] = []
    materials = doc.get("materials", [])
    for node, m in scene_nodes(doc):
        if "mesh" not in node:
            continue
        for prim in doc["meshes"][node["mesh"]]["primitives"]:
            if prim.get("mode", 4) != 4:
                continue
            pos = _transform(read_accessor(doc, binary, prim["attributes"]["POSITION"]), m)
            if "indices" in prim:
                idx = read_accessor(doc, binary, prim["indices"]).astype(np.int64).ravel()
            else:
                idx = np.arange(len(pos))
            idx = idx[: len(idx) // 3 * 3]
            tris = pos[idx].reshape(-1, 3, 3)
            mat = materials[prim["material"]] if "material" in prim else {}
            part_ids = None
            if "_PART_ID" in prim["attributes"]:
                ids = read_accessor(doc, binary, prim["attributes"]["_PART_ID"])[:, 0]
                part_ids = np.rint(ids[idx[0::3]]).astype(np.int64)
            out.append(Primitive(node.get("name", ""), tris, mat.get("alphaMode") == "BLEND", part_ids))
    return out


def node_triangles(doc: dict, binary: bytes, name: str) -> np.ndarray | None:
    """World-space triangle soup (n, 3, 3) of the named mesh node, or None."""
    found = [p.tris for p in primitives(doc, binary) if p.node == name]
    return np.vstack(found) if found else None


class TriangleSet:
    """Triangle soup prepared for Moller-Trumbore ray queries, with a label per triangle."""

    def __init__(self, tris: np.ndarray, labels: list[str]) -> None:
        self.v0 = tris[:, 0]
        self.e1 = tris[:, 1] - tris[:, 0]
        self.e2 = tris[:, 2] - tris[:, 0]
        self.labels = labels

    def __len__(self) -> int:
        return len(self.v0)

    def cast(self, origin: np.ndarray, direction: np.ndarray, t_max: float = math.inf) -> tuple[float, int]:
        """Nearest hit distance and triangle index along the ray, or (inf, -1)."""
        if len(self) == 0:
            return math.inf, -1
        p = np.cross(direction, self.e2)
        det = np.einsum("ij,ij->i", self.e1, p)
        ok = np.abs(det) > 1e-14
        inv = np.zeros_like(det)
        inv[ok] = 1.0 / det[ok]
        s = origin - self.v0
        u = np.einsum("ij,ij->i", s, p) * inv
        q = np.cross(s, self.e1)
        v = (q @ direction) * inv
        t = np.einsum("ij,ij->i", self.e2, q) * inv
        hit = ok & (u >= 0.0) & (v >= 0.0) & (u + v <= 1.0) & (t > 1e-6) & (t < t_max)
        if not hit.any():
            return math.inf, -1
        cand = np.flatnonzero(hit)
        i = int(cand[np.argmin(t[cand])])
        return float(t[i]), i


def triangle_set(prims: list[Primitive], names: dict[int, str] | None,
                 keep=lambda prim: True, tri_filter=None) -> TriangleSet:
    tris, labels = [], []
    for prim in prims:
        if not keep(prim):
            continue
        sel = np.ones(len(prim.tris), dtype=bool) if tri_filter is None else tri_filter(prim.tris)
        if not sel.any():
            continue
        tris.append(prim.tris[sel])
        if prim.part_ids is not None and names:
            labels.extend(names.get(int(i), prim.node) for i in prim.part_ids[sel])
        else:
            labels.extend([prim.node] * int(sel.sum()))
    return TriangleSet(np.vstack(tris) if tris else np.empty((0, 3, 3)), labels)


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


def fit_pane(tris: np.ndarray) -> dict:
    """Mirror of ArmoredWindscreenOptics.FitPane (forward -Z, lateral +X)."""
    normal = runtime_normal(tris)
    pts = tris.reshape(-1, 3)
    centroid = pts.mean(axis=0)
    lateral = np.array([1.0, 0.0, 0.0])
    axis_u = lateral - normal * float(lateral @ normal)
    axis_u /= np.linalg.norm(axis_u)
    axis_v = np.cross(axis_u, normal)
    d = pts - centroid
    du, dv, dn = d @ axis_u, d @ axis_v, d @ normal
    centre = (centroid + axis_u * 0.5 * (du.min() + du.max()) + axis_v * 0.5 * (dv.min() + dv.max())
              + normal * 0.5 * (dn.min() + dn.max()))
    return {"centre": centre, "normal": normal, "u": axis_u, "v": axis_v,
            "half_u": 0.5 * float(du.max() - du.min()), "half_v": 0.5 * float(dv.max() - dv.min())}


def _smoothstep(e0: float, e1: float, x: float) -> float:
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def eye_shift_weight(pane: dict, eye: np.ndarray, ray: np.ndarray, edge_blend: float = EDGE_BLEND_M,
                     outset: float = EDGE_BLEND_OUTSET_M) -> tuple[float, float]:
    """Mirror of ArmoredWindscreenOptics.ComputeEyeShift's weight as ArmoredWindscreenView calls
    it: (weight, metres the ray passes inside the pane border; negative = outside)."""
    cos_a = float(ray @ pane["normal"])
    if cos_a <= 1e-6:
        return 0.0, -math.inf
    dist = float((pane["centre"] - eye) @ pane["normal"]) / cos_a
    if dist <= 0.0:
        return 0.0, -math.inf
    hit = eye + ray * dist - pane["centre"]
    qu = abs(float(hit @ pane["u"])) - pane["half_u"]
    qv = abs(float(hit @ pane["v"])) - pane["half_v"]
    signed = math.hypot(max(qu, 0.0), max(qv, 0.0)) + min(max(qu, qv), 0.0)
    weight = 1.0 - _smoothstep(-0.5 * edge_blend, 0.5 * edge_blend, signed - outset)
    return weight, -signed


def pane_plane(points: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """Least-squares plane: (centroid, outward normal pointing forward -Z, thickness)."""
    c = points.mean(axis=0)
    _, _s, vt = np.linalg.svd(points - c)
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


def aim_ray(elevation_deg: float) -> np.ndarray:
    a = math.radians(elevation_deg)
    return np.array([0.0, math.sin(a), -math.cos(a)])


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


def gate_part_names(aid: str, shipped: Path) -> tuple[Path, dict[int, str]] | None:
    """The gate copy (with ``_PART_ID``) and its part registry, if it matches the shipped GLB."""
    gate = GATE_DIR / shipped.name
    sidecar = shipped.with_name(shipped.name.replace(".glb", "_parts.json"))
    if not gate.is_file() or not sidecar.is_file():
        return None
    sys.path.insert(0, str(ROOT / "tools"))
    from check_cockpit_parts import geometry_hash  # noqa: E402
    if geometry_hash(gate)[0] != geometry_hash(shipped)[0]:
        print(f"{aid}: {gate} is stale; interior parts reported by node", file=sys.stderr)
        return None
    parts = json.loads(sidecar.read_text(encoding="utf-8")).get("parts", {})
    return gate, {int(k): v for k, v in parts.items()}


def inside_pane_limit(pane: dict, eye: np.ndarray, ray: np.ndarray) -> float:
    """Ray length to the armour pane plane plus the rebate depth: interior parts beyond it sit
    under the exterior skin, which the over-nose table measures instead."""
    cos_a = float(ray @ pane["normal"])
    if cos_a <= 1e-6:
        return math.inf
    return float((pane["centre"] - eye) @ pane["normal"]) / cos_a + REBATE_DEPTH_M / cos_a


def interior_scan(occluders: TriangleSet, eye: np.ndarray, pane: dict, limit_deg: float) -> tuple:
    """Centreline scan from the level boreline toward ``limit_deg``: the first elevation blocked
    by opaque interior geometry inside the windscreen, the part and its distance, or Nones."""
    steps = int(round(abs(limit_deg) / INTERIOR_SCAN_STEP_DEG))
    sign = 1.0 if limit_deg > 0.0 else -1.0
    for k in range(steps + 1):
        elev = sign * k * INTERIOR_SCAN_STEP_DEG
        ray = aim_ray(elev)
        t, i = occluders.cast(eye, ray, inside_pane_limit(pane, eye, ray))
        if i >= 0:
            return round(elev, 2), occluders.labels[i], round(t, 3)
    return None, None, None


def _forward_z_clearance_mm(points: np.ndarray, armour_tris: np.ndarray) -> float | None:
    """Minimum forward (-Z) distance from ReflectorPane vertices to ArmourPane inner face (mm).

    Negative values indicate ReflectorPane penetrates forward through ArmourPane.
    """
    if not len(points) or not len(armour_tris):
        return None
    v0 = armour_tris[:, 0]
    e1 = armour_tris[:, 1] - v0
    e2 = armour_tris[:, 2] - v0
    direction = np.array((0.0, 0.0, -1.0), dtype=np.float64)
    p = np.cross(direction, e2)
    det = np.einsum("ij,ij->i", e1, p)
    ok = np.abs(det) > 1e-12
    inv = np.zeros_like(det)
    inv[ok] = 1.0 / det[ok]
    best = math.inf
    found = False
    for pt in points:
        s = pt - v0
        u = np.einsum("ij,ij->i", s, p) * inv
        q = np.cross(s, e1)
        v = (q @ direction) * inv
        t = np.einsum("ij,ij->i", e2, q) * inv
        hit = ok & (u >= 0.0) & (v >= 0.0) & (u + v <= 1.0) & (t > -1.0) & (t < 2.0)
        if hit.any():
            found = True
            best = min(best, float(t[hit].min()))
    return round(best * 1000.0, 1) if found else None


def _matches_any(name: str, patterns: list[str]) -> bool:
    lowered = name.lower()
    return any(fnmatch.fnmatch(lowered, pattern.lower()) for pattern in patterns)


def _count_intrusion_box_misses(
    eprims: list[Primitive],
    intrusion_pats: list[str],
    intrusion_box: dict | None,
    armour_pts: np.ndarray,
    eye: np.ndarray,
) -> int:
    """Count opaque intrusion_objects vertices inside the forward windscreen cabin pocket outside intrusion_box."""
    if not intrusion_box or not intrusion_pats or not len(armour_pts):
        return 0
    ab = np.column_stack([armour_pts[:, 0], -armour_pts[:, 2], armour_pts[:, 1]])
    arm_foot_y = float(ab[:, 1].max())
    arm_top_z = float(ab[:, 2].max())
    eye_z_b = float(eye[1])
    bmin = np.asarray(intrusion_box["min_m"], dtype=np.float64)
    bmax = np.asarray(intrusion_box["max_m"], dtype=np.float64)
    misses = 0
    for prim in eprims:
        if prim.blend or not _matches_any(prim.node, intrusion_pats):
            continue
        pts = prim.tris.reshape(-1, 3)
        pb = np.column_stack([pts[:, 0], -pts[:, 2], pts[:, 1]])
        in_x = (pb[:, 0] >= bmin[0] * 0.7) & (pb[:, 0] <= bmax[0] * 0.7)
        in_y = (pb[:, 1] > bmax[1]) & (pb[:, 1] < arm_foot_y - 0.01)
        in_z = (pb[:, 2] >= eye_z_b - 0.15) & (pb[:, 2] <= arm_top_z - 0.02)
        misses += int(np.count_nonzero(in_x & in_y & in_z))
    return misses


def measure(aid: str, eye_t: tuple[float, float, float]) -> dict | None:
    cockpit = MODEL_DIR / aid / "model" / f"{aid}_cockpit.glb"
    lod0 = MODEL_DIR / aid / "model" / f"{aid}_lod0.glb"
    try:
        cdoc, cbin = load_glb(cockpit)
    except (OSError, ValueError) as exc:
        print(f"{aid}: {exc}", file=sys.stderr)
        return None
    cprims = primitives(cdoc, cbin)
    pane_tris = [p.tris for p in cprims if p.node == "ArmourPane"]
    if not pane_tris:
        print(f"{aid}: no ArmourPane", file=sys.stderr)
        return None
    tris = np.vstack(pane_tris)
    pane_pts = tris.reshape(-1, 3)
    eye = np.array(eye_t, dtype=np.float64)
    c, _normal, thick = pane_plane(pane_pts)
    pane = fit_pane(tris)
    normal = pane["normal"]
    # Rake: lean of the pane from vertical = elevation of its normal above horizontal.
    rake = math.degrees(math.asin(max(-1.0, min(1.0, normal[1]))))
    level_inc = math.acos(max(-1.0, min(1.0, float(aim_ray(0.0) @ normal))))
    has_glass = aid in GLASS
    armour_set = TriangleSet(tris, ["ArmourPane"] * len(tris))
    t_armour_level, _ = armour_set.cast(eye, aim_ray(0.0))
    row: dict = {
        "id": aid,
        "armored_windscreen": has_glass,
        "eye": [round(v, 3) for v in eye_t],
        "glass_mm": round((GLASS[aid][0] + GLASS[aid][2]) * 1000.0, 1) if has_glass else 0.0,
        "level_shift_mm": round(spec_shift(aid, level_inc) * 1000.0, 1) if has_glass else 0.0,
        "pane_rake_from_vertical_deg": round(rake, 1),
        "pane_authored_thickness_mm": round(thick * 1000.0, 1),
        "pane_centre": [round(float(v), 3) for v in c],
        "pane_dist_m": round(float(np.linalg.norm(c - eye)), 3),
        "pane_lowest_y": round(float(pane_pts[:, 1].min()), 3),
        "armour_hit_level_m": round(t_armour_level, 3) if math.isfinite(t_armour_level) else None,
    }

    # ComputeEyeShift weight and border margin for the level boreline and a -2 deg aim.
    for elev in AIM_DEG:
        w, margin = eye_shift_weight(pane, eye, aim_ray(elev))
        key = "level" if elev == 0.0 else f"m{abs(elev):g}"
        row[f"weight_{key}"] = round(w, 4)
        row[f"pane_margin_{key}_mm"] = round(margin * 1000.0, 1) if math.isfinite(margin) else None

    # Reflector: centroid offset from the eye, level boreline through the glass, and ArmourPane clearance.
    refl = [p for p in cprims if p.node == "ReflectorPane"]
    if refl:
        rpts = np.vstack([p.tris.reshape(-1, 3) for p in refl])
        verts = np.unique(rpts, axis=0)
        rc = verts.mean(axis=0)
        reflector = TriangleSet(np.vstack([p.tris for p in refl]), ["ReflectorPane"] * sum(len(p.tris) for p in refl))
        row["reflector_dy_mm"] = round(float(rc[1] - eye[1]) * 1000.0, 1)
        row["reflector_dx_mm"] = round(float(rc[0] - eye[0]) * 1000.0, 1)
        row["reticle_on_glass"] = reflector.cast(eye, aim_ray(0.0))[1] >= 0
        row["reflector_armour_clearance_mm"] = _forward_z_clearance_mm(verts, tris) if has_glass else None
    else:
        row.update({
            "reflector_dy_mm": None,
            "reflector_dx_mm": None,
            "reticle_on_glass": False,
            "reflector_armour_clearance_mm": None,
        })

    # Interior occluders on the centreline (opaque, visible cockpit geometry only).
    gate = gate_part_names(aid, cockpit)
    iprims, names = cprims, None
    if gate is not None:
        gdoc, gbin = load_glb(gate[0])
        iprims, names = primitives(gdoc, gbin), gate[1]

    def opaque(prim: Primitive) -> bool:
        return not (prim.blend or prim.node in SEE_THROUGH_NODES
                    or prim.node.startswith(SHADOW_PROXY_PREFIX))

    def straddles_centreline(t: np.ndarray) -> np.ndarray:
        return (t[:, :, 0].min(axis=1) <= eye[0]) & (t[:, :, 0].max(axis=1) >= eye[0]) \
            & (t[:, :, 2].min(axis=1) < eye[2])

    occluders = triangle_set(iprims, names, opaque, straddles_centreline)
    for side, limit in (("below", INTERIOR_SCAN_BELOW_DEG), ("above", INTERIOR_SCAN_ABOVE_DEG)):
        elev, part, dist = interior_scan(occluders, eye, pane, limit)
        row.update({f"interior_{side}_deg": elev, f"interior_{side}_part": part,
                    f"interior_{side}_dist_m": dist})
    for elev in AIM_DEG:
        key = "level" if elev == 0.0 else f"m{abs(elev):g}"
        ray = aim_ray(elev)
        _t, i_hit = occluders.cast(eye, ray, inside_pane_limit(pane, eye, ray))
        row[f"interior_blocks_{key}"] = occluders.labels[i_hit] if i_hit >= 0 else None

    try:
        edoc, ebin = load_glb(lod0)
    except (OSError, ValueError) as exc:
        print(f"{aid}: lod0 {exc}", file=sys.stderr)
        return row
    em = world_meshes(edoc, ebin)
    eprims = primitives(edoc, ebin)

    # Roof headroom: straight up from the eye to any visible hood/canopy surface.
    def visible(prim: Primitive) -> bool:
        return not prim.node.startswith(SHADOW_PROXY_PREFIX)

    def above_eye(t: np.ndarray) -> np.ndarray:
        return (t[:, :, 0].min(axis=1) <= eye[0]) & (t[:, :, 0].max(axis=1) >= eye[0]) \
            & (t[:, :, 2].min(axis=1) <= eye[2]) & (t[:, :, 2].max(axis=1) >= eye[2]) \
            & (t[:, :, 1].max(axis=1) > eye[1])

    up = np.array([0.0, 1.0, 0.0])
    roof_c = triangle_set(cprims, None, visible, above_eye).cast(eye, up)[0]
    roof_e = triangle_set(eprims, None, visible, above_eye).cast(eye, up)[0]
    roof = min(roof_c, roof_e)
    row["roof_mm"] = round(roof * 1000.0, 1) if math.isfinite(roof) else None

    pane_z = float(pane_pts[:, 2].min())
    occ, occ_dist = over_nose(em, eye, pane_z)
    # Ray at the occlusion angle: incidence on the pane = angle between ray and normal.
    ray = aim_ray(occ)
    inc = math.acos(max(-1.0, min(1.0, float(ray @ normal))))
    if has_glass:
        d = spec_shift(aid, inc)
        # Shift direction: perpendicular to ray, in the incidence plane, toward the normal.
        perp = normal - (normal @ ray) * ray
        perp /= np.linalg.norm(perp)
        occ_shift, _ = over_nose(em, eye + perp * d, pane_z)
    else:
        d = 0.0
        occ_shift = occ
    row.update({
        "over_nose_deg": round(occ, 2),
        "cowl_edge_dist_m": round(occ_dist, 2),
        "incidence_deg": round(math.degrees(inc), 1),
        "shift_mm": round(d * 1000.0, 1),
        "over_nose_shifted_deg": round(occ_shift, 2),
        "gain_deg": round(occ - occ_shift, 2),
    })

    # Exterior 0° glazing hit, dual-pilot centerline gap, and runtime cutaway/intrusion checks.
    toml_path = ROOT / "art" / "aircraft" / aid / "cockpit_geometry.toml"
    cfg = tomllib.loads(toml_path.read_text(encoding="utf-8")) if toml_path.is_file() else {}
    canopy_pats = cfg.get("exterior", {}).get("canopy_objects", ["Canopy", "ExteriorGlass"])
    intrusion_pats = cfg.get("skin", {}).get("intrusion_objects", [])
    intrusion_box = cfg.get("skin", {}).get("intrusion_box")
    ext_glass = triangle_set(
        eprims, None, lambda prim: _matches_any(prim.node, canopy_pats) or prim.blend)
    ext_hull = triangle_set(
        eprims, None,
        lambda prim: not prim.blend and not any(
            k in prim.node.lower() for k in ("prop", "spinner", "blade", "disc", "glass", "pane", "pilot")
        ),
    )
    t_ext_glass, _ = ext_glass.cast(eye, aim_ray(0.0))
    row["exterior_glass_hit_level_m"] = round(t_ext_glass, 3) if math.isfinite(t_ext_glass) else None

    ctr_gap = False
    if abs(eye[0]) > 0.15:
        ceye = np.array([0.0, eye[1], eye[2]], dtype=np.float64)
        tc_eg, _ = ext_glass.cast(ceye, aim_ray(0.0))
        tc_eh, _ = ext_hull.cast(ceye, aim_ray(0.0))
        tc_arm, _ = armour_set.cast(ceye, aim_ray(0.0))
        if (not math.isfinite(tc_eg) and not math.isfinite(tc_eh)) or (
            not math.isfinite(tc_eg) and not math.isfinite(tc_arm)
        ):
            ctr_gap = True
    row["centerline_glass_gap"] = ctr_gap

    skin_blocks = False
    if intrusion_pats:
        intr_skin = triangle_set(
            eprims, None, lambda prim: not prim.blend and _matches_any(prim.node, intrusion_pats))
        origins = [eye]
        if abs(eye[0]) > 0.15:
            origins.append(np.array([0.0, eye[1], eye[2]], dtype=np.float64))
        for orig in origins:
            t_is, _ = intr_skin.cast(orig, aim_ray(0.0))
            if not math.isfinite(t_is):
                continue
            ta, _ = armour_set.cast(orig, aim_ray(0.0))
            te, _ = ext_glass.cast(orig, aim_ray(0.0))
            ref_d = ta if math.isfinite(ta) else te
            if (math.isfinite(ref_d) and t_is < ref_d - 0.002) or (not math.isfinite(ref_d) and t_is < 2.0):
                skin_blocks = True
                break
    row["exterior_skin_blocks_level"] = skin_blocks
    row["intrusion_box_misses_skin_count"] = _count_intrusion_box_misses(
        eprims, intrusion_pats, intrusion_box, pane_pts, eye)
    return row


def ring_deg(aid: str) -> float:
    return RETICLE_RING_DEG.get(aid, CLASSIC_RING_DEG)


def warnings(row: dict) -> list[str]:
    """Interior parts inside the reticle ring but clear of the crosshair: cosmetic."""
    out = []
    ring = ring_deg(row["id"])
    for side, sign in (("below", -1.0), ("above", 1.0)):
        elev = row.get(f"interior_{side}_deg")
        if elev is not None and RETICLE_CROSS_DEG < abs(elev) <= ring and elev * sign >= 0.0:
            out.append(f"{row.get(f'interior_{side}_part')} at {elev:+.2f} deg touches the reticle ring "
                       f"({ring:.2f} deg)")
    return out


def failures(row: dict) -> list[str]:
    out = []
    if row.get("armour_hit_level_m") is None:
        out.append("level 0 deg boreline misses interior ArmourPane")
    if row.get("exterior_glass_hit_level_m") is None:
        out.append("level 0 deg boreline misses exterior windscreen glass")
    if row.get("centerline_glass_gap"):
        out.append("unglazed centerline windscreen gap (89..91 deg)")
    if row.get("exterior_skin_blocks_level"):
        out.append("opaque exterior skin intrudes across level 0 deg windscreen sightline")
    if row.get("armored_windscreen", True):
        nose = row.get("over_nose_shifted_deg")
        if nose is None or nose > MAX_NOSE_THROUGH_GLASS_DEG:
            out.append(f"nose through glass {nose} deg > {MAX_NOSE_THROUGH_GLASS_DEG}")
        for key in ("weight_level", "weight_m2"):
            if row.get(key) != 1.0:
                out.append(f"{key} {row.get(key)} != 1")
        if not row.get("reticle_on_glass"):
            out.append("level boreline misses the ReflectorPane")
        refl_clr = row.get("reflector_armour_clearance_mm")
        if refl_clr is not None and refl_clr < -1.5:
            out.append(f"ReflectorPane penetrates ArmourPane ({-refl_clr:.1f} mm)")
        if row.get("interior_blocks_level"):
            out.append(f"level boreline hits {row['interior_blocks_level']}")
        # Looking down onto the sight's own collimator is expected; nothing opaque may sit on the
        # crosshair. Parts inside the ring only are reported by warnings().
        for side in ("below", "above"):
            elev = row.get(f"interior_{side}_deg")
            if elev is not None and abs(elev) <= RETICLE_CROSS_DEG:
                out.append(f"{row.get(f'interior_{side}_part')} at {elev:+.2f} deg sits on the crosshair "
                           f"(+-{RETICLE_CROSS_DEG:.2f} deg)")
    return out


def parse_eye(text: str) -> tuple[str, tuple[float, float, float]]:
    aid, _, xyz = text.partition("=")
    parts = [float(v) for v in xyz.split(",")]
    if aid not in ALL_EYES or len(parts) != 3:
        raise argparse.ArgumentTypeError(f"expected ID=X,Y,Z with ID in {', '.join(ALL_EYES)}")
    return aid, (parts[0], parts[1], parts[2])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--json", action="store_true", help="emit JSON rows")
    ap.add_argument("--check", action="store_true",
                    help="exit 1 unless every fighter passes the boreline acceptance (see module doc)")
    ap.add_argument("--all", action="store_true",
                    help="measure all 26 flyable aircraft (default: 14 armoured-windscreen fighters)")
    ap.add_argument("--eye", action="append", type=parse_eye, default=[], metavar="ID=X,Y,Z",
                    help="evaluate a candidate eye datum instead of the shipped one (repeatable)")
    ap.add_argument("aircraft", nargs="*", help="subset of aircraft ids (default: all 14 armoured fighters)")
    args = ap.parse_args()
    eyes = dict(ALL_EYES)
    eyes.update(dict(args.eye))
    ids = args.aircraft or (list(ALL_EYES) if args.all else list(EYES))
    unknown = [aid for aid in ids if aid not in eyes]
    if unknown:
        ap.error(f"unknown aircraft id(s): {', '.join(unknown)}")
    rows = [r for r in (measure(aid, eyes[aid]) for aid in ids) if r is not None]
    bad = {r["id"]: failures(r) for r in rows}
    notes = {r["id"]: warnings(r) for r in rows}
    if args.json:
        print(json.dumps(rows, indent=1))
    else:
        hdr = ("id", "glass mm", "rake°", "level Δ mm", "pane m", "nose°", "edge m", "inc°", "Δ mm",
               "nose'°", "gain°")
        print("Exterior over-nose (0° = level gunsight boreline; nose' = through the armour glass)")
        print(" | ".join(hdr))
        for r in rows:
            print(" | ".join(str(x) for x in (
                r["id"], r["glass_mm"], r["pane_rake_from_vertical_deg"], r["level_shift_mm"], r["pane_dist_m"],
                r.get("over_nose_deg"), r.get("cowl_edge_dist_m"), r.get("incidence_deg"), r.get("shift_mm"),
                r.get("over_nose_shifted_deg"), r.get("gain_deg"))))
        print()
        print("Boreline: eye, headroom, reflector, interior occluders, ComputeEyeShift weight (0° / -2°)")
        hdr = ("id", "eye x,y,z m", "roof mm", "refl Δy mm", "reticle", "interior below° (part)",
               "interior above° (part)", "margin 0° mm", "W 0°", "margin -2° mm", "W -2°", "check")
        print(" | ".join(hdr))
        for r in rows:
            interior = []
            for side in ("below", "above"):
                elev = r.get(f"interior_{side}_deg")
                interior.append(f"{elev} ({r.get(f'interior_{side}_part')})" if elev is not None else "clear")
            print(" | ".join(str(x) for x in (
                r["id"], ",".join(f"{v:g}" for v in r["eye"]), r.get("roof_mm"), r.get("reflector_dy_mm"),
                "on glass" if r.get("reticle_on_glass") else "MISSES", *interior,
                r.get("pane_margin_level_mm"), f"{r['weight_level']:.3f}", r.get("pane_margin_m2_mm"),
                f"{r['weight_m2']:.3f}",
                "FAIL" if bad[r["id"]] else ("ok, ring" if notes[r["id"]] else "ok"))))
        for aid, items in notes.items():
            for note in items:
                print(f"warning {aid}: {note}")
    if args.check:
        failed = {k: v for k, v in bad.items() if v}
        for aid, reasons in failed.items():
            for reason in reasons:
                print(f"FAIL {aid}: {reason}", file=sys.stderr)
        if failed or len(rows) != len(ids):
            return 1
        print(f"boreline check: {len(rows)}/{len(ids)} fighters pass", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
