"""Shared helpers for the world-structures pipeline (spec 0009, ADR-0011).

All theatres share one UTM 30N origin, so local game metres are
``(easting - origin_e, northing - origin_n)`` for every bundle.
"""

from __future__ import annotations

import hashlib
import json
import math
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
THEATRES = ROOT / "theatres"
TERRAIN_ROOT = ROOT / "game" / "assets" / "terrain"
ERA_ROOT = Path(__file__).resolve().parent / "era"
CACHE = Path.home() / ".cache" / "iron-skies"
REGISTRY_PATH = THEATRES / "structures-regions.toml"

# One frame for every region (playbook §3 invariant 1): UTM 30N, shared origin.
CRS = "EPSG:32630"
ORIGIN_EASTING = 691506.364
ORIGIN_NORTHING = 5455241.9
read_margin_m = 3000.0        # OSM/GHSL are read this far beyond the region bounds
TIERS = ("A", "B")
BOUNDS_STEP_M = 8000.0        # region bounds snap to the block grid


def projected_region_bounds(west: float, south: float, east: float, north: float):
    """Snap a geographic region to the shared extended zone-30 block grid."""
    from rasterio.warp import transform_bounds

    if not (-12 <= west < east <= 40 and 25 <= south < north <= 62):
        raise ValueError("geographic region must fit the supported European and North African theatre")
    w, s, e, n = transform_bounds("EPSG:4326", CRS, west, south, east, north, densify_pts=255)
    step = BOUNDS_STEP_M
    return (math.floor((w - ORIGIN_EASTING) / step) * step,
            math.floor((s - ORIGIN_NORTHING) / step) * step,
            math.ceil((e - ORIGIN_EASTING) / step) * step,
            math.ceil((n - ORIGIN_NORTHING) / step) * step)


def projected_zone_bounds(crs: str, origin_e: float, origin_n: float,
                          west: float, south: float, east: float, north: float):
    """Snap a WGS84 bounding box to an arbitrary projected CRS 8 km block grid."""
    from rasterio.warp import transform_bounds

    if not (west < east and south < north):
        raise ValueError(f"invalid WGS84 bounds: {(west, south, east, north)!r}")
    w, s, e, n = transform_bounds("EPSG:4326", crs, west, south, east, north, densify_pts=255)
    step = BOUNDS_STEP_M
    return (math.floor((w - origin_e) / step) * step,
            math.floor((s - origin_n) / step) * step,
            math.ceil((e - origin_e) / step) * step,
            math.ceil((n - origin_n) / step) * step)


