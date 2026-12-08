"""Capitole de Toulouse, the 1750-60 pink-brick Neoclassical facade.

relation/367073 in the pinned France extract (building=public, name
"Capitole", OSM height=25, wikidata Q2351013).  The 135 m pink-brick-and-stone
facade by Guillaume Cammas dates 1750-60, with eight Caunes-Minervois rose
marble columns for the eight capitouls, an open stone attic balustrade with
pilaster-aligned piers, and sculpted roofline allegorical statues and pediment
crest (PD Capitole de Toulouse 4.jpg); the 1873 Viollet-le-Duc belfry is on the
courtyard side and is not modelled.  The 1944 exterior is the standing facade.

The OSM relation's minimum rectangle is 108.37 x 56.51 m, because the mapped
outer ring covers the central block and not the two end pavilions.  The brief
and the sources give the full facade as 135 m, so the landmark uses a measured
manual box 135.0 x 56.5 m on the same centre and heading (43.604473,
1.444252; 347.907 deg); the model includes the central and end pavilions.  The
hidden yard slab fills the manual ring below grade for the plan check.

Frame: model_placement's manual-box frame (origin = box centre, +X bearing
347.91 deg roughly north along the facade, +Y west-southwest towards Place du
Capitole).  The facade is the +Y side; the rear range is -Y.  Footings 3 m.

Round 15 (model-only polish, wave 25A): the thin post-and-rail attic becomes a
carved stone balustrade of vase-shaped balusters between moulded die piers,
with a continuous plinth/coping and spaced urn/statue plinth piers; the
ground-floor rustication is cut as deep alternating stone courses; the eight
marble columns are tapered, fluted and capitaled; the central pediment gains a
projecting dentilled raking cornice and a sculpted tympanum trophy; the window
axes gain alternating triangular/segmental pediments, moulded sills and
lintels; the ground-floor arches gain nested archivolts and keystones; and the
brick is deepened toward a salmon terracotta while the dressings are lightened,
so the stone trim reads crisply under the noon sun.  Footprint, heading and
pivot are unchanged.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (135.0, 56.5)
BASE = -3.0
LENGTH = 135.0
DEPTH = 56.5
FRONT = DEPTH / 2       # 28.25 m, the facade plane
CORNICE = 20.0
BALUSTRADE = 22.1
PAV_HALF = 18.0
END_HALF = 11.0
END_X = LENGTH / 2 - END_HALF


def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def panel(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, depth=0.10):
    plan = [(cx + ux * s * w / 2 + nx * e * depth,
             cy + uy * s * w / 2 + ny * e * depth)
            for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.add([(x, y, z) for x, y in plan] + [(x, y, z + h) for x, y in plan],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mat)


def arch_panel(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, depth=0.10, n=5):
    r = w / 2
    spring = max(.1, h - r)
    prof = [(-r, 0), (r, 0), (r, spring)]
    prof += [(r * math.cos(math.pi * i / (2 * n)),
              spring + r * math.sin(math.pi * i / (2 * n)))
             for i in range(1, n + 1)]
    prof += [(-u, v) for u, v in reversed(prof[2:])]
    plan = [(cx + ux * u + nx * depth, cy + uy * u + ny * depth) for u, v in prof]
    m.add([(x, y, z + v) for (x, y), (_, v) in zip(plan, prof)],
          [tuple(range(len(plan)))], mat)


def archivolt(m, cx, cy, ux, uy, nx, ny, z, w, spring, mat, *, rings=2,
              n=6, width=.28):
    """Nested semicircular stone orders round an arched opening."""
    r = w / 2
    for k in range(1, rings + 1):
        rr = r + k * .34
        d = .02 + k * .07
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


def lathe(m, cx, cy, levels, segs, mat, *, phase=0.0, smooth=False):
    """A closed stacked-ring solid (columns, baluster vases, urns)."""
    rings = [[(cx + r * math.cos(phase + math.tau * i / segs),
               cy + r * math.sin(phase + math.tau * i / segs), z)
              for i in range(segs)] for z, r in levels]
    start = len(m.verts)
    for ring in rings:
        m.verts.extend(ring)
    faces = []
    for k in range(len(rings) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j, (k + 1) * segs + j,
                          (k + 1) * segs + i))
    faces.append(tuple(reversed(range(segs))))
    top = (len(rings) - 1) * segs
    faces.append(tuple(top + i for i in range(segs)))
    m.add_faces(start, faces, mat, smooth=smooth)


def baluster(m, x, y, z0, z1, mat, lod):
    """A carved vase-shaped stone baluster between plinth and coping."""
    h = z1 - z0
    if lod >= 2:
        box(m, x - .14, y - .14, x + .14, y + .14, z0, z1, mat)
        return
    segs = 6 if lod == 0 else 4
    box(m, x - .17, y - .17, x + .17, y + .17, z0, z0 + .10 * h / .9, mat)
    levels = [(z0 + .10 * h / .9, .105),
              (z0 + .22 * h / .9, .155),
              (z0 + .42 * h / .9, .175),
              (z0 + .62 * h / .9, .145),
              (z0 + .78 * h / .9, .095),
              (z0 + .88 * h / .9, .115)]
    lathe(m, x, y, levels, segs, mat, phase=math.pi / segs)
    box(m, x - .19, y - .19, x + .19, y + .19, z0 + .88 * h / .9, z1, mat)


def statue(m, cx, cy, z0, h, w, stone_mat, dress_mat, *, arm_side=0):
    """Classical sculpted roofline statue (draped figure on carved pedestal)."""
    box(m, cx - w * 0.65, cy - w * 0.55, cx + w * 0.65, cy + w * 0.55,
        z0, z0 + h * 0.20, stone_mat)
    box(m, cx - w * 0.44, cy - w * 0.36, cx + w * 0.44, cy + w * 0.36,
        z0 + h * 0.20, z0 + h * 0.56, dress_mat)
    box(m, cx - w * 0.50, cy - w * 0.32, cx + w * 0.50, cy + w * 0.32,
        z0 + h * 0.56, z0 + h * 0.80, dress_mat)
    box(m, cx - w * 0.24, cy - w * 0.22, cx + w * 0.24, cy + w * 0.22,
        z0 + h * 0.80, z0 + h * 0.96, dress_mat)
    if arm_side:
        ax = cx + arm_side * w * 0.48
        box(m, ax - w * 0.16, cy - w * 0.16, ax + w * 0.16, cy + w * 0.16,
            z0 + h * 0.64, z0 + h * 1.06, dress_mat)


def urn(m, cx, cy, z0, h, w, stone_mat, dress_mat):
    """Carved stone rooftop urn / trophy finial atop a balustrade pier."""
    box(m, cx - w * 0.56, cy - w * 0.52, cx + w * 0.56, cy + w * 0.52,
        z0, z0 + h * 0.18, stone_mat)
    box(m, cx - w * 0.34, cy - w * 0.32, cx + w * 0.34, cy + w * 0.32,
        z0 + h * 0.18, z0 + h * 0.30, stone_mat)
    lathe(m, cx, cy, [(z0 + h * 0.30, w * .33), (z0 + h * 0.42, w * .44),
                      (z0 + h * 0.58, w * .46), (z0 + h * 0.72, w * .38),
                      (z0 + h * 0.80, w * .24)], 6, dress_mat,
          phase=math.pi / 6)
    box(m, cx - w * 0.18, cy - w * 0.17, cx + w * 0.18, cy + w * 0.17,
        z0 + h * 0.80, z0 + h * 1.0, dress_mat)


def balustrade_bay(m, x0, x1, y, z0, z1, dress, stone, shadow, lod):
    """Open stone attic balustrade bay between two piers with carved balusters."""
    box(m, x0, y - 0.36, x1, y + 0.36, z0, z0 + 0.34, stone)
    box(m, x0, y - 0.38, x1, y + 0.38, z1 - 0.38, z1, dress)
    # recessed dark shadow slot behind the balusters so the rhythm reads
    box(m, x0 + 0.10, y - 0.34, x1 - 0.10, y - 0.14, z0 + 0.34, z1 - 0.38,
        shadow)
    if lod >= 2:
        box(m, x0 + .10, y - .28, x1 - .10, y - .12, z0 + .34, z1 - .38, dress)
        return
    pitch = .82 if lod == 0 else 1.45
    n_bal = max(1, int((x1 - x0) / pitch))
    for i in range(n_bal):
        bx = x0 + (x1 - x0) * (i + .5) / n_bal
        baluster(m, bx, y, z0 + .34, z1 - .38, dress, lod)
    # a slender intermediate die pier at the bay centre on the long bays
    if x1 - x0 > 5.4:
        bx = (x0 + x1) / 2
        box(m, bx - .26, y - .34, bx + .26, y + .38, z0 + .10,
            z1 - .05, stone)
        box(m, bx - .34, y - .38, bx + .34, y + .38, z1 - .20, z1 - .02,
            dress)


def column(m, x, y, z0, z1, marble, dress, lod):
    """A tapered, faintly fluted Caunes-Minervois rose-marble column."""
    if lod >= 2:
        box(m, x - .62, y - .62, x + .62, y + .62, z0, z1, marble)
        box(m, x - .86, y - .86, x + .86, y + .86, z1 - .5, z1, dress)
        return
    segs = 16 if lod == 0 else 8
    box(m, x - .96, y - .96, x + .96, y + .96, z0, z0 + .22, dress)
    box(m, x - .82, y - .82, x + .82, y + .82, z0 + .22, z0 + .40, dress)
    lathe(m, x, y, [(z0 + .40, .70), (z0 + .55, .74), (z0 + .80, .72)],
          segs, dress)
    lathe(m, x, y, [(z0 + .80, .66), (z0 + (z1 - z0) * .55, .58),
                    (z1 - .85, .50)], segs, marble, phase=math.pi / segs)
    if lod == 0:
        # shallow flute lines on the visible front half
        for k in (-3, -1, 1, 3):
            a = math.pi * (0.5 + k / 12.0)
            for t in (0.2, 0.5, 0.78):
                rr = .66 - .16 * t
                z = z0 + .9 + (z1 - z0 - 1.8) * t
                m.beam((x + rr * math.cos(a), y + rr * math.sin(a), z),
                       (x + (rr - .04) * math.cos(a),
                        y + (rr - .04) * math.sin(a), z),
                       .05, dress)
    lathe(m, x, y, [(z1 - .85, .48), (z1 - .72, .54), (z1 - .60, .66),
                    (z1 - .48, .70)], segs, dress)
    box(m, x - .80, y - .80, x + .80, y + .80, z1 - .48, z1 - .10, dress)
    box(m, x - .92, y - .92, x + .92, y + .92, z1 - .10, z1, dress)
    if lod == 0:
        for s in (-1, 1):
            box(m, x + s * .70 - .14, y - .74, x + s * .70 + .14, y + .20,
                z1 - .58, z1 - .36, dress)


def window_pediment(m, x, z, w, h, dress, stone, lod, *, triangular, y):
    """Moulded sill, lintel, console brackets and a triangular/segmental head."""
    box(m, x - w / 2 - .48, y - .02, x + w / 2 + .48, y + .18, z - .42, z,
        dress)
    box(m, x - w / 2 - .42, y - .02, x + w / 2 + .42, y + .16, z + h,
        z + h + .28, dress)
    if lod == 0:
        for s in (-1, 1):
            bx = x + s * (w / 2 - .10)
            box(m, bx - .12, y - .02, bx + .12, y + .18, z + h - .12,
                z + h + .20, stone)
    if triangular:
        apex_z = z + h + .95
        m.beam((x - w / 2 - .52, y + .16, z + h + .28),
               (x, y + .16, apex_z), .26, dress, depth=.34)
        m.beam((x, y + .16, apex_z),
               (x + w / 2 + .52, y + .16, z + h + .28), .26, dress,
               depth=.34)
        m.beam((x - w / 2 - .52, y + .16, z + h + .28),
               (x + w / 2 + .52, y + .16, z + h + .28), .22, dress,
               depth=.20)
        if lod == 0:
            box(m, x - w / 2 * .42, y + .01, x + w / 2 * .42, y + .10,
                z + h + .30, z + h + .62, stone)
    else:
        n = 4
        pts = []
        for i in range(n + 1):
            t = i / n
            pts.append((x + (t - .5) * (w + 1.0), y + .16,
                        z + h + .30 + math.sin(math.pi * t) * .78))
        for a, b in zip(pts, pts[1:]):
            m.beam(a, b, .24, dress, depth=.32)
        m.beam((x - w / 2 - .52, y + .16, z + h + .28),
               (x + w / 2 + .52, y + .16, z + h + .28), .20, dress,
               depth=.18)


def build(mesh, lod):
    # Noon-calibrated deep salmon-terracotta brick, Caunes-Minervois rose
    # marble columns, warm cream stone, so the white trim pops crisply.
    brick = material("Capitole brick", (.285, .108, .072), .93)
    stone = material("Capitole stone", (.50, .455, .36), .90)
    dress = material("Capitole dressings", (.60, .555, .465), .86)
    marble = material("Caunes-Minervois rose marble", (.46, .34, .29), .84)
    roof = material("Capitole roof", (.22, .185, .155), .86)
    void = material("Capitole glazing", (.045, .050, .055), .98,
                    double_sided=True)
    shadow = material("Rustication shadow", (.105, .085, .068), .97)
    yard = material("Capitole yard", (.28, .26, .22), .97)
    m = mesh

    # Hidden yard slab on the manual ring.
    box(m, -LENGTH / 2, -DEPTH / 2, LENGTH / 2, DEPTH / 2, BASE, -0.10, yard)

    # Main range: ground-floor stone band, two brick storeys, projecting cornice.
    box(m, -LENGTH / 2, -DEPTH / 2, LENGTH / 2, FRONT, BASE, CORNICE, brick)
    box(m, -LENGTH / 2, FRONT - .35, LENGTH / 2, FRONT + .05, 0.0, 5.2, stone)
    box(m, -LENGTH / 2, FRONT - .25, LENGTH / 2, FRONT + .18, 5.2, 5.8, dress)
    box(m, -LENGTH / 2, FRONT - .28, LENGTH / 2, FRONT + .38,
        CORNICE - .85, CORNICE, dress)
    for z in (5.2, 11.8):
        box(m, -LENGTH / 2, FRONT - .22, LENGTH / 2, FRONT + .18, z, z + .55,
            dress)

    # Deep rusticated ground-floor banding: alternating projecting stone
    # courses with recessed joints and a dark shadow groove behind.
    if lod == 0:
        box(m, -LENGTH / 2, FRONT - .16, LENGTH / 2, FRONT + .02, 0.0, 5.2,
            shadow)
        block = 1.32
        for course in range(4):
            z0 = 0.40 + course * 1.18
            offset = 0.66 if course % 2 else 0.0
            n = int(LENGTH / block)
            for i in range(n):
                x0 = -LENGTH / 2 + i * block - offset
                if x0 < -LENGTH / 2 - .1 or x0 + block > LENGTH / 2 + .1:
                    continue
                xa, xb = max(x0, -LENGTH / 2), min(x0 + block, LENGTH / 2)
                box(m, xa + .05, FRONT + .02, xb - .05, FRONT + .16,
                    z0, z0 + 1.04, stone)
        # quoin-like alternating jambs at the band ends
        for sx in (-1, 1):
            x = sx * (LENGTH / 2 - .55)
            for z in range(-3, 5):
                box(m, x - .28, FRONT + .02, x + .28, FRONT + .24,
                    2.0 + z * .62, 2.6 + z * .62, dress)

    # Low hipped roof behind the balustrade.
    x0, x1 = -LENGTH / 2 + .6, LENGTH / 2 - .6
    y0, y1 = -DEPTH / 2 + .6, FRONT - .2
    zr = CORNICE + 2.6
    m.add([(x0, y0, CORNICE), (x1, y0, CORNICE), (x1, y1, CORNICE),
           (x0, y1, CORNICE), (x0 + 6.0, 0.0, zr), (x1 - 6.0, 0.0, zr)],
          [(0, 1, 5, 4), (3, 2, 5, 4), (0, 4, 3), (1, 2, 5)], roof)
    if lod == 0:
        m.beam((x0 + 6.0, 0.0, zr + .05), (x1 - 6.0, 0.0, zr + .05), .24,
               dress, depth=.18)
        for x in range(int(x0) + 8, int(x1) - 4, 9):
            for s in (-1, 1):
                m.beam((x, s * (y1 + (y0 - y1) * .18), CORNICE + .3),
                       (x, 0.0, zr - .05), .09, dress)

    # Central pavilion, eight Caunes-Minervois rose-marble columns, entablature & pediment.
    box(m, -PAV_HALF, FRONT, PAV_HALF, FRONT + 4.5, BASE, 23.6, brick)
    box(m, -PAV_HALF - .2, FRONT + 4.3, PAV_HALF + .2, FRONT + 4.8,
        0.0, 5.2, stone)
    # projecting portico platform and steps, seated on the pavilion base
    box(m, -PAV_HALF - .15, FRONT + 4.3, PAV_HALF + .15, FRONT + 6.45,
        BASE, 4.55, stone)
    box(m, -PAV_HALF - .05, FRONT + 4.35, PAV_HALF + .05, FRONT + 6.45,
        4.55, 4.95, dress)
    box(m, -PAV_HALF + .05, FRONT + 4.4, PAV_HALF - .05, FRONT + 6.45,
        4.95, 5.2, stone)
    for i in range(8):
        x = -14.0 + i * 4.0
        column(m, x, FRONT + 5.5, 5.2, 18.0, marble, dress, lod)
        box(m, x - 1.02, FRONT + 4.55, x + 1.02, FRONT + 6.45, 5.2, 5.8,
            dress)
    # Layered entablature and pediment (triangular prism + projecting raking cornice)
    box(m, -PAV_HALF - .5, FRONT + 3.8, PAV_HALF + .5, FRONT + 6.42,
        18.0, 19.6, stone)
    box(m, -PAV_HALF - .7, FRONT + 4.2, PAV_HALF + .7, FRONT + 6.64,
        19.2, 19.7, dress)
    px0, px1, py0, py1 = -PAV_HALF - .5, PAV_HALF + .5, FRONT + 4.2, FRONT + 6.3
    m.add([(px0, py0, 19.6), (px1, py0, 19.6), (0.0, py0, 25.0),
           (px0, py1, 19.6), (px1, py1, 19.6), (0.0, py1, 25.0)],
          [(0, 1, 2), (5, 4, 3), (0, 2, 5, 3), (2, 1, 4, 5)], stone)
    # Projecting 3D raking cornice with a dentil course framing the tympanum.
    m.beam((px0 - 0.3, py1 + 0.06, 19.65), (0.0, py1 + 0.06, 25.15), 0.64,
           dress, depth=0.90)
    m.beam((px1 + 0.3, py1 + 0.06, 19.65), (0.0, py1 + 0.06, 25.15), 0.64,
           dress, depth=0.90)
    if lod == 0:
        for i in range(18):
            t = i / 17.0
            for s in (-1, 1):
                xx = s * (2.2 + t * (abs(px0) - 2.2))
                zz = 19.65 + t * 5.5
                box(m, xx - .12, py1 + .40, xx + .12, py1 + .55,
                    zz - .16, zz, dress)

    # Clock & sculpted trophy relief in the pediment tympanum.
    if lod < 2:
        n = (14, 10, 8)[lod]
        cz, r = 22.1, 1.35
        m.add([(0.0 + r * math.cos(math.tau * i / n), py1 + 0.30,
                cz + r * math.sin(math.tau * i / n)) for i in range(n)],
              [tuple(range(n))], void)
        for i in range(n):
            a, b = math.tau * i / n, math.tau * (i + 1) / n
            m.beam((r * math.cos(a), py1 + 0.28, cz + r * math.sin(a)),
                   (r * math.cos(b), py1 + 0.28, cz + r * math.sin(b)),
                   .16, dress)
        # raised central cartouche/trophy in front of the clock
        box(m, -1.5, py1 + 0.34, 1.5, py1 + 0.48, 19.9, 21.2, dress)
        box(m, -1.15, py1 + 0.44, 1.15, py1 + 0.58, 21.2, 23.1, dress)
        m.add([(-1.15, py1 + 0.44, 23.1), (1.15, py1 + 0.44, 23.1),
               (0.0, py1 + 0.44, 24.0)],
              [(0, 1, 2)], dress)
        for s in (-1, 1):
            # reclining allegorical figures and swags on the raking slopes
            box(m, s * 3.1 - 1.5, py1 + 0.04, s * 3.1 + 1.5, py1 + 0.26,
                20.1, 21.7, dress)
            box(m, s * 5.7 - 1.25, py1 + 0.02, s * 5.7 + 1.25, py1 + 0.22,
                20.0, 21.0, dress)
            if lod == 0:
                for k in range(3):
                    m.beam((s * (4.0 + k * .6), py1 + .16, 19.7),
                           (s * (4.3 + k * .6), py1 + .16, 20.4 + k * .35),
                           .18, dress)

    # --- ROOFLINE STATUES & PEDIMENT CREST ---
    py_st = FRONT + 5.3
    box(m, -4.4, py_st - 0.75, 4.4, py_st + 0.75, 23.6, 25.1, stone)
    box(m, -3.4, py_st - 0.65, 3.4, py_st + 0.65, 25.1, 26.5, dress)
    box(m, -1.8, py_st - 0.55, 1.8, py_st + 0.55, 26.5, 27.9, dress)
    box(m, -0.75, py_st - 0.45, 0.75, py_st + 0.45, 27.9, 28.7, dress)
    if lod < 2:
        for sx in (-1, 1):
            box(m, sx * 3.1 - 0.9, py_st - 0.5, sx * 3.1 + 0.9, py_st + 0.5,
                24.2, 26.0, dress)
        for sx in (-1, 1):
            px_c = sx * 14.2
            box(m, px_c - 1.35, py_st - 0.85, px_c + 1.35, py_st + 0.85,
                20.2, 22.8, stone)
            statue(m, px_c, py_st, 22.8, 3.4, 1.55, stone, dress, arm_side=sx)
            px_o = sx * 18.0
            box(m, px_o - 0.85, FRONT + 3.6, px_o + 0.85, FRONT + 5.0,
                20.0, 22.6, stone)
            urn(m, px_o, FRONT + 4.3, 22.6, 2.0, 1.15, stone, dress)

    # End pavilions with curved segmental pediments, attic balustrades & corner statues
    for sx in (-1, 1):
        cx = sx * (LENGTH / 2 - END_HALF)
        box(m, cx - END_HALF, FRONT, cx + END_HALF, FRONT + 2.5,
            BASE, 23.0, brick)
        box(m, cx - END_HALF - .2, FRONT + 2.3, cx + END_HALF + .2,
            FRONT + 3.0, 0.0, 5.2, stone)
        box(m, cx - END_HALF - .25, FRONT + 2.2, cx + END_HALF + .25,
            FRONT + 2.9, 22.2, 23.0, dress)
        for i in range(5):
            u0 = -4.0 + 1.6 * i
            u1 = u0 + 1.6
            h = 1.1 + 1.5 * math.sin(math.pi * (i + .5) / 5)
            box(m, cx + u0, FRONT + 1.6, cx + u1, FRONT + 2.6,
                22.9, 22.9 + h, stone)
        if lod < 2:
            urn(m, cx, FRONT + 2.1, 25.3, 1.85, 1.25, stone, dress)
            for dx_u in (-END_HALF + 1.3, END_HALF - 1.3):
                box(m, cx + dx_u - 0.75, FRONT + 1.6, cx + dx_u + 0.75,
                    FRONT + 2.6, 22.9, 24.4, stone)
                urn(m, cx + dx_u, FRONT + 2.1, 24.4, 1.75, 1.05, stone, dress)
            balustrade_bay(m, cx - END_HALF + 2.05, cx - 4.0,
                           FRONT + 2.1, 23.0, 24.3, dress, stone, shadow, lod)
            balustrade_bay(m, cx + 4.0, cx + END_HALF - 2.05,
                           FRONT + 2.1, 23.0, 24.3, dress, stone, shadow, lod)

    # Windows on the two end pavilions (two bays per storey).
    if lod < 2:
        for sx in (-1, 1):
            cx = sx * (LENGTH / 2 - END_HALF)
            for zs, h, w in ((6.4, 5.4, 2.2), (12.6, 5.0, 2.0)):
                for dx in (-5.0, 5.0):
                    x = cx + dx
                    panel(m, x, FRONT + 2.54, 1, 0, 0, 1, zs, w, h, void)
                    if lod == 0:
                        window_pediment(m, x, zs, w, h, dress, stone, lod,
                                        triangular=(zs > 10), y=FRONT + 2.62)
                        box(m, x - w / 2 - .45, FRONT + 2.4, x - w / 2,
                            FRONT + 2.62, zs, zs + h, dress)
                        box(m, x + w / 2, FRONT + 2.4, x + w / 2 + .45,
                            FRONT + 2.62, zs, zs + h, dress)

    # Windows: two storeys, stone surrounds, 18 bays between the pavilions.
    if lod < 2:
        for row, (zs, h, w) in enumerate(((6.4, 5.4, 2.4), (12.6, 5.0, 2.2))):
            for i in range(18):
                x = -LENGTH / 2 + 7.0 + i * 7.0
                if abs(x) < PAV_HALF + 2.0 or abs(x) > LENGTH / 2 - END_HALF:
                    continue
                panel(m, x, FRONT + .04, 1, 0, 0, 1, zs, w, h, void)
                if lod == 0:
                    window_pediment(m, x, zs, w, h, dress, stone, lod,
                                    triangular=(row == 1), y=FRONT + .14)
                    box(m, x - w / 2 - .5, FRONT - .02, x - w / 2,
                        FRONT + .14, zs, zs + h, dress)
                    box(m, x + w / 2, FRONT - .02, x + w / 2 + .5,
                        FRONT + .14, zs, zs + h, dress)
        # ground floor: tall arched openings with archivolts and keystones
        for i in range(14):
            x = -LENGTH / 2 + 9.0 + i * 9.0
            if abs(x) < PAV_HALF or abs(x) > LENGTH / 2 - END_HALF:
                continue
            arch_panel(m, x, FRONT + .19, 1, 0, 0, 1, 0.5, 3.6, 4.4, void,
                       depth=.02)
            if lod == 0:
                archivolt(m, x, FRONT + .24, 1, 0, 0, 1, .5, 3.6, 2.6,
                          stone, rings=2, n=5, width=.24)
                box(m, x - .22, FRONT + .16, x + .22, FRONT + .30, 4.0,
                    4.55, dress)
                for s in (-1, 1):
                    box(m, x + s * 1.95 - .18, FRONT + .16,
                        x + s * 1.95 + .18, FRONT + .30, .5, 1.1, dress)

    # --- ATTIC BALUSTRADE & ROOFLINE URNS/STATUES ALONG BOTH WINGS ---
    wing_piers = [-55.0, -49.0, -42.0, -35.0, -28.0, -21.0,
                  21.0, 28.0, 35.0, 42.0, 49.0, 55.0]
    if lod < 2:
        for px in wing_piers:
            # moulded die pier with base, shaft and projecting cap
            box(m, px - 0.62, FRONT - 0.36, px + 0.62, FRONT + 0.38,
                CORNICE, BALUSTRADE + 0.15, stone)
            box(m, px - 0.76, FRONT - 0.44, px + 0.76, FRONT + 0.46,
                BALUSTRADE + 0.02, BALUSTRADE + 0.30, dress)
            box(m, px - 0.70, FRONT - 0.40, px + 0.70, FRONT + 0.42,
                CORNICE, CORNICE + 0.28, dress)
            if abs(px) in (21.0, 35.0, 49.0):
                statue(m, px, FRONT + 0.02, BALUSTRADE + 0.30, 2.35, 1.05,
                       stone, dress, arm_side=1 if px > 0 else -1)
            else:
                urn(m, px, FRONT + 0.02, BALUSTRADE + 0.30, 1.85, 0.95,
                    stone, dress)
        for side_piers in (wing_piers[:6], wing_piers[6:]):
            for a, b in zip(side_piers[:-1], side_piers[1:]):
                balustrade_bay(m, a + 0.62, b - 0.62, FRONT + 0.02,
                               CORNICE, BALUSTRADE, dress, stone, shadow, lod)
        balustrade_bay(m, -20.38, -PAV_HALF, FRONT + 0.02,
                       CORNICE, BALUSTRADE, dress, stone, shadow, lod)
        balustrade_bay(m, PAV_HALF, 20.38, FRONT + 0.02,
                       CORNICE, BALUSTRADE, dress, stone, shadow, lod)
    else:
        box(m, -LENGTH / 2 + END_HALF * 2, FRONT - 0.3, -PAV_HALF,
            FRONT + 0.35, CORNICE, BALUSTRADE, dress)
        box(m, PAV_HALF, FRONT - 0.3, LENGTH / 2 - END_HALF * 2,
            FRONT + 0.35, CORNICE, BALUSTRADE, dress)

    # Stone pilaster bays between the window axes.
    if lod < 2:
        for i in range(19):
            x = -LENGTH / 2 + 7.0 + (i - .5) * 7.0
            if abs(x) < PAV_HALF + 1.0 or abs(x) > LENGTH / 2 - END_HALF - 1.0:
                continue
            box(m, x - .38, FRONT - .02, x + .38, FRONT + .22, 5.8, 19.2,
                dress)
            if lod == 0:
                box(m, x - .48, FRONT - .02, x + .48, FRONT + .26, 18.5,
                    19.2, stone)
                box(m, x - .46, FRONT - .02, x + .46, FRONT + .24, 5.8,
                    6.35, stone)

    # Rear range: plain brick with a few windows.
    if lod == 0:
        for i in range(10):
            x = -LENGTH / 2 + 7 + i * 12
            panel(m, x, -DEPTH / 2 - .04, 1, 0, 0, -1, 7.0, 1.8, 4.0, void)

    # Stone quoins at the corners, alternating proud blocks.
    if lod < 2:
        for sx in (-1, 1):
            x = sx * (LENGTH / 2 - .4)
            for z in range(0, 20, 2):
                box(m, x - .5, FRONT - .3, x + .5, FRONT + .1, z, z + 1.0,
                    stone)
                if lod == 0:
                    box(m, x - .62, FRONT - .36, x + .62, FRONT + .16,
                        z + .1, z + .92, dress)


if __name__ == "__main__":
    export("capitole", SIZE, build)
