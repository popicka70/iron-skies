"""Offline tests for packaging and installing world-structures bundles (spec 0010 P8).

Builds the golden mini.osm fixture through the real builder, then exercises
``tools/package_terrain.py --structures`` and
``tools/fetch_terrain_bundle.py``. No network, no shared cache.

Run: python3 -m unittest discover -s tests/python
Needs numpy, shapely, osmium and rasterio (the fixture build uses them).
"""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_structures as cs  # noqa: E402
import fetch_terrain_bundle as fetch  # noqa: E402
import package_terrain as pack  # noqa: E402
import test_structures_fixture as fixture  # noqa: E402


def quiet(call, *args, **kwargs):
    """Run a CLI function without its progress output or tracebacks."""
    with contextlib.redirect_stdout(io.StringIO()) as out, \
            contextlib.redirect_stderr(io.StringIO()) as err:
        code = call(*args, **kwargs)
    return code, out.getvalue() + err.getvalue()


class StructurePackagingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._temp = tempfile.TemporaryDirectory(prefix="iron-skies-packaging-")
        cls.addClassCleanup(cls._temp.cleanup)
        cls.root = Path(cls._temp.name)
        cls.source = cls.root / "terrain"
        cls.bundle = cls.source / "fixture" / "structures"
        cls.theatre = fixture.fixture_theatre(cls.root)
        cls.manifest_path, _log = fixture.run_build(cls.theatre, cls.bundle)
        cls.digest = cs.digest(cls.manifest_path)[0]

    def setUp(self):
        self._case = tempfile.TemporaryDirectory(prefix="iron-skies-package-case-")
        self.addCleanup(self._case.cleanup)
        self.case = Path(self._case.name)

    def package(self, out_name="packages", *extra, source=None):
        out = self.case / out_name
        code, output = quiet(
            pack.main,
            ["--source", str(source or self.source),
             "--structures", "fixture", "--out", str(out), *extra],
        )
        self.assertEqual(code, 0, output)
        return out, output

    def test_archive_members_are_rooted_at_the_terrain_destination(self):
        out, _output = self.package()
        archive = out / "structures-fixture.tar.xz"
        self.assertTrue(archive.is_file())
        with tarfile.open(archive, "r:xz") as tar:
            names = tar.getnames()
            members = tar.getmembers()
        self.assertEqual(names, sorted(names))
        self.assertIn("fixture/structures/manifest.json", names)
        self.assertIn("fixture/structures/LICENSE-DATA.txt", names)
        self.assertIn("fixture/structures/landmarks.json", names)
        self.assertTrue(any(name.startswith("fixture/structures/cells/")
                            for name in names))
        self.assertTrue(any(name.startswith("fixture/structures/blocks/")
                            for name in names))
        for name in names:
            with self.subTest(member=name):
                self.assertTrue(name.startswith("fixture/structures/"))
                self.assertNotIn("..", Path(name).parts)
                self.assertFalse(Path(name).is_absolute())
        for member in members:
            with self.subTest(metadata=member.name):
                self.assertEqual((member.uid, member.gid, member.mtime),
                                 (0, 0, 0))
                self.assertEqual(member.mode, 0o644)
                self.assertIn(member.uname, ("", None))
                self.assertIn(member.gname, ("", None))

    def test_packaging_is_byte_deterministic(self):
        first, _ = self.package("first")
        second, _ = self.package("second")
        self.assertEqual(
            (first / "structures-fixture.tar.xz").read_bytes(),
            (second / "structures-fixture.tar.xz").read_bytes(),
        )
        first_entry = json.loads((first / "manifest.json").read_text())["bundles"][0]
        second_entry = json.loads((second / "manifest.json").read_text())["bundles"][0]
        self.assertEqual(first_entry["sha256"], second_entry["sha256"])
        self.assertEqual(first_entry["digest"], second_entry["digest"])

    def test_packaging_manifest_entry_and_digest(self):
        out, _ = self.package()
        manifest = json.loads((out / "manifest.json").read_text())
        [entry] = manifest["bundles"]
        self.assertEqual(entry["kind"], "structures")
        self.assertEqual(entry["id"], "fixture")
        self.assertEqual(entry["name"], "structures-fixture")
        self.assertEqual(entry["file"], "structures-fixture.tar.xz")
        self.assertEqual(entry["parts"][0]["file"], entry["file"])
        self.assertEqual(entry["parts"][0]["url"], "")  # no --base-url
        self.assertEqual(entry["sha256"], pack.sha256(out / entry["file"]))
        self.assertEqual(entry["digest"], self.digest)
        expected_files = [self.manifest_path,
                          self.bundle / "LICENSE-DATA.txt",
                          self.bundle / "landmarks.json"]
        expected_files += list(self.bundle.glob("cells/*.bin"))
        expected_files += list(self.bundle.glob("blocks/*.bin"))
        self.assertEqual(entry["files"], len(expected_files))
        self.assertEqual(entry["bytes"], (out / entry["file"]).stat().st_size)
        self.assertEqual(entry["uncompressedBytes"],
                         sum(path.stat().st_size for path in expected_files))

    def test_install_verifies_digest_and_keeps_terrain_files(self):
        out, _ = self.package()
        dest = self.case / "installed"
        terrain_file = dest / "fixture" / "heightmap.r16"
        terrain_file.parent.mkdir(parents=True)
        terrain_file.write_bytes(b"terrain bytes must survive")
        other = dest / "fixture" / "meta.json"
        other.write_text('{"id": "fixture"}')

        code, output = quiet(
            fetch.main,
            ["--manifest", str(out / "manifest.json"),
             "--source-dir", str(out),
             "--bundle", "structures-fixture",
             "--dest", str(dest)],
        )
        self.assertEqual(code, 0, output)
        installed = dest / "fixture" / "structures"
        self.assertTrue((installed / "manifest.json").is_file())
        self.assertTrue((installed / "landmarks.json").is_file())
        self.assertEqual(terrain_file.read_bytes(), b"terrain bytes must survive")
        self.assertEqual(other.read_text(), '{"id": "fixture"}')
        self.assertEqual(cs.digest(installed / "manifest.json")[0], self.digest)
        marker = json.loads((installed / ".installed.json").read_text())
        self.assertEqual(marker["kind"], "structures")
        self.assertEqual(marker["digest"], self.digest)

    def test_force_replaces_only_the_structures_directory(self):
        out, _ = self.package()
        dest = self.case / "installed"
        terrain_file = dest / "fixture" / "heightmap.r16"
        terrain_file.parent.mkdir(parents=True)
        terrain_file.write_bytes(b"keep me")
        stale = dest / "fixture" / "structures" / "c_99_99.bin"
        stale.parent.mkdir(parents=True)
        stale.write_bytes(b"stale")

        code, _ = quiet(
            fetch.main,
            ["--manifest", str(out / "manifest.json"),
             "--source-dir", str(out), "--bundle", "structures-fixture",
             "--dest", str(dest), "--force"],
        )
        self.assertEqual(code, 0)
        self.assertFalse(stale.exists())
        self.assertEqual(terrain_file.read_bytes(), b"keep me")

    def test_tampered_archive_fails_sha256_and_installs_nothing(self):
        out, _ = self.package()
        tampered = self.case / "tampered"
        shutil.copytree(out, tampered)
        archive = tampered / "structures-fixture.tar.xz"
        archive.write_bytes(archive.read_bytes() + b"tampered")
        dest = self.case / "tampered-dest"

        code, _ = quiet(
            fetch.main,
            ["--manifest", str(tampered / "manifest.json"),
             "--source-dir", str(tampered), "--bundle", "structures-fixture",
             "--dest", str(dest)],
        )
        self.assertEqual(code, 1)
        self.assertFalse((dest / "fixture" / "structures").exists())

    def test_checker_issues_refuse_packaging(self):
        source = self.case / "broken-source"
        shutil.copytree(self.source, source)
        manifest_path = source / "fixture" / "structures" / "manifest.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["counts"]["records"] += 1
        manifest_path.write_text(json.dumps(manifest))

        out = self.case / "broken-output"
        code, output = quiet(
            pack.main,
            ["--source", str(source), "--structures", "fixture",
             "--out", str(out)],
        )
        self.assertEqual(code, 1)
        self.assertIn("refusing to package", output)
        self.assertFalse((out / "structures-fixture.tar.xz").exists())

    def test_large_region_shards_by_block_superblock(self):
        saved = pack.SMALL_BUNDLE_BYTES
        pack.SMALL_BUNDLE_BYTES = 0  # force spatial sharding on the small fixture
        try:
            entry, plans = pack.plan_structures("fixture", self.source,
                                                self.case / "sharded")
        finally:
            pack.SMALL_BUNDLE_BYTES = saved
        self.assertGreater(len(plans), 1)
        names = [plan["meta"]["file"] for plan in plans]
        self.assertEqual(len(names), len(set(names)))
        self.assertTrue(any(".meta." in name for name in names))
        self.assertGreater(entry["files"], 2)

        def block_of(member):
            import re
            match = re.search(r"(?:cells/c_|blocks/b_)(-?\d+)_(-?\d+)\.bin$", member)
            if not match:
                return None
            x, y = int(match.group(1)), int(match.group(2))
            if "/cells/" in member:
                x, y = x // 4, y // 4
            return x, y

        block_shards = {}
        for plan in plans:
            for _path, member in plan["job"][1]:
                key = block_of(member)
                if key is not None and "/blocks/" in member:
                    block_shards.setdefault(key, set()).add(plan["meta"]["file"])
        for plan in plans:
            for _path, member in plan["job"][1]:
                key = block_of(member)
                if key is not None and "/cells/" in member and key in block_shards:
                    self.assertIn(plan["meta"]["file"], block_shards[key])

    def test_structures_all_packages_every_manifest(self):
        out = self.case / "all"
        code, output = quiet(
            pack.main,
            ["--source", str(self.source), "--structures-all", "--out", str(out)],
        )
        self.assertEqual(code, 0, output)
        entries = json.loads((out / "manifest.json").read_text())["bundles"]
        self.assertEqual([(entry["kind"], entry["id"]) for entry in entries],
                         [("structures", "fixture")])

    def test_list_shows_kind_and_size(self):
        out, _ = self.package()
        code, output = quiet(
            fetch.main, ["--manifest", str(out / "manifest.json"), "--list"])
        self.assertEqual(code, 0)
        self.assertIn("structures", output)
        self.assertIn("MiB", output)
        self.assertIn("structures-fixture", output)


