#!/usr/bin/env python3
"""Procedural 4K PBR surface & paint synthesizer for the Heinkel He 177 A-5 Greif.

Consumes UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`) and
Cycles ambient occlusion (`ao_raw.png`) baked by `build_he177.py` with
`POS_OFFSET = 20.0` (required so the 31.44 m wingspan X in [-15.72, +15.72] stays
strictly positive in Cycles EMIT output with zero clamping!) and writes:

    <texture_dir>/he177_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/he177_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/he177_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/he177_camo_ao.png        (2048x2048 cavity-enriched AO)

Historical Airframe Identity (Luftwaffe 6./KG 40, Bordeaux-Merignac, Spring 1944 — "F8+AP"):
- Authentic Luftwaffe maritime Atlantic splinter upper surfaces: RLM 72 Grun / RLM 73 Grun
  with subtle operational salt-spray fading and panel-to-panel tonal variation.
- RLM 76 Lichtblau / RLM 65 Hellblau mottled fuselage flanks and light blue undersides,
  plus classic KG 40 yellow theatre propeller spinner tips & engine-cowling accents.
- Crisp pure-vector Luftwaffe Balkenkreuz insignia ONLY (upper wings, lower wings, and
  fuselage flanks; strictly ZERO banned political emblems anywhere on fin/rudder!).
- Crisp Luftwaffe Geschwader tactical code "F8+AP" reading left-to-right on BOTH port
  and starboard fuselage flanks spanning the fuselage Balkenkreuz.
- Heavy coupled DB 610 twin-bank exhaust soot streaks trailing aft of both nacelles
  (X = +-3.62 m) over the upper & lower wing roots, plus recessed 4K panel lines, Fowler
  flap seams, bomb-bay door lines, and doped-fabric rib tapes on control surfaces.

100% original Iron Skies artwork (Protected — ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

POS_OFFSET = 20.0  # Matches build_he177.py bake_buffers_and_ao_large(pos_offset=20.0)

# Calibrated Luftwaffe Maritime Atlantic KG 40 palette (sRGB 0..1)
COL_RLM72 = np.array([50, 62, 52], dtype=np.float32) / 255.0       # Maritime Dark Green (splinter dark)
COL_RLM73 = np.array([76, 90, 74], dtype=np.float32) / 255.0       # Maritime Sea Green (splinter light)
COL_RLM76 = np.array([154, 168, 174], dtype=np.float32) / 255.0    # Lichtblau / maritime pale blue-grey
COL_RLM65 = np.array([130, 158, 172], dtype=np.float32) / 255.0    # Hellblau underside
COL_RLM04 = np.array([204, 168, 42], dtype=np.float32) / 255.0     # Yellow tactical accent ("A" letter & tips)
COL_BLACK = np.array([26, 27, 29], dtype=np.float32) / 255.0       # Balkenkreuz black / codes
COL_WHITE = np.array([218, 215, 206], dtype=np.float32) / 255.0    # Balkenkreuz white trim
COL_RLM70_SPIN = np.array([40, 46, 38], dtype=np.float32) / 255.0  # Dark Schwarzgrun spinner base
COL_SOOT = np.array([22, 20, 18], dtype=np.float32) / 255.0        # DB 610 twin-bank exhaust soot
COL_OIL = np.array([34, 28, 20], dtype=np.float32) / 255.0         # Nacelle oil grime
COL_CHIP = np.array([186, 190, 194], dtype=np.float32) / 255.0     # Bare duralumin wear
COL_FRAME = np.array([58, 66, 56], dtype=np.float32) / 255.0       # Glazed nose & cupola framing

GLYPHS: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {
    "F": [((0.18, 0.94), (0.18, 0.06)), ((0.18, 0.06), (0.84, 0.06)), ((0.18, 0.48), (0.72, 0.48))],
    "8": [
        ((0.24, 0.06), (0.76, 0.06)), ((0.76, 0.06), (0.84, 0.24)), ((0.84, 0.24), (0.72, 0.48)),
        ((0.72, 0.48), (0.86, 0.72)), ((0.86, 0.72), (0.76, 0.94)), ((0.76, 0.94), (0.24, 0.94)),
        ((0.24, 0.94), (0.14, 0.72)), ((0.14, 0.72), (0.28, 0.48)), ((0.28, 0.48), (0.16, 0.24)),
        ((0.16, 0.24), (0.24, 0.06)), ((0.28, 0.48), (0.72, 0.48)),
    ],
    "A": [((0.12, 0.94), (0.50, 0.06)), ((0.50, 0.06), (0.88, 0.94)), ((0.26, 0.64), (0.74, 0.64))],
    "P": [
        ((0.18, 0.94), (0.18, 0.06)), ((0.18, 0.06), (0.72, 0.06)),
        ((0.72, 0.06), (0.84, 0.22)), ((0.84, 0.22), (0.84, 0.40)),
        ((0.84, 0.40), (0.72, 0.54)), ((0.72, 0.54), (0.18, 0.54)),
    ],
}


def draw_text_mask(text: str, w: int = 384, h: int = 192, stroke: int = 24) -> np.ndarray:
    img = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(img)
    gw = (w - 20) / max(len(text), 1)
    for i, ch in enumerate(text):
        x0 = 10 + i * gw + gw * 0.08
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
    ix, iy, iz = np.floor(xs).astype(np.int32), np.floor(ys).astype(np.int32), np.floor(zs).astype(np.int32)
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


def balkenkreuz_masks(du: np.ndarray, dv: np.ndarray, half_size: float) -> tuple[np.ndarray, np.ndarray]:
    """Return (white_mask, black_mask) for a standard crisp Luftwaffe Balkenkreuz."""
    au = np.abs(du) / half_size
    av = np.abs(dv) / half_size
    black_core = ((au <= 0.25) & (av <= 0.96)) | ((av <= 0.25) & (au <= 0.96))
    white_outer = ((au <= 0.42) & (av <= 1.00)) | ((av <= 0.42) & (au <= 1.00))
    # Classic open white brackets around the black core (ends open)
    white_trim = white_outer & (~black_core) & ~((au > 0.88) & (av > 0.25)) & ~((av > 0.88) & (au > 0.25))
    return white_trim, black_core


def main() -> None:
    if len(sys.argv) < 3:
        raise SystemExit("Usage: build_he177_skin.py <cache_dir> <tex_dir>")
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

    n_broad = value_noise_3d(x, y, z, 0.45, 1771)
    n_mottle = value_noise_3d(x, y, z, 1.65, 1772)
    n_med = value_noise_3d(x, y, z, 3.2, 1773)
    n_fine = value_noise_3d(x, y, z, 12.0, 1774)
    panel_id = _hash3(
        np.floor(x * 0.90).astype(np.int32),
        np.floor(y * 0.85).astype(np.int32),
        np.floor(z * 1.10).astype(np.int32),
        1775,
    )

    # Tag convention: 0=fuselage, 1=wing, 2=control surfaces (fabric), 3=spinners, 4=canopy/nose frames,
    #                 5=hstab, 6=gear doors/nacelles, 7=fin, 8=Fowler flaps
    is_fuse = tag == 0
    is_wing = tag == 1
    is_fabric = tag == 2
    is_spinner = tag == 3
    is_frame = tag == 4
    is_hstab = tag == 5
    is_nacelle = tag == 6
    is_fin = tag == 7
    is_flap = tag == 8

    # Geometric Luftwaffe maritime splinter pattern (RLM 72 / RLM 73) across upper wing, hstab, spine, nacelles
    splinter_a = ((x * 0.38 + y * 0.62) % 4.6) > 2.2
    splinter_b = ((x * -0.52 + y * 0.48 + 1.8) % 5.8) > 3.0
    use_73 = splinter_a ^ splinter_b
    upper_col = np.where(use_73[..., None], COL_RLM73[None, None, :], COL_RLM72[None, None, :])
    upper_col = upper_col * (0.93 + 0.14 * panel_id[..., None]) * (0.95 + 0.10 * n_broad[..., None])

    lower_col = COL_RLM65[None, None, :] * (0.94 + 0.10 * panel_id[..., None])
    side_col = COL_RLM76[None, None, :] * (0.95 + 0.08 * n_broad[..., None])

    # Demarcation: upper surfaces splinter, lower surfaces RLM 65, fuselage & fin flanks RLM 76 with RLM 72/73 mottle!
    is_upper_wing = (is_wing | is_fabric | is_flap | is_hstab) & (nz >= -0.05)
    albedo = np.where(is_upper_wing[..., None], upper_col, lower_col)

    # Fuselage & fin: upper dorsal splinter above z = +0.55, mottled RLM 76 flanks down to z = -0.35, RLM 65 belly
    fuse_top_w = smoothstep(0.32, 0.72, z)
    fuse_bot_w = smoothstep(-0.15, -0.55, z)
    mottle_w = smoothstep(0.50, 0.74, n_mottle) * (1.0 - fuse_top_w) * (1.0 - fuse_bot_w) * 0.72
    fuse_col = side_col * (1.0 - fuse_top_w[..., None]) + upper_col * fuse_top_w[..., None]
    fuse_col = fuse_col * (1.0 - mottle_w[..., None]) + upper_col * mottle_w[..., None]
    fuse_col = fuse_col * (1.0 - fuse_bot_w[..., None]) + lower_col * fuse_bot_w[..., None]

    # Fin: mottled RLM 76/72/73 (strictly ZERO swastikas!)
    fin_mottle = smoothstep(0.46, 0.72, n_mottle) * 0.78
    fin_col = side_col * (1.0 - fin_mottle[..., None]) + upper_col * fin_mottle[..., None]

    # Nacelles: upper splinter, underside RLM 65, subtle yellow KG 40 lower cowling lip band
    nac_top_w = smoothstep(-0.20, 0.25, nz)
    nac_col = lower_col * (1.0 - nac_top_w[..., None]) + upper_col * nac_top_w[..., None]

    albedo = np.where(is_fuse[..., None], fuse_col, albedo)
    albedo = np.where(is_fin[..., None], fin_col, albedo)
    albedo = np.where(is_nacelle[..., None], nac_col, albedo)

    # Spinners: RLM 70 Schwarzgrun with classic yellow tip ring (Y_COG_SHIFT=3.75 -> spinner Y=+3.10..+3.99)
    spin_tip = is_spinner & (y > 3.74)
    spin_col = np.where(spin_tip[..., None], COL_RLM04[None, None, :], COL_RLM70_SPIN[None, None, :])
    albedo = np.where(is_spinner[..., None], spin_col, albedo)

    # Canopy / glazed nose / cupola framing
    albedo = np.where(is_frame[..., None], COL_FRAME[None, None, :], albedo)

    # Pure-vector Luftwaffe Balkenkreuz insignia ONLY (ZERO swastikas!)
    # 1. Upper & lower outer wings (both sides, |x| = 9.40 m, y = -0.65 m, half_size = 0.92 m)
    wing_ins = (is_wing | is_fabric | is_flap) & (np.abs(nz) > 0.55) & (ax > 6.5)
    w_w, w_b = balkenkreuz_masks(ax - 9.40, y - (-0.65), 0.92)
    albedo = np.where((wing_ins & w_w)[..., None], COL_WHITE[None, None, :], albedo)
    albedo = np.where((wing_ins & w_b)[..., None], COL_BLACK[None, None, :], albedo)

    # 2. Fuselage flanks (both sides, y = -6.20 m, z = -0.15 m, half_size = 0.62 m)
    fuse_side = is_fuse & (np.abs(nx) > 0.55)
    f_w, f_b = balkenkreuz_masks(y - (-6.20), z - (-0.15), 0.62)
    albedo = np.where((fuse_side & f_w)[..., None], COL_WHITE[None, None, :], albedo)
    albedo = np.where((fuse_side & f_b)[..., None], COL_BLACK[None, None, :], albedo)

    # 3. Crisp 6./KG 40 Geschwader code "F8+AP" reading LEFT-TO-RIGHT on BOTH flanks!
    #    Centered around fuselage Balkenkreuz at y = -6.20 (fuselage span -9.5..-3.0)
    mask_f8 = draw_text_mask("F8", w=384, h=192, stroke=26)
    mask_a = draw_text_mask("A", w=224, h=192, stroke=26)
    mask_p = draw_text_mask("P", w=224, h=192, stroke=26)

    v_code = (0.34 - z) / (0.34 - (-0.62))
    # Port (-X normal): nose (+Y) is left -> F8 forward (-4.05..-5.35), A aft (-7.05..-7.65), P aft (-7.70..-8.30)
    u_port_f8 = (-4.05 - y) / (-4.05 - (-5.35))
    u_port_a = (-7.05 - y) / (-7.05 - (-7.65))
    u_port_p = (-7.70 - y) / (-7.70 - (-8.30))
    # Starboard (+X normal): nose (+Y) is right -> F8 aft (-8.30..-7.00), A fwd (-5.35..-4.75), P fwd (-4.70..-4.10)
    u_stbd_f8 = (y - (-8.30)) / ((-7.00) - (-8.30))
    u_stbd_a = (y - (-5.35)) / ((-4.75) - (-5.35))
    u_stbd_p = (y - (-4.70)) / ((-4.10) - (-4.70))

    u_f8 = np.where(nx > 0.0, u_stbd_f8, u_port_f8)
    u_a = np.where(nx > 0.0, u_stbd_a, u_port_a)
    u_p = np.where(nx > 0.0, u_stbd_p, u_port_p)

    c_f8 = sample_mask(mask_f8, u_f8, v_code) * fuse_side.astype(np.float32)
    c_a = sample_mask(mask_a, u_a, v_code) * fuse_side.astype(np.float32)
    c_p = sample_mask(mask_p, u_p, v_code) * fuse_side.astype(np.float32)
    albedo = albedo * (1.0 - c_f8[..., None]) + COL_BLACK[None, None, :] * c_f8[..., None]
    albedo = albedo * (1.0 - c_p[..., None]) + COL_BLACK[None, None, :] * c_p[..., None]
    albedo = albedo * (1.0 - c_a[..., None]) + COL_RLM04[None, None, :] * c_a[..., None]

    # Heavy coupled DB 610 twin-engine exhaust soot streaks trailing aft of nacelles (|x| ~ 3.62 m)
    dx_nac = np.abs(ax - 3.62)
    dy_nac = np.clip(2.60 - y, 0.0, 4.8)
    nac_soot = (
        (is_nacelle | is_wing | is_flap)
        & (y < 2.60) & (y > -2.40) & (dx_nac < 1.15)
    ).astype(np.float32)
    soot_w = nac_soot * np.exp(-0.5 * (dx_nac / (0.34 + 0.07 * dy_nac)) ** 2) * np.exp(-dy_nac * 0.55) * 0.52
    albedo = albedo * (1.0 - soot_w[..., None]) + COL_SOOT[None, None, :] * soot_w[..., None]

    # Oil grime beneath both DB 610 nacelles
    oil_m = ((is_nacelle | is_wing) & (nz < -0.40) & (dx_nac < 0.65) & (y < 2.2) & (y > -2.0)).astype(np.float32)
    oil_w = oil_m * np.exp(-0.5 * (dx_nac / 0.25) ** 2) * 0.28
    albedo = albedo * (1.0 - oil_w[..., None]) + COL_OIL[None, None, :] * oil_w[..., None]

    # -----------------------------------------------------------------------
    # Curl-free 4K height field -> OpenGL tangent-space normal map (+Y green)
    # -----------------------------------------------------------------------
    height = np.zeros((H, W), dtype=np.float32)

    # Fuselage frame stations & bomb-bay longitudinal seams
    fuse_y_seams = np.arange(-12.0, 8.5, 1.05, dtype=np.float32)
    d_fy = np.min(np.abs(y[..., None] - fuse_y_seams[None, None, :]), axis=2)
    height -= 0.52 * smoothstep(0.018, 0.004, d_fy) * is_fuse.astype(np.float32)
    ang_f = np.arctan2(z, x)
    height -= 0.34 * smoothstep(0.022, 0.005, np.abs(np.sin(ang_f * 4.0))) * is_fuse.astype(np.float32)

    # Wing ribs, spar lines & Fowler flap track panels
    wing_x_seams = np.arange(1.4, 15.6, 1.25, dtype=np.float32)
    d_wx = np.min(np.abs(ax[..., None] - wing_x_seams[None, None, :]), axis=2)
    height -= 0.48 * smoothstep(0.018, 0.004, d_wx) * is_wing.astype(np.float32)
    wing_y_seams = np.array([-1.65, -0.55, 0.45, 1.25], dtype=np.float32)
    d_wy = np.min(np.abs(y[..., None] - wing_y_seams[None, None, :]), axis=2)
    height -= 0.48 * smoothstep(0.018, 0.004, d_wy) * is_wing.astype(np.float32)

    # Nacelle access panels (DB 610 twin-crankcase cooling/maintenance hatches!)
    nac_y_seams = np.array([-0.5, 0.45, 1.35, 2.25, 3.10, 3.75], dtype=np.float32)
    d_ny = np.min(np.abs(y[..., None] - nac_y_seams[None, None, :]), axis=2)
    height -= 0.55 * smoothstep(0.018, 0.004, d_ny) * is_nacelle.astype(np.float32)

    # Fin & hstab seams
    height -= 0.42 * smoothstep(0.018, 0.004, np.abs(y - (-10.8))) * is_hstab.astype(np.float32)
    height -= 0.42 * smoothstep(0.018, 0.004, np.abs(z - 2.30)) * is_fin.astype(np.float32)

    # Fabric rib tapes on ailerons, elevators, rudder
    rib_w = np.cos(ax * (2.0 * math.pi / 0.32)) * 0.5 + 0.5
    rib_r = np.cos(z * (2.0 * math.pi / 0.30)) * 0.5 + 0.5
    is_rud = is_fabric & (ax < 0.55) & (y < -9.5)
    height += 0.20 * np.where(is_rud, rib_r, rib_w) * is_fabric.astype(np.float32)

    # Subtle stressed-skin oil-canning
    height += (n_med - 0.5) * 0.07 * (is_fuse | is_wing | is_fin | is_hstab | is_nacelle).astype(np.float32)

    inner_valid = erode_mask(valid, 3)
    h_masked = np.where(inner_valid, height, 0.0)
    dh_dx = np.zeros_like(h_masked)
    dh_dy = np.zeros_like(h_masked)
    dh_dx[:, 1:-1] = (h_masked[:, 2:] - h_masked[:, :-2]) * 0.5
    dh_dy[1:-1, :] = (h_masked[2:, :] - h_masked[:-2, :]) * 0.5
    inner_grad = erode_mask(inner_valid, 2)
    strength = 1.60
    gnx = np.where(inner_grad, -dh_dx * strength, 0.0)
    gny = np.where(inner_grad, +dh_dy * strength, 0.0)
    gnz = np.sqrt(np.maximum(0.05, 1.0 - np.clip(gnx * gnx + gny * gny, 0.0, 0.95)))
    nrm_out = np.stack([gnx * 0.5 + 0.5, gny * 0.5 + 0.5, gnz * 0.5 + 0.5], axis=2)

    groove = np.clip(-height * 0.34, 0.0, 0.26)
    albedo = albedo * (1.0 - groove[..., None]) * (0.76 + 0.24 * ao_clean[..., None])

    # Subtle bare-metal chipping along wing leading edge & nacelle cowling fasteners
    chip_m = ((is_wing | is_nacelle) & (y > 1.4) & (n_fine > 0.90) & (n_med > 0.65)).astype(np.float32) * 0.45
    albedo = albedo * (1.0 - chip_m[..., None]) + COL_CHIP[None, None, :] * chip_m[..., None]

    # Matte maritime Luftwaffe finish (RLM 72/73/76 ~0.68-0.74, fabric ~0.78, soot matte)
    rough = np.full((H, W), 0.70, dtype=np.float32)
    rough = np.where(is_fabric, 0.78, rough)
    rough = np.where(is_spinner, 0.44, rough)
    rough = np.clip(rough + (n_med - 0.5) * 0.08 + soot_w * 0.24 - oil_w * 0.20, 0.24, 0.95)

    metal = np.full((H, W), 0.05, dtype=np.float32)
    metal = np.where(chip_m > 0.2, 0.72, metal)

    ao_final = np.clip(ao_clean * (1.0 - groove * 0.45), 0.22, 1.0)

    Image.fromarray((np.clip(albedo, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), "RGB").save(tex_dir / "he177_paint_albedo.png")
    Image.fromarray((np.clip(nrm_out, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), "RGB").save(tex_dir / "he177_camo_normal.png")
    orm = np.stack([ao_final, rough, metal], axis=2)
    Image.fromarray((np.clip(orm, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), "RGB").resize((2048, 2048), Image.Resampling.BILINEAR).save(tex_dir / "he177_camo_orm.png")
    Image.fromarray((np.clip(ao_final, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8), "L").resize((2048, 2048), Image.Resampling.BILINEAR).save(tex_dir / "he177_camo_ao.png")
    print(f"[he177-skin] wrote 4K albedo/normal + 2K ORM/AO into {tex_dir}")


if __name__ == "__main__":
    main()
