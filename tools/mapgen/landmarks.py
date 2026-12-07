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
                  "lighthouse", "works", "bridge_bascule", "dam", "tower",
                  "belfry", "bridge_arch", "pen")
# Arch bridge silhouettes (spec 0010 R07 follow-up): the deck hangs from the
# arch ("through") or the arch carries the deck from below ("deck").
_BRIDGE_ARCH_STYLES = ("", "through", "deck")
# Authored-model ground fitting (spec 0010 Belarus round 3). "max_skirt"
# samples the terrain under the footprint and seats the model's grade plane at
# the highest sample, then hangs an earth-coloured skirt from the footprint
# ring down to the terrain, so terrain relief cannot bury the rings of a long
# fortress footprint (Brest). Absent means the single-contact placement every
# other landmark uses, byte-identically.
_GROUND_FITS = ("max_skirt",)
# Belfry roof tops (spec 0010 R05 follow-up). A free-standing civic tower is a
# shaft with a belfry stage; the top is a spire (default), a pyramid, a flat
# parapet or a small baroque lantern.
_BELFRY_TOPS = ("spire", "pyramid", "flat", "lantern")
# Landmark keys never collide with OSM-derived ids (area id × 64 + part).
LANDMARK_KEY_BASE = 0xF000000000000000

_SLUG = re.compile(r"[a-z0-9-]+\Z")
_OSM_REF = re.compile(r"(node|way|relation)/([0-9]+)\Z")
_FIELDS = {"id", "name", "kind", "source", "osm", "lat", "lon", "heading_deg",
           "length_m", "width_m", "height_m", "west_towers_m", "crossing_m",
           "crossing_spire", "west_spire", "west_tower_side", "crossing_dome",
           "keep_m", "chimney_m", "shaft_m", "top", "spans", "towers",
           "towers_m", "style", "replace_generic", "chimneys", "upstream_deg",
           "roof_m", "bays", "water_deg", "model", "model_heading_deg",
           "ground_fit"}
# Optional tower fields only describe the assembly recipes that have towers.
_TOWER_KINDS = ("abbey", "cathedral", "church")
# Only the twin-front recipes have two west-façade towers to choose between.
_TWIN_KINDS = ("abbey", "cathedral")
_WEST_TOWER_SIDES = ("both", "south", "north")
# Per-kind recipe parameters that the schema limits to one landmark kind.
_UPSTREAM_KIND = "dam"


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
    upstream_deg: float | None = None
    west_towers_m: float | None = None
    crossing_m: float | None = None
    crossing_spire: bool | None = None
    west_spire: bool | None = None
    west_tower_side: str | None = None
    crossing_dome: bool | None = None
    keep_m: float | None = None
    chimney_m: float | None = None
    shaft_m: float | None = None
    top: str | None = None
    spans: int | None = None
    towers: int | None = None
    towers_m: float | None = None
    roof_m: float | None = None
    bays: int | None = None
    water_deg: float | None = None
    model: str | None = None
    model_heading_deg: float | None = None
    ground_fit: str | None = None


@dataclass(frozen=True)
class Landmark:
    """A landmark with its resolved local-metres footprint."""

    spec: LandmarkSpec
    ring: tuple[tuple[float, float], ...]      # counter-clockwise, not closed
    centre: tuple[float, float] = (0.0, 0.0)
    osm_kind: str | None = None                # node, way or relation
    osm_id: int | None = None
    linear: bool = False                       # linear way buffered to a ring


def default_landmarks_path(theatre_id: str) -> Path:
    return THEATRES / theatre_id / "landmarks.toml"


def landmark_key(region_id: str, slug: str) -> int:
    """Stable 64-bit key: high nibble 0xF, low 32 bits CRC-32 of ``region:slug``."""
    return LANDMARK_KEY_BASE | zlib.crc32(f"{region_id}:{slug}".encode("utf-8"))


