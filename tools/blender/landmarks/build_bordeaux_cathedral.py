"""Cathedrale Saint-Andre de Bordeaux, the standing Gothic cathedral of 1944.

way/80181137 in the pinned France extract (building=cathedral,
amenity=place_of_worship, wikidata Q656738).  124 m long, 18 m wide at the
transept, two west spires to 81 m; the 29 m vault is the interior height and
the exterior ridge is lower.  The 13th-16th century Gothic rebuild stood in
1944, with the 19th-century west spires.  The detached Tour Pey-Berland is a
separate asset (build_tour_pey_berland.py).

Frame: model_placement's oriented-envelope frame (origin = envelope centre,
+X bearing 77.04 deg towards the east/apse; +Y is the north side).  The model
is 128.96 x 54.32 m, the ring's envelope; the mapped ring includes the
buttresses and the side chapels, which the model fills with piers and chapel
bays.  Footings 3 m below grade.  The west front is the -X end: twin towers,
a central rose and three portals.  The chevet is the +X end: a five-sided
apse with an ambulatory.

Round 4 (model-only polish, wave 14A): the pale chalky limestone is replaced
by a warm weathered Aquitaine stone with soot and damp tones; the flying
buttress row is rebuilt as tiered, battered piers with string-course offsets,
projecting chapel buttresses and crocketed pinnacles carrying clean oblique
flyers; the chapel band gains its shed roof, gutter, large traceried windows
and a dark plinth so the flank no longer reads as a white colonnade; the west
and transept roses are larger and set in deep reveals, the portals gain
recessed archivolts, the crossing fleche gets a pierced octagonal lantern and
ribbed spire, and the twin west spires carry corner buttresses, paired belfry
louvres, arris ribs, collars, lucarnes, crockets and gilded finials.
Colours are an interpretation of the checked PD photograph
(*Bordeaux, cathedrale Saint-Andre*, BnF, public domain) under the in-game
noon sun; no third-party art is embedded.

Round 15 (model-only polish, wave 25A): the plain west-tower shafts below the
belfries become two-stage stepped corner buttresses carrying dripmoulds, two
rows of deep recessed blind Gothic lancets and crocketed niches on all four
faces; the south Portal Royal gains a crocketed gablet, an oculus, sculpted
tympanum groups and flanking niche statues.  Redundant LOD1/LOD2 bevel
segments (one flyer at LOD1, fewer rose spokes, no LOD2 rose tracery) were
trimmed so LOD0 can carry the detail while the GLB stays at 2,422,072 B
(<= 2.5 MB).  Footprint, heading, pivot and the 81.0 m apex are unchanged.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from batch4_masonry import Masonry
from concave_cap import prism_ring
from gothic import face
from landmark_mesh import export, material
from masonry import figure, pediment, section

SIZE = (128.961, 54.321)     # ring's oriented envelope (model_placement)
BASE = -3.0                   # footings below the sampled square

NAVE_W = 19.0                 # central vessel (the photo's nave is 18 m)
OUTER = 22.8                  # outer chapel wall (the ring's recessed line)
PIER = 25.6                   # buttress face at the ring's wide line
EAVE = 24.0                   # clerestory eave
RIDGE = 36.0
CHAPEL_TOP = 13.2             # side-chapel eave under the flyers
APSE_TOP = 29.0
TOWER_TOP = 50.0
BELFRY_TOP = 60.0
SPIRE_TOP = 78.0
APEX = 81.0                   # the cited west-spire apex

NAVE_X0, NAVE_X1 = -57.0, 10.0
FRONT = -57.0
TRAN_X0, TRAN_X1 = 8.0, 22.0
CHOIR_X0, CHOIR_X1 = 22.0, 48.0
APSE_X = 63.5

# way/80181137 in the model frame, simplified to 0.8 m (the mapped ring).
RING = [
    (-64.48, -8.13), (-62.07, -8.49), (-62.2, -14.03), (-57.35, -13.84),
    (-57.96, -25.41), (-31.75, -27.16), (-28.94, -26.73), (-28.97, -23.99),
    (-25.45, -24.05), (-25.23, -25.18), (-18.04, -24.26), (-9.17, -25.54),
    (-8.32, -23.25), (-5.15, -23.41), (-5.25, -25.51), (-2.69, -25.59),
    (-2.65, -24.19), (-0.04, -22.87), (3.36, -23.0), (5.87, -24.56),
    (5.74, -26.1), (8.25, -26.18), (8.34, -24.08), (11.71, -24.35),
    (11.64, -26.3), (12.85, -26.42), (14.02, -26.43), (14.15, -24.5),
    (18.36, -24.83), (18.24, -26.69), (20.51, -26.81), (20.57, -25.01),
    (24.43, -24.98), (24.35, -27.0), (26.96, -27.16), (27.05, -25.07),
    (31.27, -25.32), (31.15, -26.79), (33.59, -26.93), (34.26, -24.06),
    (36.97, -27.14), (38.27, -27.1), (43.11, -24.71), (42.5, -23.99),
    (44.22, -21.12), (45.91, -23.26), (48.05, -22.02), (46.83, -19.49),
    (51.8, -19.47), (54.72, -15.06), (53.49, -11.43), (56.67, -12.54),
    (57.6, -10.17), (55.56, -9.24), (60.72, -9.88), (63.69, -7.28),
    (63.61, -2.41), (64.48, -2.15), (60.35, 2.64), (55.15, 1.95),
    (58.37, 2.86), (57.68, 5.31), (54.49, 4.63), (56.42, 8.01),
    (53.5, 11.99), (54.1, 12.59), (49.1, 13.6), (50.61, 15.79),
    (48.62, 17.36), (46.72, 15.61), (45.9, 19.34), (41.24, 21.46),
    (36.66, 19.35), (36.41, 22.44), (34.62, 22.47), (34.49, 21.24),
    (29.86, 21.64), (30.06, 24.04), (27.74, 24.24), (27.63, 21.75),
    (23.37, 22.08), (23.58, 24.56), (21.31, 24.67), (21.11, 22.27),
    (17.06, 22.51), (17.31, 25.6), (15.09, 25.71), (14.8, 22.7),
    (11.3, 22.92), (11.41, 25.1), (8.97, 25.23), (6.43, 22.5),
    (4.56, 23.49), (2.65, 22.68), (0.61, 25.82), (-1.93, 26.05),
    (-3.19, 24.05), (-5.52, 24.17), (-5.37, 26.26), (-7.3, 26.41),
    (-7.47, 24.23), (-9.78, 24.13), (-17.36, 24.66), (-17.33, 27.08),
    (-19.39, 27.16), (-19.58, 24.84), (-21.02, 24.91), (-21.11, 23.2),
    (-19.79, 23.07), (-20.99, 12.3), (-26.75, 12.49), (-27.54, 14.87),
    (-29.87, 14.99), (-29.97, 12.57), (-35.13, 12.82), (-35.64, 16.42),
    (-38.3, 16.6), (-39.18, 13.05), (-44.47, 13.24), (-45.08, 14.35),
    (-52.47, 13.61), (-53.21, 15.67), (-56.05, 15.79), (-56.12, 14.63),
    (-62.45, 15.99), (-63.76, 12.59), (-63.42, -5.23),
]


def ring_crossings(ring, x):
    """Y values where the vertical line x cuts the closed ring."""
    out = []
    n = len(ring)
    for i in range(n):
        ax, ay = ring[i]
        bx, by = ring[(i + 1) % n]
        if (ax - x) * (bx - x) < 0:
            t = (x - ax) / (bx - ax)
            out.append(ay + (by - ay) * t)
    return out


def side_wall_y(ring, x0, x1, side, samples=7):
    """The most recessed wall line on one side over [x0, x1], as |y|."""
    vals = []
    for k in range(samples):
        x = x0 + (x1 - x0) * k / (samples - 1)
        for y in ring_crossings(ring, x):
            if (y > 0) == (side > 0):
                vals.append(abs(y))
    return min(vals) if vals else None


def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def chapel_roof(m, x0, x1, y_in, y_out, s, z_eave, z_ridge, mat, seam,
                lod=0):
    """A chapel bay roof: ridge across the aisle, gable facing the street."""
    xm = (x0 + x1) / 2
    ya, yb = (y_in, y_out) if s > 0 else (y_out, y_in)
    m.add([(x0, s * ya, z_eave), (xm, s * ya, z_ridge),
           (xm, s * yb, z_ridge), (x0, s * yb, z_eave)],
          [(0, 1, 2, 3)], mat)
    m.add([(xm, s * ya, z_ridge), (x1, s * ya, z_eave),
           (x1, s * yb, z_eave), (xm, s * yb, z_ridge)],
          [(0, 1, 2, 3)], mat)
    gable = [(x0, s * y_out, z_eave), (x1, s * y_out, z_eave),
             (xm, s * y_out, z_ridge)]
    m.add(gable, [(1, 0, 2)] if s > 0 else [(0, 1, 2)], mat)
    if lod == 0:
        m.beam((x0, s * y_out, z_eave), (xm, s * y_out, z_ridge), .24, seam)
        m.beam((xm, s * y_out, z_ridge), (x1, s * y_out, z_eave), .24, seam)
        m.beam((xm, s * (y_in + y_out) / 2, z_ridge),
               (xm, s * y_in, z_ridge), .16, seam)


def gable_x(m, x0, x1, y0, y1, z_eave, z_ridge, mat):
    """Gabled roof with the ridge along X at mid-Y."""
    ym = (y0 + y1) / 2
    m.add([(x0, y0, z_eave), (x1, y0, z_eave), (x1, ym, z_ridge),
           (x0, ym, z_ridge), (x0, y1, z_eave), (x1, y1, z_eave)],
          [(0, 1, 2, 3), (3, 2, 5, 4)], mat)
    m.add([(x0, y0, z_eave), (x0, ym, z_ridge), (x0, y1, z_eave)],
          [(0, 1, 2)], mat)
    m.add([(x1, y1, z_eave), (x1, ym, z_ridge), (x1, y0, z_eave)],
          [(0, 1, 2)], mat)


def gable_y(m, x0, x1, y0, y1, z_eave, z_ridge, mat):
    """Gabled roof with the ridge along Y at mid-X."""
    xm = (x0 + x1) / 2
    m.add([(x0, y0, z_eave), (x1, y0, z_eave), (xm, y0, z_ridge),
           (x0, y1, z_eave), (x1, y1, z_eave), (xm, y1, z_ridge)],
          [(0, 1, 2), (4, 3, 5), (0, 2, 5, 3), (2, 1, 4, 5)], mat)


def collar(m, cx, cy, z0, z1, r, mat, sides=8, phase=0.0):
    """A thin projecting collar band round an octagonal spire."""
    lo = [(cx + r * math.cos(phase + math.tau * i / sides),
           cy + r * math.sin(phase + math.tau * i / sides), z0)
          for i in range(sides)]
    hi = [(x, y, z1) for x, y, _ in lo]
    m.prism(lo, hi, mat)


def cone(m, cx, cy, z, r, h, mat, sides=8, phase=0.0, ribs=None):
    """Octagonal spire with a two-stage taper."""
    levels = [(z, r), (z + h * .18, r * .96), (z + h * .55, r * .56),
              (z + h * .82, r * .26), (z + h, .06)]
    rings = [[(cx + rr * math.cos(phase + math.tau * i / sides),
               cy + rr * math.sin(phase + math.tau * i / sides), zz)
              for i in range(sides)] for zz, rr in levels]
    faces = [tuple(reversed(range(sides)))]
    for k in range(len(rings) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((k * sides + i, k * sides + j,
                          (k + 1) * sides + j, (k + 1) * sides + i))
    faces.append(tuple(range((len(rings) - 1) * sides, len(rings) * sides)))
    m.add([p for ring in rings for p in ring], faces, mat)
    collar(m, cx, cy, levels[1][0], levels[1][0] + .30, levels[1][1] + .11,
           mat, sides, phase)
    collar(m, cx, cy, levels[2][0], levels[2][0] + .26, levels[2][1] + .09,
           mat, sides, phase)


def dark_panel(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, depth=0.10):
    plan = [(cx + ux * s * w / 2 + nx * e * depth,
             cy + uy * s * w / 2 + ny * e * depth)
            for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.add([(x, y, z) for x, y in plan] + [(x, y, z + h) for x, y in plan],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mat)


def portal_face(m, f, u, z, w, h, void, stone, lod):
    """A deep-looking portal on a solid wall: dark opening and nested orders."""
    prof = [(-w / 2, 0), (w / 2, 0), (w / 2, h * .62), (0, h),
            (-w / 2, h * .62)]
    m.add([f(u + du, z + dz, .03) for du, dz in prof],
          [tuple(range(len(prof)))], void)
    for k in range((3, 1, 1)[lod]):
        s = 1.0 + k * .16
        p = .12 + k * .22
        pts = [(du * s, dz * s) for du, dz in prof]
        for a, b in zip(pts, pts[1:] + pts[:1]):
            m.beam(f(u + a[0], z + a[1], p), f(u + b[0], z + b[1], p),
                   .28 - k * .03, stone)
    # sill step and a tympanum band
    m.beam(f(u - w * .62, z - .1, .2), f(u + w * .62, z - .1, .2), .42,
           stone, depth=.55)
    m.beam(f(u - w * .45, z + h * .52, .16), f(u + w * .45, z + h * .52, .16),
           .22, stone)
    if lod == 0:
        m.add([f(u - w * .55, z + h * 1.08, .06),
               f(u + w * .55, z + h * 1.08, .06),
               f(u, z + h * 1.42, .06)], [(0, 1, 2)], stone)


def rose_face(m, f, u, z, r, void, stone, dress, lod):
    """A large rose: dark glass, tracery and a projecting moulded stone frame."""
    n = (20, 14, 8)[lod]
    m.add([f(u + r * .97 * math.cos(math.tau * i / n),
             z + r * .97 * math.sin(math.tau * i / n), .04)
           for i in range(n)], [tuple(range(n))], void)
    for i in range((16, 6, 0)[lod]):
        a = math.tau * i / max(1, (16, 6, 1)[lod])
        m.beam(f(u, z, .14),
               f(u + r * .88 * math.cos(a), z + r * .88 * math.sin(a), .14),
               .20 if lod == 0 else .30, stone)
    for k in ((.98, .74, .48), (.98,), ())[lod]:
        rr = r * k
        for i in range(n):
            a, b = math.tau * i / n, math.tau * (i + 1) / n
            m.beam(f(u + rr * math.cos(a), z + rr * math.sin(a), .16),
                   f(u + rr * math.cos(b), z + rr * math.sin(b), .16),
                   .16 if lod == 0 else .26, stone)
    # two concentric projecting rings with radial blocks between them
    rings = ((r + .42, .12, .34), (r + .78, .42, .30)) if lod == 0 else \
        ((r + .55, .20, .36),)
    for radius, p, width in rings:
        for i in range(n):
            a, b = math.tau * i / n, math.tau * (i + 1) / n
            m.beam(f(u + radius * math.cos(a), z + radius * math.sin(a), p),
                   f(u + radius * math.cos(b), z + radius * math.sin(b), p),
                   width, stone)
    if lod == 0:
        for i in range(0, n, 2):
            a = math.tau * i / n
            m.beam(f(u + (r + .40) * math.cos(a),
                     z + (r + .40) * math.sin(a), .10),
                   f(u + (r + .80) * math.cos(a),
                     z + (r + .80) * math.sin(a), .44), .24, dress)
    if lod == 0:
        for i in range(0, n, 4):
            a = math.tau * i / n
            m.beam(f(u + (r + .80) * math.cos(a),
                     z + (r + .80) * math.sin(a), .44),
                   f(u + (r + 1.05) * math.cos(a),
                     z + (r + 1.05) * math.sin(a), .58), .20, dress)


def bay_window(m, f, u, z, w, h, void, stone, lod=0):
    """A cheap five-sided pointed bay window: one dark panel, sparse mouldings."""
    prof = [(-w / 2, 0), (w / 2, 0), (w / 2, h * .58), (0, h),
            (-w / 2, h * .58)]
    m.add([f(u + du, z + dz, .05) for du, dz in prof],
          [tuple(range(len(prof)))], void)
    if lod >= 1:
        return
    outline = prof
    for a, b in zip(outline, outline[1:] + outline[:1]):
        m.beam(f(u + a[0], z + a[1], .1), f(u + b[0], z + b[1], .1),
               .17, stone)


def pin_simple(m, x, y, z, w, h, mat, lod):
    """A small four-crocket pinnacle for pier and balustrade heads."""
    m.block(x, y, z, w, w, h * .45, mat, top=(w * .74, w * .74))
    section(m, x, y, [(z + h * .45, w * .55), (z + h * .60, w * .55),
                      (z + h * .87, w * .18), (z + h, .05)],
            mat, (6, 4, 4)[lod], math.pi / 4)
    if lod == 0:
        for k in range(4):
            a = math.tau * k / 4
            ux, uy = math.cos(a), math.sin(a)
            m.beam((x + ux * w * .52, y + uy * w * .52, z + h * .56),
                   (x + ux * w * .58, y + uy * w * .58, z + h * .88),
                   w * .17, mat)


def buttress(m, x, s, y_wall, c, lod):
    """A tiered, battered flying-buttress pier at x, outer face on y_wall."""
    depth = 2.7
    y_out = s * y_wall
    y_in = s * (y_wall - depth)
    ym = (y_in + y_out) / 2
    # battered plinth, projecting 0.25 m past the pier face
    m.block(x, ym + s * .12, BASE, 2.6, depth + .5, 2.6, c.plinth,
            top=(2.25, depth + .35))
    # lower stage to the chapel eave, with a sloped shoulder
    m.block(x, ym, 2.6, 2.25, depth, 4.3, c.pier, top=(1.95, depth - .1))
    # two set-back stages with proud string courses
    for z0, w, z1 in ((6.9, 1.85, CHAPEL_TOP + 1.5),
                      (CHAPEL_TOP + 1.5, 1.55, EAVE - .5)):
        m.block(x, ym, z0, w, depth - .35, z1 - z0, c.pier)
        m.block(x, ym, z0 - .30, w + .32, depth - .15, .36, c.dress)
        if lod == 0:
            m.block(x, y_out - s * .12, z0 + .6, .30, .26, z1 - z0 - 1.2,
                    c.soot)
    # crocketed pinnacle on the pier head
    pin_simple(m, x, y_out - s * .55, EAVE - .5, 1.2, 5.6, c.dress, lod)
    # two clean oblique flyers arcing over the chapel roof to the clerestory
    span = abs(y_out) - NAVE_W / 2
    flyers = ((17.8, 21.4, 1.05, .72), (20.6, 23.0, .90, .58))
    if lod == 1:
        flyers = flyers[:1]
    for lower, upper, width, thick in flyers:
        n = (4, 3, 2)[lod]
        pts = []
        for i in range(n + 1):
            t = i / n
            yy = y_out - s * span * t
            zz = lower + (upper - lower) * math.sin(t * math.pi / 2)
            pts.append((x, yy, zz))
        for a, b in zip(pts, pts[1:]):
            m.beam(a, b, width, c.pier, depth=thick)


def dripmould(m, cx, cy, half, z, c, lod):
    """A two-tier string course with a shadowed drip under a projecting lip."""
    box(m, cx - half, cy - half, cx + half, cy + half, z, z + .22, c.trim)
    box(m, cx - half - .04, cy - half - .04, cx + half + .04, cy + half + .04,
        z + .22, z + .46, c.dress)
    if lod == 0:
        box(m, cx - half - .02, cy - half - .02, cx + half + .02,
            cy + half + .02, z - .16, z, c.soot)


def blind_lancet(m, f, u, z, w, h, c, lod):
    """A deep recessed blind Gothic lancet with a projecting stone order."""
    r, spring = w / 2, z + h * .62
    outline = [(u - r, z), (u + r, z), (u + r, spring), (u, z + h),
               (u - r, spring)]
    m.add([f(a, b, .05) for a, b in outline], [tuple(range(5))], c.dark)
    for a, b in (((u - r, z), (u - r, spring)),
                 ((u + r, z), (u + r, spring)),
                 ((u - r, spring), (u, z + h)),
                 ((u, z + h), (u + r, spring))):
        m.beam(f(*a, .14), f(*b, .14), .16, c.dress)
    # projecting sill and a hood mould over the pointed head
    m.beam(f(u - w * .65, z - .12, .18), f(u + w * .65, z - .12, .18),
           .26, c.dress, depth=.32)
    m.beam(f(u - w * .65, spring, .18), f(u - w * .10, z + h + .26, .18),
           .14, c.dress)
    m.beam(f(u + w * .10, z + h + .26, .18), f(u + w * .65, spring, .18),
           .14, c.dress)


def niche(m, f, u, z, w, h, c, lod):
    """A small canopied wall niche with a gablet and crockets."""
    m.add([f(u - w / 2, z, .10), f(u + w / 2, z, .10),
           f(u + w / 2, z + h * .62, .10), f(u, z + h, .10),
           f(u - w / 2, z + h * .62, .10)],
          [(0, 1, 2, 3, 4)], c.dark)
    m.beam(f(u - w / 2, z, .18), f(u - w / 2, z + h * .62, .18), .12, c.dress)
    m.beam(f(u + w / 2, z, .18), f(u + w / 2, z + h * .62, .18), .12, c.dress)
    m.beam(f(u - w * .72, z + h * .62, .20), f(u, z + h + .34, .20), .14,
           c.dress)
    m.beam(f(u, z + h + .34, .20), f(u + w * .72, z + h * .62, .20), .14,
           c.dress)
    if lod == 0:
        for t in (.25, .55, .85):
            m.beam(f(u - w * .72 + w * 1.44 * t, z + h * .62 + t * h * .34,
                     .22),
                   f(u - w * .72 + w * 1.44 * t, z + h * .62 + t * h * .34,
                     .38), .09, c.dress)


def royal_portal(m, f, u, z, w, h, c, lod):
    """The south Portal Royal: deep orders, gablet, tympanum relief."""
    portal_face(m, f, u, z, w, h, c.dark, c.dress, lod)
    if lod == 0:
        # sculpted tympanum groups inside the recessed field
        for du, hh, pose in ((-w * .26, h * .26, 0), (w * .26, h * .26, 1),
                             (0.0, h * .34, 0)):
            figure(m, f, u + du, z + h * .54, hh, c.trim, lod, pose=pose,
                   depth=.06)
    # projecting gablet with a crocketed raking cornice and a finial cross
    pediment(m, f, w * .70, z + h * .98, h * .58, c.dress, c.trim, depth=.38)
    if lod == 0:
        for side in (-1, 1):
            for i in range(4):
                t = (i + .5) / 4.0
                uu = side * w * .70 * (1 - t)
                zz = z + h * .98 + h * .58 * t
                m.beam(f(uu, zz, .38), f(uu + side * .16, zz + .18, .47), .13,
                       c.trim)
        # oculus in the gable field
        rr = w * .16
        m.add([f(u + rr * .92 * math.cos(math.tau * i / 8),
                  z + h * 1.18 + rr * .92 * math.sin(math.tau * i / 8), .39)
               for i in range(8)], [tuple(range(8))], c.dark)
        for i in range(8):
            a, b = math.tau * i / 8, math.tau * (i + 1) / 8
            m.beam(f(u + rr * math.cos(a), z + h * 1.18 + rr * math.sin(a),
                     .43),
                   f(u + rr * math.cos(b), z + h * 1.18 + rr * math.sin(b),
                     .43), .11, c.trim)
        m.beam(f(u, z + h * 1.52, .40), f(u, z + h * 1.70, .40), .10, c.gold)
        m.beam(f(u - .26, z + h * 1.62, .40), f(u + .26, z + h * 1.62, .40),
               .08, c.gold)
        # flanking niche statues set into a dark canopied niche
        for side in (-1, 1):
            uu = side * (w * .70 + .42)
            m.add([f(uu - .46, z + .40, .055), f(uu + .46, z + .40, .055),
                   f(uu + .46, z + 2.05, .055), f(uu, z + 2.48, .055),
                   f(uu - .46, z + 2.05, .055)],
                  [(0, 1, 2, 3, 4)], c.dark)
            m.beam(f(uu - .46, z + .40, .13), f(uu - .46, z + 2.05, .13),
                   .12, c.dress)
            m.beam(f(uu + .46, z + .40, .13), f(uu + .46, z + 2.05, .13),
                   .12, c.dress)
            m.beam(f(uu - .58, z + 2.05, .13), f(uu, z + 2.62, .13), .13,
                   c.dress)
            m.beam(f(uu, z + 2.62, .13), f(uu + .58, z + 2.05, .13), .13,
                   c.dress)
            m.block(f(uu, z + .30, .22)[0], f(uu, z + .30, .22)[1],
                    z + .30, .56, .40, 2.55, c.dress,
                    top=(.42, .32))
            figure(m, f, uu, z + 2.55, 1.35, c.trim, lod,
                   pose=1 if side > 0 else 0, depth=.20)


def spire(m, cx, cy, c, lod):
    """One west spire: shaft detail, belfry, ribbed octagonal fleche to 81 m."""
    box(m, cx - 4.0, cy - 4.0, cx + 4.0, cy + 4.0, BASE, TOWER_TOP, c.pier)
    # corner buttresses, stepped back in two stages with weathered caps
    for dx in (-1, 1):
        for dy in (-1, 1):
            bx, by = cx + dx * 3.55, cy + dy * 3.55
            mid = TOWER_TOP * .50
            m.block(bx, by, BASE, 1.45, 1.45, mid, c.pier, top=(1.26, 1.26))
            m.block(bx, by, mid, 1.26, 1.26, TOWER_TOP - 3.0 - mid, c.pier,
                    top=(1.08, 1.08))
            m.block(bx, by, mid - .45, 1.58, 1.58, .48, c.dress,
                    top=(1.20, 1.20))
            m.block(bx, by, TOWER_TOP - 3.0, 1.52, 1.52, .42, c.dress,
                    top=(1.10, 1.10))
            if lod == 0:
                m.block(bx, by, 6.0, .30, .30, 18.6, c.soot)
    if lod < 2:
        for f in (.128, .220, .348, .460, .584, .680, .800, .900, .972):
            dripmould(m, cx, cy, 4.24, TOWER_TOP * f, c, lod)
        # deep recessed blind Gothic lancet panelling on all four faces
        if lod == 0:
            zl = TOWER_TOP * .248
            for s in (-1, 1):
                for u in (-2.15, 2.15):
                    blind_lancet(m, face(cx, cy + s * 4.02, zl, 0, s), u,
                                 zl, 1.45, 9.4, c, lod)
                    blind_lancet(m, face(cx + s * 4.02, cy, zl, s, 0), u,
                                 zl, 1.45, 9.4, c, lod)
            # crocketed niches on the string-course stage below the mid window
            zn = TOWER_TOP * .468
            for s in (-1, 1):
                niche(m, face(cx, cy + s * 4.02, zn, 0, s), 0.0, zn, .72,
                      1.85, c, lod)
                niche(m, face(cx + s * 4.02, cy, zn, s, 0), 0.0, zn, .72,
                      1.85, c, lod)
    if lod == 0:
        for s in (-1, 1):
            bay_window(m, face(cx, cy + s * 4.03, 26.0, 0, s), 0.0, 0.0,
                       2.0, 8.5, c.void, c.dress, lod)
            bay_window(m, face(cx + s * 4.03, cy, 26.0, s, 0), 0.0, 0.0,
                       2.0, 8.5, c.void, c.dress, lod)
    # belfry stage: paired louvres per face and a cornice
    box(m, cx - 3.3, cy - 3.3, cx + 3.3, cy + 3.3, TOWER_TOP, BELFRY_TOP,
        c.pier)
    box(m, cx - 3.62, cy - 3.62, cx + 3.62, cy + 3.62, TOWER_TOP - .7,
        TOWER_TOP, c.dress)
    box(m, cx - 3.58, cy - 3.58, cx + 3.58, cy + 3.58, BELFRY_TOP - .55,
        BELFRY_TOP, c.dress)
    for s in (-1, 1):
        for off in (-1.35, 1.35):
            dark_panel(m, cx + off, cy + s * 3.32, 1, 0, 0, s,
                       TOWER_TOP + 2.4, 1.15, 6.2, c.void)
            dark_panel(m, cx + s * 3.32, cy + off, 0, 1, s, 0,
                       TOWER_TOP + 2.4, 1.15, 6.2, c.void)
    for dx, dy in ((-2.7, -2.7), (2.7, -2.7), (2.7, 2.7), (-2.7, 2.7)):
        pin_simple(m, cx + dx, cy + dy, BELFRY_TOP - .5, 1.0, 4.6, c.dress, lod)
    # the spire itself: two-stage taper with arris ribs and collars
    cone(m, cx, cy, BELFRY_TOP, 3.75, SPIRE_TOP - BELFRY_TOP, c.lead, 8,
         math.pi / 8)
    if lod == 0:
        for i in range(8):
            a = math.pi / 8 + math.tau * i / 8
            ux, uy = math.cos(a), math.sin(a)
            for t in (0.08, 0.42, 0.75):
                rr = 3.75 * (1 - t * .92) + .10
                zz = BELFRY_TOP + (SPIRE_TOP - BELFRY_TOP) * t
                m.beam((cx + ux * rr, cy + uy * rr, zz),
                       (cx + ux * rr * .70, cy + uy * rr * .70, zz + 2.8),
                       .19, c.dress, sides=4)
        for a in (0, math.pi / 2, math.pi, 3 * math.pi / 2):
            ux, uy = math.cos(a), math.sin(a)
            m.block(cx + ux * 2.85, cy + uy * 2.85, BELFRY_TOP + 1.2,
                    1.5, 1.15, 2.3, c.dress, top=(.2, .4))
            m.beam((cx + ux * 2.85, cy + uy * 2.85, BELFRY_TOP + 3.7),
                   (cx + ux * 2.95, cy + uy * 2.95, BELFRY_TOP + 5.4),
                   .34, c.lead)
    # gilded finial cross to the cited 81 m apex
    box(m, cx - .10, cy - .10, cx + .10, cy + .10, SPIRE_TOP, APEX, c.gold)
    box(m, cx - .75, cy - .10, cx + .75, cy + .10, APEX - 1.7, APEX - 1.45,
        c.gold)


def fleche(m, cx, cy, c, lod):
    """The crossing fleche: pierced octagonal lantern, ribs, lead spire."""
    z0 = RIDGE - .6
    box(m, cx - 2.9, cy - 2.9, cx + 2.9, cy + 2.9, z0 - 1.0, z0 + .4, c.pier)
    if lod == 0:
        for s in (-1, 1):
            for t in (-2.4, -1.2, 0.0, 1.2, 2.4):
                pin_simple(m, cx + t, cy + s * 2.75, z0 + .4, .42, 1.6,
                           c.dress, 0)
    collar(m, cx, cy, z0 + .2, z0 + .55, 2.6, c.dress)
    section(m, cx, cy, [(z0 + .55, 2.35), (z0 + 4.6, 2.2)], c.pier, 8,
            math.pi / 8)
    if lod < 2:
        for i in range(8):
            a = math.pi / 8 + math.tau * i / 8
            f = face(cx + math.cos(a) * 2.32, cy + math.sin(a) * 2.32,
                     z0 + .9, math.cos(a), math.sin(a))
            c.arch(f, 0.0, 0.0, 1.15, 2.9, pane=c.void)
    collar(m, cx, cy, z0 + 4.25, z0 + 4.6, 2.5, c.dress)
    cone(m, cx, cy, z0 + 4.6, 2.6, 17.5, c.lead, 8, math.pi / 8)
    if lod == 0:
        for i in range(8):
            a = math.pi / 8 + math.tau * i / 8
            ux, uy = math.cos(a), math.sin(a)
            for t in (0.10, 0.45, 0.76):
                rr = 2.35 * (1 - t * .9) + .08
                zz = z0 + 4.6 + 17.5 * t
                m.beam((cx + ux * rr, cy + uy * rr, zz),
                       (cx + ux * rr * .7, cy + uy * rr * .7, zz + 1.5),
                       .12, c.dress)
    m.beam((cx, cy, z0 + 22.1), (cx, cy, z0 + 23.9), .17, c.gold)
    m.beam((cx - .55, cy, z0 + 23.2), (cx + .55, cy, z0 + 23.2), .13, c.gold)


def build(mesh, lod):
    c = Masonry(mesh, lod, stone=(.235, .20, .15), trim=(.285, .248, .19),
                roof=(.125, .13, .135), base=BASE)
    c.wall = material("Weathered Aquitaine limestone", (.235, .20, .15), .93)
    c.pier = material("Soot-streaked buttress stone", (.198, .168, .126), .94)
    c.dress = material("Cream carved dressings", (.285, .248, .19), .90)
    c.plinth = material("Damp plinth stone", (.125, .113, .094), .96)
    c.soot = material("Soot shadow", (.092, .085, .072), .97)
    c.dark = material("Glazing", (.045, .05, .055), .98, double_sided=True)
    c.void = c.dark
    c.roof = material("Dark slate", (.125, .13, .135), .86)
    c.seam = material("Ridge and seams", (.165, .165, .16), .87)
    c.lead = material("Lead roof", (.255, .27, .295), .76)
    c.gold = material("Gilded finial", (.72, .56, .22), .38, .75)
    m = mesh

    # The mapped ring is the chapel/chapel-buttress wall itself: three
    # ear-clipped prisms fill the footprint to the chapel eave, with a damp
    # plinth and a dark lead gutter cap.  Below grade it doubles as the yard
    # slab, so the plan check measures the true ring instead of a fan.
    if lod == 0:
        prism_ring(m, RING, BASE, 1.6, c.plinth)
        prism_ring(m, RING, 1.6, CHAPEL_TOP - .25, c.wall)
        prism_ring(m, RING, CHAPEL_TOP - .25, CHAPEL_TOP, c.roof)
    else:
        prism_ring(m, RING, BASE, CHAPEL_TOP, c.wall)

    # Nave with its clerestory and the big slate roof.
    box(m, NAVE_X0, -NAVE_W / 2, NAVE_X1, NAVE_W / 2, BASE, EAVE, c.wall)
    gable_x(m, NAVE_X0, TRAN_X1, -NAVE_W / 2 - .35, NAVE_W / 2 + .35,
            EAVE - .2, RIDGE, c.roof)
    if lod == 0:
        for x in range(int(NAVE_X0) + 2, int(TRAN_X1) - 1, 5):
            m.beam((x, 0, RIDGE - .05), (x, 0, RIDGE + .55), .16, c.dress,
                   sides=5)
    # roof seam rolls down both slopes
    if lod == 0:
        for x in range(int(NAVE_X0) + 3, int(CHOIR_X1), 7):
            for s in (-1, 1):
                m.beam((x, s * (NAVE_W / 2 + .35), EAVE - .3),
                       (x, 0, RIDGE - .05), .10, c.seam)

    # Aisle gables on the chapel deck, following the mapped wall depth.
    bays = []
    for a0, a1 in ((NAVE_X0, TRAN_X0 - .9), (TRAN_X1 + .9, CHOIR_X1)):
        x = a0 + 3.0 if a0 == NAVE_X0 else a0 + .6
        while x < a1 - 1.2:
            b = min(x + 6.2, a1)
            bays.append((x, b, a0 < TRAN_X0))
            x = b
    for x0, x1, _ in bays:
        for s in (-1, 1):
            y_out = side_wall_y(RING, x0, x1, s)
            if y_out is None or y_out < NAVE_W / 2 + .9:
                continue
            chapel_roof(m, x0, x1, NAVE_W / 2, y_out, s, CHAPEL_TOP - .05,
                        CHAPEL_TOP + 2.1, c.roof, c.seam, lod)

    # Transept: a broad cross arm with stone gable ends and deep roses.
    box(m, TRAN_X0, -25.2, TRAN_X1, 25.2, BASE, EAVE, c.wall)
    gable_y(m, TRAN_X0 - .3, TRAN_X1 + .3, -25.2, 25.2, EAVE - .2,
            RIDGE + .6, c.roof)
    xm = (TRAN_X0 + TRAN_X1) / 2
    for s in (-1, 1):
        prof = [(TRAN_X0 + .2, EAVE - .2), (TRAN_X1 - .2, EAVE - .2),
                (xm, RIDGE + .4)]
        m.prism([(x, s * 25.2, z) for x, z in prof],
                [(x, s * 25.6, z) for x, z in prof], c.wall)
    if lod < 2:
        for s in (-1, 1):
            f = face(xm, s * 25.62, 0, 0, s)
            if s < 0:
                rose_face(m, f, 0.0, 25.6, 4.3, c.dark, c.dress, c.dress, lod)
                royal_portal(m, f, 0.0, .3, 4.3, 7.2, c, lod)
            else:
                portal_face(m, f, 0.0, .3, 4.3, 7.2, c.dark, c.dress, lod)
            if lod == 0:
                m.beam((xm, s * 25.68, RIDGE - 2.4),
                       (xm, s * 25.68, RIDGE + .5), .18, c.dress)
                m.beam((xm - .6, s * 25.68, RIDGE - 1.8),
                       (xm + .6, s * 25.68, RIDGE - 1.8), .14, c.dress)

    # Crossing fleche: a pierced octagonal lantern and spire over the ridge.
    fleche(m, xm, 0.0, c, lod)

    # Choir: the same two-stage section as the nave.
    box(m, CHOIR_X0, -NAVE_W / 2, CHOIR_X1, NAVE_W / 2, BASE, EAVE, c.wall)
    gable_x(m, CHOIR_X0, CHOIR_X1, -NAVE_W / 2 - .35, NAVE_W / 2 + .35,
            EAVE - .2, RIDGE, c.roof)

    # The five-sided chevet with radiating piers and windows.
    # The chevet follows the mapped east end: it narrows and is offset south
    # of the envelope axis, so the polygon is inset from the ring at every
    # vertex instead of the old symmetric 6-gon that projected outside it.
    apse = [(48.0, -20.5), (52.0, -18.0), (56.0, -10.5), (60.0, -9.0),
            (63.2, -6.2), (63.8, -2.0), (62.5, 1.2), (58.0, 1.8),
            (52.0, 11.0), (48.0, 12.5)]
    na = len(apse)
    m.prism([(x, y, BASE) for x, y in apse],
            [(x, y, EAVE - 1.0) for x, y in apse], c.wall)
    m.add([(x, y, EAVE - 1.0) for x, y in apse]
          + [(55.0, -4.0, APSE_TOP)],
          [(i, (i + 1) % na, na) for i in range(na)], c.lead)
    if lod < 2:
        acx = sum(p[0] for p in apse) / na
        acy = sum(p[1] for p in apse) / na
        for i in range(na):
            ax, ay = apse[i]
            bx, by = apse[(i + 1) % na]
            ex, ey = bx - ax, by - ay
            length = math.hypot(ex, ey)
            nx, ny = ey / length, -ex / length
            mx, my = (ax + bx) / 2, (ay + by) / 2
            if (mx - acx) * nx + (my - acy) * ny < 0:
                nx, ny = -nx, -ny
            if i < na - 1:
                bay_window(m, face(mx + nx * .06, my + ny * .06, 4.6,
                                   nx, ny), 0.0, 0.0, min(length * .62, 3.4),
                           7.2, c.dark, c.dress, lod)
            px, py = mx + nx * .9, my + ny * .9
            m.block(px, py, BASE, 2.3, 2.3, 2.5, c.plinth, top=(1.9, 1.9))
            m.block(px, py, 2.5, 1.85, 1.85, CHAPEL_TOP + 5.0, c.pier,
                    top=(1.45, 1.45))
            for z in (8.0, 13.0):
                m.block(px, py, z, 2.05, 2.05, .35, c.dress)
            pin_simple(m, px, py, CHAPEL_TOP + 5.0, 1.0, 4.0, c.dress, lod)

    # West front: a screen wall between the two towers, with the deep rose
    # and three recessed portals.
    box(m, FRONT - 4.0, -14.0, FRONT, 14.0, BASE, 34.0, c.wall)
    box(m, FRONT - 4.3, -14.3, FRONT + .3, 14.3, 0.0, 1.7, c.plinth)
    gable_y(m, FRONT - 4.3, FRONT + .3, -14.3, 14.3, 33.8, 40.0, c.roof)
    if lod < 2:
        f = face(FRONT - 4.05, 0.0, 0.0, -1, 0)
        rose_face(m, f, 0.0, 27.4, 4.9, c.dark, c.dress, c.dress, lod)
        for cy, w, h in ((-8.6, 4.2, 7.4), (0.0, 5.2, 8.8), (8.6, 4.2, 7.4)):
            portal_face(m, f, cy, .3, w, h, c.dark, c.dress, lod)
        for z in (13.2, 15.3, 32.0):
            box(m, FRONT - 4.45, -13.6, FRONT - 3.9, 13.6, z, z + .5, c.dress)
        if lod == 0:
            for cy in range(-12, 13, 2):
                m.beam((FRONT - 4.5, cy, 15.9), (FRONT - 4.5, cy, 17.6),
                       .55, c.dress, sides=5, end_width=.42)

    # Twin west towers, spires and finials.
    for s in (-1, 1):
        spire(m, -60.0, s * 9.5, c, lod)

    # Buttress piers and chapel windows along the nave and choir.
    if lod < 2:
        pitch = 6.2
        for a0, a1 in ((NAVE_X0, TRAN_X0), (TRAN_X1, CHOIR_X1)):
            x = a0 + 3.0
            while x < a1 - 1.0:
                for s in (-1, 1):
                    y = side_wall_y(RING, x - 1.2, x + 1.2, s)
                    if y and y > 3.5:
                        buttress(m, x, s, y, c, lod)
                x += pitch
        for x0, x1, _ in bays:
            for s in (-1, 1):
                y = side_wall_y(RING, x0 + .5, x1 - .5, s)
                if y and y > NAVE_W / 2 + .5:
                    bay_window(m, face((x0 + x1) / 2, s * (y - .04), 2.6,
                                       0, s), 0.0, 0.0, 3.2, 7.4,
                               c.dark, c.dress, lod)
    # transept corner turrets / pinnacles
    if lod == 0:
        for x, y in ((TRAN_X0 - .6, -25.6), (TRAN_X0 - .6, 25.6),
                     (TRAN_X1 + .6, -25.6), (TRAN_X1 + .6, 25.6)):
            pin_simple(m, x, y, EAVE - .5, 1.1, 4.4, c.dress, lod)
    # clerestory windows between the flyer landings
    if lod == 0:
        x = NAVE_X0 + 6.0
        while x < NAVE_X1 - 2.0:
            for s in (-1, 1):
                bay_window(m, face(x, s * (NAVE_W / 2), 14.5, 0, s),
                           0.0, 0.0, 2.2, 7.0, c.dark, c.dress, lod)
            x += 6.2


if __name__ == "__main__":
    export("bordeaux-cathedral", SIZE, build)
