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
set; CC BY 4.0 IS PAN 2005-01-29 set): pale cream-ochre stucco with white
pilasters and dressings, deep brick-red tile roofs, dark helm roofs on the
gate tower and the corner turrets, and low grass ramparts with brick
revetments. The cream/ochre stucco is capped at <=0.43 linear RGB so the
noon sun never clips; 0 textures.

Frame: the model is authored in the placement frame of the manual toml
rectangle (heading 90 deg, 266.08 x 257.5 m, the axis-aligned bbox of the
OSM rampart circuit way/1093132949); +X east along the ensemble axis, origin
at the rectangle centre. The rampart band traces the OSM circuit inside that
rectangle (the circuit line is the rampart's outer edge). Ground: the castle
island is taken by the terrain; the island apron and the court paving sit at
or just below the sampled grade, the rampart/bastions rise as low grass
earthworks with brick scarps, and the ensemble stands on the west-east axis.

Wave 43F (model-only): inside the unchanged rampart circuit, apron, ensemble
axis and 34.2 m gate-tower envelope the earthworks gain battered grass
parapets, brick scarps, six bastion salients and casemate arcades; the gate
range becomes a Baroque gatehouse with a rusticated arched portal, oculus,
pilasters and mansard roof; the octagonal lantern tower gains a balustraded
gallery, arched belfry stage, helm roof and finial; the gallery wings gain
arcaded court galleries, window surrounds, pilasters and dormered roofs; and
the palace gains giant-order pilasters, a pedimented avant-corps, dormered
mansard roofs, four corner turrets and the chapel's Baroque cupola.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face
from landmark_mesh import export, material
from masonry import section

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
        ll = math.hypot(ux, uy) or 1.0
        ux, uy = ux / ll, uy / ll
        nx, ny = -uy, ux          # left normal
        p = line[i]
        outs.append((p[0] - nx * w_out, p[1] - ny * w_out))
        ins.append((p[0] + nx * w_in, p[1] + ny * w_in))
    return outs, ins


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


def tri_prism(m, a, b, c, depth, mat):
    """Triangular prism: a-b-c is the front face (CCW from outside)."""
    d = [(p[0] + depth[0], p[1] + depth[1], p[2] + depth[2]) for p in (a, b, c)]
    faces = [(0, 1, 2), (3, 5, 4)]
    faces += [((i + 1) % 3, i, i + 3, (i + 1) % 3 + 3) for i in range(3)]
    m.add([a, b, c] + d, faces, mat)


def quad(m, a, b, c, d, mat):
    m.add([(a[0], a[1], a[2]), (b[0], b[1], b[2]),
           (c[0], c[1], c[2]), (d[0], d[1], d[2])], [(0, 1, 2, 3)], mat)


def hip(m, cx, cy, z, xext, yext, rise, mat, *, axis="x", over=0.7,
        ridge=0.10):
    """Hipped roof over an axis-aligned plan (axis = ridge direction)."""
    x, y = xext + 2 * over, yext + 2 * over
    lo = [(cx - x / 2, cy - y / 2, z), (cx + x / 2, cy - y / 2, z),
          (cx + x / 2, cy + y / 2, z), (cx - x / 2, cy + y / 2, z)]
    if axis == "x":
        inset = min(x * 0.26, y * 0.55)
        top = [(cx - x / 2 + inset, cy - y * ridge / 2, z + rise),
               (cx + x / 2 - inset, cy - y * ridge / 2, z + rise),
               (cx + x / 2 - inset, cy + y * ridge / 2, z + rise),
               (cx - x / 2 + inset, cy + y * ridge / 2, z + rise)]
    else:
        inset = min(y * 0.26, x * 0.55)
        top = [(cx - x * ridge / 2, cy - y / 2 + inset, z + rise),
               (cx + x * ridge / 2, cy - y / 2 + inset, z + rise),
               (cx + x * ridge / 2, cy + y / 2 - inset, z + rise),
               (cx - x * ridge / 2, cy + y / 2 - inset, z + rise)]
    m.add(lo + top, [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
                     (4, 5, 6, 7)], mat)


def _roof_face(m, a, b, c, d, mat):
    quad(m, a, b, c, d, mat)


def opening(m, f, u, z, w, h, dark, trim, lod, *, arched=False, frame=0.16,
            lights=0):
    """Window or arch: stone surround plate, dark recess, sill and mullion."""
    r = w / 2
    if arched:
        spring = max(0.3, h - r * 1.05)
        n = (5, 3, 2)[lod]

        def outline(rad, dz):
            pts = [(-rad, -dz), (rad, -dz), (rad, spring)]
            pts += [(rad * math.cos(t), spring + rad * 1.05 * math.sin(t))
                    for t in (math.pi * i / n for i in range(1, n))]
            pts += [(-rad, spring)]
            return pts
    else:
        def outline(rad, dz):
            return [(-rad, -dz), (rad, -dz), (rad, h + dz * .0),
                    (-rad, h + dz * .0)]

    outer = outline(r + frame, frame)
    m.add([f(u + a, z + b, .03) for a, b in outer],
          [tuple(range(len(outer)))], trim)
    inner = outline(r, 0.0)
    m.add([f(u + a, z + b, .07) for a, b in inner],
          [tuple(range(len(inner)))], dark)
    if lod == 0:
        m.beam(f(u - r, z - .04, .10), f(u + r, z - .04, .10), .18, trim,
               depth=.34)
        if lights:
            for k in range(1, lights + 1):
                uu = -r + 2 * r * k / (lights + 1)
                m.beam(f(u + uu, z, .09), f(u + uu, z + h, .09), .08, trim)
        if lights == 1 or (lights and w > 1.4):
            m.beam(f(u - r, z + h * .56, .09), f(u + r, z + h * .56, .09),
                   .08, trim)


def pilaster(m, f, u, z, h, w, trim, lod):
    m.beam(f(u, z, .14), f(u, z + h, .14), w, trim, depth=.34)
    if lod == 0:
        m.beam(f(u, z, .22), f(u, z + .35, .22), w * 1.8, trim, depth=.55)
        m.beam(f(u, z + h - .25, .22), f(u, z + h, .22), w * 1.7, trim,
               depth=.50)


def dormers(m, x0, x1, y, s, z, count, wall, trim, roof, lod, axis="x"):
    for i in range(count):
        t = (i + .5) / count
        cx = x0 + (x1 - x0) * t if axis == "x" else y
        cy = y if axis == "x" else x0 + (x1 - x0) * t
        if axis == "x":
            box(m, cx - .75, cy + s * .0 - .4, cx + .75, cy + s * .0 + .4,
                z, z + 1.25, wall)
            quad(m, (cx - .95, cy - s * .55, z + 1.25),
                 (cx + .95, cy - s * .55, z + 1.25),
                 (cx + .95, cy + s * .55, z + 1.25 + .55),
                 (cx - .95, cy + s * .55, z + 1.25 + .55), roof)
            if lod == 0:
                f = face(cx, cy + s * .42, 0, 0, s)
                m.add([f(-.35, z + .25, .05), f(.35, z + .25, .05),
                       f(.35, z + .95, .05), f(-.35, z + .95, .05)],
                      [(0, 1, 2, 3)], roof)
        else:
            box(m, cx - .4, cy - .75, cx + .4, cy + .75, z, z + 1.25, wall)
            quad(m, (cx - s * .55, cy - .95, z + 1.25),
                 (cx + s * .55, cy - .95, z + 1.25),
                 (cx + s * .55, cy + .95, z + 1.25 + .55),
                 (cx - s * .55, cy + .95, z + 1.25 + .55), roof)


def build(mesh, lod):
    wall = material("Nesvizh cream stucco", (.420, .392, .325), .90)
    ochre = material("Nesvizh ochre dressings", (.430, .378, .286), .91)
    trim = material("Nesvizh white pilasters", (.428, .424, .408), .88)
    roof = material("Nesvizh tile roofs", (.175, .062, .044), .80,
                    double_sided=True)
    roof2 = material("Nesvizh weathered tile", (.140, .052, .038), .82,
                     double_sided=True)
    dark = material("Nesvizh helm roofs", (.070, .078, .086), .72)
    void = material("Window void", (.028, .028, .032), .98,
                    double_sided=True)
    glass = material("Gallery glazing", (.055, .062, .060), .55,
                     double_sided=True)
    grass = material("Rampart grass", (.086, .094, .055), .97)
    brick = material("Rampart brick", (.330, .128, .092), .94)
    court = material("Court paving", (.150, .140, .112), .96)
    stone = material("Bastion stone", (.360, .330, .270), .93)
    m = mesh

    line = [(x + CIRCUIT_SHIFT[0], y + CIRCUIT_SHIFT[1]) for x, y in CIRCUIT]

    # ---- island apron: sunk below the sampled grade ----------------------
    hx, hy = SIZE[0] / 2, SIZE[1] / 2
    m.add([(-hx, -hy, -.6), (hx, -hy, -.6), (hx, hy, -.6), (-hx, hy, -.6)],
          [(0, 1, 2, 3)], grass)

    # ---- rampart: brick-scarped earth berm tracing the OSM circuit --------
    out, inn = ribbon(line, 0.0, 8.0)
    _, crest = ribbon(line, 0.0, 1.6)
    for i in range(len(line) - 1):
        a, b = out[i], out[i + 1]
        c, d = crest[i + 1], crest[i]
        e, g = inn[i + 1], inn[i]
        # brick outer revetment from the footings to the berm lip
        m.add([(a[0], a[1], BASE), (b[0], b[1], BASE),
               (b[0], b[1], 1.45), (a[0], a[1], 1.45)],
              [(0, 1, 2, 3)], brick)
        # grass crest walk
        quad(m, (a[0], a[1], 1.45), (b[0], b[1], 1.45),
             (c[0], c[1], 1.45), (d[0], d[1], 1.45), grass)
        # inner grass slope down to the island
        quad(m, (d[0], d[1], 1.45), (c[0], c[1], 1.45),
             (e[0], e[1], .18), (g[0], g[1], .18), grass)
        # outer slope lip so the brick wall is not a bare vertical face
        quad(m, (a[0], a[1], 1.45), (d[0], d[1], 1.45),
             (d[0], d[1], 1.75), (a[0], a[1], 1.75), grass)
    # brick string course and casemate arcades on the outer revetment
    if lod < 2:
        for i in range(len(line) - 1):
            a, b = out[i], out[i + 1]
            dx, dy = b[0] - a[0], b[1] - a[1]
            ln = math.hypot(dx, dy)
            if ln < 6.0:
                continue
            ux, uy = dx / ln, dy / ln
            nx, ny = -uy, ux                      # outward
            quad(m, (a[0], a[1], 1.18), (b[0], b[1], 1.18),
                 (b[0] - nx * 0, b[1] - ny * 0, 1.30),
                 (a[0], a[1], 1.30), stone)
            count = max(1, int(ln // (9.0 if lod == 0 else 14.0)))
            for k in range(count):
                t = (k + .5) / count
                px = a[0] + dx * t
                py = a[1] + dy * t
                f = face(px, py, 0, nx, ny)
                opening(m, f, 0.0, -1.4, 1.35, 2.5, void, stone, lod,
                        arched=True, frame=.12)
            # brick coping blocks
            if lod == 0:
                n = max(1, int(ln // 2.4))
                for k in range(n):
                    t = (k + .5) / n
                    box(m, a[0] + dx * t - .45, a[1] + dy * t - .45,
                        a[0] + dx * t + .45, a[1] + dy * t + .45,
                        1.45, 1.78, brick)

    # ---- bastion salients on the circuit corners -------------------------
    for bi in (0, 12, 24, 31, 33, 38):
        p = line[bi]
        q = line[(bi + 1) % len(line)]
        ux, uy = q[0] - p[0], q[1] - p[1]
        ln = math.hypot(ux, uy) or 1.0
        ux, uy = ux / ln, uy / ln
        nx, ny = -uy, ux
        cx = p[0] + nx * 9.0
        cy = p[1] + ny * 9.0
        r = 11.0
        section(m, cx, cy, [(-0.8, r * 1.02), (0.9, r * 0.98), (2.6, r * 0.86),
                            (3.0, r * 0.86)], grass, (8, 6, 5)[lod],
                math.atan2(ny, nx))
        section(m, cx, cy, [(-0.8, r * 1.06), (1.5, r * 1.00)], brick,
                (8, 6, 5)[lod], math.atan2(ny, nx))
        if lod < 2:
            for k in range(3):
                a = math.atan2(ny, nx) + (k - 1) * .62
                f = face(cx + r * 1.02 * math.cos(a),
                         cy + r * 1.02 * math.sin(a), 0,
                         math.cos(a), math.sin(a))
                opening(m, f, 0.0, -0.6, 1.5, 2.4, void, stone, lod,
                        arched=True, frame=.14)

    # ---- gate range across the west end ----------------------------------
    box(m, GATE_X0, -WING_Y1, GATE_X1, -2.25, BASE, WING_TOP, wall)
    box(m, GATE_X0, 2.25, GATE_X1, WING_Y1, BASE, WING_TOP, wall)
    box(m, GATE_X0, -2.25, GATE_X1, 2.25, 5.9, WING_TOP, wall)
    # rusticated plinth and cornice
    box(m, GATE_X0 - .25, -WING_Y1 - .25, GATE_X1 + .25, WING_Y1 + .25,
        BASE, .9, ochre)
    box(m, GATE_X0 - .35, -WING_Y1 - .35, GATE_X1 + .35, WING_Y1 + .35,
        7.45, 7.95, trim)
    # hipped roof over the gate range
    hip(m, (GATE_X0 + GATE_X1) / 2, 0, WING_TOP, GATE_X1 - GATE_X0,
        2 * WING_Y1, 3.0, roof, axis="y")
    # west (outer) facade: pilasters, windows, portal and oculus
    fw = face(GATE_X0 - .3, 0, 0, -1, 0)
    if lod < 2:
        for u in (-14.0, 14.0):
            opening(m, fw, u, 1.6, 1.5, 2.5, void, trim, lod, lights=1)
            opening(m, fw, u, 5.0, 1.4, 2.1, void, trim, lod, lights=1)
        for u in (-8.0, 8.0, -18.0, 18.0):
            pilaster(m, fw, u, .9, 6.5, .55, trim, lod)
        # Baroque portal with a segmental pediment
        opening(m, fw, 0.0, 0.0, 4.4, 5.6, void, trim, lod, arched=True,
                frame=.30, lights=2)
        # oculus above the portal
        ring = [(1.5 * math.cos(math.tau * i / 12),
                 7.0 + 1.5 * math.sin(math.tau * i / 12)) for i in range(12)]
        m.add([fw(u, z, .04) for u, z in ring], [tuple(range(12))], trim)
        ring2 = [(1.05 * math.cos(math.tau * i / 10),
                  7.0 + 1.05 * math.sin(math.tau * i / 10)) for i in range(10)]
        m.add([fw(u, z, .08) for u, z in ring2], [tuple(range(10))], void)
        # outer-face windows along both wings of the gate range
        for s in (-1, 1):
            fy = face(GATE_X0 - .05, s * (WING_Y1 + .0), 0, 0, s)
            for i in range(2):
                u = -8.0 + i * 7.0
                opening(m, fy, u, 1.6, 1.5, 2.5, void, trim, lod, lights=1)
                opening(m, fy, u, 5.0, 1.4, 2.1, void, trim, lod, lights=1)

    # ---- octagonal gate tower with gallery, helm roof and finial ----------
    tx, ty = GATE_T
    cyl(m, tx, ty, GATE_R + .25, BASE, 1.1, ochre, 8, math.pi / 8)
    cyl(m, tx, ty, GATE_R, 1.1, 14.5, wall, 8, math.pi / 8)
    for zz in (4.9, 9.8):
        cyl(m, tx, ty, GATE_R + .12, zz, zz + .30, trim, 8, math.pi / 8)
    cyl(m, tx, ty, GATE_R + .35, 14.5, 15.1, trim, 8, math.pi / 8)
    # balustraded gallery
    cyl(m, tx, ty, GATE_R + .30, 15.1, 15.6, trim, 16)
    if lod == 0:
        for i in range(16):
            a = math.tau * i / 16
            box(m, tx + (GATE_R + .18) * math.cos(a) - .14,
                ty + (GATE_R + .18) * math.sin(a) - .14,
                tx + (GATE_R + .18) * math.cos(a) + .14,
                ty + (GATE_R + .18) * math.sin(a) + .14,
                15.6, 16.3, trim)
    cyl(m, tx, ty, 4.6, 15.6, 25.5, wall, 8, math.pi / 8)
    cyl(m, tx, ty, 4.55, 20.0, 20.35, trim, 8, math.pi / 8)
    cyl(m, tx, ty, 4.9, 25.5, 26.0, trim, 8, math.pi / 8)
    cone(m, tx, ty, 26.0, 5.2, 6.8, dark, 8, math.pi / 8)
    cyl(m, tx, ty, 1.1, 32.8, 33.4, trim, 6)
    cone(m, tx, ty, 33.4, .8, .8, dark, 6)
    if lod < 2:
        for ang in (0, math.pi / 2, math.pi, 3 * math.pi / 2):
            px = tx + math.cos(ang) * GATE_R
            py = ty + math.sin(ang) * GATE_R
            f = face(px, py, 0, math.cos(ang), math.sin(ang))
            opening(m, f, 0.0, 9.5, 1.3, 2.8, void, trim, lod, arched=True)
            f2 = face(tx + math.cos(ang) * 4.6, ty + math.sin(ang) * 4.6, 0,
                      math.cos(ang), math.sin(ang))
            opening(m, f2, 0.0, 20.4, 1.2, 2.6, void, trim, lod, arched=True,
                    frame=.12)
        # corner turrets on the gate range with dark cones
        for s in (-1, 1):
            cx, cy = GATE_X0 + 1.5, s * (WING_Y1 - 1.5)
            cyl(m, cx, cy, 1.9, BASE, 13.5, wall, 8, math.pi / 8)
            cyl(m, cx, cy, 2.15, 12.9, 13.4, trim, 8, math.pi / 8)
            cone(m, cx, cy, 13.5, 2.4, 3.8, dark, 8, math.pi / 8)
            opening(m, face(cx, cy + s * .2, 0, 0, s), 0.0, 8.6, 1.0, 2.2,
                    void, trim, lod, arched=True)

    # ---- gallery wings north and south -----------------------------------
    for s in (-1, 1):
        y_c, y_o = s * WING_Y0, s * WING_Y1
        y0, y1 = min(y_c, y_o), max(y_c, y_o)
        box(m, WING_X0, y0, WING_X1, y1, BASE, WING_TOP, wall)
        box(m, WING_X0 - .2, y0 - .2, WING_X1 + .2, y1 + .2, BASE, .8, ochre)
        box(m, WING_X0 - .3, y0 - .3, WING_X1 + .3, y1 + .3, 7.45, 7.95, trim)
        hip(m, (WING_X0 + WING_X1) / 2, (y0 + y1) / 2, WING_TOP,
            WING_X1 - WING_X0, y1 - y0, 2.9, roof2)
        if lod < 2:
            fo = face(0, y_o + s * .03, 0, 0, s)          # outer face
            fc = face(0, y_c + s * .03, 0, 0, -s)         # court face
            bays = 13
            for i in range(bays):
                u = WING_X0 + (WING_X1 - WING_X0) * (i + .5) / bays
                opening(m, fo, u, 1.5, 1.3, 2.5, void, trim, lod, lights=1)
                opening(m, fo, u, 4.9, 1.25, 2.1, void, trim, lod, lights=1)
                if lod == 0:
                    opening(m, fc, u, 4.9, 1.15, 1.9, void, trim, lod,
                            lights=1)
            if lod == 0:
                for i in range(bays - 1):
                    u = WING_X0 + (WING_X1 - WING_X0) * (i + 1) / bays
                    pilaster(m, fo, u, .9, 6.4, .40, trim, lod)
            # arcaded court gallery
            arch_bays = 11
            for i in range(arch_bays):
                u = WING_X0 + (WING_X1 - WING_X0) * (i + .5) / arch_bays
                opening(m, fc, u, .15, 2.6, 4.4, void, trim, lod,
                        arched=True, frame=.22)
            # dormers on the street roof slope
            dormers(m, WING_X0 + 3, WING_X1 - 3, y_o - s * 2.2, s,
                    WING_TOP + .62, 7, wall, trim, trim, lod)
        if lod == 0:
            for cxq in (-58, -20, 12):
                box(m, cxq - .55, s * 56 - .55, cxq + .55, s * 56 + .55,
                    WING_TOP + 1.6, WING_TOP + 4.2, trim)
                box(m, cxq - .75, s * 56 - .75, cxq + .75, s * 56 + .75,
                    WING_TOP + 4.2, WING_TOP + 4.45, trim)

    # ---- palace: corps de logis, forecourt wings, turrets and cupola -----
    # The palace is a U around its forecourt at the east end of the ensemble:
    # the three-storey corps de logis (58..96 m) with four corner turrets,
    # flanked by two lower forecourt wings (30..58 m).
    box(m, 58.0, -34.0, 96.0, 34.0, BASE, PAL_TOP, wall)
    box(m, 57.75, -34.25, 96.25, 34.25, BASE, 1.0, ochre)
    box(m, 57.65, -34.35, 96.35, 34.35, 7.5, 8.0, trim)
    box(m, 57.65, -34.35, 96.35, 34.35, 12.1, 12.6, trim)
    hip(m, 77.0, 0.0, PAL_TOP, 38.0, 68.0, 4.2, roof)
    for s in (-1, 1):
        y0, y1 = sorted((s * 20.0, s * 40.0))
        box(m, 30.0, y0, 58.0, y1, BASE, 9.4, wall)
        box(m, 29.8, y0 - .2, 58.2, y1 + .2, BASE, .8, ochre)
        box(m, 29.7, y0 - .3, 58.3, y1 + .3, 8.85, 9.35, trim)
        hip(m, 44.0, (y0 + y1) / 2, 9.4, 28.0, y1 - y0, 2.8, roof2)
    # central avant-corps with a pediment on the forecourt face
    box(m, 53.6, -16.0, 58.2, 16.0, BASE, PAL_TOP + 1.4, wall)
    tri_prism(m, (53.58, -16.0, PAL_TOP + 1.4), (53.58, 0.0, PAL_TOP + 4.6),
              (53.58, 16.0, PAL_TOP + 1.4), (2.2, 0, 0), trim)
    if lod < 2:
        fa = face(53.55, 0, 0, -1, 0)
        for z in (1.6, 5.3, 9.0):
            for u in (-11.6, -7.4, 7.4, 11.6):
                opening(m, fa, u, z, 1.35, 2.5, void, trim, lod, lights=1)
        opening(m, fa, 0.0, 1.1, 2.2, 3.7, void, trim, lod, arched=True,
                frame=.24)
        # corps-de-logis elevations
        for fy, fn in ((-34.0, -1), (34.0, 1)):
            f = face(0, fy, 0, 0, fn)
            for i in range(8):
                u = 58.0 + 38.0 * (i + .5) / 8
                for z in (1.6, 5.3, 9.0):
                    opening(m, f, u, z, 1.35, 2.5, void, trim, lod, lights=1)
                if lod == 0:
                    pilaster(m, f, u + 38.0 / 16, .9, 11.0, .42, trim, lod)
        fe = face(96.0, 0, 0, 1, 0)
        for i in range(3):
            u = -22.0 + i * 22.0
            for z in (1.6, 5.3, 9.0):
                opening(m, fe, u, z, 1.35, 2.5, void, trim, lod, lights=1)
        # forecourt-wing elevations facing the court
        for s in (-1, 1):
            fw = face(0, s * 20.0, 0, 0, -s)
            for i in range(5):
                u = 31.5 + 25.0 * (i + .5) / 5
                opening(m, fw, u, 1.5, 1.3, 2.4, void, trim, lod, lights=1)
                opening(m, fw, u, 5.0, 1.25, 2.0, void, trim, lod, lights=1)
    # dormered roofscape and chimneys
    if lod < 2:
        dormers(m, 62.0, 92.0, -34.0 + 4.0, -1, PAL_TOP + .2, 5, wall, trim,
                trim, lod)
        dormers(m, 62.0, 92.0, 34.0 - 4.0, 1, PAL_TOP + .2, 5, wall, trim,
                trim, lod)
        dormers(m, 34.0, 54.0, -20.0 + 4.0, 1, 9.6, 3, wall, trim, trim, lod)
        dormers(m, 34.0, 54.0, 20.0 - 4.0, -1, 9.6, 3, wall, trim, trim, lod)
    if lod == 0:
        for cxq in (66, 78, 90):
            for s in (-1, 1):
                box(m, cxq - .6, s * 28 - .6, cxq + .6, s * 28 + .6,
                    PAL_TOP + 3.0, PAL_TOP + 5.6, trim)
    # four octagonal corner turrets with Baroque domes
    for tx2 in (59.8, 94.2):
        for s in (-1, 1):
            if tx2 > 90 and s < 0:
                continue                    # the chapel tower stands here
            cy = s * 32.2
            cyl(m, tx2, cy, 2.4, BASE, 15.5, wall, 8, math.pi / 8)
            cyl(m, tx2, cy, 2.65, 15.1, 15.6, trim, 8, math.pi / 8)
            cyl(m, tx2, cy, 2.5, 15.6, 18.6, wall, 8, math.pi / 8)
            cyl(m, tx2, cy, 2.75, 18.6, 19.0, trim, 8, math.pi / 8)
            cyl(m, tx2, cy, 2.35, 19.0, 19.8, roof, 8, math.pi / 8)
            cone(m, tx2, cy, 19.8, 2.6, 3.4, dark, 8, math.pi / 8)
            if lod == 0:
                cyl(m, tx2, cy, .55, 23.2, 23.7, trim, 6)
                cone(m, tx2, cy, 23.7, .5, .7, dark, 6)
                for k in range(4):
                    a = math.tau * k / 4 + math.pi / 8
                    f = face(tx2 + 2.38 * math.cos(a),
                             cy + 2.38 * math.sin(a), 0,
                             math.cos(a), math.sin(a))
                    opening(m, f, 0.0, 16.2, 1.0, 2.2, void, trim, lod,
                            arched=True, frame=.12)
    # chapel tower at the south-east corner with its Baroque cupola
    cx, cy = 94.2, -32.2
    cyl(m, cx, cy, 3.2, BASE, 17.0, wall, 8, math.pi / 8)
    cyl(m, cx, cy, 3.45, 16.6, 17.1, trim, 8, math.pi / 8)
    cyl(m, cx, cy, 3.3, 17.1, 19.4, wall, 8, math.pi / 8)
    cyl(m, cx, cy, 3.55, 19.4, 19.8, trim, 8, math.pi / 8)
    cyl(m, cx, cy, 2.8, 19.8, 22.6, wall, 8, math.pi / 8)
    if lod < 2:
        for k in range(8):
            a = math.tau * (k + .5) / 8
            f = face(cx + 2.8 * math.cos(a), cy + 2.8 * math.sin(a), 0,
                     math.cos(a), math.sin(a))
            opening(m, f, 0.0, 20.3, .85, 1.9, void, trim, lod, arched=True,
                    frame=.10)
    section(m, cx, cy, [(22.6, 3.0), (23.3, 3.15), (24.3, 2.8), (25.4, 1.7),
                        (26.2, .65), (26.6, .18)], dark, 16)
    cyl(m, cx, cy, .45, 26.4, 26.9, trim, 6)
    cone(m, cx, cy, 26.9, .35, .5, dark, 6)

    # ---- courtyard paving, well and a garden parterre --------------------
    m.add([(WING_X0, -WING_Y0, -.15), (58.0, -WING_Y0, -.15),
           (58.0, WING_Y0, -.15), (WING_X0, WING_Y0, -.15)],
          [(0, 1, 2, 3)], court)
    if lod < 2:
        cyl(m, -46.0, 0.0, 2.2, -.15, .55, stone, 8)
        cyl(m, -46.0, 0.0, 1.5, -.15, .75, void, 8)
        for k in range(8):
            a = math.tau * k / 8
            wx = -46.0 + 3.6 * math.cos(a)
            wy = 3.6 * math.sin(a)
            box(m, wx - .3, wy - .3, wx + .3, wy + .3, -.15, .45, stone)
        m.add([(8.0, -16.0, -.12), (46.0, -16.0, -.12), (46.0, 16.0, -.12),
               (8.0, 16.0, -.12)], [(0, 1, 2, 3)], grass)


if __name__ == "__main__":
    export("nesvizh-castle", SIZE, build)
