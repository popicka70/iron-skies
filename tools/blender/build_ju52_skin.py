"""4K photoreal PBR corrugated Duralumin (Wellblech) & paint synthesizer for the Junkers Ju 52/3m.

100% original procedural textures (Protected ADR-0015; zero external image inputs;
zero swastikas per repository rule).

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`ju52-3m_camo_ao.png`) baked by `build_ju52.py` and writes:

    <texture_dir>/ju52-3m_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/ju52-3m_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/ju52-3m_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/ju52-3m_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity (matching art/aircraft/ju52-3m/scheme.json):
    Junkers Ju 52/3m g4e/g7e, G6+HU, 10./TG 4 (Transportgeschwader 4), WNr 5074,
    Western Front, June 1944 (lost 6 June 1944 en route to France).
    - RLM 70 Schwarzgruen / RLM 71 Dunkelgruen geometric angular splinter camouflage
      over RLM 65 Hellblau undersides & lower fuselage flanks
    - NO yellow Eastern Front / Balkans theatre band (Western Front June 1944)
    - ZERO swastikas anywhere on fin, rudder, or airframe (strict repository rule)
    - Signature Junkers corrugated Duralumin sheet-metal ribs (`Wellblech`):
      longitudinal corrugations along fuselage sides, roof, belly, fin & rudder;
      chordwise corrugations along wings, Doppelfluegel flaps/ailerons, horizontal
      tailplane, elevators & aft nacelle fairings — with valley micro-AO, ridge
      specular sheen, and worn bare-alloy highlights
    - Smooth sheet-metal corner longeron straps, bolted outer-wing splice collar
      (|X| = 2.40 m), panel lap seams, double rivet rows, NACA cowling Dzus
      fasteners, starboard cargo/paratroop door seam, wing-root walkways & red
      "NICHT BETRETEN" / yellow B4 fuel stencils with heavy boot-scuff Duralumin wear
    - Crisp pure-vector non-mirrored white-with-black-outline `G6+HU` fuselage codes
      and `5074` Werknummer readable left-to-right on BOTH port and starboard flanks,
      plus crisp black/white Balkenkreuze on flanks and upper/lower wings
    - Dark BMW 132A-3 9-cylinder radial exhaust soot plumes & oil/grease seepage
      streaks trailing aft from nose cowling and splayed wing nacelles.

Usage:
    python3 tools/blender/build_ju52_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated June 1944 Luftwaffe RLM 70 / 71 / 65 Transport Colours (sRGB)
# ---------------------------------------------------------------------------

COL_RLM70 = np.array([53, 63, 50], dtype=np.float32) / 255.0            # RLM 70 Schwarzgruen
COL_RLM70_FADE = np.array([66, 75, 61], dtype=np.float32) / 255.0       # Sun-weathered RLM 70
COL_RLM71 = np.array([75, 85, 63], dtype=np.float32) / 255.0            # RLM 71 Dunkelgruen
COL_RLM71_FADE = np.array([92, 100, 76], dtype=np.float32) / 255.0      # Sun-weathered RLM 71
COL_RLM65 = np.array([141, 165, 179], dtype=np.float32) / 255.0         # RLM 65 Hellblau
COL_RLM65_DIRT = np.array([124, 142, 152], dtype=np.float32) / 255.0    # Weathered belly RLM 65
COL_WHITE = np.array([228, 228, 220], dtype=np.float32) / 255.0         # Aged Luftwaffe white
COL_BLACK = np.array([18, 19, 20], dtype=np.float32) / 255.0            # Matte Balkenkreuz / outline black
COL_WALKWAY = np.array([34, 35, 34], dtype=np.float32) / 255.0          # Non-skid wing-root walkway
COL_STENCIL_RED = np.array([164, 42, 34], dtype=np.float32) / 255.0     # Luftwaffe "NICHT BETRETEN" red
COL_STENCIL_YELLOW = np.array([216, 174, 42], dtype=np.float32) / 255.0 # Luftwaffe B4/C3 fuel triangle
COL_DURALUMIN = np.array([168, 174, 180], dtype=np.float32) / 255.0     # Exposed brushed Junkers Duralumin
COL_SOOT_DARK = np.array([18, 17, 16], dtype=np.float32) / 255.0        # BMW 132A-3 heavy charcoal soot
COL_SOOT_BROWN = np.array([54, 42, 31], dtype=np.float32) / 255.0       # Warm burnt-carbon exhaust halo
COL_SOOT_LEAD = np.array([96, 90, 78], dtype=np.float32) / 255.0        # B4 leaded-fuel pale exhaust core
COL_OIL = np.array([19, 17, 14], dtype=np.float32) / 255.0              # Radial oil & grease seepage
COL_DIRT = np.array([84, 76, 62], dtype=np.float32) / 255.0             # Wing-walk boot mud & dust

# Exact Junkers Ju 52/3m geometry references matching tools/blender/build_ju52.py
COG_S = 5.00
NOSE_Y = COG_S
THRUST_Z = 0.30
SIDE_DZ = 0.29

NACELLE_X = 3.95
NACELLE_Z = -0.66
NACELLE_FRONT_S = 2.10
NACELLE_FRONT_Y = NOSE_Y - NACELLE_FRONT_S      # +2.90 m
CENTRE_COWL_FRONT_S = 0.90
CENTRE_COWL_FRONT_Y = NOSE_Y - CENTRE_COWL_FRONT_S  # +4.10 m

_WING_X = np.array(
    [0.0, 0.9, 1.7, 2.4, 3.2, 3.95, 4.8, 6.0, 7.5, 9.0, 10.5, 12.0, 13.5, 14.35, 14.625],
    dtype=np.float32,
)
_WING_LE_Y = np.array(
    [1.685, 1.685, 1.685, 1.573, 1.587, 1.423, 1.215, 1.035, 0.808, 0.575, 0.352, 0.117, -0.112, -0.263, -0.263],
    dtype=np.float32,
)
_WING_TE_Y = np.array(
    [-3.475, -3.475, -3.475, -3.405, -3.247, -3.195, -3.133, -2.995, -2.820, -2.640, -2.460, -2.292, -2.118, -2.033, -2.033],
    dtype=np.float32,
)

_TAIL_X = np.array([0.00, 0.60, 1.20, 1.80, 2.40, 3.00, 3.50, 3.95, 4.25, 4.35], dtype=np.float32)
_TAIL_LE_Y = (NOSE_Y - np.array([16.60, 16.62, 16.66, 16.72, 16.82, 16.96, 17.12, 17.34, 17.58, 17.77], dtype=np.float32)).astype(np.float32)
_TAIL_TE_Y = (NOSE_Y - np.array([18.60, 18.62, 18.62, 18.58, 18.52, 18.44, 18.32, 18.16, 17.96, 17.77], dtype=np.float32)).astype(np.float32)

_FIN_Z = np.array([0.60, 1.31, 1.47, 1.63, 1.79, 1.95, 2.11, 2.27, 2.43, 2.59, 2.75, 2.91, 3.07, 3.23], dtype=np.float32)
_FIN_LE_Y = np.array([-10.55, -10.315, -10.420, -10.513, -10.607, -10.713, -10.807, -10.910, -11.007, -11.110, -11.213, -11.313, -11.413, -11.930], dtype=np.float32)
_FIN_TE_Y = np.array([-13.55, -13.880, -13.870, -13.870, -13.863, -13.860, -13.847, -13.833, -13.820, -13.820, -13.793, -13.720, -13.560, -12.820], dtype=np.float32)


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
    clamp_outside: bool = False,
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
    if clamp_outside:
        return out
    in_bounds = (u >= u0) & (u <= u1) & (v >= v0) & (v <= v1)
    return np.where(in_bounds, out, 0.0)


def blur_3x3(arr: np.ndarray) -> np.ndarray:
    """Fast artifact-free float32 3x3 binomial filter (avoids 8-bit normal banding)."""
    p = np.pad(arr, 1, mode="edge")
    h = 0.25 * p[:, :-2] + 0.50 * p[:, 1:-1] + 0.25 * p[:, 2:]
    return 0.25 * h[:-2, :] + 0.50 * h[1:-1, :] + 0.25 * h[2:, :]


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
# Authentic Luftwaffe Ju 52/3m RLM 70/71 Geometric Splinter (Plan & Side)
# ---------------------------------------------------------------------------


def rasterize_splinter_plan(
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 80,
) -> np.ndarray:
    """Rasterize authentic Luftwaffe RLM 70/71 angular splinter polygons matching scheme.json.

    Returns float32 weight in [0, 1]: 1 = RLM 70 Schwarzgruen, 0 = RLM 71 Dunkelgruen.
    """
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)

    def to_px(u: float, v: float) -> tuple[float, float]:
        return (u - u0) * ppm, (v1 - v) * ppm

    # Exact geometric splinter polygons aligned with art/aircraft/ju52-3m/scheme.json
    # plus authentic tailplane & mid-rear fuselage angular splinter blocks
    splinter_polys = [
        # Port outer & mid wing angular splinter block (scheme.json)
        [(-14.7, 2.6), (-6.0, 4.6), (-2.0, -1.5), (-8.0, -4.6), (-14.7, -3.6)],
        # Starboard mid & outer wing angular splinter block (scheme.json)
        [(2.0, 4.6), (8.0, 3.0), (14.7, 1.0), (14.7, -3.2), (10.0, -3.0), (4.0, -2.0)],
        # Centre wing & forward fuselage dorsal splinter block (scheme.json)
        [(-1.6, 4.9), (2.2, 4.9), (3.2, -4.2), (-1.2, -5.2)],
        # Rear dorsal fuselage diagonal splinter block
        [(-1.2, -7.2), (1.2, -6.4), (1.2, -10.8), (-1.2, -11.4)],
        # Tailplane asymmetric angular splinter blocks
        [(-4.5, -11.3), (-1.0, -11.3), (-0.3, -14.2), (-4.5, -14.2)],
        [(0.9, -11.3), (3.4, -11.3), (4.5, -13.2), (2.5, -14.2), (0.4, -14.2)],
    ]
    for poly in splinter_polys:
        draw.polygon([to_px(u, v) for u, v in poly], fill=255)

    img = img.filter(ImageFilter.GaussianBlur(1.4))
    return np.asarray(img, dtype=np.float32) / 255.0


def rasterize_splinter_side(
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 80,
) -> tuple[np.ndarray, np.ndarray]:
    """Rasterize side-view upper-camo mask (RLM 70/71 vs RLM 65) & RLM 70 splinter polygons.

    Matches art/aircraft/ju52-3m/scheme.json side_starboard / side_port curves.
    """
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))

    def to_px(u: float, v: float) -> tuple[float, float]:
        return (u - u0) * ppm, (v1 - v) * ppm

    # Upper camo (RLM 71/70) vs lower RLM 65 Hellblau demarcation (matches scheme.json!)
    upper_img = Image.new("L", (W, H), 0)
    ud = ImageDraw.Draw(upper_img)
    upper_poly = [
        (-14.2, 0.90), (-12.5, 2.00), (-11.0, 2.90), (-9.2, 2.30),
        (-8.0, 1.50), (-6.5, 1.20), (-4.5, 1.00), (-2.3, 0.90),
        (-0.5, 0.80), (1.4, 0.60), (3.0, 0.30), (4.3, 0.10),
        (5.2, 0.00), (5.2, 3.60), (-14.2, 3.60),
    ]
    # Keep vertical fin & rudder fully camouflaged (RLM 70/71) down to tailplane root
    fin_poly = [(-14.2, 0.55), (-10.1, 0.55), (-10.1, 3.60), (-14.2, 3.60)]
    ud.polygon([to_px(u, v) for u, v in upper_poly], fill=255)
    ud.polygon([to_px(u, v) for u, v in fin_poly], fill=255)
    upper_img = upper_img.filter(ImageFilter.GaussianBlur(2.4))

    # RLM 70 angular splinter overlays on upper flanks & vertical fin/rudder
    r70_img = Image.new("L", (W, H), 0)
    rd = ImageDraw.Draw(r70_img)
    r70_polys = [
        [(-14.1, 1.35), (-10.3, 2.45), (-9.6, 3.50), (-14.1, 3.50)],  # Upper fin/rudder RLM 70 wedge
        [(-13.5, 1.20), (-9.0, 2.50), (-7.0, 2.40), (-8.8, 0.90), (-12.5, 0.70)],  # Rear flank (scheme.json)
        [(-3.0, 1.00), (0.5, 0.80), (2.5, 0.40), (2.0, 1.90), (-1.0, 1.95)],       # Mid-fwd flank (scheme.json)
    ]
    for poly in r70_polys:
        rd.polygon([to_px(u, v) for u, v in poly], fill=255)
    r70_img = r70_img.filter(ImageFilter.GaussianBlur(1.5))

    return (
        np.asarray(upper_img, dtype=np.float32) / 255.0,
        np.asarray(r70_img, dtype=np.float32) / 255.0,
    )


# ---------------------------------------------------------------------------
# Pure-Vector WW2 Luftwaffe Block Glyphs (G, 6, H, U, 5, 0, 7, 4 + Stencils)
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
    c = s * 0.78

    def rect(ax, ay, bx, by):
        draw.rectangle([ax, ay, bx, by], fill=fill)

    def poly(pts):
        draw.polygon(pts, fill=fill)

    if ch == "G":
        # Angular Luftwaffe chamfered block 'G' with crisp horizontal bar
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y0 + h * 0.30),
            (x1 - s, y0 + h * 0.30), (x1 - s, y0 + s), (x0 + s, y0 + s),
            (x0 + s, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.38),
            (xm - s * 0.15, ym + s * 0.38), (xm - s * 0.15, ym - s * 0.52),
            (x1, ym - s * 0.52), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1),
            (x0, y1 - c), (x0, y0 + c),
        ])
    elif ch == "6":
        # Angular Luftwaffe block '6' with open top-right hook & crisp lower bowl
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y0 + h * 0.25),
            (x1 - s, y0 + h * 0.25), (x1 - s, y0 + s), (x0 + s, y0 + s),
            (x0 + s, ym - s * 0.48), (x1 - c, ym - s * 0.48), (x1, ym - s * 0.48 + c),
            (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, ym + s * 0.45, x1 - s, y1 - s], fill=0)
    elif ch == "H":
        rect(x0, y0, x0 + s, y1)
        rect(x1 - s, y0, x1, y1)
        rect(x0, ym - s * 0.50, x1, ym + s * 0.50)
    elif ch == "U":
        poly([
            (x0, y0), (x0 + s, y0), (x0 + s, y1 - s), (x1 - s, y1 - s),
            (x1 - s, y0), (x1, y0), (x1, y1 - c), (x1 - c, y1),
            (x0 + c, y1), (x0, y1 - c),
        ])
    elif ch == "5":
        poly([
            (x0, y0), (x1, y0), (x1, y0 + s), (x0 + s, y0 + s),
            (x0 + s, ym - s * 0.46), (x1 - c, ym - s * 0.46), (x1, ym - s * 0.46 + c),
            (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c),
            (x0, y1 - h * 0.26), (x0 + s, y1 - h * 0.26), (x0 + s, y1 - s),
            (x1 - s, y1 - s), (x1 - s, ym + s * 0.46), (x0, ym + s * 0.46),
        ])
    elif ch == "0":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.polygon([
            (x0 + s + c * 0.28, y0 + s), (x1 - s - c * 0.28, y0 + s),
            (x1 - s, y0 + s + c * 0.28), (x1 - s, y1 - s - c * 0.28),
            (x1 - s - c * 0.28, y1 - s), (x0 + s + c * 0.28, y1 - s),
            (x0 + s, y1 - s - c * 0.28), (x0 + s, y0 + s + c * 0.28),
        ], fill=0)
    elif ch == "7":
        rect(x0, y0, x1, y0 + s)
        poly([
            (x1 - s * 1.08, y0 + s * 0.55), (x1, y0 + s * 0.55),
            (x0 + w * 0.34 + s * 0.55, y1), (x0 + w * 0.34 - s * 0.55, y1),
        ])
    elif ch == "4":
        rect(x1 - s * 1.55, y0, x1 - s * 0.55, y1)
        rect(x0, ym + s * 0.25, x1, ym + s * 1.25)
        poly([
            (x0, ym + s * 0.35), (x0 + s * 1.05, ym + s * 0.35),
            (x1 - s * 0.55, y0), (x1 - s * 1.55, y0),
        ])
    elif ch == "N":
        rect(x0, y0, x0 + s, y1)
        rect(x1 - s, y0, x1, y1)
        poly([(x0, y0), (x0 + s * 1.05, y0), (x1, y1), (x1 - s * 1.05, y1)])
    elif ch == "I":
        rect(xm - s * 0.55, y0, xm + s * 0.55, y1)
    elif ch == "C":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y0 + h * 0.26),
            (x1 - s, y0 + h * 0.26), (x1 - s, y0 + s), (x0 + s, y0 + s),
            (x0 + s, y1 - s), (x1 - s, y1 - s), (x1 - s, y1 - h * 0.26),
            (x1, y1 - h * 0.26), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1),
            (x0, y1 - c), (x0, y0 + c),
        ])
    elif ch == "T":
        rect(x0, y0, x1, y0 + s)
        rect(xm - s * 0.55, y0, xm + s * 0.55, y1)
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
    elif ch == "R":
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.35),
            (x1 - c, ym + s * 0.35), (x0, ym + s * 0.35),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.45], fill=0)
        rect(x0, y0, x0 + s, y1)
        poly([
            (x0 + w * 0.42, ym + s * 0.10),
            (x0 + w * 0.42 + s * 1.12, ym + s * 0.10),
            (x1, y1),
            (x1 - s * 1.12, y1),
        ])


def rasterize_outlined_string(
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
    outline_m: float = 0.012,
) -> tuple[np.ndarray, np.ndarray]:
    """Rasterize crisp Luftwaffe vector characters into (fill_mask, outline_mask) in [0, 1]."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)

    gw = int(round(width_m * ppm))
    gh = int(round(height_m * ppm))
    gs = max(2, int(round(stroke_m * ppm)))
    pad = 12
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
        if dil_r % 2 == 0:
            dil_r += 1
        out_img = img.filter(ImageFilter.MaxFilter(dil_r)).filter(ImageFilter.GaussianBlur(0.65))
        out_arr = np.asarray(out_img, dtype=np.float32) / 255.0
    else:
        out_arr = np.zeros((H, W), dtype=np.float32)

    fg_img = img.filter(ImageFilter.GaussianBlur(0.60))
    fg_arr = np.asarray(fg_img, dtype=np.float32) / 255.0
    return fg_arr, out_arr


