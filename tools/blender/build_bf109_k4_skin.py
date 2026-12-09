"""4K photoreal PBR surface & paint synthesizer for the Messerschmitt Bf 109 K-4 ("Kurfürst").

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`bf109k4_camo_ao.png`) baked by `build_bf109_k4.py` and writes:

    <texture_dir>/bf109k4_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/bf109k4_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/bf109k4_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/bf109k4_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity:
    Messerschmitt Bf 109 K-4, W.Nr. 330204 "Green 1" (III. Gruppe wavy bar),
    III./JG 27 late-1944 / 1945 Defence of the Reich (Reichsverteidigung)
    tactical finish (strictly zero swastikas per repo rule; generic tactical
    markings).
    RLM 81 Braunviolett / RLM 82 Hellgrün upper-surface angular splinter over
    RLM 76 Lichtblau flanks & undersides with multi-density soft fuselage & tall
    wooden fin/rudder mottle, RLM 25 tactical green Reichsverteidigung fuselage
    band, RLM 70 Schwarzgrün spinner with crisp white spiral, pure-vector
    Balkenkreuze (late-war white-outline upper wing), Green 1 + III. Gruppe wavy
    bar, fin Werknummer 330204, MW 50 / B4 fuel triangles, Nicht betreten wing
    walkways, Dzus cowling latches, flush rivets, fabric tail tapes, DB 605DC
    exhaust soot, MG 131 cordite, oil seepage, and wing-root wear.

Usage:
    python3 tools/blender/build_bf109_k4_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated 1944-1945 Late-War Luftwaffe RLM colours (sRGB 0..1)
# ---------------------------------------------------------------------------

COL_RLM81 = np.array([86, 70, 56], dtype=np.float32) / 255.0         # RLM 81 Braunviolett
COL_RLM82 = np.array([84, 108, 60], dtype=np.float32) / 255.0        # RLM 82 Hellgrün
COL_RLM76 = np.array([156, 170, 174], dtype=np.float32) / 255.0      # RLM 76 Lichtblau (late-war pale blue-grey)
COL_RLM75 = np.array([102, 106, 112], dtype=np.float32) / 255.0      # RLM 75 Grauviolett (canopy/mottle accent)
COL_RLM70 = np.array([24, 30, 26], dtype=np.float32) / 255.0         # RLM 70 Schwarzgrün (spinner)
COL_RLM66 = np.array([54, 58, 60], dtype=np.float32) / 255.0         # RLM 66 Schwarzgrau (frames)
COL_RLM02 = np.array([104, 106, 86], dtype=np.float32) / 255.0       # RLM 02 Grau (primer / wheel wells)
COL_RLM04 = np.array([204, 158, 34], dtype=np.float32) / 255.0       # RLM 04 Gelb (stencils)
COL_RLM25 = np.array([52, 132, 58], dtype=np.float32) / 255.0        # RLM 25 Grün (JG 27 RV band & "Green 1")
COL_LW_WHITE = np.array([206, 204, 196], dtype=np.float32) / 255.0   # Aged matte off-white insignia
COL_LW_BLACK = np.array([22, 23, 24], dtype=np.float32) / 255.0      # Matte Luftwaffe black
COL_LW_RED = np.array([144, 42, 36], dtype=np.float32) / 255.0       # Stencil red
COL_ALUMINIUM = np.array([162, 168, 172], dtype=np.float32) / 255.0  # Bare Alclad sheet metal
COL_CHALK = np.array([154, 152, 146], dtype=np.float32) / 255.0      # Sun-chalked matte veil
COL_SOOT_DARK = np.array([18, 17, 16], dtype=np.float32) / 255.0     # Charcoal DB 605DC / MG 131 soot
COL_SOOT_BROWN = np.array([52, 40, 30], dtype=np.float32) / 255.0    # Warm burnt exhaust halo
COL_OIL = np.array([22, 18, 14], dtype=np.float32) / 255.0           # DB 605 crankcase oil grime
COL_DIRT = np.array([82, 74, 58], dtype=np.float32) / 255.0          # Airfield dust / mud
COL_WHEEL_WELL = np.array([62, 66, 54], dtype=np.float32) / 255.0    # Shaded RLM 02 wheel bay rim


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
    """Draw a sharp-cornered 1945 Luftwaffe tactical character inside [x0, x0+w] x [y0, y0+h]."""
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
        rect(x0 + w * 0.12, y1 - s, x1 - w * 0.12, y1)
    elif ch == "2":
        c = s * 0.6
        poly([
            (x0, y0 + c), (x0 + c, y0), (x1 - c, y0), (x1, y0 + c),
            (x1, ym - c * 0.2), (x0 + s, y1 - s), (x1, y1 - s), (x1, y1),
            (x0, y1), (x0, y1 - s * 0.8), (x1 - s, ym - c * 0.4),
            (x1 - s, y0 + s), (x0 + s, y0 + s), (x0 + s, y0 + h * 0.25), (x0, y0 + h * 0.25),
        ])
    elif ch == "3":
        c = s * 0.6
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.4), (x1 - c * 0.5, ym),
            (x1, ym + c * 0.4), (x1, y1 - c), (x1 - c, y1), (x0, y1),
            (x0, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.45),
            (x0 + w * 0.28, ym + s * 0.45), (x0 + w * 0.28, ym - s * 0.45),
            (x1 - s, ym - s * 0.45), (x1 - s, y0 + s), (x0, y0 + s),
        ])
    elif ch == "4":
        poly([
            (x1 - s * 1.15, y0), (x1 - s * 0.15, y0), (x1 - s * 0.15, y1),
            (x1 - s * 1.15, y1), (x1 - s * 1.15, y0 + h * 0.68),
            (x0, y0 + h * 0.68), (x0, y0 + h * 0.68 - s), (x1 - s * 1.15, y0),
        ])
        poly([(x0, y0 + h * 0.68 - s), (x0 + s * 1.05, y0 + h * 0.68 - s),
              (x1 - s * 0.45, y0), (x1 - s * 1.15, y0)])
        rect(x0, y0 + h * 0.68 - s, x1, y0 + h * 0.68)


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
# Soft-edged 2D projection maps (RLM 81/82 splinter + fuselage mottle)
# ---------------------------------------------------------------------------


def build_splinter_plan_mask(u_range=(-5.2, 5.2), v_range=(-5.6, 3.8), ppm=180) -> np.ndarray:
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

    # Late-war MTT-Regensburg Bf 109 K-4 asymmetric RLM 81 / 82 upper splinter
    # Starboard wing panels (RLM 81 Braunviolett bands)
    poly_m([(0.38, 1.65), (2.15, 1.52), (1.55, -0.58), (0.38, -0.72)])
    poly_m([(3.05, 1.42), (5.10, 1.25), (5.10, 0.12), (2.65, -0.18)])
    # Port wing panels
    poly_m([(-0.38, 1.65), (-1.75, 1.52), (-2.35, -0.58), (-0.38, -0.72)])
    poly_m([(-3.35, 1.40), (-5.10, 1.25), (-5.10, 0.10), (-3.75, -0.02)])
    # Nose upper deck & aft fuselage spine
    poly_m([(-0.46, 3.60), (0.46, 3.60), (0.46, 1.95), (-0.05, 1.72), (-0.46, 2.15)])
    poly_m([(-0.46, 1.10), (0.46, 1.10), (0.46, 0.32), (-0.46, 0.32)])
    poly_m([(-0.42, -0.72), (0.42, -0.72), (0.36, -2.45), (-0.36, -2.45)])
    poly_m([(-0.28, -3.45), (0.28, -3.45), (0.22, -4.90), (-0.22, -4.90)])
    # Tailplane port/starboard angular splinter
    poly_m([(-0.02, -3.85), (-1.60, -4.02), (-1.60, -5.05), (-0.50, -5.05)])
    poly_m([(0.45, -3.90), (1.60, -4.12), (1.60, -5.05), (0.72, -5.05)])

    img = img.filter(ImageFilter.GaussianBlur(7.5))
    return np.asarray(img, dtype=np.float32) / 255.0


def build_side_camo_masks(side_sign: int, u_range=(-5.6, 3.8), v_range=(-1.0, 2.0), ppm=160) -> tuple[np.ndarray, np.ndarray]:
    """Soft-edged side-view RLM 82 upper demarcation & RLM 81 saddle patches."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))

    img82 = Image.new("L", (W, H), 0)
    d82 = ImageDraw.Draw(img82)

    def poly82(pts):
        d82.polygon([((y - u0) * ppm, (v1 - z) * ppm) for y, z in pts], fill=255)

    # Late-1944 K-4 wavy upper-spine demarcation over RLM 76 flanks
    if side_sign > 0:
        poly82([
            (3.25, 0.14), (2.55, 0.20), (1.85, 0.18), (1.20, 0.26), (0.65, 0.32),
            (-0.60, 0.32), (-1.35, 0.26), (-2.15, 0.20), (-3.05, 0.22), (-3.85, 0.28),
            (-4.65, 0.40), (-5.50, 0.54), (-5.50, 1.95), (3.25, 1.95),
        ])
    else:
        poly82([
            (3.25, 0.16), (2.45, 0.16), (1.75, 0.24), (1.15, 0.28), (0.65, 0.32),
            (-0.60, 0.32), (-1.45, 0.24), (-2.30, 0.22), (-3.20, 0.24), (-3.95, 0.32),
            (-4.70, 0.42), (-5.50, 0.54), (-5.50, 1.95), (3.25, 1.95),
        ])
    img82 = img82.filter(ImageFilter.GaussianBlur(13.5))

    img81 = Image.new("L", (W, H), 0)
    d81 = ImageDraw.Draw(img81)

    def poly81(pts):
        d81.polygon([((y - u0) * ppm, (v1 - z) * ppm) for y, z in pts], fill=255)

    poly81([(3.25, 0.12), (2.05, 0.12), (1.72, 1.50), (3.25, 1.50)])
    poly81([(-0.78, 0.18), (-2.40, 0.18), (-2.55, 1.50), (-0.92, 1.50)])
    poly81([(-3.55, 0.22), (-4.70, 0.34), (-4.85, 1.90), (-3.65, 1.90)])
    img81 = img81.filter(ImageFilter.GaussianBlur(11.0))

    return (
        np.asarray(img82, dtype=np.float32) / 255.0,
        np.asarray(img81, dtype=np.float32) / 255.0,
    )


