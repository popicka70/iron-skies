"""Narva Hermann Castle (Hermanni linnus) — mid-1944 battle-damaged state, Estonia (spec 0010 R20a).

13th-16th century Danish / Livonian Order fortress on the steep western limestone
bluff overlooking the Narva River directly opposite Ivangorod Fortress. Dominated by
the massive buff-limestone Convent Quadrangle, the 51 m square white-plastered Tall
Hermann (Pikk Hermann) donjon, riverside Dansker tower, and northern outer bailey.

Mid-1944 state: SHELLED / ROOFLESS FRONT-LINE FORTRESS RUIN. Old Narva was
devastated by Soviet air raids on 6-8 March 1944, and the castle stood on the German
Narva River front line under heavy artillery bombardment throughout spring-July 1944
(culminating in the 25-26 July assault). The model depicts the post-March/summer 1944
war-damaged state: all timber roofs and Tall Hermann's overhanging timber hoarding
and gable roof destroyed/burnt (those seen today are 1950-1986 reconstructions),
leaving the monumental ~42 m white-plastered square Hermann tower shaft with a
broken roofless masonry crest, the roofless buff-limestone Convent walls, riverside
battered escarpment and triple-arched buttress wall, Dansker stump, SE turret stub,
and northern bailey curtain walls enclosing the courtyard terraces. No flags.

OSM anchor: relation/5434281 (Narva Hermanni linnus) + relation/5434278 (Tall
Hermann) in estonia-261204.osm.pbf; oriented envelope 108.938 x 61.415 m, heading
341.4439 deg (+X NNW toward north bailey, -X SSE toward convent south wall, -Y ENE
down the 20 m cliff to the Narva River, +Y WSW toward Tall Hermann).

Height source: europe-30m-tiles-1944 (tile 55,7; outer ring 5.98..25.98 m MSL,
centre 19.56 m MSL). Uses ground_fit = "max_skirt" with -24.0 m battered limestone
cliff footings down to river level.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import export, material

SIZE = (108.938, 61.415)
BASE = -24.0  # Reaches below 5.98 m river shore from 25.98 m max_skirt crown

# Exact relation/5434281 outer ring in heading 341.4439 deg local coords
OUTER_RING = [
    (-53.3, -2.4), (-48.6, 30.7), (-18.2, 26.9), (-17.9, 30.7),
    (5.6, 28.9), (5.4, 26.1), (51.5, 21.9), (52.9, 21.8),
    (48.7, -14.9), (54.3, -23.0), (54.5, -30.2), (48.3, -29.7),
    (44.5, -25.7), (40.9, -21.9), (-5.9, -21.6), (-26.7, -20.0),
    (-27.7, -26.1), (-28.4, -30.7), (-40.6, -28.7), (-38.9, -17.8),
    (-54.5, -15.3), (-53.9, -6.7),
]


def make_materials():
    return {
        # Narva warm honey-buff Ordovician limestone walls (linear RGB calibrated for noon sun)
        "limestone": material("NarvaLimestone", (0.275, 0.195, 0.115), 0.94),
        # Darker weathered cliff escarpment / lower retaining bastion masonry
        "cliff": material("NarvaCliffStone", (0.185, 0.135, 0.085), 0.96),
        # Tall Hermann weathered off-white limewash plaster (muted against noon glare)
        "plaster": material("NarvaHermannPlaster", (0.37, 0.355, 0.315), 0.91),
        # Charred/broken roofless wall crests & shell damage
        "ruin": material("NarvaRuinCrest", (0.12, 0.105, 0.088), 0.97),
        # Shadowed riverside blind-arch recesses (warm dark stone, not jet black)
        "void": material("NarvaArchVoid", (0.095, 0.078, 0.058), 0.96),
        # Muted courtyard gravel/earth terrace
        "yard": material("NarvaYard", (0.135, 0.130, 0.100), 0.96),
    }


def add_wall(m, x0, y0, x1, y1, z0, z1, thick, mat, ruin_mat=None, *, lod=0, bays=0, seed=0):
    """Straight masonry wall with optional jagged roofless top and window openings."""
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy)
    if L < 0.3:
        return
    nx, ny = -dy / L * (thick / 2.0), dx / L * (thick / 2.0)

    def seg(t0, t1, za, zb, mm):
        ax, ay = x0 + dx * t0, y0 + dy * t0
        bx, by = x0 + dx * t1, y0 + dy * t1
        lo = [(ax - nx, ay - ny, za), (bx - nx, by - ny, za),
              (bx + nx, by + ny, za), (ax + nx, ay + ny, za)]
        hi = [(ax - nx, ay - ny, zb), (bx - nx, by - ny, zb),
              (bx + nx, by + ny, zb), (ax + nx, ay + ny, zb)]
        m.prism(lo, hi, mm)

    if lod == 2 or bays <= 0:
        seg(0.0, 1.0, z0, z1, mat)
        if ruin_mat is not None:
            seg(0.0, 1.0, z1, z1 + 0.5, ruin_mat)
        return

    for i in range(bays):
        u0, u1 = i / bays, (i + 1) / bays
        dz = math.sin((i + seed) * 2.3) * 1.1 - (1.0 if (i % 4 == 2) else 0.0)
        zh = max(z0 + 3.0, z1 + dz)
        seg(u0, u1, z0, zh, mat)
        if ruin_mat is not None:
            seg(u0, u1, zh, zh + 0.5, ruin_mat)
        if lod == 0 and zh > 6.0:
            # Small recessed defensive embrasure / gutted window niche on outer face
            um = 0.5 * (u0 + u1)
            mx, my = x0 + dx * um, y0 + dy * um
            # Slightly proud dark niche box along wall normal
            s0 = um - 0.14 / bays
            s1 = um + 0.14 / bays
            seg(s0, s1, zh - 3.0, zh - 1.5, mat)
            ax, ay = x0 + dx * s0, y0 + dy * s0
            bx, by = x0 + dx * s1, y0 + dy * s1
            onx, ony = nx * 1.05, ny * 1.05
            lo = [(ax - onx, ay - ony, zh - 3.0), (bx - onx, by - ony, zh - 3.0),
                  (bx + onx, by + ony, zh - 3.0), (ax + onx, ay + ony, zh - 3.0)]
            hi = [(ax - onx, ay - ony, zh - 1.5), (bx - onx, by - ony, zh - 1.5),
                  (bx + onx, by + ony, zh - 1.5), (ax + onx, ay + ony, zh - 1.5)]
            m.prism(lo, hi, ruin_mat or mat)


def build(m, lod):
    mats = make_materials()

    # Ensure OUTER_RING is CCW so cliff skirt normals point outward
    area2 = sum(
        OUTER_RING[i][0] * OUTER_RING[(i + 1) % len(OUTER_RING)][1]
        - OUTER_RING[(i + 1) % len(OUTER_RING)][0] * OUTER_RING[i][1]
        for i in range(len(OUTER_RING))
    )
    ring = list(OUTER_RING) if area2 > 0 else list(reversed(OUTER_RING))

    # --- 1. Flared Battered Limestone Riverbank Escarpment & Courtyard Terrace (-24.0 .. -1.2 m) ---
    # Open lateral wall along OUTER_RING flared outward (1.02 at grade -> 1.045 at -24 m) so our
    # battered limestone cliff cleanly encloses the engine's max_skirt without concave-cap artifacts;
    # two clean convex courtyard terrace slabs fill the flat inner yard at z = -1.1 m.
    cx_r = sum(x for x, _ in ring) / len(ring)
    cy_r = sum(y for _, y in ring) / len(ring)
    lo_b = [(cx_r + (x - cx_r) * 1.045, cy_r + (y - cy_r) * 1.045, BASE) for x, y in ring]
    hi_b = [(cx_r + (x - cx_r) * 1.020, cy_r + (y - cy_r) * 1.020, -1.0) for x, y in ring]
    nr = len(ring)
    m.add(lo_b + hi_b, [(i, (i + 1) % nr, nr + (i + 1) % nr, nr + i) for i in range(nr)], mats["cliff"])
    convent_quad = [(-53.5, -16.0), (-5.0, -21.2), (-5.0, +29.0), (-48.6, +30.5)]
    bailey_quad = [(-5.5, -21.4), (+48.5, -21.0), (+52.5, +21.8), (-5.5, +28.5)]
    for quad in (convent_quad, bailey_quad):
        m.prism([(x, y, -1.6) for x, y in quad], [(x, y, -1.05) for x, y in quad], mats["yard"])

    # --- 2. Monumental Convent Quadrangle (South half: x = -53..-3, y = -20..+29) ---
    # Four massive roofless buff-limestone fortress wings (~16.5 m above yard, z = -1.2 .. +15.3 m)
    # West wing (along +Y = +26..+29)
    add_wall(m, -48.5, +26.5, -18.5, +23.5, -1.2, 15.5, 7.2, mats["limestone"], mats["ruin"], lod=lod, bays=5, seed=1)
    # South wing (along -X = -53..-44, facing South)
    add_wall(m, -47.5, -14.5, -45.5, +27.5, -1.2, 15.8, 9.5, mats["limestone"], mats["ruin"], lod=lod, bays=6, seed=3)
    # East (riverside) wing (iconic tall sheer limestone facade overlooking Narva River)
    add_wall(m, -52.5, -16.0, -5.0, -17.5, -1.2, 16.5, 8.0, mats["limestone"], mats["ruin"], lod=lod, bays=7, seed=5)
    # North convent wing (separating Convent Courtyard from North Bailey)
    add_wall(m, -10.0, -17.0, -10.5, +13.0, -1.2, 14.2, 7.5, mats["limestone"], mats["ruin"], lod=lod, bays=5, seed=7)

    # Collapsed interior vault rubble inside the four gutted Convent wings
    if lod < 2:
        m.block(-28.0, -14.0, -1.2, 34.0, 5.0, 3.2, mats["ruin"], top=(26.0, 2.5))
        m.block(-46.5, +6.0, -1.2, 6.0, 30.0, 3.0, mats["ruin"], top=(3.0, 22.0))

    # --- 3. Tall Hermann (Pikk Hermann) Square Donjon Tower (x = -17.5..-2.5, y = +13.0..+28.0) ---
    # 15 x 15 m massive square tower rising to ~41.5 m above yard (51 m pre-war with gable roof;
    # in mid-1944 the timber hoarding and red tile gable roof were burnt/destroyed).
    # Lower limestone plinth (-1.2 .. +14.5 m), upper weathered off-white plastered shaft (14.5 .. 41.0 m)
    m.block(-10.0, +20.5, -1.2, 15.4, 15.4, 15.7, mats["limestone"])
    # Hollow roofless upper plastered shaft (four thick walls around burnt interior)
    t_h = 41.0
    add_wall(m, -17.4, +13.2, -2.6, +13.2, 14.5, t_h, 2.4, mats["plaster"], mats["ruin"], lod=lod, bays=3, seed=11)
    add_wall(m, -17.4, +27.8, -2.6, +27.8, 14.5, t_h - 0.8, 2.4, mats["plaster"], mats["ruin"], lod=lod, bays=3, seed=13)
    add_wall(m, -17.4, +13.2, -17.4, +27.8, 14.5, t_h - 0.5, 2.4, mats["plaster"], mats["ruin"], lod=lod, bays=3, seed=15)
    add_wall(m, -2.6, +13.2, -2.6, +27.8, 14.5, t_h + 0.4, 2.4, mats["plaster"], mats["ruin"], lod=lod, bays=3, seed=17)
    # Recessed interior floor slab inside burnt tower top
    m.block(-10.0, +20.5, 34.0, 11.0, 11.0, 2.5, mats["ruin"])
    # Adjacent stair/gateway annex filling east side of tower footprint (x = -2.5..+5.2, y = +13..+28)
    add_wall(m, +1.5, +13.0, +1.5, +27.5, -1.2, 15.0, 7.2, mats["limestone"], mats["ruin"], lod=lod, bays=2, seed=19)

    # --- 4. SE Corner Round Watch Turret Stub (x = -52.5, y = -15.0) ---
    # Small round corner turret projecting from SE convent corner (roofless stub ~19.5 m in 1944)
    n_tur = 12 if lod < 2 else 8
    r_tur = 2.6
    m.prism(
        [(-52.8 + r_tur * math.cos(2 * math.pi * i / n_tur),
          -15.2 + r_tur * math.sin(2 * math.pi * i / n_tur), 4.0) for i in range(n_tur)],
        [(-52.8 + r_tur * math.cos(2 * math.pi * i / n_tur),
          -15.2 + r_tur * math.sin(2 * math.pi * i / n_tur), 19.5) for i in range(n_tur)],
        mats["limestone"],
    )
    m.prism(
        [(-52.8 + r_tur * math.cos(2 * math.pi * i / n_tur),
          -15.2 + r_tur * math.sin(2 * math.pi * i / n_tur), 19.5) for i in range(n_tur)],
        [(-52.8 + (r_tur * 0.9) * math.cos(2 * math.pi * i / n_tur),
          -15.2 + (r_tur * 0.9) * math.sin(2 * math.pi * i / n_tur), 20.1) for i in range(n_tur)],
        mats["ruin"],
    )

    # --- 5. Riverside Dansker Tower & Triple-Arched Buttress Wall (x = -40..-27, y = -30..-19) ---
    # Battered limestone pier descending to river shore + broken roofless Dansker upper box
    m.block(-34.0, -25.0, BASE, 12.2, 10.5, -BASE + 7.5, mats["cliff"], top=(10.0, 8.8))
    add_wall(m, -39.0, -29.0, -29.0, -29.0, 7.0, 12.0, 1.6, mats["limestone"], mats["ruin"], lod=lod, bays=2, seed=21)
    add_wall(m, -39.0, -29.0, -39.0, -20.5, 7.0, 11.5, 1.6, mats["limestone"], mats["ruin"], lod=lod, bays=2, seed=22)
    add_wall(m, -29.0, -29.0, -29.0, -20.5, 7.0, 11.8, 1.6, mats["limestone"], mats["ruin"], lod=lod, bays=2, seed=23)
    if lod == 0:
        # Three iconic recessed blind relieving arches along riverside terrace south of Dansker
        for ax in (-22.0, -16.5, -11.0):
            m.block(ax, -21.8, -9.0, 3.2, 1.2, 7.2, mats["void"])
            m.block(ax, -21.6, -1.8, 4.4, 1.8, 1.0, mats["limestone"])

    # --- 6. North Outer Bailey Curtain Walls & NE Riverside Bastion (x = +5..+53, y = -22..+22) ---
    # West curtain wall (along +Y = +22..+26)
    add_wall(m, +5.4, +24.0, +51.8, +20.2, -1.2, 9.5, 3.2, mats["limestone"], mats["ruin"], lod=lod, bays=6, seed=25)
    # North curtain wall (along +X = +49..+52)
    add_wall(m, +51.2, +20.5, +47.8, -14.8, -1.2, 9.8, 3.4, mats["limestone"], mats["ruin"], lod=lod, bays=5, seed=27)
    # East riverside curtain wall (along -Y = -21..-16)
    add_wall(m, -5.0, -19.5, +41.5, -19.8, -1.2, 9.2, 3.6, mats["limestone"], mats["ruin"], lod=lod, bays=6, seed=29)
    # NE corner projecting riverside bastion (x = +44.5..+54.5, y = -30.2..-21.9)
    m.block(+49.5, -25.8, BASE, 9.6, 8.8, -BASE + 9.0, mats["cliff"], top=(8.6, 7.8))
    add_wall(m, +45.5, -29.5, +53.5, -29.5, 8.5, 11.8, 1.8, mats["limestone"], mats["ruin"], lod=lod, bays=2, seed=31)
    add_wall(m, +53.5, -29.5, +53.5, -22.0, 8.5, 11.4, 1.8, mats["limestone"], mats["ruin"], lod=lod, bays=2, seed=32)


if __name__ == "__main__":
    export("narva-hermann-castle", SIZE, build)
