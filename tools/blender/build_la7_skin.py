#!/usr/bin/env python3
"""Procedural 4K PBR surface & paint synthesizer for the Lavochkin La-7.

Consumes UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`) and
Cycles ambient occlusion (`ao_raw.png`) baked by `build_la7.py` and writes:

    <texture_dir>/la7_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/la7_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/la7_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/la7_camo_ao.png        (2048x2048 cavity-enriched AO)

Historical Airframe Identity (Spring 1945, 176th GIAP Guards Fighter Aviation
Regiment, Berlin Offensive, VVS RKKA):
- Authentic late-war NKAP two-tone grey air-superiority scheme: AMT-11 Blue-Grey
  and AMT-12 Dark Grey sweeping soft-edged upper camouflage over AMT-7 Light Blue
  undersides along a sprayed lower-flank demarcation.
- Guards Fighter Regiment Berlin-era tactical recognition markings: rich crimson
  red forward nose cowling band and crimson spinner with crisp white rear band,
  white Guards diagonal fin-tip identification stripe, and matte anti-glare upper
  cowling deck ahead of the armoured windscreen.
- Crisp pure-vector 1943-45 VVS Red Stars (crimson + white border + thin outer
  crimson pin-border) on rear fuselage flanks, vertical tail, and underwings only.
- Crisp pure-vector White Tactical Number "27" with dark drop border reading
  left-to-right on BOTH port and starboard fuselage flanks ahead of the red star.
- Authentic Lavochkin mixed-construction relief: riveted duralumin forward radial
  cowling with Dzus fasteners and bare heat-blued stainless exhaust shields,
  smoother lacquered birch-plywood rear monocoque and wing skins with automatic
  leading-edge metal slats, doped-fabric rib tapes on ailerons/elevators/rudder,
  ASh-82FN side exhaust soot plumes, 20 mm ShVAK blast scorching, and mid-belly
  oil-cooler seepage.

100% original Iron Skies artwork (Protected, ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# Calibrated Spring 1945 VVS RKKA NKAP AMT-11 / AMT-12 / AMT-7 + Guards Crimson (Monino White 27)
COL_AMT11 = np.array([116, 128, 136], dtype=np.float32) / 255.0        # AMT-11 Blue-Grey
COL_AMT11_FADE = np.array([132, 142, 150], dtype=np.float32) / 255.0   # Sun-chalked AMT-11
COL_AMT12 = np.array([66, 73, 78], dtype=np.float32) / 255.0           # AMT-12 Dark Grey
COL_AMT12_FADE = np.array([80, 87, 92], dtype=np.float32) / 255.0      # Sun-weathered AMT-12
COL_AMT7 = np.array([124, 174, 200], dtype=np.float32) / 255.0         # AMT-7 Light Blue underside
COL_AMT7_SHADE = np.array([104, 152, 178], dtype=np.float32) / 255.0   # Weathered AMT-7
COL_ANTIGLARE = np.array([46, 50, 54], dtype=np.float32) / 255.0       # Matte dark anti-glare cowl deck
COL_GUARDS_RED = np.array([178, 28, 24], dtype=np.float32) / 255.0     # Guards nose chevron & spinner crimson
COL_STAR_RED = np.array([186, 28, 24], dtype=np.float32) / 255.0       # VVS Red Star crimson
COL_STAR_WHITE = np.array([236, 234, 228], dtype=np.float32) / 255.0   # Warm white trim/numerals
COL_NUM_OUTLINE = np.array([34, 38, 42], dtype=np.float32) / 255.0     # Subtle numeral edge shadow
COL_HEAT_SHIELD = np.array([152, 150, 144], dtype=np.float32) / 255.0  # Bare heat-blued stainless exhaust shield
COL_CLAMP_BAND = np.array([186, 190, 194], dtype=np.float32) / 255.0   # Bare aluminum cowl clamping straps
COL_METAL_CHIP = np.array([178, 184, 190], dtype=np.float32) / 255.0   # Duralumin cowling chip
COL_PLY_WEAR = np.array([120, 106, 76], dtype=np.float32) / 255.0      # Birch plywood edge wear
COL_FRAME = np.array([62, 69, 75], dtype=np.float32) / 255.0           # AMT-12 canopy framing
COL_STENCIL_YEL = np.array([216, 182, 60], dtype=np.float32) / 255.0   # Fuel filler stencil ring
COL_SOOT_DARK = np.array([22, 20, 18], dtype=np.float32) / 255.0       # ASh-82FN exhaust soot
COL_SOOT_BROWN = np.array([62, 48, 34], dtype=np.float32) / 255.0      # Burnt carbon halo
COL_SOOT_LEAD = np.array([102, 98, 90], dtype=np.float32) / 255.0      # Pale leaded exhaust core
COL_OIL = np.array([24, 20, 15], dtype=np.float32) / 255.0             # Ventral oil cooler seepage
COL_DIRT = np.array([84, 76, 62], dtype=np.float32) / 255.0            # Airfield dust/mud

# Exact La-7 planform coordinates in shifted Iron Skies Blender frame (measured from build_la7.py)
_WING_X = np.array(
    [0.00, 0.60, 0.80, 1.00, 1.40, 2.00, 2.50, 3.00, 3.50, 4.00, 4.50, 4.70, 4.90],
    dtype=np.float32,
)
_WING_LE_Y = np.array(
    [0.92, 0.86, 0.84, 0.83, 0.72, 0.63, 0.58, 0.53, 0.48, 0.43, 0.37, 0.32, 0.08],
    dtype=np.float32,
)
_WING_TE_Y = np.array(
    [-1.76, -1.72, -1.64, -1.60, -1.48, -1.32, -1.20, -1.08, -0.95, -0.81, -0.63, -0.48, -0.15],
    dtype=np.float32,
)
_TAIL_X = np.array([0.00, 0.25, 0.50, 0.80, 1.10, 1.40, 1.71], dtype=np.float32)
_TAIL_LE_Y = np.array([-4.02, -4.07, -4.18, -4.37, -4.51, -4.65, -4.80], dtype=np.float32)
_TAIL_TE_Y = np.array([-5.49, -5.49, -5.49, -5.47, -5.42, -5.34, -5.19], dtype=np.float32)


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
    dx, dy = fx - ix, fy - iy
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


def rasterize_vvs_star(
    cx_m: float,
    cy_m: float,
    radius_m: float,
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 340,
) -> tuple[np.ndarray, np.ndarray]:
    """Return (red_mask, white_mask) for a 1943-45 VVS Red Star with white + thin red pin-borders."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    cx = (cx_m - u0) * ppm
    cy = (v1 - cy_m) * ppm
    r_outer_red = radius_m * ppm
    r_white = radius_m * 0.945 * ppm
    r_inner_red = radius_m * 0.785 * ppm

    img_r = Image.new("L", (W * 2, H * 2), 0)
    img_w = Image.new("L", (W * 2, H * 2), 0)
    dr = ImageDraw.Draw(img_r)
    dw = ImageDraw.Draw(img_w)

    dr.polygon(_star_polygon(cx * 2, cy * 2, r_outer_red * 2), fill=255)
    dw.polygon(_star_polygon(cx * 2, cy * 2, r_white * 2), fill=255)
    dr.polygon(_star_polygon(cx * 2, cy * 2, r_white * 2), fill=0)
    dr.polygon(_star_polygon(cx * 2, cy * 2, r_inner_red * 2), fill=255)
    dw.polygon(_star_polygon(cx * 2, cy * 2, r_inner_red * 2), fill=0)

    arr_r = np.asarray(img_r.resize((W, H), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    arr_w = np.asarray(img_w.resize((W, H), Image.Resampling.LANCZOS), dtype=np.float32) / 255.0
    return arr_r, arr_w


# Crisp bold 1945 VVS angular stencil glyphs for tactical "27"
GLYPHS: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {
    "2": [
        ((0.10, 0.18), (0.28, 0.04)),
        ((0.28, 0.04), (0.76, 0.04)),
        ((0.76, 0.04), (0.90, 0.18)),
        ((0.90, 0.18), (0.90, 0.36)),
        ((0.90, 0.36), (0.10, 0.95)),
        ((0.10, 0.95), (0.92, 0.95)),
    ],
    "7": [
        ((0.08, 0.04), (0.92, 0.04)),
        ((0.92, 0.04), (0.38, 0.96)),
    ],
}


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
    gs = max(4, int(round(stroke_m * ppm)))
    pad = 14

    for ch, uc in zip(text, u_centers_m):
        segs = GLYPHS.get(ch, [])
        if not segs:
            continue
        glyph = Image.new("L", (gw + 2 * pad, gh + 2 * pad), 0)
        gd = ImageDraw.Draw(glyph)
        r = gs * 0.48
        for (ax, ay), (bx, by) in segs:
            p0 = (pad + ax * gw, pad + ay * gh)
            p1 = (pad + bx * gw, pad + by * gh)
            gd.line([p0, p1], fill=255, width=gs)
            gd.ellipse((p0[0] - r, p0[1] - r, p0[0] + r, p0[1] + r), fill=255)
            gd.ellipse((p1[0] - r, p1[1] - r, p1[0] + r, p1[1] + r), fill=255)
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


def vvs_camo_dark_mask(x: np.ndarray, y: np.ndarray, z: np.ndarray) -> np.ndarray:
    """Authentic 1945 VVS Lavochkin AMT-12 Dark Grey sweeping disruptive bands over AMT-11."""
    wob = (value_noise_3d(x, y, z, 1.7, 701) - 0.5) * 0.24 + (value_noise_3d(x, y, z, 4.4, 709) - 0.5) * 0.08
    yw = y + wob
    xw = x + wob * 0.65

    b1 = smoothstep(-0.32, 0.32, (yw - 1.10 + 0.36 * xw)) * (1.0 - smoothstep(-0.26, 0.26, (yw - 2.10 + 0.22 * xw)))
    b2 = smoothstep(-0.30, 0.30, (yw + 0.72 - 0.34 * xw)) * (1.0 - smoothstep(-0.28, 0.28, (yw - 0.40 - 0.28 * xw)))
    b3 = smoothstep(2.20, 2.85, xw) * smoothstep(-1.10, -0.45, yw) * (1.0 - smoothstep(0.05, 0.55, yw))
    b4 = smoothstep(-2.35, -3.05, xw) * smoothstep(-0.25, 0.30, yw)
    b5 = smoothstep(-3.95, -3.35, yw + 0.26 * xw) * (1.0 - smoothstep(-2.60, -2.00, yw + 0.22 * xw))
    b6 = smoothstep(-5.85, -5.20, yw) * smoothstep(0.45, 0.92, z + 0.14 * xw)
    b7 = smoothstep(-4.95, -4.35, yw) * (1.0 - smoothstep(-0.25, 0.55, xw)) * smoothstep(0.32, 0.52, z) * (1.0 - smoothstep(0.45, 0.72, np.abs(xw)))
    return np.clip(np.maximum.reduce([b1, b2, b3, b4, b5, b6, b7]), 0.0, 1.0)


def synthesize(cache_dir: Path, tex_dir: Path) -> None:
    pos = np.load(cache_dir / "pos.npy")[..., :3].astype(np.float32) - 10.0
    nrm = np.load(cache_dir / "nrm.npy")[..., :3].astype(np.float32) * 2.0 - 1.0
    tag_raw = np.load(cache_dir / "tag.npy")
    if tag_raw.ndim == 3:
        tag_raw = tag_raw[..., 0]
    tag = np.rint(tag_raw.astype(np.float32) * 10.0).astype(np.int32)
    valid = np.linalg.norm(nrm, axis=-1) > 0.25

    H, W = tag.shape
    x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]
    nx, ny, nz = nrm[..., 0], nrm[..., 1], nrm[..., 2]
    ax = np.abs(x)

    ao_src = cache_dir / "ao_raw.png"
    if not ao_src.exists():
        ao_src = tex_dir / "la7_camo_ao.png"
    ao = np.asarray(Image.open(ao_src).convert("L").resize((W, H), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0

    # Part tags matching build_la7.py
    is_fuse = (tag == 0)
    is_wing = (tag == 1) | (tag == 8)
    is_ctrl = (tag == 2)
    is_spin = (tag == 3)
    is_frame = (tag == 4)
    is_tail = (tag == 5)
    is_under = (tag == 6)   # belly oil cooler + gear doors
    is_fin = (tag == 7)
    is_rudder = is_ctrl & (ax < 0.10) & (y < -4.88)

    n_macro = value_noise_3d(x, y, z, 0.85, 11)
    n_med = value_noise_3d(x, y, z, 3.2, 23)
    n_fine = value_noise_3d(x, y, z, 14.0, 37)
    n_micro = value_noise_3d(x, y, z, 42.0, 53)

    # 1. Base VVS NKAP AMT-11 / AMT-12 over AMT-7 Light Blue (sweeping up under rear tailplane to rudder heel!)
    #    Matches la7_monino_side_right.jpg: low under cowl (-0.30), rising cleanly aft of wing TE (-1.7) to +0.20 under tailplane
    demarc_z = (
        -0.19
        + 0.38 * smoothstep(-1.75, -4.75, y)
        - 0.12 * smoothstep(0.55, 1.85, y)
        + (n_med - 0.5) * 0.045
    )
    upper_fuse = smoothstep(demarc_z - 0.065, demarc_z + 0.065, z)
    upper_wing = smoothstep(-0.16, 0.16, nz)
    is_upper = np.where(
        is_fuse, upper_fuse,
        np.where(is_fin | is_rudder | is_spin, 1.0,
                 np.where(is_under, 0.0, upper_wing)),
    )

    dark_pat = vvs_camo_dark_mask(x, y, z)
    amt11 = COL_AMT11 * (1.0 - 0.28 * n_macro[..., None]) + COL_AMT11_FADE * (0.28 * n_macro[..., None])
    amt12 = COL_AMT12 * (1.0 - 0.24 * n_macro[..., None]) + COL_AMT12_FADE * (0.24 * n_macro[..., None])
    upper_col = amt11 * (1.0 - dark_pat[..., None]) + amt12 * dark_pat[..., None]
    sun_fade = np.clip(nz, 0.0, 1.0) * (0.055 + 0.045 * n_med)
    upper_col = np.clip(upper_col + sun_fade[..., None] * np.array([0.08, 0.09, 0.10], dtype=np.float32), 0.0, 1.0)

    lower_col = COL_AMT7 * (1.0 - 0.22 * n_med[..., None]) + COL_AMT7_SHADE * (0.22 * n_med[..., None])
    albedo = lower_col * (1.0 - is_upper[..., None]) + upper_col * is_upper[..., None]

    # Canopy framing: crisp AMT-12 matte dark grey
    albedo = np.where(is_frame[..., None], COL_FRAME, albedo)

    # 2. Iconic 176th GIAP / Monino White 27 Guards Crimson Nose Ring + Pointed Side Chevrons & Crimson Spinner!
    #    Matches la7_monino_front_3q_right.jpg & la7_monino_front_3q_left.jpg:
    #    Forward nose ring (y > 1.62) solid crimson, sweeping aft into sharp triangular side chevrons
    #    pointing back to y = 0.88 m at z = 0.02 m, edged with a crisp thin white pinstripe!
    y_chev_edge = 1.62 - 0.74 * np.clip(1.0 - np.abs(z - 0.02) / 0.44, 0.0, 1.0) * smoothstep(0.18, 0.34, ax)
    nose_chevron = is_fuse.astype(np.float32) * smoothstep(y_chev_edge - 0.012, y_chev_edge + 0.012, y)
    nose_white_pin = (
        is_fuse.astype(np.float32)
        * smoothstep(y_chev_edge - 0.030, y_chev_edge - 0.018, y)
        * (1.0 - smoothstep(y_chev_edge - 0.004, y_chev_edge + 0.008, y))
        * smoothstep(-0.34, -0.22, z)
    )
    albedo = albedo * (1.0 - nose_white_pin[..., None]) + COL_STAR_WHITE * nose_white_pin[..., None]
    albedo = albedo * (1.0 - nose_chevron[..., None]) + COL_GUARDS_RED * nose_chevron[..., None]

    # Two authentic bare-aluminum circumferential cowl clamping straps (y = 1.62 & y = 0.77)
    clamp_band = (
        is_fuse.astype(np.float32)
        * (
            np.exp(-((y - 1.620) / 0.016) ** 2)
            + np.exp(-((y - 0.770) / 0.016) ** 2)
        )
    )
    albedo = albedo * (1.0 - 0.85 * clamp_band[..., None]) + COL_CLAMP_BAND * (0.85 * clamp_band[..., None])

    # Spinner: solid Guards crimson matching Monino White 27 (la7_monino_front_3q_right.jpg)
    spin_red = is_spin.astype(np.float32)
    albedo = albedo * (1.0 - spin_red[..., None]) + COL_GUARDS_RED * spin_red[..., None]

    # Subtle matte anti-glare strip along top of smooth upper cowling aft of crimson nose (-0.28 < y < 1.60)
    antiglare = (
        is_fuse.astype(np.float32)
        * smoothstep(0.50, 0.75, nz)
        * smoothstep(0.24, 0.16, ax)
        * smoothstep(-0.30, -0.22, y)
        * (1.0 - smoothstep(1.56, 1.62, y))
    )
    albedo = albedo * (1.0 - 0.35 * antiglare[..., None]) + COL_ANTIGLARE * (0.35 * antiglare[..., None])

    # 176th GIAP "27 white" (Kozhedub, Monino PD photos): continuous unstepped diagonal white fin top + whole rudder white!
    # Diagonal runs straight from fin LE near upper-forward star tip (y=-4.74, z=1.18) down to sternpost at tailplane root (-5.086, 0.42).
    z_tail_diag = 1.18 + (0.42 - 1.18) * ((y - (-4.74)) / (-5.086 - (-4.74)))
    fin_white = (is_fin & (ax < 0.16) & (y < -4.20)).astype(np.float32) * smoothstep(-0.004, 0.004, z - z_tail_diag)
    tail_white = np.maximum(fin_white, is_rudder.astype(np.float32))
    albedo = albedo * (1.0 - tail_white[..., None]) + COL_STAR_WHITE * tail_white[..., None]

    # 3. Bare Heat-Resistant Stainless Steel Exhaust Collector Shields behind lower cowl flanks
    #    Matches la7_kbely_front_3q_left.jpg & la7_monino_front_3q_left.jpg
    heat_plate = (
        is_fuse.astype(np.float32)
        * smoothstep(0.42, 0.48, ax)
        * smoothstep(0.24, 0.27, y) * (1.0 - smoothstep(0.75, 0.78, y))
        * smoothstep(-0.36, -0.33, z) * (1.0 - smoothstep(-0.14, -0.11, z))
    )
    heat_tint = COL_HEAT_SHIELD * (0.88 + 0.14 * n_fine[..., None])
    albedo = albedo * (1.0 - 0.90 * heat_plate[..., None]) + heat_tint * (0.90 * heat_plate[..., None])

    # 4. Pure-Vector Historical 1945 VVS Markings: Red Star FORWARD + Tall White "27" AFT (Monino White 27!)
    side_u_range = (-6.00, 2.85)
    side_v_range = (-0.90, 1.70)
    # 4a. Fuselage flank Red Stars FORWARD right aft of cockpit/wing TE (Y = -2.38, Z = +0.20, R = 0.34 m)
    star_fus_r, star_fus_w = rasterize_vvs_star(-2.38, 0.20, 0.34, side_u_range, side_v_range, ppm=320)
    # 4b. Vertical fin/rudder Red Stars centered at Y = -5.13, Z = +1.01, R = 0.36 m (Monino 27 white)
    star_fin_r, star_fin_w = rasterize_vvs_star(-5.13, 1.01, 0.36, side_u_range, side_v_range, ppm=320)

    # 4c. Bold tall White Tactical Number "27" AFT of fuselage Red Star (Y = -3.22..-3.70, Z = +0.15, H = 0.56 m)
    # Starboard (+X, looking from right): nose is RIGHT (+Y), so L->R means '2' aft (-3.68), '7' fwd (-3.22), mirror_u=False!
    # Port (-X, looking from left): nose is LEFT (+Y), so L->R means '2' fwd (-3.22), '7' aft (-3.68), mirror_u=True!
    num_stbd_w, num_stbd_b = rasterize_vvs_tactical_number(
        "27", [-3.68, -3.22], 0.15, 0.56, 0.34, 0.068,
        side_u_range, side_v_range, ppm=320, mirror_u=False,
    )
    num_port_w, num_port_b = rasterize_vvs_tactical_number(
        "27", [-3.22, -3.68], 0.15, 0.56, 0.34, 0.068,
        side_u_range, side_v_range, ppm=320, mirror_u=True,
    )

    side_facing = smoothstep(0.42, 0.70, np.abs(nx))
    is_side_fus = is_fuse.astype(np.float32) * side_facing
    is_side_fin = ((is_fin | is_rudder) & (ax < 0.16) & (y < -4.25) & (z > 0.42)).astype(np.float32) * side_facing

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

    # 4d. Underwing Red Stars ONLY (centered at |X| = 3.35 m, Y = -0.22 m, R = 0.48 m)
    plan_u_range = (-5.05, 5.05)
    plan_v_range = (-1.95, 1.15)
    star_wl_r, star_wl_w = rasterize_vvs_star(-3.35, -0.22, 0.48, plan_u_range, plan_v_range, ppm=240)
    star_wr_r, star_wr_w = rasterize_vvs_star(+3.35, -0.22, 0.48, plan_u_range, plan_v_range, ppm=240)
    under_wing_mask = (is_wing | is_ctrl).astype(np.float32) * smoothstep(-0.45, -0.75, nz) * (ax > 1.85)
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

    albedo = albedo * (1.0 - n_border[..., None]) + COL_NUM_OUTLINE * n_border[..., None]
    albedo = albedo * (1.0 - n_white[..., None]) + COL_STAR_WHITE * n_white[..., None]
    albedo = albedo * (1.0 - total_white[..., None]) + COL_STAR_WHITE * total_white[..., None]
    albedo = albedo * (1.0 - total_red[..., None]) + COL_STAR_RED * total_red[..., None]

    # 5. Clean lacquered upper wing root (no hallucinated black walkways or yellow fuel rings — Reviewer #6!)

    # 6. Authentic La-7 Smooth Spun Duralumin Cowling & Putty-Filled Birch-Plywood Wing Relief (EXT-03/09)
    seam_mask = np.zeros((H, W), dtype=np.float32)
    # Forward cowling circumferential seams only (zero washboard corrugation!)
    for sy in (2.14, 1.62, 0.77, 0.54):
        seam_mask = np.maximum(seam_mask, 0.72 * np.exp(-((y - sy) / 0.0055) ** 2) * is_fuse)

    cowl_zone = (is_fuse & (y > 0.56) & (y < 2.26)).astype(np.float32)
    ang_cowl = np.arctan2(z, x)
    # Subtle cowling access-panel horizontal break lines
    for a_deg in (-145, -35, 35, 145):
        da = np.abs(np.arctan2(np.sin(ang_cowl - math.radians(a_deg)), np.cos(ang_cowl - math.radians(a_deg))))
        seam_mask = np.maximum(seam_mask, 0.55 * np.exp(-((da / 0.012) ** 2)) * cowl_zone)

    # Very subtle aft plywood monocoque skin joints
    for sy in (-0.26, -1.52, -2.68, -3.72, -4.60):
        seam_mask = np.maximum(seam_mask, 0.24 * np.exp(-((y - sy) / 0.007) ** 2) * is_fuse)

    # Wing spar lines (soft putty-filled wood) & crisp automatic leading-edge metal slats (|X| = 2.48..4.68)
    w_le = np.interp(ax, _WING_X, _WING_LE_Y)
    w_te = np.interp(ax, _WING_X, _WING_TE_Y)
    w_chord = np.maximum(0.15, w_le - w_te)
    w_frac = np.clip((w_le - y) / w_chord, 0.0, 1.0)
    # Crisp leading-edge slat line on outer wing panels only; very faint spar lines inboard
    slat_line = np.exp(-(((w_frac - 0.14) * w_chord) / 0.0060) ** 2) * is_wing * smoothstep(2.44, 2.52, ax) * (1.0 - smoothstep(4.65, 4.72, ax))
    seam_mask = np.maximum(seam_mask, 0.78 * slat_line)
    for cf in (0.30, 0.68):
        w_line = np.exp(-(((w_frac - cf) * w_chord) / 0.0060) ** 2) * is_wing * (ax > 0.62)
        seam_mask = np.maximum(seam_mask, 0.22 * w_line)
    slat_end = (np.exp(-((ax - 2.48) / 0.006) ** 2) + np.exp(-((ax - 4.68) / 0.006) ** 2)) * (w_frac < 0.16) * is_wing
    seam_mask = np.maximum(seam_mask, 0.75 * slat_end)
    for rx in (1.10, 2.48, 3.10):
        seam_mask = np.maximum(seam_mask, 0.22 * np.exp(-((ax - rx) / 0.0065) ** 2) * is_wing)

    t_le = np.interp(ax, _TAIL_X, _TAIL_LE_Y)
    t_te = np.interp(ax, _TAIL_X, _TAIL_TE_Y)
    t_chord = np.maximum(0.15, t_le - t_te)
    t_frac = np.clip((t_le - y) / t_chord, 0.0, 1.0)
    seam_mask = np.maximum(seam_mask, 0.28 * np.exp(-(((t_frac - 0.35) * t_chord) / 0.006) ** 2) * is_tail)

    # Discrete fine Dzus fasteners ONLY directly adjacent to the two real cowl clamp rings (NO full-cowl ribbing!)
    dzus_dots = (np.sin(ang_cowl * 24.0) ** 32) * (
        np.exp(-((y - 1.59) / 0.008) ** 2) + np.exp(-((y - 0.80) / 0.008) ** 2)
    ) * cowl_zone

    # Fabric rib scalloping on ailerons, elevators, and rudder (tag == 2)
    rib_wing = np.cos(ax * math.tau / 0.16) * (~is_rudder) * is_ctrl
    rib_rud = np.cos(z * math.tau / 0.14) * is_rudder
    fabric_relief = 0.20 * (rib_wing + rib_rud)

    height = (
        -0.55 * seam_mask
        + 0.32 * clamp_band
        - 0.18 * dzus_dots
        + fabric_relief
        + 0.045 * (n_fine - 0.5) * (1.0 - 0.5 * is_fuse)
        + 0.025 * (n_micro - 0.5)
    )

    albedo = albedo * (1.0 - 0.14 * seam_mask[..., None])
    ao_cavity = np.clip(ao * (1.0 - 0.20 * seam_mask), 0.25, 1.0)

    # 7. Weathering: Controlled ASh-82FN Exhaust Streak aft of stainless shield, subtle ShVAK scorch & oil streak
    ex_dy = np.clip(0.45 - y, 0.0, 2.5)
    ex_valid = ((y < 0.45) & (y > -1.80) & (ax > 0.36)).astype(np.float32) * (1.0 - 0.85 * heat_plate)
    ex_spread_z = 0.08 + 0.06 * ex_dy
    ex_center_z = -0.26 - 0.03 * ex_dy
    ex_profile = np.exp(-((z - ex_center_z) / ex_spread_z) ** 2) * np.exp(-ex_dy / 0.85) * ex_valid * (is_fuse | is_wing)
    ex_soot = np.clip(ex_profile * (0.42 + 0.26 * n_med), 0.0, 0.52)
    ex_core = np.clip(ex_profile ** 1.8 * (0.35 + 0.22 * n_fine), 0.0, 0.30)
    albedo = albedo * (1.0 - ex_soot[..., None]) + COL_SOOT_BROWN * (0.60 * ex_soot[..., None]) + COL_SOOT_DARK * (0.40 * ex_soot[..., None])
    albedo = albedo * (1.0 - 0.30 * ex_core[..., None]) + COL_SOOT_LEAD * (0.30 * ex_core[..., None])

    # Subtle 2x 20 mm ShVAK upper-nose blast scorching near troughs (|X|=0.130, Y=+1.92..+2.24, Z>+0.38)
    gun_dx = np.abs(ax - 0.130)
    gun_scorch = (
        is_fuse.astype(np.float32)
        * (y >= 1.92) * (y < 2.24)
        * (z > 0.38)
        * np.exp(-(gun_dx / 0.030) ** 2)
        * np.exp(-np.clip(2.22 - y, 0.0, 0.35) / 0.18)
    ) * 0.34
    albedo = albedo * (1.0 - gun_scorch[..., None]) + COL_SOOT_DARK * gun_scorch[..., None]

    # Aft mid-belly oil cooler seepage streak (behind Y = -2.24)
    oil_dy = np.clip(-2.24 - y, 0.0, 2.2)
    oil_streak = (
        (is_fuse | is_under).astype(np.float32)
        * (nz < -0.45) * (y < -2.22) * (y > -4.40)
        * np.exp(-(ax / (0.15 + 0.04 * oil_dy)) ** 2)
        * np.exp(-oil_dy / 1.10)
        * smoothstep(0.48, 0.84, n_fine)
    ) * 0.34
    albedo = albedo * (1.0 - oil_streak[..., None]) + COL_OIL * oil_streak[..., None]

    # Subtle duralumin cowling seam chipping + leading-edge wear
    cowl_chip = cowl_zone * (seam_mask > 0.35).astype(np.float32) * smoothstep(0.72, 0.88, n_fine) * 0.42
    le_wear = is_wing.astype(np.float32) * (w_frac < 0.035) * smoothstep(0.68, 0.88, n_fine) * 0.22
    albedo = albedo * (1.0 - cowl_chip[..., None]) + COL_METAL_CHIP * cowl_chip[..., None]
    albedo = albedo * (1.0 - le_wear[..., None]) + COL_PLY_WEAR * le_wear[..., None]

    # Subtle airfield dust spray behind main wheel tracks
    mud = (
        is_wing.astype(np.float32) * smoothstep(-0.45, -0.75, nz)
        * np.exp(-((ax - 1.40) / 0.32) ** 2)
        * smoothstep(0.35, -0.10, y) * (1.0 - smoothstep(-1.45, -1.70, y))
        * (0.30 + 0.40 * n_med)
    ) * 0.22
    albedo = albedo * (1.0 - mud[..., None]) + COL_DIRT * mud[..., None]

    albedo = np.clip(albedo * (0.88 + 0.12 * ao_cavity[..., None]), 0.0, 1.0)

    # 8. ORM (R=AO, G=Roughness, B=Metallic)
    roughness = np.full((H, W), 0.44, dtype=np.float32)
    roughness = np.where(is_fuse & (y > 0.56), 0.38, roughness)
    roughness = np.where(is_wing, 0.39, roughness)        # waxed aerodynamic birch-plywood wing
    roughness = np.where(is_ctrl, 0.60, roughness)        # doped fabric control surfaces
    roughness = np.where(is_spin, 0.30, roughness)        # glossy painted crimson spinner
    roughness = np.where(is_frame, 0.44, roughness)
    roughness += (n_med - 0.5) * 0.08 + (n_fine - 0.5) * 0.04
    roughness = roughness * (1.0 - 0.45 * antiglare) + 0.80 * (0.45 * antiglare)
    roughness = roughness * (1.0 - 0.60 * ex_soot) + 0.84 * (0.60 * ex_soot)
    roughness = roughness * (1.0 - 0.72 * heat_plate) + 0.32 * (0.72 * heat_plate)
    roughness = roughness * (1.0 - 0.80 * clamp_band) + 0.26 * (0.80 * clamp_band)
    roughness = roughness * (1.0 - 0.65 * oil_streak) + 0.24 * (0.65 * oil_streak)
    roughness = roughness * (1.0 - 0.70 * cowl_chip) + 0.28 * (0.70 * cowl_chip)
    roughness = np.clip(roughness, 0.18, 0.92)

    metallic = np.full((H, W), 0.04, dtype=np.float32)
    metallic = np.where(cowl_zone > 0.5, 0.10, metallic)
    metallic = np.maximum(metallic, 0.82 * heat_plate)
    metallic = np.maximum(metallic, 0.88 * clamp_band)
    metallic = np.maximum(metallic, 0.80 * cowl_chip)
    metallic = np.clip(metallic, 0.0, 0.92)

    # 9. Tangent-Space OpenGL (+Y) Normal Map (4K)
    gx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5 * 2.0
    gy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 0.5 * 2.0
    nz_n = np.ones_like(gx)
    inv_l = 1.0 / np.sqrt(gx * gx + gy * gy + nz_n * nz_n)
    nrm_rgb = np.stack([
        np.clip((-gx * inv_l * 0.5 + 0.5) * 255.0, 0, 255),
        np.clip((+gy * inv_l * 0.5 + 0.5) * 255.0, 0, 255),
        np.clip((nz_n * inv_l * 0.5 + 0.5) * 255.0, 0, 255),
    ], axis=-1).astype(np.uint8)

    bg_rgb = (COL_AMT11 * 255.0).astype(np.uint8)
    albedo_u8 = np.clip(albedo * 255.0, 0, 255).astype(np.uint8)
    albedo_u8[~valid] = bg_rgb
    nrm_rgb[~valid] = np.array([128, 128, 255], dtype=np.uint8)

    tex_dir.mkdir(parents=True, exist_ok=True)
    Image.fromarray(albedo_u8, mode="RGB").save(tex_dir / "la7_paint_albedo.png", optimize=True)
    Image.fromarray(nrm_rgb, mode="RGB").save(tex_dir / "la7_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.clip(ao_cavity * 255.0, 0, 255),
        np.clip(roughness * 255.0, 0, 255),
        np.clip(metallic * 255.0, 0, 255),
    ], axis=-1).astype(np.uint8)
    orm_4k[~valid] = np.array([255, 128, 8], dtype=np.uint8)
    Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS).save(
        tex_dir / "la7_camo_orm.png", optimize=True,
    )
    ao_u8 = np.clip(ao_cavity * 255.0, 0, 255).astype(np.uint8)
    ao_u8[~valid] = 255
    Image.fromarray(ao_u8, mode="L").resize((2048, 2048), Image.Resampling.LANCZOS).save(
        tex_dir / "la7_camo_ao.png", optimize=True,
    )
    print(f"[la7-skin] wrote 4K albedo/normal + 2K ORM/AO to {tex_dir}")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: python3 build_la7_skin.py <cache_dir> <texture_dir>")
    synthesize(Path(sys.argv[1]), Path(sys.argv[2]))
