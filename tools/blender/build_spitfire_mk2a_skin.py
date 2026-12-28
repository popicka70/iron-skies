"""4K photoreal PBR surface & paint synthesizer for the showcase Spitfire LF Mk IXc.

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`spitfire_camo_ao.png`) baked by `build_spitfire.py` and writes:

    <texture_dir>/spitfire_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/spitfire_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/spitfire_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/spitfire_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity:
    Supermarine Spitfire LF Mk IXc, serial MK392, codes JE-J
    Wing Commander J.E. 'Johnnie' Johnson, No. 144 (RCAF) Wing, 83 Group, 2nd TAF
    Late May 1944 (pre-D-Day: RAF Temperate Day Fighter Scheme without invasion stripes;
    SHAEF/AEAF invasion stripes were applied overnight 5/6 June 1944).
    Operational 2nd TAF weathering: weeks-to-months-old wartime finish (chalky sun-faded
    upper surfaces vs cleaner/oil-streaked undersides, weathered markings matched to
    surrounding paint roughness/wear, Merlin 66 exhaust plumes, panel-edge & Dzus chipping,
    paint-over-rivet micro-relief, and stressed-skin oil-canning).

Usage:
    python3 tools/blender/build_spitfire_skin.py <cache_dir> <texture_dir>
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

COL_DARK_GREEN = np.array([62, 74, 48], dtype=np.float32) / 255.0        # BS 381C 241 MAP Dark Green
COL_OCEAN_GREY = np.array([98, 79, 58], dtype=np.float32) / 255.0        # BS 381C 450 MAP Dark Earth (Battle of Britain 1940)
COL_MED_SEA_GREY = np.array([175, 184, 153], dtype=np.float32) / 255.0   # BS 381C 210 MAP Sky Type S undersides
COL_SKY = np.array([175, 184, 153], dtype=np.float32) / 255.0            # BS 381C 210 MAP Sky Type S
COL_YELLOW = np.array([190, 144, 42], dtype=np.float32) / 255.0          # BS 381C 356 ID Yellow (slightly weathered)
COL_RAF_RED = np.array([122, 44, 39], dtype=np.float32) / 255.0          # RAF Dull Red (roundel/fin, slightly chalked)
COL_RAF_BLUE = np.array([39, 50, 82], dtype=np.float32) / 255.0          # RAF Dull Blue (roundel/fin, slightly chalked)
COL_RAF_WHITE = np.array([198, 195, 185], dtype=np.float32) / 255.0      # Aged off-white insignia
COL_SERIAL_BLK = np.array([32, 33, 34], dtype=np.float32) / 255.0        # Matte black serial
COL_WALKWAY = np.array([34, 35, 34], dtype=np.float32) / 255.0           # Walkway stencil
COL_GUN_PATCH = np.array([132, 46, 38], dtype=np.float32) / 255.0        # Red doped fabric patch
COL_PRIMER = np.array([104, 114, 92], dtype=np.float32) / 255.0          # RAF grey-green zinc-chromate primer
COL_ALUMINIUM = np.array([154, 160, 164], dtype=np.float32) / 255.0      # Oxidized Alclad duralumin (specular carries glint)
COL_CHALK = np.array([154, 152, 144], dtype=np.float32) / 255.0          # Sun-chalked dusty upper-surface veil
COL_SOOT_DARK = np.array([26, 23, 21], dtype=np.float32) / 255.0         # Charcoal exhaust soot
COL_SOOT_BROWN = np.array([48, 39, 31], dtype=np.float32) / 255.0        # Warm burnt-carbon exhaust halo
COL_SOOT_LEAD = np.array([106, 98, 86], dtype=np.float32) / 255.0        # 100-octane TEL leaded-fuel core
COL_OIL = np.array([24, 21, 17], dtype=np.float32) / 255.0               # Dark engine oil/glycol
COL_FUEL_STAIN = np.array([38, 35, 28], dtype=np.float32) / 255.0        # Avgas / filler-cap stain
COL_DIRT = np.array([92, 83, 66], dtype=np.float32) / 255.0              # Airfield dust / boot grime
COL_WHEEL_WELL = np.array([58, 66, 54], dtype=np.float32) / 255.0        # Shaded Interior Grey-Green bay


# ---------------------------------------------------------------------------
# Fast deterministic 3D / 2D smooth value noise (NumPy, no SciPy needed)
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


# ---------------------------------------------------------------------------
# Authentic RAF Air Ministry squared-chamfer block glyphs (pure vector)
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

    if ch == "J":
        poly([
            (x1 - s, y0), (x1, y0), (x1, y1 - c), (x1 - c, y1),
            (x0 + c, y1), (x0, y1 - c), (x0, y1 - h * 0.34), (x0 + s, y1 - h * 0.34),
            (x0 + s, y1 - s), (x1 - s, y1 - s),
        ])
    elif ch == "E":
        rect(x0, y0, x0 + s, y1)
        rect(x0, y0, x1, y0 + s)
        rect(x0, ym - s * 0.5, x1 - s * 0.65, ym + s * 0.5)
        rect(x0, y1 - s, x1, y1)
    elif ch == "M":
        rect(x0, y0, x0 + s, y1)
        rect(x1 - s, y0, x1, y1)
        poly([
            (x0, y0), (x0 + s, y0), (xm + s * 0.35, ym + s * 0.4),
            (xm - s * 0.35, ym + s * 0.4),
        ])
        poly([
            (x1 - s, y0), (x1, y0), (xm + s * 0.35, ym + s * 0.4),
            (xm - s * 0.35, ym + s * 0.4),
        ])
        rect(xm - s * 0.4, ym - s * 0.1, xm + s * 0.4, ym + s * 0.55)
    elif ch == "K":
        rect(x0, y0, x0 + s, y1)
        poly([(x0 + s * 0.7, ym + s * 0.1), (x1 - s * 0.8, y0), (x1, y0), (x0 + s, ym + s * 0.7)])
        poly([(x0 + s * 0.9, ym - s * 0.2), (x0 + s * 1.4, ym - s * 0.5), (x1, y1), (x1 - s * 0.95, y1)])
    elif ch == "3":
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.5), (x1 - c * 0.6, ym),
            (x1, ym + c * 0.5), (x1, y1 - c), (x1 - c, y1), (x0, y1),
            (x0, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.45),
            (x0 + w * 0.28, ym + s * 0.45), (x0 + w * 0.28, ym - s * 0.45),
            (x1 - s, ym - s * 0.45), (x1 - s, y0 + s), (x0, y0 + s),
        ])
    elif ch == "9":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c), (x1 - c, y1),
            (x0 + c * 0.5, y1), (x0 + c * 0.5, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.4),
            (x0 + c, ym + s * 0.4), (x0, ym + s * 0.4 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.4], fill=0)
    elif ch == "Q":
        poly([(x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c)])
        draw.rectangle([x0 + s, y0 + s, x1 - s, y1 - s], fill=0)
        poly([(xm, ym + s * 0.6), (xm + s * 0.9, ym + s * 0.6), (x1, y1 + s * 0.3), (x1 - s, y1 + s * 0.3)])
    elif ch == "V":
        poly([(x0, y0), (x0 + s, y0), (xm + s * 0.25, y1), (xm - s * 0.25, y1)])
        poly([(x1, y0), (x1 - s, y0), (xm - s * 0.25, y1), (xm + s * 0.25, y1)])
    elif ch == "P":
        rect(x0, y0, x0 + s, y1)
        poly([(x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.2), (x1 - c, ym + s * 0.5), (x0, ym + s * 0.5)])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.5], fill=0)
    elif ch == "7":
        rect(x0, y0, x1, y0 + s)
        poly([(x1 - s * 1.1, y0 + s), (x1, y0 + s), (x0 + w * 0.45, y1), (x0 + w * 0.45 - s, y1)])
    elif ch == "5":
        rect(x0, y0, x1, y0 + s)
        rect(x0, y0, x0 + s, ym + s * 0.4)
        poly([(x0, ym - s * 0.5), (x1 - c, ym - s * 0.5), (x1, ym + c * 0.5), (x1, y1 - c), (x1 - c, y1), (x0, y1),
              (x0, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.45), (x0, ym + s * 0.45)])
    elif ch == "0":
        poly([(x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c)])
        draw.rectangle([x0 + s, y0 + s, x1 - s, y1 - s], fill=0)
    elif ch == "2":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.3),
            (x1 - c * 0.7, ym + s * 0.3), (x0 + s * 1.1, y1 - s), (x1, y1 - s), (x1, y1),
            (x0, y1), (x0, y1 - s * 0.8), (x1 - s, ym - s * 0.2), (x1 - s, y0 + s),
            (x0 + s, y0 + s), (x0 + s, y0 + h * 0.28), (x0, y0 + h * 0.28), (x0, y0 + c),
        ])


def rasterize_raf_string(
    text: str,
    y_centers_m: list[float],
    z_center_m: float,
    height_m: float,
    width_m: float,
    stroke_m: float,
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 240,
    mirror_u: bool = False,
) -> np.ndarray:
    """Rasterize RAF block characters into a side-view float mask [0, 1]."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)

    gw = int(round(width_m * ppm))
    gh = int(round(height_m * ppm))
    gs = max(2, int(round(stroke_m * ppm)))
    for ch, yc in zip(text, y_centers_m):
        if ch == " ":
            continue
        glyph = Image.new("L", (gw + 4, gh + 4), 0)
        gd = ImageDraw.Draw(glyph)
        draw_raf_glyph(gd, ch, 2, 2, gw, gh, gs, fill=255)
        if mirror_u:
            glyph = glyph.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        px = int(round((yc - u0) * ppm - (gw + 4) * 0.5))
        py = int(round((v1 - z_center_m) * ppm - (gh + 4) * 0.5))
        img.paste(glyph, (px, py), glyph)

    img = img.filter(ImageFilter.GaussianBlur(0.85))
    return np.asarray(img, dtype=np.float32) / 255.0


