"""Diagnose one region's era rules on named boxes, without building a bundle.

Every region task used to write its own throwaway diagnosis script, and the
numbers drifted from the build (a 350 m core radius in the script against 250 m
in the config). This tool decides real footprints with the build's own code
path — ``build_structures.build_footprints`` and ``apply_era``, the ownership
rule, the landmark suppression, GHSL/settlement/density and every opt-in era
table — twice per box: once with the region's era and once with a *baseline*
era, so tuning a rule takes seconds instead of a 1–4 h build (spec 0010 P4).

Input is the region's tile cache (``~/.cache/iron-skies/tiles/<id>/``), i.e. the
buckets ``build_structures.build_tiled`` writes in pass 1, read through the same
codec and cache key. A missing or stale cache (a changed PBF pin, bounds, read
margin, ownership, bucket format, generator code or bridge sidecar) runs that
bucket pass once, exactly as the build would; there is no separate PBF reader.
Nothing is written to a bundle: only the bucket cache is touched, and only when
it is stale.

Usage:
    python3 tools/mapgen/diagnose_rules.py --theatre rhine-ruhr-1944 \\
        --box 51.025,6.895,chorweiler --box 50.938,6.958,altstadt:control

See ``--help`` for the baseline definition, the opt-in keys it strips, the
output columns, the control gate and the JSON schema.

Data: © OpenStreetMap contributors (ODbL 1.0); GHSL © European Union, CC BY 4.0.
"""

from __future__ import annotations

import argparse
import copy
import io
import json
import math
import os
import sys
import time
import tomllib
import zipfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_structures as bs  # noqa: E402
import network as net  # noqa: E402
import structures_common as sc  # noqa: E402
from fetch_structure_sources import ghsl_paths, osm_paths  # noqa: E402
from landmarks import (  # noqa: E402
    default_landmarks_path, load_landmarks, resolve_landmarks,
)

GENERATOR = "tools/mapgen/diagnose_rules.py 1"

CONTROL_SUFFIX = ":control"
DEFAULT_SIZE_M = 2000.0
DEFAULT_CONTROL_TOLERANCE = 0.5      # percent

# The default baseline is the region's era with the opt-in `[drop.*]` and
# `[bridges]` tables it added removed: every such table the reference era
# (era/normandy.toml, spec 0009) does not define, plus the bridge-structure
# drop list it does define and every later region extends (R03, R06, R07). Each
# key is read by the build with a `.get()`/`in` test whose absent case is
# documented as "off" (playbook §5.3–§5.5), so stripping the key is what the
# region looked like before the table existed — the "before → after" number a
# region row records. `tests/python/test_diagnose_rules.py` keeps the list
# honest: every era key path a region adds must be under one of these prefixes
# or under ``EXTRA_OPT_IN_KEYS``.
OPT_IN_KEYS = (
    "drop.new_towns",
    "drop.post_war_estates",
    "drop.post_war_airports",
    "drop.post_war_heritage",
    "drop.osm_ways",
    "drop.osm_relations",
    "drop.historic",
    "drop.building",
    "drop.tomb",
    "drop.historic_civilization",
    "drop.man_made",
    "drop.floating",
    "drop.levels_core",
    "drop.water_1944",
    "drop.reclaimed_land",
    "drop.landuse_keep_name_contains",
    "bridges.keep",
    "bridges.drop",
    "bridges.drop_structures",
)

# Also opt-in in the code, but not part of the default baseline: the two modern
# building tables are part of the generic 1944 filter (the reference era has
# them), and the keep/settlement-class keys change *classification* rather than
# dropping a class of objects. Stripping them by default made every R07 control
# move (`[ghsl.built_density]` raises the density cap, `[drop.modern_slabs]`
# removes 11 long bars at Zollverein), which is not what a control is for.
# `--baseline-strip all` strips these too, or name them individually.
EXTRA_OPT_IN_KEYS = (
    "drop.modern_slabs",
    "drop.modern_halls",
    "keep.military",
    "keep.osm_ids",
    "ghsl.built_density",
    "ghsl.settlement_radius_names",
    "ghsl.keep_tags",
    "ghsl.keep_building",
    "ghsl.keep_name_contains",
    "fill",
    "heights",
)

OPT_IN_HELP = {
    "drop.new_towns": "post-war new towns and their street grid",
    "drop.post_war_estates": "overspill estates and their street grid",
    "drop.post_war_airports": "airports that did not exist in 1944",
    "drop.post_war_heritage": "modern listed buildings inside a circle",
    "drop.osm_ways": "specific diagnosed post-war buildings listed by OSM way id",
    "drop.osm_relations": "specific diagnosed post-war buildings listed by OSM relation id",
    "drop.historic": "opt-in historic tag values dropped before [keep] (archaeological ruins)",
    "drop.building": "opt-in building class values dropped before [keep] (unauthored pyramids/temples/ruins)",
    "drop.tomb": "opt-in tomb tag values dropped before [keep] (unauthored pyramids)",
    "drop.historic_civilization": "opt-in ancient civilization tag values dropped before [keep]",
    "drop.man_made": "opt-in man_made tag values dropped before [keep] (ships, piers)",
    "drop.floating": "opt-in drop of floating structures mapped as buildings",
    "drop.levels_core": "a higher storey cap in one city's core",
    "drop.water_1944": "land that was water in June 1944",
    "drop.reclaimed_land": "post-war reclaimed land (circles)",
    "drop.landuse_keep_name_contains": "named period works inside retail/commercial landuse",
    "heights": "ground-up low-eave pyramid safeguard for pyramidal tombs",
    "bridges.keep": "same-site pre-war bridges listed by way id",
    "bridges.drop": "undated post-war crossings listed by way id",
    "bridges.drop_structures": "bridge technologies with no 1944 precedent",
    "drop.modern_slabs": "post-war slab/tower bars outside the historic core",
    "drop.modern_halls": "large single-storey business-park halls",
    "keep.military": "military keep list (U-boat bunkers)",
    "keep.osm_ids": "pinned OSM ids for untagged period buildings",
    "ghsl.built_density": "settlement class from 1975 built-up density",
    "ghsl.settlement_radius_names": "per-name settlement radius override",
    "ghsl.keep_tags": "tag escape from the 1975 mask (aeroway)",
    "ghsl.keep_building": "building-class escape from the 1975 mask (hangar)",
    "ghsl.keep_name_contains": "name escape from the 1975 mask (works)",
    "fill": "procedural housing (not part of the mapped-footprint comparison)",
}

# Tags worth showing in a --detail row; the whole dict would drown the line.
DETAIL_TAGS = ("building", "building:levels", "height", "start_date",
               "historic", "heritage", "man_made", "landuse", "amenity",
               "military", "aeroway", "railway", "highway", "roof:shape",
               "name")


# ---------------------------------------------------------------------------
# Boxes and their cells
# ---------------------------------------------------------------------------

@dataclass
class Box:
    """One named square, in WGS84 for the CLI and local metres for decisions."""

    name: str
    lat: float
    lon: float
    control: bool = False
    east: float = 0.0
    north: float = 0.0

    def rect(self, size: float) -> tuple[float, float, float, float]:
        half = size / 2.0
        return (self.east - half, self.north - half,
                self.east + half, self.north + half)


