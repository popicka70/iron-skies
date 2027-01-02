"""Tests for modular Godot PCK v4 world packs (tools/build_pck_packs.py) and installer."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import build_pck_packs as bpp  # noqa: E402


class ModularPckPackTests(unittest.TestCase):
    def test_pck_v4_roundtrip_alignment_and_path_padding(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            src = tdp / "src"
            src.mkdir()
            # Exercise all 4 path lengths mod 4 (0, 1, 2, 3) plus empty and binary payloads.
            samples = {
                "a/bc": b"hello",                   # len=4 (mod 4 == 0)
                "a/bcd": b"",                       # len=5 (mod 4 == 1)
                "a/bcde": b"\x00\x01\x02\x03" * 9,  # len=6 (mod 4 == 2)
                "a/bcdef": b"Z" * 1025,             # len=7 (mod 4 == 3)
            }
            entries = []
            for rel, data in samples.items():
                fp = src / rel
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_bytes(data)
                entries.append(bpp.SourceEntry(rel, fp, len(data)))

            pck_a = tdp / "out_a.pck"
            pck_b = tdp / "out_b.pck"
            size_a, sha_a = bpp.write_pck_v4(pck_a, entries)
            size_b, sha_b = bpp.write_pck_v4(pck_b, list(reversed(entries)))

            # Deterministic regardless of input ordering.
            self.assertEqual(size_a, size_b)
            self.assertEqual(sha_a, sha_b)

            rows = bpp.read_pck_v4_index(pck_a)
            self.assertEqual([r[0] for r in rows], sorted(samples))
            raw = pck_a.read_bytes()
            for rel, abs_ofs, size, md5_hex in rows:
                self.assertEqual(abs_ofs % bpp.PCK_ALIGN, 0)
                payload = raw[abs_ofs : abs_ofs + size]
                self.assertEqual(payload, samples[rel])
                self.assertEqual(md5_hex, hashlib.md5(payload).hexdigest())

    def test_plan_build_reuse_and_installer_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            game = tdp / "game"
            terrain = game / "assets" / "terrain"

            # Synthetic subset covering sim (gzip + plain) and visual packs.
            def put(rel: str, data: bytes) -> None:
                p = game / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(data)

            # Normandy must be excluded (already in Minimal base).
            put("assets/terrain/normandy-1944/heightmap.r16", b"N" * 64)
            put("assets/terrain/normandy-1944/structures/manifest.json", b"{}")

            # Continental heights (sim, gzip) + ortho (visual, plain)
            put("assets/terrain/alps-1944/heightmap.r16", b"\x00\x10" * 512)
            put("assets/terrain/alps-1944/meta.json", b'{"id":"alps-1944"}')
            put("assets/terrain/alps-1944/ortho.jpg.bin", b"\xff\xd8\xff\xe0ALPS")
            put("assets/terrain/alps-1944/ortho.jpg", b"DUPLICATE_IGNORED")

            # Structures (sim, plain)
            put("assets/terrain/paris-1944/structures/manifest.json", b'{"version":2}')
            put("assets/terrain/paris-1944/structures/cells/c_0_0.bin", b"CELL0")

            # Baked LOD (visual, plain)
            put("assets/terrain/baked-lod-1944/manifest.json", b'{"version":1}')
            put("assets/terrain/baked-lod-1944/tiles/b_0_0.jpg.bin", b"\xff\xd8LOD")

            specs = bpp.plan_packs(game, max_pack_bytes=1024 * 1024)
            self.assertEqual(bpp.verify_no_overlap(specs), 7)
            all_rels = {e.rel_path for s in specs for e in s.entries}
            self.assertNotIn("assets/terrain/normandy-1944/heightmap.r16", all_rels)
            self.assertNotIn("assets/terrain/alps-1944/ortho.jpg", all_rels)
            self.assertIn("assets/terrain/alps-1944/ortho.jpg.bin", all_rels)
            self.assertIn("assets/terrain/paris-1944/structures/cells/c_0_0.bin", all_rels)

            out1 = tdp / "out1"
            rc = bpp.main([
                "--game-root", str(game),
                "--out", str(out1),
                "--repo", "owner/repo",
                "--tag", "world-pck-2026.12.19",
                "--jobs", "2",
            ])
            self.assertEqual(rc, 0)
            manifest1 = json.loads((out1 / "world-packs.json").read_text(encoding="utf-8"))
            self.assertEqual(len(manifest1["packs"]), 4)

            # Reuse check: unchanged content under a newer tag plans 0 uploads.
            out2 = tdp / "out2"
            rc2 = bpp.main([
                "--game-root", str(game),
                "--out", str(out2),
                "--repo", "owner/repo",
                "--tag", "world-pck-2026.12.20",
                "--previous", str(out1 / "world-packs.json"),
                "--jobs", "2",
            ])
            self.assertEqual(rc2, 0)
            plan2 = json.loads((out2 / "upload-plan.json").read_text(encoding="utf-8"))
            self.assertEqual(len(plan2["upload"]), 0)
            self.assertEqual(len(plan2["reused"]), 4)

            # Round-trip test install-world-packs.sh (--profile server vs --profile full + --verify).
            installer = ROOT / "tools" / "launchers" / "install-world-packs.sh"
            srv_packs = tdp / "srv_packs"
            res_srv = subprocess.run(
                [
                    "bash", str(installer),
                    "--manifest", str(out1 / "world-packs.json"),
                    "--packs-dir", str(srv_packs),
                    "--source-dir", str(out1),
                    "--profile", "server",
                ],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(res_srv.returncode, 0, res_srv.stderr + res_srv.stdout)
            self.assertEqual(len(list(srv_packs.glob("*.pck"))), 2)

            full_packs = tdp / "full_packs"
            res_full = subprocess.run(
                [
                    "bash", str(installer),
                    "--manifest", str(out1 / "world-packs.json"),
                    "--packs-dir", str(full_packs),
                    "--source-dir", str(out1),
                    "--profile", "full",
                ],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(res_full.returncode, 0, res_full.stderr + res_full.stdout)
            self.assertEqual(len(list(full_packs.glob("*.pck"))), 4)

            res_verify = subprocess.run(
                [
                    "bash", str(installer),
                    "--manifest", str(out1 / "world-packs.json"),
                    "--packs-dir", str(full_packs),
                    "--profile", "full",
                    "--verify",
                ],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(res_verify.returncode, 0, res_verify.stderr + res_verify.stdout)

            # Confirm decompressed gzip pack is a valid readable PCK v4 containing alps heightmap.
            rows = bpp.read_pck_v4_index(full_packs / "world-continental-heights.pck")
            self.assertIn("assets/terrain/alps-1944/heightmap.r16", [r[0] for r in rows])

    def test_solomons_packs_additive_only_groups_and_unpack_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            game = tdp / "game"

            def put(rel: str, data: bytes) -> None:
                p = game / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(data)

            # Committed Minimal-base files must NOT be packaged into world-solomons-*.
            put("assets/terrain/solomons-1942/meta.json", b'{"id":"solomons-1942"}')
            put("assets/terrain/solomons-1942/LICENSE-DATA.txt", b"base license")

            # Solomons heights (sim)
            sol_heights_files = {
                "assets/terrain/solomons-geodetic-1942/catalog.json": b'{"theatre":"solomons-1942"}',
                "assets/terrain/solomons-geodetic-1942/LICENSE-DATA.txt": b"copernicus dem",
                "assets/terrain/solomons-geodetic-1942/h75/h_s10_e160.bin": b"H75DATA" * 8,
                "assets/terrain/solomons-geodetic-1942/h300/h_s09_e159.bin": b"H300DATA" * 8,
            }
            # Solomons visual (RGB + detail RGB + forests)
            sol_visual_files = {
                "assets/terrain/solomons-geodetic-1942/rgb225/rgb_s10_e160.bin": b"RGB225" * 16,
                "assets/terrain/solomons-geodetic-1942/rgb900/rgb_s09_e159.bin": b"RGB900" * 16,
                "assets/terrain/solomons-geodetic-detail-1942/catalog.json": b'{"detail":true}',
                "assets/terrain/solomons-geodetic-detail-1942/LICENSE-DATA.txt": b"sentinel-2",
                "assets/terrain/solomons-geodetic-detail-1942/rgb3600/d_0_0.jpg.bin": b"\xff\xd8DETAIL",
                "assets/terrain/solomons-1942/forests/manifest.json": b'{"version":1}',
                "assets/terrain/solomons-1942/forests/LICENSE-DATA.txt": b"worldcover",
                "assets/terrain/solomons-1942/forests/canopy.png.bin": b"\x89PNGCANOPY",
                "assets/terrain/solomons-1942/forests/tiles/f_0_0.bin.gz": b"\x1f\x8bFOREST",
            }
            for rel, data in {**sol_heights_files, **sol_visual_files}.items():
                put(rel, data)

            # Mutated Europe file on disk to prove --only-groups preserves previous Europe entries verbatim.
            put("assets/terrain/alps-1944/heightmap.r16", b"CHANGED_LOCALLY" * 32)

            prior_euro_sim = {
                "id": "world-continental-heights",
                "group": "continental-heights",
                "role": "sim",
                "description": "Continental Europe heights",
                "pckFile": "world-continental-heights.pck",
                "pckBytes": 12345,
                "pckSha256": "1" * 64,
                "asset": "world-continental-heights.pck.gz",
                "compression": "gzip",
                "downloadBytes": 4567,
                "downloadSha256": "2" * 64,
                "files": 10,
                "tag": "world-pck-2026.12.19",
                "url": "https://github.com/owner/repo/releases/download/world-pck-2026.12.19/world-continental-heights.pck.gz",
            }
            prior_euro_vis = {
                "id": "world-baked-lod",
                "group": "baked-lod",
                "role": "visual",
                "description": "Baked LOD",
                "pckFile": "world-baked-lod.pck",
                "pckBytes": 23456,
                "pckSha256": "3" * 64,
                "asset": "world-baked-lod.pck",
                "compression": "none",
                "downloadBytes": 23456,
                "downloadSha256": "3" * 64,
                "files": 20,
                "tag": "world-pck-2026.12.19",
                "url": "https://github.com/owner/repo/releases/download/world-pck-2026.12.19/world-baked-lod.pck",
            }
            prev_manifest_path = tdp / "prev-world-packs.json"
            prev_manifest_path.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "release": {"repo": "owner/repo", "tag": "world-pck-2026.12.19"},
                        "packs": [prior_euro_sim, prior_euro_vis],
                    },
                    indent=2,
                ),
                encoding="utf-8",
            )

            # --only-groups without --previous must fail cleanly.
            with self.assertRaises(SystemExit) as ctx:
                bpp.main([
                    "--game-root", str(game),
                    "--tag", "world-pck-2027.01.01",
                    "--only-groups", "solomons-heights",
                ])
            self.assertEqual(ctx.exception.code, 2)

            specs = bpp.plan_packs(game, only_groups={"solomons-heights", "solomons-visual"})
            self.assertEqual([s.pack_id for s in specs], ["world-solomons-heights", "world-solomons-visual"])
            self.assertEqual([s.role for s in specs], ["sim", "visual"])
            self.assertEqual([s.compress for s in specs], ["none", "none"])
            h_rels = {e.rel_path for e in specs[0].entries}
            v_rels = {e.rel_path for e in specs[1].entries}
            self.assertEqual(h_rels, set(sol_heights_files))
            self.assertEqual(v_rels, set(sol_visual_files))
            self.assertNotIn("assets/terrain/solomons-1942/meta.json", h_rels | v_rels)
            self.assertNotIn("assets/terrain/solomons-1942/LICENSE-DATA.txt", h_rels | v_rels)

            out = tdp / "out-additive"
            rc = bpp.main([
                "--game-root", str(game),
                "--out", str(out),
                "--repo", "owner/repo",
                "--tag", "world-pck-2027.01.01",
                "--previous", str(prev_manifest_path),
                "--only-groups", "solomons-heights,solomons-visual",
                "--jobs", "2",
            ])
            self.assertEqual(rc, 0)

            manifest = json.loads((out / "world-packs.json").read_text(encoding="utf-8"))
            self.assertIn("Solomon Islands", manifest["profiles"]["full"]["description"])
            self.assertEqual(
                [p["id"] for p in manifest["packs"]],
                [
                    "world-continental-heights",
                    "world-solomons-heights",
                    "world-baked-lod",
                    "world-solomons-visual",
                ],
            )
            by_id = {p["id"]: p for p in manifest["packs"]}
            # Preserved Europe packs must remain byte-for-byte identical to --previous.
            self.assertEqual(by_id["world-continental-heights"], prior_euro_sim)
            self.assertEqual(by_id["world-baked-lod"], prior_euro_vis)
            self.assertEqual(by_id["world-solomons-heights"]["tag"], "world-pck-2027.01.01")
            self.assertEqual(by_id["world-solomons-visual"]["tag"], "world-pck-2027.01.01")

            upload_plan = json.loads((out / "upload-plan.json").read_text(encoding="utf-8"))
            self.assertEqual(
                [u["asset"] for u in upload_plan["upload"]],
                ["world-solomons-heights.pck", "world-solomons-visual.pck"],
            )
            self.assertEqual(
                [(r["asset"], r["tag"]) for r in upload_plan["reused"]],
                [
                    ("world-continental-heights.pck.gz", "world-pck-2026.12.19"),
                    ("world-baked-lod.pck", "world-pck-2026.12.19"),
                ],
            )

            # Dev-checkout hydration round-trip via install-world-packs.sh --group ... --unpack-to
            installer = ROOT / "tools" / "launchers" / "install-world-packs.sh"
            hydrated_game = tdp / "hydrated_game"
            res_unpack = subprocess.run(
                [
                    "bash", str(installer),
                    "--manifest", str(out / "world-packs.json"),
                    "--source-dir", str(out),
                    "--group", "solomons-heights",
                    "--group", "solomons-visual",
                    "--unpack-to", str(hydrated_game),
                ],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(res_unpack.returncode, 0, res_unpack.stderr + res_unpack.stdout)
            for rel, expected in {**sol_heights_files, **sol_visual_files}.items():
                got_path = hydrated_game / rel
                self.assertTrue(got_path.is_file(), f"Missing unpacked file: {rel}")
                self.assertEqual(got_path.read_bytes(), expected)
            self.assertFalse((ROOT / "tools" / "launchers" / "packs").exists())

            # Unknown --group must exit non-zero cleanly.
            res_bad_grp = subprocess.run(
                [
                    "bash", str(installer),
                    "--manifest", str(out / "world-packs.json"),
                    "--group", "nonexistent-group",
                    "--list",
                ],
                capture_output=True, text=True, check=False,
            )
            self.assertEqual(res_bad_grp.returncode, 2)

            # Path-traversal guard: reject a crafted PCK containing '../escape.txt'.
            evil_src = tdp / "evil_src.bin"
            evil_src.write_bytes(b"pwned")
            evil_pck = tdp / "evil.pck"
            evil_size, evil_sha = bpp.write_pck_v4(
                evil_pck, [bpp.SourceEntry("../escape.txt", evil_src, 5)]
            )
            evil_manifest = tdp / "evil-manifest.json"
            evil_manifest.write_text(
                json.dumps(
                    {
                        "version": 1,
                        "release": {"repo": "owner/repo", "tag": "world-pck-test"},
                        "profiles": {"full": {"roles": ["sim", "visual"]}},
                        "packs": [
                            {
                                "id": "evil",
                                "group": "evil",
                                "role": "sim",
                                "pckFile": "evil.pck",
                                "pckBytes": evil_size,
                                "pckSha256": evil_sha,
                                "asset": "evil.pck",
                                "compression": "none",
                                "downloadBytes": evil_size,
                                "downloadSha256": evil_sha,
                                "tag": "world-pck-test",
                                "url": "https://example.invalid/evil.pck",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            sandbox_target = tdp / "sandbox" / "game"
            res_evil = subprocess.run(
                [
                    "bash", str(installer),
                    "--manifest", str(evil_manifest),
                    "--source-dir", str(tdp),
                    "--group", "evil",
                    "--unpack-to", str(sandbox_target),
                ],
                capture_output=True, text=True, check=False,
            )
            self.assertNotEqual(res_evil.returncode, 0)
            self.assertFalse((tdp / "sandbox" / "escape.txt").exists())

    def test_pacific_packs_additive_only_groups_and_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tdp = Path(td)
            game = tdp / "game"

            def put(rel: str, data: bytes) -> None:
                p = game / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(data)

            pac_heights_files = {
                "assets/terrain/pacific-geodetic-1942/catalog.json": b'{"version":2,"theatre":"pacific-1942"}',
                "assets/terrain/pacific-geodetic-1942/LICENSE-DATA.txt": b"copernicus glo-90",
                "assets/terrain/pacific-geodetic-1942/h1200/103_1.bin": b"H1200SG" * 16,
                "assets/terrain/pacific-geodetic-1942/h300/103_1.bin": b"H300SG" * 8,
            }
            pac_visual_files = {
                "assets/terrain/pacific-geodetic-1942/rgb225/103_1.bin": b"RGB225SG" * 16,
                "assets/terrain/pacific-geodetic-1942/rgb900/103_1.bin": b"RGB900SG" * 16,
                "assets/terrain/pacific-geodetic-detail-1942/catalog.json": b'{"detail":true}',
                "assets/terrain/pacific-geodetic-detail-1942/LICENSE-DATA.txt": b"sentinel-2",
                "assets/terrain/pacific-geodetic-detail-1942/rgb3600/207_2.jpg.bin": b"\xff\xd8SGDETAIL",
            }
            for rel, data in {**pac_heights_files, **pac_visual_files}.items():
                put(rel, data)

            specs = bpp.plan_packs(game, only_groups={"pacific-heights", "pacific-visual"})
            self.assertEqual([s.pack_id for s in specs], ["world-pacific-heights", "world-pacific-visual"])
            self.assertEqual([s.role for s in specs], ["sim", "visual"])
            self.assertEqual([s.compress for s in specs], ["none", "none"])
            self.assertEqual({e.rel_path for e in specs[0].entries}, set(pac_heights_files))
            self.assertEqual({e.rel_path for e in specs[1].entries}, set(pac_visual_files))

    def test_pacific_structures_group_is_additive_and_excluded_from_europe(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            game = Path(td) / "game"

            def put(rel: str, data: bytes) -> None:
                p = game / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(data)

            eu_files = {
                "assets/terrain/paris-1944/structures/manifest.json": b'{"version":2}',
                "assets/terrain/paris-1944/structures/cells/c_0_0.bin": b"eu",
            }
            pac_files = {
                "assets/terrain/singapore-1942/structures/manifest.json": b'{"version":2}',
                "assets/terrain/singapore-1942/structures/cells/c_0_0.bin": b"sg",
                "assets/terrain/solomons-1942/structures/manifest.json": b'{"version":2}',
                "assets/terrain/solomons-1942/structures/blocks/b_0_0.bin": b"sb",
            }
            for rel, data in {**eu_files, **pac_files}.items():
                put(rel, data)

            eu_specs = bpp.plan_packs(game, only_groups={"structures"})
            pac_specs = bpp.plan_packs(game, only_groups={"pacific-structures"})
            self.assertEqual([s.pack_id for s in eu_specs], ["world-structures"])
            self.assertEqual({e.rel_path for e in eu_specs[0].entries}, set(eu_files))
            self.assertEqual([s.pack_id for s in pac_specs], ["world-pacific-structures"])
            self.assertEqual([s.role for s in pac_specs], ["sim"])
            self.assertEqual([s.compress for s in pac_specs], ["none"])
            self.assertEqual({e.rel_path for e in pac_specs[0].entries}, set(pac_files))


if __name__ == "__main__":
    unittest.main()
