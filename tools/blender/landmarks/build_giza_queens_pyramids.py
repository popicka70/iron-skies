"""Giza Queens' Pyramids (G1-a, G1-b, G1-c, G3-a, G3-b, G3-c) — mid-1944 (spec 0025).

Upgraded sculpted archaeological pyramid builders (colour-only PBR, zero textures,
<= 0.43 linear RGB):
  * G1-a Hetepheres I (way/198032492) — 30.25 m weathered running-bond limestone pyramid
  * G1-b Meritites I  (way/219797724) — 30.00 m weathered running-bond limestone pyramid
  * G1-c Henutsen     (way/219797726) — 29.60 m limestone pyramid + ruined Temple of Isis
  * G3-a (Menkaure)   (way/25416060)  — 28.40 m smooth Tura cap/patches + Aswan granite base
  * G3-b (Menkaure)   (way/25416067)  — 17.50 m eroded 4-stepped unfinished core pyramid
  * G3-c (Menkaure)   (way/25416093)  — 17.50 m eroded 4-stepped unfinished core pyramid
"""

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
    summit_ruin_blocks,
)
from landmark_mesh import export  # noqa: E402

QUEENS = (
    {
        "id": "giza-queen-g1a-hetepheres",
        "size": (50.589, 49.695),
        "grade": (25.2, 24.8),
        "base": 46.7,
        "apex": 30.25,
        "summit": 4.6,
        "tiers": (24, 12, 5),
        "style": "stepped_g1",
        "seed": 101.0,
    },
    {
        "id": "giza-queen-g1b-meritites",
        "size": (53.365, 52.236),
        "grade": (26.6, 26.1),
        "base": 48.0,
        "apex": 30.0,
        "summit": 5.0,
        "tiers": (24, 12, 5),
        "style": "stepped_g1",
        "seed": 117.0,
    },
    {
        "id": "giza-queen-g1c-henutsen",
        "size": (54.292, 52.600),
        "grade": (27.1, 26.3),
        "base": 46.5,
        "apex": 29.6,
        "summit": 5.4,
        "tiers": (24, 12, 5),
        "style": "stepped_g1_isis",
        "seed": 133.0,
    },
    {
        "id": "giza-queen-g3a",
        "size": (39.981, 39.511),
        "grade": (19.9, 0.0),
        "base": 38.0,
        "apex": 28.4,
        "summit": 3.4,
        "tiers": (22, 11, 5),
        "style": "g3a_granite_base",
        "seed": 149.0,
    },
    {
        "id": "giza-queen-g3b",
        "size": (35.384, 35.988),
        "grade": (17.6, 17.9),
        "base": 31.2,
        "apex": 17.5,
        "summit": 10.2,
        "tiers": (12, 6, 3),
        "style": "four_step_unfinished",
        "seed": 165.0,
    },
    {
        "id": "giza-queen-g3c",
        "size": (31.443, 33.601),
        "grade": (15.7, 16.8),
        "base": 30.0,
        "apex": 17.5,
        "summit": 9.8,
        "tiers": (12, 6, 3),
        "style": "four_step_unfinished",
        "seed": 181.0,
    },
)


