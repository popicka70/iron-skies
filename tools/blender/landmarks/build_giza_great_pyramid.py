"""Great Pyramid of Giza (Khufu) — mid-1944 (spec 0025, egypt-delta-1944).

Archaeological colour-only PBR sculpt (zero textures, <= 0.43 linear RGB):
  * 66 running-bond weathered nummulitic limestone core courses (LOD0) with
    organic 3D geological tone mottling, eroded arris corners, occasional
    quarried block recesses, and Khufu's subtle 8-sided apothem concavity.
  * Surviving smooth 51.8 deg bevelled Tura white-limestone base casing blocks
    along all four central face axes.
  * North-face (+X) original gabled chevron limestone entrance portal (~17 m)
    and lower Al-Ma'mun forced tunnel breach with quarried debris cheeks.
  * Sculpted wind-blown desert sand & scree talus skirt tailored to the local
    GLO-90 DEM relief (+10.05 m east mid-face, +3.32 m south mid-face) so zero
    concave terrain cuts or floating edges occur.
  * Elevated eastern Mortuary Temple ruin with dark volcanic basalt paving,
    weathered granite pillar stumps, broken limestone sanctuary walls, eastern
    rock-cut boat pits, and sealed southern boat-pit lintel pavement.
  * Eroded flat summit platform (138.8 m) with weathered capstones and the
    1874 Gill iron triangulation mast & tripod struts.

Anchor: way/4420397, 264.300 x 257.529 m oriented envelope, bearing 341.0951 deg.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egypt_dem import egypt_terrain_z  # noqa: E402
from egypt_pyramids import (  # noqa: E402
    desert_talus_apron,
    egypt_palette,
    hash01,
    pick_ramp,
    quad_out,
    ruined_mortuary_temple,
    sculpted_pyramid,
    summit_ruin_blocks,
)
from landmark_mesh import export  # noqa: E402

SIZE = (264.300, 257.529)
GRADE = (-131.8, 128.4)
BASE_Z = -14.0
Z_GRADE = -1.2
APEX_Z = 137.6
PYRAMID_BASE = 230.34
SUMMIT_SIZE = 12.2


def _khufu_dem_ridge(x, y):
    """Smooth bump covering measured GLO-90 radar smears on east (+10.05 m) & south (+3.3 m)."""
    extra = 0.0
    # East mid-edge (-Y side) GLO-90 hump peaks at +10.05 m near (x=0, y=-128)
    if y < -60.0:
        ey = max(0.0, (-y - 60.0) / 68.8)
        ex = max(0.0, 1.0 - (abs(x) / 118.0) ** 1.6)
        extra = max(extra, 11.4 * ey * ex)
    # South mid-edge (-X side) gentle +3.3 m swell near (x=-132, y=0)
    if x < -70.0:
        sx = max(0.0, (-x - 70.0) / 62.0)
        sy = max(0.0, 1.0 - (abs(y) / 110.0) ** 1.6)
        extra = max(extra, 4.4 * sx * sy)
    return extra


def _bevelled_tura_base_blocks(m, z0, pal, lod):
    """Surviving smooth 51.8 deg bevelled Tura limestone casing blocks at face mid-axes."""
    if lod == 2:
        return
    half_b = PYRAMID_BASE * 0.5
    n_blk = 11 if lod == 0 else 5
    span = 46.0
    bw = span / n_blk
    for fi in range(4):
        # Skip the eastern mid-axis where GLO-90 talus & mortuary temple sit above z0
        if fi == 1:
            continue
        for k in range(n_blk):
            u = -span * 0.5 + (k + 0.5) * bw
            # Natural irregular survival: taper block heights & occasional gaps
            edge_fade = 1.0 - 0.65 * (abs(u) / (span * 0.5)) ** 1.8
            rnd = hash01(fi * 31.7 + k * 13.3)
            if rnd < 0.14 and abs(u) > 8.0:
                continue
            bh = (2.8 + 2.4 * rnd) * edge_fade
            if bh < 1.1:
                continue
            d_bot = half_b + 0.65
            d_top = d_bot - bh / math.tan(math.radians(51.85))
            d_back = half_b - 2.2
            mat = pick_ramp(pal["tura"], 0.15 + 0.65 * hash01(fi * 19.1 + k * 7.7))
            if fi == 0:
                x0, x1, xb = d_bot, d_top, d_back
                m.block(0.5 * (xb + x0), u, z0 - 0.4, x0 - xb, bw * 0.94, bh + 0.4,
                        mat, top=(max(0.8, x1 - xb), bw * 0.90))
            elif fi == 2:
                x0, x1, xb = -d_bot, -d_top, -d_back
                m.block(0.5 * (xb + x0), u, z0 - 0.4, abs(x0 - xb), bw * 0.94, bh + 0.4,
                        mat, top=(max(0.8, abs(x1 - xb)), bw * 0.90))
            else:
                y0, y1, yb = d_bot, d_top, d_back
                m.block(u, 0.5 * (yb + y0), z0 - 0.4, bw * 0.94, y0 - yb, bh + 0.4,
                        mat, top=(bw * 0.90, max(0.8, y1 - yb)))


def _north_entrance_and_breach(m, z0, pal, lod):
    """North-face (+X) original gabled chevron entrance (~17 m) & Al-Ma'mun breach."""
    if lod == 2:
        return

    def face_x(z):
        t = (z - z0) / (APEX_Z - z0)
        return 0.5 * (PYRAMID_BASE * (1.0 - t) + SUMMIT_SIZE * t) - 0.85

    # Original entrance at z = 15.5 m, offset +7.3 m east-of-center (local +Y = +7.3? West=+Y)
    # Historical: ~7.3 m east of north-face centre -> local y = -7.3 m
    ze = 14.5
    ye = -7.3
    xe = face_x(ze)
    # Deep recessed shadow opening
    m.block(xe - 0.4, ye, ze, 4.2, 3.8, 3.6, pal["recess"])
    # Giant pitched chevron limestone lintel slabs framing the original entrance
    for sy in (-1.0, 1.0):
        p_out = (xe + 1.35, ye + sy * 3.1, ze + 3.2)
        p_top = (xe - 0.35, ye, ze + 5.6)
        m.beam(p_out, p_top, 1.35, pal["tura"][1], depth=2.1, sides=4)
        if lod == 0:
            # Second stacked upper chevron pair (famous double-chevron relieving gables)
            p_out2 = (xe + 0.65, ye + sy * 2.9, ze + 4.9)
            p_top2 = (xe - 1.05, ye, ze + 7.2)
            m.beam(p_out2, p_top2, 1.25, pal["tura"][2], depth=2.0, sides=4)
            # Flanking jamb piers
            m.block(xe + 0.5, ye + sy * 2.5, ze - 0.4, 2.8, 1.4, 3.9, pal["giza"][2])

    # Lower Al-Ma'mun forced tunnel (~6 m high, centred near y = 0)
    zm = 4.2
    xm = face_x(zm)
    m.block(xm - 0.3, 0.0, zm, 4.0, 3.6, 3.4, pal["recess"])
    if lod == 0:
        for sy in (-1.0, 1.0):
            m.block(xm + 0.7, sy * 2.4, zm - 0.5, 2.8, 1.7, 3.8, pal["giza"][4],
                    top=(1.9, 1.4))


