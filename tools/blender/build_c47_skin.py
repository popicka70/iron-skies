"""4K photoreal PBR surface & paint synthesizer for the Douglas C-47A Skytrain.

100% original procedural textures (Protected ADR-0015; zero external image inputs).

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`c47_camo_ao.png`) baked by `build_c47.py` and writes:

    <texture_dir>/c47_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/c47_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/c47_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/c47_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity (matching art/aircraft/c47/scheme.json):
    Douglas C-47A-15-DK Skytrain, serial 42-92847 "That's All, Brother",
    codes 3X-W, 87th Troop Carrier Squadron / 438th Troop Carrier Group,
    IX Troop Carrier Command, RAF Greenham Common, 6 June 1944 (Mission Albany
    D-Day lead aircraft). Weathered USAAF Olive Drab 41 upper surfaces over
    Neutral Gray 43 undersides along a softly undulating lower-fuselage
    demarcation; hastily hand-brushed June 1944 D-Day black/white 18-inch
    invasion stripes around the rear fuselage and inner/mid wings with subtle
    brush-feathered edges & gloss disparity; black neoprene leading-edge
    de-icer boots on wings, tailplane & fin; crisp pure-vector non-mirrored
    white '3X' squadron codes on both forward flanks, yellow "THAT'S ALL,
    BROTHER" on port nose, white 'W' & yellow '292847' serial on both sides of
    vertical fin, Spec AN-I-9b USAAF Star-and-Bar national insignias, wing-root
    walkways, red NO STEP stencils & yellow fuel-filler caps, flush panel seams,
    raised/flush rivet rows, Dzus cowl fasteners, stressed-skin oil-canning,
    doped-fabric rib stitching on control surfaces, port double cargo door
    detail, and Pratt & Whitney R-1830-92 Twin Wasp exhaust soot & radial
    oil/hydraulic seepage streaks trailing aft over nacelles & wings.

Usage:
    python3 tools/blender/build_c47_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated June 1944 USAAF Olive Drab 41 / Neutral Gray 43 colours (sRGB)
# ---------------------------------------------------------------------------

COL_OD41 = np.array([78, 82, 54], dtype=np.float32) / 255.0               # USAAF Olive Drab 41
COL_OD41_FADE = np.array([98, 96, 67], dtype=np.float32) / 255.0          # Sun-chalked OD 41 upper skin
COL_OD41_PATCH = np.array([66, 76, 50], dtype=np.float32) / 255.0         # Depot OD/Medium Green touch-up
COL_NEUTRAL_GRAY = np.array([112, 115, 110], dtype=np.float32) / 255.0    # USAAF Neutral Gray 43
COL_STRIPE_WHITE = np.array([228, 226, 218], dtype=np.float32) / 255.0    # Hand-brushed D-Day distemper white
COL_STRIPE_BLACK = np.array([24, 24, 25], dtype=np.float32) / 255.0       # Hand-brushed D-Day lampblack
COL_INSIGNIA_BLUE = np.array([28, 44, 88], dtype=np.float32) / 255.0      # USAAF Insignia Blue
COL_INSIGNIA_WHITE = np.array([232, 230, 222], dtype=np.float32) / 255.0  # Aged Insignia White
COL_YELLOW = np.array([226, 184, 48], dtype=np.float32) / 255.0           # USAAF Identification Yellow
COL_DEICER_BLACK = np.array([28, 29, 31], dtype=np.float32) / 255.0       # Neoprene de-icer boot rubber
COL_WALKWAY = np.array([34, 35, 34], dtype=np.float32) / 255.0            # Gritty non-skid wing walkway
COL_STENCIL_RED = np.array([162, 38, 32], dtype=np.float32) / 255.0       # NO STEP stencil red
COL_STENCIL_YELLOW = np.array([216, 172, 42], dtype=np.float32) / 255.0   # Fuel filler cap yellow
COL_ALCLAD_CHIP = np.array([168, 174, 180], dtype=np.float32) / 255.0     # Exposed Alclad 24S-T chip
COL_SOOT_DARK = np.array([19, 18, 17], dtype=np.float32) / 255.0          # Twin Wasp charcoal exhaust soot
COL_SOOT_BROWN = np.array([58, 45, 33], dtype=np.float32) / 255.0         # Warm burnt-carbon exhaust halo
COL_SOOT_LEAD = np.array([98, 92, 80], dtype=np.float32) / 255.0          # 100-octane leaded pale grey-tan
COL_OIL = np.array([20, 17, 13], dtype=np.float32) / 255.0                # Radial oil & hydraulic seepage
COL_DIRT = np.array([86, 78, 62], dtype=np.float32) / 255.0               # Wing-walk mud & scuff dust

# Exact C-47A geometry references matching tools/blender/build_c47.py
SPINNER_TIP_Y = 7.00
NACELLE_X = 2.82
NACELLE_FRONT_S = 3.00
NACELLE_FRONT_Y = SPINNER_TIP_Y - NACELLE_FRONT_S  # +4.00 m
NACELLE_Z = -1.04

_WING_X = np.array(
    [0.0, 3.8, 4.5, 5.5, 6.5, 7.5, 8.5, 9.5, 10.5, 11.5, 12.5, 13.5, 14.0, 14.3, 14.55],
    dtype=np.float32,
)
_WING_LE_Y = np.array(
    [2.135, 2.135, 1.963, 1.710, 1.457, 1.200, 0.945, 0.690, 0.437, 0.180, -0.075, -0.330, -0.478, -0.677, -1.000],
    dtype=np.float32,
)
_WING_TE_Y = np.array(
    [-2.150, -2.150, -2.140, -2.130, -2.120, -2.110, -2.100, -2.090, -2.070, -2.060, -2.050, -2.035, -1.907, -1.685, -1.305],
    dtype=np.float32,
)

_TAIL_X = np.array([0.42, 1.50, 2.50, 3.50, 4.00, 4.30], dtype=np.float32)
_TAIL_LE_Y = (SPINNER_TIP_Y - np.array([16.40, 16.70, 17.10, 17.50, 17.80, 18.30], dtype=np.float32)).astype(np.float32)
_TAIL_TE_Y = (SPINNER_TIP_Y - np.array([19.20, 19.18, 19.18, 19.13, 19.00, 18.60], dtype=np.float32)).astype(np.float32)

_FIN_Z = np.array([1.555, 1.735, 1.915, 2.095, 2.275, 2.455, 2.635, 2.815, 2.995, 3.175, 3.355, 3.535, 3.715, 3.895], dtype=np.float32)
_FIN_LE_Y = np.array([-8.372, -8.671, -8.847, -8.963, -9.073, -9.189, -9.301, -9.411, -9.523, -9.635, -9.749, -9.879, -10.085, -10.468], dtype=np.float32)
_FIN_TE_Y = np.array([-12.248, -12.229, -12.209, -12.187, -12.169, -12.145, -12.127, -12.105, -12.085, -12.065, -12.043, -12.025, -11.925, -10.945], dtype=np.float32)


# ---------------------------------------------------------------------------
# Fast deterministic 3D smooth value noise & sampling utilities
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
# Pure-vector USAAF 45-deg chamfered stencil glyphs & Spec AN-I-9b Star-and-Bar
# ---------------------------------------------------------------------------


def draw_usaaf_glyph(
    draw: ImageDraw.ImageDraw, ch: str, x0: float, y0: float, w: float, h: float, stroke: float, fill: int = 255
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

    if ch == "A":
        poly([(xm - s * 0.60, y0), (xm + s * 0.60, y0), (x1, y1), (x1 - s * 1.08, y1), (xm, y0 + s * 1.45), (x0 + s * 1.08, y1), (x0, y1)])
        rect(x0 + w * 0.19, ym + s * 0.25, x1 - w * 0.19, ym + s * 1.25)
    elif ch == "B":
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.45),
            (x1 - c * 0.65, ym), (x1, ym + c * 0.45), (x1, y1 - c),
            (x1 - c, y1), (x0, y1),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.45], fill=0)
        draw.rectangle([x0 + s, ym + s * 0.45, x1 - s, y1 - s], fill=0)
    elif ch == "E":
        rect(x0, y0, x0 + s, y1)
        rect(x0, y0, x1, y0 + s)
        rect(x0, ym - s * 0.48, x1 - w * 0.14, ym + s * 0.52)
        rect(x0, y1 - s, x1, y1)
    elif ch == "H":
        rect(x0, y0, x0 + s, y1)
        rect(x1 - s, y0, x1, y1)
        rect(x0, ym - s * 0.50, x1, ym + s * 0.50)
    elif ch == "I":
        rect(xm - s * 0.55, y0, xm + s * 0.55, y1)
        rect(x0 + w * 0.14, y0, x1 - w * 0.14, y0 + s * 0.85)
        rect(x0 + w * 0.14, y1 - s * 0.85, x1 - w * 0.14, y1)
    elif ch == "L":
        rect(x0, y0, x0 + s, y1)
        rect(x0, y1 - s, x1, y1)
    elif ch == "N":
        rect(x0, y0, x0 + s, y1)
        rect(x1 - s, y0, x1, y1)
        poly([(x0, y0), (x0 + s * 1.08, y0), (x1, y1), (x1 - s * 1.08, y1)])
    elif ch == "O" or ch == "0":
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
    elif ch == "P":
        rect(x0, y0, x0 + s, y1)
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym + s * 0.35 - c),
            (x1 - c, ym + s * 0.35), (x0, ym + s * 0.35),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.45], fill=0)
    elif ch == "R":
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.35),
            (x1 - c, ym + s * 0.35), (x0, ym + s * 0.35),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.45], fill=0)
        rect(x0, y0, x0 + s, y1)
        poly([
            (x0 + w * 0.42, ym + s * 0.10),
            (x0 + w * 0.42 + s * 1.15, ym + s * 0.10),
            (x1, y1),
            (x1 - s * 1.15, y1),
        ])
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
    elif ch == "W":
        poly([(x0, y0), (x0 + s * 1.02, y0), (x0 + w * 0.25 + s * 0.48, y1), (x0 + w * 0.25 - s * 0.48, y1)])
        poly([(x0 + w * 0.25 - s * 0.42, y1), (x0 + w * 0.25 + s * 0.42, y1), (xm + s * 0.48, ym - s * 0.25), (xm - s * 0.48, ym - s * 0.25)])
        poly([(xm - s * 0.48, ym - s * 0.25), (xm + s * 0.48, ym - s * 0.25), (x1 - w * 0.25 + s * 0.42, y1), (x1 - w * 0.25 - s * 0.42, y1)])
        poly([(x1 - s * 1.02, y0), (x1, y0), (x1 - w * 0.25 + s * 0.48, y1), (x1 - w * 0.25 - s * 0.48, y1)])
    elif ch == "X":
        poly([(x0, y0), (x0 + s * 1.15, y0), (x1, y1), (x1 - s * 1.15, y1)])
        poly([(x1 - s * 1.15, y0), (x1, y0), (x0 + s * 1.15, y1), (x0, y1)])
    elif ch == "2":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - s * 0.08),
            (x1 - c, ym + s * 0.35), (x0 + s, y1 - s), (x1, y1 - s),
            (x1, y1), (x0, y1), (x0, y1 - s * 1.05), (x1 - s, ym),
            (x1 - s, y0 + s), (x0 + s, y0 + s), (x0 + s, y0 + h * 0.28),
            (x0, y0 + h * 0.28), (x0, y0 + c),
        ])
    elif ch == "3":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.35),
            (x1 - c, ym + s * 0.32), (x1, ym + s * 0.55), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y1 - s * 1.35),
            (x0 + s, y1 - s * 1.35), (x0 + s, y1 - s), (x1 - s, y1 - s),
            (x1 - s, ym + s * 0.45), (x0 + w * 0.28, ym + s * 0.45),
            (x0 + w * 0.28, ym - s * 0.45), (x1 - s, ym - s * 0.45),
            (x1 - s, y0 + s), (x0 + s, y0 + s), (x0 + s, y0 + s * 1.35),
            (x0, y0 + s * 1.35), (x0, y0 + c),
        ])
    elif ch == "4":
        rect(x1 - s * 1.65, y0, x1 - s * 0.65, y1)
        rect(x0, ym + s * 0.25, x1, ym + s * 1.25)
        poly([(x0, ym + s * 0.35), (x0 + s * 1.05, ym + s * 0.35), (x1 - s * 0.65, y0), (x1 - s * 1.65, y0)])
    elif ch == "7":
        rect(x0, y0, x1, y0 + s)
        poly([(x1 - s * 1.12, y0 + s * 0.5), (x1, y0 + s * 0.5), (x0 + w * 0.36 + s * 0.55, y1), (x0 + w * 0.36 - s * 0.55, y1)])
    elif ch == "8":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.40),
            (x1 - c * 0.55, ym), (x1, ym + c * 0.40), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, ym + c * 0.40),
            (x0 + c * 0.55, ym), (x0, ym - c * 0.40), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.45], fill=0)
        draw.rectangle([x0 + s, ym + s * 0.45, x1 - s, y1 - s], fill=0)
    elif ch == "9":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y1 - s * 1.35),
            (x0 + s, y1 - s * 1.35), (x0 + s, y1 - s), (x1 - s, y1 - s),
            (x1 - s, ym + s * 0.45), (x0 + c, ym + s * 0.45), (x0, ym + s * 0.45 - c),
            (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.45], fill=0)
    elif ch == "'":
        poly([(xm - s * 0.35, y0), (xm + s * 0.55, y0), (xm + s * 0.15, y0 + h * 0.30), (xm - s * 0.40, y0 + h * 0.30)])
    elif ch == ",":
        poly([(xm - s * 0.25, y1 - h * 0.28), (xm + s * 0.65, y1 - h * 0.28), (xm + s * 0.10, y1 + h * 0.06), (xm - s * 0.45, y1 + h * 0.06)])
    elif ch == "-":
        rect(x0 + w * 0.14, ym - s * 0.45, x1 - w * 0.14, ym + s * 0.45)


def rasterize_usaaf_string(
    text: str,
    u_centers_m: list[float],
    v_center_m: float,
    height_m: float,
    width_m: float,
    stroke_m: float,
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 240,
    mirror_u: bool = False,
) -> np.ndarray:
    """Rasterize crisp USAAF stencil characters into a 2D float mask [0, 1]."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)

    gw = int(round(width_m * ppm))
    gh = int(round(height_m * ppm))
    gs = max(2, int(round(stroke_m * ppm)))
    pad = 8
    for ch, uc in zip(text, u_centers_m):
        if ch == " ":
            continue
        glyph = Image.new("L", (gw + 2 * pad, gh + 2 * pad), 0)
        gd = ImageDraw.Draw(glyph)
        draw_usaaf_glyph(gd, ch, pad, pad, gw, gh, gs, fill=255)
        if mirror_u:
            glyph = glyph.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        px = int(round((uc - u0) * ppm - (gw + 2 * pad) * 0.5))
        py = int(round((v1 - v_center_m) * ppm - (gh + 2 * pad) * 0.5))
        img.paste(glyph, (px, py), glyph)

    img = img.filter(ImageFilter.GaussianBlur(0.70))
    return np.asarray(img, dtype=np.float32) / 255.0


