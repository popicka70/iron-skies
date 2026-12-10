"""St Peter's Basilica (Basilica di San Pietro), Vatican — mid-1944 state (spec 0010, italy-central-south-1944).

Renaissance/Baroque papal basilica (begun 1506 by Bramante, Greek-cross plan &
dome by Michelangelo 1547-64, dome completed by Giacomo della Porta 1590, Latin-
cross nave & east facade by Carlo Maderno 1607-14). Overall length ~218 m,
facade width 114.7 m (height 45.5 m to attic, 51.5 m with rooftop statues and
Valadier clock gables), dome apex 136.6 m (outer drum ~44 m dia., 16 paired
Corinthian buttress columns, 16-ribbed ogival lead dome, open lantern, bronze
orb and cross), flanked by the Gregorian and Clementine minor cupolas (~66 m).

Mid-1944 state:
- Standing completely intact. Vatican City was a neutral sovereign enclave;
  Rome was declared an open city and liberated on 4 June 1944.
- Bernini's Colonnade is authored as a separate second landmark entry
  (``st-peters-colonnade``) per brief and playbook §4.9 rule 8.

Wave 43U (model-only polish): warm Roman travertine is capped at <= 0.43 linear
RGB (0.415 body, 0.425 trim, 0.350 attic) with the lead dome and terracotta
roofs unchanged; Maderno's facade gains giant Corinthian pilasters between the
round columns, a dentilled pediment base with a tympanum roundel, a turned-post
attic balustrade, and thirteen modelled apostle/Christ silhouettes behind it;
the paired-column drum colonnade is kept on LOD1 as well; the dome, lantern and
minor cupolas keep their exact 136.6 m apex and every footing datum.

Terrain height source note:
- Runtime europe-1944 uses the 50 m ``apennines-north-1944`` mountain patch
  over ``europe-30m-tiles-1944``. Across way/244159210, apennines-north-1944
  spans 32.02..38.20 m MSL (6.18 m slope descending east toward Piazza Retta,
  centre 34.72 m). Uses ``ground_fit = "max_skirt"`` with BASE = -12.0 m so
  the basilica sits level on the Vatican Hill crest while its travertine plinth
  and front Sagrato stairs meet Piazza Retta cleanly without burial or floating.

OSM anchor: way/244159210 in pinned centro-261204.osm.pbf (23,173.4 m2,
oriented envelope 221.358 x 159.897 m, heading 78.9867 deg: +X ENE toward
Maderno's facade and Piazza San Pietro, -X WSW toward the west tribune apse).
Dome position cross-checked against way/117968816 (-28.55, -0.60) and nave
roof against way/1575937053.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_st_peters_basilica.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (221.358, 159.897)
BASE = -12.0  # Deep travertine/retaining footings for 6.2 m Vatican Hill slope


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _gable_roof_x(m, x0, x1, y0, y1, z0, z_ridge, mat_roof, mat_gable):
    """Pitched gable roof with ridge along X."""
    ym = 0.5 * (y0 + y1)
    verts = [
        (x0, y0, z0), (x0, y1, z0), (x0, ym, z_ridge),
        (x1, y0, z0), (x1, y1, z0), (x1, ym, z_ridge),
    ]
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, [(0, 2, 1), (3, 4, 5)], mat_gable)
    m.add_faces(st, [(0, 3, 5, 2), (2, 5, 4, 1)], mat_roof)
    m.add_faces(st, [(1, 4, 3, 0)], mat_gable)


def _hip_roof(m, x0, x1, y0, y1, z0, z1, mat, *, hip_x=None, hip_y=None):
    dx, dy = x1 - x0, y1 - y0
    hx = min(dx * 0.45, dy * 0.48) if hip_x is None else hip_x
    hy = min(dy * 0.45, dx * 0.48) if hip_y is None else hip_y
    lo = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)]
    if dx >= dy:
        ra = (x0 + hx, 0.5 * (y0 + y1), z1)
        rb = (x1 - hx, 0.5 * (y0 + y1), z1)
        m.add([*lo, ra, rb], [(0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4)], mat)
    else:
        ra = (0.5 * (x0 + x1), y0 + hy, z1)
        rb = (0.5 * (x0 + x1), y1 - hy, z1)
        m.add([*lo, ra, rb], [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5)], mat)


def _lathe(m, cx, cy, profile, segs, mat, *, phase=0.0, smooth=True):
    start = len(m.verts)
    for z, r in profile:
        rr = max(0.04, r)
        for i in range(segs):
            a = phase + math.tau * i / segs
            m.verts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), z))
    faces = []
    for k in range(len(profile) - 1):
        r0, r1 = k * segs, (k + 1) * segs
        for i in range(segs):
            j = (i + 1) % segs
            faces.append((r0 + i, r0 + j, r1 + j, r1 + i))
    m.add_faces(start, faces, mat, smooth=smooth)
    top = (len(profile) - 1) * segs
    m.add_faces(start, [tuple(reversed(range(segs))), tuple(range(top, top + segs))], mat)


def _balustrade_run(m, x0, x1, y, z, mat, lod, *, axis="x", height=1.15):
    """Turned-post attic balustrade: plinth, balusters and a moulded top rail."""
    for z0, z1, thick in ((z, z + 0.18, 0.50), (z + height - 0.18, z + height, 0.56)):
        if axis == "x":
            _box(m, x0, x1, y - thick * 0.5, y + thick * 0.5, z0, z1, mat)
        else:
            _box(m, x0 - thick * 0.5, x0 + thick * 0.5, y[0], y[1], z0, z1, mat)
    if lod == 2:
        return
    step = 1.9 if lod == 0 else 3.2
    n = max(2, int(abs(x1 - x0) / step) if axis == "x" else int(abs(y[1] - y[0]) / step))
    for k in range(1, n):
        t = k / n
        if axis == "x":
            bx = x0 + (x1 - x0) * t
            _box(m, bx - 0.13, bx + 0.13, y - 0.13, y + 0.13, z + 0.18, z + height - 0.18, mat)
        else:
            by = y[0] + (y[1] - y[0]) * t
            _box(m, x0 - 0.13, x0 + 0.13, by - 0.13, by + 0.13, z + 0.18, z + height - 0.18, mat)


def _rooftop_figure(m, x, y, z0, h, mat, lod, *, wide=1.35):
    """Simplified standing apostle/Christ silhouette (plinth, robe, shoulders, head)."""
    _box(m, x - wide * 0.55, x + wide * 0.55, y - wide * 0.4, y + wide * 0.4, z0 - 0.25, z0 + 0.30, mat)
    _box(m, x - wide * 0.42, x + wide * 0.42, y - wide * 0.30, y + wide * 0.30, z0 + 0.30, z0 + h * 0.70, mat)
    if lod < 2:
        _box(m, x - wide * 0.58, x + wide * 0.58, y - wide * 0.33, y + wide * 0.33,
             z0 + h * 0.66, z0 + h * 0.82, mat)
        _box(m, x - wide * 0.20, x + wide * 0.20, y - wide * 0.20, y + wide * 0.20,
             z0 + h * 0.82, z0 + h, mat)


def _semicircular_apse(m, cx, cy, r, ang_start, z_eave, z_ridge, lod,
                       trav, trav_warm, trim, roof, void, footing):
    """Colossal semicircular Michelangelo tribune/transept apse with giant pilasters."""
    segs = (16, 10, 6)[lod]
    pts = [(cx, cy)]
    for i in range(segs + 1):
        a = ang_start + math.pi * i / segs
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    m.prism([(x, y, BASE) for x, y in pts], [(x, y, 0.0) for x, y in pts], footing)
    m.prism([(x, y, 0.0) for x, y in pts], [(x, y, z_eave - 8.5) for x, y in pts], trav)
    # Main entablature cornice
    pts_c = [(cx, cy)] + [
        (cx + (r + 1.0) * math.cos(ang_start + math.pi * i / segs),
         cy + (r + 1.0) * math.sin(ang_start + math.pi * i / segs))
        for i in range(segs + 1)
    ]
    m.prism([(x, y, z_eave - 8.8) for x, y in pts_c], [(x, y, z_eave - 6.8) for x, y in pts_c], trim)
    # Attic storey above main cornice (Falda engraving!)
    m.prism([(x, y, z_eave - 6.8) for x, y in pts], [(x, y, z_eave) for x, y in pts], trav_warm)
    m.prism([(x, y, z_eave - 0.8) for x, y in pts_c], [(x, y, z_eave + 0.4) for x, y in pts_c], trim)
    # Conical low Roman terracotta roof over apse
    st = len(m.verts)
    ring = [(x, y, z_eave + 0.4) for x, y in pts[1:]]
    apex = (cx, cy, z_ridge)
    m.verts.extend(ring)
    m.verts.append(apex)
    ai = len(ring)
    faces = [(i, i + 1, ai) for i in range(ai - 1)]
    m.add_faces(st, faces, roof)
    # Giant Corinthian pilasters & two tiers of arched/tabernacle windows (LOD0/1)
    if lod < 2:
        n_bays = 7 if lod == 0 else 4
        for i in range(n_bays + 1):
            a = ang_start + math.pi * i / n_bays
            ca, sa = math.cos(a), math.sin(a)
            px, py = cx + (r + 0.5) * ca, cy + (r + 0.5) * sa
            m.beam((px, py, 2.0), (px, py, z_eave - 8.5), 1.6, trim, sides=4)
        for i in range(n_bays):
            a = ang_start + math.pi * (i + 0.5) / n_bays
            ca, sa = math.cos(a), math.sin(a)
            tx, ty = -sa, ca
            wx, wy = cx + (r + 0.15) * ca, cy + (r + 0.15) * sa
            for z0, z1, hw in ((7.0, 14.5, 1.8), (20.0, 27.5, 1.7), (38.0, 41.8, 1.4)):
                wpts = [
                    (wx - tx * hw, wy - ty * hw), (wx + tx * hw, wy + ty * hw),
                    (wx + tx * hw + ca * 0.4, wy + ty * hw + sa * 0.4),
                    (wx - tx * hw + ca * 0.4, wy - ty * hw + sa * 0.4),
                ]
                m.prism([(x, y, z0) for x, y in wpts], [(x, y, z1) for x, y in wpts], void)


def _minor_cupola(m, cx, cy, z_base, r_drum, h_drum, h_dome, h_lan, lod,
                  trav, trim, lead, gold, void):
    """Gregorian / Clementine octagonal-drum Baroque flanking cupolas (~66 m, dome_cc0.jpg)."""
    segs = (20, 14, 8)[lod]
    # Drum base & shaft
    section(m, cx, cy, [(z_base - 2.0, r_drum + 1.0), (z_base + 1.5, r_drum + 0.8)], trim, segs)
    section(m, cx, cy, [(z_base + 1.5, r_drum), (z_base + h_drum, r_drum)], trav, segs)
    section(m, cx, cy, [(z_base + h_drum - 0.8, r_drum + 0.9), (z_base + h_drum + 0.6, r_drum + 0.9)], trim, segs)
    if lod < 2:
        for i in range(8):
            a = math.tau * i / 8.0
            ca, sa = math.cos(a), math.sin(a)
            m.beam((cx + (r_drum + 0.5) * ca, cy + (r_drum + 0.5) * sa, z_base + 1.5),
                   (cx + (r_drum + 0.5) * ca, cy + (r_drum + 0.5) * sa, z_base + h_drum - 0.5),
                   0.9, trim, sides=4)
            aw = a + math.pi / 8.0
            caw, saw = math.cos(aw), math.sin(aw)
            tx, ty = -saw, caw
            wx, wy = cx + (r_drum + 0.1) * caw, cy + (r_drum + 0.1) * saw
            wpts = [
                (wx - tx * 1.1, wy - ty * 1.1), (wx + tx * 1.1, wy + ty * 1.1),
                (wx + tx * 1.1 + caw * 0.3, wy + ty * 1.1 + saw * 0.3),
                (wx - tx * 1.1 + caw * 0.3, wy - ty * 1.1 + saw * 0.3),
            ]
            m.prism([(x, y, z_base + 3.0) for x, y in wpts],
                    [(x, y, z_base + h_drum - 2.2) for x, y in wpts], void)
    # Ribbed smooth ogival lead dome
    zd = z_base + h_drum + 0.6
    rings = (8, 6, 4)[lod]
    prof = []
    for k in range(rings + 1):
        t = k / rings
        zz = zd + h_dome * math.sin(t * math.pi * 0.5)
        rr = max(0.35, r_drum * (math.cos(t * math.pi * 0.48) ** 0.86))
        prof.append((zz, rr))
    _lathe(m, cx, cy, prof, segs, lead, smooth=True)
    # Lantern + miniature finial
    zl = zd + h_dome - 0.4
    lr = r_drum * 0.28
    section(m, cx, cy, [(zl, lr * 1.15), (zl + 0.8, lr * 1.15)], trim, 8)
    section(m, cx, cy, [(zl + 0.8, lr * 0.85), (zl + h_lan * 0.55, lr * 0.85)], void, 8)
    if lod < 2:
        for i in range(8):
            a = math.tau * i / 8.0
            m.beam((cx + lr * math.cos(a), cy + lr * math.sin(a), zl + 0.6),
                   (cx + lr * math.cos(a), cy + lr * math.sin(a), zl + h_lan * 0.58),
                   0.35, trim, sides=4)
    section(m, cx, cy, [(zl + h_lan * 0.55, lr * 1.1), (zl + h_lan * 0.92, 0.25)], lead, 8)
    m.beam((cx, cy, zl + h_lan * 0.85), (cx, cy, zl + h_lan + 1.8), 0.16, gold, sides=4)


def _michelangelo_dome(m, cx, cy, lod, trav, trav_warm, trim, lead, lead_rib, gold, void):
    """Michelangelo / Della Porta 136.6 m Great Dome (exact proportions from dome_cc0.jpg)."""
    segs = (48, 32, 16)[lod]
    r_drum = 21.8

    # 1. Octagonal/circular crossing base plinth rising above main nave roof (z = 44..54.5 m)
    section(m, cx, cy, [(44.0, 27.5), (51.0, 26.8)], trav_warm, 8, math.pi / 8)
    section(m, cx, cy, [(51.0, 24.4), (54.5, 24.0)], trim, segs)

    # 2. Tall cylindrical drum with 16 PAIRED Corinthian column buttresses (z = 54.5..74.5 m)
    section(m, cx, cy, [(54.5, r_drum), (73.5, r_drum)], trav, segs)
    section(m, cx, cy, [(73.2, r_drum + 2.4), (74.8, r_drum + 2.6)], trim, segs)  # grand drum cornice

    n_but = 16
    if lod < 2:
        col_s = 8 if lod == 0 else 6
        for i in range(n_but):
            a = math.tau * i / n_but
            ca, sa = math.cos(a), math.sin(a)
            tx, ty = -sa, ca
            # Projecting radial buttress spur + paired freestanding Corinthian columns (dome_cc0.jpg!)
            bx, by = cx + (r_drum + 1.1) * ca, cy + (r_drum + 1.1) * sa
            bpts = [
                (bx - tx * 1.4 - ca * 1.2, by - ty * 1.4 - sa * 1.2),
                (bx + tx * 1.4 - ca * 1.2, by + ty * 1.4 - sa * 1.2),
                (bx + tx * 1.4 + ca * 1.4, by + ty * 1.4 + sa * 1.4),
                (bx - tx * 1.4 + ca * 1.4, by - ty * 1.4 + sa * 1.4),
            ]
            m.prism([(x, y, 54.5) for x, y in bpts], [(x, y, 73.5) for x, y in bpts], trav_warm)
            for side in (-1.0, 1.0):
                ccx = cx + (r_drum + 2.5) * ca + tx * side * 0.95
                ccy = cy + (r_drum + 2.5) * sa + ty * side * 0.95
                section(m, ccx, ccy, [(54.5, 0.56), (73.2, 0.48)], trim, col_s)
            # Tall arched drum window centered between buttress spurs
            aw = a + math.pi / n_but
            caw, saw = math.cos(aw), math.sin(aw)
            wtx, wty = -saw, caw
            wx, wy = cx + (r_drum + 0.12) * caw, cy + (r_drum + 0.12) * saw
            hw = 1.85
            wpts = [
                (wx - wtx * hw, wy - wty * hw), (wx + wtx * hw, wy + wty * hw),
                (wx + wtx * hw + caw * 0.45, wy + wty * hw + saw * 0.45),
                (wx - wtx * hw + caw * 0.45, wy - wty * hw + saw * 0.45),
            ]
            m.prism([(x, y, 57.5) for x, y in wpts], [(x, y, 68.8) for x, y in wpts], void)
            # Window pediment hood above each drum window (dome_cc0.jpg!)
            ppts = [
                (wx - wtx * (hw + 0.5), wy - wty * (hw + 0.5)),
                (wx + wtx * (hw + 0.5), wy + wty * (hw + 0.5)),
                (wx + wtx * (hw + 0.5) + caw * 0.85, wy + wty * (hw + 0.5) + saw * 0.85),
                (wx - wtx * (hw + 0.5) + caw * 0.85, wy - wty * (hw + 0.5) + saw * 0.85),
            ]
            m.prism([(x, y, 68.8) for x, y in ppts], [(x, y, 70.6) for x, y in ppts], trim)

    # 3. High Attic Garland Frieze above Drum Cornice (z = 74.8..81.2 m)
    section(m, cx, cy, [(74.8, r_drum + 0.2), (80.5, r_drum)], trav, segs)
    section(m, cx, cy, [(80.2, r_drum + 0.8), (81.4, r_drum + 0.8)], trim, segs)

    # 4. Tall Ribbed Ogival Pale-Lead Dome (z = 81.4..113.2 m, smooth, non-folding!)
    #    Della Porta's iconic raised ovoid profile (taller than a hemisphere!)
    zd0 = 81.4
    h_dome = 31.8
    rings = (14, 10, 6)[lod]
    prof = []
    for k in range(rings + 1):
        t = k / rings
        # Smooth pointed ogival profile: cosine^0.78 keeps broad shoulders & gentle pointed crown
        zz = zd0 + h_dome * math.sin(t * math.pi * 0.5)
        rr = max(4.2, r_drum * (math.cos(t * math.pi * 0.485) ** 0.78))
        prof.append((zz, rr))
    _lathe(m, cx, cy, prof, segs, lead, smooth=True)

    # 16 Bold Travertine/Lead Ribs curving up the dome to the lantern collar!
    if lod < 2:
        n_ribs = 16 if lod == 0 else 8
        for i in range(n_ribs):
            a = math.tau * i / n_ribs
            ca, sa = math.cos(a), math.sin(a)
            pts = [(cx + (rr + 0.35) * ca, cy + (rr + 0.35) * sa, zz) for zz, rr in prof]
            for p0, p1 in zip(pts, pts[1:]):
                m.beam(p0, p1, 0.82, lead_rib, depth=0.65, sides=4)
        # 3 tiers of dormer lucarne hoods on LOD0 (very visible in dome_cc0.jpg!)
        if lod == 0:
            for tier_k in (3, 6, 9):
                zz_l, rr_l = prof[tier_k]
                for i in range(16):
                    a = math.tau * (i + 0.5) / 16.0
                    ca, sa = math.cos(a), math.sin(a)
                    lx, ly = cx + (rr_l + 0.45) * ca, cy + (rr_l + 0.45) * sa
                    _box(m, lx - 0.65, lx + 0.65, ly - 0.65, ly + 0.65, zz_l - 0.5, zz_l + 1.35, trim)

    # 5. Tall Open Travertine Lantern + Conical Spire + Bronze Orb & Cross -> 136.6 m!
    zl = 112.8
    r_lan = 5.2
    lan_s = (16, 12, 8)[lod]
    section(m, cx, cy, [(zl, r_lan + 1.2), (zl + 1.8, r_lan + 1.0)], trim, lan_s)
    section(m, cx, cy, [(zl + 1.8, r_lan * 0.76), (zl + 12.2, r_lan * 0.74)], void, lan_s)
    if lod < 2:
        for i in range(16 if lod == 0 else 8):
            a = math.tau * i / (16 if lod == 0 else 8)
            ca, sa = math.cos(a), math.sin(a)
            m.beam((cx + r_lan * ca, cy + r_lan * sa, zl + 1.6),
                   (cx + (r_lan - 0.15) * ca, cy + (r_lan - 0.15) * sa, zl + 12.4),
                   0.78, trim, sides=4)
    # Lantern entablature + stepped conical spire (125.0..131.0 m)
    section(m, cx, cy, [(124.8, r_lan + 0.8), (126.2, r_lan + 0.9)], trim, lan_s)
    section(m, cx, cy, [(126.2, r_lan * 0.82), (128.5, r_lan * 0.50), (131.0, 0.95)], lead_rib, lan_s)
    # Gilded bronze ball (2.5 m dia., 131.0..133.5 m) + Cross reaching 136.6 m!
    _lathe(m, cx, cy, [
        (131.0, 0.7), (131.6, 1.25), (132.3, 1.35), (133.0, 1.15), (133.6, 0.35)
    ], 10 if lod < 2 else 6, gold, smooth=True)
    m.beam((cx, cy, 133.4), (cx, cy, 136.6), 0.28, gold, sides=4)
    m.beam((cx, cy - 1.15, 135.4), (cx, cy + 1.15, 135.4), 0.24, gold, sides=4)


def _maderno_facade(m, lod, trav, trav_warm, trim, void, footing):
    """Carlo Maderno's 117.6 m x 45.5 m east facade (+X = +110.6 m, piazza_cc0.jpg)."""
    xf = 110.6
    x_back = 87.5
    y0, y1 = -60.2, 57.1
    ym = 0.5 * (y0 + y1)  # -1.55 m

    # Deep footings + broad three-flight travertine Sagrato entrance steps descending east
    _box(m, x_back, xf, y0, y1, BASE, 0.0, footing)
    _box(m, x_back, xf, y0, y1, 0.0, 36.5, trav)  # main facade body
    # Bold projecting main entablature & inscription frieze (z = 34.5..38.0 m)
    _box(m, x_back, xf + 1.8, y0 - 0.8, y1 + 0.8, 34.5, 38.0, trim)
    # High attic storey (z = 38.0..45.5 m) + crowning balustrade cornice
    _box(m, x_back, xf + 0.5, y0, y1, 38.0, 44.8, trav_warm)
    _box(m, x_back, xf + 1.4, y0 - 0.6, y1 + 0.6, 44.5, 45.8, trim)

    # Central triangular pediment over the 4 central bays (y = -22.5..+19.5, z = 37.8..44.8 m)
    py0, py1 = ym - 21.0, ym + 21.0
    pverts = [
        (xf + 0.4, py0, 37.8), (xf + 0.4, py1, 37.8), (xf + 0.4, ym, 44.6),
        (xf + 2.2, py0, 37.8), (xf + 2.2, py1, 37.8), (xf + 2.2, ym, 44.6),
    ]
    st = len(m.verts)
    m.verts.extend(pverts)
    m.add_faces(st, [(3, 4, 5)], trav)
    m.add_faces(st, [(0, 2, 1)], trav)
    m.add_faces(st, [(0, 3, 5, 2), (2, 5, 4, 1)], trim)
    m.add_faces(st, [(1, 4, 3, 0)], trim)
    if lod < 2:
        # dentil course under the pediment base and a shallow tympanum roundel
        for k in range(26 if lod == 0 else 13):
            y_d = py0 + (py1 - py0) * (k + 0.5) / (26 if lod == 0 else 13)
            _box(m, xf + 2.18, xf + 2.40, y_d - 0.22, y_d + 0.22, 37.58, 37.84, trim)
        _box(m, xf + 2.22, xf + 2.48, ym - 1.45, ym + 1.45, 40.10, 43.35, trim)
        _box(m, xf + 2.44, xf + 2.58, ym - 1.05, ym + 1.05, 40.55, 42.90, trav_warm)
        _box(m, xf + 2.54, xf + 2.62, ym - 0.38, ym + 0.38, 41.10, 42.35, void)

    # Twin Valadier Clock Gables flanking the ends of Maderno's facade (piazza_cc0.jpg!)
    for cy_clk in (y0 + 10.5, y1 - 10.5):
        _box(m, xf - 2.0, xf + 0.8, cy_clk - 6.8, cy_clk + 6.8, 45.6, 51.0, trav)
        _box(m, xf - 1.2, xf + 1.2, cy_clk - 3.6, cy_clk + 3.6, 51.0, 53.0, trim)
        if lod < 2:
            # Dark clock dial face
            _box(m, xf + 0.6, xf + 1.05, cy_clk - 1.9, cy_clk + 1.9, 46.6, 50.0, void)

    # 8 Colossal Corinthian Columns + 4 corner pilasters across the 117 m facade (piazza_cc0.jpg!)
    if lod < 2:
        col_s = 10 if lod == 0 else 6
        col_ys = [-56.0, -44.0, -35.0, -24.0, -14.5, -6.5, 3.5, 11.5, 21.0, 32.0, 41.0, 53.0]
        for cy_c in col_ys:
            section(m, xf + 1.1, cy_c, [(1.5, 1.35), (34.5, 1.18)], trim, col_s)
        # Giant Corinthian pilasters between the round columns, on the same order
        for cy_p in (-50.0, -39.5, -29.5, -19.2, -10.5, -1.5, 7.5, 16.2, 26.5, 36.5, 47.0):
            _box(m, xf + 0.35, xf + 1.06, cy_p - 0.56, cy_p + 0.56, 1.45, 34.45, trim)
            _box(m, xf + 0.30, xf + 1.18, cy_p - 0.68, cy_p + 0.68, 33.75, 34.45, trav_warm)
            _box(m, xf + 0.32, xf + 1.14, cy_p - 0.64, cy_p + 0.64, 1.45, 2.05, trav_warm)
        # 5 main recessed dark entrance portals + Benediction Loggia balcony openings
        for by in (-29.5, -19.2, -10.5, -1.5, 7.5, 16.2, 26.5):
            bw = 2.6 if abs(by + 1.5) < 1.0 else 2.0
            _box(m, xf - 0.4, xf + 0.45, by - bw, by + bw, 0.5, 13.5, void)
            _box(m, xf - 0.4, xf + 0.45, by - bw * 0.85, by + bw * 0.85, 18.0, 26.5, void)
        # End archways (Arco delle Campane south & north passage)
        for ay in (-49.8, 47.0):
            _box(m, xf - 0.5, xf + 0.5, ay - 3.6, ay + 3.6, 0.5, 15.0, void)
            _box(m, xf - 0.4, xf + 0.45, ay - 2.4, ay + 2.4, 19.5, 27.5, void)
        # Attic rectangular windows
        for ay in (-39.5, -29.5, -19.2, 16.2, 26.5, 36.5):
            _box(m, xf + 0.2, xf + 0.75, ay - 1.5, ay + 1.5, 39.6, 43.2, void)

    # 13 Colossal Rooftop Statues behind a turned-post attic balustrade
    _balustrade_run(m, xf + 1.46, None, (y0 - 0.1, y1 + 0.1), 45.80, trim, lod,
                    axis="y", height=1.22)
    if lod < 2:
        statue_ys = [-35.0, -29.0, -23.0, -17.0, -11.0, -6.0, -1.5, 3.0, 8.0, 14.0, 20.0, 26.0, 32.0]
        for sy in statue_ys:
            h_s = 6.2 if abs(sy + 1.5) < 1.0 else 5.5
            _rooftop_figure(m, xf + 0.28, sy, 45.60, h_s, trim, lod, wide=1.30)


