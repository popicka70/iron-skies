"""4K photoreal PBR surface & paint synthesizer for the Supermarine Spitfire F Mk XIVe.

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`spitfire_mk14_camo_ao.png`) baked by `build_spitfire_mk14.py` and writes:

    <texture_dir>/spitfire_mk14_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/spitfire_mk14_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/spitfire_mk14_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/spitfire_mk14_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity:
    Supermarine Spitfire F Mk XIVe, serial RB159, codes DW-D
    No. 610 (County of Chester) Squadron RAF, 2nd TAF, mid-1944
    Day Fighter Scheme: Dark Green / Ocean Grey over Medium Sea Grey undersides,
    Sky Type S spinner and 18-inch fuselage tail band, yellow wing leading-edge
    fighter strips, June 1944 under-wing and under-fuselage D-Day invasion stripes
    cleanly below the squadron codes, pure-vector Type B upperwing, Type C underwing,
    and Type C1 fuselage roundels, Type C fin flash, NO STEP stencils, flush/domed
    rivets, stressed-skin oil-canning, Griffon 65 exhaust soot, and 20 mm / .50 cal
    cordite fouling.

Usage:
    python3 tools/blender/build_spitfire_mk14_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated RAF Day Fighter Scheme colours (sRGB 0..1, daylight-calibrated)
# ---------------------------------------------------------------------------

COL_DARK_GREEN = np.array([66, 76, 51], dtype=np.float32) / 255.0        # BS 381C 241 MAP Dark Green
COL_OCEAN_GREY = np.array([93, 103, 111], dtype=np.float32) / 255.0      # BS 381C 629 MAP Ocean Grey
COL_MED_SEA_GREY = np.array([136, 142, 148], dtype=np.float32) / 255.0   # BS 381C 637 MAP Medium Sea Grey
COL_SKY = np.array([175, 184, 153], dtype=np.float32) / 255.0            # BS 381C 210 MAP Sky Type S
COL_YELLOW = np.array([190, 144, 42], dtype=np.float32) / 255.0          # BS 381C 356 ID Yellow
COL_RAF_RED = np.array([122, 44, 39], dtype=np.float32) / 255.0          # RAF Dull Red
COL_RAF_BLUE = np.array([39, 50, 82], dtype=np.float32) / 255.0          # RAF Dull Blue
COL_RAF_WHITE = np.array([196, 193, 183], dtype=np.float32) / 255.0      # Aged off-white insignia/stripes
COL_STRIPE_BLK = np.array([30, 31, 32], dtype=np.float32) / 255.0        # Matte black D-Day stripe
COL_SERIAL_BLK = np.array([32, 33, 34], dtype=np.float32) / 255.0        # Matte black serial
COL_WALKWAY = np.array([34, 35, 34], dtype=np.float32) / 255.0           # Walkway stencil
COL_PRIMER = np.array([104, 114, 92], dtype=np.float32) / 255.0          # RAF grey-green primer
COL_ALUMINIUM = np.array([154, 160, 164], dtype=np.float32) / 255.0      # Oxidized Alclad duralumin
COL_CHALK = np.array([154, 152, 144], dtype=np.float32) / 255.0          # Sun-chalked dusty upper veil
COL_SOOT_DARK = np.array([26, 23, 21], dtype=np.float32) / 255.0         # Charcoal exhaust soot
COL_SOOT_BROWN = np.array([48, 39, 31], dtype=np.float32) / 255.0        # Warm burnt-carbon halo
COL_SOOT_LEAD = np.array([106, 98, 86], dtype=np.float32) / 255.0        # 100-octane leaded-fuel core
COL_OIL = np.array([24, 21, 17], dtype=np.float32) / 255.0               # Dark engine oil/glycol
COL_FUEL_STAIN = np.array([38, 35, 28], dtype=np.float32) / 255.0        # Avgas stain
COL_DIRT = np.array([92, 83, 66], dtype=np.float32) / 255.0              # Airfield dust / boot grime
COL_WHEEL_WELL = np.array([58, 66, 54], dtype=np.float32) / 255.0        # Shaded Interior Grey-Green
COL_BAY_GREEN = np.array([82, 95, 72], dtype=np.float32) / 255.0         # RAF Interior Grey-Green


# ---------------------------------------------------------------------------
# Fast deterministic 3D smooth value noise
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


# ---------------------------------------------------------------------------
# Pure-vector RAF Air Ministry squared-chamfer block glyphs
# ---------------------------------------------------------------------------


def draw_raf_glyph(
    draw: ImageDraw.ImageDraw, ch: str, x0: float, y0: float, w: float, h: float, stroke: float, fill: int = 255
) -> None:
    """Draw an authentic 1944 RAF squared-chamfer block character inside [x0, x0+w] x [y0, y0+h]."""
    s = stroke
    c = s * 0.72
    x1 = x0 + w
    y1 = y0 + h
    ym = 0.5 * (y0 + y1)
    xm = 0.5 * (x0 + x1)

    def rect(ax, ay, bx, by):
        draw.rectangle([ax, ay, bx, by], fill=fill)

    def poly(pts):
        draw.polygon(pts, fill=fill)

    if ch == "D":
        poly([
            (x0, y0), (x1 - c * 1.15, y0), (x1, y0 + c * 1.15),
            (x1, y1 - c * 1.15), (x1 - c * 1.15, y1), (x0, y1),
        ])
        draw.polygon([
            (x0 + s, y0 + s), (x1 - s - c * 0.5, y0 + s), (x1 - s, y0 + s + c * 0.5),
            (x1 - s, y1 - s - c * 0.5), (x1 - s - c * 0.5, y1 - s), (x0 + s, y1 - s),
        ], fill=0)
    elif ch == "W":
        poly([
            (x0, y0), (x0 + s * 0.92, y0), (x0 + w * 0.28, y1 - s * 1.1),
            (xm - s * 0.45, y0 + h * 0.35), (xm + s * 0.45, y0 + h * 0.35),
            (x1 - w * 0.28, y1 - s * 1.1), (x1 - s * 0.92, y0), (x1, y0),
            (x1 - w * 0.16, y1), (x1 - w * 0.34, y1),
            (xm, y0 + h * 0.56),
            (x0 + w * 0.34, y1), (x0 + w * 0.16, y1),
        ])
    elif ch == "R":
        rect(x0, y0, x0 + s, y1)
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym + s * 0.25 - c),
            (x1 - c, ym + s * 0.25), (x0, ym + s * 0.25),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.45], fill=0)
        poly([
            (xm - s * 0.25, ym + s * 0.10), (xm + s * 0.70, ym + s * 0.10),
            (x1, y1), (x1 - s * 1.05, y1),
        ])
    elif ch == "B":
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.5), (x1 - c * 0.6, ym),
            (x1, ym + c * 0.5), (x1, y1 - c), (x1 - c, y1), (x0, y1),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.42], fill=0)
        draw.rectangle([x0 + s, ym + s * 0.42, x1 - s, y1 - s], fill=0)
    elif ch == "1":
        rect(xm - s * 0.5, y0, xm + s * 0.5, y1)
        rect(xm - s * 1.2, y0, xm + s * 0.5, y0 + s * 0.9)
        rect(xm - s * 1.3, y1 - s * 0.85, xm + s * 1.3, y1)
    elif ch == "5":
        rect(x0, y0, x1, y0 + s)
        rect(x0, y0, x0 + s, ym)
        poly([
            (x0, ym - s * 0.4), (x1 - c, ym - s * 0.4), (x1, ym - s * 0.4 + c),
            (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c),
            (x0, y1 - h * 0.25), (x0 + s, y1 - h * 0.25), (x0 + s, y1 - s),
            (x1 - s, y1 - s), (x1 - s, ym + s * 0.4), (x0, ym + s * 0.4),
        ])
    elif ch == "9":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c), (x1 - c, y1),
            (x0 + c * 0.5, y1), (x0 + c * 0.5, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.4),
            (x0 + c, ym + s * 0.4), (x0, ym + s * 0.4 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.4], fill=0)
    elif ch == "N":
        rect(x0, y0, x0 + s, y1)
        rect(x1 - s, y0, x1, y1)
        poly([(x0, y0), (x0 + s, y0), (x1, y1), (x1 - s, y1)])
    elif ch == "O":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, y1 - s], fill=0)
    elif ch == "S":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y0 + h * 0.30),
            (x1 - s, y0 + h * 0.30), (x1 - s, y0 + s), (x0 + s, y0 + s),
            (x0 + s, ym - s * 0.45), (x1 - c, ym - s * 0.45), (x1, ym - s * 0.45 + c),
            (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c),
            (x0, y1 - h * 0.30), (x0 + s, y1 - h * 0.30), (x0 + s, y1 - s),
            (x1 - s, y1 - s), (x1 - s, ym + s * 0.45), (x0 + c, ym + s * 0.45),
            (x0, ym + s * 0.45 - c), (x0, y0 + c),
        ])
    elif ch == "T":
        rect(x0, y0, x1, y0 + s)
        rect(xm - s * 0.5, y0, xm + s * 0.5, y1)
    elif ch == "E":
        rect(x0, y0, x0 + s, y1)
        rect(x0, y0, x1, y0 + s)
        rect(x0, ym - s * 0.5, x1 - s * 0.55, ym + s * 0.5)
        rect(x0, y1 - s, x1, y1)
    elif ch == "P":
        rect(x0, y0, x0 + s, y1)
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym + s * 0.35 - c),
            (x1 - c, ym + s * 0.35), (x0, ym + s * 0.35),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.4], fill=0)


def rasterize_raf_string(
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
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)

    gw = int(round(width_m * ppm))
    gh = int(round(height_m * ppm))
    gs = max(2, int(round(stroke_m * ppm)))
    for ch, uc in zip(text, u_centers_m):
        if ch == " ":
            continue
        glyph = Image.new("L", (gw + 4, gh + 4), 0)
        gd = ImageDraw.Draw(glyph)
        draw_raf_glyph(gd, ch, 2, 2, gw, gh, gs, fill=255)
        if mirror_u:
            glyph = glyph.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        px = int(round((uc - u0) * ppm - (gw + 4) * 0.5))
        py = int(round((v1 - v_center_m) * ppm - (gh + 4) * 0.5))
        img.paste(glyph, (px, py), glyph)

    img = img.filter(ImageFilter.GaussianBlur(0.85))
    return np.asarray(img, dtype=np.float32) / 255.0


def rasterize_no_step_wing(
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 260,
) -> np.ndarray:
    """Rasterize crisp 'NO STEP' stencil on the port/starboard inboard wing root."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)

    text = "NO STEP"
    # Placed at |X| ~ 0.90 m, Y ~ 0.42 m (cleanly inside inboard wing walkway)
    gh = int(round(0.052 * ppm))
    gw = int(round(0.034 * ppm))
    gs = max(2, int(round(0.0085 * ppm)))
    xs = [0.76 + i * 0.044 for i in range(len(text))]
    cy = 0.42
    for ch, xc in zip(text, xs):
        if ch == " ":
            continue
        glyph = Image.new("L", (gw + 4, gh + 4), 0)
        gd = ImageDraw.Draw(glyph)
        draw_raf_glyph(gd, ch, 2, 2, gw, gh, gs, fill=255)
        px = int(round((xc - u0) * ppm - (gw + 4) * 0.5))
        py = int(round((v1 - cy) * ppm - (gh + 4) * 0.5))
        img.paste(glyph, (px, py), glyph)

    img = img.filter(ImageFilter.GaussianBlur(0.55))
    return np.asarray(img, dtype=np.float32) / 255.0


