"""Castel Sant'Angelo (Mausoleum of Hadrian) & Ponte Sant'Angelo, Rome — mid-1944 state (spec 0010, italy-central-south-1944).

Built 135-139 AD as Emperor Hadrian's cylindrical mausoleum (64 m diameter
drum on an 85 m square base), converted into a papal fortress in the Middle
Ages and Renaissance with four circular/octagonal corner bastions (San Matteo,
San Marco, San Luca, San Giovanni), crenellated curtain walls, brick
machicolation ring, covered Giretto walkway, Papal Apartment palace with the
white-marble Loggia of Julius II, and Verschaffelt's 1753 bronze Archangel
Michael statue crowning the summit at 48.2 m.

Includes Hadrian's 5-arch travertine Ponte Sant'Angelo (Pons Aelius, 134 AD;
OSM man_made=bridge way/134399943, highway=pedestrian so omitted by the generic
road-bridge pipeline) spanning 128 m southward across the Tiber directly on the
fortress axis, lined with Bernini's ten white travertine angel statues (1669).
No water surface is authored in the GLB; the bridge piers descend to BASE =
-16.0 m so the five open Roman stone arches span cleanly over the streamed
Tiber water.

Round 43 (wave 43E, model-only polish) rebuilds the complex inside the
unchanged way/8035487 placement, 75 deg heading, -16.0 m riverbed footings and
49.0 m Archangel apex: the four corner bastions gain stone cordons, corbel
tables, crenellations and arrow loops; the Hadrianic drum gains recessed blind
arches and a fully articulated Giretto arched loggia; the Papal Apartment
gains cross-mullioned windows, string courses, a Julius II loggia balustrade,
terracotta roof caps, dormers and chimneys; the Archangel is rebuilt with
outstretched wings, halo and sword; and the bridge gains voussoir rings,
keystones, cutwater caps, relief parapets and ten Bernini angel statues on
their pedestals.  The white travertine/marble albedo is capped below 0.43
linear RGB.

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


def _radial_box(m, cx, cy, a, r, z, w, d, h, mat):
    """Tangential block on a circle: merlon, corbel or arch surround."""
    ca, sa = math.cos(a), math.sin(a)

    def ring(zz):
        return [(cx + ca * r - sa * du + ca * dv,
                 cy + sa * r + ca * du + sa * dv, zz)
                for du, dv in ((-w / 2, -d / 2), (w / 2, -d / 2),
                               (w / 2, d / 2), (-w / 2, d / 2))]
    m.prism(ring(z), ring(z + h), mat)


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


def _corbel_table(m, x0, y0, x1, y1, z, depth, width, mat, count):
    """Projecting machicolation corbels under a parapet."""
    dx, dy = x1 - x0, y1 - y0
    L = max(1e-6, math.hypot(dx, dy))
    ux, uy = dx / L, dy / L
    nx, ny = -uy, ux
    step = L / count
    for i in range(count):
        t = (i + 0.5) * step
        cx, cy = x0 + ux * t, y0 + uy * t
        lo = [(cx - ux * width / 2, cy - uy * width / 2, z),
              (cx + ux * width / 2, cy + uy * width / 2, z),
              (cx + ux * width / 2 + nx * depth, cy + uy * width / 2 + ny * depth, z + 0.55),
              (cx - ux * width / 2 + nx * depth, cy - uy * width / 2 + ny * depth, z + 0.55)]
        m.prism(lo, [(x, y, z) for x, y, _ in lo], mat)


def _balustrade(m, a, b, z, height, stone, trim, lod, *, spacing=2.6):
    """Straight balustraded parapet between two points on the bridge deck."""
    ax, ay = a
    bx, by = b
    L = math.hypot(bx - ax, by - ay)
    ux, uy = (bx - ax) / max(L, 1e-6), (by - ay) / max(L, 1e-6)
    if lod == 0:
        n = max(1, round(L / spacing))
        for i in range(n):
            t = (i + 0.5) / n * L
            px, py = ax + ux * t, ay + uy * t
            section(m, px, py, [(z + 0.12, 0.13), (z + height * 0.52, 0.18),
                                (z + height - 0.12, 0.10)], stone, 5)
    else:
        m.beam((ax, ay, z + 0.10), (bx, by, z + 0.10), height * 0.55, stone, depth=0.26)
    m.beam((ax, ay, z + 0.04), (bx, by, z + 0.04), 0.32, trim, depth=0.38)
    m.beam((ax, ay, z + height - 0.10), (bx, by, z + height - 0.10), 0.38, trim,
           depth=0.44)


def _arch_ring(m, xa, xb, ya, yb, y_mid, r_arch, z_spring, z_crown, mat, lod):
    """A ring of voussoirs on the two visible faces of a Roman arch."""
    segs = (8, 6, 3)[lod]
    for i in range(segs):
        a0 = math.pi * i / segs
        a1 = math.pi * (i + 1) / segs
        for side in (-1.0, 1.0):
            y0 = y_mid + side * r_arch * math.cos(a0)
            y1 = y_mid + side * r_arch * math.cos(a1)
            z0 = z_spring + (z_crown - z_spring) * math.sin(a0)
            z1 = z_spring + (z_crown - z_spring) * math.sin(a1)
            yy0, yy1 = min(y0, y1), max(y0, y1)
            xm = 0.5 * (xa + xb)
            _box(m, xm - 5.55, xm + 5.55, yy0, yy1, min(z0, z1) - 0.35,
                 max(z0, z1) + 0.10, mat)


def _ponte_sant_angelo(m, lod, trav, trav_shade, trim, trim_dark, footing):
    """Hadrian's 5-arch travertine Ponte Sant'Angelo spanning the Tiber."""
    x_top, x_bot = -1.5, -3.25
    y_start, y_end = -66.0, -198.0
    hw = 5.3
    z_deck = 0.0
    z_spring = -9.5
    z_crown = -1.6

    def bx(y):
        t = (y - y_start) / (y_end - y_start)
        return x_top + (x_bot - x_top) * t

    n_spans = 5
    span_len = (y_start - y_end) / n_spans

    # Roadway deck slab, cornice, paving and travertine parapets.
    for k in range(n_spans):
        ya = y_start - k * span_len
        yb = y_start - (k + 1) * span_len
        xa, xb = bx(ya), bx(yb)
        lo_d = [(xa - hw, ya, z_crown), (xa + hw, ya, z_crown),
                (xb + hw, yb, z_crown), (xb - hw, yb, z_crown)]
        m.prism(lo_d, [(p[0], p[1], z_deck) for p in lo_d], trav)
        lo_c = [(xa - hw - 0.45, ya, z_deck - 0.55), (xa + hw + 0.45, ya, z_deck - 0.55),
                (xb + hw + 0.45, yb, z_deck - 0.55), (xb - hw - 0.45, yb, z_deck - 0.55)]
        m.prism(lo_c, [(p[0], p[1], z_deck + 0.15) for p in lo_c], trim)
        # Paving joints.
        if lod == 0:
            for j in range(1, 6):
                yy = ya + (yb - ya) * j / 6
                _box(m, bx(yy) - hw + 0.4, bx(yy) + hw - 0.4, yy - 0.06, yy + 0.06,
                     z_deck, z_deck + 0.09, trav_shade)
        # Balustraded parapets on both sides.
        for sgn in (-1.0, 1.0):
            x1 = xa + sgn * (hw - 1.05)
            x2 = xb + sgn * (hw - 1.05)
            _balustrade(m, (x1, ya + 0.2), (x2, yb - 0.2), z_deck + 0.15, 1.25,
                        trav, trim, lod)
        # Semicircular arch ring / haunches leaving genuine open Roman arches.
        arch_segs = (6, 4, 3)[lod]
        y_mid = 0.5 * (ya + yb)
        r_arch = span_len * 0.38
        for s_i in range(arch_segs):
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
        _arch_ring(m, xa, xb, ya, yb, y_mid, r_arch, z_spring, z_crown, trim, lod)

    # Six masonry cutwater piers and bank abutments descending to BASE.
    for p_i in range(n_spans + 1):
        yp = y_start - p_i * span_len
        xp = bx(yp)
        pw_y = 3.2 if 0 < p_i < n_spans else 4.2
        _box(m, xp - hw - 0.6, xp + hw + 0.6, yp - pw_y, yp + pw_y, BASE,
             z_crown + 0.2, trav_shade)
        if 0 < p_i < n_spans:
            # Triangular upstream/downstream stone cutwaters with pyramidal caps.
            _box(m, xp - hw - 2.4, xp + hw + 2.4, yp - 1.6, yp + 1.6, BASE,
                 z_spring + 2.5, footing)
            if lod < 2:
                _rbox_cutwater(m, xp, yp, z_spring + 2.5, trav, lod)
        if 1 <= p_i <= n_spans:
            # Bernini's ten white travertine angel statues on pedestals.
            for sgn in (-1.0, 1.0):
                ax = xp + sgn * (hw - 0.35)
                _box(m, ax - 0.78, ax + 0.78, yp - 0.78, yp + 0.78, z_deck,
                     z_deck + 2.1, trim)
                _box(m, ax - 0.92, ax + 0.92, yp - 0.92, yp + 0.92, z_deck + 2.1,
                     z_deck + 2.3, trim_dark)
                if lod < 2:
                    _angel(m, ax, yp, z_deck + 2.3, 2.6 if lod == 0 else 2.1,
                           trim, trav_shade, lod, sgn)


def _rbox_cutwater(m, xp, yp, z, stone, lod):
    """Pointed pyramidal cap on a bridge cutwater."""
    for side in (-1.0, 1.0):
        lo = [(xp - 1.4, yp + side * 1.4, z), (xp + 1.4, yp + side * 1.4, z),
              (xp + 1.8, yp + side * 0.4, z + 0.0), (xp - 1.8, yp + side * 0.4, z)]
        hi = [(xp - 1.4, yp + side * 1.4, z + 0.6),
              (xp + 1.4, yp + side * 1.4, z + 0.6),
              (xp, yp + side * 0.6, z + 1.6),
              (xp, yp + side * 0.6, z + 1.6)]
        m.prism(lo, hi, stone)


def _angel(m, x, y, z, h, stone, shade, lod, facing):
    """Bernini's draped angel with outstretched wings on a bridge pedestal."""
    n = (8, 6, 5)[lod]
    # Draped body and head as one stacked tapered figure.
    section(m, x, y, [(z, 0.46), (z + h * 0.18, 0.38), (z + h * 0.58, 0.30),
                      (z + h * 0.72, 0.25)], stone, n)
    section(m, x, y, [(z + h * 0.72, 0.21), (z + h * 0.88, 0.17),
                      (z + h, 0.09)], stone, n)
    # Arms clasping the attribute; roots embedded in the torso.
    for sgn in (-1.0, 1.0):
        m.beam((x + sgn * 0.10, y - 0.05, z + h * 0.60),
               (x + sgn * 0.42, y + 0.34, z + h * 0.68), 0.17, stone, sides=5,
               end_width=0.10)
    # Wings, rooted inside the torso.
    for sgn in (-1.0, 1.0):
        lo = [(x + sgn * 0.08, y - 0.22, z + h * 0.48),
              (x + sgn * 1.35, y + 0.10, z + h * 0.92),
              (x + sgn * 1.20, y + 0.30, z + h * 0.80),
              (x + sgn * 0.06, y + 0.12, z + h * 0.44)]
        hi = [(x + sgn * 0.08, y - 0.22, z + h * 0.58),
              (x + sgn * 1.45, y + 0.10, z + h * 1.02),
              (x + sgn * 1.30, y + 0.30, z + h * 0.90),
              (x + sgn * 0.06, y + 0.12, z + h * 0.54)]
        m.prism(lo, hi, stone)