def parse_box(spec: str) -> Box:
    """``lat,lon,name[:control]`` → Box (the name may contain commas)."""
    parts = spec.split(",")
    if len(parts) < 3:
        raise SystemExit(f"--box {spec!r}: expected lat,lon,name[:control]")
    try:
        lat, lon = float(parts[0]), float(parts[1])
    except ValueError:
        raise SystemExit(f"--box {spec!r}: lat and lon must be numbers") from None
    name = ",".join(parts[2:]).strip()
    if not name:
        raise SystemExit(f"--box {spec!r}: no name")
    control = name.endswith(CONTROL_SUFFIX)
    if control:
        name = name[: -len(CONTROL_SUFFIX)].strip()
        if not name:
            raise SystemExit(f"--box {spec!r}: no name before {CONTROL_SUFFIX}")
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        raise SystemExit(f"--box {spec!r}: {lat},{lon} is not a WGS84 lat/lon")
    return Box(name=name, lat=lat, lon=lon, control=control)


def project_boxes(theatre: sc.Theatre, boxes: list[Box]) -> None:
    """Fill each box's local-metre centre (shared UTM 30N frame, playbook §3.1)."""
    if not boxes:
        return
    xs, ys = bs.project(theatre, np.asarray([box.lon for box in boxes]),
                        np.asarray([box.lat for box in boxes]))
    for box, east, north in zip(boxes, xs.tolist(), ys.tolist()):
        box.east = float(east)
        box.north = float(north)


def cells_of_box(box: Box, size: float, cell: float) -> list[tuple[int, int]]:
    """The 2 km cells the box touches (west/south inclusive, east/north exclusive)."""
    w, s, e, n = box.rect(size)
    x0, x1 = math.floor(w / cell), math.ceil(e / cell) - 1
    y0, y1 = math.floor(s / cell), math.ceil(n / cell) - 1
    return [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]


def cell_rect(cell: tuple[int, int], size: float,
              margin: float) -> tuple[float, float, float, float]:
    """The cell's rectangle expanded by ``margin`` (the build's decision margin)."""
    w, s = cell[0] * size - margin, cell[1] * size - margin
    return (w, s, w + size + 2.0 * margin, s + size + 2.0 * margin)


# ---------------------------------------------------------------------------
# Era rules: the current file, and the baseline derived from it
# ---------------------------------------------------------------------------

def load_era_spec(value: str | None, default_name: str) -> tuple[dict, str, Path]:
    """Load an era by name (``era/<name>.toml``) or path (``--era``).

    A path lets a candidate rule be tried without editing the repo file; its
    content is what the decisions use. It never affects the bucket cache: the
    build bakes the era into the tiles, not the buckets.
    """
    if value is None:
        name, path = default_name, sc.ERA_ROOT / f"{default_name}.toml"
    else:
        candidate = Path(value)
        if candidate.is_file():
            name, path = candidate.stem, candidate
        else:
            name, path = value, sc.ERA_ROOT / f"{value}.toml"
    if not path.is_file():
        raise SystemExit(f"era rules {path} missing")
    era = tomllib.loads(path.read_text())
    for key in ("keep", "drop", "ghsl", "density"):
        if key not in era:
            raise SystemExit(f"{path}: not an era file (missing [{key}])")
    return era, name, path


def strip_keys(era: dict, keys) -> dict:
    """A deep copy of ``era`` without the dotted ``keys`` (absent = off)."""
    stripped = copy.deepcopy(era)
    for key in keys:
        *parents, leaf = key.split(".")
        table = stripped
        for parent in parents:
            table = table.get(parent) if isinstance(table, dict) else None
            if table is None:
                break
        else:
            if isinstance(table, dict):
                table.pop(leaf, None)
    return stripped


def strip_opt_in(era: dict, extra_keys=()) -> tuple[dict, tuple[str, ...]]:
    """The baseline era: ``era`` minus every opt-in table (``OPT_IN_KEYS``)."""
    keys = tuple(dict.fromkeys([*OPT_IN_KEYS, *extra_keys]))
    return strip_keys(era, keys), keys


def present_keys(era: dict, keys) -> tuple[str, ...]:
    """The subset of ``keys`` this era actually defines (for the report)."""
    found = []
    for key in keys:
        *parents, leaf = key.split(".")
        table = era
        for parent in parents:
            table = table.get(parent) if isinstance(table, dict) else None
            if table is None:
                break
        else:
            if isinstance(table, dict) and leaf in table:
                found.append(key)
    return tuple(found)


# ---------------------------------------------------------------------------
# Tile cache: the build's bucket pass and its key
# ---------------------------------------------------------------------------

def bucket_cache_key(theatre: sc.Theatre, cache: Path, *,
                     ghsl_files, sample_height, landmarks_file: Path,
                     regions) -> dict:
    """The bucket marker key of ``build_tiled`` (spec 0010 P4 follow-up).

    Mirrors ``build_tiled``'s dict — pinned PBF hashes, region bounds, read
    margin, ownership (registry value hash incl. the ``.poly`` digests), bucket
    format, the bridge sidecar and the semantic code hash — so this tool reuses
    a bucket pass the build accepts and re-runs a stale one. The era file is
    deliberately absent: the build bakes the era into tiles, not buckets, so a
    rule edit (or ``--era``) must never re-read the PBF.
    ``tests/python/test_diagnose_rules.py`` pins this against a real build.
    The ``_``-prefixed fields are the tile-level hashes the build computes from
    the same inputs; they are kept here so the marker check can report which
    input differs, and are not part of ``buckets.done``.
    """
    bridge_path = cache / "bridge-metadata.bin"
    era_name = theatre.config.get("era", "normandy")
    return {
        "pbfs": [entry.get("sha256")
                 for entry in theatre.read_lock().get("osm", [])],
        "bounds": list(theatre.local_bounds()),
        "readMarginM": sc.read_margin_m,
        "code": bs.code_hash(),
        "ownership": bs.value_hash([(region.id, list(region.bounds_m),
                                     region.ownership, region.poly_sha)
                                    for region in regions]),
        "bucketFormat": bs.BUCKET_FORMAT_VERSION,
        "bridges": (bs.sha256_file(bridge_path)
                    if bridge_path.is_file() else None),
        "_config": bs.file_hash(theatre.lock_path.with_name("structures.toml")),
        "_era": bs.file_hash(sc.ERA_ROOT / f"{era_name}.toml"),
        "_landmarks": bs.file_hash(landmarks_file),
        "_ghsl": bs.value_hash(sorted(bs.file_hash(Path(path))
                                      for path in ghsl_files)),
        "_heights": bs.value_hash(sample_height.describe()
                                  if hasattr(sample_height, "describe")
                                  else "custom"),
    }


BUCKET_KEY_FIELDS = ("pbfs", "bounds", "readMarginM", "code", "ownership",
                     "bucketFormat", "bridges")


def bucket_marker_key(key: dict) -> dict:
    """Only the fields ``build_tiled`` stores in ``buckets.done``."""
    return {name: key[name] for name in BUCKET_KEY_FIELDS}


