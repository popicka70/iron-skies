"""4K photoreal PBR surface & paint synthesizer for the Focke-Wulf Fw 190 A-8.

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`fw190_camo_ao.png`) baked by `build_fw190.py` and writes:

    <texture_dir>/fw190_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/fw190_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/fw190_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/fw190_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity:
    Focke-Wulf Fw 190 A-8, White 4, III./JG 2 "Richthofen", Normandy, June 1944
    (representative W.Nr. 170393; generic Balkenkreuz, III. Gruppe vertical bar,
    no tail swastika per repo rule).
    Mid-1944 Luftwaffe day-fighter finish: RLM 74 Graugrün / RLM 75 Grauviolett
    splinter upper camouflage, RLM 76 Lichtblau sides and undersides with
    multi-density sprayed RLM 74/75 fuselage & fin mottle, RLM 70 Schwarzgrün
    spinner with 1/3 white spiral, authentic 1944 stencils (C3 fuel triangles,
    MW 50 hatch, Nicht betreten wing-root walkways), BMW 801 exhaust & oil plumes,
    MG 131 & MG 151/20 cordite streaks, flush-rivet micro-relief, panel seams,
    cowl clasps, and stressed-skin oil-canning.

Usage:
    python3 tools/blender/build_fw190_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated 1944 Luftwaffe RLM colours (sRGB 0..1, daylight-calibrated)
# ---------------------------------------------------------------------------

COL_RLM74 = np.array([58, 66, 61], dtype=np.float32) / 255.0        # RLM 74 Graugrün
COL_RLM75 = np.array([98, 99, 104], dtype=np.float32) / 255.0       # RLM 75 Grauviolett (neutral grey-violet, avoids navy shadow)
COL_RLM76 = np.array([156, 170, 179], dtype=np.float32) / 255.0     # RLM 76 Lichtblau
COL_RLM70 = np.array([30, 36, 30], dtype=np.float32) / 255.0        # RLM 70 Schwarzgrün (spinner)
COL_RLM02 = np.array([104, 106, 86], dtype=np.float32) / 255.0      # RLM 02 Grau primer / wells
COL_RLM04 = np.array([196, 152, 36], dtype=np.float32) / 255.0      # RLM 04 Gelb (C3 fuel triangles)
COL_LW_WHITE = np.array([204, 202, 194], dtype=np.float32) / 255.0  # Aged matte off-white insignia
COL_LW_BLACK = np.array([26, 27, 28], dtype=np.float32) / 255.0     # Matte Luftwaffe black
COL_LW_RED = np.array([138, 42, 36], dtype=np.float32) / 255.0      # Stencil red (MW 50 / jacking)
COL_ALUMINIUM = np.array([152, 158, 162], dtype=np.float32) / 255.0 # Oxidized duralumin
COL_CHALK = np.array([152, 150, 144], dtype=np.float32) / 255.0     # Sun-chalked matte veil
COL_SOOT_DARK = np.array([24, 22, 20], dtype=np.float32) / 255.0    # Charcoal BMW 801 exhaust soot
COL_SOOT_BROWN = np.array([48, 38, 29], dtype=np.float32) / 255.0   # Warm burnt exhaust halo
COL_OIL = np.array([22, 19, 15], dtype=np.float32) / 255.0          # Dark BMW 801 radial oil
COL_FUEL_STAIN = np.array([38, 34, 26], dtype=np.float32) / 255.0   # C3 avgas stain
COL_DIRT = np.array([88, 80, 64], dtype=np.float32) / 255.0         # Normandy airfield dust
COL_WHEEL_WELL = np.array([62, 66, 54], dtype=np.float32) / 255.0   # Shaded RLM 02 wheel bay rim


# ---------------------------------------------------------------------------
# Fast deterministic 3D smooth value noise (NumPy, no SciPy needed)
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
# Pure-vector Luftwaffe tactical numeral & Werknummer glyphs
# ---------------------------------------------------------------------------


def draw_lw_glyph(
    draw: ImageDraw.ImageDraw, ch: str, x0: float, y0: float, w: float, h: float, stroke: float, fill: int = 255
) -> None:
    """Draw a sharp-cornered 1944 Luftwaffe tactical digit inside [x0, x0+w] x [y0, y0+h]."""
    s = stroke
    x1 = x0 + w
    y1 = y0 + h
    ym = 0.5 * (y0 + y1)

    def rect(ax, ay, bx, by):
        draw.rectangle([ax, ay, bx, by], fill=fill)

    def poly(pts):
        draw.polygon(pts, fill=fill)

    if ch == "4":
        # Angular Luftwaffe tactical "4" with clean diagonal stem and crossbar
        bar_y = y0 + h * 0.62
        stem_x = x1 - w * 0.34
        rect(stem_x, y0, stem_x + s, y1)
        rect(x0, bar_y, x1, bar_y + s)
        poly([
            (stem_x, y0), (stem_x + s, y0),
            (x0 + s * 0.9, bar_y + s * 0.5), (x0, bar_y + s * 0.5),
        ])
    elif ch == "1":
        xm = 0.5 * (x0 + x1)
        rect(xm - s * 0.5, y0, xm + s * 0.5, y1)
        poly([(xm - s * 0.5, y0), (xm + s * 0.2, y0), (x0, y0 + h * 0.24), (x0, y0 + h * 0.36)])
        rect(x0 + w * 0.15, y1 - s, x1 - w * 0.15, y1)
    elif ch == "7":
        rect(x0, y0, x1, y0 + s)
        poly([(x1 - s, y0), (x1, y0 + s * 0.4), (x0 + w * 0.36, y1), (x0 + w * 0.36 - s, y1)])
    elif ch == "0":
        c = s * 0.65
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, y1 - s], fill=0)
    elif ch == "3":
        c = s * 0.6
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.4), (x1 - c * 0.5, ym),
            (x1, ym + c * 0.4), (x1, y1 - c), (x1 - c, y1), (x0, y1),
            (x0, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.45),
            (x0 + w * 0.28, ym + s * 0.45), (x0 + w * 0.28, ym - s * 0.45),
            (x1 - s, ym - s * 0.45), (x1 - s, y0 + s), (x0, y0 + s),
        ])
    elif ch == "9":
        c = s * 0.6
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c), (x1 - c, y1),
            (x0, y1), (x0, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.4),
            (x0 + c, ym + s * 0.4), (x0, ym + s * 0.4 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.4], fill=0)


def rasterize_lw_string(
    text: str,
    y_centers_m: list[float],
    z_center_m: float,
    height_m: float,
    width_m: float,
    stroke_m: float,
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 260,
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

    img = img.filter(ImageFilter.GaussianBlur(0.80))
    return np.asarray(img, dtype=np.float32) / 255.0


# ---------------------------------------------------------------------------
# Soft-edged 2D projection maps (RLM 74/75 upper splinter + fuselage mottle)
# ---------------------------------------------------------------------------


def build_splinter_plan_mask(u_range=(-5.5, 5.5), v_range=(-5.4, 4.2), ppm=160) -> np.ndarray:
    """RLM 74 Graugrün angular splinter segments over RLM 75 Grauviolett in top plan view."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)

    def poly_m(pts):
        px = [((x - u0) * ppm, (v1 - y) * ppm) for x, y in pts]
        draw.polygon(px, fill=255)

    # Authentic mid-1944 Focke-Wulf factory splinter scheme on wings, fuselage deck, and tailplane
    poly_m([(0.40, 2.25), (2.55, 2.00), (2.25, 0.05), (0.48, 0.35)])
    poly_m([(3.05, 1.85), (5.30, 1.65), (5.30, 0.15), (3.40, 0.25)])
    poly_m([(-0.40, 2.25), (-2.55, 1.98), (-2.20, 0.00), (-0.48, 0.32)])
    poly_m([(-3.10, 1.82), (-5.30, 1.60), (-5.30, 0.20), (-3.45, 0.30)])
    # Nose upper cowling & spine
    poly_m([(-0.58, 3.45), (0.58, 3.45), (0.55, 1.85), (0.14, 1.50), (-0.14, 1.50), (-0.55, 1.85)])
    poly_m([(-0.35, -0.85), (0.35, -0.85), (0.30, -2.55), (-0.30, -2.55)])
    # Tailplane authentic asymmetric factory RLM 74/75 splinter (starboard RLM 75 inboard / RLM 74 outboard
    # avoids doubling vertical-fin shadow on dark RLM 74 in starboard tail views, Spec 0153 EXT-03)
    poly_m([(-0.10, -3.45), (-1.18, -3.62), (-1.04, -4.55), (-0.10, -4.55)])
    poly_m([(0.92, -3.45), (1.92, -3.55), (1.92, -4.55), (1.06, -4.55)])

    img = img.filter(ImageFilter.GaussianBlur(0.028 * ppm))
    return np.asarray(img, dtype=np.float32) / 255.0


