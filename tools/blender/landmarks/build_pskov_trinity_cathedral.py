"""Pskov Trinity Cathedral — summer 1944 (spec 0010, russia-northwest-1944).

The five-domed cathedral (1699-c.1700) on the Krom: about 72 m to the central
cross, whitewashed walls, a seven-tier iconostasis.  Pskov was occupied from
8-9 July 1941 and liberated on 23 July 1944.  The 1945 damage act records
damage mainly to the windows, roof and cupola coverings; mines damaged the
lower iconostasis and nearby explosions damaged the cupola tops, but the
building stood and was one of the first monuments restored (1944-46) (Pskov
eparchy; Pskov regional library; Big Russian Encyclopaedia).  The model shows
the standing white body with weathered copper domes, one damaged side cupola
and a patched roof, not the post-1987 regilding.

Round 30 (wave 30A): tripartite facade pilasters with zakomary/stepped cornice
tiers; kokoshnik tiers around the drums; real 3D saw-tooth porebrik/begunets
friezes and a pebbled arcade necking; recessed narrow slit windows in every
drum and facade; articulated five bulbous helmet domes with ribs, neck
mouldings and dull-gilt crosses; a covered west ceremonial stair and arched
porch; triple semicircular east apse drums with cornices and slit windows; and
a stepped lower podklet terrace to -9 m.  One side cupola stays damaged.

Anchor: way/39012954 (building=cathedral, Q2256084).  59.727 x 40.355 m
oriented envelope, long edge bearing 53.0520 deg; the ring includes the west
porch and the side galleries, so the body, porch and apses fill it.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (59.727, 40.355)
BASE = -9.0
EAVE = 21.0
RIDGE = 26.5


def box(m, x0, x1, y0, y1, z0, z1, mat):
    m.prism([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)],
            [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], mat)


def gable_roof(m, x0, x1, y0, y1, z_eave, z_ridge, mat):
    """Proper six-vertex gable prism (two end walls, two slopes, closed soffit)."""
    cy = 0.5 * (y0 + y1)
    verts = [(x0, y0, z_eave), (x1, y0, z_eave), (x1, y1, z_eave), (x0, y1, z_eave),
             (x0, cy, z_ridge), (x1, cy, z_ridge)]
    m.add(verts, [(0, 3, 2, 1), (0, 1, 5, 4), (2, 3, 4, 5),
                  (1, 2, 5), (3, 0, 4)], mat)


def arch_profile(w, rise, n=8):
    pts = [(-w / 2.0, 0.0), (w / 2.0, 0.0)]
    for i in range(1, n):
        a = math.pi * i / n
        pts.append((w / 2.0 * math.cos(a), rise * math.sin(a) ** 0.82))
    pts.append((-w / 2.0, 0.0))
    return pts


def arched_plate(m, axis, centre, fixed, z0, w, rise, thickness, mat, *, out=1.0):
    """Thin arched gable/plate on a long (axis='x') or end (axis='y') wall face."""
    prof = arch_profile(w, rise)
    if axis == "x":
        front = [(centre + u, fixed, z0 + z) for u, z in prof]
        back = [(centre + u, fixed + out * thickness, z0 + z) for u, z in prof]
    else:
        front = [(fixed, centre + u, z0 + z) for u, z in prof]
        back = [(fixed + out * thickness, centre + u, z0 + z) for u, z in prof]
    m.prism(front, back, mat)


def arch_ring(m, axis, centre, fixed, zc, radius, thickness, depth, mat, n=10):
    """Semicircular voussoir arch ring in a wall plane."""
    for i in range(n):
        a0 = math.pi * i / n
        a1 = math.pi * (i + 1) / n
        if axis == "x":
            front = [(fixed - depth / 2, centre + radius * math.cos(a0), zc + radius * math.sin(a0)),
                     (fixed - depth / 2, centre + radius * math.cos(a1), zc + radius * math.sin(a1)),
                     (fixed - depth / 2, centre + (radius + thickness) * math.cos(a1),
                      zc + (radius + thickness) * math.sin(a1)),
                     (fixed - depth / 2, centre + (radius + thickness) * math.cos(a0),
                      zc + (radius + thickness) * math.sin(a0))]
            back = [(fixed + depth / 2, y, z) for _, y, z in front]
        else:
            front = [(centre + radius * math.cos(a0), fixed - depth / 2, zc + radius * math.sin(a0)),
                     (centre + radius * math.cos(a1), fixed - depth / 2, zc + radius * math.sin(a1)),
                     (centre + (radius + thickness) * math.cos(a1), fixed - depth / 2,
                      zc + (radius + thickness) * math.sin(a1)),
                     (centre + (radius + thickness) * math.cos(a0), fixed - depth / 2,
                      zc + (radius + thickness) * math.sin(a0))]
            back = [(x, fixed + depth / 2, z) for x, _, z in front]
        m.prism(front, back, mat)


def pilaster(m, axis, centre, fixed, z0, z1, width, depth, mat, trim, lod, *, out=1.0):
    """Shallow two-stage wall pilaster with base and capital."""
    if axis == "x":
        m.block(centre, fixed + out * depth * 0.5, z0, width, depth, z1 - z0, mat)
        m.block(centre, fixed + out * (0.04 - (depth + 0.10) * 0.5), z0, width + 0.22, depth + 0.10, 0.55, trim)
        m.block(centre, fixed + out * (0.04 - (depth + 0.10) * 0.5), z1 - 0.45, width + 0.20, depth + 0.10, 0.45, trim)
    else:
        m.block(fixed + out * depth * 0.5, centre, z0, depth, width, z1 - z0, mat)
        m.block(fixed + out * (0.04 - (depth + 0.10) * 0.5), centre, z0, depth + 0.10, width + 0.22, 0.55, trim)
        m.block(fixed + out * (0.04 - (depth + 0.10) * 0.5), centre, z1 - 0.45, depth + 0.10, width + 0.20, 0.45, trim)


def slit_window(m, axis, centre, fixed, z0, w, h, mat, dark, lod, *, out=1.0):
    """Tall narrow recessed slit with whitewashed surround and stone sill."""
    if axis == "x":
        m.add([(centre - w / 2 - 0.16, fixed + out * 0.02, z0 - 0.10),
               (centre + w / 2 + 0.16, fixed + out * 0.02, z0 - 0.10),
               (centre + w / 2 + 0.16, fixed + out * 0.02, z0 + h + 0.16),
               (centre - w / 2 - 0.16, fixed + out * 0.02, z0 + h + 0.16)],
              [(0, 1, 2, 3)], mat)
        m.add([(centre - w / 2, fixed + out * 0.10, z0),
               (centre + w / 2, fixed + out * 0.10, z0),
               (centre + w / 2, fixed + out * 0.10, z0 + h),
               (centre - w / 2, fixed + out * 0.10, z0 + h)],
              [(0, 1, 2, 3)], dark)
        m.block(centre, fixed + out * 0.05, z0 - 0.16, w + 0.36, 0.12, 0.18, mat)
    else:
        m.add([(fixed + out * 0.02, centre - w / 2 - 0.16, z0 - 0.10),
               (fixed + out * 0.02, centre + w / 2 + 0.16, z0 - 0.10),
               (fixed + out * 0.02, centre + w / 2 + 0.16, z0 + h + 0.16),
               (fixed + out * 0.02, centre - w / 2 - 0.16, z0 + h + 0.16)],
              [(0, 1, 2, 3)], mat)
        m.add([(fixed + out * 0.10, centre - w / 2, z0),
               (fixed + out * 0.10, centre + w / 2, z0),
               (fixed + out * 0.10, centre + w / 2, z0 + h),
               (fixed + out * 0.10, centre - w / 2, z0 + h)],
              [(0, 1, 2, 3)], dark)
        m.block(fixed + out * 0.05, centre, z0 - 0.16, 0.12, w + 0.36, 0.18, mat)


def drum(m, x, y, z, r, h, mat, lod, *, base=None):
    section(m, x, y, [(base if base is not None else z, r * (0.96 if base is not None else 1.0)),
                      (z + h, r)], mat, (20, 14, 8)[lod])


def sawtooth_ring(m, x, y, z, r, mat, n, size, depth, lod):
    """Real 3D porebrik / begunets saw-tooth relief band round a drum."""
    for i in range(n):
        a = math.tau * i / n
        ca, sa = math.cos(a), math.sin(a)
        p0 = (x + (r - 0.02) * ca, y + (r - 0.02) * sa, z)
        p1 = (x + (r + depth) * ca, y + (r + depth) * sa, z)
        m.beam(p0, p1, size, mat, depth=size * 0.85, sides=4)


def arcade_ring(m, x, y, z, r, mat, n, w, h, lod):
    """Blind arcade necking: shallow recessed dark bays framed by stone strips."""
    for i in range(n):
        a = math.tau * i / n
        ca, sa = math.cos(a), math.sin(a)
        p0 = (x + (r - 0.03) * ca, y + (r - 0.03) * sa, z)
        p1 = (x + (r + 0.10) * ca, y + (r + 0.10) * sa, z)
        m.beam(p0, p1, w * 0.55, mat, depth=h, sides=4)
        # Raised jambs either side of each blind bay.
        t = (-sa, ca)
        for s in (-0.5, 0.5):
            q0 = (x + (r + 0.02) * ca + t[0] * w * s, y + (r + 0.02) * sa + t[1] * w * s, z)
            q1 = (x + (r + 0.14) * ca + t[0] * w * s, y + (r + 0.14) * sa + t[1] * w * s, z)
            m.beam(q0, q1, 0.10, mat, depth=h + 0.16, sides=4)


def drum_windows(m, x, y, z, r, mat, dark, lod, count=8, phase=0.0):
    for i in range(count):
        a = math.tau * i / count + phase
        ca, sa = math.cos(a), math.sin(a)
        t = (-sa, ca)
        # Dark slit set into the whitewashed drum.
        m.beam((x + (r - 0.02) * ca, y + (r - 0.02) * sa, z),
               (x + (r + 0.09) * ca, y + (r + 0.09) * sa, z),
               0.30, dark, depth=2.55, sides=4)
        # Stone jambs, sill and lintel.
        for s in (-0.24, 0.24):
            m.beam((x + (r + 0.01) * ca + t[0] * s, y + (r + 0.01) * sa + t[1] * s, z),
                   (x + (r + 0.13) * ca + t[0] * s, y + (r + 0.13) * sa + t[1] * s, z),
                   0.10, mat, depth=2.8, sides=4)
        for dz in (-1.34, 1.34):
            m.beam((x + (r + 0.02) * ca, y + (r + 0.02) * sa, z + dz),
                   (x + (r + 0.15) * ca, y + (r + 0.15) * sa, z + dz),
                   0.55, mat, depth=0.18, sides=4)


def onion(m, x, y, z, r, h, mat, rib, lod):
    profile = [(z, r * 0.90), (z + h * 0.10, r * 1.05), (z + h * 0.30, r * 1.03),
               (z + h * 0.58, r * 0.84), (z + h * 0.82, r * 0.43), (z + h, r * 0.07)]
    section(m, x, y, profile, mat, (20, 14, 8)[lod])
    # Neck moulding at the springing.
    section(m, x, y, [(z - 0.22, r * 0.94), (z - 0.06, r * 1.03), (z + 0.04, r * 1.02)],
            rib, (20, 14, 8)[lod])
    ribs = 10 if lod == 0 else 6 if lod == 1 else 0
    for j in range(ribs):
        a = math.tau * j / ribs
        ca, sa = math.cos(a), math.sin(a)
        path = [(x + rr * ca, y + rr * sa, zz) for zz, rr in profile]
        for p, q in zip(path, path[1:]):
            m.beam(p, q, 0.10 if lod == 0 else 0.14, rib, depth=0.07)


def cross(m, x, y, z, h, mat, lod):
    m.beam((x, y, z), (x, y, z + h), 0.13, mat, depth=0.13, sides=4)
    m.beam((x - h * 0.28, y, z + h * 0.72), (x + h * 0.28, y, z + h * 0.72),
           0.11, mat, depth=0.11, sides=4)
    if lod == 0:
        m.beam((x - h * 0.16, y, z + h * 0.86), (x + h * 0.16, y, z + h * 0.86),
               0.08, mat, depth=0.08, sides=4)


def build(mesh, lod):
    wall = material("Pskov whitewashed walls", (0.505, 0.492, 0.460), 0.92)
    trim = material("Whitewashed pilasters and cornices", (0.585, 0.570, 0.530), 0.90)
    wall_dark = material("Weathered plaster patches", (0.285, 0.250, 0.205), 0.94)
    copper = material("Weathered copper-green domes", (0.115, 0.175, 0.145), 0.78, 0.12)
    copper_dark = material("Oxidised dome ribs", (0.075, 0.125, 0.105), 0.82, 0.08)
    roof = material("Dark patched roof", (0.055, 0.06, 0.055), 0.84)
    roof_patch = material("Patched roof sheets", (0.085, 0.088, 0.080), 0.86)
    gold = material("Dull ochre-toned central cupola", (0.46, 0.32, 0.09), 0.5, 0.4)
    gilt = material("Muted 1944 gilt crosses", (0.54, 0.40, 0.13), 0.52, 0.35)
    dark = material("Dark windows", (0.02, 0.022, 0.024), 0.98, double_sided=True)
    m = mesh

    body_cx = 0.5 * (-12.8 + 29.8)

    # ---- stepped podklet terrace / lower foundation (to -9 m) ------------
    m.block(body_cx, 0.0, BASE, 42.6, 40.2, 3.0, wall_dark, top=(42.45, 40.05))
    m.block(body_cx, 0.0, BASE + 3.0, 42.45, 40.05, 2.6, wall, top=(42.3, 39.9))
    m.block(body_cx, 0.0, BASE + 5.6, 42.3, 39.9, 1.4, trim, top=(42.2, 39.8))

    # ---- main whitewashed body, west porch and three apses ---------------
    box(m, -12.8, 29.8, -20.1, 20.1, BASE + 5.1, EAVE, wall)
    # West porch: two side walls leave a covered central ceremonial passage.
    box(m, -29.8, -12.8, -4.1, -1.55, BASE + 5.1, 15.2, wall)
    box(m, -29.8, -12.8, 1.55, 5.0, BASE + 5.1, 15.2, wall)
    gable_roof(m, -29.8, -12.8, -4.1, 5.0, 15.2, 17.4, roof)
    # Stepped flight inside the passage.
    if lod < 2:
        for i in range(11):
            x = -29.55 + i * 0.48
            m.block(x, 0.0, 0.0, 0.48, 3.05, 0.16 + i * 0.14, trim)
        for sy in (-1.75, 1.75):
            m.block(-27.2, sy, 0.0, 4.9, 0.30, 0.95, wall, top=(4.9, 0.34))
    # Arched ceremonial portal at the porch threshold.
    arch_ring(m, "y", 0.0, -29.80, 7.3, 1.9, 0.55, 0.30, trim, n=12)
    if lod == 0:
        m.add([(-29.86, -1.9, 0.0), (-29.86, 1.9, 0.0), (-29.86, 1.9, 7.3),
               (-29.86, -1.9, 7.3)], [(0, 1, 2, 3)], dark)
    # Recessed west portal on the body behind the passage.
    arch_ring(m, "y", 0.0, -12.78, 6.4, 1.55, 0.48, 0.40, trim, n=10)
    if lod == 0:
        m.add([(-12.74, -1.55, 0.0), (-12.74, 1.55, 0.0), (-12.74, 1.55, 6.4),
               (-12.74, -1.55, 6.4)], [(0, 1, 2, 3)], dark)
    for k in (-1, 0, 1):
        section(m, 29.8, k * 9.0, [(BASE + 5.1, 4.0), (16.0, 3.8)], wall, (16, 10, 6)[lod])
        # Apse cornice and low conch roof.
        section(m, 29.8, k * 9.0, [(15.9, 3.84), (16.35, 3.98), (16.75, 3.80)],
                trim, (16, 10, 6)[lod])
        section(m, 29.8, k * 9.0, [(16.7, 3.78), (17.7, 3.0), (18.2, 0.85)],
                roof, (16, 10, 6)[lod])

    # ---- gabled nave roof with patched sheets -----------------------------
    gable_roof(m, -12.8, 29.8, -20.1, 20.1, EAVE, RIDGE, roof)
    m.block(-7.0, 0.0, RIDGE - 0.05, 37.0, 0.30, 0.20, roof_patch)
    if lod < 2:
        def zroof(y):
            return EAVE + (RIDGE - EAVE) * (1.0 - abs(y) / 20.1)

        def roof_sheet(x0, x1, y0, y1):
            lift = 0.05
            verts = [(x0, y0, zroof(y0) + lift), (x1, y0, zroof(y0) + lift),
                     (x1, y1, zroof(y1) + lift), (x0, y1, zroof(y1) + lift)]
            if 0.5 * (y0 + y1) < 0.0:
                m.add(verts, [(0, 1, 2, 3)], roof_patch)
            else:
                m.add(verts, [(3, 2, 1, 0)], roof_patch)

        for x0, x1, y0, y1 in ((-9.0, 1.0, -17.0, -7.0), (12.0, 24.0, 7.0, 15.0),
                               (2.0, 10.0, 4.0, 11.0)):
            roof_sheet(x0, x1, y0, y1)

    # ---- tripartite facade pilasters --------------------------------------
    if lod < 2:
        for yface, out in ((20.1, 1.0), (-20.1, -1.0)):
            for x in (-12.55, 1.6, 15.7, 29.55):
                pilaster(m, "x", x, yface, 1.6, 20.2, 0.70, 0.18, wall, trim, lod, out=out)
        for y in (-19.75, -12.6, 12.6, 19.75):
            pilaster(m, "y", y, -12.8, 1.6, 20.2, 0.70, 0.18, wall, trim, lod, out=-1.0)

    # ---- zakomary (keeled gables) and stepped cornice tiers ---------------
    if lod < 2:
        for yface, out in ((20.1, 1.0), (-20.1, -1.0)):
            for x in (-5.5, 8.65, 22.65):
                arched_plate(m, "x", x, yface - out * 0.14, EAVE - 0.15,
                             12.6, 1.85, 0.16, wall, out=out)
                arched_plate(m, "x", x, yface - out * 0.14, EAVE - 0.05,
                             12.0, 0.55, 0.22, trim, out=out)
        for y in (-13.4, 0.0, 13.4):
            arched_plate(m, "y", y, -12.8, EAVE - 0.15, 9.4, 1.7, 0.16, wall, out=-1.0)
            arched_plate(m, "y", y, -12.8, EAVE - 0.05, 8.9, 0.50, 0.22, trim, out=-1.0)
        # Stepped cornice tiers over the pilasters.
        for yface, out in ((20.1, 1.0), (-20.1, -1.0)):
            for z, w, d in ((20.25, 42.8, 0.42), (20.65, 42.4, 0.30)):
                m.block(body_cx, yface + out * (0.02 - d * 0.5), z, w, d, 0.34, trim)
        for z, w, d in ((20.25, 40.4, 0.42), (20.65, 40.0, 0.30)):
            m.block(-12.8 - 0.02 + d * 0.5, 0.0, z, d, w, 0.34, trim)

    # ---- tall narrow slit windows in every facade -------------------------
    if lod < 2:
        for yface, out in ((20.1, 1.0), (-20.1, -1.0)):
            for x in (-8.2, -2.2, 3.9, 9.8, 16.0, 21.9, 27.8):
                slit_window(m, "x", x, yface, 6.3, 0.62, 3.3, wall, dark, lod, out=out)
                slit_window(m, "x", x, yface, 12.6, 0.58, 3.0, wall, dark, lod, out=out)
        for y in (-17.4, -9.2, -6.0, 6.0, 9.2, 17.4):
            slit_window(m, "y", y, -12.8, 6.3, 0.60, 3.2, wall, dark, lod, out=-1.0)
            slit_window(m, "y", y, -12.8, 12.5, 0.56, 2.9, wall, dark, lod, out=-1.0)
        # Apse slit windows on the visible eastern arc.
        for k in (-1, 0, 1):
            for a in (-1.05, -0.35, 0.35, 1.05):
                cx = 29.8 + 3.86 * math.cos(a)
                cy = k * 9.0 + 3.86 * math.sin(a)
                m.beam((cx, cy, 6.4), (cx + 0.14 * math.cos(a), cy + 0.14 * math.sin(a), 6.4),
                       0.30, dark, depth=2.9, sides=4)
                m.beam((cx, cy, 4.9), (cx + 0.18 * math.cos(a), cy + 0.18 * math.sin(a), 4.9),
                       0.55, trim, depth=0.18, sides=4)
        # West porch side-wall windows.
        for yface, out in ((-4.1, -1.0), (5.0, 1.0)):
            for x in (-27.0, -22.5, -18.0):
                slit_window(m, "x", x, yface, 5.0, 0.55, 2.9, wall, dark, lod, out=out)

    # ---- drums, saw-tooth friezes, arcade necking and slit windows --------
    drum(m, 2.0, 0.0, 26.4, 4.4, 7.1, wall, lod, base=26.0)
    if lod < 2:
        sawtooth_ring(m, 2.0, 0.0, 26.55, 4.22, trim, 28, 0.34, 0.20, lod)
        sawtooth_ring(m, 2.0, 0.0, 26.95, 4.23, trim, 28, 0.28, 0.16, lod)
        arcade_ring(m, 2.0, 0.0, 31.6, 4.34, trim, 20, 0.52, 1.5, lod)
        drum_windows(m, 2.0, 0.0, 30.6, 4.31, trim, dark, lod, count=8, phase=math.pi / 8)
        # Kokoshnik tier at the drum foot.
        for i in range(8):
            a = math.tau * i / 8 + math.pi / 8
            ca, sa = math.cos(a), math.sin(a)
            prof = [(-1.25, 0.0), (1.25, 0.0)]
            for j in range(1, 6):
                b = math.pi * j / 6
                prof.append((1.25 * math.cos(b), 1.35 * math.sin(b) ** 0.82))
            prof.append((-1.25, 0.0))
            front = [(2.0 + 4.20 * ca - sa * u, 4.20 * sa + ca * u, 26.55 + z)
                     for u, z in prof]
            back = [(2.0 + 4.48 * ca - sa * u, 4.48 * sa + ca * u, 26.55 + z)
                    for u, z in prof]
            m.prism(front, back, wall)
    onion(m, 2.0, 0.0, 33.5, 4.6, 9.4, gold, copper_dark, lod)
    m.beam((2.0, 0.0, 42.85), (2.0, 0.0, 43.35), 0.9, gilt, sides=10)
    cross(m, 2.0, 0.0, 43.3, 2.9, gilt, lod)

    for sx, sy, broken in ((-10.0, 10.0, False), (-10.0, -10.0, True),
                           (14.0, 10.0, False), (14.0, -10.0, False)):
        drum(m, sx, sy, 25.0, 2.8, 4.0, wall, lod, base=23.3)
        if lod < 2:
            sawtooth_ring(m, sx, sy, 25.02, 2.71, trim, 20, 0.28, 0.16, lod)
            drum_windows(m, sx, sy, 27.0, 2.75, trim, dark, lod, count=8, phase=0.2)
            arcade_ring(m, sx, sy, 28.55, 2.78, trim, 14, 0.44, 0.95, lod)
        if broken:
            # Blast-stripped cupola: a dark rim and jagged surviving masonry teeth.
            if lod < 2:
                m.add([(sx - 2.0, sy - 2.0, 29.02), (sx + 2.0, sy - 2.0, 29.02),
                       (sx + 2.0, sy + 2.0, 29.02), (sx - 2.0, sy + 2.0, 29.02)],
                      [(0, 1, 2, 3)], dark)
                for j in range(8):
                    a = math.tau * j / 8
                    m.block(sx + 2.55 * math.cos(a), sy + 2.55 * math.sin(a), 29.02,
                            0.55, 0.55, 0.36 + 0.14 * (j % 3), wall,
                            top=(0.32, 0.32))
        else:
            onion(m, sx, sy, 29.0, 2.9, 6.2, copper, copper_dark, lod)
            m.beam((sx, sy, 35.05), (sx, sy, 35.55), 0.55, gilt, sides=8)
            cross(m, sx, sy, 35.5, 1.9, gilt, lod)


if __name__ == "__main__":
    export("pskov-trinity-cathedral", SIZE, build, grade=(0.0, 0.0))
