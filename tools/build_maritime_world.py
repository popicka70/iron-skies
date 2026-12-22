#!/usr/bin/env python3
"""Generate and water-verify continental WW2 maritime ports, lanes, and berths.

Reads terrain/water packs read-only (europe-geodetic-1944/h300, europe-1944,
normandy-1944, polder-mask.json, water-*-1944 WS01 tiles) via
``tools/check_maritime_lanes.py``'s ``WaterOracle`` and writes:
  * ``game/assets/traffic/maritime_ports.json``
  * ``game/assets/traffic/maritime_lanes.json``
  * ``game/assets/traffic/maritime_berths.json``

Every port approach, lane segment (500 m / 200 m samples), and docked berth is
verified in navigable water with non-overlapping berth spacing before writing.
"""

from __future__ import annotations

import argparse
import heapq
import json
import math
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "tools"))
import check_maritime_lanes as cml  # noqa: E402

# Curated WW2 European & North African maritime ports:
# (portId, slug, name, region, kind, lat, lon, sea_bearing_deg, max_draft_m, faction, override)
PORT_DEFS: list[tuple[int, str, str, str, str, float, float, float, float, str, bool]] = [
    # English Channel (101-110)
    (101, "dover", "Dover", "english-channel", "NavalBase", 51.115, 1.335, 135, 11.0, "Allies", True),
    (102, "portsmouth", "Portsmouth", "english-channel", "NavalBase", 50.775, -1.075, 165, 12.0, "Allies", True),
    (103, "southampton", "Southampton", "english-channel", "CommercialPort", 50.775, -1.160, 160, 11.5, "Allies", True),
    (104, "plymouth", "Plymouth", "english-channel", "NavalBase", 50.320, -4.140, 185, 12.0, "Allies", True),
    (105, "weymouth", "Weymouth & Portland", "english-channel", "Anchorage", 50.590, -2.410, 140, 10.0, "Allies", True),
    (106, "falmouth", "Falmouth", "english-channel", "CommercialPort", 50.145, -5.030, 150, 10.5, "Allies", True),
    (107, "cherbourg", "Cherbourg", "english-channel", "NavalBase", 49.665, -1.620, 10, 12.0, "Allies", False),
    (108, "le-havre", "Le Havre", "english-channel", "CommercialPort", 49.475, 0.060, 275, 11.0, "Allies", False),
    (109, "dunkirk", "Dunkirk", "english-channel", "CommercialPort", 51.070, 2.360, 330, 9.5, "Axis", False),
    (110, "saint-malo", "Saint-Malo", "english-channel", "FishingHarbour", 48.670, -2.060, 325, 8.0, "Axis", False),
    # Bay of Biscay & Atlantic Iberia (201-209)
    (201, "brest", "Brest", "biscay", "NavalBase", 48.340, -4.530, 255, 13.0, "Axis", False),
    (202, "lorient", "Lorient", "biscay", "NavalBase", 47.695, -3.400, 215, 11.0, "Axis", False),
    (203, "saint-nazaire", "Saint-Nazaire", "biscay", "NavalBase", 47.225, -2.280, 225, 11.5, "Axis", False),
    (204, "la-rochelle", "La Rochelle / La Pallice", "biscay", "NavalBase", 46.140, -1.270, 250, 11.0, "Axis", False),
    (205, "le-verdon", "Le Verdon / Bordeaux", "biscay", "CommercialPort", 45.575, -1.160, 275, 10.5, "Axis", False),
    (206, "bilbao", "Bilbao", "biscay", "CommercialPort", 43.375, -3.090, 330, 10.0, "Neutral", True),
    (207, "vigo", "Vigo", "atlantic-iberia", "FishingHarbour", 42.200, -9.050, 260, 10.0, "Neutral", True),
    (208, "lisbon", "Lisbon", "atlantic-iberia", "CommercialPort", 38.650, -9.350, 240, 12.0, "Neutral", True),
    (209, "gibraltar", "Gibraltar", "western-med", "NavalBase", 36.090, -5.390, 210, 14.0, "Allies", True),
    # UK / Irish Sea / Scotland (301-310)
    (301, "thames-estuary", "London / Thames Estuary", "north-sea", "CommercialPort", 51.500, 0.950, 85, 11.0, "Allies", True),
    (302, "harwich", "Harwich", "north-sea", "NavalBase", 51.940, 1.380, 100, 10.0, "Allies", True),
    (303, "hull", "Hull / Humber", "north-sea", "CommercialPort", 53.580, 0.200, 85, 10.0, "Allies", True),
    (304, "newcastle", "Newcastle / Tyne", "north-sea", "CommercialPort", 55.020, -1.350, 75, 10.5, "Allies", True),
    (305, "edinburgh", "Edinburgh / Firth of Forth", "north-sea", "NavalBase", 56.040, -2.900, 65, 12.0, "Allies", True),
    (306, "scapa-flow", "Scapa Flow", "north-sea", "NavalBase", 58.850, -3.080, 160, 14.0, "Allies", True),
    (307, "liverpool", "Liverpool / Mersey", "irish-sea", "CommercialPort", 53.500, -3.280, 305, 12.0, "Allies", True),
    (308, "cardiff", "Cardiff / Bristol Channel", "irish-sea", "CommercialPort", 51.370, -3.220, 245, 10.5, "Allies", True),
    (309, "belfast", "Belfast", "irish-sea", "NavalBase", 54.680, -5.660, 50, 11.0, "Allies", True),
    (310, "dublin", "Dublin", "irish-sea", "CommercialPort", 53.340, -6.050, 95, 10.0, "Neutral", True),
    # North Sea / Low Countries / Germany (401-407)
    (401, "ostend", "Ostend", "north-sea", "FishingHarbour", 51.260, 2.880, 325, 8.5, "Axis", False),
    (402, "antwerp-scheldt", "Antwerp / Vlissingen", "north-sea", "CommercialPort", 51.430, 3.450, 290, 11.0, "Axis", False),
    (403, "rotterdam", "Rotterdam / Hook of Holland", "north-sea", "CommercialPort", 52.000, 3.950, 305, 12.0, "Axis", False),
    (404, "den-helder", "Den Helder", "north-sea", "NavalBase", 52.980, 4.650, 290, 10.0, "Axis", False),
    (405, "wilhelmshaven", "Wilhelmshaven", "north-sea", "NavalBase", 53.760, 8.050, 325, 12.0, "Axis", False),
    (406, "hamburg-cuxhaven", "Hamburg / Cuxhaven", "north-sea", "CommercialPort", 53.950, 8.520, 310, 11.5, "Axis", False),
    (407, "esbjerg", "Esbjerg", "north-sea", "FishingHarbour", 55.440, 8.200, 260, 9.0, "Axis", False),
    # Norway & Skagerrak / Kattegat (501-507)
    (501, "kristiansand", "Kristiansand", "norway", "NavalBase", 58.060, 8.030, 165, 12.0, "Axis", False),
    (502, "stavanger", "Stavanger", "norway", "CommercialPort", 59.020, 5.420, 265, 11.0, "Axis", False),
    (503, "bergen", "Bergen", "norway", "NavalBase", 60.350, 4.780, 265, 12.5, "Axis", False),
    (504, "trondheim", "Trondheim", "norway", "NavalBase", 63.520, 9.450, 310, 13.0, "Axis", False),
    (505, "oslo-fjord", "Oslo Fjord", "norway", "CommercialPort", 59.220, 10.600, 185, 11.5, "Axis", False),
    (506, "gothenburg", "Gothenburg", "baltic", "CommercialPort", 57.640, 11.650, 245, 11.0, "Neutral", True),
    (507, "copenhagen", "Copenhagen", "baltic", "CommercialPort", 55.690, 12.740, 100, 10.5, "Axis", False),
    # Baltic Sea (601-610)
    (601, "kiel", "Kiel", "baltic", "NavalBase", 54.470, 10.300, 45, 13.0, "Axis", False),
    (602, "rostock", "Rostock / Warnemunde", "baltic", "CommercialPort", 54.220, 12.080, 355, 10.0, "Axis", False),
    (603, "stettin", "Stettin / Swinemunde", "baltic", "CommercialPort", 53.980, 14.280, 15, 10.0, "Axis", False),
    (604, "danzig", "Danzig / Gdynia", "baltic", "NavalBase", 54.500, 18.780, 55, 12.0, "Axis", False),
    (605, "pillau", "Pillau / Konigsberg", "baltic", "NavalBase", 54.650, 19.720, 285, 10.5, "Axis", False),
    (606, "riga", "Riga", "baltic", "CommercialPort", 57.120, 23.950, 340, 10.0, "Axis", False),
    (607, "tallinn", "Tallinn", "baltic", "NavalBase", 59.520, 24.720, 350, 11.0, "Axis", False),
    (608, "stockholm", "Stockholm", "baltic", "CommercialPort", 59.050, 19.050, 125, 11.0, "Neutral", True),
    (609, "helsinki", "Helsinki", "baltic", "NavalBase", 60.050, 24.950, 175, 10.5, "Axis", False),
    (610, "leningrad", "Leningrad / Kronstadt", "baltic", "NavalBase", 60.040, 29.050, 285, 11.0, "Soviet", True),
    # Western & Central Mediterranean (701-712)
    (701, "barcelona", "Barcelona", "western-med", "CommercialPort", 41.330, 2.220, 130, 11.0, "Neutral", True),
    (702, "marseille", "Marseille", "western-med", "CommercialPort", 43.240, 5.250, 220, 12.0, "Axis", False),
    (703, "toulon", "Toulon", "western-med", "NavalBase", 43.040, 5.900, 185, 13.5, "Axis", False),
    (704, "ajaccio", "Ajaccio", "western-med", "Anchorage", 41.870, 8.660, 235, 10.5, "Allies", False),
    (705, "genoa", "Genoa", "western-med", "CommercialPort", 44.360, 8.900, 195, 12.0, "Axis", False),
    (706, "la-spezia", "La Spezia", "western-med", "NavalBase", 44.010, 9.850, 200, 13.0, "Axis", False),
    (707, "civitavecchia", "Civitavecchia / Rome", "central-med", "CommercialPort", 42.060, 11.730, 230, 10.5, "Allies", False),
    (708, "naples", "Naples", "central-med", "NavalBase", 40.780, 14.220, 215, 12.5, "Allies", False),
    (709, "palermo", "Palermo", "central-med", "CommercialPort", 38.170, 13.420, 35, 11.5, "Allies", False),
    (710, "messina", "Messina", "central-med", "Anchorage", 38.160, 15.610, 135, 11.0, "Allies", False),
    (711, "taranto", "Taranto", "central-med", "NavalBase", 40.390, 17.160, 205, 13.5, "Allies", False),
    (712, "valletta", "Valletta / Malta", "central-med", "NavalBase", 35.920, 14.560, 55, 13.5, "Allies", True),
    # Adriatic & Aegean (801-808)
    (801, "venice", "Venice", "adriatic", "CommercialPort", 45.320, 12.480, 125, 10.5, "Axis", False),
    (802, "trieste", "Trieste", "adriatic", "CommercialPort", 45.640, 13.660, 255, 11.0, "Axis", False),
    (803, "split", "Split", "adriatic", "FishingHarbour", 43.250, 16.050, 230, 10.0, "Axis", False),
    (804, "bari", "Bari", "adriatic", "CommercialPort", 41.180, 16.920, 40, 10.5, "Allies", False),
    (805, "brindisi", "Brindisi", "adriatic", "NavalBase", 40.690, 18.040, 50, 11.5, "Allies", False),
    (806, "piraeus", "Piraeus / Athens", "aegean", "CommercialPort", 37.750, 23.620, 200, 12.0, "Axis", False),
    (807, "thessaloniki", "Thessaloniki", "aegean", "CommercialPort", 40.500, 22.840, 195, 10.5, "Axis", False),
    (808, "heraklion", "Heraklion / Crete", "aegean", "NavalBase", 35.420, 25.180, 15, 11.0, "Axis", False),
    # North Africa (901-907)
    (901, "oran", "Oran", "north-africa", "NavalBase", 35.780, -0.640, 345, 12.0, "Allies", False),
    (902, "algiers", "Algiers", "north-africa", "CommercialPort", 36.820, 3.120, 35, 12.0, "Allies", False),
    (903, "bizerte", "Bizerte / Tunis", "north-africa", "NavalBase", 37.330, 9.960, 30, 12.0, "Allies", False),
    (904, "tripoli", "Tripoli", "north-africa", "CommercialPort", 32.950, 13.180, 5, 10.5, "Allies", False),
    (905, "benghazi", "Benghazi", "north-africa", "CommercialPort", 32.160, 19.960, 305, 10.0, "Allies", False),
    (906, "tobruk", "Tobruk", "north-africa", "NavalBase", 32.140, 24.060, 35, 11.0, "Allies", False),
    (907, "alexandria", "Alexandria", "eastern-med", "NavalBase", 31.260, 29.830, 330, 13.5, "Allies", True),
    (908, "port-said", "Port Said / Suez", "eastern-med", "CommercialPort", 31.320, 32.330, 20, 13.0, "Allies", True),
    (909, "mersa-matruh", "Mersa Matruh", "eastern-med", "Anchorage", 31.420, 27.250, 15, 9.5, "Allies", False),
    # Black Sea (951-954)
    (951, "constanta", "Constanta", "black-sea", "CommercialPort", 44.140, 28.760, 95, 11.0, "Axis", False),
    (952, "odessa", "Odessa", "black-sea", "CommercialPort", 46.440, 30.880, 115, 11.0, "Soviet", False),
    (953, "sevastopol", "Sevastopol", "black-sea", "NavalBase", 44.620, 33.340, 275, 13.0, "Soviet", False),
    (954, "varna", "Varna", "black-sea", "FishingHarbour", 43.180, 28.050, 105, 9.5, "Axis", False),
    (955, "feodosiya", "Feodosiya / Crimea", "black-sea", "CommercialPort", 44.980, 35.420, 145, 10.5, "Soviet", False),
    (956, "novorossiysk", "Novorossiysk", "black-sea", "NavalBase", 44.600, 37.750, 215, 12.5, "Soviet", True),
]


