"""Pyramid of Menkaure (Giza) — mid-1944 (spec 0025, egypt-delta-1944).

Archaeological colour-only PBR sculpt (zero textures, <= 0.43 linear RGB):
  * 65.5 m high, 103.4 m square base.
  * Lower 16 courses (~17.2 m) clad in monumental rusticated reddish-pink Aswan
    granite blocks (left boss-faced historically except smooth dressed panels
    framing the north entrance).
  * Upper nummulitic limestone core courses (17.2..65.5 m) with running-bond
    weathering, eroded arrises, and flattened capstone summit.
  * Iconic 1196 CE Al-Aziz Uthman demolition breach: a TRUE deeply recessed
    vertical V-shaped quarry cleft carved 6-7.5 m inward into the north (+X)
    face with stepped broken stone cheeks and a cascading rubble debris cone
    spilling down onto the north apron.
  * Ruined eastern Mortuary Temple (limestone & weathered mudbrick enclosure).

Anchor: way/4420398, 112.992 x 108.812 m envelope, bearing 341.5138 deg.
"""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from egypt_dem import egypt_terrain_z  # noqa: E402
from egypt_pyramids import (  # noqa: E402
    add_loft_grid,
    clamp,
    desert_talus_apron,
    egypt_palette,
    fbm2,
    hash01,
    pick_ramp,
    ruined_mortuary_temple,
    sculpted_pyramid,
    summit_ruin_blocks,
)
from landmark_mesh import export  # noqa: E402

SIZE = (112.992, 108.812)
GRADE = (0.0, 54.4)
BASE_Z = -14.0
Z_GRADE = 0.0
APEX_Z = 65.5
PYRAMID_BASE = 103.4
SUMMIT_SIZE = 7.4
GRANITE_TOP_Z = 17.2


def _menkaure_breach(face_idx, u_norm, z):
    """True 3D recessed 1196 CE vertical demolition gash on north (+X) face."""
    if face_idx != 0:
        return 0.0
    if z < 5.5 or z > 44.5:
        return 0.0
    # Vertical V-trench centered on north face (u_norm = 0), widening slightly lower down
    h_frac = (z - 5.5) / (44.5 - 5.5)
    # Half-width in u_norm tapers from ~0.18 at z=12 m to ~0.11 near z=43 m
    half_u = 0.175 * (1.0 - 0.38 * h_frac)
    au = abs(u_norm)
    if au >= half_u:
        return 0.0
    # V-shaped inward depth profile: deepest (~7.2 m) along centerline, stepping out to cheeks
    lat = 1.0 - (au / half_u)
    vert_env = math.sin(clamp(h_frac, 0.0, 1.0) * math.pi) ** 0.55
    return (3.2 + 4.4 * lat) * (0.45 + 0.55 * vert_env)


def _menkaure_granite_casing(pal):
    """Smooth-dressed Aswan granite frame around north entrance; rough boss granite elsewhere."""
    gran = pal["granite"]

    def classify(face_idx, u_norm, z):
        # Smooth dressed granite frame only around the north entrance (below breach)
        if face_idx == 0 and z < 7.5 and abs(u_norm) < 0.16:
            return (True, gran)
        return (False, None)

    return classify


