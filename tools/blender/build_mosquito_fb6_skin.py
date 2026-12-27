"""4K photoreal PBR surface & paint synthesizer for the de Havilland Mosquito FB Mk VI.

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`mosquito_camo_ao.png`) baked by `build_mosquito_fb6.py` and writes:

    <texture_dir>/mosquito_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/mosquito_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/mosquito_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/mosquito_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity:
    de Havilland Mosquito FB Mk VI, serial HX922, codes EG-F
    No. 487 (RNZAF) Squadron, No. 140 Wing, 2nd TAF, mid-1944
    RAF Temperate Day Fighter Scheme (BS 381C Dark Green / Ocean Grey high
    demarcation over Medium Sea Grey undersides, 18-inch Sky Type S rear
    fuselage band, Sky spinners with Dull Red tips & nose accent stripe,
    pure-vector Type B upperwing & Type C1 fuselage roundels, Type C fin flash,
    NO STEP wing-root & tailplane stencils, subtle moulded-plywood doped linen
    sheen + cowling Dzus fasteners + fabric rib tapes, Merlin 25 exhaust
    flame/soot plumes, and .303 / 20 mm cordite staining).

Usage:
    python3 tools/blender/build_mosquito_fb6_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated 1944 RAF Day Fighter & Mosquito wood/linen colours (sRGB 0..1)
# ---------------------------------------------------------------------------

COL_DARK_GREEN = np.array([64, 75, 50], dtype=np.float32) / 255.0        # BS 381C 241 MAP Dark Green
COL_OCEAN_GREY = np.array([92, 102, 110], dtype=np.float32) / 255.0      # BS 381C 629 MAP Ocean Grey
COL_MED_SEA_GREY = np.array([138, 145, 150], dtype=np.float32) / 255.0   # BS 381C 637 MAP Medium Sea Grey
COL_SKY = np.array([176, 185, 154], dtype=np.float32) / 255.0            # BS 381C 210 MAP Sky Type S
COL_YELLOW = np.array([196, 150, 44], dtype=np.float32) / 255.0          # BS 381C 356 ID Yellow
COL_RAF_RED = np.array([126, 44, 38], dtype=np.float32) / 255.0          # RAF Dull Red
COL_RAF_BLUE = np.array([38, 50, 82], dtype=np.float32) / 255.0          # RAF Dull Blue
COL_RAF_WHITE = np.array([202, 199, 189], dtype=np.float32) / 255.0      # Aged off-white insignia
COL_SERIAL_BLK = np.array([28, 30, 31], dtype=np.float32) / 255.0        # Matte black serial & stencil
COL_GUN_PATCH = np.array([134, 46, 38], dtype=np.float32) / 255.0        # Red doped fabric gun patch
COL_RED_PRIMER = np.array([112, 54, 44], dtype=np.float32) / 255.0       # de Havilland red oxide cellulose dope undercoat
COL_ALUMINIUM = np.array([154, 160, 164], dtype=np.float32) / 255.0      # Bare Alclad (cowling fasteners/edges only)
COL_CHALK = np.array([152, 150, 143], dtype=np.float32) / 255.0          # Sun-chalked matte veil
COL_SOOT_DARK = np.array([22, 20, 19], dtype=np.float32) / 255.0         # Charcoal Merlin exhaust / cordite soot
COL_SOOT_BROWN = np.array([52, 41, 31], dtype=np.float32) / 255.0        # Warm burnt-carbon exhaust halo
COL_SOOT_LEAD = np.array([104, 96, 84], dtype=np.float32) / 255.0        # 100-octane TEL leaded-fuel core
COL_OIL = np.array([24, 21, 16], dtype=np.float32) / 255.0               # Merlin oil/glycol seepage
COL_DIRT = np.array([88, 80, 64], dtype=np.float32) / 255.0              # Dispersal dust / mud / crew scuffs
COL_BAY_GREEN = np.array([62, 74, 56], dtype=np.float32) / 255.0         # Interior Grey-Green door inner face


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
    elif ch == "F":
        rect(x0, y0, x0 + s, y1)
        rect(x0, y0, x1, y0 + s)
        rect(x0, ym - s * 0.5, x1 - s * 0.65, ym + s * 0.5)
    elif ch == "G":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y0 + h * 0.34),
            (x1 - s, y0 + h * 0.34), (x1 - s, y0 + s), (x0 + s, y0 + s),
            (x0 + s, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.3),
            (xm + s * 0.1, ym + s * 0.3), (xm + s * 0.1, ym - s * 0.45), (x1, ym - s * 0.45),
            (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
    elif ch == "H":
        rect(x0, y0, x0 + s, y1)
        rect(x1 - s, y0, x1, y1)
        rect(x0, ym - s * 0.5, x1, ym + s * 0.5)
    elif ch == "X":
        poly([(x0, y0), (x0 + s * 1.15, y0), (x1, y1), (x1 - s * 1.15, y1)])
        poly([(x1 - s * 1.15, y0), (x1, y0), (x0 + s * 1.15, y1), (x0, y1)])
    elif ch == "9":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c), (x1 - c, y1),
            (x0 + c * 0.5, y1), (x0 + c * 0.5, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.4),
            (x0 + c, ym + s * 0.4), (x0, ym + s * 0.4 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.4], fill=0)
    elif ch == "2":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.3),
            (x1 - c * 0.7, ym + s * 0.3), (x0 + s * 1.1, y1 - s), (x1, y1 - s), (x1, y1),
            (x0, y1), (x0, y1 - s * 0.8), (x1 - s, ym - s * 0.2), (x1 - s, y0 + s),
            (x0 + s, y0 + s), (x0 + s, y0 + h * 0.28), (x0, y0 + h * 0.28), (x0, y0 + c),
        ])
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
    elif ch == "P":
        rect(x0, y0, x0 + s, y1)
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym + s * 0.35 - c),
            (x1 - c, ym + s * 0.35), (x0, ym + s * 0.35),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.4], fill=0)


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


def build_camo_plan_mask(u_range=(-8.6, 8.6), v_range=(-9.4, 3.8), ppm=120) -> np.ndarray:
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)

    def poly_m(pts):
        draw.polygon([((x - u0) * ppm, (v1 - y) * ppm) for x, y in pts], fill=255)

    # Nose deck & forward fuselage saddle
    poly_m([(-1.05, 3.60), (0.88, 3.60), (1.05, 2.55), (0.65, 1.45), (-0.45, 1.32), (-0.85, 2.15)])
    # Starboard inboard wing + swept radiator + nacelle
    poly_m([(0.22, 1.72), (1.98, 1.74), (3.10, 1.42), (3.65, 0.60), (3.30, -1.20), (2.20, -2.05), (0.85, -2.65), (0.28, -3.55), (-1.90, -3.30), (-1.70, -1.90), (-0.70, -1.10), (0.55, -0.75)])
    # Starboard outer wingtip band
    poly_m([(4.18, -2.65), (4.28, -1.20), (5.30, -0.38), (5.84, 0.08), (5.58, 1.25), (6.60, 1.35), (7.35, 0.85), (7.22, 0.20), (7.78, -0.75), (7.38, -1.85), (6.35, -2.55)])
    # Port inboard wing + nacelle
    poly_m([(-5.75, -2.80), (-5.70, -1.10), (-4.98, -0.50), (-5.24, 0.14), (-4.60, 0.78), (-3.45, 1.20), (-3.15, 2.12), (-3.50, 3.45), (-1.84, 3.60), (-1.40, 2.55), (-2.05, 1.45), (-1.75, 0.65), (-2.20, -0.25), (-3.05, -0.85), (-3.78, -1.65), (-3.90, -2.75)])
    # Port wingtip band
    poly_m([(-8.65, -2.55), (-8.65, 0.90), (-7.55, 1.35), (-6.65, 0.58), (-6.15, 0.15), (-6.78, -0.60), (-6.60, -1.65), (-7.35, -2.35)])
    # Aft fuselage saddle
    poly_m([(-0.72, -3.55), (0.72, -3.55), (0.68, -5.25), (0.25, -6.10), (-0.65, -5.50)])
    # Tailplane disruptive patches
    poly_m([(-3.30, -8.85), (-3.35, -7.45), (-2.40, -7.15), (-1.55, -7.65), (-0.70, -7.50), (0.20, -6.95), (0.72, -7.40), (0.30, -8.35), (-0.70, -8.95)])
    poly_m([(1.38, -8.80), (1.48, -8.25), (2.35, -7.75), (3.45, -7.55), (3.45, -8.85)])

    img = img.filter(ImageFilter.GaussianBlur(0.045 * ppm))
    return np.asarray(img, dtype=np.float32) / 255.0


def build_camo_side_mask(side: int, u_range=(-9.4, 3.8), v_range=(-1.2, 3.0), ppm=120) -> np.ndarray:
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)

    def poly_m(pts):
        draw.polygon([((y - u0) * ppm, (v1 - z) * ppm) for y, z in pts], fill=255)

    if side > 0:
        poly_m([(3.75, 1.60), (1.80, 1.60), (1.72, 0.65), (2.00, -0.25), (3.75, -0.25)])
        poly_m([(0.35, 1.55), (-1.35, 1.55), (-1.65, 0.55), (-1.95, -0.25), (0.15, -0.25)])
        poly_m([(-3.35, 1.60), (-5.65, 1.55), (-5.55, 0.55), (-5.20, -0.15), (-3.45, -0.15)])
        poly_m([(-6.00, 2.85), (-9.20, 2.95), (-9.20, -0.10), (-7.20, -0.10), (-6.50, 0.60)])
    else:
        poly_m([(3.75, 1.60), (1.75, 1.60), (1.70, 0.68), (2.05, -0.25), (3.75, -0.25)])
        poly_m([(0.38, 1.55), (-1.28, 1.55), (-1.45, 0.62), (-1.95, -0.25), (0.22, -0.25)])
        poly_m([(-3.60, 1.60), (-5.70, 1.60), (-5.55, 0.62), (-5.30, -0.15), (-3.40, -0.15)])
        poly_m([(-6.05, 2.85), (-9.20, 2.95), (-9.20, -0.10), (-7.10, -0.10), (-6.45, 0.62)])

    img = img.filter(ImageFilter.GaussianBlur(0.042 * ppm))
    return np.asarray(img, dtype=np.float32) / 255.0


def wing_le_te(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Approximate Mosquito FB Mk VI wing leading-edge and trailing-edge Y vs |X|."""
    # Root |X|=0.75: LE=+1.55, TE=-2.45; Nacelle |X|=2.49: LE=+1.55, TE=-1.95; Tip |X|=8.25: LE=+0.65, TE=+0.36
    t_in = np.clip((abs_x - 0.70) / (1.92 - 0.70), 0.0, 1.0)
    t_out = np.clip((abs_x - 2.95) / (8.25 - 2.95), 0.0, 1.0)
    le_y = np.where(abs_x < 2.49, 1.55 - 0.12 * t_in, 1.35 - 0.70 * t_out)
    te_y = np.where(abs_x < 2.49, -2.45 + 0.50 * t_in, -1.78 + 2.14 * t_out)
    return le_y, te_y


