"""4K photoreal PBR surface & paint synthesizer for the showcase Spitfire LF Mk IXc.

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`spitfire_camo_ao.png`) baked by `build_spitfire.py`
and writes:

    <texture_dir>/spitfire_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/spitfire_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/spitfire_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/spitfire_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity:
    Supermarine Spitfire LF Mk IXc, serial MK392, codes JE-J
    Wing Commander J.E. 'Johnnie' Johnson, No. 144 (RCAF) Wing, 83 Group, 2nd TAF
    Late May 1944 (pre-D-Day: RAF Temperate Day Fighter Scheme without invasion stripes;
    SHAEF/AEAF invasion stripes were applied overnight 5/6 June 1944).

Usage:
    python3 tools/blender/build_spitfire_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


# ---------------------------------------------------------------------------
# Calibrated RAF Day Fighter Scheme colours (sRGB 0..1, daylight-calibrated)
# ---------------------------------------------------------------------------

COL_DARK_GREEN = np.array([68, 78, 52], dtype=np.float32) / 255.0        # BS 381C 241 MAP Dark Green (ACES calibrated)
COL_OCEAN_GREY = np.array([96, 106, 114], dtype=np.float32) / 255.0      # BS 381C 629 MAP Ocean Grey (ACES calibrated)
COL_MED_SEA_GREY = np.array([138, 144, 149], dtype=np.float32) / 255.0   # BS 381C 637 MAP Medium Sea Grey
COL_SKY = np.array([178, 187, 156], dtype=np.float32) / 255.0            # BS 381C 210 MAP Sky Type S
COL_YELLOW = np.array([204, 154, 38], dtype=np.float32) / 255.0          # BS 381C 356 ID Yellow
COL_RAF_RED = np.array([132, 40, 35], dtype=np.float32) / 255.0          # RAF Dull Red
COL_RAF_BLUE = np.array([34, 46, 86], dtype=np.float32) / 255.0          # RAF Dull Blue
COL_RAF_WHITE = np.array([214, 212, 204], dtype=np.float32) / 255.0      # Off-white insignia
COL_SERIAL_BLK = np.array([28, 29, 30], dtype=np.float32) / 255.0        # Matte black serial
COL_WALKWAY = np.array([32, 33, 32], dtype=np.float32) / 255.0           # Walkway stencil
COL_GUN_PATCH = np.array([142, 42, 34], dtype=np.float32) / 255.0        # Red doped fabric patch
COL_ALUMINIUM = np.array([176, 181, 184], dtype=np.float32) / 255.0      # Bare Alclad duralumin
COL_SOOT_DARK = np.array([34, 31, 29], dtype=np.float32) / 255.0         # Charcoal exhaust soot
COL_SOOT_LEAD = np.array([112, 105, 96], dtype=np.float32) / 255.0       # Leaded-fuel core deposit
COL_OIL = np.array([26, 23, 19], dtype=np.float32) / 255.0               # Dark engine oil/glycol
COL_DIRT = np.array([94, 84, 68], dtype=np.float32) / 255.0              # Wing-root dust/boot grime
COL_WHEEL_WELL = np.array([42, 47, 41], dtype=np.float32) / 255.0        # Shaded interior wheel bay


# ---------------------------------------------------------------------------
# Fast deterministic 3D / 2D smooth value noise (NumPy, no SciPy needed)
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
    # Smoothstep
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
# Authentic RAF Air Ministry squared-chamfer block glyphs (pure vector)
# ---------------------------------------------------------------------------


def draw_raf_glyph(draw: ImageDraw.ImageDraw, ch: str, x0: float, y0: float, w: float, h: float, stroke: float, fill: int = 255) -> None:
    """Draw an authentic 1944 RAF squared-chamfer block character inside [x0, x0+w] x [y0, y0+h]."""
    s = stroke
    c = s * 0.72  # 45-deg outer corner chamfer
    x1 = x0 + w
    y1 = y0 + h
    ym = 0.5 * (y0 + y1)
    xm = 0.5 * (x0 + x1)

    def rect(ax, ay, bx, by):
        draw.rectangle([ax, ay, bx, by], fill=fill)

    def poly(pts):
        draw.polygon(pts, fill=fill)

    if ch == "J":
        # Right vertical stem, chamfered bottom hook, short left upturned foot
        poly([
            (x1 - s, y0), (x1, y0), (x1, y1 - c), (x1 - c, y1),
            (x0 + c, y1), (x0, y1 - c), (x0, y1 - h * 0.34), (x0 + s, y1 - h * 0.34),
            (x0 + s, y1 - s), (x1 - s, y1 - s),
        ])
    elif ch == "E":
        rect(x0, y0, x0 + s, y1)
        rect(x0, y0, x1, y0 + s)
        rect(x0, ym - s * 0.5, x1 - s * 0.65, ym + s * 0.5)
        rect(x0, y1 - s, x1, y1)
    elif ch == "M":
        rect(x0, y0, x0 + s, y1)
        rect(x1 - s, y0, x1, y1)
        poly([
            (x0, y0), (x0 + s, y0), (xm + s * 0.35, ym + s * 0.4),
            (xm - s * 0.35, ym + s * 0.4),
        ])
        poly([
            (x1 - s, y0), (x1, y0), (xm + s * 0.35, ym + s * 0.4),
            (xm - s * 0.35, ym + s * 0.4),
        ])
        rect(xm - s * 0.4, ym - s * 0.1, xm + s * 0.4, ym + s * 0.55)
    elif ch == "K":
        rect(x0, y0, x0 + s, y1)
        poly([(x0 + s * 0.7, ym + s * 0.1), (x1 - s * 0.8, y0), (x1, y0), (x0 + s, ym + s * 0.7)])
        poly([(x0 + s * 0.9, ym - s * 0.2), (x0 + s * 1.4, ym - s * 0.5), (x1, y1), (x1 - s * 0.95, y1)])
    elif ch == "3":
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.5), (x1 - c * 0.6, ym),
            (x1, ym + c * 0.5), (x1, y1 - c), (x1 - c, y1), (x0, y1),
            (x0, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.45),
            (x0 + w * 0.28, ym + s * 0.45), (x0 + w * 0.28, ym - s * 0.45),
            (x1 - s, ym - s * 0.45), (x1 - s, y0 + s), (x0, y0 + s),
        ])
    elif ch == "9":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c), (x1 - c, y1),
            (x0 + c * 0.5, y1), (x0 + c * 0.5, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.4),
            (x0 + c, ym + s * 0.4), (x0, ym + s * 0.4 - c), (x0, y0 + c),
        ])
        # Punch inner upper hole
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.4], fill=0)
    elif ch == "2":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.3),
            (x1 - c * 0.7, ym + s * 0.3), (x0 + s * 1.1, y1 - s), (x1, y1 - s), (x1, y1),
            (x0, y1), (x0, y1 - s * 0.8), (x1 - s, ym - s * 0.2), (x1 - s, y0 + s),
            (x0 + s, y0 + s), (x0 + s, y0 + h * 0.28), (x0, y0 + h * 0.28), (x0, y0 + c),
        ])


def rasterize_raf_string(
    text: str,
    y_centers_m: list[float],
    z_center_m: float,
    height_m: float,
    width_m: float,
    stroke_m: float,
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 240,
    mirror_u: bool = False,
) -> np.ndarray:
    """Rasterize RAF block characters into a side-view float mask [0, 1].
    u = model Y (+Y nose), v = model Z (+Z up).
    If mirror_u is False (port view, nose left -> +Y is left? No: u increases left->right
    as model Y increases; for port side looking from -X toward +X, nose (+Y) is on the LEFT,
    so left-to-right on port side corresponds to DECREASING model Y!).
    """
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)

    # Render each glyph in its own local upright box (reading left-to-right),
    # then flip horizontally if viewing port side so it reads left-to-right on the aircraft!
    gw = int(round(width_m * ppm))
    gh = int(round(height_m * ppm))
    gs = max(2, int(round(stroke_m * ppm)))
    for ch, yc in zip(text, y_centers_m):
        if ch == " ":
            continue
        glyph = Image.new("L", (gw + 4, gh + 4), 0)
        gd = ImageDraw.Draw(glyph)
        draw_raf_glyph(gd, ch, 2, 2, gw, gh, gs, fill=255)
        if mirror_u:
            # Port side: looking from -X, +Y (nose) is to the LEFT, so increasing u (+Y)
            # goes right-to-left on screen -> mirror glyph in u!
            glyph = glyph.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        px = int(round((yc - u0) * ppm - (gw + 4) * 0.5))
        py = int(round((v1 - z_center_m) * ppm - (gh + 4) * 0.5))
        img.paste(glyph, (px, py), glyph)

    # Slight anti-alias spray softness (~0.6 px)
    img = img.filter(ImageFilter.GaussianBlur(0.65))
    return np.asarray(img, dtype=np.float32) / 255.0


# ---------------------------------------------------------------------------
# Soft-edged 2D projection maps (camouflage pattern A + markings)
# ---------------------------------------------------------------------------


def build_camo_plan_mask(u_range=(-5.8, 5.8), v_range=(-5.4, 4.5), ppm=160) -> np.ndarray:
    """RAF Day Fighter Scheme Pattern A (Dark Green mask in [0, 1] over Ocean Grey)
    in top plan view (u = X starboard, v = Y nose), with 3.5 cm feathered spray edges."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)

    def poly_m(pts):
        px = [((x - u0) * ppm, (v1 - y) * ppm) for x, y in pts]
        draw.polygon(px, fill=255)

    # Authentic RAF Spitfire LF Mk IX Pattern A Dark Green disruptive shapes:
    # 1. Forward nose cowling band (curving over Merlin cowl & port wing leading edge)
    poly_m([
        (-0.55, 3.85), (0.55, 3.85), (0.55, 2.72), (0.25, 2.48),
        (-0.12, 2.42), (-0.55, 2.68),
    ])
    # 2. Starboard inner wing + forward cockpit shoulder patch
    poly_m([
        (0.18, 2.28), (1.35, 2.28), (2.25, 2.12), (2.78, 1.48),
        (2.90, 0.50), (2.15, -0.18), (1.10, -0.45), (0.22, -0.45),
        (-0.08, 0.35), (-0.15, 1.45),
    ])
    # 3. Starboard outer wingtip band
    poly_m([
        (3.65, 2.15), (4.65, 1.98), (5.55, 1.50), (5.75, 0.70),
        (5.45, 0.05), (4.75, -0.10), (4.25, 0.30), (3.85, 1.15),
    ])
    # 4. Port mid-wing diagonal band (crossing from wing root forward to outboard mid-chord)
    poly_m([
        (-1.45, 2.30), (-2.65, 2.18), (-3.55, 1.95), (-4.05, 1.35),
        (-3.65, 0.45), (-2.85, -0.25), (-1.75, -0.40), (-1.25, 0.35),
        (-1.05, 1.35),
    ])
    # 5. Port outer wingtip tip patch
    poly_m([
        (-4.85, 1.75), (-5.75, 1.45), (-5.75, 0.35), (-5.10, 0.15),
        (-4.75, 0.85),
    ])
    # 6. Rear fuselage mid-spine Dark Green band (wrapping across cockpit aft to roundel)
    poly_m([
        (-0.55, -0.42), (0.55, -0.42), (0.55, -1.78), (0.15, -2.02),
        (-0.55, -1.68),
    ])
    # 7. Aft fuselage / tailplane port & starboard disruptive bands
    poly_m([
        (-0.55, -2.85), (0.55, -2.85), (0.55, -3.72), (-0.55, -3.55),
    ])
    # Starboard tailplane green band
    poly_m([
        (0.0, -3.55), (0.85, -3.55), (1.70, -4.05), (1.70, -4.95),
        (0.55, -4.95), (0.0, -4.45),
    ])
    # Port tailplane outer green band
    poly_m([
        (-0.75, -3.60), (-1.70, -3.90), (-1.70, -4.90), (-1.05, -4.90),
        (-0.60, -4.35),
    ])

    # Authentic soft airbrushed edge (~3.8 cm feather)
    blur_px = 0.038 * ppm
    img = img.filter(ImageFilter.GaussianBlur(blur_px))
    return np.asarray(img, dtype=np.float32) / 255.0


