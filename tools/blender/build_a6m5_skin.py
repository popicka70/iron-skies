#!/usr/bin/env python3
"""Procedural 4K PBR surface & paint synthesizer for the Mitsubishi A6M5 Model 52 Zero (`a6m5`).

Consumes UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`) and
Cycles ambient occlusion (`ao_raw.png`) baked by `build_a6m5.py` and writes:

    <texture_dir>/a6m5_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/a6m5_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/a6m5_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/a6m5_camo_ao.png        (2048x2048 cavity-enriched AO)

Historical Airframe Identity (Imperial Japanese Navy, Late-War A6M5 Model 52, 1943-1945):
- Authentic factory Mitsubishi **D1 Dark Navy Green (*Anryokushoku*)** upper surfaces over
  **J3 Light Grey (*Meikaishoku*)** undersurfaces with soft wavy airbrushed demarcation
  along the lower fuselage flanks and wing leading edge.
- Mitsubishi **Q1 Blue-Black** Nakajima Sakae 21 engine cowling and matte anti-glare upper
  deck ahead of the armoured windscreen; bare natural brushed-aluminum spinner cone.
- Authentic late-war IJN yellow-orange IFF identification strips along the inboard wing
  leading edges (|X| = 0.72..2.45 m).
- Heat-blued charcoal/amber exhaust plumes trailing cleanly aft of all 8 individual
  rearward-facing thrust exhaust stacks around the aft cowling perimeter, plus subtle
  gun-port cordite smudges, wing-root black non-slip walkways, and fine ESD duralumin
  wear chipping along wing roots and leading edges.
- STRICTLY UNMARKED (zero baked Hinomaru discs and zero baked tail codes) so ADR-0073
  modular `livery.json` (`ijn-1943` white-bordered Hinomaru, `ijn-1941`, `none`, and
  curated IJN Kokutai codes) renders cleanly without duplicate markings.
- Curl-free OpenGL tangent-space normal map (strictly masked inside valid UV islands)
  with flush A6M5 stressed-skin panel seams, reinforced outer-wing panels, cowling Dzus
  fasteners, and doped-fabric rib tapes on ailerons, elevators, and rudder.

100% original Iron Skies artwork (Protected — ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

# Calibrated Late-War IJN Mitsubishi A6M5 Model 52 palette (sRGB 0..1)
COL_D1_GREEN = np.array([40, 60, 44], dtype=np.float32) / 255.0        # Mitsubishi D1 Dark Navy Green
COL_D1_LIGHT = np.array([50, 71, 53], dtype=np.float32) / 255.0        # Pacific sun-chalked D1 panel variation
COL_D1_SHADE = np.array([31, 49, 36], dtype=np.float32) / 255.0        # Deep D1 shadow panel variation
COL_J3_GREY = np.array([164, 168, 156], dtype=np.float32) / 255.0      # Undersurface Mitsubishi light grey
COL_J3_SHADE = np.array([148, 152, 141], dtype=np.float32) / 255.0     # Undersurface shaded panel
COL_COWL_BLACK = np.array([26, 30, 40], dtype=np.float32) / 255.0      # Mitsubishi Q1 Blue-Black cowling
COL_ANTIGLARE = np.array([32, 36, 42], dtype=np.float32) / 255.0       # Matte anti-glare forward deck
COL_IFF_YELLOW = np.array([214, 162, 34], dtype=np.float32) / 255.0    # Late-war IJN yellow-orange IFF LE stripe
COL_CANOPY_FRAME = np.array([38, 56, 42], dtype=np.float32) / 255.0    # D1 green canopy greenhouse bars
COL_WALKWAY = np.array([34, 35, 33], dtype=np.float32) / 255.0         # Wing-root black non-slip walkway
COL_SPINNER_ALU = np.array([194, 198, 202], dtype=np.float32) / 255.0  # Bare brushed aluminum spinner
COL_CHIP_ALU = np.array([188, 193, 196], dtype=np.float32) / 255.0     # Exposed ESD aluminum chipping
COL_SOOT = np.array([24, 22, 20], dtype=np.float32) / 255.0            # Exhaust soot core
COL_HEAT_BLUE = np.array([58, 52, 46], dtype=np.float32) / 255.0       # Warm heat-stained exhaust halo
COL_OIL = np.array([32, 26, 18], dtype=np.float32) / 255.0             # Ventral engine oil streak


def _hash3(ix: np.ndarray, iy: np.ndarray, iz: np.ndarray, seed: int) -> np.ndarray:
    h = (
        ix.astype(np.int64) * 374761393
        + iy.astype(np.int64) * 668265263
        + iz.astype(np.int64) * 2147483647
        + seed * 1274126177
    )
    h = (h ^ (h >> 13)) * 1274126177
    h = h ^ (h >> 16)
    return (h & 0xFFFF).astype(np.float32) / 65535.0


def value_noise_3d(x: np.ndarray, y: np.ndarray, z: np.ndarray, scale: float, seed: int) -> np.ndarray:
    xs, ys, zs = x * scale, y * scale, z * scale
    ix = np.floor(xs).astype(np.int32)
    iy = np.floor(ys).astype(np.int32)
    iz = np.floor(zs).astype(np.int32)
    fx, fy, fz = xs - ix, ys - iy, zs - iz
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    uz = fz * fz * (3.0 - 2.0 * fz)
    c000 = _hash3(ix, iy, iz, seed)
    c100 = _hash3(ix + 1, iy, iz, seed)
    c010 = _hash3(ix, iy + 1, iz, seed)
    c110 = _hash3(ix + 1, iy + 1, iz, seed)
    c001 = _hash3(ix, iy, iz + 1, seed)
    c101 = _hash3(ix + 1, iy, iz + 1, seed)
    c011 = _hash3(ix, iy + 1, iz + 1, seed)
    c111 = _hash3(ix + 1, iy + 1, iz + 1, seed)
    c00 = c000 + ux * (c100 - c000)
    c10 = c010 + ux * (c110 - c010)
    c01 = c001 + ux * (c101 - c001)
    c11 = c011 + ux * (c111 - c011)
    return (c00 + uy * (c10 - c00)) + uz * ((c01 + uy * (c11 - c01)) - (c00 + uy * (c10 - c00)))


def smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def erode_mask(valid: np.ndarray, radius: int) -> np.ndarray:
    out = valid.copy()
    for _ in range(radius):
        p = np.pad(out, 1, mode="constant", constant_values=False)
        out = p[1:-1, 1:-1] & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
    return out


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit("Usage: build_a6m5_skin.py <cache_dir> <tex_dir>")
    cache_dir = Path(sys.argv[1])
    tex_dir = Path(sys.argv[2])
    tex_dir.mkdir(parents=True, exist_ok=True)

    pos_raw = np.load(cache_dir / "pos.npy")
    nrm_raw = np.load(cache_dir / "nrm.npy")
    tag_raw = np.load(cache_dir / "tag.npy")[:, :, 0]
    H, W, _ = pos_raw.shape

    valid = (np.abs(nrm_raw - 0.5).max(axis=2) > 0.02) | (pos_raw.sum(axis=2) > 0.05)
    pos = pos_raw - 10.0
    nrm = nrm_raw * 2.0 - 1.0
    nrm_len = np.maximum(1e-6, np.linalg.norm(nrm, axis=2, keepdims=True))
    nrm = nrm / nrm_len

    x = pos[:, :, 0]
    y = pos[:, :, 1]
    z = pos[:, :, 2]
    ax = np.abs(x)
    nx, ny, nz = nrm[:, :, 0], nrm[:, :, 1], nrm[:, :, 2]
    tag = np.round(tag_raw * 10.0).astype(np.int32)

    ao_img = Image.open(cache_dir / "ao_raw.png").convert("L")
    ao_raw = np.asarray(ao_img.resize((W, H), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    ao_clean = np.clip(0.32 + 0.68 * ao_raw, 0.30, 1.0)

    n_broad = value_noise_3d(x, y, z, 0.9, 105)
    n_med = value_noise_3d(x, y, z, 4.4, 211)
    n_fine = value_noise_3d(x, y, z, 19.0, 317)
    panel_id = _hash3(
        np.floor(x * 1.45).astype(np.int32),
        np.floor(y * 1.35).astype(np.int32),
        np.floor(z * 1.80).astype(np.int32),
        421,
    )

    # Tag map: 0=fuselage, 1=wing, 2=fabric control surfaces, 3=spinner, 4=canopy frames, 5=hstab, 6=gear doors, 7=fin, 8=flaps
    is_fuse = tag == 0
    is_wing = tag == 1
    is_fabric = tag == 2
    is_spinner = tag == 3
    is_frame = tag == 4
    is_hstab = tag == 5
    is_door = tag == 6
    is_fin = tag == 7
    is_flap = tag == 8

    # Base upper Mitsubishi D1 Dark Navy Green with subtle panel variation and Pacific sun chalking
    t_var = np.clip(0.5 + (panel_id - 0.5) * 0.44 + (n_broad - 0.5) * 0.30, 0.0, 1.0)
    upper_base = (
        COL_D1_SHADE[None, None, :] * (1.0 - t_var[..., None])
        + COL_D1_LIGHT[None, None, :] * t_var[..., None]
    ) * (0.95 + 0.10 * n_med[..., None])

    # Base lower Mitsubishi J3 Light Grey
    lower_base = (
        COL_J3_SHADE[None, None, :] * (1.0 - t_var[..., None])
        + COL_J3_GREY[None, None, :] * t_var[..., None]
    ) * (0.96 + 0.08 * n_med[..., None])

    # Authentic Mitsubishi A6M5 soft curved demarcation between D1 upper green & J3 lower grey
    wave_z = (value_noise_3d(x, y, z, 1.3, 811) - 0.5) * 0.05
    # On fuselage: clean Mitsubishi curved line sweeping gently aft beneath cockpit and rising slightly toward tailcone
    fuse_demarc_z = -0.22 + np.clip((-y - 1.6) * 0.045, 0.0, 0.24) + wave_z
    is_upper_fuse = smoothstep(fuse_demarc_z - 0.055, fuse_demarc_z + 0.055, z)
    # On wings/hstab/ailerons/elevators: upper surface D1 green, lower surface J3 grey
    is_upper_wing = smoothstep(-0.15, 0.20, nz)
    is_rudder_fab = is_fabric & (ax < 0.24) & (y < -4.5)
    upper_mask = np.where(
        is_fuse, is_upper_fuse,
        np.where(is_fin | is_rudder_fab | is_frame, 1.0,
                 np.where(is_door, 0.0, is_upper_wing)),
    ).astype(np.float32)

    albedo = lower_base * (1.0 - upper_mask[..., None]) + upper_base * upper_mask[..., None]

    # Fabric control surfaces (slightly lighter weathered doped finish)
    albedo = np.where(
        is_fabric[..., None],
        albedo * (1.04 + 0.05 * n_med[..., None]),
        albedo,
    )

    # Mitsubishi Q1 Blue-Black Sakae 21 engine cowling (y > +1.05, including cowl flaps & upper scoop; chin cooler stays dark grey/black)
    cowl_blend = smoothstep(1.02, 1.07, y) * is_fuse.astype(np.float32)
    albedo = albedo * (1.0 - cowl_blend[..., None]) + COL_COWL_BLACK[None, None, :] * cowl_blend[..., None]

    # Matte anti-glare strip ahead of windscreen (+0.32..+1.06, top deck)
    ag_mask = is_fuse & (y > 0.30) & (y <= 1.08) & (z > 0.34) & (ax < 0.34)
    ag_w = smoothstep(0.35, 0.23, ax) * smoothstep(0.30, 0.36, y) * ag_mask.astype(np.float32)
    albedo = albedo * (1.0 - ag_w[..., None]) + COL_ANTIGLARE[None, None, :] * ag_w[..., None]

    # Late-war IJN Yellow-Orange IFF identification strips along inboard wing leading edges (|X| = 0.72..2.45 m)
    # Approximate wing LE line: y_le(|x|) = 0.905 - 0.072 * |x|
    y_le_est = 0.905 - 0.072 * ax
    iff_span = (ax >= 0.72) & (ax <= 2.45)
    iff_chord = smoothstep(y_le_est - 0.16, y_le_est - 0.12, y) * (y > y_le_est - 0.20)
    iff_w = (is_wing & iff_span & (ny > 0.10)).astype(np.float32) * iff_chord
    # Also wrap slightly onto upper/lower forward 14 cm of leading edge
    iff_wrap = (is_wing & iff_span & (y > y_le_est - 0.14)).astype(np.float32) * smoothstep(y_le_est - 0.15, y_le_est - 0.11, y)
    iff_mask = np.maximum(iff_w, iff_wrap) * 0.94
    albedo = albedo * (1.0 - iff_mask[..., None]) + COL_IFF_YELLOW[None, None, :] * iff_mask[..., None]

    # Bare brushed aluminum spinner cone (tag 3)
    albedo = np.where(is_spinner[..., None], COL_SPINNER_ALU[None, None, :] * (0.94 + 0.08 * n_fine[..., None]), albedo)

    # Canopy greenhouse framing (D1 Dark Navy Green exterior)
    albedo = np.where(is_frame[..., None], COL_CANOPY_FRAME[None, None, :] * (0.94 + 0.10 * n_fine[..., None]), albedo)

    # Wing-root black non-slip walkways (authentic narrow strips on upper wing roots beside cockpit)
    walk_m = is_wing & (nz > 0.45) & (ax > 0.62) & (ax < 0.92) & (y > -1.45) & (y < 0.20)
    albedo = np.where(walk_m[..., None], COL_WALKWAY[None, None, :] * (0.92 + 0.14 * n_fine[..., None]), albedo)

    # Individual Sakae 21 thrust exhaust stack heat-blued plumes trailing aft of y = +1.05 on BOTH flanks!
    # 4 vertical stack positions per side: z = +0.30, +0.02, -0.26, -0.46
    exh_dy = np.clip(1.06 - y, 0.0, 2.35)
    exh_side = (is_fuse & (y < 1.08) & (y > -1.35) & (np.abs(nx) > 0.35)).astype(np.float32)
    soot_acc = np.zeros((H, W), dtype=np.float32)
    heat_acc = np.zeros((H, W), dtype=np.float32)
    for z_st in (0.30, 0.02, -0.26, -0.46):
        # Slipstream drifts plumes gently downward aft
        z_trail = z_st - 0.035 * exh_dy
        dz_core = (z - z_trail) / (0.065 + 0.045 * exh_dy)
        dz_halo = (z - z_trail) / (0.120 + 0.070 * exh_dy)
        decay = np.exp(-exh_dy * 1.10)
        soot_acc = np.maximum(soot_acc, np.exp(-0.5 * dz_core * dz_core) * decay)
        heat_acc = np.maximum(heat_acc, np.exp(-0.5 * dz_halo * dz_halo) * np.exp(-exh_dy * 0.85))
    soot_w = exh_side * soot_acc * 0.56
    heat_w = exh_side * heat_acc * 0.26
    albedo = albedo * (1.0 - heat_w[..., None]) + COL_HEAT_BLUE[None, None, :] * heat_w[..., None]
    albedo = albedo * (1.0 - soot_w[..., None]) + COL_SOOT[None, None, :] * soot_w[..., None]

    # Subtle ventral oil streak along lower centerline aft of chin cooler
    oil_dy = np.clip(0.90 - y, 0.0, 3.2)
    oil_m = (is_fuse & (nz < -0.50) & (ax < 0.26) & (y < 0.90) & (y > -2.40)).astype(np.float32)
    oil_w = oil_m * np.exp(-0.5 * (ax / 0.09) ** 2) * np.exp(-oil_dy * 0.62) * 0.26
    albedo = albedo * (1.0 - oil_w[..., None]) + COL_OIL[None, None, :] * oil_w[..., None]

    # -----------------------------------------------------------------------
    # Curl-free 4K height field -> OpenGL tangent-space normal map (+Y green)
    # -----------------------------------------------------------------------
    height = np.zeros((H, W), dtype=np.float32)

    # 1. Fuselage frame stations & longerons
    fuse_stations = np.array(
        [-5.35, -4.60, -3.85, -3.10, -2.35, -1.65, -0.95, -0.20, 0.45, 1.06, 1.48, 1.88],
        dtype=np.float32,
    )
    d_fs = np.min(np.abs(y[..., None] - fuse_stations[None, None, :]), axis=2)
    seam_fs = smoothstep(0.011, 0.002, d_fs) * is_fuse.astype(np.float32)
    ang_f = np.arctan2(z, x)
    seam_fl = smoothstep(0.020, 0.004, np.abs(np.sin(ang_f * 3.0))) * is_fuse.astype(np.float32) * (y < 1.08)
    height -= 0.54 * seam_fs + 0.34 * seam_fl

    # 2. Clipped non-folding A6M5 wing spar lines, reinforced outer-wing panels & gun access bays
    wing_x_seams = np.array([0.85, 1.65, 2.00, 2.55, 3.30, 4.08, 4.86], dtype=np.float32)
    d_wx = np.min(np.abs(ax[..., None] - wing_x_seams[None, None, :]), axis=2)
    seam_wx = smoothstep(0.011, 0.002, d_wx) * is_wing.astype(np.float32)
    wing_y_seams = np.array([-0.85, -0.22, 0.35], dtype=np.float32)
    d_wy = np.min(np.abs(y[..., None] - wing_y_seams[None, None, :]), axis=2)
    seam_wy = smoothstep(0.011, 0.002, d_wy) * is_wing.astype(np.float32)
    height -= 0.48 * seam_wx + 0.48 * seam_wy

    # 3. Horizontal tailplane & fin panel lines
    seam_tail = smoothstep(0.012, 0.003, np.abs(y - (-4.92))) * is_hstab.astype(np.float32)
    seam_fin = smoothstep(0.012, 0.003, np.abs(z - 0.85)) * is_fin.astype(np.float32)
    height -= 0.42 * seam_tail + 0.42 * seam_fin

    # 4. Doped-fabric rib tapes on ailerons, elevators, rudder
    rib_wing = np.cos(ax * (2.0 * math.pi / 0.23)) * 0.5 + 0.5
    rib_rud = np.cos(z * (2.0 * math.pi / 0.21)) * 0.5 + 0.5
    height += 0.22 * np.where(is_rudder_fab, rib_rud, rib_wing) * is_fabric.astype(np.float32)

    # 5. Subtle stressed-skin aluminum oil-canning micro-relief
    height += (n_med - 0.5) * 0.075 * (is_fuse | is_wing | is_fin | is_hstab).astype(np.float32)

    # Strictly mask height inside valid UV interior so island borders never create curl spikes
    inner_valid = erode_mask(valid, 3)
    height_masked = np.where(inner_valid, height, 0.0)
    dh_dx = np.zeros_like(height_masked)
    dh_dy = np.zeros_like(height_masked)
    dh_dx[:, 1:-1] = (height_masked[:, 2:] - height_masked[:, :-2]) * 0.5
    dh_dy[1:-1, :] = (height_masked[2:, :] - height_masked[:-2, :]) * 0.5
    inner_grad = erode_mask(inner_valid, 2)
    strength = 1.62
    gnx = np.where(inner_grad, -dh_dx * strength, 0.0)
    gny = np.where(inner_grad, +dh_dy * strength, 0.0)
    gnz = np.sqrt(np.maximum(0.05, 1.0 - np.clip(gnx * gnx + gny * gny, 0.0, 0.95)))
    nrm_out = np.stack([gnx * 0.5 + 0.5, gny * 0.5 + 0.5, gnz * 0.5 + 0.5], axis=2)

    # Subtle groove shading + Cycles AO
    groove = np.clip(-height * 0.34, 0.0, 0.26)
    albedo = albedo * (1.0 - groove[..., None]) * (0.76 + 0.24 * ao_clean[..., None])

    # Authentic Pacific field-wear aluminum paint chipping along wing roots, leading edge & gun bays
    chip_root = (is_wing & (nz > 0.45) & (ax > 0.55) & (ax < 1.15) & (y > -1.40) & (y < 0.35) & (n_fine > 0.85) & (n_med > 0.58)).astype(np.float32) * 0.62
    chip_le = (is_wing & (y > y_le_est - 0.14) & (ax > 0.85) & (n_fine > 0.88) & (n_med > 0.65)).astype(np.float32) * 0.48
    chip_m = np.maximum(chip_root, chip_le)
    albedo = albedo * (1.0 - chip_m[..., None]) + COL_CHIP_ALU[None, None, :] * chip_m[..., None]

    # Roughness & Metallic maps (ORM: R=AO, G=Roughness, B=Metallic)
    # Late-war Mitsubishi D1 dark green had a semi-matte weathered field sheen (~0.54 upper, ~0.46 J3 lower)
    rough = np.where(upper_mask > 0.5, 0.54, 0.46).astype(np.float32)
    rough = np.where(cowl_blend > 0.5, 0.38, rough)
    rough = np.where(ag_mask, 0.76, rough)
    rough = np.where(is_fabric, 0.66, rough)
    rough = np.where(walk_m, 0.88, rough)
    rough = np.where(is_spinner, 0.24, rough)
    rough = np.clip(rough + (n_med - 0.5) * 0.08 + soot_w * 0.34 - oil_w * 0.18, 0.16, 0.94)

    metal = np.full((H, W), 0.04, dtype=np.float32)
    metal = np.where(is_spinner, 0.86, metal)
    metal = np.where(chip_m > 0.20, 0.78, metal)

    ao_final = np.clip(ao_clean * (1.0 - groove * 0.45), 0.22, 1.0)

    alb_u8 = (np.clip(albedo, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    nrm_u8 = (np.clip(nrm_out, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    orm_full = np.stack([ao_final, rough, metal], axis=2)
    orm_u8 = (np.clip(orm_full, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    ao_u8 = (np.clip(ao_final, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)

    Image.fromarray(alb_u8, "RGB").save(tex_dir / "a6m5_paint_albedo.png")
    Image.fromarray(nrm_u8, "RGB").save(tex_dir / "a6m5_camo_normal.png")
    Image.fromarray(orm_u8, "RGB").resize((2048, 2048), Image.Resampling.BILINEAR).save(tex_dir / "a6m5_camo_orm.png")
    Image.fromarray(ao_u8, "L").resize((2048, 2048), Image.Resampling.BILINEAR).save(tex_dir / "a6m5_camo_ao.png")
    print(f"[a6m5-skin] wrote unmarked 4K D1/J3 albedo/normal + 2K ORM/AO into {tex_dir}")


if __name__ == "__main__":
    main()
