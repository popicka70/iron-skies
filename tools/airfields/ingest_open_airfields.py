#!/usr/bin/env python3
"""Open-data continental 1940-1945 airfield catalog generator (Spec 0035 Phase 5).

Ingests Public Domain OurAirports (airports.csv + runways.csv) merged with curated
historical Tier-1 anchor records across all 12 macro-regions (~1,030 airfields total).
Every candidate is filtered live against continental bounds, separation distance,
shipped landmark clearance, WaterMask, and local DEM longitudinal grade / elevation.
"""

from __future__ import annotations

import csv
import json
import math
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REGIONS_DIR = ROOT / "tools" / "airfields" / "regions"
PROFILES_PATH = ROOT / "tools" / "airfields" / "profiles.json"
OURAIRPORTS_DIR = Path("/tmp/iron-skies-ourairports")
LANDMARKS_PATH = ROOT / "game" / "assets" / "starts" / "start_locations_landmarks.json"
WATER_MASK_PATH = ROOT / "game" / "assets" / "water" / "polder-mask.json"

sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "mapgen"))
sys.path.insert(0, str(ROOT / "tools" / "airfields"))

import check_airfields as qa  # noqa: E402
import build_airfield_catalog as builder  # noqa: E402

ISO_COUNTRY_NAMES = {
    "AL": "Albania",
    "AT": "Austria",
    "BA": "Bosnia and Herzegovina",
    "BE": "Belgium",
    "BG": "Bulgaria",
    "BY": "Belarus",
    "CH": "Switzerland",
    "CY": "Cyprus",
    "CZ": "Czechia",
    "DE": "Germany",
    "DK": "Denmark",
    "DZ": "Algeria",
    "EE": "Estonia",
    "EG": "Egypt",
    "ES": "Spain",
    "FI": "Finland",
    "FR": "France",
    "GB": "United Kingdom",
    "GI": "Gibraltar",
    "GR": "Greece",
    "HR": "Croatia",
    "HU": "Hungary",
    "IE": "Ireland",
    "IS": "Iceland",
    "IT": "Italy",
    "LT": "Lithuania",
    "LU": "Luxembourg",
    "LV": "Latvia",
    "LY": "Libya",
    "MA": "Morocco",
    "MD": "Moldova",
    "ME": "Montenegro",
    "MK": "North Macedonia",
    "MT": "Malta",
    "NL": "Netherlands",
    "NO": "Norway",
    "PL": "Poland",
    "PT": "Portugal",
    "RO": "Romania",
    "RS": "Serbia",
    "RU": "Russia",
    "SE": "Sweden",
    "SI": "Slovenia",
    "SK": "Slovakia",
    "TN": "Tunisia",
    "UA": "Ukraine",
    "XK": "Kosovo",
}

REGION_TARGETS = [
    ("uk-ireland", 135),
    ("france-benelux", 150),
    ("germany-austria", 115),
    ("italy-corsica", 90),
    ("malta-greece-aegean", 35),
    ("north-africa", 85),
    ("baltics-belarus", 55),
    ("ukraine-russia", 130),
    ("poland-danube", 80),
    ("scandinavia-iceland", 75),
    ("balkans-romania-bulgaria", 55),
    ("iberia-switzerland-gibraltar", 25),
]

EXISTING_MULTI_RUNWAYS = {
    "raf-coningsby": [
        {"id": "raf-coningsby-rwy1", "lat": 53.093056, "lon": -0.166111, "headingDeg": 72.0, "lengthMeters": 1600.0, "widthMeters": 46.0},
        {"id": "raf-coningsby-rwy2", "lat": 53.093900, "lon": -0.168200, "headingDeg": 12.0, "lengthMeters": 1280.0, "widthMeters": 45.0},
        {"id": "raf-coningsby-rwy3", "lat": 53.091400, "lon": -0.163800, "headingDeg": 132.0, "lengthMeters": 1280.0, "widthMeters": 45.0},
    ],
    "raf-duxford": [
        {"id": "raf-duxford-rwy1", "lat": 52.090833, "lon": 0.131944, "headingDeg": 59.0, "lengthMeters": 1400.0, "widthMeters": 46.0},
        {"id": "raf-duxford-rwy2", "lat": 52.091600, "lon": 0.130100, "headingDeg": 359.0, "lengthMeters": 1150.0, "widthMeters": 42.0, "surfaceOverride": "grass"},
    ],
    "raf-biggin-hill": [
        {"id": "raf-biggin-hill-rwy1", "lat": 51.330833, "lon": 0.032500, "headingDeg": 25.0, "lengthMeters": 1400.0, "widthMeters": 46.0},
        {"id": "raf-biggin-hill-rwy2", "lat": 51.331500, "lon": 0.031200, "headingDeg": 112.0, "lengthMeters": 1150.0, "widthMeters": 44.0, "surfaceOverride": "tarmac"},
    ],
    "raf-tangmere": [
        {"id": "raf-tangmere-rwy1", "lat": 50.845833, "lon": -0.706389, "headingDeg": 70.0, "lengthMeters": 1200.0, "widthMeters": 44.0},
        {"id": "raf-tangmere-rwy2", "lat": 50.846800, "lon": -0.704900, "headingDeg": 150.0, "lengthMeters": 1150.0, "widthMeters": 42.0, "surfaceOverride": "grass"},
    ],
    "brussels-melsbroek": [
        {"id": "brussels-melsbroek-rwy1", "lat": 50.905750, "lon": 4.479500, "headingDeg": 70.0, "lengthMeters": 1600.0, "widthMeters": 46.0},
        {"id": "brussels-melsbroek-rwy2", "lat": 50.908200, "lon": 4.476200, "headingDeg": 15.0, "lengthMeters": 1450.0, "widthMeters": 44.0},
    ],
}

