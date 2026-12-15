#!/usr/bin/env python3
"""Build optional 2-4 m/px open-portal airfield ortho packs (Spec 0047 C2-W3).

Downloads and packs small local ortho patches centered on selected period
airfields from verified open-licence government WMS portals or Copernicus S2GM,
writing atomic ``<airfield_id>.jpg.bin`` images and a SHA-256 ``manifest.json``
loaded at runtime by ``AirfieldOrthoPack``.

Generated packs stay optional and git-ignored (ADR-0013) so the core distribution
stays within ~10 GB.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import io
import json
import math
from pathlib import Path
import sys
import tempfile
import urllib.parse
import urllib.request

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
AIRFIELDS_JSON = ROOT / "game" / "assets" / "airfields" / "airfields.json"
TERRAIN_ROOT = ROOT / "game" / "assets" / "terrain"
DEFAULT_OUT = TERRAIN_ROOT / "airfield-ortho-1944"

USER_AGENT = "IronSkies-reference-fetch/1.0 (open-source flight sim; contact via repo)"

ALLOWED_LICENCES = frozenset({
    "Etalab Open Licence 2.0",
    "dl-de/by-2-0",
    "CC BY 4.0",
    "CC0",
    "PD",
    "Copernicus Sentinel data",
})
FORBIDDEN_LICENCE_TOKENS = ("NC", "ND", "SA", "PROPRIETARY", "ALL RIGHTS RESERVED")


@dataclass(frozen=True)
class OrthoSourceSpec:
    source_id: str
    url: str
    layers: str
    crs: str
    licence: str
    attribution: str
    lat_min: float
    lat_max: float
    lon_min: float
    lon_max: float
    default_resolution_m: float


SOURCES: dict[str, OrthoSourceSpec] = {
    "ign-bdortho": OrthoSourceSpec(
        source_id="ign-bdortho",
        url="https://data.geopf.fr/wms-r/wms",
        layers="ORTHOIMAGERY.ORTHOPHOTOS",
        crs="CRS:84",
        licence="Etalab Open Licence 2.0",
        attribution="IGN BD ORTHO (Licence Ouverte / Etalab 2.0)",
        lat_min=41.0,
        lat_max=51.12,
        lon_min=-5.5,
        lon_max=9.8,
        default_resolution_m=2.0,
    ),
    "nrw-dop": OrthoSourceSpec(
        source_id="nrw-dop",
        url="https://www.wms.nrw.de/geobasis/wms_nw_dop",
        layers="nw_dop_rgb",
        crs="CRS:84",
        licence="dl-de/by-2-0",
        attribution="Geobasis NRW DOP (Datenlizenz Deutschland - Namensnennung 2.0)",
        lat_min=50.3,
        lat_max=52.6,
        lon_min=5.8,
        lon_max=9.5,
        default_resolution_m=2.0,
    ),
    "s2gm": OrthoSourceSpec(
        source_id="s2gm",
        url="",
        layers="S2MSI_L3__MCQ",
        crs="EPSG:32630",
        licence="Copernicus Sentinel data",
        attribution="Contains modified Copernicus Sentinel data 2024-2025",
        lat_min=-60.0,
        lat_max=75.0,
        lon_min=-180.0,
        lon_max=180.0,
        default_resolution_m=10.0,
    ),
}


def validate_licence(licence: str) -> None:
    norm = licence.strip()
    if norm not in ALLOWED_LICENCES:
        raise ValueError(f"Unsupported or non-open licence '{licence}'")
    upper = norm.upper()
    for bad in FORBIDDEN_LICENCE_TOKENS:
        if bad in upper and norm != "Etalab Open Licence 2.0":
            raise ValueError(f"Forbidden licence restriction '{bad}' in '{licence}'")


def wgs84_to_utm30n(lat_deg: float, lon_deg: float) -> tuple[float, float]:
    """Convert WGS84 degrees to EPSG:32630 (UTM Zone 30N) easting/northing in metres."""
    a = 6378137.0
    f = 1.0 / 298.257223563
    e2 = f * (2.0 - f)
    ep2 = e2 / (1.0 - e2)
    k0 = 0.9996
    lon0 = math.radians(-3.0)

    phi = math.radians(lat_deg)
    lam = math.radians(lon_deg)
    sin_p = math.sin(phi)
    cos_p = math.cos(phi)
    tan_p = math.tan(phi)

    n = a / math.sqrt(1.0 - e2 * sin_p * sin_p)
    t = tan_p * tan_p
    c = ep2 * cos_p * cos_p
    big_a = cos_p * (lam - lon0)

    e4 = e2 * e2
    e6 = e4 * e2
    m = a * (
        (1.0 - e2 / 4.0 - 3.0 * e4 / 64.0 - 5.0 * e6 / 256.0) * phi
        - (3.0 * e2 / 8.0 + 3.0 * e4 / 32.0 + 45.0 * e6 / 1024.0) * math.sin(2.0 * phi)
        + (15.0 * e4 / 256.0 + 45.0 * e6 / 1024.0) * math.sin(4.0 * phi)
        - (35.0 * e6 / 3072.0) * math.sin(6.0 * phi)
    )

    easting = 500000.0 + k0 * n * (
        big_a
        + (1.0 - t + c) * (big_a ** 3) / 6.0
        + (5.0 - 18.0 * t + t * t + 72.0 * c - 58.0 * ep2) * (big_a ** 5) / 120.0
    )
    northing = k0 * (
        m
        + n
        * tan_p
        * (
            big_a * big_a / 2.0
            + (5.0 - t + 9.0 * c + 4.0 * c * c) * (big_a ** 4) / 24.0
            + (61.0 - 58.0 * t + t * t + 600.0 * c - 330.0 * ep2) * (big_a ** 6) / 720.0
        )
    )
    if lat_deg < 0.0:
        northing += 10000000.0
    return easting, northing


def read_theatre_origin(theatre_id: str) -> tuple[float, float]:
    meta_path = TERRAIN_ROOT / theatre_id / "meta.json"
    if meta_path.is_file():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        origin = meta.get("origin") or {}
        if "easting" in origin and "northing" in origin:
            return float(origin["easting"]), float(origin["northing"])
    return 691506.364, 5455241.9


def load_airfields(path: Path = AIRFIELDS_JSON) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return list(data.get("airfields", []))


def filter_airfields(
    items: list[dict],
    ids: list[str] | None = None,
    country: str | None = None,
    tier: int | None = None,
) -> list[dict]:
    wanted_ids = {i.strip().lower() for i in (ids or []) if i.strip()}
    out = []
    for af in items:
        af_id = str(af.get("id", "")).strip()
        if not af_id:
            continue
        if wanted_ids and af_id.lower() not in wanted_ids:
            continue
        if country and str(af.get("country", "")).strip().lower() != country.strip().lower():
            continue
        if tier is not None and int(af.get("tier", 99)) != tier:
            continue
        out.append(af)
    return out


def select_source(lat: float, lon: float, requested: str = "auto") -> OrthoSourceSpec:
    if requested != "auto":
        src = SOURCES[requested]
        validate_licence(src.licence)
        return src

    nrw = SOURCES["nrw-dop"]
    if nrw.lat_min <= lat <= nrw.lat_max and nrw.lon_min <= lon <= nrw.lon_max:
        validate_licence(nrw.licence)
        return nrw

    ign = SOURCES["ign-bdortho"]
    in_channel_uk = lat > 49.9 and lon < 1.4
    in_benelux = lat > 50.25 and lon > 2.65
    if (ign.lat_min <= lat <= ign.lat_max and ign.lon_min <= lon <= ign.lon_max
            and not in_channel_uk and not in_benelux):
        validate_licence(ign.licence)
        return ign

    fallback = SOURCES["s2gm"]
    validate_licence(fallback.licence)
    return fallback


def compute_wms_bbox_wgs84(lat: float, lon: float, extent_m: float) -> tuple[float, float, float, float]:
    """Return (west, south, east, north) WGS84 degrees for a square extent_m patch."""
    half = extent_m * 0.5
    dlat = math.degrees(half / 6378137.0)
    cos_lat = max(0.15, math.cos(math.radians(lat)))
    dlon = math.degrees(half / (6378137.0 * cos_lat))
    return lon - dlon, lat - dlat, lon + dlon, lat + dlat


def build_wms_url(src: OrthoSourceSpec, lat: float, lon: float, extent_m: float, size_px: int) -> str:
    w, s, e, n = compute_wms_bbox_wgs84(lat, lon, extent_m)
    params = {
        "SERVICE": "WMS",
        "VERSION": "1.3.0",
        "REQUEST": "GetMap",
        "LAYERS": src.layers,
        "STYLES": "",
        "CRS": src.crs,
        "BBOX": f"{w:.6f},{s:.6f},{e:.6f},{n:.6f}",
        "WIDTH": str(size_px),
        "HEIGHT": str(size_px),
        "FORMAT": "image/jpeg",
    }
    return f"{src.url}?{urllib.parse.urlencode(params)}"


def fetch_wms_image(url: str, timeout_s: float = 30.0) -> Image.Image:
    if "IronSkies-" not in USER_AGENT or "@" in USER_AGENT:
        raise ValueError("User-Agent must remain generic without personal identifiers")
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        raw = resp.read()
    img = Image.open(io.BytesIO(raw))
    return img.convert("RGB")


def fetch_s2gm_image(
    east: float, north: float, extent_m: float, size_px: int,
) -> Image.Image:
    sys.path.insert(0, str(ROOT / "tools"))
    import ortho_s2gm  # noqa: E402

    half = extent_m * 0.5
    arr = ortho_s2gm.render_region_rgb(
        east - half, north - half, east + half, north + half,
        out_width=size_px, out_height=size_px,
    )
    return Image.fromarray(arr, mode="RGB")


def write_airfield_patch(
    out_dir: Path,
    airfield: dict,
    img: Image.Image,
    src: OrthoSourceSpec,
    center_east: float,
    center_north: float,
    extent_m: float,
    resolution_m: float,
) -> dict:
    validate_licence(src.licence)
    out_dir.mkdir(parents=True, exist_ok=True)
    af_id = str(airfield["id"]).strip()
    file_name = f"{af_id}.jpg.bin"
    out_path = out_dir / file_name
    tmp_fd, tmp_name = tempfile.mkstemp(prefix=f".{af_id}.", suffix=".tmp", dir=out_dir)
    os_path = Path(tmp_name)
    try:
        with os_path.open("wb") as f:
            img.save(f, format="JPEG", quality=88, optimize=True)
        import os
        os.close(tmp_fd)
        digest = hashlib.sha256(os_path.read_bytes()).hexdigest()
        os_path.replace(out_path)
    except Exception:
        os_path.unlink(missing_ok=True)
        raise

    return {
        "id": af_id,
        "file": file_name,
        "centerEast": round(center_east, 3),
        "centerNorth": round(center_north, 3),
        "extentMeters": float(extent_m),
        "resolutionMeters": float(resolution_m),
        "sourceId": src.source_id,
        "licence": src.licence,
        "attribution": src.attribution,
        "sha256": digest,
    }


def write_manifest(out_dir: Path, theatre_id: str, entries_by_id: dict[str, dict]) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = {
        "version": 1,
        "theatre": theatre_id,
        "airfields": [entries_by_id[k] for k in sorted(entries_by_id)],
    }
    manifest_path = out_dir / "manifest.json"
    tmp_path = out_dir / ".manifest.json.tmp"
    tmp_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(manifest_path)
    return manifest_path


def run_self_test() -> None:
    validate_licence("Etalab Open Licence 2.0")
    validate_licence("dl-de/by-2-0")
    try:
        validate_licence("CC BY-NC-SA 4.0")
    except ValueError:
        pass
    else:
        raise AssertionError("Forbidden NC-SA licence was accepted")

    e_caen, n_caen = wgs84_to_utm30n(49.1733, -0.45)
    assert 650000.0 < e_caen < 720000.0, f"Unexpected UTM30N easting {e_caen}"
    assert 5440000.0 < n_caen < 5460000.0, f"Unexpected UTM30N northing {n_caen}"

    src_fr = select_source(49.17, -0.45, "auto")
    assert src_fr.source_id == "ign-bdortho"
    src_de = select_source(51.4, 7.2, "auto")
    assert src_de.source_id == "nrw-dop"
    src_uk = select_source(51.5, -0.1, "auto")
    assert src_uk.source_id == "s2gm"

    wms_url = build_wms_url(src_fr, 49.1733, -0.45, 4096.0, 1024)
    assert "ORTHOIMAGERY.ORTHOPHOTOS" in wms_url and "WIDTH=1024" in wms_url

    assert "IronSkies-" in USER_AGENT and "@" not in USER_AGENT

    with tempfile.TemporaryDirectory() as tmp:
        out_dir = Path(tmp) / "airfield-ortho-1944"
        img = Image.new("RGB", (64, 64), (82, 104, 74))
        af = {"id": "airfield-test", "lat": 49.1733, "lon": -0.45}
        entry = write_airfield_patch(out_dir, af, img, src_fr, 1000.0, 2000.0, 4096.0, 4.0)
        manifest_path = write_manifest(out_dir, "europe-1944", {entry["id"]: entry})
        loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert len(loaded["airfields"]) == 1
        bin_path = out_dir / loaded["airfields"][0]["file"]
        assert hashlib.sha256(bin_path.read_bytes()).hexdigest() == entry["sha256"]

    print("build_airfield_ortho self-test OK")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="List matching airfields")
    parser.add_argument("--plan", action="store_true", help="Print selected source and output size without downloading")
    parser.add_argument("--airfield", action="append", dest="airfields", help="Airfield ID (repeatable)")
    parser.add_argument("--country", help="Filter airfields by country")
    parser.add_argument("--tier", type=int, help="Filter airfields by tier (1, 2, 3)")
    parser.add_argument("--resolution", type=float, default=4.0, help="Target metres per pixel (default 4.0)")
    parser.add_argument("--extent-m", type=float, default=4096.0, help="Patch width/height in metres (default 4096)")
    parser.add_argument("--source", choices=("auto", *SOURCES.keys()), default="auto")
    parser.add_argument("--theatre", default="europe-1944")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()

    if args.self_test:
        run_self_test()
        return 0

    if args.resolution < 1.0 or args.resolution > 20.0:
        parser.error("--resolution must stay within [1.0, 20.0] m/px")
    if args.extent_m < 1024.0 or args.extent_m > 16384.0:
        parser.error("--extent-m must stay within [1024, 16384] m")

    size_px = max(256, min(4096, int(round(args.extent_m / args.resolution))))
    items = filter_airfields(load_airfields(), args.airfields, args.country, args.tier)

    if args.list:
        for af in items:
            src = select_source(float(af["lat"]), float(af["lon"]), args.source)
            print(f"{af['id']}\t{af.get('country', '')}\ttier={af.get('tier', '')}\tsrc={src.source_id}")
        print(f"Total: {len(items)} airfield(s)")
        return 0

    origin_e, origin_n = read_theatre_origin(args.theatre)
    if args.plan or not items:
        est_mib = len(items) * (size_px * size_px * 3 * 0.14) / (1024 * 1024)
        for af in items[:25]:
            src = select_source(float(af["lat"]), float(af["lon"]), args.source)
            print(f"PLAN {af['id']}: {src.source_id} ({src.licence}) {size_px}x{size_px} @ {args.resolution:.1f} m/px")
        print(f"Total: {len(items)} airfield(s), ~{est_mib:.1f} MiB estimated JPG pack")
        return 0

    existing: dict[str, dict] = {}
    manifest_file = args.out / "manifest.json"
    if manifest_file.is_file():
        old = json.loads(manifest_file.read_text(encoding="utf-8"))
        for entry in old.get("airfields", []):
            existing[str(entry["id"])] = entry

    for af in items:
        lat = float(af["lat"])
        lon = float(af["lon"])
        utm_e, utm_n = wgs84_to_utm30n(lat, lon)
        center_e = utm_e - origin_e
        center_n = utm_n - origin_n
        src = select_source(lat, lon, args.source)
        eff_res = max(args.resolution, src.default_resolution_m if args.source == "auto" and src.source_id == "s2gm" else args.resolution)
        px = max(256, min(4096, int(round(args.extent_m / eff_res))))
        if src.source_id == "s2gm":
            img = fetch_s2gm_image(center_e, center_n, args.extent_m, px)
        else:
            url = build_wms_url(src, lat, lon, args.extent_m, px)
            img = fetch_wms_image(url)
        entry = write_airfield_patch(args.out, af, img, src, center_e, center_n, args.extent_m, eff_res)
        existing[entry["id"]] = entry
        print(f"OK {entry['id']}: {src.source_id} {px}x{px} -> {entry['file']}")

    manifest_out = write_manifest(args.out, args.theatre, existing)
    print(f"Manifest updated: {manifest_out} ({len(existing)} airfield(s))")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
