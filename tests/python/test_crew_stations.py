"""Unit tests for tools/check_crew_stations.py (Spec 0095 / ADR-0046)."""

from __future__ import annotations

import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "tools"))

import check_crew_stations as ccs  # noqa: E402


def _write_synthetic_glb(
    path: Path,
    nodes: list[dict],
    meshes_data: list[tuple[np.ndarray, np.ndarray, int | None]] | None = None,
    materials: list[dict] | None = None,
    pad_bytes: int = 0,
) -> None:
    """Write a minimal valid glTF 2.0 binary (.glb) for unit tests (no Blender needed)."""
    meshes_data = meshes_data or []
    materials = materials or []
    bin_chunks = bytearray()
    buffer_views: list[dict] = []
    accessors: list[dict] = []
    meshes: list[dict] = []

    def add_view(raw: bytes, target: int) -> int:
        while len(bin_chunks) % 4 != 0:
            bin_chunks.append(0)
        offset = len(bin_chunks)
        bin_chunks.extend(raw)
        bv_idx = len(buffer_views)
        buffer_views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(raw), "target": target})
        return bv_idx

    for verts, indices, mat_idx in meshes_data:
        v_arr = np.asarray(verts, dtype=np.float32)
        i_arr = np.asarray(indices, dtype=np.uint16).reshape(-1)
        v_bv = add_view(v_arr.tobytes(), 34962)
        v_acc = len(accessors)
        accessors.append({
            "bufferView": v_bv,
            "componentType": 5126,
            "count": len(v_arr),
            "type": "VEC3",
            "min": v_arr.min(axis=0).tolist(),
            "max": v_arr.max(axis=0).tolist(),
        })
        i_bv = add_view(i_arr.tobytes(), 34963)
        i_acc = len(accessors)
        accessors.append({
            "bufferView": i_bv,
            "componentType": 5123,
            "count": len(i_arr),
            "type": "SCALAR",
        })
        prim: dict = {"attributes": {"POSITION": v_acc}, "indices": i_acc, "mode": 4}
        if mat_idx is not None:
            prim["material"] = mat_idx
        meshes.append({"primitives": [prim]})

    if pad_bytes > 0:
        bin_chunks.extend(b"\x00" * pad_bytes)
    while len(bin_chunks) % 4 != 0:
        bin_chunks.append(0)

    # Top-level scene roots are all nodes not referenced as anyone's child
    referenced = {c for n in nodes for c in n.get("children", [])}
    roots = [i for i in range(len(nodes)) if i not in referenced]

    gltf: dict = {
        "asset": {"version": "2.0"},
        "scene": 0,
        "scenes": [{"nodes": roots}],
        "nodes": nodes,
    }
    if meshes:
        gltf["meshes"] = meshes
        gltf["accessors"] = accessors
        gltf["bufferViews"] = buffer_views
        gltf["buffers"] = [{"byteLength": len(bin_chunks)}]
    if materials:
        gltf["materials"] = materials

    json_bytes = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    while len(json_bytes) % 4 != 0:
        json_bytes += b" "

    total_len = 12 + 8 + len(json_bytes) + (8 + len(bin_chunks) if bin_chunks else 0)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, total_len))
        f.write(struct.pack("<II", len(json_bytes), 0x4E4F534A))
        f.write(json_bytes)
        if bin_chunks:
            f.write(struct.pack("<II", len(bin_chunks), 0x004E4942))
            f.write(bin_chunks)


def _quad_z(z: float, half: float = 0.25) -> tuple[np.ndarray, np.ndarray]:
    """Axis-aligned quad centered at (0, 0, z) perpendicular to glTF Z."""
    verts = np.array([
        [-half, -half, z],
        [half, -half, z],
        [half, half, z],
        [-half, half, z],
    ], dtype=np.float32)
    indices = np.array([0, 1, 2, 0, 2, 3], dtype=np.uint16)
    return verts, indices


