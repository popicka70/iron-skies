#!/usr/bin/env python3
"""Procedural 4K PBR surface & paint synthesizer for the Savoia-Marchetti SM.79 Sparviero (`sm79`).

Consumes UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`) and
Cycles ambient occlusion (`ao_raw.png`) baked by `build_sm79.py` with
`POS_OFFSET = 20.0` (MANDATORY so the `21.20 m` wingspan X in [-10.60, +10.60]
stays strictly positive in Cycles EMIT output with zero wingtip clamping!) and writes:

    <texture_dir>/sm79_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/sm79_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/sm79_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/sm79_camo_ao.png        (2048x2048 cavity-enriched AO)

Historical Airframe Identity (Regia Aeronautica Aerosiluranti, Mediterranean 1941-42):
- Authentic Savoia-Marchetti 3-tone Mediterranean *Mimetico* / *Tavola 10* scheme:
  warm *Giallo Mimetico 3* (ochre-sand) base sprayed with organic mottled blotches of
  *Verde Mimetico 3* (Mediterranean olive-moss green) and *Marrone Mimetico 2*
  (warm chestnut red-brown) across all upper surfaces, nacelles, dorsal *gobbo*,
  fuselage flanks, tailplane, and fin — over *Grigio Azzurro Chiaro 1* (pale Italian
  blue-grey) undersides & lower ventral gondola.
- STRICTLY UNMARKED REAR FUSELAGE & ZERO PROHIBITED SYMBOLS: do NOT bake a white
  Mediterranean fuselage band, squadriglia codes, Savoy crosses, or fasces into the
  base skin so ADR-0073 modular `livery.json` (`ra-1940`/`anr-1944`/`icbaf-1944`,
  `ra-278-1`) projects ONE crisp theatre band and clean markings cleanly.
- Mixed-construction 4K curl-free OpenGL normal map reflecting the real SM.79:
  riveted duralumin engine cowlings & forward fuselage panels, 3-spar stressed birch
  plywood wing seams & inspection hatches, and subtle doped-fabric longeron/rib relief
  along the aft welded steel-tube fuselage and control surfaces.

100% original Iron Skies artwork (Protected — ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

POS_OFFSET = 20.0  # Matches build_sm79.py bake_buffers_and_ao_large(pos_offset=20.0)!

# Calibrated Regia Aeronautica Mediterranean Aerosiluranti palette (sRGB 0..1)
COL_GIALLO = np.array([174, 146, 94], dtype=np.float32) / 255.0          # Giallo Mimetico 3 (ochre-sand base)
COL_GIALLO_LT = np.array([186, 158, 108], dtype=np.float32) / 255.0      # Sun-faded Mediterranean sand
COL_GIALLO_DK = np.array([156, 130, 82], dtype=np.float32) / 255.0       # Richer ochre panel tone
COL_VERDE = np.array([72, 86, 54], dtype=np.float32) / 255.0             # Verde Mimetico 3 (olive-moss mottle)
COL_VERDE_DK = np.array([56, 68, 42], dtype=np.float32) / 255.0          # Dense olive mottle core
COL_MARRONE = np.array([112, 74, 52], dtype=np.float32) / 255.0          # Marrone Mimetico 2 (chestnut blotches)
COL_GRIGIO_AZZ = np.array([162, 174, 180], dtype=np.float32) / 255.0     # Grigio Azzurro Chiaro 1 underside
COL_GRIGIO_AZZ_DK = np.array([146, 158, 166], dtype=np.float32) / 255.0  # Underside shadow tone
COL_SPINNER = np.array([214, 211, 200], dtype=np.float32) / 255.0        # Clean Mediterranean white spinners
COL_FRAME = np.array([96, 98, 76], dtype=np.float32) / 255.0             # Camouflaged cockpit/gobbo frames
COL_WALKWAY = np.array([42, 41, 38], dtype=np.float32) / 255.0           # Inner-wing non-slip walkway
COL_SOOT = np.array([26, 24, 22], dtype=np.float32) / 255.0              # Alfa Romeo 126 radial exhaust soot
COL_OIL = np.array([34, 28, 20], dtype=np.float32) / 255.0               # Radial nacelle oil grime
COL_CHIP_ALU = np.array([186, 190, 194], dtype=np.float32) / 255.0       # Duralumin cowl fastener wear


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
        raise SystemExit("Usage: build_sm79_skin.py <cache_dir> <tex_dir>")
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

    n_broad = value_noise_3d(x, y, z, 0.55, 7901)
    n_med = value_noise_3d(x, y, z, 2.80, 7907)
    n_fine = value_noise_3d(x, y, z, 14.0, 7919)
    panel_id = _hash3(
        np.floor(x * 0.95).astype(np.int32),
        np.floor(y * 0.90).astype(np.int32),
        np.floor(z * 1.20).astype(np.int32),
        7927,
    )

    # Tag map: 0=fuselage/gobbo/gondola, 1=wing, 2=fabric controls, 3=spinners, 4=frames, 5=hstab, 6=nacelles/doors, 7=fin, 8=flaps
    is_fuse = tag == 0
    is_wing = tag == 1
    is_fabric = tag == 2
    is_spinner = tag == 3
    is_frame = tag == 4
    is_hstab = tag == 5
    is_nacelle = tag == 6
    is_fin = tag == 7
    is_flap = tag == 8

    # Base upper Giallo Mimetico 3 with organic sun-weathered panel tonal variation
    t_var = np.clip(0.5 + (panel_id - 0.5) * 0.40 + (n_broad - 0.5) * 0.26, 0.0, 1.0)
    upper_base = (
        COL_GIALLO_DK[None, None, :] * (1.0 - t_var[..., None])
        + COL_GIALLO_LT[None, None, :] * t_var[..., None]
    ) * (0.96 + 0.08 * n_med[..., None])

    # Authentic 3-tone Savoia-Marchetti airbrushed Mediterranean mottle (Verde Mimetico 3 + Marrone Mimetico 2)
    wx = (value_noise_3d(x, y, z, 1.1, 7933) - 0.5) * 0.55
    wy = (value_noise_3d(x, y, z, 1.1, 7937) - 0.5) * 0.55
    wz = (value_noise_3d(x, y, z, 1.1, 7949) - 0.5) * 0.55
    f_verde = (
        0.65 * value_noise_3d(x + wx, y + wy, z + wz, 1.25, 7951)
        + 0.35 * value_noise_3d(x, y, z, 2.95, 7963)
    )
    f_marr = (
        0.65 * value_noise_3d(x - wy, y + wx, z + wz, 1.18, 7993)
        + 0.35 * value_noise_3d(x, y, z, 2.75, 8009)
    )
    w_verde = smoothstep(0.46, 0.62, f_verde)
    w_marr = smoothstep(0.54, 0.70, f_marr) * (1.0 - 0.65 * w_verde)

    verde_col = (
        COL_VERDE[None, None, :] * (1.0 - 0.30 * w_verde[..., None])
        + COL_VERDE_DK[None, None, :] * (0.30 * w_verde[..., None])
    ) * (0.95 + 0.10 * n_fine[..., None])
    marr_col = COL_MARRONE[None, None, :] * (0.94 + 0.12 * n_fine[..., None])

    upper_camo = upper_base * (1.0 - w_verde[..., None]) + verde_col * w_verde[..., None]
    upper_camo = upper_camo * (1.0 - w_marr[..., None]) + marr_col * w_marr[..., None]

    # Lower Grigio Azzurro Chiaro 1
    lower_base = (
        COL_GRIGIO_AZZ_DK[None, None, :] * (1.0 - t_var[..., None])
        + COL_GRIGIO_AZZ[None, None, :] * t_var[..., None]
    ) * (0.96 + 0.07 * n_med[..., None])

    # Wavy soft demarcation between upper 3-tone camo and pale blue-grey underside
    wave_z = (value_noise_3d(x, y, z, 0.9, 8017) - 0.5) * 0.18
    # Fuselage & ventral gondola: demarcation along lower flank, curving cleanly around ventral gondola
    fuse_demarc_z = -0.32 + np.clip((-y - 4.5) * 0.04, 0.0, 0.24) + wave_z
    is_upper_fuse = smoothstep(fuse_demarc_z - 0.10, fuse_demarc_z + 0.10, z)
    # Nacelles: upper camo down to mid-lower nacelle sides, light underside belly
    nac_demarc_z = -0.92 + wave_z * 0.7
    is_upper_nac = smoothstep(nac_demarc_z - 0.12, nac_demarc_z + 0.12, z)
    # Wings, flaps, hstab, ailerons/elevators: upper vs lower surface by normal nz
    is_upper_wing = smoothstep(-0.18, 0.22, nz)
    is_rudder_fab = is_fabric & (ax < 0.35) & (y < -9.5)

    upper_mask = np.where(
        is_fuse, is_upper_fuse,
        np.where(
            is_fin | is_rudder_fab | is_frame, 1.0,
            np.where(is_nacelle, is_upper_nac, is_upper_wing),
        ),
    ).astype(np.float32)

    albedo = lower_base * (1.0 - upper_mask[..., None]) + upper_camo * upper_mask[..., None]

    # Clean Mediterranean theatre white spinners (3x)
    albedo = np.where(
        is_spinner[..., None],
        COL_SPINNER[None, None, :] * (0.95 + 0.07 * n_fine[..., None]),
        albedo,
    )
    # Camouflaged canopy / gobbo window frames
    albedo = np.where(
        is_frame[..., None],
        COL_FRAME[None, None, :] * (0.94 + 0.10 * n_fine[..., None]),
        albedo,
    )

    # Inner-wing boarding walkways flanking fuselage behind wing roots
    walk_m = is_wing & (nz > 0.55) & (ax > 0.74) & (ax < 1.35) & (y > -1.45) & (y < 0.35)
    albedo = np.where(walk_m[..., None], COL_WALKWAY[None, None, :] * (0.92 + 0.14 * n_fine[..., None]), albedo)

    # Exhaust soot trails behind ALL THREE Alfa Romeo 126 RC.34 radials!
    # 1. Outboard nacelles (|x| ~ 2.65 m, trailing aft of cowl at y ~ 2.10 over upper/lower nacelle & wing)
    dx_nac = np.abs(ax - 2.65)
    dy_nac = np.clip(2.15 - y, 0.0, 3.8)
    nac_soot_m = ((is_nacelle | is_wing | is_flap) & (y < 2.15) & (y > -1.80) & (dx_nac < 0.95)).astype(np.float32)
    soot_out = nac_soot_m * np.exp(-0.5 * (dx_nac / (0.28 + 0.06 * dy_nac)) ** 2) * np.exp(-dy_nac * 0.62) * 0.44
    # 2. Centre engine lower-starboard exhaust trail along forward nose belly/flank (y < 3.60)
    dy_cen = np.clip(3.60 - y, 0.0, 3.4)
    dz_cen = (z - (-0.60 - 0.02 * dy_cen)) / (0.16 + 0.06 * dy_cen)
    dx_cen = (x - 0.46) / (0.22 + 0.06 * dy_cen)
    cen_soot_m = (is_fuse & (y < 3.60) & (y > 0.10) & (x > 0.05)).astype(np.float32)
    soot_cen = cen_soot_m * np.exp(-0.5 * (dz_cen * dz_cen + dx_cen * dx_cen)) * np.exp(-dy_cen * 0.68) * 0.42
    soot_w = np.clip(np.maximum(soot_out, soot_cen), 0.0, 0.60)
    albedo = albedo * (1.0 - soot_w[..., None]) + COL_SOOT[None, None, :] * soot_w[..., None]

    # Subtle ventral oil grime beneath all three engine nacelles
    oil_out = ((is_nacelle | is_wing) & (nz < -0.45) & (dx_nac < 0.55) & (y < 1.90) & (y > -1.80)).astype(np.float32)
    oil_cen = (is_fuse & (nz < -0.55) & (ax < 0.36) & (y < 3.60) & (y > -1.50)).astype(np.float32)
    oil_w = np.clip(
        oil_out * np.exp(-0.5 * (dx_nac / 0.22) ** 2) * 0.24
        + oil_cen * np.exp(-0.5 * (ax / 0.16) ** 2) * 0.22,
        0.0, 0.35,
    )
    albedo = albedo * (1.0 - oil_w[..., None]) + COL_OIL[None, None, :] * oil_w[..., None]

    # -----------------------------------------------------------------------
    # Curl-free 4K height field -> OpenGL tangent-space normal map (+Y green)
    # -----------------------------------------------------------------------
    height = np.zeros((H, W), dtype=np.float32)

    # 1. Forward duralumin cowl/cockpit panel seams (y > +1.60) & aft steel-tube fabric stringer ribs (y < -1.60)
    fwd_metal = is_fuse & (y >= 1.50)
    aft_fabric_fuse = is_fuse & (y < -1.50) & (z < 1.15)
    fuse_y_seams = np.array([-9.8, -8.5, -7.2, -5.8, -4.5, -3.3, -1.65, 0.2, 1.4, 2.1, 2.8, 3.45, 4.0], dtype=np.float32)
    d_fy = np.min(np.abs(y[..., None] - fuse_y_seams[None, None, :]), axis=2)
    height -= 0.48 * smoothstep(0.016, 0.003, d_fy) * is_fuse.astype(np.float32)
    # Forward metal cowl longeron panels
    ang_f = np.arctan2(z, x)
    height -= 0.36 * smoothstep(0.020, 0.004, np.abs(np.sin(ang_f * 4.0))) * fwd_metal.astype(np.float32)
    # Subtle fabric-over-steel-tube stringer ridges on aft fuselage sides
    stringer_ridge = np.cos(z * (2.0 * math.pi / 0.16)) * 0.5 + 0.5
    height += 0.14 * stringer_ridge * (aft_fabric_fuse & (np.abs(nx) > 0.45)).astype(np.float32)

    # 2. 3-spar stressed birch-plywood wing panel joints & inspection hatches
    wing_x_seams = np.array([1.2, 2.0, 3.45, 4.6, 5.9, 7.2, 8.5, 9.6], dtype=np.float32)
    d_wx = np.min(np.abs(ax[..., None] - wing_x_seams[None, None, :]), axis=2)
    wing_y_seams = np.array([-1.25, -0.35, 0.55, 1.25], dtype=np.float32)
    d_wy = np.min(np.abs(y[..., None] - wing_y_seams[None, None, :]), axis=2)
    height -= (0.40 * smoothstep(0.016, 0.003, d_wx) + 0.42 * smoothstep(0.016, 0.003, d_wy)) * is_wing.astype(np.float32)

    # 3. Engine nacelle duralumin cowling access hatches & cooling panels
    nac_y_seams = np.array([-1.5, -0.5, 0.45, 1.25, 1.78, 2.25], dtype=np.float32)
    d_ny = np.min(np.abs(y[..., None] - nac_y_seams[None, None, :]), axis=2)
    height -= 0.52 * smoothstep(0.016, 0.003, d_ny) * is_nacelle.astype(np.float32)

    # 4. Horizontal tailplane & fin seams
    height -= 0.40 * smoothstep(0.016, 0.003, np.abs(y - (-9.15))) * is_hstab.astype(np.float32)
    height -= 0.40 * smoothstep(0.016, 0.003, np.abs(z - 1.35)) * is_fin.astype(np.float32)

    # 5. Doped-fabric rib tapes on ailerons, elevators, and rudder
    rib_w = np.cos(ax * (2.0 * math.pi / 0.28)) * 0.5 + 0.5
    rib_r = np.cos(z * (2.0 * math.pi / 0.24)) * 0.5 + 0.5
    height += 0.22 * np.where(is_rudder_fab, rib_r, rib_w) * is_fabric.astype(np.float32)

    # 6. Subtle oil-canning / hand-finished plywood & fabric micro-undulation
    height += (n_med - 0.5) * 0.065 * (is_fuse | is_wing | is_fin | is_hstab | is_nacelle).astype(np.float32)

    inner_valid = erode_mask(valid, 3)
    h_masked = np.where(inner_valid, height, 0.0)
    dh_dx = np.zeros_like(h_masked)
    dh_dy = np.zeros_like(h_masked)
    dh_dx[:, 1:-1] = (h_masked[:, 2:] - h_masked[:, :-2]) * 0.5
    dh_dy[1:-1, :] = (h_masked[2:, :] - h_masked[:-2, :]) * 0.5
    inner_grad = erode_mask(inner_valid, 2)
    strength = 1.55
    gnx = np.where(inner_grad, -dh_dx * strength, 0.0)
    gny = np.where(inner_grad, +dh_dy * strength, 0.0)
    gnz = np.sqrt(np.maximum(0.05, 1.0 - np.clip(gnx * gnx + gny * gny, 0.0, 0.95)))
    nrm_out = np.stack([gnx * 0.5 + 0.5, gny * 0.5 + 0.5, gnz * 0.5 + 0.5], axis=2)

    groove = np.clip(-height * 0.32, 0.0, 0.25)
    albedo = albedo * (1.0 - groove[..., None]) * (0.76 + 0.24 * ao_clean[..., None])

    # Subtle bare-aluminum chipping strictly on duralumin cowlings & nacelles (never on plywood wings!)
    chip_m = ((is_nacelle | fwd_metal) & (y > 1.70) & (n_fine > 0.89) & (n_med > 0.64)).astype(np.float32) * 0.48
    albedo = albedo * (1.0 - chip_m[..., None]) + COL_CHIP_ALU[None, None, :] * chip_m[..., None]

    # Roughness & Metallic maps (composite Italian matte-satin bomber: metal cowl ~0.58, wood ~0.64, fabric ~0.76)
    rough = np.where(upper_mask > 0.5, 0.64, 0.58).astype(np.float32)
    rough = np.where(is_nacelle | fwd_metal, 0.56, rough)
    rough = np.where(is_fabric | aft_fabric_fuse, 0.75, rough)
    rough = np.where(walk_m, 0.90, rough)
    rough = np.where(is_spinner, 0.44, rough)
    rough = np.clip(rough + (n_med - 0.5) * 0.08 + soot_w * 0.26 - oil_w * 0.16, 0.22, 0.95)

    metal = np.full((H, W), 0.03, dtype=np.float32)
    metal = np.where(chip_m > 0.20, 0.72, metal)

    ao_final = np.clip(ao_clean * (1.0 - groove * 0.44), 0.22, 1.0)

    Image.fromarray((np.clip(albedo, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), "RGB").save(tex_dir / "sm79_paint_albedo.png")
    Image.fromarray((np.clip(nrm_out, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), "RGB").save(tex_dir / "sm79_camo_normal.png")
    orm = np.stack([ao_final, rough, metal], axis=2)
    Image.fromarray((np.clip(orm, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), "RGB").resize((2048, 2048), Image.Resampling.BILINEAR).save(tex_dir / "sm79_camo_orm.png")
    Image.fromarray((np.clip(ao_final, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), "L").resize((2048, 2048), Image.Resampling.BILINEAR).save(tex_dir / "sm79_camo_ao.png")
    print(f"[sm79-skin] wrote 4K albedo/normal + 2K ORM/AO into {tex_dir}")


if __name__ == "__main__":
    main()
