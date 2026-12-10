"""Bernini's Colonnade & Piazza San Pietro, Vatican — mid-1944 state (spec 0010, italy-central-south-1944).

Gian Lorenzo Bernini's Baroque elliptical Piazza San Pietro (1656-1667):
- Twin four-row Tuscan travertine colonnade hemicycles (284 columns, 15 m shaft
  height, 17.6 m entablature, 19.2 m balustrade, topped by 140 travertine saint
  statues to ~22.2 m) with pedimented temple-front end pavilions.
- Twin diverging straight corridor arms (Braccio di Costantino north, Braccio di
  Carlo Magno south) linking the hemicycles westward across Piazza Retta to the
  flanks of Maderno's Basilica facade.
- Central 41 m Vatican Egyptian Obelisk (red granite shaft on travertine/bronze
  pedestal, erected 1586 by Domenico Fontana) flanked north and south by the
  twin travertine fountains (Maderno 1613, Bernini 1675).
- Open piazza pavement is left to the terrain (no bright flat apron).

Mid-1944 state:
- Standing completely intact (neutral Vatican City; Via della Conciliazione had
  already been opened in 1936-37, removing the medieval Spina di Borgo).
- Authored as a separate second landmark entry alongside ``st-peters-basilica``.

Wave 43U (model-only polish): the travertine is capped at <= 0.43 linear RGB
(0.415 body, 0.425 trim) matching the basilica, the twin hemicycles keep their
four-row LOD0 / two-row LOD1 Tuscan orders while the solid parapet becomes a
turned-post balustrade with a continuous top rail at LOD0/1, the 140 rooftop
saints gain pedestal/robe/head silhouettes, a dark passage ceiling deepens the
shadow between the column rows, and the twin fountains gain upper bowls and jet
finials. Obelisk, hemicycle radii, heading and every footing datum are unchanged.

Terrain height source note:
- Runtime europe-1944 uses 50 m ``apennines-north-1944``. Across Piazza San
  Pietro, the centre obelisk sits at 20.96 m MSL and the north hemicycle at
  19.5..24.2 m MSL, while the south hemicycle climbs the Gianicolo skirt to
  24.1..35.6 m MSL and Piazza Retta rises west toward the Basilica (32..38 m).
- Anchored at ``grade = (-8.5, 0.0)`` (Obelisk / Piazza floor ~21 m); the south
  hemicycle and west Bracci corridors follow the sampled apennines-north-1944
  slope with deep below-grade footings (BASE = -12.0 m) so neither arm buries
  or floats.

OSM anchor: relation/10044166 (Piazza San Pietro, 170.626 x 199.714 m, heading
78.6377 deg) framing both curved colonnade footprints way/149958437 (south) and
relation/12043628 (north) in pinned centro-261204.osm.pbf.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_st_peters_colonnade.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (170.626, 199.714)
BASE = -12.0


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _arc_quad(m, cx, cy, r_in, r_out, a0, a1, z0, z1, mat):
    """Curved ring segment prism between angles a0..a1 and radii r_in..r_out."""
    lo = [
        (cx + r_out * math.cos(a0), cy + r_out * math.sin(a0), z0),
        (cx + r_out * math.cos(a1), cy + r_out * math.sin(a1), z0),
        (cx + r_in * math.cos(a1), cy + r_in * math.sin(a1), z0),
        (cx + r_in * math.cos(a0), cy + r_in * math.sin(a0), z0),
    ]
    hi = [(p[0], p[1], z1) for p in lo]
    m.prism(lo, hi, mat)


def _hemicycle(m, cx, cy, sign_y, lod, trav, trav_warm, trim, roof, footing, void):
    """One sweeping Bernini 4-row Tuscan colonnade hemicycle (north: +1, south: -1)."""
    r_in, r_out = 75.5, 95.8
    # Arc angle in radians: north runs from 21 deg to 159 deg; south from -159 deg to -21 deg
    a_start = math.radians(21.0) if sign_y > 0 else math.radians(-159.0)
    a_end = math.radians(159.0) if sign_y > 0 else math.radians(-21.0)
    n_bays = (32, 20, 12)[lod]
    da = (a_end - a_start) / n_bays
    col_s = (8, 6, 4)[lod]

    def ground_lift(a):
        # North hemicycle is flat at ~21 m MSL (lift = 0..1 m);
        # South hemicycle rides the Gianicolo skirt rising up to ~29.5 m MSL (+8 m lift).
        if sign_y > 0:
            return 0.6 * math.sin(a)
        return 2.0 + 6.8 * abs(math.sin(a))

    # 1. Stepped travertine podium + deep retaining footings + continuous entablature & roof
    for k in range(n_bays):
        a0 = a_start + k * da
        a1 = a_start + (k + 1) * da
        am = 0.5 * (a0 + a1)
        zl = ground_lift(am)
        # Retaining wall & stepped travertine floor plinth
        _arc_quad(m, cx, cy, r_in - 1.2, r_out + 1.2, a0, a1, BASE, zl, footing)
        _arc_quad(m, cx, cy, r_in - 0.8, r_out + 0.8, a0, a1, zl, zl + 1.2, trav_warm)
        # Continuous curved entablature (architrave + frieze + bold projecting cornice)
        _arc_quad(m, cx, cy, r_in - 0.4, r_out + 0.4, a0, a1, zl + 14.6, zl + 17.6, trav)
        _arc_quad(m, cx, cy, r_in - 1.1, r_out + 1.1, a0, a1, zl + 17.2, zl + 18.2, trim)
        if lod < 2:
            # Open turned-post parapet balustrade with a continuous top rail
            _arc_quad(m, cx, cy, r_in - 0.3, r_in + 1.1, a0, a1, zl + 18.2, zl + 18.46, trim)
            _arc_quad(m, cx, cy, r_out - 1.1, r_out + 0.3, a0, a1, zl + 18.2, zl + 18.46, trim)
            _arc_quad(m, cx, cy, r_in - 0.3, r_in + 1.1, a0, a1, zl + 19.28, zl + 19.6, trim)
            _arc_quad(m, cx, cy, r_out - 1.1, r_out + 0.3, a0, a1, zl + 19.28, zl + 19.6, trim)
            nb = 3 if lod == 0 else 2
            for kb in range(nb):
                ab = a0 + da * (kb + 0.5) / nb
                cb, sb = math.cos(ab), math.sin(ab)
                for rb in (r_in + 0.38, r_out - 0.38):
                    bx, by = cx + rb * cb, cy + rb * sb
                    _box(m, bx - 0.14, bx + 0.14, by - 0.14, by + 0.14,
                         zl + 18.46, zl + 19.28, trim)
            _arc_quad(m, cx, cy, r_in + 1.0, r_out - 1.0, a0, a1, zl + 18.0, zl + 18.32, roof)
        else:
            # Solid parapet for the far LOD
            _arc_quad(m, cx, cy, r_in - 0.3, r_in + 1.2, a0, a1, zl + 18.2, zl + 19.6, trim)
            _arc_quad(m, cx, cy, r_out - 1.2, r_out + 0.3, a0, a1, zl + 18.2, zl + 19.6, trim)
            _arc_quad(m, cx, cy, r_in + 1.0, r_out - 1.0, a0, a1, zl + 17.8, zl + 19.2, roof)
        # Deep shadowed passage ceiling behind the column rows
        if lod < 2:
            _arc_quad(m, cx, cy, r_in + 1.0, r_out - 1.0, a0, a1, zl + 13.9, zl + 14.12, void)

    # 2. Four concentric radial rows of colossal Tuscan travertine columns (LOD0: 4 rows,
    #    LOD1: 2 outer/inner rows, LOD2: solid inner/outer colonnade piers)
    rows = (r_in + 1.4, r_in + 6.8, r_out - 6.8, r_out - 1.4) if lod == 0 else (
        (r_in + 1.4, r_out - 1.4) if lod == 1 else (r_in + 2.0, r_out - 2.0)
    )
    for k in range(n_bays + 1):
        a = a_start + k * da
        zl = ground_lift(a)
        ca, sa = math.cos(a), math.sin(a)
        # Every 8th bay & end bays carry heavier square temple-front piers (Bernini rhythm!)
        is_pier = (k in (0, n_bays, n_bays // 2))
        for rr in rows:
            px, py = cx + rr * ca, cy + rr * sa
            if is_pier:
                _box(m, px - 1.15, px + 1.15, py - 1.15, py + 1.15, zl + 1.2, zl + 14.8, trav)
            else:
                section(m, px, py, [(zl + 1.2, 0.78), (zl + 14.6, 0.66)], trim, col_s)
        # Rooftop travertine saint statues crowning the inner balustrade (Bernini's 140 saints!)
        if lod < 2 and (lod == 0 or k % 2 == 0):
            sx, sy = cx + (r_in + 0.35) * ca, cy + (r_in + 0.35) * sa
            _box(m, sx - 0.58, sx + 0.58, sy - 0.58, sy + 0.58, zl + 19.60, zl + 20.05, trim)
            _box(m, sx - 0.36, sx + 0.36, sy - 0.30, sy + 0.30, zl + 20.05, zl + 22.05, trim)
            if lod == 0:
                _box(m, sx - 0.48, sx + 0.48, sy - 0.34, sy + 0.34, zl + 22.05, zl + 22.45, trim)
                _box(m, sx - 0.19, sx + 0.19, sy - 0.19, sy + 0.19, zl + 22.45, zl + 22.80, trim)

    # 3. Monumental pedimented end pavilions at both tips of the hemicycle (piazza_cc0.jpg left!)
    for a_tip in (a_start, a_end):
        zl = ground_lift(a_tip)
        ca, sa = math.cos(a_tip), math.sin(a_tip)
        tx, ty = -sa, ca
        # Pediment ridge running radially across the 20.3 m colonnade width
        r_mid = 0.5 * (r_in + r_out)
        p_in = (cx + (r_in - 0.8) * ca, cy + (r_in - 0.8) * sa)
        p_out = (cx + (r_out + 0.8) * ca, cy + (r_out + 0.8) * sa)
        p_mid = (cx + r_mid * ca, cy + r_mid * sa)
        w_ped = 2.6
        v = [
            (p_in[0] - tx * w_ped, p_in[1] - ty * w_ped, zl + 18.2),
            (p_out[0] - tx * w_ped, p_out[1] - ty * w_ped, zl + 18.2),
            (p_mid[0] - tx * w_ped, p_mid[1] - ty * w_ped, zl + 22.4),
            (p_in[0] + tx * w_ped, p_in[1] + ty * w_ped, zl + 18.2),
            (p_out[0] + tx * w_ped, p_out[1] + ty * w_ped, zl + 18.2),
            (p_mid[0] + tx * w_ped, p_mid[1] + ty * w_ped, zl + 22.4),
        ]
        st = len(m.verts)
        m.verts.extend(v)
        m.add_faces(st, [(0, 1, 2), (3, 5, 4), (0, 3, 4, 1), (1, 4, 5, 2), (2, 5, 3, 0)], trim)


def _braccio_wing(m, sign_y, lod, trav, trav_warm, trim, roof, void, footing):
    """Straight diverging corridor wing linking each hemicycle west to Maderno's facade."""
    # Runs from x = -84 (hemicycle west tip) to x = -194 (Maderno's facade flanks!)
    # Slight divergence matching Bernini's Piazza Retta perspective trick
    x0, x1 = -194.0, -83.0
    y_in0, y_in1 = sign_y * 54.5, sign_y * 56.5
    w_arm = 11.5
    n_seg = (10, 6, 4)[lod]
    for k in range(n_seg):
        t0, t1 = k / n_seg, (k + 1) / n_seg
        xa, xb = x0 + (x1 - x0) * t0, x0 + (x1 - x0) * t1
        ya = y_in0 + (y_in1 - y_in0) * t0
        yb = y_in0 + (y_in1 - y_in0) * t1
        # Smoothly sloped roof & entablature from hemicycle tip up to Basilica facade (no steps!)
        z_tip = 4.44 if sign_y < 0 else 0.22
        za = 13.0 * (1.0 - t0) + z_tip * t0
        zb = 13.0 * (1.0 - t1) + z_tip * t1
        zm = 0.5 * (za + zb)
        if sign_y > 0:
            lo = [(xa, ya, BASE), (xb, yb, BASE), (xb, yb + w_arm, BASE), (xa, ya + w_arm, BASE)]
            hi_p = [(xa, ya, za), (xb, yb, zb), (xb, yb + w_arm, zb), (xa, ya + w_arm, za)]
            hi_w = [(xa, ya, za + 17.6), (xb, yb, zb + 17.6), (xb, yb + w_arm, zb + 17.6), (xa, ya + w_arm, za + 17.6)]
            hi_r = [(xa, ya, za + 19.0), (xb, yb, zb + 19.0), (xb, yb + w_arm, zb + 19.0), (xa, ya + w_arm, za + 19.0)]
        else:
            lo = [(xa, ya - w_arm, BASE), (xb, yb - w_arm, BASE), (xb, yb, BASE), (xa, ya, BASE)]
            hi_p = [(xa, ya - w_arm, za), (xb, yb - w_arm, zb), (xb, yb, zb), (xa, ya, za)]
            hi_w = [(xa, ya - w_arm, za + 17.6), (xb, yb - w_arm, zb + 17.6), (xb, yb, zb + 17.6), (xa, ya, za + 17.6)]
            hi_r = [(xa, ya - w_arm, za + 19.0), (xb, yb - w_arm, zb + 19.0), (xb, yb, zb + 19.0), (xa, ya, za + 19.0)]
        m.prism(lo, hi_p, footing)
        m.prism(hi_p, hi_w, trav)
        m.prism(hi_w, hi_r, roof)
        # Inner Piazza Retta facade pilasters & windows (LOD0/1)
        if lod < 2:
            xm = 0.5 * (xa + xb)
            ym = 0.5 * (ya + yb)
            _box(m, xm - 1.6, xm + 1.6, ym - 0.35, ym + 0.35, zm + 2.0, zm + 12.0, void)
            _box(m, xm - 0.55, xm + 0.55, ym - 0.45, ym + 0.45, zm + 18.8, zm + 21.8, trim)


