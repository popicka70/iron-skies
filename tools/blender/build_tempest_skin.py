"""4K photoreal PBR surface & paint synthesizer for the Hawker Tempest Mk V.

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`tempest_v_camo_ao.png`) baked by `build_tempest.py` and writes:

    <texture_dir>/tempest_v_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/tempest_v_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/tempest_v_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/tempest_v_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity:
    Hawker Tempest Mk V Series 2, serial JN751, codes JF-E
    No. 3 Squadron RAF, No. 150 Wing, 2nd TAF, June 1944
    RAF Temperate Day Fighter Scheme (BS 381C Dark Green / Ocean Grey high
    demarcation over Medium Sea Grey undersides, 18-inch Sky Type S rear
    fuselage band & bulbous spinner, Identification Yellow outer wing leading
    edges, pure-vector Type B upperwing, Type C underwing & Type C1 fuselage
    roundels, Type C fin flash, June 1944 Normandy lower-wing & lower-fuselage
    black-and-white invasion stripes, NO STEP wing-root stencils, stressed-skin
    flush-riveted Alclad seams, Sabre cowling Dzus fasteners, fabric rib tapes
    on rudder/elevators/ailerons, Napier Sabre IIA 12-stub exhaust staining,
    and 20 mm Hispano Mk V cordite fouling).

Usage:
    python3 tools/blender/build_tempest_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated 1944 RAF Day Fighter & Tempest metal/fabric colours (sRGB 0..1)
# ---------------------------------------------------------------------------

COL_DARK_GREEN = np.array([64, 75, 50], dtype=np.float32) / 255.0        # BS 381C 241 MAP Dark Green
COL_OCEAN_GREY = np.array([92, 102, 110], dtype=np.float32) / 255.0      # BS 381C 629 MAP Ocean Grey
COL_MED_SEA_GREY = np.array([138, 145, 150], dtype=np.float32) / 255.0   # BS 381C 637 MAP Medium Sea Grey
COL_SKY = np.array([176, 185, 154], dtype=np.float32) / 255.0            # BS 381C 210 MAP Sky Type S
COL_YELLOW = np.array([198, 152, 42], dtype=np.float32) / 255.0          # BS 381C 356 ID Yellow
COL_RAF_RED = np.array([126, 44, 38], dtype=np.float32) / 255.0          # RAF Dull Red
COL_RAF_BLUE = np.array([38, 50, 82], dtype=np.float32) / 255.0          # RAF Dull Blue
COL_RAF_WHITE = np.array([204, 200, 190], dtype=np.float32) / 255.0      # Aged off-white insignia / stripes
COL_STRIPE_BLK = np.array([28, 30, 31], dtype=np.float32) / 255.0        # Field-applied invasion stripe black
COL_SERIAL_BLK = np.array([26, 28, 29], dtype=np.float32) / 255.0        # Matte black serial & stencil
COL_ALUMINIUM = np.array([162, 168, 172], dtype=np.float32) / 255.0      # Bare Alclad metal chipping
COL_PRIMER = np.array([128, 124, 90], dtype=np.float32) / 255.0          # Zinc-chromate / primer edge wear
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
    elif ch == "F":
        rect(x0, y0, x0 + s, y1)
        rect(x0, y0, x1, y0 + s)
        rect(x0, ym - s * 0.5, x1 - s * 0.65, ym + s * 0.5)
    elif ch == "J":
        rect(x1 - s, y0, x1, y1 - c)
        poly([
            (x0, y1 - h * 0.34), (x0 + s, y1 - h * 0.34), (x0 + s, y1 - s),
            (x1 - s, y1 - s), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c),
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
    elif ch == "7":
        rect(x0, y0, x1, y0 + s)
        poly([(x1 - s * 1.1, y0 + s), (x1, y0 + s), (xm - s * 0.1, y1), (xm - s * 1.2, y1)])
    elif ch == "5":
        rect(x0, y0, x1, y0 + s)
        rect(x0, y0, x0 + s, ym)
        poly([
            (x0, ym - s * 0.4), (x1 - c, ym - s * 0.4), (x1, ym - s * 0.4 + c),
            (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c),
            (x0, y1 - h * 0.25), (x0 + s, y1 - h * 0.25), (x0 + s, y1 - s),
            (x1 - s, y1 - s), (x1 - s, ym + s * 0.4), (x0, ym + s * 0.4),
        ])
    elif ch == "1":
        rect(xm - s * 0.5, y0, xm + s * 0.5, y1)
        rect(xm - s * 1.2, y0, xm + s * 0.5, y0 + s * 0.9)
        rect(xm - s * 1.3, y1 - s * 0.85, xm + s * 1.3, y1)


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
    poly_m([(-0.62, 4.10), (0.62, 4.10), (0.65, 2.75), (0.15, 2.15), (-0.42, 2.30), (-0.64, 3.10)])
    # Starboard inboard wing + root
    poly_m([(0.25, 2.55), (2.35, 2.58), (2.75, 1.85), (2.40, 0.45), (1.35, -0.35), (0.35, -0.85), (-0.50, -0.50), (-0.45, 1.35)])
    # Starboard outer wingtip band
    poly_m([(3.65, -0.10), (3.85, 0.95), (4.65, 1.50), (4.85, 2.48), (6.35, 2.38), (6.35, 0.90), (5.35, 0.35), (4.25, -0.05)])
    # Port inboard wing + root
    poly_m([(-4.35, 0.05), (-4.30, 1.30), (-3.55, 1.85), (-3.15, 2.55), (-1.45, 2.62), (-1.20, 1.95), (-1.90, 1.05), (-2.15, 0.05), (-2.80, -0.30)])
    # Port outer wingtip band
    poly_m([(-6.35, 0.85), (-6.35, 2.38), (-5.20, 2.42), (-4.75, 1.65), (-5.45, 1.05), (-5.50, 0.45)])
    # Aft fuselage saddle ahead of tailplane
    poly_m([(-0.55, -1.55), (0.55, -1.55), (0.48, -3.15), (0.10, -3.80), (-0.48, -3.35)])
    # Tailplane disruptive patches
    poly_m([(-2.25, -5.25), (-2.25, -4.15), (-1.45, -3.85), (-0.85, -4.25), (0.05, -3.65), (0.45, -4.10), (0.10, -4.95), (-0.75, -5.25)])
    poly_m([(1.05, -5.20), (1.15, -4.55), (1.75, -4.15), (2.25, -4.05), (2.25, -5.20)])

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

    if side > 0:
        poly_m([(4.15, 0.80), (2.60, 0.80), (2.45, 0.15), (2.75, -0.35), (4.15, -0.35)])
        poly_m([(1.35, 0.78), (0.10, 0.78), (-0.30, 0.10), (-0.45, -0.45), (1.10, -0.45)])
        poly_m([(-1.60, 0.75), (-3.10, 0.72), (-3.05, 0.08), (-2.80, -0.35), (-1.50, -0.35)])
        poly_m([(-3.55, 1.95), (-5.80, 1.95), (-5.80, 0.25), (-4.55, 0.25), (-3.85, 0.65)])
    else:
        poly_m([(4.15, 0.80), (2.55, 0.80), (2.40, 0.18), (2.78, -0.35), (4.15, -0.35)])
        poly_m([(1.40, 0.78), (0.15, 0.78), (-0.25, 0.12), (-0.42, -0.45), (1.15, -0.45)])
        poly_m([(-1.65, 0.75), (-3.15, 0.72), (-3.05, 0.10), (-2.85, -0.35), (-1.55, -0.35)])
        poly_m([(-3.60, 1.95), (-5.80, 1.95), (-5.80, 0.28), (-4.50, 0.28), (-3.80, 0.68)])

    img = img.filter(ImageFilter.GaussianBlur(0.040 * ppm))
    return np.asarray(img, dtype=np.float32) / 255.0


def wing_le_te(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Approximate Tempest Mk V elliptical wing leading-edge and trailing-edge Y vs |X|."""
    # Root |X|=0.56: LE=+2.60, TE=-0.65; mid |X|=3.00: LE=+2.53, TE=+0.05; tip |X|=6.25: LE=+2.15, TE=+1.35
    t_in = np.clip((abs_x - 0.56) / (3.00 - 0.56), 0.0, 1.0)
    t_out = np.clip((abs_x - 3.00) / (6.25 - 3.00), 0.0, 1.0)
    le_y = np.where(abs_x < 3.00, 2.60 - 0.07 * t_in, 2.53 - 0.38 * (t_out ** 1.4))
    te_y = np.where(abs_x < 3.00, -0.65 + 0.70 * t_in, 0.05 + 1.30 * (t_out ** 1.15))
    return le_y, te_y


