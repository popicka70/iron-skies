"""4K photoreal PBR surface & paint synthesizer for the North American B-25J-25-NC Mitchell / RAF Mitchell Mk III.

100% original procedural textures (Protected ADR-0015; zero external image inputs).

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`b25j_camo_ao.png`) baked by `build_b25j.py` and writes:

    <texture_dir>/b25j_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/b25j_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/b25j_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/b25j_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity (matching art/aircraft/b25j/scheme.json):
    RAF Mitchell Mk III (North American B-25J-25-NC), serial HD358, codes NO-J,
    No. 320 (Netherlands) Squadron RAF, 2nd Tactical Air Force, B.58 Melsbroek,
    Belgium, February 1945. RAF 2nd TAF Day Fighter / Medium Bomber disruptive
    camouflage — Ocean Grey & Dark Green upper surfaces over Medium Sea Grey
    undersides along a softly undulating lower-fuselage demarcation; Type C1
    yellow-ringed fuselage roundels, Type C upper- and lower-wing roundels,
    Type A outer oval-fin flashes (red forward, white, blue aft), 320 (Dutch)
    Squadron inverted orange triangle below both cockpit flanks, crisp
    pure-vector non-mirrored Sky-Grey 'NO-J' squadron/aircraft codes and
    'HD358' aft fuselage serial readable left-to-right on BOTH sides; black
    neoprene leading-edge de-icer boots on wings & horizontal tailplane; RAF
    wing-root non-skid walkways, red boundary lines, NO STEP stencils & yellow
    fuel-filler caps; stressed-skin Alclad panel seams, flush rivet rows,
    cowling Dzus fasteners, oil-canning relief, doped-fabric rib stitching on
    control surfaces; and heavy twin 14-cylinder Wright R-2600-29 Twin Cyclone
    exhaust soot & radial oil/hydraulic seepage streaks trailing aft over
    engine nacelles and gull wings.

Usage:
    python3 tools/blender/build_b25j_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated Feb 1945 RAF 2nd TAF Mitchell Mk III colours (sRGB 0..1)
# ---------------------------------------------------------------------------

COL_OCEAN_GREY = np.array([92, 98, 100], dtype=np.float32) / 255.0        # RAF Ocean Grey upper base
COL_OCEAN_FADE = np.array([110, 116, 118], dtype=np.float32) / 255.0      # Sun-chalked Ocean Grey
COL_OCEAN_PATCH = np.array([80, 88, 92], dtype=np.float32) / 255.0        # Fresh depot Ocean Grey touch-up
COL_DARK_GREEN = np.array([54, 63, 47], dtype=np.float32) / 255.0         # RAF Dark Green disruptive
COL_DARK_GREEN_FADE = np.array([70, 79, 60], dtype=np.float32) / 255.0    # Sun-chalked Dark Green
COL_DARK_GREEN_PATCH = np.array([44, 54, 39], dtype=np.float32) / 255.0   # Fresh Dark Green touch-up
COL_MED_SEA_GREY = np.array([150, 155, 150], dtype=np.float32) / 255.0    # RAF Medium Sea Grey undersides
COL_RAF_RED = np.array([170, 34, 34], dtype=np.float32) / 255.0           # RAF Roundel / Fin Flash Red
COL_RAF_WHITE = np.array([234, 234, 226], dtype=np.float32) / 255.0       # Aged RAF Insignia White
COL_RAF_BLUE = np.array([24, 42, 92], dtype=np.float32) / 255.0           # RAF Roundel / Fin Flash Blue
COL_RAF_YELLOW = np.array([224, 188, 66], dtype=np.float32) / 255.0       # Type C1 Outer Yellow Ring
COL_CODE_GREY = np.array([196, 200, 192], dtype=np.float32) / 255.0       # 2nd TAF Sky-Grey codes & serial
COL_DUTCH_ORANGE = np.array([214, 108, 30], dtype=np.float32) / 255.0     # 320 (Dutch) Sqn orange triangle
COL_BLACK_TRIM = np.array([26, 27, 26], dtype=np.float32) / 255.0         # Triangle outline & dark stencil trim
COL_DEICER_BLACK = np.array([26, 27, 29], dtype=np.float32) / 255.0       # Neoprene de-icer boot rubber
COL_WALKWAY = np.array([34, 35, 34], dtype=np.float32) / 255.0            # Gritty non-skid wing walkway
COL_STENCIL_RED = np.array([164, 38, 32], dtype=np.float32) / 255.0       # RAF walkway / NO STEP red
COL_STENCIL_YELLOW = np.array([216, 174, 44], dtype=np.float32) / 255.0   # Yellow fuel-filler cap ring
COL_ALCLAD_CHIP = np.array([170, 176, 182], dtype=np.float32) / 255.0     # Exposed Alclad 24S-T chip
COL_SOOT_DARK = np.array([18, 17, 16], dtype=np.float32) / 255.0          # Twin Cyclone charcoal exhaust soot
COL_SOOT_BROWN = np.array([56, 44, 32], dtype=np.float32) / 255.0         # Warm burnt-carbon exhaust halo
COL_SOOT_LEAD = np.array([98, 92, 80], dtype=np.float32) / 255.0          # 100-octane leaded grey-tan core
COL_OIL = np.array([19, 16, 12], dtype=np.float32) / 255.0                # Radial oil & hydraulic seepage
COL_DIRT = np.array([86, 78, 62], dtype=np.float32) / 255.0               # Wing-walk mud & scuff dust

# Exact B-25J-25-NC geometry references matching tools/blender/build_b25j.py
SPINNER_TIP_Y = 5.71
NACELLE_X = 2.85
NACELLE_FRONT_S = 3.73
NACELLE_FRONT_Y = SPINNER_TIP_Y - NACELLE_FRONT_S  # +1.98 m
NACELLE_Z = 0.12

_WING_X = np.array(
    [0.00, 0.85, 1.50, 2.00, 2.85, 3.70, 4.50, 5.50, 6.50, 7.50, 8.50, 9.50, 9.81, 10.07, 10.22, 10.30],
    dtype=np.float32,
)
_WING_LE_Y = (
    SPINNER_TIP_Y
    - np.array(
        [4.703, 4.764, 4.810, 4.846, 4.907, 4.968, 5.025, 5.096, 5.168, 5.239, 5.311, 5.382, 5.449, 5.622, 5.839, 6.234],
        dtype=np.float32,
    )
).astype(np.float32)
_WING_TE_Y = (
    SPINNER_TIP_Y
    - np.array(
        [8.545, 8.426, 8.335, 8.265, 8.146, 8.027, 7.915, 7.775, 7.635, 7.495, 7.355, 7.215, 7.136, 6.912, 6.647, 6.264],
        dtype=np.float32,
    )
).astype(np.float32)

_TAIL_X = np.array([0.40, 0.60, 1.00, 1.50, 2.00, 2.50, 2.90, 3.20, 3.30, 3.40], dtype=np.float32)
_TAIL_LE_Y = (
    SPINNER_TIP_Y
    - np.array([13.345, 13.388, 13.470, 13.587, 13.702, 13.820, 13.910, 13.970, 13.990, 14.010], dtype=np.float32)
).astype(np.float32)
_TAIL_TE_Y = (
    SPINNER_TIP_Y
    - np.array([15.550, 15.550, 15.550, 15.550, 15.550, 15.550, 15.535, 15.510, 15.280, 15.240], dtype=np.float32)
).astype(np.float32)

_FIN_Z = np.array([0.32, 0.54, 0.88, 1.10, 1.48, 1.83, 2.08, 2.31, 2.55, 2.67, 2.77], dtype=np.float32)
_FIN_LE_Y = (
    SPINNER_TIP_Y
    - np.array([14.14, 13.75, 13.71, 13.72, 13.79, 13.87, 13.93, 13.98, 14.05, 14.14, 14.34], dtype=np.float32)
).astype(np.float32)
_FIN_TE_Y = (
    SPINNER_TIP_Y
    - np.array([14.96, 15.38, 15.43, 15.43, 15.41, 15.41, 15.41, 15.41, 15.24, 15.04, 14.67], dtype=np.float32)
).astype(np.float32)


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


def rasterize_polygons(
    polys: list[list[tuple[float, float]]],
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 80,
    blur_m: float = 0.035,
) -> np.ndarray:
    """Rasterize world-metre polygons into a feathered 2D float mask [0, 1]."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)
    for pts in polys:
        px_pts = [((u - u0) * ppm, (v1 - v) * ppm) for u, v in pts]
        draw.polygon(px_pts, fill=255)
    if blur_m > 0.0:
        img = img.filter(ImageFilter.GaussianBlur(blur_m * ppm))
    return np.asarray(img, dtype=np.float32) / 255.0