def build(m, lod):
    pal = egypt_palette()
    tz = egypt_terrain_z("giza-great-pyramid")

    # 1. DEM-conforming desert sand & limestone scree talus apron (zero white GLO-90 bites)
    desert_talus_apron(
        m, SIZE[0], SIZE[1], PYRAMID_BASE, PYRAMID_BASE,
        BASE_Z, Z_GRADE, pal, lod,
        bank_h=3.4, terrain_z=tz, slope_tan=1.27, scatter_boulders=True, seed=11.0,
    )

    # 2. Main sculpted Great Pyramid mass (66 / 30 / 9 courses, subtle 8-sided apothem hollow)
    z0 = Z_GRADE + 0.6
    n_courses = (66, 30, 9)[lod]
    sculpted_pyramid(
        m, z0, APEX_Z, PYRAMID_BASE, SUMMIT_SIZE, n_courses,
        pal["giza"], lod,
        block_len=10.5,
        indent_m=0.90,
        riser_slope=0.86,
        depth_jitter=0.24,
        corner_erosion=0.58,
        missing_rate=0.042,
        seed=17.0,
    )

    # 3. Eroded flat summit with weathered limestone capstones & 1874 Gill survey tripod
    summit_ruin_blocks(
        m, APEX_Z, SUMMIT_SIZE, pal["giza"], lod,
        seed=29.0, has_mast=True, mast_mat=pal["iron"],
    )

    # 4. Surviving smooth bevelled Tura limestone casing blocks at base mid-axes
    _bevelled_tura_base_blocks(m, z0, pal, lod)

    # 5. North-face original double-chevron entrance & Al-Ma'mun forced tunnel
    _north_entrance_and_breach(m, z0, pal, lod)

    # 6. East Mortuary Temple (-Y side) cleanly seated on top of the eastern GLO-90 ridge
    z_mt = max(tz(0.0, -121.0) + 0.85, tz(0.0, -114.0) * 0.72 + 1.0)
    ruined_mortuary_temple(
        m, 0.0, -121.0, BASE_Z, z_mt, pal, lod,
        length=52.0, width=13.5, has_basalt=True, seed=41.0,
    )

    # 7. Rock-cut Eastern Solar Boat Pits flanking the mortuary temple (-Y side, N & S wings)
    if lod < 2:
        for bx in (-46.0, 46.0):
            z_pit = max(tz(bx, -121.5) + 0.55, Z_GRADE + 1.5)
            m.block(bx, -121.5, BASE_Z, 30.0, 7.6, (z_pit - BASE_Z) + 0.6, pal["plateau"])
            m.block(bx, -121.5, z_pit + 0.4, 26.5, 4.4, 0.45, pal["recess"])
            if lod == 0:
                for sy in (-2.9, 2.9):
                    m.block(bx, -121.5 + sy, z_pit + 0.3, 27.5, 1.4, 0.9, pal["giza"][3],
                            top=(25.5, 1.0))

    # 8. South-side sealed Solar Boat Pit limestone cover slabs (-X side, historic 1944 state)
    if lod < 2:
        for by in (-38.0, 38.0):
            z_s = max(tz(-122.0, by) + 0.45, Z_GRADE + 1.2)
            m.block(-122.0, by, BASE_Z, 7.2, 33.0, (z_s - BASE_Z) + 0.5, pal["plateau"])
            if lod == 0:
                for k in range(8):
                    ly = by - 14.0 + k * 4.0
                    m.block(-122.0, ly, z_s + 0.35, 5.2, 3.6, 0.55,
                            pick_ramp(pal["giza"], 0.25 + 0.35 * hash01(k * 7.3 + by)))


if __name__ == "__main__":
    export("giza-great-pyramid", SIZE, build, grade=GRADE)
