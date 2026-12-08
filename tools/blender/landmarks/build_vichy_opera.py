"""Palais des Congres - Opera de Vichy, the Belle Epoque complex of June 1944.

way/90594931 in the pinned France extract (building=yes, historic=building,
heritage:operator=mhs, ref:mhs=PA00093344, alt_name="Theatre et Grand Casino",
wikidata Q118369258).  The former Grand Casino was built in 1865 and the opera
house by Charles Lecoeur in 1901; the two buildings form one architectural
continuation (fr.wikipedia "Palais des congres-opera de Vichy").  The Belle
Epoque west front with its curved pediment, the Art Nouveau marquise, the two
side pavilions, the large arched windows and the dark roof/dome are the 1944
exterior; the 1995 congress-centre conversion is interior.  Vichy was the
seat of the French government in 1944; the building was in use and no regime
flags or insignia are modelled.

Frame: model_placement's oriented-envelope frame (origin = envelope centre,
+X bearing 339.56 deg towards the park front, +Y bearing 69.56 deg along the
long axis).  The ring's oriented envelope is 62.84 x 123.27 m; the authored
model is the long casino range, the opera's central and side pavilions, the
marquise, the rear dome and the mansard roofs, on a below-grade slab.  The
30 m tile set samples 259.0-267.1 m over the ring (8.1 m), so the landmark
opts into max_skirt.

Colours are an interpretation of the cream limestone, the ochre and gold
Belle Epoque detailing, the dark slate roofs and the glass marquise; no
third-party art is embedded.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from concave_cap import prism_ring
from landmark_mesh import export, material

SIZE = (62.844, 123.273)
BASE = -8.0

OFF_E, OFF_N = 1.305, 2.155
_A = math.radians(90 - 339.5606)
OX = OFF_E * math.cos(_A) + OFF_N * math.sin(_A)
OY = -OFF_E * math.sin(_A) + OFF_N * math.cos(_A)

RING_L = [
    (28.9, 48.4), (27.7, 48.6), (28.5, 52.3), (29.0, 54.6),
    (29.4, 56.8), (27.3, 57.3), (25.3, 57.8), (25.1, 57.2),
    (14.6, 59.5), (14.2, 57.7), (13.8, 55.3), (17.7, 54.5),
    (16.8, 50.5), (-0.0, 54.0), (-2.8, 54.6), (-2.7, 55.1),
    (-23.3, 59.7), (-26.6, 57.0), (-29.9, 54.3), (-29.5, 31.7),
    (-29.0, 31.6), (-29.0, 29.2), (-29.0, 28.6), (-29.0, 25.6),
    (-22.3, 24.1), (-22.5, 23.2), (-23.8, 23.3), (-24.6, 21.5),
    (-24.5, 19.5), (-23.6, 19.0), (-23.1, 17.9), (-26.4, 15.7),
    (-27.0, 15.5), (-27.4, 13.0), (-27.8, 10.6), (-25.6, 6.8),
    (-26.1, 6.3), (-26.3, 5.5), (-27.5, 5.8), (-28.4, 2.7),
    (-28.2, 2.1), (-27.6, 1.8), (-27.1, 1.7), (-27.3, 0.8),
    (-28.6, 0.9), (-28.5, -7.9), (-29.0, -8.3), (-28.9, -10.3),
    (-28.3, -24.5), (-27.8, -36.9), (-27.3, -37.1), (-28.9, -44.2),
    (-28.3, -44.5), (-29.9, -51.3), (-29.2, -51.9), (-25.7, -52.7),
    (-16.6, -54.6), (-10.8, -55.9), (-11.2, -57.8), (1.8, -60.7),
    (13.0, -63.2), (15.1, -63.6), (18.7, -47.0), (24.7, -48.3),
    (26.8, -38.7), (28.9, -29.4), (31.0, -20.1), (33.0, -11.0),
    (27.1, -9.7), (32.3, 13.9), (21.7, 16.3), (22.9, 21.3),
    (25.8, 20.6), (30.9, 43.6), (28.0, 44.2),
]
RING = [(x - OX, y - OY) for x, y in RING_L]


def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def face(m, a, b, c, d, mat):
    m.add([a, b, c, d], [(0, 1, 2, 3)], mat)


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


def arch_window(m, cx, cy, ux, uy, nx, ny, z, w, h, glass, stone, *, n=8):
    r = w / 2
    pts = [(-r, z), (r, z), (r, z + h - r)]
    pts += [(r * math.cos(math.pi * i / n),
             z + h - r + r * math.sin(math.pi * i / n))
            for i in range(1, n)]
    pts += [(-r, z + h - r)]
    m.add([(cx + ux * u + nx * .07, cy + uy * u + ny * .07, v)
           for u, v in pts], [tuple(range(len(pts)))], glass)
    for a, b in zip(pts, pts[1:] + pts[:1]):
        m.beam((cx + ux * a[0] + nx * .14, cy + uy * a[0] + ny * .14, a[1]),
               (cx + ux * b[0] + nx * .14, cy + uy * b[0] + ny * .14, b[1]),
               .22, stone)


def curved_pediment(m, cx, cy, ux, uy, nx, ny, z, half, rise, stone, trim):
    """A segmental Belle Epoque pediment over a bay."""
    n = 12
    pts = [(cx + ux * (-half + 2 * half * i / n) + nx * .0,
            cy + uy * (-half + 2 * half * i / n) + ny * .0,
            z + rise * math.sin(math.pi * i / n)) for i in range(n + 1)]
    m.add(pts, [tuple(range(len(pts)))], stone)
    # moulded edge
    for a, b in zip(pts, pts[1:]):
        m.beam(a, b, .35, trim)


def build(mesh, lod):
    stone = material("Vichy cream limestone", (.60, .56, .465), .92)
    trim = material("Carved stone and gold trim", (.70, .65, .53), .88)
    gold = material("Gilded ornament", (.72, .58, .22), .40, .30)
    roof = material("Dark slate", (.075, .080, .090), .85, double_sided=True)
    mansard = material("Mansard slate", (.060, .065, .075), .84, double_sided=True)
    zinc = material("Zinc ridge moulding and standing seam", (.26, .27, .275), .48, .5)
    glass = material("Glazing", (.045, .048, .052), .96,
                     double_sided=True)
    metal = material("Marquise steel and glass", (.55, .57, .58), .35, .45,
                     double_sided=True)
    yard = material("Forecourt paving", (.43, .40, .34), .97)
    m = mesh

    prism_ring(m, RING, BASE, -0.10, yard)

    # Long casino range: 2 storeys, a cornice and a mansard roof.
    box(m, -26.0, -56.0, 26.0, 56.0, BASE, 14.0, stone)
    box(m, -26.4, -56.4, 26.4, 56.4, 13.2, 14.0, trim)
    # mansard: a steep lower slope around all four sides, a shallow crown
    # and a small flat top.
    ex, ey, bx, by, tx, ty = 26.4, 56.4, 14.0, 44.0, 8.0, 38.0
    # lower slopes (eave -> break)
    m.add([(ex, ey, 14.0), (-ex, ey, 14.0), (-bx, by, 19.5), (bx, by, 19.5)],
          [(0, 1, 2, 3)], mansard)
    m.add([(-ex, -ey, 14.0), (ex, -ey, 14.0), (bx, -by, 19.5),
           (-bx, -by, 19.5)], [(0, 1, 2, 3)], mansard)
    m.add([(ex, -ey, 14.0), (ex, ey, 14.0), (bx, by, 19.5),
           (bx, -by, 19.5)], [(0, 1, 2, 3)], mansard)
    m.add([(-ex, ey, 14.0), (-ex, -ey, 14.0), (-bx, -by, 19.5),
           (-bx, by, 19.5)], [(0, 1, 2, 3)], mansard)
    # upper slopes (break -> crown)
    m.add([(bx, by, 19.5), (-bx, by, 19.5), (-tx, ty, 22.0), (tx, ty, 22.0)],
          [(0, 1, 2, 3)], mansard)
    m.add([(-bx, -by, 19.5), (bx, -by, 19.5), (tx, -ty, 22.0),
           (-tx, -ty, 22.0)], [(0, 1, 2, 3)], mansard)
    m.add([(bx, -by, 19.5), (bx, by, 19.5), (tx, ty, 22.0),
           (tx, -ty, 22.0)], [(0, 1, 2, 3)], mansard)
    m.add([(-bx, by, 19.5), (-bx, -by, 19.5), (-tx, -ty, 22.0),
           (-tx, ty, 22.0)], [(0, 1, 2, 3)], mansard)
    box(m, -tx, -ty, tx, ty, 21.8, 22.1, mansard)
    # Articulated stone dormers with hoods on the long lower slopes (the old
    # flat glass pentagons sat at one point and read as nothing).
    if lod < 2:
        xs = (-18, -11, -4, 4, 11, 18) if lod == 0 else (-12, 0, 12)
        for x in xs:
            for sy in (-1, 1):
                yb = sy * 50.0
                box(m, x - 1.9, yb - 1.2, x + 1.9, yb + 1.2, 16.55, 19.30,
                    stone)
                # stone cheek returns and a recessed glazed opening
                face(m, (x - 1.25, yb + sy * 1.22, 16.95),
                     (x + 1.25, yb + sy * 1.22, 16.95),
                     (x + 1.25, yb + sy * 1.22, 18.75),
                     (x - 1.25, yb + sy * 1.22, 18.75), glass)
                # segmental stone hood
                m.add([(x - 2.25, yb + sy * 1.10, 19.30),
                       (x + 2.25, yb + sy * 1.10, 19.30),
                       (x + 2.25, yb + sy * 1.10, 19.55),
                       (x, yb + sy * 1.10, 20.55),
                       (x - 2.25, yb + sy * 1.10, 19.55)],
                      [(0, 1, 2, 3, 4)], trim)
                box(m, x - 2.35, yb + sy * 1.0, x + 2.35, yb + sy * 1.35,
                    19.15, 19.42, trim)
                # finial
                box(m, x - .18, yb + sy * .9, x + .18, yb + sy * 1.2,
                    20.55, 21.25, trim)

    # Zinc standing seams and ridge mouldings split the near-black mansard.
    if lod < 2:
        step = 2.6 if lod == 0 else 5.2
        n_seam = int(48.0 / step)
        for k in range(1, n_seam):
            x = -24.0 + 48.0 * k / n_seam
            xb = x * 14.0 / 26.4
            for sy in (-1, 1):
                m.beam((x, sy * 56.4, 14.04), (xb, sy * 44.0, 19.54), .075,
                       zinc, depth=.06)
        for k in range(1, 5):
            x = -6.0 + 12.0 * k / 5
            xc = x * 8.0 / 14.0
            for sy in (-1, 1):
                m.beam((x, sy * 44.0, 19.54), (xc, sy * 38.0, 22.02), .075,
                       zinc, depth=.06)
        # break-line and crown mouldings (four sides each)
        for sy in (-1, 1):
            box(m, -14.25, sy * 44.18 - .16, 14.25, sy * 44.18 + .16,
                19.45, 19.78, zinc)
            box(m, -8.1, sy * 38.1 - .16, 8.1, sy * 38.1 + .16, 21.95,
                22.28, zinc)
        for sx in (-1, 1):
            box(m, sx * 14.18 - .16, -44.2, sx * 14.18 + .16, 44.2, 19.45,
                19.78, zinc)
            box(m, sx * 8.1 - .16, -38.1, sx * 8.1 + .16, 38.1, 21.95,
                22.28, zinc)
        m.beam((-8.0, 0.0, 22.08), (8.0, 0.0, 22.08), .20, zinc, depth=.10)
        for sy in (-1, 1):
            m.beam((-8.0, sy * 38.0, 22.08), (8.0, sy * 38.0, 22.08), .20,
                   zinc, depth=.10)
        # flat-top skylight and roof seams break the large mansard plateau
        box(m, -4.6, -18.0, 4.6, 18.0, 22.04, 22.10, glass)
        for sy in (-1, 1):
            m.beam((-4.8, sy * 18.0, 22.12), (4.8, sy * 18.0, 22.12), .18,
                   zinc, depth=.10)
        for sx in (-1, 1):
            m.beam((sx * 4.8, -18.0, 22.12), (sx * 4.8, 18.0, 22.12), .18,
                   zinc, depth=.10)
        for y in (-30.0, -24.0, 24.0, 30.0):
            box(m, -3.0, y - 2.0, 3.0, y + 2.0, 22.04, 22.10, glass)
        for y in range(-34, 35, 6):
            m.beam((-7.8, y, 22.12), (7.8, y, 22.12), .08, zinc, depth=.05)
        if lod == 0:
            for cx, cy in ((-4.5, -26.0), (4.5, -26.0), (-4.5, 26.0),
                           (4.5, 26.0)):
                box(m, cx - .65, cy - .65, cx + .65, cy + .65, 22.0, 25.6,
                    stone)
                box(m, cx - .95, cy - .95, cx + .95, cy + .95, 25.4, 25.75,
                    trim)

    # Park front (+X): the opera's central pavilion, side pavilions and bays.
    box(m, 26.0, -14.0, 30.4, 14.0, BASE, 19.0, stone)
    box(m, 26.0, -14.4, 30.4, 14.4, 18.2, 19.0, trim)
    curved_pediment(m, 30.3, 0.0, 0, 1, 1, 0, 19.0, 14.0, 4.2, stone, trim)
    # low dome behind the central pediment
    for k in range(6):
        t = k / 6
        r = 11.0 * math.cos(t * math.pi / 2)
        z = 19.0 + 5.0 * math.sin(t * math.pi / 2)
        if k == 0:
            prev = [(30.0 + r * math.cos(math.tau * i / 20),
                     r * math.sin(math.tau * i / 20)) for i in range(20)]
        nxt = [(30.0 + r * math.cos(math.tau * i / 20),
                r * math.sin(math.tau * i / 20)) for i in range(20)]
        if k > 0:
            m.add([(x, y, zprev) for x, y in prev]
                  + [(x, y, z) for x, y in nxt],
                  [(i, (i + 1) % 20, 20 + (i + 1) % 20, 20 + i)
                   for i in range(20)], roof)
        prev, zprev = nxt, z
    box(m, 29.6, -.4, 30.4, .4, 24.0, 26.0, gold)

    for py in (-34.0, 34.0):
        box(m, 26.0, py - 7.0, 29.4, py + 7.0, BASE, 18.0, stone)
        box(m, 26.0, py - 7.4, 29.4, py + 7.4, 17.2, 18.0, trim)
        curved_pediment(m, 29.3, py, 0, 1, 1, 0, 18.0, 7.0, 3.0, stone, trim)
        if lod < 2:
            arch_window(m, 29.5, py, 0, 1, 1, 0, 2.2, 7.5, 12.5, glass, trim)
    # tall arched windows along the front between the pavilions
    if lod < 2:
        for y in (-22.0, -12.0, -2.0, 8.0, 18.0, 26.0, 44.0):
            arch_window(m, 26.15, y, 0, 1, 1, 0, 2.0, 5.5, 10.5, glass, trim)
            if lod == 0:
                arch_window(m, 26.15, y, 0, 1, 1, 0, 1.0, 1.4, 3.4, glass,
                            trim)
    # string courses
    for z in (4.0, 9.0, 13.4):
        box(m, 26.1, -55.0, 26.5, 55.0, z, z + .35, trim)

    # Art Nouveau wrought-iron and glass marquise over the central entrance:
    # a wide canopy on arched ribs, carried by slender iron columns, with a
    # scalloped valance and a central crest.  It is set at the ring's front
    # edge (x 30.4 -> 32.31) so the plan stays inside the mapped envelope.
    if lod < 2:
        y_half = 10.5
        # glass roof panels, slightly sloping down from the wall
        n_pan = 8 if lod == 0 else 4
        for k in range(n_pan):
            ya = -y_half + 2 * y_half * k / n_pan
            yb = -y_half + 2 * y_half * (k + 1) / n_pan
            m.add([(30.45, ya, 8.08), (32.28, ya, 7.58),
                   (32.28, yb, 7.58), (30.45, yb, 8.08)],
                  [(0, 1, 2, 3)], glass)
        # arched ribs across the canopy
        ribs = (-11.0, -8.8, -6.6, -4.4, -2.2, 0.0, 2.2, 4.4, 6.6, 8.8, 11.0)
        if lod == 1:
            ribs = (-10.5, -3.5, 3.5, 10.5)
        for y in ribs:
            pts = ((30.42, y, 8.10), (31.0, y, 8.02), (31.8, y, 7.82),
                   (32.28, y, 7.58))
            for a, b in zip(pts, pts[1:]):
                m.beam(a, b, .16, metal, depth=.18)
        # perimeter frame, fascia and scalloped valance
        for y in (-y_half, y_half):
            m.beam((30.45, y, 8.08), (32.28, y, 7.58), .20, metal, depth=.22)
        m.beam((32.28, -y_half, 7.58), (32.28, y_half, 7.58), .20, metal,
               depth=.24)
        m.beam((30.42, -y_half, 8.10), (30.42, y_half, 8.10), .16, metal,
               depth=.16)
        if lod == 0:
            n_val = 12
            for k in range(n_val):
                ya = -y_half + 2 * y_half * k / n_val
                yb = -y_half + 2 * y_half * (k + .5) / n_val
                yc = -y_half + 2 * y_half * (k + 1) / n_val
                m.beam((32.31, ya, 7.50), (32.33, yb, 6.95), .10, metal,
                       depth=.09)
                m.beam((32.33, yb, 6.95), (32.31, yc, 7.50), .10, metal,
                       depth=.09)
        # slender columns down to the terrace
        for y in (-9.0, -4.5, 0.0, 4.5, 9.0):
            m.beam((32.28, y, 0.30), (32.28, y, 7.52), .18, metal, sides=8)
            m.block(32.28, y, 7.34, .50, .50, .18, metal)
        # central crest over the entrance
        m.beam((30.55, -2.0, 8.30), (30.75, 0.0, 9.35), .13, metal, depth=.13)
        m.beam((30.75, 0.0, 9.35), (30.55, 2.0, 8.30), .13, metal, depth=.13)
        box(m, 30.45, -.35, 30.75, .35, 9.25, 9.85, gold)

    # Grand terrace steps along the park front (the round-1 flight was too
    # shallow to see at 300 m).
    if lod < 2:
        n_steps = 7
        for i in range(n_steps):
            x0 = 30.4 + i * .25
            x1 = x0 + .25
            ztop = .20 - i * .35
            box(m, x0, -10.2, x1, 10.2, ztop - .35, ztop, trim)
        for sy in (-1, 1):
            box(m, 30.4, sy * 10.2, 32.10, sy * 10.9, -2.65, .55, stone)
        if lod == 0:
            for y in (-10.6, -7.6, -4.6, -1.6, 1.6, 4.6, 7.6, 10.6):
                box(m, 32.32, y - .22, 32.33, y + .22, -2.30, .45, trim)

    # Rear (-X) service front and windows.
    if lod < 2:
        for y in range(-48, 49, 8):
            box(m, -26.2, y - .9, -25.8, y + .9, 3.0, 7.0, glass)
    # end pavilions and chimneys
    if lod < 2:
        for py in (-56.0, 56.0):
            box(m, -8.0, py - 3.0, 8.0, py + 3.0, 14.0, 17.0, stone)
            box(m, -8.4, py - 3.4, 8.4, py + 3.4, 16.4, 17.2, trim)
        for y in (-40, -20, 0, 20, 40):
            box(m, -8.0, y - .9, -6.0, y + .9, 22.0, 25.0, stone)

    m.verts = [(x, y, z) for x, y, z in m.verts]


if __name__ == "__main__":
    export("vichy-opera", SIZE, build, grade=(26.0 - OX, -OY))
