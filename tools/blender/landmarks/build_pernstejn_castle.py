"""Pernstejn castle: a vertical cluster of steep-roofed wings on a rock spur.

The upper-castle core is modelled from the pinned OSM member ways of
node/280082051 (pinned PBF czech-republic-261201): the palace way
379382680 (a notched band, split into six narrow staggered blocks along its
runs), the ranges 379382731/532932221/532932220/349498347, the west and
south wards 532932227/379382705/379382701/532932213/532932226 and the square
gate tower 532932223 that the checked photographs join to the palace with a
dark wooden gallery bridge.  Coordinates are the game/check_fit placement
frame: +X along the cluster's oriented envelope long edge (bearing 68.4 deg),
the envelope being 99.4 x 90.2 m.

Round 2 (reviewer feedback): round 1 read as one flat grey table - a crenellated
rampart ring around shallow low wards with a flat court slab.  The checked
photographs (pernstejn_00/03/04/07: gate tower with pointed corner turrets and
the glazed wooden gallery, the five-storey palace block, photo 09's round
coned tower and the 19th-century views) show a vertical cluster instead: tall
narrow wings of staggered heights, each with its own steep roof, packed on the
rock, plus the square gate tower, a taller square keep, a round Barborka tower,
an oriel and the gallery bridge.  This model therefore drops the rampart ring,
the merlon band and the court slab, seats every wing on the sampled rock
ground (HeightSource, 30 m tiles, relative to the placement pin) and gives each
wing a steep ridge roof; the rock spur keeps the envelope plan (the declared
footprint) but its top follows the ground dome and its material is rock, not
wall grey, with the SE/NW corners left as bare sloping rock.

The declared OSM footprint is that oriented envelope.  The building cluster
itself fills only ~69 % of it (the SE/NW rectangle corners are open rock
slope above the valley), so the rock spur is widened with corner aprons toward
the envelope corners: a spur is wider than its buildings, and this keeps the
plan IoU near 0.86 without inventing masonry where there is none.

Checked photos (Commons, licences in docs/assets-and-licensing.md) show pale
rendered ward walls with corbel tables (krakorce) under the eaves, steep
dark-slate roofs over the palace and the west/south wards and red tile over the
east annexes and the keep cap, and the gate tower with pointed corner turrets
and a corbelled machicolation.  cs.wikipedia dates the founding to c. 1270-1285
and the Gothic-Renaissance conversion to c. 1490-1550; the 1645 siege losses
and the post-18th-century re-roofing are noted, but the photographs the brief
points at show steep pitches on every wing, so the roofs here are steep hips
(45-55 deg), not the low 18th-century pitches of round 1.

Each wing is a solid wall prism with a steep hip roof (the eave ring collapsed
onto its long-axis ridge): a convex ring cannot fold under that projection,
which is why the wing roofs are hips rather than the offset-ring bands used on
the near-convex Hluboka ring.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_hluboka_castle import dedupe, offset_ring, simplify  # noqa: E402
from build_kokorin_castle import pyramid  # noqa: E402
from czech_masonry import CzechMasonry  # noqa: E402
from gothic import face  # noqa: E402
from landmark_mesh import export, material  # noqa: E402

SIZE = (99.4, 90.2)

# Ground under the cluster, metres relative to the placement pin (the game
# pins model z=0 to the terrain at the envelope centroid; sampled from the
# installed 30 m height tiles with tools/mapgen HeightSource, scratch r2).
# Bilinear over this 5x5 grid; the SE/NW corners slope away (open rock).
PERN_GRID_X = (-45.0, -20.0, 0.0, 20.0, 45.0)
PERN_GRID_Y = (-40.0, -20.0, 0.0, 20.0, 40.0)
PERN_GRID = (
    (-8.68, -3.43, -2.03, -3.23, -7.29),   # y = -40
    (-4.96, -1.34, -0.01, 0.05, -2.36),    # y = -20
    (-2.72, -0.39, 0.00, 0.83, -0.20),     # y = 0
    (-5.64, -1.26, -0.89, -0.39, -1.57),   # y = 20
    (-8.26, -2.12, -1.75, -1.73, -3.03),   # y = 40
)


def terr(x, y):
    """Sampled ground height in model space, clamped to the grid edge."""
    xs, ys = PERN_GRID_X, PERN_GRID_Y
    fx = min(max((x - xs[0]) / (xs[1] - xs[0]), 0.0), len(xs) - 1.001)
    fy = min(max((y - ys[0]) / (ys[1] - ys[0]), 0.0), len(ys) - 1.001)
    i, j = int(fx), int(fy)
    ux, uy = fx - i, fy - j
    a = PERN_GRID[j][i]
    b = PERN_GRID[j][i + 1]
    c = PERN_GRID[j + 1][i]
    d = PERN_GRID[j + 1][i + 1]
    return (a * (1 - ux) + b * ux) * (1 - uy) + (c * (1 - ux) + d * ux) * uy


# Pinned OSM member ways of node/280082051, game-frame metres (0.1 m),
# clockwise.  eave = storey eave above the sampled ground; rise = steep roof
# height (45-55 deg on the wing's narrow dimension); roof per photographs.
FOOTINGS = {
 "379382731": {
  "name": "north range",
  "eave": 15.0,
  "roof": "dark",
  "rise": 5.6,
  "ring": [
   [-2.6, 37.7], [3.5, 36.6], [4.6, 38.2], [15.4, 31.8],
   [23.3, 30.6], [22.9, 27.0], [22.1, 17.8], [5.1, 19.1],
   [5.4, 22.9], [-5.0, 27.5], [-3.3, 34.9], [-2.6, 37.7]
  ]
 },
 "532932221": {
  "name": "NE range",
  "eave": 13.5,
  "roof": "tile",
  "rise": 5.0,
  "ring": [
   [22.9, 27.0], [44.8, 24.3], [49.7, 20.7], [48.6, 15.7],
   [47.2, 14.8], [46.9, 10.4], [43.3, 10.8], [42.4, 15.9],
   [22.1, 17.8], [22.9, 27.0]
  ]
 },
 "532932220": {
  "name": "east annex",
  "eave": 10.5,
  "roof": "tile",
  "rise": 3.6,
  "ring": [
   [34.3, 7.4], [36.2, 2.9], [25.9, -1.0], [23.8, 4.1], [34.3, 7.4]
  ]
 },
 "349498347": {
  "name": "east block",
  "eave": 12.0,
  "roof": "tile",
  "rise": 4.4,
  "ring": [
   [5.6, -4.5], [9.6, -1.0], [23.8, 4.1], [25.9, -1.0],
   [11.2, -5.9], [8.3, -6.8], [6.8, -12.0], [-3.3, -9.7],
   [-1.1, -4.2], [5.6, -4.5]
  ]
 },
 "532932227": {
  "name": "WSW block",
  "eave": 11.5,
  "roof": "dark",
  "rise": 3.8,
  "ring": [
   [-48.6, 3.1], [-39.5, 2.9], [-38.1, -21.5], [-39.0, -21.5],
   [-48.8, -20.4], [-48.6, 3.1]
  ]
 },
 "379382705": {
  "name": "south block",
  "eave": 11.5,
  "roof": "dark",
  "rise": 3.8,
  "ring": [
   [-39.0, -21.5], [-41.5, -45.1], [-49.7, -43.9], [-48.8, -20.4],
   [-39.0, -21.5]
  ]
 },
 "379382701": {
  "name": "west block",
  "eave": 13.0,
  "roof": "dark",
  "rise": 4.2,
  "ring": [
   [-49.5, 21.8], [-40.9, 23.4], [-39.5, 2.9], [-48.6, 3.1],
   [-49.5, 21.8]
  ]
 },
 "532932213": {
  "name": "NW block",
  "eave": 14.0,
  "roof": "dark",
  "rise": 4.8,
  "ring": [
   [-44.4, 28.6], [-41.8, 29.8], [-35.3, 32.2], [-34.6, 28.6],
   [-40.6, 26.2], [-41.1, 26.0], [-40.9, 23.4], [-49.5, 21.8],
   [-49.7, 26.5], [-44.4, 28.6]
  ]
 },
 "532932226": {
  "name": "tower annex",
  "eave": 16.0,
  "roof": "dark",
  "rise": 5.2,
  "ring": [
   [-3.3, 34.9], [-5.0, 27.5], [-14.4, 32.5], [-12.1, 38.5],
   [-3.3, 34.9]
  ]
 }
}
TOWER_RING = [
 [-12.1, 38.5], [-14.4, 32.5], [-19.5, 30.6], [-24.4, 32.8],
 [-26.6, 37.7], [-24.6, 42.8], [-19.7, 45.1], [-14.5, 43.3],
 [-12.1, 38.5]
]
# The palace way/379382680 is a notched band, so hulling it reads as one flat
# table (the round-1 failure).  The checked photos (00/03/07: a tall palace
# block with a steep roof and an oriel over the gate, lower ward roofs behind)
# read as separate narrow blocks at staggered heights, so the band is split
# into six narrow prisms along its runs: (name, cx, cy, w, d, eave, rise, roof).
PALACE_BLOCKS = [
 ("palace west", -29.0, 5.0, 6.0, 24.0, 18.0, 4.5, "dark"),
 ("palace north", -20.0, 21.0, 26.0, 8.0, 20.0, 5.0, "dark"),
 ("palace mid", 2.5, 8.0, 9.0, 10.0, 16.0, 5.5, "dark"),
 ("palace SW", -28.0, -23.0, 6.0, 16.0, 16.0, 4.2, "dark"),
 ("palace south", -16.0, -38.0, 20.0, 7.0, 15.0, 4.5, "dark"),
 ("palace SE arm", 1.3, -27.0, 6.0, 20.0, 14.0, 4.2, "tile"),
]
# Envelope corners pulled 7 m inward: the rock spur aprons that widen the
# building hull toward the declared rectangle (see module docstring).
APRON = [[-43, -38], [-43, 38], [43, -38], [43, 38]]

TOWER = (-19.4, 37.9)            # square gate tower 532932223 centre
BRIDGE = (-19.0, 28.6)           # wooden gallery to the palace range
KEEP = (-2.0, 14.0)              # tall square keep (Hláska), photo 03 centre
BARBORKA = (38.0, 4.0)           # round tower with cone, photo 09 right
ORIEL = (-34.5, 3.0)             # corbelled bay on the palace west face


def cw(ring):
    """Return the ring wound clockwise (the helpers inset on negative d)."""
    if sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in
           zip(ring, ring[1:] + ring[:1])) > 0:
        return list(reversed(ring))
    return ring


def hull(points):
    pts = sorted({tuple(p) for p in points})

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def radial(ring, n, cx, cy):
    """Resample a convex ring to n CCW points by radial casting from centre."""
    pts = []
    m = len(ring)
    for k in range(n):
        a = 2 * math.pi * k / n
        dx, dy = math.cos(a), math.sin(a)
        best = None
        for i in range(m):
            x0, y0 = ring[i]
            x1, y1 = ring[(i + 1) % m]
            ex, ey = x1 - x0, y1 - y0
            den = dx * ey - dy * ex
            if abs(den) < 1e-12:
                continue
            t = ((x0 - cx) * ey - (y0 - cy) * ex) / den
            u = ((x0 - cx) * dy - (y0 - cy) * dx) / den
            if t >= -1e-9 and -1e-9 <= u <= 1 + 1e-9 and (best is None or t < best):
                best = t
        pts.append((cx + (best or 0.0) * dx, cy + (best or 0.0) * dy))
    return pts


def ridge_roof(m, ring, eave, rise, mat):
    """Hip roof: the eave ring collapsed onto its long-axis ridge segment.

    The projection of a convex ring onto a line through its centroid keeps
    every quad simple, so the roof cannot fold; unlike an offset-ring band
    it also has no flat terrace in the middle of the building.
    """
    n = len(ring)
    cx = sum(p[0] for p in ring) / n
    cy = sum(p[1] for p in ring) / n
    suu = sum((p[0] - cx) ** 2 for p in ring)
    svv = sum((p[1] - cy) ** 2 for p in ring)
    suv = sum((p[0] - cx) * (p[1] - cy) for p in ring)
    th = .5 * math.atan2(2 * suv, suu - svv)
    ux, uy = math.cos(th), math.sin(th)
    v, f = [], []
    for i in range(n):
        j = (i + 1) % n
        a, b = ring[i], ring[j]
        ra = (cx + ((a[0] - cx) * ux + (a[1] - cy) * uy) * ux,
              cy + ((a[0] - cx) * ux + (a[1] - cy) * uy) * uy, eave + rise)
        rb = (cx + ((b[0] - cx) * ux + (b[1] - cy) * uy) * ux,
              cy + ((b[0] - cx) * ux + (b[1] - cy) * uy) * uy, eave + rise)
        base = len(v)
        v.extend([(a[0], a[1], eave), (b[0], b[1], eave), rb, ra])
        f.append((base, base + 1, base + 2, base + 3))
    m.add(v, f, mat)


def mound(m, plan, ztop, depth, mat):
    """Rock spur: vertical sides from z-depth to the sampled ground top and a
    triangulated sloping cap, so the top follows the ground dome instead of
    reading as a flat table (round-1 mistake)."""
    n = len(plan)
    cx = sum(p[0] for p in plan) / n
    cy = sum(p[1] for p in plan) / n
    v = [(x, y, ztop(x, y) - depth) for x, y in plan]
    v += [(x, y, ztop(x, y)) for x, y in plan]
    f = []
    for i in range(n):
        j = (i + 1) % n
        f.append((i, j, n + j, n + i))
    ci = len(v)
    v.append((cx, cy, ztop(cx, cy)))
    for i in range(n):
        j = (i + 1) % n
        f.append((n + i, n + j, ci))
    m.add(v, f, mat)


def window_band(m, ring, g, eave, mat, floor=3.8, pitch=3.4):
    """Dark recessed window quads on every wall face of a convex ring, so the
    blank prisms read as storeyed wings at 300 m (two triangles each)."""
    cx = sum(p[0] for p in ring) / len(ring)
    cy = sum(p[1] for p in ring) / len(ring)
    n = max(1, int((eave - g - 3.0) / floor))
    v, f = [], []
    for i in range(len(ring)):
        x0, y0 = ring[i]
        x1, y1 = ring[(i + 1) % len(ring)]
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy)
        if ln < 2.5:
            continue
        ux, uy = dx / ln, dy / ln
        nx, ny = uy, -ux
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        if (mx + nx - cx) ** 2 + (my + ny - cy) ** 2 < (mx - cx) ** 2 + (my - cy) ** 2:
            nx, ny = -nx, -ny
        count = max(1, int(ln / pitch))
        for k in range(count):
            t = (k + .5) / count - .5
            px, py = mx + ux * t * ln + nx * .05, my + uy * t * ln + ny * .05
            for j in range(n):
                z = g + 2.6 + j * floor
                if z + 1.9 > eave - .8:
                    continue
                b = len(v)
                v += [(px - ux * .62, py - uy * .62, z),
                      (px + ux * .62, py + uy * .62, z),
                      (px + ux * .62, py + uy * .62, z + 1.9),
                      (px - ux * .62, py - uy * .62, z + 1.9)]
                f.append((b, b + 1, b + 2, b + 3))
    if v:
        m.add(v, f, mat)


def mullioned_band(m, ring, g, eave, glass, frame, lod, floor=4.6, pitch=4.6):
    """Recessed palace windows with a stone sill and a mullion cross.

    The dark pane sits 0.06 m proud of the wall; the sill, mullion and transom
    stand 0.10 m proud, so the palace reads as Renaissance cross-windows at
    close range without spending LOD1/LOD2 triangles on them.
    """
    cx = sum(p[0] for p in ring) / len(ring)
    cy = sum(p[1] for p in ring) / len(ring)
    n = max(1, min(2, int((eave - g - 3.4) / floor)))
    for i in range(len(ring)):
        x0, y0 = ring[i]
        x1, y1 = ring[(i + 1) % len(ring)]
        dx, dy = x1 - x0, y1 - y0
        ln = math.hypot(dx, dy)
        if ln < 2.5:
            continue
        ux, uy = dx / ln, dy / ln
        nx, ny = uy, -ux
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        if (mx + nx - cx) ** 2 + (my + ny - cy) ** 2 < (mx - cx) ** 2 + (my - cy) ** 2:
            nx, ny = -nx, -ny
        count = max(1, int(ln / pitch))
        for k in range(count):
            t = (k + .5) / count - .5
            bx, by = mx + ux * t * ln, my + uy * t * ln
            for j in range(n):
                z = g + 3.0 + j * floor
                if z + 2.0 > eave - .8:
                    continue
                hw = 0.62
                m.add([(bx - ux * hw + nx * .04, by - uy * hw + ny * .04, z),
                       (bx + ux * hw + nx * .04, by + uy * hw + ny * .04, z),
                       (bx + ux * hw + nx * .04, by + uy * hw + ny * .04, z + 1.9),
                       (bx - ux * hw + nx * .04, by - uy * hw + ny * .04, z + 1.9)],
                      [(0, 1, 2, 3)], glass)
                if lod >= 2:
                    continue
                m.beam((bx + nx * .15, by + ny * .15, z + 0.02),
                       (bx + nx * .15, by + ny * .15, z + 1.88),
                       0.12, frame, depth=0.06, sides=4)
                m.beam((bx - ux * hw + nx * .11, by - uy * hw + ny * .11, z + 1.10),
                       (bx + ux * hw + nx * .11, by + uy * hw + ny * .11, z + 1.10),
                       0.12, frame, depth=0.06, sides=4)
                m.beam((bx - ux * (hw + .10) + nx * .12,
                        by - uy * (hw + .10) + ny * .12, z - 0.10),
                       (bx + ux * (hw + .10) + nx * .12,
                        by + uy * (hw + .10) + ny * .12, z - 0.10),
                       0.20, frame, depth=0.07, sides=4)


def _wood_post(m, x, y, z0, z1, mat, s=0.22):
    m.block(x, y, z0, s, s, z1 - z0, mat)


def _erker(m, cx, cy, g, z0, z1, r, render, trim, tile, wood, dark, lod):
    """Corbelled octagonal stone oriel with a small pyramidal cap."""
    sides = (8, 6, 4)[lod]
    ring = [(cx + r * math.cos(math.tau * i / sides + math.pi / sides),
             cy + r * math.sin(math.tau * i / sides + math.pi / sides))
            for i in range(sides)]
    # corbelled underside
    for i in range(sides):
        a = math.tau * i / sides + math.pi / sides
        px, py = cx + r * 0.55 * math.cos(a), cy + r * 0.55 * math.sin(a)
        m.block(px, py, z0 - 1.5, 0.55, 0.55, 1.5, trim)
    m.prism([(x, y, z0) for x, y in
             [(cx + r * 0.62 * math.cos(math.tau * i / sides + math.pi / sides),
               cy + r * 0.62 * math.sin(math.tau * i / sides + math.pi / sides))
              for i in range(sides)]],
            [(x, y, z0 + 0.4) for x, y in ring], trim)
    m.prism([(x, y, z0 + 0.4) for x, y in ring],
            [(x, y, z1 - 0.5) for x, y in ring], render)
    if lod < 2:
        for i in range(sides):
            a = math.tau * (i + 0.5) / sides + math.pi / sides
            px, py = cx + r * 0.99 * math.cos(a), cy + r * 0.99 * math.sin(a)
            _window_panel(m, px, py, -math.sin(a), math.cos(a), math.cos(a),
                          math.sin(a), z0 + 1.0, r * 0.7, z1 - z0 - 2.0, dark,
                          lod)
    pyramid = [(x, y, z1 - 0.5) for x, y in
               [(cx + r * 1.08 * math.cos(math.tau * i / sides + math.pi / sides),
                 cy + r * 1.08 * math.sin(math.tau * i / sides + math.pi / sides))
                for i in range(sides)]]
    m.add([*pyramid, (cx, cy, z1 + r * 0.9)],
          [(i, (i + 1) % sides, sides) for i in range(sides)], tile)


def _window_panel(m, cx, cy, ux, uy, nx, ny, z0, w, h, mat, lod):
    m.add([(cx - ux * w / 2 + nx * 0.05, cy - uy * w / 2 + ny * 0.05, z0),
           (cx + ux * w / 2 + nx * 0.05, cy + uy * w / 2 + ny * 0.05, z0),
           (cx + ux * w / 2 + nx * 0.05, cy + uy * w / 2 + ny * 0.05, z0 + h),
           (cx - ux * w / 2 + nx * 0.05, cy - uy * w / 2 + ny * 0.05, z0 + h)],
          [(0, 1, 2, 3)], mat)


def _stepped_gable(m, cx, cy, yaw, width, z0, z1, render, tile, lod):
    """Stepped Renaissance gable rising above an eave, with tile copings."""
    steps = 5 if lod == 0 else (3 if lod == 1 else 2)
    for i in range(steps):
        t = i / steps
        w = width * (1.0 - t * 0.72)
        z = z0 + (z1 - z0) * t
        _rbox_xy(m, cx, cy, yaw, w, 0.55, z, z + (z1 - z0) / steps + 0.1, render)
        _rbox_xy(m, cx, cy, yaw, w * 1.04, 0.68, z + (z1 - z0) / steps,
                 z + (z1 - z0) / steps + 0.18, tile)


def _rbox_xy(m, cx, cy, yaw, w, l, z0, z1, mat):
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    hw, hl = w / 2, l / 2
    lo = [(cx + dx * hw * c - dy * hl * s, cy + dx * hw * s + dy * hl * c, z0)
          for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    hi = [(cx + dx * hw * c - dy * hl * s, cy + dx * hw * s + dy * hl * c, z1)
          for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    m.prism(lo, hi, mat)


def _hoarding(m, a, b, cxp, cyp, floor_z, wood, render, tile, dark, lod):
    """Timber-clad defensive hoarding gallery corbelled under an eave."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy)
    if L < 3.5:
        return
    ux, uy = dx / L, dy / L
    nx, ny = uy, -ux
    if (0.5 * (a[0] + b[0]) + nx - cxp) ** 2 + (0.5 * (a[1] + b[1]) + ny - cyp) ** 2 \
            < (0.5 * (a[0] + b[0]) - cxp) ** 2 + (0.5 * (a[1] + b[1]) - cyp) ** 2:
        nx, ny = -nx, -ny
    yaw = math.degrees(math.atan2(dy, dx))
    mx, my = 0.5 * (a[0] + b[0]) + nx * 0.65, 0.5 * (a[1] + b[1]) + ny * 0.65
    # corbel brackets
    nb = max(2, int(L // 1.8))
    for i in range(nb + 1):
        t = i / nb
        px, py = a[0] + dx * t + nx * 0.35, a[1] + dy * t + ny * 0.35
        _rbox_xy(m, px, py, yaw, 0.30, 1.1, floor_z - 0.9, floor_z, wood)
    # gallery floor, rail and pent roof
    _rbox_xy(m, mx, my, yaw, L, 1.5, floor_z, floor_z + 0.22, wood)
    _rbox_xy(m, mx + nx * 0.55, my + ny * 0.55, yaw, L, 0.16, floor_z + 1.05,
             floor_z + 1.25, wood)
    _rbox_xy(m, mx + nx * 0.58, my + ny * 0.58, yaw, L, 0.16, floor_z + 0.45,
             floor_z + 0.62, wood)
    if lod < 2:
        for i in range(nb):
            t = (i + 0.5) / nb
            px, py = a[0] + dx * t + nx * 0.95, a[1] + dy * t + ny * 0.95
            _rbox_xy(m, px, py, yaw, 1.15, 0.14, floor_z + 0.10,
                     floor_z + 1.0, dark)
        for i in range(nb + 1):
            t = i / nb
            px, py = a[0] + dx * t + nx * 0.95, a[1] + dy * t + ny * 0.95
            _wood_post(m, px, py, floor_z + 0.2, floor_z + 1.55, wood)
    # pent roof
    _rbox_xy(m, mx + nx * 0.55, my + ny * 0.55, yaw, L + 0.4, 1.9,
             floor_z + 1.55, floor_z + 1.78, tile)


def _chimney(m, x, y, z, render, tile, lod):
    _rbox_xy(m, x, y, 0.0, 1.1, 1.1, z, z + 3.4, render)
    _rbox_xy(m, x, y, 0.0, 1.5, 1.5, z + 3.4, z + 3.75, tile)


def _dormer(m, x, y, z, yaw, render, tile, dark, lod):
    _rbox_xy(m, x, y, yaw, 1.5, 1.2, z, z + 1.6, render)
    if lod == 0:
        _window_panel(m, x, y, math.cos(math.radians(yaw)),
                      math.sin(math.radians(yaw)),
                      -math.sin(math.radians(yaw)), math.cos(math.radians(yaw)),
                      z + 0.3, 0.8, 0.9, dark, lod)
    _rbox_xy(m, x, y, yaw, 1.75, 1.45, z + 1.6, z + 1.78, tile)


def _covered_bridge(m, x0, y0, x1, y1, z, wood, tile, render, lod):
    """Covered timber gallery bridge on stone piers."""
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 1.0:
        return
    ux, uy = dx / L, dy / L
    yaw = math.degrees(math.atan2(dy, dx))
    mx, my = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    # stone piers at both ends
    for px, py in ((x0, y0), (x1, y1)):
        m.block(px, py, z - 6.0, 2.2, 2.2, 6.4, render)
    # deck, low parapets, posts and roof
    _rbox_xy(m, mx, my, yaw, L, 2.6, z + 0.2, z + 0.45, wood)
    _rbox_xy(m, mx, my, yaw, L + 1.2, 3.4, z + 3.0, z + 3.25, tile)
    if lod < 2:
        for s in (-1, 1):
            _rbox_xy(m, mx - uy * s * 1.25, my + ux * s * 1.25, yaw, L, 0.16,
                     z + 1.1, z + 1.3, wood)
        n = max(2, int(L // 1.6))
        for i in range(n + 1):
            t = i / n
            px, py = x0 + dx * t, y0 + dy * t
            for s in (-1, 1):
                _wood_post(m, px - uy * s * 1.25, py + ux * s * 1.25, z + 0.4,
                           z + 3.05, wood)
    if lod == 0:
        _window_panel(m, mx, my, ux, uy, -uy, ux, z + 1.2, L * 0.6, 1.0, wood, lod)


def build(m, lod):
    a = CzechMasonry(m, lod, base=-14,
                     stone=(.400, .374, .328), trim=(.428, .404, .356),
                     roof=(.126, .138, .158))
    shell = material("Pernstejn lime render", (.412, .388, .344), .93,
                     double_sided=True)
    brick = material("Pernstejn brick", (.286, .132, .084), .95,
                     double_sided=True)
    tile = material("Pernstejn red tile", (.348, .126, .072), .9,
                    double_sided=True)
    slate = material("Pernstejn slate", (.126, .138, .158), .8, .05,
                     double_sided=True)
    wood = material("Pernstejn gallery wood", (.138, .074, .040), .9)
    rock = material("Pernstejn dark gneiss", (.148, .136, .120), .95,
                    double_sided=True)
    bastion = material("Pernstejn bastion stone", (.298, .266, .214), .94)
    render, dressing = shell, a.trim

    # ---- rock spur: building hull widened by the corner aprons ------------
    allpts = [p for f in FOOTINGS.values() for p in f["ring"]] + TOWER_RING
    for _, cx, cy, w, d, _, _, _ in PALACE_BLOCKS:
        allpts += [(cx - w / 2, cy - d / 2), (cx + w / 2, cy + d / 2)]
    wall_ring = cw(hull(allpts))
    rock_plan = hull(allpts + APRON)
    rcx = sum(p[0] for p in rock_plan) / len(rock_plan)
    rcy = sum(p[1] for p in rock_plan) / len(rock_plan)
    n = max(len(wall_ring), 16)
    rock_ring = radial(rock_plan, n, rcx, rcy)
    mound(m, rock_ring, lambda x, y: terr(x, y) + 0.4, 12.0, rock)

    # battered stone glacis/retaining bastions stepped around the rock spur
    def scaled(ring, s, dz):
        return [(rcx + (x - rcx) * s, rcy + (y - rcy) * s, terr(x, y) + dz)
                for x, y in ring]
    m.prism(scaled(rock_ring, 1.07, -6.0), scaled(rock_ring, 1.02, -1.6), rock)
    m.prism(scaled(rock_ring, 1.02, -1.6), scaled(rock_ring, 0.985, 0.45),
            bastion)
    if lod < 2:
        for i in range(0, n, 3):
            x, y = rock_ring[i]
            ox, oy = x - rcx, y - rcy
            ol = math.hypot(ox, oy) or 1.0
            ox, oy = ox / ol, oy / ol
            yaw = math.degrees(math.atan2(oy, ox))
            _rbox_xy(m, x + ox * 0.35, y + oy * 0.35, yaw, 1.4, 0.9,
                     terr(x, y) - 4.2, terr(x, y) - 0.6, dressing)

    # ---- wing ranges: seated prisms with steep individual hip roofs -------
    for wid, f_ in FOOTINGS.items():
        base_ring = dedupe(f_["ring"])
        fr = (base_ring, simplify(base_ring, .8), simplify(base_ring, 2.2))[lod]
        if len(fr) < 3:
            continue
        hr = hull(fr)                                  # CCW for the prism
        hc = cw(hr)                                   # CW for the offsets
        cx = sum(p[0] for p in hr) / len(hr)
        cy = sum(p[1] for p in hr) / len(hr)
        g = terr(cx, cy)
        eave = g + f_["eave"]
        m.prism([(x, y, g - 4.0) for x, y in hr],
                [(x, y, eave) for x, y in hr], render)
        if lod < 2:
            m.prism([(x, y, eave - .7) for x, y in offset_ring(hc, .02)],
                    [(x, y, eave + .02) for x, y in offset_ring(hc, .02)],
                    dressing)
        ridge_roof(m, offset_ring(hc, .02), eave, f_["rise"],
                   tile if f_["roof"] == "tile" else slate)
        if lod < 2:
            window_band(m, hr, g, eave, a.dark)

    # ---- palace: narrow staggered blocks along the OSM band ---------------
    for name, cx, cy, w, d, eave_m, rise, roof in PALACE_BLOCKS:
        g = terr(cx, cy)
        ring = cw([(cx - w / 2, cy - d / 2), (cx + w / 2, cy - d / 2),
                   (cx + w / 2, cy + d / 2), (cx - w / 2, cy + d / 2)])
        m.prism([(x, y, g - 4.0) for x, y in ring],
                [(x, y, g + eave_m) for x, y in ring], render)
        if lod < 2:
            m.prism([(x, y, g + eave_m - .7) for x, y in offset_ring(ring, .02)],
                    [(x, y, g + eave_m + .02) for x, y in offset_ring(ring, .02)],
                    dressing)
        ridge_roof(m, offset_ring(ring, .02), g + eave_m, rise,
                   tile if roof == "tile" else slate)
        if lod < 2:
            if lod == 0:
                mullioned_band(m, ring, g, g + eave_m, a.dark, dressing, lod)
            else:
                window_band(m, ring, g, g + eave_m, a.dark)

    # ---- palace embellishments: erkers, stepped gables, chimneys, dormers --
    if lod < 2:
        # corbelled octagonal erkers on the palace court-facing faces
        g = terr(-32.0, 3.0)
        _erker(m, -32.0, 3.0, g, g + 6.0, g + 13.5, 1.8, render, dressing, tile,
               wood, a.dark, lod)
        g = terr(-22.0, 25.0)
        _erker(m, -22.0, 25.0, g, g + 8.0, g + 15.0, 1.55, render, dressing, tile,
               wood, a.dark, lod)
        # stepped Renaissance gables on the principal block ends
        g = terr(-29.0, 17.0)
        _stepped_gable(m, -29.0, 17.0, 0.0, 6.0, g + 18.0, g + 22.0, render, tile,
                       lod)
        g = terr(-7.0, 21.0)
        _stepped_gable(m, -7.0, 21.0, 90.0, 8.0, g + 20.0, g + 24.0, render, tile,
                       lod)
        g = terr(-16.0, -41.5)
        _stepped_gable(m, -16.0, -41.5, 0.0, 20.0, g + 15.0, g + 18.5, render,
                       tile, lod)
        # tall chimneys and roof dormer vents
        for cx, cy, dz in ((-31.0, 21.0, 20.4), (-9.0, 21.0, 20.4),
                           (-29.0, -6.0, 18.4), (-44.0, -33.0, 11.5),
                           (-19.0, 34.0, 26.0)):
            gg = terr(cx, cy)
            _chimney(m, cx, cy, gg + dz, render, tile, lod)
        for cx, cy, dz in ((-27.0, 22.4, 20.4), (-13.0, 22.4, 20.4),
                           (-29.0, -2.0, 18.4)):
            gg = terr(cx, cy)
            _dormer(m, cx, cy, gg + dz, 0.0, render, tile, a.dark, lod)
        # timber-clad defensive hoardings (podsebití) on the lower ward walls
        for a_, b_, cxp, cyp, gz, eave in (
                ((-41.5, -45.1), (-49.7, -43.9), -44.5, -33.0, terr(-45.6, -44.5), 11.5),
                ((-39.0, -21.5), (-41.5, -45.1), -44.5, -33.0, terr(-40.2, -33.0), 11.5),
                ((-48.6, 3.1), (-48.8, -20.4), -43.5, -9.0, terr(-48.7, -8.5), 11.5),
                ((-49.5, 21.8), (-48.6, 3.1), -44.0, 12.0, terr(-49.0, 12.5), 13.0)):
            _hoarding(m, a_, b_, cxp, cyp, gz + eave - 2.7, wood, render, tile,
                      a.dark, lod)

    # ---- square gate tower with pointed corner turrets and machicolation ---
    tx, ty = TOWER
    g = terr(tx, ty)
    m.prism([(tx - 7.0, ty - 7.2, g - 4.0), (tx + 7.0, ty - 7.2, g - 4.0),
             (tx + 7.0, ty + 7.2, g - 4.0), (tx - 7.0, ty + 7.2, g - 4.0)],
            [(tx - 7.0, ty - 7.2, g + 5.0), (tx + 7.0, ty - 7.2, g + 5.0),
             (tx + 7.0, ty + 7.2, g + 5.0), (tx - 7.0, ty + 7.2, g + 5.0)],
            brick)
    m.prism([(tx - 6.6, ty - 6.8, g + 5.0), (tx + 6.6, ty - 6.8, g + 5.0),
             (tx + 6.6, ty + 6.8, g + 5.0), (tx - 6.6, ty + 6.8, g + 5.0)],
            [(tx - 6.6, ty - 6.8, g + 19.0), (tx + 6.6, ty - 6.8, g + 19.0),
             (tx + 6.6, ty + 6.8, g + 19.0), (tx - 6.6, ty + 6.8, g + 19.0)],
            render)
    m.prism([(x, y, g + 19.0) for x, y in
             ((tx - 7.1, ty - 7.3), (tx + 7.1, ty - 7.3), (tx + 7.1, ty + 7.3),
              (tx - 7.1, ty + 7.3))],
            [(x, y, g + 20.4) for x, y in
             ((tx - 6.9, ty - 7.1), (tx + 6.9, ty - 7.1), (tx + 6.9, ty + 7.1),
              (tx - 6.9, ty + 7.1))], dressing)          # corbel table
    m.prism([(x, y, g + 20.4) for x, y in
             ((tx - 6.6, ty - 6.8), (tx + 6.6, ty - 6.8), (tx + 6.6, ty + 6.8),
              (tx - 6.6, ty + 6.8))],
            [(x, y, g + 21.6) for x, y in
             ((tx - 6.6, ty - 6.8), (tx + 6.6, ty - 6.8), (tx + 6.6, ty + 6.8),
              (tx - 6.6, ty + 6.8))], render)
    if lod < 2:
        for sx, sy in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            px, py = tx + sx * 6.2, ty + sy * 6.4
            m.prism([(px - 1.5, py - 1.5, g + 20.4), (px + 1.5, py - 1.5, g + 20.4),
                     (px + 1.5, py + 1.5, g + 20.4), (px - 1.5, py + 1.5, g + 20.4)],
                    [(px - 1.3, py - 1.3, g + 23.0), (px + 1.3, py - 1.3, g + 23.0),
                     (px + 1.3, py + 1.3, g + 23.0), (px - 1.3, py + 1.3, g + 23.0)],
                    render)
            pyramid(m, px, py, 3.0, 3.0, g + 23.0, g + 26.0, slate)
    pyramid(m, tx, ty, 12.4, 12.8, g + 21.6, g + 25.5, slate)
    if lod == 0:
        # gate arch and stair windows on the approach face (g-relative)
        tf = face(tx, ty - 7.2, g, 0, -1)
        a.arch(tf, 0, .8, 2.6, 4.4)
        for u, v in ((-2.4, 9.0), (2.4, 9.0), (-2.4, 13.5), (2.4, 13.5),
                     (0.0, 17.0)):
            a.arch(tf, u, v, 1.0, 1.9)

    # ---- tall square keep (Hláska) with Renaissance timber top gallery -----
    kx, ky = KEEP
    g = terr(kx, ky)
    m.prism([(kx - 4.6, ky - 4.6, g - 4.0), (kx + 4.6, ky - 4.6, g - 4.0),
             (kx + 4.6, ky + 4.6, g - 4.0), (kx - 4.6, ky + 4.6, g - 4.0)],
            [(kx - 4.2, ky - 4.2, g + 25.6), (kx + 4.2, ky - 4.2, g + 25.6),
             (kx + 4.2, ky + 4.2, g + 25.6), (kx - 4.2, ky + 4.2, g + 25.6)],
            render)
    if lod < 2:
        # string course and body windows
        m.prism([(x, y, g + 20.2) for x, y in
                 ((kx - 4.5, ky - 4.5), (kx + 4.5, ky - 4.5), (kx + 4.5, ky + 4.5),
                  (kx - 4.5, ky + 4.5))],
                [(x, y, g + 20.6) for x, y in
                 ((kx - 4.35, ky - 4.35), (kx + 4.35, ky - 4.35),
                  (kx + 4.35, ky + 4.35), (kx - 4.35, ky + 4.35))], dressing)
        for face_dx, face_dy in ((0, -1), (0, 1), (-1, 0), (1, 0)):
            for u, z in ((-1.6, 8.0), (1.6, 8.0), (-1.6, 14.0), (1.6, 14.0),
                         (-1.6, 19.4), (1.6, 19.4)):
                px = kx + face_dx * 4.22 - face_dy * u
                py = ky + face_dy * 4.22 + face_dx * u
                _window_panel(m, px, py, -face_dy, face_dx, face_dx, face_dy,
                              g + z, 0.9, 1.5, a.dark, lod)
    # overhanging timber-framed, arcaded top gallery
    m.prism([(kx - 5.3, ky - 5.3, g + 25.6), (kx + 5.3, ky - 5.3, g + 25.6),
             (kx + 5.3, ky + 5.3, g + 25.6), (kx - 5.3, ky + 5.3, g + 25.6)],
            [(kx - 4.8, ky - 4.8, g + 25.9), (kx + 4.8, ky - 4.8, g + 25.9),
             (kx + 4.8, ky + 4.8, g + 25.9), (kx - 4.8, ky + 4.8, g + 25.9)],
            dressing)
    if lod < 2:
        for s in (-1, 1):
            for u in (-4.6, -1.5, 1.5, 4.6):
                _wood_post(m, kx + u, ky + s * 4.6, g + 25.9, g + 28.4, wood)
                _wood_post(m, kx + s * 4.6, ky + u, g + 25.9, g + 28.4, wood)
            _rbox_xy(m, kx, ky + s * 4.65, 0.0, 9.8, 0.18, g + 27.9, g + 28.1,
                     wood)
            _rbox_xy(m, kx + s * 4.65, ky, 90.0, 9.8, 0.18, g + 27.9, g + 28.1,
                     wood)
            for u in (-4.0, 0.0, 4.0):
                _rbox_xy(m, kx + u, ky + s * 4.65, 0.0, 1.3, 0.18,
                         g + 25.82, g + 27.6, a.dark)
                _rbox_xy(m, kx + s * 4.65, ky + u, 90.0, 1.3, 0.18,
                         g + 25.82, g + 27.6, a.dark)
        _rbox_xy(m, kx, ky, 45.0, 11.4, 11.4, g + 28.4, g + 28.7, tile)
    if lod == 2:
        # low-LOD keep cap so the spire stays attached to the shaft
        m.prism([(kx - 4.2, ky - 4.2, g + 25.6), (kx + 4.2, ky - 4.2, g + 25.6),
                 (kx + 4.2, ky + 4.2, g + 25.6), (kx - 4.2, ky + 4.2, g + 25.6)],
                [(kx - 3.8, ky - 3.8, g + 28.6), (kx + 3.8, ky - 3.8, g + 28.6),
                 (kx + 3.8, ky + 3.8, g + 28.6), (kx - 3.8, ky + 3.8, g + 28.6)],
                render)
    m.prism([(kx - 3.8, ky - 3.8, g + 28.7), (kx + 3.8, ky - 3.8, g + 28.7),
             (kx + 3.8, ky + 3.8, g + 28.7), (kx - 3.8, ky + 3.8, g + 28.7)],
            [(kx - 3.6, ky - 3.6, g + 29.0), (kx + 3.6, ky - 3.6, g + 29.0),
             (kx + 3.6, ky + 3.6, g + 29.0), (kx - 3.6, ky + 3.6, g + 29.0)],
            dressing)
    pyramid(m, kx, ky, 7.4, 7.4, g + 29.0, g + 34.0, tile)

    # ---- round Barborka tower with its cone --------------------------------
    bx, by = BARBORKA
    g = terr(bx, by)
    sides = (10, 8, 6)[lod]
    low = [(bx + 4.2 * math.cos(math.tau * i / sides),
            by + 4.2 * math.sin(math.tau * i / sides), g - 4.0)
           for i in range(sides)]
    up = [(bx + 3.9 * math.cos(math.tau * i / sides),
           by + 3.9 * math.sin(math.tau * i / sides), g + 21.0)
          for i in range(sides)]
    m.prism(low, up, render)
    m.prism([(x, y, g + 20.4) for x, y, _ in up],
            [(x, y, g + 21.4) for x, y, _ in up], dressing)
    pyramid(m, bx, by, 8.6, 8.6, g + 21.4, g + 28.5, tile)

    # ---- round Barborka tower: corbelled gallery and slit windows ----------
    bx, by = BARBORKA
    g = terr(bx, by)
    if lod < 2:
        for i in range(sides):
            a_ = math.tau * i / sides
            px = bx + 4.05 * math.cos(a_)
            py = by + 4.05 * math.sin(a_)
            _window_panel(m, px, py, -math.sin(a_), math.cos(a_),
                          math.cos(a_), math.sin(a_), g + 6.0, 0.9, 1.6,
                          a.dark, lod)
            _window_panel(m, px, py, -math.sin(a_), math.cos(a_),
                          math.cos(a_), math.sin(a_), g + 13.0, 0.9, 1.6,
                          a.dark, lod)
        m.prism([(bx + 4.5 * math.cos(math.tau * i / sides),
                  by + 4.5 * math.sin(math.tau * i / sides), g + 19.8)
                 for i in range(sides)],
                [(bx + 4.2 * math.cos(math.tau * i / sides),
                  by + 4.2 * math.sin(math.tau * i / sides), g + 20.4)
                 for i in range(sides)], wood)
        for i in range(sides):
            a_ = math.tau * i / sides
            _wood_post(m, bx + 4.25 * math.cos(a_), by + 4.25 * math.sin(a_),
                       g + 20.4, g + 21.3, wood)

    # ---- Barborka: corbelled oriel gallery under the cone -------------------
    if lod < 2:
        for i in range(sides):
            a_ = math.tau * (i + 0.5) / sides
            px = bx + 4.18 * math.cos(a_)
            py = by + 4.18 * math.sin(a_)
            m.block(px, py, g + 19.6, 0.60, 0.60, 0.95, wood)
        m.prism([(bx + 4.62 * math.cos(math.tau * i / sides),
                  by + 4.62 * math.sin(math.tau * i / sides), g + 20.4)
                 for i in range(sides)],
                [(bx + 4.42 * math.cos(math.tau * i / sides),
                  by + 4.42 * math.sin(math.tau * i / sides), g + 20.9)
                 for i in range(sides)], dressing)
        for i in range(sides):
            a_ = math.tau * (i + 0.5) / sides
            _window_panel(m, bx + 4.50 * math.cos(a_), by + 4.50 * math.sin(a_),
                          -math.sin(a_), math.cos(a_), math.cos(a_),
                          math.sin(a_), g + 20.9, 0.85, 1.35, a.dark, lod)

    # ---- gatehouse: two round flanking turrets on the approach face ---------
    tx2, ty2 = TOWER
    for sx in (-1, 1):
        cx_t = tx2 + sx * 6.15
        cy_t = ty2 + 5.55
        g_t = terr(cx_t, cy_t)
        n_t = 8 if lod == 0 else (6 if lod == 1 else 5)
        lo = [(cx_t + 1.62 * math.cos(math.tau * i / n_t),
               cy_t + 1.62 * math.sin(math.tau * i / n_t), g_t - 4.0)
              for i in range(n_t)]
        up = [(cx_t + 1.45 * math.cos(math.tau * i / n_t),
               cy_t + 1.45 * math.sin(math.tau * i / n_t), g_t + 19.6)
              for i in range(n_t)]
        m.prism(lo, up, brick)
        m.prism([(x, y, g_t + 6.5) for x, y, _ in up],
                [(x, y, g_t + 7.1) for x, y, _ in up], dressing)
        m.prism([(cx_t + 1.72 * math.cos(math.tau * i / n_t),
                  cy_t + 1.72 * math.sin(math.tau * i / n_t), g_t + 19.6)
                 for i in range(n_t)],
                [(cx_t + 1.55 * math.cos(math.tau * i / n_t),
                  cy_t + 1.55 * math.sin(math.tau * i / n_t), g_t + 20.4)
                 for i in range(n_t)], dressing)
        pyramid(m, cx_t, cy_t, 3.4, 3.4, g_t + 20.4, g_t + 24.6, slate)
        if lod < 2:
            for zz in (g_t + 10.0, g_t + 14.6):
                for i in range(n_t):
                    a_ = math.tau * (i + 0.5) / n_t
                    _window_panel(m, cx_t + 1.50 * math.cos(a_),
                                  cy_t + 1.50 * math.sin(a_),
                                  -math.sin(a_), math.cos(a_), math.cos(a_),
                                  math.sin(a_), zz, 0.55, 1.25, a.dark, lod)

    # ---- wooden covered bridge from the gate tower to the palace ----------
    gx, gy = BRIDGE
    _covered_bridge(m, -19.4, 33.8, -19.0, 25.0, terr(gx, gy) + 9.6, wood, tile,
                    render, lod)


if __name__ == "__main__":
    export("pernstejn-castle", SIZE, build)