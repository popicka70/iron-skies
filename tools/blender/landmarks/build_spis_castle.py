"""Spis Castle (Spisky hrad) on its travertine crag, 1944 state: a roofless ruin (spec 0010 R24).

way/219698596 in the pinned Slovakia extract: the 437.7 x 161.9 m compound outline (bearing
13.7 deg) of Central Europe's largest castle site, with the Upper Castle on the summit at the
+X (north-north-east) end, the Middle Castle on the saddle and the huge Lower (Outer) Bailey
towards -X.  Plan of every standing element is taken from the OpenStreetMap wall, gate and
tower areas inside the ring (tools/mapgen/bake_landmark_frame_data.py writes
spis_castle_data.py): the 1445 Iskra fort, the 1st/2nd/3rd gates, the C13 Upper Castle walls,
the Romanesque palace, the Gothic chapel, the Renaissance palace and the round Romanesque
donjon (way/427851572, 13 m across).

1944 state (Wikipedia, Spis Castle; UNESCO 1993 nomination): the castle burned in 1780 after
the Csaky family left it and stood as a roofless ruin until the post-war conservation of the
1960s-70s.  So the model has NO roofs, NO sheet-metal, NO museum or restaurant annexes (the
mapped pub, toilets and viewing platform are modern and are removed with the generic
buildings inside the ring): window-walls with open sky behind them, broken crests, charred
beam sockets, fallen masonry and open courts.

Ground: model z = 0 is the sampled terrain at GRADE (40, 0) (596.6 m MSL).  The baked 10 m
grid of the installed 30 m height stack carries the hill; ``rock_field`` adds a stepped,
stratified travertine plate that is >= 0.6 m proud inside the Upper/Middle Castle, raised
into a crag lip up to ~9 m on the Upper Castle flanks, falls to the ground in terraced faces
and is buried 0.9 m below the terrain at its fringe.  Every wall rises from a footing 3.5 m
under the sampled ground, so nothing floats.
"""

import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import spis_castle_data as D  # noqa: E402
from landmark_mesh import export, material  # noqa: E402
from ruin_kit import (Site, _box, hash01, make_crest, offset_inward, ring_distance,  # noqa: E402
                      smooth, strip_wall, vnoise)

SIZE = D.SIZE
GRADE = D.GRADE
RING = [tuple(p) for p in D.RING]
RIM_W = 7.0


def lip_base(x):
    """Platform height over the sampled ground: a low bank on the Lower Bailey, the raised
    travertine summit platform (+9.6 m, ~634 m MSL) under the Upper Castle."""
    return 2.4 + 1.2 + 6.0 * smooth((x - 55.0) / 60.0)


def raw_plate(x, y):
    d, inside = ring_distance(RING, x, y)
    base = lip_base(x)
    lip = base * (0.8 + 0.4 * vnoise(x, y, 23.0, 5))
    fill = smooth((x - 25.0) / 30.0)              # courts raised on the Middle/Upper Castle
    if inside:
        return max(base * fill, lip * smooth(1.0 - d / RIM_W))
    span = min(max(1.25 * lip + 3.0, 8.0), 28.0)
    return lip * (1.0 - smooth(d / span))


SITE = Site(D, raw_plate)
surf, base_fn = SITE.surf, SITE.base_fn


# ------------------------------------------------------------------ plan data (OSM way ids)

LOWER = (1559841230, 1559841231, 1559841232, 1559841234)          # C15 Lower Bailey curtain
MIDDLE = (112672677, 112672650, 112672681, 1559841224, 1559841225, 1559841226)
UPPER = (112672659, 1559860585, 1559860588, 1559860590, 1559860591, 1559860592,
         1559860593, 1559860594, 1559860595, 1559860589, 1559860583, 1559879120)
LOW = (1559860599, 1559860600, 1559860601, 1560126747, 1556693359, 658862370, 658862371,
       658862372, 658862373, 658862374, 658862369, 1560006947, 1560006948, 1559860596)
ALL_WALLS = LOWER + MIDDLE + UPPER


class K:
    def __init__(self, m, lod):
        self.m, self.lod = m, lod
        self.wall = (material("Spis weathered travertine ashlar", (.39, .36, .28), .94),
                     material("Spis sun-bleached travertine ashlar", (.44, .41, .33), .94),
                     material("Spis grey-cream limestone ashlar", (.35, .33, .27), .94))
        self.trim = material("Spis dressed limestone reveals", (.47, .44, .35), .90)
        self.top = material("Spis weathered wall head", (.29, .27, .21), .97)
        self.soot = material("Spis fire-blackened stone", (.12, .11, .095), .97)
        self.turf = material("Spis hill turf", (.17, .20, .10), .98)
        self.ledge = material("Spis travertine ledge", (.32, .29, .23), .97)
        self.light = material("Spis pale travertine strata", (.38, .35, .28), .95)
        self.dark = material("Spis shadowed travertine strata", (.25, .23, .18), .98)
        self.rubble = material("Spis fallen masonry", (.31, .28, .22), .97)
        self.mats = (self.wall, self.top, self.trim)