def _obelisk_and_fountains(m, cx, cy, lod, trav, trim, granite, bronze, gold):
    """41 m Vatican Egyptian Obelisk at (-8.5, 0.0) & twin Baroque fountains at (-8.5, ±44.0)."""
    # 1. Vatican Egyptian Obelisk (piazza_cc0.jpg right foreground!)
    #    Stepped travertine platform + inscribed pedestal (z = BASE..10.5 m)
    _box(m, cx - 5.2, cx + 5.2, cy - 5.2, cy + 5.2, BASE, 1.4, trav)
    _box(m, cx - 3.6, cx + 3.6, cy - 3.6, cy + 3.6, 1.4, 3.0, trim)
    _box(m, cx - 2.4, cx + 2.4, cy - 2.4, cy + 2.4, 3.0, 9.8, trav)
    _box(m, cx - 2.8, cx + 2.8, cy - 2.8, cy + 2.8, 9.6, 10.6, trim)
    # Bronze astragal/lions collar (z = 10.6..11.8 m)
    _box(m, cx - 1.8, cx + 1.8, cy - 1.8, cy + 1.8, 10.6, 11.8, bronze)
    # Tapered red Aswan granite obelisk shaft (25.5 m tall: z = 11.8..36.2 m + pyramidion to 37.8 m)
    m.block(cx, cy, 11.8, 2.7, 2.7, 24.4, granite, top=(1.75, 1.75))
    m.block(cx, cy, 36.2, 1.75, 1.75, 1.6, granite, top=(0.15, 0.15))
    # Bronze mounts + Chigi star & Papal cross reaching 41.0 m!
    section(m, cx, cy, [(37.6, 0.55), (38.8, 0.45), (39.3, 0.15)], bronze, 6)
    m.beam((cx, cy, 39.0), (cx, cy, 41.2), 0.16, gold, sides=4)
    m.beam((cx, cy - 0.7, 40.4), (cx, cy + 0.7, 40.4), 0.14, gold, sides=4)

    # 2. Twin Baroque Travertine Fountains (Maderno north +44 m, Bernini south -44 m)
    f_segs = (16, 10, 8)[lod]
    for fy, fz in ((cy + 44.0, 0.3), (cy - 44.0, 2.2)):
        section(m, cx, fy, [(BASE, 7.6), (fz + 1.2, 7.4)], trav, f_segs)
        section(m, cx, fy, [(fz + 1.2, 6.2), (fz + 1.8, 6.2)], trim, f_segs)
        section(m, cx, fy, [(fz + 1.6, 1.4), (fz + 4.4, 1.2), (fz + 5.2, 4.2), (fz + 5.8, 3.8)], trim, f_segs)
        section(m, cx, fy, [(fz + 5.6, 0.9), (fz + 7.4, 0.6), (fz + 8.0, 2.0), (fz + 8.3, 0.4)], trav, f_segs)
        # upper bowl, rim and jet finial
        section(m, cx, fy, [(fz + 8.2, 1.10), (fz + 8.6, 2.05), (fz + 9.2, 1.90),
                            (fz + 9.5, 0.55)], trav, f_segs)
        section(m, cx, fy, [(fz + 9.45, 0.34), (fz + 11.0, 0.20)], bronze, 6)


