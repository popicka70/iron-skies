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

Round-2 correction (orchestrator review): round 1 read as a small intact
white box.  The stone is now fire-blackened (dark warm grey-brown, judged in
the game capture), every wall edge is broken into stepped heads with a soot
band on top, the nave floor is dark rubble and the open top is unmistakable.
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


# The martyr village around the church: 17 OSM ways tagged `historic=ruins`
# within 85 m (way ids in the docstring), in the same model frame.  Their
# footprints are the burned-out houses of the street the SS drove the men
# through on 10 June 1944; the shells are the roofless wall stumps visible in
# the public-domain photographs.  Only ways tagged as ruins are modelled.
RUINS = [
    ("712161594", "", [
        (-5.1, 7.6), (-5.0, 11.3), (1.1, 24.8), (-6.1, 32.0), (-18.9, 11.7),
        (-9.5, 7.4),
    ]),
    ("1139564849", "Presbytere", [
        (-9.2, -6.2), (-4.1, -6.1), (-3.9, -11.3), (-5.3, -15.5), (-20.7, -25.5),
        (-26.1, -16.5), (-13.4, -8.2),
    ]),
    ("712161608", "", [
        (34.5, 24.7), (30.7, 28.5), (29.4, 27.4), (26.0, 31.0), (24.3, 29.5),
        (21.4, 32.6), (19.9, 31.7), (12.2, 39.1), (10.4, 37.8), (8.8, 39.5),
        (3.2, 33.6), (6.4, 30.5), (4.0, 25.2), (5.9, 20.3), (12.3, 14.6),
        (16.2, 19.1), (10.2, 24.1), (12.0, 26.1), (17.0, 21.9), (19.9, 24.4),
        (23.4, 23.0), (17.9, 18.0), (20.0, 15.8), (21.3, 16.5), (23.6, 14.0),
    ]),
    ("1159267071", "Halles", [
        (28.3, 9.9), (31.3, 6.1), (42.1, 14.6), (39.1, 18.4),
    ]),
    ("225101121", "", [
        (-47.2, -8.9), (-37.8, -14.3), (-27.8, 3.5), (-24.0, 2.0), (-23.6, 3.0),
        (-29.2, 5.9), (-38.5, -9.6), (-44.9, -5.3),
    ]),
    ("1139564844", "", [
        (-28.7, 16.7), (-35.6, 10.6), (-45.3, 19.9), (-39.2, 25.5),
    ]),
    ("1139564845", "", [
        (-47.5, 14.9), (-41.5, 11.6), (-43.1, 6.5), (-45.1, 4.3), (-51.5, 9.2),
    ]),
    ("225101120", "", [
        (-56.4, -3.0), (-49.2, 7.5), (-45.1, 4.3), (-43.1, 6.5), (-39.3, 3.5),
        (-47.2, -8.9),
    ]),
    ("712161580", "", [
        (18.7, 42.5), (22.1, 47.0), (29.9, 41.3), (26.6, 37.2),
    ]),
    ("1139564826", "", [
        (38.4, -17.5), (43.9, -8.0), (55.8, -15.0), (51.5, -24.7),
    ]),
    ("1139564827", "", [
        (43.9, -8.0), (52.8, 3.1), (63.2, -4.3), (55.8, -15.0),
    ]),
    ("712161595", "", [
        (61.1, 45.5), (58.6, 55.9), (40.8, 39.7), (42.6, 38.3), (38.7, 34.6),
        (34.5, 37.6), (30.1, 34.2), (43.2, 25.4),
    ]),
    ("271770013", "Grange Milord", [
        (49.8, 32.8), (56.0, 39.7), (48.8, 47.0), (40.8, 39.7),
    ]),
    ("712325202", "", [
        (51.4, 51.6), (42.8, 62.4), (32.9, 56.2), (37.6, 50.4), (43.8, 45.1),
    ]),
    ("1159267068", "Grange Bouchoule", [
        (14.6, -65.8), (19.2, -75.6), (34.4, -64.9), (28.4, -58.8),
    ]),
    ("712161579", "", [
        (-17.2, 73.7), (-19.2, 63.0), (-23.2, 63.9), (-21.1, 74.5),
    ]),
    ("712325197", "", [
        (31.0, 75.2), (29.8, 78.5), (17.3, 73.2), (22.4, 63.8), (30.3, 67.3),
        (28.9, 70.6), (26.0, 69.3), (24.5, 72.3),
    ]),
]

# Deterministic broken wall heads for the village shells, metres above grade.
RUIN_TOPS = (2.2, 1.3, 2.8, 1.7, 2.5, 1.1, 2.0, 1.5)

# Deterministic broken-masonry profile: each edge is split into segments whose
# heads step up and down around the edge's mean top.
STEPS = (-0.0, -0.9, 0.35, -0.45, 0.75, -0.25, 0.15, -1.15, 0.5, -0.6)


def signed_area(ring):
    return sum(ring[i][0] * ring[(i + 1) % len(ring)][1]
               - ring[(i + 1) % len(ring)][0] * ring[i][1]
               for i in range(len(ring)))


def orient(ring):
    return list(ring) if signed_area(ring) < 0 else list(reversed(ring))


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


