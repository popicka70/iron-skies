#!/usr/bin/env python3
"""Procedural 4K PBR surface & paint synthesizer for the Bell P-39Q Airacobra.

Consumes UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`) and
ambient occlusion (`ao_raw.png`) baked by `build_p39q.py` and writes:

    <texture_dir>/p39q_paint_albedo.png
    <texture_dir>/p39q_camo_normal.png
    <texture_dir>/p39q_camo_orm.png
    <texture_dir>/p39q_camo_ao.png

Historical identity: 1944 VVS Lend-Lease Guards Fighter Regiment (16th GIAP /
9th GIAD, Eastern Front 1944), tactical number "42" — USAAF factory Olive Drab 41
upper surfaces over Neutral Gray 43 undersides & underwing .50 gun pods, subtle
fresh green Soviet field overpaint patches covering USAAF star-and-bar rectangles,
authentic 1943-45 Soviet 5-point red stars with white + thin red outlines on
fuselage flanks and upper/lower wings, bold white tactical "42" reading cleanly
left-to-right on both sides, red Guards spinner & vertical tail tip, stressed-skin
panel lines, car-door outline, flush fasteners, and authentic mid-fuselage Allison
V-1710 exhaust staining behind the 12 exhaust stacks.

100% original Iron Skies artwork (Protected, ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# Historical 1944 USAAF Lend-Lease / VVS Guards palette (sRGB 0..1)
COL_OD41 = np.array([76, 80, 56], dtype=np.float32) / 255.0          # USAAF Olive Drab 41 (slightly sun-weathered)
COL_OD41_FRESH = np.array([62, 70, 46], dtype=np.float32) / 255.0    # Fresh VVS AMT-4 / OD overpaint patches
COL_NG43 = np.array([124, 130, 134], dtype=np.float32) / 255.0       # USAAF Neutral Gray 43 underside
COL_RED_STAR = np.array([178, 34, 30], dtype=np.float32) / 255.0     # VVS Red Star / Guards red trim
COL_SPINNER_RED = np.array([164, 32, 28], dtype=np.float32) / 255.0  # Guards red spinner & fin tip
COL_WHITE = np.array([218, 214, 202], dtype=np.float32) / 255.0      # Weathered tactical white
COL_DARK_TRIM = np.array([34, 36, 34], dtype=np.float32) / 255.0     # Dark outline / walkway
COL_SOOT = np.array([24, 22, 20], dtype=np.float32) / 255.0          # Allison exhaust carbon soot
COL_OIL = np.array([36, 32, 24], dtype=np.float32) / 255.0           # Exhaust oil & lead-tan halo
COL_CHIP = np.array([156, 162, 166], dtype=np.float32) / 255.0       # Bare Alclad paint chipping
COL_ANTIGLARE = np.array([50, 54, 40], dtype=np.float32) / 255.0     # Matte anti-glare upper nose panel


def draw_star_mask(size: int = 512, outer_r: float = 0.46) -> np.ndarray:
    """Crisp anti-aliased 5-point upright Soviet star mask in [0, 1] (top point at v=0)."""
    img = Image.new("L", (size, size), 0)
    dr = ImageDraw.Draw(img)
    cx = cy = size * 0.5
    r_out = size * outer_r
    # Exact geometric 5-point star inner radius: r_in = r_out * sin(18 deg) / sin(54 deg) = 0.381966
    r_in = r_out * 0.382
    pts = []
    for k in range(10):
        ang = -math.pi * 0.5 + k * math.pi / 5.0
        r = r_out if (k % 2 == 0) else r_in
        pts.append((cx + r * math.cos(ang), cy + r * math.sin(ang)))
    dr.polygon(pts, fill=255)
    return np.asarray(img, dtype=np.float32) / 255.0


def draw_tactical_number_masks(text: str = "42", w: int = 512, h: int = 384) -> tuple[np.ndarray, np.ndarray]:
    """Draw bold angular VVS Guards tactical numerals with subtle dark outline shadow.

    Returns `(fill_mask, outline_mask)` in [0, 1], reading left-to-right (u: 0->1, v: 0=top->1=bottom).
    """
    glyphs: dict[str, list[list[tuple[float, float]]]] = {
        "4": [
            [(0.64, 0.04), (0.82, 0.04), (0.82, 0.96), (0.64, 0.96)],
            [(0.66, 0.04), (0.80, 0.04), (0.24, 0.64), (0.08, 0.64)],
            [(0.08, 0.56), (0.94, 0.56), (0.94, 0.72), (0.08, 0.72)],
        ],
        "2": [
            [(0.10, 0.16), (0.26, 0.04), (0.76, 0.04), (0.90, 0.16), (0.90, 0.42),
             (0.76, 0.54), (0.30, 0.80), (0.90, 0.80), (0.90, 0.96), (0.08, 0.96),
             (0.08, 0.78), (0.68, 0.42), (0.72, 0.36), (0.72, 0.22), (0.64, 0.18),
             (0.32, 0.18), (0.24, 0.28), (0.10, 0.28)],
        ],
    }

    img_fill = Image.new("L", (w, h), 0)
    img_out = Image.new("L", (w, h), 0)
    dr_f = ImageDraw.Draw(img_fill)
    dr_o = ImageDraw.Draw(img_out)

    pad_x, pad_y = 28, 28
    n = len(text)
    gw = (w - 2 * pad_x) / max(n, 1)
    gh = h - 2 * pad_y

    for i, ch in enumerate(text):
        x0 = pad_x + i * gw + gw * 0.06
        cw = gw * 0.88
        for poly in glyphs.get(ch, []):
            pts = [(x0 + px * cw, pad_y + py * gh) for px, py in poly]
            # Outline pass: slightly expanded via thick polygon outline + offset stroke
            for ox, oy in ((-7, 0), (7, 0), (0, -7), (0, 7), (-5, -5), (5, -5), (-5, 5), (5, 5)):
                dr_o.polygon([(p[0] + ox, p[1] + oy) for p in pts], fill=255)
            dr_f.polygon(pts, fill=255)

    return (
        np.asarray(img_fill, dtype=np.float32) / 255.0,
        np.asarray(img_out, dtype=np.float32) / 255.0,
    )


def sample_mask(mask: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    mh, mw = mask.shape
    ix = np.clip((u * (mw - 1)).astype(np.int32), 0, mw - 1)
    iy = np.clip((v * (mh - 1)).astype(np.int32), 0, mh - 1)
    inside = (u >= 0.0) & (u <= 1.0) & (v >= 0.0) & (v <= 1.0)
    return np.where(inside, mask[iy, ix], 0.0)


def apply_soviet_star(
    base: np.ndarray,
    mask_cond: np.ndarray,
    u: np.ndarray,
    v: np.ndarray,
    m_red_outer: np.ndarray,
    m_white: np.ndarray,
    m_red_inner: np.ndarray,
) -> np.ndarray:
    """Stamp authentic 1943-45 VVS red star with white outline and thin red outer border."""
    s_out = sample_mask(m_red_outer, u, v) > 0.45
    s_wht = sample_mask(m_white, u, v) > 0.45
    s_in = sample_mask(m_red_inner, u, v) > 0.45
    base = np.where((mask_cond & s_out)[..., None], COL_RED_STAR, base)
    base = np.where((mask_cond & s_wht)[..., None], COL_WHITE, base)
    base = np.where((mask_cond & s_in)[..., None], COL_RED_STAR, base)
    return base


def main() -> None:
    cache = Path(sys.argv[1])
    tex_dir = Path(sys.argv[2])
    tex_dir.mkdir(parents=True, exist_ok=True)

    pos = np.load(cache / "pos.npy")[..., :3].astype(np.float32) - 10.0
    nrm = np.load(cache / "nrm.npy")[..., :3].astype(np.float32) * 2.0 - 1.0
    tag_raw = np.load(cache / "tag.npy")
    if tag_raw.ndim == 3:
        tag_raw = tag_raw[..., 0]
    tag = np.rint(tag_raw.astype(np.float32) * 10.0).astype(np.int32)
    h, w = tag.shape
    valid = np.linalg.norm(nrm, axis=-1) > 0.25

    x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]
    nx, ny, nz = nrm[..., 0], nrm[..., 1], nrm[..., 2]

    # Part tags written by build_p39q.py:
    #   0 = Fuselage (Front, Center, Rear)
    #   1 = Main Wing + Flaps + Ailerons
    #   2 = Tailplane + Elevators
    #   3 = Spinner (Guards red)
    #   4 = Canopy framing (painted OD)
    #   5 = Dorsal carburettor scoop
    #   6 = Underwing .50 cal M2 gun pods (Neutral Gray 43)
    #   7 = Fin & Rudder

    # 1. Base USAAF Lend-Lease Olive Drab 41 over Neutral Gray 43 demarcation
    # Soft wavy airbrushed demarcation along lower fuselage flanks & wing/tail leading edges
    demarc_wave = 0.035 * np.sin(y * 2.4 + x * 1.7) + 0.020 * np.cos(y * 5.1)
    # At the wing the olive runs unbroken over the root fairing and leaves only the belly grey (p39q-3, -8, -9)
    fuse_demarc_z = np.interp(
        y, [-4.50, -3.60, -2.90, -2.40, -1.80, 0.76, 1.25, 2.00, 2.50],
        [-0.34, -0.44, -0.56, -0.63, -0.70, -0.70, -0.44, -0.30, -0.28]) + 0.6 * demarc_wave
    is_fuse_upper = ((tag == 0) | (tag == 5)) & ((z > fuse_demarc_z) | (nz > 0.10))
    fairing_tail = (np.abs(x) < 0.60) & (y < -1.95)
    is_wing_upper = (tag == 1) & np.where(fairing_tail, z > fuse_demarc_z, nz > -0.16)
    is_tail_upper = (tag == 2) & (nz > -0.12)
    is_upper = is_fuse_upper | is_wing_upper | is_tail_upper | (tag == 7) | (tag == 4)

    # Subtle weathered tonal variation in Olive Drab 41 (oxidized paint blotches across panels)
    od_var = (
        0.5
        + 0.26 * np.sin(y * 1.9 + x * 1.4)
        + 0.16 * np.cos(y * 4.3 - z * 3.8 + x * 2.9)
        + 0.08 * np.sin(x * 7.2 + y * 6.5)
    )
    od_tone = COL_OD41 * (0.92 + 0.15 * od_var[..., None])
    ng_tone = COL_NG43 * (0.95 + 0.09 * od_var[..., None])
    base = np.where(is_upper[..., None], od_tone, ng_tone)

    # Underwing .50 gun pods (tag == 6): Neutral Gray 43 matching lower wing
    base = np.where((tag == 6)[..., None], ng_tone * 0.96, base)

    # Matte anti-glare strip on upper nose ahead of windscreen (y in [1.10, 2.90], |x| < 0.24)
    antiglare = (tag == 0) & (nz > 0.55) & (y > 1.05) & (y < 2.88) & (np.abs(x) < 0.24 - 0.03 * np.clip(y - 1.1, 0.0, 1.8))
    base = np.where(antiglare[..., None], COL_ANTIGLARE, base)

    # 2. Subtle fresh VVS dark-green overpaint rectangles where factory USAAF stars-and-bars were painted out!
    # Rear fuselage USAAF bar patch (centered near y = -2.75, z = -0.02)
    on_fside = (tag == 0) & (np.abs(nx) > 0.52)
    over_fuse = on_fside & (np.abs(y - (-2.78)) < 0.52) & (np.abs(z - (-0.02)) < 0.24)
    base = np.where(over_fuse[..., None], COL_OD41_FRESH * (0.97 + 0.06 * od_var[..., None]), base)

    # Upper port wing USAAF star-and-bar overpaint patch (x in [-4.05, -3.05], y in [-0.72, -0.10])
    on_wtop = (tag == 1) & (nz > 0.55)
    on_wbot = (tag == 1) & (nz < -0.55)
    over_wtop = on_wtop & (x < -2.98) & (x > -4.12) & (y > -0.78) & (y < -0.02)
    base = np.where(over_wtop[..., None], COL_OD41_FRESH * (0.97 + 0.06 * od_var[..., None]), base)

    # 3. Guards Red Nose Spinner (tag == 3) & Red Vertical Tail Tip (tag == 7, z > 1.24)
    base = np.where((tag == 3)[..., None], COL_SPINNER_RED, base)
    # Thin white trim ring at rear base of spinner (y in [2.95, 3.01])
    spin_ring = (tag == 3) & (y < 3.01) & (y > 2.95)
    base = np.where(spin_ring[..., None], COL_WHITE, base)

    # Red Guards vertical tail tip (upper fin & rudder cap above z = 1.24, with thin white band at z = 1.19..1.24)
    fin_red_tip = (tag == 7) & (z > 1.24)
    fin_wht_band = (tag == 7) & (z >= 1.19) & (z <= 1.24)
    base = np.where(fin_red_tip[..., None], COL_SPINNER_RED, base)
    base = np.where(fin_wht_band[..., None], COL_WHITE, base)

    # 4. Crisp 1943-45 Soviet 5-Point Red Stars (white outline + thin red outer border)
    m_star_outer = draw_star_mask(512, outer_r=0.475)
    m_star_white = draw_star_mask(512, outer_r=0.445)
    m_star_inner = draw_star_mask(512, outer_r=0.390)

    # 4a. Fuselage sides (centered at y = -2.80, z = -0.02, diameter 0.64 m — aft of "42", clear of tailplane!)
    star_f_r = 0.34
    u_sf = (y - (-2.80)) / (2.0 * star_f_r) + 0.5
    v_sf = (0.00 - z) / (2.0 * star_f_r) + 0.5
    base = apply_soviet_star(base, on_fside, u_sf, v_sf, m_star_outer, m_star_white, m_star_inner)

    # 4b. Upper wings (BOTH port and starboard per VVS 1944 practice! Centered at |x| = 3.60, y = -0.22, D = 0.86 m)
    # Top star points forward (+Y -> v=0)
    star_w_r = 0.45
    u_wt = (np.abs(x) - 3.60) / (2.0 * star_w_r) + 0.5
    v_wt = ((-0.22) - y) / (2.0 * star_w_r) + 0.5
    base = apply_soviet_star(base, on_wtop & (np.abs(x) > 2.95) & (np.abs(x) < 4.45), u_wt, v_wt, m_star_outer, m_star_white, m_star_inner)

    # 4c. Lower wings (BOTH port and starboard! Centered at |x| = 3.60, y = -0.22, D = 0.86 m)
    base = apply_soviet_star(base, on_wbot & (np.abs(x) > 2.95) & (np.abs(x) < 4.45), u_wt, v_wt, m_star_outer, m_star_white, m_star_inner)

    # 5. Bold White Tactical Fuselage Number "42" (reading cleanly LEFT-TO-RIGHT on BOTH sides!)
    # Positioned on mid-rear fuselage flank ahead of the red star (y in [-2.22, -1.36], z in [-0.26, +0.26])
    # Clear of the 12 Allison exhaust stacks (which end at y = -1.27, z = 0.00) and clear of the star (y = -2.80)!
    m_num_fill, m_num_out = draw_tactical_number_masks("42", 512, 384)
    y_num_lo, y_num_hi = -2.24, -1.42
    z_num_lo, z_num_hi = -0.24, +0.24
    v_num = (z_num_hi - z) / (z_num_hi - z_num_lo)

    # Port side (nx < -0.52): looking at port flank, nose (+Y) is on the LEFT, tail (-Y) is on the RIGHT!
    # So u=0 is at y_num_hi (forward) and u=1 is at y_num_lo (aft): u = (y_num_hi - y) / (y_num_hi - y_num_lo)
    port_f = on_fside & (nx < -0.52)
    u_num_port = (y_num_hi - y) / (y_num_hi - y_num_lo)
    base = np.where((port_f & (sample_mask(m_num_out, u_num_port, v_num) > 0.45))[..., None], COL_DARK_TRIM, base)
    base = np.where((port_f & (sample_mask(m_num_fill, u_num_port, v_num) > 0.45))[..., None], COL_WHITE, base)

    # Starboard side (nx > +0.52): looking at starboard flank, tail (-Y) is on the LEFT, nose (+Y) is on the RIGHT!
    # So u=0 is at y_num_lo (aft) and u=1 is at y_num_hi (forward): u = (y - y_num_lo) / (y_num_hi - y_num_lo)
    stbd_f = on_fside & (nx > 0.52)
    u_num_stbd = (y - y_num_lo) / (y_num_hi - y_num_lo)
    base = np.where((stbd_f & (sample_mask(m_num_out, u_num_stbd, v_num) > 0.45))[..., None], COL_DARK_TRIM, base)
    base = np.where((stbd_f & (sample_mask(m_num_fill, u_num_stbd, v_num) > 0.45))[..., None], COL_WHITE, base)

    # 6. Wing-root anti-slip black walkways (authentic P-39 boarding walkways adjacent to car doors)
    # The inner edge follows the outer edge of the root fairing; 0.35 m wide, leading edge to trailing edge.
    walk_in = np.interp(y, [-1.72, -1.50, -1.10, -0.80, -0.30, 0.30, 0.78], [0.80, 0.76, 0.69, 0.63, 0.58, 0.55, 0.50])
    walkway = on_wtop & (np.abs(x) > walk_in) & (np.abs(x) < walk_in + 0.35) & (y > -1.72) & (y < 0.44)
    walk_grain = 0.92 + 0.16 * (
        0.5 + 0.5 * np.sin(x * 137.3 + y * 91.7) * np.cos(x * 67.1 - y * 153.9)
    )
    base = np.where(walkway[..., None], COL_DARK_TRIM * 0.82 * walk_grain[..., None], base)

    # 7. Stressed-skin panel seams, car-door outline, nose gun-bay hatches, and subtle rivets
    # Fuselage circumferential frames every 0.58 m + nose gun bay hatch doors + car-door outline
    fuse_seam_y = np.abs(np.sin((y - 0.15) * math.pi / 0.58)) < 0.016
    fuse_seam_z = (np.abs(nx) > 0.45) & (np.abs(np.sin((z + 0.10) * math.pi / 0.42)) < 0.014)
    # Car-door vertical seams at y = -0.16 and y = +0.52 (below sill z in [-0.30, +0.20])
    car_door_seam = (
        on_fside
        & (z > -0.32)
        & (z < 0.22)
        & (
            (np.abs(y - (-0.16)) < 0.008)
            | (np.abs(y - 0.52) < 0.008)
            | ((y > -0.16) & (y < 0.52) & (np.abs(z - (-0.31)) < 0.008))
        )
    )
    # Wing rib & spar panel lines
    wing_seam_x = (tag == 1) & (np.abs(np.sin(x * math.pi / 0.62)) < 0.015)
    wing_seam_y = (tag == 1) & (np.abs(np.sin((y + 0.12 * np.abs(x)) * math.pi / 0.56)) < 0.015)
    tail_seam = ((tag == 2) | (tag == 7)) & (
        (np.abs(np.sin(x * math.pi / 0.55)) < 0.016)
        | (np.abs(np.sin(y * math.pi / 0.52)) < 0.016)
        | (np.abs(np.sin(z * math.pi / 0.48)) < 0.016)
    )
    seam = (
        ((tag == 0) & (fuse_seam_y | fuse_seam_z))
        | car_door_seam
        | wing_seam_x
        | wing_seam_y
        | tail_seam
    )
    base = np.where(seam[..., None], base * 0.78, base)

    # 8. Authentic Mid-Fuselage Allison V-1710 Exhaust Staining!
    # The 12 exhaust stacks sit at X = +-0.43, Y = -1.27..-0.38, Z = 0.00 (right behind the car doors!).
    # Soot & hot-oil streak sweeps aft along the fuselage flank from y = -0.35 down to y = -2.65!
    soot_zone = on_fside & (y < -0.34) & (y > -2.75) & (z > -0.30) & (z < 0.26)
    dist_aft = np.clip((-0.34 - y) / 2.40, 0.0, 1.0)
    # Slight downward droop in slipstream behind the wing/canopy
    z_center = 0.00 - 0.045 * dist_aft
    sigma_z = 0.055 + 0.075 * dist_aft
    plume = np.exp(-(((z - z_center) / sigma_z) ** 2)) * (1.0 - dist_aft) ** 1.35
    # Intensify directly around the 6 stack outlets (-1.28..-0.38)
    at_stacks = np.where((y > -1.32) & (y < -0.36), 1.0, 0.72)
    soot_a = np.where(soot_zone, np.clip(plume * at_stacks * 0.52, 0.0, 0.55), 0.0)
    oil_halo = np.where(soot_zone, np.clip(np.exp(-(((z - z_center) / (sigma_z * 1.6)) ** 2)) * (1.0 - dist_aft) * 0.20, 0.0, 0.22), 0.0)
    base = base * (1.0 - oil_halo[..., None]) + COL_OIL * oil_halo[..., None]
    base = base * (1.0 - soot_a[..., None]) + COL_SOOT * soot_a[..., None]

    # Subtle cordite soot behind the underwing .50 M2 gun pods & nose .50 gun ports
    nose_gun_soot = (
        (tag == 0)
        & (nz > 0.25)
        & (y > 1.75)
        & (y < 2.72)
        & (np.abs(np.abs(x) - 0.165) < 0.055)
    )
    ng_s = np.where(nose_gun_soot, np.clip((y - 1.75) / 0.95, 0.0, 1.0) * 0.30, 0.0)
    base = base * (1.0 - ng_s[..., None]) + COL_SOOT * ng_s[..., None]

    # Subtle irregular Alclad paint wear/chipping ONLY along narrow walkway outer borders & car-door sill
    chip_h = (
        np.sin(x * 57.1 + y * 83.3) * np.cos(y * 119.7 - x * 41.9)
        + 0.65 * np.sin(x * 131.3 - y * 97.1 + z * 73.7)
    )
    walk_border = (
        on_wtop
        & (y > -1.74)
        & (y < 0.46)
        & ((np.abs(np.abs(x) - walk_in - 0.35) < 0.028) | (np.abs(y - (-1.72)) < 0.025))
    )
    door_sill = on_fside & (y > -0.18) & (y < 0.54) & (np.abs(z - 0.17) < 0.028)
    chip_mask = (walk_border | door_sill) & (chip_h > 1.05)
    base = np.where(chip_mask[..., None], base * 0.52 + COL_CHIP * 0.48, base)

    # Canopy framing (tag == 4): dark weathered Olive Drab 41
    base = np.where((tag == 4)[..., None], COL_OD41 * 0.88, base)

    # 9. Ambient Occlusion modulation
    ao_path = cache / "ao_raw.png"
    if ao_path.exists():
        ao_im = Image.open(ao_path).convert("L").resize((w, h), Image.BILINEAR)
        ao = np.asarray(ao_im, dtype=np.float32) / 255.0
    else:
        ao = np.ones((h, w), dtype=np.float32)
    ao = np.clip(0.36 + 0.64 * ao, 0.0, 1.0)
    base = np.clip(base * (0.78 + 0.22 * ao[..., None]), 0.0, 1.0)

    # 10. Tangent-space normal map (crisp recessed panel lines + subtle stressed-skin oil-canning)
    oil_can = 0.04 * np.sin(x * math.pi / 0.31) * np.sin(y * math.pi / 0.29)
    height = np.where(seam, -0.36, oil_can).astype(np.float32)
    height = np.where(car_door_seam, -0.52, height)
    dx_h = np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    dy_h = np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    strength = 1.55
    nnx = -dx_h * strength
    nny = dy_h * strength
    nnz = np.ones_like(nnx)
    inv_l = 1.0 / np.sqrt(nnx * nnx + nny * nny + nnz * nnz + 1e-8)
    normal_rgb = np.stack([nnx * inv_l * 0.5 + 0.5, nny * inv_l * 0.5 + 0.5, nnz * inv_l * 0.5 + 0.5], axis=-1)
    normal_rgb = np.where(valid[..., None], normal_rgb, np.array([0.5, 0.5, 1.0], dtype=np.float32))

    # 11. ORM: R=AO, G=Roughness, B=Metallic
    rough = np.where(is_upper, 0.60, 0.56).astype(np.float32)
    rough = np.where(antiglare | walkway, 0.84, rough)
    rough = np.where(tag == 3, 0.42, rough)        # satin red spinner
    rough = np.where(soot_a > 0.10, 0.86, rough)   # matte exhaust carbon
    rough = np.where(chip_mask, 0.32, rough)       # shiny exposed Alclad
    metal = np.full((h, w), 0.06, dtype=np.float32)
    metal = np.where(tag == 3, 0.14, metal)
    metal = np.where(chip_mask, 0.78, metal)
    orm = np.stack([ao, rough, metal], axis=-1)

    Image.fromarray(np.clip(base * 255.0, 0, 255).astype(np.uint8), "RGB").save(tex_dir / "p39q_paint_albedo.png")
    Image.fromarray(np.clip(normal_rgb * 255.0, 0, 255).astype(np.uint8), "RGB").save(tex_dir / "p39q_camo_normal.png")
    Image.fromarray(np.clip(orm * 255.0, 0, 255).astype(np.uint8), "RGB").resize((w // 2, h // 2), Image.BILINEAR).save(
        tex_dir / "p39q_camo_orm.png"
    )
    Image.fromarray(np.clip(ao * 255.0, 0, 255).astype(np.uint8), "L").resize((w // 2, h // 2), Image.BILINEAR).save(
        tex_dir / "p39q_camo_ao.png"
    )
    print(f"[p39q-skin] wrote {w}x{h} VVS Guards 'White 42' PBR maps to {tex_dir}")


if __name__ == "__main__":
    main()
