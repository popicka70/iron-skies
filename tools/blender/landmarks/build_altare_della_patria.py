"""Altare della Patria (Vittoriano / Monumento a Vittorio Emanuele II), Rome — mid-1944 state (spec 0010, italy-central-south-1944).

Designed by Giuseppe Sacconi (begun 1885, inaugurated 1911, Tomb of the Unknown
Soldier 1921, crowning bronze Quadrigas installed 1927, completed 1935). Built
in gleaming white Botticino marble against the north slope of the Capitoline
Hill facing Piazza Venezia: 135 m wide, 130 m deep, 70 m to the Propilei
attics, 81 m to the wings of the twin bronze Quadrigas.

Mid-1944 state:
- Standing intact (Rome open city, liberated 4 June 1944).
- Modeled plain as built without flags, banners or modern post-war additions
  (specifically omitting the 2007 glass panoramic elevator on the rear terrace).

Terrain height source note:
- Runtime europe-1944 uses 50 m ``apennines-north-1944``. Across relation/
  1849830, the Capitoline Hill rises from 33.56 m MSL at the Piazza Venezia
  front steps (+Y) up to 47.72 m MSL under the centre/rear (-Y; 19.17 m relief).
- Grounded at Piazza Venezia entrance level ``grade = (-13.0, 68.0)`` (~33.5 m
  MSL, z = 0) with deep podium walls to BASE = -12.0 m so the front stairs meet
  Piazza Venezia flush while the massive monument podium climbs the 14 m
  Capitoline Hill slope naturally with zero burial and zero floating.

OSM anchor: relation/1849830 in pinned centro-261204.osm.pbf (15,892.3 m2,
oriented envelope 150.539 x 161.586 m, heading 67.6725 deg: +X ENE across
facade, +Y NNW toward Piazza Venezia). Monument symmetry axis sits rotated
+5.5 deg inside the MRR frame, verified against OSM building:parts 19432898/99
(twin Propilei) and 19528316/19 (curved Sommoportico).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_altare_della_patria.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (150.539, 161.586)
BASE = -12.0

# Exact outer perimeter from relation/1849830 (ensures exact plan fit on Capitoline slope)
OUTER_RING = [
    (-67.7, 33.9), (-64.1, -4.0), (-71.8, -9.0), (-69.6, -33.3),
    (-75.3, -33.9), (-71.1, -74.7), (-49.9, -77.1), (-44.5, -64.8),
    (37.8, -59.6), (37.9, -80.8), (75.3, -76.3), (75.3, -47.9),
    (72.7, -24.4), (60.0, -25.4), (57.7, 0.4), (51.5, 0.0),
    (47.1, 44.6), (23.4, 42.4), (16.7, 48.1), (8.3, 49.8),
    (5.9, 76.1), (9.0, 80.8), (-37.5, 76.8), (-33.0, 71.8),
    (-30.5, 46.3), (-40.0, 41.5), (-44.5, 36.0),
]

# Symmetry frame inside MRR: origin (-5.0, 0.0), rotated +5.5 deg
OX, OY = -5.0, 0.0
THETA = math.radians(5.5)
CT, ST = math.cos(THETA), math.sin(THETA)


def _pt(u, v, z):
    return (OX + u * CT - v * ST, OY + u * ST + v * CT, z)


def _rbox(m, u0, u1, v0, v1, z0, z1, mat):
    """Axis-aligned box in the monument's +5.5 deg symmetry frame."""
    lo = [_pt(u0, v0, z0), _pt(u1, v0, z0), _pt(u1, v1, z0), _pt(u0, v1, z0)]
    hi = [_pt(u0, v0, z1), _pt(u1, v0, z1), _pt(u1, v1, z1), _pt(u0, v1, z1)]
    m.prism(lo, hi, mat)