def _make_valid_station_glb(
    path: Path,
    *,
    include_blocker_z: float | None = None,
    blocker_transparent: bool = False,
    missing_nodes: set[str] | None = None,
    detach_pitch: bool = False,
    pad_bytes: int = 0,
) -> None:
    """Build a synthetic multi-station GLB (top twin gyro, dorsal drum, bombardier, radar_op)."""
    missing = missing_nodes or set()
    materials = [
        {"name": "opaque_wall", "alphaMode": "OPAQUE", "pbrMetallicRoughness": {"baseColorFactor": [0.2, 0.2, 0.2, 1.0]}},
        {"name": "perspex_clear", "alphaMode": "BLEND", "pbrMetallicRoughness": {"baseColorFactor": [0.7, 0.8, 0.8, 0.08]}},
        {"name": "sight_combiner_glass", "alphaMode": "BLEND", "pbrMetallicRoughness": {"baseColorFactor": [0.5, 0.8, 0.7, 0.10]}},
    ]
    meshes: list[tuple[np.ndarray, np.ndarray, int | None]] = [
        (*_quad_z(-0.20, 0.05), 2),  # mesh 0: transparent SightCombiner quad at -0.20 m
    ]
    blocker_mesh_idx: int | None = None
    if include_blocker_z is not None:
        blocker_mesh_idx = len(meshes)
        meshes.append((*_quad_z(include_blocker_z, 0.30), 1 if blocker_transparent else 0))

    nodes: list[dict] = []

    def add_node(name: str, **kwargs) -> int | None:
        if name in missing:
            return None
        idx = len(nodes)
        nodes.append({"name": name, **kwargs})
        return idx

    def link(parent_idx: int | None, child_idx: int | None) -> None:
        if parent_idx is not None and child_idx is not None:
            nodes[parent_idx].setdefault("children", []).append(child_idx)

    # Station 1: top (2 barrels, ComputingGyro sight)
    top_root = add_node("Station_top_Root", translation=[0.0, 0.0, 0.0])
    top_yaw = add_node("TurretYaw_top")
    top_pitch = add_node("TurretPitch_top")
    link(top_root, top_yaw)
    if not detach_pitch:
        link(top_yaw, top_pitch)
    for b in range(2):
        rec = add_node(f"BarrelRecoil_top_{b}", translation=[(-0.12 if b == 0 else 0.12), 0.0, -0.3])
        muz = add_node(f"MuzzleRef_top_{b}", translation=[0.0, 0.0, -0.9])
        link(top_pitch, rec)
        link(rec, muz)
    link(top_pitch, add_node("SightCombiner_top", mesh=0))
    link(top_pitch, add_node("EyeTrack_top", translation=[0.0, 0.0, 0.35]))
    link(top_pitch, add_node("EyeAds_top", translation=[0.0, 0.0, 0.15]))
    if blocker_mesh_idx is not None:
        link(top_root, add_node("TestWall_top", mesh=blocker_mesh_idx))

    # Station 2: dorsal (1 barrel, drum feed, spider sight)
    d_root = add_node("Station_dorsal_Root", translation=[5.0, 0.0, 0.0])
    d_yaw = add_node("TurretYaw_dorsal")
    d_pitch = add_node("TurretPitch_dorsal")
    link(d_root, d_yaw)
    link(d_yaw, d_pitch)
    d_rec = add_node("BarrelRecoil_dorsal_0")
    link(d_pitch, d_rec)
    link(d_rec, add_node("MuzzleRef_dorsal_0", translation=[0.0, 0.0, -0.7]))
    link(d_pitch, add_node("MagazineDrum_dorsal"))
    link(d_pitch, add_node("ChargingHandle_dorsal"))
    link(d_pitch, add_node("EyeTrack_dorsal", translation=[0.0, 0.0, 0.30]))
    link(d_pitch, add_node("EyeAds_dorsal", translation=[0.0, 0.0, 0.12]))

    # Station 3: bombardier
    b_root = add_node("Station_bombardier_Root", translation=[10.0, 0.0, 0.0])
    link(b_root, add_node("EyeTrack_bombardier", translation=[0.0, 0.0, 0.25]))

    # Station 4: radar_op (crew.json observer)
    r_root = add_node("Station_radar_op_Root", translation=[15.0, 0.0, 0.0])
    link(r_root, add_node("EyeTrack_radar_op", translation=[0.0, 0.0, 0.25]))

    _write_synthetic_glb(path, nodes, meshes, materials, pad_bytes=pad_bytes)


