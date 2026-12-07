"""Abbey of Monte Cassino — mid-1944 RUINED state (spec 0010, italy-central-south-1944).

Founded 529 AD by St Benedict atop the 516 m rocky summit of Monte Cassino
overlooking Cassino and the Liri Valley; rebuilt in the 16th-18th centuries as
a massive fortified courtyard monastery (218 x 136 m) around the Bramante,
Benefattori and Entrance cloisters and the Baroque Basilica.

Mid-1944 state (DESTROYED 15 February 1944, captured 18 May 1944):
- Bombed into a colossal limestone ruin by Allied heavy and medium bombers on
  15 February 1944, then shelled and fought over until Polish II Corps took the
  summit on 18 May 1944. Modeled strictly in its mid-1944 ruined state, NOT the
  post-war 1948-64 reconstruction.
- Verified from cited 1944-45 Public Domain photographs (IWM NA15141 of 19 May
  1944, IWM C4363 oblique aerial, IWM TR1799 May 1944 colour, NAC 24-578-1 from
  the Polish War Cemetery):
  * The four-storey SW bastion corner block (Torre di San Benedetto / west
    entrance corner, -X/-Y) still stood ~25-27 m above the courtyard on its
    massive battered limestone scarp, completely roofless with jagged upper
    parapets and 3-4 rows of blown-out dark stone-framed windows on both the
    south and west facades.
  * The long south retaining wall carried a shattered SE arched loggia wall
    (five semicircular dark open arches visible in NA15141).
  * The Baroque Basilica (way/169463073, +X east-northeast wing) lost its dome
    and roof completely, leaving jagged broken perimeter walls, heaped pale
    limestone rubble, and two prominent standing crossing/apse piers (C4363).
  * The north/west monastery wings and inner cloisters (Bramante, Benefattori,
    Entrance) collapsed into jagged roofless stone shells and massive pale
    limestone rubble mounds.

Terrain height source note:
- Runtime europe-1944 places the 50 m Apennines mountain patches (apennines-
  north-1944 / apennines-south-1944) ON TOP of europe-30m-tiles-1944. Across
  the 218 x 136 m perimeter, apennines-south-1944 spans 470.43..520.04 m MSL
  (49.61 m relief; 27 m lower at the SE bluff than europe-30m-tiles-1944).
- Uses ``ground_fit = "max_skirt"`` (seating z=0 at the 520.0 m summit) and
  deep battered retaining walls to BASE = -54.0 m so the fortress scarp meets
  the steep cliff with zero floating or burial.

OSM anchor: relation/1148151 in pinned centro-261204.osm.pbf (21,505.1 m2,
oriented envelope 217.718 x 136.410 m, heading 58.8636 deg: +X ENE toward the
shattered Basilica & eastern bastion, -X WSW toward the standing SW corner
bastion, +Y NNW toward the Polish Cemetery ridge, -Y SSE overlooking Cassino
and the Liri Valley).

Run:
  flock /tmp/iron-skies-blender.lock blender -b --threads 6 --python-exit-code 1 \
      --python tools/blender/landmarks/build_monte_cassino_abbey.py
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (217.718, 136.410)
BASE = -54.0  # Deep cliff retaining walls for 49.6 m apennines-south-1944 summit relief

# Exact outer perimeter from relation/1148151 in local mesh metres (+X ENE 58.86 deg, +Y NNW)
OUTER_RING = [
    (-100.84, 68.20), (-102.31, 31.22), (-106.21, 31.17), (-107.38, 3.43),
    (-104.50, 2.83), (-108.86, -59.74), (-99.76, -64.01), (-100.93, -61.52),
    (-71.21, -68.21), (-67.00, -46.61), (-59.00, -46.45), (-51.86, -46.30),
    (73.75, -43.67), (108.86, 36.38), (46.37, 56.28), (-0.34, 55.18),
    (-0.29, 68.20), (-37.98, 67.42), (-38.48, 60.91), (-42.54, 60.58),
    (-41.78, 67.29),
]


def _box(m, x0, x1, y0, y1, z0, z1, mat):
    m.block(0.5 * (x0 + x1), 0.5 * (y0 + y1), z0, x1 - x0, y1 - y0, z1 - z0, mat)


def _poly_prism(m, pts, z0, z1, mat):
    m.prism([(x, y, z0) for x, y in pts], [(x, y, z1) for x, y in pts], mat)


def _jagged_wall(m, x0, y0, x1, y1, thickness, z_base, heights, mat):
    """Segmented broken masonry wall along (x0,y0)->(x1,y1) with varying jagged crest heights."""
    dx, dy = x1 - x0, y1 - y0
    length = max(1e-6, math.hypot(dx, dy))
    nx, ny = -dy / length * (thickness * 0.5), dx / length * (thickness * 0.5)
    n = len(heights) - 1
    for i in range(n):
        t0, t1 = i / n, (i + 1) / n
        ax, ay = x0 + dx * t0, y0 + dy * t0
        bx, by = x0 + dx * t1, y0 + dy * t1
        h0, h1 = heights[i], heights[i + 1]
        if h0 <= z_base + 0.05 and h1 <= z_base + 0.05:
            continue
        lo = [
            (ax - nx, ay - ny, z_base), (bx - nx, by - ny, z_base),
            (bx + nx, by + ny, z_base), (ax + nx, ay + ny, z_base),
        ]
        hi = [
            (ax - nx, ay - ny, max(z_base + 0.1, h0)),
            (bx - nx, by - ny, max(z_base + 0.1, h1)),
            (bx + nx, by + ny, max(z_base + 0.1, h1)),
            (ax + nx, ay + ny, max(z_base + 0.1, h0)),
        ]
        m.prism(lo, hi, mat)


def _rubble_mound(m, cx, cy, rx, ry, z0, h, mat, segs=8, seed=0.0):
    """Irregular faceted limestone rubble heap."""
    ring0, ring1 = [], []
    for i in range(segs):
        a = math.tau * i / segs + seed
        wob = 0.85 + 0.25 * abs(math.sin(a * 2.1 + seed * 3.7))
        ring0.append((cx + rx * wob * math.cos(a), cy + ry * wob * math.sin(a), z0))
        ring1.append((
            cx + rx * 0.44 * wob * math.cos(a + 0.22),
            cy + ry * 0.44 * wob * math.sin(a + 0.22),
            z0 + h * (0.66 + 0.30 * math.cos(i * 1.9 + seed)),
        ))
    apex = (cx + rx * 0.08 * math.cos(seed), cy + ry * 0.08 * math.sin(seed), z0 + h)
    start = len(m.verts)
    m.verts.extend(ring0)
    m.verts.extend(ring1)
    m.verts.append(apex)
    ai = 2 * segs
    faces = []
    for i in range(segs):
        j = (i + 1) % segs
        faces.append((i, j, segs + j, segs + i))
        faces.append((segs + i, segs + j, ai))
    m.add_faces(start, faces, mat)


def _wall_crest_at(heights, t):
    """Interpolate crest height along a jagged wall at parameter t in [0, 1]."""
    n = len(heights) - 1
    pos = max(0.0, min(float(n), t * n))
    i = min(n - 1, int(pos))
    f = pos - i
    return heights[i] * (1.0 - f) + heights[i + 1] * f


def _window_grid(m, x0, y0, x1, y1, wall_thick, out_nx, out_ny, zs, count,
                 w_win, h_win, crest_heights, void_mat, trim_mat, lod):
    """Blown-out dark rectangular windows flush on the EXTERIOR face of a wall.
    Automatically skips any window that would poke above the broken wall crest."""
    if lod == 2:
        return
    dx, dy = x1 - x0, y1 - y0
    length = max(1e-6, math.hypot(dx, dy))
    ux, uy = dx / length, dy / length
    # Exterior face offset = half wall thickness along outward normal
    off = wall_thick * 0.5
    step = 1 if lod == 0 else 2
    for z_bot in zs:
        for i in range(0, count, step):
            t = (i + 0.5) / count
            if z_bot + h_win + 0.7 > _wall_crest_at(crest_heights, t):
                continue
            cx = x0 + dx * t + out_nx * off
            cy = y0 + dy * t + out_ny * off
            hw = w_win * 0.5
            pts = [
                (cx - ux * hw - out_nx * 0.05, cy - uy * hw - out_ny * 0.05),
                (cx + ux * hw - out_nx * 0.05, cy + uy * hw - out_ny * 0.05),
                (cx + ux * hw + out_nx * 0.24, cy + uy * hw + out_ny * 0.24),
                (cx - ux * hw + out_nx * 0.24, cy - uy * hw + out_ny * 0.24),
            ]
            _poly_prism(m, pts, z_bot, z_bot + h_win, void_mat)
            if lod == 0:
                tw = hw + 0.28
                tpts = [
                    (cx - ux * tw - out_nx * 0.02, cy - uy * tw - out_ny * 0.02),
                    (cx + ux * tw - out_nx * 0.02, cy + uy * tw - out_ny * 0.02),
                    (cx + ux * tw + out_nx * 0.16, cy + uy * tw + out_ny * 0.16),
                    (cx - ux * tw + out_nx * 0.16, cy - uy * tw + out_ny * 0.16),
                ]
                _poly_prism(m, tpts, z_bot - 0.24, z_bot + 0.04, trim_mat)
                _poly_prism(m, tpts, z_bot + h_win - 0.04, z_bot + h_win + 0.28, trim_mat)


def _arched_loggia_wall(m, x0, y0, x1, y1, z_bot, z_top, thick, n_arches,
                        wall_mat, void_mat, lod):
    """Ruined SE monastery loggia wall with semicircular dark arches (NA15141.jpg)."""
    dx, dy = x1 - x0, y1 - y0
    length = max(1e-6, math.hypot(dx, dy))
    ux, uy = dx / length, dy / length
    bay = length / n_arches
    z_sill = z_bot + 2.4
    z_spring = z_sill + 3.4
    arch_r = bay * 0.30
    z_crown = z_spring + arch_r

    # Solid sill below arches
    _jagged_wall(m, x0, y0, x1, y1, thick, z_bot, [z_sill, z_sill], wall_mat)

    # Full-height masonry piers between the semicircular arches
    for i in range(n_arches + 1):
        t = i / n_arches
        px, py = x0 + dx * t, y0 + dy * t
        pw = bay * 0.34 if 0 < i < n_arches else bay * 0.22
        _jagged_wall(m, px - ux * pw * 0.5, py - uy * pw * 0.5,
                     px + ux * pw * 0.5, py + uy * pw * 0.5,
                     thick, z_sill, [z_crown + 0.4, z_crown + 0.4], wall_mat)

    # Recessed dark arch openings + curved haunch wedges so each opening reads arched!
    for i in range(n_arches):
        t = (i + 0.5) / n_arches
        ax, ay = x0 + dx * t, y0 + dy * t
        if lod < 2:
            aw = bay * 0.68
            _jagged_wall(m, ax - ux * aw * 0.5, ay - uy * aw * 0.5,
                         ax + ux * aw * 0.5, ay + uy * aw * 0.5,
                         thick * 0.35, z_sill, [z_crown + 0.1, z_crown + 0.1], void_mat)
        # Stepped haunches framing the round arch head
        if lod < 2:
            for side in (-1.0, 1.0):
                for frac_x, frac_z in ((0.30, 0.42), (0.20, 0.78)):
                    cx_h = ax + ux * side * (arch_r * (1.0 - frac_x * 0.5))
                    cy_h = ay + uy * side * (arch_r * (1.0 - frac_x * 0.5))
                    hw = arch_r * frac_x * 0.65
                    z_lo = z_spring + arch_r * frac_z
                    _jagged_wall(m, cx_h - ux * hw, cy_h - uy * hw,
                                 cx_h + ux * hw, cy_h + uy * hw,
                                 thick, z_lo, [z_crown + 0.4, z_crown + 0.4], wall_mat)

    # Jagged broken spandrel wall above the arch crowns
    crests = [
        z_top - 1.8, z_top + 0.6, z_top - 0.5, z_top + 1.4,
        z_top - 0.8, z_top + 0.4, z_top - 2.6,
    ]
    _jagged_wall(m, x0, y0, x1, y1, thick, z_crown + 0.2, crests, wall_mat)


def build(m, lod):
    # Calibrated from IWM TR1799 (May 1944 Kodachrome) & NA15141/C4363 tonal contrast,
    # toned for noon-sun in-game lighting: warm-grey weathered Apennine limestone,
    # darker battered scarp masonry, paler crushed-limestone rubble heaps, dark earth base.
    stone = material("Monte Cassino weathered limestone", (0.34, 0.30, 0.23), 0.92)
    stone_warm = material("Weathered bastion ashlar", (0.29, 0.25, 0.19), 0.93)
    scarp = material("Battered cliff retaining stone", (0.27, 0.24, 0.19), 0.96)
    trim = material("Limestone window surround", (0.40, 0.36, 0.29), 0.88)
    rubble_pale = material("Crushed limestone rubble", (0.37, 0.33, 0.26), 0.97)
    rubble_mid = material("Shattered masonry debris", (0.26, 0.23, 0.18), 0.97)
    earth = material("Scorched summit earth and footings", (0.21, 0.19, 0.16), 0.98)
    void = material("Blown-out window and vault shadow", (0.038, 0.036, 0.034), 0.98, double_sided=True)
    timber = material("Charred broken roof timbers", (0.14, 0.10, 0.07), 0.96)

    # ------------------------------------------------------------------
    # 1. MASSIVE BATTERED CLIFF RETAINING BASE & FOOTINGS
    #    Flared slightly outside OUTER_RING below z = 0 (true battered limestone
    #    cliff retaining scarp) so it cleanly encloses max_skirt's vertical
    #    earth curtain with zero Z-fighting and warm rock-cut masonry walls.
    # ------------------------------------------------------------------
    scarp_bot = [(x * 1.032, y * 1.032, BASE) for x, y in OUTER_RING]
    scarp_top = [(x * 1.010, y * 1.010, 0.2) for x, y in OUTER_RING]
    m.prism(scarp_bot, scarp_top, scarp)
    # Dark interior rubble floor on exact OUTER_RING above z = 0
    _poly_prism(m, OUTER_RING, 0.1, 1.0, earth)

    # ------------------------------------------------------------------
    # 2. STANDING 4-STOREY SW CORNER BASTION BLOCK (Torre di San Benedetto /
    #    West-Southwest monastery corner, x = -108.8..-67.0, y = -68.2..-18.0)
    #    Iconic silhouette in NA15141.jpg (left), C4363.jpg (right), NAC_24-578-1.jpg:
    #    Solid battered lower scarp to z = 10.5 m, then 3 full roofless storeys
    #    of dark stone-framed square windows up to jagged parapet at 25-27.5 m!
    # ------------------------------------------------------------------
    sw_pts = [
        (-108.6, -59.5), (-99.8, -63.8), (-71.4, -67.8),
        (-67.2, -46.5), (-67.2, -18.0), (-106.0, -18.0),
    ]
    _poly_prism(m, sw_pts, 0.0, 10.5, scarp)
    # Bold projecting limestone string course at top of battered scarp (NA15141!)
    _jagged_wall(m, -108.6, -59.6, -71.3, -67.9, 2.8, 10.0, [10.9, 10.9], trim)
    _jagged_wall(m, -108.6, -59.6, -105.6, -18.0, 2.8, 10.0, [10.9, 10.9], trim)
    _jagged_wall(m, -71.3, -67.9, -67.2, -46.4, 2.8, 10.0, [10.9, 10.9], trim)

    # Roofless standing upper walls of the SW corner bastion (z = 10.5..27.5 m)
    sw_south_h = [27.4, 26.8, 25.0, 26.0, 24.4, 23.6]
    _jagged_wall(m, -108.0, -59.0, -71.8, -67.2, 2.4, 10.5, sw_south_h, stone_warm)
    sw_east_h = [23.6, 24.5, 20.5, 13.5]
    _jagged_wall(m, -71.8, -67.2, -67.4, -46.4, 2.4, 10.5, sw_east_h, stone_warm)
    sw_west_h = [27.4, 25.2, 22.8, 24.6, 23.8, 19.5]
    _jagged_wall(m, -108.0, -59.0, -105.8, -18.0, 2.4, 10.5, sw_west_h, stone_warm)
    # Interior north cross-wall & collapsed floor partition inside SW bastion
    _jagged_wall(m, -105.8, -18.0, -67.4, -18.0, 2.0, 9.5,
                 [19.5, 16.5, 12.8, 16.2, 11.5], stone)
    _jagged_wall(m, -88.0, -63.0, -88.0, -19.0, 1.8, 9.5,
                 [19.0, 14.5, 17.2, 11.5], rubble_mid)

    # 3 distinct rows of dark stone-framed windows on BOTH outer faces of the SW bastion!
    # South face (-108.0,-59.0 -> -71.8,-67.2): tangent=(+0.975, -0.221), outward normal=(-0.221, -0.975)
    _window_grid(m, -105.5, -59.6, -74.5, -66.6, 2.4, -0.221, -0.975,
                 [12.2, 16.2, 20.2], 7, 1.8, 2.4, sw_south_h, void, trim, lod)
    # Lower scarp basement windows on south face (NA15141!)
    _window_grid(m, -104.5, -59.8, -75.5, -66.4, 2.4, -0.221, -0.975,
                 [6.4], 5, 1.5, 2.0, [10.5, 10.5], void, trim, lod)
    # West face (-108.0,-59.0 -> -105.8,-18.0): tangent=(+0.054, +0.999), outward normal=(-0.999, +0.054)
    _window_grid(m, -107.8, -55.5, -106.0, -21.5, 2.4, -0.999, 0.054,
                 [12.2, 16.2, 20.2], 8, 1.8, 2.4, sw_west_h, void, trim, lod)
    _window_grid(m, -107.8, -55.5, -106.0, -21.5, 2.4, -0.999, 0.054,
                 [6.4], 5, 1.5, 2.0, [10.5, 10.5], void, trim, lod)
    # East flank windows on projecting SW bastion
    _window_grid(m, -71.4, -65.0, -68.2, -49.0, 2.4, 0.98, -0.20,
                 [12.2, 16.2], 3, 1.7, 2.3, sw_east_h, void, trim, lod)

    # ------------------------------------------------------------------
    # 3. WEST & NORTHWEST MONASTERY RANGES (grounded solidly from z = 0.5 m!)
    #    No floating gaps! Matches C4363.jpg & NAC_24-578-1.jpg.
    # ------------------------------------------------------------------
    # West wall continuing north from SW bastion (-105.8,-18.0 -> -104.5,+2.8 -> -102.3,+31.2 -> -100.8,+67.8)
    w_mid_h = [19.2, 16.0, 12.2, 14.8, 11.6]
    _jagged_wall(m, -105.8, -18.0, -104.5, 2.8, 2.4, 0.5, w_mid_h, stone_warm)
    _window_grid(m, -105.6, -15.0, -104.7, 0.0, 2.4, -0.998, 0.06,
                 [6.2, 10.0], 3, 1.7, 2.2, w_mid_h, void, trim, lod)

    w_nw1_h = [12.0, 9.8, 6.2, 10.8, 13.6]
    _jagged_wall(m, -106.5, 3.4, -102.3, 31.2, 2.2, 0.5, w_nw1_h, stone)
    w_nw2_h = [13.6, 15.2, 11.4, 6.8, 10.4, 12.4]
    _jagged_wall(m, -102.3, 31.2, -100.8, 67.8, 2.2, 0.5, w_nw2_h, stone)
    _window_grid(m, -102.1, 34.0, -101.0, 64.0, 2.2, -0.999, 0.04,
                 [4.8, 8.6], 5, 1.6, 2.1, w_nw2_h, void, trim, lod)

    # North wall (-100.8,+67.8 -> -42.0,+67.2 -> -0.3,+68.0 -> +46.4,+56.0)
    # Irregular bombed breaches down to rubble height (C4363.jpg)
    _jagged_wall(m, -100.8, 67.8, -42.0, 67.2, 2.2, 0.5,
                 [12.4, 9.6, 4.2, 8.8, 13.0, 7.2, 3.8, 10.6], stone)
    _jagged_wall(m, -38.0, 67.2, -0.3, 68.0, 2.2, 0.5,
                 [9.8, 12.8, 6.5, 3.6, 9.2, 11.8], stone)
    _jagged_wall(m, -0.3, 55.2, 46.4, 56.2, 2.2, 0.5,
                 [11.4, 7.8, 3.8, 10.2, 13.8, 8.4], stone)

    # Shattered cloister division walls (Chiostro d'Ingresso, Bramante, Benefattori)
    _jagged_wall(m, -86.5, -2.2, -62.0, -2.0, 1.6, 0.5, [8.2, 4.5, 6.8, 3.4], rubble_mid)
    _jagged_wall(m, -61.8, -26.5, -61.8, 53.5, 1.8, 0.5,
                 [11.2, 5.8, 9.2, 3.8, 7.8, 10.8, 6.4], stone)
    _jagged_wall(m, -44.0, 4.0, -44.0, 54.0, 1.8, 0.5,
                 [7.2, 10.8, 4.2, 8.5, 5.4], stone)
    _jagged_wall(m, -31.0, 4.0, -31.0, 52.0, 1.8, 0.5,
                 [10.2, 5.4, 3.6, 8.8, 12.0], stone)
    _jagged_wall(m, -1.2, 4.0, -1.2, 55.0, 2.0, 0.5,
                 [12.0, 7.6, 13.4, 8.2, 4.8, 11.0], stone)
    _jagged_wall(m, -91.0, 24.0, -1.5, 25.4, 1.6, 0.5,
                 [8.8, 4.8, 3.4, 7.2, 9.8, 5.0, 7.8, 11.0], stone)
    _jagged_wall(m, -91.0, 3.6, -1.0, 4.4, 1.6, 0.5,
                 [9.6, 6.8, 4.0, 6.2, 9.4, 4.4, 8.0], stone)

    # ------------------------------------------------------------------
    # 4. SOUTH CURTAIN WALL & SHATTERED SE ARCHED LOGGIA WING (NA15141.jpg!)
    # ------------------------------------------------------------------
    # Lower battered south scarp wall (continuous cliff bastion, z = 0..10.5 m)
    _jagged_wall(m, -67.0, -46.5, 73.7, -43.7, 2.6, 0.0,
                 [12.4, 11.4, 9.4, 7.4, 6.6, 7.8, 8.8, 8.4], scarp)
    # Shattered SE arched wing with FIVE round-headed dark arches (NA15141.jpg right!)
    _arched_loggia_wall(m, 14.0, -44.8, 66.0, -43.8, 7.0, 17.6, 2.2, 5, stone, void, lod)
    # Inner south corridor ruined wall
    _jagged_wall(m, -58.0, -30.5, 64.0, -30.0, 1.8, 0.5,
                 [10.2, 6.4, 4.0, 6.2, 9.0, 13.4, 10.6, 14.0, 7.8], stone)
    _jagged_wall(m, 3.8, -45.0, 3.8, -11.5, 1.8, 0.5, [10.6, 7.0, 9.2, 4.8], stone)
    _jagged_wall(m, 38.5, -44.2, 38.5, -11.5, 1.8, 0.5, [13.8, 9.6, 7.4, 11.2], stone)

    # ------------------------------------------------------------------
    # 5. SHATTERED BASILICA CATTEDRALE (exact way/169463073: x=+5.7..+77.3,
    #    y=-0.1..+43.3) — DOME & ROOF COMPLETELY DESTROYED (15 Feb 1944)!
    #    Features jagged nave/transept/apse walls + TWO TALL STANDING PIERS
    #    (24-25 m jagged masonry shards prominent in C4363.jpg & NA15141.jpg!)
    # ------------------------------------------------------------------
    _jagged_wall(m, 6.0, 0.0, 6.0, 31.0, 2.4, 0.5,
                 [13.8, 17.4, 11.8, 8.2, 15.2, 10.4], stone)
    _jagged_wall(m, 6.0, 0.0, 65.0, 1.1, 2.4, 0.5,
                 [13.4, 9.4, 14.2, 7.4, 11.6, 15.8, 9.6], stone)
    _jagged_wall(m, 6.0, 31.0, 35.0, 31.6, 2.4, 0.5,
                 [10.4, 6.8, 9.8, 13.6], stone)
    _jagged_wall(m, 35.0, 31.6, 34.7, 42.9, 2.4, 0.5, [13.6, 16.0, 10.8], stone)
    _jagged_wall(m, 34.7, 42.9, 54.3, 43.3, 2.4, 0.5, [10.8, 14.8, 9.2, 12.8], stone)
    _jagged_wall(m, 54.3, 43.3, 54.6, 31.2, 2.4, 0.5, [12.8, 16.6, 11.4], stone)
    _jagged_wall(m, 54.6, 31.2, 77.0, 31.6, 2.4, 0.5, [11.4, 15.0, 10.2], stone)
    _jagged_wall(m, 74.6, 1.3, 77.0, 31.6, 2.4, 0.5,
                 [10.6, 14.4, 18.0, 12.2, 9.8], stone)

    # TWO TALL STANDING BASILICA CROSSING PIERS (C4363.jpg left & NA15141.jpg far right!)
    _jagged_wall(m, 41.5, 7.2, 46.0, 7.2, 3.8, 0.5, [24.8, 22.4], stone_warm)
    _box(m, 41.0, 46.4, 5.0, 9.4, 15.2, 16.2, trim)  # broken Baroque cornice collar
    _jagged_wall(m, 42.0, 22.8, 46.2, 22.8, 3.8, 0.5, [23.2, 20.6], stone_warm)
    _box(m, 41.6, 46.6, 20.6, 25.0, 15.2, 16.2, trim)
    # Broken east apse triumphal pier stubs
    _jagged_wall(m, 62.0, 9.0, 65.2, 9.0, 3.2, 0.5, [18.8, 16.0], stone)
    _jagged_wall(m, 62.0, 21.5, 65.2, 21.5, 3.2, 0.5, [17.4, 14.6], stone)

    # ------------------------------------------------------------------
    # 6. EASTERN ANGLED FORTRESS BASTION WALL
    # ------------------------------------------------------------------
    _jagged_wall(m, 73.7, -43.6, 108.6, 36.2, 2.6, 0.0,
                 [8.8, 10.8, 7.8, 5.8, 8.6, 11.4, 9.6, 7.4], scarp)
    _jagged_wall(m, 108.6, 36.2, 46.4, 56.2, 2.6, 0.0,
                 [7.4, 10.2, 6.8, 9.2, 11.0, 8.6], scarp)

    # ------------------------------------------------------------------
    # 7. MASSIVE CRUSHED LIMESTONE RUBBLE FIELDS (C4363.jpg & TR1799.jpg!)
    # ------------------------------------------------------------------
    mounds = [
        # Collapsed Basilica dome & nave rubble (huge pale heaps up to 12.2 m!)
        (24.0, 15.5, 20.0, 14.0, 10.6, rubble_pale, 0.4),
        (46.0, 15.5, 18.0, 14.5, 12.2, rubble_pale, 1.3),
        (64.0, 15.0, 14.0, 12.0, 9.6, rubble_mid, 2.2),
        (44.0, 34.0, 12.0, 9.5, 8.6, rubble_pale, 3.1),
        # Chiostro dei Benefattori & central cloister ruins
        (-16.0, 15.0, 18.0, 14.0, 7.8, rubble_pale, 0.9),
        (-18.0, 44.0, 17.0, 12.0, 9.0, rubble_mid, 1.8),
        (-48.0, 42.0, 18.0, 14.0, 9.2, rubble_pale, 2.7),
        # Chiostro del Bramante & Entrance Cloister rubble
        (-68.0, 14.0, 22.0, 13.0, 7.6, rubble_pale, 3.5),
        (-74.0, -14.0, 16.0, 14.0, 8.4, rubble_mid, 0.2),
        (-75.0, 42.0, 18.0, 14.0, 8.8, rubble_pale, 1.6),
        # Interior of roofless SW corner bastion (collapsed floor debris)
        (-88.0, -44.0, 18.0, 16.0, 14.5, rubble_mid, 2.4),
        # South corridor & SE courtyard rubble
        (-28.0, -24.0, 24.0, 15.0, 8.0, rubble_pale, 4.1),
        (20.0, -22.0, 20.0, 14.0, 8.8, rubble_pale, 5.0),
        (56.0, -22.0, 16.0, 13.0, 7.6, rubble_mid, 0.7),
        # Eastern bastion terrace debris
        (82.0, 10.0, 16.0, 22.0, 6.6, rubble_mid, 1.9),
        (72.0, 36.0, 18.0, 12.0, 7.0, rubble_pale, 2.8),
    ]
    mound_segs = (10, 7, 5)[lod]
    for cx, cy, rx, ry, h, mat, sd in mounds:
        _rubble_mound(m, cx, cy, rx, ry, 0.6, h, mat, segs=mound_segs, seed=sd)

    # Sharp fallen limestone blocks & splintered charred roof beams on LOD0
    if lod == 0:
        for i in range(28):
            rx = -85.0 + (i * 17.3) % 168.0
            ry = -38.0 + (i * 23.7) % 86.0
            _box(m, rx - 1.6, rx + 1.6, ry - 1.2, ry + 1.2, 4.0, 6.2 + (i % 4) * 1.1,
                 rubble_pale if i % 2 == 0 else rubble_mid)
        beams = [
            ((-22.0, 12.0, 7.2), (-11.0, 18.0, 9.0)),
            ((18.0, 14.0, 9.2), (29.0, 10.0, 10.6)),
            ((38.0, 18.0, 10.2), (49.0, 13.0, 11.6)),
            ((-66.0, 16.0, 7.0), (-54.0, 11.0, 8.3)),
            ((-84.0, -40.0, 13.5), (-76.0, -47.0, 15.2)),
            ((22.0, -26.0, 8.0), (34.0, -19.0, 9.4)),
        ]
        for a, b in beams:
            m.beam(a, b, 0.45, timber, sides=4)


if __name__ == "__main__":
    export("monte-cassino-abbey", SIZE, build, grade=(0.0, 0.0))
