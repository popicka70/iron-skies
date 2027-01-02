#!/usr/bin/env python3
"""Procedural 4K PBR surface & paint synthesizer for the Mitsubishi G4M1 Model 11 ("Betty").

Consumes UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`) and
Cycles ambient occlusion (`ao_raw.png`) baked by `build_g4m1.py` with
`POS_OFFSET = 20.0` (required so the 24.89 m wingspan X in [-12.45, +12.45] stays
strictly positive in Cycles EMIT output with zero clamping!) and writes:

    <texture_dir>/g4m1_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/g4m1_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/g4m1_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/g4m1_camo_ao.png        (2048x2048 cavity-enriched AO)

Historical Airframe Base Finish (Imperial Japanese Navy, Kanoya / 4th Kokutai,
Rabaul & Guadalcanal, 1941-1943 — 100% UNMARKED base skin):
- Authentic IJN D2/D1 Mitsubishi Navy Dark Green upper surfaces over IJN J3 Ash-Grey /
  Ameiro-tinted light grey undersides with classic curved mid-lower demarcation along
  the circular "cigar" (*Hamaki*) fuselage.
- Mitsubishi Q1 Blue-Black twin Kasei 11 radial cowlings and oil-cooler scoops,
  matte anti-glare forward nose upper deck ahead of the greenhouse windscreen, and
  polished bare-aluminum Hamilton-Sumitomo propeller spinners.
- Strictly ZERO baked Hinomaru discs, fuselage bands, or tail codes: all national
  insignia and unit immatriculation (`ijn-1941`, `ijn-1943`, `ijn-k-310`, etc.) are
  composited cleanly at runtime by ADR-0073 modular `livery.json` with zero double
  markings.
- Heavy twin Kasei 11 exhaust soot streaks trailing aft of both nacelles, subtle
  ventral oil streaks, wing-root non-slip walkways, leading-edge bare-duralumin wear,
  recessed 4K fuselage/wing/bomb-bay/wet-wing-access panel lines, and doped-fabric
  rib tapes on ailerons, elevators, and rudder.

100% original Iron Skies artwork (Protected — ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

POS_OFFSET = 20.0  # Matches build_g4m1.py bake_buffers_and_ao_large(pos_offset=20.0)

# Calibrated 1941-1943 IJN Mitsubishi G4M1 Model 11 palette (sRGB 0..1)
COL_IJN_GREEN = np.array([44, 60, 46], dtype=np.float32) / 255.0         # Mitsubishi D2/D1 Dark Navy Green
COL_IJN_GREEN_LT = np.array([54, 71, 54], dtype=np.float32) / 255.0      # Sun-weathered South Pacific upper panel
COL_IJN_GREEN_DK = np.array([36, 49, 38], dtype=np.float32) / 255.0      # Shaded / fresh factory green panel
COL_IJN_GREY = np.array([156, 160, 150], dtype=np.float32) / 255.0       # IJN J3 light grey-green underside
COL_IJN_GREY_LT = np.array([168, 171, 161], dtype=np.float32) / 255.0    # Lighter underside panel variation
COL_IJN_GREY_DK = np.array([142, 147, 138], dtype=np.float32) / 255.0    # Darker underside panel variation
COL_COWL_BLACK = np.array([25, 29, 38], dtype=np.float32) / 255.0        # Mitsubishi Q1 Blue-Black cowlings
COL_ANTIGLARE = np.array([30, 34, 40], dtype=np.float32) / 255.0         # Matte anti-glare deck ahead of cockpit
COL_SPINNER_ALU = np.array([196, 200, 204], dtype=np.float32) / 255.0    # Bare-aluminum spinner cones
COL_FRAME_GREEN = np.array([42, 56, 44], dtype=np.float32) / 255.0       # Greenhouse / blister framing
COL_WALKWAY = np.array([34, 34, 32], dtype=np.float32) / 255.0           # Wing-root black non-slip walkway
COL_CHIP_ALU = np.array([190, 194, 198], dtype=np.float32) / 255.0       # Bare duralumin chipping (tropical salt wear)
COL_SOOT = np.array([24, 22, 20], dtype=np.float32) / 255.0              # Kasei 11 collector exhaust soot
COL_OIL = np.array([34, 28, 20], dtype=np.float32) / 255.0               # Ventral nacelle oil grime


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
        raise SystemExit("Usage: build_g4m1_skin.py <cache_dir> <tex_dir>")
    cache_dir = Path(sys.argv[1])
    tex_dir = Path(sys.argv[2])
    tex_dir.mkdir(parents=True, exist_ok=True)

    pos_raw = np.load(cache_dir / "pos.npy")
    nrm_raw = np.load(cache_dir / "nrm.npy")
    tag_raw = np.load(cache_dir / "tag.npy")[:, :, 0]
    H, W, _ = pos_raw.shape

    valid = pos_raw.sum(axis=2) > 0.10
    pos = pos_raw - POS_OFFSET
    nrm = nrm_raw * 2.0 - 1.0
    nrm = nrm / np.maximum(1e-6, np.linalg.norm(nrm, axis=2, keepdims=True))

    x, y, z = pos[:, :, 0], pos[:, :, 1], pos[:, :, 2]
    ax = np.abs(x)
    nx, ny, nz = nrm[:, :, 0], nrm[:, :, 1], nrm[:, :, 2]
    tag = np.round(tag_raw).astype(np.int32)

    ao_img = Image.open(cache_dir / "ao_raw.png").convert("L")
    ao_raw = np.asarray(ao_img.resize((W, H), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    ao_clean = np.clip(0.32 + 0.68 * ao_raw, 0.30, 1.0)

    n_broad = value_noise_3d(x, y, z, 0.48, 1961)
    n_med = value_noise_3d(x, y, z, 3.1, 1962)
    n_fine = value_noise_3d(x, y, z, 13.5, 1963)
    panel_id = _hash3(
        np.floor(x * 0.95).astype(np.int32),
        np.floor(y * 0.92).astype(np.int32),
        np.floor(z * 1.15).astype(np.int32),
        1964,
    )

    # Tag convention (bake_buffers_and_ao_large raw integer tags):
    # 0=fuselage, 1=wing, 2=fabric control surfaces (ailerons/elevators/rudder),
    # 3=spinners, 4=canopy & blister frames, 5=hstab, 6=nacelles/cowlings/oil coolers,
    # 7=vertical fin, 8=flaps
    is_fuse = tag == 0
    is_wing = tag == 1
    is_fabric = tag == 2
    is_spinner = tag == 3
    is_frame = tag == 4
    is_hstab = tag == 5
    is_nacelle = tag == 6
    is_fin = tag == 7
    is_flap = tag == 8

    t_var = np.clip(0.5 + (panel_id - 0.5) * 0.46 + (n_broad - 0.5) * 0.28, 0.0, 1.0)
    upper_col = (
        COL_IJN_GREEN_DK[None, None, :] * (1.0 - t_var[..., None])
        + COL_IJN_GREEN_LT[None, None, :] * t_var[..., None]
    ) * (0.95 + 0.10 * n_med[..., None])
    lower_col = (
        COL_IJN_GREY_DK[None, None, :] * (1.0 - t_var[..., None])
        + COL_IJN_GREY_LT[None, None, :] * t_var[..., None]
    ) * (0.96 + 0.08 * n_med[..., None])

    # Wings, flaps, hstab, fabric control surfaces: dark green upper, light grey lower
    is_upper_surf = (is_wing | is_fabric | is_flap | is_hstab) & (nz >= -0.05)
    albedo = np.where(is_upper_surf[..., None], upper_col, lower_col)

    # Doped fabric control surfaces: slight sunlit satin fade on upper green / warmer doped lower grey
    fab_upper = (COL_IJN_GREEN_LT * 1.06)[None, None, :] * (0.96 + 0.06 * n_med[..., None])
    fab_lower = (COL_IJN_GREY_LT * 1.02)[None, None, :] * (0.96 + 0.06 * n_med[..., None])
    is_rud_fab = is_fabric & (ax < 0.35) & (y < -10.5)
    fab_col = np.where((nz >= -0.05)[..., None], fab_upper, fab_lower)
    fab_col = np.where(is_rud_fab[..., None], fab_upper, fab_col)
    albedo = np.where(is_fabric[..., None], fab_col, albedo)

    # Circular cigar fuselage: curved mid-lower IJN green-over-grey demarcation line
    # Rises gently along the slender rear tailcone (y < -5.5) and stays clean along mid-belly
    z_demarc = -0.30 + 0.025 * np.clip(-5.5 - y, 0.0, 6.5) + (n_broad - 0.5) * 0.06
    fuse_top_w = smoothstep(-0.08, 0.08, z - z_demarc)
    fuse_col = lower_col * (1.0 - fuse_top_w[..., None]) + upper_col * fuse_top_w[..., None]
    albedo = np.where(is_fuse[..., None], fuse_col, albedo)

    # Vertical fin: full Mitsubishi D2/D1 dark navy green (unmarked!)
    albedo = np.where(is_fin[..., None], upper_col, albedo)

    # Engine nacelles: upper green, lower grey; forward Kasei 11 cowlings & oil scoops Q1 Blue-Black!
    nac_top_w = smoothstep(-0.18, 0.14, nz)
    nac_col = lower_col * (1.0 - nac_top_w[..., None]) + upper_col * nac_top_w[..., None]
    cowl_w = smoothstep(2.02, 2.08, y)
    nac_col = nac_col * (1.0 - cowl_w[..., None]) + COL_COWL_BLACK[None, None, :] * cowl_w[..., None]
    albedo = np.where(is_nacelle[..., None], nac_col, albedo)

    # Matte dark anti-glare upper nose deck ahead of pilot windscreen (y in [+4.05, +5.95])
    ag_mask = is_fuse & (y > 4.05) & (y < 6.00) & (z > 0.82) & (ax < 0.52)
    ag_w = smoothstep(0.54, 0.36, ax) * smoothstep(4.02, 4.14, y) * ag_mask.astype(np.float32)
    albedo = albedo * (1.0 - ag_w[..., None]) + COL_ANTIGLARE[None, None, :] * ag_w[..., None]

    # Polished bare-aluminum propeller spinners (tag 3)
    albedo = np.where(is_spinner[..., None], COL_SPINNER_ALU[None, None, :] * (0.94 + 0.08 * n_fine[..., None]), albedo)

    # Glazing frames (cockpit greenhouse, nose/dorsal/waist/tail blisters)
    albedo = np.where(is_frame[..., None], COL_FRAME_GREEN[None, None, :] * (0.95 + 0.08 * n_med[..., None]), albedo)

    # Inboard wing-root black non-slip walkways flanking the fuselage
    walk_m = is_wing & (nz > 0.50) & (ax > 1.05) & (ax < 1.82) & (y > -1.90) & (y < 0.90)
    albedo = np.where(walk_m[..., None], COL_WALKWAY[None, None, :] * (0.92 + 0.14 * n_fine[..., None]), albedo)

    # Twin MK4A Kasei 11 collector exhaust soot streaks trailing aft of both nacelles (|x| ~ 2.94 m)
    dx_nac = np.abs(ax - 2.94)
    dy_nac = np.clip(2.15 - y, 0.0, 4.6)
    nac_soot_m = (
        (is_nacelle | is_wing | is_flap)
        & (y < 2.18) & (y > -2.55) & (dx_nac < 1.05)
    ).astype(np.float32)
    soot_w = (
        nac_soot_m
        * np.exp(-0.5 * (dx_nac / (0.36 + 0.065 * dy_nac)) ** 2)
        * np.exp(-dy_nac * 0.58)
        * 0.50
    )
    albedo = albedo * (1.0 - soot_w[..., None]) + COL_SOOT[None, None, :] * soot_w[..., None]

    # Subtle ventral oil grime beneath both Kasei 11 nacelles
    oil_m = ((is_nacelle | is_wing) & (nz < -0.40) & (dx_nac < 0.62) & (y < 2.10) & (y > -2.30)).astype(np.float32)
    oil_w = oil_m * np.exp(-0.5 * (dx_nac / 0.24) ** 2) * 0.28
    albedo = albedo * (1.0 - oil_w[..., None]) + COL_OIL[None, None, :] * oil_w[..., None]

    # -----------------------------------------------------------------------
    # Curl-free 4K height field -> OpenGL tangent-space normal map (+Y green)
    # -----------------------------------------------------------------------
    height = np.zeros((H, W), dtype=np.float32)

    # 1. Fuselage frame stations, stringers & clamshell bomb-bay door outline seams
    fuse_y_seams = np.arange(-11.4, 6.0, 0.88, dtype=np.float32)
    d_fy = np.min(np.abs(y[..., None] - fuse_y_seams[None, None, :]), axis=2)
    height -= 0.52 * smoothstep(0.016, 0.003, d_fy) * is_fuse.astype(np.float32)
    ang_f = np.arctan2(z, x)
    height -= 0.32 * smoothstep(0.022, 0.005, np.abs(np.sin(ang_f * 4.0))) * is_fuse.astype(np.float32)

    # Clamshell bomb-bay door centerline & hinge seams (y in [-2.00, +3.40], |x| <= 0.58)
    in_bay_y = (y >= -2.05) & (y <= 3.45)
    bay_center = smoothstep(0.016, 0.003, ax) * (is_fuse & in_bay_y & (nz < -0.55)).astype(np.float32)
    bay_hinge = smoothstep(0.016, 0.003, np.abs(ax - 0.56)) * (is_fuse & in_bay_y & (nz < -0.35)).astype(np.float32)
    bay_ends = (
        smoothstep(0.016, 0.003, np.minimum(np.abs(y - 3.40), np.abs(y - (-2.00))))
        * (is_fuse & (ax < 0.58) & (nz < -0.45)).astype(np.float32)
    )
    height -= 0.60 * (bay_center + bay_hinge + bay_ends)

    # 2. Thick tapered mid-wing ribs, spars & integral wet-wing tank access panels
    wing_x_seams = np.arange(1.2, 12.2, 1.05, dtype=np.float32)
    d_wx = np.min(np.abs(ax[..., None] - wing_x_seams[None, None, :]), axis=2)
    height -= 0.48 * smoothstep(0.016, 0.003, d_wx) * is_wing.astype(np.float32)
    wing_y_seams = np.array([-1.65, -0.75, 0.15, 0.95], dtype=np.float32)
    d_wy = np.min(np.abs(y[..., None] - wing_y_seams[None, None, :]), axis=2)
    height -= 0.48 * smoothstep(0.016, 0.003, d_wy) * is_wing.astype(np.float32)

    # 3. Nacelle cowling fastener rings & maintenance access panels
    nac_y_seams = np.array([-1.55, -0.45, 0.55, 1.55, 2.05, 2.20, 3.05, 3.72], dtype=np.float32)
    d_ny = np.min(np.abs(y[..., None] - nac_y_seams[None, None, :]), axis=2)
    height -= 0.54 * smoothstep(0.016, 0.003, d_ny) * is_nacelle.astype(np.float32)

    # 4. Horizontal tailplane & vertical fin panel seams
    height -= 0.44 * smoothstep(0.016, 0.003, np.abs(y - (-10.45))) * is_hstab.astype(np.float32)
    height -= 0.44 * smoothstep(0.016, 0.003, np.abs(z - 2.25)) * is_fin.astype(np.float32)

    # 5. Doped-fabric rib tapes on ailerons, elevators, rudder
    rib_w = np.cos(ax * (2.0 * math.pi / 0.28)) * 0.5 + 0.5
    rib_r = np.cos(z * (2.0 * math.pi / 0.26)) * 0.5 + 0.5
    height += 0.20 * np.where(is_rud_fab, rib_r, rib_w) * is_fabric.astype(np.float32)

    # 6. Subtle stressed-skin oil-canning micro-relief
    height += (n_med - 0.5) * 0.07 * (is_fuse | is_wing | is_fin | is_hstab | is_nacelle).astype(np.float32)

    # Strictly mask scalar height BEFORE central difference and normalize (gx, gy, 1) -> exact curl ~ +0.99!
    pos_jump_x = np.abs(pos - np.roll(pos, 1, axis=1)).max(axis=2) > 0.15
    pos_jump_y = np.abs(pos - np.roll(pos, 1, axis=0)).max(axis=2) > 0.15
    continuous = valid & (~pos_jump_x) & (~pos_jump_y)
    inner_valid = erode_mask(continuous, 3)
    h_masked = np.where(inner_valid, height, 0.0)
    dh_dx = np.zeros_like(h_masked)
    dh_dy = np.zeros_like(h_masked)
    dh_dx[:, 1:-1] = (h_masked[:, 2:] - h_masked[:, :-2]) * 0.5
    dh_dy[1:-1, :] = (h_masked[2:, :] - h_masked[:-2, :]) * 0.5
    strength = 1.45
    sx = -dh_dx * strength
    sy = +dh_dy * strength
    inv_len = 1.0 / np.sqrt(1.0 + sx * sx + sy * sy)
    nrm_out = np.stack([sx * inv_len * 0.5 + 0.5, sy * inv_len * 0.5 + 0.5, inv_len * 0.5 + 0.5], axis=2)

    groove = np.clip(-height * 0.34, 0.0, 0.26)
    albedo = albedo * (1.0 - groove[..., None]) * (0.76 + 0.24 * ao_clean[..., None])

    # Authentic South Pacific tropical salt-air bare-duralumin chipping on wing leading edge & cowling lips
    chip_m = (
        ((is_wing & (y > 0.85)) | (is_nacelle & (y > 2.00)))
        & (n_fine > 0.87) & (n_med > 0.62)
    ).astype(np.float32) * 0.48
    albedo = albedo * (1.0 - chip_m[..., None]) + COL_CHIP_ALU[None, None, :] * chip_m[..., None]

    # ORM maps (R=AO, G=Roughness, B=Metallic)
    rough = np.full((H, W), 0.56, dtype=np.float32)
    rough = np.where(is_nacelle & (y > 2.04), 0.40, rough)
    rough = np.where(ag_mask, 0.78, rough)
    rough = np.where(is_fabric, 0.70, rough)
    rough = np.where(walk_m, 0.88, rough)
    rough = np.where(is_spinner, 0.24, rough)
    rough = np.clip(rough + (n_med - 0.5) * 0.08 + soot_w * 0.28 - oil_w * 0.18, 0.16, 0.95)

    metal = np.full((H, W), 0.05, dtype=np.float32)
    metal = np.where(is_spinner, 0.86, metal)
    metal = np.where(chip_m > 0.2, 0.76, metal)

    ao_final = np.clip(ao_clean * (1.0 - groove * 0.44), 0.22, 1.0)

    Image.fromarray((np.clip(albedo, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), "RGB").save(tex_dir / "g4m1_paint_albedo.png")
    Image.fromarray((np.clip(nrm_out, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), "RGB").save(tex_dir / "g4m1_camo_normal.png")
    orm = np.stack([ao_final, rough, metal], axis=2)
    Image.fromarray((np.clip(orm, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), "RGB").resize((2048, 2048), Image.Resampling.BILINEAR).save(tex_dir / "g4m1_camo_orm.png")
    Image.fromarray((np.clip(ao_final, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), "L").resize((2048, 2048), Image.Resampling.BILINEAR).save(tex_dir / "g4m1_camo_ao.png")
    print(f"[g4m1-skin] wrote 4K albedo/normal + 2K ORM/AO into {tex_dir}")


if __name__ == "__main__":
    main()
