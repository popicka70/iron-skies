"""Eglise Saint-Martin d'Oradour-sur-Glane: the roofless ruin of June 1944.

way/176596588 in the pinned France extract (building=church, name "Eglise
Saint-Martin", wikidata Q53864877), the old village church in the martyr
village.  On 10 June 1944 the Waffen-SS locked the women and children inside,
set the church alight and machine-gunned those who tried to escape; the nave
was left roofless, its vault partly collapsed in the following weeks, and the
16th-century fortified bell tower was reduced to a stump.  The model is that
ruin from late June 1944 onward: standing scorched walls with window voids,
broken wall heads, the open nave, the round corner stair turret and the tower
stump.  The post-war new village church (`way/109157180`, 1953) is not this
building.

Frame: model_placement's oriented-envelope frame (origin = envelope centre,
+X bearing 19.56 deg along the nave axis; +Y is the south-east side).  The
mapped ring is 19.04 x 22.60 m.  Footings 2 m below grade; the earth floor is
inside the walls.  Height 8 m is the surviving nave wall head and 18 m the
tower stump, both estimated from the public-domain 2004 photographs of the
ruin (Dennis Nilsson, PD); no exact survey was found.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (19.041, 22.602)
BASE = -2.0

# way/176596588 in the model frame (rounded 0.1 m).
RING = [(9.52, 6.4), (4.06, 6.39), (4.1, 11.3), (-5.03, 11.3),
        (-5.09, 7.61), (-9.52, 7.42), (-9.2, -6.2), (-4.14, -6.09),
        (-3.88, -11.3), (9.13, -11.3)]

# Per-edge surviving wall head (the ruin's broken top), metres above grade.
TOPS = [7.0, 9.0, 3.2, 8.0, 6.0, 8.5, 7.2, 5.8, 8.8, 6.6]


def signed_area(ring):
    return sum(ring[i][0] * ring[(i + 1) % len(ring)][1]
               - ring[(i + 1) % len(ring)][0] * ring[i][1]
               for i in range(len(ring)))


def orient(ring):
    return list(ring) if signed_area(ring) < 0 else list(reversed(ring))


def quad(m, a, b, c, d, mat):
    m.add([a, b, c, d],
          [(0, 1, 2), (0, 2, 3)], mat)


def panel(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, depth=0.08):
    plan = [(cx + ux * s * w / 2 + nx * e * depth,
             cy + uy * s * w / 2 + ny * e * depth)
            for s, e in ((-9, -1), (9, -1), (9, 1), (-9, 1))]
    m.add([(x, y, z) for x, y in plan] + [(x, y, z + h) for x, y in plan],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mat)


def pointed_panel(m, cx, cy, ux, uy, nx, ny, z, w, h, mat, depth=0.08):
    """A rectangular void with a pointed head."""
    r = w / 2
    prof = [(-r, 0), (r, 0), (r, h - r), (0, h), (-r, h - r)]
    plan = [(cx + ux * u + nx * depth, cy + uy * u + ny * depth) for u, v in prof]
    m.add([(x, y, z + v) for (x, y), (_, v) in zip(plan, prof)],
          [tuple(range(len(plan)))], mat)


def build(mesh, lod):
    stone = material("Oradour scorched stone", (.32, .30, .27), .96)
    soot = material("Oradour soot", (.16, .145, .13), .97)
    void = material("Oradour window voids", (.035, .035, .04), .98,
                    double_sided=True)
    earth = material("Oradour earth floor", (.25, .22, .18), .98)
    m = mesh

    ring = orient(RING)
    n = len(ring)

    # Earth floor inside the roofless walls.
    m.add([(x, y, -0.5) for x, y in ring] + [(x, y, 0.0) for x, y in ring],
          [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
          + [tuple(reversed(range(n))), tuple(range(n, 2 * n))], earth)

    # Wall band, each edge with its own broken head.
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        top = TOPS[i] if lod < 2 else 6.5
        # inner face: offset toward the centre by 0.8 m
        cx, cy = sum(p[0] for p in ring) / n, sum(p[1] for p in ring) / n
        ux, uy = b[0] - a[0], b[1] - a[1]
        l = math.hypot(ux, uy) or 1.0
        nx, ny = uy / l, -ux / l
        if (a[0] - cx) * nx + (a[1] - cy) * ny < 0:
            nx, ny = -nx, -ny
        ai = (a[0] - nx * .8, a[1] - ny * .8)
        bi = (b[0] - nx * .8, b[1] - ny * .8)
        m.add([(a[0], a[1], BASE), (b[0], b[1], BASE),
               (bi[0], bi[1], BASE), (ai[0], ai[1], BASE),
               (a[0], a[1], top), (b[0], b[1], top),
               (bi[0], bi[1], top), (ai[0], ai[1], top)],
              [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4),
               (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], stone)
        # a broken chunk of coping on some edges
        if lod == 0 and i % 3 == 0:
            t = .35
            p = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            q = (a[0] + (b[0] - a[0]) * (t + .28),
                 a[1] + (b[1] - a[1]) * (t + .28))
            m.add([(p[0], p[1], top), (q[0], q[1], top),
                   (q[0] - nx * .8, q[1] - ny * .8, top),
                   (p[0] - nx * .8, p[1] - ny * .8, top),
                   (p[0], p[1], top + 1.1), (q[0], q[1], top + .7),
                   (q[0] - nx * .8, q[1] - ny * .8, top + .7),
                   (p[0] - nx * .8, p[1] - ny * .8, top + 1.1)],
                  [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4),
                   (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], soot)

    # The tower stump at the south-west block: a square shaft with a round
    # corner stair turret and a broken top.  The tower is the vertical accent.
    tx, ty, half = -6.8, -8.6, 2.7
    box_top = 18.0 if lod < 2 else 15.0
    m.add([(tx - half, ty - half, BASE), (tx + half, ty - half, BASE),
           (tx + half, ty + half, BASE), (tx - half, ty + half, BASE),
           (tx - half, ty - half, box_top), (tx + half, ty - half, box_top),
           (tx + half, ty + half, box_top), (tx - half, ty + half, box_top)],
          [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7),
           (4, 5, 6, 7)], stone)
    # Round stair turret on the south-west corner.
    cx, cy, r = tx - half + .3, ty - half + .3, 1.35
    sides = (12, 8, 6)[lod]
    turret = [(cx + r * math.cos(math.tau * i / sides),
               cy + r * math.sin(math.tau * i / sides)) for i in range(sides)]
    m.add([(x, y, BASE) for x, y in turret]
          + [(x, y, box_top - 2.0) for x, y in turret],
          [(i, (i + 1) % sides, sides + (i + 1) % sides, sides + i)
           for i in range(sides)] + [tuple(range(sides)),
                                     tuple(range(sides, 2 * sides))], stone)
    # Broken top: a jagged ring of blocks, not a flat cap.
    if lod == 0:
        for i in range(8):
            a = math.tau * i / 8
            bx, by = tx + 2.9 * math.cos(a), ty + 2.9 * math.sin(a)
            m.block(bx, by, box_top - .4, .9, .9, .8 + .5 * (i % 3), soot)
    # Tall arched opening in the tower (the photograph shows the tower void).
    if lod < 2:
        pointed_panel(m, tx, ty - half - .03, 1, 0, 0, -1, 3.0, 2.2, 8.0, void)
    # Nave windows: a large pointed south window and smaller side voids.
    if lod < 2:
        pointed_panel(m, 2.0, -11.32, 1, 0, 0, -1, 1.2, 2.8, 6.0, void)
        pointed_panel(m, -6.0, -11.32, 1, 0, 0, -1, 1.5, 1.6, 4.2, void)
        pointed_panel(m, 6.0, 6.42, 1, 0, 0, 1, 1.5, 1.8, 4.6, void)
        pointed_panel(m, -7.0, 7.44, 1, 0, 0, 1, 1.4, 1.7, 4.0, void)
    # The south porch / chapel projection: a lower wall with an opening.
    if lod == 0:
        pointed_panel(m, -1.0, 11.34, 1, 0, 0, 1, 1.0, 2.0, 4.5, void)


if __name__ == "__main__":
    export("oradour-church", SIZE, build)
