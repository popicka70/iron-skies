"""4K photoreal PBR surface & paint synthesizer for the Arado Ar 234 B-2 Blitz.

100% original procedural textures (zero external image inputs, zero swastikas;
preserving the ar234-b2 CC BY-SA 4.0 bundle licensing).

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`ar234_camo_ao.png`) baked by `build_ar234_b2.py` and writes:

    <texture_dir>/ar234_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/ar234_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/ar234_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/ar234_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity (matching art/aircraft/ar234-b2/scheme.json):
    Arado Ar 234 B-2 Blitz, W.Nr. 140312, Verbandskennzeichen F1+GS, 8./KG 76,
    mid/late-1944 (ZERO swastikas — generic Balkenkreuz only).
    Late-war Luftwaffe jet bomber scheme: RLM 81 Braunviolett / RLM 82 Hellgrün
    angular upper splinter over RLM 76 Lichtblau flanks & undersides with soft
    wavy side demarcation and sprayed two-colour Luftwaffe mottle, crisp non-mirrored
    F1+GS codes & W.Nr. 140312, J2/B4 fuel filler triangles, Nicht betreten walkways,
    Achtung! Strahl! nacelle warning stripes, flush panel seams, raised/flush rivet
    lines, Dzus nacelle fasteners, heat-blued & scorched Jumo 004B exhaust zones,
    kerosene soot streaks, turbine oil seepage, and dark RLM 66 glazed-nose interior
    backing (cut away in hero cockpit view by AircraftVisual.cs).

Usage:
    python3 tools/blender/build_ar234_b2_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated 1944 Luftwaffe RLM colours (sRGB 0..1, daylight/ACES calibrated)
# ---------------------------------------------------------------------------

COL_RLM81 = np.array([70, 58, 46], dtype=np.float32) / 255.0        # RLM 81 Braunviolett
COL_RLM82 = np.array([80, 98, 60], dtype=np.float32) / 255.0        # RLM 82 Hellgrün
COL_RLM76 = np.array([156, 170, 179], dtype=np.float32) / 255.0     # RLM 76 Lichtblau
COL_RLM66 = np.array([28, 31, 34], dtype=np.float32) / 255.0        # RLM 66 Schwarzgrau (glazed nose backing)
COL_RLM02 = np.array([102, 106, 86], dtype=np.float32) / 255.0      # RLM 02 Grau (wheel wells / door interiors)
COL_RLM04 = np.array([198, 154, 34], dtype=np.float32) / 255.0      # RLM 04 Gelb (J2 / B4 fuel triangles)
COL_LW_WHITE = np.array([218, 218, 210], dtype=np.float32) / 255.0  # Aged matte Luftwaffe white
COL_LW_BLACK = np.array([22, 23, 24], dtype=np.float32) / 255.0     # Matte Luftwaffe black
COL_LW_RED = np.array([144, 38, 34], dtype=np.float32) / 255.0      # Technical stencil red
COL_ALCLAD = np.array([162, 168, 172], dtype=np.float32) / 255.0    # Bare duralumin micro-chipping
COL_CHALK = np.array([152, 150, 144], dtype=np.float32) / 255.0     # Sun-chalked matte veil
COL_HEAT_BLUE = np.array([58, 64, 86], dtype=np.float32) / 255.0    # Jumo 004B heat-blued steel
COL_HEAT_STRAW = np.array([96, 78, 58], dtype=np.float32) / 255.0   # Jumo 004B heat-straw oxide
COL_SOOT_DARK = np.array([20, 19, 18], dtype=np.float32) / 255.0    # Jumo 004B charcoal kerosene soot
COL_SOOT_BROWN = np.array([48, 38, 30], dtype=np.float32) / 255.0   # Warm burnt kerosene halo
COL_OIL = np.array([24, 20, 16], dtype=np.float32) / 255.0          # Turbine & hydraulic oil seepage
COL_DIRT = np.array([86, 78, 62], dtype=np.float32) / 255.0         # Airfield dust & crew boot scuff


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
    img: np.ndarray, u: np.ndarray, v: np.ndarray, u_range: tuple[float, float], v_range: tuple[float, float]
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
    v00 = img[iy, ix]
    v10 = img[iy, ix + 1]
    v01 = img[iy + 1, ix]
    v11 = img[iy + 1, ix + 1]
    out = (v00 * (1.0 - dx) + v10 * dx) * (1.0 - dy) + (v01 * (1.0 - dx) + v11 * dx) * dy
    in_bounds = (u >= u0) & (u <= u1) & (v >= v0) & (v <= v1)
    return np.where(in_bounds, out, 0.0)


# ---------------------------------------------------------------------------
# Pure-vector Luftwaffe angular block glyphs (F, 1, G, S, 0, 2, 3, 4)
# ---------------------------------------------------------------------------


def draw_lw_glyph(
    draw: ImageDraw.ImageDraw, ch: str, x0: float, y0: float, w: float, h: float, stroke: float, fill: int = 255
) -> None:
    """Draw a crisp WW2 Luftwaffe DIN-style chamfered block character."""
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

    if ch == "F":
        rect(x0, y0, x0 + s, y1)
        rect(x0, y0, x1, y0 + s)
        rect(x0, ym - s * 0.5, x1 - w * 0.14, ym + s * 0.5)
    elif ch == "G":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y0 + h * 0.28),
            (x1 - s, y0 + h * 0.28), (x1 - s, y0 + s), (x0 + s, y0 + s),
            (x0 + s, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.45),
            (xm - s * 0.10, ym + s * 0.45), (xm - s * 0.10, ym - s * 0.45),
            (x1, ym - s * 0.45), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1),
            (x0, y1 - c), (x0, y0 + c),
        ])
    elif ch == "S":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y0 + h * 0.28),
            (x1 - s, y0 + h * 0.28), (x1 - s, y0 + s), (x0 + s, y0 + s),
            (x0 + s, ym - s * 0.45), (x1 - c, ym - s * 0.45), (x1, ym - s * 0.45 + c),
            (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c),
            (x0, y1 - h * 0.28), (x0 + s, y1 - h * 0.28), (x0 + s, y1 - s),
            (x1 - s, y1 - s), (x1 - s, ym + s * 0.45), (x0 + c, ym + s * 0.45),
            (x0, ym + s * 0.45 - c), (x0, y0 + c),
        ])
    elif ch == "0":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, y1 - s], fill=0)
    elif ch == "1":
        rect(xm - s * 0.5, y0, xm + s * 0.5, y1)
        poly([(xm - s * 0.5, y0), (xm + s * 0.25, y0), (x0 + w * 0.12, y0 + h * 0.25), (x0 + w * 0.12, y0 + h * 0.37)])
        rect(x0 + w * 0.14, y1 - s, x1 - w * 0.14, y1)
    elif ch == "2":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - s * 0.1),
            (x1 - c, ym + s * 0.35), (x0 + s, y1 - s), (x1, y1 - s),
            (x1, y1), (x0, y1), (x0, y1 - s * 1.05), (x1 - s, ym),
            (x1 - s, y0 + s), (x0 + s, y0 + s), (x0 + s, y0 + h * 0.28),
            (x0, y0 + h * 0.28), (x0, y0 + c),
        ])
    elif ch == "3":
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.4), (x1 - c * 0.5, ym),
            (x1, ym + c * 0.4), (x1, y1 - c), (x1 - c, y1), (x0, y1),
            (x0, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.45),
            (x0 + w * 0.28, ym + s * 0.45), (x0 + w * 0.28, ym - s * 0.45),
            (x1 - s, ym - s * 0.45), (x1 - s, y0 + s), (x0, y0 + s),
        ])
    elif ch == "4":
        poly([(x0 + w * 0.56, y0), (x0 + w * 0.56 + s, y0), (x0 + s, ym + s * 0.2), (x0, ym + s * 0.2)])
        rect(x0, ym, x1, ym + s)
        rect(x0 + w * 0.56, y0, x0 + w * 0.56 + s, y1)


def rasterize_lw_string(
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
    dilate_px: int = 0,
) -> np.ndarray:
    """Rasterize Luftwaffe characters into a side-view float mask [0, 1]."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)

    gw = int(round(width_m * ppm))
    gh = int(round(height_m * ppm))
    gs = max(2, int(round(stroke_m * ppm)))
    pad = max(6, dilate_px + 4)
    for ch, yc in zip(text, y_centers_m):
        if ch == " ":
            continue
        glyph = Image.new("L", (gw + 2 * pad, gh + 2 * pad), 0)
        gd = ImageDraw.Draw(glyph)
        draw_lw_glyph(gd, ch, pad, pad, gw, gh, gs, fill=255)
        if dilate_px > 0:
            glyph = glyph.filter(ImageFilter.MaxFilter(2 * dilate_px + 1))
        if mirror_u:
            glyph = glyph.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        px = int(round((yc - u0) * ppm - (gw + 2 * pad) * 0.5))
        py = int(round((v1 - z_center_m) * ppm - (gh + 2 * pad) * 0.5))
        img.paste(glyph, (px, py), glyph)

    img = img.filter(ImageFilter.GaussianBlur(0.75))
    return np.asarray(img, dtype=np.float32) / 255.0


