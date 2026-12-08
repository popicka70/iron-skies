"""Unit tests for tools/session_db.py (M4 CAS, delta journal, SQLite world DB, backup/restore)."""

import json
import sqlite3
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

import session_db  # noqa: E402


class SessionDbTests(unittest.TestCase):
    def _build_sample_session(self, root: Path) -> Path:
        session_dir = root / "session"
        session_dir.mkdir(parents=True, exist_ok=True)
        sess = session_db.ReconstructedSession(
            manifest={
                "formatVersion": 1,
                "sessionId": "normandy-test",
                "theatreId": "normandy-1944",
                "hasTimeOfDay": True,
                "utcHours": 18.5,
                "dayOfYear": 172,
                "weatherPresetId": "stormy",
                "weatherSeed": 123456789,
                "weatherBlobSha256": "",
            },
            landmark_revision=2,
        )
        cell = session_db.CellRecord(7, 131, 3, b"\x01" + b"\x00" * 31)
        cell.buildings[8000] = session_db.BuildingRecord(8000, 250, 1000, 2, 5, 3, 120)
        sess.cells[(7, 131)] = cell
        lm_key = 0xF000000012345678
        sess.landmarks[lm_key] = session_db.LandmarkRecord(lm_key, 400, 2000, 3, 140)
        sess.placed_items[42] = session_db.PlacedItemRecord(
            42, "beacon", "DZ Able", 100.5, -200.25, 30.0, 90.0, 1, 100, 1
        )
        sess.airfields["carpiquet"] = session_db.AirfieldRecord(
            "carpiquet", 9500.0, 4200.0, 88, 1, 4
        )
        sess.sorties[10] = session_db.SortieStateRecord(
            10, 1, "Red-1", "spitfire-mk9", "carpiquet", 10, 2400, 1
        )

        dest_sha = session_db.cas_put(session_dir, session_db._encode_isds(sess), "destruction_snapshot")
        items_sha = session_db.cas_put(session_dir, session_db._encode_isis(sess), "items_sorties_snapshot")
        session_db.write_empty_wal(session_dir / "journal" / "deltas.wal")

        # Append one WAL frame (PlacedItemUpsert) after the snapshot.
        extra_item = session_db.PlacedItemRecord(
            43, "flare", "LZ Baker", 300.0, 400.0, 10.0, 0.0, 2, 200, 2
        )
        payload = session_db._encode_placed_item(extra_item)
        frame_body = struct.pack("<QIBi", 1, 200, 5, len(payload)) + payload
        crc = zlib.crc32(frame_body) & 0xFFFFFFFF
        wal_path = session_dir / "journal" / "deltas.wal"
        with open(wal_path, "ab") as f:
            f.write(struct.pack("<I", session_db.FRAME_MAGIC))
            f.write(frame_body)
            f.write(struct.pack("<I", crc))

        manifest = dict(sess.manifest)
        manifest["destructionSnapshotSha256"] = dest_sha
        manifest["itemsSnapshotSha256"] = items_sha
        manifest["journalAppliedSeq"] = 0
        manifest["journalLatestSeq"] = 1
        manifest["updatedUtcIso"] = "2026-12-08T00:00:00+00:00"
        session_db.atomic_write_text(session_dir / "manifest.json", json.dumps(manifest, indent=2))
        return session_dir

    def test_export_and_import_sqlite_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            session_dir = self._build_sample_session(root)

            report = session_db.verify_session(session_dir)
            self.assertTrue(report["valid"], report)
            self.assertEqual(report["verifiedCasChunks"], 2)
            self.assertEqual(report["journalRecords"], 1)

            sqlite_path = session_db.export_sqlite(session_dir)
            self.assertTrue(sqlite_path.is_file())

            conn = sqlite3.connect(sqlite_path)
            try:
                cur = conn.cursor()
                self.assertEqual(cur.execute("SELECT COUNT(*) FROM destroyed_buildings").fetchone()[0], 1)
                self.assertEqual(cur.execute("SELECT COUNT(*) FROM destroyed_landmarks").fetchone()[0], 1)
                self.assertEqual(cur.execute("SELECT COUNT(*) FROM placed_items").fetchone()[0], 2)
                self.assertEqual(cur.execute("SELECT COUNT(*) FROM airfield_state").fetchone()[0], 1)
                self.assertEqual(cur.execute("SELECT COUNT(*) FROM sorties").fetchone()[0], 1)
                self.assertEqual(cur.execute("SELECT COUNT(*) FROM delta_journal").fetchone()[0], 1)
            finally:
                conn.close()

            reimported = root / "reimported"
            session_db.import_sqlite(sqlite_path, reimported)
            loaded = session_db.load_session(reimported)
            self.assertEqual(loaded.manifest["weatherPresetId"], "stormy")
            self.assertAlmostEqual(loaded.manifest["utcHours"], 18.5)
            self.assertEqual(len(loaded.placed_items), 2)
            self.assertIn(0xF000000012345678, loaded.landmarks)
            self.assertIn("carpiquet", loaded.airfields)
            self.assertIn(10, loaded.sorties)

    def test_backup_restore_and_tamper_detection(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            session_dir = self._build_sample_session(root)
            backup_dir = root / "backup"
            session_db.backup_session(session_dir, backup_dir)

            # Wipe live dir and restore.
            for p in sorted(session_dir.rglob("*"), reverse=True):
                if p.is_file():
                    p.unlink()
                elif p.is_dir():
                    p.rmdir()
            session_dir.rmdir()

            report = session_db.restore_session(backup_dir, session_dir)
            self.assertTrue(report["valid"])
            loaded = session_db.load_session(session_dir)
            self.assertEqual(len(loaded.placed_items), 2)

            # Tampering with backup manifest target rejects restore.
            (backup_dir / "manifest.json").write_text("{corrupt", encoding="utf-8")
            with self.assertRaises(ValueError):
                session_db.restore_session(backup_dir, root / "bad-restore")
