"""4K photoreal PBR surface & paint synthesizer for the Heinkel He 111 H-16.

100% original procedural textures (Protected ADR-0015; zero external image inputs;
zero swastikas per repository rule).

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`he111-h16_camo_ao.png`) baked by `build_he111.py` and writes:

    <texture_dir>/he111-h16_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/he111-h16_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/he111-h16_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/he111-h16_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity (matching art/aircraft/he111-h16/scheme.json):
    Heinkel He 111 H-16, A1+AF, Kampfgeschwader 53 "Legion Condor", France, mid-1944.
    Luftwaffe Night Bomber Scheme:
    - RLM 70 Schwarzgruen / RLM 71 Dunkelgruen angular splinter camouflage over upper
      wings, dorsal fuselage, upper nacelles, upper tailplane & vertical fin
    - Fine RLM 65 Hellblau Wellenmuster (wave-mirror) airbrushed meander overspray
      across upper wings, nacelles, tailplane, dorsal spine & fin
    - Dead-matte RLM 22 Schwarz undersides, lower nacelles, Bola gondola & fuselage
      flanks with soft night overspray demarcation; RLM 02 Grau inner gear bay doors
    - Crisp non-mirrored A1+AF Luftwaffe block fuselage codes (reading left-to-right
      on both port and starboard flanks) & white-outlined Balkenkreuz on fuselage
      sides and all four wing surfaces (NO fin swastika)
    - Subtle panel-to-panel sheen & tonal variation, flush panel seams, raised/flush
      rivet rows, stressed-skin oil-canning, doped-fabric rib stitching on control
      surfaces, Jumo 211F-2 cowling Dzus fasteners, red Luftwaffe "Nicht betreten"
      wing-walk boundary stencils & yellow fuel triangle caps, twin Jumo 211F-2
      flame-damper exhaust soot plumes & coolant/oil seepage streaks.

Usage:
    python3 tools/blender/build_he111_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated 1944 Luftwaffe KG 53 Night Scheme colours (sRGB 0..1)
# ---------------------------------------------------------------------------

COL_RLM70 = np.array([50, 60, 48], dtype=np.float32) / 255.0            # RLM 70 Schwarzgruen
COL_RLM71 = np.array([76, 86, 62], dtype=np.float32) / 255.0            # RLM 71 Dunkelgruen
COL_RLM65 = np.array([142, 166, 180], dtype=np.float32) / 255.0         # RLM 65 Hellblau (Wellenmuster)
COL_RLM22 = np.array([25, 27, 29], dtype=np.float32) / 255.0            # RLM 22 Schwarz (matte night black)
COL_RLM02 = np.array([118, 122, 108], dtype=np.float32) / 255.0         # RLM 02 Grau (inner bay doors)
COL_WHITE = np.array([220, 220, 212], dtype=np.float32) / 255.0         # Aged Luftwaffe stencil/cross white
COL_BLACK = np.array([18, 19, 20], dtype=np.float32) / 255.0            # Balkenkreuz matte black core
COL_WALKWAY = np.array([32, 33, 34], dtype=np.float32) / 255.0          # Non-skid wing-root walkway
COL_STENCIL_RED = np.array([162, 42, 34], dtype=np.float32) / 255.0     # Luftwaffe "Nicht betreten" red
COL_STENCIL_YELLOW = np.array([216, 174, 42], dtype=np.float32) / 255.0 # Luftwaffe C3/B4 fuel triangle yellow
COL_ALCLAD_CHIP = np.array([166, 172, 178], dtype=np.float32) / 255.0   # Exposed dull Duralumin chip
COL_SOOT_DARK = np.array([17, 16, 15], dtype=np.float32) / 255.0        # Heavy Jumo 211F-2 exhaust soot
COL_SOOT_BROWN = np.array([52, 40, 30], dtype=np.float32) / 255.0       # Burnt-carbon exhaust halo
COL_SOOT_LEAD = np.array([92, 86, 76], dtype=np.float32) / 255.0        # B4/C3 leaded-fuel pale exhaust core
COL_OIL = np.array([18, 16, 14], dtype=np.float32) / 255.0              # Glycol / oil seepage
COL_DIRT = np.array([76, 70, 58], dtype=np.float32) / 255.0             # Wing-walk boot scuff dust

# Exact He 111 H-16 geometry references matching tools/blender/build_he111.py (Spec 0138)
COG_S = 3.56 + 0.30 * 4.15  # 4.805 m
NACELLE_X = 2.84
NACELLE_FRONT_S = 1.46
NACELLE_FRONT_Y = COG_S - NACELLE_FRONT_S  # +3.345 m
NACELLE_Z = -0.44

_WING_X = np.array(
    [0.00, 0.85, 1.25, 1.85, 2.40, 2.84, 4.00, 5.00, 6.00, 7.00, 8.00, 9.00, 10.35, 10.75, 11.10, 11.30],
    dtype=np.float32,
)
_WING_LE_Y = (COG_S - np.array(
    [2.97, 2.97, 2.97, 2.97, 2.97, 2.97, 3.22, 3.43, 3.65, 3.86, 4.08, 4.29, 4.58, 4.78, 5.19, 5.95],
    dtype=np.float32,
)).astype(np.float32)
_WING_TE_Y = (COG_S - np.array(
    [7.36, 7.36, 7.36, 7.50, 7.71, 7.80, 7.73, 7.67, 7.61, 7.55, 7.49, 7.43, 7.35, 7.18, 6.82, 6.12],
    dtype=np.float32,
)).astype(np.float32)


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


def wing_le_te_he111(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    le_y = np.interp(abs_x, _WING_X, _WING_LE_Y).astype(np.float32)
    te_y = np.interp(abs_x, _WING_X, _WING_TE_Y).astype(np.float32)
    return le_y, te_y


# ---------------------------------------------------------------------------
# Authentic Luftwaffe RLM 70/71 Geometric Bomber Splinter Pattern (Plan + Fin)
# ---------------------------------------------------------------------------


def rasterize_luftwaffe_splinter_plan(
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 100,
) -> np.ndarray:
    """Rasterize authentic Luftwaffe He 111 RLM 70/71 angular bomber splinter camouflage
    over BOTH wings, upper fuselage, nacelles, and tailplane!
    Returns float32 weight in [0, 1]: 1 = RLM 70 Schwarzgruen, 0 = RLM 71 Dunkelgruen.
    """
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)

    def to_px(u: float, v: float) -> tuple[float, float]:
        return (u - u0) * ppm, (v1 - v) * ppm

    # Historical Luftwaffe He 111 H-16 asymmetric angular splinter polygons (RLM 70 over RLM 71)
    splinter_polys = [
        # Port outer wing tip & mid-outer diagonal splinter band
        [(-11.5, 0.5), (-9.4, 0.5), (-8.2, -3.5), (-11.5, -3.5)],
        # Port mid-wing angular splinter block (crossing LE to TE)
        [(-7.6, 1.5), (-4.6, 2.2), (-3.8, -0.4), (-5.2, -1.6), (-6.8, -3.5), (-7.9, -3.5)],
        # Port inboard nacelle + wing root -> crosses fuselage centreline cleanly
        [(-3.6, 4.5), (-1.4, 4.5), (-0.4, 1.2), (-1.2, -3.5), (-3.4, -3.5)],
        # Starboard inboard nacelle + centre fuselage splinter segment (matches scheme.json!)
        [(0.6, 4.8), (2.2, 4.8), (3.4, -3.6), (1.9, -3.6)],
        # Starboard mid-wing angular splinter band (matches scheme.json!)
        [(3.8, 4.8), (5.8, 4.8), (6.5, -0.6), (5.0, -1.5), (4.2, -3.6), (3.2, -3.6)],
        # Starboard outer wing diagonal splinter panel
        [(7.8, 1.4), (10.4, 0.6), (11.5, -2.8), (8.6, -3.4), (7.4, -1.2)],
        # Dorsal fuselage mid-aft angular splinter block
        [(-1.6, -2.8), (1.6, -1.6), (1.6, -5.8), (-1.6, -6.8)],
        # Rear fuselage & tailplane asymmetric splinter panels
        [(-4.3, -8.4), (-1.2, -8.4), (-0.3, -12.3), (-4.3, -12.3)],
        [(0.8, -8.4), (3.2, -8.4), (4.3, -10.5), (2.4, -12.3), (0.4, -12.3)],
    ]
    for poly in splinter_polys:
        draw.polygon([to_px(u, v) for u, v in poly], fill=255)

    # Crisp masked spray edge (~1.5 cm feather)
    img = img.filter(ImageFilter.GaussianBlur(1.5))
    return np.asarray(img, dtype=np.float32) / 255.0


# ---------------------------------------------------------------------------
# Pure-Vector Luftwaffe Wartime Block Characters (A, 1, F) & Balkenkreuz
# ---------------------------------------------------------------------------


def draw_luftwaffe_glyph(
    draw: ImageDraw.ImageDraw, ch: str, x0: float, y0: float, w: float, h: float, stroke: float, fill: int = 255
) -> None:
    """Draw a crisp WW2 Luftwaffe DIN/Verbandskennzeichen angular block glyph (A, 1, F)."""
    s = stroke
    x1 = x0 + w
    y1 = y0 + h
    xm = 0.5 * (x0 + x1)

    if ch == "A":
        # Angular Luftwaffe flat-top block 'A' with crisp inner triangle & crossbar
        top_hw = s * 0.68
        outer = [
            (xm - top_hw, y0),
            (xm + top_hw, y0),
            (x1, y1),
            (x1 - s * 1.06, y1),
            (x1 - s * 1.06 - (w * 0.5 - top_hw) * 0.24, y0 + h * 0.72),
            (x0 + s * 1.06 + (w * 0.5 - top_hw) * 0.24, y0 + h * 0.72),
            (x0 + s * 1.06, y1),
            (x0, y1),
        ]
        draw.polygon(outer, fill=fill)
        # Inner triangular cutout above crossbar
        bar_top = y0 + h * 0.55
        apex_y = y0 + s * 1.35
        inset_x = s * 0.96
        t_bar = (bar_top - y0) / h
        left_x = (xm - top_hw) * (1.0 - t_bar) + x0 * t_bar + inset_x
        right_x = (xm + top_hw) * (1.0 - t_bar) + x1 * t_bar - inset_x
        if right_x > left_x + 2 and bar_top > apex_y + 2:
            draw.polygon([(xm, apex_y), (right_x, bar_top), (left_x, bar_top)], fill=0)
    elif ch == "1":
        # Classic Luftwaffe angular '1' with diagonal upper nose serif
        stem_x0 = x0 + w * 0.42
        stem_x1 = stem_x0 + s * 1.05
        draw.rectangle([stem_x0, y0, stem_x1, y1], fill=fill)
        draw.polygon([
            (stem_x0, y0),
            (stem_x0 + s * 0.2, y0),
            (stem_x0 + s * 0.2, y0 + s * 0.95),
            (x0 + w * 0.14, y0 + h * 0.24 + s * 0.65),
            (x0 + w * 0.10, y0 + h * 0.24),
        ], fill=fill)
    elif ch == "F":
        # Crisp angular Luftwaffe block 'F'
        draw.rectangle([x0, y0, x0 + s * 1.02, y1], fill=fill)
        draw.rectangle([x0, y0, x1, y0 + s * 0.98], fill=fill)
        mid_y = y0 + h * 0.46
        draw.rectangle([x0, mid_y, x1 - w * 0.14, mid_y + s * 0.92], fill=fill)


def rasterize_luftwaffe_string(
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
    """Rasterize crisp Luftwaffe Verbandskennzeichen characters into a 2D float mask [0, 1]."""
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
        draw_luftwaffe_glyph(gd, ch, pad, pad, gw, gh, gs, fill=255)
        if mirror_u:
            glyph = glyph.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        px = int(round((uc - u0) * ppm - (gw + 2 * pad) * 0.5))
        py = int(round((v1 - v_center_m) * ppm - (gh + 2 * pad) * 0.5))
        img.paste(glyph, (px, py), glyph)

    img = img.filter(ImageFilter.GaussianBlur(0.70))
    return np.asarray(img, dtype=np.float32) / 255.0


def balkenkreuz_masks(
    du: np.ndarray,
    dv: np.ndarray,
    outer_half: float,
    white_arm_half: float,
    inner_half: float,
    black_arm_half: float,
    aa: float = 0.008,
) -> tuple[np.ndarray, np.ndarray]:
    """Analytical anti-aliased Luftwaffe Balkenkreuz (white outline + black core)."""
    au = np.abs(du)
    av = np.abs(dv)
    w_h = smoothstep(outer_half + aa, outer_half - aa, au) * smoothstep(white_arm_half + aa, white_arm_half - aa, av)
    w_v = smoothstep(outer_half + aa, outer_half - aa, av) * smoothstep(white_arm_half + aa, white_arm_half - aa, au)
    white_m = np.maximum(w_h, w_v)

    b_h = smoothstep(inner_half + aa, inner_half - aa, au) * smoothstep(black_arm_half + aa, black_arm_half - aa, av)
    b_v = smoothstep(inner_half + aa, inner_half - aa, av) * smoothstep(black_arm_half + aa, black_arm_half - aa, au)
    black_m = np.maximum(b_h, b_v)
    return white_m, black_m


# ---------------------------------------------------------------------------
# Main 4K Photoreal Luftwaffe KG 53 Night Scheme Synthesis Pipeline
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, texture_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("[he111-skin] Loading 4K geometry buffers & 2K Cycles AO...")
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
        ao_path = out / "he111-h16_camo_ao.png"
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
    print("[he111-skin] Generating deterministic 3D paint grain, Wellenmuster & airflow noise...")
    n_broad = value_noise_3d(X, Y, Z, 0.85, 1941)
    n_mid = value_noise_3d(X, Y, Z, 3.8, 2953)
    n_fine = value_noise_3d(X, Y, Z, 15.0, 4057)
    n_micro = value_noise_3d(X, Y, Z, 48.0, 5171)
    n_stream = value_noise_3d(X * 2.2, Y * 0.24, Z * 2.2, 2.3, 6287)
    n_stream_fine = value_noise_3d(X * 5.0, Y * 0.50, Z * 5.0, 4.5, 7393)

    is_fuse = (tag == 0)
    is_wing = (tag == 1)
    is_nacelle = (tag == 2)
    is_tailplane = (tag == 3)
    is_fin = (tag == 4)
    is_ctrl = (tag == 5)
    is_door = (tag == 6)
    is_fairing = (tag == 7)  # Bola gondola, flap hinges, tailwheel fairing

    is_wing_ctrl = is_ctrl & (Y > -5.5)
    is_aileron = is_wing_ctrl & (absX > 6.08)
    is_flap = is_wing_ctrl & (absX <= 6.08)
    is_rudder = is_ctrl & (Y <= -5.5) & (absX < 0.25) & (Z > 0.10)
    is_elevator = is_ctrl & (Y <= -5.5) & (~is_rudder)
    is_fin_all = is_fin | is_rudder
    is_wing_all = is_wing | is_wing_ctrl
    is_fabric = is_aileron | is_elevator | is_rudder

    le_y, te_y = wing_le_te_he111(absX)
    chord = np.maximum(le_y - te_y, 0.35)
    c_frac = np.clip((le_y - Y) / chord, 0.0, 1.0)

    # Jumo 211F-2 nacelle local cylindrical coordinates
    nac_dx = absX - NACELLE_X
    nac_dz = Z - NACELLE_Z
    nac_dy = NACELLE_FRONT_Y - Y  # positive moving aft from spinner backplate
    nac_ang = np.arctan2(nac_dz, nac_dx)

    # =========================================================================
    # 2. KG 53 NIGHT SCHEME: RLM 70/71 SPLINTER + RLM 65 WELLENMUSTER / RLM 22
    # =========================================================================
    print("[he111-skin] Synthesizing RLM 70/71 splinter + RLM 65 Wellenmuster over RLM 22 Night...")
    plan_u = (-11.6, 11.6)
    plan_v = (-12.3, 5.0)
    splinter_plan = rasterize_luftwaffe_splinter_plan(plan_u, plan_v, ppm=100)
    rlm70_w = sample_2d(splinter_plan, X, Y, plan_u, plan_v, clamp_outside=True)
    del splinter_plan

    # Vertical fin & rudder angular RLM 70 / RLM 71 splinter split
    fin_splinter = smoothstep(-0.04, 0.04, (Y + 10.25) * 0.55 + (Z - 1.35) * 0.85)
    rlm70_w = np.where(is_fin_all, fin_splinter, rlm70_w).astype(np.float32)

    # Upper camo vs dead-matte RLM 22 Schwarz night underside/flank demarcation:
    # - Fuselage: RLM 70/71 + Wellenmuster on dorsal crown/shoulders, high wavy RLM 22 Night
    #   climbing up the flanks (demarcation around Z ~ +0.34..+0.50 with soft airbrushed wave!)
    fuse_demarc = 0.38 - 0.032 * np.maximum(0.0, -Y - 1.0) + 0.14 * np.sin(Y * 0.72 + n_broad * 2.2)
    fuse_upper_w = np.clip(
        smoothstep(fuse_demarc - 0.10, fuse_demarc + 0.14, Z) * smoothstep(-0.20, 0.25, Nz),
        0.0, 1.0,
    )
    # Keep upper dorsal crown strictly upper camo
    fuse_upper_w = np.maximum(fuse_upper_w, smoothstep(0.55, 0.82, Nz) * smoothstep(-0.10, 0.20, Z))

    # - Wings & Tailplane: crisp upper/lower wrap around leading edge (RLM 22 undersides!)
    wing_upper_w = smoothstep(-0.10, 0.22, Nz)

    # - Jumo 211F-2 Nacelles: upper camo over cowling crown & shoulders, dead-matte RLM 22
    #   on chin radiator baths & lower wheel-well fairings!
    nac_upper_w = smoothstep(-0.14, 0.10, nac_dz) * smoothstep(-0.28, 0.10, Nz)

    # - Vertical Fin & Rudder: RLM 70/71 + Wellenmuster upper/mid fin with subtle RLM 22
    #   night overspray along lower fin root blending smoothly from fuselage flanks!
    fin_upper_w = smoothstep(0.28, 0.68, Z + 0.18 * (n_broad - 0.5))

    # - Bola Gondola, Flap Hinges, Tailwheel Fairing & Gear Bay Doors: dead-matte RLM 22 Night!
    upper_w = np.where(
        is_fuse,
        fuse_upper_w,
        np.where(
            is_nacelle,
            nac_upper_w,
            np.where(
                is_fin_all,
                fin_upper_w,
                np.where(is_door | is_fairing, 0.0, wing_upper_w),
            ),
        ),
    ).astype(np.float32)

    # Authentic KG 53 RLM 65 Hellblau "Wellenmuster" (airbrushed wave-mirror squiggle network!)
    # Dual-domain warped phase isolines produce genuine hand-sprayed meandering ribbon strokes
    # across the RLM 70/71 upper wings, upper nacelles, dorsal spine, tailplane & fin!
    w_warp1 = value_noise_3d(X, Y, Z, 1.35, 8111)
    w_warp2 = value_noise_3d(X + 3.7, Y - 2.1, Z + 1.4, 2.65, 8221)
    # Primary longitudinal-diagonal meander wave
    phase_a = (X * 1.45 + Y * 0.95 + Z * 1.25) + 2.40 * (w_warp1 - 0.5) + 0.85 * (w_warp2 - 0.5)
    # Secondary crossing wave-mirror loops (creates authentic interlocking KG 53 net!)
    phase_b = (X * 0.85 - Y * 1.55 + Z * 1.10) + 2.30 * (w_warp2 - 0.5) + 0.75 * (n_broad - 0.5)
    ribbon_a = np.exp(-((np.sin(phase_a * math.pi) / 0.24) ** 2))
    ribbon_b = np.exp(-((np.sin(phase_b * math.pi) / 0.26) ** 2))
    # Organic airbrush pressure variation along each sprayed wave stroke
    spray_mod = (0.58 + 0.42 * n_mid) * (0.84 + 0.24 * n_fine)
    wellen_raw = np.clip(np.maximum(ribbon_a, ribbon_b * 0.86) * spray_mod, 0.0, 1.0)
    # Apply Wellenmuster on upper camo surfaces (wings, dorsal fuselage, upper nacelles, tailplane, fin)
    wellen_w = np.clip(wellen_raw * upper_w * 0.74, 0.0, 0.78).astype(np.float32)
    del w_warp1, w_warp2, phase_a, phase_b, ribbon_a, ribbon_b, spray_mod, wellen_raw

    # Stressed-skin panel grid for subtle panel-to-panel tonal & roughness variation
    fuse_y_stops = np.array(
        [-11.6, -10.8, -10.0, -9.2, -8.3, -7.4, -6.5, -5.6, -4.7, -3.8, -2.9, -2.0, -1.1, -0.2, 0.7, 1.6, 2.5],
        dtype=np.float32,
    )
    fuse_z_stops = np.array([-0.92, -0.52, -0.10, 0.30, 0.68], dtype=np.float32)
    fuse_y_bins = np.searchsorted(fuse_y_stops, Y).astype(np.int32)
    fuse_z_bins = np.searchsorted(fuse_z_stops, Z).astype(np.int32)

    wing_x_stops = np.array(
        [1.05, 2.05, 2.84, 3.85, 4.95, 6.08, 7.25, 8.45, 9.60, 10.60],
        dtype=np.float32,
    )
    wing_x_bins = np.searchsorted(wing_x_stops, absX).astype(np.int32)
    wing_c_bins = np.searchsorted(np.array([0.22, 0.52, 0.73], dtype=np.float32), c_frac).astype(np.int32)

    nac_y_stops = np.array([0.52, 1.25, 2.05, 2.95, 4.05, 5.15], dtype=np.float32)
    nac_y_bins = np.searchsorted(nac_y_stops, nac_dy).astype(np.int32)
    nac_ang_bins = np.floor(((nac_ang + math.pi) / math.tau) * 6.0).astype(np.int32)

    fin_z_stops = np.array([0.45, 0.95, 1.45, 1.95, 2.35], dtype=np.float32)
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
                nac_y_bins * 31 + nac_ang_bins * 13 + side_sign * 7 + 500,
                fuse_y_bins * 19 + fin_z_bins * 11 + side_sign * 5 + tag * 43 + 800,
            ),
        ),
    )
    panel_hash = ((panel_id * 1103515245 + 12345) & 0x7FFF).astype(np.float32) / 32767.0
    panel_hash2 = (((panel_id + 19) * 214013 + 2531011) & 0x7FFF).astype(np.float32) / 32767.0

    # Authentic operational weathering & subtle panel-to-panel modulation
    panel_tone = 0.94 + 0.11 * panel_hash
    paint_grain = (
        0.96
        + 0.065 * (n_broad - 0.5)
        + 0.042 * (n_mid - 0.5)
        + 0.025 * (n_fine - 0.5)
        + 0.015 * (n_micro - 0.5)
    )
    sun_chalk = np.clip(Nz, 0.0, 1.0) * (0.028 + 0.038 * n_broad)

    splinter_col = (
        COL_RLM71[None, None, :] * (1.0 - rlm70_w[:, :, None])
        + COL_RLM70[None, None, :] * rlm70_w[:, :, None]
    ) * (panel_tone * paint_grain)[:, :, None]
    splinter_col = (
        splinter_col * (1.0 - sun_chalk[:, :, None])
        + np.array([0.44, 0.45, 0.41], dtype=np.float32)[None, None, :] * sun_chalk[:, :, None]
    )

    # Blend RLM 65 Wellenmuster softly over the RLM 70/71 splinter upper surfaces
    wellen_col = COL_RLM65[None, None, :] * (0.92 + 0.10 * panel_hash[:, :, None] + 0.06 * (n_mid[:, :, None] - 0.5))
    upper_camo_col = splinter_col * (1.0 - wellen_w[:, :, None]) + wellen_col * wellen_w[:, :, None]

    # RLM 22 Schwarz: deep charcoal night black with subtle tonal panel separation
    night_col = COL_RLM22[None, None, :] * (
        0.86 + 0.22 * panel_hash[:, :, None] + 0.14 * (n_broad[:, :, None] - 0.5) + 0.06 * (n_mid[:, :, None] - 0.5)
    )

    albedo = night_col * (1.0 - upper_w[:, :, None]) + upper_camo_col * upper_w[:, :, None]

    # Slightly warmer doped-fabric tonal shift on control surfaces
    albedo = np.where(is_fabric[:, :, None], albedo * (0.97 + 0.04 * n_mid[:, :, None]), albedo)

    # Inner faces of main-gear nacelle bay doors: RLM 02 Grau primer
    door_inner = is_door & (((X - np.sign(X) * 2.80) * Nx) < -0.25)
    albedo = np.where(
        door_inner[:, :, None],
        COL_RLM02[None, None, :] * (0.92 + 0.12 * n_mid[:, :, None]),
        albedo,
    )
    del splinter_col, wellen_col, upper_camo_col, night_col

    # =========================================================================
    # 3. KG 53 "LEGION CONDOR" A1+AF HISTORICAL MARKINGS (ZERO SWASTIKAS!)
    # =========================================================================
    print("[he111-skin] Painting A1+AF fuselage codes, Balkenkreuz, wing walks & fuel triangles...")

    # --- A. Upper & Lower Wing Balkenkreuz (Port & Starboard at |X| = 7.85, Y = -0.88) ---
    # Sized and centered cleanly between 22% front spar and 73% aileron hinge on the Spec 0138 wing
    in_wing_cross = is_wing_all & (np.abs(Nz) > 0.35) & (absX > 6.5) & (absX < 9.2)
    wc_w, wc_b = balkenkreuz_masks(
        absX - 7.85, Y - (-0.88),
        outer_half=0.78, white_arm_half=0.19,
        inner_half=0.56, black_arm_half=0.115,
    )
    wc_w = np.where(in_wing_cross, wc_w, 0.0)
    wc_b = np.where(in_wing_cross, wc_b, 0.0)

    # --- B. Fuselage Side Balkenkreuz (Port & Starboard at Y = -5.75, Z = -0.20) ---
    # Sits cleanly aft of waist windows (Y = -2.7..-3.4) & ahead of tailplane (Y = -9.08)!
    fuse_stbd = is_fuse & (X > 0.24) & (Nx > 0.42) & (Y > -8.6) & (Y < -3.4)
    fuse_port = is_fuse & (X < -0.24) & (Nx < -0.42) & (Y > -8.6) & (Y < -3.4)
    fuse_flank = fuse_stbd | fuse_port

    fc_w, fc_b = balkenkreuz_masks(
        Y - (-5.75), Z - (-0.20),
        outer_half=0.56, white_arm_half=0.145,
        inner_half=0.40, black_arm_half=0.088,
    )
    fc_w = np.where(fuse_flank, fc_w, 0.0)
    fc_b = np.where(fuse_flank, fc_b, 0.0)

    # --- C. Non-Mirrored Luftwaffe Verbandskennzeichen 'A1+AF' on BOTH Flanks ---
    # Luftwaffe convention (docs/aircraft-playbook.md & scheme.json):
    #   Reads left-to-right on BOTH sides: 'A1' LEFT of cross, 'AF' RIGHT of cross!
    #   - Port (-X, Nx < 0): left is +Y (nose), right is -Y (tail) -> mirror_u = True
    #       'A1' forward at Y = [-4.22, -4.68] ('A' left/+Y, '1' right/-Y)
    #       'AF' aft     at Y = [-6.80, -7.28] ('A' left/+Y, 'F' right/-Y)
    #   - Starboard (+X, Nx > 0): left is -Y (tail), right is +Y (nose) -> mirror_u = False
    #       'A1' aft     at Y = [-7.28, -6.82] ('A' left/-Y, '1' right/+Y)
    #       'AF' forward at Y = [-4.70, -4.22] ('A' left/-Y, 'F' right/+Y)
    code_u_range = (-8.2, -3.4)
    code_v_range = (-0.85, 0.45)

    a1_port = rasterize_luftwaffe_string(
        "A1", [-4.22, -4.66], -0.18, 0.56, 0.34, 0.092,
        code_u_range, code_v_range, ppm=240, mirror_u=True,
    )
    af_port = rasterize_luftwaffe_string(
        "AF", [-6.80, -7.28], -0.22, 0.52, 0.32, 0.088,
        code_u_range, code_v_range, ppm=240, mirror_u=True,
    )
    a1_stbd = rasterize_luftwaffe_string(
        "A1", [-7.28, -6.84], -0.22, 0.52, 0.32, 0.088,
        code_u_range, code_v_range, ppm=240, mirror_u=False,
    )
    af_stbd = rasterize_luftwaffe_string(
        "AF", [-4.70, -4.22], -0.18, 0.56, 0.34, 0.092,
        code_u_range, code_v_range, ppm=240, mirror_u=False,
    )

    m_code_port = np.where(
        fuse_port,
        np.maximum(
            sample_2d(a1_port, Y, Z, code_u_range, code_v_range),
            sample_2d(af_port, Y, Z, code_u_range, code_v_range),
        ),
        0.0,
    )
    m_code_stbd = np.where(
        fuse_stbd,
        np.maximum(
            sample_2d(a1_stbd, Y, Z, code_u_range, code_v_range),
            sample_2d(af_stbd, Y, Z, code_u_range, code_v_range),
        ),
        0.0,
    )
    codes_white = np.maximum(m_code_port, m_code_stbd)
    del a1_port, af_port, a1_stbd, af_stbd, m_code_port, m_code_stbd

    # --- D. Luftwaffe "Nicht betreten" Red Wing-Walk Stencils & Yellow Fuel Triangles ---
    not_nac = np.abs(absX - NACELLE_X) > 0.68
    wing_walk_m = np.where(
        is_wing & (Nz > 0.45) & (absX > 0.88) & (absX < 5.60) & not_nac & (c_frac > 0.44) & (c_frac < 0.62),
        smoothstep(0.88, 0.94, absX) * smoothstep(5.60, 5.54, absX)
        * smoothstep(0.44, 0.46, c_frac) * smoothstep(0.62, 0.60, c_frac),
        0.0,
    )
    # Dashed red Luftwaffe "Nicht betreten" no-step boundary lines along flap hinge & walkway edges
    dash_x = (np.sin(absX * 22.0) > -0.25)
    walk_red_line = np.where(
        is_wing_all & (Nz > 0.45) & (absX > 0.88) & (absX < 9.40) & (
            ((np.abs(c_frac - 0.71) < 0.0075) & dash_x)
            | ((np.abs(c_frac - 0.432) < 0.0065) & (absX < 5.65) & not_nac)
            | ((np.abs(c_frac - 0.630) < 0.0065) & (absX < 5.65) & not_nac)
        ),
        0.88,
        0.0,
    )
    # Yellow Luftwaffe B4/C3 fuel-filler triangles along upper wing tank bays (3 per wing!)
    fuel_tri = np.zeros((H, W), dtype=np.float32)
    for fx, cf_cap in ((1.85, 0.30), (4.25, 0.30), (5.20, 0.30)):
        le_c, te_c = wing_le_te_he111(np.array(fx, dtype=np.float32))
        y_cap = float(le_c - cf_cap * (le_c - te_c))
        du_t = absX - fx
        dv_t = Y - y_cap  # +dv is forward toward LE (triangle apex points forward!)
        # Equilateral yellow triangle of radius ~0.11 m
        in_tri = (
            (dv_t > -0.075)
            & (dv_t < 0.110 - np.abs(du_t) * 1.72)
        )
        tri_m = np.where(is_wing & (Nz > 0.45) & in_tri, 0.90, 0.0)
        np.maximum(fuel_tri, tri_m, out=fuel_tri)

    # Composite markings onto albedo (weathered paint grain)
    mark_grain = 0.94 + 0.10 * (n_mid[:, :, None] - 0.5) + 0.04 * (n_fine[:, :, None] - 0.5)
    white_all = np.maximum.reduce([wc_w, fc_w, codes_white])
    black_all = np.maximum(wc_b, fc_b)

    albedo = albedo * (1.0 - white_all[:, :, None]) + (COL_WHITE[None, None, :] * mark_grain) * white_all[:, :, None]
    albedo = albedo * (1.0 - black_all[:, :, None]) + (COL_BLACK[None, None, :] * mark_grain) * black_all[:, :, None]

    walk_col = albedo * 0.62 + COL_WALKWAY[None, None, :] * (0.34 + 0.14 * n_fine[:, :, None])
    albedo = albedo * (1.0 - wing_walk_m[:, :, None]) + walk_col * wing_walk_m[:, :, None]
    albedo = albedo * (1.0 - walk_red_line[:, :, None]) + COL_STENCIL_RED[None, None, :] * walk_red_line[:, :, None]
    albedo = albedo * (1.0 - fuel_tri[:, :, None]) + COL_STENCIL_YELLOW[None, None, :] * fuel_tri[:, :, None]

    marking_mask = np.clip(white_all + black_all + walk_red_line + fuel_tri, 0.0, 1.0)
    del wc_w, wc_b, fc_w, fc_b, codes_white, white_all, black_all

    # =========================================================================
    # 4. 4K PHYSICAL RELIEF: FLUSH PANEL SEAMS, RIVETS, FABRIC RIBS & DZUS
    # =========================================================================
    print("[he111-skin] Synthesizing 4K recessed panel seams, rivets, fabric ribs & Dzus...")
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

    # Fuselage circumferential frames & longitudinal stringer seams
    for fy in fuse_y_stops:
        ew = 0.36 if fy > 0.0 else 0.20
        add_groove(np.abs(Y - float(fy)), is_fuse, 0.0038, 0.46, 0.30, edge_wear=ew)
    for fz in fuse_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fuse & (Y > -11.2) & (Y < 2.8), 0.0034, 0.38, 0.24, edge_wear=0.22)

    # Fuselage ventral bomb-bay / service hatches & starboard rear crew hatch
    for hy0, hy1, hz0, hz1, side_cond in (
        (-7.85, -7.15, -0.78, 0.10, (X > 0.24) & (Nx > 0.45)),   # Starboard aft access hatch
        (-3.60, -2.95, -0.70, -0.15, np.abs(Nx) > 0.50),          # Mid-fuselage equipment hatch
    ):
        hd = np.minimum(
            np.minimum(np.abs(Y - hy0), np.abs(Y - hy1)) + np.where((Z >= hz0) & (Z <= hz1), 0.0, 1.0),
            np.minimum(np.abs(Z - hz0), np.abs(Z - hz1)) + np.where((Y >= hy0) & (Y <= hy1), 0.0, 1.0),
        )
        add_groove(hd, is_fuse & side_cond, 0.0040, 0.56, 0.38, edge_wear=0.52)

    # Elliptical wing spars (22%, 52%, 73% chord) & spanwise skin panel joints
    for cf_s, dep in ((0.22, 0.50), (0.52, 0.40), (0.73, 0.52)):
        add_groove(np.abs(c_frac - cf_s) * chord, is_wing_all & (absX > 0.84) & (absX < 10.95), 0.0040, dep, 0.32, edge_wear=0.30)
    for wx in wing_x_stops:
        add_groove(np.abs(absX - float(wx)), is_wing_all & (c_frac > 0.04) & (c_frac < 0.96), 0.0036, 0.40, 0.26, edge_wear=0.24)

    # Under-wing fuel-tank inspection hatches
    for ax0, ax1 in ((1.35, 2.25), (3.85, 5.10), (6.30, 7.40)):
        wd = np.minimum(
            np.minimum(np.abs(absX - ax0), np.abs(absX - ax1)) + np.where((c_frac >= 0.26) & (c_frac <= 0.48), 0.0, 1.0),
            np.minimum(np.abs(c_frac - 0.26) * chord, np.abs(c_frac - 0.48) * chord)
            + np.where((absX >= ax0) & (absX <= ax1), 0.0, 1.0),
        )
        add_groove(wd, is_wing & (Nz < -0.45), 0.0038, 0.48, 0.34, edge_wear=0.40)

    # Twin Jumo 211F-2 cowling panel seams & quick-release Dzus fasteners
    for ny_st in nac_y_stops:
        ew = 0.72 if ny_st < 2.20 else 0.24
        add_groove(np.abs(nac_dy - float(ny_st)), is_nacelle, 0.0038, 0.54, 0.38, edge_wear=ew)
    for n_ang in (-2.2, -1.1, 0.0, 1.1, 2.2):
        ang_d = np.abs(((nac_ang - n_ang + math.pi) % math.tau) - math.pi) * 0.64
        add_groove(ang_d, is_nacelle & (nac_dy > 0.22) & (nac_dy < 4.80), 0.0035, 0.40, 0.28, edge_wear=0.34)

    # Quick-release Dzus fasteners around Jumo 211F-2 cowling side/top latches
    dzus_ang_mod = np.abs(((nac_ang * 0.64 + 0.060) % 0.12) - 0.060)
    dzus_d = np.minimum(
        np.hypot(np.abs(nac_dy - 0.52), dzus_ang_mod),
        np.hypot(np.abs(nac_dy - 1.25), dzus_ang_mod),
    )
    dzus_ring = np.where(is_nacelle & (nac_dy < 1.80), np.exp(-((dzus_d - 0.009) / 0.0030) ** 2), 0.0)
    dzus_ctr = np.where(is_nacelle & (nac_dy < 1.80), 1.0 - smoothstep(0.0055, 0.0095, dzus_d), 0.0)
    height[:] -= dzus_ring * 0.42
    height[:] += dzus_ctr * 0.14
    cavity[:] *= 1.0 - dzus_ring * 0.32

    # Tailplane, single elliptical fin & rudder panel seams + rudder trim tab outline
    for tx in (0.95, 1.95, 2.95, 3.65):
        add_groove(np.abs(absX - tx), is_tailplane | is_elevator, 0.0034, 0.36, 0.24)
    add_groove(np.abs(Y - (-10.25)), is_tailplane, 0.0034, 0.38, 0.24)
    for fz in fin_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fin_all, 0.0034, 0.38, 0.24)
    add_groove(np.abs(Y - (-10.05)), is_fin, 0.0034, 0.40, 0.26)
    rt_d = np.minimum(
        np.minimum(np.abs(Z - 0.62), np.abs(Z - 1.75)) + np.where(Y < -10.98, 0.0, 1.0),
        np.abs(Y - (-10.98)) + np.where((Z >= 0.62) & (Z <= 1.75), 0.0, 1.0),
    )
    add_groove(rt_d, is_rudder, 0.0035, 0.45, 0.32)

    # Authentic doped-fabric rib stitching scallops on ailerons, elevators & rudder
    rib_wing = np.cos(absX * 26.0) * 0.082
    rib_tail = np.cos(absX * 28.0) * 0.076
    rib_rudd = np.cos(Z * 28.0) * 0.076
    height[:] += np.where(is_aileron, rib_wing, 0.0)
    height[:] += np.where(is_elevator, rib_tail, 0.0)
    height[:] += np.where(is_rudder, rib_rudd, 0.0)

    # Raised/flush rivet rows bordering fuselage stringers, wing spars & Jumo nacelle frames
    riv_y = np.abs(((Y + 0.042) % 0.084) - 0.042)
    riv_x = np.abs(((absX + 0.045) % 0.090) - 0.045)

    riv_fuse_d = np.full((H, W), 1.0, dtype=np.float32)
    for rz in fuse_z_stops:
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Z - float(rz)) - 0.022, riv_y))
    riv_fuse = np.where(is_fuse, 1.0 - smoothstep(0.0042, 0.0078, riv_fuse_d), 0.0)

    riv_wing_d = np.minimum(
        np.hypot(np.abs((c_frac - 0.22) * chord) - 0.024, riv_x),
        np.hypot(np.abs((c_frac - 0.73) * chord) - 0.024, riv_x),
    )
    riv_wing = np.where(is_wing, 1.0 - smoothstep(0.0042, 0.0078, riv_wing_d), 0.0)

    riv_nac_d = np.minimum(
        np.hypot(np.abs(nac_dy - 1.25) - 0.022, np.abs(((nac_ang * 0.64 + 0.034) % 0.068) - 0.034)),
        np.hypot(np.abs(nac_dy - 2.05) - 0.022, np.abs(((nac_ang * 0.64 + 0.034) % 0.068) - 0.034)),
    )
    riv_nac = np.where(is_nacelle, 1.0 - smoothstep(0.0042, 0.0078, riv_nac_d), 0.0)

    riv_all = np.maximum.reduce([riv_fuse, riv_wing, riv_nac])
    riv_sign = np.where(is_fuse & (Y < -3.0), +0.16, -0.15).astype(np.float32)
    height[:] += riv_all * riv_sign
    cavity[:] *= 1.0 - riv_all * 0.09

    # Stressed-skin oil-canning across the He 111 fuselage & wing bays
    oil_can = (
        np.sin(Y * 5.6 + n_broad * 3.0) * np.sin((absX + Z) * 6.4 + n_mid * 2.4) * 0.046
        + (n_mid - 0.5) * 0.032
        + (n_micro - 0.5) * 0.015
    )
    height[:] += np.where(is_fabric, oil_can * 0.30, oil_can)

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
    # 5. PHYSICALLY BASED LUFTWAFFE ORM + TWIN JUMO 211F-2 EXHAUST & OIL
    # =========================================================================
    print("[he111-skin] Computing Luftwaffe PBR ORM & Jumo 211F-2 exhaust/oil weathering...")

    up_rough = (
        0.64
        + 0.055 * (panel_hash2 - 0.5)
        + 0.055 * (n_broad - 0.5)
        + 0.035 * (n_mid - 0.5)
        + 0.025 * (n_stream - 0.5)
    ).astype(np.float32)
    night_rough = (
        0.83
        + 0.050 * (panel_hash2 - 0.5)
        + 0.045 * (n_broad - 0.5)
        + 0.030 * (n_mid - 0.5)
    ).astype(np.float32)

    roughness = night_rough * (1.0 - upper_w) + up_rough * upper_w
    roughness = np.where(is_fabric, np.maximum(roughness, 0.72 + 0.05 * n_mid), roughness)
    roughness = roughness * (1.0 - wing_walk_m) + (0.90 + 0.05 * n_fine) * wing_walk_m
    roughness = roughness * (1.0 - marking_mask) + (0.70 + 0.05 * (n_broad - 0.5)) * marking_mask
    metallic = (0.045 * upper_w + 0.025 * (1.0 - upper_w)) * (1.0 - marking_mask) + 0.02 * marking_mask

    # --- A. Twin Junkers Jumo 211F-2 Flame-Damper Exhaust Soot Plumes ---
    # Heavy charcoal + warm burnt-carbon + pale leaded-fuel streaks streaming aft from
    # BOTH flanks of both Jumo 211F-2 nacelles back across the wings & wheel fairings!
    soot_core = np.zeros((H, W), dtype=np.float32)
    soot_halo = np.zeros((H, W), dtype=np.float32)
    soot_lead = np.zeros((H, W), dtype=np.float32)

    y_exit = NACELLE_FRONT_Y - 0.66
    d_aft = np.clip(y_exit - Y, 0.0, 5.8)
    for flank_dx in (-0.58, +0.58):
        dx_e = absX - (NACELLE_X + flank_dx)
        sig_x = 0.25 + 0.22 * (d_aft / 4.4)
        trail = smoothstep(0.0, 0.28, d_aft) * (1.0 - smoothstep(2.20, 5.55, d_aft))
        turb = 0.78 + 0.38 * n_stream + 0.18 * (n_fine - 0.5)

        plume_zone = (is_nacelle | is_wing_all) & (Y < y_exit + 0.22) & (Y > y_exit - 5.80)
        sc = np.where(plume_zone, np.exp(-((dx_e / sig_x) ** 2)) * trail * turb * 0.74, 0.0)
        sh = np.where(plume_zone, np.exp(-((dx_e / (sig_x * 1.85)) ** 2)) * trail * (0.68 + 0.32 * n_broad) * 0.46, 0.0)
        sl = np.where(
            plume_zone,
            np.exp(-((dx_e / (sig_x * 0.48)) ** 2))
            * smoothstep(0.0, 0.24, d_aft) * (1.0 - smoothstep(1.25, 3.20, d_aft)) * 0.34,
            0.0,
        )
        np.maximum(soot_core, sc, out=soot_core)
        np.maximum(soot_halo, sh, out=soot_halo)
        np.maximum(soot_lead, sl, out=soot_lead)

    soot_core = np.clip(soot_core, 0.0, 0.76)
    albedo = albedo * (1.0 - soot_halo[:, :, None]) + COL_SOOT_BROWN[None, None, :] * soot_halo[:, :, None]
    albedo = albedo * (1.0 - soot_core[:, :, None]) + COL_SOOT_DARK[None, None, :] * soot_core[:, :, None]
    albedo = albedo * (1.0 - soot_lead[:, :, None]) + COL_SOOT_LEAD[None, None, :] * soot_lead[:, :, None]

    roughness = roughness * (1.0 - soot_core) + np.maximum(roughness, 0.86 + 0.08 * soot_core) * soot_core
    metallic *= 1.0 - 0.80 * soot_core

    # --- B. Jumo 211F-2 Coolant & Oil Seepage Streaks (Chin Radiators, Nacelles & Bola) ---
    oil_streaks = smoothstep(0.50, 0.76, 0.60 * n_stream + 0.40 * n_stream_fine)
    oil_nac = np.where(is_nacelle & (Nz < -0.12) & (nac_dy > 0.40), oil_streaks * 0.58, 0.0)
    oil_bola = np.where((is_fairing | is_fuse) & (Nz < -0.50) & (Y > -4.8) & (Y < 1.2), oil_streaks * 0.34, 0.0)
    oil_w = np.maximum(oil_nac, oil_bola)
    albedo = albedo * (1.0 - oil_w[:, :, None]) + COL_OIL[None, None, :] * oil_w[:, :, None]
    roughness = roughness * (1.0 - oil_w) + 0.25 * oil_w

    # --- C. Crew Wing-Walk Boot Scuffing & Subtle Duralumin Micro-Chipping ---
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
        smoothstep(0.68, 0.80, chip_grain + 0.05 * wear_edge_prox) * chip_cluster * 0.46,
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
    print("[he111-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "he111-h16_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "he111-h16_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "he111-h16_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "he111-h16_camo_ao.png", optimize=True)

    upper_wing = is_wing & (Nz > 0.5) & valid
    night_fuse = is_fuse & (upper_w < 0.1) & valid
    print(
        f"  [stats] upper-wing rough: {roughness[upper_wing].mean():.3f} "
        f"(metallic {metallic[upper_wing].mean():.3f}), "
        f"night-fuse rough: {roughness[night_fuse].mean():.3f}, "
        f"soot max: {soot_core.max():.2f}"
    )
    for fn in (
        "he111-h16_paint_albedo.png",
        "he111-h16_camo_normal.png",
        "he111-h16_camo_orm.png",
        "he111-h16_camo_ao.png",
    ):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_he111_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
