"""4K photoreal PBR surface & paint synthesizer for the Junkers Ju 88 A-4 Schnellbomber.

100% original procedural textures (Protected ADR-0015; zero external image inputs;
zero swastikas per repository rule).

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`ju88_camo_ao.png`) baked by `build_ju88.py` and writes:

    <texture_dir>/ju88_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/ju88_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/ju88_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/ju88_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity (matching art/aircraft/ju88-a4/scheme.json):
    Junkers Ju 88 A-4 Schnellbomber, I./KG 54 "Totenkopf", 1. Staffel, coded B3+AH,
    Western Front / Normandy, June 1944.
    - RLM 70 Schwarzgrün / RLM 71 Dunkelgrün sharp-edged splinter upper camouflage
      over RLM 65 Hellblau undersides, lower fuselage flanks, Bola belly & lower nacelles
    - RLM 02 Grau inner main-gear bay doors
    - Crisp analytical Balkenkreuz on upper/lower wings & rear fuselage flanks
    - Crisp pure-vector non-mirrored 'B3+AH' Luftwaffe Verbandskennzeichen readable
      left-to-right on BOTH flanks (unit 'B3' black, individual 'A' 1. Staffel white
      with black outline, Staffel 'H' black) + subtle non-mirrored Werknummer '140528'
      on upper vertical fin (ZERO tail swastika per repo Luftwaffe rule)
    - Stressed-skin Junkers aluminum panel seams, flush rivet rows, Jumo 211 cowling
      hinges & Dzus fasteners, subtle oil-canning relief, doped-fabric rib stitching
      on ailerons, elevators & rudder
    - Wing-root non-skid walkways, red Luftwaffe "NICHT BETRETEN" stencils & dashed
      boundary lines, yellow B4/87 fuel-filler triangle stencils
    - Heavy twin Junkers Jumo 211J-1 exhaust soot plumes & glossy oil/glycol coolant
      seepage streaks trailing aft over nacelles, wings, flaps & Bola gondola.

Usage:
    python3 tools/blender/build_ju88_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated 1941-44 Luftwaffe Schnellbomber RLM 70/71/65 colours (sRGB 0..1)
# ---------------------------------------------------------------------------

COL_RLM70 = np.array([50, 60, 48], dtype=np.float32) / 255.0             # RLM 70 Schwarzgrün
COL_RLM70_FADE = np.array([62, 72, 59], dtype=np.float32) / 255.0        # Sun-weathered upper RLM 70
COL_RLM71 = np.array([75, 85, 62], dtype=np.float32) / 255.0             # RLM 71 Dunkelgrün
COL_RLM71_FADE = np.array([89, 98, 75], dtype=np.float32) / 255.0        # Sun-weathered upper RLM 71
COL_RLM65 = np.array([140, 166, 182], dtype=np.float32) / 255.0          # RLM 65 Hellblau
COL_RLM65_SHADE = np.array([124, 150, 166], dtype=np.float32) / 255.0    # Slightly weathered belly RLM 65
COL_RLM02 = np.array([118, 122, 108], dtype=np.float32) / 255.0          # RLM 02 Grau inner bay doors
COL_WHITE = np.array([232, 232, 224], dtype=np.float32) / 255.0          # Aged Balkenkreuz / 1. Staffel white
COL_BLACK = np.array([19, 20, 21], dtype=np.float32) / 255.0             # Matte black cross & code core
COL_WALKWAY = np.array([34, 36, 36], dtype=np.float32) / 255.0           # Gritty wing-root walkway
COL_STENCIL_RED = np.array([168, 38, 32], dtype=np.float32) / 255.0      # Luftwaffe "NICHT BETRETEN" red
COL_STENCIL_YELLOW = np.array([222, 180, 42], dtype=np.float32) / 255.0  # Fuel triangle yellow
COL_ALCLAD_CHIP = np.array([172, 178, 184], dtype=np.float32) / 255.0    # Exposed dull Duralumin chip
COL_SOOT_DARK = np.array([15, 14, 13], dtype=np.float32) / 255.0         # Jumo 211 charcoal exhaust soot
COL_SOOT_BROWN = np.array([50, 39, 28], dtype=np.float32) / 255.0        # Warm burnt-carbon exhaust halo
COL_SOOT_LEAD = np.array([94, 88, 76], dtype=np.float32) / 255.0         # Leaded-fuel pale exhaust core
COL_OIL = np.array([18, 16, 12], dtype=np.float32) / 255.0               # Jumo 211 oil & glycol seepage
COL_DIRT = np.array([80, 74, 60], dtype=np.float32) / 255.0              # Wing-walk & undercarriage dust

# Exact Ju 88 A-4 geometry references matching tools/blender/build_ju88.py
NOSE_Y = 4.00
NACELLE_X = 2.72
RADIATOR_S = 1.02
NACELLE_FRONT_Y = NOSE_Y - RADIATOR_S  # +2.98 m
NACELLE_Z = 0.855

_WING_X = np.array(
    [0.75, 1.50, 2.72, 3.60, 5.00, 6.60, 8.00, 9.55, 9.85, 10.05],
    dtype=np.float32,
)
_WING_LE_Y = np.array(
    [1.260, 1.218, 1.149, 1.100, 0.851, 0.566, 0.316, 0.040, -0.180, -0.580],
    dtype=np.float32,
)
_WING_TE_Y = np.array(
    [-2.270, -2.246, -2.208, -2.180, -2.001, -1.797, -1.618, -1.420, -1.080, -0.580],
    dtype=np.float32,
)

_TAIL_X = np.array([0.42, 1.00, 1.80, 2.60, 3.40, 3.72], dtype=np.float32)
_TAIL_LE_Y = np.array([-7.162, -7.274, -7.429, -7.585, -7.740, -8.220], dtype=np.float32)
_TAIL_TE_Y = np.array([-9.025, -8.978, -8.912, -8.846, -8.780, -8.220], dtype=np.float32)

_FIN_Z = np.array([0.65, 1.24, 1.80, 2.40, 2.58, 2.93, 3.22], dtype=np.float32)
_FIN_LE_Y = np.array([-9.09, -7.85, -8.21, -8.59, -8.71, -8.93, -9.45], dtype=np.float32)
_FIN_TE_Y = np.array([-9.86, -10.36, -10.36, -10.31, -10.25, -10.12, -9.45], dtype=np.float32)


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


def rasterize_scheme_mask(
    shapes: list[dict],
    color_key: str,
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 120,
    blur_px: float = 1.0,
) -> np.ndarray:
    """Rasterize straight-edged splinter polygons from scheme.json into a crisp float32 mask."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = max(16, int(round((u1 - u0) * ppm)))
    H = max(16, int(round((v1 - v0) * ppm)))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)
    for sh in shapes:
        if sh.get("color") != color_key:
            continue
        pts = [
            ((pu - u0) / (u1 - u0) * (W - 1), (v1 - pv) / (v1 - v0) * (H - 1))
            for pu, pv in sh["points"]
        ]
        if len(pts) >= 3:
            draw.polygon(pts, fill=255)
    if blur_px > 0.0:
        img = img.filter(ImageFilter.GaussianBlur(blur_px))
    return np.asarray(img, dtype=np.float32) / 255.0


# ---------------------------------------------------------------------------
# Pure-Vector Luftwaffe Wartime Block Characters (B, 3, A, H, 1, 4, 0, 5, 2, 8,
# N, I, C, T, E, R) & Analytical Anti-Aliased Balkenkreuz
# ---------------------------------------------------------------------------


