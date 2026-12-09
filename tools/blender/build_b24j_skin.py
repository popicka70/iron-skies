"""4K photoreal PBR surface & paint synthesizer for the Consolidated B-24J-155-CO Liberator.

100% original procedural textures (Protected ADR-0015; zero external image inputs).

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`b24j_camo_ao.png`) baked by `build_b24j.py` and writes:

    <texture_dir>/b24j_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/b24j_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/b24j_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/b24j_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity (matching art/aircraft/b24j/scheme.json):
    Consolidated B-24J-155-CO Liberator, serial 44-40250, codes RN-O
    703rd Bomb Squadron, 445th Bomb Group, 2nd Air Division, 8th Air Force,
    RAF Tibenham, December 1944.
    Natural bare Alclad 24S-T aluminium airframe with panel-by-panel tonal and
    roughness variation, silver-doped fabric ailerons/elevators/rudders with rib
    stitching, matte ANA 613 Olive Drab nose anti-glare panel, gritty non-skid
    Davis wing walkways & red NO STEP warning borders, crisp vector USAAF
    Star-and-Bar national insignias, starboard wing Circle-F, black outer oval
    tail fins bisected by a horizontal white 2nd AD band and black O, inner fin
    440250 serials, non-mirrored RN / O fuselage codes, recessed panel seams,
    flush rivet rows, Dzus cowl fasteners, bomb-bay roller-shutter corrugation,
    inspection hatches, and 4x Pratt & Whitney R-1830 cowl/turbosupercharger
    exhaust soot and oil seepage streaks.

Usage:
    python3 tools/blender/build_b24j_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated 1944 USAAF 8th AF Alclad & marking colours (sRGB 0..1)
# ---------------------------------------------------------------------------

COL_ALCLAD_BASE = np.array([164, 169, 174], dtype=np.float32) / 255.0     # Bare Alclad 24S-T
COL_ALCLAD_BRIGHT = np.array([175, 180, 185], dtype=np.float32) / 255.0   # Fresh rolled sheet (subtle!)
COL_ALCLAD_WARM = np.array([154, 158, 162], dtype=np.float32) / 255.0     # Oxidized dull sheet (subtle!)
COL_ALCLAD_COOL = np.array([169, 175, 182], dtype=np.float32) / 255.0     # Polished alloy sheet
COL_FABRIC = np.array([154, 160, 164], dtype=np.float32) / 255.0          # Silver-doped control fabric
COL_INCONEL = np.array([130, 120, 110], dtype=np.float32) / 255.0         # Heat-tinted turbo shroud
COL_INCONEL_HOT = np.array([98, 82, 70], dtype=np.float32) / 255.0        # Scorched stainless duct
COL_OLIVE_DRAB = np.array([66, 70, 44], dtype=np.float32) / 255.0         # ANA 613 OD anti-glare
COL_INSIGNIA_BLUE = np.array([29, 44, 84], dtype=np.float32) / 255.0      # USAAF Insignia Blue
COL_INSIGNIA_WHITE = np.array([224, 222, 214], dtype=np.float32) / 255.0  # Aged Insignia White
COL_FIN_WHITE = np.array([228, 226, 218], dtype=np.float32) / 255.0       # 2nd AD tail stripe white
COL_CODE_BLACK = np.array([23, 24, 26], dtype=np.float32) / 255.0         # Matte tactical black
COL_WALKWAY = np.array([34, 35, 36], dtype=np.float32) / 255.0            # Gritty non-slip walkway
COL_STENCIL_RED = np.array([154, 36, 32], dtype=np.float32) / 255.0       # NO STEP / warning red
COL_STENCIL_YELLOW = np.array([196, 152, 34], dtype=np.float32) / 255.0   # Fuel filler stencil yellow
COL_ZINC_PRIMER = np.array([124, 136, 58], dtype=np.float32) / 255.0      # Zinc Chromate primer
COL_SOOT_DARK = np.array([22, 20, 19], dtype=np.float32) / 255.0          # Charcoal exhaust soot
COL_SOOT_BROWN = np.array([58, 46, 35], dtype=np.float32) / 255.0         # Warm burnt-carbon halo
COL_SOOT_LEAD = np.array([94, 86, 74], dtype=np.float32) / 255.0          # 100-octane TEL lead streak
COL_OIL = np.array([26, 21, 16], dtype=np.float32) / 255.0                # Radial oil seepage
COL_DIRT = np.array([84, 76, 62], dtype=np.float32) / 255.0               # Wing walkway dust/scuff

# Exact B-24J geometry references matching tools/blender/build_b24j.py
COG_S = 7.85
ENGINE_X = (3.3782, 7.7978)
ENGINE_Y = (COG_S - 5.24, COG_S - 5.45)  # (+2.61, +2.40)
ENGINE_Z = (0.62, 0.68)

# Davis wing leading-edge and trailing-edge stations (abs_x, le_y, te_y)
_WING_X = np.array([0.0, 1.33, 2.44, 4.22, 6.80, 8.64, 10.0, 12.0, 14.0, 15.5, 16.3, 16.6, 16.765], dtype=np.float32)
_WING_LE_Y = COG_S - np.array([6.63, 6.65, 6.73, 6.81, 6.98, 7.10, 7.18, 7.31, 7.44, 7.54, 7.62, 7.80, 8.17], dtype=np.float32)
_WING_TE_Y = COG_S - np.array([10.65, 10.59, 10.48, 10.31, 10.07, 9.90, 9.77, 9.59, 9.42, 9.24, 9.00, 8.73, 8.37], dtype=np.float32)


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
    out = a * (1.0 - dx) * (1.0 - dy) + b * dx * (1.0 - dy) + c * (1.0 - dx) * dy + d * dx * dy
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

    if ch == "R":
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
    elif ch == "N":
        rect(x0, y0, x0 + s, y1)
        rect(x1 - s, y0, x1, y1)
        poly([(x0, y0), (x0 + s * 1.05, y0), (x1, y1), (x1 - s * 1.05, y1)])
    elif ch == "O":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.polygon([
            (x0 + s + c * 0.35, y0 + s), (x1 - s - c * 0.35, y0 + s),
            (x1 - s, y0 + s + c * 0.35), (x1 - s, y1 - s - c * 0.35),
            (x1 - s - c * 0.35, y1 - s), (x0 + s + c * 0.35, y1 - s),
            (x0 + s, y1 - s - c * 0.35), (x0 + s, y0 + s + c * 0.35),
        ], fill=0)
    elif ch == "F":
        rect(x0, y0, x0 + s, y1)
        rect(x0, y0, x1, y0 + s)
        rect(x0, ym - s * 0.48, x1 - w * 0.16, ym + s * 0.52)
    elif ch == "0":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, y1 - s], fill=0)
    elif ch == "2":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - s * 0.1),
            (x1 - c, ym + s * 0.35), (x0 + s, y1 - s), (x1, y1 - s),
            (x1, y1), (x0, y1), (x0, y1 - s * 1.05), (x1 - s, ym),
            (x1 - s, y0 + s), (x0 + s, y0 + s), (x0 + s, y0 + h * 0.28),
            (x0, y0 + h * 0.28), (x0, y0 + c),
        ])
    elif ch == "4":
        poly([(x0 + w * 0.55, y0), (x0 + w * 0.55 + s, y0), (x0 + s, ym + s * 0.2), (x0, ym + s * 0.2)])
        rect(x0, ym, x1, ym + s)
        rect(x0 + w * 0.55, y0, x0 + w * 0.55 + s, y1)
    elif ch == "5":
        rect(x0, y0, x1, y0 + s)
        rect(x0, y0, x0 + s, ym + s * 0.3)
        poly([
            (x0, ym - s * 0.35), (x1 - c, ym - s * 0.35), (x1, ym - s * 0.35 + c),
            (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c),
            (x0, y1 - h * 0.26), (x0 + s, y1 - h * 0.26), (x0 + s, y1 - s),
            (x1 - s, y1 - s), (x1 - s, ym + s * 0.50), (x0, ym + s * 0.50),
        ])
    elif ch == "-":
        rect(x0 + w * 0.12, ym - s * 0.45, x1 - w * 0.12, ym + s * 0.45)


def rasterize_usaaf_string(
    text: str,
    u_centers_m: list[float],
    v_center_m: float,
    height_m: float,
    width_m: float,
    stroke_m: float,
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 220,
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


def wing_le_te_b24(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Piecewise-linear B-24J Davis wing leading-edge and trailing-edge Y vs |X|."""
    le_y = np.interp(abs_x, _WING_X, _WING_LE_Y).astype(np.float32)
    te_y = np.interp(abs_x, _WING_X, _WING_TE_Y).astype(np.float32)
    return le_y, te_y


