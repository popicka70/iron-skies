"""Regression tests for Bf 109 wing-surface cleanliness across all variants (F-2, G-6, K-4).

Guards against the stray 3D ``SlatSeam_L`` / ``SlatSeam_R`` tube defect reported on top
of Bf 109 wings (caused by a fixed-height raycast ignoring 6.5 deg wing dihedral and
draping a dark 14 mm rod diagonally across the upper wing surface, plus baking a dark
AO shadow streak into the wing textures). On a real Bf 109 the stowed Handley-Page
leading-edge slat is flush and represented by the recessed 4K normal/albedo seam alone.

Checks:
1. No stray ``ExteriorHardware`` vertices in the mid-wing span ``1.50 <= |X| <= 4.70``
   outside the port-side Pitot L-mast across ``bf109-f2``, ``bf109-g6``, ``bf109-k4``
   and across LOD0, LOD1, and LOD2.
2. No baked dark AO streak (``AO < 140/255``) on the unobstructed upper mid-wing skin
   (``1.80 <= |X| <= 3.25``, ``1.00 <= Y <= 1.36``, ``Nz >= 0.75``) in ``*_camo_ao.png``.
3. Fleet-wide guard: no shipped aircraft ``*_lod0.glb`` carries a ``SlatSeam*`` node or
   a symmetric thin dark spanwise hardware tube across the mid-wing.

Run: python3 -m unittest tests/python/test_bf109_wing_surface.py -v
"""

from __future__ import annotations

import json
import struct
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
AIRCRAFT_ROOT = ROOT / "game" / "assets" / "aircraft"

BF109_VARIANTS: tuple[tuple[str, str], ...] = (
    ("bf109-f2", "bf109_f2_camo_ao.png"),
    ("bf109-g6", "bf109_camo_ao.png"),
    ("bf109-k4", "bf109k4_camo_ao.png"),
)


def _read_glb(glb_path: Path) -> tuple[dict, bytes]:
    data = glb_path.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF":
        raise AssertionError(f"Invalid GLB header: {glb_path}")
    jlen, jtype = struct.unpack_from("<II", data, 12)
    if jtype != 0x4E4F534A:
        raise AssertionError(f"Missing JSON chunk in {glb_path}")
    gltf = json.loads(data[20 : 20 + jlen].decode("utf-8"))
    boff = 20 + jlen
    blob = b""
    if boff + 8 <= len(data):
        blen, btype = struct.unpack_from("<II", data, boff)
        if btype == 0x004E4942:
            blob = data[boff + 8 : boff + 8 + blen]
    return gltf, blob


def _read_accessor(gltf: dict, blob: bytes, acc_idx: int) -> np.ndarray:
    acc = gltf["accessors"][acc_idx]
    bv = gltf["bufferViews"][acc["bufferView"]]
    comps = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[acc["type"]]
    dt = np.dtype({5120: "<i1", 5121: "<u1", 5122: "<i2", 5123: "<u2", 5125: "<u4", 5126: "<f4"}[acc["componentType"]])
    stride = bv.get("byteStride", dt.itemsize * comps)
    off = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
    count = acc["count"]
    if stride == dt.itemsize * comps:
        return np.frombuffer(blob, dtype=dt, count=count * comps, offset=off).reshape(count, comps)
    out = np.empty((count, comps), dtype=dt)
    for i in range(count):
        out[i] = np.frombuffer(blob, dtype=dt, count=comps, offset=off + i * stride)
    return out


def _node_matrix(node: dict) -> np.ndarray:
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


