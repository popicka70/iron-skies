"""4K photoreal PBR surface & paint synthesizer for the Junkers Ju 87 D-5 Stuka.

100% original procedural textures (Protected ADR-0015; zero external image inputs;
ZERO banned tail emblems per mandatory repository rule).

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`ju87d_camo_ao.png`) baked by `build_ju87d.py` and writes:

    <texture_dir>/ju87d_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/ju87d_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/ju87d_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/ju87d_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity:
    Junkers Ju 87 D-5 Stuka, 2./SG 2 "Immelmann" (StG 2), coded T6+CK,
    Eastern Front, 1943-44 (representative W.Nr. 130946 on upper vertical fin;
    generic Balkenkreuz ONLY — zero banned tail emblems).
    - RLM 70 Schwarzgrün / RLM 71 Dunkelgrün geometric sharp-edged splinter upper
      camouflage over RLM 65 Hellblau undersides & lower flanks
    - Eastern Front theatre identification (RLM 04 Gelb): lower chin cowling band,
      rear fuselage theatre band (Y = -4.85..-4.25 m), and lower outer wingtips
      (|X| >= 5.95 m)
    - RLM 70 spinner with crisp Eastern Front RLM 04 Gelb tip band (1/3 forward tip)
    - Crisp analytical Balkenkreuz on upper/lower wings and fuselage flanks
    - Non-mirrored pure-vector 'T6+CK' Verbandskennzeichen readable left-to-right on
      BOTH flanks (unit 'T6' black, individual 'C' 2. Staffel red with crisp white
      outline, Staffel 'K' black) + non-mirrored Werknummer '130946' on fin
    - Stressed-skin aluminum panel seams, flush rivet rows, Jumo 211J cowling panels
      & Dzus fasteners, gull-knuckle splice seam, doped-fabric rib stitching on
      double-wing flaps, ailerons, elevators & rudder
    - Wing-root walkways, red "NICHT BETRETEN" boundary dashes, yellow B4/C3 fuel
      triangles, Jumo 211J exhaust soot plumes, oil/glycol streaks, and Eastern Front
      steppe mud/dust weathering on wheel spats & lower gull wing.

Usage:
    python3 tools/blender/build_ju87d_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated 1943-44 Eastern Front Luftwaffe RLM 70/71/65 + RLM 04 colours
# ---------------------------------------------------------------------------

COL_RLM70 = np.array([48, 58, 46], dtype=np.float32) / 255.0             # RLM 70 Schwarzgrün
COL_RLM70_FADE = np.array([60, 70, 56], dtype=np.float32) / 255.0        # Sun-weathered RLM 70
COL_RLM71 = np.array([76, 87, 63], dtype=np.float32) / 255.0             # RLM 71 Dunkelgrün
COL_RLM71_FADE = np.array([90, 100, 76], dtype=np.float32) / 255.0       # Sun-weathered RLM 71
COL_RLM65 = np.array([142, 168, 184], dtype=np.float32) / 255.0          # RLM 65 Hellblau
COL_RLM65_SHADE = np.array([124, 150, 166], dtype=np.float32) / 255.0    # Shaded belly RLM 65
COL_RLM04 = np.array([218, 174, 38], dtype=np.float32) / 255.0           # RLM 04 Gelb (Ostfront ID)
COL_RLM04_FADE = np.array([204, 164, 48], dtype=np.float32) / 255.0      # Weathered RLM 04 Gelb
COL_WHITE = np.array([232, 230, 222], dtype=np.float32) / 255.0          # Aged Luftwaffe off-white
COL_BLACK = np.array([20, 21, 22], dtype=np.float32) / 255.0             # Matte Luftwaffe black
COL_STAFFEL_RED = np.array([176, 36, 32], dtype=np.float32) / 255.0      # 2. Staffel red individual letter
COL_WALKWAY = np.array([34, 36, 35], dtype=np.float32) / 255.0           # Gritty wing-root walkway
COL_STENCIL_RED = np.array([166, 38, 32], dtype=np.float32) / 255.0      # Red stencil dashes
COL_ALCLAD_CHIP = np.array([170, 176, 182], dtype=np.float32) / 255.0    # Dull duralumin paint chip
COL_SOOT_DARK = np.array([16, 15, 14], dtype=np.float32) / 255.0         # Jumo 211J exhaust soot
COL_SOOT_BROWN = np.array([50, 39, 28], dtype=np.float32) / 255.0        # Warm burnt-carbon exhaust halo
COL_SOOT_LEAD = np.array([92, 86, 75], dtype=np.float32) / 255.0         # Leaded-fuel pale core
COL_OIL = np.array([19, 17, 13], dtype=np.float32) / 255.0               # Oil & glycol streaks
COL_MUD = np.array([96, 82, 62], dtype=np.float32) / 255.0               # Eastern Front steppe mud/dust

# Measured Ju 87 D-5 wing planform anchors (CoG-shifted Blender metres)
_WING_X = np.array([0.45, 0.80, 1.50, 2.20, 3.00, 4.40, 5.50, 6.50, 7.20, 7.50], dtype=np.float32)
_WING_LE_Y = np.array([0.77, 0.77, 0.77, 0.73, 0.67, 0.57, 0.49, 0.42, 0.36, 0.28], dtype=np.float32)
_WING_TE_Y = np.array([-2.38, -2.38, -2.18, -1.99, -1.83, -1.46, -1.01, -0.58, -0.26, 0.01], dtype=np.float32)


# ---------------------------------------------------------------------------
# Fast deterministic 3D value noise & 2D mask utilities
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


def sample_2d(
    img: np.ndarray,
    u: np.ndarray,
    v: np.ndarray,
    u_range: tuple[float, float],
    v_range: tuple[float, float],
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
    a = img[iy, ix]
    b = img[iy, ix + 1]
    c = img[iy + 1, ix]
    d = img[iy + 1, ix + 1]
    out = a * (1.0 - dx) * (1.0 - dy) + b * dx * (1.0 - dy) + c * (1.0 - dx) * dy + d * dx * dy
    in_bounds = (u >= u0) & (u <= u1) & (v >= v0) & (v <= v1)
    return np.where(in_bounds, out, 0.0)


# ---------------------------------------------------------------------------
# Pure-vector Luftwaffe DIN block characters (T, 6, C, K, 1, 3, 0, 9, 4)
# & analytical anti-aliased Balkenkreuz
# ---------------------------------------------------------------------------


def draw_lw_glyph(
    draw: ImageDraw.ImageDraw, ch: str, x0: float, y0: float, w: float, h: float, s: float, fill: int = 255
) -> None:
    x1 = x0 + w
    y1 = y0 + h
    xm = 0.5 * (x0 + x1)
    ym = 0.5 * (y0 + y1)
    c = s * 0.80

    def rect(ax, ay, bx, by):
        draw.rectangle([ax, ay, bx, by], fill=fill)

    def poly(pts):
        draw.polygon(pts, fill=fill)

    if ch == "T":
        rect(x0, y0, x1, y0 + s)
        rect(xm - s * 0.5, y0, xm + s * 0.5, y1)
    elif ch == "6":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y0 + h * 0.25),
            (x1 - s, y0 + h * 0.25), (x1 - s, y0 + s), (x0 + s, y0 + s),
            (x0 + s, ym - s * 0.35), (x1 - c, ym - s * 0.35), (x1, ym - s * 0.35 + c),
            (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, ym + s * 0.55, x1 - s, y1 - s], fill=0)
    elif ch == "C":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y0 + h * 0.26),
            (x1 - s, y0 + h * 0.26), (x1 - s, y0 + s), (x0 + s, y0 + s),
            (x0 + s, y1 - s), (x1 - s, y1 - s), (x1 - s, y1 - h * 0.26),
            (x1, y1 - h * 0.26), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1),
            (x0, y1 - c), (x0, y0 + c),
        ])
    elif ch == "K":
        rect(x0, y0, x0 + s, y1)
        poly([(x0 + s * 0.7, ym + s * 0.15), (x0 + s * 0.7, ym - s * 0.55), (x1 - s * 0.9, y0), (x1, y0), (x1, y0 + s * 0.45)])
        poly([(x0 + s * 1.1, ym - s * 0.35), (x0 + s * 1.9, ym - s * 0.35), (x1, y1), (x1 - s * 1.05, y1)])
    elif ch == "1":
        rect(xm - s * 0.5, y0, xm + s * 0.5, y1)
        poly([(xm - s * 0.5, y0), (xm + s * 0.2, y0), (x0 + w * 0.12, y0 + h * 0.24), (x0 + w * 0.12, y0 + h * 0.36)])
        rect(x0 + w * 0.14, y1 - s, x1 - w * 0.14, y1)
    elif ch == "3":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.45),
            (x1 - c * 0.55, ym), (x1, ym + c * 0.45), (x1, y1 - c), (x1 - c, y1),
            (x0 + c, y1), (x0, y1 - c), (x0, y1 - h * 0.22), (x0 + s, y1 - h * 0.22),
            (x0 + s, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.45),
            (x0 + w * 0.28, ym + s * 0.45), (x0 + w * 0.28, ym - s * 0.45),
            (x1 - s, ym - s * 0.45), (x1 - s, y0 + s), (x0 + s, y0 + s),
            (x0 + s, y0 + h * 0.22), (x0, y0 + h * 0.22), (x0, y0 + c),
        ])
    elif ch == "0":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, y1 - s], fill=0)
    elif ch == "9":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c), (x1 - c, y1),
            (x0 + c, y1), (x0, y1 - c), (x0, y1 - h * 0.22), (x0 + s, y1 - h * 0.22),
            (x0 + s, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.40),
            (x0 + c, ym + s * 0.40), (x0, ym + s * 0.40 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.40], fill=0)
    elif ch == "4":
        bar_y = y0 + h * 0.62
        stem_x = x1 - w * 0.34
        rect(stem_x, y0, stem_x + s, y1)
        rect(x0, bar_y, x1, bar_y + s)
        poly([(stem_x, y0), (stem_x + s, y0), (x0 + s * 0.9, bar_y + s * 0.5), (x0, bar_y + s * 0.5)])


def rasterize_lw_string(
    text: str,
    y_centers_m: list[float],
    z_center_m: float,
    height_m: float,
    width_m: float,
    stroke_m: float,
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 280,
    mirror_u: bool = False,
    outline_m: float = 0.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Rasterize Luftwaffe DIN string into (core_mask, outline_mask) float32 arrays."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    core_img = Image.new("L", (W, H), 0)
    out_img = Image.new("L", (W, H), 0)

    gw = int(round(width_m * ppm))
    gh = int(round(height_m * ppm))
    gs = max(2, int(round(stroke_m * ppm)))
    dil = max(0, int(round(outline_m * ppm)))
    pad = max(6, dil + 4)

    for ch, yc in zip(text, y_centers_m):
        if ch == " ":
            continue
        glyph = Image.new("L", (gw + 2 * pad, gh + 2 * pad), 0)
        gd = ImageDraw.Draw(glyph)
        draw_lw_glyph(gd, ch, pad, pad, gw, gh, gs, fill=255)
        glyph_out = glyph.filter(ImageFilter.MaxFilter(2 * dil + 1)) if dil > 0 else glyph
        if mirror_u:
            glyph = glyph.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            glyph_out = glyph_out.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        px = int(round((yc - u0) * ppm - (gw + 2 * pad) * 0.5))
        py = int(round((v1 - z_center_m) * ppm - (gh + 2 * pad) * 0.5))
        core_img.paste(glyph, (px, py), glyph)
        if dil > 0:
            out_img.paste(glyph_out, (px, py), glyph_out)

    core_arr = np.asarray(core_img.filter(ImageFilter.GaussianBlur(0.75)), dtype=np.float32) / 255.0
    if dil > 0:
        out_arr = np.asarray(out_img.filter(ImageFilter.GaussianBlur(0.85)), dtype=np.float32) / 255.0
        out_arr = np.clip(out_arr - core_arr, 0.0, 1.0)
    else:
        out_arr = np.zeros_like(core_arr)
    return core_arr, out_arr


def balkenkreuz_masks(
    u: np.ndarray,
    v: np.ndarray,
    outer_half: float,
    white_arm_half: float,
    inner_half: float,
    black_arm_half: float,
    aa: float = 0.004,
) -> tuple[np.ndarray, np.ndarray]:
    """Analytical anti-aliased Luftwaffe Balkenkreuz (white surround + matte black core)."""
    au = np.abs(u)
    av = np.abs(v)
    d_w_h = np.maximum(au - outer_half, av - white_arm_half)
    d_w_v = np.maximum(au - white_arm_half, av - outer_half)
    w_mask = 1.0 - smoothstep(-aa, aa, np.minimum(d_w_h, d_w_v))

    d_b_h = np.maximum(au - inner_half, av - black_arm_half)
    d_b_v = np.maximum(au - black_arm_half, av - inner_half)
    b_mask = 1.0 - smoothstep(-aa, aa, np.minimum(d_b_h, d_b_v))
    return w_mask, b_mask


# ---------------------------------------------------------------------------
# Geometric RLM 70/71 Luftwaffe splinter camouflage masks (plan & side)
# ---------------------------------------------------------------------------


def build_splinter_plan_mask(u_range=(-7.8, 7.8), v_range=(-7.8, 4.1), ppm=120) -> np.ndarray:
    """Authentic Junkers Ju 87 D-5 factory RLM 70 splinter polygons over RLM 71 in top plan."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)

    def poly_m(pts):
        draw.polygon([((x - u0) * ppm, (v1 - y) * ppm) for x, y in pts], fill=255)

    # Starboard gull wing splinter (authentic sharp-edged Junkers Ju 87 D pattern)
    poly_m([(0.40, 1.00), (2.40, 0.90), (1.90, -2.50), (0.35, -2.50)])
    poly_m([(3.30, 0.80), (5.60, 0.65), (5.05, -1.60), (2.80, -2.00)])
    poly_m([(6.40, 0.55), (7.60, 0.45), (7.60, -0.40), (6.10, -0.95)])

    # Port gull wing splinter (asymmetric factory Junkers pattern)
    poly_m([(-0.40, 0.95), (-1.85, 0.90), (-2.35, -2.35), (-0.40, -2.50)])
    poly_m([(-2.85, 0.85), (-4.95, 0.68), (-5.45, -1.45), (-3.45, -1.95)])
    poly_m([(-5.95, 0.55), (-7.60, 0.42), (-7.60, -0.40), (-6.35, -0.85)])

    # Nose cowling, canopy deck & aft fuselage spine splinter
    poly_m([(-0.60, 3.60), (0.60, 3.60), (0.55, 1.55), (0.05, 1.15), (-0.55, 1.85)])
    poly_m([(-0.55, -0.25), (0.55, -0.55), (0.55, -2.65), (-0.55, -2.20)])
    poly_m([(-0.40, -3.55), (0.40, -3.85), (0.35, -5.85), (-0.35, -5.40)])

    # Horizontal tailplane splinter (asymmetric port/starboard)
    poly_m([(-0.10, -5.80), (-1.40, -5.80), (-1.80, -7.10), (-0.10, -7.10)])
    poly_m([(0.85, -5.80), (2.55, -5.80), (2.55, -7.10), (1.35, -7.10)])

    img = img.filter(ImageFilter.GaussianBlur(0.85))
    return np.asarray(img, dtype=np.float32) / 255.0