def ensure_buckets(theatre: sc.Theatre, tiles, cache: Path, *,
                   key: dict, max_rss_gib: float,
                   osm_file=None) -> tuple[bool, int]:
    """Reuse the tile buckets, or run pass 1 exactly as ``build_tiled`` does.

    Returns ``(reused, bytes)``. A stale key or a missing bucket re-runs the
    streaming bucket pass (the only place a PBF is read here), rewrites the
    bridge sidecar and the ``buckets.done`` marker, and appends the same
    ``build-log.jsonl`` line the build writes. ``osm_file`` is the fixture hook
    ``build()`` has; production reads the pinned PBFs.
    """
    cache.mkdir(parents=True, exist_ok=True)
    bucket_paths = {tile: cache / f"{tile[0]}_{tile[1]}.bucket" for tile in tiles}
    stored = bs.read_marker(cache / "buckets.done")
    reusable = (stored is not None
                and stored.get("key") == bucket_marker_key(key)
                and all(path.is_file() for path in bucket_paths.values()))
    if reusable:
        return True, sum(path.stat().st_size for path in bucket_paths.values())

    start = time.time()
    stats = bs._bucket_stream(theatre,
                              osm_paths(theatre) if osm_file is None else osm_file,
                              cache, tiles, int(max_rss_gib * 1_073_741_824))
    bridge_path = cache / "bridge-metadata.bin"
    bs.write_bridge_metadata(bridge_path, stats.pop("bridge_areas", []),
                             stats.pop("bridge_way_dates", {}))
    stored = bucket_marker_key({**key, "bridges": bs.sha256_file(bridge_path)})
    bs.write_marker(cache / "buckets.done",
                    {"version": 1, "key": stored,
                     "tiles": [list(tile) for tile in tiles]})
    bucket_bytes = sum(path.stat().st_size for path in bucket_paths.values())
    bs.append_build_log(cache, "bucket", "built", time.time() - start,
                        byte_count=bucket_bytes,
                        extra={"phase": "bucket", **stats})
    return False, bucket_bytes


# ---------------------------------------------------------------------------
# A windowed read of the buckets (the build's codec, numpy prefilter)
# ---------------------------------------------------------------------------

def _object_boxes(object_offsets, ring_offsets, xy):
    """Per-object bounding box from the columnar rings (object i = rings i..i+1)."""
    if len(object_offsets) <= 1 or len(ring_offsets) <= 1 or len(xy) == 0:
        return None
    starts = np.clip(np.asarray(ring_offsets[:-1], dtype=np.int64),
                     0, len(xy) - 1)
    low = np.minimum.reduceat(xy, starts, axis=0)
    high = np.maximum.reduceat(xy, starts, axis=0)
    objects = np.clip(np.asarray(object_offsets[:-1], dtype=np.int64),
                      0, len(low) - 1)
    return (np.minimum.reduceat(low, objects, axis=0),
            np.maximum.reduceat(high, objects, axis=0))


def _hit_mask(low, high, windows) -> np.ndarray:
    """Objects whose bounding box intersects any ``(w, s, e, n)`` window."""
    hit = np.zeros(len(low), dtype=bool)
    for w, s, e, n in windows:
        hit |= ((low[:, 0] <= e) & (high[:, 0] >= w)
                & (low[:, 1] <= n) & (high[:, 1] >= s))
    return hit


def _rings(ring_offsets, xy, first: int, count: int):
    rings = []
    for index in range(first, first + count):
        start, stop = int(ring_offsets[index]), int(ring_offsets[index + 1])
        rings.append([(float(x), float(y)) for x, y in xy[start:stop]])
    return rings


def _selected(arrays, prefix: str, windows):
    """Indices of one columnar category whose object box hits any window."""
    boxes = _object_boxes(arrays[f"{prefix}_obj"], arrays[f"{prefix}_ring"],
                          arrays[f"{prefix}_xy"])
    if boxes is None:
        return None
    indices = np.nonzero(_hit_mask(boxes[0], boxes[1], windows))[0]
    return indices if indices.size else None


def read_bucket_windows(path: Path, windows) -> dict:
    """The bucket's objects near ``windows``; same payload as ``read_bucket``.

    Decoding a whole 64 km bucket costs ~30 s and several GiB for one box, so
    each chunk's columnar rings are filtered by object bounding box *before*
    the Python objects are built. The chunk layout, tag encoding and ring order
    are ``build_structures``'s own (``encode_bucket_chunk``); equality with
    ``build_structures.read_bucket`` is a unit test. Landuse polygons and ways
    are kept when their bounding box intersects a window, which is a superset
    of every polygon containing a point in the window and of every line whose
    length midpoint lies in it, so no decision input is lost.
    """
    payload = {"buildings": [], "landuse": [], "places": [], "ways": []}
    with zipfile.ZipFile(path) as archive:
        for name in sorted(archive.namelist()):
            with np.load(io.BytesIO(archive.read(name)),
                         allow_pickle=False) as arrays:
                # Hoist every member: NpzFile.__getitem__ decompresses the whole
                # member again, so `arrays[key][index]` inside a loop is O(n^2).
                (b_src, b_id, b_tag, b_tags) = (arrays["b_src"], arrays["b_id"],
                                                arrays["b_tag"], arrays["b_tags"])
                b_obj, b_ring, b_xy = (arrays["b_obj"], arrays["b_ring"],
                                       arrays["b_xy"])
                (l_kind, l_kinds) = arrays["l_kind"], arrays["l_kinds"]
                l_obj, l_ring, l_xy = (arrays["l_obj"], arrays["l_ring"],
                                       arrays["l_xy"])
                p_kind, p_kinds = arrays["p_kind"], arrays["p_kinds"]
                p_lon, p_lat = arrays["p_lon"], arrays["p_lat"]
                p_name, p_names = arrays["p_name"], arrays["p_names"]
                (w_src, w_tile, w_id) = (arrays["w_src"], arrays["w_tile"],
                                         arrays["w_id"])
                w_tag, w_tags = arrays["w_tag"], arrays["w_tags"]
                w_obj, w_ring, w_xy = (arrays["w_obj"], arrays["w_ring"],
                                       arrays["w_xy"])

                payload["places"].extend(
                    (str(p_kinds[int(kind)]), float(lon), float(lat),
                     str(p_names[int(pname)]))
                    for kind, lon, lat, pname in zip(p_kind, p_lon, p_lat, p_name))

                picked = _selected(arrays, "b", windows)
                if picked is not None:
                    for index in picked.tolist():
                        rings = _rings(b_ring, b_xy, int(b_obj[index]),
                                       int(b_obj[index + 1]) - int(b_obj[index]))
                        payload["buildings"].append((
                            int(b_src[index]), int(b_id[index]),
                            json.loads(str(b_tags[int(b_tag[index])])),
                            rings[0], rings[1:]))

                picked = _selected(arrays, "l", windows)
                if picked is not None:
                    for index in picked.tolist():
                        rings = _rings(l_ring, l_xy, int(l_obj[index]),
                                       int(l_obj[index + 1]) - int(l_obj[index]))
                        payload["landuse"].append((
                            str(l_kinds[int(l_kind[index])]), rings[0], rings[1:]))

                picked = _selected(arrays, "w", windows)
                if picked is not None:
                    for index in picked.tolist():
                        rings = _rings(w_ring, w_xy, int(w_obj[index]),
                                       int(w_obj[index + 1]) - int(w_obj[index]))
                        payload["ways"].append((
                            int(w_src[index]),
                            (int(w_tile[index][0]), int(w_tile[index][1])),
                            int(w_id[index]),
                            json.loads(str(w_tags[int(w_tag[index])])),
                            rings[0]))
    return payload


