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
marquise, the rear dome, the recessed stage/fly-tower crown and the mansard
roofs, on a below-grade slab.  The 30 m tile set samples 259.0-267.1 m over
the ring (8.1 m), so the landmark opts into max_skirt.

Round 43N (wave 43N, model-only): the intact Belle Epoque exterior gains
rusticated banded plinths, a recessed eight-bay ground-floor arcade with
voussoir arches and glazed bays, Corinthian pilasters with bases/capitals,
framed first-floor windows with balconettes, a dentilled crowning cornice,
roof balustrades with pedestals and urns, dormer lucarnes with segmental
hoods on all four mansard slopes, zinc ridge cresting and slate courses, four
projecting corner pavilions, a raised recessed stage/fly-tower crown with
louvred vents and a low crown roof, and a richer Art Nouveau marquise with
glass panels, arched ribs, a scalloped valance and a central crest.  The
62.844 x 123.273 m frame, 339.5606 deg heading, Grade marker, -8.0 m footings
and 26.0 m dome apex are unchanged.  All stone/plaster channels are <= 0.43
linear RGB and the build is colour-only PBR (zero embedded textures).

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

# Main casino range and the front (park) articulation planes.
FRONT = 26.0          # +X main facade plane
REAR = -26.0
SIDE = 56.0           # +-Y long facades
EAVE = 14.0
PILASTER_TOP = 13.35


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


def arch_window(m, cx, cy, ux, uy, nx, ny, z, w, h, glass, stone, *,
                n=6, frame=0.22, bars=0):
    r = w / 2
    spring = z + h - r
    pts = [(-r, z), (r, z), (r, spring)]
    pts += [(r * math.cos(math.pi * i / n),
             spring + r * math.sin(math.pi * i / n))
            for i in range(1, n)]
    pts += [(-r, spring)]
    m.add([(cx + ux * u + nx * .07, cy + uy * u + ny * .07, v)
           for u, v in pts], [tuple(range(len(pts)))], glass)
    # jambs and arch ring
    for a, b in (((-r, z), (-r, spring)), ((r, z), (r, spring))):
        m.beam((cx + ux * a[0] + nx * .13, cy + uy * a[0] + ny * .13, a[1]),
               (cx + ux * b[0] + nx * .13, cy + uy * b[0] + ny * .13, b[1]),
               frame, stone, depth=frame)
    arc = [(r * math.cos(math.pi * i / n),
            spring + r * math.sin(math.pi * i / n)) for i in range(n + 1)]
    for a, b in zip(arc, arc[1:]):
        m.beam((cx + ux * a[0] + nx * .13, cy + uy * a[0] + ny * .13, a[1]),
               (cx + ux * b[0] + nx * .13, cy + uy * b[0] + ny * .13, b[1]),
               frame, stone, depth=frame)
    if bars:
        for k in range(1, bars):
            u = -r + w * k / bars
            m.beam((cx + ux * u + nx * .17, cy + uy * u + ny * .17, z + .12),
                   (cx + ux * u + nx * .17, cy + uy * u + ny * .17,
                    spring - .06), .10, stone, depth=.10)
        m.beam((cx + ux * (-r) + nx * .17, cy + uy * (-r) + ny * .17,
                spring - .03),
               (cx + ux * r + nx * .17, cy + uy * r + ny * .17,
                spring - .03), .10, stone, depth=.10)
    # sill
    m.beam((cx + ux * (-r - .35) + nx * .16, cy + uy * (-r - .35) + ny * .16,
            z - .16),
           (cx + ux * (r + .35) + nx * .16, cy + uy * (r + .35) + ny * .16,
            z - .16), .30, stone, depth=.24)


def curved_pediment(m, cx, cy, ux, uy, nx, ny, z, half, rise, stone, trim,
                    *, depth=.35):
    n = 12
    pts = [(cx + ux * (-half + 2 * half * i / n) + nx * .02,
            cy + uy * (-half + 2 * half * i / n) + ny * .02,
            z + rise * math.sin(math.pi * i / n)) for i in range(n + 1)]
    m.add(pts, [tuple(range(len(pts)))], stone)
    for a, b in zip(pts, pts[1:]):
        m.beam(a, b, .35, trim, depth=depth)
    # raking cornice blocks and corner urns on the pavilion shoulder
    for s in (-1, 1):
        m.beam((cx + ux * s * half + nx * .06, cy + uy * s * half + ny * .06, z),
               (cx + ux * s * (half - .3) + nx * .06,
                cy + uy * s * (half - .3) + ny * .06, z + rise * .14),
               .34, trim, depth=.40)


def urn(m, x, y, z, h, stone, trim, lod):
    sides = (8, 6, 4)[lod]
    box(m, x - h * .26, y - h * .26, x + h * .26, y + h * .26, z,
        z + h * .30, trim)
    m.beam((x, y, z + h * .30), (x, y, z + h * .52), h * .46, stone, sides=sides)
    m.beam((x, y, z + h * .52), (x, y, z + h * .78), h * .62, stone, sides=sides)
    m.beam((x, y, z + h * .78), (x, y, z + h * .90), h * .34, stone, sides=sides)
    box(m, x - h * .10, y - h * .10, x + h * .10, y + h * .10,
        z + h * .90, z + h, trim)


