"""4K photoreal PBR surface & paint synthesizer for the Boeing B-17G-30-BO Flying Fortress.

100% original procedural textures (Protected ADR-0015; zero external image inputs).

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`b17g_camo_ao.png`) baked by `build_b17g.py` and writes:

    <texture_dir>/b17g_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/b17g_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/b17g_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/b17g_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity (matching art/aircraft/b17g/scheme.json):
    Boeing B-17G-30-BO Flying Fortress, serial 42-31909 "Nine-O-Nine",
    codes OR-R, 323rd Bomb Squadron / 91st Bomb Group (Triangle-A),
    1st Bombardment Division, 8th Air Force, RAF Bassingbourn, June 1944.
    Weathered USAAF Olive Drab 41 upper surfaces with Medium Green 42 soft
    edge blotching over Neutral Gray 43 undersides along a subtly undulating
    lower-fuselage demarcation; black neoprene leading-edge de-icer boots;
    crisp pure-vector non-mirrored white OR-R squadron codes on both flanks,
    91st BG Triangle-A markings on vertical fin & starboard upper wing,
    yellow fin serial 231909, USAAF Star-and-Bar national insignias (Spec
    AN-I-9b), yellow NINE-O-NINE & 36-mission yellow bomb tally on port nose,
    wing walkways, red NO STEP stencils & yellow fuel-filler caps, flush
    panel seams, raised/flush rivet rows, Dzus cowl fasteners, stressed-skin
    oil-canning, doped-fabric rib stitching on control surfaces, and heavy
    4x Wright R-1820 Cyclone / General Electric B-22 turbosupercharger
    exhaust soot & radial oil seepage plumes streaming aft over the wings.

Usage:
    python3 tools/blender/build_b17g_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated 1944 USAAF Olive Drab 41 / Neutral Gray 43 colours (sRGB 0..1)
# ---------------------------------------------------------------------------

COL_OD41 = np.array([86, 82, 53], dtype=np.float32) / 255.0               # USAAF Olive Drab 41
COL_OD41_FADE = np.array([104, 96, 68], dtype=np.float32) / 255.0         # Sun-faded OD 41 upper skin
COL_MED_GREEN42 = np.array([65, 79, 51], dtype=np.float32) / 255.0        # USAAF Medium Green 42 blotch
COL_NEUTRAL_GRAY = np.array([116, 118, 112], dtype=np.float32) / 255.0    # USAAF Neutral Gray 43
COL_INSIGNIA_BLUE = np.array([26, 44, 88], dtype=np.float32) / 255.0      # USAAF Insignia Blue
COL_INSIGNIA_WHITE = np.array([232, 230, 222], dtype=np.float32) / 255.0  # Aged Insignia White
COL_YELLOW = np.array([224, 186, 54], dtype=np.float32) / 255.0           # USAAF Identification Yellow
COL_DEICER_BLACK = np.array([30, 31, 33], dtype=np.float32) / 255.0       # Neoprene de-icer boot rubber
COL_WALKWAY = np.array([34, 35, 34], dtype=np.float32) / 255.0            # Gritty non-skid wing walkway
COL_STENCIL_RED = np.array([158, 38, 32], dtype=np.float32) / 255.0       # NO STEP / walkway stencil red
COL_STENCIL_YELLOW = np.array([212, 168, 40], dtype=np.float32) / 255.0   # Fuel filler cap stencil yellow
COL_INCONEL = np.array([116, 108, 98], dtype=np.float32) / 255.0          # Heat-tinted turbo fairing steel
COL_INCONEL_HOT = np.array([84, 70, 58], dtype=np.float32) / 255.0        # Scorched stainless exhaust panel
COL_ALCLAD_CHIP = np.array([168, 174, 179], dtype=np.float32) / 255.0     # Exposed Alclad 24S-T chip
COL_ZINC_PRIMER = np.array([118, 130, 56], dtype=np.float32) / 255.0      # Zinc Chromate primer
COL_SOOT_DARK = np.array([20, 19, 18], dtype=np.float32) / 255.0          # Charcoal GE turbo exhaust soot
COL_SOOT_BROWN = np.array([56, 44, 33], dtype=np.float32) / 255.0         # Warm burnt-carbon exhaust halo
COL_SOOT_LEAD = np.array([96, 90, 78], dtype=np.float32) / 255.0          # 100-octane TEL pale grey-tan core
COL_OIL = np.array([22, 18, 14], dtype=np.float32) / 255.0                # Wright Cyclone radial oil seepage
COL_DIRT = np.array([86, 78, 62], dtype=np.float32) / 255.0               # Wing-walk mud & scuff dust

# Exact B-17G-30-BO geometry references matching tools/blender/build_b17g.py
MAC_LE_S = 5.07
MAC_M = 177.5 * 0.0254
COG_S = MAC_LE_S + 0.25 * MAC_M  # 6.197125 m
NACELLE_X = (3.22, 6.72)
NACELLE_FRONT_S = (3.18, 3.75)
NACELLE_FRONT_Y = (COG_S - NACELLE_FRONT_S[0], COG_S - NACELLE_FRONT_S[1])
NACELLE_Z = (-1.16, -0.89)

_WING_X = np.array(
    [0.00, 1.50, 3.22, 6.72, 10.00, 12.50, 14.60, 14.84, 15.06, 15.27, 15.46, 15.61, 15.72, 15.79, 15.81],
    dtype=np.float32,
)
_WING_LE_Y = (COG_S - np.array(
    [4.710, 4.925, 5.171, 5.672, 6.142, 6.500, 6.801, 6.842, 6.912, 7.018, 7.163, 7.350, 7.568, 7.805, 8.016],
    dtype=np.float32,
)).astype(np.float32)
_WING_TE_Y = (COG_S - np.array(
    [10.890, 10.748, 10.584, 10.252, 9.941, 9.704, 9.504, 9.454, 9.358, 9.216, 9.026, 8.786, 8.516, 8.245, 8.024],
    dtype=np.float32,
)).astype(np.float32)

_TAIL_X = np.array([0.25, 1.00, 2.50, 4.00, 5.20, 6.05, 6.20, 6.35, 6.46, 6.53, 6.55], dtype=np.float32)
_TAIL_LE_Y = (COG_S - np.array(
    [17.199, 17.381, 17.745, 18.109, 18.400, 18.606, 18.655, 18.765, 18.928, 19.152, 19.442],
    dtype=np.float32,
)).astype(np.float32)
_TAIL_TE_Y = (COG_S - np.array(
    [20.632, 20.577, 20.466, 20.355, 20.266, 20.203, 20.165, 20.068, 19.918, 19.710, 19.450],
    dtype=np.float32,
)).astype(np.float32)

def _load_fin_skin_curves():
    """Fin/rudder outline from the committed T.O. 01-20EF-2 digitisation."""
    path = Path(__file__).resolve().parents[2] / "art" / "aircraft" / "b17g" / "profiles.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    for row in data["side"]["rows"]:
        z = float(row["z"]) + 0.675
        if z < 0.05 or z > 4.20:
            continue
        runs = [run for run in row["runs"] if run[0] > 10.0 and run[1] >= 15.0]
        if not runs:
            continue
        le_s, te_s = max(runs, key=lambda run: run[1] - run[0])
        if te_s > 22.3 or le_s >= te_s:
            continue
        rows.append((z, float(le_s), float(te_s)))
    rows.sort()
    if len(rows) > 4:
        zs = [r[0] for r in rows]
        les = [r[1] for r in rows]
        tes = [r[2] for r in rows]
        rows = [
            (
                zs[i],
                sum(les[max(0, i - 1):min(len(rows), i + 2)]) / (min(len(rows), i + 2) - max(0, i - 1)),
                sum(tes[max(0, i - 1):min(len(rows), i + 2)]) / (min(len(rows), i + 2) - max(0, i - 1)),
            )
            for i in range(len(rows))
        ]
    return (
        np.array([r[0] for r in rows], dtype=np.float32),
        (COG_S - np.array([r[1] for r in rows], dtype=np.float32)).astype(np.float32),
        (COG_S - np.array([r[2] for r in rows], dtype=np.float32)).astype(np.float32),
    )


_FIN_Z, _FIN_LE_Y, _FIN_TE_Y = _load_fin_skin_curves()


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
# Pure-vector USAAF 45-deg chamfered stencil glyphs, Star-and-Bar & Triangle-A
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
    elif ch == "E":
        rect(x0, y0, x0 + s, y1)
        rect(x0, y0, x1, y0 + s)
        rect(x0, ym - s * 0.48, x1 - w * 0.14, ym + s * 0.52)
        rect(x0, y1 - s, x1, y1)
    elif ch == "I":
        rect(xm - s * 0.55, y0, xm + s * 0.55, y1)
        rect(x0 + w * 0.14, y0, x1 - w * 0.14, y0 + s * 0.85)
        rect(x0 + w * 0.14, y1 - s * 0.85, x1 - w * 0.14, y1)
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
    elif ch == "1":
        rect(xm - s * 0.55, y0, xm + s * 0.55, y1)
        poly([(x0 + w * 0.16, y0 + s * 1.1), (xm - s * 0.25, y0), (xm + s * 0.55, y0), (xm - s * 0.15, y0 + s * 1.55)])
        rect(x0 + w * 0.12, y1 - s, x1 - w * 0.12, y1)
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
    elif ch == "9":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y1 - s * 1.35),
            (x0 + s, y1 - s * 1.35), (x0 + s, y1 - s), (x1 - s, y1 - s),
            (x1 - s, ym + s * 0.45), (x0 + c, ym + s * 0.45), (x0, ym + s * 0.45 - c),
            (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.45], fill=0)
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


def rasterize_triangle_a(
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    outer_tri: list[tuple[float, float]],
    inner_tri: list[tuple[float, float]],
    a_center: tuple[float, float],
    a_h: float,
    a_w: float,
    a_stroke: float,
    ppm: int = 240,
    mirror_u: bool = False,
) -> tuple[np.ndarray, np.ndarray]:
    """Rasterize 91st BG Triangle-A marking -> (white_outline_and_A, interior_triangle_fill)."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))

    def to_px(u: float, v: float) -> tuple[float, float]:
        return (u - u0) * ppm, (v1 - v) * ppm

    white_img = Image.new("L", (W, H), 0)
    wd = ImageDraw.Draw(white_img)
    wd.polygon([to_px(u, v) for u, v in outer_tri], fill=255)
    wd.polygon([to_px(u, v) for u, v in inner_tri], fill=0)

    inner_img = Image.new("L", (W, H), 0)
    ImageDraw.Draw(inner_img).polygon([to_px(u, v) for u, v in inner_tri], fill=255)

    gw = int(round(a_w * ppm))
    gh = int(round(a_h * ppm))
    gs = max(2, int(round(a_stroke * ppm)))
    pad = 8
    glyph = Image.new("L", (gw + 2 * pad, gh + 2 * pad), 0)
    draw_usaaf_glyph(ImageDraw.Draw(glyph), "A", pad, pad, gw, gh, gs, fill=255)
    if mirror_u:
        glyph = glyph.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    px = int(round((a_center[0] - u0) * ppm - (gw + 2 * pad) * 0.5))
    py = int(round((v1 - a_center[1]) * ppm - (gh + 2 * pad) * 0.5))
    white_img.paste(glyph, (px, py), glyph)

    white_img = white_img.filter(ImageFilter.GaussianBlur(0.75))
    inner_img = inner_img.filter(ImageFilter.GaussianBlur(0.75))
    return (
        np.asarray(white_img, dtype=np.float32) / 255.0,
        np.asarray(inner_img, dtype=np.float32) / 255.0,
    )