# ---------------------------------------------------------------------------
# Soft-edged 2D projection maps (RAF Day Fighter Pattern A)
# ---------------------------------------------------------------------------


def build_camo_plan_mask(u_range=(-5.8, 5.8), v_range=(-5.4, 5.0), ppm=160) -> np.ndarray:
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)

    def poly_m(pts):
        draw.polygon([((x - u0) * ppm, (v1 - y) * ppm) for x, y in pts], fill=255)

    # Forward Griffon nose cowling saddle
    poly_m([(-0.58, 4.30), (0.58, 4.30), (0.58, 2.95), (0.25, 2.68), (-0.12, 2.62), (-0.58, 2.90)])
    # Starboard inboard wing + root
    poly_m([
        (0.18, 2.52), (1.35, 2.52), (2.25, 2.36), (2.78, 1.72),
        (2.90, 0.74), (2.15, 0.06), (1.10, -0.20), (0.22, -0.20),
        (-0.08, 0.58), (-0.15, 1.68),
    ])
    # Starboard outer wingtip band
    poly_m([
        (3.65, 2.39), (4.65, 2.22), (5.55, 1.74), (5.75, 0.94),
        (5.45, 0.29), (4.75, 0.14), (4.25, 0.54), (3.85, 1.39),
    ])
    # Port inboard wing + root
    poly_m([
        (-1.45, 2.54), (-2.65, 2.42), (-3.55, 2.19), (-4.05, 1.59),
        (-3.65, 0.69), (-2.85, -0.01), (-1.75, -0.16), (-1.25, 0.59),
        (-1.05, 1.59),
    ])
    # Port outer wingtip band
    poly_m([(-4.85, 1.99), (-5.75, 1.69), (-5.75, 0.59), (-5.10, 0.39), (-4.75, 1.09)])
    # Aft fuselage dorsal bands
    poly_m([(-0.55, -0.25), (0.55, -0.25), (0.55, -1.55), (0.15, -1.80), (-0.55, -1.45)])
    poly_m([(-0.55, -2.65), (0.55, -2.65), (0.55, -3.55), (-0.55, -3.40)])
    # Tailplane disruptive patches
    poly_m([(0.0, -3.45), (0.85, -3.45), (1.70, -3.95), (1.70, -4.85), (0.55, -4.85), (0.0, -4.35)])
    poly_m([(-0.75, -3.50), (-1.70, -3.80), (-1.70, -4.80), (-1.05, -4.80), (-0.60, -4.25)])

    img = img.filter(ImageFilter.GaussianBlur(0.038 * ppm))
    return np.asarray(img, dtype=np.float32) / 255.0


def build_camo_side_mask(side: int, u_range=(-5.4, 5.0), v_range=(-0.9, 1.9), ppm=180) -> np.ndarray:
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)

    def poly_m(pts):
        draw.polygon([((y - u0) * ppm, (v1 - z) * ppm) for y, z in pts], fill=255)

    if side > 0:
        poly_m([(4.30, 0.90), (2.92, 0.90), (2.68, 0.16), (3.08, -0.40), (4.30, -0.40)])
        poly_m([(2.10, 0.95), (0.40, 1.05), (-0.25, 0.85), (-0.28, -0.40), (1.80, -0.40)])
        poly_m([(-0.28, 0.90), (-1.58, 0.85), (-1.85, 0.04), (-1.42, -0.45), (-0.32, -0.45)])
        poly_m([(-2.65, 0.85), (-3.55, 0.85), (-3.75, 0.05), (-3.25, -0.45), (-2.48, -0.45)])
        poly_m([(-3.90, 1.85), (-5.20, 1.85), (-5.20, 0.45), (-4.40, 0.40), (-4.05, 0.85)])
    else:
        poly_m([(4.30, 0.90), (2.92, 0.90), (2.78, 0.12), (3.32, -0.40), (4.30, -0.40)])
        poly_m([(1.40, 0.95), (0.20, 1.05), (-0.25, 0.85), (-0.12, -0.40), (1.20, -0.40)])
        poly_m([(-0.30, 0.90), (-1.52, 0.85), (-1.65, 0.00), (-1.15, -0.45), (-0.25, -0.45)])
        poly_m([(-2.60, 0.85), (-3.45, 0.85), (-3.65, 0.06), (-3.12, -0.45), (-2.42, -0.45)])
        poly_m([(-3.85, 1.85), (-5.20, 1.85), (-5.20, 0.42), (-4.35, 0.42), (-4.02, 0.88)])

    img = img.filter(ImageFilter.GaussianBlur(0.036 * ppm))
    return np.asarray(img, dtype=np.float32) / 255.0