def balustrade(m, x0, y0, x1, y1, z, stone, trim, lod, *, height=1.05,
               spacing=0.70):
    """Plečnik-style stone balustrade: plinth, turned balusters, coping."""
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    if length < .8:
        return
    ux, uy = dx / length, dy / length
    nx, ny = -uy, ux
    wide = .26 if lod == 0 else .34
    # plinth (embedded .06 below the deck coping, never coplanar)
    m.beam((x0, y0, z - .12), (x1, y1, z - .12), wide, stone, depth=wide)
    # top rail
    m.beam((x0, y0, z + height - .12), (x1, y1, z + height - .12),
           .30 if lod == 0 else .40, trim, depth=wide)
    if lod == 2:
        m.beam((x0, y0, z + height * .52), (x1, y1, z + height * .52),
               .22, stone, depth=wide)
        return
    n = max(2, int(length / (spacing if lod == 0 else spacing * 2.2)))
    sides = (4, 4, 4)[lod]
    for i in range(1, n):
        t = i / n
        bx, by = x0 + dx * t, y0 + dy * t
        m.beam((bx, by, z + .10), (bx, by, z + height - .20),
               .19 if lod == 0 else .24, stone, sides=sides)
    for t in (0.0, 1.0):
        px, py = x0 + dx * t, y0 + dy * t
        box(m, px - .30, py - .30, px + .30, py + .30, z - .10,
            z + height + .10, stone)
        box(m, px - .36, py - .36, px + .36, py + .36, z + height + .06,
            z + height + .18, trim)


def rusticated_plinth(m, lod, stone, rust):
    """Banded ashlar plinth around the main range, embedded into the wall."""
    band = 0.24 if lod == 0 else 0.34
    for z0, z1 in ((BASE, 0.55), (0.55, 1.35)):
        box(m, FRONT - .05, -SIDE - band, FRONT + band, SIDE + band,
            z0, z1, rust)
        box(m, REAR - band, -SIDE - band, REAR + .05, SIDE + band,
            z0, z1, rust)
    # top plinth table and a slight water table
    box(m, FRONT - .05, -SIDE - .38, FRONT + .42, SIDE + .38, .72, 1.18, stone)
    box(m, FRONT - .02, -SIDE - .34, FRONT + .34, SIDE + .34, 1.18, 1.42, stone)
    box(m, REAR - .34, -SIDE - .38, REAR + .05, SIDE + .38, .72, 1.18, stone)


def pilaster(m, x, y, z0, z1, facing, stone, trim, lod, *, w=.78, depth=.42):
    """Corinthian pilaster: plinth, fluted shaft, capital; embedded in the wall."""
    if facing == "+X":
        x0, x1 = x - .06, x + depth
        y0, y1 = y - w / 2, y + w / 2
    elif facing == "-X":
        x0, x1 = x - depth, x + .06
        y0, y1 = y - w / 2, y + w / 2
    elif facing == "+Y":
        x0, x1 = x - w / 2, x + w / 2
        y0, y1 = y - .06, y + depth
    else:
        x0, x1 = x - w / 2, x + w / 2
        y0, y1 = y - depth, y + .06
    box(m, x0, y0, x1, y1, z0, z0 + .30, trim)
    box(m, x0 + .04, y0 + .04, x1 - .04, y1 - .04, z0 + .30, z0 + .44, trim)
    box(m, x0 + .02, y0 + .02, x1 - .02, y1 - .02, z0 + .44, z1 - .62, stone)
    # flutes
    if lod == 0:
        n = 3
        for k in range(n):
            if facing in ("+X", "-X"):
                fy = y0 + (y1 - y0) * (k + .5) / n
                m.beam((x1 - .01, fy, z0 + .55), (x1 - .01, fy, z1 - .72),
                       .075, trim, depth=.075)
            else:
                fx = x0 + (x1 - x0) * (k + .5) / n
                m.beam((fx, y1 - .01, z0 + .55), (fx, y1 - .01, z1 - .72),
                       .075, trim, depth=.075)
    box(m, x0 - .03, y0 - .03, x1 + .03, y1 + .03, z1 - .62, z1 - .30, trim)
    box(m, x0 - .07, y0 - .07, x1 + .07, y1 + .07, z1 - .30, z1 - .10, trim)
    box(m, x0 - .10, y0 - .10, x1 + .10, y1 + .10, z1 - .10, z1, trim)
    if lod == 0:
        for sign in (-1, 1):
            if facing in ("+X", "-X"):
                yy = y + sign * w * .34
                px = x1 + .02 if facing == "+X" else x0 - .02
                m.block(px, yy, z1 - .30, .16, .30, .26, trim)
            else:
                xx = x + sign * w * .34
                py = y1 + .02 if facing == "+Y" else y0 - .02
                m.block(xx, py, z1 - .30, .30, .16, .26, trim)


def cornice(m, x0, y0, x1, y1, z, stone, trim, lod, *, depth=.5,
            dentils=False):
    """Crowning cornice with modillions and dentils, embedded into the wall."""
    box(m, x0, y0, x1, y1, z, z + .34, trim)
    box(m, x0 + .10, y0 + .10, x1 - .10, y1 - .10, z + .34, z + .58, stone)
    box(m, x0, y0, x1, y1, z + .58, z + .80, trim)
    if lod == 0 and dentils:
        # dentil blocks along the +X and +-Y faces
        length = y1 - y0
        n = max(4, int(length / 1.9))
        for k in range(n):
            yy = y0 + length * (k + .5) / n
            box(m, x1 - .10, yy - .13, x1 + .13, yy + .13, z + .20, z + .50, trim)
        length = x1 - x0
        n = max(3, int(length / 1.5))
        for k in range(n):
            xx = x0 + length * (k + .5) / n
            box(m, xx - .13, y1 - .10, xx + .13, y1 + .13, z + .20, z + .50, trim)
            box(m, xx - .13, y0 - .13, xx + .13, y0 + .10, z + .20, z + .50, trim)