class TerrainBundleRegressionTests(unittest.TestCase):
    """The structures work must not change terrain packaging or installation."""

    def test_terrain_bundle_still_packages_and_installs(self):
        with tempfile.TemporaryDirectory(prefix="iron-skies-terrain-pack-") as name:
            root = Path(name)
            source = root / "terrain"
            bundle = source / "terrain-fixture"
            bundle.mkdir(parents=True)
            (bundle / "meta.json").write_text('{"id": "terrain-fixture"}')
            (bundle / "heightmap.r16").write_bytes(b"height")
            out = root / "packages"
            code, output = quiet(
                pack.main,
                ["--source", str(source), "--bundle", "terrain-fixture",
                 "--out", str(out)],
            )
            self.assertEqual(code, 0, output)
            entry = json.loads((out / "manifest.json").read_text())["bundles"][0]
            self.assertEqual(entry["kind"], "terrain")

            dest = root / "dest"
            code, output = quiet(
                fetch.main,
                ["--manifest", str(out / "manifest.json"),
                 "--source-dir", str(out), "--bundle", "terrain-fixture",
                 "--dest", str(dest)],
            )
            self.assertEqual(code, 0, output)
            self.assertEqual((dest / "terrain-fixture" / "heightmap.r16").read_bytes(),
                             b"height")


if __name__ == "__main__":
    unittest.main()
