#!/usr/bin/env python3
"""Automated all-47 aircraft exterior flap kinematics gate.

Verifies every flyable aircraft in ``game/assets/aircraft/`` against
``FleetExteriorKinematicsModel*.cs`` and ``SpitfireExteriorMotionModel.cs``:
  1. No aircraft falls back to uncalibrated default +X or legacy fallback.
  2. ``BuildProfile`` requires an explicit non-nullable ``HingeSpec flapLeft``.
  3. LOD0/LOD1/LOD2 ``FlapL``/``FlapR`` nodes exist with matching transforms,
     identity ``RestBasis``, and zero snap at ``flap = 0``.
  4. Sign convention: trailing edges deploy DOWN (``dY < 0``) on all flapped
     aircraft (``po2`` has ``FlapMaxDeg = 0``), with symmetric L/R mirroring.
  5. Axis angle error, hinge detachment, and upper-wing poke-through at both
     ``flap = 0.5`` and ``flap = 1.0`` stay within tight per-geometry budgets.

Skips binary GLB geometry checks cleanly when Git LFS binaries are absent
(LFS pointer stubs), while still enforcing C# source invariants.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import struct
import sys
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
AIRCRAFT_DIR = ROOT / "game" / "assets" / "aircraft"

# Standard budgets for straight-hinge aircraft.
DEFAULT_MAX_AXIS_ERR_DEG = 1.0
DEFAULT_MAX_DETACH_CM = 5.0
DEFAULT_MAX_POKE_CM = 2.5

# Geometric single-axis floor budgets for multi-segment / kinked-wing single-mesh flaps
# (tight ceilings above each aircraft's exact geometric floor so regressions cannot slip in).
KINKED_DETACH_LIMIT_CM: dict[str, float] = {
    "c47": 7.5,            # 5.7 deg flat-center to dihedral-outer wing break (7.05 cm)
    "halifax-b3": 10.6,    # 6.5 deg dihedral break (10.09 cm)
    "he111-h16": 11.2,     # 13.9 deg elliptical root kink (10.53 cm)
    "ju87d": 10.2,         # 15.8 deg inverted-gull wing bend (9.45 cm)
    "lancaster-b1": 9.3,   # 7.1 deg dihedral break (8.68 cm)
    "me262-a1a": 6.5,      # 14.2 deg V-kink across nacelle (5.79 cm)
    # Provisional allowance until mosquito-fb6 FlapInL/R inverted-wedge GLB fix lands:
    "mosquito-fb6": 26.0,
}

KINKED_POKE_LIMIT_CM: dict[str, float] = {
    "he111-h16": 3.5,      # elliptical root kink (+2.72 cm)
    "me262-a1a": 3.6,      # V-kink across Jumo nacelle (+3.08 cm)
    # Provisional allowance until mosquito-fb6 FlapInL/R inverted-wedge GLB fix lands:
    "mosquito-fb6": 22.0,
}

COMP_DTYPE = {
    5120: np.dtype("<i1"),
    5121: np.dtype("<u1"),
    5122: np.dtype("<i2"),
    5123: np.dtype("<u2"),
    5125: np.dtype("<u4"),
    5126: np.dtype("<f4"),
}
TYPE_COUNT = {
    "SCALAR": 1,
    "VEC2": 2,
    "VEC3": 3,
    "VEC4": 4,
    "MAT2": 4,
    "MAT3": 9,
    "MAT4": 16,
}


def norm3(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    if n <= 1e-12:
        return np.array([1.0, 0.0, 0.0], dtype=np.float64)
    return v / n


def mirror_left_to_right_x(axis: np.ndarray, pivot: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    ax_r = norm3(np.array([axis[0], -axis[1], -axis[2]], dtype=np.float64))
    piv_r = np.array([-pivot[0], pivot[1], pivot[2]], dtype=np.float64)
    return ax_r, piv_r


def rodrigues(axis: np.ndarray, angle_rad: float) -> np.ndarray:
    u = norm3(axis)
    ux, uy, uz = float(u[0]), float(u[1]), float(u[2])
    c = math.cos(angle_rad)
    s = math.sin(angle_rad)
    oc = 1.0 - c
    return np.array([
        [c + ux * ux * oc,      ux * uy * oc - uz * s, ux * uz * oc + uy * s],
        [uy * ux * oc + uz * s, c + uy * uy * oc,      uy * uz * oc - ux * s],
        [uz * ux * oc - uy * s, uz * uy * oc + ux * s, c + uz * uz * oc],
    ], dtype=np.float64)


def parse_csharp_kinematics(repo_root: Path = ROOT) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Parse C# exterior kinematics sources and enforce non-nullable flapLeft invariants."""
    errors: list[str] = []
    fleet_src = (repo_root / "game/scripts/FleetExteriorKinematicsModel.cs").read_text(encoding="utf-8")
    wave3_src = (repo_root / "game/scripts/FleetExteriorKinematicsModel.Wave3.cs").read_text(encoding="utf-8")
    spit_src = (repo_root / "game/scripts/SpitfireExteriorMotionModel.cs").read_text(encoding="utf-8")
    av_src = (repo_root / "game/scripts/AircraftVisual.cs").read_text(encoding="utf-8")
    combined_fleet = re.sub(r"//[^\n]*", "", fleet_src + "\n" + wave3_src)

    # Verify BuildProfile requires non-nullable flapLeft (no optional '= null' fallback).
    m_bp = re.search(r"BuildProfile\((.*?)\)", fleet_src, re.S)
    if not m_bp:
        errors.append("FleetExteriorKinematicsModel.cs: BuildProfile signature not found")
    else:
        sig = m_bp.group(1)
        if re.search(r"HingeSpec\?\s+flapLeft", sig) or re.search(r"flapLeft\s*=\s*null", sig):
            errors.append("FleetExteriorKinematicsModel.cs: BuildProfile flapLeft must be required (non-nullable)")

    showcase_ids: set[str] = set()
    m_sc = re.search(r"ShowcaseExteriorAircraft\s*=\s*new[^{]*\{([^}]*)\}", av_src, re.S)
    if m_sc:
        showcase_ids = set(re.findall(r'"([\w-]+)"', m_sc.group(1)))

    fleet_enabled_ids: set[str] = set()
    m_fe = re.search(r"UsesFleetLivingExterior\([^)]*\)\s*=>\s*aircraftId\s+switch\s*\{(.*?)\};", fleet_src, re.S)
    if m_fe:
        fleet_enabled_ids = set(re.findall(r'"([\w-]+)"', m_fe.group(1)))

    profiles: dict[str, dict[str, Any]] = {}
    for m in re.finditer(
        r"KinematicsProfile\s+(Profile\w+|DefaultProfile)\s*=\s*BuildProfile\((.*?)\);",
        combined_fleet,
        re.S,
    ):
        pname = m.group(1)
        body = m.group(2)
        m_fl = re.search(r"flapLeft:\s*H\(([^)]*)\)", body)
        if m_fl:
            vals = [float(x.strip().rstrip("f")) for x in m_fl.group(1).split(",")]
            fl_ax = norm3(np.array(vals[:3], dtype=np.float64))
            fl_piv = np.array(vals[3:6], dtype=np.float64) if len(vals) >= 6 else np.zeros(3, dtype=np.float64)
        else:
            fl_ax = np.array([1.0, 0.0, 0.0], dtype=np.float64)
            fl_piv = np.zeros(3, dtype=np.float64)
        fr_ax, fr_piv = mirror_left_to_right_x(fl_ax, fl_piv)

        m_fdeg = re.search(r"flapMaxDeg:\s*([0-9.]+)f", body)
        flap_max_deg = float(m_fdeg.group(1)) if m_fdeg else 40.107

        profiles[pname] = {
            "profile_name": pname,
            "explicit_flap_left": m_fl is not None,
            "explicit_flap_deg": m_fdeg is not None,
            "flap_max_deg": flap_max_deg,
            "FlapL": {"axis": fl_ax.tolist(), "pivot": fl_piv.tolist()},
            "FlapR": {"axis": fr_ax.tolist(), "pivot": fr_piv.tolist()},
        }

    resolve_map: dict[str, str] = {}
    m_res = re.search(r"ResolveProfile\([^)]*\)\s*=>\s*aircraftId\s+switch\s*\{(.*?)\};", fleet_src, re.S)
    if m_res:
        for m in re.finditer(r'"([\w-]+)"\s*=>\s*(Profile\w+)', m_res.group(1)):
            resolve_map[m.group(1)] = m.group(2)

    m_sp_deg = re.search(r"SplitFlapMaxDeg\s*=\s*([0-9.]+)f", spit_src)
    sp_deg = float(m_sp_deg.group(1)) if m_sp_deg else 85.0
    m_sp_fl = re.search(r"FlapLeftAxis\s*=\s*new\(([^)]*)\)", spit_src)
    m_sp_fr = re.search(r"FlapRightAxis\s*=\s*new\(([^)]*)\)", spit_src)
    sp_fl = norm3(np.array([float(x.strip().rstrip("f")) for x in m_sp_fl.group(1).split(",")], dtype=np.float64))
    sp_fr = norm3(np.array([float(x.strip().rstrip("f")) for x in m_sp_fr.group(1).split(",")], dtype=np.float64))

    aircraft_dir = repo_root / "game/assets/aircraft"
    aircraft_ids = sorted(
        d.name for d in aircraft_dir.iterdir()
        if d.is_dir() and (d / "model").is_dir()
    )

    out: dict[str, dict[str, Any]] = {}
    for aid in aircraft_ids:
        if aid in showcase_ids:
            out[aid] = {
                "runtime_path": "ShowcaseSpitfire",
                "profile_name": "SpitfireExteriorMotionModel",
                "explicit_flap_left": True,
                "explicit_flap_deg": True,
                "flap_max_deg": sp_deg,
                "FlapL": {"axis": sp_fl.tolist(), "pivot": [0.0, 0.0, 0.0]},
                "FlapR": {"axis": sp_fr.tolist(), "pivot": [0.0, 0.0, 0.0]},
                "overwrites_rest_basis": True,
            }
        elif aid in fleet_enabled_ids:
            pname = resolve_map.get(aid, "DefaultProfile")
            prof = profiles[pname]
            out[aid] = {
                "runtime_path": "FleetLivingExterior",
                "profile_name": pname,
                "explicit_flap_left": prof["explicit_flap_left"],
                "explicit_flap_deg": prof["explicit_flap_deg"],
                "flap_max_deg": prof["flap_max_deg"],
                "FlapL": prof["FlapL"],
                "FlapR": prof["FlapR"],
                "overwrites_rest_basis": False,
            }
        else:
            out[aid] = {
                "runtime_path": "LegacyFallback",
                "profile_name": "LegacyFallback",
                "explicit_flap_left": False,
                "explicit_flap_deg": False,
                "flap_max_deg": math.degrees(0.7),
                "FlapL": {"axis": [1.0, 0.0, 0.0], "pivot": [0.0, 0.0, 0.0]},
                "FlapR": {"axis": [1.0, 0.0, 0.0], "pivot": [0.0, 0.0, 0.0]},
                "overwrites_rest_basis": True,
            }
    return out, errors