def sample_2d(
    img: np.ndarray, u: np.ndarray, v: np.ndarray, u_range: tuple[float, float], v_range: tuple[float, float]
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
    v00 = img[iy, ix]
    v10 = img[iy, ix + 1]
    v01 = img[iy + 1, ix]
    v11 = img[iy + 1, ix + 1]
    return (v00 * (1.0 - dx) + v10 * dx) * (1.0 - dy) + (v01 * (1.0 - dx) + v11 * dx) * dy


def wing_le_te(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Analytical elliptical wing LE and TE Y (m) in shifted Mk XIVe frame."""
    t = np.clip(abs_x / 5.615, 0.0, 0.999)
    ell = np.sqrt(np.maximum(1e-4, 1.0 - t * t))
    mid_y = 1.215 + 0.36 * (t ** 2.2)
    half_c = 1.245 * ell
    le_y = mid_y + half_c * 0.94
    te_y = mid_y - half_c * 1.04
    return le_y, te_y


# ---------------------------------------------------------------------------
# Main 4K photoreal skin synthesizer
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, texture_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("[mk14-skin] Loading 4K baked geometry buffers...")
    pos = np.load(cache / "pos.npy") - 10.0
    nrm = np.load(cache / "nrm.npy") * 2.0 - 1.0
    tag_raw = np.load(cache / "tag.npy")
    H, W = pos.shape[:2]

    nlen = np.maximum(1e-5, np.linalg.norm(nrm, axis=2, keepdims=True))
    nrm /= nlen

    X = pos[:, :, 0]
    Y = pos[:, :, 1]
    Z = pos[:, :, 2]
    absX = np.abs(X)
    Nx = nrm[:, :, 0]
    Nz = nrm[:, :, 2]
    tag = np.rint(tag_raw[:, :, 0] * 10.0).astype(np.uint8)
    # Tags: 0=fuselage, 1=wing/fillet/rad/details, 2=fabric_tail(rudder/elev),
    #       3=spinner, 4=canopy_frame, 5=flap/aileron, 6=gear_door, 7=fin, 8=tailplane
    del pos, nrm, tag_raw, nlen

    raw_ao_path = cache / "ao_raw.png"
    ao_path = out / "spitfire_mk14_camo_ao.png"
    src_ao = raw_ao_path if raw_ao_path.exists() else ao_path
    if src_ao.exists():
        ao_2k = np.asarray(Image.open(src_ao).convert("L"), dtype=np.float32) / 255.0
        ao_4k = np.asarray(
            Image.fromarray((ao_2k * 255.0).astype(np.uint8)).resize((W, H), Image.Resampling.BILINEAR),
            dtype=np.float32,
        ) / 255.0
    else:
        ao_4k = np.ones((H, W), dtype=np.float32)

    print("[mk14-skin] Generating multi-scale 3D noise & airflow fields...")
    n_broad = value_noise_3d(X, Y, Z, 1.35, 111)
    n_mid = value_noise_3d(X, Y, Z, 5.2, 222)
    n_fine = value_noise_3d(X, Y, Z, 28.0, 333)
    n_micro = value_noise_3d(X, Y, Z, 115.0, 444)
    n_ultra = value_noise_3d(X, Y, Z, 290.0, 666)
    n_stream = value_noise_3d(X * 6.5, Y * 0.55, Z * 6.5, 2.0, 777)
    n_stream_fine = value_noise_3d(X * 14.0, Y * 1.1, Z * 14.0, 2.2, 888)

    # =========================================================================
    # 1. CAMOUFLAGE BASE (RAF 2nd TAF Day Fighter Pattern A)
    # =========================================================================
    print("[mk14-skin] Painting mid-1944 RAF Day Fighter Scheme & No. 610 Sqn DW-D RB159...")
    plan_u, plan_v = (-5.8, 5.8), (-5.4, 5.0)
    side_u, side_v = (-5.4, 5.0), (-0.9, 1.9)
    camo_plan = build_camo_plan_mask(plan_u, plan_v)
    camo_stbd = build_camo_side_mask(+1, side_u, side_v)
    camo_port = build_camo_side_mask(-1, side_u, side_v)

    g_plan = sample_2d(camo_plan, X, Y, plan_u, plan_v)
    g_stbd = sample_2d(camo_stbd, Y, Z, side_u, side_v)
    g_port = sample_2d(camo_port, Y, Z, side_u, side_v)
    g_side = np.where(X >= 0.0, g_stbd, g_port)

    is_fuse_or_fin = (tag == 0) | (tag == 7) | ((tag == 2) & (absX < 0.22))
    w_side = np.where(is_fuse_or_fin, smoothstep(0.35, 0.72, np.abs(Nx)), 0.0)
    green_mask = g_plan * (1.0 - w_side) + g_side * w_side
    del g_plan, g_stbd, g_port, g_side

    # Upper vs Medium Sea Grey underside demarcation
    demarc_z = np.where(
        Y > 1.8,
        -0.24 - 0.04 * smoothstep(1.8, 4.1, Y),
        -0.26 - 0.04 * smoothstep(-1.0, -4.4, Y),
    ) + 0.024 * (n_broad - 0.5)
    lower_fuse_w = np.where(
        is_fuse_or_fin & (Y > -4.55),
        1.0 - smoothstep(demarc_z - 0.035, demarc_z + 0.035, Z),
        0.0,
    )
    is_wing_or_tail = (tag == 1) | (tag == 5) | (tag == 8) | ((tag == 2) & (absX >= 0.22))
    lower_wing_w = np.where(is_wing_or_tail, smoothstep(0.05, -0.22, Nz), 0.0)
    is_rad_or_chin = (tag == 1) & (
        ((absX < 0.24) & (Y > 2.10) & (Y < 3.65) & (Z < -0.28))
        | ((absX > 0.78) & (absX < 1.52) & (Y > -0.22) & (Y < 1.45) & (Z < -0.28) & (Nz < 0.35))
    )
    under_w = np.clip(np.maximum(lower_fuse_w, lower_wing_w), 0.0, 1.0)
    under_w = np.where(is_rad_or_chin | (tag == 6), 1.0, under_w)
    under_w = np.where((tag == 7) | ((tag == 2) & (absX < 0.22)), 0.0, under_w)

    upper_col = COL_OCEAN_GREY * (1.0 - green_mask[:, :, None]) + COL_DARK_GREEN * green_mask[:, :, None]
    albedo = upper_col * (1.0 - under_w[:, :, None]) + COL_MED_SEA_GREY * under_w[:, :, None]
    del upper_col

    # Gear door inner faces -> RAF Interior Grey-Green
    door_inner = (tag == 6) & (Nx * np.sign(X) < -0.25)
    albedo = np.where(door_inner[:, :, None], COL_BAY_GREEN, albedo)

    # Sky Type S Spinner (tag == 3)
    is_spinner = (tag == 3)
    albedo = np.where(is_spinner[:, :, None], COL_SKY, albedo)

    # 18-in Sky Type S rear fuselage tail band (Y in [-3.46, -3.00], ahead of tailplane)
    sky_band_w = np.where(
        (tag == 0),
        smoothstep(-3.475, -3.455, Y) * (1.0 - smoothstep(-3.015, -2.995, Y)),
        0.0,
    )
    albedo = albedo * (1.0 - sky_band_w[:, :, None]) + COL_SKY * sky_band_w[:, :, None]

    # =========================================================================
    # 2. JUNE 1944 D-DAY INVASION STRIPES (under-wing & under-fuselage below codes)
    # =========================================================================
    # 5 alternating 18-in (0.456 m) bands: White / Black / White / Black / White
    is_wing_skin = (tag == 1) & (absX > 0.45) & (Y > -0.20) & (Y < 2.55) & (Z > -0.45)

    # Underwing stripes: |X| in [1.50, 3.78] (outboard of symmetrical radiator baths, inboard of Type C roundel)
    wing_band_idx = np.floor((absX - 1.50) / 0.456).astype(np.int32)
    in_wing_stripe = ((tag == 1) | (tag == 5)) & (Nz < -0.22) & (absX >= 1.50) & (absX <= 3.78) & (Y > -0.25) & (Y < 2.55)
    wing_stripe_w = np.where(in_wing_stripe, smoothstep(1.50, 1.515, absX) * (1.0 - smoothstep(3.765, 3.78, absX)), 0.0)
    wing_is_white = (wing_band_idx % 2) == 0
    wing_stripe_col = np.where(wing_is_white[:, :, None], COL_RAF_WHITE, COL_STRIPE_BLK)
    albedo = albedo * (1.0 - wing_stripe_w[:, :, None]) + wing_stripe_col * wing_stripe_w[:, :, None]

    # Under-fuselage stripes: Y in [-2.98, -0.70] (ahead of Sky band), Z < -0.14 (cleanly below DW-D & roundel!)
    r_fuse_roundel = np.hypot(Y - (-1.78), Z - 0.08)
    fuse_band_idx = np.floor((Y - (-2.98)) / 0.456).astype(np.int32)
    in_fuse_stripe = (tag == 0) & (Z < -0.13) & (Y >= -2.98) & (Y <= -0.70) & (r_fuse_roundel > 0.45)
    fuse_stripe_w = np.where(
        in_fuse_stripe,
        smoothstep(-2.98, -2.965, Y) * (1.0 - smoothstep(-0.715, -0.70, Y)) * (1.0 - smoothstep(-0.155, -0.130, Z)),
        0.0,
    )
    fuse_is_white = (fuse_band_idx % 2) == 0
    fuse_stripe_col = np.where(fuse_is_white[:, :, None], COL_RAF_WHITE, COL_STRIPE_BLK)
    albedo = albedo * (1.0 - fuse_stripe_w[:, :, None]) + fuse_stripe_col * fuse_stripe_w[:, :, None]

    # =========================================================================
    # 3. YELLOW LE STRIPS, ROUNDELS, FIN FLASH, DW-D CODES, RB159 SERIAL & STENCILS
    # =========================================================================
    le_y, te_y = wing_le_te(absX)
    chord = np.maximum(0.15, le_y - te_y)
    c_frac = (le_y - Y) / chord

    # Yellow wing leading-edge fighter strips (4 in = 0.105 m deep, |X| in [2.02, 5.45])
    le_yellow_w = np.where(
        is_wing_skin,
        smoothstep(2.01, 2.04, absX)
        * (1.0 - smoothstep(5.40, 5.46, absX))
        * (1.0 - smoothstep(0.095, 0.112, le_y - Y))
        * smoothstep(-0.04, 0.0, le_y - Y),
        0.0,
    )
    albedo = albedo * (1.0 - le_yellow_w[:, :, None]) + COL_YELLOW * le_yellow_w[:, :, None]

    marking_mask = np.maximum.reduce([sky_band_w, wing_stripe_w, fuse_stripe_w, le_yellow_w]).astype(np.float32)

    def paint_disc(cx, cy, r_m, col, mask_cond):
        nonlocal albedo, marking_mask
        dist = np.hypot(X - cx, Y - cy)
        r_var = r_m + 0.0025 * (n_fine - 0.5)
        w = np.where(mask_cond, 1.0 - smoothstep(r_var - 0.006, r_var + 0.006, dist), 0.0)
        albedo = albedo * (1.0 - w[:, :, None]) + col * w[:, :, None]
        marking_mask = np.maximum(marking_mask, w)

    # Upper wing Type B roundels (56 in = 1.422 m diameter, blue + red 2:5)
    upper_wing = (tag == 1) & (Nz > 0.35) & (absX > 2.0) & (Y > 0.0) & (Y < 2.45)
    for sx in (-1.0, 1.0):
        paint_disc(sx * 3.35, 1.30, 0.711, COL_RAF_BLUE, upper_wing)
        paint_disc(sx * 3.35, 1.30, 0.284, COL_RAF_RED, upper_wing)

    # Lower wing Type C roundels (32 in = 0.813 m diameter, outboard of D-Day stripes at |X|=4.22)
    lower_wing = (tag == 1) & (Nz < -0.35) & (absX > 3.55) & (Y > 0.0) & (Y < 2.45)
    for sx in (-1.0, 1.0):
        paint_disc(sx * 4.22, 1.38, 0.406, COL_RAF_BLUE, lower_wing)
        paint_disc(sx * 4.22, 1.38, 0.203, COL_RAF_WHITE, lower_wing)
        paint_disc(sx * 4.22, 1.38, 0.152, COL_RAF_RED, lower_wing)

    # Fuselage Type C1 roundels (36 in = 0.914 m diameter, centred Y=-1.78, Z=+0.08)
    fuse_side = (tag == 0) & (np.abs(Nx) > 0.45) & (Y < -0.35) & (Y > -3.70)
    for r_m, col in (
        (0.457, COL_YELLOW),
        (0.406, COL_RAF_BLUE),
        (0.203, COL_RAF_WHITE),
        (0.152, COL_RAF_RED),
    ):
        r_var = r_m + 0.002 * (n_fine - 0.5)
        w = np.where(fuse_side, 1.0 - smoothstep(r_var - 0.005, r_var + 0.005, r_fuse_roundel), 0.0)
        albedo = albedo * (1.0 - w[:, :, None]) + col * w[:, :, None]
        marking_mask = np.maximum(marking_mask, w)

    # Fin flash Type C (24 x 24 in = 0.61 x 0.61 m on enlarged Griffon vertical fin: Y in [-4.50, -3.88], Z in [0.64, 1.25])
    fin_side = ((tag == 7) | ((tag == 2) & (absX < 0.22))) & (np.abs(Nx) > 0.45)
    ff_z = smoothstep(0.635, 0.648, Z) * (1.0 - smoothstep(1.245, 1.258, Z))
    ff_red = np.where(fin_side, ff_z * smoothstep(-4.160, -4.148, Y) * (1.0 - smoothstep(-3.888, -3.875, Y)), 0.0)
    ff_wht = np.where(fin_side, ff_z * smoothstep(-4.212, -4.200, Y) * (1.0 - smoothstep(-4.160, -4.148, Y)), 0.0)
    ff_blu = np.where(fin_side, ff_z * smoothstep(-4.492, -4.480, Y) * (1.0 - smoothstep(-4.212, -4.200, Y)), 0.0)
    for msk, col in ((ff_red, COL_RAF_RED), (ff_wht, COL_RAF_WHITE), (ff_blu, COL_RAF_BLUE)):
        albedo = albedo * (1.0 - msk[:, :, None]) + col * msk[:, :, None]
        marking_mask = np.maximum(marking_mask, msk)

    # Squadron codes DW-D (Sky Type S, cleanly above under-fuselage D-Day stripes at Z=+0.12) & serial RB159
    # Port reads left-to-right nose->tail (-0.70 -> -2.90); Starboard reads tail->nose (-2.80 -> -0.60)
    port_codes_img = rasterize_raf_string("DWD", [-0.74, -1.10, -2.44], 0.14, 0.50, 0.27, 0.085, side_u, side_v, ppm=240, mirror_u=True)
    stbd_codes_img = rasterize_raf_string("DDW", [-2.44, -1.10, -0.74], 0.14, 0.50, 0.27, 0.085, side_u, side_v, ppm=240, mirror_u=False)
    port_serial_img = rasterize_raf_string("RB159", [-2.68, -2.77, -2.86, -2.94, -3.03], 0.03, 0.18, 0.080, 0.022, side_u, side_v, ppm=240, mirror_u=True)
    stbd_serial_img = rasterize_raf_string("RB159", [-3.03, -2.94, -2.86, -2.77, -2.68], 0.03, 0.18, 0.080, 0.022, side_u, side_v, ppm=240, mirror_u=False)

    code_w = np.where(
        fuse_side & (X < 0.0),
        sample_2d(port_codes_img, Y, Z, side_u, side_v),
        np.where(fuse_side & (X >= 0.0), sample_2d(stbd_codes_img, Y, Z, side_u, side_v), 0.0),
    )
    serial_w = np.where(
        fuse_side & (X < 0.0),
        sample_2d(port_serial_img, Y, Z, side_u, side_v),
        np.where(fuse_side & (X >= 0.0), sample_2d(stbd_serial_img, Y, Z, side_u, side_v), 0.0),
    )
    code_eff = code_w * (0.91 + 0.07 * n_fine)
    albedo = albedo * (1.0 - code_eff[:, :, None]) + COL_SKY * code_eff[:, :, None]
    albedo = albedo * (1.0 - serial_w[:, :, None]) + COL_SERIAL_BLK * serial_w[:, :, None]
    marking_mask = np.maximum(marking_mask, np.maximum(code_w, serial_w))
    del port_codes_img, stbd_codes_img, port_serial_img, stbd_serial_img, code_w, code_eff, serial_w

    # Operational stencils:
    # (a) Wing walkway boundary line + NO STEP stencil on both inboard wing roots
    upper_inboard = (tag == 1) & (Nz > 0.45) & (absX > 0.48) & (absX < 4.55)
    walk_line_x = np.exp(-((absX - 1.20) / 0.010) ** 2) * smoothstep(0.24, 0.26, c_frac) * (1.0 - smoothstep(0.95, 0.99, c_frac))
    walk_line_spar = np.exp(-((c_frac - 0.25) / 0.0055) ** 2) * smoothstep(0.55, 0.58, absX) * (1.0 - smoothstep(1.20, 1.22, absX))
    walk_w = np.where(upper_inboard, np.clip(walk_line_x + walk_line_spar, 0.0, 1.0), 0.0)
    albedo = albedo * (1.0 - 0.78 * walk_w[:, :, None]) + COL_WALKWAY * (0.78 * walk_w[:, :, None])

    no_step_img = rasterize_no_step_wing((0.50, 1.25), (-0.10, 0.95), ppm=260)
    no_step_w = np.where(
        upper_inboard & (absX > 0.65) & (absX < 1.18) & (Y > 0.20) & (Y < 0.75),
        sample_2d(no_step_img, absX, Y, (0.50, 1.25), (-0.10, 0.95)),
        0.0,
    )
    albedo = albedo * (1.0 - 0.75 * no_step_w[:, :, None]) + COL_WALKWAY * (0.75 * no_step_w[:, :, None])
    del no_step_img

    # (b) Underwing wheel-well bay grime rim (omits First-Aid red cross so it does not crowd DW-D)
    lower_inboard = (tag == 1) & (Nz < -0.55) & (absX > 0.55) & (absX < 2.10) & (Y > 1.40) & (Y < 2.30)
    ww_circ = 1.0 - smoothstep(0.285, 0.320, np.hypot(absX - 1.54, Y - 1.875))
    ww_trough = (
        smoothstep(0.62, 0.66, absX)
        * (1.0 - smoothstep(1.38, 1.44, absX))
        * (1.0 - smoothstep(0.09, 0.125, np.abs(Y - (1.765 + 0.14 * (absX - 0.64)))))
    )
    wheel_well = np.where(lower_inboard, np.clip(np.maximum(ww_circ, ww_trough), 0.0, 1.0), 0.0)
    albedo = albedo * (1.0 - 0.65 * wheel_well[:, :, None]) + COL_WHEEL_WELL * (0.65 * wheel_well[:, :, None])

    # =========================================================================
    # 4. OPERATIONAL PATINA: SUN-CHALKING, PANEL TONING & MOTTLING
    # =========================================================================
    print("[mk14-skin] Applying 2nd TAF sun-chalking, sheet-aligned panel toning & airflow mottling...")
    fuse_bins = np.searchsorted(
        np.array([-4.00, -3.46, -2.95, -2.25, -1.55, -0.85, -0.15, 0.95, 1.45, 2.05, 2.75, 3.45, 4.05], dtype=np.float32),
        Y,
    )
    fuse_z_bins = np.searchsorted(np.array([-0.20, 0.10, 0.42], dtype=np.float32), Z)
    wing_x_bins = np.searchsorted(
        np.array([0.80, 1.24, 1.75, 2.30, 2.95, 3.65, 4.35, 4.95], dtype=np.float32), absX
    )
    wing_c_bins = np.searchsorted(np.array([0.25, 0.48, 0.72], dtype=np.float32), c_frac)
    side_sign = np.where(X >= 0.0, 1, 2)

    panel_id = np.where(
        tag == 0,
        fuse_bins * 17 + fuse_z_bins * 5 + side_sign * 3,
        wing_x_bins * 19 + wing_c_bins * 7 + side_sign * 3 + tag.astype(np.int32) * 41,
    )
    panel_hash = ((panel_id * 1103515245 + 12345) & 0x7FFF).astype(np.float32) / 32767.0
    panel_tone = 0.95 + 0.10 * panel_hash

    mottle = (
        0.93
        + 0.095 * n_broad
        + 0.055 * (n_mid - 0.5)
        + 0.032 * (n_fine - 0.5)
        + 0.035 * (n_stream - 0.5)
    )
    albedo *= (panel_tone * mottle)[:, :, None]

    up_exposure = np.clip(Nz, 0.0, 1.0) * (1.0 - under_w)
    side_exposure = np.clip(np.abs(Nx), 0.0, 1.0) * (1.0 - under_w) * 0.45
    chalk_factor = (up_exposure + side_exposure * 0.55) * (0.08 + 0.09 * n_broad + 0.04 * (n_stream - 0.5))
    chalk_factor = np.clip(chalk_factor * (1.0 + 0.42 * marking_mask), 0.0, 0.25)
    albedo = albedo * (1.0 - chalk_factor[:, :, None]) + (COL_CHALK * (0.76 + 0.16 * n_mid[:, :, None])) * chalk_factor[:, :, None]

    n_rain = value_noise_3d(X * 4.0, Y * 11.0, Z * 1.4, 2.1, 909)
    rain_streak = np.where(
        (tag == 0) & (np.abs(Nx) > 0.40) & (Z < 0.65) & (Z > -0.45),
        smoothstep(0.56, 0.80, n_rain) * (0.04 + 0.07 * smoothstep(0.55, -0.25, Z)),
        0.0,
    )
    albedo = albedo * (1.0 - rain_streak[:, :, None]) + (COL_DIRT * 0.55) * rain_streak[:, :, None]

    under_dust = under_w * np.clip(-Nz, 0.0, 1.0) * (0.04 + 0.06 * n_stream) * (1.0 - smoothstep(0.6, 3.2, absX) * 0.5)
    albedo = albedo * (1.0 - under_dust[:, :, None]) + COL_DIRT * under_dust[:, :, None]

    # =========================================================================
    # 5. 4K PHYSICAL RELIEF: PANEL LINES, DZUS FASTENERS, RIVETS & OIL-CANNING
    # =========================================================================
    print("[mk14-skin] Synthesizing 4K panel seams, Dzus fasteners, rivets & oil-canning...")
    height = np.zeros((H, W), dtype=np.float32)
    cavity = np.ones((H, W), dtype=np.float32)
    dzus_metal = np.zeros((H, W), dtype=np.float32)
    wear_edge_prox = np.zeros((H, W), dtype=np.float32)

    def add_groove(dist_m: np.ndarray, mask: np.ndarray, width_m: float, depth: float, cav: float, edge_wear: float = 0.0):
        g = np.where(mask, np.exp(-((dist_m / width_m) ** 2)), 0.0)
        height[:] -= g * depth
        cavity[:] *= 1.0 - g * cav
        if edge_wear > 0.0:
            ew = np.where(mask, np.exp(-((dist_m / (width_m * 3.6)) ** 2)) * edge_wear, 0.0)
            np.maximum(wear_edge_prox, ew, out=wear_edge_prox)

    is_fuse = (tag == 0)
    is_cowl = is_fuse & (Y > 1.95) & (Y < 4.14)
    is_aft_fuse = is_fuse & (Y < -0.15) & (Y > -4.35)

    for cy in (4.05, 3.45, 2.75, 2.05):
        add_groove(np.abs(Y - cy), is_fuse, 0.0028, 0.68, 0.42, edge_wear=0.95)
    for fy in (1.45, 0.95, -0.15, -0.85, -1.55, -2.25, -2.95, -3.46, -4.00):
        add_groove(np.abs(Y - fy), is_fuse, 0.0021, 0.36, 0.24, edge_wear=0.35 if fy > 0.0 else 0.15)
    add_groove(np.abs(Z - 0.42), is_cowl & (absX > 0.16), 0.0026, 0.62, 0.38, edge_wear=0.90)
    add_groove(np.abs(Z - 0.10), is_cowl, 0.0026, 0.62, 0.38, edge_wear=0.85)
    add_groove(np.abs(Z + 0.20), is_cowl, 0.0024, 0.55, 0.34, edge_wear=0.70)
    add_groove(absX, is_cowl & (Z > 0.32), 0.0024, 0.52, 0.30, edge_wear=0.75)

    add_groove(np.abs(Z - 0.20), is_aft_fuse, 0.0020, 0.28, 0.18)
    add_groove(np.abs(Z + 0.24), is_aft_fuse, 0.0020, 0.28, 0.18)

    radio_edge = np.minimum(
        np.minimum(np.abs(Y + 2.25), np.abs(Y + 1.55)) + np.where((Z > -0.21) & (Z < 0.19), 0.0, 1.0),
        np.minimum(np.abs(Z + 0.20), np.abs(Z - 0.18)) + np.where((Y > -2.26) & (Y < -1.54), 0.0, 1.0),
    )
    add_groove(radio_edge, is_fuse & (X < -0.10), 0.0024, 0.52, 0.34, edge_wear=0.65)

    door_edge = np.minimum(
        np.minimum(np.abs(Y + 0.02), np.abs(Y - 0.46)) + np.where((Z > 0.12) & (Z < 0.48), 0.0, 1.0),
        np.minimum(np.abs(Z - 0.13), np.abs(Z - 0.47)) + np.where((Y > -0.03) & (Y < 0.47), 0.0, 1.0),
    )
    add_groove(door_edge, is_fuse & (X < -0.20), 0.0025, 0.60, 0.40, edge_wear=1.0)

    filler_d = np.hypot(X, Y - 1.44)
    add_groove(np.abs(filler_d - 0.048), is_fuse & (Z > 0.47), 0.0024, 0.55, 0.38, edge_wear=0.90)

    # Cowling Dzus fasteners
    dzus_d = np.full((H, W), 1.0, dtype=np.float32)
    theta = np.arctan2(Z - 0.12, X)
    arc_s = theta * 0.42
    arc_mod = np.abs(((arc_s + 0.055) % 0.11) - 0.055)
    for cy in (4.05, 3.45, 2.75, 2.05):
        dy_fast = np.minimum(np.abs(Y - (cy - 0.022)), np.abs(Y - (cy + 0.022)))
        dzus_d = np.minimum(dzus_d, np.hypot(dy_fast, arc_mod))
    y_mod = np.abs(((Y + 0.055) % 0.11) - 0.055)
    for cz in (0.42, 0.10, -0.20):
        dz_fast = np.minimum(np.abs(Z - (cz - 0.022)), np.abs(Z - (cz + 0.022)))
        dzus_d = np.minimum(dzus_d, np.hypot(y_mod, dz_fast))
    dzus_ring = np.where(is_cowl, np.exp(-((dzus_d - 0.0068) / 0.0016) ** 2), 0.0)
    dzus_center = np.where(is_cowl, 1.0 - smoothstep(0.0048, 0.0072, dzus_d), 0.0)
    dzus_halo = np.where(is_cowl, 1.0 - smoothstep(0.007, 0.015, dzus_d), 0.0)
    height[:] -= dzus_ring * 0.42
    height[:] += dzus_center * 0.12
    cavity[:] *= 1.0 - dzus_ring * 0.35
    dzus_metal = np.maximum(dzus_metal, np.clip(dzus_center * 0.80 + dzus_halo * smoothstep(0.54, 0.72, n_micro) * 0.65, 0.0, 1.0))

    # Wing panel lines & E-wing gun bays
    is_wing = (tag == 1) & (absX > 0.44) & (Y > -0.15) & (Y < 2.50) & (Z > -0.45)
    add_groove(np.abs(absX - 0.58), is_wing & (Y > -0.10) & (Y < 2.20), 0.0024, 0.52, 0.34, edge_wear=0.82)
    add_groove(np.abs(c_frac - 0.25) * chord, is_wing & (absX < 5.15), 0.0022, 0.46, 0.28, edge_wear=0.22)
    add_groove(np.abs(c_frac - 0.72) * chord, is_wing & (absX < 5.05), 0.0022, 0.46, 0.28, edge_wear=0.14)
    add_groove(np.abs(c_frac - 0.48) * chord, is_wing & (absX > 1.25) & (absX < 4.50), 0.0019, 0.34, 0.20, edge_wear=0.10)
    for wx in (0.80, 1.24, 1.75, 2.30, 2.95, 3.65, 4.35, 4.95):
        ew = 0.28 if wx in (0.80, 1.24) else (0.18 if wx in (1.75, 2.30) else 0.06)
        add_groove(np.abs(absX - wx), is_wing & (c_frac > 0.06) & (c_frac < 0.94), 0.0020, 0.38, 0.22, edge_wear=ew)
    # E-wing gun-bay access hatches (inboard .50 M2 at |X|=1.15, outboard 20 mm at |X|=2.30)
    for x0, x1, c0, c1 in (
        (0.95, 1.40, 0.26, 0.62),
        (2.06, 2.58, 0.26, 0.71),
    ):
        in_x = (absX > x0 - 0.01) & (absX < x1 + 0.01)
        in_c = (c_frac > c0 - 0.01) & (c_frac < c1 + 0.01)
        edge_d = np.minimum(
            np.minimum(np.abs(absX - x0), np.abs(absX - x1)) + np.where(in_c, 0.0, 1.0),
            np.minimum(np.abs(c_frac - c0), np.abs(c_frac - c1)) * chord + np.where(in_x, 0.0, 1.0),
        )
        add_groove(edge_d, is_wing, 0.0024, 0.58, 0.36, edge_wear=0.45)

    height[:] -= wheel_well * 0.75
    cavity[:] *= 1.0 - wheel_well * 0.60

    # Paint-over-rivets (aft fuselage domed + wing flush)
    riv_arc = np.abs(((arc_s + 0.019) % 0.038) - 0.019)
    riv_fuse_d = np.full((H, W), 1.0, dtype=np.float32)
    for fy in (-0.15, -0.85, -1.55, -2.25, -2.95, -3.46, -4.00):
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Y - (fy - 0.016)), riv_arc))
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Y - (fy + 0.016)), riv_arc))
    riv_y_long = np.abs(((Y + 0.020) % 0.040) - 0.020)
    for rz in (0.40, 0.20, -0.02, -0.24):
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Z - rz), riv_y_long))
    riv_domed_fuse = np.where(is_aft_fuse, 1.0 - smoothstep(0.0024, 0.0042, riv_fuse_d), 0.0)
    height[:] += riv_domed_fuse * 0.17
    cavity[:] *= 1.0 - riv_domed_fuse * 0.08

    riv_y = np.abs(((Y + 0.019) % 0.038) - 0.019)
    riv_x = np.abs(((absX + 0.019) % 0.038) - 0.019)
    riv_wing_d = np.minimum(
        np.hypot(np.abs((c_frac - 0.25) * chord) - 0.015, riv_x),
        np.hypot(np.abs((c_frac - 0.72) * chord) - 0.015, riv_x),
    )
    riv_wing_d = np.minimum(riv_wing_d, np.hypot(np.abs((c_frac - 0.48) * chord) - 0.014, riv_x))
    for wx in (0.80, 1.24, 1.75, 2.30, 2.95, 3.65, 4.35, 4.95):
        riv_wing_d = np.minimum(riv_wing_d, np.hypot(np.abs(absX - (wx + 0.014)), riv_y))
        riv_wing_d = np.minimum(riv_wing_d, np.hypot(np.abs(absX - (wx - 0.014)), riv_y))
    riv_wing = np.where(is_wing & (c_frac > 0.08) & (c_frac < 0.90), 1.0 - smoothstep(0.0020, 0.0038, riv_wing_d), 0.0)
    height[:] += np.where(c_frac < 0.25, -riv_wing * 0.09, riv_wing * 0.13)
    cavity[:] *= 1.0 - riv_wing * 0.07

    # Fabric-covered rudder & elevator rib tapes (tag == 2)
    is_fabric = (tag == 2)
    rib_coord = np.where(absX < 0.22, Z, absX)
    rib_phase = (rib_coord % 0.105) / 0.105
    fabric_sag = -0.26 * np.sin(math.pi * rib_phase)
    rib_tape = 0.20 * np.exp(-((np.minimum(rib_phase, 1.0 - rib_phase) / 0.072) ** 2))
    height[:] += np.where(is_fabric, fabric_sag + rib_tape, 0.0)
    cavity[:] *= np.where(is_fabric, 1.0 - 0.08 * np.sin(math.pi * rib_phase), 1.0)
    add_groove(np.abs(Z - 0.90), tag == 7, 0.0022, 0.38, 0.22)
    add_groove(np.abs(Y + 4.10), tag == 8, 0.0022, 0.40, 0.22)

    # Spinner seam & fasteners (tag == 3)
    add_groove(np.abs(Y - 4.21), is_spinner, 0.0025, 0.55, 0.34, edge_wear=0.65)
    sp_fast = np.where(is_spinner, 1.0 - smoothstep(0.0045, 0.0070, np.hypot(Y - 4.235, arc_mod)), 0.0)
    height[:] -= sp_fast * 0.35
    cavity[:] *= 1.0 - sp_fast * 0.26
    dzus_metal = np.maximum(dzus_metal, sp_fast * 0.55)

    # Stressed-skin oil-canning
    is_metal_skin = (tag == 0) | (tag == 1) | (tag == 5) | (tag == 7) | (tag == 8)
    oil_can = (
        np.sin(Y * 9.0 + n_broad * 3.1) * np.sin((absX + Z) * 10.5 + n_mid * 2.4) * 0.068
        + (n_mid - 0.5) * 0.055
        + (n_micro - 0.5) * 0.016
    )
    height[:] += np.where(is_metal_skin, oil_can, (n_micro - 0.5) * 0.028)

    h_img = Image.fromarray(np.uint8(np.clip((height * 0.28 + 0.5) * 255.0, 0, 255)))
    h_smooth = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.65)), dtype=np.float32) / 255.0
    dy, dx = np.gradient(h_smooth)
    strength = 2.9
    nx = -dx * strength
    ny = +dy * strength
    nz = np.ones_like(nx)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    normal_rgb = np.stack([nx * inv_len, ny * inv_len, nz * inv_len], axis=-1)
    normal_u8 = np.uint8(np.clip((normal_rgb * 0.5 + 0.5) * 255.0, 0, 255))
    del h_img, h_smooth, dx, dy, nx, ny, nz, inv_len, normal_rgb, height

    # =========================================================================
    # 6. OPERATIONAL WEATHERING: GRIFFON EXHAUST SOOT, CANNON CORDITE, CHIPPING & OIL
    # =========================================================================
    print("[mk14-skin] Applying Griffon 65 exhaust plumes, cannon cordite, chipping & oil streaks...")
    roughness = np.where(
        is_fabric,
        0.72 + 0.07 * n_broad + 0.04 * (n_mid - 0.5),
        0.51
        + 0.11 * up_exposure * (0.55 + 0.45 * n_broad)
        + 0.07 * (n_broad - 0.5)
        + 0.05 * (n_stream - 0.5)
        + 0.05 * (panel_hash - 0.5),
    ).astype(np.float32)
    roughness -= np.where((tag == 0) & (Y > 1.95), 0.05, 0.0)
    roughness -= np.where(is_wing & (c_frac < 0.18), 0.035, 0.0)
    roughness += 0.02 * marking_mask * up_exposure
    metallic = np.full((H, W), 0.025, dtype=np.float32)

    # Griffon 65 6-stub exhaust plumes (stubs at Y in [2.72, 3.82], Z ~ 0.27)
    ex_t = np.clip((3.84 - Y) / 4.35, 0.0, 1.0)
    ex_z_center = 0.265 - 0.30 * (ex_t ** 1.15)
    ex_half_h = 0.062 + 0.21 * (ex_t ** 0.82)
    in_ex_y = smoothstep(3.88, 3.62, Y) * (1.0 - smoothstep(-0.10, -0.95, Y))
    on_ex_zone = ((tag == 0) | (tag == 1)) & (absX > 0.20) & (absX < 0.92) & (Y < 3.90) & (Y > -1.00)
    dz_ex = (Z - ex_z_center) / ex_half_h
    ex_turbulence = 0.80 + 0.34 * n_stream + 0.16 * (n_fine - 0.5)

    stub_blast = np.zeros((H, W), dtype=np.float32)
    for sy in (3.78, 3.57, 3.36, 3.15, 2.94, 2.73):
        ds = smoothstep(sy + 0.04, sy - 0.04, Y) * (1.0 - smoothstep(sy - 0.24, sy - 0.55, Y))
        z_s = np.exp(-(((Z - (0.265 - 0.03 * np.clip((sy - Y) / 0.4, 0, 1))) / 0.052) ** 2))
        stub_blast = np.maximum(stub_blast, ds * z_s)

    soot_halo = np.where(
        on_ex_zone,
        in_ex_y * np.exp(-0.55 * dz_ex * dz_ex) * (1.0 - 0.46 * ex_t) * ex_turbulence * 0.74,
        0.0,
    )
    soot_halo = np.clip(soot_halo, 0.0, 0.70)
    soot_dark = np.where(
        on_ex_zone,
        np.maximum(
            in_ex_y * np.exp(-1.45 * dz_ex * dz_ex) * (1.0 - 0.45 * ex_t) * ex_turbulence * 0.84,
            stub_blast * 0.72,
        ),
        0.0,
    )
    soot_dark = np.clip(soot_dark, 0.0, 0.80)
    soot_lead = np.where(
        on_ex_zone,
        smoothstep(3.60, 2.95, Y) * (1.0 - smoothstep(0.25, -0.55, Y))
        * np.exp(-5.8 * dz_ex * dz_ex) * ex_turbulence * 0.38,
        0.0,
    )
    soot_lead = np.clip(soot_lead, 0.0, 0.36)

    albedo = albedo * (1.0 - soot_halo[:, :, None]) + COL_SOOT_BROWN * soot_halo[:, :, None]
    albedo = albedo * (1.0 - soot_dark[:, :, None]) + COL_SOOT_DARK * soot_dark[:, :, None]
    albedo = albedo * (1.0 - soot_lead[:, :, None]) + COL_SOOT_LEAD * soot_lead[:, :, None]
    soot_total = np.clip(soot_halo * 0.6 + soot_dark + soot_lead * 0.5, 0.0, 1.0)
    roughness = np.maximum(roughness, 0.52 + 0.42 * soot_total)

    # E-wing gun cordite streaks: 20 mm Hispano at |X|=2.30, .50 cal M2 at |X|=1.15
    cordite = np.zeros((H, W), dtype=np.float32)
    for gx, reach, strength_g in ((2.30, 0.78, 0.38), (1.15, 0.55, 0.28)):
        d_aft = le_y - Y
        in_trail = smoothstep(0.0, 0.04, d_aft) * (1.0 - smoothstep(reach * 0.32, reach, d_aft))
        w_lat = np.exp(-((absX - gx) / (0.040 + 0.055 * np.clip(d_aft / reach, 0.0, 1.0))) ** 2)
        cordite = np.maximum(cordite, np.where(is_wing, in_trail * w_lat * strength_g * (0.65 + 0.55 * n_stream_fine), 0.0))
    albedo = albedo * (1.0 - cordite[:, :, None]) + COL_SOOT_DARK * cordite[:, :, None]
    roughness = np.maximum(roughness, 0.52 + 0.38 * cordite)

    # Wing-root boot dirt & two-stage aluminium chipping
    port_root = (tag == 1) & (Nz > 0.30) & (X < -0.42) & (X > -1.24) & (Y > 0.0) & (Y < 1.40)
    stbd_root = (tag == 1) & (Nz > 0.30) & (X > 0.42) & (X < 1.18) & (Y > 0.03) & (Y < 1.24)
    root_falloff = (1.0 - smoothstep(0.50, 1.16, absX)) * smoothstep(0.01, 0.33, Y) * (1.0 - smoothstep(0.87, 1.33, Y))
    fillet_hug = np.exp(-((absX - 0.58) / 0.14) ** 2) * smoothstep(-0.01, 0.27, Y) * (1.0 - smoothstep(1.00, 1.40, Y))
    dirt_w = np.where(
        port_root,
        np.clip((root_falloff * 0.38 + fillet_hug * 0.24) * (0.55 + 0.55 * n_mid + 0.25 * n_stream), 0.0, 0.55),
        np.where(stbd_root, root_falloff * 0.18 * (0.5 + 0.5 * n_mid), 0.0),
    )
    albedo = albedo * (1.0 - dirt_w[:, :, None]) + COL_DIRT * dirt_w[:, :, None]
    roughness = np.clip(roughness + 0.20 * dirt_w, 0.16, 0.96)

    chip_grain = 0.35 * n_fine + 0.42 * n_micro + 0.23 * n_ultra
    chip_cluster = smoothstep(0.42, 0.74, n_mid * 0.70 + n_broad * 0.30)
    root_bias = np.clip(fillet_hug * 0.82 + root_falloff * 0.36, 0.0, 1.0)
    chip_root = np.where(
        port_root,
        smoothstep(0.68, 0.78, chip_grain + 0.08 * root_bias) * root_bias * (0.35 + 0.45 * chip_cluster),
        np.where(stbd_root, smoothstep(0.73, 0.82, chip_grain) * root_bias * 0.30, 0.0),
    )
    chip_panel = np.where(
        wear_edge_prox > 0.05,
        smoothstep(0.62, 0.74, chip_grain + 0.06 * wear_edge_prox) * wear_edge_prox * chip_cluster * 0.78,
        0.0,
    )
    chip_cowl = dzus_metal * smoothstep(0.46, 0.68, 0.5 * n_fine + 0.5 * n_micro) * (0.45 + 0.55 * chip_cluster)
    inboard_wash = 1.0 - 0.45 * smoothstep(1.6, 4.5, absX)
    chip_le = np.where(
        is_wing & (c_frac < 0.038) & (absX > 0.58) & (absX < 5.38),
        smoothstep(0.62, 0.73, chip_grain) * (1.0 - c_frac / 0.038) * inboard_wash * (0.5 + 0.5 * chip_cluster) * 0.72,
        0.0,
    )
    blister_ring = np.exp(-(((np.hypot((absX - 2.30) / 0.14, (Y - 1.78) / 0.35)) - 0.95) / 0.22) ** 2)
    chip_blister = np.where(
        is_wing & (Nz > 0.25),
        smoothstep(0.65, 0.76, chip_grain) * blister_ring * chip_cluster * 0.60,
        0.0,
    )
    chip_door = np.where(
        (tag == 0) & (X < -0.28) & (Y > -0.05) & (Y < 0.52) & (Z > 0.10) & (Z < 0.48),
        smoothstep(0.66, 0.76, chip_grain + 0.08 * wear_edge_prox) * (0.35 + 0.65 * wear_edge_prox) * (0.45 + 0.55 * chip_cluster),
        0.0,
    )

    chips_raw = np.maximum.reduce([chip_root, chip_panel, chip_cowl, chip_le, chip_blister, chip_door])
    primer_halo = np.clip(smoothstep(0.24, 0.52, chips_raw) * (1.0 - smoothstep(0.46, 0.70, chips_raw)), 0.0, 0.55)
    chips_metal = np.clip(smoothstep(0.42, 0.70, chips_raw), 0.0, 1.0)

    albedo = albedo * (1.0 - primer_halo[:, :, None]) + COL_PRIMER * primer_halo[:, :, None]
    albedo = albedo * (1.0 - chips_metal[:, :, None]) + COL_ALUMINIUM * chips_metal[:, :, None]
    metallic = np.clip(metallic + 0.85 * chips_metal, 0.0, 0.92)
    roughness = roughness * (1.0 - chips_metal) + 0.28 * chips_metal

    # Glossy engine oil, glycol & fuel stains
    is_belly = ((tag == 0) | (tag == 1)) & (Nz < -0.10) & (absX < 0.46) & (Y > -2.1) & (Y < 3.90) & (Z < -0.18)
    oil_streaks_fine = smoothstep(0.54, 0.76, n_stream * 0.60 + n_stream_fine * 0.40)
    belly_env = smoothstep(-2.0, 0.7, Y) * (1.0 - smoothstep(3.45, 3.85, Y)) * (1.0 - smoothstep(0.10, 0.42, absX))
    cowl_drip = np.zeros((H, W), dtype=np.float32)
    for dy0 in (3.45, 2.75, 2.05):
        cowl_drip = np.maximum(
            cowl_drip,
            smoothstep(dy0 + 0.03, dy0 - 0.02, Y) * (1.0 - smoothstep(dy0 - 0.25, dy0 - 0.95, Y)),
        )
    oil_belly = np.where(is_belly, np.clip((belly_env * 0.55 + cowl_drip * 0.42) * oil_streaks_fine, 0.0, 0.72), 0.0)

    is_rad_trail = (tag == 1) & (Nz < -0.25) & (absX > 0.78) & (absX < 1.50) & (Y > -0.35) & (Y < 0.75)
    oil_rad = np.where(
        is_rad_trail,
        smoothstep(0.50, 0.74, n_stream * 0.55 + n_stream_fine * 0.45) * (1.0 - smoothstep(0.25, 0.68, Y)) * 0.52,
        0.0,
    )
    oil_w = np.clip(np.maximum(oil_belly, oil_rad), 0.0, 0.72)
    albedo = albedo * (1.0 - oil_w[:, :, None]) + COL_OIL * oil_w[:, :, None]
    roughness = roughness * (1.0 - oil_w) + 0.21 * oil_w

    is_fuel_spill = is_fuse & (Z > 0.44) & (absX < 0.22) & (Y > 0.90) & (Y < 1.50)
    fuel_w = np.where(
        is_fuel_spill,
        np.exp(-((X / (0.045 + 0.06 * np.clip((1.44 - Y) / 0.50, 0.0, 1.0))) ** 2))
        * smoothstep(1.49, 1.41, Y)
        * (1.0 - smoothstep(1.07, 0.91, Y))
        * (0.45 + 0.55 * n_stream_fine)
        * 0.42,
        0.0,
    )
    albedo = albedo * (1.0 - fuel_w[:, :, None]) + COL_FUEL_STAIN * fuel_w[:, :, None]
    roughness = roughness * (1.0 - fuel_w) + 0.34 * fuel_w

    # Panel-line & AO crevice darkening
    cav_img = Image.fromarray(np.uint8(np.clip(cavity * 255.0, 0, 255)))
    cavity_s = np.asarray(cav_img.filter(ImageFilter.GaussianBlur(0.60)), dtype=np.float32) / 255.0
    del cav_img, cavity

    combined_ao = np.clip(ao_4k * cavity_s, 0.0, 1.0)
    albedo *= (0.74 + 0.26 * cavity_s)[:, :, None]
    albedo *= (0.84 + 0.16 * ao_4k)[:, :, None]
    roughness = np.clip(roughness + (1.0 - cavity_s) * 0.20, 0.15, 0.96)

    # =========================================================================
    # 7. SAVE 4K ALBEDO, 4K NORMAL, 2K ORM & 2K AO
    # =========================================================================
    print("[mk14-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "spitfire_mk14_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "spitfire_mk14_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "spitfire_mk14_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "spitfire_mk14_camo_ao.png", optimize=True)

    print(
        f"  [stats] upper-wing mean roughness: {roughness[upper_wing].mean():.3f}, "
        f"soot max: {soot_total.max():.2f}, chips >0.5 px: {int((chips_metal > 0.5).sum())}, "
        f"oil >0.2 px: {int((oil_w > 0.2).sum())}"
    )
    for fn in ("spitfire_mk14_paint_albedo.png", "spitfire_mk14_camo_normal.png",
               "spitfire_mk14_camo_orm.png", "spitfire_mk14_camo_ao.png"):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_spitfire_mk14_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
