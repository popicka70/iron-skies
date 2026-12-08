"""Tour Pey-Berland, the detached Flamboyant Gothic bell tower of Bordeaux.

way/79978925 in the pinned France extract (building=yes, monument=yes,
name "Tour Pey Berland", OSM height=66, wikidata Q954262).  Built 1440-c.1500;
66 m to the 1863 statue of Notre-Dame d'Aquitaine.  It is a separate OSM
object and a separate landmark entry from the cathedral so either asset can
fall back to its own recipe.

Frame: model_placement's oriented-envelope frame (origin = envelope centre,
+X bearing 351.24 deg towards the north).  The mapped ring is 13.28 x 13.33 m
including the corner buttresses; the square shaft is 10.6 m.  The model is the
tower alone: a stepped Aquitaine-limestone plinth, a square shaft ringed by
three weathering stages of corner buttress, three tiers of blind Flamboyant
lancets, a tall belfry stage with paired traceried louvres, a pierced parapet
gallery with four crocketed corner pinnacles, an eight-ribbed crocketed
octagonal spire and the gilded crowned Notre-Dame d'Aquitaine finial to 66 m.
Footings 6 m below grade.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face, lancet, pinnacle
from landmark_mesh import export, material

SIZE = (13.282, 13.326)
BASE = -6.0
SHAFT = 10.6
BUTTRESS = 13.2
STAGE = 40.0
SHAFT_TOP = 44.0
BELFRY_TOP = 54.0
CORNICE = 54.6
SPIRE_TOP = 64.0
APEX = 66.0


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


def _window(m, f, u, z, w, h, glass, stone, lod, lights=1, out=0.0):
    g = lambda v, t, p: f(u + v, z + t, p + out)
    lancet(m, g, w, h, glass, stone, lod, lights=lights)


def _hood(m, f, u, z, w, mat):
    """A small projecting triangular dripmould above a lancet head."""
    apex = z + w * 0.34
    m.beam(f(u - w * 0.62, z, .22), f(u, apex, .28), .15, mat)
    m.beam(f(u, apex, .28), f(u + w * 0.62, z, .22), .15, mat)


def _weathering(m, cx, cy, w, z0, z1, mat):
    m.block(cx, cy, z0, w, w, z1 - z0 - .38, mat)
    m.block(cx, cy, z1 - .38, w, w, .38, mat, top=(w * .70, w * .70))


def build(mesh, lod):
    stone = material("Pey-Berland limestone", (.60, .56, .48), .92)
    dress = material("Pey-Berland dressings", (.70, .66, .57), .90)
    plinth = material("Pey-Berland plinth", (.34, .31, .27), .96)
    slate = material("Pey-Berland spire", (.28, .29, .32), .82)
    void = material("Pey-Berland louvres", (.050, .054, .060), .98,
                    double_sided=True)
    gold = material("Notre-Dame d'Aquitaine gilding", (.78, .60, .16), .30,
                    metallic=0.82)
    m = mesh

    # Solid stepped plinth below grade (terrain hides the lower steps), with a
    # moulded base course where the shaft leaves the ground.
    box(m, -BUTTRESS / 2, -BUTTRESS / 2, BUTTRESS / 2, BUTTRESS / 2,
        BASE, -3.6, plinth)
    box(m, -6.42, -6.42, 6.42, 6.42, -3.6, -1.75, plinth)
    box(m, -6.24, -6.24, 6.24, 6.24, -1.75, -0.20, plinth)
    box(m, -6.05, -6.05, 6.05, 6.05, -0.20, 1.45, stone)
    box(m, -5.95, -5.95, 5.95, 5.95, 1.45, 1.85, dress)

    # Square shaft.
    box(m, -SHAFT / 2, -SHAFT / 2, SHAFT / 2, SHAFT / 2, BASE, SHAFT_TOP,
        stone)

    # Four corner buttresses in three set-back weathering stages, each capped by
    # a steep gablet and a crocketed pinnacle.
    for sx in (-1, 1):
        for sy in (-1, 1):
            x = sx * (BUTTRESS / 2 - .65)
            y = sy * (BUTTRESS / 2 - .65)
            _weathering(m, x, y, 1.30, BASE, 14.0, stone)
            _weathering(m, x, y, 1.13, 14.0, 27.0, stone)
            _weathering(m, x, y, 0.96, 27.0, STAGE, stone)
            box(m, x - .50, y - .50, x + .50, y + .50, STAGE, STAGE + 1.30,
                dress)
            if lod < 2:
                pinnacle(m, x, y, STAGE + 1.30, 1.0, 4.2, dress, lod)

    # Moulded string courses.
    for z in (3.0, 12.0, 25.5, 38.5, 43.55):
        box(m, -5.48, -5.48, 5.48, 5.48, z, z + .42, dress)

    # Round stair turret on the south-east corner, now inside the mapped ring.
    tx, ty, tr = 5.0, -5.0, 1.60
    n = (12, 8, 6)[lod]
    ring = [(tx + tr * math.cos(math.tau * i / n),
             ty + tr * math.sin(math.tau * i / n)) for i in range(n)]
    m.add([(x, y, BASE) for x, y in ring] + [(x, y, STAGE + 2.0) for x, y in ring],
          [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
          + [tuple(range(n)), tuple(range(n, 2 * n))], stone)
    cone(m, tx, ty, STAGE + 2.0, tr, 4.2, slate, n, math.pi / n)
    if lod == 0:
        box(m, tx - .10, ty - .10, tx + .10, ty + .10, STAGE + 6.2,
            STAGE + 6.9, dress)

    # Three tiers of recessed blind Flamboyant lancets on all four shaft faces.
    if lod < 2:
        for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            f = face(nx * SHAFT / 2, ny * SHAFT / 2, 0, nx, ny)
            tiers = ((14.6, 8.4, 1.8), (27.1, 8.0, 1.7)) if nx < 0 else \
                    ((4.4, 6.4, 1.6), (14.6, 8.4, 1.8), (27.1, 8.0, 1.7))
            for z, h, w in tiers:
                for u in (-1.90, 1.90):
                    _window(m, f, u, z, w, h, void, dress, lod, lights=2)
                    if lod == 0:
                        _hood(m, f, u, z + h, w + .25, dress)

    # Deep portal with nested orders and a niche above, on the west (-X) face.
    if lod < 2:
        f = face(-SHAFT / 2, 0, 0, -1, 0)
        _window(m, f, 0, .45, 4.2, 6.6, dress, dress, lod, lights=1)
        _window(m, f, 0, .55, 3.2, 5.7, void, dress, lod, lights=1, out=.18)
        if lod == 0:
            _hood(m, f, 0, 7.1, 4.6, dress)
            _window(m, f, 0, 8.6, 1.25, 2.5, void, dress, lod, lights=1)
            m.beam(f(0, 8.5, .18), f(-1.1, 9.1, .18), .14, dress)
            m.beam(f(0, 8.5, .18), f(1.1, 9.1, .18), .14, dress)
            # A small carved figure in the niche.
            m.beam(f(0, 8.8, .30), f(0, 10.5, .30), .42, dress, sides=6,
                   end_width=.26)

    # Tall belfry stage with paired louvred lights under pointed archivolts.
    box(m, -4.75, -4.75, 4.75, 4.75, SHAFT_TOP, BELFRY_TOP, stone)
    for z in (SHAFT_TOP + .1, BELFRY_TOP - .55):
        box(m, -4.95, -4.95, 4.95, 4.95, z, z + .45, dress)
    for nx, ny in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        f = face(nx * 4.75, ny * 4.75, 0, nx, ny)
        for u in (-1.55, 1.55):
            if lod < 2:
                _window(m, f, u, SHAFT_TOP + .7, 2.7, 8.9, dress, dress, lod,
                        lights=1)
                _window(m, f, u, SHAFT_TOP + .9, 2.05, 8.35, void, dress, lod,
                        lights=1, out=.18)
                if lod == 0:
                    _hood(m, f, u, SHAFT_TOP + 9.35, 2.5, dress)
        # central pier between the paired lights
        if ny:
            box(m, -.30, ny * 4.75 - .14, .30, ny * 4.75 + .14,
                SHAFT_TOP + .35, BELFRY_TOP - .60, dress)
        else:
            box(m, nx * 4.75 - .14, -.30, nx * 4.75 + .14, .30,
                SHAFT_TOP + .35, BELFRY_TOP - .60, dress)

    # Projecting cornice, pierced parapet gallery and four crocketed pinnacles.
    box(m, -5.15, -5.15, 5.15, 5.15, BELFRY_TOP - .55, CORNICE, dress)
    if lod == 0:
        for nx, ny in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            for k in range(1, 7):
                u = -4.6 + 9.2 * k / 7.0
                x = nx * 4.85 - ny * u
                y = ny * 4.85 + nx * u
                box(m, x - .16, y - .16, x + .16, y + .16, CORNICE,
                    CORNICE + 1.05, dress)
        box(m, -5.02, -5.02, 5.02, 5.02, CORNICE + 1.0, CORNICE + 1.18, dress)
    for sx in (-1, 1):
        for sy in (-1, 1):
            if lod < 2:
                pinnacle(m, sx * 4.78, sy * 4.78, CORNICE, 1.0, 4.7, dress, lod)

    # Eight-ribbed octagonal spire with crockets and four gabled lucarnes.
    cone(m, 0, 0, CORNICE, 4.60, SPIRE_TOP - CORNICE, stone, 8, math.pi / 8)
    if lod < 2:
        for i in range(8):
            a = math.tau * i / 8 + math.pi / 8
            m.beam((4.55 * math.cos(a), 4.55 * math.sin(a), CORNICE + .1),
                   (.30 * math.cos(a), .30 * math.sin(a), SPIRE_TOP - .35),
                   .17, dress)
        if lod == 0:
            for i in range(4):
                a = math.tau * i / 4 + math.pi / 4
                ca, sa = math.cos(a), math.sin(a)
                # crockets on the four diagonal ribs
                for k in range(1, 7):
                    t = k / 7.5
                    r = 4.55 + (.30 - 4.55) * t
                    z = CORNICE + .1 + (SPIRE_TOP - .45 - CORNICE) * t
                    m.beam((r * ca, r * sa, z),
                           ((r + .28) * ca, (r + .28) * sa, z + .36),
                           .13, dress, sides=5, end_width=.05)
                # a small gabled lucarne near the spire base
                lz = CORNICE + 1.0
                lr = 4.05
                box(m, lr * ca - .32, lr * sa - .32, lr * ca + .32,
                    lr * sa + .32, lz, lz + 1.5, dress)
                cone(m, lr * ca, lr * sa, lz + 1.5, .40, .9, slate, 4,
                     math.pi / 4)

    # Gilded crowned Notre-Dame d'Aquitaine finial to the unchanged 66 m apex.
    box(m, -.34, -.34, .34, .34, SPIRE_TOP - .30, SPIRE_TOP + .45, dress)
    if lod < 2:
        m.beam((0, 0, SPIRE_TOP + .40), (0, 0, APEX - .55), .56, gold, sides=8,
               end_width=.30)
        # crown, head and mantle
        box(m, -.26, -.26, .26, .26, APEX - .62, APEX - .30, gold)
        for k in range(5):
            a = math.tau * k / 5
            m.beam((.22 * math.cos(a), .22 * math.sin(a), APEX - .40),
                   (.30 * math.cos(a), .30 * math.sin(a), APEX - .12),
                   .10, gold, sides=4, end_width=.03)
        # child held on the left arm and the crowning cross
        m.beam((-.30, 0, APEX - .95), (-.62, 0, APEX - .62), .22, gold,
               sides=5, end_width=.12)
    else:
        box(m, -.25, -.25, .25, .25, SPIRE_TOP + .40, APEX - .55, gold)
    m.beam((0, 0, APEX - .18), (0, 0, APEX), .09, gold, sides=4)
    m.beam((-.18, 0, APEX - .06), (.18, 0, APEX - .06), .08, gold, sides=4)


if __name__ == "__main__":
    export("tour-pey-berland", SIZE, build)
