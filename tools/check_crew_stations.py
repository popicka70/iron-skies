#!/usr/bin/env python3
"""Automated crew-station data & 3D interior GLB validator (ADR-0046 / Spec 0095).

MIT-licensed CI check (`LICENSE`). Runs purely with Python + NumPy (no Blender
required) across all 33 fleet aircraft under `game/assets/aircraft/<id>/`:

  1. Single-seat invariant: `ar234-b2` has zero `gunners.json` mounts and
     `bombing.json` `station.posture == "single-seat-lean"` (never leaves pilot).
  2. `gunners.json` & `crew.json` schema and arc checks: every mount's start
     azimuth/elevation lies within its firing arc and outside every `occlusion`
     cone (hard fail when `startAzimuthDeg` is set, `<id>_stations.glb` exists,
     or `--require-all` / `--strict-starts` is passed; warns on untouched legacy
     mounts pending per-aircraft Specs 0096-0108).
  3. Deep `<id>_stations.glb` validation (whenever present, or required for all
     14 multi-crew aircraft under `--require-all`):
       - File-size budget (<= 6.5 MB heavy, <= 4.5 MB medium, <= 2.5 MB small).
       - Canonical Spec 0095 hierarchy (`Station_<id>_Root`, `TurretYaw_<id>`,
         `TurretPitch_<id>`, `BarrelRecoil_<id>_<n>`, `MuzzleRef_<id>_<n>`,
         `EyeTrack_<id>`, `EyeAds_<id>`, plus `MagazineDrum_<id>` for drum feeds
         and `SightCombiner_<id>` for reflector/computing sights).
       - Dedicated bombardier & `crew.json` observer roots (`Station_<id>_Root`,
         `EyeTrack_<id>`).
       - Vectorized Möller–Trumbore raycast from `EyeTrack_<id>` and `EyeAds_<id>`
         along bore axis (`-Z` glTF) confirming NO opaque non-glass interior mesh
         blocks the center sightline within `0.05..2.0 m`.

Usage:
    python3 tools/check_crew_stations.py [--allow-missing-glbs] [--require-all]
    python3 tools/check_crew_stations.py --glb path/to/stations.glb
"""

from __future__ import annotations

import argparse
import json
import math
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
AIRCRAFT_REL = Path("game/assets/aircraft")

HEAVY_BOMBERS = frozenset({"b17g", "b24j", "he177", "lancaster-b1", "halifax-b3"})
MEDIUM_MULTICREW = frozenset({"b25j", "b26b", "wellington-bx", "he111-h16", "ju88-a4", "ju52-3m", "c47", "pe2", "tu2", "il4", "sm79"})
SMALL_MULTICREW = frozenset({"a20g", "bf110-g4", "mosquito-fb6"})
SHARED_COCKPIT_ONLY_MULTICREW = frozenset({"mosquito-fb6"})
MULTICREW_AIRCRAFT = HEAVY_BOMBERS | MEDIUM_MULTICREW | SMALL_MULTICREW

BUDGET_HEAVY_BYTES = int(6.5 * 1024 * 1024)
BUDGET_MEDIUM_BYTES = int(4.5 * 1024 * 1024)
BUDGET_SMALL_BYTES = int(2.5 * 1024 * 1024)

RAY_MIN_M = 0.05
RAY_MAX_M = 2.00

VALID_STATION_KINDS = frozenset({"pilot", "bombardier", "gunner", "observer"})
VALID_FEED_KINDS = frozenset({"belt", "drum"})
VALID_SIGHT_KINDS = frozenset({
    "ringandbead", "ring_and_bead",
    "spidersight", "spider_sight", "spider",
    "weathervanering", "weathervane_ring", "weathervane",
    "ironpost", "iron_post",
    "reflectorfixed", "reflector_fixed",
    "computinggyro", "computing_gyro",
})
REFLECTOR_SIGHT_KINDS = frozenset({"reflectorfixed", "reflector_fixed", "computinggyro", "computing_gyro"})

_COMP_DTYPE = {
    5120: np.int8,
    5121: np.uint8,
    5122: np.int16,
    5123: np.uint16,
    5125: np.uint32,
    5126: np.float32,
}
_TYPE_COUNT = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


# ---------------------------------------------------------------------------
# Angle, arc & occlusion math (matches GunnerSystem.cs)
# ---------------------------------------------------------------------------


def normalize_deg(deg: float) -> float:
    while deg > 180.0:
        deg -= 360.0
    while deg < -180.0:
        deg += 360.0
    return deg


