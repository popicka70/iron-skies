"""Content packs (ADR-0013): sharding, reuse, manifest versions, incremental install.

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
from unittest import mock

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
        (self.tiles / "ortho").mkdir()
        (self.tiles / "catalog.json").write_text('{"id": "tiles-fixture"}')
        (self.tiles / "LICENSE-DATA.txt").write_text("CC0 fixture\n")
        (self.tiles / "build-log.jsonl").write_text("{}\n")
        for x in range(8):
            for y in range(8):
                name = f"tile_{x:02d}_{y:02d}"
                (self.tiles / "tiles" / f"{name}.r16z").write_bytes(os.urandom(3000))
                image = os.urandom(1500)
                (self.tiles / "ortho" / f"{name}.jpg").write_bytes(image)
                (self.tiles / "ortho" / f"{name}.jpg.bin").write_bytes(image)
                (self.tiles / "ortho" / f"{name}.jpg.import").write_text("import\n")
        self.patch = self.source / "patch-fixture"
        self.patch.mkdir()
        (self.patch / "meta.json").write_text('{"id": "patch-fixture"}')
        (self.patch / "heightmap.r16").write_bytes(b"heightmap")
        (self.patch / "ortho.jpg").write_bytes(b"jpeg bytes")
        (self.patch / "ortho.jpg.bin").write_bytes(b"jpeg bytes")
        self.out = self.root / "packages"

    def tearDown(self):
        self._temp.cleanup()

    def package(self, *extra, out=None, bundle="tiles-fixture"):
        out = out or self.out
        code, output = quiet(pack.main, [
            "--source", str(self.source), "--bundle", bundle,
            "--out", str(out), *extra])
        self.assertEqual(code, 0, output)
        return json.loads((out / "manifest.json").read_text())

    def installed_files(self, source_bundle: Path):
        skip = {".import", ".uid", ".tmp", ".part"}
        names = {".DS_Store", "__pycache__", ".installed.json", "build-log.jsonl"}
        for path in source_bundle.rglob("*"):
            if not path.is_file() or path.suffix in skip:
                continue
            relative = path.relative_to(source_bundle)
            if any(part in names for part in relative.parts):
                continue
            yield relative

    # -- shard keying and names -------------------------------------------------

    def test_tile_shard_key_keeps_tile_and_ortho_together(self):
        self.assertEqual(pack.shard_key("terrain", "tiles/tile_07_58.r16z"), "s01_14")
        self.assertEqual(pack.shard_key("terrain", "ortho/tile_07_58.jpg"), "s01_14")
        self.assertEqual(pack.shard_key("terrain", "ortho/tile_07_58.jpg.bin"), "s01_14")
        self.assertEqual(pack.shard_key("terrain", "catalog.json"), "meta")
        self.assertEqual(pack.shard_key("terrain", "LICENSE-DATA.txt"), "meta")
        # Raw 90 m tiles xz-shrink to ~25 %, so they use 8 x 8 tiles per shard.
        self.assertEqual(pack.tile_shard_g("europe-90m-tiles-1944"), 8)
        self.assertEqual(pack.tile_shard_g("europe-30m-tiles-1944"), 4)
        self.assertEqual(
            pack.shard_key("terrain", "tiles/tile_07_58.r16",
                           pack.tile_shard_g("europe-90m-tiles-1944")), "s00_07")

    def test_structures_shard_key_keeps_block_and_cells_together(self):
        # 2 km cells under the same 8 km block, then the same 64 km super-block.
        self.assertEqual(pack.shard_key("structures", "cells/c_5_7.bin"),
                         pack.shard_key("structures", "blocks/b_1_1.bin"))
        self.assertEqual(pack.shard_key("structures", "cells/c_5_7.bin"), "b00_00")
        self.assertEqual(pack.shard_key("structures", "cells/c_32_0.bin"), "b01_00")
        self.assertEqual(pack.shard_key("structures", "blocks/b_8_0.bin"), "b01_00")
        self.assertEqual(pack.shard_key("structures", "manifest.json"), "meta")
        self.assertEqual(pack.shard_key("structures", "landmarks.json"), "meta")

    def test_shard_names_are_stable_and_unique(self):
        first = self.package(out=self.root / "a")
        second = self.package(out=self.root / "b")
        first_names = [part["file"] for part in first["bundles"][0]["parts"]]
        second_names = [part["file"] for part in second["bundles"][0]["parts"]]
        self.assertEqual(first_names, second_names)
        self.assertEqual(len(first_names), len(set(first_names)))
        self.assertIn("tiles-fixture.s00_00.tar", first_names)
        self.assertIn("tiles-fixture.meta.tar", first_names)

    def test_tile_and_ortho_members_share_an_archive(self):
        manifest = self.package()
        part = next(part for part in manifest["bundles"][0]["parts"]
                    if part["file"].startswith("tiles-fixture.s00_00"))
        with tarfile.open(self.out / part["file"]) as tar:
            names = tar.getnames()
        self.assertTrue(any(name.startswith("tiles/tile_00_") for name in names))
        self.assertTrue(any(name.startswith("ortho/tile_00_") for name in names))
        meta = next(part for part in manifest["bundles"][0]["parts"]
                    if part["file"].endswith(".meta.tar"))
        with tarfile.open(self.out / meta["file"]) as tar:
            self.assertEqual(tar.getnames(), ["LICENSE-DATA.txt", "catalog.json"])

    def test_small_non_tile_bundle_stays_one_shard(self):
        manifest = self.package(bundle="patch-fixture")
        [entry] = manifest["bundles"]
        self.assertEqual([part["file"] for part in entry["parts"]],
                         ["patch-fixture.tar"])
        self.assertEqual(entry["file"], "patch-fixture.tar")

    # -- ortho de-duplication ---------------------------------------------------

    def test_identical_jpg_bin_is_not_packed_and_is_recreated(self):
        manifest = self.package()
        entry = manifest["bundles"][0]
        recreated = [name for part in entry["parts"]
                     for name in part.get("recreate", [])]
        self.assertIn("ortho/tile_00_00.jpg.bin", recreated)
        for part in entry["parts"]:
            with tarfile.open(self.out / part["file"]) as tar:
                self.assertFalse(any(name.endswith(".jpg.bin")
                                     for name in tar.getnames()))

        dest = self.root / "dest"
        code, output = quiet(fetch.main, [
            "--manifest", str(self.out / "manifest.json"),
            "--source-dir", str(self.out), "--bundle", "tiles-fixture",
            "--dest", str(dest)])
        self.assertEqual(code, 0, output)
        installed = dest / "tiles-fixture"
        self.assertEqual((installed / "ortho/tile_00_00.jpg.bin").read_bytes(),
                         (self.tiles / "ortho/tile_00_00.jpg").read_bytes())

    def test_differing_jpg_bin_is_packed_twice(self):
        (self.tiles / "ortho/tile_02_02.jpg.bin").write_bytes(b"different bytes")
        manifest = self.package()
        entry = manifest["bundles"][0]
        part = next(part for part in entry["parts"]
                    if part["file"].startswith("tiles-fixture.s00_00"))
        self.assertNotIn("ortho/tile_02_02.jpg.bin", part.get("recreate", []))
        with tarfile.open(self.out / part["file"]) as tar:
            self.assertIn("ortho/tile_02_02.jpg.bin", tar.getnames())

    # -- manifests and reuse ----------------------------------------------------

    def test_committed_v2_manifest_still_reads(self):
        manifest = json.loads((ROOT / "content/manifest.json").read_text())
        self.assertEqual(manifest["version"], 2)
        self.assertEqual(manifest["release"]["tag"], "content-2026.12.01")
        entry = fetch.find_entry(manifest, "europe-30m-tiles-1944")
        parts = fetch.entry_parts(entry)
        self.assertEqual(len(parts), 4)
        self.assertEqual(fetch.part_tag(manifest, parts[0]), "content-2026.12.01")

    def test_v1_entry_reads(self):
        entry = {"kind": "terrain", "id": "old", "file": "old.tar.xz",
                 "sha256": "abc", "bytes": 3}
        self.assertEqual(fetch.entry_parts(entry)[0]["file"], "old.tar.xz")

    def test_v2_manifest_installs(self):
        manifest = self.package(bundle="patch-fixture",
                                out=self.root / "v2")
        manifest["version"] = 2
        manifest.pop("release", None)
        for entry in manifest["bundles"]:
            for part in entry["parts"]:
                part.pop("tag", None)
                part.pop("members", None)
                part.pop("membersSha256", None)
                part.pop("recreate", None)
        path = self.root / "v2" / "manifest.json"
        path.write_text(json.dumps(manifest))
        dest = self.root / "v2-dest"
        code, output = quiet(fetch.main, [
            "--manifest", str(path), "--source-dir", str(self.root / "v2"),
            "--bundle", "patch-fixture", "--dest", str(dest)])
        self.assertEqual(code, 0, output)
        self.assertEqual((dest / "patch-fixture/heightmap.r16").read_bytes(),
                         b"heightmap")

    def test_reuse_matches_unchanged_parts_and_keeps_new_ones(self):
        first = self.package("--release-repo", "owner/repo",
                             "--release-tag", "content-A", out=self.root / "a")
        (self.tiles / "tiles/tile_00_00.r16z").write_bytes(os.urandom(3000))
        second = self.package("--release-repo", "owner/repo",
                              "--release-tag", "content-B", out=self.root / "b")
        plan = pack.apply_reuse(
            second["bundles"], first, "content-B",
            "https://github.com/owner/repo/releases/download/content-B")
        self.assertTrue(plan["upload"])
        changed = {item["file"] for item in plan["upload"]}
        reused = {item["file"] for item in plan["reused"]}
        self.assertTrue(any(name.startswith("tiles-fixture.s00_00")
                            for name in changed))
        self.assertIn("tiles-fixture.meta.tar", reused)
        self.assertFalse(changed & reused)
        for entry in second["bundles"]:
            for part in entry["parts"]:
                if part["file"] in reused:
                    self.assertEqual(part["tag"], "content-A")
                    self.assertIn("/content-A/", part["url"])
                else:
                    self.assertEqual(part["tag"], "content-B")
                    self.assertIn("/content-B/", part["url"])
        # Small files first.
        sizes = [item["bytes"] for item in plan["upload"]]
        self.assertEqual(sizes, sorted(sizes))

    def test_reuse_requires_the_same_shard_file_name(self):
        first = {"release": {"tag": "content-A"}, "bundles": [{"parts": [{
            "file": "old-name.tar", "sha256": "abc", "bytes": 3, "url": "u"}]}]}
        second = [{"parts": [{"file": "new-name.tar", "sha256": "abc", "bytes": 3}]}]
        plan = pack.apply_reuse(second, first, "content-B", "")
        self.assertEqual(second[0]["parts"][0]["tag"], "content-B")
        self.assertEqual([item["file"] for item in plan["upload"]], ["new-name.tar"])
        self.assertEqual(plan["reused"], [])

    def test_new_and_removed_parts_are_planned(self):
        first = self.package("--release-tag", "content-A", out=self.root / "a")
        for path in (self.tiles / "ortho").glob("tile_0[0-3]_0[0-3].jpg*"):
            path.unlink()
        for path in (self.tiles / "tiles").glob("tile_0[0-3]_0[0-3].r16z"):
            path.unlink()
        second = self.package("--release-tag", "content-B", out=self.root / "b")
        plan = pack.apply_reuse(second["bundles"], first, "content-B", "")
        removed = {part["file"] for entry in first["bundles"]
                   for part in entry["parts"]}
        removed -= {part["file"] for entry in second["bundles"]
                    for part in entry["parts"]}
        self.assertIn("tiles-fixture.s00_00.tar", removed)
        self.assertIn("tiles-fixture.meta.tar", {item["file"] for item in plan["reused"]})
        self.assertIn("tiles-fixture.s01_00.tar", {item["file"] for item in plan["reused"]})

    # -- install ----------------------------------------------------------------

    def test_split_parts_respect_limit_and_install_together(self):
        entry, plans = pack.plan_bundle(self.tiles, self.out, limit=7000)
        self.assertGreater(len(plans), 1)
        for plan in plans:
            archive, members, _compression = plan["job"]
            self.assertLessEqual(sum(Path(path).stat().st_size
                                     for path, _name in members), 7000)
        self.out.mkdir()
        parts = [pack._build_part(plan) for plan in plans]
        entry = pack.finish_entry(entry, parts)
        self.assertNotIn("file", entry)
        (self.out / "manifest.json").write_text(json.dumps(
            {"version": 3, "baseUrl": "", "bundles": [entry]}))

        dest = self.root / "dest"
        code, output = quiet(fetch.main, [
            "--manifest", str(self.out / "manifest.json"), "--source-dir", str(self.out),
            "--bundle", "tiles-fixture", "--dest", str(dest)])
        self.assertEqual(code, 0, output)
        for relative in self.installed_files(self.tiles):
            self.assertEqual((dest / "tiles-fixture" / relative).read_bytes(),
                             (self.tiles / relative).read_bytes())

    def test_build_log_imports_and_structures_are_not_installed(self):
        (self.tiles / "structures").mkdir()
        (self.tiles / "structures" / "manifest.json").write_text("{}")
        manifest = self.package()
        for part in manifest["bundles"][0]["parts"]:
            with tarfile.open(self.out / part["file"]) as tar:
                names = tar.getnames()
            self.assertNotIn("build-log.jsonl", names)
            self.assertFalse(any(name.endswith(".import") for name in names))
            self.assertFalse(any(name.startswith("structures/") for name in names))

    def test_incremental_install_downloads_only_changed_shard(self):
        self.package("--release-tag", "content-A", out=self.root / "a")
        dest = self.root / "dest"
        code, output = quiet(fetch.main, [
            "--manifest", str(self.root / "a/manifest.json"),
            "--source-dir", str(self.root / "a"), "--bundle", "tiles-fixture",
            "--dest", str(dest)])
        self.assertEqual(code, 0, output)
        changed_relative = Path("tiles/tile_00_00.r16z")
        (self.tiles / changed_relative).write_bytes(os.urandom(3000))
        self.package("--release-tag", "content-B", out=self.root / "b")

        fetched = []
        original = fetch.fetch_part

        def record(manifest, part, source_dir, scratch):
            fetched.append(part["file"])
            return original(manifest, part, source_dir, scratch)

        with mock.patch.object(fetch, "fetch_part", record):
            code, output = quiet(fetch.main, [
                "--manifest", str(self.root / "b/manifest.json"),
                "--source-dir", str(self.root / "b"), "--bundle", "tiles-fixture",
                "--dest", str(dest)])
        self.assertEqual(code, 0, output)
        self.assertEqual(fetched, ["tiles-fixture.s00_00.tar"])
        self.assertEqual((dest / "tiles-fixture" / changed_relative).read_bytes(),
                         (self.tiles / changed_relative).read_bytes())
        for relative in self.installed_files(self.tiles):
            self.assertEqual((dest / "tiles-fixture" / relative).read_bytes(),
                             (self.tiles / relative).read_bytes())
        marker = json.loads((dest / "tiles-fixture/.installed.json").read_text())
        self.assertEqual(marker["version"], 3)
        self.assertEqual(len(marker["shards"]), 5)

    def test_incremental_install_refreshes_recreated_jpg_bin(self):
        self.package("--release-tag", "content-A", out=self.root / "a")
        dest = self.root / "dest"
        code, output = quiet(fetch.main, [
            "--manifest", str(self.root / "a/manifest.json"),
            "--source-dir", str(self.root / "a"), "--bundle", "tiles-fixture",
            "--dest", str(dest)])
        self.assertEqual(code, 0, output)
        image = b"new jpeg bytes"
        (self.tiles / "ortho/tile_00_00.jpg").write_bytes(image)
        (self.tiles / "ortho/tile_00_00.jpg.bin").write_bytes(image)
        self.package("--release-tag", "content-B", out=self.root / "b")
        code, output = quiet(fetch.main, [
            "--manifest", str(self.root / "b/manifest.json"),
            "--source-dir", str(self.root / "b"), "--bundle", "tiles-fixture",
            "--dest", str(dest)])
        self.assertEqual(code, 0, output)
        self.assertEqual((dest / "tiles-fixture/ortho/tile_00_00.jpg").read_bytes(),
                         image)
        self.assertEqual((dest / "tiles-fixture/ortho/tile_00_00.jpg.bin").read_bytes(),
                         image)

    def test_removed_shard_deletes_its_members(self):
        first = self.package("--release-tag", "content-A", out=self.root / "a")
        dest = self.root / "dest"
        code, output = quiet(fetch.main, [
            "--manifest", str(self.root / "a/manifest.json"),
            "--source-dir", str(self.root / "a"), "--bundle", "tiles-fixture",
            "--dest", str(dest)])
        self.assertEqual(code, 0, output)
        removed_part = next(part for part in first["bundles"][0]["parts"]
                            if part["file"].startswith("tiles-fixture.s00_00"))
        with tarfile.open(self.root / "a" / removed_part["file"]) as tar:
            old_members = tar.getnames()
        for path in (self.tiles / "ortho").glob("tile_0[0-3]_0[0-3].jpg*"):
            path.unlink()
        for path in (self.tiles / "tiles").glob("tile_0[0-3]_0[0-3].r16z"):
            path.unlink()
        self.package("--release-tag", "content-B", out=self.root / "b")
        code, output = quiet(fetch.main, [
            "--manifest", str(self.root / "b/manifest.json"),
            "--source-dir", str(self.root / "b"), "--bundle", "tiles-fixture",
            "--dest", str(dest)])
        self.assertEqual(code, 0, output)
        for member in old_members:
            self.assertFalse((dest / "tiles-fixture" / member).exists(), member)
        self.assertTrue((dest / "tiles-fixture/tiles/tile_04_04.r16z").is_file())

    def test_force_reinstalls_every_shard(self):
        self.package(out=self.root / "a")
        dest = self.root / "dest"
        args = ["--manifest", str(self.root / "a/manifest.json"), "--source-dir",
                str(self.root / "a"), "--bundle", "tiles-fixture", "--dest", str(dest)]
        self.assertEqual(quiet(fetch.main, args)[0], 0)
        fetched = []
        original = fetch.fetch_part

        def record(manifest, part, source_dir, scratch):
            fetched.append(part["file"])
            return original(manifest, part, source_dir, scratch)

        with mock.patch.object(fetch, "fetch_part", record):
            self.assertEqual(quiet(fetch.main, args + ["--force"])[0], 0)
        self.assertEqual(len(fetched), 5)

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

    def test_parts_download_from_their_own_tag(self):
        archive = self.root / "x.tar"
        archive.write_bytes(b"archive bytes")
        manifest = {"release": {"repo": "owner/repo", "tag": "content-new"},
                    "baseUrl": ""}
        part = {"file": "x.tar", "sha256": pack.sha256(archive),
                "bytes": archive.stat().st_size, "tag": "content-old"}
        scratch = self.root / "scratch"
        scratch.mkdir()

        def fake_gh(repo, tag, file, destination):
            self.assertEqual((repo, tag, file), ("owner/repo", "content-old", "x.tar"))
            destination.write_bytes(archive.read_bytes())

        with mock.patch.object(fetch.shutil, "which", return_value="/usr/bin/gh"), \
                mock.patch.object(fetch, "gh_download", fake_gh):
            fetched = fetch.fetch_part(manifest, part, None, scratch)
        self.assertEqual(fetched.read_bytes(), b"archive bytes")

    def test_terrain_archives_are_reproducible(self):
        first = self.package(out=self.root / "a")["bundles"][0]
        os.utime(self.tiles / "catalog.json", (1, 1))
        second = self.package(out=self.root / "b")["bundles"][0]
        self.assertEqual([p["sha256"] for p in first["parts"]],
                         [p["sha256"] for p in second["parts"]])
        with tarfile.open(self.root / "a" / first["parts"][0]["file"]) as tar:
            members = tar.getmembers()
        self.assertEqual([m.name for m in members], sorted(m.name for m in members))
        self.assertTrue(all(m.mtime == 0 and m.uid == 0 for m in members))

    def test_release_url_and_tag_are_recorded(self):
        manifest = self.package("--release-repo", "owner/repo",
                                "--release-tag", "content-2026.12.03")
        self.assertEqual(manifest["release"],
                         {"repo": "owner/repo", "tag": "content-2026.12.03"})
        part = manifest["bundles"][0]["parts"][0]
        self.assertEqual(part["tag"], "content-2026.12.03")
        self.assertEqual(part["url"], "https://github.com/owner/repo/releases/download/"
                                      f"content-2026.12.03/{part['file']}")

    def test_tampered_part_fails_and_installs_nothing(self):
        manifest = self.package(bundle="patch-fixture")
        archive = self.out / "patch-fixture.tar"
        data = bytearray(archive.read_bytes())
        data[600] ^= 0xFF
        archive.write_bytes(bytes(data))
        dest = self.root / "dest"
        code, _ = quiet(fetch.main, [
            "--manifest", str(self.out / "manifest.json"), "--source-dir", str(self.out),
            "--bundle", "patch-fixture", "--dest", str(dest)])
        self.assertEqual(code, 1)
        self.assertFalse((dest / "patch-fixture").exists())

    def test_upload_plan_reports_asset_count(self):
        manifest = self.package("--release-tag", "content-A")
        plan = pack.apply_reuse(manifest["bundles"], None, "content-A", "")
        self.assertEqual(plan["assetCount"],
                         sum(len(entry["parts"]) for entry in manifest["bundles"]))
        self.assertEqual(plan["uploadBytes"],
                         sum(part["bytes"] for entry in manifest["bundles"]
                             for part in entry["parts"]))
        self.assertEqual(plan["reused"], [])

    def test_baked_lod_discovery_macro_sharding_and_install(self):
        lod = self.source / "baked-lod-1944"
        (lod / "tiles").mkdir(parents=True)
        (lod / "manifest.json").write_text('{"version": 1, "tiles": []}', encoding="utf-8")
        (lod / "LICENSE-DATA.txt").write_text("S2GM + OSM + WorldCover\n", encoding="utf-8")
        samples = {
            "b_-2_31.jpg.bin": "west",
            "b_80_20.jpg.bin": "central-nordic",
            "b_180_-60.jpg.bin": "med-east",
        }
        for fname in samples:
            (lod / "tiles" / fname).write_bytes(os.urandom(1200))
        self.assertIn("baked-lod-1944", pack.bundle_ids(self.source))
        for fname, expected_shard in samples.items():
            self.assertEqual(pack.shard_key("terrain", f"tiles/{fname}"), expected_shard)
        self.assertEqual(pack.shard_key("terrain", "manifest.json"), "meta")

        manifest = self.package(bundle="baked-lod-1944")
        part_files = {p["file"] for p in manifest["bundles"][0]["parts"]}
        self.assertEqual(part_files, {
            "baked-lod-1944.west.tar",
            "baked-lod-1944.central-nordic.tar",
            "baked-lod-1944.med-east.tar",
            "baked-lod-1944.meta.tar",
        })
        dest = self.root / "dest-lod"
        code, output = quiet(fetch.main, [
            "--manifest", str(self.out / "manifest.json"),
            "--source-dir", str(self.out),
            "--bundle", "baked-lod-1944",
            "--dest", str(dest),
        ])
        self.assertEqual(code, 0, output)
        for fname in samples:
            self.assertTrue((dest / "baked-lod-1944" / "tiles" / fname).is_file())
        self.assertTrue((dest / "baked-lod-1944" / "LICENSE-DATA.txt").is_file())


if __name__ == "__main__":
    unittest.main()


class MemberPathSafetyTests(unittest.TestCase):
    """Manifest ``recreate`` entries and installed member lists cannot leave the root."""

    def test_member_path_rejects_escapes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "bundle"
            root.mkdir()
            for bad in ("", "/etc/passwd", "../outside.txt", "a/../../outside.txt",
                        "a\\..\\outside.txt"):
                with self.assertRaises(RuntimeError, msg=bad):
                    fetch.member_path(root, bad)
            self.assertEqual(fetch.member_path(root, "ortho/tile_01_02.jpg"),
                             root / "ortho" / "tile_01_02.jpg")

    def test_remove_members_does_not_delete_outside_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "bundle"
            root.mkdir()
            outside = Path(tmp) / "keep.txt"
            outside.write_text("keep", encoding="utf-8")
            with self.assertRaises(RuntimeError):
                fetch.remove_members(root, ["../keep.txt"])
            self.assertTrue(outside.is_file())

    def test_recreate_members_only_writes_jpg_bin_inside_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "bundle"
            (root / "ortho").mkdir(parents=True)
            (root / "ortho" / "tile_00_00.jpg").write_bytes(b"jpg")
            fetch.recreate_members(root, {"recreate": ["ortho/tile_00_00.jpg.bin"]})
            self.assertEqual((root / "ortho" / "tile_00_00.jpg.bin").read_bytes(), b"jpg")
            for bad in ("../evil.jpg.bin", "ortho/tile_00_00.txt"):
                with self.assertRaises(RuntimeError, msg=bad):
                    fetch.recreate_members(root, {"recreate": [bad]})
            self.assertFalse((Path(tmp) / "evil.jpg.bin").exists())
