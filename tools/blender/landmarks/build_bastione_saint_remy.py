"""Bastione di Saint Remy, Cagliari, Sardinia — mid-1944 bombed state (spec 0010).

Monumental neoclassical bastion and grand staircase built 1896-1902 (engineers Giuseppe
Costa & Fulgenzio Setti) in warm cream-ochre Sardinian limestone (Pietra Forte) uniting
the older Spanish bastions of Sperone, Zecca and Santa Caterina below Cagliari's hilltop
Castello district:
- Expansive Terrazza Umberto I (~24 m above Piazza Costituzione) with classical balustrade,
  Corinthian giant-order pilasters, sculpted entablature/cornice, and the Passeggiata
  Coperta covered gallery along the SW flank.
- Concave neoclassical south-east facade facing Piazza Costituzione with paired Corinthian
  columns, round-arched corner pavilions, grand double scissor staircase wrapping a central
  lower arch niche, and crowning Triumphal Arch.

Mid-1944 state:
- Severely bombed in the heavy Allied air raid of 17 February 1943 on Cagliari: the grand
  double flight of steps and the crowning Triumphal Arch were half-destroyed (faithfully
  reconstructed only in 1955-58). Modelled in mid-1944 with the Terrazza Umberto I and
  main limestone bastions standing, the left/SW concave wing and one shattered pier/arch-
  springing of the Triumphal Arch surviving jaggedly, and the central Triumphal Arch vault
  plus right stair flight blown out into a scorched breach spilling crushed limestone
  rubble down the staircase onto Piazza Costituzione.  Wave 34A deepens (never sanitises)
  that war damage: the breach now exposes fractured ashlar edges and a vaulted brick/rubble
  core, the surviving arch springing is a ragged brick-and-stone quarter arch, and broken
  stair/balustrade fragments lie across the rubble apron.

Wave 34A model-only polish (no placement changes): the curved/battered bastion curtain
gains fluted giant-order Corinthian pilasters with bases, capitals and a sculpted
entablature/cornice ring; the tall walls carry two tiers of deeply recessed arched blind
arcades (Passeggiata Coperta bays) with stone surrounds; the Terrazza Umberto I edge gains
a limestone vase-baluster balustrade and inlaid flagstone paving bands; the bombed section
keeps its 1943 state with jagged fractured masonry and exposed brick core.

OSM anchor: relation/14402172 ('Bastione di Saint Remy') in isole-261204.osm.pbf
(6,537.2 m2, oriented envelope 118.271 x 89.998 m, long edge bearing 37.0699 deg:
+X NE toward Via Regina Margherita / Castello, +Y NW uphill Castello, -Y/-X SE/S
downhill toward Piazza Costituzione where the grand staircase & bombed arch face).
Height source: europe-30m-tiles-1944 (47.74..67.74 m MSL, 20.00 m hillside relief;
Grade marker at H_max (3.04, 45.00) with deep -28 m limestone scarp footings descending
below Piazza Costituzione — no black max_skirt).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_bastione_saint_remy.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (118.271, 89.998)
BASE = -28.0       # 39.74 m MSL: 8 m below Piazza Costituzione (47.74 m) to cover full 20 m slope
TERRACE_Z = 2.8    # 70.54 m MSL: ~22.8 m above Piazza Costituzione (published ~24 m)
PIAZZA_Z = -19.2   # ~48.5 m MSL street level at foot of the grand staircase


def _rot(cx, cy, yaw_deg, lx, ly):
    r = math.radians(yaw_deg)
    c, s = math.cos(r), math.sin(r)
    return cx + lx * c - ly * s, cy + lx * s + ly * c


def _rbox(m, cx, cy, yaw_deg, w, l, z0, z1, mat, *, top_scale=1.0):
    hw, hl = w * 0.5, l * 0.5
    lo = [(*_rot(cx, cy, yaw_deg, dx * hw, dy * hl), z0)
          for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    hi = [(*_rot(cx, cy, yaw_deg, dx * hw * top_scale, dy * hl * top_scale), z1)
          for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.prism(lo, hi, mat)


def _poly_prism(m, pts, z0, z1, mat):
    """Convex polygon vertical prism (CCW verified)."""
    area2 = sum(pts[i][0] * pts[(i + 1) % len(pts)][1]
                - pts[(i + 1) % len(pts)][0] * pts[i][1]
                for i in range(len(pts)))
    p = list(pts) if area2 > 0 else list(reversed(pts))
    m.prism([(x, y, z0) for x, y in p], [(x, y, z1) for x, y in p], mat)


def _rubble_mound(m, cx, cy, rx, ry, z0, h, mat, lod, seed=0):
    sides = (12, 7, 5)[lod]
    base_ring, mid_ring = [], []
    for i in range(sides):
        a = math.tau * i / sides + seed * 0.41
        wob = 1.0 + 0.17 * math.sin(3 * a + seed) + 0.10 * math.cos(5 * a - seed)
        base_ring.append((cx + rx * wob * math.cos(a), cy + ry * wob * math.sin(a), z0))
        mid_ring.append((cx + rx * 0.62 * wob * math.cos(a + 0.1),
                         cy + ry * 0.62 * wob * math.sin(a + 0.1),
                         z0 + h * (0.52 + 0.16 * math.sin(2 * a + seed))))
    apex = (cx + 0.22 * rx * math.cos(seed * 2.3),
            cy + 0.22 * ry * math.sin(seed * 1.7), z0 + h * 0.78)
    start = len(m.verts)
    m.verts.extend([*base_ring, *mid_ring, apex])
    faces = []
    ai = 2 * sides
    for i in range(sides):
        j = (i + 1) % sides
        faces.append((i, j, sides + j, sides + i))
        faces.append((sides + i, sides + j, ai))
    m.add_faces(start, faces, mat)
    if lod == 0:
        # angular broken slabs poking out of the pile, not a smooth cone
        for k in range(3):
            a = math.tau * k / 3 + seed
            bx = cx + 0.42 * rx * math.cos(a)
            by = cy + 0.42 * ry * math.sin(a)
            _rbox(m, bx, by, 23.0 * k + 11.0 * seed, rx * 0.30, ry * 0.22,
                  z0 + h * 0.42, z0 + h * (0.62 + 0.06 * k), mat)


def _edge(a, b):
    """Return (dx, dy, length, yaw_deg) for the edge a -> b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    ln = math.hypot(dx, dy)
    return dx, dy, ln, math.degrees(math.atan2(dy, dx))


