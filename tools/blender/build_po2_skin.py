#!/usr/bin/env python3
"""4K photoreal PBR surface & paint synthesizer for the Polikarpov Po-2 (U-2VS "Night Witches").

100% original Iron Skies procedural textures (Protected ADR-0015; zero external image inputs).

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`po2_camo_ao.png`) baked by `build_po2.py` and writes:

    <texture_dir>/po2_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/po2_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/po2_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/po2_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity:
    Polikarpov Po-2 (U-2VS), 46th Guards Night Bomber Aviation Regiment ("Night Witches"),
    Eastern Front 1943-44, white tactical number "18" readable left-to-right on BOTH flanks.
    - Authentic 1943-44 VVS night-bomber camouflage: AMT-4 Camouflage Green & AMT-6 Matte
      Black wavy diagonal bands over AMT-7 Light Blue undersides.
    - Pronounced doped-linen (`perkal`) wing/tailplane/control-surface rib-tape scalloping
      and aft-fuselage longeron stringer relief vs smooth birch-plywood (`shpon`) forward
      fuselage and aluminum forward firewall/engine bay panels.
    - Authentic 1943-45 outlined Soviet Red Stars (red + white border + thin outer red
      pinstripe) on upper wings, lower wing undersides, both rear fuselage flanks, and
      vertical rudder/fin.
    - Bold white VVS stencil tactical number "18" with subtle shadow border ahead of the
      fuselage star, readable left-to-right on BOTH port and starboard flanks.
    - Exposed Shvetsov M-11D oil/exhaust streaking along lower forward fuselage flanks,
      cockpit boot scuffing, and Eastern Front muddy-airfield splatter on belly/lower wing roots.

Usage:
    python3 tools/blender/build_po2_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated 1943-44 VVS Night Bomber palette (AMT-4 / AMT-6 / AMT-7)
# ---------------------------------------------------------------------------

COL_AMT4_GREEN = np.array([62, 82, 48], dtype=np.float32) / 255.0
COL_AMT4_FADE = np.array([76, 94, 60], dtype=np.float32) / 255.0
COL_AMT6_BLACK = np.array([30, 32, 34], dtype=np.float32) / 255.0
COL_AMT6_FADE = np.array([44, 46, 48], dtype=np.float32) / 255.0
COL_AMT7_BLUE = np.array([124, 158, 176], dtype=np.float32) / 255.0
COL_AMT7_SHADE = np.array([106, 138, 156], dtype=np.float32) / 255.0

COL_VVS_RED = np.array([182, 34, 32], dtype=np.float32) / 255.0
COL_VVS_WHITE = np.array([228, 224, 212], dtype=np.float32) / 255.0
COL_NUM_OUTLINE = np.array([22, 24, 24], dtype=np.float32) / 255.0
COL_PLYWOOD_WEAR = np.array([132, 102, 68], dtype=np.float32) / 255.0
COL_ALUM_CHIP = np.array([168, 174, 178], dtype=np.float32) / 255.0
COL_SOOT = np.array([18, 17, 15], dtype=np.float32) / 255.0
COL_OIL = np.array([26, 22, 16], dtype=np.float32) / 255.0
COL_MUD = np.array([90, 76, 56], dtype=np.float32) / 255.0
COL_WALKWAY = np.array([38, 40, 36], dtype=np.float32) / 255.0


# ---------------------------------------------------------------------------
# Fast deterministic 3D value noise & analytical marking helpers
# ---------------------------------------------------------------------------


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
    xs = x * scale
    ys = y * scale
    zs = z * scale
    ix = np.floor(xs).astype(np.int32)
    iy = np.floor(ys).astype(np.int32)
    iz = np.floor(zs).astype(np.int32)
    fx = xs - ix
    fy = ys - iy
    fz = zs - iz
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
    c0 = c00 + uy * (c10 - c00)
    c1 = c01 + uy * (c11 - c01)
    return c0 + uz * (c1 - c0)


def smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / (e1 - e0 + 1e-8), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def star_sdf(dx: np.ndarray, dy: np.ndarray, r_outer: float) -> np.ndarray:
    """Signed normalized distance to an upright 5-point Soviet star (+dy points to top tip)."""
    r = np.hypot(dx, dy)
    theta = np.arctan2(dx, dy)
    sector = math.tau / 5.0
    a = np.abs(((theta + 0.5 * sector) % sector) - 0.5 * sector)
    r_inner = 0.381966 * r_outer
    half_sec = math.pi / 5.0
    x1, y1 = 0.0, r_outer
    x2, y2 = r_inner * math.sin(half_sec), r_inner * math.cos(half_sec)
    ex, ey = x2 - x1, y2 - y1
    elen = math.hypot(ex, ey)
    nx_e, ny_e = ey / elen, -ex / elen
    if nx_e * x1 + ny_e * y1 < 0.0:
        nx_e, ny_e = -nx_e, -ny_e
    px = r * np.sin(a)
    py = r * np.cos(a)
    d0 = nx_e * x1 + ny_e * y1
    return (px * nx_e + py * ny_e) / max(d0, 1e-6)


def paint_vvs_star(
    albedo: np.ndarray,
    mark_mask: np.ndarray,
    surface_mask: np.ndarray,
    dx: np.ndarray,
    dy: np.ndarray,
    r_outer: float,
    grain: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    """Composite an anti-aliased 1943-45 VVS outlined Red Star (red + white + thin red trim)."""
    sd = star_sdf(dx, dy, r_outer)
    aa = 0.012
    outer_w = np.where(surface_mask, 1.0 - smoothstep(1.055 - aa, 1.055 + aa, sd), 0.0)
    white_w = np.where(surface_mask, 1.0 - smoothstep(0.995 - aa, 0.995 + aa, sd), 0.0)
    inner_w = np.where(surface_mask, 1.0 - smoothstep(0.855 - aa, 0.855 + aa, sd), 0.0)

    red_col = COL_VVS_RED[None, None, :] * grain
    wht_col = COL_VVS_WHITE[None, None, :] * grain

    out = albedo * (1.0 - outer_w[:, :, None]) + red_col * outer_w[:, :, None]
    out = out * (1.0 - white_w[:, :, None]) + wht_col * white_w[:, :, None]
    out = out * (1.0 - inner_w[:, :, None]) + red_col * inner_w[:, :, None]
    return out, np.maximum(mark_mask, outer_w)


# Pure-vector bold Soviet VVS stencil/block strokes for tactical number "18"
DIGIT_STROKES: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {
    "1": [
        ((0.54, 0.08), (0.54, 0.92)),
        ((0.54, 0.08), (0.24, 0.28)),
        ((0.26, 0.92), (0.80, 0.92)),
    ],
    "8": [
        ((0.26, 0.08), (0.74, 0.08)),
        ((0.74, 0.08), (0.86, 0.20)),
        ((0.86, 0.20), (0.86, 0.38)),
        ((0.86, 0.38), (0.72, 0.48)),
        ((0.28, 0.48), (0.72, 0.48)),
        ((0.28, 0.48), (0.14, 0.38)),
        ((0.14, 0.38), (0.14, 0.20)),
        ((0.14, 0.20), (0.26, 0.08)),
        ((0.28, 0.48), (0.12, 0.60)),
        ((0.12, 0.60), (0.12, 0.80)),
        ((0.12, 0.80), (0.26, 0.92)),
        ((0.26, 0.92), (0.74, 0.92)),
        ((0.74, 0.92), (0.88, 0.80)),
        ((0.88, 0.80), (0.88, 0.60)),
        ((0.88, 0.60), (0.72, 0.48)),
    ],
}


def render_code_masks(text: str, w: int = 512, h: int = 340, stroke: int = 36) -> tuple[np.ndarray, np.ndarray]:
    """Render bold Soviet tactical number fill and subtle dark outline mask."""
    img_out = Image.new("L", (w, h), 0)
    img_fill = Image.new("L", (w, h), 0)
    dr_out = ImageDraw.Draw(img_out)
    dr_fill = ImageDraw.Draw(img_fill)
    pad_x = 28
    pad_y = 28
    gw = (w - 2 * pad_x) / max(len(text), 1)
    gh = h - 2 * pad_y
    for i, ch in enumerate(text):
        x0 = pad_x + i * gw + gw * 0.06
        cw = gw * 0.84
        for (ax, ay), (bx, by) in DIGIT_STROKES.get(ch, []):
            p0 = (x0 + ax * cw, pad_y + ay * gh)
            p1 = (x0 + bx * cw, pad_y + by * gh)
            dr_out.line([p0, p1], fill=255, width=stroke + 14)
            dr_fill.line([p0, p1], fill=255, width=stroke)
            r_o = (stroke + 14) * 0.5
            r_f = stroke * 0.5
            for px, py in (p0, p1):
                dr_out.ellipse([px - r_o, py - r_o, px + r_o, py + r_o], fill=255)
                dr_fill.ellipse([px - r_f, py - r_f, px + r_f, py + r_f], fill=255)
    fill_arr = np.asarray(img_fill.filter(ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    out_arr = np.asarray(img_out.filter(ImageFilter.GaussianBlur(0.9)), dtype=np.float32) / 255.0
    return fill_arr, np.clip(out_arr - fill_arr, 0.0, 1.0)


def sample_2d(mask: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Bilinearly sample 2D mask over u in [0, 1], v in [0, 1] (0 outside bounds)."""
    H, W = mask.shape
    fx = np.clip(u * (W - 1), 0.0, W - 1.001)
    fy = np.clip(v * (H - 1), 0.0, H - 1.001)
    ix = fx.astype(np.int32)
    iy = fy.astype(np.int32)
    dx = fx - ix
    dy = fy - iy
    val = (
        mask[iy, ix] * (1.0 - dx) * (1.0 - dy)
        + mask[iy, ix + 1] * dx * (1.0 - dy)
        + mask[iy + 1, ix] * (1.0 - dx) * dy
        + mask[iy + 1, ix + 1] * dx * dy
    )
    inside = (u >= 0.0) & (u <= 1.0) & (v >= 0.0) & (v <= 1.0)
    return np.where(inside, val, 0.0)


