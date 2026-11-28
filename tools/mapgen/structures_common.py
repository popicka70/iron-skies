"""Shared helpers for the world-structures pipeline (spec 0009, ADR-0011).

All theatres share one UTM 30N origin, so local game metres are
``(easting - origin_e, northing - origin_n)`` for every bundle.
"""

from __future__ import annotations

import hashlib
import json
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
THEATRES = ROOT / "theatres"
TERRAIN_ROOT = ROOT / "game" / "assets" / "terrain"
ERA_ROOT = Path(__file__).resolve().parent / "era"
CACHE = Path.home() / ".cache" / "iron-skies"


@dataclass(frozen=True)
class Theatre:
    id: str
    crs: str
    origin_e: float
    origin_n: float
    half_extent: float
    config: dict
    lock_path: Path

    @property
    def margin(self) -> float:
        return float(self.config.get("margin_m", 2000.0))

    @property
    def cell_size(self) -> float:
        return float(self.config.get("cell_size_m", 2000.0))

    @property
    def block_size(self) -> float:
        return float(self.config.get("block_size_m", 8000.0))

    def local_bounds(self) -> tuple[float, float, float, float]:
        """(west, south, east, north) in local metres, including the margin."""
        r = self.half_extent + self.margin
        return -r, -r, r, r

    def wgs84_bounds(self) -> tuple[float, float, float, float]:
        """(west, south, east, north) degrees enclosing the local bounds."""
        from rasterio.warp import transform

        w, s, e, n = self.local_bounds()
        xs = [self.origin_e + x for x in (w, e, w, e, 0.0, 0.0, w, e)]
        ys = [self.origin_n + y for y in (s, s, n, n, s, n, 0.0, 0.0)]
        lons, lats = transform(self.crs, "EPSG:4326", xs, ys)
        return min(lons), min(lats), max(lons), max(lats)

    def output_dir(self) -> Path:
        return TERRAIN_ROOT / self.id / "structures"

    def read_lock(self) -> dict:
        if self.lock_path.exists():
            return json.loads(self.lock_path.read_text())
        return {}

    def write_lock(self, lock: dict) -> None:
        self.lock_path.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")


def load_theatre(theatre_id: str) -> Theatre:
    config_path = THEATRES / theatre_id / "structures.toml"
    if not config_path.exists():
        raise SystemExit(f"{config_path} missing: theatre has no structures config")
    config = tomllib.loads(config_path.read_text())
    meta_path = TERRAIN_ROOT / theatre_id / "meta.json"
    if not meta_path.exists():
        raise SystemExit(f"{meta_path} missing: build the theatre terrain first")
    meta = json.loads(meta_path.read_text())
    return Theatre(
        id=theatre_id,
        crs=meta.get("crs", "EPSG:32630"),
        origin_e=float(meta["origin"]["easting"]),
        origin_n=float(meta["origin"]["northing"]),
        half_extent=float(meta["halfExtentMeters"]),
        config=config,
        lock_path=config_path.with_name("structures.lock.json"),
    )


def load_era(name: str) -> dict:
    path = ERA_ROOT / f"{name}.toml"
    if not path.exists():
        raise SystemExit(f"era rules {path} missing")
    return tomllib.loads(path.read_text())


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# --------------------------------------------------------------------------
# Bundle format v1 (docs/architecture/structures.md "Bundle format").
# Mirrored by game/scripts/World/StructureCell.cs — keep the two in sync.
# --------------------------------------------------------------------------

import struct  # noqa: E402
import zlib  # noqa: E402

FORMAT_VERSION = 1
CELL_MAGIC = b"ISST"

ARCHETYPES = (
    "house", "townhouse", "apartment", "farmhouse", "barn", "shed",
    "church", "chapel", "church_tower", "cathedral", "abbey",
    "castle", "chateau", "manor", "fort",
    "industrial", "hangar", "station", "lighthouse", "water_tower",
    "windmill", "chimney",
)
ARCHETYPE_ID = {name: index for index, name in enumerate(ARCHETYPES)}

ROOFS = ("flat", "gable", "hip", "half_hip", "mansard", "pyramid", "spire",
         "sawtooth", "shed", "barrel")
ROOF_ID = {name: index for index, name in enumerate(ROOFS)}

FLAG_LANDMARK = 1
FLAG_PROCEDURAL = 2
FLAG_DESTRUCTIBLE = 4
FLAG_EXTRUDED = 8
FLAG_MULTIPART = 16

