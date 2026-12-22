"""Schema, cross-reference, GLB coverage, berth separation, and 300 km regional tests for continental maritime data."""

from __future__ import annotations

import json
import math
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TRAFFIC_DIR = REPO_ROOT / "game" / "assets" / "traffic"
VESSELS_PATH = REPO_ROOT / "game" / "assets" / "vehicles" / "vessels.json"


class MaritimeWorldDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.ports_data = json.loads((TRAFFIC_DIR / "maritime_ports.json").read_text("utf-8"))
        cls.lanes_data = json.loads((TRAFFIC_DIR / "maritime_lanes.json").read_text("utf-8"))
        cls.berths_data = json.loads((TRAFFIC_DIR / "maritime_berths.json").read_text("utf-8"))
        cls.vessels_data = json.loads(VESSELS_PATH.read_text("utf-8"))
        cls.vessels_by_id = {v["id"]: v for v in cls.vessels_data["vessels"]}

    def test_ports_catalog_schema_and_continental_regions(self) -> None:
        self.assertEqual(self.ports_data.get("version"), 1)
        ports = self.ports_data["ports"]
        self.assertGreaterEqual(len(ports), 65)

        seen_ids: set[int] = set()
        seen_slugs: set[str] = set()
        regions: set[str] = set()
        for p in ports:
            self.assertNotIn(p["portId"], seen_ids)
            self.assertNotIn(p["id"], seen_slugs)
            seen_ids.add(p["portId"])
            seen_slugs.add(p["id"])
            regions.add(p["region"])
            self.assertGreater(p["maxDraftM"], 0.0)
            for key in ("lat", "lon", "eastMeters", "northMeters", "approachLat", "approachLon", "approachEastMeters", "approachNorthMeters"):
                self.assertTrue(math.isfinite(p[key]), f"port {p['id']} non-finite {key}")

        for expected in (
            "english-channel",
            "biscay",
            "north-sea",
            "irish-sea",
            "norway",
            "baltic",
            "western-med",
            "central-med",
            "adriatic",
            "aegean",
            "north-africa",
            "eastern-med",
            "black-sea",
        ):
            self.assertIn(expected, regions, f"Missing maritime port region '{expected}'")

    def test_lanes_port_references_patrol_kinds_and_vessel_glbs(self) -> None:
        self.assertEqual(self.lanes_data.get("version"), 1)
        port_ids = {p["portId"] for p in self.ports_data["ports"]}
        lanes = self.lanes_data["lanes"]
        self.assertGreaterEqual(len(lanes), 70)

        seen_lids: set[int] = set()
        patrol_kinds: set[str] = set()
        port_to_port = 0
        for lane in lanes:
            self.assertNotIn(lane["laneId"], seen_lids)
            seen_lids.add(lane["laneId"])
            self.assertGreaterEqual(len(lane["waypoints"]), 2)
            orig = int(lane.get("originPortId", 0))
            dest = int(lane.get("destPortId", 0))
            if orig:
                self.assertIn(orig, port_ids)
            if dest:
                self.assertIn(dest, port_ids)
            if orig and dest:
                port_to_port += 1
            if "patrolKind" in lane:
                patrol_kinds.add(lane["patrolKind"])
            for vid in lane.get("vesselIds", []):
                self.assertIn(vid, self.vessels_by_id)
                mpath = (self.vessels_by_id[vid].get("modelPath") or "").strip()
                self.assertTrue(mpath.startswith("res://"), f"vessel '{vid}' missing GLB modelPath")
                rel = mpath[len("res://") :]
                self.assertTrue((REPO_ROOT / "game" / rel).exists(), f"Missing GLB '{mpath}'")

        self.assertGreaterEqual(port_to_port, 40)
        for req_kind in ("Convoy", "Transit", "PicketLoop", "CoastalSweep", "SubmarineZone", "FishingCircuit", "RiverBarge"):
            self.assertIn(req_kind, patrol_kinds)

    def test_berths_density_glbs_and_non_overlap(self) -> None:
        self.assertEqual(self.berths_data.get("version"), 1)
        berths = self.berths_data["berths"]
        self.assertGreaterEqual(len(berths), 250)

        seen_bids: set[int] = set()
        coords: list[tuple[str, float, float, float]] = []
        for b in berths:
            self.assertNotIn(b["berthId"], seen_bids)
            seen_bids.add(b["berthId"])
            vid = b["vesselId"]
            self.assertIn(vid, self.vessels_by_id)
            mpath = (self.vessels_by_id[vid].get("modelPath") or "").strip()
            self.assertTrue(mpath.startswith("res://"), f"berth '{b['id']}' vessel '{vid}' missing GLB")
            rel = mpath[len("res://") :]
            self.assertTrue((REPO_ROOT / "game" / rel).exists(), f"Missing GLB '{mpath}'")
            coords.append((b["id"], float(b["eastMeters"]), float(b["northMeters"]), float(self.vessels_by_id[vid]["lengthM"])))

        for i in range(len(coords)):
            n1, e1, y1, l1 = coords[i]
            for j in range(i + 1, len(coords)):
                n2, e2, y2, l2 = coords[j]
                if abs(e1 - e2) > 600.0 or abs(y1 - y2) > 600.0:
                    continue
                dist = math.hypot(e1 - e2, y1 - y2)
                req = 0.6 * (l1 + l2) + 40.0
                self.assertGreaterEqual(dist, req, f"Overlapping berths {n1} & {n2}: {dist:.1f}m < {req:.1f}m")

    def test_300km_regional_coverage_across_europe_and_north_africa(self) -> None:
        ports_by_slug = {p["id"]: p for p in self.ports_data["ports"]}
        lanes = self.lanes_data["lanes"]
        berths = self.berths_data["berths"]

        sample_hubs = [
            "dover",
            "brest",
            "rotterdam",
            "hamburg-cuxhaven",
            "edinburgh",
            "liverpool",
            "bergen",
            "danzig",
            "marseille",
            "naples",
            "valletta",
            "venice",
            "piraeus",
            "alexandria",
            "algiers",
            "sevastopol",
        ]
        for slug in sample_hubs:
            p = ports_by_slug[slug]
            ce, cn = float(p["eastMeters"]), float(p["northMeters"])
            lanes_in_300 = sum(
                1
                for lane in lanes
                if min(math.hypot(w["eastM"] - ce, w["northM"] - cn) for w in lane["waypoints"]) <= 300_000.0
            )
            berths_in_300 = sum(
                1
                for b in berths
                if math.hypot(float(b["eastMeters"]) - ce, float(b["northMeters"]) - cn) <= 300_000.0
            )
            self.assertGreaterEqual(lanes_in_300, 2, f"Hub '{slug}' has only {lanes_in_300} lanes within 300 km")
            self.assertGreaterEqual(berths_in_300, 4, f"Hub '{slug}' has only {berths_in_300} berths within 300 km")


if __name__ == "__main__":
    unittest.main()