@dataclass(frozen=True)
class Theatre:
    id: str
    crs: str
    origin_e: float
    origin_n: float
    bounds_m: tuple[float, float, float, float]
    tier: str
    config: dict
    lock_path: Path

    @property
    def registry_path(self) -> Path:
        """``[region] registry`` relative to ``theatres/``, defaulting to Europe."""
        reg = self.config.get("region", {}).get("registry")
        if isinstance(reg, str) and reg:
            return THEATRES / reg
        return REGISTRY_PATH

    @property
    def cell_size(self) -> float:
        return float(self.config.get("cell_size_m", 2000.0))

    @property
    def block_size(self) -> float:
        return float(self.config.get("block_size_m", 8000.0))

    @property
    def ownership(self) -> str:
        """``[region] ownership``: ``"bounds"`` (default) or ``"extracts"``."""
        return parse_ownership(self.config.get("region", {}),
                               f"theatres/{self.id}/structures.toml [region]")

    def local_bounds(self) -> tuple[float, float, float, float]:
        """(west, south, east, north) in local metres: the region's own bounds."""
        return self.bounds_m

    def read_bounds(self) -> tuple[float, float, float, float]:
        """Local bounds expanded by ``read_margin_m`` for OSM/GHSL input."""
        w, s, e, n = self.bounds_m
        return (w - read_margin_m, s - read_margin_m,
                e + read_margin_m, n + read_margin_m)

    def wgs84_bounds(self) -> tuple[float, float, float, float]:
        """(west, south, east, north) degrees enclosing the read bounds.

        A UTM edge is not a WGS84 parallel or meridian. The R19 north edge
        reaches 58.813 N at local east -192 km, above both north corners
        (58.750 N at the west, 58.771 N at the east); the old corner-only
        sampling left that bulge outside the OSM read filter and the bucket
        pass dropped the Cape Wrath buildings (432 records, found on the
        R19 east extension). Sample every edge, with a 1e-4 deg margin, so
        the returned box is a superset of the rectangle.
        """
        from rasterio.warp import transform

        w, s, e, n = self.read_bounds()
        steps = 64
        xs: list[float] = []
        ys: list[float] = []
        for index in range(steps + 1):
            t = index / steps
            x = w + (e - w) * t
            y = s + (n - s) * t
            # south and north edges at x, west and east edges at y
            xs.extend((x, x, w, e))
            ys.extend((s, n, y, y))
        lons, lats = transform(self.crs, "EPSG:4326",
                               [self.origin_e + x for x in xs],
                               [self.origin_n + y for y in ys])
        margin = 1e-4
        return (min(lons) - margin, min(lats) - margin,
                max(lons) + margin, max(lats) + margin)

    def output_dir(self) -> Path:
        return TERRAIN_ROOT / self.id / "structures"

    def read_lock(self) -> dict:
        if self.lock_path.exists():
            return json.loads(self.lock_path.read_text())
        return {}

    def write_lock(self, lock: dict) -> None:
        self.lock_path.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")


def osm_extracts(osm, where: str) -> list[str]:
    """Validate ``[osm] extracts`` and return the Geofabrik paths in priority order."""
    if not isinstance(osm, dict):
        raise SystemExit(f"{where}: missing [osm] table (provider, extracts, licence)")
    if "region" in osm:
        raise SystemExit(
            f"{where} [osm]: 'region' was replaced by 'extracts', a list in priority "
            "order, e.g. extracts = [\"europe/france/basse-normandie\"]")
    extracts = osm.get("extracts")
    if not isinstance(extracts, list) or not extracts:
        raise SystemExit(f"{where} [osm]: 'extracts' must be a non-empty list of "
                         "Geofabrik paths in priority order")
    for extract in extracts:
        if not isinstance(extract, str) or not extract:
            raise SystemExit(f"{where} [osm]: extract {extract!r} is not a "
                             "Geofabrik path string")
    if len(set(extracts)) != len(extracts):
        raise SystemExit(f"{where} [osm]: duplicate path in 'extracts'")
    return list(extracts)


def pbf_paths(value) -> list[Path]:
    """Normalise one PBF path or an ordered list of PBF paths."""
    if isinstance(value, (str, Path)):
        return [Path(value)]
    return [Path(item) for item in value]


def parse_bounds(values, where: str) -> tuple[float, float, float, float]:
    """Validate ``[west, south, east, north]`` local metres on the 8 km grid."""
    if not isinstance(values, list) or len(values) != 4:
        raise SystemExit(f"{where}: expected four numbers (west, south, east, north)")
    bounds = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise SystemExit(f"{where}: {value!r} is not a number")
        bounds.append(float(value))
    for value in bounds:
        if value % BOUNDS_STEP_M != 0.0:
            raise SystemExit(f"{where}: {value:g} is not a multiple of "
                             f"{BOUNDS_STEP_M:g} m")
    w, s, e, n = bounds
    if not w < e:
        raise SystemExit(f"{where}: west {w:g} is not west of east {e:g}")
    if not s < n:
        raise SystemExit(f"{where}: south {s:g} is not south of north {n:g}")
    return w, s, e, n


