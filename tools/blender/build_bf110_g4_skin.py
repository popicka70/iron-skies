"""4K photoreal PBR surface & paint synthesizer for the Messerschmitt Bf 110 G-4/R6.

100% original procedural textures (Protected ADR-0015; zero external image inputs;
zero swastikas per repository rule).

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`bf110_g4_camo_ao.png`) baked by `build_bf110.py` and writes:

    <texture_dir>/bf110_g4_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/bf110_g4_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/bf110_g4_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/bf110_g4_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity (matching art/aircraft/bf110-g4/scheme.json):
    Messerschmitt Bf 110 G-4/R6 night fighter, W.Nr. 730301, coded D5+RL,
    1./NJG 3, Grove (Karup), Denmark, May 1945 (RAF Museum London 78/AF/954).
    - Overall RLM 76 Lichtblau pale blue-grey base with soft, airbrushed late-war
      NJG night-fighter RLM 75 Grauviolett / RLM 74 Dunkelgrau mottle over upper
      wings, dorsal fuselage, upper flanks, engine nacelles, tailplane & twin fins
    - RLM 02 Grau inner gear bay doors
    - Crisp pure-vector non-mirrored white-outlined black 'D5+RL' Luftwaffe
      Verbandskennzeichen fuselage codes readable left-to-right on BOTH flanks
      (D5 forward of the Balkenkreuz on port, RL forward on starboard)
    - Crisp white-outlined Balkenkreuz on fuselage flanks & all four wing surfaces
    - Crisp non-mirrored '730301' Werknummer on OUTER faces of the twin fins ONLY
      (ZERO tail swastika per repo Luftwaffe rule)
    - Stressed-skin Messerschmitt aluminum panel seams, flush rivet rows, cowling
      & gun-bay latches / Dzus fasteners, subtle oil-canning relief, doped-fabric
      rib stitching on ailerons, elevators & twin rudders
    - Wing-root non-skid walkways, red Luftwaffe "Nicht betreten" boundary lines
      & yellow C3 fuel-filler triangle stencils
    - Dark 30 mm MK 108 & 20 mm MG 151/20 nose-cannon blast scorching along the
      nose cone and gun ports
    - Heavy twin Daimler-Benz DB 605B-1 flame-damper exhaust soot plumes & glossy
      oil/glycol seepage streaks trailing aft over nacelles, radiator baths & wings.

Usage:
    python3 tools/blender/build_bf110_g4_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated May 1945 Luftwaffe 1./NJG 3 Night-Fighter colours (sRGB 0..1)
# ---------------------------------------------------------------------------

COL_RLM76 = np.array([146, 160, 173], dtype=np.float32) / 255.0          # RLM 76 Lichtblau base
COL_RLM76_FADE = np.array([162, 174, 185], dtype=np.float32) / 255.0     # Sun-bleached upper RLM 76
COL_RLM75 = np.array([84, 88, 99], dtype=np.float32) / 255.0             # RLM 75 Grauviolett mottle
COL_RLM74 = np.array([56, 63, 62], dtype=np.float32) / 255.0             # RLM 74 Dunkelgrau mottle
COL_RLM02 = np.array([118, 122, 108], dtype=np.float32) / 255.0          # RLM 02 Grau inner gear doors
COL_WHITE = np.array([232, 232, 226], dtype=np.float32) / 255.0          # Aged Balkenkreuz/outline white
COL_BLACK = np.array([20, 21, 22], dtype=np.float32) / 255.0             # Matte black code & cross core
COL_WALKWAY = np.array([38, 40, 42], dtype=np.float32) / 255.0           # Gritty wing-root walkway
COL_STENCIL_RED = np.array([166, 40, 34], dtype=np.float32) / 255.0      # Luftwaffe "Nicht betreten" red
COL_STENCIL_YELLOW = np.array([218, 176, 44], dtype=np.float32) / 255.0  # C3 fuel triangle yellow
COL_ALCLAD_CHIP = np.array([170, 176, 182], dtype=np.float32) / 255.0    # Exposed dull Duralumin chip
COL_SOOT_DARK = np.array([16, 15, 14], dtype=np.float32) / 255.0         # DB 605B-1 charcoal exhaust soot
COL_SOOT_BROWN = np.array([52, 41, 30], dtype=np.float32) / 255.0        # Warm burnt-carbon exhaust halo
COL_SOOT_LEAD = np.array([96, 90, 80], dtype=np.float32) / 255.0         # C3 leaded-fuel pale exhaust core
COL_GUN_SCORCH = np.array([19, 18, 17], dtype=np.float32) / 255.0        # MK 108 / MG 151 cordite scorch
COL_OIL = np.array([18, 16, 13], dtype=np.float32) / 255.0               # DB 605B oil & glycol seepage
COL_DIRT = np.array([82, 76, 64], dtype=np.float32) / 255.0              # Wing-walk boot scuff dust

# Exact Bf 110 G-4 geometry references matching tools/blender/build_bf110.py
NOSE_Y = 4.00
NACELLE_X = 2.42
NACELLE_FRONT_S = 1.30
NACELLE_FRONT_Y = NOSE_Y - NACELLE_FRONT_S  # +2.70 m
NACELLE_Z = 0.00
FIN_MID_X = 2.28

_WING_X = np.array(
    [0.55, 1.20, 1.80, 2.42, 3.00, 4.00, 5.00, 6.00, 7.00, 7.80, 8.135],
    dtype=np.float32,
)
_WING_LE_Y = np.array(
    [1.595, 1.490, 1.395, 1.330, 1.267, 1.135, 1.000, 0.890, 0.750, 0.640, 0.385],
    dtype=np.float32,
)
_WING_TE_Y = np.array(
    [-1.890, -1.757, -1.663, -1.540, -1.435, -1.273, -1.075, -0.922, -0.732, -0.580, 0.095],
    dtype=np.float32,
)

_TAIL_X = np.array([0.35, 0.80, 1.30, 1.80, 2.20, 2.33], dtype=np.float32)
_TAIL_LE_Y = np.array([-6.470, -6.525, -6.577, -6.633, -6.693, -6.740], dtype=np.float32)
_TAIL_TE_Y = np.array([-7.920, -7.910, -7.895, -7.870, -7.553, -7.555], dtype=np.float32)

_FIN_Z = np.array([0.55, 0.645, 0.785, 0.925, 1.065, 1.205, 1.345, 1.485, 1.525], dtype=np.float32)
_FIN_LE_Y = np.array([-6.78, -6.78, -6.82, -6.86, -6.91, -6.99, -7.09, -7.30, -7.46], dtype=np.float32)
_FIN_TE_Y = np.array([-7.99, -7.99, -7.99, -7.96, -7.93, -7.89, -7.82, -7.67, -7.55], dtype=np.float32)


# ---------------------------------------------------------------------------
# Fast deterministic 3D smooth value noise & 2D sampling utilities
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


def wing_le_te(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    le_y = np.interp(abs_x, _WING_X, _WING_LE_Y).astype(np.float32)
    te_y = np.interp(abs_x, _WING_X, _WING_TE_Y).astype(np.float32)
    return le_y, te_y


def tail_le_te(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    le_y = np.interp(abs_x, _TAIL_X, _TAIL_LE_Y).astype(np.float32)
    te_y = np.interp(abs_x, _TAIL_X, _TAIL_TE_Y).astype(np.float32)
    return le_y, te_y


def fin_le_te(z: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    le_y = np.interp(z, _FIN_Z, _FIN_LE_Y).astype(np.float32)
    te_y = np.interp(z, _FIN_Z, _FIN_TE_Y).astype(np.float32)
    return le_y, te_y


# ---------------------------------------------------------------------------
# Pure-Vector Luftwaffe Wartime Block Characters (D, 5, R, L, 7, 3, 0, 1)
# & Analytical Anti-Aliased Balkenkreuz
# ---------------------------------------------------------------------------


def draw_luftwaffe_glyph(
    draw: ImageDraw.ImageDraw, ch: str, x0: float, y0: float, w: float, h: float, stroke: float, fill: int = 255
) -> None:
    """Draw a crisp WW2 Luftwaffe DIN/Verbandskennzeichen angular block character."""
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

    if ch == "D":
        # Angular chamfered Luftwaffe block 'D'
        poly([
            (x0, y0), (x1 - c * 1.15, y0), (x1, y0 + c * 1.15),
            (x1, y1 - c * 1.15), (x1 - c * 1.15, y1), (x0, y1),
        ])
        draw.polygon([
            (x0 + s, y0 + s), (x1 - s - c * 0.55, y0 + s),
            (x1 - s, y0 + s + c * 0.55), (x1 - s, y1 - s - c * 0.55),
            (x1 - s - c * 0.55, y1 - s), (x0 + s, y1 - s),
        ], fill=0)
    elif ch == "R":
        # Angular chamfered Luftwaffe block 'R' with sturdy diagonal right leg
        rect(x0, y0, x0 + s, y1)
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c),
            (x1, ym + s * 0.25 - c), (x1 - c, ym + s * 0.25), (x0, ym + s * 0.25),
        ])
        draw.polygon([
            (x0 + s, y0 + s), (x1 - s - c * 0.40, y0 + s),
            (x1 - s, y0 + s + c * 0.40), (x1 - s, ym - s * 0.48 - c * 0.25),
            (x1 - s - c * 0.40, ym - s * 0.48), (x0 + s, ym - s * 0.48),
        ], fill=0)
        poly([
            (x0 + w * 0.46, ym + s * 0.05),
            (x0 + w * 0.46 + s * 1.08, ym + s * 0.05),
            (x1, y1),
            (x1 - s * 1.10, y1),
        ])
    elif ch == "L":
        rect(x0, y0, x0 + s, y1)
        rect(x0, y1 - s, x1, y1)
    elif ch == "5":
        poly([
            (x0, y0), (x1, y0), (x1, y0 + s), (x0 + s, y0 + s),
            (x0 + s, ym - s * 0.50), (x1 - c, ym - s * 0.50), (x1, ym - s * 0.50 + c),
            (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c),
            (x0, y1 - h * 0.24), (x0 + s, y1 - h * 0.24), (x0 + s, y1 - s),
            (x1 - s, y1 - s), (x1 - s, ym + s * 0.44), (x0, ym + s * 0.44),
        ])
    elif ch == "7":
        rect(x0, y0, x1, y0 + s)
        poly([
            (x1 - s * 1.05, y0 + s * 0.50), (x1, y0 + s * 0.50),
            (x0 + w * 0.40 + s * 0.55, y1), (x0 + w * 0.40 - s * 0.55, y1),
        ])
    elif ch == "3":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.45),
            (x1 - c * 0.55, ym), (x1, ym + c * 0.45), (x1, y1 - c), (x1 - c, y1),
            (x0 + c, y1), (x0, y1 - c), (x0, y1 - h * 0.24), (x0 + s, y1 - h * 0.24),
            (x0 + s, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.45),
            (x0 + w * 0.30, ym + s * 0.45), (x0 + w * 0.30, ym - s * 0.45),
            (x1 - s, ym - s * 0.45), (x1 - s, y0 + s), (x0 + s, y0 + s),
            (x0 + s, y0 + h * 0.24), (x0, y0 + h * 0.24), (x0, y0 + c),
        ])
    elif ch == "0":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.polygon([
            (x0 + s + c * 0.30, y0 + s), (x1 - s - c * 0.30, y0 + s),
            (x1 - s, y0 + s + c * 0.30), (x1 - s, y1 - s - c * 0.30),
            (x1 - s - c * 0.30, y1 - s), (x0 + s + c * 0.30, y1 - s),
            (x0 + s, y1 - s - c * 0.30), (x0 + s, y0 + s + c * 0.30),
        ], fill=0)
    elif ch == "1":
        stem_x0 = x0 + w * 0.42
        stem_x1 = stem_x0 + s * 1.05
        rect(stem_x0, y0, stem_x1, y1)
        poly([
            (stem_x0, y0),
            (stem_x0 + s * 0.25, y0),
            (stem_x0 + s * 0.25, y0 + s * 0.95),
            (x0 + w * 0.14, y0 + h * 0.24 + s * 0.65),
            (x0 + w * 0.10, y0 + h * 0.24),
        ])
    elif ch == "N":
        rect(x0, y0, x0 + s, y1)
        rect(x1 - s, y0, x1, y1)
        poly([(x0, y0), (x0 + s * 1.05, y0), (x1, y1), (x1 - s * 1.05, y1)])
    elif ch == "I":
        rect(xm - s * 0.5, y0, xm + s * 0.5, y1)
    elif ch == "C":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y0 + h * 0.28),
            (x1 - s, y0 + h * 0.28), (x1 - s, y0 + s), (x0 + s, y0 + s),
            (x0 + s, y1 - s), (x1 - s, y1 - s), (x1 - s, y1 - h * 0.28),
            (x1, y1 - h * 0.28), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1),
            (x0, y1 - c), (x0, y0 + c),
        ])
    elif ch == "H":
        rect(x0, y0, x0 + s, y1)
        rect(x1 - s, y0, x1, y1)
        rect(x0, ym - s * 0.5, x1, ym + s * 0.5)
    elif ch == "T":
        rect(x0, y0, x1, y0 + s)
        rect(xm - s * 0.5, y0, xm + s * 0.5, y1)
    elif ch == "B":
        rect(x0, y0, x0 + s, y1)
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.4),
            (x1 - c * 0.5, ym), (x1, ym + c * 0.4), (x1, y1 - c), (x1 - c, y1), (x0, y1),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.45], fill=0)
        draw.rectangle([x0 + s, ym + s * 0.45, x1 - s, y1 - s], fill=0)
    elif ch == "E":
        rect(x0, y0, x0 + s, y1)
        rect(x0, y0, x1, y0 + s)
        rect(x0, ym - s * 0.45, x1 - w * 0.14, ym + s * 0.45)
        rect(x0, y1 - s, x1, y1)


def rasterize_luftwaffe_string(
    text: str,
    u_centers_m: list[float],
    v_center_m: float,
    height_m: float,
    width_m: float,
    stroke_m: float,
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 260,
    mirror_u: bool = False,
    outline_m: float = 0.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Rasterize crisp Luftwaffe characters into (core_mask, outline_mask) in [0, 1]."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)

    gw = int(round(width_m * ppm))
    gh = int(round(height_m * ppm))
    gs = max(2, int(round(stroke_m * ppm)))
    pad = max(12, int(round(outline_m * ppm * 2.5)) + 6)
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

    if outline_m > 0.0:
        dil_r = max(3, int(round(outline_m * ppm)) * 2 + 1)
        out_img = img.filter(ImageFilter.MaxFilter(dil_r)).filter(ImageFilter.GaussianBlur(0.85))
        outline = np.asarray(out_img, dtype=np.float32) / 255.0
    else:
        outline = np.zeros((H, W), dtype=np.float32)

    core_img = img.filter(ImageFilter.GaussianBlur(0.65))
    core = np.asarray(core_img, dtype=np.float32) / 255.0
    return core, outline


def balkenkreuz_masks(
    du: np.ndarray,
    dv: np.ndarray,
    outer_half: float,
    white_arm_half: float,
    inner_half: float,
    black_arm_half: float,
    aa: float = 0.005,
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
# Main 4K Photoreal Luftwaffe 1./NJG 3 Bf 110 G-4/R6 (730301, D5+RL) Pipeline
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, texture_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("[bf110-skin] Loading 4K geometry buffers & 2K Cycles AO...")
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
    Nz = nrm[..., 2]
    del pos, nrm

    ao_path = cache / "ao_raw.png"
    if not ao_path.exists():
        ao_path = out / "bf110_g4_camo_ao.png"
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
    print("[bf110-skin] Generating deterministic 3D paint grain, NJG mottle & airflow noise...")
    n_broad = value_noise_3d(X, Y, Z, 0.95, 7303)
    n_mid = value_noise_3d(X, Y, Z, 4.1, 3011)
    n_fine = value_noise_3d(X, Y, Z, 16.0, 1104)
    n_micro = value_noise_3d(X, Y, Z, 50.0, 6051)
    n_stream = value_noise_3d(X * 2.5, Y * 0.24, Z * 2.5, 2.3, 2201)
    n_stream_fine = value_noise_3d(X * 5.6, Y * 0.50, Z * 5.6, 4.8, 2202)

    # Multi-scale organic airbrush mottle fields (RLM 75 Grauviolett & RLM 74 Dunkelgrau)
    # Domain-warped 3D cellular/cloud noise so spray spots wrap seamlessly across wing/nacelle/fuselage curves!
    wx = X + 0.14 * (n_broad - 0.5)
    wy = Y + 0.14 * (n_mid - 0.5)
    wz = Z + 0.10 * (n_broad - 0.5)
    m75_a = value_noise_3d(wx, wy, wz, 2.35, 7501)
    m75_b = value_noise_3d(wx * 1.25 + 3.1, wy * 0.92 - 1.7, wz * 1.15, 4.30, 7502)
    m75_field = 0.62 * m75_a + 0.38 * m75_b

    m74_a = value_noise_3d(wx - 2.4, wy + 1.9, wz, 3.10, 7401)
    m74_b = value_noise_3d(wx * 1.15, wy * 1.10 + 4.3, wz * 1.30, 5.80, 7402)
    m74_field = 0.58 * m74_a + 0.42 * m74_b
    del wx, wy, wz, m75_a, m75_b, m74_a, m74_b

    # Part tag map matching build_bf110.py:
    # 0 = Fuselage, 1 = Fixed Wing, 2 = Engine Nacelles / Scoops / Radiators,
    # 3 = Horizontal Tailplane, 4 = Twin Vertical Fins,
    # 5 = Control Surfaces (Ailerons, Flaps, Elevators, Twin Rudders),
    # 6 = Gear Bay Doors & Wing-Root Fairings
    is_fuse = (tag == 0)
    is_wing = (tag == 1)
    is_nacelle = (tag == 2)
    is_tailplane = (tag == 3)
    is_fin = (tag == 4)
    is_ctrl = (tag == 5)
    is_bay_door = (tag == 6)

    is_wing_ctrl = is_ctrl & (Y > -4.0)
    is_aileron = is_wing_ctrl & (absX > 4.40)
    is_flap = is_wing_ctrl & (absX <= 4.40)
    is_rudder = is_ctrl & (Y <= -4.0) & (absX > 2.05)
    is_elevator = is_ctrl & (Y <= -4.0) & (~is_rudder)
    is_fin_all = is_fin | is_rudder
    is_wing_all = is_wing | is_wing_ctrl
    is_fabric = is_aileron | is_elevator | is_rudder

    le_y, te_y = wing_le_te(absX)
    chord = np.maximum(le_y - te_y, 0.25)
    c_frac = np.clip((le_y - Y) / chord, 0.0, 1.0)

    tle_y, tte_y = tail_le_te(absX)
    t_chord = np.maximum(tle_y - tte_y, 0.22)
    tc_frac = np.clip((tle_y - Y) / t_chord, 0.0, 1.0)

    fle_y, fte_y = fin_le_te(Z)
    f_chord = np.maximum(fle_y - fte_y, 0.20)
    fc_frac = np.clip((fle_y - Y) / f_chord, 0.0, 1.0)

    nac_dx = absX - NACELLE_X
    nac_dz = Z - NACELLE_Z
    nac_dy = NACELLE_FRONT_Y - Y  # positive moving aft from cowl front
    nac_ang = np.arctan2(nac_dz, nac_dx)

    # =========================================================================
    # 2. LUFTWAFFE NIGHT-FIGHTER RLM 76 + SPRAYED RLM 75/74 MOTTLE CAMOUFLAGE
    # =========================================================================
    print("[bf110-skin] Synthesizing RLM 76 Lichtblau base & soft RLM 74/75 NJG mottle...")

    # Messerschmitt stressed-skin panel grid for authentic panel-to-panel tone & sheen variation
    fuse_y_stops = np.array(
        [-7.50, -6.70, -5.80, -4.80, -3.80, -2.80, -1.80, -0.90, 0.00, 0.90, 1.70, 2.25, 2.70, 3.15, 3.60],
        dtype=np.float32,
    )
    fuse_z_stops = np.array([-0.26, 0.14, 0.50], dtype=np.float32)
    fuse_y_bins = np.searchsorted(fuse_y_stops, Y).astype(np.int32)
    fuse_z_bins = np.searchsorted(fuse_z_stops, Z).astype(np.int32)

    wing_x_stops = np.array(
        [0.95, 1.65, 2.42, 3.25, 4.15, 5.05, 5.95, 6.85, 7.65],
        dtype=np.float32,
    )
    wing_x_bins = np.searchsorted(wing_x_stops, absX).astype(np.int32)
    wing_c_bins = np.searchsorted(np.array([0.24, 0.54, 0.78], dtype=np.float32), c_frac).astype(np.int32)

    nac_y_stops = np.array([0.36, 0.98, 1.65, 2.45, 3.30, 3.95], dtype=np.float32)
    nac_y_bins = np.searchsorted(nac_y_stops, nac_dy).astype(np.int32)
    nac_ang_bins = np.floor(((nac_ang + math.pi) / math.tau) * 6.0).astype(np.int32)

    fin_z_stops = np.array([0.78, 1.05, 1.32], dtype=np.float32)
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
    panel_hash2 = (((panel_id + 31) * 214013 + 2531011) & 0x7FFF).astype(np.float32) / 32767.0

    # Overall RLM 76 Lichtblau base with panel tone & fine operational paint grain
    panel_tone = 0.962 + 0.076 * panel_hash
    paint_grain = (
        0.97
        + 0.056 * (n_broad - 0.5)
        + 0.036 * (n_mid - 0.5)
        + 0.020 * (n_fine - 0.5)
        + 0.012 * (n_micro - 0.5)
    )
    sun_fade = np.clip(Nz, 0.0, 1.0) * (0.10 + 0.18 * n_broad)
    rlm76_base = (
        COL_RLM76[None, None, :] * (1.0 - sun_fade[:, :, None])
        + COL_RLM76_FADE[None, None, :] * sun_fade[:, :, None]
    ) * (panel_tone * paint_grain)[:, :, None]

    # Upper-surface envelope for NJG RLM 75 / 74 soft sprayed mottle (undersides remain clean RLM 76)
    # Fuselage: dense over dorsal spine & upper flanks, tapering softly down around Z = 0.18..0.46 m
    fuse_mottle_env = smoothstep(0.14, 0.52, Z + 0.05 * (n_broad - 0.5)) * smoothstep(-0.35, 0.05, Nz)
    # Wings & tailplane: upper surfaces only (clean RLM 76 undersides!)
    wing_mottle_env = smoothstep(-0.04, 0.24, Nz) * (0.88 + 0.12 * smoothstep(7.8, 3.0, absX))
    tail_mottle_env = smoothstep(-0.04, 0.24, Nz)
    # Nacelles: upper cowling crown & upper cheeks, fading above exhaust/chin line
    nac_mottle_env = smoothstep(-0.10, 0.28, nac_dz) * smoothstep(-0.22, 0.12, Nz)
    # Twin vertical fins: upper & mid faces (fading slightly at very bottom root)
    fin_mottle_env = smoothstep(0.56, 0.88, Z) * 0.92

    mottle_env = np.where(
        is_fuse,
        fuse_mottle_env,
        np.where(
            is_nacelle,
            nac_mottle_env,
            np.where(
                is_fin_all,
                fin_mottle_env,
                np.where(
                    is_tailplane | is_elevator,
                    tail_mottle_env,
                    np.where(is_bay_door, 0.0, wing_mottle_env),
                ),
            ),
        ),
    ).astype(np.float32)

    # Soft airbrushed RLM 75 Grauviolett cloud patches + darker RLM 74 Dunkelgrau mottle spots
    # Slightly denser over dorsal spine & inner wing, sparser & lighter down the flanks (matching scheme.json)
    m75_w = smoothstep(0.46, 0.67, m75_field) * mottle_env * 0.72
    m74_w = smoothstep(0.55, 0.76, m74_field) * mottle_env * 0.58
    # Extra soft RLM 75 shading right along the dorsal spine & upper fin caps
    spine_boost = np.where(is_fuse & (Nz > 0.55), 0.16 * smoothstep(0.38, 0.62, m75_field), 0.0)
    m75_w = np.clip(m75_w + spine_boost, 0.0, 0.80)

    col75 = COL_RLM75[None, None, :] * (panel_tone * paint_grain)[:, :, None]
    col74 = COL_RLM74[None, None, :] * (panel_tone * paint_grain)[:, :, None]

    albedo = rlm76_base * (1.0 - m75_w[:, :, None]) + col75 * m75_w[:, :, None]
    albedo = albedo * (1.0 - m74_w[:, :, None]) + col74 * m74_w[:, :, None]
    del rlm76_base, col75, col74, m75_field, m74_field, spine_boost

    # Inner faces of main gear bay doors painted RLM 02 Grau primer; outer faces stay RLM 76
    inner_door = is_bay_door & ((X * Nx) < 0.0)
    door_col = COL_RLM02[None, None, :] * (0.94 + 0.10 * (n_mid[:, :, None] - 0.5))
    albedo = np.where(inner_door[:, :, None], door_col, albedo)
    del door_col

    # Subtle doped-fabric tonal warmth on ailerons, elevators & twin rudders
    albedo = np.where(is_fabric[:, :, None], albedo * (0.965 + 0.045 * n_mid[:, :, None]), albedo)

    # =========================================================================
    # 3. 1./NJG 3 (W.NR. 730301, D5+RL) 4K MARKINGS, BALKENKREUZ & STENCILS
    # =========================================================================
    print("[bf110-skin] Painting Balkenkreuz, non-mirrored D5+RL codes, outer-fin 730301 & stencils...")

    mark_grain = 0.94 + 0.10 * (n_mid[:, :, None] - 0.5) + 0.04 * (n_fine[:, :, None] - 0.5)

    # --- A. Wing Balkenkreuz (Upper & Lower Wings at |X| = 5.50, Y = +0.11 m, matching scheme.json!) ---
    in_wing_cross = is_wing_all & (np.abs(Nz) > 0.45) & (absX > 4.70) & (absX < 6.30) & (Y > -0.60) & (Y < 0.85)
    bk_w_wing, bk_b_wing = balkenkreuz_masks(
        absX - 5.50, Y - 0.11,
        outer_half=0.36, white_arm_half=0.080,
        inner_half=0.27, black_arm_half=0.042,
        aa=0.005,
    )
    bk_w_wing = np.where(in_wing_cross, bk_w_wing, 0.0)
    bk_b_wing = np.where(in_wing_cross, bk_b_wing, 0.0)

    # --- B. Fuselage Balkenkreuz (Port & Starboard Flanks at Y = -3.60, Z = +0.36 m) ---
    fuse_flank_bk = is_fuse & (absX > 0.18) & (np.abs(Nx) > 0.42) & (Y > -4.25) & (Y < -2.95) & (Z > -0.05) & (Z < 0.78)
    bk_w_fuse, bk_b_fuse = balkenkreuz_masks(
        Y - (-3.60), Z - 0.36,
        outer_half=0.31, white_arm_half=0.095,
        inner_half=0.24, black_arm_half=0.055,
        aa=0.004,
    )
    bk_w_fuse = np.where(fuse_flank_bk, bk_w_fuse, 0.0)
    bk_b_fuse = np.where(fuse_flank_bk, bk_b_fuse, 0.0)

    # --- C. Non-Mirrored White-Outlined Black 'D5+RL' Fuselage Codes ---
    # Port (-X, Nx < 0): nose (+Y) is on the LEFT, tail (-Y) is on the RIGHT.
    #   Left-to-right reads: 'D5' (forward of cross: D at -2.18, 5 at -2.54) + [cross at -3.60] + 'RL' (aft: R at -4.66, L at -5.02)
    #   with mirror_u = True!
    # Starboard (+X, Nx > 0): tail (-Y) is on the LEFT, nose (+Y) is on the RIGHT.
    #   Left-to-right reads: 'D5' (aft of cross: D at -5.02, 5 at -4.66) + [cross at -3.60] + 'RL' (forward: R at -2.54, L at -2.18)
    #   with mirror_u = False!
    fuse_stbd_code = is_fuse & (X > 0.16) & (Nx > 0.42) & (Y > -5.65) & (Y < -1.75) & (Z > -0.02) & (Z < 0.74)
    fuse_port_code = is_fuse & (X < -0.16) & (Nx < -0.42) & (Y > -5.65) & (Y < -1.75) & (Z > -0.02) & (Z < 0.74)
    code_u_range = (-5.65, -1.75)
    code_v_range = (-0.02, 0.74)

    c_d5_s, o_d5_s = rasterize_luftwaffe_string(
        "D5", [-5.00, -4.64], 0.36, 0.36, 0.24, 0.062,
        code_u_range, code_v_range, ppm=280, mirror_u=False, outline_m=0.011,
    )
    c_rl_s, o_rl_s = rasterize_luftwaffe_string(
        "RL", [-2.56, -2.20], 0.36, 0.36, 0.24, 0.062,
        code_u_range, code_v_range, ppm=280, mirror_u=False, outline_m=0.011,
    )
    c_d5_p, o_d5_p = rasterize_luftwaffe_string(
        "D5", [-2.20, -2.56], 0.36, 0.36, 0.24, 0.062,
        code_u_range, code_v_range, ppm=280, mirror_u=True, outline_m=0.011,
    )
    c_rl_p, o_rl_p = rasterize_luftwaffe_string(
        "RL", [-4.64, -5.00], 0.36, 0.36, 0.24, 0.062,
        code_u_range, code_v_range, ppm=280, mirror_u=True, outline_m=0.011,
    )

    codes_black = np.maximum.reduce([
        np.where(fuse_stbd_code, sample_2d(c_d5_s, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_stbd_code, sample_2d(c_rl_s, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_port_code, sample_2d(c_d5_p, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_port_code, sample_2d(c_rl_p, Y, Z, code_u_range, code_v_range), 0.0),
    ])
    codes_white_out = np.maximum.reduce([
        np.where(fuse_stbd_code, sample_2d(o_d5_s, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_stbd_code, sample_2d(o_rl_s, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_port_code, sample_2d(o_d5_p, Y, Z, code_u_range, code_v_range), 0.0),
        np.where(fuse_port_code, sample_2d(o_rl_p, Y, Z, code_u_range, code_v_range), 0.0),
    ])
    del c_d5_s, o_d5_s, c_rl_s, o_rl_s, c_d5_p, o_d5_p, c_rl_p, o_rl_p

    # --- D. Non-Mirrored Werknummer '730301' on OUTER Twin Fin Faces ONLY (NO Swastika!) ---
    fin_outer_stbd = is_fin_all & (X > 2.05) & (Nx > 0.35) & (Z > 0.72) & (Z < 1.38)
    fin_outer_port = is_fin_all & (X < -2.05) & (Nx < -0.35) & (Z > 0.72) & (Z < 1.38)
    fin_u_range = (-7.95, -6.78)
    fin_v_range = (0.72, 1.38)

    # Centered strictly inside fixed fin chord [-7.626, -6.869] at Z=0.96 with >9 cm margin both ends
    wnr_ys_stbd = [-7.50, -7.415, -7.33, -7.245, -7.16, -7.075]
    wnr_ys_port = list(reversed(wnr_ys_stbd))
    wnr_s, _ = rasterize_luftwaffe_string(
        "730301", wnr_ys_stbd, 0.96, 0.118, 0.064, 0.018,
        fin_u_range, fin_v_range, ppm=340, mirror_u=False, outline_m=0.0,
    )
    wnr_p, _ = rasterize_luftwaffe_string(
        "730301", wnr_ys_port, 0.96, 0.118, 0.064, 0.018,
        fin_u_range, fin_v_range, ppm=340, mirror_u=True, outline_m=0.0,
    )
    fin_wnr_black = np.maximum(
        np.where(fin_outer_stbd, sample_2d(wnr_s, Y, Z, fin_u_range, fin_v_range), 0.0),
        np.where(fin_outer_port, sample_2d(wnr_p, Y, Z, fin_u_range, fin_v_range), 0.0),
    )
    del wnr_s, wnr_p

    # --- E. Upper Wing-Root Walkways, Red Luftwaffe "NICHT BETRETEN" Stencils & Yellow C3 Fuel Triangles ---
    wing_walk_m = np.where(
        is_wing & (Nz > 0.45) & (absX > 0.62) & (absX < 1.48) & (c_frac > 0.24) & (c_frac < 0.72),
        smoothstep(0.62, 0.66, absX) * smoothstep(1.48, 1.44, absX)
        * smoothstep(0.24, 0.26, c_frac) * smoothstep(0.72, 0.70, c_frac),
        0.0,
    )
    # Red "Nicht betreten" boundary lines along flap/aileron hinge & walkway border (clear of Balkenkreuz)
    not_cross_x = (absX < 5.00) | (absX > 6.00)
    dash_x = np.sin(absX * 36.0) > -0.25
    walk_red_line = np.where(
        is_wing_all & (Nz > 0.45) & (absX > 0.62) & (absX < 7.35) & not_cross_x & (
            ((np.abs(c_frac - 0.765) < 0.008) & dash_x)
            | ((np.abs(absX - 1.50) < 0.018) & (c_frac > 0.24) & (c_frac < 0.765))
        ),
        0.86,
        0.0,
    )
    # Subtle red "NICHT" warning stencil on inboard wing trailing edge
    ns_u_r = (0.72, 1.62)
    ns_u_l = (-1.62, -0.72)
    ns_v = (-1.45, -0.75)
    ns_r, _ = rasterize_luftwaffe_string(
        "NICHT", [0.88 + i * 0.115 for i in range(5)], -1.08,
        0.095, 0.068, 0.018, ns_u_r, ns_v, ppm=240, mirror_u=False,
    )
    ns_l, _ = rasterize_luftwaffe_string(
        "NICHT", [-1.46 + i * 0.115 for i in range(5)], -1.08,
        0.095, 0.068, 0.018, ns_u_l, ns_v, ppm=240, mirror_u=False,
    )
    walk_red_line = np.maximum.reduce([
        walk_red_line,
        np.where(is_wing_all & (Nz > 0.45) & (X > 0.72) & (X < 1.62), sample_2d(ns_r, X, Y, ns_u_r, ns_v) * 0.85, 0.0),
        np.where(is_wing_all & (Nz > 0.45) & (X < -0.72) & (X > -1.62), sample_2d(ns_l, X, Y, ns_u_l, ns_v) * 0.85, 0.0),
    ])
    del ns_r, ns_l

    # Yellow Luftwaffe C3 fuel-filler triangles on upper wings (inboard & outboard of nacelles)
    fuel_tri = np.zeros((H, W), dtype=np.float32)
    for fx, cf_f in ((1.22, 0.34), (3.45, 0.32)):
        le_f, te_f = wing_le_te(np.array(fx, dtype=np.float32))
        fy = float(le_f - cf_f * (le_f - te_f))
        du_f = absX - fx
        dv_f = Y - fy
        # Inverted equilateral triangle pointing aft (-Y)
        s_tri = 0.075
        in_tri = (
            smoothstep(s_tri * 0.58 + 0.004, s_tri * 0.58 - 0.004, dv_f)
            * smoothstep(-s_tri * 0.65 - 0.004, -s_tri * 0.65 + 0.004, dv_f)
            * smoothstep(0.004, -0.004, np.abs(du_f) - (dv_f + s_tri * 0.65) * 0.58)
        )
        fuel_tri = np.maximum(fuel_tri, np.where(is_wing & (Nz > 0.45), in_tri, 0.0))

    # Composite all Luftwaffe markings onto albedo
    white_all = np.maximum.reduce([bk_w_wing, bk_w_fuse, codes_white_out])
    black_all = np.maximum.reduce([bk_b_wing, bk_b_fuse, codes_black, fin_wnr_black])

    albedo = albedo * (1.0 - white_all[:, :, None]) + (COL_WHITE[None, None, :] * mark_grain) * white_all[:, :, None]
    albedo = albedo * (1.0 - black_all[:, :, None]) + (COL_BLACK[None, None, :] * mark_grain) * black_all[:, :, None]

    walk_col = albedo * 0.56 + COL_WALKWAY[None, None, :] * (0.40 + 0.14 * n_fine[:, :, None])
    albedo = albedo * (1.0 - wing_walk_m[:, :, None]) + walk_col * wing_walk_m[:, :, None]
    albedo = albedo * (1.0 - walk_red_line[:, :, None]) + COL_STENCIL_RED[None, None, :] * walk_red_line[:, :, None]
    albedo = albedo * (1.0 - fuel_tri[:, :, None]) + COL_STENCIL_YELLOW[None, None, :] * fuel_tri[:, :, None]

    marking_mask = np.clip(white_all + black_all + walk_red_line + fuel_tri, 0.0, 1.0)
    del bk_w_wing, bk_b_wing, bk_w_fuse, bk_b_fuse, codes_black, codes_white_out, fin_wnr_black
    del white_all, black_all

    # =========================================================================
    # 4. 4K PHYSICAL RELIEF: FLUSH PANEL SEAMS, RIVETS, FABRIC RIBS & LATCHES
    # =========================================================================
    print("[bf110-skin] Synthesizing 4K Messerschmitt panel seams, rivets, Dzus & fabric ribs...")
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
        ew = 0.48 if fy > 2.2 else 0.20
        add_groove(np.abs(Y - float(fy)), is_fuse, 0.0032, 0.44, 0.26, edge_wear=ew)
    for fz in fuse_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fuse & (Y > -7.6) & (Y < 3.7), 0.0030, 0.34, 0.20, edge_wear=0.20)

    # Hinged nose cannon-bay upper & flank access doors (MK 108 & MG 151/20 bay: Y in [2.95, 3.82])
    nb_d = np.minimum(
        np.minimum(np.abs(Y - 2.95), np.abs(Y - 3.78)) + np.where(absX <= 0.34, 0.0, 1.0),
        np.abs(absX - 0.34) + np.where((Y >= 2.95) & (Y <= 3.78), 0.0, 1.0),
    )
    add_groove(nb_d, is_fuse & (Nz > 0.30), 0.0038, 0.56, 0.36, edge_wear=0.60)
    ns_d = np.minimum(
        np.minimum(np.abs(Y - 2.85), np.abs(Y - 3.68)) + np.where((Z >= -0.32) & (Z <= 0.34), 0.0, 1.0),
        np.minimum(np.abs(Z - (-0.32)), np.abs(Z - 0.34)) + np.where((Y >= 2.85) & (Y <= 3.68), 0.0, 1.0),
    )
    add_groove(ns_d, is_fuse & (np.abs(Nx) > 0.38), 0.0036, 0.50, 0.32, edge_wear=0.52)

    # Wing main spars (24%, 54%, 78% chord), outer-wing splice & rib seams
    for cf_s, dep in ((0.24, 0.46), (0.54, 0.38), (0.78, 0.52)):
        add_groove(np.abs(c_frac - cf_s) * chord, is_wing_all & (absX > 0.62) & (absX < 7.95), 0.0035, dep, 0.28, edge_wear=0.26)
    add_groove(np.abs(absX - 3.25), is_wing_all & (c_frac > 0.05) & (c_frac < 0.95), 0.0046, 0.52, 0.34, edge_wear=0.42)
    for wx in wing_x_stops:
        add_groove(np.abs(absX - float(wx)), is_wing_all & (c_frac > 0.06) & (c_frac < 0.95), 0.0032, 0.36, 0.22, edge_wear=0.20)

    # Under-wing fuel tank & control inspection hatches
    for ax0, ax1 in ((0.95, 1.55), (3.45, 4.15), (5.35, 6.05)):
        wd = np.minimum(
            np.minimum(np.abs(absX - ax0), np.abs(absX - ax1)) + np.where((c_frac >= 0.26) & (c_frac <= 0.56), 0.0, 1.0),
            np.minimum(np.abs(c_frac - 0.26) * chord, np.abs(c_frac - 0.56) * chord)
            + np.where((absX >= ax0) & (absX <= ax1), 0.0, 1.0),
        )
        add_groove(wd, is_wing & (Nz < -0.45), 0.0034, 0.44, 0.30, edge_wear=0.35)

    # Daimler-Benz DB 605B-1 cowling seams, top hinged hood & quick-release cowl latches
    for ny_st in nac_y_stops:
        ew = 0.72 if ny_st < 1.75 else 0.26
        add_groove(np.abs(nac_dy - float(ny_st)), is_nacelle, 0.0036, 0.54, 0.36, edge_wear=ew)
    for n_ang in (-2.2, -1.0, 0.0, 1.0, 2.2):
        ang_d = np.abs(((nac_ang - n_ang + math.pi) % math.tau) - math.pi) * 0.48
        add_groove(ang_d, is_nacelle & (nac_dy > 0.10) & (nac_dy < 3.90), 0.0032, 0.42, 0.26, edge_wear=0.34)

    dzus_ang_mod = np.abs(((nac_ang * 0.48 + 0.048) % 0.096) - 0.048)
    dzus_d = np.minimum(
        np.hypot(np.abs(nac_dy - 0.36), dzus_ang_mod),
        np.hypot(np.abs(nac_dy - 0.98), dzus_ang_mod),
    )
    dzus_ring = np.where(is_nacelle & (nac_dy < 1.30), np.exp(-((dzus_d - 0.0085) / 0.0028) ** 2), 0.0)
    dzus_ctr = np.where(is_nacelle & (nac_dy < 1.30), 1.0 - smoothstep(0.0052, 0.0090, dzus_d), 0.0)
    height[:] -= dzus_ring * 0.42
    height[:] += dzus_ctr * 0.14
    cavity[:] *= 1.0 - dzus_ring * 0.32

    # Horizontal tailplane, twin vertical fins & rudders panel seams + trim tab outline
    for tx in (0.85, 1.45, 2.00):
        add_groove(np.abs(absX - tx), is_tailplane | is_elevator, 0.0032, 0.36, 0.22)
    add_groove(np.abs(tc_frac - 0.36) * t_chord, is_tailplane, 0.0032, 0.38, 0.24)
    for fz in fin_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fin_all, 0.0030, 0.36, 0.22)
    add_groove(np.abs(fc_frac - 0.42) * f_chord, is_fin, 0.0030, 0.38, 0.24)
    # Rudder trim tabs on both twin rudders
    rt_d = np.minimum(
        np.minimum(np.abs(Z - 0.78), np.abs(Z - 1.18)) + np.where(Y < -7.70, 0.0, 1.0),
        np.abs(Y - (-7.74)) + np.where((Z >= 0.78) & (Z <= 1.18), 0.0, 1.0),
    )
    add_groove(rt_d, is_rudder, 0.0032, 0.44, 0.30)

    # Doped-fabric rib-stitching scallops on ailerons, elevators & twin rudders
    rib_wing = np.cos(absX * 28.0) * 0.088
    rib_tail = np.cos(absX * 30.0) * 0.082
    rib_rudd = np.cos(Z * 30.0) * 0.082
    height[:] += np.where(is_aileron, rib_wing, 0.0)
    height[:] += np.where(is_elevator, rib_tail, 0.0)
    height[:] += np.where(is_rudder, rib_rudd, 0.0)

    # Flush-riveted Messerschmitt stressed-skin rivet rows
    riv_y = np.abs(((Y + 0.036) % 0.072) - 0.036)
    riv_x = np.abs(((absX + 0.040) % 0.080) - 0.040)

    riv_fuse_d = np.full((H, W), 1.0, dtype=np.float32)
    for rz in fuse_z_stops:
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Z - float(rz)) - 0.017, riv_y))
    riv_fuse = np.where(is_fuse, 1.0 - smoothstep(0.0036, 0.0068, riv_fuse_d), 0.0)

    riv_wing_d = np.minimum(
        np.hypot(np.abs((c_frac - 0.24) * chord) - 0.018, riv_x),
        np.hypot(np.abs((c_frac - 0.78) * chord) - 0.018, riv_x),
    )
    riv_wing = np.where(is_wing, 1.0 - smoothstep(0.0036, 0.0068, riv_wing_d), 0.0)

    riv_nac_d = np.minimum(
        np.hypot(np.abs(nac_dy - 0.98) - 0.018, np.abs(((nac_ang * 0.48 + 0.032) % 0.064) - 0.032)),
        np.hypot(np.abs(nac_dy - 1.65) - 0.018, np.abs(((nac_ang * 0.48 + 0.032) % 0.064) - 0.032)),
    )
    riv_nac = np.where(is_nacelle, 1.0 - smoothstep(0.0036, 0.0068, riv_nac_d), 0.0)

    riv_all = np.maximum.reduce([riv_fuse, riv_wing, riv_nac])
    height[:] -= riv_all * 0.14
    cavity[:] *= 1.0 - riv_all * 0.11

    # Subtle stressed-skin oil-canning relief across aluminum fuselage & wing bays
    oil_can = (
        np.sin(Y * 6.0 + n_broad * 3.0) * np.sin((absX + Z) * 6.5 + n_mid * 2.4) * 0.044
        + (n_mid - 0.5) * 0.030
        + (n_micro - 0.5) * 0.014
    )
    height[:] += np.where(is_fabric, oil_can * 0.25, oil_can)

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
    # 5. PBR ORM + NOSE CANNON BLAST SCORCHING + DB 605B-1 EXHAUST & OIL
    # =========================================================================
    print("[bf110-skin] Computing PBR ORM, nose cannon scorching & DB 605B-1 exhaust/oil plumes...")

    # Late-war Luftwaffe semi-matte RLM 76 / slightly chalkier sprayed RLM 74/75 mottle
    mottle_tot = np.clip(m75_w + m74_w, 0.0, 1.0)
    base_rough = (
        0.58
        + 0.062 * (panel_hash2 - 0.5)
        + 0.055 * (n_broad - 0.5)
        + 0.032 * (n_mid - 0.5)
        + 0.022 * (n_stream - 0.5)
    ).astype(np.float32)
    roughness = base_rough + 0.095 * mottle_tot
    roughness = np.where(is_fabric, np.maximum(roughness, 0.75 + 0.05 * n_mid), roughness)
    roughness = roughness * (1.0 - wing_walk_m) + (0.90 + 0.04 * n_fine) * wing_walk_m
    roughness = roughness * (1.0 - marking_mask) + (0.64 + 0.05 * (n_broad - 0.5)) * marking_mask

    metallic = (0.052 * (1.0 - 0.35 * mottle_tot)) * (1.0 - marking_mask) + 0.015 * marking_mask
    metallic = np.where(is_fabric, 0.012, metallic)

    # --- A. 2x 30 mm MK 108 & 2x 20 mm MG 151/20 Nose Cannon Blast Scorching ---
    # Upper 2x MG 151/20 at X = +/-0.11, Z = +0.18; lower 2x MK 108 at X = +/-0.13, Z = -0.02
    # Ports exit around Y = 3.85..4.02 m -> heavy dark cordite scorching streaming aft along nose!
    gun_scorch = np.zeros((H, W), dtype=np.float32)
    nose_zone = is_fuse & (Y > 2.55) & (Y < 4.02)
    turb = 0.76 + 0.42 * n_stream + 0.18 * (n_fine - 0.5)
    for gx, gz, gy0, strength_g in (
        (0.11, 0.18, 3.88, 0.72),
        (0.13, -0.02, 3.92, 0.80),
    ):
        d_aft_g = np.clip(gy0 - Y, 0.0, 1.35)
        sig_g = 0.052 + 0.058 * (d_aft_g / 1.35)
        trail_g = smoothstep(0.0, 0.07, d_aft_g) * (1.0 - smoothstep(0.45, 1.30, d_aft_g))
        d_rad = np.hypot(absX - gx, Z - gz)
        plume_g = np.where(
            nose_zone & (Y <= gy0 + 0.12),
            np.exp(-((d_rad / sig_g) ** 2)) * trail_g * turb * strength_g,
            0.0,
        )
        muzzle_g = np.where(
            nose_zone,
            np.exp(-(((Y - gy0) / 0.14) ** 2 + (d_rad / 0.075) ** 2)) * (strength_g * 0.90),
            0.0,
        )
        gun_scorch = np.maximum(gun_scorch, np.maximum(plume_g, muzzle_g))

    gun_scorch = np.clip(gun_scorch, 0.0, 0.82)
    albedo = albedo * (1.0 - gun_scorch[:, :, None]) + COL_GUN_SCORCH[None, None, :] * gun_scorch[:, :, None]
    roughness = roughness * (1.0 - gun_scorch) + np.maximum(roughness, 0.90) * gun_scorch
    metallic *= 1.0 - 0.88 * gun_scorch

    # --- B. Heavy Twin DB 605B-1 Flame-Damper Exhaust Soot Plumes ---
    # Flame-damper shrouds run along both flanks of each DB 605B nacelle at |X| ~ 2.42 +/- 0.44,
    # Z ~ -0.14, Y ~ 1.75..2.55 -> rich dark charcoal, burnt brown & leaded grey-tan soot
    # sweeps aft along the nacelle flanks and across the inner & outer wing surfaces!
    y_exit_ex = NACELLE_FRONT_Y - 0.48  # +2.22 m (aft of flame-damper outlets)
    d_aft_ex = np.clip(y_exit_ex - Y, 0.0, 4.10)
    dx_ctr = absX - NACELLE_X

    sig_ex_z = 0.18 + 0.16 * (d_aft_ex / 3.80)
    sig_ex_x = 0.24 + 0.20 * (d_aft_ex / 3.80)
    trail_ex = smoothstep(0.0, 0.20, d_aft_ex) * (1.0 - smoothstep(1.65, 3.95, d_aft_ex))

    # On nacelle flanks (both inboard & outboard sides, centered at Z ~ -0.14 rising slightly aft)
    z_plume_nac = -0.14 + 0.06 * (d_aft_ex / 3.5)
    nac_flank_zone = is_nacelle & (Y < y_exit_ex + 0.25) & (Y > y_exit_ex - 3.95) & (np.abs(Nx) > 0.28)
    soot_nac_core = np.where(
        nac_flank_zone,
        np.exp(-(((Z - z_plume_nac) / sig_ex_z) ** 2)) * trail_ex * turb * 0.84,
        0.0,
    )
    soot_nac_halo = np.where(
        nac_flank_zone,
        np.exp(-(((Z - z_plume_nac) / (sig_ex_z * 1.95)) ** 2)) * trail_ex * (0.70 + 0.30 * n_broad) * 0.56,
        0.0,
    )
    soot_nac_lead = np.where(
        nac_flank_zone,
        np.exp(-(((Z - z_plume_nac) / (sig_ex_z * 0.48)) ** 2))
        * smoothstep(0.0, 0.16, d_aft_ex) * (1.0 - smoothstep(1.10, 2.65, d_aft_ex)) * 0.36,
        0.0,
    )

    # On upper & lower wings flanking each nacelle (inboard & outboard flame-damper slipstream)
    wing_plume_zone = is_wing_all & (Y < y_exit_ex + 0.15) & (Y > y_exit_ex - 4.10) & (np.abs(dx_ctr) < 1.35)
    lobe_wing = np.maximum(
        np.exp(-(((dx_ctr - 0.56) / sig_ex_x) ** 2)),
        np.exp(-(((dx_ctr + 0.56) / (sig_ex_x * 0.94)) ** 2)) * 0.92,
    )
    # Slightly heavier on underside (low exhaust stack line) with visible warm staining over upper wing too
    side_wt = np.where(Nz < 0.0, 0.72, 0.54)
    soot_wing_core = np.where(wing_plume_zone, lobe_wing * trail_ex * turb * side_wt, 0.0)
    soot_wing_halo = np.where(
        wing_plume_zone,
        np.maximum(
            np.exp(-(((dx_ctr - 0.56) / (sig_ex_x * 1.95)) ** 2)),
            np.exp(-(((dx_ctr + 0.56) / (sig_ex_x * 1.85)) ** 2)) * 0.88,
        ) * trail_ex * (0.68 + 0.32 * n_broad) * (side_wt * 0.68),
        0.0,
    )
    soot_wing_lead = np.where(
        wing_plume_zone,
        np.maximum(
            np.exp(-(((dx_ctr - 0.56) / (sig_ex_x * 0.48)) ** 2)),
            np.exp(-(((dx_ctr + 0.56) / (sig_ex_x * 0.45)) ** 2)) * 0.82,
        ) * smoothstep(0.0, 0.16, d_aft_ex) * (1.0 - smoothstep(1.20, 2.80, d_aft_ex)) * 0.28,
        0.0,
    )

    soot_core = np.clip(np.maximum(soot_nac_core, soot_wing_core), 0.0, 0.84)
    soot_halo = np.clip(np.maximum(soot_nac_halo, soot_wing_halo), 0.0, 0.62)
    soot_lead = np.clip(np.maximum(soot_nac_lead, soot_wing_lead), 0.0, 0.38)

    albedo = albedo * (1.0 - soot_halo[:, :, None]) + COL_SOOT_BROWN[None, None, :] * soot_halo[:, :, None]
    albedo = albedo * (1.0 - soot_core[:, :, None]) + COL_SOOT_DARK[None, None, :] * soot_core[:, :, None]
    albedo = albedo * (1.0 - soot_lead[:, :, None]) + COL_SOOT_LEAD[None, None, :] * soot_lead[:, :, None]

    roughness = roughness * (1.0 - soot_core) + np.maximum(roughness, 0.87 + 0.07 * soot_core) * soot_core
    metallic *= 1.0 - 0.84 * soot_core

    # --- C. DB 605B-1 Oil & Glycol Coolant Seepage Streaks ---
    oil_streaks = smoothstep(0.46, 0.74, 0.58 * n_stream + 0.42 * n_stream_fine)
    oil_nac = np.where(
        is_nacelle & (nac_dy > 0.35) & (nac_dy < 4.20),
        oil_streaks * np.where(Nz < -0.10, 0.66, 0.28),
        0.0,
    )
    oil_wing_aft = np.where(
        is_wing_all & (np.abs(dx_ctr) < 1.10) & (Y < NACELLE_FRONT_Y - 0.70),
        oil_streaks * np.where(Nz < -0.25, 0.52, 0.20),
        0.0,
    )
    # Glycol streaks aft of underwing radiator baths (|X| ~ 3.45..4.15)
    oil_rad = np.where(
        is_wing_all & (Nz < -0.25) & (absX > 3.25) & (absX < 4.25) & (c_frac > 0.55),
        oil_streaks * 0.44,
        0.0,
    )
    oil_belly = np.where(is_fuse & (Nz < -0.45) & (Y > -3.5) & (Y < 2.2), oil_streaks * 0.26, 0.0)
    oil_w = np.maximum.reduce([oil_nac, oil_wing_aft, oil_rad, oil_belly])
    albedo = albedo * (1.0 - oil_w[:, :, None]) + COL_OIL[None, None, :] * oil_w[:, :, None]
    roughness = roughness * (1.0 - oil_w) + 0.24 * oil_w

    # --- D. Wing-Walk Boot Scuffing & Subtle Duralumin Paint Micro-Chipping ---
    walk_scuff = np.where(
        wing_walk_m > 0.25,
        np.clip((0.40 + 0.60 * n_mid) * 0.30, 0.0, 0.36),
        0.0,
    )
    albedo = albedo * (1.0 - walk_scuff[:, :, None]) + COL_DIRT[None, None, :] * walk_scuff[:, :, None]
    roughness = np.clip(roughness + 0.08 * walk_scuff, 0.22, 0.96)

    chip_grain = 0.38 * n_fine + 0.62 * n_micro
    chip_cluster = smoothstep(0.48, 0.78, 0.65 * n_mid + 0.35 * n_broad)
    le_wear = np.where(is_wing & (c_frac < 0.055), smoothstep(0.055, 0.015, c_frac) * 0.45, 0.0)
    paint_chips = np.where(
        (~is_fabric) & (
            (wear_edge_prox > 0.14)
            | (le_wear > 0.12)
            | (is_nacelle & (nac_dy < 0.38))
            | (wing_walk_m > 0.30)
        ),
        smoothstep(0.67, 0.80, chip_grain + 0.06 * np.maximum(wear_edge_prox, le_wear)) * chip_cluster * 0.48,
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
    print("[bf110-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "bf110_g4_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "bf110_g4_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "bf110_g4_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "bf110_g4_camo_ao.png", optimize=True)

    upper_wing = is_wing & (Nz > 0.5) & valid
    lower_wing = is_wing & (Nz < -0.5) & valid
    print(
        f"  [stats] upper-wing rough: {roughness[upper_wing].mean():.3f} "
        f"(metallic {metallic[upper_wing].mean():.3f}), "
        f"lower-wing rough: {roughness[lower_wing].mean():.3f}, "
        f"soot max: {soot_core.max():.2f}, gun scorch max: {gun_scorch.max():.2f}"
    )
    for fn in (
        "bf110_g4_paint_albedo.png",
        "bf110_g4_camo_normal.png",
        "bf110_g4_camo_orm.png",
        "bf110_g4_camo_ao.png",
    ):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_bf110_g4_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
