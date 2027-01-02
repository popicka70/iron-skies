#!/usr/bin/env python3
"""Procedural 4K PBR surface & paint synthesizer for the Nakajima Ki-43-II Hayabusa (`ki43`).

Consumes UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`) and
Cycles ambient occlusion (`ao_raw.png`) baked by `build_ki43.py` and writes:

    <texture_dir>/ki43_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/ki43_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/ki43_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/ki43_camo_ao.png        (2048x2048 cavity-enriched AO)

Historical Airframe Identity (Imperial Japanese Army Air Service, 1943-1944):
- Authentic Nakajima factory/operational IJA #1 Dark Green (*Ohryoku 7-go* / deep army
  jungle green) upper surfaces over natural bare Alclad duralumin undersides with subtle
  per-panel alloy sheet tonal shift and soft airbrushed flank demarcation.
- Matte dark blue-black anti-glare strip ahead of the compact framed windscreen, dark
  blue-black forward radial cowl lip, and crisp yellow IJA theatre IFF leading-edge
  identification strips along the inboard/mid wing leading edges.
- STRICTLY ZERO baked national markings, fuselage bands, or tail codes in the 4K albedo —
  all Hinomaru (`ija-1942`) and *Sentai* markings (`ija-64-sentai-1`, `ija-50-sentai-24`)
  project live through Iron Skies' modular ADR-0073 `livery.json` pipeline.
- Curl-free OpenGL tangent-space normal map (masked strictly inside valid UV islands)
  with flush Nakajima stressed-skin fuselage/wing panel seams, cowling Dzus fasteners,
  wing outer-panel splice seam at `|X| = 2.24 m`, Fowler butterfly flap panel line, and
  doped-fabric rib tapes on ailerons, elevators, and rudder.

100% original Iron Skies artwork (Protected — ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

# Calibrated Imperial Japanese Army Air Service (IJAAF) Ki-43-II palette (sRGB 0..1)
COL_IJA_GREEN = np.array([50, 62, 42], dtype=np.float32) / 255.0          # IJA #1 Dark Green (Nakajima)
COL_IJA_GREEN_LT = np.array([62, 74, 52], dtype=np.float32) / 255.0       # Sun-faded tropical panel shift
COL_IJA_GREEN_DK = np.array([39, 50, 34], dtype=np.float32) / 255.0       # Deeper shaded panel variation
COL_BARE_ALU = np.array([176, 181, 184], dtype=np.float32) / 255.0        # Unpainted Alclad duralumin underside
COL_BARE_ALU_LT = np.array([192, 196, 199], dtype=np.float32) / 255.0     # Brighter rolled alloy sheet
COL_BARE_ALU_DK = np.array([156, 162, 166], dtype=np.float32) / 255.0     # Oxidized/shaded alloy sheet
COL_FABRIC_GREY = np.array([154, 158, 146], dtype=np.float32) / 255.0     # Doped fabric underside (grey-green)
COL_ANTIGLARE = np.array([28, 32, 36], dtype=np.float32) / 255.0          # Matte blue-black anti-glare upper deck
COL_COWL_LIP = np.array([34, 40, 38], dtype=np.float32) / 255.0           # Dark anodized cowling lip
COL_IFF_YELLOW = np.array([218, 168, 34], dtype=np.float32) / 255.0       # IJA yellow IFF leading-edge strip
COL_CANOPY_FRAME = np.array([48, 58, 40], dtype=np.float32) / 255.0       # IJA Dark Green canopy framing
COL_SPINNER = np.array([58, 62, 56], dtype=np.float32) / 255.0            # Neutral IJA slate-green spinner base
COL_WALKWAY = np.array([34, 34, 32], dtype=np.float32) / 255.0            # Port wing-root non-slip walkway
COL_CHIP_ALU = np.array([194, 198, 200], dtype=np.float32) / 255.0        # Field-worn bare aluminum chipping
COL_SOOT = np.array([24, 22, 20], dtype=np.float32) / 255.0               # Ha-115 radial exhaust soot
COL_OIL = np.array([34, 28, 20], dtype=np.float32) / 255.0                # Ventral radial engine oil streak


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
        raise SystemExit("Usage: build_ki43_skin.py <cache_dir> <tex_dir>")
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

    n_broad = value_noise_3d(x, y, z, 0.95, 107)
    n_med = value_noise_3d(x, y, z, 4.6, 211)
    n_fine = value_noise_3d(x, y, z, 20.0, 317)
    panel_id = _hash3(
        np.floor(x * 1.55).astype(np.int32),
        np.floor(y * 1.45).astype(np.int32),
        np.floor(z * 1.85).astype(np.int32),
        431,
    )

    # Tag map: 0=fuselage, 1=wing, 2=fabric control surfaces, 3=spinner, 4=canopy frames, 5=hstab, 6=oil cooler/gear doors, 7=fin, 8=flaps
    is_fuse = tag == 0
    is_wing = tag == 1
    is_fabric = tag == 2
    is_spinner = tag == 3
    is_frame = tag == 4
    is_hstab = tag == 5
    is_door = tag == 6
    is_fin = tag == 7
    is_flap = tag == 8

    # Base upper IJA #1 Dark Green with subtle tropical sun-chalking & panel variation
    t_var = np.clip(0.5 + (panel_id - 0.5) * 0.44 + (n_broad - 0.5) * 0.28, 0.0, 1.0)
    upper_base = (
        COL_IJA_GREEN_DK[None, None, :] * (1.0 - t_var[..., None])
        + COL_IJA_GREEN_LT[None, None, :] * t_var[..., None]
    ) * (0.95 + 0.10 * n_med[..., None])

    # Subtle hand-sprayed field weathering/mottle variation within the IJA Dark Green upper coat
    mottle_n = value_noise_3d(x, y, z, 2.8, 577) * 0.65 + value_noise_3d(x, y, z, 7.2, 607) * 0.35
    upper_base = upper_base * (0.92 + 0.16 * mottle_n[..., None])

    # Base lower natural Alclad duralumin (painted IJA grey-green on doped fabric control surfaces)
    lower_metal = (
        COL_BARE_ALU_DK[None, None, :] * (1.0 - t_var[..., None])
        + COL_BARE_ALU_LT[None, None, :] * t_var[..., None]
    ) * (0.96 + 0.08 * n_med[..., None])
    lower_fabric = COL_FABRIC_GREY[None, None, :] * (0.95 + 0.08 * n_med[..., None])
    lower_base = np.where(is_fabric[..., None], lower_fabric, lower_metal)

    # Soft wavy airbrushed demarcation between upper IJA Dark Green and natural aluminum underside
    wave_z = (value_noise_3d(x, y, z, 1.6, 811) - 0.5) * 0.11
    fuse_demarc_z = -0.22 + np.clip((-y - 1.5) * 0.055, 0.0, 0.30) + wave_z
    is_upper_fuse = smoothstep(fuse_demarc_z - 0.08, fuse_demarc_z + 0.08, z)
    is_upper_wing = smoothstep(-0.18, 0.20, nz)
    is_rudder_fab = is_fabric & (ax < 0.22) & (y < -5.2)
    upper_mask = np.where(
        is_fuse, is_upper_fuse,
        np.where(is_fin | is_rudder_fab | is_frame, 1.0,
                 np.where(is_door, smoothstep(-0.10, 0.25, nz) * 0.15, is_upper_wing)),
    ).astype(np.float32)

    albedo = lower_base * (1.0 - upper_mask[..., None]) + upper_base * upper_mask[..., None]

    # Matte blue-black anti-glare deck ahead of windscreen (y in [+0.08, +1.55], upper cowl)
    ag_mask = is_fuse & (y > 0.06) & (y < 1.60) & (z > 0.34) & (ax < 0.34)
    ag_w = smoothstep(0.35, 0.23, ax) * smoothstep(0.06, 0.14, y) * smoothstep(1.62, 1.48, y) * ag_mask.astype(np.float32)
    albedo = albedo * (1.0 - ag_w[..., None]) + COL_ANTIGLARE[None, None, :] * ag_w[..., None]

    # Subtle dark anodized cowl lip ring (y > +1.76 on fuselage front lip)
    cowl_lip_w = smoothstep(1.74, 1.80, y) * is_fuse.astype(np.float32)
    albedo = albedo * (1.0 - cowl_lip_w[..., None] * 0.65) + COL_COWL_LIP[None, None, :] * (cowl_lip_w[..., None] * 0.65)

    # Authentic IJA Yellow IFF leading-edge identification strips (|x| in [0.95, 2.70], wing LE y > +0.52)
    iff_x = smoothstep(0.92, 0.96, ax) * smoothstep(2.74, 2.70, ax)
    iff_y = smoothstep(0.48, 0.54, y) * (ny > 0.18).astype(np.float32)
    iff_m = (is_wing.astype(np.float32)) * iff_x * iff_y
    albedo = albedo * (1.0 - iff_m[..., None]) + (COL_IFF_YELLOW[None, None, :] * (0.95 + 0.08 * n_fine[..., None])) * iff_m[..., None]

    # Neutral IJA slate-green spinner base (tag 3) — overridden cleanly by ADR-0073 livery.json presets
    albedo = np.where(
        is_spinner[..., None],
        COL_SPINNER[None, None, :] * (0.94 + 0.10 * n_fine[..., None]),
        albedo,
    )

    # Canopy framing in IJA Dark Green
    albedo = np.where(
        is_frame[..., None],
        COL_CANOPY_FRAME[None, None, :] * (0.94 + 0.10 * n_fine[..., None]),
        albedo,
    )

    # Port wing-root black non-slip boarding walkway
    walk_m = is_wing & (nz > 0.45) & (x < -0.58) & (x > -0.92) & (y > -1.30) & (y < 0.05)
    albedo = np.where(walk_m[..., None], (COL_WALKWAY * 1.35)[None, None, :] * (0.92 + 0.14 * n_fine[..., None]), albedo)

    # Ha-115 twin recessed cowl-flank exhaust soot streaks (trailing aft of y ~ +0.92, z ~ +0.03)
    exh_dy = np.clip(0.95 - y, 0.0, 2.35)
    exh_dz = (z - (0.02 - 0.045 * exh_dy)) / (0.13 + 0.068 * exh_dy)
    exh_m = (is_fuse & (y < 0.98) & (y > -1.45) & (np.abs(nx) > 0.42)).astype(np.float32)
    soot_w = exh_m * np.exp(-0.5 * exh_dz * exh_dz) * np.exp(-exh_dy * 0.92) * 0.44
    albedo = albedo * (1.0 - soot_w[..., None]) + COL_SOOT[None, None, :] * soot_w[..., None]

    # Cordite smudges aft of twin upper-cowling 12.7 mm Ho-103 troughs (|x| ~ 0.130, y ~ +1.80)
    cord_dy = np.clip(1.80 - y, 0.0, 0.78)
    cord_m = (is_fuse & (y < 1.82) & (y > 0.95) & (z > 0.40) & (np.abs(ax - 0.130) < 0.085)).astype(np.float32)
    cord_w = cord_m * np.exp(-0.5 * ((ax - 0.130) / 0.034) ** 2) * np.exp(-cord_dy * 2.5) * 0.26
    albedo = albedo * (1.0 - cord_w[..., None]) + COL_SOOT[None, None, :] * cord_w[..., None]

    # Ventral radial engine oil streak along belly centerline aft of chin oil cooler
    oil_dy = np.clip(0.90 - y, 0.0, 3.1)
    oil_m = (is_fuse & (nz < -0.50) & (ax < 0.28) & (y < 0.90) & (y > -2.30)).astype(np.float32)
    oil_w = oil_m * np.exp(-0.5 * (ax / 0.095) ** 2) * np.exp(-oil_dy * 0.60) * 0.25
    albedo = albedo * (1.0 - oil_w[..., None]) + COL_OIL[None, None, :] * oil_w[..., None]

    # -----------------------------------------------------------------------
    # Curl-free 4K height field -> OpenGL tangent-space normal map (+Y green)
    # -----------------------------------------------------------------------
    height = np.zeros((H, W), dtype=np.float32)

    # 1. Fuselage frame stations & longerons (Nakajima slim circular monocoque)
    fuse_stations = np.array(
        [-5.65, -5.00, -4.35, -3.70, -3.05, -2.40, -1.68, -0.95, -0.32, 0.16, 0.72, 1.09, 1.52, 1.82],
        dtype=np.float32,
    )
    d_fs = np.min(np.abs(y[..., None] - fuse_stations[None, None, :]), axis=2)
    seam_fs = smoothstep(0.011, 0.002, d_fs) * is_fuse.astype(np.float32)
    ang_f = np.arctan2(z, x)
    seam_fl = smoothstep(0.019, 0.004, np.abs(np.sin(ang_f * 3.0))) * is_fuse.astype(np.float32) * (y < 1.82)
    height -= 0.54 * seam_fs + 0.34 * seam_fl

    # 2. Wing spar lines, spanwise ribs, and Ki-43 outer-panel splice at |x| = 2.24 m
    wing_x_seams = np.array([0.74, 1.48, 2.24, 3.05, 3.85, 4.55, 4.96], dtype=np.float32)
    d_wx = np.min(np.abs(ax[..., None] - wing_x_seams[None, None, :]), axis=2)
    seam_wx = smoothstep(0.011, 0.002, d_wx) * is_wing.astype(np.float32)
    splice_seam = smoothstep(0.016, 0.003, np.abs(ax - 2.24)) * is_wing.astype(np.float32)
    wing_y_seams = np.array([-0.82, -0.18, 0.32], dtype=np.float32)
    d_wy = np.min(np.abs(y[..., None] - wing_y_seams[None, None, :]), axis=2)
    seam_wy = smoothstep(0.011, 0.002, d_wy) * is_wing.astype(np.float32)
    height -= 0.48 * seam_wx + 0.48 * seam_wy + 0.44 * splice_seam

    # 3. Horizontal tailplane & fin panel lines
    seam_tail = smoothstep(0.012, 0.003, np.abs(y - (-5.42))) * is_hstab.astype(np.float32)
    seam_fin = smoothstep(0.012, 0.003, np.abs(z - 0.85)) * is_fin.astype(np.float32)
    height -= 0.42 * seam_tail + 0.42 * seam_fin

    # 4. Doped-fabric rib tapes on ailerons, elevators, rudder
    rib_wing = np.cos(ax * (2.0 * math.pi / 0.22)) * 0.5 + 0.5
    rib_rud = np.cos(z * (2.0 * math.pi / 0.20)) * 0.5 + 0.5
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
    strength = 1.60
    gnx = np.where(inner_grad, -dh_dx * strength, 0.0)
    gny = np.where(inner_grad, +dh_dy * strength, 0.0)
    gnz = np.sqrt(np.maximum(0.05, 1.0 - np.clip(gnx * gnx + gny * gny, 0.0, 0.95)))
    nrm_out = np.stack([gnx * 0.5 + 0.5, gny * 0.5 + 0.5, gnz * 0.5 + 0.5], axis=2)

    # Subtle panel groove shading + Cycles AO
    groove = np.clip(-height * 0.34, 0.0, 0.26)
    albedo = albedo * (1.0 - groove[..., None]) * (0.76 + 0.24 * ao_clean[..., None])

    # Authentic Pacific/Burma field paint chipping along wing root, cowl seams, and leading edges
    chip_root = (
        is_wing & (nz > 0.45) & (ax > 0.55) & (ax < 1.15) & (y > -1.35) & (y < 0.20)
        & (n_fine > 0.84) & (n_med > 0.56)
    ).astype(np.float32) * 0.62
    chip_le = (
        is_wing & (y > 0.48) & (ax > 0.75) & (n_fine > 0.86) & (n_med > 0.60)
    ).astype(np.float32) * 0.48
    chip_cowl = (
        is_fuse & (y > 1.00) & (y < 1.80) & (upper_mask > 0.5) & (n_fine > 0.88) & (n_med > 0.62)
    ).astype(np.float32) * 0.42
    chip_m = np.maximum(np.maximum(chip_root, chip_le), chip_cowl) * (1.0 - iff_m)
    albedo = albedo * (1.0 - chip_m[..., None]) + COL_CHIP_ALU[None, None, :] * chip_m[..., None]

    # Roughness & Metallic maps (ORM: R=AO, G=Roughness, B=Metallic)
    # Upper IJA matte-satin lacquer (~0.56), bare natural aluminum underside (~0.34 rough / ~0.72 metal!)
    is_bare_lower = (upper_mask < 0.45) & (~is_fabric) & (~is_spinner) & (~is_frame) & (iff_m < 0.2)
    rough = np.where(is_bare_lower, 0.34, 0.55).astype(np.float32)
    rough = np.where(is_fabric, 0.68, rough)
    rough = np.where(ag_w > 0.4, 0.78, rough)
    rough = np.where(walk_m, 0.88, rough)
    rough = np.where(is_spinner, 0.42, rough)
    rough = np.clip(rough + (n_med - 0.5) * 0.08 + soot_w * 0.30 - oil_w * 0.16, 0.18, 0.94)

    metal = np.where(is_bare_lower, 0.70, 0.05).astype(np.float32)
    metal = np.where(chip_m > 0.2, 0.78, metal)

    ao_final = np.clip(ao_clean * (1.0 - groove * 0.45), 0.22, 1.0)

    alb_u8 = (np.clip(albedo, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    nrm_u8 = (np.clip(nrm_out, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    orm_full = np.stack([ao_final, rough, metal], axis=2)
    orm_u8 = (np.clip(orm_full, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    ao_u8 = (np.clip(ao_final, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)

    Image.fromarray(alb_u8, "RGB").save(tex_dir / "ki43_paint_albedo.png")
    Image.fromarray(nrm_u8, "RGB").save(tex_dir / "ki43_camo_normal.png")
    Image.fromarray(orm_u8, "RGB").resize((2048, 2048), Image.Resampling.BILINEAR).save(tex_dir / "ki43_camo_orm.png")
    Image.fromarray(ao_u8, "L").resize((2048, 2048), Image.Resampling.BILINEAR).save(tex_dir / "ki43_camo_ao.png")
    print(f"[ki43-skin] wrote 4K albedo/normal + 2K ORM/AO into {tex_dir}")


if __name__ == "__main__":
    main()