# ---------------------------------------------------------------------------
# Main 4K Photoreal Alclad Synthesis Pipeline
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, texture_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("[b24j-skin] Loading 4K geometry buffers & 2K Cycles AO...")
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
        ao_path = out / "b24j_camo_ao.png"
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
    print("[b24j-skin] Generating deterministic 3D Alclad grain, panel & airflow noise...")
    n_broad = value_noise_3d(X, Y, Z, 0.85, 1409)
    n_mid = value_noise_3d(X, Y, Z, 3.8, 2521)
    n_fine = value_noise_3d(X, Y, Z, 15.0, 3637)
    n_micro = value_noise_3d(X, Y, Z, 52.0, 4751)
    n_stream = value_noise_3d(X * 2.2, Y * 0.24, Z * 2.2, 2.2, 5867)
    n_stream_fine = value_noise_3d(X * 5.0, Y * 0.50, Z * 5.0, 4.4, 6977)

    is_fuse = (tag == 0)
    is_wing = (tag == 1)
    is_nacelle = (tag == 2)
    is_tailplane = (tag == 3)
    is_fin = (tag == 4)
    is_ctrl = (tag == 5)
    is_door = (tag == 6)
    is_fairing = (tag == 7)

    is_wing_ctrl = is_ctrl & (Y > -4.0)
    is_aileron = is_wing_ctrl & (absX > 9.20)
    is_flap = is_wing_ctrl & (absX <= 9.20)
    is_rudder = is_ctrl & (Y <= -4.0) & (absX > 3.50)
    is_elevator = is_ctrl & (Y <= -4.0) & (absX <= 3.50)
    is_fin_all = is_fin | is_rudder
    is_wing_all = is_wing | is_wing_ctrl
    is_fabric = is_aileron | is_elevator | is_rudder

    le_y, te_y = wing_le_te_b24(absX)
    chord = np.maximum(le_y - te_y, 0.35)
    c_frac = np.clip((le_y - Y) / chord, 0.0, 1.0)

    # Nearest nacelle centerline (inner 3.3782 or outer 7.7978)
    use_outer_eng = absX > 5.58
    eng_cx = np.where(use_outer_eng, ENGINE_X[1], ENGINE_X[0]).astype(np.float32)
    eng_cy = np.where(use_outer_eng, ENGINE_Y[1], ENGINE_Y[0]).astype(np.float32)
    eng_cz = np.where(use_outer_eng, ENGINE_Z[1], ENGINE_Z[0]).astype(np.float32)
    nac_dx = absX - eng_cx
    nac_dz = Z - eng_cz
    nac_dy = eng_cy - Y  # positive moving aft from prop plane
    nac_ang = np.arctan2(nac_dz, nac_dx)

    # =========================================================================
    # 2. BARE ALCLAD 24S-T MULTI-SHEET ALUMINUM + FABRIC + ANTI-GLARE
    # =========================================================================
    print("[b24j-skin] Synthesizing Alclad sheet-metal panels, fabric surfaces & OD anti-glare...")

    fuse_y_stops = np.array(
        [-11.8, -10.8, -9.8, -8.8, -7.8, -6.8, -5.8, -4.8, -3.8, -2.7, -1.5, -0.3, 0.9, 2.1, 3.3, 4.3, 5.4, 6.4],
        dtype=np.float32,
    )
    fuse_z_stops = np.array([-1.55, -1.10, -0.58, -0.05, 0.48, 0.98], dtype=np.float32)
    fuse_y_bins = np.searchsorted(fuse_y_stops, Y).astype(np.int32)
    fuse_z_bins = np.searchsorted(fuse_z_stops, Z).astype(np.int32)

    wing_x_stops = np.array(
        [1.18, 2.35, 3.38, 4.55, 5.80, 6.90, 7.80, 9.26, 10.65, 12.05, 13.45, 14.85, 16.25],
        dtype=np.float32,
    )
    wing_x_bins = np.searchsorted(wing_x_stops, absX).astype(np.int32)
    wing_c_bins = np.searchsorted(np.array([0.24, 0.50, 0.74], dtype=np.float32), c_frac).astype(np.int32)

    nac_y_stops = np.array([0.35, 0.95, 1.55, 2.15, 2.75], dtype=np.float32)
    nac_y_bins = np.searchsorted(nac_y_stops, nac_dy).astype(np.int32)
    nac_ang_bins = np.floor(((nac_ang + math.pi) / math.tau) * 6.0).astype(np.int32)

    fin_z_stops = np.array([-0.10, 0.45, 1.00, 1.55, 2.10], dtype=np.float32)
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

    # Authentic subtle B-24J multi-sheet Alclad tonal variation (no harsh checkerboard!)
    alclad_t = np.clip(0.22 + 0.68 * panel_hash, 0.0, 1.0)
    bare_metal = (
        COL_ALCLAD_WARM[None, None, :] * (1.0 - alclad_t[:, :, None])
        + COL_ALCLAD_BRIGHT[None, None, :] * alclad_t[:, :, None]
    )
    cool_mix = np.clip(0.26 * panel_hash2, 0.0, 0.26)
    bare_metal = bare_metal * (1.0 - cool_mix[:, :, None]) + COL_ALCLAD_COOL[None, None, :] * cool_mix[:, :, None]

    # Subtle fuselage belly tone shift & upper spine sheen matching scheme.json character
    belly_darken = np.where(is_fuse & (Z < -1.10), 0.95, 1.0).astype(np.float32)
    spine_bright = np.where(is_fuse & (Z > 0.50) & (Y < -2.6), 1.025, 1.0).astype(np.float32)
    bare_metal *= (belly_darken * spine_bright)[:, :, None]

    # Brushed / rolled sheet-metal grain (continuous airflow-aligned aluminum luster)
    grain = (
        0.968
        + 0.056 * (n_broad - 0.5)
        + 0.044 * (n_stream - 0.5)
        + 0.024 * (n_fine - 0.5)
        + 0.014 * (n_micro - 0.5)
    )
    albedo = bare_metal * grain[:, :, None]

    # Silver-doped fabric control surfaces (ailerons, elevators, inner rudders)
    fabric_col = COL_FABRIC[None, None, :] * (
        0.95 + 0.06 * (n_broad[:, :, None] - 0.5) + 0.03 * (n_fine[:, :, None] - 0.5)
    )
    albedo = np.where(is_fabric[:, :, None], fabric_col, albedo)

    # Heat-tinted Inconel / stainless steel panels around the 4 lower-side turbosupercharger bays
    turbo_bay = (
        is_nacelle
        & (nac_dy > 1.55)
        & (nac_dy < 2.85)
        & (nac_dz < -0.15)
        & (np.abs(nac_dx) < 0.62)
    )
    heat_t = np.clip(0.35 + 0.50 * n_mid + 0.25 * (n_stream - 0.5), 0.0, 1.0)
    inconel_col = (
        COL_INCONEL[None, None, :] * (1.0 - heat_t[:, :, None])
        + COL_INCONEL_HOT[None, None, :] * heat_t[:, :, None]
    ) * (0.95 + 0.08 * (n_fine[:, :, None] - 0.5))
    albedo = np.where(turbo_bay[:, :, None], inconel_col, albedo)

    # Landing gear bay doors (tag == 6): inner face Zinc Chromate Yellow-Green, outer face Alclad
    door_inner = is_door & (
        ((absX < 1.2) & ((X * Nx) < -0.25))
        | ((absX >= 1.2) & (Nz > 0.25))
    )
    albedo = np.where(
        door_inner[:, :, None],
        COL_ZINC_PRIMER[None, None, :] * (0.92 + 0.12 * n_mid[:, :, None]),
        albedo,
    )

    # Matte ANA 613 Olive Drab anti-glare panel forward of flight-deck windscreen (Y in [4.23, 6.53])
    ag_t = np.clip((Y - 4.23) / (6.53 - 4.23), 0.0, 1.0)
    ag_half_w = 0.70 * (1.0 - ag_t) + 0.44 * ag_t
    ag_mask = np.where(
        is_fuse & (Y > 4.20) & (Y < 6.56) & (Z > 0.05) & (Nz > 0.30),
        smoothstep(ag_half_w + 0.012, ag_half_w - 0.012, absX)
        * smoothstep(4.21, 4.26, Y)
        * smoothstep(6.55, 6.50, Y),
        0.0,
    )
    od_col = COL_OLIVE_DRAB[None, None, :] * (
        0.92 + 0.12 * (n_broad[:, :, None] - 0.5) + 0.05 * (n_mid[:, :, None] - 0.5)
    )
    albedo = albedo * (1.0 - ag_mask[:, :, None]) + od_col * ag_mask[:, :, None]

    # =========================================================================
    # 3. 445TH BG RN-O HISTORICAL MARKINGS (EXACT scheme.json LAYOUT, 4K VECTOR!)
    # =========================================================================
    print("[b24j-skin] Painting 445th BG RN-O codes, Star-and-Bar, Circle-F & twin tail fins...")

    # --- A. Twin Oval Tail Fins (Black outer fins + White 2nd AD stripe + Black O + Inner 440250) ---
    fin_outer = is_fin_all & ((X * Nx) > 0.35)
    fin_inner_stbd = is_fin_all & (X > 3.50) & (Nx < -0.35)
    fin_inner_port = is_fin_all & (X < -3.50) & (Nx > 0.35)

    # Outer fin matte black base + horizontal white 2nd Air Division band (Z in [0.87, 1.52])
    fin_black_m = np.where(fin_outer, 1.0, 0.0).astype(np.float32)
    fin_white_band = np.where(
        fin_outer,
        smoothstep(0.862, 0.878, Z) * smoothstep(1.528, 1.512, Z),
        0.0,
    ).astype(np.float32)

    fin_u_range = (-12.0, -8.4)
    fin_v_range = (-0.5, 3.2)

    # Outer fin black 'O' centered on the white stripe at Y = -10.12, Z = 1.20
    fin_o_img = rasterize_usaaf_string(
        "O", [-10.12], 1.20, 0.44, 0.32, 0.075,
        fin_u_range, fin_v_range, ppm=220, mirror_u=False,
    )
    fin_outer_o = np.where(fin_outer, sample_2d(fin_o_img, Y, Z, fin_u_range, fin_v_range), 0.0)

    # Inner fin black serial '440250' at Y = -10.16, Z = 2.25 (reads L->R on BOTH inner faces!)
    # Port inner face (X < -3.5, Nx > 0): viewed from +X -> left is -Y, right is +Y -> mirror_u=False
    # Stbd inner face (X > +3.5, Nx < 0): viewed from -X -> left is +Y, right is -Y -> mirror_u=True
    ser_ys_port = [-10.56, -10.40, -10.24, -10.08, -9.92, -9.76]
    ser_ys_stbd = list(reversed(ser_ys_port))
    ser_port_img = rasterize_usaaf_string(
        "440250", ser_ys_port, 2.25, 0.22, 0.125, 0.028,
        fin_u_range, fin_v_range, ppm=240, mirror_u=False,
    )
    ser_stbd_img = rasterize_usaaf_string(
        "440250", ser_ys_stbd, 2.25, 0.22, 0.125, 0.028,
        fin_u_range, fin_v_range, ppm=240, mirror_u=True,
    )
    fin_ser_port = np.where(fin_inner_port, sample_2d(ser_port_img, Y, Z, fin_u_range, fin_v_range), 0.0)
    fin_ser_stbd = np.where(fin_inner_stbd, sample_2d(ser_stbd_img, Y, Z, fin_u_range, fin_v_range), 0.0)
    del fin_o_img, ser_port_img, ser_stbd_img

    # --- B. Fuselage USAAF Star-and-Bar & 703rd BS Squadron Codes `RN` + `O` ---
    fuse_stbd = is_fuse & (X > 0.45) & (Nx > 0.48) & (Y > -11.0) & (Y < -3.5)
    fuse_port = is_fuse & (X < -0.45) & (Nx < -0.48) & (Y > -11.0) & (Y < -3.5)
    fuse_flank = fuse_stbd | fuse_port

    sb_blue_f, sb_white_f = star_and_bar_masks(Y, Z, -7.65, -0.205, 0.58, star_up_sign=1.0)
    sb_blue_f = np.where(fuse_flank, sb_blue_f, 0.0)
    sb_white_f = np.where(fuse_flank, sb_white_f, 0.0)

    # Fuselage codes:
    # Starboard (+X, Nx > 0): left is -Y (tail), right is +Y (nose) -> mirror_u=False
    #   'RN' forward of star at Y=-5.64 -> 'R' at -5.84, 'N' at -5.42; 'O' aft at -9.36
    # Port (-X, Nx < 0): left is +Y (nose), right is -Y (tail) -> mirror_u=True
    #   'RN' forward of star at Y=-5.64 -> 'R' at -5.42, 'N' at -5.84; 'O' aft at -9.36
    fuse_u_range = (-10.6, -4.4)
    fuse_v_range = (-0.9, 0.5)
    rn_stbd_img = rasterize_usaaf_string(
        "RN", [-5.84, -5.42], -0.19, 0.50, 0.34, 0.082,
        fuse_u_range, fuse_v_range, ppm=200, mirror_u=False,
    )
    rn_port_img = rasterize_usaaf_string(
        "RN", [-5.42, -5.84], -0.19, 0.50, 0.34, 0.082,
        fuse_u_range, fuse_v_range, ppm=200, mirror_u=True,
    )
    o_fuse_img = rasterize_usaaf_string(
        "O", [-9.36], -0.19, 0.50, 0.35, 0.082,
        fuse_u_range, fuse_v_range, ppm=200, mirror_u=False,
    )
    m_code_stbd = np.where(
        fuse_stbd,
        np.maximum(
            sample_2d(rn_stbd_img, Y, Z, fuse_u_range, fuse_v_range),
            sample_2d(o_fuse_img, Y, Z, fuse_u_range, fuse_v_range),
        ),
        0.0,
    )
    m_code_port = np.where(
        fuse_port,
        np.maximum(
            sample_2d(rn_port_img, Y, Z, fuse_u_range, fuse_v_range),
            sample_2d(o_fuse_img, Y, Z, fuse_u_range, fuse_v_range),
        ),
        0.0,
    )
    del rn_stbd_img, rn_port_img, o_fuse_img

    # --- C. Davis Wing Star-and-Bar (Port Upper & Starboard Lower) + Starboard Upper Circle-F ---
    in_wing_up_l = is_wing_all & (Nz > 0.35) & (X < -8.8) & (X > -15.5)
    sb_blue_wu, sb_white_wu = star_and_bar_masks(X, Y, -11.70, -0.755, 0.72, star_up_sign=1.0)
    sb_blue_wu = np.where(in_wing_up_l, sb_blue_wu, 0.0)
    sb_white_wu = np.where(in_wing_up_l, sb_white_wu, 0.0)

    in_wing_lo_r = is_wing_all & (Nz < -0.35) & (X > 8.8) & (X < 15.5)
    sb_blue_wl, sb_white_wl = star_and_bar_masks(X, Y, 11.70, -0.755, 0.72, star_up_sign=1.0)
    sb_blue_wl = np.where(in_wing_lo_r, sb_blue_wl, 0.0)
    sb_white_wl = np.where(in_wing_lo_r, sb_white_wl, 0.0)

    # 445th BG Circle-F on Starboard Upper Wing (X = +9.90, Y = -0.74, R = 0.96 m)
    # Matte black disc with bare-Alclad 'F' knocked out (upright: top toward +Y LE, bars toward +X tip)
    in_wing_up_r = is_wing_all & (Nz > 0.35) & (X > 8.4) & (X < 11.5)
    cf_dist = np.hypot(X - 9.90, Y - (-0.74))
    cf_disc = np.where(in_wing_up_r, smoothstep(0.968, 0.952, cf_dist), 0.0)
    cf_u_range = (8.6, 11.2)
    cf_v_range = (-2.0, 0.5)
    cf_f_img = rasterize_usaaf_string(
        "F", [9.90], -0.72, 1.08, 0.68, 0.21,
        cf_u_range, cf_v_range, ppm=200, mirror_u=False,
    )
    cf_f_cutout = np.where(in_wing_up_r, sample_2d(cf_f_img, X, Y, cf_u_range, cf_v_range), 0.0)
    circle_f_black = np.clip(cf_disc * (1.0 - cf_f_cutout), 0.0, 1.0)
    del cf_f_img

    insignia_blue = np.maximum.reduce([sb_blue_f, sb_blue_wu, sb_blue_wl])
    insignia_white = np.maximum.reduce([sb_white_f, sb_white_wu, sb_white_wl])

    # --- D. Davis Wing Non-Skid Walkways, Red NO STEP Borders & Fuel Cap Stencil Rings ---
    # Authentic dark non-slip maintenance walkways along upper Davis wing center section
    # Clear of the 4 nacelle crowns (|X| = 3.38 +/- 0.85, 7.80 +/- 0.85)
    not_nac_crown = (np.abs(absX - ENGINE_X[0]) > 0.84) & (np.abs(absX - ENGINE_X[1]) > 0.84)
    wing_walk_m = np.where(
        is_wing & (Nz > 0.45) & (absX > 1.24) & (absX < 7.25) & not_nac_crown
        & (c_frac > 0.46) & (c_frac < 0.67),
        smoothstep(1.24, 1.28, absX) * smoothstep(7.25, 7.20, absX)
        * smoothstep(0.46, 0.48, c_frac) * smoothstep(0.67, 0.65, c_frac),
        0.0,
    )
    walk_red_line = np.where(
        is_wing_all & (Nz > 0.45) & (absX > 1.24) & (absX < 9.15) & (
            (np.abs(c_frac - 0.72) < 0.009)
            | ((np.abs(c_frac - 0.445) < 0.007) & (absX < 7.30) & not_nac_crown)
        ),
        0.88,
        0.0,
    )
    # Yellow rings around upper Davis wing fuel-filler caps between fuselage and outer nacelles
    cap_d = np.full((H, W), 1.0, dtype=np.float32)
    for fx, cf_cap in ((2.15, 0.34), (5.55, 0.34), (6.50, 0.34)):
        le_c, te_c = wing_le_te_b24(np.array(fx, dtype=np.float32))
        y_cap = float(le_c - cf_cap * (le_c - te_c))
        cap_d = np.minimum(cap_d, np.hypot(absX - fx, Y - y_cap))
    fuel_ring = np.where(
        is_wing & (Nz > 0.45) & (cap_d < 0.088),
        smoothstep(0.088, 0.075, cap_d) * smoothstep(0.052, 0.062, cap_d),
        0.0,
    )

    # Composite all painted markings cleanly onto Alclad albedo
    black_paint = np.maximum.reduce([
        fin_black_m * (1.0 - fin_white_band),
        fin_outer_o,
        fin_ser_port,
        fin_ser_stbd,
        m_code_stbd,
        m_code_port,
        circle_f_black,
    ])
    white_paint = np.maximum(fin_white_band * (1.0 - fin_outer_o), insignia_white)

    black_col = COL_CODE_BLACK[None, None, :] * (0.92 + 0.14 * (n_mid[:, :, None] - 0.5))
    fin_w_col = COL_FIN_WHITE[None, None, :] * (0.95 + 0.07 * (n_broad[:, :, None] - 0.5))

    albedo = albedo * (1.0 - fin_black_m[:, :, None]) + black_col * fin_black_m[:, :, None]
    albedo = albedo * (1.0 - fin_white_band[:, :, None]) + fin_w_col * fin_white_band[:, :, None]
    albedo = albedo * (1.0 - black_paint[:, :, None]) + black_col * black_paint[:, :, None]
    albedo = albedo * (1.0 - insignia_blue[:, :, None]) + COL_INSIGNIA_BLUE[None, None, :] * insignia_blue[:, :, None]
    albedo = albedo * (1.0 - insignia_white[:, :, None]) + COL_INSIGNIA_WHITE[None, None, :] * insignia_white[:, :, None]
    albedo = albedo * (1.0 - wing_walk_m[:, :, None]) + (
        COL_WALKWAY[None, None, :] * (0.86 + 0.26 * n_fine[:, :, None])
    ) * wing_walk_m[:, :, None]
    albedo = albedo * (1.0 - walk_red_line[:, :, None]) + COL_STENCIL_RED[None, None, :] * walk_red_line[:, :, None]
    albedo = albedo * (1.0 - fuel_ring[:, :, None]) + COL_STENCIL_YELLOW[None, None, :] * fuel_ring[:, :, None]

    paint_mask = np.clip(
        ag_mask + fin_black_m + fin_white_band + black_paint + insignia_blue + insignia_white
        + wing_walk_m + walk_red_line + fuel_ring + door_inner.astype(np.float32),
        0.0, 1.0,
    )

    # =========================================================================
    # 4. 4K PHYSICAL RELIEF: PANEL SEAMS, FLUSH RIVETS, BOMB-BAY SLATS, DZUS
    # =========================================================================
    print("[b24j-skin] Synthesizing 4K recessed Alclad panel seams, rivets, bomb-bay slats & Dzus...")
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

    # Fuselage circumferential bulkheads & longitudinal stringer seams
    for fy in fuse_y_stops:
        ew = 0.45 if fy > 3.0 else 0.18
        add_groove(np.abs(Y - float(fy)), is_fuse, 0.0038, 0.46, 0.30, edge_wear=ew)
    for fz in fuse_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fuse & (Y > -11.6) & (Y < 6.8), 0.0034, 0.38, 0.24, edge_wear=0.22)

    # Fuselage roller-shutter bomb-bay tracks & transverse corrugated slats (Y in [-3.90, +0.70], belly!)
    in_bomb_bay = is_fuse & (Y >= -3.92) & (Y <= 0.72) & (Nz < -0.35) & (absX < 0.95)
    # Center split seam + outer roller tracks
    add_groove(absX, in_bomb_bay, 0.0075, 0.72, 0.48, edge_wear=0.45)
    add_groove(np.abs(absX - 0.82), in_bomb_bay, 0.0060, 0.62, 0.40, edge_wear=0.35)
    # Fine transverse corrugated shutter slats along bomb-bay doors
    bb_slat = np.sin(Y * 32.0) * 0.14
    height[:] += np.where(in_bomb_bay & (absX < 0.80), bb_slat, 0.0)
    cavity[:] *= np.where(in_bomb_bay & (absX < 0.80), 0.92 + 0.08 * np.sin(Y * 32.0), 1.0)

    # Fuselage inspection hatches (forward nose service panels & aft fuselage crew hatch)
    for hy0, hy1, hz0, hz1 in (
        (4.55, 5.15, -0.95, -0.45),
        (2.35, 3.05, -0.95, -0.35),
        (-4.50, -3.95, -0.95, -0.30),
    ):
        hd = np.minimum(
            np.minimum(np.abs(Y - hy0), np.abs(Y - hy1)) + np.where((Z >= hz0) & (Z <= hz1), 0.0, 1.0),
            np.minimum(np.abs(Z - hz0), np.abs(Z - hz1)) + np.where((Y >= hy0) & (Y <= hy1), 0.0, 1.0),
        )
        add_groove(hd, is_fuse & (np.abs(Nx) > 0.55), 0.0038, 0.54, 0.36, edge_wear=0.55)

    # High-aspect Davis wing spars (24%, 50%, 74%) & spanwise Alclad sheets
    for cf_s, dep in ((0.24, 0.50), (0.50, 0.38), (0.74, 0.54)):
        add_groove(np.abs(c_frac - cf_s) * chord, is_wing_all & (absX > 1.15) & (absX < 16.3), 0.0040, dep, 0.32, edge_wear=0.28)
    for wx in wing_x_stops:
        add_groove(np.abs(absX - float(wx)), is_wing_all & (c_frac > 0.04) & (c_frac < 0.96), 0.0036, 0.40, 0.25, edge_wear=0.22)

    # Wing-underside fuel-tank & ammo access plates
    for ax0, ax1 in ((2.45, 3.05), (4.70, 5.40), (8.20, 8.95)):
        wd = np.minimum(
            np.minimum(np.abs(absX - ax0), np.abs(absX - ax1)) + np.where((c_frac >= 0.28) & (c_frac <= 0.46), 0.0, 1.0),
            np.minimum(np.abs(c_frac - 0.28) * chord, np.abs(c_frac - 0.46) * chord)
            + np.where((absX >= ax0) & (absX <= ax1), 0.0, 1.0),
        )
        add_groove(wd, is_wing & (Nz < -0.50), 0.0038, 0.48, 0.34, edge_wear=0.45)

    # 4 Pratt & Whitney R-1830 engine cowling seams & quick-release Dzus fasteners
    for ny_st in nac_y_stops:
        ew = 0.72 if ny_st < 1.60 else 0.22
        add_groove(np.abs(nac_dy - float(ny_st)), is_nacelle, 0.0038, 0.50, 0.34, edge_wear=ew)
    for n_ang in (-2.1, -1.05, 0.0, 1.05, 2.1):
        ang_d = np.abs(((nac_ang - n_ang + math.pi) % math.tau) - math.pi) * 0.72
        add_groove(ang_d, is_nacelle & (nac_dy > 0.22) & (nac_dy < 3.10), 0.0035, 0.38, 0.25, edge_wear=0.30)

    # Dzus fasteners around forward cowling rings (nac_dy = 0.35, 0.95, 1.55)
    dzus_ang_mod = np.abs(((nac_ang * 0.72 + 0.07) % 0.14) - 0.07)
    dzus_d = np.minimum(
        np.hypot(np.abs(nac_dy - 0.35), dzus_ang_mod),
        np.hypot(np.abs(nac_dy - 0.95), dzus_ang_mod),
    )
    dzus_d = np.minimum(dzus_d, np.hypot(np.abs(nac_dy - 1.55), dzus_ang_mod))
    dzus_ring = np.where(is_nacelle & (nac_dy < 1.70), np.exp(-((dzus_d - 0.009) / 0.0030) ** 2), 0.0)
    dzus_ctr = np.where(is_nacelle & (nac_dy < 1.70), 1.0 - smoothstep(0.0055, 0.0095, dzus_d), 0.0)
    height[:] -= dzus_ring * 0.42
    height[:] += dzus_ctr * 0.12
    cavity[:] *= 1.0 - dzus_ring * 0.32

    # Tailplane & twin oval fin panel seams + rudder trim tab outline
    for tx in (1.0, 2.0, 3.0, 3.7):
        add_groove(np.abs(absX - tx), is_tailplane | is_elevator, 0.0034, 0.36, 0.24)
    add_groove(np.abs(Y - (-9.65)), is_tailplane, 0.0034, 0.38, 0.24)
    for fz in fin_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fin_all, 0.0034, 0.38, 0.24)
    add_groove(np.abs(Y - (-10.00)), is_fin, 0.0034, 0.40, 0.26)
    # Rudder trim tab groove
    rt_d = np.minimum(
        np.minimum(np.abs(Z - 0.10), np.abs(Z - 1.25)) + np.where(Y < -11.15, 0.0, 1.0),
        np.abs(Y - (-11.15)) + np.where((Z >= 0.10) & (Z <= 1.25), 0.0, 1.0),
    )
    add_groove(rt_d, is_rudder, 0.0035, 0.45, 0.32)

    # Subtle fabric rib-stitching scallops on ailerons, elevators & rudders
    rib_wing = np.cos(absX * 26.0) * 0.065
    rib_tail = np.cos(absX * 28.0) * 0.060
    rib_rudd = np.cos(Z * 28.0) * 0.060
    height[:] += np.where(is_aileron, rib_wing, 0.0)
    height[:] += np.where(is_elevator, rib_tail, 0.0)
    height[:] += np.where(is_rudder, rib_rudd, 0.0)

    # Dense flush-rivet lines bordering fuselage, wing & nacelle seams
    riv_y = np.abs(((Y + 0.042) % 0.084) - 0.042)
    riv_x = np.abs(((absX + 0.045) % 0.090) - 0.045)

    riv_fuse_d = np.full((H, W), 1.0, dtype=np.float32)
    for rz in fuse_z_stops:
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Z - float(rz)) - 0.022, riv_y))
    riv_fuse = np.where(is_fuse, 1.0 - smoothstep(0.0040, 0.0075, riv_fuse_d), 0.0)

    riv_wing_d = np.minimum(
        np.hypot(np.abs((c_frac - 0.24) * chord) - 0.024, riv_x),
        np.hypot(np.abs((c_frac - 0.74) * chord) - 0.024, riv_x),
    )
    riv_wing = np.where(is_wing, 1.0 - smoothstep(0.0040, 0.0075, riv_wing_d), 0.0)

    riv_nac_d = np.minimum(
        np.hypot(np.abs(nac_dy - 0.95) - 0.022, np.abs(((nac_ang * 0.72 + 0.035) % 0.070) - 0.035)),
        np.hypot(np.abs(nac_dy - 2.15) - 0.022, np.abs(((nac_ang * 0.72 + 0.035) % 0.070) - 0.035)),
    )
    riv_nac = np.where(is_nacelle, 1.0 - smoothstep(0.0040, 0.0075, riv_nac_d), 0.0)

    riv_all = np.maximum.reduce([riv_fuse, riv_wing, riv_nac])
    height[:] -= riv_all * 0.16
    cavity[:] *= 1.0 - riv_all * 0.10

    # Subtle stressed-skin Alclad oil-canning across large bomber skin bays
    oil_can = (
        np.sin(Y * 5.6 + n_broad * 3.0) * np.sin((absX + Z) * 6.4 + n_mid * 2.4) * 0.048
        + (n_mid - 0.5) * 0.034
        + (n_micro - 0.5) * 0.014
    )
    height[:] += np.where(is_fabric, oil_can * 0.35, oil_can)

    # Tangent-space normal map (OpenGL +Y)
    h_img = Image.fromarray(np.uint8(np.clip((height * 0.28 + 0.5) * 255.0, 0, 255)))
    h_smooth = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.65)), dtype=np.float32) / 255.0
    dy, dx = np.gradient(h_smooth)
    strength = 3.10
    nx = -dx * strength
    ny = +dy * strength
    nz = np.ones_like(nx)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    normal_rgb = np.stack([nx * inv_len, ny * inv_len, nz * inv_len], axis=-1)
    normal_u8 = np.uint8(np.clip((normal_rgb * 0.5 + 0.5) * 255.0, 0, 255))
    del h_img, h_smooth, dx, dy, nx, ny, nz, inv_len, normal_rgb, height

    # =========================================================================
    # 5. PHYSICALLY BASED ALCLAD ORM + 4x R-1830 EXHAUST / TURBO / OIL STREAKS
    # =========================================================================
    print("[b24j-skin] Computing natural Alclad PBR ORM & 4x R-1830 exhaust/oil weathering...")

    up_ox = np.clip(Nz, 0.0, 1.0)
    alclad_rough = (
        0.29
        + 0.048 * panel_hash
        + 0.055 * up_ox * (0.6 + 0.4 * n_broad)
        + 0.042 * (n_mid - 0.5)
        + 0.034 * (n_stream - 0.5)
    ).astype(np.float32)
    alclad_metal = (0.81 + 0.045 * (1.0 - panel_hash) - 0.035 * up_ox * n_broad).astype(np.float32)

    # Silver-doped fabric control surfaces: satin-matte painted cloth, low metallic
    alclad_rough = np.where(is_fabric, 0.56 + 0.06 * n_mid, alclad_rough)
    alclad_metal = np.where(is_fabric, 0.16, alclad_metal)

    # Heat-tinted Inconel turbo shrouds: rougher oxidized stainless
    alclad_rough = np.where(turbo_bay, 0.40 + 0.10 * n_mid, alclad_rough)
    alclad_metal = np.where(turbo_bay, 0.76, alclad_metal)

    # Matte painted markings (dielectric): strong PBR contrast against bare Alclad!
    painted_rough = (
        0.60
        + 0.21 * ag_mask           # ANA 613 OD anti-glare is dead matte (~0.81)
        + 0.08 * fin_black_m       # Matte black tail fins (~0.68)
        + 0.26 * wing_walk_m       # Gritty non-slip walkway (~0.86)
        + 0.07 * (n_broad - 0.5)
    ).astype(np.float32)

    roughness = alclad_rough * (1.0 - paint_mask) + painted_rough * paint_mask
    metallic = alclad_metal * (1.0 - paint_mask) + 0.03 * paint_mask

    # --- A. 4x R-1830 Cowl-Flap & Turbosupercharger Exhaust Soot Plumes ---
    # Streams aft along all 4 engine nacelles AND across the Davis wing upper/lower trailing skin!
    soot_core = np.zeros((H, W), dtype=np.float32)
    soot_halo = np.zeros((H, W), dtype=np.float32)
    soot_lead = np.zeros((H, W), dtype=np.float32)

    for ex_x, ex_y, ex_z in zip(ENGINE_X, ENGINE_Y, ENGINE_Z):
        d_aft = np.clip((ex_y - 1.35) - Y, 0.0, 4.6)
        dx_e = absX - ex_x
        dz_e = Z - ex_z

        # 1. Lower/side turbosupercharger & cowl-flap plume along nacelle and under-wing
        sig_x = 0.26 + 0.14 * (d_aft / 3.8)
        trail = smoothstep(0.0, 0.25, d_aft) * (1.0 - smoothstep(1.90, 4.45, d_aft))
        turb = 0.76 + 0.40 * n_stream + 0.18 * (n_fine - 0.5)
        plume_surf = (is_nacelle | (is_wing_all & (Nz < -0.15))) & (Y < ex_y - 1.25) & (Y > ex_y - 5.90) & (dz_e < 0.25)
        sc = np.where(plume_surf, np.exp(-((dx_e / sig_x) ** 2)) * trail * turb * 0.56, 0.0)
        sh = np.where(plume_surf, np.exp(-((dx_e / (sig_x * 1.75)) ** 2)) * trail * (0.65 + 0.35 * n_broad) * 0.32, 0.0)
        sl = np.where(
            plume_surf,
            np.exp(-((dx_e / (sig_x * 0.55)) ** 2))
            * smoothstep(0.0, 0.25, d_aft) * (1.0 - smoothstep(0.95, 2.35, d_aft)) * 0.22,
            0.0,
        )
        np.maximum(soot_core, sc, out=soot_core)
        np.maximum(soot_halo, sh, out=soot_halo)
        np.maximum(soot_lead, sl, out=soot_lead)

        # 2. Authentic upper-wing cowl-flap exhaust & oil-mist wash behind each nacelle
        d_up = np.clip((ex_y - 1.25) - Y, 0.0, 4.1)
        sig_up = 0.40 + 0.18 * (d_up / 3.4)
        trail_up = smoothstep(0.0, 0.22, d_up) * (1.0 - smoothstep(1.50, 3.90, d_up))
        up_surf = (is_nacelle | is_wing_all) & (Nz > 0.20) & (Y < ex_y - 1.15) & (Y > ex_y - 5.40)
        sc_u = np.where(up_surf, np.exp(-((dx_e / sig_up) ** 2)) * trail_up * turb * 0.42, 0.0)
        sh_u = np.where(up_surf, np.exp(-((dx_e / (sig_up * 1.65)) ** 2)) * trail_up * 0.28, 0.0)
        np.maximum(soot_core, sc_u, out=soot_core)
        np.maximum(soot_halo, sh_u, out=soot_halo)

    soot_core = np.clip(soot_core, 0.0, 0.72)
    albedo = albedo * (1.0 - soot_halo[:, :, None]) + COL_SOOT_BROWN[None, None, :] * soot_halo[:, :, None]
    albedo = albedo * (1.0 - soot_core[:, :, None]) + COL_SOOT_DARK[None, None, :] * soot_core[:, :, None]
    albedo = albedo * (1.0 - soot_lead[:, :, None]) + COL_SOOT_LEAD[None, None, :] * soot_lead[:, :, None]

    roughness = np.maximum(roughness, 0.55 + 0.35 * soot_core)
    metallic *= 1.0 - 0.82 * soot_core

    # --- B. Radial Engine Oil Seepage (Nacelle Bellies & Bomb-Bay Belly Streaks) ---
    oil_streaks = smoothstep(0.54, 0.78, 0.60 * n_stream + 0.40 * n_stream_fine)
    oil_nac = np.where(is_nacelle & (Nz < -0.25) & (nac_dy > 0.35), oil_streaks * 0.44, 0.0)
    oil_belly = np.where(is_fuse & (Nz < -0.55) & (Y > -5.5) & (Y < 3.5), oil_streaks * 0.28, 0.0)
    oil_w = np.maximum(oil_nac, oil_belly)
    albedo = albedo * (1.0 - oil_w[:, :, None]) + COL_OIL[None, None, :] * oil_w[:, :, None]
    roughness = roughness * (1.0 - oil_w) + 0.22 * oil_w
    metallic *= 1.0 - 0.70 * oil_w

    # --- C. Crew Walkway Boot Scuffing & Painted-Edge Micro-Chipping ---
    walk_scuff = np.where(
        wing_walk_m > 0.25,
        np.clip((0.40 + 0.60 * n_mid) * 0.26, 0.0, 0.32),
        0.0,
    )
    albedo = albedo * (1.0 - walk_scuff[:, :, None]) + COL_DIRT[None, None, :] * walk_scuff[:, :, None]
    roughness = np.clip(roughness + 0.14 * walk_scuff, 0.18, 0.96)

    chip_grain = 0.38 * n_fine + 0.62 * n_micro
    chip_cluster = smoothstep(0.48, 0.78, 0.65 * n_mid + 0.35 * n_broad)
    paint_chips = np.where(
        (paint_mask > 0.35) & ((wear_edge_prox > 0.08) | (is_wing_all & (c_frac < 0.05))),
        smoothstep(0.66, 0.78, chip_grain + 0.06 * wear_edge_prox) * chip_cluster * 0.55,
        0.0,
    )
    albedo = albedo * (1.0 - paint_chips[:, :, None]) + COL_ALCLAD_BRIGHT[None, None, :] * paint_chips[:, :, None]
    metallic = np.clip(metallic + 0.78 * paint_chips, 0.0, 0.90)
    roughness = roughness * (1.0 - paint_chips) + 0.26 * paint_chips

    # --- D. Panel-Line Cavity & Cycles AO Darkening ---
    cav_img = Image.fromarray(np.uint8(np.clip(cavity * 255.0, 0, 255)))
    cavity_s = np.asarray(cav_img.filter(ImageFilter.GaussianBlur(0.60)), dtype=np.float32) / 255.0
    del cav_img, cavity

    combined_ao = np.clip(ao_4k * cavity_s, 0.0, 1.0)
    albedo *= (0.76 + 0.24 * cavity_s)[:, :, None]
    albedo *= (0.86 + 0.14 * ao_4k)[:, :, None]
    roughness = np.clip(roughness + (1.0 - cavity_s) * 0.22, 0.18, 0.96)

    # =========================================================================
    # 6. SAVE 4K ALBEDO, 4K NORMAL, 2K ORM & 2K AO
    # =========================================================================
    print("[b24j-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "b24j_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "b24j_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "b24j_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "b24j_camo_ao.png", optimize=True)

    bare_wing = is_wing & (paint_mask < 0.1) & valid
    print(
        f"  [stats] bare-wing mean rough: {roughness[bare_wing].mean():.3f} "
        f"(metallic {metallic[bare_wing].mean():.2f}), "
        f"fuse mean metallic: {metallic[is_fuse & (paint_mask < 0.1) & valid].mean():.2f}, "
        f"soot max: {soot_core.max():.2f}"
    )
    for fn in ("b24j_paint_albedo.png", "b24j_camo_normal.png", "b24j_camo_orm.png", "b24j_camo_ao.png"):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_b24j_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
