"""Bastione di Saint Remy, Cagliari, Sardinia — mid-1944 bombed state (spec 0010).

Monumental neoclassical bastion and grand staircase built 1896-1902 (engineers Giuseppe
Costa & Fulgenzio Setti) in warm cream-ochre Sardinian limestone (Pietra Forte) uniting
the older Spanish bastions of Sperone, Zecca and Santa Caterina below Cagliari's hilltop
Castello district:
- Expansive Terrazza Umberto I (~24 m above Piazza Costituzione) with classical balustrade,
  Corinthian pilasters, and the Passeggiata Coperta covered gallery along the SW flank.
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
  rubble down the staircase onto Piazza Costituzione.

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
    sides = (10, 6, 5)[lod]
    base_ring, mid_ring = [], []
    for i in range(sides):
        a = math.tau * i / sides + seed * 0.41
        wob = 1.0 + 0.17 * math.sin(3 * a + seed) + 0.10 * math.cos(5 * a - seed)
        base_ring.append((cx + rx * wob * math.cos(a), cy + ry * wob * math.sin(a), z0))
        mid_ring.append((cx + rx * 0.52 * wob * math.cos(a + 0.1),
                         cy + ry * 0.52 * wob * math.sin(a + 0.1),
                         z0 + h * (0.56 + 0.14 * math.sin(2 * a + seed))))
    apex = (cx, cy, z0 + h)
    start = len(m.verts)
    m.verts.extend([*base_ring, *mid_ring, apex])
    faces = []
    ai = 2 * sides
    for i in range(sides):
        j = (i + 1) % sides
        faces.append((i, j, sides + j, sides + i))
        faces.append((sides + i, sides + j, ai))
    m.add_faces(start, faces, mat)


def build(mesh, lod):
    # Warm cream-ochre Sardinian Pietra Forte limestone calibrated in linear RGB for noon sun
    stone = material("Pietra Forte limestone", (0.42, 0.34, 0.22), 0.88)
    stone_dark = material("Rusticated lower bastion", (0.28, 0.23, 0.15), 0.93)
    trim = material("Carved Corinthian limestone", (0.50, 0.42, 0.28), 0.84)
    paving = material("Terrazza Umberto I paving", (0.28, 0.23, 0.15), 0.94)
    rubble = material("1943 crushed limestone rubble", (0.44, 0.36, 0.24), 0.96)
    scorch = material("1943 bomb-scorched limestone", (0.14, 0.12, 0.10), 0.96)
    void = material("Passeggiata Coperta arch shadow", (0.045, 0.040, 0.035), 0.96, double_sided=True)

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

    # Continuous classical stone cornice & balustraded parapet around Terrazza Umberto I
    parapet_edges = [
        ((-57.2, 42.0), (-57.4, -27.5)),      # SW Passeggiata Coperta flank
        ((-15.0, -37.2), (58.6, 0.8)),        # SE Viale Regina Margherita flank
        ((58.6, 0.8), (45.5, 24.6)),          # NE end wall
    ]
    for (x0, y0), (x1, y1) in parapet_edges:
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy)
        yaw = math.degrees(math.atan2(dy, dx))
        mx, my = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        _rbox(mesh, mx, my, yaw, ln, 1.5, TERRACE_Z - 0.6, TERRACE_Z + 1.4, trim)
        # Neoclassical arched Passeggiata Coperta / bastion facade bays along the tall walls!
        if lod < 2:
            nx, ny = dy / ln, -dx / ln
            n_bays = max(3, int(ln // 8.5))
            for k in range(n_bays):
                t = (k + 0.5) / n_bays
                bx, by = x0 + dx * t, y0 + dy * t
                # Paired Corinthian pilaster & tall round-arched gallery window on upper tier
                _rbox(mesh, bx - nx * 0.15, by - ny * 0.15, yaw, 3.2, 0.7, TERRACE_Z - 11.2, TERRACE_Z - 2.6, void)
                if lod == 0:
                    px, py = x0 + dx * (k / n_bays), y0 + dy * (k / n_bays)
                    _rbox(mesh, px + nx * 0.15, py + ny * 0.15, yaw, 1.2, 0.9, TERRACE_Z - 12.2, TERRACE_Z - 1.2, trim)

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
    # Central lower arched fountain/grotto niche at foot of stairs (ref cagliari_cc0.jpg!)
    if lod < 2:
        _rbox(mesh, *at(0.0, 4.9), ayaw, 6.4, 0.9, PIAZZA_Z, PIAZZA_Z + 7.4, void)
        _rbox(mesh, *at(0.0, 4.95), ayaw, 7.6, 0.7, PIAZZA_Z + 7.4, PIAZZA_Z + 8.4, trim)

    # Left (SW, u = -21..-9 m) curving neoclassical wing — SURVIVED PARTLY INTACT IN 1943!
    _rbox(mesh, *at(-16.0, 0.5), ayaw + 12.0, 13.5, 8.2, BASE, TERRACE_Z + 1.2, stone)
    _rbox(mesh, *at(-16.0, 0.5), ayaw + 12.0, 14.0, 8.7, TERRACE_Z + 0.6, TERRACE_Z + 1.8, trim)
    if lod < 2:
        # Tall round-arched corner pavilion window, 3 frieze openings & Corinthian columns (cagliari_cc0.jpg)
        _rbox(mesh, *at(-18.5, 4.65), ayaw + 12.0, 3.4, 0.8, PIAZZA_Z + 10.6, TERRACE_Z - 1.4, void)
        for fu in (-14.2, -12.0, -9.8):
            _rbox(mesh, *at(fu, 4.5), ayaw + 12.0, 1.4, 0.7, TERRACE_Z - 3.6, TERRACE_Z - 1.5, void)
        for cu in (-21.0, -15.6, -10.5):
            section(mesh, *at(cu, 4.7), [(PIAZZA_Z + 9.8, 0.65), (TERRACE_Z + 0.4, 0.56)], trim, (10, 6, 4)[lod])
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

    # Blasted-down right Triumphal Arch pier stump (u = +3.8..+7.6, shattered down to z = TERRACE_Z + 3.2 m!)
    _rbox(mesh, *at(5.6, 1.5), ayaw, 4.0, 5.0, PIAZZA_Z + 9.4, TERRACE_Z + 2.8, scorch)
    _rbox(mesh, *at(6.6, 1.5), ayaw, 2.0, 4.6, TERRACE_Z + 2.6, TERRACE_Z + 5.2, stone)

    # 4. Cascading 1943 Crushed-Limestone Rubble Avalanche pouring down the bombed arch & right stairs!
    rubble_mounds = [
        (*at( 1.5, 2.5), 6.2, 5.2, PIAZZA_Z + 9.4, 5.2, 1),   # arch breach pile at top landing
        (*at( 7.2, 6.2), 6.8, 4.8, PIAZZA_Z + 2.2, 7.6, 2),   # rubble avalanche choking shattered right stairs
        (*at( 2.0, 8.0), 6.4, 4.6, PIAZZA_Z - 1.0, 5.8, 3),   # lower debris apron onto Piazza Costituzione
        (*at( 8.8, 9.0), 5.6, 4.2, PIAZZA_Z - 1.0, 4.4, 4),   # right debris toe
        (*at( 1.5, -3.5), 6.2, 5.0, TERRACE_Z + 0.2, 2.8, 5), # shattered arch blocks on Terrazza Umberto I
    ]
    for rx, ry, rdx, rdy, rz0, rh, sd in rubble_mounds:
        _rubble_mound(mesh, rx, ry, rdx, rdy, rz0, rh, rubble if sd % 2 else stone, lod, seed=sd)


if __name__ == "__main__":
    export("bastione-saint-remy", SIZE, build, grade=(3.04, 45.00))
