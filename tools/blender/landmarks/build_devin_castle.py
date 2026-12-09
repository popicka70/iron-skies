"""Devin Castle (Devinsky hrad) on its Danube-Morava cliff spur, 1944 state: a ruin (spec 0010 R24).

way/722938329 in the pinned Slovakia extract: the 516.4 x 241.8 m castle outline (bearing
300.8 deg) at the confluence of the Danube and Morava west of Bratislava.  The Upper Castle
(Horny hrad) crowns the rock spur at the +X (west-north-west) end, the Middle Castle with the
Garay palace sits on the hill top, and the long Lower Castle runs down the ridge to the
east-south-east tip.  The plan of every standing element is the OpenStreetMap wall, ruin and
palace areas inside the ring (tools/mapgen/bake_landmark_frame_data.py writes
devin_castle_data.py): the Upper Castle walls with their arched northern bastion, the Garay
palace (way/60846890), the Middle Castle ramparts, the 11th-century rotunda and Great
Moravian church foundations, and the Maiden Tower (Panenska vezha, way/723072067).

1944 state (Wikipedia, Devin Castle): Napoleon's troops blew the fortress up in 1809 and it
stood as a romantic ruin ever after; only the archaeological work of the 1930s onward and
the post-war conservation touched it.  So the model keeps weathered, roofless medieval and
Renaissance walls with broken crests -- NO tourist pavilions, interpretive roofs, metal
walkways or modern gate buildings -- and the slender octagonal Maiden Tower on its own rock
pinnacle.

Ground: model z = 0 is the sampled terrain at GRADE (60, 40) (188.6 m MSL).  The installed
30 m height stack smears the narrow Upper Castle spur (the OSM peak node sits on a 158 m
slope), so ``uplift`` raises that crag by up to 24 m and ``rock_field`` adds the stepped
limestone plate on top of it; everywhere else the plate is a low bank under the walls.  The
Maiden Tower pinnacle is a separate stratified column rising ~21 m from the slope.  Every
footing is 3.5 m under the *sampled* ground and every rock fringe is buried 0.9 m, so nothing
floats and nothing pokes through.
"""

import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import devin_castle_data as D  # noqa: E402
from landmark_mesh import export, material  # noqa: E402
from ruin_kit import (Site, ccw, hash01, make_crest, merlons, poly, ring_distance,  # noqa: E402
                      shell, smooth, strip_wall, vnoise)

SIZE = D.SIZE
GRADE = D.GRADE
RING = [tuple(p) for p in D.RING]
RIM_W = 7.0
CITADEL = (236.0, 52.0)           # Upper Castle centre
MAIDEN = (239.1, 119.0)           # Panenska vezha (OSM octagon)


def hill(x, y, r=75.0):
    return smooth(1.0 - math.hypot(x - CITADEL[0], y - CITADEL[1]) / r)


def uplift(x, y):
    """Authored lift of the Upper Castle spur that the 30 m height stack smears away."""
    return 24.0 * math.exp(-(((x - CITADEL[0]) / 40.0) ** 2 + ((y - CITADEL[1]) / 46.0) ** 2))


def raw_plate(x, y):
    d, inside = ring_distance(RING, x, y)
    base = 2.0 + 1.4 + 6.0 * hill(x, y)
    lip = base * (0.8 + 0.4 * vnoise(x, y, 23.0, 9))
    fill = smooth((1.0 - math.hypot(x - CITADEL[0], y - CITADEL[1]) / 52.0) * 2.0)
    if inside:
        return max(base * fill, lip * smooth(1.0 - d / RIM_W))
    span = min(max(1.25 * lip + 3.0, 8.0), 30.0)
    return lip * (1.0 - smooth(d / span))


SITE = Site(D, raw_plate, uplift)
surf, base_fn, GROUND = SITE.surf, SITE.base_fn, SITE.ground

# ------------------------------------------------------------------ plan data (OSM way ids)

UPPER_WALLS = (721570671, 721570661, 721570672, 721570677, 721570678, 1503596636,
               1503596645, 1503596647, 60846913, 60846898, 60846922, 60846902, 1504263182,
               1504729961)
MIDDLE_WALLS = (1504263175, 1504263176, 1504263177, 1504263178, 1504263179, 114806630,
                60846895, 60846909)
LOWER_WALLS = (60846886, 60846905, 60846906, 60846912, 60846916, 251863053, 60846893)
LOW_WALLS = (256501760, 256501761, 256501762, 60846911, 60846917)
FOUNDATIONS = (60846894, 60846900, 60846883, 60846889, 60846897, 60846914, 60846924,
               1504263167, 1504263168)