def load_theatre(theatre_id: str) -> Theatre:
    """Load a region's structures config; a terrain ``meta.json`` is optional."""
    config_path = THEATRES / theatre_id / "structures.toml"
    if not config_path.exists():
        raise SystemExit(f"{config_path} missing: theatre has no structures config")
    config = tomllib.loads(config_path.read_text())
    osm_extracts(config.get("osm"), str(config_path))
    region = config.get("region")
    if not isinstance(region, dict):
        raise SystemExit(f"{config_path}: missing [region] table "
                         "(bounds_m and tier are required)")
    bounds = parse_bounds(region.get("bounds_m"), f"{config_path} [region] bounds_m")
    tier = region.get("tier")
    if tier not in TIERS:
        raise SystemExit(f"{config_path} [region] tier {tier!r} is not one of {TIERS}")
    palette = region.get("palette")
    if palette is not None and not isinstance(palette, str):
        raise SystemExit(f"{config_path} [region] palette {palette!r} is not a string")
    raw_crs = region.get("crs", CRS)
    if not isinstance(raw_crs, str) or not raw_crs:
        raise SystemExit(f"{config_path} [region] crs {raw_crs!r} is not a string")
    raw_origin_e = region.get("origin_e", ORIGIN_EASTING)
    raw_origin_n = region.get("origin_n", ORIGIN_NORTHING)
    if isinstance(raw_origin_e, bool) or not isinstance(raw_origin_e, (int, float)):
        raise SystemExit(f"{config_path} [region] origin_e {raw_origin_e!r} is not a number")
    if isinstance(raw_origin_n, bool) or not isinstance(raw_origin_n, (int, float)):
        raise SystemExit(f"{config_path} [region] origin_n {raw_origin_n!r} is not a number")
    raw_registry = region.get("registry")
    if raw_registry is not None and (not isinstance(raw_registry, str) or not raw_registry):
        raise SystemExit(f"{config_path} [region] registry {raw_registry!r} is not a string")
    target_crs = raw_crs
    origin_e = float(raw_origin_e)
    origin_n = float(raw_origin_n)
    meta_path = TERRAIN_ROOT / theatre_id / "meta.json"
    if meta_path.exists():
        meta = json.loads(meta_path.read_text())
        crs = meta.get("crs", target_crs)
        easting = float(meta["origin"]["easting"])
        northing = float(meta["origin"]["northing"])
        if crs != target_crs or easting != origin_e or northing != origin_n:
            raise SystemExit(
                f"{meta_path}: frame {crs} @ {easting},{northing} != expected "
                f"{target_crs} @ {origin_e},{origin_n}")
    return Theatre(
        id=theatre_id,
        crs=target_crs,
        origin_e=origin_e,
        origin_n=origin_n,
        bounds_m=bounds,
        tier=tier,
        config=config,
        lock_path=config_path.with_name("structures.lock.json"),
    )


OWNERSHIP_KINDS = ("bounds", "extracts")


def parse_ownership(region: dict, where: str) -> str:
    """Validate ``[region] ownership``; absent means today's ``"bounds"`` rule."""
    value = region.get("ownership", "bounds")
    if value not in OWNERSHIP_KINDS:
        raise SystemExit(f"{where}: ownership {value!r} is not one of "
                         f"{OWNERSHIP_KINDS}")
    return value


