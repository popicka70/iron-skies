#!/usr/bin/env python3
"""Procedural 4K PBR surface & paint synthesizer for the Aichi D3A1 Model 11 ("Val").

Consumes UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`) and
Cycles ambient occlusion (`ao_raw.png`) baked by `build_d3a1.py` and writes:

    <texture_dir>/d3a1_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/d3a1_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/d3a1_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/d3a1_camo_ao.png        (2048x2048 cavity-enriched AO)

Historical Airframe Identity (Imperial Japanese Navy, IJN Akagi, 1st Carrier Division,
Kidō Butai, December 1941 — "AI-208"):
- Authentic early-war IJN J3 "Ameiro" (warm amber-tinged grey-green) semi-gloss
  overall finish over stressed-skin aluminum fuselage, elliptical wing, and fixed
  wheel spats with subtle panel-to-panel tonal variation.
- Mitsubishi Q1 Blue-Black Kinsei 44 radial engine cowling, chin oil-cooler lip,
  and matte dark anti-glare upper nose deck ahead of the tandem greenhouse windscreen;
  polished bare-aluminum Sumitomo-Hamilton spinner cone.
- Crisp pure-vector early-war unbordered crimson Hinomaru discs on upper/lower outer
  elliptical wings and both aft fuselage flanks.
- Single crimson 1st Carrier Division (Akagi) rear fuselage tactical stripe and crisp
  black fin code "AI-208" reading left-to-right on BOTH port and starboard vertical
  fin sides strictly forward of the rudder hinge line.
- Curl-free OpenGL tangent-space normal map (strictly masked to valid UV interior)
  with recessed fuselage/elliptical-wing panel seams, folding wingtip joint lines,
  cowling fastener rings, spat fairing seams, and doped-fabric rib tapes on ailerons,
  elevators, and rudder.

100% original Iron Skies artwork (Protected — ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# Calibrated December 1941 IJN Aichi D3A1 Model 11 palette (sRGB 0..1)
COL_AMEIRO = np.array([170, 171, 154], dtype=np.float32) / 255.0       # IJN J3 Ameiro grey-green
COL_AMEIRO_LIGHT = np.array([183, 182, 165], dtype=np.float32) / 255.0 # Sun-warmed J3 panel variation
COL_AMEIRO_SHADE = np.array([154, 156, 140], dtype=np.float32) / 255.0 # Olive-shaded J3 panel variation
COL_COWL_BLACK = np.array([27, 31, 41], dtype=np.float32) / 255.0      # Mitsubishi Q1 Blue-Black cowling
COL_ANTIGLARE = np.array([33, 37, 45], dtype=np.float32) / 255.0       # Matte anti-glare upper deck
COL_HINOMARU = np.array([176, 26, 28], dtype=np.float32) / 255.0       # Early-war IJN crimson Hinomaru
COL_STRIPE_RED = np.array([172, 28, 30], dtype=np.float32) / 255.0     # Akagi 1st CarDiv crimson tail band
COL_CODE_BLACK = np.array([24, 24, 26], dtype=np.float32) / 255.0      # Fin tail code black
COL_WALKWAY = np.array([36, 36, 34], dtype=np.float32) / 255.0         # Wing-root black non-slip walkway
COL_SPINNER_ALU = np.array([196, 200, 204], dtype=np.float32) / 255.0  # Bare aluminum spinner
COL_CHIP_ALU = np.array([192, 196, 200], dtype=np.float32) / 255.0     # Exposed duralumin leading-edge wear
COL_SOOT = np.array([26, 24, 22], dtype=np.float32) / 255.0            # Kinsei 44 exhaust soot
COL_OIL = np.array([34, 28, 20], dtype=np.float32) / 255.0             # Ventral oil streak
COL_CANOPY_FRAME = np.array([158, 160, 144], dtype=np.float32) / 255.0 # Ameiro greenhouse canopy bars
COL_SPAT_GRIME = np.array([92, 86, 74], dtype=np.float32) / 255.0      # Carrier deck / runway spat lower dust

GLYPHS: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {
    "A": [((0.12, 0.94), (0.50, 0.06)), ((0.50, 0.06), (0.88, 0.94)), ((0.26, 0.64), (0.74, 0.64))],
    "I": [((0.50, 0.06), (0.50, 0.94)), ((0.30, 0.06), (0.70, 0.06)), ((0.30, 0.94), (0.70, 0.94))],
    "-": [((0.20, 0.50), (0.80, 0.50))],
    "2": [
        ((0.18, 0.24), (0.30, 0.08)), ((0.30, 0.08), (0.70, 0.08)),
        ((0.70, 0.08), (0.82, 0.24)), ((0.82, 0.24), (0.82, 0.40)),
        ((0.82, 0.40), (0.18, 0.94)), ((0.18, 0.94), (0.84, 0.94)),
    ],
    "0": [
        ((0.28, 0.06), (0.72, 0.06)), ((0.72, 0.06), (0.84, 0.20)),
        ((0.84, 0.20), (0.84, 0.80)), ((0.84, 0.80), (0.72, 0.94)),
        ((0.72, 0.94), (0.28, 0.94)), ((0.28, 0.94), (0.16, 0.80)),
        ((0.16, 0.80), (0.16, 0.20)), ((0.16, 0.20), (0.28, 0.06)),
    ],
    "8": [
        ((0.28, 0.06), (0.72, 0.06)), ((0.72, 0.06), (0.82, 0.18)),
        ((0.82, 0.18), (0.82, 0.36)), ((0.82, 0.36), (0.70, 0.48)),
        ((0.70, 0.48), (0.30, 0.48)), ((0.30, 0.48), (0.18, 0.36)),
        ((0.18, 0.36), (0.18, 0.18)), ((0.18, 0.18), (0.28, 0.06)),
        ((0.70, 0.48), (0.84, 0.62)), ((0.84, 0.62), (0.84, 0.82)),
        ((0.84, 0.82), (0.72, 0.94)), ((0.72, 0.94), (0.28, 0.94)),
        ((0.28, 0.94), (0.16, 0.82)), ((0.16, 0.82), (0.16, 0.62)),
        ((0.16, 0.62), (0.30, 0.48)),
    ],
}


def draw_text_mask(text: str, w: int = 512, h: int = 192, stroke: int = 20) -> np.ndarray:
    img = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(img)
    gw = (w - 24) / max(len(text), 1)
    for i, ch in enumerate(text):
        x0 = 12 + i * gw + gw * 0.08
        cw = gw * 0.84
        for (ax, ay), (bx, by) in GLYPHS.get(ch, []):
            p0 = (x0 + ax * cw, 16 + ay * (h - 32))
            p1 = (x0 + bx * cw, 16 + by * (h - 32))
            dr.line([p0, p1], fill=255, width=stroke, joint="curve")
            r = stroke * 0.45
            for px, py in (p0, p1):
                dr.ellipse((px - r, py - r, px + r, py + r), fill=255)
    return np.asarray(img, dtype=np.float32) / 255.0


def sample_mask(mask: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    h, w = mask.shape
    ix = np.clip((u * (w - 1)).astype(np.int32), 0, w - 1)
    iy = np.clip((v * (h - 1)).astype(np.int32), 0, h - 1)
    inside = (u >= 0.0) & (u <= 1.0) & (v >= 0.0) & (v <= 1.0)
    return np.where(inside, mask[iy, ix], 0.0)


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
        raise SystemExit("Usage: build_d3a1_skin.py <cache_dir> <tex_dir>")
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

    n_broad = value_noise_3d(x, y, z, 0.85, 131)
    n_med = value_noise_3d(x, y, z, 4.0, 241)
    n_fine = value_noise_3d(x, y, z, 17.5, 353)
    panel_id = _hash3(
        np.floor(x * 1.35).astype(np.int32),
        np.floor(y * 1.25).astype(np.int32),
        np.floor(z * 1.75).astype(np.int32),
        467,
    )

    # Base IJN J3 Ameiro overall finish with subtle sheet-metal variation
    albedo = np.empty((H, W, 3), dtype=np.float32)
    t_var = np.clip(0.5 + (panel_id - 0.5) * 0.44 + (n_broad - 0.5) * 0.28, 0.0, 1.0)
    base_hi = (
        COL_AMEIRO_SHADE[None, None, :] * (1.0 - t_var[..., None])
        + COL_AMEIRO_LIGHT[None, None, :] * t_var[..., None]
    )
    albedo[:] = base_hi * (0.96 + 0.08 * n_med[..., None])

    # Tag masks:
    # 0=fuselage, 1=wing, 2=fabric control surfaces, 3=spinner, 4=canopy frames,
    # 5=hstab, 6=wheel spats & trousers, 7=fin, 8=flaps
    is_fuse = tag == 0
    is_wing = tag == 1
    is_fabric = tag == 2
    is_spinner = tag == 3
    is_frame = tag == 4
    is_hstab = tag == 5
    is_spat = tag == 6
    is_fin = tag == 7
    is_flap = tag == 8

    # Fabric control surfaces (slightly lighter doped J3 Ameiro)
    fabric_tint = COL_AMEIRO_LIGHT * 1.03
    albedo = np.where(is_fabric[..., None], fabric_tint[None, None, :] * (0.96 + 0.06 * n_med[..., None]), albedo)

    # Mitsubishi Q1 Blue-Black Kinsei 44 cowling (y > +1.42) & chin scoop lip
    cowl_mask = is_fuse & (y > 1.42)
    cowl_blend = smoothstep(1.39, 1.45, y) * is_fuse.astype(np.float32)
    albedo = albedo * (1.0 - cowl_blend[..., None]) + COL_COWL_BLACK[None, None, :] * cowl_blend[..., None]

    # Matte anti-glare upper nose deck ahead of windscreen (+0.48..+1.45)
    ag_mask = is_fuse & (y > 0.48) & (y <= 1.46) & (z > 0.34) & (ax < 0.36)
    ag_w = smoothstep(0.38, 0.25, ax) * smoothstep(0.48, 0.54, y) * ag_mask.astype(np.float32)
    albedo = albedo * (1.0 - ag_w[..., None]) + COL_ANTIGLARE[None, None, :] * ag_w[..., None]

    # Polished bare-aluminum spinner cone (tag 3)
    albedo = np.where(is_spinner[..., None], COL_SPINNER_ALU[None, None, :] * (0.94 + 0.08 * n_fine[..., None]), albedo)

    # Tandem greenhouse canopy framing (Ameiro exterior)
    albedo = np.where(is_frame[..., None], COL_CANOPY_FRAME[None, None, :], albedo)

    # Wing-root black non-slip walkways flanking the tandem cockpit
    walk_m = is_wing & (nz > 0.45) & (ax > 0.62) & (ax < 1.06) & (y > -1.85) & (y < 0.25)
    albedo = np.where(walk_m[..., None], COL_WALKWAY[None, None, :] * (0.92 + 0.14 * n_fine[..., None]), albedo)

    # Fixed wheel spat lower deck-grime / exhaust-spray weathering
    spat_grime = (is_spat & (z < -1.55)).astype(np.float32) * smoothstep(-1.52, -1.92, z) * (0.18 + 0.14 * n_med)
    albedo = albedo * (1.0 - spat_grime[..., None]) + COL_SPAT_GRIME[None, None, :] * spat_grime[..., None]

    # Akagi 1st Carrier Division single crimson rear fuselage band (y = -2.92..-2.64)
    stripe_m = is_fuse & (y > -2.92) & (y < -2.64) & (ax < 0.65)
    albedo = np.where(stripe_m[..., None], COL_STRIPE_RED[None, None, :], albedo)

    # Pure-vector early-war unbordered crimson Hinomaru discs (Dec 1941 IJN Akagi)
    # 1. Fuselage flanks (both sides, y = -3.96, z = -0.08, R = 0.38 m)
    fuse_side = is_fuse & (np.abs(nx) > 0.55)
    r_fuse = np.hypot(y - (-3.96), z - (-0.08))
    hino_fuse = fuse_side & (r_fuse <= 0.38)
    albedo = np.where(hino_fuse[..., None], COL_HINOMARU[None, None, :], albedo)

    # 2. Upper & lower outer elliptical wings (both sides, |x| = 4.55 m, y = -0.35 m, R = 0.72 m)
    wing_surf = (is_wing | is_fabric | is_flap) & (np.abs(nz) > 0.45) & (ax > 3.2)
    r_wing = np.hypot(ax - 4.55, y - (-0.35))
    hino_wing = wing_surf & (r_wing <= 0.72)
    albedo = np.where(hino_wing[..., None], COL_HINOMARU[None, None, :], albedo)

    # Pure-vector fin tail code "AI-208" (black, reading left-to-right on BOTH sides of fin!)
    # Fin sits at y in [-6.42, -4.60] forward of rudder hinge (-6.46), z in [+0.20, +1.85]
    code_mask_img = draw_text_mask("AI-208", w=512, h=192, stroke=22)
    fin_side = is_fin & (np.abs(nx) > 0.55) & (y > -6.38) & (y < -5.20) & (z > 0.62) & (z < 1.12)
    u_stbd = (y - (-6.34)) / ((-5.28) - (-6.34))
    u_port = ((-5.28) - y) / ((-5.28) - (-6.34))
    u_code = np.where(nx > 0.0, u_stbd, u_port)
    v_code = (1.06 - z) / (1.06 - 0.68)
    c_val = sample_mask(code_mask_img, u_code, v_code) * fin_side.astype(np.float32)
    albedo = albedo * (1.0 - c_val[..., None]) + COL_CODE_BLACK[None, None, :] * c_val[..., None]

    # Kinsei 44 twin-side lower-cowl exhaust soot streaks (aft of y = +1.42)
    exh_dy = np.clip(1.42 - y, 0.0, 2.5)
    exh_dz = (z - (-0.28 - 0.04 * exh_dy)) / (0.16 + 0.07 * exh_dy)
    exh_m = (is_fuse & (y < 1.44) & (y > -1.05) & (np.abs(nx) > 0.38)).astype(np.float32)
    soot_w = exh_m * np.exp(-0.5 * exh_dz * exh_dz) * np.exp(-exh_dy * 0.90) * 0.42
    albedo = albedo * (1.0 - soot_w[..., None]) + COL_SOOT[None, None, :] * soot_w[..., None]

    # Subtle ventral engine oil streak along belly centerline
    oil_dy = np.clip(1.44 - y, 0.0, 3.2)
    oil_m = (is_fuse & (nz < -0.55) & (ax < 0.28) & (y < 1.44) & (y > -2.00)).astype(np.float32)
    oil_w = oil_m * np.exp(-0.5 * (ax / 0.10) ** 2) * np.exp(-oil_dy * 0.62) * 0.24
    albedo = albedo * (1.0 - oil_w[..., None]) + COL_OIL[None, None, :] * oil_w[..., None]

    # -----------------------------------------------------------------------
    # Curl-free 4K height field -> OpenGL tangent-space normal map (+Y green)
    # -----------------------------------------------------------------------
    height = np.zeros((H, W), dtype=np.float32)

    # 1. Fuselage frame stations & longerons
    fuse_stations = np.array(
        [-6.20, -5.45, -4.70, -3.95, -3.20, -2.45, -1.65, -0.80, 0.10, 0.78, 1.42, 1.84, 2.16],
        dtype=np.float32,
    )
    d_fs = np.min(np.abs(y[..., None] - fuse_stations[None, None, :]), axis=2)
    seam_fs = smoothstep(0.011, 0.002, d_fs) * is_fuse.astype(np.float32)
    ang_f = np.arctan2(z, x)
    seam_fl = smoothstep(0.020, 0.004, np.abs(np.sin(ang_f * 3.0))) * is_fuse.astype(np.float32) * (y < 1.44)
    height -= 0.55 * seam_fs + 0.35 * seam_fl

    # 2. Elliptical wing spanwise ribs, chordwise spars, and outer wingtip fold joint (|x| = 5.90 m)
    wing_x_seams = np.array([0.95, 1.85, 2.75, 3.62, 4.50, 5.25, 5.90, 6.55], dtype=np.float32)
    d_wx = np.min(np.abs(ax[..., None] - wing_x_seams[None, None, :]), axis=2)
    seam_wx = smoothstep(0.011, 0.002, d_wx) * is_wing.astype(np.float32)
    fold_seam = smoothstep(0.018, 0.003, np.abs(ax - 5.90)) * is_wing.astype(np.float32)
    wing_y_seams = np.array([-1.05, -0.35, 0.32], dtype=np.float32)
    d_wy = np.min(np.abs(y[..., None] - wing_y_seams[None, None, :]), axis=2)
    seam_wy = smoothstep(0.011, 0.002, d_wy) * is_wing.astype(np.float32)
    height -= 0.50 * seam_wx + 0.50 * seam_wy + 0.55 * fold_seam

    # 3. Wheel spat fairing inspection hatch & trouser collar seams
    spat_seam = smoothstep(0.012, 0.003, np.abs(z - (-1.16))) * is_spat.astype(np.float32)
    spat_v = smoothstep(0.012, 0.003, np.abs(y - 0.82)) * is_spat.astype(np.float32)
    height -= 0.45 * spat_seam + 0.35 * spat_v

    # 4. Horizontal tailplane & vertical fin panel lines
    seam_tail = smoothstep(0.012, 0.003, np.abs(y - (-5.85))) * is_hstab.astype(np.float32)
    seam_fin = smoothstep(0.012, 0.003, np.abs(z - 0.82)) * is_fin.astype(np.float32)
    height -= 0.42 * seam_tail + 0.42 * seam_fin

    # 5. Doped-fabric rib tapes on ailerons, elevators, rudder (raised ridges)
    rib_wing = np.cos(ax * (2.0 * math.pi / 0.24)) * 0.5 + 0.5
    rib_rud = np.cos(z * (2.0 * math.pi / 0.22)) * 0.5 + 0.5
    is_rud_fab = is_fabric & (ax < 0.26) & (y < -5.8)
    height += 0.22 * np.where(is_rud_fab, rib_rud, rib_wing) * is_fabric.astype(np.float32)

    # 6. Subtle stressed-skin duralumin micro-relief
    height += (n_med - 0.5) * 0.08 * (is_fuse | is_wing | is_fin | is_hstab | is_spat).astype(np.float32)

    # Strictly mask height inside valid UV interior so UV island borders stay 100% curl-free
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

    # Seam groove darkening + Cycles AO modulation
    groove = np.clip(-height * 0.35, 0.0, 0.28)
    albedo = albedo * (1.0 - groove[..., None]) * (0.76 + 0.24 * ao_clean[..., None])

    # Subtle leading-edge bare-duralumin chipping
    chip_m = (is_wing & (y > 0.72) & (ax > 0.85) & (n_fine > 0.88) & (n_med > 0.65)).astype(np.float32) * 0.50
    albedo = albedo * (1.0 - chip_m[..., None]) + COL_CHIP_ALU[None, None, :] * chip_m[..., None]

    # ORM maps (R=AO, G=Roughness, B=Metallic)
    rough = np.full((H, W), 0.45, dtype=np.float32)
    rough = np.where(cowl_mask, 0.38, rough)
    rough = np.where(ag_mask, 0.74, rough)
    rough = np.where(is_fabric, 0.64, rough)
    rough = np.where(walk_m, 0.86, rough)
    rough = np.where(is_spinner, 0.22, rough)
    rough = np.clip(rough + (n_med - 0.5) * 0.08 + soot_w * 0.35 + spat_grime * 0.28 - oil_w * 0.18, 0.15, 0.94)

    metal = np.full((H, W), 0.04, dtype=np.float32)
    metal = np.where(is_spinner, 0.88, metal)
    metal = np.where(chip_m > 0.2, 0.75, metal)

    ao_final = np.clip(ao_clean * (1.0 - groove * 0.45), 0.22, 1.0)

    alb_u8 = (np.clip(albedo, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    nrm_u8 = (np.clip(nrm_out, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    orm_full = np.stack([ao_final, rough, metal], axis=2)
    orm_u8 = (np.clip(orm_full, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    ao_u8 = (np.clip(ao_final, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)

    Image.fromarray(alb_u8, "RGB").save(tex_dir / "d3a1_paint_albedo.png")
    Image.fromarray(nrm_u8, "RGB").save(tex_dir / "d3a1_camo_normal.png")
    Image.fromarray(orm_u8, "RGB").resize((2048, 2048), Image.Resampling.BILINEAR).save(tex_dir / "d3a1_camo_orm.png")
    Image.fromarray(ao_u8, "L").resize((2048, 2048), Image.Resampling.BILINEAR).save(tex_dir / "d3a1_camo_ao.png")
    print(f"[d3a1-skin] wrote 4K albedo/normal + 2K ORM/AO into {tex_dir}")


if __name__ == "__main__":
    main()
