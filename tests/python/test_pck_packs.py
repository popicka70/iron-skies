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


if __name__ == "__main__":
    unittest.main()