def arc_contains(az_min: float, az_max: float, angle_deg: float, eps: float = 1e-4) -> bool:
    """Wrap-safe azimuth arc test supporting rear-wrapping arcs like [100, 260]."""
    span = (az_max - az_min) if az_min <= az_max else ((360.0 - az_min) + az_max)
    if span >= 359.999:
        return True
    half = 0.5 * span
    center = normalize_deg(az_min + half)
    return abs(normalize_deg(angle_deg - center)) <= half + eps


def default_mount_start_az_el(mount: dict[str, Any]) -> tuple[float, float, bool]:
    """Return `(start_az_deg, start_el_deg, is_explicit)` for a gunners.json mount."""
    az_min, az_max = float(mount["azimuth"][0]), float(mount["azimuth"][1])
    el_min, el_max = float(mount["elevation"][0]), float(mount["elevation"][1])
    explicit_az = "startAzimuthDeg" in mount and mount["startAzimuthDeg"] is not None
    explicit_el = "startElevationDeg" in mount and mount["startElevationDeg"] is not None
    if explicit_az:
        start_az = normalize_deg(float(mount["startAzimuthDeg"]))
    else:
        span = (az_max - az_min) if az_min <= az_max else ((360.0 - az_min) + az_max)
        start_az = 0.0 if span >= 359.999 else normalize_deg(az_min + 0.5 * span)
    if explicit_el:
        start_el = float(mount["startElevationDeg"])
    else:
        start_el = max(el_min, min(el_max, 0.0))
    return start_az, start_el, (explicit_az or explicit_el)


def az_el_to_body_dir(az_deg: float, el_deg: float) -> np.ndarray:
    """Sim Body unit vector (+X fwd, +Y right, +Z down) for (azDeg, elDeg)."""
    az, el = math.radians(az_deg), math.radians(el_deg)
    c = math.cos(el)
    return np.array([c * math.cos(az), c * math.sin(az), -math.sin(el)], dtype=np.float64)


