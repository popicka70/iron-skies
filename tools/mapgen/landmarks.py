"""Landmark schema and footprint resolution (spec 0009 step 13a, ADR-0011).

A region describes its named landmarks in ``theatres/<id>/landmarks.toml``
(see ``docs/architecture/structures.md`` "Landmarks"). Each entry names its
assembly recipe (``kind``), the height/style parameters the runtime kit needs,
and either an OSM way/relation whose footprint is the plan or a manual
lat/lon/heading/size box for a structure that is missing from modern OSM.

This module is data handling only: it parses and validates the TOML, resolves
footprints against the pinned PBF(s) and formats the bundle's
``landmarks.json`` entries. The geometry kit itself is C# (spec 0009 step 13b).

Data: © OpenStreetMap contributors (ODbL 1.0).
"""

from __future__ import annotations

import math
import re
import sys
import tomllib
import zlib
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from structures_common import THEATRES, Theatre, pbf_paths  # noqa: E402

LANDMARK_VERSION = 1
# Assembly recipes in docs/architecture/structures.md "Landmarks".
LANDMARK_KINDS = ("castle", "chateau", "abbey", "cathedral", "church",
                  "lighthouse", "works", "bridge_bascule", "dam")
# Landmark keys never collide with OSM-derived ids (area id × 64 + part).
LANDMARK_KEY_BASE = 0xF000000000000000

_SLUG = re.compile(r"[a-z0-9-]+\Z")
_OSM_REF = re.compile(r"(way|relation)/([0-9]+)\Z")
_FIELDS = {"id", "name", "kind", "source", "osm", "lat", "lon", "heading_deg",
           "length_m", "width_m", "height_m", "style", "replace_generic",
           "chimneys"}
_MANUAL_FIELDS = ("lat", "lon", "heading_deg", "length_m", "width_m")


@dataclass(frozen=True)
class LandmarkSpec:
    """One validated ``[[landmark]]`` entry (schema fields, no geometry)."""

    id: str
    name: str
    kind: str
    source: str
    osm: str | None
    lat: float | None
    lon: float | None
    heading_deg: float | None
    length_m: float | None
    width_m: float | None
    height_m: float
    style: str
    replace_generic: bool
    chimneys: int | None


@dataclass(frozen=True)
class Landmark:
    """A landmark with its resolved local-metres footprint."""

    spec: LandmarkSpec
    ring: tuple[tuple[float, float], ...]      # counter-clockwise, not closed
    centre: tuple[float, float] = (0.0, 0.0)


def default_landmarks_path(theatre_id: str) -> Path:
    return THEATRES / theatre_id / "landmarks.toml"


def landmark_key(region_id: str, slug: str) -> int:
    """Stable 64-bit key: high nibble 0xF, low 32 bits CRC-32 of ``region:slug``."""
    return LANDMARK_KEY_BASE | zlib.crc32(f"{region_id}:{slug}".encode("utf-8"))


def osm_area_id(osm: str) -> int:
    """osmium area id: way n → 2n, relation n → 2n + 1."""
    match = _OSM_REF.match(osm)
    if match is None:
        raise SystemExit(f"invalid OSM reference {osm!r} (expected way/<n> or relation/<n>)")
    kind, number = match.groups()
    return (int(number) << 1) | (1 if kind == "relation" else 0)


# --------------------------------------------------------------------------
# Schema
# --------------------------------------------------------------------------

def _number(entry: dict, key: str, where: str, *, required: bool = True,
            positive: bool = False):
    value = entry.get(key)
    if value is None:
        if required:
            raise SystemExit(f"{where}: missing required field '{key}'")
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise SystemExit(f"{where}: '{key}' must be a number, got {value!r}")
    if not math.isfinite(value):
        raise SystemExit(f"{where}: '{key}' must be finite, got {value!r}")
    if positive and value <= 0:
        raise SystemExit(f"{where}: '{key}' must be > 0, got {value!r}")
    return float(value)


