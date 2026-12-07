"""Swallow's Nest (Lastochkino gnezdo), Gaspra, Crimea — 1944 unrestored state (spec 0010 R30a).

Leonid Sherwood, 1911-1912 neo-Gothic decorative castle (20 x 10 x 12 m)
perched on the 40 m Aurora Cliff (Cape Ai-Todor) above the Black Sea.

1944 state decision (post-1927 earthquake, pre-1968-71 restoration):
- The 11-12 September 1927 Crimean earthquake cracked Aurora Cliff diagonally
  and sheared off the outer seaward garden/observation terrace into the sea,
  leaving the castle hanging precariously over the cracked limestone precipice
  and closed as structurally unsafe until 1968-71.
- Therefore the post-war (1968-71) cantilevered reinforced-concrete slab
  underneath the tower and the restored outer observation balcony balustrade
  are NOT modelled. The castle sits directly on raw, jagged, diagonally
  cracked limestone rock with the seaward overhang sheared away beneath the
  round tower, weathered uncleaned limestone, and unlit dark lancet openings.
- The 1912 Sherwood crenellated massing (entrance block, main hall with
  bartizan turrets, upper chamber block, and machicolated round seaward tower)
  is retained in weathered tone; the post-1968 modern flags/vanes and tourist
  aprons are omitted.

OSM anchor: way/103635688 in the pinned Ukraine extract (137.0 m2, height=12,
oriented envelope 22.461 x 8.017 m, long edge bearing 42.20 deg: +X ENE
seaward to the round tower tip, -X WSW landward toward Cape Ai-Todor).

Cliff relief: GLO-90 averages the narrow 40 m rock spire with the surrounding
Black Sea down to 6.89 m MSL at way/103635688 (while Cape Ai-Todor 60 m inland
reads 33.0 m MSL). Following the Mont-Saint-Michel / Olavinlinna pattern, the
model includes the sheer faceted Aurora Cliff limestone crag rising 25 m above
the smoothed DEM (base at -12 m below DEM, cliff top at z=+25.0 m -> ~32 m MSL,
castle apex at z=+40.0 m -> ~46.9 m MSL) with the 1927 diagonal cliff cleft
indented directly into the rock mesh under the seaward round tower.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gothic import face
from landmark_mesh import export, material
from masonry import section

SIZE = (22.461, 8.017)
CLIFF_BASE = -10.0   # plunged deep into the smoothed DEM / sea below
CLIFF_TOP = 16.0     # top of Aurora Cliff (~23 m MSL over 6.9 m GLO-90 cell; natural cliff:castle ratio)


def _h(i):
    v = math.sin(i * 12.9898 + 78.233) * 43758.5453
    return v - math.floor(v)


def add_crenellations(m, x0, x1, y0, y1, z, h, mat, lod, *, pitch=1.35):
    t = 0.34
    w, d = x1 - x0, y1 - y0
    xm, ym = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    m.block(xm, y0 + t / 2, z, w, t, h * 0.48, mat)
    m.block(xm, y1 - t / 2, z, w, t, h * 0.48, mat)
    m.block(x0 + t / 2, ym, z, t, d, h * 0.48, mat)
    m.block(x1 - t / 2, ym, z, t, d, h * 0.48, mat)
    if lod == 2:
        return
    step = pitch if lod == 0 else pitch * 1.6
    nx = max(2, int(w / step))
    for i in range(nx):
        xx = x0 + (i + 0.5) * w / nx
        for yy in (y0 + t / 2, y1 - t / 2):
            m.block(xx, yy, z + h * 0.48, step * 0.48, t * 1.05, h * 0.52, mat)
    ny = max(2, int(d / step))
    for i in range(ny):
        yy = y0 + (i + 0.5) * d / ny
        for xx in (x0 + t / 2, x1 - t / 2):
            m.block(xx, yy, z + h * 0.48, t * 1.05, step * 0.48, h * 0.52, mat)


def add_lancet(m, fx, fy, nx, ny, z0, w, h, dark, trim, lod):
    f = face(fx, fy, 0.0, nx, ny)
    r = w / 2.0
    pts = [(-r, z0), (r, z0), (r, z0 + h * 0.68), (0.0, z0 + h), (-r, z0 + h * 0.68)]
    m.add([f(px, pz, 0.06) for px, pz in pts], [tuple(range(len(pts)))], dark)
    if lod == 0:
        for a, b in zip(pts, pts[1:] + pts[:1]):
            m.beam(f(a[0], a[1], 0.12), f(b[0], b[1], 0.12), 0.10, trim)


def add_bartizan(m, x, y, z0, shaft_h, spire_h, r, stone, trim, lod):
    """Corbelled neo-Gothic corner bartizan turret with conical stone spire (ref_00.jpg)."""
    sides = (10, 6, 4)[lod]
    section(m, x, y, [
        (z0, 0.08),
        (z0 + 1.1, r),
        (z0 + shaft_h, r),
        (z0 + shaft_h + 0.25, r * 1.18),
        (z0 + shaft_h + 0.55, r * 1.18),
        (z0 + shaft_h + 0.60, r * 0.85),
        (z0 + shaft_h + spire_h, 0.05),
    ], trim, sides)


def build_aurora_cliff(m, lod, rock, rock_dark, fissure_mat):
    """Sheer faceted limestone crag (Aurora Cliff) with 1927 earthquake undercut & cleft.

    Follows the exact way/103635688 promontory ring tightly (no post-war 1968-71
    concrete plate; no floating geometry). The seaward tip under the round tower
    (x > 6.5) is sheared inward with a recessed dark diagonal rock cleft.
    """
    top_ring = [
        (-11.1, -2.1), (-5.8, -2.0), (-5.7, -3.9), (2.0, -3.6),
        (6.0, -2.9), (8.2, -3.6), (10.0, -2.1), (9.9, -0.4),
        (8.6, 1.3), (6.5, 1.5), (6.4, 3.3), (1.7, 3.9),
        (-5.9, 3.5), (-5.9, 2.7), (-11.1, 2.6),
    ]
    n_pts = len(top_ring)
    n_strata = (7, 4, 2)[lod]
    rings = []
    for k in range(n_strata + 1):
        t = k / n_strata
        z = CLIFF_BASE + (CLIFF_TOP - CLIFF_BASE) * t
        ring = []
        for i, (rx, ry) in enumerate(top_ring):
            # Subtle craggy inward jitter (never expands past the OSM footprint!)
            jx = 0.0 if k == n_strata else (_h(k * 31 + i * 7) - 0.65) * 0.9
            jy = 0.0 if k == n_strata else (_h(k * 19 + i * 13) - 0.5) * 0.55
            # 1927 earthquake undercut directly beneath the seaward round tower
            undercut = 0.0
            if rx > 6.0 and 0.42 < t < 0.96:
                undercut = -1.8 * math.sin(math.pi * (t - 0.42) / 0.54)
            # Carved-in diagonal 1927 cleft along the seaward flanks (vertices 4, 5 and 8, 9)
            cleft_in = 0.0
            if i in (4, 9) and 0.35 < t < 0.95:
                cleft_in = 0.85 * math.sin(math.pi * (t - 0.35) / 0.60)
            px = rx + jx + undercut
            py = ry + jy - math.copysign(cleft_in, ry) if ry != 0 else ry + jy
            ring.append((px, py, z))
        rings.append(ring)

    # Assemble irregular faceted limestone rock faces (NO zebra banding!)
    for k in range(n_strata):
        r0, r1 = rings[k], rings[k + 1]
        for i in range(n_pts):
            j = (i + 1) % n_pts
            p0, p1, p2, p3 = r0[i], r0[j], r1[j], r1[i]
            # Diagonal dark 1927 fissure faces right beneath the seaward tower overhang
            is_cleft = (i in (4, 8) and 0.30 < (k + 0.5) / n_strata < 0.95)
            mat = fissure_mat if is_cleft else (rock_dark if _h(k * 17 + i * 29) < 0.35 else rock)
            # Triangulate each rock quad across alternating diagonals for crisp craggy facets
            if (k + i) % 2 == 0:
                m.add([p0, p1, p2, p3], [(0, 1, 2), (0, 2, 3)], mat)
            else:
                m.add([p0, p1, p2, p3], [(0, 1, 3), (1, 2, 3)], mat)
    m.add(rings[-1], [tuple(range(n_pts))], rock)
    m.add(rings[0], [tuple(reversed(range(n_pts)))], rock_dark)


def build_castle(m, lod, stone, trim, roof, iron, dark):
    """Leonid Sherwood's 1912 neo-Gothic folly in its weathered 1944 state."""
    z0 = CLIFF_TOP

    # 1. Landward entrance porch / foyer block: x = -11.2..-5.8, y = -2.1..+2.6, h = 4.4 m
    m.block(-8.5, 0.25, z0 - 0.8, 5.4, 4.7, 5.2, stone)
    m.block(-8.5, 0.25, z0 + 4.2, 5.7, 5.0, 0.35, trim)
    add_crenellations(m, -11.2, -5.8, -2.1, 2.6, z0 + 4.55, 0.95, trim, lod, pitch=1.35)
    m.block(-8.5, 0.25, z0 + 4.5, 4.9, 4.2, 0.25, roof)
    # Square neo-Gothic chimney stack on the landward wing (seen in ref_03/04!)
    m.block(-9.4, -1.2, z0 + 4.5, 1.15, 1.15, 3.6, stone)
    m.block(-9.4, -1.2, z0 + 8.0, 1.45, 1.45, 0.40, trim)
    if lod < 2:
        add_lancet(m, -11.2, 0.25, -1, 0, z0 + 0.5, 1.5, 2.8, dark, trim, lod)

    # 2. Central Gothic reception hall: x = -6.0..+2.0, y = -3.8..+3.8, h = 7.2 m
    m.block(-2.0, 0.0, z0 - 0.8, 8.0, 7.6, 8.0, stone)
    m.block(-2.0, 0.0, z0 + 6.9, 8.4, 8.0, 0.42, trim)
    add_crenellations(m, -6.0, 2.0, -3.8, 3.8, z0 + 7.32, 1.15, trim, lod, pitch=1.45)
    m.block(-2.0, 0.0, z0 + 7.25, 7.2, 6.8, 0.65, roof, top=(6.0, 5.6))
    # Four slender corner bartizan turrets with conical stone spires
    for bx in (-5.95, 1.95):
        for by in (-3.75, 3.75):
            add_bartizan(m, bx, by, z0 + 3.2, 4.6, 3.1, 0.46, stone, trim, lod)
    if lod < 2:
        for sy in (-1, 1):
            add_lancet(m, -2.0, sy * 3.8, 0, sy, z0 + 1.0, 2.2, 4.0, dark, trim, lod)
            add_lancet(m, -4.4, sy * 3.8, 0, sy, z0 + 1.4, 1.0, 2.6, dark, trim, lod)
            add_lancet(m, 0.4, sy * 3.8, 0, sy, z0 + 1.4, 1.0, 2.6, dark, trim, lod)
    m.block(0.8, 2.1, z0 + 7.4, 0.85, 0.85, 3.0, trim)

    # 3. Upper 2-storey chamber block behind the round tower: x = +1.9..+6.4, y = -3.0..+3.3, h = 9.4 m
    m.block(4.15, 0.15, z0 - 0.8, 4.5, 6.3, 10.2, stone)
    m.block(4.15, 0.15, z0 + 9.1, 4.85, 6.65, 0.40, trim)
    add_crenellations(m, 1.9, 6.4, -3.0, 3.3, z0 + 9.5, 1.05, trim, lod, pitch=1.3)
    m.block(4.15, 0.15, z0 + 9.45, 3.9, 5.7, 0.45, roof)
    if lod < 2:
        # Exact outer faces: y=-3.00 (south) and y=+3.30 (north)
        for sy, fy in ((-1, -3.00), (1, 3.30)):
            add_lancet(m, 3.3, fy, 0, sy, z0 + 6.0, 0.95, 2.1, dark, trim, lod)
            add_lancet(m, 5.0, fy, 0, sy, z0 + 6.0, 0.95, 2.1, dark, trim, lod)
            add_lancet(m, 4.15, fy, 0, sy, z0 + 1.2, 1.35, 3.2, dark, trim, lod)

    # 4. Iconic Seaward Round Tower / Donjon perched over the 1927 cracked cliff edge!
    tx, ty, tr = 8.3, -1.1, 2.80
    sides = (20, 12, 8)[lod]
    section(m, tx, ty, [
        (z0 - 1.2, tr),
        (z0 + 8.6, tr),
        (z0 + 9.3, tr * 1.14),
        (z0 + 11.4, tr * 1.16),
        (z0 + 11.8, tr * 1.22),
    ], stone, sides)
    section(m, tx, ty, [(z0 + 11.4, tr * 1.05), (z0 + 11.75, tr * 1.05)], roof, sides)

    n_merl = (12, 8, 6)[lod]
    for i in range(n_merl):
        ang = math.tau * i / n_merl
        mx = tx + math.cos(ang) * (tr * 1.10)
        my = ty + math.sin(ang) * (tr * 1.10)
        m.block(mx, my, z0 + 11.8, 0.65, 0.65, 1.0, trim)

    for i in range(4):
        ang = math.pi / 4.0 + math.tau * i / 4.0
        px = tx + math.cos(ang) * (tr * 1.14)
        py = ty + math.sin(ang) * (tr * 1.14)
        add_bartizan(m, px, py, z0 + 8.6, 3.6, 2.8, 0.40, stone, trim, lod)

    # Original 1912 cantilevered mid-tower ring balcony (lower 1968-71 concrete slab OMITTED)
    section(m, tx, ty, [
        (z0 + 3.6, tr * 1.02),
        (z0 + 4.2, tr * 1.32),
        (z0 + 4.5, tr * 1.32),
    ], trim, sides)
    if lod < 2:
        n_bal = 16 if lod == 0 else 8
        for i in range(n_bal):
            a0 = math.tau * i / n_bal
            a1 = math.tau * (i + 1) / n_bal
            r_b = tr * 1.28
            m.beam((tx + r_b * math.cos(a0), ty + r_b * math.sin(a0), z0 + 5.35),
                   (tx + r_b * math.cos(a1), ty + r_b * math.sin(a1), z0 + 5.35),
                   0.07, iron, sides=4)
            if i % 2 == 0:
                m.beam((tx + r_b * math.cos(a0), ty + r_b * math.sin(a0), z0 + 4.5),
                       (tx + r_b * math.cos(a0), ty + r_b * math.sin(a0), z0 + 5.35),
                       0.06, iron, sides=4)
        for ang_deg in (-90, -25, 40):
            a = math.radians(ang_deg)
            wx, wy = tx + math.cos(a) * (tr + 0.04), ty + math.sin(a) * (tr + 0.04)
            add_lancet(m, wx, wy, math.cos(a), math.sin(a), z0 + 1.0, 1.15, 2.6, dark, trim, lod)
            add_lancet(m, wx, wy, math.cos(a), math.sin(a), z0 + 4.8, 1.15, 2.8, dark, trim, lod)


def build(mesh, lod):
    # Weathered 1944 unrestored Crimean limestone & craggy Aurora Cliff palette
    stone = material("Weathered Crimean limestone", (0.56, 0.53, 0.47), 0.92)
    trim = material("Carved neo-Gothic limestone", (0.63, 0.60, 0.54), 0.88)
    roof = material("Weathered castle deck", (0.28, 0.30, 0.27), 0.90)
    iron = material("Weathered balcony iron", (0.16, 0.17, 0.16), 0.62, 0.45)
    dark = material("Unlit lancet openings", (0.04, 0.045, 0.05), 0.96, double_sided=True)
    rock = material("Aurora Cliff limestone", (0.29, 0.27, 0.22), 0.96)
    rock_dark = material("Aurora Cliff weathered rock", (0.20, 0.19, 0.15), 0.97)
    fissure_mat = material("1927 earthquake cleft", (0.09, 0.085, 0.075), 0.98)

    build_aurora_cliff(mesh, lod, rock, rock_dark, fissure_mat)
    build_castle(mesh, lod, stone, trim, roof, iron, dark)


if __name__ == "__main__":
    export("swallows-nest", SIZE, build, grade=(0.0, 0.0))