def find_occluding_cone(body_dir: np.ndarray, occlusions: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Return first occlusion cone containing `body_dir`, or None if clear."""
    for cone in occlusions:
        cdir = np.array(cone["direction"], dtype=np.float64)
        clen = float(np.linalg.norm(cdir))
        if clen < 1e-9:
            continue
        dot = float(np.clip(np.dot(body_dir, cdir / clen), -1.0, 1.0))
        half_rad = math.radians(float(cone["halfAngle"]))
        if math.acos(dot) <= half_rad + 1e-6:
            return cone
    return None


def glb_size_budget_bytes(aircraft_id: str) -> int:
    if aircraft_id in HEAVY_BOMBERS:
        return BUDGET_HEAVY_BYTES
    if aircraft_id in MEDIUM_MULTICREW:
        return BUDGET_MEDIUM_BYTES
    return BUDGET_SMALL_BYTES


# ---------------------------------------------------------------------------
# Pure Python + NumPy glTF 2.0 GLB Scene & Raycast Engine
# ---------------------------------------------------------------------------


@dataclass
class OpaqueMeshChunk:
    node_idx: int
    node_name: str
    material_name: str
    tris: np.ndarray  # shape (M, 3, 3), float64 glTF world space


@dataclass
class GlbScene:
    path: Path
    nodes: list[dict[str, Any]]
    world_mats: dict[int, np.ndarray]
    parents: dict[int, int]
    name_to_indices: dict[str, list[int]]
    opaque_chunks: list[OpaqueMeshChunk]

    def first_node(self, name: str) -> int | None:
        idxs = self.name_to_indices.get(name)
        return idxs[0] if idxs else None

    def is_descendant(self, child_idx: int, ancestor_idx: int) -> bool:
        cur: int | None = child_idx
        while cur is not None:
            if cur == ancestor_idx:
                return True
            cur = self.parents.get(cur)
        return False

    def subtree_nodes(self, root_idx: int) -> set[int]:
        out: set[int] = set()
        stack = [root_idx]
        while stack:
            cur = stack.pop()
            if cur in out:
                continue
            out.add(cur)
            stack.extend(self.nodes[cur].get("children", []))
        return out


def _quat_to_mat4(q: list[float]) -> np.ndarray:
    x, y, z, w = q
    m = np.eye(4, dtype=np.float64)
    m[0, 0], m[0, 1], m[0, 2] = 1.0 - 2.0 * (y * y + z * z), 2.0 * (x * y - z * w), 2.0 * (x * z + y * w)
    m[1, 0], m[1, 1], m[1, 2] = 2.0 * (x * y + z * w), 1.0 - 2.0 * (x * x + z * z), 2.0 * (y * z - x * w)
    m[2, 0], m[2, 1], m[2, 2] = 2.0 * (x * z - y * w), 2.0 * (y * z + x * w), 1.0 - 2.0 * (x * x + y * y)
    return m


def _node_local_mat(node: dict[str, Any]) -> np.ndarray:
    if "matrix" in node:
        return np.array(node["matrix"], dtype=np.float64).reshape((4, 4)).T
    t = np.eye(4, dtype=np.float64)
    if "translation" in node:
        t[:3, 3] = node["translation"]
    r = _quat_to_mat4(node["rotation"]) if "rotation" in node else np.eye(4, dtype=np.float64)
    s = np.eye(4, dtype=np.float64)
    if "scale" in node:
        s[0, 0], s[1, 1], s[2, 2] = node["scale"]
    return t @ r @ s


def _material_is_transparent_glass(mat: dict[str, Any] | None) -> bool:
    """True ONLY when glTF material genuinely renders transparent (catches opaque glass bugs!)."""
    if mat is None:
        return False
    if str(mat.get("alphaMode", "OPAQUE")).upper() == "BLEND":
        return True
    pbr = mat.get("pbrMetallicRoughness") or {}
    bc = pbr.get("baseColorFactor")
    if isinstance(bc, list) and len(bc) >= 4 and float(bc[3]) < 0.5:
        return True
    return False


def load_glb_scene(glb_path: Path) -> GlbScene:
    """Parse a glTF 2.0 binary (.glb) file into world-space nodes and opaque triangles."""
    with glb_path.open("rb") as f:
        header = f.read(12)
        if len(header) < 12:
            raise ValueError(f"{glb_path}: truncated GLB header")
        magic, _version, _length = struct.unpack("<4sII", header)
        if magic != b"glTF":
            raise ValueError(f"{glb_path}: invalid GLB magic")
        json_len, json_type = struct.unpack("<II", f.read(8))
        if json_type != 0x4E4F534A:
            raise ValueError(f"{glb_path}: missing JSON chunk")
        gltf = json.loads(f.read(json_len))
        bin_blob = b""
        rem = f.read(8)
        if len(rem) == 8:
            bin_len, bin_type = struct.unpack("<II", rem)
            if bin_type == 0x004E4942:
                bin_blob = f.read(bin_len)

    nodes = gltf.get("nodes", [])
    meshes = gltf.get("meshes", [])
    materials = gltf.get("materials", [])
    accessors = gltf.get("accessors", [])
    views = gltf.get("bufferViews", [])

    def read_accessor(acc_idx: int) -> np.ndarray:
        acc = accessors[acc_idx]
        bv = views[acc["bufferView"]]
        dtype = _COMP_DTYPE[acc["componentType"]]
        ncomp = _TYPE_COUNT[acc["type"]]
        count = acc["count"]
        offset = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
        stride = bv.get("byteStride")
        item_bytes = np.dtype(dtype).itemsize * ncomp
        if stride and stride != item_bytes:
            raw = np.frombuffer(bin_blob, dtype=np.uint8, count=stride * count, offset=offset)
            raw = raw.reshape((count, stride))[:, :item_bytes]
            arr = np.frombuffer(raw.tobytes(), dtype=dtype)
        else:
            arr = np.frombuffer(bin_blob, dtype=dtype, count=count * ncomp, offset=offset)
        return arr.reshape((count, ncomp)) if ncomp > 1 else arr

    world_mats: dict[int, np.ndarray] = {}
    parents: dict[int, int] = {}
    name_to_indices: dict[str, list[int]] = {}

    def walk(node_idx: int, parent_mat: np.ndarray, parent_idx: int | None) -> None:
        node = nodes[node_idx]
        if parent_idx is not None:
            parents[node_idx] = parent_idx
        name = node.get("name", "")
        if name:
            name_to_indices.setdefault(name, []).append(node_idx)
        mat = parent_mat @ _node_local_mat(node)
        world_mats[node_idx] = mat
        for child in node.get("children", []):
            walk(child, mat, node_idx)

    scenes = gltf.get("scenes", [])
    scene_idx = gltf.get("scene", 0)
    roots = scenes[scene_idx].get("nodes", []) if scenes else list(range(len(nodes)))
    for r in roots:
        walk(r, np.eye(4, dtype=np.float64), None)

    opaque_chunks: list[OpaqueMeshChunk] = []
    for n_idx, node in enumerate(nodes):
        if "mesh" not in node or n_idx not in world_mats:
            continue
        wm = world_mats[n_idx]
        rot, trans = wm[:3, :3], wm[:3, 3]
        mesh = meshes[node["mesh"]]
        n_name = node.get("name", f"node_{n_idx}")
        for prim in mesh.get("primitives", []):
            if prim.get("mode", 4) != 4:
                continue
            mat_idx = prim.get("material")
            mat_dict = materials[mat_idx] if (mat_idx is not None and mat_idx < len(materials)) else None
            if _material_is_transparent_glass(mat_dict):
                continue
            pos_acc = prim.get("attributes", {}).get("POSITION")
            if pos_acc is None:
                continue
            pts_local = read_accessor(pos_acc).astype(np.float64, copy=False)
            pts_w = pts_local @ rot.T + trans
            idx_acc = prim.get("indices")
            if idx_acc is not None:
                indices = read_accessor(idx_acc).astype(np.int64, copy=False)
                n_tris = (len(indices) // 3) * 3
                if n_tris == 0:
                    continue
                tris = pts_w[indices[:n_tris].reshape((-1, 3))]
            else:
                n_tris = (len(pts_w) // 3) * 3
                if n_tris == 0:
                    continue
                tris = pts_w[:n_tris].reshape((-1, 3, 3))
            mat_name = mat_dict.get("name", "<default>") if mat_dict else "<default>"
            opaque_chunks.append(OpaqueMeshChunk(n_idx, n_name, mat_name, tris))

    return GlbScene(glb_path, nodes, world_mats, parents, name_to_indices, opaque_chunks)


def raycast_triangles_closest(
    origin: np.ndarray,
    direction: np.ndarray,
    tris: np.ndarray,
    t_min: float = RAY_MIN_M,
    t_max: float = RAY_MAX_M,
) -> float | None:
    """Vectorized double-sided Möller–Trumbore ray-triangle hit distance in [t_min, t_max]."""
    if len(tris) == 0:
        return None
    v0 = tris[:, 0, :]
    e1 = tris[:, 1, :] - v0
    e2 = tris[:, 2, :] - v0
    pvec = np.cross(direction, e2)
    det = np.einsum("ij,ij->i", e1, pvec)
    valid = np.abs(det) > 1e-10
    if not np.any(valid):
        return None
    inv_det = np.zeros_like(det)
    inv_det[valid] = 1.0 / det[valid]
    tvec = origin - v0
    u = np.einsum("ij,ij->i", tvec, pvec) * inv_det
    mask = valid & (u >= -1e-6) & (u <= 1.0 + 1e-6)
    if not np.any(mask):
        return None
    qvec = np.cross(tvec[mask], e1[mask])
    v = np.einsum("ij,j->i", qvec, direction) * inv_det[mask]
    m2 = (v >= -1e-6) & (u[mask] + v <= 1.0 + 1e-6)
    if not np.any(m2):
        return None
    t = np.einsum("ij,ij->i", e2[mask][m2], qvec[m2]) * inv_det[mask][m2]
    in_range = (t >= t_min) & (t <= t_max)
    if not np.any(in_range):
        return None
    return float(np.min(t[in_range]))


def check_eye_sightline(
    scene: GlbScene,
    root_idx: int,
    eye_idx: int,
    t_min: float = RAY_MIN_M,
    t_max: float = RAY_MAX_M,
) -> tuple[bool, str]:
    """Raycast from `eye_idx` along glTF local `-Z` against opaque meshes in `root_idx`."""
    wm = scene.world_mats[eye_idx]
    origin = wm[:3, 3]
    fwd = -wm[:3, 2]
    flen = float(np.linalg.norm(fwd))
    if flen < 1e-9:
        return False, "degenerate eye transform"
    direction = fwd / flen
    subtree = scene.subtree_nodes(root_idx)
    best_t: float | None = None
    best_info = ""
    for chunk in scene.opaque_chunks:
        if chunk.node_idx not in subtree:
            continue
        hit_t = raycast_triangles_closest(origin, direction, chunk.tris, t_min, t_max)
        if hit_t is not None and (best_t is None or hit_t < best_t):
            best_t = hit_t
            best_info = f"node '{chunk.node_name}' (mat '{chunk.material_name}') at {hit_t:.3f} m"
    if best_t is not None:
        return False, best_info
    return True, "clear"


# ---------------------------------------------------------------------------
# Per-aircraft & standalone GLB validation
# ---------------------------------------------------------------------------


def _has_dedicated_bombardier(bombing: dict[str, Any] | None) -> bool:
    if not isinstance(bombing, dict):
        return False
    station = bombing.get("station")
    if not isinstance(station, dict):
        return False
    posture = str(station.get("posture", "pilot")).strip().lower()
    if posture in ("pilot", "single-seat-lean"):
        return False
    sight = str(bombing.get("sight", "None")).strip()
    return sight not in ("", "None", "ReflectorDive")


def _validate_crew_json(aid: str, crew_data: dict[str, Any]) -> tuple[list[str], list[str]]:
    """Validate optional `crew.json`; returns `(errors, non_pilot_station_ids)`."""
    errors: list[str] = []
    stations = crew_data.get("stations")
    if not isinstance(stations, list):
        return [f"{aid}: crew.json must contain a 'stations' list"], []
    seen_ids: set[str] = set()
    extra_ids: list[str] = []
    for idx, st in enumerate(stations):
        if not isinstance(st, dict):
            errors.append(f"{aid}: crew.json stations[{idx}] must be an object")
            continue
        sid = str(st.get("id", "")).strip()
        kind = str(st.get("kind", "")).strip().lower()
        if not sid:
            errors.append(f"{aid}: crew.json stations[{idx}] missing 'id'")
            continue
        if sid in seen_ids:
            errors.append(f"{aid}: crew.json duplicate station id '{sid}'")
        seen_ids.add(sid)
        if kind not in VALID_STATION_KINDS:
            errors.append(f"{aid}: crew.json station '{sid}' invalid kind '{st.get('kind')}'")
        pos = st.get("planformNormPos")
        if pos is not None and (not isinstance(pos, list) or len(pos) != 2 or not all(isinstance(v, (int, float)) for v in pos)):
            errors.append(f"{aid}: crew.json station '{sid}' invalid planformNormPos {pos!r}")
        eye = st.get("eyeBody")
        if eye is not None and (not isinstance(eye, list) or len(eye) != 3 or not all(isinstance(v, (int, float)) for v in eye)):
            errors.append(f"{aid}: crew.json station '{sid}' invalid eyeBody {eye!r}")
        if kind in ("observer", "bombardier") and not bool(st.get("usesSharedCockpit", False)):
            extra_ids.append(sid)
    return errors, extra_ids


def _validate_gunner_mount_data(
    aid: str,
    mount: dict[str, Any],
    strict_occluded_start: bool,
) -> tuple[list[str], list[str]]:
    """Validate one gunners.json mount entry; returns `(errors, warnings)`."""
    errors: list[str] = []
    warnings: list[str] = []
    mname = str(mount.get("name", "")).strip()
    if not mname:
        return [f"{aid}: gunners.json mount missing 'name'"], []
    az = mount.get("azimuth")
    el = mount.get("elevation")
    if not isinstance(az, list) or len(az) != 2 or not isinstance(el, list) or len(el) != 2:
        return [f"{aid}: mount '{mname}' missing valid azimuth/elevation bounds"], []
    az_min, az_max = float(az[0]), float(az[1])
    el_min, el_max = float(el[0]), float(el[1])
    if el_min >= el_max:
        errors.append(f"{aid}: mount '{mname}' empty elevation range {el}")
    count = int(mount.get("count", 1))
    if count < 1:
        errors.append(f"{aid}: mount '{mname}' count {count} < 1")

    # Optional Spec 0095 fields
    feed_kind = mount.get("feedKind")
    if feed_kind is not None:
        fk = str(feed_kind).strip().lower()
        if fk not in VALID_FEED_KINDS:
            errors.append(f"{aid}: mount '{mname}' invalid feedKind '{feed_kind}'")
        elif fk == "drum":
            cap = mount.get("magazineCapacity")
            if cap is not None and int(cap) <= 0:
                errors.append(f"{aid}: mount '{mname}' drum magazineCapacity must be > 0")
            rd = mount.get("reloadDurationSec")
            if rd is not None and float(rd) <= 0.0:
                errors.append(f"{aid}: mount '{mname}' drum reloadDurationSec must be > 0")

    sight_kind = mount.get("sightKind")
    if sight_kind is not None and str(sight_kind).strip().lower() not in VALID_SIGHT_KINDS:
        errors.append(f"{aid}: mount '{mname}' invalid sightKind '{sight_kind}'")

    cam = mount.get("profileCamMinElDeg")
    if cam is not None:
        if not isinstance(cam, list) or len(cam) != 36 or not all(isinstance(v, (int, float)) and -90.0 <= float(v) <= 90.0 for v in cam):
            errors.append(f"{aid}: mount '{mname}' profileCamMinElDeg must be 36 values in [-90, 90]")

    ppos = mount.get("planformNormPos")
    if ppos is not None and (not isinstance(ppos, list) or len(ppos) != 2 or not all(isinstance(v, (int, float)) for v in ppos)):
        errors.append(f"{aid}: mount '{mname}' invalid planformNormPos {ppos!r}")

    # Start aim arc & occlusion check
    start_az, start_el, is_explicit = default_mount_start_az_el(mount)
    if not arc_contains(az_min, az_max, start_az):
        errors.append(f"{aid}: mount '{mname}' startAzimuthDeg={start_az:.1f} outside azimuth arc {az}")
    if not (el_min - 1e-4 <= start_el <= el_max + 1e-4):
        errors.append(f"{aid}: mount '{mname}' startElevationDeg={start_el:.1f} outside elevation arc {el}")
    occ_cone = find_occluding_cone(az_el_to_body_dir(start_az, start_el), mount.get("occlusion") or [])
    if occ_cone is not None:
        msg = (
            f"{aid}: mount '{mname}' start aim ({start_az:.1f}°, {start_el:.1f}°) "
            f"lies inside occlusion cone dir={occ_cone['direction']} halfAngle={occ_cone['halfAngle']}°"
        )
        if strict_occluded_start or is_explicit:
            errors.append(msg)
        else:
            warnings.append(f"{msg} (legacy pre-spec default; set explicit startAzimuthDeg when station lands)")
    return errors, warnings


def validate_stations_glb(
    aid: str,
    glb_path: Path,
    mounts: list[dict[str, Any]],
    *,
    has_bombardier: bool = False,
    observer_ids: list[str] | None = None,
    budget_bytes: int | None = None,
) -> list[str]:
    """Validate node hierarchy, size budget, and sightline raycasts of a `<id>_stations.glb`."""
    errors: list[str] = []
    size_bytes = glb_path.stat().st_size
    cap = glb_size_budget_bytes(aid) if budget_bytes is None else budget_bytes
    if size_bytes > cap:
        errors.append(f"{aid}: {glb_path.name} is {size_bytes / (1024 * 1024):.2f} MB > budget {cap / (1024 * 1024):.1f} MB")

    try:
        scene = load_glb_scene(glb_path)
    except Exception as exc:
        return errors + [f"{aid}: failed to parse {glb_path.name}: {exc}"]

    # Validate every gun mount
    for m in mounts:
        mid = str(m["name"]).strip()
        count = max(1, int(m.get("count", 1)))
        root_idx = scene.first_node(f"Station_{mid}_Root")
        yaw_idx = scene.first_node(f"TurretYaw_{mid}")
        pitch_idx = scene.first_node(f"TurretPitch_{mid}")
        eye_tr_idx = scene.first_node(f"EyeTrack_{mid}")
        eye_ads_idx = scene.first_node(f"EyeAds_{mid}")

        for label, idx in (
            (f"Station_{mid}_Root", root_idx),
            (f"TurretYaw_{mid}", yaw_idx),
            (f"TurretPitch_{mid}", pitch_idx),
            (f"EyeTrack_{mid}", eye_tr_idx),
            (f"EyeAds_{mid}", eye_ads_idx),
        ):
            if idx is None:
                errors.append(f"{aid}: {glb_path.name} missing required node '{label}'")

        if root_idx is not None and yaw_idx is not None and not scene.is_descendant(yaw_idx, root_idx):
            errors.append(f"{aid}: 'TurretYaw_{mid}' is not a descendant of 'Station_{mid}_Root'")
        if yaw_idx is not None and pitch_idx is not None and not scene.is_descendant(pitch_idx, yaw_idx):
            errors.append(f"{aid}: 'TurretPitch_{mid}' is not a descendant of 'TurretYaw_{mid}'")

        for b_idx in range(count):
            rec_name = f"BarrelRecoil_{mid}_{b_idx}"
            muz_name = f"MuzzleRef_{mid}_{b_idx}"
            rec_idx = scene.first_node(rec_name)
            muz_idx = scene.first_node(muz_name)
            if rec_idx is None:
                errors.append(f"{aid}: {glb_path.name} missing required node '{rec_name}'")
            elif pitch_idx is not None and not scene.is_descendant(rec_idx, pitch_idx):
                errors.append(f"{aid}: '{rec_name}' is not a descendant of 'TurretPitch_{mid}'")
            if muz_idx is None:
                errors.append(f"{aid}: {glb_path.name} missing required node '{muz_name}'")
            elif pitch_idx is not None and not scene.is_descendant(muz_idx, pitch_idx):
                errors.append(f"{aid}: '{muz_name}' is not a descendant of 'TurretPitch_{mid}'")

        if str(m.get("feedKind", "belt")).strip().lower() == "drum":
            if scene.first_node(f"MagazineDrum_{mid}") is None:
                errors.append(f"{aid}: drum mount '{mid}' missing required node 'MagazineDrum_{mid}'")

        sight_k = str(m.get("sightKind", "")).strip().lower()
        needs_combiner = (sight_k in REFLECTOR_SIGHT_KINDS) or bool(m.get("computingSight", False))
        if needs_combiner:
            comb_idx = scene.first_node(f"SightCombiner_{mid}")
            if comb_idx is None:
                errors.append(f"{aid}: reflector/gyro mount '{mid}' missing required node 'SightCombiner_{mid}'")
            elif "mesh" not in scene.nodes[comb_idx]:
                errors.append(f"{aid}: 'SightCombiner_{mid}' has no mesh primitive")

        if root_idx is not None:
            for eye_name, e_idx in ((f"EyeTrack_{mid}", eye_tr_idx), (f"EyeAds_{mid}", eye_ads_idx)):
                if e_idx is not None:
                    ok, info = check_eye_sightline(scene, root_idx, e_idx)
                    if not ok:
                        errors.append(f"{aid}: '{eye_name}' sightline blocked by {info}")

    # Dedicated bombardier & non-gun observer stations
    non_gun_ids: list[str] = []
    if has_bombardier:
        non_gun_ids.append("bombardier")
    for oid in observer_ids or []:
        if oid not in non_gun_ids:
            non_gun_ids.append(oid)

    for sid in non_gun_ids:
        root_idx = scene.first_node(f"Station_{sid}_Root")
        eye_tr_idx = scene.first_node(f"EyeTrack_{sid}")
        if root_idx is None:
            errors.append(f"{aid}: {glb_path.name} missing required station node 'Station_{sid}_Root'")
        if eye_tr_idx is None:
            errors.append(f"{aid}: {glb_path.name} missing required eye node 'EyeTrack_{sid}'")
        if root_idx is not None and eye_tr_idx is not None:
            ok, info = check_eye_sightline(scene, root_idx, eye_tr_idx)
            if not ok:
                errors.append(f"{aid}: 'EyeTrack_{sid}' sightline blocked by {info}")
        eye_ads_idx = scene.first_node(f"EyeAds_{sid}")
        if root_idx is not None and eye_ads_idx is not None:
            ok, info = check_eye_sightline(scene, root_idx, eye_ads_idx)
            if not ok:
                errors.append(f"{aid}: 'EyeAds_{sid}' sightline blocked by {info}")

    return errors


def validate_standalone_glb(glb_path: Path) -> list[str]:
    """Validate every `Station_<id>_Root` found inside a standalone showcase/test GLB."""
    try:
        scene = load_glb_scene(glb_path)
    except Exception as exc:
        return [f"{glb_path}: failed to parse GLB: {exc}"]
    roots = [
        (name[len("Station_"):-len("_Root")], idxs[0])
        for name, idxs in scene.name_to_indices.items()
        if name.startswith("Station_") and name.endswith("_Root")
    ]
    if not roots:
        return [f"{glb_path}: contains zero Station_<id>_Root nodes"]
    errors: list[str] = []
    for sid, root_idx in sorted(roots):
        eye_tr = scene.first_node(f"EyeTrack_{sid}")
        if eye_tr is None:
            errors.append(f"{glb_path.name}: station '{sid}' missing EyeTrack_{sid}")
        else:
            ok, info = check_eye_sightline(scene, root_idx, eye_tr)
            if not ok:
                errors.append(f"{glb_path.name}: EyeTrack_{sid} blocked by {info}")
        eye_ads = scene.first_node(f"EyeAds_{sid}")
        if eye_ads is not None:
            ok, info = check_eye_sightline(scene, root_idx, eye_ads)
            if not ok:
                errors.append(f"{glb_path.name}: EyeAds_{sid} blocked by {info}")
    return errors


def check_aircraft_dir(
    aircraft_dir: Path,
    *,
    require_all: bool = False,
    strict_starts: bool = False,
) -> tuple[list[str], list[str], bool]:
    """Validate one aircraft directory; returns `(errors, warnings, validated_glb)`."""
    aid = aircraft_dir.name
    errors: list[str] = []
    warnings: list[str] = []

    gunners_path = aircraft_dir / "gunners.json"
    bombing_path = aircraft_dir / "bombing.json"
    crew_path = aircraft_dir / "crew.json"
    glb_path = aircraft_dir / "model" / f"{aid}_stations.glb"

    mounts: list[dict[str, Any]] = []
    if gunners_path.exists():
        gdata = json.loads(gunners_path.read_text(encoding="utf-8"))
        mounts = gdata.get("mounts", []) if isinstance(gdata, dict) else gdata

    bombing: dict[str, Any] | None = None
    if bombing_path.exists():
        bombing = json.loads(bombing_path.read_text(encoding="utf-8"))

    # Rule 1: Ar 234 B-2 strict single-seat lean invariant
    if aid == "ar234-b2":
        if gunners_path.exists() and len(mounts) > 0:
            errors.append("ar234-b2: single-seat jet bomber must have zero gunners.json mounts")
        if bombing is None or str((bombing.get("station") or {}).get("posture", "")).strip() != "single-seat-lean":
            errors.append("ar234-b2: bombing.json station.posture must be 'single-seat-lean'")

    # Rule 2: Optional crew.json
    observer_ids: list[str] = []
    if crew_path.exists():
        c_errs, observer_ids = _validate_crew_json(aid, json.loads(crew_path.read_text(encoding="utf-8")))
        errors.extend(c_errs)

    # Rule 3: gunners.json mounts & start aim occlusion
    glb_exists = glb_path.exists()
    seen_mounts: set[str] = set()
    for m in mounts:
        mname = str(m.get("name", "")).strip()
        if mname in seen_mounts:
            errors.append(f"{aid}: duplicate gunner mount '{mname}'")
        seen_mounts.add(mname)
        m_errs, m_warns = _validate_gunner_mount_data(aid, m, strict_occluded_start=(require_all or strict_starts or glb_exists))
        errors.extend(m_errs)
        warnings.extend(m_warns)

    # Rule 4: <id>_stations.glb hierarchy, budget & sightline raycasts
    has_bomb = _has_dedicated_bombardier(bombing)
    needs_stations_glb = (
        (aid in MULTICREW_AIRCRAFT and aid not in SHARED_COCKPIT_ONLY_MULTICREW)
        or len(mounts) > 0
        or has_bomb
        or len(observer_ids) > 0
    )
    if glb_exists:
        errors.extend(validate_stations_glb(aid, glb_path, mounts, has_bombardier=has_bomb, observer_ids=observer_ids))
    elif require_all and needs_stations_glb:
        errors.append(f"{aid}: missing required {glb_path.name} (--require-all)")

    return errors, warnings, glb_exists


def check_fleet(
    root: Path = REPO_ROOT,
    *,
    require_all: bool = False,
    strict_starts: bool = False,
) -> tuple[list[str], list[str], dict[str, int]]:
    aircraft_root = root / AIRCRAFT_REL
    if not aircraft_root.is_dir():
        return [f"aircraft directory not found: {aircraft_root}"], [], {"aircraft": 0, "mounts": 0, "glbs": 0}
    dirs = sorted(p for p in aircraft_root.iterdir() if p.is_dir() and (p / "aircraft.json").exists())
    all_errors: list[str] = []
    all_warnings: list[str] = []
    total_mounts = 0
    validated_glbs = 0
    for d in dirs:
        gp = d / "gunners.json"
        if gp.exists():
            gd = json.loads(gp.read_text(encoding="utf-8"))
            total_mounts += len(gd.get("mounts", []) if isinstance(gd, dict) else gd)
        errs, warns, has_glb = check_aircraft_dir(d, require_all=require_all, strict_starts=strict_starts)
        all_errors.extend(errs)
        all_warnings.extend(warns)
        if has_glb:
            validated_glbs += 1
    return all_errors, all_warnings, {"aircraft": len(dirs), "mounts": total_mounts, "glbs": validated_glbs}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate Spec 0095 crew-station JSONs and *_stations.glb assets.")
    parser.add_argument("--root", type=Path, default=REPO_ROOT, help="Repository root (default: repo root)")
    parser.add_argument("--allow-missing-glbs", action="store_true", help="Allow pending *_stations.glb files (default)")
    parser.add_argument("--require-all", action="store_true", help="Require *_stations.glb & strict starts for all 14 multi-crew types")
    parser.add_argument("--strict-starts", action="store_true", help="Hard-fail even legacy mounts with occluded default starts")
    parser.add_argument("--glb", type=Path, default=None, help="Inspect one standalone stations/showcase GLB file")
    args = parser.parse_args(argv)

    if args.glb is not None:
        errs = validate_standalone_glb(args.glb.expanduser().resolve())
        if errs:
            print(f"CREW STATIONS GLB FAIL ({len(errs)} error(s)):", file=sys.stderr)
            for e in errs:
                print(f"  - {e}", file=sys.stderr)
            return 1
        print(f"CREW STATIONS GLB OK: {args.glb}")
        return 0

    errors, warnings, stats = check_fleet(
        args.root.resolve(),
        require_all=args.require_all,
        strict_starts=args.strict_starts,
    )
    for w in warnings:
        print(f"WARN: {w}")
    if errors:
        print(f"CREW STATIONS FAIL ({len(errors)} error(s) across {stats['aircraft']} aircraft):", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1
    print(
        f"CREW STATIONS OK: {stats['aircraft']} aircraft, {stats['mounts']} gunner mounts, "
        f"{stats['glbs']} *_stations.glb validated ({len(warnings)} pending warning(s))"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
