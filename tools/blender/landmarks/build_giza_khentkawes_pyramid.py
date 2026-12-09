"""Tomb / "Fourth Pyramid" of Queen Khentkawes I (Giza) — mid-1944 (spec 0025).

Iconic two-stage stepped monument (18.5 m high): a massive squared nummulitic
bedrock pedestal (45.8 x 45.5 m, 10.0 m high) carved from the Giza cliff with
recessed limestone strata and eastern rock-cut mortuary chapel portal, crowned
by a slightly set-back battered upper limestone mastaba (z = 10.0 .. 18.5 m).

Anchor: way/73174154 (Pyramid of Khentkawes I), 51.827 x 50.172 m envelope,
bearing 335.0758 deg. GRADE at NE/NW plateau corner (25.9, 25.1 m; 33.48 m MSL).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egypt_pyramids import egypt_palette  # noqa: E402
from landmark_mesh import export  # noqa: E402

SIZE = (51.827, 50.172)
GRADE = (25.9, 25.1)
BASE_Z = -9.0
Z_GRADE = 0.0


def build(m, lod):
    pal = egypt_palette()

    # 1. Limestone plateau apron & -9 m skirt matching OSM footprint
    m.block(0.0, 0.0, BASE_Z, 51.7, 50.0, (Z_GRADE + 0.4) - BASE_Z,
            pal["plateau"], top=(47.6, 46.2))

    # 2. Lower stage: carved Giza bedrock mastaba pedestal (z = 0.4 .. 10.0 m)
    z1 = 10.0
    if lod < 2:
        # Stratified bedrock courses
        bands = ((0.4, 3.6, 46.0, 44.6, 45.0, 43.6, pal["core_mid"]),
                 (3.6, 6.8, 45.0, 43.6, 43.8, 42.4, pal["core_dark"]),
                 (6.8, z1, 43.8, 42.4, 42.2, 40.8, pal["core_light"]))
        for zb, zt, bx, by, tx, ty, mat in bands:
            m.block(0.0, 0.0, zb, bx, by, (zt - zb) + 0.04, mat, top=(tx, ty))
        # East-south rock-cut mortuary chapel doorway recess (-Y side)
        m.block(-4.0, -21.8, 0.4, 7.2, 3.0, 5.2, pal["recess"])
        m.block(-4.0, -22.2, 5.5, 8.6, 3.2, 1.0, pal["core_light"])
    else:
        m.block(0.0, 0.0, 0.4, 46.0, 44.6, z1 - 0.4, pal["core_mid"], top=(42.2, 40.8))

    # Flat terrace shelf atop the bedrock pedestal
    m.block(0.0, 0.0, z1 - 0.2, 42.6, 41.2, 0.45, pal["plateau"])

    # 3. Upper stage: battered stepped limestone superstructure (z = 10.2 .. 18.5 m)
    n_upper = (6, 4, 2)[lod]
    dz = (18.5 - 10.2) / n_upper
    for i in range(n_upper):
        t0 = i / n_upper
        t1 = (i + 1) / n_upper
        wx0 = 33.5 * (1.0 - t0 * 0.28)
        wy0 = 32.0 * (1.0 - t0 * 0.28)
        wx1 = 33.5 * (1.0 - t1 * 0.28)
        wy1 = 32.0 * (1.0 - t1 * 0.28)
        mat = pal["tura_warm"] if i % 2 == 0 else pal["core_light"]
        m.block(-1.2, 0.0, 10.2 + i * dz, wx0, wy0, dz + 0.04, mat,
                top=(wx0 * 0.96 + wx1 * 0.04, wy0 * 0.96 + wy1 * 0.04))


if __name__ == "__main__":
    export("giza-khentkawes-pyramid", SIZE, build, grade=GRADE)
