"""Pyramid of Khafre (Giza) — mid-1944 (spec 0025, egypt-delta-1944).

Archaeological colour-only PBR sculpt (zero textures, <= 0.43 linear RGB):
  * Steeper 53.1 deg silhouette (215.25 m base, 136.4 m height) with running-bond
    weathered nummulitic limestone core courses and organic 3D mottling.
  * Iconic surviving smooth warm cream-gold Tura limestone apex cap covering
    the upper ~28%, sculpted with a realistic ragged, stepped, overhanging
    lower break collar (NO razor-straight plastic cutoff!) and slightly eroded
    summit tip with missing pyramidion socket.
  * Bottom courses of massive pink-red Aswan granite sloped casing blocks.
  * Organic desert sand & scree talus apron cleanly covering the measured
    +4.27 m eastern mid-face GLO-90 radar hump (zero concave terrain bite).
  * Ruined eastern Mortuary Temple courtyard & sanctuary walls seated cleanly
    above the eastern terrain relief.

Anchor: way/4420396, 240.383 x 240.156 m envelope, bearing 341.0445 deg.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egypt_dem import egypt_terrain_z  # noqa: E402
from egypt_pyramids import (  # noqa: E402
    desert_talus_apron,
    egypt_palette,
    fbm2,
    hash01,
    pick_ramp,
    ruined_mortuary_temple,
    sculpted_pyramid,
)
from landmark_mesh import export  # noqa: E402

SIZE = (240.383, 240.156)
GRADE = (0.0, 120.0)
BASE_Z = -14.0
Z_GRADE = 0.0
APEX_Z = 136.4
PYRAMID_BASE = 215.25
CAP_TOP_SIZE = 2.8


def _khafre_dem_ridge(x, y):
    """Smooth talus swell covering the +4.27 m eastern (-Y) GLO-90 radar hump."""
    if y < -55.0:
        ey = max(0.0, (-y - 55.0) / 65.0)
        ex = max(0.0, 1.0 - (abs(x) / 108.0) ** 1.6)
        return 5.1 * ey * ex
    return 0.0


def _khafre_casing_fn(pal):
    """Return ragged organic Tura apex cap & lower Aswan granite casing classifier."""
    tura_ramp = pal["tura"]
    granite_ramp = pal["granite"]

    def classify(face_idx, u_norm, z):
        # Upper smooth pale cream-gold Tura limestone cap with authentic ragged break edge
        # Real Khafre cap sits roughly 97..105 m depending on face and lateral position
        face_bias = (0.8, -1.6, 1.2, -0.4)[face_idx]
        wave = (fbm2(face_idx * 41.0 + u_norm * 18.0, 7.3, 9.5, 51.0) - 0.5) * 7.2
        # Corners eroded slightly higher than mid-faces (true in historical photos)
        corner_lift = 3.2 * (abs(u_norm) ** 2.4)
        cap_edge_z = 98.8 + face_bias + wave + corner_lift
        if z >= cap_edge_z:
            # Tiny eroded patch near very top where summit casing chipped away
            if z > 133.2 and abs(u_norm) > 0.45 and face_idx in (0, 1):
                return (False, None)
            return (True, tura_ramp)

        # Bottom 2 courses (z < 4.6 m): surviving pink-red Aswan granite casing blocks
        if z < 4.6:
            surv = fbm2(face_idx * 23.0 + u_norm * 20.0, z, 8.0, 73.0)
            if surv > 0.28:
                return (True, granite_ramp)
        return (False, None)

    return classify


def build(m, lod):
    pal = egypt_palette()
    tz = egypt_terrain_z("giza-khafre-pyramid")

    # 1. DEM-conforming desert sand & limestone scree talus skirt (eliminates east bite & lip)
    desert_talus_apron(
        m, SIZE[0], SIZE[1], PYRAMID_BASE, PYRAMID_BASE,
        BASE_Z, Z_GRADE, pal, lod,
        bank_h=3.2, terrain_z=tz, slope_tan=1.33, scatter_boulders=True, seed=23.0,
    )

    # 2. Main sculpted 53.1 deg pyramid with ragged overhanging Tura apex cap & granite base
    z0 = Z_GRADE + 0.6
    n_courses = (62, 28, 9)[lod]
    sculpted_pyramid(
        m, z0, APEX_Z, PYRAMID_BASE, CAP_TOP_SIZE, n_courses,
        pal["giza"], lod,
        block_len=10.2,
        riser_slope=0.86,
        depth_jitter=0.24,
        corner_erosion=0.52,
        missing_rate=0.04,
        casing_fn=_khafre_casing_fn(pal),
        seed=31.0,
    )

    # 3. Eroded summit tip with recessed ancient pyramidion socket
    m.block(0.0, 0.0, APEX_Z - 0.35, CAP_TOP_SIZE + 0.5, CAP_TOP_SIZE + 0.5, 0.50, pal["tura"][2],
            top=(CAP_TOP_SIZE - 0.2, CAP_TOP_SIZE - 0.2))
    if lod < 2:
        m.block(0.0, 0.0, APEX_Z + 0.12, 1.35, 1.35, 0.32, pal["giza"][4])

    # 4. East Mortuary Temple ruin (-Y side, cleanly seated above the eastern GLO-90 ridge)
    z_mt = max(tz(0.0, -113.5) + 0.85, tz(0.0, -108.0) * 0.72 + 1.0)
    ruined_mortuary_temple(
        m, 0.0, -113.5, BASE_Z, z_mt, pal, lod,
        length=46.0, width=12.0, has_basalt=False, wall_ramp=pal["giza"], seed=53.0,
    )


if __name__ == "__main__":
    export("giza-khafre-pyramid", SIZE, build, grade=GRADE)
