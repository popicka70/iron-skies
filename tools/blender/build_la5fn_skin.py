"""4K photoreal PBR surface & paint synthesizer for the Lavochkin La-5FN.

100% original procedural textures (Protected ADR-0015; zero external image inputs).

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`la5fn_camo_ao.png`) baked by `build_la5fn.py` and writes:

    <texture_dir>/la5fn_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/la5fn_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/la5fn_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/la5fn_camo_ao.png        (2048x2048 cavity-enriched AO)

Historical Airframe Identity (Summer 1944, VVS RKKA, Eastern Front):
    Lavochkin La-5FN, Tactical White '14' (with dark shadow outline),
    representative Guards Fighter Aviation Regiment (GvIAP), Summer 1944
    (Operation Bagration / Belarus–Poland offensive):
    - Authentic NKAP August 1943 VVS air-superiority two-tone grey camouflage:
      AMT-11 Blue-Grey and AMT-12 Dark Grey soft-edged disruptive pattern over
      upper surfaces and upper flanks, over AMT-7 Light Blue undersides along
      a soft lower-flank demarcation
    - Authentic 1943-45 VVS national insignia: crisp pure-vector crimson Red
      Stars with white inner border and thin red outer pin-border on both rear
      fuselage flanks, vertical fin/rudder, and UNDERWINGS ONLY (no upper-wing
      stars per 1943-45 VVS directive)
    - Crisp pure-vector non-mirrored White '14' tactical numeral with dark drop
      outline on both fuselage flanks ahead of the red star, reading cleanly
      left-to-right on BOTH port and starboard sides
    - Guards tactical white spinner nose cap with AMT-11 base, white vertical
      fin tip stripe, and matte anti-glare dark grey forward upper cowling deck
    - Authentic Lavochkin mixed-construction surface relief: stressed duralumin
      forward cowling & panels with flush Dzus fasteners + stainless side
      exhaust heat-shield plates, smoother doped delta-drevesina (laminated
      birch plywood) monocoque rear fuselage & wing skins, automatic leading-
      edge metal wing slats, subtle fabric rib scalloping on ailerons/elevators/
      rudder, twin ASh-82FN side exhaust soot plumes, chin oil-cooler seepage,
      and 2x 20 mm ShVAK cowl blast scorching.

Usage:
    python3 tools/blender/build_la5fn_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# ---------------------------------------------------------------------------
# Calibrated 1944 VVS RKKA NKAP AMT-11 / AMT-12 / AMT-7 Colours
# ---------------------------------------------------------------------------

COL_AMT11 = np.array([124, 136, 146], dtype=np.float32) / 255.0        # AMT-11 Blue-Grey (crisp 1943 NKAP contrast)
COL_AMT11_FADE = np.array([140, 150, 158], dtype=np.float32) / 255.0   # Sun-chalked AMT-11
COL_AMT12 = np.array([66, 72, 76], dtype=np.float32) / 255.0           # AMT-12 Dark Grey
COL_AMT12_FADE = np.array([80, 86, 90], dtype=np.float32) / 255.0      # Sun-weathered AMT-12
COL_AMT7 = np.array([120, 168, 192], dtype=np.float32) / 255.0         # AMT-7 Light Blue underside
COL_AMT7_SHADE = np.array([102, 148, 172], dtype=np.float32) / 255.0   # Slightly weathered AMT-7
COL_ANTIGLARE = np.array([48, 52, 55], dtype=np.float32) / 255.0       # Matte dark cowl top anti-glare
COL_STAR_RED = np.array([182, 30, 26], dtype=np.float32) / 255.0       # VVS Crimson Star Red
COL_INSIG_WHITE = np.array([234, 232, 224], dtype=np.float32) / 255.0  # VVS Insignia & Tactical White
COL_NUM_OUTLINE = np.array([28, 30, 32], dtype=np.float32) / 255.0     # Tactical numeral shadow border
COL_HEAT_SHIELD = np.array([104, 102, 98], dtype=np.float32) / 255.0   # Weathered heat-oxidized steel plate behind exhausts
COL_METAL_CHIP = np.array([164, 170, 176], dtype=np.float32) / 255.0   # Exposed duralumin cowling chip
COL_PLY_WEAR = np.array([112, 100, 78], dtype=np.float32) / 255.0      # Subtle warm birch plywood/putty wear
COL_WALKWAY = np.array([50, 53, 55], dtype=np.float32) / 255.0         # Wing-root walkway strip
COL_STENCIL_RED = np.array([166, 36, 30], dtype=np.float32) / 255.0    # Warning stencil red
COL_STENCIL_YEL = np.array([218, 184, 62], dtype=np.float32) / 255.0   # Fuel/oil cap ring yellow
COL_SOOT_DARK = np.array([17, 16, 15], dtype=np.float32) / 255.0       # ASh-82FN charcoal exhaust soot
COL_SOOT_BROWN = np.array([58, 44, 30], dtype=np.float32) / 255.0      # Burnt exhaust carbon halo
COL_SOOT_LEAD = np.array([96, 92, 84], dtype=np.float32) / 255.0       # Pale leaded-fuel exhaust core
COL_OIL = np.array([20, 17, 12], dtype=np.float32) / 255.0             # Radial oil & grease streaks
COL_DIRT = np.array([84, 76, 62], dtype=np.float32) / 255.0            # Eastern Front airfield mud/dust

# Authoritative La-5FN planform coordinates matching tools/blender/build_la5fn.py
SPAN_HALF = 4.900
TAIL_SPAN_HALF = 1.660

_WING_X = np.array(
    [0.00, 0.55, 0.70, 0.90, 1.20, 1.50, 1.80, 2.20, 2.50, 2.80, 3.20, 3.60, 4.00, 4.40, 4.65, 4.90],
    dtype=np.float32,
)
_WING_LE_Y = np.array(
    [1.18, 1.12, 0.95, 0.77, 0.70, 0.66, 0.63, 0.59, 0.57, 0.54, 0.51, 0.47, 0.42, 0.38, 0.32, 0.08],
    dtype=np.float32,
)
_WING_TE_Y = np.array(
    [-1.76, -1.72, -1.66, -1.61, -1.54, -1.47, -1.40, -1.30, -1.24, -1.17, -1.08, -0.97, -0.85, -0.68, -0.48, -0.14],
    dtype=np.float32,
)

# Side plate behind the exhaust flap and the seams of the engine cowling, measured on two side drawings.
PLATE_Y = (-0.22, 0.75)
PLATE_Z = (-0.20, 0.42)
COWL_RING_Y = (1.80, 1.07)      # nose ring to side panel, side panel to exhaust bay
COWL_SPLIT_Z = (0.085, -0.55)   # side panel: upper to lower half, lower half to belly
NOSE_SPLIT_Z = 0.145
BAY_LINE_Z = 0.43               # riveted line above the exhaust bay
LOUVRES = ((-0.13, 0.33), (-0.13, 0.13), (-0.13, -0.04))

_TAIL_X = np.array([0.00, 0.30, 0.60, 0.90, 1.20, 1.50, 1.66], dtype=np.float32)
_TAIL_LE_Y = np.array([-4.05, -4.10, -4.23, -4.37, -4.50, -4.65, -4.78], dtype=np.float32)
_TAIL_TE_Y = np.array([-5.43, -5.43, -5.43, -5.40, -5.35, -5.21, -5.04], dtype=np.float32)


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
# Pure-Vector 1943-45 VVS Red Star (with White & Red Pin-Borders) & Numerals
# ---------------------------------------------------------------------------


def _star_polygon(cx: float, cy: float, r_outer: float) -> list[tuple[float, float]]:
    r_inner = r_outer * math.sin(math.radians(18.0)) / math.sin(math.radians(54.0))
    pts = []
    for i in range(10):
        ang = -math.pi * 0.5 + i * math.pi / 5.0
        r = r_outer if (i % 2 == 0) else r_inner
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    return pts


def rasterize_vvs_star(
    cx_m: float,
    cy_m: float,
    radius_m: float,
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 340,
) -> tuple[np.ndarray, np.ndarray]:
    """Return (red_mask, white_mask) for a 1943-45 VVS Red Star (white border + thin red outer rim)."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    cx = (cx_m - u0) * ppm
    cy = (v1 - cy_m) * ppm
    r_outer_red = radius_m * ppm
    r_white = radius_m * 0.945 * ppm
    r_inner_red = radius_m * 0.785 * ppm

    # Render at 2x supersampling for razor-sharp star tips
    img_r = Image.new("L", (W * 2, H * 2), 0)
    img_w = Image.new("L", (W * 2, H * 2), 0)
    dr = ImageDraw.Draw(img_r)
    dw = ImageDraw.Draw(img_w)

    # Outer red pin-border
    dr.polygon(_star_polygon(cx * 2, cy * 2, r_outer_red * 2), fill=255)
    # White intermediate star
    dw.polygon(_star_polygon(cx * 2, cy * 2, r_white * 2), fill=255)
    dr.polygon(_star_polygon(cx * 2, cy * 2, r_white * 2), fill=0)
    # Inner crimson star core
    dr.polygon(_star_polygon(cx * 2, cy * 2, r_inner_red * 2), fill=255)
    dw.polygon(_star_polygon(cx * 2, cy * 2, r_inner_red * 2), fill=0)

    arr_r = np.asarray(img_r.resize((W, H), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    arr_w = np.asarray(img_w.resize((W, H), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    return arr_r, arr_w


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
    """Draw a bold 1944 VVS stencil tactical digit (chamfered military block)."""
    s = stroke
    x1 = x0 + w
    y1 = y0 + h
    ym = 0.5 * (y0 + y1)

    if ch == "1":
        # Bold right-aligned vertical stem + classic Russian diagonal top serif
        stem_x0 = x0 + w * 0.42
        stem_x1 = stem_x0 + s * 1.05
        draw.rectangle([stem_x0, y0, stem_x1, y1], fill=fill)
        draw.polygon([
            (stem_x0, y0), (stem_x1 * 0.5 + stem_x0 * 0.5, y0),
            (x0 + w * 0.08, y0 + h * 0.28), (x0 + w * 0.08, y0 + h * 0.42),
            (stem_x0, y0 + h * 0.22),
        ], fill=fill)
        # Subtle bottom foot
        draw.rectangle([x0 + w * 0.22, y1 - s * 0.72, x1 - w * 0.10, y1], fill=fill)
    elif ch == "4":
        # Classic VVS angular 4 with diagonal top stroke, full horizontal crossbar, heavy vertical leg
        leg_x0 = x0 + w * 0.56
        leg_x1 = leg_x0 + s * 1.05
        bar_y0 = ym + h * 0.04
        bar_y1 = bar_y0 + s * 0.96
        draw.polygon([
            (leg_x0, y0), (leg_x1, y0),
            (x0 + s * 1.02, bar_y1), (x0, bar_y1), (x0, bar_y0),
        ], fill=fill)
        draw.rectangle([x0, bar_y0, x1, bar_y1], fill=fill)
        draw.rectangle([leg_x0, y0, leg_x1, y1], fill=fill)


def rasterize_vvs_tactical_number(
    text: str,
    u_centers_m: list[float],
    v_center_m: float,
    height_m: float,
    width_m: float,
    stroke_m: float,
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 320,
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
    pad = 10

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
        x_paste = cx - (gw + 2 * pad) // 2
        y_paste = cy - (gh + 2 * pad) // 2
        img.paste(glyph, (x_paste, y_paste), glyph)

    # Crisp dark drop/outline border around the white digits
    dilated = img.filter(ImageFilter.MaxFilter(size=9))
    core_arr = np.asarray(img.filter(ImageFilter.GaussianBlur(radius=0.5)), dtype=np.float32) / 255.0
    out_arr = np.asarray(dilated.filter(ImageFilter.GaussianBlur(radius=0.7)), dtype=np.float32) / 255.0
    border_arr = np.clip(out_arr - core_arr, 0.0, 1.0)
    return core_arr, border_arr


# ---------------------------------------------------------------------------
# NKAP 1943 AMT-11 / AMT-12 Disruptive Camouflage Mask (Plan + Sides)
# ---------------------------------------------------------------------------


def vvs_camo_dark_mask(x: np.ndarray, y: np.ndarray, z: np.ndarray) -> np.ndarray:
    """Authentic 1943 NKAP VVS sweeping AMT-12 Dark Grey bands over AMT-11 Blue-Grey base."""
    # Gentle airbrush edge wobble
    wob = (value_noise_3d(x, y, z, 1.8, 301) - 0.5) * 0.24 + (value_noise_3d(x, y, z, 4.5, 307) - 0.5) * 0.08
    yw = y + wob
    xw = x + wob * 0.65

    # Diagonal sweeping bands across fuselage & wings (classic Lavochkin factory pattern)
    # 1. Forward cowling / starboard inner wing / fuselage diagonal band
    b1 = smoothstep(-0.35, 0.35, (yw - 1.35 + 0.38 * xw)) * (1.0 - smoothstep(-0.25, 0.25, (yw - 2.35 + 0.20 * xw)))
    # 2. Mid-wing / port outer wing & canopy flank sweeping dark band
    b2 = smoothstep(-0.30, 0.30, (yw + 0.55 - 0.34 * xw)) * (1.0 - smoothstep(-0.28, 0.28, (yw - 0.55 - 0.26 * xw)))
    # 3. Outer starboard wing tip dark patch
    b3 = smoothstep(2.15, 2.75, xw) * smoothstep(-1.15, -0.55, yw) * (1.0 - smoothstep(0.10, 0.58, yw))
    # 4. Outer port wing leading-edge dark sweep
    b4 = smoothstep(-2.45, -3.15, xw) * smoothstep(-0.20, 0.30, yw)
    # 5. Aft fuselage diagonal dark band sweeping across spine & flanks ahead of tailplane
    b5 = smoothstep(-3.85, -3.25, yw + 0.25 * xw) * (1.0 - smoothstep(-2.55, -1.95, yw + 0.22 * xw))
    # 6. Fin and rudder: one dark field over both, as in the period photographs
    b6 = smoothstep(-4.05, -4.45, yw) * smoothstep(0.32, 0.72, z + 0.15 * xw)
    b7 = smoothstep(-4.95, -4.45, yw) * (1.0 - smoothstep(-0.10, 0.55, xw)) * smoothstep(0.25, 0.45, z)

    m = np.maximum.reduce([b1, b2, b3, b4, b5, b6, b7])
    return np.clip(m, 0.0, 1.0)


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
    ny = nrm[:, :, 1]
    nz = nrm[:, :, 2]
    ax = np.abs(x)

    # Load 2K Cycles AO and upsample to 4K
    ao_src = cache_dir / "ao_raw.png"
    if not ao_src.exists():
        ao_src = tex_dir / "la5fn_camo_ao.png"
    ao_img = Image.open(ao_src).convert("L").resize((W, H), Image.Resampling.BILINEAR)
    ao = np.asarray(ao_img, dtype=np.float32) / 255.0

    # Part tags from build_la5fn.py:
    #   0 = fuselage (forward metal cowl y>0.55, rear delta-drevesina plywood y<=0.55)
    #   1 = main wings + coves
    #   3 = tailplanes
    #   2 = rudder (fabric-covered, painted with the fin)
    #   4 = vertical fin
    #   5 = fabric-covered control surfaces (ailerons, elevators)
    #   6 = spinner
    #   7 = landing gear doors (underside AMT-7)
    #   8 = flaps (underside AMT-7 / inner)
    #   9 = exhaust flap plates on the cowling sides
    is_flap = (tag == 9)
    is_fuse = (tag == 0) | is_flap
    is_wing = (tag == 1) | (tag == 8)
    is_tail = (tag == 3)
    is_fin = (tag == 4) | (tag == 2)
    is_ctrl = (tag == 5) | (tag == 2)
    is_spin = (tag == 6)
    is_door = (tag == 7)

    # Multi-scale deterministic weathering noise
    n_macro = value_noise_3d(x, y, z, 0.85, 11)
    n_med = value_noise_3d(x, y, z, 3.2, 23)
    n_fine = value_noise_3d(x, y, z, 14.0, 37)
    n_micro = value_noise_3d(x, y, z, 42.0, 53)

    # 1. Base VVS NKAP 1943 Camouflage: AMT-11 Blue-Grey + AMT-12 Dark Grey over AMT-7 Light Blue
    # Lower fuselage demarcation sweeps smoothly up along the aft fuselage beneath the tailplane to
    # the rudder heel (UMMC White 14 side profile & Mayorov White 52 wartime photo).
    demarc_z = (
        -0.22
        + 0.34 * smoothstep(-1.4, -4.6, y)
        + 0.24 * smoothstep(-4.3, -5.6, y)
        - 0.14 * smoothstep(0.6, 2.1, y)
        + (n_med - 0.5) * 0.05
    )
    upper_fuse = smoothstep(demarc_z - 0.065, demarc_z + 0.065, z)
    upper_fin = smoothstep(0.18, 0.32, z)  # AMT-7 light blue extends cleanly along rudder heel
    upper_wing = smoothstep(-0.18, 0.18, nz)
    is_upper = np.where(is_fuse, upper_fuse, np.where(is_fin, upper_fin, np.where(is_spin, 1.0, np.where(is_door, 0.0, upper_wing))))

    # Soft-edged AMT-12 dark grey disruptive pattern
    dark_pat = vvs_camo_dark_mask(x, y, z)
    amt11 = COL_AMT11 * (1.0 - 0.30 * n_macro[:, :, None]) + COL_AMT11_FADE * (0.30 * n_macro[:, :, None])
    amt12 = COL_AMT12 * (1.0 - 0.26 * n_macro[:, :, None]) + COL_AMT12_FADE * (0.26 * n_macro[:, :, None])
    upper_col = amt11 * (1.0 - dark_pat[:, :, None]) + amt12 * dark_pat[:, :, None]

    # Sun-fading on upward-facing dorsal/upper-wing surfaces
    sun_fade = np.clip(nz, 0.0, 1.0) * (0.06 + 0.05 * n_med)
    upper_col = np.clip(upper_col + sun_fade[:, :, None] * np.array([0.08, 0.09, 0.10], dtype=np.float32), 0.0, 1.0)

    # Underside AMT-7 Light Blue with subtle oil-streaked tonal variation
    lower_col = COL_AMT7 * (1.0 - 0.25 * n_med[:, :, None]) + COL_AMT7_SHADE * (0.25 * n_med[:, :, None])

    albedo = lower_col * (1.0 - is_upper[:, :, None]) + upper_col * is_upper[:, :, None]

    # 2. Matte Dark Anti-Glare Panel ahead of Windscreen & Dorsal Scoop Top
    # It runs on under the glass, where the pilot looks over it.
    antiglare = smoothstep(0.32, 0.55, nz) * smoothstep(0.32, 0.24, ax) * smoothstep(-0.64, -0.54, y) * smoothstep(2.26, 2.15, y) * is_fuse
    albedo = albedo * (1.0 - 0.65 * antiglare[:, :, None]) + COL_ANTIGLARE * (0.65 * antiglare[:, :, None])

    # 3. Guards White Spinner Nose Cap + AMT-11 Rear Spinner Band (iconic 1944 VVS GvIAP!)
    spin_tip = is_spin.astype(np.float32) * smoothstep(2.49, 2.52, y)
    spin_base = is_spin.astype(np.float32) * (1.0 - spin_tip)
    albedo = albedo * (1.0 - spin_base[:, :, None]) + COL_AMT11 * spin_base[:, :, None]
    albedo = albedo * (1.0 - spin_tip[:, :, None]) + COL_INSIG_WHITE * spin_tip[:, :, None]

    # Guards White Diagonal Tactical Stripe across Vertical Fin/Rudder Cap
    fin_stripe = (
        (is_fin | is_ctrl)
        & (ax < 0.14)
        & (y < -4.20)
    ).astype(np.float32) * smoothstep(1.198, 1.202, z) * (1.0 - smoothstep(1.348, 1.352, z))
    albedo = albedo * (1.0 - fin_stripe[:, :, None]) + COL_INSIG_WHITE * fin_stripe[:, :, None]

    # 4. Bare heat-resistant steel plate behind each exhaust flap (drawing: y -0.22 to 0.75, z -0.20 to 0.42)
    # Beside the flap the plate ends at its rear edge; in the channel under the flap it runs to the bulkhead.
    beside = (z > 0.318) | (z < -0.19)
    plate_front = np.where(beside, 1.0 - smoothstep(PLATE_Y[1] - 0.012, PLATE_Y[1] - 0.004, y), (y < 0.965).astype(np.float32))
    heat_plate = (
        (is_fuse & ~is_flap & (ax > 0.36)).astype(np.float32)
        * smoothstep(PLATE_Y[0], PLATE_Y[0] + 0.01, y)
        * np.where(ax < 0.56, 1.0 - smoothstep(0.955, 0.965, y), 1.0) * plate_front
        * smoothstep(PLATE_Z[0], PLATE_Z[0] + 0.01, z) * (1.0 - smoothstep(PLATE_Z[1] - 0.01, PLATE_Z[1], z))
    )
    heat_tint = COL_HEAT_SHIELD * (0.88 + 0.16 * n_fine[:, :, None])
    albedo = albedo * (1.0 - 0.58 * heat_plate[:, :, None]) + heat_tint * (0.58 * heat_plate[:, :, None])

    # 5. Pure-Vector Historical Markings (1944 VVS Red Stars + Tall White "14" on BOTH Sides!)
    # Authentic wartime La-5FN order (UMMC White 14, Mayorov White 52, Kozhedub):
    #   - Fuselage Red Star sits FORWARD (just aft of cockpit/wing TE, Y=-2.28, Z=0.09, R=0.34 m)
    #   - Tall White Tactical Bort Number "14" sits AFT directly ahead of horizontal tailplane
    #     (Y=-3.42, Z=0.14, height=0.62 m)
    side_u_range = (-5.95, 2.85)
    side_v_range = (-0.90, 1.65)
    star_fus_r, star_fus_w = rasterize_vvs_star(-2.28, 0.09, 0.34, side_u_range, side_v_range, ppm=320)
    # 5b. Vertical Fin/Rudder Red Stars (centered Y=-5.22, Z=0.88, R=0.255 m)
    star_fin_r, star_fin_w = rasterize_vvs_star(-5.22, 0.88, 0.255, side_u_range, side_v_range, ppm=320)

    # 5c. Tall White Tactical Number "14" aft of fuselage star (Y=-3.42, Z=0.14, H=0.62 m)
    # Starboard (+X, looking from right): nose is RIGHT (+Y), so reading left-to-right puts
    # '1' aft (-3.62) and '4' forward (-3.20), mirror_u=False.
    # Port (-X, looking from left): nose is LEFT (+Y), so reading left-to-right puts
    # '1' forward (-3.20) and '4' aft (-3.62), mirror_u=True.
    num_stbd_w, num_stbd_b = rasterize_vvs_tactical_number(
        "14", [-3.62, -3.20], 0.14, 0.62, 0.34, 0.082,
        side_u_range, side_v_range, ppm=320, mirror_u=False,
    )
    num_port_w, num_port_b = rasterize_vvs_tactical_number(
        "14", [-3.20, -3.62], 0.14, 0.62, 0.34, 0.082,
        side_u_range, side_v_range, ppm=320, mirror_u=True,
    )

    # Sample side projections onto fuselage & fin/rudder flanks
    side_facing = smoothstep(0.38, 0.68, np.abs(nx))
    is_side_fus = is_fuse.astype(np.float32) * side_facing
    is_side_fin = ((is_fin | is_ctrl) & (ax < 0.16) & (y < -4.20) & (z > 0.35)).astype(np.float32) * side_facing

    sf_r = sample_2d(star_fus_r, y, z, side_u_range, side_v_range) * is_side_fus
    sf_w = sample_2d(star_fus_w, y, z, side_u_range, side_v_range) * is_side_fus
    sn_r = sample_2d(star_fin_r, y, z, side_u_range, side_v_range) * is_side_fin
    sn_w = sample_2d(star_fin_w, y, z, side_u_range, side_v_range) * is_side_fin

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

    # 5d. Underwing Red Stars ONLY (authentic 1943-45 VVS: NO upper-wing stars!)
    plan_u_range = (-5.05, 5.05)
    plan_v_range = (-1.90, 1.25)
    star_wl_r, star_wl_w = rasterize_vvs_star(-3.45, -0.22, 0.48, plan_u_range, plan_v_range, ppm=240)
    star_wr_r, star_wr_w = rasterize_vvs_star(+3.45, -0.22, 0.48, plan_u_range, plan_v_range, ppm=240)
    under_wing_mask = (is_wing | is_ctrl).astype(np.float32) * smoothstep(-0.45, -0.75, nz) * (ax > 1.80)
    uw_r = (
        sample_2d(star_wl_r, x, y, plan_u_range, plan_v_range)
        + sample_2d(star_wr_r, x, y, plan_u_range, plan_v_range)
    ) * under_wing_mask
    uw_w = (
        sample_2d(star_wl_w, x, y, plan_u_range, plan_v_range)
        + sample_2d(star_wr_w, x, y, plan_u_range, plan_v_range)
    ) * under_wing_mask

    total_white = np.clip(sf_w + sn_w + uw_w, 0.0, 1.0)
    total_red = np.clip(sf_r + sn_r + uw_r, 0.0, 1.0)

    albedo = albedo * (1.0 - n_border[:, :, None]) + COL_NUM_OUTLINE * n_border[:, :, None]
    albedo = albedo * (1.0 - n_white[:, :, None]) + COL_INSIG_WHITE * n_white[:, :, None]
    albedo = albedo * (1.0 - total_white[:, :, None]) + COL_INSIG_WHITE * total_white[:, :, None]
    albedo = albedo * (1.0 - total_red[:, :, None]) + COL_STAR_RED * total_red[:, :, None]

    # 6. Authentic clean delta-drevesina wing roots (no black walkway rectangles or yellow rings — EXT-09)
    walkway = np.zeros((H, W), dtype=np.float32)

    # 7. Authentic Lavochkin Mixed Metal / Delta-Drevesina Plywood Panel Lines & Surface Relief
    height = np.zeros((H, W), dtype=np.float32)

    # 7a. Metal cowling (LA4): smooth panels with the few seams of the drawings, fasteners only along them
    skin = is_fuse & ~is_flap
    seam_mask = np.zeros((H, W), dtype=np.float32)
    dzus = np.zeros((H, W), dtype=np.float32)
    cowl_zone = (skin & (y > COWL_RING_Y[1]) & (y < 2.24)).astype(np.float32)
    around = np.arctan2(z, x) * 0.60  # arc length on a mean radius of 0.6 m

    def line(d: np.ndarray, where: np.ndarray, width: float = 0.0045) -> None:
        nonlocal seam_mask
        seam_mask = np.maximum(seam_mask, np.exp(-(d / width) ** 2) * where)

    def fasteners(d: np.ndarray, along: np.ndarray, where: np.ndarray, pitch: float = 0.080) -> None:
        """Flush screw heads, 9 mm wide, in a row beside a seam."""
        nonlocal dzus
        step = along - np.rint(along / pitch) * pitch
        dzus = np.maximum(dzus, np.exp(-(d * d + step * step) / 0.0042 ** 2) * where)

    for sy in COWL_RING_Y:
        line(y - sy, skin)
        fasteners(y - sy - 0.020, around, skin)
        fasteners(y - sy + 0.020, around, skin)
    side_panel = skin & (y > COWL_RING_Y[1]) & (y < COWL_RING_Y[0]) & (ax > 0.12)
    for sz in COWL_SPLIT_Z:
        line(z - sz, side_panel)
        fasteners(z - sz - 0.018, y, side_panel, 0.105)
    line(z - NOSE_SPLIT_Z, skin & (y > COWL_RING_Y[0]) & (ax > 0.30))
    bay = skin & (y > PLATE_Y[0]) & (y < COWL_RING_Y[1]) & (ax > 0.25)
    line(z - BAY_LINE_Z, bay)
    fasteners(z - BAY_LINE_Z - 0.018, y, bay)
    line(y - PLATE_Y[0], skin & (z > -0.45), 0.0065)
    # Edge of the wing-root fairing panel, falling from the bay to the wing trailing edge
    fairing_z = 0.42 - 0.362 * (PLATE_Y[0] - y)
    line((z - fairing_z) * 0.94, skin & (y < PLATE_Y[0]) & (y > -1.85) & (ax > 0.15), 0.0065)

    # Over-centre latches across the seams: a raised strap in a shallow recess
    latch = np.zeros((H, W), dtype=np.float32)
    for ly, lz, hy, hz in ((1.07, 0.015, 0.034, 0.013), (1.07, -0.36, 0.034, 0.013),
                           (1.62, 0.085, 0.012, 0.030), (1.25, 0.085, 0.012, 0.030)):
        d = np.maximum(np.abs(y - ly) - hy, np.abs(z - lz) - hz)
        body = (1.0 - smoothstep(-0.002, 0.002, d)) * skin * (ax > 0.30)
        latch = np.maximum(latch, body)
        seam_mask = np.maximum(seam_mask * (1.0 - body), 0.7 * np.exp(-((d - 0.003) / 0.003) ** 2) * skin * (ax > 0.30))
    # Subtle cooling slots at the rear edge of the bay
    louvre = np.zeros((H, W), dtype=np.float32)
    for ly, lz in LOUVRES:
        r = np.hypot((y - ly) / 0.008, (z - lz) / 0.030)
        louvre = np.maximum(louvre, (1.0 - smoothstep(0.75, 1.0, r)) * (y < ly + 0.004) * skin * (ax > 0.30))

    # Subtle aft fuselage plywood skin joints (wider spaced, softer than metal rivets!)
    for sy in (-1.55, -2.65, -3.70, -4.55):
        seam_mask = np.maximum(seam_mask, 0.36 * np.exp(-((y - sy) / 0.008) ** 2) * is_fuse)

    # 7b. Wing planform chordwise fraction & automatic leading-edge slats (|X|=2.45..4.62)
    w_le = np.interp(ax, _WING_X, _WING_LE_Y)
    w_te = np.interp(ax, _WING_X, _WING_TE_Y)
    w_chord = np.maximum(0.15, w_le - w_te)
    w_frac = np.clip((w_le - y) / w_chord, 0.0, 1.0)

    # Spar lines, fuel-tank access bays, and iconic La-5FN automatic leading-edge slats!
    # Delta-drevesina plywood wings are smooth and puttied; keep slat seam crisp and panel lines subtle.
    for cf in (0.14, 0.30, 0.68):
        w_line = np.exp(-(((w_frac - cf) * w_chord) / 0.0065) ** 2) * is_wing * (ax > 0.58)
        seam_mask = np.maximum(seam_mask, w_line * (0.85 if cf == 0.14 else 0.32))
    # Leading-edge automatic slat boundary (|X|=2.45..4.62, chord fraction 0.00..0.14)
    slat_end = (np.exp(-((ax - 2.45) / 0.007) ** 2) + np.exp(-((ax - 4.62) / 0.007) ** 2)) * (w_frac < 0.16) * is_wing
    seam_mask = np.maximum(seam_mask, slat_end * 0.85)
    # Wing rib panel joints (subtle on puttied plywood)
    for rx in (1.05, 1.75, 2.45, 3.15, 3.85, 4.45):
        seam_mask = np.maximum(seam_mask, 0.28 * np.exp(-((ax - rx) / 0.007) ** 2) * is_wing)

    # Tailplane spar seam
    t_le = np.interp(ax, _TAIL_X, _TAIL_LE_Y)
    t_te = np.interp(ax, _TAIL_X, _TAIL_TE_Y)
    t_chord = np.maximum(0.15, t_le - t_te)
    t_frac = np.clip((t_le - y) / t_chord, 0.0, 1.0)
    seam_mask = np.maximum(seam_mask, 0.70 * np.exp(-(((t_frac - 0.35) * t_chord) / 0.006) ** 2) * is_tail)

    # Frame of the plate behind the exhaust flap
    on_plate = skin & (ax > 0.36)
    line(z - PLATE_Z[0], on_plate & (y > PLATE_Y[0]) & (y < 0.98))
    line(z - PLATE_Z[1], on_plate & (y > PLATE_Y[0]) & (y < PLATE_Y[1]))
    line(y - PLATE_Y[1] + 0.004, on_plate & (z > 0.325) & (z < PLATE_Z[1]))
    for sz in (PLATE_Z[0] + 0.018, PLATE_Z[1] - 0.018):
        fasteners(z - sz, y, on_plate & (y > PLATE_Y[0]) & (y < 0.72), 0.095)
    fasteners(y - PLATE_Y[0] - 0.018, z, on_plate & (z > PLATE_Z[0]) & (z < PLATE_Z[1]), 0.095)

    # Fabric rib scalloping on ailerons, elevators, and rudder (tag == 5)
    rib_wing = np.cos(ax * math.tau / 0.16) * (z < 0.15) * is_ctrl
    rib_rud = np.cos(z * math.tau / 0.14) * (y < -4.90) * (ax < 0.12) * is_ctrl
    fabric_relief = 0.22 * (rib_wing + rib_rud)

    # Combine height field for normal map
    height = (
        -0.75 * seam_mask
        - 0.30 * dzus
        + 0.45 * latch
        - 0.80 * louvre
        + fabric_relief
        + 0.08 * (n_fine - 0.5) * (1.0 - 0.5 * is_fuse)
        + 0.04 * (n_micro - 0.5)
    )

    # Darken panel seams subtly in albedo & cavity-enriched AO
    albedo = albedo * (1.0 - 0.18 * np.maximum(seam_mask, 0.5 * dzus)[:, :, None])
    albedo = albedo * (1.0 - 0.48 * louvre[:, :, None])
    ao_cavity = np.clip(ao * (1.0 - 0.24 * seam_mask), 0.18, 1.0)

    # 8. Weathering: ASh-82FN Dual Side Exhaust Soot, ShVAK Blast Scorch, Oil Seepage & Chipping
    # 8a. Dual ASh-82FN side exhaust plumes trailing aft from Y = 0.75, Z = 0.06 along fuselage & wing root
    ex_dy = np.clip(0.75 - y, 0.0, 2.8)
    ex_valid = ((y < 0.965) & (y > -2.10) & (ax > 0.36) & ~is_flap).astype(np.float32)
    ex_spread_z = 0.13 + 0.09 * ex_dy
    ex_center_z = 0.06 - 0.05 * ex_dy
    ex_profile = np.exp(-((z - ex_center_z) / ex_spread_z) ** 2) * np.exp(-ex_dy / 0.95) * ex_valid * (is_fuse | is_wing)
    ex_soot = np.clip(ex_profile * (0.52 + 0.35 * n_med), 0.0, 0.68)
    ex_core = np.clip(ex_profile ** 1.8 * (0.45 + 0.30 * n_fine), 0.0, 0.38)
    albedo = albedo * (1.0 - ex_soot[:, :, None]) + COL_SOOT_BROWN * (0.55 * ex_soot[:, :, None]) + COL_SOOT_DARK * (0.45 * ex_soot[:, :, None])
    albedo = albedo * (1.0 - 0.32 * ex_core[:, :, None]) + COL_SOOT_LEAD * (0.32 * ex_core[:, :, None])

    # 8b. 2x 20 mm ShVAK Cowl Gun Blast Scorching ahead of (|X|=0.260, Y=1.926, Z=0.526)
    gun_dy = np.clip(y - 1.90, 0.0, 0.42)
    gun_dx = np.abs(ax - 0.260)
    gun_scorch = (
        is_fuse.astype(np.float32)
        * (y >= 1.88) * (y < 2.26)
        * (z > 0.42)
        * np.exp(-(gun_dx / (0.045 + 0.06 * gun_dy)) ** 2)
        * np.exp(-gun_dy / 0.22)
    ) * 0.65
    albedo = albedo * (1.0 - gun_scorch[:, :, None]) + COL_SOOT_DARK * gun_scorch[:, :, None]

    # 8c. Ventral Chin Oil-Cooler & Belly Oil Streaks
    oil_dy = np.clip(0.85 - y, 0.0, 2.8)
    oil_streak = (
        is_fuse.astype(np.float32)
        * (z < -0.45) * (y < 0.88) * (y > -1.90)
        * np.exp(-(ax / (0.24 + 0.06 * oil_dy)) ** 2)
        * np.exp(-oil_dy / 1.45)
        * smoothstep(0.45, 0.82, n_fine)
    ) * 0.55
    albedo = albedo * (1.0 - oil_streak[:, :, None]) + COL_OIL * oil_streak[:, :, None]

    # 8d. Authentic Duralumin Chipping on Forward Cowling + Wing-Root Footwear Scuffs
    cowl_chip = (
        cowl_zone
        * (seam_mask > 0.28).astype(np.float32)
        * smoothstep(0.68, 0.84, n_fine)
        * 0.65
    )
    root_chip = (
        is_wing.astype(np.float32)
        * smoothstep(0.55, 0.82, nz)
        * smoothstep(0.56, 0.62, ax) * (1.0 - smoothstep(0.95, 1.02, ax))
        * smoothstep(-1.40, -1.26, y) * (1.0 - smoothstep(-0.38, -0.24, y))
        * smoothstep(0.74, 0.88, n_micro)
        * 0.28
    )
    # Subtle warm plywood edge wear on wing leading edges
    le_wear = (
        is_wing.astype(np.float32)
        * (w_frac < 0.045)
        * smoothstep(0.60, 0.84, n_fine)
        * 0.32
    )
    albedo = albedo * (1.0 - cowl_chip[:, :, None]) + COL_METAL_CHIP * cowl_chip[:, :, None]
    # Delta-drevesina wooden wing root scuffs expose primer/plywood, NOT shiny aluminum!
    albedo = albedo * (1.0 - root_chip[:, :, None]) + COL_PLY_WEAR * root_chip[:, :, None]
    albedo = albedo * (1.0 - le_wear[:, :, None]) + COL_PLY_WEAR * le_wear[:, :, None]

    # Airfield mud/dust spray behind main wheel tracks on underside inner wings
    mud = (
        is_wing.astype(np.float32)
        * smoothstep(-0.45, -0.75, nz)
        * np.exp(-((ax - 1.38) / 0.35) ** 2)
        * smoothstep(0.35, -0.10, y) * (1.0 - smoothstep(-1.45, -1.70, y))
        * (0.35 + 0.45 * n_med)
    ) * 0.32
    albedo = albedo * (1.0 - mud[:, :, None]) + COL_DIRT * mud[:, :, None]

    # Slight AO shading baked softly into crevices (full AO also exported in ORM.R & ao.png)
    albedo = np.clip(albedo * (0.86 + 0.14 * ao_cavity[:, :, None]), 0.0, 1.0)

    # 9. Physically-Based Roughness & Metallic Channels (ORM = R:AO, G:Roughness, B:Metallic)
    # Lacquered plywood Lavochkin wings/aft fuselage are semi-satin (~0.46-0.56); metal cowl ~0.48;
    # matte anti-glare & exhaust soot high roughness (~0.78-0.88); bare heat shield & chips metallic!
    roughness = np.full((H, W), 0.52, dtype=np.float32)
    roughness = np.where(is_fuse & (y > PLATE_Y[0]), 0.48, roughness)
    roughness = np.where(is_ctrl, 0.64, roughness)  # doped fabric slightly more matte
    roughness = np.where(is_spin, 0.40, roughness)  # glossy spinner cone
    roughness += (n_med - 0.5) * 0.12 + (n_fine - 0.5) * 0.06
    roughness = roughness * (1.0 - 0.55 * antiglare) + 0.84 * (0.55 * antiglare)
    roughness = roughness * (1.0 - 0.65 * ex_soot) + 0.86 * (0.65 * ex_soot)
    roughness = roughness * (1.0 - 0.70 * walkway) + 0.88 * (0.70 * walkway)
    roughness = roughness * (1.0 - 0.55 * heat_plate) + 0.58 * (0.55 * heat_plate)
    roughness = roughness * (1.0 - 0.70 * oil_streak) + 0.24 * (0.70 * oil_streak)
    roughness = roughness * (1.0 - 0.75 * cowl_chip) + 0.28 * (0.75 * cowl_chip)
    roughness = np.clip(roughness, 0.18, 0.94)

    metallic = np.full((H, W), 0.03, dtype=np.float32)
    metallic = np.where(cowl_zone > 0.5, 0.08, metallic)
    metallic = np.maximum(metallic, 0.32 * heat_plate)
    metallic = np.maximum(metallic, 0.82 * cowl_chip)
    metallic = np.clip(metallic, 0.0, 0.92)

    # 10. Tangent-Space OpenGL (+Y) Normal Map from Height Field (4K)
    gx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5 * 2.1
    gy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 0.5 * 2.1
    nz_n = np.ones_like(gx)
    inv_l = 1.0 / np.sqrt(gx * gx + gy * gy + nz_n * nz_n)
    nrm_rgb = np.stack([
        np.clip((-gx * inv_l * 0.5 + 0.5) * 255.0, 0, 255),
        np.clip((+gy * inv_l * 0.5 + 0.5) * 255.0, 0, 255),
        np.clip((nz_n * inv_l * 0.5 + 0.5) * 255.0, 0, 255),
    ], axis=-1).astype(np.uint8)

    # Neutral fallback outside UV islands to prevent mip bleed artifacts
    bg_rgb = (COL_AMT11 * 255.0).astype(np.uint8)
    albedo_u8 = np.clip(albedo * 255.0, 0, 255).astype(np.uint8)
    albedo_u8[~valid] = bg_rgb
    nrm_rgb[~valid] = np.array([128, 128, 255], dtype=np.uint8)

    tex_dir.mkdir(parents=True, exist_ok=True)
    Image.fromarray(albedo_u8, mode="RGB").save(tex_dir / "la5fn_paint_albedo.png", optimize=True)
    Image.fromarray(nrm_rgb, mode="RGB").save(tex_dir / "la5fn_camo_normal.png", optimize=True)

    # 2K ORM & AO maps
    orm_4k = np.stack([
        np.clip(ao_cavity * 255.0, 0, 255),
        np.clip(roughness * 255.0, 0, 255),
        np.clip(metallic * 255.0, 0, 255),
    ], axis=-1).astype(np.uint8)
    orm_4k[~valid] = np.array([255, 138, 8], dtype=np.uint8)
    Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS).save(
        tex_dir / "la5fn_camo_orm.png", optimize=True,
    )
    ao_u8 = np.clip(ao_cavity * 255.0, 0, 255).astype(np.uint8)
    ao_u8[~valid] = 255
    Image.fromarray(ao_u8, mode="L").resize((2048, 2048), Image.Resampling.LANCZOS).save(
        tex_dir / "la5fn_camo_ao.png", optimize=True,
    )
    print(f"[la5fn-skin] wrote 4K albedo/normal + 2K ORM/AO to {tex_dir}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python3 build_la5fn_skin.py <cache_dir> <texture_dir>")
    synthesize(Path(sys.argv[1]), Path(sys.argv[2]))