# ---------------------------------------------------------------------------
# Soft-edged 2D camouflage masks matching art/aircraft/ar234-b2/scheme.json
# ---------------------------------------------------------------------------


def build_splinter_plan_mask(u_range=(-7.25, 7.25), v_range=(-7.65, 5.10), ppm=140) -> np.ndarray:
    """RLM 81 Braunviolett angular splinter over RLM 82 Hellgrün in plan view."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)

    def poly_m(pts):
        px = [((x - u0) * ppm, (v1 - y) * ppm) for x, y in pts]
        draw.polygon(px, fill=255)

    # Exact Ar 234 B-2 8./KG 76 splinter layout from scheme.json
    # Port wing broad angular RLM 81 segment
    poly_m([(-7.2, -1.9), (-0.35, -1.0), (-0.35, 0.75), (-2.2, 0.55), (-4.4, 0.25), (-6.4, -0.1), (-7.2, -0.5)])
    # Starboard wing aft-swept RLM 81 segment + forward outboard patch
    poly_m([(0.35, -2.2), (2.1, -1.1), (4.4, -0.75), (7.2, -0.55), (7.2, -0.95), (3.2, -1.55), (0.35, -2.2)])
    poly_m([(3.4, 0.65), (5.8, 0.30), (5.3, -0.45), (3.1, -0.25)])
    # Forward & aft fuselage spine RLM 81 segments
    poly_m([(-0.45, 0.85), (-0.45, 4.95), (0.45, 4.95), (0.45, 0.85)])
    poly_m([(-0.45, -1.60), (-0.45, -7.58), (0.45, -7.58), (0.45, -1.60)])
    # Tailplane angular splinter (asymmetric port/starboard split for realism)
    poly_m([(-2.60, -7.55), (-2.55, -5.60), (0.15, -5.60), (0.35, -7.55)])
    poly_m([(1.15, -5.60), (2.55, -5.60), (2.60, -7.55), (1.45, -7.55)])
    # Staggered nacelle upper splinter patches
    poly_m([(-2.55, 1.95), (-1.45, 1.95), (-1.45, 0.35), (-2.55, 0.55)])
    poly_m([(1.45, 0.75), (2.55, 0.55), (2.55, -1.15), (1.45, -0.95)])

    img = img.filter(ImageFilter.GaussianBlur(0.042 * ppm))
    return np.asarray(img, dtype=np.float32) / 255.0


def build_side_camo_masks(side: int, u_range=(-7.65, 5.10), v_range=(-1.15, 2.65), ppm=140) -> tuple[np.ndarray, np.ndarray]:
    """Return (rlm82_upper_mask, rlm81_upper_mask) on fuselage & fin side elevation."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))

    img82 = Image.new("L", (W, H), 0)
    d82 = ImageDraw.Draw(img82)
    img81 = Image.new("L", (W, H), 0)
    d81 = ImageDraw.Draw(img81)

    def poly(draw, pts):
        px = [((y - u0) * ppm, (v1 - z) * ppm) for y, z in pts]
        draw.polygon(px, fill=255)

    # Wavy side demarcation matching scheme.json (slightly asymmetric port vs starboard)
    dz = 0.02 if side > 0 else -0.02
    poly(d82, [
        (5.1, 0.18 + dz), (3.0, 0.26 - dz), (1.0, 0.32 + dz), (-1.0, 0.38 - dz),
        (-3.0, 0.44 + dz), (-5.6, 0.54 - dz), (-7.65, 0.58), (-7.65, 2.65), (5.1, 2.65),
    ])
    poly(d81, [(5.1, 0.22), (1.5, 0.38), (0.3, 2.65), (5.1, 2.65)])
    poly(d81, [(-1.4, 0.42), (-5.6, 0.62), (-7.65, 0.72), (-7.65, 2.65), (-0.7, 2.65)])

    img82 = img82.filter(ImageFilter.GaussianBlur(0.062 * ppm))
    img81 = img81.filter(ImageFilter.GaussianBlur(0.058 * ppm))
    return (
        np.asarray(img82, dtype=np.float32) / 255.0,
        np.asarray(img81, dtype=np.float32) / 255.0,
    )