def _entry_where(path: Path, index: int, entry: dict) -> str:
    slug = entry.get("id")
    suffix = f" ({slug})" if isinstance(slug, str) and slug else ""
    return f"{path} [[landmark]] #{index}{suffix}"


def _parse_entry(path: Path, index: int, entry: dict) -> LandmarkSpec:
    where = _entry_where(path, index, entry)
    unknown = sorted(set(entry) - _FIELDS)
    if unknown:
        raise SystemExit(f"{where}: unknown key(s) {', '.join(repr(k) for k in unknown)}")

    slug = entry.get("id")
    if not isinstance(slug, str) or not _SLUG.match(slug):
        raise SystemExit(f"{where}: 'id' must be a slug matching [a-z0-9-]+, "
                         f"got {slug!r}")
    where = f"{path} [[landmark]] #{index} ({slug})"

    name = entry.get("name")
    if not isinstance(name, str) or not name.strip():
        raise SystemExit(f"{where}: 'name' must be a non-empty string")

    kind = entry.get("kind")
    if kind not in LANDMARK_KINDS:
        raise SystemExit(f"{where}: 'kind' {kind!r} is not one of "
                         f"{', '.join(LANDMARK_KINDS)}")

    source = entry.get("source")
    if source not in ("osm", "manual"):
        raise SystemExit(f"{where}: 'source' must be \"osm\" or \"manual\", got {source!r}")

    height = _number(entry, "height_m", where, positive=True)

    style = entry.get("style", "")
    if not isinstance(style, str):
        raise SystemExit(f"{where}: 'style' must be a string, got {style!r}")

    replace_generic = entry.get("replace_generic", True)
    if not isinstance(replace_generic, bool):
        raise SystemExit(f"{where}: 'replace_generic' must be true or false, "
                         f"got {replace_generic!r}")

    chimneys = entry.get("chimneys")
    if chimneys is not None:
        if isinstance(chimneys, bool) or not isinstance(chimneys, (int, float)):
            raise SystemExit(f"{where}: 'chimneys' must be a number, got {chimneys!r}")
        if not math.isfinite(chimneys) or chimneys < 0 or chimneys != int(chimneys):
            raise SystemExit(f"{where}: 'chimneys' must be a non-negative whole "
                             f"number, got {chimneys!r}")
        chimneys = int(chimneys)

    osm = None
    lat = lon = heading = length = width = None
    if source == "osm":
        osm = entry.get("osm")
        if not isinstance(osm, str) or _OSM_REF.match(osm) is None:
            raise SystemExit(f"{where}: source \"osm\" needs 'osm' = "
                             f"\"way/<n>\" or \"relation/<n>\", got {osm!r}")
        extra = [key for key in _MANUAL_FIELDS if key in entry]
        if extra:
            raise SystemExit(f"{where}: source \"osm\" must not set manual "
                             f"field(s) {', '.join(repr(k) for k in extra)} "
                             "(use 'osm' or 'manual', not both)")
    else:
        if "osm" in entry:
            raise SystemExit(f"{where}: source \"manual\" must not set 'osm'")
        lat = _number(entry, "lat", where)
        lon = _number(entry, "lon", where)
        heading = _number(entry, "heading_deg", where)
        length = _number(entry, "length_m", where, positive=True)
        width = _number(entry, "width_m", where, positive=True)
        if not -90.0 <= lat <= 90.0:
            raise SystemExit(f"{where}: 'lat' {lat:g} is outside -90..90")
        if not -180.0 <= lon <= 180.0:
            raise SystemExit(f"{where}: 'lon' {lon:g} is outside -180..180")

    return LandmarkSpec(
        id=slug, name=name, kind=kind, source=source, osm=osm,
        lat=lat, lon=lon, heading_deg=heading, length_m=length, width_m=width,
        height_m=height, style=style, replace_generic=replace_generic,
        chimneys=chimneys)