def build_camo_side_mask(side: int, u_range=(-5.4, 4.5), v_range=(-0.9, 1.8), ppm=180) -> np.ndarray:
    """RAF Day Fighter Pattern A Dark Green mask on fuselage & fin side elevation
    (u = Y nose, v = Z up). side = +1 starboard, -1 port."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)
    draw = ImageDraw.Draw(img)

    def poly_m(pts):
        px = [((y - u0) * ppm, (v1 - z) * ppm) for y, z in pts]
        draw.polygon(px, fill=255)

    if side > 0:
        # Starboard side (matches top Pattern A wrap-around cleanly!)
        poly_m([(3.85, 0.90), (2.68, 0.90), (2.42, 0.22), (2.82, -0.35), (3.85, -0.35)])
        poly_m([(1.85, 0.95), (0.15, 1.15), (-0.42, 0.95), (-0.45, -0.35), (1.55, -0.35)])
        poly_m([(-0.45, 1.05), (-1.78, 0.95), (-2.05, 0.12), (-1.62, -0.40), (-0.52, -0.40)])
        poly_m([(-2.82, 0.95), (-3.75, 0.95), (-3.95, 0.10), (-3.45, -0.40), (-2.68, -0.40)])
        # Fin/rudder green upper-rear band
        poly_m([(-4.10, 1.75), (-5.20, 1.75), (-5.20, 0.55), (-4.55, 0.45), (-4.20, 0.95)])
    else:
        # Port side (mirror-asymmetric authentic Pattern A!)
        poly_m([(3.85, 0.90), (2.68, 0.90), (2.55, 0.15), (3.10, -0.35), (3.85, -0.35)])
        poly_m([(1.15, 0.95), (-0.05, 1.15), (-0.45, 0.95), (-0.30, -0.35), (0.95, -0.35)])
        poly_m([(-0.48, 1.05), (-1.72, 0.95), (-1.85, 0.05), (-1.35, -0.40), (-0.45, -0.40)])
        poly_m([(-2.78, 0.95), (-3.65, 0.95), (-3.85, 0.12), (-3.32, -0.40), (-2.62, -0.40)])
        # Fin/rudder green band
        poly_m([(-4.05, 1.75), (-5.20, 1.75), (-5.20, 0.48), (-4.48, 0.48), (-4.18, 0.98)])

    img = img.filter(ImageFilter.GaussianBlur(0.036 * ppm))
    return np.asarray(img, dtype=np.float32) / 255.0


def sample_2d(img: np.ndarray, u: np.ndarray, v: np.ndarray, u_range: tuple[float, float], v_range: tuple[float, float]) -> np.ndarray:
    """Bilinear sample of a 2D float32 mask where col = (u-u0)/(u1-u0)*(W-1), row = (v1-v)/(v1-v0)*(H-1)."""
    H, W = img.shape
    u0, u1 = u_range
    v0, v1 = v_range
    fx = np.clip((u - u0) / (u1 - u0) * (W - 1), 0.0, W - 1.001)
    fy = np.clip((v1 - v) / (v1 - v0) * (H - 1), 0.0, H - 1.001)
    ix = fx.astype(np.int32)
    iy = fy.astype(np.int32)
    dx = fx - ix
    dy = fy - iy
    v00 = img[iy, ix]
    v10 = img[iy, ix + 1]
    v01 = img[iy + 1, ix]
    v11 = img[iy + 1, ix + 1]
    return (v00 * (1.0 - dx) + v10 * dx) * (1.0 - dy) + (v01 * (1.0 - dx) + v11 * dx) * dy


# ---------------------------------------------------------------------------
# Approximate Spitfire elliptical wing chord helper (for panel/spar lines)
# ---------------------------------------------------------------------------


def wing_le_te(abs_x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Smooth analytical approximation of MH434's elliptical wing LE and TE Y (m)."""
    t = np.clip(abs_x / 5.615, 0.0, 0.999)
    # Measured from MH434 audit:
    # x=0.8: y=-0.26..2.19; x=1.5: -0.21..2.19; x=2.5: -0.09..2.18;
    # x=3.5: +0.11..2.10; x=4.5: +0.43..1.96; x=5.2: +0.80..1.80
    ell = np.sqrt(np.maximum(1e-4, 1.0 - t * t))
    # Mid-chord sweeps slightly forward toward tip; LE curves gently aft outboard
    mid_y = 0.96 + 0.36 * (t ** 2.2)
    half_c = 1.245 * ell
    le_y = mid_y + half_c * 0.94
    te_y = mid_y - half_c * 1.04
    return le_y, te_y