def _find_water_point(
    oracle: cml.WaterOracle,
    e0: float,
    n0: float,
    bearing_deg: float,
    min_clear_m: float,
    max_dist_m: float = 35000.0,
    step_m: float = 500.0,
) -> tuple[float, float]:
    """March seaward from (e0, n0) to find the closest verified water point with clearance."""
    angles = [0.0, 20.0, -20.0, 40.0, -40.0, 65.0, -65.0, 90.0, -90.0, 135.0, -135.0, 180.0]
    for d in range(0, int(max_dist_m) + 1, int(step_m)):
        for da in angles:
            if d == 0 and da != 0.0:
                continue
            rad = math.radians(bearing_deg + da)
            e = e0 + math.sin(rad) * d
            n = n0 + math.cos(rad) * d
            info = oracle.check_point(e, n)
            if not info["is_water"]:
                continue
            clr = oracle.nearest_land_m(e, n, min_clear_m, step_m=250.0, rays=8)
            if clr >= min_clear_m:
                return round(e, 1), round(n, 1)
    # Fallback with reduced clearance
    if min_clear_m > 300.0:
        return _find_water_point(oracle, e0, n0, bearing_deg, 300.0, max_dist_m + 15000.0, step_m)
    raise RuntimeError(f"Could not find navigable water near ({e0:.0f}, {n0:.0f})")


