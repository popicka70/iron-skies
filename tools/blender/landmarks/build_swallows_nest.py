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

Round 40 (wave 40A, model-only polish): multi-tone pale-buff Aurora Cliff
limestone with dark-weathered strata and a few thin vein courses; Sherwood's
white/cream Crimean limestone castle articulated with ashlar band courses,
corner quoins, battlemented merlons and machicolation corbels, slender flanking
bartizan spires with stone finials, deeply recessed pointed-arch and lancet
windows with stone tracery/mullions, the 1912 seaward balcony railing with
brackets, and steep slate-blue gabled roofs. The 1927 diagonal cliff cleft and
the unrestored (no 1968-71 concrete plate) seaward undercut are preserved.

OSM anchor: way/103635688 in the pinned Ukraine extract (137.0 m2, height=12,
oriented envelope 22.461 x 8.017 m, long edge bearing 42.20 deg: +X ENE
seaward to the round tower tip, -X WSW landward toward Cape Ai-Todor).

Cliff relief: GLO-90 averages the narrow 40 m rock spire with the surrounding
Black Sea down to 6.89 m MSL at way/103635688 (while Cape Ai-Todor 60 m inland
reads 33.0 m MSL). Following the Mont-Saint-Michel / Olavinlinna pattern, the
model includes the sheer faceted Aurora Cliff limestone crag rising 25 m above
the smoothed DEM (base at -10 m below DEM, cliff top at z=+16.0 m -> ~23 m MSL,
castle apex at z=+31.0 m -> ~37.9 m MSL) with the 1927 diagonal cliff cleft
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


def add_crenellations(m, x0, x1, y0, y1, z, h, mat, lod, *, pitch=1.35, corbel=None):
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
    if corbel is not None:
        # Pierced machicolation corbels under the outer parapet band.
        if lod == 0:
            for i in range(nx):
                xx = x0 + (i + 0.5) * w / nx
                m.block(xx, y0 - 0.18, z - 0.55, step * 0.34, 0.45, 0.65, corbel)
                m.block(xx, y1 + 0.18, z - 0.55, step * 0.34, 0.45, 0.65, corbel)
            for i in range(ny):
                yy = y0 + (i + 0.5) * d / ny
                m.block(x0 - 0.18, yy, z - 0.55, 0.45, step * 0.34, 0.65, corbel)
                m.block(x1 + 0.18, yy, z - 0.55, 0.45, step * 0.34, 0.65, corbel)


