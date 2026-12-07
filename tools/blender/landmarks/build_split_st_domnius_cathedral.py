"""Cathedral of Saint Domnius (Diocletian's Mausoleum & Bell Tower), Split — mid-1944 state (spec 0010, yugoslavia-nw-1944).

305 AD octagonal Roman Imperial Mausoleum of Emperor Diocletian (converted to
a Christian cathedral in the 7th century), surrounded by a 24-column Corinthian
peristyle on a raised limestone podium and crowned by a low terracotta-tiled
octagonal roof, joined on the east by the 17th-century choir and on the west by
the iconic 57 m Romanesque-Gothic Bell Tower of St Domnius (13th-16th c.,
reconstructed 1890-1908 with open double-arched loggia galleries and an octagonal
belfry + stone pyramidal spire).

Mid-1944 state: standing intact at the heart of Diocletian's Palace (plain
weathered Dalmatian limestone exterior, no occupation flags or banners).

OSM anchor: way/272588434 in croatia-261204.osm.pbf (762.3 m2, oriented envelope
45.632 x 26.404 m, long edge bearing 99.7625 deg; +X ESE toward the 17th-c. east
choir, -X WNW toward the 57 m Bell Tower facing the Peristyle).
Height source: europe-30m-tiles-1944 (centre 13.55 m MSL, ring 12.88..14.29 m,
1.41 m span). Deep -6.0 m limestone footings; Grade at the west bell-tower portal.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (45.632, 26.404)
BASE = -6.0


def _box(m, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _arch_opening(m, cx: float, cy: float, z0: float, w: float, h: float,
                  nx: float, ny: float, mat_void, lod: int):
    tx, ty = -ny, nx
    hw = w * 0.5
    r = hw
    spring = z0 + max(0.2, h - r)
    n = (6, 4, 2)[lod]
    off = 0.08
    pts = [
        (cx - tx * hw + nx * off, cy - ty * hw + ny * off, z0),
        (cx + tx * hw + nx * off, cy + ty * hw + ny * off, z0),
        (cx + tx * hw + nx * off, cy + ty * hw + ny * off, spring),
    ]
    for i in range(1, n):
        a = i * math.pi / n
        pts.append((cx + tx * r * math.cos(a) + nx * off,
                    cy + ty * r * math.cos(a) + ny * off,
                    spring + r * math.sin(a)))
    pts.append((cx - tx * hw + nx * off, cy - ty * hw + ny * off, spring))
    m.add(pts, [tuple(range(len(pts)))], mat_void)


def _build_bell_tower(m, mats, lod: int):
    """57.0 m Romanesque-Gothic Bell Tower of St Domnius (x = -22.8..-11.9, y = -5.85..+5.80)."""
    cx, cy = -17.35, -0.05
    stone = mats["stone"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    void = mats["void"]
    gold = mats["gold"]

    # 1. Ground vaulted Romanesque portico stage (z = BASE..11.5 m, 10.9 x 11.5 m)
    _box(m, -22.80, -11.90, -5.85, 5.75, BASE, 1.2, plinth)
    _box(m, -22.80, -11.90, -5.85, 5.75, 1.2, 11.5, stone)
    _box(m, -23.15, -11.55, -6.20, 6.10, 11.2, 12.1, trim)
    if lod < 2:
        for nx, ny in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            px = cx + nx * (5.45 if nx else 0.0)
            py = cy + ny * (5.80 if ny else 0.0)
            _arch_opening(m, px, py, 1.5, 4.2, 7.6, nx, ny, void, lod)

    # 2. Four stacked open-arcade Romanesque stone tiers (z = 12.1..41.5 m, tapering slightly)
    tiers = [
        (12.1, 19.6, 5.05),
        (19.6, 27.1, 4.75),
        (27.1, 34.4, 4.45),
        (34.4, 41.5, 4.15),
    ]
    for z0, z1, hw in tiers:
        if lod == 2:
            # Solid stepped shaft at far LOD
            _box(m, cx - hw, cx + hw, cy - hw, cy + hw, z0, z1, stone)
            _box(m, cx - hw - 0.35, cx + hw + 0.35, cy - hw - 0.35, cy + hw + 0.35, z1 - 0.65, z1 + 0.15, trim)
        else:
            # Recessed dark inner core + 4 corner piers + central colonnettes = airy open Romanesque gallery!
            _box(m, cx - hw * 0.72, cx + hw * 0.72, cy - hw * 0.72, cy + hw * 0.72, z0, z1, void)
            pw = 1.25
            for sx in (-1, 1):
                for sy in (-1, 1):
                    _box(m, cx + sx * (hw - pw * 0.5) - pw * 0.5, cx + sx * (hw - pw * 0.5) + pw * 0.5,
                         cy + sy * (hw - pw * 0.5) - pw * 0.5, cy + sy * (hw - pw * 0.5) + pw * 0.5,
                         z0, z1, stone)
            # Twin-arch central mullion columns & upper spandrel band on all 4 faces
            for nx, ny in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                px = cx + nx * (hw - 0.42)
                py = cy + ny * (hw - 0.42)
                m.beam((px, py, z0 + 0.3), (px, py, z1 - 1.4), 0.52, trim, sides=6 if lod == 0 else 4)
            # Upper spandrel beam + projecting cornice balustrade around tier top
            _box(m, cx - hw, cx + hw, cy - hw, cy + hw, z1 - 1.55, z1 - 0.55, stone)
            _box(m, cx - hw - 0.42, cx + hw + 0.42, cy - hw - 0.42, cy + hw + 0.42, z1 - 0.55, z1 + 0.25, trim)
            if lod == 0:
                # 4 small corner stone pinnacles at each setback
                for sx in (-1, 1):
                    for sy in (-1, 1):
                        section(m, cx + sx * (hw + 0.12), cy + sy * (hw + 0.12),
                                [(z1 + 0.2, 0.34), (z1 + 1.4, 0.24), (z1 + 2.2, 0.05)], trim, 4, math.pi / 4)

    # 3. Octagonal upper belfry lantern stage (z = 41.5..48.8 m)
    section(m, cx, cy, [(41.5, 3.65), (48.2, 3.50), (48.8, 3.85)], stone, 8, math.pi / 8)
    if lod < 2:
        for k in range(8):
            a = k * math.tau / 8
            ca, sa = math.cos(a), math.sin(a)
            _arch_opening(m, cx + 3.35 * ca, cy + 3.35 * sa, 42.6, 1.45, 4.4, ca, sa, void, lod)

    # 4. Steep octagonal Dalmatian limestone pyramidal spire & summit cross (z = 48.8..57.0 m)
    section(m, cx, cy, [(48.8, 3.55), (55.4, 0.32), (56.0, 0.12)], trim, 8, math.pi / 8)
    m.beam((cx, cy, 55.5), (cx, cy, 57.0), 0.16, gold, sides=4)
    m.beam((cx - 0.55, cy, 56.4), (cx + 0.55, cy, 56.4), 0.14, gold, sides=4)


def _build_mausoleum_and_choir(m, mats, lod: int):
    """305 AD Octagonal Mausoleum of Diocletian + Corinthian Peristyle + 17th-c. East Choir."""
    cx, cy = 0.95, 0.0
    stone = mats["stone"]
    trim = mats["trim"]
    plinth = mats["plinth"]
    roof = mats["roof"]
    col_mat = mats["granite_col"]
    void = mats["void"]

    # 1. Raised octagonal Roman limestone podium matching OSM vertices (radius ~13.2 m, z = BASE..3.2 m)
    oct_podium = [
        (-11.90, -5.85), (-4.13, -13.20), (5.95, -13.20), (13.85, -4.75),
        (13.85, 4.40), (6.35, 12.95), (-4.22, 13.20), (-11.90, 5.80),
    ]
    m.prism([(x, y, BASE) for x, y in oct_podium], [(x, y, 3.2) for x, y in oct_podium], plinth)

    # 2. Inner octagonal Roman mausoleum cella drum (radius 9.8 m, z = 3.2..21.2 m, ref_3.jpg!)
    section(m, cx, cy, [(3.2, 9.85), (20.6, 9.65), (21.2, 10.25)], stone, 8, math.pi / 8)
    # Low Roman octagonal terracotta-tiled pyramidal roof (z = 21.2..26.2 m, ref_3.jpg!)
    section(m, cx, cy, [(21.2, 10.45), (26.2, 0.35)], roof, 8, math.pi / 8)

    # 3. Surrounding 24-column Corinthian peristyle colonnade & octagonal entablature (ref_3.jpg!)
    if lod < 2:
        # Octagonal stone architrave ring carried by columns (z = 11.4..12.8 m, r = 12.4 m)
        n_oct = 8
        for k in range(n_oct):
            p0 = oct_podium[k]
            p1 = oct_podium[(k + 1) % n_oct]
            # Pull slightly inward from podium edge
            a0 = (cx + (p0[0] - cx) * 0.93, cy + (p0[1] - cy) * 0.93)
            a1 = (cx + (p1[0] - cx) * 0.93, cy + (p1[1] - cy) * 0.93)
            m.beam((a0[0], a0[1], 11.8), (a1[0], a1[1], 11.8), 1.05, trim, depth=1.35, sides=4)
            # 3 slender Corinthian columns per octagon edge (granite/limestone shafts, z = 3.2..11.2 m)
            n_cols = 3 if lod == 0 else 2
            for j in range(n_cols):
                t = (j + 0.5) / n_cols
                px = a0[0] + (a1[0] - a0[0]) * t
                py = a0[1] + (a1[1] - a0[1]) * t
                section(m, px, py, [(3.2, 0.42), (3.8, 0.34), (10.7, 0.29), (11.2, 0.42)],
                        col_mat, 8 if lod == 0 else 6)

    # 4. 17th-century Rectangular East Choir Annex (x = 13.5..22.8, y = -4.75..+4.45)
    _box(m, 13.0, 22.80, -4.75, 4.45, BASE, 1.5, plinth)
    _box(m, 13.0, 22.80, -4.75, 4.45, 1.5, 13.8, stone)
    # Pitched terracotta roof over east choir (ridge along X, z = 13.8..17.6 m)
    ym = -0.15
    verts = [
        (13.0, -4.95, 13.8), (13.0, 4.65, 13.8), (13.0, ym, 17.6),
        (23.0, -4.95, 13.8), (23.0, 4.65, 13.8), (23.0, ym, 17.6),
    ]
    s = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(s, [(0, 2, 1), (3, 4, 5), (1, 4, 3, 0)], stone)
    m.add_faces(s, [(0, 3, 5, 2), (2, 5, 4, 1)], roof)
    if lod < 2:
        for wx in (16.5, 20.2):
            _arch_opening(m, wx, -4.75, 6.2, 1.4, 3.6, 0, -1, void, lod)
            _arch_opening(m, wx, 4.45, 6.2, 1.4, 3.6, 0, 1, void, lod)


def build(m, lod: int):
    mats = {
        # Weathered Dalmatian Brač limestone (calibrated against Adriatic noon glare)
        "stone": material("SplitLimestone", (0.36, 0.33, 0.27), 0.86),
        "trim": material("SplitLimestoneTrim", (0.42, 0.39, 0.33), 0.84),
        "plinth": material("SplitRomanPodium", (0.24, 0.22, 0.18), 0.92),
        # Egyptian granite/porphyry columns of Diocletian's peristyle (ref_3.jpg!)
        "granite_col": material("SplitPeristyleGranite", (0.38, 0.33, 0.30), 0.72),
        # Adriatic terracotta roof tiles
        "roof": material("SplitTerracotta", (0.48, 0.24, 0.14), 0.78),
        "void": material("SplitShadowVoid", (0.04, 0.04, 0.05), 0.82),
        "gold": material("SplitGiltCross", (0.66, 0.52, 0.18), 0.32, metallic=0.80),
    }
    _build_bell_tower(m, mats, lod)
    _build_mausoleum_and_choir(m, mats, lod)


if __name__ == "__main__":
    export("split-st-domnius-cathedral", SIZE, build, grade=(-22.5, 0.0))
