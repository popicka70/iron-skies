"""St Mark's Church (Crkva sv. Marka), Zagreb — mid-1944 state (spec 0010, yugoslavia-nw-1944).

13th-15th century Gothic three-nave hall church in Zagreb's Upper Town (Gornji
Grad), restored 1876-1882 by Friedrich von Schmidt and Hermann Bollé with its
iconic steep polychromatic glazed ceramic tile roof (geometric red-white-blue
checkerboard pattern and two bold coloured coat-of-arms colour patches — kept
strictly as coloured tile patterns with no regime emblems) and 1725/1841 NE
Baroque bell tower topped by a dark patinated copper onion-and-lantern spire.
Published dimensions: ~35 m body length (~41.2 m overall incl. apse/buttresses),
~16-20 m hall width, bell tower apex ~44.5 m.

Mid-1944 state: standing intact on St Mark's Square in Zagreb's Upper Town; plain
architectural exterior with no flags, banners or regime insignia.

OSM anchor: way/734790615 in croatia-261204.osm.pbf (899.9 m2, oriented envelope
41.212 x 29.241 m, long edge bearing 81.8564 deg; +X ENE toward the polygonal
choir apse, -X WSW west facade, +Y NNW NE bell tower way/1583849504, -Y SSE
south Gothic portal). Height source: europe-30m-tiles-1944 (centre 163.52 m MSL,
ring 162.46..165.18 m, 2.72 m span). Deep -6.0 m stone plinth footings; Grade at
the south Gothic portal.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (41.212, 29.241)
BASE = -6.0


def _box(m, x0: float, x1: float, y0: float, y1: float, z0: float, z1: float, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _poly(m, pts, z0: float, z1: float, mat):
    m.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)


def _revolve(m, cx: float, cy: float, levels, sides: int, mat, *, smooth: bool = False):
    rings = [
        [(cx + r * math.cos(i * math.tau / sides),
          cy + r * math.sin(i * math.tau / sides), z)
         for i in range(sides)]
        for z, r in levels
    ]
    top = tuple(range((len(rings) - 1) * sides, len(rings) * sides))
    faces = [tuple(reversed(range(sides))), top]
    for k in range(len(rings) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((k * sides + i, k * sides + j, (k + 1) * sides + j, (k + 1) * sides + i))
    s = len(m.verts)
    m.verts.extend(p for ring in rings for p in ring)
    m.add_faces(s, faces, mat, smooth=smooth)


def _pointed_win(m, cx: float, cy: float, z0: float, w: float, h: float,
                 nx: float, ny: float, mat_void, mat_trim, lod: int):
    tx, ty = -ny, nx
    hw = w * 0.5
    spring = z0 + h * 0.68
    off = 0.08
    pts = [
        (cx - tx * hw + nx * off, cy - ty * hw + ny * off, z0),
        (cx + tx * hw + nx * off, cy + ty * hw + ny * off, z0),
        (cx + tx * hw + nx * off, cy + ty * hw + ny * off, spring),
        (cx + tx * (hw * 0.52) + nx * off, cy + ty * (hw * 0.52) + ny * off, z0 + h * 0.89),
        (cx + nx * off, cy + ny * off, z0 + h),
        (cx - tx * (hw * 0.52) + nx * off, cy - ty * (hw * 0.52) + ny * off, z0 + h * 0.89),
        (cx - tx * hw + nx * off, cy - ty * hw + ny * off, spring),
    ]
    m.add(pts, [(0, 1, 2, 3, 4, 5, 6)], mat_void)
    if lod == 0:
        m.beam((cx + nx * 0.12, cy + ny * 0.12, z0),
               (cx + nx * 0.12, cy + ny * 0.12, z0 + h * 0.88), 0.12, mat_trim, sides=4)


def _gable_x(m, x0: float, x1: float, y0: float, y1: float,
             z_eave: float, z_ridge: float, mat_roof, mat_gable):
    ym = 0.5 * (y0 + y1)
    verts = [
        (x0, y0, z_eave), (x0, y1, z_eave), (x0, ym, z_ridge),
        (x1, y0, z_eave), (x1, y1, z_eave), (x1, ym, z_ridge),
    ]
    s = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(s, [(0, 2, 1), (3, 4, 5), (1, 4, 3, 0)], mat_gable)
    m.add_faces(s, [(0, 3, 5, 2), (2, 5, 4, 1)], mat_roof)


def _build_patterned_nave_roof(m, x0: float, x1: float, y0: float, y1: float,
                               z_eave: float, z_ridge: float, mats, lod: int):
    """Iconic St Mark's steep glazed-tile roof: red/white/blue pattern + two coloured shield zones."""
    _gable_x(m, x0, x1, y0, y1, z_eave, z_ridge, mats["tile_white"], mats["wall"])
    if lod == 2:
        # Simplified bold red/blue bands for far skyline
        ym = 0.5 * (y0 + y1)
        _gable_x(m, x0 + 0.1, x1 - 0.1, y0 - 0.05, y1 + 0.05, z_eave + 0.06, z_ridge + 0.06,
                 mats["tile_red"], mats["wall"])
        return

    half_y = 0.5 * (y1 - y0)
    rise = z_ridge - z_eave
    slen = math.hypot(half_y, rise)
    ny_s = rise / slen
    nz_s = half_y / slen
    eps = 0.055

    def patch(side: int, xa: float, xb: float, fa: float, fb: float, mat):
        # side = -1 (south slope), +1 (north slope)
        ya = (y0 if side < 0 else y1) - side * (fa * half_y)
        yb = (y0 if side < 0 else y1) - side * (fb * half_y)
        za = z_eave + fa * rise
        zb = z_eave + fb * rise
        dy = side * ny_s * eps
        dz = nz_s * eps
        p0 = (xa, ya + dy, za + dz)
        p1 = (xb, ya + dy, za + dz)
        p2 = (xb, yb + dy, zb + dz)
        p3 = (xa, yb + dy, zb + dz)
        face = (0, 1, 2, 3) if side < 0 else (0, 3, 2, 1)
        m.add([p0, p1, p2, p3], [face], mat)

    cols = 20 if lod == 0 else 12
    rows = 10 if lod == 0 else 6
    dx = (x1 - x0 - 0.8) / cols
    df = (0.94 - 0.16) / rows

    for side in (-1, 1):
        # Dark-charcoal + gold-yellow ornamental lower border (matches ref_1.jpg!)
        patch(side, x0 + 0.2, x1 - 0.2, 0.01, 0.06, mats["tile_dark"])
        patch(side, x0 + 0.2, x1 - 0.2, 0.06, 0.11, mats["tile_gold"])
        patch(side, x0 + 0.2, x1 - 0.2, 0.11, 0.15, mats["tile_blue"])
        # Upper ridge accent band
        patch(side, x0 + 0.2, x1 - 0.2, 0.94, 0.99, mats["tile_red"])

        # Red / white / blue diagonal glazed-tile mosaic field
        for r in range(rows):
            fa = 0.16 + r * df
            fb = fa + df
            for c in range(cols):
                xa = x0 + 0.4 + c * dx
                xb = xa + dx
                xc = 0.5 * (xa + xb)
                fc = 0.5 * (fa + fb)
                # On south slope (-1), render two abstract coloured geometric shield colour patches
                # (left: red/white/blue chequered field; right: crimson/white/gold block — no regime emblems)
                if side == -1 and 0.28 <= fc <= 0.84:
                    if -14.2 <= xc <= -6.2:
                        # Left shield colour patch (chequered red/white upper-left, blue upper-right, blue/red lower)
                        if fc > 0.56:
                            if xc < -10.2:
                                mat = mats["tile_red"] if (r + c) % 2 == 0 else mats["tile_white"]
                            else:
                                mat = mats["tile_blue"] if (r + c) % 3 != 0 else mats["tile_gold"]
                        else:
                            mat = mats["tile_blue"] if r % 2 == 0 else mats["tile_red"]
                        patch(side, xa, xb, fa, fb, mat)
                        continue
                    if -2.2 <= xc <= 5.4:
                        # Right shield colour patch (crimson ground with white stepped geometric band)
                        if 0.42 <= fc <= 0.62 and -1.0 <= xc <= 4.2:
                            mat = mats["tile_white"]
                        elif fc < 0.42 and -0.4 <= xc <= 3.6:
                            mat = mats["tile_dark"] if (r + c) % 2 == 0 else mats["tile_white"]
                        else:
                            mat = mats["tile_red"]
                        patch(side, xa, xb, fa, fb, mat)
                        continue
                # Background red-white-blue diagonal checkerboard pattern
                k = (r + c) % 3
                if k == 0:
                    patch(side, xa, xb, fa, fb, mats["tile_red"])
                elif k == 1:
                    patch(side, xa, xb, fa, fb, mats["tile_blue"])
                # k == 2 leaves the white base tile showing cleanly!

    # Raised stone gable coping parapets at west & east ends of nave roof
    _gable_x(m, x0 - 0.15, x0 + 0.55, y0 - 0.1, y1 + 0.1, z_eave + 0.3, z_ridge + 0.65, mats["stone"], mats["wall"])
    _gable_x(m, x1 - 0.55, x1 + 0.15, y0 - 0.1, y1 + 0.1, z_eave + 0.3, z_ridge + 0.65, mats["stone"], mats["wall"])