def arcade_bay(m, wall_x, yc, w, z0, z_spring, z_top, stone, trim, glass, lod):
    """Recessed arched ground-floor bay: piers, arch ring, glazing, keystone."""
    hw = w / 2
    # side piers, proud of the wall and embedded
    for s in (-1, 1):
        y0 = yc + s * hw - (0 if s < 0 else .56)
        y1 = yc + s * hw + (.56 if s < 0 else 0)
        box(m, wall_x - .10, min(y0, y1), wall_x + .46, max(y0, y1),
            z0, z_top, stone)
        box(m, wall_x - .10, min(y0, y1) - .06, wall_x + .52,
            max(y0, y1) + .06, z_top - .22, z_top, trim)
    # glazing panel, proud of the wall and behind the piers
    r = hw - .56
    zs = z_spring
    n = (10, 7, 4)[lod]
    pts = [(yc - r, z0), (yc + r, z0), (yc + r, zs)]
    pts += [(yc + r * math.cos(math.pi * i / n),
             zs + r * math.sin(math.pi * i / n)) for i in range(1, n)]
    pts += [(yc - r, zs)]
    m.add([(wall_x + .05, yy, zz) for yy, zz in pts],
          [tuple(range(len(pts)))], glass)
    if lod == 0:
        for k in range(1, 4):
            yy = yc - r + 2 * r * k / 4
            m.beam((wall_x + .12, yy, z0 + .10), (wall_x + .12, yy, zs + r * .7),
                   .09, trim, depth=.09)
        m.beam((wall_x + .12, yc - r, zs - .05), (wall_x + .12, yc + r, zs - .05),
               .11, trim, depth=.11)
    # voussoir ring (curved band) around the arch, proud of the wall
    n = (8, 5, 3)[lod]
    inner = r + .02
    outer = r + .42
    ring = []
    for i in range(n + 1):
        a = math.pi * i / n
        ring.append((yc + inner * math.cos(a), zs + inner * math.sin(a),
                     yc + outer * math.cos(a), zs + outer * math.sin(a)))
    verts = []
    for i in range(n):
        y0i, z0i, y1i, z1i = ring[i]
        y0j, z0j, y1j, z1j = ring[i + 1]
        p = [(wall_x - .04, y0i, z0i), (wall_x - .04, y0j, z0j),
             (wall_x - .04, y1j, z1j), (wall_x - .04, y1i, z1i),
             (wall_x + .34, y0i, z0i), (wall_x + .34, y0j, z0j),
             (wall_x + .34, y1j, z1j), (wall_x + .34, y1i, z1i)]
        start = len(m.verts)
        m.verts.extend(p)
        m.add_faces(start, [(0, 1, 2, 3), (7, 6, 5, 4), (0, 4, 5, 1),
                            (1, 5, 6, 2), (2, 6, 7, 3), (3, 7, 4, 0)],
                    trim if i % 2 == 0 else stone)
    # keystone and impost blocks
    box(m, wall_x - .06, yc - .26, wall_x + .56, yc + .26, zs + r * .80,
        zs + r + .52, trim)
    for s in (-1, 1):
        box(m, wall_x - .04, yc + s * (hw - .62), wall_x + .50,
            yc + s * (hw - .14), zs - .20, zs + .16, trim)


def window_bay(m, wall_x, y, z, w, h, trim, glass, lod, *, facing="+X"):
    arch_window(m, wall_x + (.02 if facing == "+X" else -.02), y,
                0, 1, (1 if facing == "+X" else -1), 0, z, w, h, glass, trim,
                n=7, bars=3 if lod == 0 else 1)
    if lod == 0:
        # balconette
        box(m, wall_x - (.10 if facing == "+X" else 0),
            y - w / 2 - .28, wall_x + (.34 if facing == "+X" else 0) - .02,
            y + w / 2 + .28, z - .30, z - .18, trim)
        for s in (-1, 1):
            m.beam((wall_x + (.34 if facing == "+X" else 0) - .02,
                    y + s * (w / 2 + .22), z - .18),
                   (wall_x + (.34 if facing == "+X" else 0) - .02,
                    y + s * (w / 2 + .22), z + .52), .07, trim)


