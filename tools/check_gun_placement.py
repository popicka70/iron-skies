#!/usr/bin/env python3
"""Automated fleet gun & turret placement validator (ADR-0045 Pillar A / Spec 0091).

Verifies every aircraft in `game/assets/aircraft/<id>/` against its authored
`model/<id>_lod0.glb` exterior geometry:
  1. Fixed forward muzzles (and optional `visualMuzzles` / `chute` entries) lie
     within 0.12 m of the exterior mesh surface / wing leading-edge envelope
     with no Body Z sign inversion on wing mounts.
  2. Unsynchronized fixed forward guns behind/at any propeller plane clear the
     propeller disc radius by at least 0.05 m (in the Body Y-Z disc plane).
  3. Defensive turret pivots in `gunners.json` sit inside or within 0.25 m of
     the exterior hull surface (never floating in empty air), declare valid
     barrel metadata, and have non-self-intersecting firing arcs (`b17g` radio
     aft-only, rear-facing dorsal/ventral mounts never firing forward through
     the cockpit).
  4. Total fixed slots and visual muzzle nodes never exceed
     `SpitfireCombatFx.MaxMuzzleNodes`.
"""

from __future__ import annotations

import json
import math
import re
import struct
import sys
from pathlib import Path

import numpy as np


REPO_ROOT = Path(__file__).resolve().parents[1]
AIRCRAFT_ROOT = REPO_ROOT / "game" / "assets" / "aircraft"
MUZZLES_CS = REPO_ROOT / "game" / "scripts" / "SpitfireCombatFx.Muzzles.cs"

# Tolerances (metres)
MUZZLE_SURFACE_TOL_M = 0.12
CHUTE_SURFACE_TOL_M = 0.25
TURRET_HULL_TOL_M = 0.25
PROP_CLEARANCE_MARGIN_M = 0.05

# Component type dtypes for glTF 2.0 accessors.
_COMP_DTYPE = {
    5120: np.int8,
    5121: np.uint8,
    5122: np.int16,
    5123: np.uint16,
    5125: np.uint32,
    5126: np.float32,
}
_TYPE_COUNT = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}

# Nodes excluded from exterior airframe geometry (spinning props / interior).
_EXCLUDED_NODE_PREFIXES = (
    "Propeller",
    "CockpitInterior",
    "CockpitStatic",
    "Needle",
    "DamageSmokeAnchor",
    "Gear",  # a lowered wheel can stand ahead of the wing at a gun's station and is no place for a muzzle
)

# Mounts that are historically aft-only and MUST NOT include forward 0 deg fire.
_AFT_ONLY_MOUNTS = {
    ("b17g", "radio"),
    ("he111-h16", "dorsal"),
    ("he111-h16", "ventral"),
    ("he177", "ventral_aft"),
    ("ju87d", "rear"),
    ("d3a1", "rear"),
    ("g4m1", "dorsal"),
    ("ju88-a4", "dorsal_l"),
    ("ju88-a4", "dorsal_r"),
    ("ju88-a4", "ventral"),
    ("a20g", "ventral"),
    ("pe2", "dorsal"),
    ("pe2", "ventral"),
    ("il4", "dorsal"),
    ("il4", "ventral"),
    ("po2", "rear"),
    ("tu2", "dorsal_fwd"),
    ("tu2", "dorsal_aft"),
    ("tu2", "ventral"),
    ("sm79", "dorsal"),
    ("sm79", "ventral"),
}


def _quat_to_mat4(q: list[float]) -> np.ndarray:
    x, y, z, w = q
    m = np.eye(4, dtype=np.float64)
    m[0, 0] = 1.0 - 2.0 * (y * y + z * z)
    m[0, 1] = 2.0 * (x * y - z * w)
    m[0, 2] = 2.0 * (x * z + y * w)
    m[1, 0] = 2.0 * (x * y + z * w)
    m[1, 1] = 1.0 - 2.0 * (x * x + z * z)
    m[1, 2] = 2.0 * (y * z - x * w)
    m[2, 0] = 2.0 * (x * z - y * w)
    m[2, 1] = 2.0 * (y * z + x * w)
    m[2, 2] = 1.0 - 2.0 * (x * x + y * y)
    return m


def _node_local_mat(node: dict) -> np.ndarray:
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


