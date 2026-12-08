"""St Sophia Cathedral, Novgorod — January 1944, damaged.

The eleventh-century five-domed cathedral (1045-50) in the Detinets.  Occupied
Novgorod was liberated on 20 January 1944: the central cupola was destroyed and
its gilding stripped, another cupola was wrecked, the gilded roof was stolen,
the cross was taken to Spain and the walls were hit (Novgorod museum; the 1944
city commission report; ru.wikipedia).  The model shows the standing white-
plastered body with the central drum open to the sky, one north-west side dome
reduced to a drum stump, the remaining three cupolas in weathered lead, and the
roof broken over the north aisle.  Conservation began in 1944 but the cathedral
was only restored to its pre-war form by 1947.

Anchor: way/27275126 (building=cathedral, Q303756).  The mapped ring is a
simple 42.194 x 35.570 m quadrilateral; the body, narthex and three apses fill
it.  Oriented envelope bearing 6.0060 deg; H0 = 33.4 m MSL.  The gilded central
dome is NOT shown: it is the documented 1944 loss.

Wave 29A (model-only): the Kievan-Rus massing gains the three-bay zakomary
gables with curved cornice hoods, semi-engaged facade pilasters and stepped
blind arcading, the recessed triple east apse drums with their arcades and slit
windows, deep splayed slit windows with stone jambs/imposts, moulded collar
rings under the central drum and the three surviving helmet cupolas (ribs and
crosses), and the west Martirievsky porch with nested portal archivolts plus
the gallery stair projection.  The -8.0 m foundation skirt is unchanged in
kind and depth; plan IoU improves because the apses and corner chapels now stay
inside the pinned ring.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (42.194, 35.570)
BASE = -8.0
# Pinned envelope half-extents (local metres).
HX = SIZE[0] * 0.5
HY = 17.40


def box(m, x0, x1, y0, y1, z0, z1, mat):
    m.prism([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)],
            [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], mat)


def frame_y(y, sign):
    """Facade frame on an east/west wall; u runs along x, d outward in y."""
    f = lambda u, z, d=0.0: (u, y + sign * d, z)
    f.flip = sign > 0
    return f


def frame_x(x, sign):
    """Facade frame on a north/south wall; u runs along y, d outward in x."""
    f = lambda u, z, d=0.0: (x + sign * d, u, z)
    f.flip = sign < 0
    return f


def _ccw(ring):
    area = 0.0
    for (u0, z0), (u1, z1) in zip(ring, ring[1:] + ring[:1]):
        area += u0 * z1 - u1 * z0
    return ring if area > 0.0 else list(reversed(ring))


def extrude(m, frame, ring, d0, d1, mat):
    ring = _ccw(list(ring))
    if getattr(frame, "flip", False):
        ring = list(reversed(ring))
    m.prism([frame(u, z, d0) for u, z in ring],
            [frame(u, z, d1) for u, z in ring], mat)


def add_panel(m, frame, pts, mat, d=0.03):
    m.add([frame(u, z, d) for u, z in pts], [tuple(range(len(pts)))], mat)


def round_arch(u0, z0, w, h, segs):
    half = w * 0.5
    spring = z0 + h - half
    pts = [(u0 - half, z0), (u0 - half, spring)]
    for i in range(1, segs):
        a = math.pi - math.pi * i / segs
        pts.append((u0 + half * math.cos(a), spring + half * math.sin(a)))
    pts += [(u0 + half, spring), (u0 + half, z0)]
    return pts


def pointed_arch(u0, z0, w, h, segs):
    half = w * 0.5
    spring = z0 + h * 0.62
    rise = 1.7320508 * half
    apex = spring + rise
    pts = [(u0 - half, z0), (u0 - half, spring)]
    for i in range(1, segs):
        a = math.pi - (math.pi / 3.0) * i / segs
        pts.append((u0 + 2.0 * half * math.cos(a) + half, spring + 2.0 * half * math.sin(a)))
    pts.append((u0, apex))
    for i in range(1, segs):
        a = (math.pi / 3.0) * (1.0 - i / segs)
        pts.append((u0 + 2.0 * half * math.cos(a) - half, spring + 2.0 * half * math.sin(a)))
    pts += [(u0 + half, spring), (u0 + half, z0)]
    return pts


def arch_band(m, frame, u0, z0, w, h, band, d0, d1, mat, kind="round", segs=6):
    outline = round_arch if kind == "round" else pointed_arch
    outer = outline(u0, z0, w, h, segs)
    inner = outline(u0, z0, w - 2.0 * band, h - band, segs)
    ring = outer + list(reversed(inner))
    extrude(m, frame, ring, d0, d1, mat)


def window(m, frame, u0, z0, w, h, void, stone, *, kind="round", lod=0, sill=True):
    outline = round_arch if kind == "round" else pointed_arch
    add_panel(m, frame, outline(u0, z0, w, h, 6 if lod == 0 else 4), void, 0.035)
    if lod > 1:
        return
    band = 0.20 if lod == 0 else 0.26
    arch_band(m, frame, u0, z0, w, h, band, 0.0, 0.15 if lod == 0 else 0.11,
              stone, kind, 6 if lod == 0 else 4)
    # projecting jambs and impost blocks turn the flat dark field into a reveal
    half = w * 0.5
    spring = z0 + (h - half if kind == "round" else h * 0.62)
    for s in (-1, 1):
        uu = u0 + s * (half + 0.10)
        jamb = [(uu - 0.12, z0), (uu + 0.12, z0),
                (uu + 0.12, spring), (uu - 0.12, spring)]
        extrude(m, frame, jamb, 0.0, 0.20, stone)
        impost = [(uu - 0.20, spring - 0.18), (uu + 0.20, spring - 0.18),
                  (uu + 0.20, spring + 0.12), (uu - 0.20, spring + 0.12)]
        extrude(m, frame, impost, 0.0, 0.26, stone)
    if sill:
        sill_ring = [(u0 - half - 0.16, z0 - 0.22), (u0 + half + 0.16, z0 - 0.22),
                     (u0 + half + 0.16, z0), (u0 - half - 0.16, z0)]
        extrude(m, frame, sill_ring, 0.0, 0.30, stone)


def blind_arcade(m, frame, u0, u1, z0, h, n, void, stone, lod=0):
    if lod > 0:
        return
    span = (u1 - u0) / n
    for i in range(n):
        uu = u0 + span * (i + 0.5)
        window(m, frame, uu, z0, span * 0.62, h, void, stone, lod=0, sill=False)


def curved_gable(m, frame, u0, u1, z0, rise, d0, d1, mat, segs=10):
    outer = [(u0 + (u1 - u0) * i / segs,
              z0 + rise * math.sin(math.pi * i / segs)) for i in range(segs + 1)]
    ring = [(u0, z0)] + outer + [(u1, z0)]
    extrude(m, frame, ring, d0, d1, mat)


def curved_hood(m, frame, u0, u1, z0, rise, thick, d0, d1, mat, segs=10):
    outer = [(u0 + (u1 - u0) * i / segs,
              z0 + rise * math.sin(math.pi * i / segs) + thick) for i in range(segs + 1)]
    inner = [(u0 + (u1 - u0) * i / segs,
              z0 + rise * math.sin(math.pi * i / segs)) for i in range(segs + 1)]
    extrude(m, frame, inner + list(reversed(outer)), d0, d1, mat)


def cyl(m, x, y, levels, mat, sides, phase=0.0):
    section(m, x, y, levels, mat, sides, phase)


def radial_frame(cx, cy, angle, radius):
    ca, sa = math.cos(angle), math.sin(angle)
    return lambda u, z, d=0.0: (cx + (radius + d) * ca - u * sa,
                                cy + (radius + d) * sa + u * ca, z)


def add_cross(m, x, y, z, h, r, mat):
    m.beam((x, y, z), (x, y, z + h), r, mat, sides=4)
    m.beam((x - h * 0.38, y, z + h * 0.72), (x + h * 0.38, y, z + h * 0.72),
           r * 0.9, mat, sides=4)


def ribbed_cupola(m, x, y, z, r, h, mat, rib_mat, lod, *, cross_h=1.1):
    sides = (16, 12, 8)[lod]
    levels = [(z, r), (z + h * 0.18, r * 0.99), (z + h * 0.42, r * 0.80),
              (z + h * 0.66, r * 0.52), (z + h * 0.86, r * 0.26),
              (z + h, r * 0.05)]
    cyl(m, x, y, levels, mat, sides)
    if lod == 0:
        ribs = 8
        for i in range(ribs):
            a = math.tau * i / ribs
            path = [(x + rr * math.cos(a), y + rr * math.sin(a), zz)
                    for zz, rr in levels[:-1]]
            for p, q in zip(path, path[1:]):
                m.beam(p, q, 0.11, rib_mat, sides=4)
        # collar ring under the cupola
        cyl(m, x, y, [(z - 0.30, r * 1.06), (z, r * 1.02)], rib_mat, sides)
    add_cross(m, x, y, z + h - 0.05, cross_h, 0.10, rib_mat)


def build(mesh, lod):
    plaster = material("Weathered white plaster", (0.60, 0.580, 0.525), 0.92)
    plaster_dark = material("Exposed brick and damp patches", (0.24, 0.145, 0.10), 0.94)
    stone = material("Novgorod limestone dressings", (0.50, 0.470, 0.405), 0.90)
    stone_dark = material("Shadowed limestone", (0.34, 0.315, 0.270), 0.92)
    lead = material("Weathered lead cupolas", (0.20, 0.21, 0.215), 0.80, 0.08)
    seam = material("Lead sheet standing seams", (0.315, 0.325, 0.330), 0.68, 0.22)
    rib = material("Lead cupola ribs", (0.115, 0.120, 0.125), 0.72, 0.20)
    roof = material("Dark weathered roof", (0.055, 0.060, 0.055), 0.84)
    dark = material("Dark windows and open drum", (0.02, 0.022, 0.024), 0.98,
                    double_sided=True)
    gold = material("Tarnished gold crosses", (0.52, 0.39, 0.16), 0.42, 0.55)
    m = mesh
    detail = lod == 0
    mid = lod <= 1

    # ---- 1. Foundation plinth and massing (inside the pinned rectangle) ----
    box(m, -HX, 21.0, -HY - 0.18, HY + 0.18, BASE, 0.55, stone_dark)
    box(m, -19.0, 16.8, -HY, HY, BASE, 0.9, stone_dark)
    box(m, -20.4, -19.0, -HY, HY, BASE, 0.9, stone_dark)
    box(m, -21.0, -18.6, -13.6, -2.4, BASE, 0.9, stone_dark)
    box(m, -21.0, -19.0, 4.0, 10.6, BASE, 0.9, stone_dark)
    for y0, y1 in ((-HY, -13.2), (13.2, HY)):
        box(m, 16.8, 20.3, y0, y1, BASE, 0.9, stone_dark)

    # Nave body, west gallery, projecting porch and stair turret.
    box(m, -19.0, 16.8, -HY, HY, 0.9, 15.0, plaster)
    box(m, -20.4, -19.0, -HY, HY, 0.9, 12.6, plaster)
    box(m, -21.0, -18.6, -13.6, -11.4, 0.9, 14.6, plaster)   # porch south cheek
    box(m, -21.0, -18.6, -4.6, -2.4, 0.9, 14.6, plaster)     # porch north cheek
    box(m, -19.0, -18.6, -11.4, -4.6, 0.9, 14.6, plaster)    # porch back wall
    box(m, -21.0, -18.6, -11.4, -4.6, 8.9, 14.6, plaster)    # porch lintel wall
    box(m, -21.0, -19.0, 4.0, 10.6, 0.9, 15.8, plaster)      # gallery stair tower
    for y0, y1 in ((-HY, -13.2), (13.2, HY)):
        box(m, 16.8, 20.3, y0, y1, 0.9, 9.4, plaster)        # east corner chapels

    # ---- 2. Semi-engaged facade pilasters, string courses and plinth ----
    bays = (-19.0, -7.0, 5.2, 16.8)
    for yface, sign in ((-HY, -1), (HY, 1)):
        fr = frame_y(yface, sign)
        for x in bays:
            for u0, u1 in ((x - 0.36, x + 0.36),):
                box(m, u0, u1, yface - 0.02, yface + sign * 0.30, 1.0, 15.45, stone)
                box(m, x - 0.50, x + 0.50, yface - 0.02, yface + sign * 0.36, 1.0, 1.85, stone_dark)
                box(m, x - 0.48, x + 0.48, yface - 0.02, yface + sign * 0.34, 14.55, 15.45, stone)
        if mid:
            box(m, -19.0, 16.8, yface - 0.02, yface + sign * 0.20, 9.7, 10.05, stone)
            box(m, -19.0, 16.8, yface - 0.02, yface + sign * 0.20, 13.9, 14.25, stone)
        if detail:
            for a, b in zip(bays, bays[1:]):
                blind_arcade(m, fr, a + 0.55, b - 0.55, 10.15, 1.55, 5,
                             dark, stone, lod)
                blind_arcade(m, fr, a + 1.10, b - 1.10, 12.10, 1.55, 4,
                             dark, stone, lod)
        # deep splayed slit windows, two per bay
        for a, b in zip(bays, bays[1:]):
            for t in (0.32, 0.68):
                uu = a + (b - a) * t
                window(m, fr, uu, 3.4, 0.86, 3.6, dark, stone,
                       kind="round", lod=lod)
                if detail:
                    window(m, fr, uu, 7.6, 0.80, 2.2, dark, stone,
                           kind="round", lod=lod)
        # upper-nave slit window in each zakomary bay
        for a, b in zip(bays, bays[1:]):
            window(m, fr, (a + b) * 0.5, 15.3, 0.82, 2.5, dark, stone,
                   kind="round", lod=lod if detail else 2)

    # West facade: blind arcading over the porch/stair and two slit windows.
    frw = frame_x(-21.0, -1)
    if detail:
        blind_arcade(m, frw, -11.5, -4.5, 11.3, 2.0, 4, dark, stone, lod)
        blind_arcade(m, frw, 4.4, 10.2, 12.3, 2.0, 4, dark, stone, lod)
    window(m, frw, 0.0, 5.2, 0.9, 3.6, dark, stone, lod=lod)
    window(m, frw, 13.0, 5.2, 0.9, 3.6, dark, stone, lod=lod)
    window(m, frw, -1.2, 15.25, 0.85, 2.4, dark, stone, lod=lod if detail else 2)

    # ---- 3. Zakomary gables with curved cornice hoods ----
    for yface, sign in ((-HY, -1), (HY, 1)):
        fr = frame_y(yface, sign)
        for a, b in zip(bays, bays[1:]):
            curved_gable(m, fr, a, b, 15.0, 3.3, 0.0, 0.31, plaster)
            if mid:
                curved_hood(m, fr, a, b, 15.05, 3.3, 0.24, 0.10, 0.46, stone)
        # gallery gable over the west range
        curved_gable(m, fr, -20.4, -19.0, 12.6, 1.8, 0.0, 0.31, plaster)
    # East gables above the three apse drums.
    fre = frame_x(16.8, 1)
    for a, b, rise in ((-4.9, 4.9, 3.5), (-13.2, -6.2, 2.5), (6.2, 13.2, 2.5)):
        curved_gable(m, fre, a, b, 15.0, rise, 0.0, 0.31, plaster)
        if mid:
            curved_hood(m, fre, a, b, 15.05, rise, 0.22, 0.10, 0.44, stone)

    # ---- 4. Roofs: lead slopes, north-aisle bay broken open ----
    def slab(m, a, b, c, d, z_a, z_b, z_c, z_d, mat, dz=-0.28):
        ring = [(a[0], a[1], z_a), (b[0], b[1], z_b), (c[0], c[1], z_c), (d[0], d[1], z_d)]
        area = sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(ring, ring[1:] + ring[:1]))
        if area < 0:
            ring = list(reversed(ring))
        hi = [(x, y, z + dz) for x, y, z in ring]
        m.prism(hi, ring, mat)

    # south slope (full)
    slab(m, (-19.0, -HY), (16.8, -HY), (16.8, 0.0), (-19.0, 0.0),
         15.0, 15.0, 18.55, 18.55, roof)
    # north slope in two segments, gap x = -8..4
    slab(m, (-19.0, 0.0), (-8.0, 0.0), (-8.0, HY), (-19.0, HY),
         18.55, 18.55, 15.0, 15.0, roof)
    slab(m, (4.0, 0.0), (16.8, 0.0), (16.8, HY), (4.0, HY),
         18.55, 18.55, 15.0, 15.0, roof)
    box(m, -19.0, 16.8, -0.34, 0.34, 18.45, 19.05, roof)
    if mid:
        # west gallery lean-to roof
        slab(m, (-20.4, -HY), (-19.0, -HY), (-19.0, HY), (-20.4, HY),
             12.6, 14.35, 14.35, 12.6, roof)
        # porch lean-to and stair pyramid
        slab(m, (-21.0, -13.6), (-18.6, -13.6), (-18.6, -2.4), (-21.0, -2.4),
             14.6, 15.1, 15.1, 14.6, roof)
        curved_gable(m, frame_x(-21.0, -1), -13.6, -2.4, 14.6, 2.6, 0.0, 0.33, plaster)
        curved_hood(m, frame_x(-21.0, -1), -13.6, -2.4, 14.65, 2.6, 0.22, 0.12, 0.45, stone)
        cyl(m, -20.0, 7.3, [(15.8, 2.35), (18.1, 0.10)], roof, (4, 4, 4)[lod], math.pi / 4)
        for y0, y1 in ((-HY, -13.2), (13.2, HY)):
            slab(m, (16.8, y0), (20.3, y0), (20.3, y1), (16.8, y1),
                 9.4, 9.4, 10.7, 10.7, roof)
    if detail:
        # exposed roof void, charred rafters and a broken rafter stump
        box(m, -8.0, 4.0, 0.1, HY - 0.4, 15.0, 15.12, dark)
        for x in (-6.6, -3.2, 0.2, 3.4):
            m.beam((x, 0.4, 15.6), (x, HY - 0.4, 15.0), 0.22, plaster_dark, sides=4)
        box(m, -8.0, -7.6, 0.0, HY, 15.0, 17.0, plaster_dark)
        box(m, 3.6, 4.0, 0.0, HY, 15.0, 16.4, plaster_dark)
        # broken, jagged roof edge around the lost bay
        for x in (-7.4, -4.9, -2.4, 0.1, 2.6, 3.3):
            m.beam((x, HY - 0.15, 14.9), (x, HY - 0.15, 15.75), 0.16,
                   plaster_dark, sides=4)
        # lead standing seams across both intact slopes
        for x in range(-18, 17, 3):
            m.beam((x, -HY + 0.1, 15.10), (x, 0.1, 18.62), 0.075, seam, sides=4)
            if x < -8 or x >= 4:
                m.beam((x, HY - 0.1, 15.10), (x, 0.1, 18.62), 0.075, seam, sides=4)

    # ---- 5. Recessed triple east apse drums ----
    apse_sides = (20, 14, 8)[lod]
    apses = ((0.0, 4.20, 13.0, 15.1), (-10.1, 3.30, 11.4, 13.4), (10.1, 3.30, 11.4, 13.4))
    for idx, (ay, ar, top, cone) in enumerate(apses):
        cyl(m, 16.8, ay, [(BASE, ar + 0.18), (0.75, ar + 0.18)], stone_dark, apse_sides,
            math.pi / apse_sides)
        cyl(m, 16.8, ay, [(0.75, ar), (top - 0.55, ar)], plaster, apse_sides,
            math.pi / apse_sides)
        cyl(m, 16.8, ay, [(top - 0.55, ar + 0.22), (top, ar + 0.22)], stone, apse_sides,
            math.pi / apse_sides)
        cyl(m, 16.8, ay, [(top, ar + 0.10), (cone, 0.42)], lead, apse_sides,
            math.pi / apse_sides)
        # engaged shafts around the outer half of each apse
        if mid:
            n = 7 if detail else 5
            for i in range(n):
                a = -math.pi * 0.5 + math.pi * (i + 0.5) / n
                px, py = 16.8 + (ar + 0.06) * math.cos(a), ay + (ar + 0.06) * math.sin(a)
                m.block(px, py, 1.0, 0.34, 0.34, top - 1.7, stone,
                        top=(0.30, 0.30))
        if detail:
            for k in (-1, 0, 1):
                ang = k * 0.42
                window(m, radial_frame(16.8, ay, ang, ar), 0.0, 3.2, 0.80, 3.4,
                       dark, stone, kind="round", lod=lod)
            for k in range(4):
                a = -0.9 + 0.6 * k
                fr = radial_frame(16.8, ay, a, ar)
                blind_arcade(m, fr, -0.55, 0.55, 6.9, 2.0, 1, dark, stone, 0)

    # ---- 6. Central drum, open to the sky, with moulded collars ----
    cx, cy, cr = 2.0, 0.0, 4.45
    cyl(m, cx, cy, [(17.9, cr + 0.30), (18.55, cr + 0.30)], stone, (24, 16, 8)[lod])
    cyl(m, cx, cy, [(18.55, cr), (18.95, cr * 0.99)], stone, (24, 16, 8)[lod])
    cyl(m, cx, cy, [(18.95, cr - 0.05), (25.2, cr - 0.18)], plaster, (24, 16, 8)[lod])
    cyl(m, cx, cy, [(25.2, cr - 0.02), (25.65, cr - 0.02)], stone, (24, 16, 8)[lod])
    # inner dark void disc just below the broken rim
    cyl(m, cx, cy, [(24.75, cr - 0.35), (24.90, cr - 0.35)], dark, (24, 16, 8)[lod])
    if mid:
        n = 8
        for i in range(n):
            a = math.tau * i / n
            px, py = cx + (cr - 0.02) * math.cos(a), cy + (cr - 0.02) * math.sin(a)
            m.block(px, py, 19.2, 0.42, 0.34, 5.7, stone, top=(0.34, 0.28))
    if detail:
        for i in range(8):
            a = math.tau * i / 8
            window(m, radial_frame(cx, cy, a, cr - 0.02), 0.0, 20.2, 0.76, 3.4,
                   dark, stone, kind="round", lod=lod)
    # broken rim
    for i in range(10):
        a = math.tau * i / 10
        h = 0.55 + (0.7 if i % 3 == 0 else 0.0)
        m.block(cx + (cr - 0.1) * math.cos(a), cy + (cr - 0.1) * math.sin(a), 25.55,
                1.05, 0.55, h, plaster_dark)

    # ---- 7. Four satellite drums: three helmet cupolas, the NW one a stump ----
    side = ((-7.0, 7.5, True), (-7.0, -7.5, False), (9.0, 7.5, False), (9.0, -7.5, False))
    for sx, sy, broken in side:
        base = 16.8 if not broken else 15.0
        cyl(m, sx, sy, [(base, 3.05), (base + 0.25, 3.05)], stone_dark, (18, 12, 8)[lod])
        cyl(m, sx, sy, [(base + 0.25, 2.90), (base + 4.5, 2.78)], plaster, (18, 12, 8)[lod])
        cyl(m, sx, sy, [(base + 4.5, 2.96), (base + 4.85, 2.96)], stone, (18, 12, 8)[lod])
        if mid:
            for i in range(4):
                a = math.tau * i / 4 + 0.3
                px, py = sx + 2.86 * math.cos(a), sy + 2.86 * math.sin(a)
                m.block(px, py, base + 0.6, 0.33, 0.30, 3.5, stone, top=(0.27, 0.25))
        if detail and not broken:
            for i in range(4):
                a = math.tau * i / 4 + 0.3
                window(m, radial_frame(sx, sy, a, 2.88), 0.0, base + 1.0, 0.68, 2.4,
                       dark, stone, kind="round", lod=lod)
        if broken:
            # open stump with a broken, jagged rim and a dark void
            cyl(m, sx, sy, [(base + 4.45, 2.30), (base + 4.62, 2.30)], dark, (18, 12, 8)[lod])
            for i in range(6):
                a = math.tau * i / 6
                m.block(sx + 2.72 * math.cos(a), sy + 2.72 * math.sin(a), base + 4.55,
                        0.75, 0.45, 0.35 + (0.5 if i % 2 else 0.0), plaster_dark)
        else:
            ribbed_cupola(m, sx, sy, base + 4.85, 2.92, 5.9, lead, rib, lod)

    # ---- 8. West Martirievsky porch portal and gallery stair ----
    frp = frame_x(-21.0, -1)
    if mid:
        # nested archivolt orders stepping in behind the porch face
        for k, (w, h, band) in enumerate(((4.4, 6.2, 0.34), (3.7, 5.5, 0.30),
                                          (3.0, 4.8, 0.26))):
            arch_band(m, frp, -8.0, 0.9, w, h, band, 0.0, 0.16 + 0.12 * k,
                      stone, "round", 7 if detail else 5)
        add_panel(m, frp, round_arch(-8.0, 0.9, 1.9, 4.4, 6), dark, 0.05)
        if detail:
            # colonnettes between the orders
            for s in (-1, 1):
                for k in range(3):
                    uu = -8.0 + s * (1.05 + 0.52 * k)
                    m.block(uu, -21.02, 0.9, 0.22, 0.24, 5.0, stone)
                    m.block(uu, -21.05, 0.9, 0.34, 0.30, 0.55, stone_dark)
                    m.block(uu, -21.05, 5.25, 0.34, 0.30, 0.30, stone)
            # empty carved niche canopies flanking the portal
            for uu in (-11.7, -4.3):
                add_panel(m, frp, round_arch(uu, 2.4, 1.05, 2.6, 5), dark, 0.05)
                arch_band(m, frp, uu, 2.4, 1.05, 2.6, 0.18, 0.0, 0.20, stone, "round", 5)
                gable_pts = [(uu - 0.75, 5.0), (uu + 0.75, 5.0), (uu, 6.2)]
                m.prism([frp(u, z, 0.0) for u, z in gable_pts],
                        [frp(u, z, 0.25) for u, z in gable_pts], stone)
    # gallery stair blind niches on its west face
    if detail:
        for z0 in (2.0, 6.2, 10.4):
            window(m, frp, 7.3, z0, 0.85, 2.4, dark, stone, kind="round", lod=lod)
    # a small outside stair climbing the south face of the gallery turret
    if mid:
        for i in range(6):
            box(m, -20.6, -19.3, 4.0 - 0.30 * (i + 1), 4.0 - 0.30 * i,
                0.9, 1.25 + i * 0.38, stone_dark)

    # ---- 9. East corner chapels: blind arcading and a lean-to ----
    for y0, y1 in ((-HY, -13.2), (13.2, HY)):
        frs = frame_y(y0 if y0 < 0 else y1, -1 if y0 < 0 else 1)
        if detail:
            blind_arcade(m, frs, 17.2, 19.9, 3.3, 2.5, 3, dark, stone, lod)
            window(m, frs, 18.5, 6.5, 0.9, 2.2, dark, stone, lod=lod)


if __name__ == "__main__":
    export("novgorod-st-sophia", SIZE, build, grade=(0.0, 0.0))