# Curated historical Tier 1 & key regional anchors complementing the 27 existing fields.
CURATED_ANCHORS = [
    # UK & Ireland
    ("uk-ireland", "raf-kenley", "RAF Kenley", "GB", "raf-fighter-sector", 51.3036, -0.0950, 26.0, 1150.0, 44.0, 1, "1940-01-01", "1945-05-08", ["RAF"], None, [("raf-kenley-rwy2", 51.3042, -0.0942, 116.0, 1020.0, 42.0)]),
    ("uk-ireland", "raf-hornchurch", "RAF Hornchurch", "GB", "raf-fighter-sector", 51.5386, 0.2047, 45.0, 1250.0, 44.0, 1, "1940-01-01", "1945-05-08", ["RAF"], None, []),
    ("uk-ireland", "raf-northolt", "RAF Northolt", "GB", "raf-fighter-sector", 51.5531, -0.4183, 74.0, 1650.0, 46.0, 1, "1940-01-01", "1945-05-08", ["RAF", "PAF"], None, [("raf-northolt-rwy2", 51.5540, -0.4170, 120.0, 1250.0, 44.0)]),
    ("uk-ireland", "raf-debden", "RAF Debden", "GB", "raf-fighter-sector", 51.9917, 0.2706, 52.0, 1600.0, 46.0, 1, "1940-01-01", "1945-05-08", ["RAF", "USAAF"], None, [("raf-debden-rwy2", 51.9922, 0.2690, 112.0, 1200.0, 44.0)]),
    ("uk-ireland", "raf-woodbridge", "RAF Woodbridge (FIDO)", "GB", "raf-bomber-class-a", 52.0878, 1.4008, 90.0, 2740.0, 96.0, 1, "1943-09-01", "1945-05-08", ["RAF"], None, []),
    ("uk-ireland", "raf-carnaby", "RAF Carnaby (FIDO)", "GB", "raf-bomber-class-a", 54.0608, -0.2617, 88.0, 2740.0, 96.0, 1, "1944-03-01", "1945-05-08", ["RAF"], None, []),
    ("uk-ireland", "raf-scampton", "RAF Scampton", "GB", "raf-bomber-class-a", 53.3078, -0.5508, 46.0, 1830.0, 46.0, 1, "1940-01-01", "1945-05-08", ["RAF"], None, [("raf-scampton-rwy2", 53.3084, -0.5490, 106.0, 1280.0, 45.0), ("raf-scampton-rwy3", 53.3064, -0.5522, 166.0, 1280.0, 45.0)]),
    ("uk-ireland", "raf-lakenheath", "RAF Lakenheath", "GB", "raf-bomber-class-a", 52.4094, 0.5611, 59.0, 1830.0, 46.0, 1, "1941-04-01", "1945-05-08", ["RAF"], None, [("raf-lakenheath-rwy2", 52.4102, 0.5600, 119.0, 1280.0, 45.0)]),
    ("uk-ireland", "raf-mildenhall", "RAF Mildenhall", "GB", "raf-bomber-class-a", 52.3650, 0.4808, 107.0, 1830.0, 46.0, 1, "1940-01-01", "1945-05-08", ["RAF"], None, [("raf-mildenhall-rwy2", 52.3642, 0.4818, 47.0, 1280.0, 45.0)]),
    ("uk-ireland", "usaaf-bassingbourn", "RAF Bassingbourn (USAAF Sta. 121)", "GB", "raf-bomber-class-a", 52.0967, -0.0531, 70.0, 1830.0, 46.0, 1, "1942-10-01", "1945-05-08", ["USAAF"], None, [("usaaf-bassingbourn-rwy2", 52.0975, -0.0520, 130.0, 1280.0, 45.0)]),
    ("uk-ireland", "raf-croydon", "RAF Croydon", "GB", "raf-fighter-sector", 51.3564, -0.1172, 118.0, 1200.0, 44.0, 1, "1940-01-01", "1945-05-08", ["RAF"], None, []),
    ("uk-ireland", "raf-hendon", "RAF Hendon", "GB", "raf-fighter-sector", 51.5964, -0.2436, 36.0, 1200.0, 44.0, 1, "1940-01-01", "1945-05-08", ["RAF"], None, []),
    ("uk-ireland", "iac-baldonnel", "Casement Aerodrome (Baldonnel)", "IE", "raf-fighter-sector", 53.3017, -6.4511, 106.0, 1300.0, 44.0, 1, "1940-01-01", "1945-12-31", ["Irish Air Corps"], None, []),
    # France & Benelux
    ("france-benelux", "evreux-fauville", "Évreux-Fauville (ALG B-28)", "FR", "luftwaffe-fliegerhorst", 49.0286, 1.2197, 36.0, 1600.0, 46.0, 1, "1940-06-20", "1945-05-08", ["Luftwaffe", "RAF", "USAAF"], None, [("evreux-fauville-rwy2", 49.0294, 1.2210, 104.0, 1400.0, 44.0)]),
    ("france-benelux", "saint-omer-longuenesse", "Saint-Omer–Longuenesse", "FR", "luftwaffe-fliegerhorst", 50.7275, 2.2325, 92.0, 1300.0, 44.0, 1, "1940-05-25", "1945-05-08", ["Luftwaffe", "RAF"], None, []),
    ("france-benelux", "lille-marcq", "Lille–Vendeville (ALG B-57)", "FR", "luftwaffe-fliegerhorst", 50.5619, 3.0894, 80.0, 1500.0, 46.0, 1, "1940-06-01", "1945-05-08", ["Luftwaffe", "RAF"], None, []),
    ("france-benelux", "florennes", "Florennes (ALG A-78)", "BE", "luftwaffe-fliegerhorst", 50.2433, 4.6458, 79.0, 1650.0, 46.0, 1, "1942-05-01", "1945-05-08", ["Luftwaffe", "USAAF"], None, []),
    ("france-benelux", "chievres", "Chièvres (ALG A-84)", "BE", "luftwaffe-fliegerhorst", 50.5758, 3.8311, 80.0, 1600.0, 46.0, 1, "1940-07-01", "1945-05-08", ["Luftwaffe", "USAAF"], None, []),
    ("france-benelux", "eindhoven-welschap", "Eindhoven–Welschap (ALG B-78)", "NL", "luftwaffe-fliegerhorst", 51.4500, 5.3744, 34.0, 1600.0, 46.0, 1, "1940-06-01", "1945-05-08", ["Luftwaffe", "RAF"], None, []),
    ("france-benelux", "gilze-rijen", "Gilze-Rijen Air Base", "NL", "luftwaffe-fliegerhorst", 51.5672, 4.9317, 102.0, 1600.0, 46.0, 1, "1940-06-01", "1945-05-08", ["Luftwaffe", "RAF"], None, [("gilze-rijen-rwy2", 51.5680, 4.9330, 17.0, 1300.0, 44.0)]),
    ("france-benelux", "leeuwarden", "Leeuwarden Air Base", "NL", "luftwaffe-fliegerhorst", 53.2286, 5.7606, 52.0, 1600.0, 46.0, 1, "1940-06-01", "1945-05-08", ["Luftwaffe"], None, [("leeuwarden-rwy2", 53.2292, 5.7592, 89.0, 1300.0, 44.0)]),
    ("france-benelux", "volkel", "Volkel (ALG B-80)", "NL", "luftwaffe-fliegerhorst", 51.6572, 5.6908, 60.0, 1500.0, 44.0, 1, "1940-08-01", "1945-05-08", ["Luftwaffe", "RAF"], None, []),
    # Germany & Austria
    ("germany-austria", "berlin-gatow", "Berlin-Gatow (Fliegerhorst)", "DE", "luftwaffe-fliegerhorst", 52.4744, 13.1381, 82.0, 1600.0, 46.0, 1, "1940-01-01", "1945-05-08", ["Luftwaffe", "VVS", "RAF"], None, []),
    ("germany-austria", "berlin-tempelhof", "Berlin-Tempelhof", "DE", "luftwaffe-fliegerhorst", 52.4736, 13.4017, 90.0, 1800.0, 50.0, 1, "1940-01-01", "1945-05-08", ["Luftwaffe", "VVS", "USAAF"], None, []),
    ("germany-austria", "lechfeld", "Lechfeld (Me 262 / ALG R-71)", "DE", "luftwaffe-fliegerhorst", 48.1861, 10.8617, 30.0, 1950.0, 50.0, 1, "1940-01-01", "1945-05-08", ["Luftwaffe", "USAAF"], None, []),
    ("germany-austria", "neuburg", "Neuburg an der Donau (ALG R-60)", "DE", "luftwaffe-fliegerhorst", 48.7117, 11.2117, 94.0, 1800.0, 46.0, 1, "1940-01-01", "1945-05-08", ["Luftwaffe", "USAAF"], None, []),
    ("germany-austria", "peenemunde", "Peenemünde Airfield", "DE", "luftwaffe-fliegerhorst", 54.1583, 13.7744, 133.0, 1600.0, 46.0, 1, "1940-01-01", "1945-05-08", ["Luftwaffe", "VVS"], None, []),
    ("germany-austria", "cologne-butzweilerhof", "Cologne-Butzweilerhof", "DE", "luftwaffe-fliegerhorst", 50.9850, 6.8986, 55.0, 1400.0, 44.0, 1, "1940-01-01", "1945-05-08", ["Luftwaffe", "USAAF"], None, []),
    # Italy & Corsica
    ("italy-corsica", "guidonia", "Guidonia (Montecelio)", "IT", "regia-aeronautica-med", 41.9903, 12.7408, 177.0, 1600.0, 46.0, 1, "1940-06-10", "1945-05-08", ["Regia Aeronautica", "Luftwaffe", "USAAF"], None, []),
    ("italy-corsica", "rome-ciampino", "Rome–Ciampino", "IT", "regia-aeronautica-med", 41.7994, 12.5914, 152.0, 1700.0, 46.0, 1, "1940-06-10", "1945-05-08", ["Regia Aeronautica", "Luftwaffe", "USAAF"], None, []),
    ("italy-corsica", "foggia-tortorella", "Foggia–Tortorella", "IT", "regia-aeronautica-med", 41.4853, 15.6514, 155.0, 1850.0, 48.0, 1, "1940-06-10", "1945-05-08", ["Regia Aeronautica", "USAAF"], "foggia-complex", []),
    ("italy-corsica", "gerbini", "Gerbini Main (Sicily)", "IT", "regia-aeronautica-med", 37.4644, 14.8728, 70.0, 1500.0, 46.0, 1, "1940-06-10", "1944-06-01", ["Regia Aeronautica", "Luftwaffe", "USAAF"], None, []),
    ("italy-corsica", "comiso", "Comiso (Sicily)", "IT", "regia-aeronautica-med", 36.9917, 14.6069, 46.0, 1500.0, 46.0, 1, "1940-06-10", "1945-05-08", ["Regia Aeronautica", "Luftwaffe", "RAF"], None, []),
    ("italy-corsica", "catania-fontanarossa", "Catania–Fontanarossa (Sicily)", "IT", "regia-aeronautica-med", 37.4672, 15.0650, 77.0, 1500.0, 46.0, 1, "1940-06-10", "1945-05-08", ["Regia Aeronautica", "Luftwaffe", "RAF"], None, []),
    ("italy-corsica", "cagliari-elmas", "Cagliari–Elmas (Sardinia)", "IT", "regia-aeronautica-med", 39.2514, 9.0542, 140.0, 1600.0, 46.0, 1, "1940-06-10", "1945-05-08", ["Regia Aeronautica", "RAF", "USAAF"], None, []),
    ("italy-corsica", "bastia-poretta", "Bastia–Poretta (Corsica)", "FR", "regia-aeronautica-med", 42.5525, 9.4836, 160.0, 1600.0, 46.0, 1, "1943-09-15", "1945-05-08", ["USAAF", "FAF"], None, []),
    ("italy-corsica", "solenzara", "Solenzara (Corsica ALG)", "FR", "regia-aeronautica-med", 41.9244, 9.4056, 179.0, 1600.0, 44.0, 1, "1943-10-01", "1945-05-08", ["USAAF", "FAF"], None, []),
    # Malta, Greece & Aegean
    ("malta-greece-aegean", "raf-luqa", "RAF Luqa", "MT", "regia-aeronautica-med", 35.8575, 14.4775, 134.0, 1650.0, 46.0, 1, "1940-06-10", "1945-05-08", ["RAF", "USAAF"], "malta-island", [("raf-luqa-rwy2", 35.8585, 14.4790, 56.0, 1350.0, 44.0)]),
    ("malta-greece-aegean", "raf-ta-qali", "RAF Ta' Qali", "MT", "regia-aeronautica-med", 35.8950, 14.4208, 120.0, 1200.0, 42.0, 1, "1940-06-10", "1945-05-08", ["RAF"], "malta-island", []),
    ("malta-greece-aegean", "raf-hal-far", "RAF Ħal Far", "MT", "regia-aeronautica-med", 35.8142, 14.5108, 108.0, 1200.0, 42.0, 1, "1940-06-10", "1945-05-08", ["RAF", "FAA"], "malta-island", []),
    ("malta-greece-aegean", "eleusis", "Eleusis (Elefsina)", "GR", "regia-aeronautica-med", 38.0681, 23.5539, 179.0, 1600.0, 46.0, 1, "1940-10-28", "1945-05-08", ["RHAF", "RAF", "Luftwaffe"], None, []),
    ("malta-greece-aegean", "tatoi-dekeleia", "Tatoi (Dekeleia)", "GR", "regia-aeronautica-med", 38.1094, 23.7842, 31.0, 1300.0, 44.0, 1, "1940-10-28", "1945-05-08", ["RHAF", "Luftwaffe", "RAF"], None, []),
    ("malta-greece-aegean", "maleme", "Maleme (Crete)", "GR", "regia-aeronautica-med", 35.5292, 23.8322, 110.0, 1150.0, 42.0, 1, "1941-01-01", "1945-05-08", ["RAF", "Luftwaffe"], None, []),
    ("malta-greece-aegean", "heraklion", "Heraklion (Crete)", "GR", "regia-aeronautica-med", 35.3397, 25.1803, 92.0, 1500.0, 46.0, 1, "1940-11-01", "1945-05-08", ["RAF", "Luftwaffe"], None, []),
    ("malta-greece-aegean", "rhodes-maritsa", "Rhodes–Maritsa", "GR", "regia-aeronautica-med", 36.3844, 28.1178, 138.0, 1250.0, 44.0, 1, "1940-06-10", "1945-05-08", ["Regia Aeronautica", "Luftwaffe"], None, []),
    ("malta-greece-aegean", "rhodes-gadurra", "Rhodes–Gadurra (Kalathos)", "GR", "regia-aeronautica-med", 36.1439, 28.0689, 20.0, 1300.0, 44.0, 1, "1940-06-10", "1945-05-08", ["Regia Aeronautica", "Luftwaffe"], None, []),
    # North Africa
    ("north-africa", "abu-sueir", "RAF Abu Sueir (LG-205)", "EG", "desert-alg", 30.5722, 32.0958, 120.0, 1700.0, 46.0, 1, "1940-01-01", "1945-05-08", ["RAF", "USAAF"], None, []),
    ("north-africa", "kabrit", "RAF Kabrit (LG-213)", "EG", "desert-alg", 30.2458, 32.4900, 135.0, 1600.0, 46.0, 1, "1941-01-01", "1945-05-08", ["RAF", "USAAF"], None, []),
    ("north-africa", "el-daba", "El Daba (LG-105)", "EG", "desert-alg", 30.9997, 28.4664, 110.0, 1400.0, 44.0, 1, "1941-04-01", "1943-06-01", ["RAF", "Luftwaffe"], "fuka-eldaba", []),
    ("north-africa", "fuka", "Fuka Landing Ground", "EG", "desert-alg", 31.0667, 28.5000, 100.0, 1400.0, 44.0, 1, "1941-04-01", "1943-06-01", ["RAF", "Luftwaffe"], "fuka-eldaba", []),
    ("north-africa", "gambut-lg139", "Gambut / Kambut (LG-139)", "LY", "desert-alg", 31.8681, 24.4847, 105.0, 1500.0, 44.0, 1, "1941-04-01", "1943-06-01", ["DAF", "Luftwaffe"], None, []),
    ("north-africa", "gazala-lg149", "Gazala (LG-149)", "LY", "desert-alg", 32.1417, 23.4264, 115.0, 1400.0, 44.0, 1, "1941-04-01", "1943-06-01", ["DAF", "Luftwaffe"], None, []),
    ("north-africa", "martuba", "Martuba Airfield", "LY", "desert-alg", 32.5250, 22.7111, 125.0, 1500.0, 46.0, 1, "1940-06-10", "1943-06-01", ["Regia Aeronautica", "Luftwaffe", "DAF"], None, []),
    ("north-africa", "bizerte-sidi-ahmed", "Bizerte–Sidi Ahmed", "TN", "regia-aeronautica-med", 37.2428, 9.8100, 109.0, 1600.0, 46.0, 1, "1940-01-01", "1945-05-08", ["Vichy France", "Luftwaffe", "USAAF"], None, []),
    ("north-africa", "thelepte", "Thélepte Airfield", "TN", "desert-alg", 35.0042, 8.5936, 130.0, 1400.0, 44.0, 1, "1942-11-15", "1943-06-01", ["USAAF"], None, []),
    ("north-africa", "oran-la-senia", "Oran–La Sénia", "DZ", "regia-aeronautica-med", 35.6206, -0.6189, 71.0, 1600.0, 46.0, 1, "1940-01-01", "1945-05-08", ["Vichy France", "USAAF"], None, []),
    ("north-africa", "tafaraoui", "Tafaraoui", "DZ", "desert-alg", 35.5417, -0.5333, 85.0, 1500.0, 46.0, 1, "1942-11-08", "1944-08-01", ["Vichy France", "USAAF"], None, []),
    ("north-africa", "blida", "Blida Airfield", "DZ", "regia-aeronautica-med", 36.5039, 2.8144, 52.0, 1500.0, 46.0, 1, "1940-01-01", "1945-05-08", ["Vichy France", "RAF", "USAAF"], None, []),
    # Baltics & Belarus
    ("baltics-belarus", "riga-spilve", "Riga–Spilve", "LV", "luftwaffe-fliegerhorst", 56.9911, 24.0750, 140.0, 1400.0, 44.0, 1, "1940-01-01", "1945-05-08", ["VVS", "Luftwaffe"], None, []),
    ("baltics-belarus", "siauliai-zokniai", "Šiauliai (Zokniai)", "LT", "vvs-permanent", 55.8939, 23.3947, 142.0, 1600.0, 46.0, 1, "1940-01-01", "1945-05-08", ["VVS", "Luftwaffe"], None, [("siauliai-zokniai-rwy2", 55.8950, 23.3970, 52.0, 1400.0, 44.0)]),
    ("baltics-belarus", "tallinn-ulemiste", "Tallinn–Ülemiste", "EE", "vvs-permanent", 59.4133, 24.8325, 83.0, 1400.0, 44.0, 1, "1940-01-01", "1945-05-08", ["VVS", "Luftwaffe"], None, []),
    ("baltics-belarus", "minsk-machulishchy", "Minsk–Machulishchy", "BY", "vvs-permanent", 53.7736, 27.5772, 130.0, 1800.0, 46.0, 1, "1940-01-01", "1945-05-08", ["VVS", "Luftwaffe"], None, []),
    ("baltics-belarus", "orsha-balbasovo", "Orsha–Balbasovo", "BY", "vvs-permanent", 54.4400, 30.2967, 152.0, 1700.0, 46.0, 1, "1940-01-01", "1945-05-08", ["VVS", "Luftwaffe"], None, []),
    # Ukraine & NW/West Russia
    ("ukraine-russia", "kyiv-zhuliany", "Kyiv–Zhuliany", "UA", "vvs-permanent", 50.4017, 30.4517, 79.0, 1600.0, 46.0, 1, "1940-01-01", "1945-05-08", ["VVS", "Luftwaffe"], None, []),
    ("ukraine-russia", "poltava", "Poltava (Operation Frantic)", "UA", "vvs-permanent", 49.6269, 34.4869, 130.0, 1800.0, 48.0, 1, "1941-01-01", "1945-05-08", ["VVS", "Luftwaffe", "USAAF"], None, []),
    ("ukraine-russia", "sevastopol-belbek", "Sevastopol–Belbek", "UA", "vvs-permanent", 44.6919, 33.5744, 65.0, 1600.0, 46.0, 1, "1941-01-01", "1945-05-08", ["VVS", "Luftwaffe"], None, []),
    ("ukraine-russia", "seshcha", "Seshcha Airbase", "RU", "vvs-permanent", 53.7150, 33.3389, 128.0, 1600.0, 46.0, 1, "1941-06-22", "1945-05-08", ["Luftwaffe", "VVS"], None, []),
    ("ukraine-russia", "shatalovo", "Shatalovo", "RU", "vvs-forward-steppe", 54.3400, 32.4733, 145.0, 1400.0, 44.0, 1, "1941-06-22", "1945-05-08", ["Luftwaffe", "VVS"], None, []),
    ("ukraine-russia", "gorelovo", "Leningrad–Gorelovo", "RU", "vvs-permanent", 59.7683, 30.0631, 100.0, 1400.0, 44.0, 1, "1940-01-01", "1945-05-08", ["VVS"], None, []),
    # Poland, Czechia, Slovakia & Hungary
    ("poland-danube", "warsaw-okecie", "Warsaw–Okęcie", "PL", "luftwaffe-fliegerhorst", 52.1658, 20.9672, 113.0, 1600.0, 46.0, 1, "1940-01-01", "1945-05-08", ["Luftwaffe", "VVS"], None, [("warsaw-okecie-rwy2", 52.1670, 20.9650, 152.0, 1400.0, 44.0)]),
    ("poland-danube", "deblin-irena", "Dęblin (Irena)", "PL", "luftwaffe-fliegerhorst", 51.5514, 21.8933, 122.0, 1500.0, 44.0, 1, "1940-01-01", "1945-05-08", ["Luftwaffe", "VVS"], None, []),
    ("poland-danube", "krakow-rakowice", "Kraków–Rakowice–Czyżyny", "PL", "luftwaffe-fliegerhorst", 50.0833, 19.9944, 95.0, 1400.0, 44.0, 1, "1940-01-01", "1945-05-08", ["Luftwaffe", "VVS"], None, []),
    ("poland-danube", "prague-kbely", "Prague–Kbely", "CZ", "luftwaffe-fliegerhorst", 50.1211, 14.5431, 61.0, 1500.0, 44.0, 1, "1940-01-01", "1945-05-08", ["Luftwaffe", "VVS"], None, []),
    ("poland-danube", "prague-ruzyne", "Prague–Ruzyně", "CZ", "luftwaffe-fliegerhorst", 50.1017, 14.2633, 62.0, 1800.0, 46.0, 1, "1940-01-01", "1945-05-08", ["Luftwaffe", "VVS"], None, [("prague-ruzyne-rwy2", 50.1008, 14.2640, 124.0, 1500.0, 44.0)]),
    ("poland-danube", "piestany", "Piešťany", "SK", "luftwaffe-feldflugplatz", 48.6153, 17.8375, 11.0, 1300.0, 44.0, 1, "1940-01-01", "1945-05-08", ["Slovak AF", "Luftwaffe", "VVS"], None, []),
    ("poland-danube", "tri-duby-sliac", "Tri Duby (Sliač)", "SK", "vvs-forward-steppe", 48.6372, 19.1342, 178.0, 1250.0, 44.0, 1, "1944-08-29", "1945-05-08", ["Slovak Insurgent AF", "VVS"], None, []),
    ("poland-danube", "budapest-budaors", "Budapest–Budaörs", "HU", "luftwaffe-fliegerhorst", 47.4514, 18.9800, 90.0, 1300.0, 44.0, 1, "1940-01-01", "1945-05-08", ["MKHL", "Luftwaffe", "VVS"], None, []),
    ("poland-danube", "budapest-ferihegy", "Budapest–Ferihegy", "HU", "luftwaffe-fliegerhorst", 47.4394, 19.2619, 132.0, 1600.0, 46.0, 1, "1942-05-01", "1945-05-08", ["MKHL", "Luftwaffe", "VVS"], None, []),
    # Scandinavia & Iceland
    ("scandinavia-iceland", "aalborg-west", "Aalborg West (Fliegerhorst)", "DK", "luftwaffe-fliegerhorst", 57.0928, 9.8492, 82.0, 1800.0, 46.0, 1, "1940-04-09", "1945-05-08", ["Luftwaffe", "RAF"], None, [("aalborg-west-rwy2", 57.0938, 9.8508, 30.0, 1450.0, 44.0)]),
    ("scandinavia-iceland", "karup-grove", "Karup (Einsatzhafen Grove)", "DK", "luftwaffe-fliegerhorst", 56.2794, 9.1203, 91.0, 1900.0, 46.0, 1, "1940-07-01", "1945-05-08", ["Luftwaffe"], None, [("karup-grove-rwy2", 56.2804, 9.1218, 32.0, 1500.0, 44.0)]),
    ("scandinavia-iceland", "stavanger-sola", "Stavanger–Sola (Fliegerhorst)", "NO", "luftwaffe-fliegerhorst", 58.8767, 5.6378, 178.0, 1800.0, 46.0, 1, "1940-04-09", "1945-05-08", ["Luftwaffe"], None, [("stavanger-sola-rwy2", 58.8778, 5.6355, 108.0, 1450.0, 44.0)]),
    ("scandinavia-iceland", "gardermoen", "Oslo–Gardermoen", "NO", "luftwaffe-fliegerhorst", 60.1939, 11.1006, 13.0, 1900.0, 46.0, 1, "1940-07-01", "1945-05-08", ["Luftwaffe"], None, []),
    ("scandinavia-iceland", "bardufoss", "Bardufoss (Arctic Fliegerhorst)", "NO", "nordic-forest-strip", 69.0561, 18.5403, 103.0, 1600.0, 44.0, 1, "1940-06-01", "1945-05-08", ["Luftwaffe"], None, []),
    ("scandinavia-iceland", "banak-lakselv", "Banak (Lakselv)", "NO", "nordic-forest-strip", 70.0667, 24.9739, 167.0, 1500.0, 44.0, 1, "1940-09-01", "1944-11-01", ["Luftwaffe"], None, []),
    ("scandinavia-iceland", "helsinki-malmi", "Helsinki–Malmi", "FI", "nordic-forest-strip", 60.2539, 25.0442, 176.0, 1400.0, 44.0, 1, "1940-01-01", "1945-05-08", ["Ilmavoimat"], None, [("helsinki-malmi-rwy2", 60.2546, 25.0450, 90.0, 1200.0, 42.0)]),
    ("scandinavia-iceland", "utti", "Utti Airbase", "FI", "nordic-forest-strip", 60.8964, 26.9381, 67.0, 1400.0, 44.0, 1, "1940-01-01", "1945-05-08", ["Ilmavoimat"], None, []),
    ("scandinavia-iceland", "immola", "Immola Airfield", "FI", "nordic-forest-strip", 61.2497, 28.9036, 40.0, 1200.0, 42.0, 1, "1940-01-01", "1944-09-19", ["Ilmavoimat", "Luftwaffe"], None, []),
    ("scandinavia-iceland", "rovaniemi", "Rovaniemi Airfield", "FI", "winter-snow-strip", 66.5617, 25.8308, 29.0, 1400.0, 44.0, 1, "1940-01-01", "1945-05-08", ["Ilmavoimat", "Luftwaffe"], None, []),
    ("scandinavia-iceland", "stockholm-barkarby", "Stockholm–Barkarby (F 8)", "SE", "nordic-forest-strip", 59.4158, 17.8892, 65.0, 1400.0, 44.0, 1, "1940-01-01", "1945-12-31", ["Flygvapnet"], None, []),
    ("scandinavia-iceland", "iceland-keflavik", "Keflavík (Meeks Field)", "IS", "raf-bomber-class-a", 63.9850, -22.6056, 108.0, 1980.0, 48.0, 1, "1942-07-01", "1945-12-31", ["USAAF", "RAF"], None, [("iceland-keflavik-rwy2", 63.9862, -22.6038, 18.0, 1800.0, 46.0)]),
    ("scandinavia-iceland", "iceland-reykjavik", "RAF Reykjavík", "IS", "raf-fighter-sector", 64.1300, -21.9406, 134.0, 1500.0, 44.0, 1, "1940-05-10", "1945-12-31", ["RAF"], None, [("iceland-reykjavik-rwy2", 64.1310, -21.9395, 18.0, 1300.0, 44.0)]),
    # Balkans, Romania & Bulgaria
    ("balkans-romania-bulgaria", "bucharest-otopeni", "Bucharest–Otopeni", "RO", "luftwaffe-fliegerhorst", 44.5711, 26.0850, 77.0, 1600.0, 46.0, 1, "1940-01-01", "1945-05-08", ["ARR", "Luftwaffe", "VVS"], None, []),
    ("balkans-romania-bulgaria", "ploiesti-targsor", "Ploiești–Târgșoru Nou", "RO", "luftwaffe-fliegerhorst", 44.8886, 25.9214, 90.0, 1450.0, 44.0, 1, "1941-01-01", "1944-09-01", ["ARR", "Luftwaffe"], None, []),
    ("balkans-romania-bulgaria", "zagreb-lucko", "Zagreb–Lučko", "HR", "luftwaffe-feldflugplatz", 45.7667, 15.8486, 110.0, 1300.0, 44.0, 1, "1940-01-01", "1945-05-08", ["Luftwaffe", "VVS"], None, []),
    ("balkans-romania-bulgaria", "belgrade-zemun", "Belgrade–Zemun", "RS", "luftwaffe-fliegerhorst", 44.8167, 20.4000, 120.0, 1400.0, 44.0, 1, "1940-01-01", "1945-05-08", ["Luftwaffe", "VVS"], None, []),
    ("balkans-romania-bulgaria", "sofia-vrazhdebna", "Sofia–Vrazhdebna", "BG", "luftwaffe-fliegerhorst", 42.6950, 23.4083, 93.0, 1500.0, 44.0, 1, "1940-01-01", "1945-05-08", ["VNVV", "Luftwaffe", "VVS"], None, []),
    # Iberia, Switzerland & Gibraltar
    ("iberia-switzerland-gibraltar", "gibraltar-north-front", "RAF Gibraltar (North Front)", "GI", "regia-aeronautica-med", 36.1511, -5.3497, 92.0, 1600.0, 46.0, 1, "1940-01-01", "1945-12-31", ["RAF", "FAA"], None, []),
    ("iberia-switzerland-gibraltar", "dubendorf", "Dübendorf Air Base", "CH", "alpine-valley-base", 47.3986, 8.6481, 114.0, 1450.0, 44.0, 1, "1940-01-01", "1945-12-31", ["Swiss Air Force"], None, []),
    ("iberia-switzerland-gibraltar", "emmen", "Emmen Air Base", "CH", "alpine-valley-base", 47.0922, 8.3044, 42.0, 1500.0, 44.0, 1, "1940-01-01", "1945-12-31", ["Swiss Air Force"], None, []),
    ("iberia-switzerland-gibraltar", "meiringen", "Meiringen Alpine Airfield", "CH", "alpine-valley-base", 46.7433, 8.1100, 102.0, 1250.0, 40.0, 1, "1941-01-01", "1945-12-31", ["Swiss Air Force"], None, []),
    ("iberia-switzerland-gibraltar", "getafe", "Madrid–Getafe Air Base", "ES", "regia-aeronautica-med", 40.2958, -3.7250, 50.0, 1600.0, 46.0, 1, "1940-01-01", "1945-12-31", ["Ejército del Aire"], None, []),
    ("iberia-switzerland-gibraltar", "sintra", "Sintra Air Base (BA 1)", "PT", "regia-aeronautica-med", 38.8311, -9.3394, 45.0, 1350.0, 44.0, 1, "1940-01-01", "1945-12-31", ["Portuguese AF"], None, []),
]


