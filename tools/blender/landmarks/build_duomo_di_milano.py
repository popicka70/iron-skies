"""Duomo di Milano (Milan Cathedral) — mid-1944 state (spec 0010, italy-north-1944).

Gothic five-aisled cathedral in Candoglia marble (begun 1386, tiburio c. 1500,
Gran Guglia 1765-69 by Francesco Croce, facade completed 1805-13).
Published dimensions: ~157-158.6 m outer length, 93 m transept, 67.9 m west
facade, 45.55 m interior nave vault, 108.5 m apex to the 4.16 m Madonnina,
135 marble spires/pinnacles.

Mid-1944 state:
- Standing skyline intact after the August 1943 RAF raids (which damaged outer
  stonework, northern buttresses and the pipe organ without collapsing the roof
  or spires).
- Stained glass had been dismantled to underground shelters in 1939; windows
  are modelled as dark unlit/boarded recesses.
- The gilded Madonnina statue was wrapped in grey-green camouflage cloth from
  August 1939 until 6 May 1945 (Veneranda Fabbrica del Duomo records), so the
  statue at z = 104.3..108.5 m is rendered in muted olive-grey cloth rather
  than bright gold.

OSM anchor: relation/18017026 in nord-ovest-261203.osm.pbf (10,491.7 m2,
oriented envelope 158.369 x 90.034 m, long edge bearing 81.7216 deg; +X ENE
toward the octagonal east apse, -X WSW west facade facing Piazza del Duomo).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_duomo_di_milano.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section, silhouette_spire

SIZE = (158.369, 90.034)
BASE = -10.0  # deep below-grade footings for GLO-30 urban relief


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _poly_prism(m, pts, z0, z1, mat):
    m.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)


def _gable_roof_x(m, x0, x1, y0, y1, z_eave, z_ridge, mat_roof, mat_gable):
    """Low-pitched marble slab roof with ridge along X."""
    ym = 0.5 * (y0 + y1)
    verts = [
        (x0, y0, z_eave), (x0, y1, z_eave), (x0, ym, z_ridge),
        (x1, y0, z_eave), (x1, y1, z_eave), (x1, ym, z_ridge),
    ]
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, [(0, 2, 1), (3, 4, 5), (1, 4, 3, 0)], mat_gable)
    m.add_faces(start, [(0, 3, 5, 2), (2, 5, 4, 1)], mat_roof)


def _gable_roof_y(m, x0, x1, y0, y1, z_eave, z_ridge, mat_roof, mat_gable):
    """Low-pitched marble slab roof with ridge along Y (transepts)."""
    xm = 0.5 * (x0 + x1)
    verts = [
        (x0, y0, z_eave), (x1, y0, z_eave), (xm, y0, z_ridge),
        (x0, y1, z_eave), (x1, y1, z_eave), (xm, y1, z_ridge),
    ]
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, [(0, 1, 2), (3, 5, 4), (1, 0, 3, 4)], mat_gable)
    m.add_faces(start, [(0, 2, 5, 3), (2, 1, 4, 5)], mat_roof)


def _shed_roof_y(m, x0, x1, y_low, y_high, z_low, z_high, mat_roof):
    """Single-slope aisle roof sloping down from y_high to y_low (works for +Y or -Y)."""
    t = 0.45
    if y_high > y_low:
        # South aisle: low at y_low (-31), high at y_high (-20)
        lo = [(x0, y_low, z_low - t), (x1, y_low, z_low - t),
              (x1, y_high, z_high - t), (x0, y_high, z_high - t)]
        hi = [(x0, y_low, z_low), (x1, y_low, z_low),
              (x1, y_high, z_high), (x0, y_high, z_high)]
    else:
        # North aisle: high at y_high (+20), low at y_low (+31)
        lo = [(x0, y_high, z_high - t), (x1, y_high, z_high - t),
              (x1, y_low, z_low - t), (x0, y_low, z_low - t)]
        hi = [(x0, y_high, z_high), (x1, y_high, z_high),
              (x1, y_low, z_low), (x0, y_low, z_low)]
    m.prism(lo, hi, mat_roof)


def _spire(m, x, y, z0, h, base_w, mat_trim, mat_shadow, lod, *, tall=False):
    """Lean Gothic Candoglia marble pinnacle/guglia (built for 135-spire forest)."""
    if lod == 2 and not tall:
        return
    r0 = base_w * 0.56
    sides = (6, 4, 4)[lod] if tall else (4, 4, 4)[lod]
    phase = math.pi / sides
    if lod == 0:
        # Pedestal + slim openwork tabernacle band + tapered needle + finial bud
        levels = [
            (z0, r0),
            (z0 + h * 0.24, r0 * 0.86),
            (z0 + h * 0.30, r0 * 0.96),
            (z0 + h * 0.56, r0 * 0.54),
            (z0 + h * 0.88, r0 * 0.16),
            (z0 + h * 0.94, r0 * 0.22),
            (z0 + h, 0.04),
        ]
        section(m, x, y, levels, mat_trim, sides, phase)
        if tall:
            # Dark tabernacle niche recess around lower-middle lantern stage
            section(m, x, y, [
                (z0 + h * 0.12, r0 * 0.94),
                (z0 + h * 0.23, r0 * 0.94),
            ], mat_shadow, sides, phase)
    else:
        levels = [
            (z0, r0),
            (z0 + h * 0.32, r0 * 0.80),
            (z0 + h, 0.05),
        ]
        section(m, x, y, levels, mat_trim, sides, phase)


def _pointed_window(m, cx, cy, z0, w, h, nx, ny, mat_void, mat_trim, lod):
    """Pointed Gothic lancet recess flush on an exterior wall (normal nx, ny)."""
    tx, ty = -ny, nx
    hw = w * 0.5
    spring = z0 + h * 0.72
    off = 0.09
    pts = [
        (cx - tx * hw + nx * off, cy - ty * hw + ny * off, z0),
        (cx + tx * hw + nx * off, cy + ty * hw + ny * off, z0),
        (cx + tx * hw + nx * off, cy + ty * hw + ny * off, spring),
        (cx + tx * (hw * 0.55) + nx * off, cy + ty * (hw * 0.55) + ny * off, z0 + h * 0.89),
        (cx + nx * off, cy + ny * off, z0 + h),
        (cx - tx * (hw * 0.55) + nx * off, cy - ty * (hw * 0.55) + ny * off, z0 + h * 0.89),
        (cx - tx * hw + nx * off, cy - ty * hw + ny * off, spring),
    ]
    m.add(pts, [(0, 1, 2, 3, 4, 5, 6)], mat_void)
    if lod == 0:
        # Central vertical stone mullion + pointed hood trim
        m.beam((cx + nx * 0.14, cy + ny * 0.14, z0),
               (cx + nx * 0.14, cy + ny * 0.14, z0 + h * 0.92), 0.16, mat_trim, sides=4)
        for dx_m in (-hw, hw):
            m.beam((cx + tx * dx_m + nx * 0.14, cy + ty * dx_m + ny * 0.14, z0),
                   (cx + tx * dx_m + nx * 0.14, cy + ty * dx_m + ny * 0.14, spring), 0.18, mat_trim, sides=4)


def _build_west_facade(m, lod, marble, marble_dark, trim, roof_mat, void, bronze):
    """Iconic 5-bay triangular-gabled Candoglia marble west facade (x = -79.18..-72.7)."""
    x_front = -79.18
    x_back = -72.70
    # Lower stepped facade slab (z = BASE..23.5, full width y = -34.0..+34.0)
    _box(m, x_front, x_back, -34.0, 34.0, BASE, 0.0, marble_dark)
    _box(m, x_front, x_back, -34.0, 34.0, 0.0, 23.5, marble)
    # Stepped triangular gable silhouette matching ref_1.jpg:
    # 5 bays from y = -33.8 to +33.8 with raking roofline rising from 23.5 m at edges to 56.2 m at centre
    g_pts_f = [
        (x_front, -33.8, 23.5), (x_front, -20.5, 34.5), (x_front, -7.8, 46.5),
        (x_front, 0.0, 56.2),
        (x_front, 7.8, 46.5), (x_front, 20.5, 34.5), (x_front, 33.8, 23.5),
    ]
    g_pts_b = [(x_back, y, z) for _, y, z in g_pts_f]
    # Build solid stepped-gable facade wall prism between x_front and x_back
    # Break into convex vertical slices per bay so faces are strictly planar & clean!
    bay_edges = [(-33.8, 23.5), (-20.5, 34.5), (-7.8, 46.5), (0.0, 56.2),
                 (7.8, 46.5), (20.5, 34.5), (33.8, 23.5)]
    for (ya, za), (yb, zb) in zip(bay_edges, bay_edges[1:]):
        verts = [
            (x_front, ya, 23.0), (x_front, yb, 23.0), (x_front, yb, zb), (x_front, ya, za),
            (x_back, ya, 23.0), (x_back, yb, 23.0), (x_back, yb, zb), (x_back, ya, za),
        ]
        m.add(verts, [
            (0, 3, 2, 1),  # -X front face
            (4, 5, 6, 7),  # +X back face
            (3, 7, 6, 2),  # raking top edge
            (0, 1, 5, 4),  # bottom
            (0, 4, 7, 3),  # -Y end
            (1, 2, 6, 5),  # +Y end
        ], marble)
        # Decorative marble coping / lace crest along the raking gable edge
        m.beam((x_front + 0.4, ya, za + 0.5), (x_front + 0.4, yb, zb + 0.5), 1.0, trim, depth=1.1)
        if lod == 0:
            # Tiny decorative cresting spires along raking gable
            for k in (1, 2):
                t = k / 3.0
                sy = ya + (yb - ya) * t
                sz = za + (zb - za) * t
                _spire(m, x_front + 0.5, sy, sz + 0.2, 4.8, 0.9, trim, marble_dark, lod)

    # 6 massive vertical projecting facade buttress piers + tall crowning pinnacles (ref_1.jpg)
    # In ref_1.jpg the twin spire pairs flanking the central nave bay (y = +-7.8) rise
    # prominently ABOVE the central gable apex (~66 m), and outer pairs reach ~50 m.
    pier_specs = [
        (-32.8, 30.5, 3.0, 19.5, True),
        (-20.8, 39.0, 2.8, 17.5, True),
        (-7.8, 49.5, 3.1, 18.5, True),
        (7.8, 49.5, 3.1, 18.5, True),
        (20.8, 39.0, 2.8, 17.5, True),
        (32.8, 30.5, 3.0, 19.5, True),
    ]
    for py, ph, pw, sp_h, is_tall in pier_specs:
        # Projecting buttress pier on -X face with stepped horizontal plinths
        _box(m, x_front - 1.75, x_front + 0.4, py - pw * 0.5, py + pw * 0.5, BASE, ph, trim)
        if lod < 2:
            for hz in (11.5, 22.8):
                if hz < ph - 2.0:
                    _box(m, x_front - 2.05, x_front + 0.2, py - pw * 0.58, py + pw * 0.58, hz, hz + 0.85, trim)
        # Tall twin-clustered pinnacles on outer (y=+-32.8) & central (y=+-7.8) piers (ref_1.jpg)
        if abs(py) in (32.8, 7.8):
            _spire(m, x_front - 0.55, py - 1.15, ph - 0.6, sp_h, pw * 0.58, trim, marble_dark, lod, tall=True)
            _spire(m, x_front - 0.55, py + 1.15, ph - 0.6, sp_h * 0.96, pw * 0.58, trim, marble_dark, lod, tall=True)
            if lod == 0:
                _spire(m, x_front - 0.9, py, ph - 3.0, sp_h * 0.72, pw * 0.44, trim, marble_dark, lod)
        else:
            _spire(m, x_front - 0.55, py, ph - 0.6, sp_h, pw * 0.72, trim, marble_dark, lod, tall=True)
    # Central apex gable pinnacle + flanking gablet spirelets
    _spire(m, x_front + 0.3, 0.0, 56.0, 8.2, 1.5, trim, marble_dark, lod, tall=True)
    if lod == 0:
        # Continuous carved marble horizontal string courses across west facade (ref_1.jpg)
        _box(m, x_front - 0.55, x_front + 0.1, -34.0, 34.0, 11.4, 12.1, trim)
        _box(m, x_front - 0.55, x_front + 0.1, -34.0, 34.0, 22.8, 23.5, trim)

    # Five bronze portals & tall classical/Gothic windows on the west facade (ref_1.jpg)
    if lod < 2:
        # Central bay (y = 0): grand bronze portal + Baroque balcony window + tall Gothic lancet
        _box(m, x_front - 0.25, x_front + 0.15, -3.2, 3.2, 0.0, 10.6, bronze)
        _box(m, x_front - 0.75, x_front + 0.1, -4.4, 4.4, 10.6, 12.2, trim)
        # Rectangular middle window
        _box(m, x_front - 0.18, x_front + 0.1, -2.5, 2.5, 16.0, 25.0, void)
        _box(m, x_front - 0.55, x_front + 0.1, -3.3, 3.3, 25.0, 26.2, trim)
        # Grand upper Gothic pointed window
        _pointed_window(m, x_front, 0.0, 31.5, 5.2, 13.5, -1, 0, void, trim, lod)

        # Flanking 4 bays (y = ±14.3, ±26.8)
        for sgn in (-1, 1):
            # Inner side bay (y = ±14.3)
            by = sgn * 14.3
            _box(m, x_front - 0.22, x_front + 0.1, by - 2.3, by + 2.3, 0.0, 8.2, bronze)
            _box(m, x_front - 0.55, x_front + 0.1, by - 3.1, by + 3.1, 8.2, 9.4, trim)
            _box(m, x_front - 0.18, x_front + 0.1, by - 2.1, by + 2.1, 13.8, 21.8, void)
            _pointed_window(m, x_front, by, 26.2, 4.4, 10.8, -1, 0, void, trim, lod)
            # Outer side bay (y = ±26.8)
            by2 = sgn * 26.8
            _box(m, x_front - 0.22, x_front + 0.1, by2 - 2.1, by2 + 2.1, 0.0, 7.6, bronze)
            _box(m, x_front - 0.50, x_front + 0.1, by2 - 2.8, by2 + 2.8, 7.6, 8.7, trim)
            _box(m, x_front - 0.18, x_front + 0.1, by2 - 1.9, by2 + 1.9, 13.0, 19.6, void)
        # Front entrance steps along Piazza del Duomo (dark stone, grounded at z = 0)
        _box(m, x_front - 2.2, x_front, -33.5, 33.5, BASE, 0.35, marble_dark)


def _build_nave_and_aisles(m, lod, marble, marble_dark, trim, roof_mat, void):
    """Five-aisled stepped nave (x = -72.7..+1.35), flying buttresses & pinnacle forest."""
    x0, x1 = -72.7, 1.4
    # Outer aisle walls (y = -30.9..+30.9, height 21.5 m)
    _box(m, x0, x1, -30.9, 30.9, BASE, 0.0, marble_dark)
    _box(m, x0, x1, -30.9, 30.9, 0.0, 21.5, marble)
    # Inner aisle clerestory step (y = -20.6..+20.6, z = 21.5..33.0)
    _box(m, x0, x1, -20.6, 20.6, 21.5, 33.0, marble)
    # Central nave high clerestory (y = -9.6..+9.6, z = 33.0..44.2)
    _box(m, x0, x1, -9.6, 9.6, 33.0, 44.2, marble)

    # Walkable pale Candoglia marble terraced roofs (sloped shed roofs on aisles, gable on nave)
    _shed_roof_y(m, x0, x1, -31.1, -20.4, 21.4, 25.0, roof_mat)
    _shed_roof_y(m, x0, x1, 31.1, 20.4, 21.4, 25.0, roof_mat)
    _shed_roof_y(m, x0, x1, -20.8, -9.4, 32.9, 36.2, roof_mat)
    _shed_roof_y(m, x0, x1, 20.8, 9.4, 32.9, 36.2, roof_mat)
    _gable_roof_x(m, x0, x1 + 11.0, -9.8, 9.8, 44.1, 49.4, roof_mat, marble)

    # 8 nave buttress bays matching OSM buttress teeth along y = ±30.9..±33.0
    buttress_xs = [-64.6, -54.9, -45.2, -35.5, -25.8, -16.0, -6.4]
    for bx in buttress_xs:
        for sgn in (-1, 1):
            # 1. Outer buttress pier (y = ±30.9..±33.1) + 17 m pinnacle (z = 21.5..39.0)
            y_in, y_out = (30.8, 33.1) if sgn > 0 else (-33.1, -30.8)
            _box(m, bx - 1.55, bx + 1.55, y_in, y_out, BASE, 23.0, trim)
            _spire(m, bx, sgn * 31.8, 22.8, 17.2, 2.0, trim, marble_dark, lod)
            # 2. Inner-aisle buttress pier (y = ±20.4) + pinnacle (z = 33.0..50.0)
            _box(m, bx - 1.2, bx + 1.2, sgn * 20.4 - 1.2, sgn * 20.4 + 1.2, 24.0, 34.8, trim)
            _spire(m, bx, sgn * 20.4, 34.6, 16.5, 1.9, trim, marble_dark, lod)
            # 3. High nave clerestory pinnacle (y = ±8.8, OSM height=60 m!)
            _box(m, bx - 1.1, bx + 1.1, sgn * 8.8 - 1.1, sgn * 8.8 + 1.1, 35.5, 46.2, trim)
            _spire(m, bx, sgn * 8.8, 46.0, 14.2, 1.95, trim, marble_dark, lod, tall=True)
            # 4. Double-tier flying buttress arches bridging outer -> inner -> nave (LOD0/1)
            if lod < 2:
                m.beam((bx, sgn * 31.2, 24.5), (bx, sgn * 20.6, 30.8), 0.75, trim, depth=1.35)
                m.beam((bx, sgn * 20.2, 35.5), (bx, sgn * 9.5, 42.2), 0.75, trim, depth=1.35)
                if lod == 0:
                    # Decorative parapet spirelet mid-way on the flying buttress
                    _spire(m, bx, sgn * 25.8, 27.8, 5.2, 0.85, trim, marble_dark, lod)
                    _spire(m, bx, sgn * 14.8, 39.0, 5.2, 0.85, trim, marble_dark, lod)

    # Tall pointed Gothic windows between outer buttresses (ref_3.jpg)
    if lod < 2:
        win_xs = [-69.4, -59.8, -50.0, -40.3, -30.6, -20.9, -11.2, -2.5]
        for wx in win_xs:
            for sgn in (-1, 1):
                _pointed_window(m, wx, sgn * 30.9, 4.8, 3.6, 13.8, 0, sgn, void, trim, lod)
                if lod == 0:
                    _pointed_window(m, wx, sgn * 20.6, 25.5, 3.0, 6.2, 0, sgn, void, trim, lod)
                    _pointed_window(m, wx, sgn * 9.6, 36.8, 2.8, 5.8, 0, sgn, void, trim, lod)


def _build_transepts(m, lod, marble, marble_dark, trim, roof_mat, void):
    """Three-aisled N/S transepts (x = 1.35..44.35, y = -45.0..+45.0)."""
    # Main central transept hall (x = 12.0..33.0, y = -43.8..+43.8, wall 44.2, ridge 49.4)
    _box(m, 1.35, 44.35, -41.3, 41.3, BASE, 0.0, marble_dark)
    _box(m, 1.35, 44.35, -41.3, 41.3, 0.0, 23.0, marble)
    # Flanking transept aisles (stepped to 33 m)
    _box(m, 4.5, 41.2, -41.3, 41.3, 23.0, 33.2, marble)
    # High central transept hall
    _box(m, 12.2, 33.2, -43.8, 43.8, BASE, 44.2, marble)
    _gable_roof_y(m, 12.0, 33.4, -44.0, 44.0, 44.1, 49.4, roof_mat, marble)

    # Sloped aisle roofs flanking transepts on west and east sides
    for x_lo, x_hi, z_lo, z_hi in [(1.3, 12.2, 23.0, 33.5), (33.2, 44.4, 33.5, 23.0)]:
        lo = [(x_lo, -41.4, z_lo - 0.5), (x_hi, -41.4, z_hi - 0.5),
              (x_hi, 41.4, z_hi - 0.5), (x_lo, 41.4, z_lo - 0.5)]
        hi = [(x_lo, -41.4, z_lo), (x_hi, -41.4, z_hi),
              (x_hi, 41.4, z_hi), (x_lo, 41.4, z_lo)]
        m.prism(lo, hi, roof_mat)

    # Transept end buttresses, giant lancet windows & crowning pinnacles (matching OSM y = ±45.0)
    for sgn in (-1, 1):
        ye = sgn * 43.8
        # Projecting central polygonal bay at y = ±45.0 with flanking buttresses & gablet crest
        _box(m, 18.2, 27.2, sgn * 43.2 - 1.8, sgn * 43.2 + 1.8, BASE, 46.8, marble)
        for bx_tr in (18.2, 27.2):
            _box(m, bx_tr - 1.0, bx_tr + 1.0, sgn * 43.5 - 1.8, sgn * 43.5 + 1.8, BASE, 47.2, trim)
            _spire(m, bx_tr, sgn * 44.3, 47.0, 12.5, 1.6, trim, marble_dark, lod)
        # Transept end corner buttresses & pinnacles
        for tx, th, sp_h in [
            (1.4, 24.5, 16.5), (12.2, 46.5, 15.5), (22.7, 50.6, 13.5),
            (33.2, 46.5, 15.5), (44.0, 24.5, 16.5),
        ]:
            _box(m, tx - 1.6, tx + 1.6, sgn * 41.3 - 2.3, sgn * 41.3 + 2.3, BASE, th, trim)
            _spire(m, tx, sgn * 42.6, th - 0.4, sp_h, 2.1, trim, marble_dark, lod, tall=(th > 40))
        # Mid-transept side pinnacles along x = 1.4, 12.2, 33.2, 44.0
        for ty in (24.0, 33.0):
            _spire(m, 1.4, sgn * ty, 23.5, 16.0, 1.9, trim, marble_dark, lod)
            _spire(m, 12.2, sgn * ty, 44.5, 15.0, 1.9, trim, marble_dark, lod)
            _spire(m, 33.2, sgn * ty, 44.5, 15.0, 1.9, trim, marble_dark, lod)
            _spire(m, 44.0, sgn * ty, 23.5, 16.0, 1.9, trim, marble_dark, lod)
        if lod < 2:
            # Tall Gothic transept end lancets
            _pointed_window(m, 22.7, sgn * 45.0, 8.0, 5.2, 24.0, 0, sgn, void, trim, lod)
            for bx in (6.8, 38.6):
                _pointed_window(m, bx, sgn * 41.3, 5.5, 3.8, 14.5, 0, sgn, void, trim, lod)


def _build_choir_and_apse(m, lod, marble, marble_dark, trim, roof_mat, void):
    """Choir and polygonal east apse (x = 44.35..79.18, y = -33..+33 tapering to octagon)."""
    # Outer choir & ambulatory polygon tracing OSM vertices 58..95 accurately
    outer_pts = [
        (44.3, -31.0), (63.8, -31.0), (66.5, -22.8),
        (76.5, -10.5), (79.15, -7.8), (79.15, 7.6),
        (76.5, 10.5), (66.5, 22.8), (63.8, 31.2), (44.3, 31.2),
    ]
    _poly_prism(m, outer_pts, BASE, 0.0, marble_dark)
    _poly_prism(m, outer_pts, 0.0, 22.5, marble)

    # Inner ambulatory tier (z = 22.5..33.5)
    inner_pts = [
        (44.3, -21.0), (57.5, -21.0), (68.5, -13.0),
        (73.2, -5.8), (73.2, 5.8), (68.5, 13.0),
        (57.5, 21.0), (44.3, 21.0),
    ]
    _poly_prism(m, inner_pts, 22.5, 33.5, marble)
    # Sloped outer ambulatory roof cap (flat marble terrace ring)
    _poly_prism(m, outer_pts, 22.4, 23.0, roof_mat)
    _poly_prism(m, inner_pts, 33.4, 34.0, roof_mat)

    # High choir + 3-sided polygonal apse rising to 44.2 m + faceted marble roof to 49.4 m
    choir_pts = [
        (33.0, -9.8), (60.5, -9.8), (69.5, -5.2),
        (69.5, 5.2), (60.5, 9.8), (33.0, 9.8),
    ]
    _poly_prism(m, choir_pts, 33.5, 44.2, marble)
    # Gabled choir roof + faceted apse half-cone
    _gable_roof_x(m, 33.0, 60.8, -9.9, 9.9, 44.1, 49.4, roof_mat, marble)
    apse_eave = [(60.5, -9.9, 44.1), (69.6, -5.2, 44.1), (69.6, 5.2, 44.1), (60.5, 9.9, 44.1)]
    apse_apex = (60.5, 0.0, 49.4)
    start = len(m.verts)
    m.verts.extend([*apse_eave, apse_apex])
    m.add_faces(start, [(0, 1, 4), (1, 2, 4), (2, 3, 4)], roof_mat)

    # Choir & apse radiating buttresses & tall 60 m pinnacles (matching OSM way/1357208126..131!)
    high_spires = [
        (40.7, -8.9), (40.7, 8.7),
        (51.5, -8.9), (51.5, 8.7),
        (62.5, -9.1), (62.5, 7.9),
        (69.3, -5.2), (69.3, 4.6),
    ]
    for sx, sy in high_spires:
        _box(m, sx - 1.15, sx + 1.15, sy - 1.15, sy + 1.15, 34.0, 46.2, trim)
        _spire(m, sx, sy, 46.0, 14.5, 2.0, trim, marble_dark, lod, tall=True)

    outer_spires = [
        (51.9, -31.8), (51.9, 32.0),
        (63.5, -31.5), (63.5, 31.8),
        (66.8, -22.5), (66.8, 22.5),
        (76.8, -10.5), (76.8, 10.5),
        (79.1, -7.8), (79.1, 7.6),
    ]
    for sx, sy in outer_spires:
        _box(m, sx - 1.4, sx + 1.4, sy - 1.4, sy + 1.4, BASE, 23.8, trim)
        _spire(m, sx, sy, 23.6, 17.0, 2.0, trim, marble_dark, lod)

    # Three famous gigantic Gothic apse windows on the east polygonal facets (ref_4.jpg)
    if lod < 2:
        _pointed_window(m, 79.15, 0.0, 7.0, 7.2, 23.5, 1.0, 0.0, void, trim, lod)
        # Diagonal NE & SE apse windows
        for sgn in (-1, 1):
            nx, ny = 0.78, sgn * 0.625
            _pointed_window(m, 71.5, sgn * 16.6, 7.0, 6.2, 18.0, nx, ny, void, trim, lod)
            _pointed_window(m, 57.5, sgn * 31.1, 5.2, 3.8, 13.8, 0.0, sgn, void, trim, lod)


def _build_tiburio_and_madonnina(m, lod, marble, marble_dark, trim, roof_mat, void, camo_cloth):
    """Crossing octagonal tiburio (z=48..85 m), 4 corner gugliotti (80 m),
    Gran Guglia spire (85..104.3 m), and 1944 camouflaged Madonnina (108.5 m)."""
    cx, cy = 22.5, -0.1
    # 1. Square crossing plinth (z = 44..51 m)
    _box(m, 12.2, 32.8, -9.5, 9.3, 44.0, 51.0, marble)

    # 2. Octagonal Tiburio drum (z = 50..70 m, OSM way/27626748: r ~ 10.0 m)
    r_tib = 10.1
    section(m, cx, cy, [
        (50.0, r_tib), (68.5, r_tib), (70.2, r_tib + 0.55),
    ], marble, 8, math.pi / 8)
    # Tiburio octagonal Gothic windows + corner pilasters
    if lod < 2:
        for i in range(8):
            ang = math.tau * i / 8.0
            ca, sa = math.cos(ang), math.sin(ang)
            wx, wy = cx + (r_tib * 0.925) * ca, cy + (r_tib * 0.925) * sa
            _pointed_window(m, wx, wy, 53.5, 3.4, 11.5, ca, sa, void, trim, lod)
            # Corner buttress rib + spirelet at each octagon vertex
            va = ang + math.pi / 8.0
            vx, vy = cx + (r_tib + 0.35) * math.cos(va), cy + (r_tib + 0.35) * math.sin(va)
            m.beam((vx, vy, 50.0), (vx, vy, 71.0), 1.05, trim, sides=4)
            _spire(m, vx, vy, 70.5, 11.5, 1.5, trim, marble_dark, lod, tall=True)

    # 3. Four tall corner crossing spire turrets / Gugliotti (OSM way/1357208155..158, height 80 m!)
    for gx, gy in [(13.3, -7.7), (13.3, 7.5), (31.3, -7.4), (31.3, 7.0)]:
        _box(m, gx - 1.5, gx + 1.5, gy - 1.5, gy + 1.5, 46.0, 67.5, trim)
        _spire(m, gx, gy, 67.2, 13.0, 2.5, trim, marble_dark, lod, tall=True)

    # 4. Octagonal pyramidal lantern crown / gables (z = 70..85.5 m, OSM way/1357208159..162)
    section(m, cx, cy, [
        (70.0, r_tib * 0.96),
        (76.5, r_tib * 0.68),
        (85.0, 3.6),
    ], roof_mat, 8, math.pi / 8)
    # Four projecting crossing gables at cardinal directions (matching OSM 85 m gabled parts)
    if lod < 2:
        for dx_g, dy_g in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
            gx, gy = cx + dx_g * 7.8, cy + dy_g * 7.8
            _spire(m, gx, gy, 72.0, 12.5, 1.6, trim, marble_dark, lod)

    # 5. Main Spire (Gran Guglia, Francesco Croce 1765-69): z = 84.0..104.3 m
    if lod == 2:
        silhouette_spire(m, cx, cy, 83.0, 108.5, 3.8, 0.85, trim)
        return

    # Lower octagonal openwork lantern stage (z = 84.0..95.5 m)
    section(m, cx, cy, [
        (84.0, 3.85), (85.2, 4.10), (94.8, 2.75), (95.6, 3.05),
    ], trim, 8, math.pi / 8)
    # Dark openwork arches inside lantern stage
    if lod == 0:
        section(m, cx, cy, [(86.0, 3.35), (93.8, 2.45)], void, 8, math.pi / 8)
        for i in range(8):
            a = math.pi / 8 + math.tau * i / 8
            m.beam((cx + 3.65 * math.cos(a), cy + 3.65 * math.sin(a), 85.0),
                   (cx + 2.65 * math.cos(a), cy + 2.65 * math.sin(a), 95.5), 0.42, trim, sides=4)
            # Crown spirelets around Gran Guglia gallery
            _spire(m, cx + 2.9 * math.cos(a), cy + 2.9 * math.sin(a), 95.4, 4.5, 0.65, trim, marble_dark, lod)

    # Upper tapering marble needle (z = 95.5..104.34 m)
    section(m, cx, cy, [
        (95.5, 2.35), (98.5, 1.95), (102.0, 1.15), (104.34, 0.65),
    ], trim, 8, math.pi / 8)

    # 6. The Madonnina statue (4.16 m tall: z = 104.34..108.50 m)
    # 1944 state: shrouded in grey-green camouflage cloth (Aug 1939 - 6 May 1945)
    section(m, cx, cy, [
        (104.34, 0.62), (105.6, 0.72), (107.2, 0.56), (108.0, 0.36), (108.50, 0.14),
    ], camo_cloth, 8)


def build(mesh, lod):
    # Weathered Candoglia marble palette — warm pale pinkish-buff marble tuned for
    # Godot Forward+ noon sun (CC0 Duomo di Milano 2022-09-28 05.jpg lit marble ~178,165,146).
    marble = material("Candoglia marble wall", (0.31, 0.27, 0.22), 0.90)
    marble_dark = material("Weathered Candoglia base", (0.19, 0.165, 0.135), 0.94)
    trim = material("Carved Candoglia pinnacles", (0.37, 0.325, 0.265), 0.86)
    roof_mat = material("Candoglia marble roof slabs", (0.25, 0.22, 0.185), 0.91)
    void = material("Unlit 1944 window recess", (0.06, 0.058, 0.055), 0.96, double_sided=True)
    bronze = material("Dark bronze portals", (0.12, 0.11, 0.09), 0.62, 0.35)
    camo_cloth = material("1944 Madonnina camouflage cloth", (0.26, 0.28, 0.23), 0.94)

    _build_west_facade(mesh, lod, marble, marble_dark, trim, roof_mat, void, bronze)
    _build_nave_and_aisles(mesh, lod, marble, marble_dark, trim, roof_mat, void)
    _build_transepts(mesh, lod, marble, marble_dark, trim, roof_mat, void)
    _build_choir_and_apse(mesh, lod, marble, marble_dark, trim, roof_mat, void)
    _build_tiburio_and_madonnina(mesh, lod, marble, marble_dark, trim, roof_mat, void, camo_cloth)


if __name__ == "__main__":
    export("duomo-di-milano", SIZE, build, grade=(-78.0, 0.0))