# ---------------------------------------------------------------------------
# The build's per-tile footprint decision, on a windowed payload
# ---------------------------------------------------------------------------

def footprint_decisions(theatre: sc.Theatre, tile: tuple[int, int], payload: dict,
                        era: dict, regions, sample_height, ghsl_files,
                        landmark_rings) -> tuple[list, list]:
    """``build_tile``'s footprint half: (owned footprints, kept footprints).

    This is the same sequence ``build_tile`` runs (build_structures.py,
    "Pass 2"): region-filtered footprints with GHSL, settlement, landuse, water
    and neighbours; the per-object ownership filter; the tile's owned
    footprints (by output cell); the decision context including the
    ``TILE_DECISION_MARGIN_M`` ring; ``apply_era`` over that context; and the
    kept ones inside the tile. The payload is a subset of the tile's bucket,
    which is safe because every decision input — the footprint's own tags and
    polygon, its 100 m density cell, its 60 m neighbour count, its landuse,
    settlement and nearest city/town node — lies inside the requested cells
    plus that margin. Parity with a real ``build_tile`` is a unit test.
    """
    footprints = bs.build_footprints(theatre, payload["buildings"],
                                     payload["landuse"], payload["places"],
                                     ghsl_files, era, sample_height)
    if theatre.ownership == "extracts":
        footprints = bs.owned_footprints(footprints, theatre, regions)
    size = theatre.cell_size
    owned = [fp for fp in footprints
             if bs.grid_tile("cell", *bs.output_cell(fp, size), theatre) == tile]
    owned_indices = {fp.source_index for fp in owned}
    west, south, east, north = bs.tile_bounds(tile)
    margin = bs.TILE_DECISION_MARGIN_M
    context = [fp for fp in footprints
               if fp.source_index in owned_indices
               or (west - margin <= fp.polygon.centroid.x < east + margin
                   and south - margin <= fp.polygon.centroid.y < north + margin)]
    kept_all, _reasons, _reason_first, _suppressed = bs.apply_era(
        context, era, landmark_rings)
    kept_indices = {fp.source_index for fp in kept_all}
    return owned, [fp for fp in kept_all
                   if fp.source_index in owned_indices
                   and fp.source_index in kept_indices]


def decision_map(owned, kept) -> dict[int, str]:
    """``footprint id → final reason``; a landmark-suppressed one reads "landmark"."""
    kept_ids = {fp.id for fp in kept}
    reasons = {}
    for fp in owned:
        if fp.id in kept_ids or not fp.reason.startswith("keep"):
            reasons[fp.id] = fp.reason
        else:
            reasons[fp.id] = "landmark"    # kept by [keep], then suppressed
    return reasons


def kept_reason(reason: str) -> bool:
    """True when a decision reason means "kept" (the build's ``keep:...`` form)."""
    return reason.startswith("keep")


# ---------------------------------------------------------------------------
# Per-box tallies
# ---------------------------------------------------------------------------

def box_tally(box: Box, size: float, owned, reasons: dict[int, str]) -> dict:
    """footprints/kept/drops for one box (membership: the output centroid)."""
    w, s, e, n = box.rect(size)
    members = []
    for fp in owned:
        centre = bs.output_polygon(fp).centroid
        if w <= centre.x < e and s <= centre.y < n:
            members.append(fp)
    drops: Counter = Counter()
    kept = 0
    for fp in members:
        reason = reasons[fp.id]
        if kept_reason(reason):
            kept += 1
        else:
            drops[reason] += 1
    return {"footprints": len(members), "kept": kept, "drops": drops,
            "members": members}


def detail_rows(changed: list, limit: int) -> list[dict]:
    """The ``limit`` largest footprints whose keep/drop decision changed."""
    ordered = sorted(changed, key=lambda item: (-item[0].polygon.area, item[0].id))
    rows = []
    for fp, before, after in ordered[:limit]:
        box = bs.oriented_box(bs.output_polygon(fp))
        tags = fp.tags
        levels = bs.parse_metres(tags.get("building:levels"))
        height = bs.parse_metres(tags.get("height"))
        kind, osm_id = bs.footprint_osm_source(fp.id)
        rows.append({
            "osmArea": fp.id >> 3,
            "osmSource": f"{kind}/{osm_id}",
            "ring": fp.id & 7,
            "footprintId": fp.id,
            "areaM2": round(fp.polygon.area, 1),
            "obb": {"lengthM": round(box.length, 1),
                    "widthM": round(box.width, 1),
                    "yawDeg": round(math.degrees(box.yaw), 1)},
            "levels": None if levels is None else _number(levels),
            "heightM": None if height is None else _number(height),
            "building": tags.get("building"),
            "tags": {key: tags[key] for key in DETAIL_TAGS if key in tags},
            "ghsl": round(fp.ghsl, 3),
            "settlement": fp.settlement,
            "core": {"kind": fp.core_kind, "name": fp.core_name,
                     "distanceM": (None if math.isinf(fp.core_distance)
                                   else round(fp.core_distance, 1))},
            "landuse": list(fp.landuse_kinds),
            "neighbours": fp.neighbours,
            "before": before,
            "after": after,
        })
    return rows


def _number(value: float):
    return int(value) if float(value).is_integer() else round(value, 2)


def network_tally(box: Box, ways, results, size: float) -> dict:
    """Bridge/street lines whose length midpoint lies in the box, by rule."""
    w, s, e, n = box.rect(size)
    tally = {"ways": 0, "kept": 0, "dropped": Counter(),
             "streetDrops": Counter(), "bridges": Counter(),
             "bridgesDropped": Counter(), "landmarkBridges": 0}
    for way, result in zip(ways, results):
        mx, my = net.line_midpoint(way.points)
        if not (w <= mx < e and s <= my < n):
            continue
        tally["ways"] += 1
        if result.street_site is not None:
            tally["streetDrops"][result.street_site] += 1
        if result.landmark_bridge is not None:
            tally["landmarkBridges"] += 1
            continue
        if result.kind is None:
            tally["dropped"][result.reason] += 1
            if (way.tags.get("bridge") not in (None, "no")
                    and (result.reason.startswith("bridge")
                         or result.reason == "start_date")):
                # The bridge-era rules only: a footbridge dropped because
                # footways are not drawn is not a bridge-drop decision.
                tally["bridgesDropped"][result.reason] += 1
            continue
        if result.kept:
            tally["kept"] += 1
            if result.bridge is not None:
                tally["bridges"][result.bridge] += 1
    return tally


def merge_network(total: dict, part: dict) -> dict:
    merged = {key: (Counter(value) if isinstance(value, Counter) else value)
              for key, value in total.items()}
    merged["ways"] += part["ways"]
    merged["kept"] += part["kept"]
    merged["landmarkBridges"] += part["landmarkBridges"]
    for key in ("dropped", "streetDrops", "bridges", "bridgesDropped"):
        merged[key].update(part[key])
    return merged


# ---------------------------------------------------------------------------
# Bundle agreement (what the built cells contain)
# ---------------------------------------------------------------------------