def _nudge_point_to_water(
    oracle: cml.WaterOracle, e: float, n: float, req_clear: float, max_r: float = 45000.0
) -> tuple[float, float]:
    info = oracle.check_point(e, n)
    if info["is_water"] and oracle.nearest_land_m(e, n, req_clear, step_m=250.0, rays=8) >= req_clear:
        return round(e, 1), round(n, 1)
    for r in range(1000, int(max_r) + 1, 1500):
        for k in range(16):
            ang = 2.0 * math.pi * k / 16.0
            pe = e + math.sin(ang) * r
            pn = n + math.cos(ang) * r
            if not oracle.check_point(pe, pn)["is_water"]:
                continue
            if oracle.nearest_land_m(pe, pn, req_clear, step_m=250.0, rays=8) >= req_clear:
                return round(pe, 1), round(pn, 1)
    raise RuntimeError(f"Could not nudge ({e:.0f}, {n:.0f}) to water with clear>={req_clear}m")


def _segment_ok(oracle: cml.WaterOracle, a: tuple[float, float], b: tuple[float, float], req_clear: float) -> tuple[bool, tuple[float, float]]:
    dx = b[0] - a[0]
    dy = b[1] - a[1]
    seg_len = math.hypot(dx, dy)
    steps = max(1, int(math.ceil(seg_len / cml.SAMPLE_STEP_M)))
    for k in range(steps + 1):
        t = k / steps
        e = a[0] + dx * t
        n = a[1] + dy * t
        if not oracle.check_point(e, n)["is_water"]:
            return False, (e, n)
        if req_clear > 0.0 and oracle.nearest_land_m(e, n, req_clear, step_m=250.0, rays=8) < req_clear:
            return False, (e, n)
    return True, (0.0, 0.0)


