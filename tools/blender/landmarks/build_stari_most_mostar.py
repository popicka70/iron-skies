"""Stari Most (Old Bridge) and Bridgehead Towers, Mostar — mid-1944 state (spec 0010, yugoslavia-nw-1944).

1566 Ottoman single-span humpback limestone arch bridge over the Neretva River
by Mimar Hayruddin (pupil of Mimar Sinan), built of pale local tenelija
limestone: ~28.7-30 m single arch span, 4.0 m deck width, ~12 m arch rise
(~20-24 m above summer Neretva water), flanked by the fortified Ottoman bridge-
keeper (mostari) towers: Kula Halebija on the west bank (way/631223415) and the
massive D-shaped Kula Tara gunpowder tower on the east bank (way/373403619) plus
the small round Kula Herceguša (way/1181449075).

Mid-1944 state:
- Completely intact (survived WWII prior to its November 1993 destruction); plain
  weathered Ottoman stone architecture with no flags, banners or modern signs.

OSM anchor: way/444333266 (man_made=bridge, Stari most) in
bosnia-herzegovina-261204.osm.pbf (193.6 m2, oriented envelope 51.220 x 8.019 m,
long edge bearing 66.4226 deg; +X ENE toward Kula Tara / east bank, -X WSW
toward Kula Halebija / west bank).
Height source: dinarides-1944 (50 m mountain patch, wins over 30 m tiles at
Mostar; H0 = 47.85 m MSL at centre, rising to 53-59 m MSL on the east slope at
x = +25..+45 m while the 50 m DEM smooths the narrow Neretva gorge). Bridge
abutments and piers extend to BASE = -16.0 m to seat cleanly into the carved
Neretva channel; arch springing sits at z = +3.5 m with crown at z = +16.5 m
so the iconic humpback arch reads clearly above the river and meets the rising
east bank slope cleanly.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (51.220, 8.019)
BASE = -16.0


def _rot(cx: float, cy: float, ang: float, lx: float, ly: float) -> tuple[float, float]:
    c, s = math.cos(ang), math.sin(ang)
    return (cx + lx * c - ly * s, cy + lx * s + ly * c)


def _deck_xy(s: float) -> tuple[float, float]:
    """Exact bridge deck centreline tracing way/444333266 (-24.5..+24.8 m)."""
    if s <= 9.4:
        # Main arch & west approach: (-24.5, 1.0) -> (-20.0, 1.8) -> (9.4, -2.2)
        if s <= -20.0:
            t = (s - (-24.5)) / 4.5
            return (s, 0.2 + 1.6 * t)
        t = (s - (-20.0)) / 29.4
        return (s, 1.8 - 4.0 * t)
    # East bank approach ramp turning ENE: (9.4, -2.2) -> (24.8, 0.6)
    t = (s - 9.4) / 15.4
    return (s, -2.2 + 2.8 * t)


def _build_arch_bridge(m, mats, lod: int):
    """Mimar Hayruddin's iconic slender pointed-humpback limestone arch over the Neretva."""
    stone = mats["tenelija"]
    trim = mats["stone_trim"]
    dark = mats["cliff_stone"]
    paving = mats["paving"]
    hw = 2.08  # 4.16 m total bridge width

    # Arch spans s = -18.5 .. +9.3 (27.8 m clear span on straight river segment, no kink at east ramp!)
    s_a, s_b = -18.5, 9.3
    s_mid = 0.5 * (s_a + s_b)
    half_span = 0.5 * (s_b - s_a)  # 13.9 m
    z_spring = 3.2
    z_intrados_crown = 14.8
    z_deck_end = 11.4
    z_deck_crown = 16.4  # steep Ottoman humpback pitched deck peaking at crown!

    def deck_z(s: float) -> float:
        u = min(1.0, abs(s - s_mid) / half_span)
        # Characteristic crisp double-pitched Ottoman camelback profile (ref_1.jpg!)
        return z_deck_crown - (z_deck_crown - z_deck_end) * (u ** 1.15)

    def intrados_z(s: float) -> float:
        u = min(1.0, abs(s - s_mid) / half_span)
        # Slightly pointed semicircular stone arch vault (ref_1.jpg!)
        arc = math.sqrt(max(0.0, 1.0 - u * u))
        pointed = 1.0 - u ** 1.65
        return z_spring + (z_intrados_crown - z_spring) * (0.72 * arc + 0.28 * pointed)

    segs = (24, 14, 8)[lod]
    ss = [s_a + (s_b - s_a) * i / segs for i in range(segs + 1)]
    for i in range(segs):
        s0, s1 = ss[i], ss[i + 1]
        x0, y0 = _deck_xy(s0)
        x1, y1 = _deck_xy(s1)
        dx, dy = x1 - x0, y1 - y0
        dl = math.hypot(dx, dy)
        nx, ny = -dy / dl, dx / dl

        zi0, zi1 = intrados_z(s0), intrados_z(s1)
        zd0, zd1 = deck_z(s0), deck_z(s1)
        # Main spandrel + arch vault slice
        lo = [
            (x0 - nx * hw, y0 - ny * hw, zi0),
            (x1 - nx * hw, y1 - ny * hw, zi1),
            (x1 + nx * hw, y1 + ny * hw, zi1),
            (x0 + nx * hw, y0 + ny * hw, zi0),
        ]
        hi = [
            (x0 - nx * hw, y0 - ny * hw, zd0),
            (x1 - nx * hw, y1 - ny * hw, zd1),
            (x1 + nx * hw, y1 + ny * hw, zd1),
            (x0 + nx * hw, y0 + ny * hw, zd0),
        ]
        m.prism(lo, hi, stone)

        # Prominent projecting stone arch voussoir ring (archivolt) & deck cornice
        if lod < 2:
            for side in (-1, 1):
                ox0, oy0 = x0 + side * nx * (hw + 0.14), y0 + side * ny * (hw + 0.14)
                ox1, oy1 = x1 + side * nx * (hw + 0.14), y1 + side * ny * (hw + 0.14)
                m.beam((ox0, oy0, zi0 + 0.32), (ox1, oy1, zi1 + 0.32), 0.34, trim, depth=0.62, sides=4)
                # Cornice moulding along deck edge
                m.beam((ox0, oy0, zd0 - 0.18), (ox1, oy1, zd1 - 0.18), 0.32, trim, depth=0.28, sides=4)
        # Stone slab parapets (low ~1.0 m thin tenelija limestone parapet walls on both flanks)
        for side in (-1, 1):
            px0, py0 = x0 + side * nx * (hw - 0.14), y0 + side * ny * (hw - 0.14)
            px1, py1 = x1 + side * nx * (hw - 0.14), y1 + side * ny * (hw - 0.14)
            m.beam((px0, py0, zd0 + 0.50), (px1, py1, zd1 + 0.50), 0.26, trim, depth=1.02, sides=4)
        # Cobblestone deck paving ribbon slightly above spandrel top
        m.add([
            (x0 - nx * (hw - 0.25), y0 - ny * (hw - 0.25), zd0 + 0.04),
            (x1 - nx * (hw - 0.25), y1 - ny * (hw - 0.25), zd1 + 0.04),
            (x1 + nx * (hw - 0.25), y1 + ny * (hw - 0.25), zd1 + 0.04),
            (x0 + nx * (hw - 0.25), y0 + ny * (hw - 0.25), zd0 + 0.04),
        ], [(0, 1, 2, 3)], paving)

    # Massive battered stone bridge abutments plunging into the Neretva canyon bedrock (z = BASE..z_deck_end)
    # West abutment pier (s = -24.5..-17.5)
    w_pts = [(-25.0, -3.2), (-17.5, -2.2), (-17.5, 4.0), (-24.5, 3.8)]
    m.prism([(x, y, BASE) for x, y in w_pts], [(x, y, z_deck_end + 0.2) for x, y in w_pts], dark)
    # East abutment pier + ramp approach (s = +9.5..+25.5, rising slightly with east bank)
    e_pts = [(9.5, -4.0), (25.5, -1.6), (24.5, 2.7), (9.5, 0.2)]
    m.prism([(x, y, BASE) for x, y in e_pts], [(x, y, z_deck_end + 0.4) for x, y in e_pts], dark)
    # Parapet walls along east approach ramp
    for (p0, p1) in (((9.5, -3.7), (25.2, -1.4)), ((9.5, 0.0), (24.2, 2.5))):
        m.beam((p0[0], p0[1], z_deck_end + 1.0), (p1[0], p1[1], z_deck_end + 1.0), 0.38, trim, depth=1.2, sides=4)


