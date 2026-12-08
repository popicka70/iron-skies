#!/usr/bin/env python3
"""Generate start-location entries for every landmark in theatres/*/landmarks.toml.

Reads all ``theatres/*/landmarks.toml`` files, resolves each landmark's centre to
WGS84 (from manual lat/lon, from the built ``structures/landmarks.json``, or by
resolving the OSM way/relation against the pinned PBFs via ``tools/mapgen/landmarks.py``),
determines its present-day country from the region's extracts (and Geofabrik ``.poly``
outlines for multi-country regions), and writes an airborne approach start 2.5 km
south of the landmark at 450 m AGL heading 0 deg (true North) towards it.

Usage:
    python3 tools/generate_landmark_starts.py
    python3 tools/generate_landmark_starts.py --check
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))

from structures_common import (  # noqa: E402
    CACHE,
    CRS,
    ORIGIN_EASTING,
    ORIGIN_NORTHING,
    TERRAIN_ROOT,
    THEATRES,
    load_theatre,
    read_poly,
)

DEFAULT_OUTPUT = ROOT / "game" / "assets" / "starts" / "start_locations_landmarks.json"
FLAT_SQUARE_HALF_EXTENT_M = 2_000_000.0
APPROACH_DISTANCE_M = 2500.0
APPROACH_ALTITUDE_AGL_M = 450.0
APPROACH_HEADING_DEG = 0.0

# WGS84 ellipsoid constants for meridional offset (south approach heading true North).
_WGS84_A = 6378137.0
_WGS84_E2 = 0.0066943799901413165

EXTRACT_COUNTRY_MAP: dict[str, str] = {
    "algeria": "Algeria",
    "albania": "Albania",
    "andorra": "Andorra",
    "austria": "Austria",
    "belarus": "Belarus",
    "belgium": "Belgium",
    "bosnia-herzegovina": "Bosnia and Herzegovina",
    "bulgaria": "Bulgaria",
    "croatia": "Croatia",
    "cyprus": "Cyprus",
    "czech-republic": "Czechia",
    "denmark": "Denmark",
    "egypt": "Egypt",
    "estonia": "Estonia",
    "faroe-islands": "Denmark",
    "finland": "Finland",
    "france": "France",
    "germany": "Germany",
    "great-britain": "United Kingdom",
    "greece": "Greece",
    "hungary": "Hungary",
    "iceland": "Iceland",
    "ireland-and-northern-ireland": "Ireland",
    "isle-of-man": "United Kingdom",
    "italy": "Italy",
    "kosovo": "Kosovo",
    "latvia": "Latvia",
    "libya": "Libya",
    "liechtenstein": "Liechtenstein",
    "lithuania": "Lithuania",
    "luxembourg": "Luxembourg",
    "macedonia": "North Macedonia",
    "malta": "Malta",
    "moldova": "Moldova",
    "monaco": "Monaco",
    "montenegro": "Montenegro",
    "morocco": "Morocco",
    "netherlands": "Netherlands",
    "norway": "Norway",
    "poland": "Poland",
    "portugal": "Portugal",
    "romania": "Romania",
    "russia": "Russia",
    "san-marino": "San Marino",
    "serbia": "Serbia",
    "slovakia": "Slovakia",
    "slovenia": "Slovenia",
    "spain": "Spain",
    "sweden": "Sweden",
    "switzerland": "Switzerland",
    "tunisia": "Tunisia",
    "turkey": "Turkey",
    "ukraine": "Ukraine",
    "united-kingdom": "United Kingdom",
}


def country_from_extract(extract: str) -> str:
    """Map a Geofabrik extract path (e.g. 'europe/france/alsace') to a present-day country."""
    parts = [p for p in extract.strip("/").split("/") if p]
    if not parts:
        raise ValueError(f"Empty extract path: {extract!r}")
    if parts[0] == "russia":
        return "Russia"
    if parts[0] in ("europe", "africa") and len(parts) >= 2:
        slug = parts[1]
        if slug in EXTRACT_COUNTRY_MAP:
            return EXTRACT_COUNTRY_MAP[slug]
    raise ValueError(f"Unknown Geofabrik extract country: {extract!r}")


def approach_south_of(
    target_lat: float, target_lon: float, distance_m: float = APPROACH_DISTANCE_M
) -> tuple[float, float]:
    """Return WGS84 (lat, lon) ``distance_m`` due south of the target."""
    phi = math.radians(target_lat)
    sin_phi = math.sin(phi)
    meridional_radius = (
        _WGS84_A * (1.0 - _WGS84_E2) / ((1.0 - _WGS84_E2 * sin_phi * sin_phi) ** 1.5)
    )
    dlat_deg = math.degrees(distance_m / meridional_radius)
    return (target_lat - dlat_deg, target_lon)


def local_to_wgs84(east_m: float, north_m: float) -> tuple[float, float]:
    """Convert local Europe EPSG:32630 metres to WGS84 (lat, lon)."""
    from rasterio.warp import transform

    lons, lats = transform(
        CRS, "EPSG:4326", [ORIGIN_EASTING + east_m], [ORIGIN_NORTHING + north_m]
    )
    return (float(lats[0]), float(lons[0]))


def wgs84_to_local(lat: float, lon: float) -> tuple[float, float]:
    """Convert WGS84 (lat, lon) to local Europe EPSG:32630 metres."""
    from rasterio.warp import transform

    xs, ys = transform("EPSG:4326", CRS, [lon], [lat])
    return (float(xs[0] - ORIGIN_EASTING), float(ys[0] - ORIGIN_NORTHING))


def _poly_wgs84_geometry(poly_path: Path):
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    polygons = []
    outer = None
    holes = []
    for is_hole, ring in read_poly(poly_path):
        if is_hole:
            if outer is not None:
                holes.append(ring)
            continue
        if outer is not None:
            polygons.append(Polygon(outer, holes))
        outer = ring
        holes = []
    if outer is not None:
        polygons.append(Polygon(outer, holes))
    return unary_union(polygons)


def _extract_poly_path(extract: str, lock: dict, poly_dir: Path) -> Path | None:
    for item in lock.get("poly", []):
        if item.get("region") == extract and item.get("file"):
            candidate = poly_dir / item["file"]
            if candidate.exists():
                return candidate
    leaf = extract.rstrip("/").split("/")[-1] + ".poly"
    candidate = poly_dir / leaf
    return candidate if candidate.exists() else None


def resolve_country(
    lat: float,
    lon: float,
    extracts: list[str],
    lock: dict,
    poly_cache: dict[str, object],
    poly_dir: Path,
) -> str:
    """Resolve the present-day country for a landmark inside a region."""
    countries = []
    for ext in extracts:
        c = country_from_extract(ext)
        if c not in countries:
            countries.append(c)
    if len(countries) == 1:
        return countries[0]

    from shapely.geometry import Point

    pt = Point(lon, lat)
    best_containing: list[tuple[float, str]] = []
    best_nearest: list[tuple[float, str]] = []
    for ext in extracts:
        country = country_from_extract(ext)
        if ext not in poly_cache:
            path = _extract_poly_path(ext, lock, poly_dir)
            poly_cache[ext] = _poly_wgs84_geometry(path) if path is not None else None
        geom = poly_cache[ext]
        if geom is None:
            continue
        if geom.contains(pt):
            # Prefer the polygon where the point sits further inside its boundary
            # (Geofabrik .poly files overlap slightly along borders).
            depth = geom.boundary.distance(pt)
            best_containing.append((depth, country))
        else:
            best_nearest.append((geom.distance(pt), country))

    if best_containing:
        best_containing.sort(key=lambda item: item[0], reverse=True)
        return best_containing[0][1]
    if best_nearest:
        best_nearest.sort(key=lambda item: item[0])
        return best_nearest[0][1]
    return countries[0]


def _resolve_region_centres(
    region_id: str,
    specs: list[dict],
    theatres_dir: Path,
    terrain_dir: Path,
    osm_dir: Path,
) -> dict[str, tuple[float, float]]:
    """Return {landmark_id: (target_lat, target_lon)} for every entry in a region."""
    centres: dict[str, tuple[float, float]] = {}

    # 1. Explicit manual lat/lon in landmarks.toml.
    for lm in specs:
        if "lat" in lm and "lon" in lm:
            centres[lm["id"]] = (float(lm["lat"]), float(lm["lon"]))

    missing = [lm for lm in specs if lm["id"] not in centres]
    if not missing:
        return centres

    # 2. Built structures/landmarks.json (local EPSG:32630 metres -> WGS84).
    landmarks_json = terrain_dir / region_id / "structures" / "landmarks.json"
    if landmarks_json.exists():
        built = json.loads(landmarks_json.read_text(encoding="utf-8"))
        by_id = {entry["id"]: entry for entry in built.get("landmarks", [])}
        for lm in list(missing):
            if lm["id"] in by_id and "centre" in by_id[lm["id"]]:
                cx, cy = by_id[lm["id"]]["centre"]
                centres[lm["id"]] = local_to_wgs84(float(cx), float(cy))

    missing = [lm for lm in specs if lm["id"] not in centres]
    if not missing:
        return centres

    # 3. Unbuilt region: resolve directly from pinned PBFs using tools/mapgen/landmarks.py.
    import landmarks as landmarks_mod

    theatre = load_theatre(region_id)
    lock = theatre.read_lock()
    pbfs = [osm_dir / item["file"] for item in lock.get("osm", []) if item.get("file")]
    pbfs = [p for p in pbfs if p.exists()]
    if not pbfs:
        missing_ids = [lm["id"] for lm in missing]
        raise SystemExit(
            f"Region {region_id}: landmarks {missing_ids} have no built landmarks.json "
            f"and no cached PBF in {osm_dir}."
        )
    toml_specs = landmarks_mod.load_landmarks(theatres_dir / region_id / "landmarks.toml")
    needed_ids = {lm["id"] for lm in missing}
    subset = [s for s in toml_specs if s.id in needed_ids]
    resolved = landmarks_mod.resolve_landmarks(theatre, subset, pbfs)
    for item in resolved:
        centres[item.spec.id] = local_to_wgs84(item.centre[0], item.centre[1])

    return centres


def build_landmark_starts(
    theatres_dir: Path = THEATRES,
    terrain_dir: Path = TERRAIN_ROOT,
    cache_dir: Path = CACHE,
) -> dict:
    """Collect all landmarks across theatres/*/landmarks.toml into start-location JSON."""
    poly_dir = cache_dir / "poly"
    osm_dir = cache_dir / "osm"
    poly_cache: dict[str, object] = {}
    entries: list[dict] = []
    seen_ids: dict[str, str] = {}

    for toml_path in sorted(theatres_dir.glob("*/landmarks.toml")):
        region_id = toml_path.parent.name
        data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
        raw_landmarks = data.get("landmark", [])
        if not raw_landmarks:
            continue

        structures_toml = toml_path.with_name("structures.toml")
        structures_cfg = tomllib.loads(structures_toml.read_text(encoding="utf-8"))
        extracts = list(structures_cfg.get("osm", {}).get("extracts", []))
        lock_path = toml_path.with_name("structures.lock.json")
        lock = json.loads(lock_path.read_text(encoding="utf-8")) if lock_path.exists() else {}

        centres = _resolve_region_centres(
            region_id, raw_landmarks, theatres_dir, terrain_dir, osm_dir
        )

        for lm in raw_landmarks:
            slug = lm["id"]
            if slug in seen_ids:
                raise SystemExit(
                    f"Duplicate landmark id {slug!r} in {seen_ids[slug]} and {region_id}"
                )
            seen_ids[slug] = region_id

            target_lat, target_lon = centres[slug]
            spawn_lat, spawn_lon = approach_south_of(target_lat, target_lon)
            spawn_east, spawn_north = wgs84_to_local(spawn_lat, spawn_lon)
            target_east, target_north = wgs84_to_local(target_lat, target_lon)
            globe_only = (
                abs(spawn_east) > FLAT_SQUARE_HALF_EXTENT_M
                or abs(spawn_north) > FLAT_SQUARE_HALF_EXTENT_M
                or abs(target_east) > FLAT_SQUARE_HALF_EXTENT_M
                or abs(target_north) > FLAT_SQUARE_HALF_EXTENT_M
                or any(ext.startswith("africa/") for ext in extracts)
            )
            country = resolve_country(
                target_lat, target_lon, extracts, lock, poly_cache, poly_dir
            )

            entries.append(
                {
                    "id": f"landmark-{slug}",
                    "label": lm["name"].strip(),
                    "country": country,
                    "kind": "landmark",
                    "lat": round(spawn_lat, 6),
                    "lon": round(spawn_lon, 6),
                    "altitude_m": APPROACH_ALTITUDE_AGL_M,
                    "heading_deg": APPROACH_HEADING_DEG,
                    "airborne": True,
                    "layer_id": "europe-1944",
                    "region_id": region_id,
                    "globe_only": globe_only,
                }
            )

    entries.sort(key=lambda item: (item["country"].casefold(), item["label"].casefold(), item["id"]))
    return {
        "version": 1,
        "altitude_reference": "agl",
        "generated_by": "tools/generate_landmark_starts.py",
        "approach_distance_m": APPROACH_DISTANCE_M,
        "locations": entries,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"Output JSON path (default: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify the output file is up to date without modifying it.",
    )
    args = parser.parse_args(argv)

    payload = build_landmark_starts()
    rendered = json.dumps(payload, indent=2, ensure_ascii=False) + "\n"

    if args.check:
        if not args.output.exists():
            print(f"Missing generated file: {args.output}", file=sys.stderr)
            return 1
        existing = args.output.read_text(encoding="utf-8")
        if existing != rendered:
            print(
                f"{args.output} is out of date. Run: python3 tools/generate_landmark_starts.py",
                file=sys.stderr,
            )
            return 1
        print(f"OK: {args.output} matches ({len(payload['locations'])} landmarks)")
        return 0

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered, encoding="utf-8")
    countries: dict[str, int] = {}
    globe_count = 0
    for loc in payload["locations"]:
        countries[loc["country"]] = countries.get(loc["country"], 0) + 1
        if loc["globe_only"]:
            globe_count += 1
    print(
        f"Wrote {len(payload['locations'])} landmark starts across {len(countries)} countries "
        f"({globe_count} globe-only) to {args.output}"
    )
    for c in sorted(countries):
        print(f"  {c:24s}: {countries[c]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
