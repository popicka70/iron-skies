"""Meidum Pyramid — mid-1944 (spec 0025, egypt-delta-1944).

65.0 m high, tall 3-stepped steep-sided limestone tower (stages E5, E6, E7)
rising dramatically out of its broad conical limestone/sand rubble talus mound
above the GLO-90 hill (51..58 m MSL).

Anchor: way/89034641 (Maidun Pyramid), 71.894 x 75.560 m envelope (inner tower
& upper talus collar), bearing 340.7175 deg. GRADE at East rim (0.0, -37.7 m;
58.14 m MSL) with -16 m battered sand/rubble talus skirt seamlessly continuing
the surrounding GLO-90 rubble mound (48.6..54.2 m MSL).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egypt_pyramids import egypt_palette, stepped_pyramid_tiers  # noqa: E402
from landmark_mesh import export  # noqa: E402

SIZE = (71.894, 75.560)
GRADE = (0.0, -37.7)
BASE_Z = -16.0
Z_GRADE = 0.0
APEX_Z = 65.0


def build(m, lod):
    pal = egypt_palette()

    # 1. Conical sand & collapsed limestone rubble talus skirt (-16 m -> +23.5 m)
    #    Matches the 71.9 x 75.6 m OSM footprint at base and tapers up to the
    #    exposed E5 limestone tower collar (47.5 m square).
    m.block(0.0, 0.0, BASE_Z, 71.7, 75.4, (Z_GRADE + 0.5) - BASE_Z,
            pal["sand_talus"], top=(67.5, 69.5))
    n_talus = (5, 3, 2)[lod]
    stepped_pyramid_tiers(
        m, Z_GRADE + 0.4, 23.5, 67.5, 47.5, n_talus,
        (pal["sand_talus"], pal["plateau"]), lod,
        base_l=69.5, top_l=47.5, batter=0.55,
    )

    # 2. Lower visible tower step (E5: z = 23.2 .. 36.5 m) — smooth battered cream-buff
    m.block(0.0, 0.0, 23.2, 46.2, 46.2, 13.4, pal["tura_warm"], top=(41.8, 41.8))
    if lod < 2:
        # Step shelf cornice
        m.block(0.0, 0.0, 36.4, 42.0, 42.0, 0.5, pal["core_mid"])

    # 3. Middle tower step (E6: z = 36.6 .. 51.5 m) — tall steep battered shaft
    n_mid = (6, 3, 1)[lod]
    stepped_pyramid_tiers(
        m, 36.6, 51.5, 35.8, 30.8, n_mid,
        (pal["tura_warm"], pal["core_light"], pal["core_mid"]), lod, batter=0.92,
    )
    if lod < 2:
        m.block(0.0, 0.0, 51.3, 31.2, 31.2, 0.45, pal["core_dark"])

    # 4. Top eroded core stump (E7: z = 51.5 .. 65.0 m)
    n_top = (6, 3, 1)[lod]
    stepped_pyramid_tiers(
        m, 51.5, APEX_Z, 24.5, 18.0, n_top,
        (pal["core_light"], pal["core_mid"], pal["core_dark"]), lod, batter=0.95,
    )
    m.block(0.0, 0.0, APEX_Z - 0.3, 18.4, 18.4, 0.4, pal["core_mid"])
    if lod == 0:
        # Irregular eroded summit masonry blocks
        for sx, sy, sw, sh in ((-4.2, -3.5, 4.5, 1.4), (3.8, 3.2, 4.0, 1.2),
                               (-2.5, 4.0, 3.5, 1.0), (3.0, -3.8, 3.6, 1.1)):
            m.block(sx, sy, APEX_Z + 0.05, sw, sw * 0.9, sh, pal["core_dark"])


if __name__ == "__main__":
    export("meidum-pyramid", SIZE, build, grade=GRADE)