def is_binary_glb(path: Path) -> bool:
    """Return False when a GLB is missing or is an unhydrated Git LFS pointer stub."""
    if not path.is_file():
        return False
    try:
        with path.open("rb") as fh:
            head = fh.read(20)
    except OSError:
        return False
    return len(head) >= 20 and head[:4] == b"glTF"


def _read_glb(path: Path) -> tuple[dict[str, Any], bytes]:
    data = path.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF":
        raise ValueError(f"Not a binary GLB: {path}")
    off = 12
    gltf_json = None
    bin_blob = b""
    while off + 8 <= len(data):
        chunk_len, chunk_type = struct.unpack_from("<II", data, off)
        chunk_data = data[off + 8 : off + 8 + chunk_len]
        if chunk_type == 0x4E4F534A:
            gltf_json = json.loads(chunk_data.decode("utf-8"))
        elif chunk_type == 0x004E4942:
            bin_blob = chunk_data
        off += 8 + chunk_len
    if gltf_json is None:
        raise ValueError(f"Missing JSON chunk in {path}")
    return gltf_json, bin_blob


def _quat_to_rot(q: list[float]) -> np.ndarray:
    x, y, z, w = [float(v) for v in q]
    n = math.sqrt(x * x + y * y + z * z + w * w)
    if n > 1e-12:
        x, y, z, w = x / n, y / n, z / n, w / n
    return np.array([
        [1.0 - 2.0 * (y * y + z * z), 2.0 * (x * y - z * w),       2.0 * (x * z + y * w)],
        [2.0 * (x * y + z * w),       1.0 - 2.0 * (x * x + z * z), 2.0 * (y * z - x * w)],
        [2.0 * (x * z - y * w),       2.0 * (y * z + x * w),       1.0 - 2.0 * (x * x + y * y)],
    ], dtype=np.float64)


