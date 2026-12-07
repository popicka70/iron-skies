"""Nesvizh Castle (spec 0010, Belarus batch) — 1944 state: intact.

The Radziwill palace-fortress (1583-1604, Bernardoni): a bastion circuit on
the castle island, inside which the ensemble runs west-to-east on one axis —
the gate range with its octagonal helm-roofed tower at the west, two-storey
gallery wings with arcaded court faces on north and south, and the
three-storey palace block with four octagonal corner turrets and the
dome-crowned chapel tower at the east.

1944 state: intact and roofed. The castle housed a German military hospital
1941-44 and afterwards the "Nesvizh" sanatorium (evidence chain in
docs/art/landmark-references.md R30), so the roofs, helmets and domes stand;
what the war took was the interiors (the collections were shipped to
Germany), which a shell model cannot show. The 2002 fire and the 2004-12
restoration are post-period and are not modelled.

Shape and colour from the open-licence photographs (CC BY 4.0 2026-09-16
set; CC BY 4.0 IS PAN 2005-01-29 set): pale ochre walls with white-grey
pilasters and dressings, deep brick-red tile roofs (the photographs show
red-orange tiles; round 1's salmon read too bright and too pink, so round 2
deepens the value until it reads dark from the air), dark helm roofs on the
gate tower and the corner turrets, and low grass ramparts — the brick
revetments of the photos sit below the sampled grade in the model so the
terrain hides them.

Frame: the model is authored in the placement frame of the manual toml
rectangle (heading 90 deg, 266.08 x 257.5 m, the axis-aligned bbox of the
OSM rampart circuit way/1093132949 — round 2 removed the rampart-width
buffer round 1 added outward, which double-counted the rampart and made the
footprint read oversized); +X east along the ensemble axis, origin at the
rectangle centre. The rampart band traces the OSM circuit inside that
rectangle (the circuit line is the rampart's outer edge); the ensemble sits
on the west-east axis per the photograph reads. Ground: the castle island
is taken by the terrain; round 2 sinks the island apron and the court
paving below the sampled grade (they fill the plan but never read as a
slab) and keeps the rampart/bastions as low grass-coloured shapes at grade,
per the Krumlov round-2 earthwork rule.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (266.08, 257.5)     # bbox of the OSM rampart circuit way/1093132949
BASE = -3.0                 # footings below the sampled grade
CIRCUIT_SHIFT = (16.990, 1.820)   # dump origin -> rectangle centre

# OSM rampart circuit way/1093132949, dump metres about (53.222814, 26.692020).
CIRCUIT = [
    (109.13, 35.05), (110.17, 36.56), (110.34, 40.59), (108.99, 43.65),
    (106.76, 45.31), (100.66, 48.13), (89.81, 53.10), (14.81, 84.92),
    (-11.81, 98.28), (-26.20, 107.90), (-52.89, 122.98), (-65.49, 126.93),
    (-76.35, 101.03), (-88.33, 70.62), (-92.91, 55.29), (-92.77, 52.41),
    (-91.41, 49.85), (-88.34, 47.10), (-94.09, 35.76), (-97.13, 35.88),
    (-101.47, 35.65), (-106.10, 31.16), (-137.18, -14.23), (-146.23, -26.04),
    (-150.03, -32.79), (-145.17, -36.75), (-125.68, -45.47), (-114.65, -50.09),
    (-80.99, -63.39), (-58.88, -73.10), (-36.35, -85.27), (5.51, -113.50),
    (38.23, -130.30), (43.57, -130.57), (48.81, -130.13), (54.23, -127.19),
    (62.82, -121.63), (94.39, -56.96), (113.25, -19.36), (114.75, -15.69),
    (116.05, -9.68), (114.57, -7.76), (112.39, -7.52), (109.74, -8.31),
    (106.85, -9.90), (99.37, -20.04), (96.12, -24.96),
]

# Ensemble (model frame): gate range at the west, gallery wings north/south,
# palace block at the east.
GATE_X0, GATE_X1 = -104.0, -88.0
WING_X0, WING_X1 = -88.0, 30.0
WING_Y0, WING_Y1 = 52.0, 64.0     # court face / outer face of each wing
WING_TOP = 8.0
PAL_X0, PAL_X1 = 30.0, 96.0
PAL_Y = 52.0
PAL_TOP = 12.6
GATE_T = (-96.0, 0.0)             # gate tower centre
GATE_R = 5.6


def poly_pts(pts, z):
    return [(x, y, z) for x, y in pts]


def ribbon(line, w_out, w_in):
    """Offset polylines of an open line: w_out to the right, w_in to the left.

    The circuit runs counter-clockwise, so the left side is the interior.
    """
    n = len(line)
    outs, ins = [], []
    for i in range(n):
        a = line[max(i - 1, 0)]
        b = line[min(i + 1, n - 1)]
        ux, uy = b[0] - a[0], b[1] - a[1]
        l = math.hypot(ux, uy) or 1.0
        ux, uy = ux / l, uy / l
        nx, ny = -uy, ux          # left normal
        p = line[i]
        outs.append((p[0] - nx * w_out, p[1] - ny * w_out))
        ins.append((p[0] + nx * w_in, p[1] + ny * w_in))
    return outs, ins


def quad(m, a, b, c, d, mat):
    """One quad a-b-c-d."""
    m.add([(a[0], a[1], a[2]), (b[0], b[1], b[2]),
           (c[0], c[1], c[2]), (d[0], d[1], d[2])], [(0, 1, 2, 3)], mat)


def ngon(cx, cy, r, n, rot=0.0):
    return [(cx + math.cos(rot + math.tau * i / n) * r,
             cy + math.sin(rot + math.tau * i / n) * r) for i in range(n)]


def cyl(m, cx, cy, r, z0, z1, mat, n=8, rot=0.0):
    ring = ngon(cx, cy, r, n, rot)
    v = poly_pts(ring, z0) + poly_pts(ring, z1)
    f = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
    f.append(tuple(range(n)))          # top cap
    m.add(v, f, mat)


def cone(m, cx, cy, z, r, h, mat, n=8, rot=0.0):
    ring = ngon(cx, cy, r, n, rot)
    v = poly_pts(ring, z) + [(cx, cy, z + h)]
    m.add(v, [(i, (i + 1) % n, n) for i in range(n)], mat)


def box(m, x0, y0, x1, y1, z0, z1, mat):
    m.add([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
           (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], mat)


def dark_panel(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, depth=0.12):
    """One dark window panel straddling a flat face."""
    plan = [(cx + ux * s * w / 2 + nx * e * depth,
             cy + uy * s * w / 2 + ny * e * depth)
            for s, e in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.add([(x, y, z) for x, y in plan] + [(x, y, z + h) for x, y in plan],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mat)


def window_row(m, x0, x1, y, face_ny, z, w, h, pitch, void, trim, lod,
               axis="x"):
    """Dark voids with sill/lintel dressings along a face."""
    n = max(int((x1 - x0) // pitch), 1)
    for i in range(1, n):
        t = x0 + (x1 - x0) * i / n
        if axis == "x":
            cx, cy = t, y
            ux, uy = 1.0, 0.0
        else:
            cx, cy = y, t
            ux, uy = 0.0, 1.0
        dark_panel(m, cx, cy, ux, uy, 0.0 if axis == "x" else face_ny,
                   face_ny if axis == "x" else 0.0, z, w, h, void,
                   .14 if lod == 0 else .08)
        if lod == 0:
            for zs in (z - .16, z + h):
                quad(m, (cx - ux * w * .68 - ux * 0 + (0 if axis == "x"
                                               else face_ny * .06),
                         cy - uy * w * .68 + (face_ny * .06 if axis == "x"
                                              else 0), zs),
                     (cx + ux * w * .68 + (0 if axis == "x" else face_ny * .06),
                      cy + uy * w * .68 + (face_ny * .06 if axis == "x"
                                           else 0), zs),
                     (cx + ux * w * .68 + (0 if axis == "x" else face_ny * .06),
                      cy + uy * w * .68 + (face_ny * .06 if axis == "x"
                                           else 0), zs + .16),
                     (cx - ux * w * .68 + (0 if axis == "x" else face_ny * .06),
                      cy - uy * w * .68 + (face_ny * .06 if axis == "x"
                                           else 0), zs + .16), trim)


def build(mesh, lod):
    wall = material("Nesvizh walls", (.83, .74, .50), .9)
    trim = material("Nesvizh dressings", (.85, .83, .77), .88,
                    double_sided=True)
    # Round 3: (.33,.14,.10) read salmon-pink in game (the same linear-albedo
    # lift that made the Mir brick salmon); a weathered red-tile roof is a
    # dark brick red before lighting.
    roof = material("Nesvizh roofs", (.15, .06, .045), .8, double_sided=True)
    dark = material("Nesvizh helm roofs", (.10, .11, .12), .7)
    void = material("Window void", (.05, .05, .05), .98, double_sided=True)
    # Round 3: (.36,.43,.24) read as a bright pale slab under the game sun;
    # the apron and ramparts are now a dark grass-earth tone (sRGB
    # ~.31/.33/.24 before lighting) so they sink into the terrain read.
    grass = material("Rampart grass", (.08, .085, .05), .97)
    # Round 3: same lighting lift as the apron; the court paving darkens to a
    # worn earth-stone instead of a pale slab.
    court = material("Court paving", (.14, .13, .11), .96)
    m = mesh

    line = [(x + CIRCUIT_SHIFT[0], y + CIRCUIT_SHIFT[1])
            for x, y in CIRCUIT]

    # island apron: sunk below the sampled grade — it fills the plan for the
    # fit check but never reads as a slab from the air
    hx, hy = SIZE[0] / 2, SIZE[1] / 2
    m.add([(-hx, -hy, -.6), (hx, -hy, -.6), (hx, hy, -.6), (-hx, hy, -.6)],
          [(0, 1, 2, 3)], grass)

    # rampart: low grass berm tracing the OSM circuit (the circuit line is
    # the rampart outer edge), top a hand's breadth above the sampled grade
    out, inn = ribbon(line, 8.0, 0.0)
    v, f = [], []
    for i in range(len(out) - 1):
        a, b = out[i], out[i + 1]
        c, d = inn[i + 1], inn[i]
        base = len(v)
        v.extend([(a[0], a[1], .15), (b[0], b[1], .15),
                  (c[0], c[1], .15), (d[0], d[1], .15)])
        f.append((base, base + 1, base + 2, base + 3))
        base = len(v)
        v.extend([(a[0], a[1], BASE), (b[0], b[1], BASE),
                  (b[0], b[1], .15), (a[0], a[1], .15)])
        f.append((base, base + 1, base + 2, base + 3))
    m.add(v, f, grass)

    # gate range across the west end, passage left open under a lintel block
    box(m, GATE_X0, -WING_Y1, GATE_X1, -2.25, BASE, WING_TOP, wall)
    box(m, GATE_X0, 2.25, GATE_X1, WING_Y1, BASE, WING_TOP, wall)
    box(m, GATE_X0, -2.25, GATE_X1, 2.25, 5.6, WING_TOP, wall)
    dark_panel(m, GATE_X0, 0, 0, 1, -1, 0, 0.0, 4.5, 5.6, void, .3)
    # gate range roof: low hipped band
    for s in (-1, 1):
        quad(m, (GATE_X0 - .6, s * (WING_Y1 + .6), WING_TOP),
             (GATE_X1 + .6, s * (WING_Y1 + .6), WING_TOP),
             (GATE_X1 + .6, 0.0, WING_TOP + 2.6),
             (GATE_X0 - .6, 0.0, WING_TOP + 2.6), roof)
    # gate tower: octagonal shaft, tall drum, dark helm, lantern, finial —
    # round 2 raises the apex to ~34 m (the round-1 tower read stubby next
    # to the palace; the 2026-07/10 CC BY views show the tower well above
    # every range)
    cyl(m, GATE_T[0], GATE_T[1], GATE_R, BASE, 14.5, wall, 8, math.pi / 8)
    cyl(m, GATE_T[0], GATE_T[1], GATE_R + .3, 14.5, 15.2, trim, 8,
        math.pi / 8)
    cyl(m, GATE_T[0], GATE_T[1], 4.6, 15.2, 25.5, wall, 8, math.pi / 8)
    cyl(m, GATE_T[0], GATE_T[1], 4.9, 25.5, 26.0, trim, 8, math.pi / 8)
    cone(m, GATE_T[0], GATE_T[1], 26.0, 5.2, 6.8, dark, 8, math.pi / 8)
    cyl(m, GATE_T[0], GATE_T[1], 1.1, 32.8, 33.4, trim, 6)
    cone(m, GATE_T[0], GATE_T[1], 33.4, .8, .8, dark, 6)
    if lod < 2:
        for ang in (0, math.pi / 2, math.pi, 3 * math.pi / 2):
            px = GATE_T[0] + math.cos(ang) * GATE_R
            py = GATE_T[1] + math.sin(ang) * GATE_R
            dark_panel(m, px, py, -math.sin(ang), math.cos(ang),
                       math.cos(ang), math.sin(ang), 9.5, 1.4, 2.6, void)
            dark_panel(m, GATE_T[0] + math.cos(ang) * 4.6,
                       GATE_T[1] + math.sin(ang) * 4.6,
                       -math.sin(ang), math.cos(ang),
                       math.cos(ang), math.sin(ang), 20.0, 1.0, 2.2, void)
        for s in (-1, 1):
            for i in range(1, 10):
                x = GATE_X0 + (GATE_X1 - GATE_X0) * i / 10
                if abs(x) < 6:
                    continue
                dark_panel(m, x, s * WING_Y1, 1, 0, 0, s, 2.2, 1.6, 3.0, void)
                dark_panel(m, x, s * WING_Y0, 1, 0, 0, -s, 1.6, 1.6, 3.0,
                           void, .1)

    # gate-range corner turrets with dark cones (round 2: raised a storey)
    for s in (-1, 1):
        cyl(m, GATE_X0 + 1.5, s * (WING_Y1 - 1.5), 1.9, BASE, 13.5, wall, 8,
            math.pi / 8)
        cone(m, GATE_X0 + 1.5, s * (WING_Y1 - 1.5), 13.5, 2.4, 3.8, dark, 8,
             math.pi / 8)

    # gallery wings north and south
    for s in (-1, 1):
        y_c, y_o = s * WING_Y0, s * WING_Y1
        box(m, WING_X0, min(y_c, y_o), WING_X1, max(y_c, y_o), BASE,
            WING_TOP, wall)
        ridge = s * (WING_Y0 + WING_Y1) / 2
        quad(m, (WING_X0 - .7, s * (WING_Y1 + .7), WING_TOP),
             (WING_X1 + .7, s * (WING_Y1 + .7), WING_TOP),
             (WING_X1 + .7, ridge, WING_TOP + 2.8),
             (WING_X0 - .7, ridge, WING_TOP + 2.8), roof)
        quad(m, (WING_X0 - .7, ridge, WING_TOP + 2.8),
             (WING_X1 + .7, ridge, WING_TOP + 2.8),
             (WING_X1 + .7, s * (WING_Y0 - .7), WING_TOP),
             (WING_X0 - .7, s * (WING_Y0 - .7), WING_TOP), roof)
        if lod < 2:
            n = int((WING_X1 - WING_X0) // 4.5)
            for i in range(1, n):
                x = WING_X0 + (WING_X1 - WING_X0) * i / n
                dark_panel(m, x, y_c, 1, 0, 0, -s, 0.0, 2.6, 3.4, void, .1)
                dark_panel(m, x, y_o, 1, 0, 0, s, 4.6, 1.6, 2.6, void)
            window_row(m, WING_X0, WING_X1, y_o, s, 4.6, 1.5, 2.2, 4.5,
                       void, trim, lod)
            quad(m, (WING_X0, y_o + s * .06, 7.4),
                 (WING_X1, y_o + s * .06, 7.4),
                 (WING_X1, y_o + s * .06, 7.8),
                 (WING_X0, y_o + s * .06, 7.8), trim)
    # chimneys on the wing roofs
    if lod == 0:
        for cxq in (-58, -20, 12):
            for s in (-1, 1):
                box(m, cxq - .6, s * 55 - .6, cxq + .6, s * 55 + .6,
                    WING_TOP, WING_TOP + 3.4, trim)

    # palace block: three storeys, hipped roof, corner turrets, chapel tower
    box(m, PAL_X0, -PAL_Y, PAL_X1, PAL_Y, BASE, PAL_TOP, wall)
    ridge_z = PAL_TOP + 4.0
    quad(m, (PAL_X0 - .7, -PAL_Y - .7, PAL_TOP),
         (PAL_X1 + .7, -PAL_Y - .7, PAL_TOP),
         (PAL_X1 + .7, 0, ridge_z), (PAL_X0 - .7, 0, ridge_z), roof)
    quad(m, (PAL_X0 - .7, 0, ridge_z), (PAL_X1 + .7, 0, ridge_z),
         (PAL_X1 + .7, PAL_Y + .7, PAL_TOP),
         (PAL_X0 - .7, PAL_Y + .7, PAL_TOP), roof)
    # central avant-corps with pediment on the court face
    box(m, PAL_X0 - 4.0, -16.0, PAL_X0, 16.0, BASE, PAL_TOP + 1.6, wall)
    m.add([(PAL_X0 - 4.0, -16.0, PAL_TOP + 1.6),
           (PAL_X0 - 4.0, 16.0, PAL_TOP + 1.6),
           (PAL_X0 - 4.0, 0, PAL_TOP + 4.6)], [(0, 1, 2)], trim)
    # corner turrets (round 2: raised a storey above the palace roof line)
    for tx in (PAL_X0 + 1.5, PAL_X1 - 1.5):
        for s in (-1, 1):
            cyl(m, tx, s * (PAL_Y - 1.5), 2.4, BASE, 18.0, wall, 8,
                math.pi / 8)
            cone(m, tx, s * (PAL_Y - 1.5), 18.0, 2.9, 3.8, dark, 8,
                 math.pi / 8)
    # chapel tower at the south-east corner with its dark dome
    cyl(m, PAL_X1 - 2.0, -(PAL_Y - 2.0), 3.2, BASE, 17.0, wall, 8,
        math.pi / 8)
    cyl(m, PAL_X1 - 2.0, -(PAL_Y - 2.0), 3.5, 17.0, 17.6, trim, 8,
        math.pi / 8)
    cone(m, PAL_X1 - 2.0, -(PAL_Y - 2.0), 17.6, 3.9, 4.4, dark, 8,
         math.pi / 8)
    if lod < 2:
        for fy, fn in ((-PAL_Y, -1), (PAL_Y, 1)):
            for z in (1.4, 5.0, 8.8):
                window_row(m, PAL_X0, PAL_X1, fy, fn, z, 1.5, 2.4, 4.2,
                           void, trim, lod)
        for fx, fns in ((PAL_X1, 1), (PAL_X0, -1)):
            for i in range(1, 10):
                y = -PAL_Y + 2 * PAL_Y * i / 10
                for z in (1.4, 5.0, 8.8):
                    dark_panel(m, fx, y, 0, 1, fns, 0, z, 1.5, 2.4, void)
        for y in (-11.0, -5.5, 5.5, 11.0):
            for z in (1.6, 5.2, 9.0):
                dark_panel(m, PAL_X0 - 4.0, y, 0, 1, -1, 0, z, 1.6, 2.6,
                           void)
        for zs in (4.4, 8.2):
            for fy, fn in ((-PAL_Y, -1), (PAL_Y, 1)):
                quad(m, (PAL_X0, fy + fn * .06, zs),
                     (PAL_X1, fy + fn * .06, zs),
                     (PAL_X1, fy + fn * .06, zs + .3),
                     (PAL_X0, fy + fn * .06, zs + .3), trim)

    # courtyard paving between the ranges, sunk with the apron
    m.add([(WING_X0, -WING_Y0, -.2), (PAL_X0 - 4.0, -WING_Y0, -.2),
           (PAL_X0 - 4.0, WING_Y0, -.2), (WING_X0, WING_Y0, -.2)],
          [(0, 1, 2, 3)], court)


if __name__ == "__main__":
    export("nesvizh-castle", SIZE, build)