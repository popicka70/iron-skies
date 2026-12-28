"""4K photoreal PBR surface & paint synthesizer for the Hawker Typhoon Mk Ib.

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`typhoon_camo_ao.png`) baked by `build_typhoon.py` and writes:

    <texture_dir>/typhoon_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/typhoon_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/typhoon_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/typhoon_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity:
    Hawker Typhoon Mk Ib (late production 1944), serial MN526, codes TP-V
    No. 198 Squadron RAF, 2nd TAF, ALG B.10 Plumetot, Normandy, June 1944
    RAF Temperate Day Fighter Scheme (BS 381C Dark Green / Ocean Grey high
    demarcation over Medium Sea Grey undersides, 18-inch Sky Type S rear
    fuselage band & bulbous spinner, Identification Yellow outer wing leading
    edges, pure-vector Type B upperwing, Type C underwing & Type C1 fuselage
    roundels, Type C fin flash, June 1944 Normandy lower-wing & lower-fuselage
    black-and-white invasion stripes, red doped gun patches & 20 mm Hispano Mk II
    cordite fouling, NO STEP wing-root stencils, stressed-skin flush-riveted
    Alclad seams, Sabre cowling Dzus fasteners, fabric rib tapes on rudder /
    elevators / ailerons, and Napier Sabre IIA 12-stub exhaust staining).

Usage:
    python3 tools/blender/build_typhoon_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated 1944 RAF Day Fighter & Typhoon metal/fabric colours (sRGB 0..1)
# ---------------------------------------------------------------------------

COL_DARK_GREEN = np.array([62, 74, 49], dtype=np.float32) / 255.0        # BS 381C 241 MAP Dark Green
COL_OCEAN_GREY = np.array([91, 101, 109], dtype=np.float32) / 255.0      # BS 381C 629 MAP Ocean Grey
COL_MED_SEA_GREY = np.array([138, 145, 150], dtype=np.float32) / 255.0   # BS 381C 637 MAP Medium Sea Grey
COL_SKY = np.array([176, 185, 154], dtype=np.float32) / 255.0            # BS 381C 210 MAP Sky Type S
COL_YELLOW = np.array([198, 152, 42], dtype=np.float32) / 255.0          # BS 381C 356 ID Yellow
COL_RAF_RED = np.array([126, 44, 38], dtype=np.float32) / 255.0          # RAF Dull Red
COL_GUN_PATCH = np.array([148, 42, 34], dtype=np.float32) / 255.0        # Red doped linen gun-port patch
COL_RAF_BLUE = np.array([38, 50, 82], dtype=np.float32) / 255.0          # RAF Dull Blue
COL_RAF_WHITE = np.array([204, 200, 190], dtype=np.float32) / 255.0      # Aged off-white insignia / stripes
COL_STRIPE_BLK = np.array([26, 28, 30], dtype=np.float32) / 255.0        # Field-applied invasion stripe black
COL_SERIAL_BLK = np.array([24, 26, 28], dtype=np.float32) / 255.0        # Matte black serial & stencil
COL_ALUMINIUM = np.array([162, 168, 172], dtype=np.float32) / 255.0      # Bare Alclad metal chipping
COL_CHALK = np.array([152, 150, 143], dtype=np.float32) / 255.0          # Sun-chalked matte veil
COL_SOOT_DARK = np.array([22, 20, 19], dtype=np.float32) / 255.0         # Charcoal Sabre exhaust / cordite soot
COL_SOOT_BROWN = np.array([54, 42, 31], dtype=np.float32) / 255.0        # Warm burnt-carbon exhaust halo
COL_SOOT_LEAD = np.array([106, 98, 86], dtype=np.float32) / 255.0        # 100-octane TEL leaded-fuel core
COL_OIL = np.array([24, 21, 16], dtype=np.float32) / 255.0               # Sabre oil / glycol seepage
COL_DIRT = np.array([88, 80, 64], dtype=np.float32) / 255.0              # Dispersal dust / crew scuffs
COL_BAY_GREEN = np.array([62, 74, 56], dtype=np.float32) / 255.0         # RAF Interior Grey-Green door inner face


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


def sample_2d(img: np.ndarray, u: np.ndarray, v: np.ndarray, u_range: tuple[float, float], v_range: tuple[float, float]) -> np.ndarray:
    H, W = img.shape
    u0, u1 = u_range
    v0, v1 = v_range
    fx = np.clip((u - u0) / (u1 - u0) * (W - 1), 0.0, W - 1.001)
    fy = np.clip((v1 - v) / (v1 - v0) * (H - 1), 0.0, H - 1.001)
    ix = fx.astype(np.int32)
    iy = fy.astype(np.int32)
    dx = fx - ix
    dy = fy - iy
    return (
        (img[iy, ix] * (1.0 - dx) + img[iy, ix + 1] * dx) * (1.0 - dy)
        + (img[iy + 1, ix] * (1.0 - dx) + img[iy + 1, ix + 1] * dx) * dy
    )


# ---------------------------------------------------------------------------
# Pure-vector RAF squadron code, serial & NO STEP glyphs
# ---------------------------------------------------------------------------


def draw_raf_glyph(
    draw: ImageDraw.ImageDraw, ch: str, x0: float, y0: float, w: float, h: float, stroke: float, fill: int = 255
) -> None:
    s = stroke
    c = s * 0.72
    x1 = x0 + w
    y1 = y0 + h
    ym = 0.5 * (y0 + y1)
    xm = 0.5 * (x0 + x1)

    def rect(ax, ay, bx, by):
        draw.rectangle([ax, ay, bx, by], fill=fill)

    def poly(pts):
        draw.polygon(pts, fill=fill)

    if ch == "E":
        rect(x0, y0, x0 + s, y1)
        rect(x0, y0, x1, y0 + s)
        rect(x0, ym - s * 0.5, x1 - s * 0.55, ym + s * 0.5)
        rect(x0, y1 - s, x1, y1)
    elif ch == "M":
        rect(x0, y0, x0 + s, y1)
        rect(x1 - s, y0, x1, y1)
        poly([(x0, y0), (x0 + s, y0), (xm + s * 0.4, ym + s * 0.8), (xm - s * 0.4, ym + s * 0.8)])
        poly([(x1 - s, y0), (x1, y0), (xm + s * 0.4, ym + s * 0.8), (xm - s * 0.4, ym + s * 0.8)])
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
    elif ch == "P":
        rect(x0, y0, x0 + s, y1)
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym + s * 0.35 - c),
            (x1 - c, ym + s * 0.35), (x0, ym + s * 0.35),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.4], fill=0)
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
    elif ch == "V":
        poly([(x0, y0), (x0 + s, y0), (xm + s * 0.45, y1), (xm - s * 0.45, y1)])
        poly([(x1 - s, y0), (x1, y0), (xm + s * 0.45, y1), (xm - s * 0.45, y1)])
    elif ch == "2":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - s * 0.1),
            (x1 - c, ym + s * 0.3), (x0 + s, y1 - s), (x1, y1 - s),
            (x1, y1), (x0, y1), (x0, y1 - s * 1.1), (x1 - s, ym),
            (x1 - s, y0 + s), (x0 + s, y0 + s), (x0 + s, y0 + h * 0.28),
            (x0, y0 + h * 0.28), (x0, y0 + c),
        ])
    elif ch == "5":
        rect(x0, y0, x1, y0 + s)
        rect(x0, y0, x0 + s, ym)
        poly([
            (x0, ym - s * 0.4), (x1 - c, ym - s * 0.4), (x1, ym - s * 0.4 + c),
            (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c),
            (x0, y1 - h * 0.25), (x0 + s, y1 - h * 0.25), (x0 + s, y1 - s),
            (x1 - s, y1 - s), (x1 - s, ym + s * 0.4), (x0, ym + s * 0.4),
        ])
    elif ch == "6":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y0 + h * 0.25),
            (x1 - s, y0 + h * 0.25), (x1 - s, y0 + s), (x0 + s, y0 + s),
            (x0 + s, ym - s * 0.4), (x1 - c, ym - s * 0.4), (x1, ym - s * 0.4 + c),
            (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, ym + s * 0.35, x1 - s, y1 - s], fill=0)


def rasterize_raf_string(
    text: str,
    u_centers_m: list[float],
    v_center_m: float,
    height_m: float,
    width_m: float,
    stroke_m: float,
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 200,
    mirror_u: bool = False,
) -> np.ndarray:
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)

    gw = int(round(width_m * ppm))
    gh = int(round(height_m * ppm))
    gs = max(2, int(round(stroke_m * ppm)))
    for ch, uc in zip(text, u_centers_m):
        if ch == " ":
            continue
        glyph = Image.new("L", (gw + 4, gh + 4), 0)
        gd = ImageDraw.Draw(glyph)
        draw_raf_glyph(gd, ch, 2, 2, gw, gh, gs, fill=255)
        if mirror_u:
            glyph = glyph.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        px = int(round((uc - u0) * ppm - (gw + 4) * 0.5))
        py = int(round((v1 - v_center_m) * ppm - (gh + 4) * 0.5))
        img.paste(glyph, (px, py), glyph)

    img = img.filter(ImageFilter.GaussianBlur(0.80))
    return np.asarray(img, dtype=np.float32) / 255.0


# ---------------------------------------------------------------------------
# Soft-edged 2D camouflage masks (Pattern A Dark Green / Ocean Grey)
# ---------------------------------------------------------------------------


def build_camo_plan_mask(u_range=(-6.6, 6.6), v_range=(-6.0, 4.8), ppm=140) -> np.ndarray:
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)

    def poly_m(pts):
        draw.polygon([((x - u0) * ppm, (v1 - y) * ppm) for x, y in pts], fill=255)

    # Forward Sabre nose cowling saddle
    poly_m([(-0.62, 3.90), (0.62, 3.90), (0.65, 2.55), (0.15, 2.00), (-0.42, 2.15), (-0.64, 2.95)])
    # Starboard inboard wing + root
    poly_m([(0.25, 2.68), (2.40, 2.68), (2.82, 1.90), (2.42, 0.45), (1.35, -0.10), (0.35, -0.45), (-0.50, -0.25), (-0.45, 1.35)])
    # Starboard outer wingtip band
    poly_m([(3.65, 0.15), (3.85, 1.15), (4.65, 1.65), (4.85, 2.52), (6.40, 2.40), (6.40, 0.90), (5.35, 0.45), (4.25, 0.10)])
    # Port inboard wing + root
    poly_m([(-4.35, 0.20), (-4.30, 1.45), (-3.55, 1.98), (-3.15, 2.64), (-1.45, 2.74), (-1.20, 2.05), (-1.90, 1.15), (-2.15, 0.15), (-2.80, -0.15)])
    # Port outer wingtip band
    poly_m([(-6.40, 0.88), (-6.40, 2.40), (-5.20, 2.45), (-4.75, 1.75), (-5.45, 1.15), (-5.50, 0.55)])
    # Aft fuselage saddle ahead of tailplane
    poly_m([(-0.55, -1.65), (0.55, -1.65), (0.48, -3.15), (0.10, -3.75), (-0.48, -3.30)])
    # Tailplane disruptive patches
    poly_m([(-2.20, -4.95), (-2.20, -3.85), (-1.40, -3.65), (-0.80, -4.05), (0.05, -3.55), (0.45, -3.95), (0.10, -4.75), (-0.75, -4.95)])
    poly_m([(1.05, -4.90), (1.15, -4.35), (1.70, -3.95), (2.20, -3.85), (2.20, -4.90)])

    img = img.filter(ImageFilter.GaussianBlur(0.042 * ppm))
    return np.asarray(img, dtype=np.float32) / 255.0


def build_camo_side_mask(side: int, u_range=(-6.0, 4.8), v_range=(-1.4, 2.2), ppm=140) -> np.ndarray:
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)

    def poly_m(pts):
        draw.polygon([((y - u0) * ppm, (v1 - z) * ppm) for y, z in pts], fill=255)

    # Shifted to Typhoon THRUST_Z = -0.05
    if side > 0:
        poly_m([(3.95, 0.78), (2.40, 0.78), (2.25, 0.12), (2.55, -0.40), (3.95, -0.40)])
        poly_m([(1.15, 0.74), (-0.10, 0.74), (-0.50, 0.06), (-0.65, -0.48), (0.90, -0.48)])
        poly_m([(-1.70, 0.70), (-3.15, 0.68), (-3.05, 0.03), (-2.80, -0.40), (-1.60, -0.40)])
        poly_m([(-3.50, 1.90), (-5.50, 1.90), (-5.50, 0.18), (-4.40, 0.18), (-3.75, 0.63)])
    else:
        poly_m([(3.95, 0.78), (2.35, 0.78), (2.20, 0.15), (2.58, -0.40), (3.95, -0.40)])
        poly_m([(1.20, 0.74), (-0.05, 0.74), (-0.45, 0.08), (-0.62, -0.48), (0.95, -0.48)])
        poly_m([(-1.75, 0.70), (-3.20, 0.68), (-3.05, 0.06), (-2.85, -0.40), (-1.65, -0.40)])
        poly_m([(-3.55, 1.90), (-5.50, 1.90), (-5.50, 0.20), (-4.35, 0.20), (-3.70, 0.66)])

    img = img.filter(ImageFilter.GaussianBlur(0.040 * ppm))
    return np.asarray(img, dtype=np.float32) / 255.0


def wing_le_te(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Analytic Hawker Typhoon Mk Ib straight-tapered wing leading-edge and trailing-edge Y vs |X|."""
    t_lin = np.clip((abs_x - 0.52) / (5.92 - 0.52), 0.0, 1.0)
    le_lin = 2.720 - 0.360 * t_lin
    te_lin = 0.100 + 0.810 * t_lin
    tip_u = np.clip((abs_x - 5.92) / (6.337 - 5.92), 0.0, 1.0)
    f_tip = np.sqrt(np.maximum(0.0, 1.0 - tip_u * tip_u))
    mid_tip = 1.720
    le_y = np.where(abs_x <= 5.92, le_lin, mid_tip + (2.360 - mid_tip) * f_tip)
    te_y = np.where(abs_x <= 5.92, te_lin, mid_tip + (0.910 - mid_tip) * f_tip)
    return le_y, te_y


