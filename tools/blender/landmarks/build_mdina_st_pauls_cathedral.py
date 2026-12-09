"""St Paul's Metropolitan Cathedral (Katidral ta' San Pawl), Mdina, Malta — mid-1944 state.

Lorenzo Gafa's Baroque cathedral (1696-1705, replacing the medieval Norman cathedral
wrecked in the 1693 Sicily earthquake; elevated to Metropolitan Cathedral in 1944).
Crowns the walled hilltop citadel of Mdina (~198 m MSL):
- Broad Corinthian-pilastered Mannerist/Baroque west facade with central triangular
  pediment, twin circular clock & calendar dials, twin arched belfries with
  bronze bells, corner urn pinnacles, and scrolled Baroque ogee stone spires (~36 m).
- Tall cylindrical/octagonal crossing drum with 8 paired pilasters, 8 windows and
  8 scrolled limestone volute buttresses carrying the iconic red-terracotta-panelled
  hemispherical dome with 8 pale globigerina-limestone ribs and octagonal lantern (~43 m).
- Mid-1944 state: stood intact throughout WWII (Mdina escaped major structural collapse).

OSM anchor: way/27044968 in malta-261204.osm.pbf (1,897.9 m2, oriented envelope
58.266 x 34.126 m, long edge bearing 69.2881 deg: -X WSW main facade facing Misrah
San Pawl, +X ENE choir/apse sloping toward the east bastion, +Y NNW, -Y SSE).
Height source: europe-30m-tiles-1944 (192.31..198.77 m MSL, 6.46 m hilltop slope;
ground_fit = "max_skirt" with -10 m limestone footings).

Round 43M (model-only polish): rusticated ashlar plinth, coursed string bands,
paired Corinthian pilaster bases/capitals, a dentilled broken pediment with corner
acroteria, a framed central window with balustrade, carved triple portals with
arched voids and columned hoods, clock and calendar dials with chapter rings/hands,
balustraded belfry stages with louvred arches and hung bronze bells, scrolled ogee
tower spires with arris ribs and gilded finials, eight deep volute buttresses and
paired pilasters around the drum, dentilled drum cornice, panel rings on the red
ribbed dome, and an open columned lantern cupola.  Footprint, heading, origin and
Grade are unchanged; materials stay colour-only PBR (no embedded textures) and
light limestone/stucco is capped at <=0.43 linear RGB.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 4 --python-exit-code 1 \
      --python tools/blender/landmarks/build_mdina_st_pauls_cathedral.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import column, dome, pediment, section

SIZE = (58.266, 34.126)
BASE = -10.0  # covers the 6.46 m drop from Misrah San Pawl (198.77 m) to east apse (192.31 m)
TAU = math.tau


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _beams_ring(m, cx, cy, z, r, n, w, mat, *, phase=0.0, depth=None):
    """A closed ring of square beams (a moulded torus/cordon)."""
    pts = [(cx + r * math.cos(phase + i * TAU / n),
            cy + r * math.sin(phase + i * TAU / n), z) for i in range(n)]
    for i in range(n):
        m.beam(pts[i], pts[(i + 1) % n], w, mat, depth=depth or w, sides=4)


def _balustrade(m, cx, cy, z, radius, count, mat, lod, *, phase=0.0, y_axis=False):
    """A ring/run of turned stone balusters between a base and a top rail."""
    if lod >= 2:
        return
    # base and top rail as thin box rings
    n = max(16, count * 2)
    base = [(cx + radius * math.cos(phase + i * TAU / n),
             cy + radius * math.sin(phase + i * TAU / n)) for i in range(n)]
    _beams_ring(m, cx, cy, z, radius, n, 0.22, mat)
    _beams_ring(m, cx, cy, z + 1.05, radius, n, 0.20, mat)
    for i in range(count):
        a = phase + i * TAU / count
        x, y = cx + radius * math.cos(a), cy + radius * math.sin(a)
        # vase-shaped baluster: shaft + neck + belly
        m.beam((x, y, z + 0.16), (x, y, z + 0.46), 0.30, mat, sides=6, end_width=0.16)
        m.beam((x, y, z + 0.46), (x, y, z + 0.84), 0.30, mat, sides=6, end_width=0.14)
        m.beam((x, y, z + 0.84), (x, y, z + 1.02), 0.16, mat, sides=4)


def _pilaster(m, x, y, z0, z1, w, mat, cap_mat, lod, *, depth=0.55, round_shaft=False):
    """Corinthian-order pilaster/column with base, shaft and capital."""
    if round_shaft:
        column(m, x, y, z0, z1 - z0, w * 0.5, mat, cap_mat, lod)
        return
    _box(m, x - depth * 0.5, x + depth * 0.5, y - w * 0.5, y + w * 0.5,
         z0, z0 + 0.45, cap_mat)  # base
    _box(m, x - depth * 0.42, x + depth * 0.42, y - w * 0.44, y + w * 0.44,
         z0 + 0.45, z1 - 0.40, mat)  # shaft
    _box(m, x - depth * 0.58, x + depth * 0.58, y - w * 0.58, y + w * 0.58,
         z1 - 0.55, z1 - 0.05, cap_mat)  # capital abacus
    _box(m, x - depth * 0.52, x + depth * 0.52, y - w * 0.52, y + w * 0.52,
         z1 - 0.78, z1 - 0.55, cap_mat)  # acanthus collar
    if lod == 0:
        # fluting relief: three slim vertical ribs on the outer face
        for dy in (-0.24 * w, 0.0, 0.24 * w):
            _box(m, x - depth * 0.45, x - depth * 0.41,
                 y + dy - 0.035, y + dy + 0.035, z0 + 0.55, z1 - 0.85, cap_mat)


def _arched_recess_x(m, xf, y0, z0, w, h, void, trim, lod, *, order=0.0):
    """A semicircular-headed window/portal panel on a west (-X) facing wall."""
    hw = w * 0.5
    spring = z0 + h - hw
    n = 10 if lod == 0 else 7
    pts = [(xf - 0.10, y0 - hw, z0), (xf - 0.10, y0 + hw, z0)]
    pts += [(xf - 0.10, y0 + hw * math.cos(a), spring + hw * math.sin(a))
            for a in (math.pi * i / n for i in range(n + 1))]
    m.add(pts, [tuple(range(len(pts)))], void)
    # moulded surround: jambs and archivolt
    f = xf - 0.17
    m.beam((f, y0 - hw - order, z0), (f, y0 - hw - order, spring), 0.16, trim, sides=4)
    m.beam((f, y0 + hw + order, z0), (f, y0 + hw + order, spring), 0.16, trim, sides=4)
    prev = (f, y0 - hw - order, spring)
    for i in range(1, n + 1):
        a = math.pi * i / n
        p = (f, y0 + (hw + order) * math.cos(a), spring + (hw + order) * math.sin(a))
        m.beam(prev, p, 0.15, trim, sides=4)
        prev = p
    m.beam((f - 0.02, y0 - hw - order, z0), (f - 0.02, y0 + hw + order, z0),
           0.18, trim, sides=4)  # threshold


def _segmental_hood_x(m, xf, y0, z, half, rise, trim, lod):
    """Broken segmental pediment over a portal, with a central cartouche gap."""
    f = xf - 0.20
    n = 5 if lod == 0 else 3
    for side in (-1, 1):
        prev = (f, y0 + side * half, z)
        for i in range(1, n + 1):
            t = i / n
            u = side * (half - (half - 0.35) * t)
            v = z + rise * math.sin(t * math.pi * 0.5)
            p = (f, y0 + u, v)
            m.beam(prev, p, 0.20, trim, sides=4)
            prev = p


def _dial(m, xf, y0, z, r, face, ring, tick, mats, lod, *, calendar=False):
    """Circular clock or calendar dial with chapter ring, marks and hands."""
    n = 16 if lod == 0 else 10
    disc = [(xf - 0.12, y0 + r * math.cos(TAU * i / n), z + r * math.sin(TAU * i / n))
            for i in range(n)]
    m.add(disc, [tuple(range(n))], face)
    # raised outer ring
    _ring_pts = [(y0 + (r + 0.10) * math.cos(TAU * i / n),
                  z + (r + 0.10) * math.sin(TAU * i / n)) for i in range(n)]
    for i in range(n):
        a, b = _ring_pts[i], _ring_pts[(i + 1) % n]
        m.beam((xf - 0.18, a[0], a[1]), (xf - 0.18, b[0], b[1]), 0.13, ring, sides=4)
    if lod >= 2:
        return
    # chapter marks / calendar segments
    marks = 12 if not calendar else 10
    for i in range(marks):
        a = TAU * i / marks
        if calendar:
            u0, v0 = (r + 0.10) * math.cos(a), (r + 0.10) * math.sin(a)
            u1, v1 = (r - 0.55) * math.cos(a), (r - 0.55) * math.sin(a)
            m.beam((xf - 0.20, y0 + u0, z + v0), (xf - 0.20, y0 + u1, z + v1),
                   0.11, tick, sides=4)
        else:
            u0, v0 = (r - 0.12) * math.cos(a), (r - 0.12) * math.sin(a)
            u1, v1 = (r - 0.42) * math.cos(a), (r - 0.42) * math.sin(a)
            m.beam((xf - 0.20, y0 + u0, z + v0), (xf - 0.20, y0 + u1, z + v1),
                   0.075, tick, sides=4)
    # hands
    if not calendar:
        m.beam((xf - 0.22, y0, z - 0.10), (xf - 0.22, y0 + r * 0.10, z + r * 0.62),
               0.10, tick, sides=4)
        m.beam((xf - 0.22, y0, z - 0.10), (xf - 0.22, y0 + r * 0.64, z - r * 0.08),
               0.09, tick, sides=4)
    else:
        m.beam((xf - 0.22, y0, z), (xf - 0.22, y0, z + r * 0.70), 0.10, tick, sides=4)


def _urn(m, x, y, z, s, mat, trim, lod):
    """Baroque corner urn with neck, body and flame finial."""
    _box(m, x - 0.42 * s, x + 0.42 * s, y - 0.42 * s, y + 0.42 * s,
         z, z + 0.20 * s, trim)
    section(m, x, y, [(z + 0.20 * s, 0.34 * s), (z + 0.44 * s, 0.46 * s),
                      (z + 0.86 * s, 0.40 * s), (z + 1.02 * s, 0.24 * s)],
            mat, (10, 8, 6)[lod], phase=math.pi / (10, 8, 6)[lod])
    _box(m, x - 0.16 * s, x + 0.16 * s, y - 0.16 * s, y + 0.16 * s,
         z + 1.02 * s, z + 1.18 * s, trim)
    if lod < 2:
        m.beam((x, y, z + 1.18 * s), (x, y, z + 1.55 * s), 0.16 * s, trim,
               sides=4, end_width=0.03)


def _build_facade_and_towers(m, lod, stone, stone_dark, trim, dial_mat, bronze, void,
                            gold, ashlar):
    """Broad Baroque WSW facade (-X = -29.0 m) and twin scrolled bell towers."""
    xf = -29.05
    xb = -22.25

    # Full-width two-storey Baroque facade block (y = -17.0..+17.0, z = BASE..19.2 m)
    _box(m, xf, xb, -17.0, 17.0, BASE, 0.0, stone_dark)
    _box(m, xf, xb, -17.0, 17.0, 0.0, 10.4, stone)
    _box(m, xf - 0.55, xb + 0.2, -17.3, 17.3, 10.1, 10.9, trim)  # heavy mid-entablature
    _box(m, xf + 0.15, xb, -16.8, 16.8, 10.9, 19.0, stone)
    _box(m, xf - 0.45, xb + 0.2, -17.2, 17.2, 18.7, 19.6, trim)  # upper entablature

    # Rusticated ashlar plinth with block joints, and coursed string bands.
    _box(m, xf - 0.24, xf + 0.15, -17.2, 17.2, 0.0, 1.25, stone_dark)
    if lod < 2:
        njoints = 22 if lod == 0 else 12
        for i in range(njoints):
            y = -16.7 + i * (33.4 / (njoints - 1))
            _box(m, xf - 0.30, xf - 0.20, y - 0.07, y + 0.07, 0.0, 1.25, trim)
        for z in (5.2, 8.0, 14.9, 17.4):
            _box(m, xf - 0.16, xf + 0.10, -17.0, 17.0, z, z + 0.18, ashlar)

    # Corinthian paired pilasters across both storeys.
    if lod < 2:
        for py in (-16.2, -14.8, -8.8, -7.2, -5.6, 5.6, 7.2, 8.8, 14.8, 16.2):
            _pilaster(m, xf - 0.02, py, 0.55, 10.0, 0.84, stone, trim, lod,
                      depth=0.72)
            _pilaster(m, xf - 0.02, py, 11.30, 18.70, 0.76, stone, trim, lod,
                      depth=0.62)

    # Dentilled main entablature.
    if lod < 2:
        n = 30 if lod == 0 else 16
        for i in range(n):
            y = -16.5 + i * (33.0 / (n - 1))
            _box(m, xf - 0.62, xf - 0.36, y - 0.16, y + 0.16, 10.38, 10.78, trim)
            _box(m, xf - 0.50, xf - 0.30, y - 0.14, y + 0.14, 18.95, 19.35, trim)

    # Central broken/triangular pediment (y = -8.0..+8.0, z = 19.5..23.2 m).
    f_front = lambda u, v, p: (xf - 0.12 - p, u, v)
    pediment(m, f_front, 8.0, 19.5, 3.7, stone, trim, depth=0.72)
    if lod < 2:
        # dentils along the raking cornice + acroteria urns
        for i in range(9 if lod == 0 else 5):
            t = (i + 0.5) / (9 if lod == 0 else 5)
            u = -8.0 + 16.0 * t
            v = 19.5 + 3.7 * (1 - abs(u) / 8.0)
            _box(m, xf - 0.80, xf - 0.55, u - 0.18, u + 0.18, v, v + 0.30, trim)
        for u, v in ((0.0, 23.2), (-8.0, 19.7), (8.0, 19.7)):
            _urn(m, xf - 0.45, u, v, 1.15 if abs(u) < 1 else 0.85, stone, trim, lod)
        # central cross finial above the pediment
        m.beam((xf - 0.45, 0.0, 23.1), (xf - 0.45, 0.0, 25.6), 0.16, bronze, sides=4)
        m.beam((xf - 0.45, -0.50, 24.65), (xf - 0.45, 0.50, 24.65), 0.13, bronze, sides=4)

    # Framed central upper window with balustraded balcony and segmental hood.
    if lod < 2:
        _box(m, xf - 0.22, xf + 0.15, -1.55, 1.55, 11.6, 16.9, void)
        for yy in (-1.75, 1.75):
            _box(m, xf - 0.42, xf + 0.10, yy - 0.20, yy + 0.20, 11.4, 16.95, trim)
        _box(m, xf - 0.46, xf + 0.08, -1.95, 1.95, 16.85, 17.35, trim)
        _box(m, xf - 0.50, xf + 0.06, -1.95, 1.95, 11.45, 11.75, trim)
        # balcony + turned balusters
        _box(m, xf - 0.70, xf + 0.15, -2.15, 2.15, 10.95, 11.30, trim)
        for i in range(9 if lod == 0 else 5):
            yy = -1.80 + i * (3.6 / (8 if lod == 0 else 4))
            m.beam((xf - 0.62, yy, 11.30), (xf - 0.62, yy, 11.95), 0.20,
                   trim, sides=6, end_width=0.12)
        _box(m, xf - 0.72, xf + 0.10, -2.15, 2.15, 11.95, 12.12, trim)
        # segmental window hood
        _segmental_hood_x(m, xf, 0.0, 17.35, 2.05, 0.70, trim, lod)

    # Three Baroque portals: central door and two flanking side doors.
    if lod < 2:
        _arched_recess_x(m, xf, 0.0, 0.0, 3.3, 6.2, void, trim, lod, order=0.0)
        for sy in (-12.0, 12.0):
            _arched_recess_x(m, xf, sy, 0.0, 2.1, 4.6, void, trim, lod, order=0.0)
        # central portal columns + entablature + broken segmental hood
        for yy in (-2.35, 2.35):
            _pilaster(m, xf - 0.38, yy, 0.0, 6.3, 0.55, stone, trim, lod,
                      depth=0.55, round_shaft=True)
        _box(m, xf - 0.72, xf + 0.10, -3.25, 3.25, 6.30, 6.75, trim)
        _segmental_hood_x(m, xf - 0.10, 0.0, 6.75, 2.65, 1.05, trim, lod)
        _box(m, xf - 0.80, xf - 0.55, -0.55, 0.55, 7.35, 8.25, trim)
        # baroque coat-of-arms cartouche between the broken hood
        section(m, xf - 0.72, 0.0, [(7.55, 0.60), (7.90, 0.82), (8.30, 0.58),
                                    (8.52, 0.20)], gold if lod == 0 else trim, 10,
                phase=math.pi / 10)
        # side portal hoods
        for sy in (-12.0, 12.0):
            _segmental_hood_x(m, xf - 0.08, sy, 4.95, 1.70, 0.52, trim, lod)
            _box(m, xf - 0.62, xf + 0.05, sy - 1.55, sy + 1.55, 4.55, 4.90, trim)

    # Balustraded attic over the facade between the towers.
    if lod < 2:
        for seg in ((-8.0, -2.9), (2.9, 8.0)):
            y0, y1 = seg
            _box(m, xf - 0.48, xf + 0.10, y0, y1, 19.55, 19.82, trim)
            _box(m, xf - 0.48, xf + 0.10, y0, y1, 20.70, 21.00, trim)
            nbal = 8 if lod == 0 else 5
            for i in range(nbal):
                yy = y0 + 0.35 + i * ((y1 - y0 - 0.7) / (nbal - 1))
                m.beam((xf - 0.42, yy, 19.82), (xf - 0.42, yy, 20.70), 0.20,
                       trim, sides=6, end_width=0.12)

    # Twin Baroque bell towers crowning the facade corners (y = +-12.2 m).
    for sgn in (-1, 1):
        ty = sgn * 12.2
        # Clock on the south tower, calendar on the north tower (both faces shown).
        if lod < 2:
            if sgn > 0:
                _dial(m, xf, ty, 16.8, 1.65, stone_dark, trim, gold, (dial_mat,), lod)
            else:
                _dial(m, xf, ty, 16.8, 1.65, stone_dark, trim, gold, (dial_mat,), lod,
                      calendar=True)
            # small round window above the dial
            _dial(m, xf, ty, 19.0, 0.42, void, trim, trim, (dial_mat,), lod)

        # Belfry stage (z = 19.6..26.8 m) with arched openings and corner scroll piers.
        _box(m, -28.6, -22.6, ty - 3.3, ty + 3.3, 19.6, 26.4, stone)
        _box(m, -28.9, -22.3, ty - 3.6, ty + 3.6, 26.2, 27.1, trim)
        if lod < 2:
            # corner pilasters and belfry arches on all four faces
            for dx in (-2.75, 2.75):
                for dy in (-2.75, 2.75):
                    _pilaster(m, -25.6 + dx, ty + dy, 19.6, 26.2, 0.70,
                              stone, trim, lod, depth=0.60)
            _arched_recess_x(m, -28.60, ty, 20.8, 2.30, 4.8, void, trim, lod)
            _arched_recess_x(m, -22.60, ty, 20.8, 2.30, 4.8, void, trim, lod)
            # louvre slats across the west arch
            for zz in (21.4, 22.3, 23.2, 24.1, 25.0):
                _box(m, -28.72, -28.54, ty - 1.05, ty + 1.05, zz, zz + 0.15, trim)
            # bell yoke + hanging bronze bell in the west arch
            _box(m, -27.95, -27.35, ty - 0.95, ty + 0.95, 25.05, 25.45, bronze)
            section(m, -27.60, ty, [(22.55, 0.72), (23.15, 0.92), (23.75, 0.72),
                                    (24.95, 0.30)], bronze, 8, phase=math.pi / 8)
            # balustraded gallery at the base of the belfry
            _box(m, -28.82, -22.38, ty - 3.72, ty + 3.72, 19.45, 19.78, trim)
            for dx in (-2.55, -0.85, 0.85, 2.55):
                for dy in (-2.55, 2.55):
                    m.beam((-25.6 + dx, ty + dy, 19.78),
                           (-25.6 + dx, ty + dy, 20.62), 0.20, trim,
                           sides=6, end_width=0.12)
            # corner urns at the belfry cornice
            for dx_p in (-2.9, 2.9):
                for dy_p in (-2.9, 2.9):
                    _urn(m, -25.6 + dx_p, ty + dy_p, 27.05, 0.95, stone, trim, lod)

        # Scrolled Baroque ogee/bell-shaped stone spire (z = 27.0..34.4 m)
        section(m, -25.6, ty, [
            (27.0, 2.75), (28.2, 2.45), (29.8, 1.85), (31.8, 1.05),
            (33.4, 0.62), (34.4, 0.18),
        ], trim if lod < 2 else stone, (8, 8, 6)[lod], math.pi / 8)
        if lod < 2:
            # four scrolled volutes at the spire base
            for k in range(4):
                a = math.pi / 4 + k * math.pi / 2
                cx, cy = -25.6 + 2.55 * math.cos(a), ty + 2.55 * math.sin(a)
                ox, oy = -25.6 + 2.95 * math.cos(a), ty + 2.95 * math.sin(a)
                m.beam((cx, cy, 27.05), (ox, oy, 27.55), 0.34, trim, sides=4)
                m.beam((ox, oy, 27.55), (-25.6 + 2.45 * math.cos(a),
                       ty + 2.45 * math.sin(a), 28.55), 0.28, trim, sides=4)
                section(m, -25.6 + 2.72 * math.cos(a), ty + 2.72 * math.sin(a),
                        [(28.35, 0.28), (28.62, 0.16)], trim, 8)
            # eight arris ribs down the ogee
            for k in range(8):
                a = k * TAU / 8
                profile = [(27.1, 2.72), (28.2, 2.42), (29.8, 1.82),
                           (31.8, 1.02), (33.4, 0.60), (34.35, 0.17)]
                for (z0, r0), (z1, r1) in zip(profile, profile[1:]):
                    m.beam((-25.6 + (r0 + 0.10) * math.cos(a),
                            ty + (r0 + 0.10) * math.sin(a), z0),
                           (-25.6 + (r1 + 0.10) * math.cos(a),
                            ty + (r1 + 0.10) * math.sin(a), z1),
                           0.16, trim, sides=4)
            # gilded ball, weathervane cross
            section(m, -25.6, ty, [(34.35, 0.30), (34.65, 0.34), (34.95, 0.20)],
                    gold, 8)
            m.beam((-25.6, ty, 34.9), (-25.6, ty, 37.0), 0.12, bronze, sides=4)
            m.beam((-25.6, ty - 0.45, 35.95), (-25.6, ty + 0.45, 35.95),
                   0.10, bronze, sides=4)


def _build_body_and_red_dome(m, lod, stone, stone_dark, trim, roof_stone, red_dome,
                             bronze, void, gold, ashlar):
    """Latin-cross nave, transepts, NE-cutout choir, octagonal volute drum, red ribbed dome."""
    # 1. Central Nave (x = -22.25..+4.0, y = -8.2..+8.2, wall 18.8 m, low-pitched roof)
    _box(m, -22.25, 29.05, -8.2, 8.2, BASE, 0.0, stone_dark)
    _box(m, -22.25, 29.05, -8.2, 8.2, 0.0, 18.8, stone)
    m.block(3.4, 0.0, 18.8, 51.4, 16.4, 1.8, roof_stone, top=(50.6, 4.0))

    # 2. Side Chapel Aisles (x = -22.25..+2.0, y = +-8.2..+-17.0, z = 0..12.6 m)
    for sgn in (-1, 1):
        y0, y1 = (8.2, 17.0) if sgn > 0 else (-17.0, -8.2)
        _box(m, -22.25, 2.0, y0, y1, BASE, 0.0, stone_dark)
        _box(m, -22.25, 2.0, y0, y1, 0.0, 12.6, stone)
        _box(m, -22.3, 2.1, y0, y1, 12.4, 13.2, trim)

    # 3. Transepts (x = +2.0..+15.6, y = -17.0..+17.0, rising to 18.6 m)
    _box(m, 2.0, 15.6, -17.0, 17.0, BASE, 0.0, stone_dark)
    _box(m, 2.0, 15.6, -17.0, 17.0, 0.0, 18.6, stone)
    m.block(8.8, 0.0, 18.6, 13.6, 34.0, 1.8, roof_stone, top=(3.6, 33.4))

    # 4. East Choir & Sacristy matching exact OSM NE cutout (x = 15.6..29.05)
    _box(m, 15.6, 29.05, -17.0, -8.2, BASE, 12.6, stone)
    _box(m, 15.5, 29.10, -17.05, -8.2, 12.4, 13.2, trim)
    _box(m, 15.6, 29.05, 8.2, 10.55, BASE, 12.6, stone)
    _box(m, 15.5, 29.10, 8.2, 10.60, 12.4, 13.2, trim)

    # Ashlar coursing on the main walls and shallow eaves cornices.
    if lod < 2:
        for z in (4.0, 7.8, 11.4, 15.0):
            _box(m, -22.35, 29.10, -8.32, -8.18, z, z + 0.14, ashlar)
            _box(m, -22.35, 29.10, 8.18, 8.32, z, z + 0.14, ashlar)
        _box(m, -22.30, 29.10, -17.10, -16.92, 12.40, 12.70, trim)
        _box(m, -22.30, 29.10, 16.92, 17.10, 12.40, 12.70, trim)

    # Side chapel windows with stone surrounds (5 per side) and paired buttresses.
    if lod < 2:
        for sgn in (-1, 1):
            yf = sgn * 17.0
            for i in range(5):
                wx = -18.5 + i * 4.2
                _box(m, wx - 1.0, wx + 1.0, yf - 0.12, yf + 0.12, 4.6, 10.0, void)
                for dx in (-1.18, 1.18):
                    _box(m, wx + dx - 0.16, wx + dx + 0.16,
                         yf - 0.28, yf + 0.05, 4.4, 10.1, trim)
                _box(m, wx - 1.25, wx + 1.25, yf - 0.30, yf + 0.05, 10.0, 10.35, trim)
                _box(m, wx - 1.25, wx + 1.25, yf - 0.30, yf + 0.05, 4.3, 4.55, trim)
        # transept end windows
        for sx in (2.0, 15.6):
            _box(m, sx - 0.12, sx + 0.12, -2.4, 2.4, 12.2, 17.0, void)
            _box(m, sx - 0.30, sx + 0.06, -2.7, 2.7, 11.9, 12.3, trim)
            _box(m, sx - 0.30, sx + 0.06, -2.7, 2.7, 17.0, 17.4, trim)
        # stepped outer buttresses along nave and transepts
        for sgn in (-1, 1):
            yf = sgn * 17.0
            for bx in (-20.0, -10.0, 0.0):
                _box(m, bx - 0.55, bx + 0.55, yf - 0.55, yf + 0.10, 0.0, 8.2, stone)
                _box(m, bx - 0.42, bx + 0.42, yf - 0.80, yf + 0.10, 8.2, 12.2, stone)
                _box(m, bx - 0.62, bx + 0.62, yf - 0.90, yf + 0.10, 12.2, 12.75, trim)

    # Side clerestory windows along nave & transept ends.
    if lod < 2:
        for wx in (-17.5, -11.5, -5.5, 0.0):
            for sgn in (-1, 1):
                _box(m, wx - 1.1, wx + 1.1, sgn * 8.1, sgn * 8.4, 14.0, 17.2, void)
                _box(m, wx - 1.35, wx + 1.35, sgn * 8.05, sgn * 8.38, 13.7, 14.0, trim)
                _box(m, wx - 1.35, wx + 1.35, sgn * 8.05, sgn * 8.38, 17.2, 17.5, trim)
        for sgn in (-1, 1):
            _box(m, 7.2, 10.4, sgn * 16.9, sgn * 17.2, 11.5, 16.2, void)
            _box(m, 6.95, 10.65, sgn * 16.85, sgn * 17.18, 11.2, 11.5, trim)
            _box(m, 6.95, 10.65, sgn * 16.85, sgn * 17.18, 16.2, 16.5, trim)

    # Low-pitched roof ridges, parapet caps and a few dormers.
    if lod < 2:
        for sgn in (-1, 1):
            for i in range(3):
                dx = 7.0 + i * 8.0
                _box(m, dx - 0.55, dx + 0.55, sgn * 6.1, sgn * 7.2, 19.4, 20.4, stone)
                _box(m, dx - 0.72, dx + 0.72, sgn * 6.0, sgn * 7.3, 20.4, 20.7, trim)
                _box(m, dx - 0.30, dx + 0.30, sgn * 5.95, sgn * 6.05, 19.9, 20.6, void)

    # 5. Lorenzo Gafa's Famous Crossing Dome (centred over crossing at x = +8.8)
    cx, cy = 8.8, 0.0
    _box(m, cx - 7.4, cx + 7.4, cy - 7.4, cy + 7.4, 18.4, 21.2, stone)
    if lod < 2:
        # dentilled cornice around the square crossing pedestal
        for i in range(24 if lod == 0 else 14):
            t = (i + 0.5) / (24 if lod == 0 else 14)
            x = cx - 7.3 + 14.6 * t
            _box(m, x - 0.18, x + 0.18, cy - 7.55, cy - 7.30, 20.85, 21.20, trim)
            _box(m, x - 0.18, x + 0.18, cy + 7.30, cy + 7.55, 20.85, 21.20, trim)
        for i in range(16 if lod == 0 else 10):
            t = (i + 0.5) / (16 if lod == 0 else 10)
            y = cy - 7.3 + 14.6 * t
            _box(m, cx - 7.55, cx - 7.30, y - 0.18, y + 0.18, 20.85, 21.20, trim)
            _box(m, cx + 7.30, cx + 7.55, y - 0.18, y + 0.18, 20.85, 21.20, trim)
    # High octagonal/cylindrical Baroque drum (z = 21.2..30.6 m, r = 6.45 m)
    drum_sides = (24, 16, 8)[lod]
    section(m, cx, cy, [
        (21.2, 6.75), (22.0, 6.45), (29.8, 6.45), (30.4, 7.00), (31.0, 6.75),
    ], stone, drum_sides)
    # 8 paired pilasters, 8 tall drum windows, and 8 Baroque scroll buttress volutes.
    if lod < 2:
        for i in range(8):
            a = TAU * i / 8.0
            ca, sa = math.cos(a), math.sin(a)
            # paired pilasters with base/capital at each octagon corner
            for off in (-0.34, 0.34):
                pa = a + off / 6.6
                px, py = cx + 6.62 * math.cos(pa), cy + 6.62 * math.sin(pa)
                m.beam((px, py, 21.5), (px, py, 30.3), 0.38, trim, depth=0.72, sides=4)
                _box(m, px - 0.30, px + 0.30, py - 0.30, py + 0.30, 21.25, 21.75, trim)
                _box(m, px - 0.30, px + 0.30, py - 0.30, py + 0.30, 29.95, 30.35, trim)
            # tall arched drum window on each of the 8 faces
            wa = a + math.pi / 8.0
            wca, wsa = math.cos(wa), math.sin(wa)
            wx, wy = cx + 6.48 * wca, cy + 6.48 * wsa
            m.beam((wx, wy, 23.0), (wx, wy, 28.4), 1.45, void, depth=0.35, sides=4)
            # stone window surround
            tx, ty2 = -wsa, wca
            for s in (-1, 1):
                m.beam((wx + s * 0.86 * tx, wy + s * 0.86 * ty2, 22.8),
                       (wx + s * 0.86 * tx, wy + s * 0.86 * ty2, 28.2),
                       0.16, trim, depth=0.22, sides=4)
            m.beam((wx - 0.92 * tx, wy - 0.92 * ty2, 28.35),
                   (wx + 0.92 * tx, wy + 0.92 * ty2, 28.35), 0.20, trim,
                   depth=0.22, sides=4)
            # deep scrolled volute buttress at each octagon corner (3 segments)
            px, py = cx + 7.55 * ca, cy + 7.55 * sa
            m.beam((px, py, 21.2), (cx + 6.55 * ca, cy + 6.55 * sa, 23.9),
                   0.78, trim, depth=0.90, sides=4, end_width=0.52)
            m.beam((cx + 6.55 * ca, cy + 6.55 * sa, 23.9),
                   (cx + 6.25 * ca, cy + 6.25 * sa, 25.6),
                   0.52, trim, depth=0.66, sides=4, end_width=0.30)
            if lod == 0:
                section(m, cx + 7.02 * ca, cy + 7.02 * sa,
                        [(21.55, 0.22), (21.95, 0.15)], trim, 8)
                section(m, cx + 6.42 * ca, cy + 6.42 * sa,
                        [(25.45, 0.20), (25.78, 0.13)], trim, 8)
        # dentil ring under the bold projecting drum cornice
        for i in range(20 if lod == 0 else 12):
            a = TAU * i / (20 if lod == 0 else 12)
            px, py = cx + 7.02 * math.cos(a), cy + 7.02 * math.sin(a)
            _box(m, px - 0.16, px + 0.16, py - 0.16, py + 0.16, 30.12, 30.45, trim)

    # Iconic terracotta-red hemispherical dome (z = 30.9..37.2 m) with 8 pale ribs.
    dome(m, cx, cy, 30.9, 6.35, 6.3, red_dome, trim, lod, ogive=0.92, ribs=8)
    if lod < 2:
        # raised pale limestone panel rings across the red dome surface
        for t in (0.22, 0.44, 0.66):
            rr = max(0.45, 6.35 * math.cos(t * math.pi * 0.5) ** 0.92 + 0.07)
            zz = 30.9 + 6.3 * math.sin(t * math.pi * 0.5)
            section(m, cx, cy, [(zz - 0.09, rr), (zz + 0.09, rr)], trim,
                    (32, 20, 12)[lod])
        # oculus / lantern collar at the crown
        section(m, cx, cy, [(36.75, 2.55), (36.95, 2.75), (37.35, 2.40)],
                trim, (24, 16, 10)[lod])

    # Tall octagonal stone lantern (z = 36.8..41.8 m) + cupola & cross (43.4 m apex)
    # Inner core and eight-column open colonnade.
    section(m, cx, cy, [
        (36.8, 2.05), (37.4, 1.62), (40.4, 1.62), (40.8, 2.15), (41.8, 1.20),
        (42.3, 0.16),
    ], trim, (16, 12, 8)[lod], math.pi / 8)
    if lod < 2:
        for i in range(8):
            a = math.pi / 8 + TAU * i / 8
            px, py = cx + 1.92 * math.cos(a), cy + 1.92 * math.sin(a)
            column(m, px, py, 37.25, 3.15, 0.17, trim, trim, lod, ornate=False)
        # dark open bays between the columns
        for i in range(8):
            a = TAU * i / 8
            px, py = cx + 1.60 * math.cos(a), cy + 1.60 * math.sin(a)
            m.beam((px, py, 37.65), (px, py, 40.15), 0.94, void, depth=0.22, sides=4)
        # small ribbed cupola above the lantern
        dome(m, cx, cy, 41.55, 1.35, 1.05, red_dome, trim, lod, ogive=0.95,
             ribs=8 if lod == 0 else 4)
        section(m, cx, cy, [(42.55, 0.22), (42.75, 0.10)], gold, 8)
        m.beam((cx, cy, 42.7), (cx, cy, 43.8), 0.11, bronze, sides=4)
        m.beam((cx, cy - 0.45, 43.25), (cx, cy + 0.45, 43.25), 0.09, bronze, sides=4)


def build(mesh, lod):
    # Warm golden Maltese globigerina limestone + signature terracotta-red dome,
    # calibrated to <=0.43 linear RGB so noon sun never clips.
    stone = material("Globigerina limestone facade", (0.405, 0.315, 0.170), 0.88)
    stone_dark = material("Weathered plinth limestone", (0.255, 0.195, 0.110), 0.93)
    ashlar = material("Ashlar course limestone", (0.385, 0.305, 0.175), 0.89)
    trim = material("Carved cornice and dome ribs", (0.425, 0.355, 0.225), 0.84)
    roof_stone = material("Flat limestone roof", (0.325, 0.260, 0.150), 0.91)
    red_dome = material("Maltese terracotta-red dome", (0.330, 0.085, 0.045), 0.82)
    dial_mat = material("Cathedral clock dial", (0.415, 0.395, 0.355), 0.78)
    gold = material("Gilded dial hands and finial", (0.425, 0.335, 0.135), 0.42,
                    metallic=0.65)
    bronze = material("Aged bronze bells and crosses", (0.145, 0.185, 0.135), 0.58,
                      metallic=0.40)
    void = material("Unlit doorway and belfry recess", (0.050, 0.046, 0.042), 0.96,
                    double_sided=True)

    _build_facade_and_towers(mesh, lod, stone, stone_dark, trim, dial_mat, bronze,
                             void, gold, ashlar)
    _build_body_and_red_dome(mesh, lod, stone, stone_dark, trim, roof_stone,
                             red_dome, bronze, void, gold, ashlar)


if __name__ == "__main__":
    export("mdina-st-pauls-cathedral", SIZE, build, grade=(-29.12, 9.22))
