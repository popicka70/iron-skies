#!/usr/bin/env python3
"""Iron Skies M4 world session persistence CLI & SQLite world DB tool.

Supports inspecting, verifying, exporting/importing a normalized SQLite world DB
(``world.sqlite``), and performing SHA-256-verified atomic backup/restore of
``--session-db`` directories produced by ``SessionWorldStore``.

Requires only Python standard library (``sqlite3``, ``hashlib``, ``zlib``).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import struct
import sys
import tempfile
import uuid
import zlib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

WAL_MAGIC = b"ISDJ"
WAL_HEADER_SIZE = 16
WAL_FORMAT_VERSION = 1

FRAME_MAGIC = 0x314A4449  # "IDJ1" LE
FRAME_HEADER_SIZE = 21
FRAME_TRAILER_SIZE = 4
FRAME_OVERHEAD = FRAME_HEADER_SIZE + FRAME_TRAILER_SIZE
MAX_PAYLOAD_BYTES = 1024 * 1024

ISDS_MAGIC = b"ISDS"
ISIS_MAGIC = b"ISIS"
SNAPSHOT_VERSION = 1

DELTA_KIND_NAMES = {
    1: "BuildingDamage",
    2: "RazedSector",
    3: "LandmarkDamage",
    4: "WeatherAndTime",
    5: "PlacedItemUpsert",
    6: "PlacedItemRemove",
    7: "AirfieldStateUpsert",
    8: "SortieUpsert",
    9: "CheckpointMarker",
}


@dataclass
class WalFrame:
    seq: int
    tick: int
    kind: int
    payload: bytes


@dataclass
class WalReplay:
    frames: list[WalFrame]
    valid_bytes: int
    truncated_tail_bytes: int


@dataclass
class BuildingRecord:
    canonical_id: int
    hp: int
    max_hp: int
    flags: int
    sub_sector: int
    last_changed_rev: int
    fire_start_tick: int


@dataclass
class CellRecord:
    cell_x: int
    cell_y: int
    revision: int
    razed_mask: bytes
    buildings: dict[int, BuildingRecord] = field(default_factory=dict)


@dataclass
class LandmarkRecord:
    key: int
    hp: int
    max_hp: int
    flags: int
    fire_start_tick: int


@dataclass
class PlacedItemRecord:
    item_id: int
    kind: str
    label: str
    east_m: float
    north_m: float
    altitude_m: float
    yaw_deg: float
    owner_id: int
    created_tick: int
    flags: int


@dataclass
class AirfieldRecord:
    airfield_id: str
    fuel_stock_kg: float
    munitions_stock_kg: float
    readiness_percent: int
    active_sorties: int
    completed_sorties: int


@dataclass
class SortieStateRecord:
    sortie_id: int
    player_id: int
    callsign: str
    aircraft_id: str
    airfield_id: str
    start_tick: int
    end_tick: int
    status: int


@dataclass
class ReconstructedSession:
    manifest: dict[str, Any]
    cells: dict[tuple[int, int], CellRecord] = field(default_factory=dict)
    landmark_revision: int = 0
    landmarks: dict[int, LandmarkRecord] = field(default_factory=dict)
    placed_items: dict[int, PlacedItemRecord] = field(default_factory=dict)
    airfields: dict[str, AirfieldRecord] = field(default_factory=dict)
    sorties: dict[int, SortieStateRecord] = field(default_factory=dict)
    wal_frames: list[WalFrame] = field(default_factory=list)
    wal_truncated_tail_bytes: int = 0


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def is_valid_sha256(value: str | None) -> bool:
    if not value or len(value) != 64:
        return False
    return all(c in "0123456789abcdefABCDEF" for c in value)


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.tmp.{uuid.uuid4().hex}")
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def atomic_write_text(path: Path, text: str) -> None:
    atomic_write_bytes(path, text.encode("utf-8"))


def cas_chunk_path(session_dir: Path, sha: str) -> Path:
    lower = sha.lower()
    return session_dir / "cas" / "chunks" / lower[:2] / f"{lower}.chunk"


def cas_get(session_dir: Path, sha: str) -> bytes:
    if not is_valid_sha256(sha):
        raise ValueError(f"Invalid SHA-256 hash: {sha!r}")
    lower = sha.lower()
    path = cas_chunk_path(session_dir, lower)
    if not path.is_file():
        raise FileNotFoundError(f"Missing CAS chunk: {lower}")
    data = path.read_bytes()
    actual = sha256_hex(data)
    if actual != lower:
        raise ValueError(f"CAS chunk integrity mismatch for {lower}: actual {actual}")
    return data


def cas_put(session_dir: Path, data: bytes, kind: str) -> str:
    sha = sha256_hex(data)
    path = cas_chunk_path(session_dir, sha)
    if not path.is_file() or sha256_hex(path.read_bytes()) != sha:
        atomic_write_bytes(path, data)
    index_path = session_dir / "cas" / "index.json"
    entries: dict[str, dict[str, Any]] = {}
    if index_path.is_file():
        for entry in json.loads(index_path.read_text(encoding="utf-8")):
            entries[entry["sha256"].lower()] = entry
    if sha not in entries:
        entries[sha] = {"sha256": sha, "kind": kind, "byteLength": len(data)}
        ordered = [entries[k] for k in sorted(entries)]
        atomic_write_text(index_path, json.dumps(ordered, indent=2) + "\n")
    return sha


def read_wal(wal_path: Path) -> WalReplay:
    if not wal_path.is_file():
        return WalReplay([], 0, 0)
    raw = wal_path.read_bytes()
    if len(raw) < WAL_HEADER_SIZE or raw[:4] != WAL_MAGIC:
        raise ValueError(f"Corrupt WAL header in {wal_path}")
    version = struct.unpack_from("<H", raw, 4)[0]
    if version != WAL_FORMAT_VERSION:
        raise ValueError(f"Unsupported WAL version {version} in {wal_path}")

    offset = WAL_HEADER_SIZE
    frames: list[WalFrame] = []
    while offset + FRAME_OVERHEAD <= len(raw):
        magic, seq, tick, kind, payload_len = struct.unpack_from("<IQIBi", raw, offset)
        if magic != FRAME_MAGIC or payload_len < 0 or payload_len > MAX_PAYLOAD_BYTES:
            break
        total_len = FRAME_OVERHEAD + payload_len
        if offset + total_len > len(raw):
            break
        crc_offset = offset + FRAME_HEADER_SIZE + payload_len
        expected_crc = struct.unpack_from("<I", raw, crc_offset)[0]
        actual_crc = zlib.crc32(raw[offset + 4 : crc_offset]) & 0xFFFFFFFF
        if expected_crc != actual_crc:
            break
        payload = raw[offset + FRAME_HEADER_SIZE : crc_offset]
        frames.append(WalFrame(seq=seq, tick=tick, kind=kind, payload=payload))
        offset += total_len

    return WalReplay(
        frames=frames,
        valid_bytes=offset,
        truncated_tail_bytes=len(raw) - offset,
    )


def write_empty_wal(wal_path: Path) -> None:
    header = bytearray(WAL_HEADER_SIZE)
    header[:4] = WAL_MAGIC
    struct.pack_into("<HHQ", header, 4, WAL_FORMAT_VERSION, 0, 0)
    atomic_write_bytes(wal_path, bytes(header))


def _read_u16_str(buf: bytes, offset: int) -> tuple[str, int]:
    (length,) = struct.unpack_from("<H", buf, offset)
    offset += 2
    end = offset + length
    if end > len(buf):
        raise ValueError("Truncated length-prefixed UTF-8 string")
    return buf[offset:end].decode("utf-8"), end


def _write_u16_str(out: bytearray, value: str) -> None:
    raw = value.encode("utf-8")
    out.extend(struct.pack("<H", len(raw)))
    out.extend(raw)


def _decode_placed_item(payload: bytes) -> PlacedItemRecord:
    (item_id,) = struct.unpack_from("<Q", payload, 0)
    off = 8
    kind, off = _read_u16_str(payload, off)
    label, off = _read_u16_str(payload, off)
    east, north, alt, yaw, owner_id, created_tick, flags = struct.unpack_from("<ddddBII", payload, off)
    return PlacedItemRecord(item_id, kind, label, east, north, alt, yaw, owner_id, created_tick, flags)


def _encode_placed_item(item: PlacedItemRecord) -> bytes:
    out = bytearray()
    out.extend(struct.pack("<Q", item.item_id))
    _write_u16_str(out, item.kind)
    _write_u16_str(out, item.label)
    out.extend(struct.pack("<ddddBII", item.east_m, item.north_m, item.altitude_m, item.yaw_deg, item.owner_id, item.created_tick, item.flags))
    return bytes(out)


def _decode_airfield(payload: bytes) -> AirfieldRecord:
    airfield_id, off = _read_u16_str(payload, 0)
    fuel, munitions, readiness, active, completed = struct.unpack_from("<ddiII", payload, off)
    return AirfieldRecord(airfield_id, fuel, munitions, readiness, active, completed)


def _encode_airfield(af: AirfieldRecord) -> bytes:
    out = bytearray()
    _write_u16_str(out, af.airfield_id)
    out.extend(struct.pack("<ddiII", af.fuel_stock_kg, af.munitions_stock_kg, af.readiness_percent, af.active_sorties, af.completed_sorties))
    return bytes(out)


def _decode_sortie(payload: bytes) -> SortieStateRecord:
    sortie_id, player_id = struct.unpack_from("<QB", payload, 0)
    off = 9
    callsign, off = _read_u16_str(payload, off)
    aircraft_id, off = _read_u16_str(payload, off)
    airfield_id, off = _read_u16_str(payload, off)
    start_tick, end_tick, status = struct.unpack_from("<IIB", payload, off)
    return SortieStateRecord(sortie_id, player_id, callsign, aircraft_id, airfield_id, start_tick, end_tick, status)


def _encode_sortie(s: SortieStateRecord) -> bytes:
    out = bytearray()
    out.extend(struct.pack("<QB", s.sortie_id, s.player_id))
    _write_u16_str(out, s.callsign)
    _write_u16_str(out, s.aircraft_id)
    _write_u16_str(out, s.airfield_id)
    out.extend(struct.pack("<IIB", s.start_tick, s.end_tick, s.status))
    return bytes(out)


def _apply_isds(blob: bytes, session: ReconstructedSession) -> None:
    if len(blob) < 16 or blob[:4] != ISDS_MAGIC:
        raise ValueError("Invalid ISDS snapshot magic")
    version, _, cell_count = struct.unpack_from("<HHi", blob, 4)
    if version != SNAPSHOT_VERSION:
        raise ValueError(f"Unsupported ISDS version {version}")
    off = 12
    session.cells.clear()
    for _ in range(cell_count):
        cx, cy, rev = struct.unpack_from("<iiI", blob, off)
        off += 12
        mask = blob[off : off + 32]
        off += 32
        (b_count,) = struct.unpack_from("<i", blob, off)
        off += 4
        cell = CellRecord(cx, cy, rev, mask)
        for _ in range(b_count):
            cid, hp, max_hp, flags, sub_sec, last_rev, fire_tick = struct.unpack_from("<QHHBBII", blob, off)
            off += 22
            cell.buildings[cid] = BuildingRecord(cid, hp, max_hp, flags, sub_sec, last_rev, fire_tick)
        session.cells[(cx, cy)] = cell
    lm_rev, lm_count = struct.unpack_from("<Ii", blob, off)
    off += 8
    session.landmark_revision = lm_rev
    session.landmarks.clear()
    for _ in range(lm_count):
        key, hp, max_hp, flags, fire_tick = struct.unpack_from("<QHHBI", blob, off)
        off += 17
        session.landmarks[key] = LandmarkRecord(key, hp, max_hp, flags, fire_tick)


def _encode_isds(session: ReconstructedSession) -> bytes:
    out = bytearray()
    sorted_cells = [session.cells[k] for k in sorted(session.cells)]
    out.extend(ISDS_MAGIC)
    out.extend(struct.pack("<HHi", SNAPSHOT_VERSION, 0, len(sorted_cells)))
    for cell in sorted_cells:
        out.extend(struct.pack("<iiI", cell.cell_x, cell.cell_y, cell.revision))
        out.extend(cell.razed_mask)
        blds = [cell.buildings[k] for k in sorted(cell.buildings)]
        out.extend(struct.pack("<i", len(blds)))
        for b in blds:
            out.extend(struct.pack("<QHHBBII", b.canonical_id, b.hp, b.max_hp, b.flags, b.sub_sector, b.last_changed_rev, b.fire_start_tick))
    lms = [session.landmarks[k] for k in sorted(session.landmarks)]
    out.extend(struct.pack("<Ii", session.landmark_revision, len(lms)))
    for lm in lms:
        out.extend(struct.pack("<QHHBI", lm.key, lm.hp, lm.max_hp, lm.flags, lm.fire_start_tick))
    return bytes(out)


def _apply_isis(blob: bytes, session: ReconstructedSession) -> None:
    if len(blob) < 12 or blob[:4] != ISIS_MAGIC:
        raise ValueError("Invalid ISIS snapshot magic")
    version = struct.unpack_from("<H", blob, 4)[0]
    if version != SNAPSHOT_VERSION:
        raise ValueError(f"Unsupported ISIS version {version}")
    off = 8
    session.placed_items.clear()
    session.airfields.clear()
    session.sorties.clear()

    (item_count,) = struct.unpack_from("<i", blob, off)
    off += 4
    for _ in range(item_count):
        (plen,) = struct.unpack_from("<i", blob, off)
        off += 4
        item = _decode_placed_item(blob[off : off + plen])
        off += plen
        session.placed_items[item.item_id] = item

    (af_count,) = struct.unpack_from("<i", blob, off)
    off += 4
    for _ in range(af_count):
        (plen,) = struct.unpack_from("<i", blob, off)
        off += 4
        af = _decode_airfield(blob[off : off + plen])
        off += plen
        session.airfields[af.airfield_id] = af

    (sortie_count,) = struct.unpack_from("<i", blob, off)
    off += 4
    for _ in range(sortie_count):
        (plen,) = struct.unpack_from("<i", blob, off)
        off += 4
        sortie = _decode_sortie(blob[off : off + plen])
        off += plen
        session.sorties[sortie.sortie_id] = sortie


def _encode_isis(session: ReconstructedSession) -> bytes:
    out = bytearray()
    out.extend(ISIS_MAGIC)
    out.extend(struct.pack("<HH", SNAPSHOT_VERSION, 0))

    items = [session.placed_items[k] for k in sorted(session.placed_items)]
    out.extend(struct.pack("<i", len(items)))
    for item in items:
        p = _encode_placed_item(item)
        out.extend(struct.pack("<i", len(p)))
        out.extend(p)

    afs = [session.airfields[k] for k in sorted(session.airfields)]
    out.extend(struct.pack("<i", len(afs)))
    for af in afs:
        p = _encode_airfield(af)
        out.extend(struct.pack("<i", len(p)))
        out.extend(p)

    sorties = [session.sorties[k] for k in sorted(session.sorties)]
    out.extend(struct.pack("<i", len(sorties)))
    for s in sorties:
        p = _encode_sortie(s)
        out.extend(struct.pack("<i", len(p)))
        out.extend(p)

    return bytes(out)


def _apply_wal_frame(frame: WalFrame, session: ReconstructedSession) -> None:
    p = frame.payload
    if frame.kind == 1 and len(p) == 30:  # BuildingDamage
        cx, cy, cid, hp, max_hp, flags, sub_sec, rev, fire_tick = struct.unpack_from("<iiQHHBBII", p, 0)
        cell = session.cells.setdefault((cx, cy), CellRecord(cx, cy, rev, b"\x00" * 32))
        if rev > cell.revision:
            cell.revision = rev
        cell.buildings[cid] = BuildingRecord(cid, hp, max_hp, flags, sub_sec, rev, fire_tick)
    elif frame.kind == 2 and len(p) == 44:  # RazedSector
        cx, cy, rev = struct.unpack_from("<iiI", p, 0)
        mask = p[12:44]
        cell = session.cells.setdefault((cx, cy), CellRecord(cx, cy, rev, b"\x00" * 32))
        if rev > cell.revision:
            cell.revision = rev
        merged = bytes(a | b for a, b in zip(cell.razed_mask, mask))
        cell.razed_mask = merged
    elif frame.kind == 3 and len(p) == 21:  # LandmarkDamage
        key, hp, max_hp, flags, lm_rev, fire_tick = struct.unpack_from("<QHHBII", p, 0)
        if lm_rev > session.landmark_revision:
            session.landmark_revision = lm_rev
        session.landmarks[key] = LandmarkRecord(key, hp, max_hp, flags, fire_tick)
    elif frame.kind == 4:  # WeatherAndTime
        has_time = p[0] != 0
        utc_hours, day_of_year, wx_seed = struct.unpack_from("<diQ", p, 1)
        off = 21
        preset_id, off = _read_u16_str(p, off)
        wx_sha, _ = _read_u16_str(p, off)
        session.manifest["hasTimeOfDay"] = has_time
        session.manifest["utcHours"] = utc_hours
        session.manifest["dayOfYear"] = day_of_year
        session.manifest["weatherSeed"] = wx_seed
        session.manifest["weatherPresetId"] = preset_id
        session.manifest["weatherBlobSha256"] = wx_sha
    elif frame.kind == 5:  # PlacedItemUpsert
        item = _decode_placed_item(p)
        session.placed_items[item.item_id] = item
    elif frame.kind == 6 and len(p) == 8:  # PlacedItemRemove
        (item_id,) = struct.unpack_from("<Q", p, 0)
        session.placed_items.pop(item_id, None)
    elif frame.kind == 7:  # AirfieldStateUpsert
        af = _decode_airfield(p)
        session.airfields[af.airfield_id] = af
    elif frame.kind == 8:  # SortieUpsert
        sortie = _decode_sortie(p)
        session.sorties[sortie.sortie_id] = sortie


def load_session(session_dir: Path) -> ReconstructedSession:
    manifest_path = session_dir / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"Missing manifest.json in {session_dir}")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    session = ReconstructedSession(manifest=manifest)

    dest_sha = manifest.get("destructionSnapshotSha256") or ""
    if dest_sha:
        _apply_isds(cas_get(session_dir, dest_sha), session)

    items_sha = manifest.get("itemsSnapshotSha256") or ""
    if items_sha:
        _apply_isis(cas_get(session_dir, items_sha), session)

    wx_sha = manifest.get("weatherBlobSha256") or ""
    if wx_sha:
        cas_get(session_dir, wx_sha)

    wal = read_wal(session_dir / "journal" / "deltas.wal")
    session.wal_frames = wal.frames
    session.wal_truncated_tail_bytes = wal.truncated_tail_bytes
    applied_seq = int(manifest.get("journalAppliedSeq") or 0)
    for frame in wal.frames:
        if frame.seq > applied_seq:
            _apply_wal_frame(frame, session)

    return session


def verify_session(session_dir: Path) -> dict[str, Any]:
    errors: list[str] = []
    manifest_path = session_dir / "manifest.json"
    if not manifest_path.is_file():
        errors.append("manifest.json is missing")
        return {"valid": False, "errors": errors}

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    verified_chunks = 0
    seen_chunks: set[str] = set()

    for key in ("destructionSnapshotSha256", "itemsSnapshotSha256", "weatherBlobSha256"):
        sha = manifest.get(key) or ""
        if sha:
            try:
                cas_get(session_dir, sha)
                seen_chunks.add(sha.lower())
                verified_chunks += 1
            except Exception as exc:
                errors.append(f"{key}: {exc}")

    index_path = session_dir / "cas" / "index.json"
    if index_path.is_file():
        for entry in json.loads(index_path.read_text(encoding="utf-8")):
            sha = entry["sha256"].lower()
            try:
                data = cas_get(session_dir, sha)
                if len(data) != int(entry["byteLength"]):
                    errors.append(f"CAS chunk {sha} length {len(data)} != indexed {entry['byteLength']}")
                elif sha not in seen_chunks:
                    seen_chunks.add(sha)
                    verified_chunks += 1
            except Exception as exc:
                errors.append(str(exc))

    chunks_root = session_dir / "cas" / "chunks"
    if chunks_root.is_dir():
        for p in sorted(chunks_root.rglob("*.chunk")):
            sha = p.stem.lower()
            if sha not in seen_chunks:
                try:
                    cas_get(session_dir, sha)
                    seen_chunks.add(sha)
                    verified_chunks += 1
                except Exception as exc:
                    errors.append(str(exc))

    wal_records = 0
    wal_truncated = 0
    wal_path = session_dir / "journal" / "deltas.wal"
    if wal_path.is_file():
        try:
            wal = read_wal(wal_path)
            wal_records = len(wal.frames)
            wal_truncated = wal.truncated_tail_bytes
        except Exception as exc:
            errors.append(str(exc))

    return {
        "valid": len(errors) == 0,
        "sessionId": manifest.get("sessionId"),
        "theatreId": manifest.get("theatreId"),
        "verifiedCasChunks": verified_chunks,
        "journalRecords": wal_records,
        "journalTruncatedTailBytes": wal_truncated,
        "errors": errors,
    }


def export_sqlite(session_dir: Path, out_path: Path | None = None) -> Path:
    session = load_session(session_dir)
    target = out_path if out_path is not None else (session_dir / "world.sqlite")
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(f"{target.name}.tmp.{uuid.uuid4().hex}")
    try:
        conn = sqlite3.connect(tmp)
        try:
            cur = conn.cursor()
            cur.executescript(
                """
                CREATE TABLE session_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE cas_chunks (
                    sha256 TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    byte_length INTEGER NOT NULL
                );
                CREATE TABLE delta_journal (
                    seq INTEGER PRIMARY KEY,
                    tick INTEGER NOT NULL,
                    kind INTEGER NOT NULL,
                    kind_name TEXT NOT NULL,
                    payload_len INTEGER NOT NULL,
                    payload BLOB NOT NULL
                );
                CREATE TABLE destroyed_cells (
                    cell_x INTEGER NOT NULL,
                    cell_y INTEGER NOT NULL,
                    revision INTEGER NOT NULL,
                    razed_mask BLOB NOT NULL,
                    PRIMARY KEY (cell_x, cell_y)
                );
                CREATE TABLE destroyed_buildings (
                    cell_x INTEGER NOT NULL,
                    cell_y INTEGER NOT NULL,
                    canonical_id TEXT NOT NULL,
                    hp INTEGER NOT NULL,
                    max_hp INTEGER NOT NULL,
                    flags INTEGER NOT NULL,
                    sub_sector INTEGER NOT NULL,
                    last_changed_rev INTEGER NOT NULL,
                    fire_start_tick INTEGER NOT NULL,
                    PRIMARY KEY (cell_x, cell_y, canonical_id)
                );
                CREATE TABLE destroyed_landmarks (
                    landmark_key TEXT PRIMARY KEY,
                    hp INTEGER NOT NULL,
                    max_hp INTEGER NOT NULL,
                    flags INTEGER NOT NULL,
                    fire_start_tick INTEGER NOT NULL
                );
                CREATE TABLE placed_items (
                    item_id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    label TEXT NOT NULL,
                    east_m REAL NOT NULL,
                    north_m REAL NOT NULL,
                    altitude_m REAL NOT NULL,
                    yaw_deg REAL NOT NULL,
                    owner_id INTEGER NOT NULL,
                    created_tick INTEGER NOT NULL,
                    flags INTEGER NOT NULL
                );
                CREATE TABLE airfield_state (
                    airfield_id TEXT PRIMARY KEY,
                    fuel_stock_kg REAL NOT NULL,
                    munitions_stock_kg REAL NOT NULL,
                    readiness_percent INTEGER NOT NULL,
                    active_sorties INTEGER NOT NULL,
                    completed_sorties INTEGER NOT NULL
                );
                CREATE TABLE sorties (
                    sortie_id TEXT PRIMARY KEY,
                    player_id INTEGER NOT NULL,
                    callsign TEXT NOT NULL,
                    aircraft_id TEXT NOT NULL,
                    airfield_id TEXT NOT NULL,
                    start_tick INTEGER NOT NULL,
                    end_tick INTEGER NOT NULL,
                    status INTEGER NOT NULL
                );
                """
            )
            for k in sorted(session.manifest):
                cur.execute(
                    "INSERT INTO session_meta (key, value) VALUES (?, ?)",
                    (k, json.dumps(session.manifest[k])),
                )
            cur.execute(
                "INSERT INTO session_meta (key, value) VALUES (?, ?)",
                ("landmarkRevision", json.dumps(session.landmark_revision)),
            )

            index_path = session_dir / "cas" / "index.json"
            if index_path.is_file():
                for entry in json.loads(index_path.read_text(encoding="utf-8")):
                    cur.execute(
                        "INSERT INTO cas_chunks (sha256, kind, byte_length) VALUES (?, ?, ?)",
                        (entry["sha256"], entry["kind"], int(entry["byteLength"])),
                    )

            for frame in session.wal_frames:
                cur.execute(
                    "INSERT INTO delta_journal (seq, tick, kind, kind_name, payload_len, payload) VALUES (?, ?, ?, ?, ?, ?)",
                    (frame.seq, frame.tick, frame.kind, DELTA_KIND_NAMES.get(frame.kind, "Unknown"), len(frame.payload), frame.payload),
                )

            for (cx, cy) in sorted(session.cells):
                cell = session.cells[(cx, cy)]
                cur.execute(
                    "INSERT INTO destroyed_cells (cell_x, cell_y, revision, razed_mask) VALUES (?, ?, ?, ?)",
                    (cell.cell_x, cell.cell_y, cell.revision, cell.razed_mask),
                )
                for cid in sorted(cell.buildings):
                    b = cell.buildings[cid]
                    cur.execute(
                        "INSERT INTO destroyed_buildings (cell_x, cell_y, canonical_id, hp, max_hp, flags, sub_sector, last_changed_rev, fire_start_tick) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                        (cell.cell_x, cell.cell_y, str(b.canonical_id), b.hp, b.max_hp, b.flags, b.sub_sector, b.last_changed_rev, b.fire_start_tick),
                    )

            for key in sorted(session.landmarks):
                lm = session.landmarks[key]
                cur.execute(
                    "INSERT INTO destroyed_landmarks (landmark_key, hp, max_hp, flags, fire_start_tick) VALUES (?, ?, ?, ?, ?)",
                    (str(lm.key), lm.hp, lm.max_hp, lm.flags, lm.fire_start_tick),
                )

            for item_id in sorted(session.placed_items):
                item = session.placed_items[item_id]
                cur.execute(
                    "INSERT INTO placed_items (item_id, kind, label, east_m, north_m, altitude_m, yaw_deg, owner_id, created_tick, flags) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (str(item.item_id), item.kind, item.label, item.east_m, item.north_m, item.altitude_m, item.yaw_deg, item.owner_id, item.created_tick, item.flags),
                )

            for af_id in sorted(session.airfields):
                af = session.airfields[af_id]
                cur.execute(
                    "INSERT INTO airfield_state (airfield_id, fuel_stock_kg, munitions_stock_kg, readiness_percent, active_sorties, completed_sorties) VALUES (?, ?, ?, ?, ?, ?)",
                    (af.airfield_id, af.fuel_stock_kg, af.munitions_stock_kg, af.readiness_percent, af.active_sorties, af.completed_sorties),
                )

            for sortie_id in sorted(session.sorties):
                s = session.sorties[sortie_id]
                cur.execute(
                    "INSERT INTO sorties (sortie_id, player_id, callsign, aircraft_id, airfield_id, start_tick, end_tick, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (str(s.sortie_id), s.player_id, s.callsign, s.aircraft_id, s.airfield_id, s.start_tick, s.end_tick, s.status),
                )

            conn.commit()
        finally:
            conn.close()
        os.replace(tmp, target)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)
    return target


def import_sqlite(sqlite_path: Path, session_dir: Path) -> dict[str, Any]:
    if not sqlite_path.is_file():
        raise FileNotFoundError(f"Missing SQLite DB: {sqlite_path}")
    session_dir.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(sqlite_path)
    try:
        cur = conn.cursor()
        meta: dict[str, Any] = {}
        for k, v in cur.execute("SELECT key, value FROM session_meta"):
            meta[k] = json.loads(v)
        landmark_rev = int(meta.pop("landmarkRevision", 0))
        session = ReconstructedSession(manifest=meta, landmark_revision=landmark_rev)

        for cx, cy, rev, mask in cur.execute("SELECT cell_x, cell_y, revision, razed_mask FROM destroyed_cells"):
            session.cells[(cx, cy)] = CellRecord(cx, cy, rev, bytes(mask))

        for cx, cy, cid_str, hp, max_hp, flags, sub_sec, last_rev, fire_tick in cur.execute(
            "SELECT cell_x, cell_y, canonical_id, hp, max_hp, flags, sub_sector, last_changed_rev, fire_start_tick FROM destroyed_buildings"
        ):
            cid = int(cid_str)
            cell = session.cells.setdefault((cx, cy), CellRecord(cx, cy, last_rev, b"\x00" * 32))
            cell.buildings[cid] = BuildingRecord(cid, hp, max_hp, flags, sub_sec, last_rev, fire_tick)

        for key_str, hp, max_hp, flags, fire_tick in cur.execute(
            "SELECT landmark_key, hp, max_hp, flags, fire_start_tick FROM destroyed_landmarks"
        ):
            key = int(key_str)
            session.landmarks[key] = LandmarkRecord(key, hp, max_hp, flags, fire_tick)

        for item_id_str, kind, label, east, north, alt, yaw, owner_id, created_tick, flags in cur.execute(
            "SELECT item_id, kind, label, east_m, north_m, altitude_m, yaw_deg, owner_id, created_tick, flags FROM placed_items"
        ):
            iid = int(item_id_str)
            session.placed_items[iid] = PlacedItemRecord(iid, kind, label, east, north, alt, yaw, owner_id, created_tick, flags)

        for af_id, fuel, munitions, readiness, active, completed in cur.execute(
            "SELECT airfield_id, fuel_stock_kg, munitions_stock_kg, readiness_percent, active_sorties, completed_sorties FROM airfield_state"
        ):
            session.airfields[af_id] = AirfieldRecord(af_id, fuel, munitions, readiness, active, completed)

        for sid_str, pid, callsign, aircraft_id, airfield_id, start_tick, end_tick, status in cur.execute(
            "SELECT sortie_id, player_id, callsign, aircraft_id, airfield_id, start_tick, end_tick, status FROM sorties"
        ):
            sid = int(sid_str)
            session.sorties[sid] = SortieStateRecord(sid, pid, callsign, aircraft_id, airfield_id, start_tick, end_tick, status)
    finally:
        conn.close()

    dest_sha = cas_put(session_dir, _encode_isds(session), "destruction_snapshot")
    items_sha = cas_put(session_dir, _encode_isis(session), "items_sorties_snapshot")
    write_empty_wal(session_dir / "journal" / "deltas.wal")

    manifest = {
        "formatVersion": int(meta.get("formatVersion", 1)),
        "sessionId": meta.get("sessionId", "default"),
        "theatreId": meta.get("theatreId", "normandy-1944"),
        "hasTimeOfDay": bool(meta.get("hasTimeOfDay", False)),
        "utcHours": float(meta.get("utcHours", 12.0)),
        "dayOfYear": int(meta.get("dayOfYear", 172)),
        "weatherPresetId": meta.get("weatherPresetId", "calm"),
        "weatherSeed": int(meta.get("weatherSeed", 0)),
        "weatherBlobSha256": meta.get("weatherBlobSha256", ""),
        "destructionSnapshotSha256": dest_sha,
        "itemsSnapshotSha256": items_sha,
        "journalAppliedSeq": 0,
        "journalLatestSeq": 0,
        "updatedUtcIso": datetime.now(timezone.utc).isoformat(),
    }
    atomic_write_text(session_dir / "manifest.json", json.dumps(manifest, indent=2) + "\n")
    return manifest


def backup_session(session_dir: Path, backup_dir: Path) -> dict[str, Any]:
    report = verify_session(session_dir)
    if not report["valid"]:
        raise ValueError(f"Cannot backup invalid session: {'; '.join(report['errors'])}")

    manifest = json.loads((session_dir / "manifest.json").read_text(encoding="utf-8"))
    backup_dir = backup_dir.resolve()
    staging = Path(f"{backup_dir}.staging.{uuid.uuid4().hex}")
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True, exist_ok=True)
    try:
        files_index: list[dict[str, Any]] = []
        for src in sorted(session_dir.rglob("*")):
            if not src.is_file() or ".tmp." in src.name:
                continue
            rel = src.relative_to(session_dir).as_posix()
            dst = staging / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            data = src.read_bytes()
            dst.write_bytes(data)
            files_index.append(
                {
                    "relativePath": rel,
                    "sha256": sha256_hex(data),
                    "byteLength": len(data),
                }
            )
        backup_manifest = {
            "formatVersion": 1,
            "sessionId": manifest.get("sessionId", "default"),
            "theatreId": manifest.get("theatreId", "normandy-1944"),
            "createdUtcIso": datetime.now(timezone.utc).isoformat(),
            "files": files_index,
        }
        atomic_write_text(staging / "backup-manifest.json", json.dumps(backup_manifest, indent=2) + "\n")
        if backup_dir.exists():
            shutil.rmtree(backup_dir)
        os.replace(staging, backup_dir)
        return backup_manifest
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)


def restore_session(backup_dir: Path, session_dir: Path) -> dict[str, Any]:
    bm_path = backup_dir / "backup-manifest.json"
    if not bm_path.is_file():
        raise FileNotFoundError(f"Missing backup-manifest.json in {backup_dir}")
    bm = json.loads(bm_path.read_text(encoding="utf-8"))
    for entry in bm["files"]:
        rel = entry["relativePath"]
        src = backup_dir / rel
        if not src.is_file():
            raise FileNotFoundError(f"Backup missing file: {rel}")
        data = src.read_bytes()
        if len(data) != int(entry["byteLength"]):
            raise ValueError(f"Backup file size mismatch: {rel}")
        if sha256_hex(data) != entry["sha256"]:
            raise ValueError(f"Backup file SHA-256 mismatch: {rel}")

    session_dir = session_dir.resolve()
    staging = Path(f"{session_dir}.restore.{uuid.uuid4().hex}")
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True, exist_ok=True)
    try:
        for entry in bm["files"]:
            rel = entry["relativePath"]
            dst = staging / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(backup_dir / rel, dst)
        report = verify_session(staging)
        if not report["valid"]:
            raise ValueError(f"Restored session failed verification: {'; '.join(report['errors'])}")
        if session_dir.exists():
            shutil.rmtree(session_dir)
        os.replace(staging, session_dir)
        return report
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Iron Skies M4 session DB & SQLite tool")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_verify = sub.add_parser("verify", help="Verify manifest, CAS chunks, and WAL CRC32")
    p_verify.add_argument("session_dir", type=Path)

    p_inspect = sub.add_parser("inspect", help="Inspect reconstructed session state")
    p_inspect.add_argument("session_dir", type=Path)

    p_exp = sub.add_parser("export-sqlite", help="Export session store to world.sqlite")
    p_exp.add_argument("session_dir", type=Path)
    p_exp.add_argument("--out", type=Path, default=None)

    p_imp = sub.add_parser("import-sqlite", help="Import world.sqlite into a session store")
    p_imp.add_argument("sqlite_path", type=Path)
    p_imp.add_argument("session_dir", type=Path)

    p_bak = sub.add_parser("backup", help="Create verified atomic backup of a session store")
    p_bak.add_argument("session_dir", type=Path)
    p_bak.add_argument("backup_dir", type=Path)

    p_res = sub.add_parser("restore", help="Verify and restore a session store backup")
    p_res.add_argument("backup_dir", type=Path)
    p_res.add_argument("session_dir", type=Path)

    args = parser.parse_args(argv)
    try:
        if args.cmd == "verify":
            report = verify_session(args.session_dir)
            print(json.dumps(report, indent=2))
            return 0 if report["valid"] else 1
        if args.cmd == "inspect":
            s = load_session(args.session_dir)
            summary = {
                "manifest": s.manifest,
                "cells": len(s.cells),
                "buildings": sum(len(c.buildings) for c in s.cells.values()),
                "landmarks": len(s.landmarks),
                "placedItems": len(s.placed_items),
                "airfields": len(s.airfields),
                "sorties": len(s.sorties),
                "walFrames": len(s.wal_frames),
                "walTruncatedTailBytes": s.wal_truncated_tail_bytes,
            }
            print(json.dumps(summary, indent=2))
            return 0
        if args.cmd == "export-sqlite":
            out = export_sqlite(args.session_dir, args.out)
            print(json.dumps({"sqlite": str(out)}))
            return 0
        if args.cmd == "import-sqlite":
            manifest = import_sqlite(args.sqlite_path, args.session_dir)
            print(json.dumps(manifest, indent=2))
            return 0
        if args.cmd == "backup":
            bm = backup_session(args.session_dir, args.backup_dir)
            print(json.dumps({"backupDir": str(args.backup_dir), "files": len(bm["files"])}))
            return 0
        if args.cmd == "restore":
            report = restore_session(args.backup_dir, args.session_dir)
            print(json.dumps(report, indent=2))
            return 0
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