def build_splinter_side_mask(u_range=(-7.8, 4.0), v_range=(-2.3, 1.9), ppm=130) -> np.ndarray:
    """Crisp angular RLM 70 splinter patches over RLM 71 on fuselage flanks, fin & wheel spats."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)

    def poly_m(pts):
        draw.polygon([((y - u0) * ppm, (v1 - z) * ppm) for y, z in pts], fill=255)

    # Cowling front splinter
    poly_m([(3.50, 0.90), (1.70, 0.90), (1.25, -0.35), (3.50, -0.20)])
    # Mid cockpit flank splinter
    poly_m([(0.10, 1.25), (-1.90, 1.25), (-2.30, -0.55), (-0.30, -0.55)])
    # Aft fuselage & fin/rudder splinter
    poly_m([(-3.55, 0.85), (-5.20, 0.85), (-5.65, -0.50), (-3.90, -0.50)])
    poly_m([(-5.90, 1.85), (-7.75, 1.85), (-7.75, 0.95), (-6.30, 0.45)])
    # Wheel spat & trouser upper splinter band
    poly_m([(1.45, -0.45), (0.35, -0.45), (-0.30, -1.75), (1.45, -1.75)])

    img = img.filter(ImageFilter.GaussianBlur(0.85))
    return np.asarray(img, dtype=np.float32) / 255.0


# ---------------------------------------------------------------------------
# Main 4K PBR synthesis
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, texture_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("[ju87d-skin] Loading 4K geometry buffers & 2K Cycles AO...")
    pos = np.load(cache / "pos.npy") - 10.0
    nrm = np.load(cache / "nrm.npy") * 2.0 - 1.0
    tag_buf = np.load(cache / "tag.npy")

    H, W = pos.shape[:2]
    X = pos[:, :, 0]
    Y = pos[:, :, 1]
    Z = pos[:, :, 2]
    absX = np.abs(X)

    Nx = nrm[:, :, 0]
    Ny = nrm[:, :, 1]
    Nz = nrm[:, :, 2]
    n_len = np.maximum(np.sqrt(Nx * Nx + Ny * Ny + Nz * Nz), 1e-6)
    Nx /= n_len
    Ny /= n_len
    Nz /= n_len

    tag = np.rint(tag_buf[:, :, 0] * 10.0).astype(np.int32)
    valid = tag_buf[:, :, 1] > 0.5
    del pos, nrm, tag_buf

    ao_src = cache / "ao_raw.png"
    if not ao_src.exists():
        ao_src = out / "ju87d_camo_ao.png"
    if ao_src.exists():
        ao_img = Image.open(ao_src).convert("L").resize((W, H), Image.Resampling.BILINEAR)
        ao_4k = np.asarray(ao_img, dtype=np.float32) / 255.0
    else:
        ao_4k = np.ones((H, W), dtype=np.float32)

    # Part masks:
    # 0=fuselage, 1=wing/oil coolers, 2=fabric tail (rudder/elevators),
    # 3=spinner, 4=canopy frame, 5=double-wing flaps/ailerons, 6=gear spats/trousers/sirens,
    # 7=fin, 8=tailplane
    is_fuse = tag == 0
    is_wing = tag == 1
    is_tail_fab = tag == 2
    is_spinner = tag == 3
    is_canopy = tag == 4
    is_wing_ctrl = tag == 5
    is_gear = tag == 6
    is_fin = tag == 7
    is_tailplane = tag == 8

    is_wing_all = is_wing | is_wing_ctrl
    is_rudder = is_tail_fab & (absX < 0.16) & (Y < -6.80)
    is_elevator = is_tail_fab & ~is_rudder
    is_fin_all = is_fin | is_rudder
    is_fabric = is_tail_fab | is_wing_ctrl

    # Wing local chord fraction
    le_y = np.interp(absX, _WING_X, _WING_LE_Y).astype(np.float32)
    te_y = np.interp(absX, _WING_X, _WING_TE_Y).astype(np.float32)
    chord = np.maximum(le_y - te_y, 0.35)
    c_frac = np.clip((le_y - Y) / chord, 0.0, 1.0)

    # =========================================================================
    # 1. MULTI-SCALE 3D WORLD-SPACE NOISE
    # =========================================================================
    print("[ju87d-skin] Generating 3D world-space weathering & surface noise...")
    n_broad = value_noise_3d(X, Y, Z, 0.85, 701)
    n_mid = value_noise_3d(X, Y, Z, 3.2, 702)
    n_fine = value_noise_3d(X, Y, Z, 13.0, 703)
    n_micro = value_noise_3d(X, Y, Z, 42.0, 704)
    n_stream = value_noise_3d(X * 3.8, Y * 0.42, Z * 3.8, 2.2, 705)
    n_stream_fine = value_noise_3d(X * 7.2, Y * 0.72, Z * 7.2, 4.5, 706)

    # =========================================================================
    # 2. BASE RLM 70/71 SPLINTER + RLM 65 UNDERSIDES + EASTERN FRONT RLM 04 YELLOW
    # =========================================================================
    print("[ju87d-skin] Painting RLM 70/71 splinter, RLM 65 undersides & Eastern Front RLM 04 yellow...")

    fuse_y_stops = np.array([-6.6, -5.8, -5.0, -4.25, -3.5, -2.7, -1.8, -0.9, 0.0, 0.8, 1.6, 2.4, 3.0], dtype=np.float32)
    fuse_z_stops = np.array([-0.52, -0.18, 0.18, 0.50], dtype=np.float32)
    wing_x_stops = np.array([0.85, 1.50, 2.25, 3.10, 4.00, 4.95, 5.90, 6.75], dtype=np.float32)

    fuse_y_bins = np.searchsorted(fuse_y_stops, Y).astype(np.int32)
    fuse_z_bins = np.searchsorted(fuse_z_stops, Z).astype(np.int32)
    wing_x_bins = np.searchsorted(wing_x_stops, absX).astype(np.int32)
    wing_c_bins = np.searchsorted(np.array([0.22, 0.50, 0.76], dtype=np.float32), c_frac).astype(np.int32)

    side_sign = np.where(X >= 0.0, 1, 2)
    top_sign = np.where(Nz >= 0.0, 1, 2)
    panel_id = np.where(
        is_fuse,
        fuse_y_bins * 29 + fuse_z_bins * 11 + side_sign * 5,
        np.where(
            is_wing_all,
            wing_x_bins * 37 + wing_c_bins * 13 + side_sign * 7 + top_sign * 3 + tag * 41 + 200,
            fuse_y_bins * 19 + side_sign * 7 + tag * 43 + 500,
        ),
    )
    panel_hash = ((panel_id * 1103515245 + 12345) & 0x7FFF).astype(np.float32) / 32767.0
    panel_hash2 = (((panel_id + 31) * 214013 + 2531011) & 0x7FFF).astype(np.float32) / 32767.0

    panel_tone = 0.955 + 0.090 * panel_hash
    paint_grain = (
        0.968
        + 0.058 * (n_broad - 0.5)
        + 0.038 * (n_mid - 0.5)
        + 0.022 * (n_fine - 0.5)
        + 0.014 * (n_micro - 0.5)
    )

    plan_img = build_splinter_plan_mask()
    side_img = build_splinter_side_mask()
    splinter_plan = sample_2d(plan_img, X, Y, (-7.8, 7.8), (-7.8, 4.1))
    splinter_side = sample_2d(side_img, Y, Z, (-7.8, 4.0), (-2.3, 1.9))
    del plan_img, side_img

    side_blend = smoothstep(0.30, 0.65, np.abs(Nx))
    rlm70_w = np.where(
        is_fin_all | is_gear,
        splinter_side,
        np.where(
            is_fuse,
            splinter_plan * (1.0 - side_blend) + splinter_side * side_blend,
            splinter_plan,
        ),
    )
    del splinter_plan, splinter_side

    # Upper RLM 70/71 vs RLM 65 Hellblau underside demarcation:
    # - Fuselage: clean high-contrast side demarcation around lower-mid flank (Z ~ -0.34 nose -> -0.22 tail)
    fuse_demarc_z = -0.34 + 0.14 * np.clip((3.2 - Y) / 10.2, 0.0, 1.0) + 0.018 * (n_broad - 0.5)
    fuse_upper_m = smoothstep(-0.035, 0.035, Z - fuse_demarc_z) * smoothstep(-0.42, -0.08, Nz)
    # - Wings & tailplane: crisp LE/TE wrap
    wing_upper_m = smoothstep(-0.14, 0.14, Nz)
    # - Main gear trousers & spats: upper camo over RLM 65 inner/lower spat belly
    gear_upper_m = smoothstep(-0.08, 0.08, Z - (-1.78)) * smoothstep(-0.45, -0.08, Nz)
    # - Canopy frames & fin/rudder: 100% upper camo (canopy frames RLM 70)
    upper_camo_m = np.where(
        is_fin_all | is_canopy | is_spinner,
        1.0,
        np.where(
            is_fuse,
            fuse_upper_m,
            np.where(
                is_gear,
                gear_upper_m,
                wing_upper_m,
            ),
        ),
    ).astype(np.float32)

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

    # Canopy frames & spinner base painted deep RLM 70 Schwarzgrün
    upper_col = np.where((is_canopy | is_spinner)[:, :, None], col70, upper_col)

    belly_shade = np.clip(-Nz, 0.0, 1.0) * (0.12 + 0.18 * n_broad)
    rlm65_col = (
        COL_RLM65[None, None, :] * (1.0 - belly_shade[:, :, None])
        + COL_RLM65_SHADE[None, None, :] * belly_shade[:, :, None]
    ) * (panel_tone * paint_grain)[:, :, None]

    albedo = rlm65_col * (1.0 - upper_camo_m[:, :, None]) + upper_col * upper_camo_m[:, :, None]
    del col70, col71, upper_col, rlm65_col, sun_fade, belly_shade

    # --- Eastern Front Theatre Identification (RLM 04 Gelb) ---
    # 1. Rear fuselage Ostfront yellow theatre band (Y = -4.85 .. -4.25 m, full wrap!)
    ef_band = np.where(
        is_fuse,
        smoothstep(-4.87, -4.83, Y) * (1.0 - smoothstep(-4.27, -4.23, Y)),
        0.0,
    )
    # 2. Lower outer wingtips yellow Ostfront ID (|X| >= 5.95 m, lower wing surface!)
    ef_wingtip = np.where(
        is_wing_all & (Nz < -0.05),
        smoothstep(5.92, 5.98, absX) * smoothstep(-0.02, -0.25, Nz),
        0.0,
    )
    # 3. Lower chin radiator cowling Ostfront yellow band (Y >= 2.02 m, Z < -0.14 m)
    ef_chin = np.where(
        is_fuse,
        smoothstep(2.00, 2.04, Y) * (1.0 - smoothstep(-0.18, -0.12, Z)),
        0.0,
    )
    # 4. Spinner nose 1/3 yellow tip band (SG 2 Staffel ID)
    ef_spinner_tip = np.where(
        is_spinner,
        smoothstep(3.64, 3.66, Y),
        0.0,
    )
    yellow_id = np.clip(np.maximum.reduce([ef_band, ef_wingtip, ef_chin, ef_spinner_tip]), 0.0, 1.0)
    yellow_col = (
        COL_RLM04[None, None, :] * (0.85 + 0.15 * (1.0 - n_broad[:, :, None]))
        + COL_RLM04_FADE[None, None, :] * (0.15 * n_broad[:, :, None])
    ) * (0.94 + 0.08 * paint_grain)[:, :, None]
    albedo = albedo * (1.0 - yellow_id[:, :, None]) + yellow_col * yellow_id[:, :, None]
    del yellow_col

    # Subtle fabric warmth on control surfaces
    albedo = np.where(is_fabric[:, :, None], albedo * (0.96 + 0.05 * n_mid[:, :, None]), albedo)

    # =========================================================================
    # 3. SG 2 "IMMELMANN" (T6+CK) 4K MARKINGS, BALKENKREUZ & STENCILS
    #    ZERO BANNED TAIL EMBLEMS ANYWHERE!
    # =========================================================================
    print("[ju87d-skin] Painting Balkenkreuz, non-mirrored T6+CK codes, fin W.Nr. 130946 & stencils...")
    mark_grain = 0.94 + 0.10 * (n_mid[:, :, None] - 0.5) + 0.04 * (n_fine[:, :, None] - 0.5)

    # --- A. Wing Balkenkreuz (Upper & Lower Wings at |X| = 4.85 m, Y = -0.18 m) ---
    in_wing_bk = is_wing_all & (np.abs(Nz) > 0.45) & (absX > 4.05) & (absX < 5.65) & (Y > -0.95) & (Y < 0.58)
    bk_w_wing, bk_b_wing = balkenkreuz_masks(
        absX - 4.85, Y - (-0.18),
        outer_half=0.52, white_arm_half=0.125,
        inner_half=0.39, black_arm_half=0.072,
        aa=0.0045,
    )
    bk_w_wing = np.where(in_wing_bk, bk_w_wing, 0.0)
    bk_b_wing = np.where(in_wing_bk, bk_b_wing, 0.0)

    # --- B. Fuselage Balkenkreuz (Port & Starboard Flanks at Y = -3.12 m, Z = -0.04 m) ---
    fuse_flank_bk = is_fuse & (absX > 0.14) & (np.abs(Nx) > 0.45) & (Y > -3.55) & (Y < -2.68) & (Z > -0.45) & (Z < 0.36)
    bk_w_fuse, bk_b_fuse = balkenkreuz_masks(
        Y - (-3.12), Z - (-0.04),
        outer_half=0.31, white_arm_half=0.088,
        inner_half=0.24, black_arm_half=0.052,
        aa=0.0038,
    )
    bk_w_fuse = np.where(fuse_flank_bk, bk_w_fuse, 0.0)
    bk_b_fuse = np.where(fuse_flank_bk, bk_b_fuse, 0.0)

    # --- C. Non-Mirrored 'T6+CK' Verbandskennzeichen on BOTH Fuselage Flanks ---
    # Port (-X, Nx < 0): nose (+Y) is on LEFT, tail (-Y) is on RIGHT -> mirror_u = True!
    #   Left-to-right reads: 'T6' (forward: T=-2.26, 6=-2.56) + [cross -3.12] + 'CK' (aft: C=-3.68, K=-3.98)
    # Starboard (+X, Nx > 0): tail (-Y) is on LEFT, nose (+Y) is on RIGHT -> mirror_u = False!
    #   Left-to-right reads: 'T6' (aft: T=-3.98, 6=-3.68) + [cross -3.12] + 'CK' (forward: C=-2.56, K=-2.26)
    fuse_stbd_code = is_fuse & (X > 0.14) & (Nx > 0.45) & (Y > -4.22) & (Y < -1.95) & (Z > -0.45) & (Z < 0.36)
    fuse_port_code = is_fuse & (X < -0.14) & (Nx < -0.45) & (Y > -4.22) & (Y < -1.95) & (Z > -0.45) & (Z < 0.36)
    code_u_rng = (-4.25, -1.90)
    code_v_rng = (-0.45, 0.38)
    code_z = -0.04
    code_h = 0.36
    code_w = 0.23
    code_s = 0.058

    # Starboard (mirror_u=False)
    c_t6_s, o_t6_s = rasterize_lw_string("T6", [-3.98, -3.68], code_z, code_h, code_w, code_s, code_u_rng, code_v_rng, ppm=280, mirror_u=False, outline_m=0.011)
    c_c_s, o_c_s = rasterize_lw_string("C", [-2.56], code_z, code_h, code_w, code_s, code_u_rng, code_v_rng, ppm=280, mirror_u=False, outline_m=0.015)
    c_k_s, o_k_s = rasterize_lw_string("K", [-2.26], code_z, code_h, code_w, code_s, code_u_rng, code_v_rng, ppm=280, mirror_u=False, outline_m=0.011)

    # Port (mirror_u=True)
    c_t6_p, o_t6_p = rasterize_lw_string("T6", [-2.26, -2.56], code_z, code_h, code_w, code_s, code_u_rng, code_v_rng, ppm=280, mirror_u=True, outline_m=0.011)
    c_c_p, o_c_p = rasterize_lw_string("C", [-3.68], code_z, code_h, code_w, code_s, code_u_rng, code_v_rng, ppm=280, mirror_u=True, outline_m=0.015)
    c_k_p, o_k_p = rasterize_lw_string("K", [-3.98], code_z, code_h, code_w, code_s, code_u_rng, code_v_rng, ppm=280, mirror_u=True, outline_m=0.011)

    codes_black_core = np.maximum.reduce([
        np.where(fuse_stbd_code, sample_2d(c_t6_s, Y, Z, code_u_rng, code_v_rng), 0.0),
        np.where(fuse_stbd_code, sample_2d(c_k_s, Y, Z, code_u_rng, code_v_rng), 0.0),
        np.where(fuse_port_code, sample_2d(c_t6_p, Y, Z, code_u_rng, code_v_rng), 0.0),
        np.where(fuse_port_code, sample_2d(c_k_p, Y, Z, code_u_rng, code_v_rng), 0.0),
    ])
    codes_thin_white = np.maximum.reduce([
        np.where(fuse_stbd_code, sample_2d(o_t6_s, Y, Z, code_u_rng, code_v_rng), 0.0),
        np.where(fuse_stbd_code, sample_2d(o_k_s, Y, Z, code_u_rng, code_v_rng), 0.0),
        np.where(fuse_port_code, sample_2d(o_t6_p, Y, Z, code_u_rng, code_v_rng), 0.0),
        np.where(fuse_port_code, sample_2d(o_k_p, Y, Z, code_u_rng, code_v_rng), 0.0),
    ]) * 0.72
    code_c_red = np.maximum(
        np.where(fuse_stbd_code, sample_2d(c_c_s, Y, Z, code_u_rng, code_v_rng), 0.0),
        np.where(fuse_port_code, sample_2d(c_c_p, Y, Z, code_u_rng, code_v_rng), 0.0),
    )
    code_c_white_out = np.maximum(
        np.where(fuse_stbd_code, sample_2d(o_c_s, Y, Z, code_u_rng, code_v_rng), 0.0),
        np.where(fuse_port_code, sample_2d(o_c_p, Y, Z, code_u_rng, code_v_rng), 0.0),
    )
    del c_t6_s, o_t6_s, c_c_s, o_c_s, c_k_s, o_k_s, c_t6_p, o_t6_p, c_c_p, o_c_p, c_k_p, o_k_p

    # --- D. Non-Mirrored Werknummer '130946' on Upper Vertical Fin (ZERO banned emblems!) ---
    fin_stbd = is_fin_all & (Nx > 0.35) & (Z > 1.20) & (Z < 1.65) & (Y > -6.92) & (Y < -5.85)
    fin_port = is_fin_all & (Nx < -0.35) & (Z > 1.20) & (Z < 1.65) & (Y > -6.92) & (Y < -5.85)
    fin_u_rng = (-6.95, -5.85)
    fin_v_rng = (1.20, 1.65)
    wnr_ys_stbd = [-6.78, -6.68, -6.58, -6.48, -6.38, -6.28]
    wnr_ys_port = list(reversed(wnr_ys_stbd))
    wnr_s, _ = rasterize_lw_string("130946", wnr_ys_stbd, 1.44, 0.11, 0.062, 0.017, fin_u_rng, fin_v_rng, ppm=320, mirror_u=False)
    wnr_p, _ = rasterize_lw_string("130946", wnr_ys_port, 1.44, 0.11, 0.062, 0.017, fin_u_rng, fin_v_rng, ppm=320, mirror_u=True)
    fin_wnr_white = np.maximum(
        np.where(fin_stbd, sample_2d(wnr_s, Y, Z, fin_u_rng, fin_v_rng), 0.0),
        np.where(fin_port, sample_2d(wnr_p, Y, Z, fin_u_rng, fin_v_rng), 0.0),
    ) * 0.85
    del wnr_s, wnr_p

    # --- E. Wing-Root Non-Skid Walkways, Red "NICHT BETRETEN" Boundary & Fuel Triangles ---
    wing_walk_m = np.where(
        is_wing & (Nz > 0.55) & (absX > 0.48) & (absX < 1.18) & (c_frac > 0.28) & (c_frac < 0.82),
        1.0,
        0.0,
    ).astype(np.float32)
    walk_edge = np.minimum(
        np.abs(absX - 1.18) + np.where((c_frac >= 0.26) & (c_frac <= 0.84), 0.0, 1.0),
        np.minimum(np.abs(c_frac - 0.28), np.abs(c_frac - 0.82)) * chord + np.where((absX >= 0.46) & (absX <= 1.20), 0.0, 1.0),
    )
    dash = (np.sin((Y + absX) * 42.0) > -0.15).astype(np.float32)
    walk_red_line = np.where(
        is_wing & (Nz > 0.55),
        (1.0 - smoothstep(0.008, 0.014, walk_edge)) * dash * 0.85,
        0.0,
    )

    # Yellow B4/87 octane fuel triangle stencil on starboard/port inner wing
    fx_d = absX - 1.72
    fy_d = Y - (-0.15)
    tri_m = (fy_d > -0.05) & (fy_d < 0.06) & (np.abs(fx_d) < (0.06 - fy_d) * 0.62)
    fuel_tri = np.where(is_wing & (Nz > 0.55) & tri_m, 0.90, 0.0).astype(np.float32)

    # Composite markings
    white_under = np.clip(np.maximum.reduce([bk_w_wing, bk_w_fuse, codes_thin_white, code_c_white_out, fin_wnr_white]), 0.0, 1.0)
    black_mid = np.clip(np.maximum.reduce([bk_b_wing, bk_b_fuse, codes_black_core]), 0.0, 1.0)

    albedo = albedo * (1.0 - white_under[:, :, None]) + (COL_WHITE[None, None, :] * mark_grain) * white_under[:, :, None]
    albedo = albedo * (1.0 - black_mid[:, :, None]) + (COL_BLACK[None, None, :] * mark_grain) * black_mid[:, :, None]
    albedo = albedo * (1.0 - code_c_red[:, :, None]) + (COL_STAFFEL_RED[None, None, :] * mark_grain) * code_c_red[:, :, None]

    walk_col = albedo * 0.45 + COL_WALKWAY[None, None, :] * (0.50 + 0.14 * n_fine[:, :, None])
    albedo = albedo * (1.0 - wing_walk_m[:, :, None]) + walk_col * wing_walk_m[:, :, None]
    albedo = albedo * (1.0 - walk_red_line[:, :, None]) + COL_STENCIL_RED[None, None, :] * walk_red_line[:, :, None]
    albedo = albedo * (1.0 - fuel_tri[:, :, None]) + COL_RLM04[None, None, :] * fuel_tri[:, :, None]

    marking_mask = np.clip(white_under + black_mid + code_c_red + walk_red_line + fuel_tri + yellow_id * 0.4, 0.0, 1.0)
    del bk_w_wing, bk_b_wing, bk_w_fuse, bk_b_fuse, codes_black_core, codes_thin_white
    del code_c_red, code_c_white_out, fin_wnr_white, white_under, black_mid

    # =========================================================================
    # 4. 4K PHYSICAL RELIEF: PANEL SEAMS, RIVETS, DZUS FASTENERS & FABRIC RIBS
    # =========================================================================
    print("[ju87d-skin] Synthesizing 4K panel seams, flush rivets, Dzus latches & fabric ribs...")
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

    # Fuselage circumferential frames & Jumo 211J cowling panels
    for fy in fuse_y_stops:
        ew = 0.55 if fy > 0.6 else 0.18
        add_groove(np.abs(Y - float(fy)), is_fuse, 0.0034, 0.48, 0.30, edge_wear=ew)
    for fz in fuse_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fuse & (Y > -6.7) & (Y < 3.2), 0.0032, 0.38, 0.24, edge_wear=0.22)

    # Wing main/rear spars, gull-knuckle splice (|X|=1.50 m), and rib lines
    for cf_s, dep in ((0.24, 0.48), (0.54, 0.40), (0.78, 0.52)):
        add_groove(np.abs(c_frac - cf_s) * chord, is_wing & (absX > 0.55) & (absX < 7.30), 0.0036, dep, 0.28, edge_wear=0.28)
    add_groove(np.abs(absX - 1.50), is_wing & (c_frac > 0.04) & (c_frac < 0.96), 0.0052, 0.60, 0.38, edge_wear=0.52)
    for wx in wing_x_stops:
        add_groove(np.abs(absX - float(wx)), is_wing & (c_frac > 0.05) & (c_frac < 0.95), 0.0032, 0.36, 0.22, edge_wear=0.20)

    # Wheel spat & trouser longitudinal clamshell seam
    add_groove(np.abs(absX - 1.50), is_gear, 0.0040, 0.50, 0.34, edge_wear=0.45)
    add_groove(np.abs(Z - (-1.42)), is_gear, 0.0042, 0.54, 0.36, edge_wear=0.40)

    # Horizontal tailplane, fin & rudder seams + rudder trim tab
    for tx in (0.75, 1.50, 2.15):
        add_groove(np.abs(absX - tx), is_tailplane | is_elevator, 0.0032, 0.36, 0.22)
    add_groove(np.abs(Y - (-6.35)), is_tailplane, 0.0034, 0.40, 0.24)
    for fz in (0.65, 1.05, 1.45):
        add_groove(np.abs(Z - fz), is_fin_all, 0.0032, 0.38, 0.22)

    # Doped-fabric rib-stitching scallops on Junkers double-wing flaps/ailerons, elevators & rudder
    height[:] += np.where(is_wing_ctrl, np.cos(absX * 26.0) * 0.088, 0.0)
    height[:] += np.where(is_elevator, np.cos(absX * 28.0) * 0.084, 0.0)
    height[:] += np.where(is_rudder, np.cos(Z * 26.0) * 0.084, 0.0)

    # Flush rivet rows along fuselage & wing spars
    riv_y = np.abs(((Y + 0.036) % 0.072) - 0.036)
    riv_x = np.abs(((absX + 0.040) % 0.080) - 0.040)
    riv_fuse_d = np.full((H, W), 1.0, dtype=np.float32)
    for rz in fuse_z_stops:
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Z - float(rz)) - 0.018, riv_y))
    riv_fuse = np.where(is_fuse, 1.0 - smoothstep(0.0038, 0.0072, riv_fuse_d), 0.0)

    riv_wing_d = np.minimum(
        np.hypot(np.abs((c_frac - 0.24) * chord) - 0.019, riv_x),
        np.hypot(np.abs((c_frac - 0.78) * chord) - 0.019, riv_x),
    )
    riv_wing = np.where(is_wing, 1.0 - smoothstep(0.0038, 0.0072, riv_wing_d), 0.0)

    riv_all = np.maximum(riv_fuse, riv_wing)
    height[:] -= riv_all * 0.14
    cavity[:] *= 1.0 - riv_all * 0.11

    # Stressed-skin oil-canning relief
    oil_can = (
        np.sin(Y * 5.8 + n_broad * 3.0) * np.sin((absX + Z) * 6.2 + n_mid * 2.4) * 0.046
        + (n_mid - 0.5) * 0.030
        + (n_micro - 0.5) * 0.014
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
    # 5. PBR ORM + JUMO 211J EXHAUST SOOT, OIL & EASTERN FRONT MUD WEATHERING
    # =========================================================================
    print("[ju87d-skin] Computing PBR ORM, Jumo 211J exhaust soot, oil & steppe mud weathering...")

    base_rough = (
        0.56
        + 0.14 * upper_camo_m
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

    # --- A. Heavy Jumo 211J Exhaust Soot Plumes (exiting Y = +3.05..+1.70, Z = -0.07) ---
    y_ex = 3.05
    d_aft = np.clip(y_ex - Y, 0.0, 5.20)
    turb = 0.74 + 0.44 * n_stream + 0.18 * (n_fine - 0.5)
    sig_z = 0.18 + 0.22 * (d_aft / 4.80)
    trail = smoothstep(0.0, 0.25, d_aft) * (1.0 - smoothstep(2.20, 5.00, d_aft))
    z_plume = -0.07 - 0.12 * (d_aft / 4.50)

    flank_ex = is_fuse & (Y < y_ex + 0.10) & (Y > y_ex - 5.10) & (np.abs(Nx) > 0.30)
    soot_core = np.where(flank_ex, np.exp(-(((Z - z_plume) / sig_z) ** 2)) * trail * turb * 0.84, 0.0)
    soot_halo = np.where(flank_ex, np.exp(-(((Z - z_plume) / (sig_z * 1.95)) ** 2)) * trail * (0.70 + 0.30 * n_broad) * 0.56, 0.0)
    soot_lead = np.where(
        flank_ex,
        np.exp(-(((Z - z_plume) / (sig_z * 0.46)) ** 2)) * smoothstep(0.0, 0.18, d_aft) * (1.0 - smoothstep(1.30, 3.00, d_aft)) * 0.32,
        0.0,
    )
    soot_core = np.clip(soot_core, 0.0, 0.84)
    soot_halo = np.clip(soot_halo, 0.0, 0.60)
    soot_lead = np.clip(soot_lead, 0.0, 0.34)

    albedo = albedo * (1.0 - soot_halo[:, :, None]) + COL_SOOT_BROWN[None, None, :] * soot_halo[:, :, None]
    albedo = albedo * (1.0 - soot_core[:, :, None]) + COL_SOOT_DARK[None, None, :] * soot_core[:, :, None]
    albedo = albedo * (1.0 - soot_lead[:, :, None]) + COL_SOOT_LEAD[None, None, :] * soot_lead[:, :, None]
    roughness = roughness * (1.0 - soot_core) + np.maximum(roughness, 0.88 + 0.06 * soot_core) * soot_core
    metallic *= 1.0 - 0.85 * soot_core

    # --- B. Oil/Glycol Streaks Along Belly & Chin Radiator ---
    oil_streaks = smoothstep(0.46, 0.74, 0.58 * n_stream + 0.42 * n_stream_fine)
    oil_belly = np.where(is_fuse & (Nz < -0.40) & (Y > -4.8) & (Y < 2.6), oil_streaks * 0.42, 0.0)
    oil_wing = np.where(is_wing & (Nz < -0.35) & (absX < 1.65) & (Y < 0.5), oil_streaks * 0.28, 0.0)
    oil_w = np.maximum(oil_belly, oil_wing)
    albedo = albedo * (1.0 - oil_w[:, :, None]) + COL_OIL[None, None, :] * oil_w[:, :, None]
    roughness = roughness * (1.0 - oil_w) + 0.24 * oil_w

    # --- C. Eastern Front Steppe Mud/Dust on Wheel Spats & Lower Gull Wing ---
    mud_spat = np.where(
        is_gear,
        smoothstep(-1.30, -1.90, Z) * smoothstep(0.32, 0.74, 0.55 * n_mid + 0.45 * n_fine) * 0.58,
        0.0,
    )
    mud_wing = np.where(
        is_wing & (Nz < -0.35) & (np.abs(absX - 1.50) < 0.75) & (Y < 0.45),
        smoothstep(0.42, 0.78, 0.60 * n_stream + 0.40 * n_fine) * 0.34,
        0.0,
    )
    mud_walk = np.where(wing_walk_m > 0.25, np.clip((0.40 + 0.60 * n_mid) * 0.32, 0.0, 0.36), 0.0)
    mud_w = np.maximum.reduce([mud_spat, mud_wing, mud_walk])
    albedo = albedo * (1.0 - mud_w[:, :, None]) + COL_MUD[None, None, :] * mud_w[:, :, None]
    roughness = np.clip(roughness + 0.14 * mud_w, 0.22, 0.96)

    # --- D. Bare Duralumin Micro-Chipping on Leading Edges, Walkways & Cowling Latches ---
    chip_grain = 0.38 * n_fine + 0.62 * n_micro
    chip_cluster = smoothstep(0.48, 0.78, 0.65 * n_mid + 0.35 * n_broad)
    le_wear = np.where(is_wing & (c_frac < 0.055), smoothstep(0.055, 0.015, c_frac) * 0.48, 0.0)
    paint_chips = np.where(
        (~is_fabric) & ((wear_edge_prox > 0.14) | (le_wear > 0.12) | (wing_walk_m > 0.30)),
        smoothstep(0.66, 0.79, chip_grain + 0.06 * np.maximum(wear_edge_prox, le_wear)) * chip_cluster * 0.52,
        0.0,
    )
    albedo = albedo * (1.0 - paint_chips[:, :, None]) + COL_ALCLAD_CHIP[None, None, :] * paint_chips[:, :, None]
    metallic = np.clip(metallic + 0.80 * paint_chips, 0.0, 0.86)
    roughness = roughness * (1.0 - paint_chips) + 0.28 * paint_chips

    # --- E. Panel-Line Cavity & Cycles AO Darkening ---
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
    print("[ju87d-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "ju87d_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "ju87d_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS).save(
        out / "ju87d_camo_orm.png", optimize=True
    )
    Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    ).save(out / "ju87d_camo_ao.png", optimize=True)

    upper_wing = is_wing & (Nz > 0.5) & valid
    lower_wing = is_wing & (Nz < -0.5) & valid
    print(
        f"  [stats] upper-wing rough: {roughness[upper_wing].mean():.3f} "
        f"(metallic {metallic[upper_wing].mean():.3f}), "
        f"lower-wing rough: {roughness[lower_wing].mean():.3f}, "
        f"soot max: {soot_core.max():.2f}, mud max: {mud_w.max():.2f}"
    )
    for fn in (
        "ju87d_paint_albedo.png",
        "ju87d_camo_normal.png",
        "ju87d_camo_orm.png",
        "ju87d_camo_ao.png",
    ):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_ju87d_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
