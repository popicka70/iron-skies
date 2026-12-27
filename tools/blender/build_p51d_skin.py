"""4K photoreal PBR surface & paint synthesizer for the North American P-51D-25 Mustang.

Consumes the 4K UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`)
and 2K Cycles ambient occlusion (`ao_raw.png` in cache_dir, falling back to
`p51d_camo_ao.png`) baked by `build_p51d.py` and writes:

    <texture_dir>/p51d_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/p51d_camo_normal.png    (4096x4096 linear tangent-space, OpenGL +Y)
    <texture_dir>/p51d_camo_orm.png       (2048x2048 linear: R=AO, G=Roughness, B=Metallic)
    <texture_dir>/p51d_camo_ao.png        (2048x2048 cavity-enriched AO)

Airframe identity:
    North American P-51D-25-NA Mustang, serial 44-73108 ("473108"), code "PE-H",
    328th Fighter Squadron / 352nd Fighter Group ("Blue-Nosed Bastards of Bodney"),
    8th Air Force, ETO, late 1944 / early 1945 (zero third-party nose art).
    Natural bare Alclad 24S-T aluminium fuselage & empennage with per-sheet tone
    and roughness variation, painted aluminium-lacquer laminar wings, 352nd FG
    Blue spinner & forward nose cowl, ANA 613 Olive Drab anti-glare panel,
    pure-vector USAAF Star-and-Bar national insignia, black PE-H tactical codes
    & 473108 fin serial, wing-root non-slip walkways, NO STEP / fuel stencils,
    Dzus cowl fasteners, gun-bay access doors, flush rivets, stressed-skin
    oil-canning, V-1650-7 Merlin exhaust plumes, 6x .50 cal M2 cordite streaks,
    and belly hydraulic/coolant oil seepage.

Usage:
    python3 tools/blender/build_p51d_skin.py <cache_dir> <texture_dir>
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p51d_lower_body import TAB  # noqa: E402


# ---------------------------------------------------------------------------
# Calibrated 1944-45 USAAF ETO colours (sRGB 0..1, daylight-calibrated)
# ---------------------------------------------------------------------------

COL_ALCLAD_BASE = np.array([186, 191, 196], dtype=np.float32) / 255.0   # Bare Alclad 24S-T sheet
COL_ALCLAD_BRIGHT = np.array([202, 206, 210], dtype=np.float32) / 255.0 # Bright specular skin sheet
COL_ALCLAD_WARM = np.array([178, 181, 183], dtype=np.float32) / 255.0   # Slightly oxidized dull sheet
COL_WING_LACQUER = np.array([164, 169, 174], dtype=np.float32) / 255.0  # Puttied laminar wing aluminium lacquer
COL_SHROUD_STEEL = np.array([144, 140, 136], dtype=np.float32) / 255.0  # Stainless exhaust backing plate
COL_BLUE_NOSE = np.array([34, 72, 142], dtype=np.float32) / 255.0       # 352nd FG Bodney Blue nose & spinner
COL_OLIVE_DRAB = np.array([68, 72, 46], dtype=np.float32) / 255.0       # ANA 613 Olive Drab anti-glare
COL_INSIGNIA_BLUE = np.array([32, 45, 82], dtype=np.float32) / 255.0    # USAAF Insignia Blue
COL_INSIGNIA_WHITE = np.array([218, 218, 212], dtype=np.float32) / 255.0 # Aged Insignia White
COL_CODE_BLACK = np.array([24, 25, 26], dtype=np.float32) / 255.0       # Matte stencil & tactical black
COL_STENCIL_RED = np.array([154, 38, 32], dtype=np.float32) / 255.0     # NO STEP / warning red
COL_STENCIL_YELLOW = np.array([196, 152, 34], dtype=np.float32) / 255.0 # Fuel / oil stencil yellow
COL_ZINC_PRIMER = np.array([124, 134, 60], dtype=np.float32) / 255.0    # Zinc Chromate primer chips
COL_SOOT_DARK = np.array([22, 21, 20], dtype=np.float32) / 255.0        # Charcoal exhaust / cordite soot
COL_SOOT_LEAD = np.array([76, 70, 62], dtype=np.float32) / 255.0        # Warm lead-tetraethyl exhaust halo
COL_OIL = np.array([26, 22, 17], dtype=np.float32) / 255.0              # Engine / coolant oil streak
COL_DIRT = np.array([92, 84, 68], dtype=np.float32) / 255.0             # Airfield dust & boot scuff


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
    """Bilinear sample of a 2D float32 mask."""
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
    out = a * (1 - dx) * (1 - dy) + b * dx * (1 - dy) + c * (1 - dx) * dy + d * dx * dy
    in_bounds = (u >= u0) & (u <= u1) & (v >= v0) & (v <= v1)
    return np.where(in_bounds, out, 0.0)


# ---------------------------------------------------------------------------
# Pure-vector USAAF 45-deg stencil glyphs & Star-and-Bar national insignia
# ---------------------------------------------------------------------------


def draw_usaaf_glyph(
    draw: ImageDraw.ImageDraw, ch: str, x0: float, y0: float, w: float, h: float, stroke: float, fill: int = 255
) -> None:
    """Draw a sharp-cornered WW2 USAAF 45-deg chamfered block character."""
    s = stroke
    x1 = x0 + w
    y1 = y0 + h
    ym = 0.5 * (y0 + y1)
    c = s * 0.85

    def rect(ax, ay, bx, by):
        draw.rectangle([ax, ay, bx, by], fill=fill)

    def poly(pts):
        draw.polygon(pts, fill=fill)

    if ch == "P":
        poly([(x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.5),
              (x1 - c, ym + s * 0.4), (x0, ym + s * 0.4)])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.4], fill=0)
        rect(x0, y0, x0 + s, y1)
    elif ch == "E":
        rect(x0, y0, x0 + s, y1)
        rect(x0, y0, x1, y0 + s)
        rect(x0, ym - s * 0.5, x1 - w * 0.15, ym + s * 0.5)
        rect(x0, y1 - s, x1, y1)
    elif ch == "H":
        rect(x0, y0, x0 + s, y1)
        rect(x1 - s, y0, x1, y1)
        rect(x0, ym - s * 0.5, x1, ym + s * 0.5)
    elif ch == "0":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, y1 - c),
            (x1 - c, y1), (x0 + c, y1), (x0, y1 - c), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, y1 - s], fill=0)
    elif ch == "1":
        xm = 0.5 * (x0 + x1)
        rect(xm - s * 0.5, y0, xm + s * 0.5, y1)
        poly([(xm - s * 0.5, y0), (xm + s * 0.2, y0), (x0 + w * 0.12, y0 + h * 0.24), (x0 + w * 0.12, y0 + h * 0.36)])
        rect(x0 + w * 0.15, y1 - s, x1 - w * 0.15, y1)
    elif ch == "3":
        poly([
            (x0, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.4), (x1 - c * 0.5, ym),
            (x1, ym + c * 0.4), (x1, y1 - c), (x1 - c, y1), (x0, y1),
            (x0, y1 - s), (x1 - s, y1 - s), (x1 - s, ym + s * 0.45),
            (x0 + w * 0.28, ym + s * 0.45), (x0 + w * 0.28, ym - s * 0.45),
            (x1 - s, ym - s * 0.45), (x1 - s, y0 + s), (x0, y0 + s),
        ])
    elif ch == "4":
        poly([(x0 + w * 0.55, y0), (x0 + w * 0.55 + s, y0), (x0 + s, ym + s * 0.2), (x0, ym + s * 0.2)])
        rect(x0, ym, x1, ym + s)
        rect(x0 + w * 0.55, y0, x0 + w * 0.55 + s, y1)
    elif ch == "7":
        rect(x0, y0, x1, y0 + s)
        poly([(x1 - s, y0), (x1, y0 + s * 0.35), (x0 + w * 0.34, y1), (x0 + w * 0.34 - s, y1)])
    elif ch == "8":
        poly([
            (x0 + c, y0), (x1 - c, y0), (x1, y0 + c), (x1, ym - c * 0.4), (x1 - c * 0.6, ym),
            (x1, ym + c * 0.4), (x1, y1 - c), (x1 - c, y1), (x0 + c, y1), (x0, y1 - c),
            (x0, ym + c * 0.4), (x0 + c * 0.6, ym), (x0, ym - c * 0.4), (x0, y0 + c),
        ])
        draw.rectangle([x0 + s, y0 + s, x1 - s, ym - s * 0.45], fill=0)
        draw.rectangle([x0 + s, ym + s * 0.45, x1 - s, y1 - s], fill=0)


def rasterize_usaaf_string(
    text: str,
    y_centers_m: list[float],
    z_center_m: float,
    height_m: float,
    width_m: float,
    stroke_m: float,
    u_range: tuple[float, float],
    v_range: tuple[float, float],
    ppm: int = 280,
    mirror_u: bool = False,
) -> np.ndarray:
    """Rasterize USAAF stencil characters into a side-view float mask [0, 1]."""
    u0, u1 = u_range
    v0, v1 = v_range
    W = int(round((u1 - u0) * ppm))
    H = int(round((v1 - v0) * ppm))
    img = Image.new("L", (W, H), 0)

    gw = int(round(width_m * ppm))
    gh = int(round(height_m * ppm))
    gs = max(2, int(round(stroke_m * ppm)))
    pad = 6
    for ch, yc in zip(text, y_centers_m):
        if ch == " ":
            continue
        glyph = Image.new("L", (gw + 2 * pad, gh + 2 * pad), 0)
        gd = ImageDraw.Draw(glyph)
        draw_usaaf_glyph(gd, ch, pad, pad, gw, gh, gs, fill=255)
        if mirror_u:
            glyph = glyph.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        px = int(round((yc - u0) * ppm - (gw + 2 * pad) * 0.5))
        py = int(round((v1 - z_center_m) * ppm - (gh + 2 * pad) * 0.5))
        img.paste(glyph, (px, py), glyph)

    img = img.filter(ImageFilter.GaussianBlur(0.75))
    return np.asarray(img, dtype=np.float32) / 255.0


def star_and_bar_masks(
    u: np.ndarray,
    v: np.ndarray,
    cu: float,
    cv: float,
    radius: float,
    bar_dir: float = 1.0,
    star_up_sign: float = 1.0,
) -> tuple[np.ndarray, np.ndarray]:
    """Evaluate crisp analytic USAAF Star-and-Bar masks (blue_bg, white_fg) in 2D local coords.

    Proportion spec (USAAF Spec AN-I-9b):
      - Blue disc radius R, white 5-pointed star inscribed in R
      - Side bars extending from 0.85*R to 1.95*R horizontally, height 0.50*R,
        bordered above/below/outboard by 0.125*R Insignia Blue surround.
    """
    du = u - cu
    dv = (v - cv) * star_up_sign
    r = np.hypot(du, dv)

    # Disc + side bar blue surround
    border = radius * 0.125
    bar_h_half = radius * 0.25
    bar_u0 = radius * 0.92
    bar_u1 = radius * 1.98

    in_blue_disc = smoothstep(radius + border + 0.003, radius + border - 0.003, r)
    abs_du = np.abs(du)
    abs_dv = np.abs(dv)
    in_blue_bar = (
        smoothstep(bar_u0 - 0.003, bar_u0 + 0.003, abs_du)
        * smoothstep(bar_u1 + border + 0.003, bar_u1 + border - 0.003, abs_du)
        * smoothstep(bar_h_half + border + 0.003, bar_h_half + border - 0.003, abs_dv)
    )
    blue_mask = np.maximum(in_blue_disc, in_blue_bar)

    # White bars inside blue surround
    in_white_bar = (
        smoothstep(bar_u0 + 0.003, bar_u0 + 0.009, abs_du)
        * smoothstep(bar_u1 + 0.003, bar_u1 - 0.003, abs_du)
        * smoothstep(bar_h_half + 0.003, bar_h_half - 0.003, abs_dv)
    )

    # Analytic 5-pointed star (top vertex pointing +dv)
    ang = np.arctan2(du, dv)  # 0 at top (+dv)
    sector = ((ang + math.pi / 5.0) % (2.0 * math.pi / 5.0)) - math.pi / 5.0
    # Line joining outer vertex (R, 0) to inner vertex (r_in, pi/5)
    r_in = radius * math.sin(math.radians(18.0)) / math.sin(math.radians(54.0))
    # Ray intersection distance along angle `sector`
    x1, y1 = 0.0, radius
    x2, y2 = r_in * math.sin(math.pi / 5.0), r_in * math.cos(math.pi / 5.0)
    # Normal to edge (p1 -> p2)
    nx_e = y2 - y1
    ny_e = -(x2 - x1)
    # Signed distance inside edge (positive inside the 5-pointed star)
    px = r * np.sin(np.abs(sector))
    py = r * np.cos(np.abs(sector))
    sd = ((px - x1) * nx_e + (py - y1) * ny_e) / math.hypot(nx_e, ny_e)
    in_white_star = smoothstep(-0.0025, 0.0025, sd)

    white_mask = np.maximum(in_white_bar, in_white_star)
    return blue_mask, white_mask


# ---------------------------------------------------------------------------
# Main synthesis pipeline
# ---------------------------------------------------------------------------


def synthesize(cache_dir: str, texture_dir: str) -> None:
    cache = Path(cache_dir)
    out = Path(texture_dir)
    out.mkdir(parents=True, exist_ok=True)

    print("[p51d-skin] Loading 4K geometry buffers & 2K AO...")
    pos = np.load(cache / "pos.npy") - 10.0  # shape (4096, 4096, 3)
    nrm = np.load(cache / "nrm.npy") * 2.0 - 1.0
    tag_f = np.load(cache / "tag.npy")
    H, W, _ = pos.shape

    tag = np.rint(tag_f[..., 0] * 10.0).astype(np.int32)
    valid = tag_f[..., 1] > 0.5
    del tag_f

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
        ao_path = out / "p51d_camo_ao.png"
    ao_2k = np.asarray(Image.open(ao_path).convert("L"), dtype=np.float32) / 255.0
    ao_4k = np.asarray(
        Image.fromarray(np.uint8(np.clip(ao_2k * 255.0, 0, 255)), mode="L").resize((W, H), Image.Resampling.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    del ao_2k

    # =========================================================================
    # 1. MULTI-SCALE 3D WORLD NOISE & WING CHORD PARAMETERISATION
    # =========================================================================
    print("[p51d-skin] Generating deterministic 3D metal grain, wear & flow noise...")
    n_broad = value_noise_3d(X, Y, Z, 1.35, 1101)
    n_mid = value_noise_3d(X, Y, Z, 5.2, 2203)
    n_fine = value_noise_3d(X, Y, Z, 19.0, 3307)
    n_micro = value_noise_3d(X, Y, Z, 64.0, 4409)
    n_stream = value_noise_3d(X * 2.4, Y * 0.28, Z * 2.4, 3.0, 5517)
    n_stream_fine = value_noise_3d(X * 4.5, Y * 0.55, Z * 4.5, 6.2, 6619)

    # Wing leading/trailing chord parameterisation (valid for span |X| <= 5.65)
    # Root (|X|=0.5): LE ~ 2.15, TE ~ -0.45; Tip (|X|=5.64): LE ~ 1.69, TE ~ 0.46
    tx = np.clip((absX - 0.50) / 5.14, 0.0, 1.0)
    wing_le_y = 2.18 - 0.50 * tx
    wing_te_y = -0.46 + 0.92 * tx
    chord = np.maximum(wing_le_y - wing_te_y, 0.45)
    c_frac = np.clip((wing_le_y - Y) / chord, 0.0, 1.0)

    is_fuse = (tag == 0)
    is_wing = (tag == 1)
    is_tail = (tag == 2)
    is_spinner = (tag == 3)
    is_canopy_frm = (tag == 4)
    is_ctrl = (tag == 5)
    is_door = (tag == 6)

    # =========================================================================
    # 2. BASE ALCLAD SHEET VARIATION + WING ALUMINIUM LACQUER + 352nd FG BLUE NOSE
    # =========================================================================
    print("[p51d-skin] Synthesizing bare Alclad sheets, 352nd FG Blue nose & OD anti-glare...")

    # Sheet-by-sheet panel IDs aligned strictly to real structural formers & stringers
    former_ys = np.array([-4.45, -3.95, -3.25, -2.55, -1.85, -1.15, -0.45, 0.25, 0.95, 1.58, 2.15, 2.70, 3.25, 3.82], dtype=np.float32)
    stringer_zs = np.array([-0.45, -0.18, -0.02, 0.16, 0.34], dtype=np.float32)
    fuse_bins = np.searchsorted(former_ys, Y).astype(np.int32)
    fuse_z_bins = np.searchsorted(stringer_zs, Z).astype(np.int32)
    wing_x_bins = np.searchsorted(np.array([0.62, 1.12, 1.65, 2.28, 2.95, 3.65, 4.35, 5.05], dtype=np.float32), absX).astype(np.int32)
    wing_c_bins = np.searchsorted(np.array([0.40, 0.72], dtype=np.float32), c_frac).astype(np.int32)
    side_sign = np.where(X >= 0.0, 1, -1)

    panel_id = np.where(
        is_fuse | is_tail,
        fuse_bins * 19 + fuse_z_bins * 7 + side_sign * 3,
        wing_x_bins * 23 + wing_c_bins * 11 + side_sign * 3 + tag.astype(np.int32) * 37,
    )
    panel_hash = ((panel_id * 1103515245 + 12345) & 0x7FFF).astype(np.float32) / 32767.0

    # Natural Alclad fuselage/empennage/controls vs satin silver-lacquered laminar wing
    alclad_mix = np.clip(0.25 + 0.75 * panel_hash, 0.0, 1.0)
    bare_metal_col = (
        COL_ALCLAD_WARM[None, None, :] * (1.0 - alclad_mix[:, :, None])
        + COL_ALCLAD_BRIGHT[None, None, :] * alclad_mix[:, :, None]
    )
    # Brushed/rolled grain modulation along fuselage & wing span
    grain = 0.97 + 0.045 * (n_broad - 0.5) + 0.028 * (n_stream - 0.5) + 0.018 * (n_fine - 0.5)
    bare_metal_col *= grain[:, :, None]

    wing_lacquer_col = COL_WING_LACQUER[None, None, :] * (0.98 + 0.022 * (panel_hash[:, :, None] - 0.5) + 0.028 * (n_broad[:, :, None] - 0.5))

    # Laminar wing skin (forward 75% of wing, excluding fillets & gun doors) gets silver lacquer
    is_lacquered_wing = is_wing & (absX > 0.68) & (c_frac < 0.74)
    albedo = np.where(is_lacquered_wing[:, :, None], wing_lacquer_col, bare_metal_col)

    # Stainless steel heat-resistant exhaust shroud panel around Merlin stubs
    shroud_mask = (
        is_fuse
        & (Y > 2.68) & (Y < 3.75)
        & (Z > -0.02) & (Z < 0.15)
        & (absX > 0.30)
    )
    albedo = np.where(shroud_mask[:, :, None], COL_SHROUD_STEEL[None, None, :] * grain[:, :, None], albedo)

    # 352nd FG Bodney Blue Nose & Spinner:
    # Covers Spinner (tag==3) + forward fuselage cowling back to Y≈1.78 at mid-cheek,
    # curving cleanly downward at the cowl firewall line behind the exhausts.
    nose_cut_y = 1.78 + 0.52 * smoothstep(-0.05, -0.55, Z)
    blue_nose_mask = (
        is_spinner
        | (is_fuse & (Y > nose_cut_y))
    )
    blue_w = np.where(blue_nose_mask, smoothstep(nose_cut_y - 0.005, nose_cut_y + 0.005, np.where(is_spinner, 5.0, Y)), 0.0)
    blue_col = COL_BLUE_NOSE[None, None, :] * (0.94 + 0.08 * (n_broad[:, :, None] - 0.5) + 0.04 * (panel_hash[:, :, None] - 0.5))
    albedo = albedo * (1.0 - blue_w[:, :, None]) + blue_col * blue_w[:, :, None]

    # ANA 613 Olive Drab matte anti-glare panel on upper nose deck (ahead of windscreen to spinner)
    ag_half_w = 0.255 * smoothstep(3.98, 2.85, Y) + 0.115 * (1.0 - smoothstep(3.98, 2.85, Y))
    ag_mask = (
        is_fuse
        & (Y > 1.25) & (Y < 4.02)
        & (Z > 0.22) & (Nz > 0.30)
        & (absX < ag_half_w + 0.006)
    )
    ag_w = np.where(
        ag_mask,
        smoothstep(ag_half_w + 0.004, ag_half_w - 0.004, absX)
        * smoothstep(1.25, 1.26, Y)
        * smoothstep(4.02, 4.01, Y),
        0.0,
    )
    od_col = COL_OLIVE_DRAB[None, None, :] * (0.94 + 0.10 * (n_broad[:, :, None] - 0.5) + 0.04 * (n_mid[:, :, None] - 0.5))
    albedo = albedo * (1.0 - ag_w[:, :, None]) + od_col * ag_w[:, :, None]

    # Canopy hood frame (canopy_frame tag==4) painted dark Interior Green / Olive Drab
    albedo = np.where(is_canopy_frm[:, :, None], od_col * 0.85, albedo)

    # =========================================================================
    # 3. NATIONAL INSIGNIA, 328th FS PE-H CODES, SERIAL 473108 & STENCILS
    # =========================================================================
    print("[p51d-skin] Projecting USAAF Star-and-Bar, PE-H codes, 473108 & walkways...")

    # A. Fuselage Star-and-Bar (both flanks, Y = -2.35, Z = -0.04, R = 0.24 m)
    in_fuse_flank = (is_fuse | is_tail) & (absX > 0.12) & (Y > -3.40) & (Y < -0.95) & (Z > -0.55) & (Z < 0.48)
    sb_blue_f_r, sb_white_f_r = star_and_bar_masks(Y, Z, -2.35, -0.04, 0.23, star_up_sign=1.0)
    sb_blue_f = np.where(in_fuse_flank, sb_blue_f_r, 0.0)
    sb_white_f = np.where(in_fuse_flank, sb_white_f_r, 0.0)

    # B. Upper Port Wing Star-and-Bar (X = -3.35, Y = 1.04, R = 0.36 m, star points forward +Y)
    in_wing_up_l = is_wing & (Nz > 0.35) & (X < -1.80) & (X > -4.80)
    sb_blue_wu, sb_white_wu = star_and_bar_masks(X, Y, -3.35, 1.04, 0.35, star_up_sign=1.0)
    sb_blue_wu = np.where(in_wing_up_l, sb_blue_wu, 0.0)
    sb_white_wu = np.where(in_wing_up_l, sb_white_wu, 0.0)

    # C. Lower Starboard Wing Star-and-Bar (X = +3.35, Y = 1.04, R = 0.36 m, star points forward +Y)
    in_wing_lo_r = is_wing & (Nz < -0.35) & (X > 1.80) & (X < 4.80)
    sb_blue_wl, sb_white_wl = star_and_bar_masks(X, Y, 3.35, 1.04, 0.35, star_up_sign=1.0)
    sb_blue_wl = np.where(in_wing_lo_r, sb_blue_wl, 0.0)
    sb_white_wl = np.where(in_wing_lo_r, sb_white_wl, 0.0)

    insignia_blue_m = np.maximum.reduce([sb_blue_f, sb_blue_wu, sb_blue_wl])
    insignia_white_m = np.maximum.reduce([sb_white_f, sb_white_wu, sb_white_wl])

    # D. 328th FS tactical codes "PE" + "H" (both sides reading left-to-right!)
    # Starboard (+X, looking from starboard: nose +Y is to the RIGHT -> text reads nose-to-tail is right-to-left,
    # so left-to-right on starboard has P-E at -Y and H at +Y? Wait:
    # Standing looking at starboard side (+X face): nose (+Y) is on viewer's RIGHT, tail (-Y) is on viewer's LEFT.
    # So left-to-right on starboard is increasing Y! Therefore on starboard: "PE" is at lower Y (-3.18..-2.95)?
    # Wait: historically, tactical codes ALWAYS read Squadron-before-Bar and Aircraft-Letter-aft-of-Bar OR
    # "PE" ahead of the star and "H" aft of the star? On starboard side, "ahead of star" is on the RIGHT!
    # Wait: let's check both conventions: on USAAF fighters, squadron code (PE) is FORWARD of the star on port
    # (left of star) and AFT of the star OR FORWARD of the star on starboard! Most commonly on P-51Ds:
    # Port (-X, nose is LEFT): "PE" forward of star (Y=-1.35..-1.65) and "H" aft of star (Y=-3.05).
    # Starboard (+X, nose is RIGHT): "H" aft of star (on LEFT, Y=-3.05) and "PE" forward of star (on RIGHT, Y=-1.35..-1.65),
    # each group reading left-to-right! Let's render PE (mirror_u=True on starboard so it reads left-to-right!) forward of star
    # and H aft of star on starboard, and PE forward / H aft on port (mirror_u=False on port since +Y is LEFT!).
    # Wait: let's check u_range mapping in rasterize_usaaf_string:
    # px = (yc - u0) * ppm -> smaller u is LEFT in the raster image!
    # Port side (-X): viewer sees nose (+Y) on LEFT, tail (-Y) on RIGHT -> smaller Y is RIGHT, larger Y is LEFT -> mirror_u=True for Port!
    # Starboard side (+X): viewer sees tail (-Y) on LEFT, nose (+Y) on RIGHT -> smaller Y is LEFT, larger Y is RIGHT -> mirror_u=False for Starboard!
    side_u_range = (-5.2, -0.5)
    side_v_range = (-0.6, 1.8)

    # Port side (-X): nose (+Y) is LEFT -> PE forward (Y=-1.32, -1.56), H aft (Y=-3.10)
    pe_port = rasterize_usaaf_string("PE", [-1.30, -1.56], -0.02, 0.34, 0.21, 0.052, side_u_range, side_v_range, mirror_u=True)
    h_port = rasterize_usaaf_string("H", [-3.08], -0.02, 0.34, 0.21, 0.052, side_u_range, side_v_range, mirror_u=True)
    # Starboard side (+X): tail (-Y) is LEFT -> H aft (Y=-3.08), PE forward (Y=-1.56, -1.30)
    pe_stbd = rasterize_usaaf_string("PE", [-1.56, -1.30], -0.02, 0.34, 0.21, 0.052, side_u_range, side_v_range, mirror_u=False)
    h_stbd = rasterize_usaaf_string("H", [-3.08], -0.02, 0.34, 0.21, 0.052, side_u_range, side_v_range, mirror_u=False)

    # Fin serial "473108" on both sides of vertical fin & rudder (Y=-4.12..-4.62, Z=0.92)
    serial_ys = [-4.14, -4.23, -4.32, -4.41, -4.50, -4.59]
    ser_port = rasterize_usaaf_string("473108", serial_ys, 0.92, 0.14, 0.070, 0.018, side_u_range, side_v_range, mirror_u=True)
    ser_stbd = rasterize_usaaf_string("473108", list(reversed(serial_ys)), 0.92, 0.14, 0.070, 0.018, side_u_range, side_v_range, mirror_u=False)

    m_codes_port = sample_2d(np.maximum(pe_port, h_port), Y, Z, side_u_range, side_v_range)
    m_codes_stbd = sample_2d(np.maximum(pe_stbd, h_stbd), Y, Z, side_u_range, side_v_range)
    m_ser_port = sample_2d(ser_port, Y, Z, side_u_range, side_v_range)
    m_ser_stbd = sample_2d(ser_stbd, Y, Z, side_u_range, side_v_range)

    m_port_codes = np.where((is_fuse | is_tail) & (X < -0.10) & (np.abs(Nx) > 0.45), m_codes_port, 0.0)
    m_stbd_codes = np.where((is_fuse | is_tail) & (X > 0.10) & (np.abs(Nx) > 0.45), m_codes_stbd, 0.0)
    m_port_ser = np.where((is_fuse | is_tail | is_ctrl) & (X < -0.008) & (np.abs(Nx) > 0.45) & (Z > 0.65), m_ser_port, 0.0)
    m_stbd_ser = np.where((is_fuse | is_tail | is_ctrl) & (X > 0.008) & (np.abs(Nx) > 0.45) & (Z > 0.65), m_ser_stbd, 0.0)
    code_mask = np.maximum.reduce([m_port_codes, m_stbd_codes, m_port_ser, m_stbd_ser])

    # E. Black non-slip wing-root walk strips & red NO STEP boundary lines
    wing_walk_m = np.where(
        is_wing & (Nz > 0.40) & (absX > 0.56) & (absX < 0.90) & (c_frac > 0.56) & (c_frac < 0.94),
        smoothstep(0.56, 0.58, absX) * smoothstep(0.90, 0.88, absX) * smoothstep(0.56, 0.57, c_frac) * smoothstep(0.94, 0.93, c_frac),
        0.0,
    )
    # Red warning line along inboard flap leading edge / walkway edge
    walk_line = np.where(
        (is_wing | is_ctrl) & (Nz > 0.40) & (absX > 0.92) & (absX < 2.95) & (np.abs(c_frac - 0.72) < 0.010),
        0.85,
        0.0,
    )
    # Yellow/red fuel & oil filler cap rings on forward fuselage & wing root
    cap_d = np.minimum(
        np.hypot(Y - 2.10, Z - 0.18),
        np.hypot(Y + 0.15, Z - 0.16),
    )
    fuel_ring = np.where(is_fuse & (absX > 0.25) & (cap_d < 0.036), smoothstep(0.036, 0.028, cap_d) * smoothstep(0.018, 0.024, cap_d), 0.0)

    # Composite markings onto albedo
    paint_mask = np.clip(blue_w + ag_w + insignia_blue_m + insignia_white_m + code_mask + wing_walk_m + walk_line + fuel_ring, 0.0, 1.0)
    albedo = albedo * (1.0 - insignia_blue_m[:, :, None]) + COL_INSIGNIA_BLUE[None, None, :] * insignia_blue_m[:, :, None]
    albedo = albedo * (1.0 - insignia_white_m[:, :, None]) + COL_INSIGNIA_WHITE[None, None, :] * insignia_white_m[:, :, None]
    albedo = albedo * (1.0 - code_mask[:, :, None]) + COL_CODE_BLACK[None, None, :] * code_mask[:, :, None]
    albedo = albedo * (1.0 - wing_walk_m[:, :, None]) + (COL_CODE_BLACK * 1.15)[None, None, :] * wing_walk_m[:, :, None]
    albedo = albedo * (1.0 - walk_line[:, :, None]) + COL_STENCIL_RED[None, None, :] * walk_line[:, :, None]
    albedo = albedo * (1.0 - fuel_ring[:, :, None]) + COL_STENCIL_YELLOW[None, None, :] * fuel_ring[:, :, None]

    # =========================================================================
    # 4. 4K PHYSICAL RELIEF: PANEL SEAMS, DZUS FASTENERS, GUN BAYS & RIVETS
    # =========================================================================
    print("[p51d-skin] Synthesizing 4K panel seams, Dzus fasteners, gun-bay doors & oil-canning...")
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

    # Fuselage circumferential structural former seams + Bodney cowl seam
    add_groove(np.abs(Y - nose_cut_y), is_fuse, 0.0022, 0.46, 0.30, edge_wear=0.45)
    for fy in (3.82, 3.25, 2.70, 2.15, 1.58, 0.95, 0.25, -0.45, -1.15, -1.85, -2.55, -3.25, -3.95, -4.45):
        ew = 0.70 if fy > 1.50 else 0.16
        add_groove(np.abs(Y - fy), is_fuse, 0.0020, 0.40, 0.26, edge_wear=ew)

    # Longitudinal fuselage stringer seams matching panel_id boundaries
    add_groove(np.abs(Z - 0.16), is_fuse & (Y > -3.60) & (Y < 3.85), 0.0020, 0.40, 0.25, edge_wear=0.35)
    add_groove(np.abs(Z + 0.02), is_fuse & (Y > -3.95) & (Y < 3.85), 0.0018, 0.30, 0.19)
    add_groove(np.abs(Z + 0.18), is_fuse & (Y > -3.95) & (Y < 3.85), 0.0020, 0.40, 0.25, edge_wear=0.35)
    add_groove(np.abs(Z + 0.45), is_fuse & (Y > -3.25) & (Y < 3.85), 0.0018, 0.28, 0.18)
    add_groove(np.abs(Z - 0.34), is_fuse & (Y > -3.25) & (Y < 3.85), 0.0018, 0.28, 0.18)

    y_mod_f = np.abs(((Y + 0.055) % 0.11) - 0.055)
    dzus_d = np.minimum(
        np.hypot(y_mod_f, np.abs(Z - 0.14)),
        np.hypot(y_mod_f, np.abs(Z + 0.16)),
    )
    dzus_ring = np.where(is_fuse & (Y > 1.60) & (Y < 3.85), np.exp(-((dzus_d - 0.0058) / 0.0016) ** 2), 0.0)
    dzus_ctr = np.where(is_fuse & (Y > 1.60) & (Y < 3.85), 1.0 - smoothstep(0.0040, 0.0062, dzus_d), 0.0)
    height[:] -= dzus_ring * 0.35
    height[:] += dzus_ctr * 0.10
    cavity[:] *= 1.0 - dzus_ring * 0.28
    fastener_metal = np.maximum(fastener_metal, np.clip(dzus_ctr * 0.80, 0.0, 1.0))

    # Wing panel lines: root fillet seam, main spar (40%), aft spar (72%), ribs & gun-bay hatches
    add_groove(np.abs(absX - 0.62), is_wing & (Y > -0.60) & (Y < 2.25), 0.0022, 0.45, 0.30, edge_wear=0.50)
    add_groove(np.abs(c_frac - 0.40) * chord, is_wing & (absX > 0.60) & (absX < 5.55), 0.0020, 0.38, 0.24, edge_wear=0.18)
    add_groove(np.abs(c_frac - 0.72) * chord, is_wing & (absX > 0.60) & (absX < 5.55), 0.0020, 0.40, 0.25, edge_wear=0.16)
    for wx in (1.12, 1.65, 2.28, 2.95, 3.65, 4.35, 5.05):
        ew = 0.32 if wx in (1.12, 2.28) else 0.12
        add_groove(np.abs(absX - wx), is_wing & (c_frac > 0.05) & (c_frac < 0.94), 0.0018, 0.32, 0.20, edge_wear=ew)

    # Upper-wing .50 cal gun-bay access hatches (|X| in [1.68, 2.52], covering guns at 1.88, 2.12, 2.35 m)
    gun_hatch_edge = np.minimum(
        np.minimum(np.abs(absX - 1.68), np.abs(absX - 2.52)) + np.where((c_frac > 0.17) & (c_frac < 0.57), 0.0, 1.0),
        np.minimum(np.abs(c_frac - 0.18) * chord, np.abs(c_frac - 0.56) * chord) + np.where((absX > 1.67) & (absX < 2.53), 0.0, 1.0),
    )
    add_groove(gun_hatch_edge, is_wing & (Nz > 0.35), 0.0022, 0.52, 0.34, edge_wear=0.55)

    # Tailplane & fin seams (fin seam at Y=-4.10; horizontal tailplane front spar at Y=-3.65, hinge at Y=-4.00)
    add_groove(np.abs(Z - 0.77), is_tail, 0.0018, 0.32, 0.20)
    add_groove(np.abs(Y + 4.10), is_tail & (Z > 0.35), 0.0018, 0.32, 0.20)
    add_groove(np.abs(Y + 3.65), is_tail & (Z <= 0.35), 0.0018, 0.28, 0.18)

    # Gap round the trim tab of the rudder: upper edge, hinge line, lower edge (spec 0141).
    # Width >= ~1.25 rudder texels (3.75 mm/px) avoids sub-pixel Nyquist stair-stepping on sloped edges.
    tab_d = np.full((H, W), 9.0, dtype=np.float32)
    for (ya, za), (yb, zb) in zip(TAB, TAB[1:]):
        t = np.clip(((Y - ya) * (yb - ya) + (Z - za) * (zb - za)) / ((yb - ya) ** 2 + (zb - za) ** 2), 0.0, 1.0)
        tab_d = np.minimum(tab_d, np.hypot(Y - ya - t * (yb - ya), Z - za - t * (zb - za)))
    on_rudder = is_ctrl & (absX < 0.20) & (Y < -4.50) & (Z > 0.0)
    add_groove(tab_d, on_rudder, 0.0048, 0.52, 0.45, edge_wear=0.22)
    tab_gap = np.where(on_rudder, np.exp(-((tab_d / 0.0046) ** 2)), 0.0)
    albedo = albedo * (1.0 - 0.72 * tab_gap[:, :, None])

    # Flush rivets along fuselage stringers & aft wing ribs (kept ultra-subtle on forward puttied laminar wing)
    riv_y_long = np.abs(((Y + 0.022) % 0.044) - 0.022)
    riv_fuse_d = np.full((H, W), 1.0, dtype=np.float32)
    for rz in (0.16, -0.02, -0.18, -0.45):
        riv_fuse_d = np.minimum(riv_fuse_d, np.hypot(np.abs(Z - rz), riv_y_long))
    riv_fuse = np.where(is_fuse, 1.0 - smoothstep(0.0020, 0.0036, riv_fuse_d), 0.0)
    height[:] += riv_fuse * 0.10
    cavity[:] *= 1.0 - riv_fuse * 0.06

    riv_x = np.abs(((absX + 0.022) % 0.044) - 0.022)
    riv_wing_d = np.minimum(
        np.hypot(np.abs((c_frac - 0.40) * chord) - 0.015, riv_x),
        np.hypot(np.abs((c_frac - 0.72) * chord) - 0.015, riv_x),
    )
    riv_wing = np.where(is_wing & (c_frac > 0.36) & (c_frac < 0.90), 1.0 - smoothstep(0.0020, 0.0035, riv_wing_d), 0.0)
    height[:] += riv_wing * 0.09
    cavity[:] *= 1.0 - riv_wing * 0.05

    # Stressed-skin oil-canning on bare Alclad sheets
    is_metal_skin = is_fuse | is_wing | is_tail | is_ctrl
    oil_can = (
        np.sin(Y * 8.4 + n_broad * 3.2) * np.sin((absX + Z) * 9.8 + n_mid * 2.5) * 0.048
        + (n_mid - 0.5) * 0.040
        + (n_micro - 0.5) * 0.012
    )
    height[:] += np.where(is_metal_skin, oil_can, (n_micro - 0.5) * 0.020)

    # Tangent-space normal map (OpenGL +Y)
    h_img = Image.fromarray(np.uint8(np.clip((height * 0.28 + 0.5) * 255.0, 0, 255)))
    h_smooth = np.asarray(h_img.filter(ImageFilter.GaussianBlur(0.65)), dtype=np.float32) / 255.0
    dy, dx = np.gradient(h_smooth)
    strength = 2.4
    nx = -dx * strength
    ny = +dy * strength
    nz = np.ones_like(nx)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    normal_rgb = np.stack([nx * inv_len, ny * inv_len, nz * inv_len], axis=-1)
    normal_u8 = np.uint8(np.clip((normal_rgb * 0.5 + 0.5) * 255.0, 0, 255))
    del h_img, h_smooth, dx, dy, nx, ny, nz, inv_len, normal_rgb, height

    # =========================================================================
    # 5. OPERATIONAL ETO WEATHERING + PHYSICALLY BASED ORM (ROUGNESS/METALLIC)
    # =========================================================================
    print("[p51d-skin] Applying Merlin exhaust plumes, 6x .50 cal cordite & Alclad PBR...")

    # Bare Alclad vs Painted Satin Blue / Matte Olive Drab / Satin Wing Lacquer
    alclad_rough = 0.22 + 0.08 * panel_hash + 0.04 * (n_mid - 0.5) + 0.03 * (n_broad - 0.5)
    wing_rough = 0.35 + 0.05 * panel_hash + 0.04 * (n_broad - 0.5)
    painted_rough = 0.42 + 0.08 * (n_broad - 0.5) + 0.36 * ag_w + 0.40 * wing_walk_m

    roughness = np.where(is_lacquered_wing, wing_rough, alclad_rough).astype(np.float32)
    metallic = np.where(is_lacquered_wing, 0.48, 0.90).astype(np.float32)

    # Blend painted areas (blue nose, OD anti-glare, insignias, codes, walkways) to dielectric roughness
    roughness = roughness * (1.0 - paint_mask) + painted_rough * paint_mask
    metallic = metallic * (1.0 - paint_mask) + 0.03 * paint_mask

    # --- A. 12x Packard Merlin V-1650-7 exhaust stains down fuselage flanks ---
    # 6 stubs/side, open ends at Y=3.54..2.77, Z≈0.03 -> plume sweeps aft & slightly down to Y≈0.75
    d_ex = np.clip(3.62 - Y, 0.0, 3.2)
    ex_center_z = 0.040 - 0.056 * d_ex
    ex_sigma_z = 0.055 + 0.055 * (d_ex / 2.8)
    ex_trail = smoothstep(0.0, 0.12, d_ex) * (1.0 - smoothstep(0.95, 2.90, d_ex))
    ex_turb = 0.78 + 0.36 * n_stream + 0.18 * (n_fine - 0.5)
    ex_soot = np.where(
        is_fuse & (absX > 0.24) & (Y > 0.55) & (Y < 3.72),
        ex_trail * np.exp(-((Z - ex_center_z) / ex_sigma_z) ** 2) * ex_turb * 0.56,
        0.0,
    )
    ex_soot = np.clip(ex_soot, 0.0, 0.74)
    albedo = albedo * (1.0 - ex_soot[:, :, None] * 0.60) + COL_SOOT_LEAD[None, None, :] * (ex_soot[:, :, None] * 0.60)
    albedo = albedo * (1.0 - ex_soot[:, :, None] * 0.45) + COL_SOOT_DARK[None, None, :] * (ex_soot[:, :, None] * 0.45)

    # --- B. 6x .50 cal Browning M2 wing gun cordite streaks (|X| = 1.88, 2.12, 2.35 m, matching aircraft.json) ---
    gun_soot = np.zeros((H, W), dtype=np.float32)
    for gx in (1.88, 2.12, 2.35):
        d_gun = np.clip(c_frac, 0.0, 1.0)
        w_x = np.exp(-((absX - gx) / (0.036 + 0.038 * d_gun)) ** 2)
        in_streak = (1.0 - smoothstep(0.08, 0.36, d_gun)) * (0.70 + 0.45 * n_stream_fine)
        gun_soot = np.maximum(gun_soot, np.where(is_wing, w_x * in_streak * 0.48, 0.0))
    albedo = albedo * (1.0 - gun_soot[:, :, None]) + COL_SOOT_DARK[None, None, :] * gun_soot[:, :, None]

    soot_total = np.clip(np.maximum(ex_soot, gun_soot), 0.0, 1.0)
    roughness = np.maximum(roughness, 0.52 + 0.40 * soot_total)
    metallic *= 1.0 - 0.85 * soot_total

    # --- C. Wing-root boot scuffing & leading-edge / cowl-edge micro-chipping ---
    port_root = is_wing & (Nz > 0.35) & (X < -0.52) & (X > -1.25) & (Y > -0.55) & (Y < 1.10)
    root_dirt = np.where(
        port_root,
        np.clip((1.0 - smoothstep(0.58, 1.15, absX)) * (0.45 + 0.55 * n_mid) * 0.30, 0.0, 0.36),
        0.0,
    )
    albedo = albedo * (1.0 - root_dirt[:, :, None]) + COL_DIRT[None, None, :] * root_dirt[:, :, None]
    roughness = np.clip(roughness + 0.22 * root_dirt, 0.16, 0.96)

    chip_grain = 0.36 * n_fine + 0.42 * n_micro + 0.22 * n_micro
    chip_cluster = smoothstep(0.45, 0.76, n_mid * 0.68 + n_broad * 0.32)
    chip_paint = np.where(
        (paint_mask > 0.3) & (wear_edge_prox > 0.08),
        smoothstep(0.62, 0.76, chip_grain + 0.08 * wear_edge_prox) * wear_edge_prox * chip_cluster * 0.65,
        0.0,
    )
    chip_spin = np.where(
        is_spinner & (Y > 4.56),
        smoothstep(0.68, 0.80, chip_grain) * 0.28,
        0.0,
    )
    chips_metal = np.clip(np.maximum(chip_paint, chip_spin), 0.0, 1.0)
    primer_halo = np.clip(smoothstep(0.24, 0.50, chips_metal) * (1.0 - smoothstep(0.46, 0.70, chips_metal)), 0.0, 0.45)

    albedo = albedo * (1.0 - primer_halo[:, :, None]) + COL_ZINC_PRIMER[None, None, :] * primer_halo[:, :, None]
    albedo = albedo * (1.0 - chips_metal[:, :, None]) + COL_ALCLAD_BRIGHT[None, None, :] * chips_metal[:, :, None]
    metallic = np.clip(metallic + 0.80 * chips_metal, 0.0, 0.92)
    roughness = roughness * (1.0 - chips_metal) + 0.28 * chips_metal

    # --- D. Belly hydraulic / coolant oil seepage ---
    is_belly = is_fuse & (Nz < -0.15) & (Y > -3.5) & (Y < 3.6) & (absX < 0.42)
    oil_streaks = smoothstep(0.56, 0.78, n_stream * 0.60 + n_stream_fine * 0.40)
    oil_w = np.where(is_belly, smoothstep(-3.4, 0.4, Y) * oil_streaks * 0.36, 0.0)
    albedo = albedo * (1.0 - oil_w[:, :, None]) + COL_OIL[None, None, :] * oil_w[:, :, None]
    roughness = roughness * (1.0 - oil_w) + 0.24 * oil_w

    # --- E. Panel-line & AO crevice darkening ---
    cav_img = Image.fromarray(np.uint8(np.clip(cavity * 255.0, 0, 255)))
    cavity_s = np.asarray(cav_img.filter(ImageFilter.GaussianBlur(0.60)), dtype=np.float32) / 255.0
    del cav_img, cavity

    combined_ao = np.clip(ao_4k * cavity_s, 0.0, 1.0)
    albedo *= (0.78 + 0.22 * cavity_s)[:, :, None]
    albedo *= (0.86 + 0.14 * ao_4k)[:, :, None]
    roughness = np.clip(roughness + (1.0 - cavity_s) * 0.22, 0.16, 0.96)

    # =========================================================================
    # 6. SAVE 4K ALBEDO, 4K NORMAL, 2K ORM & 2K AO
    # =========================================================================
    print("[p51d-skin] Saving 4K albedo, 4K normal, 2K ORM and 2K AO...")
    albedo_u8 = np.uint8(np.clip(albedo * 255.0 + 0.5, 0, 255))
    Image.fromarray(albedo_u8, mode="RGB").save(out / "p51d_paint_albedo.png", optimize=True)
    Image.fromarray(normal_u8, mode="RGB").save(out / "p51d_camo_normal.png", optimize=True)

    orm_4k = np.stack([
        np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(roughness * 255.0 + 0.5, 0, 255)),
        np.uint8(np.clip(metallic * 255.0 + 0.5, 0, 255)),
    ], axis=-1)
    orm_2k_img = Image.fromarray(orm_4k, mode="RGB").resize((2048, 2048), Image.Resampling.LANCZOS)
    orm_2k_img.save(out / "p51d_camo_orm.png", optimize=True)

    ao_2k_img = Image.fromarray(np.uint8(np.clip(combined_ao * 255.0 + 0.5, 0, 255)), mode="L").resize(
        (2048, 2048), Image.Resampling.LANCZOS
    )
    ao_2k_img.save(out / "p51d_camo_ao.png", optimize=True)

    upper_wing = is_wing & (Nz > 0.35) & valid
    lower_wing = is_wing & (Nz < -0.35) & valid
    print(
        f"  [stats] upper-wing mean roughness: {roughness[upper_wing].mean():.3f} (metallic {metallic[upper_wing].mean():.2f}), "
        f"fuse mean metallic: {metallic[is_fuse & valid].mean():.2f}, "
        f"soot max: {soot_total.max():.2f}, chips >0.5 px: {int((chips_metal > 0.5).sum())}"
    )
    for fn in ("p51d_paint_albedo.png", "p51d_camo_normal.png", "p51d_camo_orm.png", "p51d_camo_ao.png"):
        p = out / fn
        print(f"  wrote {p} ({p.stat().st_size / (1024 * 1024):.2f} MiB)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: build_p51d_skin.py <cache_dir> <texture_dir>")
    synthesize(sys.argv[1], sys.argv[2])