# ---------------------------------------------------------------------------
# Main 4K photoreal skin synthesizer
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, texture_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("[typhoon-skin] Loading 4K baked geometry buffers...")
    pos = np.load(cache / "pos.npy") - 10.0
    nrm = np.load(cache / "nrm.npy") * 2.0 - 1.0
    tag_raw = np.load(cache / "tag.npy")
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
    del pos, nrm, tag_raw, nlen

    raw_ao_path = cache / "ao_raw.png"
    ao_path = out / "typhoon_camo_ao.png"
    src_ao = raw_ao_path if raw_ao_path.exists() else ao_path
    if src_ao.exists():
        ao_2k = np.asarray(Image.open(src_ao).convert("L"), dtype=np.float32) / 255.0
        ao_4k = np.asarray(
            Image.fromarray((ao_2k * 255.0).astype(np.uint8)).resize((W, H), Image.Resampling.BILINEAR),
            dtype=np.float32,
        ) / 255.0
    else:
        ao_4k = np.ones((H, W), dtype=np.float32)

    print("[typhoon-skin] Generating multi-scale 3D noise & stressed-skin fields...")
    n_broad = value_noise_3d(X, Y, Z, 1.25, 101)
    n_mid = value_noise_3d(X, Y, Z, 5.2, 202)
    n_fine = value_noise_3d(X, Y, Z, 28.0, 303)
    n_micro = value_noise_3d(X, Y, Z, 120.0, 404)
    n_ultra = value_noise_3d(X, Y, Z, 290.0, 606)
    n_stream = value_noise_3d(X * 6.5, Y * 0.50, Z * 6.5, 2.0, 707)
    n_stream_fine = value_noise_3d(X * 15.0, Y * 1.0, Z * 15.0, 2.2, 808)

    # Spatial classification
    is_fuse_body = (tag == 0) & (absX < 0.64)
    is_fin_body = (tag == 7) | ((tag == 2) & (absX < 0.12) & (Y < -4.20))
    is_spinner = (tag == 3)
    is_canopy_frame = (tag == 4)
    is_gear_door = (tag == 6)
    is_wing_area = (tag == 1) | (tag == 5) | ((tag == 2) & (absX > 3.50) & (Y > -0.20))
    is_tailplane_area = (tag == 8) | ((tag == 2) & (absX > 0.10) & (Y < -3.40))

    # =========================================================================
    # 1. CAMOUFLAGE BASE (Dark Green / Ocean Grey over Medium Sea Grey)
    # =========================================================================
    print("[typhoon-skin] Painting RAF Day Fighter Scheme & No. 198 Sqn TP-V MN526...")
    plan_u, plan_v = (-6.6, 6.6), (-6.0, 4.8)
    side_u, side_v = (-6.0, 4.8), (-1.4, 2.2)
    camo_plan = build_camo_plan_mask(plan_u, plan_v)
    camo_stbd = build_camo_side_mask(+1, side_u, side_v)
    camo_port = build_camo_side_mask(-1, side_u, side_v)

    g_plan = sample_2d(camo_plan, X, Y, plan_u, plan_v)
    g_stbd = sample_2d(camo_stbd, Y, Z, side_u, side_v)
    g_port = sample_2d(camo_port, Y, Z, side_u, side_v)
    g_side = np.where(X >= 0.0, g_stbd, g_port)

    w_side = np.where(is_fuse_body | is_fin_body, smoothstep(0.32, 0.70, np.abs(Nx)), 0.0)
    green_mask = g_plan * (1.0 - w_side) + g_side * w_side
    del g_plan, g_stbd, g_port, g_side

    # High demarcation Medium Sea Grey underside (THRUST_Z = -0.05)
    demarc_fuse = -0.36 + 0.06 * smoothstep(-1.2, -4.4, Y) + 0.020 * (n_broad - 0.5)
    is_chin_bath = is_fuse_body & (Y > 0.45) & (Z < -0.45)
    lower_fuse_w = np.where(is_fuse_body, 1.0 - smoothstep(demarc_fuse - 0.04, demarc_fuse + 0.04, Z), 0.0)
    lower_fuse_w = np.where(is_chin_bath & (Z < -0.58), 1.0, lower_fuse_w)
    lower_wing_w = np.where(is_wing_area | is_tailplane_area, smoothstep(0.05, -0.22, Nz), 0.0)
    under_w = np.clip(np.maximum(lower_fuse_w, lower_wing_w), 0.0, 1.0)
    under_w = np.where(is_gear_door, 1.0, under_w)
    under_w = np.where(is_fin_body | is_canopy_frame, 0.0, under_w)

    upper_col = COL_OCEAN_GREY * (1.0 - green_mask[:, :, None]) + COL_DARK_GREEN * green_mask[:, :, None]
    albedo = upper_col * (1.0 - under_w[:, :, None]) + COL_MED_SEA_GREY * under_w[:, :, None]
    del upper_col

    # Gear door inner faces -> RAF Interior Grey-Green
    door_inner = is_gear_door & (
        ((X < -1.8) & (Nx > 0.25)) | ((X > 1.8) & (Nx < -0.25))
        | ((absX < 1.5) & ((Nx * np.sign(X) < -0.25) | (Nz > 0.20)))
    )
    albedo = np.where(door_inner[:, :, None], COL_BAY_GREEN, albedo)

    # Canopy frame interior -> RAF Interior Grey-Green darkened
    canopy_inner = is_canopy_frame & (Nx * np.sign(X) < -0.25)
    albedo = np.where(canopy_inner[:, :, None], COL_BAY_GREEN * 0.75, albedo)

    # Sky Type S bulbous spinner (tag == 3)
    albedo = np.where(is_spinner[:, :, None], COL_SKY, albedo)

    # 18-inch Sky Type S rear fuselage band (Y in [-3.48, -3.02])
    sky_band = np.where(is_fuse_body, smoothstep(-3.495, -3.475, Y) * (1.0 - smoothstep(-3.025, -3.005, Y)), 0.0)
    albedo = albedo * (1.0 - sky_band[:, :, None]) + COL_SKY * sky_band[:, :, None]

    # =========================================================================
    # 2. JUNE 1944 NORMANDY INVASION STRIPES (lower wings & lower rear fuselage)
    # =========================================================================
    wing_band_idx = np.floor((absX - 0.72) / 0.456).astype(np.int32)
    in_wing_stripe = is_wing_area & (Nz < -0.18) & (absX >= 0.72) & (absX <= 3.00)
    wing_stripe_w = np.where(in_wing_stripe, smoothstep(0.72, 0.735, absX) * (1.0 - smoothstep(2.985, 3.00, absX)), 0.0)
    wing_is_white = (wing_band_idx % 2) == 0
    wing_stripe_col = np.where(wing_is_white[:, :, None], COL_RAF_WHITE, COL_STRIPE_BLK)
    albedo = albedo * (1.0 - wing_stripe_w[:, :, None]) + wing_stripe_col * wing_stripe_w[:, :, None]

    # Lower rear fuselage: Y in [-3.01, -0.73], Z < -0.24 (cleanly below TP-V & roundel)
    r_fuse_roundel = np.hypot(Y - (-2.05), Z - (-0.03))
    fuse_band_idx = np.floor((Y - (-3.01)) / 0.456).astype(np.int32)
    in_fuse_stripe = is_fuse_body & (Z < -0.22) & (Y >= -3.01) & (Y <= -0.73) & (r_fuse_roundel > 0.43)
    fuse_stripe_w = np.where(
        in_fuse_stripe,
        smoothstep(-3.01, -2.995, Y) * (1.0 - smoothstep(-0.745, -0.73, Y)) * (1.0 - smoothstep(-0.25, -0.22, Z)),
        0.0,
    )
    fuse_is_white = (fuse_band_idx % 2) == 0
    fuse_stripe_col = np.where(fuse_is_white[:, :, None], COL_RAF_WHITE, COL_STRIPE_BLK)
    albedo = albedo * (1.0 - fuse_stripe_w[:, :, None]) + fuse_stripe_col * fuse_stripe_w[:, :, None]

    # =========================================================================
    # 3. YELLOW LEADING-EDGE STRIPS, RED GUN PATCHES, ROUNDELS, TP-V, MN526
    # =========================================================================
    marking_mask = np.maximum.reduce([sky_band, wing_stripe_w, fuse_stripe_w]).astype(np.float32)

    le_y, te_y = wing_le_te(absX)
    chord = np.maximum(0.15, le_y - te_y)
    c_frac = (le_y - Y) / chord

    # Yellow wing leading-edge fighter strips outboard of cannon bays (|X| in [3.22, 5.95])
    le_strip = np.where(
        is_wing_area & (absX > 3.22) & (absX < 5.95) & (c_frac < 0.060),
        smoothstep(3.22, 3.25, absX) * (1.0 - smoothstep(5.91, 5.95, absX)) * (1.0 - smoothstep(0.050, 0.060, c_frac)),
        0.0,
    )
    albedo = albedo * (1.0 - le_strip[:, :, None]) + COL_YELLOW * le_strip[:, :, None]
    marking_mask = np.maximum(marking_mask, le_strip)

    # Red doped linen patches on 20 mm Hispano Mk II cannon fairings & leading edge collars
    gun_dist = np.minimum(np.abs(absX - 2.45), np.abs(absX - 3.05))
    gun_patch = np.where(
        is_wing_area & (gun_dist < 0.09) & (c_frac < 0.048) & (Y > 2.42),
        (1.0 - smoothstep(0.045, 0.085, gun_dist)) * (1.0 - smoothstep(0.032, 0.048, c_frac)),
        0.0,
    )
    albedo = albedo * (1.0 - gun_patch[:, :, None]) + COL_GUN_PATCH * gun_patch[:, :, None]
    marking_mask = np.maximum(marking_mask, gun_patch)

    def paint_disc(cx, cy, r_m, col, cond):
        nonlocal albedo, marking_mask
        dist = np.hypot(X - cx, Y - cy)
        r_var = r_m + 0.0025 * (n_fine - 0.5)
        w = np.where(cond, 1.0 - smoothstep(r_var - 0.006, r_var + 0.006, dist), 0.0)
        albedo = albedo * (1.0 - w[:, :, None]) + col * w[:, :, None]
        marking_mask = np.maximum(marking_mask, w)

    # Upper wing Type B roundels (56 in -> R=0.66 m forward of aileron hinge)
    upper_wing = is_wing_area & (Nz > 0.35) & (absX > 3.30) & (Y > 0.90) & (Y < 2.50)
    for sx in (-1.0, 1.0):
        paint_disc(sx * 4.50, 1.72, 0.660, COL_RAF_BLUE, upper_wing)
        paint_disc(sx * 4.50, 1.72, 0.264, COL_RAF_RED, upper_wing)

    # Underwing Type C roundels (36 in -> R=0.45 m, outboard of D-Day stripes)
    lower_wing = is_wing_area & (Nz < -0.35) & (absX > 3.30) & (Y > 0.90) & (Y < 2.50)
    for sx in (-1.0, 1.0):
        paint_disc(sx * 4.50, 1.72, 0.450, COL_RAF_BLUE, lower_wing)
        paint_disc(sx * 4.50, 1.72, 0.270, COL_RAF_WHITE, lower_wing)
        paint_disc(sx * 4.50, 1.72, 0.150, COL_RAF_RED, lower_wing)

    # Fuselage Type C1 roundels (32 in -> R=0.41 m at Y=-2.05, Z=-0.03)
    fuse_side = is_fuse_body & (np.abs(Nx) > 0.45) & (Y < -0.60) & (Y > -4.30)
    for r_m, col in (
        (0.410, COL_YELLOW),
        (0.365, COL_RAF_BLUE),
        (0.183, COL_RAF_WHITE),
        (0.137, COL_RAF_RED),
    ):
        r_var = r_m + 0.002 * (n_fine - 0.5)
        w = np.where(fuse_side, 1.0 - smoothstep(r_var - 0.005, r_var + 0.005, r_fuse_roundel), 0.0)
        albedo = albedo * (1.0 - w[:, :, None]) + col * w[:, :, None]
        marking_mask = np.maximum(marking_mask, w)

    # Fin flash Type C (24 x 24 in on vertical fin: Y in [-4.68, -4.12], Z in [0.55, 1.13])
    fin_side = is_fin_body & (np.abs(Nx) > 0.40)
    ff_z = smoothstep(0.54, 0.56, Z) * (1.0 - smoothstep(1.12, 1.14, Z))
    ff_red = np.where(fin_side, ff_z * smoothstep(-4.32, -4.30, Y) * (1.0 - smoothstep(-4.12, -4.10, Y)), 0.0)
    ff_wht = np.where(fin_side, ff_z * smoothstep(-4.44, -4.42, Y) * (1.0 - smoothstep(-4.32, -4.30, Y)), 0.0)
    ff_blu = np.where(fin_side, ff_z * smoothstep(-4.68, -4.66, Y) * (1.0 - smoothstep(-4.44, -4.42, Y)), 0.0)
    for msk, col in ((ff_red, COL_RAF_RED), (ff_wht, COL_RAF_WHITE), (ff_blu, COL_RAF_BLUE)):
        albedo = albedo * (1.0 - msk[:, :, None]) + col * msk[:, :, None]
        marking_mask = np.maximum(marking_mask, msk)

    # Squadron codes TP-V & serial MN526
    port_codes = rasterize_raf_string("TPV", [-0.98, -1.36, -2.72], 0.00, 0.42, 0.24, 0.070, side_u, side_v, ppm=180, mirror_u=True)
    stbd_codes = rasterize_raf_string("VTP", [-2.72, -1.36, -0.98], 0.00, 0.42, 0.24, 0.070, side_u, side_v, ppm=180, mirror_u=False)
    port_serial = rasterize_raf_string("MN526", [-3.58, -3.70, -3.81, -3.92, -4.03], -0.18, 0.16, 0.082, 0.021, side_u, side_v, ppm=180, mirror_u=True)
    stbd_serial = rasterize_raf_string("MN526", [-4.03, -3.92, -3.81, -3.70, -3.58], -0.18, 0.16, 0.082, 0.021, side_u, side_v, ppm=180, mirror_u=False)

    code_w = np.where(
        fuse_side & (X < 0.0),
        sample_2d(port_codes, Y, Z, side_u, side_v),
        np.where(fuse_side & (X >= 0.0), sample_2d(stbd_codes, Y, Z, side_u, side_v), 0.0),
    )
    serial_w = np.where(
        fuse_side & (X < 0.0),
        sample_2d(port_serial, Y, Z, side_u, side_v),
        np.where(fuse_side & (X >= 0.0), sample_2d(stbd_serial, Y, Z, side_u, side_v), 0.0),
    )
    code_eff = code_w * (0.91 + 0.07 * n_fine)
    albedo = albedo * (1.0 - code_eff[:, :, None]) + COL_SKY * code_eff[:, :, None]
    albedo = albedo * (1.0 - serial_w[:, :, None]) + COL_SERIAL_BLK * serial_w[:, :, None]
    marking_mask = np.maximum(marking_mask, np.maximum(code_w, serial_w))
    del port_codes, stbd_codes, port_serial, stbd_serial, code_w, code_eff, serial_w

    # NO STEP wing-root stencils & walkway bars
    upper_inboard = is_wing_area & (Nz > 0.45) & (absX > 0.62) & (absX < 1.55)
    walk_bar = np.exp(-((c_frac - 0.72) / 0.008) ** 2) * smoothstep(0.64, 0.68, absX) * (1.0 - smoothstep(1.50, 1.54, absX))
    ns_wing_r_img = rasterize_raf_string("NOSTEP", [0.76, 0.87, 1.02, 1.13, 1.24, 1.35], 0.90, 0.10, 0.072, 0.018, (0.0, 2.0), (-0.4, 1.6), ppm=220, mirror_u=False)
    ns_wing_l_img = rasterize_raf_string("NOSTEP", [-1.35, -1.24, -1.13, -0.98, -0.87, -0.76], 0.90, 0.10, 0.072, 0.018, (-2.0, 0.0), (-0.4, 1.6), ppm=220, mirror_u=False)
    ns_wing_r = np.where(upper_inboard & (X > 0.0), sample_2d(ns_wing_r_img, X, Y, (0.0, 2.0), (-0.4, 1.6)), 0.0)
    ns_wing_l = np.where(upper_inboard & (X < 0.0), sample_2d(ns_wing_l_img, X, Y, (-2.0, 0.0), (-0.4, 1.6)), 0.0)
    stencil_blk = np.clip(walk_bar + ns_wing_r + ns_wing_l, 0.0, 1.0)
    albedo = albedo * (1.0 - 0.82 * stencil_blk[:, :, None]) + COL_SERIAL_BLK * (0.82 * stencil_blk[:, :, None])
    del ns_wing_r_img, ns_wing_l_img

    # =========================================================================
    # 4. ALL-METAL STRESSED-SKIN SHEET TONING & SUN-CHALKING
    # =========================================================================
    print("[typhoon-skin] Applying sheet-metal panel toning & sun-chalking...")
    fuse_bins = np.searchsorted(np.array([-4.5, -3.5, -2.5, -1.4, -0.2, 0.8, 1.8, 2.7, 3.4], dtype=np.float32), Y)
    wing_x_bins = np.searchsorted(np.array([1.0, 1.7, 2.4, 3.1, 3.8, 4.6, 5.4], dtype=np.float32), absX)
    panel_id = np.where(is_fuse_body, fuse_bins * 13 + (X >= 0).astype(np.int32) * 3, wing_x_bins * 17 + tag.astype(np.int32) * 31)
    panel_hash = ((panel_id * 1103515245 + 12345) & 0x7FFF).astype(np.float32) / 32767.0
    panel_tone = 0.955 + 0.09 * panel_hash

    mottle = 0.93 + 0.09 * n_broad + 0.05 * (n_mid - 0.5) + 0.03 * (n_fine - 0.5) + 0.035 * (n_stream - 0.5)
    albedo *= (panel_tone * mottle)[:, :, None]

    up_exposure = np.clip(Nz, 0.0, 1.0) * (1.0 - under_w)
    side_exposure = np.clip(np.abs(Nx), 0.0, 1.0) * (1.0 - under_w) * 0.42
    chalk_factor = (up_exposure + side_exposure * 0.55) * (0.06 + 0.07 * n_broad + 0.04 * (n_stream - 0.5))
    chalk_factor = np.clip(chalk_factor * (1.0 + 0.35 * marking_mask), 0.0, 0.20)
    albedo = albedo * (1.0 - chalk_factor[:, :, None]) + (COL_CHALK * (0.76 + 0.16 * n_mid[:, :, None])) * chalk_factor[:, :, None]

    # =========================================================================
    # 5. 4K METAL PANEL SEAMS, DZUS COWLING FASTENERS, FLUSH RIVETS & OIL-CANNING
    # =========================================================================
    print("[typhoon-skin] Synthesizing 4K stressed-skin seams, Dzus fasteners, flush rivets & fabric tapes...")
    height = np.zeros((H, W), dtype=np.float32)
    cavity = np.ones((H, W), dtype=np.float32)
    fastener_metal = np.zeros((H, W), dtype=np.float32)
    wear_edge_prox = np.zeros((H, W), dtype=np.float32)

    def add_groove(dist_m: np.ndarray, mask: np.ndarray, width_m: float, depth: float, cav: float, edge_wear: float = 0.0):
        g = np.where(mask, np.exp(-((dist_m / width_m) ** 2)), 0.0)
        height[:] -= g * depth
        cavity[:] *= 1.0 - g * cav
        if edge_wear > 0.0:
            ew = np.where(mask, np.exp(-((dist_m / (width_m * 3.4)) ** 2)) * edge_wear, 0.0)
            np.maximum(wear_edge_prox, ew, out=wear_edge_prox)

    is_cowl = is_fuse_body & (Y > 1.25)
    for fy in (3.55, 3.15, 2.60, 2.00, 1.35, 0.72, -0.45, -1.35, -2.05, -2.95, -3.55, -4.25):
        ew = 0.78 if fy > 0.85 else 0.14
        add_groove(np.abs(Y - fy), is_fuse_body, 0.0020, 0.44, 0.26, edge_wear=ew)

    # Longitudinal cowling & fuselage longeron seams (THRUST_Z = -0.05)
    add_groove(np.abs(Z - 0.07), is_cowl & (np.abs(Nx) > 0.35), 0.0021, 0.50, 0.30, edge_wear=0.82)
    add_groove(np.abs(Z + 0.39), is_cowl & (np.abs(Nx) > 0.35), 0.0020, 0.46, 0.26, edge_wear=0.65)
    add_groove(np.abs(absX - 0.24), is_cowl & (Z > 0.10), 0.0019, 0.42, 0.24, edge_wear=0.60)
    add_groove(np.abs(Z - (-0.17)), is_fuse_body & (Y < 0.80) & (np.abs(Nx) > 0.45), 0.0017, 0.30, 0.18, edge_wear=0.10)

    # Quick-release Dzus fasteners along Sabre cowling seams
    y_mod_f = np.abs(((Y + 0.05) % 0.11) - 0.055)
    fast_d = np.minimum(
        np.hypot(y_mod_f, np.abs(Z - 0.07)),
        np.hypot(np.minimum(np.abs(Y - 2.00), np.abs(Y - 3.15)), np.abs(((Z + 0.09) % 0.095) - 0.0475)),
    )
    fast_ring = np.where(is_cowl & (np.abs(Nx) > 0.30), np.exp(-((fast_d - 0.0058) / 0.0016) ** 2), 0.0)
    fast_ctr = np.where(is_cowl & (np.abs(Nx) > 0.30), 1.0 - smoothstep(0.0040, 0.0062, fast_d), 0.0)
    height[:] -= fast_ring * 0.36
    height[:] += fast_ctr * 0.10
    cavity[:] *= 1.0 - fast_ring * 0.30
    fastener_metal = np.maximum(fastener_metal, np.clip(fast_ctr * 0.78, 0.0, 1.0))

    # Wing main spar, rear spar, gun bay hatches & spanwise panel seams
    add_groove(np.abs(c_frac - 0.28) * chord, is_wing_area & (absX > 0.55) & (absX < 5.95), 0.0019, 0.38, 0.22, edge_wear=0.20)
    add_groove(np.abs(c_frac - 0.68) * chord, is_wing_area & (absX > 0.55) & (absX < 5.90), 0.0019, 0.40, 0.24, edge_wear=0.18)
    for wx in (0.75, 1.45, 2.15, 2.75, 3.35, 3.95, 4.65, 5.35):
        add_groove(np.abs(absX - wx), is_wing_area & (c_frac > 0.04) & (c_frac < 0.94), 0.0017, 0.32, 0.18, edge_wear=0.22 if 2.1 < wx < 3.4 else 0.12)
    gun_hatch = is_wing_area & (Nz > 0.4) & (absX > 2.22) & (absX < 3.28) & (c_frac > 0.16) & (c_frac < 0.56)
    add_groove(np.abs(c_frac - 0.18) * chord, gun_hatch, 0.0018, 0.42, 0.26, edge_wear=0.55)
    add_groove(np.abs(c_frac - 0.54) * chord, gun_hatch, 0.0018, 0.42, 0.26, edge_wear=0.55)

    # Flush-riveted Alclad rivet rows along wing spars & fuselage frames
    rivet_wing_y = np.abs(((Y + 0.02) % 0.048) - 0.024)
    rivet_wing_x = np.abs(((absX + 0.02) % 0.048) - 0.024)
    riv_w_d = np.minimum(
        np.hypot(np.abs(c_frac - 0.28) * chord - 0.018, rivet_wing_x),
        np.hypot(np.abs(absX - 2.75) - 0.018, rivet_wing_y),
    )
    riv_wing = np.where(is_wing_area & (tag != 2), np.exp(-((riv_w_d / 0.0036) ** 2)), 0.0)
    height[:] -= riv_wing * 0.14
    cavity[:] *= 1.0 - riv_wing * 0.09

    # Fabric rib tapes on Ailerons, Elevators & Rudder (tag == 2)
    is_fabric_ctrl = (tag == 2)
    rib_x = np.exp(-((np.abs(((absX + 0.085) % 0.17) - 0.085) / 0.0065) ** 2))
    rib_z = np.exp(-((np.abs(((Z + 0.085) % 0.17) - 0.085) / 0.0065) ** 2))
    rib_tape = np.where(is_fabric_ctrl, np.where(absX > 0.15, rib_x, rib_z), 0.0)
    height[:] += rib_tape * 0.28
    cavity[:] *= 1.0 - np.where(is_fabric_ctrl, 0.07 * (1.0 - rib_tape), 0.0)

    # Subtle stressed-skin Alclad oil-canning on metal panels vs taut linen on fabric surfaces
    metal_can = (np.sin(Y * 9.5 + n_broad * 2.2) * np.sin((absX + Z) * 10.5) * 0.040 + (n_mid - 0.5) * 0.036 + (n_fine - 0.5) * 0.022)
    linen_weave = (np.sin(X * 340.0) * np.sin(Y * 340.0)) * 0.010 + (n_micro - 0.5) * 0.026
    height[:] += np.where(is_fabric_ctrl, linen_weave, metal_can)

    # Tangent-space normal map (OpenGL +Y)
    h_img = Image.fromarray(np.uint8(np.clip((height * 0.28 + 0.5) * 255.0, 0, 255)))
    h_smooth = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.65)), dtype=np.float32) / 255.0
    dy, dx = np.gradient(h_smooth)
    strength = 2.40
    nx = -dx * strength
    ny = +dy * strength
    nz = np.ones_like(nx)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    normal_rgb = np.stack([nx * inv_len, ny * inv_len, nz * inv_len], axis=-1)
    normal_u8 = np.uint8(np.clip((normal_rgb * 0.5 + 0.5) * 255.0, 0, 255))
    del h_img, h_smooth, dx, dy, nx, ny, nz, inv_len, normal_rgb, height

    # =========================================================================
    # 6. NAPIER SABRE EXHAUST PLUMES, 20 MM CORDITE, CHIPPING, OIL & ORM
    # =========================================================================
    print("[typhoon-skin] Applying Napier Sabre exhaust plumes, 20 mm cordite, chipping & ORM...")

    roughness = (
        0.43
        + 0.11 * up_exposure * (0.55 + 0.45 * n_broad)
        + 0.06 * (n_broad - 0.5)
        + 0.05 * (n_stream - 0.5)
        + 0.04 * (panel_hash - 0.5)
    ).astype(np.float32)
    roughness += 0.02 * marking_mask * up_exposure
    roughness = np.where(is_fabric_ctrl, np.clip(roughness + 0.10, 0.45, 0.90), roughness)
    roughness = np.where(is_spinner, 0.34 + 0.06 * n_mid, roughness)
    metallic = np.where(is_spinner, 0.05, 0.03).astype(np.float32)

    # --- A. 12-stub Napier Sabre exhaust soot & flame plumes ---
    ex_aft = np.clip(3.45 - Y, 0.0, 3.8)
    ex_z_center = -0.095 - 0.04 * ex_aft
    ex_half_z = 0.08 + 0.075 * ex_aft
    ex_dist = np.abs(Z - ex_z_center) / ex_half_z
    ex_reach = smoothstep(0.0, 0.22, 3.45 - Y) * (1.0 - smoothstep(1.80, 3.85, 3.45 - Y))
    ex_turb = 0.80 + 0.32 * n_stream + 0.16 * (n_fine - 0.5)
    ex_core = np.exp(-(ex_dist ** 2)) * ex_reach * ex_turb
    ex_halo = np.exp(-((ex_dist / 1.75) ** 2)) * ex_reach * (0.65 + 0.35 * n_broad)
    ex_lead = np.exp(-((ex_dist / 0.50) ** 2)) * smoothstep(0.0, 0.18, 3.42 - Y) * (1.0 - smoothstep(0.70, 1.85, 3.42 - Y))

    ex_surface_ok = is_fuse_body & (np.abs(Nx) > 0.45) & (Y < 3.50) & (Y > -0.35)
    soot_core = np.where(ex_surface_ok, np.clip(ex_core * 0.74, 0.0, 0.82), 0.0)
    soot_halo = np.where(ex_surface_ok, np.clip(ex_halo * 0.36, 0.0, 0.48), 0.0)
    soot_lead = np.where(ex_surface_ok, np.clip(ex_lead * 0.26, 0.0, 0.32), 0.0)

    albedo = albedo * (1.0 - soot_halo[:, :, None]) + COL_SOOT_BROWN * soot_halo[:, :, None]
    albedo = albedo * (1.0 - soot_core[:, :, None]) + COL_SOOT_DARK * soot_core[:, :, None]
    albedo = albedo * (1.0 - soot_lead[:, :, None]) + COL_SOOT_LEAD * soot_lead[:, :, None]

    # --- B. 4x 20 mm Hispano Mk II wing cannon cordite fouling ---
    gun_aft = np.clip(2.60 - Y, 0.0, 1.25)
    gun_in = smoothstep(0.0, 0.05, gun_aft) * (1.0 - smoothstep(0.32, 1.15, gun_aft))
    gun_w = np.exp(-((np.minimum(np.abs(absX - 2.45), np.abs(absX - 3.05))) / (0.032 + 0.034 * gun_aft)) ** 2)
    gun_soot = np.where(is_wing_area & (absX > 2.20) & (absX < 3.30), gun_in * gun_w * 0.58 * (0.65 + 0.45 * n_stream_fine), 0.0)
    albedo = albedo * (1.0 - gun_soot[:, :, None]) + COL_SOOT_DARK * gun_soot[:, :, None]

    soot_total = np.clip(np.maximum(soot_core, gun_soot), 0.0, 1.0)
    roughness = np.maximum(roughness, 0.54 + 0.40 * soot_total)

    # --- C. Crew-boarding boot dirt & Alclad metal chipping ---
    port_root = is_wing_area & (Nz > 0.35) & (X < -0.55) & (X > -1.45) & (Y > 0.15) & (Y < 1.75)
    root_falloff = (1.0 - smoothstep(0.62, 1.40, absX)) * smoothstep(0.15, 0.65, Y) * (1.0 - smoothstep(1.30, 1.75, Y))
    dirt_w = np.where(port_root, np.clip(root_falloff * 0.38 * (0.55 + 0.55 * n_mid + 0.25 * n_stream), 0.0, 0.48), 0.0)
    albedo = albedo * (1.0 - dirt_w[:, :, None]) + COL_DIRT * dirt_w[:, :, None]
    roughness = np.clip(roughness + 0.18 * dirt_w, 0.16, 0.96)

    chip_grain = 0.35 * n_fine + 0.42 * n_micro + 0.23 * n_ultra
    chip_cluster = smoothstep(0.42, 0.74, n_mid * 0.70 + n_broad * 0.30)
    cowl_chips = np.where(
        is_cowl & (wear_edge_prox > 0.08),
        smoothstep(0.64, 0.76, chip_grain + 0.06 * wear_edge_prox) * wear_edge_prox * chip_cluster * 0.68,
        0.0,
    )
    walk_chips = np.where(
        port_root | (is_wing_area & (c_frac < 0.032) & (absX > 0.65) & (absX < 5.8)),
        smoothstep(0.67, 0.77, chip_grain) * chip_cluster * 0.44,
        0.0,
    )
    fast_chips = fastener_metal * smoothstep(0.48, 0.70, 0.5 * n_fine + 0.5 * n_micro) * (0.45 + 0.55 * chip_cluster)
    spin_chips = np.where(is_spinner & (Y > 4.22), smoothstep(0.66, 0.77, chip_grain) * 0.42, 0.0)
    metal_chips = np.clip(np.maximum.reduce([cowl_chips, walk_chips, fast_chips, spin_chips]), 0.0, 1.0)
    albedo = albedo * (1.0 - metal_chips[:, :, None]) + COL_ALUMINIUM * metal_chips[:, :, None]
    metallic = np.clip(metallic + 0.85 * metal_chips, 0.0, 0.90)
    roughness = roughness * (1.0 - metal_chips) + 0.28 * metal_chips

    # --- D. Belly & chin-radiator oil streaks ---
    oil_streaks = smoothstep(0.55, 0.78, n_stream * 0.60 + n_stream_fine * 0.40)
    oil_belly = np.where(is_fuse_body & (Nz < -0.30) & (Y > -1.8) & (Y < 3.4), oil_streaks * 0.44, 0.0)
    albedo = albedo * (1.0 - oil_belly[:, :, None]) + COL_OIL * oil_belly[:, :, None]
    roughness = roughness * (1.0 - oil_belly) + 0.24 * oil_belly

    # --- E. Panel-line & AO crevice darkening ---
    cav_img = Image.fromarray(np.uint8(np.clip(cavity * 255.0, 0, 255)))
    cavity_s = np.asarray(cav_img.filter(ImageFilter.GaussianBlur(0.60)), dtype=np.float32) / 255.0
    del cav_img, cavity

    combined_ao = np.clip(ao_4k * cavity_s, 0.0, 1.0)
    albedo *= (0.78 + 0.22 * cavity_s)[:, :, None]
    albedo *= (0.86 + 0.14 * ao_4k)[:, :, None]
    roughness = np.clip(roughness + (1.0 - cavity_s) * 0.18, 0.15, 0.96)

    # =========================================================================
    # 7. SAVE 4K ALBEDO, 4K NORMAL, 2K ORM & 2K AO
    # =========================================================================
    print("[typhoon-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "typhoon_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "typhoon_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "typhoon_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "typhoon_camo_ao.png", optimize=True)

    print(
        f"  [stats] upper-wing mean roughness: {roughness[upper_wing].mean():.3f}, "
        f"soot max: {soot_total.max():.2f}, metal chips >0.5 px: {int((metal_chips > 0.5).sum())}, "
        f"oil >0.2 px: {int((oil_belly > 0.2).sum())}"
    )
    for fn in ("typhoon_paint_albedo.png", "typhoon_camo_normal.png", "typhoon_camo_orm.png", "typhoon_camo_ao.png"):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_typhoon_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
