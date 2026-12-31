#!/usr/bin/env python3
"""4K photoreal PBR surface & paint synthesizer for the Fokker Dr.I Triplane (Spec 0176).

100% original Iron Skies procedural textures (Protected ADR-0015; zero external image inputs).
Scheme: Jasta 11 overall crimson-vermilion doped linen, white balanced comma rudder,
April 1918 Imperial German straight-armed Balkenkreuz (zero swastikas), aluminum
horseshoe cowling edge wear, pronounced triplane rib-tape scalloping, and Oberursel Ur.II
total-loss castor oil streaking along the belly and lower wing roots.

Usage:
    python3 tools/blender/build_fokker_dr1_skin.py <cache_dir> <texture_dir>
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
    paint_balkenkreuz_1918,
    save_pbr_outputs,
    smoothstep,
    value_noise_3d,
)

COL_CRIMSON = np.array([156, 26, 22], dtype=np.float32) / 255.0
COL_CRIMSON_DEEP = np.array([118, 18, 16], dtype=np.float32) / 255.0
COL_CRIMSON_FADE = np.array([178, 42, 34], dtype=np.float32) / 255.0
COL_WHITE_RUDDER = np.array([228, 222, 206], dtype=np.float32) / 255.0
COL_ALUM_CHIP = np.array([174, 178, 182], dtype=np.float32) / 255.0
COL_OIL = np.array([34, 24, 12], dtype=np.float32) / 255.0
COL_SOOT = np.array([20, 18, 16], dtype=np.float32) / 255.0
COL_MUD = np.array([86, 72, 52], dtype=np.float32) / 255.0


def synthesize(cache_dir: str, texture_dir: str) -> None:
    print("[fokker-dr1-skin] Loading 4K geometry buffers & 2K Cycles AO...")
    b = load_bake_buffers(cache_dir, texture_dir, "fokker-dr1")
    H, W = b["H"], b["W"]
    X, Y, Z, absX = b["X"], b["Y"], b["Z"], b["absX"]
    Nx, Nz, tag, valid, ao_4k = b["Nx"], b["Nz"], b["tag"], b["valid"], b["ao_4k"]

    # Part tags: 0=fuselage, 1=wings, 2=tailplane/elevators, 3=rudder, 4=ailerons, 5=struts/axle-wing, 6=cowling
    is_fuse = tag == 0
    is_wing = tag == 1
    is_htail = tag == 2
    is_rudder = tag == 3
    is_aileron = tag == 4
    is_strut = tag == 5
    is_cowl = tag == 6
    is_wing_all = is_wing | is_aileron
    is_upper_wing = is_wing_all & (Z > 0.90)
    is_lower_wing = is_wing_all & (Z < 0.00)
    is_fabric = is_wing_all | is_htail | is_rudder | (is_fuse & (Y < 0.35))
    is_metal = is_cowl | (is_fuse & (Y >= 0.35))

    print("[fokker-dr1-skin] Synthesizing Jasta 11 crimson brushwork & doped linen...")
    n_broad = value_noise_3d(X, Y, Z, 0.95, 111)
    n_mid = value_noise_3d(X, Y, Z, 3.6, 112)
    n_fine = value_noise_3d(X, Y, Z, 14.0, 113)
    n_micro = value_noise_3d(X, Y, Z, 48.0, 114)
    # Subtle hand-brushed diagonal/chordwise streak grain over linen
    n_brush = value_noise_3d(X * 1.4, Y * 5.2, Z * 2.2, 3.8, 115)
    n_stream = value_noise_3d(X * 4.5, Y * 0.55, Z * 4.5, 2.6, 116)

    grain = (
        0.95
        + 0.065 * (n_broad - 0.5)
        + 0.055 * (n_brush - 0.5)
        + 0.030 * (n_fine - 0.5)
        + 0.016 * (n_micro - 0.5)
    )
    sun_fade = np.clip(Nz, 0.0, 1.0) * (0.14 + 0.24 * n_broad)
    belly_shade = np.clip(-Nz, 0.0, 1.0) * (0.18 + 0.14 * n_broad)

    base_red = (
        COL_CRIMSON[None, None, :] * (1.0 - sun_fade[:, :, None])
        + COL_CRIMSON_FADE[None, None, :] * sun_fade[:, :, None]
    )
    base_red = base_red * (1.0 - belly_shade[:, :, None]) + COL_CRIMSON_DEEP[None, None, :] * belly_shade[:, :, None]
    albedo = base_red * grain[:, :, None]

    # Classic white painted balanced comma rudder
    white_rud = COL_WHITE_RUDDER[None, None, :] * (0.95 + 0.08 * (n_mid[:, :, None] - 0.5))
    albedo = np.where(is_rudder[:, :, None], white_rud, albedo)

    # 2. Authentic April 1918 Imperial German Balkenkreuz (zero swastikas!)
    print("[fokker-dr1-skin] Painting 1918 Imperial German Balkenkreuz...")
    mark_grain = 0.94 + 0.08 * (n_mid[:, :, None] - 0.5) + 0.03 * (n_fine[:, :, None] - 0.5)
    marking_mask = np.zeros((H, W), dtype=np.float32)

    # Upper wing top crosses (|X| = 1.65 m, Y = +0.30 m, half_size = 0.41 m)
    uw_top = is_upper_wing & (Nz > 0.45) & (absX > 1.05) & (absX < 2.25) & (Y > -0.25) & (Y < 0.85)
    albedo, marking_mask = paint_balkenkreuz_1918(
        albedo, marking_mask, uw_top, absX - 1.65, Y - 0.30, half_size=0.41, grain=mark_grain, white_border=True
    )
    # Lower wing underside crosses (|X| = 2.02 m, Y = -0.16 m, half_size = 0.40 m)
    lw_bot = is_lower_wing & (Nz < -0.45) & (absX > 1.45) & (absX < 2.60) & (Y > -0.70) & (Y < 0.40)
    albedo, marking_mask = paint_balkenkreuz_1918(
        albedo, marking_mask, lw_bot, absX - 2.02, Y - (-0.16), half_size=0.40, grain=mark_grain, white_border=True
    )
    # Rear fuselage flank crosses (both sides at Y = -1.85 m, Z = +0.08 m, half_size = 0.27 m)
    fuse_x = is_fuse & (np.abs(Nx) > 0.45) & (Y > -2.25) & (Y < -1.45) & (Z > -0.30) & (Z < 0.46)
    albedo, marking_mask = paint_balkenkreuz_1918(
        albedo, marking_mask, fuse_x, Y - (-1.85), Z - 0.08, half_size=0.27, grain=mark_grain, white_border=True
    )
    # White comma rudder cross (both sides at Y = -3.90 m, Z = +0.52 m, half_size = 0.28 m, pure black on white)
    rud_x = is_rudder & (np.abs(Nx) > 0.45) & (Y > -4.25) & (Y < -3.55) & (Z > 0.16) & (Z < 0.88)
    albedo, marking_mask = paint_balkenkreuz_1918(
        albedo, marking_mask, rud_x, Y - (-3.90), Z - 0.52, half_size=0.28, grain=mark_grain, white_border=False
    )

    # 3. 4K Physical relief: triplane doped-linen rib scalloping, steel-tube longerons & cowling seams
    print("[fokker-dr1-skin] Synthesizing 4K triplane rib scalloping, longerons & cowling seams...")
    height = np.zeros((H, W), dtype=np.float32)
    cavity = np.ones((H, W), dtype=np.float32)
    wear_edge_prox = np.zeros((H, W), dtype=np.float32)

    # Triplane wings (thick cantilever plywood leading edge forward 22%, doped-linen ribs aft ~0.22 m pitch)
    rib_p = (absX % 0.22) / 0.22
    rib_d = np.minimum(rib_p, 1.0 - rib_p) * 0.22
    rib_crown = np.exp(-((rib_d / 0.015) ** 2))
    rib_sag = -0.52 * np.sin(rib_p * math.pi)
    # Smooth plywood leading-edge D-box on forward 22% of each wing
    w_le_y = np.where(Z > 0.90, 0.79, np.where(Z > 0.25, 0.56, 0.34))
    w_c_frac = np.clip((w_le_y - Y) / 1.00, 0.0, 1.0)
    w_fab_env = smoothstep(0.18, 0.28, w_c_frac) * (1.0 - smoothstep(0.95, 1.00, w_c_frac))
    height[:] += np.where(is_wing_all, (rib_crown * 0.42 + rib_sag * 0.22) * w_fab_env, 0.0)
    albedo = np.clip(
        albedo * (1.0 + np.where(is_wing_all, (rib_crown * 0.055 - 0.040 * np.sin(rib_p * math.pi)) * w_fab_env, 0.0)[:, :, None]),
        0.0, 1.0,
    )
    cavity[:] *= 1.0 - np.where(is_wing_all, np.sin(rib_p * math.pi) * 0.065 * w_fab_env, 0.0)
    add_groove(height, cavity, wear_edge_prox, np.abs(w_c_frac - 0.22), is_wing, 0.0045, 0.28, 0.18)

    # Tailplane & elevators rib scalloping (~0.19 m pitch)
    ht_p = (absX % 0.19) / 0.19
    ht_d = np.minimum(ht_p, 1.0 - ht_p) * 0.19
    height[:] += np.where(is_htail, np.exp(-((ht_d / 0.013) ** 2)) * 0.34 - 0.18 * np.sin(ht_p * math.pi), 0.0)

    # Rudder tube ribs (~0.18 m vertical pitch)
    vt_p = ((Z + 2.0) % 0.18) / 0.18
    vt_d = np.minimum(vt_p, 1.0 - vt_p) * 0.18
    height[:] += np.where(is_rudder, np.exp(-((vt_d / 0.013) ** 2)) * 0.30 - 0.16 * np.sin(vt_p * math.pi), 0.0)

    # Welded steel-tube fuselage longeron stringers & forward aluminum panel seams
    for sz in (-0.28, -0.04, 0.20, 0.42):
        ridge = np.where(is_fuse & (Y < 0.35) & (np.abs(Nx) > 0.35), np.exp(-(((Z - sz) / 0.014) ** 2)), 0.0)
        height[:] += ridge * 0.18
    for fy in (-0.30, 0.08, 0.36, 0.68, 0.90, 1.18):
        add_groove(height, cavity, wear_edge_prox, np.abs(Y - fy), is_fuse | is_cowl, 0.0038, 0.42 if fy >= 0.35 else 0.26, 0.26, edge_wear=0.60 if fy >= 0.35 else 0.18)

    weave = np.sin(X * 200.0) * np.sin(Y * 200.0) * 0.014 + (n_micro - 0.5) * 0.020
    height[:] += np.where(is_fabric, weave, (n_fine - 0.5) * 0.016)
    normal_rgb = height_to_opengl_normal(height, strength=4.0)

    # 4. Oberursel Ur.II total-loss castor oil streaking, aluminum cowling chips & grass-field mud
    print("[fokker-dr1-skin] Adding Oberursel rotary castor-oil spray, cowling chips & mud...")
    castor_oil = np.where(
        (is_fuse | is_cowl | is_lower_wing) & (Y < 1.25) & (Y > -2.0) & (Z < 0.25) & (absX < 1.10),
        smoothstep(1.25, 0.45, Y) * smoothstep(-2.0, 0.10, Y) * smoothstep(0.25, -0.25, Z)
        * (0.38 + 0.62 * n_stream) * 0.68,
        0.0,
    )
    cowl_soot = np.where(
        is_cowl & (Z < -0.10),
        smoothstep(-0.10, -0.35, Z) * (0.45 + 0.55 * n_mid) * 0.55,
        0.0,
    )
    mud_m = np.where(
        (is_fuse | is_lower_wing | is_strut) & (Nz < -0.08) & (absX < 1.50) & (Y > -1.20) & (Y < 0.90),
        smoothstep(0.48, 0.78, n_mid) * 0.38,
        0.0,
    )
    metal_chip = np.where(
        is_metal,
        smoothstep(0.56, 0.84, wear_edge_prox * (0.55 + 0.65 * n_fine)),
        0.0,
    ) * 0.62

    albedo = albedo * (1.0 - castor_oil[:, :, None]) + COL_OIL[None, None, :] * castor_oil[:, :, None]
    albedo = albedo * (1.0 - cowl_soot[:, :, None]) + COL_SOOT[None, None, :] * cowl_soot[:, :, None]
    albedo = albedo * (1.0 - mud_m[:, :, None]) + COL_MUD[None, None, :] * mud_m[:, :, None]
    albedo = albedo * (1.0 - metal_chip[:, :, None]) + COL_ALUM_CHIP[None, None, :] * metal_chip[:, :, None]

    ao_final = np.clip(ao_4k * cavity, 0.20, 1.0)
    albedo = np.clip(albedo * (0.80 + 0.20 * ao_final[:, :, None]), 0.0, 1.0)

    # PBR Roughness & Metallic (satin-doped crimson linen, glossy castor oil, brushed cowling aluminum)
    rough = np.where(
        is_metal,
        0.46 + 0.10 * (n_mid - 0.5),
        0.68 + 0.09 * (n_mid - 0.5) + 0.04 * (n_fine - 0.5),
    ).astype(np.float32)
    rough = rough * (1.0 - castor_oil * 0.62) + 0.24 * (castor_oil * 0.62)
    rough = rough * (1.0 - metal_chip) + 0.32 * metal_chip
    rough = np.clip(rough + mud_m * 0.14 - marking_mask * 0.05, 0.22, 0.94)

    metal = np.where(is_metal, 0.24, 0.02).astype(np.float32)
    metal = np.clip(metal * (1.0 - metal_chip) + 0.82 * metal_chip, 0.0, 0.88)

    save_pbr_outputs(b["out"], "fokker-dr1", albedo, normal_rgb, ao_final, rough, metal, valid, COL_CRIMSON)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(f"Usage: {sys.argv[0]} <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