def osm_object_ref(osm: str) -> tuple[str, int]:
    """Split an ``osm`` reference into (kind, id); node/way/relation only."""
    match = _OSM_REF.match(osm)
    if match is None:
        raise SystemExit(f"invalid OSM reference {osm!r} "
                         "(expected node/<n>, way/<n> or relation/<n>)")
    kind, number = match.groups()
    return kind, int(number)


def osm_area_id(osm: str) -> int:
    """osmium area id: way n → 2n, relation n → 2n + 1."""
    kind, number = osm_object_ref(osm)
    if kind == "node":
        raise SystemExit(f"OSM node {osm!r} has no area id (nodes are points)")
    return (number << 1) | (1 if kind == "relation" else 0)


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

    model = entry.get("model")
    if "model" in entry and (not isinstance(model, str) or not _SLUG.fullmatch(model)):
        raise SystemExit(f"{where}: 'model' must be a slug matching [a-z0-9-]+")
    # A pen may opt into an authored concrete shell: `kind = "pen"` stays the
    # procedural fallback (used when the GLB is missing), and a landmark
    # without `model` keeps the recipe and its bundle bytes exactly.  Arch
    # bridges and dams still reject the override (their decks are driven by
    # the procedural span/deck data).
    if model is not None and kind in ("bridge_arch", "dam"):
        raise SystemExit(f"{where}: 'model' does not support kind {kind!r}")
    if model is None and "model_heading_deg" in entry:
        raise SystemExit(f"{where}: 'model_heading_deg' requires 'model'")
    model_heading = _number(entry, "model_heading_deg", where, required=model is not None)
    if model_heading is not None and not 0 <= model_heading < 360:
        raise SystemExit(f"{where}: 'model_heading_deg' must be in [0, 360)")

    # Authored-model ground fitting (spec 0010 Belarus round 3). `ground_fit`
    # only describes authored models; absent keeps the single-contact placement.
    ground_fit = entry.get("ground_fit")
    if ground_fit is not None:
        if model is None:
            raise SystemExit(f"{where}: 'ground_fit' requires 'model'")
        if not isinstance(ground_fit, str) or ground_fit not in _GROUND_FITS:
            raise SystemExit(f"{where}: 'ground_fit' must be one of "
                             f"{', '.join(repr(value) for value in _GROUND_FITS)}, "
                             f"got {ground_fit!r}")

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

    # Per-landmark tower and crossing heights (spec 0009 step 13e). Absent keys
    # keep the recipe's derived values, so old bundles stay byte-identical.
    west_towers = _number(entry, "west_towers_m", where, required=False)
    crossing = _number(entry, "crossing_m", where, required=False)
    if west_towers is not None and west_towers < 0.0:
        raise SystemExit(f"{where}: 'west_towers_m' must be >= 0, got {west_towers!r}")
    if crossing is not None and crossing < 0.0:
        raise SystemExit(f"{where}: 'crossing_m' must be >= 0, got {crossing!r}")
    if (west_towers is not None or crossing is not None
            or "crossing_spire" in entry or "west_spire" in entry
            or "crossing_dome" in entry) and kind not in _TOWER_KINDS:
        raise SystemExit(f"{where}: 'west_towers_m', 'crossing_m', "
                         f"'crossing_spire', 'west_spire' and 'crossing_dome' "
                         f"only apply to kind {', '.join(_TOWER_KINDS)} (got {kind!r})")
    # A non-zero apex must rise above the nave ridge it is measured with.
    if west_towers is not None and west_towers != 0.0 and west_towers <= height:
        raise SystemExit(f"{where}: 'west_towers_m' {west_towers:g} must exceed "
                         f"'height_m' {height:g} when non-zero")
    if crossing is not None and crossing != 0.0 and crossing <= height:
        raise SystemExit(f"{where}: 'crossing_m' {crossing:g} must exceed "
                         f"'height_m' {height:g} when non-zero")
    crossing_spire = entry.get("crossing_spire")
    if crossing_spire is not None and not isinstance(crossing_spire, bool):
        raise SystemExit(f"{where}: 'crossing_spire' must be true or false, "
                         f"got {crossing_spire!r}")

    # West-tower silhouette (spec 0010 R03): `west_spire = false` is a flat top
    # with a 1.5 m parapet, and `west_tower_side` keeps one tower of a twin front.
    west_spire = entry.get("west_spire")
    if west_spire is not None and not isinstance(west_spire, bool):
        raise SystemExit(f"{where}: 'west_spire' must be true or false, "
                         f"got {west_spire!r}")
    west_tower_side = entry.get("west_tower_side")
    if west_tower_side is not None:
        if kind not in _TWIN_KINDS:
            raise SystemExit(f"{where}: 'west_tower_side' only applies to the "
                             f"twin-front kinds {', '.join(_TWIN_KINDS)} "
                             f"(got {kind!r})")
        if west_tower_side not in _WEST_TOWER_SIDES:
            raise SystemExit(f"{where}: 'west_tower_side' must be one of "
                             f"{', '.join(repr(s) for s in _WEST_TOWER_SIDES)}, "
                             f"got {west_tower_side!r}")

    # Crossing dome (spec 0010 R03): the dome replaces the crossing tower/spire,
    # and `crossing_m` is the lantern apex it must reach.
    crossing_dome = entry.get("crossing_dome")
    if crossing_dome is not None and not isinstance(crossing_dome, bool):
        raise SystemExit(f"{where}: 'crossing_dome' must be true or false, "
                         f"got {crossing_dome!r}")
    if crossing_dome is True and (crossing is None or crossing == 0.0):
        raise SystemExit(f"{where}: 'crossing_dome = true' needs a non-zero "
                         "'crossing_m' for the lantern apex")

    # Castle keep and works chimney apices (spec 0010 R04). The castle recipe's
    # derived keep is 1.8 × the curtain-wall height and the works recipe had no
    # chimneys outside `steelworks`; London needs both heights independently.
    keep = _number(entry, "keep_m", where, required=False)
    chimney = _number(entry, "chimney_m", where, required=False)
    if keep is not None:
        if kind != "castle":
            raise SystemExit(f"{where}: 'keep_m' only applies to kind 'castle' "
                             f"(got {kind!r})")
        if keep <= height:
            raise SystemExit(f"{where}: 'keep_m' {keep:g} must exceed "
                             f"'height_m' {height:g}")
    if chimney is not None:
        if kind != "works":
            raise SystemExit(f"{where}: 'chimney_m' only applies to kind 'works' "
                             f"(got {kind!r})")
        if chimneys is None or chimneys <= 0:
            raise SystemExit(f"{where}: 'chimney_m' needs 'chimneys' > 0")
        if chimney <= height:
            raise SystemExit(f"{where}: 'chimney_m' {chimney:g} must exceed "
                             f"'height_m' {height:g}")

    # Reservoir bearing for the dam recipe (spec 0009 step 14). Only a dam has an
    # upstream side; 0–360 degrees, clockwise from north (360 = 0).
    upstream = _number(entry, "upstream_deg", where, required=False)
    if upstream is not None:
        if kind != _UPSTREAM_KIND:
            raise SystemExit(f"{where}: 'upstream_deg' only applies to kind "
                             f"{_UPSTREAM_KIND!r} (got {kind!r})")
        if not 0.0 <= upstream <= 360.0:
            raise SystemExit(f"{where}: 'upstream_deg' must be within 0–360, "
                             f"got {upstream!r}")

    # Belfry recipe (spec 0010 R05 follow-up): `shaft_m` is the top of the
    # masonry below the roof/spire and `top` selects the crowning shape. A
    # belfry may also carry `width_m` on a closed footprint, which is the shaft
    # width (clamped 6–20 m by the kit), not a linear-way buffer.
    shaft = _number(entry, "shaft_m", where, required=False)
    top = entry.get("top")
    if shaft is not None:
        if kind != "belfry":
            raise SystemExit(f"{where}: 'shaft_m' only applies to kind 'belfry' "
                             f"(got {kind!r})")
        if shaft <= 0.0:
            raise SystemExit(f"{where}: 'shaft_m' must be > 0, got {shaft!r}")
        if shaft >= height:
            raise SystemExit(f"{where}: 'shaft_m' {shaft:g} must be below "
                             f"'height_m' {height:g}")
    if top is not None:
        if kind != "belfry":
            raise SystemExit(f"{where}: 'top' only applies to kind 'belfry' "
                             f"(got {kind!r})")
        if not isinstance(top, str) or top not in _BELFRY_TOPS:
            raise SystemExit(f"{where}: 'top' must be one of "
                             f"{', '.join(repr(value) for value in _BELFRY_TOPS)}, "
                             f"got {top!r}")

    # Arch bridge (spec 0010 R07 follow-up): `height_m` is the arch apex above
    # the deck for a through arch and the deck height above the arch springing
    # for a deck arch (see LandmarkKit.ArchBridge). `spans` divides the arch into
    # equal spans; `towers_m` adds a pair of masonry towers above the deck at
    # each end (Remagen's bridgehead towers).
    style_values = _BRIDGE_ARCH_STYLES if kind == "bridge_arch" else None
    if style_values is not None and style not in style_values:
        raise SystemExit(f"{where}: 'style' for kind 'bridge_arch' must be one of "
                         f"'through' or 'deck' (or absent for 'through'), got "
                         f"{style!r}")
    spans = entry.get("spans")
    if spans is not None:
        if kind != "bridge_arch":
            raise SystemExit(f"{where}: 'spans' only applies to kind 'bridge_arch' "
                             f"(got {kind!r})")
        if (isinstance(spans, bool) or not isinstance(spans, (int, float))
                or not math.isfinite(spans) or spans != int(spans) or spans < 1):
            raise SystemExit(f"{where}: 'spans' must be a whole number >= 1, "
                             f"got {spans!r}")
        spans = int(spans)
    towers = entry.get("towers")
    if towers is not None:
        if kind != "dam":
            raise SystemExit(f"{where}: 'towers' only applies to kind 'dam' "
                             f"(got {kind!r})")
        if (isinstance(towers, bool) or not isinstance(towers, (int, float))
                or not math.isfinite(towers) or towers != int(towers)
                or towers < 0):
            raise SystemExit(f"{where}: 'towers' must be a non-negative whole "
                             f"number, got {towers!r}")
        towers = int(towers)
    towers_m = _number(entry, "towers_m", where, required=False)
    if towers_m is not None:
        if kind not in ("dam", "bridge_arch"):
            raise SystemExit(f"{where}: 'towers_m' only applies to kind 'dam' or "
                             f"'bridge_arch' (got {kind!r})")
        if towers_m <= 0.0:
            raise SystemExit(f"{where}: 'towers_m' must be > 0, got {towers_m!r}")
        if kind == "dam" and (towers is None or towers <= 0):
            raise SystemExit(f"{where}: 'towers_m' needs 'towers' > 0 on a dam")

    # U-boat pen (spec 0010 R08 follow-up): a concrete shelter to `height_m`
    # with a thicker stepped roof band (`roof_m`, default 0.2 × height) and
    # `bays` dark openings on the water side (`water_deg`, optional bearing).
    roof = _number(entry, "roof_m", where, required=False)
    if roof is not None:
        if kind != "pen":
            raise SystemExit(f"{where}: 'roof_m' only applies to kind 'pen' "
                             f"(got {kind!r})")
        if roof <= 0.0:
            raise SystemExit(f"{where}: 'roof_m' must be > 0, got {roof!r}")
        if roof >= height:
            raise SystemExit(f"{where}: 'roof_m' {roof:g} must be below "
                             f"'height_m' {height:g}")
    bays = entry.get("bays")
    if bays is not None:
        if kind != "pen":
            raise SystemExit(f"{where}: 'bays' only applies to kind 'pen' "
                             f"(got {kind!r})")
        if (isinstance(bays, bool) or not isinstance(bays, (int, float))
                or not math.isfinite(bays) or bays != int(bays) or bays < 0):
            raise SystemExit(f"{where}: 'bays' must be a non-negative whole "
                             f"number, got {bays!r}")
        bays = int(bays)
    water = _number(entry, "water_deg", where, required=False)
    if water is not None:
        if kind != "pen":
            raise SystemExit(f"{where}: 'water_deg' only applies to kind 'pen' "
                             f"(got {kind!r})")
        if not 0.0 <= water <= 360.0:
            raise SystemExit(f"{where}: 'water_deg' must be within 0–360, "
                             f"got {water!r}")

    osm = None
    lat = lon = heading = length = width = None
    if source == "osm":
        osm = entry.get("osm")
        if not isinstance(osm, str) or _OSM_REF.match(osm) is None:
            raise SystemExit(f"{where}: source \"osm\" needs 'osm' = "
                             f"\"node/<n>\", \"way/<n>\" or \"relation/<n>\", "
                             f"got {osm!r}")
        extra = [key for key in ("lat", "lon") if key in entry]
        if extra:
            raise SystemExit(f"{where}: source \"osm\" must not set manual "
                             f"field(s) {', '.join(repr(k) for k in extra)} "
                             "(use 'osm' or 'manual', not both)")
        ref_kind, _ = osm_object_ref(osm)
        heading = _number(entry, "heading_deg", where, required=False)
        length = _number(entry, "length_m", where, required=False, positive=True)
        width = _number(entry, "width_m", where, required=False, positive=True)
        if ref_kind == "node":
            # A node is a point: the footprint is an explicit rectangle, exactly
            # like a manual entry (spec 0009 step 13c).
            heading = _number(entry, "heading_deg", where)
            length = _number(entry, "length_m", where, positive=True)
            width = _number(entry, "width_m", where, positive=True)
        elif heading is not None or length is not None:
            raise SystemExit(f"{where}: 'heading_deg' and 'length_m' only apply "
                             f"to source \"osm\" = \"node/<n>\" (a way's geometry "
                             f"supplies both)")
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
        chimneys=chimneys, upstream_deg=upstream, west_towers_m=west_towers,
        crossing_m=crossing, crossing_spire=crossing_spire,
        west_spire=west_spire, west_tower_side=west_tower_side,
        crossing_dome=crossing_dome, keep_m=keep, chimney_m=chimney,
        shaft_m=shaft, top=top, spans=spans, towers=towers, towers_m=towers_m,
        roof_m=roof, bays=bays, water_deg=water, model=model,
        model_heading_deg=model_heading, ground_fit=ground_fit)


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