def build_side_camo_masks(side: int, u_range=(-5.4, 4.2), v_range=(-1.0, 1.8), ppm=180) -> tuple[np.ndarray, np.ndarray]:
    """Return (rlm75_upper_mask, rlm74_upper_mask) on fuselage & fin side elevation."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))

    img75 = Image.new("L", (W, H), 0)
    d75 = ImageDraw.Draw(img75)
    img74 = Image.new("L", (W, H), 0)
    d74 = ImageDraw.Draw(img74)

    def poly(draw, pts):
        px = [((y - u0) * ppm, (v1 - z) * ppm) for y, z in pts]
        draw.polygon(px, fill=255)

    # Soft-wavy high-demarcation upper camouflage spine over RLM 76 sides
    if side > 0:
        poly(d75, [(3.5, 0.24), (2.2, 0.36), (0.9, 0.42), (-0.8, 0.48), (-2.4, 0.50), (-3.8, 0.56), (-5.2, 0.62), (-5.2, 1.8), (3.5, 1.8)])
        poly(d74, [(3.5, 0.26), (1.8, 0.38), (1.3, 1.8), (3.5, 1.8)])
        poly(d74, [(0.2, 0.44), (-1.5, 0.48), (-2.4, 1.8), (-0.1, 1.8)])
        poly(d74, [(-3.6, 0.54), (-5.2, 0.62), (-5.2, 1.8), (-4.0, 1.8)])
    else:
        poly(d75, [(3.5, 0.24), (2.3, 0.34), (1.0, 0.42), (-0.7, 0.46), (-2.3, 0.52), (-3.7, 0.55), (-5.2, 0.60), (-5.2, 1.8), (3.5, 1.8)])
        poly(d74, [(3.5, 0.26), (1.9, 0.36), (1.4, 1.8), (3.5, 1.8)])
        poly(d74, [(0.4, 0.44), (-1.3, 0.48), (-2.2, 1.8), (0.0, 1.8)])
        poly(d74, [(-3.5, 0.54), (-5.2, 0.60), (-5.2, 1.8), (-3.9, 1.8)])

    img75 = img75.filter(ImageFilter.GaussianBlur(0.055 * ppm))
    img74 = img74.filter(ImageFilter.GaussianBlur(0.050 * ppm))
    return (
        np.asarray(img75, dtype=np.float32) / 255.0,
        np.asarray(img74, dtype=np.float32) / 255.0,
    )


def build_side_mottle_masks(
    side: int, u_range=(-5.4, 4.2), v_range=(-1.0, 1.8), ppm=220
) -> tuple[np.ndarray, np.ndarray]:
    """Synthesize genuine soft-feathered Luftwaffe spraygun airbrush mottle clouds (zero grid pixels!)."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    rng = np.random.default_rng(19044 if side > 0 else 19088)

    def _spray_layer(n_clouds: int, r_range: tuple[float, float], blur_m: float, alpha_hi: int) -> np.ndarray:
        img = Image.new("L", (W, H), 0)
        d = ImageDraw.Draw(img)
        for _ in range(n_clouds):
            # Cluster spray dabs organically along fuselage & fin sides (-4.85..+2.95, Z=-0.22..+1.35)
            yc = float(rng.uniform(-4.85, 2.95))
            zc = float(rng.uniform(-0.20, 0.58 if yc > -3.55 else 1.38))
            rx = float(rng.uniform(r_range[0], r_range[1])) * float(rng.uniform(0.75, 1.55))
            rz = float(rng.uniform(r_range[0], r_range[1])) * float(rng.uniform(0.70, 1.35))
            # Soft irregular blotch made of 2-3 overlapping offset ellipses
            for _sub in range(int(rng.integers(2, 4))):
                oy = yc + float(rng.uniform(-rx * 0.45, rx * 0.45))
                oz = zc + float(rng.uniform(-rz * 0.45, rz * 0.45))
                srx = rx * float(rng.uniform(0.55, 1.05))
                srz = rz * float(rng.uniform(0.55, 1.05))
                px0, px1 = (oy - srx - u0) * ppm, (oy + srx - u0) * ppm
                py0, py1 = (v1 - (oz + srz)) * ppm, (v1 - (oz - srz)) * ppm
                val = int(rng.integers(int(alpha_hi * 0.55), alpha_hi))
                d.ellipse([px0, py0, px1, py1], fill=val)
        img = img.filter(ImageFilter.GaussianBlur(blur_m * ppm))
        return np.asarray(img, dtype=np.float32) / 255.0

    # Multi-scale feathered spray clouds: broad soft mist + organic medium blotches
    m75 = np.clip(_spray_layer(160, (0.055, 0.145), 0.052, 225) * 0.72 + _spray_layer(90, (0.035, 0.085), 0.032, 180) * 0.48, 0.0, 1.0)
    m74 = np.clip(_spray_layer(120, (0.045, 0.120), 0.046, 215) * 0.68 + _spray_layer(75, (0.030, 0.075), 0.028, 175) * 0.45, 0.0, 1.0)
    return m75, m74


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
# Fw 190 A-8 trapezoidal wing chord helper (matched to mgg8 wing)
# ---------------------------------------------------------------------------