ALL_WALLS = UPPER_WALLS + MIDDLE_WALLS + LOWER_WALLS


class K:
    def __init__(self, m, lod):
        self.m, self.lod = m, lod
        self.wall = (material("Devin weathered limestone ashlar", (.36, .34, .28), .94),
                     material("Devin sun-bleached limestone", (.41, .39, .32), .94),
                     material("Devin grey rubble masonry", (.31, .29, .25), .95))
        self.trim = material("Devin dressed limestone reveals", (.44, .41, .34), .90)
        self.top = material("Devin weathered wall head", (.27, .25, .21), .97)
        self.soot = material("Devin fire-blackened stone", (.11, .105, .095), .97)
        self.turf = material("Devin hill turf", (.17, .20, .10), .98)
        self.ledge = material("Devin limestone ledge", (.28, .26, .22), .97)
        self.light = material("Devin pale limestone strata", (.34, .32, .27), .95)
        self.dark = material("Devin shadowed limestone strata", (.21, .20, .17), .98)
        self.rubble = material("Devin fallen masonry", (.29, .27, .22), .97)
        self.mats = (self.wall, self.top, self.trim)


def rock(k):
    SITE.rock(k, (-296.0, 302.0, -150.0, 154.0), (k.turf, k.ledge, k.light, k.dark),
              steps=(5.0, 10.0, 22.0), salt=5)


SHELL_IDS = (60846890,)


def walls(k):
    avoid = [SITE.plain_ring(w) for w in SHELL_IDS]
    SITE.prisms(k, UPPER_WALLS, 9.5, 0.35, 0.40, 0.9, True, 13, avoid=avoid)
    SITE.prisms(k, MIDDLE_WALLS, 7.5, 0.35, 0.45, 0.9, True, 29, avoid=avoid)
    SITE.prisms(k, LOWER_WALLS, 4.5, 0.30, 0.60, 0.8, False, 43, avoid=avoid)
    SITE.prisms(k, LOW_WALLS, 2.2, 0.30, 0.30, 0.5, False, 57, avoid=avoid)
    # the long curtain that ran down the south-west cliff to the Maiden Tower
    SITE.prisms(k, (60846901,), 5.0, 0.45, 0.55, 0.8, False, 71, avoid=avoid)


def pinnacle(k):
    """The isolated limestone pinnacle under the Maiden Tower: a stratified, terraced column."""
    cx, cy = MAIDEN
    g = GROUND.dem(cx, cy)
    tiers = ((-8.0, 11.5), (0.0, 8.4), (4.0, 8.9), (8.0, 6.3), (12.0, 6.9), (16.0, 4.7),
             (19.5, 5.1), (22.0, 3.8), (23.2, 3.8))
    n = 11
    rings = []
    for t, (dz, r) in enumerate(tiers):
        pts = []
        for i in range(n):
            a = math.tau * i / n + 0.35 + 0.18 * (hash01(t * 5 + i * 11 + 2) - 0.5)
            rr = r * (0.68 + 0.5 * hash01(t * 17 + i * 3 + 9))
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a), g + dz))
        rings.append(pts)
    lod = k.lod
    use = (range(len(tiers)), (0, 1, 3, 5, 8), (0, 3, 8))[lod]
    use = list(use)
    for a_, b_ in zip(use, use[1:]):
        mat = k.light if a_ % 2 == 0 else k.dark
        if lod == 2:
            mat = k.ledge
        lo, hi = rings[a_], rings[b_]
        for i in range(n):
            j = (i + 1) % n
            poly(k.m, [lo[i], lo[j], hi[j], hi[i]], mat,
                 ((lo[j][1] - lo[i][1]), -(lo[j][0] - lo[i][0]), 0))
    top = rings[use[-1]]
    poly(k.m, top, k.ledge, (0, 0, 1))
    return g + tiers[-1][0]