def _outward(mx, my, nx, ny, cx, cy):
    if (mx + nx - cx) ** 2 + (my + ny - cy) ** 2 < (mx - cx) ** 2 + (my - cy) ** 2:
        return -nx, -ny
    return nx, ny


def _arch_panel(m, cx, cy, ux, uy, nx, ny, z0, w, h, mat, *, off=0.06, lod=0):
    """Flat arched recess panel laid on a vertical wall face."""
    hw = w * 0.5
    r = hw
    spring = z0 + max(0.2, h - r)
    n = (8, 5, 3)[lod]
    pts2 = [(-hw, z0), (hw, z0), (hw, spring)]
    for i in range(1, n):
        a = math.pi * i / n
        pts2.append((r * math.cos(a), spring + r * math.sin(a)))
    pts2.append((-hw, spring))
    pts = [(cx + ux * u + nx * off, cy + uy * u + ny * off, z) for u, z in pts2]
    m.add(pts, [tuple(range(len(pts)))], mat)


def _arch_ring(m, cx, cy, ux, uy, nx, ny, z0, w, h, mat, *, off=0.10,
               depth=0.34, t=0.34, lod=0):
    """Projecting stone archivolt around an arched opening (jambs + ring)."""
    hw = w * 0.5
    r = hw
    spring = z0 + max(0.2, h - r)
    # jambs
    for s in (-1, 1):
        u0 = s * hw
        u1 = s * (hw + t)
        quad = [(u0, z0 - t), (u1, z0 - t), (u1, spring), (u0, spring)]
        lo = [(cx + ux * u + nx * off, cy + uy * u + ny * off, z) for u, z in quad]
        hi = [(x + nx * depth, y + ny * depth, z) for x, y, z in lo]
        m.prism(lo, hi, mat)
    # archivolt ring
    n = (6, 4, 2)[lod]
    for i in range(n):
        a0, a1 = math.pi * i / n, math.pi * (i + 1) / n

        def P(rad, ang):
            return (cx + ux * rad * math.cos(ang) + nx * off,
                    cy + uy * rad * math.cos(ang) + ny * off,
                    spring + rad * math.sin(ang))
        lo = [P(r, a0), P(r + t, a0), P(r + t, a1), P(r, a1)]
        hi = [(x + nx * depth, y + ny * depth, z) for x, y, z in lo]
        m.prism(lo, hi, mat)
    if lod == 0:
        # keystone
        quad = [(-0.22, spring + r - 0.12), (0.22, spring + r - 0.12),
                (0.28, spring + r + t * 1.05), (-0.28, spring + r + t * 1.05)]
        lo = [(cx + ux * u + nx * off, cy + uy * u + ny * off, z) for u, z in quad]
        hi = [(x + nx * depth * 1.15, y + ny * depth * 1.15, z) for x, y, z in lo]
        m.prism(lo, hi, mat)