def _build_bell_tower(m, mats, lod: int):
    """NE Square Bell Tower (way/1583849504, x = 7.3..16.4, y = 4.65..14.5) with 1841 copper onion spire."""
    cx, cy = 11.85, 9.58
    hx, hy = 4.55, 4.90
    wall = mats["wall"]
    stone = mats["stone"]
    plinth = mats["plinth"]
    copper = mats["copper"]
    void = mats["void"]
    clock_red = mats["tile_red"]
    gold = mats["gold"]

    # Tower masonry shaft (z = BASE..27.6 m)
    _box(m, cx - hx, cx + hx, cy - hy, cy + hy, BASE, 1.4, plinth)
    _box(m, cx - hx, cx + hx, cy - hy, cy + hy, 1.4, 27.6, wall)
    # Horizontal stone string courses & crowning cornice
    for hz in (9.2, 16.4, 23.6):
        _box(m, cx - hx - 0.25, cx + hx + 0.25, cy - hy - 0.25, cy + hy + 0.25, hz, hz + 0.45, stone)
    _box(m, cx - hx - 0.55, cx + hx + 0.55, cy - hy - 0.55, cy + hy + 0.55, 27.2, 28.1, stone)
    # Painted/stone corner quoin pilasters
    if lod < 2:
        for sx in (-1, 1):
            for sy in (-1, 1):
                _box(m, cx + sx * (hx - 0.35), cx + sx * (hx + 0.12),
                     cy + sy * (hy - 0.35), cy + sy * (hy + 0.12), 1.4, 27.2, stone)

    # Arched tower windows and iconic red-backed clock faces (ref_0.jpg & ref_1.jpg)
    if lod < 2:
        for nx, ny in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            rx = hx if nx != 0 else hy
            px = cx + nx * (hx if nx != 0 else 0.0)
            py = cy + ny * (hy if ny != 0 else 0.0)
            # Lower & mid single arched windows
            _pointed_win(m, px, py, 10.6, 1.4, 2.8, nx, ny, void, stone, lod)
            _pointed_win(m, px, py, 17.6, 1.8, 2.6, nx, ny, void, stone, lod)
            # Upper twin belfry louver
            _pointed_win(m, px, py, 24.4, 2.0, 2.2, nx, ny, void, stone, lod)
            # Square red clock panel with white/dark dial at z = 21.8 m (S, W, E faces)
            if ny <= 0 or nx != 0:
                tx, ty = -ny, nx
                cw = 1.25
                off = 0.09
                p_clk = [
                    (px - tx * cw + nx * off, py - ty * cw + ny * off, 20.8),
                    (px + tx * cw + nx * off, py + ty * cw + ny * off, 20.8),
                    (px + tx * cw + nx * off, py + ty * cw + ny * off, 23.2),
                    (px - tx * cw + nx * off, py - ty * cw + ny * off, 23.2),
                ]
                m.add(p_clk, [(0, 1, 2, 3)], clock_red)
                # White circular dial face slightly proud
                segs = 10 if lod == 0 else 6
                r_d = 0.92
                p_dial = [
                    (px + tx * r_d * math.cos(i * math.tau / segs) + nx * 0.13,
                     py + ty * r_d * math.cos(i * math.tau / segs) + ny * 0.13,
                     22.0 + r_d * math.sin(i * math.tau / segs))
                    for i in range(segs)
                ]
                m.add(p_dial, [tuple(range(segs))], mats["tile_white"])

    # 1841 Baroque dark verdigris-copper bulbous dome + octagonal lantern + onion cap (z = 28.1..44.5 m)
    # Smooth, non-folding multi-ring profile checked from ref_0.jpg & ref_1.jpg
    sides_b = (16, 12, 8)[lod]
    # Lower square-to-octagonal flared copper bell base (z = 28.1..32.6 m)
    _revolve(m, cx, cy, [
        (28.0, 5.25), (29.2, 4.95), (30.6, 4.55), (31.8, 3.65), (32.6, 2.35),
    ], sides_b, copper, smooth=True)
    # Octagonal lantern drum (z = 32.6..36.6 m) with dark recessed openings
    _revolve(m, cx, cy, [(32.5, 2.25), (36.5, 2.15), (36.8, 2.45)], 8, copper, smooth=False)
    if lod == 0:
        for k in range(8):
            a = k * math.tau / 8
            _pointed_win(m, cx + 2.22 * math.cos(a), cy + 2.22 * math.sin(a),
                         33.1, 0.78, 2.7, math.cos(a), math.sin(a), void, copper, 1)
    # Upper Baroque onion cap & needle finial (z = 36.8..42.4 m)
    _revolve(m, cx, cy, [
        (36.7, 2.38), (37.5, 2.48), (38.5, 2.15), (39.6, 1.32),
        (40.8, 0.55), (42.2, 0.16),
    ], sides_b, copper, smooth=True)
    # Gilded orb & cross (z = 42.2..44.5 m)
    _revolve(m, cx, cy, [(42.1, 0.16), (42.5, 0.42), (42.9, 0.16)], 8, gold, smooth=True)
    m.beam((cx, cy, 42.8), (cx, cy, 44.5), 0.16, gold, sides=4)
    m.beam((cx - 0.65, cy, 43.9), (cx + 0.65, cy, 43.9), 0.15, gold, sides=4)


