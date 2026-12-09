"""Altare della Patria (Vittoriano / Monumento a Vittorio Emanuele II), Rome — mid-1944 state (spec 0010, italy-central-south-1944).

Designed by Giuseppe Sacconi (begun 1885, inaugurated 1911, Tomb of the Unknown
Soldier 1921, crowning bronze Quadrigas installed 1927, completed 1935). Built
in gleaming white Botticino marble against the north slope of the Capitoline
Hill facing Piazza Venezia: 135 m wide, 130 m deep, 70 m to the Propilei
attics, 81 m to the wings of the twin bronze Quadrigas.

Round 43 (wave 43E, model-only polish) rebuilds the monument inside the
unchanged relation/1849830 placement, 68 deg heading, -12.0 m footing and
81.1 m quadriga apex.  The stepped podium and grand stair gain balustraded
cheeks; the curved 16-column Sommoportico gains fluted Corinthian shafts,
bases, capitals, a dentilled entablature, a coffered soffit and a sculptured
attic frieze with standing figures; the twin Propilei gain peripteral
Corinthian porticoes, coffered ceilings, pediment tympana, acroteria and
fully modelled bronze Winged Victory quadrigae; the central Altare / Tomb of
the Unknown Soldier gains carved relief panels and the gilded Dea Roma niche;
and the Victor Emmanuel II equestrian group is rebuilt on its sculpted
plinth.  The white Botticino marble is capped at 0.43 linear RGB so noon
sunlight never clips.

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
from masonry import figure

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
    """Vertical tapered column in the symmetry frame."""
    lo = [_pt(cu + r0 * math.cos(math.tau * i / segs),
              cv + r0 * math.sin(math.tau * i / segs), z0) for i in range(segs)]
    hi = [_pt(cu + r1 * math.cos(math.tau * i / segs),
              cv + r1 * math.sin(math.tau * i / segs), z1) for i in range(segs)]
    m.prism(lo, hi, mat)


def _column(m, cu, cv, z0, z1, r, stone, trim, lod, *, capital=True):
    """Fluted Corinthian column: Attic base, tapered shaft, acanthus capital."""
    segs = (10, 8, 6)[lod]
    # Plinth and moulded Attic base, tapered shaft, acanthus bell and abacus.
    _rcol(m, cu, cv, z0, z0 + 0.68, r * 1.34, r * 0.98, segs, trim)
    _rcol(m, cu, cv, z0 + 0.68, z1 - 0.72, r * 0.98, r * 0.80, segs, stone)
    if capital:
        _rcol(m, cu, cv, z1 - 0.72, z1 - 0.20, r * 0.80, r * 1.28, segs, trim)
        _rbox(m, cu - r * 1.42, cu + r * 1.42, cv - r * 1.42, cv + r * 1.42,
              z1 - 0.20, z1, trim)
        if lod == 0:
            for i in range(6):
                a = math.tau * i / 6
                rr = r * 0.93
                m.beam(_pt(cu + rr * math.cos(a), cv + rr * math.sin(a), z0 + 0.95),
                       _pt(cu + rr * 0.86 * math.cos(a), cv + rr * 0.86 * math.sin(a), z1 - 0.85),
                       0.055, trim, sides=4)
            for i in range(2):
                a = math.tau * i / 2 + math.pi / 2
                px = cu + r * 1.14 * math.cos(a)
                pv = cv + r * 1.14 * math.sin(a)
                _rbox(m, px - 0.18, px + 0.18, pv - 0.18, pv + 0.18,
                      z1 - 0.64, z1 - 0.26, trim)


def _balustrade(m, u0, v0, u1, v1, z, height, stone, trim, lod, *, spacing=1.5):
    """A run of turned balusters between a bottom and top rail."""
    length = math.hypot(u1 - u0, v1 - v0)
    if lod >= 1:
        # Reduced LODs keep a solid parapet; the balusters are a near-view detail.
        du = 0.20
        dx, dy = (u1 - u0) / max(length, 1e-6), (v1 - v0) / max(length, 1e-6)
        _rbox(m, min(u0, u1) - (abs(dy) * du), max(u0, u1) + abs(dy) * du,
              min(v0, v1) - abs(dx) * du, max(v0, v1) + abs(dx) * du,
              z + 0.10, z + height - 0.10, stone)
        a, b = _pt(u0, v0, z + height - 0.10), _pt(u1, v1, z + height - 0.10)
        m.beam(a, b, 0.30, trim, depth=0.38)
        return
    n = max(1, round(length / spacing))
    for i in range(n):
        t = (i + 0.5) / n
        u = u0 + (u1 - u0) * t
        v = v0 + (v1 - v0) * t
        _rcol(m, u, v, z + 0.12, z + height - 0.14, 0.105, 0.072, 5, stone)
    a, b = _pt(u0, v0, z + 0.04), _pt(u1, v1, z + 0.04)
    m.beam(a, b, 0.26, trim, depth=0.32)
    a, b = _pt(u0, v0, z + height - 0.10), _pt(u1, v1, z + height - 0.10)
    m.beam(a, b, 0.30, trim, depth=0.38)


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


def _horse(m, cu, cv, z, bronze, lod, *, leg_z=None):
    """One bronze quadriga horse, abreast of its three companions."""
    if leg_z is None:
        leg_z = z + 0.55
    # Body, chest and haunches.
    _rbox(m, cu - 0.30, cu + 0.30, cv + 1.3, cv + 3.8, z + 2.15, z + 3.55, bronze)
    _rbox(m, cu - 0.36, cu + 0.36, cv + 3.1, cv + 4.1, z + 2.45, z + 3.75, bronze)
    # Neck and head, tossed forward.
    _rbox(m, cu - 0.24, cu + 0.24, cv + 3.8, cv + 4.5, z + 3.35, z + 4.95, bronze)
    _rbox(m, cu - 0.18, cu + 0.18, cv + 4.25, cv + 5.05, z + 4.55, z + 5.25, bronze)
    # Ears and mane crest.
    for sgn in (-1.0, 1.0):
        _rbox(m, cu + sgn * 0.10 - 0.06, cu + sgn * 0.10 + 0.06, cv + 4.55, cv + 4.72,
              z + 5.18, z + 5.55, bronze)
    _rbox(m, cu - 0.14, cu + 0.14, cv + 3.65, cv + 4.45, z + 4.75, z + 5.05, bronze)
    # Four legs with joints and hooves.
    for du in (-0.20, 0.20):
        for dv, top in ((1.55, z + 2.35), (3.35, z + 2.45)):
            _rbox(m, cu + du - 0.11, cu + du + 0.11, cv + dv - 0.10, cv + dv + 0.10,
                  leg_z, top, bronze)
            _rbox(m, cu + du - 0.09, cu + du + 0.09, cv + dv - 0.08, cv + dv + 0.08,
                  leg_z + 0.50, leg_z + 0.90, bronze)
            _rbox(m, cu + du - 0.115, cu + du + 0.115, cv + dv - 0.09, cv + dv + 0.12,
                  leg_z - 0.07, leg_z + 0.13, bronze)
    # Tail.
    m.beam(_pt(cu, cv + 1.55, z + 3.30), _pt(cu, cv + 0.95, z + 2.10), 0.14,
           bronze, sides=5, end_width=0.06)


def _quadriga(m, cu, cv, z0, lod, bronze, gold):
    """Bronze Quadriga: four horses, chariot and winged Victory to 81.1 m."""
    # Stepped bronze plinth and inscribed base.
    _rbox(m, cu - 4.8, cu + 4.8, cv - 4.2, cv + 4.8, z0, z0 + 1.2, bronze)
    _rbox(m, cu - 4.3, cu + 4.3, cv - 3.7, cv + 4.3, z0 + 1.2, z0 + 1.55, gold)
    # Four horses abreast, facing +V (Piazza Venezia).
    horse_us = (-3.0, -1.0, 1.0, 3.0) if lod < 2 else (-2.0, 2.0)
    for hu in horse_us:
        _horse(m, cu + hu, cv, z0 + 1.55, bronze, lod, leg_z=z0 + 1.2)
    # Chariot body, wheels and axle behind the team.
    _rbox(m, cu - 3.2, cu + 3.2, cv - 3.6, cv + 0.6, z0 + 2.85, z0 + 6.7, bronze)
    _rbox(m, cu - 3.35, cu + 3.35, cv - 3.8, cv - 3.45, z0 + 3.1, z0 + 5.9, gold)
    for sgn in (-1.0, 1.0):
        _rcol(m, cu + sgn * 3.25, cv - 2.2, z0 + 1.20, z0 + 1.45, 0.95, 0.95, 12,
              bronze)
        _rcol(m, cu + sgn * 3.25, cv - 2.2, z0 + 1.45, z0 + 1.56, 0.42, 0.42, 8, gold)
        m.beam(_pt(cu + sgn * 3.25, cv - 2.2, z0 + 1.40),
               _pt(cu + sgn * 3.0, cv - 2.2, z0 + 3.0), 0.22, bronze, sides=5)
    # Winged Victory standing on the chariot.
    _rbox(m, cu - 1.15, cu + 1.15, cv - 2.7, cv - 0.1, z0 + 6.7, z0 + 12.9, bronze)
    _rbox(m, cu - 0.55, cu + 0.55, cv - 1.9, cv - 0.7, z0 + 12.9, z0 + 14.0, bronze)
    _rcol(m, cu, cv - 1.3, z0 + 13.95, z0 + 14.35, 0.42, 0.30, 8, gold)
    # Sweeping raised wings, the crowning 81.1 m silhouette.
    for sgn in (-1.0, 1.0):
        lo = [_pt(cu + sgn * 0.8, cv - 2.0, z0 + 8.5), _pt(cu + sgn * 4.4, cv - 3.2, z0 + 13.0),
              _pt(cu + sgn * 4.4, cv - 2.4, z0 + 13.0), _pt(cu + sgn * 0.8, cv - 1.2, z0 + 8.5)]
        hi = [_pt(cu + sgn * 0.8, cv - 2.0, z0 + 10.6), _pt(cu + sgn * 4.8, cv - 3.2, z0 + 14.6),
              _pt(cu + sgn * 4.8, cv - 2.4, z0 + 14.6), _pt(cu + sgn * 0.8, cv - 1.2, z0 + 10.6)]
        m.prism(lo, hi, bronze)
        # Feathered lower wing plate.
        if lod < 2:
            m.beam(_pt(cu + sgn * 1.2, cv - 1.6, z0 + 9.2),
                   _pt(cu + sgn * 3.9, cv - 2.9, z0 + 12.4), 0.45, bronze, sides=5,
                   end_width=0.18)
    if lod < 2:
        # Palm branch and laurel wreath.
        m.beam(_pt(cu - 0.3, cv - 1.0, z0 + 12.3), _pt(cu - 2.4, cv - 1.0, z0 + 14.2),
               0.10, gold, sides=4, end_width=0.05)
        _rcol(m, cu, cv - 1.2, z0 + 13.8, z0 + 14.35, 0.55, 0.40, 10, gold)


def _propileo(m, cu, cv, lod, marble, shade, trim, bronze, gold, void):
    """One of the two monumental corner Propilei temple pavilions (z = 33..66.5 m)
    crowned by its bronze Quadriga (apex 81.0 m!)."""
    w, d = 12.2, 12.6
    # Heavy classical plinth supporting the open temple pavilion.
    _rbox(m, cu - w - 0.8, cu + w + 0.8, cv - d - 0.8, cv + d + 0.8, 32.0, 35.0, trim)
    # Recessed dark cella core inside the open peripteral pavilion.
    _rbox(m, cu - w + 4.5, cu + w - 4.5, cv - d + 4.5, cv + d - 4.5, 35.0, 52.0, void)
    # Four fluted Corinthian columns across the front (+V) and rear (-V).
    for sgn_v in (-1.0, 1.0):
        vc = cv + sgn_v * (d - 1.6)
        for du in (-9.6, -3.2, 3.2, 9.6):
            _column(m, cu + du, vc, 35.0, 51.5, 1.02, marble, trim, lod)
        # Engaged side pilasters.
        for du in (-w + 2.2, w - 2.2):
            _rbox(m, cu + du - 0.95, cu + du + 0.95, cv - d + 3.0, cv + d - 3.0,
                  35.0, 51.4, marble)
            _rbox(m, cu + du - 1.15, cu + du + 1.15, cv - d + 2.8, cv + d - 2.8,
                  50.9, 51.6, trim)
    # Entablature: architrave, sculpted frieze and dentilled cornice.
    _rbox(m, cu - w - 1.0, cu + w + 1.0, cv - d - 1.0, cv + d + 1.0, 51.5, 53.3, trim)
    _rbox(m, cu - w - 0.9, cu + w + 0.9, cv - d - 0.9, cv + d + 0.9, 53.3, 54.4, shade)
    _rbox(m, cu - w - 1.1, cu + w + 1.1, cv - d - 1.1, cv + d + 1.1, 54.4, 55.2, trim)
    if lod == 0:
        for du in range(-16, 17, 2):
            _rbox(m, cu + du * 0.70 - 0.16, cu + du * 0.70 + 0.16,
                  cv + d + 0.72, cv + d + 1.12, 54.35, 54.85, trim)
            _rbox(m, cu + du * 0.70 - 0.16, cu + du * 0.70 + 0.16,
                  cv - d - 1.12, cv - d - 0.72, 54.35, 54.85, trim)
    # Coffered portico soffit and cella door.
    if lod < 2:
        for du in (-7.0, -4.0, 0.0, 4.0, 7.0):
            _rbox(m, cu + du - 1.25, cu + du + 1.25, cv - d + 4.6, cv + d - 4.6,
                  51.35, 51.50, void)
        _rbox(m, cu - 1.5, cu + 1.5, cv - d + 4.35, cv - d + 4.7, 35.0, 44.0, void)
    # Crowning triangular pediment facing both Piazza Venezia (+V) and rear (-V).
    _pediment_v(m, cu - w - 0.8, cu + w + 0.8, cv - d - 0.8, cv + d + 1.0, 55.2, 61.2,
                marble, shade)
    if lod < 2:
        # Tympanum relief and acroteria.
        for sgn_v in (-1.0, 1.0):
            _rcol(m, cu, cv + sgn_v * (d + 0.85), 55.3, 58.2, 1.55, 0.70, 8, shade)
            for du in (-10.0, 10.0):
                _rcol(m, cu + du, cv + sgn_v * (d + 0.62), 55.2, 57.4, 0.42, 0.12, 6,
                      trim)
    # Stepped high marble attic pedestal behind the pediments for the Quadriga.
    _rbox(m, cu - w + 0.6, cu + w - 0.6, cv - d + 2.2, cv + d - 2.2, 58.0, 63.2, marble)
    _rbox(m, cu - w + 2.0, cu + w - 2.0, cv - d + 3.2, cv + d - 3.2, 63.2, 66.5, trim)
    # Bronze Quadriga reaching 81.0 m.
    _quadriga(m, cu, cv, 66.5, lod, bronze, gold)


def _sommoportico(m, lod, marble, shade, trim, void):
    """Curved 16-column Corinthian Sommoportico colonnade spanning between the twin
    Propilei (u = -38..+38, v = -56..-32, z = 33..60.5 m)."""
    # Gentle concave arc opening toward Piazza Venezia (+V): centre at (0, +24).
    cu_arc, cv_arc = 0.0, 22.0
    r_in, r_out = 58.5, 73.5
    a0 = math.radians(-128.0)
    a1 = math.radians(-52.0)
    n_bays = (16, 12, 8)[lod]
    da = (a1 - a0) / n_bays

    for k in range(n_bays):
        aa, ab = a0 + k * da, a0 + (k + 1) * da
        # Base stylobate and dark recessed rear colonnade wall.
        lo_w = [
            _pt(cu_arc + r_out * math.cos(aa), cv_arc + r_out * math.sin(aa), 32.5),
            _pt(cu_arc + r_out * math.cos(ab), cv_arc + r_out * math.sin(ab), 32.5),
            _pt(cu_arc + (r_out - 5.5) * math.cos(ab), cv_arc + (r_out - 5.5) * math.sin(ab), 32.5),
            _pt(cu_arc + (r_out - 5.5) * math.cos(aa), cv_arc + (r_out - 5.5) * math.sin(aa), 32.5),
        ]
        m.prism(lo_w, [(p[0], p[1], 51.0) for p in lo_w], shade)
        # Deep shadow backing face immediately inside the curved rear wall.
        lo_v = [
            _pt(cu_arc + (r_out - 5.4) * math.cos(aa), cv_arc + (r_out - 5.4) * math.sin(aa), 33.5),
            _pt(cu_arc + (r_out - 5.4) * math.cos(ab), cv_arc + (r_out - 5.4) * math.sin(ab), 33.5),
            _pt(cu_arc + (r_out - 6.2) * math.cos(ab), cv_arc + (r_out - 6.2) * math.sin(ab), 33.5),
            _pt(cu_arc + (r_out - 6.2) * math.cos(aa), cv_arc + (r_out - 6.2) * math.sin(aa), 33.5),
        ]
        m.prism(lo_v, [(p[0], p[1], 50.5) for p in lo_v], void)
        # Continuous curved entablature, cornice and high sculptural attic.
        lo_e = [
            _pt(cu_arc + (r_out + 0.6) * math.cos(aa), cv_arc + (r_out + 0.6) * math.sin(aa), 50.8),
            _pt(cu_arc + (r_out + 0.6) * math.cos(ab), cv_arc + (r_out + 0.6) * math.sin(ab), 50.8),
            _pt(cu_arc + (r_in - 0.8) * math.cos(ab), cv_arc + (r_in - 0.8) * math.sin(ab), 50.8),
            _pt(cu_arc + (r_in - 0.8) * math.cos(aa), cv_arc + (r_in - 0.8) * math.sin(aa), 50.8),
        ]
        m.prism(lo_e, [(p[0], p[1], 52.6) for p in lo_e], trim)
        m.prism([(p[0], p[1], 52.6) for p in lo_e],
                [(p[0], p[1], 53.4) for p in lo_e], shade)          # frieze band
        m.prism([(p[0], p[1], 53.4) for p in lo_e],
                [(p[0], p[1], 54.5) for p in lo_e], trim)
        lo_a = [
            _pt(cu_arc + (r_out - 0.4) * math.cos(aa), cv_arc + (r_out - 0.4) * math.sin(aa), 54.5),
            _pt(cu_arc + (r_out - 0.4) * math.cos(ab), cv_arc + (r_out - 0.4) * math.sin(ab), 54.5),
            _pt(cu_arc + (r_in + 0.4) * math.cos(ab), cv_arc + (r_in + 0.4) * math.sin(ab), 54.5),
            _pt(cu_arc + (r_in + 0.4) * math.cos(aa), cv_arc + (r_in + 0.4) * math.sin(aa), 54.5),
        ]
        m.prism(lo_a, [(p[0], p[1], 59.5) for p in lo_a], marble)
        m.prism([(p[0], p[1], 59.2) for p in lo_e],
                [(p[0], p[1], 60.4) for p in lo_e], trim)
        if lod == 0:
            # Coffered soffit panels.
            am = 0.5 * (aa + ab)
            for rr in (r_in + 3.0, r_out - 1.8):
                px = cu_arc + rr * math.cos(am)
                pv = cv_arc + rr * math.sin(am)
                _rbox(m, px - 0.775, px + 0.775, pv - 0.775, pv + 0.775,
                      50.62, 50.78, void)

    # 16+1 colossal fluted Corinthian columns along the front curve.
    col_s = (10, 6, 4)[lod]
    for k in range(n_bays + 1):
        a = a0 + k * da
        col_u = cu_arc + (r_in + 1.4) * math.cos(a)
        col_v = cv_arc + (r_in + 1.4) * math.sin(a)
        _column(m, col_u, col_v, 33.0, 50.8, 0.90, marble, trim, lod)
        # Standing marble figure on the attic frieze above each bay.
        if lod < 2 and k < n_bays:
            am = a + 0.5 * da
            su = cu_arc + (r_in - 0.2) * math.cos(am)
            sv = cv_arc + (r_in - 0.2) * math.sin(am)
            _statue(m, su, sv, 54.5, 3.9 if lod == 0 else 3.4, trim, lod,
                    pose=(k % 3))
            # Attic pedestal beneath each figure.
            _rbox(m, su - 0.72, su + 0.72, sv - 0.72, sv + 0.72, 54.3, 55.2, trim)
        # Relief metopes on the attic band.
        if lod == 0 and k < n_bays:
            am = a + 0.5 * da
            su = cu_arc + (r_out + 0.65) * math.cos(am)
            sv = cv_arc + (r_out + 0.65) * math.sin(am)
            _rbox(m, su - 0.9, su + 0.9, sv - 0.20, sv + 0.20, 54.7, 57.6, trim)


def _statue(m, u, v, z, h, mat, lod, pose=0):
    """Standing allegorical figure built from tapered carved masses."""
    frame = lambda uu, vv, pp: _pt(u + uu, v + vv, z + pp)
    figure(m, frame, 0.0, 0.0, h, mat, 1 if lod == 0 else 2, pose=pose)


def _equestrian(m, cu, cv, z0, bronze, gold, trim, shade, lod):
    """Victor Emmanuel II equestrian group on its sculpted plinth."""
    # Pedestal with relief panels, cornice and bronze inscription.
    _rbox(m, cu - 7.2, cu + 7.2, cv - 7.0, cv + 7.0, z0, z0 + 3.0, trim)
    _rbox(m, cu - 4.9, cu + 4.9, cv - 4.9, cv + 4.9, z0 + 3.0, z0 + 10.0, trim)
    _rbox(m, cu - 5.3, cu + 5.3, cv - 5.3, cv + 5.3, z0 + 9.4, z0 + 10.1, gold)
    if lod < 2:
        for sgn in (-1.0, 1.0):
            _rbox(m, cu - 3.2, cu + 3.2, cv + sgn * 4.9, cv + sgn * 5.15,
                  z0 + 4.6, z0 + 8.8, bronze)
        _rbox(m, cu - 4.0, cu + 4.0, cv - 0.9, cv + 0.9, z0 + 3.6, z0 + 9.4, shade)
    # Horse: body, neck, head, legs and tail.
    _rbox(m, cu - 1.55, cu + 1.55, cv - 0.5, cv + 4.6, z0 + 11.4, z0 + 15.4, bronze)
    _rbox(m, cu - 1.15, cu + 1.15, cv + 4.1, cv + 6.1, z0 + 14.0, z0 + 18.3, bronze)
    _rbox(m, cu - 0.70, cu + 0.70, cv + 5.8, cv + 8.0, z0 + 17.2, z0 + 19.2, bronze)
    for du, dv in ((-1.15, 0.4), (1.15, 0.4), (-1.15, 3.9), (1.15, 3.9)):
        _rbox(m, cu + du - 0.32, cu + du + 0.32, cv + dv - 0.32, cv + dv + 0.32,
              z0 + 10.0, z0 + 13.2, bronze)
        _rbox(m, cu + du - 0.24, cu + du + 0.24, cv + dv - 0.24, cv + dv + 0.24,
              z0 + 9.1, z0 + 10.6, bronze)
    m.beam(_pt(cu, cv - 0.3, z0 + 15.0), _pt(cu, cv - 2.0, z0 + 11.0), 0.55, bronze,
           sides=5, end_width=0.16)
    # Rider: torso, head, cloak, arms and reins.
    _rbox(m, cu - 0.85, cu + 0.85, cv + 1.3, cv + 3.2, z0 + 15.2, z0 + 18.5, bronze)
    _rbox(m, cu - 0.55, cu + 0.55, cv + 1.7, cv + 2.9, z0 + 18.5, z0 + 20.0, bronze)
    _rbox(m, cu - 1.25, cu + 1.25, cv + 0.9, cv + 1.8, z0 + 14.9, z0 + 18.1, bronze)
    for du in (-1.25, 1.25):
        m.beam(_pt(cu + du, cv + 2.2, z0 + 17.6), _pt(cu + du * 0.5, cv + 5.6, z0 + 17.2),
               0.26, bronze, sides=5, end_width=0.16)
    m.beam(_pt(cu, cv + 2.7, z0 + 19.6), _pt(cu, cv + 2.7, z0 + 21.0), 0.36, gold,
           sides=6, end_width=0.18)


def build(m, lod):
    # White Botticino marble capped at 0.43 linear RGB: reads bright in the
    # Roman noon without clipping to flat glare.
    marble = material("Botticino white marble", (0.405, 0.390, 0.352), 0.84)
    marble_warm = material("Botticino warm ashlar", (0.425, 0.404, 0.360), 0.82)
    shade = material("Shaded Botticino marble", (0.300, 0.290, 0.266), 0.88)
    trim = material("Botticino cornice and columns", (0.428, 0.412, 0.372), 0.79)
    bronze = material("Vittoriano patinated bronze", (0.085, 0.105, 0.086), 0.46,
                      metallic=0.58)
    gold = material("Altare della Patria gilded bronze", (0.425, 0.325, 0.105), 0.36,
                    metallic=0.72)
    void = material("Sommoportico shadow recess", (0.045, 0.044, 0.042), 0.96,
                    double_sided=True)
    footing = material("Capitoline marble retaining plinth", (0.360, 0.340, 0.300), 0.92)

    # 1. EXACT OSM PERIMETER FOOTING & LOWER RETAINING BASE (meets Piazza Venezia at z=0).
    m.prism([(x, y, BASE) for x, y in OUTER_RING],
            [(x, y, 0.8) for x, y in OUTER_RING], footing)
    # Rusticated ashlar cap and shadow reveal at grade.
    m.prism([(x, y, 0.8) for x, y in OUTER_RING],
            [(x, y, 1.15) for x, y in OUTER_RING], trim)

    # 2. GRAND FRONT PIAZZA VENEZIA STAIRCASE (v = +42..+78, u = -21..+21).
    n_steps = (10, 6, 4)[lod]
    for k in range(n_steps):
        t0, t1 = k / n_steps, (k + 1) / n_steps
        v_front = 77.5 - 32.0 * t0
        v_back = 77.5 - 32.0 * t1
        z_top = 1.0 + 13.5 * t1
        _rbox(m, -21.0, 21.0, v_back, v_front, 0.0, z_top,
              marble if k % 2 == 0 else shade)
        if lod == 0:
            # Individual stair nosing with a darker shadow line.
            m.beam(_pt(-21.0, v_front, z_top - 0.10), _pt(21.0, v_front, z_top - 0.10),
                   0.16, trim, depth=0.18)
    # Flanking monumental staircase balustrades and bronze entrance groups.
    for sgn in (-1.0, 1.0):
        _rbox(m, sgn * 22.5 - 2.6, sgn * 22.5 + 2.6, 44.0, 77.5, 0.0, 10.5, marble)
        _balustrade(m, sgn * 22.5, 46.0, sgn * 22.5, 77.0, 10.5, 1.45, marble, trim,
                    lod)
        # Entrance gate pier and bronze sculptural group.
        _rbox(m, sgn * 23.0 - 3.2, sgn * 23.0 + 3.2, 72.0, 78.5, 0.0, 12.5, trim)
        _rbox(m, sgn * 23.0 - 1.8, sgn * 23.0 + 1.8, 73.5, 77.0, 12.5, 18.5, bronze)
        if lod < 2:
            _statue(m, sgn * 23.0, 75.3, 18.5, 3.2, bronze, lod, pose=(1 if sgn > 0 else 0))

    # 3. FLANKING LOWER FOUNTAIN TERRACES AND SIDE WING PAVILIONS (Adriatico/Tirreno).
    for sgn in (-1.0, 1.0):
        u_lo = min(sgn * 22.0, sgn * 60.0)
        u_hi = max(sgn * 22.0, sgn * 60.0)
        _rbox(m, u_lo, u_hi, 8.0, 42.0, 0.0, 14.5, marble)
        _rbox(m, u_lo - 0.5, u_hi + 0.5, 7.5, 42.5, 13.8, 15.2, trim)
        _balustrade(m, u_lo + 1.0, 41.2, u_hi - 1.0, 41.2, 15.2, 1.35, marble, trim,
                    lod)
        # Corner bastion pavilion wings.
        pu_lo = min(sgn * 36.0, sgn * 62.0)
        pu_hi = max(sgn * 36.0, sgn * 62.0)
        _rbox(m, pu_lo, pu_hi, 2.0, 34.0, 14.5, 27.5, marble)
        _rbox(m, pu_lo - 0.6, pu_hi + 0.6, 1.4, 34.6, 26.8, 28.4, trim)
        # Tall slender rostral victory column beside each outer pavilion.
        _column(m, sgn * 50.0, 36.5, 14.5, 33.5, 1.0, marble, trim, lod)
        _rbox(m, sgn * 50.0 - 1.1, sgn * 50.0 + 1.1, 35.4, 37.6, 33.5, 37.5, gold)
        _statue(m, sgn * 50.0, 36.5, 37.5, 3.0, gold, lod, pose=(0 if sgn > 0 else 2))
        if lod < 2:
            # Rostral prows projecting from the column pedestal.
            for v in (35.9, 36.5, 37.1):
                m.beam(_pt(sgn * 50.0 + sgn * 0.4, v, 16.0),
                       _pt(sgn * 50.0 + sgn * 2.5, v, 16.0),
                       0.55, trim, sides=5, end_width=0.12)
            # Classical portal/window bays on the front face of the wings.
            cu_w = sgn * 49.0
            _rbox(m, cu_w - 3.2, cu_w + 3.2, 33.8, 34.4, 15.5, 22.8, void)
            _rbox(m, cu_w - 3.8, cu_w + 3.8, 33.8, 34.4, 24.0, 26.2, void)
            _rbox(m, cu_w - 3.6, cu_w + 3.6, 33.4, 34.0, 22.4, 23.4, trim)
        # Circular fountain basins on the terrace.
        _rcol(m, sgn * 39.0, 26.0, 14.5, 15.4, 3.5, 3.2, (16, 12, 8)[lod], trim)
        if lod == 0:
            _rcol(m, sgn * 39.0, 26.0, 15.4, 16.4, 0.5, 0.2, 8, shade)

    # 4. ALTARE DELLA PATRIA TERRACE AND TOMB OF THE UNKNOWN SOLDIER.
    _rbox(m, -28.0, 28.0, 10.0, 45.0, 0.0, 22.0, marble)
    _rbox(m, -29.0, 29.0, 9.5, 45.5, 21.2, 22.8, trim)
    _balustrade(m, -28.5, 44.5, 28.5, 44.5, 22.8, 1.4, marble, trim, lod)
    # Central projecting Altare shrine and gilded Dea Roma niche.
    _rbox(m, -10.0, 10.0, 38.0, 47.0, 14.0, 26.5, trim)
    _rbox(m, -3.5, 3.5, 46.5, 47.6, 17.0, 24.8, gold)
    _rbox(m, -4.4, 4.4, 46.1, 46.6, 16.4, 17.0, shade)
    # Carved relief panels across the Altare wings.
    _rbox(m, -35.0, 35.0, 34.0, 42.0, 14.5, 22.5, shade)
    if lod < 2:
        for u in (-30.0, -22.5, -15.0, 15.0, 22.5, 30.0):
            _rbox(m, u - 2.6, u + 2.6, 34.15, 34.55, 16.0, 21.2, marble)
            _rbox(m, u - 2.2, u + 2.2, 34.05, 34.25, 16.4, 20.8, void)
        # Tomb slab and bronze wreath.
        _rbox(m, -3.2, 3.2, 38.4, 40.2, 22.0, 22.5, shade)
        _rcol(m, 0.0, 39.3, 22.5, 22.9, 1.1, 0.85, 12, gold)

    # 5. COLOSSAL BRONZE EQUESTRIAN STATUE OF VITTORIO EMANUELE II.
    _equestrian(m, 0.0, 17.0, 22.0, bronze, gold, trim, shade, lod)
    # Flanking sculptural groups on the terrace (winged Victories).
    for sgn in (-1.0, 1.0):
        if lod < 2:
            _statue(m, sgn * 16.0, 37.0, 22.8, 3.4, bronze, lod, pose=(1 if sgn > 0 else 0))

    # 6. MASSIVE UPPER CAPITOLINE PODIUM (u = -66..+66, v = -72..+10, z = 0..33.0 m).
    _rbox(m, -66.0, 66.0, -68.0, 10.0, 0.0, 32.5, marble)
    _rbox(m, -67.0, 67.0, -69.0, 11.0, 31.6, 33.4, trim)
    # Rear terrace wings matching the OSM southern projections.
    _rbox(m, -66.0, -40.0, -76.0, -58.0, 0.0, 32.5, shade)
    _rbox(m, 34.0, 68.0, -78.0, -56.0, 0.0, 32.5, shade)
    # Rusticated plinth and articulated pilasters along the podium flanks.
    if lod < 2:
        for sgn in (-1.0, 1.0):
            for pv in range(-60, 4, 12):
                _rbox(m, sgn * 66.2 - 0.8, sgn * 66.2 + 0.8, pv - 1.2, pv + 1.2,
                      12.0, 32.0, trim)
                _rbox(m, sgn * 66.1 - 0.4, sgn * 66.1 + 0.4, pv + 4.0, pv + 8.0,
                      18.0, 26.0, void)
                if lod == 0:
                    _rbox(m, sgn * 66.5 - 0.9, sgn * 66.5 + 0.9, pv - 1.45, pv + 1.45,
                          27.4, 28.6, trim)
        # Rear retaining-terrace balustrade.
        _balustrade(m, -64.0, -74.0, 32.0, -74.0, 32.5, 1.5, marble, trim, lod)

    # 7. ICONIC CURVED 16-COLUMN CORINTHIAN SOMMOPORTICO (z = 33..60.4 m).
    _sommoportico(m, lod, marble, shade, trim, void)

    # 8. TWIN CROWNING CORNER PROPILEI AND BRONZE QUADRIGAS (apex 81.0 m).
    _propileo(m, -47.0, -43.5, lod, marble, shade, trim, bronze, gold, void)
    _propileo(m, +47.0, -43.5, lod, marble, shade, trim, bronze, gold, void)


if __name__ == "__main__":
    export("altare-della-patria", SIZE, build, grade=(-13.0, 68.0))
