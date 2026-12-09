"""Vyborg Clock Tower (Kellotorni), Vyborg — mid-June 1944 (spec 0010 R29 companion).

Anchor: relation/2729305 (building=tower, Clock Tower) in the pinned
north-western federal district extract (northwestern-fed-district-261204.osm.pbf).
Oriented envelope: 9.852 x 9.390 m, +X bearing 330.1715 deg (NNW), +Y WSW, Z up;
placement origin H0 = 18.39 m MSL (granite ridge beside Old Cathedral ruins).

Mid-June 1944 state (just before Vyborg fell on 20 June 1944):
While the adjacent Old Cathedral burned in February 1940, the medieval/18th-c.
stone Clock Tower stood intact with its square granite rubble base, chamfered
unequal-octagon limewashed middle shaft with arched windows, projecting classical
gallery cornice and balustrade, octagonal clock drum with four black-and-gold
clock dials, open neoclassical columned belfry with suspended bell, dark
weathered copper bell-dome, gilded orb, and finial rod (~34.8 m apex).
Plain architectural exterior only (no flags, banners, or regime insignia).

Round 11 (wave 21A, model-only): the granite rubble base gained a projecting
plinth, alternating corner quoins, two small windows with stepped brick
relieving arches and surviving brick repair traces; the chamfered shaft gained
moulded string courses and framed recessed windows/vents; the gallery is a
post-and-rail balustrade; the clock dials sit in projecting stone surrounds;
the belfry has column bases/capitals, arched bay heads, a larger hanging bell
with headstock and clapper; and the verdigris dome carries copper seam ribs.

Round 43C (wave 43C, model-only): the medieval base is raised to the cited ~14 m
with a battered granite shaft, stepped corner buttresses, a recessed vaulted
Gothic portal with voussoirs and plank door, splayed arrow slits and surviving
brick repairs; the plastered drum gains a stepped battered profile, moulded
string courses, framed cardinal lancets and upper vents; the gallery becomes a
balustraded balcony with a dentilled classical cornice and pedimented clock
surrounds; the clock stage has black dials with gold chapter rings, hour marks
and hands; and the open belfry gains full column bases/capitals, arched bay
heads, turned-baluster railing, a larger ribbed bronze bell and a copper dome
with seams, orb and finial.  The limewash albedo is lowered to <= 0.43 linear
RGB so noon sun cannot glare.

Ground: ring_h spans 18.23..18.56 m MSL (dz = -0.16..+0.17 m around H0).
A solid fieldstone footing descends to BASE = -1.2 m.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (9.852, 9.390)
BASE = -1.2
OCT_ROT = math.pi / 8.0


def _chamfer_oct(hx, hy, c):
    """Unequal octagon inscribed in [-hx..hx, -hy..hy] with corner chamfer c."""
    return [
        (hx, -hy + c),
        (hx, hy - c),
        (hx - c, hy),
        (-hx + c, hy),
        (-hx, hy - c),
        (-hx, -hy + c),
        (-hx + c, -hy),
        (hx - c, -hy),
    ]


def _ring_strip(mesh, r0, r1, mat, *, smooth=False):
    n = len(r0)
    s = len(mesh.verts)
    mesh.verts.extend(r0)
    mesh.verts.extend(r1)
    faces = [
        (s + i, s + (i + 1) % n, s + n + (i + 1) % n, s + n + i)
        for i in range(n)
    ]
    mesh.add_faces(0, faces, mat, smooth=smooth)


def _cap_poly(mesh, pts, mat, *, up=True):
    n = len(pts)
    cx = sum(p[0] for p in pts) / n
    cy = sum(p[1] for p in pts) / n
    cz = sum(p[2] for p in pts) / n
    ci = len(mesh.verts)
    mesh.verts.append((cx, cy, cz))
    s = len(mesh.verts)
    mesh.verts.extend(pts)
    faces = [
        (ci, s + i, s + (i + 1) % n) if up else (ci, s + (i + 1) % n, s + i)
        for i in range(n)
    ]
    mesh.add_faces(0, faces, mat, smooth=False)


def _regular_oct(rx, ry, z, rot=OCT_ROT, n=8):
    return [
        (rx * math.cos(rot + 2.0 * math.pi * i / n),
         ry * math.sin(rot + 2.0 * math.pi * i / n), z)
        for i in range(n)
    ]


def _circle_pts(r, z, n, cx=0.0, cy=0.0, phase=0.0):
    return [
        (cx + r * math.cos(phase + 2.0 * math.pi * i / n),
         cy + r * math.sin(phase + 2.0 * math.pi * i / n), z)
        for i in range(n)
    ]


def _band(mesh, r0, r1, mat):
    """Horizontal projecting moulding band between two equal-count rings."""
    _ring_strip(mesh, r0, r1, mat)
    _cap_poly(mesh, r1, mat, up=True)


def _opening(mesh, ax, ay, nx, ny, z0, w, h, dark, trim, lod, *,
             arched=True, depth=0.18, mullions=0, transom=0.0, sill=True):
    """Recessed framed window/opening in an axis-aligned face.

    (ax, ay) is the wall surface point, (nx, ny) the outward normal.
    """
    tx, ty = -ny, nx

    def box(u, v, wz, ww, wl, wh, mat):
        mesh.block(ax + tx * u + nx * v, ay + ty * u + ny * v, wz, ww, wl, wh, mat)

    ww = abs(tx) * w + abs(nx) * depth
    wl = abs(ty) * w + abs(ny) * depth
    box(0.0, -depth * 0.5 - 0.03, z0, ww, wl, h, dark)
    # Stone jambs project 0.07 m from the wall face.
    for s in (-1.0, 1.0):
        box(s * (w * 0.5 + 0.10), 0.06, z0 - 0.10, 0.20 + (0.0 if abs(nx) else 0.0),
            0.20, h + 0.20, trim)
    if sill:
        box(0.0, 0.07, z0 - 0.20, w + 0.46, 0.34, 0.20, trim)
    if arched:
        segs = 5 if lod == 0 else 3
        for i in range(segs):
            a0 = math.pi * i / segs
            a1 = math.pi * (i + 1) / segs
            u0, h0 = (w * 0.5) * math.cos(a0), (h * 0.45) * math.sin(a0)
            u1, h1 = (w * 0.5) * math.cos(a1), (h * 0.45) * math.sin(a1)
            uu, hh = (u0 + u1) * 0.5, (h0 + h1) * 0.5
            box(uu, 0.06, z0 + h * 0.55 + hh, abs(u0 - u1) + 0.20,
                0.24, 0.20, trim)
        box(0.0, 0.08, z0 + h * 0.55 + h * 0.45 + 0.02, w * 0.55, 0.22, 0.20, trim)
    else:
        box(0.0, 0.07, z0 + h, w + 0.46, 0.34, 0.22, trim)
    for i in range(1, mullions + 1):
        u = -w * 0.5 + w * i / (mullions + 1)
        box(u, 0.04, z0, 0.13, 0.28, h, trim)
    if transom:
        box(0.0, 0.04, z0 + transom, w, 0.26, 0.12, trim)


def _balustrade(mesh, radius, z0, height, mat, lod, *, count=16, rail=True):
    _ring_strip(mesh, _regular_oct(radius, radius, z0, n=32),
                _regular_oct(radius, radius, z0 + 0.14, n=32), mat)
    _ring_strip(mesh, _regular_oct(radius, radius, z0 + 1.02, n=32),
                _regular_oct(radius, radius, z0 + height, n=32), mat)
    n = count if lod == 0 else max(4, count // 2)
    for i in range(n):
        a = OCT_ROT + 2.0 * math.pi * i / n
        px, py = radius * math.cos(a), radius * math.sin(a)
        mesh.block(px, py, z0 + 0.14, 0.16, 0.16, height - 0.14, mat)
        if lod == 0:
            # turned baluster hint: a slightly wider belly at mid-height
            mesh.block(px, py, z0 + 0.40, 0.21, 0.21, 0.26, mat)
    if rail:
        _ring_strip(mesh, _regular_oct(radius * 0.995, radius * 0.995, z0 + height, n=32),
                    _regular_oct(radius * 0.995, radius * 0.995, z0 + height + 0.10, n=32),
                    mat)


def _dentils(mesh, radius, z0, mat, lod, *, count=32, depth=0.16):
    n = count if lod == 0 else max(8, count // 2)
    for i in range(n):
        a = OCT_ROT + 2.0 * math.pi * i / n
        px = (radius + 0.02) * math.cos(a)
        py = (radius + 0.02) * math.sin(a)
        mesh.block(px, py, z0, 0.22, 0.22, 0.16, mat)


def _corner_buttress(mesh, sx, sy, hx, hy, z0, z1, width, proud, mat, lod):
    """Stepped battered corner buttress kept inside the square footprint."""
    stages = ((0.0, 0.42), (0.42, 0.70), (0.70, 1.0))
    for k, (f0, f1) in enumerate(stages):
        if lod > 0 and k == 2:
            break
        za = z0 + (z1 - z0) * f0
        zb = z0 + (z1 - z0) * f1
        w0 = width * (1.0 - 0.22 * f0)
        w1 = width * (1.0 - 0.22 * f1)
        cx, cy = sx * (hx - w0 * 0.5 + proud), sy * (hy - w0 * 0.5 + proud)
        cb = (sx * (hx - w1 * 0.5 + proud * 0.6), sy * (hy - w1 * 0.5 + proud * 0.6))
        lo = [(cx - w0 * 0.5, cy - w0 * 0.5, za), (cx + w0 * 0.5, cy - w0 * 0.5, za),
              (cx + w0 * 0.5, cy + w0 * 0.5, za), (cx - w0 * 0.5, cy + w0 * 0.5, za)]
        hi = [(cb[0] - w1 * 0.5, cb[1] - w1 * 0.5, zb), (cb[0] + w1 * 0.5, cb[1] - w1 * 0.5, zb),
              (cb[0] + w1 * 0.5, cb[1] + w1 * 0.5, zb), (cb[0] - w1 * 0.5, cb[1] + w1 * 0.5, zb)]
        mesh.prism(lo, hi, mat)
        # weathered cap stone on the top of every step
        mesh.block(cb[0], cb[1], zb - 0.10, w1 + 0.18, w1 + 0.18, 0.14, mat)


def build(mesh, lod):
    rubble_stone = material("granite_rubble", (0.315, 0.265, 0.225), 0.93)
    rubble_warm = material("granite_warm", (0.345, 0.295, 0.245), 0.92)
    rubble_brick = material("brick_repair", (0.31, 0.14, 0.10), 0.90)
    limewash = material("limewash_plaster", (0.395, 0.375, 0.336), 0.87)
    limewash_warm = material("limewash_weathered", (0.375, 0.352, 0.315), 0.88)
    cornice_mat = material("classical_cornice", (0.400, 0.378, 0.338), 0.83)
    stone_quoin = material("dressed_granite", (0.385, 0.335, 0.285), 0.90)
    dark_cavity = material("belfry_interior", (0.032, 0.032, 0.038), 0.92)
    timber = material("portal_timber", (0.145, 0.092, 0.058), 0.88)
    clock_face = material("clock_dial_black", (0.045, 0.045, 0.052), 0.34, metallic=0.20)
    clock_gold = material("clock_trim_brass", (0.545, 0.415, 0.135), 0.30, metallic=0.82)
    copper_dome = material("oxidized_copper_dome", (0.155, 0.235, 0.205), 0.58, metallic=0.32)
    copper_dark = material("copper_seam_ribs", (0.095, 0.150, 0.130), 0.58, metallic=0.36)
    dark_iron = material("dark_iron_finial", (0.105, 0.105, 0.115), 0.46, metallic=0.70)
    bell_bronze = material("bell_bronze", (0.400, 0.285, 0.140), 0.42, metallic=0.76)
    bell_shadow = material("bell_shadow", (0.145, 0.105, 0.055), 0.55, metallic=0.55)

    hx, hy = SIZE[0] * 0.5, SIZE[1] * 0.5  # 4.926, 4.695

    # ------------------------------------------------------------------ 1. base
    # Square granite rubble base to the cited ~14 m, with a battered profile.
    z_base_top = 13.7
    base_sq = [(hx, -hy, BASE), (hx, hy, BASE), (-hx, hy, BASE), (-hx, -hy, BASE)]
    # Dressed plinth course: full footprint, shaft set back 0.5 % above it.
    plinth_top = [(x, y, 0.60) for x, y, _ in base_sq]
    mesh.prism(base_sq, plinth_top, stone_quoin)
    shaft_lo = [(x * 0.995, y * 0.995, 0.60) for x, y, _ in base_sq]
    shaft_hi = [(x * 0.965, y * 0.965, z_base_top) for x, y, _ in base_sq]
    mesh.prism(shaft_lo, shaft_hi, rubble_stone)

    # Two moulded string courses read against the rubble.
    for zc in (4.35, 8.85):
        f = 0.995 - 0.03 * (zc / z_base_top)
        _band(mesh, [(x * f, y * f, zc) for x, y, _ in base_sq],
              [(x * (f + 0.006), y * (f + 0.006), zc + 0.22) for x, y, _ in base_sq],
              stone_quoin)

    # Stepped battered corner buttresses (inside the square envelope).
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            _corner_buttress(mesh, sx, sy, hx, hy, 0.60, 11.4, 1.55, 0.055,
                             rubble_warm, lod)
            if lod == 0:
                # alternating dressed quoin blocks climbing the buttress arris
                for k in range(6):
                    z = 0.9 + k * 1.65
                    w = 0.62 if k % 2 == 0 else 0.46
                    mesh.block(sx * (hx - 0.34 + 0.055), sy * (hy - w * 0.5), z,
                               0.58, w, 1.10, stone_quoin)

    # Recessed vaulted Gothic portal on +X with timber door.
    pz = 0.60
    _opening(mesh, hx * 0.998, 0.0, 1.0, 0.0, pz, 2.05, 3.05, dark_cavity,
             cornice_mat, lod, arched=True, depth=0.55, sill=False)
    if lod < 2:
        # hood mould over the vaulted portal
        mesh.beam((hx * 0.998 + 0.09, -1.45, pz + 2.98),
                  (hx * 0.998 + 0.09, 1.45, pz + 2.98), 0.20, stone_quoin, depth=0.16)
        # plank door, set 0.30 m into the reveal
        for i in range(3 if lod == 0 else 2):
            yv = -0.62 + i * 0.62
            mesh.block(hx * 0.998 - 0.30, yv, pz + 0.02, 0.14, 0.58, 2.75, timber)
        if lod == 0:
            for zz in (1.05, 1.95):
                mesh.beam((hx * 0.998 - 0.24, -0.90, zz), (hx * 0.998 - 0.24, 0.90, zz),
                          0.10, dark_iron, depth=0.07)

    # Arrow slits and small windows on the medieval base.
    if lod < 2:
        for nx, ny in ((0.0, 1.0), (0.0, -1.0), (-1.0, 0.0)):
            ax = nx * hx * 0.997
            ay = ny * hy * 0.997
            for u in (-1.35, 1.35) if lod == 0 else (0.0,):
                _opening(mesh, ax + (-ny) * u, ay + nx * u, nx, ny, 5.0,
                         0.48, 1.55, dark_cavity, cornice_mat, lod,
                         arched=True, depth=0.24, sill=True)
        # brick relieving arch over the two base windows on -X
        for sy in (-1.0, 1.0):
            mesh.block(-hx * 0.998, sy * 1.35, 7.05, 0.12, 1.30, 0.22, rubble_brick)
            if lod == 0:
                for k in range(3):
                    mesh.block(-hx * 0.995, sy * 1.35 + (k - 1) * 0.46, 7.31,
                               0.14, 0.34, 0.32, rubble_brick)

    # Surviving brick repair patches in the rubble.
    if lod == 0:
        for bx, by, bw, bd in (
            (hx * 0.986, -1.7, 0.20, 1.5), (hx * 0.986, 2.0, 0.20, 1.1),
            (-hx * 0.986, -1.9, 0.20, 1.4), (1.0, -hy * 0.986, 1.5, 0.20),
            (-1.4, hy * 0.986, 1.1, 0.20), (2.6, -hy * 0.986, 0.9, 0.20),
        ):
            mesh.block(bx, by, 9.9, bw, bd, 1.6, rubble_brick)

    # ------------------------------------------------------- 2. plastered drum
    # Chamfered unequal octagon, battered, 13.7 .. 20.55 m.
    z_oct = 20.55
    oct_b = [(x, y, z_base_top) for x, y in _chamfer_oct(hx * 0.955, hy * 0.955, 1.30)]
    oct_t = [(x, y, z_oct) for x, y in _chamfer_oct(hx * 0.905, hy * 0.905, 1.42)]
    _cap_poly(mesh, oct_b, rubble_stone, up=False)
    _ring_strip(mesh, oct_b, oct_t, limewash)
    _cap_poly(mesh, oct_t, limewash_warm, up=True)
    # Lower weathered band and two moulded string courses.
    _band(mesh, [(x, y, z_base_top) for x, y in _chamfer_oct(hx * 0.958, hy * 0.958, 1.32)],
          [(x, y, z_base_top + 0.75) for x, y in _chamfer_oct(hx * 0.951, hy * 0.951, 1.33)],
          rubble_warm)
    for zc, f in ((15.15, 0.949), (18.15, 0.930)):
        _band(mesh, [(x, y, zc) for x, y in _chamfer_oct(hx * f, hy * f, 1.34)],
              [(x, y, zc + 0.26) for x, y in _chamfer_oct(hx * (f + 0.007), hy * (f + 0.007), 1.36)],
              cornice_mat)

    # Corner broaches bridging the square top into the chamfered octagon.
    if lod <= 1:
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                cx = sx * (hx * 0.90)
                cy = sy * (hy * 0.90)
                mesh.prism(
                    [(cx - sx * 0.75, cy - sy * 0.75, 12.9), (cx + sx * 0.38, cy - sy * 0.75, 12.9),
                     (cx + sx * 0.38, cy + sy * 0.38, 12.9), (cx - sx * 0.75, cy + sy * 0.38, 12.9)],
                    [(cx - sx * 0.50, cy - sy * 0.50, 14.2), (cx + sx * 0.06, cy - sy * 0.50, 14.2),
                     (cx + sx * 0.06, cy + sy * 0.06, 14.2), (cx - sx * 0.50, cy + sy * 0.06, 14.2)],
                    rubble_stone,
                )

    # Framed cardinal lancets and vents on the drum.
    if lod < 2:
        for nx, ny in ((1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0)):
            for u in (-1.45, 1.45) if lod == 0 else (0.0,):
                ax = nx * hx * 0.925 + (-ny) * u
                ay = ny * hy * 0.925 + nx * u
                _opening(mesh, ax, ay, nx, ny, 15.15, 0.92, 1.95, dark_cavity,
                         cornice_mat, lod, arched=True, depth=0.20, mullions=1)
            ax = nx * hx * 0.905
            ay = ny * hy * 0.905
            _opening(mesh, ax, ay, nx, ny, 18.15, 0.62, 0.95, dark_cavity,
                     cornice_mat, lod, arched=False, depth=0.18)

    # ---------------------------------------------------- 3. gallery balcony
    # Dentilled classical cornice projecting from the drum (20.55 .. 21.35).
    c0 = [(x, y, 20.55) for x, y in _chamfer_oct(hx * 0.95, hy * 0.95, 1.48)]
    c1 = [(x, y, 20.85) for x, y in _chamfer_oct(hx * 1.005, hy * 1.005, 1.56)]
    c2 = [(x, y, 21.08) for x, y in _chamfer_oct(hx * 1.025, hy * 1.025, 1.60)]
    _ring_strip(mesh, c0, c1, cornice_mat)
    _ring_strip(mesh, c1, c2, cornice_mat)
    _cap_poly(mesh, c2, cornice_mat, up=True)
    if lod == 0:
        _dentils(mesh, hx * 1.015, 20.58, cornice_mat, lod, count=32, depth=0.12)
    # Balustrade balcony around the clock stage.
    gal_rx, gal_ry = hx * 0.985, hy * 0.985
    g0 = _chamfer_oct(gal_rx, gal_ry, 1.38)
    _ring_strip(mesh, [(x, y, 21.08) for x, y in g0],
                [(x, y, 21.22) for x, y in g0], stone_quoin)
    _ring_strip(mesh, [(x, y, 21.95) for x, y in g0],
                [(x, y, 22.10) for x, y in g0], cornice_mat)
    posts = 16 if lod == 0 else 8
    for i in range(posts):
        a = OCT_ROT + 2.0 * math.pi * i / posts
        px, py = gal_rx * math.cos(a), gal_ry * math.sin(a)
        mesh.block(px, py, 21.22, 0.16, 0.16, 0.74, cornice_mat)
        if lod == 0:
            mesh.block(px, py, 21.48, 0.21, 0.21, 0.24, cornice_mat)
    # thin mid-rail
    _ring_strip(mesh, _regular_oct(gal_rx * 0.99, gal_ry * 0.99, 21.55, n=24),
                _regular_oct(gal_rx * 0.99, gal_ry * 0.99, 21.63, n=24), cornice_mat)

    # ------------------------------------------------------ 4. clock stage
    # Recessed octagonal clock drum above the balcony, 22.10 .. 25.9 m.
    _ring_strip(mesh, _regular_oct(3.64, 3.64, 22.10),
                _regular_oct(3.58, 3.58, 25.55), limewash)
    _cap_poly(mesh, _regular_oct(3.58, 3.58, 25.55), limewash_warm, up=True)
    _band(mesh, _regular_oct(3.66, 3.66, 22.10),
          _regular_oct(3.60, 3.60, 22.36), cornice_mat)
    _band(mesh, _regular_oct(3.60, 3.60, 25.55),
          _regular_oct(3.72, 3.72, 25.86), cornice_mat)

    dial_r = 0.98
    dial_z = 23.78
    d_segs = 16 if lod == 0 else (10 if lod == 1 else 6)
    for ang_deg in (0.0, 90.0, 180.0, 270.0):
        a = math.radians(ang_deg)
        nx, ny = math.cos(a), math.sin(a)
        tx, ty = -ny, nx
        face_dist = 3.55
        back, front = [], []
        for i in range(d_segs):
            phi = 2.0 * math.pi * i / d_segs
            u, v = dial_r * math.cos(phi), dial_r * math.sin(phi)
            back.append(((face_dist - 0.14) * nx + u * tx,
                         (face_dist - 0.14) * ny + u * ty, dial_z + v))
            front.append(((face_dist + 0.03) * nx + u * tx,
                          (face_dist + 0.03) * ny + u * ty, dial_z + v))
        _ring_strip(mesh, back, front, clock_gold if lod <= 1 else clock_face)
        _cap_poly(mesh, front, clock_face, up=True)
        if lod <= 1:
            # projecting square stone surround with pedimented head
            for sgn in (-1.0, 1.0):
                for vert in (True, False):
                    if vert:
                        fx = (face_dist + .10) * nx + sgn * (dial_r + .20) * tx
                        fy = (face_dist + .10) * ny + sgn * (dial_r + .20) * ty
                        mesh.beam((fx, fy, dial_z - dial_r - .24),
                                  (fx, fy, dial_z + dial_r + .24), .18,
                                  cornice_mat, depth=.18)
                    else:
                        p0 = ((face_dist + .10) * nx + sgn * 0.0 * tx - (dial_r + .22) * tx,
                              (face_dist + .10) * ny + sgn * 0.0 * ty - (dial_r + .22) * ty,
                              dial_z - dial_r - .26)
                        p1 = ((face_dist + .10) * nx + sgn * 0.0 * tx + (dial_r + .22) * tx,
                              (face_dist + .10) * ny + sgn * 0.0 * ty + (dial_r + .22) * ty,
                              dial_z - dial_r - .26)
                        mesh.beam(p0, p1, .18, cornice_mat, depth=.18)
            # small triangular pediment over the dial
            px, py = (face_dist + .08) * nx, (face_dist + .08) * ny
            base = [(px - (dial_r + .32) * tx, py - (dial_r + .32) * ty, dial_z + dial_r + .24),
                    (px + (dial_r + .32) * tx, py + (dial_r + .32) * ty, dial_z + dial_r + .24),
                    (px + (dial_r + .18) * tx, py + (dial_r + .18) * ty, dial_z + dial_r + .78),
                    (px - (dial_r + .18) * tx, py - (dial_r + .18) * ty, dial_z + dial_r + .78)]
            mesh.prism(base, [(x + nx * .18, y + ny * .18, z) for x, y, z in base],
                       cornice_mat)
        if lod == 0:
            # gold chapter-ring segments and hour marks
            for i in range(12):
                phi = math.tau * i / 12.0
                u, v = dial_r * 0.80 * math.cos(phi), dial_r * 0.80 * math.sin(phi)
                mesh.block((face_dist + 0.05) * nx + u * tx,
                           (face_dist + 0.05) * ny + u * ty, dial_z + v - 0.035,
                           0.07, 0.07, 0.07, clock_gold)
            # hour and minute hands
            mesh.beam(((face_dist + 0.08) * nx, (face_dist + 0.08) * ny, dial_z),
                      ((face_dist + 0.08) * nx + 0.14 * tx,
                       (face_dist + 0.08) * ny + 0.14 * ty, dial_z + 0.68),
                      0.075, clock_gold, depth=0.04, sides=4)
            mesh.beam(((face_dist + 0.08) * nx, (face_dist + 0.08) * ny, dial_z),
                      ((face_dist + 0.08) * nx + 0.52 * tx,
                       (face_dist + 0.08) * ny + 0.52 * ty, dial_z - 0.22),
                      0.075, clock_gold, depth=0.04, sides=4)
            mesh.block((face_dist + 0.09) * nx, (face_dist + 0.09) * ny, dial_z - 0.07,
                       0.14, 0.14, 0.14, clock_gold)

    # ------------------------------------------------------------- 5. belfry
    if lod <= 1:
        # sill and parapet floor
        _ring_strip(mesh, _regular_oct(3.70, 3.70, 25.86),
                    _regular_oct(3.68, 3.68, 26.20), cornice_mat)
        # dark inner bell chamber
        _ring_strip(mesh, _regular_oct(2.42, 2.42, 26.15),
                    _regular_oct(2.42, 2.42, 30.05), dark_cavity)
        _cap_poly(mesh, _regular_oct(2.42, 2.42, 30.05), dark_cavity, up=True)
        # bronze bell with crown, lip, headstock and clapper
        b0 = _circle_pts(1.06, 26.75, 14)
        b1 = _circle_pts(0.82, 27.65, 14)
        b2 = _circle_pts(0.52, 28.20, 14)
        b3 = _circle_pts(0.30, 28.45, 14)
        _ring_strip(mesh, b0, b1, bell_bronze, smooth=True)
        _ring_strip(mesh, b1, b2, bell_bronze, smooth=True)
        _ring_strip(mesh, b2, b3, bell_bronze, smooth=True)
        _cap_poly(mesh, b3, bell_bronze, up=True)
        _ring_strip(mesh, b0, _circle_pts(1.12, 26.55, 14), bell_shadow)
        if lod == 0:
            for i in range(14):
                a = math.tau * i / 14.0
                mesh.beam((0.98 * math.cos(a), 0.98 * math.sin(a), 26.80),
                          (0.56 * math.cos(a), 0.56 * math.sin(a), 28.16),
                          0.05, bell_shadow, depth=0.035)
        mesh.beam((-1.22, 0.0, 28.52), (1.22, 0.0, 28.52), 0.17, dark_iron, depth=0.17)
        mesh.beam((0.0, -0.95, 28.52), (0.0, 0.95, 28.52), 0.12, dark_iron, depth=0.12)
        mesh.beam((0.0, 0.0, 28.42), (0.0, 0.0, 26.62), 0.10, dark_iron, depth=0.10)
        mesh.block(0.0, 0.0, 26.52, 0.22, 0.22, 0.34, dark_iron)
        # eight piers with bases and capitals
        for i in range(8):
            ang = OCT_ROT + math.tau * i / 8.0
            px, py = 3.34 * math.cos(ang), 3.34 * math.sin(ang)
            mesh.block(px, py, 26.20, 0.62, 0.62, 3.70, cornice_mat)
            mesh.block(px, py, 26.16, 0.86, 0.86, 0.26, cornice_mat)
            mesh.block(px, py, 29.64, 0.88, 0.88, 0.30, cornice_mat)
            if lod == 0:
                mesh.block(px, py, 26.42, 0.74, 0.74, 0.14, stone_quoin)
                mesh.block(px, py, 29.48, 0.76, 0.76, 0.14, stone_quoin)
        # shallow arched heads over the four cardinal bays
        for i in range(4):
            a = i * math.pi / 2.0
            p0 = (3.34 * math.cos(a - math.pi / 4), 3.34 * math.sin(a - math.pi / 4), 29.62)
            pm = (3.34 * math.cos(a), 3.34 * math.sin(a), 30.12)
            p1 = (3.34 * math.cos(a + math.pi / 4), 3.34 * math.sin(a + math.pi / 4), 29.62)
            mesh.beam(p0, pm, 0.20, cornice_mat, depth=0.20)
            mesh.beam(pm, p1, 0.20, cornice_mat, depth=0.20)
            mesh.block(pm[0], pm[1], 30.06, 0.34, 0.34, 0.26, cornice_mat)
        # solid diagonal wall infill so cardinal bays stay open
        for face_idx in (1, 3, 5, 7):
            ang = face_idx * math.pi / 4.0
            wx, wy = 3.08 * math.cos(ang), 3.08 * math.sin(ang)
            tx, ty = -math.sin(ang), math.cos(ang)
            pts = [
                (wx - 1.06 * tx - 0.24 * math.cos(ang), wy - 1.06 * ty - 0.24 * math.sin(ang)),
                (wx + 1.06 * tx - 0.24 * math.cos(ang), wy + 1.06 * ty - 0.24 * math.sin(ang)),
                (wx + 1.06 * tx + 0.24 * math.cos(ang), wy + 1.06 * ty + 0.24 * math.sin(ang)),
                (wx - 1.06 * tx + 0.24 * math.cos(ang), wy - 1.06 * ty + 0.24 * math.sin(ang)),
            ]
            mesh.prism([(x, y, 26.20) for x, y in pts],
                       [(x, y, 30.15) for x, y in pts], limewash_warm)
        _balustrade(mesh, 3.62, 30.16, 0.92, stone_quoin, lod, count=16)
    else:
        _ring_strip(mesh, _regular_oct(3.60, 3.60, 25.86),
                    _regular_oct(3.60, 3.60, 30.18), cornice_mat)

    # --------------------------------------------------------- 6. entablature
    _ring_strip(mesh, _regular_oct(3.80, 3.80, 31.02),
                _regular_oct(4.04, 4.04, 31.55), cornice_mat)
    _ring_strip(mesh, _regular_oct(4.04, 4.04, 31.55),
                _regular_oct(4.08, 4.08, 31.88), cornice_mat)
    _cap_poly(mesh, _regular_oct(4.08, 4.08, 31.88), cornice_mat, up=True)

    # --------------------------------------------------------------- 7. dome
    dome_profile = [
        (3.74, 31.88),
        (3.52, 32.55),
        (2.92, 33.25),
        (1.95, 33.82),
        (0.90, 34.15),
    ]
    if lod == 2:
        dome_profile = [dome_profile[0], dome_profile[2], dome_profile[-1]]
    prev = _regular_oct(dome_profile[0][0], dome_profile[0][0], dome_profile[0][1])
    for r_d, z_d in dome_profile[1:]:
        nxt = _regular_oct(r_d, r_d, z_d)
        _ring_strip(mesh, prev, nxt, copper_dome, smooth=True)
        prev = nxt
    _cap_poly(mesh, prev, copper_dome, up=True)
    if lod < 2:
        n_rib = 16 if lod == 0 else 8
        prev_ring = None
        for r_d, z_d in dome_profile:
            pts = _circle_pts(r_d, z_d, n_rib)
            if prev_ring is not None:
                for i in range(n_rib):
                    mesh.beam(prev_ring[i], pts[i], 0.085, copper_dark, depth=0.05)
                    if lod == 0:
                        j = (i + 1) % n_rib
                        mesh.beam(pts[i], pts[j], 0.055, copper_dark, depth=0.038)
            prev_ring = pts

    # Lantern pedestal, brass orb and plain iron finial rod (apex 34.80 m).
    mesh.block(0.0, 0.0, 33.98, 0.88, 0.88, 0.36, copper_dome)
    orb_segs = 10 if lod <= 1 else 6
    o0 = _circle_pts(0.15, 34.30, orb_segs)
    o1 = _circle_pts(0.30, 34.44, orb_segs)
    o2 = _circle_pts(0.12, 34.60, orb_segs)
    _ring_strip(mesh, o0, o1, clock_gold, smooth=True)
    _ring_strip(mesh, o1, o2, clock_gold, smooth=True)
    _cap_poly(mesh, o2, clock_gold, up=True)
    mesh.beam((0.0, 0.0, 34.56), (0.0, 0.0, 34.80), 0.075, dark_iron, depth=0.075, sides=4)


export("vyborg-clock-tower", SIZE, build)