@dataclass
class RegionBounds:
    """One registry entry: a region id, its bounds and its ownership area.

    ``ownership == "bounds"`` is today's rule: the first region whose rectangle
    contains the cell's south-west corner owns it. ``"extracts"`` replaces the
    rectangle with ``bounds_m`` intersected with the Geofabrik ``.poly`` outlines
    of the region's extracts (local metres, prepared geometry); ownership is
    then per object (footprint representative point / line midpoint / landmark
    centre), not per cell (spec 0010 P7 follow-up).
    """
    id: str
    bounds_m: tuple[float, float, float, float]
    ownership: str = "bounds"
    geometry: object | None = field(default=None, repr=False, compare=False)
    poly_sha: str = ""
    _prepared: object | None = field(default=None, init=False, repr=False,
                                     compare=False)

    def contains_point(self, x: float, y: float) -> bool:
        """Is the local-metre point inside this region's ownership area?"""
        if self.ownership == "extracts" and self.geometry is not None:
            from shapely.geometry import Point
            from shapely.prepared import prep

            if self._prepared is None:
                self._prepared = prep(self.geometry)
            return bool(self._prepared.covers(Point(x, y)))
        w, s, e, n = self.bounds_m
        return w <= x < e and s <= y < n

    def __getstate__(self):
        # Prepared GEOS geometry is not needed on the unpickled side (the tile
        # workers rebuild it lazily on the first point test).
        state = self.__dict__.copy()
        state["_prepared"] = None
        return state


def load_registry(path: Path = REGISTRY_PATH) -> list[str]:
    """Region ids in ownership priority order (spec 0010 Conventions)."""
    if not path.exists():
        raise SystemExit(f"{path} missing: structure ownership registry")
    data = tomllib.loads(path.read_text())
    regions = data.get("regions")
    if not isinstance(regions, list) or not regions \
            or not all(isinstance(region, str) for region in regions):
        raise SystemExit(f"{path}: 'regions' must be a non-empty list of region ids")
    if len(set(regions)) != len(regions):
        raise SystemExit(f"{path}: duplicate region id in 'regions'")
    return regions


def owner_of(x0: float, y0: float, regions: list[RegionBounds]) -> str | None:
    """Owner of the cell/block whose south-west corner is ``(x0, y0)``.

    The first region whose ``bounds_m`` rectangle contains the corner owns it.
    West and south are inclusive, east and north exclusive, so adjacent regions
    tile cleanly. This is the ``ownership = "bounds"`` rule; ``owner_of_point``
    is the object-level rule used when any region follows its extract outline.
    """
    for region in regions:
        w, s, e, n = region.bounds_m
        if w <= x0 < e and s <= y0 < n:
            return region.id
    return None


def owner_of_point(x: float, y: float,
                   regions: list[RegionBounds]) -> str | None:
    """Owner of one object point (spec 0010 P7 follow-up).

    The first registry region whose ownership area contains the point wins.
    A ``"bounds"`` region uses its rectangle; an ``"extracts"`` region uses
    ``bounds_m`` ∩ its extract outlines. Geofabrik polys overlap by a border
    buffer, which is fine: first region wins, and the object is emitted once.
    """
    for region in regions:
        if region.contains_point(x, y):
            return region.id
    return None


def read_poly(path: Path) -> list[tuple[bool, list[tuple[float, float]]]]:
    """Parse a Geofabrik/Osmosis ``.poly`` file into ``[(is_hole, ring)]``.

    First line is the polygon name; each ring starts with its name (``!`` marks
    a hole) and ends with ``END``; a final ``END`` closes the file. Coordinates
    are WGS84 ``lon lat`` degrees.
    """
    lines = [line.strip() for line in path.read_text().splitlines() if line.strip()]
    if not lines:
        raise SystemExit(f"{path}: empty .poly file")
    rings: list[tuple[bool, list[tuple[float, float]]]] = []
    index = 1
    while index < len(lines) and lines[index] != "END":
        name = lines[index]
        index += 1
        coordinates = []
        while index < len(lines) and lines[index] != "END":
            fields = lines[index].split()
            if len(fields) < 2:
                raise SystemExit(f"{path}: malformed coordinate {lines[index]!r}")
            coordinates.append((float(fields[0]), float(fields[1])))
            index += 1
        index += 1
        if len(coordinates) >= 3:
            rings.append((name.startswith("!"), coordinates))
    if not rings:
        raise SystemExit(f"{path}: no rings")
    return rings