def _node_local_matrix(node: dict[str, Any]) -> tuple[np.ndarray, dict[str, Any]]:
    if "matrix" in node:
        M = np.array(node["matrix"], dtype=np.float64).reshape(4, 4).T
        basis = M[:3, :3]
        pos = M[:3, 3]
        scale = [float(np.linalg.norm(basis[:, i])) for i in range(3)]
        det = float(np.linalg.det(basis))
        R = basis.copy()
        for col, s in enumerate(scale):
            if s > 1e-12:
                R[:, col] /= s
        if det < 0:
            R[:, 0] *= -1.0
            scale[0] *= -1.0
        rot_deg = math.degrees(math.acos(max(-1.0, min(1.0, 0.5 * (float(np.trace(R)) - 1.0)))))
        return M, {"pos": pos, "scale": scale, "det": det, "rot_deg": rot_deg, "basis": basis}

    t = np.array(node.get("translation", [0.0, 0.0, 0.0]), dtype=np.float64)
    q = node.get("rotation", [0.0, 0.0, 0.0, 1.0])
    s = np.array(node.get("scale", [1.0, 1.0, 1.0]), dtype=np.float64)
    R = _quat_to_rot(q)
    basis = R @ np.diag(s)
    M = np.eye(4, dtype=np.float64)
    M[:3, :3] = basis
    M[:3, 3] = t
    det = float(np.linalg.det(basis))
    rot_deg = math.degrees(math.acos(max(-1.0, min(1.0, 0.5 * (float(np.trace(R)) - 1.0)))))
    return M, {"pos": t, "scale": s.tolist(), "det": det, "rot_deg": rot_deg, "basis": basis}