def build(m, lod: int):
    mats = {
        # Calibrated warm Upper Town off-white stucco (prevents noon glare)
        "wall": material("StMarksPlaster", (0.54, 0.50, 0.43), 0.88),
        "stone": material("StMarksLimestone", (0.43, 0.39, 0.31), 0.86),
        "plinth": material("StMarksPlinth", (0.28, 0.26, 0.22), 0.94),
        # Deep jewel-like glazed ceramic roof tiles (no pastel washout at noon)
        "tile_red": material("StMarksTileRed", (0.34, 0.06, 0.04), 0.40),
        "tile_blue": material("StMarksTileBlue", (0.06, 0.11, 0.28), 0.40),
        "tile_white": material("StMarksTileWhite", (0.56, 0.53, 0.47), 0.44),
        "tile_gold": material("StMarksTileGold", (0.48, 0.34, 0.09), 0.42),
        "tile_dark": material("StMarksTileDark", (0.10, 0.10, 0.10), 0.46),
        # 1841 dark antique patinated copper spire (matches ref_1.jpg)
        "copper": material("StMarksCopper", (0.07, 0.14, 0.11), 0.48, metallic=0.38),
        "void": material("StMarksWindowVoid", (0.04, 0.04, 0.05), 0.82),
        "gold": material("StMarksGilt", (0.66, 0.52, 0.18), 0.32, metallic=0.80),
    }

    # 1. Main three-nave hall body (x = -19.5..+7.3, y = -13.12..+5.62)
    _box(m, -19.50, 7.30, -13.12, 5.62, BASE, 1.3, mats["plinth"])
    _box(m, -19.50, 7.30, -13.12, 5.62, 1.3, 11.4, mats["wall"])
    # Steep polychromatic glazed-tile nave roof (eave 11.4 m, ridge 23.6 m)
    _build_patterned_nave_roof(m, -19.65, 7.45, -13.35, 5.85, 11.4, 23.6, mats, lod)

    # Small projecting west portal bay (x = -20.15..-19.4, y = -6.22..-0.83)
    _box(m, -20.15, -19.40, -6.22, -0.83, BASE, 9.6, mats["stone"])

    # 2. North side chapel / sacristy wing (x = -13.80..+7.30, y = +5.60..+12.72)
    _box(m, -13.80, 7.30, 5.60, 12.72, BASE, 1.3, mats["plinth"])
    _box(m, -13.80, 7.30, 5.60, 12.72, 1.3, 10.6, mats["wall"])
    # Sloped shed/gable tile roof joining into north slope of main nave
    lo = [(-13.9, 5.5, 14.8), (7.4, 5.5, 14.8), (7.4, 12.9, 10.4), (-13.9, 12.9, 10.4)]
    hi = [(-13.9, 5.5, 15.3), (7.4, 5.5, 15.3), (7.4, 12.9, 10.8), (-13.9, 12.9, 10.8)]
    m.prism(lo, hi, mats["tile_red"])
    if lod < 2:
        # Glazed tile checkerboard strip along north aisle roof
        nx_cols = 10 if lod == 0 else 6
        ndx = (7.2 - (-13.7)) / nx_cols
        for c in range(nx_cols):
            xa = -13.7 + c * ndx
            xb = xa + ndx
            for r in range(3):
                fa, fb = 0.08 + r * 0.28, 0.36 + r * 0.28
                ya, yb = 12.8 - fa * 7.2, 12.8 - fb * 7.2
                za, zb = 10.86 + fa * 4.5, 10.86 + fb * 4.5
                k = (r + c) % 3
                if k == 1:
                    m.add([(xa, ya, za), (xb, ya, za), (xb, yb, zb), (xa, yb, zb)], [(0, 3, 2, 1)], mats["tile_blue"])
                elif k == 2:
                    m.add([(xa, ya, za), (xb, ya, za), (xb, yb, zb), (xa, yb, zb)], [(0, 3, 2, 1)], mats["tile_white"])
    # Small north side gable over chapel bay (matching OSM x = -13.8..+5.2)
    _box(m, -13.80, 5.20, 11.6, 12.72, 10.6, 11.2, mats["stone"])

    # 3. Iconic South Gothic Portal Porch (x = -9.25..-2.98, y = -14.62..-13.0)
    _box(m, -9.25, -2.98, -14.62, -13.00, BASE, 11.6, mats["wall"])
    # Steep triangular limestone portal gable rising cleanly into the tiled roof (ref_1.jpg)
    p_g = [
        (-9.35, -14.68, 11.6), (-2.88, -14.68, 11.6), (-6.12, -14.68, 17.8),
        (-9.35, -8.20, 11.6), (-2.88, -8.20, 11.6), (-6.12, -8.20, 17.8),
    ]
    sg = len(m.verts)
    m.verts.extend(p_g)
    m.add_faces(sg, [(0, 1, 2), (3, 5, 4), (1, 0, 3, 4)], mats["wall"])
    m.add_faces(sg, [(0, 2, 5, 3), (2, 1, 4, 5)], mats["stone"])
    if lod < 2:
        # Deep carved limestone Gothic south portal surround & dark arched doorway
        _box(m, -8.55, -3.68, -14.78, -14.40, 0.2, 8.8, mats["stone"])
        _pointed_win(m, -6.12, -14.75, 0.2, 3.8, 8.0, 0, -1, mats["void"], mats["stone"], lod)
        _pointed_win(m, -6.12, -14.68, 12.4, 1.1, 2.8, 0, -1, mats["void"], mats["stone"], lod)

    # 4. Main Polygonal Eastern Choir Apse (x = +7.2..+19.1, y = -8.4..+0.35, centred y = -4.0)
    choir_pts = [
        (7.20, -8.41), (16.10, -8.41), (18.97, -6.07),
        (18.84, -2.85), (16.98, -0.09), (15.60, 0.28),
        (11.72, 0.34), (11.77, 3.76), (7.20, 4.70),
    ]
    _poly(m, choir_pts, BASE, 1.3, mats["plinth"])
    _poly(m, choir_pts, 1.3, 11.4, mats["wall"])
    # Steep faceted polychrome choir roof (ridge x = 7.2..14.8, y = -4.0, z = 19.6 m)
    ce = [(7.2, -8.6), (16.2, -8.6), (19.2, -6.1), (19.1, -2.8), (17.1, 0.1), (11.6, 0.5), (7.2, 4.8)]
    cv = [(x, y, 11.4) for x, y in ce] + [(7.2, -4.0, 19.8), (14.6, -4.0, 19.4)]
    sc_v = len(m.verts)
    m.verts.extend(cv)
    m.add_faces(sc_v, [
        (0, 1, 8, 7), (1, 2, 8), (2, 3, 8), (3, 4, 8), (4, 5, 8), (5, 6, 7, 8),
    ], mats["tile_red"])
    if lod < 2:
        # Gold-and-blue decorative lower band on choir roof
        _poly(m, [(x, y) for x, y in ce], 11.4, 12.1, mats["tile_gold"])

    # 5. Small SE Polygonal Side Apse (x = 7.2..11.42, y = -12.86..-8.4, ref_1.jpg!)
    se_pts = [(7.20, -12.86), (9.52, -12.86), (11.42, -11.76), (11.42, -8.87), (7.20, -8.40)]
    _poly(m, se_pts, BASE, 1.3, mats["plinth"])
    _poly(m, se_pts, 1.3, 9.2, mats["wall"])
    sv = [(x, y, 9.2) for x, y in se_pts] + [(7.5, -10.7, 14.2)]
    s_se = len(m.verts)
    m.verts.extend(sv)
    m.add_faces(s_se, [(0, 1, 5), (1, 2, 5), (2, 3, 5), (3, 4, 5), (4, 0, 5)], mats["tile_dark"])

    # Corner & choir buttresses matching OSM teeth
    for bx, by in (
        (-19.9, -13.4), (-19.8, 6.2), (-14.1, 13.0), (-6.5, 13.1), (1.0, 13.0),
        (6.8, -13.9), (17.2, -9.2), (19.9, -6.1), (19.6, -1.6), (16.8, 1.2),
    ):
        _box(m, bx - 0.65, bx + 0.65, by - 0.65, by + 0.65, BASE, 10.6, mats["stone"])

    # Tall Gothic arched lancet windows on south nave, SE side apse, and main east choir (ref_1.jpg!)
    if lod < 2:
        for wx in (-14.5, 1.4):
            _pointed_win(m, wx, -13.12, 2.8, 2.5, 6.8, 0, -1, mats["void"], mats["stone"], lod)
        _pointed_win(m, 9.5, -12.86, 2.4, 1.6, 5.2, 0, -1, mats["void"], mats["stone"], lod)
        _pointed_win(m, 11.42, -10.3, 2.4, 1.5, 5.2, 1, 0, mats["void"], mats["stone"], lod)
        _pointed_win(m, 13.8, -8.41, 2.8, 2.2, 7.2, 0, -1, mats["void"], mats["stone"], lod)
        _pointed_win(m, 17.6, -7.2, 2.8, 1.8, 7.2, 0.65, -0.76, mats["void"], mats["stone"], lod)
        _pointed_win(m, 18.9, -4.4, 2.8, 2.0, 7.2, 1.0, 0.0, mats["void"], mats["stone"], lod)
        for wx in (-10.0, -2.5):
            _pointed_win(m, wx, 12.72, 2.8, 2.2, 6.2, 0, 1, mats["void"], mats["stone"], lod)

    # 6. North-East Bell Tower with 1841 copper Baroque onion spire
    _build_bell_tower(m, mats, lod)


if __name__ == "__main__":
    export("zagreb-st-marks", SIZE, build, grade=(-6.12, -14.0))