def read_landmark_shapes(pbfs, node_ids: set[int], way_ids: set[int],
                         relation_ids: set[int]) -> tuple[dict, dict, dict]:
    """Read landmark nodes, raw way geometries and relation areas in one pass.

    Returns ``(nodes, ways, relations)``: node id → (lon, lat), way id →
    [(lon, lat), ...] (in OSM node order, so a closed way repeats its first
    point) and relation area id → the same ring structure the old area reader
    returned. Objects present in several overlapping extracts are taken from the
    first extract, matching ``build_structures.read_osm``.
    """
    if not node_ids and not way_ids and not relation_ids:
        return {}, {}, {}
    import osmium
    from osmium.filter import IdFilter

    nodes: dict[int, tuple[float, float]] = {}
    ways: dict[int, list] = {}
    relations: dict[int, list] = {}
    wanted = set(node_ids) | set(way_ids)
    if relation_ids:
        # The area assembler filters relation candidates by their OSM id, so
        # accept both object ids and area ids; the output filter keeps the
        # assembled area.
        wanted |= relation_ids | {area_id >> 1 for area_id in relation_ids}
    for pbf in pbf_paths(pbfs):
        if (len(nodes) == len(node_ids) and len(ways) == len(way_ids)
                and len(relations) == len(relation_ids)):
            break
        processor = osmium.FileProcessor(str(pbf)).with_locations()
        if relation_ids:
            processor = processor.with_areas(
                IdFilter(relation_ids | {area_id >> 1 for area_id in relation_ids}))
        processor = processor.with_filter(IdFilter(wanted))
        for obj in processor:
            if obj.is_node():
                if obj.id in node_ids and obj.id not in nodes:
                    nodes[obj.id] = (obj.location.lon, obj.location.lat)
            elif obj.is_way():
                if obj.id in way_ids and obj.id not in ways:
                    try:
                        ways[obj.id] = [(node.lon, node.lat) for node in obj.nodes]
                    except osmium.InvalidLocationError:
                        continue
            elif obj.is_area():
                if obj.id not in relation_ids or obj.id in relations:
                    continue
                rings = []
                for outer in obj.outer_rings():
                    rings.append(([(node.lon, node.lat) for node in outer],
                                  [[(node.lon, node.lat) for node in inner]
                                   for inner in obj.inner_rings(outer)]))
                relations[obj.id] = rings
    return nodes, ways, relations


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