# ---------------------------------------------------------------------------
# Main 4K photoreal skin synthesizer
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, texture_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("[mosquito-skin] Loading 4K baked geometry buffers...")
    pos = np.load(cache / "pos.npy") - 12.0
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
    # Tags: 0=main_hull, 1=outer_wing/nacelle/scoop, 2=fabric_control (aileron/elev/rudder),
    #       3=spinner, 5=flaps, 6=bay_door
    del pos, nrm, tag_raw, nlen

    raw_ao_path = cache / "ao_raw.png"
    ao_path = out / "mosquito_camo_ao.png"
    src_ao = raw_ao_path if raw_ao_path.exists() else ao_path
    if src_ao.exists():
        ao_2k = np.asarray(Image.open(src_ao).convert("L"), dtype=np.float32) / 255.0
        ao_4k = np.asarray(
            Image.fromarray((ao_2k * 255.0).astype(np.uint8)).resize((W, H), Image.Resampling.BILINEAR),
            dtype=np.float32,
        ) / 255.0
    else:
        ao_4k = np.ones((H, W), dtype=np.float32)

    print("[mosquito-skin] Generating multi-scale 3D noise & doped-linen weave fields...")
    n_broad = value_noise_3d(X, Y, Z, 1.15, 101)
    n_mid = value_noise_3d(X, Y, Z, 4.8, 202)
    n_fine = value_noise_3d(X, Y, Z, 26.0, 303)
    n_micro = value_noise_3d(X, Y, Z, 110.0, 404)
    n_ultra = value_noise_3d(X, Y, Z, 280.0, 606)
    n_stream = value_noise_3d(X * 6.0, Y * 0.50, Z * 6.0, 2.0, 707)
    n_stream_fine = value_noise_3d(X * 14.0, Y * 1.0, Z * 14.0, 2.2, 808)

    # Spatial classification
    is_fuse_body = (tag == 0) & (absX < 0.72) & (Z < 0.85)
    is_fin_body = ((tag == 0) & (absX < 0.22) & (Y < -6.3) & (Z > 0.45)) | ((tag == 2) & (absX < 0.16) & (Y < -6.5))
    is_nacelle = (tag == 1) & (absX > 1.85) & (absX < 3.08) & (Y > -2.45)
    is_spinner = (tag == 3)
    is_bay_door = (tag == 6)
    is_wing_area = ((tag == 0) & (absX >= 0.66) & (Y > -3.0)) | ((tag == 1) & (~is_nacelle)) | (tag == 5) | ((tag == 2) & (absX > 0.16) & (Y > -3.0))
    is_tailplane_area = ((tag == 0) & (absX >= 0.18) & (Y < -6.5)) | ((tag == 2) & (absX >= 0.16) & (Y < -6.5))

    # =========================================================================
    # 1. CAMOUFLAGE BASE (Dark Green / Ocean Grey over Medium Sea Grey)
    # =========================================================================
    print("[mosquito-skin] Painting RAF Day Fighter Scheme & 487 Sqn EG-F HX922 markings...")
    plan_u, plan_v = (-8.6, 8.6), (-9.4, 3.8)
    side_u, side_v = (-9.4, 3.8), (-1.2, 3.0)
    camo_plan = build_camo_plan_mask(plan_u, plan_v)
    camo_stbd = build_camo_side_mask(+1, side_u, side_v)
    camo_port = build_camo_side_mask(-1, side_u, side_v)

    g_plan = sample_2d(camo_plan, X, Y, plan_u, plan_v)
    g_stbd = sample_2d(camo_stbd, Y, Z, side_u, side_v)
    g_port = sample_2d(camo_port, Y, Z, side_u, side_v)
    g_side = np.where(X >= 0.0, g_stbd, g_port)

    w_side = np.where(is_fuse_body | is_fin_body | is_nacelle, smoothstep(0.32, 0.70, np.abs(Nx)), 0.0)
    green_mask = g_plan * (1.0 - w_side) + g_side * w_side
    del g_plan, g_stbd, g_port, g_side

    # High demarcation Medium Sea Grey underside (sweeps up cleanly along the nacelle tail cone)
    demarc_fuse = -0.22 - 0.04 * smoothstep(-3.0, -7.8, Y) + 0.025 * (n_broad - 0.5)
    demarc_nac = -0.30 + 0.31 * smoothstep(-1.10, -2.30, Y) + 0.020 * (n_broad - 0.5)
    lower_fuse_w = np.where(is_fuse_body, 1.0 - smoothstep(demarc_fuse - 0.04, demarc_fuse + 0.04, Z), 0.0)
    lower_nac_w = np.where(is_nacelle, 1.0 - smoothstep(demarc_nac - 0.04, demarc_nac + 0.04, Z), 0.0)
    lower_wing_w = np.where(is_wing_area | is_tailplane_area, smoothstep(0.05, -0.22, Nz), 0.0)
    under_w = np.clip(np.maximum.reduce([lower_fuse_w, lower_nac_w, lower_wing_w]), 0.0, 1.0)
    under_w = np.where(is_bay_door, 1.0, under_w)
    under_w = np.where(is_fin_body, 0.0, under_w)

    upper_col = COL_OCEAN_GREY * (1.0 - green_mask[:, :, None]) + COL_DARK_GREEN * green_mask[:, :, None]
    albedo = upper_col * (1.0 - under_w[:, :, None]) + COL_MED_SEA_GREY * under_w[:, :, None]
    del upper_col

    # Gear bay door inner surfaces -> Interior Grey-Green
    door_inner = is_bay_door & (
        ((X < -2.49) & (Nx > 0.25)) | ((X > -2.49) & (X < 0.0) & (Nx < -0.25))
        | ((X > 2.49) & (Nx < -0.25)) | ((X < 2.49) & (X > 0.0) & (Nx > 0.25))
    )
    albedo = np.where(door_inner[:, :, None], COL_BAY_GREEN, albedo)

    # Wing-root leading-edge radiator recessed duct interior -> shadowed dark metal/grey-green
    t_rad = np.clip((absX - 0.85) / (1.95 - 0.85), -0.25, 1.15)
    z_rad_top = 0.122 + 0.044 * t_rad
    z_rad_bot = -0.200 + 0.088 * t_rad
    rad_throat = (
        (tag == 0)
        & (absX > 0.705) & (absX < 1.935)
        & (Y > 1.430) & (Y < 1.595)
        & (Z > z_rad_bot + 0.005) & (Z < z_rad_top - 0.005)
    )
    albedo = np.where(rad_throat[:, :, None], np.array([0.022, 0.025, 0.023], dtype=np.float32), albedo)

    # Spinners: Sky Type S base + Dull Red spinner tips (Y > 2.95)
    red_tip = np.where(is_spinner, smoothstep(2.942, 2.958, Y), 0.0)
    spin_col = COL_SKY * (1.0 - red_tip[:, :, None]) + COL_RAF_RED * red_tip[:, :, None]
    albedo = np.where(is_spinner[:, :, None], spin_col, albedo)

    # Subtle Dull Red tactical nose band (Y in [3.235, 3.285] on solid nose)
    nose_stripe = np.where(is_fuse_body & (Z > -0.45), smoothstep(3.232, 3.242, Y) * (1.0 - smoothstep(3.278, 3.288, Y)), 0.0)
    albedo = albedo * (1.0 - nose_stripe[:, :, None]) + COL_RAF_RED * nose_stripe[:, :, None]

    # 18-in Sky Type S rear fuselage band (Y in [-6.14, -5.68])
    sky_band = np.where(is_fuse_body, smoothstep(-6.155, -6.135, Y) * (1.0 - smoothstep(-5.690, -5.670, Y)), 0.0)
    albedo = albedo * (1.0 - sky_band[:, :, None]) + COL_SKY * sky_band[:, :, None]

    # =========================================================================
    # 2. NATIONAL INSIGNIA, EG-F CODES, HX922 SERIAL & NO STEP STENCILS
    # =========================================================================
    marking_mask = np.maximum(np.maximum(sky_band, nose_stripe), red_tip).astype(np.float32)

    def paint_disc(cx, cy, r_m, col, cond):
        nonlocal albedo, marking_mask
        dist = np.hypot(X - cx, Y - cy)
        r_var = r_m + 0.0025 * (n_fine - 0.5)
        w = np.where(cond, 1.0 - smoothstep(r_var - 0.006, r_var + 0.006, dist), 0.0)
        albedo = albedo * (1.0 - w[:, :, None]) + col * w[:, :, None]
        marking_mask = np.maximum(marking_mask, w)

    # Upper wing Type B roundels (56 in = 1.422 m Ø, ratio 2:5, |X|=5.60, Y=0.26)
    upper_wing = is_wing_area & (Nz > 0.35) & (absX > 3.2) & (Y > -1.5) & (Y < 1.6)
    for sx in (-1.0, 1.0):
        paint_disc(sx * 5.60, 0.26, 0.680, COL_RAF_BLUE, upper_wing)
        paint_disc(sx * 5.60, 0.26, 0.272, COL_RAF_RED, upper_wing)

    # Fuselage Type C1 roundels (35 in = 0.880 m Ø, ratio 3:4:8:9, Y=-3.68, Z=+0.02)
    fuse_side = is_fuse_body & (np.abs(Nx) > 0.45) & (Y < -1.8) & (Y > -6.3)
    r_fuse = np.hypot(Y - (-3.68), Z - 0.02)
    for r_m, col in (
        (0.440, COL_YELLOW),
        (0.391, COL_RAF_BLUE),
        (0.196, COL_RAF_WHITE),
        (0.147, COL_RAF_RED),
    ):
        r_var = r_m + 0.002 * (n_fine - 0.5)
        w = np.where(fuse_side, 1.0 - smoothstep(r_var - 0.005, r_var + 0.005, r_fuse), 0.0)
        albedo = albedo * (1.0 - w[:, :, None]) + col * w[:, :, None]
        marking_mask = np.maximum(marking_mask, w)

    # Fin flash Type C (24 in x 24 in, red leading edge / white / blue trailing edge)
    fin_side = is_fin_body & (np.abs(Nx) > 0.40)
    ff_z = smoothstep(0.94, 0.96, Z) * (1.0 - smoothstep(1.54, 1.56, Z))
    ff_red = np.where(fin_side, ff_z * smoothstep(-7.32, -7.30, Y) * (1.0 - smoothstep(-7.04, -7.02, Y)), 0.0)
    ff_wht = np.where(fin_side, ff_z * smoothstep(-7.38, -7.36, Y) * (1.0 - smoothstep(-7.32, -7.30, Y)), 0.0)
    ff_blu = np.where(fin_side, ff_z * smoothstep(-7.66, -7.64, Y) * (1.0 - smoothstep(-7.38, -7.36, Y)), 0.0)
    for msk, col in ((ff_red, COL_RAF_RED), (ff_wht, COL_RAF_WHITE), (ff_blu, COL_RAF_BLUE)):
        albedo = albedo * (1.0 - msk[:, :, None]) + col * msk[:, :, None]
        marking_mask = np.maximum(marking_mask, msk)

    # Squadron codes EG-F & serial HX922 (EG aft of wing TE, roundel @ -3.68, F aft, HX922 ahead of Sky band)
    # Port (-X, viewing from port means +Y is LEFT): nose->tail reads EG [O] F  HX922
    # Starboard (+X, viewing from starboard means -Y is LEFT): tail->nose reads HX922  F [O] EG
    port_codes = rasterize_raf_string("EGF", [-2.38, -2.85, -4.50], 0.02, 0.50, 0.29, 0.085, side_u, side_v, ppm=180, mirror_u=True)
    stbd_codes = rasterize_raf_string("FEG", [-4.50, -2.85, -2.38], 0.02, 0.50, 0.29, 0.085, side_u, side_v, ppm=180, mirror_u=False)
    port_serial = rasterize_raf_string("HX922", [-5.08, -5.19, -5.30, -5.41, -5.52], -0.04, 0.18, 0.090, 0.024, side_u, side_v, ppm=180, mirror_u=True)
    stbd_serial = rasterize_raf_string("HX922", [-5.52, -5.41, -5.30, -5.19, -5.08], -0.04, 0.18, 0.090, 0.024, side_u, side_v, ppm=180, mirror_u=False)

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

    # NO STEP wing-root & tailplane stencils
    le_y, te_y = wing_le_te(absX)
    chord = np.maximum(0.15, le_y - te_y)
    c_frac = (le_y - Y) / chord

    upper_inboard = is_wing_area & (Nz > 0.45) & (absX > 0.72) & (absX < 1.85)
    walk_bar = np.exp(-((c_frac - 0.74) / 0.008) ** 2) * smoothstep(0.76, 0.80, absX) * (1.0 - smoothstep(1.80, 1.84, absX))
    ns_wing_r_img = rasterize_raf_string("NOSTEP", [0.92, 1.03, 1.18, 1.29, 1.40, 1.51], -1.62, 0.11, 0.075, 0.020, (0.0, 2.2), (-2.6, -1.0), ppm=220, mirror_u=False)
    ns_wing_l_img = rasterize_raf_string("NOSTEP", [-1.51, -1.40, -1.29, -1.14, -1.03, -0.92], -1.62, 0.11, 0.075, 0.020, (-2.2, 0.0), (-2.6, -1.0), ppm=220, mirror_u=False)
    ns_wing_r = np.where(upper_inboard & (X > 0.0), sample_2d(ns_wing_r_img, X, Y, (0.0, 2.2), (-2.6, -1.0)), 0.0)
    ns_wing_l = np.where(upper_inboard & (X < 0.0), sample_2d(ns_wing_l_img, X, Y, (-2.2, 0.0), (-2.6, -1.0)), 0.0)

    upper_tail = is_tailplane_area & (Nz > 0.45) & (absX > 0.35) & (absX < 2.95)
    tail_bar = np.exp(-((Y - (-8.05)) / 0.012) ** 2) * smoothstep(0.35, 0.40, absX) * (1.0 - smoothstep(2.75, 2.80, absX))
    ns_tail_r_img = rasterize_raf_string("NOSTEP", [0.62, 0.72, 0.85, 0.95, 1.05, 1.15], -7.90, 0.10, 0.070, 0.018, (0.0, 2.0), (-8.6, -7.4), ppm=220, mirror_u=False)
    ns_tail_l_img = rasterize_raf_string("NOSTEP", [-1.15, -1.05, -0.95, -0.82, -0.72, -0.62], -7.90, 0.10, 0.070, 0.018, (-2.0, 0.0), (-8.6, -7.4), ppm=220, mirror_u=False)
    ns_tail_r = np.where(upper_tail & (X > 0.0), sample_2d(ns_tail_r_img, X, Y, (0.0, 2.0), (-8.6, -7.4)), 0.0)
    ns_tail_l = np.where(upper_tail & (X < 0.0), sample_2d(ns_tail_l_img, X, Y, (-2.0, 0.0), (-8.6, -7.4)), 0.0)

    stencil_blk = np.clip(walk_bar + tail_bar + ns_wing_r + ns_wing_l + ns_tail_r + ns_tail_l, 0.0, 1.0)
    albedo = albedo * (1.0 - 0.82 * stencil_blk[:, :, None]) + COL_SERIAL_BLK * (0.82 * stencil_blk[:, :, None])
    del ns_wing_r_img, ns_wing_l_img, ns_tail_r_img, ns_tail_l_img

    # Red doped-fabric gun-muzzle collar rings around 4 x .303 nose ports
    gun_patch = np.zeros((H, W), dtype=np.float32)
    for gx, gy in ((0.082, 3.45), (0.222, 3.34)):
        d = np.hypot(absX - gx, Z - (-0.158))
        gun_patch = np.maximum(gun_patch, np.where(is_fuse_body & (Y > gy - 0.03), 1.0 - smoothstep(0.018, 0.024, d), 0.0))
    albedo = albedo * (1.0 - gun_patch[:, :, None]) + COL_GUN_PATCH * gun_patch[:, :, None]

    # =========================================================================
    # 3. OPERATIONAL WOOD/DOPED-LINEN PATINA & TONING
    # =========================================================================
    print("[mosquito-skin] Applying doped-linen patina, sheet toning & sun-chalking...")
    fuse_bins = np.searchsorted(np.array([-7.5, -6.2, -5.0, -3.5, -2.0, -0.5, 0.8, 2.0, 3.0], dtype=np.float32), Y)
    wing_x_bins = np.searchsorted(np.array([1.2, 1.9, 3.0, 3.8, 4.6, 5.5, 6.6, 7.6], dtype=np.float32), absX)
    panel_id = np.where(is_fuse_body, fuse_bins * 13 + (X >= 0).astype(np.int32) * 3, wing_x_bins * 17 + tag.astype(np.int32) * 31)
    panel_hash = ((panel_id * 1103515245 + 12345) & 0x7FFF).astype(np.float32) / 32767.0
    panel_tone = 0.96 + 0.08 * panel_hash

    mottle = 0.93 + 0.09 * n_broad + 0.05 * (n_mid - 0.5) + 0.03 * (n_fine - 0.5) + 0.035 * (n_stream - 0.5)
    albedo *= (panel_tone * mottle)[:, :, None]

    up_exposure = np.clip(Nz, 0.0, 1.0) * (1.0 - under_w)
    side_exposure = np.clip(np.abs(Nx), 0.0, 1.0) * (1.0 - under_w) * 0.42
    chalk_factor = (up_exposure + side_exposure * 0.55) * (0.07 + 0.08 * n_broad + 0.04 * (n_stream - 0.5))
    chalk_factor = np.clip(chalk_factor * (1.0 + 0.38 * marking_mask), 0.0, 0.22)
    albedo = albedo * (1.0 - chalk_factor[:, :, None]) + (COL_CHALK * (0.76 + 0.16 * n_mid[:, :, None])) * chalk_factor[:, :, None]

    # =========================================================================
    # 4. 4K MOULDED-PLYWOOD SEAMS, COWLING FASTENERS, DOPED-LINEN WEAVE & RIB TAPES
    # =========================================================================
    print("[mosquito-skin] Synthesizing 4K plywood seams, cowling Dzus latches, linen weave & rib tapes...")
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

    # Fuselage circumferential plywood scarf seams & nose gun-bay / belly cannon hatches
    for fy in (3.08, 2.08, 0.20, -1.65, -3.50, -5.65, -7.00):
        ew = 0.45 if fy > 2.0 else 0.10
        add_groove(np.abs(Y - fy), is_fuse_body, 0.0020, 0.34, 0.20, edge_wear=ew)
    # Nose top .303 gun access hatch & belly 20 mm cannon door seam
    add_groove(np.abs(absX - 0.36), is_fuse_body & (Y > 2.15) & (Y < 3.10) & (Z > 0.10), 0.0022, 0.48, 0.30, edge_wear=0.65)
    add_groove(np.abs(absX - 0.38), is_fuse_body & (Y > -1.55) & (Y < 1.55) & (Z < -0.45), 0.0024, 0.50, 0.32, edge_wear=0.45)

    # Metal Merlin 25 engine cowling seams & quick-release Dzus fasteners (nacelles only!)
    is_cowl = is_nacelle & (Y > 0.85)
    for cy in (2.56, 2.10, 1.55, 0.95):
        add_groove(np.abs(Y - cy), is_cowl, 0.0022, 0.52, 0.32, edge_wear=0.80)
    add_groove(np.abs(Z - 0.10), is_cowl & (np.abs(Nx) > 0.35), 0.0022, 0.52, 0.32, edge_wear=0.85)
    add_groove(np.abs(Z + 0.32), is_cowl & (np.abs(Nx) > 0.35), 0.0021, 0.48, 0.28, edge_wear=0.72)

    y_mod_f = np.abs(((Y + 0.05) % 0.11) - 0.055)
    fast_d = np.minimum(
        np.hypot(y_mod_f, np.abs(Z - 0.10)),
        np.hypot(np.minimum(np.abs(Y - 0.95), np.abs(Y - 2.10)), np.abs(((Z + 0.04) % 0.09) - 0.045)),
    )
    fast_ring = np.where(is_cowl & (np.abs(Nx) > 0.30), np.exp(-((fast_d - 0.0058) / 0.0016) ** 2), 0.0)
    fast_ctr = np.where(is_cowl & (np.abs(Nx) > 0.30), 1.0 - smoothstep(0.0040, 0.0062, fast_d), 0.0)
    height[:] -= fast_ring * 0.36
    height[:] += fast_ctr * 0.10
    cavity[:] *= 1.0 - fast_ring * 0.30
    fastener_metal = np.maximum(fastener_metal, np.clip(fast_ctr * 0.75, 0.0, 1.0))

    # Wing D-section leading-edge fairing seam & inspection panels (plywood, NO rivets)
    add_groove(np.abs(c_frac - 0.28) * chord, is_wing_area & (absX > 0.75) & (absX < 7.8), 0.0019, 0.34, 0.20, edge_wear=0.14)
    add_groove(np.abs(c_frac - 0.72) * chord, is_wing_area & (absX > 0.75) & (absX < 7.7), 0.0019, 0.38, 0.22, edge_wear=0.14)
    for wx in (1.35, 1.92, 3.02, 4.45, 5.80, 7.10):
        add_groove(np.abs(absX - wx), is_wing_area & (c_frac > 0.04) & (c_frac < 0.95), 0.0017, 0.30, 0.18, edge_wear=0.12)

    # Fabric rib tapes on Ailerons, Elevators & Rudder (tag == 2)
    is_fabric_ctrl = (tag == 2)
    rib_x = np.exp(-((np.abs(((absX + 0.095) % 0.19) - 0.095) / 0.0070) ** 2))
    rib_z = np.exp(-((np.abs(((Z + 0.095) % 0.19) - 0.095) / 0.0070) ** 2))
    rib_tape = np.where(is_fabric_ctrl, np.where(absX > 0.18, rib_x, rib_z), 0.0)
    height[:] += rib_tape * 0.30
    cavity[:] *= 1.0 - np.where(is_fabric_ctrl, 0.07 * (1.0 - rib_tape), 0.0)

    # Subtle doped madapollam linen weave micro-relief over plywood skins (NO metal oil-canning)
    linen_weave = (np.sin(X * 360.0) * np.sin(Y * 360.0)) * 0.012 + (n_micro - 0.5) * 0.032 + (n_fine - 0.5) * 0.025
    cowl_can = (np.sin(Y * 10.0 + n_broad * 2.5) * np.sin((absX + Z) * 11.0) * 0.048 + (n_mid - 0.5) * 0.040)
    height[:] += np.where(is_cowl, cowl_can, linen_weave)

    # Tangent-space normal map (OpenGL +Y)
    h_img = Image.fromarray(np.uint8(np.clip((height * 0.28 + 0.5) * 255.0, 0, 255)))
    h_smooth = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.65)), dtype=np.float32) / 255.0
    dy, dx = np.gradient(h_smooth)
    strength = 2.45
    nx = -dx * strength
    ny = +dy * strength
    nz = np.ones_like(nx)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    normal_rgb = np.stack([nx * inv_len, ny * inv_len, nz * inv_len], axis=-1)
    normal_u8 = np.uint8(np.clip((normal_rgb * 0.5 + 0.5) * 255.0, 0, 255))
    del h_img, h_smooth, dx, dy, nx, ny, nz, inv_len, normal_rgb, height

    # =========================================================================
    # 5. MERLIN 25 EXHAUST PLUMES, CORDITE, DOPE/COWL WEAR & ORM
    # =========================================================================
    print("[mosquito-skin] Applying Merlin 25 exhaust plumes, cordite stains, dope wear & ORM...")

    # Moulded-plywood doped linen has a slightly tighter satin sheen than bare metal fighters
    roughness = (
        0.46
        + 0.11 * up_exposure * (0.55 + 0.45 * n_broad)
        + 0.06 * (n_broad - 0.5)
        + 0.05 * (n_stream - 0.5)
        + 0.04 * (panel_hash - 0.5)
    ).astype(np.float32)
    roughness += 0.02 * marking_mask * up_exposure
    roughness = np.where(is_spinner, 0.36 + 0.06 * n_mid, roughness)
    metallic = np.where(is_spinner, 0.05, 0.02).astype(np.float32)

    # --- A. Twin Merlin 25 exhaust soot & flame plumes on both flanks of both nacelles ---
    # 6 stubs per bank at |X| ~ 2.04 and 2.90, Y in [1.72, 2.42], Z ~ 0.04; trails aft over wing
    dist_nac_bank = np.minimum(np.abs(absX - 2.04), np.abs(absX - 2.90))
    ex_aft = np.clip(2.42 - Y, 0.0, 4.2)
    ex_half_z = 0.08 + 0.09 * ex_aft
    ex_half_x = 0.09 + 0.08 * ex_aft
    ex_dist = np.hypot((Z - 0.05) / ex_half_z, dist_nac_bank / ex_half_x)
    ex_reach = smoothstep(0.0, 0.22, 2.46 - Y) * (1.0 - smoothstep(1.80, 4.10, 2.46 - Y))
    ex_turb = 0.80 + 0.34 * n_stream + 0.16 * (n_fine - 0.5)
    ex_core = np.exp(-(ex_dist ** 2)) * ex_reach * ex_turb
    ex_halo = np.exp(-((ex_dist / 1.75) ** 2)) * ex_reach * (0.65 + 0.35 * n_broad)
    ex_lead = np.exp(-((ex_dist / 0.50) ** 2)) * smoothstep(0.0, 0.18, 2.42 - Y) * (1.0 - smoothstep(0.75, 1.95, 2.42 - Y))

    ex_surface_ok = is_nacelle | (is_wing_area & (absX > 1.35) & (absX < 3.45) & (Nz > 0.15))
    soot_core = np.where(ex_surface_ok, np.clip(ex_core * 0.76, 0.0, 0.84), 0.0)
    soot_halo = np.where(ex_surface_ok, np.clip(ex_halo * 0.38, 0.0, 0.50), 0.0)
    soot_lead = np.where(ex_surface_ok, np.clip(ex_lead * 0.28, 0.0, 0.34), 0.0)

    albedo = albedo * (1.0 - soot_halo[:, :, None]) + COL_SOOT_BROWN * soot_halo[:, :, None]
    albedo = albedo * (1.0 - soot_core[:, :, None]) + COL_SOOT_DARK * soot_core[:, :, None]
    albedo = albedo * (1.0 - soot_lead[:, :, None]) + COL_SOOT_LEAD * soot_lead[:, :, None]

    # --- B. 4x .303 nose & 4x 20 mm Hispano belly cordite stains ---
    nose_aft = np.clip(3.38 - Y, 0.0, 1.0)
    nose_in = smoothstep(0.0, 0.04, nose_aft) * (1.0 - smoothstep(0.28, 0.85, nose_aft))
    nose_w = np.exp(-((np.minimum(np.abs(absX - 0.082), np.abs(absX - 0.222))) / (0.025 + 0.025 * nose_aft)) ** 2)
    nose_z = np.exp(-((Z - (-0.158)) / 0.055) ** 2)
    nose_soot = np.where(is_fuse_body, nose_in * nose_w * nose_z * 0.55 * (0.65 + 0.45 * n_stream_fine), 0.0)

    belly_aft = np.clip(1.96 - Y, 0.0, 1.2)
    belly_in = smoothstep(0.0, 0.04, belly_aft) * (1.0 - smoothstep(0.35, 1.15, belly_aft))
    belly_w = np.exp(-((np.minimum(np.abs(absX - 0.128), np.abs(absX - 0.296))) / (0.035 + 0.030 * belly_aft)) ** 2)
    belly_z = np.exp(-((Z - (-0.612)) / 0.08) ** 2)
    belly_soot = np.where(is_fuse_body, belly_in * belly_w * belly_z * 0.58 * (0.65 + 0.45 * n_stream_fine), 0.0)

    gun_soot = np.maximum(nose_soot, belly_soot)
    albedo = albedo * (1.0 - gun_soot[:, :, None]) + COL_SOOT_DARK * gun_soot[:, :, None]

    soot_total = np.clip(np.maximum(soot_core, gun_soot), 0.0, 1.0)
    roughness = np.maximum(roughness, 0.54 + 0.40 * soot_total)

    # --- C. Crew-boarding boot dirt & wooden-skin red-oxide dope scuffing (metal chips on cowls only!) ---
    port_root = is_wing_area & (Nz > 0.35) & (X < -0.70) & (X > -1.85) & (Y > -2.3) & (Y < -0.2)
    root_falloff = (1.0 - smoothstep(0.75, 1.75, absX)) * smoothstep(-2.3, -1.6, Y) * (1.0 - smoothstep(-0.7, -0.2, Y))
    dirt_w = np.where(port_root, np.clip(root_falloff * 0.38 * (0.55 + 0.55 * n_mid + 0.25 * n_stream), 0.0, 0.48), 0.0)
    albedo = albedo * (1.0 - dirt_w[:, :, None]) + COL_DIRT * dirt_w[:, :, None]
    roughness = np.clip(roughness + 0.18 * dirt_w, 0.16, 0.96)

    chip_grain = 0.35 * n_fine + 0.42 * n_micro + 0.23 * n_ultra
    chip_cluster = smoothstep(0.42, 0.74, n_mid * 0.70 + n_broad * 0.30)
    # Metal chipping ONLY on metal cowlings/spinners/fasteners
    cowl_chips = np.where(
        is_cowl & (wear_edge_prox > 0.08),
        smoothstep(0.64, 0.76, chip_grain + 0.06 * wear_edge_prox) * wear_edge_prox * chip_cluster * 0.68,
        0.0,
    )
    fast_chips = fastener_metal * smoothstep(0.48, 0.70, 0.5 * n_fine + 0.5 * n_micro) * (0.45 + 0.55 * chip_cluster)
    spin_chips = np.where(is_spinner & (Y > 2.97), smoothstep(0.66, 0.77, chip_grain) * 0.42, 0.0)
    metal_chips = np.clip(np.maximum.reduce([cowl_chips, fast_chips, spin_chips]), 0.0, 1.0)
    albedo = albedo * (1.0 - metal_chips[:, :, None]) + COL_ALUMINIUM * metal_chips[:, :, None]
    metallic = np.clip(metallic + 0.85 * metal_chips, 0.0, 0.90)
    roughness = roughness * (1.0 - metal_chips) + 0.30 * metal_chips

    # Wooden wing leading-edge & root dope scuffing -> red-oxide undercoat (not Alclad!)
    wood_wear = np.where(
        (is_wing_area & (c_frac < 0.032) & (absX > 0.75) & (absX < 7.8)) | port_root,
        smoothstep(0.68, 0.78, chip_grain) * chip_cluster * 0.42,
        0.0,
    )
    albedo = albedo * (1.0 - wood_wear[:, :, None]) + COL_RED_PRIMER * wood_wear[:, :, None]
    roughness = np.clip(roughness + 0.10 * wood_wear, 0.16, 0.96)

    # --- D. Nacelle belly oil streaks & radiator/airfield dirt ---
    oil_streaks = smoothstep(0.55, 0.78, n_stream * 0.60 + n_stream_fine * 0.40)
    oil_nac = np.where(is_nacelle & (Nz < -0.25) & (Y > -1.8) & (Y < 2.2), oil_streaks * 0.44, 0.0)
    albedo = albedo * (1.0 - oil_nac[:, :, None]) + COL_OIL * oil_nac[:, :, None]
    roughness = roughness * (1.0 - oil_nac) + 0.24 * oil_nac

    # --- E. Panel-line & AO crevice darkening ---
    cav_img = Image.fromarray(np.uint8(np.clip(cavity * 255.0, 0, 255)))
    cavity_s = np.asarray(cav_img.filter(ImageFilter.GaussianBlur(0.60)), dtype=np.float32) / 255.0
    del cav_img, cavity

    combined_ao = np.clip(ao_4k * cavity_s, 0.0, 1.0)
    albedo *= (0.78 + 0.22 * cavity_s)[:, :, None]
    albedo *= (0.86 + 0.14 * ao_4k)[:, :, None]
    roughness = np.clip(roughness + (1.0 - cavity_s) * 0.18, 0.15, 0.96)

    # =========================================================================
    # 6. SAVE 4K ALBEDO, 4K NORMAL, 2K ORM & 2K AO
    # =========================================================================
    print("[mosquito-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "mosquito_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "mosquito_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "mosquito_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "mosquito_camo_ao.png", optimize=True)

    print(
        f"  [stats] upper-wing mean roughness: {roughness[upper_wing].mean():.3f}, "
        f"soot max: {soot_total.max():.2f}, cowl metal chips >0.5 px: {int((metal_chips > 0.5).sum())}, "
        f"oil >0.2 px: {int((oil_nac > 0.2).sum())}"
    )
    for fn in ("mosquito_paint_albedo.png", "mosquito_camo_normal.png", "mosquito_camo_orm.png", "mosquito_camo_ao.png"):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_mosquito_fb6_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
