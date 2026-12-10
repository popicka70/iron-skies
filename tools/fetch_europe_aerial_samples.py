#!/usr/bin/env python3
"""Fetch and validate open-licensed summer European aerial orthophoto samples.

Probes and downloads small (1024x1024) nadir orthophoto crops from verified,
commercially compatible open national geoportals across European theatres.
All downloaded imagery and manifest.json stay outside the git tree (default:
~/.cache/iron-skies/europe-aerial-samples).

Accepted licences ONLY:
  - Etalab Licence Ouverte 2.0 (France IGN Géoplateforme)
  - CC BY 4.0 (Netherlands PDOK, Czechia ČÚZK, Germany Bavaria, Spain IGN PNOA)
  - Datenlizenz Deutschland Zero 2.0 / BY 2.0 (Germany NRW, Brandenburg)
  - Polish Open Data / Prawo geodezyjne i kartograficzne 2020 (Poland GUGiK)
  - swisstopo OGD (Switzerland swisstopo, commercial use allowed w/ attribution)

Usage:
    python3 tools/fetch_europe_aerial_samples.py --self-test
    python3 tools/fetch_europe_aerial_samples.py --dry-run
    python3 tools/fetch_europe_aerial_samples.py --out ~/.cache/iron-skies/europe-aerial-samples
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import sys
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable

import numpy as np
from PIL import Image

USER_AGENT = "IronSkies-reference-fetch/1.0 (open-source flight sim; contact via repo)"
DEFAULT_OUT = Path.home() / ".cache" / "iron-skies" / "europe-aerial-samples"
IMAGE_SIZE = 1024
MIN_RGB_STD = 5.0

# Strictly commercially compatible open licences only (no NC, ND, SA, or proprietary).
ALLOWED_LICENCES = frozenset({
    "Etalab Licence Ouverte 2.0",
    "CC BY 4.0",
    "dl-de/zero-2-0",
    "dl-de/by-2-0",
    "Polish Open Data (Prawo geodezyjne i kartograficzne 2020)",
    "swisstopo OGD",
})


@dataclass(frozen=True)
class PortalSource:
    id: str
    name: str
    endpoint: str
    layer: str
    crs: str
    wms_version: str
    img_format: str
    licence: str
    attribution: str
    notes: str = ""


PORTALS: dict[str, PortalSource] = {
    "fr_ign": PortalSource(
        id="fr_ign",
        name="France IGN Géoplateforme BD ORTHO",
        endpoint="https://data.geopf.fr/wms-r/wms",
        layer="ORTHOIMAGERY.ORTHOPHOTOS",
        crs="EPSG:3857",
        wms_version="1.3.0",
        img_format="image/jpeg",
        licence="Etalab Licence Ouverte 2.0",
        attribution="IGN - Géoplateforme (BD ORTHO), Licence Ouverte 2.0",
        notes="National 20-50 cm summer RGB mosaic; EPSG:3857 native.",
    ),
    "nl_pdok_2024": PortalSource(
        id="nl_pdok_2024",
        name="Netherlands PDOK Luchtfoto 2024 25cm",
        endpoint="https://service.pdok.nl/hwh/luchtfotorgb/wms/v1_0",
        layer="2024_ortho25",
        crs="EPSG:3857",
        wms_version="1.3.0",
        img_format="image/jpeg",
        licence="CC BY 4.0",
        attribution="Beeldmateriaal.nl / PDOK (Luchtfoto 2024 25cm RGB), CC BY 4.0",
        notes="2024 summer leaf-on 25 cm mosaic (preferred over spring leaf-off orthoHR).",
    ),
    "de_nrw": PortalSource(
        id="de_nrw",
        name="Germany Geobasis NRW DOP20",
        endpoint="https://www.wms.nrw.de/geobasis/wms_nw_dop",
        layer="nw_dop_rgb",
        crs="EPSG:3857",
        wms_version="1.3.0",
        img_format="image/jpeg",
        licence="dl-de/zero-2-0",
        attribution="Geobasis NRW (Bezirksregierung Köln), dl-de/zero-2-0",
        notes="20 cm true-colour DOP, unrestricted zero licence.",
    ),
    "de_bayern": PortalSource(
        id="de_bayern",
        name="Germany Bayerische Vermessungsverwaltung DOP20",
        endpoint="https://geoservices.bayern.de/od/wms/dop/v1/dop20",
        layer="by_dop20c",
        crs="EPSG:3857",
        wms_version="1.3.0",
        img_format="image/jpeg",
        licence="CC BY 4.0",
        attribution="Datenquelle: Bayerische Vermessungsverwaltung – www.geodaten.bayern.de, CC BY 4.0",
        notes="20 cm true-colour DOP across Bavaria & Bavarian Alps.",
    ),
    "de_brandenburg": PortalSource(
        id="de_brandenburg",
        name="Germany LGB Brandenburg-Berlin DOP20c",
        endpoint="https://isk.geobasis-bb.de/mapproxy/dop20c/service/wms",
        layer="bebb_dop20c",
        crs="EPSG:3857",
        wms_version="1.3.0",
        img_format="image/jpeg",
        licence="dl-de/by-2-0",
        attribution="© GeoBasis-DE/LGB, dl-de/by-2-0",
        notes="20 cm MapProxy WMS; verify strip seasonality per tile.",
    ),
    "cz_cuzk": PortalSource(
        id="cz_cuzk",
        name="Czechia ČÚZK Ortofoto ČR",
        endpoint="https://ags.cuzk.cz/arcgis1/services/ORTOFOTO_WM/MapServer/WMSServer",
        layer="0",
        crs="EPSG:3857",
        wms_version="1.3.0",
        img_format="image/jpeg",
        licence="CC BY 4.0",
        attribution="ČÚZK – Ortofoto ČR, CC BY 4.0",
        notes="National 12.5-20 cm summer orthophoto.",
    ),
    "pl_gugik": PortalSource(
        id="pl_gugik",
        name="Poland GUGiK Geoportal Ortofotomapa (StandardResolution)",
        endpoint="https://mapy.geoportal.gov.pl/wss/service/PZGIK/ORTO/WMS/StandardResolution",
        layer="Raster",
        crs="EPSG:4326",
        wms_version="1.3.0",
        img_format="image/jpeg",
        licence="Polish Open Data (Prawo geodezyjne i kartograficzne 2020)",
        attribution="Źródło danych: Geoportal.gov.pl / GUGiK",
        notes="25-50 cm summer orthophoto; EPSG:4326 uses lat,lon bbox order in WMS 1.3.0.",
    ),
    "ch_swisstopo": PortalSource(
        id="ch_swisstopo",
        name="Switzerland swisstopo SWISSIMAGE",
        endpoint="https://wms.geo.admin.ch/",
        layer="ch.swisstopo.swissimage",
        crs="EPSG:3857",
        wms_version="1.3.0",
        img_format="image/jpeg",
        licence="swisstopo OGD",
        attribution="© swisstopo (SWISSIMAGE)",
        notes="10-25 cm summer RGB mosaic; Open Government Data, free commercial use.",
    ),
    "es_pnoa": PortalSource(
        id="es_pnoa",
        name="Spain IGN PNOA Máxima Actualidad",
        endpoint="https://www.ign.es/wms-inspire/pnoa-ma",
        layer="OI.OrthoimageCoverage",
        crs="EPSG:3857",
        wms_version="1.3.0",
        img_format="image/jpeg",
        licence="CC BY 4.0",
        attribution="PNOA cedido por © Instituto Geográfico Nacional (scne.es), CC BY 4.0",
        notes="25-50 cm national orthophoto.",
    ),
}


@dataclass(frozen=True)
class SampleSpec:
    id: str
    portal_id: str
    region_id: str
    biome: str
    location: str
    lat: float
    lon: float
    gsd_m: float = 0.75


CURATED_SAMPLES: tuple[SampleSpec, ...] = (
    # 1. Hedgerow / bocage farmland (Normandy, Cotentin, Brittany)
    SampleSpec(
        id="normandy_villers_bocage",
        portal_id="fr_ign",
        region_id="normandy-1944",
        biome="bocage_hedgerows",
        location="Villers-Bocage countryside, Calvados, France",
        lat=49.0730,
        lon=-0.6650,
        gsd_m=0.50,
    ),
    SampleSpec(
        id="normandy_bayeux_pastures",
        portal_id="fr_ign",
        region_id="normandy-1944",
        biome="bocage_hedgerows",
        location="South of Bayeux rural pastures, Calvados, France",
        lat=49.2420,
        lon=-0.7300,
        gsd_m=0.75,
    ),
    SampleSpec(
        id="cotentin_carentan_marshes",
        portal_id="fr_ign",
        region_id="seine-cotentin-1944",
        biome="wet_meadow_hedgerows",
        location="Carentan-Baupte marsh meadows, Manche, France",
        lat=49.2950,
        lon=-1.3200,
        gsd_m=1.00,
    ),
    SampleSpec(
        id="brittany_fougeres_bocage",
        portal_id="fr_ign",
        region_id="brittany-1944",
        biome="bocage_hedgerows",
        location="Louvigné-du-Désert bocage, Ille-et-Vilaine, France",
        lat=48.4750,
        lon=-1.1150,
        gsd_m=0.75,
    ),
    # 2. Flat rectilinear farmland / polders (Netherlands)
    SampleSpec(
        id="nl_flevoland_polder",
        portal_id="nl_pdok_2024",
        region_id="low-countries-1944",
        biome="polder_farmland",
        location="Noordoostpolder rectilinear fields, Flevoland, Netherlands",
        lat=52.6850,
        lon=5.7900,
        gsd_m=1.00,
    ),
    SampleSpec(
        id="nl_zeeland_polders",
        portal_id="nl_pdok_2024",
        region_id="low-countries-1944",
        biome="polder_farmland",
        location="Zuid-Beveland polders and dikes, Zeeland, Netherlands",
        lat=51.4950,
        lon=3.8450,
        gsd_m=0.75,
    ),
    SampleSpec(
        id="nl_friesland_meadows",
        portal_id="nl_pdok_2024",
        region_id="low-countries-1944",
        biome="polder_farmland",
        location="Friesland wet meadows and drainage canals, Netherlands",
        lat=53.0450,
        lon=5.7150,
        gsd_m=0.75,
    ),
    # 3. Open grain / strip fields & rural roads (Czechia, Poland, Loire)
    SampleSpec(
        id="cz_polabi_strip_fields",
        portal_id="cz_cuzk",
        region_id="czechia-1944",
        biome="open_grain_fields",
        location="Polabí lowland near Poděbrady, Central Bohemia, Czechia",
        lat=50.1650,
        lon=15.1450,
        gsd_m=1.00,
    ),
    SampleSpec(
        id="cz_south_moravia_fields",
        portal_id="cz_cuzk",
        region_id="czechia-1944",
        biome="open_grain_fields",
        location="South Moravia rolling cropland near Hustopeče, Czechia",
        lat=48.9550,
        lon=16.7550,
        gsd_m=1.00,
    ),
    SampleSpec(
        id="pl_wielkopolska_grain",
        portal_id="pl_gugik",
        region_id="poland-west-1944",
        biome="open_grain_fields",
        location="Wielkopolska grain and rapeseed fields near Kostrzyn, Poland",
        lat=52.3500,
        lon=17.2000,
        gsd_m=1.00,
    ),
    SampleSpec(
        id="pl_lublin_strip_plots",
        portal_id="pl_gugik",
        region_id="poland-east-1944",
        biome="open_grain_fields",
        location="Lublin upland narrow strip plots and orchards near Puławy, Poland",
        lat=51.3500,
        lon=22.1500,
        gsd_m=1.00,
    ),
    SampleSpec(
        id="fr_beauce_loire_grain",
        portal_id="fr_ign",
        region_id="loire-1944",
        biome="open_grain_fields",
        location="Beauce open grain plain near Châteaudun, France",
        lat=48.0950,
        lon=1.3850,
        gsd_m=1.00,
    ),
    # 4. Conifer & broadleaf forest clearings / heathland
    SampleSpec(
        id="nl_veluwe_heath_wood",
        portal_id="nl_pdok_2024",
        region_id="low-countries-1944",
        biome="heath_forest_clearing",
        location="Veluwe heathland and pine-oak woodland, Gelderland, Netherlands",
        lat=52.1650,
        lon=5.8350,
        gsd_m=0.75,
    ),
    SampleSpec(
        id="de_bb_schorfheide_forest",
        portal_id="de_brandenburg",
        region_id="germany-north-1944",
        biome="forest_clearings",
        location="Schorfheide pine and beech forest lakes, Brandenburg, Germany",
        lat=52.9350,
        lon=13.6950,
        gsd_m=0.75,
    ),
    SampleSpec(
        id="de_nrw_niederrhein_fields",
        portal_id="de_nrw",
        region_id="rhine-ruhr-1944",
        biome="hedgerow_farmland",
        location="Lower Rhine pastures, woodlot and farmsteads near Xanten, Germany",
        lat=51.6800,
        lon=6.3200,
        gsd_m=0.75,
    ),
    SampleSpec(
        id="de_by_bavarian_forest",
        portal_id="de_bayern",
        region_id="germany-central-1944",
        biome="forest_clearings",
        location="Bavarian Forest conifer clearings near Bodenmais, Germany",
        lat=49.0850,
        lon=13.1850,
        gsd_m=0.75,
    ),
    SampleSpec(
        id="fr_ardennes_meuse_woods",
        portal_id="fr_ign",
        region_id="champagne-lorraine-1944",
        biome="forest_clearings",
        location="French Ardennes broadleaf plateau near Revin, France",
        lat=49.9350,
        lon=4.6850,
        gsd_m=0.75,
    ),
    # 5. Alpine valleys, pastures & rocky scree foothills
    SampleSpec(
        id="ch_haslital_alpine_valley",
        portal_id="ch_swisstopo",
        region_id="switzerland-1944",
        biome="alpine_valley_pastures",
        location="Haslital / Gadmental steep forest and pastures, Bern, Switzerland",
        lat=46.7250,
        lon=8.2750,
        gsd_m=0.50,
    ),
    SampleSpec(
        id="ch_engadin_scree_rock",
        portal_id="ch_swisstopo",
        region_id="alps-1944",
        biome="alpine_rock_scree",
        location="Upper Engadin alpine scree and moraine near Julier, Switzerland",
        lat=46.4720,
        lon=9.7280,
        gsd_m=0.50,
    ),
    SampleSpec(
        id="ch_emmental_upland_pastures",
        portal_id="ch_swisstopo",
        region_id="switzerland-1944",
        biome="alpine_valley_pastures",
        location="Emmental upland meadows and spruce ridges, Bern, Switzerland",
        lat=46.9450,
        lon=7.9450,
        gsd_m=0.75,
    ),
    SampleSpec(
        id="de_by_karwendel_foothills",
        portal_id="de_bayern",
        region_id="germany-south-austria-1944",
        biome="alpine_valley_pastures",
        location="Jachenau / Karwendel alpine valley pastures, Bavaria, Germany",
        lat=47.6150,
        lon=11.4350,
        gsd_m=0.50,
    ),
    # 6. Mediterranean dry hills, olive orchards & scrub
    SampleSpec(
        id="fr_provence_luberon_scrub",
        portal_id="fr_ign",
        region_id="provence-1944",
        biome="mediterranean_hills_scrub",
        location="Luberon limestone hills, olive terraces & garrigue, Provence, France",
        lat=43.8050,
        lon=5.3650,
        gsd_m=0.50,
    ),
    SampleSpec(
        id="fr_alpilles_olives",
        portal_id="fr_ign",
        region_id="provence-1944",
        biome="mediterranean_orchards",
        location="Alpilles limestone scrub and olive groves near Eygalières, France",
        lat=43.7550,
        lon=4.9550,
        gsd_m=0.50,
    ),
    SampleSpec(
        id="es_castile_olives_hills",
        portal_id="es_pnoa",
        region_id="iberia-central-1944",
        biome="mediterranean_dry_hills",
        location="Montes de Toledo dry hills and olive groves, Castile, Spain",
        lat=39.6850,
        lon=-4.1950,
        gsd_m=0.75,
    ),
    SampleSpec(
        id="es_aragon_foothills",
        portal_id="es_pnoa",
        region_id="pyrenees-1944",
        biome="mediterranean_dry_hills",
        location="Somontano de Barbastro dry scrub and terraces, Huesca, Spain",
        lat=42.1450,
        lon=-0.1250,
        gsd_m=0.75,
    ),
    # 7. Coastal dunes, estuary & saltmarsh
    SampleSpec(
        id="fr_somme_estuary_saltmarsh",
        portal_id="fr_ign",
        region_id="pas-de-calais-1944",
        biome="coastal_dunes_saltmarsh",
        location="Baie de Somme dunes and tidal saltmarsh, Picardy, France",
        lat=50.2250,
        lon=1.5650,
        gsd_m=0.75,
    ),
    SampleSpec(
        id="nl_texel_dunes_coast",
        portal_id="nl_pdok_2024",
        region_id="low-countries-1944",
        biome="coastal_dunes_saltmarsh",
        location="Texel North Sea sand dunes and wet slacks, Netherlands",
        lat=53.0650,
        lon=4.7350,
        gsd_m=0.75,
    ),
    # 8. Rural historic European village / town outskirts
    SampleSpec(
        id="fr_normandy_rural_village",
        portal_id="fr_ign",
        region_id="normandy-1944",
        biome="rural_historic_village",
        location="Balleroy rural stone village and orchards, Normandy, France",
        lat=49.1800,
        lon=-0.8380,
        gsd_m=0.50,
    ),
    SampleSpec(
        id="de_by_franconia_village",
        portal_id="de_bayern",
        region_id="germany-central-1944",
        biome="rural_historic_village",
        location="Historic Franconian village & orchards at Seinsheim, Bavaria, Germany",
        lat=49.6410,
        lon=10.2210,
        gsd_m=0.50,
    ),
    SampleSpec(
        id="cz_bohemia_village_pond",
        portal_id="cz_cuzk",
        region_id="czechia-1944",
        biome="rural_historic_village",
        location="South Bohemian village green, pond & orchards near Milevsko, Czechia",
        lat=49.4150,
        lon=14.3450,
        gsd_m=0.50,
    ),
)


def validate_user_agent(ua: str) -> None:
    """Reject any User-Agent carrying personal email/account tokens."""
    if not ua or "@" in ua or "mailto:" in ua.lower():
        raise ValueError(f"User-Agent must be generic with no personal data: {ua!r}")


def validate_portal_licence(portal: PortalSource) -> None:
    """Enforce open, commercially compatible licences only."""
    if portal.licence not in ALLOWED_LICENCES:
        raise ValueError(f"Disallowed licence on portal {portal.id}: {portal.licence!r}")


def wgs84_bbox_for_sample(lat: float, lon: float, half_ground_m: float) -> tuple[float, float, float, float]:
    """Return (west, south, east, north) in WGS84 degrees around (lat, lon)."""
    cos_lat = max(0.1, math.cos(math.radians(lat)))
    dlat = half_ground_m / 111_320.0
    dlon = half_ground_m / (111_320.0 * cos_lat)
    return (lon - dlon, lat - dlat, lon + dlon, lat + dlat)


def mercator_bbox_for_sample(lat: float, lon: float, half_ground_m: float) -> tuple[float, float, float, float]:
    """Return (minx, miny, maxx, maxy) in EPSG:3857 metres preserving ground scale."""
    radius = 6_378_137.0
    cos_lat = max(0.1, math.cos(math.radians(lat)))
    x = radius * math.radians(lon)
    y = radius * math.log(math.tan(math.pi / 4.0 + math.radians(lat) / 2.0))
    half_proj = half_ground_m / cos_lat
    return (x - half_proj, y - half_proj, x + half_proj, y + half_proj)


def build_wms_getmap_url(portal: PortalSource, sample: SampleSpec, size: int = IMAGE_SIZE) -> tuple[str, tuple[float, float, float, float]]:
    """Build a WMS 1.3.0 GetMap URL and return (url, bbox_wgs84)."""
    half_ground_m = sample.gsd_m * size * 0.5
    wgs_bbox = wgs84_bbox_for_sample(sample.lat, sample.lon, half_ground_m)

    if portal.crs == "EPSG:3857":
        b = mercator_bbox_for_sample(sample.lat, sample.lon, half_ground_m)
        bbox_str = f"{b[0]:.3f},{b[1]:.3f},{b[2]:.3f},{b[3]:.3f}"
    elif portal.crs == "EPSG:4326":
        # WMS 1.3.0 EPSG:4326 axis order is (south, west, north, east).
        bbox_str = f"{wgs_bbox[1]:.6f},{wgs_bbox[0]:.6f},{wgs_bbox[3]:.6f},{wgs_bbox[2]:.6f}"
    else:
        raise ValueError(f"Unsupported CRS: {portal.crs}")

    params = {
        "SERVICE": "WMS",
        "VERSION": portal.wms_version,
        "REQUEST": "GetMap",
        "LAYERS": portal.layer,
        "STYLES": "",
        "CRS": portal.crs,
        "BBOX": bbox_str,
        "WIDTH": str(size),
        "HEIGHT": str(size),
        "FORMAT": portal.img_format,
    }
    sep = "&" if "?" in portal.endpoint else "?"
    return f"{portal.endpoint}{sep}{urllib.parse.urlencode(params)}", wgs_bbox


def validate_image_response(
    raw_bytes: bytes,
    content_type: str,
    expected_size: int = IMAGE_SIZE,
    min_std: float = MIN_RGB_STD,
) -> tuple[Image.Image, list[float], list[float]]:
    """Verify HTTP image payload decodes cleanly and is not blank/uniform/HTML."""
    ct_lower = (content_type or "").lower()
    if "html" in ct_lower or "xml" in ct_lower or "text" in ct_lower:
        raise ValueError(f"Non-image Content-Type: {content_type!r}")
    if ct_lower and not ct_lower.startswith("image/"):
        raise ValueError(f"Unexpected Content-Type: {content_type!r}")

    stripped = raw_bytes[:256].lstrip().lower()
    if stripped.startswith((b"<html", b"<!doctype", b"<?xml", b"<serviceexception")):
        raise ValueError("Response payload looks like HTML/XML error instead of an image")

    try:
        with Image.open(io.BytesIO(raw_bytes)) as opened:
            im = opened.convert("RGB")
    except Exception as exc:
        raise ValueError(f"Pillow failed to decode image: {exc}") from exc

    if im.size != (expected_size, expected_size):
        raise ValueError(f"Unexpected dimensions {im.size}, expected ({expected_size}, {expected_size})")

    arr = np.asarray(im, dtype=np.float32)
    mean = [round(float(v), 2) for v in arr.mean(axis=(0, 1))]
    std = [round(float(v), 2) for v in arr.std(axis=(0, 1))]
    if max(std) <= min_std:
        raise ValueError(f"Image appears blank/uniform (rgb_std={std} <= {min_std})")
    if min(mean) >= 250.0 or max(mean) <= 5.0:
        raise ValueError(f"Image appears solid white/black (rgb_mean={mean})")

    return im, mean, std


def fetch_sample(
    sample: SampleSpec,
    out_dir: Path,
    force: bool = False,
    timeout_s: float = 30.0,
) -> dict:
    """Download, validate, save, and return a manifest record for one sample."""
    validate_user_agent(USER_AGENT)
    portal = PORTALS[sample.portal_id]
    validate_portal_licence(portal)

    img_dir = out_dir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    out_path = img_dir / f"{sample.id}.jpg"
    url, wgs_bbox = build_wms_getmap_url(portal, sample, IMAGE_SIZE)

    if out_path.exists() and not force:
        raw = out_path.read_bytes()
        im, mean, std = validate_image_response(raw, "image/jpeg", IMAGE_SIZE)
        im.close()
        sha = hashlib.sha256(raw).hexdigest()
        return _make_record(sample, portal, wgs_bbox, out_path, sha, mean, std, len(raw), cached=True)

    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    last_err: Exception | None = None
    raw_bytes = b""
    content_type = ""
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                if resp.status != 200:
                    raise ValueError(f"HTTP status {resp.status}")
                content_type = resp.headers.get("Content-Type", "")
                raw_bytes = resp.read()
            break
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            last_err = exc
            if attempt < 2:
                time.sleep(1.0 * (attempt + 1))
    else:
        raise RuntimeError(f"Failed fetching {sample.id} from {portal.id}: {last_err}")

    im, mean, std = validate_image_response(raw_bytes, content_type, IMAGE_SIZE)
    tmp_path = out_path.with_suffix(".part")
    im.save(tmp_path, format="JPEG", quality=93, optimize=True)
    im.close()
    tmp_path.replace(out_path)
    saved_bytes = out_path.read_bytes()
    sha = hashlib.sha256(saved_bytes).hexdigest()
    return _make_record(sample, portal, wgs_bbox, out_path, sha, mean, std, len(saved_bytes), cached=False)


def _make_record(
    sample: SampleSpec,
    portal: PortalSource,
    wgs_bbox: tuple[float, float, float, float],
    out_path: Path,
    sha256: str,
    rgb_mean: list[float],
    rgb_std: list[float],
    file_bytes: int,
    cached: bool,
) -> dict:
    return {
        "id": sample.id,
        "region_id": sample.region_id,
        "biome": sample.biome,
        "location": sample.location,
        "lat": sample.lat,
        "lon": sample.lon,
        "bbox_wgs84": [round(v, 6) for v in wgs_bbox],
        "gsd_m": sample.gsd_m,
        "width": IMAGE_SIZE,
        "height": IMAGE_SIZE,
        "file": str(out_path.name),
        "file_bytes": file_bytes,
        "source": portal.name,
        "portal_id": portal.id,
        "endpoint": portal.endpoint,
        "layer": portal.layer,
        "licence": portal.licence,
        "attribution": portal.attribution,
        "sha256": sha256,
        "rgb_mean": rgb_mean,
        "rgb_std": rgb_std,
        "cached": cached,
    }


def build_manifest(records: list[dict], out_dir: Path) -> dict:
    """Serialize manifest.json with provenance summary."""
    manifest = {
        "schema_version": 1,
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "user_agent": USER_AGENT,
        "sample_count": len(records),
        "portals_used": sorted({r["portal_id"] for r in records}),
        "regions_covered": sorted({r["region_id"] for r in records}),
        "biomes_covered": sorted({r["biome"] for r in records}),
        "samples": records,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = out_dir / "manifest.json.part"
    tmp.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(out_dir / "manifest.json")
    return manifest


def select_samples(tile_args: Iterable[str] | None, limit: int | None) -> list[SampleSpec]:
    """Filter curated samples by --tiles and --limit."""
    selected = list(CURATED_SAMPLES)
    if tile_args:
        wanted: set[str] = set()
        for item in tile_args:
            for part in item.split(","):
                part = part.strip()
                if part:
                    wanted.add(part)
        known = {s.id for s in CURATED_SAMPLES}
        unknown = sorted(wanted - known)
        if unknown:
            raise ValueError(f"Unknown sample id(s): {', '.join(unknown)}")
        selected = [s for s in selected if s.id in wanted]
    if limit is not None:
        if limit < 0:
            raise ValueError("--limit must be >= 0")
        selected = selected[:limit]
    return selected


class SelfTests(unittest.TestCase):
    def test_user_agent_is_generic(self) -> None:
        validate_user_agent(USER_AGENT)
        with self.assertRaises(ValueError):
            validate_user_agent("user@example.com")

    def test_licence_allowlist_rejects_nc_sa_nd(self) -> None:
        for bad in ("CC BY-NC 4.0", "CC BY-SA 4.0", "CC BY-ND 4.0", "Proprietary"):
            p = PortalSource("x", "x", "https://example.org", "0", "EPSG:3857", "1.3.0", "image/jpeg", bad, "attr")
            with self.assertRaises(ValueError):
                validate_portal_licence(p)
        for pid, portal in PORTALS.items():
            validate_portal_licence(portal)

    def test_wms_urls_and_axis_order(self) -> None:
        normandy = next(s for s in CURATED_SAMPLES if s.id == "normandy_villers_bocage")
        url_3857, bbox = build_wms_getmap_url(PORTALS["fr_ign"], normandy)
        self.assertIn("CRS=EPSG%3A3857", url_3857)
        self.assertIn("WIDTH=1024", url_3857)
        self.assertLess(bbox[0], bbox[2])
        self.assertLess(bbox[1], bbox[3])

        pl = next(s for s in CURATED_SAMPLES if s.id == "pl_wielkopolska_grain")
        url_4326, _ = build_wms_getmap_url(PORTALS["pl_gugik"], pl)
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(url_4326).query)
        self.assertEqual(qs["CRS"], ["EPSG:4326"])
        parts = [float(v) for v in qs["BBOX"][0].split(",")]
        # Lat (~52.23) must precede Lon (~17.27) in WMS 1.3.0 EPSG:4326.
        self.assertGreater(parts[0], 50.0)
        self.assertLess(parts[1], 20.0)

    def test_rejects_html_and_blank_images(self) -> None:
        with self.assertRaises(ValueError):
            validate_image_response(b"<html>error</html>", "text/html")
        with self.assertRaises(ValueError):
            validate_image_response(b"<?xml version='1.0'?><ServiceException/>", "image/jpeg")

        blank = Image.new("RGB", (IMAGE_SIZE, IMAGE_SIZE), (255, 255, 255))
        buf = io.BytesIO()
        blank.save(buf, format="PNG")
        with self.assertRaises(ValueError):
            validate_image_response(buf.getvalue(), "image/png")

        rng = np.random.default_rng(42)
        noisy = rng.integers(30, 180, size=(IMAGE_SIZE, IMAGE_SIZE, 3), dtype=np.uint8)
        buf2 = io.BytesIO()
        Image.fromarray(noisy, "RGB").save(buf2, format="JPEG")
        im, mean, std = validate_image_response(buf2.getvalue(), "image/jpeg")
        self.assertEqual(im.size, (IMAGE_SIZE, IMAGE_SIZE))
        self.assertGreater(max(std), MIN_RGB_STD)
        self.assertEqual(len(mean), 3)

    def test_manifest_serialization(self) -> None:
        import tempfile

        sample = CURATED_SAMPLES[0]
        portal = PORTALS[sample.portal_id]
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td)
            rec = _make_record(
                sample,
                portal,
                (-0.67, 49.07, -0.66, 49.08),
                out_dir / "images" / f"{sample.id}.jpg",
                "0" * 64,
                [100.0, 110.0, 95.0],
                [30.0, 28.0, 24.0],
                12345,
                cached=False,
            )
            manifest = build_manifest([rec], out_dir)
            loaded = json.loads((out_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(loaded["sample_count"], 1)
            self.assertEqual(loaded["samples"][0]["id"], sample.id)
            self.assertEqual(manifest["portals_used"], [portal.id])


def run_self_tests() -> int:
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(SelfTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output directory outside git")
    parser.add_argument("--limit", type=int, default=None, help="maximum number of samples to fetch")
    parser.add_argument("--tiles", nargs="+", default=None, help="sample IDs (comma or space separated)")
    parser.add_argument("--force", action="store_true", help="re-download even if cached locally")
    parser.add_argument("--dry-run", action="store_true", help="print plan without network requests")
    parser.add_argument("--self-test", action="store_true", help="run offline unit tests")
    args = parser.parse_args(argv)

    if args.self_test:
        return run_self_tests()

    samples = select_samples(args.tiles, args.limit)
    print(f"Selected {len(samples)} European aerial sample(s) -> {args.out}")
    if args.dry_run:
        for idx, s in enumerate(samples, 1):
            p = PORTALS[s.portal_id]
            url, bbox = build_wms_getmap_url(p, s)
            print(f"  [{idx:02d}] {s.id:30s} region={s.region_id:24s} portal={p.id:14s} gsd={s.gsd_m:.2f}m bbox={bbox}")
        return 0

    records: list[dict] = []
    for idx, s in enumerate(samples, 1):
        rec = fetch_sample(s, args.out, force=args.force)
        records.append(rec)
        tag = "cached" if rec["cached"] else "fetched"
        print(
            f"  [{idx:02d}/{len(samples):02d}] {s.id:30s} {tag:7s} "
            f"{rec['file_bytes']/1024:6.1f} KiB mean={rec['rgb_mean']} std={rec['rgb_std']}",
            flush=True,
        )
        if not rec["cached"]:
            time.sleep(0.2)

    manifest = build_manifest(records, args.out)
    print(
        f"Done: {manifest['sample_count']} samples, {len(manifest['portals_used'])} portals, "
        f"{len(manifest['regions_covered'])} regions, {len(manifest['biomes_covered'])} biomes "
        f"-> {args.out / 'manifest.json'}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
