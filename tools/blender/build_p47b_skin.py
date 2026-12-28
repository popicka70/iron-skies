"""4K photoreal PBR surface & paint synthesizer for the Republic P-47B Thunderbolt (razorback).

100% original procedural textures (Protected ADR-0015; zero external image inputs).

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`p47b_camo_ao.png`) baked by `build_p47b.py` and writes:

    <texture_dir>/p47b_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/p47b_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/p47b_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/p47b_camo_ao.png        (2048x2048 cavity-enriched AO)

Historical Airframe Identity (Spring 1943, USAAF 8th Air Force, ETO):
    Republic P-47B-RE Thunderbolt, serial 41-5938, codes HV-M,
    61st Fighter Squadron / 56th Fighter Group, Horsham St. Faith, UK, May 1943.
    - USAAF Olive Drab 41 upper surfaces and razorback flanks over Neutral Gray 43
      undersides along a softly undulating lower-flank demarcation, plus matte
      dark OD anti-glare panel along the forward upper cowling/nose spine
    - Crisp Spring 1943 8th Fighter Command ETO theatre identification markings:
      Insignia White 24-inch forward horse-collar cowling nose ring, horizontal
      Insignia White vertical fin/rudder stripe, and chordwise Insignia White
      horizontal tailplane stripes (mandated March-June 1943 to distinguish
      radial-engined P-47s from Fw 190s)
    - Authentic May 1942 - June 1943 USAAF national insignia: crisp pure-vector
      white five-point star on Insignia Blue disc (NO side bars) on both fuselage
      flanks, upper port wing, and lower starboard wing
    - Crisp pure-vector non-mirrored white 'HV' (ahead of star) / 'M' (aft of star)
      fuselage squadron codes and yellow-buff '41-5938' vertical fin serial
      readable left-to-right on BOTH port and starboard sides
    - Early P-47B all-metal stressed-skin Republic Alclad 24S-T panel seams,
      flush rivet rows, metal-covered elevators & rudder (no fabric scalloping),
      R-2800 cowling & 8x .50 cal wing gun-bay Dzus fasteners, subtle oil-canning
    - Wing-root non-skid walkways, red NO STEP stencils, yellow dorsal fuel-cap
      ring, 8x .50 M2 cordite blast scorching, and Pratt & Whitney R-2800-21
      wastegate & ventral GE C-1 turbosupercharger soot + oil seepage streaks.

Usage:
    python3 tools/blender/build_p47b_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# ---------------------------------------------------------------------------
# Calibrated Early-1943 USAAF 8th AF Olive Drab 41 / Neutral Gray 43 colours
# ---------------------------------------------------------------------------

COL_OD41 = np.array([79, 77, 48], dtype=np.float32) / 255.0               # USAAF Olive Drab 41
COL_OD41_FADE = np.array([98, 93, 63], dtype=np.float32) / 255.0          # Sun-chalked OD 41 upper skin
COL_OD41_PATCH = np.array([64, 70, 44], dtype=np.float32) / 255.0         # Depot OD / Medium Green touch-up
COL_OD_ANTIGLARE = np.array([52, 50, 34], dtype=np.float32) / 255.0       # Matte dark OD anti-glare deck
COL_NEUTRAL_GRAY = np.array([116, 119, 115], dtype=np.float32) / 255.0    # USAAF Neutral Gray 43
COL_ETO_WHITE = np.array([232, 230, 222], dtype=np.float32) / 255.0       # 1943 ETO theatre ID white
COL_INSIGNIA_BLUE = np.array([23, 43, 92], dtype=np.float32) / 255.0      # USAAF Insignia Blue (AN 502)
COL_INSIGNIA_WHITE = np.array([236, 234, 226], dtype=np.float32) / 255.0  # Insignia White (AN 511)
COL_SERIAL_YELLOW = np.array([226, 198, 92], dtype=np.float32) / 255.0    # USAAF Identification Yellow fin serial
COL_WALKWAY = np.array([31, 32, 31], dtype=np.float32) / 255.0            # Gritty non-skid wing walkway
COL_STENCIL_RED = np.array([168, 38, 32], dtype=np.float32) / 255.0       # NO STEP stencil red
COL_STENCIL_YELLOW = np.array([224, 182, 46], dtype=np.float32) / 255.0   # Yellow fuel-filler cap ring
COL_ALCLAD_CHIP = np.array([178, 184, 190], dtype=np.float32) / 255.0     # Exposed Alclad 24S-T chip
COL_SOOT_DARK = np.array([18, 17, 16], dtype=np.float32) / 255.0          # R-2800 / turbo charcoal soot
COL_SOOT_BROWN = np.array([56, 44, 32], dtype=np.float32) / 255.0         # Warm burnt-carbon exhaust halo
COL_SOOT_LEAD = np.array([98, 92, 80], dtype=np.float32) / 255.0          # 100-octane leaded pale grey-tan
COL_GUN_SCORCH = np.array([19, 18, 17], dtype=np.float32) / 255.0         # .50-cal M2 cordite & blast scorch
COL_OIL = np.array([18, 15, 11], dtype=np.float32) / 255.0                # Radial oil & hydraulic seepage
COL_DIRT = np.array([86, 78, 62], dtype=np.float32) / 255.0               # Wing-walk mud & scuff dust

# Exact P-47B geometry planforms matching tools/blender/build_p47b.py
THRUST_Z = 0.000
SPAN_HALF = 6.210
TAIL_SPAN_HALF = 2.500

_WING_X = np.array(
    [0.00, 0.70, 1.30, 1.80, 2.40, 3.00, 3.35, 4.00, 4.60, 5.20, 5.70, 6.05, 6.21],
    dtype=np.float32,
)
_WING_LE_Y = np.array(
    [1.08, 1.07, 0.94, 0.84, 0.81, 0.78, 0.765, 0.74, 0.713, 0.685, 0.610, 0.565, 0.550],
    dtype=np.float32,
)
_WING_TE_Y = np.array(
    [-2.05, -2.01, -1.86, -1.72, -1.63, -1.56, -1.519, -1.394, -1.196, -1.012, -0.680, -0.550, -0.540],
    dtype=np.float32,
)

_TAIL_X = np.array([0.00, 0.50, 1.00, 1.50, 2.00, 2.40, 2.50], dtype=np.float32)
_TAIL_LE_Y = np.array([-5.54, -5.62, -5.76, -5.92, -6.08, -6.28, -6.45], dtype=np.float32)
_TAIL_TE_Y = np.array([-7.24, -7.23, -7.20, -7.14, -7.05, -6.92, -6.82], dtype=np.float32)

_FIN_Z = np.array([0.10, 0.45, 0.80, 1.20, 1.60, 1.85, 2.084], dtype=np.float32)
_FIN_LE_Y = np.array([-5.36, -5.54, -5.655, -5.900, -6.145, -6.310, -6.700], dtype=np.float32)
_FIN_TE_Y = np.array([-7.36, -7.35, -7.340, -7.300, -7.165, -7.015, -6.700], dtype=np.float32)

# Exact 8x .50 M2 wing gun stations matching build_p47b.py (`Tube05`/`Tube07`)
GUN_XS = (2.737, 2.911, 3.057, 3.203)


# ---------------------------------------------------------------------------
# Fast deterministic 3D smooth value noise & 2D sampling utilities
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
# Pure-vector USAAF 45-deg block glyphs & 1942-43 USAAF White Star on Blue Disc
# ---------------------------------------------------------------------------


def draw_usaaf_glyph(
    draw: ImageDraw.ImageDraw,
    ch: str,
    x0: float,
    y0: float,
    w: float,
    h: float,
    stroke: float,
    fill: int = 255,
) -> None:
    """Draw a crisp WW2 USAAF 45-deg chamfered block character."""
    s = stroke
    x1 = x0 + w
    y1 = y0 + h
    xm = 0.5 * (x0 + x1)
    ym = 0.5 * (y0 + y1)
    c = s * 0.80

    def rect(ax, ay, bx, by):
        draw.rectangle([ax, ay, bx, by], fill=fill)

    def poly(pts):
        draw.polygon(pts, fill=fill)

    if ch == "H":
        rect(x0, y0, x0 + s, y1)
        rect(x1 - s, y0, x1, y1)
        rect(x0, ym - s * 0.50, x1, ym + s * 0.50)
    elif ch == "V":
        poly([
            (x0, y0), (x0 + s * 1.08, y0), (xm, y1 - s * 1.10),
            (x1 - s * 1.08, y0), (x1, y0),
            (xm + s * 0.62, y1), (xm - s * 0.62, y1),
        ])
    elif ch == "M":
        rect(x0, y0, x0 + s, y1)
        rect(x1 - s, y0, x1, y1)
        poly([
            (x0, y0), (x0 + s * 1.05, y0), (xm, ym + s * 0.30),
            (x1 - s * 1.05, y0), (x1, y0),
            (x1 - s * 0.30, y0 + s * 1.0), (xm + s * 0.45, ym + s * 1.15),
            (xm - s * 0.45, ym + s * 1.15), (x0 + s * 0.30, y0 + s * 1.0),
        ])
    elif ch == "N":
        rect(x0, y0, x0 + s, y1)
        rect(x1 - s, y0, x1, y1)
        poly([(x0, y0), (x0 + s * 1.08, y0), (x1, y1), (x1 - s * 1.08, y1)])
    elif ch in ("O", "0"):
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.polygon([
            (x0 + s + c * 0.30, y0 + s), (x1 - s - c * 0.30, y0 + s),
            (x1 - s, y0 + s + c * 0.30), (x1 - s, y1 - s - c * 0.30),
            (x1 - s - c * 0.30, y1 - s), (x0 + s + c * 0.30, y1 - s),
            (x0 + s, y1 - s - c * 0.30), (x0 + s, y0 + s + c * 0.30),
        ], fill=0)
    elif ch == "S":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y0 + s * 1.45),
            (x1 - s, y0 + s * 1.45), (x1 - s, y0 + s), (x0 + s, y0 + s),
            (x0 + s, ym - s * 0.45), (x1 - c, ym - s * 0.45), (x1, ym - s * 0.45 + c),
            (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c),
            (x0, y1 - s * 1.45), (x0 + s, y1 - s * 1.45), (x0 + s, y1 - s),
            (x1 - s, y1 - s), (x1 - s, ym + s * 0.45), (x0 + c, ym + s * 0.45),
            (x0, ym + s * 0.45 - c), (x0, y0 + c),
        ])
    elif ch == "T":
        rect(x0, y0, x1, y0 + s)
        rect(xm - s * 0.55, y0, xm + s * 0.55, y1)
    elif ch == "E":
        rect(x0, y0, x0 + s, y1)
        rect(x0, y0, x1, y0 + s)
        rect(x0, ym - s * 0.48, x1 - w * 0.14, ym + s * 0.52)
        rect(x0, y1 - s, x1, y1)
    elif ch == "P":
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.4),
            (x1 - c, ym + s * 0.4), (x0, ym + s * 0.4),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.4], fill=0)
        rect(x0, y0, x0 + s, y1)
    elif ch == "1":
        rect(xm - s * 0.50, y0, xm + s * 0.50, y1)
        poly([
            (xm - s * 0.50, y0), (xm + s * 0.20, y0),
            (x0 + w * 0.14, y0 + h * 0.24), (x0 + w * 0.14, y0 + h * 0.36),
        ])
        rect(x0 + w * 0.15, y1 - s, x1 - w * 0.15, y1)
    elif ch == "3":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.3), (x1 - c * 0.5, ym),
            (x1, ym + c * 0.3), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c),
            (x0, y1 - s * 1.4), (x0 + s, y1 - s * 1.4), (x0 + s, y1 - s), (x1 - s, y1 - s),
            (x1 - s, ym + s * 0.45), (x0 + w * 0.28, ym + s * 0.45), (x0 + w * 0.28, ym - s * 0.45),
            (x1 - s, ym - s * 0.45), (x1 - s, y0 + s), (x0 + s, y0 + s), (x0 + s, y0 + s * 1.4),
            (x0, y0 + s * 1.4), (x0, y0 + c),
        ])
    elif ch == "4":
        poly([
            (x0 + w * 0.56, y0), (x0 + w * 0.56 + s, y0),
            (x0 + s, ym + s * 0.22), (x0, ym + s * 0.22),
        ])
        rect(x0, ym, x1, ym + s)
        rect(x0 + w * 0.56, y0, x0 + w * 0.56 + s, y1)
    elif ch == "5":
        rect(x0, y0, x1, y0 + s)
        rect(x0, y0, x0 + s, ym + s * 0.35)
        poly([
            (x0, ym - s * 0.45), (x1 - c, ym - s * 0.45), (x1, ym - s * 0.45 + c),
            (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c),
            (x0, y1 - s * 1.35), (x0 + s, y1 - s * 1.35), (x0 + s, y1 - s),
            (x1 - s, y1 - s), (x1 - s, ym + s * 0.45), (x0, ym + s * 0.45),
        ])
    elif ch == "8":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.35), (x1 - c * 0.55, ym),
            (x1, ym + c * 0.35), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c),
            (x0, ym + c * 0.35), (x0 + c * 0.55, ym), (x0, ym - c * 0.35), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.46], fill=0)
        draw.rectangle([x0 + s, ym + s * 0.46, x1 - s, y1 - s], fill=0)
    elif ch == "9":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c), (x1 - c, y1),
            (x0 + c, y1), (x0, y1 - c), (x0, y1 - s * 1.40), (x0 + s, y1 - s * 1.40),
            (x0 + s, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.45),
            (x0 + c, ym + s * 0.45), (x0, ym + s * 0.45 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.45], fill=0)
    elif ch == "-":
        rect(x0 + w * 0.14, ym - s * 0.48, x1 - w * 0.14, ym + s * 0.48)


def rasterize_usaaf_string(
    text: str,
    u_centers_m: list[float],
    v_center_m: float,
    height_m: float,
    width_m: float,
    stroke_m: float,
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 280,
    mirror_u: bool = False,
) -> np.ndarray:
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)

    gw = int(round(width_m * ppm))
    gh = int(round(height_m * ppm))
    gs = max(2, int(round(stroke_m * ppm)))
    pad = 6
    for ch, uc in zip(text, u_centers_m):
        if ch == " ":
            continue
        ch_w = int(round(gw * 0.62)) if ch == "-" else gw
        glyph = Image.new("L", (ch_w + 2 * pad, gh + 2 * pad), 0)
        gd = ImageDraw.Draw(glyph)
        draw_usaaf_glyph(gd, ch, pad, pad, ch_w, gh, gs, fill=255)
        if mirror_u:
            glyph = glyph.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        px = int(round((uc - u0) * ppm - (ch_w + 2 * pad) * 0.5))
        py = int(round((v1 - v_center_m) * ppm - (gh + 2 * pad) * 0.5))
        img.paste(glyph, (px, py), glyph)

    img = img.filter(ImageFilter.GaussianBlur(0.65))
    return np.asarray(img, dtype=np.float32) / 255.0


def star_on_disc_masks(
    u: np.ndarray,
    v: np.ndarray,
    cu: float,
    cv: float,
    r: float,
    star_up_sign: float = 1.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Authentic May 1942 - June 1943 USAAF White Five-Point Star on Insignia Blue Disc (NO bars)."""
    du = u - cu
    dv = (v - cv) * star_up_sign
    rad = np.hypot(du, dv)
    aa = max(0.0022, r * 0.010)

    disc_blue = 1.0 - smoothstep(r - aa, r + aa, rad)

    r_star = r * 0.96
    r_inner = r_star * 0.38196601
    ang = np.arctan2(du, dv)
    sec = (ang + math.pi / 5.0) % (2.0 * math.pi / 5.0) - math.pi / 5.0
    sec_abs = np.abs(sec)
    c_val = math.cos(math.pi / 5.0)
    s_val = math.sin(math.pi / 5.0)
    denom = (r_inner * s_val) * np.cos(sec_abs) + (r_star - r_inner * c_val) * np.sin(sec_abs)
    r_edge = (r_star * r_inner * s_val) / np.maximum(denom, 1e-5)
    star_white = 1.0 - smoothstep(r_edge - aa, r_edge + aa, rad)

    blue = np.clip(disc_blue * (1.0 - star_white), 0.0, 1.0)
    return blue.astype(np.float32), star_white.astype(np.float32)


