"""St Mark's Basilica (Basilica di San Marco), Venice — mid-1944 state (spec 0010, italy-north-1944).

Italo-Byzantine Greek-cross patriarchal cathedral (consecrated 1094, outer
lead-sheathed timber domes 13th c., Gothic facade pinnacles 14th-15th c.).
Features the five iconic grey-lead ribbed hemispherical-bulbous domes topped by
open wooden-lead onion lanterns and golden crosses (~43-45 m central apex,
~40 m flanking arms), and the two-tier five-arch marble-and-gold-mosaic west
facade facing Piazza San Marco.

Mid-1944 state:
- Standing intact (Venice escaped strategic area bombing in WWII).
- Separated from the detached St Mark's Campanile and Doge's Palace per
  structures playbook section 4.9 rule 8.

OSM anchor: way/138800932 in nord-est-261203.osm.pbf (4,120.2 m2, oriented
envelope 91.330 x 67.391 m, heading 62.1995 deg; -X WSW west facade facing
Piazza San Marco, +X ENE east choir apse & sacristy).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_st_marks_basilica.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (91.330, 67.391)
BASE = -14.0  # Deep footings for GLO-30 urban/lagoon relief


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _hip_roof(m, x0, x1, y0, y1, z0, z1, mat, *, hip_x=None, hip_y=None):
    dx, dy = x1 - x0, y1 - y0
    hx = min(dx * 0.45, dy * 0.48) if hip_x is None else hip_x
    hy = min(dy * 0.45, dx * 0.48) if hip_y is None else hip_y
    lo = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
    if dx >= dy:
        ra = (x0 + hx, 0.5 * (y0 + y1), z1)
        rb = (x1 - hx, 0.5 * (y0 + y1), z1)
        m.add([*lo, ra, rb], [(0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4)], mat)
    else:
        ra = (0.5 * (x0 + x1), y0 + hy, z1)
        rb = (0.5 * (x0 + x1), y1 - hy, z1)
        m.add([*lo, ra, rb], [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5)], mat)


def _byzantine_dome(m, cx, cy, z_base, r_drum, h_dome, h_lantern, lod,
                    brick_drum, lead, lead_rib, marble, dark, gold):
    """Iconic Venetian-Byzantine bulbous lead dome with lantern, onion cap & gilded cross."""
    segs = (28, 18, 10)[lod]
    # 1. Cylindrical drum base with arched clerestory windows (z_base .. z_base + 5.2 m)
    z_d0 = z_base + 5.0
    section(m, cx, cy, [(z_base - 1.0, r_drum + 0.4), (z_base + 0.4, r_drum + 0.3)], marble, segs)
    section(m, cx, cy, [(z_base + 0.4, r_drum), (z_d0 - 0.5, r_drum)], brick_drum, segs)
    section(m, cx, cy, [(z_d0 - 0.5, r_drum + 0.45), (z_d0 + 0.3, r_drum + 0.45)], marble, segs)
    if lod < 2:
        n_w = 12 if lod == 0 else 8
        for i in range(n_w):
            a = math.tau * i / n_w
            ca, sa = math.cos(a), math.sin(a)
            tx, ty = -sa, ca
            wx, wy = cx + (r_drum + 0.08) * ca, cy + (r_drum + 0.08) * sa
            pts = [
                (wx - tx * 0.65, wy - ty * 0.65), (wx + tx * 0.65, wy + ty * 0.65),
                (wx + tx * 0.65 + ca * 0.18, wy + ty * 0.65 + sa * 0.18),
                (wx - tx * 0.65 + ca * 0.18, wy - ty * 0.65 + sa * 0.18),
            ]
            m.prism([(x, y, z_base + 1.2) for x, y in pts], [(x, y, z_d0 - 1.1) for x, y in pts], dark)

    # 2. Bulbous lead-clad dome shell (gently swells above drum like St Mark's 13th-c. timber domes!)
    rings = (9, 6, 4)[lod]
    levels = []
    for k in range(rings + 1):
        t = k / rings
        # Subtle bulbous swell near t=0.22 then smooth round crown (never folds!)
        swell = 1.0 + 0.09 * math.sin(t * math.pi) * (1.0 - t)
        rr = max(0.35, r_drum * swell * (math.cos(t * math.pi * 0.48) ** 0.88))
        zz = z_d0 + h_dome * math.sin(t * math.pi * 0.5)
        levels.append((zz, rr))
    section(m, cx, cy, levels, lead, segs)

    # Standing lead seams (LOD0/1)
    if lod < 2:
        n_ribs = 12 if lod == 0 else 6
        for i in range(n_ribs):
            a = math.tau * i / n_ribs
            ca, sa = math.cos(a), math.sin(a)
            pts = [(cx + (rr + 0.10) * ca, cy + (rr + 0.10) * sa, zz) for zz, rr in levels[:-1]]
            for p0, p1 in zip(pts, pts[1:]):
                m.beam(p0, p1, 0.14, lead_rib, sides=4)

    # 3. Open octagonal wooden-lead lantern + onion cap + gilded cross (st_marks_3.jpg)
    z_lan = z_d0 + h_dome - 0.3
    r_lan = r_drum * 0.24
    lan_s = (8, 8, 6)[lod]
    section(m, cx, cy, [(z_lan, r_lan * 1.15), (z_lan + 0.6, r_lan * 1.15)], marble, lan_s)
    section(m, cx, cy, [(z_lan + 0.6, r_lan * 0.88), (z_lan + h_lantern * 0.52, r_lan * 0.88)], dark, lan_s)
    if lod < 2:
        for i in range(lan_s):
            a = math.tau * i / lan_s
            m.beam((cx + r_lan * math.cos(a), cy + r_lan * math.sin(a), z_lan + 0.5),
                   (cx + r_lan * math.cos(a), cy + r_lan * math.sin(a), z_lan + h_lantern * 0.54),
                   0.22, marble, sides=4)
    # Small onion cupola atop lantern
    z_on = z_lan + h_lantern * 0.52
    h_on = h_lantern * 0.48
    section(m, cx, cy, [
        (z_on, r_lan * 0.92), (z_on + h_on * 0.35, r_lan * 1.16),
        (z_on + h_on * 0.72, r_lan * 0.68), (z_on + h_on, 0.12),
    ], lead, lan_s)
    # Gilded Venetian cross finial
    z_top = z_on + h_on
    m.beam((cx, cy, z_top - 0.2), (cx, cy, z_top + 2.8), 0.14, gold, sides=4)
    m.beam((cx, cy - 0.85, z_top + 1.9), (cx, cy + 0.85, z_top + 1.9), 0.12, gold, sides=4)


def _facade_pinnacle(m, x, y, z0, h, marble, lod):
    """Venetian Gothic marble aedicule pinnacle along the west facade skyline (st_marks_4.jpg)."""
    if lod == 2:
        return
    section(m, x, y, [
        (z0, 0.85), (z0 + h * 0.42, 0.78), (z0 + h * 0.48, 0.95),
        (z0 + h * 0.90, 0.18), (z0 + h, 0.05),
    ], marble, 6 if lod == 0 else 4)


def build(mesh, lod):
    # Weathered Venetian Istrian marble + Byzantine warm brick drums + grey lead domes +
    # muted gold mosaic lunettes (calibrated from st_marks_3.jpg & st_marks_4.jpg).
    marble = material("Venetian Istrian marble", (0.60, 0.57, 0.51), 0.84)
    marble_dark = material("Weathered lower marble", (0.42, 0.40, 0.36), 0.90)
    brick_wall = material("Venetian Byzantine brick", (0.28, 0.14, 0.085), 0.93)
    lead = material("St Marks weathered lead domes", (0.34, 0.35, 0.36), 0.64, 0.26)
    lead_rib = material("Lead dome standing seams", (0.44, 0.45, 0.45), 0.60, 0.25)
    roof = material("Weathered lead/slate nave roof", (0.24, 0.25, 0.26), 0.78, 0.18)
    gold = material("Byzantine gold mosaic", (0.60, 0.46, 0.17), 0.48, 0.45)
    dark = material("Portal and arch shadow", (0.045, 0.042, 0.040), 0.96, double_sided=True)
    footing = material("Below-grade lagoon footings", (0.22, 0.21, 0.18), 0.98)

    # 1. Greek-cross main basilica body matching way/138800932 exactly!
    #    West narthex & nave arm: x = [-43.5, +27.5], y = [-25.5, +25.5], height 15.5..21.5 m
    _box(mesh, -43.5, 27.5, -25.2, 25.2, BASE, 0.0, footing)
    _box(mesh, -43.5, -33.0, -25.2, 25.2, 0.0, 14.5, marble)      # West narthex (Piazza facade!)
    _box(mesh, -33.0, 27.5, -25.2, 25.2, 0.0, 18.5, brick_wall)   # Main basilica flank masonry
    #    North & South projecting transepts: x = [-14.0, +16.5], y = [-33.6, +33.6]
    _box(mesh, -14.0, 16.5, -33.6, 33.6, BASE, 0.0, footing)
    _box(mesh, -14.0, 16.5, -33.6, 33.6, 0.0, 19.0, marble_dark)
    #    South baptistery / treasury wing (x = [-25.0, -14.0], y = [-33.5, -24.5])
    _box(mesh, -25.0, -14.0, -33.5, -24.5, BASE, 15.5, marble)
    #    East choir apse & sacristy extension (x = [+27.5, +45.5], y = [-16.5, +14.0])
    _box(mesh, 27.5, 35.5, -16.8, 14.0, BASE, 17.5, brick_wall)
    _box(mesh, 35.5, 45.4, 0.2, 13.8, BASE, 14.5, brick_wall)

    #    Distinct pitched lead roofs over Greek-cross arms (never one flat slab!)
    _hip_roof(mesh, -33.2, 27.8, -11.5, 11.5, 18.5, 23.8, roof, hip_x=4.0)
    _hip_roof(mesh, -9.8, 12.8, -33.6, 33.6, 19.0, 23.8, roof, hip_y=4.0)
    _hip_roof(mesh, -33.2, -13.5, -25.2, -11.0, 18.0, 21.5, roof, hip_x=3.0)
    _hip_roof(mesh, -33.2, -13.5, 11.0, 25.2, 18.0, 21.5, roof, hip_x=3.0)
    _hip_roof(mesh, 12.5, 27.6, -25.2, -11.0, 18.0, 21.5, roof, hip_x=3.0)
    _hip_roof(mesh, 12.5, 27.6, 11.0, 25.2, 18.0, 21.5, roof, hip_x=3.0)
    _hip_roof(mesh, 27.4, 35.6, -16.8, 14.0, 17.5, 20.8, roof, hip_x=2.5)
    _hip_roof(mesh, 35.4, 45.5, 0.2, 13.8, 14.5, 17.5, roof, hip_x=2.5)

    # 2. Iconic West Piazza San Marco Facade (-X, x = -43.5, y = -25..+25, st_marks_3 & 4)
    #    Continuous upper terrace gallery cornice & balustrade (z = 13.8..15.4 m)
    _box(mesh, -44.2, -33.0, -25.6, 25.6, 13.6, 15.2, marble)
    #    5 deeply recessed semicircular lower portals + 5 upper ogee mosaic arches!
    bay_ys = [(-19.5, 8.2, 22.8), (-10.2, 8.2, 23.6), (-1.2, 10.6, 26.8), (8.2, 8.2, 23.6), (17.5, 8.2, 22.8)]
    for by, bw, arch_top in bay_ys:
        is_ctr = abs(by + 1.2) < 1.0
        # Lower recessed dark portal arch + golden mosaic lunette
        _box(mesh, -43.8, -42.4, by - bw * 0.40, by + bw * 0.40, 0.0, 11.4 if is_ctr else 9.8, dark)
        _box(mesh, -43.7, -43.1, by - bw * 0.36, by + bw * 0.36, 8.2 if is_ctr else 7.2, 12.2 if is_ctr else 10.4, gold)
        # Upper arched ogee gable rising above gallery (z = 15.2..arch_top)
        hw = bw * 0.46
        n_a = (8, 5, 3)[lod]
        arch_pts = [(-43.4, by - hw, 15.2), (-43.4, by + hw, 15.2)] + [
            (-43.4, by + hw * math.cos(math.pi * i / n_a),
             15.2 + (arch_top - 15.2) * math.sin(math.pi * i / n_a))
            for i in range(n_a + 1)
        ]
        back_pts = [(-41.2, p[1], p[2]) for p in arch_pts]
        # Build front arch wall prism
        mesh.prism(arch_pts, back_pts, marble)
        # Golden mosaic tympanum (or dark central semicircular window on centre bay!)
        if lod < 2:
            m_mat = dark if is_ctr else gold
            _box(mesh, -43.55, -43.25, by - hw * 0.72, by + hw * 0.72, 16.0, arch_top - 2.2, m_mat)

    #    6 slender Venetian Gothic marble pinnacle tabernacles between the 5 arches (st_marks_4.jpg)
    for py in (-24.5, -14.8, -5.8, 3.6, 12.8, 22.4):
        _facade_pinnacle(mesh, -43.2, py, 15.2, 12.2, marble, lod)

    # 3. FIVE ICONIC BYZANTINE LEAD DOMES (exact OSM positions from way/397821850..856!)
    #    Central Crossing Dome (largest, 45.0 m total apex)
    _byzantine_dome(mesh, 1.6, -1.4, 22.8, 7.6, 12.0, 7.2, lod,
                    brick_wall, lead, lead_rib, marble, dark, gold)
    #    West Nave Dome (40.5 m)
    _byzantine_dome(mesh, -17.5, -1.5, 22.0, 6.8, 10.4, 5.8, lod,
                    brick_wall, lead, lead_rib, marble, dark, gold)
    #    East Choir Dome (40.5 m)
    _byzantine_dome(mesh, 19.9, -2.1, 22.0, 6.8, 10.4, 5.8, lod,
                    brick_wall, lead, lead_rib, marble, dark, gold)
    #    South Transept Dome (40.5 m)
    _byzantine_dome(mesh, 1.9, -22.1, 22.0, 6.4, 10.0, 5.6, lod,
                    brick_wall, lead, lead_rib, marble, dark, gold)
    #    North Transept Dome (40.5 m)
    _byzantine_dome(mesh, 1.6, 18.8, 22.0, 6.4, 10.0, 5.6, lod,
                    brick_wall, lead, lead_rib, marble, dark, gold)


if __name__ == "__main__":
    export("st-marks-basilica", SIZE, build, grade=(-42.0, 0.0))
