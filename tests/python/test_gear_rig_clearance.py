"""Fleet-wide landing gear rig integrity and retracted-gear clearance tests.

Guards against owner-reported bugs where hand-rolled undercarriage joins inboard
belly doors to ``GearMainL/R``, causing them to swing up above the wing beside the
cockpit when retracted (e.g. ``a6m2`` pre-Spec-0136 fix, +1.039 m poke-through).

Runs purely in Python/NumPy without Blender across every aircraft shipping ``gear.json``.

Run: python3 -m unittest tests/python/test_gear_rig_clearance.py -v
"""

from __future__ import annotations

import json
import struct
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
AIRCRAFT_ROOT = ROOT / "game" / "assets" / "aircraft"
sys.path.insert(0, str(ROOT / "tools"))

import gear_kinematics as gk  # noqa: E402

SAMPLE_TIMES = (0.0, 0.25, 0.50, 0.75, 1.0)
MAX_POKE_ABOVE_SKIN_M = 0.020
PIVOT_CLEARANCE_M = 0.030

_COMP_DTYPES = {
    5120: "<i1",
    5121: "<u1",
    5122: "<i2",
    5123: "<u2",
    5125: "<u4",
    5126: "<f4",
}
_TYPE_COUNTS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def _load_glb(path: Path) -> tuple[dict, bytes]:
    data = path.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF":
        raise AssertionError(f"Invalid GLB header: {path}")
    json_len, json_type = struct.unpack_from("<II", data, 12)
    if json_type != 0x4E4F534A:
        raise AssertionError(f"Missing JSON chunk in {path}")
    gltf = json.loads(data[20 : 20 + json_len].decode("utf-8"))
    bin_off = 20 + json_len
    bin_data = b""
    if bin_off + 8 <= len(data):
        bin_len, bin_type = struct.unpack_from("<II", data, bin_off)
        if bin_type == 0x004E4942:
            bin_data = data[bin_off + 8 : bin_off + 8 + bin_len]
    return gltf, bin_data


def _read_accessor(gltf: dict, blob: bytes, idx: int) -> np.ndarray:
    acc = gltf["accessors"][idx]
    bv = gltf["bufferViews"][acc["bufferView"]]
    off = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    cnt = acc["count"]
    nc = _TYPE_COUNTS[acc["type"]]
    dt = np.dtype(_COMP_DTYPES[acc["componentType"]])
    stride = bv.get("byteStride", dt.itemsize * nc)
    if stride == dt.itemsize * nc:
        arr = np.frombuffer(blob, dtype=dt, count=cnt * nc, offset=off)
        return arr.reshape(cnt, nc) if nc > 1 else arr
    out = np.empty((cnt, nc), dtype=dt)
    for i in range(cnt):
        out[i] = np.frombuffer(blob, dtype=dt, count=nc, offset=off + i * stride)
    return out if nc > 1 else out[:, 0]


def _mat4_from_node(node: dict) -> np.ndarray:
    if "matrix" in node:
        return np.array(node["matrix"], dtype=np.float64).reshape(4, 4).T
    t = node.get("translation", (0.0, 0.0, 0.0))
    x, y, z, w = node.get("rotation", (0.0, 0.0, 0.0, 1.0))
    s = node.get("scale", (1.0, 1.0, 1.0))
    rot = np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ],
        dtype=np.float64,
    )
    mat = np.eye(4, dtype=np.float64)
    mat[:3, :3] = rot * np.asarray(s, dtype=np.float64)[None, :]
    mat[:3, 3] = t
    return mat


def _world_transforms(nodes: list[dict], parent_of: dict[int, int]) -> list[np.ndarray]:
    cache: dict[int, np.ndarray] = {}

    def get(idx: int) -> np.ndarray:
        if idx not in cache:
            local = _mat4_from_node(nodes[idx])
            parent = parent_of.get(idx)
            cache[idx] = (get(parent) @ local) if parent is not None else local
        return cache[idx]

    return [get(i) for i in range(len(nodes))]