# ---------------------------------------------------------------------------
# Pure-vector RAF 2nd TAF Block Lettering & Stencil Glyphs
# ---------------------------------------------------------------------------


def draw_raf_glyph(
    draw: ImageDraw.ImageDraw, ch: str, x0: float, y0: float, w: float, h: float, stroke: float, fill: int = 255
) -> None:
    """Draw a crisp WW2 RAF block character (no stencil breaks, clean chamfered corners)."""
    s = stroke
    x1 = x0 + w
    y1 = y0 + h
    xm = 0.5 * (x0 + x1)
    ym = 0.5 * (y0 + y1)
    c = s * 0.72

    def rect(ax, ay, bx, by):
        draw.rectangle([ax, ay, bx, by], fill=fill)

    def poly(pts):
        draw.polygon(pts, fill=fill)

    if ch == "N":
        rect(x0, y0, x0 + s, y1)
        rect(x1 - s, y0, x1, y1)
        poly([(x0, y0), (x0 + s * 1.06, y0), (x1, y1), (x1 - s * 1.06, y1)])
    elif ch == "O":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.polygon([
            (x0 + s + c * 0.25, y0 + s), (x1 - s - c * 0.25, y0 + s),
            (x1 - s, y0 + s + c * 0.25), (x1 - s, y1 - s - c * 0.25),
            (x1 - s - c * 0.25, y1 - s), (x0 + s + c * 0.25, y1 - s),
            (x0 + s, y1 - s - c * 0.25), (x0 + s, y0 + s + c * 0.25),
        ], fill=0)
    elif ch == "J":
        # Classic RAF J: right stem descending to chamfered lower hook rising slightly on left
        poly([
            (x1 - s, y0), (x1, y0), (x1, y1 - c), (x1 - c, y1),
            (x0 + c, y1), (x0, y1 - c), (x0, y1 - h * 0.34),
            (x0 + s, y1 - h * 0.34), (x0 + s, y1 - s), (x1 - s, y1 - s),
        ])
    elif ch == "H":
        rect(x0, y0, x0 + s, y1)
        rect(x1 - s, y0, x1, y1)
        rect(x0, ym - s * 0.50, x1, ym + s * 0.50)
    elif ch == "D":
        poly([
            (x0, y0), (x1 - c * 1.35, y0), (x1, y0 + c * 1.35),
            (x1, y1 - c * 1.35), (x1 - c * 1.35, y1), (x0, y1),
        ])
        draw.polygon([
            (x0 + s, y0 + s), (x1 - s - c * 0.55, y0 + s),
            (x1 - s, y0 + s + c * 0.55), (x1 - s, y1 - s - c * 0.55),
            (x1 - s - c * 0.55, y1 - s), (x0 + s, y1 - s),
        ], fill=0)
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
    elif ch == "5":
        poly([
            (x0, y0), (x1, y0), (x1, y0 + s), (x0 + s, y0 + s),
            (x0 + s, ym - s * 0.52), (x1 - c, ym - s * 0.52), (x1, ym - s * 0.52 + c),
            (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c),
            (x0, y1 - h * 0.24), (x0 + s, y1 - h * 0.24), (x0 + s, y1 - s),
            (x1 - s, y1 - s), (x1 - s, ym + s * 0.42), (x0, ym + s * 0.42),
        ])
    elif ch == "8":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.40),
            (x1 - c * 0.45, ym), (x1, ym + c * 0.40), (x1, y1 - c), (x1 - c, y1),
            (x0 + c, y1), (x0, y1 - c), (x0, ym + c * 0.40), (x0 + c * 0.45, ym),
            (x0, ym - c * 0.40), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.45], fill=0)
        draw.rectangle([x0 + s, ym + s * 0.45, x1 - s, y1 - s], fill=0)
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
        rect(x0, y0, x0 + s, y1)
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym + s * 0.35 - c),
            (x1 - c, ym + s * 0.35), (x0, ym + s * 0.35),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.45], fill=0)