def build(m, lod):
    # Weathered warm Roman ochre-brick, peperino tufa, pale honey travertine and
    # verdigris bronze, all kept below 0.43 linear albedo so noon never clips.
    brick = material("Castel SantAngelo Roman brick", (0.415, 0.270, 0.170), 0.90)
    brick_warm = material("Weathered bastion brick", (0.355, 0.230, 0.150), 0.92)
    tufa = material("Hadrianic Roman peperino tufa", (0.345, 0.305, 0.248), 0.95)
    trav = material("Roman travertine embankment and bridge", (0.420, 0.382, 0.312), 0.86)
    trav_shade = material("Weathered bridge pier travertine", (0.330, 0.300, 0.252), 0.90)
    trim = material("Loggia and angel travertine", (0.428, 0.405, 0.360), 0.82)
    trim_dark = material("Travertine string course", (0.372, 0.350, 0.308), 0.88)
    roof = material("Roman terracotta palace roof", (0.315, 0.145, 0.078), 0.90)
    bronze = material("Archangel Michael patinated bronze", (0.105, 0.165, 0.135), 0.45,
                      metallic=0.58)
    gold = material("Gilded papal finial", (0.428, 0.328, 0.108), 0.38, metallic=0.70)
    void = material("Gallery and arch shadow", (0.040, 0.038, 0.036), 0.97,
                    double_sided=True)
    footing = material("Tiber retaining footings", (0.278, 0.258, 0.220), 0.96)

    # 1. BASTIONED FORTRESS SQUARE AND FOUR CORNER BASTIONS (exact way/8035487).
    m.prism([(x * 1.028, y * 1.028, BASE) for x, y in OUTER_RING],
            [(x * 1.010, y * 1.010, 0.2) for x, y in OUTER_RING], trav_shade)
    m.prism([(x, y, 0.0) for x, y in OUTER_RING],
            [(x, y, 8.8) for x, y in OUTER_RING], trav_shade)
    m.prism([(x, y, 8.8) for x, y in OUTER_RING],
            [(x, y, 14.6) for x, y in OUTER_RING], brick_warm)
    # Stone cordon at the junction of the two curtain bands.
    m.prism([(x * 1.004, y * 1.004, 8.55) for x, y in OUTER_RING],
            [(x * 1.004, y * 1.004, 9.15) for x, y in OUTER_RING], trim_dark)

    # Projecting brick machicolation corbels and crenellations along the curtains.
    curtains = [
        (-35.2, -48.5, 29.5, -50.0),   # South front facing Ponte Sant'Angelo
        (-46.2, -33.5, -45.8, 27.3),   # West flank
        (-30.5, 42.5, 29.4, 40.5),     # North rear
        (41.8, -38.0, 43.4, 25.0),     # East flank
    ]
    for ci, (x0, y0, x1, y1) in enumerate(curtains):
        if lod < 2:
            _corbel_table(m, x0, y0, x1, y1, 13.9, 0.55, 0.75, brick,
                          20 if lod == 0 else 12)
            _battlements(m, x0, y0, x1, y1, 14.55, 1.25, 1.4,
                         18 if lod == 0 else 10, brick)

    # Central south gatehouse portal facing Ponte Sant'Angelo.
    _box(m, -5.5, 3.5, -50.8, -46.5, 0.0, 11.5, trav)
    _box(m, -3.0, 1.0, -51.0, -49.2, 0.0, 6.2, void)
    _box(m, -3.4, 1.4, -51.15, -50.9, 0.0, 6.6, trim)
    if lod < 2:
        _corbel_table(m, -5.5, -50.7, 3.5, -50.7, 8.4, 0.45, 0.55, trim, 6)
        _battlements(m, -5.5, -50.7, 3.5, -50.7, 9.0, 1.1, 1.0, 4, brick)
    # Small gabled terracotta gatehouse roof behind the south parapet.
    _box(m, -10.0, 8.0, -45.0, -35.0, 14.2, 18.2, brick)
    _box(m, -10.5, 8.5, -45.5, -34.5, 18.2, 19.6, roof)
    if lod < 2:
        _box(m, -10.7, 8.7, -45.7, -34.3, 18.0, 18.25, trim_dark)

    # Four bold corner circular bastions with cordons, corbels and crenellations.
    bastions = [
        (-48.0, -46.5, 13.8, 15.8),   # SW Bastione di San Matteo
        (40.5, -49.0, 12.8, 15.8),    # SE Bastione di San Giovanni
        (-47.5, 45.5, 16.5, 15.6),    # NW Bastione di San Marco
        (46.5, 44.0, 17.5, 15.6),     # NE Bastione di San Luca
    ]
    b_segs = (16, 12, 8)[lod]
    for bx, by, br, bh in bastions:
        # Battered base, brick shaft, stone cordons.
        section(m, bx, by, [(0.0, br + 0.9), (2.6, br + 0.7)], trav_shade, b_segs)
        section(m, bx, by, [(2.6, br + 0.7), (bh - 2.2, br + 0.6)], brick, b_segs)
        section(m, bx, by, [(bh - 2.2, br + 0.75), (bh - 1.4, br + 0.75)],
                trim_dark, b_segs)
        # Corbelled machicolation ring under the parapet.
        if lod < 2:
            n_c = 14 if lod == 0 else 9
            for i in range(n_c):
                a = math.tau * i / n_c
                _radial_box(m, bx, by, a, br + 0.85, bh - 1.8, 0.75, 0.55, 0.75,
                            brick_warm)
            for i in range(n_c):
                a = math.tau * i / n_c
                _radial_box(m, bx, by, a, br + 0.55, bh - 0.75, 0.85, 0.55, 0.75, brick)
        section(m, bx, by, [(bh - 1.4, br + 0.95), (bh - 0.9, br + 0.95)], brick_warm,
                b_segs)
        # Crenellated merlons on the bastion crown (capped at the 15.8 m envelope).
        if lod < 2:
            n_m = 14 if lod == 0 else 8
            for i in range(n_m):
                a = math.tau * i / n_m
                _radial_box(m, bx, by, a, br + 0.85, bh - 0.9, 1.25, 0.90, 0.9, brick)
        # Arrow loops and a blind arcade.
        if lod < 2:
            for i in range(8 if lod == 0 else 5):
                a = math.tau * i / (8 if lod == 0 else 5)
                _radial_box(m, bx, by, a, br + 0.50, 6.0, 0.45, 0.24, 1.75, void)

    # 2. COLOSSAL 64 m DIAMETER CYLINDRICAL DRUM OF HADRIAN.
    cx, cy = -0.9, -3.7
    r_d = 32.4
    d_segs = (48, 36, 20)[lod]
    section(m, cx, cy, [(14.0, r_d + 0.5), (21.5, r_d)], tufa, d_segs)
    section(m, cx, cy, [(21.5, r_d), (27.4, r_d)], brick, d_segs)
    # Brick string courses.
    section(m, cx, cy, [(18.2, r_d + 0.56), (18.9, r_d + 0.56)], trim_dark, d_segs)
    section(m, cx, cy, [(24.8, r_d + 0.54), (25.5, r_d + 0.54)], trim_dark, d_segs)
    # Recessed blind arches around the drum.
    if lod < 2:
        n_a = 12 if lod == 0 else 10
        for i in range(n_a):
            a = math.tau * i / n_a
            _radial_box(m, cx, cy, a, r_d + 0.52, 15.2, 2.6, 0.14, 4.5, void)
            # Arch surround: two jambs and a lintel/voussoir cap.
            for sgn in (-1.0, 1.0):
                _radial_box(m, cx, cy, a + sgn * 0.075, r_d + 0.60, 15.0, 0.35,
                            0.22, 4.9, trim_dark)
            _radial_box(m, cx, cy, a, r_d + 0.60, 19.8, 2.0, 0.24, 0.45, trim_dark)
    # Bold projecting corbeled brick machicolation ring.
    section(m, cx, cy, [(26.8, r_d + 0.4), (27.6, r_d + 1.3), (28.6, r_d + 1.3)],
            brick_warm, d_segs)
    if lod < 2:
        n_c = 28 if lod == 0 else 16
        for i in range(n_c):
            a = math.tau * i / n_c
            _radial_box(m, cx, cy, a, r_d + 1.25, 26.7, 1.15, 0.55, 0.95, brick)
    # Open-arched Giretto di Pio IV perimeter walkway atop the drum.
    section(m, cx, cy, [(28.6, r_d - 0.8), (32.0, r_d - 0.8)], void, d_segs)
    section(m, cx, cy, [(31.4, r_d + 1.1), (32.8, r_d + 1.1)], brick, d_segs)
    # Giretto arcade: columns, arches, railing and walkway floor.
    n_g = 28 if lod == 0 else (24 if lod == 1 else 16)
    for i in range(n_g):
        a = math.tau * i / n_g
        px, py = cx + (r_d + 0.4) * math.cos(a), cy + (r_d + 0.4) * math.sin(a)
        section(m, px, py, [(28.7, 0.32), (30.6, 0.26), (31.4, 0.34)], trim,
                (8, 6, 4)[lod])
        if lod == 0:
            # Arch voussoirs spanning to the next column.
            a1 = math.tau * (i + 1) / n_g
            p1x = cx + (r_d + 0.4) * math.cos(a1)
            p1y = cy + (r_d + 0.4) * math.sin(a1)
            m.beam((px, py, 31.25), (p1x, p1y, 31.25), 0.26, trim, sides=4)
            m.beam((px, py, 30.75), (p1x, p1y, 30.75), 0.16, trim_dark, sides=4)
    if lod < 2:
        # Walkway floor and parapet rails.
        section(m, cx, cy, [(28.55, r_d + 0.85), (28.95, r_d + 0.85)], trim_dark,
                d_segs)
        section(m, cx, cy, [(31.95, r_d + 0.75), (32.35, r_d + 0.75)], trim, d_segs)
        for i in range(n_g):
            a = math.tau * i / n_g
            px, py = cx + (r_d + 0.82) * math.cos(a), cy + (r_d + 0.82) * math.sin(a)
            m.beam((px, py, 32.35), (px, py, 33.15), 0.09, trim, sides=4)
        for i in range(n_g):
            a0 = math.tau * i / n_g
            a1 = math.tau * (i + 1) / n_g
            m.beam((cx + (r_d + 0.82) * math.cos(a0),
                    cy + (r_d + 0.82) * math.sin(a0), 33.10),
                   (cx + (r_d + 0.82) * math.cos(a1),
                    cy + (r_d + 0.82) * math.sin(a1), 33.10), 0.10, trim)
    # Papal white-marble coat-of-arms relief plaque on the south front.
    _box(m, cx - 2.6, cx + 2.6, cy - r_d - 0.55, cy - r_d + 0.30, 21.8, 26.4, trim)
    _box(m, cx - 2.1, cx + 2.1, cy - r_d - 0.62, cy - r_d - 0.52, 22.3, 25.9, gold)

    # 3. PAPAL APARTMENT PALACE SUPERSTRUCTURE ATOP THE DRUM.
    _box(m, -15.5, 13.5, -21.0, 14.0, 32.2, 41.6, brick)
    _box(m, -16.2, 14.2, -21.6, 14.6, 41.0, 42.2, trim)
    # Cross-mullioned window rows on the south face.
    if lod < 2:
        for wx in (-12.0, -8.4, -4.8, 1.2, 4.8, 8.4, 12.0):
            for wz in (34.0, 37.2):
                _box(m, wx - 1.05, wx + 1.05, -21.3, -21.05, wz, wz + 2.2, void)
                _box(m, wx - 1.25, wx + 1.25, -21.35, -21.10, wz - 0.28, wz - 0.05,
                     trim_dark)
                _box(m, wx - 0.06, wx + 0.06, -21.32, -21.08, wz, wz + 2.2, trim)
    # Upper rooftop Angel Terrace attic with a shallow terracotta roof.
    _box(m, -12.0, 10.0, -17.5, 10.5, 42.2, 43.2, brick_warm)
    m.block(-1.0, -3.5, 43.2, 22.0, 28.0, 1.0, roof, top=(13.0, 26.0))
    m.beam((-1.0, -16.0, 44.15), (-1.0, 9.0, 44.15), 0.30, trim_dark, depth=0.26)
    if lod < 2:
        for sgn in (-1, 1):
            for wx in (-8.0, -3.0, 3.0, 8.0):
                _box(m, -1.0 + wx - 0.55, -1.0 + wx + 0.55,
                     -17.5 + (0.5 if sgn > 0 else 0.0),
                     10.5 if sgn > 0 else -17.5, 42.35, 43.15, void)
    # East papal loggia wing with a terracotta roof and chimneys.
    _box(m, 8.0, 24.5, -12.0, 16.0, 32.2, 39.2, brick_warm)
    _box(m, 7.6, 24.9, -12.4, 16.4, 39.2, 40.6, roof)
    if lod < 2:
        for wx in (11.0, 15.0, 19.0):
            _box(m, wx - 1.0, wx + 1.0, 16.05, 16.25, 34.0, 37.5, void)
        for cx2, cy2 in ((10.0, -8.0), (19.0, 10.0), (23.0, -4.0)):
            _box(m, cx2 - 0.55, cx2 + 0.55, cy2 - 0.55, cy2 + 0.55, 40.2, 42.4, brick)
            _box(m, cx2 - 0.75, cx2 + 0.75, cy2 - 0.75, cy2 + 0.75, 42.4, 42.8, trim_dark)
    # Iconic open two-column white-marble Loggia of Julius II on the south front.
    _box(m, -6.2, 4.4, -21.5, -20.6, 33.0, 37.6, void)
    _box(m, -6.6, 4.8, -21.7, -20.5, 32.4, 33.2, trim)
    _box(m, -6.6, 4.8, -21.7, -20.5, 37.4, 38.2, trim)
    for lx in (-5.6, -2.2, 1.0, 3.8):
        section(m, lx, -21.05, [(33.0, 0.36), (35.2, 0.30), (37.6, 0.38)], trim,
                (8, 6, 4)[lod])
    if lod == 0:
        _balustrade(m, (-5.8, -21.1), (4.0, -21.1), 38.2, 0.9, trim, trim_dark, lod,
                    spacing=0.7)

    # 4. CROWNING BRONZE ARCHANGEL MICHAEL (Verschaffelt 1753, apex 48.2 m).
    ax, ay = -0.9, -9.0
    _box(m, ax - 1.6, ax + 1.6, ay - 1.6, ay + 1.6, 44.0, 45.4, trim)
    _box(m, ax - 1.9, ax + 1.9, ay - 1.9, ay + 1.9, 45.4, 45.8, trim_dark)
    # Draped torso, head, halo and outstretched wings.
    _box(m, ax - 0.75, ax + 0.75, ay - 0.65, ay + 0.65, 45.8, 47.5, bronze)
    _box(m, ax - 0.50, ax + 0.50, ay - 0.48, ay + 0.48, 47.5, 48.2, bronze)
    _rcol_ring(m, ax, ay, 48.2, 48.5, 0.55, 0.12, 10, gold)
    for sgn in (-1.0, 1.0):
        lo = [(ax + sgn * 0.45, ay - 0.30, 47.0), (ax + sgn * 3.1, ay + 0.8, 48.0),
              (ax + sgn * 3.1, ay + 1.3, 48.0), (ax + sgn * 0.45, ay + 0.2, 47.0)]
        hi = [(ax + sgn * 0.45, ay - 0.30, 47.8), (ax + sgn * 3.3, ay + 0.8, 49.0),
              (ax + sgn * 3.3, ay + 1.3, 49.0), (ax + sgn * 0.45, ay + 0.2, 47.8)]
        m.prism(lo, hi, bronze)
    # Raised sword.
    m.beam((ax + 0.7, ay - 0.2, 46.4), (ax + 1.9, ay - 0.2, 48.7), 0.20, gold,
           sides=6, end_width=0.08)

    # 5. PONTE SANT'ANGELO (5 open travertine arches + 10 angel statues).
    _ponte_sant_angelo(m, lod, trav, trav_shade, trim, trim_dark, footing)


def _rcol_ring(m, x, y, z0, z1, r0, r1, segs, mat):
    section(m, x, y, [(z0, r0), (z1, r1)], mat, segs)


if __name__ == "__main__":
    export("castel-sant-angelo", SIZE, build, grade=(0.0, 0.0))