def maiden_tower(k, z_top):
    cx, cy = MAIDEN
    n = 8
    R = 1.55                  # 2.8-3 m across (hrady-zamky.sk / Bratislava City Museum: 2.8 m x 4.88 m)
    ring = [(cx + R * math.cos(math.tau * (i + 0.5) / n), cy + R * math.sin(math.tau * (i + 0.5) / n))
            for i in range(n)]
    ring = ccw(ring)
    fz = z_top
    H = 5.0

    def top_fn(x, y):
        a = math.atan2(y - cy, x - cx)
        return fz + H - 0.45 * smooth(0.5 + 0.5 * math.sin(3 * a + 1.0)) - 0.2 * hash01(int(a * 9) + 3)

    def base(x, y):
        return z_top - 2.0           # keyed into the pinnacle's top plate

    extra = {}
    if k.lod < 2:
        L = math.dist(ring[2], ring[3])
        extra[2] = [{"u": L / 2, "w": 0.42, "sill": fz + 2.4, "head": fz + 3.7,
                     "kind": "pointed", "rise": 0.35, "lintel": True}]
        extra[6] = [{"u": L / 2, "w": 0.36, "sill": fz + 1.8, "head": fz + 3.0, "kind": "rect"}]
    shell(k.m, ring, 0.55, base, top_fn, k.mats, floor_z=fz, storeys=(), lod=k.lod, seed=211,
          extra=extra, sockets=(), min_edge=99.0)
    if k.lod == 0:
        merlons(k.m, ring, top_fn, k.top, spacing=0.9, w=0.5, h=0.65, d=0.34, keep=0.8,
                seed=19, min_height=0.0, min_edge=0.8)


def citadel(k):
    """Upper Castle keep: a pentagonal stump on the thick south-west mass, ruined crest."""
    cx, cy, R = 236.0, 41.0, 5.3
    n = 5
    ring = ccw([(cx + R * math.cos(math.tau * i / n + 0.4), cy + R * math.sin(math.tau * i / n + 0.4))
                for i in range(n)])
    fz = surf(cx, cy)
    top = make_crest(surf, 15.0, 233, broken=0.30, ragged=1.0, scale=9.0, min_h=9.5)
    extra = {}
    if k.lod < 2:
        L = math.dist(ring[1], ring[2])
        extra[1] = [{"u": L / 2, "w": 1.3, "sill": fz + 4.6, "head": fz + 7.2, "kind": "round",
                     "rise": 0.7, "lintel": True}]
        for e, z in ((3, 6.0), (4, 9.5), (0, 11.5)):
            L = math.dist(ring[e], ring[(e + 1) % n])
            extra[e] = [{"u": L / 2, "w": 0.45, "sill": fz + z, "head": fz + z + 1.6, "kind": "rect"}]
    shell(k.m, ring, 2.0, base_fn, top, k.mats, floor_z=fz, storeys=(), lod=k.lod, seed=223,
          extra=extra, sockets=(fz + 4.8, fz + 9.2), min_edge=99.0)


def casemate_arcade(k):
    """Round-arched casemate arcade inside the arched northern bastion of the Upper Castle."""
    if k.lod == 2:
        return
    c = (236.5, 49.0)
    arc = [(225.8, 58.4), (228.5, 61.2), (230.8, 64.0), (234.1, 67.9), (237.3, 68.3),
           (239.6, 68.2), (242.9, 65.5), (245.4, 62.2)]
    inner = [(c[0] + (x - c[0]) * 0.80, c[1] + (y - c[1]) * 0.80) for x, y in arc]
    top = make_crest(surf, 5.6, 259, broken=0.45, ragged=0.7, min_h=3.0)
    fz = SITE.floor_of(inner)
    for i in range(len(inner) - 1):
        a, b = inner[i], inner[i + 1]
        L = math.dist(a, b)
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        rx, ry = uy * 0.55, -ux * 0.55            # right of travel = outer face
        oa, ob = (a[0] + rx, a[1] + ry), (b[0] + rx, b[1] + ry)
        ia, ib = (a[0] - rx, a[1] - ry), (b[0] - rx, b[1] - ry)
        ops = [{"u": L / 2, "w": max(1.4, L - 1.6), "sill": fz + 0.02, "head": fz + 3.9,
                "kind": "round", "rise": max(1.4, L - 1.6) / 2, "lintel": hash01(i * 5 + 3) > 0.25}]
        strip_wall(k.m, oa, ob, ia, ib, base_fn, top, k.mats, openings=ops, lod=k.lod,
                   seed=270 + i, solid_cap=True)


def morava_gate(k):
    """The Morava Gatehouse on the neck between the Upper and Lower Castle."""
    cx, cy = 206.0, 67.0
    ring = ccw([(cx - 4.2, cy - 6.5), (cx + 4.2, cy - 6.5), (cx + 4.2, cy + 6.5),
                (cx - 4.2, cy + 6.5)])
    fz = SITE.floor_of(ring)
    top = make_crest(surf, 8.5, 241, broken=0.45, ragged=0.9)
    extra = {}
    if k.lod < 2:
        # passage along X; the ring is CCW from the lower-left corner, so edge 0 faces -Y,
        # edge 1 faces +X, edge 2 +Y and edge 3 -X
        for e in (1, 3):
            L = math.dist(ring[e], ring[(e + 1) % 4])
            extra[e] = [{"u": L / 2, "w": 3.2, "sill": fz + 0.02, "head": fz + 4.4,
                         "kind": "round", "rise": 1.6, "lintel": True}]
    storeys = () if k.lod == 2 else ((5.4, 7.0, "rect", 0.5, 3.5, 0.3),)
    shell(k.m, ring, 1.7, base_fn, top, k.mats, floor_z=fz, storeys=storeys, lod=k.lod,
          seed=245, extra=extra, min_edge=3.4)


