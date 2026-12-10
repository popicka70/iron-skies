"""Basilique Notre-Dame de Fourviere, Lyon — the standing 1944 basilica.

way/29179429 in the pinned France extract (amenity=place_of_worship,
building=church, heritage=2, wikidata Q1516).  The Romano-Byzantine basilica
by Pierre Bossan was built 1872-1896 on the Fourviere hill: 86 m long and
35 m wide with four main towers, a gilded Virgin on the bell tower, an apse
and a mosaic interior (en.wikipedia infobox; fr.wikipedia).  The OSM ring's
oriented envelope is 75.67 x 31.95 m and maps the church body with its tower
bays, not the parvis; the authored model is the church within that ring.

Frame: model_placement's oriented-envelope frame (origin = envelope centre,
+X bearing 90.73 deg towards the east/apse; +Y is the north side).  The west
front is the -X end with the four-column portico; the five-sided apse is the
+X end.  The four octagonal corner towers stand at the nave corners.

Ground: the 30 m tile set samples 284.4-296.0 m over the ring (11.6 m of
relief on the hill crest), so the landmark opts into ground_fit = max_skirt;
the model footings reach -10 m.  Colours are an interpretation of the white
"pierre du Midi" limestone and dark slate/lead roofs; no third-party art is
embedded.

Wave 43T (model-only): pale Lyon limestone is capped at 0.428 linear RGB
(dressings 0.428, slate 0.18-0.21), the ring now carries a stepped granite
terrace podium with retaining walls and a west stair, the four octagonal
corner towers gain crenellated galleries under ribbed slate spires with
gilded finials, the west front is a sculpted entrance portico with an
entablature and triangular pediment over a stepped arcade, the nave and
clerestory bays are deep recessed arched windows between stepped buttresses,
and the eastern apse carries an arcade gallery of engaged columns, a cornice
and a ribbed faceted lead roof.  No footprint, placement or silhouette datum
changes.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from concave_cap import prism_ring
from gothic import face
from landmark_mesh import export, material

SIZE = (75.67, 31.948)
BASE = -10.0

OFF_E, OFF_N = 2.665, -2.484
_A = math.radians(90 - 90.7326)
OX = OFF_E * math.cos(_A) + OFF_N * math.sin(_A)
OY = -OFF_E * math.sin(_A) + OFF_N * math.cos(_A)

NAVE_X0, NAVE_X1 = -32.0, 30.0
OUTER = 10.5
EAVE = 24.0
RIDGE = 35.0
TOWER_TOP = 40.0
TOWER_ROOF = 48.0
FRONT = -34.0
APSE_X = 36.0
PODIUM = 0.55

RING = [
    (15.9, -12.0), (15.9, -10.8), (17.9, -8.5), (22.0, -8.5),
    (24.4, -9.9), (27.0, -10.6), (27.0, -11.4), (28.5, -11.4),
    (28.5, -10.7), (33.8, -8.9), (34.3, -9.6), (35.7, -8.7),
    (35.1, -8.0), (38.3, -3.6), (39.1, -3.9), (39.3, -3.7),
    (40.1, -4.1), (40.4, -2.9), (38.6, -2.1), (38.5, 3.6),
    (40.5, 4.2), (40.0, 5.2), (39.2, 5.1), (39.1, 5.3),
    (38.3, 5.0), (35.1, 9.5), (35.5, 10.1), (34.3, 10.9),
    (33.8, 10.3), (28.6, 12.0), (28.5, 12.9), (27.0, 12.9),
    (26.9, 12.0), (24.4, 11.3), (22.6, 9.8), (18.7, 9.6),
    (15.9, 11.4), (15.8, 13.5), (11.5, 13.5), (11.5, 11.5),
    (1.2, 11.5), (1.2, 13.5), (-3.7, 13.5), (-3.7, 11.5),
    (-14.1, 11.5), (-14.1, 13.5), (-19.0, 13.5), (-19.0, 11.6),
    (-29.4, 11.6), (-29.5, 13.3), (-31.4, 13.3), (-33.3, 13.2),
    (-35.0, 10.2), (-35.1, -8.6), (-33.8, -11.9), (-29.3, -11.9),
    (-29.3, -9.9), (-19.1, -9.9), (-19.0, -11.8), (-15.5, -11.9),
    (-14.8, -15.2), (-14.2, -16.4), (-13.1, -17.3), (-11.3, -18.3),
    (-7.0, -18.4), (-4.4, -15.9), (-3.3, -14.6), (-2.8, -13.5),
    (-2.3, -11.9), (1.2, -11.9), (1.2, -9.9), (11.5, -9.9),
    (11.5, -12.0),
]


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


def gable_y(m, x0, x1, y0, y1, z_eave, z_ridge, mat):
    xm = (x0 + x1) / 2
    m.add([(x0, y0, z_eave), (x1, y0, z_eave), (xm, y0, z_ridge),
           (x0, y1, z_eave), (x1, y1, z_eave), (xm, y1, z_ridge)],
          [(0, 1, 2), (4, 3, 5), (0, 2, 5, 3), (2, 1, 4, 5)], mat)


def octagon(m, cx, cy, z0, z1, r, mat, sides=8, phase=math.pi / 8):
    lo = [(cx + r * math.cos(phase + math.tau * i / sides),
           cy + r * math.sin(phase + math.tau * i / sides), z0)
          for i in range(sides)]
    hi = [(x, y, z1) for x, y, _ in lo]
    m.prism(lo, hi, mat)


def spire(m, cx, cy, z, r, h, mat, sides=8, phase=math.pi / 8):
    ring = [(cx + r * math.cos(phase + math.tau * i / sides),
             cy + r * math.sin(phase + math.tau * i / sides)) for i in range(sides)]
    m.add([(x, y, z) for x, y in ring] + [(cx, cy, z + h)],
          [(i, (i + 1) % sides, sides) for i in range(sides)]
          + [tuple(reversed(range(sides)))], mat)


def ellipse_spire(m, cx, cy, z, rx, ry, h, mat, sides=8, phase=math.pi / 8):
    ring = [(cx + rx * math.cos(phase + math.tau * i / sides),
             cy + ry * math.sin(phase + math.tau * i / sides)) for i in range(sides)]
    m.add([(x, y, z) for x, y in ring] + [(cx, cy, z + h)],
          [(i, (i + 1) % sides, sides) for i in range(sides)]
          + [tuple(reversed(range(sides)))], mat)


def panel(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, depth=0.10):
    plan = [(cx + ux * s * w / 2 + nx * e * depth,
             cy + uy * s * w / 2 + ny * e * depth)
            for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.add([(x, y, z) for x, y in plan] + [(x, y, z + h) for x, y in plan],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mat)


def dentils(m, x0, x1, y, z, depth, stone, *, step=0.7, sy=1):
    """Small projecting dentil blocks along a horizontal eave course."""
    n = max(1, int((x1 - x0) / step))
    w = (x1 - x0) / n
    for k in range(n):
        cx = x0 + w * (k + 0.5)
        box(m, cx - w * 0.22, y, cx + w * 0.22, y + sy * depth,
            z, z + 0.34, stone)


def wall_box(m, f, u0, u1, v0, v1, p0, p1, mat):
    lo = [f(u0, v0, p0), f(u1, v0, p0), f(u1, v1, p0), f(u0, v1, p0)]
    hi = [f(u0, v0, p1), f(u1, v0, p1), f(u1, v1, p1), f(u0, v1, p1)]
    m.prism(lo, hi, mat)


def reveal_window(m, f, u, z0, w, h, glass, stone, lod, *, depth=.24, jw=.17,
                  segs=4, sill=True, arch=True, keystone=True):
    """Deep arched/rectangular opening: pane, jambs, sill, arch ring and key."""
    r = w / 2
    spring = h - r if arch else h
    if arch:
        n = segs if lod == 0 else 3
        prof = [(-r, 0.0), (r, 0.0), (r, spring)]
        prof += [(r * math.cos(math.pi * i / n),
                  spring + r * math.sin(math.pi * i / n)) for i in range(1, n)]
        prof.append((-r, spring))
    else:
        prof = [(-r, 0.0), (r, 0.0), (r, h), (-r, h)]
    m.add([f(u + a, z0 + b, .055) for a, b in prof],
          [tuple(range(len(prof)))], glass)
    if lod >= 2:
        return
    for s in (-1.0, 1.0):
        uu = s * (r + jw / 2)
        wall_box(m, f, u + uu - jw / 2, u + uu + jw / 2, z0, z0 + spring + .02,
                 -.06, depth, stone)
    if sill:
        wall_box(m, f, u - r - jw, u + r + jw, z0 - .16, z0 + .02,
                 -.06, depth * .92, stone)
    if arch:
        n = segs if lod == 0 else 2
        for i in range(n):
            a0 = math.pi * i / n
            a1 = math.pi * (i + 1) / n
            m.beam(f(u + r * math.cos(a0), z0 + spring + r * math.sin(a0),
                     depth * .70),
                   f(u + r * math.cos(a1), z0 + spring + r * math.sin(a1),
                     depth * .70), .18, stone)
        if keystone:
            wall_box(m, f, u - jw * .55, u + jw * .55,
                     z0 + spring + r - jw * .3, z0 + spring + r + jw * .9,
                     -.06, depth + .06, stone)
    else:
        wall_box(m, f, u - r - jw, u + r + jw, z0 + h, z0 + h + jw,
                 -.06, depth * .92, stone)


def arch(m, cx, cy, ux, uy, nx, ny, z, w, h, glass, stone, lod, *, depth=.1):
    r = w / 2
    n = (8, 5, 3)[lod]
    profile = [(-r, z), (r, z), (r, z + h - r)]
    profile += [(r * math.cos(math.pi * i / n),
                 z + h - r + r * math.sin(math.pi * i / n))
                for i in range(1, n)]
    profile += [(-r, z + h - r)]
    m.add([(cx + ux * u + nx * depth, cy + uy * u + ny * depth, v)
           for u, v in profile], [tuple(range(len(profile)))], glass)
    for a, b in zip(profile, profile[1:] + profile[:1]):
        m.beam((cx + ux * a[0] + nx * (depth + .05),
                cy + uy * a[0] + ny * (depth + .05), a[1]),
               (cx + ux * b[0] + nx * (depth + .05),
                cy + uy * b[0] + ny * (depth + .05), b[1]), .20, stone)


def rose(m, cx, cy, ux, uy, nx, ny, z, r, glass, stone, lod):
    n = (20, 12, 8)[lod]
    m.add([(cx + ux * r * math.cos(math.tau * i / n) + nx * .07,
            cy + uy * r * math.cos(math.tau * i / n) + ny * .07,
            z + r * math.sin(math.tau * i / n)) for i in range(n)],
          [tuple(range(n))], glass)
    for i in range(n):
        a = math.tau * i / n
        b = math.tau * (i + 1) / n
        m.beam((cx + ux * r * math.cos(a) + nx * .11,
                cy + uy * r * math.cos(a) + ny * .11, z + r * math.sin(a)),
               (cx + ux * r * math.cos(b) + nx * .11,
                cy + uy * r * math.cos(b) + ny * .11, z + r * math.sin(b)),
               .24, stone)


def tower(m, c, cx, cy, lod):
    """Octagonal corner tower: shaft, crenellated gallery, ribbed slate spire."""
    stone, dress, roof, glass, gold = c.stone, c.dress, c.roof, c.glass, c.gold
    octagon(m, cx, cy, BASE, TOWER_TOP, 4.2, stone)
    # Plinth and string courses, each proud of the shaft.
    octagon(m, cx, cy, BASE, PODIUM + .9, 4.45, dress)
    for z in (12.0, 20.0, 28.5):
        octagon(m, cx, cy, z, z + .40, 4.36, dress)
    octagon(m, cx, cy, TOWER_TOP - .8, TOWER_TOP, 4.62, dress)
    # Belfry stage: arched openings on the four cardinal faces with reveals.
    if lod < 2:
        for i in range(8):
            a = math.pi / 8 + math.tau * i / 8
            nx, ny = math.cos(a), math.sin(a)
            f = face(cx + 4.16 * nx, cy + 4.16 * ny, 0.0, nx, ny)
            reveal_window(m, f, 0.0, TOWER_TOP - 12.0, 1.9, 7.4, glass, dress,
                          lod, depth=.26, jw=.15, segs=4 if lod == 0 else 3)
            if lod == 0:
                for k in range(4):
                    zz = TOWER_TOP - 10.2 + k * 1.15
                    wall_box(m, f, -0.85, 0.85, zz, zz + .14, .12, .22, dress)
    # Machicolated gallery and crenellated parapet.
    for i in range(8 if lod == 0 else 4):
        a = math.tau * i / (8 if lod == 0 else 4) + math.pi / 8
        dx, dy = math.cos(a), math.sin(a)
        box(m, cx + 4.32 * dx - .34, cy + 4.32 * dy - .34,
            cx + 4.32 * dx + .34, cy + 4.32 * dy + .34,
            33.9, 35.3, dress)
    octagon(m, cx, cy, 35.3, 36.15, 4.62, stone)
    ring = [(cx + 4.42 * math.cos(math.pi / 8 + math.tau * i / 8),
             cy + 4.42 * math.sin(math.pi / 8 + math.tau * i / 8))
            for i in range(8)]
    for i in range(8):
        (ax, ay), (bx, by) = ring[i], ring[(i + 1) % 8]
        mx, my = (ax + bx) / 2, (ay + by) / 2
        ux, uy = (bx - ax) / math.hypot(bx - ax, by - ay), \
                 (by - ay) / math.hypot(bx - ax, by - ay)
        nx, ny = ux * 0 + (mx - cx) / 4.42, (my - cy) / 4.42
        # merlons under their own coping
        panel(m, mx, my, ux, uy, nx, ny, 36.15, 1.45, 1.05, dress, .28)
        box(m, mx + ux * .62 - .30, my + uy * .62 - .30,
            mx + ux * .62 + .30, my + uy * .62 + .30, 37.2, 37.5, dress)
    # Ribbed octagonal slate spire with eight ribs and a gilded finial.
    spire(m, cx, cy, TOWER_TOP, 4.35, TOWER_ROOF - TOWER_TOP, roof, 8,
          math.pi / 8)
    if lod < 2:
        for i in range(8):
            a = math.pi / 8 + math.tau * i / 8
            px = cx + 4.30 * math.cos(a) * .72
            py = cy + 4.30 * math.sin(a) * .72
            m.beam((cx + 4.28 * math.cos(a), cy + 4.28 * math.sin(a),
                    TOWER_TOP + .10), (px, py, TOWER_ROOF - 3.4), .12, roof)
    if lod == 0:
        for i in range(4):
            a = math.tau * i / 4 + math.pi / 4
            px, py = cx + 3.55 * math.cos(a), cy + 3.55 * math.sin(a)
            box(m, px - .42, py - .42, px + .42, py + .42,
                TOWER_TOP - 1.2, TOWER_TOP + 1.5, dress)
    box(m, cx - .08, cy - .08, cx + .08, cy + .08, TOWER_ROOF - 1.1,
        TOWER_ROOF, gold)
    box(m, cx - .50, cy - .06, cx + .50, cy + .06, TOWER_ROOF - .62,
        TOWER_ROOF - .44, gold)


def apse(m, lod, c):
    """Seven-bay Romano-Byzantine apse with an arcade gallery and lead roof."""
    stone, dress, lead, glass, gold = (c.stone, c.dress, c.lead, c.glass,
                                       c.gold)
    apse_rx, apse_ry = 5.0, 6.9
    bays = 7
    ring = []
    for i in range(bays):
        a = -math.pi / 2 + math.pi * i / 6
        ring.append((APSE_X - 2.0 + apse_rx * math.cos(a),
                     apse_ry * math.sin(a)))
    m.prism([(x, y, PODIUM) for x, y in ring],
            [(x, y, 18.0) for x, y in ring], stone)
    # Plinth band.
    out_ring = [(APSE_X - 2.0 + (x - (APSE_X - 2.0)) * 1.02, y * 1.02)
                for x, y in ring]
    m.prism([(x, y, PODIUM) for x, y in out_ring],
            [(x, y, PODIUM + 1.2) for x, y in out_ring], dress)
    # Arcade gallery: one recessed round-headed bay per facet, an archivolt and
    # engaged columns on the joints.
    for i in range(bays - 1):
        (x0, y0), (x1, y1) = ring[i], ring[i + 1]
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        tx, ty = x1 - x0, y1 - y0
        ln = math.hypot(tx, ty)
        tx, ty = tx / ln, ty / ln
        nx, ny = ty, -tx          # outward normal for a CCW apse ring
        f = face(mx, my, 0.0, nx, ny)
        reveal_window(m, f, 0.0, 6.6, min(2.5, ln * .60), 7.6, glass, dress,
                      lod, depth=.26, jw=.18, segs=4 if lod == 0 else 3)
        # carved eaves cornice band, proud of the wall
        c0 = (x0 + nx * .16, y0 + ny * .16)
        c1 = (x1 + nx * .16, y1 + ny * .16)
        m.add([(x0, y0, 22.2), (x1, y1, 22.2), (c1[0], c1[1], 22.2),
               (c0[0], c0[1], 22.2), (x0, y0, 22.9), (x1, y1, 22.9),
               (c1[0], c1[1], 22.9), (c0[0], c0[1], 22.9)],
              [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
               (4, 5, 6, 7)], dress)
    # Engaged columns on the facet joints, base to capital.
    for i in range(bays):
        px, py = ring[i]
        r = 0.30
        octagon(m, px, py, 5.3, 16.6, r, dress, 8, math.pi / 8)
        box(m, px - r * 1.6, py - r * 1.6, px + r * 1.6, py + r * 1.6,
            4.9, 5.6, dress)
        box(m, px - r * 1.6, py - r * 1.6, px + r * 1.6, py + r * 1.6,
            16.6, 17.3, dress)
    # Upper clerestory stage with small arched windows.
    upper = [(APSE_X - 2.0 + (x - (APSE_X - 2.0)) * .88, y * .88)
             for x, y in ring]
    m.prism([(x, y, 18.0) for x, y in upper],
            [(x, y, EAVE - 1.5) for x, y in upper], stone)
    if lod < 2:
        for i in range(bays - 1):
            (x0, y0), (x1, y1) = upper[i], upper[i + 1]
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            tx, ty = x1 - x0, y1 - y0
            ln = math.hypot(tx, ty)
            tx, ty = tx / ln, ty / ln
            nx, ny = ty, -tx
            f = face(mx, my, 0.0, nx, ny)
            reveal_window(m, f, 0.0, 18.7, min(1.7, ln * .52), 3.1, glass,
                          dress, lod, depth=.22, jw=.13, segs=3, sill=False,
                          keystone=False)
    # Ribbed faceted lead roof.
    ellipse_spire(m, APSE_X - 2.0, 0.0, EAVE - 1.5, apse_rx + .04,
                  apse_ry + .04, 30.2 - (EAVE - 1.5), lead, 7, -math.pi / 2)
    if lod < 2:
        for i in range(7):
            a = -math.pi / 2 + math.tau * i / 7
            box(m, APSE_X - 2.0 + 0.95 * math.cos(a) - .10,
                0.95 * math.sin(a) - .10,
                APSE_X - 2.0 + 0.95 * math.cos(a) + .10,
                0.95 * math.sin(a) + .10, 29.3, 30.3, gold)


def west_front(m, lod, c):
    """Sculpted entrance portico, pediment arcade, rose and triple portal."""
    stone, dress, roof, glass, gold = (c.stone, c.dress, c.roof, c.glass,
                                       c.gold)
    # Front block, its west gable wall and the gable roof behind it.
    box(m, FRONT, -OUTER, FRONT + 2.2, OUTER, PODIUM, 29.8, stone)
    m.add([(FRONT - .02, -OUTER - .3, 29.8), (FRONT - .02, OUTER + .3, 29.8),
           (FRONT - .02, 0.0, RIDGE)], [(0, 1, 2)], stone)
    gable_x(m, FRONT + .08, FRONT + 2.5, -OUTER - .3, OUTER + .3, 29.8, RIDGE,
            roof)
    # Raking cornice up the gable and the cross at its apex.
    m.beam((FRONT - .34, -OUTER - .3, 29.9), (FRONT - .34, 0.0, RIDGE),
           .30, dress)
    m.beam((FRONT - .34, OUTER + .3, 29.9), (FRONT - .34, 0.0, RIDGE),
           .30, dress)
    # Corner buttresses and string courses across the front.
    for sy in (-1, 1):
        box(m, FRONT - .35, sy * (OUTER - .5), FRONT + .2, sy * (OUTER + .55),
            PODIUM, 24.0, dress)
        box(m, FRONT - .45, sy * (OUTER - .5), FRONT + .2, sy * (OUTER + .65),
            8.2, 8.75, dress)
    for z in (8.2, 17.6):
        box(m, FRONT - .22, -OUTER + .1, FRONT + .2, OUTER - .1, z, z + .42,
            dress)
    # Stepped entrance stair, its cheeks and the granite threshold.
    for k in range(6):
        x0 = FRONT - .30 - .60 * k
        top = 1.55 - .24 * k
        box(m, x0 - .60, -9.6, x0 + .04, 9.6, BASE + .30, top + .14,
            c.dress if k % 2 else c.podium)
    for sy in (-1, 1):
        box(m, FRONT - 2.7, sy * 9.9, FRONT + .2, sy * (9.9 + .65),
            .30, 1.55, c.podium)
        box(m, FRONT - 2.7, sy * 9.9, FRONT + .2, sy * (9.9 + .75),
            1.55, 1.75, dress)
    # Four-column entrance portico on the stylobate, with entablature.
    if lod < 2:
        for cy in (-7.5, -2.6, 2.6, 7.5):
            octagon(m, FRONT - .55, cy, 1.70, 12.6, .78, dress, 10 if lod == 0 else 8)
            box(m, FRONT - 1.45, cy - .95, FRONT + .35, cy + .95, 1.70, 2.10,
                dress)
            box(m, FRONT - 1.45, cy - .98, FRONT + .35, cy + .98, 12.6, 13.1,
                dress)
        box(m, FRONT - 1.55, -8.8, FRONT + .35, 8.8, 13.1, 14.6, dress)
        # Pediment over the portico.
        prof = [(FRONT - 1.55, -9.0, 14.6), (FRONT - 1.55, 9.0, 14.6),
                (FRONT - 1.55, 0.0, 18.1)]
        m.prism([(x, y, z) for x, y, z in prof],
                [(x + .5, y, z) for x, y, z in prof], stone)
        m.beam((FRONT - 1.55, -9.0, 14.6), (FRONT - 1.55, 0.0, 18.1),
               .34, dress)
        m.beam((FRONT - 1.55, 9.0, 14.6), (FRONT - 1.55, 0.0, 18.1),
               .34, dress)
        m.beam((FRONT - 1.55, -9.4, 14.55), (FRONT - 1.55, 9.4, 14.55),
               .30, dress)
        # Tympanum relief: three shallow carved masses.
        for u in (-3.4, 0.0, 3.4):
            box(m, FRONT - 1.62, u - .55, FRONT - 1.55, u + .55, 14.9,
                16.4, dress)
    # Portal and flanking arches in deep reveals, with blind arcading beside.
    if lod < 2:
        f = face(FRONT, 0.0, 0.0, -1.0, 0.0)
        for u in (-10.0, -8.2, 8.2, 10.0):
            arch(m, FRONT - .05, u, 0, 1, -1, 0, 2.0, 1.3, 4.6, glass, dress,
                 lod, depth=.05)
        for cy, w, h in ((0.0, 3.6, 6.4), (-6.6, 2.6, 4.8), (6.6, 2.6, 4.8)):
            reveal_window(m, f, -cy, 1.2, w, h, glass, dress, lod,
                          depth=.34, jw=.22, segs=4)
        rose(m, FRONT - .05, 0, 0, 1, -1, 0, 23.6, 4.4, glass, dress, lod)
        # Blind pediment arcade across the gable field.
        for u in (-8.6, -4.4, 4.4, 8.6):
            arch(m, FRONT - .05, u, 0, 1, -1, 0, 25.9, 2.4, 3.4, glass, dress,
                 lod, depth=.05)
    if lod == 0:
        # Raking cornice on the west gable and a small cross finial.
        m.beam((FRONT - .30, -OUTER - .3, 29.8), (FRONT - .30, 0.0, RIDGE),
               .26, dress)
        m.beam((FRONT - .30, OUTER + .3, 29.8), (FRONT - .30, 0.0, RIDGE),
               .26, dress)
        box(m, FRONT - .38, -.10, FRONT - .22, .10, RIDGE + .3, RIDGE + 2.0,
            gold)


def build(mesh, lod):
    class Palette:
        pass

    c = Palette()
    # Pale Lyon "pierre du Midi" limestone 0.428 linear, carved dressings
    # 0.428, dark slate 0.18-0.21 and patinated gilt 0.42.
    c.stone = material("Fourviere limestone", (.400, .372, .312), .93)
    c.dress = material("Carved limestone dressings", (.428, .400, .338), .89)
    c.podium = material("Terrace retaining stone", (.300, .282, .248), .96)
    c.roof = material("Dark slate", (.180, .190, .212), .86)
    c.lead = material("Apse lead", (.272, .286, .300), .74)
    c.glass = material("Mosaic and glazing", (.048, .052, .058), .94,
                       double_sided=True)
    c.gold = material("Gilded accents", (.420, .330, .120), .40, .20)
    m = mesh

    # --- Hillside terrace podium and its retaining walls --------------------
    prism_ring(m, RING, BASE, 0.20, c.podium)
    prism_ring(m, [(x * .995, y * .995) for x, y in RING], 0.20, PODIUM,
               c.podium)
    # Cornice around the podium top, following the ring.
    rim = [(x * .995, y * .995) for x, y in RING]
    for i in range(len(rim)):
        (ax, ay), (bx, by) = rim[i - 1], rim[i]
        ln = math.hypot(bx - ax, by - ay)
        m.beam((ax, ay, PODIUM + .04), (bx, by, PODIUM + .04), .30, c.dress,
               depth=.42)
    if lod < 2:
        # Battered retaining buttresses along the ring's long faces.
        for x in (-24.0, -12.0, 0.0, 12.0, 24.0):
            for yy, sgn in ((-11.9, -1), (11.9, 1)):
                box(m, x - 1.1, yy, x + 1.1, yy + sgn * 1.5, BASE, .95,
                    c.podium)
                box(m, x - 1.25, yy, x + 1.25, yy + sgn * 1.7, .95, PODIUM,
                    c.dress)

    # --- Main vessel, aisles and the long slate roof ------------------------
    box(m, NAVE_X0, -6.5, NAVE_X1, 6.5, PODIUM, EAVE, c.stone)
    for sy in (-1, 1):
        box(m, NAVE_X0, sy * 6.5, NAVE_X1, sy * OUTER, PODIUM, EAVE - 4.0,
            c.stone)
        box(m, NAVE_X0 + .5, sy * 9.0, NAVE_X1 - .5, sy * 10.8,
            EAVE - 4.4, EAVE - 3.6, c.roof)
    gable_x(m, NAVE_X0, NAVE_X1, -OUTER, OUTER, EAVE, RIDGE, c.roof)
    box(m, NAVE_X0 - .2, -OUTER - .2, NAVE_X1 + .2, OUTER + .2, 0.0, 1.2,
        c.dress)
    if lod == 0:
        # Standing seams and ridge cresting on the slate.
        for x in range(-31, 30, 3):
            m.beam((x, -OUTER, EAVE), (x, 0, RIDGE), .10, c.dress)
            m.beam((x, OUTER, EAVE), (x, 0, RIDGE), .10, c.dress)
        for x in range(-31, 30, 2):
            box(m, x - .09, -.09, x + .09, .09, RIDGE, RIDGE + .85, c.lead)
            box(m, x - .16, -.16, x + .16, .16, RIDGE + .85, RIDGE + 1.05,
                c.gold)
        box(m, NAVE_X0 + .5, -.40, NAVE_X1 - .5, .40, RIDGE + .42,
            RIDGE + .58, c.lead)
        for sy in (-1, 1):
            box(m, NAVE_X0 - .2, sy * OUTER, NAVE_X1 + .2,
                sy * (OUTER + .10), 23.45, 24.0, c.dress)
            dentils(m, NAVE_X0, NAVE_X1, sy * (OUTER + .02), 23.05, .10,
                    c.dress, step=1.1, sy=sy)

    # --- Nave bays: stepped buttresses and deep arched windows ---------------
    if lod < 2:
        for x in range(-30, 29, 5):
            for sy in (-1, 1):
                # stepped buttress between the bays
                box(m, x - .55, sy * (OUTER - .1), x + .55,
                    sy * (OUTER + 1.35), PODIUM, 9.0, c.dress)
                box(m, x - .45, sy * (OUTER - .1), x + .45,
                    sy * (OUTER + 1.15), 9.0, 15.5, c.dress)
                box(m, x - .48, sy * (OUTER - .1), x + .48,
                    sy * (OUTER + 1.45), 9.6, 10.1, c.dress)
                # aisle window
                fi = face(x + 2.5, sy * OUTER, 0.0, 0, sy)
                reveal_window(m, fi, 0.0, 3.2, 1.8, 5.4, c.glass, c.dress, lod,
                              depth=.26, jw=.16, segs=4 if lod == 0 else 3)
                # clerestory window above the aisle roof
                fc = face(x + 2.5, sy * 6.5, 0.0, 0, sy)
                reveal_window(m, fc, 0.0, 17.4, 1.5, 4.4, c.glass, c.dress,
                              lod, depth=.24, jw=.15,
                              segs=4 if lod == 0 else 3, keystone=False)

    # --- Gabled transept pediments fill the mapped transept bays ------------
    for x0, x1 in ((11.6, 15.7), (-3.6, 1.1)):
        for sy in (-1, 1):
            y_in, y_out = sy * OUTER, sy * (13.1 if sy > 0 else 11.4)
            box(m, x0, min(y_in, y_out), x1, max(y_in, y_out), PODIUM, 23.4,
                c.stone)
            m.add([(x0 if sy > 0 else x1, y_out, 23.4),
                   (x1 if sy > 0 else x0, y_out, 23.4),
                   ((x0 + x1) / 2, y_out, 29.4)],
                  [(0, 1, 2)], c.stone)
            m.add([(x0, y_in, 23.4), (x0, y_out, 23.4),
                   ((x0 + x1) / 2, y_out, 29.4),
                   ((x0 + x1) / 2, y_in, 29.4)],
                  [(0, 3, 2, 1)], c.roof)
            m.add([(x1, y_in, 23.4), (x1, y_out, 23.4),
                   ((x0 + x1) / 2, y_out, 29.4),
                   ((x0 + x1) / 2, y_in, 29.4)],
                  [(0, 1, 2, 3)], c.roof)
            if lod < 2:
                f = face((x0 + x1) / 2, y_out + .04 * sy, 0.0, 0, sy)
                reveal_window(m, f, 0.0, 24.0, 2.4, 4.0, c.glass, c.dress,
                              lod, depth=.24, jw=.16, segs=4 if lod == 0 else 3)
            if lod == 0:
                for a, b in (((x0, y_out, 23.4), ((x0 + x1) / 2, y_out, 29.4)),
                             ((x1, y_out, 23.4), ((x0 + x1) / 2, y_out, 29.4))):
                    m.beam(a, b, .22, c.dress)
                box(m, (x0 + x1) / 2 - .07, y_out - .07,
                    (x0 + x1) / 2 + .07, y_out + .07, 29.4, 30.6, c.gold)

    # --- Roofscape: hipped dormer vents and ridge cresting -----------------
    for x in (-24.0, -16.0, -8.0, 0.0, 8.0, 16.0, 24.0):
        for sy in (-1, 1):
            yb = sy * 6.8
            yf = sy * 8.3
            box(m, x - .80, min(yb, yf), x + .80, max(yb, yf), 25.4, 28.4,
                c.stone)
            box(m, x - .55, yf - .06, x + .55, yf + .06, 26.4, 27.9,
                c.glass if lod < 2 else c.stone)
            if lod < 2:
                box(m, x - .92, min(yb, yf) - .04, x + .92,
                    max(yb, yf) + .04, 28.4, 28.65, c.dress)
                gable_y(m, x - .95, x + .95, min(yb, yf), max(yb, yf),
                        28.4, 29.5, c.roof)

    # --- Four octagonal crenellated corner towers ---------------------------
    for cx in (-30.0, 30.0):
        for cy in (-7.5, 7.5):
            tower(m, c, cx, cy, lod)

    # --- Semicircular eastern apse arcade gallery ---------------------------
    apse(m, lod, c)

    # --- Sculpted west entrance portico and pediment arcade -----------------
    west_front(m, lod, c)

    # --- Low central lantern over the crossing -----------------------------
    octagon(m, 0.0, 0.0, RIDGE - 1.5, RIDGE + 3.0, 2.6, c.stone)
    spire(m, 0.0, 0.0, RIDGE + 3.0, 2.2, 5.0, c.lead, 8, math.pi / 8)
    if lod == 0:
        for i in range(8):
            a = math.pi / 8 + math.tau * i / 8
            m.beam((2.55 * math.cos(a), 2.55 * math.sin(a), RIDGE - 1.4),
                   (2.15 * math.cos(a), 2.15 * math.sin(a), RIDGE + 2.9),
                   .12, c.dress)
        box(m, -.12, -.12, .12, .12, RIDGE + 7.8, RIDGE + 9.6, c.gold)
        box(m, -.7, -.10, .7, .10, RIDGE + 8.9, RIDGE + 9.1, c.gold)

    m.verts = [(x - OX, y - OY, z) for x, y, z in m.verts]


if __name__ == "__main__":
    export("fourviere", SIZE, build, grade=(FRONT - OX, -OY))
