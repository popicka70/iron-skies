"""Castel Nuovo (Maschio Angioino), Naples — mid-1944 state (spec 0010, italy-central-south-1944).

Founded 1279 by Charles I of Anjou; rebuilt 1443-1479 by Alfonso V of Aragon
into a massive trapezoidal fortress overlooking Naples Harbour (Molo Beverello)
and Piazza Municipio:
- Five colossal cylindrical Aragonese towers (~36-39 m tall) with battered
  volcanic piperno bases and bold corbeled machicolation crowns: four in dark
  charcoal-grey volcanic piperno stone (San Giorgio NW, Mezzo W-N, Guardia SW,
  Oro NE) and the contrasting golden-buff Neapolitan tufa Torre del Beverello
  (SE corner, topped by a dark piperno machicolation crown).
- Gleaming white Carrara marble Renaissance Triumphal Arch of Alfonso of Aragon
  (1453-68, ~35.5 m high) wedged dramatically between Torre di Mezzo and Torre
  di Guardia on the west entrance front.
- Four warm ochre-buff Neapolitan tufa palace ranges enclosing the trapezoidal
  inner courtyard, including the Gothic Cappella Palatina (east) and the tall
  cubic Sala dei Baroni hall (northeast) crowned by its pale Catalan-Gothic
  octagonal star-ribbed vault dome.

Mid-1944 state:
- Standing intact. Naples was liberated on 1 October 1943 following the Four
  Days of Naples and German port demolitions; Castel Nuovo survived WWII
  structurally intact (no flags added per repo rules).

Terrain height source note:
- Runtime europe-1944 uses 50 m ``apennines-south-1944``. Across relation/
  15009683, heights span 3.14..14.48 m MSL (11.34 m harbourfront slope from
  Piazza Municipio down toward the port quay; centre 9.26 m). Uses
  ``ground_fit = "max_skirt"`` with BASE = -14.0 m battered moat scarp walls.

OSM anchor: relation/15009683 in pinned sud-261204.osm.pbf (10,038.9 m2,
oriented envelope 123.582 x 115.376 m, heading 96.2675 deg: +X east toward
Naples harbour, -X west toward Piazza Municipio and the Triumphal Arch).
All five tower positions, inner courtyard and Cappella Palatina cross-checked
against OSM building:parts way/921479776..788 and way/248506380.

Round 43I (wave 43I, model-only): inside the unchanged footprint, 96.0 deg
heading, Grade point and -14.0 m moat-scarp footings the five artillery towers
gain three stone string courses, two tiers of loopholes, Gothic drum windows
and merloned terrace parapets; the palace ranges gain two tiers of stone-framed
mullioned windows, eaves cornices, merloned roof parapets and courtyard loggia
arcades; the Sala dei Baroni gains corbelled crenellations, Gothic windows and a
ribbed eight-sided vault dome with lantern and oculus; and the Triumphal Arch
gains voussoir rings, dentilled entablature, frieze relief panels, framed
medallions and crowning statues.

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_castel_nuovo.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (123.582, 115.376)
BASE = -14.0

# Exact outer perimeter from relation/15009683 (for deep battered moat scarp footings)
OUTER_RING = [
    (-61.0, -22.8), (-58.6, -27.1), (-54.8, -30.4), (-50.2, -32.2),
    (-45.3, -32.5), (-37.8, -29.0), (6.5, -44.4), (9.7, -52.4),
    (13.4, -55.6), (18.1, -57.5), (23.0, -57.7), (27.8, -56.2),
    (31.8, -53.3), (34.6, -49.2), (35.7, -42.1), (45.1, -26.9),
    (56.0, -30.7), (61.8, -19.2), (58.2, -17.8), (58.0, -12.0),
    (60.0, -10.1), (58.9, -1.6), (60.3, 1.4), (57.0, 4.2),
    (56.2, 31.7), (60.5, 37.0), (61.8, 41.8), (61.4, 46.7),
    (59.4, 51.3), (52.7, 56.7), (45.3, 57.7), (41.7, 56.8),
    (35.6, 52.4), (33.7, 49.1), (32.4, 41.8), (33.2, 37.3),
    (19.5, 36.8), (19.3, 44.1), (-32.5, 41.5), (-34.0, 44.8),
    (-40.7, 50.3), (-48.1, 51.3), (-55.0, 48.5), (-59.7, 42.7),
    (-61.0, 35.4), (-57.8, 27.4), (-49.9, 22.5), (-49.9, 19.1),
    (-55.3, 16.8), (-58.0, 14.2), (-61.1, 7.4), (-60.5, 0.0),
    (-58.8, -3.1), (-60.7, -4.3), (-60.8, -8.4), (-59.3, -9.8),
    (-61.6, -15.4),
]


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _poly_prism(m, pts, z0, z1, mat):
    m.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)


def _wbox(m, cx, cy, z0, along, depth, h, nx, mat):
    """Wall-local box: ``along`` runs on the wall face, ``depth`` through the normal."""
    if nx:
        _box(m, cx - depth * 0.5, cx + depth * 0.5, cy - along * 0.5, cy + along * 0.5, z0, z0 + h, mat)
    else:
        _box(m, cx - along * 0.5, cx + along * 0.5, cy - depth * 0.5, cy + depth * 0.5, z0, z0 + h, mat)


def _face_window(m, x, y, nx, ny, z0, w, h, mats, lod, *, lights=2, sill=False, hood=True):
    """Stone-framed mullioned window on an axis-aligned wall face."""
    glass, stone = mats["window"], mats["trim"]
    tu, tv = ny, -nx
    # Glass panel (0.06 m proud of the wall so the dark recess reads).
    depth = 0.32
    off = 0.06 - depth * 0.5
    _wbox(m, x + nx * off, y + ny * off, z0, w, depth, h, nx, glass)
    if lod >= 2:
        return
    for s in (-1, 1):
        a = s * (w * 0.5 + 0.15)
        _wbox(m, x + tu * a - nx * 0.03, y + tv * a - ny * 0.03, z0 - 0.16, 0.30, 0.38, h + 0.5, nx, stone)
    if sill and lod == 0:
        _wbox(m, x - nx * 0.02, y - ny * 0.02, z0 - 0.44, w + 0.70, 0.44, 0.34, nx, stone)
    if hood and lod == 0:
        _wbox(m, x - nx * 0.02, y - ny * 0.02, z0 + h + 0.02, w + 0.52, 0.40, 0.30, nx, stone)
        _wbox(m, x - nx * 0.02, y - ny * 0.02, z0 + h + 0.32, w * 0.66, 0.38, 0.28, nx, stone)
    if lights >= 2 and lod == 0:
        for i in range(1, lights):
            a = w * (i / lights - 0.5)
            _wbox(m, x + tu * a + nx * 0.02, y + tv * a + ny * 0.02, z0, 0.14, 0.38, h - 0.10, nx, stone)


def _rot_box(m, cx, cy, z0, length, width, h, yaw, mat):
    ca, sa = math.cos(yaw), math.sin(yaw)
    hl, hw = length * 0.5, width * 0.5
    corners = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
    lo = [(cx + ca * dx * hl - sa * dy * hw, cy + sa * dx * hl + ca * dy * hw, z0) for dx, dy in corners]
    hi = [(x, y, z0 + h) for x, y, _ in lo]
    m.prism(lo, hi, mat)


def _line_window(m, x, y, tx, ty, nx, ny, z0, w, h, mats, lod, lights=2):
    """Stone-framed window on an arbitrary wall line (tx,ty) with outward normal (nx,ny)."""
    glass, stone = mats["window"], mats["trim"]
    yaw = math.atan2(-nx, ny)
    depth = 0.32
    off = 0.06 - depth * 0.5
    _rot_box(m, x + nx * off, y + ny * off, z0, w, depth, h, yaw, glass)
    if lod >= 2:
        return
    for s in (-1, 1):
        a = s * (w * 0.5 + 0.15)
        _rot_box(m, x + tx * a - nx * 0.03, y + ty * a - ny * 0.03, z0 - 0.16,
                 0.30, 0.38, h + 0.5, yaw, stone)
    if lights >= 2 and lod == 0:
        for i in range(1, lights):
            a = w * (i / lights - 0.5)
            _rot_box(m, x + tx * a + nx * 0.02, y + ty * a + ny * 0.02, z0,
                     0.14, 0.38, h - 0.10, yaw, stone)


def _line_row(m, x0, y0, x1, y1, nx, ny, count, z0, length, depth, h, mat, *, inset=0.0):
    """Evenly spaced boxes (merlons, corbels) along a wall line, offset along the normal."""
    dx, dy = x1 - x0, y1 - y0
    yaw = math.atan2(dy, dx)
    for i in range(count):
        f = (i + 0.5) / count
        cx = x0 + dx * f + nx * inset
        cy = y0 + dy * f + ny * inset
        _rot_box(m, cx, cy, z0, length, depth, h, yaw, mat)


def _line_windows(m, x0, y0, x1, y1, nx, ny, count, levels, w, h, mats, lod):
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    if length < 1e-3:
        return
    tx, ty = dx / length, dy / length
    for i in range(count):
        f = (i + 0.5) / count
        for z0 in levels:
            _line_window(m, x0 + dx * f, y0 + dy * f, tx, ty, nx, ny, z0, w, h, mats, lod)


def _arcade(m, p0, p1, bays, z0, spring, mats, lod):
    """Single-storey round-arched loggia arcade along a wall line p0 -> p1."""
    stone = mats["trim"]
    dark = mats["window"]
    x0, y0 = p0
    x1, y1 = p1
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    if length < 1e-3:
        return
    tx, ty = dx / length, dy / length
    nx, ny = ty, -tx
    # Recessed dark passage behind the arcade.
    _box(m, min(x0, x1) - 0.2, max(x0, x1) + 0.2, min(y0, y1) - 0.2, max(y0, y1) + 0.2,
         z0 + 0.5, spring - 0.4, dark)
    # Piers and semicircular arch heads.
    for i in range(bays + 1):
        f = i / bays
        px, py = x0 + dx * f, y0 + dy * f
        _box(m, px - 0.45, px + 0.45, py - 0.45, py + 0.45, z0, spring, stone)
        if i < bays:
            f2 = (i + 1) / bays
            qx, qy = x0 + dx * f2, y0 + dy * f2
            mx, my = 0.5 * (px + qx), 0.5 * (py + qy)
            r = 0.5 * math.hypot(qx - px, qy - py)
            prev = (px + nx * 0.0, py + ny * 0.0, spring)
            n_seg = 4 if lod == 0 else 2
            for k in range(1, n_seg + 1):
                a = math.pi * k / n_seg
                ax = mx + (px - mx) * math.cos(a)
                ay = my + (py - my) * math.cos(a)
                az = spring + r * math.sin(a)
                m.beam(prev, (ax, ay, az), 0.42, stone, depth=0.7, sides=4)
                prev = (ax, ay, az)


def _tower_ring(m, cx, cy, z, r, mats, lod, *, h=0.55, sides=20):
    section(m, cx, cy, [(z, r + 0.55), (z + h, r + 0.55)], mats["trim"], sides)


def _aragonese_tower(m, cx, cy, r_shaft, r_base, h_top, lod, shaft_mat, crown_mat, base_mat, roof_mat, mats):
    """Colossal cylindrical Aragonese artillery tower with steep battered volcanic scarp,
    bold projecting corbeled machicolation crown and dark recessed terrace deck."""
    segs = (28, 18, 10)[lod]
    trim = mats["trim"]
    # Massive steeply battered lower frustum skirt descending into the moat (BASE..9.5 m)
    section(m, cx, cy, [(BASE, r_base + 1.0), (0.0, r_base), (9.0, r_shaft + 0.5)], base_mat, segs)
    # Stone torus string-course collar (z = 8.8..9.9 m)
    section(m, cx, cy, [(8.8, r_shaft + 0.85), (9.9, r_shaft + 0.85)], crown_mat, segs)
    # Main cylindrical tower drum (z = 9.9..h_top - 4.4 m)
    z_mach = h_top - 4.4
    section(m, cx, cy, [(9.9, r_shaft), (z_mach, r_shaft)], shaft_mat, segs)
    # Three weathered stone string courses round the drum (lod 0/1).
    if lod < 2:
        for zz in (z_mach * 0.42, z_mach * 0.66):
            _tower_ring(m, cx, cy, zz, r_shaft, mats, lod)
    # Bold stepped corbeled machicolation crown (signature silhouette in cn_aerial_ccby3.jpg!)
    section(m, cx, cy, [
        (z_mach, r_shaft),
        (z_mach + 1.3, r_shaft + 1.25),
        (h_top - 0.5, r_shaft + 1.25),
    ], crown_mat, segs)
    # Recessed terracotta-paved artillery terrace deck
    section(m, cx, cy, [(h_top - 0.6, r_shaft + 0.2), (h_top - 0.1, r_shaft + 0.2)], roof_mat, segs)
    if lod < 2:
        n_corb = 24 if lod == 0 else 12
        for i in range(n_corb):
            a = math.tau * i / n_corb
            px = cx + (r_shaft + 1.05) * math.cos(a)
            py = cy + (r_shaft + 1.05) * math.sin(a)
            _box(m, px - 0.52, px + 0.52, py - 0.52, py + 0.52, h_top - 0.5, h_top + 0.65, crown_mat)
        # Merloned terrace parapet and two tiers of loopholes in the drum.
        n_mer = 10 if lod == 0 else 6
        for i in range(n_mer):
            a = math.tau * (i + 0.5) / n_mer
            px = cx + (r_shaft + 1.15) * math.cos(a)
            py = cy + (r_shaft + 1.15) * math.sin(a)
            _box(m, px - 0.62, px + 0.62, py - 0.62, py + 0.62, h_top - 0.55, h_top + 1.05, crown_mat)
        if lod == 0:
            for zz in (13.5, 20.5):
                for i in range(8):
                    a = math.tau * (i + 0.5) / 8 + 0.2
                    px = cx + r_shaft * math.cos(a)
                    py = cy + r_shaft * math.sin(a)
                    _box(m, px - 0.26, px + 0.26, py - 0.26, py + 0.26, zz, zz + 2.3, mats["window"])
            # Gothic drum windows with stone surrounds.
            for i in range(4):
                a = math.tau * (i + 0.5) / 4
                px = cx + (r_shaft + 0.05) * math.cos(a)
                py = cy + (r_shaft + 0.05) * math.sin(a)
                w = 1.5
                _box(m, px - w * 0.5, px + w * 0.5, py - 0.28, py + 0.28, 25.0, 31.5, mats["window"])
                _box(m, px - w * 0.5 - 0.3, px + w * 0.5 + 0.3, py - 0.34, py + 0.34, 24.6, 25.4, trim)
                _box(m, px - w * 0.5 - 0.3, px + w * 0.5 + 0.3, py - 0.34, py + 0.34, 31.6, 32.3, trim)


def _triumphal_arch(m, lod, marble, marble_shade, void, mats):
    """Renaissance White Carrara Marble Triumphal Arch of Alfonso of Aragon (1453-68),
    wedged cleanly in the 7.8 m gap between Torre di Mezzo and Torre di Guardia (y = -10.6..-2.8)."""
    y0, y1 = -10.6, -2.8
    ym = 0.5 * (y0 + y1)
    xf = -58.8
    xb = -47.0
    # Solid white marble lower gate pier frame (z = 0..14.5 m) with arched entrance
    _box(m, xb, xf, y0, y1, 0.0, 14.5, marble)
    _box(m, xf - 0.35, xf + 1.4, ym - 2.1, ym + 2.1, 0.0, 9.2, void)
    # Classical entablature & sculpted triumphal frieze band (z = 14.2..20.2 m)
    _box(m, xb, xf - 0.7, y0 - 0.2, y1 + 0.2, 14.2, 15.8, marble_shade)
    _box(m, xb, xf - 0.2, y0, y1, 15.8, 19.0, marble)
    _box(m, xb, xf - 0.8, y0 - 0.25, y1 + 0.25, 19.0, 20.4, marble_shade)
    # Upper triumphal arch loggia storey (z = 20.4..30.0 m) with deep recessed round arch
    _box(m, xb, xf, y0, y1, 20.4, 30.0, marble)
    _box(m, xf - 0.35, xf + 1.6, ym - 2.1, ym + 2.1, 21.0, 27.6, void)
    # Crowning semicircular marble lunette pediment + statue pinnacle reaching 36.2 m (cn_aerial_ccby3.jpg!)
    _box(m, xb, xf - 0.7, y0 - 0.2, y1 + 0.2, 29.8, 31.2, marble_shade)
    n_arc = 8 if lod == 0 else 5
    rad = 3.4
    # Extrude semicircular lunette in X via stacked slabs for clean manifold faces
    for z_step, half_w in ((31.2, 3.4), (32.4, 3.0), (33.5, 2.3), (34.4, 1.4)):
        _box(m, xb + 1.5, xf, ym - half_w, ym + half_w, z_step, z_step + 1.25, marble)
    _box(m, xf - 0.2, xf + 0.8, ym - 0.65, ym + 0.65, 35.4, 37.2, marble)
    if lod < 2:
        # Voussoir rings around both arched openings.
        for z_c, hh, nn in ((0.0, 9.2, 9), (21.0, 6.6, 7)):
            r = 2.1
            prev = None
            for k in range(nn + 1):
                a = math.pi * k / nn
                pt = (xf - 0.10, ym - r * math.cos(a), z_c + hh + r * math.sin(a))
                if prev is not None:
                    m.beam(prev, pt, 0.34, marble_shade, sides=4)
                prev = pt
        # Paired Corinthian marble columns framing both arch levels (LOD0/1)
        col_s = 8 if lod == 0 else 6
        for cy_c in (y0 + 0.65, y0 + 1.65, y1 - 1.65, y1 - 0.65):
            section(m, xf - 0.35, cy_c, [(1.2, 0.36), (14.2, 0.32)], marble, col_s)
            section(m, xf - 0.35, cy_c, [(20.4, 0.34), (29.8, 0.30)], marble, col_s)
            _box(m, xf - 0.62, xf - 0.08, cy_c - 0.46, cy_c + 0.46, 1.05, 1.55, marble_shade)
            _box(m, xf - 0.62, xf - 0.08, cy_c - 0.44, cy_c + 0.44, 13.85, 14.35, marble_shade)
        # Dentilled cornices and frieze relief panels.
        if lod == 0:
            for k in range(14):
                yy = y0 + 0.35 + k * (y1 - y0 - 0.7) / 13
                _box(m, xf - 0.32, xf - 0.06, yy - 0.12, yy + 0.12, 19.1, 19.55, marble_shade)
                _box(m, xf - 0.32, xf - 0.06, yy - 0.12, yy + 0.12, 15.9, 16.25, marble_shade)
            for k, (zz, hh) in enumerate(((16.4, 2.2), (16.4, 2.2))):
                _box(m, xf - 0.26, xf - 0.10, y0 + 0.5 + k * 5.4, y0 + 3.4 + k * 5.4, zz, zz + hh, marble_shade)
            # Beaded marble medallions flanking the upper arch.
            for yy in (y0 + 1.4, y1 - 1.4):
                zc = 24.0
                for k in range(10):
                    a = math.tau * (k + 0.5) / 10
                    _box(m, xf - 0.28, xf - 0.06, yy + 0.62 * math.cos(a) - 0.16,
                         yy + 0.62 * math.cos(a) + 0.16, zc + 0.62 * math.sin(a) - 0.16,
                         zc + 0.62 * math.sin(a) + 0.16, marble_shade)


def build(m, lod):
    # Authentic Naples palette calibrated directly from cn_aerial_ccby3.jpg:
    # deep charcoal-brown volcanic piperno towers (4 of 5), warm golden-buff Neapolitan
    # tufa royal palace & SE Torre del Beverello, crisp white Carrara marble Triumphal Arch,
    # pale Catalan-Gothic Sala dei Baroni dome, terracotta courtyard roofs.
    piperno = material("Naples dark volcanic piperno", (0.145, 0.140, 0.135), 0.92)
    piperno_dark = material("Piperno machicolation and scarp", (0.105, 0.102, 0.098), 0.95)
    tufa = material("Neapolitan golden-buff tufa", (0.40, 0.325, 0.208), 0.90)
    tufa_warm = material("Weathered Neapolitan tufa", (0.34, 0.27, 0.17), 0.92)
    marble = material("Carrara white marble Triumphal Arch", (0.42, 0.405, 0.375), 0.80)
    marble_shade = material("Shaded marble arch relief", (0.33, 0.32, 0.295), 0.84)
    dome_stone = material("Sala dei Baroni pale stone vault", (0.415, 0.385, 0.32), 0.86)
    roof = material("Neapolitan terracotta palace roof", (0.34, 0.14, 0.08), 0.90)
    court_floor = material("Castle courtyard paving", (0.28, 0.26, 0.22), 0.95)
    void = material("Arch and window shadow", (0.040, 0.038, 0.036), 0.98, double_sided=True)
    trim = material("Aragonese pale stone trim", (0.36, 0.32, 0.25), 0.88)
    window = material("Palace window shadow", (0.045, 0.043, 0.040), 0.95)
    # Cap the light stone materials at <=0.43 linear RGB so noon sun never clips.
    mats = {"trim": trim, "window": window, "roof": roof, "stone": marble_shade}

    # 1. MASSIVE BATTERED MOAT SCARP BASE & COURTYARD FLOOR (exact relation/15009683, CCW!)
    _poly_prism(m, OUTER_RING, BASE, 2.2, piperno_dark)
    _box(m, -33.0, 23.0, -24.0, 26.0, 1.8, 3.2, court_floor)
    # Weathered stone cordon along the top of the battered scarp.
    if lod < 2:
        ring = [(x * 1.004, y * 1.004) for x, y in OUTER_RING]
        _poly_prism(m, ring, 2.05, 2.6, trim)

    # 2. FOUR ROYAL PALACE RANGES ENCLOSING THE TRAPEZOIDAL INNER COURTYARD
    #    West Gatehouse Range behind Triumphal Arch (x = -48.5..-29.8, y = -20..+24.5)
    _box(m, -48.5, -29.8, -20.0, 24.5, 0.0, 24.5, tufa)
    _box(m, -49.0, -29.4, -20.5, 25.0, 23.6, 25.2, piperno_dark)
    _box(m, -47.0, -31.0, -18.5, 23.0, 25.0, 26.4, roof)
    #    West curtain corbeled wall between NW San Giorgio and W-N Mezzo (y = 14..29)
    _box(m, -51.5, -44.0, 14.0, 29.0, 0.0, 22.8, tufa_warm)
    _box(m, -52.2, -43.5, 13.5, 29.5, 22.0, 23.8, piperno_dark)

    #    North Royal Range linking NW San Giorgio to NE Sala dei Baroni (x = -36..+22, y = +23.5..+42.5)
    _box(m, -36.0, 22.0, 23.5, 42.5, 0.0, 26.2, tufa)
    _box(m, -36.5, 22.5, 23.0, 43.0, 25.4, 26.8, piperno_dark)
    _box(m, -34.5, 20.5, 25.0, 41.0, 26.6, 28.4, roof)

    #    MASSIVE CUBIC SALA DEI BARONI HALL (NE keep: x = +19.5..+56.5, y = +4.0..+38.0, z = 0..34.0 m!)
    _box(m, 19.5, 56.5, 4.0, 38.0, 0.0, 33.2, tufa)
    _box(m, 19.0, 57.0, 3.5, 38.5, 32.4, 34.0, piperno_dark)
    _box(m, 21.0, 55.0, 5.5, 36.5, 33.8, 34.5, roof)
    if lod < 2:
        step = 3.2 if lod == 0 else 6.4
        for mx in [19.6 + i * step for i in range(int(36.8 / step) + 1)]:
            _box(m, mx - 0.6, mx + 0.6, 37.6, 38.6, 34.0, 35.1, piperno_dark)
            _box(m, mx - 0.6, mx + 0.6, 3.4, 4.4, 34.0, 35.1, piperno_dark)
        for my in [4.6 + i * step for i in range(int(32.8 / step) + 1)]:
            _box(m, 56.0, 57.0, my - 0.6, my + 0.6, 34.0, 35.1, piperno_dark)
            _box(m, 19.0, 20.0, my - 0.6, my + 0.6, 34.0, 35.1, piperno_dark)
    #    Pale Catalan-Gothic octagonal star-ribbed vault cupola rising above Sala dei Baroni roof
    dom_s = (8, 8, 6)[lod]
    section(m, 38.0, 21.0, [
        (34.0, 12.6), (36.0, 11.8), (37.8, 8.8), (39.0, 4.5), (39.6, 1.4),
    ], dome_stone, dom_s, math.pi / 8)
    if lod < 2:
        # Eight star ribs, a collar ring and four oculus openings in the drum.
        for k in range(8):
            a = k * math.tau / 8 + math.pi / 8
            p = (38.0 + 12.1 * math.cos(a), 21.0 + 12.1 * math.sin(a), 35.6)
            q = (38.0 + 1.6 * math.cos(a), 21.0 + 1.6 * math.sin(a), 39.4)
            m.beam(p, q, 0.34, trim, sides=4)
        section(m, 38.0, 21.0, [(36.5, 11.9), (36.9, 11.9)], trim, dom_s, math.pi / 8)
        if lod == 0:
            for k in range(4):
                a = k * math.tau / 4 + math.pi / 8
                _box(m, 38.0 + 10.6 * math.cos(a) - 0.5, 38.0 + 10.6 * math.cos(a) + 0.5,
                     21.0 + 10.6 * math.sin(a) - 0.5, 21.0 + 10.6 * math.sin(a) + 0.5,
                     36.9, 37.7, void)
            m.beam((38.0, 21.0, 39.4), (38.0, 21.0, 40.1), 0.16, trim, sides=6, end_width=0.05)

    #    East Cappella Palatina & Seaward Curtain Range (way/248506380: x = +21..+58, y = -12..+5)
    _box(m, 21.0, 58.0, -12.0, 5.0, 0.0, 27.6, tufa_warm)
    _box(m, 20.5, 58.5, -12.5, 5.5, 26.8, 28.2, piperno_dark)
    _box(m, 22.0, 56.5, -10.5, 3.5, 28.0, 30.0, roof)
    #    Projecting SE Harbour Curtain linking Cappella Palatina to Torre del Beverello (STRICTLY CCW!)
    se_wing = [(17.5, -26.8), (34.5, -42.0), (56.0, -30.5), (58.2, -18.5), (58.0, -12.0), (21.2, -11.0)]
    _poly_prism(m, se_wing, 0.0, 23.0, tufa_warm)
    _poly_prism(m, se_wing, 22.4, 23.8, piperno_dark)
    _poly_prism(m, [(22.0, -25.5), (35.0, -38.0), (53.5, -29.0), (55.5, -18.5), (55.5, -13.5), (23.0, -13.0)], 23.6, 24.8, roof)

    #    Diagonal South Curtain Range linking SW Torre di Guardia to SE Torre del Beverello (CCW!)
    s_wing = [(-38.0, -29.0), (10.5, -45.5), (18.0, -26.5), (-30.0, -10.8)]
    _poly_prism(m, s_wing, 0.0, 24.5, tufa)
    _poly_prism(m, s_wing, 23.8, 25.2, piperno_dark)
    _poly_prism(m, [(-35.5, -27.2), (9.0, -42.2), (15.5, -27.2), (-29.0, -12.6)], 25.0, 26.2, roof)
    # Windows and merloned parapets along the blank harbour and south curtains.
    if lod < 2:
        _line_windows(m, -37.0, -29.2, 8.0, -43.8, -0.31, -0.95, 5, (6.0, 14.0), 2.0, 5.0, mats, lod)
        _line_windows(m, -37.0, -29.2, 8.0, -43.8, 0.31, 0.95, 5, (6.0, 14.0), 2.0, 5.0, mats, lod)
        _line_windows(m, 35.0, -41.2, 54.5, -30.6, 0.66, -0.75, 3, (6.0, 14.0), 2.0, 5.0, mats, lod)
        _line_windows(m, 35.0, -41.2, 54.5, -30.6, -0.66, 0.75, 4, (6.0, 14.0), 2.0, 5.0, mats, lod)
        _line_windows(m, -51.5, 15.5, -51.5, 27.5, -1.0, 0.0, 2, (6.0, 14.0), 1.8, 5.0, mats, lod)
        if lod == 0:
            _line_row(m, -37.0, -29.4, 8.0, -44.0, -0.31, -0.95, 16, 25.2, 0.9, 0.9, 1.2, piperno_dark, inset=0.2)
            _line_row(m, 34.6, -41.4, 55.0, -30.7, 0.66, -0.75, 8, 23.8, 0.9, 0.9, 1.2, piperno_dark, inset=0.2)
            _line_row(m, -51.5, 15.0, -51.5, 28.0, -1.0, 0.0, 5, 23.8, 0.9, 0.9, 1.2, piperno_dark, inset=0.2)

    #    Two tiers of stone-framed mullioned windows and courtyard loggia arcades.
    if lod < 2:
        for wy in (35.5, 28.5):  # north range, outer (y=42.5) and courtyard (y=23.5) faces
            nx, ny = 0.0, (1.0 if wy > 30 else -1.0)
            fy = 42.5 if wy > 30 else 23.5
            for wx in (-30.0, -20.0, -8.0, 4.0, 14.0):
                for z0 in (11.0, 18.6):
                    _face_window(m, wx, fy, nx, ny, z0, 2.0, 5.2, mats, lod, lights=2,
                                 sill=(lod == 0))
        for wx, nx in ((-48.5, -1.0), (-29.8, 1.0)):  # west gatehouse outer/inner faces
            for wy in (-12.0, 0.0, 12.0):
                for z0 in (10.5, 18.0):
                    _face_window(m, wx, wy, nx, 0.0, z0, 1.8, 5.0, mats, lod, lights=2,
                                 sill=(lod == 0))
        for wx, nx in ((58.0, 1.0), (21.0, -1.0)):  # Cappella Palatina seaward/courtyard faces
            for wy in (-8.0, -3.0, 2.0):
                for z0 in (11.0, 18.4):
                    _face_window(m, wx, wy, nx, 0.0, z0, 1.8, 5.2, mats, lod, lights=2,
                                 sill=(lod == 0))
        # Loggia arcades on the courtyard faces (ground and first floor).
        if lod == 0:
            _arcade(m, (-28.0, 23.5), (18.0, 23.5), 6, 2.2, 6.4, mats, 0)
            _arcade(m, (-28.0, 23.5), (18.0, 23.5), 6, 11.2, 15.4, mats, 0)
            _arcade(m, (-29.8, -16.0), (-29.8, 20.0), 4, 2.2, 6.4, mats, 0)
            _arcade(m, (21.0, -10.0), (21.0, 22.0), 4, 2.2, 6.4, mats, 0)

    #    Sala dei Baroni Gothic windows, corbel table and roof cresting.
    if lod < 2:
        for wy, ny in ((38.0, 1.0), (4.0, -1.0)):
            for wx in (28.0, 38.0, 48.0):
                for z0 in (14.0, 24.0):
                    _face_window(m, wx, wy, 0.0, ny, z0, 2.2, 6.0, mats, lod, lights=2,
                                 sill=(lod == 0))
        for wx, nx in ((56.5, 1.0), (19.5, -1.0)):
            for wy in (12.0, 21.0, 30.0):
                _face_window(m, wx, wy, nx, 0.0, 15.0, 2.0, 5.4, mats, lod, lights=2)
        if lod == 0:
            for k in range(10):
                yy = 5.6 + k * 3.4
                _box(m, 18.9, 19.6, yy - 0.35, yy + 0.35, 30.6, 32.4, trim)
                _box(m, 56.4, 57.1, yy - 0.35, yy + 0.35, 30.6, 32.4, trim)

    # 3. FIVE COLOSSAL CYLINDRICAL ARAGONESE TOWERS (exact relation/15009683 positions!)
    #    Four dark charcoal volcanic piperno towers (sleek shafts above flared battered bases!):
    _aragonese_tower(m, -47.5, 37.2, 10.0, 13.8, 37.0, lod, piperno, piperno_dark, piperno_dark, roof, mats)  # NW Torre di San Giorgio
    _aragonese_tower(m, -49.2, 7.2, 8.8, 12.0, 36.0, lod, piperno, piperno_dark, piperno_dark, roof, mats)    # W-N Torre di Mezzo
    _aragonese_tower(m, -49.5, -20.6, 8.8, 12.0, 36.0, lod, piperno, piperno_dark, piperno_dark, roof, mats)  # SW Torre di Guardia
    _aragonese_tower(m, 47.2, 43.2, 10.6, 14.4, 38.5, lod, piperno, piperno_dark, piperno_dark, roof, mats)   # NE Torre dell'Oro
    #    Fifth tower — SE Torre del Beverello in distinctive pale GOLDEN-BUFF TUFA with dark piperno crown!
    _aragonese_tower(m, 21.8, -44.2, 10.0, 13.5, 39.5, lod, tufa, piperno_dark, piperno_dark, roof, mats)

    # 4. WHITE CARRARA MARBLE TRIUMPHAL ARCH OF ALFONSO OF ARAGON (cleanly framed between Mezzo & Guardia!)
    _triumphal_arch(m, lod, marble, marble_shade, void, mats)


if __name__ == "__main__":
    export("castel-nuovo", SIZE, build, grade=(0.0, 0.0))
