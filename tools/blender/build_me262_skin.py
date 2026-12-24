"""4K photoreal PBR surface & paint synthesizer for the Messerschmitt Me 262 A-1a.

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`me262_camo_ao.png`) baked by `build_me262.py` and writes:

    <texture_dir>/me262_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/me262_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/me262_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/me262_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity:
    Messerschmitt Me 262 A-1a Schwalbe, W.Nr. 500071 "White 3", 9./JG 7,
    Fürstenfeldbruck, April 1945 (zero swastikas per repo rule).
    Late-war Luftwaffe jet fighter finish: RLM 81 Braunviolett / RLM 82 Hellgrün
    upper camouflage over RLM 76 Lichtblau sides & undersides with wavy Regensburg
    demarcation and sprayed fuselage/fin mottle, late-war puttied wing seams and
    unpainted Alclad underside panels, 9./JG 7 blue/red Defence of the Reich
    tail band, White 3 tactical code, Balkenkreuze, fin W.Nr. 500071, J2/B4 fuel
    triangles, Nicht betreten walkways, Jumo 004B heat tint & kerosene soot,
    4x MK 108 nose cannon cordite, flush rivets, panel seams, and oil-canning.

Usage:
    python3 tools/blender/build_me262_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated 1945 Luftwaffe RLM colours (sRGB 0..1, daylight-calibrated)
# ---------------------------------------------------------------------------

COL_RLM81 = np.array([72, 60, 46], dtype=np.float32) / 255.0        # RLM 81 Braunviolett (olive-brown)
COL_RLM82 = np.array([74, 92, 52], dtype=np.float32) / 255.0        # RLM 82 Hellgrün (bright green)
COL_RLM76 = np.array([154, 168, 173], dtype=np.float32) / 255.0     # RLM 76 Lichtblau
COL_RLM02 = np.array([104, 106, 86], dtype=np.float32) / 255.0      # RLM 02 Grau primer / wells
COL_RLM04 = np.array([196, 152, 36], dtype=np.float32) / 255.0      # RLM 04 Gelb (J2 / B4 triangles)
COL_PUTTY = np.array([170, 173, 162], dtype=np.float32) / 255.0     # Late-war puttied wing seam primer
COL_JG7_BLUE = np.array([34, 72, 134], dtype=np.float32) / 255.0    # 9./JG 7 tail band blue
COL_JG7_RED = np.array([150, 38, 34], dtype=np.float32) / 255.0     # 9./JG 7 tail band red
COL_LW_WHITE = np.array([204, 202, 194], dtype=np.float32) / 255.0  # Aged matte off-white insignia
COL_LW_BLACK = np.array([26, 27, 28], dtype=np.float32) / 255.0     # Matte Luftwaffe black
COL_LW_RED = np.array([138, 42, 36], dtype=np.float32) / 255.0      # Stencil red
COL_ALUMINIUM = np.array([158, 164, 168], dtype=np.float32) / 255.0 # Bare Alclad sheet metal
COL_CHALK = np.array([150, 148, 142], dtype=np.float32) / 255.0     # Sun-chalked matte veil
COL_SOOT_DARK = np.array([22, 21, 20], dtype=np.float32) / 255.0    # Charcoal Jumo / MK 108 soot
COL_SOOT_BROWN = np.array([46, 37, 29], dtype=np.float32) / 255.0   # Warm burnt kerosene halo
COL_HEAT_BLUE = np.array([62, 66, 84], dtype=np.float32) / 255.0    # Jumo 004 heat-tempered steel
COL_OIL = np.array([24, 20, 16], dtype=np.float32) / 255.0          # Hydraulic & turbine oil
COL_DIRT = np.array([86, 78, 62], dtype=np.float32) / 255.0         # Airfield dust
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

    if ch == "0":
        c = s * 0.65
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, y1 - s], fill=0)
    elif ch == "1":
        xm = 0.5 * (x0 + x1)
        rect(xm - s * 0.5, y0, xm + s * 0.5, y1)
        poly([(xm - s * 0.5, y0), (xm + s * 0.2, y0), (x0, y0 + h * 0.24), (x0, y0 + h * 0.36)])
        rect(x0 + w * 0.15, y1 - s, x1 - w * 0.15, y1)
    elif ch == "3":
        c = s * 0.6
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.4), (x1 - c * 0.5, ym),
            (x1, ym + c * 0.4), (x1, y1 - c), (x1 - c, y1), (x0, y1),
            (x0, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.45),
            (x0 + w * 0.28, ym + s * 0.45), (x0 + w * 0.28, ym - s * 0.45),
            (x1 - s, ym - s * 0.45), (x1 - s, y0 + s), (x0, y0 + s),
        ])
    elif ch == "5":
        c = s * 0.6
        rect(x0, y0, x1, y0 + s)
        rect(x0, y0, x0 + s, ym + s * 0.3)
        poly([
            (x0, ym - s * 0.5), (x1 - c, ym - s * 0.5), (x1, ym - s * 0.5 + c),
            (x1, y1 - c), (x1 - c, y1), (x0, y1),
            (x0, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.5), (x0, ym + s * 0.5),
        ])
    elif ch == "7":
        rect(x0, y0, x1, y0 + s)
        poly([(x1 - s, y0), (x1, y0 + s * 0.4), (x0 + w * 0.36, y1), (x0 + w * 0.36 - s, y1)])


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


def build_splinter_plan_mask(u_range=(-6.6, 6.6), v_range=(-6.8, 4.2), ppm=160) -> np.ndarray:
    """RLM 81 Braunviolett angular splinter segments over RLM 82 Hellgrün in plan view."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)

    def poly_m(pts):
        px = [((x - u0) * ppm, (v1 - y) * ppm) for x, y in pts]
        draw.polygon(px, fill=255)

    # Authentic 1945 Messerschmitt Regensburg/Obertraubling splinter pattern (W.Nr. 500071)
    # Starboard wing panels
    poly_m([(0.55, 1.35), (2.45, 0.70), (2.25, -1.75), (0.60, -1.75)])
    poly_m([(3.35, 0.30), (5.80, -0.55), (5.65, -1.80), (3.65, -1.75)])
    # Port wing panels
    poly_m([(-0.55, 1.25), (-2.15, 0.75), (-2.05, -1.75), (-0.60, -1.75)])
    poly_m([(-3.00, 0.45), (-5.20, -0.35), (-5.10, -1.80), (-3.30, -1.75)])
    poly_m([(-5.75, -0.50), (-6.45, -0.75), (-6.45, -1.75), (-5.85, -1.75)])
    # Nose upper deck & aft fuselage spine
    poly_m([(-0.55, 4.05), (0.55, 4.05), (0.55, 2.25), (0.10, 1.95), (-0.55, 2.55)])
    poly_m([(-0.55, 1.20), (0.55, 1.20), (0.55, 0.25), (-0.55, 0.25)])
    poly_m([(-0.45, -1.35), (0.45, -1.35), (0.40, -3.40), (-0.40, -3.40)])
    # Tailplane port/starboard angular patches
    poly_m([(-0.10, -4.65), (-1.95, -5.05), (-1.95, -6.30), (-0.10, -6.30)])
    poly_m([(0.70, -4.75), (1.95, -5.20), (1.95, -6.30), (0.85, -6.30)])
    # Nacelle upper shells (staggered)
    poly_m([(1.70, 2.00), (2.75, 2.00), (2.75, 0.35), (1.70, 0.65)])
    poly_m([(-1.70, 1.35), (-2.75, 1.35), (-2.75, -0.45), (-1.70, -0.15)])

    img = img.filter(ImageFilter.GaussianBlur(0.032 * ppm))
    return np.asarray(img, dtype=np.float32) / 255.0