class CrewStationsValidatorTests(unittest.TestCase):
    def test_live_fleet_passes_default_mode(self) -> None:
        errors, _warnings, stats = ccs.check_fleet(REPO_ROOT, require_all=False)
        self.assertEqual(errors, [], f"unexpected fleet errors: {errors}")
        self.assertGreaterEqual(stats["aircraft"], 33)
        self.assertGreaterEqual(stats["mounts"], 40)

    def test_wrap_safe_arc_contains(self) -> None:
        # Rear-wrapping [100, 260] covers both starboard (+140) and port (-140 == +220)
        self.assertTrue(ccs.arc_contains(100.0, 260.0, 180.0))
        self.assertTrue(ccs.arc_contains(100.0, 260.0, -140.0))
        self.assertTrue(ccs.arc_contains(100.0, 260.0, 120.0))
        self.assertFalse(ccs.arc_contains(100.0, 260.0, 0.0))
        self.assertFalse(ccs.arc_contains(100.0, 260.0, -90.0))
        self.assertFalse(ccs.arc_contains(100.0, 260.0, 90.0))
        # Full 360 arc
        self.assertTrue(ccs.arc_contains(-180.0, 180.0, -179.0))
        self.assertTrue(ccs.arc_contains(-180.0, 180.0, 0.0))

    def test_ar234_invariant_rejects_gunners_or_wrong_posture(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ad = Path(td) / "ar234-b2"
            ad.mkdir()
            (ad / "aircraft.json").write_text("{}", encoding="utf-8")
            (ad / "bombing.json").write_text(json.dumps({"sight": "Lotfe7K", "station": {"posture": "prone"}}), encoding="utf-8")
            (ad / "gunners.json").write_text(json.dumps({
                "mounts": [{"name": "tail", "pivot": [-4, 0, 0], "count": 1, "azimuth": [150, 210], "elevation": [-10, 10], "occlusion": []}]
            }), encoding="utf-8")
            errs, _, _ = ccs.check_aircraft_dir(ad)
            self.assertTrue(any("zero gunners.json" in e for e in errs), errs)
            self.assertTrue(any("single-seat-lean" in e for e in errs), errs)

    def test_occluded_start_and_out_of_arc_start_fail(self) -> None:
        mount_occ = {
            "name": "dorsal",
            "pivot": [0, 0, -1],
            "count": 1,
            "azimuth": [-180, 180],
            "elevation": [0, 85],
            "startAzimuthDeg": 0.0,
            "startElevationDeg": 0.0,
            "occlusion": [{"direction": [1, 0, 0], "halfAngle": 25}],
        }
        errs, _ = ccs._validate_gunner_mount_data("test-ac", mount_occ, strict_occluded_start=False)
        self.assertTrue(any("inside occlusion cone" in e for e in errs), errs)

        mount_oob = {
            "name": "tail",
            "pivot": [-10, 0, 0],
            "count": 2,
            "azimuth": [100, 260],
            "elevation": [-40, 60],
            "startAzimuthDeg": 0.0,
            "occlusion": [],
        }
        errs2, _ = ccs._validate_gunner_mount_data("test-ac", mount_oob, strict_occluded_start=True)
        self.assertTrue(any("outside azimuth arc" in e for e in errs2), errs2)

    def test_valid_synthetic_aircraft_with_stations_glb_passes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ad = Path(td) / "b17g"
            (ad / "model").mkdir(parents=True)
            (ad / "aircraft.json").write_text("{}", encoding="utf-8")
            (ad / "bombing.json").write_text(json.dumps({"sight": "NordenM9", "station": {"posture": "seated"}}), encoding="utf-8")
            (ad / "crew.json").write_text(json.dumps({
                "stations": [{"id": "radar_op", "kind": "Observer", "requiresLeavingPilotSeat": True, "planformNormPos": [0.5, 0.6]}]
            }), encoding="utf-8")
            (ad / "gunners.json").write_text(json.dumps({
                "mounts": [
                    {"name": "top", "pivot": [0, 0, -1], "count": 2, "azimuth": [-180, 180], "elevation": [0, 85],
                     "startAzimuthDeg": 180, "feedKind": "belt", "sightKind": "ComputingGyro", "occlusion": []},
                    {"name": "dorsal", "pivot": [-2, 0, -1], "count": 1, "azimuth": [120, 240], "elevation": [0, 75],
                     "feedKind": "drum", "magazineCapacity": 75, "reloadDurationSec": 4.5, "sightKind": "SpiderSight", "occlusion": []},
                ]
            }), encoding="utf-8")
            _make_valid_station_glb(ad / "model" / "b17g_stations.glb", include_blocker_z=-0.50, blocker_transparent=True)
            errs, warns, has_glb = ccs.check_aircraft_dir(ad, require_all=True)
            self.assertTrue(has_glb)
            self.assertEqual(errs, [], f"expected clean pass, got {errs}")
            self.assertEqual(warns, [])

    def test_missing_contract_nodes_and_broken_hierarchy_caught(self) -> None:
        mounts = [
            {"name": "top", "count": 2, "feedKind": "belt", "sightKind": "ComputingGyro"},
            {"name": "dorsal", "count": 1, "feedKind": "drum", "sightKind": "SpiderSight"},
        ]
        with tempfile.TemporaryDirectory() as td:
            glb = Path(td) / "test_stations.glb"
            _make_valid_station_glb(
                glb,
                missing_nodes={"MuzzleRef_top_1", "SightCombiner_top", "MagazineDrum_dorsal", "EyeTrack_bombardier"},
                detach_pitch=True,
            )
            errs = ccs.validate_stations_glb("b17g", glb, mounts, has_bombardier=True, observer_ids=["radar_op"])
            joined = "\n".join(errs)
            self.assertIn("MuzzleRef_top_1", joined)
            self.assertIn("SightCombiner_top", joined)
            self.assertIn("MagazineDrum_dorsal", joined)
            self.assertIn("EyeTrack_bombardier", joined)
            self.assertIn("not a descendant of 'TurretYaw_top'", joined)

    def test_opaque_sightline_blocker_caught_and_behind_eye_allowed(self) -> None:
        mounts = [
            {"name": "top", "count": 2, "feedKind": "belt", "sightKind": "ComputingGyro"},
            {"name": "dorsal", "count": 1, "feedKind": "drum", "sightKind": "SpiderSight"},
        ]
        with tempfile.TemporaryDirectory() as td:
            # Opaque wall at z = -0.35 m (0.70 m ahead of EyeTrack at +0.35, 0.50 m ahead of EyeAds at +0.15)
            glb_blocked = Path(td) / "blocked_stations.glb"
            _make_valid_station_glb(glb_blocked, include_blocker_z=-0.35, blocker_transparent=False)
            errs = ccs.validate_stations_glb("b17g", glb_blocked, mounts, has_bombardier=True, observer_ids=["radar_op"])
            self.assertTrue(any("EyeTrack_top" in e and "TestWall_top" in e for e in errs), errs)
            self.assertTrue(any("EyeAds_top" in e and "TestWall_top" in e for e in errs), errs)

            # Opaque wall BEHIND eye (z = +0.80 m) MUST pass
            glb_behind = Path(td) / "behind_stations.glb"
            _make_valid_station_glb(glb_behind, include_blocker_z=0.80, blocker_transparent=False)
            errs2 = ccs.validate_stations_glb("b17g", glb_behind, mounts, has_bombardier=True, observer_ids=["radar_op"])
            self.assertEqual(errs2, [], errs2)

    def test_size_budget_enforced(self) -> None:
        mounts = [
            {"name": "top", "count": 2, "feedKind": "belt", "sightKind": "ComputingGyro"},
            {"name": "dorsal", "count": 1, "feedKind": "drum", "sightKind": "SpiderSight"},
        ]
        with tempfile.TemporaryDirectory() as td:
            glb = Path(td) / "big_stations.glb"
            _make_valid_station_glb(glb, pad_bytes=4096)
            errs = ccs.validate_stations_glb("a20g", glb, mounts, has_bombardier=True, observer_ids=["radar_op"], budget_bytes=2048)
            self.assertTrue(any("budget" in e for e in errs), errs)

    def test_require_all_enforces_multicrew_glbs_but_skips_single_seat_fighters(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for aid in ("spitfire-mk9", "a20g", "mosquito-fb6"):
                d = root / "game" / "assets" / "aircraft" / aid
                d.mkdir(parents=True)
                (d / "aircraft.json").write_text("{}", encoding="utf-8")
            (root / "game" / "assets" / "aircraft" / "mosquito-fb6" / "crew.json").write_text(json.dumps({
                "stations": [
                    {"id": "pilot", "kind": "Pilot", "usesSharedCockpit": True, "planformNormPos": [0.44, 0.30]},
                    {"id": "navigator", "kind": "Observer", "usesSharedCockpit": True, "eyeBody": [0.79, 0.258, -0.835], "planformNormPos": [0.56, 0.34]},
                ]
            }), encoding="utf-8")
            errs, _, _ = ccs.check_fleet(root, require_all=True)
            self.assertEqual(len(errs), 1, errs)
            self.assertIn("a20g_stations.glb", errs[0])

    def test_shared_cockpit_observer_skipped_from_stations_glb_node_check(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ad = Path(td) / "c47"
            (ad / "model").mkdir(parents=True)
            (ad / "aircraft.json").write_text("{}", encoding="utf-8")
            (ad / "crew.json").write_text(json.dumps({
                "stations": [
                    {"id": "pilot", "kind": "Pilot", "usesSharedCockpit": True, "planformNormPos": [0.44, 0.13]},
                    {"id": "copilot", "kind": "Observer", "usesSharedCockpit": True, "eyeBody": [4.48, 0.34, -1.22], "planformNormPos": [0.56, 0.13]},
                    {"id": "navigator_astrodome", "kind": "Observer", "usesSharedCockpit": False, "eyeBody": [2.9, 0.0, -1.78], "planformNormPos": [0.50, 0.21]},
                ]
            }), encoding="utf-8")
            # GLB intentionally omits Station_copilot_Root (reuses c47_cockpit.glb!) and has only navigator_astrodome.
            nodes = [
                {"name": "Station_navigator_astrodome_Root", "translation": [0.0, 1.59, -2.9], "children": [1]},
                {"name": "EyeTrack_navigator_astrodome", "translation": [0.0, 0.19, 0.0]},
            ]
            _write_synthetic_glb(ad / "model" / "c47_stations.glb", nodes)
            errs, warns, has_glb = ccs.check_aircraft_dir(ad, require_all=True)
            self.assertTrue(has_glb)
            self.assertEqual(errs, [], f"expected shared-cockpit copilot skipped, got {errs}")
            self.assertEqual(warns, [])

    def test_kit_showcase_glb_passes_standalone_if_present(self) -> None:
        showcase = Path.home() / ".cache/iron-skies/kit-builder/selftest/kit_showcase.glb"
        if not showcase.exists():
            self.skipTest("kit_showcase.glb not generated in cache")
        errs = ccs.validate_standalone_glb(showcase)
        self.assertEqual(errs, [], errs)


if __name__ == "__main__":
    unittest.main()
