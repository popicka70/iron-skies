"""Gediminas Castle Tower (Gedimino pilies bokstas) — Vilnius, Lithuania (spec 0010 R20a, baltics-1944).

Surviving three-storey octagonal Gothic red-brick western tower of the Upper
Castle of Vilnius atop Gediminas Hill (rebuilt in brick by Grand Duke Vytautas
in 1409; restored in 1933 by Polish architect Jan Borowski; ~20 m tower height
standing ~48 m above Cathedral Square).

Mid-1944 state: standing intact after the 1933 restoration (the post-war 1948-60
restoration repaired minor July 1944 battle scars while preserving the same
three-storey octagonal brick silhouette). Plain architectural exterior only: no
flags or flagpoles.  Round 41 (wave 41A, model-only polish) adds multi-course
Baltic brick and glacial-boulder colour relief, stepped battered plinth courses,
splayed pointed-arch Gothic windows with dark brick archivolts and shadow voids,
a sunken machicolation / blind-arcade frieze below the crenellated parapet,
stepped brick angle pilasters, an arched entry portal with plank oak doors and an
articulated timber wall-walk/watch platform visible from above.  The 20.25 m
parapet apex, 125 deg heading and max_skirt fieldstone footing are unchanged.

OSM anchor: way/24569542 (Gedimino pilis, historic=castle) in
lithuania-261204.osm.pbf; oriented envelope 13.451 x 13.823 m, bearing
124.5612 deg.

Height source: europe-30m-tiles-1944 (tile 56,15; H0 = 127.53 m MSL, ring
range 124.78..129.70 m MSL on the steep Castle Hill crown). Placed with
ground_fit = "max_skirt" and deep -10.0 m fieldstone rubble footings.

Protected project asset (ADR-0015).  References consulted (none embedded):
  - File:Vilnius, Gedimino bokstas, vaizdas nuo Trijų Kryžių kalno.jpg (CC BY 4.0)
  - File:Wilno Gora zamkowa.jpg (PD)
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (13.451, 13.823)
BASE = -10.0

# Exact OSM octagonal footprint of way/24569542 in model-local metres
OCT_RING = [
    (+2.35, -6.91), (+6.72, -2.75), (+6.67, +2.96), (+2.52, +6.91),
    (-3.08, +6.73), (-6.72, +3.15), (-6.72, -3.12), (-2.52, -6.91),
]


def make_materials():
    return {
        # Deep Baltic Gothic red-brown brick calibrated from in-game noon captures
        "brick": material("GediminasBrick", (0.195, 0.038, 0.019), 0.91),
        "brick_light": material("GediminasBrickLight", (0.245, 0.058, 0.030), 0.90),
        "brick_dark": material("GediminasBrickTrim", (0.140, 0.028, 0.014), 0.94),
        # Dark glacial-boulder fieldstone rubble base plinth
        "rubble": material("GediminasFieldstone", (0.135, 0.120, 0.100), 0.96),
        "rubble_light": material("GediminasFieldstoneLight", (0.185, 0.168, 0.140), 0.95),
        "rubble_dark": material("GediminasFieldstoneDark", (0.090, 0.080, 0.068), 0.97),
        # Dressed grey limestone quoins/copings of the 1933 Borowski restoration
        "stone": material("GediminasDressedStone", (0.255, 0.235, 0.200), 0.92),
        "stone_light": material("GediminasDressedStoneLight", (0.300, 0.278, 0.238), 0.91),
        "timber": material("GediminasOak", (0.120, 0.076, 0.042), 0.90),
        "deck": material("GediminasDeck", (0.100, 0.090, 0.078), 0.95),
        "dark": material("GediminasWindow", (0.030, 0.032, 0.038), 0.86),
    }


def ccw_ring(ring):
    area2 = sum(ring[i][0] * ring[(i + 1) % len(ring)][1]
                - ring[(i + 1) % len(ring)][0] * ring[i][1]
                for i in range(len(ring)))
    return ring if area2 > 0 else list(reversed(ring))


def scale_ring(ring, s, z):
    return [(x * s, y * s, z) for x, y in ring]


def oct_lathe(m, ring, levels, mat):
    """Continuous octagonal solid through (z, scale) levels (caps at the ends only)."""
    n = len(ring)
    verts = []
    for z, s in levels:
        verts.extend(scale_ring(ring, s, z))
    faces = []
    for k in range(len(levels) - 1):
        for i in range(n):
            j = (i + 1) % n
            faces.append((k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i))
    faces.append(tuple(reversed(range(n))))
    top = (len(levels) - 1) * n
    faces.append(tuple(top + i for i in range(n)))
    m.add(verts, faces, mat)


def oct_lathe_bands(m, ring, levels, band_mats):
    """Continuous octagonal lathe with per-course material changes (no seams)."""
    n = len(ring)
    verts = []
    for z, sc in levels:
        verts.extend(scale_ring(ring, sc, z))
    faces = []
    mats_idx = []
    for k in range(len(levels) - 1):
        for i in range(n):
            j = (i + 1) % n
            faces.append((k * n + i, k * n + j, (k + 1) * n + j, (k + 1) * n + i))
            mats_idx.append(band_mats[k])
    faces.append(tuple(reversed(range(n))))
    mats_idx.append(band_mats[0])
    top = (len(levels) - 1) * n
    faces.append(tuple(top + i for i in range(n)))
    mats_idx.append(band_mats[-1])
    start = len(m.verts)
    m.verts.extend(verts)
    for face, mat in zip(faces, mats_idx):
        m.add_faces(start, [face], mat)


def course_band(m, ring, z0, z1, s_in, s_out, mat):
    """Thin proud collar course (overlaps the wall, so it is never floating)."""
    oct_lathe(m, ring, [(z0, s_in), (z0 + 0.02, s_out),
                        (z1 - 0.02, s_out), (z1, s_in)], mat)


def face_basis(ring, i, scale):
    p0, p1 = ring[i], ring[(i + 1) % len(ring)]
    mx = (p0[0] + p1[0]) * 0.5 * scale
    my = (p0[1] + p1[1]) * 0.5 * scale
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    length = math.hypot(dx, dy)
    nx, ny = dy / length, -dx / length
    if nx * mx + ny * my < 0:
        nx, ny = -nx, -ny
    tx, ty = -ny, nx
    return mx, my, nx, ny, tx, ty, length


def oriented_box(m, cx, cy, tx, ty, nx, ny, z0, z1, half_t, half_n, mat):
    lo = [(cx - tx * half_t - nx * half_n, cy - ty * half_t - ny * half_n, z0),
          (cx + tx * half_t - nx * half_n, cy + ty * half_t - ny * half_n, z0),
          (cx + tx * half_t + nx * half_n, cy + ty * half_t + ny * half_n, z0),
          (cx - tx * half_t + nx * half_n, cy - ty * half_t + ny * half_n, z0)]
    m.prism(lo, [(x, y, z1) for x, y, _ in lo], mat)


def angle_pilaster(m, ring, index, z_bottom, z_top, mat, steps=3):
    """Stepped vertical brick pilaster straddling one octagon corner."""
    p = ring[index]
    length = math.hypot(p[0], p[1])
    nx, ny = p[0] / length, p[1] / length
    tx, ty = -ny, nx
    for k in range(steps):
        za = z_bottom + (z_top - z_bottom) * k / steps
        zb = z_bottom + (z_top - z_bottom) * (k + 1) / steps
        scale = 0.994 - 0.008 * k
        cx, cy = p[0] * scale, p[1] * scale
        half = 0.30 - 0.035 * k
        half_n = 0.20
        # Centre the post on the wall corner, most of its depth embedded.
        oriented_box(m, cx - nx * 0.10, cy - ny * 0.10, tx, ty, nx, ny,
                     za, zb, half, half_n, mat)
        oriented_box(m, cx - nx * 0.10, cy - ny * 0.10, tx, ty, nx, ny,
                     zb, zb + 0.06, half + 0.04, half_n + 0.03, mat)


def pointed_outline(w, h):
    """CCW pointed-arch outline in (u, height) coordinates."""
    hw = w * 0.5
    return [(-hw, 0.0), (hw, 0.0), (hw, h * 0.72), (0.0, h), (-hw, h * 0.72)]


def face_opening(m, ring, i, scale, z0, w, h, frame_w, void_mat, frame_mat,
                 *, u0=0.0):
    """Splayed pointed-arch opening: embedded shadow void plus proud archivolt."""
    mx, my, nx, ny, tx, ty, _ = face_basis(ring, i, scale)
    mx += tx * u0
    my += ty * u0
    outline = pointed_outline(w, h)
    # Dark recessed panel, slightly embedded and extruded so it is never a bare plane.
    inner = [(mx + nx * (-0.02) + tx * u, my + ny * (-0.02) + ty * u, z0 + v)
             for u, v in outline]
    outer = [(x + nx * 0.08, y + ny * 0.08, z) for x, y, z in inner]
    m.prism(inner, outer, void_mat)
    # Dark-brick archivolt/jamb frame, sunk 0.04 m into the wall, 0.16 m proud.
    for a, b in zip(outline, outline[1:] + outline[:1]):
        ax = mx + nx * 0.06 + tx * a[0]
        ay = my + ny * 0.06 + ty * a[0]
        bx = mx + nx * 0.06 + tx * b[0]
        by = my + ny * 0.06 + ty * b[0]
        m.beam((ax, ay, z0 + a[1]), (bx, by, z0 + b[1]), frame_w, frame_mat,
               depth=frame_w)
    # Dressed sill.
    m.block(mx + nx * 0.02, my + ny * 0.02, z0 - 0.12,
            w + 2 * frame_w, 0.22, 0.16, frame_mat)


def build(m, lod):
    mats = make_materials()
    brick = mats["brick"]
    brick_light = mats["brick_light"]
    brick_dark = mats["brick_dark"]
    rubble = mats["rubble"]
    rubble_light = mats["rubble_light"]
    rubble_dark = mats["rubble_dark"]
    stone = mats["stone"]
    stone_light = mats["stone_light"]
    timber = mats["timber"]
    deck = mats["deck"]
    dark = mats["dark"]

    ring = ccw_ring(OCT_RING)

    # 1. Battered glacial-fieldstone foundation and stepped plinth courses (-10.0 .. +3.2 m)
    oct_lathe(m, ring, [(BASE, 1.07), (0.0, 1.02)], rubble_dark)
    oct_lathe(m, ring, [(0.0, 1.02), (0.55, 1.032), (0.75, 1.02)], rubble)
    oct_lathe(m, ring, [(0.75, 1.02), (1.35, 1.030), (1.55, 1.02)], rubble_light)
    oct_lathe(m, ring, [(1.55, 1.02), (2.15, 1.028), (2.35, 1.02)], rubble)
    oct_lathe(m, ring, [(2.35, 1.02), (2.95, 1.026), (3.20, 1.00)], rubble_light)

    # Glacial boulders bedded into the plinth faces (most of each block is embedded).
    if lod < 2:
        for i in range(8):
            mx, my, nx, ny, tx, ty, length = face_basis(ring, i, 1.03)
            for t, zc, w, h, light in ((-0.22, 0.62, 0.48, 0.34, True),
                                       (0.20, 0.95, 0.40, 0.28, False),
                                       (-0.10, 2.10, 0.44, 0.32, False),
                                       (0.28, 2.42, 0.36, 0.26, True)):
                cx = mx + tx * length * t - nx * 0.22
                cy = my + ty * length * t - ny * 0.22
                m.block(cx, cy, zc, w, w, h,
                        rubble_light if light else rubble_dark,
                        top=(w * 0.80, w * 0.80))

    # 2. Three-storey octagonal red-brick shaft (3.2 .. 18.8 m), laid in visible
    #    Gothic courses with kiln-varied brick tones and stone stringcourses.
    def s_at(z):
        return 1.0 - 0.032 * (z - 3.20) / 15.40

    levels = []
    z = 3.20
    while z < 18.60 - 1e-6:
        levels.append((z, s_at(z)))
        z += 0.52
    levels.append((18.60, s_at(18.60)))
    tones = []
    for k in range(len(levels) - 1):
        if k % 7 == 3:
            tones.append(brick_dark)
        elif k % 3 == 0:
            tones.append(brick_light)
        else:
            tones.append(brick)
    oct_lathe_bands(m, ring, levels, tones)
    course_band(m, ring, 8.30, 8.64, 0.990, 1.030, brick_dark)
    course_band(m, ring, 13.90, 14.24, 0.980, 1.022, brick_dark)

    # 2a. Staggered proud brick headers and dark closers give the wall real
    #     coursed relief instead of one flat brick colour.
    if lod == 0:
        for i in range(8):
            for k in range(15):
                z = 3.72 + 1.04 * k
                sc = s_at(z + .05)
                mx, my, nx, ny, tx, ty, length = face_basis(ring, i, sc)
                ts = ((-0.30, -0.02, 0.26, 0.40) if k % 2 == 0
                      else (-0.36, -0.10, 0.16, 0.34))
                for j, t in enumerate(ts):
                    cx = mx + nx * 0.005 + tx * t
                    cy = my + ny * 0.005 + ty * t
                    oriented_box(m, cx, cy, tx, ty, nx, ny, z, z + 0.11,
                                 0.115, 0.035,
                                 brick_light if (k + j) % 3 == 0 else brick_dark)
    # extra boulders and rubble bedded into the plinth apron
    if lod < 2:
        for i in range(8):
            mx, my, nx, ny, tx, ty, length = face_basis(ring, i, 1.028)
            for t, zc, w, h, light in ((-0.24, -1.15, 0.52, 0.30, True),
                                       (0.18, -1.55, 0.44, 0.26, False),
                                       (0.30, 0.28, 0.38, 0.24, True)):
                cx = mx + tx * length * t - nx * 0.16
                cy = my + ty * length * t - ny * 0.16
                m.block(cx, cy, zc, w, w, h,
                        rubble_light if light else rubble_dark,
                        top=(w * 0.82, w * 0.82))

    # 2b. Dressed stone quoins alternating down all eight corners (LOD0/1)
    if lod < 2:
        step = 1.04 if lod == 0 else 1.56
        zc = 3.55
        k = 0
        while zc < 18.30:
            sc = s_at(zc + .22)
            for i in range(8):
                p = ring[i]
                length = math.hypot(p[0], p[1])
                nx, ny = p[0] / length, p[1] / length
                tx, ty = -ny, nx
                cx = p[0] * sc - nx * 0.10
                cy = p[1] * sc - ny * 0.10
                half_t = 0.30 if k % 2 == 0 else 0.20
                oriented_box(m, cx, cy, tx, ty, nx, ny, zc, zc + 0.40,
                             half_t, 0.20,
                             stone_light if k % 2 == 0 else stone)
            zc += step
            k += 1

    # 3. Corbelled cornice, sunken machicolation/blind-arcade frieze and crenellated parapet
    course_band(m, ring, 17.55, 17.95, 0.990, 1.035, brick_dark)
    course_band(m, ring, 18.55, 18.85, 0.972, 1.055, brick_dark)
    oct_lathe(m, ring, [(18.85, 1.035), (19.20, 1.020), (19.35, 0.980)], brick_light)

    # Sunken blind-arcade frieze (two bays per face) and machicolation corbels.
    if lod < 2:
        for i in range(8):
            mx, my, nx, ny, tx, ty, length = face_basis(ring, i, 0.974)
            for k in (-1, 1):
                u = k * length * 0.22
                cx = mx + nx * 0.02 + tx * u
                cy = my + ny * 0.02 + ty * u
                outline = pointed_outline(0.58, 0.60)
                inner = [(cx + tx * a[0] - nx * 0.03, cy + ty * a[0] - ny * 0.03,
                          17.62 + a[1]) for a in outline]
                outer = [(x + nx * 0.07, y + ny * 0.07, z) for x, y, z in inner]
                m.prism(inner, outer, dark)
                for a, b in zip(outline, outline[1:] + outline[:1]):
                    m.beam((cx + tx * a[0] + nx * 0.05, cy + ty * a[0] + ny * 0.05,
                            17.62 + a[1]),
                           (cx + tx * b[0] + nx * 0.05, cy + ty * b[0] + ny * 0.05,
                            17.62 + b[1]), 0.12, brick_dark, depth=0.12)
                m.block(cx + nx * 0.04, cy + ny * 0.04, 18.18, 0.86, 0.30, 0.30,
                        brick_dark)
            for k in (-1, 1):
                u = k * length * 0.24
                oriented_box(m, mx + nx * 0.05 + tx * u, my + ny * 0.05 + ty * u,
                             tx, ty, nx, ny, 18.48, 18.82, 0.22, 0.34, brick_dark)

    # Hollow parapet rim; lower wall-walk top at 19.95 with tall merlons to 20.25.
    outer_top = scale_ring(ring, 1.020, 19.35)
    inner_top = scale_ring(ring, 0.845, 19.35)
    for i in range(8):
        j = (i + 1) % 8
        lo = [outer_top[i], outer_top[j], inner_top[j], inner_top[i]]
        m.prism([(x, y, 19.35) for x, y, _ in lo],
                [(x, y, 19.95) for x, y, _ in lo], brick)
    for i in range(8):
        mx, my, nx, ny, tx, ty, length = face_basis(ring, i, 0.9325)
        for t in (-0.23, 0.23):
            cx = mx + tx * length * t
            cy = my + ty * length * t
            oriented_box(m, cx, cy, tx, ty, nx, ny, 19.90, 20.14, 0.31, 0.60,
                         brick)
            # dressed stone coping on every merlon
            oriented_box(m, cx, cy, tx, ty, nx, ny, 20.14, 20.25, 0.36, 0.66,
                         stone_light)
            if lod == 0:
                # dark machicolation slot under the merlon
                oriented_box(m, cx, cy, tx, ty, nx, ny, 19.40, 19.86, 0.24, 0.64,
                             dark)
        if lod < 2:
            # stone corbels framing the machicolation openings
            for t in (-0.36, 0.0, 0.36):
                oriented_box(m, mx + tx * length * t, my + ty * length * t,
                             tx, ty, nx, ny, 19.55, 19.90, 0.11, 0.62,
                             brick_dark)

    # Recessed timber wall-walk deck and central watch platform (visible from above)
    oct_lathe(m, ring, [(19.30, 0.855), (19.42, 0.845)], deck)
    if lod < 2:
        course_band(m, ring, 19.28, 19.36, 0.845, 0.880, stone)
        for i in range(16):
            a0 = math.tau * i / 16
            a1 = math.tau * (i + 1) / 16
            m.beam((0.62 * math.cos(a0), 0.62 * math.sin(a0), 19.435),
                   (0.62 * math.cos(a1), 0.62 * math.sin(a1), 19.435),
                   0.07, stone, depth=0.04)
    if lod == 0:
        for i in range(16):
            a0 = math.tau * i / 16
            a1 = math.tau * (i + 0.82) / 16
            r = 0.70
            m.beam((r * math.cos(a0), r * math.sin(a0), 19.43),
                   (r * math.cos(a1), r * math.sin(a1), 19.43),
                   0.10, timber, depth=0.05)
    if lod < 2:
        m.block(0.0, 0.0, 19.42, 2.5, 2.5, 0.28, timber)
        for sx in (-1, 1):
            for sy in (-1, 1):
                m.block(sx * 1.02, sy * 1.02, 19.70, 0.16, 0.16, 0.50, timber)
        for a, b in (((-1.02, -1.02), (1.02, -1.02)), ((1.02, -1.02), (1.02, 1.02)),
                     ((1.02, 1.02), (-1.02, 1.02)), ((-1.02, 1.02), (-1.02, -1.02))):
            m.beam((a[0], a[1], 20.18), (b[0], b[1], 20.18), 0.10, timber)
        m.beam((-1.45, 0.0, 19.42), (-1.15, 0.0, 19.70), 0.45, deck, depth=0.10)

    # 4. Splayed pointed-arch windows, lancets and the two entrance portals
    if lod < 2:
        for i in range(8):
            if i not in (0, 4):
                face_opening(m, ring, i, 1.018, 4.30, 0.34, 1.35, 0.17,
                             dark, brick_dark)
            if lod == 0:
                face_opening(m, ring, i, 0.990, 9.35, 0.38, 1.72, 0.14,
                             dark, brick_dark, u0=-0.27)
                face_opening(m, ring, i, 0.990, 9.35, 0.38, 1.72, 0.14,
                             dark, brick_dark, u0=+0.27)
                mx, my, nx, ny, tx, ty, _ = face_basis(ring, i, 0.990)
                oriented_box(m, mx + nx * 0.05, my + ny * 0.05, tx, ty, nx, ny,
                             9.25, 11.20, 0.11, 0.18, brick_dark)
            else:
                face_opening(m, ring, i, 0.990, 9.35, 0.92, 1.75, 0.20,
                             dark, brick_dark)
            if not (lod == 1 and i % 2):
                face_opening(m, ring, i, 0.974, 15.20, 0.78, 2.25, 0.19,
                             dark, brick_dark)
                if lod == 0:
                    mx, my, nx, ny, tx, ty, _ = face_basis(ring, i, 0.974)
                    # dressed stone hood mould over the pointed head
                    pts2 = [(-0.52, 17.35), (-0.28, 17.82), (0.0, 17.98),
                            (0.28, 17.82), (0.52, 17.35)]
                    for a, b in zip(pts2, pts2[1:]):
                        m.beam((mx + nx * 0.12 + tx * a[0] + 0.0,
                                my + ny * 0.12 + ty * a[0], a[1]),
                               (mx + nx * 0.12 + tx * b[0],
                                my + ny * 0.12 + ty * b[0], b[1]),
                               0.16, stone_light, depth=0.16)
                    # stone sill
                    m.beam((mx + nx * 0.10 - tx * 0.58,
                            my + ny * 0.10 - ty * 0.58, 15.02),
                           (mx + nx * 0.10 + tx * 0.58,
                            my + ny * 0.10 + ty * 0.58, 15.02),
                           0.26, stone_light, depth=0.26)

        oak = timber
        for i in (0, 4):
            mx, my, nx, ny, tx, ty, _ = face_basis(ring, i, 1.018)
            face_opening(m, ring, i, 1.018, 0.30, 2.00, 3.10, 0.24,
                         dark, brick_dark)
            for side in (-1, 1):
                cx = mx + nx * 0.05 + tx * side * 0.48
                cy = my + ny * 0.05 + ty * side * 0.48
                m.block(cx, cy, 0.42, 0.92, 0.16, 2.55, oak)
                if lod == 0:
                    for zz in (0.74, 1.30, 1.86, 2.42):
                        m.block(mx + nx * 0.14 + tx * side * 0.48,
                                my + ny * 0.14 + ty * side * 0.48,
                                zz, 0.06, 0.62, 0.07, brick_dark)
                    for zz in (0.82, 1.52, 2.22):
                        for u in (-0.30, 0.30):
                            m.block(mx + nx * 0.16 + tx * (side * 0.48 + u),
                                    my + ny * 0.16 + ty * (side * 0.48 + u),
                                    zz, 0.05, 0.05, 0.06, brick_dark)
            # dressed stone hood mould over the portal
            if lod == 0:
                pts3 = [(-0.86, 3.35), (-0.52, 3.85), (0.0, 4.02),
                        (0.52, 3.85), (0.86, 3.35)]
                for a, b in zip(pts3, pts3[1:]):
                    m.beam((mx + nx * 0.12 + tx * a[0],
                            my + ny * 0.12 + ty * a[0], a[1]),
                           (mx + nx * 0.12 + tx * b[0],
                            my + ny * 0.12 + ty * b[0], b[1]),
                           0.20, stone_light, depth=0.20)
            m.block(mx + nx * 0.14, my + ny * 0.14, 0.42, 0.10, 0.16, 2.55,
                    brick_dark)
            m.block(mx + nx * 0.02, my + ny * 0.02, 0.22, 2.55, 0.72, 0.20,
                    rubble_light)


if __name__ == "__main__":
    export("vilnius-gediminas-tower", SIZE, build)