def load_glb_exterior_mesh(
    glb_path: Path,
) -> tuple[np.ndarray, np.ndarray, dict[str, np.ndarray]]:
    """Return `(all_verts_body, tris_body [M,3,3], prop_node_centers_body)` in Sim Body frame."""
    with glb_path.open("rb") as f:
        magic, _version, _length = struct.unpack("<4sII", f.read(12))
        if magic != b"glTF":
            raise ValueError(f"{glb_path}: invalid GLB magic")
        json_len, json_type = struct.unpack("<II", f.read(8))
        assert json_type == 0x4E4F534A
        gltf = json.loads(f.read(json_len))
        bin_len, bin_type = struct.unpack("<II", f.read(8))
        assert bin_type == 0x004E4942
        bin_blob = f.read(bin_len)

    nodes = gltf.get("nodes", [])
    meshes = gltf.get("meshes", [])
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
    excluded: set[int] = set()
    prop_centers_godot: dict[str, np.ndarray] = {}

    def walk(node_idx: int, parent_mat: np.ndarray, is_excluded: bool) -> None:
        node = nodes[node_idx]
        name = node.get("name", "")
        mat = parent_mat @ _node_local_mat(node)
        world_mats[node_idx] = mat
        excl = is_excluded or any(name.startswith(p) for p in _EXCLUDED_NODE_PREFIXES)
        if excl:
            excluded.add(node_idx)
        if name.startswith("Propeller") and not name.startswith("PropellerBlade"):
            prop_centers_godot[name] = mat[:3, 3].copy()
        for child in node.get("children", []):
            walk(child, mat, excl)

    scene_idx = gltf.get("scene", 0)
    scenes = gltf.get("scenes", [])
    roots = scenes[scene_idx].get("nodes", []) if scenes else list(range(len(nodes)))
    for r in roots:
        walk(r, np.eye(4, dtype=np.float64), False)

    vert_chunks: list[np.ndarray] = []
    tri_chunks: list[np.ndarray] = []
    for n_idx, node in enumerate(nodes):
        if n_idx in excluded or "mesh" not in node:
            continue
        mat = world_mats.get(n_idx, np.eye(4, dtype=np.float64))
        rot = mat[:3, :3]
        trans = mat[:3, 3]
        mesh = meshes[node["mesh"]]
        for prim in mesh.get("primitives", []):
            if prim.get("mode", 4) != 4:
                continue
            pos_acc = prim.get("attributes", {}).get("POSITION")
            if pos_acc is None:
                continue
            pts_local = read_accessor(pos_acc).astype(np.float64, copy=False)
            pts_godot = pts_local @ rot.T + trans
            # Godot (+X right, +Y up, -Z fwd) -> Sim Body (+X fwd, +Y right, +Z down)
            pts_body = np.empty_like(pts_godot)
            pts_body[:, 0] = -pts_godot[:, 2]
            pts_body[:, 1] = pts_godot[:, 0]
            pts_body[:, 2] = -pts_godot[:, 1]
            vert_chunks.append(pts_body)

            idx_acc = prim.get("indices")
            if idx_acc is not None:
                indices = read_accessor(idx_acc).astype(np.int64, copy=False)
                n_tris = (len(indices) // 3) * 3
                if n_tris > 0:
                    tri_chunks.append(pts_body[indices[:n_tris].reshape((-1, 3))])
            else:
                n_tris = (len(pts_body) // 3) * 3
                if n_tris > 0:
                    tri_chunks.append(pts_body[:n_tris].reshape((-1, 3, 3)))

    if not vert_chunks or not tri_chunks:
        raise ValueError(f"{glb_path}: no exterior triangles found")

    all_verts = np.vstack(vert_chunks)
    all_tris = np.vstack(tri_chunks)
    prop_centers_body = {
        k: np.array([-v[2], v[0], -v[1]], dtype=np.float64)
        for k, v in prop_centers_godot.items()
    }
    return all_verts, all_tris, prop_centers_body


def _section(tris: np.ndarray, y: float) -> np.ndarray:
    """Points where the edges of the triangles cross the plane at ``y``: vertices alone miss the skin of a coarse wing."""
    a, b = tris.reshape(-1, 3), np.roll(tris, -1, axis=1).reshape(-1, 3)
    cross = (a[:, 1] - y) * (b[:, 1] - y) < 0.0
    a, b = a[cross], b[cross]
    return a + (b - a) * ((y - a[:, 1]) / (b[:, 1] - a[:, 1]))[:, None]


def _point_to_triangles_min_dist(
    pt: np.ndarray,
    tris: np.ndarray,
    tri_min: np.ndarray,
    tri_max: np.ndarray,
    verts: np.ndarray,
) -> float:
    """Exact minimum Euclidean distance from `pt` to any exterior triangle."""
    # Upper bound from nearest vertex narrows candidate triangles dramatically.
    dv = verts - pt
    v_dist = float(np.sqrt(np.min(np.einsum("ij,ij->i", dv, dv))))
    pad = v_dist + 1e-4
    mask = (
        (tri_min[:, 0] <= pt[0] + pad) & (tri_max[:, 0] >= pt[0] - pad)
        & (tri_min[:, 1] <= pt[1] + pad) & (tri_max[:, 1] >= pt[1] - pad)
        & (tri_min[:, 2] <= pt[2] + pad) & (tri_max[:, 2] >= pt[2] - pad)
    )
    cand = tris[mask]
    if len(cand) == 0:
        return v_dist

    # Vectorized closest-point-on-triangle (Ericson, Real-Time Collision Detection §5.1.5).
    a = cand[:, 0, :]
    b = cand[:, 1, :]
    c = cand[:, 2, :]
    ab = b - a
    ac = c - a
    ap = pt - a

    d1 = np.einsum("ij,ij->i", ab, ap)
    d2 = np.einsum("ij,ij->i", ac, ap)

    bp = pt - b
    d3 = np.einsum("ij,ij->i", ab, bp)
    d4 = np.einsum("ij,ij->i", ac, bp)

    cp = pt - c
    d5 = np.einsum("ij,ij->i", ab, cp)
    d6 = np.einsum("ij,ij->i", ac, cp)

    vc = d1 * d4 - d3 * d2
    vb = d5 * d2 - d1 * d6
    va = d3 * d6 - d5 * d4

    # Default interior face projection
    denom = va + vb + vc
    safe_denom = np.where(np.abs(denom) > 1e-18, denom, 1.0)
    v_face = vb / safe_denom
    w_face = vc / safe_denom
    closest = a + ab * v_face[:, None] + ac * w_face[:, None]

    # Region overrides (edges then vertices)
    m_ac = (vb <= 0.0) & (d2 >= 0.0) & (d6 <= 0.0)
    w_ac = d2 / np.where(np.abs(d2 - d6) > 1e-18, d2 - d6, 1.0)
    closest = np.where(m_ac[:, None], a + ac * np.clip(w_ac, 0.0, 1.0)[:, None], closest)

    m_bc = (va <= 0.0) & ((d4 - d3) >= 0.0) & ((d5 - d6) >= 0.0)
    den_bc = (d4 - d3) + (d5 - d6)
    w_bc = (d4 - d3) / np.where(np.abs(den_bc) > 1e-18, den_bc, 1.0)
    closest = np.where(m_bc[:, None], b + (c - b) * np.clip(w_bc, 0.0, 1.0)[:, None], closest)

    m_ab = (vc <= 0.0) & (d1 >= 0.0) & (d3 <= 0.0)
    v_ab = d1 / np.where(np.abs(d1 - d3) > 1e-18, d1 - d3, 1.0)
    closest = np.where(m_ab[:, None], a + ab * np.clip(v_ab, 0.0, 1.0)[:, None], closest)

    m_c = (d6 >= 0.0) & (d5 <= d6)
    closest = np.where(m_c[:, None], c, closest)

    m_b = (d3 >= 0.0) & (d4 <= d3)
    closest = np.where(m_b[:, None], b, closest)

    m_a = (d1 <= 0.0) & (d2 <= 0.0)
    closest = np.where(m_a[:, None], a, closest)

    diff = closest - pt
    return float(np.sqrt(np.min(np.einsum("ij,ij->i", diff, diff))))


def is_inside_fuselage_section(pt: np.ndarray, verts: np.ndarray) -> bool:
    """True when `pt` sits strictly inside the fuselage cross-section at `pt[0]`."""
    sl = verts[np.abs(verts[:, 0] - pt[0]) <= 0.35]
    if len(sl) < 12:
        return False
    # Filter to fuselage band near pt[1]
    near_y = sl[np.abs(sl[:, 1] - pt[1]) <= 1.25]
    if len(near_y) < 8:
        return False
    return (
        float(np.min(near_y[:, 1])) <= pt[1] <= float(np.max(near_y[:, 1]))
        and float(np.min(near_y[:, 2])) <= pt[2] <= float(np.max(near_y[:, 2]))
    )


def read_max_muzzle_nodes() -> int:
    text = MUZZLES_CS.read_text(encoding="utf-8")
    m = re.search(r"MaxMuzzleNodes\s*=\s*(\d+)", text)
    if not m:
        raise RuntimeError(f"Could not find MaxMuzzleNodes in {MUZZLES_CS}")
    return int(m.group(1))


def normalize_deg(deg: float) -> float:
    while deg > 180.0:
        deg -= 360.0
    while deg < -180.0:
        deg += 360.0
    return deg


def arc_contains(az_min: float, az_max: float, angle_deg: float) -> bool:
    span = (az_max - az_min) if az_min <= az_max else ((360.0 - az_min) + az_max)
    if span >= 359.999:
        return True
    half = 0.5 * span
    center = normalize_deg(az_min + half)
    return abs(normalize_deg(angle_deg - center)) <= half + 1e-4


def propeller_discs(aircraft: dict, prop_nodes_body: dict[str, np.ndarray]) -> list[tuple[np.ndarray, float]]:
    """Return list of `((x, y, z)_body, radius_m)` for every piston propeller on the aircraft."""
    discs: list[tuple[np.ndarray, float]] = []
    engines = aircraft.get("engines")
    default_diam = float(aircraft.get("propellerDiameterM", 0.0) or 0.0)
    if engines:
        for eng in engines:
            etype = str(eng.get("type", "piston")).lower()
            if etype in ("jet", "rocket"):
                continue
            diam = float(eng.get("propellerDiameterM") or default_diam)
            if diam <= 0.1:
                continue
            pos = np.array(eng["positionM"], dtype=np.float64)
            discs.append((pos, 0.5 * diam))
    elif default_diam > 0.1:
        hub = np.array([3.0, 0.0, 0.0], dtype=np.float64)
        for _name, c in prop_nodes_body.items():
            if abs(c[1]) < 0.2:
                hub = c
                break
        discs.append((hub, 0.5 * default_diam))
    return discs


def check_aircraft(aircraft_dir: Path, max_muzzle_nodes: int) -> list[str]:
    aid = aircraft_dir.name
    errors: list[str] = []

    ac_path = aircraft_dir / "aircraft.json"
    glb_path = aircraft_dir / "model" / f"{aid}_lod0.glb"
    if not ac_path.exists():
        return [f"{aid}: missing aircraft.json"]
    if not glb_path.exists():
        return [f"{aid}: missing {glb_path.relative_to(REPO_ROOT)}"]

    aircraft = json.loads(ac_path.read_text(encoding="utf-8"))
    verts, tris, prop_nodes = load_glb_exterior_mesh(glb_path)
    tri_min = tris.min(axis=1)
    tri_max = tris.max(axis=1)
    vmin = verts.min(axis=0)
    vmax = verts.max(axis=0)
    discs = propeller_discs(aircraft, prop_nodes)

    weapons = aircraft.get("weapons") or []
    if len(weapons) > max_muzzle_nodes:
        errors.append(f"{aid}: weapon slot count {len(weapons)} > MaxMuzzleNodes ({max_muzzle_nodes})")

    total_visual_nodes = 0
    for idx, w in enumerate(weapons):
        name = w.get("name", f"slot{idx}")
        muzzle = np.array(w["muzzle"], dtype=np.float64)
        vis_list = w.get("visualMuzzles")
        total_visual_nodes += len(vis_list) if vis_list else 1
        synchronized = bool(w.get("synchronized", False))

        check_pts = [("muzzle", muzzle)]
        if vis_list:
            for vi, vm in enumerate(vis_list):
                check_pts.append((f"visualMuzzles[{vi}]", np.array(vm, dtype=np.float64)))

        for label, pt in check_pts:
            dist = _point_to_triangles_min_dist(pt, tris, tri_min, tri_max, verts)
            if dist > MUZZLE_SURFACE_TOL_M:
                errors.append(
                    f"{aid}: weapon[{idx}] '{name}' {label} {pt.round(3).tolist()} is {dist:.3f} m from GLB surface (max {MUZZLE_SURFACE_TOL_M:.2f} m)"
                )

            if (
                pt[0] < vmin[0] - MUZZLE_SURFACE_TOL_M
                or pt[0] > vmax[0] + MUZZLE_SURFACE_TOL_M
                or pt[1] < vmin[1] - MUZZLE_SURFACE_TOL_M
                or pt[1] > vmax[1] + MUZZLE_SURFACE_TOL_M
                or pt[2] < vmin[2] - MUZZLE_SURFACE_TOL_M
                or pt[2] > vmax[2] + MUZZLE_SURFACE_TOL_M
            ):
                errors.append(
                    f"{aid}: weapon[{idx}] '{name}' {label} {pt.round(3).tolist()} outside GLB envelope"
                )

            # Wing-gun Body Z sign / vertical alignment check (|Y| > 1.2 m).
            if abs(pt[1]) > 1.20:
                band = _section(tris, float(pt[1]))
                if len(band) >= 10:
                    x_hi = float(np.max(band[:, 0]))
                    le_band = band[band[:, 0] >= x_hi - 0.35]
                    if len(le_band) >= 4:
                        z_lo = float(np.min(le_band[:, 2]))
                        z_hi = float(np.max(le_band[:, 2]))
                        if pt[2] < z_lo - MUZZLE_SURFACE_TOL_M or pt[2] > z_hi + MUZZLE_SURFACE_TOL_M:
                            errors.append(
                                f"{aid}: weapon[{idx}] '{name}' {label} Z={pt[2]:+.3f} outside wing LE Z band [{z_lo:+.3f}, {z_hi:+.3f}] (possible Z sign flip)"
                            )

            # Unsynchronized propeller-arc clearance check.
            if not synchronized:
                for hub, r_prop in discs:
                    # Only guns behind or at the propeller plane can shoot through the disc.
                    if pt[0] > hub[0] + 0.05:
                        continue
                    dy = pt[1] - hub[1]
                    dz = pt[2] - hub[2]
                    radial = math.hypot(dy, dz)
                    if radial < r_prop + PROP_CLEARANCE_MARGIN_M:
                        errors.append(
                            f"{aid}: weapon[{idx}] '{name}' {label} {pt.round(3).tolist()} unsynchronized inside prop arc (r={radial:.3f} m < R_prop+margin={r_prop + PROP_CLEARANCE_MARGIN_M:.3f} m)"
                        )

        if "chute" in w and w["chute"] is not None:
            chute = np.array(w["chute"], dtype=np.float64)
            cdist = _point_to_triangles_min_dist(chute, tris, tri_min, tri_max, verts)
            if cdist > CHUTE_SURFACE_TOL_M:
                errors.append(
                    f"{aid}: weapon[{idx}] '{name}' chute {chute.round(3).tolist()} is {cdist:.3f} m from GLB surface (max {CHUTE_SURFACE_TOL_M:.2f} m)"
                )

    if total_visual_nodes > max_muzzle_nodes:
        errors.append(
            f"{aid}: total visual muzzle nodes {total_visual_nodes} > MaxMuzzleNodes ({max_muzzle_nodes})"
        )

    gunners_path = aircraft_dir / "gunners.json"
    if gunners_path.exists():
        gdata = json.loads(gunners_path.read_text(encoding="utf-8"))
        mounts = gdata.get("mounts", []) if isinstance(gdata, dict) else gdata
        for m in mounts:
            mname = m["name"]
            pivot = np.array(m["pivot"], dtype=np.float64)
            count = int(m.get("count", 1))
            barrel_len = float(m.get("barrelLengthM", 0.0) or 0.0)
            lat_offsets = m.get("barrelLateralOffsetsM")
            az = m.get("azimuth", [-180.0, 180.0])
            el = m.get("elevation", [-89.0, 89.0])

            pdist = _point_to_triangles_min_dist(pivot, tris, tri_min, tri_max, verts)
            inside_hull = is_inside_fuselage_section(pivot, verts)
            if pdist > TURRET_HULL_TOL_M and not (inside_hull and pdist <= 0.45):
                errors.append(
                    f"{aid}: mount '{mname}' pivot {pivot.round(3).tolist()} is {pdist:.3f} m from GLB hull (max {TURRET_HULL_TOL_M:.2f} m)"
                )
            if (
                pivot[0] < vmin[0] - TURRET_HULL_TOL_M
                or pivot[0] > vmax[0] + TURRET_HULL_TOL_M
                or pivot[1] < vmin[1] - TURRET_HULL_TOL_M
                or pivot[1] > vmax[1] + TURRET_HULL_TOL_M
                or pivot[2] < vmin[2] - TURRET_HULL_TOL_M
                or pivot[2] > vmax[2] + TURRET_HULL_TOL_M
            ):
                errors.append(
                    f"{aid}: mount '{mname}' pivot {pivot.round(3).tolist()} outside GLB envelope"
                )

            if barrel_len < 0.0 or barrel_len > 3.0:
                errors.append(f"{aid}: mount '{mname}' invalid barrelLengthM={barrel_len}")
            if lat_offsets is not None and len(lat_offsets) != count:
                errors.append(
                    f"{aid}: mount '{mname}' barrelLateralOffsetsM length {len(lat_offsets)} != count {count}"
                )

            az_min, az_max = float(az[0]), float(az[1])
            el_min, el_max = float(el[0]), float(el[1])
            if el_min >= el_max:
                errors.append(f"{aid}: mount '{mname}' empty elevation arc {el}")
            if (aid, mname) in _AFT_ONLY_MOUNTS and arc_contains(az_min, az_max, 0.0):
                errors.append(
                    f"{aid}: mount '{mname}' aft-only mount must not allow forward 0 deg fire (az={az})"
                )
            if mname in ("tail", "rear"):
                if not arc_contains(az_min, az_max, 180.0) or arc_contains(az_min, az_max, 0.0):
                    errors.append(f"{aid}: mount '{mname}' tail/rear arc invalid (az={az})")
            elif mname in ("nose", "chin"):
                if not arc_contains(az_min, az_max, 0.0) or arc_contains(az_min, az_max, 180.0):
                    errors.append(f"{aid}: mount '{mname}' nose/chin arc invalid (az={az})")
            elif mname in ("waist_l", "beam_left"):
                if not arc_contains(az_min, az_max, -90.0) or arc_contains(az_min, az_max, 90.0):
                    errors.append(f"{aid}: mount '{mname}' port waist/beam arc invalid (az={az})")
            elif mname in ("waist_r", "beam_right"):
                if not arc_contains(az_min, az_max, 90.0) or arc_contains(az_min, az_max, -90.0):
                    errors.append(f"{aid}: mount '{mname}' starboard waist/beam arc invalid (az={az})")

    return errors


def main() -> int:
    max_muzzle_nodes = read_max_muzzle_nodes()
    aircraft_dirs = sorted(p for p in AIRCRAFT_ROOT.iterdir() if p.is_dir() and (p / "aircraft.json").exists())
    all_errors: list[str] = []
    total_fixed = 0
    total_mounts = 0
    total_barrels = 0

    for d in aircraft_dirs:
        ac = json.loads((d / "aircraft.json").read_text(encoding="utf-8"))
        total_fixed += len(ac.get("weapons") or [])
        gp = d / "gunners.json"
        if gp.exists():
            gd = json.loads(gp.read_text(encoding="utf-8"))
            ms = gd.get("mounts", []) if isinstance(gd, dict) else gd
            total_mounts += len(ms)
            total_barrels += sum(int(m.get("count", 1)) for m in ms)
        errs = check_aircraft(d, max_muzzle_nodes)
        all_errors.extend(errs)

    if all_errors:
        print(f"GUN PLACEMENT FAIL ({len(all_errors)} error(s) across {len(aircraft_dirs)} aircraft):", file=sys.stderr)
        for e in all_errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    print(
        f"GUN PLACEMENT OK: {len(aircraft_dirs)} aircraft, "
        f"{total_fixed} fixed slots, {total_mounts} turret mounts ({total_barrels} barrels), "
        f"MaxMuzzleNodes={max_muzzle_nodes}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