def load_bundle_cells(bundle: Path) -> dict:
    """``(x, y) → manifest entry`` for a built bundle's 2 km cells."""
    manifest_path = bundle / "manifest.json"
    if not manifest_path.is_file():
        raise SystemExit(f"{manifest_path}: no bundle manifest "
                         "(--verify-bundle needs a built bundle)")
    manifest = json.loads(manifest_path.read_text())
    return {(entry["x"], entry["y"]): entry for entry in manifest["cells"]}


def bundle_cell_ids(bundle: Path, entries: dict, cell: tuple[int, int]) -> set[int]:
    """Distinct mapped footprint IDs a built cell contains."""
    entry = entries.get(cell)
    if entry is None:
        return set()
    _x, _y, records, meshes, _lines = sc.decode_cell_full(
        (bundle / entry["file"]).read_bytes())
    return {item.id >> 3 for item in [*records, *meshes]
            if not item.flags & sc.FLAG_PROCEDURAL}


# ---------------------------------------------------------------------------
# The main diagnosis
# ---------------------------------------------------------------------------

def diagnose(theatre: sc.Theatre, boxes: list[Box], *,
             size: float = DEFAULT_SIZE_M,
             era_value: str | None = None,
             baseline_value: str | None = None,
             osm_file=None,
             extra_strip=(),
             detail: int = 0,
             control_tolerance: float = DEFAULT_CONTROL_TOLERANCE,
             tile_cache: Path | None = None,
             network: bool = True,
             verify_bundle: Path | None = None,
             ghsl_files: list[Path] | None = None,
             sample_height=None,
             registry: list[str] | None = None,
             landmarks_file: Path | None = None,
             max_rss_gib: float = bs.DEFAULT_MAX_RSS_GIB) -> dict:
    """Decide every box twice and return the report dict.

    ``osm_file``/``ghsl_files``/``sample_height``/``registry``/``landmarks_file``
    are test hooks like ``build_structures.build``'s; production uses the pinned
    inputs of the theatre (``osm_file`` only feeds the landmark shapes: the
    bucketing input is always the pinned PBFs). ``size`` is the box edge in
    metres, ``detail`` the number of changed footprints per box to explain, and
    ``verify_bundle`` an optional built bundle whose cells must agree with the
    "after" decisions.
    """
    started = time.time()
    timings: Counter = Counter()
    names = [box.name for box in boxes]
    if len(set(names)) != len(names):
        raise SystemExit(f"duplicate box name(s) in {names}; names key the report")
    if registry is None:
        registry = sc.load_registry(theatre.registry_path)
    if theatre.id in registry:
        registry = list(registry[:registry.index(theatre.id) + 1])
    regions = bs.region_entries(theatre, registry)
    if ghsl_files is None:
        ghsl_files = ghsl_paths(theatre)
    if sample_height is None:
        sample_height = bs.height_sampler(theatre)
    if landmarks_file is None:
        landmarks_file = default_landmarks_path(theatre.id)
    cache = (tile_cache if tile_cache is not None
             else bs.TILE_CACHE_ROOT / theatre.id)
    project_boxes(theatre, boxes)
    for box in boxes:
        west, south, east, north = theatre.local_bounds()
        if not (west <= box.east < east and south <= box.north < north):
            raise SystemExit(
                f"box {box.name}: {box.lat},{box.lon} projects to "
                f"{box.east:.0f},{box.north:.0f} m, outside the region bounds "
                f"{tuple(theatre.local_bounds())}")

    # --- era rules: the current era and the baseline ----------------------
    era, era_label, era_path = load_era_spec(era_value,
                                             theatre.config.get("era", "normandy"))
    era_digest = bs.value_hash(era)
    bs.prepare_era_sites(era, theatre)
    if baseline_value is not None and baseline_value.lower() == "none":
        baseline = None
        baseline_label, baseline_path, stripped = "", "", ()
    elif baseline_value is not None:
        baseline, baseline_label, baseline_path = load_era_spec(
            baseline_value, theatre.config.get("era", "normandy"))
        stripped = ()
        bs.prepare_era_sites(baseline, theatre)
    else:
        baseline, stripped = strip_opt_in(era, extra_strip)
        baseline_label, baseline_path = "", ""
        bs.prepare_era_sites(baseline, theatre)
    baseline_keys = present_keys(era, stripped) if baseline is not None else ()
    baseline_digest = bs.value_hash(baseline) if baseline is not None else None
    from structure_fill import settings as fill_settings

    if fill := fill_settings(era, theatre.config):
        era["_fill"] = fill

    # --- landmarks: the same suppression rings the build applies ----------
    t = time.time()
    specs = load_landmarks(Path(landmarks_file))
    shapes = osm_paths(theatre) if osm_file is None else osm_file
    landmarks = (resolve_landmarks(theatre, specs, shapes) if specs else [])
    landmark_rings = bs._landmark_rings(landmarks)
    landmark_bridge_ids = frozenset(bs.landmark_bridge_ways(landmarks))
    bridge_rings = bs._bridge_rings(landmarks)
    timings["landmarks"] = time.time() - t

    # --- buckets: reuse the build's cache, or run its pass 1 --------------
    tiles = bs.region_tiles(theatre.local_bounds())
    key = bucket_cache_key(theatre, cache, ghsl_files=ghsl_files,
                           sample_height=sample_height,
                           landmarks_file=Path(landmarks_file), regions=regions)
    t = time.time()
    reused, bucket_bytes = ensure_buckets(theatre, tiles, cache, key=key,
                                          max_rss_gib=max_rss_gib,
                                          osm_file=osm_file)
    timings["buckets"] = time.time() - t
    bridge_areas, bridge_way_dates = bs.read_bridge_metadata(
        cache / "bridge-metadata.bin")

    # --- which tiles and cells each box needs -----------------------------
    plan: dict[tuple[int, int], dict] = {}
    box_cells: dict[str, list[tuple[int, int]]] = {}
    for box in boxes:
        cells = []
        for cell in cells_of_box(box, size, theatre.cell_size):
            tile = bs.grid_tile("cell", *cell, theatre)
            if tile not in tiles:
                continue
            cells.append(cell)
            entry = plan.setdefault(tile, {"boxes": [], "windows": []})
            if box not in entry["boxes"]:
                entry["boxes"].append(box)
            entry["windows"].append(cell_rect(cell, theatre.cell_size,
                                              bs.TILE_DECISION_MARGIN_M))
        box_cells[box.name] = sorted(set(cells))

    # --- decide every tile's boxes, in both eras --------------------------
    tallies = {box.name: {"before": {"footprints": 0, "kept": 0,
                                     "drops": Counter()},
                          "after": {"footprints": 0, "kept": 0,
                                    "drops": Counter()},
                          "network": {"ways": 0, "kept": 0, "dropped": Counter(),
                                      "streetDrops": Counter(),
                                      "bridges": Counter(),
                                      "bridgesDropped": Counter(),
                                      "landmarkBridges": 0}}
               for box in boxes}
    changed: dict[str, list] = {box.name: [] for box in boxes}
    cell_kept: dict[tuple[int, int], set[int]] = {}
    peak_rss = 0.0
    for tile in sorted(plan):
        entry = plan[tile]
        t = time.time()
        payload = read_bucket_windows(cache / f"{tile[0]}_{tile[1]}.bucket",
                                      entry["windows"])
        owned, kept = footprint_decisions(
            theatre, tile, payload, era, regions, sample_height, ghsl_files,
            landmark_rings)
        reasons_after = decision_map(owned, kept)
        cell_footprints = {}
        for fp in owned:
            cell_footprints.setdefault(bs.output_cell(fp, theatre.cell_size),
                                       []).append(fp)
        for cell, footprints in cell_footprints.items():
            cell_kept[cell] = {fp.id for fp in footprints
                               if kept_reason(reasons_after[fp.id])}

        if baseline is not None:
            owned_b, kept_b = footprint_decisions(
                theatre, tile, payload, baseline, regions, sample_height,
                ghsl_files, landmark_rings)
            reasons_before = decision_map(owned_b, kept_b)
            fp_by_id = {fp.id: fp for fp in owned_b}
        else:
            reasons_before, fp_by_id = reasons_after, {fp.id: fp for fp in owned}

        # The network summary is current-era only: the street and bridge drops
        # it reports are exactly the opt-in tables the baseline strips.
        way_results = None
        if network and payload["ways"]:
            tile_ways = [net.Way(way_id, tags, points)
                         for _index, _stats_tile, way_id, tags, points
                         in payload["ways"]]
            if theatre.ownership == "extracts":
                tile_ways = bs.owned_ways(tile_ways, theatre, regions)
                owned_ids = {way.id for way in tile_ways}
                payload["ways"] = [item for item in payload["ways"]
                                   if item[2] in owned_ids]
            net.inherit_bridge_dates(
                tile_ways, bridge_areas, bridge_way_dates,
                era.get("bridges", {}).get("drop_structures", ()))
            suppressed = set(landmark_bridge_ids) | bs.landmark_ring_bridge_ways(
                tile_ways, bridge_rings)
            way_results = [(way, net.process_way(theatre, era, way,
                                                sample_height, suppressed))
                           for way in tile_ways]

        for box in entry["boxes"]:
            tally = tallies[box.name]
            after = box_tally(box, size, owned, reasons_after)
            tally["after"]["footprints"] += after["footprints"]
            tally["after"]["kept"] += after["kept"]
            tally["after"]["drops"].update(after["drops"])
            if baseline is not None:
                before = box_tally(
                    box, size,
                    [fp_by_id[fp.id] for fp in after["members"]
                     if fp.id in fp_by_id],
                    reasons_before)
                tally["before"]["footprints"] += before["footprints"]
                tally["before"]["kept"] += before["kept"]
                tally["before"]["drops"].update(before["drops"])
                for fp in after["members"]:
                    if fp.id not in fp_by_id:
                        continue
                    if (kept_reason(reasons_before[fp.id])
                            != kept_reason(reasons_after[fp.id])):
                        # The current era's footprint carries the attributes a
                        # detail row shows; only the reasons come from its pass.
                        changed[box.name].append(
                            (fp, reasons_before[fp.id], reasons_after[fp.id]))
            if way_results is not None:
                tally["network"] = merge_network(
                    tally["network"],
                    network_tally(box, [way for way, _r in way_results],
                                  [result for _w, result in way_results], size))
        timings["decisions"] += time.time() - t
        peak_rss = max(peak_rss, bs.peak_rss_mb())
        del payload, owned, kept

    # --- the report -------------------------------------------------------
    results = []
    for box in boxes:
        tally = tallies[box.name]
        result = {
            "name": box.name,
            "lat": box.lat,
            "lon": box.lon,
            "centre": [round(box.east, 1), round(box.north, 1)],
            "control": box.control,
            "cells": [list(cell) for cell in box_cells[box.name]],
            "footprints": tally["after"]["footprints"],
            "keptAfter": tally["after"]["kept"],
            "dropsAfter": dict(sorted(tally["after"]["drops"].items(),
                                      key=lambda item: (-item[1], item[0]))),
        }
        if baseline is not None:
            result["footprintsBefore"] = tally["before"]["footprints"]
            result["keptBefore"] = tally["before"]["kept"]
            result["delta"] = result["keptAfter"] - result["keptBefore"]
            result["percent"] = _percent(result["keptBefore"],
                                         result["keptAfter"])
            result["dropsBefore"] = dict(sorted(
                tally["before"]["drops"].items(),
                key=lambda item: (-item[1], item[0])))
        else:
            result["footprintsBefore"] = None
            result["keptBefore"] = None
            result["delta"] = None
            result["percent"] = None
            result["dropsBefore"] = {}
        if tally["network"]["ways"]:
            result["network"] = {
                "ways": tally["network"]["ways"],
                "kept": tally["network"]["kept"],
                "dropped": dict(sorted(tally["network"]["dropped"].items(),
                                       key=lambda item: (-item[1], item[0]))),
                "streetDrops": dict(sorted(
                    tally["network"]["streetDrops"].items(),
                    key=lambda item: (-item[1], item[0]))),
                "bridgesDropped": dict(sorted(
                    tally["network"]["bridgesDropped"].items(),
                    key=lambda item: (-item[1], item[0]))),
                "bridges": dict(sorted(tally["network"]["bridges"].items())),
                "landmarkBridges": tally["network"]["landmarkBridges"],
            }
        if detail:
            result["changed"] = detail_rows(changed[box.name], detail)
        results.append(result)

    if verify_bundle is not None:
        t = time.time()
        entries = load_bundle_cells(Path(verify_bundle))
        for result in results:
            cells = {}
            for cell in (tuple(item) for item in result["cells"]):
                tool = cell_kept.get(cell, set())
                built = bundle_cell_ids(Path(verify_bundle), entries, cell)
                cells["%d,%d" % cell] = {
                    "tool": len(tool), "bundle": len(built),
                    "toolOnly": len(tool - built),
                    "bundleOnly": len(built - tool)}
            result["verify"] = cells
        timings["verify"] = time.time() - t

    controls = [result for result in results if result["control"]]
    failed = [result for result in controls
              if result["percent"] is not None
              and abs(result["percent"]) > control_tolerance]
    report = {
        "generator": GENERATOR,
        "theatre": theatre.id,
        "era": {"label": era_label, "path": str(era_path), "digest": era_digest},
        "baseline": None if baseline is None else {
            "label": baseline_label or "current minus opt-in tables",
            "path": str(baseline_path) if baseline_path else None,
            "digest": baseline_digest,
            "stripped": list(baseline_keys),
        },
        "sizeMeters": size,
        "controlTolerancePercent": control_tolerance,
        "buckets": {"reused": reused, "tiles": len(tiles),
                    "bytes": bucket_bytes, "cache": str(cache)},
        "boxes": results,
        "controls": {"count": len(controls),
                     "tolerancePercent": control_tolerance,
                     "failed": [result["name"] for result in failed]},
        "seconds": round(time.time() - started, 1),
        "timings": {name: round(value, 1) for name, value in timings.items()},
        "peakRssMb": round(peak_rss, 0),
        "exit": 1 if failed else 0,
    }
    return report


