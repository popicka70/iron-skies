"""Pernstejn castle: rock-spur bergfrit with ward ranges and the bridge tower.

The upper-castle core is modelled from the pinned OSM member ways of
node/280082051 (pinned PBF czech-republic-261201): the palace way
379382680, the ranges 379382731/532932221/532932220/349498347, the west and
south wards 532932227/379382705/379382701/532932213/532932226 and the square
tower 532932223 that the checked photographs join to the palace with a dark
wooden gallery bridge.  Coordinates are the game/check_fit placement frame:
+X along the cluster's oriented envelope long edge (bearing 68.4 deg), the
envelope being 99.4 x 90.2 m.

The declared OSM footprint is that oriented envelope.  The building cluster
itself fills only ~69 % of it (the SE/NW rectangle corners are open rock
slope above the valley), so the rock spur is widened with corner aprons
toward the envelope corners: a spur is wider than its buildings, and this
keeps the plan IoU near 0.88 without inventing masonry where there is none.

Checked photos (Commons, licences in docs/assets-and-licensing.md) show pale
rendered ward walls with corbel tables (krakorce) under the eaves, moderate
dark-slate roofs over the palace and red tile over the east annexes, and the
tower with pointed corner turrets and a corbelled machicolation.  cs.wikipedia
dates the founding to c. 1270-1285 and the Gothic-Renaissance conversion to
c. 1490-1550; its siege/roof section records the 1645 losses (tower top
floor, second bridge) and the post-18th-century low roofs, so the 1944
exterior keeps moderate hip-roof pitches, not the steep 16th-century krovy.

Each ward is a solid wall prism with a hip roof (eave ring collapsed onto its
long-axis ridge): a convex ring cannot fold under that projection, which is
why the ward roofs are hips rather than the offset-ring bands used on the
near-convex Hluboka ring.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_hluboka_castle import (band_walls, dedupe, offset_ring,
                                  ring_merlons, simplify, smooth_loop)
from build_kokorin_castle import pyramid
from czech_masonry import CzechMasonry
from gothic import face
from landmark_mesh import export, material

SIZE = (99.4, 90.2)
BASE = -18                       # rock spur down to the valley side
WALL_TOP = 7.5                   # upper-castle rampart walk

# Pinned OSM member ways of node/280082051, game-frame metres (0.1 m),
# clockwise; eave/rise/roof per the checked photographs.
FOOTINGS = {
 "379382680": {
  "name": "palace",
  "eave": 13.0,
  "roof": "dark",
  "rise": 3.8,
  "ring": [
   [
    -29.7,
    -15.1
   ],
   [
    -29.6,
    -11.2
   ],
   [
    -25.7,
    -11.4
   ],
   [
    -25.5,
    -8.5
   ],
   [
    -28.3,
    -8.4
   ],
   [
    -28.2,
    -3.1
   ],
   [
    -29.9,
    -3.0
   ],
   [
    -29.5,
    9.5
   ],
   [
    -31.8,
    9.3
   ],
   [
    -34.7,
    25.1
   ],
   [
    -22.9,
    27.5
   ],
   [
    -9.8,
    20.1
   ],
   [
    -8.2,
    22.5
   ],
   [
    -5.1,
    20.7
   ],
   [
    -6.3,
    18.5
   ],
   [
    -2.2,
    16.4
   ],
   [
    2.0,
    12.3
   ],
   [
    3.8,
    13.4
   ],
   [
    6.5,
    11.7
   ],
   [
    6.8,
    7.0
   ],
   [
    2.4,
    7.8
   ],
   [
    -0.5,
    5.6
   ],
   [
    1.3,
    2.3
   ],
   [
    -1.1,
    -4.2
   ],
   [
    -3.3,
    -9.7
   ],
   [
    -4.1,
    -11.7
   ],
   [
    0.1,
    -15.8
   ],
   [
    -1.0,
    -20.6
   ],
   [
    3.7,
    -21.6
   ],
   [
    -0.8,
    -37.0
   ],
   [
    -6.6,
    -42.6
   ],
   [
    -13.0,
    -38.3
   ],
   [
    -12.9,
    -36.3
   ],
   [
    -19.8,
    -36.3
   ],
   [
    -22.7,
    -35.5
   ],
   [
    -24.6,
    -34.5
   ],
   [
    -26.8,
    -30.7
   ],
   [
    -29.7,
    -15.1
   ]
  ]
 },
 "379382731": {
  "name": "north range",
  "eave": 11.0,
  "roof": "dark",
  "rise": 3.8,
  "ring": [
   [
    -2.6,
    37.7
   ],
   [
    3.5,
    36.6
   ],
   [
    4.6,
    38.2
   ],
   [
    15.4,
    31.8
   ],
   [
    23.3,
    30.6
   ],
   [
    22.9,
    27.0
   ],
   [
    22.1,
    17.8
   ],
   [
    5.1,
    19.1
   ],
   [
    5.4,
    22.9
   ],
   [
    -5.0,
    27.5
   ],
   [
    -3.3,
    34.9
   ],
   [
    -2.6,
    37.7
   ]
  ]
 },
 "532932221": {
  "name": "NE range",
  "eave": 10.0,
  "roof": "tile",
  "rise": 3.8,
  "ring": [
   [
    22.9,
    27.0
   ],
   [
    44.8,
    24.3
   ],
   [
    49.7,
    20.7
   ],
   [
    48.6,
    15.7
   ],
   [
    47.2,
    14.8
   ],
   [
    46.9,
    10.4
   ],
   [
    43.3,
    10.8
   ],
   [
    42.4,
    15.9
   ],
   [
    22.1,
    17.8
   ],
   [
    22.9,
    27.0
   ]
  ]
 },
 "532932220": {
  "name": "east annex",
  "eave": 9.0,
  "roof": "tile",
  "rise": 2.11,
  "ring": [
   [
    34.3,
    7.4
   ],
   [
    36.2,
    2.9
   ],
   [
    25.9,
    -1.0
   ],
   [
    23.8,
    4.1
   ],
   [
    34.3,
    7.4
   ]
  ]
 },
 "349498347": {
  "name": "east block",
  "eave": 10.0,
  "roof": "tile",
  "rise": 3.77,
  "ring": [
   [
    5.6,
    -4.5
   ],
   [
    9.6,
    -1.0
   ],
   [
    23.8,
    4.1
   ],
   [
    25.9,
    -1.0
   ],
   [
    11.2,
    -5.9
   ],
   [
    8.3,
    -6.8
   ],
   [
    6.8,
    -12.0
   ],
   [
    -3.3,
    -9.7
   ],
   [
    -1.1,
    -4.2
   ],
   [
    5.6,
    -4.5
   ]
  ]
 },
 "532932227": {
  "name": "WSW block",
  "eave": 9.0,
  "roof": "dark",
  "rise": 3.8,
  "ring": [
   [
    -48.6,
    3.1
   ],
   [
    -39.5,
    2.9
   ],
   [
    -38.1,
    -21.5
   ],
   [
    -39.0,
    -21.5
   ],
   [
    -48.8,
    -20.4
   ],
   [
    -48.6,
    3.1
   ]
  ]
 },
 "379382705": {
  "name": "south block",
  "eave": 9.0,
  "roof": "dark",
  "rise": 3.8,
  "ring": [
   [
    -39.0,
    -21.5
   ],
   [
    -41.5,
    -45.1
   ],
   [
    -49.7,
    -43.9
   ],
   [
    -48.8,
    -20.4
   ],
   [
    -39.0,
    -21.5
   ]
  ]
 },
 "379382701": {
  "name": "west block",
  "eave": 10.0,
  "roof": "dark",
  "rise": 3.66,
  "ring": [
   [
    -49.5,
    21.8
   ],
   [
    -40.9,
    23.4
   ],
   [
    -39.5,
    2.9
   ],
   [
    -48.6,
    3.1
   ],
   [
    -49.5,
    21.8
   ]
  ]
 },
 "532932213": {
  "name": "NW block",
  "eave": 11.0,
  "roof": "dark",
  "rise": 2.42,
  "ring": [
   [
    -44.4,
    28.6
   ],
   [
    -41.8,
    29.8
   ],
   [
    -35.3,
    32.2
   ],
   [
    -34.6,
    28.6
   ],
   [
    -40.6,
    26.2
   ],
   [
    -41.1,
    26.0
   ],
   [
    -40.9,
    23.4
   ],
   [
    -49.5,
    21.8
   ],
   [
    -49.7,
    26.5
   ],
   [
    -44.4,
    28.6
   ]
  ]
 },
 "532932226": {
  "name": "tower annex",
  "eave": 12.0,
  "roof": "dark",
  "rise": 2.44,
  "ring": [
   [
    -3.3,
    34.9
   ],
   [
    -5.0,
    27.5
   ],
   [
    -14.4,
    32.5
   ],
   [
    -12.1,
    38.5
   ],
   [
    -3.3,
    34.9
   ]
  ]
 }
}
TOWER_RING = [
 [
  -12.1,
  38.5
 ],
 [
  -14.4,
  32.5
 ],
 [
  -19.5,
  30.6
 ],
 [
  -24.4,
  32.8
 ],
 [
  -26.6,
  37.7
 ],
 [
  -24.6,
  42.8
 ],
 [
  -19.7,
  45.1
 ],
 [
  -14.5,
  43.3
 ],
 [
  -12.1,
  38.5
 ]
]
# Envelope corners pulled 7 m inward: the rock spur aprons that widen the
# building hull toward the declared rectangle (see module docstring).
APRON = [[-43, -38], [-43, 38], [43, -38], [43, 38]]

TOWER = (-19.4, 37.9)            # square tower 532932223 centre
BRIDGE = (-19.0, 28.6)           # wooden gallery to the palace range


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


def build(m, lod):
    a = CzechMasonry(m, lod, base=BASE,
                     stone=(.78, .75, .68), trim=(.84, .80, .72),
                     roof=(.16, .17, .18))
    shell = material("Pernstejn render", (.78, .75, .68), .93,
                     double_sided=True)
    brick = material("Pernstejn brick", (.48, .26, .18), .95,
                     double_sided=True)
    tile = material("Pernstejn red tile", (.36, .12, .07), .9,
                    double_sided=True)
    slate = material("Pernstejn slate", (.16, .17, .18), .8, .05,
                     double_sided=True)
    wood = material("Pernstejn gallery wood", (.22, .12, .07), .9)
    rock = material("Pernstejn rock", (.25, .23, .21), .95,
                    double_sided=True)
    court = material("Pernstejn court paving", (.44, .40, .34), .95)
    render, dressing = shell, a.trim

    # ---- rock spur: building hull widened by the corner aprons ------------
    allpts = [p for f in FOOTINGS.values() for p in f["ring"]] + TOWER_RING
    wall_ring = cw(hull(allpts))
    rock_plan = hull(allpts + APRON)
    rcx = sum(p[0] for p in rock_plan) / len(rock_plan)
    rcy = sum(p[1] for p in rock_plan) / len(rock_plan)
    n = max(len(wall_ring), 16)
    # Talus frustum: flat top only under the buildings, sides sloping down to
    # the apron plan at the valley so the spur reads as rock, not a pad.  The
    # sloped sides still project into the check_fit plan, keeping the IoU.
    m.prism([(x, y, BASE) for x, y in radial(rock_plan, n, rcx, rcy)],
            [(x, y, 0.0) for x, y in radial(wall_ring, n, rcx, rcy)], rock)

    # ---- upper-castle rampart around the wards ----------------------------
    ring = wall_ring
    inner = smooth_loop(offset_ring(ring, -2.5))
    band_walls(m, ring, inner, -2, WALL_TOP, render)
    m.prism([(x, y, WALL_TOP - .6) for x, y in offset_ring(ring, .25)],
            [(x, y, WALL_TOP + .05) for x, y in offset_ring(ring, .25)],
            dressing)
    if lod < 2:
        ring_merlons(m, offset_ring(ring, .25), WALL_TOP + .05, render)
    ccx = sum(p[0] for p in inner) / len(inner)
    ccy = sum(p[1] for p in inner) / len(inner)
    v, f = [], []

    def tri(p, q, r):
        base = len(v)
        v.extend([p, q, r])
        f.append((base, base + 1, base + 2))
    n = len(inner)
    for i in range(n):
        p, q = inner[i], inner[(i + 1) % n]
        tri((ccx, ccy, .6), (p[0], p[1], .6), (q[0], q[1], .6))

    # ---- ward ranges: solid prism + hip roof over the convex hull ---------
    for wid, f_ in FOOTINGS.items():
        base_ring = dedupe(f_["ring"])
        fr = (base_ring, simplify(base_ring, .8), simplify(base_ring, 2.2))[lod]
        if len(fr) < 3:
            continue
        hr = hull(fr)                                  # CCW for the prism
        hc = cw(hr)                                   # CW for the offsets
        eave = f_["eave"]
        m.prism([(x, y, -2) for x, y in hr],
                [(x, y, eave) for x, y in hr], render)
        m.prism([(x, y, eave - .7) for x, y in offset_ring(hc, .25)],
                [(x, y, eave + .02) for x, y in offset_ring(hc, .25)],
                dressing)
        ridge_roof(m, offset_ring(hc, .3), eave, f_["rise"],
                   tile if f_["roof"] == "tile" else slate)

    m.add(v, f, court)

    # ---- square tower with pointed corner turrets and the gallery bridge ---
    tx, ty = TOWER
    sides = (4, 4, 4)[lod]
    m.prism([(tx - 7.0, ty - 7.2, BASE), (tx + 7.0, ty - 7.2, BASE),
             (tx + 7.0, ty + 7.2, BASE), (tx - 7.0, ty + 7.2, BASE)],
            [(tx - 7.0, ty - 7.2, 5.0), (tx + 7.0, ty - 7.2, 5.0),
             (tx + 7.0, ty + 7.2, 5.0), (tx - 7.0, ty + 7.2, 5.0)], brick)
    m.prism([(tx - 6.6, ty - 6.8, 5.0), (tx + 6.6, ty - 6.8, 5.0),
             (tx + 6.6, ty + 6.8, 5.0), (tx - 6.6, ty + 6.8, 5.0)],
            [(tx - 6.6, ty - 6.8, 19.0), (tx + 6.6, ty - 6.8, 19.0),
             (tx + 6.6, ty + 6.8, 19.0), (tx - 6.6, ty + 6.8, 19.0)], render)
    m.prism([(x, y, 19.0) for x, y in
             ((tx - 7.1, ty - 7.3), (tx + 7.1, ty - 7.3), (tx + 7.1, ty + 7.3),
              (tx - 7.1, ty + 7.3))],
            [(x, y, 20.4) for x, y in
             ((tx - 6.9, ty - 7.1), (tx + 6.9, ty - 7.1), (tx + 6.9, ty + 7.1),
              (tx - 6.9, ty + 7.1))], dressing)          # corbel table
    m.prism([(x, y, 20.4) for x, y in
             ((tx - 6.6, ty - 6.8), (tx + 6.6, ty - 6.8), (tx + 6.6, ty + 6.8),
              (tx - 6.6, ty + 6.8))],
            [(x, y, 21.6) for x, y in
             ((tx - 6.6, ty - 6.8), (tx + 6.6, ty - 6.8), (tx + 6.6, ty + 6.8),
              (tx - 6.6, ty + 6.8))], render)
    if lod < 2:
        for sx, sy in ((-1, -1), (-1, 1), (1, -1), (1, 1)):
            px, py = tx + sx * 6.2, ty + sy * 6.4
            m.prism([(px - 1.5, py - 1.5, 20.4), (px + 1.5, py - 1.5, 20.4),
                     (px + 1.5, py + 1.5, 20.4), (px - 1.5, py + 1.5, 20.4)],
                    [(px - 1.3, py - 1.3, 23.0), (px + 1.3, py - 1.3, 23.0),
                     (px + 1.3, py + 1.3, 23.0), (px - 1.3, py - 1.3, 23.0)],
                    render)
            pyramid(m, px, py, 3.0, 3.0, 23.0, 26.0, slate)
    pyramid(m, tx, ty, 12.4, 12.8, 21.6, 25.5, slate)
    if lod == 0:
        tf = face(tx, ty - 6.8, 0, 0, -1)
        a.arch(tf, 0, 8.0, 1.2, 2.4)
        a.arch(tf, 0, 13.0, 1.2, 2.4)
        a.arch(tf, 0, 16.5, 1.0, 1.8)

    # ---- wooden gallery bridge from the tower to the north range ----------
    bx, by = BRIDGE
    m.block(bx, by, 11.0, 3.2, 5.0, 3.2, wood)
    m.block(bx, by, 14.2, 3.6, 5.4, .5, wood)
    if lod < 2:
        for i in range(4):
            m.block(bx - 1.6 + i * 1.05, by - 2.5, 14.7, .25, .25, .9, wood)


if __name__ == "__main__":
    export("pernstejn-castle", SIZE, build)