def load_landmarks(path: Path) -> list[LandmarkSpec]:
    """Parse ``landmarks.toml``; a missing file means no landmarks."""
    if not path.exists():
        return []
    try:
        data = tomllib.loads(path.read_text())
    except tomllib.TOMLDecodeError as error:
        raise SystemExit(f"{path}: invalid TOML ({error})") from None
    unknown = sorted(set(data) - {"landmark"})
    if unknown:
        raise SystemExit(f"{path}: unknown top-level key(s) "
                         f"{', '.join(repr(k) for k in unknown)} (expected [[landmark]])")
    entries = data.get("landmark", [])
    if not isinstance(entries, list):
        raise SystemExit(f"{path}: 'landmark' must be a list of [[landmark]] tables")
    specs = []
    seen: set[str] = set()
    for index, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            raise SystemExit(f"{path} [[landmark]] #{index}: expected a table")
        spec = _parse_entry(path, index, entry)
        if spec.id in seen:
            raise SystemExit(f"{path} [[landmark]] #{index} ({spec.id}): duplicate id")
        seen.add(spec.id)
        specs.append(spec)
    return specs


# --------------------------------------------------------------------------
# Footprint resolution
# --------------------------------------------------------------------------

def _project(theatre: Theatre, lons, lats):
    """WGS84 degrees → local metres (projected − shared origin)."""
    import numpy as np
    from rasterio.warp import transform

    xs, ys = transform("EPSG:4326", theatre.crs, list(lons), list(lats))
    return (np.asarray(xs) - theatre.origin_e, np.asarray(ys) - theatre.origin_n)


def read_landmark_areas(pbfs, wanted: set[int]) -> dict[int, list]:
    """Read the wanted areas from the PBF list in one pass.

    Returns ``area id → [(outer lon/lat ring, [inner lon/lat rings]), ...]``.
    Objects present in several overlapping extracts are taken from the first
    extract, matching ``build_structures.read_osm``. Area ids follow the
    osmium rule (way n → 2n, relation n → 2n + 1).
    """
    if not wanted:
        return {}
    import osmium
    from osmium.filter import IdFilter

    found: dict[int, list] = {}
    for pbf in pbf_paths(pbfs):
        if len(found) == len(wanted):
            break
        # The area assembler filters relation candidates by their OSM id, so
        # accept both object ids and area ids in the first pass; the output
        # filter then keeps exactly the assembled areas we asked for.
        object_ids = wanted | {area_id >> 1 for area_id in wanted}
        processor = (osmium.FileProcessor(str(pbf))
                     .with_locations()
                     .with_areas(IdFilter(object_ids))
                     .with_filter(IdFilter(wanted)))
        for obj in processor:
            if not obj.is_area() or obj.id in found:
                continue
            rings = []
            for outer in obj.outer_rings():
                rings.append(([(node.lon, node.lat) for node in outer],
                              [[(node.lon, node.lat) for node in inner]
                               for inner in obj.inner_rings(outer)]))
            found[obj.id] = rings
    return found


def _polygon(rings, theatre: Theatre):
    """Largest valid local-metres polygon of one OSM area, or None."""
    from shapely.geometry import Polygon
    from shapely.validation import make_valid

    lons = [point[0] for outer, _ in rings for point in outer]
    lats = [point[1] for outer, _ in rings for point in outer]
    for _, inners in rings:
        for inner in inners:
            lons.extend(point[0] for point in inner)
            lats.extend(point[1] for point in inner)
    xs, ys = _project(theatre, lons, lats)

    offset = 0
    polygons = []
    for outer, inners in rings:
        outer_ring = [(float(xs[offset + i]), float(ys[offset + i]))
                      for i in range(len(outer))]
        offset += len(outer)
        inner_rings = []
        for inner in inners:
            inner_rings.append([(float(xs[offset + i]), float(ys[offset + i]))
                                for i in range(len(inner))])
            offset += len(inner)
        polygon = Polygon(outer_ring, [ring for ring in inner_rings if len(ring) >= 4])
        if not polygon.is_valid:
            polygon = make_valid(polygon)
        pieces = [polygon] if polygon.geom_type == "Polygon" else [
            piece for piece in getattr(polygon, "geoms", [])
            if piece.geom_type == "Polygon"]
        polygons.extend(piece for piece in pieces if piece.area > 0)
    if not polygons:
        return None
    return max(polygons, key=lambda piece: piece.area)