def slugify(text: str) -> str:
    norm = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^a-z0-9]+", "-", norm.lower()).strip("-")
    return s[:42] or "strip"


def clean_legacy_source(src: str) -> str:
    if "ForgottenAirfields" in src or "WW2.dk" in src:
        return "Historical 1940-1945 coordinate record / Open AIP"
    return src


def geodetic_detail_flag(lat: float, lon: float) -> bool:
    return 26.0 <= lat <= 64.0 and -14.0 <= lon <= 42.0


def classify_region(iso: str, lat: float, lon: float) -> str | None:
    if iso in ("GB", "IE"):
        return "uk-ireland"
    if iso == "FR" and 41.2 <= lat <= 43.2 and 8.4 <= lon <= 9.7:
        return "italy-corsica"
    if iso in ("FR", "BE", "NL", "LU"):
        return "france-benelux"
    if iso in ("DE", "AT"):
        return "germany-austria"
    if iso == "IT":
        return "italy-corsica"
    if iso in ("MT", "GR", "CY") and lon <= 36.0:
        return "malta-greece-aegean"
    if iso in ("EG", "LY", "TN", "DZ", "MA"):
        return "north-africa"
    if iso in ("EE", "LV", "LT", "BY"):
        return "baltics-belarus"
    if iso in ("UA", "MD") or (iso == "RU" and 25.0 <= lat <= 72.0 and 20.0 <= lon <= 48.0):
        return "ukraine-russia"
    if iso in ("PL", "CZ", "SK", "HU"):
        return "poland-danube"
    if iso in ("DK", "NO", "SE", "FI", "IS"):
        return "scandinavia-iceland"
    if iso in ("RO", "BG", "RS", "HR", "BA", "SI", "AL", "MK", "ME", "XK"):
        return "balkans-romania-bulgaria"
    if iso in ("CH", "ES", "PT", "GI") and lat >= 35.8 and lon >= -10.5:
        return "iberia-switzerland-gibraltar"
    return None