def rasterize_bomb_tally(
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 300,
) -> np.ndarray:
    """Rasterize iconic Nine-O-Nine yellow mission-bomb tally rows on port forward nose!

    Port side view: left is +Y (nose), right is -Y (tail).
    Draws 3 neat rows of 12 crisp USAAF 500-lb bomb silhouettes (36 missions by June 1944)
    directly below the yellow NINE-O-NINE nose lettering!
    """
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)

    def to_px(u: float, v: float) -> tuple[float, float]:
        return (u - u0) * ppm, (v1 - v) * ppm

    row_zs = (-0.52, -0.66, -0.80)
    y_start = 3.96
    y_step = -0.102  # moving aft along port nose (well clear of cheek window!)
    for r_idx, rz in enumerate(row_zs):
        cols = 12 if r_idx < 2 else 11
        for ci in range(cols):
            bu = y_start + ci * y_step
            bv = rz
            bw = 0.020
            bh = 0.052
            body = [
                to_px(bu, bv - bh),                     # pointed bomb nose down
                to_px(bu + bw, bv - bh * 0.42),
                to_px(bu + bw, bv + bh * 0.25),
                to_px(bu + bw * 0.45, bv + bh * 0.56),
                to_px(bu + bw * 1.15, bv + bh * 0.90),  # box tail fin right
                to_px(bu + bw * 1.15, bv + bh * 1.00),
                to_px(bu - bw * 1.15, bv + bh * 1.00),  # box tail fin left
                to_px(bu - bw * 1.15, bv + bh * 0.90),
                to_px(bu - bw * 0.45, bv + bh * 0.56),
                to_px(bu - bw, bv + bh * 0.25),
                to_px(bu - bw, bv - bh * 0.42),
            ]
            draw.polygon(body, fill=255)

    img = img.filter(ImageFilter.GaussianBlur(0.60))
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
# Main 4K Photoreal USAAF OD 41 / NG 43 Synthesis Pipeline
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, texture_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("[b17g-skin] Loading 4K geometry buffers & 2K Cycles AO...")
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
        ao_path = out / "b17g_camo_ao.png"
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
    print("[b17g-skin] Generating deterministic 3D paint grain, panel & airflow noise...")
    n_broad = value_noise_3d(X, Y, Z, 0.72, 1944)
    n_mid = value_noise_3d(X, Y, Z, 3.5, 3190)
    n_fine = value_noise_3d(X, Y, Z, 14.0, 4231)
    n_micro = value_noise_3d(X, Y, Z, 48.0, 9109)
    n_stream = value_noise_3d(X * 2.1, Y * 0.22, Z * 2.1, 2.1, 6323)
    n_stream_fine = value_noise_3d(X * 4.8, Y * 0.48, Z * 4.8, 4.3, 7909)

    is_fuse = (tag == 0)
    is_wing = (tag == 1)
    is_nacelle = (tag == 2)
    is_tailplane = (tag == 3)
    is_fin = (tag == 4)
    is_ctrl = (tag == 5)
    is_chin = (tag == 6)
    is_fairing = (tag == 7)

    is_wing_ctrl = is_ctrl & (Y > -8.0)
    is_aileron = is_wing_ctrl & (absX > 9.0)
    is_flap = is_wing_ctrl & (absX <= 9.0)
    is_rudder = is_ctrl & (Y <= -8.0) & (absX < 0.42) & (Z > 0.08)
    is_elevator = is_ctrl & (Y <= -8.0) & (~is_rudder)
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

    # Nearest Wright R-1820-97 Cyclone nacelle centerline (inner 3.22 or outer 6.72)
    use_outer_eng = absX > 4.95
    eng_cx = np.where(use_outer_eng, NACELLE_X[1], NACELLE_X[0]).astype(np.float32)
    eng_fy = np.where(use_outer_eng, NACELLE_FRONT_Y[1], NACELLE_FRONT_Y[0]).astype(np.float32)
    eng_cz = np.where(use_outer_eng, NACELLE_Z[1], NACELLE_Z[0]).astype(np.float32)
    nac_dx = absX - eng_cx
    nac_dz = Z - eng_cz
    nac_dy = eng_fy - Y  # positive moving aft from cowl front
    nac_ang = np.arctan2(nac_dz, nac_dx)

    # =========================================================================
    # 2. USAAF OLIVE DRAB 41 / MEDIUM GREEN 42 BLOTCH / NEUTRAL GRAY 43 BASE
    # =========================================================================
    print("[b17g-skin] Synthesizing weathered USAAF Olive Drab 41, Medium Green 42 & Neutral Gray 43...")

    # Undulating lower-fuselage Olive Drab 41 -> Neutral Gray 43 demarcation (~Z = -1.04 m)
    demarc_wave = (
        -1.04
        + 0.090 * np.sin(Y * 0.58 + 0.6 * np.sign(X))
        + 0.050 * (n_broad - 0.5) * 2.0
    )
    # Slightly higher NG sweep under nose chin turret & rising cleanly along straight rear keel
    demarc_wave = np.where(Y > 3.5, demarc_wave + 0.08 * smoothstep(3.5, 5.2, Y), demarc_wave)
    demarc_wave = np.where(Y < -4.5, demarc_wave + 0.34 * smoothstep(-4.5, -15.5, Y), demarc_wave)

    fuse_od_w = smoothstep(-0.075, 0.075, Z - demarc_wave) * smoothstep(-0.42, -0.05, Nz)
    wing_od_w = smoothstep(-0.08, 0.18, Nz)
    tail_od_w = smoothstep(-0.08, 0.18, Nz)
    nac_od_w = smoothstep(-0.22, 0.08, nac_dz) * smoothstep(-0.35, 0.06, Nz)
    # Bendix chin turret sits below nose -> Neutral Gray 43! Vertical fin/rudder -> Olive Drab 41!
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
                    is_chin,
                    0.0,
                    np.where(is_tailplane | is_elevator, tail_od_w, wing_od_w),
                ),
            ),
        ),
    ).astype(np.float32)

    # Subtle Medium Green 42 blotching along wing/tailplane leading & trailing edges & dorsal fin edge
    # (Authentic factory/depot USAAF B-17G camouflage softening!)
    mg_noise = value_noise_3d(X * 0.65, Y * 0.65, Z * 0.65, 1.0, 4242)
    mg_wing_edge = (
        smoothstep(0.24, 0.06, c_frac) + smoothstep(0.68, 0.88, c_frac)
    ) * smoothstep(0.46, 0.72, mg_noise) * 0.68
    mg_tail_edge = (
        smoothstep(0.26, 0.08, tc_frac) + smoothstep(0.64, 0.85, tc_frac)
    ) * smoothstep(0.48, 0.72, mg_noise) * 0.58
    mg_fin_edge = smoothstep(0.32, 0.08, fc_frac) * smoothstep(0.50, 0.74, mg_noise) * 0.45
    mg_fuse_patch = smoothstep(0.62, 0.82, mg_noise) * smoothstep(0.15, 0.55, Nz) * 0.34
    mg_w = np.clip(
        np.where(
            is_wing_all,
            mg_wing_edge,
            np.where(
                is_tailplane | is_elevator,
                mg_tail_edge,
                np.where(is_fin_all, mg_fin_edge, np.where(is_fuse, mg_fuse_patch, 0.0)),
            ),
        ) * od_w,
        0.0,
        0.72,
    ).astype(np.float32)
    del mg_noise, mg_wing_edge, mg_tail_edge, mg_fin_edge, mg_fuse_patch

    # Stressed-skin panel grid for subtle panel-to-panel tonal & roughness variation
    fuse_y_stops = np.array(
        [-15.2, -14.1, -13.0, -11.9, -10.8, -9.7, -8.6, -7.5, -6.4, -5.3, -4.1, -2.9, -1.7, -0.5, 0.7, 1.9, 3.1, 4.2],
        dtype=np.float32,
    )
    fuse_z_stops = np.array([-1.80, -1.30, -0.78, -0.26, 0.26], dtype=np.float32)
    fuse_y_bins = np.searchsorted(fuse_y_stops, Y).astype(np.int32)
    fuse_z_bins = np.searchsorted(fuse_z_stops, Z).astype(np.int32)

    wing_x_stops = np.array(
        [1.15, 2.25, 3.22, 4.35, 5.55, 6.72, 8.05, 9.45, 10.85, 12.25, 13.65, 14.85],
        dtype=np.float32,
    )
    wing_x_bins = np.searchsorted(wing_x_stops, absX).astype(np.int32)
    wing_c_bins = np.searchsorted(np.array([0.22, 0.48, 0.74], dtype=np.float32), c_frac).astype(np.int32)

    nac_y_stops = np.array([0.45, 1.15, 1.85, 2.65, 3.65, 4.75], dtype=np.float32)
    nac_y_bins = np.searchsorted(nac_y_stops, nac_dy).astype(np.int32)
    nac_ang_bins = np.floor(((nac_ang + math.pi) / math.tau) * 6.0).astype(np.int32)

    fin_z_stops = np.array([0.55, 1.30, 2.05, 2.80, 3.50], dtype=np.float32)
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
                nac_y_bins * 31 + nac_ang_bins * 13 + side_sign * 7 + np.where(use_outer_eng, 53, 19) + 500,
                fuse_y_bins * 19 + fin_z_bins * 11 + side_sign * 5 + tag * 43 + 800,
            ),
        ),
    )
    panel_hash = ((panel_id * 1103515245 + 12345) & 0x7FFF).astype(np.float32) / 32767.0
    panel_hash2 = (((panel_id + 23) * 214013 + 2531011) & 0x7FFF).astype(np.float32) / 32767.0

    # Authentic operational OD 41 weathering: sun-chalking & warm/cool panel shift
    panel_tone = 0.935 + 0.130 * panel_hash
    paint_grain = (
        0.96
        + 0.072 * (n_broad - 0.5)
        + 0.044 * (n_mid - 0.5)
        + 0.025 * (n_fine - 0.5)
        + 0.015 * (n_micro - 0.5)
    )
    sun_fade = np.clip(Nz, 0.0, 1.0) * (0.14 + 0.24 * n_broad)

    od_base = (
        COL_OD41[None, None, :] * (1.0 - sun_fade[:, :, None])
        + COL_OD41_FADE[None, None, :] * sun_fade[:, :, None]
    )
    upper_col = (
        od_base * (1.0 - mg_w[:, :, None])
        + COL_MED_GREEN42[None, None, :] * mg_w[:, :, None]
    ) * (panel_tone * paint_grain)[:, :, None]

    ng_col = COL_NEUTRAL_GRAY[None, None, :] * (
        0.93 + 0.12 * panel_hash[:, :, None] + 0.07 * (n_broad[:, :, None] - 0.5) + 0.035 * (n_mid[:, :, None] - 0.5)
    )

    albedo = ng_col * (1.0 - od_w[:, :, None]) + upper_col * od_w[:, :, None]

    # Subtle warmer doped-fabric tonal shift on control surfaces
    albedo = np.where(is_fabric[:, :, None], albedo * (0.96 + 0.05 * n_mid[:, :, None]), albedo)

    # Heat-tinted Inconel / stainless steel panels around the 4 under-nacelle GE turbosuperchargers
    turbo_bay = (
        is_nacelle
        & (nac_dy > 1.75)
        & (nac_dy < 3.45)
        & (nac_dz < -0.18)
        & (np.abs(nac_dx) < 0.58)
    )
    heat_t = np.clip(0.35 + 0.48 * n_mid + 0.25 * (n_stream - 0.5), 0.0, 1.0)
    inconel_col = (
        COL_INCONEL[None, None, :] * (1.0 - heat_t[:, :, None])
        + COL_INCONEL_HOT[None, None, :] * heat_t[:, :, None]
    ) * (0.94 + 0.09 * (n_fine[:, :, None] - 0.5))
    albedo = np.where(turbo_bay[:, :, None], inconel_col, albedo)

    # Iconic black neoprene rubber de-icer boots on wing, tailplane & vertical fin leading edges!
    not_nac_le = (np.abs(absX - NACELLE_X[0]) > 0.82) & (np.abs(absX - NACELLE_X[1]) > 0.78)
    boot_wing = is_wing & (absX > 1.25) & (absX < 14.85) & not_nac_le & (c_frac < 0.072)
    boot_tail = is_tailplane & (absX > 0.45) & (absX < 6.20) & (tc_frac < 0.095)
    boot_fin = is_fin & (Z > 1.05) & (Z < 3.72) & (fc_frac < 0.085)
    deicer_m = np.where(
        boot_wing,
        smoothstep(0.072, 0.058, c_frac),
        np.where(
            boot_tail,
            smoothstep(0.095, 0.078, tc_frac),
            np.where(boot_fin, smoothstep(0.085, 0.068, fc_frac), 0.0),
        ),
    ).astype(np.float32)
    deicer_col = COL_DEICER_BLACK[None, None, :] * (0.92 + 0.14 * (n_mid[:, :, None] - 0.5))
    albedo = albedo * (1.0 - deicer_m[:, :, None]) + deicer_col * deicer_m[:, :, None]

    # =========================================================================
    # 3. 323RD BS / 91ST BG "NINE-O-NINE" (OR-R) HISTORICAL MARKINGS (4K!)
    # =========================================================================
    print("[b17g-skin] Painting OR-R codes, 91st BG Triangle-A, 231909, Star-and-Bar & Nine-O-Nine tally...")

    # --- A. Fuselage USAAF Star-and-Bar & Non-Mirrored 'OR' / 'R' Squadron Codes ---
    # Clear of staggered waist windows (port Y=-7.60 [-7.96..-7.24], stbd Y=-8.05 [-8.41..-7.69]):
    #   'OR' forward at Y=-6.32, Star-and-Bar centered at Y=-9.95 (bars [-11.04..-8.86]), 'R' aft at Y=-11.95!
    fuse_stbd = is_fuse & (X > 0.38) & (Nx > 0.42) & (Y > -13.2) & (Y < -5.2)
    fuse_port = is_fuse & (X < -0.38) & (Nx < -0.42) & (Y > -13.2) & (Y < -5.2)
    fuse_flank = fuse_stbd | fuse_port

    sb_blue_f, sb_white_f = star_and_bar_masks(Y, Z, -9.95, -0.66, 0.52, star_up_sign=1.0)
    sb_blue_f = np.where(fuse_flank, sb_blue_f, 0.0)
    sb_white_f = np.where(fuse_flank, sb_white_f, 0.0)

    # Non-mirrored OR forward of star, R aft of star on BOTH sides!
    # Starboard (+X, Nx > 0): left is -Y (tail), right is +Y (nose) -> mirror_u=False
    #   'R' aft at -11.95; 'OR' forward with 'O' left (-6.60) and 'R' right (-6.06) -> reads "R [star] OR"
    # Port (-X, Nx < 0): left is +Y (nose), right is -Y (tail) -> mirror_u=True
    #   'OR' forward with 'O' left (-6.06) and 'R' right (-6.60); 'R' aft at -11.95 -> reads "OR [star] R"
    code_u_range = (-12.8, -5.4)
    code_v_range = (-1.30, 0.00)
    or_stbd = rasterize_usaaf_string(
        "OR", [-6.60, -6.06], -0.66, 0.56, 0.37, 0.095,
        code_u_range, code_v_range, ppm=240, mirror_u=False,
    )
    or_port = rasterize_usaaf_string(
        "OR", [-6.06, -6.60], -0.66, 0.56, 0.37, 0.095,
        code_u_range, code_v_range, ppm=240, mirror_u=True,
    )
    r_stbd = rasterize_usaaf_string(
        "R", [-11.95], -0.66, 0.56, 0.37, 0.095,
        code_u_range, code_v_range, ppm=240, mirror_u=False,
    )
    r_port = rasterize_usaaf_string(
        "R", [-11.95], -0.66, 0.56, 0.37, 0.095,
        code_u_range, code_v_range, ppm=240, mirror_u=True,
    )
    m_code_stbd = np.where(
        fuse_stbd,
        np.maximum(sample_2d(or_stbd, Y, Z, code_u_range, code_v_range),
                   sample_2d(r_stbd, Y, Z, code_u_range, code_v_range)),
        0.0,
    )
    m_code_port = np.where(
        fuse_port,
        np.maximum(sample_2d(or_port, Y, Z, code_u_range, code_v_range),
                   sample_2d(r_port, Y, Z, code_u_range, code_v_range)),
        0.0,
    )
    codes_white = np.maximum(m_code_stbd, m_code_port)
    del or_stbd, or_port, r_stbd, r_port, m_code_stbd, m_code_port

    # --- B. Wing USAAF Star-and-Bar (Port Upper & Starboard Lower) ---
    in_wing_up_l = is_wing_all & (Nz > 0.35) & (X < -7.2) & (X > -13.0)
    sb_blue_wu, sb_white_wu = star_and_bar_masks(X, Y, -9.55, -1.83, 0.72, star_up_sign=1.0)
    sb_blue_wu = np.where(in_wing_up_l, sb_blue_wu, 0.0)
    sb_white_wu = np.where(in_wing_up_l, sb_white_wu, 0.0)

    in_wing_lo_r = is_wing_all & (Nz < -0.35) & (X > 7.2) & (X < 13.0)
    sb_blue_wl, sb_white_wl = star_and_bar_masks(X, Y, 9.55, -1.83, 0.72, star_up_sign=1.0)
    sb_blue_wl = np.where(in_wing_lo_r, sb_blue_wl, 0.0)
    sb_white_wl = np.where(in_wing_lo_r, sb_white_wl, 0.0)

    # --- C. 91st BG Triangle-A on Vertical Fin (Both Sides) & Starboard Upper Wing ---
    # Vertical fin fixed region at Z=2.2..3.4 spans Y ~ -14.26..-12.60 -> centered cleanly at Y=-13.42!
    fin_stbd = is_fin & (Nx > 0.35) & (Z > 1.20) & (Z < 3.88)
    fin_port = is_fin & (Nx < -0.35) & (Z > 1.20) & (Z < 3.88)
    fin_u_range = (-15.3, -12.0)
    fin_v_range = (1.25, 3.85)

    fin_tri_outer = [(-14.08, 2.24), (-13.42, 3.38), (-12.76, 2.24)]
    fin_tri_inner = [(-13.84, 2.38), (-13.42, 3.12), (-13.00, 2.38)]
    ft_w_stbd, _ = rasterize_triangle_a(
        fin_u_range, fin_v_range, fin_tri_outer, fin_tri_inner,
        (-13.42, 2.63), 0.36, 0.28, 0.068, ppm=260, mirror_u=False,
    )
    ft_w_port, _ = rasterize_triangle_a(
        fin_u_range, fin_v_range, fin_tri_outer, fin_tri_inner,
        (-13.42, 2.63), 0.36, 0.28, 0.068, ppm=260, mirror_u=True,
    )
    fin_tri_white = np.maximum(
        np.where(fin_stbd, sample_2d(ft_w_stbd, Y, Z, fin_u_range, fin_v_range), 0.0),
        np.where(fin_port, sample_2d(ft_w_port, Y, Z, fin_u_range, fin_v_range), 0.0),
    )

    # Yellow fin serial '231909' directly below Triangle-A (Z = 1.90, completely inside fin!)
    ser_ys_stbd = [-13.98, -13.76, -13.54, -13.32, -13.10, -12.88]
    ser_ys_port = list(reversed(ser_ys_stbd))
    ser_stbd_img = rasterize_usaaf_string(
        "231909", ser_ys_stbd, 1.90, 0.24, 0.145, 0.036,
        fin_u_range, fin_v_range, ppm=260, mirror_u=False,
    )
    ser_port_img = rasterize_usaaf_string(
        "231909", ser_ys_port, 1.90, 0.24, 0.145, 0.036,
        fin_u_range, fin_v_range, ppm=260, mirror_u=True,
    )
    fin_serial_y = np.maximum(
        np.where(fin_stbd, sample_2d(ser_stbd_img, Y, Z, fin_u_range, fin_v_range), 0.0),
        np.where(fin_port, sample_2d(ser_port_img, Y, Z, fin_u_range, fin_v_range), 0.0),
    )
    del ft_w_stbd, ft_w_port, ser_stbd_img, ser_port_img

    # Starboard upper wing 91st BG Triangle-A (X = +9.50, centered cleanly within chord Y in [+0.12..-3.79])
    in_wing_up_r = is_wing_all & (Nz > 0.35) & (X > 7.8) & (X < 11.4)
    w_tri_u = (8.0, 11.1)
    w_tri_v = (-3.1, -0.5)
    wt_w, _ = rasterize_triangle_a(
        w_tri_u, w_tri_v,
        [(8.66, -2.55), (9.50, -1.13), (10.34, -2.55)],
        [(8.92, -2.39), (9.50, -1.39), (10.08, -2.39)],
        (9.50, -2.05), 0.50, 0.38, 0.095, ppm=240, mirror_u=False,
    )
    wing_tri_white = np.where(in_wing_up_r, sample_2d(wt_w, X, Y, w_tri_u, w_tri_v), 0.0)
    del wt_w

    # --- D. Port Forward Nose "NINE-O-NINE" & Yellow 36-Mission Bomb Tally ---
    nose_port = is_fuse & (X < -0.45) & (Nx < -0.42) & (Y > 2.35) & (Y < 4.25) & (Z > -1.10) & (Z < -0.02)
    nose_u_range = (2.45, 4.20)
    nose_v_range = (-1.05, -0.05)
    name_str = "NINE-O-NINE"
    # Descending Y on port side so nose (+Y, left) reads 'N' -> tail (-Y, right) reads 'E'!
    name_ys = [3.98 - i * 0.120 for i in range(len(name_str))]
    nose_name_img = rasterize_usaaf_string(
        name_str, name_ys, -0.30, 0.155, 0.095, 0.025,
        nose_u_range, nose_v_range, ppm=300, mirror_u=True,
    )
    tally_img = rasterize_bomb_tally(nose_u_range, nose_v_range, ppm=300)
    nose_yellow = np.where(
        nose_port,
        np.maximum(
            sample_2d(nose_name_img, Y, Z, nose_u_range, nose_v_range),
            sample_2d(tally_img, Y, Z, nose_u_range, nose_v_range),
        ),
        0.0,
    )
    del nose_name_img, tally_img

    # --- E. Upper Wing Non-Skid Walkways, Red NO STEP Stencils & Yellow Fuel Caps ---
    not_nac = (np.abs(absX - NACELLE_X[0]) > 0.78) & (np.abs(absX - NACELLE_X[1]) > 0.74)
    wing_walk_m = np.where(
        is_wing & (Nz > 0.45) & (absX > 1.25) & (absX < 6.00) & not_nac & (c_frac > 0.46) & (c_frac < 0.62),
        smoothstep(1.25, 1.30, absX) * smoothstep(6.00, 5.95, absX)
        * smoothstep(0.46, 0.48, c_frac) * smoothstep(0.62, 0.60, c_frac),
        0.0,
    )
    # Crisp red walkway warning boundaries & trailing-edge flap/aileron NO STEP lines
    walk_red_line = np.where(
        is_wing_all & (Nz > 0.45) & (absX > 1.22) & (absX < 9.10) & (
            (np.abs(c_frac - 0.725) < 0.0068)
            | ((np.abs(c_frac - 0.448) < 0.0055) & (absX < 6.05) & not_nac)
            | ((np.abs(c_frac - 0.632) < 0.0055) & (absX < 6.05) & not_nac)
        ),
        0.88,
        0.0,
    )
    # Stenciled red "NO STEP" warning text inboard on both upper flaps!
    ns_u = (1.5, 9.0)
    ns_v = (-4.5, -2.2)
    ns_text = "NO STEP"
    ns_img_r = rasterize_usaaf_string(
        ns_text, [4.65 + i * 0.115 for i in range(len(ns_text))], -3.38,
        0.13, 0.082, 0.020, ns_u, ns_v, ppm=240, mirror_u=False,
    )
    ns_red_r = np.where(is_wing_all & (Nz > 0.45) & (X > 4.2) & (X < 5.8), sample_2d(ns_img_r, X, Y, ns_u, ns_v), 0.0)
    ns_red_l = np.where(is_wing_all & (Nz > 0.45) & (X < -4.2) & (X > -5.8), sample_2d(ns_img_r, -X, Y, ns_u, ns_v), 0.0)
    walk_red_line = np.maximum.reduce([walk_red_line, ns_red_r * 0.90, ns_red_l * 0.90])
    del ns_img_r, ns_red_r, ns_red_l

    # Yellow fuel-filler cap rings (Tokyo tanks & main tanks — 4 per wing!)
    cap_d = np.full((H, W), 1.0, dtype=np.float32)
    for fx, cf_cap in ((2.10, 0.30), (4.85, 0.30), (5.55, 0.30), (8.15, 0.32)):
        le_c, te_c = wing_le_te(np.array(fx, dtype=np.float32))
        y_cap = float(le_c - cf_cap * (le_c - te_c))
        cap_d = np.minimum(cap_d, np.hypot(absX - fx, Y - y_cap))
    fuel_ring = np.where(
        is_wing & (Nz > 0.45) & (cap_d < 0.088),
        smoothstep(0.088, 0.074, cap_d) * smoothstep(0.048, 0.058, cap_d),
        0.0,
    )

    # Composite markings onto albedo
    mark_grain = 0.94 + 0.10 * (n_mid[:, :, None] - 0.5) + 0.04 * (n_fine[:, :, None] - 0.5)
    blue_all = np.maximum.reduce([sb_blue_f, sb_blue_wu, sb_blue_wl])
    white_all = np.maximum.reduce([sb_white_f, sb_white_wu, sb_white_wl, codes_white, fin_tri_white, wing_tri_white])
    yellow_all = np.maximum(fin_serial_y, nose_yellow)

    albedo = albedo * (1.0 - blue_all[:, :, None]) + (COL_INSIGNIA_BLUE[None, None, :] * mark_grain) * blue_all[:, :, None]
    albedo = albedo * (1.0 - white_all[:, :, None]) + (COL_INSIGNIA_WHITE[None, None, :] * mark_grain) * white_all[:, :, None]
    albedo = albedo * (1.0 - yellow_all[:, :, None]) + (COL_YELLOW[None, None, :] * mark_grain) * yellow_all[:, :, None]

    walk_col = albedo * 0.56 + COL_WALKWAY[None, None, :] * (0.40 + 0.14 * n_fine[:, :, None])
    albedo = albedo * (1.0 - wing_walk_m[:, :, None]) + walk_col * wing_walk_m[:, :, None]
    albedo = albedo * (1.0 - walk_red_line[:, :, None]) + COL_STENCIL_RED[None, None, :] * walk_red_line[:, :, None]
    albedo = albedo * (1.0 - fuel_ring[:, :, None]) + COL_STENCIL_YELLOW[None, None, :] * fuel_ring[:, :, None]

    marking_mask = np.clip(blue_all + white_all + yellow_all + walk_red_line + fuel_ring, 0.0, 1.0)
    del sb_blue_f, sb_white_f, sb_blue_wu, sb_white_wu, sb_blue_wl, sb_white_wl
    del codes_white, fin_tri_white, wing_tri_white, fin_serial_y, nose_yellow, blue_all, white_all, yellow_all

    # =========================================================================
    # 4. 4K PHYSICAL RELIEF: FLUSH PANEL SEAMS, RIVETS, FABRIC RIBS, DZUS
    # =========================================================================
    print("[b17g-skin] Synthesizing 4K recessed panel seams, raised/flush rivets, fabric ribs & Dzus...")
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
        ew = 0.45 if fy > 2.0 else 0.22
        add_groove(np.abs(Y - float(fy)), is_fuse, 0.0038, 0.48, 0.30, edge_wear=ew)
    for fz in fuse_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fuse & (Y > -15.4) & (Y < 4.7), 0.0034, 0.38, 0.24, edge_wear=0.22)

    # Belly bomb-bay doors (Y in [-2.6, +1.6], i.e. s in [4.6, 8.8])
    in_bomb_bay = is_fuse & (Y >= -2.65) & (Y <= 1.65) & (Nz < -0.35) & (absX < 0.85)
    add_groove(absX, in_bomb_bay, 0.0072, 0.70, 0.46, edge_wear=0.45)
    add_groove(np.abs(absX - 0.66), in_bomb_bay, 0.0055, 0.56, 0.38, edge_wear=0.34)
    for by in (-2.6, -1.2, 0.2, 1.6):
        add_groove(np.abs(Y - by), in_bomb_bay, 0.0044, 0.48, 0.32, edge_wear=0.28)

    # Starboard aft main crew entry door & forward/nose access hatches
    for hy0, hy1, hz0, hz1, side_cond in (
        (-12.85, -12.05, -1.38, -0.18, (X > 0.40) & (Nx > 0.48)),   # Starboard aft crew entry door
        (2.40, 3.15, -1.62, -0.96, np.abs(Nx) > 0.50),              # Forward nose equipment hatch
        (-6.20, -5.45, -1.48, -0.78, np.abs(Nx) > 0.50),            # Radio/ammo service hatch
    ):
        hd = np.minimum(
            np.minimum(np.abs(Y - hy0), np.abs(Y - hy1)) + np.where((Z >= hz0) & (Z <= hz1), 0.0, 1.0),
            np.minimum(np.abs(Z - hz0), np.abs(Z - hz1)) + np.where((Y >= hy0) & (Y <= hy1), 0.0, 1.0),
        )
        add_groove(hd, is_fuse & side_cond, 0.0040, 0.58, 0.38, edge_wear=0.58)

    # Wing main spars (22%, 48%, 74% chord) & spanwise skin panel joints
    for cf_s, dep in ((0.22, 0.50), (0.48, 0.42), (0.74, 0.54)):
        add_groove(np.abs(c_frac - cf_s) * chord, is_wing_all & (absX > 1.15) & (absX < 15.2), 0.0040, dep, 0.32, edge_wear=0.30)
    for wx in wing_x_stops:
        add_groove(np.abs(absX - float(wx)), is_wing_all & (c_frac > 0.05) & (c_frac < 0.96), 0.0036, 0.42, 0.26, edge_wear=0.24)

    # Under-wing fuel-tank & supercharger duct inspection hatches
    for ax0, ax1 in ((1.55, 2.55), (4.45, 5.75), (7.80, 9.10)):
        wd = np.minimum(
            np.minimum(np.abs(absX - ax0), np.abs(absX - ax1)) + np.where((c_frac >= 0.28) & (c_frac <= 0.52), 0.0, 1.0),
            np.minimum(np.abs(c_frac - 0.28) * chord, np.abs(c_frac - 0.52) * chord)
            + np.where((absX >= ax0) & (absX <= ax1), 0.0, 1.0),
        )
        add_groove(wd, is_wing & (Nz < -0.45), 0.0038, 0.48, 0.34, edge_wear=0.42)

    # 4x Wright R-1820-97 Cyclone radial cowling seams & Dzus cowl fasteners
    for ny_st in nac_y_stops:
        ew = 0.78 if ny_st < 1.95 else 0.26
        add_groove(np.abs(nac_dy - float(ny_st)), is_nacelle, 0.0038, 0.56, 0.38, edge_wear=ew)
    for n_ang in (-2.2, -1.1, 0.0, 1.1, 2.2):
        ang_d = np.abs(((nac_ang - n_ang + math.pi) % math.tau) - math.pi) * 0.74
        add_groove(ang_d, is_nacelle & (nac_dy > 0.18) & (nac_dy < 5.0), 0.0035, 0.42, 0.28, edge_wear=0.34)

    # Quick-release Dzus fasteners around forward radial cowl ring seams
    dzus_ang_mod = np.abs(((nac_ang * 0.74 + 0.062) % 0.124) - 0.062)
    dzus_d = np.minimum(
        np.hypot(np.abs(nac_dy - 0.45), dzus_ang_mod),
        np.hypot(np.abs(nac_dy - 1.15), dzus_ang_mod),
    )
    dzus_ring = np.where(is_nacelle & (nac_dy < 1.65), np.exp(-((dzus_d - 0.009) / 0.0030) ** 2), 0.0)
    dzus_ctr = np.where(is_nacelle & (nac_dy < 1.65), 1.0 - smoothstep(0.0055, 0.0095, dzus_d), 0.0)
    height[:] -= dzus_ring * 0.44
    height[:] += dzus_ctr * 0.15
    cavity[:] *= 1.0 - dzus_ring * 0.34

    # Tailplane, dorsal fin & rudder panel seams + rudder trim tab outline
    for tx in (1.4, 2.8, 4.2, 5.5):
        add_groove(np.abs(absX - tx), is_tailplane | is_elevator, 0.0034, 0.38, 0.24)
    add_groove(np.abs(tc_frac - 0.34) * t_chord, is_tailplane, 0.0034, 0.40, 0.26)
    for fz in fin_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fin_all, 0.0034, 0.38, 0.24)
    add_groove(np.abs(fc_frac - 0.38) * f_chord, is_fin, 0.0034, 0.40, 0.26)
    # Rudder trim tab outline measured from the T.O. side view: top edge at
    # z = 1.23, slanted inboard edge from (Y -15.06, z 1.23) to (Y -15.24, z 0.13)
    # and the bottom seam at z = 0.13 on the outer trailing edge.
    tab_top = 1.48
    tab_btm = 0.22
    tab_frac = np.clip((Z - tab_btm) / (tab_top - tab_btm), 0.0, 1.0)
    tab_inboard_y = -15.24 + 0.18 * tab_frac
    rt_d = np.minimum(np.abs(Y - tab_inboard_y), np.minimum(np.abs(Z - tab_top), np.abs(Z - tab_btm)))
    add_groove(rt_d, is_rudder & (Z >= tab_btm - 0.02) & (Z <= tab_top + 0.02) & (Y <= tab_inboard_y + 0.02), 0.0035, 0.46, 0.32)

    # Authentic doped-fabric rib-stitching scallops on ailerons, elevators & rudder!
    rib_wing = np.cos(absX * 26.0) * 0.088
    rib_tail = np.cos(absX * 28.0) * 0.082
    rib_rudd = np.cos(Z * 28.0) * 0.082
    height[:] += np.where(is_aileron, rib_wing, 0.0)
    height[:] += np.where(is_elevator, rib_tail, 0.0)
    height[:] += np.where(is_rudder, rib_rudd, 0.0)

    # Raised/flush rivet rows bordering fuselage stringers, wing spars & radial cowl rings
    riv_y = np.abs(((Y + 0.042) % 0.084) - 0.042)
    riv_x = np.abs(((absX + 0.045) % 0.090) - 0.045)

    riv_fuse_d = np.full((H, W), 1.0, dtype=np.float32)
    for rz in fuse_z_stops:
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Z - float(rz)) - 0.022, riv_y))
    riv_fuse = np.where(is_fuse, 1.0 - smoothstep(0.0042, 0.0078, riv_fuse_d), 0.0)

    riv_wing_d = np.minimum(
        np.hypot(np.abs((c_frac - 0.22) * chord) - 0.024, riv_x),
        np.hypot(np.abs((c_frac - 0.74) * chord) - 0.024, riv_x),
    )
    riv_wing = np.where(is_wing, 1.0 - smoothstep(0.0042, 0.0078, riv_wing_d), 0.0)

    riv_nac_d = np.minimum(
        np.hypot(np.abs(nac_dy - 1.15) - 0.022, np.abs(((nac_ang * 0.74 + 0.036) % 0.072) - 0.036)),
        np.hypot(np.abs(nac_dy - 1.85) - 0.022, np.abs(((nac_ang * 0.74 + 0.036) % 0.072) - 0.036)),
    )
    riv_nac = np.where(is_nacelle, 1.0 - smoothstep(0.0042, 0.0078, riv_nac_d), 0.0)

    riv_all = np.maximum.reduce([riv_fuse, riv_wing, riv_nac])
    # Boeing B-17G used raised brazier-head rivets across aft fuselage & flush forward!
    riv_sign = np.where(is_fuse & (Y < -3.0), +0.16, -0.15).astype(np.float32)
    height[:] += riv_all * riv_sign
    cavity[:] *= 1.0 - riv_all * 0.10

    # Stressed-skin oil-canning across the large Alclad fuselage & wing bays
    oil_can = (
        np.sin(Y * 5.2 + n_broad * 3.0) * np.sin((absX + Z) * 6.0 + n_mid * 2.4) * 0.052
        + (n_mid - 0.5) * 0.036
        + (n_micro - 0.5) * 0.016
    )
    height[:] += np.where(is_fabric | (deicer_m > 0.5), oil_can * 0.28, oil_can)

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
    # 5. PHYSICALLY BASED PBR ORM + HEAVY GE TURBOSUPERCHARGER SOOT & OIL
    # =========================================================================
    print("[b17g-skin] Computing OD 41 / NG 43 PBR ORM & 4x GE turbosupercharger exhaust/oil plumes...")

    od_rough = (
        0.64
        + 0.065 * (panel_hash2 - 0.5)
        + 0.060 * (n_broad - 0.5)
        + 0.035 * (n_mid - 0.5)
        + 0.025 * (n_stream - 0.5)
    ).astype(np.float32)
    ng_rough = (
        0.74
        + 0.055 * (panel_hash2 - 0.5)
        + 0.050 * (n_broad - 0.5)
        + 0.030 * (n_mid - 0.5)
    ).astype(np.float32)

    roughness = ng_rough * (1.0 - od_w) + od_rough * od_w
    roughness = np.where(is_fabric, np.maximum(roughness, 0.75 + 0.05 * n_mid), roughness)
    roughness = roughness * (1.0 - deicer_m) + (0.54 + 0.05 * n_mid) * deicer_m
    roughness = roughness * (1.0 - wing_walk_m) + (0.91 + 0.04 * n_fine) * wing_walk_m
    roughness = roughness * (1.0 - marking_mask) + (0.68 + 0.05 * (n_broad - 0.5)) * marking_mask
    roughness = np.where(turbo_bay, 0.44 + 0.10 * n_mid, roughness)

    metallic = (0.045 * od_w + 0.030 * (1.0 - od_w)) * (1.0 - marking_mask) + 0.02 * marking_mask
    metallic = np.where(deicer_m > 0.3, 0.02, metallic)
    metallic = np.where(turbo_bay, 0.68, metallic)

    # --- A. Heavy 4x Wright R-1820 Cyclone / GE Turbosupercharger Exhaust & Oil Plumes ---
    # Iconic 8th AF B-17G combat signature: broad dark charcoal soot, warm burnt-carbon halos &
    # 100-octane leaded pale grey-tan streaks streaming straight aft across BOTH upper and lower
    # wings behind all four nacelles & cowl-flap rings!
    soot_core = np.zeros((H, W), dtype=np.float32)
    soot_halo = np.zeros((H, W), dtype=np.float32)
    soot_lead = np.zeros((H, W), dtype=np.float32)

    for ex_x, ex_fy in zip(NACELLE_X, NACELLE_FRONT_Y):
        # Upper-wing turbosupercharger / cowl-flap exhaust wash (starts just aft of cowl flaps!)
        y_exit_up = ex_fy - 1.15
        d_aft_up = np.clip(y_exit_up - Y, 0.0, 6.2)
        dx_c = absX - ex_x
        sig_up = 0.48 + 0.28 * (d_aft_up / 5.0)
        trail_up = smoothstep(0.0, 0.35, d_aft_up) * (1.0 - smoothstep(2.60, 6.05, d_aft_up))
        turb = 0.74 + 0.42 * n_stream + 0.20 * (n_fine - 0.5)

        plume_up = (is_nacelle | is_wing_all) & (Nz > -0.15) & (Y < y_exit_up + 0.25) & (Y > y_exit_up - 6.20)
        # Dual-lobed plume sweeping smoothly across nacelle shoulders & over upper wing trailing edge!
        lobe_l = np.exp(-(((dx_c + 0.52) / (sig_up * 0.92)) ** 2))
        lobe_r = np.exp(-(((dx_c - 0.52) / (sig_up * 0.92)) ** 2))
        lobe_c = np.exp(-((dx_c / (sig_up * 1.15)) ** 2)) * 0.78
        env_up = np.maximum(np.maximum(lobe_l, lobe_r), lobe_c)

        sc_u = np.where(plume_up, env_up * trail_up * turb * 0.58, 0.0)
        sh_u = np.where(plume_up, np.exp(-((dx_c / (sig_up * 2.15)) ** 2)) * trail_up * (0.68 + 0.32 * n_broad) * 0.44, 0.0)
        sl_u = np.where(
            plume_up,
            np.maximum(lobe_l, lobe_r) * smoothstep(0.0, 0.28, d_aft_up) * (1.0 - smoothstep(1.60, 3.90, d_aft_up)) * 0.34,
            0.0,
        )

        # Lower-wing GE B-22 turbosupercharger direct wastegate exhaust blast!
        y_exit_lo = ex_fy - 2.35
        d_aft_lo = np.clip(y_exit_lo - Y, 0.0, 4.8)
        sig_lo = 0.34 + 0.24 * (d_aft_lo / 4.2)
        trail_lo = smoothstep(0.0, 0.22, d_aft_lo) * (1.0 - smoothstep(1.80, 4.70, d_aft_lo))
        plume_lo = (is_nacelle | is_wing_all) & (Nz < 0.10) & (Y < y_exit_lo + 0.20) & (Y > y_exit_lo - 4.80)
        sc_l = np.where(plume_lo, np.exp(-((dx_c / sig_lo) ** 2)) * trail_lo * turb * 0.78, 0.0)
        sh_l = np.where(plume_lo, np.exp(-((dx_c / (sig_lo * 1.90)) ** 2)) * trail_lo * (0.68 + 0.32 * n_broad) * 0.54, 0.0)
        sl_l = np.where(
            plume_lo,
            np.exp(-((dx_c / (sig_lo * 0.55)) ** 2))
            * smoothstep(0.0, 0.20, d_aft_lo) * (1.0 - smoothstep(1.20, 3.00, d_aft_lo)) * 0.40,
            0.0,
        )

        np.maximum(soot_core, np.maximum(sc_u, sc_l), out=soot_core)
        np.maximum(soot_halo, np.maximum(sh_u, sh_l), out=soot_halo)
        np.maximum(soot_lead, np.maximum(sl_u, sl_l), out=soot_lead)

    soot_core = np.clip(soot_core, 0.0, 0.80)
    albedo = albedo * (1.0 - soot_halo[:, :, None]) + COL_SOOT_BROWN[None, None, :] * soot_halo[:, :, None]
    albedo = albedo * (1.0 - soot_core[:, :, None]) + COL_SOOT_DARK[None, None, :] * soot_core[:, :, None]
    albedo = albedo * (1.0 - soot_lead[:, :, None]) + COL_SOOT_LEAD[None, None, :] * soot_lead[:, :, None]

    roughness = roughness * (1.0 - soot_core) + np.maximum(roughness, 0.86 + 0.08 * soot_core) * soot_core
    metallic *= 1.0 - 0.82 * soot_core

    # --- B. Wright R-1820 Radial Oil Seepage Streaks (Cowl Flaps, Nacelle Bellies & Bomb-Bay) ---
    oil_streaks = smoothstep(0.48, 0.74, 0.58 * n_stream + 0.42 * n_stream_fine)
    oil_nac = np.where(is_nacelle & (nac_dy > 1.05) & (nac_dy < 5.20), oil_streaks * np.where(Nz < -0.10, 0.58, 0.28), 0.0)
    oil_wing_aft = np.where(
        is_wing_all & (np.abs(absX - eng_cx) < 0.95) & (Y < eng_fy - 1.40),
        oil_streaks * np.where(Nz < -0.20, 0.44, 0.22),
        0.0,
    )
    oil_belly = np.where(is_fuse & (Nz < -0.50) & (Y > -4.5) & (Y < 2.2), oil_streaks * 0.28, 0.0)
    oil_w = np.maximum.reduce([oil_nac, oil_wing_aft, oil_belly])
    albedo = albedo * (1.0 - oil_w[:, :, None]) + COL_OIL[None, None, :] * oil_w[:, :, None]
    roughness = roughness * (1.0 - oil_w) + 0.24 * oil_w

    # --- C. Crew Wing-Walk Boot Scuffing & Subtle Alclad 24S-T Paint Micro-Chipping ---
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
            | (is_nacelle & (nac_dy < 0.48))
            | (wing_walk_m > 0.30)
        ),
        smoothstep(0.66, 0.79, chip_grain + 0.06 * wear_edge_prox) * chip_cluster * 0.52,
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
    # 6. SAVE 4K ALBEDO, 4K NORMAL, 2K ORM & 2K AO
    # =========================================================================
    print("[b17g-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "b17g_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "b17g_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "b17g_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "b17g_camo_ao.png", optimize=True)

    upper_wing = is_wing & (Nz > 0.5) & valid
    lower_wing = is_wing & (Nz < -0.5) & valid
    print(
        f"  [stats] upper-wing rough: {roughness[upper_wing].mean():.3f} "
        f"(metallic {metallic[upper_wing].mean():.3f}), "
        f"lower-wing rough: {roughness[lower_wing].mean():.3f}, "
        f"soot max: {soot_core.max():.2f}"
    )
    for fn in (
        "b17g_paint_albedo.png",
        "b17g_camo_normal.png",
        "b17g_camo_orm.png",
        "b17g_camo_ao.png",
    ):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_b17g_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