def _projected_polygon(points, theatre: Theatre):
    """Largest valid local-metres polygon from one lon/lat ring, or None."""
    from shapely.geometry import Polygon
    from shapely.validation import make_valid

    xs, ys = _project(theatre, [point[0] for point in points],
                      [point[1] for point in points])
    ring = [(float(x), float(y)) for x, y in zip(xs, ys)]
    if len(ring) > 1 and ring[0] == ring[-1]:
        ring = ring[:-1]
    if len(ring) < 3:
        return None
    polygon = Polygon(ring)
    if not polygon.is_valid:
        polygon = make_valid(polygon)
    pieces = [polygon] if polygon.geom_type == "Polygon" else [
        piece for piece in getattr(polygon, "geoms", [])
        if piece.geom_type == "Polygon"]
    pieces = [piece for piece in pieces if piece.area > 0]
    return max(pieces, key=lambda piece: piece.area) if pieces else None


def shape_ring(theatre: Theatre, spec: LandmarkSpec, points, *, closed: bool
               ) -> tuple[tuple[tuple[float, float], ...],
                          tuple[float, float], bool]:
    """Footprint ring and centre of one OSM node/way reference.

    A closed way is a polygon. A linear way (for example a bridge deck) is the
    way buffered by ``width_m / 2`` with flat caps, so the landmark still
    produces a valid area for suppression, placement and the kit. ``points``
    are ``(lon, lat)`` pairs; a node contributes its single coordinate and is
    handled by the caller with the explicit heading/length/width rectangle.
    """
    from shapely.geometry import LineString
    from shapely.geometry.polygon import orient

    if closed:
        # A belfry's width_m is a recipe parameter (shaft width), not a linear
        # buffer; every other closed-way use rejects the linear-way fields.
        allowed = {"width_m"} if spec.kind == "belfry" else set()
        unused = [key for key in ("width_m", "heading_deg", "length_m")
                  if key not in allowed and getattr(spec, key) is not None]
        if unused:
            raise SystemExit(
                f"landmark {spec.id!r}: {spec.osm} is a closed way; "
                f"{', '.join(unused)} only apply to nodes or linear ways")
        polygon = _projected_polygon(points, theatre)
        if polygon is None:
            raise SystemExit(f"landmark {spec.id!r}: {spec.osm} has no usable "
                             "polygon ring")
        linear = False
    else:
        if spec.width_m is None:
            raise SystemExit(
                f"landmark {spec.id!r}: {spec.osm} is a linear way; "
                "'width_m' is required (the ring is the way buffered by "
                "width_m / 2)")
        xs, ys = _project(theatre, [point[0] for point in points],
                          [point[1] for point in points])
        line = LineString([(float(x), float(y)) for x, y in zip(xs, ys)])
        if line.length < 1.0:
            raise SystemExit(f"landmark {spec.id!r}: {spec.osm} is shorter "
                             "than 1 m")
        polygon = line.buffer(spec.width_m / 2.0, cap_style="flat",
                              join_style="mitre")
        if not polygon.is_valid:
            from shapely.validation import make_valid
            polygon = make_valid(polygon)
        if polygon.geom_type != "Polygon":
            raise SystemExit(f"landmark {spec.id!r}: {spec.osm} buffer is not "
                             "a single polygon")
        linear = True
    polygon = orient(polygon, 1.0)
    centre = (float(polygon.centroid.x), float(polygon.centroid.y))
    return _ccw_ring(polygon), centre, linear


