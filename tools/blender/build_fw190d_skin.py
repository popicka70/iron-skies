"""4K photoreal PBR surface & paint synthesizer for the Focke-Wulf Fw 190 D-9 ("Dora").

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`fw190d_camo_ao.png`) baked by `build_fw190d.py` and writes:

    <texture_dir>/fw190d_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/fw190d_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/fw190d_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/fw190d_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity:
    Focke-Wulf Fw 190 D-9, "Red 1" (Rote 1), W.Nr. 600424,
    JV 44 Platzschutzstaffel ("Papageienstaffel"), Ainring / München-Riem, May 1945
    (generic Balkenkreuz, red-white-red RV band, red/white underside stripes;
    strictly no tail swastika / Hakenkreuz).
    Late-war Luftwaffe finish: RLM 81 Braunviolett / RLM 82 Hellgrün upper
    camouflage over RLM 76 Lichtblau sides & enlarged fin with organic sprayed
    81/82 mottle, RLM 23 Rot undersides with white "Papagei" identification
    stripes, RLM 70 Schwarzgrün spinner with 1/3 white spiral, Jumo 213A annular
    radiator & cowling fastener relief, 6+6 side exhaust plumes, MG 131 &
    wing-root MG 151/20 cordite streaks, flush rivets, panel seams, and
    stressed-skin oil-canning.

Usage:
    python3 tools/blender/build_fw190d_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated late-1944 / 1945 Luftwaffe RLM colours (sRGB 0..1)
# ---------------------------------------------------------------------------

COL_RLM81 = np.array([82, 66, 52], dtype=np.float32) / 255.0        # RLM 81 Braunviolett
COL_RLM82 = np.array([72, 90, 58], dtype=np.float32) / 255.0        # RLM 82 Hellgrün
COL_RLM76 = np.array([156, 170, 179], dtype=np.float32) / 255.0     # RLM 76 Lichtblau
COL_RLM70 = np.array([30, 36, 30], dtype=np.float32) / 255.0        # RLM 70 Schwarzgrün (spinner)
COL_RLM02 = np.array([104, 106, 86], dtype=np.float32) / 255.0      # RLM 02 Grau primer / wells
COL_RLM04 = np.array([196, 152, 36], dtype=np.float32) / 255.0      # RLM 04 Gelb (C3 fuel triangles)
COL_RLM23 = np.array([148, 34, 30], dtype=np.float32) / 255.0       # RLM 23 Rot (JV 44 red / RV band)
COL_LW_WHITE = np.array([208, 206, 198], dtype=np.float32) / 255.0  # Matte off-white insignia & stripes
COL_LW_BLACK = np.array([24, 25, 26], dtype=np.float32) / 255.0     # Matte Luftwaffe black
COL_ALUMINIUM = np.array([152, 158, 162], dtype=np.float32) / 255.0 # Oxidized duralumin
COL_CHALK = np.array([152, 150, 144], dtype=np.float32) / 255.0     # Sun-chalked matte veil
COL_SOOT_DARK = np.array([24, 22, 20], dtype=np.float32) / 255.0    # Charcoal Jumo 213A exhaust soot
COL_SOOT_BROWN = np.array([48, 38, 29], dtype=np.float32) / 255.0   # Warm burnt exhaust halo
COL_OIL = np.array([22, 19, 15], dtype=np.float32) / 255.0          # Dark Jumo oil/coolant seepage
COL_FUEL_STAIN = np.array([38, 34, 26], dtype=np.float32) / 255.0   # C3 avgas stain
COL_DIRT = np.array([88, 80, 64], dtype=np.float32) / 255.0         # Airfield dust
COL_WHEEL_WELL = np.array([62, 66, 54], dtype=np.float32) / 255.0   # Shaded RLM 02 wheel bay rim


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


# ---------------------------------------------------------------------------
# Pure-vector Luftwaffe tactical numeral & Werknummer glyphs
# ---------------------------------------------------------------------------


def draw_lw_glyph(
    draw: ImageDraw.ImageDraw, ch: str, x0: float, y0: float, w: float, h: float, stroke: float, fill: int = 255
) -> None:
    """Draw a sharp-cornered 1945 Luftwaffe tactical digit inside [x0, x0+w] x [y0, y0+h]."""
    s = stroke
    x1 = x0 + w
    y1 = y0 + h
    ym = 0.5 * (y0 + y1)

    def rect(ax, ay, bx, by):
        draw.rectangle([ax, ay, bx, by], fill=fill)

    def poly(pts):
        draw.polygon(pts, fill=fill)

    if ch == "1":
        xm = 0.5 * (x0 + x1)
        rect(xm - s * 0.5, y0, xm + s * 0.5, y1)
        poly([(xm - s * 0.5, y0), (xm + s * 0.2, y0), (x0, y0 + h * 0.24), (x0, y0 + h * 0.36)])
        rect(x0 + w * 0.14, y1 - s, x1 - w * 0.14, y1)
    elif ch == "2":
        c = s * 0.6
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.2),
            (x0 + s, y1 - s), (x1, y1 - s), (x1, y1), (x0, y1), (x0, y1 - s * 1.1),
            (x1 - s, ym - c * 0.5), (x1 - s, y0 + s), (x0 + s, y0 + s), (x0 + s, y0 + h * 0.24),
            (x0, y0 + h * 0.24), (x0, y0 + c),
        ])
    elif ch == "4":
        bar_y = y0 + h * 0.62
        stem_x = x1 - w * 0.34
        rect(stem_x, y0, stem_x + s, y1)
        rect(x0, bar_y, x1, bar_y + s)
        poly([
            (stem_x, y0), (stem_x + s, y0),
            (x0 + s * 0.9, bar_y + s * 0.5), (x0, bar_y + s * 0.5),
        ])
    elif ch == "6":
        c = s * 0.6
        poly([
            (x0 + c, y0), (x1, y0), (x1, y0 + s), (x0 + s, y0 + s),
            (x0 + s, ym - s * 0.4), (x1 - c, ym - s * 0.4), (x1, ym - s * 0.4 + c),
            (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, ym + s * 0.6, x1 - s, y1 - s], fill=0)
    elif ch == "0":
        c = s * 0.65
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, y1 - s], fill=0)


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
# Soft-edged 2D projection maps (RLM 81/82 upper splinter + fuselage mottle)
# ---------------------------------------------------------------------------


def build_splinter_plan_mask(u_range=(-5.5, 5.5), v_range=(-6.0, 4.5), ppm=160) -> np.ndarray:
    """RLM 81 Braunviolett angular splinter segments over RLM 82 Hellgrün in top plan view."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)

    def poly_m(pts):
        px = [((x - u0) * ppm, (v1 - y) * ppm) for x, y in pts]
        draw.polygon(px, fill=255)

    # Late-war Fw 190 D-9 factory splinter pattern on wings, long nose, spine, and tailplane
    poly_m([(0.40, 2.02), (2.55, 1.78), (2.25, -0.18), (0.48, 0.12)])
    poly_m([(3.05, 1.62), (5.30, 1.42), (5.30, -0.08), (3.40, 0.02)])
    poly_m([(-0.40, 2.02), (-2.55, 1.76), (-2.20, -0.22), (-0.48, 0.10)])
    poly_m([(-3.10, 1.60), (-5.30, 1.38), (-5.30, -0.02), (-3.45, 0.08)])
    # Long Jumo 213A cowling & spine
    poly_m([(-0.54, 4.02), (0.54, 4.02), (0.52, 2.15), (0.12, 1.65), (-0.12, 1.65), (-0.52, 2.15)])
    poly_m([(-0.35, -1.05), (0.35, -1.05), (0.30, -2.95), (-0.30, -2.95)])
    # Tailplane port/starboard angular patches
    poly_m([(-0.12, -4.18), (-1.95, -4.38), (-1.95, -5.28), (-0.10, -5.28)])
    poly_m([(0.65, -4.22), (1.95, -4.46), (1.95, -5.26), (0.85, -5.26)])

    img = img.filter(ImageFilter.GaussianBlur(0.030 * ppm))
    return np.asarray(img, dtype=np.float32) / 255.0


