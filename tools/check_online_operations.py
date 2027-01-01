#!/usr/bin/env python3
"""CI validator for Online Theatre Operation & Playlist files (Spec 0127 / 0130 / ADR-0063).

Validates every operation and ``*-playlist.json`` file under
``game/assets/online_operations/*.json`` (or a caller-supplied directory) against
the shipped world catalogs:
  - schema version, unique operation IDs, non-empty ``titleKey``/``briefingKey``,
    valid ISO ``missionDate``, ``aoBounds``
  - ``>= 2`` coalitions, each with ``>= 1`` ground-spawnable airfield and ``>= 1``
    unlimited aircraft
  - every ``airfieldId`` exists in ``game/assets/airfields/airfields.json``, is
    active on ``missionDate`` (``activeFrom``/``activeTo``/``periods[]``), has a
    runway length compatible with its tier, and lies inside/near ``aoBounds``
  - every ``aircraftId`` exists under ``game/assets/aircraft/<id>/aircraft.json``
    and every non-empty entry in ``allowedLoadouts`` exists in its ``loadouts.json``
  - every positive ``facilityId`` exists in ``strategic_facilities.json`` and is
    active on ``missionDate``
  - every positive ``aaaSiteId`` exists in ``aaa_sites.json`` and is active on
    ``missionDate``
  - ``weather.preset`` exists in ``game/assets/weather/`` built-in presets
  - optional ``logisticsLinks`` define valid rear-to-front supply corridors
    referencing known ``staticTargets`` and matching-coalition ``airfields``
  - every ``*-playlist.json`` has version 1, boolean ``loop``, unique non-empty
    operation slugs, and references only existing validated operation files

Run from the repository root:
    python3 tools/check_online_operations.py
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from weather_flyability import load_weather_preset_specs, validate_operation_weather_flyability

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OPERATIONS_DIR = ROOT / "game" / "assets" / "online_operations"
DEFAULT_AIRFIELDS_PATH = ROOT / "game" / "assets" / "airfields" / "airfields.json"
DEFAULT_AIRCRAFT_DIR = ROOT / "game" / "assets" / "aircraft"
DEFAULT_FACILITIES_PATH = ROOT / "game" / "assets" / "structures" / "strategic_facilities.json"
DEFAULT_AAA_SITES_PATH = ROOT / "game" / "assets" / "combat" / "aaa_sites.json"
DEFAULT_WEATHER_DIR = ROOT / "game" / "assets" / "weather"

SCHEMA_VERSION = 1
SLUG_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
MAX_ID_BYTES = 64
MAX_TITLE_BYTES = 128
MAX_THEATRE_BYTES = 64
MAX_PRESET_BYTES = 64
MAX_DURATION_SECONDS = 604800.0
MAX_COALITIONS = 4
MAX_AIRFIELDS = 64
MAX_PLANESET_PER_AIRFIELD = 48
MAX_STOCK = 10000
MAX_TICKETS = 1_000_000
MAX_SECTORS = 64
MAX_SECTOR_RADIUS_KM = 500.0
MAX_STATIC_TARGETS = 128
MAX_TARGET_TICKET_VALUE = 100_000
MAX_LOGISTICS_LINKS = 128
MIN_LINK_REPAIR_SECONDS = 60.0
MAX_PLAYLIST_ENTRIES = 64
VALID_TIERS = frozenset({"forward", "tactical", "strategic"})
MIN_RUNWAY_LENGTH_BY_TIER: dict[str, float] = {
    "forward": 800.0,
    "tactical": 1050.0,
    "strategic": 1400.0,
}
AIRFIELD_AO_MARGIN_LAT_DEG = 2.0
AIRFIELD_AO_MARGIN_LON_DEG = 3.0
VALID_SPAWN_MODES = frozenset({"apron", "runway", "air_gate"})
GROUND_SPAWN_MODES = frozenset({"apron", "runway"})
AIR_GATE_SPAWN_MODES = frozenset({"air_gate"})
VALID_CORRIDOR_KINDS = frozenset({"road", "rail", "sea"})
VALID_MISSION_PROFILES = frozenset(
    {"theatre_ops", "fast_air_combat", "long_range_bomber", "bomber_swarm_defense", "blitz_wave_defense"}
)
VALID_MISSION_PACES = frozenset({"blitz", "fast", "medium", "long_term"})
VALID_AAA_INTENSITIES = frozenset({"off", "light", "moderate", "heavy"})
BLITZ_ORDNANCE_TOKENS = ("lb", "kg", "sc", "pc", "sd", "ab", "fab", "rp3", "hvar", "cookie")
VALID_PLAY_MODES = frozenset({"pvp", "competitive", "coop", "co-op"})
VALID_TARGET_KINDS = frozenset(
    {
        "strategic_facility",
        "airfield_infra",
        "bridge",
        "dam",
        "rail_yard",
        "aaa_radar",
    }
)


def _utf8_len(value: str) -> int:
    return len(value.encode("utf-8"))


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _is_non_empty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def is_playlist_filename(path: Path) -> bool:
    """Return True when ``path`` follows the ``*-playlist.json`` naming convention."""
    return path.name.lower().endswith("-playlist.json")


def _parse_iso_date(value: Any) -> dt.date | None:
    if not isinstance(value, str) or len(value) != 10:
        return None
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        return None


def _parse_date_bound(value: Any, *, end_of_span: bool) -> dt.date | None:
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    parts = text.split("-")
    try:
        if len(parts) == 1 and len(parts[0]) == 4:
            y = int(parts[0])
            return dt.date(y, 12, 31) if end_of_span else dt.date(y, 1, 1)
        if len(parts) == 2 and len(parts[0]) == 4 and len(parts[1]) == 2:
            y, m = int(parts[0]), int(parts[1])
            if not end_of_span:
                return dt.date(y, m, 1)
            nxt = dt.date(y + (1 if m == 12 else 0), 1 if m == 12 else m + 1, 1)
            return nxt - dt.timedelta(days=1)
        if len(parts) == 3 and len(text) == 10:
            return dt.date.fromisoformat(text)
    except ValueError:
        return None
    return None


def _is_active_on_date(entry: dict[str, Any], mission_date: dt.date) -> bool:
    active_from = _parse_date_bound(entry.get("activeFrom"), end_of_span=False)
    if active_from is not None and mission_date < active_from:
        return False
    active_to = _parse_date_bound(entry.get("activeTo"), end_of_span=True)
    if active_to is not None and mission_date > active_to:
        return False
    periods = entry.get("periods")
    if isinstance(periods, list) and periods:
        in_period = False
        for period in periods:
            if not isinstance(period, dict):
                continue
            p_from = _parse_date_bound(period.get("from"), end_of_span=False)
            p_to = _parse_date_bound(period.get("to"), end_of_span=True)
            if p_from is not None and mission_date < p_from:
                continue
            if p_to is not None and mission_date > p_to:
                continue
            in_period = True
            break
        if not in_period:
            return False
    return True


def _max_runway_length_m(cat_af: dict[str, Any]) -> float:
    runways = cat_af.get("runways")
    default_len = float(cat_af.get("lengthMeters", 1200.0))
    if isinstance(runways, list) and runways:
        lengths = [
            float(r.get("lengthMeters", default_len))
            for r in runways
            if isinstance(r, dict) and _is_number(r.get("lengthMeters", default_len))
        ]
        if lengths:
            return max(lengths)
    return default_len


@dataclass(frozen=True)
class AssetCatalogs:
    """Reference game catalogs used to validate operation definitions."""

    airfields: dict[str, dict[str, Any]]
    aircraft_loadouts: dict[str, set[str]]
    facilities: dict[int, dict[str, Any]]
    aaa_sites: dict[int, dict[str, Any]]
    weather_presets: set[str]
    weather_preset_specs: dict[str, dict[str, Any]] = field(default_factory=dict)


def _load_weather_presets(weather_dir: Path) -> dict[str, dict[str, Any]]:
    return load_weather_preset_specs(weather_dir)


def load_asset_catalogs(
    *,
    airfields_path: Path = DEFAULT_AIRFIELDS_PATH,
    aircraft_dir: Path = DEFAULT_AIRCRAFT_DIR,
    facilities_path: Path = DEFAULT_FACILITIES_PATH,
    aaa_sites_path: Path = DEFAULT_AAA_SITES_PATH,
    weather_dir: Path = DEFAULT_WEATHER_DIR,
) -> AssetCatalogs:
    af_raw = json.loads(airfields_path.read_text(encoding="utf-8"))
    airfields = {entry["id"]: entry for entry in af_raw.get("airfields", []) if "id" in entry}

    aircraft_loadouts: dict[str, set[str]] = {}
    if aircraft_dir.is_dir():
        for entry in sorted(aircraft_dir.iterdir()):
            if not entry.is_dir() or not (entry / "aircraft.json").is_file():
                continue
            names: set[str] = set()
            loadouts_file = entry / "loadouts.json"
            if loadouts_file.is_file():
                ldata = json.loads(loadouts_file.read_text(encoding="utf-8"))
                items = ldata.get("loadouts", []) if isinstance(ldata, dict) else ldata
                if isinstance(items, list):
                    for item in items:
                        if isinstance(item, dict) and isinstance(item.get("name"), str):
                            names.add(item["name"])
            aircraft_loadouts[entry.name] = names

    fac_raw = json.loads(facilities_path.read_text(encoding="utf-8"))
    facilities = {
        entry["id"]: entry for entry in fac_raw.get("facilities", []) if _is_int(entry.get("id"))
    }

    aaa_raw = json.loads(aaa_sites_path.read_text(encoding="utf-8"))
    aaa_sites = {
        entry["id"]: entry for entry in aaa_raw.get("sites", []) if _is_int(entry.get("id"))
    }

    weather_preset_specs = _load_weather_presets(weather_dir)
    return AssetCatalogs(
        airfields=airfields,
        aircraft_loadouts=aircraft_loadouts,
        facilities=facilities,
        aaa_sites=aaa_sites,
        weather_presets=set(weather_preset_specs.keys()),
        weather_preset_specs=weather_preset_specs,
    )


def _validate_ao_bounds(
    ao: Any, prefix: str, errors: list[str]
) -> tuple[float, float, float, float] | None:
    if not isinstance(ao, dict):
        errors.append(f"{prefix}: aoBounds must be an object")
        return None
    for key in ("minLat", "maxLat", "minLon", "maxLon"):
        if not _is_number(ao.get(key)):
            errors.append(f"{prefix}: aoBounds.{key} must be a finite number")
            return None
    min_lat, max_lat = float(ao["minLat"]), float(ao["maxLat"])
    min_lon, max_lon = float(ao["minLon"]), float(ao["maxLon"])
    valid = True
    if not (-90.0 <= min_lat < max_lat <= 90.0):
        errors.append(f"{prefix}: aoBounds latitude invalid ({min_lat}..{max_lat})")
        valid = False
    if not (-180.0 <= min_lon < max_lon <= 180.0):
        errors.append(f"{prefix}: aoBounds longitude invalid ({min_lon}..{max_lon})")
        valid = False
    return (min_lat, max_lat, min_lon, max_lon) if valid else None


def _in_bounds(
    lat: float,
    lon: float,
    bounds: tuple[float, float, float, float],
    margin_lat: float = 0.0,
    margin_lon: float = 0.0,
) -> bool:
    min_lat, max_lat, min_lon, max_lon = bounds
    return (min_lat - margin_lat <= lat <= max_lat + margin_lat) and (
        min_lon - margin_lon <= lon <= max_lon + margin_lon
    )


def _validate_weather(weather: Any, catalogs: AssetCatalogs, prefix: str, errors: list[str]) -> None:
    if not isinstance(weather, dict):
        errors.append(f"{prefix}: weather must be an object")
        return
    preset = weather.get("preset")
    if not _is_non_empty_str(preset):
        errors.append(f"{prefix}: weather.preset must be a non-empty string")
    else:
        if _utf8_len(preset) > MAX_PRESET_BYTES:
            errors.append(f"{prefix}: weather.preset exceeds {MAX_PRESET_BYTES} UTF-8 bytes")
        if preset not in catalogs.weather_presets:
            errors.append(f"{prefix}: weather.preset '{preset}' not found in game/assets/weather/")
    if "semiDynamicSeed" in weather and weather["semiDynamicSeed"] is not None:
        seed = weather["semiDynamicSeed"]
        if not _is_int(seed) or seed < 0 or seed > (1 << 64) - 1:
            errors.append(f"{prefix}: weather.semiDynamicSeed must be an unsigned 64-bit integer")
    if "evolving" in weather and weather["evolving"] is not None:
        if not isinstance(weather["evolving"], bool):
            errors.append(f"{prefix}: weather.evolving must be a boolean")


def _validate_air_spawn_gate(
    gate: Any,
    af_prefix: str,
    ao_bounds: tuple[float, float, float, float] | None,
    errors: list[str],
) -> None:
    if not isinstance(gate, dict):
        errors.append(f"{af_prefix}: airSpawnGate must be an object or null")
        return
    lat, lon = gate.get("lat"), gate.get("lon")
    lat_ok = _is_number(lat) and (-90.0 <= float(lat) <= 90.0)
    lon_ok = _is_number(lon) and (-180.0 <= float(lon) <= 180.0)
    if not lat_ok:
        errors.append(f"{af_prefix}: airSpawnGate.lat out of range")
    if not lon_ok:
        errors.append(f"{af_prefix}: airSpawnGate.lon out of range")
    if lat_ok and lon_ok and ao_bounds is not None and not _in_bounds(float(lat), float(lon), ao_bounds):
        errors.append(f"{af_prefix}: airSpawnGate ({float(lat):.4f}, {float(lon):.4f}) lies outside aoBounds")
    alt = gate.get("altitudeM")
    if not _is_number(alt) or float(alt) <= 0.0:
        errors.append(f"{af_prefix}: airSpawnGate.altitudeM must be > 0")
    hdg = gate.get("headingDeg")
    if not _is_number(hdg) or not (0.0 <= float(hdg) <= 360.0):
        errors.append(f"{af_prefix}: airSpawnGate.headingDeg must be in [0, 360]")
    spd = gate.get("speedMs")
    if not _is_number(spd) or float(spd) <= 0.0:
        errors.append(f"{af_prefix}: airSpawnGate.speedMs must be > 0")


def _validate_planeset(
    planeset: Any,
    coalition: str,
    catalogs: AssetCatalogs,
    af_prefix: str,
    unlimited_by_coalition: dict[str, int],
    errors: list[str],
) -> None:
    if not isinstance(planeset, list) or not (1 <= len(planeset) <= MAX_PLANESET_PER_AIRFIELD):
        errors.append(
            f"{af_prefix}: planeset must contain 1..{MAX_PLANESET_PER_AIRFIELD} entries"
        )
        return
    seen_aircraft: set[str] = set()
    for idx, plane in enumerate(planeset):
        p_prefix = f"{af_prefix}.planeset[{idx}]"
        if not isinstance(plane, dict):
            errors.append(f"{p_prefix}: entry must be an object")
            continue
        aircraft_id = plane.get("aircraftId")
        if not _is_non_empty_str(aircraft_id):
            errors.append(f"{p_prefix}: aircraftId must be a non-empty string")
            continue
        if aircraft_id in seen_aircraft:
            errors.append(f"{p_prefix}: duplicate aircraftId '{aircraft_id}' on airfield")
        seen_aircraft.add(aircraft_id)

        known_loadouts = catalogs.aircraft_loadouts.get(aircraft_id)
        if known_loadouts is None:
            errors.append(f"{p_prefix}: unknown aircraftId '{aircraft_id}'")
        elif "allowedLoadouts" in plane and plane["allowedLoadouts"] is not None:
            allowed = plane["allowedLoadouts"]
            if not isinstance(allowed, list):
                errors.append(f"{p_prefix}: allowedLoadouts must be a list")
            else:
                seen_loadouts: set[str] = set()
                for loadout in allowed:
                    if not isinstance(loadout, str):
                        errors.append(f"{p_prefix}: loadout name must be a string")
                        continue
                    if loadout in seen_loadouts:
                        errors.append(f"{p_prefix}: duplicate loadout '{loadout}'")
                    seen_loadouts.add(loadout)
                    if loadout != "" and loadout not in known_loadouts:
                        errors.append(
                            f"{p_prefix}: loadout '{loadout}' not defined in "
                            f"game/assets/aircraft/{aircraft_id}/loadouts.json"
                        )

        max_stock = plane.get("maxStock", -1)
        if max_stock is None:
            max_stock = -1
        if not _is_int(max_stock) or (max_stock != -1 and not (1 <= max_stock <= MAX_STOCK)):
            errors.append(
                f"{p_prefix}: maxStock must be -1 (unlimited) or 1..{MAX_STOCK}, got {max_stock!r}"
            )
        elif max_stock == -1 and coalition in unlimited_by_coalition:
            unlimited_by_coalition[coalition] += 1

        replenish = plane.get("replenishSeconds", 0)
        if replenish is not None and (not _is_number(replenish) or float(replenish) < 0.0):
            errors.append(f"{p_prefix}: replenishSeconds must be >= 0")


def _validate_logistics_links(
    links_raw: Any,
    coalition_ids: set[str],
    op_airfield_ids: set[str],
    airfield_coalition: dict[str, str],
    target_ids: set[str],
    prefix: str,
    errors: list[str],
) -> None:
    if not isinstance(links_raw, list) or len(links_raw) > MAX_LOGISTICS_LINKS:
        errors.append(f"{prefix}: logisticsLinks must be a list of at most {MAX_LOGISTICS_LINKS} entries")
        return

    seen_link_ids: set[str] = set()
    links_by_coalition = {cid: 0 for cid in coalition_ids}

    for idx, link in enumerate(links_raw):
        l_prefix = f"{prefix}.logisticsLinks[{idx}]"
        if not isinstance(link, dict):
            errors.append(f"{l_prefix}: logistics link must be an object")
            continue

        lid = link.get("id")
        if not _is_non_empty_str(lid) or not SLUG_RE.match(lid) or _utf8_len(lid) > MAX_ID_BYTES:
            errors.append(
                f"{l_prefix}: id must be a non-empty slug (<= {MAX_ID_BYTES} bytes), got {lid!r}"
            )
        else:
            if lid in seen_link_ids:
                errors.append(f"{l_prefix}: duplicate logistics link id '{lid}'")
            seen_link_ids.add(lid)

        coalition = link.get("coalition")
        valid_coalition = isinstance(coalition, str) and coalition in coalition_ids
        if not valid_coalition:
            errors.append(f"{l_prefix}: unknown coalition {coalition!r}")
        else:
            links_by_coalition[coalition] += 1

        corridor_kind = link.get("corridorKind")
        if corridor_kind not in VALID_CORRIDOR_KINDS:
            errors.append(
                f"{l_prefix}: invalid corridorKind {corridor_kind!r} "
                f"(expected one of {sorted(VALID_CORRIDOR_KINDS)})"
            )

        for target_field in ("sourceTargetId", "bridgeTargetId"):
            target_ref = link.get(target_field)
            if target_ref is not None and target_ref != "":
                if not isinstance(target_ref, str):
                    errors.append(f"{l_prefix}: {target_field} must be a string")
                elif target_ref not in target_ids:
                    errors.append(
                        f"{l_prefix}: unknown {target_field} '{target_ref}' (not in staticTargets)"
                    )

        target_afs = link.get("targetAirfieldIds")
        if not isinstance(target_afs, list) or not (1 <= len(target_afs) <= MAX_AIRFIELDS):
            errors.append(
                f"{l_prefix}: targetAirfieldIds must contain 1..{MAX_AIRFIELDS} airfield IDs"
            )
        else:
            seen_target_afs: set[str] = set()
            for af_ref in target_afs:
                if not _is_non_empty_str(af_ref):
                    errors.append(f"{l_prefix}: targetAirfieldIds entry must be a non-empty string")
                    continue
                if af_ref in seen_target_afs:
                    errors.append(f"{l_prefix}: duplicate targetAirfieldId '{af_ref}'")
                seen_target_afs.add(af_ref)
                if af_ref not in op_airfield_ids:
                    errors.append(
                        f"{l_prefix}: unknown targetAirfieldId '{af_ref}' (not in operation airfields)"
                    )
                elif valid_coalition and af_ref in airfield_coalition and airfield_coalition[af_ref] != coalition:
                    errors.append(
                        f"{l_prefix}: targetAirfieldId '{af_ref}' belongs to coalition "
                        f"'{airfield_coalition[af_ref]}', expected '{coalition}'"
                    )

        if "railCuttable" in link and link["railCuttable"] is not None:
            if not isinstance(link["railCuttable"], bool):
                errors.append(f"{l_prefix}: railCuttable must be a boolean")

        rate = link.get("nominalRatePerMinute")
        if not _is_number(rate) or float(rate) <= 0.0:
            errors.append(f"{l_prefix}: nominalRatePerMinute must be > 0, got {rate!r}")

        repair_s = link.get("repairSeconds")
        if not _is_number(repair_s) or float(repair_s) < MIN_LINK_REPAIR_SECONDS:
            errors.append(
                f"{l_prefix}: repairSeconds must be >= {int(MIN_LINK_REPAIR_SECONDS)}, got {repair_s!r}"
            )

    for cid in sorted(coalition_ids):
        if links_by_coalition[cid] < 1:
            errors.append(f"{prefix}: logisticsLinks must define at least 1 link for coalition '{cid}'")


def validate_operation(
    data: Any,
    source_name: str,
    catalogs: AssetCatalogs,
) -> list[str]:
    """Validate one parsed operation dictionary and return a list of error strings."""
    errors: list[str] = []
    prefix = source_name

    if not isinstance(data, dict):
        return [f"{prefix}: root JSON value must be an object"]

    version = data.get("version")
    if not _is_int(version) or version != SCHEMA_VERSION:
        errors.append(f"{prefix}: version must be {SCHEMA_VERSION}, got {version!r}")

    op_id = data.get("id")
    if not _is_non_empty_str(op_id) or not SLUG_RE.match(op_id) or _utf8_len(op_id) > MAX_ID_BYTES:
        errors.append(
            f"{prefix}: id must be a non-empty slug (<= {MAX_ID_BYTES} bytes), got {op_id!r}"
        )

    title = data.get("title")
    if not _is_non_empty_str(title) or _utf8_len(title) > MAX_TITLE_BYTES:
        errors.append(f"{prefix}: title must be a non-empty string (<= {MAX_TITLE_BYTES} bytes)")

    theatre = data.get("theatre")
    if not _is_non_empty_str(theatre) or _utf8_len(theatre) > MAX_THEATRE_BYTES:
        errors.append(f"{prefix}: theatre must be a non-empty string (<= {MAX_THEATRE_BYTES} bytes)")

    for req_key in ("titleKey", "briefingKey"):
        key_val = data.get(req_key)
        if not _is_non_empty_str(key_val) or _utf8_len(key_val) > MAX_TITLE_BYTES:
            errors.append(f"{prefix}: {req_key} must be a non-empty string (<= {MAX_TITLE_BYTES} bytes)")

    mission_date_raw = data.get("missionDate")
    mission_date = _parse_iso_date(mission_date_raw)
    if mission_date is None:
        errors.append(f"{prefix}: missionDate must be an ISO YYYY-MM-DD date, got {mission_date_raw!r}")

    utc_hour = data.get("utcStartHour")
    if not _is_number(utc_hour) or not (0.0 <= float(utc_hour) < 24.0):
        errors.append(f"{prefix}: utcStartHour must be in [0, 24), got {utc_hour!r}")

    duration_s = data.get("durationSeconds")
    if not _is_number(duration_s) or not (0.0 < float(duration_s) <= MAX_DURATION_SECONDS):
        errors.append(
            f"{prefix}: durationSeconds must be in (0, {int(MAX_DURATION_SECONDS)}], got {duration_s!r}"
        )

    if "debriefSeconds" in data and data["debriefSeconds"] is not None:
        debrief_s = data["debriefSeconds"]
        if not _is_number(debrief_s) or float(debrief_s) < 0.0:
            errors.append(f"{prefix}: debriefSeconds must be >= 0, got {debrief_s!r}")

    ao_bounds = _validate_ao_bounds(data.get("aoBounds"), prefix, errors)
    _validate_weather(data.get("weather"), catalogs, prefix, errors)

    sectors_raw = data.get("sectors", [])
    sector_count = len(sectors_raw) if isinstance(sectors_raw, list) else 0

    # Coalitions
    coalitions_raw = data.get("coalitions")
    coalition_ids: set[str] = set()
    if not isinstance(coalitions_raw, list) or not (2 <= len(coalitions_raw) <= MAX_COALITIONS):
        errors.append(f"{prefix}: coalitions must contain 2..{MAX_COALITIONS} coalitions")
    else:
        for idx, col in enumerate(coalitions_raw):
            c_prefix = f"{prefix}.coalitions[{idx}]"
            if not isinstance(col, dict):
                errors.append(f"{c_prefix}: coalition must be an object")
                continue
            cid = col.get("id")
            if not _is_non_empty_str(cid) or not SLUG_RE.match(cid):
                errors.append(f"{c_prefix}: id must be a non-empty slug")
                continue
            if cid in coalition_ids:
                errors.append(f"{c_prefix}: duplicate coalition id '{cid}'")
            coalition_ids.add(cid)
            if not _is_non_empty_str(col.get("displayName")):
                errors.append(f"{c_prefix}: displayName must be a non-empty string")
            tickets = col.get("initialTickets")
            if not _is_int(tickets) or not (1 <= tickets <= MAX_TICKETS):
                errors.append(f"{c_prefix}: initialTickets must be an integer in 1..{MAX_TICKETS}")
            sector_goal = col.get("sectorGoal", 0)
            if sector_goal is not None:
                if not _is_int(sector_goal) or not (0 <= sector_goal <= MAX_SECTORS):
                    errors.append(f"{c_prefix}: sectorGoal must be an integer in 0..{MAX_SECTORS}")
                elif sector_goal > sector_count:
                    errors.append(
                        f"{c_prefix}: sectorGoal ({sector_goal}) exceeds sectors count ({sector_count})"
                    )

    # Airfields
    airfields_raw = data.get("airfields")
    op_airfield_ids: set[str] = set()
    airfield_coalition: dict[str, str] = {}
    airfields_by_coalition = {cid: 0 for cid in coalition_ids}
    ground_spawn_by_coalition = {cid: 0 for cid in coalition_ids}
    unlimited_by_coalition = {cid: 0 for cid in coalition_ids}

    if not isinstance(airfields_raw, list) or not (2 <= len(airfields_raw) <= MAX_AIRFIELDS):
        errors.append(f"{prefix}: airfields must contain 2..{MAX_AIRFIELDS} entries")
    else:
        for idx, af in enumerate(airfields_raw):
            af_prefix = f"{prefix}.airfields[{idx}]"
            if not isinstance(af, dict):
                errors.append(f"{af_prefix}: airfield entry must be an object")
                continue
            af_id = af.get("airfieldId")
            if not _is_non_empty_str(af_id):
                errors.append(f"{af_prefix}: airfieldId must be a non-empty string")
                continue
            if af_id in op_airfield_ids:
                errors.append(f"{af_prefix}: duplicate airfieldId '{af_id}'")
            op_airfield_ids.add(af_id)

            cat_af = catalogs.airfields.get(af_id)
            if cat_af is None:
                errors.append(f"{af_prefix}: unknown airfieldId '{af_id}' (not in airfields.json)")
            else:
                if mission_date is not None and not _is_active_on_date(cat_af, mission_date):
                    errors.append(
                        f"{af_prefix}: airfield '{af_id}' is not active on {mission_date.isoformat()} "
                        f"(active {cat_af.get('activeFrom')}..{cat_af.get('activeTo')})"
                    )
                if ao_bounds is not None and _is_number(cat_af.get("lat")) and _is_number(cat_af.get("lon")):
                    af_lat, af_lon = float(cat_af["lat"]), float(cat_af["lon"])
                    if not _in_bounds(
                        af_lat,
                        af_lon,
                        ao_bounds,
                        margin_lat=AIRFIELD_AO_MARGIN_LAT_DEG,
                        margin_lon=AIRFIELD_AO_MARGIN_LON_DEG,
                    ):
                        errors.append(
                            f"{af_prefix}: airfield '{af_id}' ({af_lat:.4f}, {af_lon:.4f}) is far outside aoBounds"
                        )

            coalition = af.get("coalition")
            if not isinstance(coalition, str) or coalition not in coalition_ids:
                errors.append(f"{af_prefix}: unknown coalition {coalition!r}")
                coalition_key = ""
            else:
                coalition_key = coalition
                airfield_coalition[af_id] = coalition
                airfields_by_coalition[coalition] += 1

            tier = af.get("tier")
            if tier not in VALID_TIERS:
                errors.append(f"{af_prefix}: invalid tier {tier!r} (expected one of {sorted(VALID_TIERS)})")
            elif cat_af is not None:
                min_len = MIN_RUNWAY_LENGTH_BY_TIER[tier]
                max_len = _max_runway_length_m(cat_af)
                if max_len < min_len:
                    errors.append(
                        f"{af_prefix}: airfield '{af_id}' runway length {max_len:.0f} m is below "
                        f"minimum {min_len:.0f} m for tier '{tier}'"
                    )

            spawn_modes = af.get("spawnModes")
            has_air_gate_mode = False
            has_ground_mode = False
            if not isinstance(spawn_modes, list) or not spawn_modes:
                errors.append(f"{af_prefix}: spawnModes must be a non-empty list")
            else:
                seen_modes: set[str] = set()
                for mode in spawn_modes:
                    if not isinstance(mode, str) or mode not in VALID_SPAWN_MODES:
                        errors.append(
                            f"{af_prefix}: invalid spawnMode {mode!r} "
                            f"(expected one of {sorted(VALID_SPAWN_MODES)})"
                        )
                        continue
                    if mode in seen_modes:
                        errors.append(f"{af_prefix}: duplicate spawnMode '{mode}'")
                    seen_modes.add(mode)
                    if mode in AIR_GATE_SPAWN_MODES:
                        has_air_gate_mode = True
                    if mode in GROUND_SPAWN_MODES:
                        has_ground_mode = True
            if has_ground_mode and coalition_key:
                ground_spawn_by_coalition[coalition_key] += 1

            gate = af.get("airSpawnGate")
            if has_air_gate_mode and gate is None:
                errors.append(f"{af_prefix}: spawnModes includes air_gate but airSpawnGate is null")
            if gate is not None:
                _validate_air_spawn_gate(gate, af_prefix, ao_bounds, errors)

            _validate_planeset(
                af.get("planeset"),
                coalition_key,
                catalogs,
                af_prefix,
                unlimited_by_coalition,
                errors,
            )

    for cid in sorted(coalition_ids):
        if airfields_by_coalition[cid] < 1:
            errors.append(f"{prefix}: coalition '{cid}' must have at least 1 airfield")
        if ground_spawn_by_coalition[cid] < 1:
            errors.append(f"{prefix}: coalition '{cid}' must have at least 1 ground-spawnable airfield (apron/runway)")
        if unlimited_by_coalition[cid] < 1:
            errors.append(f"{prefix}: coalition '{cid}' must have at least 1 unlimited aircraft (maxStock: -1)")

    # Sectors (optional, <= MAX_SECTORS)
    sector_ids: set[str] = set()
    if sectors_raw is not None:
        if not isinstance(sectors_raw, list) or len(sectors_raw) > MAX_SECTORS:
            errors.append(f"{prefix}: sectors must be a list of at most {MAX_SECTORS} entries")
        else:
            for idx, sec in enumerate(sectors_raw):
                s_prefix = f"{prefix}.sectors[{idx}]"
                if not isinstance(sec, dict):
                    errors.append(f"{s_prefix}: sector must be an object")
                    continue
                sid = sec.get("id")
                if not _is_non_empty_str(sid) or not SLUG_RE.match(sid):
                    errors.append(f"{s_prefix}: id must be a non-empty slug")
                else:
                    if sid in sector_ids:
                        errors.append(f"{s_prefix}: duplicate sector id '{sid}'")
                    sector_ids.add(sid)
                if not _is_non_empty_str(sec.get("name")):
                    errors.append(f"{s_prefix}: name must be a non-empty string")
                owner = sec.get("owner")
                if not isinstance(owner, str) or (owner != "" and owner not in coalition_ids):
                    errors.append(f"{s_prefix}: unknown sector owner {owner!r}")
                if "contested" in sec and sec["contested"] is not None and not isinstance(sec["contested"], bool):
                    errors.append(f"{s_prefix}: contested must be a boolean")
                sec_lat_ok = _is_number(sec.get("lat")) and (-90.0 <= float(sec["lat"]) <= 90.0)
                sec_lon_ok = _is_number(sec.get("lon")) and (-180.0 <= float(sec["lon"]) <= 180.0)
                if not sec_lat_ok:
                    errors.append(f"{s_prefix}: lat out of range")
                if not sec_lon_ok:
                    errors.append(f"{s_prefix}: lon out of range")
                if (
                    sec_lat_ok
                    and sec_lon_ok
                    and ao_bounds is not None
                    and not _in_bounds(float(sec["lat"]), float(sec["lon"]), ao_bounds)
                ):
                    errors.append(
                        f"{s_prefix}: sector ({float(sec['lat']):.4f}, {float(sec['lon']):.4f}) lies outside aoBounds"
                    )
                if not _is_number(sec.get("radiusKm")) or not (0.0 < float(sec["radiusKm"]) <= MAX_SECTOR_RADIUS_KM):
                    errors.append(f"{s_prefix}: radiusKm must be in (0, {MAX_SECTOR_RADIUS_KM}]")
                sec_afs = sec.get("airfieldIds", [])
                if sec_afs is not None:
                    if not isinstance(sec_afs, list):
                        errors.append(f"{s_prefix}: airfieldIds must be a list")
                    else:
                        for af_ref in sec_afs:
                            if not isinstance(af_ref, str) or af_ref not in op_airfield_ids:
                                errors.append(f"{s_prefix}: airfieldId '{af_ref}' not present in operation airfields")

    # Static targets (optional, <= MAX_STATIC_TARGETS)
    targets_raw = data.get("staticTargets", [])
    target_ids: set[str] = set()
    if targets_raw is not None:
        if not isinstance(targets_raw, list) or len(targets_raw) > MAX_STATIC_TARGETS:
            errors.append(f"{prefix}: staticTargets must be a list of at most {MAX_STATIC_TARGETS} entries")
        else:
            for idx, target in enumerate(targets_raw):
                t_prefix = f"{prefix}.staticTargets[{idx}]"
                if not isinstance(target, dict):
                    errors.append(f"{t_prefix}: static target must be an object")
                    continue
                tid = target.get("id")
                if not _is_non_empty_str(tid) or not SLUG_RE.match(tid):
                    errors.append(f"{t_prefix}: id must be a non-empty slug")
                else:
                    if tid in target_ids:
                        errors.append(f"{t_prefix}: duplicate static target id '{tid}'")
                    target_ids.add(tid)
                if not _is_non_empty_str(target.get("name")):
                    errors.append(f"{t_prefix}: name must be a non-empty string")
                kind = target.get("kind")
                if kind not in VALID_TARGET_KINDS:
                    errors.append(
                        f"{t_prefix}: invalid kind {kind!r} (expected one of {sorted(VALID_TARGET_KINDS)})"
                    )
                coalition = target.get("coalition")
                if not isinstance(coalition, str) or coalition not in coalition_ids:
                    errors.append(f"{t_prefix}: unknown coalition {coalition!r}")
                tgt_lat_ok = _is_number(target.get("lat")) and (-90.0 <= float(target["lat"]) <= 90.0)
                tgt_lon_ok = _is_number(target.get("lon")) and (-180.0 <= float(target["lon"]) <= 180.0)
                if not tgt_lat_ok:
                    errors.append(f"{t_prefix}: lat out of range")
                if not tgt_lon_ok:
                    errors.append(f"{t_prefix}: lon out of range")
                if (
                    tgt_lat_ok
                    and tgt_lon_ok
                    and ao_bounds is not None
                    and not _in_bounds(float(target["lat"]), float(target["lon"]), ao_bounds)
                ):
                    errors.append(
                        f"{t_prefix}: static target ({float(target['lat']):.4f}, {float(target['lon']):.4f}) lies outside aoBounds"
                    )
                ticket_val = target.get("ticketValue")
                if not _is_int(ticket_val) or not (0 <= ticket_val <= MAX_TARGET_TICKET_VALUE):
                    errors.append(
                        f"{t_prefix}: ticketValue must be an integer in 0..{MAX_TARGET_TICKET_VALUE}"
                    )
                sec_id = target.get("sectorId")
                if sec_id is not None and sec_id != "":
                    if not isinstance(sec_id, str) or sec_id not in sector_ids:
                        errors.append(f"{t_prefix}: unknown sectorId {sec_id!r}")
                target_af_id = target.get("airfieldId")
                if target_af_id is not None and target_af_id != "":
                    if not isinstance(target_af_id, str) or target_af_id not in op_airfield_ids:
                        errors.append(f"{t_prefix}: unknown airfieldId {target_af_id!r}")
                if "radiusMeters" in target and target["radiusMeters"] is not None:
                    if not _is_number(target["radiusMeters"]) or float(target["radiusMeters"]) <= 0.0:
                        errors.append(f"{t_prefix}: radiusMeters must be > 0")

                fac_id = target.get("facilityId", 0)
                if fac_id is not None:
                    if not _is_int(fac_id) or fac_id < 0:
                        errors.append(f"{t_prefix}: facilityId must be a non-negative integer")
                    elif fac_id > 0:
                        fac = catalogs.facilities.get(fac_id)
                        if fac is None:
                            errors.append(
                                f"{t_prefix}: unknown facilityId {fac_id} (not in strategic_facilities.json)"
                            )
                        elif mission_date is not None and not _is_active_on_date(fac, mission_date):
                            errors.append(
                                f"{t_prefix}: facilityId {fac_id} ('{fac.get('slug')}') is not active on "
                                f"{mission_date.isoformat()} (active {fac.get('activeFrom')}..{fac.get('activeTo')})"
                            )

                aaa_id = target.get("aaaSiteId", 0)
                if aaa_id is not None:
                    if not _is_int(aaa_id) or aaa_id < 0:
                        errors.append(f"{t_prefix}: aaaSiteId must be a non-negative integer")
                    elif aaa_id > 0:
                        site = catalogs.aaa_sites.get(aaa_id)
                        if site is None:
                            errors.append(f"{t_prefix}: unknown aaaSiteId {aaa_id} (not in aaa_sites.json)")
                        elif mission_date is not None and not _is_active_on_date(site, mission_date):
                            errors.append(
                                f"{t_prefix}: aaaSiteId {aaa_id} ('{site.get('slug')}') is not active on "
                                f"{mission_date.isoformat()} (active {site.get('activeFrom')}..{site.get('activeTo')})"
                            )

    # Optional Spec 0143 / Spec 0147 mission profile, mission pace, default play mode, Co-op coalition, and AI tuning
    profile = data.get("missionProfile")
    if profile is not None:
        if not isinstance(profile, str) or profile not in VALID_MISSION_PROFILES:
            errors.append(
                f"{prefix}: invalid missionProfile {profile!r} "
                f"(expected one of {sorted(VALID_MISSION_PROFILES)})"
            )
    pace = data.get("missionPace")
    if pace is not None:
        if not isinstance(pace, str) or pace not in VALID_MISSION_PACES:
            errors.append(
                f"{prefix}: invalid missionPace {pace!r} "
                f"(expected one of {sorted(VALID_MISSION_PACES)})"
            )
    play_mode = data.get("defaultPlayMode")
    if play_mode is not None:
        if not isinstance(play_mode, str) or play_mode not in VALID_PLAY_MODES:
            errors.append(
                f"{prefix}: invalid defaultPlayMode {play_mode!r} "
                f"(expected one of {sorted(VALID_PLAY_MODES)})"
            )
    coop_col = data.get("defaultCoopCoalition")
    if coop_col is not None and coop_col != "":
        if not isinstance(coop_col, str) or coop_col not in coalition_ids:
            errors.append(f"{prefix}: defaultCoopCoalition {coop_col!r} references unknown coalition")
    ai_tuning = data.get("aiTuning")
    if ai_tuning is not None:
        if not isinstance(ai_tuning, dict):
            errors.append(f"{prefix}: aiTuning must be an object")
        else:
            ws = ai_tuning.get("bomberWaveSize")
            if ws is not None and (not _is_int(ws) or not (0 <= ws <= 16)):
                errors.append(f"{prefix}: aiTuning.bomberWaveSize must be an integer in 0..16")
            mw = ai_tuning.get("maxConcurrentBomberWaves")
            if mw is not None and (not _is_int(mw) or not (0 <= mw <= 3)):
                errors.append(f"{prefix}: aiTuning.maxConcurrentBomberWaves must be an integer in 0..3")
            if _is_int(mw) and mw > 0 and _is_int(ws) and ws < 1:
                errors.append(f"{prefix}: aiTuning.bomberWaveSize must be >= 1 when maxConcurrentBomberWaves > 0")
            atk = ai_tuning.get("bomberAttackerCoalition")
            if atk is not None and atk != "" and (not isinstance(atk, str) or atk not in coalition_ids):
                errors.append(f"{prefix}: aiTuning.bomberAttackerCoalition {atk!r} references unknown coalition")
            tm = ai_tuning.get("airCombatTempoMultiplier")
            if tm is not None and (not _is_number(tm) or not (0.5 <= float(tm) <= 3.0)):
                errors.append(f"{prefix}: aiTuning.airCombatTempoMultiplier must be in [0.5, 3.0]")
            kd = ai_tuning.get("airKillTicketDrain")
            if kd is not None and (not _is_int(kd) or not (0 <= kd <= 100)):
                errors.append(f"{prefix}: aiTuning.airKillTicketDrain must be an integer in 0..100")
            ps = ai_tuning.get("preferredDefaultSpawn")
            if ps is not None and ps != "" and (not isinstance(ps, str) or ps not in VALID_SPAWN_MODES):
                errors.append(f"{prefix}: aiTuning.preferredDefaultSpawn {ps!r} invalid")
            aaa_int = ai_tuning.get("aaaIntensity")
            if aaa_int is not None and aaa_int != "" and (not isinstance(aaa_int, str) or aaa_int not in VALID_AAA_INTENSITIES):
                errors.append(f"{prefix}: aiTuning.aaaIntensity {aaa_int!r} invalid (expected one of {sorted(VALID_AAA_INTENSITIES)})")
            for bfield in ("autoRespawn", "missionAssignedAircraft", "autoDeployOnJoin"):
                bval = ai_tuning.get(bfield)
                if bval is not None and not isinstance(bval, bool):
                    errors.append(f"{prefix}: aiTuning.{bfield} must be a boolean")
            ard = ai_tuning.get("autoRespawnDelaySeconds")
            if ard is not None and (not _is_number(ard) or not (0.5 <= float(ard) <= 30.0)):
                errors.append(f"{prefix}: aiTuning.autoRespawnDelaySeconds must be in [0.5, 30.0]")
            mst = ai_tuning.get("maxSpawnToTargetSeconds")
            if mst is not None and (not _is_number(mst) or not (0.0 < float(mst) <= 300.0)):
                errors.append(f"{prefix}: aiTuning.maxSpawnToTargetSeconds must be in (0, 300.0]")

    if profile == "blitz_wave_defense":
        _validate_blitz_wave_defense(data, coalition_ids, prefix, errors)

    # Logistics links (optional, Spec 0129)
    if "logisticsLinks" in data and data["logisticsLinks"] is not None:
        _validate_logistics_links(
            data["logisticsLinks"],
            coalition_ids,
            op_airfield_ids,
            airfield_coalition,
            target_ids,
            prefix,
            errors,
        )

    # WW2 VFR flyable-weather check across every operation airfield and AO center.
    weather_raw = data.get("weather")
    preset_name = weather_raw.get("preset") if isinstance(weather_raw, dict) else None
    if isinstance(preset_name, str) and preset_name in catalogs.weather_preset_specs:
        weather_pts: list[tuple[str, float, float]] = []
        for af_id in sorted(op_airfield_ids):
            af_cat = catalogs.airfields.get(af_id)
            if af_cat is not None and _is_number(af_cat.get("lat")) and _is_number(af_cat.get("lon")):
                weather_pts.append((af_id, float(af_cat["lat"]), float(af_cat["lon"])))
        if ao_bounds is not None:
            weather_pts.append(
                ("ao-center", 0.5 * (ao_bounds[0] + ao_bounds[1]), 0.5 * (ao_bounds[2] + ao_bounds[3]))
            )
        errors.extend(
            validate_operation_weather_flyability(
                preset_name, catalogs.weather_preset_specs[preset_name], weather_pts, prefix
            )
        )

    return errors


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    rlat1, rlat2 = math.radians(lat1), math.radians(lat2)
    dlat, dlon = rlat2 - rlat1, math.radians(lon2 - lon1)
    a = math.sin(0.5 * dlat) ** 2 + math.cos(rlat1) * math.cos(rlat2) * math.sin(0.5 * dlon) ** 2
    return 2.0 * 6_371_000.0 * math.asin(min(1.0, math.sqrt(a)))


def _validate_blitz_wave_defense(data: dict[str, Any], coalition_ids: set[str], prefix: str, errors: list[str]) -> None:
    dur = data.get("durationSeconds")
    if _is_number(dur) and not (300.0 <= float(dur) <= 360.0):
        errors.append(f"{prefix}: blitz_wave_defense durationSeconds must be in [300, 360], got {dur!r}")
    deb = data.get("debriefSeconds")
    if not _is_number(deb) or not (5.0 <= float(deb) <= 20.0):
        errors.append(f"{prefix}: blitz_wave_defense debriefSeconds must be in [5, 20], got {deb!r}")
    if data.get("missionPace") not in (None, "blitz"):
        errors.append(f"{prefix}: blitz_wave_defense missionPace must be 'blitz'")
    ai = data.get("aiTuning") if isinstance(data.get("aiTuning"), dict) else {}
    aaa = ai.get("aaaIntensity", "light")
    if aaa not in ("off", "light"):
        errors.append(f"{prefix}: blitz_wave_defense aiTuning.aaaIntensity must be 'light' or 'off', got {aaa!r}")
    for flag in ("autoRespawn", "missionAssignedAircraft", "autoDeployOnJoin"):
        if ai.get(flag) is False:
            errors.append(f"{prefix}: blitz_wave_defense requires aiTuning.{flag} == true")
    max_s = float(ai["maxSpawnToTargetSeconds"]) if _is_number(ai.get("maxSpawnToTargetSeconds")) else 40.0
    if max_s > 40.0:
        errors.append(f"{prefix}: blitz_wave_defense aiTuning.maxSpawnToTargetSeconds must be <= 40, got {max_s:g}")
    atk = ai.get("bomberAttackerCoalition") or ""
    defender = data.get("defaultCoopCoalition") or next((c for c in sorted(coalition_ids) if c != atk), "")
    afs = data.get("airfields") if isinstance(data.get("airfields"), list) else []
    tgts = [t for t in (data.get("staticTargets") or []) if isinstance(t, dict) and t.get("coalition") == defender]
    if not tgts:
        errors.append(f"{prefix}: blitz_wave_defense requires >= 1 defended staticTarget for coalition '{defender}'")
        return
    def_gates = [a for a in afs if isinstance(a, dict) and a.get("coalition") == defender and isinstance(a.get("airSpawnGate"), dict)]
    if not def_gates:
        errors.append(f"{prefix}: blitz_wave_defense requires >= 1 defender airSpawnGate for '{defender}'")
    for af in def_gates:
        g = af["airSpawnGate"]
        if not (_is_number(g.get("altitudeM")) and 500.0 <= float(g["altitudeM"]) <= 2500.0):
            errors.append(f"{prefix}: blitz defender airSpawnGate on '{af.get('airfieldId')}' must be 500..2500 m")
        if _is_number(g.get("lat")) and _is_number(g.get("lon")) and _is_number(g.get("speedMs")) and float(g["speedMs"]) > 0:
            best_s = min(
                _haversine_m(float(g["lat"]), float(g["lon"]), float(t["lat"]), float(t["lon"])) / float(g["speedMs"])
                for t in tgts if _is_number(t.get("lat")) and _is_number(t.get("lon"))
            )
            if best_s > max_s:
                errors.append(
                    f"{prefix}: blitz defender gate on '{af.get('airfieldId')}' is {best_s:.1f}s from nearest defended target (> {max_s:.0f}s)"
                )
    atk_afs = [a for a in afs if isinstance(a, dict) and a.get("coalition") == atk]
    if not any(isinstance(a.get("airSpawnGate"), dict) and _is_number(a["airSpawnGate"].get("altitudeM")) and float(a["airSpawnGate"]["altitudeM"]) <= 2500.0 for a in atk_afs):
        errors.append(f"{prefix}: blitz attacker coalition '{atk}' requires an airSpawnGate at <= 2500 m")
    if not any(
        any(any(tok in lo.lower() for tok in BLITZ_ORDNANCE_TOKENS) for lo in (p.get("allowedLoadouts") or []) if isinstance(lo, str))
        for a in atk_afs for p in (a.get("planeset") or []) if isinstance(p, dict)
    ):
        errors.append(f"{prefix}: blitz attacker coalition '{atk}' requires ordnance-equipped strike/bomber planeset")


def validate_playlist(
    data: Any,
    source_name: str,
    known_operation_ids: set[str] | None = None,
) -> list[str]:
    """Validate one parsed ``*-playlist.json`` dictionary and return error strings."""
    errors: list[str] = []
    prefix = source_name

    if not isinstance(data, dict):
        return [f"{prefix}: playlist root JSON value must be an object"]

    version = data.get("version")
    if not _is_int(version) or version != SCHEMA_VERSION:
        errors.append(f"{prefix}: playlist version must be {SCHEMA_VERSION}, got {version!r}")

    pid = data.get("id")
    if not _is_non_empty_str(pid) or not SLUG_RE.match(pid) or _utf8_len(pid) > MAX_ID_BYTES:
        errors.append(
            f"{prefix}: playlist id must be a non-empty slug (<= {MAX_ID_BYTES} bytes), got {pid!r}"
        )

    if "title" in data and data["title"] is not None:
        title = data["title"]
        if not _is_non_empty_str(title) or _utf8_len(title) > MAX_TITLE_BYTES:
            errors.append(
                f"{prefix}: playlist title must be a non-empty string (<= {MAX_TITLE_BYTES} bytes)"
            )

    loop = data.get("loop")
    if not isinstance(loop, bool):
        errors.append(f"{prefix}: playlist loop must be a boolean, got {loop!r}")

    ops_raw = data.get("operations")
    if not isinstance(ops_raw, list) or not (1 <= len(ops_raw) <= MAX_PLAYLIST_ENTRIES):
        errors.append(
            f"{prefix}: playlist operations must be a non-empty list of 1..{MAX_PLAYLIST_ENTRIES} operation slugs"
        )
        return errors

    seen_ops: set[str] = set()
    for idx, op_slug in enumerate(ops_raw):
        o_prefix = f"{prefix}.operations[{idx}]"
        if not _is_non_empty_str(op_slug) or not SLUG_RE.match(op_slug) or _utf8_len(op_slug) > MAX_ID_BYTES:
            errors.append(
                f"{o_prefix}: operation slug must be a non-empty slug (<= {MAX_ID_BYTES} bytes), got {op_slug!r}"
            )
            continue
        if op_slug in seen_ops:
            errors.append(f"{o_prefix}: duplicate operation id '{op_slug}' in playlist")
            continue
        seen_ops.add(op_slug)
        if known_operation_ids is not None and op_slug not in known_operation_ids:
            errors.append(
                f"{o_prefix}: unknown operation id '{op_slug}' (no matching operation JSON file)"
            )

    return errors


def validate_operations_and_playlists_dir(
    operations_dir: Path = DEFAULT_OPERATIONS_DIR,
    catalogs: AssetCatalogs | None = None,
) -> tuple[list[str], int, int]:
    """Validate all operation and ``*-playlist.json`` files in ``operations_dir``."""
    if catalogs is None:
        catalogs = load_asset_catalogs()

    if not operations_dir.is_dir():
        return [f"operations directory does not exist: {operations_dir}"], 0, 0

    all_files = sorted(operations_dir.glob("*.json"))
    op_files = [p for p in all_files if not is_playlist_filename(p)]
    playlist_files = [p for p in all_files if is_playlist_filename(p)]
    if not op_files:
        return [f"no operation JSON files found in {operations_dir}"], 0, len(playlist_files)

    errors: list[str] = []
    seen_op_ids: dict[str, Path] = {}
    clean_op_ids: set[str] = set()
    for path in op_files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"{path.name}: invalid JSON ({exc})")
            continue
        file_errors = validate_operation(data, path.name, catalogs)
        errors.extend(file_errors)
        if isinstance(data, dict) and _is_non_empty_str(data.get("id")):
            op_id = data["id"]
            if op_id in seen_op_ids:
                errors.append(
                    f"{path.name}: duplicate operation id '{op_id}' "
                    f"(already defined in {seen_op_ids[op_id].name})"
                )
            else:
                seen_op_ids[op_id] = path
                if not file_errors:
                    clean_op_ids.add(op_id)

    seen_playlist_ids: dict[str, Path] = {}
    known_op_ids = set(seen_op_ids.keys())
    for path in playlist_files:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"{path.name}: invalid JSON ({exc})")
            continue
        p_errors = validate_playlist(data, path.name, known_operation_ids=known_op_ids)
        errors.extend(p_errors)
        if isinstance(data, dict):
            pid = data.get("id")
            if _is_non_empty_str(pid):
                if pid in seen_playlist_ids:
                    errors.append(
                        f"{path.name}: duplicate playlist id '{pid}' "
                        f"(already defined in {seen_playlist_ids[pid].name})"
                    )
                else:
                    seen_playlist_ids[pid] = path
            ops = data.get("operations")
            if isinstance(ops, list):
                for op_slug in ops:
                    if isinstance(op_slug, str) and op_slug in known_op_ids and op_slug not in clean_op_ids:
                        errors.append(
                            f"{path.name}: referenced operation '{op_slug}' failed validation"
                        )

    return errors, len(op_files), len(playlist_files)


def validate_operations_dir(
    operations_dir: Path = DEFAULT_OPERATIONS_DIR,
    catalogs: AssetCatalogs | None = None,
) -> tuple[list[str], int]:
    """Validate all operation and playlist ``*.json`` files in ``operations_dir``."""
    errors, op_count, _ = validate_operations_and_playlists_dir(operations_dir, catalogs)
    return errors, op_count


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate Iron Skies online theatre operation and playlist JSON files."
    )
    parser.add_argument(
        "--operations-dir",
        type=Path,
        default=DEFAULT_OPERATIONS_DIR,
        help="Directory containing online operation and playlist JSON files (default: game/assets/online_operations).",
    )
    args = parser.parse_args(argv)

    catalogs = load_asset_catalogs()
    errors, op_count, playlist_count = validate_operations_and_playlists_dir(args.operations_dir, catalogs)
    if errors:
        print(
            f"ONLINE OPERATIONS CHECK FAILED ({len(errors)} error(s) across "
            f"{op_count} operation file(s) and {playlist_count} playlist file(s)):"
        )
        for err in errors:
            print(f"  - {err}")
        return 1

    print(
        f"ONLINE OPERATIONS OK: {op_count} operation file(s) and "
        f"{playlist_count} playlist file(s) validated cleanly."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
