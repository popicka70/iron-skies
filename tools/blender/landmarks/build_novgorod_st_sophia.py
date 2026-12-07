"""St Sophia Cathedral, Novgorod — January 1944, damaged.

The eleventh-century five-domed cathedral (1045-50) in the Detinets.  Occupied
Novgorod was liberated on 20 January 1944: the central cupola was destroyed and
its gilding stripped, another cupola was wrecked, the gilded roof was stolen,
the cross was taken to Spain and the walls were hit (Novgorod museum; the 1944
city commission report; ru.wikipedia).  The model shows the standing white-
plastered body with the central drum open to the sky, one side dome reduced to
a drum stump, the remaining three cupolas in weathered lead, and the roof
broken over the north aisle.  Conservation began in 1944 but the cathedral was
only restored to its pre-war form by 1947.

Anchor: way/27275126 (building=cathedral, Q303756).  The mapped ring is a
simple 42.194 x 35.570 m quadrilateral; the body, narthex and three apses fill
it.  Oriented envelope bearing 6.0060 deg; H0 = 33.4 m MSL.  The gilded central
dome is NOT shown: it is the documented 1944 loss.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (42.194, 35.570)
BASE = -7.0


def box(m, x0, x1, y0, y1, z0, z1, mat):
    m.prism([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)],
            [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], mat)


def drum(m, x, y, z, r, h, mat, lod, *, open_top=False):
    sides = (20, 14, 8)[lod]
    section(m, x, y, [(z, r), (z+h, r)], mat, sides)
    if not open_top:
        section(m, x, y, [(z+h, r), (z+h+0.4, r*1.08)], mat, sides)


def cupola(m, x, y, z, r, h, mat, lod):
    sides = (20, 14, 8)[lod]
    section(m, x, y, [(z, r), (z+h*0.35, r*0.94), (z+h*0.72, r*0.62),
                      (z+h, r*0.16)], mat, sides)


def build(mesh, lod):
    plaster = material("Weathered white plaster", (0.62, 0.60, 0.55), 0.92)
    plaster_dark = material("Exposed brick and damp patches", (0.24, 0.145, 0.10), 0.94)
    lead = material("Weathered lead cupolas", (0.20, 0.21, 0.215), 0.8, 0.08)
    roof = material("Dark weathered roof", (0.055, 0.06, 0.055), 0.84)
    dark = material("Dark windows and open drum", (0.02, 0.022, 0.024), 0.98,
                    double_sided=True)
    m = mesh

    # Main body, west narthex and three eastern apses fill the mapped ring.
    box(m, -20.0, 20.0, -16.5, 16.5, BASE, 16.0, plaster)
    box(m, -21.0, -20.0, -12.0, 12.0, BASE, 13.0, plaster)
    for k in (-1, 0, 1):
        section(m, 20.2, k*8.0, [(BASE, 4.2), (12.0, 4.0)], plaster, (16, 10, 6)[lod])
    # Low roof, with the north aisle roof broken open.
    m.prism([(-20.0, -16.5, 16.0), (20.0, -16.5, 16.0), (20.0, 16.5, 16.0), (-20.0, 16.5, 16.0)],
            [(-20.0, -10.0, 18.4), (20.0, -10.0, 18.4), (20.0, 10.0, 18.4), (-20.0, 10.0, 18.4)],
            roof)
    m.prism([(-20.0, -10.0, 18.4), (20.0, -10.0, 18.4), (20.0, 10.0, 18.4), (-20.0, 10.0, 18.4)],
            [(-20.0, 0.0, 20.6), (20.0, 0.0, 20.6)], roof)
    # Broken north-west roof bay: leave the wall top exposed.
    box(m, -8.0, 4.0, -16.1, -10.0, 15.8, 16.1, plaster_dark)

    # Central drum, its cupola destroyed: open rim with a broken edge.
    drum(m, 2.0, 0.0, 18.8, 4.6, 8.0, plaster, lod, open_top=True)
    for i in range(8):
        a = math.tau*i/8
        m.block(2.0+4.4*math.cos(a), 4.4*math.sin(a), 26.4, 1.2, 1.2,
                0.6 + (0.6 if i % 3 == 0 else 0.0), plaster_dark)
    # Four side drums; the north-east one is a stump with no cupola.
    side = [(-7.0, 7.5, True), (-7.0, -7.5, False), (9.0, 7.5, False), (9.0, -7.5, True)]
    for sx, sy, broken in side:
        drum(m, sx, sy, 18.0, 2.8, 4.5, plaster, lod, open_top=broken)
        if not broken:
            cupola(m, sx, sy, 22.5, 2.85, 5.2, lead, lod)

    # Windows: tall narrow openings on the south and west faces (near LOD).
    if lod == 0:
        for x in range(-16, 16, 5):
            box(m, x-0.9, x+0.9, -16.62, -16.42, 4.0, 11.0, dark)
            box(m, x-0.9, x+0.9, 16.42, 16.62, 4.0, 11.0, dark)
        for y in range(-10, 11, 6):
            box(m, -20.12, -19.92, y-0.9, y+0.9, 4.0, 11.0, dark)


if __name__ == "__main__":
    export("novgorod-st-sophia", SIZE, build, grade=(0.0, 0.0))