def build_side_camo_masks(side: int, u_range=(-6.8, 4.2), v_range=(-1.2, 2.0), ppm=180) -> tuple[np.ndarray, np.ndarray]:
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

    # Wavy late-war Regensburg demarcation (high nose/chin curve dipping along mid fuselage)
    if side > 0:
        poly(d82, [(4.1, -0.15), (3.1, -0.28), (2.1, -0.24), (1.0, -0.34), (-0.5, -0.22), (-1.9, -0.32), (-3.3, -0.20), (-4.8, -0.24), (-6.7, -0.18), (-6.7, 2.0), (4.1, 2.0)])
        poly(d81, [(4.1, -0.15), (2.25, -0.24), (1.95, 2.0), (4.1, 2.0)])
        poly(d81, [(1.15, -0.34), (-1.20, -0.24), (-1.60, 2.0), (1.20, 2.0)])
        poly(d81, [(-2.40, -0.26), (-3.55, -0.20), (-3.55, 2.0), (-2.30, 2.0)])
        poly(d81, [(-4.80, -0.24), (-6.70, -0.18), (-6.70, 2.0), (-4.90, 2.0)])
    else:
        poly(d82, [(4.1, -0.15), (3.2, -0.26), (2.0, -0.22), (0.9, -0.32), (-0.6, -0.24), (-2.0, -0.30), (-3.4, -0.18), (-4.9, -0.22), (-6.7, -0.18), (-6.7, 2.0), (4.1, 2.0)])
        poly(d81, [(4.1, -0.15), (2.50, -0.24), (2.15, 2.0), (4.1, 2.0)])
        poly(d81, [(1.25, -0.32), (-1.05, -0.24), (-1.45, 2.0), (1.25, 2.0)])
        poly(d81, [(-2.50, -0.25), (-3.55, -0.18), (-3.55, 2.0), (-2.40, 2.0)])
        poly(d81, [(-4.90, -0.22), (-6.70, -0.18), (-6.70, 2.0), (-5.00, 2.0)])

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
# Me 262 A-1a 18.5-deg swept wing chord helper (matched to shifted mgg8 wing)
# ---------------------------------------------------------------------------


