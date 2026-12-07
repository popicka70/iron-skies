"""Ljubljana Castle (Ljubljanski grad) — mid-1944 state (spec 0010, yugoslavia-nw-1944).

15th-century Habsburg hilltop fortress on Castle Hill (Grajski grič, 376 m MSL)
rebuilt under Emperor Frederick III, with St George's Chapel (1489), the
Palatium and Estates Hall ranges enclosing a central courtyard (~35 x 25 m),
corner defensive towers (Erasmus Tower, Frederick's Tower, Pentagonal Tower,
Pipers' Tower), and the iconic 1848 stone Observation/Clock Tower (Razgledni
stolp, ~31 m above courtyard prior to its 1982 +1.2 m height increase).

Mid-1944 state:
- Intact hilltop fortress (served as a penitentiary 1813-1945) with plain
  architectural exteriors (no occupation flags, banners or insignia).
- Modern post-war/2006 glass funicular upper station (way/270479187) omitted.

OSM anchor: way/5821190 in slovenia-261204.osm.pbf (6,925.4 m2, oriented
envelope 116.262 x 92.626 m, long edge bearing 16.0957 deg; +X NNE along the
castle hill ridge, +Y WNW overlooking the Ljubljanica & Old Town). Subparts
traced from the pinned extract: inner courtyard way/174281987, Clock Tower
way/174383028, St George's Chapel way/896673641.
Height source: europe-30m-tiles-1944 (centre 376.57 m MSL, ring 368.57..374.83 m,
6.26 m span on steep hilltop). Seated with ground_fit = "max_skirt" and flared
battered stone retaining walls (BASE = -18.0 m) covering the runtime skirt.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (116.262, 92.626)
BASE = -18.0

# Exact outer perimeter from way/5821190 (CCW in OBB-local metres)
OUTER_RING = [
    (-38.49, 28.06), (-42.39, 30.40), (-45.45, 30.03), (-47.61, 28.48),
    (-51.60, 23.19), (-58.13, 13.65), (-50.34, -2.06), (-40.97, -13.00),
    (-35.21, -8.52), (-24.61, -25.71), (-15.53, -32.24), (-18.89, -38.64),
    (-15.82, -46.31), (-7.90, -43.74), (-5.24, -39.03), (5.32, -39.90),
    (34.05, -44.62), (45.81, -46.31), (48.68, -45.59), (50.66, -43.57),
    (51.39, -40.77), (50.58, -37.90), (48.58, -35.92), (47.26, -35.31),
    (54.97, 0.86), (57.35, 2.80), (58.13, 5.54), (57.30, 8.29),
    (55.13, 10.16), (52.29, 10.55), (50.91, 10.13), (39.88, 31.02),
    (15.22, 41.96), (6.22, 46.31), (2.09, 37.72), (-35.58, 25.35),
]

# Simplified courtyard polygon from way/174281987 (for dark gravel courtyard slab)
COURT_RING = [
    (39.8, -34.2), (31.8, -31.8), (9.9, -25.2), (5.7, -37.2),
    (-3.9, -36.2), (-12.5, -31.4), (-8.4, -21.6), (-23.2, -4.2),
    (-29.2, -7.2), (-36.3, -2.6), (-47.4, 14.4), (-52.8, 11.4),
    (-54.8, 15.1), (-49.8, 21.8), (-46.5, 19.4), (-40.2, 9.6),
    (-36.2, 8.6), (-33.5, 10.6), (-33.3, 14.5), (-34.6, 16.4),
    (-3.5, 26.6), (6.1, 25.6), (38.0, 13.3), (44.4, 11.2), (48.4, 2.2),
]


def _rot(cx: float, cy: float, ang: float, lx: float, ly: float) -> tuple[float, float]:
    c, s = math.cos(ang), math.sin(ang)
    return (cx + lx * c - ly * s, cy + lx * s + ly * c)


def _poly_prism(m, pts, z0: float, z1: float, mat, *, flare0: float = 1.0, flare1: float = 1.0):
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    lo = [(cx + (x - cx) * flare0, cy + (y - cy) * flare0, z0) for x, y in pts]
    hi = [(cx + (x - cx) * flare1, cy + (y - cy) * flare1, z1) for x, y in pts]
    m.prism(lo, hi, mat)


def _wing_range(m, p0: tuple[float, float], p1: tuple[float, float],
                width: float, z_wall: float, z_ridge: float,
                mat_wall, mat_roof, mat_trim, mat_win, lod: int,
                *, inset_hip: float = 2.8, windows_both: bool = True, oriels: bool = False):
    """Build one distinct castle wing block along p0->p1 with its own pitched/hipped roof."""
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    L = math.hypot(dx, dy)
    if L < 1.0:
        return
    ang = math.atan2(dy, dx)
    cx, cy = 0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1])
    hl = 0.5 * L
    hw = 0.5 * width

    # Stone foundation & main masonry body
    corners = [(-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw)]
    pts = [_rot(cx, cy, ang, x, y) for x, y in corners]
    m.prism([(x, y, BASE) for x, y in pts], [(x, y, 0.2) for x, y in pts], mat_trim)
    m.prism([(x, y, 0.2) for x, y in pts], [(x, y, z_wall) for x, y in pts], mat_wall)
    # Stone cornice band at eave
    c_eave = [(-hl - 0.3, -hw - 0.3), (hl + 0.3, -hw - 0.3),
              (hl + 0.3, hw + 0.3), (-hl - 0.3, hw + 0.3)]
    pe = [_rot(cx, cy, ang, x, y) for x, y in c_eave]
    m.prism([(x, y, z_wall - 0.6) for x, y in pe], [(x, y, z_wall + 0.2) for x, y in pe], mat_trim)

    # Steep hipped roof over this wing
    hi_l = max(0.5, hl - inset_hip)
    r_lo = [(x, y, z_wall + 0.15) for x, y in pe]
    r_hi = [
        (*_rot(cx, cy, ang, -hi_l, -0.12), z_ridge),
        (*_rot(cx, cy, ang, hi_l, -0.12), z_ridge),
        (*_rot(cx, cy, ang, hi_l, 0.12), z_ridge),
        (*_rot(cx, cy, ang, -hi_l, 0.12), z_ridge),
    ]
    m.prism(r_lo, r_hi, mat_roof)

    # Windows & brick-trimmed bay oriels along facade (ref_3.jpg!)
    if lod < 2 and L > 10.0:
        n_win = max(2, int(L / 6.2))
        sides = (-1, 1) if windows_both else (1,)
        for side in sides:
            nx_l, ny_l = 0.0, float(side)
            nx = -ny_l * math.sin(ang)
            ny = ny_l * math.cos(ang)
            tx, ty = math.cos(ang), math.sin(ang)
            for i in range(n_win):
                u = -hl + (i + 0.5) * L / n_win
                wx, wy = _rot(cx, cy, ang, u, side * (hw + 0.08))
                for wz in (z_wall - 3.6, z_wall - 7.4):
                    if wz < 1.5:
                        continue
                    w2 = 0.72
                    h_w = 1.85
                    p_w = [
                        (wx - tx * w2, wy - ty * w2, wz),
                        (wx + tx * w2, wy + ty * w2, wz),
                        (wx + tx * w2, wy + ty * w2, wz + h_w),
                        (wx - tx * w2, wy - ty * w2, wz + h_w),
                    ]
                    face = (0, 3, 2, 1) if side > 0 else (0, 1, 2, 3)
                    m.add(p_w, [face], mat_win)
                # Corbelled brick-plaster oriels on the upper outer Palatium wall (ref_3.jpg!)
                if oriels and side == 1 and lod == 0 and i % 2 == 1:
                    ox, oy = _rot(cx, cy, ang, u, hw + 0.55)
                    ob = [_rot(ox, oy, ang, lx, ly) for lx, ly in ((-1.2, -0.6), (1.2, -0.6), (1.2, 0.6), (-1.2, 0.6))]
                    m.prism([(x, y, z_wall - 4.4) for x, y in ob], [(x, y, z_wall - 0.8) for x, y in ob], mat_trim)


def _round_bastion(m, cx: float, cy: float, r: float, z_wall: float, z_apex: float,
                   mat_wall, mat_roof, mat_trim, mat_win, lod: int):
    """Cylindrical rubble-stone corner tower (Erasmus / Frederick's) with steep conical roof."""
    segs = (16, 12, 8)[lod]
    section(m, cx, cy, [(BASE, r * 1.12), (0.0, r * 1.03), (z_wall, r)], mat_wall, segs)
    section(m, cx, cy, [(z_wall - 0.6, r + 0.35), (z_wall + 0.25, r + 0.35)], mat_trim, segs)
    section(m, cx, cy, [(z_wall + 0.2, r + 0.45), (z_apex, 0.12)], mat_roof, segs)
    if lod < 2:
        for k in range(4):
            a = k * math.tau / 4 + 0.4
            ca, sa = math.cos(a), math.sin(a)
            tx, ty = -sa * 0.55, ca * 0.55
            ox, oy = cx + (r + 0.08) * ca, cy + (r + 0.08) * sa
            m.add([
                (ox - tx, oy - ty, z_wall - 3.6), (ox + tx, oy + ty, z_wall - 3.6),
                (ox + tx, oy + ty, z_wall - 1.6), (ox - tx, oy - ty, z_wall - 1.6),
            ], [(0, 1, 2, 3)], mat_win)


def _clock_tower(m, mats, lod: int):
    """Iconic 1848 stone Observation / Clock Tower (way/174383028, ~31 m pre-1982 height)."""
    # Exact centre and orientation from way/174383028: (-47.2, 23.6), ~6.5 x 6.5 m square
    cx, cy = -47.2, 23.6
    ang = math.radians(-37.0)
    hw = 3.55
    stucco = mats["tower_stucco"]
    stone = mats["stone_dark"]
    trim = mats["trim"]
    void = mats["void"]
    clock_white = mats["clock_white"]

    # Lower rubble-stone base integrated into SW bastion (z = BASE..11.5 m)
    pts_b = [_rot(cx, cy, ang, x, y) for x, y in ((-hw - 0.3, -hw - 0.3), (hw + 0.3, -hw - 0.3),
                                                  (hw + 0.3, hw + 0.3), (-hw - 0.3, hw + 0.3))]
    m.prism([(x, y, BASE) for x, y in pts_b], [(x, y, 11.5) for x, y in pts_b], stone)

    # Tall pale-cream stucco shaft rising prominently above the castle roofs (z = 11.5..30.0 m)
    pts_s = [_rot(cx, cy, ang, x, y) for x, y in ((-hw, -hw), (hw, -hw), (hw, hw), (-hw, hw))]
    m.prism([(x, y, 11.5) for x, y in pts_s], [(x, y, 30.0) for x, y in pts_s], stucco)

    # Corbelled machicolated gallery & crenellated parapet crown (z = 30.0..32.8 m, ref_0 & ref_3.jpg!)
    pts_c = [_rot(cx, cy, ang, x, y) for x, y in ((-hw - 0.65, -hw - 0.65), (hw + 0.65, -hw - 0.65),
                                                  (hw + 0.65, hw + 0.65), (-hw - 0.65, hw + 0.65))]
    m.prism([(x, y, 29.4) for x, y in pts_s], [(x, y, 30.4) for x, y in pts_c], trim)
    m.prism([(x, y, 30.4) for x, y in pts_c], [(x, y, 32.0) for x, y in pts_c], stucco)
    # Merlons around top parapet (plain viewing platform — NO flags in 1944!)
    if lod < 2:
        for side in range(4):
            a0 = pts_c[side]
            a1 = pts_c[(side + 1) % 4]
            for k in range(4):
                t0 = (k + 0.15) / 4.0
                t1 = (k + 0.65) / 4.0
                mx0 = a0[0] + (a1[0] - a0[0]) * t0
                my0 = a0[1] + (a1[1] - a0[1]) * t0
                mx1 = a0[0] + (a1[0] - a0[0]) * t1
                my1 = a0[1] + (a1[1] - a0[1]) * t1
                m.beam((mx0, my0, 32.4), (mx1, my1, 32.4), 0.72, stucco, depth=0.9, sides=4)

    # Four white circular clock faces (z = 26.8 m) + paired arched windows below (z = 22.0 m)
    if lod < 2:
        for side in range(4):
            p_a = pts_s[side]
            p_b = pts_s[(side + 1) % 4]
            ex, ey = p_b[0] - p_a[0], p_b[1] - p_a[1]
            el = math.hypot(ex, ey)
            tx, ty = ex / el, ey / el
            nx, ny = ty, -tx  # outward normal for CCW pts_s
            mx, my = 0.5 * (p_a[0] + p_b[0]), 0.5 * (p_a[1] + p_b[1])
            # White round clock disc
            segs = 12 if lod == 0 else 8
            r_c = 1.45
            p_clk = [
                (mx + nx * 0.10 + tx * r_c * math.cos(i * math.tau / segs),
                 my + ny * 0.10 + ty * r_c * math.cos(i * math.tau / segs),
                 26.8 + r_c * math.sin(i * math.tau / segs))
                for i in range(segs)
            ]
            m.add(p_clk, [tuple(range(segs))], clock_white)
            if lod == 0:
                m.beam((mx + nx * 0.16, my + ny * 0.16, 26.8),
                       (mx + nx * 0.16, my + ny * 0.16, 27.9), 0.16, void, sides=4)
                m.beam((mx + nx * 0.16, my + ny * 0.16, 26.8),
                       (mx + nx * 0.16 + tx * 0.9, my + ny * 0.16 + ty * 0.9, 27.0), 0.16, void, sides=4)
            # Paired dark arched windows below clock
            for off in (-0.65, 0.65):
                wx, wy = mx + nx * 0.08 + tx * off, my + ny * 0.08 + ty * off
                m.add([
                    (wx - tx * 0.42, wy - ty * 0.42, 21.4),
                    (wx + tx * 0.42, wy + ty * 0.42, 21.4),
                    (wx + tx * 0.42, wy + ty * 0.42, 23.9),
                    (wx - tx * 0.42, wy - ty * 0.42, 23.9),
                ], [(0, 1, 2, 3)], void)


def build(m, lod: int):
    mats = {
        # Weathered Carniolan grey-brown rubble stone (ref_2.jpg & ref_3.jpg)
        "stone": material("LjubljanaCastleStone", (0.42, 0.38, 0.32), 0.90),
        "stone_dark": material("LjubljanaCastleRubble", (0.34, 0.30, 0.25), 0.93),
        "trim": material("LjubljanaCastleQuoin", (0.50, 0.46, 0.39), 0.88),
        # Warm muted cream stucco for the 1848 Clock Tower (reads clean against dark roofs/hills)
        "tower_stucco": material("LjubljanaTowerStucco", (0.62, 0.59, 0.51), 0.86),
        "clock_white": material("LjubljanaClockDial", (0.72, 0.70, 0.64), 0.80),
        # Dark brown-terracotta pitched castle roofs (ref_2.jpg & ref_3.jpg)
        "roof": material("LjubljanaCastleRoof", (0.28, 0.15, 0.11), 0.78),
        "roof_dark": material("LjubljanaTowerRoof", (0.22, 0.13, 0.10), 0.76),
        # Muted grey-ochre stone/gravel courtyard deck (no bright glare)
        "court": material("LjubljanaCourtyard", (0.28, 0.27, 0.24), 0.96),
        "void": material("LjubljanaWindowVoid", (0.04, 0.04, 0.05), 0.82),
    }

    # 1. Flared battered hillside retaining podium covering the exact OSM outer ring
    #    (flared 1.015 at z=-0.05 -> 1.045 at BASE=-18 m so it cleanly encloses BuildLandmarkSkirt!)
    _poly_prism(m, OUTER_RING, BASE, -0.05, mats["stone_dark"], flare0=1.045, flare1=1.015)
    # Dark muted gravel/cobble courtyard floor slab covering the castle plateau cleanly
    _poly_prism(m, OUTER_RING, -0.05, 0.35, mats["court"], flare0=1.00, flare1=1.00)

    # 2. Separate perimeter castle wing ranges, each with its own pitched/hipped roof:
    # A. West / NW Palatium & Estates Hall wing (facing Old Town; with brick-trimmed bay oriels!)
    _wing_range(m, (-35.5, 22.8), (6.5, 36.2), 11.2, 13.6, 20.4,
                mats["stone"], mats["roof"], mats["trim"], mats["void"], lod, oriels=True)
    # NW Corner Pipers' Tower / projecting gable block at (6.2, 46.3)
    _wing_range(m, (4.0, 34.0), (14.5, 37.5), 14.5, 14.8, 22.2,
                mats["stone"], mats["roof_dark"], mats["trim"], mats["void"], lod)
    # B. North wing (from Pipers' Tower toward NE Frederick's bastion)
    _wing_range(m, (13.0, 35.5), (41.5, 23.0), 12.0, 13.2, 19.8,
                mats["stone"], mats["roof"], mats["trim"], mats["void"], lod)
    _wing_range(m, (39.0, 23.5), (50.5, 8.5), 11.0, 12.2, 18.2,
                mats["stone"], mats["roof"], mats["trim"], mats["void"], lod)
    # C. East Casemates / Rampart range (between NE bastion and SE Erasmus Tower)
    _wing_range(m, (51.5, 2.5), (44.5, -36.5), 10.2, 11.4, 17.0,
                mats["stone"], mats["roof"], mats["trim"], mats["void"], lod)
    # D. South-East Curtain & Entrance Gatehouse range (way/1365945709 entrance at +36, -44)
    _wing_range(m, (44.5, -40.5), (5.5, -35.0), 10.5, 11.8, 17.8,
                mats["stone"], mats["roof"], mats["trim"], mats["void"], lod)
    # Gatehouse tower over main SE bridge entry
    _wing_range(m, (31.0, -40.5), (40.5, -41.8), 11.0, 14.2, 20.5,
                mats["stone_dark"], mats["roof_dark"], mats["trim"], mats["void"], lod)
    # E. South-East Pentagonal Tower (Peterokotni stolp) & South curtain
    _wing_range(m, (5.5, -37.2), (-12.0, -35.8), 9.0, 11.0, 16.2,
                mats["stone"], mats["roof"], mats["trim"], mats["void"], lod)
    _wing_range(m, (-16.8, -36.0), (-11.2, -43.5), 9.6, 15.6, 22.4,
                mats["stone_dark"], mats["roof_dark"], mats["trim"], mats["void"], lod)
    # F. South-West Barracks / Prison Wing (curving along SW cliff face)
    _wing_range(m, (-14.5, -30.0), (-33.5, -13.0), 10.2, 12.4, 18.6,
                mats["stone"], mats["roof"], mats["trim"], mats["void"], lod)
    _wing_range(m, (-36.0, -10.0), (-53.5, 11.5), 11.0, 13.0, 19.4,
                mats["stone"], mats["roof"], mats["trim"], mats["void"], lod)

    # 3. St George's Chapel (Grajska kapela sv. Jurija, 1489, way/896673641, height 21 m)
    _wing_range(m, (-44.5, 20.8), (-35.0, 11.8), 8.2, 13.8, 21.0,
                mats["stone"], mats["roof_dark"], mats["trim"], mats["void"], lod, inset_hip=2.0)

    # 4. Cylindrical corner bastions traced from the exact OSM arcs
    # SE Erasmus Tower (Erazmov stolp) at (46.8, -40.6)
    _round_bastion(m, 46.8, -40.6, 5.4, 16.5, 23.8,
                   mats["stone_dark"], mats["roof_dark"], mats["trim"], mats["void"], lod)
    # NE Frederick's Bastion at (53.2, 5.5)
    _round_bastion(m, 53.2, 5.5, 5.2, 15.8, 22.6,
                   mats["stone_dark"], mats["roof_dark"], mats["trim"], mats["void"], lod)
    # SW Bastion beside Clock Tower at (-43.2, 26.2)
    _round_bastion(m, -43.2, 26.2, 4.6, 13.6, 19.6,
                   mats["stone_dark"], mats["roof_dark"], mats["trim"], mats["void"], lod)

    # 5. Iconic 1848 Observation / Clock Tower (Razgledni stolp, way/174383028)
    _clock_tower(m, mats, lod)


if __name__ == "__main__":
    export("ljubljana-castle", SIZE, build)