def build(m, lod):
    # Matched to st-peters-basilica travertine palette (piazza_cc0.jpg & colonnade_ccby2.jpg)
    trav = material("Bernini colonnade travertine", (0.415, 0.368, 0.280), 0.86)
    trav_warm = material("Weathered colonnade plinth", (0.350, 0.300, 0.230), 0.90)
    trim = material("Travertine columns and statues", (0.425, 0.392, 0.320), 0.82)
    roof = material("Colonnade terracotta roof", (0.320, 0.140, 0.072), 0.90)
    granite = material("Vatican obelisk red granite", (0.420, 0.335, 0.280), 0.82)
    bronze = material("Weathered Roman bronze", (0.140, 0.170, 0.140), 0.58, 0.48)
    gold = material("Obelisk patinated bronze-gold finial", (0.420, 0.322, 0.100), 0.44, 0.70)
    void = material("Braccio window shadow", (0.042, 0.040, 0.038), 0.97, double_sided=True)
    footing = material("Colonnade retaining footings", (0.280, 0.250, 0.210), 0.96)

    # 1. Twin 4-row Tuscan colonnade hemicycles matching way/149958437 & relation/12043628!
    _hemicycle(m, -8.5, 24.5, +1, lod, trav, trav_warm, trim, roof, footing, void)
    _hemicycle(m, -8.5, -24.5, -1, lod, trav, trav_warm, trim, roof, footing, void)

    # 2. Diverging corridor arms linking hemicycles west to St Peter's facade
    _braccio_wing(m, +1, lod, trav, trav_warm, trim, roof, void, footing)
    _braccio_wing(m, -1, lod, trav, trav_warm, trim, roof, void, footing)

    # 3. 41 m Egyptian Obelisk & twin Maderno/Bernini Baroque fountains
    _obelisk_and_fountains(m, -8.5, 0.0, lod, trav, trim, granite, bronze, gold)


if __name__ == "__main__":
    export("st-peters-colonnade", SIZE, build, grade=(-8.5, 0.0))
