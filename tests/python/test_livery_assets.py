"""Validation tests for fleet-wide modular livery manifests, markings, filtering, and shaders (ADR-0073 / Specs 0178–0181)."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
LIVERIES_DIR = ROOT / "game" / "assets" / "liveries"
AIRCRAFT_DIR = ROOT / "game" / "assets" / "aircraft"
SHADERS_DIR = ROOT / "game" / "assets" / "shaders"

VALID_PATTERNS = {
    "texture",
    "original",
    "raf_disruptive",
    "lw_splinter",
    "vvs_wave",
    "usaaf_solid",
    "bare_metal",
    "desert_spots",
    "winter_whitewash",
    "night_bomber",
    "nachtjaeger_squiggle",
    "ww1_lozenge",
    "ww1_streaked",
    "ww1_dazzle_stripes",
    "ww2_field_bicolor",
    "ww1_doped_linen",
    "ww1_aluminum_dope",
}

VALID_ROLES = {
    "fighter",
    "heavy-fighter",
    "bomber",
    "ww1-fighter",
    "flying-wing",
}

VALID_TRIMS = {
    "none",
    "dday-stripes",
    "dday-lower",
    "sky-tail-band",
    "anti-glare",
    "anti-glare-trim",
    "vvs-3tone",
    "jv44-belly",
    "checker-nose",
    "ww1-bicolor-tail",
    "plywood-hull",
    "bob-black-white-belly",
    "plywood-hull-trim",
    "ww1-white-rudder",
}


class LiveryAssetsTests(unittest.TestCase):
    def test_markings_manifest_and_atlases_valid_with_clean_tail_quadrants(self) -> None:
        manifest_path = LIVERIES_DIR / "markings.json"
        self.assertTrue(manifest_path.is_file())
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        markings = data.get("markings", [])
        self.assertGreaterEqual(len(markings), 20)

        ids = [m["id"] for m in markings]
        self.assertEqual(len(ids), len(set(ids)), "Duplicate markings IDs")
        for req in (
            "raf-1944", "raf-1940", "usaaf-1944", "usaaf-1942", "vvs-1943", "vvs-1941",
            "slovak-snp-1944", "slovak-svz-1941", "czechoslovak-1945", "polish-1944",
            "free-french-1944", "luftwaffe-1944", "ijn-1941", "ijn-1943", "ija-1942",
            "ww1-german-1917", "ww1-rfc-1917", "ww1-french-1916",
            "hungarian-mkhl", "romanian-arr", "ra-1940", "anr-1944", "icbaf-1944",
            "italian-anr", "finnish-1945", "swiss-1944", "none",
        ):
            self.assertIn(req, ids)

        for entry in markings:
            atlas = entry.get("atlas", "")
            if not atlas:
                continue
            p = LIVERIES_DIR / "markings" / atlas
            self.assertTrue(p.is_file(), f"Missing markings atlas: {p}")
            imp = p.with_suffix(".png.import")
            self.assertTrue(imp.is_file(), f"Missing Godot .import for markings atlas: {imp}")
            imp_txt = imp.read_text(encoding="utf-8")
            self.assertIn("compress/mode=2", imp_txt, f"{imp.name} must use BC7 compression")
            self.assertIn("mipmaps/generate=true", imp_txt, f"{imp.name} must generate mipmaps")

            img = Image.open(p)
            self.assertEqual(img.size, (1024, 1024), f"{atlas} must be 1024x1024")
            self.assertEqual(img.mode, "RGBA", f"{atlas} must be RGBA")
            arr = np.asarray(img)
            # Q3 (bottom-right) fin/rudder quadrant MUST be 100% transparent when finRudder is False.
            if not entry.get("finRudder", False):
                q3_alpha = arr[512:, 512:, 3]
                self.assertEqual(int(q3_alpha.max()), 0, f"{atlas} Q3 fin quadrant must be transparent")
            else:
                q3_alpha = arr[512:, 512:, 3]
                self.assertGreater(int((q3_alpha > 128).sum()), 1000, f"{atlas} Q3 fin flash appears empty")

    def test_immatriculations_manifest_valid(self) -> None:
        path = LIVERIES_DIR / "immatriculations.json"
        self.assertTrue(path.is_file())
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data.get("immatriculations", [])
        self.assertGreaterEqual(len(items), 30)
        ids = [m["id"] for m in items]
        self.assertEqual(len(ids), len(set(ids)), "Duplicate immatriculation IDs")
        for req in (
            "snp-white-2-bozik", "svz-white-7", "raf-du-n-cz312", "raf-rf-d-pl303",
            "raf-po-s-bomber", "usaaf-g4-c", "usaaf-lg-w-bomber", "vvs-white-14",
            "vvs-normandie-6", "lw-yellow-7-ii", "lw-bomber-a1-af",
            "romanian-yellow-4", "finnish-mt452", "italian-51-4",
            "ija-64-sentai-1", "ija-50-sentai-24", "ijn-ai-208", "ijn-k-310",
            "ra-90-4", "ra-278-1", "anr-1-12", "icbaf-51-4",
            "ww1-jasta11-425", "ww1-rfc-b6213", "ww1-spa3-2",
            "none", "custom",
        ):
            self.assertIn(req, ids)

    def test_all_52_fleet_aircraft_historical_filtering_has_no_dead_ends_or_orphans(self) -> None:
        markings_list = json.loads((LIVERIES_DIR / "markings.json").read_text(encoding="utf-8"))["markings"]
        immat_list = json.loads((LIVERIES_DIR / "immatriculations.json").read_text(encoding="utf-8"))["immatriculations"]
        markings_ids = {m["id"] for m in markings_list}

        aircraft_dirs = sorted(
            p for p in AIRCRAFT_DIR.iterdir()
            if p.is_dir() and (p / "aircraft.json").is_file()
        )
        aircraft_ids = {p.name for p in aircraft_dirs}
        self.assertGreaterEqual(len(aircraft_dirs), 52)

        # Validate all compatibility ID references in immatriculations.json.
        for im in immat_list:
            for mk in im.get("compatibleMarkings", []):
                self.assertIn(mk, markings_ids, f"immat {im['id']} references unknown marking {mk!r}")
            for role in im.get("compatibleRoles", []):
                self.assertIn(role, VALID_ROLES, f"immat {im['id']} references unknown role {role!r}")
            for ac in im.get("compatibleAircraft", []):
                self.assertIn(ac, aircraft_ids, f"immat {im['id']} references unknown aircraft {ac!r}")

        reached_markings: set[str] = set()
        reached_immats: set[str] = set()

        for d in aircraft_dirs:
            ac = d.name
            cfg = json.loads((d / "livery.json").read_text(encoding="utf-8"))
            role = cfg.get("aircraftRole", "")
            self.assertIn(role, VALID_ROLES, f"{ac} invalid aircraftRole {role!r}")

            allowed_marks = cfg.get("allowedMarkings", [])
            self.assertGreaterEqual(len(allowed_marks), 2, f"{ac} allowedMarkings must have >= 2 entries")
            self.assertEqual(len(allowed_marks), len(set(allowed_marks)), f"{ac} duplicate allowedMarkings")
            for mk in allowed_marks:
                self.assertIn(mk, markings_ids, f"{ac} allowedMarkings references unknown {mk!r}")
            self.assertIn(cfg["defaultMarkings"], allowed_marks, f"{ac} defaultMarkings excluded by historical filter")
            self.assertIn("none", allowed_marks, f"{ac} allowedMarkings must include 'none'")

            pl = cfg["placement"]
            can_carry_text = bool(pl.get("allowFuselageMarkings", True) or pl.get("allowFinMarkings", True))

            def _allowed_camos(mark_id: str) -> list[str]:
                res: list[str] = []
                for c in cfg["camouflages"]:
                    if not c.get("historicalForAircraft", True):
                        continue
                    cm = c.get("allowedMarkings", [])
                    if mark_id == "none" or not cm or mark_id in cm:
                        res.append(c["id"])
                return res

            def _allowed_immats(mark_id: str) -> list[str]:
                res: list[str] = []
                for im in immat_list:
                    iid = im["id"]
                    if iid == "none":
                        res.append(iid)
                        continue
                    if not can_carry_text:
                        continue
                    if im.get("isCustom", False):
                        res.append(iid)
                        continue
                    if mark_id == "none":
                        continue
                    cm = im.get("compatibleMarkings", [])
                    if cm and mark_id not in cm:
                        continue
                    cr = im.get("compatibleRoles", [])
                    if cr and role not in cr:
                        continue
                    ca = im.get("compatibleAircraft", [])
                    if ca and ac not in ca:
                        continue
                    res.append(iid)
                return res

            # Default selection must pass historical filter.
            def_m = cfg["defaultMarkings"]
            self.assertIn(cfg["defaultCamouflage"], _allowed_camos(def_m), f"{ac} defaultCamouflage fails historical filter")
            self.assertIn(cfg["defaultImmatriculation"], _allowed_immats(def_m), f"{ac} defaultImmatriculation fails historical filter")

            # Spec 0181 richness ratchet: every WW1 fighter >= 12 historical camos, every WW2 fighter >= 10.
            all_hist_camos = _allowed_camos("none")
            if role == "ww1-fighter":
                self.assertGreaterEqual(len(all_hist_camos), 12, f"{ac} WW1 fighter should have >= 12 historical camos")
            elif role in ("fighter", "heavy-fighter"):
                self.assertGreaterEqual(len(all_hist_camos), 10, f"{ac} WW2 fighter should have >= 10 historical camos")

            # Every allowed marking must yield >= 1 camo and >= 1 immatriculation (zero dead-ends).
            for mk in allowed_marks:
                reached_markings.add(mk)
                camos_ok = _allowed_camos(mk)
                immats_ok = _allowed_immats(mk)
                self.assertGreaterEqual(len(camos_ok), 1, f"{ac}/{mk} has 0 valid camouflages")
                self.assertGreaterEqual(len(immats_ok), 1, f"{ac}/{mk} has 0 valid immatriculations")
                reached_immats.update(immats_ok)

        # Every marking and immatriculation must be reachable under historical filtering (zero orphans).
        self.assertEqual(reached_markings, markings_ids, f"Orphaned markings: {sorted(markings_ids - reached_markings)}")
        all_immat_ids = {im["id"] for im in immat_list}
        self.assertEqual(reached_immats, all_immat_ids, f"Orphaned immatriculations: {sorted(all_immat_ids - reached_immats)}")

    def test_all_47_fleet_aircraft_have_valid_livery_manifests(self) -> None:
        markings_ids = {m["id"] for m in json.loads((LIVERIES_DIR / "markings.json").read_text(encoding="utf-8"))["markings"]}
        immat_ids = {m["id"] for m in json.loads((LIVERIES_DIR / "immatriculations.json").read_text(encoding="utf-8"))["immatriculations"]}

        aircraft_dirs = sorted(
            p for p in AIRCRAFT_DIR.iterdir()
            if p.is_dir() and (p / "aircraft.json").is_file()
        )
        self.assertGreaterEqual(len(aircraft_dirs), 52, "Expected all shipped WW2 + WW1 aircraft")

        for d in aircraft_dirs:
            ac = d.name
            cfg_path = d / "livery.json"
            self.assertTrue(cfg_path.is_file(), f"Missing {cfg_path}")
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            self.assertEqual(cfg["aircraftId"], ac)

            camos = cfg["camouflages"]
            self.assertGreaterEqual(len(camos), 11, f"{ac} should have >= 11 camouflages incl. original-baked")
            camo_ids = [c["id"] for c in camos]
            self.assertEqual(len(camo_ids), len(set(camo_ids)), f"Duplicate camo IDs in {ac}")
            self.assertIn("original-baked", camo_ids, f"{ac} missing original-baked option")
            self.assertIn(cfg["defaultCamouflage"], camo_ids, f"{ac} invalid defaultCamouflage")
            self.assertIn(cfg["defaultMarkings"], markings_ids, f"{ac} invalid defaultMarkings")
            self.assertIn(cfg["defaultImmatriculation"], immat_ids, f"{ac} invalid defaultImmatriculation")

            for camo in camos:
                use_orig = bool(camo.get("useOriginalTexture", False))
                pattern = str(camo.get("pattern", "original" if use_orig else "texture")).lower()
                self.assertIn(pattern, VALID_PATTERNS, f"{ac}/{camo['id']} invalid pattern {pattern!r}")
                if cfg.get("aircraftRole") == "ww1-fighter" and not use_orig:
                    self.assertNotIn(
                        pattern,
                        {"usaaf_solid", "bare_metal"},
                        f"{ac}/{camo['id']} WW1 fighter must use ww1_doped_linen / ww1_aluminum_dope instead of {pattern!r}",
                    )
                extra_trim = str(camo.get("extraTrim", "none")).lower()
                self.assertIn(extra_trim, VALID_TRIMS, f"{ac}/{camo['id']} invalid extraTrim {extra_trim!r}")
                if pattern == "texture" and not use_orig:
                    camo_dir = d / "camo"
                    self.assertTrue((camo_dir / "LICENSE").is_file(), f"Missing LICENSE in {camo_dir}")
                    tex = camo_dir / camo["texture"]
                    self.assertTrue(tex.is_file(), f"Missing camo texture: {tex}")
                    with Image.open(tex) as im:
                        self.assertEqual(im.size, (2048, 2048), f"{tex} must be 2048x2048")

            pl = cfg["placement"]
            self.assertGreater(pl["airframeHalfSpan"], 2.0, f"{ac} invalid halfSpan")
            self.assertGreater(pl["airframeTailZ"], pl["airframeNoseZ"] + 3.0, f"{ac} invalid Z bounds")
            self.assertGreater(pl["wingAbsX"], 1.0, f"{ac} invalid wingAbsX")
            self.assertLess(pl["wingAbsX"], pl["airframeHalfSpan"], f"{ac} wingAbsX beyond wingtip")
            if ac == "ho229-v3":
                self.assertFalse(pl.get("allowFuselageMarkings", True))
                self.assertFalse(pl.get("allowFinMarkings", True))
            if ac in ("b24j", "b25j", "bf110-g4", "halifax-b3", "lancaster-b1", "p38j", "pe2", "tu2"):
                self.assertGreater(pl.get("finAbsXCenter", 0.0), 1.0, f"{ac} twin-fin finAbsXCenter missing")
            if ac == "p38j":
                self.assertGreater(pl.get("fuseAbsXCenter", 0.0), 1.0, "p38j twin-boom fuseAbsXCenter missing")

    def test_all_single_prop_aircraft_have_valid_spinner_zones(self) -> None:
        """Guard against single-prop airframes losing spinner/nose bounds during livery generation."""
        aircraft_dirs = sorted(
            p for p in AIRCRAFT_DIR.iterdir()
            if p.is_dir() and (p / "aircraft.json").is_file() and (p / "damage.json").is_file()
        )
        single_prop_checked = 0
        for d in aircraft_dirs:
            dmg = json.loads((d / "damage.json").read_text(encoding="utf-8"))
            parts = {
                str(v.get("partId", ""))
                for v in dmg.get("volumes", [])
                if "center" in v
            }
            engines = {p for p in parts if p.startswith("Engine")}
            props = {p for p in parts if p.startswith("Propeller")}
            if len(engines) == 1 and len(props) == 1:
                single_prop_checked += 1
                pl = json.loads((d / "livery.json").read_text(encoding="utf-8"))["placement"]
                tip = float(pl.get("spinnerZTip", 0.0))
                back = float(pl.get("spinnerZBack", 0.0))
                self.assertLess(tip, back, f"{d.name} single-prop must have spinnerZTip < spinnerZBack (got {tip}, {back})")
                self.assertLess(back, 0.0, f"{d.name} single-prop must have spinnerZBack < 0.0 (got {back})")
        self.assertGreaterEqual(single_prop_checked, 30, "Expected >= 30 single-prop fleet aircraft")

    def test_exterior_shaders_use_disjoint_instance_uniform_indices(self) -> None:
        """Guard against Godot 4 merged-mesh / NextPass instance_uniform slot collisions."""
        seen: dict[int, tuple[str, str]] = {}
        pat = re.compile(r"instance\s+uniform\s+\w+\s+(\w+)\s*(?::\s*instance_index\((\d+)\))?")
        for fname in (
            "airframe_pbr_core.gdshaderinc",
            "airframe_livery_camo.gdshaderinc",
            "exterior_hull_inside.gdshader",
            "spitfire_canopy_glass.gdshader",
        ):
            text = (SHADERS_DIR / fname).read_text(encoding="utf-8")
            for m in pat.finditer(text):
                var_name, idx_str = m.group(1), m.group(2)
                self.assertIsNotNone(
                    idx_str,
                    f"{fname}: instance uniform '{var_name}' must declare explicit : instance_index(N)",
                )
                idx = int(idx_str)
                self.assertNotIn(
                    idx,
                    seen,
                    f"instance_index({idx}) collides between {seen.get(idx)} and ({fname}, {var_name})",
                )
                seen[idx] = (fname, var_name)
        self.assertGreaterEqual(len(seen), 5)


if __name__ == "__main__":
    unittest.main()
