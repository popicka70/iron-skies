"""Poltava Round Square (Kruhla Square) & Monument of Glory — mid-June 1944 state (spec 0010 R20b followup, ukraine-west-1944).

1805–11 Classical urban ensemble laid out on an 8-radial plan (375 m across):
  - Central Korpusny Garden & 17.0 m Monument of Glory (1811, OSM way/643877564):
    stepped granite podium, cast-iron Corinthian column with bronze rings, and
    gilded bronze eagle with 3 m wingspan, standing intact in mid-1944.
  - Eight surrounding Neoclassical civic ring buildings (Petrovsky Cadet Corps
    way/116574238 with 8-column portico and dome drum, House of the Noble Assembly
    way/112049280 with 6-column portico, Civil Governor's House way/116337261,
    Vice-Governor's House way/110370951, Malorossiya Post Office way/116456877,
    Governor-General's House way/116574247, South & East Provincial Offices
    crescents way/112049285 and way/116337340).

Mid-June 1944 state: Poltava was retaken in September 1943 after Wehrmacht
scorched-earth demolition/burning; all surrounding Round Square buildings were
gutted by fire and stood as roofless, soot-stained masonry shells through mid-1944
(surveyed for post-war reconstruction under L. Vainhort 1944–59), while the
central Monument of Glory survived intact.

Anchor: way/643877564 (size_m = 13.352 x 13.543 m, heading 94.8980 deg,
H_c = 161.61 m MSL). Per-building GLO-90 elevations baked from europe-geodetic-1944.
Consulted references (strictly PD/CC BY, none embedded):
  - PD: Полтава. Монумент Слави.jpg, Poltava Cadet School XIXc.jpg, Монумент Слави 3.jpg
  - CC BY 2.0/3.0: Glory Monument Poltava (163454713).jpeg, Battle of Poltava monument 01.jpg,
    Полтавские достопримечательности - panoramio.jpg
Protected project asset (ADR-0015).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import concave_cap
from landmark_mesh import export, material

SIZE = (13.352, 13.543)

# Eight Neoclassical civic ring buildings in Glory Column local metres (+X ~ E, +Y ~ N).
# (name, dz_mean, z_min, z_max, wall_h, ring_pts)
RING_BUILDINGS = [
    ("cadet", 3.76, -0.55, 7.78, 15.5, [
        (-164.37, 136.10), (-182.95, 97.43), (-189.03, 100.33), (-204.92, 107.49),
        (-217.43, 80.83), (-200.50, 72.87), (-195.77, 70.62), (-212.97, 34.66),
        (-217.71, 36.90), (-220.79, 34.47), (-220.65, 19.34), (-220.59, 12.39),
        (-187.44, 12.78), (-183.35, 20.60), (-166.03, 56.92), (-162.24, 55.17),
        (-149.72, 82.14), (-153.23, 83.75), (-134.99, 122.02), (-131.68, 128.08),
        (-150.75, 157.54), (-170.25, 144.91), (-170.44, 139.00),
    ]),
    ("noble", -2.87, -3.59, -2.19, 11.5, [
        (165.08, -97.79), (187.06, -107.33), (192.84, -94.10), (204.50, -99.16),
        (210.73, -84.89), (199.04, -79.81), (204.79, -66.67), (182.87, -57.15),
        (177.09, -70.39), (176.30, -70.04), (173.12, -77.31), (170.06, -84.32),
        (170.83, -84.65),
    ]),
    ("post", 0.85, -0.41, 2.28, 12.0, [
        (48.88, -203.31), (69.98, -195.33), (81.88, -190.72), (102.42, -182.13),
        (107.14, -188.16), (110.49, -185.54), (119.94, -177.38), (124.88, -173.54),
        (138.69, -163.21), (123.97, -146.91), (96.84, -168.00), (79.93, -174.69),
        (60.07, -180.29), (60.85, -182.25), (43.31, -189.19), (9.90, -192.85),
        (11.80, -210.54), (49.19, -206.47),
    ]),
    ("cityhall", 0.20, -2.22, 3.50, 12.0, [
        (178.56, 175.95), (163.31, 186.00), (130.69, 138.38), (154.53, 108.09),
        (165.71, 87.88), (177.28, 62.49), (182.44, 49.16), (191.10, 11.72),
        (229.02, 12.03), (228.90, 30.49), (205.97, 30.29), (200.62, 53.44),
        (203.88, 57.47), (198.73, 70.80), (194.65, 69.22), (189.96, 79.58),
        (197.04, 85.92), (191.82, 96.87), (182.58, 95.80), (177.90, 105.74),
        (181.66, 108.06), (174.14, 120.22), (169.07, 119.61), (153.67, 139.22),
        (172.73, 167.34),
    ]),
    ("school35", -0.18, -1.38, 0.44, 11.0, [
        (-59.73, -217.11), (-45.96, -186.09), (-66.65, -178.81), (-83.53, -168.00),
        (-104.24, -160.23), (-118.01, -191.24), (-100.48, -198.97), (-95.09, -186.81),
        (-88.79, -189.59), (-101.08, -217.29), (-105.52, -219.75), (-91.14, -226.09),
        (-77.29, -194.86), (-71.95, -197.23), (-77.33, -209.34),
    ]),
    ("sobor37", 2.59, 2.17, 3.18, 12.0, [
        (-199.24, -62.69), (-191.42, -84.18), (-204.17, -88.88), (-200.74, -98.38),
        (-169.37, -86.93), (-184.50, -44.93), (-216.04, -56.45), (-212.05, -67.38),
    ]),
    ("sobor38", -0.31, -1.33, 0.24, 11.5, [
        (65.11, 198.61), (67.05, 204.31), (58.87, 207.05), (50.24, 181.58),
        (84.28, 170.16), (92.91, 195.63), (84.72, 198.38), (82.80, 192.68),
    ]),
    ("sobor40", 0.73, 0.40, 1.15, 11.5, [
        (-80.14, 190.49), (-73.39, 171.01), (-46.34, 180.42), (-53.09, 199.90),
    ]),
]


def _lathe(m, cx, cy, levels, segs, mat, *, smooth=False, phase=0.0):
    rings = [[(cx + r * math.cos(phase + math.tau * i / segs),
               cy + r * math.sin(phase + math.tau * i / segs), z)
              for i in range(segs)] for z, r in levels]
    start = len(m.verts)
    for ring in rings:
        m.verts.extend(ring)
    faces = []
    for k in range(len(rings) - 1):
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((k * segs + i, k * segs + j,
                          (k + 1) * segs + j, (k + 1) * segs + i))
    faces.append(tuple(reversed(range(segs))))
    top = (len(rings) - 1) * segs
    faces.append(tuple(top + i for i in range(segs)))
    m.add_faces(start, faces, mat, smooth=smooth)


def _oriented_block(m, cx, cy, z0, sx, sy, h, yaw_rad, mat):
    ca, sa = math.cos(yaw_rad), math.sin(yaw_rad)
    pts = [(-sx * 0.5, -sy * 0.5), (sx * 0.5, -sy * 0.5),
           (sx * 0.5, sy * 0.5), (-sx * 0.5, sy * 0.5)]
    lo = [(cx + u * ca - v * sa, cy + u * sa + v * ca, z0) for u, v in pts]
    hi = [(x, y, z0 + h) for x, y, _ in lo]
    m.prism(lo, hi, mat)


def _glory_monument(m, granite, bronze, iron, gold, gravel, lod):
    """Intact 17.0 m Monument of Glory on a tight octagonal granite plinth."""
    # Tight monument apron immediately around the stepped granite base (park lawn/paths come from terrain ortho)
    if lod < 2:
        _lathe(m, 0.0, 0.0, [(-2.0, 9.2), (0.25, 9.2)],
               16 if lod == 0 else 8, gravel)

    # Stepped granite stylobate podium (12.6 -> 8.2 m octagon/square, 0..2.6 m)
    _lathe(m, 0.0, 0.0, [(-2.0, 7.6), (0.7, 7.6)], 8, granite, phase=math.pi / 8)
    _lathe(m, 0.0, 0.0, [(0.7, 6.6), (1.4, 6.6)], 8, granite, phase=math.pi / 8)
    _lathe(m, 0.0, 0.0, [(1.4, 5.5), (2.2, 5.5)], 8, granite, phase=math.pi / 8)
    if lod == 0:
        for i in range(8):
            a = math.tau * i / 8
            m.block(5.1 * math.cos(a), 5.1 * math.sin(a), 2.2, 0.35, 0.35, 0.8, iron)

    # Square pedestal (3.4 -> 2.7 m, z=2.2..5.2) with bronze plaques
    m.block(0.0, 0.0, 2.2, 3.4, 3.4, 2.6, granite)
    m.block(0.0, 0.0, 4.8, 3.7, 3.7, 0.45, granite)
    if lod < 2:
        for dx, dy, wx, wy in ((1.72, 0, 0.14, 1.8), (-1.72, 0, 0.14, 1.8),
                               (0, 1.72, 1.8, 0.14), (0, -1.72, 1.8, 0.14)):
            m.block(dx, dy, 2.7, wx, wy, 1.6, bronze)

    # Fluted cast-iron column (5.25..14.8 m) + bronze bands + capital
    c_segs = 16 if lod == 0 else (10 if lod == 1 else 6)
    _lathe(m, 0.0, 0.0, [(5.25, 1.25), (5.75, 0.96), (14.4, 0.80)],
           c_segs, iron, smooth=(lod < 2))
    _lathe(m, 0.0, 0.0, [(14.4, 0.82), (14.95, 1.18), (15.25, 1.24)],
           c_segs, iron)
    if lod < 2:
        for bz in (8.0, 11.2, 14.2):
            _lathe(m, 0.0, 0.0, [(bz, 0.96), (bz + 0.32, 0.96)], c_segs, bronze)

    # Hemisphere orb + gilded bronze eagle (15.25..17.0 m, 3.0 m wingspan)
    _lathe(m, 0.0, 0.0, [
        (15.25, 0.55), (15.65, 0.72), (16.05, 0.55), (16.25, 0.22),
    ], 10 if lod < 2 else 6, bronze)
    # Eagle torso + raised gilded wings
    m.block(0.0, 0.0, 16.15, 0.55, 0.55, 0.85, gold)
    m.block(0.0, 0.85, 16.45, 0.22, 1.35, 0.55, gold, top=(0.14, 1.65))
    m.block(0.0, -0.85, 16.45, 0.22, 1.35, 0.55, gold, top=(0.14, 1.65))


def _burned_ring_building(m, dz, z_min, z_max, wall_h, ring, stucco, soot, rubble, dark, lod):
    """Hollow burned-out June 1944 shell extruded from the pinned OSM ring."""
    base_z = z_min - 4.0
    top_z = z_max + wall_h
    soot_z = top_z - 2.2
    n = len(ring)

    # Exterior/interior charred rubble core (recessed inside perimeter walls)
    concave_cap.prism_ring(m, ring, base_z, dz + 0.55, rubble)

    # Ensure CCW orientation for inward normal
    area2 = sum(ring[i][0] * ring[(i + 1) % n][1] - ring[(i + 1) % n][0] * ring[i][1]
                for i in range(n))
    sign = 1.0 if area2 > 0 else -1.0
    thick = 2.6

    for i in range(n):
        p0 = ring[i]
        p1 = ring[(i + 1) % n]
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        ln = math.hypot(dx, dy)
        if ln < 0.8:
            continue
        nx, ny = (-dy / ln) * sign, (dx / ln) * sign
        # Lower stucco shell
        lo = [(p0[0], p0[1], base_z), (p1[0], p1[1], base_z),
              (p1[0] + nx * thick, p1[1] + ny * thick, base_z),
              (p0[0] + nx * thick, p0[1] + ny * thick, base_z)]
        mid = [(x, y, soot_z) for x, y, _ in lo]
        m.prism(lo, mid, stucco)
        # Upper soot-darkened ragged cornice / burnt parapet band
        jag = 0.0 if (i % 2 == 0) else -0.85
        hi = [(x, y, top_z + jag) for x, y, _ in lo]
        m.prism(mid, hi, soot)

        # Dark empty burned-out window voids along major facades
        if lod < 2 and ln > 10.0:
            bay_step = 4.6 if lod == 0 else 8.0
            nbays = max(1, int((ln - 3.0) / bay_step))
            ang = math.atan2(dy, dx)
            for b in range(nbays):
                t = (b + 0.5) / nbays
                wx = p0[0] + dx * t - nx * 0.08
                wy = p0[1] + dy * t - ny * 0.08
                for fz in (dz + 1.8, dz + 6.2, dz + 10.2):
                    if fz + 2.2 < soot_z:
                        _oriented_block(m, wx, wy, fz, 1.5, 0.22, 2.2, ang, dark)


def _portico(m, cx, cy, z_base, z_deck, z_entab, yaw_rad, width, depth, ncols, stucco, soot, lod):
    """Neoclassical columned portico & gutted pediment facing the Round Square."""
    ca, sa = math.cos(yaw_rad), math.sin(yaw_rad)
    # Stylobate base
    _oriented_block(m, cx, cy, z_base, depth, width, z_deck - z_base, yaw_rad, stucco)
    # Columns along front edge
    front_u = depth * 0.36
    for i in range(ncols):
        v = -width * 0.44 + width * 0.88 * (i / max(1, ncols - 1))
        px = cx + front_u * ca - v * sa
        py = cy + front_u * sa + v * ca
        _lathe(m, px, py, [(z_deck, 0.52), (z_entab, 0.42)],
               8 if lod == 0 else 6, stucco)
    # Entablature & roofless triangular pediment frame
    _oriented_block(m, cx, cy, z_entab, depth, width + 0.6, 1.5, yaw_rad, soot)
    _oriented_block(m, cx, cy, z_entab + 1.5, depth * 0.7, width * 0.85, 2.0, yaw_rad, soot)


def build(m, lod):
    stucco = material("Weathered Neoclassical Stucco", (0.39, 0.37, 0.33), 0.92)
    soot = material("Fire-Darkened Masonry", (0.065, 0.062, 0.060), 0.96)
    rubble = material("Charred Interior Rubble", (0.09, 0.08, 0.07), 0.98)
    dark = material("Gutted Window Void", (0.025, 0.025, 0.028), 0.92)
    granite = material("Polished Grey Granite", (0.24, 0.22, 0.21), 0.86)
    iron = material("Cast Iron Column", (0.10, 0.11, 0.12), 0.48, metallic=0.68)
    bronze = material("Aged Bronze", (0.22, 0.19, 0.11), 0.44, metallic=0.72)
    gold = material("Gilded Bronze Eagle", (0.76, 0.57, 0.16), 0.28, metallic=0.88)
    gravel = material("Granite Plaza Apron", (0.28, 0.26, 0.22), 0.96)

    _glory_monument(m, granite, bronze, iron, gold, gravel, lod)

    for _, dz, z_min, z_max, wall_h, ring in RING_BUILDINGS:
        _burned_ring_building(m, dz, z_min, z_max, wall_h, ring, stucco, soot, rubble, dark, lod)

    # Cadet Corps 8-column Corinthian portico + burnt-out iron dome frame
    _portico(m, -155.0, 68.2, -4.5, 5.2, 20.0, math.atan2(-68.2, 155.0), 28.0, 6.5, 8, stucco, soot, lod)
    _lathe(m, -173.0, 77.0, [(23.0, 8.5), (26.2, 8.5)], 12 if lod < 2 else 8, soot)
    if lod < 2:
        # Exposed burnt iron dome ribs (open shell)
        for i in range(8):
            a = math.tau * i / 8
            m.beam((-173.0 + 7.8 * math.cos(a), 77.0 + 7.8 * math.sin(a), 26.2),
                   (-173.0 + 0.6 * math.cos(a), 77.0 + 0.6 * math.sin(a), 30.8),
                   0.45, iron)

    # Noble Assembly 6-column portico facing NW toward Glory Column
    _portico(m, 171.8, -77.6, -7.6, -2.0, 7.2, math.atan2(77.6, -171.8), 16.0, 5.2, 6, stucco, soot, lod)


if __name__ == "__main__":
    export("poltava-round-square", SIZE, build, grade=(0.0, 0.0))
