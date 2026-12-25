"""4K photoreal PBR surface & paint synthesizer for the Polikarpov I-16 Type 24 ("Ishak").

100% original procedural textures (Protected ADR-0015; zero external image inputs).

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`i16_camo_ao.png`) baked by `build_i16.py` and writes:

    <texture_dir>/i16_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/i16_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/i16_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/i16_camo_ao.png        (2048x2048 cavity-enriched AO)

Historical Airframe Identity (1941-1942 VVS RKKA, Eastern Front Defence):
    Polikarpov I-16 Type 24, Tactical White '11' (with dark shadow outline),
    representative IAP defending Moscow / Leningrad, Autumn 1941:
    - Authentic 1941-42 VVS protective camouflage: AII Green / AMT-4 upper
      fuselage, wings, tailplane and vertical fin/rudder with soft weathered
      field tonal variation over AII Light Blue / AMT-7 undersides along a
      clean lower-flank demarcation
    - Authentic 1941-42 outlined VVS crimson Red Stars (thin black + white
      pin-outline) on upper and lower outer wings, rear fuselage flanks, and
      vertical fin/rudder
    - Crisp pure-vector non-mirrored White '11' tactical numeral with dark drop
      outline on both fuselage flanks ahead of the fuselage red star, reading
      cleanly left-to-right on BOTH port and starboard sides
    - Iconic Polikarpov I-16 mixed construction surface relief:
      * Stressed aluminium forward radial cowling (Y > +0.30) with circular
        panel seams, latch bands, Dzus fasteners, metallic edge chipping, and
        heavy Shvetsov M-63 9-cylinder radial exhaust & oil streaking
      * Smooth varnished birch-plywood monocoque (`shpon`) aft fuselage shell
      * Metal wing D-box leading edge transitioning into pronounced doped linen
        wing rib-taping relief aft of the front spar and across all fabric
        control surfaces (ailerons, elevators, rudder)
      * Wing-root non-skid walkway, yellow fuel-filler stencil ahead of open
        cockpit, 2x 20 mm ShVAK wing blast scorch & 2x 7.62 mm ShKAS cowl scorch.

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

COL_AMT4 = np.array([76, 98, 56], dtype=np.float32) / 255.0            # AII Green / AMT-4 base
COL_AMT4_DARK = np.array([54, 72, 42], dtype=np.float32) / 255.0       # Deep field olive-green mottle
COL_AMT4_FADE = np.array([96, 114, 72], dtype=np.float32) / 255.0      # Sun-chalked green upper
COL_AMT7 = np.array([112, 156, 178], dtype=np.float32) / 255.0         # AII Light Blue / AMT-7 underside
COL_AMT7_SHADE = np.array([92, 134, 156], dtype=np.float32) / 255.0    # Slightly weathered underside blue
COL_ANTIGLARE = np.array([42, 48, 36], dtype=np.float32) / 255.0       # Matte dark upper cowl anti-glare
COL_STAR_RED = np.array([186, 28, 24], dtype=np.float32) / 255.0       # VVS Crimson Star Red
COL_INSIG_WHITE = np.array([234, 232, 222], dtype=np.float32) / 255.0  # Tactical White
COL_STAR_BLACK = np.array([22, 24, 24], dtype=np.float32) / 255.0      # 1941 thin black star outline
COL_NUM_OUTLINE = np.array([24, 26, 24], dtype=np.float32) / 255.0     # Tactical numeral shadow outline
COL_METAL_CHIP = np.array([178, 184, 188], dtype=np.float32) / 255.0   # Exposed duralumin cowling chip
COL_PLY_WEAR = np.array([124, 102, 70], dtype=np.float32) / 255.0      # Warm varnished birch shpon wear
COL_WALKWAY = np.array([34, 36, 35], dtype=np.float32) / 255.0         # Wing-root walkway strip
COL_STENCIL_YEL = np.array([218, 184, 58], dtype=np.float32) / 255.0   # Fuel/oil cap ring yellow
COL_SOOT_DARK = np.array([16, 15, 14], dtype=np.float32) / 255.0       # Radial exhaust carbon soot
COL_SOOT_BROWN = np.array([56, 42, 28], dtype=np.float32) / 255.0      # Burnt radial exhaust halo
COL_OIL = np.array([18, 15, 10], dtype=np.float32) / 255.0             # Heavy M-63 radial oil streaking
COL_DIRT = np.array([86, 76, 60], dtype=np.float32) / 255.0            # Eastern Front grass/mud spray

# Authoritative I-16 Type 24 planform coordinates matching tools/blender/build_i16.py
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


# ---------------------------------------------------------------------------
# Fast Deterministic 3D Smooth Value Noise & 2D Sampling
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


# ---------------------------------------------------------------------------
# Pure-Vector 1941-42 VVS Outlined Red Star & Tactical White "11"
# ---------------------------------------------------------------------------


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
    r_white = radius_m * 0.935 * ppm
    r_red = radius_m * 0.825 * ppm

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
    """Draw a bold 1941 VVS stencil digit with Russian angled top serif."""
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
    """Return (white_core_mask, dark_outline_mask) for bold VVS fuselage tactical numerals."""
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

    dilated = img.filter(ImageFilter.MaxFilter(size=9))
    core_arr = np.asarray(img.filter(ImageFilter.GaussianBlur(radius=0.5)), dtype=np.float32) / 255.0
    out_arr = np.asarray(dilated.filter(ImageFilter.GaussianBlur(radius=0.7)), dtype=np.float32) / 255.0
    border_arr = np.clip(out_arr - core_arr, 0.0, 1.0)
    return core_arr, border_arr


# ---------------------------------------------------------------------------
# Main 4K PBR Texture Synthesis
# ---------------------------------------------------------------------------


def synthesize(cache_dir: Path, tex_dir: Path) -> None:
    pos = np.load(cache_dir / "pos.npy") - 20.0   # world (x, y, z)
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

    # Part tags from build_i16.py:
    #   0 = fuselage (aluminium forward radial cowl y > +0.30, birch shpon plywood aft y <= +0.30)
    #   1 = main wings + coves (duralumin D-box leading edge, linen fabric aft of spar)
    #   3 = horizontal tailplanes
    #   4 = vertical fin
    #   5 = fabric-covered control surfaces (ailerons, elevators, rudder)
    #   6 = spinner
    #   7 = landing gear doors / stowed covers (underside AMT-7)
    #   8 = inboard flaps (underside AMT-7)
    is_fuse = (tag == 0)
    is_wing = (tag == 1) | (tag == 8)
    is_tail = (tag == 3)
    is_fin = (tag == 4)
    is_ctrl = (tag == 5)
    is_spin = (tag == 6)
    is_door = (tag == 7)

    # Multi-scale deterministic weathering noise
    n_macro = value_noise_3d(x, y, z, 0.90, 17)
    n_med = value_noise_3d(x, y, z, 3.4, 31)
    n_fine = value_noise_3d(x, y, z, 15.0, 47)
    n_micro = value_noise_3d(x, y, z, 44.0, 61)

    # 1. Base 1941-42 VVS Protective Green (AII Green / AMT-4) over Light Blue (AII Blue / AMT-7)
    # Soft lower-flank demarcation rising slightly aft along the stubby fuselage
    demarc_z = -0.34 + 0.14 * smoothstep(-0.6, -3.6, y) - 0.10 * smoothstep(0.3, 1.4, y) + (n_med - 0.5) * 0.05
    upper_fuse = smoothstep(demarc_z - 0.070, demarc_z + 0.070, z)
    upper_wing = smoothstep(-0.18, 0.18, nz)
    is_rudder = is_ctrl & (ax < 0.22) & (y < -3.20)
    is_upper = np.where(
        is_fuse, upper_fuse,
        np.where(is_fin | is_rudder | is_spin, 1.0, np.where(is_door, 0.0, upper_wing)),
    )

    # Field-applied subtle dark olive-green blotching over AII Green / AMT-4 (Autumn 1941 defence!)
    wob = (n_macro - 0.5) * 0.25 + (n_med - 0.5) * 0.08
    yw = y + wob
    xw = x + wob * 0.6
    dark_mottle = np.clip(
        smoothstep(0.56, 0.78, value_noise_3d(xw, yw, z, 0.72, 1941)) * 0.55
        + smoothstep(0.62, 0.84, value_noise_3d(xw * 1.4, yw * 1.4, z, 1.25, 1942)) * 0.30,
        0.0, 0.75,
    )
    green_base = COL_AMT4 * (1.0 - 0.28 * n_macro[:, :, None]) + COL_AMT4_FADE * (0.28 * n_macro[:, :, None])
    upper_col = green_base * (1.0 - dark_mottle[:, :, None]) + COL_AMT4_DARK * dark_mottle[:, :, None]

    # Sun fading on upward-facing surfaces
    sun_fade = np.clip(nz, 0.0, 1.0) * (0.055 + 0.045 * n_med)
    upper_col = np.clip(upper_col + sun_fade[:, :, None] * np.array([0.08, 0.09, 0.06], dtype=np.float32), 0.0, 1.0)

    # Underside AII Light Blue / AMT-7
    lower_col = COL_AMT7 * (1.0 - 0.24 * n_med[:, :, None]) + COL_AMT7_SHADE * (0.24 * n_med[:, :, None])
    albedo = lower_col * (1.0 - is_upper[:, :, None]) + upper_col * is_upper[:, :, None]

    # 2. Matte Dark Anti-Glare Upper Cowling Deck ahead of Open Windscreen (Y = -0.80..+1.36)
    antiglare = (
        is_fuse.astype(np.float32)
        * smoothstep(0.35, 0.62, nz)
        * smoothstep(0.32, 0.22, ax)
        * smoothstep(-0.82, -0.72, y)
        * (1.0 - smoothstep(1.30, 1.42, y))
    )
    albedo = albedo * (1.0 - 0.55 * antiglare[:, :, None]) + COL_ANTIGLARE * (0.55 * antiglare[:, :, None])

    # 3. Spinner Paint: AMT-4 Green Base + Tactical White Nose Tip Band (Y > 1.66)
    spin_tip = is_spin.astype(np.float32) * smoothstep(1.65, 1.67, y)
    spin_base = is_spin.astype(np.float32) * (1.0 - spin_tip)
    albedo = albedo * (1.0 - spin_base[:, :, None]) + COL_AMT4 * spin_base[:, :, None]
    albedo = albedo * (1.0 - spin_tip[:, :, None]) + COL_INSIG_WHITE * spin_tip[:, :, None]

    # 4. Pure-Vector Historical Markings (1941-42 Outlined Red Stars + White "11" BOTH Flanks!)
    side_u_range = (-4.40, 1.90)
    side_v_range = (-0.80, 1.50)

    # 4a. Fuselage Flank Red Stars (centered Y = -2.72, Z = +0.06, R = 0.275 m)
    sf_r_img, sf_w_img, sf_k_img = rasterize_vvs_star_1941(-2.72, 0.06, 0.275, side_u_range, side_v_range, ppm=340)
    # 4b. Vertical Fin/Rudder Red Stars (centered Y = -3.72, Z = +0.86, R = 0.235 m)
    sn_r_img, sn_w_img, sn_k_img = rasterize_vvs_star_1941(-3.72, 0.86, 0.235, side_u_range, side_v_range, ppm=340)

    # 4c. White Tactical "11" ahead of Fuselage Star (Y ~ -1.96, Z = +0.07)
    # Starboard (+X, looking from right): nose is to RIGHT (+Y), reading L->R means
    # left '1' at smaller Y (-2.10), right '1' at larger Y (-1.84), mirror_u=False!
    # Port (-X, looking from left): nose is to LEFT (+Y), reading L->R means
    # left '1' at larger Y (-1.84), right '1' at smaller Y (-2.10), mirror_u=True!
    num_stbd_w, num_stbd_b = rasterize_vvs_tactical_number(
        "11", [-2.10, -1.84], 0.07, 0.40, 0.22, 0.058,
        side_u_range, side_v_range, ppm=340, mirror_u=False,
    )
    num_port_w, num_port_b = rasterize_vvs_tactical_number(
        "11", [-1.84, -2.10], 0.07, 0.40, 0.22, 0.058,
        side_u_range, side_v_range, ppm=340, mirror_u=True,
    )

    side_facing = smoothstep(0.36, 0.66, np.abs(nx))
    is_side_fus = is_fuse.astype(np.float32) * side_facing * (y < -1.45).astype(np.float32)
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

    # 4d. Outlined Red Stars on BOTH Upper and Lower Outer Wings (1941 early-war VVS I-16!)
    plan_u_range = (-4.60, 4.60)
    plan_v_range = (-1.50, 0.95)
    swl_r, swl_w, swl_k = rasterize_vvs_star_1941(-3.18, -0.10, 0.44, plan_u_range, plan_v_range, ppm=240)
    swr_r, swr_w, swr_k = rasterize_vvs_star_1941(+3.18, -0.10, 0.44, plan_u_range, plan_v_range, ppm=240)
    wing_star_zone = (is_wing | is_ctrl).astype(np.float32) * smoothstep(0.45, 0.75, np.abs(nz)) * (ax > 1.90)

    w_r = (sample_2d(swl_r, x, y, plan_u_range, plan_v_range) + sample_2d(swr_r, x, y, plan_u_range, plan_v_range)) * wing_star_zone
    w_w = (sample_2d(swl_w, x, y, plan_u_range, plan_v_range) + sample_2d(swr_w, x, y, plan_u_range, plan_v_range)) * wing_star_zone
    w_k = (sample_2d(swl_k, x, y, plan_u_range, plan_v_range) + sample_2d(swr_k, x, y, plan_u_range, plan_v_range)) * wing_star_zone

    tot_k = np.clip(sf_k + sn_k + w_k, 0.0, 1.0)
    tot_w = np.clip(sf_w + sn_w + w_w, 0.0, 1.0)
    tot_r = np.clip(sf_r + sn_r + w_r, 0.0, 1.0)

    albedo = albedo * (1.0 - n_border[:, :, None]) + COL_NUM_OUTLINE * n_border[:, :, None]
    albedo = albedo * (1.0 - n_white[:, :, None]) + COL_INSIG_WHITE * n_white[:, :, None]
    albedo = albedo * (1.0 - tot_k[:, :, None]) + COL_STAR_BLACK * tot_k[:, :, None]
    albedo = albedo * (1.0 - tot_w[:, :, None]) + COL_INSIG_WHITE * tot_w[:, :, None]
    albedo = albedo * (1.0 - tot_r[:, :, None]) + COL_STAR_RED * tot_r[:, :, None]

    # 5. Wing-Root Non-Skid Walkway Strips & Fuel-Filler Yellow Stencil
    walkway = (
        is_wing.astype(np.float32)
        * smoothstep(0.55, 0.80, nz)
        * smoothstep(0.62, 0.66, ax) * (1.0 - smoothstep(1.06, 1.10, ax))
        * smoothstep(-1.26, -1.18, y) * (1.0 - smoothstep(-0.20, -0.12, y))
    )
    albedo = albedo * (1.0 - 0.76 * walkway[:, :, None]) + COL_WALKWAY * (0.76 * walkway[:, :, None])

    # Yellow fuel filler cap ring on upper forward fuselage tank ahead of windscreen (X=0.0, Y=-0.15)
    fuel_d = np.hypot(x - 0.0, y - (-0.15))
    fuel_ring = is_fuse.astype(np.float32) * smoothstep(0.60, 0.85, nz) * np.exp(-((fuel_d - 0.052) / 0.008) ** 2)
    albedo = albedo * (1.0 - 0.85 * fuel_ring[:, :, None]) + COL_STENCIL_YEL * (0.85 * fuel_ring[:, :, None])

    # 6. Authentic Polikarpov I-16 Mixed Construction Relief (Metal Cowl + Shpon Plywood + Linen Wing Ribs!)
    seam_mask = np.zeros((H, W), dtype=np.float32)

    # 6a. Aluminium forward barrel cowling circumferential panel seams & Dzus latches (Y > +0.30)
    cowl_zone = (is_fuse & (y > 0.28) & (y < 1.48)).astype(np.float32)
    for sy in (1.36, 1.14, 0.78, 0.46, 0.30):
        seam_mask = np.maximum(seam_mask, np.exp(-((y - sy) / 0.006) ** 2) * is_fuse)

    ang_cowl = np.arctan2(z, x)
    for a_deg in (-160, -120, -80, -40, 0, 40, 80, 120, 160):
        da = np.abs(np.arctan2(np.sin(ang_cowl - math.radians(a_deg)), np.cos(ang_cowl - math.radians(a_deg))))
        seam_mask = np.maximum(seam_mask, 0.82 * np.exp(-((da / 0.014) ** 2)) * cowl_zone)

    # Aft fuselage moulded birch shpon plywood: very subtle longitudinal/ring fairing joints
    for sy in (-0.30, -1.55, -2.55, -3.40):
        seam_mask = np.maximum(seam_mask, 0.38 * np.exp(-((y - sy) / 0.008) ** 2) * is_fuse)

    # 6b. Wing chordwise metal D-box + pronounced doped linen rib-taping relief aft of front spar!
    w_le = np.interp(ax, _WING_X, _WING_LE_Y)
    w_te = np.interp(ax, _WING_X, _WING_TE_Y)
    w_chord = np.maximum(0.15, w_le - w_te)
    w_frac = np.clip((w_le - y) / w_chord, 0.0, 1.0)

    # Metal D-box leading edge seam (w_frac = 0.28) + rear spar line (0.68) + wing center-section joint (|X|=1.25)
    for cf, wt in ((0.28, 0.95), (0.68, 0.75)):
        w_line = np.exp(-(((w_frac - cf) * w_chord) / 0.006) ** 2) * is_wing * (ax > 0.60)
        seam_mask = np.maximum(seam_mask, w_line * wt)
    for rx in (1.25, 2.05, 2.85, 3.65, 4.15):
        seam_mask = np.maximum(seam_mask, 0.65 * np.exp(-((ax - rx) / 0.007) ** 2) * is_wing * (w_frac < 0.32))

    # ShVAK wing cannon access hatch panel (|X| = 1.32..1.66, w_frac = 0.08..0.46)
    gun_hatch = (
        (np.exp(-((ax - 1.32) / 0.006) ** 2) + np.exp(-((ax - 1.66) / 0.006) ** 2))
        * (w_frac > 0.08) * (w_frac < 0.46)
        + (np.exp(-(((w_frac - 0.08) * w_chord) / 0.006) ** 2) + np.exp(-(((w_frac - 0.46) * w_chord) / 0.006) ** 2))
        * (ax > 1.32) * (ax < 1.66)
    ) * is_wing
    seam_mask = np.maximum(seam_mask, np.clip(gun_hatch, 0.0, 1.0) * 0.85)

    # Tailplane spar seam
    t_le = np.interp(ax, _TAIL_X, _TAIL_LE_Y)
    t_te = np.interp(ax, _TAIL_X, _TAIL_TE_Y)
    t_chord = np.maximum(0.15, t_le - t_te)
    t_frac = np.clip((t_le - y) / t_chord, 0.0, 1.0)
    seam_mask = np.maximum(seam_mask, 0.72 * np.exp(-(((t_frac - 0.36) * t_chord) / 0.006) ** 2) * is_tail)

    # Dzus fasteners on metal radial cowling
    dzus_v = (np.sin(ang_cowl * 27.0) ** 24) * (
        np.exp(-((y - 1.14) / 0.022) ** 2)
        + np.exp(-((y - 0.78) / 0.022) ** 2)
        + np.exp(-((y - 0.30) / 0.022) ** 2)
    ) * cowl_zone

    # Iconic Polikarpov I-16 doped linen wing rib-taping & scalloped fabric relief!
    # Pronounced chordwise raised rib tapes every 0.17 m outboard of center section (|X| > 1.25) aft of D-box (w_frac > 0.28)
    wing_fabric_zone = is_wing.astype(np.float32) * smoothstep(1.18, 1.32, ax) * smoothstep(0.24, 0.32, w_frac) * (1.0 - smoothstep(4.10, 4.35, ax))
    rib_phase = np.cos(ax * math.tau / 0.175)
    rib_tape = np.power(np.clip(rib_phase, 0.0, 1.0), 10.0) * 0.42 + 0.18 * rib_phase
    # Control surface fabric ribs (ailerons, elevators, rudder)
    ctrl_rib_wing = np.cos(ax * math.tau / 0.155) * (z < 0.10) * is_ctrl
    ctrl_rib_rud = np.cos(z * math.tau / 0.135) * (y < -3.45) * (ax < 0.12) * is_ctrl
    # Tailplane fabric ribs
    tail_rib = np.cos(ax * math.tau / 0.160) * smoothstep(0.32, 0.42, t_frac) * is_tail

    fabric_relief = 0.34 * rib_tape * wing_fabric_zone + 0.26 * (ctrl_rib_wing + ctrl_rib_rud) + 0.20 * tail_rib

    # Subtle albedo rib-tape highlight/shade on linen wing skin so ribs catch raking sunlight naturally!
    albedo = np.clip(albedo * (1.0 + 0.045 * rib_phase[:, :, None] * wing_fabric_zone[:, :, None]), 0.0, 1.0)

    height = (
        -0.78 * seam_mask
        - 0.28 * dzus_v
        + fabric_relief
        + 0.07 * (n_fine - 0.5) * (1.0 - 0.5 * is_fuse)
        + 0.035 * (n_micro - 0.5)
    )

    albedo = albedo * (1.0 - 0.24 * seam_mask[:, :, None])
    ao_cavity = np.clip(ao * (1.0 - 0.28 * seam_mask), 0.18, 1.0)

    # 7. Weathering: 9-Cylinder M-63 Radial Exhaust Oil & Soot Streaking, Gun Blast & Chipping
    # 7a. Radial exhaust soot plumes trailing aft from cowl rear ports (Y = +0.55) along flanks & belly
    ex_dy = np.clip(0.58 - y, 0.0, 2.5)
    ex_valid = ((y < 0.62) & (y > -1.90) & (ax > 0.28)).astype(np.float32)
    # 3 distinct radial port bands on each side (upper Z=+0.45, mid Z=+0.08, lower Z=-0.34)
    ex_u = np.exp(-((z - (0.44 - 0.05 * ex_dy)) / (0.11 + 0.07 * ex_dy)) ** 2)
    ex_m = np.exp(-((z - (0.08 - 0.04 * ex_dy)) / (0.13 + 0.08 * ex_dy)) ** 2)
    ex_l = np.exp(-((z - (-0.34 - 0.03 * ex_dy)) / (0.14 + 0.09 * ex_dy)) ** 2)
    ex_profile = np.maximum.reduce([ex_u * 0.78, ex_m * 0.95, ex_l * 0.88]) * np.exp(-ex_dy / 0.95) * ex_valid * (is_fuse | is_wing)
    ex_soot = np.clip(ex_profile * (0.65 + 0.48 * n_med), 0.0, 0.80)
    albedo = albedo * (1.0 - ex_soot[:, :, None]) + COL_SOOT_BROWN * (0.50 * ex_soot[:, :, None]) + COL_SOOT_DARK * (0.50 * ex_soot[:, :, None])

    # 7b. Heavy Shvetsov M-63 lower cowling & belly radial oil seepage streaks
    oil_dy = np.clip(0.65 - y, 0.0, 2.8)
    oil_streak = (
        is_fuse.astype(np.float32)
        * (z < -0.38) * (y < 0.70) * (y > -2.10)
        * np.exp(-(ax / (0.34 + 0.06 * oil_dy)) ** 2)
        * np.exp(-oil_dy / 1.35)
        * smoothstep(0.40, 0.80, n_fine)
    ) * 0.62
    albedo = albedo * (1.0 - oil_streak[:, :, None]) + COL_OIL * oil_streak[:, :, None]

    # 7c. 2x 20 mm ShVAK Wing Cannon & 2x 7.62 mm ShKAS Cowl Blast Scorching
    shvak_dy = np.clip(0.86 - y, 0.0, 0.55)
    shvak_dx = np.abs(ax - 1.492)
    shvak_scorch = (
        is_wing.astype(np.float32)
        * (y <= 0.88) * (y > 0.30)
        * np.exp(-(shvak_dx / (0.055 + 0.07 * shvak_dy)) ** 2)
        * np.exp(-shvak_dy / 0.26)
    ) * 0.58
    shkas_dy = np.clip(y - 0.96, 0.0, 0.44)
    shkas_dx = np.abs(ax - 0.170)
    shkas_scorch = (
        is_fuse.astype(np.float32)
        * (y >= 0.94) * (y < 1.42) * (z > 0.50)
        * np.exp(-(shkas_dx / (0.036 + 0.05 * shkas_dy)) ** 2)
        * np.exp(-shkas_dy / 0.22)
    ) * 0.58
    gun_scorch = np.clip(shvak_scorch + shkas_scorch, 0.0, 0.75)
    albedo = albedo * (1.0 - gun_scorch[:, :, None]) + COL_SOOT_DARK * gun_scorch[:, :, None]

    # 7d. Duralumin Chipping on Barrel Cowling + Wing Leading Edge + Cockpit Sill Wear
    cowl_chip = cowl_zone * (seam_mask > 0.26).astype(np.float32) * smoothstep(0.65, 0.82, n_fine) * 0.72
    le_chip = is_wing.astype(np.float32) * (w_frac < 0.05) * smoothstep(0.66, 0.85, n_fine) * 0.48
    root_chip = (
        is_wing.astype(np.float32)
        * smoothstep(0.55, 0.80, nz)
        * smoothstep(0.60, 0.66, ax) * (1.0 - smoothstep(1.08, 1.16, ax))
        * smoothstep(-1.26, -1.14, y) * (1.0 - smoothstep(-0.18, -0.06, y))
        * smoothstep(0.72, 0.87, n_micro)
        * 0.45
    )
    ply_wear = (
        is_fuse.astype(np.float32)
        * (y < -0.75) * (y > -1.55) * (z > 0.36) * (ax > 0.22) * (ax < 0.44)
        * smoothstep(0.62, 0.84, n_fine)
        * 0.40
    )
    albedo = albedo * (1.0 - cowl_chip[:, :, None]) + COL_METAL_CHIP * cowl_chip[:, :, None]
    albedo = albedo * (1.0 - le_chip[:, :, None]) + COL_METAL_CHIP * le_chip[:, :, None]
    albedo = albedo * (1.0 - root_chip[:, :, None]) + COL_METAL_CHIP * root_chip[:, :, None]
    albedo = albedo * (1.0 - ply_wear[:, :, None]) + COL_PLY_WEAR * ply_wear[:, :, None]

    # Airfield grass/mud spray behind narrow-track main wheels (|X|=0.97) on inner lower wing & lower gear doors
    mud = (
        is_wing.astype(np.float32)
        * smoothstep(-0.45, -0.75, nz)
        * np.exp(-((ax - 0.97) / 0.34) ** 2)
        * smoothstep(0.40, 0.05, y) * (1.0 - smoothstep(-1.15, -1.35, y))
        * (0.38 + 0.45 * n_med)
    ) * 0.35
    door_mud = (
        is_door.astype(np.float32)
        * smoothstep(-0.95, -1.55, z)
        * (0.30 + 0.50 * n_med)
    ) * 0.38
    door_seam = is_door.astype(np.float32) * (
        np.exp(-((z - (-1.10)) / 0.008) ** 2) + np.exp(-((y - 0.55) / 0.008) ** 2)
    ) * 0.45
    seam_mask = np.maximum(seam_mask, door_seam)
    albedo = albedo * (1.0 - np.clip(mud + door_mud, 0.0, 0.65)[:, :, None]) + COL_DIRT * np.clip(mud + door_mud, 0.0, 0.65)[:, :, None]

    albedo = np.clip(albedo * (0.85 + 0.15 * ao_cavity[:, :, None]), 0.0, 1.0)

    # 8. Physically-Based ORM (R=AO, G=Roughness, B=Metallic)
    roughness = np.full((H, W), 0.56, dtype=np.float32)
    roughness = np.where(cowl_zone > 0.5, 0.46, roughness)                # painted aluminium barrel cowl
    roughness = np.where(is_fuse & (y <= 0.30), 0.50, roughness)          # varnished birch shpon fuselage
    roughness = np.where(wing_fabric_zone > 0.4, 0.66, roughness)         # matte doped linen wing fabric
    roughness = np.where(is_ctrl, 0.68, roughness)                        # fabric control surfaces
    roughness = np.where(is_spin, 0.40, roughness)                        # smooth spinner cone
    roughness += (n_med - 0.5) * 0.11 + (n_fine - 0.5) * 0.06
    roughness = roughness * (1.0 - 0.55 * antiglare) + 0.85 * (0.55 * antiglare)
    roughness = roughness * (1.0 - 0.65 * ex_soot) + 0.86 * (0.65 * ex_soot)
    roughness = roughness * (1.0 - 0.72 * walkway) + 0.88 * (0.72 * walkway)
    roughness = roughness * (1.0 - 0.70 * oil_streak) + 0.22 * (0.70 * oil_streak)
    any_chip = np.maximum.reduce([cowl_chip, le_chip, root_chip])
    roughness = roughness * (1.0 - 0.75 * any_chip) + 0.26 * (0.75 * any_chip)
    roughness = np.clip(roughness, 0.18, 0.94)

    metallic = np.full((H, W), 0.02, dtype=np.float32)
    metallic = np.where(cowl_zone > 0.5, 0.10, metallic)
    metallic = np.maximum(metallic, 0.84 * any_chip)
    metallic = np.clip(metallic, 0.0, 0.92)

    # 9. Tangent-Space OpenGL (+Y) Normal Map (4K)
    gx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5 * 2.2
    gy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 0.5 * 2.2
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
    nrm_rgb[~valid] = np.array([128, 128, 255], dtype=np.uint8)

    tex_dir.mkdir(parents=True, exist_ok=True)
    Image.fromarray(albedo_u8, mode="RGB").save(tex_dir / "i16_paint_albedo.png", optimize=True)
    Image.fromarray(nrm_rgb, mode="RGB").save(tex_dir / "i16_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.clip(ao_cavity * 255.0, 0, 255),
        np.clip(roughness * 255.0, 0, 255),
        np.clip(metallic * 255.0, 0, 255),
    ], axis=-1).astype(np.uint8)
    orm_4k[~valid] = np.array([255, 142, 6], dtype=np.uint8)
    Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS).save(
        tex_dir / "i16_camo_orm.png", optimize=True,
    )
    ao_u8 = np.clip(ao_cavity * 255.0, 0, 255).astype(np.uint8)
    ao_u8[~valid] = 255
    Image.fromarray(ao_u8, mode="L").resize((2048, 2048), Image.Resampling.LANCZOS).save(
        tex_dir / "i16_camo_ao.png", optimize=True,
    )
    print(f"[i16-skin] wrote 4K albedo/normal + 2K ORM/AO to {tex_dir}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python3 build_i16_skin.py <cache_dir> <texture_dir>")
    synthesize(Path(sys.argv[1]), Path(sys.argv[2]))