def resolve_landmarks(theatre: Theatre, specs: list[LandmarkSpec],
                      pbfs) -> list[Landmark]:
    """Resolve every spec's footprint; fail loudly when an OSM object is absent."""
    node_ids: set[int] = set()
    way_ids: set[int] = set()
    relation_ids: set[int] = set()
    for spec in specs:
        if spec.source != "osm":
            continue
        ref_kind, ref_id = osm_object_ref(spec.osm)
        if ref_kind == "node":
            node_ids.add(ref_id)
        elif ref_kind == "way":
            way_ids.add(ref_id)
        else:
            relation_ids.add(osm_area_id(spec.osm))
    nodes, ways, relations = read_landmark_shapes(
        pbfs, node_ids, way_ids, relation_ids)

    resolved = []
    for spec in specs:
        osm_kind = osm_id = None
        linear = False
        if spec.source == "manual":
            ring, centre = manual_ring(theatre, spec.lat, spec.lon,
                                       spec.heading_deg, spec.length_m, spec.width_m)
        else:
            osm_kind, osm_id = osm_object_ref(spec.osm)
            if osm_kind == "node":
                location = nodes.get(osm_id)
                if location is None:
                    raise SystemExit(
                        f"landmark {spec.id!r}: {spec.osm} not found in "
                        f"{[str(path) for path in pbf_paths(pbfs)]} — verify the "
                        "id in the pinned PBF; never guess")
                ring, centre = manual_ring(
                    theatre, location[1], location[0], spec.heading_deg,
                    spec.length_m, spec.width_m)
            elif osm_kind == "way":
                points = ways.get(osm_id)
                if not points:
                    raise SystemExit(
                        f"landmark {spec.id!r}: {spec.osm} not found in "
                        f"{[str(path) for path in pbf_paths(pbfs)]} — verify the "
                        "id in the pinned PBF; never guess")
                closed = len(points) >= 4 and points[0] == points[-1]
                ring, centre, linear = shape_ring(theatre, spec, points,
                                                  closed=closed)
            else:
                area_id = osm_area_id(spec.osm)
                rings = relations.get(area_id)
                if not rings:
                    raise SystemExit(
                        f"landmark {spec.id!r}: {spec.osm} (area {area_id}) not "
                        f"found in {[str(path) for path in pbf_paths(pbfs)]} — "
                        "verify the id in the pinned PBF; never guess")
                polygon = _polygon(rings, theatre)
                if polygon is None:
                    raise SystemExit(f"landmark {spec.id!r}: {spec.osm} has no "
                                     "usable polygon ring")
                ring = _ccw_ring(polygon)
                centroid = polygon.centroid
                centre = (float(centroid.x), float(centroid.y))
        if len(ring) < 3:
            raise SystemExit(f"landmark {spec.id!r}: footprint has only "
                             f"{len(ring)} point(s)")
        resolved.append(Landmark(spec, ring, centre, osm_kind, osm_id, linear))
    return resolved