def wing_le_te(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Analytical fit to mgg8 Fw 190 A-8 wing LE and TE Y (metres)."""
    inboard_sweep = np.where(abs_x < 1.0, 0.39 * (1.0 - np.clip(abs_x, 0.45, 1.0)), 0.0)
    le_y = 2.017 - 0.0988 * np.maximum(0.0, abs_x - 1.0) + inboard_sweep
    te_y = -0.160 + 0.118 * np.maximum(0.0, abs_x - 1.0) - 0.11 * np.maximum(0.0, 1.0 - abs_x)
    # Wingtip rounding past |X| = 4.95 m
    tip_t = np.clip((abs_x - 4.95) / 0.305, 0.0, 0.99)
    tip_pull = 0.25 * tip_t * tip_t
    le_y -= tip_pull
    te_y += tip_pull * 1.4
    return le_y, te_y


# ---------------------------------------------------------------------------
# Main 4K photoreal skin synthesizer
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, texture_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("[fw190-skin] Loading 4K baked geometry buffers...")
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
    # Tags: 0=fuselage, 1=wing/fillet/details, 2=fabric_tail (rudder/elevators),
    #       3=spinner, 4=canopy_frame, 5=flap/aileron, 6=gear_door, 7=fin, 8=tailplane
    del pos, nrm, tag_raw, nlen

    raw_ao_path = cache / "ao_raw.png"
    ao_path = out / "fw190_camo_ao.png"
    src_ao = raw_ao_path if raw_ao_path.exists() else ao_path
    if src_ao.exists():
        ao_2k = np.asarray(Image.open(src_ao).convert("L"), dtype=np.float32) / 255.0
        ao_4k = np.asarray(
            Image.fromarray((ao_2k * 255.0).astype(np.uint8)).resize((W, H), Image.Resampling.BILINEAR),
            dtype=np.float32,
        ) / 255.0
    else:
        ao_4k = np.ones((H, W), dtype=np.float32)

    print("[fw190-skin] Generating multi-scale 3D noise & airbrush mottle fields...")
    n_broad = value_noise_3d(X, Y, Z, 1.40, 1101)
    n_mid = value_noise_3d(X, Y, Z, 5.4, 1202)
    n_fine = value_noise_3d(X, Y, Z, 28.0, 1303)
    n_micro = value_noise_3d(X, Y, Z, 118.0, 1404)
    n_ultra = value_noise_3d(X, Y, Z, 290.0, 1606)
    n_stream = value_noise_3d(X * 6.8, Y * 0.55, Z * 6.8, 2.1, 1707)
    n_stream_fine = value_noise_3d(X * 14.5, Y * 1.15, Z * 14.5, 2.3, 1808)

    # Organic Luftwaffe spraygun mottle fields (soft multi-scale feathered spray clouds, Spec 0153 EXT-09)
    m_75_a = value_noise_3d(X * 1.1, Y * 1.9, Z * 2.5, 1.45, 2001)
    m_75_b = value_noise_3d(X * 1.3, Y * 3.4, Z * 4.0, 2.35, 2002)
    m_74_a = value_noise_3d(X * 1.2, Y * 2.2, Z * 2.8, 1.60, 2003)
    m_74_b = value_noise_3d(X * 1.4, Y * 3.8, Z * 4.4, 2.65, 2004)
    m_cluster = value_noise_3d(X, Y * 0.60, Z * 1.0, 0.95, 2005)
    m_mist = value_noise_3d(X * 2.2, Y * 6.5, Z * 6.5, 3.2, 2006)

    # =========================================================================
    # 1. CAMOUFLAGE BASE (RLM 74/75 upper splinter over RLM 76 sides/undersides)
    # =========================================================================
    print("[fw190-skin] Painting RLM 74/75/76 camouflage, sprayed mottle & III./JG 2 markings...")
    plan_u, plan_v = (-5.5, 5.5), (-5.4, 4.2)
    side_u, side_v = (-5.4, 4.2), (-1.0, 1.8)
    splinter_plan = build_splinter_plan_mask(plan_u, plan_v)
    s75_stbd, s74_stbd = build_side_camo_masks(+1, side_u, side_v)
    s75_port, s74_port = build_side_camo_masks(-1, side_u, side_v)

    p_74_plan = sample_2d(splinter_plan, X, Y, plan_u, plan_v)
    side_75 = np.where(X >= 0.0, sample_2d(s75_stbd, Y, Z, side_u, side_v), sample_2d(s75_port, Y, Z, side_u, side_v))
    side_74 = np.where(X >= 0.0, sample_2d(s74_stbd, Y, Z, side_u, side_v), sample_2d(s74_port, Y, Z, side_u, side_v))

    is_fuse_or_fin = (tag == 0) | (tag == 7) | ((tag == 2) & (absX < 0.14))
    is_wing_or_tail = (tag == 1) | (tag == 5) | (tag == 8) | ((tag == 2) & (absX >= 0.14))

    # Start from RLM 76 Lichtblau everywhere
    albedo = np.broadcast_to(COL_RLM76, (H, W, 3)).copy()

    # Soft-feathered 2D airbrush spraygun mottle (replaces blocky 3D grid lattice noise, EXT-09)
    mot75_stbd, mot74_stbd = build_side_mottle_masks(+1, side_u, side_v)
    mot75_port, mot74_port = build_side_mottle_masks(-1, side_u, side_v)
    mottle_field_75 = np.where(X >= 0.0, sample_2d(mot75_stbd, Y, Z, side_u, side_v), sample_2d(mot75_port, Y, Z, side_u, side_v))
    mottle_field_74 = np.where(X >= 0.0, sample_2d(mot74_stbd, Y, Z, side_u, side_v), sample_2d(mot74_port, Y, Z, side_u, side_v))
    del mot75_stbd, mot74_stbd, mot75_port, mot74_port

    # Fuselage & fin sprayed mottle on RLM 76 sides (zero pale rectangular box behind 170393!)
    fuse_mottle_env = np.where(
        is_fuse_or_fin & (np.abs(Nx) > 0.25) & (Y < 3.12),
        smoothstep(-0.32, 0.16, Z) * (1.0 - smoothstep(0.45, 0.72, Z) * 0.28),
        0.0,
    )
    # Naturally slightly airier mottle density on upper fin so Werknummer 170393 reads cleanly without any backing box
    fin_scale = np.where((tag == 7) | ((tag == 2) & (absX < 0.14)), 0.72, 1.0)
    m75_w = fuse_mottle_env * fin_scale * mottle_field_75 * 0.74
    m74_w = fuse_mottle_env * fin_scale * mottle_field_74 * 0.58
    albedo = albedo * (1.0 - m75_w[:, :, None]) + COL_RLM75 * m75_w[:, :, None]
    albedo = albedo * (1.0 - m74_w[:, :, None]) + COL_RLM74 * m74_w[:, :, None]

    # Upper fuselage & fin RLM 75/74 spine + upper wing/tailplane RLM 75/74 splinter
    upper_fuse_w = np.where(
        is_fuse_or_fin,
        np.clip(np.maximum(side_75, smoothstep(0.18, 0.50, Nz)), 0.0, 1.0),
        0.0,
    )
    # Keep lower cowl / belly clean RLM 76
    upper_fuse_w = np.where(is_fuse_or_fin & (Z < -0.10) & (Nz < 0.15), 0.0, upper_fuse_w)
    # Keep vertical fin & rudder sides softly mottled, while horizontal upward-facing tailplane-root fillet
    # (Nz >= 0.30) keeps full upper RLM 74/75 camo (eliminates bright white/blue root stripe in ext_09/ext_10!)
    upper_fuse_w = np.where(
        ((tag == 7) | ((tag == 2) & (absX < 0.14))) & (Nz < 0.30),
        side_75 * 0.52,
        upper_fuse_w,
    )

    # Wrap upper wing & horizontal tailplane camouflage cleanly over the rounded leading edge
    # down to the lower stagnation curvature (eliminates light RLM 76 leading-edge/root glare stripe, EXT-03)
    is_tail_horz = (tag == 8) | ((tag == 2) & (absX >= 0.14))
    upper_wing_w = np.where(
        is_tail_horz,
        np.maximum(smoothstep(-0.62, -0.18, Nz), smoothstep(0.268, 0.292, Z)),
        np.where(is_wing_or_tail, smoothstep(-0.34, -0.02, Nz), 0.0),
    )
    # Gear doors & belly details stay RLM 76
    upper_w = np.where(tag == 6, 0.0, np.maximum(upper_fuse_w, upper_wing_w))

    # Inside upper surfaces, blend RLM 75 base with RLM 74 splinter
    upper_74 = np.where(is_fuse_or_fin & (np.abs(Nx) > 0.45), side_74, p_74_plan)
    upper_col = COL_RLM75 * (1.0 - upper_74[:, :, None]) + COL_RLM74 * upper_74[:, :, None]
    albedo = albedo * (1.0 - upper_w[:, :, None]) + upper_col * upper_w[:, :, None]

    # Canopy frames (tag == 4): RLM 74/75 top, RLM 66/74 dark grey-green exterior bow framing
    canopy_frame_col = COL_RLM74 * 0.85 + COL_RLM75 * 0.15
    albedo = np.where((tag == 4)[:, :, None], canopy_frame_col, albedo)

    # RLM 70 Schwarzgrün Spinner with iconic crisp continuous Luftwaffe white spiral (tag == 3, EXT-08)
    is_spinner = (tag == 3)
    sp_theta = np.arctan2(Z + 0.02, X)
    # Smooth ~1.22 turns from spinner backplate (Y=3.305) to tip (Y=3.845), tapering cleanly near nose tip
    sp_phase = (sp_theta - (3.85 - Y) * 13.8) % math.tau
    sp_dist = np.minimum(sp_phase, math.tau - sp_phase)
    sp_half_w = 0.86 - 0.14 * smoothstep(3.56, 3.84, Y)
    spiral_w = np.where(
        is_spinner & (Y < 3.843),
        1.0 - smoothstep(sp_half_w - 0.065, sp_half_w + 0.065, sp_dist),
        0.0,
    )
    spinner_col = COL_RLM70 * (1.0 - spiral_w[:, :, None]) + COL_LW_WHITE * spiral_w[:, :, None]
    albedo = np.where(is_spinner[:, :, None], spinner_col, albedo)

    # Wing chord helpers
    le_y, te_y = wing_le_te(absX)
    chord = np.maximum(0.15, le_y - te_y)
    c_frac = (le_y - Y) / chord
    is_wing_skin = (tag == 1) & (absX > 0.46) & (Y > -0.45) & (Y < 2.25)

    # =========================================================================
    # 2. NATIONAL INSIGNIA (BALKENKREUZ), WHITE 4, III. GRUPPE BAR, W.NR. & STENCILS
    #    Applied BEFORE sun-chalking, panel toning, exhaust soot, and chipping!
    # =========================================================================
    marking_mask = spiral_w.astype(np.float32)

    def paint_rect(u_c, v_c, hu, hv, u_coord, v_coord, col, mask_cond, soft=0.004):
        nonlocal albedo, marking_mask
        d = np.maximum(np.abs(u_coord - u_c) - hu, np.abs(v_coord - v_c) - hv)
        w = np.where(mask_cond, 1.0 - smoothstep(-soft, soft, d), 0.0)
        albedo = albedo * (1.0 - w[:, :, None]) + col * w[:, :, None]
        marking_mask = np.maximum(marking_mask, w)

    def paint_balkenkreuz(u_c, v_c, size_m, u_coord, v_coord, mask_cond):
        # 1944 Luftwaffe Balkenkreuz: outer white L/cross bars + inner black cross
        arm_len = size_m * 0.50
        white_half_w = size_m * 0.145
        black_half_w = size_m * 0.068
        paint_rect(u_c, v_c, arm_len, white_half_w, u_coord, v_coord, COL_LW_WHITE, mask_cond)
        paint_rect(u_c, v_c, white_half_w, arm_len, u_coord, v_coord, COL_LW_WHITE, mask_cond)
        paint_rect(u_c, v_c, arm_len, black_half_w, u_coord, v_coord, COL_LW_BLACK, mask_cond)
        paint_rect(u_c, v_c, black_half_w, arm_len, u_coord, v_coord, COL_LW_BLACK, mask_cond)

    # Upper & lower wing Balkenkreuze (|X| = 3.75, Y = 1.03, 0.90 m span)
    upper_wing = (tag == 1) & (Nz > 0.35) & (absX > 2.2) & (Y > -0.1) & (Y < 2.1)
    lower_wing = (tag == 1) & (Nz < -0.35) & (absX > 2.2) & (Y > -0.1) & (Y < 2.1)
    for sx in (-1.0, 1.0):
        paint_balkenkreuz(sx * 3.75, 1.03, 0.90, X, Y, upper_wing)
        paint_balkenkreuz(sx * 3.75, 1.03, 0.92, X, Y, lower_wing)

    # Fuselage Balkenkreuz (Y = -2.20, Z = +0.05, 0.90 m)
    fuse_side = (tag == 0) & (np.abs(Nx) > 0.45) & (Y < -0.5) & (Y > -4.3)
    paint_balkenkreuz(-2.20, 0.05, 0.90, Y, Z, fuse_side)

    # III. Gruppe vertical white bar with thin black outline aft of cross (Y = -3.05, Z = +0.06)
    paint_rect(-3.05, 0.06, 0.080, 0.335, Y, Z, COL_LW_BLACK, fuse_side)
    paint_rect(-3.05, 0.06, 0.062, 0.315, Y, Z, COL_LW_WHITE, fuse_side)

    # Tactical "White 4" ahead of cross (Y = -1.06, Z = +0.06, height 0.50 m, black outline)
    n4_blk_port = rasterize_lw_string("4", [-1.06], 0.06, 0.50, 0.31, 0.078, side_u, side_v, ppm=240, mirror_u=True, dilate_px=4)
    n4_wht_port = rasterize_lw_string("4", [-1.06], 0.06, 0.50, 0.31, 0.078, side_u, side_v, ppm=240, mirror_u=True, dilate_px=0)
    n4_blk_stbd = rasterize_lw_string("4", [-1.06], 0.06, 0.50, 0.31, 0.078, side_u, side_v, ppm=240, mirror_u=False, dilate_px=4)
    n4_wht_stbd = rasterize_lw_string("4", [-1.06], 0.06, 0.50, 0.31, 0.078, side_u, side_v, ppm=240, mirror_u=False, dilate_px=0)

    n4_blk = np.where(fuse_side & (X < 0.0), sample_2d(n4_blk_port, Y, Z, side_u, side_v),
                      np.where(fuse_side & (X >= 0.0), sample_2d(n4_blk_stbd, Y, Z, side_u, side_v), 0.0))
    n4_wht = np.where(fuse_side & (X < 0.0), sample_2d(n4_wht_port, Y, Z, side_u, side_v),
                      np.where(fuse_side & (X >= 0.0), sample_2d(n4_wht_stbd, Y, Z, side_u, side_v), 0.0))
    albedo = albedo * (1.0 - n4_blk[:, :, None]) + COL_LW_BLACK * n4_blk[:, :, None]
    albedo = albedo * (1.0 - n4_wht[:, :, None]) + COL_LW_WHITE * n4_wht[:, :, None]
    marking_mask = np.maximum(marking_mask, n4_blk)
    del n4_blk_port, n4_wht_port, n4_blk_stbd, n4_wht_stbd, n4_blk, n4_wht

    # Representative Werknummer "170393" on vertical fin (Y = -4.35..-3.90, Z = +0.90; zero forbidden tail insignia)
    fin_side = (tag == 7) & (np.abs(Nx) > 0.45)
    wn_ys_port = [-3.95, -4.02, -4.09, -4.16, -4.23, -4.30]
    wn_ys_stbd = [-4.30, -4.23, -4.16, -4.09, -4.02, -3.95]
    wn_port_img = rasterize_lw_string("170393", wn_ys_port, 0.90, 0.115, 0.056, 0.015, side_u, side_v, ppm=280, mirror_u=True)
    wn_stbd_img = rasterize_lw_string("170393", wn_ys_stbd, 0.90, 0.115, 0.056, 0.015, side_u, side_v, ppm=280, mirror_u=False)
    wn_w = np.where(fin_side & (X < 0.0), sample_2d(wn_port_img, Y, Z, side_u, side_v),
                    np.where(fin_side & (X >= 0.0), sample_2d(wn_stbd_img, Y, Z, side_u, side_v), 0.0))
    albedo = albedo * (1.0 - 0.92 * wn_w[:, :, None]) + COL_LW_BLACK * (0.92 * wn_w[:, :, None])
    marking_mask = np.maximum(marking_mask, wn_w)
    del wn_port_img, wn_stbd_img, wn_w

    # Authentic 1944 Luftwaffe Stencils:
    # (a) Wing walkway "Nicht betreten" boundary lines (port & starboard inboard wing)
    upper_inboard = (tag == 1) & (Nz > 0.45) & (absX > 0.48) & (absX < 1.65)
    walk_x = np.exp(-((absX - 1.16) / 0.009) ** 2) * smoothstep(0.16, 0.18, c_frac) * (1.0 - smoothstep(0.82, 0.86, c_frac))
    walk_y = np.exp(-((c_frac - 0.17) / 0.0055) ** 2) * smoothstep(0.55, 0.58, absX) * (1.0 - smoothstep(1.15, 1.18, absX))
    walk_w = np.where(upper_inboard, np.clip(walk_x + walk_y, 0.0, 1.0), 0.0)
    albedo = albedo * (1.0 - 0.80 * walk_w[:, :, None]) + COL_LW_BLACK * (0.80 * walk_w[:, :, None])

    # (b) Sharp inverted equilateral yellow C3 100-Oktan fuel triangles on port fuselage (EXT-12)
    #     Placed cleanly clear of the fuselage Balkenkreuz (forward Y=-0.42, Z=0.14; aft Y=-1.48, Z=0.25)
    port_fuse = (tag == 0) & (X < -0.15) & (np.abs(Nx) > 0.45)
    for ty, tz in ((-0.42, 0.14), (-1.48, 0.25)):
        dy_t = np.abs(Y - ty)
        dz_t = tz - Z  # positive downward toward lower vertex
        t_frac = np.clip((0.042 - dz_t) / 0.078, 0.0, 1.0)
        in_border = (dz_t > -0.040) & (dz_t < 0.046) & (dy_t < 0.049 * np.clip((0.046 - dz_t) / 0.086, 0.0, 1.0))
        in_fill = (dz_t > -0.036) & (dz_t < 0.042) & (dy_t < 0.044 * t_frac)
        w_b = np.where(port_fuse & in_border, 0.85, 0.0)
        w_f = np.where(port_fuse & in_fill, 0.92, 0.0)
        albedo = albedo * (1.0 - w_b[:, :, None]) + COL_LW_BLACK * w_b[:, :, None]
        albedo = albedo * (1.0 - w_f[:, :, None]) + COL_RLM04 * w_f[:, :, None]
        marking_mask = np.maximum(marking_mask, w_b)

    # (c) Authentic Luftwaffe Sanitätspack (First Aid) white circle + red cross on port aft fuselage (#5 EXT-09)
    san_r = np.hypot(Y - (-2.76), Z - 0.22)
    san_disc = np.where(port_fuse, 1.0 - smoothstep(0.032, 0.036, san_r), 0.0)
    albedo = albedo * (1.0 - 0.85 * san_disc[:, :, None]) + COL_LW_WHITE * (0.85 * san_disc[:, :, None])
    marking_mask = np.maximum(marking_mask, san_disc)
    paint_rect(-2.76, 0.22, 0.021, 0.007, Y, Z, COL_LW_RED, port_fuse, soft=0.002)
    paint_rect(-2.76, 0.22, 0.007, 0.021, Y, Z, COL_LW_RED, port_fuse, soft=0.002)

    # =========================================================================
    # 3. OPERATIONAL PAINT PATINA: SUN-CHALKING, PANEL TONING & AIRFLOW STREAKS
    # =========================================================================
    print("[fw190-skin] Applying sun-chalking, sheet-aligned panel toning & airflow weathering...")
    fuse_bins = np.searchsorted(
        np.array([-4.15, -3.55, -2.95, -2.35, -1.75, -1.15, -0.55, 0.85, 1.38, 1.95, 2.65, 3.15], dtype=np.float32),
        Y,
    )
    fuse_z_bins = np.searchsorted(np.array([-0.15, 0.15, 0.45], dtype=np.float32), Z)
    wing_x_bins = np.searchsorted(
        np.array([0.85, 1.32, 1.85, 2.40, 3.00, 3.65, 4.30, 4.88], dtype=np.float32), absX
    )
    wing_c_bins = np.searchsorted(np.array([0.24, 0.50, 0.74], dtype=np.float32), c_frac)
    side_sign = np.where(X >= 0.0, 1, 2)

    panel_id = np.where(
        tag == 0,
        fuse_bins * 17 + fuse_z_bins * 5 + side_sign * 3,
        wing_x_bins * 19 + wing_c_bins * 7 + side_sign * 3 + tag.astype(np.int32) * 41,
    )
    panel_hash = ((panel_id * 1103515245 + 12345) & 0x7FFF).astype(np.float32) / 32767.0
    panel_tone = 0.955 + 0.09 * panel_hash

    paint_breakup = (
        0.93
        + 0.090 * n_broad
        + 0.052 * (n_mid - 0.5)
        + 0.030 * (n_fine - 0.5)
        + 0.035 * (n_stream - 0.5)
    )
    albedo *= (panel_tone * paint_breakup)[:, :, None]

    # Sun-chalked upper surfaces vs cleaner undersides
    under_w = np.where(tag == 6, 1.0, 1.0 - upper_w)
    up_exposure = np.clip(Nz, 0.0, 1.0) * (1.0 - under_w * 0.65)
    side_exposure = np.clip(np.abs(Nx), 0.0, 1.0) * 0.40
    chalk_factor = (up_exposure + side_exposure * 0.50) * (0.07 + 0.08 * n_broad + 0.04 * (n_stream - 0.5))
    chalk_factor = np.clip(chalk_factor * (1.0 + 0.38 * marking_mask), 0.0, 0.22)
    albedo = albedo * (1.0 - chalk_factor[:, :, None]) + (COL_CHALK * (0.78 + 0.14 * n_mid[:, :, None])) * chalk_factor[:, :, None]

    # Vertical condensation / rain grime down fuselage sides
    n_rain = value_noise_3d(X * 4.2, Y * 11.5, Z * 1.4, 2.2, 1909)
    rain_streak = np.where(
        (tag == 0) & (np.abs(Nx) > 0.40) & (Z < 0.72) & (Z > -0.45),
        smoothstep(0.57, 0.81, n_rain) * (0.04 + 0.065 * smoothstep(0.55, -0.25, Z)),
        0.0,
    )
    albedo = albedo * (1.0 - rain_streak[:, :, None]) + (COL_DIRT * 0.52) * rain_streak[:, :, None]

    # Belly airfield dust
    under_dust = under_w * np.clip(-Nz, 0.0, 1.0) * (0.04 + 0.055 * n_stream) * (1.0 - smoothstep(0.6, 3.0, absX) * 0.5)
    albedo = albedo * (1.0 - under_dust[:, :, None]) + COL_DIRT * under_dust[:, :, None]

    # =========================================================================
    # 4. 4K PHYSICAL RELIEF: TIGHT PANEL LINES, COWL CLASPS, FLUSH RIVETS,
    #    FABRIC RIB TAPES & OIL-CANNING
    # =========================================================================
    print("[fw190-skin] Synthesizing 4K panel seams, cowl fasteners, flush rivets & oil-canning...")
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

    is_fuse = (tag == 0)
    is_cowl = (is_fuse | (tag == 1)) & (Y > 1.38) & (Y < 3.28)
    is_aft_fuse = is_fuse & (Y < -0.50) & (Y > -4.55)

    # BMW 801 cowling removable panel seams & clean machined nose ring joint (EXT-09)
    add_groove(np.abs(Y - 3.15), is_fuse | (tag == 1), 0.0020, 0.36, 0.20, edge_wear=0.14)
    for cy in (2.65, 1.95, 1.38):
        add_groove(np.abs(Y - cy), is_fuse | (tag == 1), 0.0024, 0.56, 0.34, edge_wear=0.68)
    # Aft fuselage circumferential structural frame seams
    for fy in (0.85, -0.55, -1.15, -1.75, -2.35, -2.95, -3.55, -4.15):
        add_groove(np.abs(Y - fy), is_fuse, 0.0020, 0.34, 0.22, edge_wear=0.30 if fy > 0.0 else 0.14)
    # Cowling horizontal panel splits & MG 131 hood hinge line
    add_groove(np.abs(Z - 0.45), is_cowl & (absX > 0.18), 0.0024, 0.58, 0.36, edge_wear=0.88)
    add_groove(np.abs(Z - 0.15), is_cowl, 0.0024, 0.56, 0.34, edge_wear=0.82)
    add_groove(np.abs(Z + 0.15), is_cowl, 0.0022, 0.52, 0.32, edge_wear=0.72)
    add_groove(absX, is_cowl & (Z > 0.36), 0.0023, 0.52, 0.30, edge_wear=0.78)
    # Aft fuselage longitudinal stringer lap seams
    add_groove(np.abs(Z - 0.24), is_aft_fuse, 0.0019, 0.26, 0.17)
    add_groove(np.abs(Z + 0.18), is_aft_fuse, 0.0019, 0.26, 0.17)
    # Port radio / battery hatch rectangle (Y in [-2.35, -1.75], Z in [-0.14, +0.24])
    radio_edge = np.minimum(
        np.minimum(np.abs(Y + 2.35), np.abs(Y + 1.75)) + np.where((Z > -0.15) & (Z < 0.25), 0.0, 1.0),
        np.minimum(np.abs(Z + 0.14), np.abs(Z - 0.24)) + np.where((Y > -2.36) & (Y < -1.74), 0.0, 1.0),
    )
    add_groove(radio_edge, is_fuse & (X < -0.10), 0.0023, 0.50, 0.32, edge_wear=0.65)
    # Fuel filler hatch ring aft of cockpit (X=0, Y=-1.15, Z>0.50)
    add_groove(np.abs(np.hypot(X, Y + 1.15) - 0.052), is_fuse & (Z > 0.45), 0.0022, 0.52, 0.34, edge_wear=0.85)

    # Cowling toggle clasps & quarter-turn fasteners along cowl panel seams (keep nose ring lip clean)
    theta = np.arctan2(Z + 0.02, X)
    arc_s = theta * 0.54
    arc_mod = np.abs(((arc_s + 0.055) % 0.11) - 0.055)
    fast_d = np.full((H, W), 1.0, dtype=np.float32)
    for cy in (2.65, 1.95, 1.38):
        dy_f = np.minimum(np.abs(Y - (cy - 0.020)), np.abs(Y - (cy + 0.020)))
        fast_d = np.minimum(fast_d, np.hypot(dy_f, arc_mod))
    y_mod = np.abs(((Y + 0.055) % 0.11) - 0.055)
    for cz in (0.45, 0.15, -0.15):
        dz_f = np.minimum(np.abs(Z - (cz - 0.020)), np.abs(Z - (cz + 0.020)))
        fast_d = np.minimum(fast_d, np.hypot(y_mod, dz_f))
    is_cowl_body = is_cowl & (Y < 3.04)
    fast_ring = np.where(is_cowl_body, np.exp(-((fast_d - 0.0065) / 0.0016) ** 2), 0.0)
    fast_ctr = np.where(is_cowl_body, 1.0 - smoothstep(0.0046, 0.0068, fast_d), 0.0)
    fast_halo = np.where(is_cowl_body, 1.0 - smoothstep(0.007, 0.015, fast_d), 0.0)
    height[:] -= fast_ring * 0.40
    height[:] += fast_ctr * 0.11
    cavity[:] *= 1.0 - fast_ring * 0.34
    fastener_metal = np.maximum(fastener_metal, np.clip(fast_ctr * 0.78 + fast_halo * smoothstep(0.54, 0.72, n_micro) * 0.62, 0.0, 1.0))

    # Wing panel lines, MG 151/20 gun-bay doors & wing-root fillet seam
    is_wing = (tag == 1) & (absX > 0.46) & (Y > -0.45) & (Y < 2.25)
    add_groove(np.abs(absX - 0.56), is_wing & (Y > -0.35) & (Y < 2.10), 0.0023, 0.50, 0.32, edge_wear=0.80)
    add_groove(np.abs(c_frac - 0.24) * chord, is_wing & (absX < 5.05), 0.0021, 0.44, 0.26, edge_wear=0.20)
    add_groove(np.abs(c_frac - 0.74) * chord, is_wing & (absX < 4.95), 0.0021, 0.44, 0.26, edge_wear=0.14)
    add_groove(np.abs(c_frac - 0.50) * chord, is_wing & (absX > 1.25) & (absX < 4.40), 0.0019, 0.32, 0.19, edge_wear=0.10)
    for wx in (0.85, 1.32, 1.85, 2.40, 3.00, 3.65, 4.30, 4.88):
        ew = 0.28 if wx in (0.85, 1.32) else (0.16 if wx in (1.85, 2.40) else 0.06)
        add_groove(np.abs(absX - wx), is_wing & (c_frac > 0.06) & (c_frac < 0.94), 0.0019, 0.36, 0.21, edge_wear=ew)
    # Inboard & outboard MG 151/20 gun-bay access panels
    for x0, x1, c0, c1 in (
        (0.56, 0.96, 0.25, 0.68),
        (2.15, 2.60, 0.25, 0.62),
    ):
        in_x = (absX > x0 - 0.01) & (absX < x1 + 0.01)
        in_c = (c_frac > c0 - 0.01) & (c_frac < c1 + 0.01)
        edge_d = np.minimum(
            np.minimum(np.abs(absX - x0), np.abs(absX - x1)) + np.where(in_c, 0.0, 1.0),
            np.minimum(np.abs(c_frac - c0), np.abs(c_frac - c1)) * chord + np.where(in_x, 0.0, 1.0),
        )
        add_groove(edge_d, is_wing, 0.0023, 0.56, 0.34, edge_wear=0.42)

    # Flush paint-over-rivet rows along aft fuselage formers and wing spars/ribs
    riv_arc = np.abs(((arc_s + 0.019) % 0.038) - 0.019)
    riv_fuse_d = np.full((H, W), 1.0, dtype=np.float32)
    for fy in (-0.55, -1.15, -1.75, -2.35, -2.95, -3.55, -4.15):
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Y - (fy - 0.015)), riv_arc))
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Y - (fy + 0.015)), riv_arc))
    riv_y_long = np.abs(((Y + 0.020) % 0.040) - 0.020)
    for rz in (0.44, 0.24, 0.04, -0.18):
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Z - rz), riv_y_long))
    riv_fuse = np.where(is_aft_fuse, 1.0 - smoothstep(0.0022, 0.0039, riv_fuse_d), 0.0)
    height[:] += riv_fuse * 0.14
    cavity[:] *= 1.0 - riv_fuse * 0.07

    riv_y = np.abs(((Y + 0.019) % 0.038) - 0.019)
    riv_x = np.abs(((absX + 0.019) % 0.038) - 0.019)
    riv_wing_d = np.minimum(
        np.hypot(np.abs((c_frac - 0.24) * chord) - 0.014, riv_x),
        np.hypot(np.abs((c_frac - 0.74) * chord) - 0.014, riv_x),
    )
    riv_wing_d = np.minimum(riv_wing_d, np.hypot(np.abs((c_frac - 0.50) * chord) - 0.014, riv_x))
    for wx in (0.85, 1.32, 1.85, 2.40, 3.00, 3.65, 4.30, 4.88):
        riv_wing_d = np.minimum(riv_wing_d, np.hypot(np.abs(absX - (wx + 0.014)), riv_y))
        riv_wing_d = np.minimum(riv_wing_d, np.hypot(np.abs(absX - (wx - 0.014)), riv_y))
    riv_wing = np.where(is_wing & (c_frac > 0.08) & (c_frac < 0.90), 1.0 - smoothstep(0.0020, 0.0036, riv_wing_d), 0.0)
    height[:] += np.where(c_frac < 0.24, -riv_wing * 0.09, riv_wing * 0.12)
    cavity[:] *= 1.0 - riv_wing * 0.07

    # Fabric-covered Rudder & Elevators rib tapes (tag == 2)
    is_fabric = (tag == 2)
    rib_coord = np.where(absX < 0.14, Z, absX)
    rib_phase = (rib_coord % 0.110) / 0.110
    fabric_sag = -0.24 * np.sin(math.pi * rib_phase)
    rib_tape = 0.18 * np.exp(-((np.minimum(rib_phase, 1.0 - rib_phase) / 0.072) ** 2))
    height[:] += np.where(is_fabric, fabric_sag + rib_tape, 0.0)
    cavity[:] *= np.where(is_fabric, 1.0 - 0.08 * np.sin(math.pi * rib_phase), 1.0)
    add_groove(np.abs(Z - 0.90), tag == 7, 0.0021, 0.36, 0.21)
    add_groove(np.abs(Y + 4.10), tag == 8, 0.0021, 0.38, 0.21)

    # Spinner backplate seam & screws (tag == 3)
    add_groove(np.abs(Y - 3.36), is_spinner, 0.0024, 0.52, 0.32, edge_wear=0.60)
    sp_fast = np.where(is_spinner, 1.0 - smoothstep(0.0045, 0.0068, np.hypot(Y - 3.385, arc_mod)), 0.0)
    height[:] -= sp_fast * 0.34
    cavity[:] *= 1.0 - sp_fast * 0.24
    fastener_metal = np.maximum(fastener_metal, sp_fast * 0.55)

    # Stressed-skin oil-canning on metal panels
    is_metal_skin = (tag == 0) | (tag == 1) | (tag == 5) | (tag == 7) | (tag == 8)
    oil_can = (
        np.sin(Y * 9.2 + n_broad * 3.1) * np.sin((absX + Z) * 10.5 + n_mid * 2.4) * 0.065
        + (n_mid - 0.5) * 0.052
        + (n_micro - 0.5) * 0.015
    )
    height[:] += np.where(is_metal_skin, oil_can, (n_micro - 0.5) * 0.026)

    # Tangent-space normal map (OpenGL +Y)
    h_img = Image.fromarray(np.uint8(np.clip((height * 0.28 + 0.5) * 255.0, 0, 255)))
    h_smooth = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.65)), dtype=np.float32) / 255.0
    dy, dx = np.gradient(h_smooth)
    strength = 2.8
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
    print("[fw190-skin] Applying BMW 801 exhaust plumes, cordite, chipping & oil trails...")

    roughness = np.where(
        is_fabric,
        0.72 + 0.07 * n_broad + 0.04 * (n_mid - 0.5),
        0.52
        + 0.10 * up_exposure * (0.55 + 0.45 * n_broad)
        + 0.07 * (n_broad - 0.5)
        + 0.05 * (n_stream - 0.5)
        + 0.05 * (panel_hash - 0.5),
    ).astype(np.float32)
    roughness -= np.where(is_cowl, 0.045, 0.0)
    roughness -= np.where(is_wing & (c_frac < 0.18), 0.035, 0.0)
    # Match upper horizontal tailplane lacquer matte sheen to doped fabric elevators (no specular step at hinge, EXT-03)
    roughness = np.where(
        (tag == 8) & (Nz > -0.15),
        np.maximum(roughness, 0.68 + 0.05 * n_broad + 0.03 * (n_mid - 0.5)),
        roughness,
    )
    roughness += 0.02 * marking_mask * up_exposure
    metallic = np.full((H, W), 0.025, dtype=np.float32)

    # --- A. Subtle realistic lower-fillet BMW 801 exhaust staining (no dark smudge band across upper fillet, EXT-09) ---
    ex_t = np.clip((1.95 - Y) / 2.65, 0.0, 1.0)
    ex_z_center = -0.32 - 0.10 * (ex_t ** 1.1)
    ex_half_h = 0.065 + 0.12 * (ex_t ** 0.85)
    in_ex_y = smoothstep(2.02, 1.72, Y) * (1.0 - smoothstep(-0.10, -0.90, Y))
    on_ex_zone = ((tag == 0) | (tag == 1)) & (absX > 0.34) & (absX < 0.72) & (Y < 2.05) & (Y > -0.95) & (Z < -0.05)
    dz_ex = (Z - ex_z_center) / ex_half_h
    ex_turb = 0.82 + 0.28 * n_stream + 0.14 * (n_fine - 0.5)

    soot_halo = np.where(
        on_ex_zone,
        in_ex_y * np.exp(-0.80 * dz_ex * dz_ex) * (1.0 - 0.48 * ex_t) * ex_turb * 0.34,
        0.0,
    )
    soot_halo = np.clip(soot_halo, 0.0, 0.32)
    soot_dark = np.where(
        on_ex_zone,
        in_ex_y * np.exp(-1.90 * dz_ex * dz_ex) * (1.0 - 0.48 * ex_t) * ex_turb * 0.38,
        0.0,
    )
    soot_dark = np.clip(soot_dark, 0.0, 0.36)

    # Upper MG 131 cowling gun-trough soot wisps (|X|=0.11..0.20, Y=1.80..3.15, Z>0.36)
    mg131_soot = np.where(
        is_cowl & (Z > 0.34) & (Y > 1.35) & (Y < 3.18),
        np.exp(-((absX - 0.13) / 0.055) ** 2) * smoothstep(3.18, 2.90, Y) * (1.0 - smoothstep(2.00, 1.40, Y)) * 0.42 * (0.7 + 0.5 * n_stream_fine),
        0.0,
    )
    soot_dark = np.maximum(soot_dark, mg131_soot)

    albedo = albedo * (1.0 - soot_halo[:, :, None]) + COL_SOOT_BROWN * soot_halo[:, :, None]
    albedo = albedo * (1.0 - soot_dark[:, :, None]) + COL_SOOT_DARK * soot_dark[:, :, None]
    soot_total = np.clip(soot_halo * 0.6 + soot_dark, 0.0, 1.0)
    roughness = np.maximum(roughness, 0.52 + 0.40 * soot_total)

    # --- B. Wing cannon cordite streaks (inboard |X|=0.93, outboard |X|=2.34) ---
    cordite = np.zeros((H, W), dtype=np.float32)
    for gx, reach, strength_g in ((0.93, 0.68, 0.32), (2.34, 0.62, 0.28)):
        d_aft = le_y - Y
        in_trail = smoothstep(0.0, 0.04, d_aft) * (1.0 - smoothstep(reach * 0.32, reach, d_aft))
        w_lat = np.exp(-((absX - gx) / (0.042 + 0.055 * np.clip(d_aft / reach, 0.0, 1.0))) ** 2)
        cordite = np.maximum(cordite, np.where(is_wing, in_trail * w_lat * strength_g * (0.65 + 0.55 * n_stream_fine), 0.0))
    albedo = albedo * (1.0 - cordite[:, :, None]) + COL_SOOT_DARK * cordite[:, :, None]
    roughness = np.maximum(roughness, 0.52 + 0.36 * cordite)

    # --- C. Wing-root boot dirt & two-stage duralumin chipping (organic fade, no hard box) ---
    port_root = (tag == 1) & (Nz > 0.30) & (X < -0.45) & (X > -1.20) & (Y > -0.25) & (Y < 1.35)
    stbd_root = (tag == 1) & (Nz > 0.30) & (X > 0.45) & (X < 1.15) & (Y > -0.20) & (Y < 1.15)
    root_falloff = (1.0 - smoothstep(0.54, 1.12, absX)) * smoothstep(-0.22, 0.20, Y) * (1.0 - smoothstep(0.60, 1.25, Y))
    fillet_hug = np.exp(-((absX - 0.62) / 0.16) ** 2) * smoothstep(-0.24, 0.15, Y) * (1.0 - smoothstep(0.65, 1.25, Y))
    dirt_w = np.where(
        port_root,
        np.clip((root_falloff * 0.16 + fillet_hug * 0.12) * (0.45 + 0.55 * n_mid + 0.20 * n_stream), 0.0, 0.24),
        np.where(stbd_root, root_falloff * 0.09 * (0.5 + 0.5 * n_mid), 0.0),
    )
    albedo = albedo * (1.0 - dirt_w[:, :, None]) + COL_DIRT * dirt_w[:, :, None]
    roughness = np.clip(roughness + 0.14 * dirt_w, 0.16, 0.96)

    chip_grain = 0.35 * n_fine + 0.42 * n_micro + 0.23 * n_ultra
    chip_cluster = smoothstep(0.42, 0.74, n_mid * 0.70 + n_broad * 0.30)
    root_bias = np.clip(fillet_hug * 0.80 + root_falloff * 0.34, 0.0, 1.0)
    # Subtle walkway root scuffing only (eliminates noisy white flecks on port wing-root fillet, EXT-09)
    chip_root = np.where(
        port_root & (Y > -0.10) & (Y < 0.65),
        smoothstep(0.72, 0.82, chip_grain + 0.04 * root_bias) * root_bias * (0.35 + 0.45 * chip_cluster) * 0.45,
        np.where(stbd_root & (Y > -0.10) & (Y < 0.55), smoothstep(0.75, 0.84, chip_grain) * root_bias * 0.25, 0.0),
    )
    chip_panel = np.where(
        (wear_edge_prox > 0.05) & (Y < 3.04),
        smoothstep(0.64, 0.76, chip_grain + 0.05 * wear_edge_prox) * wear_edge_prox * chip_cluster * 0.66,
        0.0,
    )
    chip_cowl = fastener_metal * smoothstep(0.48, 0.70, 0.5 * n_fine + 0.5 * n_micro) * (0.45 + 0.55 * chip_cluster)
    inboard_wash = 1.0 - 0.45 * smoothstep(1.5, 4.4, absX)
    chip_le = np.where(
        is_wing & (c_frac < 0.036) & (absX > 0.56) & (absX < 5.05),
        smoothstep(0.64, 0.75, chip_grain) * (1.0 - c_frac / 0.036) * inboard_wash * (0.5 + 0.5 * chip_cluster) * 0.62,
        0.0,
    )

    chips_raw = np.maximum.reduce([chip_root, chip_panel, chip_cowl, chip_le])
    primer_halo = np.clip(smoothstep(0.24, 0.52, chips_raw) * (1.0 - smoothstep(0.46, 0.70, chips_raw)), 0.0, 0.55)
    chips_metal = np.clip(smoothstep(0.42, 0.70, chips_raw), 0.0, 1.0)

    albedo = albedo * (1.0 - primer_halo[:, :, None]) + COL_RLM02 * primer_halo[:, :, None]
    albedo = albedo * (1.0 - chips_metal[:, :, None]) + COL_ALUMINIUM * chips_metal[:, :, None]
    metallic = np.clip(metallic + 0.85 * chips_metal, 0.0, 0.92)
    roughness = roughness * (1.0 - chips_metal) + 0.28 * chips_metal

    # --- D. BMW 801 belly oil seepage & wheel-well hydraulic trails ---
    is_belly = ((tag == 0) | (tag == 1)) & (Nz < -0.10) & (absX < 0.48) & (Y > -2.5) & (Y < 3.15) & (Z < -0.10)
    oil_streaks_fine = smoothstep(0.54, 0.76, n_stream * 0.60 + n_stream_fine * 0.40)
    belly_env = smoothstep(-2.4, 0.2, Y) * (1.0 - smoothstep(2.85, 3.15, Y)) * (1.0 - smoothstep(0.12, 0.44, absX))
    cowl_drip = np.zeros((H, W), dtype=np.float32)
    for dy0 in (2.65, 1.95, 1.38):
        cowl_drip = np.maximum(
            cowl_drip,
            smoothstep(dy0 + 0.03, dy0 - 0.02, Y) * (1.0 - smoothstep(dy0 - 0.25, dy0 - 0.95, Y)),
        )
    oil_belly = np.where(is_belly, np.clip((belly_env * 0.54 + cowl_drip * 0.44) * oil_streaks_fine, 0.0, 0.70), 0.0)

    # Subtle hydraulic trace behind wheel bay (keep gear doors clean RLM 76, EXT-01)
    is_ww_trail = (tag == 1) & (Nz < -0.35) & (absX > 0.70) & (absX < 1.50) & (Y > 0.25) & (Y < 1.15)
    oil_ww = np.where(
        is_ww_trail,
        smoothstep(0.62, 0.82, n_stream_fine) * smoothstep(0.30, 0.90, Y) * (1.0 - smoothstep(1.00, 1.15, Y)) * 0.14,
        0.0,
    )
    is_gun_under = (tag == 1) & (Nz < -0.35) & (absX > 0.75) & (absX < 2.55) & (Y > 0.20) & (Y < 1.35)
    gun_under_w = np.zeros((H, W), dtype=np.float32)
    for gx in (0.93, 2.34):
        w_lat = np.exp(-((absX - gx) / 0.065) ** 2)
        gun_under_w = np.maximum(gun_under_w, w_lat * smoothstep(0.25, 0.95, Y) * (1.0 - smoothstep(1.12, 1.32, Y)))
    oil_gun = np.where(is_gun_under, gun_under_w * (0.4 + 0.6 * n_stream_fine) * 0.20, 0.0)

    oil_w = np.clip(np.maximum.reduce([oil_belly, oil_ww, oil_gun]), 0.0, 0.62)
    albedo = albedo * (1.0 - oil_w[:, :, None]) + COL_OIL * oil_w[:, :, None]
    roughness = roughness * (1.0 - oil_w) + 0.21 * oil_w

    # Fuel filler spill behind cockpit (X=0, Y=-1.15, Z>0.48)
    is_fuel_spill = is_fuse & (Z > 0.48) & (absX < 0.20) & (Y > -1.70) & (Y < -1.10)
    fuel_w = np.where(
        is_fuel_spill,
        np.exp(-((X / (0.045 + 0.06 * np.clip((-1.15 - Y) / 0.50, 0.0, 1.0))) ** 2))
        * smoothstep(-1.10, -1.18, Y)
        * (1.0 - smoothstep(-1.52, -1.68, Y))
        * (0.45 + 0.55 * n_stream_fine)
        * 0.38,
        0.0,
    )
    albedo = albedo * (1.0 - fuel_w[:, :, None]) + COL_FUEL_STAIN * fuel_w[:, :, None]
    roughness = roughness * (1.0 - fuel_w) + 0.34 * fuel_w

    # --- E. Panel-line & AO crevice darkening ---
    cav_img = Image.fromarray(np.uint8(np.clip(cavity * 255.0, 0, 255)))
    cavity_s = np.asarray(cav_img.filter(ImageFilter.GaussianBlur(0.60)), dtype=np.float32) / 255.0
    del cav_img, cavity

    # Keep outer nose-ring cowling joint, wing-root fillets & tailplane clean in AO (EXT-03 / EXT-09)
    is_outer_nose_seam = ((tag == 0) | (tag == 1)) & (Y > 3.06) & (Y < 3.24) & (np.hypot(X, Z + 0.02) > 0.44)
    is_wing_fillet_top = (tag == 1) & (absX > 0.42) & (absX < 0.90) & (Y > -0.25) & (Y < 2.15) & (Nz > 0.15)
    is_tail_surf = (tag == 8) | ((tag == 2) & (absX >= 0.14))
    ao_clean = np.where(is_outer_nose_seam, np.maximum(ao_4k, 0.90), ao_4k)
    ao_clean = np.where(is_wing_fillet_top, np.maximum(ao_clean, 0.84), ao_clean)
    ao_clean = np.where(is_tail_surf & (Nz > 0.35), np.maximum(ao_clean, 0.84), ao_clean)
    # Darken recessed horizontal elevator hinge cove faces so vertical hinge lips never glare white (EXT-03)
    is_elev_hinge_wall = is_tail_surf & (Y > -4.16) & (Y < -4.08) & (np.abs(Nz) < 0.45)
    ao_lifted = 0.22 + 0.78 * np.clip(ao_clean, 0.0, 1.0)
    combined_ao = np.clip(ao_lifted * cavity_s, 0.0, 1.0)
    albedo *= (0.78 + 0.22 * cavity_s)[:, :, None]
    albedo *= (0.86 + 0.14 * ao_lifted)[:, :, None]
    albedo = np.where(is_elev_hinge_wall[:, :, None], albedo * 0.42, albedo)
    roughness = np.clip(roughness + (1.0 - cavity_s) * 0.20, 0.15, 0.96)

    # =========================================================================
    # 6. SAVE 4K ALBEDO, 4K NORMAL, 2K ORM & 2K AO
    # =========================================================================
    print("[fw190-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "fw190_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "fw190_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "fw190_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "fw190_camo_ao.png", optimize=True)

    print(
        f"  [stats] upper-wing mean roughness: {roughness[upper_wing].mean():.3f}, "
        f"under-wing mean roughness: {roughness[lower_wing].mean():.3f}, "
        f"soot max: {soot_total.max():.2f}, chips >0.5 px: {int((chips_metal > 0.5).sum())}, "
        f"oil >0.2 px: {int((oil_w > 0.2).sum())}"
    )
    for fn in ("fw190_paint_albedo.png", "fw190_camo_normal.png", "fw190_camo_orm.png", "fw190_camo_ao.png"):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_fw190_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