def _rcol(m, cu, cv, z0, z1, r0, r1, segs, mat):
    """Vertical tapered column in symmetry frame."""
    lo = [_pt(cu + r0 * math.cos(math.tau * i / segs),
              cv + r0 * math.sin(math.tau * i / segs), z0) for i in range(segs)]
    hi = [_pt(cu + r1 * math.cos(math.tau * i / segs),
              cv + r1 * math.sin(math.tau * i / segs), z1) for i in range(segs)]
    m.prism(lo, hi, mat)


def _pediment_v(m, u0, u1, v0, v1, z0, z_peak, mat_face, mat_roof):
    """Classical triangular temple pediment facing +V (Piazza Venezia) & -V."""
    um = 0.5 * (u0 + u1)
    verts = [
        _pt(u0, v0, z0), _pt(u1, v0, z0), _pt(um, v0, z_peak),
        _pt(u0, v1, z0), _pt(u1, v1, z0), _pt(um, v1, z_peak),
    ]
    st = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(st, [(0, 2, 1), (3, 4, 5)], mat_face)
    m.add_faces(st, [(0, 3, 5, 2), (2, 5, 4, 1)], mat_roof)
    m.add_faces(st, [(1, 4, 3, 0)], mat_face)


def _quadriga(m, cu, cv, z0, lod, bronze, gold):
    """Iconic 15 m dark-patinated bronze Quadriga (four horses + chariot + winged Victory
    reaching z0 + 14.5 m = 81.0 m above Piazza Venezia, vit_front_ccby2.jpg & vit_rear_cc0.jpg!)."""
    # Stepped bronze plinth
    _rbox(m, cu - 4.8, cu + 4.8, cv - 4.2, cv + 4.8, z0, z0 + 1.2, bronze)
    # Four bronze horses abreast facing +V (Piazza Venezia)
    horse_us = (-3.0, -1.0, 1.0, 3.0) if lod < 2 else (-2.0, 2.0)
    for hu in horse_us:
        _rbox(m, cu + hu - 0.55, cu + hu + 0.55, cv + 0.6, cv + 4.4, z0 + 2.8, z0 + 5.6, bronze)
        # Neck & head
        _rbox(m, cu + hu - 0.35, cu + hu + 0.35, cv + 3.6, cv + 5.0, z0 + 5.2, z0 + 7.4, bronze)
        # Legs
        if lod == 0:
            _rbox(m, cu + hu - 0.4, cu + hu + 0.4, cv + 0.8, cv + 1.6, z0 + 1.2, z0 + 3.0, bronze)
            _rbox(m, cu + hu - 0.4, cu + hu + 0.4, cv + 3.4, cv + 4.2, z0 + 1.2, z0 + 3.0, bronze)
    # Chariot body & wheels behind the four horses
    _rbox(m, cu - 3.2, cu + 3.2, cv - 3.6, cv + 0.6, z0 + 1.6, z0 + 5.8, bronze)
    # Tall Winged Victory figure soaring above the chariot (z0 + 5.8..z0 + 14.5 m!)
    _rbox(m, cu - 1.1, cu + 1.1, cv - 2.4, cv - 0.4, z0 + 5.8, z0 + 11.6, bronze)
    _rbox(m, cu - 0.6, cu + 0.6, cv - 1.8, cv - 0.8, z0 + 11.6, z0 + 13.0, gold)
    # Wide sweeping raised bronze Victory wings (unmistakable skyline silhouette!)
    for sgn in (-1.0, 1.0):
        lo = [_pt(cu + sgn * 0.8, cv - 2.0, z0 + 8.5), _pt(cu + sgn * 4.4, cv - 3.2, z0 + 13.0),
              _pt(cu + sgn * 4.4, cv - 2.4, z0 + 13.0), _pt(cu + sgn * 0.8, cv - 1.2, z0 + 8.5)]
        hi = [_pt(cu + sgn * 0.8, cv - 2.0, z0 + 10.6), _pt(cu + sgn * 4.8, cv - 3.2, z0 + 14.6),
              _pt(cu + sgn * 4.8, cv - 2.4, z0 + 14.6), _pt(cu + sgn * 0.8, cv - 1.2, z0 + 10.6)]
        m.prism(lo, hi, bronze)


