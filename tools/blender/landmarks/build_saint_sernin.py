"""Basilique Saint-Sernin de Toulouse, the standing Romanesque brick basilica.

way/260584755 in the pinned France extract (building=church,
amenity=place_of_worship, name "Basilique Saint-Sernin", wikidata Q1010268).
115 m long, 64 m across the transept, 21 m under the nave vault; the octagonal
five-tier crossing tower is 65 m (basilique-saint-sernin.fr; Wikipedia).
Built 1070-1300; the 1944 exterior is the standing Romanesque/Gothic form.

Frame: model_placement's oriented-envelope frame (origin = envelope centre,
+X bearing 55.72 deg towards the east/apse; +Y is the north side).  The mapped
ring is 110.29 x 62.76 m; the model is the five-nave basilica with the broad
transept, the polygonal chevet and the octagonal crossing tower.  Footings 3 m
below grade; the dark yard slab is hidden by the terrain and keeps the plan
check honest.  The brick is a warm orange-red, deliberately browner than the
Toulouse "ville rose" pink so it reads as brick under the in-game sun.

Round 15 (model-only polish, wave 25A): the plain octagonal slate pyramid is
replaced by an articulated spire (cornice parapet ring, eight corner pinnacle
spirelets, four dormer lucarnes, arris ribs, mid collar and a finial orb); the
flat grey nave roof becomes a ribbed Romanesque tile roof with transverse
ridge rolls, a crest and gabled dormers; the stepped buttress piers and
clerestory were deepened; and the chevet is rebuilt inside the mapped ring as
a two-stage ambulatory hemicycle with four radiating chapel niches, an axial
chapel and a ribbed half-cone apse roof.  The transept ends and west front gain
nested brick archivolts and deep rose mullions.  The 65.0 m apex, footprint,
heading and pivot are unchanged.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (110.285, 62.764)
BASE = -3.0
WEST = -55.14
EAST = 55.14
NAVE_X0, NAVE_X1 = -51.0, 28.0
TRAN_X0, TRAN_X1 = 28.0, 41.0
APSE_X = 54.5
OUTER = 17.0
AISLE_EAVE = 15.5
NAVE_EAVE = 24.0
NAVE_W = 12.0
RIDGE = 28.0
FACADE_TOP = 31.0
TOWER_APEX = 65.0

# The chevet is measured inside the mapped ring: a semicircular ambulatory
# centred at (37.5, 0) with r = 10.6 keeps the plan inside the ring's broad
# east flank, and the narrow axial chapel (r = 2.6) fills the ring's eastern
# tongue between x = 47 and x = 54.6 without projecting past it.
APSE_CX = 37.5
APSE_R = 10.6
APSE_TOP = 16.0
APSE_ROOF = 24.5
AXIAL_X1 = 54.6

RING = [
    (-55.14, 6.88), (-54.49, 11.34), (-53.43, 11.35), (-54.96, 16.9),
    (-53.58, 18.16), (6.94, 16.56), (8.07, 30.44), (15.34, 30.34),
    (15.36, 31.38), (32.27, 30.12), (35.43, 25.4), (32.3, 22.35),
    (32.31, 19.47), (35.5, 16.54), (32.34, 13.47), (32.37, 10.76),
    (35.31, 10.76), (36.31, 13.08), (38.59, 13.46), (40.36, 10.65),
    (46.67, 10.57), (48.64, 2.83), (54.17, 2.86), (55.13, .84),
    (54.29, -1.82), (48.57, -1.75), (47.18, -5.36), (48.06, -7.84),
    (46.46, -9.69), (43.45, -8.7), (40.44, -9.72), (38.48, -12.5),
    (35.33, -9.9), (32.45, -9.91), (32.44, -12.54), (34.85, -13.49),
    (35.67, -15.76), (32.48, -18.41), (32.5, -21.35), (35.21, -22.65),
    (35.67, -24.95), (32.96, -27.28), (32.56, -29.79), (27.5, -29.77),
    (27.49, -31.38), (8.25, -29.8), (7.66, -16.17), (-53.39, -17.44),
    (-54.91, -16.29), (-54.91, -14.29), (-53.4, -13.84), (-53.44, -6.76),
    (-54.92, -6.29),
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
          [(0, 1, 2, 3), (3, 2, 5, 4),
           (0, 3, 4), (1, 2, 5)], mat)


def lean_to(m, x0, x1, y0, y1, z_high, z_low, mat):
    """A single-pitch aisle roof, high at y0 and low at y1."""
    m.add([(x0, y0, z_high), (x1, y0, z_high), (x1, y1, z_low),
           (x0, y1, z_low)], [(0, 1, 2, 3)], mat)


def gable_y(m, x0, x1, y0, y1, z_eave, z_ridge, mat, stone=None):
    """A gable roof with the ridge along Y at mid-X, outward-wound faces."""
    xm = (x0 + x1) / 2
    m.add([(x0, y0, z_eave), (xm, y0, z_ridge), (xm, y1, z_ridge),
           (x0, y1, z_eave)], [(0, 1, 2, 3)], mat)
    m.add([(xm, y0, z_ridge), (x1, y0, z_eave), (x1, y1, z_eave),
           (xm, y1, z_ridge)], [(0, 1, 2, 3)], mat)
    _tri_out(m, (x0, y0, z_eave), (xm, y0, z_ridge), (x1, y0, z_eave), mat,
             (0, -1, 0))
    _tri_out(m, (x1, y1, z_eave), (xm, y1, z_ridge), (x0, y1, z_eave), mat,
             (0, 1, 0))


def octagon(m, cx, cy, z0, z1, r0, r1, mat):
    n = 8
    a = [(cx + r0 * math.cos(math.pi / 8 + math.tau * i / n),
          cy + r0 * math.sin(math.pi / 8 + math.tau * i / n)) for i in range(n)]
    b = [(cx + r1 * math.cos(math.pi / 8 + math.tau * i / n),
          cy + r1 * math.sin(math.pi / 8 + math.tau * i / n)) for i in range(n)]
    m.add([(x, y, z0) for x, y in a] + [(x, y, z1) for x, y in b],
          [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
          + [tuple(reversed(range(n))), tuple(range(n, 2 * n))], mat)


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


def round_arch_panel(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, depth=0.10,
                     n=6):
    r = w / 2
    spring = max(.1, h - r)
    prof = [(-r, 0), (r, 0), (r, spring)]
    prof += [(r * math.cos(math.pi * i / (2 * n)),
              spring + r * math.sin(math.pi * i / (2 * n))) for i in range(1, n + 1)]
    prof += [(-u, v) for u, v in reversed(prof[2:])]
    plan = [(cx + ux * u + nx * depth, cy + uy * u + ny * depth) for u, v in prof]
    m.add([(x, y, z + v) for (x, y), (_, v) in zip(plan, prof)],
          [tuple(range(len(plan)))], mat)


def archivolt(m, cx, cy, ux, uy, nx, ny, z, w, spring, mat, *, rings=3,
              n=8, width=.30, depth=.10):
    """Nested round-arch stone/brick orders round an opening on a wall face."""
    r = w / 2
    for k in range(1, rings + 1):
        rr = r + k * .42
        d = depth + k * .11
        for side in (-1, 1):
            ax = cx + ux * side * rr + nx * d
            ay = cy + uy * side * rr + ny * d
            m.beam((ax, ay, z), (ax, ay, z + spring), width, mat)
        pts = []
        for i in range(n + 1):
            t = math.pi * i / n
            pts.append((cx + ux * rr * math.cos(t) + nx * d,
                        cy + uy * rr * math.cos(t) + ny * d,
                        z + spring + rr * math.sin(t)))
        for a, b in zip(pts, pts[1:]):
            m.beam(a, b, width, mat)


def _tri_out(m, a, b, c, mat, outward):
    """Add a triangle whose winding makes its normal point along `outward`."""
    n = ((b[1] - a[1]) * (c[2] - a[2]) - (b[2] - a[2]) * (c[1] - a[1]),
         (b[2] - a[2]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[2] - a[2]),
         (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))
    if sum(n[i] * outward[i] for i in range(3)) < 0:
        b, c = c, b
    m.add([a, b, c], [(0, 1, 2)], mat)


def spire_dormer(m, cx, cy, a, z_base, width, wall, roof, stone, dark):
    """A gabled lucarne standing on the spire parapet and leaning on the cone."""
    ux, uy = math.cos(a), math.sin(a)
    vx, vy = -uy, ux
    ri, ro = 3.15, 4.90
    w = width / 2
    ztop = z_base + 2.35
    def corner(r, s, z):
        return (cx + ux * r + vx * s * w, cy + uy * r + vy * s * w, z)
    base = [corner(ri, -1, z_base), corner(ri, 1, z_base),
            corner(ro, 1, z_base), corner(ro, -1, z_base)]
    top = [(x, y, ztop) for x, y, _ in base]
    m.prism(base, top, wall)
    # dark lancet on the outward face with a stone surround
    ox = cx + ux * ro + vx * 0
    oy = cy + uy * ro + vy * 0
    panel(m, ox + ux * .01, oy + uy * .01, vx, vy, ux, uy, z_base + .45,
          .85, 1.45, stone, depth=.03)
    panel(m, ox + ux * .05, oy + uy * .05, vx, vy, ux, uy, z_base + .62,
          .55, 1.1, dark, depth=.03)
    # pyramid cap: four triangles from the top ring to a central apex
    ap = (cx + ux * (ri + ro) / 2, cy + uy * (ri + ro) / 2, ztop + .85)
    for p0, p1 in zip(top, top[1:] + top[:1]):
        _tri_out(m, p0, p1, ap, roof, (0, 0, 1))


def spirelet(m, cx, cy, z, r, h, mat, roof):
    """A corner pinnacle: short square shaft and a crocketed octagonal cap."""
    box(m, cx - r, cy - r, cx + r, cy + r, z, z + h * .42, mat)
    cone(m, cx, cy, z + h * .40, r * .92, h * .62, roof, 8, math.pi / 8)
    if h > 2.5:
        for k in range(4):
            a = math.tau * k / 4 + math.pi / 4
            ux, uy = math.cos(a), math.sin(a)
            m.beam((cx + ux * r * .72, cy + uy * r * .72, z + h * .44),
                   (cx + ux * r * .44, cy + uy * r * .44, z + h * .88),
                   r * .30, mat)


def buttress(m, x, s, wall_y, z_top, lod, stone, dark):
    """A stepped Romanesque pier with a battered plinth and weathered cap."""
    y0 = s * wall_y
    y1 = s * (wall_y + 1.35)
    box(m, x - .95, y0, x + .95, y1, BASE, 2.1, stone)
    box(m, x - .78, y0, x + .78, y1 - s * .10, 2.1, z_top - 2.1, stone)
    # sloped shoulder: three set-back courses
    steps = 3 if lod == 0 else 2
    for i in range(steps):
        t = i / steps
        box(m, x - (.72 - .12 * i), y0, x + (.72 - .12 * i),
            y1 - s * (.15 + .12 * t), z_top - 2.1 + i * .55,
            z_top - 1.55 + i * .55, stone)
    box(m, x - .58, y0, x + .58, y1 - s * .35, z_top - .55, z_top, stone)
    if lod == 0:
        panel(m, x, y0 - s * .02, 1, 0, 0, s, 4.2, .55, (z_top - 6.0) - 4.2,
              dark, depth=.03)


def clerestory(m, x0, x1, s, lod, stone, dark):
    """Recessed clerestory windows in the tall vessel wall above the aisles."""
    if lod == 2:
        return
    step = 6.2
    x = x0 + 3.4
    while x < x1 - 1.5:
        z0, h = 18.1, 4.0
        box(m, x - 1.15, s * (NAVE_W / 2 + .02), x + 1.15,
            s * (NAVE_W / 2 + .24), z0 - .5, z0 + h + .35, stone)
        panel(m, x, s * (NAVE_W / 2 + .10), 1, 0, 0, s, z0, 1.25, h,
              dark, depth=.02)
        if lod == 0:
            round_arch_panel(m, x, s * (NAVE_W / 2 + .26), 1, 0, 0, s,
                             z0, 1.7, h + .7, stone, depth=.02, n=4)
            panel(m, x, s * (NAVE_W / 2 + .28), 1, 0, 0, s, z0 + .4, 1.0,
                  h - .5, dark, depth=.02)
        x += step


def dormer(m, x, s, z_base, lod, wall, roof, stone):
    """A gabled dormer seated into the nave roof slope."""
    if lod == 2:
        return
    z_base = z_base
    y0 = s * 3.7
    y1 = s * 5.6
    ztop = z_base + 2.05
    box(m, x - 1.0, y0, x + 1.0, y1, z_base, ztop, wall)
    panel(m, x, s * 5.61, 1, 0, 0, s, z_base + .55, 1.15, 1.15,
          stone if lod == 0 else wall, depth=.02)
    if lod == 0:
        panel(m, x, s * 5.62, 1, 0, 0, s, z_base + .75, .75, .8, roof,
              depth=.02)
    # tiled gable roof: ridge at mid-depth, overhanging the side walls
    mid = (3.7 + 5.6) / 2
    ap = (x, s * mid, ztop + 1.05)
    pts = [(x - 1.18, s * 3.62, ztop), (x + 1.18, s * 3.62, ztop),
           (x + 1.18, s * 5.78, ztop), (x - 1.18, s * 5.78, ztop)]
    _tri_out(m, pts[0], pts[1], ap, roof, (0, 0, 1))
    _tri_out(m, pts[1], pts[2], ap, roof, (0, 0, 1))
    _tri_out(m, pts[2], pts[3], ap, roof, (0, 0, 1))
    _tri_out(m, pts[3], pts[0], ap, roof, (0, 0, 1))


def annulus(m, cx, cy, r_out, r_in, z0, z1, mat, n):
    """A closed half-annulus wall (angles -90..90) with top and bottom caps."""
    ang = [(-math.pi / 2) + math.pi * i / n for i in range(n + 1)]
    o0 = [(cx + r_out * math.cos(a), r_out * math.sin(a), z0) for a in ang]
    o1 = [(x, y, z1) for x, y, _ in o0]
    i0 = [(cx + r_in * math.cos(a), r_in * math.sin(a), z0) for a in ang]
    i1 = [(x, y, z1) for x, y, _ in i0]
    base = len(m.verts)
    m.verts.extend(o0 + i0 + o1 + i1)
    N = n + 1
    faces = []
    for i in range(n):
        j = i + 1
        faces.append((base + i, base + j, base + 2 * N + j, base + 2 * N + i))
        faces.append((base + N + j, base + N + i, base + 3 * N + i,
                      base + 3 * N + j))
        faces.append((base + 2 * N + i, base + 2 * N + j, base + 3 * N + j,
                      base + 3 * N + i))
        faces.append((base + N + i, base + N + j, base + j, base + i))
    m.add_faces(base, faces, mat)


def apse(mesh, lod, brick, stone, roof, tile, dark):
    m = mesh
    cx = APSE_CX
    n = 11
    ang = [(-math.pi / 2) + math.pi * i / n for i in range(n + 1)]
    # Two-stage ambulatory hemicycle inside the mapped ring.
    annulus(m, cx, 0.0, APSE_R, APSE_R - 1.45, BASE, 9.2, brick, n)
    annulus(m, cx, 0.0, APSE_R + .12, APSE_R - 1.45, 9.15, 9.62, stone, n)
    annulus(m, cx, 0.0, APSE_R - .55, APSE_R - 1.55, 9.6, APSE_TOP, brick, n)
    # upper cornice and the ambulatory shed roof
    annulus(m, cx, 0.0, APSE_R + .04, APSE_R - 1.35, APSE_TOP - .25,
            APSE_TOP + .12, stone, n)
    rin, rout, zlow = APSE_R - .55, APSE_R + .02, 9.65
    for i in range(n):
        a0, a1 = ang[i] + .02, ang[i + 1] - .02
        x0o, y0o = cx + rout * math.cos(a0), rout * math.sin(a0)
        x1o, y1o = cx + rout * math.cos(a1), rout * math.sin(a1)
        x0i, y0i = cx + rin * math.cos(a0), rin * math.sin(a0)
        x1i, y1i = cx + rin * math.cos(a1), rin * math.sin(a1)
        m.add([(x0i, y0i, APSE_TOP - .2), (x1i, y1i, APSE_TOP - .2),
               (x1o, y1o, zlow), (x0o, y0o, zlow)],
              [(0, 1, 2, 3)], roof)
    # radiating chapel drums and conical tile roofs seated on the cornice
    ch_r = 1.30
    for k in range(4):
        a = (-math.pi / 2) + math.pi * (k + .5) / 4.0
        px, py = cx + (APSE_R - 1.05) * math.cos(a), \
            (APSE_R - 1.05) * math.sin(a)
        box(m, px - ch_r, py - ch_r, px + ch_r, py + ch_r, 9.2, 11.4, brick)
        cone(m, px, py, 11.35, ch_r * 1.02, 2.9, tile, 6, math.pi / 6)
        if lod == 0:
            nx, ny = math.cos(a), math.sin(a)
            panel(m, px + nx * ch_r, py + ny * ch_r, -ny, nx, nx, ny,
                  9.9, .95, 1.4, dark)
    # tall round-headed ambulatory windows between the chapels
    if lod < 2:
        for i in range(1, n):
            a = (ang[i] + ang[i + 1]) / 2
            nx, ny = math.cos(a), math.sin(a)
            ux, uy = -ny, nx
            px, py = cx + (APSE_R + .06) * nx, (APSE_R + .06) * ny
            round_arch_panel(m, px, py, ux, uy, nx, ny, 4.0, 1.55, 4.6,
                             dark, depth=.02, n=4)
            if lod == 0:
                archivolt(m, px, py, ux, uy, nx, ny, 4.0, 1.55, 2.6,
                          stone, rings=2, n=5, width=.22, depth=.04)
    # ribbed half-cone chevet roof to APSE_ROOF
    apex = (cx, 0.0, APSE_ROOF)
    for i in range(n):
        a0, a1 = ang[i], ang[i + 1]
        p0 = (cx + (APSE_R - .55) * math.cos(a0),
              (APSE_R - .55) * math.sin(a0), APSE_TOP - .15)
        p1 = (cx + (APSE_R - .55) * math.cos(a1),
              (APSE_R - .55) * math.sin(a1), APSE_TOP - .15)
        m.add([p0, p1, apex], [(0, 1, 2)], tile)
        if lod == 0:
            mid = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2,
                   APSE_TOP + (APSE_ROOF - APSE_TOP) / 2)
            m.beam(mid, apex, .14, roof)
    # the axial chapel fills the ring's eastern tongue
    ax = [(46.8, -2.50), (53.9, -2.50), (54.5, -1.55), (54.5, 1.55),
          (53.9, 2.50), (46.8, 2.50)]
    m.add([(x, y, BASE) for x, y in ax] + [(x, y, 9.5) for x, y in ax],
          [(i, (i + 1) % 6, 6 + (i + 1) % 6, 6 + i) for i in range(6)]
          + [tuple(reversed(range(6))), tuple(range(6, 12))], brick)
    cone(m, 50.6, 0.0, 9.45, 2.50, 3.9, tile, 6, math.pi / 6)
    box(m, 46.7, -2.62, 54.6, 2.62, 9.35, 9.6, stone)
    if lod < 2:
        # round-headed axial windows and nested brick archivolts
        for s in (-1, 1):
            panel(m, 51.0, s * 2.51, 1, 0, 0, s, 3.4, 1.2, 3.9, dark)
            archivolt(m, 51.0, s * 2.51, 1, 0, 0, s, 3.4, 1.2, 2.2,
                      brick, rings=2, n=5, width=.20, depth=.02)
        round_arch_panel(m, 54.52, 0.0, 0, 1, 1, 0, 3.2, 1.7, 4.3, dark,
                         depth=.02, n=5)
        archivolt(m, 54.52, 0.0, 0, 1, 1, 0, 3.2, 1.7, 2.3, brick,
                  rings=2, n=5, width=.20, depth=.02)


def build(mesh, lod):
    brick = material("Toulouse brick", (.12, .05, .025), .92)
    stone = material("Saint-Sernin stone", (.58, .52, .44), .92)
    tile = material("Romanesque clay tile", (.235, .105, .065), .93)
    roof = material("Ridge and seam tile", (.155, .075, .050), .91)
    lead = material("Slate spire", (.115, .125, .14), .82)
    dark = material("Saint-Sernin voids", (.045, .045, .05), .98,
                    double_sided=True)
    yard = material("Saint-Sernin yard", (.30, .27, .23), .97)
    m = mesh

    # Hidden yard slab, on the mapped ring.
    n = len(RING)
    m.add([(x, y, BASE) for x, y in RING] + [(x, y, -0.10) for x, y in RING],
          [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
          + [tuple(reversed(range(n))), tuple(range(n, 2 * n))], yard)

    # Five-nave body: a low outer aisle band and the tall central vessel.
    box(m, NAVE_X0, -OUTER, NAVE_X1, OUTER, BASE, AISLE_EAVE, brick)
    box(m, NAVE_X0 + 1.0, -NAVE_W / 2, NAVE_X1 - 1.0, NAVE_W / 2, BASE,
        NAVE_EAVE, brick)
    # central nave roof and the two aisle lean-tos
    gable_x(m, NAVE_X0 + 1.0, NAVE_X1 - 1.0, -NAVE_W / 2 - .25, NAVE_W / 2 + .25,
            NAVE_EAVE - .2, RIDGE, tile)
    for s in (-1, 1):
        if s < 0:
            lean_to(m, NAVE_X0, NAVE_X1, -NAVE_W / 2, -OUTER - .2,
                    NAVE_EAVE - 6.2, AISLE_EAVE + .4, tile)
        else:
            lean_to(m, NAVE_X0, NAVE_X1, NAVE_W / 2, OUTER + .2,
                    NAVE_EAVE - 6.2, AISLE_EAVE + .4, tile)
        # outer-eave capping stones and a dark gutter shadow
        box(m, NAVE_X0 - .1, s * (OUTER + .12), NAVE_X1 + .1,
            s * (OUTER + .42), AISLE_EAVE + .28, AISLE_EAVE + .56, stone)
        box(m, NAVE_X0, s * (OUTER - .05), NAVE_X1, s * (OUTER + .12),
            AISLE_EAVE - .35, AISLE_EAVE + .28, dark)

    # Romanesque roof detail: a crest along the ridge and transverse tile
    # ridges down both slopes, with gabled dormers seated in the slope.
    if lod < 2:
        m.beam((NAVE_X0 + 1.5, 0, RIDGE + .02), (NAVE_X1 - 1.5, 0, RIDGE + .02),
               .34, roof, depth=.30)
        step = 5.6 if lod == 0 else 9.0
        x = NAVE_X0 + 6.0
        while x < NAVE_X1 - 2.0:
            for s in (-1, 1):
                m.beam((x, s * (NAVE_W / 2 + .28), NAVE_EAVE - .25),
                       (x, 0, RIDGE - .02), .14, roof, depth=.10)
            x += step
    if lod == 0:
        def roof_z(y):
            return (NAVE_EAVE - .2) + (1 - abs(y) / (NAVE_W / 2 + .25)) * (
                RIDGE - (NAVE_EAVE - .2))
        for x in (-38.0, -18.0, 2.0, 18.0):
            for s in (-1, 1):
                dormer(m, x, s, roof_z(5.6) - .38, lod, brick, roof, stone)

    # Transept: a broad cross arm with gable ends and a full gable roof.
    box(m, TRAN_X0, -31.0, TRAN_X1, 31.0, BASE, NAVE_EAVE, brick)
    gable_y(m, TRAN_X0 - .2, TRAN_X1 + .2, -31.2, 31.2, NAVE_EAVE - .2,
            RIDGE, tile)

    # Octagonal chevet with radiating chapels and the axial chapel.
    apse(mesh, lod, brick, stone, roof, tile, dark)

    # West facade: a tall brick screen with the rose, gallery and three portals.
    box(m, WEST, -17.0, WEST + 4.0, 17.0, BASE, FACADE_TOP, brick)
    box(m, WEST - .3, -17.3, WEST + 4.3, 17.3, 0.0, 1.2, stone)
    # gable over the facade
    gable_x(m, WEST - .3, WEST + 4.3, -17.3, 17.3, FACADE_TOP - .2,
            FACADE_TOP + 5.0, tile)
    box(m, WEST - .3, -17.3, WEST + 4.3, 17.3, FACADE_TOP - .6, FACADE_TOP, stone)
    # gable coping and a cross finial
    for s in (-1, 1):
        m.beam((WEST + .0, s * 17.3, FACADE_TOP - .2),
               ((WEST + 2.0), 0.0, FACADE_TOP + 5.0), .30, stone, depth=.45)
    m.beam((WEST + .9, 0, FACADE_TOP + 4.9), (WEST + .9, 0, FACADE_TOP + 6.6),
           .18, stone)
    m.beam((WEST + .9, -.55, FACADE_TOP + 5.9), (WEST + .9, .55,
                                                 FACADE_TOP + 5.9), .13, stone)
    # rose, gallery and portals
    if lod < 2:
        n = (20, 12, 6)[lod]
        cz, r = 22.0, 6.0
        m.add([(WEST - .08, r * math.cos(math.tau * i / n),
                cz + r * math.sin(math.tau * i / n)) for i in range(n)],
              [tuple(range(n))], dark)
        for i in range(n):
            a = math.tau * i / n
            b = math.tau * (i + 1) / n
            m.beam((WEST - .06, r * math.cos(a), cz + r * math.sin(a)),
                   (WEST - .06, r * math.cos(b), cz + r * math.sin(b)),
                   .35, stone)
        for i in range(8):
            a = math.tau * i / 8
            m.beam((WEST - .06, 0, cz),
                   (WEST - .06, r * .92 * math.cos(a), cz + r * .92 * math.sin(a)),
                   .22, stone)
        if lod == 0:
            # concentric recessed stone rings and a projecting brick hood
            for rr, d, w in ((r + .35, .16, .30), (r + .70, .30, .26)):
                for i in range(n):
                    a, b = math.tau * i / n, math.tau * (i + 1) / n
                    m.beam((WEST - d, rr * math.cos(a), cz + rr * math.sin(a)),
                           (WEST - d, rr * math.cos(b), cz + rr * math.sin(b)),
                           w, stone)
            for i in range(0, n, 2):
                a = math.tau * i / n
                m.beam((WEST - .18, (r + .30) * math.cos(a),
                        cz + (r + .30) * math.sin(a)),
                       (WEST - .34, (r + .72) * math.cos(a),
                        cz + (r + .72) * math.sin(a)), .22, brick)
        # gallery of five round arches above the portals
        for i in range(5):
            u = (i - 2) * 5.0
            round_arch_panel(m, WEST - .06, u, 0, 1, -1, 0, 12.0, 3.6, 6.0,
                             dark, n=4)
            if lod == 0:
                box(m, WEST - .30, u - 2.2, WEST - .06, u - 1.86, 12.0, 15.4,
                    stone)
                box(m, WEST - .30, u + 1.86, WEST - .06, u + 2.2, 12.0, 15.4,
                    stone)
                archivolt(m, WEST - .06, u, 0, 1, -1, 0, 12.0, 3.6, 3.6,
                          stone, rings=1, n=5, width=.20, depth=.05)
        # three portals with nested brick archivolts and stone tympana
        for u, w, h in ((-8.0, 5.5, 7.5), (0.0, 6.5, 8.4), (8.0, 5.5, 7.5)):
            round_arch_panel(m, WEST - .06, u, 0, 1, -1, 0, 0.2, w, h, dark)
            archivolt(m, WEST - .06, u, 0, 1, -1, 0, 0.2, w, h - w / 2, brick,
                      rings=3 if lod == 0 else 2, n=6, width=.30, depth=.03)
            box(m, WEST - .26, u - w * .42, WEST - .04, u + w * .42,
                0.2, 1.35, stone)
            if lod == 0:
                # recessed tympanum relief band over the lintel
                box(m, WEST - .10, u - w * .36, WEST - .02, u + w * .36,
                    h - w / 2 - .9, h - w / 2 + .05, stone)
    # projecting stone frieze under the facade gable
    box(m, WEST - .42, -17.0, WEST - .02, 17.0, FACADE_TOP - 1.35,
        FACADE_TOP - .8, stone)

    # Crossing tower: five octagonal tiers and the articulated spire, 65 m.
    cx, cy = (TRAN_X0 + TRAN_X1) / 2, 0.0
    for z0, z1, r0, r1 in ((0.0, 20.0, 8.0, 7.5), (20.0, 30.0, 7.5, 6.8),
                           (30.0, 40.0, 6.8, 6.0), (40.0, 48.0, 6.0, 5.2),
                           (48.0, 55.0, 5.2, 4.6)):
        octagon(m, cx, cy, z0, z1, r0, r1, brick)
    if lod < 2:
        # arched openings on each tier, four faces
        for z, r, h in ((10.0, 7.7, 5.0), (23.0, 7.1, 5.0),
                        (33.0, 6.3, 4.5), (43.0, 5.5, 3.5)):
            for k in range(4):
                a = math.tau * k / 4 + math.pi / 4
                px, py = cx + r * math.cos(a), cy + r * math.sin(a)
                round_arch_panel(m, px, py, -math.sin(a), math.cos(a),
                                 math.cos(a), math.sin(a), z, 2.2, h, dark,
                                 n=4)
                if lod == 0:
                    archivolt(m, px, py, -math.sin(a), math.cos(a),
                              math.cos(a), math.sin(a), z, 2.2, h - 1.1,
                              brick, rings=2, n=4, width=.20, depth=.02)
        # tier string courses with a corbelled Lombard band
        for z, r in ((20.0, 7.6), (30.0, 6.9), (40.0, 6.1), (48.0, 5.3),
                     (55.0, 4.7)):
            octagon(m, cx, cy, z - .35, z, r + .20, r + .20, stone)
            if lod == 0:
                for k in range(8):
                    a = math.pi / 8 + math.tau * k / 8
                    ux, uy = math.cos(a), math.sin(a)
                    box(m, cx + ux * (r + .18) - .16,
                        cy + uy * (r + .18) - .16,
                        cx + ux * (r + .18) + .16,
                        cy + uy * (r + .18) + .16, z - .55, z - .35, stone)
        # blind arcading on the lowest tier faces
        if lod == 0:
            for k in range(8):
                a = math.pi / 8 + math.tau * k / 8
                px, py = cx + 7.92 * math.cos(a), 7.92 * math.sin(a)
                round_arch_panel(m, px, py, -math.sin(a), math.cos(a),
                                 math.cos(a), math.sin(a), 2.2, .9, 5.4,
                                 brick, depth=.02, n=4)
    # Tower base and the crossing gable ends.
    box(m, cx - 4.0, -4.0, cx + 4.0, 4.0, 0.0, 8.0, stone)

    # ---- articulated spire above the fifth tier (apex exactly 65.0) ------
    # projecting parapet ring and its cornice cap
    octagon(m, cx, cy, 54.3, 55.0, 4.92, 4.92, stone)
    octagon(m, cx, cy, 55.0, 55.42, 5.15, 4.98, stone)
    # eight corner pinnacle spirelets seated on the parapet
    for k in range(8):
        a = math.pi / 8 + math.tau * k / 8
        px, py = cx + 4.52 * math.cos(a), cy + 4.52 * math.sin(a)
        spirelet(m, px, py, 55.40, .50, 4.1, stone, stone)
    # the spire: two-stage octagonal slate taper with a mid collar, to 64.15
    cone(m, cx, cy, 55.40, 4.40, 8.75, lead, 8, math.pi / 8)
    if lod == 0:
        collar_z = 55.40 + 8.75 * .46
        collar_r = 4.40 * (1 - .46) + .10
        octagon(m, cx, cy, collar_z, collar_z + .28, collar_r, collar_r, stone)
        for i in range(8):
            a = math.pi / 8 + math.tau * i / 8
            ux, uy = math.cos(a), math.sin(a)
            m.beam((cx + ux * 4.44, cy + uy * 4.44, 55.42),
                   (cx + ux * .10, cy + uy * .10, 64.12), .12, stone)
    # four dormer lucarnes standing on the parapet ring at the spire base
    for k in range(4):
        a = math.tau * k / 4
        spire_dormer(m, cx, cy, a, 55.42, 1.45, brick, lead, stone, dark)
    # finial: orb and cross closing on the cited 65.0 m apex
    octagon(m, cx, cy, 64.02, 64.24, .26, .40, stone)
    octagon(m, cx, cy, 64.24, 64.55, .40, .10, stone)
    m.beam((cx, cy, 64.42), (cx, cy, TOWER_APEX), .12, stone)
    m.beam((cx - .48, cy, 64.82), (cx + .48, cy, 64.82), .10, stone)

    # Buttresses on the aisle walls, the nave clerestory and the facade.
    if lod < 2:
        x = NAVE_X0 + 4.0
        while x < NAVE_X1 - 2.0:
            for s in (-1, 1):
                buttress(m, x, s, OUTER, AISLE_EAVE - 1.0, lod, stone, dark)
            x += 6.5
        for s in (-1, 1):
            box(m, WEST + 1.0, s * 17.0, WEST + 3.2, s * 19.2, BASE,
                FACADE_TOP - 2.0, stone)
            # stepped facade buttress cap
            box(m, WEST + .8, s * 16.8, WEST + 3.4, s * 19.4,
                FACADE_TOP - 2.0, FACADE_TOP - 1.4, stone)
        clerestory(m, NAVE_X0 + 1.0, NAVE_X1 - 1.0, 1, lod, stone, dark)
        clerestory(m, NAVE_X0 + 1.0, NAVE_X1 - 1.0, -1, lod, stone, dark)
    # Aisle windows
    if lod == 0:
        x = NAVE_X0 + 7.0
        while x < NAVE_X1 - 3.0:
            for s in (-1, 1):
                panel(m, x, s * (OUTER + .02), 1, 0, 0, s, 4.0, 1.8, 6.0, dark)
                round_arch_panel(m, x, s * (OUTER + .025), 1, 0, 0, s, 4.0,
                                 2.3, 6.5, stone, depth=.02, n=4)
            x += 6.5
    # Stone band at the base.
    if lod == 0:
        box(m, NAVE_X0 - .2, -OUTER - .2, NAVE_X1 + .2, OUTER + .2, 0.0, .9,
            stone)

    # Transept gable ends: rose, nested archivolts, raking coping and cross.
    if lod < 2:
        xm = (TRAN_X0 + TRAN_X1) / 2
        for s in (-1, 1):
            m.beam((TRAN_X0 - .2, s * 31.22, NAVE_EAVE - .2),
                   (xm, s * 31.22, RIDGE), .30, stone, depth=.40)
            m.beam((xm, s * 31.22, RIDGE), (TRAN_X1 + .2, s * 31.22,
                                            NAVE_EAVE - .2), .30, stone,
                   depth=.40)
            m.beam((xm, s * 31.22, RIDGE), (xm, s * 31.22, RIDGE + 1.3),
                   .16, stone)
            m.beam((xm - .5, s * 31.22, RIDGE + .7),
                   (xm + .5, s * 31.22, RIDGE + .7), .12, stone)
            # rose with recessed mullions and a deep stone frame
            cz, r = 19.0, 3.7
            nn = (20, 12, 8)[lod]
            m.add([(xm + r * math.cos(math.tau * i / nn), s * 31.24,
                    cz + r * math.sin(math.tau * i / nn)) for i in range(nn)],
                  [tuple(range(nn))], dark)
            for i in range(16 if lod == 0 else 10):
                a = math.tau * i / (16 if lod == 0 else 10)
                m.beam((xm, s * 31.22, cz),
                       (xm + r * .90 * math.cos(a), s * 31.22,
                        cz + r * .90 * math.sin(a)),
                       .18 if lod == 0 else .26, stone)
            if lod == 0:
                for rr, d, w in ((r + .30, .10, .26), (r + .60, .22, .22)):
                    for i in range(nn):
                        a, b = math.tau * i / nn, math.tau * (i + 1) / nn
                        m.beam((xm + rr * math.cos(a), s * (31.22 + d),
                                cz + rr * math.sin(a)),
                               (xm + rr * math.cos(b), s * (31.22 + d),
                                cz + rr * math.sin(b)), w, stone)
            # portal with three nested brick archivolts and a tympanum
            round_arch_panel(m, xm, s * 31.24, 1, 0, 0, s, .3, 4.6, 8.0, dark)
            archivolt(m, xm, s * 31.24, 1, 0, 0, s, .3, 4.6, 5.7, brick,
                      rings=3 if lod == 0 else 2, n=6, width=.30, depth=.03)
            box(m, xm - 2.2, s * 31.20, xm + 2.2, s * 31.46, .3, 1.25, stone)
            if lod == 0:
                box(m, xm - 1.9, s * 31.20, xm + 1.9, s * 31.44,
                    5.2, 6.1, stone)


if __name__ == "__main__":
    export("saint-sernin", SIZE, build)
