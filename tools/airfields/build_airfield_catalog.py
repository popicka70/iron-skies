#!/usr/bin/env python3
"""Deterministic builder for game/assets/airfields/airfields.json (Spec 0035 Phase 4).

Compiles tools/airfields/profiles.json and tools/airfields/regions/*.json into the
canonical v2 airfield catalog consumed by IronSkies.FlightModel and the game runtime.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROFILES_PATH = ROOT / "tools" / "airfields" / "profiles.json"
REGIONS_DIR = ROOT / "tools" / "airfields" / "regions"
OUTPUT_PATH = ROOT / "game" / "assets" / "airfields" / "airfields.json"

VALID_SURFACES = {
    "concrete",
    "slab",
    "class-a",
    "tarmac",
    "asphalt",
    "macadam",
    "grass",
    "turf",
    "sommerfeld",
    "sommerfeld-track",
    "psp",
    "smt",
    "marston",
    "alg",
    "desert",
    "desert-sand",
    "sand",
    "hardpan",
    "limestone",
    "crushed-limestone",
    "caliche",
    "coral",
    "earth",
    "earth-strip",
    "compacted-earth",
    "dirt",
    "gravel",
    "polevoy",
    "snow",
    "winter-snow",
    "ice",
    "packed-snow",
}

MIN_DATE = dt.date(1940, 1, 1)
MAX_DATE = dt.date(1945, 12, 31)

SOLOMONS_REGIONS = {"solomons", "bougainville"}
PACIFIC_WIDE_REGIONS = {"pacific", "pacific-west", "pacific-central"}


def coords_in_region_bounds(lat: float, lon: float, region: str) -> bool:
    reg = region.strip().lower()
    if reg in SOLOMONS_REGIONS:
        return -15.0 <= lat <= 0.0 and 150.0 <= lon <= 168.0
    if reg in PACIFIC_WIDE_REGIONS:
        return -14.0 <= lat <= 29.0 and (lon >= 99.0 or lon <= -153.0)
    return 25.0 <= lat <= 72.0 and -50.0 <= lon <= 50.0


def parse_mission_date(raw: str, *, end_of_span: bool = False) -> dt.date:
    text = raw.strip()
    parts = text.split("-")
    if len(parts) == 1:
        y = int(parts[0])
        return dt.date(y, 12, 31) if end_of_span else dt.date(y, 1, 1)
    if len(parts) == 2:
        y, m = int(parts[0]), int(parts[1])
        if not end_of_span:
            return dt.date(y, m, 1)
        next_m = dt.date(y + (1 if m == 12 else 0), 1 if m == 12 else m + 1, 1)
        return next_m - dt.timedelta(days=1)
    if len(parts) == 3:
        return dt.date(int(parts[0]), int(parts[1]), int(parts[2]))
    raise ValueError(f"Invalid mission date '{raw}' (expected YYYY[-MM[-DD]])")


def _check_finite(val: object, label: str) -> float:
    if not isinstance(val, (int, float)) or isinstance(val, bool) or not math.isfinite(float(val)):
        raise ValueError(f"{label} must be a finite number, got {val!r}")
    return float(val)


def validate_profile(profile: dict) -> None:
    pid = str(profile.get("id", "")).strip()
    if not pid:
        raise ValueError("Profile missing non-empty 'id'")
    surf = str(profile.get("surface", "")).strip().lower()
    apron = str(profile.get("apronSurface", surf)).strip().lower()
    if surf not in VALID_SURFACES:
        raise ValueError(f"Profile '{pid}' has invalid surface '{surf}'")
    if apron not in VALID_SURFACES:
        raise ValueError(f"Profile '{pid}' has invalid apronSurface '{apron}'")


def validate_airfield(entry: dict, profile_ids: set[str], region_hint: str) -> None:
    aid = str(entry.get("id", "")).strip()
    if not aid:
        raise ValueError(f"Airfield in region '{region_hint}' missing non-empty 'id'")
    if not str(entry.get("name", "")).strip():
        raise ValueError(f"Airfield '{aid}' missing 'name'")
    if not str(entry.get("country", "")).strip():
        raise ValueError(f"Airfield '{aid}' missing 'country'")

    profile = str(entry.get("profile", "")).strip()
    if profile not in profile_ids:
        raise ValueError(f"Airfield '{aid}' references unknown profile '{profile}'")

    lat = _check_finite(entry.get("lat"), f"{aid}.lat")
    lon = _check_finite(entry.get("lon"), f"{aid}.lon")
    region = str(entry.get("region", region_hint)).strip().lower()
    if not coords_in_region_bounds(lat, lon, region):
        raise ValueError(f"Airfield '{aid}' coordinates ({lat}, {lon}) outside map bounds")

    _check_finite(entry.get("headingDeg"), f"{aid}.headingDeg")
    length_m = _check_finite(entry.get("lengthMeters", 1200.0), f"{aid}.lengthMeters")
    width_m = _check_finite(entry.get("widthMeters", 44.0), f"{aid}.widthMeters")
    if length_m <= 0.0 or width_m <= 0.0:
        raise ValueError(f"Airfield '{aid}' invalid runway dimensions {length_m}x{width_m}")

    tier = entry.get("tier", 1)
    if tier not in (1, 2, 3):
        raise ValueError(f"Airfield '{aid}' tier must be 1, 2, or 3, got {tier!r}")

    a_from_raw = entry.get("activeFrom")
    a_to_raw = entry.get("activeTo")
    if a_from_raw is not None:
        d_from = parse_mission_date(str(a_from_raw), end_of_span=False)
        if d_from < MIN_DATE or d_from > MAX_DATE:
            raise ValueError(f"Airfield '{aid}' activeFrom '{a_from_raw}' outside 1940-1945")
    else:
        d_from = MIN_DATE
    if a_to_raw is not None:
        d_to = parse_mission_date(str(a_to_raw), end_of_span=True)
        if d_to < MIN_DATE or d_to > MAX_DATE:
            raise ValueError(f"Airfield '{aid}' activeTo '{a_to_raw}' outside 1940-1945")
    else:
        d_to = MAX_DATE
    if d_from > d_to:
        raise ValueError(f"Airfield '{aid}' has activeFrom '{a_from_raw}' > activeTo '{a_to_raw}'")

    periods = entry.get("periods")
    if periods is not None:
        if not isinstance(periods, list):
            raise ValueError(f"Airfield '{aid}' periods must be a list")
        for idx, p in enumerate(periods):
            p_from = parse_mission_date(str(p.get("from", "1940-01-01")), end_of_span=False)
            p_to = parse_mission_date(str(p.get("to", "1945-12-31")), end_of_span=True)
            if p_from > p_to:
                raise ValueError(f"Airfield '{aid}' period[{idx}] has from > to")
            if p.get("profile") and p["profile"] not in profile_ids:
                raise ValueError(f"Airfield '{aid}' period[{idx}] unknown profile '{p['profile']}'")

    runways = entry.get("runways")
    if runways is not None:
        if not isinstance(runways, list) or not (1 <= len(runways) <= 3):
            raise ValueError(f"Airfield '{aid}' runways must contain 1..3 entries")
        for idx, rwy in enumerate(runways):
            _check_finite(rwy.get("lat"), f"{aid}.runways[{idx}].lat")
            _check_finite(rwy.get("lon"), f"{aid}.runways[{idx}].lon")
            _check_finite(rwy.get("headingDeg"), f"{aid}.runways[{idx}].headingDeg")
            rl = _check_finite(rwy.get("lengthMeters", length_m), f"{aid}.runways[{idx}].lengthMeters")
            rw = _check_finite(rwy.get("widthMeters", width_m), f"{aid}.runways[{idx}].widthMeters")
            if rl <= 0.0 or rw <= 0.0:
                raise ValueError(f"Airfield '{aid}' runway[{idx}] invalid size {rl}x{rw}")
            so = rwy.get("surfaceOverride")
            if so is not None and str(so).strip().lower() not in VALID_SURFACES:
                raise ValueError(f"Airfield '{aid}' runway[{idx}] invalid surfaceOverride '{so}'")


def build_catalog_dict(
    profiles_path: Path = PROFILES_PATH,
    regions_dir: Path = REGIONS_DIR,
) -> dict:
    profiles_doc = json.loads(profiles_path.read_text(encoding="utf-8"))
    profiles = profiles_doc.get("profiles", [])
    if not profiles:
        raise ValueError(f"No profiles found in {profiles_path}")

    profile_ids: set[str] = set()
    for p in profiles:
        validate_profile(p)
        pid = p["id"]
        if pid in profile_ids:
            raise ValueError(f"Duplicate profile id '{pid}' in {profiles_path}")
        profile_ids.add(pid)

    region_files = sorted(regions_dir.glob("*.json"))
    if not region_files:
        raise ValueError(f"No region JSON files found in {regions_dir}")

    all_airfields: list[dict] = []
    seen_ids: set[str] = set()
    for rf in region_files:
        doc = json.loads(rf.read_text(encoding="utf-8"))
        region_hint = str(doc.get("region", rf.stem))
        entries = doc.get("airfields", [])
        for entry in entries:
            validate_airfield(entry, profile_ids, region_hint)
            aid = entry["id"]
            if aid in seen_ids:
                raise ValueError(f"Duplicate airfield id '{aid}' (seen again in {rf.name})")
            seen_ids.add(aid)
            if "region" not in entry or not entry["region"]:
                entry = {**entry, "region": region_hint}
            all_airfields.append(entry)

    # Canonical deterministic order: legacy default airfield first, then sorted by id.
    all_airfields.sort(key=lambda a: (0 if a.get("isDefault") else 1, str(a["id"]).lower()))

    return {
        "version": int(profiles_doc.get("version", 2)),
        "defaultProfile": profiles_doc["defaultProfile"],
        "theatreDefaults": profiles_doc.get("theatreDefaults", {}),
        "profiles": profiles,
        "airfields": all_airfields,
    }


def render_catalog_json(catalog: dict) -> str:
    return json.dumps(catalog, indent=2, ensure_ascii=False) + "\n"


def print_summary(catalog: dict, rendered: str) -> None:
    airfields = catalog["airfields"]
    by_region: dict[str, int] = {}
    by_tier: dict[int, int] = {}
    by_profile: dict[str, int] = {}
    multi_rwy = 0
    for a in airfields:
        reg = a.get("region", "unassigned")
        by_region[reg] = by_region.get(reg, 0) + 1
        tier = int(a.get("tier", 1))
        by_tier[tier] = by_tier.get(tier, 0) + 1
        prof = str(a["profile"])
        by_profile[prof] = by_profile.get(prof, 0) + 1
        if isinstance(a.get("runways"), list) and len(a["runways"]) > 1:
            multi_rwy += 1

    print(
        f"Airfield catalog v{catalog['version']}: {len(airfields)} airfields "
        f"({multi_rwy} multi-runway), {len(catalog['profiles'])} profiles, "
        f"{len(rendered.encode('utf-8')) / 1024.0:.1f} KiB JSON"
    )
    print("  By region:", ", ".join(f"{k}={by_region[k]}" for k in sorted(by_region)))
    print("  By tier:  ", ", ".join(f"T{k}={by_tier[k]}" for k in sorted(by_tier)))
    print("  By profile:", ", ".join(f"{k}={by_profile[k]}" for k in sorted(by_profile)))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profiles", type=Path, default=PROFILES_PATH)
    parser.add_argument("--regions-dir", type=Path, default=REGIONS_DIR)
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH)
    parser.add_argument("--check", action="store_true", help="Fail if output file differs from compiled catalog")
    parser.add_argument("--summary", action="store_true", help="Print catalog statistics")
    args = parser.parse_args(argv)

    catalog = build_catalog_dict(args.profiles, args.regions_dir)
    rendered = render_catalog_json(catalog)

    if args.summary:
        print_summary(catalog, rendered)

    if args.check:
        if not args.output.exists():
            print(f"ERROR: Missing catalog output {args.output}", file=sys.stderr)
            return 1
        existing = args.output.read_text(encoding="utf-8")
        if existing != rendered:
            print(
                f"ERROR: {args.output} is out of date. Run python3 tools/airfields/build_airfield_catalog.py",
                file=sys.stderr,
            )
            return 1
        print(f"CATALOG CHECK OK: {args.output} matches compiled sources.")
        return 0

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered, encoding="utf-8")
    print(f"Wrote {args.output} ({len(catalog['airfields'])} airfields)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
