#!/usr/bin/env python3
"""4K photoreal PBR surface & paint synthesizer for the Sopwith F.1 Camel (Spec 0177).

100% original Iron Skies procedural textures (Protected ADR-0015; zero external image inputs).
Scheme: RFC/RAF PC10 olive-drab upper surfaces over warm clear-doped linen undersides,
varnished dark mahogany cockpit deck & side fairings, brushed aluminum cowling & nose
side plates, crisp white squadron identification band aft of cockpit, British RFC/RAF
Type A blue-white-red roundels on upper/lower wings & fuselage sides, vertical red-white-blue
rudder flash, doped-linen rib scalloping, and Clerget 9B total-loss castor-oil streaking.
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
    paint_roundel,
    save_pbr_outputs,
    smoothstep,
    value_noise_3d,
)

COL_PC10 = np.array([72, 66, 38], dtype=np.float32) / 255.0
COL_PC10_SUN = np.array([92, 82, 48], dtype=np.float32) / 255.0
COL_CDL = np.array([212, 198, 164], dtype=np.float32) / 255.0
COL_CDL_SHADE = np.array([180, 166, 134], dtype=np.float32) / 255.0
COL_MAHOGANY = np.array([98, 48, 22], dtype=np.float32) / 255.0
COL_MAHOGANY_DARK = np.array([62, 28, 12], dtype=np.float32) / 255.0
COL_ALUM = np.array([188, 192, 196], dtype=np.float32) / 255.0
COL_ALUM_DARK = np.array([136, 140, 144], dtype=np.float32) / 255.0
COL_RAF_BLUE = np.array([30, 48, 108], dtype=np.float32) / 255.0
COL_RAF_WHITE = np.array([232, 226, 210], dtype=np.float32) / 255.0
COL_RAF_RED = np.array([156, 36, 34], dtype=np.float32) / 255.0
COL_OIL = np.array([34, 24, 12], dtype=np.float32) / 255.0
COL_MUD = np.array([84, 70, 50], dtype=np.float32) / 255.0


def synthesize(cache_dir: str, texture_dir: str) -> None:
    print("[sopwith-camel-skin] Loading 4K geometry buffers & 2K Cycles AO...")
    b = load_bake_buffers(cache_dir, texture_dir, "sopwith-camel")
    H, W = b["H"], b["W"]
    X, Y, Z, absX = b["X"], b["Y"], b["Z"], b["absX"]
    Nx, Nz, tag, valid, ao_4k = b["Nx"], b["Nz"], b["tag"], b["valid"], b["ao_4k"]

    is_fuse = tag == 0
    is_wing = tag == 1
    is_htail = tag == 2
    is_rud_fin = tag == 3
    is_rudder = is_rud_fin & (Y < -3.65)
    is_aileron = tag == 4
    is_cowl = tag == 6
    is_wing_all = is_wing | is_aileron
    is_upper_wing = is_wing_all & (Z > 0.50)
    is_lower_wing = is_wing_all & (Z < 0.30)
    is_metal = is_cowl | (is_fuse & (Y > 0.25))
    is_wood_deck = is_fuse & (Y >= -0.60) & (Y <= 0.25) & (Z > 0.15)
    is_fabric = is_wing_all | is_htail | is_rud_fin | (is_fuse & (~is_metal) & (~is_wood_deck))

    print("[sopwith-camel-skin] Synthesizing RFC PC10 olive, mahogany deck & aluminum cowling...")
    n_broad = value_noise_3d(X, Y, Z, 0.90, 1741)
    n_mid = value_noise_3d(X, Y, Z, 3.8, 1742)
    n_fine = value_noise_3d(X, Y, Z, 15.0, 1743)
    n_micro = value_noise_3d(X, Y, Z, 48.0, 1744)
    n_stream = value_noise_3d(X * 4.5, Y * 0.55, Z * 4.5, 2.5, 1745)
    n_wood = np.sin(Y * 26.0 + n_mid * 3.2 + X * 6.0) * 0.5 + 0.5
    cowl_r = np.hypot(X, Z)
    n_spun = np.sin(cowl_r * 185.0 + n_fine * 2.5) * 0.5 + 0.5

    grain = 0.94 + 0.07 * (n_broad - 0.5) + 0.04 * (n_mid - 0.5) + 0.022 * (n_fine - 0.5)
    sun_fade = np.clip(Nz, 0.0, 1.0) * (0.16 + 0.22 * n_broad)
    pc10 = (COL_PC10[None, None, :] * (1.0 - sun_fade[:, :, None]) + COL_PC10_SUN[None, None, :] * sun_fade[:, :, None]) * grain[:, :, None]
    cdl = (COL_CDL[None, None, :] * (0.85 + 0.15 * n_broad[:, :, None]) + COL_CDL_SHADE[None, None, :] * 0.15) * grain[:, :, None]

    is_under_cdl = ((is_wing_all | is_htail) & (Nz < -0.18)) | (is_fuse & (Nz < -0.50))
    albedo = np.where(is_under_cdl[:, :, None], cdl, pc10)

    # Varnished mahogany cockpit surround & side plywood cheek panels
    wood_col = (
        COL_MAHOGANY[None, None, :] * (0.65 + 0.35 * n_wood[:, :, None])
        + COL_MAHOGANY_DARK[None, None, :] * (0.35 * (1.0 - n_wood[:, :, None]))
    ) * (0.94 + 0.08 * (n_fine[:, :, None] - 0.5))
    albedo = np.where(is_wood_deck[:, :, None], wood_col, albedo)

    # Brushed bare aluminum cowling & forward side plates
    cowl_col = (
        COL_ALUM[None, None, :] * (0.84 + 0.16 * n_spun[:, :, None])
        + COL_ALUM_DARK[None, None, :] * (0.16 * (1.0 - n_spun[:, :, None]))
    ) * (0.94 + 0.08 * (n_mid[:, :, None] - 0.5))
    albedo = np.where(is_metal[:, :, None], cowl_col, albedo)

    # 2. British RFC/RAF Type A roundels, white aft squadron band & red-white-blue rudder stripes
    print("[sopwith-camel-skin] Painting RFC Type A roundels, squadron band & tricolor rudder...")
    mark_grain = 0.94 + 0.08 * (n_mid[:, :, None] - 0.5) + 0.03 * (n_fine[:, :, None] - 0.5)
    marking_mask = np.zeros((H, W), dtype=np.float32)

    # White aft-cockpit RFC squadron identification band (Y in [-1.18, -0.92])
    sq_band = is_fuse & (Y > -1.18) & (Y < -0.92) & (Nz > -0.55)
    albedo = np.where(sq_band[:, :, None], COL_RAF_WHITE[None, None, :] * mark_grain, albedo)
    marking_mask = np.where(sq_band, 1.0, marking_mask)

    # British WW1 rudder stripes: RED leading (Y > -3.84), WHITE mid, BLUE trailing (Y < -4.02)
    rud_r = is_rudder & (Y > -3.84)
    rud_w = is_rudder & (Y <= -3.84) & (Y >= -4.02)
    rud_b = is_rudder & (Y < -4.02)
    albedo = np.where(rud_r[:, :, None], COL_RAF_RED[None, None, :] * mark_grain, albedo)
    albedo = np.where(rud_w[:, :, None], COL_RAF_WHITE[None, None, :] * mark_grain, albedo)
    albedo = np.where(rud_b[:, :, None], COL_RAF_BLUE[None, None, :] * mark_grain, albedo)
    marking_mask = np.where(is_rudder, 1.0, marking_mask)

    raf_rings = [(1.00, COL_RAF_BLUE), (0.64, COL_RAF_WHITE), (0.30, COL_RAF_RED)]
    # Upper wing top roundels (|X| = 3.35 m, Y = +0.20 m, R = 0.56 m)
    uw_top = is_upper_wing & (Nz > 0.40) & (absX > 2.60) & (absX < 4.10) & (Y > -0.45) & (Y < 0.85)
    albedo, marking_mask = paint_roundel(albedo, marking_mask, uw_top, absX - 3.35, Y - 0.20, 0.56, raf_rings, mark_grain)
    # Lower wing underside roundels (|X| = 3.35 m, Y = -0.28 m, R = 0.54 m)
    lw_bot = is_lower_wing & (Nz < -0.40) & (absX > 2.60) & (absX < 4.10) & (Y > -0.95) & (Y < 0.36)
    albedo, marking_mask = paint_roundel(albedo, marking_mask, lw_bot, absX - 3.35, Y - (-0.28), 0.54, raf_rings, mark_grain)
    # Rear fuselage flank roundels (Y = -1.82 m, Z = +0.02 m, R = 0.30 m)
    fuse_r = is_fuse & (np.abs(Nx) > 0.45) & (Y > -2.22) & (Y < -1.42) & (Z > -0.35) & (Z < 0.39)
    albedo, marking_mask = paint_roundel(albedo, marking_mask, fuse_r, Y - (-1.82), Z - 0.02, 0.30, raf_rings, mark_grain)

    # 3. 4K Physical relief: doped-linen rib scalloping, stringers & aluminum/plywood seams
    print("[sopwith-camel-skin] Synthesizing 4K biplane rib scalloping, stringers & seams...")
    height = np.zeros((H, W), dtype=np.float32)
    cavity = np.ones((H, W), dtype=np.float32)
    wear_edge_prox = np.zeros((H, W), dtype=np.float32)

    rib_p = (absX % 0.21) / 0.21
    rib_d = np.minimum(rib_p, 1.0 - rib_p) * 0.21
    rib_crown = np.exp(-((rib_d / 0.014) ** 2))
    rib_sag = -0.48 * np.sin(rib_p * math.pi)
    height[:] += np.where(is_wing_all, rib_crown * 0.42 + rib_sag * 0.22, 0.0)
    albedo = np.clip(
        albedo * (1.0 + np.where(is_wing_all, rib_crown * 0.052 - 0.038 * np.sin(rib_p * math.pi), 0.0)[:, :, None]),
        0.0, 1.0,
    )
    cavity[:] *= 1.0 - np.where(is_wing_all, np.sin(rib_p * math.pi) * 0.062, 0.0)

    ht_p = (absX % 0.19) / 0.19
    ht_d = np.minimum(ht_p, 1.0 - ht_p) * 0.19
    height[:] += np.where(is_htail, np.exp(-((ht_d / 0.013) ** 2)) * 0.32 - 0.16 * np.sin(ht_p * math.pi), 0.0)

    vt_p = ((Z + 2.0) % 0.17) / 0.17
    vt_d = np.minimum(vt_p, 1.0 - vt_p) * 0.17
    height[:] += np.where(is_rud_fin, np.exp(-((vt_d / 0.012) ** 2)) * 0.28 - 0.14 * np.sin(vt_p * math.pi), 0.0)

    for sz in (-0.34, -0.08, 0.16, 0.38):
        ridge = np.where(is_fuse & (Y < -0.58) & (np.abs(Nx) > 0.35), np.exp(-(((Z - sz) / 0.013) ** 2)), 0.0)
        height[:] += ridge * 0.18
    for fy in (-0.60, 0.05, 0.26, 0.56, 0.80, 1.02):
        add_groove(height, cavity, wear_edge_prox, np.abs(Y - fy), is_fuse | is_cowl, 0.0038, 0.42 if fy >= 0.25 else 0.25, 0.25, edge_wear=0.55 if fy >= 0.25 else 0.16)

    weave = np.sin(X * 200.0) * np.sin(Y * 200.0) * 0.014 + (n_micro - 0.5) * 0.018
    height[:] += np.where(is_fabric, weave, np.where(is_wood_deck, (n_wood - 0.5) * 0.020, (n_fine - 0.5) * 0.015 + (n_spun - 0.5) * 0.012))
    normal_rgb = height_to_opengl_normal(height, strength=4.0)

    # 4. Clerget 9B total-loss castor oil streaking & grass-field mud
    print("[sopwith-camel-skin] Adding Clerget 9B castor-oil spray & mud...")
    castor_oil = np.where(
        (is_fuse | is_cowl | is_lower_wing) & (Y < 1.15) & (Y > -2.3) & (Z < 0.22) & (absX < 1.15),
        smoothstep(1.15, 0.35, Y) * smoothstep(-2.3, 0.0, Y) * smoothstep(0.22, -0.32, Z)
        * (0.38 + 0.62 * n_stream) * 0.70,
        0.0,
    )
    mud_m = np.where(
        (is_fuse | is_lower_wing) & (Nz < -0.10) & (absX < 1.50) & (Y > -1.40) & (Y < 0.50),
        smoothstep(0.50, 0.80, n_mid) * 0.36,
        0.0,
    )

    albedo = albedo * (1.0 - castor_oil[:, :, None]) + COL_OIL[None, None, :] * castor_oil[:, :, None]
    albedo = albedo * (1.0 - mud_m[:, :, None]) + COL_MUD[None, None, :] * mud_m[:, :, None]

    ao_final = np.clip(ao_4k * cavity, 0.22, 1.0)
    albedo = np.clip(albedo * (0.80 + 0.20 * ao_final[:, :, None]), 0.0, 1.0)

    rough = np.where(
        is_metal,
        0.34 + 0.10 * (n_mid - 0.5),
        np.where(is_wood_deck, 0.38 + 0.08 * (n_mid - 0.5), 0.70 + 0.09 * (n_mid - 0.5) + 0.04 * (n_fine - 0.5)),
    ).astype(np.float32)
    rough = rough * (1.0 - castor_oil * 0.62) + 0.24 * (castor_oil * 0.62)
    rough = np.clip(rough + mud_m * 0.14 - marking_mask * 0.05, 0.20, 0.94)

    metal = np.where(is_metal, 0.84, 0.02).astype(np.float32)
    metal = np.clip(metal * (1.0 - castor_oil * 0.72), 0.0, 0.88)

    save_pbr_outputs(b["out"], "sopwith-camel", albedo, normal_rgb, ao_final, rough, metal, valid, COL_PC10)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(f"Usage: {sys.argv[0]} <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
