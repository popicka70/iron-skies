"""Tomb / "Fourth Pyramid" of Queen Khentkawes I (Giza) — mid-1944 (spec 0025).

Iconic two-stage stepped monument (18.5 m high, colour-only PBR <= 0.43 linear):
  * Lower stage (0..10.0 m): massive squared Giza nummulitic limestone bedrock
    podium (45.8 x 45.5 m) carved directly out of the plateau cliff, with
    weathered horizontal geological strata, recessed vertical bedrock fissures,
    sand-banked base slopes, and the deeply cut eastern (-Y) granite-lintelled
    mortuary chapel portico.
  * Upper stage (10.0..18.5 m): battered running-bond dressed limestone
    sarcophagus/mastaba superstructure set back on the bedrock terrace.

Anchor: way/73174154, 51.827 x 50.172 m envelope, bearing 335.0758 deg.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egypt_dem import egypt_terrain_z  # noqa: E402
from egypt_pyramids import (  # noqa: E402
    desert_talus_apron,
    egypt_palette,
    hash01,
    pick_ramp,
    sculpted_pyramid,
    summit_ruin_blocks,
)
from landmark_mesh import export  # noqa: E402

SIZE = (51.827, 50.172)
GRADE = (25.9, 25.1)
BASE_Z = -9.0
Z_GRADE = 0.0


def build(m, lod):
    pal = egypt_palette()
    tz = egypt_terrain_z("giza-khentkawes-pyramid")

    # 1. DEM-conforming desert sand & limestone plateau apron (-9 m skirt)
    desert_talus_apron(
        m, SIZE[0], SIZE[1], 46.2, 44.8,
        BASE_Z, Z_GRADE, pal, lod,
        bank_h=1.2, terrain_z=tz, slope_tan=2.2, scatter_boulders=(lod == 0), seed=211.0,
    )

    # 2. Lower stage: stratified carved Giza bedrock mastaba cliff (z = 0.3 .. 10.0 m)
    z1 = 10.0
    sculpted_pyramid(
        m, 0.3, z1, 46.0, 42.0, (9, 5, 2)[lod],
        pal["giza"], lod,
        base_l=44.6, top_l=40.6,
        block_len=5.8, riser_slope=0.80, depth_jitter=0.28,
        corner_erosion=0.45, missing_rate=0.035, seed=217.0,
    )

    # Rock-cut eastern mortuary chapel entrance recess (-Y side, offset slightly south)
    if lod < 2:
        m.block(-4.0, -21.2, 0.3, 8.0, 3.6, 5.4, pal["recess"])
        # Heavy rose-granite doorway jambs & monolithic lintel slab
        m.block(-4.0, -22.2, 5.5, 9.6, 2.8, 1.15, pal["granite"][1], top=(9.2, 2.4))
        for dx in (-4.1, 4.1):
            m.block(-4.0 + dx, -22.1, 0.3, 1.45, 2.4, 5.3, pal["granite"][2])
        if lod == 0:
            # Flanking rock-cut false-door niches along east facade
            for nx in (8.0, 14.5, -14.5):
                m.block(nx, -21.9, 1.2, 2.2, 1.4, 4.2, pal["recess"])
                m.block(nx, -22.1, 5.3, 2.8, 1.5, 0.75, pal["giza"][2])

    # Broad weathered bedrock terrace shelf atop the cliff podium
    m.block(0.0, 0.0, z1 - 0.25, 42.4, 41.0, 0.55, pal["sand"][2])

    # 3. Upper stage: battered running-bond limestone mastaba superstructure (10.2..18.5 m)
    sculpted_pyramid(
        m, 10.2, 18.5, 34.0, 23.8, (10, 5, 2)[lod],
        pal["tura"] + (pal["giza"][1], pal["giza"][2]), lod,
        base_l=32.4, top_l=22.4, cx=-1.2, cy=0.0,
        block_len=4.6, riser_slope=0.68, depth_jitter=0.28,
        corner_erosion=0.38, missing_rate=0.03, seed=229.0,
    )
    summit_ruin_blocks(m, 18.5, 22.8, pal["giza"], lod, cx=-1.2, cy=0.0, seed=233.0)


if __name__ == "__main__":
    export("giza-khentkawes-pyramid", SIZE, build, grade=GRADE)
