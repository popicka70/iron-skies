"""4K photoreal PBR surface & paint synthesizer for the Lockheed P-38J-25-LO Lightning.

100% original procedural textures (Protected ADR-0015; zero external image inputs).

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`p38j_camo_ao.png`) baked by `build_p38j.py` and writes:

    <texture_dir>/p38j_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/p38j_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/p38j_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/p38j_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity:
    Lockheed P-38J-25-LO Lightning, serial 42-68131, codes KI-V
    55th Fighter Squadron, 20th Fighter Group, 8th Air Force, RAF Kings Cliffe, June 1944
    Natural bare Alclad 24S-T aluminium airframe with panel-by-panel tonal and roughness
    variation, heat-tinted Inconel/stainless turbosupercharger & exhaust shrouds, matte
    ANA 613 Olive Drab nose & inboard-cowling anti-glare panels, crisp June 1944 D-Day
    black-and-white invasion stripes on twin booms and outer wings, pure-vector USAAF
    Star-and-Bar national insignias, KI-V nose & tail markings, 42-68131 outer-fin serials,
    non-slip wing-root walkways, recessed Alclad panel seams & flush rivets, Dzus cowl
    fasteners, GE turbosupercharger & Allison exhaust soot plumes, 20 mm + 4x .50 nose
    cordite fouling, and belly oil/coolant seepage.

Usage:
    python3 tools/blender/build_p38j_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated 1944 USAAF ETO Alclad & marking colours (sRGB 0..1)
# ---------------------------------------------------------------------------

COL_ALCLAD_BASE = np.array([166, 171, 176], dtype=np.float32) / 255.0    # Bare Alclad 24S-T
COL_ALCLAD_BRIGHT = np.array([188, 193, 198], dtype=np.float32) / 255.0  # Bright rolled sheet
COL_ALCLAD_WARM = np.array([146, 150, 153], dtype=np.float32) / 255.0    # Oxidized dull sheet
COL_ALCLAD_COOL = np.array([176, 183, 190], dtype=np.float32) / 255.0    # Polished alloy panel
COL_SHROUD_STEEL = np.array([144, 142, 138], dtype=np.float32) / 255.0   # Stainless exhaust backing
COL_INCONEL = np.array([134, 124, 114], dtype=np.float32) / 255.0        # Heat-tinted turbo stainless
COL_INCONEL_HOT = np.array([104, 88, 76], dtype=np.float32) / 255.0      # Scorched heat shroud
COL_OLIVE_DRAB = np.array([66, 70, 44], dtype=np.float32) / 255.0        # ANA 613 Olive Drab anti-glare
COL_STRIPE_WHITE = np.array([226, 224, 214], dtype=np.float32) / 255.0   # Field-painted D-Day white
COL_STRIPE_BLACK = np.array([24, 25, 27], dtype=np.float32) / 255.0      # Field-painted D-Day black
COL_INSIGNIA_BLUE = np.array([30, 44, 84], dtype=np.float32) / 255.0     # USAAF Insignia Blue
COL_INSIGNIA_WHITE = np.array([222, 222, 216], dtype=np.float32) / 255.0 # Aged Insignia White
COL_CODE_BLACK = np.array([22, 23, 25], dtype=np.float32) / 255.0        # Matte tactical black
COL_WALKWAY = np.array([34, 35, 36], dtype=np.float32) / 255.0           # Non-slip wing walkway
COL_STENCIL_RED = np.array([156, 38, 32], dtype=np.float32) / 255.0      # NO STEP / warning red
COL_STENCIL_YELLOW = np.array([198, 154, 34], dtype=np.float32) / 255.0  # Fuel cap stencil yellow
COL_ZINC_PRIMER = np.array([128, 140, 62], dtype=np.float32) / 255.0     # Zinc Chromate primer
COL_SOOT_DARK = np.array([20, 19, 18], dtype=np.float32) / 255.0         # Charcoal turbo/exhaust soot
COL_SOOT_BROWN = np.array([58, 46, 34], dtype=np.float32) / 255.0        # Warm burnt-carbon halo
COL_SOOT_LEAD = np.array([96, 88, 76], dtype=np.float32) / 255.0         # 100-octane TEL lead streak
COL_OIL = np.array([24, 20, 15], dtype=np.float32) / 255.0               # Allison oil/coolant seepage
COL_DIRT = np.array([86, 78, 62], dtype=np.float32) / 255.0              # Crew boot dust & scuff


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
    a = img[iy, ix]
    b = img[iy, ix + 1]
    c = img[iy + 1, ix]
    d = img[iy + 1, ix + 1]
    out = a * (1 - dx) * (1 - dy) + b * dx * (1 - dy) + c * (1 - dx) * dy + d * dx * dy
    in_bounds = (u >= u0) & (u <= u1) & (v >= v0) & (v <= v1)
    return np.where(in_bounds, out, 0.0)


# ---------------------------------------------------------------------------
# Pure-vector USAAF 45-deg chamfered stencil glyphs & Star-and-Bar insignia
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
    c = s * 0.85

    def rect(ax, ay, bx, by):
        draw.rectangle([ax, ay, bx, by], fill=fill)

    def poly(pts):
        draw.polygon(pts, fill=fill)

    if ch == "K":
        rect(x0, y0, x0 + s, y1)
        poly([(x0 + s * 0.7, ym + s * 0.1), (x1 - s * 1.05, y0), (x1, y0), (x0 + s * 1.1, ym + s * 0.55)])
        poly([(x0 + s * 1.1, ym - s * 0.45), (x0 + s * 1.85, ym - s * 0.65), (x1, y1), (x1 - s * 1.05, y1)])
    elif ch == "I":
        rect(xm - s * 0.52, y0, xm + s * 0.52, y1)
        rect(x0 + w * 0.16, y0, x1 - w * 0.16, y0 + s * 0.85)
        rect(x0 + w * 0.16, y1 - s * 0.85, x1 - w * 0.16, y1)
    elif ch == "V":
        poly([(x0, y0), (x0 + s, y0), (xm + s * 0.48, y1), (xm - s * 0.48, y1)])
        poly([(x1 - s, y0), (x1, y0), (xm + s * 0.48, y1), (xm - s * 0.48, y1)])
    elif ch == "-":
        rect(x0 + w * 0.12, ym - s * 0.45, x1 - w * 0.12, ym + s * 0.45)
    elif ch == "1":
        rect(xm - s * 0.5, y0, xm + s * 0.5, y1)
        poly([(xm - s * 0.5, y0), (xm + s * 0.2, y0), (x0 + w * 0.12, y0 + h * 0.24), (x0 + w * 0.12, y0 + h * 0.36)])
        rect(x0 + w * 0.15, y1 - s, x1 - w * 0.15, y1)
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
        poly([(x0 + w * 0.55, y0), (x0 + w * 0.55 + s, y0), (x0 + s, ym + s * 0.2), (x0, ym + s * 0.2)])
        rect(x0, ym, x1, ym + s)
        rect(x0 + w * 0.55, y0, x0 + w * 0.55 + s, y1)
    elif ch == "6":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y0 + h * 0.25),
            (x1 - s, y0 + h * 0.25), (x1 - s, y0 + s), (x0 + s, y0 + s),
            (x0 + s, ym - s * 0.4), (x1 - c, ym - s * 0.4), (x1, ym - s * 0.4 + c),
            (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, ym + s * 0.35, x1 - s, y1 - s], fill=0)
    elif ch == "8":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.4), (x1 - c * 0.6, ym),
            (x1, ym + c * 0.4), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c),
            (x0, ym + c * 0.4), (x0 + c * 0.6, ym), (x0, ym - c * 0.4), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.45], fill=0)
        draw.rectangle([x0 + s, ym + s * 0.45, x1 - s, y1 - s], fill=0)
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
        rect(x0, ym - s * 0.5, x1 - w * 0.15, ym + s * 0.5)
        rect(x0, y1 - s, x1, y1)
    elif ch == "P":
        poly([(x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.5),
              (x1 - c, ym + s * 0.4), (x0, ym + s * 0.4)])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.4], fill=0)
        rect(x0, y0, x0 + s, y1)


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
    """Rasterize USAAF stencil characters into a 2D float mask [0, 1]."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)

    gw = int(round(width_m * ppm))
    gh = int(round(height_m * ppm))
    gs = max(2, int(round(stroke_m * ppm)))
    pad = 6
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

    img = img.filter(ImageFilter.GaussianBlur(0.75))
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

    border = radius * 0.125
    bar_h_half = radius * 0.25
    bar_u0 = radius * 0.92
    bar_u1 = radius * 1.98

    in_blue_disc = smoothstep(radius + border + 0.003, radius + border - 0.003, r)
    abs_du = np.abs(du)
    abs_dv = np.abs(dv)
    in_blue_bar = (
        smoothstep(bar_u0 - 0.003, bar_u0 + 0.003, abs_du)
        * smoothstep(bar_u1 + border + 0.003, bar_u1 + border - 0.003, abs_du)
        * smoothstep(bar_h_half + border + 0.003, bar_h_half + border - 0.003, abs_dv)
    )
    blue_mask = np.maximum(in_blue_disc, in_blue_bar)

    in_white_bar = (
        smoothstep(bar_u0 + 0.003, bar_u0 + 0.009, abs_du)
        * smoothstep(bar_u1 + 0.003, bar_u1 - 0.003, abs_du)
        * smoothstep(bar_h_half + 0.003, bar_h_half - 0.003, abs_dv)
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
    in_white_star = smoothstep(-0.0025, 0.0025, sd)

    white_mask = np.maximum(in_white_bar, in_white_star)
    return blue_mask, white_mask


def wing_le_te_p38(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Analytic P-38J wing leading-edge and trailing-edge Y vs |X|."""
    # Center section (|X| <= 2.43): LE ~ +0.75, TE ~ -2.30
    # Outer wing (|X| 2.43..7.925): tapers smoothly to LE ~ -0.30, TE ~ -0.50
    t_out = np.clip((abs_x - 2.43) / (7.925 - 2.43), 0.0, 1.0)
    le_y = np.where(abs_x <= 2.43, 0.75 - 0.015 * abs_x, 0.715 - 1.015 * t_out)
    te_y = np.where(abs_x <= 2.43, -2.32 + 0.040 * abs_x, -2.223 + 1.723 * t_out)
    return le_y, te_y


# ---------------------------------------------------------------------------
# Main 4K Photoreal Alclad & June 1944 D-Day Synthesis Pipeline
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, texture_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("[p38j-skin] Loading 4K geometry buffers & 2K Cycles AO...")
    pos = np.load(cache / "pos.npy") - 10.0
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
        ao_path = out / "p38j_camo_ao.png"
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
    print("[p38j-skin] Generating deterministic 3D Alclad grain, panel & flow noise...")
    n_broad = value_noise_3d(X, Y, Z, 1.25, 1301)
    n_mid = value_noise_3d(X, Y, Z, 5.4, 2407)
    n_fine = value_noise_3d(X, Y, Z, 21.0, 3511)
    n_micro = value_noise_3d(X, Y, Z, 72.0, 4621)
    n_stream = value_noise_3d(X * 3.0, Y * 0.30, Z * 3.0, 2.8, 5737)
    n_stream_fine = value_noise_3d(X * 6.5, Y * 0.60, Z * 6.5, 5.2, 6841)

    is_nacelle = (tag == 0)
    is_wing = (tag == 1)
    is_boom = (tag == 2)
    is_spinner = (tag == 3)
    is_tail = (tag == 4)
    is_ctrl = (tag == 5)
    is_door = (tag == 6)
    is_turbo_shroud = (tag == 7)

    is_wing_ctrl = is_ctrl & (Y > -2.60)
    is_tail_ctrl = is_ctrl & (Y <= -2.60)
    is_wing_all = is_wing | is_wing_ctrl
    is_fin_area = (is_tail | is_tail_ctrl) & (absX > 2.00) & (absX < 2.85) & (Z > 0.52)

    le_y, te_y = wing_le_te_p38(absX)
    chord = np.maximum(le_y - te_y, 0.35)
    c_frac = np.clip((le_y - Y) / chord, 0.0, 1.0)

    # Local coordinates relative to nearest boom centerline (|X| = 2.43)
    boom_dx = absX - 2.43
    boom_angle = np.arctan2(Z + 0.10, boom_dx)

    # =========================================================================
    # 2. BARE ALCLAD 24S-T SHEET TONAL VARIATION + INCONEL SHROUDS + OD ANTI-GLARE
    # =========================================================================
    print("[p38j-skin] Synthesizing Alclad sheet-metal panels, Inconel shrouds & OD anti-glare...")

    nac_y_bins = np.searchsorted(
        np.array([-2.0, -1.2, -0.4, 0.4, 1.15, 1.85, 2.50, 3.05, 3.45], dtype=np.float32), Y
    ).astype(np.int32)
    nac_z_bins = np.searchsorted(
        np.array([-0.55, -0.26, 0.02, 0.28], dtype=np.float32), Z
    ).astype(np.int32)

    boom_y_bins = np.searchsorted(
        np.array([-7.2, -6.5, -5.8, -5.1, -4.3, -3.5, -2.7, -2.0, -1.0, 0.0, 0.85, 1.45, 1.95], dtype=np.float32), Y
    ).astype(np.int32)
    boom_ang_bins = np.floor(((boom_angle + math.pi) / math.tau) * 6.0).astype(np.int32)

    wing_x_bins = np.searchsorted(
        np.array([0.75, 1.45, 2.05, 2.95, 3.80, 4.65, 5.50, 6.35, 7.15], dtype=np.float32), absX
    ).astype(np.int32)
    wing_c_bins = np.searchsorted(np.array([0.28, 0.68], dtype=np.float32), c_frac).astype(np.int32)
    side_sign = np.where(X >= 0.0, 1, 2)

    panel_id = np.where(
        is_nacelle,
        nac_y_bins * 23 + nac_z_bins * 7 + side_sign * 3,
        np.where(
            is_boom | is_turbo_shroud,
            boom_y_bins * 29 + boom_ang_bins * 11 + side_sign * 5 + 100,
            np.where(
                is_wing_all,
                wing_x_bins * 31 + wing_c_bins * 13 + side_sign * 7 + tag * 41 + 200,
                boom_y_bins * 17 + wing_x_bins * 9 + side_sign * 3 + tag * 37 + 300,
            ),
        ),
    )
    panel_hash = ((panel_id * 1103515245 + 12345) & 0x7FFF).astype(np.float32) / 32767.0
    panel_hash2 = (((panel_id + 17) * 214013 + 2531011) & 0x7FFF).astype(np.float32) / 32767.0

    # Blend warm oxidized -> base -> bright rolled Alclad per panel
    alclad_t = np.clip(0.15 + 0.85 * panel_hash, 0.0, 1.0)
    bare_metal = (
        COL_ALCLAD_WARM[None, None, :] * (1.0 - alclad_t[:, :, None])
        + COL_ALCLAD_BRIGHT[None, None, :] * alclad_t[:, :, None]
    )
    # Subtle cool/warm alloy shift between neighbouring skins
    cool_mix = np.clip(0.35 * panel_hash2, 0.0, 0.35)
    bare_metal = bare_metal * (1.0 - cool_mix[:, :, None]) + COL_ALCLAD_COOL[None, None, :] * cool_mix[:, :, None]

    # Anisotropic brushed/rolled sheet-metal grain
    grain = (
        0.965
        + 0.048 * (n_broad - 0.5)
        + 0.032 * (n_stream - 0.5)
        + 0.020 * (n_fine - 0.5)
        + 0.012 * (n_micro - 0.5)
    )
    albedo = bare_metal * grain[:, :, None]

    # Spun-aluminum spinners (brighter, cleaner concentric polish)
    spin_r = np.hypot(boom_dx, Z + 0.24)
    spin_lathe = 0.98 + 0.03 * np.sin(spin_r * 160.0) + 0.02 * (n_fine - 0.5)
    albedo = np.where(is_spinner[:, :, None], COL_ALCLAD_BRIGHT[None, None, :] * spin_lathe[:, :, None], albedo)

    # Heat-tinted Inconel / stainless steel around GE turbosupercharger decks & Allison exhaust backing
    turbo_deck_heat = is_turbo_shroud | (
        is_boom & (Nz > 0.35) & (Y > -3.72) & (Y < -2.10) & (np.abs(boom_dx) < 0.36)
    )
    exhaust_plate = (
        is_boom & (Y > 0.52) & (Y < 1.58) & (Z > -0.19) & (Z < -0.02) & (np.abs(Nx) > 0.62)
    )
    heat_t = np.clip(0.35 + 0.55 * n_mid + 0.25 * (n_stream - 0.5), 0.0, 1.0)
    inconel_col = (
        COL_INCONEL[None, None, :] * (1.0 - heat_t[:, :, None])
        + COL_INCONEL_HOT[None, None, :] * heat_t[:, :, None]
    ) * (0.95 + 0.08 * (n_fine[:, :, None] - 0.5))
    shroud_col = COL_SHROUD_STEEL[None, None, :] * grain[:, :, None]
    is_inconel = turbo_deck_heat
    albedo = np.where(turbo_deck_heat[:, :, None], inconel_col, albedo)
    albedo = np.where(exhaust_plate[:, :, None], shroud_col, albedo)

    # Landing gear doors (tag == 6): inner face Zinc Chromate Yellow-Green, outer face bare Alclad
    door_inner = is_door & (
        ((absX > 1.5) & ((boom_dx * Nx) < -0.25))
        | ((absX <= 1.5) & ((X * Nx) < -0.25))
    )
    albedo = np.where(door_inner[:, :, None], COL_ZINC_PRIMER[None, None, :] * (0.92 + 0.12 * n_mid[:, :, None]), albedo)

    # Matte ANA 613 Olive Drab anti-glare panel on central nacelle upper nose deck (Y in [1.26, 3.56])
    ag_half_w = 0.44 * smoothstep(3.58, 2.55, Y) + 0.14 * (1.0 - smoothstep(3.58, 2.55, Y))
    ag_nose_m = np.where(
        is_nacelle & (Y > 1.24) & (Y < 3.60) & (Z > 0.02) & (Nz > 0.22),
        smoothstep(ag_half_w + 0.008, ag_half_w - 0.008, absX)
        * smoothstep(1.24, 1.28, Y)
        * smoothstep(3.59, 3.55, Y),
        0.0,
    )

    # Matte ANA 613 Olive Drab inboard engine-cowling anti-glare strips (facing cockpit!)
    inboard_cowl = is_boom & (absX < 2.43) & ((X * Nx) < -0.20) & (Nz > -0.18) & (Y > 0.62) & (Y < 2.08)
    ag_cowl_m = np.where(
        inboard_cowl,
        smoothstep(0.62, 0.68, Y) * smoothstep(2.08, 2.02, Y) * smoothstep(-0.18, 0.05, Nz),
        0.0,
    )
    ag_total = np.clip(np.maximum(ag_nose_m, ag_cowl_m), 0.0, 1.0)
    od_col = COL_OLIVE_DRAB[None, None, :] * (
        0.92 + 0.11 * (n_broad[:, :, None] - 0.5) + 0.05 * (n_mid[:, :, None] - 0.5)
    )
    albedo = albedo * (1.0 - ag_total[:, :, None]) + od_col * ag_total[:, :, None]

    # =========================================================================
    # 3. JUNE 1944 D-DAY INVASION STRIPES (WINGS & TWIN BOOMS — ZERO LEAKAGE!)
    # =========================================================================
    print("[p38j-skin] Painting June 1944 D-Day invasion stripes, Star-and-Bar, KI-V & 42-68131...")

    # Authentic SHAEF 5-band 18-in order: White - Black - White - Black - White
    # (0.43 m bands = 2.15 m block, with subtle hand-masked brush edge texture)
    stripe_w = 0.43
    edge_jit = 0.004 * (n_fine - 0.5)

    # A. Wing invasion stripes: |X| in [2.95, 5.10] on upper & lower wing + flaps/ailerons/dive-flaps
    wx_rel = absX - 2.95 + edge_jit
    wing_band_idx = np.floor(wx_rel / stripe_w).astype(np.int32)
    in_wing_stripe = is_wing_all & (absX >= 2.95) & (absX <= 5.10)
    wing_stripe_m = np.where(
        in_wing_stripe,
        smoothstep(2.948, 2.958, absX) * (1.0 - smoothstep(5.092, 5.102, absX)),
        0.0,
    )
    wing_is_white = (wing_band_idx % 2) == 0
    # Crisp transitions between bands
    band_frac_w = (wx_rel / stripe_w) - np.floor(wx_rel / stripe_w)
    wing_stripe_col = np.where(
        wing_is_white[:, :, None],
        COL_STRIPE_WHITE[None, None, :] * (0.95 + 0.06 * (n_broad[:, :, None] - 0.5) + 0.03 * (n_stream[:, :, None] - 0.5)),
        COL_STRIPE_BLACK[None, None, :] * (0.92 + 0.14 * (n_mid[:, :, None] - 0.5)),
    )
    albedo = albedo * (1.0 - wing_stripe_m[:, :, None]) + wing_stripe_col * wing_stripe_m[:, :, None]

    # B. Twin Boom wraparound invasion stripes: STRICTLY on tag==2, Y in [-6.00, -3.85]
    by_rel = (Y - (-6.00)) + edge_jit
    boom_band_idx = np.floor(by_rel / stripe_w).astype(np.int32)
    in_boom_stripe = is_boom & (Y >= -6.00) & (Y <= -3.85)
    boom_stripe_m = np.where(
        in_boom_stripe,
        smoothstep(-6.002, -5.992, Y) * (1.0 - smoothstep(-3.858, -3.848, Y)),
        0.0,
    )
    boom_is_white = (boom_band_idx % 2) == 0
    boom_stripe_col = np.where(
        boom_is_white[:, :, None],
        COL_STRIPE_WHITE[None, None, :] * (0.95 + 0.06 * (n_broad[:, :, None] - 0.5) + 0.03 * (n_stream[:, :, None] - 0.5)),
        COL_STRIPE_BLACK[None, None, :] * (0.92 + 0.14 * (n_mid[:, :, None] - 0.5)),
    )
    albedo = albedo * (1.0 - boom_stripe_m[:, :, None]) + boom_stripe_col * boom_stripe_m[:, :, None]
    stripe_total = np.maximum(wing_stripe_m, boom_stripe_m)

    # =========================================================================
    # 4. USAAF STAR-AND-BAR NATIONAL INSIGNIAS, KI-V CODES & 42-68131 SERIAL
    # =========================================================================

    # A. Upper Port Wing Star-and-Bar (X = -5.85, Y = -0.58, R = 0.35 m, outboard of D-Day stripes)
    in_wing_up_l = is_wing_all & (Nz > 0.35) & (X < -5.12) & (X > -7.20)
    sb_blue_wu, sb_white_wu = star_and_bar_masks(X, Y, -5.85, -0.58, 0.35, star_up_sign=1.0)
    sb_blue_wu = np.where(in_wing_up_l, sb_blue_wu, 0.0)
    sb_white_wu = np.where(in_wing_up_l, sb_white_wu, 0.0)

    # B. Lower Starboard Wing Star-and-Bar (X = +5.85, Y = -0.58, R = 0.35 m)
    in_wing_lo_r = is_wing_all & (Nz < -0.35) & (X > 5.12) & (X < 7.20)
    sb_blue_wl, sb_white_wl = star_and_bar_masks(X, Y, 5.85, -0.58, 0.35, star_up_sign=1.0)
    sb_blue_wl = np.where(in_wing_lo_r, sb_blue_wl, 0.0)
    sb_white_wl = np.where(in_wing_lo_r, sb_white_wl, 0.0)

    # C. Outer Boom Flanks Star-and-Bar (both outer boom sides, Y = -3.22, Z = -0.02, R = 0.185 m,
    #    cleanly between the radiator intake mouth at -2.62 and boom D-Day stripes at -3.85!)
    in_boom_outer = is_boom & ((X * Nx) > 0.42) & (Y > -3.82) & (Y < -2.64) & (Z > -0.45) & (Z < 0.40)
    sb_blue_b, sb_white_b = star_and_bar_masks(Y, Z, -3.22, -0.02, 0.185, star_up_sign=1.0)
    sb_blue_b = np.where(in_boom_outer, sb_blue_b, 0.0)
    sb_white_b = np.where(in_boom_outer, sb_white_b, 0.0)

    insignia_blue = np.maximum.reduce([sb_blue_wu, sb_blue_wl, sb_blue_b])
    insignia_white = np.maximum.reduce([sb_white_wu, sb_white_wl, sb_white_b])

    # D. 55th FS / 20th FG Squadron Codes `KI` & Individual Letter `V` on Central Nacelle Flanks
    # Port (-X): viewer sees nose (+Y) on LEFT -> larger Y is LEFT -> mirror_u=True
    # Starboard (+X): viewer sees tail (-Y) on LEFT, nose (+Y) on RIGHT -> smaller Y is LEFT -> mirror_u=False
    nose_u_range = (0.8, 3.6)
    nose_v_range = (-0.7, 0.5)
    ki_port_img = rasterize_usaaf_string("KI V", [2.52, 2.26, 2.02, 1.72], -0.20, 0.30, 0.19, 0.048,
                                         nose_u_range, nose_v_range, ppm=240, mirror_u=True)
    ki_stbd_img = rasterize_usaaf_string("KI V", [1.72, 1.98, 2.22, 2.52], -0.20, 0.30, 0.19, 0.048,
                                         nose_u_range, nose_v_range, ppm=240, mirror_u=False)
    nac_flank_l = is_nacelle & (X < -0.22) & (Nx < -0.52) & (Y > 1.20) & (Y < 3.20)
    nac_flank_r = is_nacelle & (X > 0.22) & (Nx > 0.52) & (Y > 1.20) & (Y < 3.20)
    m_ki_l = np.where(nac_flank_l, sample_2d(ki_port_img, Y, Z, nose_u_range, nose_v_range), 0.0)
    m_ki_r = np.where(nac_flank_r, sample_2d(ki_stbd_img, Y, Z, nose_u_range, nose_v_range), 0.0)

    # E. Outer Vertical Fin Serial `42-68131` + Individual Letter `V` (both outer fins!)
    # Fin chord spans Y = -6.34..-7.82, Z = 0.56..1.80 -> serial at Z=0.98, V at Z=1.34
    fin_u_range = (-7.9, -6.2)
    fin_v_range = (0.5, 1.85)
    ser_ys = [-6.66, -6.76, -6.85, -6.94, -7.04, -7.14, -7.24, -7.34]
    ser_port_img = rasterize_usaaf_string("42-68131", ser_ys, 0.98, 0.145, 0.072, 0.018,
                                          fin_u_range, fin_v_range, ppm=260, mirror_u=True)
    ser_stbd_img = rasterize_usaaf_string("42-68131", list(reversed(ser_ys)), 0.98, 0.145, 0.072, 0.018,
                                          fin_u_range, fin_v_range, ppm=260, mirror_u=False)
    v_fin_port_img = rasterize_usaaf_string("V", [-7.00], 1.32, 0.26, 0.18, 0.044,
                                            fin_u_range, fin_v_range, ppm=240, mirror_u=True)
    v_fin_stbd_img = rasterize_usaaf_string("V", [-7.00], 1.32, 0.26, 0.18, 0.044,
                                            fin_u_range, fin_v_range, ppm=240, mirror_u=False)

    fin_outer_l = is_fin_area & (X < -2.20) & (Nx < -0.45)
    fin_outer_r = is_fin_area & (X > 2.20) & (Nx > 0.45)
    m_fin_l = np.where(fin_outer_l, np.maximum(
        sample_2d(ser_port_img, Y, Z, fin_u_range, fin_v_range),
        sample_2d(v_fin_port_img, Y, Z, fin_u_range, fin_v_range),
    ), 0.0)
    m_fin_r = np.where(fin_outer_r, np.maximum(
        sample_2d(ser_stbd_img, Y, Z, fin_u_range, fin_v_range),
        sample_2d(v_fin_stbd_img, Y, Z, fin_u_range, fin_v_range),
    ), 0.0)

    code_mask = np.maximum.reduce([m_ki_l, m_ki_r, m_fin_l, m_fin_r])
    del ki_port_img, ki_stbd_img, ser_port_img, ser_stbd_img, v_fin_port_img, v_fin_stbd_img

    # F. Wing-Root Non-Slip Dark Walkways (strictly forward of Fowler flaps!), Red NO STEP Line & Fuel Rings
    wing_walk_m = np.where(
        is_wing & (Nz > 0.42) & (absX > 0.68) & (absX < 1.76) & (c_frac > 0.40) & (c_frac < 0.71),
        smoothstep(0.68, 0.70, absX) * smoothstep(1.76, 1.74, absX)
        * smoothstep(0.40, 0.42, c_frac) * smoothstep(0.71, 0.69, c_frac),
        0.0,
    )
    walk_red_line = np.where(
        is_wing_all & (Nz > 0.42) & (absX > 0.68) & (absX < 1.82) & (
            (np.abs(c_frac - 0.735) < 0.008)
            | ((np.abs(absX - 1.79) < 0.014) & (c_frac > 0.40) & (c_frac < 0.74))
        ),
        0.88,
        0.0,
    )
    # Yellow rings around the 4 upper wing fuel-filler caps (|X|=1.35 & 3.40)
    cap_d = np.full((H, W), 1.0, dtype=np.float32)
    for fx, cf_cap in ((1.35, 0.34), (3.40, 0.32)):
        le_c, te_c = wing_le_te_p38(np.array(fx, dtype=np.float32))
        y_cap = float(le_c - cf_cap * (le_c - te_c))
        cap_d = np.minimum(cap_d, np.hypot(absX - fx, Y - y_cap))
    fuel_ring = np.where(
        is_wing & (Nz > 0.40) & (cap_d < 0.072),
        smoothstep(0.072, 0.062, cap_d) * smoothstep(0.044, 0.052, cap_d),
        0.0,
    )

    # Composite painted markings onto bare Alclad albedo
    paint_mask = np.clip(
        ag_total + stripe_total + insignia_blue + insignia_white + code_mask
        + wing_walk_m + walk_red_line + fuel_ring + door_inner.astype(np.float32),
        0.0, 1.0,
    )
    albedo = albedo * (1.0 - insignia_blue[:, :, None]) + COL_INSIGNIA_BLUE[None, None, :] * insignia_blue[:, :, None]
    albedo = albedo * (1.0 - insignia_white[:, :, None]) + COL_INSIGNIA_WHITE[None, None, :] * insignia_white[:, :, None]
    albedo = albedo * (1.0 - code_mask[:, :, None]) + COL_CODE_BLACK[None, None, :] * code_mask[:, :, None]
    albedo = albedo * (1.0 - wing_walk_m[:, :, None]) + (
        COL_WALKWAY[None, None, :] * (0.88 + 0.24 * n_fine[:, :, None])
    ) * wing_walk_m[:, :, None]
    albedo = albedo * (1.0 - walk_red_line[:, :, None]) + COL_STENCIL_RED[None, None, :] * walk_red_line[:, :, None]
    albedo = albedo * (1.0 - fuel_ring[:, :, None]) + COL_STENCIL_YELLOW[None, None, :] * fuel_ring[:, :, None]

    # =========================================================================
    # 5. 4K PHYSICAL RELIEF: PANEL SEAMS, DZUS FASTENERS, FLUSH RIVETS & OIL-CANNING
    # =========================================================================
    print("[p38j-skin] Synthesizing 4K recessed Alclad panel seams, Dzus fasteners & flush rivets...")
    height = np.zeros((H, W), dtype=np.float32)
    cavity = np.ones((H, W), dtype=np.float32)
    wear_edge_prox = np.zeros((H, W), dtype=np.float32)

    def add_groove(dist_m: np.ndarray, mask: np.ndarray, width_m: float, depth: float, cav: float, edge_wear: float = 0.0):
        g = np.where(mask, np.exp(-((dist_m / width_m) ** 2)), 0.0)
        height[:] -= g * depth
        cavity[:] *= 1.0 - g * cav
        if edge_wear > 0.0:
            ew = np.where(mask, np.exp(-((dist_m / (width_m * 3.8)) ** 2)) * edge_wear, 0.0)
            np.maximum(wear_edge_prox, ew, out=wear_edge_prox)

    # Central nacelle circumferential formers & nose gun-bay access door seams
    for fy in (-2.0, -1.2, -0.4, 0.4, 1.15, 1.85, 2.50, 3.05, 3.45):
        ew = 0.65 if fy > 1.80 else 0.16
        add_groove(np.abs(Y - fy), is_nacelle, 0.0021, 0.42, 0.28, edge_wear=ew)
    for fz in (-0.55, -0.26, 0.02, 0.28):
        add_groove(np.abs(Z - fz), is_nacelle & (Y > -1.80) & (Y < 3.45), 0.0019, 0.34, 0.22, edge_wear=0.25)

    # Nose gun-bay hinged upper doors (Y in [2.10, 3.35])
    gun_door_d = np.minimum(
        np.minimum(np.abs(Y - 2.10), np.abs(Y - 3.35)) + np.where((absX < 0.42) & (Z > -0.10), 0.0, 1.0),
        np.abs(absX - 0.40) + np.where((Y > 2.08) & (Y < 3.37) & (Z > -0.15), 0.0, 1.0),
    )
    add_groove(gun_door_d, is_nacelle, 0.0024, 0.52, 0.34, edge_wear=0.72)

    # Twin boom circumferential structural frames & engine cowling panel seams
    for by in (-7.2, -6.5, -5.8, -5.1, -4.3, -3.5, -2.7, -2.0, -1.0, 0.0, 0.85, 1.45, 1.95):
        ew = 0.72 if by > 0.70 else 0.18
        add_groove(np.abs(Y - by), is_boom | is_turbo_shroud, 0.0021, 0.44, 0.28, edge_wear=ew)

    # Longitudinal boom stringer / cowling latch seams
    for b_ang in (-2.1, -1.05, 0.0, 1.05, 2.1):
        ang_dist = np.abs(((boom_angle - b_ang + math.pi) % math.tau) - math.pi) * 0.48
        add_groove(ang_dist, is_boom & (Y > -7.20) & (Y < 2.05), 0.0019, 0.34, 0.22, edge_wear=0.28)

    # Quick-release Dzus fasteners along Allison engine cowlings (Y in [0.65, 2.05]) & nose gun doors
    y_mod_dz = np.abs(((Y + 0.05) % 0.10) - 0.05)
    dzus_d = np.minimum(
        np.hypot(y_mod_dz, np.abs(Z + 0.10)),
        np.hypot(np.minimum(np.abs(Y - 0.85), np.abs(Y - 1.45)), np.abs(((Z + 0.05) % 0.09) - 0.045)),
    )
    dzus_cowl = is_boom & (Y > 0.65) & (Y < 2.08) & (np.abs(Nx) > 0.30)
    dzus_ring = np.where(dzus_cowl, np.exp(-((dzus_d - 0.0056) / 0.0016) ** 2), 0.0)
    dzus_ctr = np.where(dzus_cowl, 1.0 - smoothstep(0.0038, 0.0060, dzus_d), 0.0)
    height[:] -= dzus_ring * 0.38
    height[:] += dzus_ctr * 0.10
    cavity[:] *= 1.0 - dzus_ring * 0.30

    # Wing main spar (28%), rear spar (68%), spanwise Alclad sheets & control-surface hinge lines
    add_groove(np.abs(c_frac - 0.28) * chord, is_wing & (absX > 0.55) & (absX < 7.10), 0.0022, 0.48, 0.30, edge_wear=0.24)
    add_groove(np.abs(c_frac - 0.68) * chord, is_wing & (absX > 0.55) & (absX < 7.10), 0.0022, 0.50, 0.32, edge_wear=0.24)
    for wx in (0.75, 1.45, 2.05, 2.95, 3.80, 4.65, 5.50, 6.35, 7.10):
        add_groove(np.abs(absX - wx), is_wing_all & (c_frac > 0.04) & (c_frac < 0.94), 0.0020, 0.38, 0.24, edge_wear=0.20)

    # Tailplane & twin fin structural seams
    add_groove(np.abs(Y + 6.95), is_tail & (absX < 3.25), 0.0019, 0.34, 0.22)
    add_groove(np.abs(Y + 7.25), is_tail & (absX < 3.25), 0.0019, 0.34, 0.22)
    for tx in (0.80, 1.60, 2.43, 3.00):
        add_groove(np.abs(absX - tx), is_tail & (Z < 0.62), 0.0018, 0.30, 0.18)
    for fz in (0.82, 1.15, 1.48):
        add_groove(np.abs(Z - fz), is_fin_area, 0.0018, 0.30, 0.18)

    # Spinner backplate seam & mounting screws
    add_groove(np.abs(Y - 2.16), is_spinner, 0.0022, 0.40, 0.26, edge_wear=0.40)

    # Dense flush-rivet rows along major fuselage, boom & wing panel seams
    riv_y = np.abs(((Y + 0.022) % 0.044) - 0.022)
    riv_x = np.abs(((absX + 0.022) % 0.044) - 0.022)

    riv_nac_d = np.full((H, W), 1.0, dtype=np.float32)
    for rz in (-0.55, -0.26, 0.02, 0.28):
        riv_nac_d = np.minimum(riv_nac_d, np.hypot(np.abs(Z - rz) - 0.015, riv_y))
    riv_nac = np.where(is_nacelle, 1.0 - smoothstep(0.0020, 0.0038, riv_nac_d), 0.0)

    riv_boom_d = np.full((H, W), 1.0, dtype=np.float32)
    for b_ang in (-2.1, -1.05, 0.0, 1.05, 2.1):
        ang_d = np.abs(((boom_angle - b_ang + math.pi) % math.tau) - math.pi) * 0.48
        riv_boom_d = np.minimum(riv_boom_d, np.hypot(np.abs(ang_d) - 0.015, riv_y))
    riv_boom = np.where(is_boom, 1.0 - smoothstep(0.0020, 0.0038, riv_boom_d), 0.0)

    riv_wing_d = np.minimum(
        np.hypot(np.abs((c_frac - 0.28) * chord) - 0.016, riv_x),
        np.hypot(np.abs((c_frac - 0.68) * chord) - 0.016, riv_x),
    )
    riv_wing = np.where(is_wing, 1.0 - smoothstep(0.0020, 0.0038, riv_wing_d), 0.0)

    riv_all = np.maximum.reduce([riv_nac, riv_boom, riv_wing])
    height[:] -= riv_all * 0.14
    cavity[:] *= 1.0 - riv_all * 0.08

    # Subtle stressed-skin Alclad oil-canning across large metal bays
    oil_can = (
        np.sin(Y * 8.2 + n_broad * 3.0) * np.sin((absX + Z) * 9.5 + n_mid * 2.4) * 0.044
        + (n_mid - 0.5) * 0.034
        + (n_micro - 0.5) * 0.014
    )
    height[:] += oil_can

    # Tangent-space normal map (OpenGL +Y)
    h_img = Image.fromarray(np.uint8(np.clip((height * 0.28 + 0.5) * 255.0, 0, 255)))
    h_smooth = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.65)), dtype=np.float32) / 255.0
    dy, dx = np.gradient(h_smooth)
    strength = 2.85
    nx = -dx * strength
    ny = +dy * strength
    nz = np.ones_like(nx)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    normal_rgb = np.stack([nx * inv_len, ny * inv_len, nz * inv_len], axis=-1)
    normal_u8 = np.uint8(np.clip((normal_rgb * 0.5 + 0.5) * 255.0, 0, 255))
    del h_img, h_smooth, dx, dy, nx, ny, nz, inv_len, normal_rgb, height

    # =========================================================================
    # 6. PHYSICALLY BASED ALCLAD ORM + TURBO / ALLISON EXHAUST & GUN WEATHERING
    # =========================================================================
    print("[p38j-skin] Computing natural Alclad PBR ORM, turbo/exhaust soot & cordite fouling...")

    # Bare Alclad: satin-polished natural wartime aluminum (metallic 0.80..0.88, roughness 0.28..0.42)
    # Catches sunlight authentically without whiteout specular clipping or plastic glare!
    up_ox = np.clip(Nz, 0.0, 1.0)
    alclad_rough = (
        0.28
        + 0.10 * panel_hash
        + 0.055 * up_ox * (0.6 + 0.4 * n_broad)
        + 0.038 * (n_mid - 0.5)
        + 0.028 * (n_stream - 0.5)
    ).astype(np.float32)
    alclad_metal = (0.80 + 0.08 * (1.0 - panel_hash) - 0.04 * up_ox * n_broad).astype(np.float32)

    # Spinners slightly cleaner polished aluminum
    alclad_rough = np.where(is_spinner, 0.21 + 0.05 * n_mid, alclad_rough)
    alclad_metal = np.where(is_spinner, 0.90, alclad_metal)

    # Heat-tinted Inconel shrouds: slightly rougher oxidized stainless steel
    alclad_rough = np.where(is_inconel, 0.38 + 0.10 * n_mid, alclad_rough)
    alclad_metal = np.where(is_inconel, 0.78, alclad_metal)

    # Matte painted markings (dielectric): strong PBR contrast against bare aluminum!
    painted_rough = (
        0.58
        + 0.22 * ag_total          # ANA 613 OD anti-glare is dead matte (~0.80)
        + 0.10 * stripe_total      # Field-painted D-Day stripes (~0.68)
        + 0.28 * wing_walk_m       # Gritty non-slip walkway (~0.86)
        + 0.07 * (n_broad - 0.5)
    ).astype(np.float32)

    roughness = alclad_rough * (1.0 - paint_mask) + painted_rough * paint_mask
    metallic = alclad_metal * (1.0 - paint_mask) + 0.03 * paint_mask

    # --- A. Boom-Top General Electric B-33 Turbosupercharger Soot Plumes ---
    # Streams aft from turbo well (Y = -2.88, |X| = 2.43) all the way over boom D-Day stripes!
    d_turbo = np.clip(-2.85 - Y, 0.0, 4.4)
    turbo_sigma_x = 0.16 + 0.085 * (d_turbo / 3.5)
    turbo_trail = smoothstep(0.0, 0.16, d_turbo) * (1.0 - smoothstep(1.80, 4.25, d_turbo))
    turbo_turb = 0.78 + 0.38 * n_stream + 0.18 * (n_fine - 0.5)
    turbo_surf = (is_boom | is_turbo_shroud) & (Nz > 0.12) & (Y < -2.75) & (Y > -7.20)
    turbo_core = np.where(
        turbo_surf,
        np.exp(-((boom_dx / turbo_sigma_x) ** 2)) * turbo_trail * turbo_turb * 0.62,
        0.0,
    )
    turbo_halo = np.where(
        turbo_surf,
        np.exp(-((boom_dx / (turbo_sigma_x * 1.75)) ** 2)) * turbo_trail * (0.65 + 0.35 * n_broad) * 0.34,
        0.0,
    )
    turbo_lead = np.where(
        turbo_surf,
        np.exp(-((boom_dx / (turbo_sigma_x * 0.55)) ** 2))
        * smoothstep(0.0, 0.18, d_turbo) * (1.0 - smoothstep(0.70, 2.00, d_turbo)) * 0.24,
        0.0,
    )
    turbo_core = np.clip(turbo_core, 0.0, 0.76)
    albedo = albedo * (1.0 - turbo_halo[:, :, None]) + COL_SOOT_BROWN[None, None, :] * turbo_halo[:, :, None]
    albedo = albedo * (1.0 - turbo_core[:, :, None]) + COL_SOOT_DARK[None, None, :] * turbo_core[:, :, None]
    albedo = albedo * (1.0 - turbo_lead[:, :, None]) + COL_SOOT_LEAD[None, None, :] * turbo_lead[:, :, None]

    # --- B. Forward Allison V-1710 Exhaust Streaks along Boom Engine Cowlings ---
    d_ex = np.clip(1.55 - Y, 0.0, 2.6)
    ex_z_ctr = -0.11 - 0.03 * d_ex
    ex_sig_z = 0.065 + 0.055 * (d_ex / 2.2)
    ex_trail = smoothstep(0.0, 0.12, d_ex) * (1.0 - smoothstep(0.85, 2.40, d_ex))
    ex_surf = is_boom & (np.abs(Nx) > 0.45) & (Y < 1.60) & (Y > -1.05)
    ex_soot = np.where(
        ex_surf,
        np.exp(-(((Z - ex_z_ctr) / ex_sig_z) ** 2)) * ex_trail * (0.76 + 0.36 * n_stream) * 0.52,
        0.0,
    )
    ex_soot = np.clip(ex_soot, 0.0, 0.68)
    albedo = albedo * (1.0 - ex_soot[:, :, None] * 0.50) + COL_SOOT_BROWN[None, None, :] * (ex_soot[:, :, None] * 0.50)
    albedo = albedo * (1.0 - ex_soot[:, :, None] * 0.55) + COL_SOOT_DARK[None, None, :] * (ex_soot[:, :, None] * 0.55)

    # --- C. Nose Gun-Port Cordite Blast Staining (20 mm Hispano + 4x .50 cal M2) ---
    d_gun = np.clip(3.66 - Y, 0.0, 1.15)
    gun_trail = smoothstep(0.0, 0.06, d_gun) * (1.0 - smoothstep(0.28, 1.05, d_gun))
    gun_soot = np.zeros((H, W), dtype=np.float32)
    for gx, gz in ((0.0, -0.245), (-0.22, -0.14), (0.22, -0.14), (-0.22, -0.34), (0.22, -0.34)):
        g_sig = 0.055 + 0.055 * d_gun
        g_d = np.hypot(X - gx, Z - gz)
        gun_soot = np.maximum(
            gun_soot,
            np.where(is_nacelle & (Y > 2.50), np.exp(-((g_d / g_sig) ** 2)) * gun_trail * (0.70 + 0.40 * n_stream_fine) * 0.52, 0.0),
        )
    albedo = albedo * (1.0 - gun_soot[:, :, None]) + COL_SOOT_DARK[None, None, :] * gun_soot[:, :, None]

    soot_total = np.clip(np.maximum.reduce([turbo_core, ex_soot, gun_soot]), 0.0, 1.0)
    roughness = np.maximum(roughness, 0.55 + 0.36 * soot_total)
    metallic *= 1.0 - 0.85 * soot_total

    # --- D. Wing-Root Crew Scuffing & Painted-Edge Micro-Chipping ---
    root_scuff = is_wing & (Nz > 0.40) & (absX > 0.58) & (absX < 1.90) & (c_frac > 0.45)
    dirt_w = np.where(
        root_scuff,
        np.clip((1.0 - smoothstep(0.68, 1.85, absX)) * (0.45 + 0.55 * n_mid) * 0.28, 0.0, 0.34),
        0.0,
    )
    albedo = albedo * (1.0 - dirt_w[:, :, None]) + COL_DIRT[None, None, :] * dirt_w[:, :, None]
    roughness = np.clip(roughness + 0.20 * dirt_w, 0.16, 0.96)

    chip_grain = 0.38 * n_fine + 0.62 * n_micro
    chip_cluster = smoothstep(0.46, 0.76, 0.65 * n_mid + 0.35 * n_broad)
    paint_chips = np.where(
        (paint_mask > 0.35) & ((wear_edge_prox > 0.08) | (is_wing_all & (c_frac < 0.04))),
        smoothstep(0.64, 0.77, chip_grain + 0.07 * wear_edge_prox) * chip_cluster * 0.60,
        0.0,
    )
    albedo = albedo * (1.0 - paint_chips[:, :, None]) + COL_ALCLAD_BRIGHT[None, None, :] * paint_chips[:, :, None]
    metallic = np.clip(metallic + 0.80 * paint_chips, 0.0, 0.92)
    roughness = roughness * (1.0 - paint_chips) + 0.26 * paint_chips

    # --- E. Allison Chin-Radiator & Boom/Nacelle Belly Oil/Coolant Seepage ---
    oil_streaks = smoothstep(0.56, 0.78, 0.60 * n_stream + 0.40 * n_stream_fine)
    oil_boom = np.where(is_boom & (Nz < -0.32) & (Y > -4.8) & (Y < 1.2), oil_streaks * 0.42, 0.0)
    oil_nac = np.where(is_nacelle & (Nz < -0.35) & (Y > -2.0) & (Y < 2.8), oil_streaks * 0.30, 0.0)
    oil_w = np.maximum(oil_boom, oil_nac)
    albedo = albedo * (1.0 - oil_w[:, :, None]) + COL_OIL[None, None, :] * oil_w[:, :, None]
    roughness = roughness * (1.0 - oil_w) + 0.22 * oil_w
    metallic *= 1.0 - 0.70 * oil_w

    # --- F. Panel-Line Cavity & Cycles AO Darkening ---
    cav_img = Image.fromarray(np.uint8(np.clip(cavity * 255.0, 0, 255)))
    cavity_s = np.asarray(cav_img.filter(ImageFilter.GaussianBlur(0.60)), dtype=np.float32) / 255.0
    del cav_img, cavity

    combined_ao = np.clip(ao_4k * cavity_s, 0.0, 1.0)
    albedo *= (0.76 + 0.24 * cavity_s)[:, :, None]
    albedo *= (0.85 + 0.15 * ao_4k)[:, :, None]
    roughness = np.clip(roughness + (1.0 - cavity_s) * 0.22, 0.16, 0.96)

    # =========================================================================
    # 7. SAVE 4K ALBEDO, 4K NORMAL, 2K ORM & 2K AO
    # =========================================================================
    print("[p38j-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "p38j_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "p38j_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "p38j_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "p38j_camo_ao.png", optimize=True)

    bare_wing = is_wing & (paint_mask < 0.1) & valid
    print(
        f"  [stats] bare-wing mean rough: {roughness[bare_wing].mean():.3f} "
        f"(metallic {metallic[bare_wing].mean():.2f}), "
        f"boom mean metallic: {metallic[is_boom & valid].mean():.2f}, "
        f"turbo/ex/gun soot max: {soot_total.max():.2f}"
    )
    for fn in ("p38j_paint_albedo.png", "p38j_camo_normal.png", "p38j_camo_orm.png", "p38j_camo_ao.png"):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_p38j_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