def _pilaster(m, cx, cy, yaw, nx, ny, z0, z1, mat, trim, lod, *, w=1.05, depth=0.5):
    """Engaged fluted giant-order pilaster with base, shaft and capital."""
    off = depth * 0.5
    px, py = cx + nx * off, cy + ny * off
    # plinth/base
    _rbox(m, px, py, yaw, w * 1.35, depth * 1.25, z0, z0 + 0.95, trim)
    # shaft
    _rbox(m, px, py, yaw, w, depth, z0 + 0.95, z1 - 0.85, mat)
    # flutes (shallow shadow grooves)
    if lod == 0:
        for f in (-0.30, -0.10, 0.10, 0.30):
            fx, fy = _rot(px, py, yaw, f * w, 0)
            _rbox(m, fx, fy, yaw, w * 0.10, depth * 1.06, z0 + 1.25, z1 - 1.15,
                  trim)
    # capital: necking + abacus + volute blocks
    _rbox(m, px, py, yaw, w * 1.06, depth * 1.06, z1 - 0.85, z1 - 0.45, trim,
          top_scale=1.06)
    _rbox(m, px, py, yaw, w * 1.42, depth * 1.30, z1 - 0.45, z1 - 0.12, trim)
    if lod == 0:
        for s in (-1, 1):
            vx, vy = _rot(px, py, yaw, s * w * 0.58, 0)
            _rbox(m, vx + nx * 0.06, vy + ny * 0.06, yaw, 0.34, depth * 1.20,
                  z1 - 0.52, z1 - 0.14, mat)