def star_and_bar_masks(
    u: np.ndarray,
    v: np.ndarray,
    cu: float,
    cv: float,
    radius: float,
    star_up_sign: float = 1.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Crisp analytic USAAF Star-and-Bar masks (blue_bg, white_fg) per Spec AN-I-9b."""
    du = u - cu
    dv = (v - cv) * star_up_sign
    r = np.hypot(du, dv)

    border = radius * 0.115
    bar_h_half = radius * 0.255
    bar_u0 = radius * 0.88
    bar_u1 = radius * 1.98

    in_blue_disc = smoothstep(radius + border + 0.005, radius + border - 0.005, r)
    abs_du = np.abs(du)
    abs_dv = np.abs(dv)
    in_blue_bar = (
        smoothstep(bar_u0 - 0.005, bar_u0 + 0.005, abs_du)
        * smoothstep(bar_u1 + border + 0.005, bar_u1 + border - 0.005, abs_du)
        * smoothstep(bar_h_half + border + 0.005, bar_h_half + border - 0.005, abs_dv)
    )
    blue_mask = np.maximum(in_blue_disc, in_blue_bar)

    in_white_bar = (
        smoothstep(bar_u0 + 0.005, bar_u0 + 0.015, abs_du)
        * smoothstep(bar_u1 + 0.005, bar_u1 - 0.005, abs_du)
        * smoothstep(bar_h_half + 0.005, bar_h_half - 0.005, abs_dv)
    )

    ang = np.arctan2(du, dv)
    sector = ((ang + math.pi / 5.0) % (2.0 * math.pi / 5.0)) - math.pi / 5.0
    r_in = radius * math.sin(math.radians(18.0)) / math.sin(math.radians(54.0))
    x1, y1 = 0.0, radius
    x2, y2 = r_in * math.sin(math.pi / 5.0), r_in * math.cos(math.pi / 5.0)
    nx_e = y2 - y1
    ny_e = -(x2 - x1)
    px = r * np.sin(np.abs(sector))
    py = r * np.cos(np.abs(sector))
    sd = ((px - x1) * nx_e + (py - y1) * ny_e) / math.hypot(nx_e, ny_e)
    in_white_star = smoothstep(-0.004, 0.004, sd)

    white_mask = np.maximum(in_white_bar, in_white_star)
    return blue_mask, white_mask


def wing_le_te(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    le_y = np.interp(abs_x, _WING_X, _WING_LE_Y).astype(np.float32)
    te_y = np.interp(abs_x, _WING_X, _WING_TE_Y).astype(np.float32)
    return le_y, te_y


def tail_le_te(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    le_y = np.interp(abs_x, _TAIL_X, _TAIL_LE_Y).astype(np.float32)
    te_y = np.interp(abs_x, _TAIL_X, _TAIL_TE_Y).astype(np.float32)
    return le_y, te_y


def fin_le_te(z: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    le_y = np.interp(z, _FIN_Z, _FIN_LE_Y).astype(np.float32)
    te_y = np.interp(z, _FIN_Z, _FIN_TE_Y).astype(np.float32)
    return le_y, te_y


# ---------------------------------------------------------------------------
# Main 4K Photoreal USAAF OD 41 / NG 43 + D-Day Invasion Stripes Synthesizer
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, texture_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("[c47-skin] Loading 4K geometry buffers & 2K Cycles AO...")
    pos = np.load(cache / "pos.npy") - 20.0
    nrm = np.load(cache / "nrm.npy") * 2.0 - 1.0
    tag_f = np.load(cache / "tag.npy")
    H, W, _ = pos.shape

    nlen = np.maximum(1e-5, np.linalg.norm(nrm, axis=2, keepdims=True))
    nrm /= nlen

    tag = np.rint(tag_f[..., 0] * 10.0).astype(np.int32)
    valid = tag_f[..., 1] > 0.5
    del tag_f, nlen

    X = pos[..., 0]
    Y = pos[..., 1]
    Z = pos[..., 2]
    absX = np.abs(X)
    Nx = nrm[..., 0]
    Ny = nrm[..., 1]
    Nz = nrm[..., 2]
    del pos, nrm

    ao_path = cache / "ao_raw.png"
    if not ao_path.exists():
        ao_path = out / "c47_camo_ao.png"
    if ao_path.exists():
        ao_2k = np.asarray(Image.open(ao_path).convert("L"), dtype=np.float32) / 255.0
        ao_4k = np.asarray(
            Image.fromarray(np.uint8(np.clip(ao_2k * 255.0, 0, 255)), mode="L").resize(
                (W, H), Image.Resampling.BILINEAR
            ),
            dtype=np.float32,
        ) / 255.0
        del ao_2k
    else:
        ao_4k = np.ones((H, W), dtype=np.float32)

    # =========================================================================
    # 1. MULTI-SCALE 3D WORLD NOISE & SPATIAL CLASSIFICATION
    # =========================================================================
    print("[c47-skin] Generating deterministic 3D paint grain, panel & airflow noise...")
    n_broad = value_noise_3d(X, Y, Z, 0.78, 1944)
    n_mid = value_noise_3d(X, Y, Z, 3.6, 2928)
    n_fine = value_noise_3d(X, Y, Z, 14.5, 4380)
    n_micro = value_noise_3d(X, Y, Z, 48.0, 8747)
    n_stream = value_noise_3d(X * 2.2, Y * 0.24, Z * 2.2, 2.2, 6644)
    n_stream_fine = value_noise_3d(X * 5.0, Y * 0.50, Z * 5.0, 4.4, 9284)
    # High-frequency hand-brush feathering noise for June 1944 D-Day invasion stripes!
    n_brush = value_noise_3d(X * 9.0, Y * 9.0, Z * 9.0, 2.5, 6064)

    is_fuse = (tag == 0)
    is_wing = (tag == 1)
    is_nacelle = (tag == 2)
    is_tailplane = (tag == 3)
    is_fin = (tag == 4)
    is_ctrl = (tag == 5)
    is_fairing = (tag == 6)

    is_wing_ctrl = is_ctrl & (Y > -5.5)
    is_aileron = is_wing_ctrl & (absX > 7.9)
    is_flap = is_wing_ctrl & (absX <= 7.9)
    is_rudder = is_ctrl & (Y <= -5.5) & (absX < 0.35) & (Z > 0.20)
    is_elevator = is_ctrl & (Y <= -5.5) & (~is_rudder)
    is_fin_all = is_fin | is_rudder
    is_wing_all = is_wing | is_wing_ctrl
    is_fabric = is_aileron | is_elevator | is_rudder

    le_y, te_y = wing_le_te(absX)
    chord = np.maximum(le_y - te_y, 0.35)
    c_frac = np.clip((le_y - Y) / chord, 0.0, 1.0)

    tle_y, tte_y = tail_le_te(absX)
    t_chord = np.maximum(tle_y - tte_y, 0.25)
    tc_frac = np.clip((tle_y - Y) / t_chord, 0.0, 1.0)

    fle_y, fte_y = fin_le_te(Z)
    f_chord = np.maximum(fle_y - fte_y, 0.25)
    fc_frac = np.clip((fle_y - Y) / f_chord, 0.0, 1.0)

    nac_dx = absX - NACELLE_X
    nac_dz = Z - NACELLE_Z
    nac_dy = NACELLE_FRONT_Y - Y  # positive moving aft from cowl front
    nac_ang = np.arctan2(nac_dz, nac_dx)

    # =========================================================================
    # 2. USAAF OLIVE DRAB 41 / NEUTRAL GRAY 43 BASE CAMOUFLAGE
    # =========================================================================
    print("[c47-skin] Synthesizing weathered USAAF Olive Drab 41 & Neutral Gray 43...")

    # Undulating lower-fuselage Olive Drab 41 -> Neutral Gray 43 demarcation
    # (Tracks wing-root fairing & lower belly cleanly, rising slightly toward tail cone)
    demarc_wave = (
        -0.78
        + 0.085 * np.sin(Y * 0.65 + 0.5 * np.sign(X))
        + 0.050 * (n_broad - 0.5) * 2.0
    )
    demarc_wave = np.where(Y > 3.5, demarc_wave + 0.14 * smoothstep(3.5, 6.2, Y), demarc_wave)
    demarc_wave = np.where(Y < -6.5, demarc_wave + 0.45 * smoothstep(-6.5, -11.5, Y), demarc_wave)

    fuse_od_w = smoothstep(-0.08, 0.08, Z - demarc_wave) * smoothstep(-0.46, -0.06, Nz)
    wing_od_w = smoothstep(-0.08, 0.18, Nz)
    tail_od_w = smoothstep(-0.08, 0.18, Nz)
    nac_od_w = smoothstep(-0.20, 0.10, nac_dz) * smoothstep(-0.38, 0.06, Nz)
    fair_od_w = smoothstep(-0.68, -0.45, Z) * smoothstep(-0.25, 0.10, Nz)

    od_w = np.where(
        is_fuse,
        fuse_od_w,
        np.where(
            is_nacelle,
            nac_od_w,
            np.where(
                is_fin_all,
                1.0,
                np.where(
                    is_fairing,
                    fair_od_w,
                    np.where(is_tailplane | is_elevator, tail_od_w, wing_od_w),
                ),
            ),
        ),
    ).astype(np.float32)

    # Subtle depot Olive Drab / Medium Green touch-up patch variation on upper surfaces
    patch_noise = value_noise_3d(X * 0.55, Y * 0.55, Z * 0.55, 1.0, 4142)
    od_patch_w = smoothstep(0.56, 0.80, patch_noise) * od_w * 0.42
    del patch_noise

    # Stressed-skin panel grid for subtle panel-to-panel tonal & roughness variation
    fuse_y_stops = np.array(
        [-11.8, -10.8, -9.8, -8.8, -7.8, -6.8, -5.8, -4.8, -3.8, -2.8, -1.8, -0.8, 0.2, 1.2, 2.2, 3.2, 4.2, 5.2, 6.1],
        dtype=np.float32,
    )
    fuse_z_stops = np.array([-0.85, -0.28, 0.30, 0.88, 1.32], dtype=np.float32)
    fuse_y_bins = np.searchsorted(fuse_y_stops, Y).astype(np.int32)
    fuse_z_bins = np.searchsorted(fuse_z_stops, Z).astype(np.int32)

    wing_x_stops = np.array(
        [1.25, 2.20, 3.45, 4.65, 5.85, 7.15, 8.45, 9.75, 11.05, 12.35, 13.55],
        dtype=np.float32,
    )
    wing_x_bins = np.searchsorted(wing_x_stops, absX).astype(np.int32)
    wing_c_bins = np.searchsorted(np.array([0.22, 0.50, 0.755], dtype=np.float32), c_frac).astype(np.int32)

    nac_y_stops = np.array([0.38, 1.02, 1.68, 2.30], dtype=np.float32)
    nac_y_bins = np.searchsorted(nac_y_stops, nac_dy).astype(np.int32)
    nac_ang_bins = np.floor(((nac_ang + math.pi) / math.tau) * 6.0).astype(np.int32)

    fin_z_stops = np.array([1.75, 2.35, 2.95, 3.48], dtype=np.float32)
    fin_z_bins = np.searchsorted(fin_z_stops, Z).astype(np.int32)

    side_sign = np.where(X >= 0.0, 1, 2)
    top_sign = np.where(Nz >= 0.0, 1, 2)

    panel_id = np.where(
        is_fuse,
        fuse_y_bins * 29 + fuse_z_bins * 11 + side_sign * 5,
        np.where(
            is_wing_all,
            wing_x_bins * 37 + wing_c_bins * 13 + side_sign * 7 + top_sign * 3 + tag * 41 + 200,
            np.where(
                is_nacelle,
                nac_y_bins * 31 + nac_ang_bins * 13 + side_sign * 7 + 500,
                fuse_y_bins * 19 + fin_z_bins * 11 + side_sign * 5 + tag * 43 + 800,
            ),
        ),
    )
    panel_hash = ((panel_id * 1103515245 + 12345) & 0x7FFF).astype(np.float32) / 32767.0
    panel_hash2 = (((panel_id + 23) * 214013 + 2531011) & 0x7FFF).astype(np.float32) / 32767.0

    # Operational OD 41 weathering: sun-chalking & subtle warm/cool panel shift
    panel_tone = 0.962 + 0.076 * panel_hash
    paint_grain = (
        0.96
        + 0.070 * (n_broad - 0.5)
        + 0.044 * (n_mid - 0.5)
        + 0.024 * (n_fine - 0.5)
        + 0.015 * (n_micro - 0.5)
    )
    sun_fade = np.clip(Nz, 0.0, 1.0) * (0.14 + 0.24 * n_broad)

    od_base = (
        COL_OD41[None, None, :] * (1.0 - sun_fade[:, :, None])
        + COL_OD41_FADE[None, None, :] * sun_fade[:, :, None]
    )
    upper_col = (
        od_base * (1.0 - od_patch_w[:, :, None])
        + COL_OD41_PATCH[None, None, :] * od_patch_w[:, :, None]
    ) * (panel_tone * paint_grain)[:, :, None]

    ng_col = COL_NEUTRAL_GRAY[None, None, :] * (
        0.93 + 0.12 * panel_hash[:, :, None] + 0.07 * (n_broad[:, :, None] - 0.5) + 0.035 * (n_mid[:, :, None] - 0.5)
    )

    albedo = ng_col * (1.0 - od_w[:, :, None]) + upper_col * od_w[:, :, None]

    # Subtle warmer doped-fabric tonal shift on control surfaces
    albedo = np.where(is_fabric[:, :, None], albedo * (0.96 + 0.05 * n_mid[:, :, None]), albedo)

    # Slightly darker operational olive shade on the port double cargo door panels
    in_cargo_door = is_fuse & (X < -0.45) & (Nx < -0.45) & (Y >= -5.80) & (Y <= -4.30) & (Z >= -0.78) & (Z <= 0.86)
    albedo = np.where(in_cargo_door[:, :, None], albedo * 0.90, albedo)

    # =========================================================================
    # 3. HAND-BRUSHED JUNE 1944 D-DAY INVASION STRIPES (FUSELAGE & WINGS)
    # =========================================================================
    print("[c47-skin] Painting June 1944 hand-brushed D-Day invasion stripes & de-icer boots...")

    # Slight organic brush-edge wobble (~ +/-9 mm) from hasty June 4-5 field application!
    edge_wobble = (n_brush - 0.5) * 0.018 + (n_mid - 0.5) * 0.012
    bw = 0.4572  # exact 18-inch AEAF invasion stripe band width

    # A. Rear fuselage wrap-around stripes: Y in [-8.136, -5.850] (5 bands: W/B/W/B/W)
    y_st = Y + edge_wobble
    in_fuse_stripe = is_fuse & (y_st >= -8.136) & (y_st <= -5.850)
    fuse_band_f = (-5.850 - y_st) / bw  # 0..5 moving aft
    fuse_band_i = np.clip(np.floor(fuse_band_f).astype(np.int32), 0, 4)
    # Soft hand-brushed edge transition (~12 mm feather)
    fuse_outer_soft = smoothstep(-8.148, -8.124, y_st) * smoothstep(-5.838, -5.862, y_st)
    fuse_stripe_w = np.where(is_fuse, fuse_outer_soft, 0.0)
    fuse_is_white = (fuse_band_i % 2 == 0).astype(np.float32)
    # Soften internal W/B transitions subtly so stripes read hand-painted rather than digital!
    frac_fb = fuse_band_f - np.floor(fuse_band_f)
    near_fb = smoothstep(0.0, 0.026, frac_fb) * smoothstep(1.0, 0.974, frac_fb)
    fuse_white_m = fuse_stripe_w * np.where(fuse_band_i % 2 == 0, 0.5 + 0.5 * near_fb, 0.5 - 0.5 * near_fb)
    fuse_black_m = fuse_stripe_w * (1.0 - np.where(fuse_band_i % 2 == 0, 0.5 + 0.5 * near_fb, 0.5 - 0.5 * near_fb))

    # B. Chordwise wing stripes (both upper & lower wings + flaps/ailerons): |X| in [6.050, 8.336]
    x_st = absX + edge_wobble
    wing_outer_soft = smoothstep(6.038, 6.062, x_st) * smoothstep(8.348, 8.324, x_st)
    wing_stripe_w = np.where(is_wing_all, wing_outer_soft, 0.0)
    wing_band_f = (x_st - 6.050) / bw
    wing_band_i = np.clip(np.floor(wing_band_f).astype(np.int32), 0, 4)
    frac_wb = wing_band_f - np.floor(wing_band_f)
    near_wb = smoothstep(0.0, 0.026, frac_wb) * smoothstep(1.0, 0.974, frac_wb)
    wing_white_m = wing_stripe_w * np.where(wing_band_i % 2 == 0, 0.5 + 0.5 * near_wb, 0.5 - 0.5 * near_wb)
    wing_black_m = wing_stripe_w * (1.0 - np.where(wing_band_i % 2 == 0, 0.5 + 0.5 * near_wb, 0.5 - 0.5 * near_wb))

    stripe_white = np.maximum(fuse_white_m, wing_white_m)
    stripe_black = np.maximum(fuse_black_m, wing_black_m)
    stripe_any = np.clip(stripe_white + stripe_black, 0.0, 1.0)

    # Subtle hand-brushed distemper streak coverage (lets a whisper of underlying camo breathe!)
    brush_cov_w = np.clip(0.90 + 0.09 * n_brush + 0.05 * (n_fine - 0.5), 0.84, 0.99)
    brush_cov_b = np.clip(0.92 + 0.07 * n_brush + 0.04 * (n_fine - 0.5), 0.87, 0.99)
    sw_col = COL_STRIPE_WHITE[None, None, :] * (0.94 + 0.09 * (n_mid[:, :, None] - 0.5) + 0.04 * (n_fine[:, :, None] - 0.5))
    sb_col = COL_STRIPE_BLACK[None, None, :] * (0.90 + 0.16 * (n_mid[:, :, None] - 0.5))

    albedo = albedo * (1.0 - (stripe_white * brush_cov_w)[:, :, None]) + sw_col * (stripe_white * brush_cov_w)[:, :, None]
    albedo = albedo * (1.0 - (stripe_black * brush_cov_b)[:, :, None]) + sb_col * (stripe_black * brush_cov_b)[:, :, None]
    del in_fuse_stripe, fuse_band_f, fuse_band_i, fuse_outer_soft, fuse_stripe_w, fuse_is_white, near_fb
    del wing_outer_soft, wing_stripe_w, wing_band_f, wing_band_i, near_wb, fuse_white_m, fuse_black_m, wing_white_m, wing_black_m

    # Iconic black neoprene rubber de-icer boots on wing, tailplane & vertical fin leading edges!
    # Applied AFTER invasion stripes so black rubber boots stay authentically unpainted!
    not_nac_le = np.abs(absX - NACELLE_X) > 0.80
    boot_wing = is_wing & (absX > 1.26) & (absX < 13.70) & not_nac_le & (c_frac < 0.088)
    boot_tail = is_tailplane & (absX > 1.38) & (absX < 4.05) & (tc_frac < 0.110)
    boot_fin = is_fin & (Z > 1.75) & (Z < 3.60) & (fc_frac < 0.092)
    deicer_m = np.where(
        boot_wing,
        smoothstep(0.088, 0.072, c_frac),
        np.where(
            boot_tail,
            smoothstep(0.110, 0.092, tc_frac),
            np.where(boot_fin, smoothstep(0.092, 0.074, fc_frac), 0.0),
        ),
    ).astype(np.float32)
    deicer_col = COL_DEICER_BLACK[None, None, :] * (0.92 + 0.14 * (n_mid[:, :, None] - 0.5))
    albedo = albedo * (1.0 - deicer_m[:, :, None]) + deicer_col * deicer_m[:, :, None]

    # =========================================================================
    # 4. 87TH TCS / 438TH TCG "THAT'S ALL, BROTHER" (3X-W) 4K MARKINGS
    # =========================================================================
    print("[c47-skin] Painting non-mirrored 3X-W codes, THAT'S ALL BROTHER, 292847 & Star-and-Bar...")

    # --- A. Fuselage USAAF Star-and-Bar (Y = -3.50, Z = -0.15, clear of windows & cargo door!) ---
    fuse_flank_star = is_fuse & (absX > 0.42) & (np.abs(Nx) > 0.42) & (Y > -4.35) & (Y < -2.65)
    sb_blue_f, sb_white_f = star_and_bar_masks(Y, Z, -3.50, -0.15, 0.38, star_up_sign=1.0)
    sb_blue_f = np.where(fuse_flank_star, sb_blue_f, 0.0)
    sb_white_f = np.where(fuse_flank_star, sb_white_f, 0.0)

    # --- B. Wing USAAF Star-and-Bar (Port Upper & Starboard Lower, clear of wing stripes!) ---
    in_wing_up_l = is_wing_all & (Nz > 0.35) & (X < -9.2) & (X > -13.6)
    sb_blue_wu, sb_white_wu = star_and_bar_masks(X, Y, -11.55, -1.05, 0.72, star_up_sign=1.0)
    sb_blue_wu = np.where(in_wing_up_l, sb_blue_wu, 0.0)
    sb_white_wu = np.where(in_wing_up_l, sb_white_wu, 0.0)

    in_wing_lo_r = is_wing_all & (Nz < -0.35) & (X > 9.2) & (X < 13.6)
    sb_blue_wl, sb_white_wl = star_and_bar_masks(X, Y, 11.55, -1.05, 0.72, star_up_sign=1.0)
    sb_blue_wl = np.where(in_wing_lo_r, sb_blue_wl, 0.0)
    sb_white_wl = np.where(in_wing_lo_r, sb_white_wl, 0.0)

    # --- C. Non-Mirrored White '3X' Squadron Codes on Both Forward Fuselage Flanks ---
    # Clear of cabin windows (Y <= 2.75, Z >= 0.43) and port nose art (Y >= 4.45)!
    fuse_stbd_fwd = is_fuse & (X > 0.35) & (Nx > 0.42) & (Y > 2.75) & (Y < 4.30)
    fuse_port_fwd = is_fuse & (X < -0.35) & (Nx < -0.42) & (Y > 2.75) & (Y < 4.30)
    code_u_range = (2.70, 4.30)
    code_v_range = (-0.35, 0.55)
    # Starboard (+X, Nx > 0): left is -Y (tail), right is +Y (nose) -> '3' at 3.23, 'X' at 3.67, mirror_u=False
    # Port (-X, Nx < 0): left is +Y (nose), right is -Y (tail) -> '3' at 3.67, 'X' at 3.23, mirror_u=True
    code_stbd = rasterize_usaaf_string(
        "3X", [3.23, 3.67], 0.12, 0.52, 0.34, 0.088,
        code_u_range, code_v_range, ppm=260, mirror_u=False,
    )
    code_port = rasterize_usaaf_string(
        "3X", [3.67, 3.23], 0.12, 0.52, 0.34, 0.088,
        code_u_range, code_v_range, ppm=260, mirror_u=True,
    )
    codes_white = np.maximum(
        np.where(fuse_stbd_fwd, sample_2d(code_stbd, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_port_fwd, sample_2d(code_port, Y, Z, code_u_range, code_v_range), 0.0),
    )
    del code_stbd, code_port

    # --- D. Port Forward Nose Yellow "THAT'S ALL, BROTHER" (Port Side ONLY!) ---
    nose_port = is_fuse & (X < -0.18) & (Nx < -0.38) & (Y > 4.35) & (Y < 6.55) & (Z > -0.25) & (Z < 0.40)
    nose_u_range = (4.35, 6.55)
    nose_v_range = (-0.25, 0.40)
    nose_str = "THAT'S ALL, BROTHER"
    # Descending Y on port side so nose (+Y, left) reads 'T' -> tail (-Y, right) reads 'R'!
    nose_ys = [6.30 - i * 0.095 for i in range(len(nose_str))]
    nose_name_img = rasterize_usaaf_string(
        nose_str, nose_ys, 0.08, 0.132, 0.068, 0.018,
        nose_u_range, nose_v_range, ppm=300, mirror_u=True,
    )
    nose_yellow = np.where(nose_port, sample_2d(nose_name_img, Y, Z, nose_u_range, nose_v_range), 0.0)
    del nose_name_img

    # --- E. Vertical Fin White 'W' & Yellow Serial '292847' on Both Flanks ---
    fin_stbd = is_fin_all & (Nx > 0.35) & (Z > 1.75) & (Z < 3.65)
    fin_port = is_fin_all & (Nx < -0.35) & (Z > 1.75) & (Z < 3.65)
    fin_u_range = (-11.765, -9.265)
    fin_v_range = (1.75, 3.60)

    w_stbd = rasterize_usaaf_string(
        "W", [-10.565], 2.82, 0.54, 0.46, 0.095,
        fin_u_range, fin_v_range, ppm=260, mirror_u=False,
    )
    w_port = rasterize_usaaf_string(
        "W", [-10.565], 2.82, 0.54, 0.46, 0.095,
        fin_u_range, fin_v_range, ppm=260, mirror_u=True,
    )
    fin_w_white = np.maximum(
        np.where(fin_stbd, sample_2d(w_stbd, Y, Z, fin_u_range, fin_v_range), 0.0),
        np.where(fin_port, sample_2d(w_port, Y, Z, fin_u_range, fin_v_range), 0.0),
    )

    ser_ys_stbd = [-10.995, -10.805, -10.615, -10.425, -10.235, -10.045]
    ser_ys_port = list(reversed(ser_ys_stbd))
    ser_stbd = rasterize_usaaf_string(
        "292847", ser_ys_stbd, 2.18, 0.21, 0.132, 0.032,
        fin_u_range, fin_v_range, ppm=260, mirror_u=False,
    )
    ser_port = rasterize_usaaf_string(
        "292847", ser_ys_port, 2.18, 0.21, 0.132, 0.032,
        fin_u_range, fin_v_range, ppm=260, mirror_u=True,
    )
    fin_serial_y = np.maximum(
        np.where(fin_stbd, sample_2d(ser_stbd, Y, Z, fin_u_range, fin_v_range), 0.0),
        np.where(fin_port, sample_2d(ser_port, Y, Z, fin_u_range, fin_v_range), 0.0),
    )
    del w_stbd, w_port, ser_stbd, ser_port

    # --- F. Upper Wing Non-Skid Walkways, Red NO STEP Stencils & Yellow Fuel Caps ---
    not_nac = np.abs(absX - NACELLE_X) > 0.76
    wing_walk_m = np.where(
        is_wing & (Nz > 0.45) & (absX > 1.28) & (absX < 2.10) & (c_frac > 0.26) & (c_frac < 0.72),
        smoothstep(1.28, 1.32, absX) * smoothstep(2.10, 2.06, absX)
        * smoothstep(0.26, 0.28, c_frac) * smoothstep(0.72, 0.70, c_frac),
        0.0,
    )
    # Red walkway border & trailing-edge flap/aileron NO STEP warning lines (clear of invasion stripes)
    not_stripe_x = (absX < 5.95) | (absX > 8.42)
    walk_red_line = np.where(
        is_wing_all & (Nz > 0.45) & (absX > 1.26) & (absX < 9.50) & not_stripe_x & (
            (np.abs(c_frac - 0.742) < 0.0075)
            | ((np.abs(absX - 2.12) < 0.022) & (c_frac > 0.25) & (c_frac < 0.74))
        ),
        0.88,
        0.0,
    )
    # Stenciled red "NO STEP" warning text inboard on both upper inner wings (non-mirrored on BOTH sides!)
    ns_text = "NO STEP"
    ns_u_r = (3.8, 5.8)
    ns_u_l = (-5.8, -3.8)
    ns_v = (-1.95, -0.95)
    ns_img_r = rasterize_usaaf_string(
        ns_text, [4.35 + i * 0.115 for i in range(len(ns_text))], -1.40,
        0.135, 0.084, 0.020, ns_u_r, ns_v, ppm=240, mirror_u=False,
    )
    ns_img_l = rasterize_usaaf_string(
        ns_text, [-5.04 + i * 0.115 for i in range(len(ns_text))], -1.40,
        0.135, 0.084, 0.020, ns_u_l, ns_v, ppm=240, mirror_u=False,
    )
    ns_red_r = np.where(is_wing_all & (Nz > 0.45) & (X > 3.9) & (X < 5.7), sample_2d(ns_img_r, X, Y, ns_u_r, ns_v), 0.0)
    ns_red_l = np.where(is_wing_all & (Nz > 0.45) & (X < -3.9) & (X > -5.7), sample_2d(ns_img_l, X, Y, ns_u_l, ns_v), 0.0)
    walk_red_line = np.maximum.reduce([walk_red_line, ns_red_r * 0.90, ns_red_l * 0.90])
    del ns_img_r, ns_img_l, ns_red_r, ns_red_l

    # Yellow fuel-filler cap rings (C-47 main & auxiliary wing tanks — 4 per wing!)
    cap_d = np.full((H, W), 1.0, dtype=np.float32)
    for fx, cf_cap in ((1.75, 0.28), (1.75, 0.48), (4.25, 0.28), (4.25, 0.46)):
        le_c, te_c = wing_le_te(np.array(fx, dtype=np.float32))
        y_cap = float(le_c - cf_cap * (le_c - te_c))
        cap_d = np.minimum(cap_d, np.hypot(absX - fx, Y - y_cap))
    fuel_ring = np.where(
        is_wing & (Nz > 0.45) & (cap_d < 0.082),
        smoothstep(0.082, 0.068, cap_d) * smoothstep(0.044, 0.054, cap_d),
        0.0,
    )

    # Composite markings onto albedo
    mark_grain = 0.94 + 0.10 * (n_mid[:, :, None] - 0.5) + 0.04 * (n_fine[:, :, None] - 0.5)
    blue_all = np.maximum.reduce([sb_blue_f, sb_blue_wu, sb_blue_wl])
    white_all = np.maximum.reduce([sb_white_f, sb_white_wu, sb_white_wl, codes_white, fin_w_white])
    yellow_all = np.maximum(fin_serial_y, nose_yellow)

    albedo = albedo * (1.0 - blue_all[:, :, None]) + (COL_INSIGNIA_BLUE[None, None, :] * mark_grain) * blue_all[:, :, None]
    albedo = albedo * (1.0 - white_all[:, :, None]) + (COL_INSIGNIA_WHITE[None, None, :] * mark_grain) * white_all[:, :, None]
    albedo = albedo * (1.0 - yellow_all[:, :, None]) + (COL_YELLOW[None, None, :] * mark_grain) * yellow_all[:, :, None]

    walk_col = albedo * 0.54 + COL_WALKWAY[None, None, :] * (0.42 + 0.14 * n_fine[:, :, None])
    albedo = albedo * (1.0 - wing_walk_m[:, :, None]) + walk_col * wing_walk_m[:, :, None]
    albedo = albedo * (1.0 - walk_red_line[:, :, None]) + COL_STENCIL_RED[None, None, :] * walk_red_line[:, :, None]
    albedo = albedo * (1.0 - fuel_ring[:, :, None]) + COL_STENCIL_YELLOW[None, None, :] * fuel_ring[:, :, None]

    marking_mask = np.clip(blue_all + white_all + yellow_all + walk_red_line + fuel_ring, 0.0, 1.0)
    del sb_blue_f, sb_white_f, sb_blue_wu, sb_white_wu, sb_blue_wl, sb_white_wl
    del codes_white, fin_w_white, fin_serial_y, nose_yellow, blue_all, white_all, yellow_all

    # =========================================================================
    # 5. 4K PHYSICAL RELIEF: FLUSH PANEL SEAMS, RIVETS, FABRIC RIBS, DZUS
    # =========================================================================
    print("[c47-skin] Synthesizing 4K panel seams, rivet rows, Dzus fasteners & fabric ribs...")
    height = np.zeros((H, W), dtype=np.float32)
    cavity = np.ones((H, W), dtype=np.float32)
    wear_edge_prox = np.zeros((H, W), dtype=np.float32)

    def add_groove(dist_m: np.ndarray, mask: np.ndarray, width_m: float, depth: float, cav: float, edge_wear: float = 0.0):
        g = np.where(mask, np.exp(-((dist_m / width_m) ** 2)), 0.0)
        height[:] -= g * depth
        cavity[:] *= 1.0 - g * cav
        if edge_wear > 0.0:
            ew = np.where(mask, np.exp(-((dist_m / (width_m * 4.0)) ** 2)) * edge_wear, 0.0)
            np.maximum(wear_edge_prox, ew, out=wear_edge_prox)

    # Fuselage circumferential frames & longitudinal stringer seams
    for fy in fuse_y_stops:
        ew = 0.42 if fy > 3.0 else 0.22
        add_groove(np.abs(Y - float(fy)), is_fuse, 0.0036, 0.48, 0.30, edge_wear=ew)
    for fz in fuse_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fuse & (Y > -11.9) & (Y < 6.2), 0.0034, 0.38, 0.24, edge_wear=0.22)

    # Port double paratroop/cargo door recessed panel seams + center split + forward baggage hatch
    for hy0, hy1, hz0, hz1, side_cond in (
        (-5.80, -4.30, -0.78, 0.86, (X < -0.42) & (Nx < -0.45)),    # Port double cargo door
        (2.80, 3.55, -0.68, -0.05, (X < -0.42) & (Nx < -0.45)),     # Forward port baggage door
        (4.10, 4.90, -0.58, 0.05, (X > 0.42) & (Nx > 0.45)),        # Forward stbd crew/radio hatch
    ):
        hd = np.minimum(
            np.minimum(np.abs(Y - hy0), np.abs(Y - hy1)) + np.where((Z >= hz0) & (Z <= hz1), 0.0, 1.0),
            np.minimum(np.abs(Z - hz0), np.abs(Z - hz1)) + np.where((Y >= hy0) & (Y <= hy1), 0.0, 1.0),
        )
        add_groove(hd, is_fuse & side_cond, 0.0044, 0.64, 0.42, edge_wear=0.65)
    # Cargo door vertical center split seam (Y = -5.05)
    add_groove(
        np.abs(Y - (-5.05)),
        in_cargo_door,
        0.0052, 0.68, 0.44, edge_wear=0.55,
    )

    # Wing main spars (22%, 50%, 75.5% chord) & iconic DC-3 bolted wing-splice seam at |X| = 3.80 m!
    for cf_s, dep in ((0.22, 0.50), (0.50, 0.42), (0.755, 0.56)):
        add_groove(np.abs(c_frac - cf_s) * chord, is_wing_all & (absX > 1.22) & (absX < 14.1), 0.0040, dep, 0.32, edge_wear=0.30)
    # Iconic Douglas outer-wing bolted attach angle seam at |X| = 3.80 m (heavy flange seam!)
    add_groove(np.abs(absX - 3.80), is_wing_all & (c_frac > 0.04) & (c_frac < 0.96), 0.0065, 0.62, 0.42, edge_wear=0.58)
    for wx in wing_x_stops:
        add_groove(np.abs(absX - float(wx)), is_wing_all & (c_frac > 0.05) & (c_frac < 0.96), 0.0036, 0.40, 0.25, edge_wear=0.24)

    # Under-wing fuel-tank & control inspection access plates
    for ax0, ax1 in ((1.45, 2.15), (4.05, 5.15), (8.60, 9.55)):
        wd = np.minimum(
            np.minimum(np.abs(absX - ax0), np.abs(absX - ax1)) + np.where((c_frac >= 0.28) & (c_frac <= 0.54), 0.0, 1.0),
            np.minimum(np.abs(c_frac - 0.28) * chord, np.abs(c_frac - 0.54) * chord)
            + np.where((absX >= ax0) & (absX <= ax1), 0.0, 1.0),
        )
        add_groove(wd, is_wing & (Nz < -0.45), 0.0038, 0.48, 0.34, edge_wear=0.42)

    # Twin Wasp R-1830-92 radial cowling seams & quick-release Dzus cowl fasteners
    for ny_st in nac_y_stops:
        ew = 0.78 if ny_st < 1.25 else 0.28
        add_groove(np.abs(nac_dy - float(ny_st)), is_nacelle, 0.0038, 0.56, 0.38, edge_wear=ew)
    for n_ang in (-2.2, -1.1, 0.0, 1.1, 2.2):
        ang_d = np.abs(((nac_ang - n_ang + math.pi) % math.tau) - math.pi) * 0.72
        add_groove(ang_d, is_nacelle & (nac_dy > 0.16) & (nac_dy < 2.6), 0.0035, 0.42, 0.28, edge_wear=0.34)

    dzus_ang_mod = np.abs(((nac_ang * 0.72 + 0.058) % 0.116) - 0.058)
    dzus_d = np.minimum(
        np.hypot(np.abs(nac_dy - 0.38), dzus_ang_mod),
        np.hypot(np.abs(nac_dy - 1.02), dzus_ang_mod),
    )
    dzus_ring = np.where(is_nacelle & (nac_dy < 1.35), np.exp(-((dzus_d - 0.009) / 0.0030) ** 2), 0.0)
    dzus_ctr = np.where(is_nacelle & (nac_dy < 1.35), 1.0 - smoothstep(0.0055, 0.0095, dzus_d), 0.0)
    height[:] -= dzus_ring * 0.44
    height[:] += dzus_ctr * 0.15
    cavity[:] *= 1.0 - dzus_ring * 0.34

    # Tailplane, fin & rudder panel seams + rudder trim tab outline
    for tx in (1.2, 2.2, 3.2, 3.9):
        add_groove(np.abs(absX - tx), is_tailplane | is_elevator, 0.0034, 0.38, 0.24)
    add_groove(np.abs(tc_frac - 0.34) * t_chord, is_tailplane, 0.0034, 0.40, 0.26)
    for fz in fin_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fin_all, 0.0034, 0.38, 0.24)
    add_groove(np.abs(fc_frac - 0.38) * f_chord, is_fin, 0.0034, 0.40, 0.26)
    rt_d = np.minimum(
        np.minimum(np.abs(Z - 1.55), np.abs(Z - 2.95)) + np.where(Y < -11.65, 0.0, 1.0),
        np.abs(Y - (-11.78)) + np.where((Z >= 1.55) & (Z <= 2.95), 0.0, 1.0),
    )
    add_groove(rt_d, is_rudder, 0.0035, 0.46, 0.32)

    # Subtle inflatable neoprene de-icer boot tube ribs on leading edges!
    boot_rib = np.where(
        deicer_m > 0.5,
        np.cos(np.where(is_fin, fc_frac, np.where(is_tailplane, tc_frac, c_frac)) * 180.0) * 0.045,
        0.0,
    )
    height[:] += boot_rib

    # Authentic doped-fabric rib-stitching scallops on ailerons, elevators & rudder!
    rib_wing = np.cos(absX * 26.0) * 0.088
    rib_tail = np.cos(absX * 28.0) * 0.082
    rib_rudd = np.cos(Z * 28.0) * 0.082
    height[:] += np.where(is_aileron, rib_wing, 0.0)
    height[:] += np.where(is_elevator, rib_tail, 0.0)
    height[:] += np.where(is_rudder, rib_rudd, 0.0)

    # Raised/flush DC-3/C-47 rivet rows bordering fuselage stringers, wing spars & cowl rings
    riv_y = np.abs(((Y + 0.040) % 0.080) - 0.040)
    riv_x = np.abs(((absX + 0.044) % 0.088) - 0.044)

    riv_fuse_d = np.full((H, W), 1.0, dtype=np.float32)
    for rz in fuse_z_stops:
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Z - float(rz)) - 0.020, riv_y))
    riv_fuse = np.where(is_fuse, 1.0 - smoothstep(0.0040, 0.0076, riv_fuse_d), 0.0)

    riv_wing_d = np.minimum(
        np.hypot(np.abs((c_frac - 0.22) * chord) - 0.022, riv_x),
        np.hypot(np.abs((c_frac - 0.755) * chord) - 0.022, riv_x),
    )
    riv_wing = np.where(is_wing, 1.0 - smoothstep(0.0040, 0.0076, riv_wing_d), 0.0)

    riv_nac_d = np.minimum(
        np.hypot(np.abs(nac_dy - 1.02) - 0.020, np.abs(((nac_ang * 0.72 + 0.036) % 0.072) - 0.036)),
        np.hypot(np.abs(nac_dy - 1.68) - 0.020, np.abs(((nac_ang * 0.72 + 0.036) % 0.072) - 0.036)),
    )
    riv_nac = np.where(is_nacelle, 1.0 - smoothstep(0.0040, 0.0076, riv_nac_d), 0.0)

    riv_all = np.maximum.reduce([riv_fuse, riv_wing, riv_nac])
    # Douglas C-47 used distinctive raised brazier-head rivets across the Alclad skin!
    riv_sign = np.where(is_fuse, +0.16, -0.14).astype(np.float32)
    height[:] += riv_all * riv_sign
    cavity[:] *= 1.0 - riv_all * 0.10

    # Stressed-skin oil-canning across the large Alclad fuselage & wing bays
    oil_can = (
        np.sin(Y * 5.4 + n_broad * 3.0) * np.sin((absX + Z) * 6.2 + n_mid * 2.4) * 0.052
        + (n_mid - 0.5) * 0.036
        + (n_micro - 0.5) * 0.016
    )
    height[:] += np.where(is_fabric | (deicer_m > 0.5), oil_can * 0.26, oil_can)

    # Tangent-space normal map (OpenGL +Y)
    h_img = Image.fromarray(np.uint8(np.clip((height * 0.28 + 0.5) * 255.0, 0, 255)))
    h_smooth = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.65)), dtype=np.float32) / 255.0
    dy, dx = np.gradient(h_smooth)
    strength = 3.25
    nx = -dx * strength
    ny = +dy * strength
    nz = np.ones_like(nx)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    normal_rgb = np.stack([nx * inv_len, ny * inv_len, nz * inv_len], axis=-1)
    normal_u8 = np.uint8(np.clip((normal_rgb * 0.5 + 0.5) * 255.0, 0, 255))
    del h_img, h_smooth, dx, dy, nx, ny, nz, inv_len, normal_rgb, height

    # =========================================================================
    # 6. PHYSICALLY BASED PBR ORM + TWIN WASP EXHAUST SOOT & OIL STREAKS
    # =========================================================================
    print("[c47-skin] Computing OD 41 / NG 43 / D-Day Stripe PBR ORM & Twin Wasp exhaust/oil plumes...")

    od_rough = (
        0.64
        + 0.065 * (panel_hash2 - 0.5)
        + 0.060 * (n_broad - 0.5)
        + 0.035 * (n_mid - 0.5)
        + 0.025 * (n_stream - 0.5)
    ).astype(np.float32)
    ng_rough = (
        0.73
        + 0.055 * (panel_hash2 - 0.5)
        + 0.050 * (n_broad - 0.5)
        + 0.030 * (n_mid - 0.5)
    ).astype(np.float32)

    roughness = ng_rough * (1.0 - od_w) + od_rough * od_w
    # Authentic D-Day invasion-stripe gloss disparity: chalky distemper white (~0.80) vs satin-flat black (~0.59)!
    roughness = roughness * (1.0 - stripe_white) + (0.80 + 0.06 * (n_brush - 0.5)) * stripe_white
    roughness = roughness * (1.0 - stripe_black) + (0.59 + 0.05 * (n_brush - 0.5)) * stripe_black
    roughness = np.where(is_fabric, np.maximum(roughness, 0.75 + 0.05 * n_mid), roughness)
    roughness = roughness * (1.0 - deicer_m) + (0.52 + 0.05 * n_mid) * deicer_m
    roughness = roughness * (1.0 - wing_walk_m) + (0.91 + 0.04 * n_fine) * wing_walk_m
    roughness = roughness * (1.0 - marking_mask) + (0.67 + 0.05 * (n_broad - 0.5)) * marking_mask

    metallic = (0.045 * od_w + 0.030 * (1.0 - od_w)) * (1.0 - np.maximum(marking_mask, stripe_any))
    metallic += 0.015 * np.maximum(marking_mask, stripe_any)
    metallic = np.where(deicer_m > 0.3, 0.02, metallic)

    # --- A. Pratt & Whitney R-1830-92 Twin Wasp Exhaust Soot Plumes ---
    # Heavy charcoal soot, warm burnt-carbon halo & pale 100-octane leaded core streaming
    # aft from the lower-outboard collector exhaust outlets & cowl-flap rings along both
    # nacelles and across upper & lower wings!
    y_exit_col = NACELLE_FRONT_Y - 1.48  # +1.44 m (collector outlet behind cowl flaps)
    d_aft_col = np.clip(y_exit_col - Y, 0.0, 5.2)
    dx_out = absX - (NACELLE_X + 0.72)   # outboard collector exhaust center (~3.54 m)
    dx_ctr = absX - NACELLE_X
    turb = 0.74 + 0.42 * n_stream + 0.20 * (n_fine - 0.5)

    # Lower-outboard collector stack primary blast along nacelle flank & lower/upper wing
    sig_col = 0.34 + 0.25 * (d_aft_col / 4.4)
    trail_col = smoothstep(0.0, 0.22, d_aft_col) * (1.0 - smoothstep(1.90, 5.10, d_aft_col))
    plume_col = (is_nacelle | is_wing_all) & (Y < y_exit_col + 0.25) & (Y > y_exit_col - 5.20)
    soot_core = np.where(plume_col, np.exp(-((dx_out / sig_col) ** 2)) * trail_col * turb * 0.74, 0.0)
    soot_halo = np.where(plume_col, np.exp(-((dx_out / (sig_col * 2.05)) ** 2)) * trail_col * (0.68 + 0.32 * n_broad) * 0.50, 0.0)
    soot_lead = np.where(
        plume_col,
        np.exp(-((dx_out / (sig_col * 0.52)) ** 2))
        * smoothstep(0.0, 0.20, d_aft_col) * (1.0 - smoothstep(1.30, 3.20, d_aft_col)) * 0.36,
        0.0,
    )

    # Secondary upper-wing cowl-flap wash behind nacelle shoulders
    y_exit_up = NACELLE_FRONT_Y - 1.12
    d_aft_up = np.clip(y_exit_up - Y, 0.0, 4.8)
    sig_up = 0.44 + 0.26 * (d_aft_up / 4.4)
    trail_up = smoothstep(0.0, 0.32, d_aft_up) * (1.0 - smoothstep(2.10, 4.70, d_aft_up))
    plume_up = (is_nacelle | is_wing_all) & (Nz > -0.10) & (Y < y_exit_up + 0.20) & (Y > y_exit_up - 4.80)
    lobe_u = np.maximum(
        np.exp(-(((dx_ctr + 0.48) / (sig_up * 0.88)) ** 2)),
        np.exp(-(((dx_ctr - 0.48) / (sig_up * 0.88)) ** 2)),
    )
    soot_core = np.maximum(soot_core, np.where(plume_up, lobe_u * trail_up * turb * 0.48, 0.0))
    soot_halo = np.maximum(soot_halo, np.where(plume_up, np.exp(-((dx_ctr / (sig_up * 1.95)) ** 2)) * trail_up * 0.36, 0.0))

    soot_core = np.clip(soot_core, 0.0, 0.78)
    albedo = albedo * (1.0 - soot_halo[:, :, None]) + COL_SOOT_BROWN[None, None, :] * soot_halo[:, :, None]
    albedo = albedo * (1.0 - soot_core[:, :, None]) + COL_SOOT_DARK[None, None, :] * soot_core[:, :, None]
    albedo = albedo * (1.0 - soot_lead[:, :, None]) + COL_SOOT_LEAD[None, None, :] * soot_lead[:, :, None]

    roughness = roughness * (1.0 - soot_core) + np.maximum(roughness, 0.86 + 0.08 * soot_core) * soot_core
    metallic *= 1.0 - 0.82 * soot_core

    # --- B. Twin Wasp Radial Oil & Hydraulic Seepage Streaks ---
    oil_streaks = smoothstep(0.47, 0.74, 0.58 * n_stream + 0.42 * n_stream_fine)
    oil_nac = np.where(is_nacelle & (nac_dy > 0.95) & (nac_dy < 3.0), oil_streaks * np.where(Nz < -0.10, 0.62, 0.30), 0.0)
    oil_wing_aft = np.where(
        is_wing_all & (np.abs(dx_ctr) < 1.05) & (Y < NACELLE_FRONT_Y - 1.25),
        oil_streaks * np.where(Nz < -0.20, 0.48, 0.24),
        0.0,
    )
    oil_belly = np.where((is_fuse | is_fairing) & (Nz < -0.45) & (Y > -4.2) & (Y < 2.2), oil_streaks * 0.28, 0.0)
    oil_w = np.maximum.reduce([oil_nac, oil_wing_aft, oil_belly])
    albedo = albedo * (1.0 - oil_w[:, :, None]) + COL_OIL[None, None, :] * oil_w[:, :, None]
    roughness = roughness * (1.0 - oil_w) + 0.24 * oil_w

    # --- C. Wing-Walk Boot Scuffing & Subtle Alclad 24S-T Paint Micro-Chipping ---
    walk_scuff = np.where(
        wing_walk_m > 0.25,
        np.clip((0.40 + 0.60 * n_mid) * 0.30, 0.0, 0.36),
        0.0,
    )
    albedo = albedo * (1.0 - walk_scuff[:, :, None]) + COL_DIRT[None, None, :] * walk_scuff[:, :, None]
    roughness = np.clip(roughness + 0.08 * walk_scuff, 0.22, 0.96)

    chip_grain = 0.38 * n_fine + 0.62 * n_micro
    chip_cluster = smoothstep(0.48, 0.78, 0.65 * n_mid + 0.35 * n_broad)
    paint_chips = np.where(
        (deicer_m < 0.2) & (
            (wear_edge_prox > 0.14)
            | (is_nacelle & (nac_dy < 0.44))
            | (wing_walk_m > 0.30)
        ),
        smoothstep(0.66, 0.79, chip_grain + 0.06 * wear_edge_prox) * chip_cluster * 0.50,
        0.0,
    )
    albedo = albedo * (1.0 - paint_chips[:, :, None]) + COL_ALCLAD_CHIP[None, None, :] * paint_chips[:, :, None]
    metallic = np.clip(metallic + 0.80 * paint_chips, 0.0, 0.86)
    roughness = roughness * (1.0 - paint_chips) + 0.28 * paint_chips

    # --- D. Panel-Line Cavity & Cycles AO Darkening ---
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
    print("[c47-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "c47_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "c47_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "c47_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "c47_camo_ao.png", optimize=True)

    upper_wing = is_wing & (Nz > 0.5) & valid
    lower_wing = is_wing & (Nz < -0.5) & valid
    print(
        f"  [stats] upper-wing rough: {roughness[upper_wing].mean():.3f} "
        f"(metallic {metallic[upper_wing].mean():.3f}), "
        f"lower-wing rough: {roughness[lower_wing].mean():.3f}, "
        f"soot max: {soot_core.max():.2f}"
    )
    for fn in (
        "c47_paint_albedo.png",
        "c47_camo_normal.png",
        "c47_camo_orm.png",
        "c47_camo_ao.png",
    ):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_c47_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