def _astar_water(
    oracle: cml.WaterOracle,
    a: tuple[float, float],
    b: tuple[float, float],
    req_clear: float,
    cell: float,
    margin: float,
) -> list[tuple[float, float]] | None:
    pad = 120000.0
    min_e, max_e = min(a[0], b[0]) - pad, max(a[0], b[0]) + pad
    min_n, max_n = min(a[1], b[1]) - pad, max(a[1], b[1]) + pad
    sn = (round(a[0] / cell), round(a[1] / cell))
    gn = (round(b[0] / cell), round(b[1] / cell))
    passable_cache: dict[tuple[int, int], bool] = {}

    def is_passable(node: tuple[int, int]) -> bool:
        if node == sn or node == gn:
            return True
        if node in passable_cache:
            return passable_cache[node]
        e, n = node[0] * cell, node[1] * cell
        if not (min_e <= e <= max_e and min_n <= n <= max_n):
            passable_cache[node] = False
            return False
        ok_pt = bool(oracle.check_point(e, n)["is_water"])
        if ok_pt and req_clear > 0.0:
            ok_pt = oracle.nearest_land_m(e, n, req_clear + margin, step_m=250.0, rays=8) >= req_clear + margin
        passable_cache[node] = ok_pt
        return ok_pt

    pq: list[tuple[float, float, tuple[int, int]]] = [(0.0, 0.0, sn)]
    best_g: dict[tuple[int, int], float] = {sn: 0.0}
    parent: dict[tuple[int, int], tuple[int, int]] = {}
    neighbors = [(-1, 0, 1.0), (1, 0, 1.0), (0, -1, 1.0), (0, 1, 1.0), (-1, -1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (1, 1, 1.4142)]
    expansions = 0
    found = False
    while pq and expansions < 20000:
        _, g, cur = heapq.heappop(pq)
        if g > best_g.get(cur, 1e18) + 1e-6:
            continue
        if cur == gn:
            found = True
            break
        expansions += 1
        for dx, dy, w in neighbors:
            if dx != 0 and dy != 0:
                if not (is_passable((cur[0] + dx, cur[1])) and is_passable((cur[0], cur[1] + dy))):
                    continue
            nxt = (cur[0] + dx, cur[1] + dy)
            ng = g + w
            if ng < best_g.get(nxt, 1e18) and is_passable(nxt):
                if cur == sn and not _segment_ok(oracle, a, (nxt[0] * cell, nxt[1] * cell), req_clear)[0]:
                    continue
                if nxt == gn and not _segment_ok(oracle, (cur[0] * cell, cur[1] * cell), b, req_clear)[0]:
                    continue
                best_g[nxt] = ng
                parent[nxt] = cur
                heapq.heappush(pq, (ng + math.hypot(gn[0] - nxt[0], gn[1] - nxt[1]) * 1.15, ng, nxt))

    if not found:
        return None
    grid_path = [gn]
    while grid_path[-1] != sn:
        grid_path.append(parent[grid_path[-1]])
    grid_path.reverse()
    pts = [a] + [(round(p[0] * cell, 1), round(p[1] * cell, 1)) for p in grid_path[1:-1]] + [b]
    simplified = [pts[0]]
    idx = 0
    while idx < len(pts) - 1:
        far = len(pts) - 1
        while far > idx + 1 and not _segment_ok(oracle, pts[idx], pts[far], req_clear)[0]:
            far -= 1
        if not _segment_ok(oracle, pts[idx], pts[far], req_clear)[0]:
            return None
        simplified.append(pts[far])
        idx = far
    return simplified


def _route_segment_water(
    oracle: cml.WaterOracle,
    a: tuple[float, float],
    b: tuple[float, float],
    req_clear: float,
) -> list[tuple[float, float]]:
    if _segment_ok(oracle, a, b, req_clear)[0]:
        return [a, b]
    first_cell = 4000.0 if math.hypot(b[0] - a[0], b[1] - a[1]) > 40000.0 else 1500.0
    for cell, margin, eff_clr in (
        (first_cell, 250.0, req_clear),
        (2000.0, 0.0, req_clear),
        (1000.0, 0.0, min(req_clear, 250.0)),
    ):
        res = _astar_water(oracle, a, b, eff_clr, cell, margin)
        if res is not None:
            return res
    raise RuntimeError(f"Water A* failed between {a} and {b} (req_clear={req_clear})")


def _build_water_waypoints(
    oracle: cml.WaterOracle,
    pts_en: list[tuple[float, float]],
    max_speed_ms: float,
    channel_w: int,
    req_clear: float,
    is_loop: bool = False,
) -> list[dict]:
    snapped = [_nudge_point_to_water(oracle, p[0], p[1], req_clear) for p in pts_en]
    routed: list[tuple[float, float]] = [snapped[0]]
    pairs = list(range(len(snapped) - 1))
    for i in pairs:
        seg = _route_segment_water(oracle, routed[-1], snapped[i + 1], req_clear)
        routed.extend(seg[1:])
    if is_loop and len(routed) >= 3:
        close_seg = _route_segment_water(oracle, routed[-1], routed[0], req_clear)
        routed.extend(close_seg[1:-1])
    out = []
    for e, n in routed:
        lat, lon = cml.local_to_latlon(e, n)
        out.append(
            {
                "eastM": round(e, 1),
                "northM": round(n, 1),
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "maxSpeedMs": round(max_speed_ms, 2),
                "channelWidthM": int(channel_w),
            }
        )
    return out


def _make_loop_pts(
    oracle: cml.WaterOracle,
    center_lat: float,
    center_lon: float,
    rx_m: float,
    ry_m: float,
    req_clear: float,
) -> list[tuple[float, float]]:
    ce, cn = cml.latlon_to_local(center_lat, center_lon)
    ce, cn = _nudge_point_to_water(oracle, ce, cn, req_clear)
    pts = [
        (ce - rx_m, cn - ry_m * 0.6),
        (ce + rx_m, cn - ry_m * 0.6),
        (ce + rx_m, cn + ry_m * 0.6),
        (ce - rx_m, cn + ry_m * 0.6),
    ]
    return [_nudge_point_to_water(oracle, p[0], p[1], req_clear) for p in pts]


def _vessel_roster_for_berths(port_kind: str, faction: str) -> list[str]:
    if port_kind == "NavalBase":
        if faction == "Axis":
            return ["cruiser-admiral-scheer", "type-viic-uboat", "e-boat", "vorpostenboot", "harbour-tug"]
        if faction == "Soviet":
            return ["destroyer", "corvette", "torpedo-boat", "freighter", "harbour-tug"]
        return ["destroyer", "corvette", "freighter", "torpedo-boat", "harbour-tug"]
    if port_kind == "CommercialPort":
        if faction == "Axis":
            return ["freighter", "oil-tanker", "coastal-steamer", "merchant-coaster-hh", "harbour-tug"]
        return ["freighter", "oil-tanker", "coastal-steamer", "merchant-coaster-ii", "harbour-tug"]
    if port_kind == "FishingHarbour":
        return ["fishing-trawler", "trawler-rita", "merchant-boat-uuu", "coastal-steamer"]
    return ["destroyer", "freighter", "coastal-steamer", "trawler-rita"]


def build_all(terrain_root: Path) -> None:
    oracle = cml.WaterOracle(terrain_root)
    vessels_data = json.loads((REPO_ROOT / "game" / "assets" / "vehicles" / "vessels.json").read_text("utf-8"))
    vessel_len = {v["id"]: float(v["lengthM"]) for v in vessels_data["vessels"]}

    # 1. Build verified continental ports catalog
    ports_out: list[dict] = []
    port_by_id: dict[int, dict] = {}
    for pid, slug, name, region, kind, lat, lon, bearing, draft, faction, override in PORT_DEFS:
        e0, n0 = cml.latlon_to_local(lat, lon)
        ae, an = _find_water_point(oracle, e0, n0, bearing, min_clear_m=1500.0)
        alat, alon = cml.local_to_latlon(ae, an)
        entry = {
            "portId": pid,
            "id": slug,
            "name": name,
            "region": region,
            "kind": kind,
            "lat": round(lat, 5),
            "lon": round(lon, 5),
            "eastMeters": round(e0, 1),
            "northMeters": round(n0, 1),
            "approachLat": round(alat, 5),
            "approachLon": round(alon, 5),
            "approachEastMeters": round(ae, 1),
            "approachNorthMeters": round(an, 1),
            "maxDraftM": draft,
            "faction": faction,
            "factionOverride": override,
            "activeFrom": "1940-01-01",
            "activeTo": "1945-09-02",
        }
        ports_out.append(entry)
        port_by_id[pid] = entry

    # 2. Build berths: keep existing 48 validated Channel/Biscay berths (<7000), add verified berths for all new ports
    existing_berths = [
        b for b in json.loads(
            (REPO_ROOT / "game" / "assets" / "traffic" / "maritime_berths.json").read_text("utf-8")
        )["berths"]
        if int(b["berthId"]) < 7000
    ]
    berths_out: list[dict] = list(existing_berths)
    placed: list[tuple[float, float, float]] = [
        (float(b["eastMeters"]), float(b["northMeters"]), vessel_len.get(b["vesselId"], 120.0))
        for b in berths_out
    ]
    existing_harbours = {b["harbour"].lower() for b in berths_out}
    next_bid = 7001

    for pid, slug, name, region, kind, lat, lon, bearing, draft, faction, override in PORT_DEFS:
        short_name = name.split("/")[0].strip().lower()
        if any(short_name.startswith(eh) or eh.startswith(short_name) for eh in existing_harbours):
            continue
        pinfo = port_by_id[pid]
        ae, an = pinfo["approachEastMeters"], pinfo["approachNorthMeters"]
        roster = _vessel_roster_for_berths(kind, faction)
        hdg_rad = round(math.radians((bearing + 90.0) % 360.0), 3)
        active_to = "1945-05-08" if faction == "Axis" else "1945-09-02"
        slot_num = 0
        # Search in tidy grid rows near the approach point for verified, well-separated water berths
        rad_sea = math.radians(bearing)
        rad_perp = math.radians(bearing + 90.0)
        sx, sy = math.sin(rad_sea), math.cos(rad_sea)
        px, py = math.sin(rad_perp), math.cos(rad_perp)
        offsets = [
            (r * 420.0, c * 420.0)
            for r in (0, 1, -1, 2, -2, 3, 4)
            for c in (0, 1, -1, 2, -2, 3, -3)
        ]
        for vid in roster:
            vlen = vessel_len.get(vid, 100.0)
            found = None
            for d_sea, d_perp in offsets:
                ce = ae + sx * d_sea + px * d_perp
                cn = an + sy * d_sea + py * d_perp
                if not oracle.check_point(ce, cn)["is_water"]:
                    continue
                if oracle.nearest_land_m(ce, cn, 250.0, step_m=50.0, rays=8) < 200.0:
                    continue
                clash = False
                for pe, pn, pl in placed:
                    if math.hypot(ce - pe, cn - pn) < 0.6 * (vlen + pl) + 75.0:
                        clash = True
                        break
                if not clash:
                    found = (round(ce, 1), round(cn, 1))
                    break
            if found is not None:
                slot_num += 1
                berths_out.append(
                    {
                        "berthId": next_bid,
                        "id": f"{slug}-berth-{slot_num}",
                        "harbour": name.split("/")[0].strip(),
                        "eastMeters": found[0],
                        "northMeters": found[1],
                        "headingRad": hdg_rad,
                        "vesselId": vid,
                        "faction": faction,
                        "activeFrom": "1940-01-01",
                        "activeTo": active_to,
                    }
                )
                placed.append((found[0], found[1], vlen))
                next_bid += 1

    # 3. Build lanes: preserve 19 validated Channel/Biscay lanes + enrich with port IDs & lat/lon
    existing_lanes = json.loads(
        (REPO_ROOT / "game" / "assets" / "traffic" / "maritime_lanes.json").read_text("utf-8")
    )["lanes"]
    channel_port_map: dict[int, tuple[int, int, str, float]] = {
        1001: (104, 101, "Convoy", 120.0),
        1002: (101, 109, "Convoy", 90.0),
        1004: (101, 102, "Transit", 0.0),
        1005: (102, 107, "Transit", 0.0),
        1006: (104, 105, "Transit", 0.0),
        1007: (108, 107, "Convoy", 90.0),
        1008: (107, 108, "CoastalSweep", 0.0),
        1009: (101, 104, "Convoy", 120.0),
        1010: (102, 107, "Convoy", 100.0),
        1011: (104, 102, "Convoy", 120.0),
        2001: (201, 0, "SubmarineZone", 0.0),
        2004: (201, 0, "Transit", 0.0),
        2005: (202, 0, "Transit", 0.0),
        2006: (203, 0, "Transit", 0.0),
        2007: (204, 0, "Transit", 0.0),
        2008: (205, 0, "Convoy", 90.0),
        2009: (201, 205, "Transit", 0.0),
        2010: (201, 204, "Convoy", 110.0),
        2011: (204, 201, "Convoy", 110.0),
    }

    lanes_out: list[dict] = []
    seen_preserved: set[int] = set()
    for lane in existing_lanes:
        lid = int(lane["laneId"])
        if lid not in channel_port_map or lid in seen_preserved:
            continue
        seen_preserved.add(lid)
        enriched = dict(lane)
        orig_p, dest_p, pkind, turn_s = channel_port_map.get(lid, (0, 0, "Transit", 0.0))
        if orig_p:
            enriched["originPortId"] = orig_p
        if dest_p:
            enriched["destPortId"] = dest_p
        enriched["patrolKind"] = pkind
        if turn_s > 0.0:
            enriched["turnaroundSec"] = turn_s
        # Add lat/lon onto existing waypoints while preserving exact validated eastM/northM
        new_wps = []
        for w in lane["waypoints"]:
            lat, lon = cml.local_to_latlon(float(w["eastM"]), float(w["northM"]))
            nw = dict(w)
            nw["lat"] = round(lat, 5)
            nw["lon"] = round(lon, 5)
            new_wps.append(nw)
        enriched["waypoints"] = new_wps
        lanes_out.append(enriched)

    def add_port_lane(
        lid: int,
        slug: str,
        kind: str,
        patrol_kind: str,
        faction: str,
        orig_pid: int,
        dest_pid: int,
        mid_lls: list[tuple[float, float]],
        vessel_ids: list[str],
        max_speed: float,
        min_depth: int = 18,
        ch_w: int = 4500,
        turnaround: float = 100.0,
        override: bool = False,
    ) -> None:
        p0 = port_by_id[orig_pid]
        p1 = port_by_id[dest_pid]
        pts = [(p0["approachEastMeters"], p0["approachNorthMeters"])]
        for mlat, mlon in mid_lls:
            pts.append(cml.latlon_to_local(mlat, mlon))
        pts.append((p1["approachEastMeters"], p1["approachNorthMeters"]))
        wps = _build_water_waypoints(oracle, pts, max_speed, ch_w, req_clear=500.0, is_loop=False)
        lanes_out.append(
            {
                "laneId": lid,
                "id": slug,
                "kind": kind,
                "patrolKind": patrol_kind,
                "faction": faction,
                "factionOverride": override,
                "minDepthM": min_depth,
                "activeFrom": "1940-01-01",
                "activeTo": "1945-05-08" if faction == "Axis" else "1945-09-02",
                "vesselCount": len(vessel_ids),
                "vesselIds": vessel_ids,
                "loop": False,
                "originPortId": orig_pid,
                "destPortId": dest_pid,
                "turnaroundSec": turnaround,
                "harbourApproach": True,
                "waypoints": wps,
            }
        )

    def add_loop_lane(
        lid: int,
        slug: str,
        kind: str,
        patrol_kind: str,
        faction: str,
        center_lat: float,
        center_lon: float,
        rx_m: float,
        ry_m: float,
        vessel_ids: list[str],
        max_speed: float,
        min_depth: int = 25,
        ch_w: int = 5000,
        override: bool = False,
    ) -> None:
        pts = _make_loop_pts(oracle, center_lat, center_lon, rx_m, ry_m, req_clear=1500.0)
        wps = _build_water_waypoints(oracle, pts, max_speed, ch_w, req_clear=1500.0, is_loop=True)
        lanes_out.append(
            {
                "laneId": lid,
                "id": slug,
                "kind": kind,
                "patrolKind": patrol_kind,
                "faction": faction,
                "factionOverride": override,
                "minDepthM": min_depth,
                "activeFrom": "1940-01-01",
                "activeTo": "1945-05-08" if faction == "Axis" else "1945-09-02",
                "vesselCount": len(vessel_ids),
                "vesselIds": vessel_ids,
                "loop": True,
                "waypoints": wps,
            }
        )

    # Fixed legacy IDs 1003, 2002, 2003 (now 100% open-water port-to-port!)
    add_port_lane(
        1003, "north-sea-convoy", "CoastalConvoy", "Convoy", "Allies", 303, 305,
        [(54.15, 0.55), (55.20, -0.75)],
        ["destroyer", "freighter", "oil-tanker", "coastal-steamer", "merchant-coaster-hh", "corvette"],
        5.5, min_depth=22, turnaround=120.0, override=True,
    )
    add_port_lane(
        2002, "med-alexandria-convoy", "CoastalConvoy", "Convoy", "Allies", 907, 906,
        [(31.95, 28.10), (32.45, 25.90)],
        ["destroyer", "freighter", "oil-tanker", "coastal-steamer", "merchant-coaster-ii", "corvette"],
        5.8, min_depth=30, turnaround=120.0, override=True,
    )
    add_port_lane(
        2003, "baltic-iron-ore", "CoastalConvoy", "Convoy", "Axis", 608, 604,
        [(57.50, 19.30), (55.70, 18.90)],
        ["vorpostenboot", "freighter", "oil-tanker", "coastal-steamer", "merchant-coaster-hh", "e-boat"],
        5.3, min_depth=20, turnaround=110.0,
    )

    # Continental Port-to-Port Merchant & Convoy Transits (4001+)
    port_routes: list[tuple[int, str, str, str, str, int, int, list[tuple[float, float]], list[str], float, bool]] = [
        # North Sea & UK / Low Countries / Germany
        (4001, "thames-harwich-coaster", "CoastalConvoy", "Convoy", "Allies", 301, 302, [(51.72, 1.55)], ["corvette", "freighter", "coastal-steamer", "merchant-coaster-ii", "torpedo-boat"], 5.4, True),
        (4002, "harwich-rotterdam-transit", "CoastalConvoy", "Transit", "Allies", 302, 403, [(52.00, 2.75)], ["freighter", "coastal-steamer", "merchant-coaster-hh"], 5.5, False),
        (4003, "dover-thames-convoy", "CoastalConvoy", "Convoy", "Allies", 101, 301, [(51.35, 1.68)], ["destroyer", "freighter", "coastal-steamer", "merchant-coaster-hh", "merchant-boat-uuu", "mtb-mgb"], 5.2, True),
        (4004, "forths-scapa-supply", "CoastalConvoy", "Convoy", "Allies", 305, 306, [(57.20, -1.40), (58.25, -2.05)], ["destroyer", "freighter", "oil-tanker", "coastal-steamer", "corvette"], 5.6, True),
        (4005, "hull-tyne-coastal", "CoastalConvoy", "Transit", "Allies", 303, 304, [(54.35, -0.10)], ["freighter", "coastal-steamer", "fishing-trawler"], 5.4, True),
        (4006, "rotterdam-wilhelmshaven-convoy", "CoastalConvoy", "Convoy", "Axis", 403, 405, [(53.20, 4.30), (53.95, 6.20)], ["vorpostenboot", "freighter", "coastal-steamer", "merchant-coaster-hh", "e-boat"], 5.2, False),
        (4007, "ostend-rotterdam-coastal", "CoastalConvoy", "Transit", "Axis", 401, 403, [(51.68, 3.25)], ["coastal-steamer", "merchant-coaster-ii", "e-boat"], 5.3, False),
        (4008, "hamburg-esbjerg-convoy", "CoastalConvoy", "Convoy", "Axis", 406, 407, [(54.65, 7.65)], ["vorpostenboot", "freighter", "coastal-steamer", "merchant-coaster-ii", "e-boat"], 5.2, False),
        # Irish Sea & Western Approaches
        (4011, "liverpool-dublin-ferry", "CoastalConvoy", "Transit", "Allies", 307, 310, [(53.50, -4.60)], ["freighter", "coastal-steamer", "merchant-coaster-ii"], 5.6, True),
        (4012, "liverpool-belfast-convoy", "CoastalConvoy", "Convoy", "Allies", 307, 309, [(54.15, -4.15)], ["destroyer", "freighter", "oil-tanker", "coastal-steamer", "corvette"], 5.5, True),
        (4013, "cardiff-plymouth-coastal", "CoastalConvoy", "Convoy", "Allies", 308, 104, [(51.15, -5.25), (49.90, -5.55)], ["corvette", "freighter", "coastal-steamer", "merchant-coaster-hh", "torpedo-boat"], 5.3, True),
        (4014, "falmouth-plymouth-local", "CoastalConvoy", "Transit", "Allies", 106, 104, [(50.15, -4.55)], ["coastal-steamer", "fishing-trawler", "merchant-boat-uuu"], 5.1, True),
        # Norway & Skagerrak / Kattegat
        (4021, "esbjerg-kristiansand-convoy", "CoastalConvoy", "Convoy", "Axis", 407, 501, [(56.85, 7.20)], ["vorpostenboot", "freighter", "coastal-steamer", "merchant-coaster-hh", "e-boat"], 5.4, False),
        (4022, "kristiansand-stavanger-coastal", "CoastalConvoy", "Transit", "Axis", 501, 502, [(57.85, 6.45), (58.45, 5.25)], ["freighter", "coastal-steamer", "vorpostenboot"], 5.4, False),
        (4023, "stavanger-bergen-convoy", "CoastalConvoy", "Convoy", "Axis", 502, 503, [(59.65, 4.70)], ["vorpostenboot", "freighter", "coastal-steamer", "merchant-coaster-ii", "e-boat"], 5.3, False),
        (4024, "bergen-trondheim-iron-ore", "CoastalConvoy", "Convoy", "Axis", 503, 504, [(61.75, 4.20), (62.95, 6.20)], ["light-cruiser", "freighter", "oil-tanker", "coastal-steamer", "vorpostenboot"], 5.6, False),
        (4025, "oslo-gothenburg-skagerrak", "CoastalConvoy", "Transit", "Axis", 505, 506, [(58.45, 10.75)], ["freighter", "coastal-steamer", "merchant-coaster-ii"], 5.4, False),
        (4026, "gothenburg-copenhagen-kattegat", "CoastalConvoy", "Transit", "Axis", 506, 507, [(56.75, 11.95)], ["freighter", "coastal-steamer", "merchant-coaster-hh"], 5.3, False),
        # Baltic Sea
        (4031, "kiel-copenhagen-belt", "CoastalConvoy", "Convoy", "Axis", 601, 507, [(54.52, 11.35), (54.50, 12.40), (55.15, 12.80)], ["vorpostenboot", "freighter", "coastal-steamer", "merchant-coaster-hh", "e-boat"], 5.2, False),
        (4032, "kiel-rostock-stettin", "CoastalConvoy", "Convoy", "Axis", 601, 603, [(54.60, 11.45), (54.75, 13.55)], ["vorpostenboot", "freighter", "coastal-steamer", "merchant-coaster-ii", "e-boat"], 5.3, False),
        (4033, "stettin-danzig-convoy", "CoastalConvoy", "Convoy", "Axis", 603, 604, [(54.65, 15.65), (55.05, 17.65)], ["cruiser-admiral-scheer", "freighter", "oil-tanker", "coastal-steamer", "merchant-coaster-hh", "e-boat"], 5.4, False),
        (4034, "danzig-pillau-riga", "CoastalConvoy", "Convoy", "Axis", 604, 606, [(55.60, 20.15), (57.65, 21.15), (57.85, 22.85)], ["vorpostenboot", "freighter", "coastal-steamer", "merchant-coaster-ii", "e-boat"], 5.3, False),
        (4035, "stockholm-helsinki-baltic", "CoastalConvoy", "Transit", "Neutral", 608, 609, [(59.35, 21.55), (59.75, 23.40)], ["freighter", "coastal-steamer", "merchant-coaster-ii"], 5.4, True),
        (4036, "tallinn-helsinki-gulf", "CoastalConvoy", "Transit", "Axis", 607, 609, [(59.78, 24.85)], ["vorpostenboot", "coastal-steamer", "e-boat"], 5.5, False),
        (4037, "helsinki-leningrad-gulf", "CoastalConvoy", "Transit", "Soviet", 609, 610, [(60.05, 27.15)], ["destroyer", "freighter", "coastal-steamer", "torpedo-boat"], 5.3, False),
        # Atlantic Iberia & Gibraltar
        (4041, "verdon-bilbao-biscay", "CoastalConvoy", "Transit", "Axis", 205, 206, [(44.55, -2.35)], ["freighter", "coastal-steamer", "merchant-coaster-hh"], 5.4, False),
        (4042, "bilbao-vigo-atlantic", "CoastalConvoy", "Transit", "Neutral", 206, 207, [(43.85, -6.20), (43.35, -9.25)], ["freighter", "oil-tanker", "coastal-steamer"], 5.6, True),
        (4043, "vigo-lisbon-atlantic", "CoastalConvoy", "Transit", "Neutral", 207, 208, [(40.50, -9.55)], ["freighter", "coastal-steamer", "merchant-coaster-ii"], 5.6, True),
        (4044, "lisbon-gibraltar-convoy", "CoastalConvoy", "Convoy", "Allies", 208, 209, [(36.90, -9.35), (36.15, -7.20)], ["destroyer", "freighter", "oil-tanker", "coastal-steamer", "corvette"], 5.7, True),
        # Western Mediterranean
        (4051, "gibraltar-oran-convoy", "CoastalConvoy", "Convoy", "Allies", 209, 901, [(36.10, -3.10)], ["destroyer", "freighter", "oil-tanker", "coastal-steamer", "corvette"], 5.7, False),
        (4052, "oran-algiers-convoy", "CoastalConvoy", "Convoy", "Allies", 901, 902, [(36.55, 1.15)], ["corvette", "freighter", "coastal-steamer", "merchant-coaster-hh", "torpedo-boat"], 5.6, False),
        (4053, "algiers-marseille-transit", "CoastalConvoy", "Convoy", "Allies", 902, 702, [(39.40, 4.60), (41.60, 4.95)], ["destroyer", "freighter", "oil-tanker", "coastal-steamer", "corvette"], 5.8, False),
        (4054, "barcelona-marseille-coaster", "CoastalConvoy", "Transit", "Neutral", 701, 702, [(42.20, 3.85)], ["freighter", "coastal-steamer", "merchant-coaster-ii"], 5.5, True),
        (4055, "marseille-toulon-genoa", "CoastalConvoy", "Convoy", "Axis", 702, 705, [(42.90, 6.20), (43.55, 7.80)], ["vorpostenboot", "freighter", "coastal-steamer", "merchant-coaster-hh", "e-boat"], 5.4, False),
        (4056, "toulon-ajaccio-corsica", "CoastalConvoy", "Transit", "Allies", 703, 704, [(42.45, 7.25)], ["destroyer", "freighter", "coastal-steamer"], 5.6, False),
        (4057, "genoa-spezia-rome", "CoastalConvoy", "Convoy", "Axis", 705, 707, [(43.90, 9.65), (42.90, 10.55)], ["vorpostenboot", "freighter", "coastal-steamer", "merchant-coaster-ii", "e-boat"], 5.4, False),
        # Central Mediterranean & North Africa
        (4061, "algiers-bizerte-convoy", "CoastalConvoy", "Convoy", "Allies", 902, 903, [(37.35, 6.55)], ["destroyer", "freighter", "oil-tanker", "coastal-steamer", "corvette"], 5.7, False),
        (4062, "naples-palermo-convoy", "CoastalConvoy", "Convoy", "Allies", 708, 709, [(39.50, 13.75)], ["destroyer", "freighter", "coastal-steamer", "merchant-coaster-hh", "corvette"], 5.7, False),
        (4063, "palermo-valletta-malta", "CoastalConvoy", "Convoy", "Allies", 709, 712, [(37.60, 12.10), (36.50, 13.40)], ["destroyer", "freighter", "oil-tanker", "coastal-steamer", "torpedo-boat"], 5.8, True),
        (4064, "bizerte-tripoli-coastal", "CoastalConvoy", "Convoy", "Allies", 903, 904, [(36.50, 11.75), (34.40, 12.35)], ["corvette", "freighter", "coastal-steamer", "merchant-coaster-ii", "torpedo-boat"], 5.5, False),
        (4065, "naples-sicily-taranto", "CoastalConvoy", "Convoy", "Allies", 708, 711, [(39.40, 12.60), (37.75, 11.90), (36.55, 15.55), (38.80, 17.65)], ["destroyer", "freighter", "coastal-steamer", "merchant-coaster-hh", "corvette"], 5.6, False),
        (4066, "taranto-valletta-supply", "CoastalConvoy", "Convoy", "Allies", 711, 712, [(38.30, 16.95), (36.75, 15.70)], ["destroyer", "freighter", "oil-tanker", "corvette"], 5.8, True),
        (4067, "tripoli-benghazi-libya", "CoastalConvoy", "Convoy", "Allies", 904, 905, [(33.15, 16.40)], ["corvette", "freighter", "coastal-steamer", "merchant-coaster-hh", "torpedo-boat"], 5.5, False),
        (4068, "benghazi-tobruk-cyrenaica", "CoastalConvoy", "Convoy", "Allies", 905, 906, [(33.25, 21.15), (33.15, 23.15)], ["destroyer", "freighter", "coastal-steamer", "corvette"], 5.6, False),
        # Adriatic & Aegean & Eastern Med
        (4071, "venice-trieste-adriatic", "CoastalConvoy", "Transit", "Axis", 801, 802, [(45.45, 13.10)], ["coastal-steamer", "merchant-coaster-ii", "e-boat"], 5.2, False),
        (4072, "venice-bari-adriatic", "CoastalConvoy", "Convoy", "Axis", 801, 804, [(43.65, 14.35), (42.30, 15.90)], ["vorpostenboot", "freighter", "coastal-steamer", "merchant-coaster-hh", "e-boat"], 5.5, False),
        (4073, "trieste-split-dalmatia", "CoastalConvoy", "Transit", "Axis", 802, 803, [(44.65, 13.75), (43.80, 15.10)], ["freighter", "coastal-steamer", "vorpostenboot"], 5.3, False),
        (4074, "bari-brindisi-piraeus", "CoastalConvoy", "Convoy", "Allies", 805, 806, [(39.20, 19.65), (36.65, 21.85), (36.85, 23.45)], ["destroyer", "freighter", "coastal-steamer", "corvette"], 5.7, False),
        (4075, "piraeus-thessaloniki-aegean", "CoastalConvoy", "Transit", "Axis", 806, 807, [(37.55, 24.30), (39.15, 24.40), (39.75, 23.50)], ["vorpostenboot", "freighter", "coastal-steamer", "e-boat"], 5.4, False),
        (4076, "piraeus-heraklion-crete", "CoastalConvoy", "Convoy", "Axis", 806, 808, [(36.60, 24.50)], ["vorpostenboot", "freighter", "coastal-steamer", "merchant-coaster-ii", "e-boat"], 5.5, False),
        (4077, "heraklion-alexandria-emed", "CoastalConvoy", "Convoy", "Allies", 808, 907, [(35.10, 26.85), (33.15, 28.45)], ["destroyer", "freighter", "oil-tanker", "corvette"], 5.8, False),
        (4078, "alexandria-portsaid-suez", "CoastalConvoy", "Convoy", "Allies", 907, 908, [(31.85, 31.10)], ["destroyer", "freighter", "oil-tanker", "coastal-steamer", "corvette"], 5.7, True),
        # Black Sea
        (4081, "constanta-odessa-blacksea", "CoastalConvoy", "Convoy", "Axis", 951, 952, [(45.25, 30.35)], ["vorpostenboot", "freighter", "coastal-steamer", "merchant-coaster-hh", "e-boat"], 5.4, False),
        (4082, "odessa-sevastopol-blacksea", "CoastalConvoy", "Convoy", "Soviet", 952, 953, [(45.35, 31.85)], ["destroyer", "freighter", "coastal-steamer", "torpedo-boat"], 5.6, False),
        (4083, "constanta-sevastopol-blacksea", "CoastalConvoy", "Convoy", "Soviet", 951, 953, [(44.40, 31.10)], ["destroyer", "freighter", "oil-tanker", "corvette"], 5.7, False),
        (4084, "varna-constanta-coastal", "CoastalConvoy", "Transit", "Axis", 954, 951, [(43.65, 28.85)], ["coastal-steamer", "fishing-trawler", "e-boat"], 5.2, False),
        (4085, "sevastopol-novorossiysk-blacksea", "CoastalConvoy", "Convoy", "Soviet", 953, 956, [(44.20, 34.45), (44.45, 36.20)], ["destroyer", "freighter", "oil-tanker", "coastal-steamer", "corvette"], 5.7, False),
    ]
    for args in port_routes:
        add_port_lane(*args[:10], override=args[10])

    # Military Naval Patrol Loops (PicketLoop + CoastalSweep) & Submarine Zones & Fishing Circuits (5001+)
    loop_defs: list[tuple[int, str, str, str, str, float, float, float, float, list[str], float, int, bool]] = [
        # Offshore Destroyer / Corvette Picket Loops (loop: true)
        (5001, "channel-picket-loop", "NavalPatrol", "PicketLoop", "Allies", 50.25, -1.65, 18000, 12000, ["destroyer", "corvette"], 9.5, 24, True),
        (5002, "north-sea-dogger-picket", "NavalPatrol", "PicketLoop", "Allies", 54.45, 2.20, 28000, 18000, ["destroyer", "corvette", "hms-tiger"], 9.5, 26, True),
        (5003, "scapa-orkney-picket", "NavalPatrol", "PicketLoop", "Allies", 58.55, -1.65, 22000, 16000, ["hms-revenge", "destroyer", "corvette"], 9.2, 30, True),
        (5004, "irish-sea-picket", "NavalPatrol", "PicketLoop", "Allies", 53.75, -4.85, 16000, 14000, ["destroyer", "corvette"], 9.2, 24, True),
        (5005, "german-bight-picket", "NavalPatrol", "PicketLoop", "Axis", 54.45, 6.85, 22000, 16000, ["light-cruiser", "vorpostenboot", "e-boat"], 9.5, 22, False),
        (5006, "skagerrak-naval-picket", "NavalPatrol", "PicketLoop", "Axis", 57.65, 8.85, 24000, 14000, ["cruiser-admiral-scheer", "vorpostenboot", "e-boat"], 9.5, 30, False),
        (5007, "norwegian-sea-picket", "NavalPatrol", "PicketLoop", "Axis", 61.55, 3.65, 26000, 18000, ["light-cruiser", "vorpostenboot"], 9.5, 35, False),
        (5008, "central-baltic-picket", "NavalPatrol", "PicketLoop", "Axis", 55.65, 16.65, 26000, 16000, ["cruiser-admiral-scheer", "light-cruiser", "vorpostenboot"], 9.5, 26, False),
        (5009, "gulf-of-finland-picket", "NavalPatrol", "PicketLoop", "Soviet", 59.88, 26.25, 16000, 9000, ["destroyer", "corvette", "torpedo-boat"], 9.2, 22, False),
        (5010, "ligurian-sea-picket", "NavalPatrol", "PicketLoop", "Axis", 43.70, 8.85, 22000, 14000, ["light-cruiser", "vorpostenboot", "e-boat"], 9.5, 35, False),
        (5011, "tyrrhenian-picket", "NavalPatrol", "PicketLoop", "Allies", 40.20, 12.60, 26000, 18000, ["hms-revenge", "destroyer", "corvette"], 9.5, 40, False),
        (5012, "malta-sicily-picket", "NavalPatrol", "PicketLoop", "Allies", 36.35, 13.90, 22000, 14000, ["hms-tiger", "destroyer", "corvette"], 9.5, 35, True),
        (5013, "adriatic-naval-picket", "NavalPatrol", "PicketLoop", "Allies", 42.35, 16.55, 20000, 14000, ["destroyer", "corvette"], 9.2, 30, False),
        (5014, "aegean-sea-picket", "NavalPatrol", "PicketLoop", "Axis", 37.45, 25.60, 18000, 12000, ["light-cruiser", "vorpostenboot", "e-boat"], 9.5, 35, False),
        (5015, "eastern-med-picket", "NavalPatrol", "PicketLoop", "Allies", 32.50, 28.45, 28000, 18000, ["allied-battleship", "destroyer", "corvette"], 9.5, 40, True),
        (5016, "western-med-algiers-picket", "NavalPatrol", "PicketLoop", "Allies", 37.90, 3.65, 26000, 16000, ["destroyer", "corvette"], 9.5, 40, False),
        (5017, "black-sea-crimea-picket", "NavalPatrol", "PicketLoop", "Soviet", 44.35, 32.15, 24000, 16000, ["destroyer", "corvette", "torpedo-boat"], 9.5, 35, False),
        # Fast Coastal MTB / E-Boat Patrol Sweeps
        (5021, "dover-mtb-sweep", "NavalPatrol", "CoastalSweep", "Allies", 51.02, 1.55, 10000, 6000, ["mtb-mgb", "torpedo-boat"], 14.5, 14, True),
        (5022, "dutch-coast-eboat-sweep", "NavalPatrol", "CoastalSweep", "Axis", 52.45, 3.85, 14000, 8000, ["e-boat", "e-boat"], 15.0, 14, False),
        (5023, "sicily-strait-mtb-sweep", "NavalPatrol", "CoastalSweep", "Allies", 37.35, 11.45, 14000, 9000, ["mtb-mgb", "torpedo-boat"], 14.5, 18, False),
        (5024, "adriatic-eboat-sweep", "NavalPatrol", "CoastalSweep", "Axis", 44.55, 13.20, 14000, 8000, ["e-boat", "vorpostenboot"], 13.0, 16, False),
        (5025, "black-sea-west-sweep", "NavalPatrol", "CoastalSweep", "Axis", 43.95, 29.45, 14000, 9000, ["e-boat", "vorpostenboot"], 13.0, 18, False),
        # Deep-Water Submarine / U-Boat Patrol Zones (minDepthM >= 35, aircraft-alert crash-dive)
        (5031, "western-approaches-uboat-zone", "UBoatPatrol", "SubmarineZone", "Axis", 49.45, -5.85, 24000, 16000, ["type-viic-uboat", "type-ixc-uboat"], 7.5, 45, False),
        (5032, "north-sea-uboat-zone", "UBoatPatrol", "SubmarineZone", "Axis", 56.45, 2.85, 26000, 18000, ["type-viic-uboat", "type-ixc-uboat"], 7.5, 45, False),
        (5033, "norway-uboat-zone", "UBoatPatrol", "SubmarineZone", "Axis", 60.85, 3.25, 24000, 16000, ["type-viic-uboat", "rn-s-class-sub"], 7.5, 50, False),
        (5034, "baltic-sub-zone", "UBoatPatrol", "SubmarineZone", "Axis", 56.65, 19.25, 24000, 16000, ["type-viic-uboat", "type-viic-uboat"], 7.5, 40, False),
        (5035, "western-med-uboat-zone", "UBoatPatrol", "SubmarineZone", "Axis", 38.85, 6.25, 28000, 18000, ["type-viic-uboat", "rn-s-class-sub"], 7.5, 50, False),
        (5036, "central-med-sub-zone", "UBoatPatrol", "SubmarineZone", "Allies", 35.15, 15.85, 26000, 16000, ["rn-s-class-sub", "type-viic-uboat"], 7.2, 50, False),
        (5037, "eastern-med-uboat-zone", "UBoatPatrol", "SubmarineZone", "Axis", 33.45, 26.85, 28000, 18000, ["type-viic-uboat", "type-ixc-uboat"], 7.5, 50, False),
        (5038, "black-sea-sub-zone", "UBoatPatrol", "SubmarineZone", "Soviet", 43.85, 31.25, 24000, 16000, ["rn-s-class-sub", "type-viic-uboat"], 7.2, 50, False),
        # Coastal Fishing Trawler Circuits
        (5041, "cornwall-fishing-circuit", "CoastalConvoy", "FishingCircuit", "Allies", 49.85, -4.65, 14000, 9000, ["fishing-trawler", "trawler-rita"], 4.6, 16, True),
        (5042, "dogger-fishing-circuit", "CoastalConvoy", "FishingCircuit", "Allies", 53.95, 1.45, 16000, 10000, ["fishing-trawler", "trawler-rita"], 4.6, 16, True),
        (5043, "baltic-fishing-circuit", "CoastalConvoy", "FishingCircuit", "Neutral", 55.15, 14.35, 14000, 9000, ["fishing-trawler", "trawler-rita"], 4.5, 16, True),
        (5044, "adriatic-fishing-circuit", "CoastalConvoy", "FishingCircuit", "Neutral", 44.15, 13.65, 14000, 9000, ["fishing-trawler", "trawler-rita"], 4.5, 16, True),
        (5045, "med-fishing-circuit", "CoastalConvoy", "FishingCircuit", "Neutral", 42.65, 4.35, 14000, 9000, ["fishing-trawler", "trawler-rita"], 4.5, 16, True),
    ]
    for lid, slug, kind, pkind, faction, clat, clon, rx, ry, vids, spd, depth, ovr in loop_defs:
        add_loop_lane(lid, slug, kind, pkind, faction, clat, clon, rx, ry, vids, spd, depth, override=ovr)

    # Fixed River / Estuary Barge Corridors (3001-3004, strictly verified inside water)
    river_defs: list[tuple[int, str, str, int, list[tuple[float, float]]]] = [
        (3001, "seine-barge-corridor", "Allies", 108, [(49.455, -0.020), (49.455, -0.080), (49.450, -0.150)]),
        (3002, "rhine-barge-corridor", "Axis", 403, [(51.985, 3.960), (52.015, 3.880), (52.045, 3.800)]),
        (3003, "thames-estuary-barge", "Allies", 301, [(51.495, 0.880), (51.500, 0.990), (51.515, 1.120)]),
        (3004, "danube-barge-corridor", "Axis", 951, [(44.130, 28.780), (44.190, 28.830), (44.260, 28.880)]),
    ]
    for lid, slug, faction, pid, r_lls in river_defs:
        pts = [cml.latlon_to_local(a, b) for a, b in r_lls]
        wps = _build_water_waypoints(oracle, pts, max_speed_ms=3.1, channel_w=350, req_clear=300.0, is_loop=False)
        lanes_out.append(
            {
                "laneId": lid,
                "id": slug,
                "kind": "RiverBarge",
                "patrolKind": "RiverBarge",
                "faction": faction,
                "minDepthM": 3,
                "activeFrom": "1940-01-01",
                "activeTo": "1945-05-08" if faction == "Axis" else "1945-09-02",
                "vesselCount": 2,
                "vesselIds": ["river-barge", "harbour-tug"],
                "loop": False,
                "originPortId": pid,
                "turnaroundSec": 60.0,
                "waypoints": wps,
            }
        )

    # Sort deterministically by ID
    ports_out.sort(key=lambda x: x["portId"])
    lanes_out.sort(key=lambda x: x["laneId"])
    berths_out.sort(key=lambda x: x["berthId"])

    traffic_dir = REPO_ROOT / "game" / "assets" / "traffic"
    (traffic_dir / "maritime_ports.json").write_text(
        json.dumps(
            {
                "version": 1,
                "description": "Continental WW2 European and North African maritime ports and anchorages (WGS84 + shared UTM 30N local metres).",
                "ports": ports_out,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (traffic_dir / "maritime_lanes.json").write_text(
        json.dumps(
            {
                "version": 1,
                "description": "Continental WW2 European and North African port-to-port merchant/convoy lanes, military naval patrol loops, submarine patrol zones, fishing circuits, and estuary barge corridors (WGS84 + shared UTM 30N local metres).",
                "lanes": lanes_out,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (traffic_dir / "maritime_berths.json").write_text(
        json.dumps(
            {
                "version": 1,
                "description": "Water-verified docked and moored warships, freighters, tankers, coastal steamers, trawlers, torpedo boats, submarines, and harbour tugs across European and North African ports (shared UTM 30N local metres).",
                "berths": berths_out,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    print(f"Generated maritime_ports={len(ports_out)}, maritime_lanes={len(lanes_out)}, maritime_berths={len(berths_out)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--terrain-root",
        help="Terrain directory containing europe-geodetic-1944, europe-1944, and water-*/ packs",
    )
    args = parser.parse_args()
    build_all(cml.resolve_terrain_root(args.terrain_root))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