def wing_le_te(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return (
        np.interp(abs_x, _WING_X, _WING_LE_Y).astype(np.float32),
        np.interp(abs_x, _WING_X, _WING_TE_Y).astype(np.float32),
    )


def tail_le_te(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return (
        np.interp(abs_x, _TAIL_X, _TAIL_LE_Y).astype(np.float32),
        np.interp(abs_x, _TAIL_X, _TAIL_TE_Y).astype(np.float32),
    )


def fin_le_te(z: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    return (
        np.interp(z, _FIN_Z, _FIN_LE_Y).astype(np.float32),
        np.interp(z, _FIN_Z, _FIN_TE_Y).astype(np.float32),
    )


# ---------------------------------------------------------------------------
# Main 4K PBR Texture Synthesizer
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, out_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("[p47b-skin] Loading 4K geometry buffers & 2K Cycles AO...")
    pos = np.load(cache / "pos.npy") - 20.0
    nrm = np.load(cache / "nrm.npy") * 2.0 - 1.0
    tag = np.load(cache / "tag.npy")
    H, W, _ = pos.shape

    ao_raw_path = cache / "ao_raw.png"
    if not ao_raw_path.exists():
        ao_raw_path = out / "p47b_camo_ao.png"
    ao_img = Image.open(ao_raw_path).convert("L").resize((W, H), Image.Resampling.BILINEAR)
    ao_4k = np.asarray(ao_img, dtype=np.float32) / 255.0

    X = pos[:, :, 0]
    Y = pos[:, :, 1]
    Z = pos[:, :, 2]
    absX = np.abs(X)
    Nx = nrm[:, :, 0]
    Ny = nrm[:, :, 1]
    Nz = nrm[:, :, 2]
    del pos, nrm

    tag_id = np.rint(tag[:, :, 0] * 10.0).astype(np.int32)
    valid = tag[:, :, 1] > 0.25
    del tag

    # Part tags:
    #   0 = Fuselage + chin duct + intercooler gills + ventral turbo shroud
    #   1 = Fixed Wings
    #   3 = Horizontal Tailplanes
    #   4 = Vertical Fin
    #   5 = Metal-covered Control Surfaces (Flaps, Ailerons, early P-47B Elevators & Rudder)
    #   7 = Main & Tail Gear Doors
    is_fuse = tag_id == 0
    is_cowl = is_fuse & (Y > 1.20)
    is_wing = tag_id == 1
    is_tailplane = tag_id == 3
    is_fin = tag_id == 4
    is_ctrl = tag_id == 5
    is_doors = tag_id == 7

    # Split control surfaces spatially into wing controls, elevators, and rudder (all metal on early P-47B!)
    is_wing_ctrl = is_ctrl & (Y > -3.5)
    is_elevator = is_ctrl & (Y <= -3.5) & (absX > 0.14)
    is_rudder = is_ctrl & (Y <= -3.5) & (absX <= 0.14)

    is_wing_all = is_wing | is_wing_ctrl
    is_fin_all = is_fin | is_rudder
    is_tail_all = is_tailplane | is_elevator

    w_le, w_te = wing_le_te(absX)
    chord = np.maximum(w_le - w_te, 0.10)
    c_frac = np.clip((w_le - Y) / chord, 0.0, 1.0)

    t_le, t_te = tail_le_te(absX)
    t_chord = np.maximum(t_le - t_te, 0.10)
    tc_frac = np.clip((t_le - Y) / t_chord, 0.0, 1.0)

    f_le, f_te = fin_le_te(Z)
    f_chord = np.maximum(f_le - f_te, 0.10)
    fc_frac = np.clip((f_le - Y) / f_chord, 0.0, 1.0)

    # =========================================================================
    # 1. MULTI-SCALE 3D WORLD-SPACE PROCEDURAL NOISE FIELDS
    # =========================================================================
    print("[p47b-skin] Generating multi-scale 3D noise fields...")
    n_broad = value_noise_3d(X, Y, Z, 0.90, 471)
    n_mid = value_noise_3d(X, Y, Z, 3.10, 472)
    n_fine = value_noise_3d(X, Y, Z, 11.0, 473)
    n_micro = value_noise_3d(X, Y, Z, 32.0, 474)
    n_stream = value_noise_3d(X * 4.5, Y * 0.45, Z * 4.5, 1.0, 475)
    n_stream_fine = value_noise_3d(X * 11.0, Y * 1.10, Z * 11.0, 1.0, 476)

    # =========================================================================
    # 2. STRESSED-SKIN PANEL GRID & PER-PANEL ALCLAD TONAL VARIATION
    # =========================================================================
    fuse_y_stops = np.array(
        [-6.35, -5.70, -5.05, -4.40, -3.75, -3.10, -2.45, -1.80, -1.15, -0.50,
         0.15, 0.80, 1.45, 1.95, 2.38, 2.75],
        dtype=np.float32,
    )
    fuse_z_stops = np.array([-0.82, -0.40, 0.02, 0.44, 0.82], dtype=np.float32)
    wing_x_stops = np.array([1.05, 1.65, 2.25, 2.85, 3.45, 4.05, 4.65, 5.25, 5.75], dtype=np.float32)
    fin_z_stops = np.array([0.45, 0.85, 1.25, 1.65, 1.95], dtype=np.float32)

    fuse_iy = np.searchsorted(fuse_y_stops, Y).astype(np.int32)
    fuse_iz = np.searchsorted(fuse_z_stops, Z).astype(np.int32)
    wing_ix = np.searchsorted(wing_x_stops, absX).astype(np.int32) * np.where(X >= 0, 1, -1)
    wing_ic = np.searchsorted(np.array([0.22, 0.50, 0.74], dtype=np.float32), c_frac).astype(np.int32)
    fin_iz = np.searchsorted(fin_z_stops, Z).astype(np.int32)

    pid_a = np.where(is_fuse, fuse_iy, np.where(is_wing_all, wing_ix, np.where(is_fin_all, fin_iz, (absX * 2.0).astype(np.int32))))
    pid_b = np.where(is_fuse, fuse_iz, np.where(is_wing_all, wing_ic, np.where(is_fin_all, (fc_frac * 3.0).astype(np.int32), (tc_frac * 2.0).astype(np.int32))))
    panel_hash = _hash3(pid_a, pid_b, tag_id, 407)
    panel_hash2 = _hash3(pid_a, pid_b, tag_id, 917)

    # =========================================================================
    # 3. BASE CAMOUFLAGE: OLIVE DRAB 41 / NEUTRAL GRAY 43 + 1943 ETO ID BANDS
    # =========================================================================
    print("[p47b-skin] Painting early-1943 56th FG OD 41 / NG 43 + white ETO nose ring & tail stripes...")

    # Softly undulating OD 41 / Neutral Gray 43 lower-flank demarcation
    demarc_z = (
        np.interp(
            Y,
            np.array([-6.60, -5.20, -3.60, -2.00, 0.00, 1.60, 2.90], dtype=np.float32),
            np.array([-0.05, -0.25, -0.46, -0.58, -0.62, -0.58, -0.48], dtype=np.float32),
        )
        + (n_broad - 0.5) * 0.12
        + (n_mid - 0.5) * 0.04
    )

    fuse_od_w = smoothstep(-0.07, 0.07, Z - demarc_z) * smoothstep(-0.62, -0.22, Nz)
    wing_od_w = smoothstep(-0.16, 0.14, Nz + np.where(c_frac < 0.06, 0.18, 0.0))
    tail_od_w = smoothstep(-0.16, 0.14, Nz + np.where(tc_frac < 0.08, 0.16, 0.0))
    fin_od_w = np.ones((H, W), dtype=np.float32)
    doors_od_w = np.zeros((H, W), dtype=np.float32)  # Main & tail gear doors Neutral Gray 43

    od_w = np.where(
        is_fin_all,
        fin_od_w,
        np.where(
            is_wing_all,
            wing_od_w,
            np.where(
                is_tail_all,
                tail_od_w,
                np.where(is_doors, doors_od_w, fuse_od_w),
            ),
        ),
    ).astype(np.float32)

    sun_exp = np.clip((Nz + 0.18) / 1.18, 0.0, 1.0)
    od_fade = np.clip(sun_exp * (0.26 + 0.40 * n_broad) + 0.15 * (n_mid - 0.5), 0.0, 0.62)
    depot_mottle = smoothstep(0.58, 0.78, 0.65 * n_broad + 0.35 * n_mid) * 0.30
    od_col = COL_OD41[None, None, :] * (1.0 - od_fade[:, :, None]) + COL_OD41_FADE[None, None, :] * od_fade[:, :, None]
    od_col = od_col * (1.0 - depot_mottle[:, :, None]) + COL_OD41_PATCH[None, None, :] * depot_mottle[:, :, None]
    od_col *= (0.93 + 0.14 * panel_hash[:, :, None]) * (0.97 + 0.06 * n_fine[:, :, None])

    ng_col = COL_NEUTRAL_GRAY[None, None, :] * (
        (0.95 + 0.10 * panel_hash[:, :, None]) * (0.96 + 0.08 * n_broad[:, :, None]) * (0.98 + 0.04 * n_fine[:, :, None])
    )
    albedo = ng_col * (1.0 - od_w[:, :, None]) + od_col * od_w[:, :, None]

    # Matte dark Olive Drab anti-glare panel along forward nose crown (Y = -0.10..+2.36)
    anti_glare_m = np.where(
        is_fuse & (Y > -0.12) & (Y < 2.38) & (Nz > 0.38),
        smoothstep(-0.12, 0.02, Y) * smoothstep(2.38, 2.28, Y) * smoothstep(0.45, 0.32, absX),
        0.0,
    ).astype(np.float32)
    ag_col = COL_OD_ANTIGLARE[None, None, :] * (0.94 + 0.10 * (n_mid[:, :, None] - 0.5))
    albedo = albedo * (1.0 - anti_glare_m[:, :, None]) + ag_col * anti_glare_m[:, :, None]

    # --- Spring 1943 8th AF ETO White Identification Markings ---
    # 1. Crisp 24-inch White Cowling Nose Ring (Y in [+2.36, +2.90], wraps full horse-collar cowl!)
    cowl_ring_m = np.where(
        is_fuse & (Y >= 2.34),
        smoothstep(2.345, 2.375, Y),
        0.0,
    ).astype(np.float32)
    # 2. Crisp 12-inch White Horizontal Band across Vertical Fin & Rudder (Z in [1.30, 1.60])
    fin_band_m = np.where(
        is_fin_all & (Z >= 1.28) & (Z <= 1.62),
        smoothstep(1.285, 1.310, Z) * smoothstep(1.615, 1.590, Z),
        0.0,
    ).astype(np.float32)
    # 3. Crisp 12-inch White Chordwise Stripes across Horizontal Stabilizers & Elevators (|X| in [1.18, 1.48])
    tail_band_m = np.where(
        is_tail_all & (absX >= 1.16) & (absX <= 1.50),
        smoothstep(1.165, 1.190, absX) * smoothstep(1.495, 1.470, absX),
        0.0,
    ).astype(np.float32)

    eto_white_m = np.maximum.reduce([cowl_ring_m, fin_band_m, tail_band_m])
    eto_col = COL_ETO_WHITE[None, None, :] * (0.94 + 0.08 * (n_mid[:, :, None] - 0.5) + 0.04 * (n_fine[:, :, None] - 0.5))
    albedo = albedo * (1.0 - eto_white_m[:, :, None]) + eto_col * eto_white_m[:, :, None]

    # =========================================================================
    # 4. 61ST FS / 56TH FG (HV-M, 41-5938) MARKINGS & 1942-43 USAAF STAR DISC
    # =========================================================================
    print("[p47b-skin] Painting 1942-43 USAAF White Star on Blue Disc, non-mirrored HV / M & 41-5938...")
    mark_grain = 0.94 + 0.10 * (n_mid[:, :, None] - 0.5) + 0.04 * (n_fine[:, :, None] - 0.5)

    # --- A. Fuselage 1942-43 White Star on Blue Disc (Y = -3.82, Z = +0.16, r = 0.34 m) ---
    fuse_flank_star = is_fuse & (absX > 0.25) & (np.abs(Nx) > 0.42) & (Y > -4.25) & (Y < -3.38) & (Z > -0.30) & (Z < 0.65)
    sb_blue_f, sb_white_f = star_on_disc_masks(Y, Z, -3.82, 0.16, 0.34, star_up_sign=1.0)
    sb_blue_f = np.where(fuse_flank_star, sb_blue_f, 0.0)
    sb_white_f = np.where(fuse_flank_star, sb_white_f, 0.0)

    # --- B. Wing 1942-43 White Star on Blue Disc (Upper Port & Lower Starboard) ---
    in_wing_up_l = is_wing_all & (Nz > 0.35) & (X < -3.00) & (X > -5.50)
    sb_blue_wu, sb_white_wu = star_on_disc_masks(X, Y, -4.15, -0.18, 0.54, star_up_sign=1.0)
    sb_blue_wu = np.where(in_wing_up_l, sb_blue_wu, 0.0)
    sb_white_wu = np.where(in_wing_up_l, sb_white_wu, 0.0)

    in_wing_lo_r = is_wing_all & (Nz < -0.35) & (X > 3.00) & (X < 5.50)
    sb_blue_wl, sb_white_wl = star_on_disc_masks(X, Y, 4.15, -0.18, 0.54, star_up_sign=1.0)
    sb_blue_wl = np.where(in_wing_lo_r, sb_blue_wl, 0.0)
    sb_white_wl = np.where(in_wing_lo_r, sb_white_wl, 0.0)

    # --- C. Non-Mirrored White 'HV' (ahead of star) & 'M' (aft of star) Fuselage Codes ---
    # Starboard (+X, Nx > 0): looking at starboard side, left is -Y (tail), right is +Y (nose) -> mirror_u=False!
    # Wait: USAAF squadron codes read LEFT-TO-RIGHT on BOTH sides with squadron code AHEAD of star:
    #   Port side (-X, looking from port): left is +Y (nose), right is -Y (tail) -> 'H' at -2.52, 'V' at -2.96, Star at -3.82, 'M' at -4.58 (mirror_u=True!)
    #   Stbd side (+X, looking from stbd): left is -Y (tail), right is +Y (nose) -> 'M' at -4.58, Star at -3.82, 'H' at -2.96, 'V' at -2.52 (mirror_u=False!)
    fuse_stbd_code = is_fuse & (X > 0.25) & (Nx > 0.42) & (Y > -5.05) & (Y < -2.15) & (Z > -0.25) & (Z < 0.72)
    fuse_port_code = is_fuse & (X < -0.25) & (Nx < -0.42) & (Y > -5.05) & (Y < -2.15) & (Z > -0.25) & (Z < 0.72)
    code_u_range = (-5.10, -2.10)
    code_v_range = (-0.28, 0.75)

    code_hv_stbd = rasterize_usaaf_string(
        "HV", [-2.96, -2.54], 0.22, 0.46, 0.28, 0.072,
        code_u_range, code_v_range, ppm=280, mirror_u=False,
    )
    code_hv_port = rasterize_usaaf_string(
        "HV", [-2.54, -2.96], 0.22, 0.46, 0.28, 0.072,
        code_u_range, code_v_range, ppm=280, mirror_u=True,
    )
    code_m_stbd = rasterize_usaaf_string(
        "M", [-4.58], 0.16, 0.44, 0.30, 0.070,
        code_u_range, code_v_range, ppm=280, mirror_u=False,
    )
    code_m_port = rasterize_usaaf_string(
        "M", [-4.58], 0.16, 0.44, 0.30, 0.070,
        code_u_range, code_v_range, ppm=280, mirror_u=True,
    )
    codes_white = np.maximum.reduce([
        np.where(fuse_stbd_code, sample_2d(code_hv_stbd, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_port_code, sample_2d(code_hv_port, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_stbd_code, sample_2d(code_m_stbd, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_port_code, sample_2d(code_m_port, Y, Z, code_u_range, code_v_range), 0.0),
    ])
    del code_hv_stbd, code_hv_port, code_m_stbd, code_m_port

    # --- D. Non-Mirrored Yellow '41-5938' Vertical Fin Serial (cleanly below white fin ID stripe!) ---
    fin_stbd = is_fin_all & (Nx > 0.32) & (Z > 0.62) & (Z < 1.20)
    fin_port = is_fin_all & (Nx < -0.32) & (Z > 0.62) & (Z < 1.20)
    fin_u_range = (-7.20, -5.80)
    fin_v_range = (0.62, 1.20)
    ser_text = "41-5938"
    ser_ys_stbd = [-6.94 + i * 0.115 for i in range(len(ser_text))]
    ser_ys_port = list(reversed(ser_ys_stbd))
    ser_stbd = rasterize_usaaf_string(
        ser_text, ser_ys_stbd, 0.92, 0.165, 0.092, 0.024,
        fin_u_range, fin_v_range, ppm=320, mirror_u=False,
    )
    ser_port = rasterize_usaaf_string(
        ser_text, ser_ys_port, 0.92, 0.165, 0.092, 0.024,
        fin_u_range, fin_v_range, ppm=320, mirror_u=True,
    )
    fin_serial_m = np.maximum(
        np.where(fin_stbd, sample_2d(ser_stbd, Y, Z, fin_u_range, fin_v_range), 0.0),
        np.where(fin_port, sample_2d(ser_port, Y, Z, fin_u_range, fin_v_range), 0.0),
    )
    del ser_stbd, ser_port

    # --- E. Upper Wing Non-Skid Walkways, Red NO STEP Stencils & Yellow Fuel-Filler Cap ---
    wing_walk_m = np.where(
        is_wing & (Nz > 0.45) & (absX > 0.66) & (absX < 1.20) & (c_frac > 0.22) & (c_frac < 0.72),
        smoothstep(0.66, 0.70, absX) * smoothstep(1.20, 1.16, absX)
        * smoothstep(0.22, 0.25, c_frac) * smoothstep(0.72, 0.69, c_frac),
        0.0,
    )
    walk_red_line = np.where(
        is_wing_all & (Nz > 0.45) & (absX > 0.68) & (absX < 3.30) & (
            (np.abs(c_frac - 0.74) < 0.008)
            | ((np.abs(absX - 1.21) < 0.016) & (c_frac > 0.22) & (c_frac < 0.74))
        ),
        0.88,
        0.0,
    )
    ns_text = "NO STEP"
    ns_u_r = (0.72, 1.32)
    ns_u_l = (-1.32, -0.72)
    ns_v = (-1.90, -1.25)
    ns_img_r = rasterize_usaaf_string(
        ns_text, [0.80 + i * 0.072 for i in range(len(ns_text))], -1.56,
        0.078, 0.048, 0.013, ns_u_r, ns_v, ppm=300, mirror_u=False,
    )
    ns_img_l = rasterize_usaaf_string(
        ns_text, [-1.23 + i * 0.072 for i in range(len(ns_text))], -1.56,
        0.078, 0.048, 0.013, ns_u_l, ns_v, ppm=300, mirror_u=False,
    )
    ns_red_r = np.where(is_wing_all & (Nz > 0.45) & (X > 0.72) & (X < 1.32), sample_2d(ns_img_r, X, Y, ns_u_r, ns_v), 0.0)
    ns_red_l = np.where(is_wing_all & (Nz > 0.45) & (X < -0.72) & (X > -1.32), sample_2d(ns_img_l, X, Y, ns_u_l, ns_v), 0.0)
    walk_red_line = np.maximum.reduce([walk_red_line, ns_red_r * 0.90, ns_red_l * 0.90])
    del ns_img_r, ns_img_l, ns_red_r, ns_red_l

    # Yellow fuel-filler cap ring on razorback dorsal spine (Y = -2.35)
    cap_d_spine = np.hypot(X, Y - (-2.35))
    fuel_ring = np.where(
        is_fuse & (Nz > 0.55) & (cap_d_spine < 0.092),
        smoothstep(0.092, 0.080, cap_d_spine) * smoothstep(0.052, 0.062, cap_d_spine),
        0.0,
    )

    # Composite all USAAF markings onto albedo
    blue_all = np.maximum.reduce([sb_blue_f, sb_blue_wu, sb_blue_wl])
    white_insig = np.maximum.reduce([sb_white_f, sb_white_wu, sb_white_wl, codes_white])
    albedo = albedo * (1.0 - blue_all[:, :, None]) + (COL_INSIGNIA_BLUE[None, None, :] * mark_grain) * blue_all[:, :, None]
    albedo = albedo * (1.0 - white_insig[:, :, None]) + (COL_INSIGNIA_WHITE[None, None, :] * mark_grain) * white_insig[:, :, None]
    albedo = albedo * (1.0 - fin_serial_m[:, :, None]) + (COL_SERIAL_YELLOW[None, None, :] * mark_grain) * fin_serial_m[:, :, None]

    walk_col = albedo * 0.52 + COL_WALKWAY[None, None, :] * (0.44 + 0.14 * n_fine[:, :, None])
    albedo = albedo * (1.0 - wing_walk_m[:, :, None]) + walk_col * wing_walk_m[:, :, None]
    albedo = albedo * (1.0 - walk_red_line[:, :, None]) + COL_STENCIL_RED[None, None, :] * walk_red_line[:, :, None]
    albedo = albedo * (1.0 - fuel_ring[:, :, None]) + COL_STENCIL_YELLOW[None, None, :] * fuel_ring[:, :, None]

    marking_mask = np.clip(blue_all + white_insig + eto_white_m + fin_serial_m + walk_red_line + fuel_ring, 0.0, 1.0)
    del sb_blue_f, sb_white_f, sb_blue_wu, sb_white_wu, sb_blue_wl, sb_white_wl
    del codes_white, fin_serial_m, blue_all, white_insig

    # =========================================================================
    # 5. 4K PHYSICAL RELIEF: ALL-METAL PANEL SEAMS, FLUSH RIVETS, GUN BAYS, DZUS
    # =========================================================================
    print("[p47b-skin] Synthesizing 4K all-metal stressed-skin seams, rivets & Dzus fasteners...")
    height = np.zeros((H, W), dtype=np.float32)
    cavity = np.ones((H, W), dtype=np.float32)
    wear_edge_prox = np.zeros((H, W), dtype=np.float32)

    def add_groove(dist_m: np.ndarray, mask: np.ndarray, width_m: float, depth: float, cav: float, edge_wear: float = 0.0):
        g = np.where(mask, np.exp(-((dist_m / width_m) ** 2)), 0.0)
        height[:] -= g * depth
        cavity[:] *= 1.0 - g * cav
        if edge_wear > 0.0:
            ew = np.where(mask, np.exp(-((dist_m / (width_m * 4.2)) ** 2)) * edge_wear, 0.0)
            np.maximum(wear_edge_prox, ew, out=wear_edge_prox)

    for fy in fuse_y_stops:
        ew = 0.62 if fy > 1.4 else 0.24
        add_groove(np.abs(Y - float(fy)), is_fuse, 0.0034, 0.48, 0.30, edge_wear=ew)
    for fz in fuse_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fuse & (Y > -6.3) & (Y < 2.80), 0.0032, 0.36, 0.22, edge_wear=0.24)

    # R-2800 cowling quick-release Dzus fasteners (Y = 1.45, 1.95, 2.38)
    cowl_ang = np.arctan2(Z - THRUST_Z, X)
    dzus_ang_mod = np.abs(((cowl_ang * 0.65 + 0.052) % 0.104) - 0.052)
    dzus_d = np.minimum(
        np.hypot(np.abs(Y - 1.45), dzus_ang_mod),
        np.minimum(
            np.hypot(np.abs(Y - 1.95), dzus_ang_mod),
            np.hypot(np.abs(Y - 2.38), dzus_ang_mod),
        ),
    )
    dzus_ring = np.where(is_cowl & (Y > 1.30), np.exp(-((dzus_d - 0.0085) / 0.0028) ** 2), 0.0)
    dzus_ctr = np.where(is_cowl & (Y > 1.30), 1.0 - smoothstep(0.0052, 0.0088, dzus_d), 0.0)
    height[:] -= dzus_ring * 0.44
    height[:] += dzus_ctr * 0.14
    cavity[:] *= 1.0 - dzus_ring * 0.34

    # Wing spars & rib seams
    for cf_s, dep in ((0.22, 0.46), (0.50, 0.40), (0.74, 0.54)):
        add_groove(np.abs(c_frac - cf_s) * chord, is_wing_all & (absX > 0.68) & (absX < 6.05), 0.0036, dep, 0.30, edge_wear=0.28)
    for wx in wing_x_stops:
        add_groove(np.abs(absX - float(wx)), is_wing_all & (c_frac > 0.04) & (c_frac < 0.96), 0.0033, 0.38, 0.24, edge_wear=0.22)

    # Upper wing 8x .50-cal M2 Browning gun-bay & ammo-bay hinged doors (|X| = 2.58..3.42, c = 0.14..0.56)
    gb_d = np.minimum(
        np.minimum(np.abs(absX - 2.58), np.abs(absX - 3.42)) + np.where((c_frac >= 0.14) & (c_frac <= 0.56), 0.0, 1.0),
        np.minimum(np.abs(c_frac - 0.14) * chord, np.abs(c_frac - 0.56) * chord) + np.where((absX >= 2.58) & (absX <= 3.42), 0.0, 1.0),
    )
    add_groove(gb_d, is_wing & (Nz > 0.45), 0.0040, 0.58, 0.40, edge_wear=0.66)
    add_groove(np.abs(absX - 3.00), is_wing & (Nz > 0.45) & (c_frac > 0.14) & (c_frac < 0.56), 0.0036, 0.50, 0.34, edge_wear=0.50)

    # Underwing shell-ejector chutes aligned with exact P-47B gun stations
    eject_d = np.full((H, W), 1.0, dtype=np.float32)
    for gx in GUN_XS:
        le_g, te_g = wing_le_te(np.array(gx, dtype=np.float32))
        y_ej = float(le_g - 0.38 * (le_g - te_g))
        d_rect = np.maximum(np.abs(absX - gx) - 0.028, np.abs(Y - y_ej) - 0.072)
        eject_d = np.minimum(eject_d, np.maximum(d_rect, 0.0))
    eject_slot = np.where(is_wing & (Nz < -0.45), 1.0 - smoothstep(0.002, 0.009, eject_d), 0.0)
    height[:] -= eject_slot * 0.65
    cavity[:] *= 1.0 - eject_slot * 0.72

    # All-metal tailplane, elevator, fin & rudder panel seams (early P-47B had metal-covered rudder & elevators!)
    for tx in (0.65, 1.25, 1.85, 2.25):
        add_groove(np.abs(absX - tx), is_tail_all, 0.0033, 0.38, 0.24)
    add_groove(np.abs(tc_frac - 0.35) * t_chord, is_tailplane, 0.0033, 0.40, 0.26)
    for fz in fin_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fin_all, 0.0033, 0.38, 0.24)
    add_groove(np.abs(fc_frac - 0.44) * f_chord, is_fin, 0.0033, 0.40, 0.26)
    # Metal rudder trim tab seam
    rt_d = np.minimum(
        np.minimum(np.abs(Z - 0.40), np.abs(Z - 1.05)) + np.where(Y < -7.12, 0.0, 1.0),
        np.abs(Y - (-7.12)) + np.where((Z >= 0.40) & (Z <= 1.05), 0.0, 1.0),
    )
    add_groove(rt_d, is_rudder, 0.0034, 0.46, 0.32)

    # Flush-riveted Republic Alclad rivet rows across fuselage, wings & metal tail surfaces
    riv_y = np.abs(((Y + 0.036) % 0.072) - 0.036)
    riv_x = np.abs(((absX + 0.040) % 0.080) - 0.040)

    riv_fuse_d = np.full((H, W), 1.0, dtype=np.float32)
    for rz in fuse_z_stops:
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Z - float(rz)) - 0.018, riv_y))
    riv_fuse = np.where(is_fuse, 1.0 - smoothstep(0.0036, 0.0070, riv_fuse_d), 0.0)

    riv_wing_d = np.minimum(
        np.hypot(np.abs((c_frac - 0.22) * chord) - 0.019, riv_x),
        np.minimum(
            np.hypot(np.abs((c_frac - 0.50) * chord) - 0.019, riv_x),
            np.hypot(np.abs((c_frac - 0.74) * chord) - 0.019, riv_x),
        ),
    )
    riv_wing = np.where(is_wing, 1.0 - smoothstep(0.0036, 0.0070, riv_wing_d), 0.0)

    riv_all = np.maximum(riv_fuse, riv_wing)
    height[:] -= riv_all * 0.14
    cavity[:] *= 1.0 - riv_all * 0.11

    # Subtle stressed-skin oil-canning relief across Alclad bays
    oil_can = (
        np.sin(Y * 6.2 + n_broad * 3.0) * np.sin((absX + Z) * 6.8 + n_mid * 2.4) * 0.046
        + (n_mid - 0.5) * 0.030
        + (n_micro - 0.5) * 0.015
    )
    height[:] += oil_can

    # Tangent-space normal map (OpenGL +Y)
    h_img = Image.fromarray(np.uint8(np.clip((height * 0.28 + 0.5) * 255.0, 0, 255)))
    h_smooth = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.65)), dtype=np.float32) / 255.0
    dy, dx = np.gradient(h_smooth)
    strength = 3.15
    nx = -dx * strength
    ny = +dy * strength
    nz = np.ones_like(nx)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    normal_rgb = np.stack([nx * inv_len, ny * inv_len, nz * inv_len], axis=-1)
    normal_u8 = np.uint8(np.clip((normal_rgb * 0.5 + 0.5) * 255.0, 0, 255))
    del h_img, h_smooth, dx, dy, nx, ny, nz, inv_len, normal_rgb, height

    # =========================================================================
    # 6. PBR ORM + 8x .50-CAL GUN SCORCH + R-2800-21 & GE C-1 TURBO SOOT / OIL
    # =========================================================================
    print("[p47b-skin] Computing PBR ORM, 8x .50-cal gun scorching & R-2800-21 / turbo soot & oil...")

    od_rough = (
        0.64
        + 0.065 * (panel_hash2 - 0.5)
        + 0.056 * (n_broad - 0.5)
        + 0.034 * (n_mid - 0.5)
        + 0.024 * (n_stream - 0.5)
    ).astype(np.float32)
    ng_rough = (
        0.69
        + 0.055 * (panel_hash2 - 0.5)
        + 0.048 * (n_broad - 0.5)
        + 0.030 * (n_mid - 0.5)
    ).astype(np.float32)

    roughness = ng_rough * (1.0 - od_w) + od_rough * od_w
    roughness = roughness * (1.0 - anti_glare_m) + (0.86 + 0.04 * (n_fine - 0.5)) * anti_glare_m
    roughness = roughness * (1.0 - wing_walk_m) + (0.91 + 0.04 * n_fine) * wing_walk_m
    roughness = roughness * (1.0 - marking_mask) + (0.64 + 0.05 * (n_broad - 0.5)) * marking_mask

    metallic = (0.048 * od_w + 0.034 * (1.0 - od_w)) * (1.0 - marking_mask)
    metallic += 0.015 * marking_mask

    # --- A. 8x .50-Cal M2 Browning Wing Gun-Blast Scorching ---
    gun_scorch = np.zeros((H, W), dtype=np.float32)
    turb = 0.76 + 0.40 * n_stream + 0.20 * (n_fine - 0.5)
    for gx in GUN_XS:
        le_g, _ = wing_le_te(np.array(gx, dtype=np.float32))
        y_g0 = float(le_g)
        d_aft_g = np.clip(y_g0 - Y, 0.0, 1.35)
        sig_x = 0.046 + 0.062 * (d_aft_g / 1.35)
        trail_g = smoothstep(0.0, 0.06, d_aft_g) * (1.0 - smoothstep(0.42, 1.30, d_aft_g))
        plume_g = np.where(
            is_wing_all & (Y <= y_g0 + 0.08),
            np.exp(-(((absX - gx) / sig_x) ** 2)) * trail_g * turb * 0.72,
            0.0,
        )
        muzzle_g = np.where(
            is_wing_all,
            np.exp(-(((absX - gx) / 0.056) ** 2 + ((Y - y_g0) / 0.13) ** 2)) * 0.68,
            0.0,
        )
        gun_scorch = np.maximum(gun_scorch, np.maximum(plume_g, muzzle_g))

    gun_scorch = np.clip(gun_scorch, 0.0, 0.78)
    albedo = albedo * (1.0 - gun_scorch[:, :, None]) + COL_GUN_SCORCH[None, None, :] * gun_scorch[:, :, None]
    roughness = roughness * (1.0 - gun_scorch) + np.maximum(roughness, 0.88) * gun_scorch
    metallic *= 1.0 - 0.85 * gun_scorch

    # --- B. R-2800-21 Side Wastegate Exhaust (Y=1.04, Z=-0.82) & Ventral GE C-1 Turbo Plume (Y=-3.96) ---
    y_ex_fwd = 1.06
    d_aft_f = np.clip(y_ex_fwd - Y, 0.0, 2.55)
    sig_zf = 0.15 + 0.14 * (d_aft_f / 2.55)
    trail_f = smoothstep(0.0, 0.18, d_aft_f) * (1.0 - smoothstep(1.00, 2.45, d_aft_f))
    plume_fwd = is_fuse & (absX > 0.25) & (Y < y_ex_fwd + 0.12) & (Y > y_ex_fwd - 2.55)
    soot_core = np.where(plume_fwd, np.exp(-(((Z - (-0.82)) / sig_zf) ** 2)) * trail_f * turb * 0.56, 0.0)
    soot_halo = np.where(
        plume_fwd,
        np.exp(-(((Z - (-0.82)) / (sig_zf * 1.85)) ** 2)) * trail_f * (0.70 + 0.30 * n_broad) * 0.36,
        0.0,
    )
    soot_lead = np.where(
        plume_fwd,
        np.exp(-(((Z - (-0.82)) / (sig_zf * 0.48)) ** 2))
        * smoothstep(0.0, 0.16, d_aft_f)
        * (1.0 - smoothstep(0.80, 1.95, d_aft_f))
        * 0.26,
        0.0,
    )

    y_turbo = -3.96
    d_aft_t = np.clip(y_turbo - Y, 0.0, 2.55)
    sig_xt = 0.20 + 0.18 * (d_aft_t / 2.55)
    trail_t = smoothstep(0.0, 0.16, d_aft_t) * (1.0 - smoothstep(1.25, 2.50, d_aft_t))
    plume_turbo = is_fuse & (Nz < -0.18) & (Y < y_turbo + 0.10) & (Y > -6.65)
    turbo_core = np.where(plume_turbo, np.exp(-((absX / sig_xt) ** 2)) * trail_t * turb * 0.76, 0.0)
    turbo_halo = np.where(plume_turbo, np.exp(-((absX / (sig_xt * 1.85)) ** 2)) * trail_t * 0.48, 0.0)
    soot_core = np.maximum(soot_core, turbo_core)
    soot_halo = np.maximum(soot_halo, turbo_halo)

    soot_core = np.clip(soot_core, 0.0, 0.80)
    albedo = albedo * (1.0 - soot_halo[:, :, None]) + COL_SOOT_BROWN[None, None, :] * soot_halo[:, :, None]
    albedo = albedo * (1.0 - soot_core[:, :, None]) + COL_SOOT_DARK[None, None, :] * soot_core[:, :, None]
    albedo = albedo * (1.0 - soot_lead[:, :, None]) + COL_SOOT_LEAD[None, None, :] * soot_lead[:, :, None]
    roughness = roughness * (1.0 - soot_core) + np.maximum(roughness, 0.86 + 0.08 * soot_core) * soot_core
    metallic *= 1.0 - 0.82 * soot_core

    # --- C. Radial Oil & Hydraulic Seepage Streaks ---
    oil_streaks = smoothstep(0.46, 0.74, 0.58 * n_stream + 0.42 * n_stream_fine)
    oil_belly = np.where(
        is_fuse & (Nz < -0.25) & (Y > -5.20) & (Y < 2.25),
        oil_streaks * np.where(Y > 0.0, 0.54, 0.34),
        0.0,
    )
    oil_cowl_side = np.where(
        is_fuse & (Y > 0.10) & (Y < 2.10) & (Z < -0.25),
        oil_streaks * 0.32,
        0.0,
    )
    oil_wing_lo = np.where(
        is_wing & (Nz < -0.35) & (absX > 0.90) & (absX < 3.80) & (c_frac > 0.32),
        oil_streaks * 0.24,
        0.0,
    )
    oil_w = np.maximum.reduce([oil_belly, oil_cowl_side, oil_wing_lo])
    albedo = albedo * (1.0 - oil_w[:, :, None]) + COL_OIL[None, None, :] * oil_w[:, :, None]
    roughness = roughness * (1.0 - oil_w) + 0.24 * oil_w

    # --- D. Wing-Walk Boot Scuffing & Alclad 24S-T Paint Micro-Chipping ---
    walk_scuff = np.where(
        wing_walk_m > 0.25,
        np.clip((0.40 + 0.60 * n_mid) * 0.32, 0.0, 0.38),
        0.0,
    )
    albedo = albedo * (1.0 - walk_scuff[:, :, None]) + COL_DIRT[None, None, :] * walk_scuff[:, :, None]
    roughness = np.clip(roughness + 0.08 * walk_scuff, 0.22, 0.96)

    chip_grain = 0.38 * n_fine + 0.62 * n_micro
    chip_cluster = smoothstep(0.48, 0.78, 0.65 * n_mid + 0.35 * n_broad)
    paint_chips = np.where(
        (wear_edge_prox > 0.14)
        | (is_cowl & (Y > 2.25))
        | (is_wing & (c_frac < 0.045) & (absX > 0.85))
        | (wing_walk_m > 0.30),
        smoothstep(0.65, 0.78, chip_grain + 0.06 * wear_edge_prox) * chip_cluster * 0.50,
        0.0,
    )
    albedo = albedo * (1.0 - paint_chips[:, :, None]) + COL_ALCLAD_CHIP[None, None, :] * paint_chips[:, :, None]
    metallic = np.clip(metallic + 0.82 * paint_chips, 0.0, 0.88)
    roughness = roughness * (1.0 - paint_chips) + 0.26 * paint_chips

    # --- E. Panel-Line Cavity & Cycles AO Darkening ---
    cav_img = Image.fromarray(np.uint8(np.clip(cavity * 255.0, 0, 255)))
    cavity_s = np.asarray(cav_img.filter(ImageFilter.GaussianBlur(0.60)), dtype=np.float32) / 255.0
    del cav_img, cavity

    combined_ao = np.clip(ao_4k * cavity_s, 0.0, 1.0)
    albedo *= (0.76 + 0.24 * cavity_s)[:, :, None]
    albedo *= (0.85 + 0.15 * ao_4k)[:, :, None]
    roughness = np.clip(roughness + (1.0 - cavity_s) * 0.15, 0.22, 0.96)

    # =========================================================================
    # 7. SAVE 4K ALBEDO, 4K NORMAL, 2K ORM & 2K AO
    # =========================================================================
    print("[p47b-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "p47b_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "p47b_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "p47b_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "p47b_camo_ao.png", optimize=True)

    upper_wing = is_wing & (Nz > 0.5) & valid
    lower_wing = is_wing & (Nz < -0.5) & valid
    print(
        f"  [stats] upper-wing rough: {roughness[upper_wing].mean():.3f} "
        f"(metallic {metallic[upper_wing].mean():.3f}), "
        f"lower-wing rough: {roughness[lower_wing].mean():.3f}, "
        f"soot max: {soot_core.max():.2f}, gun scorch max: {gun_scorch.max():.2f}"
    )
    for fn in (
        "p47b_paint_albedo.png",
        "p47b_camo_normal.png",
        "p47b_camo_orm.png",
        "p47b_camo_ao.png",
    ):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_p47b_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
