"""Spec 0022 D1.1: canonical building ID invariants and destruction.json sync.

Verifies the canonical whole-building ID rules from
``docs/research/destructible-buildings/README.md`` §3.1 against a tiny encoded
cell fixture (matching ``StructureIdentity.CanonicalId`` in C#) and asserts
that ``game/assets/structures/destruction.json`` stays in sync with
``structures_common.ARCHETYPES`` and ``landmarks.LANDMARK_KINDS``.
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))

import landmarks as lm  # noqa: E402
import structures_common as sc  # noqa: E402

PROCEDURAL_BIT = 1 << 63
DESTRUCTION_JSON = ROOT / "game" / "assets" / "structures" / "destruction.json"


def canonical_id(raw_id: int, flags: int) -> int:
    """Python mirror of C# StructureIdentity.CanonicalId(rawId, flags)."""
    if flags & sc.FLAG_PROCEDURAL:
        return raw_id
    if (raw_id & 7) == 7:
        return raw_id
    return raw_id & ~7


class StructureIdentityFixtureTests(unittest.TestCase):
    def test_encoded_cell_roundtrip_preserves_canonical_id_invariants(self) -> None:
        # Tiny synthetic 2 km cell exercising every ID family:
        #  - single-box OSM house (fp 100, part 0)
        #  - 3-part L/U-shaped OSM apartment (fp 101, parts 0, 1, 2)
        #  - OSM church nave (fp 200, parts 0, 1) + generated church tower (fp 200 | 7)
        #  - extruded OSM industrial hall (fp 300 << 3)
        #  - two P9 procedural fill records, including one with low bits == 7 and top nibble 0xF
        fp_house = 100
        fp_apt = 101
        fp_church = 200
        fp_factory = 300

        proc_a = PROCEDURAL_BIT | 0x0123_4567_89AB_CDE4
        proc_b = 0xF987_6543_210F_EDCF  # bit 63=1, top nibble 0xF, low 3 bits == 7

        records = [
            sc.Record((fp_house << 3) | 0, 100.0, 100.0, 10.0, 0.0, 10.0, 8.0, 6.0,
                      sc.ROOF_ID["gable"], 35, sc.ARCHETYPE_ID["house"], 0, sc.FLAG_DESTRUCTIBLE),
            sc.Record((fp_apt << 3) | 0, 200.0, 200.0, 10.0, 0.1, 20.0, 10.0, 12.0,
                      sc.ROOF_ID["hip"], 30, sc.ARCHETYPE_ID["apartment"], 1,
                      sc.FLAG_DESTRUCTIBLE | sc.FLAG_MULTIPART),
            sc.Record((fp_apt << 3) | 1, 212.0, 206.0, 10.0, 1.6, 14.0, 9.0, 12.0,
                      sc.ROOF_ID["hip"], 30, sc.ARCHETYPE_ID["apartment"], 1,
                      sc.FLAG_DESTRUCTIBLE | sc.FLAG_MULTIPART),
            sc.Record((fp_apt << 3) | 2, 195.0, 210.0, 10.0, 1.6, 12.0, 8.0, 12.0,
                      sc.ROOF_ID["hip"], 30, sc.ARCHETYPE_ID["apartment"], 1,
                      sc.FLAG_DESTRUCTIBLE | sc.FLAG_MULTIPART),
            sc.Record((fp_church << 3) | 0, 400.0, 400.0, 10.0, 0.0, 32.0, 14.0, 14.0,
                      sc.ROOF_ID["gable"], 45, sc.ARCHETYPE_ID["church"], 0,
                      sc.FLAG_DESTRUCTIBLE | sc.FLAG_LANDMARK | sc.FLAG_MULTIPART),
            sc.Record((fp_church << 3) | 1, 405.0, 400.0, 10.0, 1.57, 22.0, 9.0, 13.0,
                      sc.ROOF_ID["gable"], 45, sc.ARCHETYPE_ID["church"], 0,
                      sc.FLAG_DESTRUCTIBLE | sc.FLAG_LANDMARK | sc.FLAG_MULTIPART),
            sc.Record((fp_church << 3) | 7, 384.0, 400.0, 10.0, 0.0, 7.0, 7.0, 26.0,
                      sc.ROOF_ID["spire"], 75, sc.ARCHETYPE_ID["church_tower"], 0,
                      sc.FLAG_DESTRUCTIBLE | sc.FLAG_LANDMARK | sc.FLAG_MULTIPART),
            sc.Record(proc_a, 800.0, 800.0, 10.0, 0.5, 9.0, 7.0, 5.0,
                      sc.ROOF_ID["gable"], 35, sc.ARCHETYPE_ID["house"], 2,
                      sc.FLAG_PROCEDURAL | sc.FLAG_DESTRUCTIBLE),
            sc.Record(proc_b, 850.0, 800.0, 10.0, 0.5, 11.0, 8.0, 5.0,
                      sc.ROOF_ID["gable"], 35, sc.ARCHETYPE_ID["house"], 3,
                      sc.FLAG_PROCEDURAL | sc.FLAG_DESTRUCTIBLE),
        ]
        meshes = [
            sc.Mesh(fp_factory << 3, sc.ARCHETYPE_ID["industrial"], 0,
                    sc.FLAG_DESTRUCTIBLE | sc.FLAG_EXTRUDED, sc.ROOF_ID["flat"],
                    10.0, 10.0, [[(600.0, 600.0), (640.0, 600.0), (640.0, 630.0), (600.0, 630.0)]],
                    [(0, 1, 2), (0, 2, 3)]),
        ]

        blob = sc.encode_cell(7, 131, records, meshes)
        x, y, dec_recs, dec_meshes = sc.decode_cell(blob)
        self.assertEqual((x, y), (7, 131))

        # Group by canonical ID; expect 7 distinct destructible entities:
        # house, apartment (3 parts -> 1), church nave (2 parts -> 1), church tower,
        # extruded factory, proc_a, proc_b.
        by_cid: dict[int, list[int]] = {}
        for r in dec_recs:
            cid = canonical_id(r.id, r.flags)
            by_cid.setdefault(cid, []).append(r.id)
        for m in dec_meshes:
            cid = canonical_id(m.id, m.flags)
            by_cid.setdefault(cid, []).append(m.id)

        self.assertEqual(len(by_cid), 7)
        self.assertEqual(len(by_cid[fp_house << 3]), 1)
        self.assertEqual(len(by_cid[fp_apt << 3]), 3)
        self.assertEqual(len(by_cid[fp_church << 3]), 2)
        self.assertEqual(len(by_cid[(fp_church << 3) | 7]), 1)
        self.assertEqual(len(by_cid[fp_factory << 3]), 1)
        self.assertEqual(by_cid[proc_a], [proc_a])
        self.assertEqual(by_cid[proc_b], [proc_b])

        # Landmarks live in their own 0xF000_0000_xxxx_xxxx namespace.
        lm_key = lm.landmark_key("normandy-1944", "caen-castle")
        self.assertEqual(lm_key & 0xFFFFFFFF00000000, lm.LANDMARK_KEY_BASE)
        self.assertNotEqual(lm_key, proc_b)

    def test_destruction_json_covers_all_archetypes_and_landmark_kinds_blast_only(self) -> None:
        data = json.loads(DESTRUCTION_JSON.read_text(encoding="utf-8"))
        self.assertEqual(data["version"], 1)
        entries = data["archetypes"]
        ids = [entry["id"] for entry in entries]
        self.assertEqual(len(ids), len(set(ids)), "duplicate archetype id in destruction.json")

        id_set = set(ids)
        for archetype in sc.ARCHETYPES:
            self.assertIn(archetype, id_set, f"missing cell archetype {archetype!r}")
        for kind in lm.LANDMARK_KINDS:
            self.assertIn(kind, id_set, f"missing landmark kind {kind!r}")

        allowed_fields = {"id", "maxHp", "fireChance", "rubbleHeightM", "notes"}
        for entry in entries:
            extra = set(entry.keys()) - allowed_fields
            self.assertFalse(extra, f"{entry['id']}: unexpected fields {extra} (guns never damage buildings)")
            self.assertTrue(1 <= entry["maxHp"] <= 65535)
            self.assertTrue(0.0 <= entry["fireChance"] <= 1.0)
            self.assertTrue(0.0 < entry["rubbleHeightM"] <= 10.0)


if __name__ == "__main__":
    unittest.main()
