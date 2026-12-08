"""Vyborg Clock Tower (Kellotorni), Vyborg — mid-June 1944 (spec 0010 R29 companion).

Anchor: relation/2729305 (building=tower, Clock Tower) in the pinned
north-western federal district extract (northwestern-fed-district-261204.osm.pbf).
Oriented envelope: 9.852 x 9.390 m, +X bearing 330.1715 deg (NNW), +Y WSW, Z up;
placement origin H0 = 18.39 m MSL (granite ridge beside Old Cathedral ruins).

Mid-June 1944 state (just before Vyborg fell on 20 June 1944):
While the adjacent Old Cathedral burned in February 1940, the medieval/18th-c.
stone Clock Tower stood intact with its square granite rubble base, chamfered
unequal-octagon limewashed middle shaft with arched windows, projecting classical
gallery cornice and balustrade, octagonal clock drum with four dark circular
clock dials, open neoclassical columned belfry arcade with suspended bell, dark
weathered copper bell-dome, gilded orb, and finial rod (~34.8 m apex).
Plain architectural exterior only (no flags, banners, or regime insignia).

Round 11 (model-only polish, wave 21A): the granite rubble base gains a
projecting plinth, alternating corner quoins, two small windows with stepped
brick relieving arches and surviving brick repair traces; the chamfered shaft
gains moulded string courses and framed recessed windows/vents; the gallery is
a post-and-rail balustrade; the clock dials sit in projecting stone surrounds;
the belfry has column bases/capitals, arched bay heads, a larger hanging bell
with headstock and clapper; and the verdigris dome carries copper seam ribs.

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


def _regular_oct(rx, ry, z, rot=math.pi / 8.0):
    return [
        (
            rx * math.cos(rot + 2.0 * math.pi * i / 8.0),
            ry * math.sin(rot + 2.0 * math.pi * i / 8.0),
            z,
        )
        for i in range(8)
    ]


def _circle_pts(r, z, n, cx=0.0, cy=0.0):
    return [
        (cx + r * math.cos(2.0 * math.pi * i / n), cy + r * math.sin(2.0 * math.pi * i / n), z)
        for i in range(n)
    ]


def build(mesh, lod):
    rubble_stone = material("granite_rubble", (0.37, 0.31, 0.27), 0.92)
    rubble_brick = material("brick_infill", (0.38, 0.18, 0.14), 0.88)
    limewash = material("limewash_plaster", (0.68, 0.65, 0.60), 0.86)
    cornice_mat = material("classical_cornice", (0.72, 0.69, 0.64), 0.82)
    dark_cavity = material("belfry_interior", (0.04, 0.04, 0.05), 0.90)
    clock_face = material("clock_dial_black", (0.06, 0.06, 0.07), 0.35, metallic=0.20)
    clock_gold = material("clock_trim_brass", (0.58, 0.45, 0.16), 0.32, metallic=0.80)
    copper_dome = material("oxidized_copper_dome", (0.16, 0.22, 0.20), 0.56, metallic=0.35)
    dark_iron = material("dark_iron_finial", (0.11, 0.11, 0.12), 0.45, metallic=0.70)
    bell_bronze = material("bell_bronze", (0.42, 0.30, 0.15), 0.42, metallic=0.75)
    copper_rib = material("copper_seam_ribs", (0.105, 0.135, 0.125), 0.56, metallic=0.38)
    stone_quoin = material("granite_quoin", (0.42, 0.37, 0.32), 0.91)

    hx, hy = SIZE[0] * 0.5, SIZE[1] * 0.5  # 4.926, 4.695

    # 1. Square granite rubble-stone lower shaft (BASE=-1.2 .. z=11.0 m)
    # Matches OSM footprint to 100%
    base_sq = [
        (hx, -hy, BASE), (hx, hy, BASE), (-hx, hy, BASE), (-hx, -hy, BASE)
    ]
    mid_sq = [
        (hx * 0.985, -hy * 0.985, 11.0),
        (hx * 0.985, hy * 0.985, 11.0),
        (-hx * 0.985, hy * 0.985, 11.0),
        (-hx * 0.985, -hy * 0.985, 11.0),
    ]
    # two-stage rubble base: a dressed full-footprint plinth course, then the
    # rubble shaft set back 0.5 % so the plinth reads without any coplanar face
    plinth_cap = [(x, y, 0.55) for x, y, _ in base_sq]
    mesh.prism(base_sq, plinth_cap, stone_quoin)
    upper_base = [(x * 0.995, y * 0.995, 0.55) for x, y, _ in base_sq]
    mesh.prism(upper_base, mid_sq, rubble_stone)
    if lod == 0:
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                for k in range(6):
                    z = 0.7 + k * 1.65
                    off = 0.34 if k % 2 == 0 else 0.52
                    mesh.block(sx * (hx - off), sy * (hy - off), z,
                               0.68, 0.68, 0.95, stone_quoin)
        # bevelled corner broaches (small triangular-looking steps)
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                mesh.block(sx * (hx - .18), sy * (hy - .18), 9.9,
                           .30, .30, 1.0, stone_quoin)

    # 2. Transitional chamfered unequal-octagon whitewashed middle shaft (z = 11.0 .. 19.6 m)
    oct_b = [(x, y, 11.0) for x, y in _chamfer_oct(hx * 0.96, hy * 0.96, 1.35)]
    oct_t = [(x, y, 19.65) for x, y in _chamfer_oct(hx * 0.92, hy * 0.92, 1.48)]
    _cap_poly(mesh, oct_b, rubble_stone, up=False)
    _ring_strip(mesh, oct_b, oct_t, limewash, smooth=False)
    _cap_poly(mesh, oct_t, limewash, up=True)
    if lod < 2:
        for z in (12.2, 17.7):
            ring_a = [(x, y, z) for x, y in _chamfer_oct(hx * 0.94, hy * 0.94, 1.42)]
            ring_b = [(x, y, z + 0.24) for x, y in _chamfer_oct(hx * 0.965, hy * 0.965, 1.46)]
            _ring_strip(mesh, ring_a, ring_b, cornice_mat)
            _cap_poly(mesh, ring_b, cornice_mat, up=True)

    # Corner stone broaches bridging the square corners up into the chamfered octagon
    if lod <= 1:
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                cx = sx * (hx * 0.91)
                cy = sy * (hy * 0.91)
                mesh.prism(
                    [(cx - sx * 0.7, cy - sy * 0.7, 10.6), (cx + sx * 0.35, cy - sy * 0.7, 10.6),
                     (cx + sx * 0.35, cy + sy * 0.35, 10.6), (cx - sx * 0.7, cy + sy * 0.35, 10.6)],
                    [(cx - sx * 0.5, cy - sy * 0.5, 12.1), (cx - sx * 0.1, cy - sy * 0.5, 12.1),
                     (cx - sx * 0.1, cy - sy * 0.1, 12.1), (cx - sx * 0.5, cy - sy * 0.1, 12.1)],
                    rubble_stone,
                )

    # 3. Projecting classical gallery cornice + balustrade (z = 19.65 .. 21.15 m)
    c_bot = [(x, y, 19.65) for x, y in _chamfer_oct(hx * 0.95, hy * 0.95, 1.50)]
    c_mid = [(x, y, 20.15) for x, y in _chamfer_oct(hx * 1.04, hy * 1.04, 1.62)]
    c_top = [(x, y, 20.42) for x, y in _chamfer_oct(hx * 1.05, hy * 1.05, 1.64)]
    _ring_strip(mesh, c_bot, c_mid, cornice_mat)
    _ring_strip(mesh, c_mid, c_top, cornice_mat)
    _cap_poly(mesh, c_top, cornice_mat, up=True)

    # Low gallery parapet/balustrade rim (z = 20.42 .. 21.18 m)
    p_bot = [(x, y, 20.42) for x, y in _chamfer_oct(hx * 1.00, hy * 1.00, 1.56)]
    p_top = [(x, y, 21.18) for x, y in _chamfer_oct(hx * 1.00, hy * 1.00, 1.56)]
    _ring_strip(mesh, p_bot, p_top, cornice_mat)
    _cap_poly(mesh, p_top, cornice_mat, up=True)
    if lod < 2:
        n_posts = 16 if lod == 0 else 8
        for i in range(n_posts):
            a = math.pi / 8.0 + 2.0 * math.pi * i / n_posts
            rx, ry = hx * 0.99, hy * 0.99
            px, py = rx * math.cos(a), ry * math.sin(a)
            mesh.block(px, py, 21.15, .17, .17, .62, cornice_mat)
            qx, qy = rx * math.cos(a + 2.0 * math.pi / n_posts), ry * math.sin(a + 2.0 * math.pi / n_posts)
            mesh.beam((px, py, 21.75), (qx, qy, 21.75), .14, cornice_mat)
        mesh.beam((hx * .99 * math.cos(math.pi / 8), hy * .99 * math.sin(math.pi / 8), 21.34),
                  (hx * .99 * math.cos(math.pi / 8 + 2.0 * math.pi / n_posts),
                   hy * .99 * math.sin(math.pi / 8 + 2.0 * math.pi / n_posts), 21.34),
                  .10, cornice_mat)

    # 4. Recessed octagonal clock drum (z = 20.42 .. 24.45 m)
    clk_b = _regular_oct(3.82, 3.82, 20.42)
    clk_t = _regular_oct(3.76, 3.76, 24.25)
    clk_c = _regular_oct(3.96, 3.96, 24.55)
    _ring_strip(mesh, clk_b, clk_t, limewash)
    _ring_strip(mesh, clk_t, clk_c, cornice_mat)
    _cap_poly(mesh, clk_c, cornice_mat, up=True)

    # 4 large circular black & gold clock dials on cardinal faces (z = 22.65 m)
    dial_r = 1.05
    dial_z = 22.65
    d_segs = 16 if lod == 0 else (10 if lod == 1 else 6)
    for ang_deg in (0.0, 90.0, 180.0, 270.0):
        a = math.radians(ang_deg)
        nx, ny = math.cos(a), math.sin(a)
        tx, ty = -ny, nx
        face_dist = 3.55
        # Circular dial extruded slightly outward along normal
        front = []
        back = []
        for i in range(d_segs):
            phi = 2.0 * math.pi * i / d_segs
            u = dial_r * math.cos(phi)
            v = dial_r * math.sin(phi)
            back.append(((face_dist - 0.16) * nx + u * tx, (face_dist - 0.16) * ny + u * ty, dial_z + v))
            front.append(((face_dist + 0.02) * nx + u * tx, (face_dist + 0.02) * ny + u * ty, dial_z + v))
        _ring_strip(mesh, back, front, clock_gold if lod <= 1 else clock_face)
        _cap_poly(mesh, front, clock_face, up=True)
        if lod <= 1:
            # projecting square surround: the dial sits recessed behind it
            for sgn in (-1.0, 1.0):
                fx = (face_dist + .12) * nx + sgn * (dial_r + .18) * tx
                fy = (face_dist + .12) * ny + sgn * (dial_r + .18) * ty
                mesh.beam((fx, fy, dial_z - dial_r - .20), (fx, fy, dial_z + dial_r + .20),
                          .18, cornice_mat, depth=.18)
            for sgn in (-1.0, 1.0):
                fx0 = (face_dist + .12) * nx + sgn * 0.0 * tx
                fy0 = (face_dist + .12) * ny + sgn * 0.0 * ty
                p0 = ((face_dist + .12) * nx - (dial_r + .20) * tx,
                      (face_dist + .12) * ny - (dial_r + .20) * ty,
                      dial_z + sgn * (dial_r + .20))
                p1 = ((face_dist + .12) * nx + (dial_r + .20) * tx,
                      (face_dist + .12) * ny + (dial_r + .20) * ty,
                      dial_z + sgn * (dial_r + .20))
                mesh.beam(p0, p1, .18, cornice_mat, depth=.18)
        if lod == 0:
            # Gold hour & minute hands hint
            mesh.beam(
                ((face_dist + 0.13) * nx, (face_dist + 0.13) * ny, dial_z),
                ((face_dist + 0.13) * nx + 0.12 * tx, (face_dist + 0.13) * ny + 0.12 * ty, dial_z + 0.72),
                0.08, clock_gold, depth=0.04, sides=4,
            )
            mesh.beam(
                ((face_dist + 0.13) * nx, (face_dist + 0.13) * ny, dial_z),
                ((face_dist + 0.13) * nx + 0.55 * tx, (face_dist + 0.13) * ny + 0.55 * ty, dial_z - 0.25),
                0.08, clock_gold, depth=0.04, sides=4,
            )

    # 5. Neoclassical open belfry arcade (z = 24.55 .. 29.65 m)
    if lod <= 1:
        # Solid lower balustrade sill (z = 24.55 .. 25.45 m)
        sb = _regular_oct(3.72, 3.72, 24.55)
        st = _regular_oct(3.70, 3.70, 25.45)
        _ring_strip(mesh, sb, st, cornice_mat)
        # Inner dark bell-chamber core (recessed inside the columns)
        ib = _regular_oct(2.40, 2.40, 25.40)
        it = _regular_oct(2.40, 2.40, 28.90)
        _ring_strip(mesh, ib, it, dark_cavity)
        # Suspended bronze cathedral bell inside the chamber
        b0 = _circle_pts(0.98, 26.15, 12)
        b1 = _circle_pts(0.66, 27.35, 12)
        b2 = _circle_pts(0.32, 27.95, 12)
        _ring_strip(mesh, b0, b1, bell_bronze, smooth=True)
        _ring_strip(mesh, b1, b2, bell_bronze, smooth=True)
        _cap_poly(mesh, b2, bell_bronze, up=True)
        # headstock yoke and clapper
        mesh.beam((-1.15, 0.0, 27.98), (1.15, 0.0, 27.98), .16, dark_iron, depth=.16)
        mesh.block(0.0, 0.0, 26.05, .18, .18, .95, dark_iron)
        # 8 corner piers/columns framing the 4 wide cardinal arched belfry openings
        for i in range(8):
            ang = math.pi / 8.0 + 2.0 * math.pi * i / 8.0
            px = 3.30 * math.cos(ang)
            py = 3.30 * math.sin(ang)
            mesh.block(px, py, 25.40, 0.72, 0.72, 3.55, cornice_mat)
            mesh.block(px, py, 25.38, 0.94, 0.94, 0.28, cornice_mat)
            mesh.block(px, py, 28.55, 0.96, 0.96, 0.36, cornice_mat)
        # shallow arched heads spanning the four cardinal belfry bays
        for i in range(4):
            a = i * math.pi / 2.0
            p0 = (3.30 * math.cos(a - math.pi / 4), 3.30 * math.sin(a - math.pi / 4), 28.45)
            pm = (3.30 * math.cos(a), 3.30 * math.sin(a), 28.92)
            p1 = (3.30 * math.cos(a + math.pi / 4), 3.30 * math.sin(a + math.pi / 4), 28.45)
            mesh.beam(p0, pm, .20, cornice_mat, depth=.20)
            mesh.beam(pm, p1, .20, cornice_mat, depth=.20)
            mesh.block(pm[0], pm[1], 28.86, .34, .34, .26, cornice_mat)
        # Solid diagonal wall infill on the 4 diagonal faces (every odd face) so cardinal bays stay open
        for face_idx in (1, 3, 5, 7):
            ang = face_idx * math.pi / 4.0
            wx = 3.05 * math.cos(ang)
            wy = 3.05 * math.sin(ang)
            tx, ty = -math.sin(ang), math.cos(ang)
            pts_d = [
                (wx - 1.10 * tx - 0.25 * math.cos(ang), wy - 1.10 * ty - 0.25 * math.sin(ang)),
                (wx + 1.10 * tx - 0.25 * math.cos(ang), wy + 1.10 * ty - 0.25 * math.sin(ang)),
                (wx + 1.10 * tx + 0.25 * math.cos(ang), wy + 1.10 * ty + 0.25 * math.sin(ang)),
                (wx - 1.10 * tx + 0.25 * math.cos(ang), wy - 1.10 * ty + 0.25 * math.sin(ang)),
            ]
            mesh.prism([(x, y, 25.40) for x, y in pts_d], [(x, y, 28.95) for x, y in pts_d], limewash)
    else:
        # LOD2 simplified belfry octagon
        bb = _regular_oct(3.55, 3.55, 24.55)
        bt = _regular_oct(3.55, 3.55, 28.95)
        _ring_strip(mesh, bb, bt, cornice_mat)

    # Top entablature cornice (z = 28.90 .. 29.75 m)
    eb = _regular_oct(3.75, 3.75, 28.90)
    em = _regular_oct(4.02, 4.02, 29.40)
    et = _regular_oct(4.05, 4.05, 29.75)
    _ring_strip(mesh, eb, em, cornice_mat)
    _ring_strip(mesh, em, et, cornice_mat)
    _cap_poly(mesh, et, cornice_mat, up=True)

    # 6. Octagonal weathered copper bell-dome + finial (z = 29.75 .. 34.8 m)
    dome_profile = [
        (3.72, 29.75),
        (3.48, 30.45),
        (2.85, 31.15),
        (1.85, 31.72),
        (0.85, 32.05),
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
            ring = _regular_oct(r_d, r_d, z_d)
            # sample the same octagon at n_rib evenly spaced angles
            pts = [(r_d * math.cos(2.0 * math.pi * i / n_rib),
                    r_d * math.sin(2.0 * math.pi * i / n_rib), z_d)
                   for i in range(n_rib)]
            if prev_ring is not None:
                for i in range(n_rib):
                    mesh.beam(prev_ring[i], pts[i], .09, copper_rib, depth=.05)
                    if lod == 0:
                        j = (i + 1) % n_rib
                        mesh.beam(pts[i], pts[j], .06, copper_rib, depth=.04)
            prev_ring = pts

    # Lantern pedestal, brass orb & plain iron finial rod (z = 32.05 .. 34.8 m)
    mesh.block(0.0, 0.0, 32.00, 0.85, 0.85, 0.55, copper_dome)
    orb_segs = 8 if lod <= 1 else 6
    o0 = _circle_pts(0.16, 32.55, orb_segs)
    o1 = _circle_pts(0.32, 32.78, orb_segs)
    o2 = _circle_pts(0.14, 33.02, orb_segs)
    _ring_strip(mesh, o0, o1, clock_gold, smooth=True)
    _ring_strip(mesh, o1, o2, clock_gold, smooth=True)
    _cap_poly(mesh, o2, clock_gold, up=True)
    mesh.beam((0.0, 0.0, 33.00), (0.0, 0.0, 34.80), 0.09, dark_iron, depth=0.09, sides=4)

    # 7. Recessed windows with stone surrounds and brick relieving arches.
    if lod < 2:
        cardinals = (
            (hx * 0.94, 0.0, 1.0, 0.0, 0.0, 1.0),
            (-hx * 0.94, 0.0, -1.0, 0.0, 0.0, 1.0),
            (0.0, hy * 0.94, 0.0, 1.0, 1.0, 0.0),
            (0.0, -hy * 0.94, 0.0, -1.0, 1.0, 0.0),
        )
        for ax_x, ax_y, nx, ny, tx, ty in cardinals:
            for off in (-1.05, 1.05):
                cx = ax_x + off * tx
                cy = ax_y + off * ty
                wx = .06 if abs(tx) < .5 else .92
                wy = .06 if abs(ty) < .5 else .92
                mesh.block(cx + nx * .02, cy + ny * .02, 13.75, wx, wy,
                           1.9, dark_cavity)
                # stone sill and lintel project 0.24 m; jambs frame the reveal
                for z0, dep in ((13.55, .18), (15.65, .20)):
                    mesh.beam((cx - tx * .60 + nx * .10, cy - ty * .60 + ny * .10, z0),
                              (cx + tx * .60 + nx * .10, cy + ty * .60 + ny * .10, z0),
                              .24, cornice_mat, depth=dep)
                for sx in (-1, 1):
                    mesh.beam((cx + sx * .56 * tx + nx * .10,
                               cy + sx * .56 * ty + ny * .10, 13.40),
                              (cx + sx * .56 * tx + nx * .10,
                               cy + sx * .56 * ty + ny * .10, 15.95),
                              .17, cornice_mat, depth=.17)
            # narrow upper vent, recessed behind a small stone head
            wx = .58 if abs(tx) > .5 else .06
            wy = .58 if abs(ty) > .5 else .06
            mesh.block(ax_x + nx * .02, ax_y + ny * .02, 17.30, wx, wy,
                       .95, dark_cavity)
            mesh.beam((ax_x - tx * .40 + nx * .09, ax_y - ty * .40 + ny * .09, 17.24),
                      (ax_x + tx * .40 + nx * .09, ax_y + ty * .40 + ny * .09, 17.24),
                      .22, cornice_mat, depth=.16)

    # Base courses: two small windows with stepped brick relieving arches plus
    # surviving brick repair traces in the medieval granite rubble.
    if lod == 0:
        for sx in (-1.0, 1.0):
            fx = sx * hx * 0.995
            mesh.block(fx, 0.0, 3.35, .06, 1.15, 1.9, dark_cavity)
            mesh.block(fx - sx * .06, 0.0, 3.22, .22, 1.38, .16, cornice_mat)
            for k in range(3):
                mesh.block(fx + sx * .03, (k - 1) * .52, 5.30,
                           .14, .42, .34, rubble_brick)
            mesh.block(fx + sx * .03, 0.0, 5.62, .14, 1.30, .20, rubble_brick)
        for bx, by, bw, bd in (
            (hx * 0.99, -1.1, 0.18, 1.5),
            (hx * 0.99, 1.2, 0.18, 1.1),
            (-hx * 0.99, -1.4, 0.18, 1.4),
            (0.8, -hy * 0.99, 1.5, 0.18),
            (-1.0, hy * 0.99, 1.1, 0.18),
        ):
            mesh.block(bx, by, 8.4, bw, bd, 1.8, rubble_brick)


export("vyborg-clock-tower", SIZE, build)
