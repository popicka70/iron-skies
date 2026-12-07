"""Royal Opera House (Teatru Rjali), Valletta, Malta — mid-1944 bombed ruin (spec 0010).

Edward Middleton Barry's neoclassical Corinthian Royal Opera House (opened 1866,
rebuilt after 1873 fire in 1877; 63 x 34 m footprint on Republic Street / Triq
ir-Repubblika just inside City Gate).

Mid-1944 state:
- Destroyed by a direct hit from Luftwaffe Ju 87 Stuka dive-bombers on the evening of
  7 April 1942 during the Siege of Malta.
- Primary photographic evidence: IWM A8701 (1 May 1942, Public Domain) and V&A Museum
  pre-war elevation (Public Domain). The front portico and auditorium roof collapsed
  into massive heaps of pale golden globigerina-limestone rubble and twisted girders;
  unstable upper walls were partly demolished for public safety along Republic Street,
  leaving the high rusticated stone podium terrace, the arched pedimented side doors,
  broken Corinthian column stumps along the front and flanks, jagged pierced side
  arcade bays, taller shattered rear stage-house walls, and piled uncleared limestone
  rubble filling the roofless shell in mid-1944.

OSM anchor: way/55064405 ('Teatru Rjali', building=ruins, ruins=theatre) in
malta-261204.osm.pbf (2,234.3 m2, oriented envelope 64.362 x 35.743 m, long edge
bearing 133.082 deg: -X NW Republic Street entrance front, +X SE South Street rear
stage house, +Y NE Valletta centre, -Y SW City Gate / Ordnance Street).
Height source: europe-30m-tiles-1944 (H_max = 54.83 m MSL, relief 48.91..54.83 m,
ground_fit = "max_skirt" with rusticated limestone footings to BASE = -10.0 m).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_royal_opera_house_valletta.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material
from masonry import section

SIZE = (64.362, 35.743)
BASE = -10.0  # deep rusticated limestone footings covering the 5.9 m Ordnance St slope


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _column_stump(m, x, y, z0, h, r, stone, trim, lod, *, broken=True):
    """Classical Corinthian pedestal + snapped/standing column shaft."""
    sides = (14, 8, 6)[lod]
    # Square moulded plinth & pedestal (ref opera_va.jpg & IWM A8701)
    _box(m, x - r * 1.45, x + r * 1.45, y - r * 1.45, y + r * 1.45, z0, z0 + 1.85, trim)
    _box(m, x - r * 1.60, x + r * 1.60, y - r * 1.60, y + r * 1.60, z0 + 1.75, z0 + 2.15, trim)
    if h <= 0.2:
        return
    if broken:
        section(m, x, y, [
            (z0 + 2.15, r * 1.15),
            (z0 + 2.45, r),
            (z0 + 2.15 + h * 0.85, r * 0.90),
            (z0 + 2.15 + h, r * 0.72),
        ], stone, sides)
    else:
        # Full standing shaft with surviving Corinthian capital block
        section(m, x, y, [
            (z0 + 2.15, r * 1.15),
            (z0 + 2.50, r),
            (z0 + 2.15 + h - 1.1, r * 0.86),
            (z0 + 2.15 + h - 0.3, r * 1.18),
            (z0 + 2.15 + h, r * 1.24),
        ], stone, sides)


def _jagged_wall_x(m, x0, x1, y_mid, thick, z_base, heights, mat, scorch, lod):
    """Segmented broken masonry wall along X with uneven jagged ruin skyline."""
    n = len(heights) - 1
    dx = (x1 - x0) / n
    ht = thick * 0.5
    for i in range(n):
        xa, xb = x0 + i * dx, x0 + (i + 1) * dx
        za, zb = heights[i], heights[i + 1]
        if max(za, zb) <= z_base + 0.15:
            continue
        verts = [
            (xa, y_mid - ht, z_base), (xb, y_mid - ht, z_base),
            (xb, y_mid - ht, zb),     (xa, y_mid - ht, za),
            (xa, y_mid + ht, z_base), (xb, y_mid + ht, z_base),
            (xb, y_mid + ht, zb),     (xa, y_mid + ht, za),
        ]
        wall_mat = scorch if (i % 4 == 2 and lod < 2) else mat
        m.add(verts, [
            (0, 1, 2, 3),  # -Y outer
            (4, 7, 6, 5),  # +Y inner
            (3, 2, 6, 7),  # jagged top
            (0, 4, 5, 1),  # bottom
            (0, 3, 7, 4),  # -X end
            (1, 5, 6, 2),  # +X end
        ], wall_mat)


def _jagged_wall_y(m, x_mid, thick, y0, y1, z_base, heights, mat, scorch, lod):
    """Segmented broken masonry wall along Y with uneven jagged ruin skyline."""
    n = len(heights) - 1
    dy = (y1 - y0) / n
    ht = thick * 0.5
    for i in range(n):
        ya, yb = y0 + i * dy, y0 + (i + 1) * dy
        za, zb = heights[i], heights[i + 1]
        if max(za, zb) <= z_base + 0.15:
            continue
        verts = [
            (x_mid - ht, ya, z_base), (x_mid - ht, yb, z_base),
            (x_mid - ht, yb, zb),     (x_mid - ht, ya, za),
            (x_mid + ht, ya, z_base), (x_mid + ht, yb, z_base),
            (x_mid + ht, yb, zb),     (x_mid + ht, ya, za),
        ]
        wall_mat = scorch if (i % 3 == 1 and lod < 2) else mat
        m.add(verts, [
            (0, 3, 2, 1),  # -X
            (4, 5, 6, 7),  # +X
            (3, 7, 6, 2),  # jagged top
            (0, 1, 5, 4),  # bottom
            (0, 4, 7, 3),  # -Y
            (1, 2, 6, 5),  # +Y
        ], wall_mat)


def _rubble_mound(m, cx, cy, rx, ry, z0, h, mat, lod, seed=0):
    """Lumpy angle-of-repose crushed-limestone rubble heap."""
    sides = (10, 6, 5)[lod]
    base_ring = []
    mid_ring = []
    for i in range(sides):
        a = math.tau * i / sides + seed * 0.37
        wob = 1.0 + 0.18 * math.sin(3 * a + seed) + 0.11 * math.cos(5 * a - seed)
        base_ring.append((cx + rx * wob * math.cos(a), cy + ry * wob * math.sin(a), z0))
        mid_ring.append((cx + rx * 0.52 * wob * math.cos(a + 0.12),
                         cy + ry * 0.52 * wob * math.sin(a + 0.12),
                         z0 + h * (0.58 + 0.14 * math.sin(2 * a + seed))))
    apex = (cx + rx * 0.08 * math.cos(seed), cy + ry * 0.08 * math.sin(seed), z0 + h)
    start = len(m.verts)
    m.verts.extend([*base_ring, *mid_ring, apex])
    faces = []
    apex_idx = 2 * sides
    for i in range(sides):
        j = (i + 1) % sides
        faces.append((i, j, sides + j, sides + i))
        faces.append((sides + i, sides + j, apex_idx))
    m.add_faces(start, faces, mat)


def build(mesh, lod):
    # Golden Maltese globigerina limestone calibrated in linear RGB for noon Mediterranean sun
    stone = material("Globigerina limestone ruin", (0.41, 0.30, 0.16), 0.89)
    stone_dark = material("Rusticated podium limestone", (0.27, 0.20, 0.11), 0.93)
    trim = material("Carved column and cornice stone", (0.49, 0.37, 0.21), 0.85)
    rubble = material("Crushed pale limestone rubble", (0.45, 0.35, 0.21), 0.96)
    scorch = material("Bomb-scorched limestone", (0.14, 0.12, 0.10), 0.96)
    iron = material("Twisted roof girders", (0.14, 0.12, 0.11), 0.72, 0.45)
    void = material("Dark shattered opening", (0.055, 0.050, 0.045), 0.96, double_sided=True)

    # 1. Full rusticated limestone podium terrace matching way/55064405 (64.36 x 35.74 m)
    # Podium terrace top at z = +2.4 m above the 54.83 m Republic St datum (steps lead up from -X).
    _box(mesh, -32.10, 32.10, -17.75, 17.75, BASE, 0.0, stone_dark)
    _box(mesh, -32.10, 32.10, -17.75, 17.75, 0.0, 2.4, stone_dark)
    # Recessed ruined interior floor pit (open shell floor at z = 1.6 m inside perimeter)
    # Instead of boolean-cutting the podium, build perimeter plinth walls up to z = 2.8 m
    # around the central auditorium & stage depression.
    _box(mesh, -32.10, -22.5, -17.75, 17.75, 2.4, 2.9, trim)   # NW front portico terrace
    _box(mesh, -22.5, 32.10, -17.75, -13.8, 2.4, 3.0, trim)    # SW Ordnance St colonnade plinth
    _box(mesh, -22.5, 32.10,  13.8,  17.75, 2.4, 3.0, trim)    # NE Valletta colonnade plinth
    _box(mesh,  24.0, 32.10, -14.0,  14.0,  2.4, 3.2, trim)    # SE South St rear terrace

    # Front ceremonial steps descending to Republic Street (-X) & distinctive arched side portals
    # (visible in both V&A pre-war photo and 1 May 1942 IWM A8701!)
    if lod < 2:
        for s in range(4):
            _box(mesh, -32.10 + s * 0.7, -29.0, -12.0, 12.0, 0.0 + s * 0.6, 0.6 + s * 0.6, trim)
        # Signature pedimented side door pavilion at SW-NW corner (clearly intact in IWM A8701!)
        for sy in (-17.75, 17.75):
            sgn = -1.0 if sy < 0 else 1.0
            _box(mesh, -25.8, -21.2, sy - 0.9, sy + 0.9, -1.5, 3.8, stone)
            _box(mesh, -24.7, -22.3, sy + sgn * 0.5, sy + sgn * 0.95, -0.5, 2.7, void)
            # Small triangular door pediment
            _box(mesh, -26.0, -21.0, sy - 1.0, sy + 1.0, 3.8, 4.4, trim)

    # 2. Front Portico (-X = -30.0..-23.0): devastated in 7 April 1942 direct hit (IWM A8701)
    # Six front hexastyle Corinthian column stations + corner paired piers: most snapped to
    # jagged stumps (1.5-5.5 m), two outer corner piers surviving taller (7.5-9.5 m).
    front_cols = [
        (-29.8, -14.2, 6.2, True),
        (-29.8, -10.2, 3.4, True),
        (-29.8,  -5.4, 1.8, True),
        (-29.8,  -1.6, 0.4, True),
        (-29.8,   2.2, 2.8, True),
        (-29.8,   6.0, 4.5, True),
        (-29.8,  10.4, 7.2, True),
        (-29.8,  14.2, 8.6, True),
    ]
    for cx, cy, ch, brk in front_cols:
        _column_stump(mesh, cx, cy, 2.9, ch, 0.68, stone, trim, lod, broken=brk)

    # Corner podium piers & broken vestibule wall stubs behind front portico (x = -23.5)
    _jagged_wall_y(mesh, -23.0, 1.8, -15.5, -5.2, 2.6, [10.4, 9.2, 6.4, 4.2, 2.9], stone, scorch, lod)
    _jagged_wall_y(mesh, -23.0, 1.8,   6.5, 15.5, 2.6, [3.2, 5.8, 8.6, 11.2, 10.6], stone, scorch, lod)

    # 3. Long Flank Colonnades & Shattered Auditorium Side Walls (y = ±15.8 m, x = -22..+29 m)
    # Per pre-war V&A photo & IWM A8701: 11 flanking bays with engaged Corinthian columns and
    # arched windows; mid-auditorium collapsed low (4-7 m), rising toward the taller rear flytower!
    sw_heights = [10.8, 9.5, 6.2, 4.5, 5.4, 8.2, 6.8, 5.1, 7.6, 11.4, 13.8, 15.2, 14.0]
    ne_heights = [11.2, 8.4, 5.8, 4.2, 6.5, 9.4, 10.8, 8.1, 6.4, 9.8, 12.6, 15.8, 14.6]
    _jagged_wall_x(mesh, -22.5, 30.8, -14.8, 1.7, 2.6, sw_heights, stone, scorch, lod)
    _jagged_wall_x(mesh, -22.5, 30.8,  14.8, 1.7, 2.6, ne_heights, stone, scorch, lod)

    # Helper to sample piecewise-linear jagged wall height at any x so windows never poke above the ruin!
    def wall_h_at(x, heights):
        t = max(0.0, min(1.0, (x - (-22.5)) / (30.8 - (-22.5))))
        pos = t * (len(heights) - 1)
        idx = min(len(heights) - 2, int(pos))
        frac = pos - idx
        return heights[idx] * (1.0 - frac) + heights[idx + 1] * frac

    # Row of surviving / broken outer Corinthian flank columns along y = ±16.4 m (IWM A8701)
    flank_xs = [-20.0, -15.2, -10.4, -5.6, -0.8, 4.0, 8.8, 13.6, 18.4, 23.2, 28.0]
    sw_col_h = [7.4, 6.2, 3.8, 2.1, 3.2, 5.4, 4.1, 2.6, 4.8, 7.8, 9.2]
    ne_col_h = [8.2, 5.6, 3.2, 1.9, 4.4, 6.8, 7.4, 5.2, 3.9, 6.9, 9.0]
    for fx, h_sw, h_ne in zip(flank_xs, sw_col_h, ne_col_h):
        _column_stump(mesh, fx, -16.4, 2.8, h_sw, 0.56, stone, trim, lod, broken=(h_sw < 8.8))
        _column_stump(mesh, fx,  16.4, 2.8, h_ne, 0.56, stone, trim, lod, broken=(h_ne < 8.8))
        if lod == 0:
            # Dark recessed window openings strictly clamped inside surviving wall height
            w_sw = min(wall_h_at(fx + 1.3, sw_heights), wall_h_at(fx + 3.5, sw_heights)) - 1.1
            if w_sw > 5.8:
                _box(mesh, fx + 1.4, fx + 3.4, -15.75, -13.85, 3.6, min(w_sw, 8.0), void)
            w_ne = min(wall_h_at(fx + 1.3, ne_heights), wall_h_at(fx + 3.5, ne_heights)) - 1.1
            if w_ne > 5.8:
                _box(mesh, fx + 1.4, fx + 3.4,  13.85,  15.75, 3.6, min(w_ne, 8.0), void)

    # 4. Shattered Rear Stage-House / Flytower Walls (+X = +16..+31 m)
    # Taller jagged rear masonry rising to ~17.5 m (partly survived the 7 April 1942 raid)
    rear_heights = [14.0, 15.8, 17.6, 16.2, 11.4, 9.2, 13.5, 16.8, 17.2, 14.6]
    _jagged_wall_y(mesh, 30.8, 1.9, -15.6, 15.6, 2.6, rear_heights, stone, scorch, lod)
    # Broken proscenium arch piers inside at x = +12.5 m (iconic jagged frame inside the ruin)
    _jagged_wall_y(mesh, 12.5, 1.8, -14.2, -5.8, 2.4, [11.6, 13.4, 12.2, 8.4], stone, scorch, lod)
    _jagged_wall_y(mesh, 12.5, 1.8,   5.8, 14.2, 2.4, [7.8, 12.5, 14.0, 12.0], stone, scorch, lod)

    # 5. Massive Unclear Limestone Rubble Piles & Fallen Column Drums (ref IWM A8701!)
    # Mounds spilling across the open auditorium cavity and out onto the shattered portico terrace
    mounds = [
        (-24.5,  -4.0, 7.5, 7.0, 2.6, 4.2, 1),
        (-16.0,   3.5, 9.0, 8.0, 2.4, 5.1, 2),
        ( -6.5,  -5.5, 9.5, 8.5, 2.4, 5.8, 3),
        (  3.5,   4.0, 8.5, 8.0, 2.4, 5.4, 4),
        ( -2.0,   1.0, 7.0, 6.5, 2.4, 4.6, 5),
        ( 19.5,  -3.0, 8.0, 7.5, 2.4, 5.5, 6),
        ( 22.0,   5.5, 7.5, 6.5, 2.4, 4.9, 7),
        (-28.0,   8.0, 5.0, 4.5, 2.7, 2.6, 8),
    ]
    for mx, my, rx, ry, z0, mh, sd in mounds:
        _rubble_mound(mesh, mx, my, rx, ry, z0, mh, rubble if sd % 3 else stone, lod, seed=sd)

    # Tumbled stone ashlar blocks, snapped column drums & twisted roof-truss iron girders (LOD0/1)
    if lod < 2:
        girders = [
            ((-14.0, -13.5, 7.2), (-2.0, -3.5, 6.4)),
            ((-11.0,  13.5, 7.6), ( 1.0,  4.0, 6.2)),
            ((  6.0, -13.5, 8.0), (14.0, -4.5, 5.2)),
            (( 18.0,  13.5, 11.2), (25.0,  3.5, 6.6)),
            (( 29.5,  -7.0, 12.8), (19.0, -2.0, 6.8)),
        ]
        for a, b in girders:
            mesh.beam(a, b, 0.38, iron, depth=0.46, sides=4)
        if lod == 0:
            # Scattered fallen limestone drums & blocks across the rubble heaps
            drums = [
                (-26.0, -7.2, 4.4, 0.55, 2.4, 0.4),
                (-21.0,  0.5, 5.8, 0.58, 2.2, 1.1),
                (-12.5, -9.0, 5.2, 0.52, 2.6, 2.0),
                ( -4.0,  8.5, 5.4, 0.56, 2.1, 0.8),
                (  7.5, -2.5, 5.9, 0.54, 2.5, 1.5),
                ( 16.5,  7.2, 6.2, 0.58, 2.3, 2.4),
            ]
            for dx, dy, dz, r, ln, ang in drums:
                ca, sa = math.cos(ang), math.sin(ang)
                mesh.beam((dx - ca * ln * 0.5, dy - sa * ln * 0.5, dz),
                          (dx + ca * ln * 0.5, dy + sa * ln * 0.5, dz + 0.35),
                          r * 2.0, trim, sides=8)


if __name__ == "__main__":
    export("royal-opera-house-valletta", SIZE, build, grade=(-31.68, 16.94))