def _hipped_tower(m, cx: float, cy: float, w: float, l: float, ang: float,
                  z0: float, z_wall: float, z_roof: float,
                  mat_wall, mat_roof, mat_trim, mat_win, lod: int):
    hw, hl = 0.5 * w, 0.5 * l
    pts = [_rot(cx, cy, ang, x, y) for x, y in ((-hw, -hl), (hw, -hl), (hw, hl), (-hw, hl))]
    m.prism([(x, y, z0) for x, y in pts], [(x, y, z_wall) for x, y in pts], mat_wall)
    # Projecting stone eave cornice
    pe = [_rot(cx, cy, ang, x, y) for x, y in ((-hw - 0.3, -hl - 0.3), (hw + 0.3, -hl - 0.3),
                                               (hw + 0.3, hl + 0.3), (-hw - 0.3, hl + 0.3))]
    m.prism([(x, y, z_wall - 0.4) for x, y in pe], [(x, y, z_wall + 0.15) for x, y in pe], mat_trim)
    # Low stone-slab hipped Ottoman roof (ref_0 & ref_2.jpg!)
    ri = max(0.2, hw * 0.25)
    rl = max(0.2, hl * 0.25)
    r_hi = [_rot(cx, cy, ang, x, y) for x, y in ((-ri, -rl), (ri, -rl), (ri, rl), (-ri, rl))]
    m.prism([(x, y, z_wall + 0.12) for x, y in pe], [(x, y, z_roof) for x, y in r_hi], mat_roof)

    if lod < 2:
        for side in range(4):
            a, b = pts[side], pts[(side + 1) % 4]
            ex, ey = b[0] - a[0], b[1] - a[1]
            el = math.hypot(ex, ey)
            tx, ty = ex / el, ey / el
            nx, ny = ty, -tx
            mx, my = 0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1])
            for wz in (z_wall - 2.6, z_wall - 6.2):
                if wz < z0 + 6.0:
                    continue
                for off in (-1.4, 1.4) if el > 7.5 else (0.0,):
                    wx, wy = mx + nx * 0.08 + tx * off, my + ny * 0.08 + ty * off
                    m.add([
                        (wx - tx * 0.48, wy - ty * 0.48, wz),
                        (wx + tx * 0.48, wy + ty * 0.48, wz),
                        (wx + tx * 0.48, wy + ty * 0.48, wz + 1.35),
                        (wx - tx * 0.48, wy - ty * 0.48, wz + 1.35),
                    ], [(0, 1, 2, 3)], mat_win)


