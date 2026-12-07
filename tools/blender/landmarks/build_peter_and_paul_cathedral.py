"""Peter and Paul Cathedral, Peter and Paul Fortress, Leningrad — summer 1944.

Domenico Trezzini, 1712-1733; the 1857-58 metal spire by Konstantin Ton and
Dmitry Zhuravsky.  Model state: the spire's siege camouflage paint and the
angel's burlap cover were removed in 1944 (the gilding was not renewed until
1957, so the spire is weathered gold toned with ochre); the cathedral's
facades were not restored until 1952, so the walls are weathered and the
glazing is dark.

Anchor: relation/2594681 in the pinned 2026-12-04 north-western federal
district extract (building=yes, amenity=place_of_worship, Q736587), the
cathedral plus the Grand Ducal Burial Vault.  Oriented envelope 69.961 x
35.653 m, long edge bearing 34.7055 deg; +X runs west->east along the nave,
+Y is 90 deg left (towards the north bank of the Neva? — the fortress frame's
left).  Real dimensions: 61 m long, 27.5 m wide, 15 m to the cornice, 122.5 m
to the angel's cross (St Petersburg Encyclopaedia; spbmuzei.ru).  The mapped
ring widens to 30.4 m over the side chapels and carries the burial-vault annex
east of the cathedral; the model keeps the surveyed 61 m nave inside it.

The plan and colour check uses the public-domain Detroit Publishing
photochrome, 1896-97, Library of Congress (no known restrictions).  No image
is embedded or shipped.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (69.961, 35.653)
BASE = -8.0

# Ring in the model frame (model_placement envelope, origin = envelope centre).
# x -35.0..35.0, y -17.8..17.8; the nave body y -12.6..17.8.
BODY_W = 30.4
BODY_Y = 2.6
NAVE_W = 15.2


def box(m, x0, x1, y0, y1, z0, z1, mat, *, top=None):
    tx0, tx1, ty0, ty1 = top or (x0, x1, y0, y1)
    lo = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
    hi = [(tx0, ty0, z1), (tx1, ty0, z1), (tx1, ty1, z1), (tx0, ty1, z1)]
    m.prism(lo, hi, mat)


def gable(m, x0, x1, y0, y1, z, rise, mat):
    m.add([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z),
           (x0, (y0+y1)/2, z+rise), (x1, (y0+y1)/2, z+rise)],
          [(0, 1, 5, 4), (2, 3, 4, 5), (0, 3, 4), (2, 1, 5)], mat)


def hip_roof(m, x0, x1, y0, y1, z, rise, mat, *, hip=0.0):
    xm, ym = (x0+x1)/2, (y0+y1)/2
    base = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
    if hip:
        a = (xm, y0+hip, z+rise)
        b = (xm, y1-hip, z+rise)
        m.add([*base, a, b], [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5)], mat)
    else:
        a = (x0+hip, ym, z+rise)
        b = (x1-hip, ym, z+rise)
        m.add([*base, a, b], [(0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4)], mat)


def window(m, x, y, z, w, h, mat, *, face='y', depth=0.22):
    if face == 'y':
        box(m, x-w/2, x+w/2, y-depth/2, y+depth/2, z, z+h, mat)
    else:
        box(m, x-depth/2, x+depth/2, y-w/2, y+w/2, z, z+h, mat)


def build(mesh, lod):
    wall = material("Weathered Peter-Paul ochre", (0.55, 0.48, 0.34), 0.9)
    wall_dark = material("Weathered shaded wall", (0.47, 0.44, 0.37), 0.9)
    trim = material("White stone dressings", (0.70, 0.685, 0.63), 0.86)
    roof = material("Dark green-grey metal roof", (0.04, 0.05, 0.045), 0.78, 0.1)
    gold = material("Weathered gold spire (1944 ochre-toned)", (0.66, 0.47, 0.14), 0.34, 0.65)
    gold_dark = material("Dull gold crown", (0.48, 0.33, 0.09), 0.42, 0.5)
    dark = material("Dark glazing and openings", (0.025, 0.03, 0.035), 0.95, double_sided=True)
    stone = material("Granite plinth and footings", (0.30, 0.29, 0.27), 0.94)
    m = mesh

    y0, y1 = -12.6, 17.8
    # Plinth and nave body, west front at x=-30.7, east end at x=+26.0.
    box(m, -31.4, 26.6, y0-0.5, y1+0.5, BASE, 0.8, stone)
    box(m, -30.7, 26.0, y0, y1, 0.0, 15.0, wall)
    box(m, -30.9, 26.2, y0-0.25, y1+0.25, 14.4, 15.6, trim)
    # Cornice band and a low attic over the nave.
    box(m, -12.0, 26.0, y0+0.6, y1-0.6, 15.0, 16.4, wall_dark)

    # West portico (the narrow mapped protrusion x -35..-30.7).
    px0, px1 = -35.0, -30.7
    py0, py1 = -1.8, 5.9
    box(m, px0, px1, py0, py1, 0.0, 1.0, stone)
    box(m, px0, px1, py0, py1, 1.0, 11.0, wall)
    for i in range(6):
        cx = px0 + 0.55 + (px1-px0-1.1) * i / 5
        section(m, cx, py0+0.8, ((1.0, 0.62), (1.8, 0.55), (9.4, 0.46), (10.4, 0.60),
                                  (11.0, 0.72)), trim, 8)
    box(m, px0-0.3, px1, py0-0.3, py1+0.3, 10.7, 11.5, trim)
    m.add([(px0-0.4, py0-0.4, 11.5), (px0-0.4, py1+0.4, 11.5),
           (px0-0.4, (py0+py1)/2, 14.5)], [(0, 1, 2)], trim)

    # Main nave roof: gable from behind the tower to the east end.
    gable(m, -12.0, 26.0, y0+0.4, y1-0.4, 15.2, 5.0, roof)
    if lod == 0:
        # Ridge cresting, a thin dark line along the roof top.
        box(m, -12.0, 26.0, BODY_Y-0.12, BODY_Y+0.12, 19.9, 20.3, trim)

    # East burial-vault annex (mapped step at x=26.0..35.0).
    ax0, ax1 = 26.0, 35.0
    ay0, ay1 = -10.2, 12.85
    box(m, ax0, ax1, ay0, ay1, 0.0, 10.5, wall)
    box(m, ax0-0.15, ax1+0.15, ay0-0.15, ay1+0.15, 10.2, 10.9, trim)
    hip_roof(m, ax0+0.2, ax1-0.2, ay0+0.2, ay1-0.2, 10.9, 3.2, roof, hip=2.4)

    # Bell tower: three diminishing square stages on the west front, then the
    # octagonal drum, crown and 40 m spire.  Centre at x=-21.0, y=2.6.
    tx, ty = -21.0, 2.6
    box(m, tx-9.4, tx+9.4, ty-9.4, ty+9.4, 0.0, 25.0, wall)
    box(m, tx-9.6, tx+9.6, ty-9.6, ty+9.6, 24.4, 25.6, trim)
    box(m, tx-8.2, tx+8.2, ty-8.2, ty+8.2, 25.0, 39.0, wall)
    box(m, tx-8.4, tx+8.4, ty-8.4, ty+8.4, 38.4, 39.6, trim)
    box(m, tx-7.0, tx+7.0, ty-7.0, ty+7.0, 39.0, 52.0, wall)
    box(m, tx-7.2, tx+7.2, ty-7.2, ty+7.2, 51.4, 52.6, trim)
    # Corner volutes between the stages (the baroque S-scroll silhouette).
    for sx in (-1, 1):
        for sy in (-1, 1):
            cx, cy = tx + sx*8.2, ty + sy*8.2
            m.beam((cx, cy, 25.0), (tx + sx*7.0, ty + sy*7.0, 39.0), 1.4, trim, sides=5)
            cx, cy = tx + sx*7.0, ty + sy*7.0
            m.beam((cx, cy, 39.0), (tx + sx*5.6, ty + sy*5.6, 52.0), 1.2, trim, sides=5)
    # Stage windows: tall arched dark openings on all four faces.
    for i, z in enumerate((8.0, 29.0, 43.0)):
        half = (7.2, 6.2, 5.2)[i]
        w = (1.6, 1.5, 1.4)[i]
        h = (5.4, 5.0, 4.6)[i]
        for face, (fx, fy, fw) in enumerate(((tx, ty-half, w), (tx, ty+half, w),
                                             (tx-half, ty, w), (tx+half, ty, w))):
            if face < 2:
                window(m, fx, fy, z, fw, h, dark)
            else:
                window(m, fx, fy, z, fw, h, dark, face='x')
    # Octagonal drum with round windows.
    section(m, tx, ty, [(52.0, 6.4), (52.6, 6.6), (56.0, 6.6), (56.6, 6.3)], wall, 8, math.pi/8)
    if lod == 0:
        for i in range(8):
            a = math.pi/8 + i*math.tau/8
            wx, wy = tx + 6.62*math.cos(a), ty + 6.62*math.sin(a)
            window(m, wx, wy, 53.2, 1.1, 1.6, dark, face='x' if abs(math.sin(a)) < 0.7 else 'y')
    # Crown / gilded roof over the drum.
    section(m, tx, ty, [(56.4, 6.5), (60.0, 5.4), (63.5, 3.2), (66.0, 1.7)], gold_dark, 8, math.pi/8)
    # Octagonal needle spire: straight sides, 47 m from the crown to the ball.
    section(m, tx, ty, [(65.8, 2.05), (72.0, 1.75), (100.0, 0.62), (112.6, 0.30)],
            gold, 8, math.pi/8)
    # Ball, angel and cross (silhouette only; 3.2 m figure, 6.5 m cross).
    section(m, tx, ty, [(112.4, 0.34), (113.6, 0.62), (115.0, 0.30)], gold_dark, 8)
    m.beam((tx, ty, 115.0), (tx, ty, 118.6), 0.55, gold_dark, sides=6)
    m.beam((tx-0.9, ty, 117.2), (tx+0.9, ty, 117.2), 0.22, gold_dark, sides=5)
    m.beam((tx, ty, 118.6), (tx, ty, 122.5), 0.26, gold_dark, sides=5)

    # Chapel dome: octagonal drum and helmet dome on the eastern nave bay.
    dx, dy = 8.0, BODY_Y
    section(m, dx, dy, [(20.6, 4.1), (22.0, 4.3), (25.8, 4.3), (26.8, 4.0)], wall, 8, math.pi/8)
    if lod < 2:
        for i in range(8):
            a = math.pi/8 + i*math.tau/8
            wx, wy = dx + 4.32*math.cos(a), dy + 4.32*math.sin(a)
            window(m, wx, wy, 22.6, 0.9, 2.2, dark, face='x' if abs(math.sin(a)) < 0.7 else 'y')
    section(m, dx, dy, [(26.6, 4.1), (28.4, 3.5), (31.4, 1.7), (33.0, 0.5)], roof, 8, math.pi/8)
    section(m, dx, dy, [(32.8, 0.55), (34.4, 0.42), (36.4, 0.12)], gold_dark, 8)

    # Facade pilasters and window rows (near LOD).
    if lod == 0:
        for i in range(9):
            x = -8.0 + i * 3.8
            for yy in (y0+0.05, y1-0.05):
                box(m, x-0.45, x+0.45, yy-0.3, yy+0.3, 2.0, 14.2, trim)
            for yy in (y0+0.12, y1-0.12):
                window(m, x+1.9, yy, 4.2, 1.4, 4.4, dark)
                window(m, x+1.9, yy, 10.4, 1.2, 2.6, dark)
        for i in range(5):
            x = -28.0 + i * 4.2
            for yy in (y0+0.12, y1-0.12):
                window(m, x, yy, 6.0, 1.1, 3.2, dark)

    # The mapped west porch and side aisle steps keep the plan honest.
    box(m, -35.0, -34.6, py0-0.3, py1+0.3, 0.0, 0.7, stone)


if __name__ == "__main__":
    export("peter-and-paul-cathedral", SIZE, build, grade=(0.0, 0.0))
