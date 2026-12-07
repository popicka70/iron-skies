"""St Paul's Metropolitan Cathedral (Katidral ta' San Pawl), Mdina, Malta — mid-1944 state.

Lorenzo Gafa's Baroque cathedral (1696-1705, replacing the medieval Norman cathedral
wrecked in the 1693 Sicily earthquake; elevated to Metropolitan Cathedral in 1944).
Crowns the walled hilltop citadel of Mdina (~198 m MSL):
- Broad Corinthian-pilastered Mannerist/Baroque west facade with central triangular
  pediment, twin circular clock dials (clock & calendar), twin arched belfries with
  bronze bells, corner urn pinnacles, and scrolled Baroque ogee stone spires (~36 m).
- Tall cylindrical/octagonal crossing drum with 8 paired pilasters, 8 windows and
  8 scrolled limestone volute buttresses carrying the iconic red-terracotta-panelled
  hemispherical dome with 8 pale globigerina-limestone ribs and octagonal lantern (~43 m).
- Mid-1944 state: stood intact throughout WWII (Mdina escaped major structural collapse).

OSM anchor: way/27044968 in malta-261204.osm.pbf (1,897.9 m2, oriented envelope
58.266 x 34.126 m, long edge bearing 69.2881 deg: -X WSW main facade facing Misrah
San Pawl, +X ENE choir/apse sloping toward the east bastion, +Y NNW, -Y SSE).
Height source: europe-30m-tiles-1944 (192.31..198.77 m MSL, 6.46 m hilltop slope;
ground_fit = "max_skirt" with -10 m limestone footings).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_mdina_st_pauls_cathedral.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import dome, pediment, section

SIZE = (58.266, 34.126)
BASE = -10.0  # covers the 6.46 m drop from Misrah San Pawl (198.77 m) to east apse (192.31 m)


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _build_facade_and_towers(m, lod, stone, stone_dark, trim, dial_mat, bronze, void):
    """Broad Baroque WSW facade (-X = -29.0 m) and twin scrolled bell towers (ref mdina_cathedral_ccby.jpg)."""
    xf = -29.05
    xb = -22.25

    # Full-width two-storey Baroque facade block (y = -17.0..+17.0, z = BASE..19.2 m)
    _box(m, xf, xb, -17.0, 17.0, BASE, 0.0, stone_dark)
    _box(m, xf, xb, -17.0, 17.0, 0.0, 10.4, stone)
    _box(m, xf - 0.55, xb + 0.2, -17.3, 17.3, 10.1, 10.9, trim)  # heavy mid-entablature
    _box(m, xf + 0.15, xb, -16.8, 16.8, 10.9, 19.0, stone)
    _box(m, xf - 0.45, xb + 0.2, -17.2, 17.2, 18.7, 19.6, trim)  # upper entablature

    # Corinthian paired pilasters across both storeys (ref mdina_cathedral_ccby.jpg)
    if lod < 2:
        for py in (-16.2, -14.8, -8.8, -7.2, -5.6, 5.6, 7.2, 8.8, 14.8, 16.2):
            _box(m, xf - 0.45, xf + 0.15, py - 0.42, py + 0.42, 0.0, 10.2, trim)
            _box(m, xf - 0.30, xf + 0.20, py - 0.38, py + 0.38, 10.9, 18.8, trim)

    # Central triangular pediment (y = -8.0..+8.0, z = 19.5..23.2 m) + cross finial
    f_front = lambda u, v, p: (xf - p, u, v)
    pediment(m, f_front, 8.0, 19.5, 3.7, stone, trim, depth=0.65)
    if lod < 2:
        m.beam((xf - 0.3, 0.0, 23.1), (xf - 0.3, 0.0, 25.5), 0.14, bronze, sides=4)
        m.beam((xf - 0.3, -0.65, 24.6), (xf - 0.3, 0.65, 24.6), 0.12, bronze, sides=4)

    # Three Baroque portals & tall arched central window
    if lod < 2:
        _box(m, xf - 0.20, xf + 0.2, -2.0, 2.0, 0.0, 6.2, void)      # central portal
        _box(m, xf - 0.50, xf + 0.1, -2.7, 2.7, 6.2, 7.4, trim)      # carved portal hood
        _box(m, xf - 0.15, xf + 0.2, -1.6, 1.6, 11.8, 16.8, void)    # upper central window
        _box(m, xf - 0.40, xf + 0.1, -2.2, 2.2, 16.8, 17.6, trim)
        for sy in (-12.0, 12.0):
            _box(m, xf - 0.20, xf + 0.2, sy - 1.3, sy + 1.3, 0.0, 4.6, void)
            _box(m, xf - 0.45, xf + 0.1, sy - 1.9, sy + 1.9, 4.6, 5.4, trim)

    # Twin Baroque Bell Towers crowning the facade corners (y = ±12.2 m, x = -28.8..-22.4)
    for sgn in (-1, 1):
        ty = sgn * 12.2
        # Famous twin circular clock dials on upper facade stage (one on EACH tower!)
        if lod < 2:
            pts_r = [(xf - 0.08, ty + 1.65 * math.cos(a), 16.8 + 1.65 * math.sin(a))
                     for a in (math.tau * i / 12 for i in range(12))]
            m.prism([(xf + 0.25, y, z) for _, y, z in pts_r], pts_r, stone_dark)
            pts_c = [(xf - 0.14, ty + 1.48 * math.cos(a), 16.8 + 1.48 * math.sin(a))
                     for a in (math.tau * i / 12 for i in range(12))]
            m.prism([(xf + 0.10, y, z) for _, y, z in pts_c], pts_c, dial_mat)

        # Belfry stage (z = 19.6..26.8 m) with arched openings and corner scroll piers
        _box(m, -28.6, -22.6, ty - 3.3, ty + 3.3, 19.6, 26.4, stone)
        _box(m, -28.9, -22.3, ty - 3.6, ty + 3.6, 26.2, 27.1, trim)
        if lod < 2:
            _box(m, -28.75, -22.45, ty - 1.25, ty + 1.25, 21.0, 25.4, void)
            _box(m, -26.85, -24.35, ty - 3.45, ty + 3.45, 21.0, 25.4, void)
            section(m, -25.6, ty, [(22.8, 0.72), (24.1, 0.42), (24.5, 0.20)], bronze, 8)
            # Four corner stone urn pinnacles (ref mdina_cathedral_ccby.jpg!)
            for dx_p in (-2.9, 2.9):
                for dy_p in (-2.9, 2.9):
                    section(m, -25.6 + dx_p, ty + dy_p, [
                        (27.0, 0.52), (28.0, 0.42), (28.7, 0.56), (29.5, 0.12),
                    ], trim, 6)

        # Scrolled Baroque ogee/bell-shaped stone spire (z = 27.0..34.4 m) + iron weathervane cross (36.4 m)
        section(m, -25.6, ty, [
            (27.0, 2.75),
            (28.2, 2.45),
            (29.8, 1.85),
            (31.8, 1.05),
            (33.4, 0.62),
            (34.4, 0.18),
        ], trim if lod < 2 else stone, (8, 8, 6)[lod], math.pi / 8)
        if lod < 2:
            m.beam((-25.6, ty, 34.3), (-25.6, ty, 36.4), 0.11, bronze, sides=4)
            m.beam((-25.6, ty - 0.55, 35.5), (-25.6, ty + 0.55, 35.5), 0.09, bronze, sides=4)


def _build_body_and_red_dome(m, lod, stone, stone_dark, trim, roof_stone, red_dome, bronze, void):
    """Latin-cross nave, transepts, NE-cutout choir, octagonal volute drum, and iconic red ribbed dome."""
    # 1. Central Nave (x = -22.25..+4.0, y = -8.2..+8.2, wall 18.8 m, low-pitched limestone roof to 20.6 m)
    _box(m, -22.25, 29.05, -8.2, 8.2, BASE, 0.0, stone_dark)
    _box(m, -22.25, 29.05, -8.2, 8.2, 0.0, 18.8, stone)
    m.block(3.4, 0.0, 18.8, 51.4, 16.4, 1.8, roof_stone, top=(50.6, 4.0))

    # 2. Side Chapel Aisles (x = -22.25..+2.0, y = ±8.2..±17.0, z = 0..12.6 m)
    for sgn in (-1, 1):
        y0, y1 = (8.2, 17.0) if sgn > 0 else (-17.0, -8.2)
        _box(m, -22.25, 2.0, y0, y1, BASE, 0.0, stone_dark)
        _box(m, -22.25, 2.0, y0, y1, 0.0, 12.6, stone)
        _box(m, -22.3, 2.1, y0, y1, 12.4, 13.2, trim)

    # 3. Transepts (x = +2.0..+15.6, y = -17.0..+17.0, rising to 18.6 m to match nave!)
    _box(m, 2.0, 15.6, -17.0, 17.0, BASE, 0.0, stone_dark)
    _box(m, 2.0, 15.6, -17.0, 17.0, 0.0, 18.6, stone)
    m.block(8.8, 0.0, 18.6, 13.6, 34.0, 1.8, roof_stone, top=(3.6, 33.4))

    # 4. East Choir & Sacristy matching exact OSM NE cutout (x = 15.6..29.05: y = -17.0..+10.55!)
    _box(m, 15.6, 29.05, -17.0, -8.2, BASE, 12.6, stone)
    _box(m, 15.5, 29.10, -17.05, -8.2, 12.4, 13.2, trim)
    _box(m, 15.6, 29.05, 8.2, 10.55, BASE, 12.6, stone)
    _box(m, 15.5, 29.10, 8.2, 10.60, 12.4, 13.2, trim)

    # Side clerestory windows along nave & transept ends
    if lod < 2:
        for wx in (-17.5, -11.5, -5.5, 0.0):
            for sgn in (-1, 1):
                _box(m, wx - 1.1, wx + 1.1, sgn * 8.1, sgn * 8.4, 14.0, 17.2, void)
        for sgn in (-1, 1):
            _box(m, 7.2, 10.4, sgn * 16.9, sgn * 17.2, 11.5, 16.2, void)

    # 5. Lorenzo Gafa's Famous Crossing Dome (centred over crossing at x = +8.8, y = 0.0!)
    cx, cy = 8.8, 0.0
    # Square crossing pedestal (z = 18.4..21.2 m)
    _box(m, cx - 7.4, cx + 7.4, cy - 7.4, cy + 7.4, 18.4, 21.2, stone)
    # High octagonal/cylindrical Baroque drum (z = 21.2..30.6 m, r = 6.45 m)
    drum_sides = (24, 16, 8)[lod]
    section(m, cx, cy, [
        (21.2, 6.75),
        (22.0, 6.45),
        (29.8, 6.45),
        (30.4, 7.00),  # bold projecting drum cornice
        (31.0, 6.75),
    ], stone, drum_sides)
    # 8 paired pilasters, 8 tall drum windows, and 8 Baroque scroll buttress volutes (ref mdina_ellis_1904.jpg!)
    if lod < 2:
        for i in range(8):
            a = math.tau * i / 8.0
            ca, sa = math.cos(a), math.sin(a)
            # Tall rectangular/arched drum window on each of the 8 faces
            wa = a + math.pi / 8.0
            wca, wsa = math.cos(wa), math.sin(wa)
            wx, wy = cx + 6.48 * wca, cy + 6.48 * wsa
            m.beam((wx, wy, 23.0), (wx, wy, 28.4), 1.45, void, depth=0.35, sides=4)
            # Paired pilaster rib & lower Baroque scroll volute buttress at each octagon corner
            px, py = cx + 6.62 * ca, cy + 6.62 * sa
            m.beam((px, py, 21.5), (px, py, 30.3), 1.05, trim, depth=0.75, sides=4)
            if lod == 0:
                m.beam((cx + 7.6 * ca, cy + 7.6 * sa, 21.2),
                       (cx + 6.6 * ca, cy + 6.6 * sa, 24.6), 0.85, trim, depth=0.95, sides=4)

    # Iconic terracotta-red hemispherical dome (z = 30.9..37.2 m) with 8 bold pale limestone ribs!
    dome(m, cx, cy, 30.9, 6.35, 6.3, red_dome, trim, lod, ogive=0.92, ribs=8)

    # Tall octagonal stone lantern (z = 36.8..41.8 m) + cupola & cross (43.4 m apex)
    section(m, cx, cy, [
        (36.8, 2.05),
        (37.4, 1.85),
        (40.4, 1.85),
        (40.8, 2.15),
        (41.8, 1.20),
        (42.3, 0.16),
    ], trim, 8, math.pi / 8)
    if lod < 2:
        section(m, cx, cy, [(37.7, 1.88), (40.1, 1.88)], void, 8, math.pi / 8)
        for i in range(8):
            a = math.pi / 8 + math.tau * i / 8
            m.beam((cx + 1.92 * math.cos(a), cy + 1.92 * math.sin(a), 37.3),
                   (cx + 1.92 * math.cos(a), cy + 1.92 * math.sin(a), 40.6), 0.30, trim, sides=4)
        m.beam((cx, cy, 42.2), (cx, cy, 43.8), 0.13, bronze, sides=4)
        m.beam((cx, cy - 0.55, 43.1), (cx, cy + 0.55, 43.1), 0.11, bronze, sides=4)


def build(mesh, lod):
    # Warm golden Maltese globigerina limestone + signature terracotta-red dome calibrated for noon sun
    stone = material("Globigerina limestone facade", (0.43, 0.32, 0.16), 0.88)
    stone_dark = material("Weathered plinth limestone", (0.27, 0.20, 0.11), 0.93)
    trim = material("Carved cornice and dome ribs", (0.51, 0.39, 0.21), 0.84)
    roof_stone = material("Flat limestone roof", (0.34, 0.26, 0.15), 0.91)
    red_dome = material("Maltese terracotta-red dome", (0.34, 0.08, 0.04), 0.82)
    dial_mat = material("Cathedral clock dial", (0.56, 0.52, 0.45), 0.78)
    bronze = material("Aged bronze bells and crosses", (0.16, 0.20, 0.15), 0.58, 0.40)
    void = material("Unlit doorway and belfry recess", (0.055, 0.050, 0.045), 0.96, double_sided=True)

    _build_facade_and_towers(mesh, lod, stone, stone_dark, trim, dial_mat, bronze, void)
    _build_body_and_red_dome(mesh, lod, stone, stone_dark, trim, roof_stone, red_dome, bronze, void)


if __name__ == "__main__":
    export("mdina-st-pauls-cathedral", SIZE, build, grade=(-29.12, 9.22))