def _balustrade(m, a, b, cx, cy, lod, stone, trim):
    """Limestone vase-baluster parapet along a terrace edge."""
    dx, dy, L, yaw = _edge(a, b)
    ux, uy = dx / L, dy / L
    nx, ny = _outward(0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1]),
                      dy / L, -dx / L, cx, cy)
    top = TERRACE_Z + 0.5
    # continuous plinth and coping
    _rbox(m, 0.5 * (a[0] + b[0]) + nx * 0.22, 0.5 * (a[1] + b[1]) + ny * 0.22,
          yaw, L, 0.60, top, top + 0.30, trim)
    _rbox(m, 0.5 * (a[0] + b[0]) + nx * 0.20, 0.5 * (a[1] + b[1]) + ny * 0.20,
          yaw, L, 0.54, top + 1.10, top + 1.30, trim)
    if lod >= 2:
        _rbox(m, 0.5 * (a[0] + b[0]) + nx * 0.20, 0.5 * (a[1] + b[1]) + ny * 0.20,
              yaw, L, 0.48, top + 0.30, top + 1.10, stone)
        return
    # piers and vase balusters
    n_pier = max(2, int(L // 3.6))
    for k in range(n_pier + 1):
        t = k / n_pier
        px, py = a[0] + dx * t + nx * 0.20, a[1] + dy * t + ny * 0.20
        _rbox(m, px, py, yaw, 0.62, 0.56, top + 0.30, top + 1.12, trim)
    if lod == 1:
        return
    for k in range(n_pier):
        t0 = k / n_pier
        for j in range(1, 4):
            t = t0 + j / (4 * n_pier)
            px, py = a[0] + dx * t + nx * 0.20, a[1] + dy * t + ny * 0.20
            # turned vase: narrow waist + swelled body
            _rbox(m, px, py, yaw, 0.16, 0.16, top + 0.30, top + 0.48, stone)
            _rbox(m, px, py, yaw, 0.28, 0.28, top + 0.48, top + 0.80, stone,
                  top_scale=0.55)
            _rbox(m, px, py, yaw, 0.34, 0.34, top + 0.80, top + 0.92, stone,
                  top_scale=0.9)
            _rbox(m, px, py, yaw, 0.16, 0.16, top + 0.92, top + 1.10, stone)


def _facade(m, a, b, cx, cy, lod, mats):
    """Giant-order articulated bastion curtain along one terrace edge."""
    stone, stone_dark, trim, rust, void, brick = (
        mats["stone"], mats["stone_dark"], mats["trim"], mats["rust"],
        mats["void"], mats["brick"])
    dx, dy, L, yaw = _edge(a, b)
    ux, uy = dx / L, dy / L
    nx, ny = _outward(0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1]),
                      dy / L, -dx / L, cx, cy)

    # battered rusticated ashlar courses from the piazza to the upper order
    n_courses = 7 if lod == 0 else (5 if lod == 1 else 3)
    for i in range(n_courses):
        z = PIAZZA_Z + 1.0 + (TERRACE_Z - 4.0 - PIAZZA_Z - 1.0) * i / max(1, n_courses - 1)
        _rbox(m, 0.5 * (a[0] + b[0]) + nx * 0.09,
              0.5 * (a[1] + b[1]) + ny * 0.09, yaw, L, 0.20, z, z + 0.34, rust)

    n_bays = max(3, int(L // 8.0))
    bay_w = L / n_bays
    win_w = min(3.0, bay_w * 0.54)
    for k in range(n_bays):
        t = (k + 0.5) / n_bays
        bx, by = a[0] + dx * t, a[1] + dy * t
        # lower tier Passeggiata Coperta bay
        zb = PIAZZA_Z + 3.2
        _arch_panel(m, bx, by, ux, uy, nx, ny, zb, win_w, 5.6, void, off=0.10,
                    lod=lod)
        if lod < 2:
            _arch_ring(m, bx, by, ux, uy, nx, ny, zb, win_w, 5.6, trim, off=0.12,
                       depth=0.30, t=0.30, lod=lod)
        # upper tier tall gallery bay
        zu = -11.4
        _arch_panel(m, bx, by, ux, uy, nx, ny, zu, win_w, 7.4, void, off=0.10,
                    lod=lod)
        if lod < 2:
            _arch_ring(m, bx, by, ux, uy, nx, ny, zu, win_w, 7.4, trim, off=0.12,
                       depth=0.30, t=0.32, lod=lod)
            # balcony ledge under the upper bay
            _rbox(m, bx + nx * 0.22, by + ny * 0.22, yaw, win_w + 0.9, 0.55,
                  zu - 0.42, zu - 0.16, trim)

    # giant-order pilasters on the bay divisions
    for k in range(n_bays + 1):
        t = k / n_bays
        px, py = a[0] + dx * t, a[1] + dy * t
        _pilaster(m, px, py, yaw, nx, ny, PIAZZA_Z + 1.0, TERRACE_Z - 1.2,
                  stone, trim, lod, w=max(0.9, bay_w * 0.13))

    # sculpted entablature: architrave/frieze/cornice with dentils
    ex, ey = 0.5 * (a[0] + b[0]) + nx * 0.26, 0.5 * (a[1] + b[1]) + ny * 0.26
    _rbox(m, ex, ey, yaw, L, 0.86, TERRACE_Z - 1.15, TERRACE_Z - 0.72, trim)
    _rbox(m, ex, ey, yaw, L, 0.98, TERRACE_Z - 0.72, TERRACE_Z - 0.38, stone)
    _rbox(m, ex + nx * 0.08, ey + ny * 0.08, yaw, L, 1.10,
          TERRACE_Z - 0.38, TERRACE_Z - 0.02, trim)
    if lod < 2:
        n_d = max(3, int(L // 1.35))
        for i in range(n_d):
            t = (i + 0.5) / n_d
            px, py = a[0] + dx * t + nx * 0.42, a[1] + dy * t + ny * 0.42
            _rbox(m, px, py, yaw, 0.26, 0.34, TERRACE_Z - 0.66, TERRACE_Z - 0.38,
                  trim)


def _point_in_poly(x, y, pts):
    inside = False
    n = len(pts)
    for i in range(n):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % n]
        if (y0 > y) != (y1 > y):
            xin = (x1 - x0) * (y - y0) / (y1 - y0) + x0
            if x < xin:
                inside = not inside
    return inside


def _paving(m, pts, cx, cy, lod, paving, joint):
    """Flagstone paving articulation: inset border bands and interior joint grid."""
    n = len(pts)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        if L < 6.0:
            continue
        ux, uy = dx / L, dy / L
        nx, ny = _outward(0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1]),
                          dy / L, -dx / L, cx, cy)
        yaw = math.degrees(math.atan2(dy, dx))
        # inner border band
        _rbox(m, 0.5 * (a[0] + b[0]) - nx * 1.55, 0.5 * (a[1] + b[1]) - ny * 1.55,
              yaw, L - 1.2, 1.05, TERRACE_Z + 0.51, TERRACE_Z + 0.58, joint)
        # outer border band against the balustrade
        _rbox(m, 0.5 * (a[0] + b[0]) - nx * 0.55, 0.5 * (a[1] + b[1]) - ny * 0.55,
              yaw, L, 0.55, TERRACE_Z + 0.51, TERRACE_Z + 0.59, paving)
    if lod != 0:
        return
    # interior flagstone joint grid (segments kept only inside the terrace)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    step = 6.0
    x = min(xs) + step
    while x < max(xs):
        y = min(ys)
        while y < max(ys):
            if _point_in_poly(x, y + 0.6, pts) and _point_in_poly(x, y + 5.6, pts):
                _rbox(m, x, y + 3.0, 90.0, 5.2, 0.16,
                      TERRACE_Z + 0.51, TERRACE_Z + 0.555, joint)
            y += 6.0
        x += step
    y = min(ys) + step
    while y < max(ys):
        x = min(xs)
        while x < max(xs):
            if _point_in_poly(x + 0.6, y, pts) and _point_in_poly(x + 5.6, y, pts):
                _rbox(m, x + 3.0, y, 0.0, 5.2, 0.16,
                      TERRACE_Z + 0.51, TERRACE_Z + 0.555, joint)
            x += 6.0
        y += step



def build(mesh, lod):
    # Warm cream-ochre Sardinian Pietra Forte limestone calibrated in linear RGB for noon sun
    stone = material("Pietra Forte limestone", (0.42, 0.34, 0.22), 0.88,
                     double_sided=True)
    stone_dark = material("Rusticated lower bastion", (0.28, 0.23, 0.15), 0.93,
                          double_sided=True)
    trim = material("Carved Corinthian limestone", (0.50, 0.42, 0.28), 0.84,
                    double_sided=True)
    rust = material("Battered rusticated ashlar", (0.33, 0.27, 0.18), 0.95,
                    double_sided=True)
    paving = material("Terrazza Umberto I paving", (0.28, 0.23, 0.15), 0.94)
    paving_light = material("Terrazza flagstone joints", (0.36, 0.30, 0.20), 0.92)
    brick = material("Exposed 1943 vault brick core", (0.30, 0.14, 0.09), 0.96,
                     double_sided=True)
    rubble = material("1943 crushed limestone rubble", (0.44, 0.36, 0.24), 0.96)
    scorch = material("1943 bomb-scorched limestone", (0.14, 0.12, 0.10), 0.96)
    void = material("Passeggiata Coperta arch shadow", (0.045, 0.040, 0.035),
                    0.96, double_sided=True)

    # 1. Main Bastion Body & Terrazza Umberto I decomposed into 4 clean convex blocks
    # matching the exact 64-vertex OSM polygon relation/14402172 (zero concave folding!).
    # Block A: Main broad SW & central Terrazza Umberto I plateau (x = -57..+14, y = -34..+42)
    poly_a = [
        (-57.6, -28.0), (-51.5, -35.0), (-16.0, -37.5), (14.5, -21.0),
        (14.5, 16.0), (4.0, 41.5), (-6.2, 41.5), (-35.0, 35.2),
        (-49.5, 40.5), (-54.0, 44.5), (-55.8, 42.5), (-57.4, 6.0),
    ]
    _poly_prism(mesh, poly_a, BASE, -4.0, stone_dark)
    _poly_prism(mesh, poly_a, -4.0, TERRACE_Z, stone)
    _poly_prism(mesh, poly_a, TERRACE_Z, TERRACE_Z + 0.5, paving)

    # Block B: NE projecting Sperone / Viale Regina Margherita bastion wing (x = +14..+59, y = -21..+24)
    poly_b = [
        (14.0, -21.5), (58.8, 0.8), (48.6, 19.4), (45.5, 24.8),
        (31.3, 16.4), (16.2, 10.2), (14.0, 16.0),
    ]
    _poly_prism(mesh, poly_b, BASE, -4.0, stone_dark)
    _poly_prism(mesh, poly_b, -4.0, TERRACE_Z, stone)
    _poly_prism(mesh, poly_b, TERRACE_Z, TERRACE_Z + 0.5, paving)

    # Block C: Upper NW Bastione di Santa Caterina terrace step (along high Castello flank, y = +22..+42)
    poly_c = [(-36.0, 26.0), (-6.0, 26.0), (4.0, 41.5), (-6.2, 41.5), (-35.0, 35.2)]
    _poly_prism(mesh, poly_c, TERRACE_Z, TERRACE_Z + 4.4, stone)
    _poly_prism(mesh, poly_c, TERRACE_Z + 4.4, TERRACE_Z + 5.0, trim)

    mats = {"stone": stone, "stone_dark": stone_dark, "trim": trim, "rust": rust,
            "void": void, "brick": brick}

    # Continuous classical stone cornice & balustraded parapet around Terrazza Umberto I
    parapet_edges = [
        ((-57.2, 42.0), (-57.4, -27.5)),      # SW Passeggiata Coperta flank
        ((-15.0, -37.2), (58.6, 0.8)),        # SE Viale Regina Margherita flank
        ((58.6, 0.8), (45.5, 24.6)),          # NE end wall
    ]
    for a, b in parapet_edges:
        _facade(mesh, a, b, -2.0, 0.0, lod, mats)
        _balustrade(mesh, a, b, -2.0, 0.0, lod, stone, trim)

    # Flagstone paving articulation over the main terrace plateau
    _paving(mesh, poly_a, -2.0, 0.0, lod, paving_light, trim)
    if lod < 2:
        _paving(mesh, poly_b, 30.0, 2.0, lod, paving_light, trim)

    # 2. Monumental Piazza Costituzione Concave Facade, Double Scissor Staircase & BOMBED 1943 Triumphal Arch!
    # Centred at the south staircase bulge (v26..v45: cx = -35.5, cy = -38.5, facing -Y/SSE, yaw = -14 deg).
    # In arch-local coords: u along facade (-22..+22 m), v outward toward Piazza Costituzione (-Y = +v).
    acx, acy, ayaw = -35.5, -38.2, -14.0

    def at(u, v):
        # Local +u = right/east along facade, +v = outward toward Piazza Costituzione (-Y rotated)
        r = math.radians(ayaw)
        c, s = math.cos(r), math.sin(r)
        return acx + u * c + v * s, acy + u * s - v * c

    # Lower rusticated terrace wall behind the scissor staircase (front face at v = +4.8 m)
    _rbox(mesh, *at(0.0, 1.0), ayaw, 37.0, 7.6, BASE, PIAZZA_Z + 9.8, stone_dark)
    # rustication courses on the lower wall
    for i in range(5 if lod == 0 else 3):
        z = PIAZZA_Z + 0.4 + i * 1.8
        _rbox(mesh, *at(0.0, 4.9), ayaw, 36.0, 0.35, z, z + 0.42, rust)
    # Central lower arched fountain/grotto niche at foot of stairs (ref cagliari_cc0.jpg!)
    if lod < 2:
        _rbox(mesh, *at(0.0, 4.9), ayaw, 6.4, 0.9, PIAZZA_Z, PIAZZA_Z + 7.4, void)
        _rbox(mesh, *at(0.0, 4.95), ayaw, 7.6, 0.7, PIAZZA_Z + 7.4, PIAZZA_Z + 8.4, trim)
        _arch_ring(mesh, *at(0.0, 4.95), *(_rot(0, 0, ayaw, 1, 0)),
                   *(_rot(0, 0, ayaw, 0, -1)), PIAZZA_Z, 6.4, 7.4, trim,
                   off=0.10, depth=0.34, t=0.36, lod=lod)

    # Left (SW, u = -21..-9 m) curving neoclassical wing — SURVIVED PARTLY INTACT IN 1943!
    _rbox(mesh, *at(-16.0, 0.5), ayaw + 12.0, 13.5, 8.2, BASE, TERRACE_Z + 1.2, stone)
    _rbox(mesh, *at(-16.0, 0.5), ayaw + 12.0, 14.0, 8.7, TERRACE_Z + 0.6, TERRACE_Z + 1.8, trim)
    if lod < 2:
        # Tall round-arched corner pavilion window, 3 frieze openings & Corinthian columns (cagliari_cc0.jpg)
        _rbox(mesh, *at(-18.5, 4.65), ayaw + 12.0, 3.4, 0.8, PIAZZA_Z + 10.6, TERRACE_Z - 1.4, void)
        for fu in (-14.2, -12.0, -9.8):
            _rbox(mesh, *at(fu, 4.5), ayaw + 12.0, 1.4, 0.7, TERRACE_Z - 3.6, TERRACE_Z - 1.5, void)
        for cu in (-21.0, -15.6, -10.5):
            section(mesh, *at(cu, 4.7), [(PIAZZA_Z + 9.8, 0.65), (TERRACE_Z + 0.4, 0.56)],
                    trim, (10, 6, 4)[lod])
            # Corinthian capital on the surviving colonnade
            _rbox(mesh, *at(cu, 4.7), ayaw + 12.0, 1.7, 1.6, TERRACE_Z + 0.0,
                  TERRACE_Z + 0.6, trim)
        # string course + entablature over the surviving wing
        _rbox(mesh, *at(-16.0, 4.35), ayaw + 12.0, 13.8, 0.45, TERRACE_Z - 2.2,
              TERRACE_Z - 1.7, trim)
        _rbox(mesh, *at(-16.0, 4.35), ayaw + 12.0, 14.4, 0.62, TERRACE_Z + 0.6,
              TERRACE_Z + 1.1, trim)
    # Left grand ascending stair ramp proud in front of lower wall (v = +5.2..+8.4 m, intact in 1944!)
    for st in range(7):
        t = st / 7.0
        _rbox(mesh, *at(-17.5 + t * 13.0, 6.8), ayaw, 2.6, 3.8,
              BASE, PIAZZA_Z + 1.6 + t * 8.6, trim if st % 2 == 0 else stone)
        # Outer stair balustrade parapet
        _rbox(mesh, *at(-17.5 + t * 13.0, 8.5), ayaw, 2.7, 0.55,
              PIAZZA_Z + 1.6 + t * 8.6, PIAZZA_Z + 2.8 + t * 8.6, trim)

    # Right (NE, u = +9..+21 m) wing — HEAVILY DAMAGED IN 17 FEB 1943 RAID!
    _rbox(mesh, *at(16.0, 0.2), ayaw - 12.0, 13.5, 8.0, BASE, PIAZZA_Z + 14.8, stone)
    # Jagged stepped broken upper parapet on right pavilion
    _rbox(mesh, *at(18.8, 0.2), ayaw - 12.0, 7.2, 8.2, PIAZZA_Z + 14.8, TERRACE_Z - 0.6, stone)
    _rbox(mesh, *at(13.2, 0.2), ayaw - 12.0, 4.8, 8.0, PIAZZA_Z + 14.8, PIAZZA_Z + 18.2, scorch)
    if lod < 2:
        # Shattered right stair flight (only lower 3 steps left; upper steps collapsed into rubble!)
        for st in range(3):
            t = st / 7.0
            _rbox(mesh, *at(17.5 - t * 6.5, 6.8), ayaw, 2.6, 3.8,
                  BASE, PIAZZA_Z + 1.6 + t * 4.2, stone_dark)
        section(mesh, *at(19.8, 4.4), [(PIAZZA_Z + 9.8, 0.65), (TERRACE_Z - 1.0, 0.55)], trim, (10, 6, 4)[lod])
        section(mesh, *at(12.0, 4.4), [(PIAZZA_Z + 9.8, 0.65), (PIAZZA_Z + 14.8, 0.52)], scorch, (10, 6, 4)[lod])

    # 3. HALF-DESTROYED TRIUMPHAL ARCH (17 February 1943 bombing state!)
    # Left pier (-u) stands jaggedly to z = +13.2 m with paired Corinthian columns and a
    # curved broken quarter-arch springing out over the open central breach!
    _rbox(mesh, *at(-5.6, 1.5), ayaw, 4.4, 5.2, PIAZZA_Z + 9.4, TERRACE_Z + 9.8, stone)
    _rbox(mesh, *at(-5.6, 1.5), ayaw, 4.8, 5.6, TERRACE_Z + 9.4, TERRACE_Z + 10.6, trim)
    # Curved broken quarter-arch springing (3 stepped voussoir blocks arching over the breach!)
    _rbox(mesh, *at(-3.2, 1.5), ayaw, 2.0, 4.6, TERRACE_Z + 6.4, TERRACE_Z + 9.6, stone)
    _rbox(mesh, *at(-1.8, 1.5), ayaw, 1.8, 4.4, TERRACE_Z + 7.6, TERRACE_Z + 9.8, scorch)
    _rbox(mesh, *at(-0.6, 1.5), ayaw, 1.3, 4.0, TERRACE_Z + 8.4, TERRACE_Z + 9.6, scorch)
    if lod < 2:
        section(mesh, *at(-7.3, 4.4), [(PIAZZA_Z + 9.8, 0.68), (TERRACE_Z + 9.4, 0.58)], trim, (10, 6, 4)[lod])
        section(mesh, *at(-3.8, 4.4), [(PIAZZA_Z + 9.8, 0.68), (TERRACE_Z + 7.8, 0.56)], trim, (10, 6, 4)[lod])
        # ragged fractured ashlar along the surviving pier crown
        for j, (u, zz, w, dd) in enumerate((( -6.6, 9.8, 1.2, 4.9),
                                            (-4.5, 10.05, 1.0, 4.6),
                                            (-2.6, 10.3, 0.9, 4.2))):
            _rbox(mesh, *at(u, 1.5), ayaw, w, dd, TERRACE_Z + zz - 0.35,
                  TERRACE_Z + zz + 0.35, stone if j % 2 else scorch)

    # Blasted-down right Triumphal Arch pier stump (u = +3.8..+7.6, shattered down to z = TERRACE_Z + 3.2 m!)
    _rbox(mesh, *at(5.6, 1.5), ayaw, 4.0, 5.0, PIAZZA_Z + 9.4, TERRACE_Z + 2.8, scorch)
    _rbox(mesh, *at(6.6, 1.5), ayaw, 2.0, 4.6, TERRACE_Z + 2.6, TERRACE_Z + 5.2, stone)
    # exposed vaulted brick core behind / inside the broken arch piers
    if lod < 2:
        _rbox(mesh, *at(3.0, 0.2), ayaw, 7.4, 3.4, PIAZZA_Z + 9.6,
              TERRACE_Z + 4.2, brick)
        for j in range(4):
            u = 0.6 + j * 1.1
            _rbox(mesh, *at(u, 0.9), ayaw, 0.55, 3.9,
                  TERRACE_Z + 3.0 + 0.5 * j, TERRACE_Z + 3.7 + 0.5 * j,
                  brick if j % 2 else scorch)
        # broken brick voussoir courses springing off the right stump
        for j in range(4):
            a = math.radians(20 + j * 17)
            rr = 3.4
            u = 3.4 + rr * math.cos(a)
            zz = TERRACE_Z + 3.0 + rr * math.sin(a)
            _rbox(mesh, *at(u, 1.5), ayaw, 0.9, 3.6, zz, zz + 0.75,
                  brick if j % 2 else stone)
        # jagged fractured ashlar edge above the breach spandrels
        for j in range(6):
            u = -1.2 + j * 1.0
            zz = TERRACE_Z + 8.7 + 0.35 * math.sin(j * 1.7)
            _rbox(mesh, *at(u, 1.5), ayaw, 0.75, 4.2, zz, zz + 0.55,
                  stone if j % 2 else scorch)

    # 4. Cascading 1943 Crushed-Limestone Rubble Avalanche pouring down the bombed arch & right stairs!
    rubble_mounds = [
        (*at( 1.5, 2.5), 6.8, 5.6, PIAZZA_Z + 9.4, 3.6, 1),   # arch breach pile at top landing
        (*at( 7.2, 6.2), 7.6, 5.4, PIAZZA_Z + 2.2, 5.4, 2),   # rubble avalanche choking shattered right stairs
        (*at( 2.0, 8.0), 7.2, 5.2, PIAZZA_Z - 1.0, 4.2, 3),   # lower debris apron onto Piazza Costituzione
        (*at( 8.8, 9.0), 6.2, 4.8, PIAZZA_Z - 1.0, 3.2, 4),   # right debris toe
        (*at( 1.5, -3.5), 6.8, 5.4, TERRACE_Z + 0.2, 2.0, 5), # shattered arch blocks on Terrazza Umberto I
    ]
    for rx, ry, rdx, rdy, rz0, rh, sd in rubble_mounds:
        _rubble_mound(mesh, rx, ry, rdx, rdy, rz0, rh, rubble if sd % 2 else stone, lod, seed=sd)

    # tumbled ashlar / brick fragments scattered across the debris apron
    if lod == 0:
        for j, (u, v, s, zz) in enumerate(((-0.5, 5.4, 1.1, 0.3),
                                           (2.8, 4.2, 0.8, 0.6),
                                           (4.6, 7.4, 1.3, 0.2),
                                           (6.4, 9.6, 0.9, 0.1),
                                           (-1.8, 7.2, 0.7, 0.25),
                                           (9.6, 6.0, 1.0, 0.35))):
            bx, by = at(u, v)
            _rbox(mesh, bx, by, ayaw + 9 * math.sin(j * 2.1), s * 1.6, s,
                  PIAZZA_Z - 0.8, PIAZZA_Z + zz + 0.9,
                  brick if j % 3 == 0 else stone)
        # fallen balustrade fragments on the surviving left stair
        for j, u in enumerate((-14.0, -11.5, -9.0)):
            _rbox(mesh, *at(u, 9.6), ayaw + 18.0, 1.7, 0.7, PIAZZA_Z + 5.4 + j * 1.2,
                  PIAZZA_Z + 6.1 + j * 1.2, trim)


if __name__ == "__main__":
    export("bastione-saint-remy", SIZE, build, grade=(3.04, 45.00))