# ---------------------------------------------------------------------------
# Main 4K photoreal skin synthesizer
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, texture_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("[skin] Loading 4K baked geometry buffers...")
    pos = np.load(cache / "pos.npy") - 10.0          # (4096, 4096, 3) world XYZ metres
    nrm = np.load(cache / "nrm.npy") * 2.0 - 1.0     # (4096, 4096, 3) world normal
    tag_raw = np.load(cache / "tag.npy")             # (4096, 4096, 2) R=tag/10, G=valid
    H, W = pos.shape[:2]

    # Normalize normals safely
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
    # Tags: 0=fuselage, 1=wing/fillet/details, 2=fabric_tail, 3=spinner,
    #       4=canopy_frame, 5=flap/aileron, 6=gear_door, 7=fin, 8=tailplane
    del pos, nrm, tag_raw, nlen

    # Load 2K Cycles AO and upsample smoothly to 4K for crevices
    ao_path = out / "spitfire_camo_ao.png"
    if ao_path.exists():
        ao_2k = np.asarray(Image.open(ao_path).convert("L"), dtype=np.float32) / 255.0
        ao_4k = np.asarray(
            Image.fromarray((ao_2k * 255.0).astype(np.uint8)).resize((W, H), Image.Resampling.BILINEAR),
            dtype=np.float32,
        ) / 255.0
    else:
        ao_4k = np.ones((H, W), dtype=np.float32)

    print("[skin] Generating multi-scale 3D noise fields...")
    # Low/mid/high frequency deterministic 3D noise (seamless across all UV islands!)
    n_broad = value_noise_3d(X, Y, Z, 1.6, 101)
    n_mid = value_noise_3d(X, Y, Z, 6.5, 202)
    n_fine = value_noise_3d(X, Y, Z, 26.0, 303)
    n_micro = value_noise_3d(X, Y, Z, 95.0, 404)

    # =========================================================================
    # 1. CAMOUFLAGE BASE (RAF Day Fighter Pattern A: Dark Green / Ocean Grey / MSG)
    # =========================================================================
    print("[skin] Painting RAF Temperate Day Fighter camouflage & MK392 JE-J markings...")
    plan_u, plan_v = (-5.8, 5.8), (-5.4, 4.5)
    side_u, side_v = (-5.4, 4.5), (-0.9, 1.8)
    camo_plan = build_camo_plan_mask(plan_u, plan_v)
    camo_stbd = build_camo_side_mask(+1, side_u, side_v)
    camo_port = build_camo_side_mask(-1, side_u, side_v)

    g_plan = sample_2d(camo_plan, X, Y, plan_u, plan_v)
    g_stbd = sample_2d(camo_stbd, Y, Z, side_u, side_v)
    g_port = sample_2d(camo_port, Y, Z, side_u, side_v)
    g_side = np.where(X >= 0.0, g_stbd, g_port)

    # Blend side projection smoothly on vertical fuselage/fin/rudder walls
    is_fuse_or_fin = (tag == 0) | (tag == 7) | ((tag == 2) & (absX < 0.14))
    w_side = np.where(is_fuse_or_fin, smoothstep(0.35, 0.72, np.abs(Nx)), 0.0)
    green_mask = g_plan * (1.0 - w_side) + g_side * w_side
    del g_plan, g_stbd, g_port, g_side

    # Upper vs underside Medium Sea Grey demarcation
    # Fuselage underside demarcation line gently undulates along lower belly/chin:
    demarc_z = np.where(
        Y > 1.5,
        -0.16 - 0.04 * smoothstep(1.5, 3.6, Y),
        -0.18 - 0.04 * smoothstep(-1.0, -4.3, Y),
    ) + 0.025 * (n_broad - 0.5)
    is_lower_fuse = is_fuse_or_fin & (Z < demarc_z) & (Y > -4.55)
    lower_fuse_w = np.where(is_fuse_or_fin & (Y > -4.55), 1.0 - smoothstep(demarc_z - 0.035, demarc_z + 0.035, Z), 0.0)
    # Wing, tailplane, flaps, ailerons, radiators, chin intake, gear doors:
    is_wing_or_tail = (tag == 1) | (tag == 5) | (tag == 8) | ((tag == 2) & (absX >= 0.14))
    lower_wing_w = np.where(is_wing_or_tail, smoothstep(0.05, -0.22, Nz), 0.0)
    # Chin carburettor intake & underwing radiator baths are Medium Sea Grey all over
    # (require Z < -0.26 or non-upward normal so the thin upper wing-root trailing edge
    # directly above the radiator never gets misclassified as radiator bath!).
    is_rad_or_chin = (tag == 1) & (
        ((absX < 0.22) & (Y > 1.65) & (Y < 2.95) & (Z < -0.35))
        | ((absX > 0.82) & (absX < 1.38) & (Y > -0.10) & (Y < 1.38) & (Z < -0.26) & (Nz < 0.35))
    )
    under_w = np.clip(np.maximum(lower_fuse_w, lower_wing_w), 0.0, 1.0)
    under_w = np.where(is_rad_or_chin | (tag == 6), 1.0, under_w)
    # Fin & rudder stay fully camouflaged (no MSG bottom on rudder tip)
    under_w = np.where((tag == 7) | ((tag == 2) & (absX < 0.14)), 0.0, under_w)

    # Compose base camo albedo
    upper_col = COL_OCEAN_GREY * (1.0 - green_mask[:, :, None]) + COL_DARK_GREEN * green_mask[:, :, None]
    albedo = upper_col * (1.0 - under_w[:, :, None]) + COL_MED_SEA_GREY * under_w[:, :, None]
    del upper_col

    # Subtle sun fading on upward-facing surfaces + organic tonal mottling
    sun_fade = 1.0 + 0.045 * np.clip(Nz, 0.0, 1.0) * (0.4 + 0.6 * n_broad)
    mottle = 0.945 + 0.075 * n_broad + 0.045 * (n_mid - 0.5) + 0.025 * (n_fine - 0.5)
    albedo *= (sun_fade * mottle)[:, :, None]

    # Per-panel subtle tonal & roughness shifts (makes individual removable
    # cowling panels, gun bays, and control surfaces read as separate metal sheets!)
    panel_id = (
        np.floor(Y * 1.45).astype(np.int32) * 13
        + np.floor(absX * 1.65).astype(np.int32) * 7
        + np.floor((Z + 1.0) * 3.0).astype(np.int32) * 3
        + tag.astype(np.int32) * 31
    )
    panel_hash = ((panel_id * 1103515245 + 12345) & 0x7FFF).astype(np.float32) / 32767.0
    panel_tone = 0.965 + 0.070 * panel_hash
    albedo *= panel_tone[:, :, None]

    # Sky Type S Spinner (tag == 3)
    is_spinner = (tag == 3)
    albedo = np.where(is_spinner[:, :, None], COL_SKY * (0.96 + 0.06 * n_mid[:, :, None]), albedo)

    # 18-in Sky Type S rear fuselage band (Y in [-3.62, -3.163], fuselage only)
    sky_band_w = np.where(
        (tag == 0),
        smoothstep(-3.635, -3.615, Y) * (1.0 - smoothstep(-3.173, -3.153, Y)),
        0.0,
    )
    albedo = albedo * (1.0 - sky_band_w[:, :, None]) + (COL_SKY * mottle[:, :, None]) * sky_band_w[:, :, None]

    # Wing leading-edge Identification Yellow (4 in = 0.105 m deep, |X| 2.02..5.45)
    le_y, te_y = wing_le_te(absX)
    chord = np.maximum(0.15, le_y - te_y)
    c_frac = (le_y - Y) / chord
    is_wing_skin = (tag == 1) & (absX > 0.45) & (Y > -0.45) & (Y < 2.25) & (Z > -0.32)
    le_yellow_w = np.where(
        is_wing_skin,
        smoothstep(2.01, 2.04, absX)
        * (1.0 - smoothstep(5.40, 5.46, absX))
        * (1.0 - smoothstep(0.095, 0.112, le_y - Y))
        * smoothstep(-0.04, 0.0, le_y - Y),
        0.0,
    )
    albedo = albedo * (1.0 - le_yellow_w[:, :, None]) + (COL_YELLOW * mottle[:, :, None]) * le_yellow_w[:, :, None]

    # =========================================================================
    # 2. NATIONAL INSIGNIA, MK392 JE-J CODES, SERIAL & STENCILS
    # =========================================================================
    def paint_disc(cx, cy, r_m, col, mask_cond):
        nonlocal albedo
        dist = np.hypot(X - cx, Y - cy)
        w = np.where(mask_cond, 1.0 - smoothstep(r_m - 0.006, r_m + 0.006, dist), 0.0)
        albedo = albedo * (1.0 - w[:, :, None]) + (col * (0.95 + 0.08 * n_mid[:, :, None])) * w[:, :, None]

    # Upper wing Type B roundels (56 in = 1.422 m Ø, ratio 2:5)
    upper_wing = (tag == 1) & (Nz > 0.35) & (absX > 2.0) & (Y > -0.2) & (Y < 2.2)
    for sx in (-1.0, 1.0):
        paint_disc(sx * 3.35, 1.05, 0.711, COL_RAF_BLUE, upper_wing)
        paint_disc(sx * 3.35, 1.05, 0.284, COL_RAF_RED, upper_wing)

    # Lower wing Type C roundels (32 in = 0.813 m Ø, ratio 3:4:8)
    lower_wing = (tag == 1) & (Nz < -0.35) & (absX > 2.4) & (Y > -0.2) & (Y < 2.2)
    for sx in (-1.0, 1.0):
        paint_disc(sx * 3.55, 1.08, 0.406, COL_RAF_BLUE, lower_wing)
        paint_disc(sx * 3.55, 1.08, 0.203, COL_RAF_WHITE, lower_wing)
        paint_disc(sx * 3.55, 1.08, 0.152, COL_RAF_RED, lower_wing)

    # Fuselage Type C1 roundels (36 in = 0.914 m Ø, ratio 3:4:8:9, centered Y=-1.78, Z=+0.16)
    fuse_side = (tag == 0) & (np.abs(Nx) > 0.45) & (Y < -0.4) & (Y > -3.7)
    r_fuse = np.hypot(Y - (-1.78), Z - 0.16)
    for r_m, col in (
        (0.457, COL_YELLOW),
        (0.406, COL_RAF_BLUE),
        (0.203, COL_RAF_WHITE),
        (0.152, COL_RAF_RED),
    ):
        w = np.where(fuse_side, 1.0 - smoothstep(r_m - 0.005, r_m + 0.005, r_fuse), 0.0)
        albedo = albedo * (1.0 - w[:, :, None]) + (col * (0.95 + 0.08 * n_mid[:, :, None])) * w[:, :, None]

    # Fin flash Type C (24 in x 24 in = 0.61 m x 0.61 m, ratio 11:2:11 red-white-blue)
    # Fin is tag==7 (plus rudder front edge tag==2 where absX < 0.14)
    fin_side = ((tag == 7) | ((tag == 2) & (absX < 0.14))) & (np.abs(Nx) > 0.45)
    ff_z = smoothstep(0.675, 0.688, Z) * (1.0 - smoothstep(1.285, 1.298, Z))
    # Leading edge (higher Y) is RED, narrow middle WHITE, trailing (lower Y) BLUE:
    # Y from -3.98 (front of flash) to -4.59 (rear of flash):
    ff_red = np.where(fin_side, ff_z * smoothstep(-4.265, -4.255, Y) * (1.0 - smoothstep(-3.985, -3.975, Y)), 0.0)
    ff_wht = np.where(fin_side, ff_z * smoothstep(-4.316, -4.306, Y) * (1.0 - smoothstep(-4.265, -4.255, Y)), 0.0)
    ff_blu = np.where(fin_side, ff_z * smoothstep(-4.595, -4.585, Y) * (1.0 - smoothstep(-4.316, -4.306, Y)), 0.0)
    for msk, col in ((ff_red, COL_RAF_RED), (ff_wht, COL_RAF_WHITE), (ff_blu, COL_RAF_BLUE)):
        albedo = albedo * (1.0 - msk[:, :, None]) + (col * (0.95 + 0.08 * n_mid[:, :, None])) * msk[:, :, None]

    # Squadron codes JE-J (24 in = 0.61 m tall, 4 in = 0.102 m stroke, Sky Type S)
    # Port side (X < 0, nose left -> mirror_u=True): J at -0.82, E at -1.16, [O at -1.78], J at -2.44 -> reads "JE [O] J"
    # Stbd side (X > 0, nose right -> mirror_u=False): J at -2.44, [O at -1.78], J at -1.16, E at -0.82 -> reads "J [O] JE"
    port_codes_img = rasterize_raf_string("JEJ", [-0.82, -1.16, -2.44], 0.16, 0.60, 0.30, 0.095, side_u, side_v, ppm=240, mirror_u=True)
    stbd_codes_img = rasterize_raf_string("JJE", [-2.44, -1.16, -0.82], 0.16, 0.60, 0.30, 0.095, side_u, side_v, ppm=240, mirror_u=False)
    # Serial MK392 positioned cleanly ahead of and slightly kissing the Sky band edge
    # (matches period RAF Mk IX serial placement, e.g. MJ755, completely clear of tailplane)
    port_serial_img = rasterize_raf_string("MK392", [-2.76, -2.87, -2.98, -3.08, -3.19], 0.06, 0.21, 0.095, 0.026, side_u, side_v, ppm=240, mirror_u=True)
    stbd_serial_img = rasterize_raf_string("MK392", [-3.19, -3.08, -2.98, -2.87, -2.76], 0.06, 0.21, 0.095, 0.026, side_u, side_v, ppm=240, mirror_u=False)

    code_w = np.where(
        fuse_side & (X < 0.0),
        sample_2d(port_codes_img, Y, Z, side_u, side_v),
        np.where(fuse_side & (X >= 0.0), sample_2d(stbd_codes_img, Y, Z, side_u, side_v), 0.0),
    )
    serial_w = np.where(
        fuse_side & (X < 0.0),
        sample_2d(port_serial_img, Y, Z, side_u, side_v),
        np.where(fuse_side & (X >= 0.0), sample_2d(stbd_serial_img, Y, Z, side_u, side_v), 0.0),
    )
    albedo = albedo * (1.0 - code_w[:, :, None]) + (COL_SKY * (0.95 + 0.08 * n_mid[:, :, None])) * code_w[:, :, None]
    albedo = albedo * (1.0 - serial_w[:, :, None]) + COL_SERIAL_BLK * serial_w[:, :, None]
    del port_codes_img, stbd_codes_img, port_serial_img, stbd_serial_img, code_w, serial_w

    # Operational stencils:
    # (a) Wing walkway NO STEP black boundary line (|X| = 1.20 aft of spar, turning outboard along main spar)
    upper_inboard = (tag == 1) & (Nz > 0.45) & (absX > 0.48) & (absX < 4.55)
    walk_line_x = np.exp(-((absX - 1.20) / 0.011) ** 2) * smoothstep(0.24, 0.26, c_frac) * (1.0 - smoothstep(0.95, 0.99, c_frac))
    walk_line_spar = np.exp(-((c_frac - 0.25) / 0.006) ** 2) * smoothstep(0.55, 0.58, absX) * (1.0 - smoothstep(1.20, 1.22, absX))
    walk_w = np.where(upper_inboard, np.clip(walk_line_x + walk_line_spar, 0.0, 1.0), 0.0)
    albedo = albedo * (1.0 - 0.85 * walk_w[:, :, None]) + COL_WALKWAY * (0.85 * walk_w[:, :, None])

    # (b) Red doped-fabric gun-muzzle patches on the 4 x .303 wing leading-edge ports (|X|=2.58, 2.90)
    gun_patch = np.zeros((H, W), dtype=np.float32)
    for gx in (2.58, 2.90):
        d = np.maximum(np.abs(absX - gx) / 0.042, np.abs(le_y - Y) / 0.036)
        gun_patch = np.maximum(gun_patch, np.where(is_wing_skin, 1.0 - smoothstep(0.85, 1.05, d), 0.0))
    albedo = albedo * (1.0 - gun_patch[:, :, None]) + COL_GUN_PATCH * gun_patch[:, :, None]

    # (c) Red First-Aid cross stencil on port aft fuselage (clear of roundel & code J!)
    fa_mask = (tag == 0) & (X < -0.15) & (np.abs(Nx) > 0.5)
    fa_bg = np.where(fa_mask, 1.0 - smoothstep(0.032, 0.036, np.maximum(np.abs(Y + 2.48), np.abs(Z + 0.16))), 0.0)
    fa_cross = np.where(
        fa_mask,
        np.maximum(
            (1.0 - smoothstep(0.008, 0.010, np.abs(Y + 2.48))) * (1.0 - smoothstep(0.024, 0.027, np.abs(Z + 0.16))),
            (1.0 - smoothstep(0.008, 0.010, np.abs(Z + 0.16))) * (1.0 - smoothstep(0.024, 0.027, np.abs(Y + 2.48))),
        ),
        0.0,
    )
    albedo = albedo * (1.0 - fa_bg[:, :, None]) + COL_RAF_WHITE * fa_bg[:, :, None]
    albedo = albedo * (1.0 - fa_cross[:, :, None]) + COL_RAF_RED * fa_cross[:, :, None]

    # (d) Underwing wheel-well bays (circular bay at |X|=1.58, Y=1.42 + inboard leg trough!)
    lower_inboard = (tag == 1) & (Nz < -0.55) & (absX > 0.55) & (absX < 2.10) & (Y > 0.90) & (Y < 1.95)
    ww_circ = 1.0 - smoothstep(0.32, 0.35, np.hypot(absX - 1.58, Y - 1.44))
    ww_trough = (
        smoothstep(0.62, 0.66, absX)
        * (1.0 - smoothstep(1.45, 1.50, absX))
        * (1.0 - smoothstep(0.10, 0.13, np.abs(Y - (1.60 - 0.18 * (absX - 0.65)))))
    )
    wheel_well = np.where(lower_inboard, np.clip(np.maximum(ww_circ, ww_trough), 0.0, 1.0), 0.0)
    albedo = albedo * (1.0 - 0.85 * wheel_well[:, :, None]) + COL_WHEEL_WELL * (0.85 * wheel_well[:, :, None])

    # =========================================================================
    # 3. 4K PHYSICAL RELIEF: PANEL LINES, DZUS FASTENERS, RIVETS, RIB TAPES, OIL-CANNING
    # =========================================================================
    print("[skin] Synthesizing 4K physical panel lines, Dzus fasteners, rivets, fabric ribs & oil-canning...")
    height = np.zeros((H, W), dtype=np.float32)
    cavity = np.ones((H, W), dtype=np.float32)
    dzus_metal = np.zeros((H, W), dtype=np.float32)

    def add_groove(dist_m: np.ndarray, mask: np.ndarray, width_m: float, depth: float, cav: float):
        g = np.where(mask, np.exp(-((dist_m / width_m) ** 2)), 0.0)
        height[:] -= g * depth
        cavity[:] *= 1.0 - g * cav

    # --- A. Fuselage panel lines & cowling seams ---
    is_fuse = (tag == 0)
    is_cowl = is_fuse & (Y > 1.70) & (Y < 3.68)

    # Cowling vertical frames (deep removable cowling panel seams)
    for cy in (3.65, 3.06, 2.38, 1.72):
        add_groove(np.abs(Y - cy), is_fuse, 0.0050, 0.85, 0.42)
    # Fuel-tank deck & aft fuselage frame seams (Frames 11..19)
    for fy in (1.12, 0.74, -0.25, -0.95, -1.65, -2.35, -3.05, -3.63, -4.16):
        add_groove(np.abs(Y - fy), is_fuse, 0.0038, 0.55, 0.28)
    # Cowling horizontal panel splits (top cowl deck & lower cheek cowling)
    add_groove(np.abs(Z - 0.50), is_cowl & (absX > 0.16), 0.0048, 0.80, 0.40)
    add_groove(np.abs(Z - 0.18), is_cowl, 0.0048, 0.80, 0.40)
    add_groove(np.abs(Z + 0.12), is_cowl, 0.0045, 0.72, 0.35)
    # Top cowling centerline seam
    add_groove(absX, is_cowl & (Z > 0.40), 0.0042, 0.70, 0.32)
    # Aft fuselage longitudinal longeron lap seams
    is_aft_fuse = is_fuse & (Y < -0.25) & (Y > -4.30)
    add_groove(np.abs(Z - 0.28), is_aft_fuse, 0.0035, 0.42, 0.22)
    add_groove(np.abs(Z + 0.16), is_aft_fuse, 0.0035, 0.42, 0.22)
    # Port radio hatch rectangle (X < 0, Y in [-2.35, -1.65], Z in [-0.12, 0.26])
    radio_edge = np.minimum(
        np.minimum(np.abs(Y + 2.35), np.abs(Y + 1.65)) + np.where((Z > -0.13) & (Z < 0.27), 0.0, 1.0),
        np.minimum(np.abs(Z + 0.12), np.abs(Z - 0.26)) + np.where((Y > -2.36) & (Y < -1.64), 0.0, 1.0),
    )
    add_groove(radio_edge, is_fuse & (X < -0.10), 0.0040, 0.65, 0.34)

    # --- B. Conspicuous cowling Dzus quarter-turn fasteners ---
    # Placed 2.2 cm on either side of cowling frame lines (Y=3.65, 3.06, 2.38, 1.72)
    # and along horizontal cowling seams (Z=0.50, 0.18, -0.12), spaced every 11 cm!
    dzus_d = np.full((H, W), 1.0, dtype=np.float32)
    # Vertical rings around cowling circumference (parameterized by angle theta)
    theta = np.arctan2(Z - 0.20, X)
    arc_s = theta * 0.42  # approximate perimeter metres
    arc_mod = np.abs(((arc_s + 0.055) % 0.11) - 0.055)
    for cy in (3.65, 3.06, 2.38, 1.72):
        dy_fast = np.minimum(np.abs(Y - (cy - 0.022)), np.abs(Y - (cy + 0.022)))
        dzus_d = np.minimum(dzus_d, np.hypot(dy_fast, arc_mod))
    # Horizontal cowling rows
    y_mod = np.abs(((Y + 0.055) % 0.11) - 0.055)
    for cz in (0.50, 0.18, -0.12):
        dz_fast = np.minimum(np.abs(Z - (cz - 0.022)), np.abs(Z - (cz + 0.022)))
        dzus_d = np.minimum(dzus_d, np.hypot(y_mod, dz_fast))
    dzus_ring = np.where(is_cowl, np.exp(-((dzus_d - 0.0075) / 0.0022) ** 2), 0.0)
    dzus_center = np.where(is_cowl, 1.0 - smoothstep(0.0055, 0.0085, dzus_d), 0.0)
    height[:] -= dzus_ring * 0.55 + dzus_center * 0.18
    cavity[:] *= 1.0 - dzus_ring * 0.38
    dzus_metal = np.maximum(dzus_metal, np.clip(dzus_center * 0.85, 0.0, 1.0))

    # --- C. Wing panel lines, C-wing gun bays & rivets ---
    is_wing = (tag == 1) & (absX > 0.44) & (Y > -0.40) & (Y < 2.25) & (Z > -0.35)
    # Main spar (~25% chord) and rear spar (~72% chord)
    add_groove(np.abs(c_frac - 0.25) * chord, is_wing & (absX < 5.15), 0.0042, 0.65, 0.32)
    add_groove(np.abs(c_frac - 0.72) * chord, is_wing & (absX < 5.05), 0.0042, 0.65, 0.32)
    # Mid-chord spanwise panel line (~48% chord)
    add_groove(np.abs(c_frac - 0.48) * chord, is_wing & (absX > 1.25) & (absX < 4.50), 0.0036, 0.48, 0.24)
    # Spanwise rib/skin sheet joints
    for wx in (0.80, 1.24, 1.75, 2.30, 2.95, 3.65, 4.35, 4.95):
        add_groove(np.abs(absX - wx), is_wing & (c_frac > 0.06) & (c_frac < 0.94), 0.0038, 0.52, 0.26)
    # C-wing gun-bay access panels (20mm cannon bay + two .303 bays)
    for x0, x1, c0, c1 in (
        (1.76, 2.29, 0.26, 0.71),
        (2.33, 2.92, 0.26, 0.52),
        (3.00, 3.55, 0.26, 0.48),
    ):
        in_x = (absX > x0 - 0.01) & (absX < x1 + 0.01)
        in_c = (c_frac > c0 - 0.01) & (c_frac < c1 + 0.01)
        edge_d = np.minimum(
            np.minimum(np.abs(absX - x0), np.abs(absX - x1)) + np.where(in_c, 0.0, 1.0),
            np.minimum(np.abs(c_frac - c0), np.abs(c_frac - c1)) * chord + np.where(in_x, 0.0, 1.0),
        )
        add_groove(edge_d, is_wing, 0.0042, 0.72, 0.36)

    # Wheel-well rim bevel in height & cavity
    ww_rim = np.abs(wheel_well - 0.5)
    height[:] -= wheel_well * 0.90
    cavity[:] *= 1.0 - wheel_well * 0.65

    # --- D. Fine rivet rows (domed on aft fuselage & aft of main spar; flush forward) ---
    # Aft fuselage circumferential rivet rows (2 cm aft of frame seams, every 4.5 cm)
    riv_arc = np.abs(((arc_s + 0.0225) % 0.045) - 0.0225)
    riv_fuse_d = np.full((H, W), 1.0, dtype=np.float32)
    for fy in (-0.25, -0.95, -1.65, -2.35, -3.05, -3.63, -4.16):
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Y - (fy - 0.018)), riv_arc))
    riv_domed_fuse = np.where(is_aft_fuse, 1.0 - smoothstep(0.0032, 0.0055, riv_fuse_d), 0.0)
    height[:] += riv_domed_fuse * 0.26  # subtle raised mushroom rivets!
    cavity[:] *= 1.0 - riv_domed_fuse * 0.14

    # Wing rivet rows alongside spanwise ribs & main spar
    riv_y = np.abs(((Y + 0.0225) % 0.045) - 0.0225)
    riv_x = np.abs(((absX + 0.0225) % 0.045) - 0.0225)
    riv_wing_d = np.hypot(np.abs((c_frac - 0.25) * chord) - 0.018, riv_x)
    for wx in (0.80, 1.24, 1.75, 2.30, 2.95, 3.65, 4.35):
        riv_wing_d = np.minimum(riv_wing_d, np.hypot(np.abs(absX - (wx + 0.016)), riv_y))
    riv_wing = np.where(is_wing & (c_frac > 0.22) & (c_frac < 0.74), 1.0 - smoothstep(0.0030, 0.0052, riv_wing_d), 0.0)
    height[:] += riv_wing * 0.20
    cavity[:] *= 1.0 - riv_wing * 0.12

    # --- E. Tailplane / Fin seams + Fabric-covered Rudder & Elevator Rib Tapes (tag == 2)! ---
    is_fabric = (tag == 2)
    # Rudder (absX < 0.14): horizontal rib tapes spaced every 0.105 m in Z!
    # Elevators (absX >= 0.14): chordwise rib tapes spaced every 0.105 m in X!
    rib_coord = np.where(absX < 0.14, Z, absX)
    rib_phase = (rib_coord % 0.105) / 0.105  # 0..1 between ribs
    # Scalloped fabric sag between ribs + raised stitched rib tape at rib_phase near 0/1!
    fabric_sag = -0.32 * np.sin(math.pi * rib_phase)
    rib_tape = 0.24 * np.exp(-((np.minimum(rib_phase, 1.0 - rib_phase) / 0.075) ** 2))
    height[:] += np.where(is_fabric, fabric_sag + rib_tape, 0.0)
    cavity[:] *= np.where(is_fabric, 1.0 - 0.08 * np.sin(math.pi * rib_phase), 1.0)
    # Fin & tailplane metal panel seams
    add_groove(np.abs(Z - 0.92), tag == 7, 0.0038, 0.48, 0.24)
    add_groove(np.abs(Y + 4.02), tag == 8, 0.0038, 0.50, 0.25)

    # --- F. Spinner seam & fasteners (tag == 3) ---
    add_groove(np.abs(Y - 3.74), is_spinner, 0.0040, 0.65, 0.35)
    sp_fast = np.where(is_spinner, 1.0 - smoothstep(0.005, 0.008, np.hypot(Y - 3.765, arc_mod)), 0.0)
    height[:] -= sp_fast * 0.45
    cavity[:] *= 1.0 - sp_fast * 0.30

    # --- G. Subtle stressed-skin oil-canning (smooth rolled Alclad, not pebbled!) ---
    is_metal_skin = (tag == 0) | (tag == 1) | (tag == 5) | (tag == 7) | (tag == 8)
    oil_can = (
        np.sin(Y * 8.5 + n_broad * 2.2) * np.sin((absX + Z) * 9.5 + n_mid * 1.8) * 0.085
        + (n_mid - 0.5) * 0.075
        + (n_micro - 0.5) * 0.022  # very subtle paint satin micro-grain
    )
    height[:] += np.where(is_metal_skin, oil_can, (n_micro - 0.5) * 0.035)

    # Convert 4K heightfield -> smooth tangent-space normal map (OpenGL +Y up)!
    h_img = Image.fromarray(np.uint8(np.clip((height * 0.28 + 0.5) * 255.0, 0, 255)))
    h_smooth = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.85)), dtype=np.float32) / 255.0
    dy, dx = np.gradient(h_smooth)
    strength = 3.4
    nx = -dx * strength
    ny = +dy * strength  # OpenGL +Y tangent normal convention (matching Godot 4 & glTF 2.0)
    nz = np.ones_like(nx)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    normal_rgb = np.stack([nx * inv_len, ny * inv_len, nz * inv_len], axis=-1)
    normal_u8 = np.uint8(np.clip((normal_rgb * 0.5 + 0.5) * 255.0, 0, 255))
    del h_img, h_smooth, dx, dy, nx, ny, nz, inv_len, normal_rgb, height

    # =========================================================================
    # 4. PHOTOREAL WEATHERING + PHYSICALLY BASED ROUGHNESS & METALLIC (ORM!)
    # =========================================================================
    print("[skin] Applying exhaust soot, gun-port cordite, wing-root wear, chips & oil streaks...")
    # Base roughness: wartime smooth RAF Type S satin finish (0.42..0.54) on metal,
    # slightly more matte doped fabric (0.62..0.72) on rudder/elevators!
    roughness = np.where(
        is_fabric,
        0.64 + 0.07 * n_broad + 0.04 * (n_mid - 0.5),
        0.43 + 0.09 * n_broad + 0.05 * (n_mid - 0.5) + 0.04 * (panel_hash - 0.5),
    ).astype(np.float32)
    # Slightly smoother/more polished on forward cowling & wing leading edge (airflow polish)
    roughness -= np.where((tag == 0) & (Y > 1.7), 0.05, 0.0)
    roughness -= np.where(is_wing & (c_frac < 0.22), 0.04, 0.0)
    metallic = np.full((H, W), 0.03, dtype=np.float32)

    # --- A. Merlin 66 layered exhaust plumes (both sides, sweeping aft & slightly down) ---
    # Exhaust stubs sit at Y=2.35..3.28, Z=0.36, |X|=0.35..0.41
    ex_t = np.clip((3.26 - Y) / 3.60, 0.0, 1.0)   # 0 at front stub -> 1 near cockpit aft
    ex_z_center = 0.34 - 0.30 * (ex_t ** 1.18)   # plume sweeps slightly down over wing root
    ex_half_h = 0.075 + 0.25 * (ex_t ** 0.85)    # widens smoothly as it trails aft
    in_ex_y = smoothstep(3.32, 3.12, Y) * (1.0 - smoothstep(-0.25, -0.70, Y))
    # Affects fuselage sides & wing-root fillet
    on_ex_zone = ((tag == 0) | (tag == 1)) & (absX > 0.20) & (absX < 0.88) & (Y < 3.35) & (Y > -0.75)
    dz_ex = (Z - ex_z_center) / ex_half_h
    ex_noise = 0.78 + 0.40 * n_mid + 0.18 * (n_fine - 0.5)
    # Outer charcoal soot envelope (rich, authentic wartime Merlin 66 plume)
    soot_outer = np.where(on_ex_zone, in_ex_y * np.exp(-0.85 * dz_ex * dz_ex) * (1.0 - 0.55 * ex_t) * ex_noise, 0.0)
    soot_outer = np.clip(soot_outer * 0.85, 0.0, 0.84)
    # Inner lighter grey-tan leaded-fuel deposit core (closest to stubs)
    soot_core = np.where(on_ex_zone, in_ex_y * np.exp(-3.0 * dz_ex * dz_ex) * np.exp(-1.7 * ex_t) * ex_noise, 0.0)
    soot_core = np.clip(soot_core * 0.62, 0.0, 0.65)

    albedo = albedo * (1.0 - soot_outer[:, :, None]) + COL_SOOT_DARK * soot_outer[:, :, None]
    albedo = albedo * (1.0 - soot_core[:, :, None]) + COL_SOOT_LEAD * soot_core[:, :, None]
    soot_total = np.clip(soot_outer + soot_core, 0.0, 1.0)
    roughness = np.maximum(roughness, 0.45 + 0.45 * soot_total)  # exhaust soot is dead matte!

    # --- B. Gun-port cordite streaks (20mm Hispano at |X|=1.83, .303 at |X|=2.58, 2.90) ---
    cordite = np.zeros((H, W), dtype=np.float32)
    for gx, reach, strength_g in ((1.83, 0.65, 0.36), (2.58, 0.45, 0.28), (2.90, 0.42, 0.26)):
        d_aft = le_y - Y
        in_trail = smoothstep(0.0, 0.04, d_aft) * (1.0 - smoothstep(reach * 0.35, reach, d_aft))
        w_lat = np.exp(-((absX - gx) / (0.04 + 0.06 * np.clip(d_aft / reach, 0.0, 1.0))) ** 2)
        cordite = np.maximum(cordite, np.where(is_wing, in_trail * w_lat * strength_g * (0.7 + 0.6 * n_fine), 0.0))
    albedo = albedo * (1.0 - cordite[:, :, None]) + COL_SOOT_DARK * cordite[:, :, None]
    roughness = np.maximum(roughness, 0.45 + 0.40 * cordite)

    # --- C. Wing-root pilot & ground-crew boot wear + bare-aluminium paint chips ---
    # Heavier on PORT wing root (pilot boarding side X < 0), lighter on starboard
    port_root = (
        (tag == 1) & (Nz > 0.35) & (X < -0.42) & (X > -1.24) & (Y > -0.22) & (Y < 1.10)
    )
    stbd_root = (
        (tag == 1) & (Nz > 0.35) & (X > 0.42) & (X < 1.18) & (Y > -0.20) & (Y < 0.95)
    )
    root_falloff = (1.0 - smoothstep(0.45, 1.18, absX)) * smoothstep(-0.22, 0.05, Y) * (1.0 - smoothstep(0.65, 1.05, Y))
    dirt_w = np.where(port_root, root_falloff * (0.28 + 0.32 * n_mid), np.where(stbd_root, root_falloff * 0.14 * n_mid, 0.0))
    albedo = albedo * (1.0 - dirt_w[:, :, None]) + COL_DIRT * dirt_w[:, :, None]
    roughness = np.clip(roughness + 0.22 * dirt_w, 0.15, 0.95)

    # Crisp bare-aluminium chipping (high metallic, low roughness!)
    # Concentrated ONLY in physically authentic wear zones:
    # 1. Port wing-root walkway & wing-root fillet edge
    # 2. Around cowling Dzus fasteners
    # 3. Subtle leading-edge erosion on outer wings & cannon fairings
    # 4. Port cockpit sill / entry door edge
    chip_root = np.where(
        port_root,
        smoothstep(0.64, 0.74, n_fine * 0.65 + n_micro * 0.35) * root_falloff * 1.15,
        np.where(stbd_root, smoothstep(0.73, 0.81, n_fine * 0.65 + n_micro * 0.35) * root_falloff * 0.7, 0.0),
    )
    chip_le = np.where(
        is_wing & (c_frac < 0.035) & (absX > 0.65) & (absX < 5.35),
        smoothstep(0.72, 0.80, n_fine * 0.6 + n_micro * 0.4) * (1.0 - c_frac / 0.035) * 0.65,
        0.0,
    )
    chip_cowl = dzus_metal * smoothstep(0.45, 0.68, n_fine)
    chip_door = np.where(
        (tag == 0) & (X < -0.32) & (Y > -0.25) & (Y < 0.30) & (Z > 0.20) & (Z < 0.54),
        smoothstep(0.72, 0.80, n_fine * 0.6 + n_micro * 0.4) * 0.60,
        0.0,
    )
    chips = np.clip(np.maximum.reduce([chip_root, chip_le, chip_cowl, chip_door]), 0.0, 1.0)
    albedo = albedo * (1.0 - chips[:, :, None]) + COL_ALUMINIUM * chips[:, :, None]
    metallic = np.clip(metallic + 0.84 * chips, 0.0, 0.92)
    roughness = roughness * (1.0 - chips) + 0.27 * chips

    # --- D. Glossy dark engine oil & glycol streaks on lower chin, belly & radiators ---
    is_belly_oil = ((tag == 0) | (tag == 1)) & (Nz < -0.25) & (absX < 0.35) & (Y > -1.8) & (Y < 3.1) & (Z < -0.22)
    # Multiple narrow streamwise oil streaks aligned with airflow (-Y)
    streak_lat = value_noise_3d(X * 8.0, Y * 0.25, Z * 4.0, 2.2, 505)
    streak_mask = smoothstep(0.60, 0.78, streak_lat) * smoothstep(-1.7, 0.2, Y) * (1.0 - smoothstep(2.6, 3.1, Y))
    oil_belly = np.where(is_belly_oil, streak_mask * (1.0 - smoothstep(0.08, 0.32, absX)) * 0.55, 0.0)
    # Radiator flap oil/glycol trails
    is_rad_trail = (tag == 1) & (Nz < -0.35) & (absX > 0.85) & (absX < 1.35) & (Y > -0.45) & (Y < 0.25)
    oil_rad = np.where(is_rad_trail, smoothstep(0.55, 0.76, streak_lat) * 0.42, 0.0)
    oil_w = np.clip(np.maximum(oil_belly, oil_rad), 0.0, 0.65)
    albedo = albedo * (1.0 - oil_w[:, :, None]) + COL_OIL * oil_w[:, :, None]
    # Oil streaks are GLOSSY (low roughness ~0.20) — huge photorealism cue on undersides!
    roughness = roughness * (1.0 - oil_w) + 0.20 * oil_w

    # --- E. Panel-line & AO crevice darkening + roughness rise ---
    # Gently blur cavity for natural grime retention inside seams
    cav_img = Image.fromarray(np.uint8(np.clip(cavity * 255.0, 0, 255)))
    cavity_s = np.asarray(cav_img.filter(ImageFilter.GaussianBlur(0.70)), dtype=np.float32) / 255.0
    del cav_img, cavity

    # Combine Cycles AO + micro-cavity AO
    combined_ao = np.clip(ao_4k * cavity_s, 0.0, 1.0)
    # Crevices collect dust/grime -> slightly darker albedo and rougher finish
    albedo *= (0.72 + 0.28 * cavity_s)[:, :, None]
    albedo *= (0.82 + 0.18 * ao_4k)[:, :, None]
    roughness = np.clip(roughness + (1.0 - cavity_s) * 0.22, 0.14, 0.96)

    # =========================================================================
    # 5. SAVE 4K ALBEDO, 4K NORMAL, 2K ORM & 2K AO
    # =========================================================================
    print("[skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "spitfire_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "spitfire_camo_normal.png", optimize=True)

    # Downsample ORM and AO cleanly to 2048x2048 (sharp, low VRAM, fast GLB load)
    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "spitfire_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "spitfire_camo_ao.png", optimize=True)

    for fn in ("spitfire_paint_albedo.png", "spitfire_camo_normal.png", "spitfire_camo_orm.png", "spitfire_camo_ao.png"):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_spitfire_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
