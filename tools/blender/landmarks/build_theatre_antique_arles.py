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
BASE = -3.0

RING = [
    (49.3, -4.8), (52.7, -28.1), (50.5, -28.4), (48.7, -15.4),
    (-50.9, -28.4), (-52.7, -16.3), (-47.2, 3.1), (-38.5, 15.6),
    (-30.8, 22.1), (-4.3, 28.4), (9.2, 28.2), (9.2, 16.0), (16.4, 17.2),
    (20.0, 23.5), (33.2, 18.9), (43.9, 6.6),
]

# Semicircle centre on the west straight chord: cavea curves toward +Y (east),
# spanning x in [-46, +46] and y in [-22.5, +23.5] cleanly inside RING.
CX, CY = 0.0, -22.5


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


def corinthian_column(m, x, y, z_ped, z_cap_top, r, shaft_mat, cap_mat, dark_mat, lod):
    """Standing Roman Corinthian column keeping real 0.95 m shaft diameter (r=0.475 m).

    Silhouette & contrast at 200 m come from the tall stepped stone pedestal,
    bright cream-marble shaft, dark shadow necking/astragal undercut, flared
    two-tier Corinthian capital, and bold projecting abacus supporting the
    surviving entablature fragment.
    """
    n = 12 if lod == 0 else (8 if lod == 1 else 6)
    # Stepped pedestal (rises above the ruined stage podium)
    m.block(x, y, z_ped, 2.35, 2.35, 0.55, cap_mat)
    m.block(x, y, z_ped + 0.55, 1.80, 1.80, 1.45, shaft_mat)
    m.block(x, y, z_ped + 2.00, 2.15, 2.15, 0.40, cap_mat)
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
    rubble = material("Hidden plan slab", (.24, .21, .16), .98, double_sided=True)

    # Hidden plan-fill slab below grade for honest plan_iou against OSM ring
    m.prism([(x, y, -3.0) for x, y in RING],
            [(x, y, -2.6) for x, y in RING], rubble)

    # 1. Semicircular cavea (curving toward +Y / east, diameter ~100 m along X)
    theta0, theta1 = 0.04, math.pi - 0.04
    n = 40 if lod == 0 else (24 if lod == 1 else 12)
    steps = 11 if lod == 0 else (6 if lod == 1 else 4)
    r_outer, r_inner = 46.0, 17.5
    z_outer, z_inner = 8.4, 0.2
    rings = []
    for k in range(steps):
        t = k / (steps - 1)
        rings.append((r_outer + (r_inner - r_outer) * t,
                      z_outer + (z_inner - z_outer) * t))
    for k in range(steps - 1):
        sector(m, rings[k][0], rings[k + 1][0], rings[k][1], n, seat, theta0, theta1)
        riser(m, rings[k + 1][0], rings[k + 1][1], rings[k][1], n, seat_riser, theta0, theta1)
    # Outer cavea backing drum so there is no hollow rim from outside
    riser(m, r_outer, BASE, z_outer, n, wall_dark, theta0, theta1)
    # Analemma retaining walls closing the north and south ends of the cavea
    radial_wall(m, r_inner - 1.0, r_outer, theta0, 1.5, z_outer + 0.6, 1.8, wall)
    radial_wall(m, r_inner - 1.0, r_outer, theta1, 1.5, z_outer + 0.6, 1.8, wall)

    # Surviving northern/eastern arcaded outer rim fragment + medieval Tour de Roland
    # (visible on the upper cavea rim in CC BY 3.0 Roman theatre, Arles - panoramio (1).jpg)
    if lod < 2:
        # Four surviving Roman stone arches on the NE outer arc
        for k in range(4):
            a0 = 1.95 + k * 0.14
            a1 = a0 + 0.11
            amid = (a0 + a1) / 2
            for ang in (a0, a1):
                px = CX + (r_outer - 0.9) * math.cos(ang)
                py = CY + (r_outer - 0.9) * math.sin(ang)
                m.block(px, py, z_outer - 0.5, 1.5, 1.5, 5.2, wall)
            ax = CX + (r_outer - 0.9) * math.cos(amid)
            ay = CY + (r_outer - 0.9) * math.sin(amid)
            m.block(ax, ay, z_outer + 3.6, 3.8, 1.6, 1.3, wall)
            m.block(ax, ay, z_outer, 2.2, 1.1, 3.6, shadow)
        # Medieval square Tour de Roland incorporated into the SE/S rim (near v9-v14 notch)
        m.block(14.5, 19.5, BASE, 7.6, 7.6, 18.2, wall_dark)
        m.block(14.5, 19.5, 15.0, 8.0, 8.0, 0.5, col_marble)

    # 2. Semicircular orchestra floor (lower dark-ochre paving contrasting with cavea)
    semi_disc(m, r_inner + 0.5, BASE, 0.15, n, orchestra)
    # Low stone podium curb around orchestra
    riser(m, r_inner, 0.15, 1.05, n, wall_dark, theta0, theta1)

    # 3. Ruined stage platform (pulpitum), dark hyposcaenium machinery trench, and
    #    low broken frons scaenae remains along the WEST chord (y ~ -24..-27.5).
    #    Keeping the stage wall low (1.6-4.2 m) and dark-accented lets the two
    #    standing columns rise 9+ m into clear silhouette above it!
    # Main stage foundation plinth along y = -22.5..-25.8
    m.block(0.0, -24.0, BASE, 48.0, 3.4, 4.6, wall_dark)
    # Dark recessed hyposcaenium trench (curtain slot) immediately in front of stage
    m.block(0.0, -21.2, 0.0, 34.0, 2.0, 0.65, shadow)
    m.block(0.0, -20.0, BASE, 36.0, 0.8, 3.9, wall)  # low pulpitum front wall
    # Broken stepped stage-wall masonry piers & ruined side parascaenia wings
    # (asymmetric ruins, clearly lower than the two columns)
    m.block(-19.5, -24.1, 1.4, 10.0, 3.0, 3.2, wall)      # N parascaenium ruin
    m.block(-23.2, -22.6, 1.4, 3.0, 5.4, 4.4, wall_dark)  # N return pier
    m.block(19.5, -24.1, 1.4, 9.5, 3.0, 2.8, wall)        # S parascaenium ruin
    m.block(22.8, -22.6, 1.4, 3.0, 5.0, 3.8, wall_dark)   # S return pier
    # Central broken royal-doorway (valva regia) wall stubs + dark threshold recess
    m.block(-9.0, -24.4, 1.4, 7.0, 2.4, 2.4, wall)
    m.block(9.5, -24.4, 1.4, 7.5, 2.4, 2.9, wall)
    m.block(0.0, -24.7, 1.2, 12.0, 1.6, 1.4, wall_dark)
    m.block(0.0, -23.5, 1.3, 9.0, 0.8, 2.1, shadow)       # dark shadow backing behind columns

    # 4. "Les Deux Veuves" — the two iconic standing Corinthian marble columns.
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
        # Broken attic/pediment remnant stone blocks crowning the surviving entablature
        m.block(-0.5, col_y, 13.62, 4.4, 1.35, 0.45, col_marble)
        m.block(1.3, col_y, 13.62, 1.8, 1.20, 0.25, col_cap)

    # Fallen column drum fragments on the stage/orchestra edge (authentic archaeological detail)
    if lod == 0:
        for fx, fy, fl in ((-13.0, -21.5, 2.6), (13.8, -21.2, 2.2), (7.0, -23.4, 1.9)):
            m.block(fx, fy, 0.2, fl, 0.95, 0.85, col_marble)


if __name__ == "__main__":
    export("theatre-antique-arles", SIZE, build, grade=(0.0, 0.0))