def rock(k):
    SITE.rock(k, (-256.0, 262.0, -116.0, 118.0), (k.turf, k.ledge, k.light, k.dark),
              steps=(5.0, 10.0, 22.0), salt=3)


SHELL_IDS = (1559841229, 112672636, 112672665, 112672676, 1559841227, 1559841228, 1559860581,
             1559860587, 1559870000, 112672671, 112672638, 1559860598, 427851572)


def walls(k):
    avoid = [SITE.plain_ring(w) for w in SHELL_IDS]
    SITE.prisms(k, LOWER, 8.0, 0.0, 0.55, 1.0, True, 11, avoid=avoid)
    SITE.prisms(k, MIDDLE, 9.0, 0.30, 0.50, 1.0, True, 23, avoid=avoid)
    SITE.prisms(k, UPPER, 10.5, 0.40, 0.40, 0.9, True, 37, avoid=avoid)
    SITE.prisms(k, LOW, 2.4, 0.30, 0.30, 0.5, False, 51, avoid=avoid)


def towers_and_gates(k):
    # four gate towers with real passages (1st gate, 3rd gate, lower and middle gates)
    for wid, thick, H, seed in ((1559841229, 1.8, 12.5, 7), (112672636, 1.9, 11.0, 13),
                                (112672665, 1.6, 9.0, 19), (112672676, 1.6, 9.0, 29)):
        SITE.gate_shell(k, wid, thick, H, seed, ALL_WALLS)
    # small gate stubs
    for wid, H, seed in ((1559841223, 4.8, 31), (1559860586, 5.4, 37), (1559860584, 4.2, 41)):
        SITE.low_prism(k, wid, H, seed, broken=0.4, ragged=0.6, min_h=1.6)
    # residential towers C13/C15 (hollow, roofless, slits and wide lights)
    st = ((3.1, 4.6, "rect", 0.5, 3.4, 0.25), (7.4, 9.4, "round", 1.0, 3.6, 0.3),
          (11.4, 13.4, "round", 1.0, 3.6, 0.4))
    SITE.shell_at(k, 1559841227, 1.9, 15.5, st, 43, broken=0.55)
    SITE.shell_at(k, 1559841228, 1.9, 15.0, st, 47, broken=0.5)
    SITE.shell_at(k, 1559860581, 1.5, 15.0, st, 53, broken=0.45, min_edge=4.0)
    SITE.shell_at(k, 1559860587, 1.4, 7.5, st[:1], 59, broken=0.4, min_edge=4.0)
    # the round-ended Romanesque barbican bastion on the south approach, with its passage
    SITE.gate_shell(k, 1559870000, 1.9, 7.5, 61, ALL_WALLS, w=3.0, head=4.2, rise=1.5)


def iskra_fort(k):
    for wid in (1559870001, 1559870002):
        SITE.low_prism(k, wid, 3.6, 71 + wid % 13, broken=0.7, ragged=0.7, grow_by=0.2,
                       plain=False, steps=(2.2, 4.0, 8.0))
    # the mapped 1445 fort footprint (way/1559870003) is the courtyard inside those wall rings:
    # it carries fallen masonry only, so no second prism overlaps the rings
    ring = SITE.plain_ring(1559870003)
    SITE.rubble_in(k, ring, 6, 17, [], r0=1.2, r1=2.2)


def donjon(k):
    """The cylindrical Romanesque donjon: ~22 m of roofless drum, raised doorway, slits."""
    cx, cy, R, thick = 153.3, 23.5, 6.4, 3.0
    n = 14
    ring = [(cx + R * math.cos(math.tau * i / n), cy + R * math.sin(math.tau * i / n))
            for i in range(n)]
    fz = surf(cx, cy)
    top = make_crest(surf, 22.0, 97, broken=0.16, ragged=1.1, scale=9.0, min_h=14.0)
    extra = {}
    if k.lod < 2:
        door = 2          # raised round-arched entrance towards the palace
        L = math.dist(ring[door], ring[(door + 1) % n])
        extra[door] = [{"u": L / 2, "w": 1.5, "sill": fz + 6.2, "head": fz + 9.2,
                        "kind": "round", "rise": 0.9, "lintel": True}]
        for e, z in ((6, 4.0), (8, 12.0), (10, 16.0), (12, 8.0), (0, 14.0)):
            L = math.dist(ring[e], ring[(e + 1) % n])
            extra[e] = [{"u": L / 2, "w": 0.42, "sill": fz + z, "head": fz + z + 1.7,
                         "kind": "rect"}]
    from ruin_kit import shell
    shell(k.m, ring, thick, base_fn, top, k.mats, floor_z=fz, storeys=(), lod=k.lod, seed=101,
          extra=extra, sockets=(fz + 5.0, fz + 9.8, fz + 14.6), min_edge=99.0)
    if k.lod == 0:
        band_z = fz + 17.6      # remnant machicolation corbels, mostly gone
        for i in range(n * 2):
            if hash01(i * 3 + 11) > 0.55:
                continue
            a = math.tau * (i + 0.5) / (2 * n)
            _box(k.m, cx + (R + 0.18) * math.cos(a), cy + (R + 0.18) * math.sin(a),
                 a + math.pi / 2, 1.6, 0.7, band_z, band_z + 0.9, k.trim)