def wall_strip(m, a, b, nx, ny, top, mat, soot, soot_h=0.8):
    """One broken wall segment with a fire-blackened upper band."""
    ai = (a[0] - nx * .8, a[1] - ny * .8)
    bi = (b[0] - nx * .8, b[1] - ny * .8)
    body = max(BASE + .4, top - soot_h) if soot_h > 0.0 else top
    m.add([(a[0], a[1], BASE), (b[0], b[1], BASE),
           (bi[0], bi[1], BASE), (ai[0], ai[1], BASE),
           (a[0], a[1], body), (b[0], b[1], body),
           (bi[0], bi[1], body), (ai[0], ai[1], body)],
          [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4),
           (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], mat)
    if soot_h <= 0.0:
        return
    # soot band on the broken head
    m.add([(a[0], a[1], body), (b[0], b[1], body),
           (bi[0], bi[1], body), (ai[0], ai[1], body),
           (a[0], a[1], top), (b[0], b[1], top),
           (bi[0], bi[1], top), (ai[0], ai[1], top)],
          [(0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4),
           (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], soot)



def ruin_shell(m, ring, seed, lod, stone, soot, floor):
    """A roofless wall stump on a mapped `historic=ruins` footprint."""
    if lod >= 2 or len(ring) < 4:
        return
    ring = orient(list(ring))
    n = len(ring)
    # Earthy rubble floor so the shell does not read as a black hole.
    m.add([(x, y, 0.04) for x, y in ring], [tuple(range(n))], floor)
    cx, cy = sum(p[0] for p in ring) / n, sum(p[1] for p in ring) / n
    segs = 2 if lod == 0 else 1
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        ux, uy = b[0] - a[0], b[1] - a[1]
        l = math.hypot(ux, uy) or 1.0
        nx, ny = uy / l, -ux / l
        if (a[0] - cx) * nx + (a[1] - cy) * ny < 0:
            nx, ny = -nx, -ny
        top = RUIN_TOPS[(seed + i) % len(RUIN_TOPS)]
        for k in range(segs):
            t0, t1 = k / segs, (k + 1) / segs
            p = (a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0)
            q = (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)
            h = top + (STEPS[(i * 3 + k + seed) % len(STEPS)] * .45)
            wall_strip(m, p, q, nx, ny, max(0.8, h), stone, soot, 0.0)


def build(mesh, lod):
    stone = material("Oradour scorched stone", (.155, .130, .105), .96)
    soot = material("Oradour soot", (.060, .052, .044), .97)
    void = material("Oradour window voids", (.022, .022, .026), .98,
                    double_sided=True)
    earth = material("Oradour earth floor", (.095, .080, .062), .98)
    rubble = material("Oradour rubble", (.125, .112, .095), .97)
    ruin_stone = material("Oradour village stone", (.170, .150, .125), .96)
    ruin_floor = material("Oradour village rubble floor", (.115, .100, .080),
                          .98, double_sided=True)
    m = mesh

    ring = orient(RING)
    n = len(ring)
    cx, cy = sum(p[0] for p in ring) / n, sum(p[1] for p in ring) / n

    # Earth floor and fallen vault inside the roofless walls.
    m.add([(x, y, -0.5) for x, y in ring] + [(x, y, 0.0) for x, y in ring],
          [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)]
          + [tuple(reversed(range(n))), tuple(range(n, 2 * n))], earth)

    # Wall band, each edge broken into stepped segments with its own head.
    segs = (4, 2, 1)[lod]
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        ux, uy = b[0] - a[0], b[1] - a[1]
        l = math.hypot(ux, uy) or 1.0
        nx, ny = uy / l, -ux / l
        if (a[0] - cx) * nx + (a[1] - cy) * ny < 0:
            nx, ny = -nx, -ny
        top = TOPS[i] if lod < 2 else 6.5
        for k in range(segs):
            t0, t1 = k / segs, (k + 1) / segs
            p = (a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0)
            q = (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)
            h = top + STEPS[(i * segs + k) % len(STEPS)]
            wall_strip(m, p, q, nx, ny, max(2.0, h), stone, soot)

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
    cx2, cy2, r = tx - half + .3, ty - half + .3, 1.35
    sides = (12, 8, 6)[lod]
    turret = [(cx2 + r * math.cos(math.tau * i / sides),
               cy2 + r * math.sin(math.tau * i / sides)) for i in range(sides)]
    m.add([(x, y, BASE) for x, y in turret]
          + [(x, y, box_top - 2.0) for x, y in turret],
          [(i, (i + 1) % sides, sides + (i + 1) % sides, sides + i)
           for i in range(sides)] + [tuple(range(sides)),
                                     tuple(range(sides, 2 * sides))], stone)
    # Broken top: a jagged ring of blocks, not a flat cap.
    if lod == 0:
        for i in range(10):
            a = math.tau * i / 10
            bx, by = tx + 2.9 * math.cos(a), ty + 2.9 * math.sin(a)
            m.block(bx, by, box_top - .5, .95, .95,
                    .9 + .6 * ((i * 7) % 3), soot)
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
        # Fallen vault and roof rubble on the nave floor, deterministic.
        for i in range(18):
            rx = -4.5 + ((i * 37) % 100) / 100.0 * 11.0
            ry = -8.5 + ((i * 61) % 100) / 100.0 * 16.5
            if math.hypot(rx - tx, ry - ty) < 4.0:
                continue
            w = .8 + ((i * 13) % 100) / 100.0 * 1.5
            d = .6 + ((i * 29) % 100) / 100.0 * 1.2
            h = .25 + ((i * 17) % 100) / 100.0 * .9
            m.block(rx, ry, 0.0, w, d, h, rubble)

    # The burned-out houses of the village street around the church.
    for seed, (_osm_id, _name, ruin) in enumerate(RUINS):
        ruin_shell(m, ruin, seed, lod, ruin_stone, soot, ruin_floor)


if __name__ == "__main__":
    export("oradour-church", SIZE, build)