# ---------------------------------------------------------------------------
# Soft-edged 2D projection maps (camouflage pattern A + markings)
# ---------------------------------------------------------------------------


def build_camo_plan_mask(u_range=(-5.8, 5.8), v_range=(-5.4, 4.5), ppm=160) -> np.ndarray:
    """RAF Day Fighter Scheme Pattern A (Dark Green mask in [0, 1] over Ocean Grey)
    in top plan view (u = X starboard, v = Y nose), with ~3.8 cm feathered spray edges."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)

    def poly_m(pts):
        px = [((x - u0) * ppm, (v1 - y) * ppm) for x, y in pts]
        draw.polygon(px, fill=255)

    poly_m([
        (-0.55, 4.05), (0.55, 4.05), (0.55, 2.75), (0.25, 2.50),
        (-0.12, 2.44), (-0.55, 2.70),
    ])
    poly_m([
        (0.18, 2.28), (1.35, 2.28), (2.25, 2.12), (2.78, 1.48),
        (2.90, 0.50), (2.15, -0.18), (1.10, -0.45), (0.22, -0.45),
        (-0.08, 0.35), (-0.15, 1.45),
    ])
    poly_m([
        (3.65, 2.15), (4.65, 1.98), (5.55, 1.50), (5.75, 0.70),
        (5.45, 0.05), (4.75, -0.10), (4.25, 0.30), (3.85, 1.15),
    ])
    poly_m([
        (-1.45, 2.30), (-2.65, 2.18), (-3.55, 1.95), (-4.05, 1.35),
        (-3.65, 0.45), (-2.85, -0.25), (-1.75, -0.40), (-1.25, 0.35),
        (-1.05, 1.35),
    ])
    poly_m([
        (-4.85, 1.75), (-5.75, 1.45), (-5.75, 0.35), (-5.10, 0.15),
        (-4.75, 0.85),
    ])
    poly_m([
        (-0.55, -0.42), (0.55, -0.42), (0.55, -1.78), (0.15, -2.02),
        (-0.55, -1.68),
    ])
    poly_m([
        (-0.55, -2.95), (0.55, -2.95), (0.55, -3.95), (-0.55, -3.78),
    ])
    poly_m([
        (0.0, -3.75), (0.85, -3.75), (1.70, -4.35), (1.70, -5.35),
        (0.55, -5.35), (0.0, -4.80),
    ])
    poly_m([
        (-0.75, -3.80), (-1.70, -4.20), (-1.70, -5.30), (-1.05, -5.30),
        (-0.60, -4.70),
    ])

    img = img.filter(ImageFilter.GaussianBlur(0.038 * ppm))
    return np.asarray(img, dtype=np.float32) / 255.0


def build_camo_side_mask(side: int, u_range=(-5.4, 4.5), v_range=(-0.9, 1.8), ppm=180) -> np.ndarray:
    """RAF Day Fighter Pattern A Dark Green mask on fuselage & fin side elevation."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)

    def poly_m(pts):
        px = [((y - u0) * ppm, (v1 - z) * ppm) for y, z in pts]
        draw.polygon(px, fill=255)

    if side > 0:
        poly_m([(4.05, 0.90), (2.70, 0.90), (2.44, 0.22), (2.84, -0.35), (4.05, -0.35)])
        poly_m([(1.85, 0.95), (0.15, 1.15), (-0.42, 0.95), (-0.45, -0.35), (1.55, -0.35)])
        poly_m([(-0.45, 1.05), (-1.92, 0.95), (-2.18, 0.12), (-1.72, -0.40), (-0.52, -0.40)])
        poly_m([(-3.00, 0.95), (-4.05, 0.95), (-4.25, 0.10), (-3.72, -0.40), (-2.85, -0.40)])
        poly_m([(-4.42, 1.75), (-5.45, 1.75), (-5.45, 0.55), (-4.88, 0.45), (-4.52, 0.95)])
    else:
        poly_m([(4.05, 0.90), (2.70, 0.90), (2.57, 0.15), (3.12, -0.35), (4.05, -0.35)])
        poly_m([(1.15, 0.95), (-0.05, 1.15), (-0.45, 0.95), (-0.30, -0.35), (0.95, -0.35)])
        poly_m([(-0.48, 1.05), (-1.86, 0.95), (-1.98, 0.05), (-1.45, -0.40), (-0.45, -0.40)])
        poly_m([(-2.95, 0.95), (-3.95, 0.95), (-4.15, 0.12), (-3.58, -0.40), (-2.78, -0.40)])
        poly_m([(-4.38, 1.75), (-5.45, 1.75), (-5.45, 0.48), (-4.82, 0.48), (-4.50, 0.98)])

    img = img.filter(ImageFilter.GaussianBlur(0.036 * ppm))
    return np.asarray(img, dtype=np.float32) / 255.0


def sample_2d(
    img: np.ndarray, u: np.ndarray, v: np.ndarray, u_range: tuple[float, float], v_range: tuple[float, float]
) -> np.ndarray:
    """Bilinear sample of a 2D float32 mask."""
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


# ---------------------------------------------------------------------------
# Approximate Spitfire elliptical wing chord helper (for panel/spar lines)
# ---------------------------------------------------------------------------


