"""Mitsubishi A6M2 Model 21 Zero canopy-clearance & cockpit-shell regression tests.

Guards against owner-reported hallucinated floating metal plates on both sides
of the A6M2 canopy (`Panel side bracket L/R`, `Panel lower skirt L/R`,
detached `Cockpit sill ledge` strips, and overhanging `Forward cowl glare deck`
wings), unparented exterior `Needle*` stubs poking into the hero cockpit, and
leftover SolidWorks internal walls inside `FuselageCenter`.
"""

from __future__ import annotations

import fnmatch
import json
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from measure_windscreen_geometry import load_glb, primitives  # noqa: E402

LOD0_PATH = ROOT / "game/assets/aircraft/a6m2/model/a6m2_lod0.glb"
COCKPIT_PATH = ROOT / "game/assets/aircraft/a6m2/model/a6m2_cockpit.glb"
PARTS_JSON = ROOT / "game/assets/aircraft/a6m2/model/a6m2_cockpit_parts.json"

BANNED_PART_PATTERNS = (
    "Panel side bracket *",
    "Panel lower skirt *",
    "Cockpit sill ledge*",
)

LEGACY_NEEDLES = (
    "FallbackFloor",
    "NeedleAirspeed",
    "NeedleAltimeter",
    "NeedleCoolant",
    "NeedleFuel",
    "NeedleManifold",
    "NeedleOil",
    "NeedleRpm",
)


def _to_blender(pts_godot: np.ndarray) -> np.ndarray:
    """Convert glTF/Godot (+X right, +Y up, +Z aft) to Blender (+X right, +Y fwd, +Z up)."""
    return np.stack([pts_godot[..., 0], -pts_godot[..., 2], pts_godot[..., 1]], axis=-1)


