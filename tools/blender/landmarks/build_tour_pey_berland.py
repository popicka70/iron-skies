"""Tour Pey-Berland, the detached Flamboyant Gothic bell tower of Bordeaux.

way/79978925 in the pinned France extract (building=yes, monument=yes,
name "Tour Pey Berland", OSM height=66, wikidata Q954262).  Built 1440-c.1500;
66 m to the 1863 statue of Notre-Dame d'Aquitaine.  It is a separate OSM
object and a separate landmark entry from the cathedral so either asset can
fall back to its own recipe.

Frame: model_placement's oriented-envelope frame (origin = envelope centre,
+X bearing 351.24 deg towards the north).  The mapped ring is 13.28 x 13.33 m
including the corner buttresses; the square shaft is 10.6 m.  The model is the
tower alone: a square shaft with four corner buttresses, a round stair turret
on the south-east corner, the belfry stage with tall louvres, a cornice, an
octagonal spire with four corner pinnacles, and the statue/finial to 66 m.
Footings 3 m below grade.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (13.282, 13.326)
BASE = -3.0
SHAFT = 10.6
BUTTRESS = 13.2
BELFRY_TOP = 50.0
CORNICE = 52.0
SPIRE_TOP = 64.0
APEX = 66.0
STAGE = 40.0



def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def cone(m, cx, cy, z, r, h, mat, sides=8, phase=0.0):
    ring = [(cx + r * math.cos(phase + math.tau * i / sides),
             cy + r * math.sin(phase + math.tau * i / sides)) for i in range(sides)]
    m.add([(x, y, z) for x, y in ring] + [(cx, cy, z + h)],
          [(i, (i + 1) % sides, sides) for i in range(sides)]
          + [tuple(reversed(range(sides)))], mat)


def panel(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, depth=0.10):
    plan = [(cx + ux * s * w / 2 + nx * e * depth,
             cy + uy * s * w / 2 + ny * e * depth)
            for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.add([(x, y, z) for x, y in plan] + [(x, y, z + h) for x, y in plan],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mat)


def build(mesh, lod):
    stone = material("Pey-Berland limestone", (.68, .64, .55), .92)
    dress = material("Pey-Berland dressings", (.78, .74, .65), .90)
    slate = material("Pey-Berland spire", (.30, .31, .34), .82)
    void = material("Pey-Berland louvres", (.055, .06, .065), .98,
                    double_sided=True)
    m = mesh

    # A dark stone plinth fills the mapped 13.3 m ring below grade; the
    # terrain hides it in game and it keeps the plan check honest.
    plinth = material("Pey-Berland plinth", (.32, .30, .26), .97)
    box(m, -13.2 / 2, -13.2 / 2, 13.2 / 2, 13.2 / 2, BASE, -0.10, plinth)

    # Square shaft and the four corner buttresses.
    box(m, -SHAFT / 2, -SHAFT / 2, SHAFT / 2, SHAFT / 2, BASE, BELFRY_TOP,
        stone)
    for sx in (-1, 1):
        for sy in (-1, 1):
            x = sx * (BUTTRESS / 2 - .65)
            y = sy * (BUTTRESS / 2 - .65)
            box(m, x - .65, y - .65, x + .65, y + .65, BASE, STAGE, stone)
            # a set-back upper buttress stage
            if lod < 2:
                box(m, x - .5, y - .5, x + .5, y + .5, STAGE, BELFRY_TOP - 2.0,
                    stone)
    # Round stair turret on the south-east corner.
    tx, ty, tr = SHAFT / 2 - .2, -SHAFT / 2 + .2, 1.7
    n = (12, 8, 6)[lod]
    ring = [(tx + tr * math.cos(math.tau * i / n),
             ty + tr * math.sin(math.tau * i / n)) for i in range(n)]
    m.add([(x, y, BASE) for x, y in ring] + [(x, y, STAGE + 4.0) for x, y in ring],
          [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
          + [tuple(range(n)), tuple(range(n, 2 * n))], stone)
    cone(m, tx, ty, STAGE + 4.0, tr, 4.0, stone, n, math.pi / n)
    # String courses on the shaft.
    if lod < 2:
        for z in (10.0, 24.0, 36.0, STAGE):
            box(m, -SHAFT / 2 - .12, -SHAFT / 2 - .12,
                SHAFT / 2 + .12, SHAFT / 2 + .12, z, z + .45, dress)
    # Base portal on the west (the -X face) and a niche above it.
    if lod < 2:
        panel(m, -SHAFT / 2 - .06, 0, 0, 1, -1, 0, 0.3, 3.4, 5.6, void)
        for s in (-1, 1):
            panel(m, -SHAFT / 2 - .06, s * 2.7, 0, 1, -1, 0, 0.3, 1.0, 3.6, void)
    # Tall shaft windows on the four faces (the photo's Flamboyant lancets).
    if lod < 2:
        for face in range(4):
            if face == 0:
                px, py, ux, uy, nx, ny = 0, -SHAFT / 2 - .04, 1, 0, 0, -1
            elif face == 1:
                px, py, ux, uy, nx, ny = 0, SHAFT / 2 + .04, 1, 0, 0, 1
            elif face == 2:
                px, py, ux, uy, nx, ny = -SHAFT / 2 - .04, 0, 0, 1, -1, 0
            else:
                px, py, ux, uy, nx, ny = SHAFT / 2 + .04, 0, 0, 1, 1, 0
            for s in (-2.0, 2.0):
                panel(m, px + ux * s, py + uy * s, ux, uy, nx, ny, 24.0, 1.7,
                      9.0, void)
                if lod == 0:
                    # a stone sill and a small pointed head
                    panel(m, px + ux * s, py + uy * s, ux, uy, nx, ny, 23.4,
                          2.3, .5, dress, depth=.08)

    # Belfry stage: set back slightly, tall two-light louvres on four faces.
    box(m, -SHAFT / 2 + .55, -SHAFT / 2 + .55, SHAFT / 2 - .55,
        SHAFT / 2 - .55, BELFRY_TOP, CORNICE, stone)
    for face in range(4):
        if face == 0:
            px, py, ux, uy, nx, ny = 0, -SHAFT / 2 + .55, 1, 0, 0, -1
        elif face == 1:
            px, py, ux, uy, nx, ny = 0, SHAFT / 2 - .55, 1, 0, 0, 1
        elif face == 2:
            px, py, ux, uy, nx, ny = -SHAFT / 2 + .55, 0, 0, 1, -1, 0
        else:
            px, py, ux, uy, nx, ny = SHAFT / 2 - .55, 0, 0, 1, 1, 0
        for s in (-1.35, 1.35):
            panel(m, px + ux * s, py + uy * s, ux, uy, nx, ny,
                  BELFRY_TOP + 1.4, 2.0, 7.0, void)
        if lod == 0:
            # blind tracery between the two lights
            panel(m, px, py, ux, uy, nx, ny, BELFRY_TOP + .8, .5, 8.0, dress,
                  depth=.06)
    # Cornice and balustrade.
    box(m, -BUTTRESS / 2, -BUTTRESS / 2, BUTTRESS / 2, BUTTRESS / 2,
        CORNICE - .7, CORNICE, dress)
    if lod == 0:
        for sx in (-1, 1):
            for sy in (-1, 1):
                x = sx * (BUTTRESS / 2 - .45)
                y = sy * (BUTTRESS / 2 - .45)
                box(m, x - .45, y - .45, x + .45, y + .45, CORNICE, CORNICE + 1.0,
                    dress)
                cone(m, x, y, CORNICE + 1.0, .45, 2.2, slate, 4, math.pi / 4)
    # Octagonal spire and the statue/finial.
    cone(m, 0, 0, CORNICE, 4.8, SPIRE_TOP - CORNICE, stone, 8, math.pi / 8)
    if lod == 0:
        for i in range(8):
            a = math.tau * i / 8 + math.pi / 8
            m.beam((4.8 * math.cos(a), 4.8 * math.sin(a), CORNICE + .2),
                   (.12 * math.cos(a), .12 * math.sin(a), SPIRE_TOP - .2),
                   .18, dress)
        # four corner pinnacles around the spire base
        for i in range(4):
            a = math.tau * i / 4 + math.pi / 4
            x, y = 4.0 * math.cos(a), 4.0 * math.sin(a)
            box(m, x - .5, y - .5, x + .5, y + .5, CORNICE, CORNICE + 1.2, dress)
            cone(m, x, y, CORNICE + 1.2, .5, 2.6, stone, 4, math.pi / 4)
    box(m, -.16, -.16, .16, .16, SPIRE_TOP, APEX - 2.0, dress)
    # A simple gilded figure: a tapered body and a cross.
    box(m, -.55, -.18, .55, .18, APEX - 2.3, APEX - 1.8, dress)
    box(m, -.18, -.18, .18, .18, APEX - 1.8, APEX, dress)


if __name__ == "__main__":
    export("tour-pey-berland", SIZE, build)