def _propileo(m, cu, cv, lod, marble, shade, trim, bronze, gold, void):
    """One of the two monumental corner Propilei temple pavilions (z = 33..66.5 m)
    crowned by its bronze Quadriga (apex 81.0 m!)."""
    w, d = 12.2, 12.6
    # Heavy classical plinth supporting the open temple pavilion
    _rbox(m, cu - w - 0.8, cu + w + 0.8, cv - d - 0.8, cv + d + 0.8, 32.0, 35.0, trim)
    # Recessed dark cella core inside the open 4-column front/rear pavilion
    _rbox(m, cu - w + 4.5, cu + w - 4.5, cv - d + 4.5, cv + d - 4.5, 35.0, 52.0, void)
    # 4 colossal Corinthian columns across front (+V) and rear (-V) + corner piers
    col_s = (10, 6, 4)[lod]
    for sgn_v in (-1.0, 1.0):
        vc = cv + sgn_v * (d - 1.6)
        for du in (-9.6, -3.2, 3.2, 9.6):
            _rcol(m, cu + du, vc, 35.0, 51.5, 1.05, 0.92, col_s, trim)
    # Flanking side piers
    for sgn_u in (-1.0, 1.0):
        _rbox(m, cu + sgn_u * (w - 2.2) - 1.8, cu + sgn_u * (w - 2.2) + 1.8,
              cv - d + 3.2, cv + d - 3.2, 35.0, 51.8, marble)
    # Entablature & bold dentil cornice (z = 51.5..55.5 m)
    _rbox(m, cu - w - 1.0, cu + w + 1.0, cv - d - 1.0, cv + d + 1.0, 51.5, 55.2, trim)
    # Crowning triangular temple pediment facing Piazza Venezia (+V) & rear (-V)
    _pediment_v(m, cu - w - 0.8, cu + w + 0.8, cv - d - 0.8, cv + d + 1.0, 55.2, 61.2, marble, shade)
    # Stepped high marble attic pedestal recessed behind the pediments for the Quadriga (z = 59..66.5 m)
    _rbox(m, cu - w + 0.6, cu + w - 0.6, cv - d + 2.2, cv + d - 2.2, 58.0, 63.2, marble)
    _rbox(m, cu - w + 2.0, cu + w - 2.0, cv - d + 3.2, cv + d - 3.2, 63.2, 66.5, trim)
    # Bronze Quadriga reaching 81.0 m!
    _quadriga(m, cu, cv, 66.5, lod, bronze, gold)


