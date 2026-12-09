"""4K photoreal PBR surface & paint synthesizer for the Handley Page Halifax B Mk III.

100% original procedural textures (Protected ADR-0015; zero external image inputs).

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`halifax_camo_ao.png`) baked by `build_halifax_b3.py` and writes:

    <texture_dir>/halifax_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/halifax_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/halifax_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/halifax_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity (matching art/aircraft/halifax-b3/scheme.json):
    Handley Page Halifax B Mk III, serial LV907, codes NP-F
    No. 158 Squadron (No. 4 Group), RAF Bomber Command, RAF Lissett, mid-1944.
    RAF Bomber Command Night Scheme: MAP Dark Green / Dark Earth upper disruptive
    camouflage over dead-matte Special Night (RDM 2A charcoal-black) undersides,
    lower nacelles and high wavy-demarcation fuselage flanks; crisp pure-vector
    Dull Red NP-F squadron codes & LV907 serial (non-mirrored on both flanks),
    Type C1 fuselage & Type B upper-wing roundels, Type C outer D-fin flashes,
    wing-walk non-skid pads & red warning borders, subtle panel-to-panel tonal &
    sheen variation, flush panel seams, raised rivet rows, doped-fabric rib
    stitching on control surfaces, and 4x Bristol Hercules XVI radial exhaust
    soot plumes & oil seepage streaks.

Usage:
    python3 tools/blender/build_halifax_b3_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated 1944 RAF Bomber Command Night Scheme colours (sRGB 0..1)
# ---------------------------------------------------------------------------

COL_NIGHT = np.array([27, 28, 30], dtype=np.float32) / 255.0              # Special Night RDM 2A charcoal-black
COL_DARK_GREEN = np.array([53, 67, 47], dtype=np.float32) / 255.0         # BS 381C 241 MAP Dark Green
COL_DARK_EARTH = np.array([98, 76, 54], dtype=np.float32) / 255.0         # BS 381C 450 MAP Dark Earth
COL_RAF_RED = np.array([138, 46, 40], dtype=np.float32) / 255.0           # RAF Dull Red (codes, serial, roundel)
COL_RAF_BLUE = np.array([29, 48, 89], dtype=np.float32) / 255.0           # RAF Dull Blue (roundel, fin flash)
COL_RAF_WHITE = np.array([212, 210, 200], dtype=np.float32) / 255.0       # Aged RAF insignia off-white
COL_RAF_YELLOW = np.array([214, 176, 58], dtype=np.float32) / 255.0       # RAF Identification Yellow
COL_WALKWAY = np.array([32, 33, 34], dtype=np.float32) / 255.0            # Gritty non-slip wing walkway
COL_STENCIL_RED = np.array([148, 42, 36], dtype=np.float32) / 255.0       # Walkway / NO STEP red line
COL_STENCIL_YELLOW = np.array([198, 156, 40], dtype=np.float32) / 255.0   # Fuel filler cap stencil yellow
COL_INTERIOR_GREEN = np.array([76, 92, 70], dtype=np.float32) / 255.0     # RAF Interior Grey-Green (bay door inner)
COL_ALCLAD_CHIP = np.array([162, 168, 173], dtype=np.float32) / 255.0     # Exposed dull Alclad bare aluminum
COL_SOOT_DARK = np.array([18, 17, 16], dtype=np.float32) / 255.0          # Charcoal Hercules exhaust soot
COL_SOOT_BROWN = np.array([52, 41, 32], dtype=np.float32) / 255.0         # Warm burnt-carbon exhaust halo
COL_SOOT_LEAD = np.array([86, 80, 70], dtype=np.float32) / 255.0          # 100-octane TEL leaded-fuel streak
COL_OIL = np.array([20, 17, 14], dtype=np.float32) / 255.0                # Radial oil seepage
COL_DIRT = np.array([78, 72, 60], dtype=np.float32) / 255.0               # Wing-walk mud / chalk dust

# Exact Halifax B Mk III geometry references matching tools/blender/build_halifax_b3.py
COG_S = 8.20
ENGINE_X = (3.78, 7.72)
ENGINE_S = (4.39, 5.32)
ENGINE_Y = (COG_S - ENGINE_S[0], COG_S - ENGINE_S[1])  # (+3.81, +2.88)
ENGINE_Z = (-0.41, -0.23)

_WING_X = np.array(
    [0.0, 3.80, 4.75, 6.60, 7.72, 9.20, 10.10, 12.00, 14.00, 14.90, 15.24, 15.49, 15.67, 15.79, 15.875],
    dtype=np.float32,
)
_WING_LE_Y = COG_S - np.array(
    [6.70, 6.70, 6.79, 7.13, 7.33, 7.58, 7.74, 8.07, 8.40, 8.55, 8.65, 8.80, 8.99, 9.16, 9.48],
    dtype=np.float32,
)
_WING_TE_Y = COG_S - np.array(
    [11.53, 11.53, 11.49, 11.32, 11.23, 11.18, 11.01, 10.83, 10.64, 10.51, 10.36, 10.18, 10.02, 9.80, 9.53],
    dtype=np.float32,
)


# ---------------------------------------------------------------------------
# Fast deterministic 3D smooth value noise & sampling utilities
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
    img: np.ndarray,
    u: np.ndarray,
    v: np.ndarray,
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    clamp_outside: bool = False,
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
    if clamp_outside:
        return out
    in_bounds = (u >= u0) & (u <= u1) & (v >= v0) & (v <= v1)
    return np.where(in_bounds, out, 0.0)


def catmull_rom(points: list[list[float]], samples: int = 10) -> list[tuple[float, float]]:
    n = len(points)
    out = []
    for i in range(n):
        p0, p1, p2, p3 = (np.asarray(points[(i + k) % n], float) for k in (-1, 0, 1, 2))
        for j in range(samples):
            t = j / samples
            t2, t3 = t * t, t * t * t
            p = 0.5 * (
                (2 * p1)
                + (-p0 + p2) * t
                + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                + (-p0 + 3 * p1 - 3 * p2 + p3) * t3
            )
            out.append((float(p[0]), float(p[1])))
    return out


def rasterize_camo_view(view: dict, ppm: int = 160) -> tuple[np.ndarray, np.ndarray]:
    """Rasterize ONLY the Dark Green & Dark Earth camouflage shapes from scheme.json.

    Returns (camo_mask, earth_weight) in [0, 1]:
        camo_mask    = 1 where upper camo (green or earth) covers Night base
        earth_weight = 1 for Dark Earth, 0 for Dark Green
    """
    (u0, u1), (v0, v1) = view["u_range"], view["v_range"]
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    base = view["base"]
    camo_mask = np.ones((H, W), dtype=np.float32) if base in ("green", "earth") else np.zeros((H, W), dtype=np.float32)
    earth_w = np.ones((H, W), dtype=np.float32) if base == "earth" else np.zeros((H, W), dtype=np.float32)

    def to_px(u: float, v: float) -> tuple[float, float]:
        return (u - u0) * ppm, (v1 - v) * ppm

    for shape in view.get("shapes", []):
        col = shape["color"]
        if col not in ("green", "earth"):
            continue
        pts = shape["points"]
        if shape.get("smooth", True) and len(pts) >= 3:
            pts = catmull_rom(pts, samples=10)
        mask_img = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mask_img).polygon([to_px(u, v) for u, v in pts], fill=255)
        soft_px = float(shape.get("soft", 0.04)) * ppm
        if soft_px > 0.5:
            mask_img = mask_img.filter(ImageFilter.GaussianBlur(soft_px))
        alpha = (np.asarray(mask_img, dtype=np.float32) / 255.0) * float(shape.get("opacity", 1.0))
        camo_mask = np.clip(camo_mask + alpha * (1.0 - camo_mask), 0.0, 1.0)
        if col == "earth":
            earth_w = earth_w * (1.0 - alpha) + alpha
        else:
            earth_w = earth_w * (1.0 - alpha)
    return camo_mask, earth_w


# ---------------------------------------------------------------------------
# Pure-vector RAF Bomber Command wartime block glyphs (NP, F, LV907)
# ---------------------------------------------------------------------------


def draw_raf_glyph(
    draw: ImageDraw.ImageDraw, ch: str, x0: float, y0: float, w: float, h: float, stroke: float, fill: int = 255
) -> None:
    """Draw a crisp WW2 RAF Air Ministry block character (N, P, F, L, V, 9, 0, 7)."""
    s = stroke
    c = s * 0.72
    x1 = x0 + w
    y1 = y0 + h
    ym = 0.5 * (y0 + y1)

    def rect(ax, ay, bx, by):
        draw.rectangle([ax, ay, bx, by], fill=fill)

    def poly(pts):
        draw.polygon(pts, fill=fill)

    if ch == "N":
        rect(x0, y0, x0 + s, y1)
        rect(x1 - s, y0, x1, y1)
        poly([(x0, y0), (x0 + s * 1.08, y0), (x1, y1), (x1 - s * 1.08, y1)])
    elif ch == "P":
        rect(x0, y0, x0 + s, y1)
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym + s * 0.38 - c),
            (x1 - c, ym + s * 0.38), (x0, ym + s * 0.38),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.42], fill=0)
    elif ch == "F":
        rect(x0, y0, x0 + s, y1)
        rect(x0, y0, x1, y0 + s)
        rect(x0, ym - s * 0.48, x1 - w * 0.16, ym + s * 0.52)
    elif ch == "L":
        rect(x0, y0, x0 + s, y1)
        rect(x0, y1 - s, x1, y1)
    elif ch == "V":
        xm = 0.5 * (x0 + x1)
        poly([(x0, y0), (x0 + s * 1.08, y0), (xm + s * 0.50, y1), (xm - s * 0.50, y1)])
        poly([(x1 - s * 1.08, y0), (x1, y0), (xm + s * 0.50, y1), (xm - s * 0.50, y1)])
    elif ch == "9":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c), (x1 - c, y1),
            (x0 + c * 0.4, y1), (x0 + c * 0.4, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.42),
            (x0 + c, ym + s * 0.42), (x0, ym + s * 0.42 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.42], fill=0)
    elif ch == "0":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, y1 - s], fill=0)
    elif ch == "7":
        rect(x0, y0, x1, y0 + s)
        poly([(x1 - s * 1.08, y0), (x1, y0), (x0 + w * 0.34 + s, y1), (x0 + w * 0.34, y1)])


def rasterize_raf_string(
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
    """Rasterize crisp RAF stencil characters into a 2D float mask [0, 1]."""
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
        draw_raf_glyph(gd, ch, pad, pad, gw, gh, gs, fill=255)
        if mirror_u:
            glyph = glyph.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        px = int(round((uc - u0) * ppm - (gw + 2 * pad) * 0.5))
        py = int(round((v1 - v_center_m) * ppm - (gh + 2 * pad) * 0.5))
        img.paste(glyph, (px, py), glyph)

    img = img.filter(ImageFilter.GaussianBlur(0.75))
    return np.asarray(img, dtype=np.float32) / 255.0


def wing_le_te_halifax(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Piecewise-linear Halifax B Mk III wing leading-edge and trailing-edge Y vs |X|."""
    le_y = np.interp(abs_x, _WING_X, _WING_LE_Y).astype(np.float32)
    te_y = np.interp(abs_x, _WING_X, _WING_TE_Y).astype(np.float32)
    return le_y, te_y