def dormer(m, x, y, z_eave, facing, stone, trim, glass, lod):
    """Stone lucarne with pilasters, a segmental hood and a glazed front."""
    if facing in ("+Y", "-Y"):
        s = 1 if facing == "+Y" else -1
        y0 = y - .0
        box(m, x - 1.75, y0 + s * .02, x + 1.75, y0 + s * 1.9, z_eave,
            z_eave + 2.5, stone)
        box(m, x - 1.95, y0 + s * -.02, x + 1.95, y0 + s * 2.05,
            z_eave + 2.5, z_eave + 2.72, trim)
        face(m, (x - 1.32, y0 + s * 1.92, z_eave + .35),
             (x + 1.32, y0 + s * 1.92, z_eave + .35),
             (x + 1.32, y0 + s * 1.92, z_eave + 2.30),
             (x - 1.32, y0 + s * 1.92, z_eave + 2.30), glass)
        for k in (1, 2):
            xx = x - 1.32 + 2.64 * k / 3
            m.beam((xx, y0 + s * 2.00, z_eave + .40),
                   (xx, y0 + s * 2.00, z_eave + 2.25), .10, trim, depth=.10)
        # segmental hood
        pts = [(x - 2.05, y0 + s * 1.98, z_eave + 2.72),
               (x + 2.05, y0 + s * 1.98, z_eave + 2.72),
               (x + 2.05, y0 + s * 1.98, z_eave + 2.92),
               (x, y0 + s * 1.98, z_eave + 3.45),
               (x - 2.05, y0 + s * 1.98, z_eave + 2.92)]
        if s < 0:
            pts = list(reversed(pts))
        m.add(pts, [(0, 1, 2, 3, 4)], trim)
        box(m, x - .14, y0 + s * 1.84, x + .14, y0 + s * 1.98,
            z_eave + 3.30, z_eave + 3.82, trim)
    else:
        s = 1 if facing == "+X" else -1
        x0 = x
        box(m, x0 + s * .02, y - 1.75, x0 + s * 1.9, y + 1.75, z_eave,
            z_eave + 2.5, stone)
        box(m, x0 + s * -.02, y - 1.95, x0 + s * 2.05, y + 1.95,
            z_eave + 2.5, z_eave + 2.72, trim)
        face(m, (x0 + s * 1.92, y - 1.32, z_eave + .35),
             (x0 + s * 1.92, y + 1.32, z_eave + .35),
             (x0 + s * 1.92, y + 1.32, z_eave + 2.30),
             (x0 + s * 1.92, y - 1.32, z_eave + 2.30), glass)
        for k in (1, 2):
            yy = y - 1.32 + 2.64 * k / 3
            m.beam((x0 + s * 2.00, yy, z_eave + .40),
                   (x0 + s * 2.00, yy, z_eave + 2.25), .10, trim, depth=.10)
        pts = [(x0 + s * 1.98, y - 2.05, z_eave + 2.72),
               (x0 + s * 1.98, y + 2.05, z_eave + 2.72),
               (x0 + s * 1.98, y + 2.05, z_eave + 2.92),
               (x0 + s * 1.98, y, z_eave + 3.45),
               (x0 + s * 1.98, y - 2.05, z_eave + 2.92)]
        if s < 0:
            pts = list(reversed(pts))
        m.add(pts, [(0, 1, 2, 3, 4)], trim)
        box(m, x0 + s * 1.84, y - .14, x0 + s * 1.98, y + .14,
            z_eave + 3.30, z_eave + 3.82, trim)


