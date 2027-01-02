#!/usr/bin/env python3
"""Procedural 4K PBR surface & paint synthesizer for the Fiat CR.42 Falco (`cr42`).

Consumes UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`) and
Cycles ambient occlusion (`ao_raw.png`) baked by `build_cr42.py` and writes:

    <texture_dir>/cr42_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/cr42_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/cr42_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/cr42_camo_ao.png        (2048x2048 cavity-enriched AO)

Historical Airframe Identity (Regia Aeronautica Mediterranean / North Africa 1940-42):
- Authentic Regia Aeronautica 3-tone mottled scheme: *Giallo Mimetico 3* (warm ochre-sand
  base) overlaid across upper/lower wings, tailplane, fin, upper/mid fuselage flanks, and
  spatted gear fairings with soft airbrushed blotches of *Verde Mimetico 3* (olive green)
  and *Bruno Mimetico* (warm rust-brown) over *Grigio Mimetico* (pale cool grey) undersides.
- STRICTLY ZERO prohibited political symbols (no fasces, no Savoy cross, no swastikas) and
  NO baked white fuselage band or squadriglia numbers — modular national markings
  (`ra-1940`, `anr-1944`, `icbaf-1944`) and immatriculations (`ra-90-4`, `anr-1-12`,
  `icbaf-51-4`) project cleanly live via ADR-0073 `livery.json` without doubling!
- Curl-free 4K OpenGL tangent-space normal map (+Y green, masked strictly inside eroded
  valid UV islands) capturing riveted/corrugated aluminum forward cowling & fuselage
  panels (y > -0.95 m) transitioning cleanly into taut doped-linen fuselage stringer
  facets (y < -0.95 m) and scalloped fabric-over-rib relief across both sesquiplane wings,
  tailplane, ailerons, elevators, and rudder.

100% original Iron Skies artwork (Protected — ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

# Calibrated Regia Aeronautica 1940-42 3-tone Mimetico palette (sRGB 0..1)
COL_GIALLO_3 = np.array([178, 146, 88], dtype=np.float32) / 255.0        # Giallo Mimetico 3 (ochre-sand base)
COL_GIALLO_LT = np.array([190, 159, 102], dtype=np.float32) / 255.0      # Sun-faded fabric/panel tint
COL_GIALLO_DK = np.array([162, 130, 76], dtype=np.float32) / 255.0       # Richer ochre shade
COL_VERDE_3 = np.array([72, 86, 54], dtype=np.float32) / 255.0           # Verde Mimetico 3 (olive green blotches)
COL_VERDE_DK = np.array([56, 70, 42], dtype=np.float32) / 255.0          # Dense olive core
COL_BRUNO = np.array([112, 72, 48], dtype=np.float32) / 255.0            # Bruno Mimetico (rust-brown blotches)
COL_BRUNO_DK = np.array([92, 56, 36], dtype=np.float32) / 255.0          # Deep rust-brown core
COL_GRIGIO_MIM = np.array([166, 173, 176], dtype=np.float32) / 255.0     # Grigio Mimetico (light grey underside)
COL_GRIGIO_DK = np.array([148, 156, 160], dtype=np.float32) / 255.0      # Underside shade variation
COL_SPINNER_ALU = np.array([186, 190, 192], dtype=np.float32) / 255.0    # Satin aluminum Fiat-Hamilton spinner
COL_FRAME = np.array([116, 104, 72], dtype=np.float32) / 255.0           # Camouflaged windscreen frame
COL_CHIP_ALU = np.array([192, 196, 198], dtype=np.float32) / 255.0       # Chipped aluminum cowling/step edges
COL_SOOT = np.array([26, 24, 22], dtype=np.float32) / 255.0              # Fiat A.74 radial exhaust soot
COL_OIL = np.array([34, 28, 20], dtype=np.float32) / 255.0               # Radial belly oil film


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


def compute_italian_mottle(
    x: np.ndarray, y: np.ndarray, z: np.ndarray, valid: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Synthesize authentic Fiat 3-tone Regia Aeronautica mottled blotches in 3D world space.

    Returns (verde_weight, bruno_weight) with soft airbrushed overspray edges and irregular
    organic shapes matching early-war Fiat Torino factory CR.42 camouflage.
    """
    verde = np.zeros(x.shape, dtype=np.float32)
    bruno = np.zeros(x.shape, dtype=np.float32)
    xv, yv, zv = x[valid], y[valid], z[valid]

    # Multi-octave domain warp for organic spray-gun blotches
    wx = (value_noise_3d(xv, yv, zv, 2.2, 401) - 0.5) * 0.34 + (value_noise_3d(xv, yv, zv, 6.4, 419) - 0.5) * 0.09
    wy = (value_noise_3d(xv, yv, zv, 2.2, 431) - 0.5) * 0.34 + (value_noise_3d(xv, yv, zv, 6.4, 439) - 0.5) * 0.09
    wz = (value_noise_3d(xv, yv, zv, 2.2, 449) - 0.5) * 0.34 + (value_noise_3d(xv, yv, zv, 6.4, 457) - 0.5) * 0.09

    px, py, pz = xv + wx, yv + wy, zv + wz

    # Verde Mimetico 3 irregular blotches (~36% upper coverage)
    fv1 = value_noise_3d(px, py * 0.88, pz, 1.85, 503)
    fv2 = value_noise_3d(px, py, pz, 4.10, 521)
    fv3 = value_noise_3d(xv, yv, zv, 11.0, 541)
    v_field = 0.62 * fv1 + 0.28 * fv2 + 0.10 * fv3
    vw = smoothstep(0.51, 0.63, v_field)

    # Bruno Mimetico rust-brown blotches (~26% upper coverage, mostly distinct from green)
    fb1 = value_noise_3d(px + 2.7, py * 0.90 - 1.9, pz + 0.8, 2.05, 607)
    fb2 = value_noise_3d(px - 1.3, py + 3.1, pz, 4.40, 619)
    fb3 = value_noise_3d(xv, yv, zv, 12.5, 631)
    b_field = 0.60 * fb1 + 0.30 * fb2 + 0.10 * fb3
    bw = smoothstep(0.55, 0.67, b_field) * (1.0 - 0.65 * vw)

    verde[valid] = np.clip(vw * 0.94, 0.0, 0.95)
    bruno[valid] = np.clip(bw * 0.92, 0.0, 0.93)
    return verde, bruno


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit("Usage: build_cr42_skin.py <cache_dir> <tex_dir>")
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

    x, y, z = pos[:, :, 0], pos[:, :, 1], pos[:, :, 2]
    ax = np.abs(x)
    nx, ny, nz = nrm[:, :, 0], nrm[:, :, 1], nrm[:, :, 2]
    tag = np.round(tag_raw * 10.0).astype(np.int32)

    ao_img = Image.open(cache_dir / "ao_raw.png").convert("L")
    ao_raw = np.asarray(ao_img.resize((W, H), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    ao_clean = np.clip(0.34 + 0.66 * ao_raw, 0.30, 1.0)

    n_broad = value_noise_3d(x, y, z, 0.95, 101)
    n_med = value_noise_3d(x, y, z, 4.8, 211)
    n_fine = value_noise_3d(x, y, z, 21.0, 307)
    panel_id = _hash3(
        np.floor(x * 1.60).astype(np.int32),
        np.floor(y * 1.50).astype(np.int32),
        np.floor(z * 1.80).astype(np.int32),
        419,
    )

    # Tag map:
    # 0 = fuselage + A.74 radial cowling & blisters
    # 1 = upper & lower sesquiplane wings
    # 2 = fabric control surfaces (upper ailerons, elevators, rudder)
    # 3 = spinner
    # 4 = windscreen frames
    # 5 = horizontal tailplane
    # 6 = fixed wheel spats, trouser leg fairings, tail spat, Warren-truss & cabane struts
    # 7 = vertical fin
    is_fuse = tag == 0
    is_wing = tag == 1
    is_fabric = tag == 2
    is_spinner = tag == 3
    is_frame = tag == 4
    is_hstab = tag == 5
    is_fairing = tag == 6
    is_fin = tag == 7

    # Identify metal forward fuselage/cowl vs doped-linen aft fuselage
    is_metal_fuse = is_fuse & (y > -0.95)
    is_linen_fuse = is_fuse & (y <= -0.95)
    is_rudder_fab = is_fabric & (ax < 0.22) & (y < -4.90)
    # Distinguish spats (z < -0.75 or y < -4.8) vs interplane/cabane struts (z > -0.45 and y > -1.0)
    is_strut = is_fairing & (y > -1.20) & (z > -0.42)
    is_spat = is_fairing & (~is_strut)

    # Base upper Giallo Mimetico 3 (ochre-sand)
    t_var = np.clip(0.5 + (panel_id - 0.5) * 0.42 + (n_broad - 0.5) * 0.26, 0.0, 1.0)
    upper_base = (
        COL_GIALLO_DK[None, None, :] * (1.0 - t_var[..., None])
        + COL_GIALLO_LT[None, None, :] * t_var[..., None]
    ) * (0.96 + 0.08 * n_med[..., None])

    # Base lower Grigio Mimetico (light cool grey)
    lower_base = (
        COL_GRIGIO_DK[None, None, :] * (1.0 - t_var[..., None])
        + COL_GRIGIO_MIM[None, None, :] * t_var[..., None]
    ) * (0.96 + 0.07 * n_med[..., None])

    # Soft wavy demarcation between upper 3-tone camo and Grigio Mimetico underside
    wave_z = (value_noise_3d(x, y, z, 1.6, 809) - 0.5) * 0.12
    # Fuselage: low wavy demarcation wrapping down along belly flanks (cowling wraps low too)
    fuse_demarc_z = -0.34 + np.clip((-y - 1.4) * 0.05, 0.0, 0.24) + wave_z
    is_upper_fuse = smoothstep(fuse_demarc_z - 0.08, fuse_demarc_z + 0.08, z)
    # Wings, tailplane, ailerons, elevators: upper surface vs lower surface by normal nz
    is_upper_wing = smoothstep(-0.18, 0.20, nz)
    # Wheel spats: upper & side camo fading into grey underneath; interplane/cabane struts: Grigio Mimetico
    is_upper_spat = smoothstep(-0.45, 0.05, nz) * 0.92
    upper_mask = np.where(
        is_fuse, is_upper_fuse,
        np.where(
            is_fin | is_rudder_fab | is_frame, 1.0,
            np.where(is_strut, 0.0, np.where(is_spat, is_upper_spat, is_upper_wing)),
        ),
    ).astype(np.float32)

    albedo = lower_base * (1.0 - upper_mask[..., None]) + upper_base * upper_mask[..., None]

    # Overlay authentic 3-tone Regia Aeronautica mottled blotches (Verde Mimetico 3 + Bruno Mimetico)
    verde_w, bruno_w = compute_italian_mottle(x, y, z, valid)
    camo_zone = upper_mask * (~is_spinner).astype(np.float32) * (~is_frame).astype(np.float32)
    v_alpha = verde_w * camo_zone
    b_alpha = bruno_w * camo_zone
    v_col = (COL_VERDE_3[None, None, :] * 0.72 + COL_VERDE_DK[None, None, :] * 0.28) * (0.95 + 0.10 * n_fine[..., None])
    b_col = (COL_BRUNO[None, None, :] * 0.72 + COL_BRUNO_DK[None, None, :] * 0.28) * (0.95 + 0.10 * n_fine[..., None])
    albedo = albedo * (1.0 - v_alpha[..., None]) + v_col * v_alpha[..., None]
    albedo = albedo * (1.0 - b_alpha[..., None]) + b_col * b_alpha[..., None]

    # Satin brushed aluminum spinner (tag 3) — NO baked fuselage band or codes!
    albedo = np.where(
        is_spinner[..., None],
        COL_SPINNER_ALU[None, None, :] * (0.94 + 0.10 * n_fine[..., None]),
        albedo,
    )
    albedo = np.where(
        is_frame[..., None],
        COL_FRAME[None, None, :] * (0.94 + 0.10 * n_fine[..., None]),
        albedo,
    )

    # Twin Fiat A.74 radial exhaust soot streaks trailing aft from lower-flank pipes (|x|~0.62, y~+0.60, z~-0.55)
    exh_dy = np.clip(0.65 - y, 0.0, 2.5)
    exh_dz = (z - (-0.52 + 0.02 * exh_dy)) / (0.14 + 0.07 * exh_dy)
    exh_m = (is_fuse & (y < 0.72) & (y > -1.80) & (np.abs(nx) > 0.35)).astype(np.float32)
    soot_w = exh_m * np.exp(-0.5 * exh_dz * exh_dz) * np.exp(-exh_dy * 0.92) * 0.44
    albedo = albedo * (1.0 - soot_w[..., None]) + COL_SOOT[None, None, :] * soot_w[..., None]

    # Twin 12.7 mm Breda-SAFAT upper-cowling cordite smudges (|x| ~ 0.130, y < +0.94, z > +0.50)
    cord_dy = np.clip(0.95 - y, 0.0, 0.75)
    cord_m = (is_fuse & (y < 0.96) & (y > 0.15) & (z > 0.45) & (np.abs(ax - 0.130) < 0.08)).astype(np.float32)
    cord_w = cord_m * np.exp(-0.5 * ((ax - 0.130) / 0.036) ** 2) * np.exp(-cord_dy * 2.6) * 0.26
    albedo = albedo * (1.0 - cord_w[..., None]) + COL_SOOT[None, None, :] * cord_w[..., None]

    # Subtle radial engine ventral oil streak along lower fuselage belly
    oil_dy = np.clip(0.90 - y, 0.0, 3.0)
    oil_m = (is_fuse & (nz < -0.45) & (ax < 0.28) & (y < 0.92) & (y > -2.10)).astype(np.float32)
    oil_w = oil_m * np.exp(-0.5 * (ax / 0.11) ** 2) * np.exp(-oil_dy * 0.65) * 0.28
    albedo = albedo * (1.0 - oil_w[..., None]) + COL_OIL[None, None, :] * oil_w[..., None]

    # -----------------------------------------------------------------------
    # Curl-free 4K height field -> OpenGL tangent-space normal map (+Y green)
    # -----------------------------------------------------------------------
    height = np.zeros((H, W), dtype=np.float32)

    # 1. Riveted aluminum cowling & forward fuselage panels (y > -0.95 m)
    metal_stations = np.array([-0.92, -0.35, 0.25, 0.91, 1.32, 1.66], dtype=np.float32)
    d_ms = np.min(np.abs(y[..., None] - metal_stations[None, None, :]), axis=2)
    seam_ms = smoothstep(0.011, 0.002, d_ms) * is_metal_fuse.astype(np.float32)
    ang_f = np.arctan2(z, x)
    seam_ml = smoothstep(0.020, 0.004, np.abs(np.sin(ang_f * 4.0))) * is_metal_fuse.astype(np.float32) * (y < 1.65)
    # Subtle Fiat forward aluminum side corrugation/louver flutes behind cowling (0.25 < y < 0.88)
    flute_m = (is_metal_fuse & (y > 0.30) & (y < 0.86) & (np.abs(nx) > 0.55) & (z > -0.35) & (z < 0.35)).astype(np.float32)
    flute_h = np.sin(z * (2.0 * math.pi / 0.055)) * 0.16 * flute_m
    height -= 0.54 * seam_ms + 0.34 * seam_ml
    height += flute_h

    # 2. Taut doped-linen rear fuselage stringers (y <= -0.95 m) — signature CR.42 faceted longerons!
    stringer_ridge = (np.cos(ang_f * 12.0) * 0.5 + 0.5) ** 1.6
    height += 0.26 * stringer_ridge * is_linen_fuse.astype(np.float32)
    # Rear fuselage lacing & inspection frame rings
    linen_rings = np.array([-1.92, -2.65, -3.40, -4.15, -4.85], dtype=np.float32)
    d_lr = np.min(np.abs(y[..., None] - linen_rings[None, None, :]), axis=2)
    height -= 0.22 * smoothstep(0.012, 0.003, d_lr) * is_linen_fuse.astype(np.float32)

    # 3. Scalloped doped-linen wing & tailplane rib tapes (0.24 m spacing on sesquiplane wings, 0.20 m on tail)
    rib_wing = (np.cos(ax * (2.0 * math.pi / 0.24)) * 0.5 + 0.5) ** 1.5
    rib_tail = (np.cos(ax * (2.0 * math.pi / 0.20)) * 0.5 + 0.5) ** 1.5
    rib_fin = (np.cos(z * (2.0 * math.pi / 0.20)) * 0.5 + 0.5) ** 1.5
    # Leading-edge metal D-nose smooth sheet forward of front spar (~y > 0.22 upper / +0.10 lower)
    is_wing_fab = is_wing & (y < 0.24)
    height += 0.28 * rib_wing * is_wing_fab.astype(np.float32)
    height -= 0.42 * smoothstep(0.012, 0.002, np.abs(y - 0.24)) * is_wing.astype(np.float32)
    height += 0.24 * rib_tail * is_hstab.astype(np.float32)
    height += 0.22 * rib_fin * is_fin.astype(np.float32)
    height += 0.26 * np.where(is_rudder_fab, rib_fin, rib_wing) * is_fabric.astype(np.float32)

    # 4. Wheel spat parting seams
    seam_spat = smoothstep(0.012, 0.003, np.abs(z - (-1.42))) * is_spat.astype(np.float32)
    height -= 0.38 * seam_spat

    # 5. Subtle canvas weave & stressed aluminum micro-relief
    height += (n_med - 0.5) * 0.065 * (is_fuse | is_wing | is_fin | is_hstab | is_spat).astype(np.float32)

    # Strictly mask height inside valid UV interior so island borders never create curl spikes
    inner_valid = erode_mask(valid, 3)
    height_masked = np.where(inner_valid, height, 0.0)
    dh_dx = np.zeros_like(height_masked)
    dh_dy = np.zeros_like(height_masked)
    dh_dx[:, 1:-1] = (height_masked[:, 2:] - height_masked[:, :-2]) * 0.5
    dh_dy[1:-1, :] = (height_masked[2:, :] - height_masked[:-2, :]) * 0.5
    inner_grad = erode_mask(inner_valid, 2)
    strength = 1.65
    gnx = np.where(inner_grad, -dh_dx * strength, 0.0)
    gny = np.where(inner_grad, +dh_dy * strength, 0.0)
    gnz = np.sqrt(np.maximum(0.05, 1.0 - np.clip(gnx * gnx + gny * gny, 0.0, 0.95)))
    nrm_out = np.stack([gnx * 0.5 + 0.5, gny * 0.5 + 0.5, gnz * 0.5 + 0.5], axis=2)

    # Groove shading + Cycles AO
    groove = np.clip(-height * 0.30, 0.0, 0.24)
    albedo = albedo * (1.0 - groove[..., None]) * (0.76 + 0.24 * ao_clean[..., None])

    # Subtle aluminum edge chipping strictly on metal forward cowling/panel fasteners & spats
    chip_cowl = (is_metal_fuse & (y > 0.85) & (n_fine > 0.89) & (n_med > 0.64)).astype(np.float32) * 0.45
    chip_spat = (is_spat & (z < -1.55) & (n_fine > 0.88)).astype(np.float32) * 0.30
    chip_m = np.maximum(chip_cowl, chip_spat)
    albedo = albedo * (1.0 - chip_m[..., None]) + COL_CHIP_ALU[None, None, :] * chip_m[..., None]

    # Roughness & Metallic maps (ORM: R=AO, G=Roughness, B=Metallic)
    # Forward aluminum panels & spats slightly satin (0.50-0.54); doped-linen wings/rear fuse matte-satin (0.64-0.68)
    rough = np.where(is_metal_fuse | is_spat | is_strut, 0.52, 0.66).astype(np.float32)
    rough = np.where(is_fabric, 0.70, rough)
    rough = np.where(is_spinner, 0.30, rough)
    rough = np.clip(rough + (n_med - 0.5) * 0.08 + soot_w * 0.28 - oil_w * 0.16, 0.18, 0.94)

    metal = np.where(is_metal_fuse | is_spat | is_strut, 0.08, 0.02).astype(np.float32)
    metal = np.where(is_spinner, 0.78, metal)
    metal = np.where(chip_m > 0.2, 0.76, metal)

    ao_final = np.clip(ao_clean * (1.0 - groove * 0.42), 0.22, 1.0)

    alb_u8 = (np.clip(albedo, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    nrm_u8 = (np.clip(nrm_out, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    orm_full = np.stack([ao_final, rough, metal], axis=2)
    orm_u8 = (np.clip(orm_full, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    ao_u8 = (np.clip(ao_final, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)

    Image.fromarray(alb_u8, "RGB").save(tex_dir / "cr42_paint_albedo.png")
    Image.fromarray(nrm_u8, "RGB").save(tex_dir / "cr42_camo_normal.png")
    Image.fromarray(orm_u8, "RGB").resize((2048, 2048), Image.Resampling.BILINEAR).save(tex_dir / "cr42_camo_orm.png")
    Image.fromarray(ao_u8, "L").resize((2048, 2048), Image.Resampling.BILINEAR).save(tex_dir / "cr42_camo_ao.png")
    print(f"[cr42-skin] wrote 4K albedo/normal + 2K ORM/AO into {tex_dir}")


if __name__ == "__main__":
    main()