def draw_luftwaffe_glyph(
    draw: ImageDraw.ImageDraw, ch: str, x0: float, y0: float, w: float, h: float, stroke: float, fill: int = 255
) -> None:
    """Draw a crisp WW2 Luftwaffe DIN/Verbandskennzeichen angular block character."""
    s = stroke
    x1 = x0 + w
    y1 = y0 + h
    xm = 0.5 * (x0 + x1)
    ym = 0.5 * (y0 + y1)
    c = s * 0.85

    def rect(ax, ay, bx, by):
        draw.rectangle([ax, ay, bx, by], fill=fill)

    def poly(pts):
        draw.polygon(pts, fill=fill)

    if ch == "B":
        rect(x0, y0, x0 + s, y1)
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.45),
            (x1 - c * 0.55, ym), (x1, ym + c * 0.45), (x1, y1 - c), (x1 - c, y1), (x0, y1),
        ])
        draw.polygon([
            (x0 + s, y0 + s), (x1 - s - c * 0.35, y0 + s), (x1 - s, y0 + s + c * 0.35),
            (x1 - s, ym - s * 0.45 - c * 0.25), (x1 - s - c * 0.35, ym - s * 0.45), (x0 + s, ym - s * 0.45),
        ], fill=0)
        draw.polygon([
            (x0 + s, ym + s * 0.45), (x1 - s - c * 0.35, ym + s * 0.45), (x1 - s, ym + s * 0.45 + c * 0.25),
            (x1 - s, y1 - s - c * 0.35), (x1 - s - c * 0.35, y1 - s), (x0 + s, y1 - s),
        ], fill=0)
    elif ch == "A":
        poly([
            (xm - s * 0.65, y0), (xm + s * 0.65, y0),
            (x1, y1), (x1 - s * 1.15, y1),
            (xm, y0 + s * 1.30),
            (x0 + s * 1.15, y1), (x0, y1),
        ])
        rect(x0 + w * 0.16, y0 + h * 0.62, x1 - w * 0.16, y0 + h * 0.62 + s)
    elif ch == "H":
        rect(x0, y0, x0 + s, y1)
        rect(x1 - s, y0, x1, y1)
        rect(x0, ym - s * 0.5, x1, ym + s * 0.5)
    elif ch == "3":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.45),
            (x1 - c * 0.55, ym), (x1, ym + c * 0.45), (x1, y1 - c), (x1 - c, y1),
            (x0 + c, y1), (x0, y1 - c), (x0, y1 - h * 0.24), (x0 + s, y1 - h * 0.24),
            (x0 + s, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.45),
            (x0 + w * 0.30, ym + s * 0.45), (x0 + w * 0.30, ym - s * 0.45),
            (x1 - s, ym - s * 0.45), (x1 - s, y0 + s), (x0 + s, y0 + s),
            (x0 + s, y0 + h * 0.24), (x0, y0 + h * 0.24), (x0, y0 + c),
        ])
    elif ch == "0":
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
    elif ch == "1":
        stem_x0 = x0 + w * 0.42
        stem_x1 = stem_x0 + s * 1.05
        rect(stem_x0, y0, stem_x1, y1)
        poly([
            (stem_x0, y0),
            (stem_x0 + s * 0.25, y0),
            (stem_x0 + s * 0.25, y0 + s * 0.95),
            (x0 + w * 0.14, y0 + h * 0.24 + s * 0.65),
            (x0 + w * 0.10, y0 + h * 0.24),
        ])
    elif ch == "2":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.2),
            (x0 + s * 1.1, y1 - s), (x1, y1 - s), (x1, y1), (x0, y1),
            (x0, y1 - s * 1.05), (x1 - s, ym - s * 0.2), (x1 - s, y0 + s),
            (x0 + s, y0 + s), (x0 + s, y0 + h * 0.26), (x0, y0 + h * 0.26), (x0, y0 + c),
        ])
    elif ch == "4":
        rect(x1 - s * 1.15, y0, x1 - s * 0.15, y1)
        rect(x0, y0 + h * 0.58, x1, y0 + h * 0.58 + s)
        poly([
            (x1 - s * 1.15, y0), (x1 - s * 0.15, y0),
            (x0 + s, y0 + h * 0.58 + s), (x0, y0 + h * 0.58 + s),
        ])
    elif ch == "5":
        poly([
            (x0, y0), (x1, y0), (x1, y0 + s), (x0 + s, y0 + s),
            (x0 + s, ym - s * 0.50), (x1 - c, ym - s * 0.50), (x1, ym - s * 0.50 + c),
            (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c),
            (x0, y1 - h * 0.24), (x0 + s, y1 - h * 0.24), (x0 + s, y1 - s),
            (x1 - s, y1 - s), (x1 - s, ym + s * 0.44), (x0, ym + s * 0.44),
        ])
    elif ch == "8":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.45),
            (x1 - c * 0.55, ym), (x1, ym + c * 0.45), (x1, y1 - c), (x1 - c, y1),
            (x0 + c, y1), (x0, y1 - c), (x0, ym + c * 0.45), (x0 + c * 0.55, ym),
            (x0, ym - c * 0.45), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.45], fill=0)
        draw.rectangle([x0 + s, ym + s * 0.45, x1 - s, y1 - s], fill=0)
    elif ch == "N":
        rect(x0, y0, x0 + s, y1)
        rect(x1 - s, y0, x1, y1)
        poly([(x0, y0), (x0 + s * 1.05, y0), (x1, y1), (x1 - s * 1.05, y1)])
    elif ch == "I":
        rect(xm - s * 0.5, y0, xm + s * 0.5, y1)
    elif ch == "C":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y0 + h * 0.28),
            (x1 - s, y0 + h * 0.28), (x1 - s, y0 + s), (x0 + s, y0 + s),
            (x0 + s, y1 - s), (x1 - s, y1 - s), (x1 - s, y1 - h * 0.28),
            (x1, y1 - h * 0.28), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1),
            (x0, y1 - c), (x0, y0 + c),
        ])
    elif ch == "T":
        rect(x0, y0, x1, y0 + s)
        rect(xm - s * 0.5, y0, xm + s * 0.5, y1)
    elif ch == "E":
        rect(x0, y0, x0 + s, y1)
        rect(x0, y0, x1, y0 + s)
        rect(x0, ym - s * 0.45, x1 - w * 0.14, ym + s * 0.45)
        rect(x0, y1 - s, x1, y1)
    elif ch == "R":
        rect(x0, y0, x0 + s, y1)
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c),
            (x1, ym + s * 0.25 - c), (x1 - c, ym + s * 0.25), (x0, ym + s * 0.25),
        ])
        draw.polygon([
            (x0 + s, y0 + s), (x1 - s - c * 0.40, y0 + s),
            (x1 - s, y0 + s + c * 0.40), (x1 - s, ym - s * 0.48 - c * 0.25),
            (x1 - s - c * 0.40, ym - s * 0.48), (x0 + s, ym - s * 0.48),
        ], fill=0)
        poly([
            (x0 + w * 0.46, ym + s * 0.05),
            (x0 + w * 0.46 + s * 1.08, ym + s * 0.05),
            (x1, y1),
            (x1 - s * 1.10, y1),
        ])


