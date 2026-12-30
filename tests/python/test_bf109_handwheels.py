"""Bf 109 F-2 / G-6 / K-4 concentric stabilizer-trim & landing-flap handwheel regression tests."""

import json
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from audit_german_fighters_controls import _node_world_matrix, node_mesh_bounds, read_glb  # noqa: E402

AIRCRAFT = ("bf109-f2", "bf109-g6", "bf109-k4")


class Bf109ConcentricHandwheelsTests(unittest.TestCase):
    def _load_nodes(self, aircraft: str):
        path = ROOT / f"game/assets/aircraft/{aircraft}/model/{aircraft}_cockpit.glb"
        gltf, _ = read_glb(path)
        nodes = gltf.get("nodes", [])
        by_name = {n["name"]: (i, n) for i, n in enumerate(nodes) if isinstance(n.get("name"), str)}
        return gltf, by_name

    def test_trim_and_flap_wheels_share_one_concentric_shaft(self):
        for aircraft in AIRCRAFT:
            with self.subTest(aircraft):
                gltf, by_name = self._load_nodes(aircraft)
                self.assertIn("ElevatorTrimWheel", by_name)
                self.assertIn("FlapLever", by_name)
                trim_i, trim_n = by_name["ElevatorTrimWheel"]
                flap_i, flap_n = by_name["FlapLever"]
                trim_p = _node_world_matrix(gltf, trim_i)[:3, 3]
                flap_p = _node_world_matrix(gltf, flap_i)[:3, 3]

                # Exact concentricity in the YZ rotational plane (glTF Y-up: indices 1 and 2).
                axis_offset_mm = math.hypot(float(trim_p[1] - flap_p[1]), float(trim_p[2] - flap_p[2])) * 1000.0
                self.assertLess(axis_offset_mm, 0.5, f"{aircraft}: wheels not concentric ({axis_offset_mm:.2f} mm)")

                # Inner trim wheel sits strictly inboard (+X) of outer flap wheel with finger clearance.
                axial_sep_mm = float(trim_p[0] - flap_p[0]) * 1000.0
                self.assertGreaterEqual(axial_sep_mm, 32.0, f"{aircraft}: axial gap too tight ({axial_sep_mm:.1f} mm)")
                self.assertLessEqual(axial_sep_mm, 46.0, f"{aircraft}: axial gap too wide ({axial_sep_mm:.1f} mm)")

                # Local bounds centered on pivot and equal authentic ~260 mm outer diameter.
                trim_mn, trim_mx = node_mesh_bounds(gltf, trim_n)
                flap_mn, flap_mx = node_mesh_bounds(gltf, flap_n)
                for label, mn, mx in (("trim", trim_mn, trim_mx), ("flap", flap_mn, flap_mx)):
                    self.assertLess(abs(mn[1] + mx[1]), 0.002, f"{aircraft} {label} Y off-center: {mn[1]}..{mx[1]}")
                    self.assertLess(abs(mn[2] + mx[2]), 0.002, f"{aircraft} {label} Z off-center: {mn[2]}..{mx[2]}")
                    diam_y = mx[1] - mn[1]
                    diam_z = mx[2] - mn[2]
                    self.assertAlmostEqual(diam_y, 0.260, delta=0.006, msg=f"{aircraft} {label} diam_y={diam_y:.4f}")
                    self.assertAlmostEqual(diam_z, 0.260, delta=0.006, msg=f"{aircraft} {label} diam_z={diam_z:.4f}")

                self.assertAlmostEqual(
                    trim_mx[1] - trim_mn[1],
                    flap_mx[1] - flap_mn[1],
                    delta=0.002,
                    msg=f"{aircraft}: trim and flap wheel diameters should match",
                )
                # Bottom rim stays cleanly above cockpit floor pan (glTF Y >= 0.050 m).
                self.assertGreater(float(trim_p[1]) + trim_mn[1], 0.050, f"{aircraft}: wheel dips into floor")

    def test_stamped_parts_and_no_knurled_rims_or_part_id(self):
        for aircraft in AIRCRAFT:
            with self.subTest(aircraft):
                glb_path = ROOT / f"game/assets/aircraft/{aircraft}/model/{aircraft}_cockpit.glb"
                gltf, _ = read_glb(glb_path)
                for mesh in gltf.get("meshes", []):
                    for prim in mesh.get("primitives", []):
                        self.assertNotIn("_PART_ID", prim.get("attributes", {}), f"{aircraft}: _PART_ID leaked")

                sidecar_path = glb_path.with_name(f"{aircraft}_cockpit_parts.json")
                parts = set(json.loads(sidecar_path.read_text(encoding="utf-8")).get("parts", {}).values())
                for req in (
                    "Trim handwheel rim",
                    "Flap handwheel rim",
                    "Trim handwheel web",
                    "Flap handwheel web",
                    "Handwheel common shaft",
                    "Handwheel support pedestal",
                    "Trim indicator gearbox",
                ):
                    self.assertIn(req, parts, f"{aircraft}: missing expected part {req!r}")
                self.assertNotIn("Trim handwheel knurled rim", parts)
                self.assertNotIn("Flap handwheel knurled rim", parts)


if __name__ == "__main__":
    unittest.main()