def _ccw_ring(polygon) -> tuple[tuple[float, float], ...]:
    """Exterior ring, counter-clockwise and without the closing point."""
    from shapely.geometry.polygon import orient

    ring = list(orient(polygon, 1.0).exterior.coords)
    if len(ring) > 1 and ring[0] == ring[-1]:
        ring = ring[:-1]
    return tuple((float(e), float(n)) for e, n in ring)


def manual_ring(theatre: Theatre, lat: float, lon: float, heading_deg: float,
                length_m: float, width_m: float) -> tuple[tuple[tuple[float, float], ...],
                                                           tuple[float, float]]:
    """Rectangle from lat/lon, heading (clockwise from north) and size."""
    east, north = _project(theatre, [lon], [lat])
    cx, cy = float(east[0]), float(north[0])
    # Heading is clockwise from north: a heading of 90° points east, which is
    # yaw 0 in the east/north plane used by the rest of the pipeline.
    yaw = math.radians(90.0 - heading_deg)
    c, s = math.cos(yaw), math.sin(yaw)
    half_length, half_width = length_m / 2.0, width_m / 2.0
    ring = []
    for along, across in ((-half_length, -half_width), (half_length, -half_width),
                          (half_length, half_width), (-half_length, half_width)):
        ring.append((cx + along * c - across * s, cy + along * s + across * c))
    return tuple(ring), (cx, cy)


def resolve_landmarks(theatre: Theatre, specs: list[LandmarkSpec],
                      pbfs) -> list[Landmark]:
    """Resolve every spec's footprint; fail loudly when an OSM area is absent."""
    wanted = {osm_area_id(spec.osm) for spec in specs if spec.source == "osm"}
    areas = read_landmark_areas(pbfs, wanted) if wanted else {}
    resolved = []
    for spec in specs:
        if spec.source == "manual":
            ring, centre = manual_ring(theatre, spec.lat, spec.lon,
                                       spec.heading_deg, spec.length_m, spec.width_m)
        else:
            area_id = osm_area_id(spec.osm)
            rings = areas.get(area_id)
            if not rings:
                raise SystemExit(
                    f"landmark {spec.id!r}: {spec.osm} (area {area_id}) not found in "
                    f"{[str(path) for path in pbf_paths(pbfs)]} — verify the id in the "
                    "pinned PBF; never guess")
            polygon = _polygon(rings, theatre)
            if polygon is None:
                raise SystemExit(f"landmark {spec.id!r}: {spec.osm} has no usable "
                                 "polygon ring")
            ring = _ccw_ring(polygon)
            centroid = polygon.centroid
            centre = (float(centroid.x), float(centroid.y))
        if len(ring) < 3:
            raise SystemExit(f"landmark {spec.id!r}: footprint has only "
                             f"{len(ring)} point(s)")
        resolved.append(Landmark(spec, ring, centre))
    return resolved


def landmark_entry(region_id: str, landmark: Landmark, cell: tuple[int, int]) -> dict:
    """One ``landmarks.json`` record in bundle format."""
    spec = landmark.spec
    entry = {
        "key": landmark_key(region_id, spec.id),
        "id": spec.id,
        "name": spec.name,
        "kind": spec.kind,
        "style": spec.style,
        "height_m": round(spec.height_m, 3),
        "replace_generic": spec.replace_generic,
        "ring": [[round(e, 3), round(n, 3)] for e, n in landmark.ring],
        "centre": [round(landmark.centre[0], 3), round(landmark.centre[1], 3)],
        "cell": [int(cell[0]), int(cell[1])],
    }
    if spec.chimneys is not None:
        entry["params"] = {"chimneys": spec.chimneys}
    return entry