def wing_le_te_ar234(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Piecewise-linear fit to the Ar 234 B-2 wing planform LE & TE Y (metres)."""
    xs = np.array([0.0, 0.73, 1.00, 2.00, 3.00, 4.40, 4.60, 6.80, 7.205], dtype=np.float32)
    les = np.array([0.850, 0.830, 0.803, 0.688, 0.567, 0.380, 0.348, -0.040, -0.340], dtype=np.float32)
    tes = np.array([-1.650, -1.638, -1.627, -1.563, -1.468, -1.380, -1.343, -0.960, -0.770], dtype=np.float32)
    return np.interp(abs_x, xs, les).astype(np.float32), np.interp(abs_x, xs, tes).astype(np.float32)


def ar234_nose_sill_z(y_pos: np.ndarray) -> np.ndarray:
    """Exact lower glazing sill meridian Z(Y) matching AircraftVisual.Ar234NoseSillY."""
    ys = np.array([2.63, 3.09, 3.55, 4.01, 4.47, 4.93], dtype=np.float32)
    zs = np.array([-0.036, -0.035, -0.059, -0.044, -0.171, -0.348], dtype=np.float32)
    return np.interp(y_pos, ys, zs).astype(np.float32)


# ---------------------------------------------------------------------------
# Main 4K photoreal skin synthesizer
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, texture_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("[ar234-skin] Loading 4K baked geometry buffers & 2K Cycles AO...")
    pos = np.load(cache / "pos.npy") - 10.0          # (4096, 4096, 3) Blender world XYZ metres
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
    Ny = nrm[:, :, 1]
    Nz = nrm[:, :, 2]
    tag = np.rint(tag_raw[:, :, 0] * 10.0).astype(np.uint8)
    valid = tag_raw[:, :, 1] > 0.5
    # Tags: 0=fuselage, 1=wing/fairings, 2=tailplane/fin, 3=nacelles/pylons,
    #       5=control surfaces, 6=gear doors, 7=wheel well liners
    del pos, nrm, tag_raw, nlen

    raw_ao_path = cache / "ao_raw.png"
    ao_path = out / "ar234_camo_ao.png"
    src_ao = raw_ao_path if raw_ao_path.exists() else ao_path
    if src_ao.exists():
        ao_2k = np.asarray(Image.open(src_ao).convert("L"), dtype=np.float32) / 255.0
        ao_4k = np.asarray(
            Image.fromarray(np.uint8(np.clip(ao_2k * 255.0, 0, 255))).resize(
                (W, H), Image.Resampling.BILINEAR
            ),
            dtype=np.float32,
        ) / 255.0
        del ao_2k
    else:
        ao_4k = np.ones((H, W), dtype=np.float32)

    print("[ar234-skin] Generating multi-scale 3D noise & Luftwaffe sprayed mottle fields...")
    n_broad = value_noise_3d(X, Y, Z, 1.30, 5101)
    n_mid = value_noise_3d(X, Y, Z, 5.2, 5202)
    n_fine = value_noise_3d(X, Y, Z, 26.0, 5303)
    n_micro = value_noise_3d(X, Y, Z, 110.0, 5404)
    n_stream = value_noise_3d(X * 6.5, Y * 0.50, Z * 6.5, 2.2, 5505)
    n_stream_fine = value_noise_3d(X * 14.0, Y * 1.10, Z * 14.0, 2.4, 5606)

    # Authentic airbrushed two-colour Luftwaffe flank & fin mottle fields
    m_82_a = value_noise_3d(X * 1.1, Y * 2.3, Z * 2.9, 1.8, 6001)
    m_82_b = value_noise_3d(X * 1.3, Y * 3.7, Z * 4.4, 2.6, 6002)
    m_81_a = value_noise_3d(X * 1.2, Y * 2.6, Z * 3.3, 2.0, 6003)
    m_81_b = value_noise_3d(X * 1.4, Y * 4.1, Z * 4.7, 2.9, 6004)
    m_cluster = value_noise_3d(X, Y * 0.65, Z * 1.1, 1.0, 6005)

    # =========================================================================
    # 1. CAMOUFLAGE BASE (RLM 81/82 UPPER SPLINTER OVER RLM 76 + SPRAYED MOTTLE)
    # =========================================================================
    print("[ar234-skin] Painting 8./KG 76 RLM 81/82/76 splinter camo, mottle & markings...")
    plan_u, plan_v = (-7.25, 7.25), (-7.65, 5.10)
    side_u, side_v = (-7.65, 5.10), (-1.15, 2.65)
    splinter_plan = build_splinter_plan_mask(plan_u, plan_v)
    s82_stbd, s81_stbd = build_side_camo_masks(+1, side_u, side_v)
    s82_port, s81_port = build_side_camo_masks(-1, side_u, side_v)

    p_81_plan = sample_2d(splinter_plan, X, Y, plan_u, plan_v)
    side_82 = np.where(X >= 0.0, sample_2d(s82_stbd, Y, Z, side_u, side_v),
                       sample_2d(s82_port, Y, Z, side_u, side_v))
    side_81 = np.where(X >= 0.0, sample_2d(s81_stbd, Y, Z, side_u, side_v),
                       sample_2d(s81_port, Y, Z, side_u, side_v))

    is_fuse = (tag == 0)
    is_wing = (tag == 1)
    is_fin = ((tag == 2) | (tag == 5)) & (absX < 0.24) & (Y < -5.20) & (Z > 0.56)
    is_tailplane = ((tag == 2) | (tag == 5)) & ~is_fin & (Y < -5.00)
    is_wing_ctrl = (tag == 5) & (Y > -2.50)
    is_wing_all = is_wing | is_wing_ctrl
    is_nacelle = (tag == 3)
    is_door = (tag == 6)
    is_well = (tag == 7)
    is_fuse_or_fin = is_fuse | is_fin
    is_wing_or_tail = is_wing_all | is_tailplane

    # Start from RLM 76 Lichtblau everywhere
    albedo = np.broadcast_to(COL_RLM76, (H, W, 3)).copy()

    # Fuselage & vertical fin sprayed RLM 81/82 mottle over RLM 76 sides
    fuse_mottle_env = np.where(
        is_fuse & (np.abs(Nx) > 0.26) & (Y < 4.45) & (Y > -6.90),
        smoothstep(-0.62, -0.12, Z) * (1.0 - smoothstep(0.24, 0.44, Z) * 0.35),
        0.0,
    )
    fin_mottle_env = np.where(
        is_fin & (np.abs(Nx) > 0.30),
        0.72 * smoothstep(0.65, 1.05, Z),
        0.0,
    )
    mottle_env = np.maximum(fuse_mottle_env, fin_mottle_env)
    mottle_82 = smoothstep(0.55, 0.72, m_82_a * 0.62 + m_82_b * 0.38 + 0.12 * m_cluster)
    mottle_81 = smoothstep(0.59, 0.76, m_81_a * 0.60 + m_81_b * 0.40 + 0.10 * m_cluster)

    m82_w = mottle_env * mottle_82 * 0.68
    m81_w = mottle_env * mottle_81 * 0.62
    albedo = albedo * (1.0 - m82_w[:, :, None]) + COL_RLM82 * m82_w[:, :, None]
    albedo = albedo * (1.0 - m81_w[:, :, None]) + COL_RLM81 * m81_w[:, :, None]

    # Upper fuselage spine, vertical fin cap, upper wings/tailplane & upper nacelles
    upper_fuse_w = np.where(
        is_fuse,
        np.clip(np.maximum(side_82, smoothstep(0.18, 0.48, Nz)), 0.0, 1.0),
        0.0,
    )
    upper_fuse_w = np.where(is_fuse & (Z < -0.18) & (Nz < 0.12), 0.0, upper_fuse_w)
    # Vertical fin & rudder: soft RLM 81/82 upper camouflage fading into mottled RLM 76 lower fin
    upper_fin_w = np.where(is_fin, smoothstep(0.75, 1.85, Z) * 0.78, 0.0)

    upper_wing_w = np.where(is_wing_or_tail, smoothstep(-0.08, 0.22, Nz), 0.0)
    # Jumo 004B nacelle upper camo with soft wavy RLM 76 lower flank demarcation at Z ≈ -0.22
    nac_demarc = -0.22 + 0.045 * np.sin(Y * 2.6 + np.sign(X) * 0.8)
    upper_nac_w = np.where(is_nacelle, smoothstep(nac_demarc - 0.06, nac_demarc + 0.06, Z), 0.0)

    upper_w = np.where(
        is_door | is_well,
        0.0,
        np.maximum.reduce([upper_fuse_w, upper_fin_w, upper_wing_w, upper_nac_w]),
    )
    upper_81 = np.where(is_fuse_or_fin & (np.abs(Nx) > 0.45), side_81, p_81_plan)
    upper_col = COL_RLM82 * (1.0 - upper_81[:, :, None]) + COL_RLM81 * upper_81[:, :, None]
    albedo = albedo * (1.0 - upper_w[:, :, None]) + upper_col * upper_w[:, :, None]

    # Wheel well liners (tag == 7) & inner face of gear doors (tag == 6): RLM 02 Grau primer
    door_inner = is_door & ((X * Nx) < -0.15)
    door_outer = is_door & ~door_inner
    is_primer_area = is_well | door_inner
    # Outer face of main/nose gear doors: weathered RLM 76 + subtle mottle matching lower fuselage!
    door_mottle = smoothstep(0.55, 0.76, m_81_a * 0.6 + m_82_a * 0.4) * 0.28
    door_outer_col = COL_RLM76 * (0.91 - door_mottle[:, :, None] * 0.45) + COL_RLM81 * (door_mottle[:, :, None] * 0.45)
    albedo = np.where(door_outer[:, :, None], door_outer_col, albedo)
    albedo = np.where(is_primer_area[:, :, None], COL_RLM02[None, None, :] * (0.84 + 0.16 * n_mid[:, :, None]), albedo)

    # Rear pressure bulkhead at s = 2.42 (Y ~ 2.63, forward-facing) + inner lower cabin walls:
    # dark RLM 66 Schwarzgrau interior finish (never bright external camo inside the glazed cabin!)
    in_rear_bulkhead = is_fuse & (Y >= 2.58) & (Y <= 2.68) & (Ny > 0.65)
    in_cabin_inner_wall = is_fuse & (Y > 2.60) & (Y < 3.63) & ((X * Nx < -0.15) | (Nz > 0.35))
    is_cabin_interior = in_rear_bulkhead | in_cabin_inner_wall
    albedo = np.where(is_cabin_interior[:, :, None], COL_RLM66[None, None, :] * (0.92 + 0.12 * n_mid[:, :, None]), albedo)
    glass_w = np.zeros((H, W), dtype=np.float32)
    mull_w = np.zeros((H, W), dtype=np.float32)
    sill_z = ar234_nose_sill_z(Y)

    # Wing chord helpers
    le_y, te_y = wing_le_te_ar234(absX)
    chord = np.maximum(0.18, le_y - te_y)
    c_frac = np.clip((le_y - Y) / chord, 0.0, 1.0)

    # Darken recessed wing/tailplane control-surface hinge coves & fin/rudder base cove
    # so there is NEVER a bright pale RLM 76 line along the flap/aileron gap or rudder wedge!
    wing_cove = is_wing_all & (c_frac > 0.66) & (c_frac < 0.78) & (np.abs(Nz) < 0.45)
    tail_cove = is_tailplane & (Y < -6.45) & (Y > -6.85) & (np.abs(Nz) < 0.45)
    fin_cove = is_fin & (Y < -6.65) & (np.abs(Ny) > 0.42)
    tailcone_cap = is_fuse & (Y < -7.25) & (Z > -0.15) & (Ny < -0.45)
    is_cove_shadow = wing_cove | tail_cove | fin_cove
    albedo = np.where(is_cove_shadow[:, :, None], COL_RLM02[None, None, :] * 0.48, albedo)
    albedo = np.where(tailcone_cap[:, :, None], COL_RLM81 * 0.72 + COL_RLM76 * 0.28, albedo)

    # =========================================================================
    # 2. NATIONAL INSIGNIA, 8./KG 76 `F1+GS` CODES, W.NR. 140312 & STENCILS
    #    ZERO SWASTIKAS per repo rule!
    # =========================================================================
    marking_mask = np.zeros((H, W), dtype=np.float32)

    def paint_rect(u_c, v_c, hu, hv, u_coord, v_coord, col, mask_cond, soft=0.0035):
        nonlocal albedo, marking_mask
        d = np.maximum(np.abs(u_coord - u_c) - hu, np.abs(v_coord - v_c) - hv)
        w = np.where(mask_cond, 1.0 - smoothstep(-soft, soft, d), 0.0)
        albedo = albedo * (1.0 - w[:, :, None]) + col * w[:, :, None]
        marking_mask = np.maximum(marking_mask, w)

    def paint_balkenkreuz(u_c, v_c, size_m, u_coord, v_coord, mask_cond):
        arm_len = size_m * 0.50
        white_half_w = size_m * 0.150
        black_len = size_m * 0.390
        black_half_w = size_m * 0.090
        paint_rect(u_c, v_c, arm_len, white_half_w, u_coord, v_coord, COL_LW_WHITE, mask_cond)
        paint_rect(u_c, v_c, white_half_w, arm_len, u_coord, v_coord, COL_LW_WHITE, mask_cond)
        paint_rect(u_c, v_c, black_len, black_half_w, u_coord, v_coord, COL_LW_BLACK, mask_cond)
        paint_rect(u_c, v_c, black_half_w, black_len, u_coord, v_coord, COL_LW_BLACK, mask_cond)

    # Upper & lower wing Balkenkreuze (|X| = 4.55, Y = -0.55, matching scheme.json)
    upper_wing_m = is_wing_all & (Nz > 0.35) & (absX > 3.5) & (absX < 5.7)
    lower_wing_m = is_wing_all & (Nz < -0.35) & (absX > 3.5) & (absX < 5.7)
    for sx in (-1.0, 1.0):
        paint_balkenkreuz(sx * 4.55, -0.55, 0.88, X, Y, upper_wing_m)
        paint_balkenkreuz(sx * 4.55, -0.55, 0.92, X, Y, lower_wing_m)

    # Fuselage Balkenkreuze (Y = -3.00, Z = +0.05, 0.84 m, matching scheme.json)
    fuse_flank = is_fuse & (np.abs(Nx) > 0.52) & (Z > -0.52) & (Z < 0.52) & (Y < -1.20) & (Y > -6.00)
    paint_balkenkreuz(-3.00, 0.05, 0.84, Y, Z, fuse_flank)

    # 8./KG 76 Verbandskennzeichen `F1+GS` (left-to-right on BOTH sides!)
    # Starboard (+X): nose (+Y) is RIGHT -> F1 aft at -3.95, GS forward at -2.05, mirror_u=False
    # Port (-X): nose (+Y) is LEFT -> F1 forward at -2.05, GS aft at -3.95, mirror_u=True
    code_h = 0.42
    code_w = 0.25
    code_s = 0.056
    # Starboard: left-to-right = increasing Y
    stbd_f1_w = rasterize_lw_string("F1", [-4.11, -3.79], 0.05, code_h, code_w, code_s,
                                    side_u, side_v, ppm=220, mirror_u=False, dilate_px=3)
    stbd_f1_b = rasterize_lw_string("F1", [-4.11, -3.79], 0.05, code_h, code_w, code_s,
                                    side_u, side_v, ppm=220, mirror_u=False, dilate_px=0)
    stbd_gs_w = rasterize_lw_string("GS", [-2.21, -1.89], 0.05, code_h, code_w, code_s,
                                    side_u, side_v, ppm=220, mirror_u=False, dilate_px=3)
    stbd_gs_b = rasterize_lw_string("GS", [-2.21, -1.89], 0.05, code_h, code_w, code_s,
                                    side_u, side_v, ppm=220, mirror_u=False, dilate_px=0)
    # Port: left-to-right = decreasing Y, mirrored glyph
    port_f1_w = rasterize_lw_string("F1", [-1.89, -2.21], 0.05, code_h, code_w, code_s,
                                    side_u, side_v, ppm=220, mirror_u=True, dilate_px=3)
    port_f1_b = rasterize_lw_string("F1", [-1.89, -2.21], 0.05, code_h, code_w, code_s,
                                    side_u, side_v, ppm=220, mirror_u=True, dilate_px=0)
    port_gs_w = rasterize_lw_string("GS", [-3.79, -4.11], 0.05, code_h, code_w, code_s,
                                    side_u, side_v, ppm=220, mirror_u=True, dilate_px=3)
    port_gs_b = rasterize_lw_string("GS", [-3.79, -4.11], 0.05, code_h, code_w, code_s,
                                    side_u, side_v, ppm=220, mirror_u=True, dilate_px=0)

    stbd_code_w = np.maximum(stbd_f1_w, stbd_gs_w)
    stbd_code_b = np.maximum(stbd_f1_b, stbd_gs_b)
    port_code_w = np.maximum(port_f1_w, port_gs_w)
    port_code_b = np.maximum(port_f1_b, port_gs_b)

    cw = np.where(fuse_flank & (X >= 0.0), sample_2d(stbd_code_w, Y, Z, side_u, side_v),
                  np.where(fuse_flank & (X < 0.0), sample_2d(port_code_w, Y, Z, side_u, side_v), 0.0))
    cb = np.where(fuse_flank & (X >= 0.0), sample_2d(stbd_code_b, Y, Z, side_u, side_v),
                  np.where(fuse_flank & (X < 0.0), sample_2d(port_code_b, Y, Z, side_u, side_v), 0.0))
    albedo = albedo * (1.0 - cw[:, :, None]) + COL_LW_WHITE * cw[:, :, None]
    albedo = albedo * (1.0 - cb[:, :, None]) + COL_LW_BLACK * cb[:, :, None]
    marking_mask = np.maximum(marking_mask, cw)
    del stbd_f1_w, stbd_f1_b, stbd_gs_w, stbd_gs_b, port_f1_w, port_f1_b, port_gs_w, port_gs_b
    del stbd_code_w, stbd_code_b, port_code_w, port_code_b, cw, cb

    # Werknummer `140312` on rear fuselage flanks (Y = -5.35, Z = +0.06, matching scheme.json)
    wn_ys_stbd = [-5.58, -5.49, -5.40, -5.31, -5.22, -5.13]
    wn_ys_port = list(reversed(wn_ys_stbd))
    wn_stbd = rasterize_lw_string("140312", wn_ys_stbd, 0.06, 0.145, 0.068, 0.017,
                                  side_u, side_v, ppm=260, mirror_u=False)
    wn_port = rasterize_lw_string("140312", wn_ys_port, 0.06, 0.145, 0.068, 0.017,
                                  side_u, side_v, ppm=260, mirror_u=True)
    wn_w = np.where(fuse_flank & (X >= 0.0), sample_2d(wn_stbd, Y, Z, side_u, side_v),
                    np.where(fuse_flank & (X < 0.0), sample_2d(wn_port, Y, Z, side_u, side_v), 0.0))
    albedo = albedo * (1.0 - 0.92 * wn_w[:, :, None]) + COL_LW_BLACK * (0.92 * wn_w[:, :, None])
    marking_mask = np.maximum(marking_mask, wn_w)
    del wn_stbd, wn_port, wn_w

    # Authentic Ar 234 B-2 Technical Stencils:
    # (a) Wing-root red "Nicht betreten" walkway lines
    upper_inboard = is_wing & (Nz > 0.45) & (absX > 0.72) & (absX < 1.68)
    walk_x = np.exp(-((absX - 1.48) / 0.009) ** 2) * smoothstep(0.16, 0.20, c_frac) * (1.0 - smoothstep(0.70, 0.74, c_frac))
    walk_y = np.exp(-((c_frac - 0.18) / 0.0055) ** 2) * smoothstep(0.75, 0.80, absX) * (1.0 - smoothstep(1.46, 1.50, absX))
    walk_w = np.where(upper_inboard, np.clip(walk_x + walk_y, 0.0, 1.0), 0.0)
    albedo = albedo * (1.0 - 0.62 * walk_w[:, :, None]) + COL_LW_RED * (0.62 * walk_w[:, :, None])

    # (b) Yellow RLM 04 J2 jet-fuel filler triangles on port fuselage fuel bays
    port_fuse = is_fuse & (X < -0.20) & (np.abs(Nx) > 0.48)
    for ty, tz in ((0.45, 0.18), (-1.55, 0.20)):
        dy_t = Y - ty
        dz_t = tz - Z
        in_tri = (dz_t > -0.045) & (dz_t < 0.045) & (np.abs(dy_t) < 0.045 * (0.045 - dz_t) / 0.090 + 0.024)
        w_tri = np.where(port_fuse & in_tri, 0.90, 0.0)
        albedo = albedo * (1.0 - w_tri[:, :, None]) + COL_RLM04 * w_tri[:, :, None]

    # (c) Yellow B4 Riedel starter fuel triangles on top of each Jumo 004B nacelle
    nac_top = is_nacelle & (Nz > 0.55) & (Y > 1.05) & (Y < 1.45)
    in_b4 = (np.abs(Y - 1.25) < 0.042) & (np.abs(absX - 2.00) < 0.042)
    w_b4 = np.where(nac_top & in_b4, 0.88, 0.0)
    albedo = albedo * (1.0 - w_b4[:, :, None]) + COL_RLM04 * w_b4[:, :, None]

    # (d) Red "Achtung! Strahl!" intake & exhaust danger bands on Jumo 004B nacelles
    nac_danger = is_nacelle & ((np.abs(Y - 1.62) < 0.017) | (np.abs(Y + 1.56) < 0.017))
    w_dng = np.where(nac_danger, 0.80, 0.0)
    albedo = albedo * (1.0 - w_dng[:, :, None]) + COL_LW_RED * w_dng[:, :, None]

    # =========================================================================
    # 3. OPERATIONAL PAINT PATINA: PANEL-TO-PANEL TONING, SUN-CHALKING & GRIME
    # =========================================================================
    print("[ar234-skin] Applying panel-to-panel toning, sun-chalking & rain streaks...")
    fuse_bins = np.searchsorted(
        np.array([-7.15, -6.20, -5.40, -4.60, -3.80, -3.00, -2.20, -1.40, -0.60, 0.20, 1.00, 1.80, 2.65, 3.65], dtype=np.float32),
        Y,
    )
    fuse_z_bins = np.searchsorted(np.array([-0.52, -0.16, 0.20], dtype=np.float32), Z)
    wing_x_bins = np.searchsorted(
        np.array([0.74, 1.45, 2.35, 3.30, 4.45, 5.55, 6.75], dtype=np.float32), absX
    )
    wing_c_bins = np.searchsorted(np.array([0.28, 0.68], dtype=np.float32), c_frac)
    nac_y_bins = np.searchsorted(
        np.array([-1.62, -1.18, -0.55, 0.15, 0.85, 1.45], dtype=np.float32), Y
    )
    side_sign = np.where(X >= 0.0, 1, 2)

    panel_id = np.where(
        is_fuse,
        fuse_bins * 19 + fuse_z_bins * 7 + side_sign * 3,
        np.where(
            is_nacelle,
            nac_y_bins * 23 + side_sign * 5 + 200,
            wing_x_bins * 29 + wing_c_bins * 11 + side_sign * 3 + tag.astype(np.int32) * 41 + 400,
        ),
    )
    panel_hash = ((panel_id * 1103515245 + 12345) & 0x7FFF).astype(np.float32) / 32767.0
    panel_tone = 0.950 + 0.10 * panel_hash

    paint_breakup = (
        0.935
        + 0.088 * n_broad
        + 0.050 * (n_mid - 0.5)
        + 0.028 * (n_fine - 0.5)
        + 0.032 * (n_stream - 0.5)
    )
    albedo *= np.where((glass_w > 0.5)[:, :, None], 1.0, (panel_tone * paint_breakup)[:, :, None])

    # Sun-chalking on upper matte Luftwaffe lacquer surfaces
    under_w = np.where(is_door | is_well, 1.0, 1.0 - upper_w)
    up_exposure = np.clip(Nz, 0.0, 1.0) * (1.0 - under_w * 0.65) * (1.0 - glass_w)
    side_exposure = np.clip(np.abs(Nx), 0.0, 1.0) * 0.38 * (1.0 - glass_w)
    chalk_factor = (up_exposure + side_exposure * 0.45) * (0.055 + 0.068 * n_broad + 0.035 * (n_stream - 0.5))
    chalk_factor = np.clip(chalk_factor * (1.0 + 0.25 * marking_mask), 0.0, 0.19)
    albedo = albedo * (1.0 - chalk_factor[:, :, None]) + (COL_CHALK * (0.78 + 0.14 * n_mid[:, :, None])) * chalk_factor[:, :, None]

    # Vertical rain & condensation streaks down fuselage & nacelle flanks
    n_rain = value_noise_3d(X * 4.2, Y * 11.5, Z * 1.4, 2.2, 6909)
    rain_streak = np.where(
        (is_fuse | is_nacelle) & (np.abs(Nx) > 0.42) & (glass_w < 0.2) & (Z < 0.45) & (Z > -0.95),
        smoothstep(0.58, 0.82, n_rain) * (0.035 + 0.055 * smoothstep(0.38, -0.55, Z)),
        0.0,
    )
    albedo = albedo * (1.0 - rain_streak[:, :, None]) + (COL_DIRT * 0.52) * rain_streak[:, :, None]

    # Belly airfield dust along fuselage underside & main gear doors
    under_dust = (under_w * np.clip(-Nz, 0.0, 1.0) * (0.045 + 0.06 * n_stream)
                  * (1.0 - smoothstep(0.6, 3.2, absX) * 0.5))
    albedo = albedo * (1.0 - under_dust[:, :, None]) + COL_DIRT * under_dust[:, :, None]

    # =========================================================================
    # 4. 4K PHYSICAL RELIEF: FLUSH PANEL SEAMS, RIVET LINES, HATCHES & OIL-CANNING
    # =========================================================================
    print("[ar234-skin] Synthesizing 4K panel seams, flush rivet lines, Dzus fasteners & oil-canning...")
    height = np.zeros((H, W), dtype=np.float32)
    cavity = np.ones((H, W), dtype=np.float32)
    fastener_metal = np.zeros((H, W), dtype=np.float32)
    wear_edge_prox = np.zeros((H, W), dtype=np.float32)

    def add_groove(dist_m: np.ndarray, mask: np.ndarray, width_m: float, depth: float, cav: float, edge_wear: float = 0.0):
        g = np.where(mask, np.exp(-((dist_m / width_m) ** 2)), 0.0)
        height[:] -= g * depth
        cavity[:] *= 1.0 - g * cav
        if edge_wear > 0.0:
            ew = np.where(mask, np.exp(-((dist_m / (width_m * 3.6)) ** 2)) * edge_wear, 0.0)
            np.maximum(wear_edge_prox, ew, out=wear_edge_prox)

    fuse_paint = is_fuse & (glass_w < 0.25)

    # Fuselage circumferential structural former seams + tailcone drag-chute door (-7.15)
    for fy in (3.65, 2.65, 1.80, 1.00, 0.20, -0.60, -1.40, -2.20, -3.00, -3.80, -4.60, -5.40, -6.20, -7.15):
        ew = 0.62 if fy in (2.65, 1.00, -0.60, -7.15) else 0.18
        add_groove(np.abs(Y - fy), fuse_paint, 0.0021, 0.44, 0.28, edge_wear=ew)

    # Fuselage longitudinal stringer seams & lower belly chine
    for fz in (-0.52, -0.16, 0.20):
        add_groove(np.abs(Z - fz), fuse_paint & (Y < 2.65) & (Y > -6.80), 0.0019, 0.32, 0.20, edge_wear=0.18)

    # Glazing sill border seam along Ar234NoseSillY
    add_groove(np.abs(Z - sill_z), is_fuse & (Y >= 2.57) & (Y <= 4.95), 0.0028, 0.56, 0.36, edge_wear=0.45)

    # Dorsal fuel-tank & radio bay inspection hatches on fuselage spine
    for hy0, hy1 in ((1.05, 1.75), (-2.15, -1.45)):
        h_d = np.minimum(
            np.minimum(np.abs(Y - hy0), np.abs(Y - hy1)) + np.where(absX < 0.34, 0.0, 1.0),
            np.abs(absX - 0.32) + np.where((Y > hy0) & (Y < hy1), 0.0, 1.0),
        )
        add_groove(h_d, fuse_paint & (Nz > 0.35), 0.0023, 0.50, 0.32, edge_wear=0.68)

    # Wing main spar (28%), rear spar (68%), root fairing seam & spanwise Alclad sheets
    add_groove(np.abs(absX - 0.74), is_wing & (Y > -1.70) & (Y < 0.90), 0.0024, 0.52, 0.34, edge_wear=0.72)
    add_groove(np.abs(c_frac - 0.28) * chord, is_wing & (absX > 0.72) & (absX < 6.95), 0.0021, 0.44, 0.28, edge_wear=0.22)
    add_groove(np.abs(c_frac - 0.68) * chord, is_wing & (absX > 0.72) & (absX < 6.90), 0.0022, 0.48, 0.30, edge_wear=0.22)
    for wx in (1.45, 2.35, 3.30, 4.45, 5.55, 6.75):
        ew = 0.30 if wx in (1.45, 2.35) else 0.14
        add_groove(np.abs(absX - wx), is_wing_all & (c_frac > 0.05) & (c_frac < 0.94), 0.0019, 0.36, 0.22, edge_wear=ew)

    # Jumo 004B nacelle maintenance cowling seams & quick-release Dzus toggle fasteners
    for ny in (1.45, 0.85, 0.15, -0.55, -1.18, -1.62):
        add_groove(np.abs(Y - ny), is_nacelle, 0.0023, 0.54, 0.35, edge_wear=0.80)
    add_groove(np.abs(Z + 0.195), is_nacelle & (Y > -1.58) & (Y < 1.50), 0.0022, 0.48, 0.30, edge_wear=0.65)
    nac_fast_d = np.hypot(np.abs(((Y + 0.055) % 0.11) - 0.055), np.abs(Z + 0.175))
    nac_fast = np.where(is_nacelle & (Y > -1.55) & (Y < 1.50), np.exp(-((nac_fast_d - 0.0062) / 0.0016) ** 2), 0.0)
    height[:] -= nac_fast * 0.38
    cavity[:] *= 1.0 - nac_fast * 0.30
    fastener_metal = np.maximum(fastener_metal, nac_fast * 0.72)

    # Tailplane & vertical fin structural seams
    add_groove(np.abs(Y + 6.18), is_tailplane, 0.0020, 0.38, 0.24)
    add_groove(np.abs(Y + 6.50), is_tailplane, 0.0020, 0.38, 0.24)
    for tx in (0.75, 1.55, 2.20):
        add_groove(np.abs(absX - tx), is_tailplane, 0.0018, 0.32, 0.20)
    for fz in (1.05, 1.55, 2.02):
        add_groove(np.abs(Z - fz), is_fin, 0.0019, 0.34, 0.22)

    # Gear bay door perimeter flange & stiffener seam lines
    add_groove(np.abs(Z + 0.76), is_door & (Y < 0.0), 0.0020, 0.36, 0.24, edge_wear=0.35)
    add_groove(np.abs(Y + 0.95), is_door & (Y < 0.0), 0.0020, 0.36, 0.24, edge_wear=0.35)
    add_groove(np.abs(Y - 3.06), is_door & (Y > 0.0), 0.0018, 0.32, 0.22, edge_wear=0.30)

    # Raised/flush rivet rows along fuselage stringers, wing spars & nacelle collars
    riv_y = np.abs(((Y + 0.020) % 0.040) - 0.020)
    riv_x = np.abs(((absX + 0.020) % 0.040) - 0.020)

    riv_fuse_d = np.full((H, W), 1.0, dtype=np.float32)
    for rz in (-0.52, -0.16, 0.20):
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Z - rz) - 0.014, riv_y))
    riv_fuse = np.where(fuse_paint & (Y < 2.60), 1.0 - smoothstep(0.0020, 0.0038, riv_fuse_d), 0.0)

    riv_wing_d = np.minimum(
        np.hypot(np.abs((c_frac - 0.28) * chord) - 0.015, riv_x),
        np.hypot(np.abs((c_frac - 0.68) * chord) - 0.015, riv_x),
    )
    riv_wing = np.where(is_wing & (c_frac > 0.06) & (c_frac < 0.90), 1.0 - smoothstep(0.0020, 0.0036, riv_wing_d), 0.0)

    riv_nac_d = np.hypot(np.abs(Z + 0.195) - 0.016, riv_y)
    riv_nac = np.where(is_nacelle & (Y > -1.55) & (Y < 1.50), 1.0 - smoothstep(0.0020, 0.0036, riv_nac_d), 0.0)

    riv_all = np.maximum.reduce([riv_fuse, riv_wing, riv_nac])
    height[:] += riv_all * 0.12
    cavity[:] *= 1.0 - riv_all * 0.08

    # Stressed-skin metal oil-canning across large painted Alclad bays
    is_metal_skin = (is_fuse | is_wing_all | is_tailplane | is_fin | is_nacelle) & (glass_w < 0.2)
    oil_can = (
        np.sin(Y * 8.4 + n_broad * 3.0) * np.sin((absX + Z) * 9.8 + n_mid * 2.4) * 0.052
        + (n_mid - 0.5) * 0.042
        + (n_micro - 0.5) * 0.014
    )
    height[:] += np.where(is_metal_skin, oil_can, (n_micro - 0.5) * 0.018)

    # Tangent-space normal map (OpenGL +Y)
    h_img = Image.fromarray(np.uint8(np.clip((height * 0.28 + 0.5) * 255.0, 0, 255)))
    h_smooth = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.65)), dtype=np.float32) / 255.0
    dy, dx = np.gradient(h_smooth)
    strength = 2.75
    nx = -dx * strength
    ny = +dy * strength
    nz = np.ones_like(nx)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    normal_rgb = np.stack([nx * inv_len, ny * inv_len, nz * inv_len], axis=-1)
    normal_u8 = np.uint8(np.clip((normal_rgb * 0.5 + 0.5) * 255.0, 0, 255))
    del h_img, h_smooth, dx, dy, nx, ny, nz, inv_len, normal_rgb, height

    # =========================================================================
    # 5. PHYSICALLY BASED PBR ORM + JUMO 004B HEAT-BLUING, SOOT & WEAR
    # =========================================================================
    print("[ar234-skin] Computing PBR ORM, Jumo 004B heat-bluing, kerosene soot & wear...")

    # Matte/satin late-war Luftwaffe lacquer with subtle panel-to-panel roughness variation
    roughness = (
        0.50
        + 0.11 * up_exposure * (0.55 + 0.45 * n_broad)
        + 0.07 * (n_broad - 0.5)
        + 0.05 * (n_stream - 0.5)
        + 0.06 * (panel_hash - 0.5)
    ).astype(np.float32)
    roughness -= np.where(is_wing & (c_frac < 0.14), 0.045, 0.0)
    roughness += 0.03 * marking_mask * up_exposure
    roughness = np.where(glass_w > 0.35, 0.12 * (1.0 - mull_w) + 0.52 * mull_w, roughness)
    roughness = np.where(is_primer_area, 0.70 + 0.08 * n_mid, roughness)

    metallic = np.full((H, W), 0.035, dtype=np.float32)
    metallic = np.where(is_primer_area, 0.12, metallic)
    metallic = np.where(glass_w > 0.35, 0.16 * (1.0 - mull_w) + 0.25 * mull_w, metallic)

    # --- A. Jumo 004B Rear Nacelle Heat-Blued / Scorched Metal Exhaust Zone ---
    # Aft cowling behind combustion chambers (Y < -1.15, |X| ~ 2.00)
    nac_aft_t = np.clip((-1.15 - Y) / 0.68, 0.0, 1.0)
    heat_band = np.where(is_nacelle & (Y < -1.15), (nac_aft_t ** 1.25) * 0.78, 0.0)
    heat_col = (
        COL_HEAT_STRAW[None, None, :] * (1.0 - smoothstep(0.25, 0.80, nac_aft_t)[:, :, None])
        + COL_HEAT_BLUE[None, None, :] * smoothstep(0.25, 0.80, nac_aft_t)[:, :, None]
    ) * (0.88 + 0.22 * n_mid[:, :, None])
    albedo = albedo * (1.0 - heat_band[:, :, None]) + heat_col * heat_band[:, :, None]
    metallic = np.where(heat_band > 0.08, np.maximum(metallic, heat_band * 0.78), metallic)
    roughness = np.where(heat_band > 0.08, roughness * (1.0 - 0.35 * heat_band) + 0.36 * 0.35 * heat_band, roughness)

    # Kerosene turbine exhaust soot streaking aft along rear nacelle & lower wing/flap trailing edge
    ex_turb = 0.78 + 0.36 * n_stream + 0.18 * (n_fine - 0.5)
    nac_soot = np.where(
        (is_nacelle | is_wing_all) & (absX > 1.48) & (absX < 2.52) & (Y < -1.05) & (Y > -2.15),
        np.exp(-((absX - 2.00) / 0.34) ** 2) * smoothstep(-1.05, -1.62, Y) * ex_turb * 0.64,
        0.0,
    )
    # Also faint soot trail on lower aft wing/flap directly above/aft of exhaust plume
    flap_soot = np.where(
        is_wing_all & (Nz < 0.0) & (absX > 1.55) & (absX < 2.45) & (Y < -1.15),
        np.exp(-((absX - 2.00) / 0.30) ** 2) * smoothstep(-1.15, -1.55, Y) * ex_turb * 0.48,
        0.0,
    )
    soot_total = np.clip(np.maximum(nac_soot, flap_soot), 0.0, 0.76)
    albedo = albedo * (1.0 - soot_total[:, :, None] * 0.48) + COL_SOOT_BROWN * (soot_total[:, :, None] * 0.48)
    albedo = albedo * (1.0 - soot_total[:, :, None] * 0.60) + COL_SOOT_DARK * (soot_total[:, :, None] * 0.60)
    roughness = np.maximum(roughness, 0.52 + 0.40 * soot_total)
    metallic *= 1.0 - 0.65 * soot_total

    # --- B. Wing-Root Crew Scuffing & Two-Stage Alclad Micro-Chipping ---
    root_zone = is_wing & (Nz > 0.35) & (absX > 0.72) & (absX < 1.58) & (Y > -1.45) & (Y < 0.55)
    root_falloff = (1.0 - smoothstep(0.76, 1.55, absX)) * smoothstep(-1.42, -0.85, Y) * (1.0 - smoothstep(0.05, 0.52, Y))
    dirt_w = np.where(
        root_zone,
        np.clip(root_falloff * (0.28 + 0.30 * n_mid + 0.16 * n_stream), 0.0, 0.40),
        0.0,
    )
    albedo = albedo * (1.0 - dirt_w[:, :, None]) + COL_DIRT * dirt_w[:, :, None]
    roughness = np.clip(roughness + 0.22 * dirt_w, 0.18, 0.96)

    chip_grain = 0.38 * n_fine + 0.62 * n_micro
    chip_cluster = smoothstep(0.48, 0.78, 0.65 * n_mid + 0.35 * n_broad)
    chip_zones = (
        (wear_edge_prox > 0.10)
        | (is_wing_all & (c_frac < 0.035))
        | (is_nacelle & (Y > 1.52))
    ) & (glass_w < 0.1) & ~is_well
    paint_chips = np.where(
        chip_zones,
        smoothstep(0.65, 0.78, chip_grain + 0.07 * wear_edge_prox) * chip_cluster * 0.62,
        0.0,
    )
    chip_metal = np.clip(np.maximum(paint_chips, fastener_metal * 0.80), 0.0, 1.0)
    albedo = albedo * (1.0 - chip_metal[:, :, None]) + COL_ALCLAD * chip_metal[:, :, None]
    metallic = np.clip(metallic + 0.80 * chip_metal, 0.0, 0.90)
    roughness = roughness * (1.0 - chip_metal) + 0.28 * chip_metal

    # --- C. Turbine & Hydraulic Oil Seepage on Nacelle & Fuselage Bellies ---
    oil_streaks = smoothstep(0.58, 0.80, 0.60 * n_stream + 0.40 * n_stream_fine)
    oil_nac = np.where(is_nacelle & (Nz < -0.35) & (Y > -1.75) & (Y < 1.30), oil_streaks * 0.44, 0.0)
    oil_fuse = np.where(is_fuse & (Nz < -0.40) & (Y > -2.80) & (Y < 1.20), oil_streaks * 0.28, 0.0)
    oil_w = np.maximum(oil_nac, oil_fuse)
    albedo = albedo * (1.0 - oil_w[:, :, None]) + COL_OIL * oil_w[:, :, None]
    roughness = roughness * (1.0 - oil_w) + 0.22 * oil_w

    # --- D. Panel-Line Cavity & Cycles AO Darkening ---
    cav_img = Image.fromarray(np.uint8(np.clip(cavity * 255.0, 0, 255)))
    cavity_s = np.asarray(cav_img.filter(ImageFilter.GaussianBlur(0.60)), dtype=np.float32) / 255.0
    del cav_img, cavity

    combined_ao = np.clip(ao_4k * cavity_s, 0.0, 1.0)
    albedo *= (0.76 + 0.24 * cavity_s)[:, :, None]
    albedo *= (0.84 + 0.16 * ao_4k)[:, :, None]
    roughness = np.clip(roughness + (1.0 - cavity_s) * 0.22, 0.18, 0.96)

    # =========================================================================
    # 6. SAVE 4K ALBEDO, 4K NORMAL, 2K ORM & 2K AO
    # =========================================================================
    print("[ar234-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "ar234_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "ar234_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k.save(out / "ar234_camo_orm.png", optimize=True)

    ao_2k = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k.save(out / "ar234_camo_ao.png", optimize=True)

    w_ok = is_wing & valid
    n_ok = is_nacelle & valid
    print(
        f"  [stats] wing mean rough: {roughness[w_ok].mean():.3f} (metal {metallic[w_ok].mean():.2f}), "
        f"nacelle aft heat max: {heat_band.max():.2f}, soot max: {soot_total.max():.2f}"
    )
    for fn in ("ar234_paint_albedo.png", "ar234_camo_normal.png", "ar234_camo_orm.png", "ar234_camo_ao.png"):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_ar234_b2_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
