"""Regression tests for Spitfire split-flap internal clearance and P-47D-25 rear fuselage ellipse.

Guards two visual-review defects from recurring on future geometry rebuilds:
1. Spitfire LF Mk IX (`spitfire-mk9`) and Spitfire F Mk XIVe (`spitfire-mk14`):
   internal split-flap backing (`FlapBack`), moving ribs (`FlapRib`), bay ceiling
   (`FlapBayCeiling`), bay spar (`FlapBaySpar`), and bay ribs (`FlapBayRib`) must stay
   strictly below the fixed upper wing trailing-edge skin (`WingFlapUpper` in
   `ExteriorStatic`) with >= 5.0 mm top clearance and >= 0.5 mm bottom clearance so no
   internal green structure pokes through in cockpit or exterior views.
2. Republic P-47D-25-RE (`p47d-25`):
   the cut-down rear fuselage cross-section behind the bubble canopy (`Y in [-4.65, -1.70]`)
   must follow a smooth continuous upper semi-ellipse from the widest beam up to the spine
   without shoulder steps or a raised dorsal bump (max radial error <= 12 mm).

Run: python3 -m unittest tests/python/test_spitfire_flaps_and_p47_fuselage.py -v
"""

from __future__ import annotations

import json
import struct
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
AIRCRAFT_ROOT = ROOT / "game" / "assets" / "aircraft"