def build(m, lod):
    pal = egypt_palette()
    tz = egypt_terrain_z("giza-menkaure-pyramid")

    # 1. DEM-conforming desert sand & limestone scree talus apron
    desert_talus_apron(
        m, SIZE[0], SIZE[1], PYRAMID_BASE, PYRAMID_BASE,
        BASE_Z, Z_GRADE, pal, lod,
        bank_h=2.2, terrain_z=tz, slope_tan=1.25, scatter_boulders=True, seed=37.0,
    )

    # 2. Lower 16 courses of rusticated boss-faced reddish-pink Aswan granite
    z0 = Z_GRADE + 0.6
    t_gran = (GRANITE_TOP_Z - z0) / (APEX_Z - z0)
    w_gran_top = PYRAMID_BASE * (1.0 - t_gran) + SUMMIT_SIZE * t_gran
    n_gran = (14, 7, 3)[lod]
    sculpted_pyramid(
        m, z0, GRANITE_TOP_Z, PYRAMID_BASE, w_gran_top, n_gran,
        pal["granite"], lod,
        block_len=6.8,
        riser_slope=0.86,
        depth_jitter=0.22,
        corner_erosion=0.36,
        missing_rate=0.025,
        casing_fn=_menkaure_granite_casing(pal),
        breach_fn=_menkaure_breach,
        seed=43.0,
    )

    # 3. Upper stepped weathered nummulitic limestone core (z = 17.2 .. 65.5 m)
    n_upper = (34, 16, 6)[lod]
    sculpted_pyramid(
        m, GRANITE_TOP_Z, APEX_Z, w_gran_top, SUMMIT_SIZE, n_upper,
        pal["giza"], lod,
        block_len=6.8,
        riser_slope=0.86,
        depth_jitter=0.24,
        corner_erosion=0.48,
        missing_rate=0.042,
        breach_fn=_menkaure_breach,
        seed=59.0,
    )

    # 4. Eroded summit capstones
    summit_ruin_blocks(m, APEX_Z, SUMMIT_SIZE, pal["giza"], lod, seed=67.0)

    # 5. Organic tumbled limestone & granite debris fan spilling out of the 1196 CE north breach
    if lod < 2:
        # Smooth organic conical scree tongue cascading from breach base onto north desert floor
        z_floor_n = tz(PYRAMID_BASE * 0.5 + 3.0, 0.0)
        n_arc = 10 if lod == 0 else 6
        fan_rings = []
        for fi_r, (r_out, z_hi) in enumerate(((11.5, z_floor_n - 0.2), (8.0, z_floor_n + 2.2),
                                              (4.5, z_floor_n + 4.8), (1.2, z_floor_n + 6.4))):
            ring = []
            for k in range(n_arc + 1):
                ang = -0.48 * math.pi + 0.96 * math.pi * k / n_arc
                px = PYRAMID_BASE * 0.5 - 3.0 + math.cos(ang) * r_out
                py = math.sin(ang) * (r_out * 1.15)
                px = min(px, SIZE[0] * 0.5 - 0.35)
                pz = z_hi + (fbm2(px, py, 6.0, 81.0) - 0.5) * 0.75 * (fi_r / 3.0)
                ring.append((px, py, pz))
            fan_rings.append(ring)
        add_loft_grid(
            m, fan_rings,
            lambda iz, iu, x, y, z, *n: pick_ramp(pal["sand"], clamp(0.15 + 0.65 * fbm2(x, y, 7.0, 83.0), 0.05, 0.95)),
            closed_u=False, cap_bottom=False, cap_top=False, smooth=True, auto_outward=False,
        )
        if lod == 0:
            # Scattered fallen granite & limestone demolition boulders across the debris cone
            for k in range(22):
                h0 = hash01(k * 13.1 + 3.0)
                h1 = hash01(k * 29.3 + 7.0)
                rx = PYRAMID_BASE * 0.5 - 2.6 + 6.8 * h0
                ry = (h1 - 0.5) * 18.0 * (0.45 + 0.55 * h0)
                rz = z_floor_n + 0.35 + 5.2 * (1.0 - h0)
                bw = 1.0 + 1.6 * hash01(k * 41.7)
                bl = 0.9 + 1.4 * hash01(k * 53.9)
                bh = 0.65 + 1.1 * hash01(k * 67.1)
                mat = pick_ramp(pal["granite"] if k % 3 == 0 else pal["giza"], 0.15 + 0.55 * hash01(k * 17.3))
                m.block(rx, ry, rz - 0.4, bw, bl, bh + 0.4, mat, top=(bw * 0.72, bl * 0.70))

    # 6. East Mortuary Temple ruin (-Y side; weathered limestone & mudbrick walls)
    z_mt = max(tz(0.0, -51.0) + 0.55, Z_GRADE + 0.35)
    ruined_mortuary_temple(
        m, 0.0, -51.0, BASE_Z, z_mt, pal, lod,
        length=30.0, width=6.2, has_basalt=False,
        wall_ramp=(pal["giza"][2], pal["mudbrick"], pal["giza"][4]), seed=79.0,
    )


if __name__ == "__main__":
    export("giza-menkaure-pyramid", SIZE, build, grade=GRADE)
