"""Oreshek (Shlisselburg) fortress, Lake Ladoga — 1944 ruin.

The island fortress at the Neva's outflow from Lake Ladoga.  A 340-man garrison
held it for almost 500 days (September 1941 - January 1943) against air and
artillery bombardment (50,000 shells and mines), preventing the Germans from
closing the blockade ring; the fortress was left "wounded and half-ruined" -
the main wall mass and towers stood, roofs and upper stages were lost, and the
1831 John the Baptist cathedral was wrecked and left as a roofless shell
(ru.wikipedia; spbvedomosti; Kirpichnikov & Savkov, Krepost Oreshek).

Anchor: relation/1732012 (historic=castle, Q...), the island ring.  Oriented
envelope 342.049 x 163.916 m, long edge bearing 25.4779 deg.  The four mapped
towers (Gosudareva, Korolevskaya, Flazhnaya, Golovina) stand roofless; a breach
opens the south curtain; the cathedral is a roofless shell in the centre.
Wall-walk heights baked from the game's 30 m tile set (H0 = 9.482 m MSL;
GLO-90 gives 9.647).  The island itself
samples 4.0-8.5 m above the lake, so the fortress stands on land inside the
water pack, not in the water; the wall footings reach below lake level.

Round 43C (wave 43C, model-only): the mid-1944 half-ruin is articulated without
adding any intact conical tower roof or restored cathedral roof.  The curtain
gains a battered pebble-and-limestone lower course under scorched brick, an
inner wall-walk with a broken coping, putlog holes, splayed embrasures and
irregular shell-torn merlons; the three round towers and the rectangular
Gosudareva gate tower are hollow, battered shafts with ragged crests, exposed
inner brickwork and a ruined gate passage; and the 1831 John the Baptist
Cathedral and the Secret House barracks are rebuilt as roofless hollow shells
with ragged cratered crests, arched window reveals, a shattered dome drum stub,
rubble mounds and fallen beams.  The -25 m island slab and the 12 m curtains are
unchanged.  Colour-only PBR, zero textures.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from nw_walls import offset_equal, orient_cw

SIZE = (342.049, 163.916)
# Fit-check slab / wall footings.  Round 2 sank it from -9.5 m (which put the
# slab top at +0.15 m MSL, i.e. lake level, and its edge read as a dark rim at
# the shore) to -25 m, far below the lake and the 4.0-8.5 m island.
BASE = -25.0
WALL_W = 5.0           # 4.5 m at the base plus the coping
WALL_H = 12.0          # cited mean wall height from the foot (Kirpichnikov & Savkov)
RING = [
    (-86.85, 63.5, -1.09), (-88.34, 66.56, -1.55), (-91.84, 73.58, -2.59), (-79.28, 79.77, -2.64),
    (-73.73, 68.57, -1.03), (47.12, 81.96, -1.51), (74.29, 79.88, -1.5), (150.5, 74.63, -1.73),
    (152.8, 78.56, -2.07), (155.74, 80.78, -2.34), (159.9, 81.9, -2.59), (163.91, 81.36, -2.74),
    (167.01, 79.68, -2.79), (169.48, 76.93, -2.74), (170.79, 73.77, -2.61), (171.02, 70.48, -2.69),
    (170.27, 67.36, -2.72), (168.33, 64.3, -2.64), (166.13, 62.47, -2.5), (162.71, 61.09, -2.24),
    (159.53, 60.91, -1.96), (149.26, 27.07, -1.42), (118.5, -67.4, -1.88), (120.51, -69.82, -2.21),
    (121.51, -73.63, -2.58), (121.0, -76.61, -2.77), (119.09, -79.59, -2.85), (116.49, -81.33, -2.79),
    (113.64, -81.96, -2.63), (109.79, -81.18, -2.29), (107.07, -79.11, -1.94), (105.14, -74.82, -1.47),
    (56.32, -74.07, -0.28), (54.82, -74.05, -0.29), (50.17, -73.98, -0.31), (15.5, -73.45, -0.08),
    (15.45, -77.15, -0.36), (14.14, -79.75, -0.55), (11.04, -81.96, -0.72), (7.22, -81.61, -0.7),
    (4.6, -79.7, -0.56), (2.73, -77.17, -0.37), (2.78, -73.26, -0.09), (-151.18, 4.74, -1.66),
    (-154.07, 2.0, -1.85), (-157.04, 0.65, -2.01), (-160.95, 0.28, -2.17), (-164.59, 1.22, -2.26),
    (-167.78, 3.42, -2.28), (-168.74, 4.86, -2.25), (-170.22, 7.08, -2.21), (-171.02, 10.91, -2.17),
    (-170.41, 14.85, -2.31), (-168.49, 18.25, -2.35), (-164.97, 21.02, -2.27), (-161.17, 22.13, -2.1),
    (-157.25, 21.8, -1.86), (-153.5, 20.0, -1.53), (-124.97, 38.63, -0.29), (-89.37, 61.86, -1.04),
    (-86.85, 63.5, -1.09),
]

TOWERS = [
    # (name, x, y, apex above the ring ground, radius / half-size, kind).
    # Three of the four surviving towers are round, 16 m in diameter at the
    # base, with walls up to 6 m thick (Golovina); only the gate tower
    # Gosudareva is rectangular (Kirpichnikov & Savkov; ru.wikipedia).  The
    # 14-16 m tower height is the cited mean; their tent roofs and upper
    # stages are gone in the 1944 ruin.
    ("Gosudareva", -81.58, 68.65, 16.0, (8.9, 7.0), "rect"),
    ("Korolevskaya", 160.56, 71.38, 16.0, 8.0, "round"),
    ("Flazhnaya", 113.32, -73.74, 14.0, 8.0, "round"),
    ("Golovina", -160.03, 11.20, 16.0, 8.0, "round"),
]


def signed_area(ring):
    return 0.5 * sum(a[0]*b[1] - b[0]*a[1] for a, b in zip(ring, ring[1:] + ring[:1]))


def _quad(m, p0, p1, p2, p3, mat, *, smooth=False):
    s = len(m.verts)
    m.verts.extend([p0, p1, p2, p3])
    m.add_faces(0, [(s, s+1, s+2, s+3)], mat, smooth=smooth)


def _strip(m, ring0, ring1, mat, *, smooth=False):
    n = len(ring0)
    s = len(m.verts)
    m.verts.extend(ring0)
    m.verts.extend(ring1)
    m.add_faces(0, [(s+i, s+(i+1) % n, s+n+(i+1) % n, s+n+i) for i in range(n)],
                mat, smooth=smooth)


def _cap(m, ring, mat, *, up=True):
    n = len(ring)
    cx = sum(p[0] for p in ring) / n
    cy = sum(p[1] for p in ring) / n
    cz = sum(p[2] for p in ring) / n
    ci = len(m.verts)
    m.verts.append((cx, cy, cz))
    s = len(m.verts)
    m.verts.extend(ring)
    m.add_faces(0, [(ci, s+i, s+(i+1) % n) if up else (ci, s+(i+1) % n, s+i)
                    for i in range(n)], mat)


def _oblock(m, cx, cy, z, along, depth, h, t, n, mat):
    """Oriented block: tangent t and outward normal n (unit vectors)."""
    dx, dy = t[0]*along*0.5, t[1]*along*0.5
    ex, ey = n[0]*depth*0.5, n[1]*depth*0.5
    lo = [(cx-dx-ex, cy-dy-ey, z), (cx+dx-ex, cy+dy-ey, z),
          (cx+dx+ex, cy+dy+ey, z), (cx-dx+ex, cy-dy+ey, z)]
    hi = [(x, y, z+h) for x, y, _ in lo]
    m.prism(lo, hi, mat)


def _cylinder(m, cx, cy, z0, r0, z1, r1, sides, mat, *, smooth=True, top=None):
    """Open battered cylinder between two rings; top may be a per-vertex z list."""
    lo = [(cx+r0*math.cos(math.tau*i/sides), cy+r0*math.sin(math.tau*i/sides), z0)
          for i in range(sides)]
    tz = [z1]*sides if top is None else top
    hi = [(cx+r1*math.cos(math.tau*i/sides), cy+r1*math.sin(math.tau*i/sides), tz[i])
          for i in range(sides)]
    _strip(m, lo, hi, mat, smooth=smooth)
    return lo, hi


# Deterministic ragged-crest patterns (no randomness, build is reproducible).
JAG = (0.0, 0.55, -0.25, 0.95, 0.15, 0.72, -0.40, 0.38, 0.05, 1.05,
       0.30, -0.18, 0.68, 0.10, 0.48, -0.32, 0.85, 0.22, 0.58, -0.10)


def build(mesh, lod):
    brick = material("Oreshek shell-scarred brick", (0.145, 0.062, 0.042), 0.95)
    brick_warm = material("Weathered Oreshek brick", (0.19, 0.085, 0.056), 0.94)
    brick_burnt = material("Burnt and broken brick", (0.062, 0.028, 0.020), 0.97)
    stone = material("Grey Ladoga limestone", (0.205, 0.198, 0.185), 0.94)
    stone_warm = material("Warm limestone base", (0.228, 0.215, 0.194), 0.94)
    stucco = material("Weathered cracked stucco", (0.205, 0.186, 0.160), 0.94)
    trim = material("Broken stone coping", (0.172, 0.165, 0.152), 0.94)
    dark = material("Roofless interiors and breaches", (0.022, 0.023, 0.026), 0.98,
                    double_sided=True)
    earth = material("Hidden island earth", (0.105, 0.09, 0.07), 0.98)
    timber = material("Charred fallen beams", (0.075, 0.052, 0.036), 0.95)
    m = mesh
    raw = [(x, y) for x, y, z in RING]
    rawz = [z for x, y, z in RING]
    if raw[-1] == raw[0]:
        raw, rawz = raw[:-1], rawz[:-1]
    ring = orient_cw(raw)
    dz = rawz if signed_area(raw) < 0 else list(reversed(rawz))
    n = len(ring)
    inner = offset_equal(ring, WALL_W)
    inner_base = offset_equal(ring, WALL_W - 0.45)
    outer_top = offset_equal(ring, 0.55)
    tops = [z + WALL_H + JAG[i % len(JAG)] for i, z in enumerate(dz)]

    # Island slab (hidden; keeps the model plan honest and grounded far below).
    m.add([(x, y, BASE-0.5) for x, y in ring] + [(x, y, BASE) for x, y in ring],
          [(i, (i+1) % n, n+(i+1) % n, n+i) for i in range(n)]
          + [tuple(reversed(range(n))), tuple(range(n, 2*n))], earth)

    breach = set(range(20, 26))

    def edge_frame(i):
        j = (i+1) % n
        ex, ey = ring[j][0]-ring[i][0], ring[j][1]-ring[i][1]
        length = math.hypot(ex, ey)
        if length < 1e-6:
            return j, (1.0, 0.0), (0.0, 1.0), 0.0
        t = (ex/length, ey/length)
        imx = (inner[i][0]+inner[j][0])*0.5
        imy = (inner[i][1]+inner[j][1])*0.5
        mx = (ring[i][0]+ring[j][0])*0.5
        my = (ring[i][1]+ring[j][1])*0.5
        nv = (mx-imx, my-imy)
        nl = math.hypot(*nv) or 1.0
        return j, t, (nv[0]/nl, nv[1]/nl), length

    def top_at(i, u):
        """Interpolated wall-walk height along segment i at parameter u."""
        j = (i+1) % n
        return tops[i]*(1-u) + tops[j]*u

    # ------------------------------------------------------- curtain walls
    # Segments with a shell-torn notch lower than the main walk.
    notches = {3: 4.2, 16: 3.0, 33: 5.2, 47: 3.6}

    for i in range(n):
        if i in breach:
            continue
        j, t, nv, length = edge_frame(i)
        div = max(1, round(length / 6.0)) if lod == 0 else max(1, round(length / 12.0))
        if i in notches:
            div = max(div, 4)

        def lerp(a, b, u):
            return (a[0] + (b[0]-a[0])*u, a[1] + (b[1]-a[1])*u)

        def ztop_q(q):
            u = q / div
            z = tops[i]*(1-u) + tops[j]*u
            if 0 < q < div:
                z += JAG[(i*7 + q*3) % len(JAG)] * 1.35
            if i in notches and div//3 <= q <= div - div//3:
                notch = notches[i] * min(1.0, (q - div//3 + 1) / 2.0,
                                         (div - div//3 - q + 1) / 2.0)
                z -= notch
            return z

        def ztop_u(u):
            q = u * div
            q0 = min(div-1, int(q))
            f = q - q0
            return ztop_q(q0)*(1-f) + ztop_q(q0+1)*f

        pts = []
        for q in range(div+1):
            u = q / div
            px, py = lerp(ring[i], ring[j], u)
            ox, oy = lerp(outer_top[i], outer_top[j], u)
            ix, iy = lerp(inner[i], inner[j], u)
            ibx, iby = lerp(inner_base[i], inner_base[j], u)
            zg = dz[i]*(1-u) + dz[j]*u + 3.25
            z = ztop_q(q)
            pts.append(((px, py, BASE), (px, py, zg), (ox, oy, z),
                        (ix, iy, z), (ibx, iby, BASE)))

        for q in range(div):
            b0, s0, o0, i0, ib0 = pts[q]
            b1, s1, o1, i1, ib1 = pts[q+1]
            # outer face: limestone lower course under scorched brick
            _quad(m, b0, s0, s1, b1, stone)
            _quad(m, s0, o0, o1, s1, brick)
            # inner face (courtyard side)
            _quad(m, ib0, i0, i1, ib1, brick_burnt)
            # wall-walk top and coping rim
            _quad(m, o0, i0, i1, o1, trim)
            mx = (o0[0]+o1[0])*0.5 + nv[0]*0.14
            my = (o0[1]+o1[1])*0.5 + nv[1]*0.14
            _oblock(m, mx, my, min(o0[2], o1[2]) - 0.30, 0.60, 0.34, 0.34,
                    t, nv, trim)

        # irregular merlons, some shelled away
        merlons = max(1, round(length / 3.0))
        step = length / merlons
        for k in range(merlons):
            if (i * 7 + k * 5) % 11 in (0, 4, 9):
                continue
            u = (k + 0.5) * step
            if i in notches and abs(u/length - 0.5) < 0.28:
                continue
            zt = ztop_u(u / length)
            hgt = 0.75 + 0.55 * ((i + k) % 4) / 3.0
            mx = ring[i][0] + t[0]*u
            my = ring[i][1] + t[1]*u
            if lod == 0:
                _oblock(m, mx, my, zt - 0.06, min(1.75, step*0.55),
                        0.72, hgt, t, nv, brick)
            else:
                _oblock(m, mx, my, zt - 0.06, min(1.85, step*0.62),
                        0.80, hgt + 0.15, t, nv, brick)

        if lod < 2:
            # putlog holes and splayed embrasures on the outer face
            if i % 4 == 1:
                for k, zz in ((1, 4.6), (2, 7.4), (3, 9.9)):
                    u = length * (k / 4.0)
                    px = ring[i][0] + t[0]*u
                    py = ring[i][1] + t[1]*u
                    _oblock(m, px - nv[0]*0.11, py - nv[1]*0.11,
                            dz[i] + zz, 0.22, 0.24, 0.24, t, nv, dark)
            if i % 3 == 0 and not (i in notches):
                u = length * 0.5
                px = ring[i][0] + t[0]*u
                py = ring[i][1] + t[1]*u
                w = 0.32 if lod == 0 else 0.46
                _oblock(m, px - nv[0]*0.10, py - nv[1]*0.10, dz[i] + 6.55,
                        w, 0.24, 1.05, t, nv, dark)
                _oblock(m, px + nv[0]*0.04, py + nv[1]*0.04, dz[i] + 6.45,
                        w + 0.34, 0.16, 0.18, t, nv, trim)
                _oblock(m, px + nv[0]*0.04, py + nv[1]*0.04, dz[i] + 7.68,
                        w + 0.34, 0.16, 0.18, t, nv, trim)
        if lod == 0 and i % 5 == 2:
            # soot / repair patch proud of the brick
            u = length * 0.35
            px = ring[i][0] + t[0]*u
            py = ring[i][1] + t[1]*u
            _oblock(m, px + nv[0]*0.03, py + nv[1]*0.03, dz[i] + 8.4,
                    length*0.35, 0.10, 2.2, t, nv, brick_burnt)

        if i in notches:
            # torn notch: exposed dark wall core and rubble at the foot
            u = 0.5
            px = ring[i][0] + t[0]*u*length
            py = ring[i][1] + t[1]*u*length
            _oblock(m, px - nv[0]*0.9, py - nv[1]*0.9, dz[i] + 4.6,
                    length*0.45, 1.95, 2.6, t, nv, dark)
            _oblock(m, px - nv[0]*0.6, py - nv[1]*0.6, dz[i] - 0.2,
                    length*0.38, 3.2, 1.1, t, nv, brick_burnt)
            for k in range(3):
                xx = px + t[0]*(k-1)*1.4 + nv[0]*1.6
                yy = py + t[1]*(k-1)*1.4 + nv[1]*1.6
                _oblock(m, xx, yy, dz[i] - 0.3, 1.6, 1.3,
                        0.5 + 0.4*((i+k) % 3)/2.0, t, nv, stone_warm)

    # Breach: a low collapsed rubble bank with jagged broken ends.
    for i in range(19, 27):
        j, t, nv, length = edge_frame(i)
        if i in (19, 20, 25, 26) or i % 2 == 0:
            u = length * 0.5
            px = ring[i][0] + t[0]*u
            py = ring[i][1] + t[1]*u
            _oblock(m, px, py, dz[i] - 0.2, length*0.9, 4.4,
                    1.6 + 1.4*((i*3) % 3)/2.0, t, nv, brick_burnt)
        for k in range(3):
            u = length * (0.18 + 0.30*k)
            px = ring[i][0] + t[0]*u + nv[0]*((k % 2)*1.4 - 0.6)
            py = ring[i][1] + t[1]*u + nv[1]*((k % 2)*1.4 - 0.6)
            _oblock(m, px, py, dz[i] - 0.25, 1.5 + 0.4*k, 1.2,
                    0.55 + 0.55*((i+k) % 3)/2.0, t, nv, stone_warm)
    # fallen slabs and rubble in front of the breach
    for k in range(7):
        xx = 60.0 + k*3.4
        yy = -70.0 + (k % 3)*2.2
        m.block(xx, yy, dz[23] - 0.3, 2.6, 1.8, 0.9 + (k % 3)*0.35, brick_burnt)
        m.block(xx + 0.8, yy + 1.2, dz[23] + 0.1, 1.8, 1.2, 0.55, stone_warm)

    # ------------------------------------------------------------- towers
    for name, tx, ty, apex, size, kind in TOWERS:
        ci = min(range(n), key=lambda k: math.dist(ring[k], (tx, ty)))
        z0 = dz[ci]
        if kind == "round":
            r = size
            k = 20 if lod == 0 else (14 if lod == 1 else 10)
            # battered outer shaft with a ragged open crown
            crown = [z0 + apex + JAG[(ci + i) % len(JAG)] * 0.55 for i in range(k)]
            _cylinder(m, tx, ty, z0 + 2.6, r, z0 + apex - 1.1, r - 0.45, k,
                      brick, smooth=True)
            _, crown_ring = _cylinder(m, tx, ty, z0 + apex - 1.1, r - 0.45,
                                      z0 + apex, r - 0.55, k, brick,
                                      smooth=True, top=crown)
            _cylinder(m, tx, ty, z0 - 5.0, r + 0.55, z0 + 2.6, r, k, stone)
            # dark hollow interior and floor
            _cylinder(m, tx, ty, z0 + 0.15, r - 2.1, z0 + apex - 0.5, r - 2.2,
                      k, dark, smooth=False)
            _cap(m, [(tx + (r-2.1)*math.cos(math.tau*i/k),
                      ty + (r-2.1)*math.sin(math.tau*i/k), z0 + 0.15)
                     for i in range(k)], dark, up=True)
            if lod < 2:
                # broken merlons around the hollow crown
                for i in range(0, k, 2 if lod == 0 else 4):
                    a = math.tau * i / k
                    px = tx + (r - 0.9)*math.cos(a)
                    py = ty + (r - 0.9)*math.sin(a)
                    _oblock(m, px, py, crown[i] - 0.15, 1.9, 1.2,
                            1.0 + (i % 3)*0.35, (-math.sin(a), math.cos(a)),
                            (math.cos(a), math.sin(a)), brick_burnt)
                # splayed loop embrasures
                for a_deg in (30, 105, 190, 275):
                    a = math.radians(a_deg)
                    px = tx + (r - 0.05)*math.cos(a)
                    py = ty + (r - 0.05)*math.sin(a)
                    _oblock(m, px - 0.12*math.cos(a), py - 0.12*math.sin(a),
                            z0 + 6.8, 0.32, 0.24, 1.15,
                            (-math.sin(a), math.cos(a)), (math.cos(a), math.sin(a)), dark)
                    _oblock(m, px + 0.03*math.cos(a), py + 0.03*math.sin(a),
                            z0 + 6.65, 0.62, 0.16, 0.20,
                            (-math.sin(a), math.cos(a)), (math.cos(a), math.sin(a)), trim)
                    _oblock(m, px + 0.03*math.cos(a), py + 0.03*math.sin(a),
                            z0 + 7.80, 0.62, 0.16, 0.20,
                            (-math.sin(a), math.cos(a)), (math.cos(a), math.sin(a)), trim)
        else:
            hw, hl = size
            z_top = z0 + apex
            corner = [z0 + apex + JAG[(ci + i) % len(JAG)] * 0.55 for i in range(4)]
            lo = [(tx-hw-0.5, ty-hl-0.5, z0-4.0), (tx+hw+0.5, ty-hl-0.5, z0-4.0),
                  (tx+hw+0.5, ty+hl+0.5, z0-4.0), (tx-hw-0.5, ty+hl+0.5, z0-4.0)]
            mid = [(tx-hw, ty-hl, z0+3.1), (tx+hw, ty-hl, z0+3.1),
                   (tx+hw, ty+hl, z0+3.1), (tx-hw, ty+hl, z0+3.1)]
            hi = [(tx-hw, ty-hl, corner[0]), (tx+hw, ty-hl, corner[1]),
                  (tx+hw, ty+hl, corner[2]), (tx-hw, ty+hl, corner[3])]
            m.prism(lo, mid, stone)
            m.prism(mid, hi, brick)
            # hollow roofless interior
            m.add([(tx-hw+1.1, ty-hl+1.1, z0+0.2), (tx+hw-1.1, ty-hl+1.1, z0+0.2),
                   (tx+hw-1.1, ty+hl-1.1, z0+0.2), (tx-hw+1.1, ty+hl-1.1, z0+0.2)],
                  [(0, 1, 2, 3)], dark)
            m.add([(tx-hw+1.1, ty-hl+1.1, z_top-1.6), (tx+hw-1.1, ty-hl+1.1, z_top-1.6),
                   (tx+hw-1.1, ty+hl-1.1, z_top-1.6), (tx-hw+1.1, ty+hl-1.1, z_top-1.6)],
                  [(3, 2, 1, 0)], dark)
            # gate passage through the tower (dark, with stone lintel)
            m.block(tx-hw*0.55, ty-hl-0.55, z0+0.0, hw*1.10, 0.65, 4.5, dark)
            m.block(tx-hw*0.55, ty+hl-0.10, z0+0.0, hw*1.10, 0.65, 4.5, dark)
            _oblock(m, tx, ty-hl-0.30, z0+4.45, hw*1.35, 0.40, 0.30,
                    (1.0, 0.0), (0.0, -1.0), trim)
            _oblock(m, tx, ty+hl+0.30, z0+4.45, hw*1.35, 0.40, 0.30,
                    (1.0, 0.0), (0.0, 1.0), trim)
            if lod < 2:
                # broken merlons on the crest
                for side in (-1, 1):
                    for k in range(4):
                        if (k + (1 if side > 0 else 0)) % 5 == 3:
                            continue
                        px = tx - hw + (k + 0.5)*2*hw/4
                        _oblock(m, px, ty + side*(hl - 0.45), corner[1 if side < 0 else 2] - 0.1,
                                1.25, 0.85, 1.15, (1.0, 0.0), (0.0, float(side)), brick_burnt)
                for side in (-1, 1):
                    for k in range(3):
                        py = ty - hl + (k + 0.5)*2*hl/3
                        _oblock(m, tx + side*(hw - 0.45), py, corner[0] - 0.1,
                                1.25, 0.85, 0.95, (0.0, 1.0), (float(side), 0.0), brick_burnt)

    # ----------------------------------- cathedral of St John the Baptist (ruin)
    # 1831 neoclassical cathedral, wrecked and roofless in 1944: a hollow shell
    # with ragged cratered crests, arched windows, a shattered drum stub and
    # rubble inside.  Footprint unchanged (26 x 38 m) at the island centre.
    cx, cy = 0.0, 0.0
    box_w, box_l = 13.0, 19.0
    z_floor = 0.35
    crest = 12.6
    # hidden foundation from the slab to the visible plinth
    m.prism([(cx-box_w-0.4, cy-box_l-0.4, BASE), (cx+box_w+0.4, cy-box_l-0.4, BASE),
             (cx+box_w+0.4, cy+box_l+0.4, BASE), (cx-box_w-0.4, cy+box_l+0.4, BASE)],
            [(cx-box_w-0.2, cy-box_l-0.2, z_floor), (cx+box_w+0.2, cy-box_l-0.2, z_floor),
             (cx+box_w+0.2, cy+box_l+0.2, z_floor), (cx-box_w-0.2, cy+box_l+0.2, z_floor)],
            stone_warm)
    # plinth and dark interior floor
    m.block(cx, cy, z_floor, 2*box_w + 0.6, 2*box_l + 0.6, 0.6, stone)
    m.block(cx, cy, z_floor + 0.55, 2*box_w - 3.6, 2*box_l - 3.6, 0.16, earth)
    # Four walls, each split into segments with ragged, cratered tops.
    wall_t = 2.1
    side_defs = [
        ((cx - box_w, cy - box_l), (cx + box_w, cy - box_l), (0.0, -1.0)),
        ((cx + box_w, cy - box_l), (cx + box_w, cy + box_l), (1.0, 0.0)),
        ((cx + box_w, cy + box_l), (cx - box_w, cy + box_l), (0.0, 1.0)),
        ((cx - box_w, cy + box_l), (cx - box_w, cy - box_l), (-1.0, 0.0)),
    ]
    for si, (a, b, nv) in enumerate(side_defs):
        segs = 6 if lod == 0 else 4
        for k in range(segs):
            u0, u1 = k / segs, (k + 1) / segs
            p0 = (a[0] + (b[0]-a[0])*u0, a[1] + (b[1]-a[1])*u0)
            p1 = (a[0] + (b[0]-a[0])*u1, a[1] + (b[1]-a[1])*u1)
            crest0 = crest + JAG[(si*segs + k) % len(JAG)] * 0.85
            crest1 = crest + JAG[(si*segs + k + 1) % len(JAG)] * 0.85
            if si == 1 and k == 3:
                crest0 -= 3.4  # shell crater
                crest1 -= 2.6
            if si == 3 and k == 1:
                crest0 -= 2.2
            i0 = (p0[0] - nv[0]*wall_t, p0[1] - nv[1]*wall_t)
            i1 = (p1[0] - nv[0]*wall_t, p1[1] - nv[1]*wall_t)
            # outer face: stucco base with exposed brick bands
            _quad(m, (p0[0], p0[1], z_floor + 0.55), (p1[0], p1[1], z_floor + 0.55),
                  (p1[0], p1[1], crest1), (p0[0], p0[1], crest0), stucco)
            _quad(m, (p0[0], p0[1], z_floor + 0.55), (p1[0], p1[1], z_floor + 0.55),
                  (p1[0], p1[1], z_floor + 2.7), (p0[0], p0[1], z_floor + 2.7), stone_warm)
            _quad(m, (p0[0], p0[1], crest0 - 1.1), (p1[0], p1[1], crest1 - 1.1),
                  (p1[0], p1[1], crest1), (p0[0], p0[1], crest0), brick_warm)
            _quad(m, (i0[0], i0[1], z_floor + 0.55), (i0[0], i0[1], crest0),
                  (i1[0], i1[1], crest1), (i1[0], i1[1], z_floor + 0.55), brick_burnt)
            # broken wall head
            _quad(m, (p0[0], p0[1], crest0), (i0[0], i0[1], crest0),
                  (i1[0], i1[1], crest1), (p1[0], p1[1], crest1), trim)
            if lod < 2:
                # tall arched window reveal (one per segment), recessed dark
                um = (u0 + u1) * 0.5
                wx = a[0] + (b[0]-a[0])*um
                wy = a[1] + (b[1]-a[1])*um
                t = ((b[0]-a[0]), (b[1]-a[1]))
                tl = math.hypot(*t) or 1.0
                t = (t[0]/tl, t[1]/tl)
                wz = z_floor + 3.2
                wh = 4.9
                if lod == 0 and (si + k) % 3 == 1:
                    wh = 6.2
                _oblock(m, wx - nv[0]*0.14, wy - nv[1]*0.14, wz,
                        1.55, 0.28, wh, t, nv, dark)
                _oblock(m, wx - nv[0]*0.10, wy - nv[1]*0.10, wz + wh - 0.30,
                        2.05, 0.24, 0.34, t, nv, trim)
                _oblock(m, wx + nv[0]*0.03, wy + nv[1]*0.03, wz - 0.26,
                        2.15, 0.18, 0.26, t, nv, stucco)
                for sgn in (-1.0, 1.0):
                    _oblock(m, wx + t[0]*sgn*0.95, wy + t[1]*sgn*0.95, wz,
                            0.28, 0.18, wh, t, nv, trim)
                if lod == 0:
                    # segmental brick relieving arch over the window
                    for q in range(3):
                        frac = (q + 0.5) / 3.0
                        zoff = 0.22 + math.sin(math.pi*frac)*0.42
                        _oblock(m, wx + t[0]*(frac-0.5)*2.0,
                                wy + t[1]*(frac-0.5)*2.0, wz + wh + zoff,
                                0.72, 0.16, 0.26, t, nv, brick_warm)
    # exposed brick patches and corner quoins in the weathered stucco
    if lod < 2:
        for px, py, pw, pl in ((-6.5, -box_l-0.03, 3.4, 0.14),
                               (4.5, box_l+0.03, 2.4, 0.14),
                               (-box_w-0.03, -7.0, 0.14, 2.0),
                               (box_w+0.03, 8.0, 0.14, 2.8)):
            m.block(px, py, z_floor + 2.2, pw, pl, 3.4, brick_warm)
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                for k in range(5):
                    z = z_floor + 1.0 + k*2.1
                    w = 0.58 if k % 2 == 0 else 0.44
                    m.block(cx + sx*(box_w - w*0.5), cy + sy*(box_l - w*0.5),
                            z, w, w, 1.2, brick_warm)
    # pilasters on the long flanks
    if lod < 2:
        for px in (-9.75, -3.25, 3.25, 9.75):
            for sy in (-1.0, 1.0):
                m.block(px, cy + sy*(box_l + 0.14), z_floor + 0.55, 0.95, 0.42,
                        10.9, stucco)
                m.block(px, cy + sy*(box_l + 0.30), z_floor + 11.2, 1.15, 0.24,
                        0.36, trim)
        for py in (-13.0, -6.5, 0.0, 6.5, 13.0):
            for sx in (-1.0, 1.0):
                m.block(cx + sx*(box_w + 0.14), py, z_floor + 0.55, 0.42, 0.95,
                        10.9, stucco)
    # Shattered crossing-dome drum stub with jagged rim and dark interior.
    if lod < 2:
        kk = 16 if lod == 0 else 10
        drum_top = [13.0 + JAG[i % len(JAG)] * 0.7 for i in range(kk)]
        _cylinder(m, cx, cy, 12.4, 5.4, 12.7, 5.3, kk, brick)
        _cylinder(m, cx, cy, 12.7, 5.3, 14.1, 5.1, kk, brick_burnt, top=drum_top)
        _strip(m, [(cx + 4.2*math.cos(math.tau*i/kk),
                    cy + 4.2*math.sin(math.tau*i/kk), 12.7) for i in range(kk)],
               [(cx + 4.2*math.cos(math.tau*i/kk),
                 cy + 4.2*math.sin(math.tau*i/kk), 14.05) for i in range(kk)], dark)
    # Rubble and fallen beams inside the shell.
    for k, (rx, ry, rw, rl, rh) in enumerate((
            (-6.0, -8.0, 4.2, 3.0, 1.3), (5.5, 4.5, 5.0, 3.4, 1.0),
            (-2.0, 9.0, 3.2, 2.6, 1.6), (7.5, -6.0, 3.6, 2.2, 0.9),
            (1.5, -1.5, 6.0, 4.0, 0.7))):
        m.block(rx, ry, z_floor + 0.6, rw, rl, rh, brick_burnt if k % 2 else stone_warm)
        m.block(rx + rw*0.25, ry - rl*0.22, z_floor + 0.6 + rh, rw*0.55, rl*0.5,
                0.55, stone_warm)
    if lod == 0:
        for (bx0, by0, bx1, by1) in ((-4.0, -6.0, 2.5, -2.0), (3.0, 2.0, 7.5, 6.5)):
            m.beam((bx0, by0, z_floor + 1.05), (bx1, by1, z_floor + 1.35),
                   0.26, timber, depth=0.22)

    # -------------------------- Secret House barracks (roofless prison shell)
    bx, by = -66.0, 44.0
    bw, bl = 6.0, 21.0
    b_crest = 8.4
    # foundation + plinth + dark interior floor
    m.block(bx, by, BASE, 2*bw + 1.0, 2*bl + 1.0, -BASE + z_floor + 0.5, stone_warm)
    m.block(bx, by, z_floor + 0.5, 2*bw - 2.6, 2*bl - 2.6, 0.14, earth)
    for si, (ax, ay, nx, ny) in enumerate((
            (bx - bw, by, 0.0, -1.0), (bx + bw, by, 1.0, 0.0),
            (bx, by + bl, 0.0, 1.0), (bx, by - bl, -1.0, 0.0))):
        length = 2*bl if si in (1, 3) else 2*bw
        segs = 5 if lod == 0 else 3
        for k in range(segs):
            u0, u1 = k / segs, (k + 1) / segs
            def pt(u):
                if si == 1 or si == 3:
                    return (ax, ay - bl + 2*bl*u)
                return (ax - bw + 2*bw*u, ay)
            p0, p1 = pt(u0), pt(u1)
            c0 = b_crest + JAG[(si*segs + k) % len(JAG)] * 0.6
            c1 = b_crest + JAG[(si*segs + k + 1) % len(JAG)] * 0.6
            if si == 2 and k == 2:
                c0 -= 2.4
                c1 -= 1.7
            i0 = (p0[0] - nx*1.0, p0[1] - ny*1.0)
            i1 = (p1[0] - nx*1.0, p1[1] - ny*1.0)
            _quad(m, (p0[0], p0[1], z_floor + 0.6), (p1[0], p1[1], z_floor + 0.6),
                  (p1[0], p1[1], c1), (p0[0], p0[1], c0), brick_warm)
            _quad(m, (i0[0], i0[1], z_floor + 0.6), (i0[0], i0[1], c0),
                  (i1[0], i1[1], c1), (i1[0], i1[1], z_floor + 0.6), brick_burnt)
            _quad(m, (p0[0], p0[1], c0), (i0[0], i0[1], c0),
                  (i1[0], i1[1], c1), (p1[0], p1[1], c1), trim)
            if lod < 2:
                t = ((p1[0]-p0[0]), (p1[1]-p0[1]))
                tl = math.hypot(*t) or 1.0
                t = (t[0]/tl, t[1]/tl)
                for row in range(2):
                    um = (u0 + u1) * 0.5
                    wx, wy = pt(um)
                    wz = z_floor + 1.6 + row*2.9
                    _oblock(m, wx - nx*0.10, wy - ny*0.10, wz, 1.0, 0.24, 1.7,
                            t, (nx, ny), dark)
                    _oblock(m, wx + nx*0.02, wy + ny*0.02, wz - 0.18, 1.35, 0.16, 0.16,
                            t, (nx, ny), trim)
    # rubble at the collapsed end
    for k in range(4):
        m.block(bx - 2.0 + k*1.3, by - bl - 1.2 + (k % 2)*0.8, z_floor + 0.4,
                1.3, 1.0, 0.6 + (k % 3)*0.4, brick_burnt)


if __name__ == "__main__":
    export("oreshek-fortress", SIZE, build, grade=(0.0, 0.0))