def _load_glb_blender_meshes(glb_path: Path) -> list[tuple[str, str, np.ndarray, np.ndarray]]:
    """Load mesh primitives from a GLB transformed into Blender frame (+X right, +Y nose, +Z up)."""
    data = glb_path.read_bytes()
    magic, _, length = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF":
        raise AssertionError(f"Invalid GLB header: {glb_path}")
    off = 12
    jchunk = b""
    bchunk = b""
    while off < length:
        clen, ctype = struct.unpack_from("<I4s", data, off)
        off += 8
        if ctype == b"JSON":
            jchunk = data[off : off + clen]
        elif ctype == b"BIN\x00":
            bchunk = data[off : off + clen]
        off += clen

    gltf = json.loads(jchunk.decode("utf-8"))
    nodes = gltf.get("nodes", [])
    meshes = gltf.get("meshes", [])
    accessors = gltf.get("accessors", [])
    views = gltf.get("bufferViews", [])
    mats = gltf.get("materials", [])

    comp_map = {5120: "i1", 5121: "u1", 5122: "i2", 5123: "u2", 5125: "u4", 5126: "f4"}
    cnt_map = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}

    def get_acc(idx: int) -> np.ndarray:
        acc = accessors[idx]
        bv = views[acc["bufferView"]]
        dt = np.dtype("<" + comp_map[acc["componentType"]])
        ncomp = cnt_map[acc["type"]]
        stride = bv.get("byteStride", dt.itemsize * ncomp)
        start = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
        count = acc["count"]
        if stride == dt.itemsize * ncomp:
            return np.frombuffer(bchunk, dtype=dt, count=count * ncomp, offset=start).reshape(count, ncomp)
        out = np.empty((count, ncomp), dtype=dt)
        for i in range(count):
            out[i] = np.frombuffer(bchunk, dtype=dt, count=ncomp, offset=start + i * stride)
        return out

    def node_mat(node: dict) -> np.ndarray:
        if "matrix" in node:
            return np.array(node["matrix"], dtype=np.float64).reshape(4, 4).T
        mat = np.eye(4, dtype=np.float64)
        if "translation" in node:
            mat[:3, 3] = node["translation"]
        if "rotation" in node:
            x, y, z, w = node["rotation"]
            mat[:3, :3] = np.array(
                [
                    [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                    [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                    [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
                ],
                dtype=np.float64,
            )
        if "scale" in node:
            mat[:3, :3] *= np.array(node["scale"], dtype=np.float64)[None, :]
        return mat

    children_set = {c for n in nodes for c in n.get("children", [])}
    roots = [i for i in range(len(nodes)) if i not in children_set]
    result: list[tuple[str, str, np.ndarray, np.ndarray]] = []

    def walk(ni: int, parent_m: np.ndarray) -> None:
        node = nodes[ni]
        world_m = parent_m @ node_mat(node)
        name = node.get("name", f"node_{ni}")
        if "mesh" in node:
            for prim in meshes[node["mesh"]]["primitives"]:
                pos = get_acc(prim["attributes"]["POSITION"]).astype(np.float64)
                hom = np.hstack([pos, np.ones((len(pos), 1), dtype=np.float64)])
                w = (world_m @ hom.T).T[:, :3]
                # glTF (+X right, +Y up, +Z aft) -> Blender (+X right, +Y forward, +Z up)
                bl = np.column_stack([w[:, 0], -w[:, 2], w[:, 1]])
                idx = (
                    get_acc(prim["indices"]).reshape(-1, 3)
                    if "indices" in prim
                    else np.arange(len(bl), dtype=np.int32).reshape(-1, 3)
                )
                mat_name = mats[prim["material"]].get("name", "?") if "material" in prim else "none"
                result.append((name, mat_name, bl, idx))
        for c in node.get("children", []):
            walk(c, world_m)

    for r in roots:
        walk(r, np.eye(4, dtype=np.float64))
    return result


def _sample_surface_z(tris: np.ndarray, xs: np.ndarray, ys: np.ndarray, *, upper: bool) -> np.ndarray:
    """Sample highest upward-facing (upper=True) or lowest downward-facing (upper=False) Z at (xs, ys)."""
    nrm = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    tv = tris[nrm[:, 2] > 0] if upper else tris[nrm[:, 2] < 0]
    a, b, c = tv[:, 0, :2], tv[:, 1, :2], tv[:, 2, :2]
    xmin = np.minimum(np.minimum(a[:, 0], b[:, 0]), c[:, 0])
    xmax = np.maximum(np.maximum(a[:, 0], b[:, 0]), c[:, 0])
    ymin = np.minimum(np.minimum(a[:, 1], b[:, 1]), c[:, 1])
    ymax = np.maximum(np.maximum(a[:, 1], b[:, 1]), c[:, 1])

    out = np.full(len(xs), np.nan, dtype=np.float64)
    for i, (xq, yq) in enumerate(zip(xs, ys)):
        cand = (xmin <= xq) & (xq <= xmax) & (ymin <= yq) & (yq <= ymax)
        if not np.any(cand):
            continue
        tvc = tv[cand]
        ac, bc, cc = tvc[:, 0, :2], tvc[:, 1, :2], tvc[:, 2, :2]
        v0 = cc - ac
        v1 = bc - ac
        v2 = np.array([xq, yq], dtype=np.float64) - ac
        d00 = (v0 * v0).sum(axis=1)
        d01 = (v0 * v1).sum(axis=1)
        d11 = (v1 * v1).sum(axis=1)
        d20 = (v2 * v0).sum(axis=1)
        d21 = (v2 * v1).sum(axis=1)
        denom = d00 * d11 - d01 * d01
        ok = np.abs(denom) > 1e-12
        safe_d = np.where(ok, denom, 1.0)
        u = np.where(ok, (d11 * d20 - d01 * d21) / safe_d, -1.0)
        w = np.where(ok, (d00 * d21 - d01 * d20) / safe_d, -1.0)
        hit = ok & (u >= -1e-4) & (w >= -1e-4) & (u + w <= 1.0 + 1e-4)
        if np.any(hit):
            tvh = tvc[hit]
            uh = u[hit]
            wh = w[hit]
            zs = (1.0 - uh - wh) * tvh[:, 0, 2] + wh * tvh[:, 1, 2] + uh * tvh[:, 2, 2]
            out[i] = zs.max() if upper else zs.min()
    return out


class SpitfireFlapsAndP47FuselageTests(unittest.TestCase):
    def test_spitfire_split_flap_internal_structure_clears_wing_skins(self) -> None:
        for aid in ("spitfire-mk9", "spitfire-mk14"):
            with self.subTest(aircraft=aid):
                glb = AIRCRAFT_ROOT / aid / "model" / f"{aid}_lod0.glb"
                self.assertTrue(glb.is_file(), f"Missing LOD0 GLB: {glb}")
                parts = _load_glb_blender_meshes(glb)

                ext_tris = np.concatenate(
                    [v[idx] for n, m, v, idx in parts if n == "ExteriorStatic" and m == "airframe"],
                    axis=0,
                )
                flap_skin_tris = np.concatenate(
                    [v[idx] for n, m, v, idx in parts if n in ("FlapL", "FlapR") and m == "airframe"],
                    axis=0,
                )
                flap_r_v = np.vstack([v for n, _, v, _ in parts if n == "FlapR"])
                x0, x1 = float(flap_r_v[:, 0].min()), float(flap_r_v[:, 0].max())
                y0, y1 = float(flap_r_v[:, 1].min()), float(flap_r_v[:, 1].max())

                checked_parts = 0
                for n, m, v, _ in parts:
                    if n not in ("FlapL", "FlapR", "ExteriorHardware"):
                        continue
                    if m not in ("wheel_well", "wheel_well_rib"):
                        continue
                    in_box = (
                        (np.abs(v[:, 0]) >= x0 - 0.05)
                        & (np.abs(v[:, 0]) <= x1 + 0.05)
                        & (v[:, 1] >= y0 - 0.05)
                        & (v[:, 1] <= y1 + 0.05)
                    )
                    pts = v[in_box]
                    if len(pts) == 0:
                        continue
                    checked_parts += 1

                    z_up = _sample_surface_z(ext_tris, pts[:, 0], pts[:, 1], upper=True)
                    uncovered = int(np.isnan(z_up).sum())
                    self.assertEqual(
                        uncovered,
                        0,
                        f"{aid} {n}[{m}] has {uncovered} flap-cavity vertices outside WingFlapUpper cover",
                    )
                    top_clearance_mm = float(np.min(z_up - pts[:, 2]) * 1000.0)
                    self.assertGreaterEqual(
                        top_clearance_mm,
                        5.0,
                        f"{aid} {n}[{m}] pokes within {top_clearance_mm:.1f} mm of WingFlapUpper (need >= 5.0 mm)",
                    )

                    z_lo = _sample_surface_z(flap_skin_tris, pts[:, 0], pts[:, 1], upper=False)
                    valid_lo = ~np.isnan(z_lo)
                    if np.any(valid_lo):
                        bot_clearance_mm = float(np.min(pts[valid_lo, 2] - z_lo[valid_lo]) * 1000.0)
                        self.assertGreaterEqual(
                            bot_clearance_mm,
                            0.5,
                            f"{aid} {n}[{m}] pokes within {bot_clearance_mm:.1f} mm of FlapOuter lower skin",
                        )

                self.assertGreaterEqual(checked_parts, 4, f"{aid}: expected internal flap/bay meshes")

    def test_p47d_rear_fuselage_cross_section_is_smoothly_elliptical(self) -> None:
        glb = AIRCRAFT_ROOT / "p47d-25" / "model" / "p47d-25_lod0.glb"
        self.assertTrue(glb.is_file(), f"Missing LOD0 GLB: {glb}")
        parts = _load_glb_blender_meshes(glb)
        fuse_tris = np.concatenate(
            [
                v[idx]
                for n, m, v, idx in parts
                if n in ("FuselageFront", "FuselageCenter", "FuselageRear") and m == "airframe"
            ],
            axis=0,
        )

        # Stations aft of the bubble canopy tail (Y=-1.52) to the vertical fin root (Y=-4.75)
        for yq in (-1.70, -2.00, -2.30, -2.70, -3.10, -3.50, -3.90, -4.30, -4.65):
            y0s = fuse_tris[:, 0, 1] - yq
            y1s = fuse_tris[:, 1, 1] - yq
            y2s = fuse_tris[:, 2, 1] - yq
            cross = ~(((y0s > 0) & (y1s > 0) & (y2s > 0)) | ((y0s < 0) & (y1s < 0) & (y2s < 0)))
            pts: list[tuple[float, float]] = []
            for tri in fuse_tris[cross]:
                for i0, i1 in ((0, 1), (1, 2), (2, 0)):
                    d0, d1 = float(tri[i0, 1] - yq), float(tri[i1, 1] - yq)
                    if (d0 <= 0.0 <= d1) or (d1 <= 0.0 <= d0):
                        if abs(d1 - d0) > 1e-9:
                            t = -d0 / (d1 - d0)
                            p = tri[i0] + t * (tri[i1] - tri[i0])
                            pts.append((float(p[0]), float(p[2])))
            self.assertGreaterEqual(len(pts), 24, f"p47d-25 Y={yq:.2f}: too few section points")
            arr = np.asarray(pts, dtype=np.float64)
            absx = np.abs(arr[:, 0])
            rx = float(absx.max())
            zw = float(arr[absx >= 0.96 * rx, 1].mean())
            zt = float(arr[:, 1].max())
            rz_up = zt - zw
            self.assertGreater(rz_up, 0.20, f"p47d-25 Y={yq:.2f}: unexpectedly flat upper arch")

            upper = arr[arr[:, 1] > zw + 0.05]
            norm_r = np.hypot(upper[:, 0] / rx, (upper[:, 1] - zw) / rz_up)
            max_err_mm = float(np.max(np.abs(norm_r - 1.0)) * min(rx, rz_up) * 1000.0)
            self.assertLessEqual(
                max_err_mm,
                12.0,
                f"p47d-25 Y={yq:.2f} deviates {max_err_mm:.1f} mm from smooth upper ellipse (limit 12.0 mm)",
            )


if __name__ == "__main__":
    unittest.main()
