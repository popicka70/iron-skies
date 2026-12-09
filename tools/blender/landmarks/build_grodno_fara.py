"""Grodno Fara Vitauta — Church of the Blessed Virgin Mary (spec 0010 R30).

1944 state: standing, roofed. The church (founded by Vytautas before 1389,
rebuilt in stone 1494/1587, last rebuilt 1923-35 in Neo-Gothic form after
Oskar Sosnowski's project) stood until it was blown up on the night of
28-29 November 1961, so the 1944 state is the 1937 photograph's state: a
whitewashed Neo-Gothic hall church with red-brick trim — ONE tall west tower
with a pointed spire, steep slate-roofed nave with a crossing gable and ridge
cross, lancet windows between pilaster buttresses, polygonal east apse.

Round 42 (wave 42A, model-only polish) keeps the 58.6 x 23 m placement frame,
21 deg heading, -3.0 m base and 40.0 m finial apex and enriches the exterior
inside that envelope: multi-course red-brick / whitewashed-plaster recess
masonry, stepped two-stage buttresses with weathered limestone weatherings
along nave, aisles and the five-facet apse, deeply recessed pointed-arch
Neo-Gothic traceried windows with stone mullions/transoms and dark shadow
bays, a stepped crow-step east gable with blind arcading, an octagonal brick
belfry stage with louvered lancets and corner pinnacles, a west rose window,
a nested pointed portal with oak doors, and a dark standing-seam slate roof
with ridge tiles, eaves fascias and a small crossing fleche.  No flag, no
1961 memorial, no post-war alteration.

Round 2 (orchestrator review of round 1): round 1 modelled the church at a
36 x 18 m house scale with an 8 m tower and a 34 m apex. The cited sources
give a much larger building and tower: the 1803 plan (harodnia.com) and the
Patlis/radzima.org description put the length at 58.6-59.6 m and Asnareuski
c. 1800 at ~58 x 24 m, i.e. ~58.6 x 23 m; Asnareuski also records the tower
above 40 m (without its later dome) in the early 19th century, and the PD
1937 photograph's proportions (tower clearly twice the nave ridge) match a
~40 m apex against a ~20 m ridge. Round 2 therefore rebuilds at 58.6 x 23 m
with the tower apex at 40 m. The brief's "twin front towers" remain
unsupported by any open-licence source (the 1937 PD photo, the 1891 PD
postcard and ru-wiki all show one west tower), so one tower is modelled and
the discrepancy is flagged in the report.

No OSM trace (demolished 1961, nothing in the pinned extract), so the toml
entry is manual: position from the Wikipedia coordinates 53 deg 40 min 43 s N,
23 deg 49 min 43 s E; plan and heights from the cited dimensions above and
checked against the public-domain photographs (H. Poddebki 1937, 1891
postcard, H. Tyskievic 1795 engraving — all Commons PD, per-file list in
docs/art/landmark-references.md R30). The CC BY-SA 4.0 Commons file
"Fara vitauta.jpg" was consulted and excluded by licence; the Orthodox-
church photographs mislabelled as Fara in the review scratch set (St Sophia
/ "Russische Militair Kirche") and the 1961-memorial photo were excluded as
not this building.

Frame: the model is authored in the placement frame of the manual toml
rectangle (heading 21 deg, 58.6 x 23 m); +X along the church axis with the
tower at the -X (south-west) end and the apse at +X, origin at the rectangle
centre. The ground-coloured apron is the paved market-square plot the church
stood on, sunk below the sampled grade so it fills the plan but never reads
as a slab from the air.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from gothic import face, lancet, pinnacle

SIZE = (58.6, 23.0)     # cited length x width (58.6 m: 1803 plan / Patlis)
BASE = -3.0

# Church plan (model frame): tower SW, hall nave, polygonal apse E.
TOW_X0, TOW_X1 = -29.3, -20.3      # 9 x 9 m square tower
TOW_Y = 4.5
NAV_X0, NAV_X1 = -20.3, 21.8       # hall range, 23 m wide
NAV_Y = 11.5
APSE = [(21.8, -7.5), (26.0, -5.0), (28.0, 0.0),
        (26.0, 5.0), (21.8, 7.5)]  # five-facet apse, 6.2 m deep
APSE_APEX = (24.5, 0.0)

EAVES = 12.0          # hall wall top
RIDGE = 20.0          # steep slate nave roof ridge
CROSS_GABLE_X = 6.0   # crossing gable position
CROSS_GABLE_RIDGE = 21.5
APSE_TOP = 17.0
TOW_TOP = 24.0        # tower shaft top (cornice)
BELFRY_TOP = 32.0     # belfry stage top
SPIRE_TOP = 39.0      # spire cone base->apex start
APEX = 40.0           # finial cross apex = height_m


def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def taper_box(m, cx, cy, w0, d0, w1, d1, z0, z1, mat):
    """Vertical frustum block (wider bottom) for buttress weatherings."""
    m.block(cx, cy, z0, w0, d0, z1 - z0, mat, top=(w1, d1))


def prism_y(m, x0, x1, y0, y1, z_eave, z_ridge, mat):
    """Gabled roof prism, ridge along X at mid-y."""
    my = (y0 + y1) / 2
    m.add([(x0, y0, z_eave), (x1, y0, z_eave), (x1, my, z_ridge),
           (x0, my, z_ridge), (x0, y1, z_eave), (x1, y1, z_eave)],
          [(0, 1, 2, 3), (3, 2, 5, 4)], mat)


def gable_wall(m, x, y0, y1, z0, z_ridge, mat):
    """Triangular gable end wall in a YZ plane at x."""
    my = (y0 + y1) / 2
    m.add([(x, y0, z0), (x, y1, z0), (x, my, z_ridge)], [(0, 1, 2)], mat)


def slab(m, cx, cy, ux, uy, nx, ny, hw, hd, z0, z1, mat):
    """Oriented rectangular prism: hw along tangent u, hd along normal n."""
    pts = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    plan = [(cx + ux * su * hw + nx * sn * hd,
             cy + uy * su * hw + ny * sn * hd) for su, sn in pts]
    m.prism([(x, y, z0) for x, y in plan], [(x, y, z1) for x, y in plan], mat)


def band_ring(m, x0, y0, x1, y1, z0, z1, mat, out=0.10):
    """Thin projecting string course around an axis-aligned rectangle."""
    box(m, x0 - out, y0 - out, x1 + out, y0, z0, z1, mat)
    box(m, x0 - out, y1, x1 + out, y1 + out, z0, z1, mat)
    box(m, x0 - out, y0, x0, y1, z0, z1, mat)
    box(m, x1, y0, x1 + out, y1, z0, z1, mat)


def crow_step_gable(m, x, y0, y1, z0, z_ridge, mat, side=1.0):
    """Stepped Neo-Gothic gable edge on the outward face at x."""
    half = (y1 - y0) / 2
    steps = 7
    xa, xb = (x, x + 0.55 * side) if side > 0 else (x - 0.55, x)
    for k in range(steps):
        t0 = k / steps
        t1 = (k + 1) / steps
        za = z0 + (z_ridge - z0) * t0
        # lower (south) step block
        box(m, xa, y0 + t0 * half, xb, y0 + t1 * half, z0, za + 0.35, mat)
        # mirrored upper (north) step block
        box(m, xa, y1 - t1 * half, xb, y1 - t0 * half, z0, za + 0.35, mat)


def blind_arch(m, f, w, h, plaster, stone):
    """Shallow blind lancet: plaster recess framed by a thin stone order."""
    lancet(m, f, w, h, plaster, stone, 0, lights=1)


def rose_window(m, cx, cy, nx, ny, r, glass, stone, z):
    """Dark circular bay with a stone ring and radial tracery at a wall."""
    ux, uy = -ny, nx
    n = 20
    ring = [(cx + ux * r * math.cos(math.tau * i / n) + nx * 0.05,
             cy + uy * r * math.cos(math.tau * i / n) + ny * 0.05, z + r * math.sin(math.tau * i / n))
            for i in range(n)]
    m.add(ring, [tuple(range(n))], glass)
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        m.beam(a, b, 0.20, stone, sides=6)
    for k in range(8):
        a = math.tau * k / 8
        m.beam((cx + nx * 0.10, cy + ny * 0.10, z),
               (cx + ux * r * 0.92 * math.cos(a) + nx * 0.10,
                cy + uy * r * 0.92 * math.cos(a) + ny * 0.10,
                z + r * 0.92 * math.sin(a)), 0.12, stone, sides=5)


def build(mesh, lod):
    plaster = material("Fara plaster", (.78, .76, .70), .90)
    plaster_dk = material("Fara recess", (.64, .62, .57), .93)
    brick = material("Fara brick", (.30, .105, .065), .95)
    brick_dk = material("Fara brick dark", (.22, .075, .045), .96)
    stone = material("Fara limestone", (.55, .51, .43), .95)
    stone_dk = material("Fara weathered stone", (.42, .39, .33), .96)
    roof = material("Fara slate", (.155, .165, .185), .86)
    roof_hi = material("Fara slate seam", (.21, .22, .24), .82)
    void = material("Window void", (.035, .038, .042), .98, double_sided=True)
    oak = material("Fara oak door", (.17, .105, .060), .90)
    iron = material("Fara iron", (.085, .080, .072), .70, metallic=.55)
    pave = material("Market square", (.55, .53, .48), .97)
    m = mesh

    # Paved market-square plot sunk below the sampled grade (round 2)
    hx, hy = SIZE[0] / 2, SIZE[1] / 2
    m.add([(-hx, -hy, -.4), (hx, -hy, -.4), (hx, hy, -.4), (-hx, hy, -.4)],
          [(0, 1, 2, 3)], pave)
    # A low stone kerb keeps the plot from reading as a floating sheet.
    box(m, -hx, -hy, hx, -hy + 0.35, -.55, -.30, stone_dk)
    box(m, -hx, hy - 0.35, hx, hy, -.55, -.30, stone_dk)

    # ---- Tower: square shaft, octagonal belfry, spire, cross ----
    box(m, TOW_X0, -TOW_Y, TOW_X1, TOW_Y, BASE, TOW_TOP, plaster)
    # red-brick corner quoins, two stages
    for sx in (TOW_X0, TOW_X1 - 0.9):
        for sy in (-TOW_Y, TOW_Y - 0.9):
            box(m, sx, sy, sx + 0.9, sy + 0.9, 0.0, TOW_TOP - 0.6, brick)
    # string courses and limestone cornices
    band_ring(m, TOW_X0, -TOW_Y, TOW_X1, TOW_Y, 11.4, 11.75, brick_dk, 0.16)
    band_ring(m, TOW_X0, -TOW_Y, TOW_X1, TOW_Y, TOW_TOP - 0.85, TOW_TOP, stone, 0.28)
    # stepped corner buttresses on the shaft
    for sx, sy in ((TOW_X0, -TOW_Y), (TOW_X1, -TOW_Y), (TOW_X1, TOW_Y), (TOW_X0, TOW_Y)):
        cx = sx + (0.6 if sx == TOW_X0 else -0.6)
        cy = sy + (0.6 if sy == -TOW_Y else -0.6)
        taper_box(m, cx, cy, 1.5, 0.75, 1.1, 0.55, 0.0, 7.0, brick)
        taper_box(m, cx, cy, 1.1, 0.55, 0.8, 0.45, 7.0, 21.5, brick)
        taper_box(m, cx, cy, 1.2, 0.65, 1.0, 0.55, 21.5, 22.0, stone)

    # shaft windows: tall two-light lancets on the N/S faces
    for sy, ny in ((-TOW_Y, -1), (TOW_Y, 1)):
        for wx in (-27.5, -21.5):
            lancet(m, lambda u, v, p, sx=wx, sy=sy, ny=ny: (sx + u, sy + ny * p, v),
                   2.0, 7.2, void, stone, lod, lights=2)
    # east face tall window above the nave roof junction
    if lod < 2:
        lancet(m, lambda u, v, p: (TOW_X1 + p, u, v), 2.4, 5.6, void, stone,
               lod, lights=2)

    # West portal: nested pointed order, oak doors, iron studs
    pf = face(TOW_X0, 0, 0, -1, 0)
    lancet(m, lambda u, v, p: pf(u, v + 0.12, p + 0.10), 4.0, 6.0, stone_dk, stone, lod, lights=1)
    lancet(m, lambda u, v, p: pf(u, v + 0.22, p + 0.16), 3.1, 5.3, oak, stone_dk, lod, lights=2)
    for u in (-1.0, 0.0, 1.0):
        for v in (0.8, 2.0, 3.2):
            box(m, TOW_X0 - 0.26, u - 0.09, TOW_X0 - 0.18, u + 0.09, v + 0.13, v + 0.31, iron)
    # stone threshold slab hides the door/frame base junction
    box(m, TOW_X0 - 0.50, -2.0, TOW_X0, 2.0, 0.0, 0.22, stone)
    # portal gablet and finial
    box(m, TOW_X0 - 0.55, -2.2, TOW_X0, 2.2, 6.0, 6.3, stone)
    m.prism([(TOW_X0 - 0.12, -2.2, 6.3), (TOW_X0 - 0.12, 2.2, 6.3),
             (TOW_X0 - 0.12, 0.0, 7.1)],
            [(TOW_X0 + 0.05, -2.2, 6.3), (TOW_X0 + 0.05, 2.2, 6.3),
             (TOW_X0 + 0.05, 0.0, 7.1)], stone_dk)

    # West rose window and blind arcading above the portal (LOD0)
    if lod == 0:
        rose_window(m, TOW_X0 - 0.10, 0.0, -1, 0, 2.0, void, stone, 17.2)
        for wy in (-2.6, 0.0, 2.6):
            blind_arch(m, lambda u, v, p, wy=wy: (TOW_X0 - p, wy + u, v),
                       1.25, 5.6, plaster_dk, stone)

    # ---- Octagonal belfry stage (24..32 m) ----
    ring = [( (TOW_X0 + TOW_X1) / 2 + 4.35 * math.cos(math.radians(22.5 + 45 * i)),
              (TOW_Y - TOW_Y) / 2 + 4.35 * math.sin(math.radians(22.5 + 45 * i)))
            for i in range(8)]
    m.add([(x, y, TOW_TOP) for x, y in ring] + [(x, y, BELFRY_TOP) for x, y in ring],
          [tuple(reversed(range(8))), tuple(range(8, 16)),
           *((i, (i + 1) % 8, 8 + (i + 1) % 8, 8 + i) for i in range(8))],
          plaster)
    # octagonal string course and top cornice
    for z0, z1, mat, rr in ((TOW_TOP, TOW_TOP + 0.35, stone, 4.55),
                            (BELFRY_TOP - 0.45, BELFRY_TOP, stone, 4.55)):
        rr0 = [(x, y) for x, y in ring]
        m.prism([( (TOW_X0 + TOW_X1) / 2 + (x - (TOW_X0 + TOW_X1) / 2) * rr / 4.35,
                   (y - 0) * rr / 4.35, z0) for x, y in rr0],
                [( (TOW_X0 + TOW_X1) / 2 + (x - (TOW_X0 + TOW_X1) / 2) * rr / 4.35,
                   (y - 0) * rr / 4.35, z1) for x, y in rr0], mat)
    # louvered belfry lancets on the four cardinal faces
    tcx = (TOW_X0 + TOW_X1) / 2
    for ang in (0, 90, 180, 270):
        nx, ny = math.cos(math.radians(ang)), math.sin(math.radians(ang))
        cx = tcx + nx * 4.02
        cy = ny * 4.02
        f = lambda u, v, p, cx=cx, cy=cy, nx=nx, ny=ny: (
            cx - ny * u + nx * p, cy + nx * u + ny * p, v)
        # recessed dark opening, stone surround, timber louvre slats
        lancet(m, f, 2.5, 5.4, void, stone, lod, lights=1)
        for k in range(7):
            v = 25.6 + k * 0.62
            slab(m, cx + nx * 0.16, cy + ny * 0.16, -ny, nx, nx, ny,
                 1.15, 0.06, v, v + 0.16, oak)
    if lod == 0:
        for i in range(8):
            px = tcx + 4.25 * math.cos(math.radians(22.5 + 45 * i))
            py = 4.25 * math.sin(math.radians(22.5 + 45 * i))
            pinnacle(m, px, py, BELFRY_TOP - 0.1, 0.62, 2.0, stone, lod)

    # ---- Octagonal spire with arris ribs and finial cross ----
    base_ring = [(tcx + 4.2 * math.cos(math.radians(22.5 + 45 * i)),
                  4.2 * math.sin(math.radians(22.5 + 45 * i))) for i in range(8)]
    m.add([(x, y, BELFRY_TOP) for x, y in base_ring] + [(tcx, 0.0, SPIRE_TOP)],
          [(i, (i + 1) % 8, 8) for i in range(8)], roof)
    for i in range(8):
        a = base_ring[i]
        m.beam((a[0], a[1], BELFRY_TOP), (tcx, 0.0, SPIRE_TOP), 0.14, roof_hi, sides=5)
    # octagonal stone collar at the spire base
    ring_out = [(tcx + 4.45 * math.cos(math.radians(22.5 + 45 * i)),
                 4.45 * math.sin(math.radians(22.5 + 45 * i))) for i in range(8)]
    ring_in = [(tcx + 4.18 * math.cos(math.radians(22.5 + 45 * i)),
                4.18 * math.sin(math.radians(22.5 + 45 * i))) for i in range(8)]
    m.add([(x, y, BELFRY_TOP) for x, y in ring_out]
          + [(x, y, BELFRY_TOP + 0.30) for x, y in ring_out]
          + [(x, y, BELFRY_TOP + 0.30) for x, y in ring_in]
          + [(x, y, BELFRY_TOP) for x, y in ring_in],
          [(i, (i + 1) % 8, 8 + (i + 1) % 8, 8 + i) for i in range(8)]
          + [(8 + i, 8 + (i + 1) % 8, 16 + (i + 1) % 8, 16 + i) for i in range(8)]
          + [(16 + i, 16 + (i + 1) % 8, 24 + (i + 1) % 8, 24 + i) for i in range(8)]
          + [(24 + i, 24 + (i + 1) % 8, (i + 1) % 8, i) for i in range(8)],
          stone_dk)
    # finial cross
    box(m, tcx - .14, -.14, tcx + .14, .14, SPIRE_TOP, APEX, stone)
    box(m, tcx - .9, -.14, tcx + .9, .14, SPIRE_TOP + 0.55, SPIRE_TOP + 0.83, stone)

    # ---- Hall nave walls, plinth and brick/plaster recess masonry ----
    box(m, NAV_X0, -NAV_Y, NAV_X1, NAV_Y, BASE, EAVES, plaster)
    # stone plinth and brick band
    box(m, NAV_X0 - .3, -NAV_Y - .3, NAV_X1 + .3, NAV_Y + .3, -1.2, 1.05, stone)
    band_ring(m, NAV_X0, -NAV_Y, NAV_X1, NAV_Y, 1.05, 1.40, brick, 0.14)
    band_ring(m, NAV_X0, -NAV_Y, NAV_X1, NAV_Y, 7.6, 7.85, brick_dk, 0.10)
    # red-brick corner quoins at the nave ends
    for sx in (NAV_X0, NAV_X1 - 0.8):
        for sy in (-NAV_Y, NAV_Y - 0.8):
            box(m, sx, sy, sx + 0.8, sy + 0.8, 1.0, EAVES - 0.5, brick)

    # apse walls, plinth and brick band
    m.add([(p[0], p[1], BASE) for p in APSE]
          + [(p[0], p[1], EAVES) for p in APSE],
          [(i, (i + 1) % 5, 5 + (i + 1) % 5, 5 + i) for i in range(5)],
          plaster)
    m.add([(APSE_APEX[0] + (p[0] - APSE_APEX[0]) * 1.06,
            APSE_APEX[1] + (p[1] - APSE_APEX[1]) * 1.06, -1.2) for p in APSE]
          + [(APSE_APEX[0] + (p[0] - APSE_APEX[0]) * 1.06,
              APSE_APEX[1] + (p[1] - APSE_APEX[1]) * 1.06, 1.05)
             for p in APSE],
          [(i, (i + 1) % 5, 5 + (i + 1) % 5, 5 + i) for i in range(5)],
          stone)
    m.add([(p[0], p[1], EAVES) for p in APSE]
          + [(APSE_APEX[0], APSE_APEX[1], APSE_TOP)],
          [(i, (i + 1) % 5, 5) for i in range(5)], roof)
    # apse buttresses at facet junctions and windows on each facet
    for i in range(5):
        a, b = APSE[i], APSE[(i + 1) % 5]
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        ux, uy = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(ux, uy) or 1.0
        ux, uy = ux / ln, uy / ln
        nx, ny = uy, -ux
        if (mx - APSE_APEX[0]) * nx + (my - APSE_APEX[1]) * ny < 0:
            nx, ny = -nx, -ny
        if lod < 2:
            lancet(m, lambda u, v, p, mx=mx, my=my, ux=ux, uy=uy, nx=nx, ny=ny:
                   (mx + ux * u + nx * p, my + uy * u + ny * p, v),
                   1.7, 6.4, void, stone, lod, lights=2)
        # corner pilasters
        for px, py in (a, b):
            box(m, px - 0.35, py - 0.35, px + 0.35, py + 0.35, 0.0, EAVES - 0.4, brick)

    # ---- Stepped buttresses with weathered limestone caps ----
    if lod < 2:
        for bx in (-16.0, -10.6, -5.2, 0.2, 5.6, 11.0, 16.4, 21.0):
            for s in (-1, 1):
                face_y = s * NAV_Y
                d0 = 1.15 if s > 0 else -1.15
                d1 = 0.80 if s > 0 else -0.80
                y_lo, y_hi = sorted((face_y - s * 0.20, face_y + d0))
                y_lo1, y_hi1 = sorted((face_y - s * 0.20, face_y + d1))
                box(m, bx - 0.85, y_lo, bx + 0.85, y_hi, 0.0, 6.2, brick)
                box(m, bx - 0.60, y_lo1, bx + 0.60, y_hi1, 6.2, 11.4, brick)
                cap_y = face_y + (d0 - s * 0.20) / 2
                cap_y1 = face_y + (d1 - s * 0.20) / 2
                taper_box(m, bx, cap_y, 1.9, 2.0, 1.55, 1.55,
                          11.4, 12.0, stone)
                taper_box(m, bx, cap_y1, 1.25, 1.35, 0.9, 0.9,
                          11.95, 12.45, stone)

    # ---- Roof: slate slopes, gables, ridge tiles, seams, fleche ----
    prism_y(m, NAV_X0, NAV_X1, -NAV_Y - .5, NAV_Y + .5, EAVES - .2, RIDGE, roof)
    gable_wall(m, NAV_X0, -NAV_Y, NAV_Y, EAVES, RIDGE, plaster)
    gable_wall(m, NAV_X1, -NAV_Y, NAV_Y, EAVES, RIDGE, plaster)
    # eaves fascias and barge boards
    box(m, NAV_X0, -NAV_Y - 0.65, NAV_X1, -NAV_Y - 0.38, EAVES - 0.55, EAVES - 0.15, roof_hi)
    box(m, NAV_X0, NAV_Y + 0.38, NAV_X1, NAV_Y + 0.65, EAVES - 0.55, EAVES - 0.15, roof_hi)
    # ridge tiles
    box(m, NAV_X0 - 0.2, -0.38, NAV_X1 + 0.2, 0.38, RIDGE - 0.05, RIDGE + 0.22, roof_hi)
    if lod == 0:
        # standing-seam ribs down both slate slopes
        x = NAV_X0 + 1.4
        while x < NAV_X1 - 1.0:
            m.beam((x, -NAV_Y - 0.5, EAVES - 0.18), (x, 0.0, RIDGE - 0.06),
                   0.075, roof_hi, sides=4)
            m.beam((x, NAV_Y + 0.5, EAVES - 0.18), (x, 0.0, RIDGE - 0.06),
                   0.075, roof_hi, sides=4)
            x += 3.2
    # crossing gable (ridge along Y) with the ridge cross
    box(m, CROSS_GABLE_X - 4.5, -NAV_Y - .3, CROSS_GABLE_X + 4.5,
        NAV_Y + .3, EAVES - .4, EAVES + 2.8, plaster)
    m.add([(CROSS_GABLE_X - 4.7, -NAV_Y - .6, EAVES + 2.6),
           (CROSS_GABLE_X + 4.7, -NAV_Y - .6, EAVES + 2.6),
           (CROSS_GABLE_X + 4.7, NAV_Y + .6, EAVES + 2.6),
           (CROSS_GABLE_X - 4.7, NAV_Y + .6, EAVES + 2.6),
           (CROSS_GABLE_X, -NAV_Y - .6, CROSS_GABLE_RIDGE),
           (CROSS_GABLE_X, NAV_Y + .6, CROSS_GABLE_RIDGE)],
          [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5)], roof)
    box(m, CROSS_GABLE_X - .1, -.1, CROSS_GABLE_X + .1, .1,
        CROSS_GABLE_RIDGE, CROSS_GABLE_RIDGE + 1.5, stone)
    # small octagonal crossing fleche
    fcx, fcy, fz = CROSS_GABLE_X, 0.0, CROSS_GABLE_RIDGE
    m.add([(fcx + 0.85 * math.cos(math.radians(22.5 + 45 * i)),
            fcy + 0.85 * math.sin(math.radians(22.5 + 45 * i)), fz) for i in range(8)]
          + [(fcx, fcy, fz + 3.2)],
          [(i, (i + 1) % 8, 8) for i in range(8)], roof)
    box(m, fcx - .08, fcy - .08, fcx + .08, fcy + .08, fz + 3.2, fz + 3.8, stone)
    box(m, fcx - .45, fcy - .08, fcx + .45, fcy + .08, fz + 3.45, fz + 3.61, stone)

    # crow-step and blind-arched east gable; west gable behind the tower
    crow_step_gable(m, NAV_X1 + 0.04, -NAV_Y, NAV_Y, EAVES - 0.1, RIDGE, plaster)
    if lod == 0:
        for wy in (-5.8, -2.9, 0.0, 2.9, 5.8):
            blind_arch(m, lambda u, v, p, wy=wy: (NAV_X1 + 0.10 + p, wy + u, v),
                       1.6, 5.6, plaster_dk, stone)
    # west gable (mostly screened by the tower in 1944 views)
    crow_step_gable(m, NAV_X0 - 0.58, -NAV_Y, NAV_Y, EAVES - 0.1, RIDGE, plaster, side=-1)

    # ---- Neo-Gothic traceried windows between the buttresses ----
    if lod < 2:
        for wx in (-13.3, -7.9, -2.5, 2.9, 8.3, 13.7, 18.7):
            for s in (-1, 1):
                f = (lambda u, v, p, wx=wx, s=s: (wx + u, s * NAV_Y + s * p, v))
                lancet(m, f, 2.55, 7.0, void, stone, lod, lights=2)
                # upper two-light gallery lancets
                f2 = (lambda u, v, p, wx=wx, s=s: (wx + u, s * NAV_Y + s * p, v))
                lancet(m, f2, 1.55, 2.3, void, stone, lod, lights=2)


if __name__ == "__main__":
    export("grodno-fara-vitauta", SIZE, build)