# ---------------------------------------------------------------------------
# Main 4K Photoreal RAF Bomber Command Night Scheme Synthesis Pipeline
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, texture_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parents[2]
    scheme_path = root / "art/aircraft/halifax-b3/scheme.json"
    scheme = json.loads(scheme_path.read_text(encoding="utf-8"))

    print("[halifax-skin] Loading 4K geometry buffers & 2K Cycles AO...")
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
        ao_path = out / "halifax_camo_ao.png"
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
    print("[halifax-skin] Generating deterministic 3D paint grain, panel & airflow noise...")
    n_broad = value_noise_3d(X, Y, Z, 0.80, 1709)
    n_mid = value_noise_3d(X, Y, Z, 3.6, 2837)
    n_fine = value_noise_3d(X, Y, Z, 14.5, 3943)
    n_micro = value_noise_3d(X, Y, Z, 48.0, 5051)
    n_stream = value_noise_3d(X * 2.2, Y * 0.24, Z * 2.2, 2.2, 6163)
    n_stream_fine = value_noise_3d(X * 5.0, Y * 0.50, Z * 5.0, 4.4, 7283)

    is_fuse = (tag == 0)
    is_wing = (tag == 1)
    is_nacelle = (tag == 2)
    is_tailplane = (tag == 3)
    is_fin = (tag == 4)
    is_ctrl = (tag == 5)
    is_door = (tag == 6)
    is_fairing = (tag == 7)

    is_wing_ctrl = is_ctrl & (Y > -5.5)
    is_aileron = is_wing_ctrl & (absX > 9.55)
    is_flap = is_wing_ctrl & (absX <= 9.55)
    is_rudder = is_ctrl & (Y <= -5.5) & (absX > 4.20)
    is_elevator = is_ctrl & (Y <= -5.5) & (absX <= 4.20)
    is_fin_all = is_fin | is_rudder
    is_wing_all = is_wing | is_wing_ctrl
    is_fabric = is_aileron | is_elevator | is_rudder

    le_y, te_y = wing_le_te_halifax(absX)
    chord = np.maximum(le_y - te_y, 0.35)
    c_frac = np.clip((le_y - Y) / chord, 0.0, 1.0)

    # Nearest Bristol Hercules nacelle centerline (inner 3.78 or outer 7.72)
    use_outer_eng = absX > 5.75
    eng_cx = np.where(use_outer_eng, ENGINE_X[1], ENGINE_X[0]).astype(np.float32)
    eng_cy = np.where(use_outer_eng, ENGINE_Y[1], ENGINE_Y[0]).astype(np.float32)
    eng_cz = np.where(use_outer_eng, ENGINE_Z[1], ENGINE_Z[0]).astype(np.float32)
    nac_dx = absX - eng_cx
    nac_dz = Z - eng_cz
    nac_dy = eng_cy - Y  # positive moving aft from prop plane (cowl nose is at nac_dy = 0.51)
    nac_ang = np.arctan2(nac_dz, nac_dx)

    # =========================================================================
    # 2. RAF BOMBER COMMAND NIGHT SCHEME (DARK GREEN / DARK EARTH / RDM 2A NIGHT)
    # =========================================================================
    print("[halifax-skin] Rasterizing scheme.json Dark Green / Dark Earth / Night camouflage...")
    views = scheme["views"]
    up_camo, up_earth = rasterize_camo_view(views["plan_upper"], ppm=140)
    sp_camo, sp_earth = rasterize_camo_view(views["side_port"], ppm=140)
    ss_camo, ss_earth = rasterize_camo_view(views["side_starboard"], ppm=140)

    u_up = tuple(views["plan_upper"]["u_range"])
    v_up = tuple(views["plan_upper"]["v_range"])
    u_sp = tuple(views["side_port"]["u_range"])
    v_sp = tuple(views["side_port"]["v_range"])
    u_ss = tuple(views["side_starboard"]["u_range"])
    v_ss = tuple(views["side_starboard"]["v_range"])

    plan_earth = sample_2d(up_earth, X, Y, u_up, v_up, clamp_outside=True)
    port_camo = sample_2d(sp_camo, Y, Z, u_sp, v_sp, clamp_outside=True)
    port_earth = sample_2d(sp_earth, Y, Z, u_sp, v_sp, clamp_outside=True)
    stbd_camo = sample_2d(ss_camo, Y, Z, u_ss, v_ss, clamp_outside=True)
    stbd_earth = sample_2d(ss_earth, Y, Z, u_ss, v_ss, clamp_outside=True)
    del up_camo, up_earth, sp_camo, sp_earth, ss_camo, ss_earth

    # Combine side_port & side_starboard cleanly across fuselage centerline
    is_port_side = smoothstep(0.05, -0.05, Nx)
    side_camo = stbd_camo * (1.0 - is_port_side) + port_camo * is_port_side
    side_earth = stbd_earth * (1.0 - is_port_side) + port_earth * is_port_side
    del port_camo, port_earth, stbd_camo, stbd_earth, is_port_side

    # Determine upper camo coverage & Dark Earth vs Dark Green weight per component:
    # - Fuselage: wavy shoulder demarcation from side views + plan_upper on dorsal spine (Nz > 0.35)
    fuse_top_blend = smoothstep(0.28, 0.62, Nz)
    fuse_camo_w = np.clip(side_camo * (1.0 - fuse_top_blend) + fuse_top_blend, 0.0, 1.0)
    fuse_camo_w = np.where(Nz < -0.22, 0.0, fuse_camo_w)
    fuse_earth_w = side_earth * (1.0 - fuse_top_blend) + plan_earth * fuse_top_blend

    # - Wings, Tailplane, Flap Hinges: Dark Green/Dark Earth upper surface, matte Night underside
    wing_camo_w = smoothstep(-0.08, 0.22, Nz)

    # - Nacelles & Oil Coolers: upper camo above demarc_z_m = -0.36 (feather 0.07 m), Night below
    nac_camo_w = smoothstep(-0.43, -0.29, Z) * smoothstep(-0.35, 0.05, Nz)

    # - Twin D-shaped Fins & Rudders: matte Night (camo_w = 0)
    camo_w = np.where(
        is_fuse,
        fuse_camo_w,
        np.where(
            is_nacelle,
            nac_camo_w,
            np.where(is_fin_all | is_door, 0.0, wing_camo_w),
        ),
    ).astype(np.float32)

    earth_w = np.where(is_fuse, fuse_earth_w, plan_earth).astype(np.float32)
    del side_camo, side_earth, fuse_camo_w, fuse_earth_w, plan_earth, fuse_top_blend

    # Stressed-skin panel grid for subtle panel-to-panel tonal & roughness variation
    fuse_y_stops = np.array(
        [-12.1, -11.1, -10.1, -9.1, -8.1, -7.1, -6.1, -5.1, -4.1, -3.1, -2.0, -0.9, 0.2, 1.3, 2.4, 3.5, 4.6, 5.6, 6.6],
        dtype=np.float32,
    )
    fuse_z_stops = np.array([-1.25, -0.78, -0.30, 0.18, 0.66, 1.08], dtype=np.float32)
    fuse_y_bins = np.searchsorted(fuse_y_stops, Y).astype(np.int32)
    fuse_z_bins = np.searchsorted(fuse_z_stops, Z).astype(np.int32)

    wing_x_stops = np.array(
        [0.84, 2.15, 3.78, 5.20, 6.45, 7.72, 9.62, 11.10, 12.60, 14.05, 14.92],
        dtype=np.float32,
    )
    wing_x_bins = np.searchsorted(wing_x_stops, absX).astype(np.int32)
    wing_c_bins = np.searchsorted(np.array([0.22, 0.52, 0.74], dtype=np.float32), c_frac).astype(np.int32)

    nac_y_stops = np.array([0.80, 1.48, 2.25, 3.15, 4.10], dtype=np.float32)
    nac_y_bins = np.searchsorted(nac_y_stops, nac_dy).astype(np.int32)
    nac_ang_bins = np.floor(((nac_ang + math.pi) / math.tau) * 6.0).astype(np.int32)

    fin_z_stops = np.array([-0.10, 0.45, 1.00, 1.55, 2.10, 2.65], dtype=np.float32)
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
    panel_hash2 = (((panel_id + 19) * 214013 + 2531011) & 0x7FFF).astype(np.float32) / 32767.0

    # Authentic operational weathering & panel-by-panel tonal modulation (subtle!)
    panel_tone = 0.945 + 0.105 * panel_hash
    paint_grain = (
        0.96
        + 0.065 * (n_broad - 0.5)
        + 0.042 * (n_mid - 0.5)
        + 0.025 * (n_fine - 0.5)
        + 0.015 * (n_micro - 0.5)
    )
    # Sun-bleaching fade slightly stronger on upward-facing upper surfaces
    sun_chalk = np.clip(Nz, 0.0, 1.0) * (0.035 + 0.045 * n_broad)

    upper_camo_col = (
        COL_DARK_GREEN[None, None, :] * (1.0 - earth_w[:, :, None])
        + COL_DARK_EARTH[None, None, :] * earth_w[:, :, None]
    ) * (panel_tone * paint_grain)[:, :, None]
    upper_camo_col = upper_camo_col * (1.0 - sun_chalk[:, :, None]) + np.array([0.46, 0.45, 0.41], dtype=np.float32)[None, None, :] * sun_chalk[:, :, None]

    # RDM 2A Special Night: deep charcoal-black with subtle soot/chalk modulation so panels read cleanly
    night_col = COL_NIGHT[None, None, :] * (
        0.88 + 0.20 * panel_hash[:, :, None] + 0.14 * (n_broad[:, :, None] - 0.5) + 0.06 * (n_mid[:, :, None] - 0.5)
    )

    albedo = night_col * (1.0 - camo_w[:, :, None]) + upper_camo_col * camo_w[:, :, None]

    # Slightly warmer doped-fabric tonal shift on control surfaces
    albedo = np.where(is_fabric[:, :, None], albedo * (0.97 + 0.04 * n_mid[:, :, None]), albedo)

    # Inner faces of main-gear nacelle bay doors: RAF Interior Grey-Green
    # For left inner nacelle (X ~ -3.78), doors are at X ~ -3.78 +/- 0.46; inner face points toward nacelle center!
    door_inner = is_door & (((X - np.sign(X) * ENGINE_X[0]) * Nx) < -0.25)
    albedo = np.where(
        door_inner[:, :, None],
        COL_INTERIOR_GREEN[None, None, :] * (0.92 + 0.12 * n_mid[:, :, None]),
        albedo,
    )

    # =========================================================================
    # 3. NO. 158 SQN LV907 NP-F HISTORICAL MARKINGS (4K PURE-VECTOR!)
    # =========================================================================
    print("[halifax-skin] Painting 158 Sqn NP-F codes, LV907 serial, Type B/C1 roundels & fin flashes...")

    # --- A. Type B Upper-Wing Roundels (Port & Starboard at X = +/-12.26, Y = -1.33) ---
    in_wing_up = is_wing_all & (Nz > 0.35) & (absX > 10.5) & (absX < 14.2)
    r_wing_r = np.hypot(absX - 12.26, Y - (-1.33))
    wr_blue = np.where(in_wing_up, smoothstep(1.132, 1.108, r_wing_r), 0.0)
    wr_red = np.where(in_wing_up, smoothstep(0.452, 0.428, r_wing_r), 0.0)

    # --- B. Type C1 Fuselage Roundels (Port & Starboard at Y = -6.20, Z = +0.14) ---
    fuse_stbd = is_fuse & (X > 0.40) & (Nx > 0.45) & (Y > -10.8) & (Y < -2.6)
    fuse_port = is_fuse & (X < -0.40) & (Nx < -0.45) & (Y > -10.8) & (Y < -2.6)
    fuse_flank = fuse_stbd | fuse_port

    r_fuse_r = np.hypot(Y - (-6.20), Z - 0.14)
    fr_yellow = np.where(fuse_flank, smoothstep(0.678, 0.662, r_fuse_r), 0.0)
    fr_blue = np.where(fuse_flank, smoothstep(0.598, 0.582, r_fuse_r), 0.0)
    fr_white = np.where(fuse_flank, smoothstep(0.188, 0.172, r_fuse_r), 0.0)
    fr_red = np.where(fuse_flank, smoothstep(0.128, 0.112, r_fuse_r), 0.0)

    # --- C. Type C Twin D-Fin Flashes (Outer faces ONLY, red forward!) ---
    fin_outer = is_fin_all & ((X * Nx) > 0.35)
    ff_v = smoothstep(1.872, 1.888, Z) * smoothstep(2.628, 2.612, Z)
    ff_red = np.where(fin_outer, smoothstep(-10.728, -10.712, Y) * smoothstep(-10.412, -10.428, Y) * ff_v, 0.0)
    ff_white = np.where(fin_outer, smoothstep(-10.838, -10.822, Y) * smoothstep(-10.712, -10.728, Y) * ff_v, 0.0)
    ff_blue = np.where(fin_outer, smoothstep(-11.138, -11.122, Y) * smoothstep(-10.822, -10.838, Y) * ff_v, 0.0)

    # --- D. Dull Red Squadron Codes 'NP' / 'F' & Serial 'LV907' (Non-Mirrored Both Sides!) ---
    # Starboard (+X, Nx > 0): viewed from +X -> left is -Y (tail), right is +Y (nose) -> mirror_u=False
    #   'NP' centered at -4.68 -> 'N' at -4.97, 'P' at -4.39; 'F' at -7.77; 'LV907' ascending in Y
    # Port (-X, Nx < 0): viewed from -X -> left is +Y (nose), right is -Y (tail) -> mirror_u=True
    #   'NP' centered at -4.68 -> 'N' at -4.39, 'P' at -4.97; 'F' at -7.77; 'LV907' descending in Y
    code_u_range = (-10.4, -3.4)
    code_v_range = (-0.65, 0.95)

    np_stbd = rasterize_raf_string(
        "NP", [-4.97, -4.39], 0.14, 0.88, 0.48, 0.132,
        code_u_range, code_v_range, ppm=220, mirror_u=False,
    )
    np_port = rasterize_raf_string(
        "NP", [-4.39, -4.97], 0.14, 0.88, 0.48, 0.132,
        code_u_range, code_v_range, ppm=220, mirror_u=True,
    )
    f_stbd = rasterize_raf_string(
        "F", [-7.77], 0.14, 0.84, 0.46, 0.128,
        code_u_range, code_v_range, ppm=220, mirror_u=False,
    )
    f_port = rasterize_raf_string(
        "F", [-7.77], 0.14, 0.84, 0.46, 0.128,
        code_u_range, code_v_range, ppm=220, mirror_u=True,
    )
    ser_ys_stbd = [-9.67, -9.51, -9.35, -9.19, -9.03]
    ser_ys_port = list(reversed(ser_ys_stbd))
    ser_stbd = rasterize_raf_string(
        "LV907", ser_ys_stbd, 0.20, 0.24, 0.132, 0.032,
        code_u_range, code_v_range, ppm=240, mirror_u=False,
    )
    ser_port = rasterize_raf_string(
        "LV907", ser_ys_port, 0.20, 0.24, 0.132, 0.032,
        code_u_range, code_v_range, ppm=240, mirror_u=True,
    )

    m_code_stbd = np.where(
        fuse_stbd,
        np.maximum.reduce([
            sample_2d(np_stbd, Y, Z, code_u_range, code_v_range),
            sample_2d(f_stbd, Y, Z, code_u_range, code_v_range),
            sample_2d(ser_stbd, Y, Z, code_u_range, code_v_range),
        ]),
        0.0,
    )
    m_code_port = np.where(
        fuse_port,
        np.maximum.reduce([
            sample_2d(np_port, Y, Z, code_u_range, code_v_range),
            sample_2d(f_port, Y, Z, code_u_range, code_v_range),
            sample_2d(ser_port, Y, Z, code_u_range, code_v_range),
        ]),
        0.0,
    )
    codes_red = np.maximum(m_code_stbd, m_code_port)
    del np_stbd, np_port, f_stbd, f_port, ser_stbd, ser_port, m_code_stbd, m_code_port

    # --- E. Upper Wing Non-Skid Walkways, Red Warning Borders & Fuel Cap Stencils ---
    not_nac = (np.abs(absX - ENGINE_X[0]) > 0.84) & (np.abs(absX - ENGINE_X[1]) > 0.84)
    wing_walk_m = np.where(
        is_wing & (Nz > 0.45) & (absX > 0.94) & (absX < 6.82) & not_nac & (c_frac > 0.48) & (c_frac < 0.63),
        smoothstep(0.94, 0.98, absX) * smoothstep(6.82, 6.77, absX)
        * smoothstep(0.48, 0.50, c_frac) * smoothstep(0.63, 0.61, c_frac),
        0.0,
    )
    walk_red_line = np.where(
        is_wing_all & (Nz > 0.45) & (absX > 0.92) & (absX < 9.50) & (
            (np.abs(c_frac - 0.80) < 0.0075)
            | ((np.abs(c_frac - 0.468) < 0.0060) & (absX < 6.86) & not_nac)
            | ((np.abs(c_frac - 0.642) < 0.0060) & (absX < 6.86) & not_nac)
        ),
        0.84,
        0.0,
    )
    # Yellow fuel-filler cap rings along upper wing main tank bays
    cap_d = np.full((H, W), 1.0, dtype=np.float32)
    for fx, cf_cap in ((2.05, 0.30), (5.35, 0.30), (6.20, 0.30)):
        le_c, te_c = wing_le_te_halifax(np.array(fx, dtype=np.float32))
        y_cap = float(le_c - cf_cap * (le_c - te_c))
        cap_d = np.minimum(cap_d, np.hypot(absX - fx, Y - y_cap))
    fuel_ring = np.where(
        is_wing & (Nz > 0.45) & (cap_d < 0.085),
        smoothstep(0.085, 0.072, cap_d) * smoothstep(0.048, 0.058, cap_d),
        0.0,
    )

    # Composite markings onto albedo (layer order: outer ring -> inner ring -> red codes)
    mark_grain = 0.94 + 0.10 * (n_mid[:, :, None] - 0.5) + 0.04 * (n_fine[:, :, None] - 0.5)
    albedo = albedo * (1.0 - fr_yellow[:, :, None]) + (COL_RAF_YELLOW[None, None, :] * mark_grain) * fr_yellow[:, :, None]
    blue_all = np.maximum.reduce([wr_blue, fr_blue, ff_blue])
    white_all = np.maximum(fr_white, ff_white)
    red_all = np.maximum.reduce([wr_red, fr_red, ff_red, codes_red])

    albedo = albedo * (1.0 - blue_all[:, :, None]) + (COL_RAF_BLUE[None, None, :] * mark_grain) * blue_all[:, :, None]
    albedo = albedo * (1.0 - white_all[:, :, None]) + (COL_RAF_WHITE[None, None, :] * mark_grain) * white_all[:, :, None]
    albedo = albedo * (1.0 - red_all[:, :, None]) + (COL_RAF_RED[None, None, :] * mark_grain) * red_all[:, :, None]
    # Subtle textured walkway darkening (blends organically with RAF camo rather than black boxes!)
    walk_col = albedo * 0.62 + COL_WALKWAY[None, None, :] * (0.34 + 0.14 * n_fine[:, :, None])
    albedo = albedo * (1.0 - wing_walk_m[:, :, None]) + walk_col * wing_walk_m[:, :, None]
    albedo = albedo * (1.0 - walk_red_line[:, :, None]) + COL_STENCIL_RED[None, None, :] * walk_red_line[:, :, None]
    albedo = albedo * (1.0 - fuel_ring[:, :, None]) + COL_STENCIL_YELLOW[None, None, :] * fuel_ring[:, :, None]

    marking_mask = np.clip(fr_yellow + blue_all + white_all + red_all + walk_red_line + fuel_ring, 0.0, 1.0)
    del fr_yellow, wr_blue, wr_red, fr_blue, fr_white, fr_red, ff_red, ff_white, ff_blue, codes_red

    # =========================================================================
    # 4. 4K PHYSICAL RELIEF: FLUSH PANEL SEAMS, RAISED RIVETS, FABRIC RIBS, DZUS
    # =========================================================================
    print("[halifax-skin] Synthesizing 4K recessed panel seams, raised rivets, fabric ribs & Dzus...")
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
        ew = 0.42 if fy > 3.2 else 0.20
        add_groove(np.abs(Y - float(fy)), is_fuse, 0.0038, 0.46, 0.30, edge_wear=ew)
    for fz in fuse_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fuse & (Y > -12.3) & (Y < 7.2), 0.0034, 0.38, 0.24, edge_wear=0.22)

    # Bomb-bay doors along fuselage belly (Y in [-3.60, +3.55], i.e. s in [4.65, 11.80])
    in_bomb_bay = is_fuse & (Y >= -3.65) & (Y <= 3.55) & (Nz < -0.35) & (absX < 0.80)
    add_groove(absX, in_bomb_bay, 0.0070, 0.68, 0.46, edge_wear=0.45)
    add_groove(np.abs(absX - 0.64), in_bomb_bay, 0.0055, 0.56, 0.38, edge_wear=0.32)
    for by in (-3.60, -1.80, 0.0, 1.80, 3.50):
        add_groove(np.abs(Y - by), in_bomb_bay, 0.0045, 0.48, 0.32, edge_wear=0.28)

    # Starboard aft crew entry door & forward fuselage service hatches
    for hy0, hy1, hz0, hz1, side_cond in (
        (-9.95, -9.15, -0.72, 0.42, (X > 0.45) & (Nx > 0.50)),    # Starboard crew entry door
        (4.80, 5.45, -1.10, -0.55, np.abs(Nx) > 0.55),             # Forward service hatch
        (2.15, 2.85, -1.05, -0.45, np.abs(Nx) > 0.55),             # Nose equipment hatch
    ):
        hd = np.minimum(
            np.minimum(np.abs(Y - hy0), np.abs(Y - hy1)) + np.where((Z >= hz0) & (Z <= hz1), 0.0, 1.0),
            np.minimum(np.abs(Z - hz0), np.abs(Z - hz1)) + np.where((Y >= hy0) & (Y <= hy1), 0.0, 1.0),
        )
        add_groove(hd, is_fuse & side_cond, 0.0040, 0.56, 0.38, edge_wear=0.55)

    # Extended-tip Halifax wing spars (22%, 52%, 74% chord) & chordwise skin joints
    for cf_s, dep in ((0.22, 0.50), (0.52, 0.40), (0.74, 0.52)):
        add_groove(np.abs(c_frac - cf_s) * chord, is_wing_all & (absX > 0.84) & (absX < 15.2), 0.0040, dep, 0.32, edge_wear=0.30)
    for wx in wing_x_stops:
        add_groove(np.abs(absX - float(wx)), is_wing_all & (c_frac > 0.04) & (c_frac < 0.96), 0.0036, 0.40, 0.26, edge_wear=0.24)

    # Under-wing fuel-tank & wing bomb-cell access hatches
    for ax0, ax1 in ((1.35, 2.75), (4.80, 6.20), (8.60, 9.45)):
        wd = np.minimum(
            np.minimum(np.abs(absX - ax0), np.abs(absX - ax1)) + np.where((c_frac >= 0.26) & (c_frac <= 0.48), 0.0, 1.0),
            np.minimum(np.abs(c_frac - 0.26) * chord, np.abs(c_frac - 0.48) * chord)
            + np.where((absX >= ax0) & (absX <= ax1), 0.0, 1.0),
        )
        add_groove(wd, is_wing & (Nz < -0.45), 0.0038, 0.48, 0.34, edge_wear=0.42)

    # 4 Bristol Hercules XVI cowling seams & quick-release Dzus fasteners
    for ny_st in nac_y_stops:
        ew = 0.72 if ny_st < 1.80 else 0.24
        add_groove(np.abs(nac_dy - float(ny_st)), is_nacelle, 0.0038, 0.52, 0.36, edge_wear=ew)
    for n_ang in (-2.1, -1.05, 0.0, 1.05, 2.1):
        ang_d = np.abs(((nac_ang - n_ang + math.pi) % math.tau) - math.pi) * 0.72
        add_groove(ang_d, is_nacelle & (nac_dy > 0.65) & (nac_dy < 4.50), 0.0035, 0.38, 0.26, edge_wear=0.32)

    # Quick-release Dzus fasteners around Hercules cowling access rings
    dzus_ang_mod = np.abs(((nac_ang * 0.72 + 0.065) % 0.13) - 0.065)
    dzus_d = np.minimum(
        np.hypot(np.abs(nac_dy - 0.80), dzus_ang_mod),
        np.hypot(np.abs(nac_dy - 1.48), dzus_ang_mod),
    )
    dzus_ring = np.where(is_nacelle & (nac_dy < 1.75), np.exp(-((dzus_d - 0.009) / 0.0030) ** 2), 0.0)
    dzus_ctr = np.where(is_nacelle & (nac_dy < 1.75), 1.0 - smoothstep(0.0055, 0.0095, dzus_d), 0.0)
    height[:] -= dzus_ring * 0.42
    height[:] += dzus_ctr * 0.14
    cavity[:] *= 1.0 - dzus_ring * 0.32

    # Tailplane & twin D-shaped fin panel seams + rudder trim tab outline
    for tx in (1.0, 2.0, 3.0, 4.0):
        add_groove(np.abs(absX - tx), is_tailplane | is_elevator, 0.0034, 0.36, 0.24)
    add_groove(np.abs(Y - (-10.65)), is_tailplane, 0.0034, 0.38, 0.24)
    for fz in fin_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fin_all, 0.0034, 0.38, 0.24)
    add_groove(np.abs(Y - (-10.75)), is_fin, 0.0034, 0.40, 0.26)
    # Rudder trim tab groove
    rt_d = np.minimum(
        np.minimum(np.abs(Z - 0.35), np.abs(Z - 1.75)) + np.where(Y < -11.90, 0.0, 1.0),
        np.abs(Y - (-11.90)) + np.where((Z >= 0.35) & (Z <= 1.75), 0.0, 1.0),
    )
    add_groove(rt_d, is_rudder, 0.0035, 0.45, 0.32)

    # Authentic doped-linen fabric rib-stitching scallops on ailerons, elevators & rudders!
    rib_wing = np.cos(absX * 26.0) * 0.080
    rib_tail = np.cos(absX * 28.0) * 0.075
    rib_rudd = np.cos(Z * 28.0) * 0.075
    height[:] += np.where(is_aileron, rib_wing, 0.0)
    height[:] += np.where(is_elevator, rib_tail, 0.0)
    height[:] += np.where(is_rudder, rib_rudd, 0.0)

    # Raised/flush rivet rows bordering fuselage stringers, wing spars & nacelle rings
    riv_y = np.abs(((Y + 0.042) % 0.084) - 0.042)
    riv_x = np.abs(((absX + 0.045) % 0.090) - 0.045)

    riv_fuse_d = np.full((H, W), 1.0, dtype=np.float32)
    for rz in fuse_z_stops:
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Z - float(rz)) - 0.022, riv_y))
    riv_fuse = np.where(is_fuse, 1.0 - smoothstep(0.0042, 0.0078, riv_fuse_d), 0.0)

    riv_wing_d = np.minimum(
        np.hypot(np.abs((c_frac - 0.22) * chord) - 0.024, riv_x),
        np.hypot(np.abs((c_frac - 0.74) * chord) - 0.024, riv_x),
    )
    riv_wing = np.where(is_wing, 1.0 - smoothstep(0.0042, 0.0078, riv_wing_d), 0.0)

    riv_nac_d = np.minimum(
        np.hypot(np.abs(nac_dy - 1.48) - 0.022, np.abs(((nac_ang * 0.72 + 0.035) % 0.070) - 0.035)),
        np.hypot(np.abs(nac_dy - 2.25) - 0.022, np.abs(((nac_ang * 0.72 + 0.035) % 0.070) - 0.035)),
    )
    riv_nac = np.where(is_nacelle, 1.0 - smoothstep(0.0042, 0.0078, riv_nac_d), 0.0)

    riv_all = np.maximum.reduce([riv_fuse, riv_wing, riv_nac])
    # Halifax bombers used raised mushroom-head rivets on aft fuselage & flush/dimpled rivets forward!
    riv_sign = np.where(is_fuse & (Y < -2.5), +0.16, -0.15).astype(np.float32)
    height[:] += riv_all * riv_sign
    cavity[:] *= 1.0 - riv_all * 0.09

    # Subtle stressed-skin oil-canning across large bomber skin bays
    oil_can = (
        np.sin(Y * 5.2 + n_broad * 3.0) * np.sin((absX + Z) * 6.0 + n_mid * 2.4) * 0.044
        + (n_mid - 0.5) * 0.032
        + (n_micro - 0.5) * 0.014
    )
    height[:] += np.where(is_fabric, oil_can * 0.30, oil_can)

    # Tangent-space normal map (OpenGL +Y)
    h_img = Image.fromarray(np.uint8(np.clip((height * 0.28 + 0.5) * 255.0, 0, 255)))
    h_smooth = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.65)), dtype=np.float32) / 255.0
    dy, dx = np.gradient(h_smooth)
    strength = 3.15
    nx = -dx * strength
    ny = +dy * strength
    nz = np.ones_like(nx)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    normal_rgb = np.stack([nx * inv_len, ny * inv_len, nz * inv_len], axis=-1)
    normal_u8 = np.uint8(np.clip((normal_rgb * 0.5 + 0.5) * 255.0, 0, 255))
    del h_img, h_smooth, dx, dy, nx, ny, nz, inv_len, normal_rgb, height

    # =========================================================================
    # 5. PHYSICALLY BASED RAF NIGHT ORM + 4x BRISTOL HERCULES EXHAUST & OIL
    # =========================================================================
    print("[halifax-skin] Computing RAF Night PBR ORM & 4x Bristol Hercules XVI exhaust/oil weathering...")

    # Authentic RAF Bomber Command paint roughness:
    # - Upper Dark Green / Dark Earth: weathered matte-satin bomber lacquer (0.62..0.78)
    # - Special Night RDM 2A: dead-matte soot-absorbing finish (0.78..0.89), subtle panel sheen variation!
    # - Doped fabric control surfaces: matte-doped linen (0.72..0.80)
    up_rough = (
        0.66
        + 0.055 * (panel_hash2 - 0.5)
        + 0.055 * (n_broad - 0.5)
        + 0.035 * (n_mid - 0.5)
        + 0.025 * (n_stream - 0.5)
    ).astype(np.float32)
    night_rough = (
        0.82
        + 0.050 * (panel_hash2 - 0.5)
        + 0.045 * (n_broad - 0.5)
        + 0.030 * (n_mid - 0.5)
    ).astype(np.float32)

    roughness = night_rough * (1.0 - camo_w) + up_rough * camo_w
    roughness = np.where(is_fabric, np.maximum(roughness, 0.72 + 0.05 * n_mid), roughness)
    roughness = roughness * (1.0 - wing_walk_m) + (0.90 + 0.05 * n_fine) * wing_walk_m
    roughness = roughness * (1.0 - marking_mask) + (0.70 + 0.05 * (n_broad - 0.5)) * marking_mask
    metallic = (0.045 * camo_w + 0.025 * (1.0 - camo_w)) * (1.0 - marking_mask) + 0.02 * marking_mask

    # --- A. 4x Bristol Hercules XVI Flame-Damper Exhaust Soot Plumes ---
    # Twin shrouded exhaust exits on outboard & inboard flanks of each nacelle (dx = +/-0.62 m)
    # streaming heavily aft across both nacelle sides and upper/lower wing trailing skins!
    soot_core = np.zeros((H, W), dtype=np.float32)
    soot_halo = np.zeros((H, W), dtype=np.float32)
    soot_lead = np.zeros((H, W), dtype=np.float32)

    for ex_x, ex_y, ex_z in zip(ENGINE_X, ENGINE_Y, ENGINE_Z):
        # Exhaust shrouds exit around cowl+1.35..1.85 -> Y = ex_y - 1.95
        y_exit = ex_y - 1.75
        d_aft = np.clip(y_exit - Y, 0.0, 5.8)
        for flank_dx in (-0.64, +0.64):
            dx_e = absX - (ex_x + flank_dx)
            sig_x = 0.28 + 0.22 * (d_aft / 4.4)
            trail = smoothstep(0.0, 0.25, d_aft) * (1.0 - smoothstep(2.20, 5.65, d_aft))
            turb = 0.78 + 0.38 * n_stream + 0.18 * (n_fine - 0.5)

            # Upper & side wing/nacelle exhaust plume (clearly visible over Dark Green / Dark Earth!)
            plume_up = (is_nacelle | is_wing_all) & (Y < y_exit + 0.25) & (Y > y_exit - 5.90)
            sc = np.where(plume_up, np.exp(-((dx_e / sig_x) ** 2)) * trail * turb * 0.68, 0.0)
            sh = np.where(plume_up, np.exp(-((dx_e / (sig_x * 1.85)) ** 2)) * trail * (0.68 + 0.32 * n_broad) * 0.44, 0.0)
            sl = np.where(
                plume_up,
                np.exp(-((dx_e / (sig_x * 0.50)) ** 2))
                * smoothstep(0.0, 0.22, d_aft) * (1.0 - smoothstep(1.15, 3.00, d_aft)) * 0.30,
                0.0,
            )
            np.maximum(soot_core, sc, out=soot_core)
            np.maximum(soot_halo, sh, out=soot_halo)
            np.maximum(soot_lead, sl, out=soot_lead)

    soot_core = np.clip(soot_core, 0.0, 0.74)
    albedo = albedo * (1.0 - soot_halo[:, :, None]) + COL_SOOT_BROWN[None, None, :] * soot_halo[:, :, None]
    albedo = albedo * (1.0 - soot_core[:, :, None]) + COL_SOOT_DARK[None, None, :] * soot_core[:, :, None]
    albedo = albedo * (1.0 - soot_lead[:, :, None]) + COL_SOOT_LEAD[None, None, :] * soot_lead[:, :, None]

    roughness = np.maximum(roughness, 0.80 + 0.14 * soot_core)
    metallic *= 1.0 - 0.80 * soot_core

    # --- B. Bristol Hercules Radial Oil Seepage Streaks (Nacelle Bellies & Bomb-Bay Belly) ---
    oil_streaks = smoothstep(0.52, 0.78, 0.60 * n_stream + 0.40 * n_stream_fine)
    oil_nac = np.where(is_nacelle & (Nz < -0.20) & (nac_dy > 0.65), oil_streaks * 0.52, 0.0)
    oil_belly = np.where(is_fuse & (Nz < -0.55) & (Y > -5.5) & (Y < 3.6), oil_streaks * 0.30, 0.0)
    oil_w = np.maximum(oil_nac, oil_belly)
    albedo = albedo * (1.0 - oil_w[:, :, None]) + COL_OIL[None, None, :] * oil_w[:, :, None]
    # Wet oil sheen catches specular highlights cleanly against matte RDM 2A Night!
    roughness = roughness * (1.0 - oil_w) + 0.28 * oil_w

    # --- C. Crew Wing-Walk Boot Scuffing & Subtle Alclad Paint Micro-Chipping ---
    walk_scuff = np.where(
        wing_walk_m > 0.25,
        np.clip((0.40 + 0.60 * n_mid) * 0.28, 0.0, 0.34),
        0.0,
    )
    albedo = albedo * (1.0 - walk_scuff[:, :, None]) + COL_DIRT[None, None, :] * walk_scuff[:, :, None]
    roughness = np.clip(roughness + 0.08 * walk_scuff, 0.22, 0.96)

    chip_grain = 0.38 * n_fine + 0.62 * n_micro
    chip_cluster = smoothstep(0.50, 0.80, 0.65 * n_mid + 0.35 * n_broad)
    paint_chips = np.where(
        (wear_edge_prox > 0.12) | (is_wing_all & (c_frac < 0.035) & (Nz > -0.10)) | (wing_walk_m > 0.30),
        smoothstep(0.68, 0.80, chip_grain + 0.05 * wear_edge_prox) * chip_cluster * 0.48,
        0.0,
    )
    albedo = albedo * (1.0 - paint_chips[:, :, None]) + COL_ALCLAD_CHIP[None, None, :] * paint_chips[:, :, None]
    metallic = np.clip(metallic + 0.78 * paint_chips, 0.0, 0.86)
    roughness = roughness * (1.0 - paint_chips) + 0.30 * paint_chips

    # --- D. Panel-Line Cavity & Cycles AO Darkening ---
    cav_img = Image.fromarray(np.uint8(np.clip(cavity * 255.0, 0, 255)))
    cavity_s = np.asarray(cav_img.filter(ImageFilter.GaussianBlur(0.60)), dtype=np.float32) / 255.0
    del cav_img, cavity

    combined_ao = np.clip(ao_4k * cavity_s, 0.0, 1.0)
    albedo *= (0.76 + 0.24 * cavity_s)[:, :, None]
    albedo *= (0.85 + 0.15 * ao_4k)[:, :, None]
    roughness = np.clip(roughness + (1.0 - cavity_s) * 0.16, 0.22, 0.96)

    # =========================================================================
    # 6. SAVE 4K ALBEDO, 4K NORMAL, 2K ORM & 2K AO
    # =========================================================================
    print("[halifax-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "halifax_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "halifax_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "halifax_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "halifax_camo_ao.png", optimize=True)

    upper_wing = is_wing & (Nz > 0.5) & valid
    night_fuse = is_fuse & (camo_w < 0.1) & valid
    print(
        f"  [stats] upper-wing rough: {roughness[upper_wing].mean():.3f} "
        f"(metallic {metallic[upper_wing].mean():.3f}), "
        f"night-fuse rough: {roughness[night_fuse].mean():.3f}, "
        f"soot max: {soot_core.max():.2f}"
    )
    for fn in ("halifax_paint_albedo.png", "halifax_camo_normal.png", "halifax_camo_orm.png", "halifax_camo_ao.png"):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_halifax_b3_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
