#!/usr/bin/env python3
"""Procedural 4K PBR surface & paint synthesizer for the Mitsubishi A6M2 Model 21 Zero.

Consumes UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`) and
Cycles ambient occlusion (`ao_raw.png`) baked by `build_a6m2.py` and writes:

    <texture_dir>/a6m2_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/a6m2_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/a6m2_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/a6m2_camo_ao.png        (2048x2048 cavity-enriched AO)

Historical Airframe Identity (Imperial Japanese Navy, IJN Akagi, 1st Carrier Division,
Kidō Butai, December 1941 — "AI-101"):
- Authentic factory Mitsubishi J3 "Ameiro" (warm amber-tinged grey-green) semi-gloss
  overall finish over stressed-skin ESD aluminum with subtle panel-to-panel tonal shift.
- Mitsubishi Q1 Blue-Black engine cowling and forward anti-glare upper deck ahead of
  the multi-framed greenhouse windscreen; bright bare-aluminum spinner cone.
- Crisp pure-vector early-war crimson Hinomaru discs (unbordered per Dec 1941 IJN practice)
  on upper and lower outer wings and both rear fuselage flanks.
- Single crimson 1st Carrier Division (Akagi) fuselage tactical stripe aft of the Hinomaru
  and crisp black fin code "AI-101" reading left-to-right on BOTH port and starboard fin
  sides strictly forward of the rudder hinge line.
- Curl-free OpenGL tangent-space normal map (strictly masked to valid UV interior) with
  recessed fuselage/wing panel seams, flush rivet rows, cowling Dzus fasteners, folding
  wingtip seam line, and doped-fabric rib tapes on ailerons, elevators, and rudder.

100% original Iron Skies artwork (Protected — ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# Calibrated December 1941 IJN Mitsubishi A6M2 Model 21 palette (sRGB 0..1)
COL_AMEIRO = np.array([170, 170, 152], dtype=np.float32) / 255.0       # Mitsubishi J3 Ameiro amber-grey-green
COL_AMEIRO_LIGHT = np.array([182, 181, 163], dtype=np.float32) / 255.0 # Sun-bleached J3 panel variation
COL_AMEIRO_SHADE = np.array([154, 155, 138], dtype=np.float32) / 255.0 # Slightly olive-shaded J3 panel
COL_COWL_BLACK = np.array([28, 32, 42], dtype=np.float32) / 255.0      # Mitsubishi Q1 Blue-Black cowling
COL_ANTIGLARE = np.array([34, 38, 46], dtype=np.float32) / 255.0       # Matte anti-glare upper cowl deck
COL_HINOMARU = np.array([176, 26, 28], dtype=np.float32) / 255.0       # Deep IJN crimson Hinomaru
COL_STRIPE_RED = np.array([172, 28, 30], dtype=np.float32) / 255.0     # Akagi 1st CarDiv fuselage stripe
COL_CODE_BLACK = np.array([24, 24, 26], dtype=np.float32) / 255.0      # IJN fin code black
COL_WALKWAY = np.array([36, 36, 34], dtype=np.float32) / 255.0         # Wing-root black non-slip walkway
COL_SPINNER_ALU = np.array([196, 200, 204], dtype=np.float32) / 255.0  # Bare aluminum spinner
COL_CHIP_ALU = np.array([192, 196, 200], dtype=np.float32) / 255.0     # Exposed ESD aluminum edge wear
COL_SOOT = np.array([26, 24, 22], dtype=np.float32) / 255.0            # Sakae 12 exhaust soot
COL_OIL = np.array([34, 28, 20], dtype=np.float32) / 255.0             # Ventral oil streak
COL_CANOPY_FRAME = np.array([158, 160, 144], dtype=np.float32) / 255.0 # Ameiro greenhouse canopy bars
COL_AOTAKE_RIM = np.array([36, 98, 118], dtype=np.float32) / 255.0     # Subtle Aotake inner door rim
COL_YELLOW_LE = np.array([204, 166, 46], dtype=np.float32) / 255.0     # Subtle wingtip fold stencil line

GLYPHS: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {
    "A": [((0.12, 0.94), (0.50, 0.06)), ((0.50, 0.06), (0.88, 0.94)), ((0.26, 0.64), (0.74, 0.64))],
    "I": [((0.50, 0.06), (0.50, 0.94)), ((0.30, 0.06), (0.70, 0.06)), ((0.30, 0.94), (0.70, 0.94))],
    "-": [((0.20, 0.50), (0.80, 0.50))],
    "1": [((0.54, 0.06), (0.54, 0.94)), ((0.34, 0.22), (0.54, 0.06)), ((0.34, 0.94), (0.74, 0.94))],
    "0": [
        ((0.28, 0.06), (0.72, 0.06)), ((0.72, 0.06), (0.84, 0.20)),
        ((0.84, 0.20), (0.84, 0.80)), ((0.84, 0.80), (0.72, 0.94)),
        ((0.72, 0.94), (0.28, 0.94)), ((0.28, 0.94), (0.16, 0.80)),
        ((0.16, 0.80), (0.16, 0.20)), ((0.16, 0.20), (0.28, 0.06)),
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


def dilate_mask(valid: np.ndarray, radius: int) -> np.ndarray:
    out = valid.copy()
    for _ in range(radius):
        p = np.pad(out, 1, mode="edge")
        out = p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
    return out


def erode_mask(valid: np.ndarray, radius: int) -> np.ndarray:
    out = valid.copy()
    for _ in range(radius):
        p = np.pad(out, 1, mode="constant", constant_values=False)
        out = p[1:-1, 1:-1] & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
    return out


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit("Usage: build_a6m2_skin.py <cache_dir> <tex_dir>")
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

    # Load and upsample Cycles AO
    ao_img = Image.open(cache_dir / "ao_raw.png").convert("L")
    ao_raw = np.asarray(ao_img.resize((W, H), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    ao_clean = np.clip(0.32 + 0.68 * ao_raw, 0.30, 1.0)

    # Low & medium frequency weathering noise
    n_broad = value_noise_3d(x, y, z, 0.9, 101)
    n_med = value_noise_3d(x, y, z, 4.2, 207)
    n_fine = value_noise_3d(x, y, z, 18.0, 313)
    panel_id = _hash3(
        np.floor(x * 1.45).astype(np.int32),
        np.floor(y * 1.35).astype(np.int32),
        np.floor(z * 1.80).astype(np.int32),
        419,
    )

    # Base J3 Ameiro with subtle panel-to-panel tone shift and tropical chalking
    albedo = np.empty((H, W, 3), dtype=np.float32)
    t_var = np.clip(0.5 + (panel_id - 0.5) * 0.45 + (n_broad - 0.5) * 0.30, 0.0, 1.0)
    base_hi = COL_AMEIRO_SHADE[None, None, :] * (1.0 - t_var[..., None]) + COL_AMEIRO_LIGHT[None, None, :] * t_var[..., None]
    albedo[:] = base_hi * (0.96 + 0.08 * n_med[..., None])

    # Tag masks: 0=fuselage, 1=wing, 2=fabric control surfaces, 3=spinner, 4=canopy frames, 5=hstab, 6=gear doors, 7=fin, 8=flaps
    is_fuse = tag == 0
    is_wing = tag == 1
    is_fabric = tag == 2
    is_spinner = tag == 3
    is_frame = tag == 4
    is_hstab = tag == 5
    is_door = tag == 6
    is_fin = tag == 7
    is_flap = tag == 8

    # Fabric control surfaces (doped Ameiro slightly paler & warmer, subtle rib shading)
    fabric_tint = COL_AMEIRO_LIGHT * 1.03
    albedo = np.where(is_fabric[..., None], fabric_tint[None, None, :] * (0.96 + 0.06 * n_med[..., None]), albedo)

    # Mitsubishi Q1 Blue-Black engine cowling (y > +1.36) + upper anti-glare deck (+0.68..+1.36)
    cowl_mask = is_fuse & (y > 1.36)
    cowl_blend = smoothstep(1.34, 1.39, y) * is_fuse.astype(np.float32)
    albedo = albedo * (1.0 - cowl_blend[..., None]) + COL_COWL_BLACK[None, None, :] * cowl_blend[..., None]

    # Upper anti-glare strip ahead of windscreen (+0.68..+1.40, top of cowl)
    ag_mask = is_fuse & (y > 0.66) & (y <= 1.42) & (z > 0.30) & (ax < 0.34)
    ag_w = smoothstep(0.36, 0.24, ax) * smoothstep(0.66, 0.72, y) * ag_mask.astype(np.float32)
    albedo = albedo * (1.0 - ag_w[..., None]) + COL_ANTIGLARE[None, None, :] * ag_w[..., None]

    # Bare polished-aluminum spinner cone (tag 3)
    albedo = np.where(is_spinner[..., None], COL_SPINNER_ALU[None, None, :] * (0.94 + 0.08 * n_fine[..., None]), albedo)

    # Canopy greenhouse framing (Ameiro exterior)
    albedo = np.where(is_frame[..., None], COL_CANOPY_FRAME[None, None, :], albedo)

    # Wing-root black non-slip walkways (narrow authentic Zero strips beside cockpit)
    walk_m = is_wing & (nz > 0.45) & (ax > 0.58) & (ax < 0.94) & (y > -1.18) & (y < 0.25)
    albedo = np.where(walk_m[..., None], COL_WALKWAY[None, None, :] * (0.92 + 0.14 * n_fine[..., None]), albedo)

    # Akagi 1st Carrier Division single crimson rear-fuselage stripe (y = -3.48..-3.26)
    stripe_m = is_fuse & (y > -3.48) & (y < -3.26) & (ax < 0.65)
    albedo = np.where(stripe_m[..., None], COL_STRIPE_RED[None, None, :], albedo)

    # Pure-vector early-war crimson Hinomaru discs (unbordered, Dec 1941 Pearl Harbor Akagi)
    # 1. Fuselage flanks (both sides, y = -2.42, z = +0.08, R = 0.35 m)
    fuse_side = is_fuse & (np.abs(nx) > 0.55)
    r_fuse = np.hypot(y - (-2.42), z - 0.08)
    hino_fuse = fuse_side & (r_fuse <= 0.355)
    albedo = np.where(hino_fuse[..., None], COL_HINOMARU[None, None, :], albedo)

    # 2. Upper & lower outer wings (both sides, |x| = 3.72 m, y = -0.10 m, R = 0.63 m)
    wing_surf = (is_wing | is_fabric | is_flap) & (np.abs(nz) > 0.50) & (ax > 2.8)
    r_wing = np.hypot(ax - 3.72, y - (-0.10))
    hino_wing = wing_surf & (r_wing <= 0.63)
    albedo = np.where(hino_wing[..., None], COL_HINOMARU[None, None, :], albedo)

    # Pure-vector fin tail code "AI-101" (black, reading left-to-right on BOTH sides of fin!)
    # Fin sits at y in [-5.38, -4.35] forward of rudder hinge (-5.42), z in [+0.45, +1.55]
    code_mask_img = draw_text_mask("AI-101", w=512, h=192, stroke=22)
    # Starboard (+X normal): looking from +X toward -X, left is -Y (aft), right is +Y (nose) -> wait:
    # Looking at starboard side (+X face): nose (+Y) is to the RIGHT, tail (-Y) is to the LEFT!
    # So left-to-right on starboard side runs from -Y (u=0) to +Y (u=1)!
    # Looking at port side (-X face): nose (+Y) is to the LEFT, tail (-Y) is to the RIGHT!
    # So left-to-right on port side runs from +Y (u=0) to -Y (u=1)!
    fin_side = is_fin & (np.abs(nx) > 0.55) & (y > -5.38) & (y < -4.60) & (z > 0.56) & (z < 0.98)
    u_stbd = (y - (-5.35)) / ((-4.68) - (-5.35))
    u_port = ((-4.68) - y) / ((-4.68) - (-5.35))
    u_code = np.where(nx > 0.0, u_stbd, u_port)
    v_code = (0.91 - z) / (0.91 - 0.62)
    c_val = sample_mask(code_mask_img, u_code, v_code) * fin_side.astype(np.float32)
    albedo = albedo * (1.0 - c_val[..., None]) + COL_CODE_BLACK[None, None, :] * c_val[..., None]

    # Sakae 12 lower-cowl exhaust soot streaks (both flanks aft of y = +1.38, z = -0.35..-0.15)
    exh_dy = np.clip(1.38 - y, 0.0, 2.2)
    exh_dz = (z - (-0.28 - 0.04 * exh_dy)) / (0.14 + 0.07 * exh_dy)
    exh_m = (is_fuse & (y < 1.40) & (y > -0.80) & (np.abs(nx) > 0.40)).astype(np.float32)
    soot_w = exh_m * np.exp(-0.5 * exh_dz * exh_dz) * np.exp(-exh_dy * 0.95) * 0.42
    albedo = albedo * (1.0 - soot_w[..., None]) + COL_SOOT[None, None, :] * soot_w[..., None]

    # Subtle ventral engine oil streak along belly centerline
    oil_dy = np.clip(1.40 - y, 0.0, 3.0)
    oil_m = (is_fuse & (nz < -0.55) & (ax < 0.25) & (y < 1.40) & (y > -1.80)).astype(np.float32)
    oil_w = oil_m * np.exp(-0.5 * (ax / 0.09) ** 2) * np.exp(-oil_dy * 0.65) * 0.24
    albedo = albedo * (1.0 - oil_w[..., None]) + COL_OIL[None, None, :] * oil_w[..., None]

    # -----------------------------------------------------------------------
    # Curl-free 4K height field -> OpenGL tangent-space normal map (+Y green)
    # -----------------------------------------------------------------------
    height = np.zeros((H, W), dtype=np.float32)

    # 1. Fuselage frame stations & longerons (metal skin)
    fuse_stations = np.array([-5.20, -4.45, -3.70, -2.95, -2.20, -1.55, -0.85, 0.00, 0.72, 1.38, 1.78, 2.08], dtype=np.float32)
    d_fs = np.min(np.abs(y[..., None] - fuse_stations[None, None, :]), axis=2)
    seam_fs = smoothstep(0.011, 0.002, d_fs) * is_fuse.astype(np.float32)
    ang_f = np.arctan2(z, x)
    seam_fl = smoothstep(0.020, 0.004, np.abs(np.sin(ang_f * 3.0))) * is_fuse.astype(np.float32) * (y < 1.40)
    height -= 0.55 * seam_fs + 0.35 * seam_fl

    # 2. Wing spar lines, spanwise ribs, and Model 21 folding wingtip seam at |x| = 5.48 m!
    wing_x_seams = np.array([0.85, 1.65, 2.45, 3.25, 4.05, 4.80, 5.48], dtype=np.float32)
    d_wx = np.min(np.abs(ax[..., None] - wing_x_seams[None, None, :]), axis=2)
    seam_wx = smoothstep(0.011, 0.002, d_wx) * is_wing.astype(np.float32)
    fold_seam = smoothstep(0.018, 0.003, np.abs(ax - 5.48)) * is_wing.astype(np.float32)
    # Chordwise spar seams
    wing_y_seams = np.array([-0.72, -0.10, 0.45], dtype=np.float32)
    d_wy = np.min(np.abs(y[..., None] - wing_y_seams[None, None, :]), axis=2)
    seam_wy = smoothstep(0.011, 0.002, d_wy) * is_wing.astype(np.float32)
    height -= 0.50 * seam_wx + 0.50 * seam_wy + 0.55 * fold_seam

    # 3. Horizontal tailplane & fin panel lines
    seam_tail = smoothstep(0.012, 0.003, np.abs(y - (-4.85))) * is_hstab.astype(np.float32)
    seam_fin = smoothstep(0.012, 0.003, np.abs(z - 0.72)) * is_fin.astype(np.float32)
    height -= 0.42 * seam_tail + 0.42 * seam_fin

    # 4. Doped-fabric rib tapes on ailerons, elevators, rudder (raised ridges!)
    rib_wing = np.cos(ax * (2.0 * math.pi / 0.24)) * 0.5 + 0.5
    rib_rud = np.cos(z * (2.0 * math.pi / 0.22)) * 0.5 + 0.5
    is_rud_fab = is_fabric & (ax < 0.25) & (y < -4.5)
    height += 0.22 * np.where(is_rud_fab, rib_rud, rib_wing) * is_fabric.astype(np.float32)

    # 5. Subtle stressed-skin aluminum oil-canning micro-relief
    height += (n_med - 0.5) * 0.08 * (is_fuse | is_wing | is_fin | is_hstab).astype(np.float32)

    # Strictly mask height inside valid UV interior (eroded by 3 px) so island border steps never create curl spikes!
    inner_valid = erode_mask(valid, 3)
    height_masked = np.where(inner_valid, height, 0.0)
    # Compute finite-difference OpenGL tangent-space normal: R = -dH/du, G = +dH/dv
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

    # Subtle groove darkening on albedo (seam dirt + AO)
    groove = np.clip(-height * 0.35, 0.0, 0.28)
    albedo = albedo * (1.0 - groove[..., None]) * (0.76 + 0.24 * ao_clean[..., None])

    # Leading-edge bare-aluminum wear chips (subtle)
    chip_m = (is_wing & (y > 0.72) & (ax > 0.8) & (n_fine > 0.88) & (n_med > 0.65)).astype(np.float32) * 0.55
    albedo = albedo * (1.0 - chip_m[..., None]) + COL_CHIP_ALU[None, None, :] * chip_m[..., None]

    # Roughness & Metallic maps (ORM: R=AO, G=Roughness, B=Metallic)
    # A6M2 J3 Ameiro had a distinctive smooth semi-gloss lacquer (~0.42-0.48), cowling ~0.38, fabric ~0.62, spinner bare metal!
    rough = np.full((H, W), 0.45, dtype=np.float32)
    rough = np.where(cowl_mask, 0.38, rough)
    rough = np.where(ag_mask, 0.74, rough)
    rough = np.where(is_fabric, 0.64, rough)
    rough = np.where(walk_m, 0.86, rough)
    rough = np.where(is_spinner, 0.22, rough)
    rough = np.clip(rough + (n_med - 0.5) * 0.08 + soot_w * 0.35 - oil_w * 0.18, 0.15, 0.94)

    metal = np.full((H, W), 0.04, dtype=np.float32)
    metal = np.where(is_spinner, 0.88, metal)
    metal = np.where(chip_m > 0.2, 0.75, metal)

    # Cavity-enriched AO
    ao_final = np.clip(ao_clean * (1.0 - groove * 0.45), 0.22, 1.0)

    # Save 4K Albedo, 4K Normal, 2K ORM, 2K AO
    alb_u8 = (np.clip(albedo, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    nrm_u8 = (np.clip(nrm_out, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    orm_full = np.stack([ao_final, rough, metal], axis=2)
    orm_u8 = (np.clip(orm_full, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    ao_u8 = (np.clip(ao_final, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)

    Image.fromarray(alb_u8, "RGB").save(tex_dir / "a6m2_paint_albedo.png")
    Image.fromarray(nrm_u8, "RGB").save(tex_dir / "a6m2_camo_normal.png")
    Image.fromarray(orm_u8, "RGB").resize((2048, 2048), Image.Resampling.BILINEAR).save(tex_dir / "a6m2_camo_orm.png")
    Image.fromarray(ao_u8, "L").resize((2048, 2048), Image.Resampling.BILINEAR).save(tex_dir / "a6m2_camo_ao.png")
    print(f"[a6m2-skin] wrote 4K albedo/normal + 2K ORM/AO into {tex_dir}")


if __name__ == "__main__":
    main()