def _iter_world_primitives(glb_path: Path):
    """Yield (node_name, mat_name, blender_pos, gltf_norm_or_None, uv_or_None, indices) tuples."""
    gltf, blob = _read_glb(glb_path)
    nodes = gltf.get("nodes", [])
    meshes = gltf.get("meshes", [])
    mats = gltf.get("materials", [])
    children = {c for n in nodes for c in n.get("children", [])}
    roots = [i for i in range(len(nodes)) if i not in children]

    def walk(ni: int, parent_m: np.ndarray):
        node = nodes[ni]
        world_m = parent_m @ _node_matrix(node)
        name = node.get("name", "")
        if "mesh" in node:
            for prim in meshes[node["mesh"]]["primitives"]:
                attrs = prim["attributes"]
                pos = _read_accessor(gltf, blob, attrs["POSITION"]).astype(np.float64)
                hom = np.hstack([pos, np.ones((len(pos), 1), dtype=np.float64)])
                w = (world_m @ hom.T).T[:, :3]
                # glTF (+X right, +Y up, +Z aft) -> Blender (+X right, +Y forward, +Z up)
                bl = np.column_stack([w[:, 0], -w[:, 2], w[:, 1]])
                nrm = _read_accessor(gltf, blob, attrs["NORMAL"]) if "NORMAL" in attrs else None
                uv = _read_accessor(gltf, blob, attrs["TEXCOORD_0"]) if "TEXCOORD_0" in attrs else None
                idx = (
                    _read_accessor(gltf, blob, prim["indices"]).reshape(-1, 3)
                    if "indices" in prim
                    else np.arange(len(bl), dtype=np.int32).reshape(-1, 3)
                )
                mat_name = mats[prim["material"]].get("name", "") if "material" in prim else ""
                yield name, mat_name, bl, nrm, uv, idx
        for c in node.get("children", []):
            yield from walk(c, world_m)

    for r in roots:
        yield from walk(r, np.eye(4, dtype=np.float64))


