#!/usr/bin/env python3
"""4K photoreal PBR surface & paint synthesizer for the Albatros D.Va (Spec 0176).

100% original Iron Skies procedural textures (Protected ADR-0015; zero external image inputs).
Scheme: Authentic 1917–1918 Idflieg Albatros D.Va — natural varnished golden-honey birch
plywood semi-monocoque fuselage with paneled seams & grain, pale grey-green enameled
aluminum nose cowling panels, dark green & mauve-violet wavy upper wing/tail camouflage
over pale sky-blue doped-linen undersides, curved-arm 1917 Imperial German Eisernes Kreuz
(zero swastikas), and starboard Mercedes D.IIIaü exhaust soot & airfield mud weathering.

Usage:
    python3 tools/blender/build_albatros_dva_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ww1_skin_common import (  # noqa: E402
    add_groove,
    height_to_opengl_normal,
    load_bake_buffers,
    paint_eisernes_kreuz,
    save_pbr_outputs,
    smoothstep,
    value_noise_3d,
)

COL_PLY_BASE = np.array([182, 134, 72], dtype=np.float32) / 255.0
COL_PLY_DARK = np.array([144, 98, 48], dtype=np.float32) / 255.0
COL_PLY_LIGHT = np.array([204, 158, 92], dtype=np.float32) / 255.0
COL_NOSE_GREY = np.array([138, 146, 136], dtype=np.float32) / 255.0
COL_WING_GREEN = np.array([62, 86, 52], dtype=np.float32) / 255.0
COL_WING_MAUVE = np.array([104, 82, 108], dtype=np.float32) / 255.0
COL_SKY_BLUE = np.array([148, 184, 198], dtype=np.float32) / 255.0
COL_STRUT_GREY = np.array([124, 132, 120], dtype=np.float32) / 255.0
COL_ALUM_CHIP = np.array([178, 182, 186], dtype=np.float32) / 255.0
COL_SOOT = np.array([20, 18, 16], dtype=np.float32) / 255.0
COL_OIL = np.array([30, 24, 14], dtype=np.float32) / 255.0
COL_MUD = np.array([88, 74, 54], dtype=np.float32) / 255.0


def synthesize(cache_dir: str, texture_dir: str) -> None:
    print("[albatros-dva-skin] Loading 4K geometry buffers & 2K Cycles AO...")
    b = load_bake_buffers(cache_dir, texture_dir, "albatros-dva")
    H, W = b["H"], b["W"]
    X, Y, Z, absX = b["X"], b["Y"], b["Z"], b["absX"]
    Nx, Nz, tag, valid, ao_4k = b["Nx"], b["Nz"], b["tag"], b["valid"], b["ao_4k"]

    # Part tags: 0=fuselage, 1=wings, 2=tailplane/elevators, 3=fin/rudder, 4=ailerons, 5=struts/axle
    is_fuse = tag == 0
    is_wing = tag == 1
    is_htail = tag == 2
    is_vtail = tag == 3
    is_aileron = tag == 4
    is_strut = tag == 5
    is_wing_all = is_wing | is_aileron
    is_upper_wing = is_wing_all & (Z > 0.30)
    is_lower_wing = is_wing_all & (Z <= 0.30)
    is_nose_metal = is_fuse & (Y > 0.72)
    is_fuse_ply = is_fuse & (Y <= 0.72)
    is_fabric = is_wing_all | is_htail | is_vtail

    print("[albatros-dva-skin] Synthesizing birch-plywood fuselage & mauve/green wing camo...")
    n_broad = value_noise_3d(X, Y, Z, 0.80, 211)
    n_mid = value_noise_3d(X, Y, Z, 3.2, 212)
    n_fine = value_noise_3d(X, Y, Z, 14.0, 213)
    n_micro = value_noise_3d(X, Y, Z, 46.0, 214)
    n_stream = value_noise_3d(X * 4.5, Y * 0.45, Z * 4.5, 2.5, 215)

    # 1. Varnished birch-plywood fuselage (per-panel tone shift + longitudinal wood grain!)
    panel_idx = np.floor((Y + 5.0) / 0.72).astype(np.int32)
    panel_shift = ((panel_idx * 73) % 11).astype(np.float32) / 11.0 - 0.5
    wood_grain = np.sin(Z * 42.0 + X * 26.0 + 3.2 * n_mid + 0.8 * np.sin(Y * 3.5)) * 0.5 + 0.5
    ply_t = np.clip(0.5 + 0.32 * (wood_grain - 0.5) + 0.24 * (n_broad - 0.5) + 0.16 * panel_shift, 0.0, 1.0)
    col_ply = (
        COL_PLY_DARK[None, None, :] * (1.0 - ply_t[:, :, None])
        + COL_PLY_LIGHT[None, None, :] * ply_t[:, :, None]
    ) * (0.96 + 0.05 * (n_fine[:, :, None] - 0.5))

    # Pale grey-green sheet-aluminum forward engine cowling panels
    col_metal = COL_NOSE_GREY[None, None, :] * (0.95 + 0.08 * (n_broad[:, :, None] - 0.5) + 0.03 * (n_fine[:, :, None] - 0.5))

    # 2. Mauve & dark green wavy upper wing/tail camouflage over pale sky-blue undersides
    warp = 0.55 * (n_broad - 0.5) + 0.22 * (n_mid - 0.5)
    camo_wave = np.sin(0.68 * X + 1.05 * Y + 0.40 * Z + warp * 3.0 + 0.35)
    mauve_w = smoothstep(-0.08, 0.14, camo_wave)
    fab_grain = 0.96 + 0.06 * (n_broad - 0.5) + 0.04 * (n_mid - 0.5) + 0.02 * (n_fine - 0.5)
    col_upper_camo = (
        COL_WING_GREEN[None, None, :] * (1.0 - mauve_w[:, :, None])
        + COL_WING_MAUVE[None, None, :] * mauve_w[:, :, None]
    ) * fab_grain[:, :, None]
    col_under_blue = COL_SKY_BLUE[None, None, :] * fab_grain[:, :, None]

    wing_top_m = smoothstep(-0.10, 0.10, Nz)
    col_wing = col_under_blue * (1.0 - wing_top_m[:, :, None]) + col_upper_camo * wing_top_m[:, :, None]
    col_strut = COL_STRUT_GREY[None, None, :] * (0.94 + 0.08 * (n_mid[:, :, None] - 0.5))

    albedo = np.where(
        is_fuse_ply[:, :, None],
        col_ply,
        np.where(
            is_nose_metal[:, :, None],
            col_metal,
            np.where(
                is_strut[:, :, None],
                col_strut,
                np.where(is_vtail[:, :, None], col_upper_camo, col_wing),
            ),
        ),
    )

    # 3. Authentic 1917 Imperial German Eisernes Kreuz (zero swastikas!)
    print("[albatros-dva-skin] Painting 1917 Imperial German Eisernes Kreuz...")
    mark_grain = 0.95 + 0.07 * (n_mid[:, :, None] - 0.5) + 0.03 * (n_fine[:, :, None] - 0.5)
    marking_mask = np.zeros((H, W), dtype=np.float32)

    # Upper wing top crosses (|X| = 3.42 m, Y = -0.07 m, half_size = 0.52 m, white square field)
    uw_top = is_upper_wing & (Nz > 0.45) & (absX > 2.70) & (absX < 4.15) & (Y > -0.75) & (Y < 0.65)
    albedo, marking_mask = paint_eisernes_kreuz(
        albedo, marking_mask, uw_top, absX - 3.42, Y - (-0.07), half_size=0.52, grain=mark_grain, white_field=True
    )
    # Lower wing underside crosses (|X| = 3.55 m, Y = -0.08 m, half_size = 0.42 m, white outline)
    lw_bot = is_lower_wing & (Nz < -0.45) & (absX > 2.95) & (absX < 4.15) & (Y > -0.62) & (Y < 0.48)
    albedo, marking_mask = paint_eisernes_kreuz(
        albedo, marking_mask, lw_bot, absX - 3.55, Y - (-0.08), half_size=0.42, grain=mark_grain, white_field=False, border_frac=0.16
    )
    # Rear plywood fuselage flank crosses (both sides at Y = -2.44 m, Z = +0.06 m, half_size = 0.34 m)
    fuse_x = is_fuse & (np.abs(Nx) > 0.45) & (Y > -2.92) & (Y < -1.96) & (Z > -0.38) & (Z < 0.50)
    albedo, marking_mask = paint_eisernes_kreuz(
        albedo, marking_mask, fuse_x, Y - (-2.44), Z - 0.06, half_size=0.34, grain=mark_grain, white_field=False, border_frac=0.15
    )
    # Rudder cross (both sides at Y = -4.60 m, Z = +0.66 m, half_size = 0.25 m)
    rud_x = is_vtail & (np.abs(Nx) > 0.45) & (Y > -4.92) & (Y < -4.25) & (Z > 0.32) & (Z < 1.00)
    albedo, marking_mask = paint_eisernes_kreuz(
        albedo, marking_mask, rud_x, Y - (-4.60), Z - 0.66, half_size=0.25, grain=mark_grain, white_field=False, border_frac=0.16
    )

    # 4. 4K Physical relief: wing doped-linen rib scalloping + plywood bulkhead panel seams
    print("[albatros-dva-skin] Synthesizing 4K rib scalloping & birch-plywood bulkhead seams...")
    height = np.zeros((H, W), dtype=np.float32)
    cavity = np.ones((H, W), dtype=np.float32)
    wear_edge_prox = np.zeros((H, W), dtype=np.float32)

    # Upper & lower wing rib scalloping (~0.24 m rib pitch; plywood leading edge forward 16%)
    w_le_y = np.where(is_upper_wing, 0.67, 0.47)
    w_ch = np.where(is_upper_wing, 1.52, 1.08)
    w_cf = np.clip((w_le_y - Y) / w_ch, 0.0, 1.0)
    w_env = smoothstep(0.14, 0.24, w_cf) * (1.0 - smoothstep(0.95, 1.00, w_cf))
    rib_p = (absX % 0.24) / 0.24
    rib_d = np.minimum(rib_p, 1.0 - rib_p) * 0.24
    rib_crown = np.exp(-((rib_d / 0.015) ** 2))
    height[:] += np.where(is_wing_all, (rib_crown * 0.40 - 0.22 * np.sin(rib_p * math.pi)) * w_env, 0.0)
    albedo = np.clip(
        albedo * (1.0 + np.where(is_wing_all, (rib_crown * 0.055 - 0.038 * np.sin(rib_p * math.pi)) * w_env, 0.0)[:, :, None]),
        0.0, 1.0,
    )
    cavity[:] *= 1.0 - np.where(is_wing_all, np.sin(rib_p * math.pi) * 0.06 * w_env, 0.0)

    # Horizontal & vertical tail rib relief
    ht_p = (absX % 0.20) / 0.20
    ht_d = np.minimum(ht_p, 1.0 - ht_p) * 0.20
    height[:] += np.where(is_htail, np.exp(-((ht_d / 0.013) ** 2)) * 0.30 - 0.16 * np.sin(ht_p * math.pi), 0.0)

    vt_p = ((Z + 2.0) % 0.19) / 0.19
    vt_d = np.minimum(vt_p, 1.0 - vt_p) * 0.19
    height[:] += np.where(is_vtail, np.exp(-((vt_d / 0.013) ** 2)) * 0.28 - 0.14 * np.sin(vt_p * math.pi), 0.0)

    # Semi-monocoque birch-plywood transverse bulkhead seams & aluminum engine cowling panels
    for fy in (-3.64, -2.92, -2.20, -1.48, -0.76, -0.04, 0.72, 1.15, 1.54):
        is_m_seam = fy >= 0.70
        add_groove(
            height, cavity, wear_edge_prox, np.abs(Y - fy), is_fuse,
            0.0036, 0.44 if is_m_seam else 0.30, 0.26 if is_m_seam else 0.20,
            edge_wear=0.60 if is_m_seam else 0.15,
        )
    for fz in (-0.20, 0.28):
        add_groove(height, cavity, wear_edge_prox, np.abs(Z - fz), is_fuse, 0.0032, 0.26, 0.18, edge_wear=0.25)

    weave = np.sin(X * 195.0) * np.sin(Y * 195.0) * 0.013 + (n_micro - 0.5) * 0.020
    height[:] += np.where(is_fabric, weave, (wood_grain - 0.5) * 0.025 + (n_fine - 0.5) * 0.014)
    normal_rgb = height_to_opengl_normal(height, strength=3.8)

    # 5. Mercedes D.IIIaü starboard exhaust soot, engine oil & muddy-field splatter
    print("[albatros-dva-skin] Adding Mercedes starboard exhaust soot, oil & airfield mud...")
    exh_stbd = np.where(
        is_fuse & (X > 0.05) & (Y > -1.80) & (Y < 1.30),
        smoothstep(1.30, 0.10, Y) * smoothstep(-1.80, -0.10, Y)
        * np.exp(-(((Z - 0.35) / 0.28) ** 2))
        * (0.42 + 0.58 * n_stream) * 0.62,
        0.0,
    )
    oil_belly = np.where(
        is_fuse & (Nz < -0.15) & (Y > -1.20) & (Y < 1.55),
        smoothstep(1.55, 0.70, Y) * smoothstep(-1.20, 0.20, Y) * (0.35 + 0.65 * n_stream) * 0.45,
        0.0,
    )
    mud_m = np.where(
        (is_fuse | is_lower_wing | is_strut) & (Nz < -0.08) & (absX < 1.75) & (Y > -1.30) & (Y < 1.00),
        smoothstep(0.48, 0.78, n_mid) * 0.36,
        0.0,
    )
    metal_chip = np.where(
        is_nose_metal,
        smoothstep(0.56, 0.84, wear_edge_prox * (0.55 + 0.65 * n_fine)),
        0.0,
    ) * 0.60

    albedo = albedo * (1.0 - exh_stbd[:, :, None]) + COL_SOOT[None, None, :] * exh_stbd[:, :, None]
    albedo = albedo * (1.0 - oil_belly[:, :, None]) + COL_OIL[None, None, :] * oil_belly[:, :, None]
    albedo = albedo * (1.0 - mud_m[:, :, None]) + COL_MUD[None, None, :] * mud_m[:, :, None]
    albedo = albedo * (1.0 - metal_chip[:, :, None]) + COL_ALUM_CHIP[None, None, :] * metal_chip[:, :, None]

    ao_final = np.clip(ao_4k * cavity, 0.20, 1.0)
    albedo = np.clip(albedo * (0.80 + 0.20 * ao_final[:, :, None]), 0.0, 1.0)

    # PBR Roughness & Metallic: glossy-satin varnished birch plywood, semi-matte doped linen, enameled nose alloy
    rough = np.where(
        is_fuse_ply,
        0.46 + 0.08 * (n_mid - 0.5),
        np.where(
            is_nose_metal,
            0.44 + 0.10 * (n_mid - 0.5),
            0.76 + 0.08 * (n_mid - 0.5) + 0.04 * (n_fine - 0.5),
        ),
    ).astype(np.float32)
    rough = rough * (1.0 - oil_belly * 0.55) + 0.26 * (oil_belly * 0.55)
    rough = rough * (1.0 - metal_chip) + 0.30 * metal_chip
    rough = np.clip(rough + mud_m * 0.15 - marking_mask * 0.05, 0.22, 0.94)

    metal = np.where(is_nose_metal, 0.32, 0.02).astype(np.float32)
    metal = np.clip(metal * (1.0 - metal_chip) + 0.84 * metal_chip, 0.0, 0.88)

    save_pbr_outputs(b["out"], "albatros-dva", albedo, normal_rgb, ao_final, rough, metal, valid, COL_PLY_BASE)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(f"Usage: {sys.argv[0]} <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
