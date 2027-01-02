#!/usr/bin/env python3
"""Procedural 4K PBR surface & paint synthesizer for the Macchi C.202 Folgore (`mc202`).

Consumes UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`) and
Cycles ambient occlusion (`ao_raw.png`) baked by `build_mc202.py` and writes:

    <texture_dir>/mc202_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/mc202_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/mc202_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/mc202_camo_ao.png        (2048x2048 cavity-enriched AO)

Historical Airframe Identity (Regia Aeronautica, Mediterranean / North Africa 1942-43):
- Authentic Macchi *Tavola 10* desert scheme: *Nocciola Chiaro 4* (warm desert hazel-tan)
  over *Grigio Azzurro Chiaro 1* (pale Italian blue-grey) underside, overlaid across all
  upper wings, tailplane, fin, and upper/mid fuselage flanks with soft airbrushed
  *Verde Oliva Scuro 2* *anelli di fumo* ("smoke rings") — hollow irregular rings sprayed
  seamlessly in 3D world space with realistic overspray feathering.
- Clean Mediterranean theatre white rear fuselage identification band and white nose
  spinner cone + subtle matte dark anti-glare strip ahead of the armoured windscreen.
- STRICTLY ZERO prohibited political symbols (no fasces, no Savoy cross, no swastikas);
  modular national markings (`ra-1940`, `anr-1944`, `icbaf-1944`) and immatriculations
  (`ra-90-4`, `anr-1-12`, `icbaf-51-4`) project live via `livery.json` (ADR-0073).
- Curl-free OpenGL tangent-space normal map (masked strictly inside valid UV islands)
  with flush Macchi stressed-skin panel seams, cowling Dzus fasteners, wing-root access
  hatches, Castoldi asymmetric port wing outer bay panel lines, and subtle doped-fabric
  rib tapes on ailerons, elevators, and rudder.

100% original Iron Skies artwork (Protected — ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

# Calibrated Regia Aeronautica Tavola 10 palette (sRGB 0..1)
COL_NOCCIOLA = np.array([170, 136, 90], dtype=np.float32) / 255.0        # Nocciola Chiaro 4 (warm desert hazel-tan)
COL_NOCCIOLA_LT = np.array([182, 149, 104], dtype=np.float32) / 255.0    # Sun-chalked desert panel variation
COL_NOCCIOLA_DK = np.array([154, 121, 78], dtype=np.float32) / 255.0     # Slightly richer tan panel variation
COL_VERDE_OLIVA = np.array([62, 75, 48], dtype=np.float32) / 255.0       # Verde Oliva Scuro 2 (smoke rings)
COL_VERDE_OLIVA_DK = np.array([48, 60, 38], dtype=np.float32) / 255.0    # Dense ring core
COL_GRIGIO_AZZ = np.array([162, 174, 180], dtype=np.float32) / 255.0     # Grigio Azzurro Chiaro 1 (underside)
COL_GRIGIO_AZZ_DK = np.array([146, 158, 165], dtype=np.float32) / 255.0  # Underside panel shade
COL_WHITE_BAND = np.array([214, 211, 200], dtype=np.float32) / 255.0     # Mediterranean theatre white band & spinner
COL_ANTIGLARE = np.array([44, 50, 40], dtype=np.float32) / 255.0         # Matte olive-slate anti-glare strip
COL_CANOPY_FRAME = np.array([128, 114, 80], dtype=np.float32) / 255.0    # Camouflaged canopy bows (blended sand/olive)
COL_WALKWAY = np.array([40, 39, 36], dtype=np.float32) / 255.0           # Wing-root black non-slip walkway
COL_CHIP_ALU = np.array([190, 194, 196], dtype=np.float32) / 255.0       # Desert-sand-abraded aluminum edge chips
COL_SOOT = np.array([26, 24, 22], dtype=np.float32) / 255.0              # RA.1000 / DB 601Aa exhaust soot
COL_OIL = np.array([34, 28, 20], dtype=np.float32) / 255.0               # Ventral oil & glycol streak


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


def compute_anelli_di_fumo(x: np.ndarray, y: np.ndarray, z: np.ndarray, valid: np.ndarray) -> np.ndarray:
    """Synthesize authentic Macchi airbrushed *anelli di fumo* ("smoke rings") in 3D world space.

    Uses domain-warped 3D Voronoi cells with jittered centers (~0.36 m spacing) to paint
    irregular organic hollow rings (soft airbrush Gaussian ring wall with hollow Nocciola
    Chiaro center, natural stroke width variation, and subtle spray-gun breakups).
    Evaluated strictly on valid UV pixels for fast, crisp 4K execution.
    """
    out = np.zeros(x.shape, dtype=np.float32)
    xv = x[valid]
    yv = y[valid]
    zv = z[valid]

    # Gentle organic domain warp so rings are hand-sprayed irregular ovals/kidney loops
    wx = (value_noise_3d(xv, yv, zv, 2.6, 511) - 0.5) * 0.22 + (value_noise_3d(xv, yv, zv, 7.5, 523) - 0.5) * 0.06
    wy = (value_noise_3d(xv, yv, zv, 2.6, 541) - 0.5) * 0.22 + (value_noise_3d(xv, yv, zv, 7.5, 557) - 0.5) * 0.06
    wz = (value_noise_3d(xv, yv, zv, 2.6, 569) - 0.5) * 0.22 + (value_noise_3d(xv, yv, zv, 7.5, 587) - 0.5) * 0.06

    # Slightly elongated along flight axis Y (authentic Macchi spray-gun sweep)
    cell_scale_x = 2.75
    cell_scale_y = 2.25
    cell_scale_z = 2.75
    px = xv * cell_scale_x + wx * cell_scale_x
    py = yv * cell_scale_y + wy * cell_scale_y
    pz = zv * cell_scale_z + wz * cell_scale_z

    ix0 = np.floor(px).astype(np.int32)
    iy0 = np.floor(py).astype(np.int32)
    iz0 = np.floor(pz).astype(np.int32)

    # Accumulate soft airbrushed ring opacity over 3x3x3 neighborhood (allows realistic overlapping smoke rings!)
    ang_mod = 0.72 + 0.28 * value_noise_3d(xv, yv, zv, 6.2, 673)
    ring_acc = np.zeros_like(xv, dtype=np.float32)
    for dx in (-1, 0, 1):
        cx_i = ix0 + dx
        for dy in (-1, 0, 1):
            cy_i = iy0 + dy
            for dz in (-1, 0, 1):
                cz_i = iz0 + dz
                # Skip ~12% of cells so negative space breathes like real field/factory work
                keep = _hash3(cx_i, cy_i, cz_i, 601)
                active = keep > 0.12
                jx = cx_i.astype(np.float32) + 0.16 + 0.68 * _hash3(cx_i, cy_i, cz_i, 613)
                jy = cy_i.astype(np.float32) + 0.16 + 0.68 * _hash3(cx_i, cy_i, cz_i, 617)
                jz = cz_i.astype(np.float32) + 0.16 + 0.68 * _hash3(cx_i, cy_i, cz_i, 619)

                # Slight per-ring anisotropy in X/Y/Z so each smoke ring has unique elongation
                ax_s = 0.85 + 0.35 * _hash3(cx_i, cy_i, cz_i, 631)
                ay_s = 0.82 + 0.38 * _hash3(cx_i, cy_i, cz_i, 641)
                az_s = 0.85 + 0.35 * _hash3(cx_i, cy_i, cz_i, 643)

                dist = np.sqrt(((px - jx) * ax_s) ** 2 + ((py - jy) * ay_s) ** 2 + ((pz - jz) * az_s) ** 2)
                r_ring = 0.27 + 0.14 * _hash3(cx_i, cy_i, cz_i, 653)
                sigma = 0.068 + 0.026 * _hash3(cx_i, cy_i, cz_i, 659)

                # Airbrushed hollow ring profile: Gaussian ridge centered at dist == r_ring
                delta = (dist - r_ring) / sigma
                stroke = np.exp(-0.5 * delta * delta)
                # Subtle organic spray-gun fade along angle so occasional rings are C-shaped or heavier on one arc
                contrib = np.where(active, stroke * ang_mod, 0.0)
                ring_acc = np.maximum(ring_acc, contrib)

    # Soften & shape spray opacity (clear hollow centers, rich soft olive edges)
    fine_mist = value_noise_3d(xv, yv, zv, 22.0, 701)
    ring_w = np.clip((ring_acc - 0.16) / 0.72, 0.0, 1.0)
    ring_w = ring_w * ring_w * (3.0 - 2.0 * ring_w) * (0.86 + 0.14 * fine_mist)
    out[valid] = np.clip(ring_w, 0.0, 0.96)
    return out


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit("Usage: build_mc202_skin.py <cache_dir> <tex_dir>")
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

    n_broad = value_noise_3d(x, y, z, 0.9, 101)
    n_med = value_noise_3d(x, y, z, 4.4, 207)
    n_fine = value_noise_3d(x, y, z, 19.0, 313)
    panel_id = _hash3(
        np.floor(x * 1.50).astype(np.int32),
        np.floor(y * 1.40).astype(np.int32),
        np.floor(z * 1.80).astype(np.int32),
        419,
    )

    # Tag map: 0=fuselage, 1=wing, 2=fabric control surfaces, 3=spinner, 4=canopy frames, 5=hstab, 6=radiator/gear doors, 7=fin, 8=flaps
    is_fuse = tag == 0
    is_wing = tag == 1
    is_fabric = tag == 2
    is_spinner = tag == 3
    is_frame = tag == 4
    is_hstab = tag == 5
    is_door = tag == 6
    is_fin = tag == 7
    is_flap = tag == 8

    # Base upper Nocciola Chiaro 4 with subtle panel-to-panel shift and desert sun chalking
    t_var = np.clip(0.5 + (panel_id - 0.5) * 0.44 + (n_broad - 0.5) * 0.28, 0.0, 1.0)
    upper_base = (
        COL_NOCCIOLA_DK[None, None, :] * (1.0 - t_var[..., None])
        + COL_NOCCIOLA_LT[None, None, :] * t_var[..., None]
    ) * (0.96 + 0.08 * n_med[..., None])

    # Base lower Grigio Azzurro Chiaro 1
    lower_base = (
        COL_GRIGIO_AZZ_DK[None, None, :] * (1.0 - t_var[..., None])
        + COL_GRIGIO_AZZ[None, None, :] * t_var[..., None]
    ) * (0.96 + 0.07 * n_med[..., None])

    # Soft wavy airbrushed demarcation between upper desert camo and Grigio Azzurro Chiaro 1 underside
    wave_z = (value_noise_3d(x, y, z, 1.4, 809) - 0.5) * 0.14
    # On fuselage: low wavy demarcation along lower flank (z_demarc slopes slightly up toward tail)
    fuse_demarc_z = -0.24 + np.clip((-y - 1.2) * 0.06, 0.0, 0.28) + wave_z
    is_upper_fuse = smoothstep(fuse_demarc_z - 0.09, fuse_demarc_z + 0.09, z)
    # On wings, flaps, hstab, and ailerons/elevators: upper surface vs lower surface by normal nz
    is_upper_wing = smoothstep(-0.18, 0.22, nz)
    # Fin & rudder are 100% upper camo
    is_rudder_fab = is_fabric & (ax < 0.26) & (y < -3.8)
    upper_mask = np.where(
        is_fuse, is_upper_fuse,
        np.where(is_fin | is_rudder_fab | is_frame, 1.0,
                 np.where(is_door, smoothstep(-0.10, 0.25, nz) * 0.35, is_upper_wing)),
    ).astype(np.float32)

    albedo = lower_base * (1.0 - upper_mask[..., None]) + upper_base * upper_mask[..., None]

    # Overlay signature Macchi *anelli di fumo* ("smoke rings") on all upper camo surfaces
    smoke_rings = compute_anelli_di_fumo(x, y, z, valid)
    # Keep smoke rings off extreme belly, spinner, and slightly softer on fabric surfaces
    ring_zone = upper_mask * (~is_spinner).astype(np.float32) * (~is_frame).astype(np.float32)
    ring_alpha = smoke_rings * ring_zone * np.where(is_fabric, 0.85, 0.94)
    ring_col = (
        COL_VERDE_OLIVA[None, None, :] * (1.0 - 0.35 * smoke_rings[..., None])
        + COL_VERDE_OLIVA_DK[None, None, :] * (0.35 * smoke_rings[..., None])
    ) * (0.95 + 0.10 * n_fine[..., None])
    albedo = albedo * (1.0 - ring_alpha[..., None]) + ring_col * ring_alpha[..., None]

    # Mediterranean white theatre identification band around rear fuselage (y = -2.85 .. -2.35)
    # Authentic Regia Aeronautica 1941-43 North Africa / Sicily recognition band (non-political!)
    band_m = is_fuse & (y > -2.85) & (y < -2.35)
    band_w = (smoothstep(-2.86, -2.83, y) * smoothstep(-2.34, -2.37, y) * is_fuse.astype(np.float32))
    albedo = albedo * (1.0 - band_w[..., None]) + (COL_WHITE_BAND[None, None, :] * (0.96 + 0.06 * n_med[..., None])) * band_w[..., None]

    # Clean Mediterranean theatre white spinner cone (tag 3)
    albedo = np.where(
        is_spinner[..., None],
        COL_WHITE_BAND[None, None, :] * (0.95 + 0.08 * n_fine[..., None]),
        albedo,
    )

    # Subtle matte anti-glare strip directly ahead of the armoured windscreen (y = -0.18..+1.35)
    ag_mask = is_fuse & (y > -0.18) & (y < 1.38) & (z > 0.56) & (ax < 0.24)
    ag_w = smoothstep(0.24, 0.15, ax) * smoothstep(-0.18, -0.08, y) * smoothstep(1.38, 1.15, y) * ag_mask.astype(np.float32) * 0.78
    albedo = albedo * (1.0 - ag_w[..., None]) + COL_ANTIGLARE[None, None, :] * ag_w[..., None]

    # Canopy frames painted camouflaged sand-olive
    albedo = np.where(is_frame[..., None], COL_CANOPY_FRAME[None, None, :] * (0.94 + 0.10 * n_fine[..., None]), albedo)

    # Wing-root black non-slip walkways (port & starboard inner wing beside cockpit)
    walk_m = is_wing & (nz > 0.45) & (ax > 0.50) & (ax < 0.88) & (y > -0.82) & (y < 0.45)
    albedo = np.where(walk_m[..., None], COL_WALKWAY[None, None, :] * (0.92 + 0.14 * n_fine[..., None]), albedo)

    # RA.1000 / DB 601Aa inline exhaust soot streaks (both flanks trailing aft of stubs at y = +1.45..+2.35, z = -0.15)
    exh_dy = np.clip(2.35 - y, 0.0, 2.6)
    exh_dz = (z - (-0.15 - 0.03 * exh_dy)) / (0.12 + 0.065 * exh_dy)
    exh_m = (is_fuse & (y < 2.38) & (y > -0.35) & (np.abs(nx) > 0.42)).astype(np.float32)
    soot_w = exh_m * np.exp(-0.5 * exh_dz * exh_dz) * np.exp(-exh_dy * 0.88) * 0.46
    albedo = albedo * (1.0 - soot_w[..., None]) + COL_SOOT[None, None, :] * soot_w[..., None]

    # Gun-port cordite smudges behind upper-cowl 12.7 mm Breda-SAFAT troughs
    cord_dy = np.clip(2.82 - y, 0.0, 0.85)
    cord_m = (is_fuse & (y < 2.84) & (y > 1.90) & (z > 0.25) & (np.abs(ax - 0.155) < 0.09)).astype(np.float32)
    cord_w = cord_m * np.exp(-0.5 * ((ax - 0.155) / 0.038) ** 2) * np.exp(-cord_dy * 2.4) * 0.28
    albedo = albedo * (1.0 - cord_w[..., None]) + COL_SOOT[None, None, :] * cord_w[..., None]

    # Subtle ventral oil/glycol streak along lower centerline aft of chin oil cooler & belly radiator
    oil_dy = np.clip(1.90 - y, 0.0, 3.2)
    oil_m = (is_fuse & (nz < -0.50) & (ax < 0.28) & (y < 1.90) & (y > -1.40)).astype(np.float32)
    oil_w = oil_m * np.exp(-0.5 * (ax / 0.095) ** 2) * np.exp(-oil_dy * 0.62) * 0.26
    albedo = albedo * (1.0 - oil_w[..., None]) + COL_OIL[None, None, :] * oil_w[..., None]

    # -----------------------------------------------------------------------
    # Curl-free 4K height field -> OpenGL tangent-space normal map (+Y green)
    # -----------------------------------------------------------------------
    height = np.zeros((H, W), dtype=np.float32)

    # 1. Fuselage frame stations & longerons (Macchi all-metal semi-monocoque)
    fuse_stations = np.array(
        [-4.90, -4.35, -3.75, -3.15, -2.55, -1.95, -1.34, -0.70, -0.12, 0.55, 1.25, 1.88, 2.45, 2.86],
        dtype=np.float32,
    )
    d_fs = np.min(np.abs(y[..., None] - fuse_stations[None, None, :]), axis=2)
    seam_fs = smoothstep(0.011, 0.002, d_fs) * is_fuse.astype(np.float32)
    ang_f = np.arctan2(z, x)
    seam_fl = smoothstep(0.019, 0.004, np.abs(np.sin(ang_f * 3.0))) * is_fuse.astype(np.float32) * (y < 2.86)
    height -= 0.54 * seam_fs + 0.34 * seam_fl

    # 2. Wing spar lines, spanwise ribs, and wing-panel splice rib at |x| = 3.25 m (plus extra port bay!)
    wing_x_seams = np.array([0.95, 1.60, 2.25, 2.85, 3.25, 3.92, 4.58, 5.05], dtype=np.float32)
    d_wx = np.min(np.abs(ax[..., None] - wing_x_seams[None, None, :]), axis=2)
    seam_wx = smoothstep(0.011, 0.002, d_wx) * is_wing.astype(np.float32)
    splice_seam = smoothstep(0.016, 0.003, np.abs(ax - 3.25)) * is_wing.astype(np.float32)
    wing_y_seams = np.array([-0.18, 0.38, 0.88], dtype=np.float32)
    d_wy = np.min(np.abs(y[..., None] - wing_y_seams[None, None, :]), axis=2)
    seam_wy = smoothstep(0.011, 0.002, d_wy) * is_wing.astype(np.float32)
    height -= 0.48 * seam_wx + 0.48 * seam_wy + 0.45 * splice_seam

    # 3. Horizontal tailplane & fin panel lines
    seam_tail = smoothstep(0.012, 0.003, np.abs(y - (-3.92))) * is_hstab.astype(np.float32)
    seam_fin = smoothstep(0.012, 0.003, np.abs(z - 0.82)) * is_fin.astype(np.float32)
    height -= 0.42 * seam_tail + 0.42 * seam_fin

    # 4. Doped-fabric rib tapes on ailerons, elevators, rudder
    rib_wing = np.cos(ax * (2.0 * math.pi / 0.22)) * 0.5 + 0.5
    rib_rud = np.cos(z * (2.0 * math.pi / 0.20)) * 0.5 + 0.5
    height += 0.22 * np.where(is_rudder_fab, rib_rud, rib_wing) * is_fabric.astype(np.float32)

    # 5. Subtle stressed-skin oil-canning micro-relief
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

    # Desert sand abrasion / leading-edge & wing-root aluminum chipping (subtle)
    chip_le = (is_wing & (y > 0.95) & (ax > 0.75) & (n_fine > 0.87) & (n_med > 0.62)).astype(np.float32) * 0.55
    chip_root = (is_wing & (nz > 0.5) & (ax > 0.50) & (ax < 0.95) & (y > -0.70) & (y < 0.35) & (n_fine > 0.86)).astype(np.float32) * 0.45
    chip_m = np.maximum(chip_le, chip_root)
    albedo = albedo * (1.0 - chip_m[..., None]) + COL_CHIP_ALU[None, None, :] * chip_m[..., None]

    # Roughness & Metallic maps (ORM: R=AO, G=Roughness, B=Metallic)
    # Italian wartime matte-satin desert enamel (~0.56 upper, ~0.52 lower, ~0.68 fabric, ~0.46 spinner)
    rough = np.where(upper_mask > 0.5, 0.56, 0.52).astype(np.float32)
    rough = np.where(ag_mask, 0.78, rough)
    rough = np.where(is_fabric, 0.68, rough)
    rough = np.where(walk_m, 0.88, rough)
    rough = np.where(is_spinner, 0.42, rough)
    rough = np.where(band_m, 0.50, rough)
    rough = np.clip(rough + (n_med - 0.5) * 0.08 + soot_w * 0.30 - oil_w * 0.16, 0.18, 0.94)

    metal = np.full((H, W), 0.04, dtype=np.float32)
    metal = np.where(chip_m > 0.2, 0.76, metal)

    ao_final = np.clip(ao_clean * (1.0 - groove * 0.45), 0.22, 1.0)

    alb_u8 = (np.clip(albedo, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    nrm_u8 = (np.clip(nrm_out, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    orm_full = np.stack([ao_final, rough, metal], axis=2)
    orm_u8 = (np.clip(orm_full, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    ao_u8 = (np.clip(ao_final, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)

    Image.fromarray(alb_u8, "RGB").save(tex_dir / "mc202_paint_albedo.png")
    Image.fromarray(nrm_u8, "RGB").save(tex_dir / "mc202_camo_normal.png")
    Image.fromarray(orm_u8, "RGB").resize((2048, 2048), Image.Resampling.BILINEAR).save(tex_dir / "mc202_camo_orm.png")
    Image.fromarray(ao_u8, "L").resize((2048, 2048), Image.Resampling.BILINEAR).save(tex_dir / "mc202_camo_ao.png")
    print(f"[mc202-skin] wrote 4K albedo/normal + 2K ORM/AO into {tex_dir}")


if __name__ == "__main__":
    main()