# ---------------------------------------------------------------------------
# Main 4K photoreal skin synthesizer
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, texture_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("[tempest-skin] Loading 4K baked geometry buffers...")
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
    # Tags: 0=fuselage/chin_radiator, 1=wing/blisters, 2=fabric_control (aileron/elev/rudder),
    #       3=spinner, 4=canopy_frame, 5=flaps, 6=gear_doors, 7=fin, 8=tailplane
    del pos, nrm, tag_raw, nlen

    raw_ao_path = cache / "ao_raw.png"
    ao_path = out / "tempest_v_camo_ao.png"
    src_ao = raw_ao_path if raw_ao_path.exists() else ao_path
    if src_ao.exists():
        ao_2k = np.asarray(Image.open(src_ao).convert("L"), dtype=np.float32) / 255.0
        ao_4k = np.asarray(
            Image.fromarray((ao_2k * 255.0).astype(np.uint8)).resize((W, H), Image.Resampling.BILINEAR),
            dtype=np.float32,
        ) / 255.0
    else:
        ao_4k = np.ones((H, W), dtype=np.float32)

    print("[tempest-skin] Generating multi-scale 3D noise & stressed-skin fields...")
    n_broad = value_noise_3d(X, Y, Z, 1.25, 101)
    n_mid = value_noise_3d(X, Y, Z, 5.2, 202)
    n_fine = value_noise_3d(X, Y, Z, 28.0, 303)
    n_micro = value_noise_3d(X, Y, Z, 120.0, 404)
    n_ultra = value_noise_3d(X, Y, Z, 290.0, 606)
    n_stream = value_noise_3d(X * 6.5, Y * 0.50, Z * 6.5, 2.0, 707)
    n_stream_fine = value_noise_3d(X * 15.0, Y * 1.0, Z * 15.0, 2.2, 808)

    # Spatial classification
    is_fuse_body = (tag == 0) & (absX < 0.64)
    is_fin_body = (tag == 7) | ((tag == 2) & (absX < 0.12) & (Y < -4.60))
    is_spinner = (tag == 3)
    is_canopy_frame = (tag == 4)
    is_gear_door = (tag == 6)
    is_wing_area = (tag == 1) | (tag == 5) | ((tag == 2) & (absX > 3.50) & (Y > -0.50))
    is_tailplane_area = (tag == 8) | ((tag == 2) & (absX > 0.12) & (Y < -3.20))

    # =========================================================================
    # 1. CAMOUFLAGE BASE (Dark Green / Ocean Grey over Medium Sea Grey)
    # =========================================================================
    print("[tempest-skin] Painting RAF Day Fighter Scheme & No. 3 Sqn JF-E JN751...")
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

    # High demarcation Medium Sea Grey underside (chin radiator lower half + belly + wing/tailplane undersides)
    demarc_fuse = -0.32 + 0.06 * smoothstep(-1.0, -4.5, Y) + 0.020 * (n_broad - 0.5)
    # Chin radiator bath (Z < -0.55) wraps Medium Sea Grey cleanly up around the lower lip
    is_chin_bath = is_fuse_body & (Y > 2.20) & (Z < -0.45)
    lower_fuse_w = np.where(is_fuse_body, 1.0 - smoothstep(demarc_fuse - 0.04, demarc_fuse + 0.04, Z), 0.0)
    lower_fuse_w = np.where(is_chin_bath & (Z < -0.68), 1.0, lower_fuse_w)
    lower_wing_w = np.where(is_wing_area | is_tailplane_area, smoothstep(0.05, -0.22, Nz), 0.0)
    under_w = np.clip(np.maximum(lower_fuse_w, lower_wing_w), 0.0, 1.0)
    under_w = np.where(is_gear_door, 1.0, under_w)
    under_w = np.where(is_fin_body | is_canopy_frame, 0.0, under_w)

    upper_col = COL_OCEAN_GREY * (1.0 - green_mask[:, :, None]) + COL_DARK_GREEN * green_mask[:, :, None]
    albedo = upper_col * (1.0 - under_w[:, :, None]) + COL_MED_SEA_GREY * under_w[:, :, None]
    del upper_col

    # Gear door inner faces -> RAF Interior Grey-Green
    door_inner = is_gear_door & (
        ((X < -2.1) & (Nx > 0.25)) | ((X > 2.1) & (Nx < -0.25))
        | ((absX < 1.5) & ((Nx * np.sign(X) < -0.25) | (Nz > 0.20)))
    )
    albedo = np.where(door_inner[:, :, None], COL_BAY_GREEN, albedo)

    # Canopy frame -> Dark Green / Ocean Grey camo match (darkened slightly inside)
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
    # 5 alternating 18-in (0.456 m) bands: White / Black / White / Black / White
    # Lower wings: |X| in [0.70, 2.98]
    wing_band_idx = np.floor((absX - 0.70) / 0.456).astype(np.int32)
    in_wing_stripe = is_wing_area & (Nz < -0.18) & (absX >= 0.70) & (absX <= 2.98)
    wing_stripe_w = np.where(in_wing_stripe, smoothstep(0.70, 0.715, absX) * (1.0 - smoothstep(2.965, 2.98, absX)), 0.0)
    wing_is_white = (wing_band_idx % 2) == 0
    wing_stripe_col = np.where(wing_is_white[:, :, None], COL_RAF_WHITE, COL_STRIPE_BLK)
    albedo = albedo * (1.0 - wing_stripe_w[:, :, None]) + wing_stripe_col * wing_stripe_w[:, :, None]

    # Lower rear fuselage: Y in [-3.01, -0.73], Z < -0.22 (under-fuselage Normandy stripes below JF-E)
    r_fuse_roundel = np.hypot(Y - (-2.05), Z - (-0.01))
    fuse_band_idx = np.floor((Y - (-3.01)) / 0.456).astype(np.int32)
    in_fuse_stripe = is_fuse_body & (Z < -0.21) & (Y >= -3.01) & (Y <= -0.73) & (r_fuse_roundel > 0.43)
    fuse_stripe_w = np.where(
        in_fuse_stripe,
        smoothstep(-3.01, -2.995, Y) * (1.0 - smoothstep(-0.745, -0.73, Y)) * (1.0 - smoothstep(-0.23, -0.205, Z)),
        0.0,
    )
    fuse_is_white = (fuse_band_idx % 2) == 0
    fuse_stripe_col = np.where(fuse_is_white[:, :, None], COL_RAF_WHITE, COL_STRIPE_BLK)
    albedo = albedo * (1.0 - fuse_stripe_w[:, :, None]) + fuse_stripe_col * fuse_stripe_w[:, :, None]

    # =========================================================================
    # 3. YELLOW LEADING-EDGE STRIPS, ROUNDELS, JF-E CODES, JN751 SERIAL & NO STEP
    # =========================================================================
    marking_mask = np.maximum.reduce([sky_band, wing_stripe_w, fuse_stripe_w]).astype(np.float32)

    le_y, te_y = wing_le_te(absX)
    chord = np.maximum(0.15, le_y - te_y)
    c_frac = (le_y - Y) / chord

    # Yellow wing leading-edge fighter strips outboard of cannon bays (|X| in [2.98, 5.95])
    le_strip = np.where(
        is_wing_area & (absX > 2.98) & (absX < 5.95) & (c_frac < 0.058),
        smoothstep(2.98, 3.01, absX) * (1.0 - smoothstep(5.91, 5.95, absX)) * (1.0 - smoothstep(0.048, 0.058, c_frac)),
        0.0,
    )
    albedo = albedo * (1.0 - le_strip[:, :, None]) + COL_YELLOW * le_strip[:, :, None]
    marking_mask = np.maximum(marking_mask, le_strip)

    def paint_disc(cx, cy, r_m, col, cond):
        nonlocal albedo, marking_mask
        dist = np.hypot(X - cx, Y - cy)
        r_var = r_m + 0.0025 * (n_fine - 0.5)
        w = np.where(cond, 1.0 - smoothstep(r_var - 0.006, r_var + 0.006, dist), 0.0)
        albedo = albedo * (1.0 - w[:, :, None]) + col * w[:, :, None]
        marking_mask = np.maximum(marking_mask, w)

    # Upper wing Type B roundels (56 in -> R=0.62 m to sit cleanly forward of aileron hinge)
    upper_wing = is_wing_area & (Nz > 0.35) & (absX > 3.2) & (Y > 0.85) & (Y < 2.40)
    for sx in (-1.0, 1.0):
        paint_disc(sx * 4.45, 1.62, 0.620, COL_RAF_BLUE, upper_wing)
        paint_disc(sx * 4.45, 1.62, 0.248, COL_RAF_RED, upper_wing)

    # Underwing Type C roundels (36 in -> R=0.45 m, outboard of D-Day stripes)
    lower_wing = is_wing_area & (Nz < -0.35) & (absX > 3.2) & (Y > 0.85) & (Y < 2.40)
    for sx in (-1.0, 1.0):
        paint_disc(sx * 4.45, 1.62, 0.450, COL_RAF_BLUE, lower_wing)
        paint_disc(sx * 4.45, 1.62, 0.270, COL_RAF_WHITE, lower_wing)
        paint_disc(sx * 4.45, 1.62, 0.150, COL_RAF_RED, lower_wing)

    # Fuselage Type C1 roundels (32 in -> R=0.41 m at Y=-2.05, Z=-0.06)
    fuse_side = is_fuse_body & (np.abs(Nx) > 0.45) & (Y < -0.70) & (Y > -4.30)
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

    # Fin flash Type C (24 x 24 in on vertical fin: Y in [-4.98, -4.40], Z in [0.68, 1.28])
    fin_side = is_fin_body & (np.abs(Nx) > 0.40)
    ff_z = smoothstep(0.67, 0.69, Z) * (1.0 - smoothstep(1.27, 1.29, Z))
    ff_red = np.where(fin_side, ff_z * smoothstep(-4.60, -4.58, Y) * (1.0 - smoothstep(-4.40, -4.38, Y)), 0.0)
    ff_wht = np.where(fin_side, ff_z * smoothstep(-4.72, -4.70, Y) * (1.0 - smoothstep(-4.60, -4.58, Y)), 0.0)
    ff_blu = np.where(fin_side, ff_z * smoothstep(-4.98, -4.96, Y) * (1.0 - smoothstep(-4.72, -4.70, Y)), 0.0)
    for msk, col in ((ff_red, COL_RAF_RED), (ff_wht, COL_RAF_WHITE), (ff_blu, COL_RAF_BLUE)):
        albedo = albedo * (1.0 - msk[:, :, None]) + col * msk[:, :, None]
        marking_mask = np.maximum(marking_mask, msk)

    # Squadron codes JF-E & serial JN751
    # Port (-X, viewing from port means +Y nose is LEFT): nose->tail reads JF [O] E  JN751
    # Starboard (+X, viewing from starboard means -Y tail is LEFT): tail->nose reads E [O] JF
    port_codes = rasterize_raf_string("JFE", [-0.98, -1.36, -2.72], 0.02, 0.44, 0.25, 0.072, side_u, side_v, ppm=180, mirror_u=True)
    stbd_codes = rasterize_raf_string("EJF", [-2.72, -1.36, -0.98], 0.02, 0.44, 0.25, 0.072, side_u, side_v, ppm=180, mirror_u=False)
    port_serial = rasterize_raf_string("JN751", [-3.62, -3.73, -3.84, -3.95, -4.06], -0.14, 0.17, 0.085, 0.022, side_u, side_v, ppm=180, mirror_u=True)
    stbd_serial = rasterize_raf_string("JN751", [-4.06, -3.95, -3.84, -3.73, -3.62], -0.14, 0.17, 0.085, 0.022, side_u, side_v, ppm=180, mirror_u=False)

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
    ns_wing_r_img = rasterize_raf_string("NOSTEP", [0.76, 0.87, 1.02, 1.13, 1.24, 1.35], 0.35, 0.10, 0.072, 0.018, (0.0, 2.0), (-0.4, 1.2), ppm=220, mirror_u=False)
    ns_wing_l_img = rasterize_raf_string("NOSTEP", [-1.35, -1.24, -1.13, -0.98, -0.87, -0.76], 0.35, 0.10, 0.072, 0.018, (-2.0, 0.0), (-0.4, 1.2), ppm=220, mirror_u=False)
    ns_wing_r = np.where(upper_inboard & (X > 0.0), sample_2d(ns_wing_r_img, X, Y, (0.0, 2.0), (-0.4, 1.2)), 0.0)
    ns_wing_l = np.where(upper_inboard & (X < 0.0), sample_2d(ns_wing_l_img, X, Y, (-2.0, 0.0), (-0.4, 1.2)), 0.0)
    stencil_blk = np.clip(walk_bar + ns_wing_r + ns_wing_l, 0.0, 1.0)
    albedo = albedo * (1.0 - 0.82 * stencil_blk[:, :, None]) + COL_SERIAL_BLK * (0.82 * stencil_blk[:, :, None])
    del ns_wing_r_img, ns_wing_l_img

    # =========================================================================
    # 4. ALL-METAL STRESSED-SKIN SHEET TONING & SUN-CHALKING
    # =========================================================================
    print("[tempest-skin] Applying sheet-metal panel toning & sun-chalking...")
    fuse_bins = np.searchsorted(np.array([-4.5, -3.5, -2.5, -1.4, -0.2, 0.9, 1.9, 2.9, 3.6], dtype=np.float32), Y)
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
    print("[tempest-skin] Synthesizing 4K stressed-skin seams, Dzus fasteners, flush rivets & fabric tapes...")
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

    # Sabre engine cowling panel seams & fuselage circumferential frame seams
    is_cowl = is_fuse_body & (Y > 1.05)
    for fy in (3.70, 3.30, 2.75, 2.15, 1.50, 0.90, -0.45, -1.25, -2.05, -2.95, -3.55, -4.25):
        ew = 0.78 if fy > 1.0 else 0.14
        add_groove(np.abs(Y - fy), is_fuse_body, 0.0020, 0.44, 0.26, edge_wear=ew)

    # Longitudinal cowling & fuselage longeron seams
    add_groove(np.abs(Z - 0.12), is_cowl & (np.abs(Nx) > 0.35), 0.0021, 0.50, 0.30, edge_wear=0.82)
    add_groove(np.abs(Z + 0.34), is_cowl & (np.abs(Nx) > 0.35), 0.0020, 0.46, 0.26, edge_wear=0.65)
    add_groove(np.abs(absX - 0.24), is_cowl & (Z > 0.15), 0.0019, 0.42, 0.24, edge_wear=0.60)
    add_groove(np.abs(Z - (-0.12)), is_fuse_body & (Y < 1.0) & (np.abs(Nx) > 0.45), 0.0017, 0.30, 0.18, edge_wear=0.10)

    # Quick-release Dzus fasteners along Sabre cowling seams
    y_mod_f = np.abs(((Y + 0.05) % 0.11) - 0.055)
    fast_d = np.minimum(
        np.hypot(y_mod_f, np.abs(Z - 0.12)),
        np.hypot(np.minimum(np.abs(Y - 2.15), np.abs(Y - 3.30)), np.abs(((Z + 0.04) % 0.095) - 0.0475)),
    )
    fast_ring = np.where(is_cowl & (np.abs(Nx) > 0.30), np.exp(-((fast_d - 0.0058) / 0.0016) ** 2), 0.0)
    fast_ctr = np.where(is_cowl & (np.abs(Nx) > 0.30), 1.0 - smoothstep(0.0040, 0.0062, fast_d), 0.0)
    height[:] -= fast_ring * 0.36
    height[:] += fast_ctr * 0.10
    cavity[:] *= 1.0 - fast_ring * 0.30
    fastener_metal = np.maximum(fastener_metal, np.clip(fast_ctr * 0.78, 0.0, 1.0))

    # Wing main spar, rear spar, gun bay hatches & spanwise panel seams
    add_groove(np.abs(c_frac - 0.28) * chord, is_wing_area & (absX > 0.60) & (absX < 5.95), 0.0019, 0.38, 0.22, edge_wear=0.20)
    add_groove(np.abs(c_frac - 0.68) * chord, is_wing_area & (absX > 0.60) & (absX < 5.90), 0.0019, 0.40, 0.24, edge_wear=0.18)
    for wx in (0.75, 1.45, 2.15, 2.95, 3.65, 4.45, 5.25):
        add_groove(np.abs(absX - wx), is_wing_area & (c_frac > 0.04) & (c_frac < 0.94), 0.0017, 0.32, 0.18, edge_wear=0.22 if 2.0 < wx < 3.1 else 0.12)
    # 20 mm cannon ammunition & breech access hatches (upper wing |X| in [2.25, 2.95], c_frac in [0.18, 0.56])
    gun_hatch = is_wing_area & (Nz > 0.4) & (absX > 2.22) & (absX < 2.98) & (c_frac > 0.16) & (c_frac < 0.56)
    add_groove(np.abs(c_frac - 0.18) * chord, gun_hatch, 0.0018, 0.42, 0.26, edge_wear=0.55)
    add_groove(np.abs(c_frac - 0.54) * chord, gun_hatch, 0.0018, 0.42, 0.26, edge_wear=0.55)

    # Flush-riveted Alclad rivet rows along wing spars & fuselage frames (subtle micro-dimples)
    rivet_wing_y = np.abs(((Y + 0.02) % 0.048) - 0.024)
    rivet_wing_x = np.abs(((absX + 0.02) % 0.048) - 0.024)
    riv_w_d = np.minimum(
        np.hypot(np.abs(c_frac - 0.28) * chord - 0.018, rivet_wing_x),
        np.hypot(np.abs(absX - 2.95) - 0.018, rivet_wing_y),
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
    print("[tempest-skin] Applying Napier Sabre exhaust plumes, 20 mm cordite, chipping & ORM...")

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
    # 6 stubs per side at |X| ~ 0.50, Y in [2.43, 3.55], Z ~ -0.04; trails aft along cowling flanks
    ex_aft = np.clip(3.55 - Y, 0.0, 3.8)
    ex_z_center = -0.05 - 0.04 * ex_aft
    ex_half_z = 0.08 + 0.075 * ex_aft
    ex_dist = np.abs(Z - ex_z_center) / ex_half_z
    ex_reach = smoothstep(0.0, 0.22, 3.55 - Y) * (1.0 - smoothstep(1.80, 3.85, 3.55 - Y))
    ex_turb = 0.80 + 0.32 * n_stream + 0.16 * (n_fine - 0.5)
    ex_core = np.exp(-(ex_dist ** 2)) * ex_reach * ex_turb
    ex_halo = np.exp(-((ex_dist / 1.75) ** 2)) * ex_reach * (0.65 + 0.35 * n_broad)
    ex_lead = np.exp(-((ex_dist / 0.50) ** 2)) * smoothstep(0.0, 0.18, 3.52 - Y) * (1.0 - smoothstep(0.70, 1.85, 3.52 - Y))

    ex_surface_ok = is_fuse_body & (np.abs(Nx) > 0.45) & (Y < 3.60) & (Y > -0.35)
    soot_core = np.where(ex_surface_ok, np.clip(ex_core * 0.74, 0.0, 0.82), 0.0)
    soot_halo = np.where(ex_surface_ok, np.clip(ex_halo * 0.36, 0.0, 0.48), 0.0)
    soot_lead = np.where(ex_surface_ok, np.clip(ex_lead * 0.26, 0.0, 0.32), 0.0)

    albedo = albedo * (1.0 - soot_halo[:, :, None]) + COL_SOOT_BROWN * soot_halo[:, :, None]
    albedo = albedo * (1.0 - soot_core[:, :, None]) + COL_SOOT_DARK * soot_core[:, :, None]
    albedo = albedo * (1.0 - soot_lead[:, :, None]) + COL_SOOT_LEAD * soot_lead[:, :, None]

    # --- B. 4x 20 mm Hispano Mk V wing cannon cordite fouling (|X| = 2.55, 2.78, Y = 2.50) ---
    gun_aft = np.clip(2.55 - Y, 0.0, 1.25)
    gun_in = smoothstep(0.0, 0.05, gun_aft) * (1.0 - smoothstep(0.32, 1.15, gun_aft))
    gun_w = np.exp(-((np.minimum(np.abs(absX - 2.55), np.abs(absX - 2.78))) / (0.030 + 0.032 * gun_aft)) ** 2)
    gun_soot = np.where(is_wing_area & (absX > 2.30) & (absX < 3.05), gun_in * gun_w * 0.56 * (0.65 + 0.45 * n_stream_fine), 0.0)
    albedo = albedo * (1.0 - gun_soot[:, :, None]) + COL_SOOT_DARK * gun_soot[:, :, None]

    soot_total = np.clip(np.maximum(soot_core, gun_soot), 0.0, 1.0)
    roughness = np.maximum(roughness, 0.54 + 0.40 * soot_total)

    # --- C. Crew-boarding boot dirt & Alclad metal chipping ---
    port_root = is_wing_area & (Nz > 0.35) & (X < -0.55) & (X > -1.45) & (Y > -0.60) & (Y < 1.10)
    root_falloff = (1.0 - smoothstep(0.62, 1.40, absX)) * smoothstep(-0.60, 0.05, Y) * (1.0 - smoothstep(0.65, 1.10, Y))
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
    spin_chips = np.where(is_spinner & (Y > 4.42), smoothstep(0.66, 0.77, chip_grain) * 0.42, 0.0)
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
    print("[tempest-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "tempest_v_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "tempest_v_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "tempest_v_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "tempest_v_camo_ao.png", optimize=True)

    print(
        f"  [stats] upper-wing mean roughness: {roughness[upper_wing].mean():.3f}, "
        f"soot max: {soot_total.max():.2f}, metal chips >0.5 px: {int((metal_chips > 0.5).sum())}, "
        f"oil >0.2 px: {int((oil_belly > 0.2).sum())}"
    )
    for fn in ("tempest_v_paint_albedo.png", "tempest_v_camo_normal.png", "tempest_v_camo_orm.png", "tempest_v_camo_ao.png"):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_tempest_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