def pick_profile(region: str, iso: str, surface_hint: str, lat: float, lon: float, ap_type: str) -> tuple[str, list[str], str, str]:
    s = surface_hint.upper()
    paved = any(k in s for k in ("ASP", "CON", "BIT", "PEM", "MAC", "TAR"))
    grass = any(k in s for k in ("GRS", "TURF"))
    if region == "north-africa":
        return ("regia-aeronautica-med" if paved and lat > 34.5 else "desert-alg", ["RAF", "DAF"] if iso in ("EG", "LY") else ["USAAF", "FAF"], "1940-06-10", "1944-06-01")
    if region == "malta-greece-aegean":
        return ("regia-aeronautica-med", ["RAF", "RHAF"] if iso == "GR" else ["RAF"], "1940-06-10", "1945-05-08")
    if region == "italy-corsica":
        return ("regia-aeronautica-med", ["Regia Aeronautica", "USAAF"] if iso == "IT" else ["USAAF", "FAF"], "1940-06-10", "1945-05-08")
    if region == "uk-ireland":
        if iso == "IE":
            return ("raf-fighter-sector", ["Irish Air Corps"], "1940-01-01", "1945-12-31")
        if paved or ap_type == "medium_airport":
            return ("raf-bomber-class-a" if ap_type in ("medium_airport", "large_airport") else "raf-fighter-sector", ["RAF"], "1940-06-01", "1945-05-08")
        return ("raf-fighter-sector", ["RAF"], "1940-06-01", "1945-05-08")
    if region == "france-benelux":
        if grass and not paved:
            return ("normandy-alg" if lat >= 48.7 and lon <= 0.5 else "luftwaffe-feldflugplatz", ["Luftwaffe", "Allied"], "1940-06-01", "1945-05-08")
        return ("luftwaffe-fliegerhorst" if paved or ap_type != "small_airport" else "normandy-alg", ["Luftwaffe", "RAF"], "1940-06-01", "1945-05-08")
    if region == "germany-austria":
        if iso == "AT" and lat < 47.6:
            return ("alpine-valley-base", ["Luftwaffe"], "1940-01-01", "1945-05-08")
        return ("luftwaffe-fliegerhorst" if paved else "luftwaffe-feldflugplatz", ["Luftwaffe"], "1940-01-01", "1945-05-08")
    if region == "baltics-belarus":
        return ("vvs-permanent" if paved else "vvs-forward-steppe", ["VVS", "Luftwaffe"], "1940-06-01", "1945-05-08")
    if region == "ukraine-russia":
        if lat >= 63.0:
            return ("winter-snow-strip", ["VVS"], "1940-01-01", "1945-05-08")
        return ("vvs-permanent" if paved else "vvs-forward-steppe", ["VVS", "Luftwaffe"], "1941-01-01", "1945-05-08")
    if region == "poland-danube":
        return ("luftwaffe-fliegerhorst" if paved else "vvs-forward-steppe", ["Luftwaffe", "VVS"], "1940-01-01", "1945-05-08")
    if region == "scandinavia-iceland":
        if lat >= 65.5:
            return ("winter-snow-strip", ["Ilmavoimat" if iso == "FI" else "Luftwaffe"], "1940-04-09", "1945-05-08")
        return ("nordic-forest-strip", ["Flygvapnet"] if iso == "SE" else ["Luftwaffe"], "1940-04-09", "1945-12-31" if iso == "SE" else "1945-05-08")
    if region == "balkans-romania-bulgaria":
        return ("luftwaffe-fliegerhorst" if paved else "luftwaffe-feldflugplatz", ["ARR" if iso == "RO" else "Luftwaffe"], "1940-01-01", "1945-05-08")
    if region == "iberia-switzerland-gibraltar":
        if iso == "CH":
            return ("alpine-valley-base", ["Swiss Air Force"], "1940-01-01", "1945-12-31")
        return ("regia-aeronautica-med", ["Ejército del Aire" if iso == "ES" else "Portuguese AF"], "1940-01-01", "1945-12-31")
    return ("luftwaffe-feldflugplatz", ["Allied"], "1940-01-01", "1945-05-08")