def _sommoportico(m, lod, marble, shade, trim, void):
    """Curved 16-column Corinthian Sommoportico colonnade spanning between the twin Propilei
    (u = -38..+38, v = -56..-32, z = 33..60.5 m, vit_front_ccby2.jpg!)."""
    # Gentle concave arc opening toward Piazza Venezia (+V): centre at (0, +24), R_in=58, R_out=74
    cu_arc, cv_arc = 0.0, 22.0
    r_in, r_out = 58.5, 73.5
    # Span angles around -90 deg (south-southeast, -V): -128 deg to -52 deg
    a0 = math.radians(-128.0)
    a1 = math.radians(-52.0)
    n_bays = (16, 12, 8)[lod]
    da = (a1 - a0) / n_bays
    col_s = (10, 6, 4)[lod]

    for k in range(n_bays):
        aa, ab = a0 + k * da, a0 + (k + 1) * da
        # Base stylobate & dark recessed rear colonnade wall
        lo_w = [
            _pt(cu_arc + r_out * math.cos(aa), cv_arc + r_out * math.sin(aa), 32.5),
            _pt(cu_arc + r_out * math.cos(ab), cv_arc + r_out * math.sin(ab), 32.5),
            _pt(cu_arc + (r_out - 5.5) * math.cos(ab), cv_arc + (r_out - 5.5) * math.sin(ab), 32.5),
            _pt(cu_arc + (r_out - 5.5) * math.cos(aa), cv_arc + (r_out - 5.5) * math.sin(aa), 32.5),
        ]
        m.prism(lo_w, [(p[0], p[1], 51.0) for p in lo_w], shade)
        # Deep shadow backing face immediately inside the curved rear wall
        lo_v = [
            _pt(cu_arc + (r_out - 5.4) * math.cos(aa), cv_arc + (r_out - 5.4) * math.sin(aa), 33.5),
            _pt(cu_arc + (r_out - 5.4) * math.cos(ab), cv_arc + (r_out - 5.4) * math.sin(ab), 33.5),
            _pt(cu_arc + (r_out - 6.2) * math.cos(ab), cv_arc + (r_out - 6.2) * math.sin(ab), 33.5),
            _pt(cu_arc + (r_out - 6.2) * math.cos(aa), cv_arc + (r_out - 6.2) * math.sin(aa), 33.5),
        ]
        m.prism(lo_v, [(p[0], p[1], 50.5) for p in lo_v], void)
        # Continuous curved entablature, cornice & high sculptural attic (z = 50.8..59.8 m)
        lo_e = [
            _pt(cu_arc + (r_out + 0.6) * math.cos(aa), cv_arc + (r_out + 0.6) * math.sin(aa), 50.8),
            _pt(cu_arc + (r_out + 0.6) * math.cos(ab), cv_arc + (r_out + 0.6) * math.sin(ab), 50.8),
            _pt(cu_arc + (r_in - 0.8) * math.cos(ab), cv_arc + (r_in - 0.8) * math.sin(ab), 50.8),
            _pt(cu_arc + (r_in - 0.8) * math.cos(aa), cv_arc + (r_in - 0.8) * math.sin(aa), 50.8),
        ]
        m.prism(lo_e, [(p[0], p[1], 54.5) for p in lo_e], trim)
        lo_a = [
            _pt(cu_arc + (r_out - 0.4) * math.cos(aa), cv_arc + (r_out - 0.4) * math.sin(aa), 54.5),
            _pt(cu_arc + (r_out - 0.4) * math.cos(ab), cv_arc + (r_out - 0.4) * math.sin(ab), 54.5),
            _pt(cu_arc + (r_in + 0.4) * math.cos(ab), cv_arc + (r_in + 0.4) * math.sin(ab), 54.5),
            _pt(cu_arc + (r_in + 0.4) * math.cos(aa), cv_arc + (r_in + 0.4) * math.sin(aa), 54.5),
        ]
        m.prism(lo_a, [(p[0], p[1], 59.5) for p in lo_a], marble)
        # Attic crowning balustrade cornice
        m.prism([(p[0], p[1], 59.2) for p in lo_e], [(p[0], p[1], 60.4) for p in lo_e], trim)

    # 16+1 Colossal Fluted Corinthian Marble Columns along the front curve (r = r_in + 1.2)
    for k in range(n_bays + 1):
        a = a0 + k * da
        col_u = cu_arc + (r_in + 1.4) * math.cos(a)
        col_v = cv_arc + (r_in + 1.4) * math.sin(a)
        _rcol(m, col_u, col_v, 33.0, 50.8, 0.92, 0.80, col_s, trim)
        # Marble Region statue standing on attic frieze above each column (LOD0/1)
        if lod < 2 and k < n_bays:
            am = a + 0.5 * da
            su = cu_arc + (r_in - 0.2) * math.cos(am)
            sv = cv_arc + (r_in - 0.2) * math.sin(am)
            _rbox(m, su - 0.65, su + 0.65, sv - 0.65, sv + 0.65, 54.5, 58.6, trim)