def build(mesh, lod):
    stone = material("Vichy cream limestone", (.415, .380, .295), .92)
    rust = material("Rusticated banded limestone", (.335, .305, .235), .93)
    trim = material("Carved stone and gilded moulding", (.428, .395, .315), .88)
    gold = material("Gilded ornament", (.400, .315, .120), .38, .55)
    roof = material("Dark slate", (.072, .077, .088), .85, double_sided=True)
    mansard = material("Mansard slate", (.058, .063, .073), .84,
                       double_sided=True)
    zinc = material("Zinc ridge moulding and standing seam", (.255, .265, .275),
                    .48, .45)
    glass = material("Glazing", (.048, .051, .056), .96, double_sided=True)
    metal = material("Marquise steel and glass frame", (.290, .300, .310), .38,
                     .55, double_sided=True)
    yard = material("Forecourt paving", (.360, .335, .280), .97)
    m = mesh

    prism_ring(m, RING, BASE, -0.10, yard)

    # 1. Main casino range, its plinth, cornice and mansard roof.
    box(m, REAR, -SIDE, FRONT, SIDE, BASE, EAVE, stone)
    rusticated_plinth(m, lod, stone, rust)
    box(m, REAR - .30, -SIDE - .30, FRONT + .30, SIDE + .30, 13.05, 13.55,
        trim)
    cornice(m, FRONT - .30, -SIDE - .30, FRONT + .62, SIDE + .30, 13.35,
            stone, trim, lod, dentils=True)
    cornice(m, REAR - .62, -SIDE - .30, REAR + .30, SIDE + .30, 13.35,
            stone, trim, lod, dentils=True)

    # mansard roof: steep lower slopes, shallow crown, flat top
    ex, ey, bx, by, tx, ty = 26.4, 56.4, 14.0, 44.0, 8.0, 38.0
    m.add([(ex, ey, 14.0), (-ex, ey, 14.0), (-bx, by, 19.5), (bx, by, 19.5)],
          [(0, 1, 2, 3)], mansard)
    m.add([(-ex, -ey, 14.0), (ex, -ey, 14.0), (bx, -by, 19.5),
           (-bx, -by, 19.5)], [(0, 1, 2, 3)], mansard)
    m.add([(ex, -ey, 14.0), (ex, ey, 14.0), (bx, by, 19.5),
           (bx, -by, 19.5)], [(0, 1, 2, 3)], mansard)
    m.add([(-ex, ey, 14.0), (-ex, -ey, 14.0), (-bx, -by, 19.5),
           (-bx, by, 19.5)], [(0, 1, 2, 3)], mansard)
    m.add([(bx, by, 19.5), (-bx, by, 19.5), (-tx, ty, 22.0), (tx, ty, 22.0)],
          [(0, 1, 2, 3)], mansard)
    m.add([(-bx, -by, 19.5), (bx, -by, 19.5), (tx, -ty, 22.0),
           (-tx, -ty, 22.0)], [(0, 1, 2, 3)], mansard)
    m.add([(bx, -by, 19.5), (bx, by, 19.5), (tx, ty, 22.0),
           (tx, -ty, 22.0)], [(0, 1, 2, 3)], mansard)
    m.add([(-bx, by, 19.5), (-bx, -by, 19.5), (-tx, -ty, 22.0),
           (-tx, ty, 22.0)], [(0, 1, 2, 3)], mansard)
    box(m, -tx, -ty, tx, ty, 21.8, 22.1, mansard)

    # 2. Arcaded ground floor along the park front (+X), 8 bays.
    if lod < 2:
        bays = 8 if lod == 0 else 4
        span = 44.0
        pitch = span / bays
        for k in range(bays):
            yc = -span / 2 + pitch * (k + .5)
            arcade_bay(m, FRONT, yc, pitch - .30, .55, 4.55, 6.6,
                       stone, trim, glass, lod)
        # arcade entablature / balcony floor above the bays
        box(m, FRONT - .10, -22.6, FRONT + .58, 22.6, 6.6, 7.15, trim)
        box(m, FRONT - .10, -22.4, FRONT + .44, 22.4, 7.15, 7.42, stone)
    else:
        box(m, FRONT - .10, -22.6, FRONT + .34, 22.6, 0.0, 7.4, stone)

    # 3. Corinthian pilasters over the arcade piers, first floor.
    if lod < 2:
        n_pil = 9 if lod == 0 else 5
        for k in range(n_pil):
            y = -22.0 + 44.0 * k / (n_pil - 1)
            pilaster(m, FRONT, y, 7.35, PILASTER_TOP, "+X", stone, trim, lod)
        for k in range(3):
            y = -44.0 + 44.0 * k
            pilaster(m, REAR, y, 1.5, 12.9, "-X", stone, trim, lod, w=.82)
        for s in (-1, 1):
            for k in range(6 if lod == 0 else 4):
                x = -20.0 + 40.0 * k / (5 if lod == 0 else 3)
                pilaster(m, x, s * SIDE, 1.5, 12.9, "+Y" if s > 0 else "-Y",
                         stone, trim, lod, w=.80, depth=.36)

    # 4. First-floor windows between the pilasters.
    if lod < 2:
        ys = (-19.25, -13.75, -8.25, -2.75, 2.75, 8.25, 13.75, 19.25)
        if lod == 1:
            ys = (-16.5, -5.5, 5.5, 16.5)
        for y in ys:
            if abs(y) < 6.5:
                continue  # marquise/entrance bay
            window_bay(m, FRONT, y, 8.05, 2.5, 4.15, trim, glass, lod)
        for s in (-1, 1):
            for x in ((-17.0, 0.0, 17.0) if lod == 0 else (-11.0, 11.0)):
                arch_window(m, x, s * (SIDE + .02), 1, 0, 0, s, 7.9, 2.1, 3.9,
                            glass, trim, n=6, bars=2 if lod == 0 else 0)
        if lod == 0:
            arch_window(m, FRONT, 16.0, 0, 1, 1, 0, 8.0, 2.0, 3.8, glass, trim,
                        n=6, bars=2)

    # 5. Roof balustrade along the park front and the long sides.
    if lod < 2:
        balustrade(m, FRONT + .34, -22.6, FRONT + .34, 22.6, 14.0,
                   stone, trim, lod)
        # side runs at the eave, inset behind the pavilions
        for s in (-1, 1):
            balustrade(m, FRONT + .20, s * 30.0, FRONT + .20, s * 52.0, 14.0,
                       stone, trim, lod)
        # rear runs between the corner pavilions
        for s in (-1, 1):
            balustrade(m, REAR - .20, s * 30.0, REAR - .20, s * 52.0, 14.0,
                       stone, trim, lod)
        # pedestals with urns on the front corners
        for y in (-22.6, 22.6):
            box(m, FRONT - .10, y - .42, FRONT + .54, y + .42, 13.9, 15.1, stone)
            urn(m, FRONT + .22, y, 15.1, .95, stone, trim, lod)

    # 6. Dormer lucarnes on all four mansard slopes.
    if lod < 2:
        for x in ((-16, -8, 0, 8, 16) if lod == 0 else (-10, 4)):
            for s in (-1, 1):
                dormer(m, x, s * 49.0, 16.0, "+Y" if s > 0 else "-Y",
                       stone, trim, glass, lod)
        for y in ((-34, -22, 22, 34) if lod == 0 else (-28, 28)):
            dormer(m, 20.0, y, 16.0, "+X", stone, trim, glass, lod)
            if lod == 0:
                dormer(m, -20.0, y, 16.0, "-X", stone, trim, glass, lod)
        # oeil-de-boeuf on the crown slopes
        if lod == 0:
            for y in (-20, 0, 20):
                for s in (-1, 1):
                    m.beam((s * 8.1, y - 1.0, 21.0), (s * 8.1, y + 1.0, 21.0),
                           .16, zinc, depth=.12)

    # 7. Zinc ridge cresting and slate courses.
    if lod < 2:
        step = 2.6 if lod == 0 else 5.2
        n_seam = int(48.0 / step)
        for k in range(1, n_seam):
            x = -24.0 + 48.0 * k / n_seam
            xb = x * 14.0 / 26.4
            for s in (-1, 1):
                m.beam((x, s * 56.4, 14.04), (xb, s * 44.0, 19.54), .07,
                       zinc, depth=.06)
        for sy in (-1, 1):
            box(m, -14.25, sy * 44.18 - .14, 14.25, sy * 44.18 + .14,
                19.45, 19.72, zinc)
            box(m, -8.1, sy * 38.1 - .14, 8.1, sy * 38.1 + .14, 21.95,
                22.24, zinc)
        for sx in (-1, 1):
            box(m, sx * 14.18 - .14, -44.2, sx * 14.18 + .14, 44.2, 19.45,
                19.72, zinc)
            box(m, sx * 8.1 - .14, -38.1, sx * 8.1 + .14, 38.1, 21.95,
                22.24, zinc)
        # courses on the front (park) mansard slope
        if lod == 0:
            for k in range(11):
                t = (k + .5) / 11
                xx = 26.4 + (14.0 - 26.4) * t
                zz = 14.0 + 5.5 * t
                m.beam((xx, -44.0, zz + .03), (xx, 44.0, zz + .03), .05,
                       zinc, depth=.045)
        # ridge cresting spikes along the front break line
        if lod == 0:
            n = int(88.0 / 2.2)
            for k in range(n):
                y = -44.0 + 88.0 * (k + .5) / n
                m.beam((13.9, y, 19.55), (13.9, y, 20.25), .08, zinc,
                       depth=.08, sides=4)
        # flat-top skylight and roof seams break the large mansard plateau
        box(m, -4.6, -18.0, 4.6, 18.0, 22.10, 22.18, glass)
        for sy in (-1, 1):
            m.beam((-4.8, sy * 18.0, 22.12), (4.8, sy * 18.0, 22.12), .16,
                   zinc, depth=.10)
        for sx in (-1, 1):
            m.beam((sx * 4.8, -18.0, 22.12), (sx * 4.8, 18.0, 22.12), .16,
                   zinc, depth=.10)
        for y in range(-34, 35, 6):
            m.beam((-7.8, y, 22.12), (7.8, y, 22.12), .07, zinc, depth=.05)

    # 8. Projecting corner pavilions at all four corners.
    for sy in (-1, 1):
        for sx, facing in ((1, "+X"), (-1, "-X")):
            x0 = 24.6 if sx > 0 else -28.4
            x1 = 28.4 if sx > 0 else -24.6
            y0 = sy * 46.0
            y1 = sy * 56.18
            lo, hi = min(y0, y1), max(y0, y1)
            cx, cy = (x0 + x1) / 2, (lo + hi) / 2
            box(m, x0, lo, x1, hi, BASE, 16.4, stone)
            box(m, min(x0, x1) - .22, lo - .22, max(x0, x1) + .22, hi + .22,
                15.7, 16.4, trim)
            cornice(m, min(x0, x1) - .22, lo - .22, max(x0, x1) + .22, hi + .22,
                    15.9, stone, trim, lod, depth=.34)
            # low hipped pavilion roof and balustrade
            m.block(cx, cy, 16.4, x1 - x0, hi - lo, 1.55, mansard,
                    top=((x1 - x0) * .58, (hi - lo) * .58))
            box(m, cx - (x1 - x0) * .28, cy - (hi - lo) * .28,
                cx + (x1 - x0) * .28, cy + (hi - lo) * .28, 17.9, 18.1, mansard)
            if lod < 2:
                # rusticated corner quoins
                for k in range(4):
                    zz = 2.0 + 3.1 * k
                    for qx in (x0, x1):
                        for qy in (lo, hi):
                            box(m, qx - .22, qy - .22, qx + .22, qy + .22,
                                zz, zz + 1.2, rust)
                for k in range(2 if lod == 0 else 1):
                    xx = min(x0, x1) + (max(x0, x1) - min(x0, x1)) * (k + .5) / \
                        (2 if lod == 0 else 1)
                    pilaster(m, xx, sy * (56.0 if sy > 0 else -56.0), 9.2, 15.6,
                             "+Y" if sy > 0 else "-Y", stone, trim, lod, w=.62,
                             depth=.30)
                # large arched pavilion window facing the park / rear
                arch_window(m, x1 if sx > 0 else x0, (lo + hi) / 2,
                            0, 1, (1 if sx > 0 else -1), 0, 2.4, 3.4, 10.2,
                            glass, trim, n=8, bars=3 if lod == 0 else 1)
                for k in range(2 if lod == 0 else 1):
                    yy = lo + (hi - lo) * (k + .5) / (2 if lod == 0 else 1)
                    arch_window(m, x1 if sx > 0 else x0, yy, 0, 1,
                                (1 if sx > 0 else -1), 0, 13.2, 1.4, 1.9,
                                glass, trim, n=4)
                balustrade(m, x1 + .10 if sx > 0 else x0 - .10, lo + .2,
                           x1 + .10 if sx > 0 else x0 - .10, hi - .2, 16.4,
                           stone, trim, lod)
                # segmental pediment over the park-facing corner pavilions
                if sx > 0:
                    curved_pediment(m, x1 + .05, (lo + hi) / 2, 0, 1, 1, 0,
                                    16.4, 4.4, 2.5, stone, trim)
                    urn(m, x1 + .10, (lo + hi) / 2, 18.9, 1.0, stone, trim, lod)
                if lod == 0 and sx < 0:
                    for qy in (lo, hi):
                        urn(m, x0 - .10, qy, 16.4, .9, stone, trim, lod)

    # 9. Central pavilion, grand entrance, curved pediment, dome and gilded finial.
    box(m, FRONT, -14.0, 30.4, 14.0, BASE, 18.6, stone)
    box(m, FRONT, -14.4, 30.4, 14.4, 17.8, 18.6, trim)
    for s in (-1, 1):
        for k in range(3):
            y = s * (3.5 + 4.2 * k)
            pilaster(m, 30.4, y, 9.0, 17.6, "+X", stone, trim, lod, w=.80,
                     depth=.36)
    cornice(m, FRONT, -14.4, 30.4 + .30, 14.4, 18.2, stone, trim, lod, depth=.34,
            dentils=True)
    curved_pediment(m, 30.3, 0.0, 0, 1, 1, 0, 18.6, 14.0, 4.0, stone, trim)
    if lod < 2:
        # grand recessed entrance arch and balcony, aligned on the marquise
        arcade_bay(m, 30.4, 0.0, 6.2, .45, 5.0, 7.2, stone, trim, glass, lod)
        # tall first-floor arched window above the entrance, under the pediment
        arch_window(m, 30.4, 0.0, 0, 1, 1, 0, 9.4, 4.6, 6.6, glass, trim,
                    n=8, bars=3 if lod == 0 else 1)
        for s in (-1, 1):
            m.beam((30.42, s * 2.65, 9.2), (30.42, s * 2.65, 16.0), .28,
                   trim, depth=.28)
        box(m, 30.35, -4.6, 31.0, 4.6, 7.2, 7.8, trim)
        if lod == 0:
            balustrade(m, 30.95, -4.2, 30.95, 4.2, 7.8, stone, trim, lod,
                       height=.85, spacing=.62)
            for s in (-1, 1):
                urn(m, 30.95, s * 4.3, 8.65, .8, stone, trim, lod)
            # carved cartouche in the pediment
            box(m, 30.36, -.9, 30.7, .9, 19.4, 20.5, trim)
            m.beam((30.34, -.8, 20.4), (30.34, 0.0, 21.2), .18, gold)
            m.beam((30.34, 0.0, 21.2), (30.34, .8, 20.4), .18, gold)
    if lod < 2:
        balustrade(m, 30.4 + .10, -13.4, 30.4 + .10, -1.6, 18.6, stone, trim, lod)
        balustrade(m, 30.4 + .10, 1.6, 30.4 + .10, 13.4, 18.6, stone, trim, lod)
    # low dome behind the front pavilion over the auditorium
    for k in range(7):
        t = k / 6
        r = 9.6 * math.cos(t * math.pi / 2)
        z = 18.6 + 5.4 * math.sin(t * math.pi / 2)
        nxt = [(20.0 + r * math.cos(math.tau * i / 24),
                r * math.sin(math.tau * i / 24)) for i in range(24)]
        if k == 0:
            prev = nxt
            zprev = z
            continue
        m.add([(x, y, zprev) for x, y in prev]
              + [(x, y, z) for x, y in nxt],
              [(i, (i + 1) % 24, 24 + (i + 1) % 24, 24 + i)
               for i in range(24)], roof)
        prev, zprev = nxt, z
    box(m, 19.6, -.45, 20.4, .45, 23.8, 26.0, gold)

    # 10. Side pavilions on the park front with curved pediments.
    for py in (-34.0, 34.0):
        box(m, FRONT, py - 7.0, 29.4, py + 7.0, BASE, 17.6, stone)
        box(m, FRONT, py - 7.4, 29.4, py + 7.4, 16.8, 17.6, trim)
        cornice(m, FRONT, py - 7.4, 29.4 + .24, py + 7.4, 17.2, stone, trim, lod,
                depth=.32)
        curved_pediment(m, 29.3, py, 0, 1, 1, 0, 17.6, 7.0, 3.0, stone, trim)
        for s in (-1, 1):
            pilaster(m, 29.4, py + s * 5.0, 9.0, 16.6, "+X", stone, trim, lod,
                     w=.70, depth=.32)
        if lod < 2:
            arch_window(m, FRONT + .02, py, 0, 1, 1, 0, 4.6, 7.2, 11.0, glass,
                        trim, n=9, bars=3 if lod == 0 else 1)
            for s in (-1, 1):
                arch_window(m, FRONT + .02, py + s * 4.0, 0, 1, 1, 0, 2.2, 1.4,
                            3.2, glass, trim, n=5)

    # 11. Raised recessed stage/fly-tower crown behind the auditorium.
    box(m, -27.0, -14.0, -14.0, 14.0, BASE, 21.4, stone)
    box(m, -27.2, -14.2, -13.8, 14.2, 20.6, 21.4, trim)
    cornice(m, -27.2, -14.2, -13.8, 14.2, 21.1, stone, trim, lod, depth=.30)
    gable_y(m, -27.0, -14.0, -14.0, 14.0, 21.4, 23.3, mansard)
    if lod < 2:
        for s in (-1, 1):
            box(m, -26.9, s * 13.6, -14.1, s * 14.2, 12.0, 20.4, stone)
            # tall louvred stage vents
            for k in range(3):
                y = s * (4.4 + 4.5 * k)
                face(m, (-26.85, y - 2.0, 13.0), (-26.85, y + 2.0, 13.0),
                     (-26.85, y + 2.0, 19.2), (-26.85, y - 2.0, 19.2), glass)
                for l in range(6):
                    zz = 13.4 + 5.6 * l / 6
                    m.beam((-26.9, y - 2.1, zz), (-26.9, y + 2.1, zz), .13,
                           zinc, depth=.10)
                box(m, -26.95, y - 2.4, -26.55, y + 2.4, 12.7, 13.0, trim)
        # corner buttress pilasters
        for sy in (-1, 1):
            pilaster(m, -26.9, sy * 13.4, 2.0, 20.2, "+X", stone, trim, lod,
                     w=.80, depth=.34)
    # crown vent and crest
    box(m, -25.0, -2.6, -16.0, 2.6, 23.0, 23.7, mansard)
    box(m, -21.0, -.16, -20.0, .16, 23.7, 24.0, zinc)

    # 12. Art Nouveau wrought-iron and glass marquise over the entrance.
    if lod < 2:
        y_half = 10.5
        n_pan = 8 if lod == 0 else 4
        for k in range(n_pan):
            ya = -y_half + 2 * y_half * k / n_pan
            yb = -y_half + 2 * y_half * (k + 1) / n_pan
            m.add([(30.45, ya, 8.08), (32.28, ya, 7.58),
                   (32.28, yb, 7.58), (30.45, yb, 8.08)],
                  [(0, 1, 2, 3)], glass)
        ribs = (-11.0, -8.8, -6.6, -4.4, -2.2, 0.0, 2.2, 4.4, 6.6, 8.8, 11.0)
        if lod == 1:
            ribs = (-10.5, -3.5, 3.5, 10.5)
        for y in ribs:
            pts = ((30.42, y, 8.10), (31.0, y, 8.02), (31.8, y, 7.82),
                   (32.28, y, 7.58))
            for a, b in zip(pts, pts[1:]):
                m.beam(a, b, .16, metal, depth=.18)
        for y in (-y_half, y_half):
            m.beam((30.45, y, 8.08), (32.28, y, 7.58), .20, metal, depth=.22)
        m.beam((32.28, -y_half, 7.58), (32.28, y_half, 7.58), .20, metal,
               depth=.24)
        m.beam((30.42, -y_half, 8.10), (30.42, y_half, 8.10), .16, metal,
               depth=.16)
        if lod == 0:
            n_val = 22
            for k in range(n_val):
                ya = -y_half + 2 * y_half * k / n_val
                yb = -y_half + 2 * y_half * (k + .5) / n_val
                yc = -y_half + 2 * y_half * (k + 1) / n_val
                m.beam((32.31, ya, 7.50), (32.33, yb, 6.95), .09, metal,
                       depth=.08)
                m.beam((32.33, yb, 6.95), (32.31, yc, 7.50), .09, metal,
                       depth=.08)
        for y in (-9.0, -4.5, 0.0, 4.5, 9.0):
            m.beam((32.28, y, 0.30), (32.28, y, 7.52), .16, metal, sides=8)
            m.block(32.28, y, 7.34, .46, .46, .18, metal)
        # central crest over the entrance
        m.beam((30.55, -2.0, 8.30), (30.75, 0.0, 9.35), .13, metal, depth=.13)
        m.beam((30.75, 0.0, 9.35), (30.55, 2.0, 8.30), .13, metal, depth=.13)
        box(m, 30.45, -.35, 30.75, .35, 9.25, 9.85, gold)

    # 13. Grand terrace steps and flanking cheeks on the park front.
    if lod < 2:
        n_steps = 7
        for i in range(n_steps):
            x0 = 30.4 + i * .25
            x1 = x0 + .25
            ztop = .20 - i * .35
            box(m, x0, -10.2, x1, 10.2, ztop - .35, ztop, trim)
        for s in (-1, 1):
            box(m, 30.4, s * 10.2, 32.10, s * 10.9, -2.65, .55, stone)
            if lod == 0:
                for y in (-10.6, -7.6, -4.6, -1.6, 1.6, 4.6, 7.6, 10.6):
                    box(m, 32.32, y - .22, 32.33, y + .22, -2.30, .45, trim)

    # 14. Rear service front, end pavilions and chimneys.
    if lod < 2:
        for y in range(-48, 49, 8):
            box(m, REAR - .34, y - .9, REAR + .05, y + .9, 3.0, 7.0, glass)
            if lod == 0:
                box(m, REAR - .40, y - 1.12, REAR - .30, y + 1.12, 2.86, 3.0,
                    trim)
                box(m, REAR - .40, y - 1.12, REAR - .30, y + 1.12, 7.0, 7.14,
                    trim)
        for py in (-56.0, 56.0):
            box(m, -8.0, py - 3.0, 8.0, py + 3.0, 14.0, 17.0, stone)
            box(m, -8.4, py - 3.4, 8.4, py + 3.4, 16.4, 17.2, trim)
            gable_x(m, -8.0, 8.0, py - 3.0, py + 3.0, 17.0, 18.8, mansard)
            if lod == 0:
                for x in (-6.6, -2.2, 2.2, 6.6):
                    pilaster(m, x, py + (3.0 if py > 0 else -3.0), 14.4, 16.8,
                             "+Y" if py > 0 else "-Y", stone, trim, lod, w=.58,
                             depth=.22)
        if lod == 0:
            for y in (-44, -22, 0, 22, 44):
                box(m, -8.5, y - .9, -6.2, y + .9, 22.0, 24.6, stone)
                box(m, -8.9, y - 1.15, -5.8, y + 1.15, 24.2, 24.9, trim)
                box(m, -8.9, y - 1.15, -5.8, y + 1.15, 24.6, 25.2, stone)
        else:
            for y in (-30, 0, 30):
                box(m, -8.4, y - .9, -6.4, y + .9, 22.0, 24.6, stone)
    else:
        for y in (-30, 0, 30):
            box(m, -8.4, y - .9, -6.4, y + .9, 22.0, 24.6, stone)

    m.verts = [(x, y, z) for x, y, z in m.verts]


if __name__ == "__main__":
    export("vichy-opera", SIZE, build, grade=(26.0 - OX, -OY))