class A6m2CanopyClearanceTests(unittest.TestCase):
    def test_no_floating_cheek_plates_in_windscreen_glazing(self) -> None:
        """No CockpitStructure solid may protrude above the canopy sill outside the panel/glazing."""
        ext_prims = primitives(*load_glb(LOD0_PATH))
        canopy_tris = np.concatenate(
            [_to_blender(p.tris) for p in ext_prims if p.node == "Canopy"],
            axis=0,
        )
        canopy_verts = canopy_tris.reshape(-1, 3)

        cock_prims = primitives(*load_glb(COCKPIT_PATH))
        struct_tris = np.concatenate(
            [_to_blender(p.tris) for p in cock_prims if p.node == "CockpitStructure"],
            axis=0,
        )
        tri_ctr = struct_tris.mean(axis=1)
        tri_max_abs_x = np.abs(struct_tris[:, :, 0]).max(axis=1)
        tri_max_z = struct_tris[:, :, 2].max(axis=1)

        # 1) Between the windscreen bow (Y=+0.20) and forward windscreen foot (Y=+0.708),
        #    above the sill rail envelope (Z > 0.490), no CockpitStructure face may sit
        #    laterally outside the windscreen glazing profile (which narrows from |X|~0.30 at
        #    Z=0.48 to |X|~0.26 at Z=0.60).
        in_ws_band = (
            (tri_ctr[:, 1] > 0.24)
            & (tri_ctr[:, 1] < 0.68)
            & (tri_max_z > 0.490)
        )
        protruding = []
        for idx in np.flatnonzero(in_ws_band):
            y_c = float(tri_ctr[idx, 1])
            z_hi = float(tri_max_z[idx])
            x_hi = float(tri_max_abs_x[idx])
            # Estimate exterior canopy outer |X| near this (Y, Z) slice.
            nearby = canopy_verts[
                (np.abs(canopy_verts[:, 1] - y_c) < 0.08)
                & (np.abs(canopy_verts[:, 2] - z_hi) < 0.04)
            ]
            if len(nearby) == 0:
                continue
            canopy_max_x = float(np.abs(nearby[:, 0]).max())
            if x_hi > canopy_max_x + 0.002:
                protruding.append((round(x_hi, 4), round(y_c, 4), round(z_hi, 4), round(canopy_max_x, 4)))
        self.assertEqual(
            protruding,
            [],
            f"CockpitStructure protrudes outside windscreen glazing ({len(protruding)} faces), "
            f"first 5 (x, y, z, canopy_x): {protruding[:5]}",
        )

        # 2) Immediately flanking the instrument panel (Y in [0.24, 0.42]) above the canopy
        #    sill (Z > 0.490), side windscreen panes must remain unobstructed outside |X| > 0.258
        #    (Panel max half-width is 0.254 m at Z=0.445 tapering to 0.172 m at Z=0.606).
        #    Check per-vertex so a single sloped glare-deck quad from (0.232, z=0.52) down to
        #    (0.260, z=0.45) is evaluated at each vertex's true (|X|, Z) coordinates.
        struct_verts = struct_tris.reshape(-1, 3)
        flank_blockers = (
            (struct_verts[:, 1] > 0.24)
            & (struct_verts[:, 1] < 0.42)
            & (struct_verts[:, 2] > 0.490)
            & (np.abs(struct_verts[:, 0]) > 0.258)
        )
        self.assertEqual(
            int(flank_blockers.sum()),
            0,
            f"Found {int(flank_blockers.sum())} CockpitStructure vertices obstructing side windscreen "
            f"flanks above sill (Z > 0.490, |X| > 0.258, Y in [0.24, 0.42])",
        )

    def test_no_banned_hallucinated_plates_in_part_provenance(self) -> None:
        """Hallucinated panel side brackets, lower skirts, and detached sill ledges must not exist."""
        data = json.loads(PARTS_JSON.read_text(encoding="utf-8"))
        parts = list(data.get("parts", {}).values())
        offenders = [
            name
            for name in parts
            if any(fnmatch.fnmatch(name, pat) for pat in BANNED_PART_PATTERNS)
        ]
        self.assertEqual(offenders, [], f"Found banned hallucinated A6M2 parts: {offenders}")

    def test_no_unparented_legacy_needle_stubs_in_exterior(self) -> None:
        """Legacy exterior Needle* stubs must live under CockpitInterior so hero cockpit hides them."""
        gltf, _ = load_glb(LOD0_PATH)
        nodes = gltf.get("nodes", [])
        parent_of: dict[int, int] = {}
        for idx, node in enumerate(nodes):
            for child in node.get("children", ()):
                parent_of[child] = idx
        name_to_idx = {node.get("name", ""): idx for idx, node in enumerate(nodes)}
        ci_idx = name_to_idx.get("CockpitInterior")
        self.assertIsNotNone(ci_idx, "a6m2_lod0.glb missing CockpitInterior node")

        def _is_descendant(idx: int, ancestor: int) -> bool:
            cur = parent_of.get(idx)
            while cur is not None:
                if cur == ancestor:
                    return True
                cur = parent_of.get(cur)
            return False

        unparented = []
        for nm in LEGACY_NEEDLES:
            if nm in name_to_idx and not _is_descendant(name_to_idx[nm], ci_idx):
                unparented.append(nm)
        self.assertEqual(
            unparented,
            [],
            f"Legacy Needle* nodes not parented under CockpitInterior (visible in hero cockpit): {unparented}",
        )

    def test_fuselage_center_free_of_internal_solidworks_walls(self) -> None:
        """FuselageCenter must not retain SolidWorks internal cockpit tub walls or centerline caps."""
        ext_prims = primitives(*load_glb(LOD0_PATH))
        fc_tris = np.concatenate(
            [_to_blender(p.tris) for p in ext_prims if p.node == "FuselageCenter"],
            axis=0,
        )
        tri_ctr = fc_tris.mean(axis=1)
        abs_x_max = np.abs(fc_tris[:, :, 0]).max(axis=1)

        # Internal SolidWorks side walls sat at |X| in [0.12, 0.39], Y in [-0.55, 0.40], Z in [0.00, 0.42]
        # strictly inside the outer fuselage skin (|X| >= 0.42 at those heights).
        inner_wall = (
            (abs_x_max < 0.395)
            & (np.abs(tri_ctr[:, 0]) > 0.12)
            & (tri_ctr[:, 1] > -0.55)
            & (tri_ctr[:, 1] < 0.40)
            & (tri_ctr[:, 2] > 0.00)
            & (tri_ctr[:, 2] < 0.42)
        )
        self.assertEqual(
            int(inner_wall.sum()),
            0,
            f"FuselageCenter retains {int(inner_wall.sum())} internal SolidWorks cockpit wall triangles",
        )

        # SolidWorks mirror-plane closing sheet on X = +0.004 inside the cockpit/fuselage cavity.
        center_cap = (
            np.all(np.abs(fc_tris[:, :, 0] - 0.004) < 0.005, axis=1)
            & (tri_ctr[:, 2] > -0.35)
        )
        self.assertEqual(
            int(center_cap.sum()),
            0,
            f"FuselageCenter retains {int(center_cap.sum())} internal centerline mirror-plane triangles",
        )


if __name__ == "__main__":
    unittest.main()