def palaces(k):
    lod = k.lod
    # Romanesque palace: three storeys, round-headed lights, partly collapsed gable end
    st = ((1.6, 3.2, "rect", 0.7, 4.2, 0.25), (6.3, 8.5, "round", 1.2, 4.0, 0.2),
          (10.9, 13.2, "round", 1.1, 3.6, 0.35))
    ring, fz, _ = SITE.shell_at(k, 112672671, 2.2, 15.5, st, 113, broken=0.62, ragged=1.2,
                                sockets=(0.0, 4.7, 9.4), scale=12.0)
    # Gothic chapel: tall pointed lights
    SITE.shell_at(k, 112672638, 1.3, 10.5, ((2.9, 8.0, "pointed", 1.6, 3.4, 0.15),), 127,
                  broken=0.5, min_edge=3.4)
    # Renaissance (Zapolya) palace: large roofless block with three rows of lights
    rfz0 = SITE.floor_of(SITE.plain_ring(1559860598))
    str_ = ((1.5, 3.4, "rect", 1.2, 3.4, 0.3), (5.0, 7.4, "rect", 1.3, 3.4, 0.25),
            (8.8, 11.0, "round", 1.1, 3.4, 0.4))
    rring, rfz, _ = SITE.shell_at(k, 1559860598, 1.5, 12.5, str_, 139, broken=0.55, ragged=1.1,
                                  sockets=(rfz0 + 4.2, rfz0 + 8.0), min_edge=4.0)
    if lod == 2:
        return
    # inner arcaded wing along the longest range of the Renaissance palace
    inner = offset_inward(rring, 5.8)
    best = max(range(len(rring)),
               key=lambda i: math.dist(rring[i], rring[(i + 1) % len(rring)]))
    a, b = inner[best], inner[(best + 1) % len(inner)]
    L = math.dist(a, b)
    if L > 10.0:
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        s0, s1 = 2.5, L - 2.5
        pa, pb = (a[0] + ux * s0, a[1] + uy * s0), (a[0] + ux * s1, a[1] + uy * s1)
        span = s1 - s0
        bays = max(2, int(span // 4.2))
        pitch = span / bays
        nx_, ny_ = -uy * 0.6, ux * 0.6          # +-0.6 m around the axis (left normal)
        oa, ob = (pa[0] - nx_, pa[1] - ny_), (pb[0] - nx_, pb[1] - ny_)   # outer = right
        ia, ib = (pa[0] + nx_, pa[1] + ny_), (pb[0] + nx_, pb[1] + ny_)
        fz2 = SITE.floor_of(rring)
        ops = [{"u": (q + 0.5) * pitch, "w": pitch - 1.4, "sill": fz2 + 0.02,
                "head": fz2 + 5.6, "kind": "round", "rise": (pitch - 1.4) / 2, "lintel": True}
               for q in range(bays)]
        topa = make_crest(surf, 6.6, 151, broken=0.5, ragged=0.8, min_h=3.0)
        strip_wall(k.m, oa, ob, ia, ib, base_fn, topa, k.mats, openings=ops, lod=lod,
                   seed=151, solid_cap=True)
    SITE.piers(k, ring, 3, 1)
    SITE.piers(k, rring, 5, 2)


def cistern(k):
    SITE.low_prism(k, 1559860602, 0.9, 163, broken=0.2, ragged=0.15, min_h=0.7, lift=0.2,
                   steps=(3.0, 4.0, 8.0))


def rubble_fields(k):
    ruins = SITE.plain_ring(863478334)
    avoid = [SITE.plain_ring(1559860598), SITE.plain_ring(112672671)]
    SITE.rubble_in(k, ruins, 24, 3, avoid)
    if k.lod == 2:
        return
    # breaches: rubble banks under the lower bailey walls
    from ruin_kit import rubble
    for i, (x, y) in enumerate(((-120.0, -34.0), (-60.0, -38.0), (-185.0, 40.0), (-20.0, 52.0),
                                (-135.0, 66.0), (75.0, 62.0), (50.0, -50.0))):
        rubble(k.m, x, y, 3.2, 1.8, surf, k.rubble, k.trim, seed=700 + i, lod=k.lod)


def build(m, lod):
    k = K(m, lod)
    for stage in (rock, walls, towers_and_gates, iskra_fort, donjon, palaces, cistern,
                  rubble_fields):
        before = sum(len(f) - 2 for f in m.faces)
        stage(k)
        if os.environ.get("RUIN_STATS"):
            print(f"  LOD{lod} {stage.__name__}: {sum(len(f) - 2 for f in m.faces) - before} tris")


if __name__ == "__main__":
    export("spis-castle", SIZE, build, grade=GRADE)