def build(m, lod):
    # Warm honey-cream Roman travertine + pale silver-grey lead dome + weathered
    # Roman terracotta roofs + gilded bronze orb/cross (calibrated from dome_cc0.jpg
    # & piazza_cc0.jpg, toned for noon-sun game lighting).
    trav = material("Roman Vatican travertine", (0.415, 0.368, 0.280), 0.86)
    trav_warm = material("Weathered travertine attic", (0.350, 0.300, 0.230), 0.88)
    trim = material("Travertine cornice and columns", (0.425, 0.392, 0.320), 0.82)
    lead = material("St Peters lead dome", (0.270, 0.280, 0.300), 0.62, 0.24)
    lead_rib = material("Dome travertine-lead ribs", (0.370, 0.350, 0.310), 0.66, 0.14)
    roof = material("Roman terracotta basilica roof", (0.310, 0.135, 0.070), 0.90)
    gold = material("Papal patinated bronze-gold orb and cross", (0.420, 0.322, 0.100), 0.44, 0.70)
    void = material("Window and loggia shadow", (0.042, 0.040, 0.038), 0.97, double_sided=True)
    footing = material("Vatican travertine footings", (0.280, 0.250, 0.210), 0.96)

    # 1. CENTRAL GREEK-CROSS SQUARE MASS (supporting the Great Dome & 4 corner chapels)
    #    x = -84.0..+28.0, y = -54.5..+54.5 (matches way/244159210 shoulders!)
    _box(m, -84.0, 28.0, -54.0, 54.0, BASE, 0.0, footing)
    _box(m, -84.0, 28.0, -54.0, 54.0, 0.0, 36.5, trav)
    _box(m, -84.8, 28.8, -54.8, 54.8, 35.8, 37.8, trim)
    _box(m, -84.0, 28.0, -54.0, 54.0, 37.8, 43.5, trav_warm)
    _box(m, -84.6, 28.6, -54.6, 54.6, 43.0, 44.2, trim)
    # South sacristy covered passageways (low roofed gallery links to Sacristia, way/44522478)
    for px0, px1 in ((-4.5, 0.8), (23.3, 28.4)):
        _box(m, px0, px1, -74.5, -53.8, BASE, 19.0, trav_warm)
        _hip_roof(m, px0 - 0.3, px1 + 0.3, -74.8, -53.5, 19.0, 21.8, roof, hip_y=2.5)
    # Corner nave/transept shoulder chapels
    _box(m, 28.0, 52.4, -50.2, -38.0, BASE, 35.5, trav)
    _hip_roof(m, 28.0, 52.4, -50.2, -38.0, 35.5, 39.2, roof, hip_x=4.0)
    _box(m, 25.0, 48.8, 38.0, 49.4, BASE, 35.5, trav)
    _hip_roof(m, 25.0, 48.8, 38.0, 49.4, 35.5, 39.2, roof, hip_x=4.0)
    # Giant pilasters & window bays on the 4 corner square outer flanks (eliminates blank walls!)
    if lod < 2:
        for sgn_y, yw in ((-1.0, -54.0), (1.0, 54.0)):
            for bx in (-78.0, -68.0, 4.0, 14.0, 22.0):
                m.beam((bx, yw + sgn_y * 0.5, 2.0), (bx, yw + sgn_y * 0.5, 35.8), 1.5, trim, sides=4)
            for wx in (-73.0, -63.0, 9.0, 18.0):
                _box(m, wx - 1.8, wx + 1.8, yw + sgn_y * 0.1 - 0.3, yw + sgn_y * 0.1 + 0.3, 8.0, 16.0, void)
                _box(m, wx - 1.8, wx + 1.8, yw + sgn_y * 0.1 - 0.3, yw + sgn_y * 0.1 + 0.3, 21.0, 29.0, void)
        for wy in (-46.0, -36.0, 36.0, 46.0):
            m.beam((-84.5, wy, 2.0), (-84.5, wy, 35.8), 1.5, trim, sides=4)
        for wy in (-41.0, 41.0):
            _box(m, -84.3, -83.8, wy - 2.0, wy + 2.0, 8.0, 16.0, void)
            _box(m, -84.3, -83.8, wy - 2.0, wy + 2.0, 21.0, 29.0, void)

    # 2. THREE COLOSSAL SEMICIRCULAR APSE EXEDRAE (West, North, South — exact OSM!)
    #    West Tribune Apse (-X): centre (-82.5, 0.0), r = 28.1 m -> reaches x = -110.6 m
    _semicircular_apse(m, -82.5, 0.0, 28.1, math.pi * 0.5, 44.0, 49.5, lod,
                       trav, trav_warm, trim, roof, void, footing)
    #    North Transept Apse (+Y): centre (-28.5, +51.8), r = 28.1 m -> reaches y = +79.9 m
    _semicircular_apse(m, -28.5, 51.8, 28.1, 0.0, 44.0, 49.5, lod,
                       trav, trav_warm, trim, roof, void, footing)
    #    South Transept Apse (-Y): centre (-28.5, -51.8), r = 28.1 m -> reaches y = -79.9 m
    _semicircular_apse(m, -28.5, -51.8, 28.1, math.pi, 44.0, 49.5, lod,
                       trav, trav_warm, trim, roof, void, footing)

    # 3. LONG EAST LATIN-CROSS NAVE & SIDE AISLES (x = +28.0..+88.0, y = -39.5..+38.3)
    _box(m, 28.0, 88.0, -39.4, 38.3, BASE, 0.0, footing)
    _box(m, 28.0, 88.0, -39.4, 38.3, 0.0, 36.5, trav)
    _box(m, 27.5, 88.5, -40.0, 38.9, 35.8, 37.8, trim)
    _box(m, 28.0, 88.0, -39.4, 38.3, 37.8, 43.2, trav_warm)
    # Separate pitched terracotta roofs over the Latin-cross arms (never one flat slab!)
    # Main high nave barrel-vault roof (way/1575937053: x=-93..+88, y=-13..+16, z=44..54 m!)
    _gable_roof_x(m, -92.0, 88.0, -14.5, 15.5, 44.0, 54.0, roof, trav_warm)
    # Cross transept roof ridge along Y (tucked neatly inside apse radius)
    _hip_roof(m, -42.5, -14.5, -52.0, 52.0, 44.0, 52.2, roof, hip_y=12.0)
    # Side aisle low hipped roofs north & south of the nave
    _hip_roof(m, 28.0, 88.0, -39.4, -14.5, 43.2, 46.8, roof, hip_x=6.0)
    _hip_roof(m, 28.0, 88.0, 15.5, 38.3, 43.2, 46.8, roof, hip_x=6.0)
    # Four corner quadrant roofs around the crossing square
    for qx0, qx1 in ((-83.5, -43.5), (-13.5, 28.0)):
        for qy0, qy1 in ((-53.5, -14.5), (15.5, 53.5)):
            _hip_roof(m, qx0, qx1, qy0, qy1, 43.8, 47.2, roof, hip_x=6.0)

    # Flank giant pilasters & windows along the south & north nave walls (LOD0/1)
    if lod < 2:
        for sgn, yw in ((-1.0, -39.4), (1.0, 38.3)):
            for bx in range(34, 86, 12):
                m.beam((bx, yw + sgn * 0.5, 2.0), (bx, yw + sgn * 0.5, 36.0), 1.5, trim, sides=4)
                _box(m, bx + 3.5, bx + 7.5, yw + sgn * 0.1 - 0.3, yw + sgn * 0.1 + 0.3, 8.0, 16.0, void)
                _box(m, bx + 3.5, bx + 7.5, yw + sgn * 0.1 - 0.3, yw + sgn * 0.1 + 0.3, 22.0, 30.0, void)

    # 4. MADERNO'S MONUMENTAL EAST FACADE (x = +87.5..+110.6, y = -60.2..+57.1)
    _maderno_facade(m, lod, trav, trav_warm, trim, void, footing)

    # 5. TWO ICONIC FLANKING MINOR CUPOLAS (Gregorian NE & Clementine SE, ~66 m, dome_cc0.jpg!)
    _minor_cupola(m, 5.0, 33.0, 44.0, 7.6, 8.5, 8.2, 6.2, lod, trav, trim, lead, gold, void)
    _minor_cupola(m, 5.0, -34.0, 44.0, 7.6, 8.5, 8.2, 6.2, lod, trav, trim, lead, gold, void)
    # Two smaller western corner octagonal cupolas (~57 m, visible in Falda side view)
    _minor_cupola(m, -61.0, 33.0, 44.0, 5.8, 5.5, 5.5, 4.2, lod, trav, trim, lead, gold, void)
    _minor_cupola(m, -61.0, -34.0, 44.0, 5.8, 5.5, 5.5, 4.2, lod, trav, trim, lead, gold, void)

    # 6. MICHELANGELO / DELLA PORTA 136.6 m GREAT DOME (exact OSM way/117968816 centre!)
    _michelangelo_dome(m, -28.55, -0.60, lod, trav, trav_warm, trim, lead, lead_rib, gold, void)


if __name__ == "__main__":
    export("st-peters-basilica", SIZE, build, grade=(108.0, -1.5))