def _gear_node_names(spec: dict) -> set[str]:
    names: set[str] = set()
    for leg in spec["legs"]:
        for mover in leg["movers"]:
            names.add(mover["node"])
        for link in leg.get("links", ()):
            names.add(link["node"])
            names.add(link["node2"])
    return names


def _rigged_aircraft_dirs() -> list[Path]:
    return sorted(
        p.parent
        for p in AIRCRAFT_ROOT.glob("*/gear.json")
        if p.is_file() and (p.parent / "model" / f"{p.parent.name}_lod0.glb").is_file()
    )


def _triangle_max_y(tris: np.ndarray, pts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Return (any_hit, max_y) across vertical XZ rays at each point in ``pts``.

    Filters ``tris`` once against the union XZ bounds of ``pts`` and precomputes
    barycentric terms once for fast chunked evaluation across all timesteps.
    """
    n = len(pts)
    any_hit_all = np.zeros(n, dtype=bool)
    max_y_all = np.full(n, -1e9, dtype=np.float64)
    if n == 0 or len(tris) == 0:
        return any_hit_all, max_y_all

    bmin, bmax = pts.min(axis=0), pts.max(axis=0)
    t_xmin = tris[:, :, 0].min(axis=1)
    t_xmax = tris[:, :, 0].max(axis=1)
    t_zmin = tris[:, :, 2].min(axis=1)
    t_zmax = tris[:, :, 2].max(axis=1)
    sub = tris[
        (t_xmax >= bmin[0]) & (t_xmin <= bmax[0]) & (t_zmax >= bmin[2]) & (t_zmin <= bmax[2])
    ]
    if len(sub) == 0:
        return any_hit_all, max_y_all

    sx0, sz0 = sub[:, 0, 0], sub[:, 0, 2]
    v0x, v0z = sub[:, 2, 0] - sx0, sub[:, 2, 2] - sz0
    v1x, v1z = sub[:, 1, 0] - sx0, sub[:, 1, 2] - sz0
    d00 = v0x * v0x + v0z * v0z
    d01 = v0x * v1x + v0z * v1z
    d11 = v1x * v1x + v1z * v1z
    den = d00 * d11 - d01 * d01
    ok = np.abs(den) > 1e-12
    if not np.any(ok):
        return any_hit_all, max_y_all

    sub, sx0, sz0 = sub[ok], sx0[ok], sz0[ok]
    v0x, v0z, v1x, v1z = v0x[ok], v0z[ok], v1x[ok], v1z[ok]
    d00, d01, d11 = d00[ok], d01[ok], d11[ok]
    inv_d = 1.0 / den[ok]
    sy0 = sub[:, 0, 1]
    dy0 = sub[:, 2, 1] - sy0
    dy1 = sub[:, 1, 1] - sy0
    tx0 = sub[:, :, 0].min(axis=1)
    tx1 = sub[:, :, 0].max(axis=1)
    tz0 = sub[:, :, 2].min(axis=1)
    tz1 = sub[:, :, 2].max(axis=1)

    # Sort points by X so each 256-point slice covers a narrow XZ band and touches few triangles.
    order = np.argsort(pts[:, 0])
    spts = pts[order]
    for s0 in range(0, n, 256):
        s1 = min(n, s0 + 256)
        chunk = spts[s0:s1]
        cmin, cmax = chunk.min(axis=0), chunk.max(axis=0)
        mask = (tx1 >= cmin[0]) & (tx0 <= cmax[0]) & (tz1 >= cmin[2]) & (tz0 <= cmax[2])
        if not np.any(mask):
            continue
        v2x = chunk[:, 0:1] - sx0[None, mask]
        v2z = chunk[:, 2:3] - sz0[None, mask]
        d02 = v0x[None, mask] * v2x + v0z[None, mask] * v2z
        d12 = v1x[None, mask] * v2x + v1z[None, mask] * v2z
        inv_dm = inv_d[None, mask]
        u = (d11[None, mask] * d02 - d01[None, mask] * d12) * inv_dm
        v = (d00[None, mask] * d12 - d01[None, mask] * d02) * inv_dm
        hit = (u >= -1e-4) & (v >= -1e-4) & (u + v <= 1.0 + 1e-4)
        any_h = hit.any(axis=1)
        if not np.any(any_h):
            continue
        ys = sy0[None, mask] + u * dy0[None, mask] + v * dy1[None, mask]
        out_idx = order[s0:s1]
        any_hit_all[out_idx] = any_h
        max_y_all[out_idx] = np.where(hit, ys, -1e9).max(axis=1)

    return any_hit_all, max_y_all


def _prepare_aircraft_geometry(ac_dir: Path) -> tuple[dict, np.ndarray, list[tuple[str, int, str, bool, np.ndarray]], list[np.ndarray], list[bool]]:
    spec = gk.load(ac_dir / "gear.json")
    gltf, blob = _load_glb(ac_dir / "model" / f"{ac_dir.name}_lod0.glb")
    nodes = gltf.get("nodes", [])
    meshes = gltf.get("meshes", [])
    materials = gltf.get("materials", [])
    parent_of = {ch: i for i, n in enumerate(nodes) for ch in n.get("children", ())}
    rest_world = _world_transforms(nodes, parent_of)

    gear_nodes: dict[str, tuple[int, bool]] = {}
    leg_moving: list[bool] = []
    leg_pivots: list[np.ndarray] = []
    for li, leg in enumerate(spec["legs"]):
        leg_moving.append(any("deg" in m or "move" in m for m in leg["movers"]))
        leg_pivots.append(np.asarray(leg["movers"][0]["pivot"], dtype=np.float64))
        for mover in leg["movers"]:
            gear_nodes[mover["node"]] = (li, bool(mover.get("airframe")))
        for link in leg.get("links", ()):
            gear_nodes[link["node"]] = (li, False)
            gear_nodes[link["node2"]] = (li, False)

    node_gear_root: dict[int, tuple[int, str, bool] | None] = {}
    for i in range(len(nodes)):
        cur: int | None = i
        found = None
        while cur is not None:
            nm = nodes[cur].get("name", "")
            if nm in gear_nodes:
                li, is_door = gear_nodes[nm]
                found = (li, nm, is_door)
                break
            cur = parent_of.get(cur)
        node_gear_root[i] = found

    skin_tris_list: list[np.ndarray] = []
    for i, node in enumerate(nodes):
        if "mesh" not in node or node_gear_root[i] is not None:
            continue
        if node.get("name", "").startswith("ExteriorGearBay"):
            continue
        mat = rest_world[i]
        for prim in meshes[node["mesh"]].get("primitives", []):
            mi = prim.get("material")
            mname = materials[mi].get("name", "") if mi is not None and mi < len(materials) else ""
            if "airframe" not in mname:
                continue
            pos = (_read_accessor(gltf, blob, prim["attributes"]["POSITION"]).astype(np.float64) @ mat[:3, :3].T) + mat[:3, 3]
            idx = _read_accessor(gltf, blob, prim["indices"]).astype(np.int64).reshape(-1, 3)
            skin_tris_list.append(pos[idx])
    skin_tris = np.concatenate(skin_tris_list, axis=0)

    poses0: dict[str, np.ndarray] = {}
    for leg in spec["legs"]:
        poses0.update(gk.pose(leg, 0.0)[0])

    gear_meshes: list[tuple[str, int, str, bool, np.ndarray]] = []
    for i, node in enumerate(nodes):
        if "mesh" not in node or node_gear_root[i] is None:
            continue
        li, gname, is_airframe_door = node_gear_root[i]
        m_rel = np.linalg.inv(poses0[gname]) @ rest_world[i]
        ctrs = []
        for prim in meshes[node["mesh"]].get("primitives", []):
            if "POSITION" not in prim["attributes"]:
                continue
            pos = (_read_accessor(gltf, blob, prim["attributes"]["POSITION"]).astype(np.float64) @ m_rel[:3, :3].T) + m_rel[:3, 3]
            idx = _read_accessor(gltf, blob, prim["indices"]).astype(np.int64).reshape(-1, 3)
            ctrs.append(pos[idx].mean(axis=1))
        if not ctrs:
            continue
        pts = np.vstack(ctrs)
        _, uniq = np.unique(np.round(pts * 50.0).astype(np.int32), axis=0, return_index=True)
        gear_meshes.append((node.get("name", ""), li, gname, is_airframe_door, pts[uniq]))

    return spec, skin_tris, gear_meshes, leg_pivots, leg_moving


class GearRigClearanceTests(unittest.TestCase):
    def test_all_gear_json_nodes_exist_across_all_lods(self) -> None:
        ac_dirs = _rigged_aircraft_dirs()
        self.assertGreaterEqual(len(ac_dirs), 47)
        missing: list[str] = []
        for ac_dir in ac_dirs:
            expected = _gear_node_names(gk.load(ac_dir / "gear.json"))
            for lod in (0, 1, 2):
                glb_path = ac_dir / "model" / f"{ac_dir.name}_lod{lod}.glb"
                self.assertTrue(glb_path.is_file(), f"Missing {glb_path}")
                gltf, _ = _load_glb(glb_path)
                present = {n.get("name", "") for n in gltf.get("nodes", [])}
                absent = sorted(expected - present)
                if absent:
                    missing.append(f"{ac_dir.name} LOD{lod}: missing {absent}")
        self.assertEqual(missing, [], "Missing gear.json nodes in GLBs:\n  " + "\n  ".join(missing))

    def test_no_retracting_gear_part_pokes_above_airframe_skin(self) -> None:
        failures: list[str] = []
        for ac_dir in _rigged_aircraft_dirs():
            spec, skin_tris, gear_meshes, leg_pivots, leg_moving = _prepare_aircraft_geometry(ac_dir)
            chunks: list[np.ndarray] = []
            meta: list[tuple[float, str]] = []
            for t in SAMPLE_TIMES:
                poses_t: dict[str, np.ndarray] = {}
                shown_t: dict[str, bool] = {}
                for leg in spec["legs"]:
                    w, s, _ = gk.pose(leg, t)
                    poses_t.update(w)
                    shown_t.update(s)
                for name, li, gname, _is_door, pts in gear_meshes:
                    if not leg_moving[li] or not shown_t.get(gname, True):
                        continue
                    mat = poses_t[gname]
                    wpts = (pts @ mat[:3, :3].T) + mat[:3, 3]
                    wpts = wpts[np.linalg.norm(wpts - leg_pivots[li], axis=1) > PIVOT_CLEARANCE_M]
                    if len(wpts) == 0:
                        continue
                    chunks.append(wpts)
                    meta.append((t, name))
            if not chunks:
                continue
            all_pts = np.vstack(chunks)
            hit, ymax = _triangle_max_y(skin_tris, all_pts)
            if not np.any(hit):
                continue
            above = np.where(hit, all_pts[:, 1] - ymax, -1e9)
            idx = int(np.argmax(above))
            if above[idx] > MAX_POKE_ABOVE_SKIN_M:
                off = 0
                bad_t, bad_name = meta[-1]
                for chunk, (t, name) in zip(chunks, meta):
                    if idx < off + len(chunk):
                        bad_t, bad_name = t, name
                        break
                    off += len(chunk)
                pt = [round(float(v), 3) for v in all_pts[idx]]
                failures.append(
                    f"{ac_dir.name}: t={bad_t:.2f} {bad_name} +{above[idx]:.3f} m at {pt} (skin_top={ymax[idx]:.3f})"
                )
        self.assertEqual(
            failures,
            [],
            "Retracting gear protrudes above upper airframe skin:\n  " + "\n  ".join(failures),
        )

    def test_a6m2_gear_doors_are_spec_0136_and_flush(self) -> None:
        ac_dir = AIRCRAFT_ROOT / "a6m2"
        spec, skin_tris, gear_meshes, leg_pivots, _leg_moving = _prepare_aircraft_geometry(ac_dir)
        self.assertEqual(spec.get("source"), "art/aircraft/a6m2/gear.toml")

        gltf, _ = _load_glb(ac_dir / "model" / "a6m2_lod0.glb")
        nodes = gltf.get("nodes", [])
        parent_of = {ch: i for i, n in enumerate(nodes) for ch in n.get("children", ())}
        by_name = {n.get("name", ""): i for i, n in enumerate(nodes)}
        for door_name, leg_name in (("GearInnerDoorL", "GearMainL"), ("GearInnerDoorR", "GearMainR")):
            self.assertIn(door_name, by_name, f"Missing {door_name} in a6m2_lod0.glb")
            cur = parent_of.get(by_name[door_name])
            while cur is not None:
                self.assertNotEqual(nodes[cur].get("name"), leg_name, f"{door_name} must not be parented under {leg_name}")
                cur = parent_of.get(cur)

        movers = {m["node"]: m for leg in spec["legs"] for m in leg["movers"]}
        for door_name in ("GearInnerDoorL", "GearInnerDoorR"):
            self.assertTrue(movers[door_name].get("airframe"), f"{door_name} must be airframe-hinged")

        poses_1: dict[str, np.ndarray] = {}
        shown_1: dict[str, bool] = {}
        for leg in spec["legs"]:
            w, s, _ = gk.pose(leg, 1.0)
            poses_1.update(w)
            shown_1.update(s)

        chunks: list[np.ndarray] = []
        chunk_names: list[str] = []
        for name, li, gname, _is_door, pts in gear_meshes:
            if not shown_1.get(gname, True):
                continue
            mat = poses_1[gname]
            wpts = (pts @ mat[:3, :3].T) + mat[:3, 3]
            if gname in ("GearInnerDoorL", "GearInnerDoorR"):
                ymin_d = float(wpts[:, 1].min())
                ymax_d = float(wpts[:, 1].max())
                self.assertGreaterEqual(
                    ymin_d, -0.62, f"a6m2 retracted {name} hangs too low ({ymin_d:.3f} m)"
                )
                self.assertLessEqual(
                    ymax_d, -0.45, f"a6m2 retracted {name} sits too high ({ymax_d:.3f} m)"
                )
            elif li in (0, 1):
                ymin_m = float(wpts[:, 1].min())
                self.assertGreaterEqual(
                    ymin_m, -0.62, f"a6m2 retracted main part {name} hangs too low ({ymin_m:.3f} m)"
                )
            elif li == 2:
                ymin_t = float(wpts[:, 1].min())
                # FuselageRear bottom reaches -0.537 m at the forward tail-door edge.
                self.assertGreaterEqual(
                    ymin_t, -0.55, f"a6m2 retracted tail part {name} hangs too low ({ymin_t:.3f} m)"
                )
            wpts_chk = wpts[np.linalg.norm(wpts - leg_pivots[li], axis=1) > PIVOT_CLEARANCE_M]
            if len(wpts_chk) > 0:
                chunks.append(wpts_chk)
                chunk_names.append(name)

        self.assertTrue(chunks, "Expected active retracted gear geometry on a6m2")
        all_pts = np.vstack(chunks)
        hit, ymax = _triangle_max_y(skin_tris, all_pts)
        if np.any(hit):
            above = np.where(hit, all_pts[:, 1] - ymax, -1e9)
            idx = int(np.argmax(above))
            self.assertLessEqual(
                float(above[idx]),
                MAX_POKE_ABOVE_SKIN_M,
                f"a6m2 retracted gear pokes {above[idx]:.3f} m above upper skin at {all_pts[idx].tolist()} (skin_top={ymax[idx]:.3f})",
            )


if __name__ == "__main__":
    unittest.main()
