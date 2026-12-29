"""4K photoreal PBR surface & paint synthesizer for the Polikarpov I-16 Type 24 ("Ishak").

100% original procedural textures (Protected ADR-0015; zero external image inputs).

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`i16_camo_ao.png`) baked by `build_i16.py` and writes:

    <texture_dir>/i16_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/i16_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/i16_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/i16_camo_ao.png        (2048x2048 cavity-enriched AO)

Historical Airframe Identity (1941-1942 VVS RKKA, Eastern Front Defence, Spec 0149):
    Polikarpov I-16 Type 24, Tactical White '11' (with crisp thin dark border),
    representative IAP defending Moscow / Leningrad, Autumn 1941:
    - Authentic 1941 VVS protective camouflage: AII Green / AMT-4 olive-green upper
      surfaces with subtle organic operational tonal variation over clean AII Light
      Blue / AMT-7 undersides sweeping cleanly along the lower aft fuselage all the
      way back to the tailwheel mount (confirmed on MAM White 28 & FHCAM Red 4)
    - Authentic 1941 wartime VVS Red Star placement: outlined crimson Red Stars on
      lower outer wings, rear fuselage flanks, and vertical fin/rudder (clean
      camouflaged upper wings per 1940-41 VVS Type 24 directives)
    - Solid weathered AII Green / AMT-4 bulbous spinner (bare metal Hucks claw on
      separate hardware mesh; zero invented white nose dome)
    - Zero hallucinated black wing-root walkway rectangles or yellow nose bullseye ring
    - Authentic mixed Polikarpov construction relief:
      * Smooth spun duralumin forward radial cowling (Y > +0.36) with fine fastener
        dots and feathered Shvetsov M-63 exhaust soot trailing aft from the mid-cowl
        teardrop exhaust pockets (Y ~ +0.80)
      * Smooth varnished birch-plywood monocoque (`shpon`) aft fuselage with crisp
        hinged drop-down cockpit side entry door panel outlines & piano-hinge seams
      * Metal wing center-section & D-box leading edge transitioning cleanly into
        doped-linen outer wing rib-taping relief aft of the front spar and across
        all fabric control surfaces (ailerons, elevators, rudder).

Usage:
    python3 tools/blender/build_i16_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# ---------------------------------------------------------------------------
# Calibrated 1941-42 VVS RKKA AII Green / AMT-4 & AII Light Blue / AMT-7
# ---------------------------------------------------------------------------

COL_AMT4 = np.array([86, 102, 54], dtype=np.float32) / 255.0           # Authentic AII Green / AMT-4 warm olive
COL_AMT4_DARK = np.array([66, 80, 42], dtype=np.float32) / 255.0       # Deep field olive variation
COL_AMT4_FADE = np.array([104, 118, 68], dtype=np.float32) / 255.0     # Sun-warmed upper olive
COL_AMT7 = np.array([118, 162, 184], dtype=np.float32) / 255.0         # AII Light Blue / AMT-7 underside
COL_AMT7_SHADE = np.array([98, 140, 162], dtype=np.float32) / 255.0    # Slightly weathered underside blue
COL_STAR_RED = np.array([188, 30, 24], dtype=np.float32) / 255.0       # VVS Crimson Star Red
COL_INSIG_WHITE = np.array([234, 232, 222], dtype=np.float32) / 255.0  # Tactical White
COL_STAR_BLACK = np.array([24, 26, 26], dtype=np.float32) / 255.0      # 1941 thin black star outline
COL_NUM_OUTLINE = np.array([26, 28, 26], dtype=np.float32) / 255.0     # Tactical numeral outline
COL_METAL_CHIP = np.array([172, 178, 180], dtype=np.float32) / 255.0   # Subtle exposed duralumin edge wear
COL_SOOT_DARK = np.array([20, 18, 16], dtype=np.float32) / 255.0       # Radial exhaust carbon soot
COL_SOOT_BROWN = np.array([62, 46, 30], dtype=np.float32) / 255.0      # Burnt radial exhaust halo
COL_OIL = np.array([22, 18, 12], dtype=np.float32) / 255.0             # M-63 lower belly oil seepage
COL_DIRT = np.array([92, 82, 66], dtype=np.float32) / 255.0            # Light airfield dust spray

SPAN_HALF = 4.500
TAIL_SPAN_HALF = 1.720

_WING_X = np.array(
    [0.00, 0.55, 0.75, 1.00, 1.25, 1.50, 2.00, 2.50, 3.00, 3.50, 4.00, 4.30, 4.50],
    dtype=np.float32,
)
_WING_LE_Y = np.array(
    [0.82, 0.80, 0.78, 0.76, 0.74, 0.71, 0.67, 0.62, 0.58, 0.53, 0.48, 0.41, 0.24],
    dtype=np.float32,
)
_WING_TE_Y = np.array(
    [-1.40, -1.35, -1.30, -1.25, -1.21, -1.17, -1.09, -1.02, -0.94, -0.86, -0.68, -0.45, -0.20],
    dtype=np.float32,
)

_TAIL_X = np.array([0.00, 0.25, 0.60, 1.00, 1.40, 1.72], dtype=np.float32)
_TAIL_LE_Y = np.array([-2.75, -2.79, -2.96, -3.18, -3.44, -3.72], dtype=np.float32)
_TAIL_TE_Y = np.array([-4.15, -4.22, -4.30, -4.26, -4.14, -3.96], dtype=np.float32)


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
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def sample_2d(
    img: np.ndarray,
    u: np.ndarray,
    v: np.ndarray,
    u_range: tuple[float, float],
    v_range: tuple[float, float],
) -> np.ndarray:
    H, W = img.shape
    u0, u1 = u_range
    v0, v1 = v_range
    fx = np.clip((u - u0) / (u1 - u0) * (W - 1), 0.0, W - 1.001)
    fy = np.clip((v1 - v) / (v1 - v0) * (H - 1), 0.0, H - 1.001)
    ix = fx.astype(np.int32)
    iy = fy.astype(np.int32)
    dx = fx - ix
    dy = fy - iy
    a = img[iy, ix]
    b = img[iy, ix + 1]
    c = img[iy + 1, ix]
    d = img[iy + 1, ix + 1]
    out = a * (1.0 - dx) * (1.0 - dy) + b * dx * (1.0 - dy) + c * (1.0 - dx) * dy + d * dx * dy
    in_bounds = (u >= u0) & (u <= u1) & (v >= v0) & (v <= v1)
    return np.where(in_bounds, out, 0.0)


def _star_polygon(cx: float, cy: float, r_outer: float) -> list[tuple[float, float]]:
    r_inner = r_outer * math.sin(math.radians(18.0)) / math.sin(math.radians(54.0))
    pts = []
    for i in range(10):
        ang = -math.pi * 0.5 + i * math.pi / 5.0
        r = r_outer if (i % 2 == 0) else r_inner
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    return pts


def rasterize_vvs_star_1941(
    cx_m: float,
    cy_m: float,
    radius_m: float,
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 340,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (red_mask, white_mask, black_mask) for a crisp 1941-42 outlined VVS Red Star."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    cx = (cx_m - u0) * ppm
    cy = (v1 - cy_m) * ppm

    r_black = radius_m * ppm
    r_white = radius_m * 0.945 * ppm
    r_red = radius_m * 0.840 * ppm

    img_k = Image.new("L", (W * 2, H * 2), 0)
    img_w = Image.new("L", (W * 2, H * 2), 0)
    img_r = Image.new("L", (W * 2, H * 2), 0)
    dk = ImageDraw.Draw(img_k)
    dw = ImageDraw.Draw(img_w)
    dr = ImageDraw.Draw(img_r)

    dk.polygon(_star_polygon(cx * 2, cy * 2, r_black * 2), fill=255)
    dw.polygon(_star_polygon(cx * 2, cy * 2, r_white * 2), fill=255)
    dk.polygon(_star_polygon(cx * 2, cy * 2, r_white * 2), fill=0)
    dr.polygon(_star_polygon(cx * 2, cy * 2, r_red * 2), fill=255)
    dw.polygon(_star_polygon(cx * 2, cy * 2, r_red * 2), fill=0)

    arr_r = np.asarray(img_r.resize((W, H), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    arr_w = np.asarray(img_w.resize((W, H), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    arr_k = np.asarray(img_k.resize((W, H), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    return arr_r, arr_w, arr_k


def _draw_vvs_digit(
    draw: ImageDraw.ImageDraw,
    ch: str,
    x0: float,
    y0: float,
    w: float,
    h: float,
    stroke: float,
    fill: int = 255,
) -> None:
    s = stroke
    x1 = x0 + w
    y1 = y0 + h
    if ch == "1":
        stem_x0 = x0 + w * 0.44
        stem_x1 = stem_x0 + s * 1.08
        draw.rectangle([stem_x0, y0, stem_x1, y1], fill=fill)
        draw.polygon([
            (stem_x0, y0), (0.5 * (stem_x0 + stem_x1), y0),
            (x0 + w * 0.06, y0 + h * 0.28), (x0 + w * 0.06, y0 + h * 0.42),
            (stem_x0, y0 + h * 0.22),
        ], fill=fill)
        draw.rectangle([x0 + w * 0.20, y1 - s * 0.72, x1 - w * 0.08, y1], fill=fill)


def rasterize_vvs_tactical_number(
    text: str,
    u_centers_m: list[float],
    v_center_m: float,
    height_m: float,
    width_m: float,
    stroke_m: float,
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 340,
    mirror_u: bool = False,
) -> tuple[np.ndarray, np.ndarray]:
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)

    gw = int(round(width_m * ppm))
    gh = int(round(height_m * ppm))
    gs = max(3, int(round(stroke_m * ppm)))
    pad = 12

    for ch, uc in zip(text, u_centers_m):
        if ch == " ":
            continue
        glyph = Image.new("L", (gw + 2 * pad, gh + 2 * pad), 0)
        gd = ImageDraw.Draw(glyph)
        _draw_vvs_digit(gd, ch, pad, pad, gw, gh, gs, fill=255)
        if mirror_u:
            glyph = glyph.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        cx = int(round((uc - u0) * ppm))
        cy = int(round((v1 - v_center_m) * ppm))
        img.paste(glyph, (cx - (gw + 2 * pad) // 2, cy - (gh + 2 * pad) // 2), glyph)

    dilated = img.filter(ImageFilter.MaxFilter(size=7))
    core_arr = np.asarray(img.filter(ImageFilter.GaussianBlur(radius=0.5)), dtype=np.float32) / 255.0
    out_arr = np.asarray(dilated.filter(ImageFilter.GaussianBlur(radius=0.7)), dtype=np.float32) / 255.0
    border_arr = np.clip(out_arr - core_arr, 0.0, 1.0)
    return core_arr, border_arr


def synthesize(cache_dir: Path, tex_dir: Path) -> None:
    pos = np.load(cache_dir / "pos.npy") - 20.0
    nrm = np.load(cache_dir / "nrm.npy") * 2.0 - 1.0
    tag_buf = np.load(cache_dir / "tag.npy")
    tag = np.rint(tag_buf[:, :, 0] * 10.0).astype(np.int32)
    valid = tag_buf[:, :, 1] > 0.25

    H, W, _ = pos.shape
    x = pos[:, :, 0]
    y = pos[:, :, 1]
    z = pos[:, :, 2]
    nx = nrm[:, :, 0]
    nz = nrm[:, :, 2]
    ax = np.abs(x)

    ao_src = cache_dir / "ao_raw.png"
    if not ao_src.exists():
        ao_src = tex_dir / "i16_camo_ao.png"
    ao_img = Image.open(ao_src).convert("L").resize((W, H), Image.Resampling.BILINEAR)
    ao = np.asarray(ao_img, dtype=np.float32) / 255.0

    is_fuse = (tag == 0)
    is_wing = (tag == 1) | (tag == 8)
    is_tail = (tag == 3)
    is_fin = (tag == 4)
    is_ctrl = (tag == 5)
    is_spin = (tag == 6)
    is_door = (tag == 7)

    # Neutralize dark pre-gear wing-root intersection AO sawtooth inside belly gear-door cutout
    # (|X| < 0.88, Y in [-0.45, +0.42], nz < -0.35) so GearWheelDoor & GearLowerDoor stay clean AMT-7!
    gear_belly_zone = (ax < 0.88) & (y > -0.45) & (y < 0.42) & (nz < -0.35) & (is_fuse | is_wing)
    ao = np.where(gear_belly_zone, np.maximum(ao, 0.92), ao)
    # Neutralize corrupted Cycles coplanar AO sawtooth starburst on outer wingtips (|X| > 3.80)
    # and sunlit outer upper wing skin (|X| > 2.20, nz > 0.05) so both wingtips render clean uniform AMT-4/AMT-7!
    tip_ao_zone = is_wing & (ax > 3.80)
    outer_upper_wing_ao = is_wing & (ax > 2.20) & (nz > 0.05)
    ao = np.where(tip_ao_zone, np.maximum(ao, 0.96), ao)
    ao = np.where(outer_upper_wing_ao, np.maximum(ao, 0.94), ao)

    n_macro = value_noise_3d(x, y, z, 0.85, 17)
    n_med = value_noise_3d(x, y, z, 3.2, 31)
    n_fine = value_noise_3d(x, y, z, 14.0, 47)
    n_micro = value_noise_3d(x, y, z, 42.0, 61)

    # 1. Authentic 1941 AII Green / AMT-4 upper over AII Light Blue / AMT-7 lower (EXT-06!)
    # Lower-aft demarcation rises cleanly under the horizontal tailplane to z ~ -0.06 at y = -3.80
    # matching i16_mam_side_right.jpg, i16_fh_port_gear_cockpit_door.jpg & i16_monino_rear_3q_right.jpg!
    demarc_fwd = -0.44 + 0.08 * smoothstep(1.30, 0.30, y)
    demarc_aft = -0.34 + 0.28 * smoothstep(-1.50, -3.75, y)
    demarc_z = np.where(y > -1.20, demarc_fwd, demarc_aft) + (n_med - 0.5) * 0.025
    upper_fuse = smoothstep(demarc_z - 0.045, demarc_z + 0.045, z)

    # Wing & tailplane upper/lower demarcation: clean sharp leading-edge transition (no jagged tip smear or TE blue bleed!)
    # Lower nz cutoff (-0.38..-0.14) keeps 100% of upper wingtip & trailing-edge faces solid AMT-4 (nz >= 0)
    # and 100% of lower wing undersides crisp AMT-7 (nz <= -0.38)!
    upper_wing = smoothstep(-0.38, -0.14, nz)
    is_rudder = is_ctrl & (ax < 0.22) & (y < -3.20)
    is_upper = np.where(
        is_fuse, upper_fuse,
        np.where(is_fin | is_rudder | is_spin, 1.0, np.where(is_door, 0.0, upper_wing)),
    )

    # Subtle organic AII Green / AMT-4 field tonal variation (clean olive-green, no harsh blotches)
    wob = (n_macro - 0.5) * 0.22 + (n_med - 0.5) * 0.06
    dark_var = np.clip(
        smoothstep(0.55, 0.85, value_noise_3d(x + wob * 0.5, y + wob, z, 0.65, 1941)) * 0.32,
        0.0, 0.35,
    )
    green_base = COL_AMT4 * (1.0 - 0.26 * n_macro[:, :, None]) + COL_AMT4_FADE * (0.26 * n_macro[:, :, None])
    upper_col = green_base * (1.0 - dark_var[:, :, None]) + COL_AMT4_DARK * dark_var[:, :, None]

    # Gentle sunlit upper sheen
    sun_fade = np.clip(nz, 0.0, 1.0) * (0.045 + 0.035 * n_med)
    upper_col = np.clip(upper_col + sun_fade[:, :, None] * np.array([0.07, 0.075, 0.045], dtype=np.float32), 0.0, 1.0)

    # Underside AII Light Blue / AMT-7 (clean consistent sky blue, also on gear doors!)
    lower_col = COL_AMT7 * (1.0 - 0.18 * n_med[:, :, None]) + COL_AMT7_SHADE * (0.18 * n_med[:, :, None])
    albedo = lower_col * (1.0 - is_upper[:, :, None]) + upper_col * is_upper[:, :, None]

    # 2. Solid Weathered AII Green / AMT-4 Spinner (EXT-05: ZERO invented white nose cap!)
    spin_mask = is_spin.astype(np.float32)
    spin_col = COL_AMT4 * (0.94 + 0.10 * n_med[:, :, None])
    albedo = albedo * (1.0 - spin_mask[:, :, None]) + spin_col * spin_mask[:, :, None]

    # 3. Pure-Vector 1941 VVS Markings (EXT-09: Stars on LOWER wings, fuselage flanks & fin; White "11"!)
    side_u_range = (-4.40, 1.90)
    side_v_range = (-0.80, 1.50)

    sf_r_img, sf_w_img, sf_k_img = rasterize_vvs_star_1941(-2.72, 0.08, 0.285, side_u_range, side_v_range, ppm=340)
    sn_r_img, sn_w_img, sn_k_img = rasterize_vvs_star_1941(-3.76, 0.85, 0.285, side_u_range, side_v_range, ppm=340)

    num_stbd_w, num_stbd_b = rasterize_vvs_tactical_number(
        "11", [-2.10, -1.84], 0.09, 0.42, 0.22, 0.058,
        side_u_range, side_v_range, ppm=340, mirror_u=False,
    )
    num_port_w, num_port_b = rasterize_vvs_tactical_number(
        "11", [-1.84, -2.10], 0.09, 0.42, 0.22, 0.058,
        side_u_range, side_v_range, ppm=340, mirror_u=True,
    )

    side_facing = smoothstep(0.36, 0.66, np.abs(nx))
    is_side_fus = is_fuse.astype(np.float32) * side_facing * (y < -1.48).astype(np.float32)
    is_side_fin = ((is_fin | is_ctrl) & (ax < 0.14) & (y < -2.65) & (z > 0.30)).astype(np.float32) * side_facing

    sf_r = sample_2d(sf_r_img, y, z, side_u_range, side_v_range) * is_side_fus
    sf_w = sample_2d(sf_w_img, y, z, side_u_range, side_v_range) * is_side_fus
    sf_k = sample_2d(sf_k_img, y, z, side_u_range, side_v_range) * is_side_fus

    sn_r = sample_2d(sn_r_img, y, z, side_u_range, side_v_range) * is_side_fin
    sn_w = sample_2d(sn_w_img, y, z, side_u_range, side_v_range) * is_side_fin
    sn_k = sample_2d(sn_k_img, y, z, side_u_range, side_v_range) * is_side_fin

    stbd_mask = is_side_fus * (x > 0.0).astype(np.float32)
    port_mask = is_side_fus * (x < 0.0).astype(np.float32)
    n_white = (
        sample_2d(num_stbd_w, y, z, side_u_range, side_v_range) * stbd_mask
        + sample_2d(num_port_w, y, z, side_u_range, side_v_range) * port_mask
    )
    n_border = (
        sample_2d(num_stbd_b, y, z, side_u_range, side_v_range) * stbd_mask
        + sample_2d(num_port_b, y, z, side_u_range, side_v_range) * port_mask
    )

    # Lower outer-wing Red Stars ONLY (authentic 1941 wartime Type 24 — clean upper wing camouflage!)
    plan_u_range = (-4.60, 4.60)
    plan_v_range = (-1.50, 0.95)
    swl_r, swl_w, swl_k = rasterize_vvs_star_1941(-3.16, -0.08, 0.44, plan_u_range, plan_v_range, ppm=240)
    swr_r, swr_w, swr_k = rasterize_vvs_star_1941(+3.16, -0.08, 0.44, plan_u_range, plan_v_range, ppm=240)
    wing_lower_star_zone = (is_wing | is_ctrl).astype(np.float32) * smoothstep(-0.45, -0.75, nz) * (ax > 1.90)

    w_r = (sample_2d(swl_r, x, y, plan_u_range, plan_v_range) + sample_2d(swr_r, x, y, plan_u_range, plan_v_range)) * wing_lower_star_zone
    w_w = (sample_2d(swl_w, x, y, plan_u_range, plan_v_range) + sample_2d(swr_w, x, y, plan_u_range, plan_v_range)) * wing_lower_star_zone
    w_k = (sample_2d(swl_k, x, y, plan_u_range, plan_v_range) + sample_2d(swr_k, x, y, plan_u_range, plan_v_range)) * wing_lower_star_zone

    tot_k = np.clip(sf_k + sn_k + w_k, 0.0, 1.0)
    tot_w = np.clip(sf_w + sn_w + w_w, 0.0, 1.0)
    tot_r = np.clip(sf_r + sn_r + w_r, 0.0, 1.0)

    albedo = albedo * (1.0 - n_border[:, :, None]) + COL_NUM_OUTLINE * n_border[:, :, None]
    albedo = albedo * (1.0 - n_white[:, :, None]) + COL_INSIG_WHITE * n_white[:, :, None]
    albedo = albedo * (1.0 - tot_k[:, :, None]) + COL_STAR_BLACK * tot_k[:, :, None]
    albedo = albedo * (1.0 - tot_w[:, :, None]) + COL_INSIG_WHITE * tot_w[:, :, None]
    albedo = albedo * (1.0 - tot_r[:, :, None]) + COL_STAR_RED * tot_r[:, :, None]

    # 4. Authentic Polikarpov I-16 Mixed Construction Relief (Metal Cowl + Hinged Doors + Birch Shpon + Linen Ribs!)
    seam_mask = np.zeros((H, W), dtype=np.float32)

    # 4a. Smooth spun aluminium barrel cowling (subtle panel seams; real 3D step handles rear cowl lip at y=0.365)
    cowl_zone = (is_fuse & (y > 0.35) & (y < 1.48)).astype(np.float32)
    for sy, wt in ((1.18, 0.55), (1.10, 0.55), (0.37, 0.42)):
        seam_mask = np.maximum(seam_mask, wt * np.exp(-((y - sy) / 0.0055) ** 2) * is_fuse)

    ang_cowl = np.arctan2(z, x)
    # Only the 2 horizontal split lines of the removable cowling side panels (0 deg / 180 deg)
    for a_deg in (0, 180):
        da = np.abs(np.arctan2(np.sin(ang_cowl - math.radians(a_deg)), np.cos(ang_cowl - math.radians(a_deg))))
        seam_mask = np.maximum(seam_mask, 0.55 * np.exp(-((da / 0.011) ** 2)) * cowl_zone * (y < 1.12))

    # 4b. Iconic Drop-Down Hinged Cockpit Side Entry Doors on BOTH flanks (EXT-06!)
    # Matches i16_mam_windscreen_close.jpg & i16_fh_port_gear_cockpit_door.jpg:
    # Rectangular-trapezoidal side door y in [-1.45, -1.06], lower piano hinge at z = 0.255, upper edge at cockpit cutout!
    door_side = is_fuse.astype(np.float32) * smoothstep(0.42, 0.72, np.abs(nx))
    door_y_in = (y > -1.46) & (y < -1.05)
    door_z_in = (z > 0.24) & (z < 0.54)
    # Lower horizontal piano hinge + front/aft vertical seams
    door_bot = np.exp(-((z - 0.255) / 0.0045) ** 2) * door_y_in.astype(np.float32)
    door_fwd = np.exp(-((y - (-1.06)) / 0.0045) ** 2) * door_z_in.astype(np.float32)
    door_aft = np.exp(-((y - (-1.45)) / 0.0045) ** 2) * door_z_in.astype(np.float32)
    door_seam_total = np.clip(door_bot * 1.15 + door_fwd + door_aft, 0.0, 1.0) * door_side
    seam_mask = np.maximum(seam_mask, door_seam_total * 0.92)
    # Subtle piano-hinge pin stipple along bottom edge of entry door
    hinge_pins = (np.sin(y * 140.0) ** 16) * np.exp(-((z - 0.255) / 0.009) ** 2) * door_y_in.astype(np.float32) * door_side

    # 4c. Wing D-box metal center/leading edge + authentic doped linen rib-taping relief aft of front spar!
    w_le = np.interp(ax, _WING_X, _WING_LE_Y)
    w_te = np.interp(ax, _WING_X, _WING_TE_Y)
    w_chord = np.maximum(0.15, w_le - w_te)
    w_frac = np.clip((w_le - y) / w_chord, 0.0, 1.0)

    # Front spar D-box line (w_frac=0.28) + center-section wing bolt joint (|X|=1.25)
    for cf, wt in ((0.28, 0.72), (0.68, 0.45)):
        w_line = np.exp(-(((w_frac - cf) * w_chord) / 0.0055) ** 2) * is_wing * (ax > 0.62) * (ax < 4.22)
        seam_mask = np.maximum(seam_mask, w_line * wt)
    # Center-section metal panel joint at |X| = 1.25 (visible in i16_fh_rear.jpg & i16_mam_side_right.jpg)
    seam_mask = np.maximum(seam_mask, 0.78 * np.exp(-((ax - 1.25) / 0.006) ** 2) * is_wing)
    for rx in (2.05, 2.85, 3.65):
        seam_mask = np.maximum(seam_mask, 0.40 * np.exp(-((ax - rx) / 0.006) ** 2) * is_wing * (w_frac < 0.29))

    # ShVAK wing cannon hatch seam (subtle, clean)
    gun_hatch = (
        (np.exp(-((ax - 1.34) / 0.0055) ** 2) + np.exp(-((ax - 1.64) / 0.0055) ** 2))
        * (w_frac > 0.08) * (w_frac < 0.42)
        + (np.exp(-(((w_frac - 0.08) * w_chord) / 0.0055) ** 2) + np.exp(-(((w_frac - 0.42) * w_chord) / 0.0055) ** 2))
        * (ax > 1.34) * (ax < 1.64)
    ) * is_wing
    seam_mask = np.maximum(seam_mask, np.clip(gun_hatch, 0.0, 1.0) * 0.62)

    # Tailplane spar seam
    t_le = np.interp(ax, _TAIL_X, _TAIL_LE_Y)
    t_te = np.interp(ax, _TAIL_X, _TAIL_TE_Y)
    t_chord = np.maximum(0.15, t_le - t_te)
    t_frac = np.clip((t_le - y) / t_chord, 0.0, 1.0)
    seam_mask = np.maximum(seam_mask, 0.55 * np.exp(-(((t_frac - 0.36) * t_chord) / 0.0055) ** 2) * is_tail)

    # Subtle cowl Dzus fasteners along real cowl joints only
    dzus_v = (np.sin(ang_cowl * 24.0) ** 28) * (
        np.exp(-((y - 1.09) / 0.016) ** 2) + np.exp(-((y - 0.39) / 0.016) ** 2)
    ) * cowl_zone

    # Iconic Polikarpov I-16 doped linen rib-taping relief (i16_fio_inflight_top.jpg, i16_fh_rear.jpg)!
    # Outer wings outboard of metal center section (|X| > 1.25) aft of D-box (w_frac > 0.28), fading cleanly before wingtip
    wing_fabric_zone = (
        is_wing.astype(np.float32)
        * smoothstep(1.20, 1.32, ax)
        * smoothstep(0.25, 0.31, w_frac)
        * (1.0 - smoothstep(4.02, 4.24, ax))
    )
    rib_phase = np.cos(ax * math.tau / 0.175)
    rib_tape = np.power(np.clip(rib_phase, 0.0, 1.0), 12.0) * 0.46 + 0.19 * rib_phase
    ctrl_rib_wing = np.cos(ax * math.tau / 0.155) * (z < 0.10) * is_ctrl * (1.0 - smoothstep(3.98, 4.10, ax))
    ctrl_rib_rud = np.cos(z * math.tau / 0.135) * (y < -3.45) * (ax < 0.12) * is_ctrl
    tail_rib = np.cos(ax * math.tau / 0.155) * smoothstep(0.32, 0.42, t_frac) * is_tail * (1.0 - smoothstep(1.52, 1.66, ax))

    fabric_relief = 0.36 * rib_tape * wing_fabric_zone + 0.26 * (ctrl_rib_wing + ctrl_rib_rud) + 0.20 * tail_rib
    albedo = np.clip(albedo * (1.0 + 0.048 * rib_phase[:, :, None] * wing_fabric_zone[:, :, None]), 0.0, 1.0)

    height = (
        -0.68 * seam_mask
        - 0.22 * dzus_v
        + 0.24 * hinge_pins
        + fabric_relief
        + 0.045 * (n_fine - 0.5) * (1.0 - 0.6 * is_fuse)
        + 0.025 * (n_micro - 0.5)
    )

    albedo = albedo * (1.0 - 0.20 * seam_mask[:, :, None])
    ao_cavity = np.clip(ao * (1.0 - 0.22 * seam_mask), 0.24, 1.0)

    # 5. Authentic Feathered Weathering: Mid-Cowl Exhaust Plumes, Lower Belly Oil & Subtle Edge Wear
    # Exhaust soot trails cleanly aft from the REAL mid-cowl teardrop exhaust pockets (y ~ 0.78)!
    ex_dy = np.clip(0.76 - y, 0.0, 2.2)
    ex_valid = ((y < 0.78) & (y > -1.40) & (ax > 0.34)).astype(np.float32)
    # Match upper (+44 deg -> z=+0.47), mid (+4 deg -> z=+0.05), lower (-36 deg -> z=-0.39) teardrop pockets!
    ex_u = np.exp(-((z - (0.47 - 0.06 * ex_dy)) / (0.09 + 0.065 * ex_dy)) ** 2)
    ex_m = np.exp(-((z - (0.05 - 0.04 * ex_dy)) / (0.10 + 0.070 * ex_dy)) ** 2)
    ex_l = np.exp(-((z - (-0.39 - 0.03 * ex_dy)) / (0.11 + 0.075 * ex_dy)) ** 2)
    ex_profile = np.maximum.reduce([ex_u * 0.72, ex_m * 0.80, ex_l * 0.68]) * np.exp(-ex_dy / 0.85) * ex_valid * (is_fuse | is_wing)
    ex_soot = np.clip(ex_profile * (0.55 + 0.42 * n_med), 0.0, 0.58)
    albedo = albedo * (1.0 - ex_soot[:, :, None]) + COL_SOOT_BROWN * (0.58 * ex_soot[:, :, None]) + COL_SOOT_DARK * (0.42 * ex_soot[:, :, None])

    # Subtle M-63 lower cowling belly oil seepage
    oil_dy = np.clip(0.68 - y, 0.0, 2.4)
    oil_streak = (
        is_fuse.astype(np.float32)
        * (z < -0.44) * (y < 0.70) * (y > -1.75)
        * np.exp(-(ax / (0.28 + 0.05 * oil_dy)) ** 2)
        * np.exp(-oil_dy / 1.15)
        * smoothstep(0.45, 0.84, n_fine)
    ) * 0.42
    albedo = albedo * (1.0 - oil_streak[:, :, None]) + COL_OIL * oil_streak[:, :, None]

    # Subtle wing cannon & cowl MG scorch
    shvak_dy = np.clip(0.86 - y, 0.0, 0.45)
    shvak_scorch = (
        is_wing.astype(np.float32) * (y <= 0.88) * (y > 0.38)
        * np.exp(-(np.abs(ax - 1.492) / (0.045 + 0.06 * shvak_dy)) ** 2)
        * np.exp(-shvak_dy / 0.22)
    ) * 0.42
    shkas_dy = np.clip(1.38 - y, 0.0, 0.42)
    shkas_scorch = (
        is_fuse.astype(np.float32) * (y <= 1.40) * (y > 0.94) * (z > 0.54)
        * np.exp(-(np.abs(ax - 0.170) / (0.032 + 0.04 * shkas_dy)) ** 2)
        * np.exp(-shkas_dy / 0.20)
    ) * 0.38
    gun_scorch = np.clip(shvak_scorch + shkas_scorch, 0.0, 0.55)
    albedo = albedo * (1.0 - gun_scorch[:, :, None]) + COL_SOOT_DARK * gun_scorch[:, :, None]

    # Subtle metallic fastener wear strictly along forward cowling strap edge (y > 1.04; zero chrome rear trench, zero wing LE blotches!)
    cowl_chip = cowl_zone * (y > 1.04).astype(np.float32) * (seam_mask > 0.36).astype(np.float32) * smoothstep(0.76, 0.90, n_fine) * 0.32
    albedo = albedo * (1.0 - cowl_chip[:, :, None]) + COL_METAL_CHIP * cowl_chip[:, :, None]

    # Subtle lower-wing dust spray behind main wheels (keep gear doors crisp clean AII Light Blue!)
    mud = (
        is_wing.astype(np.float32)
        * smoothstep(-0.50, -0.78, nz)
        * np.exp(-((ax - 1.08) / 0.30) ** 2)
        * smoothstep(0.35, 0.00, y) * (1.0 - smoothstep(-1.05, -1.25, y))
        * (0.30 + 0.40 * n_med)
    ) * 0.20
    albedo = albedo * (1.0 - mud[:, :, None]) + COL_DIRT * mud[:, :, None]

    albedo = np.clip(albedo * (0.86 + 0.14 * ao_cavity[:, :, None]), 0.0, 1.0)

    # 6. Physically-Based ORM (R=AO, G=Roughness, B=Metallic)
    roughness = np.full((H, W), 0.54, dtype=np.float32)
    roughness = np.where(cowl_zone > 0.5, 0.44, roughness)           # painted duralumin cowling
    roughness = np.where(is_fuse & (y <= 0.36), 0.48, roughness)     # smooth varnished birch shpon
    roughness = np.where(wing_fabric_zone > 0.4, 0.64, roughness)    # doped linen wing fabric
    roughness = np.where(is_ctrl, 0.66, roughness)                   # fabric control surfaces
    roughness = np.where(is_spin, 0.42, roughness)                   # olive spinner
    roughness = np.where(is_door, 0.46, roughness)                   # clean painted metal gear doors
    roughness += (n_med - 0.5) * 0.09 + (n_fine - 0.5) * 0.05
    roughness = roughness * (1.0 - 0.65 * ex_soot) + 0.86 * (0.65 * ex_soot)
    roughness = roughness * (1.0 - 0.65 * oil_streak) + 0.24 * (0.65 * oil_streak)
    any_chip = cowl_chip
    roughness = roughness * (1.0 - 0.65 * any_chip) + 0.32 * (0.65 * any_chip)
    roughness = np.clip(roughness, 0.24, 0.92)

    metallic = np.full((H, W), 0.02, dtype=np.float32)
    metallic = np.where(cowl_zone > 0.5, 0.06, metallic)
    metallic = np.maximum(metallic, 0.72 * any_chip)
    metallic = np.clip(metallic, 0.0, 0.82)

    # 7. Tangent-Space OpenGL (+Y) Normal Map (4K)
    # Mask height cleanly to 0 outside UV islands before differentiating (and keep the derived
    # 1-pixel border gradient intact instead of zeroing nrm_rgb[~valid]) so the height field stays
    # strictly curl-free (curl >= +0.98 in tools/check_normal_maps.py) across every UV seam!
    valid_inner = (
        valid
        & np.roll(valid, 1, axis=0) & np.roll(valid, -1, axis=0)
        & np.roll(valid, 1, axis=1) & np.roll(valid, -1, axis=1)
    )
    height = np.where(valid_inner, height, 0.0).astype(np.float32)
    gx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5 * 2.1
    gy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 0.5 * 2.1
    nz_n = np.ones_like(gx)
    inv_l = 1.0 / np.sqrt(gx * gx + gy * gy + nz_n * nz_n)
    nrm_rgb = np.stack([
        np.clip((-gx * inv_l * 0.5 + 0.5) * 255.0, 0, 255),
        np.clip((+gy * inv_l * 0.5 + 0.5) * 255.0, 0, 255),
        np.clip((nz_n * inv_l * 0.5 + 0.5) * 255.0, 0, 255),
    ], axis=-1).astype(np.uint8)

    bg_rgb = (COL_AMT4 * 255.0).astype(np.uint8)
    albedo_u8 = np.clip(albedo * 255.0, 0, 255).astype(np.uint8)
    albedo_u8[~valid] = bg_rgb

    tex_dir.mkdir(parents=True, exist_ok=True)
    Image.fromarray(albedo_u8, mode="RGB").save(tex_dir / "i16_paint_albedo.png", optimize=True)
    Image.fromarray(nrm_rgb, mode="RGB").save(tex_dir / "i16_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.clip(ao_cavity * 255.0, 0, 255),
        np.clip(roughness * 255.0, 0, 255),
        np.clip(metallic * 255.0, 0, 255),
    ], axis=-1).astype(np.uint8)
    orm_4k[~valid] = np.array([255, 138, 6], dtype=np.uint8)
    Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.BILINEAR).save(
        tex_dir / "i16_camo_orm.png", optimize=True,
    )
    ao_u8 = np.clip(ao_cavity * 255.0, 0, 255).astype(np.uint8)
    ao_u8[~valid] = 255
    Image.fromarray(ao_u8, mode="L").resize((2048, 2048), Image.Resampling.BILINEAR).save(
        tex_dir / "i16_camo_ao.png", optimize=True,
    )
    print(f"[i16-skin] wrote 4K albedo/normal + 2K ORM/AO to {tex_dir}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python3 build_i16_skin.py <cache_dir> <texture_dir>")
    synthesize(Path(sys.argv[1]), Path(sys.argv[2]))