def wing_le_te(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Smooth analytical approximation of MH434's elliptical wing LE and TE Y (m)."""
    t = np.clip(abs_x / 5.615, 0.0, 0.999)
    ell = np.sqrt(np.maximum(1e-4, 1.0 - t * t))
    mid_y = 0.96 + 0.36 * (t ** 2.2)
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

    print("[skin] Loading 4K baked geometry buffers...")
    pos = np.load(cache / "pos.npy") - 10.0          # (4096, 4096, 3) world XYZ metres
    nrm = np.load(cache / "nrm.npy") * 2.0 - 1.0     # (4096, 4096, 3) world normal
    tag_raw = np.load(cache / "tag.npy")             # (4096, 4096, 2) R=tag/10, G=valid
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
    # Tags: 0=fuselage, 1=wing/fillet/details, 2=fabric_tail, 3=spinner,
    #       4=canopy_frame, 5=flap/aileron, 6=gear_door, 7=fin, 8=tailplane
    del pos, nrm, tag_raw, nlen

    # Load raw 2K Cycles AO (prefer cached un-enriched ao_raw.png for idempotency!)
    raw_ao_path = cache / "ao_raw.png"
    ao_path = out / "spitfire_mk2a_camo_ao.png"
    src_ao = raw_ao_path if raw_ao_path.exists() else ao_path
    if src_ao.exists():
        ao_2k = np.asarray(Image.open(src_ao).convert("L"), dtype=np.float32) / 255.0
        ao_4k = np.asarray(
            Image.fromarray((ao_2k * 255.0).astype(np.uint8)).resize((W, H), Image.Resampling.BILINEAR),
            dtype=np.float32,
        ) / 255.0
    else:
        ao_4k = np.ones((H, W), dtype=np.float32)

    print("[skin] Generating multi-scale 3D noise & airflow-streak fields...")
    n_broad = value_noise_3d(X, Y, Z, 1.35, 101)
    n_mid = value_noise_3d(X, Y, Z, 5.2, 202)
    n_fine = value_noise_3d(X, Y, Z, 28.0, 303)
    n_micro = value_noise_3d(X, Y, Z, 115.0, 404)
    n_ultra = value_noise_3d(X, Y, Z, 290.0, 606)
    # Streamwise airflow noise (stretched along Y so rain/oil/grime trails naturally aft)
    n_stream = value_noise_3d(X * 6.5, Y * 0.55, Z * 6.5, 2.0, 707)
    n_stream_fine = value_noise_3d(X * 14.0, Y * 1.1, Z * 14.0, 2.2, 808)

    # =========================================================================
    # 1. CAMOUFLAGE BASE (RAF Day Fighter Pattern A: Dark Green / Ocean Grey / MSG)
    # =========================================================================
    print("[skin] Painting Battle of Britain 1940 Dark Earth / Dark Green / Sky & P7350 QV-K markings...")
    plan_u, plan_v = (-5.8, 5.8), (-5.6, 4.5)
    side_u, side_v = (-5.6, 4.5), (-0.9, 1.8)
    camo_plan = build_camo_plan_mask(plan_u, plan_v)
    camo_stbd = build_camo_side_mask(+1, side_u, side_v)
    camo_port = build_camo_side_mask(-1, side_u, side_v)

    g_plan = sample_2d(camo_plan, X, Y, plan_u, plan_v)
    g_stbd = sample_2d(camo_stbd, Y, Z, side_u, side_v)
    g_port = sample_2d(camo_port, Y, Z, side_u, side_v)
    g_side = np.where(X >= 0.0, g_stbd, g_port)

    is_fuse_or_fin = (tag == 0) | (tag == 7) | ((tag == 2) & (absX < 0.14))
    w_side = np.where(is_fuse_or_fin, smoothstep(0.35, 0.72, np.abs(Nx)), 0.0)
    green_mask = g_plan * (1.0 - w_side) + g_side * w_side
    del g_plan, g_stbd, g_port, g_side

    # Upper vs underside Medium Sea Grey demarcation
    demarc_z = np.where(
        Y > 1.5,
        -0.16 - 0.04 * smoothstep(1.5, 3.6, Y),
        -0.18 - 0.04 * smoothstep(-1.0, -4.68, Y),
    ) + 0.025 * (n_broad - 0.5)
    lower_fuse_w = np.where(
        is_fuse_or_fin & (Y > -4.95), 1.0 - smoothstep(demarc_z - 0.035, demarc_z + 0.035, Z), 0.0
    )
    is_wing_or_tail = (tag == 1) | (tag == 5) | (tag == 8) | ((tag == 2) & (absX >= 0.14))
    lower_wing_w = np.where(is_wing_or_tail, smoothstep(0.05, -0.22, Nz), 0.0)
    is_rad_or_chin = (tag == 1) & (
        ((absX < 0.22) & (Y > 1.65) & (Y < 2.95) & (Z < -0.35))
        | ((absX > 0.82) & (absX < 1.38) & (Y > -0.10) & (Y < 1.38) & (Z < -0.26) & (Nz < 0.35))
    )
    under_w = np.clip(np.maximum(lower_fuse_w, lower_wing_w), 0.0, 1.0)
    under_w = np.where(is_rad_or_chin | (tag == 6), 1.0, under_w)
    under_w = np.where((tag == 7) | ((tag == 2) & (absX < 0.14)), 0.0, under_w)

    upper_col = COL_OCEAN_GREY * (1.0 - green_mask[:, :, None]) + COL_DARK_GREEN * green_mask[:, :, None]
    albedo = upper_col * (1.0 - under_w[:, :, None]) + COL_MED_SEA_GREY * under_w[:, :, None]
    del upper_col

    # Sky Type S Spinner (tag == 3)
    is_spinner = (tag == 3)
    albedo = np.where(is_spinner[:, :, None], COL_SKY, albedo)

    # 18-in Sky Type S rear fuselage band (Y in [-3.70, -3.243], cleanly ahead of Tailplane LE -3.759)
    sky_band_w = np.where(
        (tag == 0),
        smoothstep(-3.715, -3.695, Y) * (1.0 - smoothstep(-3.253, -3.233, Y)),
        0.0,
    )
    albedo = albedo * (1.0 - sky_band_w[:, :, None]) + COL_SKY * sky_band_w[:, :, None]

    # Wing chord helpers (needed for markings, panels, and wear)
    le_y, te_y = wing_le_te(absX)
    chord = np.maximum(0.15, le_y - te_y)
    c_frac = (le_y - Y) / chord
    is_wing_skin = (tag == 1) & (absX > 0.45) & (Y > -0.45) & (Y < 2.25) & (Z > -0.32)

    # BoB 1940 Mk IIa: no yellow wing leading-edge stripe
    le_yellow_w = np.zeros((H, W), dtype=np.float32)

    # =========================================================================
    # 2. NATIONAL INSIGNIA, MK392 JE-J CODES, SERIAL & STENCILS
    #    Painted BEFORE operational sun-fading, mottling, panel-sheet toning,
    #    exhaust soot, chipping, and crevice grime so markings NEVER read like
    #    clean stickers pasted on top of weathered paint!
    # =========================================================================
    marking_mask = np.maximum(sky_band_w, le_yellow_w).astype(np.float32)

    def paint_disc(cx, cy, r_m, col, mask_cond):
        nonlocal albedo, marking_mask
        dist = np.hypot(X - cx, Y - cy)
        # Subtle paint-edge micro-variation (~2 mm) so rings don't look laser-cut
        r_var = r_m + 0.0025 * (n_fine - 0.5)
        w = np.where(mask_cond, 1.0 - smoothstep(r_var - 0.006, r_var + 0.006, dist), 0.0)
        albedo = albedo * (1.0 - w[:, :, None]) + col * w[:, :, None]
        marking_mask = np.maximum(marking_mask, w)

    # Upper wing Type B roundels (56 in = 1.422 m Ø, ratio 2:5)
    upper_wing = (tag == 1) & (Nz > 0.35) & (absX > 2.0) & (Y > -0.2) & (Y < 2.2)
    for sx in (-1.0, 1.0):
        paint_disc(sx * 3.35, 1.05, 0.711, COL_RAF_BLUE, upper_wing)
        paint_disc(sx * 3.35, 1.05, 0.284, COL_RAF_RED, upper_wing)

    # Lower wing Type C roundels (32 in = 0.813 m Ø, ratio 3:4:8)
    lower_wing = (tag == 1) & (Nz < -0.35) & (absX > 2.4) & (Y > -0.2) & (Y < 2.2)
    for sx in (-1.0, 1.0):
        paint_disc(sx * 3.55, 1.08, 0.406, COL_RAF_BLUE, lower_wing)
        paint_disc(sx * 3.55, 1.08, 0.203, COL_RAF_WHITE, lower_wing)
        paint_disc(sx * 3.55, 1.08, 0.152, COL_RAF_RED, lower_wing)

    # Fuselage Type C1 roundels (36 in = 0.914 m Ø, ratio 3:4:8:9, centered Y=-1.90, Z=+0.16)
    fuse_side = (tag == 0) & (np.abs(Nx) > 0.45) & (Y < -0.4) & (Y > -4.1)
    r_fuse = np.hypot(Y - (-1.90), Z - 0.16)
    for r_m, col in (
        (0.457, COL_YELLOW),
        (0.406, COL_RAF_BLUE),
        (0.203, COL_RAF_WHITE),
        (0.152, COL_RAF_RED),
    ):
        r_var = r_m + 0.002 * (n_fine - 0.5)
        w = np.where(fuse_side, 1.0 - smoothstep(r_var - 0.005, r_var + 0.005, r_fuse), 0.0)
        albedo = albedo * (1.0 - w[:, :, None]) + col * w[:, :, None]
        marking_mask = np.maximum(marking_mask, w)

    # Fin flash Type A/C on fixed vertical Fin ahead of sternpost (Y=-4.620, 24 in x 24 in = 0.61 m)
    fin_side = (tag == 7) & (np.abs(Nx) > 0.45)
    ff_z = smoothstep(0.675, 0.688, Z) * (1.0 - smoothstep(1.285, 1.298, Z))
    ff_red = np.where(fin_side, ff_z * smoothstep(-4.200, -4.190, Y) * (1.0 - smoothstep(-4.000, -3.990, Y)), 0.0)
    ff_wht = np.where(fin_side, ff_z * smoothstep(-4.400, -4.390, Y) * (1.0 - smoothstep(-4.200, -4.190, Y)), 0.0)
    ff_blu = np.where(fin_side, ff_z * smoothstep(-4.610, -4.600, Y) * (1.0 - smoothstep(-4.400, -4.390, Y)), 0.0)
    for msk, col in ((ff_red, COL_RAF_RED), (ff_wht, COL_RAF_WHITE), (ff_blu, COL_RAF_BLUE)):
        albedo = albedo * (1.0 - msk[:, :, None]) + col * msk[:, :, None]
        marking_mask = np.maximum(marking_mask, msk)

    # Squadron codes QV-K & serial P7350 (No. 19 Squadron, Battle of Britain 1940) — cleanly ahead of Sky band (-3.243)
    port_codes_img = rasterize_raf_string("QVK", [-0.90, -1.24, -2.56], 0.16, 0.60, 0.30, 0.095, side_u, side_v, ppm=240, mirror_u=True)
    stbd_codes_img = rasterize_raf_string("KQV", [-2.56, -1.24, -0.90], 0.16, 0.60, 0.30, 0.095, side_u, side_v, ppm=240, mirror_u=False)
    port_serial_img = rasterize_raf_string("P7350", [-2.78, -2.87, -2.96, -3.05, -3.14], 0.06, 0.21, 0.092, 0.025, side_u, side_v, ppm=240, mirror_u=True)
    stbd_serial_img = rasterize_raf_string("P7350", [-3.14, -3.05, -2.96, -2.87, -2.78], 0.06, 0.21, 0.092, 0.025, side_u, side_v, ppm=240, mirror_u=False)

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
    # Slight operational paint thinning/brush-out variation on hand-stencilled codes (90..98% opacity)
    code_eff = code_w * (0.91 + 0.07 * n_fine)
    albedo = albedo * (1.0 - code_eff[:, :, None]) + COL_SKY * code_eff[:, :, None]
    albedo = albedo * (1.0 - serial_w[:, :, None]) + COL_SERIAL_BLK * serial_w[:, :, None]
    marking_mask = np.maximum(marking_mask, np.maximum(code_w, serial_w))
    del port_codes_img, stbd_codes_img, port_serial_img, stbd_serial_img, code_w, code_eff, serial_w

    # Operational stencils:
    # (a) Wing walkway NO STEP black boundary line
    upper_inboard = (tag == 1) & (Nz > 0.45) & (absX > 0.48) & (absX < 4.55)
    walk_line_x = np.exp(-((absX - 1.20) / 0.010) ** 2) * smoothstep(0.24, 0.26, c_frac) * (1.0 - smoothstep(0.95, 0.99, c_frac))
    walk_line_spar = np.exp(-((c_frac - 0.25) / 0.0055) ** 2) * smoothstep(0.55, 0.58, absX) * (1.0 - smoothstep(1.20, 1.22, absX))
    walk_w = np.where(upper_inboard, np.clip(walk_line_x + walk_line_spar, 0.0, 1.0), 0.0)
    albedo = albedo * (1.0 - 0.78 * walk_w[:, :, None]) + COL_WALKWAY * (0.78 * walk_w[:, :, None])

    # (b) Red doped-fabric gun-muzzle patches on all 8 x .303 wing leading-edge ports (4 per wing)
    gun_patch = np.zeros((H, W), dtype=np.float32)
    for gx in (1.65, 2.05, 2.42, 2.85):
        d = np.maximum(np.abs(absX - gx) / 0.042, np.abs(le_y - Y) / 0.036)
        gun_patch = np.maximum(gun_patch, np.where(is_wing_skin, 1.0 - smoothstep(0.85, 1.05, d), 0.0))
    albedo = albedo * (1.0 - gun_patch[:, :, None]) + COL_GUN_PATCH * gun_patch[:, :, None]

    # (c) Red First-Aid cross stencil on port aft fuselage
    fa_mask = (tag == 0) & (X < -0.15) & (np.abs(Nx) > 0.5)
    fa_bg = np.where(fa_mask, 1.0 - smoothstep(0.032, 0.036, np.maximum(np.abs(Y + 2.60), np.abs(Z + 0.16))), 0.0)
    fa_cross = np.where(
        fa_mask,
        np.maximum(
            (1.0 - smoothstep(0.008, 0.010, np.abs(Y + 2.60))) * (1.0 - smoothstep(0.024, 0.027, np.abs(Z + 0.16))),
            (1.0 - smoothstep(0.008, 0.010, np.abs(Z + 0.16))) * (1.0 - smoothstep(0.024, 0.027, np.abs(Y + 2.60))),
        ),
        0.0,
    )
    albedo = albedo * (1.0 - fa_bg[:, :, None]) + COL_RAF_WHITE * fa_bg[:, :, None]
    albedo = albedo * (1.0 - fa_cross[:, :, None]) + COL_RAF_RED * fa_cross[:, :, None]

    # (d) Underwing wheel-well bay grime rim (physical recessed bay sits at |X|=1.54, Y=1.62)
    lower_inboard = (tag == 1) & (Nz < -0.55) & (absX > 0.55) & (absX < 2.10) & (Y > 1.15) & (Y < 2.05)
    ww_circ = 1.0 - smoothstep(0.285, 0.320, np.hypot(absX - 1.54, Y - 1.62))
    ww_trough = (
        smoothstep(0.62, 0.66, absX)
        * (1.0 - smoothstep(1.38, 1.44, absX))
        * (1.0 - smoothstep(0.09, 0.125, np.abs(Y - (1.51 + 0.14 * (absX - 0.64)))))
    )
    wheel_well = np.where(lower_inboard, np.clip(np.maximum(ww_circ, ww_trough), 0.0, 1.0), 0.0)
    albedo = albedo * (1.0 - 0.65 * wheel_well[:, :, None]) + COL_WHEEL_WELL * (0.65 * wheel_well[:, :, None])

    # =========================================================================
    # 3. OPERATIONAL PAINT PATINA: SUN-CHALKING, PANEL SHEET TONING & MOTTLING
    #    Applied UNIFORMLY across camo AND markings so roundels/codes fade,
    #    chalk, and break across sheet seams identically to surrounding paint!
    # =========================================================================
    print("[skin] Applying 2nd TAF sun-chalking, sheet-aligned panel toning & airflow mottling...")

    # Align panel IDs to ACTUAL structural frames/ribs/spars so tonal shifts happen
    # cleanly at real metal sheet boundaries (cowling panels, gun bays, wing ribs)!
    fuse_bins = np.searchsorted(
        np.array([-4.56, -4.18, -3.72, -3.24, -2.50, -1.75, -1.00, -0.25, 0.74, 1.12, 1.72, 2.40, 3.08, 3.42], dtype=np.float32),
        Y,
    )
    fuse_z_bins = np.searchsorted(np.array([-0.12, 0.18, 0.50], dtype=np.float32), Z)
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
    # Subtle ±5% sheet-to-sheet tone variation (visible in raking light, never patchwork)
    panel_tone = 0.95 + 0.10 * panel_hash

    # Multi-scale organic paint weathering + subtle streamwise rain/airflow streaks
    mottle = (
        0.93
        + 0.095 * n_broad
        + 0.055 * (n_mid - 0.5)
        + 0.032 * (n_fine - 0.5)
        + 0.035 * (n_stream - 0.5)
    )
    albedo *= (panel_tone * mottle)[:, :, None]

    # Sun-chalked, slightly desaturated upper surfaces vs cleaner/richer undersides!
    # Weeks-to-months of spring 1944 outdoor dispersal at Funtington/Ford lightly
    # chalked upper wings, top spine, and upper wing roundels (NOT stage-model bleached).
    up_exposure = np.clip(Nz, 0.0, 1.0) * (1.0 - under_w)
    side_exposure = np.clip(np.abs(Nx), 0.0, 1.0) * (1.0 - under_w) * 0.45
    chalk_factor = (up_exposure + side_exposure * 0.55) * (0.08 + 0.09 * n_broad + 0.04 * (n_stream - 0.5))
    # Markings (upper-wing roundels, fuselage roundel & codes, yellow LE) weather slightly
    # faster into matte chalk so they blend seamlessly with surrounding camo!
    chalk_factor = np.clip(chalk_factor * (1.0 + 0.42 * marking_mask), 0.0, 0.25)
    albedo = albedo * (1.0 - chalk_factor[:, :, None]) + (COL_CHALK * (0.76 + 0.16 * n_mid[:, :, None])) * chalk_factor[:, :, None]

    # Subtle vertical rain-grime & condensation streaks down vertical fuselage sides (ties roundel & JE-J into fuselage!)
    n_rain = value_noise_3d(X * 4.0, Y * 11.0, Z * 1.4, 2.1, 909)
    rain_streak = np.where(
        (tag == 0) & (np.abs(Nx) > 0.40) & (Z < 0.72) & (Z > -0.35),
        smoothstep(0.56, 0.80, n_rain) * (0.04 + 0.07 * smoothstep(0.65, -0.15, Z)),
        0.0,
    )
    albedo = albedo * (1.0 - rain_streak[:, :, None]) + (COL_DIRT * 0.55) * rain_streak[:, :, None]

    # Subtle cool-grey dust veil on undersides from grass/PSP airfield dispersal
    under_dust = under_w * np.clip(-Nz, 0.0, 1.0) * (0.04 + 0.06 * n_stream) * (1.0 - smoothstep(0.6, 3.2, absX) * 0.5)
    albedo = albedo * (1.0 - under_dust[:, :, None]) + COL_DIRT * under_dust[:, :, None]

    # =========================================================================
    # 4. 4K PHYSICAL RELIEF: TIGHT PANEL LINES, DZUS FASTENERS, PAINT-OVER-RIVETS,
    #    FABRIC RIB TAPES & STRESSED-SKIN OIL-CANNING
    # =========================================================================
    print("[skin] Synthesizing 4K tight panel seams, Dzus fasteners, paint-over-rivets & oil-canning...")
    height = np.zeros((H, W), dtype=np.float32)
    cavity = np.ones((H, W), dtype=np.float32)
    dzus_metal = np.zeros((H, W), dtype=np.float32)
    # Track proximity to removable/high-wear panel edges for realistic edge chipping!
    wear_edge_prox = np.zeros((H, W), dtype=np.float32)

    def add_groove(dist_m: np.ndarray, mask: np.ndarray, width_m: float, depth: float, cav: float, edge_wear: float = 0.0):
        g = np.where(mask, np.exp(-((dist_m / width_m) ** 2)), 0.0)
        height[:] -= g * depth
        cavity[:] *= 1.0 - g * cav
        if edge_wear > 0.0:
            ew = np.where(mask, np.exp(-((dist_m / (width_m * 3.6)) ** 2)) * edge_wear, 0.0)
            np.maximum(wear_edge_prox, ew, out=wear_edge_prox)

    # --- A. Fuselage panel lines & cowling seams (crisper, narrower than round 1!) ---
    is_fuse = (tag == 0)
    is_cowl = is_fuse & (Y > 1.70) & (Y < 3.46)
    is_aft_fuse = is_fuse & (Y < -0.25) & (Y > -4.68)

    # Removable Merlin cowling panel seams (crisp 2.8 mm gap, high edge-wear likelihood)
    for cy in (3.42, 3.08, 2.40, 1.72):
        add_groove(np.abs(Y - cy), is_fuse, 0.0028, 0.68, 0.42, edge_wear=0.95)
    # Fuel-tank deck & aft fuselage structural frame seams (tight flush lap seams)
    for fy in (1.12, 0.74, -0.25, -1.00, -1.75, -2.50, -3.24, -3.72, -4.18, -4.56):
        add_groove(np.abs(Y - fy), is_fuse, 0.0021, 0.36, 0.24, edge_wear=0.35 if fy > 0.0 else 0.15)
    # Cowling horizontal panel splits
    add_groove(np.abs(Z - 0.50), is_cowl & (absX > 0.16), 0.0026, 0.62, 0.38, edge_wear=0.90)
    add_groove(np.abs(Z - 0.18), is_cowl, 0.0026, 0.62, 0.38, edge_wear=0.85)
    add_groove(np.abs(Z + 0.12), is_cowl, 0.0024, 0.55, 0.34, edge_wear=0.70)
    add_groove(absX, is_cowl & (Z > 0.40), 0.0024, 0.52, 0.30, edge_wear=0.75)
    # Aft fuselage longitudinal longeron lap seams
    add_groove(np.abs(Z - 0.28), is_aft_fuse, 0.0020, 0.28, 0.18)
    add_groove(np.abs(Z + 0.16), is_aft_fuse, 0.0020, 0.28, 0.18)
    # Port radio hatch rectangle
    radio_edge = np.minimum(
        np.minimum(np.abs(Y + 2.35), np.abs(Y + 1.65)) + np.where((Z > -0.13) & (Z < 0.27), 0.0, 1.0),
        np.minimum(np.abs(Z + 0.12), np.abs(Z - 0.26)) + np.where((Y > -2.36) & (Y < -1.64), 0.0, 1.0),
    )
    add_groove(radio_edge, is_fuse & (X < -0.10), 0.0024, 0.52, 0.34, edge_wear=0.65)
    # Port cockpit entry door outline (X < -0.25, Y in [-0.22, 0.28], Z in [0.22, 0.55])
    door_edge = np.minimum(
        np.minimum(np.abs(Y + 0.22), np.abs(Y - 0.28)) + np.where((Z > 0.21) & (Z < 0.56), 0.0, 1.0),
        np.minimum(np.abs(Z - 0.22), np.abs(Z - 0.55)) + np.where((Y > -0.23) & (Y < 0.29), 0.0, 1.0),
    )
    add_groove(door_edge, is_fuse & (X < -0.20), 0.0025, 0.60, 0.40, edge_wear=1.0)
    # Upper fuel-tank filler cap ring just ahead of windscreen (X=0, Y=1.18, Z>0.55)
    filler_d = np.hypot(X, Y - 1.18)
    add_groove(np.abs(filler_d - 0.048), is_fuse & (Z > 0.55), 0.0024, 0.55, 0.38, edge_wear=0.90)

    # --- B. Cowling Dzus quarter-turn fasteners (crisp, realistic scale + ring chip) ---
    dzus_d = np.full((H, W), 1.0, dtype=np.float32)
    theta = np.arctan2(Z - 0.20, X)
    arc_s = theta * 0.42
    arc_mod = np.abs(((arc_s + 0.055) % 0.11) - 0.055)
    for cy in (3.42, 3.08, 2.40, 1.72):
        dy_fast = np.minimum(np.abs(Y - (cy - 0.022)), np.abs(Y - (cy + 0.022)))
        dzus_d = np.minimum(dzus_d, np.hypot(dy_fast, arc_mod))
    y_mod = np.abs(((Y + 0.055) % 0.11) - 0.055)
    for cz in (0.50, 0.18, -0.12):
        dz_fast = np.minimum(np.abs(Z - (cz - 0.022)), np.abs(Z - (cz + 0.022)))
        dzus_d = np.minimum(dzus_d, np.hypot(y_mod, dz_fast))
    dzus_ring = np.where(is_cowl, np.exp(-((dzus_d - 0.0068) / 0.0016) ** 2), 0.0)
    dzus_center = np.where(is_cowl, 1.0 - smoothstep(0.0048, 0.0072, dzus_d), 0.0)
    dzus_halo = np.where(is_cowl, 1.0 - smoothstep(0.007, 0.015, dzus_d), 0.0)
    height[:] -= dzus_ring * 0.42
    height[:] += dzus_center * 0.12  # slightly proud fastener button inside recessed cup
    cavity[:] *= 1.0 - dzus_ring * 0.35
    dzus_metal = np.maximum(dzus_metal, np.clip(dzus_center * 0.80 + dzus_halo * smoothstep(0.54, 0.72, n_micro) * 0.65, 0.0, 1.0))

    # --- C. Wing panel lines, C-wing gun bays & wing-root fillet seam ---
    is_wing = (tag == 1) & (absX > 0.44) & (Y > -0.40) & (Y < 2.25) & (Z > -0.35)
    # Wing-root fillet-to-wing seam (|X| ~ 0.56..0.60, major boot-wear edge!)
    add_groove(np.abs(absX - 0.58), is_wing & (Y > -0.32) & (Y < 1.95), 0.0024, 0.52, 0.34, edge_wear=0.82)
    # Main spar (~25% chord) and rear spar (~72% chord)
    add_groove(np.abs(c_frac - 0.25) * chord, is_wing & (absX < 5.15), 0.0022, 0.46, 0.28, edge_wear=0.22)
    add_groove(np.abs(c_frac - 0.72) * chord, is_wing & (absX < 5.05), 0.0022, 0.46, 0.28, edge_wear=0.14)
    # Mid-chord spanwise sheet joint (~48% chord)
    add_groove(np.abs(c_frac - 0.48) * chord, is_wing & (absX > 1.25) & (absX < 4.50), 0.0019, 0.34, 0.20, edge_wear=0.10)
    # Spanwise rib/skin sheet joints (very subtle edge wear — avoid dashed-line model look!)
    for wx in (0.80, 1.24, 1.75, 2.30, 2.95, 3.65, 4.35, 4.95):
        ew = 0.28 if wx in (0.80, 1.24) else (0.18 if wx in (1.75, 2.30) else 0.06)
        add_groove(np.abs(absX - wx), is_wing & (c_frac > 0.06) & (c_frac < 0.94), 0.0020, 0.38, 0.22, edge_wear=ew)
    # C-wing gun-bay access panels (localized latch/access wear, not continuous white outline!)
    for x0, x1, c0, c1 in (
        (1.76, 2.29, 0.26, 0.71),
        (2.33, 2.92, 0.26, 0.52),
        (3.00, 3.55, 0.26, 0.48),
    ):
        in_x = (absX > x0 - 0.01) & (absX < x1 + 0.01)
        in_c = (c_frac > c0 - 0.01) & (c_frac < c1 + 0.01)
        edge_d = np.minimum(
            np.minimum(np.abs(absX - x0), np.abs(absX - x1)) + np.where(in_c, 0.0, 1.0),
            np.minimum(np.abs(c_frac - c0), np.abs(c_frac - c1)) * chord + np.where(in_x, 0.0, 1.0),
        )
        add_groove(edge_d, is_wing, 0.0024, 0.58, 0.36, edge_wear=0.42)

    # Wheel-well rim bevel in height & cavity
    height[:] -= wheel_well * 0.75
    cavity[:] *= 1.0 - wheel_well * 0.60

    # --- D. Paint-over-rivet micro-relief (subtle domed aft fuselage + flush forward/wing!) ---
    # Aft fuselage circumferential mushroom rivets (every 3.8 cm) + longeron rows
    riv_arc = np.abs(((arc_s + 0.019) % 0.038) - 0.019)
    riv_fuse_d = np.full((H, W), 1.0, dtype=np.float32)
    for fy in (-0.25, -1.00, -1.75, -2.50, -3.24, -3.72, -4.18, -4.56):
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Y - (fy - 0.016)), riv_arc))
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Y - (fy + 0.016)), riv_arc))
    # Subtle longitudinal stringer rivets along aft fuselage
    riv_y_long = np.abs(((Y + 0.020) % 0.040) - 0.020)
    for rz in (0.48, 0.28, 0.06, -0.16):
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Z - rz), riv_y_long))
    riv_domed_fuse = np.where(is_aft_fuse, 1.0 - smoothstep(0.0024, 0.0042, riv_fuse_d), 0.0)
    # Paint-over-rivet: gentle rounded bump with tiny subtle paint ring
    height[:] += riv_domed_fuse * 0.17
    cavity[:] *= 1.0 - riv_domed_fuse * 0.08

    # Wing flush paint-over-rivet rows along main/rear/mid spars and every wing rib!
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
    # Subtle flush paint-over-rivet dimple-and-halo (reads delicately in raking sun!)
    riv_wing = np.where(is_wing & (c_frac > 0.08) & (c_frac < 0.90), 1.0 - smoothstep(0.0020, 0.0038, riv_wing_d), 0.0)
    # Slight recessed countersink dimple forward of main spar, slight painted dome aft of spar
    height[:] += np.where(c_frac < 0.25, -riv_wing * 0.09, riv_wing * 0.13)
    cavity[:] *= 1.0 - riv_wing * 0.07

    # --- E. Tailplane / Fin seams + Fabric-covered Rudder & Elevator Rib Tapes (tag == 2) ---
    is_fabric = (tag == 2)
    rib_coord = np.where(absX < 0.14, Z, absX)
    rib_phase = (rib_coord % 0.105) / 0.105
    fabric_sag = -0.26 * np.sin(math.pi * rib_phase)
    rib_tape = 0.20 * np.exp(-((np.minimum(rib_phase, 1.0 - rib_phase) / 0.072) ** 2))
    height[:] += np.where(is_fabric, fabric_sag + rib_tape, 0.0)
    cavity[:] *= np.where(is_fabric, 1.0 - 0.08 * np.sin(math.pi * rib_phase), 1.0)
    add_groove(np.abs(Z - 0.92), tag == 7, 0.0022, 0.38, 0.22)
    add_groove(np.abs(Y + 4.40), tag == 8, 0.0022, 0.40, 0.22)

    # --- F. Spinner seam & fasteners (tag == 3) ---
    add_groove(np.abs(Y - 3.81), is_spinner, 0.0025, 0.55, 0.34, edge_wear=0.65)
    sp_fast = np.where(is_spinner, 1.0 - smoothstep(0.0045, 0.0070, np.hypot(Y - 3.835, arc_mod)), 0.0)
    height[:] -= sp_fast * 0.35
    cavity[:] *= 1.0 - sp_fast * 0.26
    dzus_metal = np.maximum(dzus_metal, sp_fast * 0.55)

    # --- G. Stressed-skin oil-canning (subtle sheet pillowing between ribs/frames) ---
    is_metal_skin = (tag == 0) | (tag == 1) | (tag == 5) | (tag == 7) | (tag == 8)
    # Gentle non-periodic sheet buckle between frames & ribs (breaks up CG flat reflections!)
    oil_can = (
        np.sin(Y * 9.0 + n_broad * 3.1) * np.sin((absX + Z) * 10.5 + n_mid * 2.4) * 0.068
        + (n_mid - 0.5) * 0.055
        + (n_micro - 0.5) * 0.016
    )
    height[:] += np.where(is_metal_skin, oil_can, (n_micro - 0.5) * 0.028)

    # Convert 4K heightfield -> crisp OpenGL +Y tangent-space normal map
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
    # 5. OPERATIONAL WEATHERING + PHYSICALLY BASED ROUGHNESS & METALLIC (ORM)
    # =========================================================================
    print("[skin] Applying Merlin 66 exhaust plumes, panel-edge chipping, oil/fuel stains & grime...")

    # Base operational roughness (wartime RAF MAP smooth matte-satin, NOT glossy warbird!)
    # Upper sun-chalked surfaces are rougher (0.56..0.72), sides satin-matte (0.50..0.62),
    # forward cowling & LE subtly smoother from airflow/hand-wiping (0.45..0.55), fabric 0.72..0.82.
    roughness = np.where(
        is_fabric,
        0.72 + 0.07 * n_broad + 0.04 * (n_mid - 0.5),
        0.51
        + 0.11 * up_exposure * (0.55 + 0.45 * n_broad)
        + 0.07 * (n_broad - 0.5)
        + 0.05 * (n_stream - 0.5)
        + 0.05 * (panel_hash - 0.5),
    ).astype(np.float32)
    roughness -= np.where((tag == 0) & (Y > 1.72), 0.05, 0.0)
    roughness -= np.where(is_wing & (c_frac < 0.18), 0.035, 0.0)
    # Markings share the exact same operational roughness field (only tiny +0.02 chalkiness)
    roughness += 0.02 * marking_mask * up_exposure
    metallic = np.full((H, W), 0.025, dtype=np.float32)

    # --- A. Authentic Merlin 66 layered exhaust plumes (matched to stubs Y=2.30..3.40, Z=0.32..0.43) ---
    # Real Spitfire Mk IX exhaust plumes blast immediately aft of the 6 stubs, widen gently,
    # curve slightly down across the cowling seams & wing-root fillet, and trail softly past
    # the cockpit door toward the forward fuselage code (visible in CL1451 & CL723!).
    ex_t = np.clip((3.36 - Y) / 4.25, 0.0, 1.0)
    # Plume centerline drops gently from stub exit Z=0.355 down to ~0.04 over wing root/cockpit aft
    ex_z_center = 0.355 - 0.31 * (ex_t ** 1.15)
    # Starts tight behind stubs (~5.5 cm half-height) and fans smoothly to ~26 cm aft
    ex_half_h = 0.058 + 0.21 * (ex_t ** 0.82)
    # Ramp in right at the forward stub (Y=3.36), strong behind rear stubs (Y=2.35..0.5), taper to Y=-1.15
    in_ex_y = smoothstep(3.40, 3.16, Y) * (1.0 - smoothstep(-0.35, -1.20, Y))
    on_ex_zone = ((tag == 0) | (tag == 1)) & (absX > 0.20) & (absX < 0.92) & (Y < 3.42) & (Y > -1.25)
    dz_ex = (Z - ex_z_center) / ex_half_h
    ex_turbulence = 0.80 + 0.34 * n_stream + 0.16 * (n_fine - 0.5)

    # Individual stub hot-blast wisps right behind each of the 6 stubs (Y = 2.34..3.34)
    stub_blast = np.zeros((H, W), dtype=np.float32)
    for sy in (3.30, 3.11, 2.92, 2.73, 2.54, 2.35):
        ds = smoothstep(sy + 0.04, sy - 0.04, Y) * (1.0 - smoothstep(sy - 0.24, sy - 0.55, Y))
        z_s = np.exp(-(((Z - (0.355 - 0.03 * np.clip((sy - Y) / 0.4, 0, 1))) / 0.052) ** 2))
        stub_blast = np.maximum(stub_blast, ds * z_s)

    # 1. Warm dark burnt-brown outer envelope (feathered smoothly past cockpit door & wing root!)
    soot_halo = np.where(
        on_ex_zone,
        in_ex_y * np.exp(-0.55 * dz_ex * dz_ex) * (1.0 - 0.46 * ex_t) * ex_turbulence * 0.74,
        0.0,
    )
    soot_halo = np.clip(soot_halo, 0.0, 0.70)
    # 2. Intense charcoal-black carbon body (strongest aft of rear stubs along cowling & fillet!)
    soot_dark = np.where(
        on_ex_zone,
        np.maximum(
            in_ex_y * np.exp(-1.45 * dz_ex * dz_ex) * (1.0 - 0.45 * ex_t) * ex_turbulence * 0.84,
            stub_blast * 0.72,
        ),
        0.0,
    )
    soot_dark = np.clip(soot_dark, 0.0, 0.80)
    # 3. Narrow pale-tan/grey 100-octane leaded-fuel core inside the dark plume (subtle, never erases dark borders!)
    soot_lead = np.where(
        on_ex_zone,
        smoothstep(3.15, 2.55, Y) * (1.0 - smoothstep(0.05, -0.75, Y))
        * np.exp(-5.8 * dz_ex * dz_ex) * ex_turbulence * 0.38,
        0.0,
    )
    soot_lead = np.clip(soot_lead, 0.0, 0.36)

    albedo = albedo * (1.0 - soot_halo[:, :, None]) + COL_SOOT_BROWN * soot_halo[:, :, None]
    albedo = albedo * (1.0 - soot_dark[:, :, None]) + COL_SOOT_DARK * soot_dark[:, :, None]
    albedo = albedo * (1.0 - soot_lead[:, :, None]) + COL_SOOT_LEAD * soot_lead[:, :, None]
    soot_total = np.clip(soot_halo * 0.6 + soot_dark + soot_lead * 0.5, 0.0, 1.0)
    roughness = np.maximum(roughness, 0.52 + 0.42 * soot_total)  # exhaust soot is dead matte!

    # --- B. Gun-port cordite streaks (20mm Hispano at |X|=1.83, .303 at |X|=2.58, 2.90) ---
    cordite = np.zeros((H, W), dtype=np.float32)
    for gx, reach, strength_g in ((1.83, 0.72, 0.34), (2.58, 0.48, 0.26), (2.90, 0.45, 0.24)):
        d_aft = le_y - Y
        in_trail = smoothstep(0.0, 0.04, d_aft) * (1.0 - smoothstep(reach * 0.32, reach, d_aft))
        w_lat = np.exp(-((absX - gx) / (0.036 + 0.055 * np.clip(d_aft / reach, 0.0, 1.0))) ** 2)
        cordite = np.maximum(cordite, np.where(is_wing, in_trail * w_lat * strength_g * (0.65 + 0.55 * n_stream_fine), 0.0))
    albedo = albedo * (1.0 - cordite[:, :, None]) + COL_SOOT_DARK * cordite[:, :, None]
    roughness = np.maximum(roughness, 0.52 + 0.38 * cordite)

    # --- C. Wing-root boot dirt, dust & two-stage bare-aluminium chipping ---
    port_root = (tag == 1) & (Nz > 0.30) & (X < -0.42) & (X > -1.24) & (Y > -0.25) & (Y < 1.15)
    stbd_root = (tag == 1) & (Nz > 0.30) & (X > 0.42) & (X < 1.18) & (Y > -0.22) & (Y < 0.98)
    # Boot traffic concentrates near the fillet curve (|X|=0.48..0.92) & mid-chord walkway
    root_falloff = (1.0 - smoothstep(0.50, 1.16, absX)) * smoothstep(-0.24, 0.08, Y) * (1.0 - smoothstep(0.62, 1.08, Y))
    fillet_hug = np.exp(-((absX - 0.58) / 0.14) ** 2) * smoothstep(-0.26, 0.02, Y) * (1.0 - smoothstep(0.75, 1.15, Y))
    dirt_w = np.where(
        port_root,
        np.clip((root_falloff * 0.38 + fillet_hug * 0.24) * (0.55 + 0.55 * n_mid + 0.25 * n_stream), 0.0, 0.55),
        np.where(stbd_root, root_falloff * 0.18 * (0.5 + 0.5 * n_mid), 0.0),
    )
    albedo = albedo * (1.0 - dirt_w[:, :, None]) + COL_DIRT * dirt_w[:, :, None]
    roughness = np.clip(roughness + 0.20 * dirt_w, 0.16, 0.96)

    # Fine multi-scale organic chip noise (clustered asymmetrically, NOT continuous dashed outlines!)
    chip_grain = 0.35 * n_fine + 0.42 * n_micro + 0.23 * n_ultra
    chip_cluster = smoothstep(0.42, 0.74, n_mid * 0.70 + n_broad * 0.30)
    # 1. Port & starboard wing-root walkway + fillet seam wear (concentrated cleanly along fillet curve!)
    root_bias = np.clip(fillet_hug * 0.82 + root_falloff * 0.36, 0.0, 1.0)
    chip_root = np.where(
        port_root,
        smoothstep(0.62, 0.74, chip_grain + 0.10 * root_bias) * root_bias * (0.45 + 0.55 * chip_cluster),
        np.where(stbd_root, smoothstep(0.70, 0.80, chip_grain) * root_bias * 0.42, 0.0),
    )
    # 2. Panel-edge chipping: clustered in localized latch/access zones, NOT uniform along every seam!
    chip_panel = np.where(
        wear_edge_prox > 0.05,
        smoothstep(0.62, 0.74, chip_grain + 0.06 * wear_edge_prox) * wear_edge_prox * chip_cluster * 0.78,
        0.0,
    )
    # 3. Cowling Dzus fasteners & subtle screwdriver scratches
    chip_cowl = dzus_metal * smoothstep(0.46, 0.68, 0.5 * n_fine + 0.5 * n_micro) * (0.45 + 0.55 * chip_cluster)
    # 4. Wing leading-edge aerodynamic grit erosion + cannon blister rim wear (seen in CL604!)
    inboard_wash = 1.0 - 0.45 * smoothstep(1.6, 4.5, absX)
    chip_le = np.where(
        is_wing & (c_frac < 0.038) & (absX > 0.58) & (absX < 5.38),
        smoothstep(0.62, 0.73, chip_grain) * (1.0 - c_frac / 0.038) * inboard_wash * (0.5 + 0.5 * chip_cluster) * 0.72,
        0.0,
    )
    blister_ring = np.exp(-(((np.hypot((absX - 1.84) / 0.13, (Y - 1.28) / 0.34)) - 0.95) / 0.22) ** 2)
    chip_blister = np.where(
        is_wing & (Nz > 0.25),
        smoothstep(0.65, 0.76, chip_grain) * blister_ring * chip_cluster * 0.60,
        0.0,
    )
    # 5. Port cockpit entry door & sill edge wear
    chip_door = np.where(
        (tag == 0) & (X < -0.28) & (Y > -0.26) & (Y < 0.32) & (Z > 0.18) & (Z < 0.56),
        smoothstep(0.66, 0.76, chip_grain + 0.08 * wear_edge_prox) * (0.35 + 0.65 * wear_edge_prox) * (0.45 + 0.55 * chip_cluster),
        0.0,
    )

    chips_raw = np.maximum.reduce([chip_root, chip_panel, chip_cowl, chip_le, chip_blister, chip_door])
    # Subtle two-stage chipping: tiny primer halo around oxidized Alclad duralumin cores
    primer_halo = np.clip(smoothstep(0.24, 0.52, chips_raw) * (1.0 - smoothstep(0.46, 0.70, chips_raw)), 0.0, 0.55)
    chips_metal = np.clip(smoothstep(0.42, 0.70, chips_raw), 0.0, 1.0)

    albedo = albedo * (1.0 - primer_halo[:, :, None]) + COL_PRIMER * primer_halo[:, :, None]
    albedo = albedo * (1.0 - chips_metal[:, :, None]) + COL_ALUMINIUM * chips_metal[:, :, None]
    metallic = np.clip(metallic + 0.85 * chips_metal, 0.0, 0.92)
    roughness = roughness * (1.0 - chips_metal) + 0.28 * chips_metal

    # --- D. Glossy dark engine oil, glycol & fuel stains under nose, belly, wings & fuel cap ---
    # 1. Under-nose & lower cowling Merlin oil/coolant trails sweeping back along belly
    is_belly = ((tag == 0) | (tag == 1)) & (Nz < -0.10) & (absX < 0.46) & (Y > -2.4) & (Y < 3.45) & (Z < -0.10)
    oil_streaks_fine = smoothstep(0.54, 0.76, n_stream * 0.60 + n_stream_fine * 0.40)
    belly_env = smoothstep(-2.3, 0.4, Y) * (1.0 - smoothstep(3.05, 3.42, Y)) * (1.0 - smoothstep(0.10, 0.42, absX))
    # Extra seepage right aft of lower cowling seams (Y=3.06, 2.38, 1.72) and chin scoop
    cowl_drip = np.zeros((H, W), dtype=np.float32)
    for dy0 in (3.06, 2.38, 1.72):
        cowl_drip = np.maximum(
            cowl_drip,
            smoothstep(dy0 + 0.03, dy0 - 0.02, Y) * (1.0 - smoothstep(dy0 - 0.25, dy0 - 0.95, Y)),
        )
    oil_belly = np.where(is_belly, np.clip((belly_env * 0.55 + cowl_drip * 0.42) * oil_streaks_fine, 0.0, 0.72), 0.0)

    # 2. Underwing radiator & oil-cooler flap glycol/oil trails + wheel-well hydraulic trails
    is_rad_trail = (tag == 1) & (Nz < -0.25) & (absX > 0.78) & (absX < 1.42) & (Y > -0.45) & (Y < 0.55)
    oil_rad = np.where(
        is_rad_trail,
        smoothstep(0.50, 0.74, n_stream * 0.55 + n_stream_fine * 0.45) * (1.0 - smoothstep(0.15, 0.55, Y)) * 0.52,
        0.0,
    )
    is_ww_trail = (tag == 1) & (Nz < -0.35) & (absX > 1.20) & (absX < 1.92) & (Y > 0.15) & (Y < 1.25)
    oil_ww = np.where(
        is_ww_trail,
        smoothstep(0.56, 0.78, n_stream_fine) * smoothstep(0.18, 0.85, Y) * (1.0 - smoothstep(1.05, 1.24, Y)) * 0.36,
        0.0,
    )
    # 3. Underwing shell-ejector & gun-bay oil/soot wisps
    is_gun_under = (tag == 1) & (Nz < -0.35) & (absX > 1.65) & (absX < 3.15) & (Y > 0.10) & (Y < 1.35)
    gun_under_w = np.zeros((H, W), dtype=np.float32)
    for gx in (1.83, 2.58, 2.90):
        w_lat = np.exp(-((absX - gx) / 0.065) ** 2)
        gun_under_w = np.maximum(
            gun_under_w,
            w_lat * smoothstep(0.15, 0.95, Y) * (1.0 - smoothstep(1.10, 1.32, Y)),
        )
    oil_gun = np.where(is_gun_under, gun_under_w * (0.4 + 0.6 * n_stream_fine) * 0.34, 0.0)

    oil_w = np.clip(np.maximum.reduce([oil_belly, oil_rad, oil_ww, oil_gun]), 0.0, 0.72)
    albedo = albedo * (1.0 - oil_w[:, :, None]) + COL_OIL * oil_w[:, :, None]
    # Fresh/damp oil streaks are noticeably glossier (roughness ~0.20) on matte underside paint!
    roughness = roughness * (1.0 - oil_w) + 0.21 * oil_w

    # 4. Upper-nose fuel filler cap avgas spill streak (X~0, Y=1.18 trailing aft toward windscreen)
    is_fuel_spill = is_fuse & (Z > 0.52) & (absX < 0.22) & (Y > 0.65) & (Y < 1.24)
    fuel_w = np.where(
        is_fuel_spill,
        np.exp(-((X / (0.045 + 0.06 * np.clip((1.18 - Y) / 0.50, 0.0, 1.0))) ** 2))
        * smoothstep(1.23, 1.15, Y)
        * (1.0 - smoothstep(0.82, 0.66, Y))
        * (0.45 + 0.55 * n_stream_fine)
        * 0.42,
        0.0,
    )
    albedo = albedo * (1.0 - fuel_w[:, :, None]) + COL_FUEL_STAIN * fuel_w[:, :, None]
    roughness = roughness * (1.0 - fuel_w) + 0.34 * fuel_w

    # --- E. Panel-line & AO crevice darkening + grime roughness ---
    cav_img = Image.fromarray(np.uint8(np.clip(cavity * 255.0, 0, 255)))
    cavity_s = np.asarray(cav_img.filter(ImageFilter.GaussianBlur(0.60)), dtype=np.float32) / 255.0
    del cav_img, cavity

    combined_ao = np.clip(ao_4k * cavity_s, 0.0, 1.0)
    # Subtle grime retention in panel seams (crosses roundels & codes seamlessly!)
    albedo *= (0.74 + 0.26 * cavity_s)[:, :, None]
    albedo *= (0.84 + 0.16 * ao_4k)[:, :, None]
    roughness = np.clip(roughness + (1.0 - cavity_s) * 0.20, 0.15, 0.96)

    # =========================================================================
    # 6. SAVE 4K ALBEDO, 4K NORMAL, 2K ORM & 2K AO
    # =========================================================================
    print("[skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "spitfire_mk2a_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "spitfire_mk2a_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "spitfire_mk2a_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "spitfire_mk2a_camo_ao.png", optimize=True)

    # Print diagnostic stats for verification
    print(f"  [stats] upper-wing mean roughness: {roughness[upper_wing].mean():.3f}, "
          f"under-wing mean roughness: {roughness[lower_wing].mean():.3f}, "
          f"soot max: {soot_total.max():.2f}, chips >0.5 px: {int((chips_metal > 0.5).sum())}, "
          f"oil >0.2 px: {int((oil_w > 0.2).sum())}")
    for fn in ("spitfire_mk2a_paint_albedo.png", "spitfire_mk2a_camo_normal.png", "spitfire_mk2a_camo_orm.png", "spitfire_mk2a_camo_ao.png"):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_spitfire_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