class Bf109WingSurfaceTests(unittest.TestCase):
    def test_no_stray_wing_top_hardware_tubes_on_bf109_lods(self) -> None:
        """Outside wheel wells (|X| <= 1.55), wingtip nav lights (|X| >= 4.70), the port
        Pitot L-mast, and the K-4 underwing port Morane whip, Bf 109 ExteriorHardware must
        have zero stray vertices on the wing across LOD0, LOD1, and LOD2."""
        offenders: list[str] = []
        for aid, _ in BF109_VARIANTS:
            for lod in (0, 1, 2):
                glb_path = AIRCRAFT_ROOT / aid / "model" / f"{aid}_lod{lod}.glb"
                self.assertTrue(glb_path.is_file(), f"Missing {glb_path}")
                for node_name, mat_name, bl, _, _, _ in _iter_world_primitives(glb_path):
                    if node_name != "ExteriorHardware":
                        continue
                    bx, by, bz = bl[:, 0], bl[:, 1], bl[:, 2]
                    in_mid_wing = (np.abs(bx) > 1.55) & (np.abs(bx) < 4.70)
                    in_port_pitot = (bx >= -3.92) & (bx <= -3.78) & (by >= 1.18) & (by <= 1.66)
                    in_k4_morane = (
                        (aid == "bf109-k4")
                        & (bx >= -2.42) & (bx <= -2.34)
                        & (by >= 0.35) & (by <= 0.60)
                        & (bz <= -0.06)
                    )
                    stray = in_mid_wing & ~in_port_pitot & ~in_k4_morane
                    if np.any(stray):
                        pts = bl[stray]
                        offenders.append(
                            f"{aid} LOD{lod} {node_name}/{mat_name}: {int(stray.sum())} stray wing verts "
                            f"X=[{pts[:,0].min():.3f},{pts[:,0].max():.3f}] "
                            f"Y=[{pts[:,1].min():.3f},{pts[:,1].max():.3f}] "
                            f"Z=[{pts[:,2].min():.3f},{pts[:,2].max():.3f}]"
                        )
        self.assertEqual(offenders, [], "Stray Bf 109 wing hardware detected:\n  " + "\n  ".join(offenders))

    def test_no_baked_slat_wire_ao_streak_on_bf109_upper_wings(self) -> None:
        """Removing SlatSeam_L/R requires rebaking AO so no dark shadow stripe remains
        across the unobstructed upper mid-wing (1.80 <= |X| <= 3.25, 1.00 <= Y <= 1.36)."""
        failures: list[str] = []
        for aid, ao_name in BF109_VARIANTS:
            glb_path = AIRCRAFT_ROOT / aid / "model" / f"{aid}_lod0.glb"
            ao_path = AIRCRAFT_ROOT / aid / "model" / "textures" / ao_name
            self.assertTrue(ao_path.is_file(), f"Missing {ao_path}")
            ao = np.asarray(Image.open(ao_path).convert("L"))
            H, W = ao.shape
            samples: list[int] = []
            for node_name, _, bl, nrm, uv, idx in _iter_world_primitives(glb_path):
                if node_name != "ExteriorStatic" or nrm is None or uv is None:
                    continue
                bx, by = bl[:, 0], bl[:, 1]
                nz = nrm[:, 1]  # glTF +Y == Blender +Z
                for tri in idx:
                    if nz[tri].min() < 0.75:
                        continue
                    p0, p1, p2 = bl[tri[0]], bl[tri[1]], bl[tri[2]]
                    if 0.5 * float(np.linalg.norm(np.cross(p1 - p0, p2 - p0))) < 1e-5:
                        continue
                    tx, ty = bx[tri], by[tri]
                    if not (np.all(np.abs(tx) > 1.65) and np.all(np.abs(tx) < 3.45)):
                        continue
                    if not (ty.max() > 1.00 and ty.min() < 1.38):
                        continue
                    tu, tv = uv[tri, 0], uv[tri, 1]
                    for a in np.linspace(0.05, 0.90, 12):
                        for b in np.linspace(0.05, 0.95 - a, 12):
                            c = 1.0 - a - b
                            px = a * tx[0] + b * tx[1] + c * tx[2]
                            py = a * ty[0] + b * ty[1] + c * ty[2]
                            if 1.80 <= abs(px) <= 3.25 and 1.00 <= py <= 1.36:
                                pu = int(np.clip((a * tu[0] + b * tu[1] + c * tu[2]) * W, 0, W - 1))
                                pv = int(np.clip((a * tv[0] + b * tv[1] + c * tv[2]) * H, 0, H - 1))
                                samples.append(int(ao[pv, pu]))
            self.assertGreater(len(samples), 1000, f"{aid}: expected upper-wing AO samples")
            arr = np.array(samples)
            min_ao = int(arr.min())
            p1_ao = float(np.percentile(arr, 1.0))
            # Clean upper-wing skin with panel grooves stays >= 200; baked SlatSeam dropped to ~71 (p1 ~105).
            if min_ao < 160 or p1_ao < 180.0:
                failures.append(f"{aid}: upper mid-wing AO too dark (min={min_ao}, p1={p1_ao:.1f})")
        self.assertEqual(failures, [], "Baked upper-wing AO streak detected:\n  " + "\n  ".join(failures))

    def test_fleet_has_no_slat_seam_tubes_on_wings(self) -> None:
        """Fleet-wide guard: no shipped aircraft carries a SlatSeam node or symmetric dark
        spanwise hardware rod sitting across the mid-wing."""
        offenders: list[str] = []
        for glb_path in sorted(AIRCRAFT_ROOT.glob("*/model/*_lod0.glb")):
            aid = glb_path.parent.parent.name
            for node_name, mat_name, bl, _, _, _ in _iter_world_primitives(glb_path):
                if "slatseam" in node_name.lower():
                    offenders.append(f"{aid}: node {node_name}")
                    continue
                if node_name != "ExteriorHardware" or "dark" not in mat_name.lower():
                    continue
                bx, bz = bl[:, 0], bl[:, 2]
                pos_r = bl[(bx > 1.60) & (bx < 4.50)]
                pos_l = bl[(bx < -1.60) & (bx > -4.50)]
                if len(pos_r) >= 24 and len(pos_l) >= 24:
                    span_r = float(pos_r[:, 0].max() - pos_r[:, 0].min())
                    dz_r = float(pos_r[:, 2].max() - pos_r[:, 2].min())
                    if span_r > 0.80 and dz_r < 0.15:
                        offenders.append(
                            f"{aid}: symmetric dark spanwise wing hardware "
                            f"R X=[{pos_r[:,0].min():.2f},{pos_r[:,0].max():.2f}] dZ={dz_r:.3f}"
                        )
        self.assertEqual(offenders, [], "Fleet wing hardware tubes detected:\n  " + "\n  ".join(offenders))


if __name__ == "__main__":
    unittest.main()