def palace_and_chapel(k):
    # Renaissance/Gothic Garay palace on the Middle Castle: roofless window walls
    st = ((2.0, 3.9, "pointed", 1.1, 3.6, 0.30), (6.0, 8.6, "pointed", 1.2, 3.6, 0.25),
          (9.6, 11.2, "rect", 1.0, 3.6, 0.45))
    ring, fz, _ = SITE.shell_at(k, 60846890, 1.7, 12.0, st, 253, broken=0.58, ragged=1.1,
                                sockets=(1.0, 4.6, 8.4), scale=12.0, min_edge=4.5)
    if k.lod < 2:
        SITE.piers(k, ring, 2, 5)
    # the 11th-century rotunda: a ring of low wall stumps
    SITE.shell_at(k, 60846888, 1.0, 3.0, (), 263, broken=0.60, ragged=0.5, min_edge=99.0)
    return ring


def rampart_towers(k):
    """Round bastions mapped on the ring at the Lower Castle tips and the ESE gate."""
    for i, (cx, cy, R, H, seed) in enumerate(((-254.3, 0.0, 4.4, 6.5, 271),
                                              (-241.6, 22.5, 3.6, 5.5, 277),
                                              (141.5, -116.2, 3.8, 6.0, 283))):
        n = 10
        ring = ccw([(cx + R * math.cos(math.tau * j / n), cy + R * math.sin(math.tau * j / n))
                    for j in range(n)])
        fz = SITE.floor_of(ring)
        top = make_crest(surf, H, seed, broken=0.5, ragged=0.7, scale=7.0, min_h=2.6)
        shell(k.m, ring, 1.3, base_fn, top, k.mats, floor_z=fz, storeys=(), lod=k.lod, seed=seed,
              min_edge=99.0)


def foundations(k):
    steps = (2.2, 4.0, 8.0)
    for wid in FOUNDATIONS:
        H = 0.9 if wid != 1504263168 else 1.3
        SITE.low_prism(k, wid, H, 300 + wid % 31, broken=0.5, ragged=0.35, min_h=0.45,
                       lift=0.3, top_mat=k.soot if wid % 3 == 0 else k.top, steps=steps)


def rubble_fields(k):
    mid = SITE.plain_ring(723072065)
    up = SITE.plain_ring(60846884)
    SITE.rubble_in(k, mid, 14, 5, [SITE.plain_ring(60846890)])
    SITE.rubble_in(k, up, 10, 9, [])
    if k.lod == 2:
        return
    from ruin_kit import rubble
    for i, (x, y) in enumerate(((-200.0, 40.0), (-120.0, -62.0), (-40.0, -90.0), (20.0, 100.0),
                                (150.0, 15.0), (210.0, 50.0), (225.0, 90.0))):
        rubble(k.m, x, y, 3.0, 1.7, surf, k.rubble, k.trim, seed=900 + i, lod=k.lod)


def build(m, lod):
    k = K(m, lod)
    stages = [rock, walls]
    for stage in stages:
        _run(stage, k, m, lod)
    zt = _pin(k, m, lod)
    _run(lambda kk: maiden_tower(kk, zt), k, m, lod, "maiden_tower")
    for stage in (citadel, casemate_arcade, morava_gate, palace_and_chapel, rampart_towers, foundations,
                  rubble_fields):
        _run(stage, k, m, lod)


def _pin(k, m, lod):
    before = sum(len(f) - 2 for f in m.faces)
    z = pinnacle(k)
    if os.environ.get("RUIN_STATS"):
        print(f"  LOD{lod} pinnacle: {sum(len(f) - 2 for f in m.faces) - before} tris")
    return z


def _run(stage, k, m, lod, name=None):
    before = sum(len(f) - 2 for f in m.faces)
    stage(k)
    if os.environ.get("RUIN_STATS"):
        print(f"  LOD{lod} {name or stage.__name__}: {sum(len(f) - 2 for f in m.faces) - before} tris")


if __name__ == "__main__":
    export("devin-castle", SIZE, build, grade=GRADE)