def poly_geometry(path: Path, origin_e: float = ORIGIN_EASTING,
                  origin_n: float = ORIGIN_NORTHING, crs: str = CRS):
    """Project a ``.poly`` to local-metre shapely polygons (union)."""
    from rasterio.warp import transform
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    polygons = []
    outer = None
    holes = []
    for hole, ring in read_poly(path):
        lons = [point[0] for point in ring]
        lats = [point[1] for point in ring]
        xs, ys = transform("EPSG:4326", crs, lons, lats)
        points = [(x - origin_e, y - origin_n) for x, y in zip(xs, ys)]
        if hole:
            if outer is not None:
                holes.append(points)
            continue
        if outer is not None:
            polygons.append(Polygon(outer, holes))
        outer = points
        holes = []
    if outer is not None:
        polygons.append(Polygon(outer, holes))
    return unary_union(polygons)


def poly_paths(theatre: "Theatre") -> list[Path]:
    """Cached ``.poly`` paths pinned in the region's lock, in extract order."""
    entries = theatre.read_lock().get("poly", [])
    return [CACHE / "poly" / entry["file"] for entry in entries]


def poly_digest(theatre: "Theatre") -> str:
    """Stable digest of a region's pinned extract outlines (for resume keys)."""
    entries = theatre.read_lock().get("poly", [])
    text = "\n".join(f"{entry.get('region')} {entry.get('sha256', '')}"
                     for entry in entries)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def geographic_clip_geometry(clip_deg, crs: str = CRS,
                             origin_e: float = ORIGIN_EASTING,
                             origin_n: float = ORIGIN_NORTHING):
    """Project a WGS84 ``[west, south, east, north]`` rectangle to local metres.

    The rectangle's edges are densified before the UTM projection, so the
    returned polygon follows the parallels and meridians on the ground instead
    of the straight lines of the projected axis box (the R17 lesson: a UTM
    rectangle cannot follow a latitude).
    """
    from rasterio.warp import transform
    from shapely.geometry import Polygon

    west, south, east, north = (float(value) for value in clip_deg)
    if not (west < east and south < north):
        raise ValueError(f"ownership_clip_deg must be [west, south, east, north], "
                         f"got {clip_deg!r}")
    steps = 32
    lons: list[float] = []
    lats: list[float] = []
    for index in range(steps):                 # south edge, west to east
        t = index / steps
        lons.append(west + (east - west) * t)
        lats.append(south)
    for index in range(steps):                 # east edge, south to north
        t = index / steps
        lons.append(east)
        lats.append(south + (north - south) * t)
    for index in range(steps):                 # north edge, east to west
        t = index / steps
        lons.append(east - (east - west) * t)
        lats.append(north)
    for index in range(steps):                 # west edge, north to south
        t = index / steps
        lons.append(west)
        lats.append(north - (north - south) * t)
    xs, ys = transform("EPSG:4326", crs, lons, lats)
    ring = [(x - origin_e, y - origin_n) for x, y in zip(xs, ys)]
    return Polygon(ring)


def ownership_geometry(theatre: "Theatre"):
    """``bounds_m`` ∩ the union of the region's extract outlines (local metres).

    An optional ``[region] ownership_clip_deg`` further intersects the area with
    a WGS84 rectangle (``geographic_clip_geometry``). Absent key = the old
    ``bounds_m ∩ outlines`` area, byte-identical for earlier regions.
    """
    from shapely.geometry import box
    from shapely.ops import unary_union

    paths = poly_paths(theatre)
    if not paths:
        raise SystemExit(
            f"theatres/{theatre.id}/structures.toml has ownership = \"extracts\" "
            "but structures.lock.json pins no .poly outline; run "
            "python3 tools/mapgen/fetch_structure_sources.py --theatre "
            f"{theatre.id} --repin")
    missing = [path for path in paths if not path.is_file()]
    if missing:
        raise SystemExit(f"missing extract outline(s) {missing}; run "
                         "fetch_structure_sources.py")
    area = unary_union([poly_geometry(path, theatre.origin_e, theatre.origin_n,
                                      theatre.crs)
                        for path in paths])
    area = area.intersection(box(*theatre.bounds_m))
    clip = theatre.config.get("region", {}).get("ownership_clip_deg")
    if clip:
        area = area.intersection(geographic_clip_geometry(
            clip, theatre.crs, theatre.origin_e, theatre.origin_n))
    return area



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
# Bundle format v2 (docs/architecture/structures.md "Bundle format").
# Mirrored by game/scripts/World/StructureCell.cs — keep the two in sync.
# --------------------------------------------------------------------------