def build_side_camo_masks(side: int, u_range=(-6.0, 4.5), v_range=(-1.0, 1.8), ppm=180) -> tuple[np.ndarray, np.ndarray]:
    """Return (rlm82_upper_mask, rlm81_upper_mask) on D-9 fuselage & enlarged fin side elevation."""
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

    # High-demarcation upper camouflage spine over RLM 76 sides
    if side > 0:
        poly(d82, [(4.05, 0.24), (2.5, 0.34), (1.0, 0.42), (-0.8, 0.46), (-2.6, 0.48), (-4.2, 0.54), (-5.9, 0.60), (-5.9, 1.8), (4.05, 1.8)])
        poly(d81, [(4.05, 0.26), (2.2, 0.36), (1.7, 1.8), (4.05, 1.8)])
        poly(d81, [(0.2, 0.44), (-1.8, 0.48), (-2.7, 1.8), (-0.1, 1.8)])
        poly(d81, [(-4.1, 0.52), (-5.9, 0.60), (-5.9, 1.8), (-4.5, 1.8)])
    else:
        poly(d82, [(4.05, 0.24), (2.6, 0.32), (1.1, 0.42), (-0.7, 0.44), (-2.5, 0.50), (-4.1, 0.53), (-5.9, 0.58), (-5.9, 1.8), (4.05, 1.8)])
        poly(d81, [(4.05, 0.26), (2.3, 0.34), (1.8, 1.8), (4.05, 1.8)])
        poly(d81, [(0.4, 0.44), (-1.6, 0.48), (-2.5, 1.8), (0.0, 1.8)])
        poly(d81, [(-4.0, 0.52), (-5.9, 0.58), (-5.9, 1.8), (-4.4, 1.8)])

    img82 = img82.filter(ImageFilter.GaussianBlur(0.055 * ppm))
    img81 = img81.filter(ImageFilter.GaussianBlur(0.050 * ppm))
    return (
        np.asarray(img82, dtype=np.float32) / 255.0,
        np.asarray(img81, dtype=np.float32) / 255.0,
    )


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
# D-9 trapezoidal wing chord helper (matched to shifted mgg8 wing, BASE_DY = -0.22)
# ---------------------------------------------------------------------------