def rasterize_raf_string(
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
) -> np.ndarray:
    """Rasterize crisp RAF characters into a 2D float mask [0, 1]."""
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
        draw_raf_glyph(gd, ch, pad, pad, gw, gh, gs, fill=255)
        if mirror_u:
            glyph = glyph.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        px = int(round((uc - u0) * ppm - (gw + 2 * pad) * 0.5))
        py = int(round((v1 - v_center_m) * ppm - (gh + 2 * pad) * 0.5))
        img.paste(glyph, (px, py), glyph)

    img = img.filter(ImageFilter.GaussianBlur(0.65))
    return np.asarray(img, dtype=np.float32) / 255.0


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
# Main 4K Photoreal RAF 2nd TAF Mitchell Mk III (NO-J, HD358) Synthesizer
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, texture_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("[b25j-skin] Loading 4K geometry buffers & 2K Cycles AO...")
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
        ao_path = out / "b25j_camo_ao.png"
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
    print("[b25j-skin] Generating deterministic 3D paint grain, panel & airflow noise...")
    n_broad = value_noise_3d(X, Y, Z, 0.85, 3201)
    n_mid = value_noise_3d(X, Y, Z, 3.8, 3580)
    n_fine = value_noise_3d(X, Y, Z, 15.0, 2525)
    n_micro = value_noise_3d(X, Y, Z, 48.0, 2600)
    n_stream = value_noise_3d(X * 2.3, Y * 0.25, Z * 2.3, 2.3, 2900)
    n_stream_fine = value_noise_3d(X * 5.2, Y * 0.52, Z * 5.2, 4.6, 4545)

    is_fuse = (tag == 0)
    is_wing = (tag == 1)
    is_nacelle = (tag == 2)
    is_tailplane = (tag == 3)
    is_fin = (tag == 4)
    is_ctrl = (tag == 5)
    is_fairing = (tag == 6)

    is_wing_ctrl = is_ctrl & (Y > -4.5)
    is_aileron = is_wing_ctrl & (absX > 5.85)
    is_flap = is_wing_ctrl & (absX <= 5.85)
    is_rudder = is_ctrl & (Y <= -4.5) & (absX > 2.95) & (Z > 0.30)
    is_elevator = is_ctrl & (Y <= -4.5) & (~is_rudder)
    is_fin_all = is_fin | is_rudder
    is_wing_all = is_wing | is_wing_ctrl
    is_fabric = is_aileron | is_elevator | is_rudder

    le_y, te_y = wing_le_te(absX)
    chord = np.maximum(le_y - te_y, 0.30)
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
    # 2. RAF 2ND TAF OCEAN GREY / DARK GREEN / MEDIUM SEA GREY CAMOUFLAGE
    # =========================================================================
    print("[b25j-skin] Synthesizing weathered RAF Ocean Grey / Dark Green / Medium Sea Grey...")

    # Softly undulating lower-fuselage upper-camo -> Medium Sea Grey demarcation
    # Centered around Z = -0.34 m (matching art/aircraft/b25j/scheme.json!)
    demarc_wave = (
        -0.34
        + 0.055 * np.sin(Y * 0.78 + 0.42 * np.sign(X))
        + 0.036 * (n_broad - 0.5) * 2.0
    )
    demarc_wave = np.where(Y > 2.5, demarc_wave - 0.06 * smoothstep(2.5, 4.5, Y), demarc_wave)
    demarc_wave = np.where(Y < -7.0, demarc_wave + 0.08 * smoothstep(-7.0, -9.8, Y), demarc_wave)

    fuse_up_w = smoothstep(-0.055, 0.055, Z - demarc_wave) * smoothstep(-0.48, -0.05, Nz)
    wing_up_w = smoothstep(-0.08, 0.18, Nz)
    tail_up_w = smoothstep(-0.08, 0.18, Nz)
    nac_up_w = smoothstep(-0.34, 0.02, nac_dz) * smoothstep(-0.36, 0.08, Nz)
    fair_up_w = smoothstep(-0.34, -0.14, Z) * smoothstep(-0.22, 0.12, Nz)

    upper_w = np.where(
        is_fuse,
        fuse_up_w,
        np.where(
            is_nacelle,
            nac_up_w,
            np.where(
                is_fin_all,
                1.0,
                np.where(
                    is_fairing,
                    fair_up_w,
                    np.where(is_tailplane | is_elevator, tail_up_w, wing_up_w),
                ),
            ),
        ),
    ).astype(np.float32)

    # Disruptive Dark Green polygons faithfully matching art/aircraft/b25j/scheme.json
    # Planform upper disruptive pattern (wings, nacelles, tailplane, fuselage spine)
    plan_u = (-10.6, 10.6)
    plan_v = (-10.8, 6.2)
    plan_dg_polys = [
        # Port outer wing Dark Green band
        [(-10.5, 2.9), (-6.3, 2.9), (-5.9, 0.9), (-7.1, -1.6), (-9.3, -3.0), (-10.5, -3.0)],
        # Starboard outer wing Dark Green band
        [(10.5, -4.2), (6.9, -4.2), (5.7, -1.4), (6.5, 1.2), (8.7, 2.4), (10.5, 2.4)],
        # Forward fuselage, starboard nacelle & port root Dark Green sweep
        [(3.7, 6.0), (-1.6, 6.0), (-2.3, 1.2), (0.6, -0.9), (3.5, 0.4)],
        # Port inboard wing / nacelle subtle Dark Green shoulder wrap
        [(-3.7, 2.1), (-2.2, 2.1), (-1.9, -1.1), (-3.5, -0.3)],
        # Aft fuselage & tailplane Dark Green disruptive band
        [(2.4, -4.6), (3.5, -7.4), (3.5, -10.8), (0.6, -10.8), (-1.3, -6.2), (0.4, -4.2)],
        # Port tailplane outer Dark Green corner
        [(-3.5, -7.2), (-1.7, -7.2), (-2.2, -10.6), (-3.5, -10.6)],
    ]
    plan_dg_img = rasterize_polygons(plan_dg_polys, plan_u, plan_v, ppm=80, blur_m=0.055)
    # Slight organic airbrush edge perturbation
    dg_plan = sample_2d(
        plan_dg_img,
        X + (n_broad - 0.5) * 0.14,
        Y + (n_mid - 0.5) * 0.08,
        plan_u,
        plan_v,
    )
    del plan_dg_img

    # Side-view Dark Green disruptive pattern (fuselage flanks & twin oval fins)
    side_u = (-10.9, 6.2)
    side_v = (-1.7, 2.85)
    side_dg_polys = [
        # Upper fuselage Dark Green disruptive wave matching scheme.json
        [
            (-11.2, 0.34), (-9.2, 0.44), (-7.6, 0.36), (-6.6, 0.56), (-5.8, 0.40),
            (-4.4, 0.34), (-3.2, 0.56), (-2.2, 0.42), (-0.8, 0.30), (0.6, 0.22),
            (1.6, 0.10), (2.6, 0.16), (3.6, 0.55), (6.4, 0.85), (6.4, 1.35), (-11.2, 1.35),
        ],
        # Cockpit cheek & forward fuselage Dark Green patch
        [(0.4, 0.55), (2.0, 0.62), (3.0, 0.95), (3.6, 1.65), (2.4, 1.60), (1.4, 1.25), (0.4, 1.00)],
        # Twin oval vertical fins Dark Green diagonal swath (leaving leading tip Ocean Grey)
        [(-8.03, 0.25), (-8.83, 0.25), (-9.88, 2.55), (-9.53, 2.85), (-8.33, 2.85), (-8.03, 2.05)],
    ]
    side_dg_img = rasterize_polygons(side_dg_polys, side_u, side_v, ppm=90, blur_m=0.045)
    dg_side = sample_2d(
        side_dg_img,
        Y + (n_broad - 0.5) * 0.12,
        Z + (n_mid - 0.5) * 0.05,
        side_u,
        side_v,
    )
    del side_dg_img

    # Blend planform & side Dark Green seamlessly on fuselage, pure side on fins, pure plan on wings/tail/nacelles
    fuse_side_blend = smoothstep(0.25, 0.72, np.abs(Nx))
    dg_fuse = dg_plan * (1.0 - fuse_side_blend) + dg_side * fuse_side_blend
    dg_w = np.where(
        is_fin_all,
        dg_side,
        np.where(is_fuse, dg_fuse, dg_plan),
    ).astype(np.float32)
    dg_w = smoothstep(0.32, 0.68, dg_w)

    # Stressed-skin panel grid for authentic North American B-25J panel-to-panel tonal & roughness variation
    fuse_y_stops = np.array(
        [-9.4, -8.4, -7.4, -6.4, -5.4, -4.4, -3.4, -2.4, -1.4, -0.4, 0.6, 1.6, 2.6, 3.6],
        dtype=np.float32,
    )
    fuse_z_stops = np.array([-0.80, -0.34, 0.18, 0.68, 1.08], dtype=np.float32)
    fuse_y_bins = np.searchsorted(fuse_y_stops, Y).astype(np.int32)
    fuse_z_bins = np.searchsorted(fuse_z_stops, Z).astype(np.int32)

    wing_x_stops = np.array(
        [1.15, 1.95, 2.85, 3.85, 4.90, 5.95, 7.00, 8.05, 9.05, 9.85],
        dtype=np.float32,
    )
    wing_x_bins = np.searchsorted(wing_x_stops, absX).astype(np.int32)
    wing_c_bins = np.searchsorted(np.array([0.22, 0.48, 0.74], dtype=np.float32), c_frac).astype(np.int32)

    nac_y_stops = np.array([0.38, 1.05, 1.78, 2.58, 3.45, 4.35, 5.05], dtype=np.float32)
    nac_y_bins = np.searchsorted(nac_y_stops, nac_dy).astype(np.int32)
    nac_ang_bins = np.floor(((nac_ang + math.pi) / math.tau) * 6.0).astype(np.int32)

    fin_z_stops = np.array([0.75, 1.35, 1.92, 2.38], dtype=np.float32)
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
    panel_hash2 = (((panel_id + 29) * 214013 + 2531011) & 0x7FFF).astype(np.float32) / 32767.0

    # Operational 2nd TAF weathering: sun-chalking, subtle depot touch-up & panel tone variation
    patch_noise = value_noise_3d(X * 0.60, Y * 0.60, Z * 0.60, 1.0, 3209)
    patch_w = smoothstep(0.56, 0.82, patch_noise) * 0.36
    del patch_noise

    panel_tone = 0.958 + 0.084 * panel_hash
    paint_grain = (
        0.96
        + 0.068 * (n_broad - 0.5)
        + 0.044 * (n_mid - 0.5)
        + 0.024 * (n_fine - 0.5)
        + 0.015 * (n_micro - 0.5)
    )
    sun_fade = np.clip(Nz, 0.0, 1.0) * (0.14 + 0.24 * n_broad)

    og_col = (
        COL_OCEAN_GREY[None, None, :] * (1.0 - sun_fade[:, :, None])
        + COL_OCEAN_FADE[None, None, :] * sun_fade[:, :, None]
    )
    og_col = og_col * (1.0 - patch_w[:, :, None]) + COL_OCEAN_PATCH[None, None, :] * patch_w[:, :, None]

    dg_col = (
        COL_DARK_GREEN[None, None, :] * (1.0 - sun_fade[:, :, None])
        + COL_DARK_GREEN_FADE[None, None, :] * sun_fade[:, :, None]
    )
    dg_col = dg_col * (1.0 - patch_w[:, :, None]) + COL_DARK_GREEN_PATCH[None, None, :] * patch_w[:, :, None]

    upper_col = (og_col * (1.0 - dg_w[:, :, None]) + dg_col * dg_w[:, :, None]) * (panel_tone * paint_grain)[:, :, None]

    msg_col = COL_MED_SEA_GREY[None, None, :] * (
        0.935 + 0.11 * panel_hash[:, :, None] + 0.065 * (n_broad[:, :, None] - 0.5) + 0.032 * (n_mid[:, :, None] - 0.5)
    )

    albedo = msg_col * (1.0 - upper_w[:, :, None]) + upper_col * upper_w[:, :, None]
    del og_col, dg_col, upper_col, msg_col, patch_w

    # Subtle warmer doped-fabric tonal shift on control surfaces
    albedo = np.where(is_fabric[:, :, None], albedo * (0.96 + 0.05 * n_mid[:, :, None]), albedo)

    # =========================================================================
    # 3. NEOPRENE LEADING-EDGE DE-ICER BOOTS (WINGS & TAILPLANE)
    # =========================================================================
    print("[b25j-skin] Painting neoprene leading-edge de-icer boots & RAF 320 Sqn markings...")

    not_nac_le = np.abs(absX - NACELLE_X) > 0.76
    boot_wing = is_wing & (absX > 1.05) & (absX < 9.75) & not_nac_le & (c_frac < 0.088)
    boot_tail = is_tailplane & (absX > 0.70) & (absX < 3.16) & (tc_frac < 0.105)
    deicer_m = np.where(
        boot_wing,
        smoothstep(0.088, 0.072, c_frac),
        np.where(boot_tail, smoothstep(0.105, 0.088, tc_frac), 0.0),
    ).astype(np.float32)
    deicer_col = COL_DEICER_BLACK[None, None, :] * (0.92 + 0.14 * (n_mid[:, :, None] - 0.5))
    albedo = albedo * (1.0 - deicer_m[:, :, None]) + deicer_col * deicer_m[:, :, None]

    # =========================================================================
    # 4. NO. 320 (DUTCH) SQN RAF MITCHELL III (NO-J, HD358) 4K MARKINGS
    # =========================================================================
    mark_grain = 0.94 + 0.10 * (n_mid[:, :, None] - 0.5) + 0.04 * (n_fine[:, :, None] - 0.5)

    # --- A. Type C1 Yellow-Ringed Fuselage Roundels (Y = -5.09, Z = 0.42) ---
    fuse_flank = is_fuse & (absX > 0.35) & (np.abs(Nx) > 0.40) & (Y > -6.0) & (Y < -4.2) & (Z > -0.35) & (Z < 1.20)
    r_fuse_r = np.hypot(Y - (-5.09), Z - 0.42)
    fr_yellow = np.where(fuse_flank, smoothstep(0.616, 0.604, r_fuse_r), 0.0)
    fr_blue = np.where(fuse_flank, smoothstep(0.579, 0.567, r_fuse_r), 0.0)
    fr_white = np.where(fuse_flank, smoothstep(0.411, 0.399, r_fuse_r), 0.0)
    fr_red = np.where(fuse_flank, smoothstep(0.206, 0.194, r_fuse_r), 0.0)

    # --- B. Type C Upper- & Lower-Wing Roundels (|X| = 6.60, Y = -0.68) ---
    wing_up_r = is_wing_all & (Nz > 0.38) & (absX > 5.5) & (absX < 7.7)
    r_wing_u = np.hypot(absX - 6.60, Y - (-0.68))
    wu_blue = np.where(wing_up_r, smoothstep(0.706, 0.694, r_wing_u), 0.0)
    wu_white = np.where(wing_up_r, smoothstep(0.496, 0.484, r_wing_u), 0.0)
    wu_red = np.where(wing_up_r, smoothstep(0.246, 0.234, r_wing_u), 0.0)

    wing_lo_r = is_wing_all & (Nz < -0.38) & (absX > 5.5) & (absX < 7.7)
    r_wing_l = np.hypot(absX - 6.60, Y - (-0.68))
    wl_blue = np.where(wing_lo_r, smoothstep(0.726, 0.714, r_wing_l), 0.0)
    wl_white = np.where(wing_lo_r, smoothstep(0.506, 0.494, r_wing_l), 0.0)
    wl_red = np.where(wing_lo_r, smoothstep(0.246, 0.234, r_wing_l), 0.0)

    # --- C. Type A Twin Oval Fin Flashes (Outer faces ONLY: red forward, white, blue aft) ---
    fin_outer = is_fin_all & ((X * Nx) > 0.35)
    ff_v = smoothstep(1.37, 1.39, Z) * smoothstep(2.51, 2.49, Z)
    ff_red = np.where(fin_outer, smoothstep(-9.206, -9.194, Y) * smoothstep(-8.934, -8.946, Y) * ff_v, 0.0)
    ff_white = np.where(fin_outer, smoothstep(-9.456, -9.444, Y) * smoothstep(-9.190, -9.202, Y) * ff_v, 0.0)
    ff_blue = np.where(fin_outer, smoothstep(-9.706, -9.694, Y) * smoothstep(-9.440, -9.452, Y) * ff_v, 0.0)

    # --- D. No. 320 (Dutch) Squadron Inverted Orange Triangle Below Both Cockpit Sides ---
    tri_zone = is_fuse & (absX > 0.45) & (np.abs(Nx) > 0.45) & (Y > 2.05) & (Y < 2.65) & (Z > 0.66) & (Z < 1.06)
    # Inverted equilateral-ish triangle: top edge Z = 0.98, Y in [2.18, 2.50], bottom apex (2.34, 0.74)
    # Signed distance inside triangle (positive inside):
    # Top edge: 0.98 - Z
    # Left slant (2.18,0.98)->(2.34,0.74): normal (+0.24, +0.16) / hypot = (+0.832, +0.555)
    # Right slant (2.50,0.98)->(2.34,0.74): normal (-0.24, +0.16) / hypot = (-0.832, +0.555)
    d_top = 0.98 - Z
    d_left = (Y - 2.34) * 0.83205 + (Z - 0.74) * 0.55470
    d_right = -(Y - 2.34) * 0.83205 + (Z - 0.74) * 0.55470
    tri_sd = np.minimum(d_top, np.minimum(d_left, d_right))
    tri_black = np.where(tri_zone, smoothstep(-0.011, -0.005, tri_sd), 0.0)
    tri_orange = np.where(tri_zone, smoothstep(0.000, 0.006, tri_sd), 0.0)

    # --- E. Non-Mirrored Sky-Grey 'NO-J' Squadron/Aircraft Codes & 'HD358' Serial ---
    fuse_stbd_code = is_fuse & (X > 0.35) & (Nx > 0.40) & (Y > -7.50) & (Y < -3.05) & (Z > 0.05) & (Z < 0.96)
    fuse_port_code = is_fuse & (X < -0.35) & (Nx < -0.40) & (Y > -7.50) & (Y < -3.05) & (Z > 0.05) & (Z < 0.96)
    code_u_range = (-7.50, -3.05)
    code_v_range = (0.05, 0.96)

    # Starboard (+X, Nx > 0): left is -Y (tail), right is +Y (nose) -> ascending Y, mirror_u=False
    #   'J' at -5.98 (left/aft), Roundel at -5.09, 'NO' at [-3.88, -3.42] -> reads J [O] NO
    #   'HD358' at [-7.12, -6.97, -6.82, -6.67, -6.52] -> reads HD358
    # Port (-X, Nx < 0): left is +Y (nose), right is -Y (tail) -> descending Y, mirror_u=True
    #   'NO' at [-3.42, -3.88] (left/fwd), Roundel at -5.09, 'J' at -5.98 -> reads NO [O] J
    #   'HD358' at [-6.52, -6.67, -6.82, -6.97, -7.12] -> reads HD358
    no_stbd = rasterize_raf_string(
        "NO", [-3.88, -3.42], 0.53, 0.48, 0.33, 0.080,
        code_u_range, code_v_range, ppm=260, mirror_u=False,
    )
    no_port = rasterize_raf_string(
        "NO", [-3.42, -3.88], 0.53, 0.48, 0.33, 0.080,
        code_u_range, code_v_range, ppm=260, mirror_u=True,
    )
    j_stbd = rasterize_raf_string(
        "J", [-5.98], 0.53, 0.48, 0.30, 0.078,
        code_u_range, code_v_range, ppm=260, mirror_u=False,
    )
    j_port = rasterize_raf_string(
        "J", [-5.98], 0.53, 0.48, 0.30, 0.078,
        code_u_range, code_v_range, ppm=260, mirror_u=True,
    )
    ser_ys_stbd = [-7.12, -6.97, -6.82, -6.67, -6.52]
    ser_ys_port = list(reversed(ser_ys_stbd))
    ser_stbd = rasterize_raf_string(
        "HD358", ser_ys_stbd, 0.28, 0.175, 0.112, 0.028,
        code_u_range, code_v_range, ppm=280, mirror_u=False,
    )
    ser_port = rasterize_raf_string(
        "HD358", ser_ys_port, 0.28, 0.175, 0.112, 0.028,
        code_u_range, code_v_range, ppm=280, mirror_u=True,
    )
    codes_grey = np.maximum.reduce([
        np.where(fuse_stbd_code, sample_2d(no_stbd, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_port_code, sample_2d(no_port, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_stbd_code, sample_2d(j_stbd, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_port_code, sample_2d(j_port, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_stbd_code, sample_2d(ser_stbd, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_port_code, sample_2d(ser_port, Y, Z, code_u_range, code_v_range), 0.0),
    ])
    del no_stbd, no_port, j_stbd, j_port, ser_stbd, ser_port

    # --- F. Upper Wing Non-Skid Walkways, Red NO STEP Stencils & Yellow Fuel Caps ---
    wing_walk_m = np.where(
        is_wing & (Nz > 0.45) & (absX > 1.05) & (absX < 2.10) & (c_frac > 0.24) & (c_frac < 0.72),
        smoothstep(1.05, 1.09, absX) * smoothstep(2.10, 2.06, absX)
        * smoothstep(0.24, 0.26, c_frac) * smoothstep(0.72, 0.70, c_frac),
        0.0,
    )
    not_roundel_x = (absX < 5.75) | (absX > 7.45)
    walk_red_line = np.where(
        is_wing_all & (Nz > 0.45) & (absX > 1.05) & (absX < 8.60) & not_roundel_x & (
            (np.abs(c_frac - 0.735) < 0.008)
            | ((np.abs(absX - 2.12) < 0.020) & (c_frac > 0.24) & (c_frac < 0.735))
        ),
        0.88,
        0.0,
    )
    ns_text = "NO STEP"
    ns_u_r = (3.85, 5.55)
    ns_u_l = (-5.55, -3.85)
    ns_v = (-2.45, -1.25)
    ns_img_r = rasterize_raf_string(
        ns_text, [4.22 + i * 0.115 for i in range(len(ns_text))], -1.84,
        0.13, 0.082, 0.020, ns_u_r, ns_v, ppm=240, mirror_u=False,
    )
    ns_img_l = rasterize_raf_string(
        ns_text, [-4.91 + i * 0.115 for i in range(len(ns_text))], -1.84,
        0.13, 0.082, 0.020, ns_u_l, ns_v, ppm=240, mirror_u=False,
    )
    ns_red_r = np.where(is_wing_all & (Nz > 0.45) & (X > 3.90) & (X < 5.50), sample_2d(ns_img_r, X, Y, ns_u_r, ns_v), 0.0)
    ns_red_l = np.where(is_wing_all & (Nz > 0.45) & (X < -3.90) & (X > -5.50), sample_2d(ns_img_l, X, Y, ns_u_l, ns_v), 0.0)
    walk_red_line = np.maximum.reduce([walk_red_line, ns_red_r * 0.90, ns_red_l * 0.90])
    del ns_img_r, ns_img_l, ns_red_r, ns_red_l

    # Yellow fuel-filler cap rings (B-25J self-sealing wing tanks — 4 per wing)
    cap_d = np.full((H, W), 1.0, dtype=np.float32)
    for fx, cf_cap in ((1.62, 0.28), (1.62, 0.50), (4.30, 0.28), (4.30, 0.48)):
        le_c, te_c = wing_le_te(np.array(fx, dtype=np.float32))
        y_cap = float(le_c - cf_cap * (le_c - te_c))
        cap_d = np.minimum(cap_d, np.hypot(absX - fx, Y - y_cap))
    fuel_ring = np.where(
        is_wing & (Nz > 0.45) & (cap_d < 0.075),
        smoothstep(0.075, 0.062, cap_d) * smoothstep(0.038, 0.048, cap_d),
        0.0,
    )

    # Composite RAF markings onto albedo in strict painter's order (outermost -> innermost)
    albedo = albedo * (1.0 - fr_yellow[:, :, None]) + (COL_RAF_YELLOW[None, None, :] * mark_grain) * fr_yellow[:, :, None]
    blue_all = np.maximum.reduce([fr_blue, wu_blue, wl_blue, ff_blue])
    albedo = albedo * (1.0 - blue_all[:, :, None]) + (COL_RAF_BLUE[None, None, :] * mark_grain) * blue_all[:, :, None]
    white_all = np.maximum.reduce([fr_white, wu_white, wl_white, ff_white])
    albedo = albedo * (1.0 - white_all[:, :, None]) + (COL_RAF_WHITE[None, None, :] * mark_grain) * white_all[:, :, None]
    red_all = np.maximum.reduce([fr_red, wu_red, wl_red, ff_red])
    albedo = albedo * (1.0 - red_all[:, :, None]) + (COL_RAF_RED[None, None, :] * mark_grain) * red_all[:, :, None]

    albedo = albedo * (1.0 - tri_black[:, :, None]) + COL_BLACK_TRIM[None, None, :] * tri_black[:, :, None]
    albedo = albedo * (1.0 - tri_orange[:, :, None]) + (COL_DUTCH_ORANGE[None, None, :] * mark_grain) * tri_orange[:, :, None]
    albedo = albedo * (1.0 - codes_grey[:, :, None]) + (COL_CODE_GREY[None, None, :] * mark_grain) * codes_grey[:, :, None]

    walk_col = albedo * 0.54 + COL_WALKWAY[None, None, :] * (0.42 + 0.14 * n_fine[:, :, None])
    albedo = albedo * (1.0 - wing_walk_m[:, :, None]) + walk_col * wing_walk_m[:, :, None]
    albedo = albedo * (1.0 - walk_red_line[:, :, None]) + COL_STENCIL_RED[None, None, :] * walk_red_line[:, :, None]
    albedo = albedo * (1.0 - fuel_ring[:, :, None]) + COL_STENCIL_YELLOW[None, None, :] * fuel_ring[:, :, None]

    marking_mask = np.clip(
        fr_yellow + blue_all + white_all + red_all + tri_black + codes_grey + walk_red_line + fuel_ring,
        0.0,
        1.0,
    )
    del fr_yellow, fr_blue, fr_white, fr_red, wu_blue, wu_white, wu_red, wl_blue, wl_white, wl_red
    del ff_red, ff_white, ff_blue, tri_black, tri_orange, codes_grey, blue_all, white_all, red_all

    # =========================================================================
    # 5. 4K PHYSICAL RELIEF: FLUSH PANEL SEAMS, RIVETS, FABRIC RIBS, DZUS
    # =========================================================================
    print("[b25j-skin] Synthesizing 4K panel seams, flush rivet rows, Dzus fasteners & fabric ribs...")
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

    # Fuselage circumferential ring frames & longitudinal stringer seams
    for fy in fuse_y_stops:
        ew = 0.40 if fy > 1.8 else 0.22
        add_groove(np.abs(Y - float(fy)), is_fuse, 0.0034, 0.46, 0.28, edge_wear=ew)
    for fz in fuse_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fuse & (Y > -9.6) & (Y < 3.7), 0.0032, 0.36, 0.22, edge_wear=0.20)

    # Ventral twin bomb-bay doors (Y in [-2.10, +1.55], center split X = 0, side hinges |X| = 0.56)
    bb_d = np.minimum(
        np.minimum(np.abs(Y - (-2.10)), np.abs(Y - 1.55)) + np.where(absX <= 0.56, 0.0, 1.0),
        np.minimum(np.abs(absX - 0.56), absX) + np.where((Y >= -2.10) & (Y <= 1.55), 0.0, 1.0),
    )
    add_groove(bb_d, is_fuse & (Nz < -0.45), 0.0044, 0.62, 0.42, edge_wear=0.48)
    # Aft crew entrance hatch outline
    hd = np.minimum(
        np.minimum(np.abs(Y - (-4.25)), np.abs(Y - (-3.35))) + np.where(absX <= 0.36, 0.0, 1.0),
        np.abs(absX - 0.36) + np.where((Y >= -4.25) & (Y <= -3.35), 0.0, 1.0),
    )
    add_groove(hd, is_fuse & (Nz < -0.50), 0.0040, 0.54, 0.35, edge_wear=0.42)

    # Wing main spars (22%, 48%, 74% chord) & outer-wing splice seam outboard of gull break
    for cf_s, dep in ((0.22, 0.48), (0.48, 0.40), (0.74, 0.54)):
        add_groove(np.abs(c_frac - cf_s) * chord, is_wing_all & (absX > 0.95) & (absX < 10.1), 0.0038, dep, 0.30, edge_wear=0.28)
    add_groove(np.abs(absX - 3.85), is_wing_all & (c_frac > 0.04) & (c_frac < 0.96), 0.0052, 0.54, 0.36, edge_wear=0.45)
    for wx in wing_x_stops:
        add_groove(np.abs(absX - float(wx)), is_wing_all & (c_frac > 0.05) & (c_frac < 0.96), 0.0034, 0.38, 0.24, edge_wear=0.22)

    # Under-wing fuel-tank & control inspection panels
    for ax0, ax1 in ((1.35, 2.05), (4.10, 4.95), (6.50, 7.25)):
        wd = np.minimum(
            np.minimum(np.abs(absX - ax0), np.abs(absX - ax1)) + np.where((c_frac >= 0.26) & (c_frac <= 0.54), 0.0, 1.0),
            np.minimum(np.abs(c_frac - 0.26) * chord, np.abs(c_frac - 0.54) * chord)
            + np.where((absX >= ax0) & (absX <= ax1), 0.0, 1.0),
        )
        add_groove(wd, is_wing & (Nz < -0.45), 0.0036, 0.46, 0.32, edge_wear=0.38)

    # Wright R-2600-29 Twin Cyclone cowling seams & quick-release Dzus fasteners
    for ny_st in nac_y_stops:
        ew = 0.76 if ny_st < 1.25 else 0.28
        add_groove(np.abs(nac_dy - float(ny_st)), is_nacelle, 0.0038, 0.56, 0.38, edge_wear=ew)
    for n_ang in (-2.2, -1.1, 0.0, 1.1, 2.2):
        ang_d = np.abs(((nac_ang - n_ang + math.pi) % math.tau) - math.pi) * 0.68
        add_groove(ang_d, is_nacelle & (nac_dy > 0.12) & (nac_dy < 4.9), 0.0034, 0.42, 0.28, edge_wear=0.34)

    dzus_ang_mod = np.abs(((nac_ang * 0.68 + 0.054) % 0.108) - 0.054)
    dzus_d = np.minimum(
        np.hypot(np.abs(nac_dy - 0.38), dzus_ang_mod),
        np.hypot(np.abs(nac_dy - 1.05), dzus_ang_mod),
    )
    dzus_ring = np.where(is_nacelle & (nac_dy < 1.35), np.exp(-((dzus_d - 0.009) / 0.0030) ** 2), 0.0)
    dzus_ctr = np.where(is_nacelle & (nac_dy < 1.35), 1.0 - smoothstep(0.0055, 0.0095, dzus_d), 0.0)
    height[:] -= dzus_ring * 0.44
    height[:] += dzus_ctr * 0.15
    cavity[:] *= 1.0 - dzus_ring * 0.34

    # Tailplane, twin fins & twin rudders panel seams + rudder trim tab outlines
    for tx in (1.1, 1.8, 2.5, 3.0):
        add_groove(np.abs(absX - tx), is_tailplane | is_elevator, 0.0034, 0.38, 0.24)
    add_groove(np.abs(tc_frac - 0.34) * t_chord, is_tailplane, 0.0034, 0.40, 0.26)
    for fz in fin_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fin_all, 0.0034, 0.38, 0.24)
    add_groove(np.abs(fc_frac - 0.40) * f_chord, is_fin, 0.0034, 0.40, 0.26)
    rt_d = np.minimum(
        np.minimum(np.abs(Z - 1.50), np.abs(Z - 2.25)) + np.where(Y < -9.56, 0.0, 1.0),
        np.abs(Y - (-9.62)) + np.where((Z >= 1.50) & (Z <= 2.25), 0.0, 1.0),
    )
    add_groove(rt_d, is_rudder, 0.0035, 0.46, 0.32)

    # Inflatable neoprene de-icer boot tube ribs
    boot_rib = np.where(
        deicer_m > 0.5,
        np.cos(np.where(is_tailplane, tc_frac, c_frac) * 180.0) * 0.044,
        0.0,
    )
    height[:] += boot_rib

    # Doped-fabric rib-stitching scallops on ailerons, elevators & twin rudders
    rib_wing = np.cos(absX * 26.0) * 0.088
    rib_tail = np.cos(absX * 28.0) * 0.082
    rib_rudd = np.cos(Z * 28.0) * 0.082
    height[:] += np.where(is_aileron, rib_wing, 0.0)
    height[:] += np.where(is_elevator, rib_tail, 0.0)
    height[:] += np.where(is_rudder, rib_rudd, 0.0)

    # Flush-riveted North American B-25J stressed-skin rivet rows
    riv_y = np.abs(((Y + 0.038) % 0.076) - 0.038)
    riv_x = np.abs(((absX + 0.042) % 0.084) - 0.042)

    riv_fuse_d = np.full((H, W), 1.0, dtype=np.float32)
    for rz in fuse_z_stops:
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Z - float(rz)) - 0.019, riv_y))
    riv_fuse = np.where(is_fuse, 1.0 - smoothstep(0.0038, 0.0072, riv_fuse_d), 0.0)

    riv_wing_d = np.minimum(
        np.hypot(np.abs((c_frac - 0.22) * chord) - 0.020, riv_x),
        np.hypot(np.abs((c_frac - 0.74) * chord) - 0.020, riv_x),
    )
    riv_wing = np.where(is_wing, 1.0 - smoothstep(0.0038, 0.0072, riv_wing_d), 0.0)

    riv_nac_d = np.minimum(
        np.hypot(np.abs(nac_dy - 1.05) - 0.020, np.abs(((nac_ang * 0.68 + 0.034) % 0.068) - 0.034)),
        np.hypot(np.abs(nac_dy - 1.78) - 0.020, np.abs(((nac_ang * 0.68 + 0.034) % 0.068) - 0.034)),
    )
    riv_nac = np.where(is_nacelle, 1.0 - smoothstep(0.0038, 0.0072, riv_nac_d), 0.0)

    riv_all = np.maximum.reduce([riv_fuse, riv_wing, riv_nac])
    height[:] -= riv_all * 0.14
    cavity[:] *= 1.0 - riv_all * 0.11

    # Subtle stressed-skin oil-canning relief across Alclad fuselage & wing bays
    oil_can = (
        np.sin(Y * 5.8 + n_broad * 3.0) * np.sin((absX + Z) * 6.4 + n_mid * 2.4) * 0.048
        + (n_mid - 0.5) * 0.032
        + (n_micro - 0.5) * 0.015
    )
    height[:] += np.where(is_fabric | (deicer_m > 0.5), oil_can * 0.25, oil_can)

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
    # 6. PHYSICALLY BASED PBR ORM + WRIGHT R-2600-29 EXHAUST & OIL STREAKS
    # =========================================================================
    print("[b25j-skin] Computing RAF PBR ORM & Wright R-2600-29 Twin Cyclone exhaust/oil plumes...")

    up_rough = (
        0.64
        + 0.065 * (panel_hash2 - 0.5)
        + 0.058 * (n_broad - 0.5)
        + 0.034 * (n_mid - 0.5)
        + 0.024 * (n_stream - 0.5)
        + 0.030 * dg_w  # Dark Green slightly flatter than Ocean Grey
    ).astype(np.float32)
    msg_rough = (
        0.70
        + 0.055 * (panel_hash2 - 0.5)
        + 0.048 * (n_broad - 0.5)
        + 0.030 * (n_mid - 0.5)
    ).astype(np.float32)

    roughness = msg_rough * (1.0 - upper_w) + up_rough * upper_w
    roughness = np.where(is_fabric, np.maximum(roughness, 0.76 + 0.05 * n_mid), roughness)
    roughness = roughness * (1.0 - deicer_m) + (0.50 + 0.05 * n_mid) * deicer_m
    roughness = roughness * (1.0 - wing_walk_m) + (0.91 + 0.04 * n_fine) * wing_walk_m
    roughness = roughness * (1.0 - marking_mask) + (0.67 + 0.05 * (n_broad - 0.5)) * marking_mask

    metallic = (0.045 * upper_w + 0.032 * (1.0 - upper_w)) * (1.0 - marking_mask)
    metallic += 0.015 * marking_mask
    metallic = np.where(deicer_m > 0.3, 0.02, metallic)

    # --- A. Heavy 14-Cylinder Wright R-2600-29 Twin Cyclone Exhaust Soot Plumes ---
    # Twin Cyclone radials exhaust through individual flame-damper / ejector stacks around
    # the cowling sides, leaving heavy charcoal/burnt-brown/lead-tan streaks across the
    # engine nacelles and across both upper and lower gull-wing surfaces!
    y_exit_ex = NACELLE_FRONT_Y - 0.95  # +1.03 m (aft of cowl flaps / exhaust stacks)
    d_aft_ex = np.clip(y_exit_ex - Y, 0.0, 4.6)
    dx_ctr = absX - NACELLE_X
    turb = 0.75 + 0.42 * n_stream + 0.20 * (n_fine - 0.5)

    sig_ex = 0.34 + 0.22 * (d_aft_ex / 4.2)
    trail_ex = smoothstep(0.0, 0.20, d_aft_ex) * (1.0 - smoothstep(1.90, 4.50, d_aft_ex))
    plume_zone = (is_nacelle | is_wing_all) & (Y < y_exit_ex + 0.20) & (Y > y_exit_ex - 4.60)

    lobe_sides = np.maximum(
        np.exp(-(((dx_ctr - 0.64) / sig_ex) ** 2)),
        np.exp(-(((dx_ctr + 0.64) / (sig_ex * 0.92)) ** 2)) * 0.90,
    )
    soot_core = np.where(plume_zone, lobe_sides * trail_ex * turb * 0.78, 0.0)
    soot_halo = np.where(
        plume_zone,
        np.maximum(
            np.exp(-(((dx_ctr - 0.64) / (sig_ex * 2.0)) ** 2)),
            np.exp(-(((dx_ctr + 0.64) / (sig_ex * 1.9)) ** 2)) * 0.86,
        ) * trail_ex * (0.68 + 0.32 * n_broad) * 0.52,
        0.0,
    )
    soot_lead = np.where(
        plume_zone,
        np.maximum(
            np.exp(-(((dx_ctr - 0.64) / (sig_ex * 0.48)) ** 2)),
            np.exp(-(((dx_ctr + 0.64) / (sig_ex * 0.46)) ** 2)) * 0.82,
        ) * smoothstep(0.0, 0.18, d_aft_ex) * (1.0 - smoothstep(1.25, 3.10, d_aft_ex)) * 0.36,
        0.0,
    )

    # Secondary upper-nacelle & upper-wing cowl-flap exhaust wash trailing over gull wing
    y_exit_up = NACELLE_FRONT_Y - 0.88
    d_aft_up = np.clip(y_exit_up - Y, 0.0, 4.2)
    sig_up = 0.44 + 0.24 * (d_aft_up / 4.0)
    trail_up = smoothstep(0.0, 0.28, d_aft_up) * (1.0 - smoothstep(1.80, 4.10, d_aft_up))
    plume_up = (is_nacelle | is_wing_all) & (Nz > -0.10) & (Y < y_exit_up + 0.18) & (Y > y_exit_up - 4.20)
    lobe_u = np.maximum(
        np.exp(-(((dx_ctr + 0.46) / (sig_up * 0.88)) ** 2)),
        np.exp(-(((dx_ctr - 0.46) / (sig_up * 0.88)) ** 2)),
    )
    soot_core = np.maximum(soot_core, np.where(plume_up, lobe_u * trail_up * turb * 0.52, 0.0))
    soot_halo = np.maximum(soot_halo, np.where(plume_up, np.exp(-((dx_ctr / (sig_up * 1.95)) ** 2)) * trail_up * 0.38, 0.0))

    soot_core = np.clip(soot_core, 0.0, 0.80)
    albedo = albedo * (1.0 - soot_halo[:, :, None]) + COL_SOOT_BROWN[None, None, :] * soot_halo[:, :, None]
    albedo = albedo * (1.0 - soot_core[:, :, None]) + COL_SOOT_DARK[None, None, :] * soot_core[:, :, None]
    albedo = albedo * (1.0 - soot_lead[:, :, None]) + COL_SOOT_LEAD[None, None, :] * soot_lead[:, :, None]

    roughness = roughness * (1.0 - soot_core) + np.maximum(roughness, 0.86 + 0.08 * soot_core) * soot_core
    metallic *= 1.0 - 0.82 * soot_core

    # --- B. Wright R-2600-29 Radial Oil & Hydraulic Seepage Streaks ---
    oil_streaks = smoothstep(0.47, 0.74, 0.58 * n_stream + 0.42 * n_stream_fine)
    oil_nac = np.where(is_nacelle & (nac_dy > 0.85) & (nac_dy < 5.2), oil_streaks * np.where(Nz < -0.05, 0.64, 0.32), 0.0)
    oil_wing_aft = np.where(
        is_wing_all & (np.abs(dx_ctr) < 1.05) & (Y < NACELLE_FRONT_Y - 0.95),
        oil_streaks * np.where(Nz < -0.20, 0.50, 0.25),
        0.0,
    )
    oil_belly = np.where((is_fuse | is_fairing) & (Nz < -0.45) & (Y > -4.0) & (Y < 1.8), oil_streaks * 0.28, 0.0)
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
    print("[b25j-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "b25j_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "b25j_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "b25j_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "b25j_camo_ao.png", optimize=True)

    upper_wing = is_wing & (Nz > 0.5) & valid
    lower_wing = is_wing & (Nz < -0.5) & valid
    print(
        f"  [stats] upper-wing rough: {roughness[upper_wing].mean():.3f} "
        f"(metallic {metallic[upper_wing].mean():.3f}), "
        f"lower-wing rough: {roughness[lower_wing].mean():.3f}, "
        f"soot max: {soot_core.max():.2f}"
    )
    for fn in (
        "b25j_paint_albedo.png",
        "b25j_camo_normal.png",
        "b25j_camo_orm.png",
        "b25j_camo_ao.png",
    ):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_b25j_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
