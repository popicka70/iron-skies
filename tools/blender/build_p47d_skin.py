"""4K photoreal PBR surface & paint synthesizer for the Republic P-47D-25-RE Thunderbolt.

100% original procedural textures (Protected ADR-0015; zero external image inputs).

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`p47_camo_ao.png`) baked by `build_p47d.py` and writes:

    <texture_dir>/p47_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/p47_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/p47_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/p47_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity (matching art/aircraft/p47d-25/scheme.json):
    Republic P-47D-25-RE Thunderbolt, serial 42-26641, codes A8-K,
    391st Fighter Squadron / 366th Fighter Group, 9th Air Force, Normandy,
    June 1944 (full-wrap June 1944 D-Day invasion stripes).
    - Weathered USAAF Olive Drab 41 upper surfaces and flanks over Neutral Gray 43
      undersides along a softly undulating lower-flank demarcation, plus matte
      dark OD anti-glare panel along the forward upper cowling/nose spine
    - Hand-brushed June 1944 D-Day five-band black/white invasion stripes around
      the rear fuselage (cleanly isolated from tailplane) and chordwise on both
      wings inboard of the national insignia with organic brush-feathered edges
    - Crisp pure-vector Spec AN-I-9b USAAF Star-and-Bar national insignias on both
      fuselage flanks, upper port wing, and lower starboard wing
    - Crisp pure-vector non-mirrored white 'A8' (ahead of star) / 'K' (aft of star)
      fuselage codes and '42-26641' vertical fin serial readable left-to-right on
      BOTH port and starboard sides
    - Stressed-skin Republic Alclad 24S-T panel seams, flush rivet rows, R-2800
      cowling & wing gun-bay Dzus fasteners, subtle oil-canning relief, and doped-
      fabric rib stitching on elevators & rudder
    - Wing-root non-skid walkways, red NO STEP stencils, yellow fuel-filler cap
      rings, dark 8x .50-cal M2 wing gun-blast scorching, and realistic Pratt &
      Whitney R-2800-59 exhaust & turbosupercharger waste-gate soot and oil/
      hydraulic seepage streaks along the fuselage sides and belly.

Usage:
    python3 tools/blender/build_p47d_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated June 1944 USAAF 9th AF Olive Drab 41 / Neutral Gray 43 colours
# ---------------------------------------------------------------------------

COL_OD41 = np.array([82, 79, 50], dtype=np.float32) / 255.0               # USAAF Olive Drab 41
COL_OD41_FADE = np.array([102, 96, 66], dtype=np.float32) / 255.0         # Sun-chalked OD 41 upper skin
COL_OD41_PATCH = np.array([66, 72, 46], dtype=np.float32) / 255.0         # Depot OD / Medium Green touch-up
COL_OD_ANTIGLARE = np.array([56, 54, 36], dtype=np.float32) / 255.0       # Matte dark OD nose anti-glare
COL_NEUTRAL_GRAY = np.array([116, 118, 113], dtype=np.float32) / 255.0    # USAAF Neutral Gray 43
COL_STRIPE_WHITE = np.array([232, 230, 222], dtype=np.float32) / 255.0    # Hand-brushed D-Day distemper white
COL_STRIPE_BLACK = np.array([24, 24, 26], dtype=np.float32) / 255.0       # Hand-brushed D-Day lampblack
COL_INSIGNIA_BLUE = np.array([24, 44, 92], dtype=np.float32) / 255.0      # USAAF Insignia Blue (AN 502)
COL_INSIGNIA_WHITE = np.array([235, 233, 225], dtype=np.float32) / 255.0  # Aged Insignia White (AN 511)
COL_SERIAL_YELLOW = np.array([224, 214, 162], dtype=np.float32) / 255.0   # Warm white-buff tail serial
COL_WALKWAY = np.array([32, 33, 32], dtype=np.float32) / 255.0            # Gritty non-skid wing walkway
COL_STENCIL_RED = np.array([168, 38, 32], dtype=np.float32) / 255.0       # NO STEP stencil red
COL_STENCIL_YELLOW = np.array([222, 180, 46], dtype=np.float32) / 255.0   # Yellow fuel-filler cap ring
COL_ALCLAD_CHIP = np.array([174, 180, 186], dtype=np.float32) / 255.0     # Exposed Alclad 24S-T chip
COL_SOOT_DARK = np.array([18, 17, 16], dtype=np.float32) / 255.0          # R-2800 / turbo charcoal soot
COL_SOOT_BROWN = np.array([56, 44, 32], dtype=np.float32) / 255.0         # Warm burnt-carbon exhaust halo
COL_SOOT_LEAD = np.array([98, 92, 80], dtype=np.float32) / 255.0          # 100-octane leaded pale grey-tan
COL_GUN_SCORCH = np.array([19, 18, 17], dtype=np.float32) / 255.0         # .50-cal M2 cordite & blast scorch
COL_OIL = np.array([18, 15, 11], dtype=np.float32) / 255.0                # Radial oil & hydraulic seepage
COL_DIRT = np.array([86, 78, 62], dtype=np.float32) / 255.0               # Wing-walk mud & scuff dust
COL_WHEEL_WELL = np.array([96, 108, 48], dtype=np.float32) / 255.0        # USAAF Zinc Chromate / Interior Green

# Exact P-47D-25-RE geometry references matching manilov.ap-adapted tools/blender/build_p47d.py
# Blender frame: +Y nose, +Z up, +X starboard, metres, origin at CoG
SPINNER_TIP_Y = 4.45
THRUST_Z = -0.72
SPAN_HALF = 6.21
TAIL_SPAN_HALF = 2.50

# Sampled elliptical wing planform (matches LineXX11/21 in build_p47d.py)
_WING_X = np.array(
    [0.00, 0.65, 1.00, 1.50, 2.00, 2.55, 2.90, 3.25, 3.60, 4.05, 4.60, 5.20, 5.80, 6.10, 6.21],
    dtype=np.float32,
)
_WING_LE_Y = np.array(
    [2.050, 2.050, 1.871, 1.845, 1.823, 1.801, 1.782, 1.766, 1.752, 1.741, 1.711, 1.677, 1.594, 1.431, 1.295],
    dtype=np.float32,
)
_WING_TE_Y = np.array(
    [-1.450, -1.142, -0.860, -0.811, -0.762, -0.685, -0.641, -0.587, -0.517, -0.448, -0.245, 0.050, 0.381, 0.588, 0.757],
    dtype=np.float32,
)

# Sampled elliptical tailplane planform (matches LineXX13/20 + Object06/18)
_TAIL_X = np.array([0.00, 0.50, 1.00, 1.50, 2.00, 2.35, 2.50], dtype=np.float32)
_TAIL_LE_Y = np.array([-4.620, -4.846, -5.001, -5.164, -5.294, -5.438, -5.526], dtype=np.float32)
_TAIL_TE_Y = np.array([-6.430, -6.430, -6.431, -6.380, -6.288, -6.071, -5.978], dtype=np.float32)

# Sampled swept vertical fin planform (matches Circle10 + Object01)
_FIN_Z = np.array([-0.20, 0.00, 0.30, 0.60, 0.90, 1.20, 1.45], dtype=np.float32)
_FIN_LE_Y = np.array([-4.507, -4.611, -4.870, -4.998, -5.202, -5.368, -5.516], dtype=np.float32)
_FIN_TE_Y = np.array([-6.548, -6.530, -6.446, -6.387, -6.269, -6.143, -6.000], dtype=np.float32)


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
    """Smooth trilinear 3D value noise in [0, 1] evaluated directly in world metres."""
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
    """Bilinear sample of a 2D float32 mask in world metres."""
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
# Pure-vector USAAF 45-deg chamfered block glyphs & Spec AN-I-9b Star-and-Bar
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
    """Draw a crisp WW2 USAAF 45-deg chamfered block character (A, K, N, O, S, T, E, P, 1, 2, 4, 6, 8, -)."""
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

    if ch == "A":
        # USAAF block A with flat chamfered apex & clean crossbar
        poly([
            (xm - s * 0.65, y0),
            (xm + s * 0.65, y0),
            (x1, y1),
            (x1 - s * 1.05, y1),
            (xm, y0 + s * 1.15),
            (x0 + s * 1.05, y1),
            (x0, y1),
        ])
        rect(x0 + w * 0.16, y0 + h * 0.58, x1 - w * 0.16, y0 + h * 0.58 + s * 0.92)
    elif ch == "K":
        rect(x0, y0, x0 + s, y1)
        poly([
            (x1 - s * 1.08, y0),
            (x1, y0),
            (x0 + s * 0.85, ym + s * 0.35),
            (x0 + s * 0.85, ym - s * 0.65),
        ])
        poly([
            (x0 + s * 0.85, ym - s * 0.18),
            (x0 + s * 1.85, ym - s * 0.55),
            (x1, y1),
            (x1 - s * 1.10, y1),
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
            (xm - s * 0.50, y0),
            (xm + s * 0.20, y0),
            (x0 + w * 0.14, y0 + h * 0.24),
            (x0 + w * 0.14, y0 + h * 0.36),
        ])
        rect(x0 + w * 0.15, y1 - s, x1 - w * 0.15, y1)
    elif ch == "2":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.35),
            (x1 - c, ym + s * 0.35), (x0 + s, ym + s * 0.35), (x0 + s, y1 - s),
            (x1, y1 - s), (x1, y1), (x0, y1), (x0, ym + c * 0.20),
            (x0 + c, ym - s * 0.45), (x1 - s, ym - s * 0.45), (x1 - s, y0 + s),
            (x0 + s, y0 + s), (x0 + s, y0 + s * 1.45), (x0, y0 + s * 1.45),
            (x0, y0 + c),
        ])
    elif ch == "4":
        poly([
            (x0 + w * 0.56, y0), (x0 + w * 0.56 + s, y0),
            (x0 + s, ym + s * 0.22), (x0, ym + s * 0.22),
        ])
        rect(x0, ym, x1, ym + s)
        rect(x0 + w * 0.56, y0, x0 + w * 0.56 + s, y1)
    elif ch == "6":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y0 + s * 1.45),
            (x1 - s, y0 + s * 1.45), (x1 - s, y0 + s), (x0 + s, y0 + s),
            (x0 + s, ym - s * 0.40), (x1 - c, ym - s * 0.40), (x1, ym - s * 0.40 + c),
            (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, ym + s * 0.52, x1 - s, y1 - s], fill=0)
    elif ch == "8":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.35), (x1 - c * 0.55, ym),
            (x1, ym + c * 0.35), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c),
            (x0, ym + c * 0.35), (x0 + c * 0.55, ym), (x0, ym - c * 0.35), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.46], fill=0)
        draw.rectangle([x0 + s, ym + s * 0.46, x1 - s, y1 - s], fill=0)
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
    """Rasterize crisp USAAF stencil characters into a float mask [0, 1]."""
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


def star_and_bar_masks(
    u: np.ndarray,
    v: np.ndarray,
    cu: float,
    cv: float,
    r: float,
    star_up_sign: float = 1.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Compute crisp anti-aliased USAAF Spec AN-I-9b Star-and-Bar (blue, white) masks."""
    du = u - cu
    dv = (v - cv) * star_up_sign
    rad = np.hypot(du, dv)
    aa = max(0.0022, r * 0.011)

    disc_blue = 1.0 - smoothstep(r - aa, r + aa, rad)

    # Side white bars with Spec AN-I-9b dark Insignia Blue surround
    bar_w_out = r * 1.98
    bar_h_out = r * 0.34
    bar_w_in = r * 1.88
    bar_h_in = r * 0.24
    bx_out = (1.0 - smoothstep(bar_w_out - aa, bar_w_out + aa, np.abs(du))) * smoothstep(
        r * 0.72, r * 0.78, np.abs(du)
    )
    by_out = 1.0 - smoothstep(bar_h_out - aa, bar_h_out + aa, np.abs(dv))
    bar_blue = bx_out * by_out

    bx_in = (1.0 - smoothstep(bar_w_in - aa, bar_w_in + aa, np.abs(du))) * smoothstep(
        r * 0.88, r * 0.94, np.abs(du)
    )
    by_in = 1.0 - smoothstep(bar_h_in - aa, bar_h_in + aa, np.abs(dv))
    bar_white = bx_in * by_in

    # Exact 5-point star inscribed in circle of radius 0.95*r (pentagram sector test)
    r_star = r * 0.95
    r_inner = r_star * 0.38196601
    ang = np.arctan2(du, dv)
    sec = (ang + math.pi / 5.0) % (2.0 * math.pi / 5.0) - math.pi / 5.0
    sec_abs = np.abs(sec)
    # Exact linear edge between outer tip (r_star, 0) and inner valley (r_inner, pi/5)
    c_val = math.cos(math.pi / 5.0)
    s_val = math.sin(math.pi / 5.0)
    denom = (r_inner * s_val) * np.cos(sec_abs) + (r_star - r_inner * c_val) * np.sin(sec_abs)
    r_edge = (r_star * r_inner * s_val) / np.maximum(denom, 1e-5)
    star_white = 1.0 - smoothstep(r_edge - aa, r_edge + aa, rad)

    white = np.maximum(star_white, bar_white)
    blue = np.clip(np.maximum(disc_blue, bar_blue) * (1.0 - white), 0.0, 1.0)
    return blue.astype(np.float32), white.astype(np.float32)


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

    print("[p47d-skin] Loading 4K geometry buffers & 2K Cycles AO...")
    pos = np.load(cache / "pos.npy") - 20.0
    nrm = np.load(cache / "nrm.npy") * 2.0 - 1.0
    tag = np.load(cache / "tag.npy")
    H, W, _ = pos.shape

    ao_raw_path = cache / "ao_raw.png"
    if not ao_raw_path.exists():
        ao_raw_path = out / "p47_camo_ao.png"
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
    #   0 = Fuselage (FuselageFront/Center/Rear, ChinIntake, TurboDuct, IntercoolerDoors)
    #   1 = Fixed Wing
    #   2 = Forward Cowling / Cowl Flaps / Chin Lip
    #   3 = Horizontal Tailplane
    #   4 = Vertical Fin
    #   5 = Metal-skinned Wing Control Surfaces (Ailerons, Flaps)
    #   6 = Fabric-covered Empennage Control Surfaces (Elevators, Rudder)
    #   7 = Wing-root Fairings & Outer Main Gear Doors
    is_fuse = (tag_id == 0) | (tag_id == 2)
    is_cowl = (tag_id == 2) | ((tag_id == 0) & (Y > 2.10))
    is_wing = tag_id == 1
    is_tailplane = tag_id == 3
    is_fin = (tag_id == 4) & (Y < -3.5)
    is_canopy_frame = (tag_id == 4) & (Y >= -3.5)
    is_wing_ctrl = tag_id == 5
    is_fabric = tag_id == 6
    is_fairing = tag_id == 7

    is_wing_all = is_wing | is_wing_ctrl
    is_elevator = is_fabric & (absX > 0.14)
    is_rudder = is_fabric & (absX <= 0.14)
    is_fin_all = is_fin | is_rudder
    is_tail_all = is_tailplane | is_elevator

    # Wing, tailplane, and fin chord fractions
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
    print("[p47d-skin] Generating multi-scale 3D noise fields...")
    n_broad = value_noise_3d(X, Y, Z, 0.90, 71)
    n_mid = value_noise_3d(X, Y, Z, 3.10, 72)
    n_fine = value_noise_3d(X, Y, Z, 11.0, 73)
    n_micro = value_noise_3d(X, Y, Z, 32.0, 74)
    # Airflow-stretched streaks along fuselage/wing chord (-Y airflow direction)
    n_stream = value_noise_3d(X * 4.5, Y * 0.45, Z * 4.5, 1.0, 75)
    n_stream_fine = value_noise_3d(X * 11.0, Y * 1.10, Z * 11.0, 1.0, 76)
    # Hand-brushed distemper noise for June 1944 invasion stripes
    n_brush = value_noise_3d(X * 5.0, Y * 5.0, Z * 5.0, 1.35, 77)

    # =========================================================================
    # 2. STRESSED-SKIN PANEL GRID & PER-PANEL ALCLAD TONAL VARIATION
    # =========================================================================
    fuse_y_stops = np.array(
        [-6.10, -5.45, -4.85, -4.25, -3.65, -3.05, -2.45, -1.85, -1.25, -0.65,
         -0.05, 0.55, 1.15, 1.75, 2.35, 2.75, 3.18, 3.55],
        dtype=np.float32,
    )
    fuse_z_stops = np.array([-1.58, -1.16, -0.74, -0.32, 0.04], dtype=np.float32)
    wing_x_stops = np.array([1.00, 1.55, 2.15, 2.75, 3.35, 3.95, 4.55, 5.15, 5.65], dtype=np.float32)
    fin_z_stops = np.array([0.05, 0.45, 0.85, 1.22], dtype=np.float32)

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
    # 3. BASE CAMOUFLAGE: OLIVE DRAB 41 OVER NEUTRAL GRAY 43 + D-DAY STRIPES
    # =========================================================================
    print("[p47d-skin] Painting USAAF OD 41 / Neutral Gray 43 + full-wrap June 1944 D-Day stripes...")

    # Softly undulating OD 41 / Neutral Gray 43 fuselage lower-flank demarcation:
    # Sits below the wing root / code band so A8, Star-and-Bar & K read richly on OD 41!
    demarc_z = (
        np.interp(
            Y,
            np.array([-6.50, -5.00, -3.50, -1.80, 0.00, 2.00, 3.80], dtype=np.float32),
            np.array([-0.68, -0.92, -1.16, -1.32, -1.36, -1.32, -1.24], dtype=np.float32),
        )
        + (n_broad - 0.5) * 0.14
        + (n_mid - 0.5) * 0.05
    )

    # Fuselage: Olive Drab 41 above demarc_z, Neutral Gray 43 on belly & chin duct
    fuse_od_w = smoothstep(-0.07, 0.07, Z - demarc_z) * smoothstep(-0.62, -0.22, Nz)
    # Wings & tailplane: OD 41 upper surface wrapping softly around the leading edge, NG 43 underside
    wing_od_w = smoothstep(-0.16, 0.14, Nz + np.where(c_frac < 0.06, 0.18, 0.0))
    tail_od_w = smoothstep(-0.16, 0.14, Nz + np.where(tc_frac < 0.08, 0.16, 0.0))
    # Vertical fin, rudder & bubble canopy frame: full Olive Drab 41
    fin_od_w = np.ones((H, W), dtype=np.float32)
    # Main/tail gear doors & pylons: Neutral Gray 43 undersides
    fairing_od_w = np.zeros((H, W), dtype=np.float32)

    od_w = np.where(
        is_fin_all | is_canopy_frame,
        fin_od_w,
        np.where(
            is_wing_all,
            wing_od_w,
            np.where(
                is_tail_all,
                tail_od_w,
                np.where(is_fairing, fairing_od_w, fuse_od_w),
            ),
        ),
    ).astype(np.float32)

    # Rich sun-faded Olive Drab 41 with subtle depot touch-up variation & panel tone shift
    sun_exp = np.clip((Nz + 0.18) / 1.18, 0.0, 1.0)
    od_fade = np.clip(sun_exp * (0.28 + 0.42 * n_broad) + 0.16 * (n_mid - 0.5), 0.0, 0.65)
    depot_mottle = smoothstep(0.58, 0.78, 0.65 * n_broad + 0.35 * n_mid) * 0.34
    od_col = COL_OD41[None, None, :] * (1.0 - od_fade[:, :, None]) + COL_OD41_FADE[None, None, :] * od_fade[:, :, None]
    od_col = od_col * (1.0 - depot_mottle[:, :, None]) + COL_OD41_PATCH[None, None, :] * depot_mottle[:, :, None]
    od_col *= (0.93 + 0.14 * panel_hash[:, :, None]) * (0.97 + 0.06 * n_fine[:, :, None])

    ng_col = COL_NEUTRAL_GRAY[None, None, :] * (
        (0.95 + 0.10 * panel_hash[:, :, None]) * (0.96 + 0.08 * n_broad[:, :, None]) * (0.98 + 0.04 * n_fine[:, :, None])
    )
    albedo = ng_col * (1.0 - od_w[:, :, None]) + od_col * od_w[:, :, None]

    # Matte dark Olive Drab anti-glare panel along forward nose crown (Y = 0.90..3.82)
    anti_glare_m = np.where(
        is_fuse & (Y > 0.90) & (Y < 3.85) & (Nz > 0.35),
        smoothstep(0.90, 1.02, Y) * smoothstep(3.85, 3.72, Y) * smoothstep(0.46, 0.34, absX),
        0.0,
    ).astype(np.float32)
    ag_col = COL_OD_ANTIGLARE[None, None, :] * (0.94 + 0.10 * (n_mid[:, :, None] - 0.5))
    albedo = albedo * (1.0 - anti_glare_m[:, :, None]) + ag_col * anti_glare_m[:, :, None]

    # Recessed main wing wheel-well cavities painted USAAF Zinc Chromate / Interior Green
    in_well_bay = (
        is_wing
        & (Nz < 0.15)
        & (
            ((absX > 0.78) & (absX < 1.56) & (Y > 0.64) & (Y < 1.54))
            | ((absX >= 1.52) & (absX < 2.46) & (Y > 1.12) & (Y < 1.44))
        )
        & (ao_4k < 0.78)
    )
    well_mask = np.where(in_well_bay, smoothstep(0.78, 0.62, ao_4k), 0.0).astype(np.float32)
    ww_col = COL_WHEEL_WELL[None, None, :] * (0.90 + 0.16 * (n_mid[:, :, None] - 0.5))
    albedo = albedo * (1.0 - well_mask[:, :, None]) + ww_col * well_mask[:, :, None]

    # --- Full-Wrap June 1944 D-Day Invasion Stripes (5 x 18 in bands: W-B-W-B-W) ---
    # 1. Rear fuselage: Y in [-4.50, -2.50], 5 x 0.40 m bands (strictly forward of tailplane LE at -4.62!)
    fuse_edge_j = (n_brush - 0.5) * 0.022 + (n_fine - 0.5) * 0.010
    fy_pos = Y + fuse_edge_j
    f_band_f = (fy_pos - (-4.50)) / 0.40
    f_band_i = np.floor(f_band_f).astype(np.int32)
    f_in = is_fuse & (fy_pos >= -4.50) & (fy_pos <= -2.50)
    f_outer_soft = smoothstep(-4.515, -4.485, fy_pos) * smoothstep(-2.485, -2.515, fy_pos)
    f_seam_dist = np.abs(f_band_f - np.rint(f_band_f))
    f_seam_soft = smoothstep(0.0, 0.045, f_seam_dist)
    fuse_white_m = np.where(f_in & ((f_band_i % 2) == 0), f_outer_soft * (0.84 + 0.16 * f_seam_soft), 0.0).astype(np.float32)
    fuse_black_m = np.where(f_in & ((f_band_i % 2) == 1), f_outer_soft * (0.84 + 0.16 * f_seam_soft), 0.0).astype(np.float32)

    # 2. Both wings (upper & lower, chordwise): |X| in [1.15, 3.35], 5 x 0.44 m bands (masked out of wheel wells!)
    wing_edge_j = (n_brush - 0.5) * 0.022 + (n_fine - 0.5) * 0.010
    wx_pos = absX + wing_edge_j
    w_band_f = (wx_pos - 1.15) / 0.44
    w_band_i = np.floor(w_band_f).astype(np.int32)
    w_in = is_wing_all & (wx_pos >= 1.15) & (wx_pos <= 3.35) & (well_mask < 0.35)
    w_outer_soft = smoothstep(1.135, 1.165, wx_pos) * smoothstep(3.365, 3.335, wx_pos)
    w_seam_dist = np.abs(w_band_f - np.rint(w_band_f))
    w_seam_soft = smoothstep(0.0, 0.045, w_seam_dist)
    wing_white_m = np.where(w_in & ((w_band_i % 2) == 0), w_outer_soft * (0.84 + 0.16 * w_seam_soft), 0.0).astype(np.float32)
    wing_black_m = np.where(w_in & ((w_band_i % 2) == 1), w_outer_soft * (0.84 + 0.16 * w_seam_soft), 0.0).astype(np.float32)

    stripe_white = np.maximum(fuse_white_m, wing_white_m)
    stripe_black = np.maximum(fuse_black_m, wing_black_m)
    stripe_any = np.clip(stripe_white + stripe_black, 0.0, 1.0)

    brush_cov_w = np.clip(0.90 + 0.09 * n_brush + 0.05 * (n_fine - 0.5), 0.85, 0.99)
    brush_cov_b = np.clip(0.92 + 0.07 * n_brush + 0.04 * (n_fine - 0.5), 0.87, 0.99)
    sw_col = COL_STRIPE_WHITE[None, None, :] * (0.94 + 0.09 * (n_mid[:, :, None] - 0.5) + 0.04 * (n_fine[:, :, None] - 0.5))
    sb_col = COL_STRIPE_BLACK[None, None, :] * (0.90 + 0.16 * (n_mid[:, :, None] - 0.5))

    albedo = albedo * (1.0 - (stripe_white * brush_cov_w)[:, :, None]) + sw_col * (stripe_white * brush_cov_w)[:, :, None]
    albedo = albedo * (1.0 - (stripe_black * brush_cov_b)[:, :, None]) + sb_col * (stripe_black * brush_cov_b)[:, :, None]
    del fuse_white_m, fuse_black_m, wing_white_m, wing_black_m

    # =========================================================================
    # 4. 391ST FS / 366TH FG (A8-K, 42-26641) 4K MARKINGS & STENCILS
    # =========================================================================
    print("[p47d-skin] Painting Spec AN-I-9b Star-and-Bar, non-mirrored A8 / K codes & 42-26641 fin serial...")
    mark_grain = 0.94 + 0.10 * (n_mid[:, :, None] - 0.5) + 0.04 * (n_fine[:, :, None] - 0.5)

    # --- A. Fuselage USAAF Star-and-Bar (Y = -1.62, Z = -0.54, r = 0.21 m) ---
    fuse_flank_star = is_fuse & (absX > 0.30) & (np.abs(Nx) > 0.42) & (Y > -2.12) & (Y < -1.12) & (Z > -0.90) & (Z < -0.18)
    sb_blue_f, sb_white_f = star_and_bar_masks(Y, Z, -1.62, -0.54, 0.21, star_up_sign=1.0)
    sb_blue_f = np.where(fuse_flank_star, sb_blue_f, 0.0)
    sb_white_f = np.where(fuse_flank_star, sb_white_f, 0.0)

    # --- B. Wing USAAF Star-and-Bar (Upper Port & Lower Starboard, outboard of wing stripes!) ---
    in_wing_up_l = is_wing_all & (Nz > 0.35) & (X < -3.42) & (X > -5.55)
    sb_blue_wu, sb_white_wu = star_and_bar_masks(X, Y, -4.45, 0.72, 0.42, star_up_sign=1.0)
    sb_blue_wu = np.where(in_wing_up_l, sb_blue_wu, 0.0)
    sb_white_wu = np.where(in_wing_up_l, sb_white_wu, 0.0)

    in_wing_lo_r = is_wing_all & (Nz < -0.35) & (X > 3.42) & (X < 5.55)
    sb_blue_wl, sb_white_wl = star_and_bar_masks(X, Y, 4.45, 0.72, 0.42, star_up_sign=1.0)
    sb_blue_wl = np.where(in_wing_lo_r, sb_blue_wl, 0.0)
    sb_white_wl = np.where(in_wing_lo_r, sb_white_wl, 0.0)

    # --- C. Non-Mirrored White 'A8' (ahead of star) & 'K' (aft of star) Fuselage Codes ---
    # Starboard (+X, Nx > 0): left is -Y (tail), right is +Y (nose) -> mirror_u=False, 'A' at -0.86, '8' at -0.56
    # Port      (-X, Nx < 0): left is +Y (nose), right is -Y (tail) -> mirror_u=True,  'A' at -0.56, '8' at -0.86
    fuse_stbd_code = is_fuse & (X > 0.30) & (Nx > 0.42) & (Y > -2.48) & (Y < -0.25) & (Z > -0.88) & (Z < -0.10)
    fuse_port_code = is_fuse & (X < -0.30) & (Nx < -0.42) & (Y > -2.48) & (Y < -0.25) & (Z > -0.88) & (Z < -0.10)
    code_u_range = (-2.54, -0.22)
    code_v_range = (-0.92, -0.08)

    code_a8_stbd = rasterize_usaaf_string(
        "A8", [-0.86, -0.56], -0.48, 0.37, 0.23, 0.058,
        code_u_range, code_v_range, ppm=280, mirror_u=False,
    )
    code_a8_port = rasterize_usaaf_string(
        "A8", [-0.56, -0.86], -0.48, 0.37, 0.23, 0.058,
        code_u_range, code_v_range, ppm=280, mirror_u=True,
    )
    code_k_stbd = rasterize_usaaf_string(
        "K", [-2.26], -0.52, 0.36, 0.21, 0.056,
        code_u_range, code_v_range, ppm=280, mirror_u=False,
    )
    code_k_port = rasterize_usaaf_string(
        "K", [-2.26], -0.52, 0.36, 0.21, 0.056,
        code_u_range, code_v_range, ppm=280, mirror_u=True,
    )
    codes_white = np.maximum.reduce([
        np.where(fuse_stbd_code, sample_2d(code_a8_stbd, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_port_code, sample_2d(code_a8_port, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_stbd_code, sample_2d(code_k_stbd, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_port_code, sample_2d(code_k_port, Y, Z, code_u_range, code_v_range), 0.0),
    ])
    del code_a8_stbd, code_a8_port, code_k_stbd, code_k_port

    # --- D. Non-Mirrored '42-26641' Vertical Fin Serial ---
    fin_stbd = is_fin_all & (Nx > 0.32) & (Z > 0.16) & (Z < 0.76)
    fin_port = is_fin_all & (Nx < -0.32) & (Z > 0.16) & (Z < 0.76)
    fin_u_range = (-6.38, -4.90)
    fin_v_range = (0.16, 0.76)
    ser_text = "42-26641"
    ser_ys_stbd = [-6.08 + i * 0.115 for i in range(len(ser_text))]
    ser_ys_port = list(reversed(ser_ys_stbd))
    ser_stbd = rasterize_usaaf_string(
        ser_text, ser_ys_stbd, 0.44, 0.145, 0.082, 0.022,
        fin_u_range, fin_v_range, ppm=320, mirror_u=False,
    )
    ser_port = rasterize_usaaf_string(
        ser_text, ser_ys_port, 0.44, 0.145, 0.082, 0.022,
        fin_u_range, fin_v_range, ppm=320, mirror_u=True,
    )
    fin_serial_m = np.maximum(
        np.where(fin_stbd, sample_2d(ser_stbd, Y, Z, fin_u_range, fin_v_range), 0.0),
        np.where(fin_port, sample_2d(ser_port, Y, Z, fin_u_range, fin_v_range), 0.0),
    )
    del ser_stbd, ser_port

    # --- E. Upper Wing Non-Skid Walkways, Red NO STEP Stencils & Yellow Fuel-Filler Caps ---
    wing_walk_m = np.where(
        is_wing & (Nz > 0.45) & (absX > 0.66) & (absX < 1.14) & (c_frac > 0.22) & (c_frac < 0.72),
        smoothstep(0.66, 0.70, absX) * smoothstep(1.14, 1.10, absX)
        * smoothstep(0.22, 0.25, c_frac) * smoothstep(0.72, 0.69, c_frac),
        0.0,
    )
    # Red walkway & flap NO STEP boundary line (cleanly clear of invasion stripes & star-and-bar)
    not_stripe_x = (absX < 1.12) | (absX > 3.38)
    not_star_x = (X > -3.45) | (X < -5.35)
    walk_red_line = np.where(
        is_wing_all & (Nz > 0.45) & (absX > 0.66) & (absX < 5.20) & not_stripe_x & not_star_x & (
            (np.abs(c_frac - 0.745) < 0.008)
            | ((np.abs(absX - 1.14) < 0.016) & (c_frac > 0.22) & (c_frac < 0.745))
        ),
        0.88,
        0.0,
    )
    ns_text = "NO STEP"
    # Placed on inboard wing trailing edge/flap (|X| = 0.70..1.12)
    ns_u_r = (0.64, 1.20)
    ns_u_l = (-1.20, -0.64)
    ns_v = (-0.98, -0.35)
    ns_img_r = rasterize_usaaf_string(
        ns_text, [0.71 + i * 0.068 for i in range(len(ns_text))], -0.64,
        0.072, 0.044, 0.012, ns_u_r, ns_v, ppm=300, mirror_u=False,
    )
    ns_img_l = rasterize_usaaf_string(
        ns_text, [-1.12 + i * 0.068 for i in range(len(ns_text))], -0.64,
        0.072, 0.044, 0.012, ns_u_l, ns_v, ppm=300, mirror_u=False,
    )
    ns_red_r = np.where(is_wing_all & (Nz > 0.45) & (X > 0.64) & (X < 1.20), sample_2d(ns_img_r, X, Y, ns_u_r, ns_v), 0.0)
    ns_red_l = np.where(is_wing_all & (Nz > 0.45) & (X < -0.64) & (X > -1.20), sample_2d(ns_img_l, X, Y, ns_u_l, ns_v), 0.0)
    walk_red_line = np.maximum.reduce([walk_red_line, ns_red_r * 0.90, ns_red_l * 0.90])
    del ns_img_r, ns_img_l, ns_red_r, ns_red_l

    # Yellow fuel-filler cap rings on cut-down fuselage spine (Y = -1.55, -2.35)
    cap_d_spine = np.minimum(
        np.hypot(X, Y - (-1.55)),
        np.hypot(X, Y - (-2.35)),
    )
    fuel_ring_spine = np.where(
        is_fuse & (Nz > 0.55) & (cap_d_spine < 0.092),
        smoothstep(0.092, 0.080, cap_d_spine) * smoothstep(0.052, 0.062, cap_d_spine),
        0.0,
    )
    # Inboard wing fuel/service cap rings
    cap_d_wing = np.full((H, W), 1.0, dtype=np.float32)
    for fx, cf_cap in ((1.02, 0.34), (3.85, 0.24)):
        le_c, te_c = wing_le_te(np.array(fx, dtype=np.float32))
        y_cap = float(le_c - cf_cap * (le_c - te_c))
        cap_d_wing = np.minimum(cap_d_wing, np.hypot(absX - fx, Y - y_cap))
    fuel_ring_wing = np.where(
        is_wing & (Nz > 0.45) & (cap_d_wing < 0.058),
        smoothstep(0.058, 0.048, cap_d_wing) * smoothstep(0.028, 0.036, cap_d_wing),
        0.0,
    )
    fuel_ring = np.maximum(fuel_ring_spine, fuel_ring_wing)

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

    marking_mask = np.clip(blue_all + white_insig + fin_serial_m + walk_red_line + fuel_ring, 0.0, 1.0)
    del sb_blue_f, sb_white_f, sb_blue_wu, sb_white_wu, sb_blue_wl, sb_white_wl
    del codes_white, fin_serial_m, blue_all, white_insig

    # =========================================================================
    # 5. 4K PHYSICAL RELIEF: FLUSH PANEL SEAMS, RIVETS, GUN BAYS, DZUS, RIBS
    # =========================================================================
    print("[p47d-skin] Synthesizing 4K stressed-skin seams, flush rivets, Dzus fasteners & fabric ribs...")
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

    # Fuselage circumferential bulkheads & longitudinal longeron seams
    for fy in fuse_y_stops:
        ew = 0.62 if fy > 2.2 else 0.24
        add_groove(np.abs(Y - float(fy)), is_fuse, 0.0034, 0.48, 0.30, edge_wear=ew)
    for fz in fuse_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fuse & (Y > -6.0) & (Y < 3.55), 0.0032, 0.36, 0.22, edge_wear=0.24)

    # R-2800 cowling quick-release Dzus fasteners along cowl access seams (Y = 2.35, 2.75, 3.18)
    cowl_ang = np.arctan2(Z - THRUST_Z, X)
    dzus_ang_mod = np.abs(((cowl_ang * 0.65 + 0.052) % 0.104) - 0.052)
    dzus_d = np.minimum(
        np.hypot(np.abs(Y - 2.35), dzus_ang_mod),
        np.minimum(
            np.hypot(np.abs(Y - 2.75), dzus_ang_mod),
            np.hypot(np.abs(Y - 3.18), dzus_ang_mod),
        ),
    )
    dzus_ring = np.where(is_cowl & (Y > 2.10), np.exp(-((dzus_d - 0.0085) / 0.0028) ** 2), 0.0)
    dzus_ctr = np.where(is_cowl & (Y > 2.10), 1.0 - smoothstep(0.0052, 0.0088, dzus_d), 0.0)
    height[:] -= dzus_ring * 0.44
    height[:] += dzus_ctr * 0.14
    cavity[:] *= 1.0 - dzus_ring * 0.34

    # Wing main spars (22%, 50%, 74% chord) & rib seams
    for cf_s, dep in ((0.22, 0.46), (0.50, 0.40), (0.74, 0.54)):
        add_groove(np.abs(c_frac - cf_s) * chord, is_wing_all & (absX > 0.65) & (absX < 6.05), 0.0036, dep, 0.30, edge_wear=0.28)
    for wx in wing_x_stops:
        add_groove(np.abs(absX - float(wx)), is_wing_all & (c_frac > 0.04) & (c_frac < 0.96), 0.0033, 0.38, 0.24, edge_wear=0.22)

    # Upper wing 8x .50-cal M2 Browning gun-bay & ammo-bay hinged access doors (|X| = 2.60..3.42, c = 0.14..0.56)
    gb_d = np.minimum(
        np.minimum(np.abs(absX - 2.60), np.abs(absX - 3.42)) + np.where((c_frac >= 0.14) & (c_frac <= 0.56), 0.0, 1.0),
        np.minimum(np.abs(c_frac - 0.14) * chord, np.abs(c_frac - 0.56) * chord) + np.where((absX >= 2.60) & (absX <= 3.42), 0.0, 1.0),
    )
    add_groove(gb_d, is_wing & (Nz > 0.45), 0.0040, 0.58, 0.40, edge_wear=0.66)
    add_groove(np.abs(absX - 3.00), is_wing & (Nz > 0.45) & (c_frac > 0.14) & (c_frac < 0.56), 0.0036, 0.50, 0.34, edge_wear=0.50)

    # Underwing shell-ejector chutes (4 slots per wing aligned with Tube05/07 gun stations)
    eject_d = np.full((H, W), 1.0, dtype=np.float32)
    for gx in (2.74, 2.91, 3.06, 3.20):
        le_g, te_g = wing_le_te(np.array(gx, dtype=np.float32))
        y_ej = float(le_g - 0.38 * (le_g - te_g))
        d_rect = np.maximum(np.abs(absX - gx) - 0.032, np.abs(Y - y_ej) - 0.075)
        eject_d = np.minimum(eject_d, np.maximum(d_rect, 0.0))
    eject_slot = np.where(is_wing & (Nz < -0.45), 1.0 - smoothstep(0.002, 0.009, eject_d), 0.0)
    height[:] -= eject_slot * 0.65
    cavity[:] *= 1.0 - eject_slot * 0.72

    # Tailplane, fin & rudder panel seams + rudder trim tab outline
    for tx in (0.65, 1.25, 1.85, 2.25):
        add_groove(np.abs(absX - tx), is_tail_all, 0.0033, 0.38, 0.24)
    add_groove(np.abs(tc_frac - 0.35) * t_chord, is_tailplane, 0.0033, 0.40, 0.26)
    for fz in fin_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fin_all, 0.0033, 0.38, 0.24)
    add_groove(np.abs(fc_frac - 0.44) * f_chord, is_fin, 0.0033, 0.40, 0.26)
    # Rudder trim tab
    rt_d = np.minimum(
        np.minimum(np.abs(Z - 0.05), np.abs(Z - 0.62)) + np.where(Y < -6.04, 0.0, 1.0),
        np.abs(Y - (-6.06)) + np.where((Z >= 0.05) & (Z <= 0.62), 0.0, 1.0),
    )
    add_groove(rt_d, is_rudder, 0.0034, 0.46, 0.32)

    # Doped-fabric rib-stitching scallops on elevators & rudder (P-47D ailerons/flaps are metal!)
    rib_tail = np.cos(absX * 28.0) * 0.084
    rib_rudd = np.cos(Z * 28.0) * 0.084
    height[:] += np.where(is_elevator, rib_tail, 0.0)
    height[:] += np.where(is_rudder, rib_rudd, 0.0)

    # Flush-riveted Republic Alclad rivet rows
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

    # Subtle stressed-skin oil-canning relief across Alclad fuselage & wing bays
    oil_can = (
        np.sin(Y * 6.2 + n_broad * 3.0) * np.sin((absX + Z) * 6.8 + n_mid * 2.4) * 0.048
        + (n_mid - 0.5) * 0.032
        + (n_micro - 0.5) * 0.015
    )
    height[:] += np.where(is_fabric, oil_can * 0.22, oil_can)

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
    # 6. PBR ORM + 8x .50-CAL GUN SCORCH + R-2800 & TURBO EXHAUST SOOT / OIL
    # =========================================================================
    print("[p47d-skin] Computing PBR ORM, 8x .50-cal gun scorching & R-2800 / turbo soot & oil...")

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
    roughness = np.where(is_fabric, np.maximum(roughness, 0.77 + 0.05 * n_mid), roughness)
    # Hand-brushed distemper D-Day stripes slightly flatter / chalkier than factory OD 41
    roughness = roughness * (1.0 - stripe_any) + (0.76 + 0.06 * (n_brush - 0.5)) * stripe_any
    roughness = roughness * (1.0 - wing_walk_m) + (0.91 + 0.04 * n_fine) * wing_walk_m
    roughness = roughness * (1.0 - marking_mask) + (0.66 + 0.05 * (n_broad - 0.5)) * marking_mask

    metallic = (0.048 * od_w + 0.034 * (1.0 - od_w)) * (1.0 - np.clip(marking_mask + stripe_any, 0.0, 1.0))
    metallic += 0.015 * marking_mask

    # --- A. 8x .50-Cal M2 Browning Wing Gun-Blast Scorching (4 per wing at |X|=2.74, 2.91, 3.06, 3.20) ---
    gun_scorch = np.zeros((H, W), dtype=np.float32)
    turb = 0.76 + 0.40 * n_stream + 0.20 * (n_fine - 0.5)
    for gx in (2.74, 2.91, 3.06, 3.20):
        le_g, _ = wing_le_te(np.array(gx, dtype=np.float32))
        y_g0 = float(le_g)
        d_aft_g = np.clip(y_g0 - Y, 0.0, 1.45)
        sig_x = 0.048 + 0.064 * (d_aft_g / 1.45)
        trail_g = smoothstep(0.0, 0.06, d_aft_g) * (1.0 - smoothstep(0.45, 1.38, d_aft_g))
        plume_g = np.where(
            is_wing_all & (Y <= y_g0 + 0.08),
            np.exp(-(((absX - gx) / sig_x) ** 2)) * trail_g * turb * 0.72,
            0.0,
        )
        muzzle_g = np.where(
            is_wing_all,
            np.exp(-(((absX - gx) / 0.056) ** 2 + ((Y - y_g0) / 0.14) ** 2)) * 0.68,
            0.0,
        )
        gun_scorch = np.maximum(gun_scorch, np.maximum(plume_g, muzzle_g))

    gun_scorch = np.clip(gun_scorch, 0.0, 0.78)
    albedo = albedo * (1.0 - gun_scorch[:, :, None]) + COL_GUN_SCORCH[None, None, :] * gun_scorch[:, :, None]
    roughness = roughness * (1.0 - gun_scorch) + np.maximum(roughness, 0.88) * gun_scorch
    metallic *= 1.0 - 0.85 * gun_scorch

    # --- B. Pratt & Whitney R-2800-59 Cowl-Flap & Side Exhaust + Turbosupercharger Soot ---
    # 1. Forward fuselage lower-side wastegate & cowl-flap exhaust wash (Tube01/06 at Y=2.05, Z=-1.52)
    y_ex_fwd = 2.10
    d_aft_f = np.clip(y_ex_fwd - Y, 0.0, 2.75)
    sig_zf = 0.16 + 0.14 * (d_aft_f / 2.75)
    trail_f = smoothstep(0.0, 0.22, d_aft_f) * (1.0 - smoothstep(1.10, 2.65, d_aft_f))
    plume_fwd = is_fuse & (absX > 0.30) & (Y < y_ex_fwd + 0.12) & (Y > y_ex_fwd - 2.75)
    soot_core = np.where(plume_fwd, np.exp(-(((Z - (-1.45)) / sig_zf) ** 2)) * trail_f * turb * 0.48, 0.0)
    soot_halo = np.where(
        plume_fwd,
        np.exp(-(((Z - (-1.45)) / (sig_zf * 1.85)) ** 2)) * trail_f * (0.70 + 0.30 * n_broad) * 0.32,
        0.0,
    )
    soot_lead = np.where(
        plume_fwd,
        np.exp(-(((Z - (-1.45)) / (sig_zf * 0.48)) ** 2))
        * smoothstep(0.0, 0.18, d_aft_f)
        * (1.0 - smoothstep(0.85, 2.10, d_aft_f))
        * 0.24,
        0.0,
    )

    # 2. Rear belly General Electric CH-5 turbosupercharger waste-gate exhaust plume (Cylinder02 at Y=-3.05 aft!)
    y_turbo = -3.05
    d_aft_t = np.clip(y_turbo - Y, 0.0, 3.15)
    sig_xt = 0.20 + 0.18 * (d_aft_t / 3.15)
    trail_t = smoothstep(0.0, 0.18, d_aft_t) * (1.0 - smoothstep(1.45, 3.10, d_aft_t))
    plume_turbo = is_fuse & (Nz < -0.18) & (Y < y_turbo + 0.12) & (Y > -6.45)
    turbo_core = np.where(plume_turbo, np.exp(-((absX / sig_xt) ** 2)) * trail_t * turb * 0.78, 0.0)
    turbo_halo = np.where(plume_turbo, np.exp(-((absX / (sig_xt * 1.85)) ** 2)) * trail_t * 0.50, 0.0)
    soot_core = np.maximum(soot_core, turbo_core)
    soot_halo = np.maximum(soot_halo, turbo_halo)

    soot_core = np.clip(soot_core, 0.0, 0.80)
    albedo = albedo * (1.0 - soot_halo[:, :, None]) + COL_SOOT_BROWN[None, None, :] * soot_halo[:, :, None]
    albedo = albedo * (1.0 - soot_core[:, :, None]) + COL_SOOT_DARK[None, None, :] * soot_core[:, :, None]
    albedo = albedo * (1.0 - soot_lead[:, :, None]) + COL_SOOT_LEAD[None, None, :] * soot_lead[:, :, None]
    roughness = roughness * (1.0 - soot_core) + np.maximum(roughness, 0.86 + 0.08 * soot_core) * soot_core
    metallic *= 1.0 - 0.82 * soot_core

    # --- C. R-2800 Radial Oil & Hydraulic Seepage Streaks along Belly & Cowling Aft ---
    oil_streaks = smoothstep(0.46, 0.74, 0.58 * n_stream + 0.42 * n_stream_fine)
    oil_belly = np.where(
        is_fuse & (Nz < -0.25) & (Y > -4.60) & (Y < 3.10),
        oil_streaks * np.where(Y > 0.50, 0.56, 0.36),
        0.0,
    )
    oil_cowl_side = np.where(
        is_fuse & (Y > 0.80) & (Y < 2.80) & (Z < -0.60),
        oil_streaks * 0.34,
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
        | (is_cowl & (Y > 2.85))
        | (is_wing & (c_frac < 0.045) & (absX > 0.85))
        | (wing_walk_m > 0.30),
        smoothstep(0.65, 0.78, chip_grain + 0.06 * wear_edge_prox) * chip_cluster * 0.52,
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
    print("[p47d-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "p47_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "p47_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "p47_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "p47_camo_ao.png", optimize=True)

    upper_wing = is_wing & (Nz > 0.5) & valid
    lower_wing = is_wing & (Nz < -0.5) & valid
    print(
        f"  [stats] upper-wing rough: {roughness[upper_wing].mean():.3f} "
        f"(metallic {metallic[upper_wing].mean():.3f}), "
        f"lower-wing rough: {roughness[lower_wing].mean():.3f}, "
        f"soot max: {soot_core.max():.2f}, gun scorch max: {gun_scorch.max():.2f}"
    )
    for fn in (
        "p47_paint_albedo.png",
        "p47_camo_normal.png",
        "p47_camo_orm.png",
        "p47_camo_ao.png",
    ):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_p47d_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
