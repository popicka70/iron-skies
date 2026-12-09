"""Basilica di Superga, Turin — mid-1944 state (spec 0010, italy-north-1944).

Filippo Juvarra (1717-31), Piedmontese Late Baroque royal basilica and
monastery crowning the 672 m Superga hill overlooking Turin. Features an
8-column Pantheon-style Corinthian pronaos portico, a circular rotunda topped
by a coupled-column drum and 75 m ribbed dark-lead dome with octagonal lantern,
twin 60 m Borrominesque bell towers with clock faces and ogee lead spires, and
the four-winged monastery cloister behind the church.

Mid-1944 state:
- Standing intact in summer 1944 (suffered only minor wartime blast damage,
  repaired post-war; predates the 4 May 1949 Grande Torino air disaster).

Sloped hilltop placement:
- The 30 m DEM rises 17.6 m from the front portico brow (666.4 m MSL) to the
  rear monastery summit (683.6 m MSL), dropping back to 666.0 m at the east
  terrace. The toml entry opts into ``ground_fit = "max_skirt"`` and all
  substructures carry deep dark stone/earth retaining walls to BASE = -24.0 m,
  preventing both summit burial and downhill floating.

OSM anchor: relation/13136043 in nord-ovest-261203.osm.pbf (6,891.1 m2,
oriented envelope 141.065 x 66.471 m, heading 63.7346 deg; -X WSW out the
front portico toward Turin, +X ENE into the rear monastery cloister).
Cross-checked against OSM 3D parts way/977001250..1254 and relation/13136042.

Round 43J (wave 43J, model-only): inside the unchanged 141.065 x 66.471 m
frame, 64 deg heading, Grade (-39.1, -1.0), `max_skirt` seating and -24.0 m
retaining walls the basilica gains a grand stone entrance stair and balustraded
cheeks, a dentilled Corinthian portico, paired drum pilasters and pedimented
windows, a 16-rib double-shell lead dome with lucarnes and a columned lantern,
clock faces and scrolled ogee belfries on the twin towers, and cloister
arcades, framed windows, dormers and chimneys on the monastery ranges. Warm
ochre-cream stucco and pale marble stay <= 0.43 linear RGB.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_basilica_di_superga.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import column as masonry_column, dome as masonry_dome, section

SIZE = (141.065, 66.471)
BASE = -24.0  # Deep hillside retaining walls for 17.6 m Superga summit relief


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _obox(m, cx, cy, z0, w, d, h, mat, tx, ty, nx, ny, *, top=None):
    """Box on a radial wall face: w along tangent, d along outward normal."""
    tw, td = top or (1.0, 1.0)

    def ring(z, ww, dd):
        return [
            (cx + tx * dx * ww * 0.5 + nx * dy * dd * 0.5,
             cy + ty * dx * ww * 0.5 + ny * dy * dd * 0.5, z)
            for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))
        ]

    m.prism(ring(z0, w, d), ring(z0 + h, w * tw, d * td), mat)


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


def _pediment_x(m, y0, y1, x_wall, x_front, z0, z_peak, mat_trim, mat_roof, mat_tymp,
                lod=0, depth_scale=1.0):
    ym = 0.5 * (y0 + y1)
    x_lo, x_hi = min(x_wall, x_front), max(x_wall, x_front)
    verts = [
        (x_lo, y0, z0), (x_lo, y1, z0), (x_lo, ym, z_peak),
        (x_hi, y0, z0), (x_hi, y1, z0), (x_hi, ym, z_peak),
    ]
    start = len(m.verts)
    m.verts.extend(verts)
    m.add_faces(start, [(0, 2, 1)], mat_tymp if x_front < x_wall else mat_trim)
    m.add_faces(start, [(3, 4, 5)], mat_tymp if x_front > x_wall else mat_trim)
    m.add_faces(start, [(0, 3, 5, 2), (2, 5, 4, 1)], mat_roof)
    m.add_faces(start, [(1, 4, 3, 0)], mat_trim)
    if lod == 0:
        # raking cornice and acroteria blocks
        for (y_a, z_a, y_b, z_b) in ((y0, z0, ym, z_peak), (ym, z_peak, y1, z0)):
            m.beam((x_hi + 0.06, y_a, z_a + 0.10), (x_hi + 0.06, y_b, z_b + 0.10),
                   0.34, mat_trim, sides=4)
        m.block(x_hi + 0.05, ym, z_peak - 0.10, 0.50, 0.80, 0.72, mat_trim,
                top=(0.30, 0.48))


def _arch_ring(m, cx, cy, z_spring, radius, tx, ty, nx, ny, mat, n=7, proud=0.06):
    for k in range(n):
        a = math.pi * (k + 0.5) / n
        bx = cx + tx * radius * math.cos(a) + nx * proud
        by = cy + ty * radius * math.cos(a) + ny * proud
        _obox(m, bx, by, z_spring + radius * math.sin(a) - 0.10,
              0.52, 0.20, 0.24, mat, tx, ty, nx, ny)


def _arched_light(m, cx, cy, z0, w, h, tx, ty, nx, ny, glass, frame, lod, *,
                  depth=0.34):
    """Round-headed window: dark light, arch prism, voussoirs and sill."""
    hw = w * 0.5
    z_spring = z0 + h - hw
    lo = [
        (cx - tx * hw - nx * depth * 0.5, cy - ty * hw - ny * depth * 0.5, z0),
        (cx + tx * hw - nx * depth * 0.5, cy + ty * hw - ny * depth * 0.5, z0),
        (cx + tx * hw + nx * depth * 0.5, cy + ty * hw + ny * depth * 0.5, z0),
        (cx - tx * hw + nx * depth * 0.5, cy - ty * hw + ny * depth * 0.5, z0),
    ]
    m.prism(lo, [(x, y, z_spring) for x, y, _ in lo], glass)
    n = (9, 7, 5)[lod]
    arc = [(cx + tx * hw * math.cos(math.pi * k / n),
            cy + ty * hw * math.cos(math.pi * k / n),
            z_spring + hw * math.sin(math.pi * k / n)) for k in range(n + 1)]
    front = [(x + nx * depth * 0.5, y + ny * depth * 0.5, z) for x, y, z in arc]
    back = [(x - nx * depth * 0.5, y - ny * depth * 0.5, z) for x, y, z in arc]
    m.prism(front, back, glass)
    if lod == 0:
        _arch_ring(m, cx, cy, z_spring, hw + 0.10, tx, ty, nx, ny, frame)
        _obox(m, cx, cy, z0 - 0.22, w + 0.55, 0.30, 0.22, frame, tx, ty, nx, ny)


def _clock_dial(m, cx, cy, z, nx, ny, mats, lod):
    tx, ty = -ny, nx
    face = mats["clock"]
    dark = mats["clock_dark"]
    m.beam((cx, cy, z), (cx + nx * 0.16, cy + ny * 0.16, z), 3.1, face,
           depth=3.1, sides=16)
    m.beam((cx + nx * 0.18, cy + ny * 0.18, z),
           (cx + nx * 0.19, cy + ny * 0.19, z + 0.95), 0.12, dark, sides=4)
    m.beam((cx + nx * 0.18, cy + ny * 0.18, z),
           (cx + nx * 0.19 + tx * 0.62, cy + ny * 0.19 + ty * 0.62, z + 0.25),
           0.10, dark, sides=4)


def _build_bell_tower(m, cx, cy, lod, mats):
    """60 m Borrominesque bell tower (clock podium, open belfry, ogee spire)."""
    ochre = mats["ochre"]
    ochre_hi = mats["ochre_hi"]
    marble = mats["marble"]
    lead = mats["lead"]
    lead_hi = mats["lead_hi"]
    dark = mats["dark"]
    retainer = mats["retainer"]

    # Below-grade retaining wall + lower square tower shaft (z = BASE..22.5 m)
    _box(m, cx - 6.8, cx + 6.8, cy - 6.8, cy + 6.8, BASE, 0.0, retainer)
    _box(m, cx - 6.5, cx + 6.5, cy - 6.5, cy + 6.5, 0.0, 21.0, ochre)
    # string courses and corner pilasters on the shaft
    for zb in (5.4, 10.8, 16.2):
        _box(m, cx - 6.7, cx + 6.7, cy - 6.7, cy + 6.7, zb, zb + 0.32, ochre_hi)
    if lod == 0:
        for sx in (-1, 1):
            for sy in (-1, 1):
                _box(m, cx + sx * 6.5 - 0.55, cx + sx * 6.5 + 0.55,
                     cy + sy * 6.5 - 0.55, cy + sy * 6.5 + 0.55,
                     0.0, 21.0, ochre_hi)
        for sy in (-1, 1):
            for k in range(2):
                _box(m, cx - 1.1, cx + 1.1,
                     cy + sy * 6.52 - 0.10, cy + sy * 6.52 + 0.10,
                     4.0 + k * 6.4, 7.8 + k * 6.4, dark)
        for sx in (-1, 1):
            for k in range(2):
                _box(m, cx + sx * 6.52 - 0.10, cx + sx * 6.52 + 0.10,
                     cy - 1.1, cy + 1.1,
                     4.0 + k * 6.4, 7.8 + k * 6.4, dark)
    _box(m, cx - 7.1, cx + 7.1, cy - 7.1, cy + 7.1, 20.6, 22.0, marble)
    # Clock & attic pedestal (z = 22.0..28.5 m)
    _box(m, cx - 5.4, cx + 5.4, cy - 5.4, cy + 5.4, 22.0, 28.0, ochre)
    _box(m, cx - 5.8, cx + 5.8, cy - 5.8, cy + 5.8, 27.6, 28.6, marble)
    if lod < 2:
        for nx, ny in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            _clock_dial(m, cx + nx * 5.42, cy + ny * 5.42, 25.1, nx, ny, mats, lod)
    # Open colonnaded belfry chamber (z = 28.6..43.2 m)
    _box(m, cx - 3.6, cx + 3.6, cy - 3.6, cy + 3.6, 28.6, 42.4, dark)
    # Corner piers & paired marble Corinthian columns
    col_segs = (10, 8, 6)[lod]
    for sx in (-1, 1):
        for sy in (-1, 1):
            _box(m, cx + sx * 3.8 - 1.0, cx + sx * 3.8 + 1.0,
                 cy + sy * 3.8 - 1.0, cy + sy * 3.8 + 1.0, 28.6, 42.6, ochre)
            if lod < 2:
                section(m, cx + sx * 4.6, cy + sy * 4.6,
                        [(28.8, 0.55), (30.2, 0.68), (31.0, 0.46),
                         (41.0, 0.40), (42.2, 0.52)], marble, col_segs)
    if lod == 0:
        # pierced arcaded belfry openings on all four faces
        for nx, ny in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            tx, ty = -ny, nx
            _arched_light(m, cx + nx * 3.72, cy + ny * 3.72, 30.6, 2.7, 9.8,
                          tx, ty, nx, ny, dark, marble, lod, depth=0.42)
    # Bold projecting cornice (z = 42.4..43.8 m)
    _box(m, cx - 5.6, cx + 5.6, cy - 5.6, cy + 5.6, 42.4, 43.8, marble)
    if lod == 0:
        for k in range(8):
            a = math.tau * k / 8.0
            _obox(m, cx + 5.65 * math.cos(a), cy + 5.65 * math.sin(a), 42.4,
                  0.55, 0.25, 0.30, marble, -math.sin(a), math.cos(a),
                  math.cos(a), math.sin(a))
    # Upper oval-window attic (z = 43.8..48.6 m) + 4 corner urn finials
    _box(m, cx - 3.8, cx + 3.8, cy - 3.8, cy + 3.8, 43.8, 48.2, ochre)
    _box(m, cx - 4.3, cx + 4.3, cy - 4.3, cy + 4.3, 48.0, 48.8, marble)
    if lod == 0:
        for nx, ny in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            tx, ty = -ny, nx
            _obox(m, cx + nx * 3.82, cy + ny * 3.82, 45.1, 1.5, 0.22, 2.0,
                  dark, tx, ty, nx, ny)
        for sx in (-1, 1):
            for sy in (-1, 1):
                section(m, cx + sx * 4.8, cy + sy * 4.8,
                        [(43.8, 0.45), (45.2, 0.55), (46.8, 0.15)], marble, 8)
    # Borrominesque dark-lead curved ogee spire + orb + cross (z = 48.8..60.0 m)
    sp_segs = (12, 8, 6)[lod]
    section(m, cx, cy, [
        (48.8, 3.6), (49.6, 3.95), (50.4, 3.7), (52.4, 2.35), (54.8, 1.45),
        (56.8, 1.15), (57.8, 0.45),
    ], lead, sp_segs)
    if lod < 2:
        # scrolled shoulders at the spire foot, ribs and orb
        for k in range(8):
            a = math.tau * k / 8.0
            px, py = cx + 3.62 * math.cos(a), cy + 3.62 * math.sin(a)
            m.beam((px, py, 49.1), (cx + 4.45 * math.cos(a), cy + 4.45 * math.sin(a), 50.4),
                   0.34, lead_hi, sides=4)
        for k in range(8):
            a = math.tau * k / 8.0 + math.pi / 8.0
            path = [(cx + r * math.cos(a), cy + r * math.sin(a), z)
                    for z, r in ((48.9, 3.55), (50.4, 3.6), (52.4, 2.3),
                                 (54.8, 1.42), (56.8, 1.1))]
            for p, q in zip(path, path[1:]):
                m.beam(p, q, 0.14, lead_hi, sides=4)
    section(m, cx, cy, [(57.6, 0.48), (58.2, 0.62), (58.9, 0.30)], lead, 8)
    m.beam((cx, cy, 58.9), (cx, cy, 60.4), 0.18, marble, sides=6, end_width=0.08)
    if lod == 0:
        m.beam((cx, cy, 59.5), (cx, cy, 60.4), 0.07, marble, sides=4)


def _build_rotunda_and_dome(m, lod, mats):
    ochre = mats["ochre"]
    ochre_hi = mats["ochre_hi"]
    marble = mats["marble"]
    marble_hi = mats["marble_hi"]
    lead = mats["lead"]
    lead_hi = mats["lead_hi"]
    dark = mats["dark"]
    glass = mats["glass"]
    retainer = mats["retainer"]

    cx, cy = -39.1, -1.0
    segs = (32, 20, 12)[lod]
    # 1. Below-grade retaining drum + lower rotunda wall (z = BASE..21.5 m, r = 16.0 m)
    section(m, cx, cy, [(BASE, 16.4), (0.0, 16.2)], retainer, segs)
    section(m, cx, cy, [(0.0, 16.0), (20.4, 16.0)], ochre, segs)
    section(m, cx, cy, [(20.2, 16.7), (21.5, 16.7)], marble, segs)
    # Balustrade ring (z = 21.5..23.2 m)
    section(m, cx, cy, [(21.5, 15.8), (23.2, 15.8)], marble, segs)
    if lod < 2:
        # 16 pilasters with bases and capitals around the lower rotunda
        n_p = 16 if lod == 0 else 8
        for i in range(n_p):
            a = math.tau * i / n_p
            ca, sa = math.cos(a), math.sin(a)
            tx, ty = -sa, ca
            _obox(m, cx + 16.02 * ca, cy + 16.02 * sa, 0.6, 0.95, 0.34, 1.0,
                  marble, tx, ty, ca, sa)
            _obox(m, cx + 16.02 * ca, cy + 16.02 * sa, 1.6, 0.78, 0.30, 18.0,
                  marble, tx, ty, ca, sa)
            _obox(m, cx + 16.02 * ca, cy + 16.02 * sa, 19.6, 1.02, 0.38, 0.85,
                  marble, tx, ty, ca, sa)
    # 2. High Baroque Drum with 8 Coupled-Column Pairs & 8 Arched Windows
    r_d = 11.4
    section(m, cx, cy, [(22.5, r_d + 0.5), (24.5, r_d + 0.4)], marble, segs)
    section(m, cx, cy, [(24.5, r_d), (40.4, r_d)], ochre, segs)
    section(m, cx, cy, [(40.4, r_d + 0.85), (41.8, r_d + 0.85)], marble, segs)
    if lod == 0:
        # dentil band under the drum cornice
        for i in range(32):
            a = math.tau * i / 32
            _obox(m, cx + (r_d + 0.72) * math.cos(a), cy + (r_d + 0.72) * math.sin(a),
                  40.3, 0.34, 0.22, 0.30, marble_hi, -math.sin(a), math.cos(a),
                  math.cos(a), math.sin(a))
    if lod < 2:
        col_s = (10, 8, 6)[lod]
        for i in range(8):
            # Coupled Corinthian marble pilasters between the 8 windows
            a_col = math.tau * i / 8.0
            for da in (-0.075, 0.075):
                ca, sa = math.cos(a_col + da), math.sin(a_col + da)
                section(m, cx + (r_d + 0.65) * ca, cy + (r_d + 0.65) * sa,
                        [(24.5, 0.52), (25.8, 0.62), (26.6, 0.44),
                         (39.2, 0.40), (40.4, 0.48)], marble, col_s)
            # Tall arched drum window centred between column pairs
            a_w = math.tau * (i + 0.5) / 8.0
            ca, sa = math.cos(a_w), math.sin(a_w)
            tx, ty = -sa, ca
            if lod == 0:
                _arched_light(m, cx + (r_d + 0.02) * ca, cy + (r_d + 0.02) * sa,
                              27.5, 3.3, 10.0, tx, ty, ca, sa, glass, marble, lod)
                # little triangular pediment over each drum window
                _obox(m, cx + (r_d + 0.10) * ca, cy + (r_d + 0.10) * sa, 38.1,
                      3.9, 0.36, 0.34, marble_hi, tx, ty, ca, sa)
                _obox(m, cx + (r_d + 0.10) * ca, cy + (r_d + 0.10) * sa, 38.44,
                      2.5, 0.30, 0.30, marble, tx, ty, ca, sa)
            else:
                _obox(m, cx + (r_d + 0.08) * ca, cy + (r_d + 0.08) * sa,
                      27.5, 3.3, 0.25, 10.0, glass, tx, ty, ca, sa)

    # 3. Double-Curved Dark Lead Ribbed Dome (z = 41.8..61.8 m, r = 11.4 m)
    #    Base collar + 16 ribs, smooth, never folding at the apex.
    section(m, cx, cy, [(41.2, r_d + 0.55), (41.9, r_d + 0.75), (42.6, r_d + 0.30)],
            lead_hi, segs)
    ribs = 8
    masonry_dome(m, cx, cy, 41.6, r_d + 0.1, 20.4, lead, marble,
                 1 if lod == 0 else lod, ogive=0.82, ribs=ribs)
    if lod == 0:
        # lead standing seams between the eight structural ribs
        n_seam = 8
        for j in range(n_seam):
            a = math.tau * (j + 0.5) / n_seam
            path = []
            for k in range(9):
                t = (math.pi / 2) * k / 8.0
                rr = max(0.05, (r_d + 0.12) * math.cos(t) ** 0.82)
                path.append((cx + rr * math.cos(a), cy + rr * math.sin(a),
                             41.6 + 20.4 * math.sin(t)))
            for p, q in zip(path, path[1:]):
                m.beam(p, q, 0.10, lead_hi, depth=0.08, sides=4)
    if lod == 0:
        # eight pedimented lucarnes around the dome base
        for i in range(8):
            a = math.tau * (i + 0.5) / 8.0
            ca, sa = math.cos(a), math.sin(a)
            tx, ty = -sa, ca
            _obox(m, cx + (r_d - 0.55) * ca, cy + (r_d - 0.55) * sa, 43.2,
                  2.0, 2.2, 3.3, ochre, tx, ty, ca, sa)
            _obox(m, cx + (r_d - 0.55) * ca, cy + (r_d - 0.55) * sa, 44.2,
                  1.25, 1.35, 1.9, dark, tx, ty, ca, sa)
            _obox(m, cx + (r_d - 0.48) * ca, cy + (r_d - 0.48) * sa, 46.5,
                  2.5, 0.55, 0.40, marble, tx, ty, ca, sa)
            _obox(m, cx + (r_d - 0.48) * ca, cy + (r_d - 0.48) * sa, 46.9,
                  1.3, 0.42, 0.34, marble_hi, tx, ty, ca, sa)

    # 4. Tall Octagonal Marble Lantern + Cupola + Cross reaching 75.4 m
    lan_s = (8, 8, 6)[lod]
    section(m, cx, cy, [(61.5, 3.15), (62.8, 3.45)], marble, lan_s, math.pi / 8)
    section(m, cx, cy, [(62.8, 2.95), (69.3, 2.85)], dark, lan_s, math.pi / 8)
    if lod < 2:
        # open colonnade, balustrade and oculi of the lantern
        for i in range(lan_s):
            a = math.pi / 8 + math.tau * i / lan_s
            m.beam((cx + 3.02 * math.cos(a), cy + 3.02 * math.sin(a), 62.9),
                   (cx + 2.92 * math.cos(a), cy + 2.92 * math.sin(a), 69.4),
                   0.44, marble, sides=6)
        section(m, cx, cy, [(63.0, 3.28), (63.7, 3.28)], marble_hi, lan_s, math.pi / 8)
    else:
        for i in range(lan_s):
            a = math.pi / 8 + math.tau * i / lan_s
            m.beam((cx + 2.95 * math.cos(a), cy + 2.95 * math.sin(a), 62.6),
                   (cx + 2.85 * math.cos(a), cy + 2.85 * math.sin(a), 69.8),
                   0.42, marble, sides=4)
    section(m, cx, cy, [(69.5, 3.1), (70.4, 3.25)], marble, lan_s, math.pi / 8)
    section(m, cx, cy, [(70.4, 2.75), (72.0, 1.95), (73.4, 0.55)], lead, lan_s, math.pi / 8)
    if lod == 0:
        for i in range(8):
            a = math.pi / 8 + math.tau * i / 8
            m.beam((cx + 2.72 * math.cos(a), cy + 2.72 * math.sin(a), 70.5),
                   (cx + 0.55 * math.cos(a), cy + 0.55 * math.sin(a), 73.2),
                   0.09, lead_hi, sides=4)
        section(m, cx, cy, [(73.1, 0.62), (73.7, 0.72), (74.2, 0.30)], lead_hi, 8)
    m.beam((cx, cy, 73.2), (cx, cy, 75.4), 0.18, marble, sides=6, end_width=0.06)


def _grand_stair_and_portico(m, lod, mats):
    ochre = mats["ochre"]
    ochre_hi = mats["ochre_hi"]
    marble = mats["marble"]
    marble_hi = mats["marble_hi"]
    roof = mats["roof"]
    roof_hi = mats["roof_hi"]
    dark = mats["dark"]
    glass = mats["glass"]
    retainer = mats["retainer"]

    # Deep hillside retaining plinth + grand entrance platform
    _box(m, -70.6, -52.5, -8.6, 7.2, BASE, 0.0, retainer)
    _box(m, -70.6, -52.5, -8.6, 7.2, 0.0, 2.0, marble)
    # Grand stone entrance stair inside the portico footprint (rises to z=2.0)
    if lod < 2:
        n = 7 if lod == 0 else 3
        for k in range(n):
            x0 = -70.50 + k * (4.1 / n)
            x1 = x0 + (4.1 / n) + 0.02
            z = 2.0 * (k + 1) / n
            _box(m, x0, x1, -7.9, 6.5, 0.0, z, marble_hi if k % 2 else marble)
        for sy in (-1, 1):
            y = sy * 7.35
            _box(m, -70.6, -66.4, y - 0.35, y + 0.35, 0.0, 2.7, marble)
            if lod == 0:
                _box(m, -70.6, -66.4, y - 0.42, y + 0.42, 2.7, 2.86, marble_hi)
                for b in range(6):
                    _box(m, -70.3 + b * 0.72, -70.15 + b * 0.72,
                         y - 0.16, y + 0.16, 1.0, 2.7, marble_hi)
    # Recessed sanctuary front wall behind portico
    _box(m, -55.0, -52.2, -8.4, 7.0, 2.0, 19.5, ochre)
    if lod < 2:
        _box(m, -55.2, -54.8, -2.8, 1.6, 2.0, 11.5, dark)
        if lod == 0:
            _arched_light(m, -55.05, 0.0, 2.0, 5.6, 8.4, 0.0, 1.0, -1.0, 0.0,
                          glass, marble, lod)
            for sy in (-1, 1):
                _arched_light(m, -55.05, sy * 5.6, 6.4, 2.0, 4.4, 0.0, 1.0, -1.0, 0.0,
                              glass, marble, lod)
    # 8 giant Corinthian columns (4 across front x=-69.2, 2 mid-flank, 2 rear)
    col_segs = (16, 10, 6)[lod]
    positions = [(-69.2, cy_c) for cy_c in (-7.2, -2.6, 1.6, 6.0)]
    positions += [(-63.5, -7.2), (-63.5, 6.0), (-57.8, -7.2), (-57.8, 6.0)]
    for cx_c, cy_c in positions:
        masonry_column(m, cx_c, cy_c, 2.0, 16.6, 0.86, marble, marble_hi,
                       lod, ornate=(lod == 0))
    # Heavy classical entablature (z = 18.6..21.2 m) + triangular pediment
    _box(m, -70.8, -52.2, -8.8, 7.4, 18.6, 21.2, marble)
    if lod == 0:
        for sy in (-8.8, 7.4):
            for k in range(18):
                x = -70.4 + k * 1.02
                _box(m, x - 0.16, x + 0.16, sy - 0.18, sy + 0.10, 18.5, 18.86,
                     marble_hi)
    _pediment_x(m, -8.8, 7.4, -52.2, -70.8, 21.2, 26.2, marble, roof, ochre,
                lod=lod)
    if lod == 0:
        # roof seams on the pediment slopes
        for k in range(9):
            x = -70.0 + k * 2.0
            m.beam((x, -8.8, 21.4), (x, 7.4, 21.4), 0.10, roof_hi, sides=4)


def _cloister_arcade(m, mats, lod, axis, fixed, a0, a1, sign, z0, z1):
    """Round-arched cloister loggia on one inner monastery range face."""
    ochre = mats["ochre"]
    ochre_hi = mats["ochre_hi"]
    marble = mats["marble"]
    dark = mats["dark"]
    if lod >= 2:
        return
    L = a1 - a0
    bays = max(3, int(round(L / 5.6)))
    pier_w = 0.62 if lod == 0 else 0.9
    depth = 0.85
    for b in range(bays):
        u0 = a0 + L * b / bays
        u1 = a0 + L * (b + 1) / bays
        # pier at the bay start
        if axis == "x":  # wall along X, fixed Y, face sign * +Y
            _box(m, u0 - pier_w / 2, u0 + pier_w / 2, fixed, fixed + sign * depth,
                 z0, z1, ochre_hi)
        else:
            _box(m, fixed, fixed + sign * depth, u0 - pier_w / 2, u0 + pier_w / 2,
                 z0, z1, ochre_hi)
        opening_w = (u1 - u0) - pier_w
        if opening_w <= 0.6:
            continue
        rad = opening_w * 0.5
        spring = z1 - rad - 1.1
        if axis == "x":
            cx = u0 + (u1 - u0) * 0.5
            tx, ty, nx, ny = 1.0, 0.0, 0.0, sign
        else:
            cx = u0 + (u1 - u0) * 0.5
            tx, ty, nx, ny = 0.0, 1.0, sign, 0.0
        # dark recess behind the arcade
        if axis == "x":
            _box(m, cx - rad, cx + rad, fixed - sign * 0.12, fixed + sign * 0.06,
                 z0, spring, dark)
        else:
            _box(m, fixed - sign * 0.12, fixed + sign * 0.06, cx - rad, cx + rad,
                 z0, spring, dark)
        # spandrel above the arch
        if axis == "x":
            _box(m, u0 + pier_w * 0.5, u1 - pier_w * 0.5, fixed,
                 fixed + sign * 0.60, spring + rad, z1, ochre)
        else:
            _box(m, fixed, fixed + sign * 0.60, u0 + pier_w * 0.5, u1 - pier_w * 0.5,
                 spring + rad, z1, ochre)
        if lod == 0:
            _arch_ring(m, u0 + (u1 - u0) * 0.5 if axis == "x" else fixed,
                       fixed if axis == "x" else u0 + (u1 - u0) * 0.5,
                       spring, rad + 0.05, tx, ty, nx, ny, marble, n=7,
                       proud=0.10)
            # little capital/impost blocks on the piers
            if axis == "x":
                _box(m, u0 - pier_w * 0.7, u0 + pier_w * 0.7,
                     fixed - 0.10, fixed + sign * (depth + 0.12), spring - 0.28,
                     spring, marble)
            else:
                _box(m, fixed - 0.10, fixed + sign * (depth + 0.12),
                     u0 - pier_w * 0.7, u0 + pier_w * 0.7, spring - 0.28,
                     spring, marble)


def _build_monastery(m, lod, mats):
    ochre = mats["ochre"]
    ochre_hi = mats["ochre_hi"]
    marble = mats["marble"]
    roof = mats["roof"]
    roof_hi = mats["roof_hi"]
    dark = mats["dark"]
    retainer = mats["retainer"]
    court_earth = mats["court_earth"]
    stone = mats["dressed"]

    # Connecting wings between rotunda, twin bell towers, and monastery (x = -25..-4)
    _box(m, -25.5, -3.6, -16.6, 15.8, BASE, 0.0, retainer)
    _box(m, -25.5, -3.6, -16.6, 15.8, 0.0, 19.8, ochre)
    _box(m, -25.8, -3.4, -17.0, 16.2, 19.4, 20.6, marble)
    _hip_roof(m, -25.6, -3.4, -16.8, 16.0, 20.6, 24.4, roof, hip_x=4.0, hip_y=4.0)
    if lod < 2:
        for sgn in (-1, 1):
            yw = sgn * 16.6
            for i in range(5):
                wx = -23.0 + i * 4.2
                _obox(m, wx, yw + sgn * 0.05, 3.2, 2.2, 0.24, 10.6, dark,
                      1.0, 0.0, 0.0, float(sgn))
                if lod == 0:
                    _obox(m, wx, yw + sgn * 0.05, 3.0, 2.7, 0.28, 0.26,
                          marble, 1.0, 0.0, 0.0, float(sgn))
                    _obox(m, wx, yw + sgn * 0.05, 13.6, 2.7, 0.26, 0.30,
                          marble, 1.0, 0.0, 0.0, float(sgn))

    # Sunk dark earth-stone cloister courtyard floor strictly inside monastery wings
    _box(m, -4.0, 50.0, -21.0, 21.0, BASE, -0.20, court_earth)

    # Separate 4 monastery wings with their own pitched terracotta hipped roofs
    wings = [
        (-23.4, 61.2, -33.2, -20.0, 17.8, 22.0),   # South monastery range
        (-20.6, 60.4, 20.0, 33.2, 17.8, 22.0),     # North monastery range
        (48.0, 61.4, -21.5, 21.5, 17.8, 22.0),     # East cloister range
        (-16.0, -3.6, -21.5, 21.5, 17.8, 21.6),    # West cloister range
        (60.0, 70.5, -15.4, 14.3, 18.2, 22.6),     # Projecting East rear apse / royal pavilion
    ]
    for x0, x1, y0, y1, z_eave, z_ridge in wings:
        _box(m, x0, x1, y0, y1, BASE, 0.0, retainer)
        _box(m, x0, x1, y0, y1, 0.0, z_eave, ochre)
        _box(m, x0 - 0.35, x1 + 0.35, y0 - 0.35, y1 + 0.35, z_eave - 0.85, z_eave + 0.3, marble)
        _hip_roof(m, x0 - 0.5, x1 + 0.5, y0 - 0.5, y1 + 0.5, z_eave + 0.3, z_ridge, roof, hip_x=3.5, hip_y=3.5)
        if lod == 0:
            # roof seams along the ridge and chimneys
            m.beam((x0 + 1.0, 0.5 * (y0 + y1), z_ridge + 0.02),
                   (x1 - 1.0, 0.5 * (y0 + y1), z_ridge + 0.02), 0.13, roof_hi, sides=4)
            for k in range(3 if (x1 - x0) >= (y1 - y0) else 0):
                chx = x0 + (x1 - x0) * (0.2 + 0.3 * k)
                _box(m, chx - 0.5, chx + 0.5, 0.5 * (y0 + y1) - 0.5,
                     0.5 * (y0 + y1) + 0.5, z_ridge - 0.6, z_ridge + 2.2, ochre_hi)
                _box(m, chx - 0.62, chx + 0.62, 0.5 * (y0 + y1) - 0.62,
                     0.5 * (y0 + y1) + 0.62, z_ridge + 2.2, z_ridge + 2.5, stone)

    # Cloister arcades on the four inner faces (two loggia tiers at LOD0)
    _cloister_arcade(m, mats, lod, "x", -20.0, -3.6, 48.0, +1, 0.0, 5.0)
    _cloister_arcade(m, mats, lod, "x", 20.0, -3.6, 48.0, -1, 0.0, 5.0)
    _cloister_arcade(m, mats, lod, "z", 48.0, -20.0, 20.0, -1, 0.0, 5.0)
    _cloister_arcade(m, mats, lod, "z", -3.6, -20.0, 20.0, +1, 0.0, 5.0)

    # Baroque shuttered/framed window rhythm along the outer walls
    if lod < 2:
        step = 6.5 if lod == 0 else 13.0
        for sgn, yw in [(-1, -33.2), (1, 33.2)]:
            nx_, ny_ = 0.0, float(sgn)
            nx, ny = 0.0, float(sgn)
            n = int((56.0 - (-18.0)) / step)
            for i in range(n):
                wx = -16.0 + (i + 0.5) * (72.0 / n)
                for za, zb in [(3.2, 7.6), (10.2, 14.8)]:
                    _box(m, wx - 1.0, wx + 1.0, yw + sgn * 0.05 - 0.14,
                         yw + sgn * 0.05 + 0.14, za, zb, dark)
                    if lod == 0:
                        _box(m, wx - 1.22, wx + 1.22, yw + sgn * 0.05 - 0.24,
                             yw + sgn * 0.05 + 0.24, za + 0.55, zb + 0.45,
                             ochre_hi)
                        _box(m, wx - 1.28, wx + 1.28, yw + sgn * 0.05 - 0.30,
                             yw + sgn * 0.05 + 0.30, za - 0.28, za - 0.04, stone)
        for wy in (-11.0, -4.0, 3.0, 10.0):
            for za, zb in [(3.2, 7.6), (10.2, 14.8)]:
                _box(m, 70.38, 70.66, wy - 1.0, wy + 1.0, za, zb, dark)
                if lod == 0:
                    _box(m, 70.30, 70.52, wy - 1.22, wy + 1.22, za + 0.55,
                         zb + 0.45, ochre_hi)
                    _box(m, 70.24, 70.58, wy - 1.28, wy + 1.28, za - 0.28,
                         za - 0.04, stone)
    if lod == 0:
        # pilaster strips between the outer window bays
        for sgn, yw in [(-1, -33.2), (1, 33.2)]:
            for i in range(13):
                wx = -18.0 + i * 6.0
                _box(m, wx - 0.36, wx + 0.36, yw + sgn * 0.05 - 0.30,
                     yw + sgn * 0.05 + 0.10, 1.2, 15.4, ochre_hi)
        # dormers on the south/north roof slopes
        for sgn, yw in [(-1, -26.6), (1, 26.6)]:
            for i in range(6):
                wx = -12.0 + i * 11.0
                nx, ny = 0.0, float(sgn)
                _obox(m, wx, yw, 18.4, 1.7, 1.5, 2.0, ochre_hi, 1.0, 0.0, nx, ny)
                _obox(m, wx, yw, 19.1, 1.0, 1.2, 1.0, dark, 1.0, 0.0, nx, ny)
                _obox(m, wx, yw, 20.4, 2.0, 1.5, 0.35, roof_hi, 1.0, 0.0, nx, ny)


def make_materials():
    # Warm Piedmontese golden-ochre stucco + crisp pale marble order + dark
    # weathered brown-lead dome/spires + warm terracotta roofs (all <= 0.43).
    return {
        "ochre": material("Superga golden-ochre stucco", (0.400, 0.278, 0.118), 0.88),
        "ochre_hi": material("Superga sunlit stucco", (0.425, 0.302, 0.138), 0.86),
        "marble": material("Superga pale marble order", (0.398, 0.378, 0.332), 0.82),
        "marble_hi": material("Superga carved marble", (0.420, 0.398, 0.352), 0.80),
        "lead": material("Superga dark lead dome", (0.142, 0.112, 0.100), 0.68, 0.24),
        "lead_hi": material("Superga lead seam", (0.205, 0.168, 0.148), 0.66, 0.22),
        "roof": material("Piedmont terracotta roof", (0.285, 0.115, 0.050), 0.90),
        "roof_hi": material("Piedmont tile ridge", (0.330, 0.142, 0.066), 0.88),
        "glass": material("Baroque drum glazing", (0.080, 0.090, 0.100), 0.45, 0.14),
        "dark": material("Belfry and window shadow", (0.045, 0.042, 0.040), 0.96),
        "retainer": material("Hillside stone retaining wall", (0.240, 0.220, 0.180), 0.95),
        "dressed": material("Dressed stone trim", (0.300, 0.278, 0.238), 0.93),
        "court_earth": material("Cloister courtyard earth", (0.130, 0.130, 0.100), 0.97),
        "clock": material("Clock dial enamel", (0.398, 0.374, 0.318), 0.70),
        "clock_dark": material("Clock hands and marks", (0.055, 0.050, 0.045), 0.90),
    }


def build(mesh, lod):
    mats = make_materials()
    _grand_stair_and_portico(mesh, lod, mats)
    _build_rotunda_and_dome(mesh, lod, mats)
    # Twin 60 m Borrominesque bell towers matching OSM way/977001250 & way/977001251
    _build_bell_tower(mesh, -30.6, -25.3, lod, mats)
    _build_bell_tower(mesh, -28.1, 24.5, lod, mats)
    _build_monastery(mesh, lod, mats)


if __name__ == "__main__":
    export("basilica-di-superga", SIZE, build, grade=(-39.1, -1.0))
