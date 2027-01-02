"""Tests for game/export_presets.cfg, tools/gen_export_presets.py, and keep-imports.

Ensures every tracked runtime data file (starts, palettes, destruction, stores,
weather, formations, airfields, water, geodesy, forest assets, aircraft data, and
Normandy sample) is covered by the export presets, optional non-Normandy bundles
are excluded from Minimal presets, and raw-read CSV/PNG assets keep
``importer="keep"``.

Run: python3 -m unittest discover -s tests/python
"""

from __future__ import annotations

import configparser
import fnmatch
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import gen_export_presets as gen  # noqa: E402


def _parse_presets(path: Path) -> dict[str, dict[str, str]]:
    """Parse Godot's export_presets.cfg sections keyed by preset name."""
    parser = configparser.RawConfigParser(interpolation=None)
    parser.read(path, encoding="utf-8")
    presets: dict[str, dict[str, str]] = {}
    for section in parser.sections():
        if section.endswith(".options") or not section.startswith("preset."):
            continue
        name = parser.get(section, "name").strip('"')
        opts = section + ".options"
        embed = parser.get(opts, "binary_format/embed_pck") if parser.has_section(opts) else ""
        presets[name] = {
            "platform": parser.get(section, "platform").strip('"'),
            "export_filter": parser.get(section, "export_filter").strip('"'),
            "include_filter": parser.get(section, "include_filter").strip('"'),
            "exclude_filter": parser.get(section, "exclude_filter").strip('"'),
            "export_path": parser.get(section, "export_path").strip('"'),
            "embed_pck": embed.strip('"'),
        }
    return presets


def _split_patterns(raw: str) -> list[str]:
    return [part.strip() for part in raw.split(",") if part.strip()]


def _matches_any(rel_to_game: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatchcase(rel_to_game, pat) for pat in patterns)


def _tracked_files(prefix: str) -> list[Path]:
    out = subprocess.check_output(
        ["git", "-C", str(ROOT), "ls-files", "--", prefix],
        text=True,
    )
    return [ROOT / line for line in out.splitlines() if line.strip()]


class ExportPresetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.config_text = gen.CONFIG.read_text(encoding="utf-8")
        cls.presets = _parse_presets(gen.CONFIG)

    def test_export_presets_matches_generator(self) -> None:
        rendered = gen.render_config(self.config_text)
        self.assertEqual(
            self.config_text,
            rendered,
            "game/export_presets.cfg is out of sync with tools/gen_export_presets.py",
        )

    def test_expected_presets_and_sidecar_pck_options(self) -> None:
        self.assertEqual(
            set(self.presets),
            {
                "Linux",
                "Windows",
                "Linux Server",
                "Linux Minimal",
                "Windows Minimal",
                "Linux Server Minimal",
            },
        )
        self.assertEqual(self.presets["Linux"]["embed_pck"], "true")
        self.assertEqual(self.presets["Linux Server"]["embed_pck"], "true")
        self.assertEqual(self.presets["Linux Minimal"]["embed_pck"], "true")
        self.assertEqual(self.presets["Linux Server Minimal"]["embed_pck"], "true")
        # Windows keeps a sidecar .pck because Godot refuses >= 4 GiB embedded PE PCKs.
        self.assertEqual(self.presets["Windows"]["embed_pck"], "false")
        self.assertEqual(self.presets["Windows Minimal"]["embed_pck"], "false")
        for name, preset in self.presets.items():
            self.assertEqual(preset["export_filter"], "all_resources", name)

    def test_all_tracked_runtime_data_files_are_included(self) -> None:
        common_runtime_files: list[Path] = []
        common_runtime_files.extend(_tracked_files("game/assets/starts/*.json"))
        common_runtime_files.extend(_tracked_files("game/assets/structures/*.json"))
        common_runtime_files.extend(_tracked_files("game/assets/structures/palettes/*.json"))
        common_runtime_files.extend(_tracked_files("game/assets/ai/*.json"))
        common_runtime_files.extend(_tracked_files("game/assets/ai/policies/*.ispn"))
        common_runtime_files.extend(_tracked_files("game/assets/airfields/*.json"))
        common_runtime_files.extend(_tracked_files("game/assets/clutter/*.png"))
        common_runtime_files.extend(_tracked_files("game/assets/combat/*.json"))
        common_runtime_files.extend(_tracked_files("game/assets/forest/*.json"))
        common_runtime_files.extend(_tracked_files("game/assets/forest/textures/*.png"))
        common_runtime_files.extend(_tracked_files("game/assets/stores/*.json"))
        common_runtime_files.extend(_tracked_files("game/assets/terrain/cliffs/coastal_cliffs.json"))
        common_runtime_files.extend(_tracked_files("game/assets/traffic/*.json"))
        common_runtime_files.extend(_tracked_files("game/assets/vehicles/*.json"))
        common_runtime_files.extend(_tracked_files("game/assets/weapons/*.json"))
        common_runtime_files.extend(_tracked_files("game/assets/weather/*.json"))
        common_runtime_files.extend(_tracked_files("game/assets/weather/catalog/*.json"))
        common_runtime_files.extend(_tracked_files("game/assets/weather/presets/*.json"))
        common_runtime_files.extend(_tracked_files("game/assets/liveries/*.json"))
        common_runtime_files.extend(_tracked_files("game/assets/locale/*.json"))
        common_runtime_files.extend(_tracked_files("game/assets/missions/*.json"))
        common_runtime_files.extend(_tracked_files("game/assets/online_operations/*.json"))
        common_runtime_files.extend(_tracked_files("game/assets/geodesy/*"))
        common_runtime_files.extend(_tracked_files("game/assets/terrain/solomons-1942/meta.json"))
        common_runtime_files.extend(_tracked_files("game/assets/terrain/solomons-1942/LICENSE-DATA.txt"))
        common_runtime_files.extend(_tracked_files("game/assets/water/*"))
        for pattern in (
            "game/assets/aircraft/*/aircraft.json",
            "game/assets/aircraft/*/aero.csv",
            "game/assets/aircraft/*/bombing.json",
            "game/assets/aircraft/*/damage.json",
            "game/assets/aircraft/*/loadouts.json",
            "game/assets/aircraft/*/gunners.json",
            "game/assets/aircraft/*/livery.json",
        ):
            common_runtime_files.extend(_tracked_files(pattern))

        normandy_files = [
            path for path in _tracked_files("game/assets/terrain/normandy-1944/*")
            if not path.name.endswith(".import") and path.suffix not in {".png", ".jpg"}
        ]
        europe_files = [
            path for path in _tracked_files("game/assets/terrain/europe-1944/*")
            if not path.name.endswith(".import") and path.suffix not in {".png", ".jpg"}
        ]

        self.assertTrue(common_runtime_files)
        self.assertTrue(normandy_files)
        self.assertTrue(europe_files)

        for preset_name in ("Linux", "Windows", "Linux Minimal", "Windows Minimal"):
            preset = self.presets[preset_name]
            includes = _split_patterns(preset["include_filter"])
            excludes = _split_patterns(preset["exclude_filter"])
            for path in common_runtime_files + normandy_files:
                rel = path.relative_to(ROOT / "game").as_posix()
                with self.subTest(preset=preset_name, file=rel):
                    self.assertTrue(
                        _matches_any(rel, includes),
                        f"{rel} missing from {preset_name} include_filter",
                    )
                    self.assertFalse(
                        _matches_any(rel, excludes),
                        f"{rel} wrongly excluded from {preset_name} exclude_filter",
                    )

        for preset_name in ("Linux", "Windows"):
            preset = self.presets[preset_name]
            includes = _split_patterns(preset["include_filter"])
            excludes = _split_patterns(preset["exclude_filter"])
            for path in europe_files:
                rel = path.relative_to(ROOT / "game").as_posix()
                with self.subTest(preset=preset_name, file=rel):
                    self.assertTrue(_matches_any(rel, includes))
                    self.assertFalse(_matches_any(rel, excludes))

        online_op_files = _tracked_files("game/assets/online_operations/*.json")
        self.assertTrue(online_op_files)
        solomons_meta_files = (
            _tracked_files("game/assets/terrain/solomons-1942/meta.json")
            + _tracked_files("game/assets/terrain/solomons-1942/LICENSE-DATA.txt")
        )
        self.assertEqual(len(solomons_meta_files), 2)
        for preset_name in ("Linux Server", "Linux Server Minimal"):
            preset = self.presets[preset_name]
            includes = _split_patterns(preset["include_filter"])
            excludes = _split_patterns(preset["exclude_filter"])
            for path in online_op_files + solomons_meta_files:
                rel = path.relative_to(ROOT / "game").as_posix()
                with self.subTest(preset=preset_name, file=rel):
                    self.assertTrue(_matches_any(rel, includes))
                    self.assertFalse(_matches_any(rel, excludes))

    def test_aircraft_masters_stay_out_and_used_textures_stay_in(self) -> None:
        textures = [
            path.relative_to(ROOT / "game").as_posix()
            for path in _tracked_files("game/assets/aircraft/*.png")
        ]
        masters = [rel for rel in textures if "/model/textures/" in rel and "_canopy_refl_" not in rel]
        used = [rel for rel in textures if rel not in set(masters)]
        self.assertGreater(len(masters), 100)
        self.assertTrue(any("_canopy_refl_" in rel for rel in used))
        for preset_name in ("Linux", "Windows", "Linux Minimal", "Windows Minimal"):
            excludes = _split_patterns(self.presets[preset_name]["exclude_filter"])
            self.assertEqual([r for r in masters if not _matches_any(r, excludes)], [], preset_name)
            self.assertEqual([r for r in used if _matches_any(r, excludes)], [], preset_name)

    def test_full_presets_cover_structures_forests_water_and_geodetic_bundles(self) -> None:
        sample_bundle_files = (
            "assets/terrain/paris-1944/structures/manifest.json",
            "assets/terrain/paris-1944/structures/LICENSE-DATA.txt",
            "assets/terrain/paris-1944/structures/landmarks.json",
            "assets/terrain/paris-1944/structures/cells/c_0_0.bin",
            "assets/terrain/paris-1944/structures/blocks/b_0_0.bin",
            "assets/terrain/europe-1944/forests/manifest.json",
            "assets/terrain/europe-1944/forests/canopy.png.bin",
            "assets/terrain/europe-1944/forests/canopy_east.png.bin",
            "assets/terrain/europe-1944/forests/tiles/t_0_0.bin.gz",
            "assets/terrain/water-normandy-1944/water/manifest.json",
            "assets/terrain/water-normandy-1944/water/LICENSE-DATA.txt",
            "assets/terrain/water-normandy-1944/water/0_0.water",
            "assets/terrain/water-normandy-1944/water/0_-1.quays",
            "assets/terrain/europe-geodetic-1944/catalog.json",
            "assets/terrain/europe-geodetic-1944/LICENSE-DATA.txt",
            "assets/terrain/europe-geodetic-1944/h1200/0_32.bin",
            "assets/terrain/europe-geodetic-1944/rgb900/0_32.bin",
            "assets/terrain/europe-geodetic-detail-1944/catalog.json",
            "assets/terrain/europe-geodetic-detail-1944/rgb3600/59_91.jpg.bin",
            "assets/terrain/airfield-ortho-1944/manifest.json",
            "assets/terrain/airfield-ortho-1944/LICENSE-DATA.txt",
            "assets/terrain/airfield-ortho-1944/af_0001.jpg.bin",
            "assets/terrain/baked-lod-1944/manifest.json",
            "assets/terrain/baked-lod-1944/LICENSE-DATA.txt",
            "assets/terrain/baked-lod-1944/tiles/b_0_0.jpg.bin",
        )
        for preset_name in ("Linux", "Windows"):
            includes = _split_patterns(self.presets[preset_name]["include_filter"])
            excludes = _split_patterns(self.presets[preset_name]["exclude_filter"])
            for rel in sample_bundle_files:
                with self.subTest(preset=preset_name, file=rel):
                    self.assertTrue(_matches_any(rel, includes))
                    self.assertFalse(_matches_any(rel, excludes))
            # Raw terrain .jpg/.png duplicates stay excluded while .jpg.bin/.png.bin remain included.
            for dup in (
                "assets/terrain/europe-30m-tiles-1944/ortho/tile_00_00.jpg",
                "assets/terrain/normandy-1944/ortho.jpg",
                "assets/terrain/normandy-1944/landcover.png",
            ):
                self.assertTrue(_matches_any(dup, excludes), f"{dup} not excluded from {preset_name}")
            self.assertFalse(
                _matches_any("assets/terrain/europe-30m-tiles-1944/ortho/tile_00_00.jpg.bin", excludes),
            )

        server_excludes = _split_patterns(self.presets["Linux Server"]["exclude_filter"])
        self.assertTrue(_matches_any("assets/terrain/baked-lod-1944/manifest.json", server_excludes))
        self.assertTrue(_matches_any("assets/terrain/baked-lod-1944/tiles/b_0_0.jpg.bin", server_excludes))

    def test_minimal_presets_exclude_non_normandy_bundles_and_keep_rock(self) -> None:
        theatre_dirs = sorted(
            p.name for p in (ROOT / "theatres").iterdir() if p.is_dir()
        )
        for preset_name in ("Linux Minimal", "Windows Minimal", "Linux Server Minimal"):
            excludes = _split_patterns(self.presets[preset_name]["exclude_filter"])
            for region in theatre_dirs:
                if region == "normandy-1944":
                    continue
                sample = f"assets/terrain/{region}/structures/manifest.json"
                self.assertTrue(
                    _matches_any(sample, excludes),
                    f"{region} not excluded from {preset_name}",
                )
            self.assertTrue(_matches_any("assets/terrain/water-paris-1944/water/manifest.json", excludes))
            self.assertTrue(_matches_any("assets/terrain/baked-lod-1944/manifest.json", excludes))
            self.assertTrue(_matches_any("assets/terrain/solomons-1942/forests/manifest.json", excludes))
            self.assertTrue(_matches_any("assets/terrain/solomons-geodetic-1942/catalog.json", excludes))
            self.assertTrue(_matches_any("assets/terrain/solomons-geodetic-detail-1942/catalog.json", excludes))
            self.assertFalse(_matches_any("assets/terrain/earth-globe/meta.json", excludes))
            self.assertFalse(_matches_any("assets/terrain/solomons-1942/meta.json", excludes))
            self.assertFalse(_matches_any("assets/terrain/solomons-1942/LICENSE-DATA.txt", excludes))
            self.assertTrue(_matches_any("assets/terrain/normandy-1944/ortho.jpg", excludes))
            self.assertTrue(_matches_any("assets/terrain/normandy-1944/landcover.png", excludes))
            self.assertTrue(_matches_any("assets/terrain/europe-30m-tiles-1944/ortho/tile_0_0.jpg", excludes))
            self.assertTrue(_matches_any("tests/globe/catalog.json", excludes))
            self.assertFalse(_matches_any("assets/terrain/rock/rock_cliff_detail.png", excludes))
            self.assertFalse(_matches_any("assets/terrain/cliffs/coastal_cliffs.json", excludes))
            self.assertFalse(_matches_any("assets/terrain/normandy-1944/structures/cells/c_0_0.bin", excludes))
            if preset_name != "Linux Server Minimal":
                self.assertFalse(_matches_any("assets/terrain/normandy-1944/ortho.jpg.bin", excludes))
                self.assertFalse(_matches_any("assets/terrain/normandy-1944/forests/tiles/t_0_0.bin.gz", excludes))
            else:
                self.assertTrue(_matches_any("assets/terrain/normandy-1944/ortho.jpg.bin", excludes))
                self.assertTrue(_matches_any("assets/terrain/normandy-1944/forests/tiles/t_0_0.bin.gz", excludes))
                self.assertTrue(_matches_any("assets/aircraft/spitfire-mk9/model/spitfire-mk9_lod0.glb", excludes))

    def test_raw_read_assets_use_keep_importer(self) -> None:
        aircraft_csvs = _tracked_files("game/assets/aircraft/*/aero.csv")
        self.assertGreaterEqual(len(aircraft_csvs), 26)
        for csv_path in aircraft_csvs:
            imp = csv_path.with_name(csv_path.name + ".import")
            self.assertTrue(imp.is_file(), f"Missing {imp}")
            text = imp.read_text(encoding="utf-8")
            self.assertIn('importer="keep"', text, f"{imp} must use importer=\"keep\"")

        for png_path in _tracked_files("game/assets/forest/textures/*.png") + _tracked_files("game/assets/clutter/*.png"):
            imp = png_path.with_name(png_path.name + ".import")
            self.assertTrue(imp.is_file(), f"Missing {imp}")
            text = imp.read_text(encoding="utf-8")
            self.assertIn('importer="keep"', text, f"{imp} must use importer=\"keep\"")


if __name__ == "__main__":
    unittest.main()