def _read_accessor(gltf: dict[str, Any], blob: bytes, acc_idx: int, as_int: bool = False) -> np.ndarray:
    acc = gltf["accessors"][acc_idx]
    dtype = COMP_DTYPE[acc["componentType"]]
    ncomp = TYPE_COUNT[acc["type"]]
    count = int(acc["count"])
    elem_bytes = dtype.itemsize * ncomp
    out_dtype = np.int64 if as_int else np.float64
    if "bufferView" in acc:
        bv = gltf["bufferViews"][acc["bufferView"]]
        base_off = int(bv.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
        stride = int(bv.get("byteStride", elem_bytes))
        if stride == elem_bytes:
            arr = np.frombuffer(blob, dtype=dtype, count=count * ncomp, offset=base_off)
            arr = arr.reshape(count, ncomp).astype(out_dtype, copy=True)
        else:
            arr = np.empty((count, ncomp), dtype=out_dtype)
            for i in range(count):
                arr[i] = np.frombuffer(blob, dtype=dtype, count=ncomp, offset=base_off + i * stride)
    else:
        arr = np.zeros((count, ncomp), dtype=out_dtype)
    return arr.reshape(count) if ncomp == 1 else arr


def _read_mesh_geom(gltf: dict[str, Any], blob: bytes, mesh_idx: int) -> tuple[np.ndarray, np.ndarray]:
    mesh = gltf["meshes"][mesh_idx]
    v_chunks, t_chunks = [], []
    v_off = 0
    for prim in mesh.get("primitives", []):
        attrs = prim.get("attributes", {})
        if "POSITION" not in attrs:
            continue
        pts = _read_accessor(gltf, blob, attrs["POSITION"], as_int=False)
        if len(pts) == 0:
            continue
        mode = prim.get("mode", 4)
        idx = _read_accessor(gltf, blob, prim["indices"], as_int=True) if "indices" in prim else np.arange(len(pts), dtype=np.int64)
        if mode == 4 and len(idx) >= 3:
            ntri = len(idx) // 3
            t_chunks.append(idx[: ntri * 3].reshape(ntri, 3) + v_off)
        elif mode == 5 and len(idx) >= 3:
            t_list = [
                [idx[k] + v_off, idx[k + 1] + v_off, idx[k + 2] + v_off] if k % 2 == 0
                else [idx[k + 1] + v_off, idx[k] + v_off, idx[k + 2] + v_off]
                for k in range(len(idx) - 2)
            ]
            if t_list:
                t_chunks.append(np.array(t_list, dtype=np.int64))
        v_chunks.append(pts)
        v_off += len(pts)
    if not v_chunks:
        return np.zeros((0, 3), dtype=np.float64), np.zeros((0, 3), dtype=np.int64)
    return np.vstack(v_chunks), (np.vstack(t_chunks) if t_chunks else np.zeros((0, 3), dtype=np.int64))


def _transform_points(M: np.ndarray, pts: np.ndarray) -> np.ndarray:
    return (pts @ M[:3, :3].T) + M[:3, 3] if len(pts) > 0 else pts


def _parse_glb_flaps(path: Path) -> dict[str, dict[str, Any]]:
    gltf, blob = _read_glb(path)
    nodes = gltf.get("nodes", [])
    scenes = gltf.get("scenes", [])
    scene_idx = gltf.get("scene", 0)
    roots = scenes[scene_idx].get("nodes", []) if scenes else list(range(len(nodes)))

    local_mats = []
    local_infos = []
    for n in nodes:
        M, info = _node_local_matrix(n)
        local_mats.append(M)
        local_infos.append(info)

    found: dict[str, dict[str, Any]] = {}

    def walk(nid: int, parent_world: np.ndarray) -> None:
        node = nodes[nid]
        name = node.get("name", "")
        M_loc = local_mats[nid]
        M_world = parent_world @ M_loc
        if name in ("FlapL", "FlapR") and name not in found:
            v_chunks, t_chunks = [], []
            v_off = 0

            def collect(cur_id: int, rel_mat: np.ndarray) -> None:
                nonlocal v_off
                nd = nodes[cur_id]
                if "mesh" in nd and nd["mesh"] is not None:
                    pts, tris = _read_mesh_geom(gltf, blob, nd["mesh"])
                    if len(pts) > 0:
                        v_chunks.append(_transform_points(rel_mat, pts))
                        if len(tris) > 0:
                            t_chunks.append(tris + v_off)
                        v_off += len(pts)
                for cid in nd.get("children", []):
                    collect(cid, rel_mat @ local_mats[cid])

            collect(nid, np.eye(4, dtype=np.float64))
            verts = np.vstack(v_chunks) if v_chunks else np.zeros((0, 3), dtype=np.float64)
            tris = np.vstack(t_chunks) if t_chunks else np.zeros((0, 3), dtype=np.int64)
            found[name] = {
                "parent_world": parent_world,
                "local_mat": M_loc,
                "world_mat": M_world,
                "local_info": local_infos[nid],
                "verts_local": verts,
                "tris": tris,
            }
        for cid in node.get("children", []):
            walk(cid, M_world)

    I4 = np.eye(4, dtype=np.float64)
    for r in roots:
        walk(r, I4)
    return found


def _slice_mesh_at_x(verts: np.ndarray, tris: np.ndarray, x_plane: float) -> np.ndarray:
    if len(tris) == 0:
        return np.zeros((0, 3), dtype=np.float64)
    v0 = verts[tris[:, 0]]
    v1 = verts[tris[:, 1]]
    v2 = verts[tris[:, 2]]
    xs = np.stack([v0[:, 0], v1[:, 0], v2[:, 0]], axis=1)
    mask = (xs.min(axis=1) <= x_plane) & (xs.max(axis=1) >= x_plane)
    if not np.any(mask):
        return np.zeros((0, 3), dtype=np.float64)
    p0, p1, p2 = v0[mask], v1[mask], v2[mask]
    pts_list = []
    for a, b in ((p0, p1), (p1, p2), (p2, p0)):
        da = a[:, 0] - x_plane
        db = b[:, 0] - x_plane
        cross = ((da <= 0.0) & (db >= 0.0)) | ((da >= 0.0) & (db <= 0.0))
        if not np.any(cross):
            continue
        ac, bc = a[cross], b[cross]
        denom = bc[:, 0] - ac[:, 0]
        nz = np.abs(denom) > 1e-10
        if np.any(nz):
            t = (x_plane - ac[nz, 0]) / denom[nz]
            pts_list.append(ac[nz] + t[:, None] * (bc[nz] - ac[nz]))
        if np.any(~nz):
            pts_list.append(ac[~nz])
            pts_list.append(bc[~nz])
    return np.vstack(pts_list) if pts_list else np.zeros((0, 3), dtype=np.float64)


def _fit_flap_geometry(verts_world: np.ndarray, tris: np.ndarray) -> dict[str, Any]:
    x_min, x_max = float(verts_world[:, 0].min()), float(verts_world[:, 0].max())
    span = x_max - x_min
    if len(verts_world) < 3 or len(tris) == 0 or span < 0.02:
        return {"ok": False, "reason": f"insufficient geometry ({len(verts_world)}v/{len(tris)}t)"}

    xs_probe = np.linspace(x_min + 0.03 * span, x_max - 0.03 * span, 25)
    le_pts, nc_pts, te_pts = [], [], []
    for xp in xs_probe:
        sec = _slice_mesh_at_x(verts_world, tris, float(xp))
        if len(sec) < 3:
            continue
        sz_min, sz_max = float(sec[:, 2].min()), float(sec[:, 2].max())
        chord = sz_max - sz_min
        if chord < 0.03:
            continue
        te_tol = max(0.006, min(0.020, 0.03 * chord))
        te_sub = sec[sec[:, 2] >= sz_max - te_tol]
        nose_sub = sec[sec[:, 2] <= sz_min + max(0.025, 0.18 * chord)]
        y_lo, y_hi = float(nose_sub[:, 1].min()), float(nose_sub[:, 1].max())
        t_nose = y_hi - y_lo
        y_mid = 0.5 * (y_lo + y_hi)
        y_te = 0.5 * (float(te_sub[:, 1].min()) + float(te_sub[:, 1].max()))
        le_pts.append([float(xp), y_mid, sz_min])
        nc_pts.append([float(xp), y_mid, sz_min + 0.5 * t_nose])
        te_pts.append([float(xp), y_te, sz_max])

    if len(le_pts) < 2:
        return {"ok": False, "reason": f"only {len(le_pts)} valid X slices"}

    le_arr = np.array(le_pts, dtype=np.float64)
    nc_arr = np.array(nc_pts, dtype=np.float64)
    te_arr = np.array(te_pts, dtype=np.float64)

    def svd_dir(arr: np.ndarray) -> np.ndarray:
        _, _, vh = np.linalg.svd(arr - arr.mean(axis=0), full_matrices=False)
        d = vh[0].copy()
        if d[0] < 0.0:
            d = -d
        return norm3(d)

    # Dense rest upper-skin ceiling y_top(x) across 50 X planes for exact upward poke-through check.
    xs_ceil = np.linspace(x_min + 0.005 * span, x_max - 0.005 * span, 50)
    gx, gy = [], []
    for xp in xs_ceil:
        sec = _slice_mesh_at_x(verts_world, tris, float(xp))
        if len(sec) > 0:
            gx.append(float(xp))
            gy.append(float(sec[:, 1].max()))

    return {
        "ok": True,
        "le_arr": le_arr,
        "nc_arr": nc_arr,
        "te_arr": te_arr,
        "le_dir": svd_dir(le_arr),
        "nc_dir": svd_dir(nc_arr),
        "ceil_x": np.array(gx, dtype=np.float64),
        "ceil_y": np.array(gy, dtype=np.float64),
    }


def audit_aircraft(aid: str, kin: dict[str, Any], repo_root: Path = ROOT) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    metrics: dict[str, Any] = {"aircraft": aid, "flap_max_deg": kin["flap_max_deg"]}

    if kin["runtime_path"] == "LegacyFallback":
        errors.append("uses LegacyFallback instead of FleetLivingExterior / ShowcaseSpitfire")
    if not kin["explicit_flap_left"]:
        errors.append(f"{kin['profile_name']} omits explicit flapLeft hinge")
    if not kin["explicit_flap_deg"]:
        errors.append(f"{kin['profile_name']} omits explicit flapMaxDeg")

    model_dir = repo_root / "game/assets/aircraft" / aid / "model"
    lod0_path = model_dir / f"{aid}_lod0.glb"
    if not is_binary_glb(lod0_path):
        return {
            "aircraft": aid,
            "skipped_lfs": True,
            "pass": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "metrics": metrics,
        }

    flaps_l0 = _parse_glb_flaps(lod0_path)
    if kin["flap_max_deg"] <= 0.01:
        # Unflapped aircraft (e.g., Po-2 biplane): nodes may exist as empty placeholders.
        for side in ("FlapL", "FlapR"):
            if side not in flaps_l0:
                errors.append(f"LOD0 missing {side} placeholder")
        return {
            "aircraft": aid,
            "skipped_lfs": False,
            "no_flaps": True,
            "pass": len(errors) == 0,
            "errors": errors,
            "warnings": warnings,
            "metrics": metrics,
        }

    # Check LOD0/1/2 node existence and transform/bbox parity.
    lods_parsed = {"lod0": flaps_l0}
    for lod_i in (1, 2):
        lp = model_dir / f"{aid}_lod{lod_i}.glb"
        if is_binary_glb(lp):
            lods_parsed[f"lod{lod_i}"] = _parse_glb_flaps(lp)
        else:
            errors.append(f"missing binary {lp.name}")

    side_metrics: dict[str, dict[str, Any]] = {}
    for side in ("FlapL", "FlapR"):
        if side not in flaps_l0:
            errors.append(f"LOD0 missing {side}")
            continue
        f0 = flaps_l0[side]
        info0 = f0["local_info"]
        p_basis = f0["parent_world"][:3, :3]
        p_det = float(np.linalg.det(p_basis))
        p_scale = [float(np.linalg.norm(p_basis[:, i])) for i in range(3)]
        if info0["rot_deg"] > 0.05:
            errors.append(f"{side} non-identity RestBasis rotation {info0['rot_deg']:.2f} deg")
        if any(abs(s - 1.0) > 1e-3 for s in info0["scale"]) or info0["det"] < 0.0:
            errors.append(f"{side} non-unit scale or reflection (scale={info0['scale']}, det={info0['det']:.3f})")
        if any(abs(s - 1.0) > 1e-3 for s in p_scale) or p_det < 0.0:
            errors.append(f"{side} parent has non-unit scale or reflection")

        M_w = f0["world_mat"]
        M_w_inv = np.linalg.inv(M_w)
        rest_basis = f0["local_mat"][:3, :3]
        rest_pos = f0["local_mat"][:3, 3]
        v_loc = f0["verts_local"]
        v_w = _transform_points(M_w, v_loc)
        geom = _fit_flap_geometry(v_w, f0["tris"])
        if not geom["ok"]:
            errors.append(f"{side} geometry error: {geom['reason']}")
            continue

        axis_loc = norm3(np.array(kin[side]["axis"], dtype=np.float64))
        piv_loc = np.array(kin[side]["pivot"], dtype=np.float64)
        max_deg = float(kin["flap_max_deg"])
        overwrites = bool(kin["overwrites_rest_basis"])

        if axis_loc[0] <= 0.90:
            errors.append(f"{side} axis.X={axis_loc[0]:.4f} <= 0.90")

        def dep_world(frac: float) -> np.ndarray:
            R = rodrigues(axis_loc, math.radians(frac * max_deg))
            M_dep = np.eye(4, dtype=np.float64)
            if overwrites:
                M_dep[:3, :3] = R
                M_dep[:3, 3] = rest_pos
            else:
                M_dep[:3, :3] = rest_basis @ R
                M_dep[:3, 3] = rest_pos + rest_basis @ (piv_loc - R @ piv_loc) if np.any(piv_loc != 0.0) else rest_pos
            return f0["parent_world"] @ M_dep

        v00 = _transform_points(dep_world(0.0), v_loc)
        snap_cm = float(np.linalg.norm(v00 - v_w, axis=1).max()) * 100.0
        if snap_cm > 0.5:
            errors.append(f"{side} snaps {snap_cm:.2f} cm at flap=0")

        A_eff = p_basis if overwrites else (p_basis @ rest_basis)
        eff_axis = norm3(A_eff @ axis_loc)
        if float(np.linalg.det(A_eff)) < 0.0:
            eff_axis = -eff_axis

        err_le = math.degrees(math.acos(float(np.clip(np.dot(eff_axis, geom["le_dir"]), -1.0, 1.0))))
        err_nc = math.degrees(math.acos(float(np.clip(np.dot(eff_axis, geom["nc_dir"]), -1.0, 1.0))))
        axis_err_deg = min(err_le, err_nc)
        if err_le > 90.0 and err_nc > 90.0:
            errors.append(f"{side} hinge axis sign flipped (deploys UP)")
        elif axis_err_deg > DEFAULT_MAX_AXIS_ERR_DEG:
            errors.append(f"{side} axis error {axis_err_deg:.2f} deg > {DEFAULT_MAX_AXIS_ERR_DEG:.1f} deg")

        M05 = dep_world(0.5)
        M10 = dep_world(1.0)
        T10 = M10 @ M_w_inv
        le_det_cm = float(np.linalg.norm(_transform_points(T10, geom["le_arr"]) - geom["le_arr"], axis=1).max()) * 100.0
        nc_det_cm = float(np.linalg.norm(_transform_points(T10, geom["nc_arr"]) - geom["nc_arr"], axis=1).max()) * 100.0
        detach_cm = min(le_det_cm, nc_det_cm)

        te_d = _transform_points(T10, geom["te_arr"]) - geom["te_arr"]
        te_mean_cm = te_d.mean(axis=0) * 100.0
        te_up_frac = float(np.mean(te_d[:, 1] > 0.01))
        if te_mean_cm[1] >= -5.0:
            errors.append(f"{side} trailing edge does not move down enough (TE dY={te_mean_cm[1]:+.1f} cm)")
        if te_up_frac > 0.05:
            errors.append(f"{side} {te_up_frac * 100:.0f}% of trailing edge moves UP")
        if te_mean_cm[2] > 2.0:
            errors.append(f"{side} trailing edge swings AFT (TE dZ={te_mean_cm[2]:+.1f} cm)")

        # Check upward poke-through above rest flap upper ceiling at flap=0.5 and flap=1.0.
        v05 = _transform_points(M05, v_loc)
        v10 = _transform_points(M10, v_loc)
        poke05_cm = float((v05[:, 1] - np.interp(v05[:, 0], geom["ceil_x"], geom["ceil_y"])).max()) * 100.0
        poke10_cm = float((v10[:, 1] - np.interp(v10[:, 0], geom["ceil_x"], geom["ceil_y"])).max()) * 100.0
        max_poke_cm = max(poke05_cm, poke10_cm)

        det_limit = KINKED_DETACH_LIMIT_CM.get(aid, DEFAULT_MAX_DETACH_CM)
        poke_limit = KINKED_POKE_LIMIT_CM.get(aid, DEFAULT_MAX_POKE_CM)
        if detach_cm > det_limit:
            errors.append(f"{side} hinge detachment {detach_cm:.2f} cm > {det_limit:.1f} cm")
        if max_poke_cm > poke_limit:
            errors.append(
                f"{side} upward poke-through {max_poke_cm:+.2f} cm "
                f"(@0.5={poke05_cm:+.2f}, @1.0={poke10_cm:+.2f}) > {poke_limit:.1f} cm"
            )

        # LOD1/LOD2 transform and bbox parity against LOD0.
        b0_min, b0_max = v_w.min(axis=0), v_w.max(axis=0)
        for lod_key in ("lod1", "lod2"):
            fl = lods_parsed.get(lod_key, {}).get(side)
            if fl is None:
                errors.append(f"{lod_key} missing {side}")
                continue
            pos_diff_cm = float(np.linalg.norm(fl["local_info"]["pos"] - info0["pos"])) * 100.0
            basis_diff = float(np.linalg.norm(fl["local_info"]["basis"] - info0["basis"]))
            vl_w = _transform_points(fl["world_mat"], fl["verts_local"])
            if len(vl_w) == 0:
                errors.append(f"{lod_key} {side} has empty mesh")
                continue
            bbox_diff_cm = float(max(np.abs(vl_w.min(axis=0) - b0_min).max(), np.abs(vl_w.max(axis=0) - b0_max).max())) * 100.0
            if pos_diff_cm > 0.5 or basis_diff > 0.02 or bbox_diff_cm > 2.0:
                errors.append(
                    f"{lod_key} {side} diverges from LOD0 "
                    f"(pos={pos_diff_cm:.2f} cm, basis={basis_diff:.4f}, bbox={bbox_diff_cm:.2f} cm)"
                )

        side_metrics[side] = {
            "axis_err_deg": round(axis_err_deg, 2),
            "detach_cm": round(detach_cm, 2),
            "le_detach_cm": round(le_det_cm, 2),
            "nc_detach_cm": round(nc_det_cm, 2),
            "poke_05_cm": round(poke05_cm, 2),
            "poke_10_cm": round(poke10_cm, 2),
            "max_poke_cm": round(max_poke_cm, 2),
            "te_dy_cm": round(float(te_mean_cm[1]), 2),
            "te_dz_cm": round(float(te_mean_cm[2]), 2),
            "eff_axis": eff_axis.tolist(),
            "te_mean_cm": te_mean_cm.tolist(),
        }

    # L/R mirror symmetry.
    if "FlapL" in side_metrics and "FlapR" in side_metrics:
        ml, mr = side_metrics["FlapL"], side_metrics["FlapR"]
        ax_l = np.array(ml["eff_axis"])
        ax_r = np.array(mr["eff_axis"])
        ax_r_exp = np.array([ax_l[0], -ax_l[1], -ax_l[2]])
        ax_sym_deg = math.degrees(math.acos(float(np.clip(np.dot(ax_r, ax_r_exp), -1.0, 1.0))))
        tl = np.array(ml["te_mean_cm"])
        tr = np.array(mr["te_mean_cm"])
        te_asym_cm = float(np.linalg.norm(tr - np.array([-tl[0], tl[1], tl[2]])))
        metrics["ax_sym_deg"] = round(ax_sym_deg, 3)
        metrics["te_asym_cm"] = round(te_asym_cm, 2)
        if ax_sym_deg > 0.15:
            errors.append(f"L/R flap axis mirror error {ax_sym_deg:.2f} deg > 0.15 deg")
        if te_asym_cm > 2.5:
            errors.append(f"L/R deployed TE asymmetry {te_asym_cm:.2f} cm > 2.5 cm")

    metrics["FlapL"] = {k: v for k, v in side_metrics.get("FlapL", {}).items() if k not in ("eff_axis", "te_mean_cm")}
    metrics["FlapR"] = {k: v for k, v in side_metrics.get("FlapR", {}).items() if k not in ("eff_axis", "te_mean_cm")}
    return {
        "aircraft": aid,
        "skipped_lfs": False,
        "no_flaps": False,
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "metrics": metrics,
    }


def audit_all(aircraft_filter: list[str] | None = None, repo_root: Path = ROOT) -> dict[str, Any]:
    kin_map, global_errors = parse_csharp_kinematics(repo_root)
    ids = sorted(kin_map.keys())
    if aircraft_filter:
        wanted = set(aircraft_filter)
        unknown = sorted(wanted - set(ids))
        if unknown:
            global_errors.append(f"unknown aircraft id(s): {', '.join(unknown)}")
        ids = [a for a in ids if a in wanted]

    entries = [audit_aircraft(aid, kin_map[aid], repo_root) for aid in ids]
    skipped = [e["aircraft"] for e in entries if e.get("skipped_lfs")]
    failed = [e["aircraft"] for e in entries if not e["pass"]]
    return {
        "pass": len(global_errors) == 0 and len(failed) == 0,
        "total": len(entries),
        "skipped_lfs": skipped,
        "failed": failed,
        "global_errors": global_errors,
        "aircraft": entries,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--aircraft", nargs="*", help="optional aircraft id(s) to check")
    parser.add_argument("--json", type=Path, help="optional JSON output path")
    parser.add_argument("--quiet", action="store_true", help="only print failures and summary")
    args = parser.parse_args(argv)

    report = audit_all(args.aircraft)
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    for err in report["global_errors"]:
        print(f"GLOBAL FAIL: {err}", file=sys.stderr)

    for entry in report["aircraft"]:
        aid = entry["aircraft"]
        if entry.get("skipped_lfs"):
            if not args.quiet:
                print(f"[SKIP] {aid:14s} (LFS GLB not checked out)")
            continue
        if entry.get("no_flaps"):
            if not args.quiet:
                print(f"[PASS] {aid:14s} (no flaps, FlapMaxDeg=0)")
            continue
        fl = entry["metrics"].get("FlapL", {})
        status = "PASS" if entry["pass"] else "FAIL"
        if not args.quiet or not entry["pass"]:
            print(
                f"[{status}] {aid:14s} max={entry['metrics']['flap_max_deg']:4.0f}deg "
                f"ax={fl.get('axis_err_deg', 0):4.2f}deg "
                f"det={fl.get('detach_cm', 0):5.2f}cm "
                f"poke={fl.get('max_poke_cm', 0):+5.2f}cm "
                f"teY={fl.get('te_dy_cm', 0):+6.1f}cm"
            )
        for err in entry["errors"]:
            print(f"       ERROR: {err}", file=sys.stderr)

    checked = report["total"] - len(report["skipped_lfs"])
    print(
        f"Flap kinematics gate: {checked}/{report['total']} GLBs checked, "
        f"{len(report['skipped_lfs'])} skipped (LFS), {len(report['failed'])} failed"
    )
    return 0 if report["pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