def _percent(before: int, after: int) -> float | None:
    """Relative change in percent; ``None`` when both are zero."""
    if before == 0:
        return None if after == 0 else 100.0
    return round((after - before) / before * 100.0, 1)


# ---------------------------------------------------------------------------
# Text output
# ---------------------------------------------------------------------------

RED = "\x1b[31m"
BOLD = "\x1b[1m"
RESET = "\x1b[0m"


def _use_colour() -> bool:
    return sys.stdout.isatty() and "NO_COLOR" not in os.environ


def _row(values, widths) -> str:
    return "  ".join(value.ljust(width) if index < len(widths) - 1
                     else value.rjust(width)
                     for index, (value, width) in enumerate(zip(values, widths)))


def print_report(report: dict, *, colour: bool | None = None) -> None:
    """One line per box, the control verdict, then the detail rows."""
    if colour is None:
        colour = _use_colour()
    red = (lambda text: f"{RED}{text}{RESET}") if colour else (lambda text: text)
    bold = (lambda text: f"{BOLD}{text}{RESET}") if colour else (lambda text: text)

    buckets = report["buckets"]
    print(f"{bold('Theatre')}  {report['theatre']}   "
          f"era {report['era']['label']} ({report['era']['path']})")
    if report["baseline"] is None:
        print(f"{bold('Baseline')} none")
    else:
        baseline = report["baseline"]
        if baseline["path"]:
            print(f"{bold('Baseline')} {baseline['label']} ({baseline['path']})")
        else:
            print(f"{bold('Baseline')} {baseline['label']}: "
                  f"{len(baseline['stripped'])} of {len(OPT_IN_KEYS)} opt-in "
                  f"key(s) present and removed — "
                  + ", ".join(baseline["stripped"]))
    print(f"{bold('Boxes')}    {len(report['boxes'])} of "
          f"{report['sizeMeters']:,.0f} m   "
          f"{bold('buckets')} {'reused' if buckets['reused'] else 'rebuilt'}: "
          f"{buckets['tiles']} tile(s), {buckets['bytes'] / 1_048_576:,.1f} MiB "
          f"({buckets['cache']})")
    print()

    widths = (26, 18, 11, 10, 10, 8)
    print(_row(("box", "lat,lon", "footprints", "before", "after", "delta %"),
               widths) + "   drops after")
    for result in report["boxes"]:
        name = result["name"] + (CONTROL_SUFFIX if result["control"] else "")
        before = ("" if result["keptBefore"] is None
                  else f"{result['keptBefore']:,}")
        percent = ("" if result["percent"] is None
                   else f"{result['percent']:+.1f}")
        drops = ", ".join(f"{reason} {count:,}"
                          for reason, count in
                          list(result["dropsAfter"].items())[:6])
        line = _row((name, f"{result['lat']:.3f},{result['lon']:.3f}",
                     f"{result['footprints']:,}", before,
                     f"{result['keptAfter']:,}", percent), widths)
        marker = ""
        if result["control"] and result["percent"] is not None \
                and abs(result["percent"]) > report["controls"]["tolerancePercent"]:
            marker = "  " + red("above tolerance")
        print(f"{line}   {drops}{marker}")

    if report["controls"]["count"]:
        controls = report["controls"]
        if controls["failed"]:
            print()
            print(red(f"control gate: FAIL — {len(controls['failed'])} of "
                      f"{controls['count']} control(s) moved more than "
                      f"{controls['tolerancePercent']:g} %: "
                      + ", ".join(controls["failed"])))
        else:
            print(f"\ncontrol gate: ok — {controls['count']} control(s) within "
                  f"{controls['tolerancePercent']:g} %")

    network_rows = []
    for result in report["boxes"]:
        stats = result.get("network") or {}
        streets = stats.get("streetDrops") or {}
        bridges = stats.get("bridgesDropped") or {}
        if not streets and not bridges:
            continue
        network_rows.append((result["name"],
                             f"{stats['kept']:,} of {stats['ways']:,} kept",
                             ", ".join(f"{site} {count:,}"
                                       for site, count in streets.items()) or "—",
                             ", ".join(f"{rule} {count:,}"
                                       for rule, count in bridges.items()) or "—"))
    if network_rows:
        print()
        print(bold("network") + "  (ways whose length midpoint is in the box)")
        for name, kept, streets, bridges in network_rows:
            print(f"  {name.ljust(26)} {kept.rjust(18)}   "
                  f"streets dropped {streets}   bridges dropped {bridges}")

    for result in report["boxes"]:
        rows = result.get("changed") or []
        if not rows:
            continue
        print()
        delta = "" if result["delta"] is None else f" of {result['delta']:+,} kept"
        print(f"{bold('detail')} {result['name']} — {len(rows)} largest changed "
              f"footprint(s){delta}")
        for row in rows:
            obb = row["obb"]
            levels = "" if row["levels"] is None else f"  levels {row['levels']}"
            height = "" if row["heightM"] is None else f"  height {row['heightM']} m"
            core = row["core"]
            where = (f"  core {core['name'] or core['kind'] or '—'}"
                     f" {core['distanceM']} m" if core["distanceM"] is not None
                     else "")
            source = f" ({row['osmSource']})" if row.get("osmSource") else ""
            print(f"  osm area {row['osmArea']}{source} ring {row['ring']}  "
                  f"{row['areaM2']:,.0f} m²  "
                  f"{obb['lengthM']:.1f} × {obb['widthM']:.1f} m "
                  f"yaw {obb['yawDeg']:.0f}°{levels}{height}")
            print(f"    {row['tags']}")
            print(f"    ghsl {row['ghsl']:.2f}  {row['settlement']}"
                  f"  landuse {','.join(row['landuse']) or '—'}"
                  f"  neighbours {row['neighbours']}{where}")
            print(f"    before {row['before']} → after {row['after']}")

    verified = [result for result in report["boxes"] if "verify" in result]
    if verified:
        issues = []
        for result in verified:
            for cell, counts in result["verify"].items():
                if counts["toolOnly"] or counts["bundleOnly"]:
                    issues.append(f"{result['name']} cell {cell}: "
                                  f"tool {counts['tool']} vs bundle "
                                  f"{counts['bundle']}")
        cells = sum(len(result["verify"]) for result in verified)
        if issues:
            print()
            print(red(f"bundle check: FAIL — {len(issues)} of {cells} cell(s) "
                      "disagree with the built bundle"))
            for issue in issues[:20]:
                print(f"  {issue}")
        else:
            print(f"\nbundle check: ok — {cells} cell(s) agree with the built "
                  "bundle (record and mesh ids)")

    timings = ", ".join(f"{name} {value:g} s"
                        for name, value in report["timings"].items())
    print(f"\ntiming: {report['seconds']:g} s total ({timings}); "
          f"peak RSS {report['peakRssMb']:,.0f} MiB")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