def balkenkreuz_masks(
    du: np.ndarray,
    dv: np.ndarray,
    outer_half: float,
    white_arm_half: float,
    inner_half: float,
    black_arm_half: float,
    aa: float = 0.006,
) -> tuple[np.ndarray, np.ndarray]:
    """Analytical anti-aliased Luftwaffe Balkenkreuz (white border + black core)."""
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
# Main 4K Photoreal Junkers Ju 52/3m Wellblech & RLM 70/71/65 Synthesizer
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, texture_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("[ju52-skin] Loading 4K geometry buffers & 2K Cycles AO...")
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
        ao_path = out / "ju52-3m_camo_ao.png"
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
    print("[ju52-skin] Generating deterministic 3D paint grain, panel & airflow noise...")
    n_broad = value_noise_3d(X, Y, Z, 0.72, 5074)
    n_mid = value_noise_3d(X, Y, Z, 3.4, 1944)
    n_fine = value_noise_3d(X, Y, Z, 14.0, 5230)
    n_micro = value_noise_3d(X, Y, Z, 46.0, 6064)
    n_stream = value_noise_3d(X * 2.2, Y * 0.24, Z * 2.2, 2.2, 1323)
    n_stream_fine = value_noise_3d(X * 5.2, Y * 0.48, Z * 5.2, 4.4, 7071)

    is_fuse = (tag == 0)
    is_wing = (tag == 1)
    is_nacelle = (tag == 2)
    is_tailplane = (tag == 3)
    is_fin = (tag == 4)
    is_ctrl = (tag == 5)
    is_fairing = (tag == 6)

    is_wing_ctrl = is_ctrl & (Y > -6.5)
    is_aileron = is_wing_ctrl & (absX > 6.55)
    is_flap = is_wing_ctrl & (absX <= 6.55)
    is_rudder = is_ctrl & (Y <= -6.5) & (absX < 0.32) & (Z > 0.35)
    is_elevator = is_ctrl & (Y <= -6.5) & (~is_rudder)
    is_fin_all = is_fin | is_rudder
    is_wing_all = is_wing | is_wing_ctrl
    is_tail_all = is_tailplane | is_elevator

    le_y, te_y = wing_le_te(absX)
    chord = np.maximum(le_y - te_y, 0.35)
    c_frac = np.clip((le_y - Y) / chord, 0.0, 1.0)

    tle_y, tte_y = tail_le_te(absX)
    t_chord = np.maximum(tle_y - tte_y, 0.25)
    tc_frac = np.clip((tle_y - Y) / t_chord, 0.0, 1.0)

    fle_y, fte_y = fin_le_te(Z)
    f_chord = np.maximum(fle_y - fte_y, 0.25)
    fc_frac = np.clip((fle_y - Y) / f_chord, 0.0, 1.0)

    # Centre nose cowl vs wing nacelles
    is_centre_cowl = is_nacelle & (absX < 1.30)
    is_wing_nacelle = is_nacelle & (absX >= 1.30)

    nac_dx = np.where(is_centre_cowl, X, absX - NACELLE_X)
    nac_dz = np.where(is_centre_cowl, Z - THRUST_Z, Z - NACELLE_Z)
    nac_dy = np.where(is_centre_cowl, CENTRE_COWL_FRONT_Y - Y, NACELLE_FRONT_Y - Y)
    nac_ang = np.arctan2(nac_dz, nac_dx)

    # =========================================================================
    # 2. LUFTWAFFE RLM 70 / 71 SPLINTER OVER RLM 65 HELLBLAU CAMOUFLAGE
    # =========================================================================
    print("[ju52-skin] Synthesizing RLM 70/71 geometric splinter over RLM 65 Hellblau...")

    plan_u_rng = (-14.8, 14.8)
    plan_v_rng = (-14.4, 5.4)
    side_u_rng = (-14.4, 5.4)
    side_v_rng = (-2.7, 3.6)

    plan_r70_img = rasterize_splinter_plan(plan_u_rng, plan_v_rng, ppm=80)
    side_upper_img, side_r70_img = rasterize_splinter_side(side_u_rng, side_v_rng, ppm=80)

    plan_r70 = sample_2d(plan_r70_img, X, Y, plan_u_rng, plan_v_rng, clamp_outside=True)
    side_upper = sample_2d(side_upper_img, Y, Z, side_u_rng, side_v_rng, clamp_outside=True)
    side_r70 = sample_2d(side_r70_img, Y, Z, side_u_rng, side_v_rng, clamp_outside=True)
    del plan_r70_img, side_upper_img, side_r70_img

    # Upper vs lower (RLM 65) classification per airframe region
    # - Wings, Doppelfluegel, tailplane, elevators: crisp upper/lower wrap along Nz
    # - Fuselage: matches scheme.json side demarcation + top/bottom wrap
    # - Fin & rudder: 100% upper camo (RLM 70/71 splinter)
    # - Nacelles: upper half RLM 70/71 splinter, lower half RLM 65
    # - Main gear trouser fairings: RLM 65 Hellblau
    wing_up = smoothstep(-0.08, 0.16, Nz)
    tail_up = smoothstep(-0.08, 0.16, Nz)
    fuse_up = np.where(
        Nz > 0.55,
        1.0,
        np.where(Nz < -0.55, 0.0, side_upper * smoothstep(-0.45, -0.05, Nz)),
    )
    nac_up = np.where(
        is_centre_cowl,
        smoothstep(-0.18, 0.12, Z - (THRUST_Z - 0.18)) * smoothstep(-0.35, 0.08, Nz),
        smoothstep(-0.18, 0.12, Z - (NACELLE_Z - 0.08)) * smoothstep(-0.35, 0.08, Nz),
    )

    upper_w = np.where(
        is_fuse,
        fuse_up,
        np.where(
            is_fin_all,
            1.0,
            np.where(
                is_nacelle,
                nac_up,
                np.where(
                    is_fairing,
                    0.0,
                    np.where(is_tail_all, tail_up, wing_up),
                ),
            ),
        ),
    ).astype(np.float32)

    # Blend plan-view splinter (top-facing surfaces) & side-view splinter (flanks & fin)
    side_blend = smoothstep(0.32, 0.72, np.abs(Nx))
    r70_w = np.where(
        is_fin_all,
        side_r70,
        np.where(
            is_fuse,
            plan_r70 * (1.0 - side_blend) + side_r70 * side_blend,
            plan_r70,
        ),
    ).astype(np.float32)

    # Panel grid for subtle panel-to-panel tonal & roughness variation
    fuse_y_stops = np.array(
        [-13.0, -11.6, -10.2, -8.8, -7.4, -6.0, -4.6, -3.2, -1.8, -0.4, 1.0, 2.2, 3.3],
        dtype=np.float32,
    )
    fuse_z_stops = np.array([-0.68, 0.02, 0.68, 1.34], dtype=np.float32)
    fuse_y_bins = np.searchsorted(fuse_y_stops, Y).astype(np.int32)
    fuse_z_bins = np.searchsorted(fuse_z_stops, Z).astype(np.int32)

    wing_x_stops = np.array(
        [1.10, 2.40, 3.95, 5.45, 7.05, 8.65, 10.25, 11.85, 13.35],
        dtype=np.float32,
    )
    wing_x_bins = np.searchsorted(wing_x_stops, absX).astype(np.int32)
    wing_c_bins = np.searchsorted(np.array([0.24, 0.56, 0.82], dtype=np.float32), c_frac).astype(np.int32)

    nac_y_stops = np.array([0.34, 0.96, 1.65, 2.40], dtype=np.float32)
    nac_y_bins = np.searchsorted(nac_y_stops, nac_dy).astype(np.int32)
    nac_ang_bins = np.floor(((nac_ang + math.pi) / math.tau) * 6.0).astype(np.int32)

    fin_z_stops = np.array([1.25, 1.90, 2.55], dtype=np.float32)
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

    # Operational sun-chalking & subtle tonal variation across RLM 70, RLM 71, RLM 65
    panel_tone = 0.960 + 0.080 * panel_hash
    paint_grain = (
        0.962
        + 0.068 * (n_broad - 0.5)
        + 0.042 * (n_mid - 0.5)
        + 0.024 * (n_fine - 0.5)
        + 0.014 * (n_micro - 0.5)
    )
    sun_fade = np.clip(Nz, 0.0, 1.0) * (0.14 + 0.22 * n_broad)

    rlm70_base = COL_RLM70[None, None, :] * (1.0 - sun_fade[:, :, None]) + COL_RLM70_FADE[None, None, :] * sun_fade[:, :, None]
    rlm71_base = COL_RLM71[None, None, :] * (1.0 - sun_fade[:, :, None]) + COL_RLM71_FADE[None, None, :] * sun_fade[:, :, None]
    upper_col = (
        rlm71_base * (1.0 - r70_w[:, :, None]) + rlm70_base * r70_w[:, :, None]
    ) * (panel_tone * paint_grain)[:, :, None]

    belly_dirt = np.clip((0.30 + 0.45 * n_broad) * smoothstep(-0.20, -0.85, Nz), 0.0, 0.42)
    rlm65_base = COL_RLM65[None, None, :] * (1.0 - belly_dirt[:, :, None]) + COL_RLM65_DIRT[None, None, :] * belly_dirt[:, :, None]
    lower_col = rlm65_base * (0.945 + 0.095 * panel_hash[:, :, None] + 0.055 * (n_broad[:, :, None] - 0.5))

    albedo = lower_col * (1.0 - upper_w[:, :, None]) + upper_col * upper_w[:, :, None]
    del rlm70_base, rlm71_base, upper_col, rlm65_base, lower_col

    # Subtle weathered shade on starboard paratroop/cargo hatch (Y = -5.85..-4.85)
    in_stbd_door = is_fuse & (X > 0.45) & (Nx > 0.45) & (Y >= -5.85) & (Y <= -4.85) & (Z >= -0.58) & (Z <= 0.92)
    in_port_door = is_fuse & (X < -0.45) & (Nx < -0.45) & (Y >= -5.75) & (Y <= -4.85) & (Z >= -0.55) & (Z <= 0.85)
    albedo = np.where((in_stbd_door | in_port_door)[:, :, None], albedo * 0.93, albedo)

    # =========================================================================
    # 3. CRISP NON-MIRRORED MARKINGS: G6+HU, WNr 5074, BALKENKREUZE, STENCILS
    #    (ZERO swastikas, NO yellow theatre band!)
    # =========================================================================
    print("[ju52-skin] Painting non-mirrored G6+HU, WNr 5074, Balkenkreuze & wing stencils...")

    # --- A. Fuselage Balkenkreuz (both flanks, Y = -4.25, Z = +0.15, matches scheme.json) ---
    fuse_flank_bk = is_fuse & (absX > 0.45) & (np.abs(Nx) > 0.48) & (Y > -4.85) & (Y < -3.65) & (Z > -0.42) & (Z < 0.72)
    bk_fw, bk_fb = balkenkreuz_masks(Y - (-4.25), Z - 0.15, 0.42, 0.12, 0.3024, 0.0744, aa=0.005)
    bk_fw = np.where(fuse_flank_bk, bk_fw, 0.0)
    bk_fb = np.where(fuse_flank_bk, bk_fb, 0.0)

    # --- B. Upper & Lower Wing Balkenkreuze (|X| = 7.60, Y = -1.10, matches scheme.json) ---
    in_wing_bk = is_wing_all & (np.abs(Nz) > 0.38) & (absX > 6.80) & (absX < 8.40) & (Y > -1.90) & (Y < -0.30)
    bk_ww, bk_wb = balkenkreuz_masks(absX - 7.60, Y - (-1.10), 0.42, 0.12, 0.3024, 0.0744, aa=0.006)
    bk_ww = np.where(in_wing_bk, bk_ww, 0.0)
    bk_wb = np.where(in_wing_bk, bk_wb, 0.0)

    # --- C. Non-Mirrored White-with-Black-Outline 'G6' + 'HU' on BOTH Flanks ---
    # Starboard (+X, Nx > 0): looking left-to-right is ascending Y (-Y tail -> +Y nose)
    #   G6 is LEFT of cross (aft, Y = -6.55): 'G' at -6.78, '6' at -6.32, mirror_u=False
    #   HU is RIGHT of cross (fwd, Y = -1.55): 'H' at -1.78, 'U' at -1.32, mirror_u=False
    # Port (-X, Nx < 0): looking left-to-right is descending Y (+Y nose -> -Y tail)
    #   G6 is LEFT of cross (fwd, Y = -1.55): 'G' at -1.32, '6' at -1.78, mirror_u=True
    #   HU is RIGHT of cross (aft, Y = -6.55): 'H' at -6.32, 'U' at -6.78, mirror_u=True
    fuse_stbd_code = is_fuse & (X > 0.45) & (Nx > 0.48) & (Y > -7.30) & (Y < -0.80) & (Z > -0.10) & (Z < 0.78)
    fuse_port_code = is_fuse & (X < -0.45) & (Nx < -0.48) & (Y > -7.30) & (Y < -0.80) & (Z > -0.10) & (Z < 0.78)
    code_u_rng = (-7.35, -0.75)
    code_v_rng = (-0.10, 0.80)

    stbd_g6_fg, stbd_g6_out = rasterize_outlined_string(
        "G6", [-6.77, -6.33], 0.33, 0.50, 0.34, 0.084,
        code_u_rng, code_v_rng, ppm=240, mirror_u=False, outline_m=0.015,
    )
    stbd_hu_fg, stbd_hu_out = rasterize_outlined_string(
        "HU", [-1.77, -1.33], 0.33, 0.50, 0.34, 0.084,
        code_u_rng, code_v_rng, ppm=240, mirror_u=False, outline_m=0.015,
    )
    port_g6_fg, port_g6_out = rasterize_outlined_string(
        "G6", [-1.33, -1.77], 0.33, 0.50, 0.34, 0.084,
        code_u_rng, code_v_rng, ppm=240, mirror_u=True, outline_m=0.015,
    )
    port_hu_fg, port_hu_out = rasterize_outlined_string(
        "HU", [-6.33, -6.77], 0.33, 0.50, 0.34, 0.084,
        code_u_rng, code_v_rng, ppm=240, mirror_u=True, outline_m=0.015,
    )

    stbd_fg = np.maximum(stbd_g6_fg, stbd_hu_fg)
    stbd_out = np.maximum(stbd_g6_out, stbd_hu_out)
    port_fg = np.maximum(port_g6_fg, port_hu_fg)
    port_out = np.maximum(port_g6_out, port_hu_out)

    code_white = np.maximum(
        np.where(fuse_stbd_code, sample_2d(stbd_fg, Y, Z, code_u_rng, code_v_rng), 0.0),
        np.where(fuse_port_code, sample_2d(port_fg, Y, Z, code_u_rng, code_v_rng), 0.0),
    )
    code_outline = np.maximum(
        np.where(fuse_stbd_code, sample_2d(stbd_out, Y, Z, code_u_rng, code_v_rng), 0.0),
        np.where(fuse_port_code, sample_2d(port_out, Y, Z, code_u_rng, code_v_rng), 0.0),
    )
    del stbd_g6_fg, stbd_g6_out, stbd_hu_fg, stbd_hu_out, port_g6_fg, port_g6_out, port_hu_fg, port_hu_out
    del stbd_fg, stbd_out, port_fg, port_out

    # --- D. Non-Mirrored Rear Fuselage Werknummer '5074' on BOTH Flanks (Y = -10.55, Z = +0.36) ---
    fuse_stbd_wnr = is_fuse & (X > 0.25) & (Nx > 0.45) & (Y > -11.35) & (Y < -9.75) & (Z > 0.05) & (Z < 0.70)
    fuse_port_wnr = is_fuse & (X < -0.25) & (Nx < -0.45) & (Y > -11.35) & (Y < -9.75) & (Z > 0.05) & (Z < 0.70)
    wnr_u_rng = (-11.40, -9.70)
    wnr_v_rng = (0.05, 0.70)
    wnr_ys_stbd = [-10.88, -10.66, -10.44, -10.22]
    wnr_ys_port = list(reversed(wnr_ys_stbd))

    wnr_s_fg, wnr_s_out = rasterize_outlined_string(
        "5074", wnr_ys_stbd, 0.36, 0.32, 0.190, 0.048,
        wnr_u_rng, wnr_v_rng, ppm=260, mirror_u=False, outline_m=0.011,
    )
    wnr_p_fg, wnr_p_out = rasterize_outlined_string(
        "5074", wnr_ys_port, 0.36, 0.32, 0.190, 0.048,
        wnr_u_rng, wnr_v_rng, ppm=260, mirror_u=True, outline_m=0.011,
    )
    wnr_white = np.maximum(
        np.where(fuse_stbd_wnr, sample_2d(wnr_s_fg, Y, Z, wnr_u_rng, wnr_v_rng), 0.0),
        np.where(fuse_port_wnr, sample_2d(wnr_p_fg, Y, Z, wnr_u_rng, wnr_v_rng), 0.0),
    )
    wnr_outline = np.maximum(
        np.where(fuse_stbd_wnr, sample_2d(wnr_s_out, Y, Z, wnr_u_rng, wnr_v_rng), 0.0),
        np.where(fuse_port_wnr, sample_2d(wnr_p_out, Y, Z, wnr_u_rng, wnr_v_rng), 0.0),
    )
    del wnr_s_fg, wnr_s_out, wnr_p_fg, wnr_p_out

    # --- E. Wing-Root Non-Skid Walkways, Red "NICHT BETRETEN" Stencils & Yellow Fuel Triangles ---
    wing_walk_m = np.where(
        is_wing & (Nz > 0.45) & (absX > 0.96) & (absX < 2.25) & (c_frac > 0.24) & (c_frac < 0.74),
        smoothstep(0.96, 1.02, absX) * smoothstep(2.25, 2.20, absX)
        * smoothstep(0.24, 0.26, c_frac) * smoothstep(0.74, 0.72, c_frac),
        0.0,
    )
    walk_red_line = np.where(
        is_wing & (Nz > 0.45) & (absX > 0.95) & (absX < 10.50) & (
            (np.abs(c_frac - 0.755) < 0.0068)
            | ((np.abs(absX - 2.28) < 0.020) & (c_frac > 0.23) & (c_frac < 0.76))
        ),
        0.86,
        0.0,
    )
    # Crisp red "NICHT BETRETEN" warning stencil on both inner-mid upper wings (non-mirrored!)
    nb_text = "NICHT BETRETEN"
    nb_u_r = (4.6, 6.7)
    nb_u_l = (-6.7, -4.6)
    nb_v = (-2.6, -1.6)
    nb_img_r, _ = rasterize_outlined_string(
        nb_text, [4.88 + i * 0.112 for i in range(len(nb_text))], -2.18,
        0.115, 0.074, 0.018, nb_u_r, nb_v, ppm=240, mirror_u=False, outline_m=0.0,
    )
    nb_img_l, _ = rasterize_outlined_string(
        nb_text, [-6.34 + i * 0.112 for i in range(len(nb_text))], -2.18,
        0.115, 0.074, 0.018, nb_u_l, nb_v, ppm=240, mirror_u=False, outline_m=0.0,
    )
    nb_red_r = np.where(is_wing & (Nz > 0.45) & (X > 4.65) & (X < 6.65), sample_2d(nb_img_r, X, Y, nb_u_r, nb_v), 0.0)
    nb_red_l = np.where(is_wing & (Nz > 0.45) & (X < -4.65) & (X > -6.65), sample_2d(nb_img_l, X, Y, nb_u_l, nb_v), 0.0)
    walk_red_line = np.maximum.reduce([walk_red_line, nb_red_r * 0.88, nb_red_l * 0.88])
    del nb_img_r, nb_img_l, nb_red_r, nb_red_l

    # Luftwaffe yellow B4/C3 fuel filler triangles & cap rings on upper inner/mid wings
    fuel_tri = np.zeros((H, W), dtype=np.float32)
    for fx, cf_cap in ((1.85, 0.30), (3.10, 0.34), (4.85, 0.34), (6.10, 0.38)):
        le_c, te_c = wing_le_te(np.array(fx, dtype=np.float32))
        y_cap = float(le_c - cf_cap * (le_c - te_c))
        du_t = absX - fx
        dv_t = Y - y_cap
        # Equilateral triangle pointing forward (+Y)
        s_t = 0.095
        in_tri = (
            smoothstep(-s_t * 0.65 - 0.006, -s_t * 0.65 + 0.006, dv_t)
            * smoothstep(s_t * 0.90 + 0.006, s_t * 0.90 - 0.006, dv_t + 1.55 * np.abs(du_t))
        )
        fuel_tri = np.maximum(fuel_tri, np.where(is_wing & (Nz > 0.45), in_tri, 0.0))

    # Composite markings onto albedo (black outlines & cross cores, then white fills)
    mark_grain = 0.94 + 0.10 * (n_mid[:, :, None] - 0.5) + 0.04 * (n_fine[:, :, None] - 0.5)
    bk_white_all = np.maximum(bk_fw, bk_ww)
    bk_black_all = np.maximum(bk_fb, bk_wb)
    code_out_all = np.maximum(code_outline, wnr_outline)
    code_w_all = np.maximum(code_white, wnr_white)

    # First Balkenkreuz white border, then black core on top
    albedo = albedo * (1.0 - bk_white_all[:, :, None]) + (COL_WHITE[None, None, :] * mark_grain) * bk_white_all[:, :, None]
    albedo = albedo * (1.0 - bk_black_all[:, :, None]) + (COL_BLACK[None, None, :] * mark_grain) * bk_black_all[:, :, None]
    # Codes: thin black outline first, crisp white core on top
    albedo = albedo * (1.0 - code_out_all[:, :, None]) + (COL_BLACK[None, None, :] * mark_grain) * code_out_all[:, :, None]
    albedo = albedo * (1.0 - code_w_all[:, :, None]) + (COL_WHITE[None, None, :] * mark_grain) * code_w_all[:, :, None]

    # Walkways & stencils
    walk_col = albedo * 0.50 + COL_WALKWAY[None, None, :] * (0.46 + 0.14 * n_fine[:, :, None])
    albedo = albedo * (1.0 - wing_walk_m[:, :, None]) + walk_col * wing_walk_m[:, :, None]
    albedo = albedo * (1.0 - walk_red_line[:, :, None]) + COL_STENCIL_RED[None, None, :] * walk_red_line[:, :, None]
    albedo = albedo * (1.0 - fuel_tri[:, :, None]) + COL_STENCIL_YELLOW[None, None, :] * fuel_tri[:, :, None]

    marking_mask = np.clip(bk_white_all + bk_black_all + code_out_all + code_w_all + walk_red_line + fuel_tri, 0.0, 1.0)
    del bk_fw, bk_fb, bk_ww, bk_wb, bk_white_all, bk_black_all, code_outline, code_white, wnr_outline, wnr_white
    del code_out_all, code_w_all

    # =========================================================================
    # 4. SIGNATURE 4K JUNKERS CORRUGATED DURALUMIN (WELLBLECH) + SEAMS & RIVETS
    # =========================================================================
    print("[ju52-skin] Synthesizing 4K Junkers Wellblech corrugation, straps, seams & Dzus...")
    height = np.zeros((H, W), dtype=np.float32)
    cavity = np.ones((H, W), dtype=np.float32)
    wear_edge_prox = np.zeros((H, W), dtype=np.float32)

    # Signature Junkers Wellblech sinusoidal sheet-metal corrugation (pitch = 42 mm!)
    # - Fuselage sides (|Nx| > 0.45): longitudinal ribs varying with Z
    # - Fuselage roof & belly (|Nz| > 0.45): longitudinal ribs varying with X
    # - Smooth transition straps along the 4 fuselage corners, smooth nose ahead of cockpit,
    #   smooth wing-root fillet, smooth outer-wing bolted splice collar (|X| = 2.40 m),
    #   and smooth spun-aluminum forward NACA engine cowlings!
    pitch = 0.042
    k_corr = math.tau / pitch

    # Smooth fuselage corner straps: where both |Nx| and |Nz| are significant (45-deg corners)
    fuse_corner_mask = smoothstep(0.24, 0.56, np.abs(Nx)) * smoothstep(0.24, 0.56, np.abs(Nz))
    fuse_smooth_strap = np.clip(
        fuse_corner_mask
        + smoothstep(2.65, 3.05, Y)               # smooth nose sheet-metal ahead of cockpit
        + smoothstep(-12.85, -13.35, Y)           # smooth tail cone fairing
        + np.where((Y > 1.52) & (Y < 3.00) & (Z > 0.90), 1.0, 0.0),  # smooth cockpit coaming & roof
        0.0,
        1.0,
    )
    fuse_side_w = smoothstep(0.35, 0.75, np.abs(Nx)) * (1.0 - fuse_smooth_strap)
    fuse_topbot_w = smoothstep(0.35, 0.75, np.abs(Nz)) * (1.0 - fuse_smooth_strap)

    # Fuselage longitudinal corrugation (sides along Z, roof/belly along X)
    corr_fuse_side = np.cos(Z * k_corr)
    corr_fuse_tb = np.cos(X * k_corr)
    corr_fuse = corr_fuse_side * fuse_side_w + corr_fuse_tb * fuse_topbot_w
    corr_fuse_strength = np.clip(fuse_side_w + fuse_topbot_w, 0.0, 1.0)

    # Wings & Doppelfluegel: iconic chordwise corrugation (ribs vary with absX)
    # Fade smoothly on smooth root fillet (absX < 1.02), iconic bolted outer-wing splice collar
    # at |X| = 2.40 m (width +/- 0.14 m), and rounded wingtip caps (absX > 14.15 m)
    wing_smooth_band = np.clip(
        smoothstep(1.06, 0.88, absX)
        + smoothstep(0.16, 0.07, np.abs(absX - 2.40))
        + smoothstep(14.08, 14.34, absX),
        0.0,
        1.0,
    )
    corr_wing_w = (1.0 - wing_smooth_band) * smoothstep(0.15, 0.55, np.abs(Nz))
    corr_wing = np.cos(absX * k_corr) * corr_wing_w

    # Horizontal tailplane & elevators: chordwise corrugation (varies with absX)
    tail_smooth = np.clip(smoothstep(0.45, 0.25, absX) + smoothstep(4.02, 4.28, absX), 0.0, 1.0)
    corr_tail_w = (1.0 - tail_smooth) * smoothstep(0.15, 0.55, np.abs(Nz))
    corr_tail = np.cos(absX * k_corr) * corr_tail_w

    # Vertical fin & rudder: horizontal/longitudinal corrugation (varies with Z)
    fin_smooth = np.clip(
        smoothstep(0.08, 0.02, fc_frac)
        + smoothstep(3.04, 3.22, Z)
        + smoothstep(0.74, 0.58, Z),
        0.0,
        1.0,
    )
    corr_fin_w = (1.0 - fin_smooth) * smoothstep(0.30, 0.72, np.abs(Nx))
    corr_fin = np.cos(Z * k_corr) * corr_fin_w

    # Aft wing nacelle fairings (behind smooth NACA cowling ring, nac_dy > 1.25): subtle longitudinal corrugation
    nac_corr_w = np.where(is_wing_nacelle, smoothstep(1.18, 1.48, nac_dy) * smoothstep(3.15, 2.75, nac_dy), 0.0)
    corr_nac = np.cos((nac_ang * 0.55) * k_corr) * nac_corr_w * 0.72

    wellblech_wave = np.where(
        is_fuse,
        corr_fuse,
        np.where(
            is_wing_all,
            corr_wing,
            np.where(
                is_tail_all,
                corr_tail,
                np.where(is_fin_all, corr_fin, corr_nac),
            ),
        ),
    ).astype(np.float32)

    wellblech_amp = np.where(
        is_fuse,
        corr_fuse_strength,
        np.where(
            is_wing_all,
            corr_wing_w,
            np.where(
                is_tail_all,
                corr_tail_w,
                np.where(is_fin_all, corr_fin_w, nac_corr_w * 0.72),
            ),
        ),
    ).astype(np.float32)

    # Normalized ridge crest factor: 1.0 at ridge crest, 0.0 in valley trough
    ridge_crest = 0.5 * (1.0 + wellblech_wave) * wellblech_amp
    valley_trough = 0.5 * (1.0 - wellblech_wave) * wellblech_amp

    # Apply Wellblech sinusoidal height relief & crisp valley micro-AO!
    height[:] += wellblech_wave * 0.34
    cavity[:] *= 1.0 - valley_trough * 0.24

    def add_groove(dist_m: np.ndarray, mask: np.ndarray, width_m: float, depth: float, cav: float, edge_wear: float = 0.0):
        g = np.where(mask, np.exp(-((dist_m / width_m) ** 2)), 0.0)
        height[:] -= g * depth
        cavity[:] *= 1.0 - g * cav
        if edge_wear > 0.0:
            ew = np.where(mask, np.exp(-((dist_m / (width_m * 4.2)) ** 2)) * edge_wear, 0.0)
            np.maximum(wear_edge_prox, ew, out=wear_edge_prox)

    # Fuselage transverse lap seams & smooth corner longeron transition straps
    for fy in fuse_y_stops:
        ew = 0.45 if fy > 1.5 else 0.24
        add_groove(np.abs(Y - float(fy)), is_fuse, 0.0040, 0.48, 0.30, edge_wear=ew)
    # Corner strap borders (where corrugated skin meets smooth corner longeron strips)
    add_groove(np.abs(fuse_corner_mask - 0.38) * 0.20, is_fuse & (Y < 2.8) & (Y > -12.8), 0.0044, 0.42, 0.28, edge_wear=0.42)

    # Starboard paratroop/cargo door recessed seam & port crew entry door seam
    for hy0, hy1, hz0, hz1, side_cond in (
        (-5.85, -4.85, -0.58, 0.92, (X > 0.45) & (Nx > 0.45)),    # Starboard cargo/paratroop double door
        (-5.75, -4.85, -0.55, 0.85, (X < -0.45) & (Nx < -0.45)),  # Port crew/paratroop door
    ):
        hd = np.minimum(
            np.minimum(np.abs(Y - hy0), np.abs(Y - hy1)) + np.where((Z >= hz0) & (Z <= hz1), 0.0, 1.0),
            np.minimum(np.abs(Z - hz0), np.abs(Z - hz1)) + np.where((Y >= hy0) & (Y <= hy1), 0.0, 1.0),
        )
        add_groove(hd, is_fuse & side_cond, 0.0048, 0.68, 0.46, edge_wear=0.68)
    # Center vertical split seam on starboard double cargo hatch (Y = -5.35)
    add_groove(np.abs(Y - (-5.35)), in_stbd_door, 0.0048, 0.64, 0.42, edge_wear=0.52)

    # Wing sheet lap seams & iconic bolted outer-wing attach collar at |X| = 2.40 m!
    add_groove(np.abs(absX - 2.28), is_wing & (c_frac > 0.04) & (c_frac < 0.96), 0.0055, 0.56, 0.36, edge_wear=0.55)
    add_groove(np.abs(absX - 2.52), is_wing & (c_frac > 0.04) & (c_frac < 0.96), 0.0055, 0.56, 0.36, edge_wear=0.55)
    for wx in wing_x_stops:
        if abs(wx - 2.40) > 0.2:
            add_groove(np.abs(absX - float(wx)), is_wing_all & (c_frac > 0.04) & (c_frac < 0.96), 0.0038, 0.38, 0.24, edge_wear=0.22)
    for cf_s, dep in ((0.24, 0.44), (0.56, 0.38), (0.82, 0.44)):
        add_groove(np.abs(c_frac - cf_s) * chord, is_wing & (absX > 1.02) & (absX < 14.1), 0.0040, dep, 0.26, edge_wear=0.24)

    # BMW 132A-3 NACA cowling panel seams & quick-release Dzus fasteners (ALL 3 ENGINES!)
    for ny_st in (0.30, 0.88, 1.24, 1.95):
        ew = 0.72 if ny_st < 1.1 else 0.28
        add_groove(np.abs(nac_dy - float(ny_st)), is_nacelle, 0.0038, 0.56, 0.38, edge_wear=ew)
    for n_ang in (-2.1, -1.05, 0.0, 1.05, 2.1):
        ang_d = np.abs(((nac_ang - n_ang + math.pi) % math.tau) - math.pi) * 0.64
        add_groove(ang_d, is_nacelle & (nac_dy > 0.14) & (nac_dy < 1.85), 0.0035, 0.44, 0.28, edge_wear=0.36)

    dzus_ang_mod = np.abs(((nac_ang * 0.64 + 0.052) % 0.104) - 0.052)
    dzus_d = np.minimum(
        np.hypot(np.abs(nac_dy - 0.30), dzus_ang_mod),
        np.hypot(np.abs(nac_dy - 0.88), dzus_ang_mod),
    )
    dzus_ring = np.where(is_nacelle & (nac_dy < 1.15), np.exp(-((dzus_d - 0.0085) / 0.0030) ** 2), 0.0)
    dzus_ctr = np.where(is_nacelle & (nac_dy < 1.15), 1.0 - smoothstep(0.0050, 0.0090, dzus_d), 0.0)
    height[:] -= dzus_ring * 0.44
    height[:] += dzus_ctr * 0.16
    cavity[:] *= 1.0 - dzus_ring * 0.34

    # Tailplane, fin & rudder panel seams + rudder trim tab outline
    for tx in (1.1, 2.2, 3.3):
        add_groove(np.abs(absX - tx), is_tail_all, 0.0034, 0.36, 0.22)
    add_groove(np.abs(tc_frac - 0.35) * t_chord, is_tailplane, 0.0034, 0.38, 0.24)
    for fz in fin_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fin_all, 0.0034, 0.36, 0.22)
    rt_d = np.minimum(
        np.minimum(np.abs(Z - 1.10), np.abs(Z - 2.35)) + np.where(Y < -13.45, 0.0, 1.0),
        np.abs(Y - (-13.56)) + np.where((Z >= 1.10) & (Z <= 2.35), 0.0, 1.0),
    )
    add_groove(rt_d, is_rudder, 0.0035, 0.44, 0.30)

    # Double rivet rows along smooth fuselage corner straps, outer-wing splice collar & cowling rings!
    riv_y = np.abs(((Y + 0.036) % 0.072) - 0.036)
    riv_c = np.abs(((c_frac * chord + 0.038) % 0.076) - 0.038)

    riv_strap_d = np.minimum(
        np.hypot(np.abs((fuse_corner_mask - 0.38) * 0.20) - 0.018, riv_y),
        np.hypot(np.abs((fuse_corner_mask - 0.38) * 0.20) - 0.036, riv_y),
    )
    riv_strap = np.where(is_fuse & (Y < 2.8) & (Y > -12.8), 1.0 - smoothstep(0.0038, 0.0072, riv_strap_d), 0.0)

    riv_splice_d = np.minimum(
        np.hypot(np.abs(absX - 2.31), riv_c),
        np.hypot(np.abs(absX - 2.49), riv_c),
    )
    riv_splice = np.where(is_wing & (c_frac > 0.04) & (c_frac < 0.96), 1.0 - smoothstep(0.0040, 0.0076, riv_splice_d), 0.0)

    riv_nac_d = np.minimum(
        np.hypot(np.abs(nac_dy - 0.88) - 0.020, np.abs(((nac_ang * 0.64 + 0.034) % 0.068) - 0.034)),
        np.hypot(np.abs(nac_dy - 1.24) - 0.020, np.abs(((nac_ang * 0.64 + 0.034) % 0.068) - 0.034)),
    )
    riv_nac = np.where(is_nacelle, 1.0 - smoothstep(0.0038, 0.0072, riv_nac_d), 0.0)

    riv_all = np.maximum.reduce([riv_strap, riv_splice, riv_nac])
    height[:] += riv_all * 0.16
    cavity[:] *= 1.0 - riv_all * 0.10

    # Subtle sheet-metal irregularity (avoid high-frequency per-pixel noise in normal map)
    height[:] += (n_mid - 0.5) * 0.024

    # High-precision float32 tangent-space normal map (OpenGL +Y, zero 8-bit staircase!)
    # Dilate valid mask slightly so island margins stay clean while empty UV gutter compresses cleanly
    valid_dil = np.asarray(
        Image.fromarray(np.uint8(valid) * 255, mode="L").filter(ImageFilter.MaxFilter(9)),
        dtype=np.uint8,
    ) > 127

    h_smooth = blur_3x3(height)
    dy, dx = np.gradient(h_smooth)
    strength = 3.45
    nx = np.where(valid, -dx * strength, 0.0)
    ny = np.where(valid, +dy * strength, 0.0)
    nz = np.ones_like(nx)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    normal_rgb = np.stack([nx * inv_len, ny * inv_len, nz * inv_len], axis=-1)
    # 7-bit step quantization on normal map (<0.4 deg, visually lossless, ~2x smaller PNG/GLB!)
    normal_q = np.clip(np.rint((normal_rgb * 0.5 + 0.5) * 127.0) * 2.0, 0, 255).astype(np.uint8)
    normal_q[..., 2] = np.where(valid, np.maximum(normal_q[..., 2], 128), 255)
    normal_q[~valid, 0] = 128
    normal_q[~valid, 1] = 128
    normal_q[~valid, 2] = 255
    normal_u8 = normal_q
    del h_smooth, dx, dy, nx, ny, nz, inv_len, normal_rgb, height

    # =========================================================================
    # 5. PHYSICALLY BASED ORM + WELLBLECH RIDGE SHEEN + BMW 132A-3 SOOT & OIL
    # =========================================================================
    print("[ju52-skin] Computing Wellblech PBR ORM & 3x BMW 132A-3 exhaust/oil plumes...")

    upper_rough = (
        0.65
        + 0.060 * (panel_hash2 - 0.5)
        + 0.055 * (n_broad - 0.5)
        + 0.032 * (n_mid - 0.5)
        + 0.022 * (n_stream - 0.5)
    ).astype(np.float32)
    lower_rough = (
        0.72
        + 0.052 * (panel_hash2 - 0.5)
        + 0.048 * (n_broad - 0.5)
        + 0.028 * (n_mid - 0.5)
    ).astype(np.float32)

    roughness = lower_rough * (1.0 - upper_w) + upper_rough * upper_w
    # Wellblech ridge specular sheen & valley micro-grime roughness contrast!
    roughness = np.clip(roughness - 0.075 * ridge_crest + 0.095 * valley_trough, 0.22, 0.96)
    # Matte painted markings & gritty wing walkways
    roughness = roughness * (1.0 - wing_walk_m) + (0.90 + 0.04 * n_fine) * wing_walk_m
    roughness = roughness * (1.0 - marking_mask) + (0.68 + 0.04 * (n_broad - 0.5)) * marking_mask

    # Subtle metallic sheen on thin wartime RLM paint over corrugated Duralumin ridges
    metallic = (0.055 * upper_w + 0.040 * (1.0 - upper_w) + 0.045 * ridge_crest) * (1.0 - marking_mask)
    metallic += 0.015 * marking_mask

    # --- A. 3x BMW 132A-3 Radial Engine Exhaust Soot Plumes ---
    turb = 0.74 + 0.42 * n_stream + 0.20 * (n_fine - 0.5)

    # 1. Centre nose BMW 132A-3 exhaust pipes exiting lower-side cheeks around Y = 3.15, Z = -0.05..+0.25
    y_exit_ctr = CENTRE_COWL_FRONT_Y - 0.95  # +3.15 m
    d_aft_ctr = np.clip(y_exit_ctr - Y, 0.0, 4.4)
    sig_ctr = 0.26 + 0.22 * (d_aft_ctr / 4.2)
    trail_ctr = smoothstep(0.0, 0.20, d_aft_ctr) * (1.0 - smoothstep(1.65, 4.30, d_aft_ctr))
    plume_ctr = (is_fuse | is_centre_cowl) & (Y < y_exit_ctr + 0.22) & (Y > y_exit_ctr - 4.40) & (Z < 0.65)
    dz_ctr_ex = Z - (-0.18 - 0.08 * (d_aft_ctr / 3.0))
    soot_core = np.where(plume_ctr, np.exp(-((dz_ctr_ex / sig_ctr) ** 2)) * trail_ctr * turb * 0.56, 0.0)
    soot_halo = np.where(plume_ctr, np.exp(-((dz_ctr_ex / (sig_ctr * 2.0)) ** 2)) * trail_ctr * 0.38, 0.0)
    soot_lead = np.where(
        plume_ctr,
        np.exp(-((dz_ctr_ex / (sig_ctr * 0.50)) ** 2))
        * smoothstep(0.0, 0.18, d_aft_ctr) * (1.0 - smoothstep(1.0, 2.5, d_aft_ctr)) * 0.26,
        0.0,
    )

    # 2. Port & Starboard wing BMW 132A-3 nacelles (|X| = 3.95 m, collector outlets around Y = 1.80)
    y_exit_w = NACELLE_FRONT_Y - 1.10  # +1.80 m
    d_aft_w = np.clip(y_exit_w - Y, 0.0, 5.2)
    dx_nac = absX - NACELLE_X
    sig_w = 0.36 + 0.26 * (d_aft_w / 4.6)
    trail_w = smoothstep(0.0, 0.24, d_aft_w) * (1.0 - smoothstep(2.00, 5.10, d_aft_w))
    plume_w = (is_wing_nacelle | is_wing_all) & (Y < y_exit_w + 0.25) & (Y > y_exit_w - 5.20)
    lobe_w = np.maximum(
        np.exp(-(((dx_nac + 0.44) / (sig_w * 0.90)) ** 2)),
        np.exp(-(((dx_nac - 0.44) / (sig_w * 0.90)) ** 2)),
    )
    soot_core = np.maximum(soot_core, np.where(plume_w, lobe_w * trail_w * turb * 0.68, 0.0))
    soot_halo = np.maximum(soot_halo, np.where(plume_w, np.exp(-((dx_nac / (sig_w * 2.1)) ** 2)) * trail_w * 0.46, 0.0))
    soot_lead = np.maximum(
        soot_lead,
        np.where(
            plume_w,
            lobe_w * smoothstep(0.0, 0.20, d_aft_w) * (1.0 - smoothstep(1.25, 3.10, d_aft_w)) * 0.30,
            0.0,
        ),
    )

    soot_core = np.clip(soot_core, 0.0, 0.76)
    albedo = albedo * (1.0 - soot_halo[:, :, None]) + COL_SOOT_BROWN[None, None, :] * soot_halo[:, :, None]
    albedo = albedo * (1.0 - soot_core[:, :, None]) + COL_SOOT_DARK[None, None, :] * soot_core[:, :, None]
    albedo = albedo * (1.0 - soot_lead[:, :, None]) + COL_SOOT_LEAD[None, None, :] * soot_lead[:, :, None]

    roughness = roughness * (1.0 - soot_core) + np.maximum(roughness, 0.86 + 0.08 * soot_core) * soot_core
    metallic *= 1.0 - 0.80 * soot_core

    # --- B. BMW 132A-3 Radial Oil & Grease Seepage Streaks ---
    oil_streaks = smoothstep(0.46, 0.74, 0.58 * n_stream + 0.42 * n_stream_fine)
    oil_nac = np.where(is_nacelle & (nac_dy > 0.75) & (nac_dy < 3.2), oil_streaks * np.where(Nz < -0.10, 0.60, 0.30), 0.0)
    oil_wing_aft = np.where(
        is_wing_all & (np.abs(dx_nac) < 1.15) & (Y < NACELLE_FRONT_Y - 1.05),
        oil_streaks * np.where(Nz < -0.20, 0.46, 0.22),
        0.0,
    )
    oil_belly = np.where((is_fuse | is_fairing) & (Nz < -0.40) & (Y > -3.5) & (Y < 3.4), oil_streaks * 0.34, 0.0)
    oil_w = np.maximum.reduce([oil_nac, oil_wing_aft, oil_belly])
    albedo = albedo * (1.0 - oil_w[:, :, None]) + COL_OIL[None, None, :] * oil_w[:, :, None]
    roughness = roughness * (1.0 - oil_w) + 0.24 * oil_w

    # --- C. Heavy Wing-Walk Boot Scuffing & Exposed Duralumin Ridge/Edge Wear ---
    walk_scuff = np.where(
        wing_walk_m > 0.20,
        np.clip((0.45 + 0.55 * n_mid) * 0.34, 0.0, 0.40),
        0.0,
    )
    albedo = albedo * (1.0 - walk_scuff[:, :, None]) + COL_DIRT[None, None, :] * walk_scuff[:, :, None]
    roughness = np.clip(roughness + 0.08 * walk_scuff, 0.20, 0.96)

    # Exposed brushed/dull Junkers Duralumin alloy on:
    # - Heavy boot-scuff wing-root walkways (especially along Wellblech ridge crests!)
    # - NACA cowling leading edges & fastener seams
    # - Wing leading-edge rain erosion & fuselage strap/door edges
    chip_grain = 0.38 * n_fine + 0.62 * n_micro
    chip_cluster = smoothstep(0.45, 0.76, 0.62 * n_mid + 0.38 * n_broad)
    walk_metal_wear = np.where(
        wing_walk_m > 0.25,
        smoothstep(0.56, 0.80, chip_grain + 0.18 * ridge_crest) * (0.40 + 0.60 * chip_cluster) * 0.34,
        0.0,
    )
    le_wear = np.where(
        is_wing & (c_frac < 0.045) & (absX > 1.10) & (absX < 14.1),
        smoothstep(0.62, 0.78, chip_grain + 0.10 * ridge_crest) * chip_cluster * 0.42,
        0.0,
    )
    edge_chips = np.where(
        (wear_edge_prox > 0.14) | (is_nacelle & (nac_dy < 0.36)),
        smoothstep(0.64, 0.78, chip_grain + 0.08 * wear_edge_prox) * chip_cluster * 0.48,
        0.0,
    )
    # Subtle ridge-top paint rub along fuselage/wing Wellblech crests
    ridge_wear = np.where(
        (ridge_crest > 0.72) & (marking_mask < 0.1),
        smoothstep(0.72, 0.86, chip_grain) * chip_cluster * 0.18,
        0.0,
    )
    paint_chips = np.clip(np.maximum.reduce([walk_metal_wear, le_wear, edge_chips, ridge_wear]), 0.0, 0.82)

    albedo = albedo * (1.0 - paint_chips[:, :, None]) + COL_DURALUMIN[None, None, :] * paint_chips[:, :, None]
    metallic = np.clip(metallic + 0.80 * paint_chips, 0.0, 0.86)
    roughness = roughness * (1.0 - paint_chips) + 0.28 * paint_chips

    # --- D. Wellblech Micro-Cavity, Seam Cavity & Cycles AO Darkening ---
    cavity_s = blur_3x3(cavity)
    del cavity

    combined_ao = np.clip(ao_4k * cavity_s, 0.0, 1.0)
    albedo *= (0.76 + 0.24 * cavity_s)[:, :, None]
    albedo *= (0.85 + 0.15 * ao_4k)[:, :, None]
    roughness = np.clip(roughness + (1.0 - cavity_s) * 0.14, 0.20, 0.96)

    # =========================================================================
    # 6. SAVE 4K ALBEDO, 4K NORMAL, 2K ORM & 2K AO
    # =========================================================================
    print("[ju52-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    # Zero high-entropy noise in unused UV gutter pixels (beyond 4px dilated border)
    # so lossless PNGs & packed GLB stay lean (~12-15 MB) with zero seam bleeding!
    albedo_u8 = np.uint8(np.clip(np.rint(albedo * 127.0) * 2.0, 0, 255))
    albedo_u8[~valid_dil] = np.array([58, 66, 52], dtype=np.uint8)
    Image.fromarray(albedo_u8, mode="RGB").save(out / "ju52-3m_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "ju52-3m_camo_normal.png", optimize=True)

    orm_ao = np.where(valid_dil, np.clip(combined_ao * 255.0 + 0.5, 0, 255), 255).astype(np.uint8)
    orm_rg = np.where(valid_dil, np.clip(roughness * 255.0 + 0.5, 0, 255), 176).astype(np.uint8)
    orm_mt = np.where(valid_dil, np.clip(metallic * 255.0 + 0.5, 0, 255), 12).astype(np.uint8)
    orm_4k = np.stack([orm_ao, orm_rg, orm_mt], axis=-1)
    orm_2k_arr = np.asarray(
        Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS),
        dtype=np.uint8,
    )
    # 6-bit/7-bit quantization on 2K ORM/AO keeps full PBR fidelity while halving PNG/GLB size
    orm_2k_q = np.clip(np.rint(orm_2k_arr / 4.0) * 4.0, 0, 255).astype(np.uint8)
    Image.fromarray(orm_2k_q, mode="RGB").save(out / "ju52-3m_camo_orm.png", optimize=True)

    ao_2k_q = orm_2k_q[..., 0]
    Image.fromarray(ao_2k_q, mode="L").save(out / "ju52-3m_camo_ao.png", optimize=True)

    upper_wing = is_wing & (Nz > 0.5) & valid
    lower_wing = is_wing & (Nz < -0.5) & valid
    print(
        f"  [stats] upper-wing rough: {roughness[upper_wing].mean():.3f} "
        f"(metallic {metallic[upper_wing].mean():.3f}), "
        f"lower-wing rough: {roughness[lower_wing].mean():.3f}, "
        f"soot max: {soot_core.max():.2f}"
    )
    for fn in (
        "ju52-3m_paint_albedo.png",
        "ju52-3m_camo_normal.png",
        "ju52-3m_camo_orm.png",
        "ju52-3m_camo_ao.png",
    ):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_ju52_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
