"""Content packs (ADR-0013): tile sets, split parts, compression choice, reproducibility.

Run: python3 -m unittest discover -s tests/python
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import fetch_terrain_bundle as fetch  # noqa: E402
import package_terrain as pack  # noqa: E402


def quiet(function, argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = function(argv)
    return code, out.getvalue()


class ContentPackTests(unittest.TestCase):
    def setUp(self):
        self._temp = tempfile.TemporaryDirectory(prefix="iron-skies-content-")
        self.root = Path(self._temp.name)
        self.source = self.root / "terrain"
        self.tiles = self.source / "tiles-fixture"
        (self.tiles / "tiles").mkdir(parents=True)
        (self.tiles / "catalog.json").write_text('{"id": "tiles-fixture"}')
        (self.tiles / "LICENSE-DATA.txt").write_text("CC0 fixture\n")
        (self.tiles / "build-log.jsonl").write_text("{}\n")
        for index in range(6):
            (self.tiles / "tiles" / f"tile_{index:02d}.r16z").write_bytes(
                os.urandom(3000))
        self.out = self.root / "packages"

    def tearDown(self):
        self._temp.cleanup()

    def package(self, *extra, out=None):
        out = out or self.out
        code, output = quiet(pack.main, [
            "--source", str(self.source), "--bundle", "tiles-fixture",
            "--out", str(out), *extra])
        self.assertEqual(code, 0, output)
        return json.loads((out / "manifest.json").read_text())

    def test_tile_set_with_catalog_is_a_bundle(self):
        self.assertIn("tiles-fixture", pack.bundle_ids(self.source, include_tracked=True))

    def test_incompressible_bundle_is_plain_tar(self):
        entry = self.package()["bundles"][0]
        self.assertEqual(entry["compression"], "none")
        self.assertTrue(entry["file"].endswith(".tar"))

    def test_compressible_bundle_uses_xz(self):
        for path in (self.tiles / "tiles").iterdir():
            path.write_bytes(bytes(4000))
        entry = self.package()["bundles"][0]
        self.assertEqual(entry["compression"], "xz")
        self.assertTrue(entry["file"].endswith(".tar.xz"))

    def test_split_parts_respect_limit_and_install_together(self):
        files = pack.terrain_files(self.tiles)
        parts = pack.split_parts(files, limit=7000)
        self.assertGreater(len(parts), 1)
        for part in parts:
            self.assertLessEqual(sum(p.stat().st_size for p in part), 7000)
        self.assertEqual([p for part in parts for p in part], files)

        entry, jobs = pack.plan_bundle(self.tiles, self.out, limit=7000)
        self.out.mkdir()
        entry = pack.finish_entry(entry, [pack._write_archive_job(job) for job in jobs])
        names = [part["file"] for part in entry["parts"]]
        self.assertEqual(names[0], f"tiles-fixture.part01-of-{len(jobs):02d}.tar")
        self.assertNotIn("file", entry)
        (self.out / "manifest.json").write_text(json.dumps(
            {"version": 2, "baseUrl": "", "bundles": [entry]}))

        dest = self.root / "dest"
        code, output = quiet(fetch.main, [
            "--manifest", str(self.out / "manifest.json"), "--source-dir", str(self.out),
            "--bundle", "tiles-fixture", "--dest", str(dest)])
        self.assertEqual(code, 0, output)
        for path in files:
            relative = path.relative_to(self.tiles)
            self.assertEqual((dest / "tiles-fixture" / relative).read_bytes(),
                             path.read_bytes())

    def test_build_log_and_structures_are_not_in_terrain_archives(self):
        (self.tiles / "structures").mkdir()
        (self.tiles / "structures" / "manifest.json").write_text("{}")
        names = {p.relative_to(self.tiles).as_posix()
                 for p in pack.terrain_files(self.tiles)}
        self.assertNotIn("build-log.jsonl", names)
        self.assertFalse(any(name.startswith("structures/") for name in names))

    def test_terrain_reinstall_keeps_installed_structures(self):
        self.package()
        dest = self.root / "dest"
        args = ["--manifest", str(self.out / "manifest.json"), "--source-dir",
                str(self.out), "--bundle", "tiles-fixture", "--dest", str(dest)]
        self.assertEqual(quiet(fetch.main, args)[0], 0)
        kept = dest / "tiles-fixture" / "structures" / "manifest.json"
        kept.parent.mkdir()
        kept.write_text("{}")
        self.assertEqual(quiet(fetch.main, args + ["--force"])[0], 0)
        self.assertTrue(kept.exists())

    def test_terrain_archives_are_reproducible(self):
        first = self.package(out=self.root / "a")["bundles"][0]
        os.utime(self.tiles / "catalog.json", (1, 1))
        second = self.package(out=self.root / "b")["bundles"][0]
        self.assertEqual(first["sha256"], second["sha256"])
        with tarfile.open(self.root / "a" / first["file"]) as tar:
            members = tar.getmembers()
        self.assertEqual([m.name for m in members], sorted(m.name for m in members))
        self.assertTrue(all(m.mtime == 0 and m.uid == 0 for m in members))

    def test_release_url_and_tag_are_recorded(self):
        manifest = self.package("--release-repo", "owner/repo",
                                "--release-tag", "content-2026.12.01")
        self.assertEqual(manifest["release"],
                         {"repo": "owner/repo", "tag": "content-2026.12.01"})
        part = manifest["bundles"][0]["parts"][0]
        self.assertEqual(part["url"], "https://github.com/owner/repo/releases/download/"
                                      f"content-2026.12.01/{part['file']}")

    def test_tampered_part_fails_and_installs_nothing(self):
        self.package()
        archive = self.out / "tiles-fixture.tar"
        data = bytearray(archive.read_bytes())
        data[600] ^= 0xFF
        archive.write_bytes(bytes(data))
        dest = self.root / "dest"
        code, _ = quiet(fetch.main, [
            "--manifest", str(self.out / "manifest.json"), "--source-dir", str(self.out),
            "--bundle", "tiles-fixture", "--dest", str(dest)])
        self.assertEqual(code, 1)
        self.assertFalse((dest / "tiles-fixture").exists())


if __name__ == "__main__":
    unittest.main()
