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
            px, py = mx + ux * t * ln + nx * .12, my + uy * t * ln + ny * .12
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


def build(m, lod):
    a = CzechMasonry(m, lod, base=-14,
                     stone=(.78, .75, .68), trim=(.84, .80, .72),
                     roof=(.16, .17, .18))
    shell = material("Pernstejn render", (.80, .76, .68), .93,
                     double_sided=True)
    brick = material("Pernstejn brick", (.48, .26, .18), .95,
                     double_sided=True)
    tile = material("Pernstejn red tile", (.42, .15, .09), .9,
                    double_sided=True)
    slate = material("Pernstejn slate", (.17, .18, .20), .8, .05,
                     double_sided=True)
    wood = material("Pernstejn gallery wood", (.20, .11, .06), .9)
    rock = material("Pernstejn rock", (.21, .18, .15), .95,
                    double_sided=True)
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
    mound(m, radial(rock_plan, n, rcx, rcy),
          lambda x, y: terr(x, y) + 0.4, 12.0, rock)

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
            m.prism([(x, y, eave - .7) for x, y in offset_ring(hc, .25)],
                    [(x, y, eave + .02) for x, y in offset_ring(hc, .25)],
                    dressing)
        ridge_roof(m, offset_ring(hc, .3), eave, f_["rise"],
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
            m.prism([(x, y, g + eave_m - .7) for x, y in offset_ring(ring, .25)],
                    [(x, y, g + eave_m + .02) for x, y in offset_ring(ring, .25)],
                    dressing)
        ridge_roof(m, offset_ring(ring, .3), g + eave_m, rise,
                   tile if roof == "tile" else slate)
        if lod < 2:
            window_band(m, ring, g, g + eave_m, a.dark)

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

    # ---- tall square keep (Hláska) rising behind the palace ---------------
    kx, ky = KEEP
    g = terr(kx, ky)
    m.prism([(kx - 4.6, ky - 4.6, g - 4.0), (kx + 4.6, ky - 4.6, g - 4.0),
             (kx + 4.6, ky + 4.6, g - 4.0), (kx - 4.6, ky + 4.6, g - 4.0)],
            [(kx - 4.2, ky - 4.2, g + 26.0), (kx + 4.2, ky - 4.2, g + 26.0),
             (kx + 4.2, ky + 4.2, g + 26.0), (kx - 4.2, ky + 4.2, g + 26.0)],
            render)
    m.prism([(x, y, g + 26.0) for x, y in
             ((kx - 4.8, ky - 4.8), (kx + 4.8, ky - 4.8), (kx + 4.8, ky + 4.8),
              (kx - 4.8, ky + 4.8))],
            [(x, y, g + 27.2) for x, y in
             ((kx - 4.6, ky - 4.6), (kx + 4.6, ky - 4.6), (kx + 4.6, ky + 4.6),
              (kx - 4.6, ky + 4.6))], dressing)
    pyramid(m, kx, ky, 9.6, 9.6, g + 27.2, g + 34.0, tile)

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

    # ---- oriel bay on the palace west face ---------------------------------
    ox, oy = ORIEL
    g = terr(ox, oy)
    bay = [(ox - 2.6, oy - 2.2), (ox + 1.4, oy - 2.6), (ox + 1.4, oy + 2.6),
           (ox - 2.6, oy + 2.2)]
    m.prism([(x, y, g + 6.0) for x, y in bay],
            [(x, y, g + 13.5) for x, y in bay], render)
    if lod < 2:
        m.prism([(x, y, g + 5.4) for x, y in bay],
                [(x, y, g + 6.0) for x, y in bay], dressing)
    pyramid(m, ox - 0.6, oy, 5.4, 5.6, g + 13.5, g + 15.5, slate)

    # ---- wooden gallery bridge from the gate tower to the palace ----------
    gx, gy = BRIDGE
    g = terr(gx, gy)
    m.block(gx, gy, g + 10.0, 3.2, 9.0, 3.0, wood)
    m.block(gx, gy, g + 13.0, 3.6, 9.4, .5, wood)
    if lod < 2:
        for i in range(4):
            m.block(gx - 2.0 + i * 1.3, gy - 3.4, g + 13.4, .25, .25, .9, wood)
            m.block(gx - 2.0 + i * 1.3, gy + 3.4, g + 13.4, .25, .25, .9, wood)


if __name__ == "__main__":
    export("pernstejn-castle", SIZE, build)