EPILOG = """\
boxes
  --box LAT,LON,NAME[:control] may repeat. The box is a square of --size-m
  centred on LAT,LON (WGS84, same UTM 30N frame as the build). A footprint
  belongs to the box when its *output* centroid — the simplified-polygon
  centroid that keys its 2 km cell — lies inside; a way when its length
  midpoint does. A name ending in ":control" marks a box whose kept count must
  not move: it is printed red and makes the run exit 1 when it changes by more
  than --control-tolerance percent. Every footprint in a box is first a
  candidate; "kept" is the build's kept count after the era rules.

baseline (default)
  The baseline era is the current era with these opt-in [drop.*]/[bridges]
  tables removed. Each is read by the build with an absent-means-off test, so
  stripping it reproduces the output before the table existed — the region's
  "before → after" kept count:
""" + "".join(f"    {key:<32} {OPT_IN_HELP[key]}\n" for key in OPT_IN_KEYS) + """\
  Also opt-in in the code, but kept in the default baseline because they are
  part of the generic 1944 filter or change classification rather than dropping
  a class of objects (strip them with --baseline-strip all, or by name):
""" + "".join(f"    {key:<32} {OPT_IN_HELP[key]}\n" for key in EXTRA_OPT_IN_KEYS) + """\
  --baseline-strip KEY[,KEY]|all strips extra dotted keys from the default
  baseline; --baseline NAME|PATH uses another era file as the baseline
  instead; --baseline none reports the current era only. --era NAME|PATH
  replaces the current era, so a candidate rule file can be tried without
  editing the repo.

output
  Per box: footprints in the box, kept with the baseline, kept with the current
  era, the delta and percent, and the drop reasons after (counted in the box,
  "landmark" for a [keep] footprint suppressed by a replace_generic landmark).
  With --detail N the N largest changed footprints (by area) are listed with
  their OSM area id and ring, OBB, levels, height, GHSL, settlement, core,
  landuse, neighbour count and the before → after decision reason. The network
  summary (default on, --no-network to skip) counts the ways whose midpoint is
  in the box and what happened to them, including the per-site post-war street
  drops and the bridge decks dropped by the bridge-era rules (a footbridge
  dropped because footways are not drawn is not counted). --verify-bundle [DIR] decodes the built
  bundle's cells (default: the theatre's bundle) and checks the "after" kept
  count of every cell in the boxes against the record and mesh ids it holds
  ("toolOnly"/"bundleOnly" in the JSON count the footprints they disagree on,
  and either makes the run exit 1).

json
  --json FILE writes {generator, theatre, era{label,path,digest},
  baseline{label,path,digest,stripped}|null, sizeMeters, controlTolerancePercent,
  buckets{reused,tiles,bytes,cache}, boxes[{name,lat,lon,centre,control,cells,
  footprints,keptBefore,keptAfter,delta,percent,dropsBefore,dropsAfter,
  network{ways,kept,dropped,streetDrops,bridgesDropped,bridges,
  landmarkBridges},verify{cells{tool,bundle,toolOnly,bundleOnly}}, changed[]}],
  controls{count,tolerancePercent,failed}, seconds, timings, peakRssMb, exit} —
  deterministic for fixed inputs, so a brief can diff it.

exit status
  0 ok (no control moved, or no controls); 1 a control moved by more than
  --control-tolerance percent, or a bundle check missed; 2 usage/input error.

examples
  # the 18 R07 boxes of the spec 0010 diagnosis, one candidate rule file
  python3 tools/mapgen/diagnose_rules.py --theatre rhine-ruhr-1944 \\
      --box 51.025,6.895,chorweiler --era /tmp/candidate.toml --json r07.json

  # after a build: prove the tool agrees with the cells it wrote
  python3 tools/mapgen/diagnose_rules.py --theatre rhine-ruhr-1944 \\
      --box 50.938,6.958,altstadt:control --verify-bundle
"""


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=EPILOG)
    parser.add_argument("--theatre", required=True,
                        help="region id from theatres/structures-regions.toml "
                             "(e.g. rhine-ruhr-1944)")
    parser.add_argument("--box", action="append", default=[],
                        metavar="LAT,LON,NAME[:CONTROL]",
                        help="a --size-m square around LAT,LON; :control gates "
                             "the run on its change (repeatable)")
    parser.add_argument("--size-m", type=float, default=DEFAULT_SIZE_M,
                        help=f"box edge in metres (default {DEFAULT_SIZE_M:g})")
    parser.add_argument("--era", metavar="NAME|PATH", default=None,
                        help="era rules to diagnose (default: the region's "
                             "[era] key); a path tries a candidate file")
    parser.add_argument("--baseline", metavar="NONE|NAME|PATH", default=None,
                        help="baseline era (default: the current era minus "
                             "the [drop.*]/[bridges] tables it opted into; "
                             "'none' skips the comparison)")
    parser.add_argument("--baseline-strip", action="append", default=[],
                        metavar="KEY[,KEY]",
                        help="extra dotted era keys to strip from the default "
                             "baseline (e.g. drop.modern_slabs), or 'all' for "
                             "the five listed below the default set")
    parser.add_argument("--detail", type=int, default=0, metavar="N",
                        help="list the N largest changed footprints per box")
    parser.add_argument("--control-tolerance", type=float,
                        default=DEFAULT_CONTROL_TOLERANCE, metavar="PERCENT",
                        help="control gate in percent "
                             f"(default {DEFAULT_CONTROL_TOLERANCE:g})")
    parser.add_argument("--json", type=Path, default=None, metavar="FILE",
                        help="write the full report as JSON")
    parser.add_argument("--tile-cache", type=Path, default=None, metavar="DIR",
                        help="bucket directory (default ~/.cache/iron-skies/"
                             "tiles/<id>)")
    parser.add_argument("--no-network", action="store_true",
                        help="skip the per-box road/rail/bridge summary")
    parser.add_argument("--verify-bundle", nargs="?", const="", default=None,
                        metavar="DIR",
                        help="check the after counts against a built bundle "
                             "(default: the theatre's bundle)")
    parser.add_argument("--max-rss-gib", type=float,
                        default=bs.DEFAULT_MAX_RSS_GIB,
                        help="memory cap for a bucket pass "
                             f"(default {bs.DEFAULT_MAX_RSS_GIB:g})")
    args = parser.parse_args(argv)

    boxes = [parse_box(spec) for spec in args.box]
    if not boxes:
        parser.error("at least one --box is required")
    if args.size_m <= 0:
        parser.error("--size-m must be positive")
    if args.detail < 0:
        parser.error("--detail must not be negative")
    if args.control_tolerance < 0:
        parser.error("--control-tolerance must not be negative")
    extra_strip = ()
    for value in args.baseline_strip:
        for key in value.split(","):
            key = key.strip()
            if not key:
                continue
            extra_strip += (EXTRA_OPT_IN_KEYS if key == "all" else (key,))

    theatre = sc.load_theatre(args.theatre)
    verify = None
    if args.verify_bundle is not None:
        verify = (Path(args.verify_bundle) if args.verify_bundle
                  else theatre.output_dir())
    report = diagnose(theatre, boxes, size=args.size_m, era_value=args.era,
                      baseline_value=args.baseline, extra_strip=extra_strip,
                      detail=args.detail,
                      control_tolerance=args.control_tolerance,
                      tile_cache=args.tile_cache,
                      network=not args.no_network, verify_bundle=verify,
                      max_rss_gib=args.max_rss_gib)
    print_report(report)
    if args.json is not None:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps(report, indent=1, sort_keys=False) + "\n")
        print(f"wrote {args.json}")
    exit_code = report["exit"]
    if any("verify" in box and any(counts["toolOnly"] or counts["bundleOnly"]
                                  for counts in box["verify"].values())
           for box in report["boxes"]):
        exit_code = 1
    return exit_code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
