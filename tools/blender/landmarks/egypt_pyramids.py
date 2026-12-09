"""Shared procedural helpers for mid-1944 Egyptian pyramid & monument landmarks.

Original colour-only PBR geometry (zero textures, Protected ADR-0015) anchored
to pinned OSM footprints and Copernicus DEM GLO-90 elevations.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from landmark_mesh import material  # noqa: E402


def egypt_palette():
    """Return shared linear-RGB colour-only PBR materials for Egyptian stonework."""
    return {
        "plateau": material("Giza plateau nummulitic limestone", (0.545, 0.460, 0.308), 0.94),
        "core_light": material("Weathered buff nummulitic limestone", (0.505, 0.415, 0.275), 0.93),
        "core_mid": material("Warm ochre core limestone", (0.432, 0.340, 0.212), 0.94),
        "core_dark": material("Shadowed weathered limestone", (0.335, 0.258, 0.160), 0.95),
        "tura": material("Tura fine pale cream limestone casing", (0.655, 0.585, 0.455), 0.84),
        "tura_warm": material("Weathered Tura limestone casing", (0.585, 0.510, 0.382), 0.88),
        "granite_pink": material("Aswan pink-grey granite casing", (0.420, 0.295, 0.245), 0.87),
        "granite_red": material("Aswan reddish-brown granite casing", (0.365, 0.215, 0.165), 0.88),
        "red_ochre": material("Dahshur iron-oxide reddish limestone", (0.485, 0.295, 0.195), 0.92),
        "red_mid": material("Dahshur warm rust limestone", (0.425, 0.252, 0.165), 0.93),
        "red_dark": material("Dahshur shadowed rust limestone", (0.335, 0.198, 0.132), 0.94),
        "basalt": material("Mortuary temple dark basalt", (0.068, 0.064, 0.058), 0.88),
        "recess": material("Shadowed tomb & breach recess", (0.028, 0.025, 0.022), 0.97),
        "sand_talus": material("Desert sand & limestone scree talus", (0.560, 0.472, 0.318), 0.96),
    }


def stepped_pyramid_tiers(
    m,
    z0,
    z1,
    base_w,
    top_w,
    n_tiers,
    mats,
    lod,
    *,
    base_l=None,
    top_l=None,
    batter=0.985,
):
    """Build ``n_tiers`` battered stepped masonry courses from ``z0`` to ``z1``."""
    bl = base_l if base_l is not None else base_w
    tl = top_l if top_l is not None else top_w
    dz = (z1 - z0) / n_tiers
    for i in range(n_tiers):
        t0 = i / n_tiers
        t1 = (i + 1) / n_tiers
        wx0 = base_w * (1.0 - t0) + top_w * t0
        wy0 = bl * (1.0 - t0) + tl * t0
        wx1 = base_w * (1.0 - t1) + top_w * t1
        wy1 = bl * (1.0 - t1) + tl * t1
        wx_top = wx0 * batter + wx1 * (1.0 - batter)
        wy_top = wy0 * batter + wy1 * (1.0 - batter)
        mat = mats[(i // 2 + (i % 3 == 0)) % len(mats)] if lod < 2 else mats[0]
        m.block(0.0, 0.0, z0 + i * dz, wx0, wy0, dz + 0.04, mat, top=(wx_top, wy_top))


def mortuary_temple_stub(m, cx, cy, z_base, z_floor, pal, lod, *, length=34.0, width=11.0):
    """Build a basalt-paved eastern mortuary temple ruin stub with solid sub-grade plinth."""
    m.block(cx, cy, z_base, length + 4.0, width + 3.0, (z_floor - z_base) + 0.25, pal["plateau"])
    m.block(cx, cy, z_floor + 0.15, length, width, 0.45, pal["basalt"])
    if lod < 2:
        hw = width * 0.45
        hl = length * 0.48
        m.block(cx, cy - hw, z_floor + 0.2, length, 1.8, 2.1, pal["core_mid"])
        for sx in (-hl, hl):
            m.block(cx + sx, cy, z_floor + 0.2, 1.9, width * 0.9, 1.9, pal["core_mid"])
        if lod == 0:
            step = max(4.5, length / 6.0)
            px = cx - hl + step * 0.8
            while px < cx + hl - 1.5:
                for py in (cy - hw * 0.45, cy + hw * 0.45):
                    m.block(px, py, z_floor + 0.55, 1.15, 1.15, 1.4, pal["tura_warm"])
                px += step