def build(m, lod):
    # White Botticino marble calibrated to read bright white in Rome at noon
    # WITHOUT clipping into flat glare (distinctly brighter than Roman travertine).
    marble = material("Botticino white marble", (0.74, 0.72, 0.67), 0.80)
    shade = material("Shaded Botticino marble", (0.61, 0.59, 0.55), 0.86)
    trim = material("Botticino cornice and columns", (0.80, 0.78, 0.73), 0.76)
    bronze = material("Vittoriano patinated bronze", (0.11, 0.14, 0.11), 0.48, 0.56)
    gold = material("Altare della Patria gilded bronze", (0.78, 0.60, 0.18), 0.36, 0.72)
    void = material("Sommoportico shadow recess", (0.052, 0.050, 0.048), 0.96, double_sided=True)
    footing = material("Capitoline marble retaining plinth", (0.48, 0.46, 0.42), 0.92)

    # 1. EXACT OSM PERIMETER FOOTING & LOWER RETAINING BASE (meets Piazza Venezia at z=0!)
    m.prism([(x, y, BASE) for x, y in OUTER_RING], [(x, y, 0.8) for x, y in OUTER_RING], footing)

    # 2. GRAND FRONT PIAZZA VENEZIA STAIRCASE (v = +42..+78, u = -21..+21, z = 0..15 m)
    n_steps = (10, 6, 4)[lod]
    for k in range(n_steps):
        t0, t1 = k / n_steps, (k + 1) / n_steps
        v_front = 77.5 - 32.0 * t0
        v_back = 77.5 - 32.0 * t1
        z_top = 1.0 + 13.5 * t1
        _rbox(m, -21.0, 21.0, v_back, v_front, 0.0, z_top, marble if k % 2 == 0 else shade)
    # Flanking monumental staircase balustrades & bronze entrance sculptural groups (vit_front_ccby2.jpg!)
    for sgn in (-1.0, 1.0):
        _rbox(m, sgn * 22.5 - 2.6, sgn * 22.5 + 2.6, 44.0, 77.5, 0.0, 10.5, marble)
        # Entrance gate pier + bronze group
        _rbox(m, sgn * 23.0 - 3.2, sgn * 23.0 + 3.2, 72.0, 78.5, 0.0, 12.5, trim)
        _rbox(m, sgn * 23.0 - 1.8, sgn * 23.0 + 1.8, 73.5, 77.0, 12.5, 18.5, bronze)

    # 3. FLANKING LOWER FOUNTAIN TERRACES & SIDE WING PAVILIONS (Adriatico & Tirreno)
    #    u = ±24..±62, v = +8..+44
    for sgn in (-1.0, 1.0):
        u_lo = min(sgn * 22.0, sgn * 60.0)
        u_hi = max(sgn * 22.0, sgn * 60.0)
        _rbox(m, u_lo, u_hi, 8.0, 42.0, 0.0, 14.5, marble)
        _rbox(m, u_lo - 0.5, u_hi + 0.5, 7.5, 42.5, 13.8, 15.2, trim)
        # Corner bastion pavilion wings (vit_front_ccby2.jpg right/left middle blocks!)
        pu_lo = min(sgn * 36.0, sgn * 62.0)
        pu_hi = max(sgn * 36.0, sgn * 62.0)
        _rbox(m, pu_lo, pu_hi, 2.0, 34.0, 14.5, 27.5, marble)
        _rbox(m, pu_lo - 0.6, pu_hi + 0.6, 1.4, 34.6, 26.8, 28.4, trim)
        # Tall slender rostral victory column rising beside each outer pavilion (vit_oblique_ccby4.jpg!)
        _rcol(m, sgn * 50.0, 36.5, 14.5, 33.5, 1.0, 0.85, 8 if lod < 2 else 6, trim)
        _rbox(m, sgn * 50.0 - 1.0, sgn * 50.0 + 1.0, 35.5, 37.5, 33.5, 37.5, gold)
        if lod < 2:
            # Classical portal/window bays on front face of flanking wing pavilions
            cu_w = sgn * 49.0
            _rbox(m, cu_w - 3.2, cu_w + 3.2, 33.8, 34.4, 15.5, 22.8, void)
            _rbox(m, cu_w - 3.8, cu_w + 3.8, 33.8, 34.4, 24.0, 26.2, void)

    # 4. ALTARE DELLA PATRIA TERRACE & TOMB OF THE UNKNOWN SOLDIER (u = -28..+28, v = +12..+45)
    _rbox(m, -28.0, 28.0, 10.0, 45.0, 0.0, 22.0, marble)
    _rbox(m, -29.0, 29.0, 9.5, 45.5, 21.2, 22.8, trim)
    # Central projecting Altare della Patria shrine + gilded Dea Roma niche (vit_front_ccby2.jpg!)
    _rbox(m, -10.0, 10.0, 38.0, 47.0, 14.0, 26.5, trim)
    _rbox(m, -3.5, 3.5, 46.5, 47.6, 17.0, 24.8, gold)
    # Sculpted relief frieze band across the Altare wings
    _rbox(m, -35.0, 35.0, 34.0, 42.0, 14.5, 22.5, shade)

    # 5. COLOSSAL BRONZE EQUESTRIAN STATUE OF VITTORIO EMANUELE II (u = 0, v = +16, z = 22..46 m!)
    _rbox(m, -7.2, 7.2, 10.0, 24.0, 22.0, 25.0, trim)
    _rbox(m, -4.6, 4.6, 11.8, 22.2, 25.0, 35.0, marble)
    _rbox(m, -5.2, 5.2, 11.2, 22.8, 34.4, 35.8, trim)
    # Bronze horse & rider (12 m tall!)
    _rbox(m, -1.8, 1.8, 12.6, 21.6, 36.8, 41.2, bronze)
    _rbox(m, -1.2, 1.2, 15.6, 18.8, 41.2, 46.2, bronze)
    _rbox(m, -1.0, 1.0, 20.0, 22.2, 40.5, 44.2, bronze)

    # 6. MASSIVE UPPER CAPITOLINE PODIUM (u = -66..+66, v = -72..+10, z = 0..33.0 m)
    #    Clears the 47.7 m Capitoline Hill crest cleanly (47.7 - 33.5 = +14.2 m < 33.0 m!)
    _rbox(m, -66.0, 66.0, -68.0, 10.0, 0.0, 32.5, marble)
    _rbox(m, -67.0, 67.0, -69.0, 11.0, 31.6, 33.4, trim)
    # Rear terrace wings matching OSM relation/1849830 southern projections
    _rbox(m, -66.0, -40.0, -76.0, -58.0, 0.0, 32.5, shade)
    _rbox(m, 34.0, 68.0, -78.0, -56.0, 0.0, 32.5, shade)
    # Articulated side/rear pilasters along the massive marble podium flanks (LOD0/1)
    if lod < 2:
        for sgn in (-1.0, 1.0):
            for pv in range(-60, 4, 12):
                _rbox(m, sgn * 66.2 - 0.8, sgn * 66.2 + 0.8, pv - 1.2, pv + 1.2, 12.0, 32.0, trim)
                _rbox(m, sgn * 66.1 - 0.4, sgn * 66.1 + 0.4, pv + 4.0, pv + 8.0, 18.0, 26.0, void)

    # 7. ICONIC CURVED 16-COLUMN CORINTHIAN SOMMOPORTICO (z = 33..60.4 m)
    _sommoportico(m, lod, marble, shade, trim, void)

    # 8. TWIN CROWNING CORNER PROPILEI + BRONZE QUADRIGAS (apex 81.0 m!)
    #    Positions matched directly to OSM building:parts 19432899 & 19432898!
    _propileo(m, -47.0, -43.5, lod, marble, shade, trim, bronze, gold, void)
    _propileo(m, +47.0, -43.5, lod, marble, shade, trim, bronze, gold, void)


if __name__ == "__main__":
    export("altare-della-patria", SIZE, build, grade=(-13.0, 68.0))