import struct  # noqa: E402
import zlib  # noqa: E402

FORMAT_VERSION = 2              # v2: adds the network (lines) section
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
# magic, version u16, flags u16, cell x i32, cell y i32, records u32, meshes u32,
# lines u32, reserved u32
HEADER = struct.Struct("<4sHHiiIIII")
# id u64, archetype u8, variant u8, flags u8, roof u8, eave f32, elevation f32,
# ring count u16, triangle count u16
MESH_HEADER = struct.Struct("<QBBBBffHH")
# kind u8, flags u8, bridge u8, reserved u8, width f32, point count u16, reserved u16
LINE_HEADER = struct.Struct("<BBBBfHH")

# Network line kinds. Major kinds (< MINOR_KIND_START) and railways live in the
# 8 km block cells (visible to 21 km); minor kinds live in the 2 km cells.
LINE_KINDS = ("primary", "secondary", "tertiary", "rail", "narrow_gauge",
              "minor", "lane", "rail_service")
LINE_KIND_ID = {name: index for index, name in enumerate(LINE_KINDS)}
MINOR_KIND_START = LINE_KIND_ID["minor"]
BRIDGES = ("none", "stone_arch", "viaduct", "truss", "girder", "bascule")
BRIDGE_ID = {name: index for index, name in enumerate(BRIDGES)}
LINE_BRIDGE = 1
LINE_DISUSED = 2
LINE_MOVABLE = 4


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


@dataclass
class Line:
    kind: int
    flags: int
    bridge: int
    width: float
    points: list           # [(east, north), ...], cell-relative


def encode_cell(x: int, y: int, records: list[Record], meshes: list[Mesh],
                lines: list[Line] | None = None) -> bytes:
    import math as _math

    lines = lines or []
    out = bytearray(HEADER.pack(CELL_MAGIC, FORMAT_VERSION, 0, x, y,
                                len(records), len(meshes), len(lines), 0))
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
    for line in lines:
        out += LINE_HEADER.pack(line.kind, line.flags, line.bridge, 0, line.width,
                                len(line.points), 0)
        for e, n in line.points:
            out += struct.pack("<ff", e, n)
    return zlib.compress(bytes(out), 9)


def decode_cell(blob: bytes) -> tuple[int, int, list[Record], list[Mesh]]:
    """Records and meshes only (see decode_cell_full for the network lines)."""
    x, y, records, meshes, _ = decode_cell_full(blob)
    return x, y, records, meshes


def decode_cell_full(blob: bytes):
    import math as _math

    data = zlib.decompress(blob)
    (magic, version, _flags, x, y, count, mesh_count, line_count,
     _reserved) = HEADER.unpack_from(data, 0)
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
    lines = []
    for _ in range(line_count):
        kind, flags, bridge, _r, width, count, _r2 = LINE_HEADER.unpack_from(data, offset)
        offset += LINE_HEADER.size
        flat = struct.unpack_from(f"<{2 * count}f", data, offset)
        offset += 8 * count
        lines.append(Line(kind, flags, bridge, width, list(zip(flat[0::2], flat[1::2]))))
    if offset != len(data):
        raise ValueError(f"cell {x},{y}: {len(data) - offset} trailing bytes")
    return x, y, records, meshes, lines