def _build_towers(m, mats, lod: int):
    """Kula Halebija (west bank), Kula Tara (east bank), bridgehead gatehouses & Kula Herceguša."""
    wall = mats["tower_stone"]
    dark = mats["cliff_stone"]
    trim = mats["stone_trim"]
    roof = mats["slab_roof"]
    void = mats["void"]

    # 1. Kula Halebija (west bank, way/631223415, X=[-42..-21], Y=[-6..+14], ref_2.jpg right!)
    # Lower west bridgehead gatehouse right beside the bridge arch (-25.5, +1.5)
    _hipped_tower(m, -25.8, 1.8, 9.2, 10.6, math.radians(-10), BASE, 16.5, 19.6,
                  wall, roof, trim, void, lod)
    # Main taller Halebija watchtower stepping up behind it (-33.5, +5.8, ref_2.jpg!)
    _hipped_tower(m, -33.5, 5.8, 12.2, 13.8, math.radians(-12), BASE, 23.8, 27.6,
                  wall, roof, trim, void, lod)
    # Semicircular outer NW defensive bastion of Halebija (-38.5, +6.5)
    segs = (14, 10, 6)[lod]
    section(m, -37.2, 6.2, [(BASE, 6.4), (0.0, 6.0), (20.2, 5.8)], dark, segs)
    section(m, -37.2, 6.2, [(20.2, 6.0), (23.0, 0.4)], roof, segs)

    # 2. East bridgehead gatehouse (connecting east approach to Kula Tara, +16.5, -1.0)
    _hipped_tower(m, 16.2, -1.2, 8.8, 7.6, math.radians(10), BASE, 16.2, 18.8,
                  wall, roof, trim, void, lod)

    # 3. Kula Tara (massive D-shaped Ottoman gunpowder tower, east bank, way/373403619,
    #    X=[30.7..47.2], Y=[-17.4..-1.1], terrain rises ~+8..+10 m on east slope, ref_2.jpg left!)
    # Flat west face + semicircular east drum (traced directly from way/373403619!)
    tara_pts = [
        (31.4, -1.4), (30.8, -16.5), (38.8, -17.3), (43.4, -15.4),
        (46.2, -12.1), (47.0, -8.9), (45.8, -5.6), (42.8, -2.5), (37.8, -1.2),
    ]
    m.prism([(x, y, -8.0) for x, y in tara_pts], [(x, y, 28.5) for x, y in tara_pts], wall)
    # Low polygonal stone-slab hipped roof crowning Kula Tara (z = 28.5..32.0 m)
    txc = sum(p[0] for p in tara_pts) / len(tara_pts)
    tyc = sum(p[1] for p in tara_pts) / len(tara_pts)
    t_hi = [(txc + (x - txc) * 0.25, tyc + (y - tyc) * 0.25, 32.0) for x, y in tara_pts]
    m.prism([(x, y, 28.5) for x, y in tara_pts], t_hi, roof)
    # Small slit windows around upper storey of Kula Tara
    if lod < 2:
        for wx, wy, nx, ny in (
            (31.0, -5.5, -1, 0), (31.0, -12.0, -1, 0),
            (46.5, -9.0, 1, 0), (39.0, -17.3, 0, -1), (37.5, -1.2, 0, 1),
        ):
            tx, ty = -ny, nx
            m.add([
                (wx + nx * 0.1 - tx * 0.45, wy + ny * 0.1 - ty * 0.45, 25.0),
                (wx + nx * 0.1 + tx * 0.45, wy + ny * 0.1 + ty * 0.45, 25.0),
                (wx + nx * 0.1 + tx * 0.45, wy + ny * 0.1 + ty * 0.45, 26.6),
                (wx + nx * 0.1 - tx * 0.45, wy + ny * 0.1 - ty * 0.45, 26.6),
            ], [(0, 1, 2, 3)], void)

    # 4. Kula Herceguša (stocky round stone turret at SE side, way/1181449075, connected by stone rampart)
    section(m, 20.7, -16.7, [(-10.0, 2.8), (15.5, 2.6)], dark, (12, 8, 6)[lod])
    section(m, 20.7, -16.7, [(15.5, 2.75), (17.5, 0.2)], roof, (12, 8, 6)[lod])
    # Connecting stone rampart wall from east gatehouse to Kula Herceguša & Kula Tara
    m.beam((18.0, -3.5, 5.0), (20.5, -15.5, 5.0), 2.4, dark, depth=18.0, sides=4)
    m.beam((22.0, -16.0, 6.0), (31.5, -13.5, 6.0), 2.4, dark, depth=18.0, sides=4)


def build(m, lod: int):
    mats = {
        # Pale warm weathered Bosnian tenelija limestone (calibrated against noon glare)
        "tenelija": material("StariMostTenelija", (0.38, 0.35, 0.29), 0.85),
        "stone_trim": material("StariMostTrim", (0.43, 0.40, 0.34), 0.83),
        "tower_stone": material("StariMostTowerStone", (0.30, 0.28, 0.24), 0.90),
        "cliff_stone": material("StariMostAbutment", (0.18, 0.17, 0.14), 0.94),
        "slab_roof": material("StariMostSlabRoof", (0.16, 0.15, 0.13), 0.88),
        "paving": material("StariMostCobble", (0.28, 0.26, 0.22), 0.88),
        "void": material("StariMostWindow", (0.04, 0.04, 0.05), 0.82),
    }
    _build_arch_bridge(m, mats, lod)
    _build_towers(m, mats, lod)


if __name__ == "__main__":
    export("stari-most-mostar", SIZE, build, grade=(0.0, 0.0))
