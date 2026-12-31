#!/usr/bin/env python3
"""4K photoreal PBR surface & paint synthesizer for the Nieuport 17 C.1 (Spec 0177).

100% original Iron Skies procedural textures (Protected ADR-0015; zero external image inputs).
Scheme: French Aéronautique Militaire aluminum-doped silver linen (1916–1917), brushed
spun-aluminum horseshoe cowling, French blue-white-red tricolor rudder stripes and
blue-inner / white-mid / red-outer wing cocardes, doped-linen rib scalloping, and
Le Rhône 9J total-loss castor-oil belly streaking.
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

COL_SILVER_DOPE = np.array([188, 190, 186], dtype=np.float32) / 255.0
COL_SILVER_WARM = np.array([166, 165, 156], dtype=np.float32) / 255.0
COL_ALUM_COWL = np.array([194, 198, 202], dtype=np.float32) / 255.0
COL_ALUM_DARK = np.array([142, 146, 150], dtype=np.float32) / 255.0
COL_FR_BLUE = np.array([32, 58, 128], dtype=np.float32) / 255.0
COL_FR_WHITE = np.array([232, 228, 216], dtype=np.float32) / 255.0
COL_FR_RED = np.array([168, 34, 34], dtype=np.float32) / 255.0
COL_OIL = np.array([38, 26, 13], dtype=np.float32) / 255.0
COL_MUD = np.array([86, 72, 52], dtype=np.float32) / 255.0


def synthesize(cache_dir: str, texture_dir: str) -> None:
    print("[nieuport-17-skin] Loading 4K geometry buffers & 2K Cycles AO...")
    b = load_bake_buffers(cache_dir, texture_dir, "nieuport-17")
    H, W = b["H"], b["W"]
    X, Y, Z, absX = b["X"], b["Y"], b["Z"], b["absX"]
    Nx, Nz, tag, valid, ao_4k = b["Nx"], b["Nz"], b["tag"], b["valid"], b["ao_4k"]

    is_fuse = tag == 0
    is_wing = tag == 1
    is_htail = tag == 2
    is_rudder = tag == 3
    is_aileron = tag == 4
    is_cowl = tag == 6
    is_wing_all = is_wing | is_aileron
    is_upper_wing = is_wing_all & (Z > 0.40)
    is_lower_wing = is_wing_all & (Z < 0.00)
    is_metal = is_cowl | (is_fuse & (Y > 0.25))
    is_fabric = is_wing_all | is_htail | is_rudder | (is_fuse & (Y <= 0.25))

    print("[nieuport-17-skin] Synthesizing French aluminum-doped silver linen & spun cowling...")
    n_broad = value_noise_3d(X, Y, Z, 0.90, 171)
    n_mid = value_noise_3d(X, Y, Z, 3.8, 172)
    n_fine = value_noise_3d(X, Y, Z, 15.0, 173)
    n_micro = value_noise_3d(X, Y, Z, 48.0, 174)
    n_stream = value_noise_3d(X * 4.5, Y * 0.55, Z * 4.5, 2.5, 175)
    # Subtle lathe-turned spun metal swirl on nose cowling
    cowl_r = np.hypot(X, Z)
    n_spun = np.sin(cowl_r * 190.0 + n_fine * 2.5) * 0.5 + 0.5

    grain = 0.95 + 0.06 * (n_broad - 0.5) + 0.035 * (n_mid - 0.5) + 0.02 * (n_fine - 0.5)
    belly_warm = np.clip(-Nz, 0.0, 1.0) * 0.35 + (1.0 - n_broad) * 0.15
    albedo = (
        COL_SILVER_DOPE[None, None, :] * (1.0 - belly_warm[:, :, None])
        + COL_SILVER_WARM[None, None, :] * belly_warm[:, :, None]
    ) * grain[:, :, None]

    # Spun aluminum cowling & forward side cheek panels
    cowl_col = (
        COL_ALUM_COWL[None, None, :] * (0.86 + 0.14 * n_spun[:, :, None])
        + COL_ALUM_DARK[None, None, :] * (0.12 * (1.0 - n_spun[:, :, None]))
    ) * (0.94 + 0.08 * (n_mid[:, :, None] - 0.5))
    albedo = np.where(is_metal[:, :, None], cowl_col, albedo)

    # 2. French Aéronautique Militaire tricolor rudder (blue forward, white mid, red aft) & cocardes
    print("[nieuport-17-skin] Painting French tricolor rudder & wing cocardes...")
    mark_grain = 0.94 + 0.08 * (n_mid[:, :, None] - 0.5) + 0.03 * (n_fine[:, :, None] - 0.5)
    marking_mask = np.zeros((H, W), dtype=np.float32)

    # Rudder Y spans [-4.428, -3.406]: front third blue (Y > -3.75), mid third white, aft third red (Y < -4.09)
    rud_b = is_rudder & (Y > -3.75)
    rud_w = is_rudder & (Y <= -3.75) & (Y >= -4.09)
    rud_r = is_rudder & (Y < -4.09)
    albedo = np.where(rud_b[:, :, None], COL_FR_BLUE[None, None, :] * mark_grain, albedo)
    albedo = np.where(rud_w[:, :, None], COL_FR_WHITE[None, None, :] * mark_grain, albedo)
    albedo = np.where(rud_r[:, :, None], COL_FR_RED[None, None, :] * mark_grain, albedo)
    marking_mask = np.where(is_rudder, 1.0, marking_mask)

    # French cocarde: red outer (1.0), white middle (0.68), blue center (0.34)
    fr_rings = [(1.00, COL_FR_RED), (0.68, COL_FR_WHITE), (0.34, COL_FR_BLUE)]
    # Upper wing top cocardes (|X| = 3.05 m, Y = +0.10 m, R = 0.56 m)
    uw_top = is_upper_wing & (Nz > 0.40) & (absX > 2.30) & (absX < 3.80) & (Y > -0.60) & (Y < 0.80)
    albedo, marking_mask = paint_roundel(albedo, marking_mask, uw_top, absX - 3.05, Y - 0.10, 0.56, fr_rings, mark_grain)
    # Lower wing underside cocardes (|X| = 2.95 m, Y = -0.22 m, R = 0.38 m)
    lw_bot = is_lower_wing & (Nz < -0.40) & (absX > 2.40) & (absX < 3.55) & (Y > -0.68) & (Y < 0.22)
    albedo, marking_mask = paint_roundel(albedo, marking_mask, lw_bot, absX - 2.95, Y - (-0.22), 0.38, fr_rings, mark_grain)

    # 3. 4K Physical relief: taut doped-linen ribs, stringers & forward aluminum cowling seams
    print("[nieuport-17-skin] Synthesizing 4K rib scalloping, stringers & cowling seams...")
    height = np.zeros((H, W), dtype=np.float32)
    cavity = np.ones((H, W), dtype=np.float32)
    wear_edge_prox = np.zeros((H, W), dtype=np.float32)

    rib_p = (absX % 0.20) / 0.20
    rib_d = np.minimum(rib_p, 1.0 - rib_p) * 0.20
    rib_crown = np.exp(-((rib_d / 0.014) ** 2))
    rib_sag = -0.48 * np.sin(rib_p * math.pi)
    height[:] += np.where(is_wing_all, rib_crown * 0.40 + rib_sag * 0.20, 0.0)
    albedo = np.clip(
        albedo * (1.0 + np.where(is_wing_all, rib_crown * 0.048 - 0.036 * np.sin(rib_p * math.pi), 0.0)[:, :, None]),
        0.0, 1.0,
    )
    cavity[:] *= 1.0 - np.where(is_wing_all, np.sin(rib_p * math.pi) * 0.055, 0.0)

    ht_p = (absX % 0.18) / 0.18
    ht_d = np.minimum(ht_p, 1.0 - ht_p) * 0.18
    height[:] += np.where(is_htail, np.exp(-((ht_d / 0.012) ** 2)) * 0.32 - 0.16 * np.sin(ht_p * math.pi), 0.0)

    vt_p = ((Z + 2.0) % 0.17) / 0.17
    vt_d = np.minimum(vt_p, 1.0 - vt_p) * 0.17
    height[:] += np.where(is_rudder, np.exp(-((vt_d / 0.012) ** 2)) * 0.28 - 0.14 * np.sin(vt_p * math.pi), 0.0)

    # Fuselage longerons & forward metal nose panel seams
    for sz in (-0.34, -0.08, 0.18, 0.42):
        ridge = np.where(is_fuse & (Y < 0.25) & (np.abs(Nx) > 0.35), np.exp(-(((Z - sz) / 0.013) ** 2)), 0.0)
        height[:] += ridge * 0.16
    for fy in (-0.02, 0.26, 0.56, 0.74, 0.98):
        add_groove(height, cavity, wear_edge_prox, np.abs(Y - fy), is_fuse | is_cowl, 0.0036, 0.40 if fy >= 0.25 else 0.24, 0.24, edge_wear=0.55 if fy >= 0.25 else 0.15)

    weave = np.sin(X * 200.0) * np.sin(Y * 200.0) * 0.014 + (n_micro - 0.5) * 0.018
    height[:] += np.where(is_fabric, weave, (n_fine - 0.5) * 0.015 + (n_spun - 0.5) * 0.012)
    normal_rgb = height_to_opengl_normal(height, strength=3.9)

    # 4. Le Rhône 9J total-loss castor oil streaking & grass-airfield dust/mud
    print("[nieuport-17-skin] Adding Le Rhône castor-oil spray & weathering...")
    castor_oil = np.where(
        (is_fuse | is_cowl | is_lower_wing) & (Y < 1.05) & (Y > -2.2) & (Z < 0.20) & (absX < 1.05),
        smoothstep(1.05, 0.35, Y) * smoothstep(-2.2, 0.0, Y) * smoothstep(0.20, -0.30, Z)
        * (0.36 + 0.64 * n_stream) * 0.65,
        0.0,
    )
    mud_m = np.where(
        (is_fuse | is_lower_wing) & (Nz < -0.10) & (absX < 1.40) & (Y > -1.30) & (Y < 0.60),
        smoothstep(0.50, 0.80, n_mid) * 0.34,
        0.0,
    )

    albedo = albedo * (1.0 - castor_oil[:, :, None]) + COL_OIL[None, None, :] * castor_oil[:, :, None]
    albedo = albedo * (1.0 - mud_m[:, :, None]) + COL_MUD[None, None, :] * mud_m[:, :, None]

    ao_final = np.clip(ao_4k * cavity, 0.22, 1.0)
    albedo = np.clip(albedo * (0.82 + 0.18 * ao_final[:, :, None]), 0.0, 1.0)

    # PBR Roughness & Metallic (satin silver aluminum-pigmented dope, brushed bare aluminum cowling)
    rough = np.where(
        is_metal,
        0.34 + 0.10 * (n_mid - 0.5),
        0.54 + 0.09 * (n_mid - 0.5) + 0.04 * (n_fine - 0.5),
    ).astype(np.float32)
    rough = rough * (1.0 - castor_oil * 0.58) + 0.24 * (castor_oil * 0.58)
    rough = np.clip(rough + mud_m * 0.18 + marking_mask * 0.12, 0.20, 0.92)

    metal = np.where(is_metal, 0.82, np.where(marking_mask > 0.5, 0.02, 0.24)).astype(np.float32)
    metal = np.clip(metal * (1.0 - castor_oil * 0.70), 0.0, 0.88)

    save_pbr_outputs(b["out"], "nieuport-17", albedo, normal_rgb, ao_final, rough, metal, valid, COL_SILVER_DOPE)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(f"Usage: {sys.argv[0]} <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