# ---------------------------------------------------------------------------
# Main 4K PBR synthesis
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, texture_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("[po2-skin] Loading 4K geometry buffers & 2K Cycles AO...")
    pos = np.load(cache / "pos.npy") - 10.0
    nrm = np.load(cache / "nrm.npy") * 2.0 - 1.0
    tag_buf = np.load(cache / "tag.npy")

    H, W = pos.shape[:2]
    X = pos[:, :, 0]
    Y = pos[:, :, 1]
    Z = pos[:, :, 2]
    absX = np.abs(X)

    Nx = nrm[:, :, 0]
    Ny = nrm[:, :, 1]
    Nz = nrm[:, :, 2]
    n_len = np.maximum(np.sqrt(Nx * Nx + Ny * Ny + Nz * Nz), 1e-6)
    Nx /= n_len
    Ny /= n_len
    Nz /= n_len

    tag = np.rint(tag_buf[:, :, 0] * 10.0).astype(np.int32)
    valid = tag_buf[:, :, 1] > 0.5
    del pos, nrm, tag_buf

    ao_src = cache / "ao_raw.png"
    if not ao_src.exists():
        ao_src = out / "po2_camo_ao.png"
    if ao_src.exists():
        ao_img = Image.open(ao_src).convert("L").resize((W, H), Image.Resampling.BILINEAR)
        ao_4k = np.asarray(ao_img, dtype=np.float32) / 255.0
    else:
        ao_4k = np.ones((H, W), dtype=np.float32)

    # Part tags encoded by build_po2.py (tag / 10.0 in R):
    # 0 = fuselage (forward plywood + aluminum nose y >= -0.60, aft doped fabric y < -0.60)
    # 1 = upper & lower biplane wings (doped linen over spruce ribs)
    # 2 = horizontal tailplane & elevators (doped linen)
    # 3 = vertical fin & rudder (doped linen)
    # 4 = ailerons upper & lower (doped linen)
    # 5 = interplane/cabane/gear struts (camo painted steel/spruce struts)
    is_fuse = tag == 0
    is_wing = tag == 1
    is_htail = tag == 2
    is_vtail = tag == 3
    is_aileron = tag == 4
    is_strut = tag == 5

    is_upper_wing = (is_wing | is_aileron) & (Z > 0.40)
    is_lower_wing = (is_wing | is_aileron) & (Z <= 0.40)
    is_wing_all = is_wing | is_aileron
    is_fuse_metal = is_fuse & (Y > 1.15)
    is_fuse_ply = is_fuse & (Y >= -0.65) & (Y <= 1.15)
    is_fuse_fabric = is_fuse & (Y < -0.65)
    is_fabric = is_wing_all | is_htail | is_vtail | is_fuse_fabric

    # =========================================================================
    # 1. MULTI-SCALE 3D WORLD-SPACE NOISE
    # =========================================================================
    print("[po2-skin] Generating 3D world-space noise & fabric weave...")
    n_broad = value_noise_3d(X, Y, Z, 0.72, 201)
    n_mid = value_noise_3d(X, Y, Z, 2.8, 202)
    n_fine = value_noise_3d(X, Y, Z, 12.0, 203)
    n_micro = value_noise_3d(X, Y, Z, 44.0, 204)
    n_stream = value_noise_3d(X * 4.2, Y * 0.45, Z * 4.2, 2.4, 205)

    # =========================================================================
    # 2. 1943-44 VVS NIGHT BOMBER CAMO: AMT-4 GREEN / AMT-6 BLACK OVER AMT-7 BLUE
    # =========================================================================
    print("[po2-skin] Painting 46th Guards Night Bomber AMT-4 / AMT-6 / AMT-7 camo...")

    # Organic wavy diagonal night-camouflage bands across wings and fuselage
    warp = 0.58 * (n_broad - 0.5) + 0.24 * (n_mid - 0.5)
    band_wing = np.sin(0.56 * X + 0.85 * Y + 0.32 * Z + warp * 3.1 + 0.45)
    band_fuse = np.sin(0.88 * Y + 0.75 * Z + 0.25 * X + warp * 2.8 - 0.30)
    band_val = np.where(is_fuse | is_vtail, band_fuse, band_wing)
    # Soft hand-sprayed airbrush transition (~6 cm feathering)
    amt6_w = smoothstep(0.06, 0.24, band_val)

    # Struts painted matte dark green/black night finish
    amt6_w = np.where(is_strut, 0.45 + 0.35 * n_broad, amt6_w)

    # Upper vs AMT-7 Light Blue underside demarcation:
    # - Fuselage: clean wavy side demarcation along lower flank (Z ~ -0.34 forward -> -0.26 aft)
    fuse_demarc_z = -0.34 + 0.12 * np.clip((1.6 - Y) / 6.5, 0.0, 1.0) + 0.025 * np.sin(Y * 1.9 + 0.5)
    fuse_upper_m = smoothstep(-0.035, 0.035, Z - fuse_demarc_z) * smoothstep(-0.45, -0.10, Nz)
    # - Wings & tailplane: underside Nz < 0 is AMT-7 Light Blue with crisp leading-edge wrap
    wing_upper_m = smoothstep(-0.10, 0.10, Nz)
    # - Vertical fin/rudder & struts: 100% upper camo
    upper_m = np.where(
        is_vtail | is_strut,
        1.0,
        np.where(is_fuse, fuse_upper_m, wing_upper_m),
    ).astype(np.float32)

    paint_grain = (
        0.965
        + 0.060 * (n_broad - 0.5)
        + 0.040 * (n_mid - 0.5)
        + 0.022 * (n_fine - 0.5)
        + 0.014 * (n_micro - 0.5)
    )
    sun_fade = np.clip(Nz, 0.0, 1.0) * (0.12 + 0.22 * n_broad)

    col_green = (
        COL_AMT4_GREEN[None, None, :] * (1.0 - sun_fade[:, :, None])
        + COL_AMT4_FADE[None, None, :] * sun_fade[:, :, None]
    ) * paint_grain[:, :, None]
    col_black = (
        COL_AMT6_BLACK[None, None, :] * (1.0 - sun_fade[:, :, None])
        + COL_AMT6_FADE[None, None, :] * sun_fade[:, :, None]
    ) * paint_grain[:, :, None]
    upper_col = col_green * (1.0 - amt6_w[:, :, None]) + col_black * amt6_w[:, :, None]

    belly_shade = np.clip(-Nz, 0.0, 1.0) * (0.12 + 0.18 * n_broad)
    col_blue = (
        COL_AMT7_BLUE[None, None, :] * (1.0 - belly_shade[:, :, None])
        + COL_AMT7_SHADE[None, None, :] * belly_shade[:, :, None]
    ) * paint_grain[:, :, None]

    albedo = col_blue * (1.0 - upper_m[:, :, None]) + upper_col * upper_m[:, :, None]
    del col_green, col_black, upper_col, col_blue, sun_fade, belly_shade

    # =========================================================================
    # 3. 46th GUARDS "NIGHT WITCHES" MARKINGS: RED STARS + WHITE "18" L->R BOTH SIDES
    # =========================================================================
    print("[po2-skin] Painting outlined VVS Red Stars & non-mirrored white '18'...")
    mark_grain = 0.94 + 0.09 * (n_mid[:, :, None] - 0.5) + 0.04 * (n_fine[:, :, None] - 0.5)
    marking_mask = np.zeros((H, W), dtype=np.float32)

    # A. Lower wing underside Red Stars (|X| = 3.35 m, Y = -0.52 m, r = 0.48 m, top tip points +Y nose)
    lw_bot = is_lower_wing & (Nz < -0.45) & (absX > 2.60) & (absX < 4.10) & (Y > -1.25) & (Y < 0.20)
    albedo, marking_mask = paint_vvs_star(
        albedo, marking_mask, lw_bot, absX - 3.35, Y - (-0.52), r_outer=0.48, grain=mark_grain
    )

    # B. Upper wing top Red Stars (inboard of upper ailerons: |X| = 2.55 m, Y = +0.25 m, r = 0.44 m)
    uw_top = is_upper_wing & (Nz > 0.45) & (absX > 1.85) & (absX < 3.25) & (Y > -0.45) & (Y < 0.95)
    albedo, marking_mask = paint_vvs_star(
        albedo, marking_mask, uw_top, absX - 2.55, Y - 0.25, r_outer=0.44, grain=mark_grain
    )

    # C. Rear fuselage flank Red Stars (both sides at Y = -2.28 m, Z = -0.02 m, r = 0.34 m)
    fuse_star_m = is_fuse & (np.abs(Nx) > 0.45) & (Y > -2.80) & (Y < -1.76) & (Z > -0.46) & (Z < 0.42)
    albedo, marking_mask = paint_vvs_star(
        albedo, marking_mask, fuse_star_m, Y - (-2.28), Z - (-0.02), r_outer=0.34, grain=mark_grain
    )

    # D. Vertical rudder/fin Red Stars (both sides at Y = -5.22 m, Z = +1.34 m, r = 0.32 m)
    fin_star_m = is_vtail & (np.abs(Nx) > 0.45) & (Y > -5.68) & (Y < -4.76) & (Z > 0.92) & (Z < 1.76)
    albedo, marking_mask = paint_vvs_star(
        albedo, marking_mask, fin_star_m, Y - (-5.22), Z - 1.34, r_outer=0.32, grain=mark_grain
    )

    # E. Non-mirrored white tactical number "18" on BOTH fuselage flanks (Y in [-1.72, -1.22], Z in [-0.24, +0.24])
    # Port flank (X < 0, Nx < 0): nose (+Y) is on LEFT -> u goes +Y -> -Y so "18" reads L->R
    # Starboard flank (X > 0, Nx > 0): tail (-Y) is on LEFT -> u goes -Y -> +Y so "18" reads L->R
    num_fill, num_out = render_code_masks("18", w=512, h=340, stroke=40)
    y_num_lo, y_num_hi = -1.74, -1.24
    z_num_lo, z_num_hi = -0.22, 0.24
    v_num = (z_num_hi - Z) / (z_num_hi - z_num_lo)
    u_port = (y_num_hi - Y) / (y_num_hi - y_num_lo)
    u_stbd = (Y - y_num_lo) / (y_num_hi - y_num_lo)

    port_flank = is_fuse & (X < -0.10) & (Nx < -0.45) & (Y > y_num_lo - 0.05) & (Y < y_num_hi + 0.05)
    stbd_flank = is_fuse & (X > 0.10) & (Nx > 0.45) & (Y > y_num_lo - 0.05) & (Y < y_num_hi + 0.05)

    n_fill_m = np.maximum(
        np.where(port_flank, sample_2d(num_fill, u_port, v_num), 0.0),
        np.where(stbd_flank, sample_2d(num_fill, u_stbd, v_num), 0.0),
    )
    n_out_m = np.maximum(
        np.where(port_flank, sample_2d(num_out, u_port, v_num), 0.0),
        np.where(stbd_flank, sample_2d(num_out, u_stbd, v_num), 0.0),
    ) * 0.65

    albedo = albedo * (1.0 - n_out_m[:, :, None]) + COL_NUM_OUTLINE[None, None, :] * n_out_m[:, :, None]
    albedo = albedo * (1.0 - n_fill_m[:, :, None]) + (COL_VVS_WHITE[None, None, :] * mark_grain) * n_fill_m[:, :, None]
    marking_mask = np.maximum(marking_mask, np.maximum(n_fill_m, n_out_m))

    # Non-skid boot walkways on inner lower-wing roots (crew climbing into tandem cockpits!)
    lw_walk = np.where(
        is_lower_wing & (Nz > 0.55) & (absX > 0.36) & (absX < 0.92) & (Y > -1.20) & (Y < 0.02),
        0.78,
        0.0,
    ).astype(np.float32)
    walk_col = albedo * 0.45 + COL_WALKWAY[None, None, :] * (0.55 + 0.14 * n_fine[:, :, None])
    albedo = albedo * (1.0 - lw_walk[:, :, None]) + walk_col * lw_walk[:, :, None]

    # =========================================================================
    # 4. 4K PHYSICAL RELIEF: PRONOUNCED DOPED-LINEN RIB SCALLOPING & PLYWOOD SEAMS
    # =========================================================================
    print("[po2-skin] Synthesizing 4K doped-linen rib scalloping, stringers & plywood/cowling seams...")
    height = np.zeros((H, W), dtype=np.float32)
    cavity = np.ones((H, W), dtype=np.float32)
    wear_edge_prox = np.zeros((H, W), dtype=np.float32)

    def add_groove(dist_m: np.ndarray, mask: np.ndarray, width_m: float, depth: float, cav: float, edge_wear: float = 0.0):
        g = np.where(mask, np.exp(-((dist_m / width_m) ** 2)), 0.0)
        height[:] -= g * depth
        cavity[:] *= 1.0 - g * cav
        if edge_wear > 0.0:
            ew = np.where(mask, np.exp(-((dist_m / (width_m * 3.8)) ** 2)) * edge_wear, 0.0)
            np.maximum(wear_edge_prox, ew, out=wear_edge_prox)

    # A. Pronounced Po-2 doped-linen wing rib scalloping (~0.24 m rib spacing along span X)
    # Wooden leading-edge plywood D-nose stays smooth (forward 16% chord); aft 84% shows deep linen scallops!
    uw_c_frac = np.clip((1.078 - Y) / 1.651, 0.0, 1.0)
    lw_c_frac = np.clip((0.282 - Y) / 1.655, 0.0, 1.0)
    wing_c_frac = np.where(is_upper_wing, uw_c_frac, lw_c_frac)
    wing_fab_env = smoothstep(0.14, 0.24, wing_c_frac) * (1.0 - smoothstep(0.95, 1.00, wing_c_frac))
    # Rib scallop profile: sharp proud rib-tape crown + smooth taut concave linen sag between ribs
    rib_phase_w = (absX % 0.24) / 0.24
    rib_d_w = np.minimum(rib_phase_w, 1.0 - rib_phase_w) * 0.24
    rib_crown_w = np.exp(-((rib_d_w / 0.016) ** 2))
    rib_sag_w = -0.55 * np.sin(rib_phase_w * math.pi)
    wing_scallop = np.where(is_wing_all, (rib_crown_w * 0.42 + rib_sag_w * 0.24) * wing_fab_env, 0.0)
    height[:] += wing_scallop
    # Subtle rib-crown sun highlight & trough cavity shading on doped linen
    albedo = np.clip(albedo * (1.0 + np.where(is_wing_all, (rib_crown_w * 0.065 - 0.045 * np.sin(rib_phase_w * math.pi)) * wing_fab_env, 0.0)[:, :, None]), 0.0, 1.0)
    cavity[:] *= 1.0 - np.where(is_wing_all, np.sin(rib_phase_w * math.pi) * 0.07 * wing_fab_env, 0.0)
    # Plywood D-nose join seam at 16% chord & main spar line at 32%
    add_groove(np.abs(wing_c_frac - 0.16) * 1.65, is_wing, 0.0040, 0.34, 0.22, edge_wear=0.22)

    # B. Horizontal tailplane & elevator rib scalloping (~0.21 m rib pitch)
    ht_phase = (absX % 0.21) / 0.21
    ht_d = np.minimum(ht_phase, 1.0 - ht_phase) * 0.21
    ht_crown = np.exp(-((ht_d / 0.014) ** 2))
    ht_sag = -0.45 * np.sin(ht_phase * math.pi)
    height[:] += np.where(is_htail, ht_crown * 0.34 + ht_sag * 0.20, 0.0)
    albedo = np.clip(albedo * (1.0 + np.where(is_htail, ht_crown * 0.055 - 0.035 * np.sin(ht_phase * math.pi), 0.0)[:, :, None]), 0.0, 1.0)

    # C. Vertical fin & rudder rib scalloping (~0.20 m pitch along Z)
    vt_phase = ((Z + 2.0) % 0.20) / 0.20
    vt_d = np.minimum(vt_phase, 1.0 - vt_phase) * 0.20
    vt_crown = np.exp(-((vt_d / 0.014) ** 2))
    vt_sag = -0.45 * np.sin(vt_phase * math.pi)
    height[:] += np.where(is_vtail, vt_crown * 0.32 + vt_sag * 0.18, 0.0)
    albedo = np.clip(albedo * (1.0 + np.where(is_vtail, vt_crown * 0.050 - 0.032 * np.sin(vt_phase * math.pi), 0.0)[:, :, None]), 0.0, 1.0)

    # D. Aft fuselage fabric longerons & transverse wooden truss frames (y < -0.65)
    fuse_truss_y = np.array([-4.55, -3.95, -3.35, -2.75, -2.15, -1.55, -0.95], dtype=np.float32)
    for ty in fuse_truss_y:
        ridge = np.where(is_fuse_fabric, np.exp(-(((Y - float(ty)) / 0.018) ** 2)), 0.0)
        height[:] += ridge * 0.18
        albedo = np.clip(albedo * (1.0 + ridge[:, :, None] * 0.025), 0.0, 1.0)
    for sz_str in (-0.32, -0.10, 0.14, 0.36):
        str_ridge = np.where(is_fuse_fabric & (np.abs(Nx) > 0.35), np.exp(-(((Z - sz_str) / 0.014) ** 2)), 0.0)
        height[:] += str_ridge * 0.16

    # E. Forward birch-plywood fuselage panel seams & sheet-aluminum engine firewall/cowling seams
    for fy in (-0.65, -0.15, 0.42, 0.95, 1.18, 1.48, 1.78):
        ew = 0.55 if fy >= 1.15 else 0.24
        add_groove(np.abs(Y - fy), is_fuse, 0.0036, 0.46 if fy >= 1.15 else 0.32, 0.28, edge_wear=ew)
    for fz in (-0.36, 0.08, 0.42):
        add_groove(np.abs(Z - fz), is_fuse & (Y > -0.65), 0.0032, 0.34, 0.22, edge_wear=0.26)

    # Fine linen cloth weave micro-texture on fabric surfaces vs smooth plywood grain
    weave = (np.sin(X * 190.0) * np.sin(Y * 190.0) * 0.014 + (n_micro - 0.5) * 0.022)
    height[:] += np.where(is_fabric, weave, (n_fine - 0.5) * 0.016)

    # Tangent-space normal map (OpenGL +Y)
    h_img = Image.fromarray(np.uint8(np.clip((height * 0.28 + 0.5) * 255.0, 0, 255)))
    h_smooth = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.65)), dtype=np.float32) / 255.0
    dy_n, dx_n = np.gradient(h_smooth)
    n_strength = 4.2
    nx_t = -dx_n * n_strength
    ny_t = dy_n * n_strength
    nz_t = np.ones_like(nx_t)
    nl = np.sqrt(nx_t * nx_t + ny_t * ny_t + nz_t * nz_t)
    normal_rgb = np.stack([
        (nx_t / nl) * 0.5 + 0.5,
        (ny_t / nl) * 0.5 + 0.5,
        (nz_t / nl) * 0.5 + 0.5,
    ], axis=-1)

    # =========================================================================
    # 5. EASTERN FRONT NIGHT-OPERATIONS WEATHERING: M-11D OIL/SOOT, MUD & CHIPPING
    # =========================================================================
    print("[po2-skin] Adding M-11D radial exhaust/oil streaks, chipping & grass-airfield mud...")

    # Exposed 5-cylinder M-11D oil & exhaust soot trailing aft along lower forward nose & port exhaust flank
    exh_port = np.where(
        is_fuse & (X < -0.10) & (Y > -0.80) & (Y < 1.85),
        smoothstep(1.85, 0.90, Y) * smoothstep(-0.80, 0.55, Y)
        * np.exp(-(((Z - (-0.30)) / 0.26) ** 2))
        * (0.45 + 0.55 * n_stream),
        0.0,
    )
    oil_belly = np.where(
        is_fuse & (Nz < -0.15) & (Y > -0.90) & (Y < 1.85),
        smoothstep(1.85, 1.00, Y) * smoothstep(-0.90, 0.40, Y) * (0.35 + 0.65 * n_stream) * 0.62,
        0.0,
    )
    soot_w = np.clip(exh_port * 0.65, 0.0, 0.72)
    oil_w = np.clip(oil_belly * 0.58, 0.0, 0.62)
    albedo = albedo * (1.0 - soot_w[:, :, None]) + COL_SOOT[None, None, :] * soot_w[:, :, None]
    albedo = albedo * (1.0 - oil_w[:, :, None]) + COL_OIL[None, None, :] * oil_w[:, :, None]

    # Grass/muddy forward airfield dust & mud splatter on belly & lower wing undersides near wheels
    mud_m = np.where(
        (is_fuse | is_lower_wing) & (Nz < -0.10) & (absX < 1.85) & (Y > -1.40) & (Y < 1.10),
        smoothstep(0.45, 0.78, n_mid) * smoothstep(1.85, 0.55, absX) * 0.42,
        0.0,
    )
    albedo = albedo * (1.0 - mud_m[:, :, None]) + COL_MUD[None, None, :] * mud_m[:, :, None]

    # Subtle paint chipping on forward aluminum nose firewall & wood wear near cockpit steps
    metal_chip = np.where(
        is_fuse_metal,
        smoothstep(0.60, 0.85, wear_edge_prox * (0.55 + 0.65 * n_fine)),
        0.0,
    ) * 0.55
    ply_wear = np.where(
        is_fuse_ply & (Y > -0.50) & (Y < 0.45) & (Z > 0.20),
        smoothstep(0.66, 0.88, wear_edge_prox * (0.50 + 0.65 * n_fine)),
        0.0,
    ) * 0.40
    albedo = albedo * (1.0 - metal_chip[:, :, None]) + COL_ALUM_CHIP[None, None, :] * metal_chip[:, :, None]
    albedo = albedo * (1.0 - ply_wear[:, :, None]) + COL_PLYWOOD_WEAR[None, None, :] * ply_wear[:, :, None]

    # Combine cavity AO with Cycles AO
    ao_final = np.clip(ao_4k * cavity, 0.18, 1.0)
    # Apply subtle baked AO darkening into albedo recesses (doped-linen rib crevices, strut roots)
    albedo = np.clip(albedo * (0.80 + 0.20 * ao_final[:, :, None]), 0.0, 1.0)

    # PBR Roughness & Metallic:
    # - Doped-linen matte night camo: high roughness 0.78..0.88, metallic 0.02
    # - Varnished birch plywood forward fuselage: satin-matte 0.66..0.74, metallic 0.03
    # - Sheet-aluminum nose bay & chips: 0.48..0.58, metallic 0.18 (0.78 on chips)
    # - Oil leaks: glossy 0.32
    rough = np.where(
        is_fabric,
        0.80 + 0.08 * (n_mid - 0.5) + 0.04 * (n_fine - 0.5),
        np.where(
            is_fuse_metal,
            0.54 + 0.10 * (n_mid - 0.5),
            0.70 + 0.08 * (n_mid - 0.5),
        ),
    ).astype(np.float32)
    rough = rough * (1.0 - oil_w * 0.55) + 0.30 * (oil_w * 0.55)
    rough = rough * (1.0 - metal_chip) + 0.34 * metal_chip
    rough = np.clip(rough + mud_m * 0.14 - marking_mask * 0.06, 0.24, 0.96)

    metal = np.where(is_fuse_metal, 0.16, 0.02).astype(np.float32)
    metal = np.clip(metal * (1.0 - metal_chip) + 0.78 * metal_chip, 0.0, 0.85)

    # Clean background fill outside UV islands
    bg_col = COL_AMT4_GREEN[None, None, :]
    albedo = np.where(valid[:, :, None], albedo, bg_col)
    normal_rgb = np.where(valid[:, :, None], normal_rgb, np.array([0.5, 0.5, 1.0], dtype=np.float32))
    ao_final = np.where(valid, ao_final, 1.0)
    rough = np.where(valid, rough, 0.80)
    metal = np.where(valid, metal, 0.02)

    # =========================================================================
    # 6. WRITE 4K ALBEDO & NORMAL + 2K ORM & AO
    # =========================================================================
    print("[po2-skin] Saving 4K albedo/normal and 2K ORM/AO PNGs...")
    Image.fromarray(np.uint8(np.clip(albedo * 255.0, 0, 255))).save(out / "po2_paint_albedo.png")
    Image.fromarray(np.uint8(np.clip(normal_rgb * 255.0, 0, 255))).save(out / "po2_camo_normal.png")

    ao_2k = Image.fromarray(np.uint8(np.clip(ao_final * 255.0, 0, 255))).resize((2048, 2048), Image.Resampling.LANCZOS)
    r_2k = Image.fromarray(np.uint8(np.clip(rough * 255.0, 0, 255))).resize((2048, 2048), Image.Resampling.LANCZOS)
    m_2k = Image.fromarray(np.uint8(np.clip(metal * 255.0, 0, 255))).resize((2048, 2048), Image.Resampling.LANCZOS)
    ao_2k.save(out / "po2_camo_ao.png")
    Image.merge("RGB", (ao_2k, r_2k, m_2k)).save(out / "po2_camo_orm.png")
    print(f"[po2-skin] Done -> {out}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(f"Usage: {sys.argv[0]} <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
