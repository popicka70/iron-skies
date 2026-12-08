"""Fort de la Bastille, Grenoble — the 19th-century cliff fort in June 1944.

The fort occupies the glacial shoulder above Grenoble, 264 m above the Isère
and about 476-491 m MSL (fr.wikipedia "Bastille (Grenoble)"); the first
bastille of 1592 was replaced by the 19th-century fort (barracks 1827-1838,
powder magazine 1836), and the 1934 cable car reaches the upper station on the
plateau.  The OSM relation/6842208 ("Ouvrages militaires de la Bastille
(ensemble)", heritage=3) is a site relation of the mapped walls and the
Cavalier du Donjon; there is no closed fort polygon, so this landmark uses a
measured manual box over the upper plateau: 160 x 80 m at 50 deg, centre
45.198820, 5.724920 (the cable-car station and the cavalier are both inside).

Frame: the manual box's own frame (origin = box centre, +X bearing 50 deg
towards the north-east cavalier, +Y towards the south-east cliff).  The model
is the paved terrace, its retaining walls and ramparts, the Cavalier du
Donjon, the barracks, the powder magazine, the gatehouse and the 1934 cable-car
station.  The 30 m tile set samples about 435-489 m across the box, so the
landmark opts into max_skirt; the retaining wall is carried 60 m down so the
terrain hides the lower courses.

June 1944: the fort was a military establishment; the cable car (1934) was
running and its upper station stood.  No regime flags or insignia are modelled.
Colours are an interpretation of the grey limestone, dark roofs and the
paved terrace; no third-party art is embedded.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (160.0, 80.0)
LAT, LON, HEADING = 45.198820, 5.724920, 50.0


def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def gable_x(m, x0, x1, y0, y1, z_eave, z_ridge, mat):
    ym = (y0 + y1) / 2
    m.add([(x0, y0, z_eave), (x1, y0, z_eave), (x1, ym, z_ridge),
           (x0, ym, z_ridge), (x0, y1, z_eave), (x1, y1, z_eave)],
          [(0, 1, 2, 3), (3, 2, 5, 4), (0, 3, 4), (1, 2, 5)], mat)


def parapet(m, x0, y0, x1, y1, z0, z1, mat, lod):
    box(m, x0, y0, x1, y1, z0, z1, mat)
    if lod == 0:
        # merlons
        n = max(2, int((x1 - x0 + y1 - y0) / 6))
        for i in range(n):
            t = (i + .5) / n
            if x1 - x0 > y1 - y0:
                px = x0 + (x1 - x0) * t
                box(m, px - .8, y0 - .15, px + .8, y1 + .15, z1, z1 + .9,
                    mat)
            else:
                py = y0 + (y1 - y0) * t
                box(m, x0 - .15, py - .8, x1 + .15, py + .8, z1, z1 + .9,
                    mat)


def build(mesh, lod):
    stone = material("Bastille limestone", (.14, .13, .11), .94,
                     double_sided=True)
    dress = material("Cut stone", (.22, .20, .17), .90, double_sided=True)
    roof = material("Dark slate", (.19, .20, .22), .86, double_sided=True)
    dark = material("Openings", (.045, .045, .045), .97, double_sided=True)
    turf = material("Terrace paving", (.42, .40, .35), .96)
    metal = material("1934 station steel", (.34, .36, .38), .55, .30)
    m = mesh

    # Two paved tiers fill the manual box, so the plan check is honest.
    box(m, -80.0, -40.0, 80.0, 40.0, -9.0, -8.0, turf)
    box(m, -70.0, -32.0, 70.0, 32.0, -8.0, 0.0, turf)
    # Retaining wall / scarp around the lower terrace, carried down the cliff.
    for x0, y0, x1, y1 in ((-80.0, -40.0, 80.0, -38.5),
                           (-80.0, 38.5, 80.0, 40.0),
                           (-80.0, -40.0, -78.5, 40.0),
                           (78.5, -40.0, 80.0, 40.0)):
        box(m, x0, y0, x1, y1, -60.0, -7.6, stone)
        box(m, x0 - .2, y0 - .2, x1 + .2, y1 + .2, -8.0, -7.6, dress)
    # Upper-terrace retaining wall (the step between the two tiers).
    for x0, y0, x1, y1 in ((-70.0, -32.0, 70.0, -30.5),
                           (-70.0, 30.5, 70.0, 32.0),
                           (-70.0, -32.0, -68.5, 32.0),
                           (68.5, -32.0, 70.0, 32.0)):
        box(m, x0, y0, x1, y1, -8.0, 0.2, stone)
        box(m, x0 - .2, y0 - .2, x1 + .2, y1 + .2, 0.2, 0.6, dress)

    # Corner bastions break the rectangular curtain.
    for cx, cy in ((-77.0, -37.0), (-77.0, 37.0), (77.0, -37.0),
                   (77.0, 37.0)):
        n = 8
        ring = [(cx + 5.5 * math.cos(math.tau * i / n + math.pi / 8),
                 cy + 5.5 * math.sin(math.tau * i / n + math.pi / 8))
                for i in range(n)]
        m.prism([(x, y, -60.0) for x, y in ring],
                [(x, y, 8.0) for x, y in ring], stone)
        m.add([(x, y, 8.0) for x, y in ring] + [(cx, cy, 9.2)],
              [(i, (i + 1) % n, n) for i in range(n)], dress)

    # Rampart walk and parapet on the upper tier.
    parapet(m, -68.0, 27.0, 68.0, 30.0, 0.0, 4.5, stone, lod)
    parapet(m, -68.0, -30.0, 68.0, -27.0, 0.0, 4.5, stone, lod)
    parapet(m, -68.0, -27.0, -65.0, 27.0, 0.0, 4.5, stone, lod)
    parapet(m, 65.0, -27.0, 68.0, 27.0, 0.0, 4.5, stone, lod)

    # Cavalier du Donjon: a raised gun platform on the north-east crest.
    box(m, 18.0, -12.0, 46.0, 12.0, -2.0, 9.0, stone)
    box(m, 17.6, -12.4, 46.4, 12.4, 8.4, 9.2, dress)
    parapet(m, 18.5, 9.0, 45.5, 11.5, 9.2, 11.4, stone, lod)
    parapet(m, 18.5, -11.5, 45.5, -9.0, 9.2, 11.4, stone, lod)
    if lod < 2:
        for x in (22, 30, 38):
            for sy in (-1, 1):
                box(m, x - 1.4, sy * 12.0 - .4, x + 1.4, sy * 12.0 + .4,
                    3.0, 8.0, dark)
    # powder magazine on the cavalier
    box(m, 34.0, -6.0, 44.0, 4.0, 9.0, 13.0, stone)
    gable_x(m, 33.7, 44.3, -6.3, 4.3, 13.0, 15.0, roof)

    # Barracks range along the south rampart.
    box(m, -30.0, -32.0, 20.0, -20.0, -2.0, 8.0, stone)
    gable_x(m, -30.3, 20.3, -32.3, -19.7, 8.0, 12.0, roof)
    if lod < 2:
        for x in (-26, -18, -10, -2, 6, 14):
            box(m, x - 1.2, -32.2, x + 1.2, -31.8, 2.0, 6.6, dark)

    # 1934 cable-car upper station at the south-west end.
    box(m, -66.0, -14.0, -44.0, 14.0, 0.0, 7.0, stone)
    box(m, -66.4, -14.4, -43.6, 14.4, 7.0, 8.0, metal)
    box(m, -66.5, -14.5, -43.5, 14.5, 7.9, 8.2, roof)
    if lod < 2:
        for sy in (-1, 1):
            box(m, -66.2, sy * 14.0 - .3, -43.8, sy * 14.0 + .3, 2.0, 6.2,
                dark)
        box(m, -66.2, -10.0, -65.8, 10.0, 2.0, 6.2, dark)

    # Gatehouse and ramp at the south-west corner.
    box(m, -68.0, -20.0, -58.0, -8.0, 0.0, 9.0, stone)
    box(m, -68.4, -20.4, -57.6, -7.6, 8.4, 9.2, dress)
    if lod < 2:
        m.add([(-63.0, -8.1, 0.2), (-60.0, -8.1, 0.2), (-60.0, -8.1, 4.0),
               (-61.5, -8.1, 6.0), (-63.0, -8.1, 4.0)],
              [(0, 1, 2, 3, 4)], dark)

    # Terrace furniture: the belvedere parapet on the north-west crest and
    # a small powder magazine near the west wall.
    parapet(m, -60.0, 26.0, -30.0, 28.0, 0.0, 3.4, stone, lod)
    box(m, -58.0, -2.0, -48.0, 8.0, 0.0, 5.0, stone)
    gable_x(m, -58.3, -47.7, -2.3, 8.3, 5.0, 7.0, roof)

    if lod < 2:
        # casemate openings on the outer scarp face (visible above the cliff)
        for x in range(-66, 67, 9):
            for yy in (-40.12, 40.12):
                box(m, x - 1.6, yy - .12, x + 1.6, yy + .12, -14.0, -9.0,
                    dark)
        for y in range(-32, 33, 9):
            for xx in (-80.12, 80.12):
                box(m, xx - .12, y - 1.6, xx + .12, y + 1.6, -14.0, -9.0,
                    dark)


if __name__ == "__main__":
    export("bastille", SIZE, build)