def sample_2d(tex: np.ndarray, u: np.ndarray, v: np.ndarray, u_range: tuple[float, float], v_range: tuple[float, float]) -> np.ndarray:
    """Fast vectorized bilinear sample of a 2D float image (H, W)."""
    th, tw = tex.shape
    u0, u1 = u_range
    v0, v1 = v_range
    fx = np.clip((u - u0) / (u1 - u0), 0.0, 0.999999) * (tw - 1)
    fy = np.clip((v1 - v) / (v1 - v0), 0.0, 0.999999) * (th - 1)
    x0 = np.floor(fx).astype(np.int32)
    y0 = np.floor(fy).astype(np.int32)
    x1 = np.minimum(x0 + 1, tw - 1)
    y1 = np.minimum(y0 + 1, th - 1)
    tx = fx - x0
    ty = fy - y0
    c00 = tex[y0, x0]
    c10 = tex[y0, x1]
    c01 = tex[y1, x0]
    c11 = tex[y1, x1]
    return (c00 * (1.0 - tx) + c10 * tx) * (1.0 - ty) + (c01 * (1.0 - tx) + c11 * tx) * ty


def wing_le_te(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Approximate Bf 109 K-4 wing leading-edge and trailing-edge Y vs |X|."""
    t = np.clip((abs_x - 0.45) / (4.80 - 0.45), 0.0, 1.0)
    le_y = 1.54 - 0.28 * t
    te_y = -0.56 + 0.80 * (t ** 0.72)
    return le_y, te_y


# ---------------------------------------------------------------------------
# Main 4K synthesizer
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, texture_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("[bf109-k4-skin] Loading 4K geometry buffers...")
    pos_raw = np.load(cache / "pos.npy")
    nrm_raw = np.load(cache / "nrm.npy")
    tag_raw = np.load(cache / "tag.npy")

    H, W, _ = pos_raw.shape
    pos = pos_raw - 10.0
    nrm = nrm_raw * 2.0 - 1.0
    nlen = np.maximum(1e-6, np.linalg.norm(nrm, axis=-1, keepdims=True))
    nrm /= nlen

    X = pos[:, :, 0]
    Y = pos[:, :, 1]
    Z = pos[:, :, 2]
    absX = np.abs(X)
    Nx = nrm[:, :, 0]
    Nz = nrm[:, :, 2]
    tag = np.rint(tag_raw[:, :, 0] * 10.0).astype(np.uint8)
    # Tags: 0=fuselage/cowl/fairings/scoop/oilcooler, 1=wing/bulges/radiators,
    #       2=fabric_tail (rudder/elevators), 3=spinner, 4=canopy_frame,
    #       5=flap/aileron, 6=gear_door, 7=fin, 8=tailplane
    del pos, pos_raw, nrm, nrm_raw, tag_raw, nlen

    raw_ao_path = cache / "ao_raw.png"
    ao_path = out / "bf109k4_camo_ao.png"
    src_ao = raw_ao_path if raw_ao_path.exists() else ao_path
    if src_ao.exists():
        ao_2k = np.asarray(Image.open(src_ao).convert("L"), dtype=np.float32) / 255.0
        ao_4k = np.asarray(
            Image.fromarray((ao_2k * 255.0).astype(np.uint8)).resize((W, H), Image.Resampling.BILINEAR),
            dtype=np.float32,
        ) / 255.0
    else:
        ao_4k = np.ones((H, W), dtype=np.float32)

    print("[bf109-k4-skin] Generating multi-scale 3D noise & late-war RLM 81/82 mottle fields...")
    n_broad = value_noise_3d(X, Y, Z, 1.40, 4101)
    n_mid = value_noise_3d(X, Y, Z, 5.5, 4202)
    n_fine = value_noise_3d(X, Y, Z, 28.0, 4303)
    n_micro = value_noise_3d(X, Y, Z, 120.0, 4404)
    n_ultra = value_noise_3d(X, Y, Z, 290.0, 4606)
    n_stream = value_noise_3d(X * 6.8, Y * 0.55, Z * 6.8, 2.1, 4707)
    n_stream_fine = value_noise_3d(X * 14.5, Y * 1.15, Z * 14.5, 2.3, 4808)

    # Organic Luftwaffe spraygun mottle fields (dense late-war RLM 81 / 82 flank & fin mottle)
    m_82_a = value_noise_3d(X * 1.1, Y * 2.4, Z * 3.1, 2.0, 5001)
    m_82_b = value_noise_3d(X * 1.3, Y * 3.9, Z * 4.5, 2.8, 5002)
    m_81_a = value_noise_3d(X * 1.2, Y * 2.7, Z * 3.4, 2.1, 5003)
    m_81_b = value_noise_3d(X * 1.4, Y * 4.3, Z * 4.9, 3.1, 5004)
    m_cluster = value_noise_3d(X, Y * 0.70, Z * 1.2, 1.10, 5005)

    # =========================================================================
    # 1. CAMOUFLAGE BASE (RLM 81/82 upper splinter over RLM 76 sides/undersides)
    # =========================================================================
    print("[bf109-k4-skin] Painting RLM 81/82/76 camo, sprayed mottle & III./JG 27 Green 1...")
    plan_u, plan_v = (-5.2, 5.2), (-5.6, 3.8)
    side_u, side_v = (-5.6, 3.8), (-1.0, 2.0)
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

    # Fuselage & tall wooden fin/rudder sprayed mottle on RLM 76 sides
    fuse_mottle_env = np.where(
        is_fuse_or_fin & (np.abs(Nx) > 0.22) & (Y < 2.95),
        smoothstep(-0.34, 0.08, Z) * (1.0 - smoothstep(0.48, 0.78, Z) * 0.20),
        0.0,
    )
    fin_mottle_boost = np.where((tag == 7) | ((tag == 2) & (absX < 0.14)), 0.18, 0.0)
    mottle_field_82 = smoothstep(0.53, 0.69, m_82_a * 0.62 + m_82_b * 0.38 + 0.12 * m_cluster + fin_mottle_boost)
    mottle_field_81 = smoothstep(0.57, 0.73, m_81_a * 0.60 + m_81_b * 0.40 + 0.11 * m_cluster + fin_mottle_boost)

    m82_w = fuse_mottle_env * mottle_field_82 * 0.84
    m81_w = fuse_mottle_env * mottle_field_81 * 0.78
    albedo = albedo * (1.0 - m82_w[:, :, None]) + COL_RLM82 * m82_w[:, :, None]
    albedo = albedo * (1.0 - m81_w[:, :, None]) + COL_RLM81 * m81_w[:, :, None]

    # Upper fuselage & fin RLM 82/81 spine + upper wing/tailplane RLM 82/81 splinter
    upper_fuse_w = np.where(
        is_fuse_or_fin,
        np.clip(np.maximum(side_82, smoothstep(0.14, 0.45, Nz)), 0.0, 1.0),
        0.0,
    )
    # Keep lower cowl / belly clean RLM 76
    upper_fuse_w = np.where(is_fuse_or_fin & (Z < -0.04) & (Nz < 0.15), 0.0, upper_fuse_w)
    # Tall wooden fin & rudder predominantly RLM 76 + heavy mottle with dark spine
    upper_fuse_w = np.where((tag == 7) | ((tag == 2) & (absX < 0.14)), side_82 * 0.50, upper_fuse_w)

    upper_wing_w = np.where(is_wing_or_tail, smoothstep(-0.12, 0.22, Nz), 0.0)
    upper_w = np.where(tag == 6, 0.0, np.maximum(upper_fuse_w, upper_wing_w))

    # Inside upper surfaces, blend RLM 82 Hellgrün base with RLM 81 Braunviolett splinter
    upper_81 = np.where(is_fuse_or_fin & (np.abs(Nx) > 0.45), side_81, p_81_plan)
    upper_col = COL_RLM82 * (1.0 - upper_81[:, :, None]) + COL_RLM81 * upper_81[:, :, None]
    albedo = albedo * (1.0 - upper_w[:, :, None]) + upper_col * upper_w[:, :, None]

    # Gear doors (tag == 6): outer faces RLM 76 Lichtblau (matching wing undersides)
    # Canopy frames (tag == 4): RLM 66 Schwarzgrau / RLM 75 dark framing
    canopy_frame_col = COL_RLM66 * 0.72 + COL_RLM75 * 0.28
    albedo = np.where((tag == 4)[:, :, None], canopy_frame_col, albedo)

    # RLM 70 Schwarzgrün Spinner with iconic white Luftwaffe spiral (tag == 3)
    # Thrust line at Z = +0.06, spinner tip Y = 3.596, backplate Y = 3.026
    is_spinner = (tag == 3)
    sp_theta = np.arctan2(Z - 0.06, X)
    sp_phase = (sp_theta - (3.596 - Y) * 12.5) % math.tau
    sp_dist = np.minimum(sp_phase, math.tau - sp_phase)
    spiral_w = np.where(is_spinner & (Y < 3.555), 1.0 - smoothstep(0.46, 0.54, sp_dist), 0.0)
    spinner_col = COL_RLM70 * (1.0 - spiral_w[:, :, None]) + COL_LW_WHITE * spiral_w[:, :, None]
    albedo = np.where(is_spinner[:, :, None], spinner_col, albedo)

    # Wing chord helpers
    le_y, te_y = wing_le_te(absX)
    chord = np.maximum(0.15, le_y - te_y)
    c_frac = (le_y - Y) / chord
    is_wing_skin = (tag == 1) & (absX > 0.38) & (Y > -0.75) & (Y < 1.60)

    # =========================================================================
    # 2. NATIONAL INSIGNIA (BALKENKREUZ), III./JG 27 RV BAND, GREEN 1,
    #    III. GRUPPE WAVY BAR, W.NR. 330204 & STENCILS (ZERO SWASTIKAS)
    # =========================================================================
    marking_mask = spiral_w.astype(np.float32).copy()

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

    def paint_upper_wing_balkenkreuz(u_c, v_c, size_m, u_coord, v_coord, mask_cond):
        """Late-1944/45 Luftwaffe white-only outline Balkenkreuz on upper wings."""
        arm_len = size_m * 0.50
        outer_w = size_m * 0.145
        inner_w = size_m * 0.088
        t_bar = outer_w - inner_w
        for su in (-1.0, 1.0):
            for sv in (-1.0, 1.0):
                paint_rect(
                    u_c + su * (inner_w + 0.5 * (arm_len - inner_w)),
                    v_c + sv * (inner_w + 0.5 * t_bar),
                    0.5 * (arm_len - inner_w),
                    0.5 * t_bar,
                    u_coord, v_coord, COL_LW_WHITE, mask_cond,
                )
                paint_rect(
                    u_c + su * (inner_w + 0.5 * t_bar),
                    v_c + sv * (inner_w + 0.5 * (arm_len - inner_w)),
                    0.5 * t_bar,
                    0.5 * (arm_len - inner_w),
                    u_coord, v_coord, COL_LW_WHITE, mask_cond,
                )

    # Upper & lower wing Balkenkreuze (|X| = 3.25, Y = +0.76, 0.86 m span)
    upper_wing = (tag == 1) & (Nz > 0.35) & (absX > 2.0) & (Y > -0.1) & (Y < 1.55)
    lower_wing = (tag == 1) & (Nz < -0.35) & (absX > 2.0) & (Y > -0.1) & (Y < 1.55)
    for sx in (-1.0, 1.0):
        paint_upper_wing_balkenkreuz(sx * 3.25, 0.76, 0.86, X, Y, upper_wing)
        paint_balkenkreuz(sx * 3.25, 0.76, 0.88, X, Y, lower_wing)

    # Fuselage wrap-around tactical JG 27 RLM 25 Green Reichsverteidigung band (Y in [-3.72, -3.32])
    rv_band = (tag == 0) & (Y > -3.73) & (Y < -3.31)
    rv_w = np.where(
        rv_band,
        smoothstep(-3.73, -3.715, Y) * (1.0 - smoothstep(-3.325, -3.31, Y)),
        0.0,
    )
    albedo = albedo * (1.0 - rv_w[:, :, None]) + COL_RLM25 * rv_w[:, :, None]
    marking_mask = np.maximum(marking_mask, rv_w)

    # Fuselage Balkenkreuz (Y = -2.22, Z = +0.09, 0.72 m)
    fuse_side = (tag == 0) & (np.abs(Nx) > 0.45) & (Y < -0.72) & (Y > -4.3)
    paint_balkenkreuz(-2.22, 0.09, 0.72, Y, Z, fuse_side)

    # III. Gruppe wavy horizontal bar "~" aft of fuselage cross (Y = -2.94, Z = +0.11, 0.44 m wide)
    wave_z = 0.11 + 0.036 * np.sin((Y + 2.94) * (math.tau / 0.22))
    wave_d = np.maximum(np.abs(Y + 2.94) - 0.22, np.abs(Z - wave_z) - 0.048)
    wave_blk = np.where(fuse_side, 1.0 - smoothstep(-0.004, 0.004, wave_d - 0.012), 0.0)
    wave_grn = np.where(fuse_side, 1.0 - smoothstep(-0.004, 0.004, wave_d), 0.0)
    albedo = albedo * (1.0 - wave_blk[:, :, None]) + COL_LW_WHITE * wave_blk[:, :, None]
    albedo = albedo * (1.0 - wave_grn[:, :, None]) + COL_RLM25 * wave_grn[:, :, None]
    marking_mask = np.maximum(marking_mask, wave_blk)

    # Tactical "Green 1" ahead of cross (Y = -1.32, Z = +0.09, height 0.48 m, crisp white outline)
    n1_out_port = rasterize_lw_string("1", [-1.32], 0.09, 0.48, 0.26, 0.074, side_u, side_v, ppm=240, mirror_u=True, dilate_px=5)
    n1_grn_port = rasterize_lw_string("1", [-1.32], 0.09, 0.48, 0.26, 0.074, side_u, side_v, ppm=240, mirror_u=True, dilate_px=0)
    n1_out_stbd = rasterize_lw_string("1", [-1.32], 0.09, 0.48, 0.26, 0.074, side_u, side_v, ppm=240, mirror_u=False, dilate_px=5)
    n1_grn_stbd = rasterize_lw_string("1", [-1.32], 0.09, 0.48, 0.26, 0.074, side_u, side_v, ppm=240, mirror_u=False, dilate_px=0)

    n1_out = np.where(fuse_side & (X < 0.0), sample_2d(n1_out_port, Y, Z, side_u, side_v),
                      np.where(fuse_side & (X >= 0.0), sample_2d(n1_out_stbd, Y, Z, side_u, side_v), 0.0))
    n1_grn = np.where(fuse_side & (X < 0.0), sample_2d(n1_grn_port, Y, Z, side_u, side_v),
                      np.where(fuse_side & (X >= 0.0), sample_2d(n1_grn_stbd, Y, Z, side_u, side_v), 0.0))
    albedo = albedo * (1.0 - n1_out[:, :, None]) + COL_LW_WHITE * n1_out[:, :, None]
    albedo = albedo * (1.0 - n1_grn[:, :, None]) + COL_RLM25 * n1_grn[:, :, None]
    marking_mask = np.maximum(marking_mask, n1_out)
    del n1_out_port, n1_grn_port, n1_out_stbd, n1_grn_stbd, n1_out, n1_grn

    # Werknummer "330204" centered cleanly on tall wooden vertical fin (zero swastikas!)
    fin_side = (tag == 7) & (np.abs(Nx) > 0.45)
    wn_ys_port = [-4.34, -4.40, -4.46, -4.52, -4.58, -4.64]
    wn_ys_stbd = [-4.64, -4.58, -4.52, -4.46, -4.40, -4.34]
    wn_port_img = rasterize_lw_string("330204", wn_ys_port, 1.25, 0.072, 0.036, 0.009, side_u, side_v, ppm=280, mirror_u=True)
    wn_stbd_img = rasterize_lw_string("330204", wn_ys_stbd, 1.25, 0.072, 0.036, 0.009, side_u, side_v, ppm=280, mirror_u=False)
    wn_w = np.where(fin_side & (X < 0.0), sample_2d(wn_port_img, Y, Z, side_u, side_v),
                    np.where(fin_side & (X >= 0.0), sample_2d(wn_stbd_img, Y, Z, side_u, side_v), 0.0))
    albedo = albedo * (1.0 - 0.90 * wn_w[:, :, None]) + COL_LW_BLACK * (0.90 * wn_w[:, :, None])
    marking_mask = np.maximum(marking_mask, wn_w)
    del wn_port_img, wn_stbd_img, wn_w

    # Authentic 1945 Bf 109 K-4 Luftwaffe Stencils:
    # (a) Wing-root "Nicht betreten" walkway boundary lines
    upper_inboard = (tag == 1) & (Nz > 0.45) & (absX > 0.42) & (absX < 1.35)
    walk_x = np.exp(-((absX - 1.05) / 0.008) ** 2) * smoothstep(0.18, 0.21, c_frac) * (1.0 - smoothstep(0.80, 0.84, c_frac))
    walk_y = np.exp(-((c_frac - 0.19) / 0.0055) ** 2) * smoothstep(0.45, 0.48, absX) * (1.0 - smoothstep(1.04, 1.07, absX))
    walk_w = np.where(upper_inboard, np.clip(walk_x + walk_y, 0.0, 1.0), 0.0)
    albedo = albedo * (1.0 - 0.72 * walk_w[:, :, None]) + COL_LW_RED * (0.72 * walk_w[:, :, None])

    # (b) Yellow C3 / 96-octane fuel & MW 50 filler triangles on upper port/spine
    port_fuse = (tag == 0) & (X < -0.10) & (np.abs(Nx) > 0.35)
    for ty, tz in ((-0.80, 0.36), (-1.92, 0.22)):
        dy_t = Y - ty
        dz_t = tz - Z
        in_tri = (dz_t > -0.042) & (dz_t < 0.042) & (np.abs(dy_t) < 0.042 * (0.042 - dz_t) / 0.084 + 0.022)
        w_tri = np.where(port_fuse & in_tri, 0.90, 0.0)
        albedo = albedo * (1.0 - w_tri[:, :, None]) + COL_RLM04 * w_tri[:, :, None]

    # (c) Red/white MW 50 / compressed-air / electrical hatch stencils
    paint_rect(-1.48, 0.28, 0.042, 0.022, Y, Z, COL_LW_RED, port_fuse, soft=0.003)

    # (d) Underwing wheel-well bay grime rim
    lower_inboard = (tag == 1) & (Nz < -0.55) & (absX > 0.50) & (absX < 1.65) & (Y > 0.45) & (Y < 1.45)
    ww_circ = 1.0 - smoothstep(0.33, 0.37, np.hypot(absX - 1.18, Y - 0.94))
    ww_trough = (
        smoothstep(0.54, 0.58, absX)
        * (1.0 - smoothstep(1.04, 1.08, absX))
        * (1.0 - smoothstep(0.09, 0.12, np.abs(Y - 0.94)))
    )
    wheel_well = np.where(lower_inboard, np.clip(np.maximum(ww_circ, ww_trough), 0.0, 1.0), 0.0)
    albedo = albedo * (1.0 - 0.65 * wheel_well[:, :, None]) + COL_WHEEL_WELL * (0.65 * wheel_well[:, :, None])

    # =========================================================================
    # 3. OPERATIONAL PAINT PATINA: SUN-CHALKING, PANEL TONING & AIRFLOW STREAKS
    # =========================================================================
    print("[bf109-k4-skin] Applying sun-chalking, sheet-aligned panel toning & airflow weathering...")
    fuse_bins = np.searchsorted(
        np.array([-4.40, -3.75, -3.10, -2.45, -1.80, -1.15, -0.60, 0.72, 1.32, 1.92, 2.52, 2.98], dtype=np.float32),
        Y,
    )
    fuse_z_bins = np.searchsorted(np.array([-0.15, 0.15, 0.42], dtype=np.float32), Z)
    wing_x_bins = np.searchsorted(
        np.array([0.85, 1.38, 2.00, 2.65, 3.30, 3.95, 4.55], dtype=np.float32), absX
    )
    wing_c_bins = np.searchsorted(np.array([0.14, 0.42, 0.72], dtype=np.float32), c_frac)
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
    chalk_factor = (up_exposure + side_exposure * 0.50) * (0.065 + 0.075 * n_broad + 0.038 * (n_stream - 0.5))
    chalk_factor = np.clip(chalk_factor * (1.0 + 0.30 * marking_mask), 0.0, 0.20)
    albedo = albedo * (1.0 - chalk_factor[:, :, None]) + (COL_CHALK * (0.78 + 0.14 * n_mid[:, :, None])) * chalk_factor[:, :, None]

    # Vertical condensation / rain grime down fuselage sides
    n_rain = value_noise_3d(X * 4.2, Y * 11.5, Z * 1.4, 2.2, 4909)
    rain_streak = np.where(
        (tag == 0) & (np.abs(Nx) > 0.40) & (Z < 0.65) & (Z > -0.45),
        smoothstep(0.57, 0.81, n_rain) * (0.04 + 0.065 * smoothstep(0.50, -0.25, Z)),
        0.0,
    )
    albedo = albedo * (1.0 - rain_streak[:, :, None]) + (COL_DIRT * 0.52) * rain_streak[:, :, None]

    # Belly airfield dust
    under_dust = under_w * np.clip(-Nz, 0.0, 1.0) * (0.04 + 0.055 * n_stream) * (1.0 - smoothstep(0.6, 3.0, absX) * 0.5)
    albedo = albedo * (1.0 - under_dust[:, :, None]) + COL_DIRT * under_dust[:, :, None]

    # =========================================================================
    # 4. 4K PHYSICAL RELIEF: TIGHT PANEL LINES, COWL LATCHES, FLUSH RIVETS,
    #    WOODEN FIN SEAMS, FABRIC RIB TAPES & OIL-CANNING
    # =========================================================================
    print("[bf109-k4-skin] Synthesizing 4K panel seams, cowl fasteners, flush rivets & oil-canning...")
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
    is_cowl = is_fuse & (Y > 0.68) & (Y < 3.03)
    is_fin = (tag == 7)
    is_tailplane = (tag == 8)

    # Fuselage circumferential structural former seams
    for fy in (2.98, 2.52, 1.92, 1.32, 0.72, -0.66, -1.15, -1.80, -2.45, -3.10, -3.75, -4.40):
        ew = 0.75 if fy > 0.65 else (0.28 if fy > -0.7 else 0.14)
        add_groove(np.abs(Y - fy), is_fuse, 0.0020, 0.44, 0.26, edge_wear=ew)

    # Smooth DB 605DC cowl hinge & lower side latch lines
    add_groove(np.abs(Z - 0.15), is_cowl & (absX > 0.15), 0.0023, 0.56, 0.34, edge_wear=0.85)
    add_groove(np.abs(Z + 0.16), is_cowl & (absX > 0.12), 0.0021, 0.48, 0.30, edge_wear=0.72)
    add_groove(absX, is_cowl & (Z > 0.30), 0.0022, 0.52, 0.32, edge_wear=0.80)
    # Aft fuselage horizontal longeron seam & relocated starboard radio hatch outline
    add_groove(np.abs(Z - 0.12), is_fuse & (Y < -0.60), 0.0018, 0.28, 0.16)
    stbd_hatch = (tag == 0) & (X > 0.18) & (Y > -1.36) & (Y < -0.94) & (Z > 0.14) & (Z < 0.42)
    hatch_d = np.minimum(
        np.minimum(np.abs(Y + 1.34), np.abs(Y + 0.96)),
        np.minimum(np.abs(Z - 0.16), np.abs(Z - 0.40)),
    )
    add_groove(hatch_d, stbd_hatch, 0.0019, 0.42, 0.24, edge_wear=0.35)

    # DB 605DC cowl quick-release Dzus fasteners & toggle clasps along cowl seams
    y_mod_f = np.abs(((Y + 0.05) % 0.10) - 0.05)
    fast_d = np.minimum(
        np.hypot(y_mod_f, np.abs(Z - 0.15)),
        np.hypot(np.minimum(np.abs(Y - 0.72), np.abs(Y - 2.52)), np.abs(((Z + 0.04) % 0.08) - 0.04)),
    )
    fast_ring = np.where(is_cowl & (absX > 0.14), np.exp(-((fast_d - 0.0058) / 0.0016) ** 2), 0.0)
    fast_ctr = np.where(is_cowl & (absX > 0.14), 1.0 - smoothstep(0.0040, 0.0062, fast_d), 0.0)
    height[:] -= fast_ring * 0.38
    height[:] += fast_ctr * 0.11
    cavity[:] *= 1.0 - fast_ring * 0.32
    fastener_metal = np.maximum(fastener_metal, np.clip(fast_ctr * 0.78, 0.0, 1.0))

    # Wing panel lines, root fairing seam, leading-edge Handley-Page slat seam, and spar lines
    add_groove(np.abs(absX - 0.46), is_wing_skin, 0.0022, 0.50, 0.32, edge_wear=0.75)
    add_groove(np.abs(c_frac - 0.14) * chord, is_wing_skin & (absX > 1.85) & (absX < 4.70) & (Nz > 0.0), 0.0023, 0.54, 0.34, edge_wear=0.35)
    add_groove(np.abs(c_frac - 0.42) * chord, is_wing_skin & (absX < 4.75), 0.0018, 0.36, 0.22, edge_wear=0.16)
    add_groove(np.abs(c_frac - 0.72) * chord, is_wing_skin & (absX < 4.70), 0.0019, 0.40, 0.24, edge_wear=0.14)
    for wx in (0.85, 1.38, 2.00, 2.65, 3.30, 3.95, 4.55):
        ew = 0.32 if wx in (0.85, 1.38) else 0.12
        add_groove(np.abs(absX - wx), is_wing_skin & (c_frac > 0.04) & (c_frac < 0.94), 0.0017, 0.32, 0.19, edge_wear=ew)

    # Tall wooden fin attachment collar seam & plywood panel join + tailplane seams
    add_groove(np.abs(Z - 0.72), is_fin, 0.0022, 0.42, 0.25)
    add_groove(np.abs(Z - 1.18), is_fin, 0.0016, 0.24, 0.14)
    add_groove(np.abs(Y + 4.30), is_tailplane, 0.0019, 0.36, 0.22)

    # Fabric rib tapes on Rudder & Elevators (tag == 2)
    is_fabric_tail = (tag == 2)
    rib_elev = np.exp(-((np.abs(((absX + 0.085) % 0.17) - 0.085) / 0.0065) ** 2))
    rib_rudder = np.exp(-((np.abs(((Z + 0.085) % 0.17) - 0.085) / 0.0065) ** 2))
    rib_tape = np.where(is_fabric_tail, np.where(absX > 0.14, rib_elev, rib_rudder), 0.0)
    height[:] += rib_tape * 0.28
    cavity[:] *= 1.0 - np.where(is_fabric_tail, 0.07 * (1.0 - rib_tape), 0.0)

    # Flush rivet rows along fuselage formers & wing spars/ribs (not on wooden fin)
    riv_y_long = np.abs(((Y + 0.018) % 0.036) - 0.018)
    riv_fuse_d = np.full((H, W), 1.0, dtype=np.float32)
    for rz in (0.35, 0.12, -0.16, -0.35):
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Z - rz), riv_y_long))
    riv_fuse = np.where(is_fuse, 1.0 - smoothstep(0.0020, 0.0036, riv_fuse_d), 0.0)
    height[:] += riv_fuse * 0.13
    cavity[:] *= 1.0 - riv_fuse * 0.07

    riv_x = np.abs(((absX + 0.018) % 0.036) - 0.018)
    riv_wing_d = np.minimum(
        np.hypot(np.abs((c_frac - 0.42) * chord) - 0.014, riv_x),
        np.hypot(np.abs((c_frac - 0.72) * chord) - 0.014, riv_x),
    )
    riv_wing = np.where(is_wing_skin & (c_frac > 0.06) & (c_frac < 0.90), 1.0 - smoothstep(0.0019, 0.0035, riv_wing_d), 0.0)
    height[:] += riv_wing * 0.11
    cavity[:] *= 1.0 - riv_wing * 0.07

    # Stressed-skin oil-canning on metal panels (subtler on wooden fin)
    is_metal_skin = (tag == 0) | (tag == 1) | (tag == 8)
    oil_can = (
        np.sin(Y * 9.2 + n_broad * 3.0) * np.sin((absX + Z) * 10.6 + n_mid * 2.4) * 0.056
        + (n_mid - 0.5) * 0.046
        + (n_micro - 0.5) * 0.014
    )
    height[:] += np.where(is_metal_skin, oil_can, (n_micro - 0.5) * 0.024)

    # Tangent-space normal map (OpenGL +Y)
    h_img = Image.fromarray(np.uint8(np.clip((height * 0.28 + 0.5) * 255.0, 0, 255)))
    h_smooth = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.65)), dtype=np.float32) / 255.0
    dy, dx = np.gradient(h_smooth)
    strength = 2.65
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
    print("[bf109-k4-skin] Applying DB 605DC exhaust soot, MG 131 cordite, oil grime & Alclad wear...")
    roughness = (
        0.52
        + 0.11 * up_exposure * (0.55 + 0.45 * n_broad)
        + 0.07 * (n_broad - 0.5)
        + 0.05 * (n_stream - 0.5)
        + 0.05 * (panel_hash - 0.5)
    ).astype(np.float32)
    roughness -= np.where(is_wing_skin & (c_frac < 0.14), 0.035, 0.0)
    roughness += 0.02 * marking_mask * up_exposure
    roughness = np.where(is_spinner, 0.36 + 0.06 * n_mid, roughness)
    metallic = np.where(is_spinner, 0.08, 0.03).astype(np.float32)

    # --- A. DB 605DC exhaust soot plume along fuselage flanks & wing-root fillet ---
    ex_aft = np.clip(2.65 - Y, 0.0, 3.2)
    ex_rise_z = -0.15 + 0.06 * ex_aft
    ex_half_w = 0.075 + 0.075 * ex_aft
    ex_dist_z = np.abs(Z - ex_rise_z) / ex_half_w
    ex_reach = smoothstep(0.0, 0.18, 2.72 - Y) * (1.0 - smoothstep(1.30, 3.00, 2.72 - Y))
    ex_turb = 0.80 + 0.34 * n_stream + 0.16 * (n_fine - 0.5)
    ex_core = np.exp(-(ex_dist_z ** 2)) * ex_reach * ex_turb
    ex_halo = np.exp(-((ex_dist_z / 1.75) ** 2)) * ex_reach * (0.65 + 0.35 * n_broad)
    ex_mask = ((tag == 0) & (np.abs(Nx) > 0.30)) | ((tag == 1) & (absX < 1.10) & (Y > -0.5) & (Y < 1.6))
    soot_core = np.where(ex_mask, np.clip(ex_core * 0.72, 0.0, 0.82), 0.0)
    soot_halo = np.where(ex_mask, np.clip(ex_halo * 0.36, 0.0, 0.48), 0.0)
    albedo = albedo * (1.0 - soot_halo[:, :, None]) + COL_SOOT_BROWN * soot_halo[:, :, None]
    albedo = albedo * (1.0 - soot_core[:, :, None]) + COL_SOOT_DARK * soot_core[:, :, None]

    # --- B. Twin MG 131 13 mm cowling blast trough cordite stains ---
    mg_d_aft = 2.65 - Y
    mg_in_trail = smoothstep(0.0, 0.04, mg_d_aft) * (1.0 - smoothstep(0.35, 1.05, mg_d_aft))
    mg_w_x = np.exp(-((absX - 0.105) / (0.036 + 0.032 * np.clip(mg_d_aft, 0.0, 1.0))) ** 2)
    mg_soot = np.where(is_cowl & (Nz > 0.35), mg_in_trail * mg_w_x * 0.46 * (0.65 + 0.50 * n_stream_fine), 0.0)
    albedo = albedo * (1.0 - mg_soot[:, :, None]) + COL_SOOT_DARK * mg_soot[:, :, None]

    soot_total = np.clip(np.maximum(soot_core, mg_soot), 0.0, 1.0)
    roughness = np.maximum(roughness, 0.54 + 0.40 * soot_total)

    # --- C. Wing-root boot dirt (port boarding side) & two-stage Alclad chipping ---
    port_root = (tag == 1) & (Nz > 0.30) & (X < -0.36) & (X > -1.25) & (Y > -0.55) & (Y < 1.35)
    stbd_root = (tag == 1) & (Nz > 0.30) & (X > 0.36) & (X < 1.10) & (Y > -0.50) & (Y < 1.25)
    root_falloff = (1.0 - smoothstep(0.42, 1.15, absX)) * smoothstep(-0.55, 0.0, Y) * (1.0 - smoothstep(0.85, 1.35, Y))
    fillet_hug = np.exp(-((absX - 0.44) / 0.14) ** 2) * smoothstep(-0.55, 0.0, Y) * (1.0 - smoothstep(0.85, 1.35, Y))
    dirt_w = np.where(
        port_root,
        np.clip((root_falloff * 0.36 + fillet_hug * 0.24) * (0.55 + 0.55 * n_mid + 0.25 * n_stream), 0.0, 0.50),
        np.where(stbd_root, root_falloff * 0.14 * (0.5 + 0.5 * n_mid), 0.0),
    )
    albedo = albedo * (1.0 - dirt_w[:, :, None]) + COL_DIRT * dirt_w[:, :, None]
    roughness = np.clip(roughness + 0.20 * dirt_w, 0.16, 0.96)

    chip_grain = 0.35 * n_fine + 0.42 * n_micro + 0.23 * n_ultra
    chip_cluster = smoothstep(0.42, 0.74, n_mid * 0.70 + n_broad * 0.30)
    root_bias = np.clip(fillet_hug * 0.78 + root_falloff * 0.34, 0.0, 1.0)
    chip_root = np.where(
        port_root,
        smoothstep(0.62, 0.74, chip_grain + 0.10 * root_bias) * root_bias * (0.45 + 0.55 * chip_cluster),
        np.where(stbd_root, smoothstep(0.71, 0.81, chip_grain) * root_bias * 0.38, 0.0),
    )
    chip_panel = np.where(
        wear_edge_prox > 0.05,
        smoothstep(0.63, 0.75, chip_grain + 0.06 * wear_edge_prox) * wear_edge_prox * chip_cluster * 0.72,
        0.0,
    )
    chip_fast = fastener_metal * smoothstep(0.46, 0.68, 0.5 * n_fine + 0.5 * n_micro) * (0.45 + 0.55 * chip_cluster)
    chip_le = np.where(
        is_wing_skin & (c_frac < 0.036) & (absX > 0.48) & (absX < 4.75),
        smoothstep(0.63, 0.74, chip_grain) * (1.0 - c_frac / 0.036) * (0.5 + 0.5 * chip_cluster) * 0.64,
        0.0,
    )
    chip_spin = np.where(is_spinner & (Y > 3.03) & (Y < 3.09), smoothstep(0.65, 0.76, chip_grain) * 0.50, 0.0)

    chips_raw = np.maximum.reduce([chip_root, chip_panel, chip_fast, chip_le, chip_spin])
    primer_halo = np.clip(smoothstep(0.24, 0.52, chips_raw) * (1.0 - smoothstep(0.46, 0.70, chips_raw)), 0.0, 0.55)
    chips_metal = np.clip(smoothstep(0.42, 0.70, chips_raw), 0.0, 1.0)

    albedo = albedo * (1.0 - primer_halo[:, :, None]) + COL_RLM02 * primer_halo[:, :, None]
    albedo = albedo * (1.0 - chips_metal[:, :, None]) + COL_ALUMINIUM * chips_metal[:, :, None]
    metallic = np.clip(metallic + 0.85 * chips_metal, 0.0, 0.92)
    roughness = roughness * (1.0 - chips_metal) + 0.28 * chips_metal

    # --- D. DB 605DC lower cowling & oil cooler belly oil seepage ---
    is_belly = is_fuse & (Nz < -0.18) & (Y > -1.4) & (Y < 2.95)
    oil_streaks = smoothstep(0.54, 0.77, n_stream * 0.60 + n_stream_fine * 0.40)
    oil_belly = np.where(is_belly & (absX < 0.34), smoothstep(-1.4, 0.9, Y) * oil_streaks * 0.46, 0.0)
    albedo = albedo * (1.0 - oil_belly[:, :, None]) + COL_OIL * oil_belly[:, :, None]
    roughness = roughness * (1.0 - oil_belly) + 0.22 * oil_belly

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
    print("[bf109-k4-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "bf109k4_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "bf109k4_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "bf109k4_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "bf109k4_camo_ao.png", optimize=True)

    print(
        f"  [stats] upper-wing mean roughness: {roughness[upper_wing].mean():.3f}, "
        f"under-wing mean roughness: {roughness[lower_wing].mean():.3f}, "
        f"soot max: {soot_total.max():.2f}, chips >0.5 px: {int((chips_metal > 0.5).sum())}, "
        f"oil >0.2 px: {int((oil_belly > 0.2).sum())}"
    )
    for fn in ("bf109k4_paint_albedo.png", "bf109k4_camo_normal.png", "bf109k4_camo_orm.png", "bf109k4_camo_ao.png"):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_bf109_k4_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