def _make_builder(spec):
    sx, sy = spec["size"]
    base = spec["base"]
    apex = spec["apex"]
    summit = spec["summit"]
    style = spec["style"]
    tiers = spec["tiers"]
    seed = spec["seed"]

    def build(m, lod):
        pal = egypt_palette()
        tz = egypt_terrain_z(spec["id"])

        # DEM-conforming desert sand & limestone scree talus apron (-9 m skirt)
        desert_talus_apron(
            m, sx, sy, base, base, -9.0, 0.0, pal, lod,
            bank_h=1.25, terrain_z=tz, slope_tan=1.25, scatter_boulders=(lod == 0), seed=seed,
        )
        z0 = 0.35

        if style == "four_step_unfinished":
            # Authentic eroded 4-stepped unfinished mastaba-pyramid (G3-b & G3-c)
            n_steps = 4 if lod < 2 else 3
            dz_step = (apex - z0) / n_steps
            courses_per_step = (4, 2, 1)[lod]
            for step_i in range(n_steps):
                t0 = step_i / n_steps
                w_bot = base * (1.0 - t0 * 0.65)
                w_top = w_bot * 0.87
                zb = z0 + step_i * dz_step
                zt = zb + dz_step
                sculpted_pyramid(
                    m, zb, zt, w_bot, w_top, courses_per_step,
                    pal["giza"], lod,
                    block_len=4.6, riser_slope=0.78, depth_jitter=0.22,
                    corner_erosion=0.40, missing_rate=0.05,
                    seed=seed + step_i * 19.0,
                )
                if lod < 2 and step_i < n_steps - 1:
                    m.block(0.0, 0.0, zt - 0.15, w_top + 0.3, w_top + 0.3, 0.25, pal["sand"][1])
            summit_ruin_blocks(m, apex, summit, pal["giza"], lod, seed=seed + 5.0)
            return

        if style == "g3a_granite_base":
            gran_h = 3.2
            w_mid = base * (1.0 - gran_h / (apex - z0)) + summit * (gran_h / (apex - z0))
            sculpted_pyramid(
                m, z0, z0 + gran_h, base, w_mid, (4, 2, 1)[lod],
                pal["granite"], lod,
                block_len=4.8, riser_slope=0.76, depth_jitter=0.20,
                corner_erosion=0.26, missing_rate=0.02, seed=seed + 3.0,
            )

            def g3a_casing(fi, u_norm, z):
                if z > 18.0 and fbm2(fi * 17.0 + u_norm * 10.0, z * 0.5, 6.0, seed) > 0.42:
                    return (True, pal["tura"])
                return (False, None)

            sculpted_pyramid(
                m, z0 + gran_h, apex, w_mid, summit, tiers[lod],
                pal["giza"], lod,
                block_len=4.8, riser_slope=0.86, depth_jitter=0.20,
                corner_erosion=0.35, missing_rate=0.03,
                casing_fn=g3a_casing, seed=seed + 9.0,
            )
            summit_ruin_blocks(m, apex, summit, pal["giza"], lod, seed=seed + 13.0)
            return

        # G1-a, G1-b, G1-c stepped weathered limestone pyramids
        sculpted_pyramid(
            m, z0, apex, base, summit, tiers[lod],
            pal["giza"], lod,
            block_len=5.2, riser_slope=0.86, depth_jitter=0.20,
            corner_erosion=0.40, missing_rate=0.03, seed=seed,
        )
        summit_ruin_blocks(m, apex, summit, pal["giza"], lod, seed=seed + 7.0)

        # Eastern mortuary chapel ruin (-Y side; G1-c features larger Temple of Isis ruins)
        if lod < 2:
            cy = -(base * 0.5 + 1.8)
            z_ch = max(tz(0.0, cy) + 0.45, z0)
            if style == "stepped_g1_isis":
                ruined_mortuary_temple(
                    m, 0.0, cy, -9.0, z_ch, pal, lod,
                    length=16.5, width=4.6, has_basalt=False, seed=seed + 21.0,
                )
            else:
                cy = -(base * 0.5 + 1.2)
                m.block(0.0, cy, -9.0, 9.0, 3.2, z_ch + 9.15, pal["plateau"])
                for k in range(3 if lod == 0 else 2):
                    wx = -3.0 + k * 3.0
                    m.block(wx, cy - 0.8, z_ch, 2.4, 1.1, 1.1 + 0.8 * hash01(k + seed),
                            pick_ramp(pal["giza"], 0.25 + 0.4 * hash01(k * 7.3 + seed)))

    return build


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    target_id = args[0] if args else None
    for spec in QUEENS:
        if target_id and spec["id"] != target_id:
            continue
        if "--" in sys.argv and target_id:
            sys.argv = sys.argv[:sys.argv.index("--")]
        export(spec["id"], spec["size"], _make_builder(spec), grade=spec["grade"])


if __name__ == "__main__":
    main()
