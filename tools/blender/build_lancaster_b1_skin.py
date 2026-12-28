"""4K photoreal PBR surface & paint synthesizer for the Avro Lancaster B Mk I.

100% original procedural textures (Protected ADR-0015; zero external image inputs).

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`lancaster-b1_camo_ao.png`) baked by `build_lancaster_b1.py` and writes:

    <texture_dir>/lancaster-b1_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/lancaster-b1_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/lancaster-b1_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/lancaster-b1_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity (matching art/aircraft/lancaster-b1/scheme.json):
    Avro Lancaster B Mk I, serial R5868, codes PO-S "S for Sugar",
    No. 467 Squadron RAAF, RAF Bomber Command, RAF Waddington, mid-1944.
    RAF Bomber Command Night Scheme: MAP Dark Green / Dark Earth upper disruptive
    camouflage over dead-matte Special Night (RDM 2A charcoal-black) undersides,
    lower nacelles and high wavy-demarcation fuselage flanks; crisp pure-vector
    Dull Red PO-S squadron codes & R5868 serial (non-mirrored on both flanks),
    yellow mission-bomb tally on port forward nose, Type C1 fuselage & Type B
    upper-wing roundels, Type C outer oval-fin flashes, wing-walk non-skid pads,
    red warning borders & yellow fuel-filler caps, subtle panel-to-panel tonal &
    sheen variation, flush panel seams, raised/flush rivet rows, stressed-skin
    oil-canning, doped-fabric rib stitching on control surfaces, and 4x Rolls-Royce
    Merlin XX flame-damper exhaust soot plumes & glycol/oil seepage streaks.

Usage:
    python3 tools/blender/build_lancaster_b1_skin.py <cache_dir> <texture_dir>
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

COL_NIGHT = np.array([26, 27, 29], dtype=np.float32) / 255.0              # Special Night RDM 2A charcoal-black
COL_DARK_GREEN = np.array([52, 66, 46], dtype=np.float32) / 255.0         # BS 381C 241 MAP Dark Green
COL_DARK_EARTH = np.array([96, 75, 53], dtype=np.float32) / 255.0         # BS 381C 450 MAP Dark Earth
COL_RAF_RED = np.array([138, 46, 40], dtype=np.float32) / 255.0           # RAF Dull Red (codes, serial, roundel)
COL_RAF_BLUE = np.array([29, 48, 89], dtype=np.float32) / 255.0           # RAF Dull Blue (roundel, fin flash)
COL_RAF_WHITE = np.array([214, 212, 202], dtype=np.float32) / 255.0       # Aged RAF insignia off-white
COL_RAF_YELLOW = np.array([218, 180, 56], dtype=np.float32) / 255.0       # RAF Identification / Bomb-Tally Yellow
COL_WALKWAY = np.array([31, 32, 33], dtype=np.float32) / 255.0            # Gritty non-slip wing walkway
COL_STENCIL_RED = np.array([150, 42, 36], dtype=np.float32) / 255.0       # Walkway / NO STEP red stencil line
COL_STENCIL_YELLOW = np.array([204, 162, 42], dtype=np.float32) / 255.0   # Fuel filler cap stencil yellow
COL_INTERIOR_GREEN = np.array([76, 92, 70], dtype=np.float32) / 255.0     # RAF Interior Grey-Green (bay door inner)
COL_ALCLAD_CHIP = np.array([162, 168, 173], dtype=np.float32) / 255.0     # Exposed dull Alclad bare aluminum
COL_SOOT_DARK = np.array([18, 17, 16], dtype=np.float32) / 255.0          # Charcoal Merlin exhaust soot
COL_SOOT_BROWN = np.array([54, 42, 32], dtype=np.float32) / 255.0         # Warm burnt-carbon exhaust halo
COL_SOOT_LEAD = np.array([92, 86, 76], dtype=np.float32) / 255.0          # 100-octane TEL pale grey-tan exhaust core
COL_OIL = np.array([19, 17, 14], dtype=np.float32) / 255.0                # Glycol / oil seepage
COL_DIRT = np.array([78, 72, 60], dtype=np.float32) / 255.0               # Wing-walk mud / chalk dust

# Exact Lancaster B Mk I geometry references matching tools/blender/build_lancaster_b1.py
COG_S = 6.06 + 0.30 * 3.765  # 7.1895 m
NACELLE_X = (3.50, 7.65)
NACELLE_FRONT_S = (3.35, 4.25)
NACELLE_FRONT_Y = (COG_S - NACELLE_FRONT_S[0], COG_S - NACELLE_FRONT_S[1])  # (+3.84, +2.94)
NACELLE_Z = (-0.35, 0.07)

_WING_X = np.array(
    [0.00, 1.50, 2.50, 4.20, 5.50, 6.50, 8.50, 9.50, 10.50, 11.50, 12.50, 13.50, 14.60, 15.00, 15.30, 15.50],
    dtype=np.float32,
)
_WING_LE_Y = (COG_S - np.array(
    [5.40, 5.40, 5.40, 5.42, 5.59, 5.71, 6.01, 6.15, 6.33, 6.44, 6.61, 6.74, 6.90, 7.05, 7.30, 7.75],
    dtype=np.float32,
)).astype(np.float32)
_WING_TE_Y = (COG_S - np.array(
    [10.22, 10.22, 10.22, 10.20, 10.09, 10.01, 9.82, 9.73, 9.58, 9.52, 9.45, 9.36, 9.26, 9.10, 8.80, 8.20],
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


def rasterize_camo_view(view: dict, ppm: int = 140) -> tuple[np.ndarray, np.ndarray]:
    """Rasterize ONLY the Dark Green & Dark Earth camouflage shapes from scheme.json.

    Returns (camo_mask, earth_weight) in [0, 1]:
        camo_mask    = 1 where upper camo (dark_green or dark_earth) covers Night base
        earth_weight = 1 for dark_earth, 0 for dark_green
    """
    (u0, u1), (v0, v1) = view["u_range"], view["v_range"]
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    base = view["base"]
    camo_mask = np.ones((H, W), dtype=np.float32) if base in ("dark_green", "dark_earth") else np.zeros((H, W), dtype=np.float32)
    earth_w = np.ones((H, W), dtype=np.float32) if base == "dark_earth" else np.zeros((H, W), dtype=np.float32)

    def to_px(u: float, v: float) -> tuple[float, float]:
        return (u - u0) * ppm, (v1 - v) * ppm

    for shape in view.get("shapes", []):
        col = shape["color"]
        if col not in ("dark_green", "dark_earth"):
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
        if col == "dark_earth":
            earth_w = earth_w * (1.0 - alpha) + alpha
        else:
            earth_w = earth_w * (1.0 - alpha)
    return camo_mask, earth_w


# ---------------------------------------------------------------------------
# Pure-vector RAF Bomber Command wartime block glyphs (P, O, S, R, 5, 8, 6)
# ---------------------------------------------------------------------------


def draw_raf_glyph(
    draw: ImageDraw.ImageDraw, ch: str, x0: float, y0: float, w: float, h: float, stroke: float, fill: int = 255
) -> None:
    """Draw a crisp WW2 RAF Air Ministry block character (P, O, S, R, 5, 8, 6)."""
    s = stroke
    c = s * 0.72
    x1 = x0 + w
    y1 = y0 + h
    ym = 0.5 * (y0 + y1)

    def rect(ax, ay, bx, by):
        draw.rectangle([ax, ay, bx, by], fill=fill)

    def poly(pts):
        draw.polygon(pts, fill=fill)

    if ch == "P":
        rect(x0, y0, x0 + s, y1)
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym + s * 0.38 - c),
            (x1 - c, ym + s * 0.38), (x0, ym + s * 0.38),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.42], fill=0)
    elif ch == "O":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, y1 - s], fill=0)
    elif ch == "S":
        # Classic RAF chamfered-corner block 'S'
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y0 + s * 1.45),
            (x1 - s, y0 + s * 1.45), (x1 - s, y0 + s), (x0 + s, y0 + s),
            (x0 + s, ym - s * 0.45), (x1 - c, ym - s * 0.45), (x1, ym - s * 0.45 + c),
            (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c),
            (x0, y1 - s * 1.45), (x0 + s, y1 - s * 1.45), (x0 + s, y1 - s),
            (x1 - s, y1 - s), (x1 - s, ym + s * 0.45), (x0 + c, ym + s * 0.45),
            (x0, ym + s * 0.45 - c), (x0, y0 + c),
        ])
    elif ch == "R":
        rect(x0, y0, x0 + s, y1)
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym + s * 0.36 - c),
            (x1 - c, ym + s * 0.36), (x0, ym + s * 0.36),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.44], fill=0)
        poly([
            (x0 + w * 0.45, ym + s * 0.20), (x0 + w * 0.45 + s * 1.05, ym + s * 0.20),
            (x1, y1), (x1 - s * 1.08, y1),
        ])
    elif ch == "5":
        rect(x0, y0, x1, y0 + s)
        rect(x0, y0, x0 + s, ym + s * 0.30)
        poly([
            (x0, ym - s * 0.45), (x1 - c, ym - s * 0.45), (x1, ym - s * 0.45 + c),
            (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c),
            (x0, y1 - s * 1.35), (x0 + s, y1 - s * 1.35), (x0 + s, y1 - s),
            (x1 - s, y1 - s), (x1 - s, ym + s * 0.45), (x0, ym + s * 0.45),
        ])
    elif ch == "8":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.45], fill=0)
        draw.rectangle([x0 + s, ym + s * 0.45, x1 - s, y1 - s], fill=0)
    elif ch == "6":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y0 + s * 1.25),
            (x1 - s, y0 + s * 1.25), (x1 - s, y0 + s), (x0 + s, y0 + s),
            (x0 + s, ym - s * 0.42), (x1 - c, ym - s * 0.42), (x1, ym - s * 0.42 + c),
            (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, ym + s * 0.45, x1 - s, y1 - s], fill=0)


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


def rasterize_bomb_tally(
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 260,
) -> np.ndarray:
    """Rasterize iconic R5868 'S for Sugar' yellow mission-bomb tally rows on port forward nose!

    Port side view: left is +Y (nose), right is -Y (tail).
    Draws 3 neat rows of 14 crisp miniature RAF 500-lb bomb silhouettes (vertical nose-down)
    below the port cockpit window sill.
    """
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)

    def to_px(u: float, v: float) -> tuple[float, float]:
        return (u - u0) * ppm, (v1 - v) * ppm

    # 3 neat rows of 14 bombs spanning Y = +3.35..+5.15, Z = -0.16..+0.32 (strictly below NavWin!)
    row_zs = (0.26, 0.08, -0.10)
    n_cols = 14
    y_start = 5.05
    y_step = -0.115  # moving aft along port nose
    for r_idx, rz in enumerate(row_zs):
        cols = n_cols if r_idx < 2 else 10
        for ci in range(cols):
            bu = y_start + ci * y_step
            bv = rz
            # Vertical nose-down bomb silhouette (height ~0.12 m, width ~0.046 m)
            bw = 0.023
            bh = 0.062
            # Bomb body + pointed nose down + tail box fins up
            body = [
                to_px(bu, bv - bh),                # nose tip (bottom)
                to_px(bu + bw, bv - bh * 0.42),
                to_px(bu + bw, bv + bh * 0.25),
                to_px(bu + bw * 0.45, bv + bh * 0.56),
                to_px(bu + bw * 1.15, bv + bh * 0.92),  # tail fin right
                to_px(bu + bw * 1.15, bv + bh * 1.00),
                to_px(bu - bw * 1.15, bv + bh * 1.00),  # tail fin left
                to_px(bu - bw * 1.15, bv + bh * 0.92),
                to_px(bu - bw * 0.45, bv + bh * 0.56),
                to_px(bu - bw, bv + bh * 0.25),
                to_px(bu - bw, bv - bh * 0.42),
            ]
            draw.polygon(body, fill=255)

    img = img.filter(ImageFilter.GaussianBlur(0.65))
    return np.asarray(img, dtype=np.float32) / 255.0


def wing_le_te_lancaster(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Piecewise-linear Lancaster B Mk I wing leading-edge and trailing-edge Y vs |X|."""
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
    scheme_path = root / "art/aircraft/lancaster-b1/scheme.json"
    scheme = json.loads(scheme_path.read_text(encoding="utf-8"))

    print("[lancaster-skin] Loading 4K geometry buffers & 2K Cycles AO...")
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
        ao_path = out / "lancaster-b1_camo_ao.png"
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
    print("[lancaster-skin] Generating deterministic 3D paint grain, panel & airflow noise...")
    n_broad = value_noise_3d(X, Y, Z, 0.80, 1741)
    n_mid = value_noise_3d(X, Y, Z, 3.6, 2861)
    n_fine = value_noise_3d(X, Y, Z, 14.5, 3967)
    n_micro = value_noise_3d(X, Y, Z, 48.0, 5077)
    n_stream = value_noise_3d(X * 2.2, Y * 0.24, Z * 2.2, 2.2, 6197)
    n_stream_fine = value_noise_3d(X * 5.0, Y * 0.50, Z * 5.0, 4.4, 7307)

    is_fuse = (tag == 0)
    is_wing = (tag == 1)
    is_nacelle = (tag == 2)
    is_tailplane = (tag == 3)
    is_fin = (tag == 4)
    is_ctrl = (tag == 5)
    is_door = (tag == 6)
    is_fairing = (tag == 7)

    is_wing_ctrl = is_ctrl & (Y > -6.0)
    is_aileron = is_wing_ctrl & (absX > 8.70)
    is_flap = is_wing_ctrl & (absX <= 8.70)
    is_rudder = is_ctrl & (Y <= -6.0) & (absX > 4.60)
    is_elevator = is_ctrl & (Y <= -6.0) & (absX <= 4.60)
    is_fin_all = is_fin | is_rudder
    is_wing_all = is_wing | is_wing_ctrl
    is_fabric = is_aileron | is_elevator | is_rudder

    le_y, te_y = wing_le_te_lancaster(absX)
    chord = np.maximum(le_y - te_y, 0.35)
    c_frac = np.clip((le_y - Y) / chord, 0.0, 1.0)

    # Nearest Rolls-Royce Merlin XX nacelle centerline (inner 3.50 or outer 7.65)
    use_outer_eng = absX > 5.55
    eng_cx = np.where(use_outer_eng, NACELLE_X[1], NACELLE_X[0]).astype(np.float32)
    eng_fy = np.where(use_outer_eng, NACELLE_FRONT_Y[1], NACELLE_FRONT_Y[0]).astype(np.float32)
    eng_cz = np.where(use_outer_eng, NACELLE_Z[1], NACELLE_Z[0]).astype(np.float32)
    nac_dx = absX - eng_cx
    nac_dz = Z - eng_cz
    nac_dy = eng_fy - Y  # positive moving aft from Merlin spinner backplate
    nac_ang = np.arctan2(nac_dz, nac_dx)

    # =========================================================================
    # 2. RAF BOMBER COMMAND NIGHT SCHEME (DARK GREEN / DARK EARTH / RDM 2A NIGHT)
    # =========================================================================
    print("[lancaster-skin] Rasterizing scheme.json Dark Green / Dark Earth / Night camouflage...")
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
    # Shift side-view camo sample Z by +0.18 m to follow Spec 0138 lowered fuselage spine cleanly
    port_camo = sample_2d(sp_camo, Y, Z + 0.18, u_sp, v_sp, clamp_outside=True)
    port_earth = sample_2d(sp_earth, Y, Z + 0.18, u_sp, v_sp, clamp_outside=True)
    stbd_camo = sample_2d(ss_camo, Y, Z + 0.18, u_ss, v_ss, clamp_outside=True)
    stbd_earth = sample_2d(ss_earth, Y, Z + 0.18, u_ss, v_ss, clamp_outside=True)
    del up_camo, up_earth, sp_camo, sp_earth, ss_camo, ss_earth

    # Combine side_port & side_starboard cleanly across fuselage centerline
    is_port_side = smoothstep(0.05, -0.05, Nx)
    side_camo = stbd_camo * (1.0 - is_port_side) + port_camo * is_port_side
    side_earth = stbd_earth * (1.0 - is_port_side) + port_earth * is_port_side
    del port_camo, port_earth, stbd_camo, stbd_earth, is_port_side

    # Upper camo coverage & Dark Earth vs Dark Green weight per component:
    # - Fuselage: high wavy shoulder demarcation from side views + plan_upper on dorsal spine
    #   (keep Night extending cleanly up to Z ~ +0.68..+0.82 on flanks, and strictly Night on belly!)
    fuse_top_blend = smoothstep(0.32, 0.65, Nz)
    fuse_camo_w = np.clip(side_camo * (1.0 - fuse_top_blend) + fuse_top_blend, 0.0, 1.0)
    # Keep tail cone aft of tailplane & lower belly strictly Night
    fuse_camo_w = np.where((Nz < -0.20) | (Z < 0.44), 0.0, fuse_camo_w)
    fuse_earth_w = side_earth * (1.0 - fuse_top_blend) + plan_earth * fuse_top_blend

    # - Wings, Tailplane, Flap Hinges: Dark Green / Dark Earth upper surface, matte Night underside
    wing_camo_w = smoothstep(-0.08, 0.22, Nz)

    # - Merlin Nacelles & Chin Radiators: upper camo above engine thrust-line shoulder, Night below!
    #   (Chin radiator baths hang well below eng_cz -> dead-matte Special Night!)
    nac_camo_w = smoothstep(-0.18, 0.06, nac_dz) * smoothstep(-0.30, 0.08, Nz)

    # - Twin Oval Fins & Rudders + Bay Doors: dead-matte Special Night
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
    # Authentic Bomber Command disruptive Dark Earth bands on upper tailplane & elevators
    # (scheme.json plan_upper shapes end at Y=-2.70; add soft asymmetric tailplane pattern!)
    tail_earth = smoothstep(-0.15, 0.25, np.sin(X * 0.85 + Y * 0.55 + 0.7))
    earth_w = np.where(is_tailplane | is_elevator, tail_earth, earth_w).astype(np.float32)
    del side_camo, side_earth, fuse_camo_w, fuse_earth_w, plan_earth, fuse_top_blend, tail_earth

    # Stressed-skin panel grid for subtle panel-to-panel tonal & roughness variation
    fuse_y_stops = np.array(
        [-12.6, -11.5, -10.4, -9.3, -8.2, -7.1, -6.0, -4.9, -3.8, -2.7, -1.6, -0.5, 0.6, 1.7, 2.8, 3.9, 5.0, 5.9],
        dtype=np.float32,
    )
    fuse_z_stops = np.array([-1.20, -0.72, -0.22, 0.28, 0.76, 1.15], dtype=np.float32)
    fuse_y_bins = np.searchsorted(fuse_y_stops, Y).astype(np.int32)
    fuse_z_bins = np.searchsorted(fuse_z_stops, Z).astype(np.int32)

    wing_x_stops = np.array(
        [0.92, 2.15, 3.50, 4.95, 6.25, 7.65, 9.10, 10.65, 12.10, 13.55, 14.75],
        dtype=np.float32,
    )
    wing_x_bins = np.searchsorted(wing_x_stops, absX).astype(np.int32)
    wing_c_bins = np.searchsorted(np.array([0.24, 0.54, 0.75], dtype=np.float32), c_frac).astype(np.int32)

    nac_y_stops = np.array([0.55, 1.30, 2.15, 3.10, 4.20, 5.20, 6.00], dtype=np.float32)
    nac_y_bins = np.searchsorted(nac_y_stops, nac_dy).astype(np.int32)
    nac_ang_bins = np.floor(((nac_ang + math.pi) / math.tau) * 6.0).astype(np.int32)

    fin_z_stops = np.array([-0.40, 0.20, 0.80, 1.40, 2.00, 2.55], dtype=np.float32)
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

    # Authentic operational weathering & subtle panel-by-panel tonal modulation
    panel_tone = 0.945 + 0.105 * panel_hash
    paint_grain = (
        0.96
        + 0.065 * (n_broad - 0.5)
        + 0.042 * (n_mid - 0.5)
        + 0.025 * (n_fine - 0.5)
        + 0.015 * (n_micro - 0.5)
    )
    sun_chalk = np.clip(Nz, 0.0, 1.0) * (0.032 + 0.042 * n_broad)

    upper_camo_col = (
        COL_DARK_GREEN[None, None, :] * (1.0 - earth_w[:, :, None])
        + COL_DARK_EARTH[None, None, :] * earth_w[:, :, None]
    ) * (panel_tone * paint_grain)[:, :, None]
    upper_camo_col = (
        upper_camo_col * (1.0 - sun_chalk[:, :, None])
        + np.array([0.46, 0.45, 0.41], dtype=np.float32)[None, None, :] * sun_chalk[:, :, None]
    )

    # RDM 2A Special Night: deep charcoal-black with subtle soot/chalk modulation so panels read cleanly
    night_col = COL_NIGHT[None, None, :] * (
        0.88 + 0.20 * panel_hash[:, :, None] + 0.14 * (n_broad[:, :, None] - 0.5) + 0.06 * (n_mid[:, :, None] - 0.5)
    )

    albedo = night_col * (1.0 - camo_w[:, :, None]) + upper_camo_col * camo_w[:, :, None]

    # Slightly warmer doped-fabric tonal shift on control surfaces
    albedo = np.where(is_fabric[:, :, None], albedo * (0.97 + 0.04 * n_mid[:, :, None]), albedo)

    # Inner faces of main-gear nacelle bay doors: RAF Interior Grey-Green
    door_inner = is_door & (((X - np.sign(X) * NACELLE_X[0]) * Nx) < -0.25)
    albedo = np.where(
        door_inner[:, :, None],
        COL_INTERIOR_GREEN[None, None, :] * (0.92 + 0.12 * n_mid[:, :, None]),
        albedo,
    )

    # =========================================================================
    # 3. NO. 467 SQN RAAF R5868 PO-S "S FOR SUGAR" HISTORICAL MARKINGS (4K!)
    # =========================================================================
    print("[lancaster-skin] Painting 467 Sqn PO-S codes, R5868 serial, nose bomb tally, roundels & fin flashes...")

    # --- A. Type B Upper-Wing Roundels (Port & Starboard at |X| = 10.70, Y = -0.78, R = 1.12 m) ---
    in_wing_up = is_wing_all & (Nz > 0.35) & (absX > 9.0) & (absX < 12.6)
    r_wing_r = np.hypot(absX - 10.70, Y - (-0.78))
    wr_blue = np.where(in_wing_up, smoothstep(1.132, 1.108, r_wing_r), 0.0)
    wr_red = np.where(in_wing_up, smoothstep(0.452, 0.428, r_wing_r), 0.0)

    # --- B. Type C1 Fuselage Roundels (Port & Starboard at Y = -6.40, Z = +0.10) ---
    fuse_stbd = is_fuse & (X > 0.40) & (Nx > 0.45) & (Y > -11.2) & (Y < -2.8)
    fuse_port = is_fuse & (X < -0.40) & (Nx < -0.45) & (Y > -11.2) & (Y < -2.8)
    fuse_flank = fuse_stbd | fuse_port

    r_fuse_r = np.hypot(Y - (-6.40), Z - 0.10)
    fr_yellow = np.where(fuse_flank, smoothstep(0.688, 0.672, r_fuse_r), 0.0)
    fr_blue = np.where(fuse_flank, smoothstep(0.608, 0.592, r_fuse_r), 0.0)
    fr_white = np.where(fuse_flank, smoothstep(0.198, 0.182, r_fuse_r), 0.0)
    fr_red = np.where(fuse_flank, smoothstep(0.138, 0.122, r_fuse_r), 0.0)

    # --- C. Type C Twin Oval Fin Flashes (Outer faces ONLY, red forward, centered above raised tailplane!) ---
    # Fixed fin runs s = 17.58..18.62 (Y = -10.39..-11.43), Z = -0.96..+2.86; flash sits cleanly above TAIL_Z=+0.18!
    fin_outer = is_fin_all & ((X * Nx) > 0.35)
    ff_v = smoothstep(0.36, 0.39, Z) * smoothstep(1.28, 1.25, Z)
    ff_red = np.where(fin_outer, smoothstep(-10.978, -10.962, Y) * smoothstep(-10.682, -10.698, Y) * ff_v, 0.0)
    ff_white = np.where(fin_outer, smoothstep(-11.088, -11.072, Y) * smoothstep(-10.962, -10.978, Y) * ff_v, 0.0)
    ff_blue = np.where(fin_outer, smoothstep(-11.368, -11.352, Y) * smoothstep(-11.072, -11.088, Y) * ff_v, 0.0)

    # --- D. Dull Red Squadron Codes 'PO' / 'S' & Serial 'R5868' (Non-Mirrored Both Sides!) ---
    # Starboard (+X, Nx > 0): left is -Y (tail), right is +Y (nose) -> mirror_u=False
    #   'S' at -8.05, Roundel at -6.40, 'PO' at [-4.98, -4.34] ('P' left, 'O' right -> reads S [O] PO)
    #   'R5868' ascending in Y: [-10.02, -9.85, -9.68, -9.51, -9.34]
    # Port (-X, Nx < 0): left is +Y (nose), right is -Y (tail) -> mirror_u=True
    #   'PO' at [-4.34, -4.98] ('P' left/forward, 'O' right -> reads PO [O] S), 'S' at -8.05
    #   'R5868' descending in Y: [-9.34, -9.51, -9.68, -9.85, -10.02]
    code_u_range = (-10.6, -3.4)
    code_v_range = (-0.75, 1.05)

    po_stbd = rasterize_raf_string(
        "PO", [-4.98, -4.34], -0.04, 0.94, 0.52, 0.138,
        code_u_range, code_v_range, ppm=220, mirror_u=False,
    )
    po_port = rasterize_raf_string(
        "PO", [-4.34, -4.98], -0.04, 0.94, 0.52, 0.138,
        code_u_range, code_v_range, ppm=220, mirror_u=True,
    )
    s_stbd = rasterize_raf_string(
        "S", [-8.05], 0.18, 0.94, 0.52, 0.138,
        code_u_range, code_v_range, ppm=220, mirror_u=False,
    )
    s_port = rasterize_raf_string(
        "S", [-8.05], 0.18, 0.94, 0.52, 0.138,
        code_u_range, code_v_range, ppm=220, mirror_u=True,
    )
    ser_ys_stbd = [-10.02, -9.85, -9.68, -9.51, -9.34]
    ser_ys_port = list(reversed(ser_ys_stbd))
    ser_stbd = rasterize_raf_string(
        "R5868", ser_ys_stbd, 0.26, 0.25, 0.138, 0.034,
        code_u_range, code_v_range, ppm=240, mirror_u=False,
    )
    ser_port = rasterize_raf_string(
        "R5868", ser_ys_port, 0.26, 0.25, 0.138, 0.034,
        code_u_range, code_v_range, ppm=240, mirror_u=True,
    )

    m_code_stbd = np.where(
        fuse_stbd,
        np.maximum.reduce([
            sample_2d(po_stbd, Y, Z, code_u_range, code_v_range),
            sample_2d(s_stbd, Y, Z, code_u_range, code_v_range),
            sample_2d(ser_stbd, Y, Z, code_u_range, code_v_range),
        ]),
        0.0,
    )
    m_code_port = np.where(
        fuse_port,
        np.maximum.reduce([
            sample_2d(po_port, Y, Z, code_u_range, code_v_range),
            sample_2d(s_port, Y, Z, code_u_range, code_v_range),
            sample_2d(ser_port, Y, Z, code_u_range, code_v_range),
        ]),
        0.0,
    )
    codes_red = np.maximum(m_code_stbd, m_code_port)
    del po_stbd, po_port, s_stbd, s_port, ser_stbd, ser_port, m_code_stbd, m_code_port

    # --- E. Iconic R5868 "S for Sugar" Yellow Mission-Bomb Tally on Port Forward Nose ---
    nose_port = is_fuse & (X < -0.40) & (Nx < -0.45) & (Y > 2.8) & (Y < 5.6)
    tally_u_range = (3.1, 5.4)
    tally_v_range = (-0.36, 0.52)
    tally_2d = rasterize_bomb_tally(tally_u_range, tally_v_range, ppm=260)
    bomb_tally_y = np.where(nose_port, sample_2d(tally_2d, Y, Z, tally_u_range, tally_v_range), 0.0)
    del tally_2d

    # --- F. Upper Wing Non-Skid Walkways, Red Warning Borders & Yellow Fuel Cap Stencils ---
    not_nac = (np.abs(absX - NACELLE_X[0]) > 0.80) & (np.abs(absX - NACELLE_X[1]) > 0.80)
    wing_walk_m = np.where(
        is_wing & (Nz > 0.45) & (absX > 0.96) & (absX < 6.80) & not_nac & (c_frac > 0.46) & (c_frac < 0.62),
        smoothstep(0.96, 1.00, absX) * smoothstep(6.80, 6.75, absX)
        * smoothstep(0.46, 0.48, c_frac) * smoothstep(0.62, 0.60, c_frac),
        0.0,
    )
    walk_red_line = np.where(
        is_wing_all & (Nz > 0.45) & (absX > 0.94) & (absX < 8.65) & (
            (np.abs(c_frac - 0.73) < 0.0075)
            | ((np.abs(c_frac - 0.448) < 0.0060) & (absX < 6.84) & not_nac)
            | ((np.abs(c_frac - 0.632) < 0.0060) & (absX < 6.84) & not_nac)
        ),
        0.86,
        0.0,
    )
    # Yellow fuel-filler cap rings along upper wing main tank bays (3 per wing!)
    cap_d = np.full((H, W), 1.0, dtype=np.float32)
    for fx, cf_cap in ((2.05, 0.30), (5.20, 0.30), (6.15, 0.30)):
        le_c, te_c = wing_le_te_lancaster(np.array(fx, dtype=np.float32))
        y_cap = float(le_c - cf_cap * (le_c - te_c))
        cap_d = np.minimum(cap_d, np.hypot(absX - fx, Y - y_cap))
    fuel_ring = np.where(
        is_wing & (Nz > 0.45) & (cap_d < 0.088),
        smoothstep(0.088, 0.074, cap_d) * smoothstep(0.050, 0.060, cap_d),
        0.0,
    )

    # Composite markings onto albedo
    mark_grain = 0.94 + 0.10 * (n_mid[:, :, None] - 0.5) + 0.04 * (n_fine[:, :, None] - 0.5)
    yellow_all = np.maximum(fr_yellow, bomb_tally_y)
    blue_all = np.maximum.reduce([wr_blue, fr_blue, ff_blue])
    white_all = np.maximum(fr_white, ff_white)
    red_all = np.maximum.reduce([wr_red, fr_red, ff_red, codes_red])

    albedo = albedo * (1.0 - yellow_all[:, :, None]) + (COL_RAF_YELLOW[None, None, :] * mark_grain) * yellow_all[:, :, None]
    albedo = albedo * (1.0 - blue_all[:, :, None]) + (COL_RAF_BLUE[None, None, :] * mark_grain) * blue_all[:, :, None]
    albedo = albedo * (1.0 - white_all[:, :, None]) + (COL_RAF_WHITE[None, None, :] * mark_grain) * white_all[:, :, None]
    albedo = albedo * (1.0 - red_all[:, :, None]) + (COL_RAF_RED[None, None, :] * mark_grain) * red_all[:, :, None]

    walk_col = albedo * 0.62 + COL_WALKWAY[None, None, :] * (0.34 + 0.14 * n_fine[:, :, None])
    albedo = albedo * (1.0 - wing_walk_m[:, :, None]) + walk_col * wing_walk_m[:, :, None]
    albedo = albedo * (1.0 - walk_red_line[:, :, None]) + COL_STENCIL_RED[None, None, :] * walk_red_line[:, :, None]
    albedo = albedo * (1.0 - fuel_ring[:, :, None]) + COL_STENCIL_YELLOW[None, None, :] * fuel_ring[:, :, None]

    marking_mask = np.clip(yellow_all + blue_all + white_all + red_all + walk_red_line + fuel_ring, 0.0, 1.0)
    del fr_yellow, bomb_tally_y, yellow_all, wr_blue, wr_red, fr_blue, fr_white, fr_red, ff_red, ff_white, ff_blue, codes_red

    # =========================================================================
    # 4. 4K PHYSICAL RELIEF: FLUSH PANEL SEAMS, RAISED RIVETS, FABRIC RIBS, DZUS
    # =========================================================================
    print("[lancaster-skin] Synthesizing 4K recessed panel seams, raised rivets, fabric ribs & Dzus...")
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
        ew = 0.42 if fy > 2.5 else 0.20
        add_groove(np.abs(Y - float(fy)), is_fuse, 0.0038, 0.46, 0.30, edge_wear=ew)
    for fz in fuse_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fuse & (Y > -12.8) & (Y < 6.2), 0.0034, 0.38, 0.24, edge_wear=0.22)

    # Iconic 33-ft belly bomb-bay doors (Y in [-6.0, +4.0], i.e. s in [3.2, 13.2])
    in_bomb_bay = is_fuse & (Y >= -6.05) & (Y <= 4.05) & (Nz < -0.35) & (absX < 0.85)
    add_groove(absX, in_bomb_bay, 0.0070, 0.68, 0.46, edge_wear=0.45)
    add_groove(np.abs(absX - 0.68), in_bomb_bay, 0.0055, 0.56, 0.38, edge_wear=0.32)
    for by in (-6.0, -3.5, -1.0, 1.5, 4.0):
        add_groove(np.abs(Y - by), in_bomb_bay, 0.0045, 0.48, 0.32, edge_wear=0.28)

    # Starboard aft crew entry door & forward fuselage service hatches
    for hy0, hy1, hz0, hz1, side_cond in (
        (-10.45, -9.65, -0.98, 0.22, (X > 0.45) & (Nx > 0.50)),   # Starboard crew entry door
        (4.10, 4.85, -1.10, -0.50, np.abs(Nx) > 0.55),             # Forward nose service hatch
        (1.60, 2.35, -1.10, -0.45, np.abs(Nx) > 0.55),             # Equipment access hatch
    ):
        hd = np.minimum(
            np.minimum(np.abs(Y - hy0), np.abs(Y - hy1)) + np.where((Z >= hz0) & (Z <= hz1), 0.0, 1.0),
            np.minimum(np.abs(Z - hz0), np.abs(Z - hz1)) + np.where((Y >= hy0) & (Y <= hy1), 0.0, 1.0),
        )
        add_groove(hd, is_fuse & side_cond, 0.0040, 0.56, 0.38, edge_wear=0.55)

    # Wing spars (24%, 54%, 75% chord) & chordwise skin joints
    for cf_s, dep in ((0.24, 0.50), (0.54, 0.40), (0.75, 0.52)):
        add_groove(np.abs(c_frac - cf_s) * chord, is_wing_all & (absX > 0.90) & (absX < 15.1), 0.0040, dep, 0.32, edge_wear=0.30)
    for wx in wing_x_stops:
        add_groove(np.abs(absX - float(wx)), is_wing_all & (c_frac > 0.04) & (c_frac < 0.96), 0.0036, 0.40, 0.26, edge_wear=0.24)

    # Under-wing fuel-tank access hatches
    for ax0, ax1 in ((1.35, 2.65), (4.65, 6.10), (8.60, 9.80)):
        wd = np.minimum(
            np.minimum(np.abs(absX - ax0), np.abs(absX - ax1)) + np.where((c_frac >= 0.28) & (c_frac <= 0.50), 0.0, 1.0),
            np.minimum(np.abs(c_frac - 0.28) * chord, np.abs(c_frac - 0.50) * chord)
            + np.where((absX >= ax0) & (absX <= ax1), 0.0, 1.0),
        )
        add_groove(wd, is_wing & (Nz < -0.45), 0.0038, 0.48, 0.34, edge_wear=0.42)

    # 4 Rolls-Royce Merlin XX inline cowling panel seams & quick-release Dzus fasteners
    for ny_st in nac_y_stops:
        ew = 0.72 if ny_st < 2.20 else 0.24
        add_groove(np.abs(nac_dy - float(ny_st)), is_nacelle, 0.0038, 0.54, 0.38, edge_wear=ew)
    for n_ang in (-2.2, -1.1, 0.0, 1.1, 2.2):
        ang_d = np.abs(((nac_ang - n_ang + math.pi) % math.tau) - math.pi) * 0.64
        add_groove(ang_d, is_nacelle & (nac_dy > 0.25) & (nac_dy < 4.80), 0.0035, 0.40, 0.28, edge_wear=0.34)

    # Quick-release Dzus fasteners around Merlin cowling side/top panels
    dzus_ang_mod = np.abs(((nac_ang * 0.64 + 0.060) % 0.12) - 0.060)
    dzus_d = np.minimum(
        np.hypot(np.abs(nac_dy - 0.55), dzus_ang_mod),
        np.hypot(np.abs(nac_dy - 1.30), dzus_ang_mod),
    )
    dzus_ring = np.where(is_nacelle & (nac_dy < 1.85), np.exp(-((dzus_d - 0.009) / 0.0030) ** 2), 0.0)
    dzus_ctr = np.where(is_nacelle & (nac_dy < 1.85), 1.0 - smoothstep(0.0055, 0.0095, dzus_d), 0.0)
    height[:] -= dzus_ring * 0.42
    height[:] += dzus_ctr * 0.14
    cavity[:] *= 1.0 - dzus_ring * 0.32

    # Tailplane & twin oval fin panel seams + rudder trim tab outline
    for tx in (1.2, 2.4, 3.6, 4.6):
        add_groove(np.abs(absX - tx), is_tailplane | is_elevator, 0.0034, 0.36, 0.24)
    add_groove(np.abs(Y - (-11.10)), is_tailplane, 0.0034, 0.38, 0.24)
    for fz in fin_z_stops:
        add_groove(np.abs(Z - float(fz)), is_fin_all, 0.0034, 0.38, 0.24)
    add_groove(np.abs(Y - (-10.98)), is_fin, 0.0034, 0.40, 0.26)
    rt_d = np.minimum(
        np.minimum(np.abs(Z - 0.00), np.abs(Z - 1.30)) + np.where(Y < -11.68, 0.0, 1.0),
        np.abs(Y - (-11.68)) + np.where((Z >= 0.00) & (Z <= 1.30), 0.0, 1.0),
    )
    add_groove(rt_d, is_rudder, 0.0035, 0.45, 0.32)

    # Authentic doped-linen fabric rib-stitching scallops on ailerons, elevators & rudders
    rib_wing = np.cos(absX * 26.0) * 0.080
    rib_tail = np.cos(absX * 28.0) * 0.075
    rib_rudd = np.cos(Z * 28.0) * 0.075
    height[:] += np.where(is_aileron, rib_wing, 0.0)
    height[:] += np.where(is_elevator, rib_tail, 0.0)
    height[:] += np.where(is_rudder, rib_rudd, 0.0)

    # Raised/flush rivet rows bordering fuselage stringers, wing spars & Merlin nacelle rings
    riv_y = np.abs(((Y + 0.042) % 0.084) - 0.042)
    riv_x = np.abs(((absX + 0.045) % 0.090) - 0.045)

    riv_fuse_d = np.full((H, W), 1.0, dtype=np.float32)
    for rz in fuse_z_stops:
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Z - float(rz)) - 0.022, riv_y))
    riv_fuse = np.where(is_fuse, 1.0 - smoothstep(0.0042, 0.0078, riv_fuse_d), 0.0)

    riv_wing_d = np.minimum(
        np.hypot(np.abs((c_frac - 0.24) * chord) - 0.024, riv_x),
        np.hypot(np.abs((c_frac - 0.75) * chord) - 0.024, riv_x),
    )
    riv_wing = np.where(is_wing, 1.0 - smoothstep(0.0042, 0.0078, riv_wing_d), 0.0)

    riv_nac_d = np.minimum(
        np.hypot(np.abs(nac_dy - 1.30) - 0.022, np.abs(((nac_ang * 0.64 + 0.034) % 0.068) - 0.034)),
        np.hypot(np.abs(nac_dy - 2.15) - 0.022, np.abs(((nac_ang * 0.64 + 0.034) % 0.068) - 0.034)),
    )
    riv_nac = np.where(is_nacelle, 1.0 - smoothstep(0.0042, 0.0078, riv_nac_d), 0.0)

    riv_all = np.maximum.reduce([riv_fuse, riv_wing, riv_nac])
    # Raised mushroom-head rivets along aft fuselage & dimpled flush rivets forward!
    riv_sign = np.where(is_fuse & (Y < -2.2), +0.16, -0.15).astype(np.float32)
    height[:] += riv_all * riv_sign
    cavity[:] *= 1.0 - riv_all * 0.09

    # Stressed-skin oil-canning across the large slab-sided Lancaster fuselage & wing bays
    oil_can = (
        np.sin(Y * 5.4 + n_broad * 3.0) * np.sin((absX + Z) * 6.2 + n_mid * 2.4) * 0.048
        + (n_mid - 0.5) * 0.034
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
    # 5. PHYSICALLY BASED RAF NIGHT ORM + 4x MERLIN XX EXHAUST & GLYCOL/OIL
    # =========================================================================
    print("[lancaster-skin] Computing RAF Night PBR ORM & 4x Merlin XX exhaust/oil weathering...")

    up_rough = (
        0.65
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

    # --- A. 4x Rolls-Royce Merlin XX Flame-Damper Exhaust Soot Plumes ---
    # Twin shrouded 6-stack exhaust manifolds on BOTH flanks of all 4 Merlin nacelles!
    # Classic Lancaster signature: heavy charcoal + pale 100-octane leaded-fuel grey streaks
    # streaming back over the upper wings & nacelle flanks!
    soot_core = np.zeros((H, W), dtype=np.float32)
    soot_halo = np.zeros((H, W), dtype=np.float32)
    soot_lead = np.zeros((H, W), dtype=np.float32)

    for ex_x, ex_fy in zip(NACELLE_X, NACELLE_FRONT_Y):
        # Exhaust manifolds run from front+0.44 to front+1.60 -> soot starts at Y = ex_fy - 0.60
        y_exit = ex_fy - 0.70
        d_aft = np.clip(y_exit - Y, 0.0, 6.2)
        for flank_dx in (-0.64, +0.64):
            dx_e = absX - (ex_x + flank_dx)
            sig_x = 0.26 + 0.22 * (d_aft / 4.6)
            trail = smoothstep(0.0, 0.30, d_aft) * (1.0 - smoothstep(2.40, 5.95, d_aft))
            turb = 0.78 + 0.38 * n_stream + 0.18 * (n_fine - 0.5)

            plume_up = (is_nacelle | is_wing_all) & (Y < y_exit + 0.25) & (Y > y_exit - 6.20)
            sc = np.where(plume_up, np.exp(-((dx_e / sig_x) ** 2)) * trail * turb * 0.72, 0.0)
            sh = np.where(plume_up, np.exp(-((dx_e / (sig_x * 1.85)) ** 2)) * trail * (0.68 + 0.32 * n_broad) * 0.46, 0.0)
            sl = np.where(
                plume_up,
                np.exp(-((dx_e / (sig_x * 0.48)) ** 2))
                * smoothstep(0.0, 0.25, d_aft) * (1.0 - smoothstep(1.30, 3.40, d_aft)) * 0.36,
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

    # --- B. Merlin XX Glycol & Oil Seepage Streaks (Chin Radiators, Nacelle Bellies & Bomb-Bay) ---
    oil_streaks = smoothstep(0.50, 0.76, 0.60 * n_stream + 0.40 * n_stream_fine)
    oil_nac = np.where(is_nacelle & (Nz < -0.15) & (nac_dy > 0.45), oil_streaks * 0.56, 0.0)
    oil_belly = np.where(is_fuse & (Nz < -0.55) & (Y > -6.0) & (Y < 4.0), oil_streaks * 0.32, 0.0)
    oil_w = np.maximum(oil_nac, oil_belly)
    albedo = albedo * (1.0 - oil_w[:, :, None]) + COL_OIL[None, None, :] * oil_w[:, :, None]
    roughness = roughness * (1.0 - oil_w) + 0.26 * oil_w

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
    print("[lancaster-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "lancaster-b1_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "lancaster-b1_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "lancaster-b1_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "lancaster-b1_camo_ao.png", optimize=True)

    upper_wing = is_wing & (Nz > 0.5) & valid
    night_fuse = is_fuse & (camo_w < 0.1) & valid
    print(
        f"  [stats] upper-wing rough: {roughness[upper_wing].mean():.3f} "
        f"(metallic {metallic[upper_wing].mean():.3f}), "
        f"night-fuse rough: {roughness[night_fuse].mean():.3f}, "
        f"soot max: {soot_core.max():.2f}"
    )
    for fn in (
        "lancaster-b1_paint_albedo.png",
        "lancaster-b1_camo_normal.png",
        "lancaster-b1_camo_orm.png",
        "lancaster-b1_camo_ao.png",
    ):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_lancaster_b1_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