def landmark_bridge_ways(landmarks: list[Landmark]) -> list[int]:
    """OSM way ids of linear bridge landmarks (their bridge line is suppressed)."""
    return sorted({landmark.osm_id for landmark in landmarks
                   if landmark.spec.kind in ("bridge_bascule", "bridge_arch")
                   and landmark.linear and landmark.osm_kind == "way"
                   and landmark.osm_id is not None})


def model_placement(landmark: Landmark) -> dict:
    """Fit the unit plan to the ring's oriented envelope; heading chooses the +X edge."""
    from shapely.geometry import Polygon

    angle = math.radians(landmark.spec.model_heading_deg)
    hint = (math.sin(angle), math.cos(angle))
    envelope = Polygon(landmark.ring).minimum_rotated_rectangle
    points = list(envelope.exterior.coords)
    directions = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(points, points[1:])]
    axes = [(x / math.hypot(x, y), y / math.hypot(x, y)) for x, y in directions]
    east, north = max(axes, key=lambda a: a[0] * hint[0] + a[1] * hint[1])
    x = [east * e + north * n for e, n in points]
    y = [-north * e + east * n for e, n in points]
    centre = envelope.centroid
    return {
        "id": landmark.spec.model,
        "heading_deg": round(math.degrees(math.atan2(east, north)), 4) % 360,
        "size_m": [round(max(x) - min(x), 3), round(max(y) - min(y), 3)],
        "offset_m": [round(centre.x - landmark.centre[0], 3),
                     round(centre.y - landmark.centre[1], 3)],
    }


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
    if spec.model is not None:
        entry["model"] = model_placement(landmark)
    # Authored-model ground fitting (spec 0010 Belarus round 3): only emitted
    # when the toml opts in, so every other landmark keeps its old bytes.
    if spec.ground_fit is not None:
        entry["ground_fit"] = spec.ground_fit
    # Optional per-landmark tower heights (spec 0009 step 13e). Only present
    # keys are emitted, so landmarks without them keep their old bytes.
    if spec.west_towers_m is not None:
        entry["west_towers_m"] = round(spec.west_towers_m, 3)
    if spec.crossing_m is not None:
        entry["crossing_m"] = round(spec.crossing_m, 3)
    if spec.crossing_spire is not None:
        entry["crossing_spire"] = spec.crossing_spire
    if spec.west_spire is not None:
        entry["west_spire"] = spec.west_spire
    if spec.west_tower_side is not None:
        entry["west_tower_side"] = spec.west_tower_side
    if spec.crossing_dome is not None:
        entry["crossing_dome"] = spec.crossing_dome
    if spec.keep_m is not None:
        entry["keep_m"] = round(spec.keep_m, 3)
    if spec.chimney_m is not None:
        entry["chimney_m"] = round(spec.chimney_m, 3)
    # Belfry recipe parameters (spec 0010 R05 follow-up). `width_m` is emitted
    # only for a belfry so every other kind keeps its old bytes.
    if spec.kind == "belfry" and spec.width_m is not None:
        entry["width_m"] = round(spec.width_m, 3)
    if spec.shaft_m is not None:
        entry["shaft_m"] = round(spec.shaft_m, 3)
    if spec.top is not None:
        entry["top"] = spec.top
    # Arch bridge towers and dam crest towers (spec 0010 R07 follow-up). Only
    # present keys are emitted, so older landmarks keep their old bytes.
    if spec.towers_m is not None:
        entry["towers_m"] = round(spec.towers_m, 3)
    params = {}
    if spec.chimneys is not None:
        params["chimneys"] = spec.chimneys
    if spec.upstream_deg is not None:
        params["upstream_deg"] = round(spec.upstream_deg, 3)
    if spec.spans is not None:
        params["spans"] = spec.spans
    if spec.towers is not None:
        params["towers"] = spec.towers
    # U-boat pen (spec 0010 R08 follow-up): only present keys are emitted, so
    # a landmark without them keeps its old bytes.
    if spec.roof_m is not None:
        params["roof_m"] = round(spec.roof_m, 3)
    if spec.bays is not None:
        params["bays"] = spec.bays
    if spec.water_deg is not None:
        params["water_deg"] = round(spec.water_deg, 3)
    if params:
        entry["params"] = params
    return entry