# id u64, east f32, north f32, elevation f32, yaw u16, length u16 (dm),
# width u16 (dm), eave u8 (0.5 m), roof u8, pitch u8 (deg), archetype u8,
# variant u8, flags u8 — 32 bytes.
RECORD = struct.Struct("<QfffHHHBBBBBB")
assert RECORD.size == 32
# magic, version u16, flags u16, cell x i32, cell y i32, records u32, meshes u32
HEADER = struct.Struct("<4sHHiiII")
# id u64, archetype u8, variant u8, flags u8, roof u8, eave f32, elevation f32,
# ring count u16, triangle count u16
MESH_HEADER = struct.Struct("<QBBBBffHH")


@dataclass
class Record:
    id: int
    east: float          # cell-relative metres (from the cell's south-west corner)
    north: float
    elevation: float     # offline estimate only; the runtime samples terrain
    yaw: float           # radians, long axis measured from east, counter-clockwise
    length: float        # metres along the long axis
    width: float
    eave: float          # metres above the highest ground corner
    roof: int
    pitch: int           # degrees
    archetype: int
    variant: int
    flags: int


@dataclass
class Mesh:
    id: int
    archetype: int
    variant: int
    flags: int
    roof: int
    eave: float
    elevation: float
    rings: list            # list of [(east, north), ...], cell-relative, first = outer
    triangles: list        # list of (i, j, k) into the concatenated ring vertices


def encode_cell(x: int, y: int, records: list[Record], meshes: list[Mesh]) -> bytes:
    import math as _math

    out = bytearray(HEADER.pack(CELL_MAGIC, FORMAT_VERSION, 0, x, y,
                                len(records), len(meshes)))
    for r in records:
        yaw = int(round((r.yaw % _math.pi) / _math.pi * 65535.0)) & 0xFFFF
        out += RECORD.pack(
            r.id, r.east, r.north, r.elevation, yaw,
            min(65535, int(round(r.length * 10))),
            min(65535, int(round(r.width * 10))),
            min(255, int(round(r.eave * 2))),
            r.roof, min(255, r.pitch), r.archetype, r.variant, r.flags)
    for m in meshes:
        out += MESH_HEADER.pack(m.id, m.archetype, m.variant, m.flags, m.roof,
                                m.eave, m.elevation, len(m.rings), len(m.triangles))
        for ring in m.rings:
            out += struct.pack("<H", len(ring))
        for ring in m.rings:
            for e, n in ring:
                out += struct.pack("<ff", e, n)
        for tri in m.triangles:
            out += struct.pack("<HHH", *tri)
    return zlib.compress(bytes(out), 9)


def decode_cell(blob: bytes) -> tuple[int, int, list[Record], list[Mesh]]:
    import math as _math

    data = zlib.decompress(blob)
    magic, version, _flags, x, y, count, mesh_count = HEADER.unpack_from(data, 0)
    if magic != CELL_MAGIC or version != FORMAT_VERSION:
        raise ValueError(f"bad cell header {magic!r} v{version}")
    offset = HEADER.size
    records = []
    for _ in range(count):
        (rid, e, n, z, yaw, length, width, eave, roof, pitch, arch, variant,
         flags) = RECORD.unpack_from(data, offset)
        offset += RECORD.size
        records.append(Record(rid, e, n, z, yaw / 65535.0 * _math.pi,
                              length / 10.0, width / 10.0, eave / 2.0,
                              roof, pitch, arch, variant, flags))
    meshes = []
    for _ in range(mesh_count):
        (mid, arch, variant, flags, roof, eave, z, ring_count,
         tri_count) = MESH_HEADER.unpack_from(data, offset)
        offset += MESH_HEADER.size
        sizes = struct.unpack_from(f"<{ring_count}H", data, offset)
        offset += 2 * ring_count
        rings = []
        for size in sizes:
            flat = struct.unpack_from(f"<{2 * size}f", data, offset)
            offset += 8 * size
            rings.append(list(zip(flat[0::2], flat[1::2])))
        flat = struct.unpack_from(f"<{3 * tri_count}H", data, offset)
        offset += 6 * tri_count
        triangles = list(zip(flat[0::3], flat[1::3], flat[2::3]))
        meshes.append(Mesh(mid, arch, variant, flags, roof, eave, z, rings, triangles))
    if offset != len(data):
        raise ValueError(f"cell {x},{y}: {len(data) - offset} trailing bytes")
    return x, y, records, meshes