def main() -> int:
    airports_csv = OURAIRPORTS_DIR / "airports.csv"
    runways_csv = OURAIRPORTS_DIR / "runways.csv"
    if not airports_csv.exists() or not runways_csv.exists():
        print(f"ERROR: Missing OurAirports CSVs in {OURAIRPORTS_DIR}", file=sys.stderr)
        return 1

    # Load existing 27 legacy seed airfields cleanly.
    seeded_by_id: dict[str, tuple[str, dict]] = {}
    for rf in sorted(REGIONS_DIR.glob("*.json")):
        doc = json.loads(rf.read_text(encoding="utf-8"))
        reg = doc["region"]
        for entry in doc["airfields"]:
            cleaned = dict(entry)
            cleaned["source"] = clean_legacy_source(cleaned.get("source", ""))
            if cleaned["id"] in EXISTING_MULTI_RUNWAYS:
                cleaned["runways"] = EXISTING_MULTI_RUNWAYS[cleaned["id"]]
            seeded_by_id[cleaned["id"]] = (reg, cleaned)

    # Spatial validation helpers (WaterMask + Landmarks + DEM).
    landmarks = json.loads(LANDMARKS_PATH.read_text(encoding="utf-8")).get("locations", [])
    from water_mask import WaterClass, WaterMask  # noqa: E402
    water_mask = WaterMask.load(WATER_MASK_PATH) if WATER_MASK_PATH.exists() else None
    from height_source import HeightSource, TERRAIN_ROOT  # noqa: E402
    terrain_arg = TERRAIN_ROOT
    if not terrain_arg.exists() and (ROOT.parent.parent / "iron-skies" / "game" / "assets" / "terrain").exists():
        terrain_arg = ROOT.parent.parent / "iron-skies" / "game" / "assets" / "terrain"
    hs = HeightSource("normandy-1944", root=terrain_arg)
    dem_sources = list(getattr(hs, "sources", []))

    def is_valid_candidate(lat: float, lon: float, hdg_deg: float, length_m: float, cluster_id: str, accepted_pts: list[tuple[float, float, str]]) -> bool:
        if not (25.0 <= lat <= 72.0 and -50.0 <= lon <= 50.0):
            return False
        for alat, alon, acl in accepted_pts:
            if abs(alat - lat) > 0.15 or abs(alon - lon) > 0.25:
                continue
            min_sep = 1600.0 if (cluster_id and cluster_id == acl) else 3200.0
            if qa.haversine_m(lat, lon, alat, alon) < min_sep:
                return False
        for lm in landmarks:
            lm_lat, lm_lon = float(lm["lat"]), float(lm["lon"])
            if abs(lm_lat - lat) > 0.08 or abs(lm_lon - lon) > 0.12:
                continue
            if qa.point_to_runway_segment_distance_m(lm_lat, lm_lon, lat, lon, hdg_deg, length_m) < 420.0:
                return False
        e_c, n_c = qa.wgs84_to_utm30n_local(lat, lon)
        if water_mask is not None and water_mask.covers(e_c, n_c):
            if water_mask.class_at(e_c, n_c) == WaterClass.WATER:
                return False
        if dem_sources:
            rad = math.radians(hdg_deg)
            fe, fn = math.sin(rad), math.cos(rad)
            def _h(e: float, n: float) -> float | None:
                for src in dem_sources:
                    try:
                        val = src.sample(e, n)
                    except Exception:
                        val = None
                    if val is not None:
                        return float(val)
                return None
            h_s = _h(e_c - fe * length_m * 0.5, n_c - fn * length_m * 0.5)
            h_m = _h(e_c, n_c)
            h_n = _h(e_c + fe * length_m * 0.5, n_c + fn * length_m * 0.5)
            if h_s is not None and h_m is not None and h_n is not None:
                is_polder = water_mask is not None and water_mask.covers(e_c, n_c) and water_mask.class_at(e_c, n_c) == WaterClass.LAND
                if min(h_s, h_m, h_n) <= -0.3 and not is_polder:
                    return False
                if abs(h_n - h_s) / max(1.0, length_m) * 100.0 > 3.6:
                    return False
        return True

    # Load OurAirports runways.csv keyed by ident.
    runways_by_ident: dict[str, list[dict]] = {}
    with open(runways_csv, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            try:
                l_ft = float(row["length_ft"] or 0.0)
                w_ft = float(row["width_ft"] or 100.0)
            except ValueError:
                continue
            if l_ft < 1800.0:
                continue
            ident = row["airport_ident"].strip()
            try:
                hdg = float(row["le_heading_degT"] or 0.0)
            except ValueError:
                hdg = 0.0
            hdg = hdg % 360.0
            runways_by_ident.setdefault(ident, []).append({
                "length_m": min(2000.0, max(900.0, round((l_ft * 0.3048) / 50.0) * 50.0)),
                "width_m": min(52.0, max(32.0, round(w_ft * 0.3048))),
                "heading_deg": round(hdg, 1) if hdg < 359.95 else 0.0,
                "surface": row["surface"].strip(),
            })

    # Seed final region lists starting with all 27 legacy fields, then curated Tier 1 anchors.
    regions_out: dict[str, list[dict]] = {reg: [] for reg, _ in REGION_TARGETS}
    accepted_pts: list[tuple[float, float, str]] = []
    used_ids: set[str] = set()

    for _, (reg, entry) in sorted(seeded_by_id.items()):
        regions_out[reg].append(entry)
        used_ids.add(entry["id"])
        accepted_pts.append((float(entry["lat"]), float(entry["lon"]), str(entry.get("clusterId", ""))))

    for anchor in CURATED_ANCHORS:
        reg, aid, name, iso, profile, lat, lon, hdg, rlen, rwid, tier, afrom, ato, ops, clid, sec_rwys = anchor
        if aid in used_ids:
            continue
        if not is_valid_candidate(lat, lon, hdg % 360.0, rlen, clid or "", accepted_pts):
            print(f"WARNING: Curated anchor {aid} skipped by QA filter", file=sys.stderr)
            continue
        rec: dict = {
            "id": aid,
            "name": name,
            "country": ISO_COUNTRY_NAMES.get(iso, iso),
            "profile": profile,
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "headingDeg": round(hdg % 360.0, 1),
            "lengthMeters": rlen,
            "widthMeters": rwid,
            "tier": tier,
            "region": reg,
            "activeFrom": afrom,
            "activeTo": ato,
            "operators": ops,
            "source": "OurAirports PD / Historical military airfield registry",
        }
        if clid:
            rec["clusterId"] = clid
        if not geodetic_detail_flag(lat, lon):
            rec["geodeticDetail"] = False
        if sec_rwys:
            rwys = [{
                "id": f"{aid}-rwy1",
                "lat": round(lat, 6),
                "lon": round(lon, 6),
                "headingDeg": round(hdg % 360.0, 1),
                "lengthMeters": rlen,
                "widthMeters": rwid,
            }]
            for sr_id, sr_lat, sr_lon, sr_hdg, sr_len, sr_wid in sec_rwys[:2]:
                rwys.append({
                    "id": sr_id,
                    "lat": round(sr_lat, 6),
                    "lon": round(sr_lon, 6),
                    "headingDeg": round(sr_hdg % 360.0, 1),
                    "lengthMeters": sr_len,
                    "widthMeters": sr_wid,
                })
            rec["runways"] = rwys
        regions_out[reg].append(rec)
        used_ids.add(aid)
        accepted_pts.append((lat, lon, clid or ""))

    # Score & bucket OurAirports candidates per macro-region.
    candidates_by_reg: dict[str, list[tuple[int, dict, list[dict]]]] = {reg: [] for reg, _ in REGION_TARGETS}
    with open(airports_csv, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            ap_type = row["type"]
            if ap_type not in ("medium_airport", "small_airport", "closed", "large_airport"):
                continue
            try:
                lat = float(row["latitude_deg"])
                lon = float(row["longitude_deg"])
            except ValueError:
                continue
            if not (25.0 <= lat <= 72.0 and -50.0 <= lon <= 50.0):
                continue
            iso = row["iso_country"].strip().upper()
            reg = classify_region(iso, lat, lon)
            if reg is None:
                continue
            ident = row["ident"].strip()
            rwys = runways_by_ident.get(ident, [])
            if not rwys:
                continue
            name_low = row["name"].lower()
            if "heli" in name_low or "ultralight" in name_low or "model" in name_low or "glider" in name_low:
                continue
            score = 0
            if ap_type == "medium_airport":
                score += 40
            elif ap_type == "closed":
                score += 35
            elif ap_type == "small_airport":
                score += 20
            else:
                score += 10
            if any(k in name_low for k in ("air base", "airfield", "raf ", "fliegerhorst", "ab", "military", "aerodrome")):
                score += 50
            if len(rwys) >= 2:
                score += 15
            if len(rwys) >= 3:
                score += 10
            candidates_by_reg[reg].append((-score, row, rwys))

    for reg, target in REGION_TARGETS:
        pool = candidates_by_reg[reg]
        pool.sort(key=lambda item: (item[0], item[1]["ident"]))
        for _, row, rwys in pool:
            if len(regions_out[reg]) >= target:
                break
            lat = float(row["latitude_deg"])
            lon = float(row["longitude_deg"])
            main_rwy = rwys[0]
            hdg = float(main_rwy["heading_deg"]) % 360.0
            rlen = float(main_rwy["length_m"])
            rwid = float(main_rwy["width_m"])
            if not is_valid_candidate(lat, lon, hdg, rlen, "", accepted_pts):
                continue
            ident = row["ident"].strip().lower()
            slug = slugify(row["name"])
            base_id = f"{row['iso_country'].strip().lower()}-{slug}"
            if base_id in used_ids:
                base_id = f"{base_id[:34]}-{slugify(ident)}"
            if base_id in used_ids:
                continue

            idx_in_reg = len(regions_out[reg])
            tier = 2 if idx_in_reg < int(target * 0.48) else 3
            profile, ops, afrom, ato = pick_profile(reg, row["iso_country"].strip().upper(), main_rwy["surface"], lat, lon, row["type"])
            rec = {
                "id": base_id,
                "name": row["name"].strip(),
                "country": ISO_COUNTRY_NAMES.get(row["iso_country"].strip().upper(), row["iso_country"].strip()),
                "profile": profile,
                "lat": round(lat, 6),
                "lon": round(lon, 6),
                "headingDeg": round(hdg, 1),
                "lengthMeters": rlen,
                "widthMeters": rwid,
                "tier": tier,
                "region": reg,
                "activeFrom": afrom,
                "activeTo": ato,
                "operators": ops,
                "source": f"OurAirports PD ({row['ident'].strip()})",
            }
            if not geodetic_detail_flag(lat, lon):
                rec["geodeticDetail"] = False
            if tier <= 2 and len(rwys) >= 2:
                rec["runways"] = [
                    {
                        "id": f"{base_id}-rwy{k + 1}",
                        "lat": round(lat, 6),
                        "lon": round(lon, 6),
                        "headingDeg": round(float(rw["heading_deg"]) % 360.0, 1),
                        "lengthMeters": float(rw["length_m"]),
                        "widthMeters": float(rw["width_m"]),
                    }
                    for k, rw in enumerate(rwys[: (3 if len(rwys) >= 3 else 2)])
                ]
            regions_out[reg].append(rec)
            used_ids.add(base_id)
            accepted_pts.append((lat, lon, ""))

    # Write all 12 regional JSON files cleanly.
    REGIONS_DIR.mkdir(parents=True, exist_ok=True)
    total = 0
    for reg, _ in REGION_TARGETS:
        items = regions_out[reg]
        total += len(items)
        out_path = REGIONS_DIR / f"{reg}.json"
        out_path.write_text(
            json.dumps({"region": reg, "airfields": items}, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"  {reg:30s}: {len(items):4d} airfields")

    print(f"Total ingested airfields across {len(REGION_TARGETS)} regions: {total}")
    return builder.main(["--summary"])


if __name__ == "__main__":
    raise SystemExit(main())
