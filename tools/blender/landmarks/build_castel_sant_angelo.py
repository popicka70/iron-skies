"""Castel Sant'Angelo (Mausoleum of Hadrian) & Ponte Sant'Angelo, Rome — mid-1944 state (spec 0010, italy-central-south-1944).

Built 135-139 AD as Emperor Hadrian's cylindrical mausoleum (64 m diameter
drum on an 85 m square base), converted into a papal fortress in the Middle
Ages and Renaissance with four circular/octagonal corner bastions (San Matteo,
San Marco, San Luca, San Giovanni), crenellated curtain walls, brick
machicolation ring, covered Giretto walkway, Papal Apartment palace with the
white-marble Loggia of Julius II, and Verschaffelt's 1753 bronze Archangel
Michael statue crowning the summit at 48.0 m.

Includes Hadrian's 5-arch travertine Ponte Sant'Angelo (Pons Aelius, 134 AD;
OSM man_made=bridge way/134399943, highway=pedestrian so omitted by the generic
road-bridge pipeline) spanning 128 m southward across the Tiber directly on the
fortress axis, lined with Bernini's ten white travertine angel statues (1669).
No water surface is authored in the GLB; the bridge piers descend to BASE =
-16.0 m so the five open Roman stone arches span cleanly over the streamed
Tiber water.

Mid-1944 state:
- Standing completely intact (Rome open city, liberated 4 June 1944).

Terrain height source note:
- Runtime europe-1944 uses 50 m ``apennines-north-1944``. Across way/8035487,
  heights span 8.01..21.25 m MSL (13.24 m drop from the north Parco Adriano /
  Lungotevere embankment down into the Tiber channel; centre 17.24 m).
- Uses ``ground_fit = "max_skirt"`` seating z=0 at the 21.25 m Lungotevere
  embankment deck, with BASE = -16.0 m footings so the fortress bastions sit
  flush on the north bank while Ponte Sant'Angelo's five travertine arches
  clear the Tiber water cleanly.

OSM anchor: way/8035487 in pinned centro-261204.osm.pbf (10,323.2 m2, oriented
envelope 128.332 x 123.674 m, heading 75.0604 deg: +X ENE along Lungotevere,
-Y SSE straight down Ponte Sant'Angelo across the Tiber). Cross-checked against
building:parts relation/3533072 (15 m bastioned curtain), 3533080 (31 m drum),
way/629814073/934/896 (corner bastions), and way/134399943 (Ponte Sant'Angelo).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_castel_sant_angelo.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (128.332, 123.674)
BASE = -16.0  # Deep Tiber riverbed footings (21.25 m bank down to ~8 m river)

# Exact simplified outer ring of way/8035487 (bastioned fortress square + 4 round corner bastions)
OUTER_RING = [
    (-63.3, 53.9), (-64.2, 42.6), (-59.7, 31.9), (-45.9, 27.3),
    (-46.9, -33.6), (-58.8, -36.7), (-61.9, -44.2), (-59.6, -52.8),
    (-54.7, -57.5), (-47.0, -60.0), (-39.0, -57.4), (-35.2, -47.6),
    (29.5, -50.3), (32.2, -60.1), (38.5, -61.8), (46.1, -60.9),
    (51.3, -55.1), (51.8, -46.6), (48.6, -40.6), (41.7, -38.1),
    (43.4, 25.1), (59.3, 27.1), (64.2, 36.9), (63.7, 49.3),
    (55.9, 58.0), (44.1, 61.8), (33.9, 56.8), (29.4, 40.5),
    (-30.5, 42.7), (-34.7, 57.7), (-44.9, 61.8), (-56.5, 59.9),
]


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _battlements(m, x0, y0, x1, y1, z_base, h_merlon, thick, n_merlons, mat):
    """Medieval Ghibelline/brick crenellated parapet along segment (x0,y0)->(x1,y1)."""
    dx, dy = x1 - x0, y1 - y0
    L = max(1e-6, math.hypot(dx, dy))
    ux, uy = dx / L, dy / L
    nx, ny = -uy * thick * 0.5, ux * thick * 0.5
    step = L / n_merlons
    for i in range(n_merlons):
        a = i * step + step * 0.18
        b = (i + 1) * step - step * 0.18
        ax, ay = x0 + ux * a, y0 + uy * a
        bx, by = x0 + ux * b, y0 + uy * b
        lo = [(ax - nx, ay - ny, z_base), (bx - nx, by - ny, z_base),
              (bx + nx, by + ny, z_base), (ax + nx, ay + ny, z_base)]
        hi = [(p[0], p[1], z_base + h_merlon) for p in lo]
        m.prism(lo, hi, mat)


def _ponte_sant_angelo(m, lod, trav, trav_shade, trim, footing):
    """Hadrian's 5-arch travertine Ponte Sant'Angelo spanning the Tiber (-Y: y = -68..-198 m,
    exact alignment of way/134399943 & way/25752465, csa_river_ccby2.jpg!)."""
    # Bridge runs from (-1.5, -68.0) to (-3.25, -198.0), width 10.6 m
    x_top, x_bot = -1.5, -3.25
    y_start, y_end = -66.0, -198.0
    hw = 5.3
    z_deck = 0.0
    z_spring = -9.5   # Arch springings just above Tiber water surface
    z_crown = -1.6    # Semicircular arch crowns below travertine roadway deck

    def bx(y):
        t = (y - y_start) / (y_end - y_start)
        return x_top + (x_bot - x_top) * t

    # 1. Roadway deck slab + bold cornice + travertine parapets (z = -1.8..+1.3 m)
    n_spans = 5
    span_len = (y_start - y_end) / n_spans  # ~26.4 m per span (3 main river arches + 2 bank arches)
    for k in range(n_spans):
        ya = y_start - k * span_len
        yb = y_start - (k + 1) * span_len
        xa, xb = bx(ya), bx(yb)
        # Roadway spandrel deck
        lo_d = [(xa - hw, ya, z_crown), (xa + hw, ya, z_crown),
                (xb + hw, yb, z_crown), (xb - hw, yb, z_crown)]
        m.prism(lo_d, [(p[0], p[1], z_deck) for p in lo_d], trav)
        # Projecting cornice strip
        lo_c = [(xa - hw - 0.45, ya, z_deck - 0.55), (xa + hw + 0.45, ya, z_deck - 0.55),
                (xb + hw + 0.45, yb, z_deck - 0.55), (xb - hw - 0.45, yb, z_deck - 0.55)]
        m.prism(lo_c, [(p[0], p[1], z_deck + 0.15) for p in lo_c], trim)
        # Left & right travertine balustrades (z = 0.15..1.35 m)
        for sgn in (-1.0, 1.0):
            x1a, x2a = xa + sgn * (hw - 0.6), xa + sgn * hw
            x1b, x2b = xb + sgn * (hw - 0.6), xb + sgn * hw
            lo_p = [(min(x1a, x2a), ya, z_deck), (max(x1a, x2a), ya, z_deck),
                    (max(x1b, x2b), yb, z_deck), (min(x1b, x2b), yb, z_deck)]
            m.prism(lo_p, [(p[0], p[1], z_deck + 1.30) for p in lo_p], trim)

        # Semicircular arch ring haunches leaving genuine OPEN Roman arches over the Tiber!
        arch_segs = (6, 4, 2)[lod]
        y_mid = 0.5 * (ya + yb)
        r_arch = span_len * 0.38
        for s_i in range(arch_segs):
            # Left & right haunch blocks curving down from z_crown to z_spring
            f0 = s_i / arch_segs
            f1 = (s_i + 1) / arch_segs
            a0 = f0 * math.pi * 0.5
            a1 = f1 * math.pi * 0.5
            for side_y in (-1.0, 1.0):
                y0 = y_mid + side_y * r_arch * math.sin(a0)
                y1 = y_mid + side_y * r_arch * math.sin(a1)
                z_arch = z_spring + (z_crown - z_spring) * math.cos(0.5 * (a0 + a1))
                y_lo, y_hi = min(y0, y1), max(y0, y1)
                xm = bx(0.5 * (y_lo + y_hi))
                _box(m, xm - hw, xm + hw, y_lo, y_hi, z_arch, z_crown + 0.1, trav_shade)

    # 2. Six masonry cutwater piers & bank abutments descending cleanly to BASE = -16 m!
    for p_i in range(n_spans + 1):
        yp = y_start - p_i * span_len
        xp = bx(yp)
        pw_y = 3.2 if 0 < p_i < n_spans else 4.2
        _box(m, xp - hw - 0.6, xp + hw + 0.6, yp - pw_y, yp + pw_y, BASE, z_crown + 0.2, trav_shade)
        # Triangular upstream/downstream stone cutwater spurs (csa_river_ccby2.jpg!)
        if 0 < p_i < n_spans and lod < 2:
            _box(m, xp - hw - 2.4, xp + hw + 2.4, yp - 1.6, yp + 1.6, BASE, z_spring + 2.5, footing)

        # Bernini's 10 White Travertine Angel Statues on Pedestals along both parapets (LOD0/1)!
        if 0 < p_i < n_spans and lod < 2:
            for sgn in (-1.0, 1.0):
                ax = xp + sgn * (hw - 0.3)
                _box(m, ax - 0.75, ax + 0.75, yp - 0.75, yp + 0.75, z_deck, z_deck + 2.4, trim)
                _box(m, ax - 0.55, ax + 0.55, yp - 0.55, yp + 0.55, z_deck + 2.4, z_deck + 5.0, trim)


def build(m, lod):
    # Weathered warm Roman ochre-brick + rough grey-brown peperino tufa lower drum +
    # pale honey-cream travertine bridge/loggia + dark verdigris bronze Archangel Michael
    # (calibrated from csa_front_ccby4.jpg & csa_river_ccby2.jpg; brick toned dark warm-ochre
    # so it never reads pink under noon sun!).
    brick = material("Castel SantAngelo Roman brick", (0.42, 0.27, 0.17), 0.90)
    brick_warm = material("Weathered bastion brick", (0.36, 0.23, 0.15), 0.92)
    tufa = material("Hadrianic Roman peperino tufa", (0.35, 0.31, 0.25), 0.95)
    trav = material("Roman travertine embankment and bridge", (0.42, 0.38, 0.31), 0.86)
    trav_shade = material("Weathered bridge pier travertine", (0.33, 0.30, 0.25), 0.90)
    trim = material("Loggia and angel travertine", (0.50, 0.46, 0.39), 0.82)
    roof = material("Roman terracotta palace roof", (0.31, 0.14, 0.075), 0.90)
    bronze = material("Archangel Michael patinated bronze", (0.11, 0.17, 0.14), 0.45, 0.58)
    void = material("Gallery and arch shadow", (0.042, 0.040, 0.038), 0.97, double_sided=True)
    footing = material("Tiber retaining footings", (0.28, 0.26, 0.22), 0.96)

    # 1. MASSIVE BASTIONED FORTRESS SQUARE BASE & 4 CORNER BASTIONS (exact way/8035487!)
    #    Flared battered travertine embankment footing slightly outside OUTER_RING below z = 0
    #    so it cleanly encloses max_skirt's vertical earth curtain with zero Z-fighting.
    m.prism([(x * 1.028, y * 1.028, BASE) for x, y in OUTER_RING],
            [(x * 1.010, y * 1.010, 0.2) for x, y in OUTER_RING], trav_shade)
    #    Lower pale weathered travertine/tufa fortress curtain (z = 0..8.8 m, csa_front_ccby4.jpg!)
    m.prism([(x, y, 0.0) for x, y in OUTER_RING], [(x, y, 8.8) for x, y in OUTER_RING], trav_shade)
    #    Upper warm brick machicolated parapet band (z = 8.8..14.6 m)
    m.prism([(x, y, 8.8) for x, y in OUTER_RING], [(x, y, 14.6) for x, y in OUTER_RING], brick_warm)

    #    Projecting brick machicolation cornice & medieval battlements along all 4 square curtains!
    curtains = [
        (-35.2, -48.5, 29.5, -50.0),  # South front facing Ponte Sant'Angelo
        (-46.2, -33.5, -45.8, 27.3),  # West flank
        (-30.5, 42.5, 29.4, 40.5),    # North rear
        (41.8, -38.0, 43.4, 25.0),    # East flank
    ]
    for x0, y0, x1, y1 in curtains:
        if lod < 2:
            _battlements(m, x0, y0, x1, y1, 14.5, 2.0, 1.4, 14 if lod == 0 else 7, brick)
    #    Central South Gatehouse Portal facing Ponte Sant'Angelo (csa_front_ccby4.jpg!)
    _box(m, -5.5, 3.5, -50.8, -46.5, 0.0, 11.5, trav)
    _box(m, -3.0, 1.0, -51.0, -49.2, 0.0, 6.2, void)
    #    Small gabled terracotta gatehouse roof just behind the south parapet (csa_front_ccby4.jpg!)
    _box(m, -10.0, 8.0, -45.0, -35.0, 14.2, 18.2, brick)
    _box(m, -10.5, 8.5, -45.5, -34.5, 18.2, 19.6, roof)

    #    Four bold corner circular/polygonal bastions rising slightly above curtain (15.5 m)
    bastions = [
        (-48.0, -46.5, 13.8, 15.8),   # SW Bastione di San Matteo
        (40.5, -49.0, 12.8, 15.8),    # SE Bastione di San Giovanni
        (-47.5, 45.5, 16.5, 15.6),    # NW Bastione di San Marco
        (46.5, 44.0, 17.5, 15.6),     # NE Bastione di San Luca
    ]
    b_segs = (16, 10, 8)[lod]
    for bx, by, br, bh in bastions:
        section(m, bx, by, [(14.0, br + 0.6), (bh, br + 0.6)], brick, b_segs)
        section(m, bx, by, [(bh, br - 1.2), (bh + 0.6, br - 1.2)], trav_shade, b_segs)

    # 2. COLOSSAL 64 m DIAMETER CYLINDRICAL DRUM OF HADRIAN (centre (-0.9, -3.7), r = 32.5 m!)
    cx, cy = -0.9, -3.7
    r_d = 32.4
    d_segs = (48, 32, 16)[lod]
    #    Lower rough stripped Roman peperino/tufa drum (z = 14.0..21.5 m, csa_front_ccby4.jpg!)
    section(m, cx, cy, [(14.0, r_d + 0.5), (21.5, r_d)], tufa, d_segs)
    #    Upper warm Roman brick cylinder (z = 21.5..27.4 m)
    section(m, cx, cy, [(21.5, r_d), (27.4, r_d)], brick, d_segs)
    #    Bold projecting corbeled brick machicolation ring (z = 26.8..28.5 m, csa_front_ccby4.jpg!)
    section(m, cx, cy, [(26.8, r_d + 0.4), (27.6, r_d + 1.3), (28.6, r_d + 1.3)], brick_warm, d_segs)
    #    Open-arched Giretto di Pio IV perimeter walkway atop the drum (z = 28.6..32.4 m)
    section(m, cx, cy, [(28.6, r_d - 0.8), (32.0, r_d - 0.8)], void, d_segs)
    section(m, cx, cy, [(31.4, r_d + 1.1), (32.8, r_d + 1.1)], brick, d_segs)
    if lod < 2:
        n_g = 36 if lod == 0 else 18
        for i in range(n_g):
            a = math.tau * i / n_g
            px, py = cx + (r_d + 0.4) * math.cos(a), cy + (r_d + 0.4) * math.sin(a)
            _box(m, px - 1.1, px + 1.1, py - 1.1, py + 1.1, 28.4, 31.8, brick)
    #    Papal white-marble coat-of-arms relief plaque on the south front of the drum (csa_front_ccby4.jpg!)
    _box(m, cx - 2.6, cx + 2.6, cy - r_d - 0.55, cy - r_d + 0.3, 21.8, 26.4, trim)

    # 3. PAPAL APARTMENT PALACE SUPERSTRUCTURE ATOP THE DRUM (z = 32.4..44.2 m, csa_front & csa_bridge!)
    #    Main rectangular Renaissance palace block facing south toward Ponte Sant'Angelo
    _box(m, -15.5, 13.5, -21.0, 14.0, 32.2, 41.6, brick)
    _box(m, -16.2, 14.2, -21.6, 14.6, 41.0, 42.2, trim)
    #    Upper rooftop Angel Terrace attic & north/east papal loggia wings
    _box(m, -12.0, 10.0, -17.5, 10.5, 42.2, 44.2, brick_warm)
    _box(m, 8.0, 24.5, -12.0, 16.0, 32.2, 39.2, brick_warm)
    _box(m, 7.6, 24.9, -12.4, 16.4, 39.2, 40.6, roof)
    #    Iconic Open 2-Column White Marble Loggia of Julius II on south palace front (csa_front_ccby4.jpg!)
    _box(m, -6.2, 4.4, -21.5, -20.6, 33.0, 37.6, void)
    _box(m, -6.6, 4.8, -21.7, -20.5, 32.4, 33.2, trim)
    _box(m, -6.6, 4.8, -21.7, -20.5, 37.4, 38.2, trim)
    for lx in (-5.6, -2.2, 1.0, 3.8):
        _box(m, lx - 0.32, lx + 0.32, -21.6, -20.8, 33.0, 37.6, trim)
    #    Dark rectangular Papal Apartment windows flanking & above the Loggia (LOD0/1)
    if lod < 2:
        for wx in (-12.0, -4.5, 2.5, 9.5):
            _box(m, wx - 1.1, wx + 1.1, -21.3, -20.8, 38.6, 41.0, void)
        for wx in (-12.0, 9.5):
            _box(m, wx - 1.1, wx + 1.1, -21.3, -20.8, 34.4, 37.2, void)

    # 4. CROWNING BRONZE ARCHANGEL MICHAEL STATUE (Verschaffelt 1753, apex 48.2 m, csa_front_ccby4.jpg!)
    ax, ay = -0.9, -9.0
    _box(m, ax - 1.6, ax + 1.6, ay - 1.6, ay + 1.6, 44.0, 45.4, trim)  # marble pedestal
    _box(m, ax - 0.75, ax + 0.75, ay - 0.65, ay + 0.65, 45.4, 48.2, bronze)  # Archangel torso/head
    # Outstretched bronze wings (signature skyline feature!)
    for sgn in (-1.0, 1.0):
        lo = [(ax + sgn * 0.5, ay - 0.3, 46.8), (ax + sgn * 3.1, ay + 0.8, 48.0),
              (ax + sgn * 3.1, ay + 1.3, 48.0), (ax + sgn * 0.5, ay + 0.2, 46.8)]
        hi = [(ax + sgn * 0.5, ay - 0.3, 47.7), (ax + sgn * 3.3, ay + 0.8, 49.0),
              (ax + sgn * 3.3, ay + 1.3, 49.0), (ax + sgn * 0.5, ay + 0.2, 47.7)]
        m.prism(lo, hi, bronze)

    # 5. PONTE SANT'ANGELO (5 open travertine Roman arches + 10 angel statues spanning Tiber!)
    _ponte_sant_angelo(m, lod, trav, trav_shade, trim, footing)


if __name__ == "__main__":
    export("castel-sant-angelo", SIZE, build, grade=(0.0, 0.0))
