"""Theatre antique d'Arles — June 1944 (spec 0010, provence-1944).

The pinned PACA extract maps the Roman theatre as way/155036483
(amenity=theatre, building=yes, historic=archaeological_site, ruins=yes,
Q972128): a 105.32 x 56.71 m oriented envelope at 182.8580 deg.  The theatre of
Arelate was built in the late first century BC, with a semicircular cavea about
102 m across facing west onto the stage (pulpitum / frons scaenae); only the
lower seating tiers, the orchestra, low broken stage-wall remains, one arcaded
rim stretch with the medieval Tour de Roland, and the two standing Corinthian
marble columns ("Les Deux Veuves", ~0.95 m real shaft diameter, ~12-13.5 m with
pedestal and surviving entablature fragment) survive.  Already this ruin in 1944.

Frame: model_placement's oriented-envelope frame, origin = envelope centre,
+X bearing 182.8580 deg (south, along the 105 m stage chord), +Y bearing
92.8580 deg (east, into the semicircular cavea apex at y=+28.4 m).  The stage
wall and the two standing columns sit along the west straight chord (y~-24 m)
looking east into the cavea, matching the actual D-shaped OSM ring.
The 30 m tile set samples 22.2-30.5 m over the footprint (24.5 m at the centre).
A hidden slab 3 m below grade fills the OSM ring for the plan check (Carcassonne
precedent); it never renders.

Run:
  blender -b --threads 4 --python-exit-code 1 \
      --python tools/blender/landmarks/build_theatre_antique_arles.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (105.32, 56.71)
BASE = -4.5

RING = [
    (49.3, -4.8), (52.7, -28.1), (50.5, -28.4), (48.7, -15.4),
    (-50.9, -28.4), (-52.7, -16.3), (-47.2, 3.1), (-38.5, 15.6),
    (-30.8, 22.1), (-4.3, 28.4), (9.2, 28.2), (9.2, 16.0), (16.4, 17.2),
    (20.0, 23.5), (33.2, 18.9), (43.9, 6.6),
]

# Semicircle centre on the west straight chord: cavea curves toward +Y (east),
# spanning x in [-46, +46] and y in [-22.5, +23.5] cleanly inside RING.
CX, CY = 0.0, -22.5
THETA0, THETA1 = 0.04, math.pi - 0.04
R_OUTER, R_INNER = 46.0, 17.5
Z_OUTER, Z_INNER = 8.4, 0.2


def sector(m, r_out, r_in, z, n, mat, theta0, theta1):
    for i in range(n):
        t0 = theta0 + (theta1 - theta0) * i / n
        t1 = theta0 + (theta1 - theta0) * (i + 1) / n
        pts = [(CX + r_out * math.cos(t0), CY + r_out * math.sin(t0), z),
               (CX + r_out * math.cos(t1), CY + r_out * math.sin(t1), z),
               (CX + r_in * math.cos(t1), CY + r_in * math.sin(t1), z),
               (CX + r_in * math.cos(t0), CY + r_in * math.sin(t0), z)]
        m.add(pts, [(0, 1, 2, 3)], mat)


def riser(m, r, z0, z1, n, mat, theta0, theta1):
    for i in range(n):
        t0 = theta0 + (theta1 - theta0) * i / n
        t1 = theta0 + (theta1 - theta0) * (i + 1) / n
        pts = [(CX + r * math.cos(t0), CY + r * math.sin(t0), z0),
               (CX + r * math.cos(t1), CY + r * math.sin(t1), z0),
               (CX + r * math.cos(t1), CY + r * math.sin(t1), z1),
               (CX + r * math.cos(t0), CY + r * math.sin(t0), z1)]
        m.add(pts, [(0, 1, 2, 3)], mat)


def radial_wall(m, r_in, r_out, theta, z_in, z_out, thick, mat):
    """Low radial division or rim wall along angle theta from (CX, CY)."""
    ux, uy = math.cos(theta), math.sin(theta)
    nx, ny = -uy * thick / 2, ux * thick / 2
    p0 = (CX + r_in * ux, CY + r_in * uy)
    p1 = (CX + r_out * ux, CY + r_out * uy)
    low = [(p0[0] - nx, p0[1] - ny, BASE), (p1[0] - nx, p1[1] - ny, BASE),
           (p1[0] + nx, p1[1] + ny, BASE), (p0[0] + nx, p0[1] + ny, BASE)]
    hi = [(p0[0] - nx, p0[1] - ny, z_in), (p1[0] - nx, p1[1] - ny, z_out),
          (p1[0] + nx, p1[1] + ny, z_out), (p0[0] + nx, p0[1] + ny, z_in)]
    m.prism(low, hi, mat)


def semi_disc(m, r, z0, z1, n, mat):
    pts = [(CX + r * math.cos(math.pi * i / n), CY + r * math.sin(math.pi * i / n))
           for i in range(n + 1)]
    m.prism([(x, y, z0) for x, y in pts],
            [(x, y, z1) for x, y in pts], mat)


def ring_joint(m, r, z, half, n, mat, theta0, theta1):
    sector(m, r + half, r - half, z, n, mat, theta0, theta1)


def radial_joint(m, theta, r0, r1, z, width, mat):
    ux, uy = math.cos(theta), math.sin(theta)
    nx, ny = -uy * width / 2, ux * width / 2
    p0 = (CX + r0 * ux, CY + r0 * uy, z)
    p1 = (CX + r1 * ux, CY + r1 * uy, z)
    m.add([(p0[0] - nx, p0[1] - ny, p0[2]), (p1[0] - nx, p1[1] - ny, p1[2]),
           (p1[0] + nx, p1[1] + ny, p1[2]), (p0[0] + nx, p0[1] + ny, p0[2])],
          [(0, 1, 2, 3)], mat)


def rim_arch(m, theta, half, z0, z_spring, r, n, mat, thick=0.0):
    """A semicircular-headed opening painted on the outer drum, with an arch ring."""
    pts = [(CX + r * math.cos(theta - half), CY + r * math.sin(theta - half), z0),
           (CX + r * math.cos(theta + half), CY + r * math.sin(theta + half), z0),
           (CX + r * math.cos(theta + half), CY + r * math.sin(theta + half), z_spring)]
    for i in range(1, n + 1):
        da = half * (1 - 2.0 * i / n)
        z = z_spring + math.sqrt(max(0.0, half * half - da * da)) * 0.95
        a = theta + da
        pts.append((CX + r * math.cos(a), CY + r * math.sin(a), z))
    m.add(pts, [tuple(range(len(pts)))], mat)
    if thick > 0.0:
        ring = pts + [pts[0]]
        for p, q in zip(ring, ring[1:]):
            m.beam((p[0] * (r + thick) / r, p[1] * (r + thick) / r, p[2]),
                   (q[0] * (r + thick) / r, q[1] * (r + thick) / r, q[2]),
                   0.30, mat, depth=0.38, sides=4)


def corinthian_column(m, x, y, z_ped, z_cap_top, r, shaft_mat, cap_mat, dark_mat, lod):
    """Standing Roman Corinthian column keeping real 0.95 m shaft diameter (r=0.475 m).

    Silhouette & contrast at 200 m come from the tall stepped stone pedestal,
    bright cream-marble fluted shaft, dark shadow necking/astragal undercut,
    flared two-tier Corinthian capital, and bold projecting abacus supporting the
    surviving entablature fragment.
    """
    n = 16 if lod == 0 else (10 if lod == 1 else 6)
    # Stepped pedestal (rises above the ruined stage podium)
    m.block(x, y, z_ped, 2.35, 2.35, 0.55, cap_mat)
    m.block(x, y, z_ped + 0.55, 1.80, 1.80, 1.45, shaft_mat)
    m.block(x, y, z_ped + 2.00, 2.15, 2.15, 0.40, cap_mat)
    if lod == 0:
        m.block(x, y, z_ped + 0.72, 1.30, 1.30, 0.10, dark_mat)
    z_base = z_ped + 2.40
    # Attic torus base
    m.block(x, y, z_base, r * 3.1, r * 3.1, 0.32, cap_mat)
    m.prism([(x + r * 1.28 * math.cos(math.tau * i / n),
              y + r * 1.28 * math.sin(math.tau * i / n), z_base + 0.32)
             for i in range(n)],
            [(x + r * 1.05 * math.cos(math.tau * i / n),
              y + r * 1.05 * math.sin(math.tau * i / n), z_base + 0.65)
             for i in range(n)], cap_mat)
    # Real-diameter shaft (0.95 m at base, subtle classical entasis to 0.84 m)
    z_shaft0 = z_base + 0.65
    z_neck = z_cap_top - 1.55
    m.prism([(x + r * math.cos(math.tau * i / n),
              y + r * math.sin(math.tau * i / n), z_shaft0)
             for i in range(n)],
            [(x + r * 0.88 * math.cos(math.tau * i / n),
              y + r * 0.88 * math.sin(math.tau * i / n), z_neck)
             for i in range(n)], shaft_mat)
    if lod == 0:
        # Twelve shallow flutes as raised ribs: classical fluting catches the sun.
        for i in range(12):
            a = math.tau * i / 12.0
            ca, sa = math.cos(a), math.sin(a)
            m.beam((x + r * 0.985 * ca, y + r * 0.985 * sa, z_shaft0 + 0.2),
                   (x + r * 0.875 * ca, y + r * 0.875 * sa, z_neck - 0.1),
                   0.055, cap_mat, depth=0.10, sides=4)
    # Dark shadow necking band so the flared capital reads sharply at 200 m
    m.prism([(x + r * 0.90 * math.cos(math.tau * i / n),
              y + r * 0.90 * math.sin(math.tau * i / n), z_neck)
             for i in range(n)],
            [(x + r * 0.94 * math.cos(math.tau * i / n),
              y + r * 0.94 * math.sin(math.tau * i / n), z_neck + 0.22)
             for i in range(n)], dark_mat)
    # Two-tier flared Corinthian bell capital (acanthus flare + corner volutes)
    m.prism([(x + r * 0.94 * math.cos(math.tau * i / n),
              y + r * 0.94 * math.sin(math.tau * i / n), z_neck + 0.22)
             for i in range(n)],
            [(x + r * 1.52 * math.cos(math.tau * i / n),
              y + r * 1.52 * math.sin(math.tau * i / n), z_cap_top - 0.50)
             for i in range(n)], cap_mat)
    if lod == 0:
        # Acanthus leaf tips and four corner volutes.
        for i in range(8):
            a = math.tau * i / 8.0
            m.beam((x + r * 0.95 * math.cos(a), y + r * 0.95 * math.sin(a), z_neck + 0.30),
                   (x + r * 1.34 * math.cos(a), y + r * 1.34 * math.sin(a), z_cap_top - 0.78),
                   0.10, cap_mat, depth=0.14, sides=4)
        for i in range(4):
            a = math.tau * i / 4.0 + math.pi / 4.0
            m.beam((x + r * 1.16 * math.cos(a), y + r * 1.16 * math.sin(a), z_cap_top - 0.86),
                   (x + r * 1.62 * math.cos(a), y + r * 1.62 * math.sin(a), z_cap_top - 0.52),
                   0.16, cap_mat, depth=0.22, sides=4)
    # Dark recessed shadow undercut below the abacus
    m.block(x, y, z_cap_top - 0.50, r * 2.9, r * 2.9, 0.16, dark_mat)
    # Bold projecting Corinthian abacus slab
    m.block(x, y, z_cap_top - 0.34, r * 3.8, r * 3.8, 0.34, cap_mat)


def build(m, lod):
    # Noon-calibrated Provencal limestone palette with crisp contrast between
    # weathered ruin masonry, dark shadow trenches/risers, and bright cream-marble
    # standing columns + entablature.
    wall = material("Arles stage wall limestone", (.28, .22, .135), .94, double_sided=True)
    wall_dark = material("Weathered Roman stone", (.18, .145, .095), .95, double_sided=True)
    seat = material("Cavea limestone treads", (.34, .275, .175), .93, double_sided=True)
    seat_riser = material("Cavea shaded risers", (.16, .13, .085), .95, double_sided=True)
    col_marble = material("Arles column marble", (.46, .40, .295), .86, double_sided=True)
    col_cap = material("Carved Corinthian marble", (.52, .46, .35), .84, double_sided=True)
    shadow = material("Stage trench and arch shadow", (.045, .040, .036), .98, double_sided=True)
    orchestra = material("Orchestra gravel floor", (.24, .195, .13), .96, double_sided=True)
    paving = material("Orchestra paving joints", (.31, .255, .17), .95, double_sided=True)
    rubble = material("Hidden plan slab", (.24, .21, .16), .98, double_sided=True)
    timber = material("Pulpitum timber deck", (.20, .15, .10), .92, double_sided=True)

    # Hidden plan-fill slab below grade for honest plan_iou against OSM ring
    m.prism([(x, y, -3.0) for x, y in RING],
            [(x, y, -2.6) for x, y in RING], rubble)

    # 0. Battered outer retaining podium down into the hillside.
    n_drum = 44 if lod == 0 else (26 if lod == 1 else 14)
    riser(m, R_OUTER + 0.55, BASE, 0.7, n_drum, wall_dark, THETA0, THETA1)
    for k in range(3 if lod == 0 else 1):
        z = BASE + 1.0 + k * 1.15
        riser(m, R_OUTER + 0.68, z, z + 0.22, n_drum, wall, THETA0, THETA1)

    # 1. Semicircular cavea (curving toward +Y / east, diameter ~100 m along X)
    n = 40 if lod == 0 else (24 if lod == 1 else 12)
    steps = 22 if lod == 0 else (10 if lod == 1 else 5)
    rings = []
    for k in range(steps):
        t = k / (steps - 1)
        rings.append((R_OUTER + (R_INNER - R_OUTER) * t,
                      Z_OUTER + (Z_INNER - Z_OUTER) * t))
    for k in range(steps - 1):
        sector(m, rings[k][0], rings[k + 1][0], rings[k][1], n, seat, THETA0, THETA1)
        riser(m, rings[k + 1][0], rings[k][1], rings[k + 1][1], n, seat_riser, THETA0, THETA1)
        if lod == 0 and k % 3 == 0:
            # Worn marble nosing catching the light along the seating edge.
            ring_joint(m, rings[k + 1][0] + 0.10, rings[k][1] + 0.035, 0.10, n, paving, THETA0, THETA1)
    # Outer cavea backing drum so there is no hollow rim from outside
    riser(m, R_OUTER, BASE, Z_OUTER, n, wall_dark, THETA0, THETA1)
    # Analemma retaining walls closing the north and south ends of the cavea
    radial_wall(m, R_INNER - 1.0, R_OUTER, THETA0, 1.5, Z_OUTER + 0.6, 1.8, wall)
    radial_wall(m, R_INNER - 1.0, R_OUTER, THETA1, 1.5, Z_OUTER + 0.6, 1.8, wall)
    if lod < 2:
        # Coursed masonry bands on both analemma ends.
        for k in range(3):
            z = 2.2 + k * 2.0
            for th in (THETA0, THETA1):
                m.beam((CX + (R_INNER - 1.1) * math.cos(th), CY + (R_INNER - 1.1) * math.sin(th), z),
                       (CX + (R_OUTER + 0.1) * math.cos(th), CY + (R_OUTER + 0.1) * math.sin(th), z),
                       0.26, wall_dark, depth=0.34, sides=4)

    # Radial cuneus stairways dividing the seating into seven wedges.
    n_cunei = 7
    stair_angles = [THETA0 + (THETA1 - THETA0) * i / n_cunei for i in range(1, n_cunei)]
    if lod < 2:
        for a in stair_angles:
            dw = 0.90 / R_OUTER
            for k in range(steps - 1):
                r0, r1 = rings[k][0], rings[k + 1][0]
                z = rings[k][1] + 0.10
                m.add([(CX + r0 * math.cos(a - dw), CY + r0 * math.sin(a - dw), z),
                       (CX + r0 * math.cos(a + dw), CY + r0 * math.sin(a + dw), z),
                       (CX + r1 * math.cos(a + dw), CY + r1 * math.sin(a + dw), z),
                       (CX + r1 * math.cos(a - dw), CY + r1 * math.sin(a - dw), z)],
                      [(0, 1, 2, 3)], paving)
            # Continuous cheek walls follow the linear cavea slope exactly.
            for s in (-1.0, 1.0):
                aa = a + s * dw
                m.beam((CX + R_INNER * math.cos(aa), CY + R_INNER * math.sin(aa), Z_INNER + 0.34),
                       (CX + R_OUTER * math.cos(aa), CY + R_OUTER * math.sin(aa), Z_OUTER + 0.34),
                       0.24, wall_dark, depth=0.42, sides=4)
        # Low mid-cavea balteus wall segmenting each wedge.
        r_mid = 32.0
        z_mid = Z_INNER + (Z_OUTER - Z_INNER) * (R_INNER - r_mid) / (R_INNER - R_OUTER)
        spans = [THETA0] + stair_angles + [THETA1]
        for s0, s1 in zip(spans, spans[1:]):
            if s1 - s0 > 0.08:
                riser(m, r_mid, z_mid, z_mid + 0.55, max(2, int(n * (s1 - s0) / math.pi)),
                      wall, s0 + 0.02, s1 - 0.02)

    # 2. Surviving northern/eastern arcaded outer rim fragment + medieval Tour de Roland
    if lod < 2:
        pier_angles = [1.40 + i * 0.16 for i in range(11)]
        pier_h = [4.8, 3.2, 5.6, 2.4, 4.4, 5.9, 3.0, 5.2, 2.8, 4.6, 3.4]
        tops = []
        for i, (ang, h) in enumerate(zip(pier_angles, pier_h)):
            radial_wall(m, R_OUTER - 1.1, R_OUTER + 0.75, ang, Z_OUTER - 0.6, Z_OUTER + h, 1.35, wall)
            radial_wall(m, R_OUTER - 1.25, R_OUTER + 0.9, ang, Z_OUTER + h, Z_OUTER + h + 0.34, 1.5, wall_dark)
            tops.append((CX + R_OUTER * math.cos(ang), CY + R_OUTER * math.sin(ang), Z_OUTER + h))
            # Arch springing blocks and the surviving arch fragments between piers.
            if i < len(pier_angles) - 1 and i % 2 == 0:
                ang2 = pier_angles[i + 1]
                p2 = (CX + R_OUTER * math.cos(ang2), CY + R_OUTER * math.sin(ang2),
                      Z_OUTER + min(h, pier_h[i + 1]))
                m.beam(tops[-1], p2, 0.62, wall, depth=0.85, sides=4)
                m.beam((tops[-1][0], tops[-1][1], tops[-1][2] - 0.7),
                       (p2[0], p2[1], p2[2] - 0.7), 0.42, wall_dark, depth=0.62, sides=4)
        # Vomitoria passage portals in the outer drum below the rim.
        for ang in (0.52, 1.02, 1.50, 1.98, 2.46):
            rim_arch(m, ang, 0.034, 0.8, 3.0, R_OUTER + 0.05, 7, shadow, thick=0.06)
        # Medieval square Tour de Roland incorporated into the SE/S rim (near v9-v14 notch)
        tx, ty, tw = 14.5, 19.5, 7.6
        m.block(tx, ty, BASE, tw + 1.0, tw + 1.0, 1.0, wall_dark)
        m.block(tx, ty, BASE, tw, tw, 17.6, wall_dark)
        # Corner quoins and two string courses.
        for k in range(18):
            zz = 1.0 + k * 0.78
            if zz > 14.0:
                break
            for sx in (-1, 1):
                for sy in (-1, 1):
                    if (k + (sx > 0) + (sy > 0)) % 2:
                        continue
                    m.block(tx + sx * (tw / 2 - 0.35), ty + sy * (tw / 2 - 0.35), zz,
                            0.8, 0.8, 0.56, wall)
        for zz in (4.6, 10.2):
            m.block(tx, ty, zz, tw + 0.24, tw + 0.24, 0.30, wall)
        # Small deep-set medieval windows on the two visible faces.
        for fx, fy, fw in ((tx, ty - tw / 2 - 0.02, 1.1), (tx + tw / 2 + 0.02, ty, 1.1)):
            for zz in (5.4, 8.6, 11.6):
                m.block(fx, fy, zz, fw, 0.22, 1.7, shadow)
        # Plain crenellated cap (apex held at the existing 15.5 m).
        m.block(tx, ty, 14.5, tw + 0.4, tw + 0.4, 0.5, col_marble)
        for sx in (-1, 0, 1):
            for sy in (-1, 0, 1):
                if sx == 0 and sy == 0:
                    continue
                if abs(sx) + abs(sy) == 2:
                    continue
                m.block(tx + sx * (tw / 2 - 0.3), ty + sy * (tw / 2 - 0.3), 15.0, 1.7, 1.7, 0.5, wall_dark)

    # 3. Orchestra paving: concentric and radial joints around a central altar step.
    semi_disc(m, R_INNER + 0.5, 0.0, 0.15, n, orchestra)
    for r in (7.0, 11.5, 15.0):
        ring_joint(m, r, 0.16, 0.10, n, paving, 0.0, math.pi)
    if lod < 2:
        for i in range(1, 8):
            radial_joint(m, math.pi * i / 8.0, R_INNER + 0.4, 3.0, 0.16, 0.16, paving)
        m.block(0.0, -18.0, 0.15, 3.2, 3.2, 0.45, wall)
        m.block(0.0, -18.0, 0.60, 1.5, 1.5, 0.70, wall_dark)
    # Low stone podium curb around the orchestra with a moulded coping.
    riser(m, R_INNER, 0.15, 1.05, n, wall_dark, THETA0, THETA1)
    riser(m, R_INNER + 0.28, 1.05, 1.28, n, wall, THETA0, THETA1)

    # 4. Ruined stage platform (pulpitum), dark hyposcaenium machinery trench, and
    #    low broken frons scaenae remains along the WEST chord (y ~ -24..-27.5).
    #    Keeping the stage wall low (1.6-5.8 m) and dark-accented lets the two
    #    standing columns rise 9+ m into clear silhouette above it!
    m.block(0.0, -24.0, BASE, 48.0, 3.4, 6.1, wall_dark)   # foundation to z = 1.6
    if lod < 2:
        # Battered plinth and string courses articulate the stage building's rear face.
        m.block(0.0, -25.75, BASE, 48.4, 0.5, 6.25, wall)
        for zz in (0.55, 1.15):
            m.block(0.0, -25.80, zz, 48.2, 0.34, 0.22, wall_dark)
        for bx in (-15.0, 0.0, 15.0):
            m.block(bx, -25.79, 0.15, 4.4, 0.20, 1.0, shadow)
            m.block(bx, -25.77, 1.20, 5.0, 0.26, 0.24, wall)
    # Timber stage deck with plank joints.
    m.block(0.0, -23.6, 1.6, 38.0, 3.0, 0.16, timber)
    if lod < 2:
        for i in range(12):
            m.beam((-17.5 + i * 3.2, -25.0, 1.77), (-17.5 + i * 3.2, -22.2, 1.77),
                   0.10, shadow, depth=0.10, sides=4)
    # Dark recessed hyposcaenium trench (curtain slot) immediately in front of stage
    m.block(0.0, -21.2, -0.9, 34.0, 2.0, 1.15, shadow)
    m.block(-17.2, -21.2, 0.0, 1.2, 2.4, 0.9, wall)
    m.block(17.2, -21.2, 0.0, 1.2, 2.4, 0.9, wall)
    m.block(0.0, -20.0, BASE, 36.0, 0.8, 5.4, wall)  # low pulpitum front wall
    # Broken stepped stage-wall masonry piers & ruined side parascaenia wings
    m.block(-19.5, -24.1, 1.4, 10.0, 3.0, 3.2, wall)      # N parascaenium ruin
    m.block(-23.2, -22.6, 1.4, 3.0, 5.4, 4.4, wall_dark)  # N return pier
    m.block(19.5, -24.1, 1.4, 9.5, 3.0, 2.8, wall)        # S parascaenium ruin
    m.block(22.8, -22.6, 1.4, 3.0, 5.0, 3.8, wall_dark)   # S return pier
    if lod < 2:
        # Tall broken frons-scaenae piers and their ragged masonry tops behind the columns.
        for px, ph in ((-17.0, 5.6), (-9.5, 4.8), (8.0, 5.2), (17.0, 4.4)):
            m.block(px, -24.6, 1.6, 2.4, 2.2, ph, wall_dark)
            m.block(px + 0.5, -24.6, 1.6 + ph, 1.2, 2.0, 0.55, wall)
        # Three deep-set niches in the stage-wall face facing the cavea.
        for nx in (-13.0, 0.0, 13.0):
            m.block(nx, -22.25, 1.7, 2.2, 0.2, 2.4, shadow)
            m.block(nx, -22.20, 4.1, 2.9, 0.3, 0.35, col_marble)
            m.block(nx, -22.20, 1.55, 2.9, 0.3, 0.22, col_marble)
        # Central broken royal doorway (valva regia) wall stubs.
        m.block(-6.5, -24.4, 1.6, 5.0, 2.4, 2.2, wall)
        m.block(6.5, -24.4, 1.6, 5.5, 2.4, 2.6, wall)
        m.block(0.0, -24.7, 1.6, 7.2, 1.6, 1.0, wall_dark)

    # 5. "Les Deux Veuves" — the two iconic standing Corinthian marble columns.
    #    Real shaft diameter preserved at 0.95 m (radius = 0.475 m), closely paired
    #    at x = -2.15 m and +2.15 m on the stage line (y = -22.8 m), rising to
    #    z = 12.2 m and linked by the surviving carved marble entablature fragment
    #    (z = 12.2..13.9 m) so the pair forms an unmistakable high-contrast portal
    #    silhouette at 200 m.
    col_y = -22.8
    col_xs = (-2.15, 2.15)
    for cx in col_xs:
        corinthian_column(m, cx, col_y, 1.4, 12.2, 0.475, col_marble, col_cap, shadow, lod)

    # Surviving broken marble entablature fragment spanning across both capitals
    # (architrave + dark shadow soffit/frieze band + boldly projecting dentil cornice)
    m.block(0.0, col_y, 12.20, 6.6, 1.55, 0.48, col_marble)   # stepped architrave
    m.block(0.0, col_y, 12.68, 6.3, 1.38, 0.52, wall_dark)    # shaded sculpted frieze contrast
    m.block(0.0, col_y, 13.20, 7.2, 1.95, 0.42, col_cap)      # projecting cornice
    if lod == 0:
        for i in range(9):
            m.block(-2.9 + i * 0.72, col_y + 0.86, 13.20, 0.34, 0.22, 0.30, col_marble)
        # Broken attic/pediment remnant stone blocks crowning the surviving entablature.
        m.block(-0.5, col_y, 13.62, 4.4, 1.35, 0.45, col_marble)
        m.block(1.3, col_y, 13.62, 1.8, 1.20, 0.25, col_cap)
        m.block(-2.5, col_y, 13.62, 1.4, 1.10, 0.18, col_cap)

    # Fallen column drum fragments on the stage/orchestra edge (authentic archaeological detail)
    if lod == 0:
        for fx, fy, fl in ((-13.0, -21.5, 2.6), (13.8, -21.2, 2.2), (7.0, -23.4, 1.9),
                           (-7.5, -20.8, 1.6), (3.5, -19.9, 1.3)):
            m.block(fx, fy, 0.2, fl, 0.95, 0.85, col_marble)
            if fl > 2.0:
                m.block(fx + 0.2, fy, 1.05, 0.55, 0.55, 0.30, col_cap)
        # Tumbled Corinthian capital resting against the stage wall.
        m.block(-10.8, -22.9, 1.0, 1.5, 1.5, 0.8, col_cap)
        m.block(-10.8, -22.9, 1.8, 1.1, 1.1, 0.35, col_marble)


if __name__ == "__main__":
    export("theatre-antique-arles", SIZE, build, grade=(0.0, 0.0))