def wing_le_te(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Analytical fit to shifted D-9 wing LE and TE Y (metres)."""
    inboard_sweep = np.where(abs_x < 1.0, 0.39 * (1.0 - np.clip(abs_x, 0.45, 1.0)), 0.0)
    le_y = 1.797 - 0.0988 * np.maximum(0.0, abs_x - 1.0) + inboard_sweep
    te_y = -0.380 + 0.118 * np.maximum(0.0, abs_x - 1.0) - 0.11 * np.maximum(0.0, 1.0 - abs_x)
    tip_t = np.clip((abs_x - 4.95) / 0.300, 0.0, 0.99)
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

    print("[fw190d-skin] Loading 4K baked geometry buffers...")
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
    # Tags: 0=fuselage/cowl, 1=wing/fillet/fairings, 2=fabric_tail (rudder/elevators),
    #       3=spinner, 4=canopy_frame, 5=flap/aileron, 6=gear_door, 7=fin, 8=tailplane
    del pos, nrm, tag_raw, nlen

    raw_ao_path = cache / "ao_raw.png"
    ao_path = out / "fw190d_camo_ao.png"
    src_ao = raw_ao_path if raw_ao_path.exists() else ao_path
    if src_ao.exists():
        ao_2k = np.asarray(Image.open(src_ao).convert("L"), dtype=np.float32) / 255.0
        ao_4k = np.asarray(
            Image.fromarray((ao_2k * 255.0).astype(np.uint8)).resize((W, H), Image.Resampling.BILINEAR),
            dtype=np.float32,
        ) / 255.0
    else:
        ao_4k = np.ones((H, W), dtype=np.float32)

    print("[fw190d-skin] Generating multi-scale 3D noise & late-war mottle fields...")
    n_broad = value_noise_3d(X, Y, Z, 1.40, 2101)
    n_mid = value_noise_3d(X, Y, Z, 5.4, 2202)
    n_fine = value_noise_3d(X, Y, Z, 28.0, 2303)
    n_micro = value_noise_3d(X, Y, Z, 118.0, 2404)
    n_ultra = value_noise_3d(X, Y, Z, 290.0, 2606)
    n_stream = value_noise_3d(X * 6.8, Y * 0.55, Z * 6.8, 2.1, 2707)
    n_stream_fine = value_noise_3d(X * 14.5, Y * 1.15, Z * 14.5, 2.3, 2808)

    # Organic Luftwaffe spraygun mottle fields (clustered soft spots, asymmetric port/stbd)
    m_82_a = value_noise_3d(X * 1.1, Y * 2.3, Z * 3.0, 1.85, 3001)
    m_82_b = value_noise_3d(X * 1.3, Y * 3.7, Z * 4.3, 2.6, 3002)
    m_81_a = value_noise_3d(X * 1.2, Y * 2.6, Z * 3.3, 2.0, 3003)
    m_81_b = value_noise_3d(X * 1.4, Y * 4.1, Z * 4.7, 2.9, 3004)
    m_cluster = value_noise_3d(X, Y * 0.65, Z * 1.1, 1.05, 3005)

    # =========================================================================
    # 1. CAMOUFLAGE BASE (RLM 81/82 upper over RLM 76 sides + JV 44 Papagei undersides)
    # =========================================================================
    print("[fw190d-skin] Painting RLM 81/82/76 + JV 44 Red 1 Papagei markings...")
    plan_u, plan_v = (-5.5, 5.5), (-6.0, 4.5)
    side_u, side_v = (-6.0, 4.5), (-1.0, 1.8)
    splinter_plan = build_splinter_plan_mask(plan_u, plan_v)
    s82_stbd, s81_stbd = build_side_camo_masks(+1, side_u, side_v)
    s82_port, s81_port = build_side_camo_masks(-1, side_u, side_v)

    p_81_plan = sample_2d(splinter_plan, X, Y, plan_u, plan_v)
    side_82 = np.where(X >= 0.0, sample_2d(s82_stbd, Y, Z, side_u, side_v), sample_2d(s82_port, Y, Z, side_u, side_v))
    side_81 = np.where(X >= 0.0, sample_2d(s81_stbd, Y, Z, side_u, side_v), sample_2d(s81_port, Y, Z, side_u, side_v))

    is_fuse_or_fin = (tag == 0) | (tag == 7) | ((tag == 2) & (absX < 0.14))
    is_wing_or_tail = (tag == 1) | (tag == 5) | (tag == 8) | ((tag == 2) & (absX >= 0.14))

    # Start from RLM 76 Lichtblau everywhere
    albedo = np.broadcast_to(COL_RLM76, (H, W, 3)).copy()

    # Fuselage & enlarged fin sprayed mottle on RLM 76 sides
    fuse_mottle_env = np.where(
        is_fuse_or_fin & (np.abs(Nx) > 0.25) & (Y < 3.65),
        smoothstep(-0.36, 0.15, Z) * (1.0 - smoothstep(0.46, 0.72, Z) * 0.35),
        0.0,
    )
    fin_mottle_boost = np.where((tag == 7) | ((tag == 2) & (absX < 0.14)), 0.18, 0.0)
    mottle_field_82 = smoothstep(0.56, 0.72, m_82_a * 0.62 + m_82_b * 0.38 + 0.12 * m_cluster + fin_mottle_boost)
    mottle_field_81 = smoothstep(0.60, 0.76, m_81_a * 0.60 + m_81_b * 0.40 + 0.10 * m_cluster + fin_mottle_boost)

    m82_w = fuse_mottle_env * mottle_field_82 * 0.78
    m81_w = fuse_mottle_env * mottle_field_81 * 0.72
    albedo = albedo * (1.0 - m82_w[:, :, None]) + COL_RLM82 * m82_w[:, :, None]
    albedo = albedo * (1.0 - m81_w[:, :, None]) + COL_RLM81 * m81_w[:, :, None]

    # Upper fuselage spine & upper wing/tailplane RLM 82/81 camouflage
    upper_fuse_w = np.where(
        is_fuse_or_fin,
        np.clip(np.maximum(side_82, smoothstep(0.18, 0.50, Nz)), 0.0, 1.0),
        0.0,
    )
    upper_fuse_w = np.where(is_fuse_or_fin & (Z < -0.10) & (Nz < 0.15), 0.0, upper_fuse_w)
    upper_fuse_w = np.where((tag == 7) | ((tag == 2) & (absX < 0.14)), side_82 * 0.75, upper_fuse_w)

    upper_wing_w = np.where(is_wing_or_tail, smoothstep(-0.10, 0.20, Nz), 0.0)
    upper_w = np.where(tag == 6, 0.0, np.maximum(upper_fuse_w, upper_wing_w))

    upper_81 = np.where(is_fuse_or_fin & (np.abs(Nx) > 0.45), side_81, p_81_plan)
    upper_col = COL_RLM82 * (1.0 - upper_81[:, :, None]) + COL_RLM81 * upper_81[:, :, None]
    albedo = albedo * (1.0 - upper_w[:, :, None]) + upper_col * upper_w[:, :, None]

    # JV 44 "Papageienstaffel" RLM 23 Red + White underside identification stripes
    # Covers lower wing, lower tailplane, lower belly (cleanly below fuselage Balkenkreuz), and gear doors
    under_wing_mask = ((tag == 1) | (tag == 5)) & (Nz < -0.22)
    under_tail_mask = ((tag == 8) | ((tag == 2) & (absX >= 0.14))) & (Nz < -0.22)
    under_belly_mask = (
        (tag == 0)
        & (Y < 4.02)
        & (Y > -5.20)
        & (
            ((Y >= -1.20) & (Nz < -0.38) & (Z < -0.20))
            | ((Y < -1.20) & (Nz < -0.58) & (Z < -0.18))
        )
    )
    is_papagei_red = under_wing_mask | under_tail_mask | under_belly_mask | (tag == 6)

    # Chordwise white identification stripes across lower wings (0.16 m wide, 0.56 m pitch)
    # Also project seamlessly across flush retracted GearStowedDoor (tag==6 & Nz < -0.5)
    stripe_phase = np.abs(((absX - 0.55) % 0.56) - 0.28)
    wing_white_stripe = np.where(
        (under_wing_mask | ((tag == 6) & (Nz < -0.50))) & (absX > 0.65) & (absX < 5.05),
        1.0 - smoothstep(0.074, 0.084, stripe_phase),
        0.0,
    )
    tail_stripe = np.where(
        under_tail_mask & (absX > 0.28) & (absX < 1.75),
        1.0 - smoothstep(0.074, 0.084, np.abs(((absX - 0.28) % 0.56) - 0.28)),
        0.0,
    )
    under_white_stripe = np.maximum(wing_white_stripe, tail_stripe)

    albedo = np.where(is_papagei_red[:, :, None], COL_RLM23, albedo)
    albedo = albedo * (1.0 - under_white_stripe[:, :, None]) + COL_LW_WHITE * under_white_stripe[:, :, None]

    # JV 44 Red-White-Red Reichsverteidigung rear fuselage band (Y in [-4.40, -3.72])
    rv_zone = (tag == 0) & (Y >= -4.40) & (Y <= -3.72)
    rv_red_fwd = rv_zone & (Y >= -3.95)
    rv_white = rv_zone & (Y > -4.17) & (Y < -3.95)
    rv_red_aft = rv_zone & (Y <= -4.17)
    albedo = np.where((rv_red_fwd | rv_red_aft)[:, :, None], COL_RLM23, albedo)
    albedo = np.where(rv_white[:, :, None], COL_LW_WHITE, albedo)

    # Canopy frames (tag == 4): RLM 81/82 dark grey-green exterior framing
    canopy_frame_col = COL_RLM82 * 0.70 + COL_RLM81 * 0.30
    albedo = np.where((tag == 4)[:, :, None], canopy_frame_col, albedo)

    # RLM 70 Schwarzgrün conical spinner with 1/3 white Luftwaffe spiral (tag == 3)
    is_spinner = (tag == 3)
    sp_theta = np.arctan2(Z, X)
    sp_phase = (sp_theta - (4.35 - Y) * 12.0) % math.tau
    sp_dist = np.minimum(sp_phase, math.tau - sp_phase)
    spiral_w = np.where(is_spinner & (Y < 4.335), 1.0 - smoothstep(0.95, 1.10, sp_dist), 0.0)
    spinner_col = COL_RLM70 * (1.0 - spiral_w[:, :, None]) + COL_LW_WHITE * spiral_w[:, :, None]
    albedo = np.where(is_spinner[:, :, None], spinner_col, albedo)

    # Wing chord helpers
    le_y, te_y = wing_le_te(absX)
    chord = np.maximum(0.15, le_y - te_y)
    c_frac = (le_y - Y) / chord

    # =========================================================================
    # 2. NATIONAL INSIGNIA (BALKENKREUZ), JV 44 "RED 1", W.NR. 600424 & STENCILS
    # =========================================================================
    marking_mask = np.maximum(spiral_w.astype(np.float32), under_white_stripe)

    def paint_rect(u_c, v_c, hu, hv, u_coord, v_coord, col, mask_cond, soft=0.004):
        nonlocal albedo, marking_mask
        d = np.maximum(np.abs(u_coord - u_c) - hu, np.abs(v_coord - v_c) - hv)
        w = np.where(mask_cond, 1.0 - smoothstep(-soft, soft, d), 0.0)
        albedo = albedo * (1.0 - w[:, :, None]) + col * w[:, :, None]
        marking_mask = np.maximum(marking_mask, w)

    def paint_balkenkreuz(u_c, v_c, size_m, u_coord, v_coord, mask_cond):
        arm_len = size_m * 0.50
        white_half_w = size_m * 0.145
        black_half_w = size_m * 0.068
        paint_rect(u_c, v_c, arm_len, white_half_w, u_coord, v_coord, COL_LW_WHITE, mask_cond)
        paint_rect(u_c, v_c, white_half_w, arm_len, u_coord, v_coord, COL_LW_WHITE, mask_cond)
        paint_rect(u_c, v_c, arm_len, black_half_w, u_coord, v_coord, COL_LW_BLACK, mask_cond)
        paint_rect(u_c, v_c, black_half_w, arm_len, u_coord, v_coord, COL_LW_BLACK, mask_cond)

    # Upper & lower wing Balkenkreuze (|X| = 3.65, Y = 0.78, 0.90 m span)
    upper_wing = (tag == 1) & (Nz > 0.35) & (absX > 2.0) & (Y > -0.3) & (Y < 1.9)
    lower_wing = (tag == 1) & (Nz < -0.35) & (absX > 2.0) & (Y > -0.3) & (Y < 1.9)
    for sx in (-1.0, 1.0):
        paint_balkenkreuz(sx * 3.65, 0.78, 0.90, X, Y, upper_wing)
        paint_balkenkreuz(sx * 3.65, 0.78, 0.92, X, Y, lower_wing)

    # Fuselage Balkenkreuz (Y = -2.25, Z = +0.06, 0.88 m)
    fuse_side = (tag == 0) & (np.abs(Nx) > 0.45) & (Y < -0.5) & (Y > -4.6)
    paint_balkenkreuz(-2.25, 0.06, 0.88, Y, Z, fuse_side)

    # Tactical JV 44 "Red 1" ahead of cross (Y = -1.25, Z = +0.08, height 0.48 m, black outline)
    n1_blk_port = rasterize_lw_string("1", [-1.25], 0.08, 0.48, 0.25, 0.072, side_u, side_v, ppm=240, mirror_u=True, dilate_px=4)
    n1_red_port = rasterize_lw_string("1", [-1.25], 0.08, 0.48, 0.25, 0.072, side_u, side_v, ppm=240, mirror_u=True, dilate_px=0)
    n1_blk_stbd = rasterize_lw_string("1", [-1.25], 0.08, 0.48, 0.25, 0.072, side_u, side_v, ppm=240, mirror_u=False, dilate_px=4)
    n1_red_stbd = rasterize_lw_string("1", [-1.25], 0.08, 0.48, 0.25, 0.072, side_u, side_v, ppm=240, mirror_u=False, dilate_px=0)

    n1_blk = np.where(fuse_side & (X < 0.0), sample_2d(n1_blk_port, Y, Z, side_u, side_v),
                      np.where(fuse_side & (X >= 0.0), sample_2d(n1_blk_stbd, Y, Z, side_u, side_v), 0.0))
    n1_red = np.where(fuse_side & (X < 0.0), sample_2d(n1_red_port, Y, Z, side_u, side_v),
                      np.where(fuse_side & (X >= 0.0), sample_2d(n1_red_stbd, Y, Z, side_u, side_v), 0.0))
    albedo = albedo * (1.0 - n1_blk[:, :, None]) + COL_LW_BLACK * n1_blk[:, :, None]
    albedo = albedo * (1.0 - n1_red[:, :, None]) + COL_RLM23 * n1_red[:, :, None]
    marking_mask = np.maximum(marking_mask, n1_blk)
    del n1_blk_port, n1_red_port, n1_blk_stbd, n1_red_stbd, n1_blk, n1_red

    # Werknummer "600424" on Fw 190 D-9 vertical fin (Y = -5.18..-4.75, Z = +0.88; zero swastika!)
    fin_side = (tag == 7) & (np.abs(Nx) > 0.45)
    wn_ys_port = [-4.76, -4.83, -4.90, -4.97, -5.04, -5.11]
    wn_ys_stbd = [-5.11, -5.04, -4.97, -4.90, -4.83, -4.76]
    wn_port_img = rasterize_lw_string("600424", wn_ys_port, 0.88, 0.105, 0.052, 0.013, side_u, side_v, ppm=280, mirror_u=True)
    wn_stbd_img = rasterize_lw_string("600424", wn_ys_stbd, 0.88, 0.105, 0.052, 0.013, side_u, side_v, ppm=280, mirror_u=False)
    wn_w = np.where(fin_side & (X < 0.0), sample_2d(wn_port_img, Y, Z, side_u, side_v),
                    np.where(fin_side & (X >= 0.0), sample_2d(wn_stbd_img, Y, Z, side_u, side_v), 0.0))
    albedo = albedo * (1.0 - 0.90 * wn_w[:, :, None]) + COL_LW_BLACK * (0.90 * wn_w[:, :, None])
    marking_mask = np.maximum(marking_mask, wn_w)
    del wn_port_img, wn_stbd_img, wn_w

    # Stencils:
    # (a) Wing walkway "Nicht betreten" boundary lines
    upper_inboard = (tag == 1) & (Nz > 0.45) & (absX > 0.48) & (absX < 1.65)
    walk_x = np.exp(-((absX - 1.16) / 0.009) ** 2) * smoothstep(0.16, 0.18, c_frac) * (1.0 - smoothstep(0.82, 0.86, c_frac))
    walk_y = np.exp(-((c_frac - 0.17) / 0.0055) ** 2) * smoothstep(0.55, 0.58, absX) * (1.0 - smoothstep(1.15, 1.18, absX))
    walk_w = np.where(upper_inboard, np.clip(walk_x + walk_y, 0.0, 1.0), 0.0)
    albedo = albedo * (1.0 - 0.80 * walk_w[:, :, None]) + COL_LW_BLACK * (0.80 * walk_w[:, :, None])

    # (b) Yellow C3 100-Oktan fuel filler triangles on port fuselage
    port_fuse = (tag == 0) & (X < -0.15) & (np.abs(Nx) > 0.45)
    for ty, tz in ((-0.60, 0.14), (-1.85, 0.22)):
        dy_t = Y - ty
        dz_t = tz - Z
        in_tri = (dz_t > -0.045) & (dz_t < 0.045) & (np.abs(dy_t) < 0.045 * (0.045 - dz_t) / 0.090 + 0.025)
        w_tri = np.where(port_fuse & in_tri, 0.90, 0.0)
        albedo = albedo * (1.0 - w_tri[:, :, None]) + COL_RLM04 * w_tri[:, :, None]

    # (c) Red MW 50 / battery hatch stencil on port aft fuselage
    paint_rect(-2.90, 0.24, 0.045, 0.024, Y, Z, COL_RLM23, port_fuse, soft=0.003)

    # (d) Underwing wheel-well bay grime rim (recessed bay at |X|=0.98, Y=1.44)
    lower_inboard = (tag == 1) & (Nz < -0.55) & (absX > 0.52) & (absX < 2.15) & (Y > 0.90) & (Y < 1.95)
    ww_circ = 1.0 - smoothstep(0.340, 0.380, np.hypot(absX - 0.98, Y - 1.44))
    ww_trough = (
        smoothstep(1.22, 1.28, absX)
        * (1.0 - smoothstep(2.00, 2.06, absX))
        * (1.0 - smoothstep(0.10, 0.135, np.abs(Y - (1.40 - 0.07 * (absX - 1.25)))))
    )
    wheel_well = np.where(lower_inboard, np.clip(np.maximum(ww_circ, ww_trough), 0.0, 1.0), 0.0)
    albedo = albedo * (1.0 - 0.65 * wheel_well[:, :, None]) + COL_WHEEL_WELL * (0.65 * wheel_well[:, :, None])

    # =========================================================================
    # 3. OPERATIONAL PAINT PATINA: SUN-CHALKING, PANEL TONING & AIRFLOW STREAKS
    # =========================================================================
    print("[fw190d-skin] Applying sun-chalking, sheet-aligned panel toning & airflow weathering...")
    fuse_bins = np.searchsorted(
        np.array([-5.0, -4.40, -3.72, -3.15, -2.55, -1.95, -1.35, -0.82, 0.72, 1.55, 1.76, 2.35, 2.84, 3.13, 3.34], dtype=np.float32),
        Y,
    )
    fuse_z_bins = np.searchsorted(np.array([-0.15, 0.15, 0.42], dtype=np.float32), Z)
    wing_x_bins = np.searchsorted(
        np.array([0.85, 1.32, 1.85, 2.40, 3.00, 3.65, 4.30, 4.88], dtype=np.float32), absX
    )
    wing_c_bins = np.searchsorted(np.array([0.24, 0.50, 0.74], dtype=np.float32), c_frac)
    side_sign = np.where(X >= 0.0, 1, 2)

    panel_id = np.where(
        (tag == 0) | (tag == 7) | ((tag == 2) & (absX < 0.14)),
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

    under_w = np.where(tag == 6, 1.0, 1.0 - upper_w)
    up_exposure = np.clip(Nz, 0.0, 1.0) * (1.0 - under_w * 0.65)
    side_exposure = np.clip(np.abs(Nx), 0.0, 1.0) * 0.40
    chalk_factor = (up_exposure + side_exposure * 0.50) * (0.07 + 0.08 * n_broad + 0.04 * (n_stream - 0.5))
    chalk_factor = np.clip(chalk_factor * (1.0 + 0.35 * marking_mask), 0.0, 0.22)
    albedo = albedo * (1.0 - chalk_factor[:, :, None]) + (COL_CHALK * (0.78 + 0.14 * n_mid[:, :, None])) * chalk_factor[:, :, None]

    # Vertical condensation / rain grime down fuselage sides
    n_rain = value_noise_3d(X * 4.2, Y * 11.5, Z * 1.4, 2.2, 2909)
    rain_streak = np.where(
        (tag == 0) & (np.abs(Nx) > 0.40) & (Z < 0.72) & (Z > -0.45),
        smoothstep(0.57, 0.81, n_rain) * (0.04 + 0.065 * smoothstep(0.55, -0.25, Z)),
        0.0,
    )
    albedo = albedo * (1.0 - rain_streak[:, :, None]) + (COL_DIRT * 0.52) * rain_streak[:, :, None]

    # Belly airfield dust
    under_dust = under_w * np.clip(-Nz, 0.0, 1.0) * (0.04 + 0.050 * n_stream) * (1.0 - smoothstep(0.6, 3.0, absX) * 0.5)
    albedo = albedo * (1.0 - under_dust[:, :, None]) + COL_DIRT * under_dust[:, :, None]

    # =========================================================================
    # 4. 4K PHYSICAL RELIEF: JUMO COWL SEAMS, FASTENERS, RIVETS & OIL-CANNING
    # =========================================================================
    print("[fw190d-skin] Synthesizing 4K panel seams, Jumo cowl clasps, flush rivets & oil-canning...")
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
    is_cowl = is_fuse & (Y > 1.54) & (Y < 3.76)
    is_aft_fuse = is_fuse & (Y < -0.75) & (Y > -5.25)

    # Jumo 213A cowling removable panel seams, cooling gill ring & annular radiator joint (Huber stations)
    for cy in (3.55, 3.34, 3.13, 2.80, 2.24, 1.74, 1.55):
        add_groove(np.abs(Y - cy), is_fuse | (tag == 1), 0.0026, 0.64, 0.40, edge_wear=0.95)
    # Aft fuselage circumferential structural frame seams + +0.55 m plug seams
    for fy in (0.72, -0.82, -1.45, -2.05, -2.65, -3.20, -3.72, -4.38, -4.95):
        add_groove(np.abs(Y - fy), is_fuse, 0.0020, 0.34, 0.22, edge_wear=0.30 if fy > 0.0 else 0.14)
    # Jumo cowling horizontal panel splits & MG 131 hood hinge line
    add_groove(np.abs(Z - 0.42), is_cowl & (absX > 0.18), 0.0024, 0.58, 0.36, edge_wear=0.88)
    add_groove(np.abs(Z - 0.02), is_cowl, 0.0024, 0.56, 0.34, edge_wear=0.82)
    add_groove(np.abs(Z + 0.24), is_cowl, 0.0022, 0.52, 0.32, edge_wear=0.72)
    add_groove(absX, is_cowl & (Z > 0.38), 0.0023, 0.52, 0.30, edge_wear=0.78)
    # Aft fuselage longitudinal stringer lap seams
    add_groove(np.abs(Z - 0.24), is_aft_fuse, 0.0019, 0.26, 0.17)
    add_groove(np.abs(Z + 0.18), is_aft_fuse, 0.0019, 0.26, 0.17)
    # Port radio / battery hatch rectangle
    radio_edge = np.minimum(
        np.minimum(np.abs(Y + 2.60), np.abs(Y + 2.00)) + np.where((Z > -0.14) & (Z < 0.24), 0.0, 1.0),
        np.minimum(np.abs(Z + 0.13), np.abs(Z - 0.23)) + np.where((Y > -2.61) & (Y < -1.99), 0.0, 1.0),
    )
    add_groove(radio_edge, is_fuse & (X < -0.10), 0.0023, 0.50, 0.32, edge_wear=0.65)
    # Fuel filler hatch ring aft of cockpit
    add_groove(np.abs(np.hypot(X, Y + 1.30) - 0.052), is_fuse & (Z > 0.45), 0.0022, 0.52, 0.34, edge_wear=0.85)

    # Cowling toggle clasps & quarter-turn fasteners along Jumo cowl seams
    theta = np.arctan2(Z, X)
    arc_s = theta * 0.56
    arc_mod = np.abs(((arc_s + 0.055) % 0.11) - 0.055)
    fast_d = np.full((H, W), 1.0, dtype=np.float32)
    for cy in (3.55, 3.34, 3.13, 2.80, 2.24, 1.74, 1.55):
        dy_f = np.minimum(np.abs(Y - (cy - 0.020)), np.abs(Y - (cy + 0.020)))
        fast_d = np.minimum(fast_d, np.hypot(dy_f, arc_mod))
    y_mod = np.abs(((Y + 0.055) % 0.11) - 0.055)
    for cz in (0.42, 0.02, -0.24):
        dz_f = np.minimum(np.abs(Z - (cz - 0.020)), np.abs(Z - (cz + 0.020)))
        fast_d = np.minimum(fast_d, np.hypot(y_mod, dz_f))
    fast_ring = np.where(is_cowl, np.exp(-((fast_d - 0.0065) / 0.0016) ** 2), 0.0)
    fast_ctr = np.where(is_cowl, 1.0 - smoothstep(0.0046, 0.0068, fast_d), 0.0)
    fast_halo = np.where(is_cowl, 1.0 - smoothstep(0.007, 0.015, fast_d), 0.0)
    height[:] -= fast_ring * 0.40
    height[:] += fast_ctr * 0.11
    cavity[:] *= 1.0 - fast_ring * 0.34
    fastener_metal = np.maximum(fastener_metal, np.clip(fast_ctr * 0.78 + fast_halo * smoothstep(0.54, 0.72, n_micro) * 0.62, 0.0, 1.0))

    # Wing panel lines, MG 151/20 wing-root gun-bay doors & fillet seam
    is_wing = (tag == 1) & (absX > 0.46) & (Y > -0.65) & (Y < 2.05)
    add_groove(np.abs(absX - 0.56), is_wing & (Y > -0.55) & (Y < 1.90), 0.0023, 0.50, 0.32, edge_wear=0.80)
    add_groove(np.abs(c_frac - 0.24) * chord, is_wing & (absX < 5.05), 0.0021, 0.44, 0.26, edge_wear=0.20)
    add_groove(np.abs(c_frac - 0.74) * chord, is_wing & (absX < 4.95), 0.0021, 0.44, 0.26, edge_wear=0.14)
    add_groove(np.abs(c_frac - 0.50) * chord, is_wing & (absX > 1.25) & (absX < 4.40), 0.0019, 0.32, 0.19, edge_wear=0.10)
    for wx in (0.85, 1.32, 1.85, 2.40, 3.00, 3.65, 4.30, 4.88):
        ew = 0.28 if wx in (0.85, 1.32) else (0.16 if wx in (1.85, 2.40) else 0.06)
        add_groove(np.abs(absX - wx), is_wing & (c_frac > 0.06) & (c_frac < 0.94), 0.0019, 0.36, 0.21, edge_wear=ew)
    # Inboard wing-root MG 151/20 gun-bay access panels & outboard inspection hatches
    for x0, x1, c0, c1 in (
        (0.56, 1.12, 0.24, 0.68),
        (2.15, 2.55, 0.30, 0.60),
    ):
        in_x = (absX > x0 - 0.01) & (absX < x1 + 0.01)
        in_c = (c_frac > c0 - 0.01) & (c_frac < c1 + 0.01)
        edge_d = np.minimum(
            np.minimum(np.abs(absX - x0), np.abs(absX - x1)) + np.where(in_c, 0.0, 1.0),
            np.minimum(np.abs(c_frac - c0), np.abs(c_frac - c1)) * chord + np.where(in_x, 0.0, 1.0),
        )
        add_groove(edge_d, is_wing, 0.0023, 0.56, 0.34, edge_wear=0.42)

    height[:] -= wheel_well * 0.72
    cavity[:] *= 1.0 - wheel_well * 0.58

    # Flush paint-over-rivet rows along aft fuselage formers and wing spars/ribs
    riv_arc = np.abs(((arc_s + 0.019) % 0.038) - 0.019)
    riv_fuse_d = np.full((H, W), 1.0, dtype=np.float32)
    for fy in (-0.82, -1.45, -2.05, -2.65, -3.20, -3.72, -4.38, -4.95):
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
    add_groove(np.abs(Y + 4.74), tag == 8, 0.0021, 0.38, 0.21)

    # Spinner backplate seam & screws (tag == 3, backplate at Y=3.73, front cap seam at Y=4.05)
    add_groove(np.abs(Y - 4.05), is_spinner, 0.0024, 0.52, 0.32, edge_wear=0.60)
    sp_fast = np.where(is_spinner, 1.0 - smoothstep(0.0045, 0.0068, np.hypot(Y - 4.075, arc_mod)), 0.0)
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
    print("[fw190d-skin] Applying Jumo 213A exhaust plumes, cordite, chipping & oil trails...")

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
    roughness += 0.02 * marking_mask * up_exposure
    metallic = np.full((H, W), 0.025, dtype=np.float32)

    # --- A. Jumo 213A 6+6 side exhaust plumes (sweeping from Y=2.84..1.84, Z=-0.180 across cowl & wing root) ---
    ex_t = np.clip((2.86 - Y) / 3.25, 0.0, 1.0)
    ex_z_center = -0.180 - 0.16 * (ex_t ** 1.1)
    ex_half_h = 0.078 + 0.19 * (ex_t ** 0.85)
    in_ex_y = smoothstep(2.94, 2.62, Y) * (1.0 - smoothstep(0.40, -0.45, Y))
    on_ex_zone = ((tag == 0) | (tag == 1)) & (absX > 0.30) & (absX < 0.90) & (Y < 2.98) & (Y > -0.50)
    dz_ex = (Z - ex_z_center) / ex_half_h
    ex_turb = 0.82 + 0.32 * n_stream + 0.15 * (n_fine - 0.5)

    soot_halo = np.where(
        on_ex_zone,
        in_ex_y * np.exp(-0.65 * dz_ex * dz_ex) * (1.0 - 0.44 * ex_t) * ex_turb * 0.68,
        0.0,
    )
    soot_halo = np.clip(soot_halo, 0.0, 0.64)
    soot_dark = np.where(
        on_ex_zone,
        in_ex_y * np.exp(-1.55 * dz_ex * dz_ex) * (1.0 - 0.44 * ex_t) * ex_turb * 0.78,
        0.0,
    )
    soot_dark = np.clip(soot_dark, 0.0, 0.76)

    # Upper MG 131 cowling gun-trough soot wisps (|X|=0.155, Y=1.74..3.00, Z>0.46)
    mg131_soot = np.where(
        is_cowl & (Z > 0.46) & (Y > 1.72) & (Y < 3.04),
        np.exp(-((absX - 0.155) / 0.048) ** 2) * smoothstep(3.04, 2.65, Y) * (1.0 - smoothstep(1.90, 1.70, Y)) * 0.38 * (0.7 + 0.5 * n_stream_fine),
        0.0,
    )
    soot_dark = np.maximum(soot_dark, mg131_soot)

    albedo = albedo * (1.0 - soot_halo[:, :, None]) + COL_SOOT_BROWN * soot_halo[:, :, None]
    albedo = albedo * (1.0 - soot_dark[:, :, None]) + COL_SOOT_DARK * soot_dark[:, :, None]
    soot_total = np.clip(soot_halo * 0.6 + soot_dark, 0.0, 1.0)
    roughness = np.maximum(roughness, 0.52 + 0.40 * soot_total)

    # --- B. Wing-root MG 151/20 cannon cordite streaks (|X| = 1.08 m) ---
    d_aft = le_y - Y
    in_trail = smoothstep(0.0, 0.04, d_aft) * (1.0 - smoothstep(0.22, 0.68, d_aft))
    w_lat = np.exp(-((absX - 1.08) / (0.044 + 0.055 * np.clip(d_aft / 0.68, 0.0, 1.0))) ** 2)
    cordite = np.where(is_wing, in_trail * w_lat * 0.34 * (0.65 + 0.55 * n_stream_fine), 0.0)
    albedo = albedo * (1.0 - cordite[:, :, None]) + COL_SOOT_DARK * cordite[:, :, None]
    roughness = np.maximum(roughness, 0.52 + 0.36 * cordite)

    # --- C. Wing-root boot dirt & two-stage duralumin chipping ---
    port_root = (tag == 1) & (Nz > 0.30) & (X < -0.45) & (X > -1.20) & (Y > -0.45) & (Y < 1.15)
    stbd_root = (tag == 1) & (Nz > 0.30) & (X > 0.45) & (X < 1.15) & (Y > -0.40) & (Y < 0.95)
    root_falloff = (1.0 - smoothstep(0.52, 1.12, absX)) * smoothstep(-0.42, -0.08, Y) * (1.0 - smoothstep(0.50, 1.05, Y))
    fillet_hug = np.exp(-((absX - 0.58) / 0.14) ** 2) * smoothstep(-0.44, -0.15, Y) * (1.0 - smoothstep(0.60, 1.10, Y))
    dirt_w = np.where(
        port_root,
        np.clip((root_falloff * 0.36 + fillet_hug * 0.24) * (0.55 + 0.55 * n_mid + 0.25 * n_stream), 0.0, 0.52),
        np.where(stbd_root, root_falloff * 0.16 * (0.5 + 0.5 * n_mid), 0.0),
    )
    albedo = albedo * (1.0 - dirt_w[:, :, None]) + COL_DIRT * dirt_w[:, :, None]
    roughness = np.clip(roughness + 0.20 * dirt_w, 0.16, 0.96)

    chip_grain = 0.35 * n_fine + 0.42 * n_micro + 0.23 * n_ultra
    chip_cluster = smoothstep(0.42, 0.74, n_mid * 0.70 + n_broad * 0.30)
    root_bias = np.clip(fillet_hug * 0.80 + root_falloff * 0.34, 0.0, 1.0)
    chip_root = np.where(
        port_root,
        smoothstep(0.62, 0.74, chip_grain + 0.10 * root_bias) * root_bias * (0.45 + 0.55 * chip_cluster),
        np.where(stbd_root, smoothstep(0.70, 0.80, chip_grain) * root_bias * 0.40, 0.0),
    )
    chip_panel = np.where(
        wear_edge_prox > 0.05,
        smoothstep(0.62, 0.74, chip_grain + 0.06 * wear_edge_prox) * wear_edge_prox * chip_cluster * 0.76,
        0.0,
    )
    chip_cowl = fastener_metal * smoothstep(0.46, 0.68, 0.5 * n_fine + 0.5 * n_micro) * (0.45 + 0.55 * chip_cluster)
    inboard_wash = 1.0 - 0.45 * smoothstep(1.5, 4.4, absX)
    chip_le = np.where(
        is_wing & (c_frac < 0.036) & (absX > 0.56) & (absX < 5.05),
        smoothstep(0.62, 0.73, chip_grain) * (1.0 - c_frac / 0.036) * inboard_wash * (0.5 + 0.5 * chip_cluster) * 0.68,
        0.0,
    )
    chip_spinner = np.where(is_spinner & (Y > 4.24), smoothstep(0.60, 0.73, chip_grain) * 0.55, 0.0)

    chips_raw = np.maximum.reduce([chip_root, chip_panel, chip_cowl, chip_le, chip_spinner])
    primer_halo = np.clip(smoothstep(0.24, 0.52, chips_raw) * (1.0 - smoothstep(0.46, 0.70, chips_raw)), 0.0, 0.55)
    chips_metal = np.clip(smoothstep(0.42, 0.70, chips_raw), 0.0, 1.0)

    albedo = albedo * (1.0 - primer_halo[:, :, None]) + COL_RLM02 * primer_halo[:, :, None]
    albedo = albedo * (1.0 - chips_metal[:, :, None]) + COL_ALUMINIUM * chips_metal[:, :, None]
    metallic = np.clip(metallic + 0.85 * chips_metal, 0.0, 0.92)
    roughness = roughness * (1.0 - chips_metal) + 0.28 * chips_metal

    # --- D. Jumo 213A belly oil/coolant seepage & wheel-well hydraulic trails ---
    is_belly = ((tag == 0) | (tag == 1)) & (Nz < -0.10) & (absX < 0.48) & (Y > -2.5) & (Y < 3.70) & (Z < -0.10)
    oil_streaks_fine = smoothstep(0.54, 0.76, n_stream * 0.60 + n_stream_fine * 0.40)
    belly_env = smoothstep(-2.4, 0.2, Y) * (1.0 - smoothstep(3.40, 3.70, Y)) * (1.0 - smoothstep(0.12, 0.44, absX))
    cowl_drip = np.zeros((H, W), dtype=np.float32)
    for dy0 in (3.44, 2.95, 2.30, 1.62):
        cowl_drip = np.maximum(
            cowl_drip,
            smoothstep(dy0 + 0.03, dy0 - 0.02, Y) * (1.0 - smoothstep(dy0 - 0.25, dy0 - 0.95, Y)),
        )
    oil_belly = np.where(is_belly, np.clip((belly_env * 0.54 + cowl_drip * 0.44) * oil_streaks_fine, 0.0, 0.70), 0.0)

    is_ww_trail = (tag == 1) & (Nz < -0.35) & (absX > 0.70) & (absX < 1.50) & (Y > 0.0) & (Y < 1.25)
    oil_ww = np.where(
        is_ww_trail,
        smoothstep(0.56, 0.78, n_stream_fine) * smoothstep(0.05, 0.85, Y) * (1.0 - smoothstep(1.05, 1.25, Y)) * 0.38,
        0.0,
    )
    oil_w = np.clip(np.maximum(oil_belly, oil_ww), 0.0, 0.70)
    albedo = albedo * (1.0 - oil_w[:, :, None]) + COL_OIL * oil_w[:, :, None]
    roughness = roughness * (1.0 - oil_w) + 0.21 * oil_w

    # Fuel filler spill behind cockpit (X=0, Y=-1.30, Z>0.48)
    is_fuel_spill = is_fuse & (Z > 0.48) & (absX < 0.20) & (Y > -1.85) & (Y < -1.25)
    fuel_w = np.where(
        is_fuel_spill,
        np.exp(-((X / (0.045 + 0.06 * np.clip((-1.30 - Y) / 0.50, 0.0, 1.0))) ** 2))
        * smoothstep(-1.25, -1.33, Y)
        * (1.0 - smoothstep(-1.68, -1.83, Y))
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

    combined_ao = np.clip(ao_4k * cavity_s, 0.0, 1.0)
    albedo *= (0.75 + 0.25 * cavity_s)[:, :, None]
    albedo *= (0.85 + 0.15 * ao_4k)[:, :, None]
    roughness = np.clip(roughness + (1.0 - cavity_s) * 0.20, 0.15, 0.96)

    # =========================================================================
    # 6. SAVE 4K ALBEDO, 4K NORMAL, 2K ORM & 2K AO
    # =========================================================================
    print("[fw190d-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "fw190d_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "fw190d_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "fw190d_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "fw190d_camo_ao.png", optimize=True)

    print(
        f"  [stats] upper-wing mean roughness: {roughness[upper_wing].mean():.3f}, "
        f"under-wing mean roughness: {roughness[lower_wing].mean():.3f}, "
        f"soot max: {soot_total.max():.2f}, chips >0.5 px: {int((chips_metal > 0.5).sum())}, "
        f"oil >0.2 px: {int((oil_w > 0.2).sum())}"
    )
    for fn in ("fw190d_paint_albedo.png", "fw190d_camo_normal.png", "fw190d_camo_orm.png", "fw190d_camo_ao.png"):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_fw190d_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
