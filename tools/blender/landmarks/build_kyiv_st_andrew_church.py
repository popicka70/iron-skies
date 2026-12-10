"""Saint Andrew's Church, Kyiv — mid-1944 state (spec 0010, ukraine-west-1944).

Bartolomeo Francesco Rastrelli, 1747-1754 (Elizabethan/Ukrainian Baroque),
perched on St Andrew's Hill overlooking the Podil. Sits atop its monumental
two-storey turquoise Baroque stylobate and pentagonal viewing terrace (with
grand ceremonial entrance staircase from Andriivskyi Descent), rising into a
cross-in-square church with clustered Corinthian corner columns, gilded
capitals and oval cartouches, four slender corner turrets and a soaring central
dome with five dark emerald-green, gold-ribbed Baroque cupolas (~50 m above
street grade; ~57 m above the downhill Podil slope). Survived WWII intact.

OSM anchor: way/533494431 (the stylobate terrace enclosing church way/63112440)
in pinned ukraine-261204.osm.pbf (area 1,757.58 m2, envelope 51.452 x 38.997 m,
heading 23.9954 deg: +X ENE prow overlooking the Podil, -X WSW uphill,
-Y SSE facing Andriivskyi Descent; GLO-90 relief 7.36 m, 168.52..175.88 m MSL).
Uses ground_fit = "max_skirt" in landmarks.toml so z = 0 sits at the uphill
street grade (175.9 m MSL) while the two-storey stylobate walls plunge deep
down the steep Podil hillside (BASE = -14.0 m) with zero burial or floating.

Wave 43U (model-only polish): the Rastrelli emerald/turquoise stucco, warm
white trim and patinated gilt domes are capped at <= 0.43 linear RGB (turquoise
0.405, white 0.428, gilt 0.415); the ceremonial flight is broadened with stepped
white parapets, a mid landing and newel urns, the church body gains engaged
Corinthian column pairs on the transept, nave and west faces and deeply
recessed window/portal reveals with jambs, sills, hoods and keystones, and the
five-dome cluster gains open baroque lantern drums on each corner turret cupola
and on the central crown, with the 50.0 m apex and every footing datum unchanged.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_kyiv_st_andrew_church.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (51.452, 38.997)
BASE = -14.0
TERRACE_Z = 6.8   # Viewing terrace deck above uphill street grade (z = 0)

# Exact CCW stylobate polygon from way/533494431 in local metres
STYLOBATE_RING = [
    (-25.54, -18.28),
    (-11.58, -18.71),
    ( 13.80, -19.50),
    ( 25.73,  -0.01),
    ( 14.97,  19.50),
    (-25.73,  19.50),
]


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _poly_prism(m, pts, z0, z1, mat):
    m.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)


def _cyl(m, cx, cy, rb, rt, z0, z1, segs, mat, *, smooth=False):
    lo = [(cx + rb * math.cos(math.tau * i / segs),
           cy + rb * math.sin(math.tau * i / segs), z0) for i in range(segs)]
    hi = [(cx + rt * math.cos(math.tau * i / segs),
           cy + rt * math.sin(math.tau * i / segs), z1) for i in range(segs)]
    if not smooth:
        m.prism(lo, hi, mat)
        return
    st = len(m.verts)
    m.verts.extend(lo)
    m.verts.extend(hi)
    m.add_faces(st, [(i, (i + 1) % segs, segs + (i + 1) % segs, segs + i) for i in range(segs)], mat, smooth=True)
    m.add_faces(st, [tuple(reversed(range(segs))), tuple(range(segs, 2 * segs))], mat)


def _column(m, cx, cy, z0, z1, r, segs, mat_white, mat_gold):
    h = z1 - z0
    bh = min(0.65, h * 0.08)
    ch = min(0.85, h * 0.10)
    _cyl(m, cx, cy, r * 1.24, r * 1.12, z0, z0 + bh, segs, mat_white)
    _cyl(m, cx, cy, r, r * 0.88, z0 + bh, z1 - ch, segs, mat_white)
    _cyl(m, cx, cy, r * 0.94, r * 1.32, z1 - ch, z1, segs, mat_gold)


def _engaged_pair_y(m, y_face, sgn, xc, gap, z0, z1, r, segs, white, gold):
    """Pair of engaged Corinthian columns half-sunk into a +/-Y wall face."""
    for off in (-gap, gap):
        _column(m, xc + off, y_face + sgn * 0.10, z0, z1, r, segs, white, gold)


def _engaged_pair_x(m, x_face, sgn, yc, gap, z0, z1, r, segs, white, gold):
    """Pair of engaged Corinthian columns half-sunk into a +/-X wall face."""
    for off in (-gap, gap):
        _column(m, x_face + sgn * 0.10, yc + off, z0, z1, r, segs, white, gold)


def _window_y(m, y_face, sgn, xc, z0, z1, hw, white, shade, void, lod, *, hood=True):
    """Deeply recessed arched opening with jambs, sill, hood and keystone."""
    _box(m, xc - hw, xc + hw, y_face - 0.02, y_face + sgn * 0.12, z0, z1, void)
    if lod == 2:
        return
    _box(m, xc - hw - 0.17, xc - hw, y_face - 0.06, y_face + sgn * 0.20, z0, z1, white)
    _box(m, xc + hw, xc + hw + 0.17, y_face - 0.06, y_face + sgn * 0.20, z0, z1, white)
    _box(m, xc - hw - 0.21, xc + hw + 0.21, y_face - 0.06, y_face + sgn * 0.24,
         z0 - 0.16, z0, shade)
    if hood:
        _box(m, xc - hw - 0.24, xc + hw + 0.24, y_face - 0.06, y_face + sgn * 0.27,
             z1, z1 + 0.20, white)
        _box(m, xc - 0.17, xc + 0.17, y_face - 0.05, y_face + sgn * 0.31,
             z1 - 0.02, z1 + 0.34, shade)


def _window_x(m, x_face, sgn, yc, z0, z1, hw, white, shade, void, lod, *, hood=True):
    """Deeply recessed arched opening on a +/-X face."""
    _box(m, x_face - 0.02, x_face + sgn * 0.12, yc - hw, yc + hw, z0, z1, void)
    if lod == 2:
        return
    _box(m, x_face - 0.06, x_face + sgn * 0.20, yc - hw - 0.17, yc - hw, z0, z1, white)
    _box(m, x_face - 0.06, x_face + sgn * 0.20, yc + hw, yc + hw + 0.17, z0, z1, white)
    _box(m, x_face - 0.06, x_face + sgn * 0.24, yc - hw - 0.21, yc + hw + 0.21,
         z0 - 0.16, z0, shade)
    if hood:
        _box(m, x_face - 0.06, x_face + sgn * 0.27, yc - hw - 0.24, yc + hw + 0.24,
             z1, z1 + 0.20, white)
        _box(m, x_face - 0.05, x_face + sgn * 0.31, yc - 0.17, yc + 0.17,
             z1 - 0.02, z1 + 0.34, shade)


def _lathe(m, cx, cy, profile, segs, mat, *, phase=0.0, smooth=True):
    st = len(m.verts)
    for z, r in profile:
        rr = max(0.03, r)
        for i in range(segs):
            a = phase + math.tau * i / segs
            m.verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), z))
    faces = []
    for k in range(len(profile) - 1):
        r0 = k * segs
        r1 = (k + 1) * segs
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((r0 + i, r0 + j, r1 + j, r1 + i))
    m.add_faces(st, faces, mat, smooth=smooth)
    top = (len(profile) - 1) * segs
    m.add_faces(st, [tuple(reversed(range(segs))), tuple(range(top, top + segs))], mat)


def _ribbed_cupola(m, cx, cy, profile, segs, mat_green, mat_gold, lod, *, ribs=8, phase=0.0):
    _lathe(m, cx, cy, profile, segs, mat_green, phase=phase, smooth=True)
    if lod < 2:
        n_r = ribs if lod == 0 else ribs // 2
        for j in range(n_r):
            a = phase + math.tau * j / n_r
            ca, sa = math.cos(a), math.sin(a)
            pts = [(cx + (r + 0.07) * ca, cy + (r + 0.07) * sa, z) for z, r in profile]
            for p, q in zip(pts, pts[1:]):
                m.beam(p, q, 0.11, mat_gold, depth=0.10, sides=4)


def _curved_pediment_y(m, y_face, xc, hw, z0, z1, mat_white, mat_roof, mat_gold, sgn=1.0):
    n = 6
    pts = [(-hw + 2 * hw * (i / n), z0 + (z1 - z0) * math.sin(math.pi * i / n)) for i in range(n + 1)]
    for (xa, za), (xb, zb) in zip(pts, pts[1:]):
        lo = [(xc + xa, y_face - 0.35, z0), (xc + xb, y_face - 0.35, z0),
              (xc + xb, y_face + 0.35, z0), (xc + xa, y_face + 0.35, z0)]
        hi = [(xc + xa, y_face - 0.35, za), (xc + xb, y_face - 0.35, zb),
              (xc + xb, y_face + 0.35, zb), (xc + xa, y_face + 0.35, za)]
        m.prism(lo, hi, mat_white)
        m.beam((xc + xa, y_face + sgn * 0.2, za + 0.14),
               (xc + xb, y_face + sgn * 0.2, zb + 0.14), 0.24, mat_roof, depth=0.35, sides=4)
    # Central gilded Baroque cartouche medallion on pediment
    _box(m, xc - 0.9, xc + 0.9, y_face + sgn * 0.1, y_face + sgn * 0.45, z0 + 0.35, z1 - 0.15, mat_gold)


def _curved_pediment_x(m, x_face, yc, hw, z0, z1, mat_white, mat_roof, mat_gold, sgn=1.0):
    n = 6
    pts = [(-hw + 2 * hw * (i / n), z0 + (z1 - z0) * math.sin(math.pi * i / n)) for i in range(n + 1)]
    for (ya, za), (yb, zb) in zip(pts, pts[1:]):
        lo = [(x_face - 0.35, yc + ya, z0), (x_face + 0.35, yc + ya, z0),
              (x_face + 0.35, yc + yb, z0), (x_face - 0.35, yc + yb, z0)]
        hi = [(x_face - 0.35, yc + ya, za), (x_face + 0.35, yc + ya, za),
              (x_face + 0.35, yc + yb, zb), (x_face - 0.35, yc + yb, zb)]
        m.prism(lo, hi, mat_white)
        m.beam((x_face + sgn * 0.2, yc + ya, za + 0.14),
               (x_face + sgn * 0.2, yc + yb, zb + 0.14), 0.24, mat_roof, depth=0.35, sides=4)
    _box(m, x_face + sgn * 0.1, x_face + sgn * 0.45, yc - 0.9, yc + 0.9, z0 + 0.35, z1 - 0.15, mat_gold)


def _corner_turret(m, cx, cy, z_base, mat_turq, mat_white, mat_green, mat_gold, mat_void, lod):
    """Slender Rastrelli Baroque corner turret with paired columns and ribbed green-and-gold cupola."""
    c_segs = 8 if lod == 0 else 6
    # Square moulded pedestal (z_base .. z_base + 2.2)
    _box(m, cx - 2.35, cx + 2.35, cy - 2.35, cy + 2.35, z_base, z_base + 2.2, mat_white)
    # Slender Baroque shaft (z_base + 2.2 .. z_base + 9.2)
    _box(m, cx - 1.75, cx + 1.75, cy - 1.75, cy + 1.75, z_base + 2.2, z_base + 9.2, mat_turq)
    # 4 corner white columns with gilded capitals (ref_04.jpg, ref_05.jpg!)
    if lod < 2:
        for sx in (-1.0, 1.0):
            for sy in (-1.0, 1.0):
                _column(m, cx + sx * 1.85, cy + sy * 1.85, z_base + 2.2, z_base + 9.1, 0.36, c_segs, mat_white, mat_gold)
        # Tall narrow arched windows on 4 faces
        for sx in (-1.0, 1.0):
            _box(m, cx + sx * 1.70, cx + sx * 1.86, cy - 0.55, cy + 0.55, z_base + 3.4, z_base + 7.6, mat_void)
        for sy in (-1.0, 1.0):
            _box(m, cx - 0.55, cx + 0.55, cy + sy * 1.70, cy + sy * 1.86, z_base + 3.4, z_base + 7.6, mat_void)
    # Bold projecting white Baroque cornice with curved pediments (z_base + 9.1 .. 10.3)
    _box(m, cx - 2.45, cx + 2.45, cy - 2.45, cy + 2.45, z_base + 9.1, z_base + 10.1, mat_white)
    # Open baroque lantern stage: white collar, eight gilded colonnettes, dark void
    z_d = z_base + 10.1
    _cyl(m, cx, cy, 1.62, 1.55, z_d, z_d + 0.42, 8, mat_white)
    if lod < 2:
        _cyl(m, cx, cy, 1.34, 1.34, z_d + 0.16, z_d + 1.30, 8, mat_void)
        for i in range(8):
            a = math.tau * i / 8.0 + math.pi / 8.0
            _cyl(m, cx + 1.48 * math.cos(a), cy + 1.48 * math.sin(a), 0.10, 0.10,
                 z_d + 0.38, z_d + 1.34, 6, mat_gold)
    else:
        _cyl(m, cx, cy, 1.20, 1.20, z_d + 0.36, z_d + 1.34, 8, mat_gold)
    _cyl(m, cx, cy, 1.58, 1.66, z_d + 1.30, z_d + 1.58, 8, mat_white)
    z_l = z_d + 1.55
    # Smooth green & gold-ribbed bulbous Baroque cupola + spirelet + cross
    prof = [
        (z_l,       1.62),
        (z_l + 0.55, 2.06),
        (z_l + 1.25, 2.04),
        (z_l + 1.95, 1.52),
        (z_l + 2.55, 0.88),
        (z_l + 3.10, 0.42),
        (z_l + 3.55, 0.16),
    ]
    _ribbed_cupola(m, cx, cy, prof, 18 if lod == 0 else (12 if lod == 1 else 8),
                   mat_green, mat_gold, lod, ribs=8)
    # Gilded orb + cross (reaching z_base + 17.5 m -> ~39.8 m total)
    zx = z_d + 5.1
    _cyl(m, cx, cy, 0.28, 0.28, zx, zx + 0.42, 8, mat_gold)
    m.beam((cx, cy, zx + 0.3), (cx, cy, zx + 2.4), 0.10, mat_gold, sides=4)
    m.beam((cx - 0.58, cy, zx + 1.65), (cx + 0.58, cy, zx + 1.65), 0.09, mat_gold, sides=4)


def build(m, lod):
    # Authentic Rastrelli St Andrew's palette (ref_04.jpg, ref_05.jpg, ref_06.jpg):
    # Vivid-yet-weathered turquoise-mint stucco, crisp off-white Corinthian columns,
    # muted stone terrace pavement (no bright glaring apron), deep emerald-teal
    # Baroque cupolas with gilded ribs/capitals/crosses, dark cast-iron railings.
    footing = material("Hillside earth footing", (0.24, 0.23, 0.20), 0.96)
    terrace_deck = material("Weathered brick-stone terrace", (0.36, 0.33, 0.28), 0.92)
    turquoise = material("Rastrelli pale turquoise stucco", (0.235, 0.400, 0.405), 0.84)
    white = material("Rastrelli warm off-white stucco", (0.428, 0.422, 0.390), 0.80)
    green_dome = material("St Andrew emerald-teal dome", (0.055, 0.21, 0.16), 0.46, 0.26)
    roof_green = material("St Andrew green iron roof", (0.09, 0.23, 0.16), 0.62, 0.18)
    gold = material("Rastrelli patinated gilt ornament", (0.415, 0.320, 0.100), 0.44, 0.68)
    iron = material("Cast iron terrace railing", (0.10, 0.11, 0.12), 0.58, 0.45)
    void = material("Church window glazing", (0.048, 0.052, 0.055), 0.42, 0.10, double_sided=True)

    c_segs = 10 if lod == 0 else (7 if lod == 1 else 6)

    # ------------------------------------------------------------------
    # 1. TWO-STOREY BAROQUE STYLOBATE & PENTAGONAL VIEWING TERRACE
    #    Exact plan from way/533494431, plunging deep down the Podil slope (-14 m)
    # ------------------------------------------------------------------
    _poly_prism(m, STYLOBATE_RING, BASE, -7.2, footing)
    _poly_prism(m, STYLOBATE_RING, -7.2, TERRACE_Z - 0.35, turquoise)
    _poly_prism(m, STYLOBATE_RING, TERRACE_Z - 0.35, TERRACE_Z, terrace_deck)

    # White cornice belt, corner quoins, and cast-iron parapet balustrade around the terrace
    n_s = len(STYLOBATE_RING)
    for i in range(n_s):
        ax, ay = STYLOBATE_RING[i]
        bx, by = STYLOBATE_RING[(i + 1) % n_s]
        dx, dy = bx - ax, by - ay
        elen = max(1e-6, math.hypot(dx, dy))
        ux, uy = dx / elen, dy / elen
        nx, ny = uy, -ux  # outward normal of CCW polygon
        # White top cornice strip along terrace edge
        c_pts = [
            (ax - nx * 0.4, ay - ny * 0.4), (bx - nx * 0.4, by - ny * 0.4),
            (bx + nx * 0.35, by + ny * 0.35), (ax + nx * 0.35, ay + ny * 0.35),
        ]
        _poly_prism(m, c_pts, TERRACE_Z - 0.85, TERRACE_Z + 0.05, white)
        # Cast-iron balustrade railing + periodic white stone piers with dark iron urns (ref_00, ref_05)
        r_pts = [
            (ax - nx * 0.35, ay - ny * 0.35), (bx - nx * 0.35, by - ny * 0.35),
            (bx - nx * 0.10, by - ny * 0.10), (ax - nx * 0.10, ay - ny * 0.10),
        ]
        _poly_prism(m, r_pts, TERRACE_Z + 0.05, TERRACE_Z + 1.15, iron)
        if lod < 2:
            n_piers = max(2, int(elen // 8.0))
            for k in range(n_piers + 1):
                t = k / n_piers
                px, py = ax + dx * t, ay + dy * t
                _box(m, px - 0.48, px + 0.48, py - 0.48, py + 0.48, TERRACE_Z, TERRACE_Z + 1.45, white)
                if lod == 0:
                    _cyl(m, px, py, 0.26, 0.12, TERRACE_Z + 1.45, TERRACE_Z + 2.05, 6, iron)
            # Two-storey stylobate windows on the downhill Podil walls (ref_05.jpg!)
            if elen > 14.0 and (ax > -12.0 or bx > -12.0):
                n_win = max(2, int(elen // 5.5))
                for k in range(1, n_win):
                    t = k / n_win
                    wx, wy = ax + dx * t + nx * 0.06, ay + dy * t + ny * 0.06
                    hw_w = 0.82
                    wpts = [
                        (wx - ux * hw_w, wy - uy * hw_w), (wx + ux * hw_w, wy + uy * hw_w),
                        (wx + ux * hw_w + nx * 0.16, wy + uy * hw_w + ny * 0.16),
                        (wx - ux * hw_w + nx * 0.16, wy - uy * hw_w + ny * 0.16),
                    ]
                    _poly_prism(m, wpts, TERRACE_Z - 4.2, TERRACE_Z - 1.6, void)
                    _poly_prism(m, wpts, TERRACE_Z - 9.0, TERRACE_Z - 6.2, void)

    # Grand ceremonial stepped staircase descending from terrace (TERRACE_Z) to street (z = 0)
    # on the west/Andriivskyi Descent approach (-X = -25.5 side; ref_06.jpg)
    n_steps = 10 if lod == 0 else (6 if lod == 1 else 4)
    stair_hw = 5.2
    for k in range(n_steps):
        t0, t1 = k / n_steps, (k + 1) / n_steps
        sx0 = -25.6 - 7.5 * t1
        sx1 = -25.6 - 7.5 * t0
        sz = TERRACE_Z * (1.0 - t1)
        _box(m, sx0, sx1, -stair_hw, stair_hw, BASE, sz + 0.65, terrace_deck)
        if lod < 2:
            for sy in (-stair_hw - 0.28, stair_hw + 0.28):
                _box(m, sx0, sx1, sy - 0.26, sy + 0.26, sz + 0.65, sz + 1.05, white)
    if lod < 2:
        # broad mid landing with a stone kerb
        _box(m, -29.55, -27.95, -stair_hw, stair_hw, TERRACE_Z * 0.45, TERRACE_Z * 0.45 + 0.62,
             terrace_deck)
        _box(m, -29.55, -27.95, -stair_hw, stair_hw, TERRACE_Z * 0.45 + 0.62,
             TERRACE_Z * 0.45 + 0.80, white)
        # bottom newel piers and urns flanking the ceremonial flight
        for sy in (-stair_hw - 0.28, stair_hw + 0.28):
            _box(m, -33.55, -32.75, sy - 0.48, sy + 0.48, 0.0, 1.55, white)
            _cyl(m, -33.15, sy, 0.46, 0.28, 1.55, 2.05, 8, white)
            _cyl(m, -33.15, sy, 0.30, 0.18, 2.05, 2.35, 8, gold)
    # Flanking white balustrade cheeks along the staircase
    for sy in (-5.5, 5.5):
        m.beam((-25.5, sy, TERRACE_Z + 0.9), (-33.1, sy, 0.9), 0.75, white, depth=1.2, sides=4)

    # ------------------------------------------------------------------
    # 2. BAROQUE CROSS-IN-SQUARE CHURCH BODY (z = TERRACE_Z .. 22.8 m)
    #    Centred at (-0.2, -0.15) matching OSM way/63112440
    # ------------------------------------------------------------------
    cx0, cy0 = -0.2, -0.15
    z0 = TERRACE_Z
    z_eave = z0 + 15.0  # 21.8 m above street grade

    # Plinth under church walls
    _box(m, cx0 - 15.2, cx0 + 15.2, cy0 - 7.6, cy0 + 7.6, z0, z0 + 1.8, white)
    _box(m, cx0 - 8.2,  cx0 + 8.2,  cy0 - 12.7, cy0 + 12.7, z0, z0 + 1.8, white)
    # Main E-W nave + N-S transept arms (Greek cross!)
    _box(m, cx0 - 15.0, cx0 + 14.5, cy0 - 7.4, cy0 + 7.4, z0 + 1.8, z_eave, turquoise)
    _box(m, cx0 - 8.0,  cx0 + 8.0,  cy0 - 12.5, cy0 + 12.5, z0 + 1.8, z_eave, turquoise)
    # Semicircular eastern altar apse (+X = +14.5..+18.4)
    apse_segs = 10 if lod < 2 else 6
    apts = [(cx0 + 14.0, cy0 - 5.2)]
    for i in range(apse_segs + 1):
        a = -math.pi * 0.5 + math.pi * (i / apse_segs)
        apts.append((cx0 + 14.2 + 4.3 * math.cos(a), cy0 + 5.2 * math.sin(a)))
    apts.append((cx0 + 14.0, cy0 + 5.2))
    _poly_prism(m, apts, z0, z_eave - 0.6, turquoise)
    _poly_prism(m, apts, z_eave - 0.6, z_eave + 0.6, roof_green)

    # Diagonal corner piers carrying the 4 turrets & clustered triple Corinthian columns!
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            px = cx0 + sx * 10.6
            py = cy0 + sy * 10.1
            _box(m, px - 3.3, px + 3.3, py - 3.3, py + 3.3, z0, z0 + 1.8, white)
            _box(m, px - 3.1, px + 3.1, py - 3.1, py + 3.1, z0 + 1.8, z_eave, turquoise)
            _box(m, px - 3.5, px + 3.5, py - 3.5, py + 3.5, z_eave - 1.1, z_eave + 0.35, white)
            # Iconic clustered triple white Corinthian columns with gilded capitals (ref_04.jpg!)
            if lod < 2:
                for ox, oy in ((sx * 3.15, sy * 2.0), (sx * 3.15, sy * 3.25), (sx * 2.0, sy * 3.15)):
                    _column(m, px + ox, py + oy, z0 + 1.8, z_eave - 1.1, 0.54, c_segs, white, gold)

    # Bold entablature & cross-arm green metal roofs
    _box(m, cx0 - 15.4, cx0 + 14.9, cy0 - 7.8, cy0 + 7.8, z_eave - 1.1, z_eave + 0.35, white)
    _box(m, cx0 - 8.4,  cx0 + 8.4,  cy0 - 12.9, cy0 + 12.9, z_eave - 1.1, z_eave + 0.35, white)
    _box(m, cx0 - 14.8, cx0 + 14.3, cy0 - 7.2, cy0 + 7.2, z_eave + 0.35, z_eave + 1.6, roof_green)
    _box(m, cx0 - 7.8,  cx0 + 7.8,  cy0 - 12.3, cy0 + 12.3, z_eave + 0.35, z_eave + 1.6, roof_green)

    # Four curved Baroque pediments with gilded cartouches on N/S/E/W arms
    _curved_pediment_y(m, cy0 + 12.6, cx0, 7.2, z_eave + 0.2, z_eave + 3.2, white, roof_green, gold, sgn=1.0)
    _curved_pediment_y(m, cy0 - 12.6, cx0, 7.2, z_eave + 0.2, z_eave + 3.2, white, roof_green, gold, sgn=-1.0)
    _curved_pediment_x(m, cx0 - 15.1, cy0, 6.8, z_eave + 0.2, z_eave + 3.2, white, roof_green, gold, sgn=-1.0)
    _curved_pediment_x(m, cx0 + 14.6, cy0, 6.8, z_eave + 0.2, z_eave + 3.2, white, roof_green, gold, sgn=1.0)

    # Tall arched windows + upper gilded oval oculus windows on the 4 cross arms (ref_04, ref_05)
    if lod < 2:
        for sgn, yf in ((1.0, cy0 + 12.5), (-1.0, cy0 - 12.5)):
            _window_y(m, yf, sgn, cx0, z0 + 3.6, z0 + 8.6, 1.30, white, turquoise, void, lod)
            _box(m, cx0 - 1.2, cx0 + 1.2, yf - 0.05, yf + sgn * 0.25, z0 + 10.2, z0 + 12.6, gold)
            _box(m, cx0 - 0.85, cx0 + 0.85, yf - 0.02, yf + sgn * 0.30, z0 + 10.55, z0 + 12.25, void)
            for px in (-4.8, -3.5, 3.5, 4.8):
                _box(m, cx0 + px - 0.38, cx0 + px + 0.38, yf - 0.1, yf + sgn * 0.35, z0 + 1.8, z_eave - 1.1, white)
            # paired engaged Corinthian columns framing the transept front
            for px in (-7.1, -5.9, 5.9, 7.1):
                _engaged_pair_y(m, yf, sgn, cx0 + px, 0.0, z0 + 1.8, z_eave - 1.1,
                                0.34, c_segs, white, gold)
        for sgn, xf in ((-1.0, cx0 - 15.0),):
            # West main entrance portal + upper oculus
            _window_x(m, xf, sgn, cy0, z0 + 0.2, z0 + 6.2, 1.9, white, turquoise, void, lod)
            _box(m, xf - 0.25, xf + 0.05, cy0 - 1.3, cy0 + 1.3, z0 + 9.8, z0 + 12.4, gold)
            _box(m, xf - 0.30, xf + 0.02, cy0 - 0.9, cy0 + 0.9, z0 + 10.15, z0 + 12.05, void)
            for py in (-3.4, -2.2, 2.2, 3.4):
                _engaged_pair_x(m, xf, sgn, cy0 + py, 0.0, z0 + 1.8, z_eave - 1.1,
                                0.34, c_segs, white, gold)
        # engaged pairs on the long nave walls, between the framed bays
        for sgn, yf in ((1.0, cy0 + 7.4), (-1.0, cy0 - 7.4)):
            for px in (-12.6, -11.4, -7.0, -5.8, 5.8, 7.0, 11.4, 12.6):
                _engaged_pair_y(m, yf, sgn, cx0 + px, 0.0, z0 + 1.8, z_eave - 1.1,
                                0.30, c_segs, white, gold)

    # ------------------------------------------------------------------
    # 3. FOUR SLENDER CORNER TURRETS (z = 22.1..39.6 m)
    # ------------------------------------------------------------------
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            _corner_turret(m, cx0 + sx * 10.6, cy0 + sy * 10.1, z_eave + 0.3,
                           turquoise, white, green_dome, gold, void, lod)

    # ------------------------------------------------------------------
    # 4. SOARING CENTRAL BAROQUE DRUM, RIBBED GREEN-AND-GOLD DOME, CUPOLA & CROSS (23..50 m)
    # ------------------------------------------------------------------
    dr = 5.45
    z_dr0, z_dr1 = z_eave + 1.2, z_eave + 10.4   # 23.0 .. 32.2 m
    _cyl(m, cx0, cy0, dr + 0.55, dr + 0.55, z_dr0, z_dr0 + 1.3, 16, white)
    _cyl(m, cx0, cy0, dr, dr, z_dr0 + 1.3, z_dr1 - 0.9, 24 if lod == 0 else 16, turquoise, smooth=True)
    _cyl(m, cx0, cy0, dr + 0.60, dr + 0.72, z_dr1 - 0.9, z_dr1 + 0.2, 24 if lod == 0 else 16, white)

    if lod < 2:
        n_bays = 8
        for i in range(n_bays):
            a_col = math.tau * i / n_bays
            for da in (-0.11, 0.11):
                ap = a_col + da
                _column(m, cx0 + (dr + 0.32) * math.cos(ap), cy0 + (dr + 0.32) * math.sin(ap),
                        z_dr0 + 1.3, z_dr1 - 0.9, 0.36, c_segs, white, gold)
            a_win = math.tau * (i + 0.5) / n_bays
            nx, ny = math.cos(a_win), math.sin(a_win)
            tx, ty = -ny, nx
            wx, wy = cx0 + (dr + 0.04) * nx, cy0 + (dr + 0.04) * ny
            hw = 0.95
            wpts = [
                (wx - tx * hw, wy - ty * hw), (wx + tx * hw, wy + ty * hw),
                (wx + tx * hw + nx * 0.16, wy + ty * hw + ny * 0.16),
                (wx - tx * hw + nx * 0.16, wy - ty * hw + ny * 0.16),
            ]
            _poly_prism(m, wpts, z_dr0 + 2.2, z_dr1 - 1.8, void)

    # Main lush curved emerald-green Baroque dome with gilded ribs & 4 gilded oculus dormers (32.2..40.5 m)
    zd = z_dr1 + 0.15
    main_dome_prof = [
        (zd,       5.55),
        (zd + 1.1, 5.85),
        (zd + 2.5, 5.60),
        (zd + 4.1, 4.78),
        (zd + 5.7, 3.60),
        (zd + 7.2, 2.35),
        (zd + 8.3, 1.55),
    ]
    _ribbed_cupola(m, cx0, cy0, main_dome_prof, 28 if lod == 0 else (18 if lod == 1 else 12),
                   green_dome, gold, lod, ribs=12)
    # 4 ornate gilded oculus lucarne dormers on the main dome haunches (ref_05 & ref_06)
    if lod < 2:
        for i in range(4):
            a = math.tau * i / 4.0
            nx, ny = math.cos(a), math.sin(a)
            tx, ty = -ny, nx
            dx_o, dy_o = cx0 + 5.10 * nx, cy0 + 5.10 * ny
            # Slim gilded oval surround + recessed dark glazing
            for hw, d_out, za, zb, mat_o in [
                (0.95, 0.55, zd + 1.3, zd + 3.4, gold),
                (0.62, 0.62, zd + 1.65, zd + 3.05, void),
            ]:
                pts_o = [
                    (dx_o - tx * hw, dy_o - ty * hw), (dx_o + tx * hw, dy_o + ty * hw),
                    (dx_o + tx * hw + nx * d_out, dy_o + ty * hw + ny * d_out),
                    (dx_o - tx * hw + nx * d_out, dy_o - ty * hw + ny * d_out),
                ]
                _poly_prism(m, pts_o, za, zb, mat_o)

    # Slender upper pear-shaped green & gold-ribbed crown cupola + orb + cross (40.5..50.0 m)
    zu = zd + 8.2
    # open baroque lantern drum on the dome crown (eight gilded colonnettes)
    _cyl(m, cx0, cy0, 1.62, 1.54, zu, zu + 0.42, 8, gold)
    if lod < 2:
        _cyl(m, cx0, cy0, 1.28, 1.28, zu + 0.18, zu + 1.18, 8, void)
        for i in range(8):
            a = math.tau * i / 8.0 + math.pi / 8.0
            _column(m, cx0 + 1.44 * math.cos(a), cy0 + 1.44 * math.sin(a),
                    zu + 0.40, zu + 1.26, 0.11, 6, gold, gold)
    else:
        _cyl(m, cx0, cy0, 1.20, 1.20, zu + 0.36, zu + 1.34, 8, gold)
    _cyl(m, cx0, cy0, 1.56, 1.66, zu + 1.20, zu + 1.48, 8, gold)
    z_l = zu + 1.45
    upper_prof = [
        (z_l,       1.50),
        (z_l + 0.55, 2.30),
        (z_l + 1.35, 2.40),
        (z_l + 2.20, 1.85),
        (z_l + 3.05, 1.00),
        (z_l + 3.75, 0.42),
        (z_l + 4.55, 0.18),
    ]
    _ribbed_cupola(m, cx0, cy0, upper_prof, 20 if lod == 0 else (12 if lod == 1 else 8),
                   green_dome, gold, lod, ribs=8)
    zx = zu + 6.0
    _cyl(m, cx0, cy0, 0.42, 0.42, zx, zx + 0.65, 10, gold)
    m.beam((cx0, cy0, zx + 0.4), (cx0, cy0, 50.0), 0.13, gold, sides=4)
    m.beam((cx0 - 0.85, cy0, 48.8), (cx0 + 0.85, cy0, 48.8), 0.12, gold, sides=4)
    m.beam((cx0 - 0.45, cy0, 49.4), (cx0 + 0.45, cy0, 49.4), 0.09, gold, sides=4)


if __name__ == "__main__":
    export("kyiv-st-andrew-church", SIZE, build, grade=(-25.5, -18.2))