def rasterize_luftwaffe_string(
    text: str,
    u_centers_m: list[float],
    v_center_m: float,
    height_m: float,
    width_m: float,
    stroke_m: float,
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 260,
    mirror_u: bool = False,
    outline_m: float = 0.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Rasterize crisp Luftwaffe characters into (core_mask, outline_mask) in [0, 1]."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)

    gw = int(round(width_m * ppm))
    gh = int(round(height_m * ppm))
    gs = max(2, int(round(stroke_m * ppm)))
    pad = max(12, int(round(outline_m * ppm * 2.5)) + 6)
    for ch, uc in zip(text, u_centers_m):
        if ch == " ":
            continue
        glyph = Image.new("L", (gw + 2 * pad, gh + 2 * pad), 0)
        gd = ImageDraw.Draw(glyph)
        draw_luftwaffe_glyph(gd, ch, pad, pad, gw, gh, gs, fill=255)
        if mirror_u:
            glyph = glyph.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        px = int(round((uc - u0) * ppm - (gw + 2 * pad) * 0.5))
        py = int(round((v1 - v_center_m) * ppm - (gh + 2 * pad) * 0.5))
        img.paste(glyph, (px, py), glyph)

    if outline_m > 0.0:
        dil_r = max(3, int(round(outline_m * ppm)) * 2 + 1)
        out_img = img.filter(ImageFilter.MaxFilter(dil_r)).filter(ImageFilter.GaussianBlur(0.85))
        outline = np.asarray(out_img, dtype=np.float32) / 255.0
    else:
        outline = np.zeros((H, W), dtype=np.float32)

    core_img = img.filter(ImageFilter.GaussianBlur(0.65))
    core = np.asarray(core_img, dtype=np.float32) / 255.0
    return core, outline


def balkenkreuz_masks(
    du: np.ndarray,
    dv: np.ndarray,
    outer_half: float,
    white_arm_half: float,
    inner_half: float,
    black_arm_half: float,
    aa: float = 0.005,
) -> tuple[np.ndarray, np.ndarray]:
    """Analytical anti-aliased Luftwaffe Balkenkreuz (white outer + black inner cross)."""
    au = np.abs(du)
    av = np.abs(dv)
    w_h = smoothstep(outer_half + aa, outer_half - aa, au) * smoothstep(white_arm_half + aa, white_arm_half - aa, av)
    w_v = smoothstep(outer_half + aa, outer_half - aa, av) * smoothstep(white_arm_half + aa, white_arm_half - aa, au)
    white_m = np.maximum(w_h, w_v)

    b_h = smoothstep(inner_half + aa, inner_half - aa, au) * smoothstep(black_arm_half + aa, black_arm_half - aa, av)
    b_v = smoothstep(inner_half + aa, inner_half - aa, av) * smoothstep(black_arm_half + aa, black_arm_half - aa, au)
    black_m = np.maximum(b_h, b_v)
    return white_m, black_m


# ---------------------------------------------------------------------------
# Main 4K Photoreal Luftwaffe I./KG 54 Ju 88 A-4 (B3+AH) Pipeline
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, texture_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)
    repo_root = Path(__file__).resolve().parents[2]
    scheme_path = repo_root / "art/aircraft/ju88-a4/scheme.json"
    with scheme_path.open("r", encoding="utf-8") as fh:
        scheme = json.load(fh)

    print("[ju88-skin] Loading 4K geometry buffers & 2K Cycles AO...")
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
    Nz = nrm[..., 2]
    del pos, nrm

    ao_path = cache / "ao_raw.png"
    if not ao_path.exists():
        ao_path = out / "ju88_camo_ao.png"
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
    print("[ju88-skin] Generating deterministic 3D paint grain & airflow noise...")
    n_broad = value_noise_3d(X, Y, Z, 0.85, 8804)
    n_mid = value_noise_3d(X, Y, Z, 3.8, 5401)
    n_fine = value_noise_3d(X, Y, Z, 15.0, 2110)
    n_micro = value_noise_3d(X, Y, Z, 48.0, 1405)
    n_stream = value_noise_3d(X * 2.4, Y * 0.22, Z * 2.4, 2.2, 8811)
    n_stream_fine = value_noise_3d(X * 5.4, Y * 0.48, Z * 5.4, 4.6, 8812)

    # Part tag map matching build_ju88.py:
    # 0 = Fuselage & Bola gondola
    # 1 = Fixed Wing
    # 2 = Jumo 211J Nacelles, Annular Cowl Lips, Supercharger Scoops & Oil Coolers
    # 3 = Horizontal Tailplane
    # 4 = Vertical Fin
    # 5 = Control Surfaces (Ailerons, Flaps, Elevators, Rudder)
    # 6 = Gear Bay Doors & Wing-Root Fairings
    is_fuse = (tag == 0)
    is_wing = (tag == 1)
    is_nacelle = (tag == 2)
    is_tailplane = (tag == 3)
    is_fin = (tag == 4)
    is_ctrl = (tag == 5)
    is_bay_door = (tag == 6)

    is_wing_ctrl = is_ctrl & (Y > -4.5)
    is_aileron = is_wing_ctrl & (absX > 5.55)
    is_flap = is_wing_ctrl & (absX <= 5.55)
    is_rudder = is_ctrl & (Y <= -4.5) & (absX < 0.35)
    is_elevator = is_ctrl & (Y <= -4.5) & (~is_rudder)
    is_fin_all = is_fin | is_rudder
    is_wing_all = is_wing | is_wing_ctrl
    is_fabric = is_aileron | is_elevator | is_rudder

    le_y, te_y = wing_le_te(absX)
    chord = np.maximum(le_y - te_y, 0.25)
    c_frac = np.clip((le_y - Y) / chord, 0.0, 1.0)

    tle_y, tte_y = tail_le_te(absX)
    t_chord = np.maximum(tle_y - tte_y, 0.22)
    tc_frac = np.clip((tle_y - Y) / t_chord, 0.0, 1.0)

    fle_y, fte_y = fin_le_te(Z)
    f_chord = np.maximum(fle_y - fte_y, 0.20)
    fc_frac = np.clip((fle_y - Y) / f_chord, 0.0, 1.0)

    nac_dx = absX - NACELLE_X
    nac_dz = Z - NACELLE_Z
    nac_dy = NACELLE_FRONT_Y - Y  # positive moving aft from radiator lip
    nac_ang = np.arctan2(nac_dz, nac_dx)

    # =========================================================================
    # 2. LUFTWAFFE RLM 70/71 SHARP-EDGED SPLINTER OVER RLM 65 HELLBLAU
    # =========================================================================
    print("[ju88-skin] Synthesizing RLM 70/71 splinter upper camo over RLM 65 Hellblau...")

    # Junkers stressed-skin panel grid for authentic panel-to-panel tone & sheen variation
    fuse_y_stops = np.array(
        [-9.20, -8.30, -7.40, -6.40, -5.40, -4.40, -3.40, -2.40, -1.30, -0.20, 0.85, 1.80, 2.75],
        dtype=np.float32,
    )
    fuse_z_stops = np.array([0.38, 0.82, 1.24], dtype=np.float32)
    fuse_y_bins = np.searchsorted(fuse_y_stops, Y).astype(np.int32)
    fuse_z_bins = np.searchsorted(fuse_z_stops, Z).astype(np.int32)

    wing_x_stops = np.array(
        [1.15, 1.95, 2.72, 3.60, 4.55, 5.55, 6.60, 7.65, 8.65, 9.45],
        dtype=np.float32,
    )
    wing_x_bins = np.searchsorted(wing_x_stops, absX).astype(np.int32)
    wing_c_bins = np.searchsorted(np.array([0.22, 0.50, 0.75], dtype=np.float32), c_frac).astype(np.int32)

    nac_y_stops = np.array([0.34, 0.92, 1.65, 2.45, 3.30, 4.25, 5.05], dtype=np.float32)
    nac_y_bins = np.searchsorted(nac_y_stops, nac_dy).astype(np.int32)
    nac_ang_bins = np.floor(((nac_ang + math.pi) / math.tau) * 6.0).astype(np.int32)

    fin_z_stops = np.array([1.45, 1.95, 2.45, 2.88], dtype=np.float32)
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
    panel_hash2 = (((panel_id + 31) * 214013 + 2531011) & 0x7FFF).astype(np.float32) / 32767.0

    panel_tone = 0.956 + 0.088 * panel_hash
    paint_grain = (
        0.968
        + 0.060 * (n_broad - 0.5)
        + 0.038 * (n_mid - 0.5)
        + 0.022 * (n_fine - 0.5)
        + 0.014 * (n_micro - 0.5)
    )

    # Rasterize the exact scheme.json RLM 70 splinter masks & RLM 65 side demarcation
    v_plan = scheme["views"]["plan_upper"]
    plan_u_rng = (float(v_plan["u_range"][0]), float(v_plan["u_range"][1]))
    plan_v_rng = (float(v_plan["v_range"][0]), float(v_plan["v_range"][1]))
    plan_rlm70_img = rasterize_scheme_mask(v_plan["shapes"], "rlm70", plan_u_rng, plan_v_rng, ppm=120, blur_px=0.9)

    v_stbd = scheme["views"]["side_starboard"]
    stbd_u_rng = (float(v_stbd["u_range"][0]), float(v_stbd["u_range"][1]))
    stbd_v_rng = (float(v_stbd["v_range"][0]), float(v_stbd["v_range"][1]))
    stbd_rlm70_img = rasterize_scheme_mask(v_stbd["shapes"], "rlm70", stbd_u_rng, stbd_v_rng, ppm=120, blur_px=0.9)

    v_port = scheme["views"]["side_port"]
    port_u_rng = (float(v_port["u_range"][0]), float(v_port["u_range"][1]))
    port_v_rng = (float(v_port["v_range"][0]), float(v_port["v_range"][1]))
    port_rlm70_img = rasterize_scheme_mask(v_port["shapes"], "rlm70", port_u_rng, port_v_rng, ppm=120, blur_px=0.9)

    splinter_plan = sample_2d(plan_rlm70_img, X, Y, plan_u_rng, plan_v_rng)
    splinter_side = np.where(
        X >= 0.0,
        sample_2d(stbd_rlm70_img, Y, Z, stbd_u_rng, stbd_v_rng),
        sample_2d(port_rlm70_img, Y, Z, port_u_rng, port_v_rng),
    )
    del plan_rlm70_img, stbd_rlm70_img, port_rlm70_img

    # Side vs plan blend on fuselage & fin; pure plan splinter on wings, tailplane & upper nacelles
    side_blend = smoothstep(0.32, 0.65, np.abs(Nx))
    rlm70_w = np.where(
        is_fin_all,
        splinter_side,
        np.where(
            is_fuse,
            splinter_plan * (1.0 - side_blend) + splinter_side * side_blend,
            splinter_plan,
        ),
    )
    del splinter_plan, splinter_side

    # Upper camo vs RLM 65 Hellblau underside demarcation:
    # - Fuselage: RLM 65 climbs slightly aft from Z=0.56 at nose to Z=0.78 at tail (matching scheme.json!),
    #   with soft sprayed edge; entire ventral Bola gondola is RLM 65!
    fuse_demarc_z = 0.56 + 0.22 * np.clip((4.0 - Y) / 14.3, 0.0, 1.0) + 0.025 * (n_broad - 0.5)
    fuse_upper_m = smoothstep(-0.04, 0.045, Z - fuse_demarc_z) * smoothstep(-0.42, -0.10, Nz)
    # - Wings & tailplane: sharp leading-edge/trailing-edge wrap separating upper 70/71 from lower RLM 65
    wing_upper_m = smoothstep(-0.14, 0.14, Nz)
    tail_upper_m = smoothstep(-0.14, 0.14, Nz)
    # - Jumo 211 nacelles: upper 70/71 wraps down to mid-lower nacelle cheek (Z ~ NACELLE_Z - 0.16),
    #   underside of nacelle & oil cooler is RLM 65 Hellblau
    nac_upper_m = smoothstep(-0.24, -0.06, nac_dz + 0.03 * (n_broad - 0.5)) * smoothstep(-0.35, -0.02, Nz)
    # - Vertical fin & rudder: 100% upper 70/71 splinter down to fuselage spine
    fin_upper_m = smoothstep(0.68, 0.88, Z)

    upper_camo_m = np.where(
        is_fin_all,
        fin_upper_m,
        np.where(
            is_fuse,
            fuse_upper_m,
            np.where(
                is_nacelle,
                nac_upper_m,
                np.where(
                    is_tailplane | is_elevator,
                    tail_upper_m,
                    np.where(is_bay_door, 0.0, wing_upper_m),
                ),
            ),
        ),
    ).astype(np.float32)

    # Sun-bleaching & subtle tonal richness on upward-facing splinter panels
    sun_fade = np.clip(Nz, 0.0, 1.0) * (0.14 + 0.24 * n_broad)
    col70 = (
        COL_RLM70[None, None, :] * (1.0 - sun_fade[:, :, None])
        + COL_RLM70_FADE[None, None, :] * sun_fade[:, :, None]
    ) * (panel_tone * paint_grain)[:, :, None]
    col71 = (
        COL_RLM71[None, None, :] * (1.0 - sun_fade[:, :, None])
        + COL_RLM71_FADE[None, None, :] * sun_fade[:, :, None]
    ) * (panel_tone * paint_grain)[:, :, None]
    upper_col = col71 * (1.0 - rlm70_w[:, :, None]) + col70 * rlm70_w[:, :, None]

    belly_shade = np.clip(-Nz, 0.0, 1.0) * (0.12 + 0.18 * n_broad)
    rlm65_col = (
        COL_RLM65[None, None, :] * (1.0 - belly_shade[:, :, None])
        + COL_RLM65_SHADE[None, None, :] * belly_shade[:, :, None]
    ) * (panel_tone * paint_grain)[:, :, None]

    albedo = rlm65_col * (1.0 - upper_camo_m[:, :, None]) + upper_col * upper_camo_m[:, :, None]
    del col70, col71, upper_col, rlm65_col, sun_fade, belly_shade

    # Inner faces of main gear bay doors painted RLM 02 Grau primer; outer faces stay RLM 65
    inner_door = is_bay_door & ((X * Nx) < 0.0)
    door_col = COL_RLM02[None, None, :] * (0.94 + 0.10 * (n_mid[:, :, None] - 0.5))
    albedo = np.where(inner_door[:, :, None], door_col, albedo)
    del door_col

    # Subtle doped-fabric tonal warmth on ailerons, elevators & rudder
    albedo = np.where(is_fabric[:, :, None], albedo * (0.96 + 0.05 * n_mid[:, :, None]), albedo)

    # =========================================================================
    # 3. I./KG 54 (B3+AH) 4K MARKINGS, BALKENKREUZ & SERVICE STENCILS
    # =========================================================================
    print("[ju88-skin] Painting Balkenkreuz, non-mirrored B3+AH codes, fin WNr & stencils...")

    mark_grain = 0.94 + 0.10 * (n_mid[:, :, None] - 0.5) + 0.04 * (n_fine[:, :, None] - 0.5)

    # --- A. Wing Balkenkreuz (Upper & Lower Wings at |X| = 6.60 m, Y = -0.64 m) ---
    # Classic 1941-44 Luftwaffe bomber wing cross: bold black inner cross with crisp white brackets
    in_wing_cross = is_wing_all & (np.abs(Nz) > 0.45) & (absX > 5.75) & (absX < 7.45) & (Y > -1.45) & (Y < 0.20)
    bk_w_wing, bk_b_wing = balkenkreuz_masks(
        absX - 6.60, Y - (-0.64),
        outer_half=0.52, white_arm_half=0.115,
        inner_half=0.39, black_arm_half=0.065,
        aa=0.005,
    )
    bk_w_wing = np.where(in_wing_cross, bk_w_wing, 0.0)
    bk_b_wing = np.where(in_wing_cross, bk_b_wing, 0.0)

    # --- B. Fuselage Balkenkreuz (Port & Starboard Flanks at Y = -5.40 m, Z = +0.81 m) ---
    fuse_flank_bk = is_fuse & (absX > 0.20) & (np.abs(Nx) > 0.40) & (Y > -6.05) & (Y < -4.75) & (Z > 0.30) & (Z < 1.32)
    bk_w_fuse, bk_b_fuse = balkenkreuz_masks(
        Y - (-5.40), Z - 0.81,
        outer_half=0.36, white_arm_half=0.100,
        inner_half=0.28, black_arm_half=0.058,
        aa=0.004,
    )
    bk_w_fuse = np.where(fuse_flank_bk, bk_w_fuse, 0.0)
    bk_b_fuse = np.where(fuse_flank_bk, bk_b_fuse, 0.0)

    # --- C. Non-Mirrored 'B3+AH' Verbandskennzeichen on BOTH Fuselage Flanks ---
    # I./KG 54 "Totenkopf", 1. Staffel:
    #   'B3' = black (subtle light outline where over dark upper camo),
    #   'A'  = 1. Staffel WHITE with crisp black outline,
    #   'H'  = black.
    # Port (-X, Nx < 0): nose (+Y) is on the LEFT, tail (-Y) is on the RIGHT.
    #   Left-to-right reads: 'B3' (forward: B at -3.92, 3 at -4.36) + [cross -5.40] + 'AH' (aft: A at -6.38, H at -6.82)
    #   with mirror_u = True!
    # Starboard (+X, Nx > 0): tail (-Y) is on the LEFT, nose (+Y) is on the RIGHT.
    #   Left-to-right reads: 'B3' (aft: B at -6.82, 3 at -6.38) + [cross -5.40] + 'AH' (forward: A at -4.36, H at -3.92)
    #   with mirror_u = False!
    fuse_stbd_code = is_fuse & (X > 0.20) & (Nx > 0.40) & (Y > -7.50) & (Y < -3.30) & (Z > 0.32) & (Z < 1.28)
    fuse_port_code = is_fuse & (X < -0.20) & (Nx < -0.40) & (Y > -7.50) & (Y < -3.30) & (Z > 0.32) & (Z < 1.28)
    code_u_range = (-7.50, -3.30)
    code_v_range = (0.32, 1.28)

    # Starboard (mirror_u=False)
    c_b3_s, o_b3_s = rasterize_luftwaffe_string(
        "B3", [-6.84, -6.40], 0.81, 0.40, 0.27, 0.068,
        code_u_range, code_v_range, ppm=260, mirror_u=False, outline_m=0.011,
    )
    c_a_s, o_a_s = rasterize_luftwaffe_string(
        "A", [-4.38], 0.81, 0.40, 0.28, 0.068,
        code_u_range, code_v_range, ppm=260, mirror_u=False, outline_m=0.016,
    )
    c_h_s, o_h_s = rasterize_luftwaffe_string(
        "H", [-3.92], 0.81, 0.40, 0.27, 0.068,
        code_u_range, code_v_range, ppm=260, mirror_u=False, outline_m=0.011,
    )
    # Port (mirror_u=True)
    c_b3_p, o_b3_p = rasterize_luftwaffe_string(
        "B3", [-3.92, -4.38], 0.81, 0.40, 0.27, 0.068,
        code_u_range, code_v_range, ppm=260, mirror_u=True, outline_m=0.011,
    )
    c_a_p, o_a_p = rasterize_luftwaffe_string(
        "A", [-6.40], 0.81, 0.40, 0.28, 0.068,
        code_u_range, code_v_range, ppm=260, mirror_u=True, outline_m=0.016,
    )
    c_h_p, o_h_p = rasterize_luftwaffe_string(
        "H", [-6.84], 0.81, 0.40, 0.27, 0.068,
        code_u_range, code_v_range, ppm=260, mirror_u=True, outline_m=0.011,
    )

    codes_black_core = np.maximum.reduce([
        np.where(fuse_stbd_code, sample_2d(c_b3_s, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_stbd_code, sample_2d(c_h_s, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_port_code, sample_2d(c_b3_p, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_port_code, sample_2d(c_h_p, Y, Z, code_u_range, code_v_range), 0.0),
    ])
    codes_thin_white = np.maximum.reduce([
        np.where(fuse_stbd_code, sample_2d(o_b3_s, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_stbd_code, sample_2d(o_h_s, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_port_code, sample_2d(o_b3_p, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_port_code, sample_2d(o_h_p, Y, Z, code_u_range, code_v_range), 0.0),
    ]) * 0.65  # subtle light border so B3/H stay legible across dark RLM 70/71 splinter
    code_a_white = np.maximum(
        np.where(fuse_stbd_code, sample_2d(c_a_s, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_port_code, sample_2d(c_a_p, Y, Z, code_u_range, code_v_range), 0.0),
    )
    code_a_black_out = np.maximum(
        np.where(fuse_stbd_code, sample_2d(o_a_s, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_port_code, sample_2d(o_a_p, Y, Z, code_u_range, code_v_range), 0.0),
    )
    del c_b3_s, o_b3_s, c_a_s, o_a_s, c_h_s, o_h_s
    del c_b3_p, o_b3_p, c_a_p, o_a_p, c_h_p, o_h_p

    # --- D. Non-Mirrored Werknummer '140528' on Upper Vertical Fin (NO Swastika!) ---
    fin_stbd = is_fin_all & (Nx > 0.35) & (Z > 2.38) & (Z < 2.95) & (Y > -10.15) & (Y < -9.00)
    fin_port = is_fin_all & (Nx < -0.35) & (Z > 2.38) & (Z < 2.95) & (Y > -10.15) & (Y < -9.00)
    fin_u_range = (-10.15, -9.00)
    fin_v_range = (2.38, 2.95)

    wnr_ys_stbd = [-9.88, -9.78, -9.68, -9.58, -9.48, -9.38]
    wnr_ys_port = list(reversed(wnr_ys_stbd))
    wnr_s, _ = rasterize_luftwaffe_string(
        "140528", wnr_ys_stbd, 2.68, 0.125, 0.070, 0.019,
        fin_u_range, fin_v_range, ppm=320, mirror_u=False, outline_m=0.0,
    )
    wnr_p, _ = rasterize_luftwaffe_string(
        "140528", wnr_ys_port, 2.68, 0.125, 0.070, 0.019,
        fin_u_range, fin_v_range, ppm=320, mirror_u=True, outline_m=0.0,
    )
    fin_wnr_white = np.maximum(
        np.where(fin_stbd, sample_2d(wnr_s, Y, Z, fin_u_range, fin_v_range), 0.0),
        np.where(fin_port, sample_2d(wnr_p, Y, Z, fin_u_range, fin_v_range), 0.0),
    ) * 0.82
    del wnr_s, wnr_p

    # --- E. Upper Wing-Root Walkways, Red Luftwaffe "NICHT BETRETEN" Stencils & Yellow Fuel Triangles ---
    wing_walk_m = np.where(
        is_wing & (Nz > 0.45) & (absX > 0.84) & (absX < 1.92) & (c_frac > 0.20) & (c_frac < 0.72),
        smoothstep(0.84, 0.89, absX) * smoothstep(1.92, 1.87, absX)
        * smoothstep(0.20, 0.22, c_frac) * smoothstep(0.72, 0.70, c_frac),
        0.0,
    )
    # Dashed red "NICHT BETRETEN" boundary lines along flap/aileron hinge & walkway border (clear of cross)
    not_cross_x = (absX < 5.95) | (absX > 7.25)
    dash_x = np.sin(absX * 32.0) > -0.25
    walk_red_line = np.where(
        is_wing_all & (Nz > 0.45) & (absX > 0.84) & (absX < 9.20) & not_cross_x & (
            ((np.abs(c_frac - 0.755) < 0.008) & dash_x)
            | ((np.abs(absX - 1.94) < 0.020) & (c_frac > 0.20) & (c_frac < 0.755))
        ),
        0.88,
        0.0,
    )
    # Red "NICHT BETRETEN" warning stencil on inboard & mid upper wings
    ns_u_r = (0.85, 1.95)
    ns_u_l = (-1.95, -0.85)
    ns_v = (-1.90, -1.10)
    ns_r, _ = rasterize_luftwaffe_string(
        "NICHT", [1.05 + i * 0.125 for i in range(5)], -1.48,
        0.100, 0.072, 0.019, ns_u_r, ns_v, ppm=240, mirror_u=False,
    )
    ns_l, _ = rasterize_luftwaffe_string(
        "NICHT", [-1.55 + i * 0.125 for i in range(5)], -1.48,
        0.100, 0.072, 0.019, ns_u_l, ns_v, ppm=240, mirror_u=False,
    )
    walk_red_line = np.maximum.reduce([
        walk_red_line,
        np.where(is_wing_all & (Nz > 0.45) & (X > 0.85) & (X < 1.95), sample_2d(ns_r, X, Y, ns_u_r, ns_v) * 0.86, 0.0),
        np.where(is_wing_all & (Nz > 0.45) & (X < -0.85) & (X > -1.95), sample_2d(ns_l, X, Y, ns_u_l, ns_v) * 0.86, 0.0),
    ])
    del ns_r, ns_l

    # Yellow Luftwaffe B4/87 fuel-filler triangles on upper wings (inboard & outboard of Jumo nacelles)
    fuel_tri = np.zeros((H, W), dtype=np.float32)
    for fx, cf_f in ((1.48, 0.34), (4.15, 0.33), (5.25, 0.35)):
        le_f, te_f = wing_le_te(np.array(fx, dtype=np.float32))
        fy = float(le_f - cf_f * (le_f - te_f))
        du_f = absX - fx
        dv_f = Y - fy
        s_tri = 0.088
        in_tri = (
            smoothstep(s_tri * 0.58 + 0.004, s_tri * 0.58 - 0.004, dv_f)
            * smoothstep(-s_tri * 0.65 - 0.004, -s_tri * 0.65 + 0.004, dv_f)
            * smoothstep(0.004, -0.004, np.abs(du_f) - (dv_f + s_tri * 0.65) * 0.58)
        )
        fuel_tri = np.maximum(fuel_tri, np.where(is_wing & (Nz > 0.45), in_tri, 0.0))

    # Small yellow oil-filler triangles on upper Jumo 211 cowling flanks
    for fy_oil in (1.72,):
        du_o = Y - fy_oil
        dv_o = Z - (NACELLE_Z + 0.30)
        s_o = 0.062
        in_o = (
            smoothstep(s_o * 0.58 + 0.003, s_o * 0.58 - 0.003, dv_o)
            * smoothstep(-s_o * 0.65 - 0.003, -s_o * 0.65 + 0.003, dv_o)
            * smoothstep(0.003, -0.003, np.abs(du_o) - (dv_o + s_o * 0.65) * 0.58)
        )
        fuel_tri = np.maximum(fuel_tri, np.where(is_nacelle & (np.abs(Nx) > 0.45), in_o, 0.0))

    # Composite all Luftwaffe markings cleanly in layering order
    # Layer 1: white Balkenkreuz outer + thin B3/H edge + fin Werknummer
    white_under = np.maximum.reduce([bk_w_wing, bk_w_fuse, codes_thin_white, fin_wnr_white])
    albedo = albedo * (1.0 - white_under[:, :, None]) + (COL_WHITE[None, None, :] * mark_grain) * white_under[:, :, None]
    # Layer 2: black Balkenkreuz core + B3/H black cores + 'A' black outline
    black_mid = np.maximum.reduce([bk_b_wing, bk_b_fuse, codes_black_core, code_a_black_out])
    albedo = albedo * (1.0 - black_mid[:, :, None]) + (COL_BLACK[None, None, :] * mark_grain) * black_mid[:, :, None]
    # Layer 3: 'A' 1. Staffel white core on top of its black outline!
    albedo = albedo * (1.0 - code_a_white[:, :, None]) + (COL_WHITE[None, None, :] * mark_grain) * code_a_white[:, :, None]

    # Walkways & stencils
    walk_col = albedo * 0.52 + COL_WALKWAY[None, None, :] * (0.44 + 0.14 * n_fine[:, :, None])
    albedo = albedo * (1.0 - wing_walk_m[:, :, None]) + walk_col * wing_walk_m[:, :, None]
    albedo = albedo * (1.0 - walk_red_line[:, :, None]) + COL_STENCIL_RED[None, None, :] * walk_red_line[:, :, None]
    albedo = albedo * (1.0 - fuel_tri[:, :, None]) + COL_STENCIL_YELLOW[None, None, :] * fuel_tri[:, :, None]

    marking_mask = np.clip(white_under + black_mid + code_a_white + walk_red_line + fuel_tri, 0.0, 1.0)
    del bk_w_wing, bk_b_wing, bk_w_fuse, bk_b_fuse, codes_black_core, codes_thin_white
    del code_a_white, code_a_black_out, fin_wnr_white, white_under, black_mid

    # =========================================================================
    # 4. 4K PHYSICAL RELIEF: FLUSH PANEL SEAMS, RIVETS, FABRIC RIBS & LATCHES
    # =========================================================================
    print("[ju88-skin] Synthesizing 4K Junkers panel seams, rivets, Dzus & fabric ribs...")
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
        ew = 0.42 if fy > 0.5 else 0.18
        add_groove(np.abs(Y - float(fy)), is_fuse, 0.0034, 0.46, 0.28, edge_wear=ew)
    for fz in fuse_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fuse & (Y > -9.4) & (Y < 3.1), 0.0032, 0.36, 0.22, edge_wear=0.20)

    # Fuselage dorsal crew escape/maintenance hatches & ventral bomb-bay doors (Y in [-2.6, -0.2])
    bb_d = np.minimum(
        np.minimum(np.abs(Y - (-2.60)), np.abs(Y - (-0.25))) + np.where(absX <= 0.42, 0.0, 1.0),
        np.minimum(np.abs(absX - 0.42), np.abs(absX - 0.02)) + np.where((Y >= -2.60) & (Y <= -0.25), 0.0, 1.0),
    )
    add_groove(bb_d, is_fuse & (Nz < -0.40), 0.0040, 0.56, 0.38, edge_wear=0.45)

    # Wing main spars (22%, 50%, 75% chord), dihedral break splice (|X|=3.60) & rib seams
    for cf_s, dep in ((0.22, 0.48), (0.50, 0.38), (0.75, 0.54)):
        add_groove(np.abs(c_frac - cf_s) * chord, is_wing_all & (absX > 0.80) & (absX < 9.85), 0.0036, dep, 0.28, edge_wear=0.26)
    add_groove(np.abs(absX - 3.60), is_wing_all & (c_frac > 0.05) & (c_frac < 0.95), 0.0048, 0.56, 0.36, edge_wear=0.44)
    for wx in wing_x_stops:
        add_groove(np.abs(absX - float(wx)), is_wing_all & (c_frac > 0.06) & (c_frac < 0.95), 0.0032, 0.36, 0.22, edge_wear=0.20)

    # Under-wing fuel tank & bomb-rack inspection hatches
    for ax0, ax1 in ((1.15, 1.85), (3.85, 4.65), (5.85, 6.65)):
        wd = np.minimum(
            np.minimum(np.abs(absX - ax0), np.abs(absX - ax1)) + np.where((c_frac >= 0.24) & (c_frac <= 0.54), 0.0, 1.0),
            np.minimum(np.abs(c_frac - 0.24) * chord, np.abs(c_frac - 0.54) * chord)
            + np.where((absX >= ax0) & (absX <= ax1), 0.0, 1.0),
        )
        add_groove(wd, is_wing & (Nz < -0.45), 0.0035, 0.44, 0.30, edge_wear=0.35)

    # Jumo 211J annular cowling panel seams, hinged engine maintenance doors & Dzus fasteners
    for ny_st in nac_y_stops:
        ew = 0.72 if ny_st < 1.80 else 0.28
        add_groove(np.abs(nac_dy - float(ny_st)), is_nacelle, 0.0038, 0.56, 0.36, edge_wear=ew)
    for n_ang in (-2.3, -1.1, 0.0, 1.1, 2.3):
        ang_d = np.abs(((nac_ang - n_ang + math.pi) % math.tau) - math.pi) * 0.65
        add_groove(ang_d, is_nacelle & (nac_dy > 0.12) & (nac_dy < 4.90), 0.0034, 0.44, 0.28, edge_wear=0.36)

    dzus_ang_mod = np.abs(((nac_ang * 0.65 + 0.055) % 0.110) - 0.055)
    dzus_d = np.minimum(
        np.hypot(np.abs(nac_dy - 0.34), dzus_ang_mod),
        np.hypot(np.abs(nac_dy - 0.92), dzus_ang_mod),
    )
    dzus_ring = np.where(is_nacelle & (nac_dy < 1.35), np.exp(-((dzus_d - 0.009) / 0.0030) ** 2), 0.0)
    dzus_ctr = np.where(is_nacelle & (nac_dy < 1.35), 1.0 - smoothstep(0.0055, 0.0095, dzus_d), 0.0)
    height[:] -= dzus_ring * 0.44
    height[:] += dzus_ctr * 0.15
    cavity[:] *= 1.0 - dzus_ring * 0.34

    # Horizontal tailplane, vertical fin & rudder panel seams + trim tab outline
    for tx in (0.95, 1.75, 2.55, 3.20):
        add_groove(np.abs(absX - tx), is_tailplane | is_elevator, 0.0032, 0.36, 0.22)
    add_groove(np.abs(tc_frac - 0.35) * t_chord, is_tailplane, 0.0034, 0.40, 0.24)
    for fz in fin_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fin_all, 0.0032, 0.38, 0.22)
    add_groove(np.abs(fc_frac - 0.44) * f_chord, is_fin, 0.0032, 0.40, 0.24)
    # Rudder trim tab
    rt_d = np.minimum(
        np.minimum(np.abs(Z - 1.35), np.abs(Z - 2.15)) + np.where(Y < -9.90, 0.0, 1.0),
        np.abs(Y - (-9.98)) + np.where((Z >= 1.35) & (Z <= 2.15), 0.0, 1.0),
    )
    add_groove(rt_d, is_rudder, 0.0034, 0.46, 0.32)

    # Doped-fabric rib-stitching scallops on ailerons, elevators & rudder
    rib_wing = np.cos(absX * 26.0) * 0.092
    rib_tail = np.cos(absX * 28.0) * 0.086
    rib_rudd = np.cos(Z * 26.0) * 0.086
    height[:] += np.where(is_aileron, rib_wing, 0.0)
    height[:] += np.where(is_elevator, rib_tail, 0.0)
    height[:] += np.where(is_rudder, rib_rudd, 0.0)

    # Flush-riveted Junkers stressed-skin rivet rows
    riv_y = np.abs(((Y + 0.038) % 0.076) - 0.038)
    riv_x = np.abs(((absX + 0.042) % 0.084) - 0.042)

    riv_fuse_d = np.full((H, W), 1.0, dtype=np.float32)
    for rz in fuse_z_stops:
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Z - float(rz)) - 0.018, riv_y))
    riv_fuse = np.where(is_fuse, 1.0 - smoothstep(0.0038, 0.0072, riv_fuse_d), 0.0)

    riv_wing_d = np.minimum(
        np.hypot(np.abs((c_frac - 0.22) * chord) - 0.019, riv_x),
        np.hypot(np.abs((c_frac - 0.75) * chord) - 0.019, riv_x),
    )
    riv_wing = np.where(is_wing, 1.0 - smoothstep(0.0038, 0.0072, riv_wing_d), 0.0)

    riv_nac_d = np.minimum(
        np.hypot(np.abs(nac_dy - 0.92) - 0.019, np.abs(((nac_ang * 0.65 + 0.036) % 0.072) - 0.036)),
        np.hypot(np.abs(nac_dy - 1.65) - 0.019, np.abs(((nac_ang * 0.65 + 0.036) % 0.072) - 0.036)),
    )
    riv_nac = np.where(is_nacelle, 1.0 - smoothstep(0.0038, 0.0072, riv_nac_d), 0.0)

    riv_all = np.maximum.reduce([riv_fuse, riv_wing, riv_nac])
    height[:] -= riv_all * 0.14
    cavity[:] *= 1.0 - riv_all * 0.11

    # Subtle stressed-skin oil-canning relief across aluminum fuselage & wing bays
    oil_can = (
        np.sin(Y * 5.6 + n_broad * 3.0) * np.sin((absX + Z) * 6.0 + n_mid * 2.4) * 0.046
        + (n_mid - 0.5) * 0.032
        + (n_micro - 0.5) * 0.015
    )
    height[:] += np.where(is_fabric, oil_can * 0.25, oil_can)

    # Tangent-space normal map (OpenGL +Y)
    h_img = Image.fromarray(np.uint8(np.clip((height * 0.28 + 0.5) * 255.0, 0, 255)))
    h_smooth = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.65)), dtype=np.float32) / 255.0
    dy, dx = np.gradient(h_smooth)
    strength = 3.20
    nx = -dx * strength
    ny = +dy * strength
    nz = np.ones_like(nx)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    normal_rgb = np.stack([nx * inv_len, ny * inv_len, nz * inv_len], axis=-1)
    normal_u8 = np.uint8(np.clip((normal_rgb * 0.5 + 0.5) * 255.0, 0, 255))
    del h_img, h_smooth, dx, dy, nx, ny, nz, inv_len, normal_rgb, height

    # =========================================================================
    # 5. PBR ORM + TWIN JUMO 211J-1 EXHAUST SOOT & OIL/GLYCOL WEATHERING
    # =========================================================================
    print("[ju88-skin] Computing PBR ORM, Jumo 211J exhaust soot & oil/glycol streaks...")

    # Wartime Luftwaffe matte RLM 70/71 upper splinter (rough ~0.68) vs semi-matte RLM 65 underside (~0.56)
    base_rough = (
        0.56
        + 0.13 * upper_camo_m
        + 0.064 * (panel_hash2 - 0.5)
        + 0.056 * (n_broad - 0.5)
        + 0.032 * (n_mid - 0.5)
        + 0.022 * (n_stream - 0.5)
    ).astype(np.float32)
    roughness = np.where(is_fabric, np.maximum(base_rough, 0.78 + 0.05 * n_mid), base_rough)
    roughness = roughness * (1.0 - wing_walk_m) + (0.91 + 0.04 * n_fine) * wing_walk_m
    roughness = roughness * (1.0 - marking_mask) + (0.64 + 0.05 * (n_broad - 0.5)) * marking_mask

    metallic = (0.048 * (1.0 - 0.45 * upper_camo_m)) * (1.0 - marking_mask) + 0.015 * marking_mask
    metallic = np.where(is_fabric, 0.010, metallic)

    # --- A. Heavy Twin Jumo 211J-1 Exhaust Soot Plumes ---
    # Exhaust stacks sit low-flank on both sides of each Jumo 211 nacelle at:
    #   |X| = 2.72 +/- 0.68, Z ~ NACELLE_Z - 0.30 (~0.55 m), Y ~ 1.65..2.55 m.
    # Plumes sweep aft along nacelle flanks and stream across both upper & lower wings!
    y_exit_ex = 2.45
    d_aft_ex = np.clip(y_exit_ex - Y, 0.0, 4.90)
    dx_ctr = absX - NACELLE_X
    turb = 0.74 + 0.44 * n_stream + 0.18 * (n_fine - 0.5)

    sig_ex_z = 0.22 + 0.20 * (d_aft_ex / 4.50)
    sig_ex_x = 0.28 + 0.24 * (d_aft_ex / 4.50)
    trail_ex = smoothstep(0.0, 0.22, d_aft_ex) * (1.0 - smoothstep(2.00, 4.75, d_aft_ex))

    z_plume_nac = (NACELLE_Z - 0.26) + 0.14 * (d_aft_ex / 4.0)
    nac_flank_zone = is_nacelle & (Y < y_exit_ex + 0.22) & (Y > y_exit_ex - 4.75) & (np.abs(Nx) > 0.24)
    soot_nac_core = np.where(
        nac_flank_zone,
        np.exp(-(((Z - z_plume_nac) / sig_ex_z) ** 2)) * trail_ex * turb * 0.86,
        0.0,
    )
    soot_nac_halo = np.where(
        nac_flank_zone,
        np.exp(-(((Z - z_plume_nac) / (sig_ex_z * 1.95)) ** 2)) * trail_ex * (0.70 + 0.30 * n_broad) * 0.58,
        0.0,
    )
    soot_nac_lead = np.where(
        nac_flank_zone,
        np.exp(-(((Z - z_plume_nac) / (sig_ex_z * 0.46)) ** 2))
        * smoothstep(0.0, 0.18, d_aft_ex) * (1.0 - smoothstep(1.30, 3.10, d_aft_ex)) * 0.34,
        0.0,
    )

    wing_plume_zone = is_wing_all & (Y < y_exit_ex + 0.15) & (Y > y_exit_ex - 4.85) & (np.abs(dx_ctr) < 1.65)
    lobe_wing = np.maximum(
        np.exp(-(((dx_ctr - 0.72) / sig_ex_x) ** 2)),
        np.exp(-(((dx_ctr + 0.72) / (sig_ex_x * 0.94)) ** 2)) * 0.94,
    )
    side_wt = np.where(Nz < 0.0, 0.74, 0.58)
    soot_wing_core = np.where(wing_plume_zone, lobe_wing * trail_ex * turb * side_wt, 0.0)
    soot_wing_halo = np.where(
        wing_plume_zone,
        np.maximum(
            np.exp(-(((dx_ctr - 0.72) / (sig_ex_x * 1.95)) ** 2)),
            np.exp(-(((dx_ctr + 0.72) / (sig_ex_x * 1.85)) ** 2)) * 0.88,
        ) * trail_ex * (0.68 + 0.32 * n_broad) * (side_wt * 0.70),
        0.0,
    )
    soot_wing_lead = np.where(
        wing_plume_zone,
        np.maximum(
            np.exp(-(((dx_ctr - 0.72) / (sig_ex_x * 0.46)) ** 2)),
            np.exp(-(((dx_ctr + 0.72) / (sig_ex_x * 0.44)) ** 2)) * 0.84,
        ) * smoothstep(0.0, 0.18, d_aft_ex) * (1.0 - smoothstep(1.35, 3.20, d_aft_ex)) * 0.28,
        0.0,
    )

    soot_core = np.clip(np.maximum(soot_nac_core, soot_wing_core), 0.0, 0.85)
    soot_halo = np.clip(np.maximum(soot_nac_halo, soot_wing_halo), 0.0, 0.62)
    soot_lead = np.clip(np.maximum(soot_nac_lead, soot_wing_lead), 0.0, 0.36)

    albedo = albedo * (1.0 - soot_halo[:, :, None]) + COL_SOOT_BROWN[None, None, :] * soot_halo[:, :, None]
    albedo = albedo * (1.0 - soot_core[:, :, None]) + COL_SOOT_DARK[None, None, :] * soot_core[:, :, None]
    albedo = albedo * (1.0 - soot_lead[:, :, None]) + COL_SOOT_LEAD[None, None, :] * soot_lead[:, :, None]

    roughness = roughness * (1.0 - soot_core) + np.maximum(roughness, 0.88 + 0.06 * soot_core) * soot_core
    metallic *= 1.0 - 0.84 * soot_core

    # --- B. Jumo 211J Oil & Glycol Coolant Seepage Streaks ---
    oil_streaks = smoothstep(0.46, 0.74, 0.58 * n_stream + 0.42 * n_stream_fine)
    oil_nac = np.where(
        is_nacelle & (nac_dy > 0.25) & (nac_dy < 5.30),
        oil_streaks * np.where(Nz < -0.05, 0.68, 0.30),
        0.0,
    )
    oil_wing_aft = np.where(
        is_wing_all & (np.abs(dx_ctr) < 1.25) & (Y < NACELLE_FRONT_Y - 0.80),
        oil_streaks * np.where(Nz < -0.25, 0.52, 0.22),
        0.0,
    )
    oil_belly = np.where(is_fuse & (Nz < -0.45) & (Y > -5.5) & (Y < 2.2), oil_streaks * 0.30, 0.0)
    oil_w = np.maximum.reduce([oil_nac, oil_wing_aft, oil_belly])
    albedo = albedo * (1.0 - oil_w[:, :, None]) + COL_OIL[None, None, :] * oil_w[:, :, None]
    roughness = roughness * (1.0 - oil_w) + 0.24 * oil_w

    # --- C. Wing-Walk Boot Scuffing & Bare-Duralumin Micro-Chipping ---
    walk_scuff = np.where(
        wing_walk_m > 0.25,
        np.clip((0.40 + 0.60 * n_mid) * 0.32, 0.0, 0.38),
        0.0,
    )
    albedo = albedo * (1.0 - walk_scuff[:, :, None]) + COL_DIRT[None, None, :] * walk_scuff[:, :, None]
    roughness = np.clip(roughness + 0.08 * walk_scuff, 0.22, 0.96)

    chip_grain = 0.38 * n_fine + 0.62 * n_micro
    chip_cluster = smoothstep(0.48, 0.78, 0.65 * n_mid + 0.35 * n_broad)
    le_wear = np.where(is_wing & (c_frac < 0.055), smoothstep(0.055, 0.015, c_frac) * 0.48, 0.0)
    paint_chips = np.where(
        (~is_fabric) & (
            (wear_edge_prox > 0.14)
            | (le_wear > 0.12)
            | (is_nacelle & (nac_dy < 0.42))
            | (wing_walk_m > 0.30)
        ),
        smoothstep(0.66, 0.79, chip_grain + 0.06 * np.maximum(wear_edge_prox, le_wear)) * chip_cluster * 0.50,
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
    albedo *= (0.78 + 0.22 * cavity_s)[:, :, None]
    albedo *= (0.86 + 0.14 * ao_4k)[:, :, None]
    roughness = np.clip(roughness + (1.0 - cavity_s) * 0.14, 0.22, 0.96)

    # =========================================================================
    # 6. SAVE 4K ALBEDO, 4K NORMAL, 2K ORM & 2K AO
    # =========================================================================
    print("[ju88-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "ju88_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "ju88_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "ju88_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "ju88_camo_ao.png", optimize=True)

    upper_wing = is_wing & (Nz > 0.5) & valid
    lower_wing = is_wing & (Nz < -0.5) & valid
    print(
        f"  [stats] upper-wing rough: {roughness[upper_wing].mean():.3f} "
        f"(metallic {metallic[upper_wing].mean():.3f}), "
        f"lower-wing rough: {roughness[lower_wing].mean():.3f}, "
        f"soot max: {soot_core.max():.2f}, oil max: {oil_w.max():.2f}"
    )
    for fn in (
        "ju88_paint_albedo.png",
        "ju88_camo_normal.png",
        "ju88_camo_orm.png",
        "ju88_camo_ao.png",
    ):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_ju88_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