def add_lancet(m, fx, fy, nx, ny, z0, w, h, dark, trim, lod, *, lights=2):
    f = face(fx, fy, 0.0, nx, ny)
    r = w / 2.0
    pts = [(-r, z0), (r, z0), (r, z0 + h * 0.68), (0.0, z0 + h), (-r, z0 + h * 0.68)]
    # Dark glazing/void set behind a proud carved surround.
    m.add([f(px, pz, 0.20) for px, pz in pts], [tuple(range(len(pts)))], dark)
    if lod == 0:
        for a, b in zip(pts, pts[1:] + pts[:1]):
            m.beam(f(a[0], a[1], 0.22), f(b[0], b[1], 0.22), 0.48, trim)
        # Stone mullion and transom tracery.
        m.beam(f(0.0, z0, 0.38), f(0.0, z0 + h * 0.90, 0.38), 0.14, trim)
        m.beam(f(-r, z0 + h * 0.47, 0.38), f(r, z0 + h * 0.47, 0.38), 0.13, trim)
        if lights >= 3:
            for u in (-r * 0.48, r * 0.48):
                m.beam(f(u, z0, 0.38), f(u, z0 + h * 0.86, 0.38), 0.11, trim)
    elif lod == 1:
        for a, b in zip(pts, pts[1:] + pts[:1]):
            m.beam(f(a[0], a[1], 0.22), f(b[0], b[1], 0.22), 0.48, trim)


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
        (z0 + shaft_h + spire_h - 0.30, r * 0.16),
        (z0 + shaft_h + spire_h - 0.10, r * 0.10),
    ], trim, sides)
    # Stone finial orb, kept inside the original spire apex.
    section(m, x, y, [
        (z0 + shaft_h + spire_h - 0.32, r * 0.12),
        (z0 + shaft_h + spire_h - 0.14, r * 0.20),
        (z0 + shaft_h + spire_h, 0.02),
    ], stone, max(4, sides // 2))
    if lod == 0:
        for i in range(4):
            a = math.tau * i / 4
            m.block(x + math.cos(a) * r * 0.55, y + math.sin(a) * r * 0.55,
                    z0 + 0.75, 0.16, 0.16, 0.95, trim)


def _ashlar_band(m, x0, x1, y0, y1, z, mat, *, out=0.28, height=0.14):
    """Proud horizontal ashlar course around a rectangular block."""
    w, d = x1 - x0, y1 - y0
    m.block((x0 + x1) / 2, (y0 + y1) / 2, z, w + out * 2, d + out * 2, height, mat)


def _quoins(m, x0, x1, y0, y1, z0, z1, mat, lod, *, w=0.52, step=1.25):
    """Alternating dressed corner stones standing 0.22 m proud."""
    n = max(2, int((z1 - z0) / step))
    for k in range(n):
        z = z0 + k * (z1 - z0) / n
        h = (z1 - z0) / n * 0.88
        for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            cx = (x1 if sx > 0 else x0) + sx * 0.05
            cy = (y1 if sy > 0 else y0) + sy * 0.05
            m.block(cx, cy, z, w, w, h, mat, top=(w * 0.86, w * 0.86))
        if lod >= 1:
            continue


def _gable_roof(m, x0, x1, y0, y1, z, h, roof, wall, trim, lod):
    """Steep slate gable roof with overhanging eaves and a stone-coped gable end."""
    if x1 - x0 >= y1 - y0:
        ym = (y0 + y1) / 2.0
        a, b = x0 - 0.18, x1 + 0.18
        m.add([(a, y0 - 0.18, z), (b, y0 - 0.18, z),
               (b, ym, z + h), (a, ym, z + h)], [(0, 1, 2, 3)], roof)
        m.add([(b, y1 + 0.18, z), (a, y1 + 0.18, z),
               (a, ym, z + h), (b, ym, z + h)], [(0, 1, 2, 3)], roof)
        m.add([(x1, y0, z), (x1, y1, z), (x1, ym, z + h)], [(0, 1, 2)], wall)
        m.add([(x0, y1, z), (x0, y0, z), (x0, ym, z + h)], [(0, 1, 2)], wall)
        m.beam((a, ym, z + h), (b, ym, z + h), 0.18, trim)
        if lod == 0:
            for xx in (x0 + (x1 - x0) * 0.18, x1 - (x1 - x0) * 0.18):
                m.block(xx, ym, z + h * 0.66, 0.45, 0.45, h * 0.34, trim,
                        top=(0.30, 0.30))
    else:
        xm = (x0 + x1) / 2.0
        a, b = y0 - 0.18, y1 + 0.18
        m.add([(x0 - 0.18, b, z), (x0 - 0.18, a, z),
               (xm, a, z + h), (xm, b, z + h)], [(0, 1, 2, 3)], roof)
        m.add([(x1 + 0.18, a, z), (x1 + 0.18, b, z),
               (xm, b, z + h), (xm, a, z + h)], [(0, 1, 2, 3)], roof)
        m.add([(x0, y0, z), (x1, y0, z), (xm, y0, z + h)], [(0, 1, 2)], wall)
        m.add([(x1, y1, z), (x0, y1, z), (xm, y1, z + h)], [(0, 1, 2)], wall)
        m.beam((xm, a, z + h), (xm, b, z + h), 0.18, trim)


def build_aurora_cliff(m, lod, rock_light, rock, rock_mid, rock_dark, vein, fissure_mat):
    """Sheer stratified limestone crag (Aurora Cliff) with the 1927 undercut & cleft.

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

    # Assemble irregular faceted limestone rock faces in stratified pale-buff /
    # dark-weathered bands with occasional thin dark vein courses.
    band_tone = (rock_mid, rock_light, rock, rock_light, rock_mid, rock_dark, rock)
    for k in range(n_strata):
        r0, r1 = rings[k], rings[k + 1]
        tone = band_tone[k % len(band_tone)]
        for i in range(n_pts):
            j = (i + 1) % n_pts
            p0, p1, p2, p3 = r0[i], r0[j], r1[j], r1[i]
            # Diagonal dark 1927 fissure faces right beneath the seaward tower overhang
            is_cleft = (i in (4, 8) and 0.30 < (k + 0.5) / n_strata < 0.95)
            mat = fissure_mat if is_cleft else (
                vein if _h(k * 17 + i * 29) < 0.20 else
                rock_dark if _h(k * 11 + i * 37) < 0.45 else tone)
            # Triangulate each rock quad across alternating diagonals for crisp craggy facets
            if (k + i) % 2 == 0:
                m.add([p0, p1, p2, p3], [(0, 1, 2), (0, 2, 3)], mat)
            else:
                m.add([p0, p1, p3], [(0, 1, 2)], mat)
                m.add([p1, p2, p3], [(0, 1, 2)], mat)
    m.add(rings[-1], [tuple(range(n_pts))], rock_light)
    m.add(rings[0], [tuple(reversed(range(n_pts)))], rock_dark)
    # Thin proud stratification ledges at a few boundaries (inside the OSM ring).
    if lod == 0:
        for k in (2, 4, 6):
            t = k / n_strata
            z = CLIFF_BASE + (CLIFF_TOP - CLIFF_BASE) * t
            ledge_lo = [(rx * 0.94, ry * 0.94, z - 0.10) for rx, ry in top_ring]
            ledge_hi = [(rx * 1.004, ry * 1.006, z + 0.14) for rx, ry in top_ring]
            m.prism(ledge_lo, ledge_hi, rock_mid)


def build_castle(m, lod, stone, trim, roof, iron, dark, soot):
    """Leonid Sherwood's 1912 neo-Gothic folly in its weathered 1944 state."""
    z0 = CLIFF_TOP

    # 1. Landward entrance porch / foyer block: x = -11.2..-5.8, y = -2.1..+2.6, h = 4.4 m
    m.block(-8.5, 0.25, z0 - 0.8, 5.4, 4.7, 5.2, stone)
    _ashlar_band(m, -11.2, -5.8, -2.1, 2.6, z0 + 1.35, trim)
    _ashlar_band(m, -11.2, -5.8, -2.1, 2.6, z0 + 3.05, trim)
    if lod < 2:
        _quoins(m, -11.2, -5.8, -2.1, 2.6, z0, z0 + 4.4, trim, lod)
    m.block(-8.5, 0.25, z0 + 4.2, 5.7, 5.0, 0.35, trim)
    add_crenellations(m, -11.2, -5.8, -2.1, 2.6, z0 + 4.55, 0.95, trim, lod,
                      pitch=1.35, corbel=stone)
    _gable_roof(m, -10.7, -6.1, -1.85, 2.35, z0 + 4.5, 2.0, roof, stone, trim, lod)
    # Square neo-Gothic chimney stack on the landward wing (seen in ref_03/04!)
    m.block(-9.4, -1.2, z0 + 4.5, 1.15, 1.15, 3.6, stone)
    m.block(-9.4, -1.2, z0 + 8.0, 1.45, 1.45, 0.40, trim)
    if lod < 2:
        add_lancet(m, -11.2, 0.25, -1, 0, z0 + 0.5, 1.5, 2.8, dark, trim, lod,
                   lights=3)

    # 2. Central Gothic reception hall: x = -6.0..+2.0, y = -3.8..+3.8, h = 7.2 m
    m.block(-2.0, 0.0, z0 - 0.8, 8.0, 7.6, 8.0, stone)
    _ashlar_band(m, -6.0, 2.0, -3.8, 3.8, z0 + 2.2, trim)
    _ashlar_band(m, -6.0, 2.0, -3.8, 3.8, z0 + 4.4, trim)
    if lod < 2:
        _quoins(m, -6.0, 2.0, -3.8, 3.8, z0, z0 + 6.9, trim, lod)
    m.block(-2.0, 0.0, z0 + 6.9, 8.4, 8.0, 0.42, trim)
    add_crenellations(m, -6.0, 2.0, -3.8, 3.8, z0 + 7.32, 1.15, trim, lod,
                      pitch=1.45, corbel=stone)
    _gable_roof(m, -5.5, 1.5, -3.35, 3.35, z0 + 7.2, 2.25, roof, stone, trim, lod)
    # Four slender corner bartizan turrets with conical stone spires
    for bx in (-5.95, 1.95):
        for by in (-3.75, 3.75):
            add_bartizan(m, bx, by, z0 + 3.2, 4.6, 3.1, 0.46, stone, trim, lod)
    if lod < 2:
        for sy in (-1, 1):
            add_lancet(m, -2.0, sy * 3.8, 0, sy, z0 + 1.0, 2.2, 4.0, dark, trim, lod,
                       lights=3)
            add_lancet(m, -4.4, sy * 3.8, 0, sy, z0 + 1.4, 1.0, 2.6, dark, trim, lod)
            add_lancet(m, 0.4, sy * 3.8, 0, sy, z0 + 1.4, 1.0, 2.6, dark, trim, lod)
    m.block(0.8, 2.1, z0 + 7.4, 0.85, 0.85, 3.0, trim)

    # 3. Upper 2-storey chamber block behind the round tower: x = +1.9..+6.4, y = -3.0..+3.3, h = 9.4 m
    m.block(4.15, 0.15, z0 - 0.8, 4.5, 6.3, 10.2, stone)
    _ashlar_band(m, 1.9, 6.4, -3.0, 3.3, z0 + 2.6, trim)
    _ashlar_band(m, 1.9, 6.4, -3.0, 3.3, z0 + 5.6, trim)
    if lod < 2:
        _quoins(m, 1.9, 6.4, -3.0, 3.3, z0, z0 + 9.1, trim, lod)
    m.block(4.15, 0.15, z0 + 9.1, 4.85, 6.65, 0.40, trim)
    add_crenellations(m, 1.9, 6.4, -3.0, 3.3, z0 + 9.5, 1.05, trim, lod,
                      pitch=1.3, corbel=stone)
    _gable_roof(m, 2.15, 6.15, -2.7, 3.0, z0 + 9.4, 1.8, roof, stone, trim, lod)
    if lod < 2:
        # Exact outer faces: y=-3.00 (south) and y=+3.30 (north)
        for sy, fy in ((-1, -3.00), (1, 3.30)):
            add_lancet(m, 3.3, fy, 0, sy, z0 + 6.0, 0.95, 2.1, dark, trim, lod)
            add_lancet(m, 5.0, fy, 0, sy, z0 + 6.0, 0.95, 2.1, dark, trim, lod)
            add_lancet(m, 4.15, fy, 0, sy, z0 + 1.2, 1.35, 3.2, dark, trim, lod,
                       lights=3)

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
    if lod < 2:
        for zz in (z0 + 2.0, z0 + 5.0, z0 + 8.0):
            section(m, tx, ty, [(zz, tr + 0.02), (zz + 0.16, tr + 0.30)],
                    trim, sides)
    section(m, tx, ty, [(z0 + 11.4, tr * 1.05), (z0 + 11.75, tr * 1.05)], roof, sides)

    n_merl = (12, 8, 6)[lod]
    for i in range(n_merl):
        ang = math.tau * i / n_merl
        mx = tx + math.cos(ang) * (tr * 1.10)
        my = ty + math.sin(ang) * (tr * 1.10)
        m.block(mx, my, z0 + 11.8, 0.65, 0.65, 1.0, trim)
        if lod == 0:
            # Machicolation corbels under the merlons.
            m.block(mx, my, z0 + 11.15, 0.48, 0.48, 0.65, stone)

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
        # Seaward overhanging terrace brackets under the balcony.
        n_br = 12 if lod == 0 else 8
        for i in range(n_br):
            a = math.tau * i / n_br
            m.beam((tx + tr * 0.98 * math.cos(a), ty + tr * 0.98 * math.sin(a), z0 + 2.7),
                   (tx + tr * 1.26 * math.cos(a), ty + tr * 1.26 * math.sin(a), z0 + 3.62),
                   0.16, stone, sides=4)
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
            add_lancet(m, wx, wy, math.cos(a), math.sin(a), z0 + 1.0, 1.15, 2.6,
                       dark, trim, lod)
            add_lancet(m, wx, wy, math.cos(a), math.sin(a), z0 + 4.8, 1.15, 2.8,
                       dark, trim, lod)
    if lod == 0:
        # Soot-stained reveals and a broken lower lancet on the seaward face.
        for ang_deg in (-90, -25, 40):
            a = math.radians(ang_deg)
            wx, wy = tx + math.cos(a) * (tr + 0.38), ty + math.sin(a) * (tr + 0.38)
            m.block(wx, wy, z0 + 0.7, 0.30, 0.30, 3.2, soot)


def build(mesh, lod):
    # Weathered 1944 unrestored Crimean limestone & stratified Aurora Cliff palette
    stone = material("Weathered Crimean limestone", (0.57, 0.54, 0.47), 0.92)
    trim = material("Carved neo-Gothic limestone", (0.66, 0.63, 0.55), 0.88)
    roof = material("Weathered slate-blue roof", (0.115, 0.150, 0.205), 0.72,
                    metallic=0.16)
    iron = material("Weathered balcony iron", (0.105, 0.115, 0.120), 0.62, 0.45)
    dark = material("Unlit lancet openings", (0.030, 0.034, 0.040), 0.96,
                    double_sided=True)
    soot = material("Soot-stained reveal", (0.085, 0.080, 0.070), 0.96)
    rock_light = material("Aurora Cliff pale-buff limestone", (0.365, 0.320, 0.235), 0.95)
    rock = material("Aurora Cliff limestone", (0.285, 0.255, 0.190), 0.96)
    rock_mid = material("Aurora Cliff weathered mid-tone", (0.235, 0.210, 0.158), 0.96)
    rock_dark = material("Aurora Cliff dark-weathered rock", (0.170, 0.155, 0.122), 0.97)
    vein = material("Aurora Cliff dark vein", (0.095, 0.090, 0.080), 0.98)
    fissure_mat = material("1927 earthquake cleft", (0.055, 0.052, 0.047), 0.98)

    build_aurora_cliff(mesh, lod, rock_light, rock, rock_mid, rock_dark, vein,
                       fissure_mat)
    build_castle(mesh, lod, stone, trim, roof, iron, dark, soot)


if __name__ == "__main__":
    export("swallows-nest", SIZE, build, grade=(0.0, 0.0))
