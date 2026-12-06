"""Helsinki Cathedral / Tuomiokirkko (spec 0010 R29, Finland batch).

Carl Ludvig Engel's neoclassical cathedral on Senate Square, completed 1852
(after Engel's death the four small domes and details were altered by Ernst
Lohrmann; Wikipedia infobox: completed 1852, architect Engel, later Lohrmann).
OSM way/1542850662 in the pinned Finland extract: a 63.2 x 62.7 m oriented
envelope, 2,712 m2 Greek-cross footprint (26.5 m arms), height tag 59 m from
the square; the model apex is 43.5 m above the terrace top because the model
seats on the terrace grade and the ~10 m granite terrace down to the square
is context, not the landmark (see precincts).

Massing from the photographs (CC0 Daderot front and dome views, CC BY 2.0
Lascar side view, CC BY 4.0 city-museum aerial): Greek cross body with
hipped copper roofs, a six-column Corinthian portico with pediment on the
west (square) facade, four square corner towers at the crossing corners each
crowned by a cornice, balustrade and small verdigris dome, a tall round
drum with pilasters, arched window band and a west clock, and the big
verdigris dome with gilded orb and cross. Twelve zinc apostle statues line
the roofline (read from the front photographs; placed 1849).

1944 state: unchanged since completion (the building survived the war; the
aerial photo c. 1930s and every later photograph show the same silhouette).
Ground: the terrace grade is taken as the model z=0; the granite plinth runs
7 m below it so the building never floats where the sampled terrain dips.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch4_masonry import Masonry
from gothic import face
from landmark_mesh import export, material
from london_common import clock_face
from masonry import column, dome, figure, pediment, section

SIZE = (63.2, 62.7)     # the ring's oriented envelope (model_placement)
BASE = -7.0             # granite plinth footings below the terrace grade
CX, CY = 1.0, 0.0       # crossing (dome) centre in the envelope frame

# way/1542850662 idealised Greek cross in the ring's oriented-envelope frame
# (origin = envelope centre, +X towards the east arm, bearing 62.8 deg);
# arm edges taken from the ring itself (the arms are slightly off-centre).
CROSS = [(-30.6, -13.3), (-12.8, -13.3), (-12.8, -31.35), (14.1, -31.35),
         (14.1, -13.3), (32.55, -13.3), (32.55, 13.3), (14.1, 13.3),
         (14.1, 31.35), (-12.8, 31.35), (-12.8, 13.3), (-30.6, 13.3)]

# Corner-tower centres read from the ring's notched corners.
TOWERS = [(18.3, -17.6), (18.3, 17.6), (-18.3, 17.6), (-18.3, -17.6)]

EAVE = 12.6             # main wall cornice
ROOF_PEAK = 16.4        # arm roof ridges
DRUM_TOP = 27.0
DOME_APEX = 39.7        # verdigris dome sphere top
CROSS_TOP = 43.5        # gilded cross finial


def cross_prism(m, z0, z1, mat):
    ring = [(x, y, z0) for x, y in CROSS]
    top = [(x, y, z1) for x, y in CROSS]
    m.prism(ring, top, mat)


def small_dome(m, x, y, z, r, height, mat, lod):
    """Lean verdigris cap for the corner towers (the shared dome() shell is
    48-sided and far too heavy five times over)."""
    n = (7, 5, 3)[lod]
    ring = [(z + height*math.sin(t), max(.05, r*math.cos(t)**.9))
            for t in (math.pi*i/(2*n) for i in range(n))]
    ring.append((z + height, .05))
    section(m, x, y, ring, mat, (14, 10, 6)[lod])


def corner_tower(m, lod, c, x, y):
    """Square tower, cornice, balustrade and small verdigris dome."""
    m.block(x, y, 0.0, 9.6, 9.6, 17.6, c.wall)
    if lod < 2:
        for dx in (-4.8, 4.8):
            for dy in (-4.8, 4.8):
                m.block(x+dx, y+dy, 0.0, .9, .9, 17.6, c.trim)
        f = face(x, y+4.9, 0, 0, 1)
        c.arch(f, 0.0, 9.5, 1.5, 3.4, pane=c.dark)
    m.block(x, y, 17.6, 10.6, 10.6, 1.2, c.trim)
    m.block(x, y, 18.8, 9.9, 9.9, 1.0, c.trim)
    small_dome(m, x, y, 19.8, 4.5, 5.0, c.verdigris, lod)
    section(m, x, y, ((24.6, .30), (25.0, .72), (25.4, .30)), c.gold, 8)
    c.cross(x, y, 25.3, 2.2, c.gold)


def drum_and_dome(m, lod, c):
    """Round pilastered drum with window band, clock, dome, orb and cross."""
    sides = (16, 10, 6)[lod]
    c.round_stage(CX, CY, [(12.4, 10.6), (DRUM_TOP, 9.8)], c.wall, sides)
    if lod < 2:
        n = 12 if lod == 0 else 8
        for i in range(n):
            a = math.tau*i/n
            px = CX + math.cos(a)*10.0
            py = CY + math.sin(a)*10.0
            m.block(px, py, 13.0, .8, .8, 13.4, c.trim)
        for i in range(8):
            a = math.tau*i/8 + math.pi/8
            fi = face(CX + math.cos(a)*9.9, CY + math.sin(a)*9.9, 0,
                      math.cos(a), math.sin(a))
            c.window(fi, 0.0, 15.8, 2.8, 7.6, pane=c.dark)
    clock_face(m, (CX-9.9, CY, 24.0), (-1, 0, 0), 1.5,
               c.trim, c.dark, c.trim, lod)
    c.round_stage(CX, CY, [(DRUM_TOP - .6, 10.7), (DRUM_TOP + .8, 10.7)],
                  c.trim, sides)
    dome(m, CX, CY, DRUM_TOP + .8, 9.8, DOME_APEX - DRUM_TOP - .8,
         c.verdigris, c.trim, lod, ribs=12)
    section(m, CX, CY, ((DOME_APEX - .6, .32), (DOME_APEX + .1, .78),
                        (DOME_APEX + .8, .32)), c.gold, 8)
    c.cross(CX, CY, DOME_APEX + .6, CROSS_TOP - DOME_APEX - .6, c.gold)


def portico(m, lod, c):
    """Six-column Corinthian portico with pediment on the west facade."""
    xs = -31.7
    for i in range(6):
        y = -9.0 + i*3.6
        column(m, xs, y, .4, 10.6, .78, c.wall, c.trim, lod)
    m.block(xs, 0.0, 11.0, 2.4, 21.6, 1.6, c.trim)
    f = face(xs - 1.2, 0.0, 0, -1, 0)
    pediment(m, f, 10.8, 12.6, 3.8, c.wall, c.trim, depth=1.0)
    for i, u in enumerate((-10.2, 10.2)):
        figure(m, f, u, 12.7, 2.5, c.trim, lod, i, depth=.5)


def statues(m, lod, c):
    """Apostle figures along the roofline (twelve in total with the portico)."""
    spots = [((32.4, -9.0), (1, 0)), ((32.4, 9.0), (1, 0)),
             ((CX - 9.0, 31.1), (0, 1)), ((CX + 9.0, 31.1), (0, 1)),
             ((CX - 9.0, -31.2), (0, -1)), ((CX + 9.0, -31.2), (0, -1)),
             ((-21.0, 13.1), (0, 1)), ((-21.0, -13.1), (0, -1))]
    for i, ((x, y), (nx, ny)) in enumerate(spots):
        f = face(x, y, 0, nx, ny)
        figure(m, f, 0.0, 14.4, 2.6, c.trim, lod, i)


def facade_windows(m, lod, c):
    """Arched window rows on the arm walls, read from the side photos."""
    walls = [(face(-21.6, 13.3, 0, 0, 1), (-5.4, 0.0, 5.4)),
             (face(-21.6, -13.3, 0, 0, -1), (-5.4, 0.0, 5.4)),
             (face(32.6, 0.0, 0, 1, 0), (-7.0, 0.0, 7.0)),
             (face(CX, 31.3, 0, 0, 1), (-6.5, 0.0, 6.5)),
             (face(CX, -31.3, 0, 0, -1), (-6.5, 0.0, 6.5))]
    for f, us in walls:
        for u in us:
            c.window(f, u, 4.6, 2.4, 6.0, pane=c.dark)


def build(mesh, lod):
    c = Masonry(mesh, lod, stone=(.80, .79, .75), trim=(.88, .87, .84),
                roof=(.30, .46, .40), base=BASE)
    c.wall = material("Cathedral pale grey", (.80, .79, .75), .90)
    c.trim = material("Cathedral carved trim", (.88, .87, .84), .85)
    c.granite = material("Senate-square granite", (.47, .44, .40), .95)
    c.verdigris = material("Verdigris domes", (.34, .52, .45), .62, .15)
    c.roof = material("Copper arm roofs", (.30, .46, .40), .70, .12)
    c.gold = material("Gilded finials", (.80, .62, .22), .35, .85)

    cross_prism(mesh, BASE, .4, c.granite)          # plinth / footings
    cross_prism(mesh, .4, EAVE, c.wall)             # cross body
    cross_prism(mesh, EAVE, EAVE + .9, c.trim)      # cornice band
    cross_prism(mesh, EAVE + .9, EAVE + 1.9, c.trim)  # roofline balustrade
    c.gable(-30.6, -12.8, 0.0, 26.6, EAVE, ROOF_PEAK, hips=2.2)
    c.gable(14.1, 32.55, 0.0, 26.6, EAVE, ROOF_PEAK, hips=2.2)
    c.gable(13.3, 31.35, 0.65, 26.9, EAVE, ROOF_PEAK, hips=2.2, cross=True)
    c.gable(-31.35, -13.3, 0.65, 26.9, EAVE, ROOF_PEAK, hips=2.2, cross=True)
    for x, y in TOWERS:
        corner_tower(mesh, lod, c, x, y)
    drum_and_dome(mesh, lod, c)
    portico(mesh, lod, c)
    statues(mesh, lod, c)
    facade_windows(mesh, lod, c)


if __name__ == "__main__":
    export("helsinki-cathedral", SIZE, build)