def wing_le_te(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Analytical fit to shifted mgg8 Me 262 A-1a wing LE and TE Y (metres)."""
    le_y = 1.230 - 0.333 * np.maximum(0.0, abs_x)
    te_y = -1.660 - 0.008 * np.maximum(0.0, abs_x)
    tip_t = np.clip((abs_x - 5.95) / 0.36, 0.0, 0.99)
    tip_pull = 0.20 * tip_t * tip_t
    le_y -= tip_pull
    te_y += tip_pull * 0.65
    return le_y, te_y


# ---------------------------------------------------------------------------
# Main 4K photoreal skin synthesizer
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, texture_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("[me262-skin] Loading 4K baked geometry buffers...")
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
    # Tags: 0=fuselage, 1=wing/fillet/details, 2=tailplane/fin,
    #       3=nacelles, 4=canopy_frame, 5=flap/aileron/elevator/rudder, 6=gear_door
    del pos, nrm, tag_raw, nlen

    raw_ao_path = cache / "ao_raw.png"
    ao_path = out / "me262_camo_ao.png"
    src_ao = raw_ao_path if raw_ao_path.exists() else ao_path
    if src_ao.exists():
        ao_2k = np.asarray(Image.open(src_ao).convert("L"), dtype=np.float32) / 255.0
        ao_4k = np.asarray(
            Image.fromarray((ao_2k * 255.0).astype(np.uint8)).resize((W, H), Image.Resampling.BILINEAR),
            dtype=np.float32,
        ) / 255.0
    else:
        ao_4k = np.ones((H, W), dtype=np.float32)

    print("[me262-skin] Generating multi-scale 3D noise & late-war mottle fields...")
    n_broad = value_noise_3d(X, Y, Z, 1.35, 3101)
    n_mid = value_noise_3d(X, Y, Z, 5.2, 3202)
    n_fine = value_noise_3d(X, Y, Z, 28.0, 3303)
    n_micro = value_noise_3d(X, Y, Z, 118.0, 3404)
    n_ultra = value_noise_3d(X, Y, Z, 290.0, 3606)
    n_stream = value_noise_3d(X * 6.8, Y * 0.55, Z * 6.8, 2.1, 3707)
    n_stream_fine = value_noise_3d(X * 14.5, Y * 1.15, Z * 14.5, 2.3, 3808)

    # Sprayed Luftwaffe mottle fields on fuselage sides & vertical fin
    m_82_a = value_noise_3d(X * 1.1, Y * 2.5, Z * 3.1, 1.9, 4001)
    m_82_b = value_noise_3d(X * 1.3, Y * 3.9, Z * 4.5, 2.7, 4002)
    m_81_a = value_noise_3d(X * 1.2, Y * 2.8, Z * 3.5, 2.1, 4003)
    m_81_b = value_noise_3d(X * 1.4, Y * 4.3, Z * 4.9, 3.0, 4004)
    m_cluster = value_noise_3d(X, Y * 0.65, Z * 1.1, 1.05, 4005)

    # =========================================================================
    # 1. CAMOUFLAGE BASE (RLM 81/82 upper splinter over RLM 76 + Alclad belly)
    # =========================================================================
    print("[me262-skin] Painting RLM 81/82/76 camouflage, JG 7 band, White 3 & W.Nr. 500071...")
    plan_u, plan_v = (-6.6, 6.6), (-6.8, 4.2)
    side_u, side_v = (-6.8, 4.2), (-1.2, 2.0)
    splinter_plan = build_splinter_plan_mask(plan_u, plan_v)
    s82_stbd, s81_stbd = build_side_camo_masks(+1, side_u, side_v)
    s82_port, s81_port = build_side_camo_masks(-1, side_u, side_v)

    p_81_plan = sample_2d(splinter_plan, X, Y, plan_u, plan_v)
    side_82 = np.where(X >= 0.0, sample_2d(s82_stbd, Y, Z, side_u, side_v), sample_2d(s82_port, Y, Z, side_u, side_v))
    side_81 = np.where(X >= 0.0, sample_2d(s81_stbd, Y, Z, side_u, side_v), sample_2d(s81_port, Y, Z, side_u, side_v))

    is_fin = ((tag == 2) | (tag == 5)) & (absX < 0.14) & (Y < -4.20)
    is_tailplane = ((tag == 2) | (tag == 5)) & ~is_fin & (Y < -4.20)
    is_fuse_or_fin = (tag == 0) | is_fin
    is_wing_or_tail = (tag == 1) | ((tag == 5) & ~is_fin) | is_tailplane
    is_nacelle = (tag == 3)

    # Start from RLM 76 Lichtblau everywhere
    albedo = np.broadcast_to(COL_RLM76, (H, W, 3)).copy()

    # Late-war unpainted bare Alclad underside panels (authentic SC 196211 / late production block):
    # Aft fuselage belly + inboard lower wing/nacelle lower cowls keep natural duralumin panels
    alclad_belly = (tag == 0) & (Nz < -0.28) & (Y > -3.40) & (Y < -0.60) & (absX < 0.56)
    alclad_wing = (tag == 1) & (Nz < -0.50) & (absX > 0.90) & (absX < 3.60) & (Y > -1.45) & (Y < -0.20)
    alclad_mask = np.where(alclad_belly | alclad_wing, 0.86, 0.0)
    albedo = albedo * (1.0 - alclad_mask[:, :, None]) + COL_ALUMINIUM * alclad_mask[:, :, None]

    # Fuselage & fin sprayed RLM 81/82 mottle over RLM 76 sides
    fuse_mottle_env = np.where(
        is_fuse_or_fin & (np.abs(Nx) > 0.28) & (Y < 3.45),
        smoothstep(-0.55, -0.10, Z) * (1.0 - smoothstep(0.15, 0.45, Z) * 0.45),
        0.0,
    )
    fin_mottle_boost = np.where(is_fin, 0.20, 0.0)
    mottle_82 = smoothstep(0.56, 0.72, m_82_a * 0.62 + m_82_b * 0.38 + 0.12 * m_cluster + fin_mottle_boost)
    mottle_81 = smoothstep(0.60, 0.76, m_81_a * 0.60 + m_81_b * 0.40 + 0.10 * m_cluster + fin_mottle_boost)

    m82_w = fuse_mottle_env * mottle_82 * 0.76
    m81_w = fuse_mottle_env * mottle_81 * 0.72
    albedo = albedo * (1.0 - m82_w[:, :, None]) + COL_RLM82 * m82_w[:, :, None]
    albedo = albedo * (1.0 - m81_w[:, :, None]) + COL_RLM81 * m81_w[:, :, None]

    # Upper fuselage spine, upper wing/tailplane, and upper nacelle RLM 82/81
    upper_fuse_w = np.where(
        is_fuse_or_fin,
        np.clip(np.maximum(side_82, smoothstep(0.15, 0.48, Nz)), 0.0, 1.0),
        0.0,
    )
    upper_fuse_w = np.where(is_fuse_or_fin & (Z < -0.38) & (Nz < 0.10), 0.0, upper_fuse_w)
    # Keep vertical fin & rudder sides RLM 76 + soft mottle so W.Nr. 500071 reads crisply
    upper_fuse_w = np.where(is_fin, side_82 * 0.34, upper_fuse_w)

    upper_wing_w = np.where(is_wing_or_tail, smoothstep(-0.08, 0.22, Nz), 0.0)
    # Nacelle upper camouflage with wavy RLM 76 lower demarcation around Z ≈ -0.88
    nacelle_demarc = -0.88 + 0.055 * np.sin(Y * 2.8 + np.sign(X) * 0.7)
    upper_nac_w = np.where(is_nacelle, smoothstep(nacelle_demarc - 0.06, nacelle_demarc + 0.06, Z), 0.0)

    upper_w = np.where(tag == 6, 0.0, np.maximum.reduce([upper_fuse_w, upper_wing_w, upper_nac_w]))
    upper_81 = np.where(is_fuse_or_fin & (np.abs(Nx) > 0.45), side_81, p_81_plan)
    upper_col = COL_RLM82 * (1.0 - upper_81[:, :, None]) + COL_RLM81 * upper_81[:, :, None]
    albedo = albedo * (1.0 - upper_w[:, :, None]) + upper_col * upper_w[:, :, None]

    # Canopy frames (tag == 4): RLM 81/82 dark olive-grey exterior framing
    canopy_frame_col = COL_RLM81 * 0.65 + COL_RLM82 * 0.35
    albedo = np.where((tag == 4)[:, :, None], canopy_frame_col, albedo)

    # Landing gear bay doors (tag == 6): inner face RLM 02 Grau primer, outer face weathered belly RLM 76
    # with subtle flank mottle so NoseGearDoor & main doors blend naturally into the mottled underside!
    is_door = (tag == 6)
    door_inner = is_door & ((X * Nx) < -0.15)
    door_outer = is_door & ~door_inner
    door_mottle = smoothstep(0.55, 0.75, m_81_a * 0.6 + m_82_a * 0.4) * 0.32
    door_outer_col = COL_RLM76 * (0.90 - door_mottle[:, :, None] * 0.45) + COL_RLM81 * (door_mottle[:, :, None] * 0.45)
    albedo = np.where(door_outer[:, :, None], door_outer_col, albedo)
    albedo = np.where(door_inner[:, :, None], COL_RLM02 * (0.82 + 0.16 * n_mid[:, :, None]), albedo)

    # Wing chord helpers
    le_y, te_y = wing_le_te(absX)
    chord = np.maximum(0.15, le_y - te_y)
    c_frac = (le_y - Y) / chord
    is_wing = (tag == 1) & (absX > 0.65) & (Y > -2.00) & (Y < 1.30)

    # =========================================================================
    # 2. NATIONAL INSIGNIA, 9./JG 7 TAIL BAND, WHITE 3, W.NR. 500071 & STENCILS
    #    Zero swastikas per repo rule!
    # =========================================================================
    marking_mask = np.zeros((H, W), dtype=np.float32)

    def paint_rect(u_c, v_c, hu, hv, u_coord, v_coord, col, mask_cond, soft=0.004):
        nonlocal albedo, marking_mask
        d = np.maximum(np.abs(u_coord - u_c) - hu, np.abs(v_coord - v_c) - hv)
        w = np.where(mask_cond, 1.0 - smoothstep(-soft, soft, d), 0.0)
        albedo = albedo * (1.0 - w[:, :, None]) + col * w[:, :, None]
        marking_mask = np.maximum(marking_mask, w)

    def paint_balkenkreuz(u_c, v_c, size_m, u_coord, v_coord, mask_cond, white_outline_only=False):
        arm_len = size_m * 0.50
        white_half_w = size_m * 0.145
        black_half_w = size_m * 0.068
        paint_rect(u_c, v_c, arm_len, white_half_w, u_coord, v_coord, COL_LW_WHITE, mask_cond)
        paint_rect(u_c, v_c, white_half_w, arm_len, u_coord, v_coord, COL_LW_WHITE, mask_cond)
        if white_outline_only:
            # Late-war simplified open white outline cross on upper wings (W.Nr. 500071)
            inner_len = arm_len * 0.92
            paint_rect(u_c, v_c, inner_len, black_half_w * 1.15, u_coord, v_coord, COL_RLM82 * 0.9 + COL_RLM81 * 0.1, mask_cond)
            paint_rect(u_c, v_c, black_half_w * 1.15, inner_len, u_coord, v_coord, COL_RLM82 * 0.9 + COL_RLM81 * 0.1, mask_cond)
        else:
            paint_rect(u_c, v_c, arm_len, black_half_w, u_coord, v_coord, COL_LW_BLACK, mask_cond)
            paint_rect(u_c, v_c, black_half_w, arm_len, u_coord, v_coord, COL_LW_BLACK, mask_cond)

    # 9./JG 7 blue/red Defence of the Reich rear fuselage band (Y in [-4.50, -3.70])
    # Forward half blue (-4.10..-3.70), aft half red (-4.50..-4.10) wrapping around fuselage
    jg7_band_blue = (tag == 0) & (Y >= -4.10) & (Y < -3.70)
    jg7_band_red = (tag == 0) & (Y >= -4.50) & (Y < -4.10)
    b_w = np.where(jg7_band_blue, smoothstep(-4.105, -4.095, Y) * (1.0 - smoothstep(-3.705, -3.695, Y)), 0.0)
    r_w = np.where(jg7_band_red, smoothstep(-4.505, -4.495, Y) * (1.0 - smoothstep(-4.105, -4.095, Y)), 0.0)
    albedo = albedo * (1.0 - b_w[:, :, None]) + COL_JG7_BLUE * b_w[:, :, None]
    albedo = albedo * (1.0 - r_w[:, :, None]) + COL_JG7_RED * r_w[:, :, None]
    marking_mask = np.maximum(marking_mask, np.maximum(b_w, r_w))

    # Upper & lower wing Balkenkreuze (|X| = 4.25, Y = -0.68, 0.88 m span)
    upper_wing = (tag == 1) & (Nz > 0.35) & (absX > 2.8) & (Y > -1.6) & (Y < 0.6)
    lower_wing = (tag == 1) & (Nz < -0.35) & (absX > 2.8) & (Y > -1.6) & (Y < 0.6)
    for sx in (-1.0, 1.0):
        paint_balkenkreuz(sx * 4.25, -0.68, 0.88, X, Y, upper_wing, white_outline_only=True)
        paint_balkenkreuz(sx * 4.25, -0.68, 0.90, X, Y, lower_wing, white_outline_only=False)

    # Fuselage Balkenkreuz (Y = -2.90, Z = -0.15, 0.74 m) constrained to near-vertical flanks
    fuse_side = (tag == 0) & (np.abs(Nx) > 0.62) & (Z < 0.08) & (Z > -0.50) & (Y < -1.1) & (Y > -5.5)
    paint_balkenkreuz(-2.90, -0.15, 0.74, Y, Z, fuse_side)

    # Tactical "White 3" ahead of Balkenkreuz (Y = -1.95, Z = -0.13, height 0.42 m, thin black outline)
    n3_blk_port = rasterize_lw_string("3", [-1.95], -0.13, 0.42, 0.27, 0.065, side_u, side_v, ppm=240, mirror_u=True, dilate_px=3)
    n3_wht_port = rasterize_lw_string("3", [-1.95], -0.13, 0.42, 0.27, 0.065, side_u, side_v, ppm=240, mirror_u=True, dilate_px=0)
    n3_blk_stbd = rasterize_lw_string("3", [-1.95], -0.13, 0.42, 0.27, 0.065, side_u, side_v, ppm=240, mirror_u=False, dilate_px=3)
    n3_wht_stbd = rasterize_lw_string("3", [-1.95], -0.13, 0.42, 0.27, 0.065, side_u, side_v, ppm=240, mirror_u=False, dilate_px=0)

    n3_blk = np.where(fuse_side & (X < 0.0), sample_2d(n3_blk_port, Y, Z, side_u, side_v),
                      np.where(fuse_side & (X >= 0.0), sample_2d(n3_blk_stbd, Y, Z, side_u, side_v), 0.0))
    n3_wht = np.where(fuse_side & (X < 0.0), sample_2d(n3_wht_port, Y, Z, side_u, side_v),
                      np.where(fuse_side & (X >= 0.0), sample_2d(n3_wht_stbd, Y, Z, side_u, side_v), 0.0))
    albedo = albedo * (1.0 - n3_blk[:, :, None]) + COL_LW_BLACK * n3_blk[:, :, None]
    albedo = albedo * (1.0 - n3_wht[:, :, None]) + COL_LW_WHITE * n3_wht[:, :, None]
    marking_mask = np.maximum(marking_mask, n3_blk)
    del n3_blk_port, n3_wht_port, n3_blk_stbd, n3_wht_stbd, n3_blk, n3_wht

    # Werknummer "500071" on vertical fin (Y = -6.00..-5.55, Z = +1.05, zero swastikas!)
    fin_side = is_fin & (np.abs(Nx) > 0.45)
    wn_ys_port = [-5.58, -5.66, -5.74, -5.82, -5.90, -5.98]
    wn_ys_stbd = [-5.98, -5.90, -5.82, -5.74, -5.66, -5.58]
    wn_port_img = rasterize_lw_string("500071", wn_ys_port, 1.05, 0.13, 0.060, 0.016, side_u, side_v, ppm=280, mirror_u=True)
    wn_stbd_img = rasterize_lw_string("500071", wn_ys_stbd, 1.05, 0.13, 0.060, 0.016, side_u, side_v, ppm=280, mirror_u=False)
    wn_w = np.where(fin_side & (X < 0.0), sample_2d(wn_port_img, Y, Z, side_u, side_v),
                    np.where(fin_side & (X >= 0.0), sample_2d(wn_stbd_img, Y, Z, side_u, side_v), 0.0))
    albedo = albedo * (1.0 - 0.90 * wn_w[:, :, None]) + COL_LW_BLACK * (0.90 * wn_w[:, :, None])
    marking_mask = np.maximum(marking_mask, wn_w)
    del wn_port_img, wn_stbd_img, wn_w

    # Authentic 1945 Me 262 Luftwaffe Stencils:
    # (a) Wing-root "Nicht betreten" walkway boundary lines
    upper_inboard = (tag == 1) & (Nz > 0.45) & (absX > 0.65) & (absX < 1.65)
    walk_x = np.exp(-((absX - 1.32) / 0.009) ** 2) * smoothstep(0.18, 0.21, c_frac) * (1.0 - smoothstep(0.76, 0.80, c_frac))
    walk_y = np.exp(-((c_frac - 0.19) / 0.0055) ** 2) * smoothstep(0.70, 0.74, absX) * (1.0 - smoothstep(1.31, 1.34, absX))
    walk_w = np.where(upper_inboard, np.clip(walk_x + walk_y, 0.0, 1.0), 0.0)
    albedo = albedo * (1.0 - 0.55 * walk_w[:, :, None]) + COL_LW_RED * (0.55 * walk_w[:, :, None])

    # (b) Yellow J2 jet-fuel filler triangles on port fuselage (forward Y=+1.05, aft Y=-1.15)
    port_fuse = (tag == 0) & (X < -0.15) & (np.abs(Nx) > 0.45)
    for ty, tz in ((1.05, -0.05), (-1.15, -0.02)):
        dy_t = Y - ty
        dz_t = tz - Z
        in_tri = (dz_t > -0.045) & (dz_t < 0.045) & (np.abs(dy_t) < 0.045 * (0.045 - dz_t) / 0.090 + 0.025)
        w_tri = np.where(port_fuse & in_tri, 0.90, 0.0)
        albedo = albedo * (1.0 - w_tri[:, :, None]) + COL_RLM04 * w_tri[:, :, None]

    # (c) Yellow B4 Riedel starter fuel triangle on forward nacelle top (|X|=2.22, Y=1.40)
    nac_top = (tag == 3) & (Nz > 0.55) & (Y > 1.25) & (Y < 1.55)
    in_b4 = (np.abs(Y - 1.40) < 0.04) & (np.abs(absX - 2.22) < 0.04)
    w_b4 = np.where(nac_top & in_b4, 0.88, 0.0)
    albedo = albedo * (1.0 - w_b4[:, :, None]) + COL_RLM04 * w_b4[:, :, None]

    # (d) Red "Achtung! Strahl!" danger stripes near Jumo 004 intake & exhaust rims
    nac_danger = (tag == 3) & ((np.abs(Y - 1.68) < 0.018) | (np.abs(Y + 1.82) < 0.018))
    w_dng = np.where(nac_danger, 0.78, 0.0)
    albedo = albedo * (1.0 - w_dng[:, :, None]) + COL_LW_RED * w_dng[:, :, None]

    # =========================================================================
    # 3. OPERATIONAL PAINT PATINA: PUTTIED SEAMS, SUN-CHALKING & PANEL TONING
    # =========================================================================
    print("[me262-skin] Applying late-war putty seams, sun-chalking & sheet-aligned toning...")
    fuse_bins = np.searchsorted(
        np.array([-5.90, -5.10, -4.35, -3.55, -2.75, -1.95, -1.15, 0.55, 1.35, 2.05, 2.75, 3.40], dtype=np.float32),
        Y,
    )
    fuse_z_bins = np.searchsorted(np.array([-0.55, -0.25, 0.15], dtype=np.float32), Z)
    wing_x_bins = np.searchsorted(
        np.array([0.85, 1.45, 2.15, 2.95, 3.75, 4.55, 5.35, 5.95], dtype=np.float32), absX
    )
    wing_c_bins = np.searchsorted(np.array([0.11, 0.34, 0.68], dtype=np.float32), c_frac)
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

    # Late-war pale-grey puttied wing skin seams along main spar & mid-wing ribs (authentic 1945 Me 262)
    putty_d = np.minimum(
        np.abs((c_frac - 0.34) * chord),
        np.abs((c_frac - 0.68) * chord),
    )
    for wx in (1.45, 2.95, 4.55):
        putty_d = np.minimum(putty_d, np.abs(absX - wx))
    putty_w = np.where(
        is_wing & (Nz > 0.25) & (absX > 0.80) & (absX < 5.90) & (c_frac > 0.12) & (c_frac < 0.88),
        np.exp(-((putty_d / 0.016) ** 2)) * (0.13 + 0.10 * n_mid) * (1.0 - 0.5 * marking_mask),
        0.0,
    )
    albedo = albedo * (1.0 - putty_w[:, :, None]) + COL_PUTTY * putty_w[:, :, None]

    # Sun-chalked upper surfaces vs cleaner undersides
    under_w = np.where(tag == 6, 1.0, 1.0 - upper_w)
    up_exposure = np.clip(Nz, 0.0, 1.0) * (1.0 - under_w * 0.65)
    side_exposure = np.clip(np.abs(Nx), 0.0, 1.0) * 0.40
    chalk_factor = (up_exposure + side_exposure * 0.50) * (0.06 + 0.07 * n_broad + 0.04 * (n_stream - 0.5))
    chalk_factor = np.clip(chalk_factor * (1.0 + 0.32 * marking_mask), 0.0, 0.20)
    albedo = albedo * (1.0 - chalk_factor[:, :, None]) + (COL_CHALK * (0.78 + 0.14 * n_mid[:, :, None])) * chalk_factor[:, :, None]

    # Vertical rain / condensation grime down fuselage & nacelle sides
    n_rain = value_noise_3d(X * 4.2, Y * 11.5, Z * 1.4, 2.2, 3909)
    rain_streak = np.where(
        ((tag == 0) | (tag == 3)) & (np.abs(Nx) > 0.40) & (Z < 0.55) & (Z > -1.20),
        smoothstep(0.58, 0.82, n_rain) * (0.04 + 0.060 * smoothstep(0.45, -0.50, Z)),
        0.0,
    )
    albedo = albedo * (1.0 - rain_streak[:, :, None]) + (COL_DIRT * 0.52) * rain_streak[:, :, None]

    # Belly airfield dust
    under_dust = under_w * np.clip(-Nz, 0.0, 1.0) * (0.04 + 0.055 * n_stream) * (1.0 - smoothstep(0.6, 3.0, absX) * 0.5)
    albedo = albedo * (1.0 - under_dust[:, :, None]) + COL_DIRT * under_dust[:, :, None]

    # =========================================================================
    # 4. 4K PHYSICAL RELIEF: NOSE GUN-BAY DOORS, PANEL SEAMS, SLATS & RIVETS
    # =========================================================================
    print("[me262-skin] Synthesizing 4K panel seams, gun-bay fasteners, slat tracks & oil-canning...")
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
    is_nose_bay = is_fuse & (Y > 1.75) & (Y < 3.65)

    # Fuselage circumferential structural former seams
    for fy in (3.40, 2.75, 2.05, 1.35, 0.55, -1.15, -1.95, -2.75, -3.55, -4.35, -5.10, -5.90):
        ew = 0.72 if fy > 1.30 else (0.28 if fy > 0.0 else 0.14)
        add_groove(np.abs(Y - fy), is_fuse, 0.0021, 0.42, 0.26, edge_wear=ew)

    # Twin top-hinged MK 108 nose gun-bay doors (Y = 1.90..3.35, |X| < 0.36, Z > -0.18)
    gun_door_edge = np.minimum(
        np.minimum(np.abs(Y - 1.90), np.abs(Y - 3.35)) + np.where((Z > -0.18) & (absX < 0.36), 0.0, 1.0),
        np.minimum(np.abs(Z + 0.14), absX) + np.where((Y > 1.88) & (Y < 3.37) & (Z > -0.20), 0.0, 1.0),
    )
    add_groove(gun_door_edge, is_nose_bay, 0.0025, 0.60, 0.38, edge_wear=0.90)

    # Shark-fuselage triangular lower chine & longitudinal stringer seams
    add_groove(np.abs(Z + 0.48), is_fuse & (Y < 2.20), 0.0020, 0.32, 0.20, edge_wear=0.22)
    add_groove(np.abs(Z - 0.15), is_fuse & (Y < -0.80), 0.0019, 0.26, 0.16)

    # Nose gun-bay quick-release Dzus fasteners
    y_mod_f = np.abs(((Y + 0.06) % 0.12) - 0.06)
    fast_d = np.minimum(
        np.hypot(y_mod_f, np.abs(Z + 0.11)),
        np.hypot(np.minimum(np.abs(Y - 1.93), np.abs(Y - 3.32)), np.abs(((absX + 0.05) % 0.10) - 0.05)),
    )
    fast_ring = np.where(is_nose_bay & (Z > -0.18), np.exp(-((fast_d - 0.0062) / 0.0016) ** 2), 0.0)
    fast_ctr = np.where(is_nose_bay & (Z > -0.18), 1.0 - smoothstep(0.0044, 0.0065, fast_d), 0.0)
    height[:] -= fast_ring * 0.38
    height[:] += fast_ctr * 0.10
    cavity[:] *= 1.0 - fast_ring * 0.32
    fastener_metal = np.maximum(fastener_metal, np.clip(fast_ctr * 0.78, 0.0, 1.0))

    # Wing panel lines, full-span leading-edge slat seam (c_frac = 0.11), and root fillet seam
    add_groove(np.abs(absX - 0.72), is_wing & (Y > -1.75) & (Y < 1.15), 0.0023, 0.50, 0.32, edge_wear=0.75)
    add_groove(np.abs(c_frac - 0.11) * chord, is_wing & (absX > 0.75) & (absX < 6.05), 0.0024, 0.56, 0.36, edge_wear=0.35)
    add_groove(np.abs(c_frac - 0.34) * chord, is_wing & (absX < 5.90), 0.0019, 0.36, 0.22, edge_wear=0.16)
    add_groove(np.abs(c_frac - 0.68) * chord, is_wing & (absX < 5.80), 0.0020, 0.40, 0.24, edge_wear=0.14)
    for wx in (1.45, 2.15, 2.95, 3.75, 4.55, 5.35, 5.95):
        ew = 0.28 if wx in (1.45, 2.15) else 0.12
        add_groove(np.abs(absX - wx), is_wing & (c_frac > 0.05) & (c_frac < 0.94), 0.0018, 0.32, 0.19, edge_wear=ew)

    # Jumo 004B nacelle maintenance cowling seams & toggle latches
    for ny in (1.50, 0.90, 0.20, -0.55, -1.25, -1.65):
        add_groove(np.abs(Y - ny), is_nacelle, 0.0023, 0.52, 0.34, edge_wear=0.82)
    add_groove(np.abs(Z + 0.85), is_nacelle & (Y > -1.4) & (Y < 1.55), 0.0022, 0.48, 0.30, edge_wear=0.65)
    nac_fast_d = np.hypot(np.abs(((Y + 0.055) % 0.11) - 0.055), np.abs(Z + 0.83))
    nac_fast = np.where(is_nacelle & (Y > -1.4) & (Y < 1.55), np.exp(-((nac_fast_d - 0.006) / 0.0016) ** 2), 0.0)
    height[:] -= nac_fast * 0.35
    cavity[:] *= 1.0 - nac_fast * 0.28
    fastener_metal = np.maximum(fastener_metal, nac_fast * 0.65)

    # Tailplane & fin structural seams
    add_groove(np.abs(Z - 0.50), is_fin, 0.0020, 0.36, 0.22)
    add_groove(np.abs(Y + 5.75), is_tailplane, 0.0020, 0.36, 0.22)

    # Flush paint-over-rivet rows along fuselage formers & wing spars/ribs
    riv_y_long = np.abs(((Y + 0.020) % 0.040) - 0.020)
    riv_fuse_d = np.full((H, W), 1.0, dtype=np.float32)
    for rz in (0.15, -0.15, -0.48):
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Z - rz), riv_y_long))
    riv_fuse = np.where(is_fuse, 1.0 - smoothstep(0.0022, 0.0038, riv_fuse_d), 0.0)
    height[:] += riv_fuse * 0.13
    cavity[:] *= 1.0 - riv_fuse * 0.07

    riv_x = np.abs(((absX + 0.020) % 0.040) - 0.020)
    riv_wing_d = np.minimum(
        np.hypot(np.abs((c_frac - 0.34) * chord) - 0.014, riv_x),
        np.hypot(np.abs((c_frac - 0.68) * chord) - 0.014, riv_x),
    )
    riv_wing = np.where(is_wing & (c_frac > 0.06) & (c_frac < 0.90), 1.0 - smoothstep(0.0020, 0.0036, riv_wing_d), 0.0)
    height[:] += riv_wing * 0.11
    cavity[:] *= 1.0 - riv_wing * 0.07

    # Stressed-skin oil-canning on metal panels
    is_metal_skin = (tag == 0) | (tag == 1) | (tag == 2) | (tag == 3) | (tag == 5)
    oil_can = (
        np.sin(Y * 8.8 + n_broad * 3.0) * np.sin((absX + Z) * 10.2 + n_mid * 2.4) * 0.058
        + (n_mid - 0.5) * 0.048
        + (n_micro - 0.5) * 0.014
    )
    height[:] += np.where(is_metal_skin, oil_can, (n_micro - 0.5) * 0.025)

    # Tangent-space normal map (OpenGL +Y)
    h_img = Image.fromarray(np.uint8(np.clip((height * 0.28 + 0.5) * 255.0, 0, 255)))
    h_smooth = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.65)), dtype=np.float32) / 255.0
    dy, dx = np.gradient(h_smooth)
    strength = 2.7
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
    print("[me262-skin] Applying Jumo 004 heat tint, kerosene soot, MK 108 cordite & Alclad wear...")

    roughness = (
        0.51
        + 0.10 * up_exposure * (0.55 + 0.45 * n_broad)
        + 0.07 * (n_broad - 0.5)
        + 0.05 * (n_stream - 0.5)
        + 0.05 * (panel_hash - 0.5)
    ).astype(np.float32)
    roughness -= np.where(is_wing & (c_frac < 0.14), 0.040, 0.0)
    roughness += 0.02 * marking_mask * up_exposure
    metallic = np.where(alclad_mask > 0.1, 0.68, 0.03).astype(np.float32)
    roughness = np.where(alclad_mask > 0.1, 0.34 + 0.08 * n_mid, roughness)

    # --- A. Jumo 004B rear nacelle heat tempering & kerosene exhaust soot ---
    nac_aft_t = np.clip((-1.15 - Y) / 0.85, 0.0, 1.0)
    heat_band = np.where(is_nacelle & (Y < -1.20), nac_aft_t ** 1.3 * 0.72, 0.0)
    albedo = albedo * (1.0 - heat_band[:, :, None]) + COL_HEAT_BLUE * heat_band[:, :, None]
    metallic = np.where(heat_band > 0.1, np.maximum(metallic, heat_band * 0.75), metallic)

    # Kerosene exhaust soot plume along aft nacelle & trailing lower wing (|X| ≈ 2.22, Y = -2.10..-1.10)
    ex_turb = 0.80 + 0.34 * n_stream + 0.16 * (n_fine - 0.5)
    nac_soot = np.where(
        (is_nacelle | (tag == 1)) & (absX > 1.75) & (absX < 2.70) & (Y < -1.10) & (Y > -2.15),
        np.exp(-((absX - 2.22) / 0.32) ** 2) * smoothstep(-1.10, -1.65, Y) * ex_turb * 0.58,
        0.0,
    )
    nac_soot = np.clip(nac_soot, 0.0, 0.72)
    albedo = albedo * (1.0 - nac_soot[:, :, None] * 0.5) + COL_SOOT_BROWN * (nac_soot[:, :, None] * 0.5)
    albedo = albedo * (1.0 - nac_soot[:, :, None] * 0.6) + COL_SOOT_DARK * (nac_soot[:, :, None] * 0.6)

    # --- B. 4x 30 mm MK 108 nose cannon cordite streaks ---
    mk_soot = np.zeros((H, W), dtype=np.float32)
    for gz, reach in ((0.01, 0.75), (-0.14, 0.72)):
        d_aft = 3.12 - Y
        in_trail = smoothstep(0.0, 0.04, d_aft) * (1.0 - smoothstep(reach * 0.35, reach, d_aft))
        w_z = np.exp(-((Z - gz) / (0.045 + 0.05 * np.clip(d_aft / reach, 0.0, 1.0))) ** 2)
        mk_soot = np.maximum(mk_soot, np.where(is_fuse & (absX > 0.25), in_trail * w_z * 0.44 * (0.65 + 0.55 * n_stream_fine), 0.0))
    albedo = albedo * (1.0 - mk_soot[:, :, None]) + COL_SOOT_DARK * mk_soot[:, :, None]
    soot_total = np.clip(np.maximum(nac_soot, mk_soot), 0.0, 1.0)
    roughness = np.maximum(roughness, 0.52 + 0.40 * soot_total)

    # --- C. Wing-root boot dirt & two-stage Alclad chipping ---
    port_root = (tag == 1) & (Nz > 0.30) & (X < -0.65) & (X > -1.45) & (Y > -1.45) & (Y < 0.65)
    stbd_root = (tag == 1) & (Nz > 0.30) & (X > 0.65) & (X < 1.35) & (Y > -1.40) & (Y < 0.50)
    root_falloff = (1.0 - smoothstep(0.72, 1.35, absX)) * smoothstep(-1.40, -0.90, Y) * (1.0 - smoothstep(0.10, 0.60, Y))
    fillet_hug = np.exp(-((absX - 0.74) / 0.14) ** 2) * smoothstep(-1.45, -0.95, Y) * (1.0 - smoothstep(0.15, 0.65, Y))
    dirt_w = np.where(
        port_root,
        np.clip((root_falloff * 0.34 + fillet_hug * 0.22) * (0.55 + 0.55 * n_mid + 0.25 * n_stream), 0.0, 0.48),
        np.where(stbd_root, root_falloff * 0.14 * (0.5 + 0.5 * n_mid), 0.0),
    )
    albedo = albedo * (1.0 - dirt_w[:, :, None]) + COL_DIRT * dirt_w[:, :, None]
    roughness = np.clip(roughness + 0.20 * dirt_w, 0.16, 0.96)

    chip_grain = 0.35 * n_fine + 0.42 * n_micro + 0.23 * n_ultra
    chip_cluster = smoothstep(0.42, 0.74, n_mid * 0.70 + n_broad * 0.30)
    root_bias = np.clip(fillet_hug * 0.78 + root_falloff * 0.32, 0.0, 1.0)
    chip_root = np.where(
        port_root,
        smoothstep(0.63, 0.75, chip_grain + 0.10 * root_bias) * root_bias * (0.45 + 0.55 * chip_cluster),
        np.where(stbd_root, smoothstep(0.71, 0.81, chip_grain) * root_bias * 0.38, 0.0),
    )
    chip_panel = np.where(
        wear_edge_prox > 0.05,
        smoothstep(0.63, 0.75, chip_grain + 0.06 * wear_edge_prox) * wear_edge_prox * chip_cluster * 0.72,
        0.0,
    )
    chip_fast = fastener_metal * smoothstep(0.46, 0.68, 0.5 * n_fine + 0.5 * n_micro) * (0.45 + 0.55 * chip_cluster)
    chip_le = np.where(
        is_wing & (c_frac < 0.036) & (absX > 0.75) & (absX < 6.00),
        smoothstep(0.63, 0.74, chip_grain) * (1.0 - c_frac / 0.036) * (0.5 + 0.5 * chip_cluster) * 0.64,
        0.0,
    )
    # Nacelle intake lip subtle bare-metal erosion
    chip_nac = np.where(is_nacelle & (Y > 1.72), smoothstep(0.60, 0.74, chip_grain) * 0.55, 0.0)

    chips_raw = np.maximum.reduce([chip_root, chip_panel, chip_fast, chip_le, chip_nac])
    primer_halo = np.clip(smoothstep(0.24, 0.52, chips_raw) * (1.0 - smoothstep(0.46, 0.70, chips_raw)), 0.0, 0.55)
    chips_metal = np.clip(smoothstep(0.42, 0.70, chips_raw), 0.0, 1.0)

    albedo = albedo * (1.0 - primer_halo[:, :, None]) + COL_RLM02 * primer_halo[:, :, None]
    albedo = albedo * (1.0 - chips_metal[:, :, None]) + COL_ALUMINIUM * chips_metal[:, :, None]
    metallic = np.clip(metallic + 0.85 * chips_metal, 0.0, 0.92)
    roughness = roughness * (1.0 - chips_metal) + 0.28 * chips_metal

    # --- D. Belly hydraulic seepage & nacelle oil trails ---
    is_belly = (is_fuse | is_nacelle) & (Nz < -0.15) & (Y > -2.5) & (Y < 3.10)
    oil_streaks = smoothstep(0.56, 0.78, n_stream * 0.60 + n_stream_fine * 0.40)
    oil_belly = np.where(is_belly & (absX < 0.42), smoothstep(-2.4, 0.2, Y) * oil_streaks * 0.42, 0.0)
    oil_nac = np.where(is_nacelle & (Nz < -0.35) & (Y > -1.7) & (Y < 0.8), oil_streaks * 0.36, 0.0)
    oil_w = np.clip(np.maximum(oil_belly, oil_nac), 0.0, 0.65)
    albedo = albedo * (1.0 - oil_w[:, :, None]) + COL_OIL * oil_w[:, :, None]
    roughness = roughness * (1.0 - oil_w) + 0.22 * oil_w

    # --- E. Panel-line & AO crevice darkening ---
    cav_img = Image.fromarray(np.uint8(np.clip(cavity * 255.0, 0, 255)))
    cavity_s = np.asarray(cav_img.filter(ImageFilter.GaussianBlur(0.60)), dtype=np.float32) / 255.0
    del cav_img, cavity

    combined_ao = np.clip(ao_4k * cavity_s, 0.0, 1.0)
    albedo *= (0.76 + 0.24 * cavity_s)[:, :, None]
    albedo *= (0.85 + 0.15 * ao_4k)[:, :, None]
    roughness = np.clip(roughness + (1.0 - cavity_s) * 0.20, 0.15, 0.96)

    # =========================================================================
    # 6. SAVE 4K ALBEDO, 4K NORMAL, 2K ORM & 2K AO
    # =========================================================================
    print("[me262-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "me262_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "me262_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "me262_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "me262_camo_ao.png", optimize=True)

    print(
        f"  [stats] upper-wing mean roughness: {roughness[upper_wing].mean():.3f}, "
        f"under-wing mean roughness: {roughness[lower_wing].mean():.3f}, "
        f"soot max: {soot_total.max():.2f}, chips >0.5 px: {int((chips_metal > 0.5).sum())}, "
        f"oil >0.2 px: {int((oil_w > 0.2).sum())}"
    )
    for fn in ("me262_paint_albedo.png", "me262_camo_normal.png", "me262_camo_orm.png", "me262_camo_ao.png"):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_me262_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
