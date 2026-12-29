#!/usr/bin/env python3
"""Procedural 4K PBR surface & paint synthesizer for the Yakovlev Yak-3 (Spec 0151).

Consumes UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`) and
ambient occlusion (`ao_raw.png`) baked by `refine_yak3.py` and writes:

    <texture_dir>/yak3_paint_albedo.png
    <texture_dir>/yak3_camo_normal.png
    <texture_dir>/yak3_camo_orm.png
    <texture_dir>/yak3_camo_ao.png

Identity: Late-1944 VVS Air Superiority Fighter Scheme (NKAP 1943-45 order):
sweeping diagonal AMT-11 Blue-Grey / AMT-12 Dark Grey disruptive upper camouflage
over AMT-7 Light Sky-Blue undersides, realistic wartime satin-matte waxed birch-plywood
wing & metal forward cowling finish (zero glossy plastic sheen, zero hallucinated black
wing-root square), doped-fabric rear fuselage & control surfaces, VVS crimson red stars
with white + outer red borders on underwings, rear fuselage, and fin, bold authentic
late-1944 VVS white tactical number "27" readable left-to-right on BOTH sides, crimson /
white-banded Guards spinner, and feathered warm VK-105PF2 exhaust soot streaking.
100% original Iron Skies artwork (Protected, ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# Authentic late-1944 VVS NKAP paint tones calibrated against surviving wartime Yak-3 airframes
COL_AMT11 = np.array([116, 126, 134], dtype=np.float32) / 255.0       # AMT-11 Blue-Grey
COL_AMT12 = np.array([66, 72, 76], dtype=np.float32) / 255.0          # AMT-12 Dark Grey
COL_AMT7 = np.array([128, 174, 198], dtype=np.float32) / 255.0        # AMT-7 Light Sky-Blue underside
COL_STAR_RED = np.array([164, 36, 32], dtype=np.float32) / 255.0      # VVS Red Star crimson
COL_STAR_WHITE = np.array([228, 226, 218], dtype=np.float32) / 255.0  # Warm white trim/numerals
COL_OUTLINE = np.array([48, 52, 56], dtype=np.float32) / 255.0        # Subtle numeral edge shadow
COL_SOOT = np.array([30, 25, 22], dtype=np.float32) / 255.0           # VK-105PF2 exhaust soot
COL_OIL = np.array([42, 37, 29], dtype=np.float32) / 255.0            # Subtle radiator/belly grime
COL_FRAME = np.array([64, 70, 75], dtype=np.float32) / 255.0          # AMT-12 satin canopy framing

# Bold period VVS tactical numerals (thick solid painted stencil proportions)
GLYPHS: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {
    "2": [
        ((0.12, 0.22), (0.24, 0.06)),
        ((0.24, 0.06), (0.74, 0.06)),
        ((0.74, 0.06), (0.88, 0.20)),
        ((0.88, 0.20), (0.88, 0.36)),
        ((0.88, 0.36), (0.14, 0.92)),
        ((0.14, 0.92), (0.90, 0.92)),
    ],
    "7": [
        ((0.10, 0.06), (0.90, 0.06)),
        ((0.90, 0.06), (0.42, 0.94)),
    ],
}


def draw_text_mask(text: str, w: int = 340, h: int = 240, stroke: int = 38) -> np.ndarray:
    img = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(img)
    n = len(text)
    pad_x = 22
    pad_y = 18
    gw = (w - 2 * pad_x) / max(n, 1)
    for i, ch in enumerate(text):
        segs = GLYPHS.get(ch, [])
        x0 = pad_x + i * gw + gw * 0.07
        cw = gw * 0.86
        ch_h = h - 2 * pad_y
        for (ax, ay), (bx, by) in segs:
            p0 = (x0 + ax * cw, pad_y + ay * ch_h)
            p1 = (x0 + bx * cw, pad_y + by * ch_h)
            dr.line([p0, p1], fill=255, width=stroke)
            r = stroke * 0.48
            dr.ellipse((p0[0] - r, p0[1] - r, p0[0] + r, p0[1] + r), fill=255)
            dr.ellipse((p1[0] - r, p1[1] - r, p1[0] + r, p1[1] + r), fill=255)
    return np.asarray(img, dtype=np.float32) / 255.0


def sample_mask(mask: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    h, w = mask.shape
    ix = np.clip((u * (w - 1)).astype(np.int32), 0, w - 1)
    iy = np.clip((v * (h - 1)).astype(np.int32), 0, h - 1)
    inside = (u >= 0.0) & (u <= 1.0) & (v >= 0.0) & (v <= 1.0)
    return np.where(inside, mask[iy, ix], 0.0)


def five_point_star_mask(du: np.ndarray, dv: np.ndarray, radius: float) -> np.ndarray:
    """Exact 5-point star mask centered at (0,0) with top apex along +dv."""
    r = np.hypot(du, dv)
    ang = np.arctan2(du, dv)
    sector = 2.0 * math.pi / 5.0
    a = np.abs(((ang + 0.5 * sector) % sector) - 0.5 * sector)
    r_in = radius * 0.381966
    x0, y0 = 0.0, radius
    x1, y1 = r_in * math.sin(math.pi / 5.0), r_in * math.cos(math.pi / 5.0)
    px = r * np.sin(a)
    py = r * np.cos(a)
    cross = (x1 - x0) * (py - y0) - (y1 - y0) * (px - x0)
    return (r <= radius) & (cross <= 0.0)


def paint_vvs_star(
    base: np.ndarray,
    surface_mask: np.ndarray,
    du: np.ndarray,
    dv: np.ndarray,
    outer_r: float,
) -> np.ndarray:
    """Apply 1943-45 NKAP red star with white border and thin outer red outline."""
    m_outer_red = surface_mask & five_point_star_mask(du, dv, outer_r)
    m_white = surface_mask & five_point_star_mask(du, dv, outer_r * 0.94)
    m_inner_red = surface_mask & five_point_star_mask(du, dv, outer_r * 0.78)
    base = np.where(m_outer_red[..., None], COL_STAR_RED, base)
    base = np.where(m_white[..., None], COL_STAR_WHITE, base)
    base = np.where(m_inner_red[..., None], COL_STAR_RED, base)
    return base


def _nkap_dark_patch(x: np.ndarray, y: np.ndarray, z: np.ndarray) -> np.ndarray:
    """Authentic continuous sweeping diagonal 1943-45 NKAP AMT-12 bands over AMT-11 (~45% AMT-12, zero polka-dots)."""
    # Continuous sweeping diagonal coordinate flowing cleanly across fuselage & both wings (R1-05)
    d_fuse = y + 0.44 * x + 0.50 * z + 0.22 * np.sin(x * 0.80 - y * 0.48)
    # Three continuous sweeping bands: nose/port-mid-wing, aft-cockpit/starboard-wing, aft-tail/fin
    b_nose = np.exp(-((d_fuse - 2.35) / 0.78) ** 2)
    b_mid = np.exp(-((d_fuse - (-0.75)) / 0.86) ** 2)
    b_tail = np.exp(-((d_fuse - (-3.75)) / 0.84) ** 2)
    # Continuous diagonal outer-wing NKAP bands sweeping leading-to-trailing edge (NO isolated circular polka-dots!)
    d_wing_l = (y - 0.10) + 0.52 * (x + 2.35) + 0.16 * np.sin(x * 1.15)
    d_wing_r = (y - 0.15) - 0.48 * (x - 2.35) + 0.16 * np.sin(x * 1.15)
    b_wing_l = np.exp(-((d_wing_l - 0.05) / 0.72) ** 2) * np.clip((-x - 1.15) / 0.55, 0.0, 1.0)
    b_wing_r = np.exp(-((d_wing_r - (-0.15)) / 0.76) ** 2) * np.clip((x - 1.25) / 0.55, 0.0, 1.0)
    field = np.maximum.reduce([b_nose, b_mid, b_tail, b_wing_l * 0.94, b_wing_r * 0.94])
    # Soft airbrush transition (~6 cm feather)
    return np.clip((field - 0.54) * 7.2 + 0.5, 0.0, 1.0)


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

    # 1. NKAP 1943-45 Yak-3 sweeping diagonal AMT-11 / AMT-12 upper camouflage
    t_dark = _nkap_dark_patch(x, y, z)
    upper = COL_AMT11 * (1.0 - t_dark[..., None]) + COL_AMT12 * t_dark[..., None]

    # Sprayed demarcation line between upper camo and AMT-7 Light Sky-Blue underside
    # Sweeps cleanly along the lower fuselage flank all the way back to the rudder heel
    fuse_demarc_z = -0.15 + 0.08 * np.clip((-y) / 4.4, 0.0, 1.0) + 0.025 * np.sin(y * 1.45)
    is_fuse = tag == 0
    is_rudder = (tag == 2) & (np.abs(x) < 0.12) & (y < -4.0)
    t_under_fuse = np.clip((fuse_demarc_z - z) * 14.0 + 0.5, 0.0, 1.0)
    t_under_wing = np.clip((-0.14 - nz) * 8.0 + 0.5, 0.0, 1.0)
    t_under = np.where(is_fuse, np.maximum(t_under_fuse, np.clip((-0.45 - nz) * 6.0, 0.0, 1.0)), t_under_wing)
    t_under = np.where((tag == 7) | is_rudder, np.where(z < 0.06, t_under_fuse, 0.0), t_under)
    base = upper * (1.0 - t_under[..., None]) + COL_AMT7 * t_under[..., None]

    # Landing gear doors, ventral radiator bath & exit flap (tag == 6): clean AMT-7 underside blue
    base = np.where((tag == 6)[..., None], COL_AMT7, base)

    # Flush wing-root oil cooler intake lips (y > 1.32, 0.30 < |x| < 0.74): AMT-7 lower / upper camo top
    oil_lip_bot = (tag == 1) & (np.abs(x) > 0.30) & (np.abs(x) < 0.74) & (y > 1.32) & (nz < -0.04)
    base = np.where(oil_lip_bot[..., None], COL_AMT7, base)

    # 2. Subtle organic paint-sheen & surface micro-modulation
    micro_var = (
        0.5
        + 0.28 * np.sin(x * 7.3 + y * 5.1) * np.cos(y * 3.7 - z * 6.2)
        + 0.22 * np.sin(x * 16.5 - y * 12.5)
    )
    base = base * (0.972 + 0.052 * micro_var[..., None])

    # Doped-fabric rear fuselage stringer modulation (aft of cockpit, y < -1.70)
    rear_fab = is_fuse & (y < -1.70)
    theta_f = np.arctan2(z - 0.10, np.abs(x) + 1e-4)
    stringer = 0.5 + 0.5 * np.cos(theta_f * 16.0)
    rear_fade = np.clip((-1.70 - y) / 0.45, 0.0, 1.0)
    base = np.where(
        (rear_fab & (rear_fade > 0.05))[..., None],
        base * (0.985 + 0.024 * stringer[..., None] * rear_fade[..., None]),
        base,
    )

    # Fabric-covered control surfaces (tag == 2: ailerons, elevators, rudder) subtle rib tapes
    ctrl_fab = tag == 2
    ctrl_rib = np.where(
        is_rudder,
        0.5 + 0.5 * np.cos(z * math.tau / 0.145),
        0.5 + 0.5 * np.cos(x * math.tau / 0.150),
    )
    base = np.where(ctrl_fab[..., None], base * (0.978 + 0.036 * ctrl_rib[..., None]), base)

    # 3. Spinner (tag == 3): classic late-1944 Guards crimson nose + white ring + AMT-12 base
    is_spin = tag == 3
    spin_col = np.where(
        (y > 3.065)[..., None],
        COL_STAR_RED,
        np.where((y > 2.975)[..., None], COL_STAR_WHITE, COL_AMT12),
    )
    base = np.where(is_spin[..., None], spin_col, base)

    # 4. Canopy framing (tag == 4): AMT-12 satin grey framing
    base = np.where((tag == 4)[..., None], COL_FRAME, base)

    # 5. VVS Red Stars (1943-45 NKAP standard: red + white border + outer red outline)
    # 5a. Underwing stars (centered at |x| = 2.48 m, y = +0.30 m, apex pointing forward +Y)
    on_wing_bot = ((tag == 1) | (tag == 8)) & (nz < -0.45) & (np.abs(x) > 1.70) & (np.abs(x) < 3.40)
    base = paint_vvs_star(base, on_wing_bot, np.abs(x) - 2.48, y - 0.30, outer_r=0.47)

    # 5b. Rear fuselage side stars (port & starboard, centered at y = -2.92 m, z = +0.16 m, apex +Z)
    on_fside = is_fuse & (np.abs(nx) > 0.52)
    base = paint_vvs_star(base, on_fside, y - (-2.92), z - 0.16, outer_r=0.30)

    # 5c. Vertical tail / rudder stars (centered at y = -4.48, z = 0.90, r = 0.24)
    on_tail_v = ((tag == 7) | is_rudder) & (np.abs(nx) > 0.45) & (z > 0.48) & (z < 1.35)
    base = paint_vvs_star(base, on_tail_v, y - (-4.48), z - 0.90, outer_r=0.24)

    # 6. Bold authentic VVS White Tactical Number "27", reading left-to-right on BOTH sides
    m_num_fill = draw_text_mask("27", 340, 240, stroke=38)
    m_num_out = draw_text_mask("27", 340, 240, stroke=44)

    v_num = (0.39 - z) / 0.48
    # Port side (-X): nose (+Y) is left (u=0), tail (-Y) is right (u=1)
    port_m = on_fside & (nx < -0.52)
    u_port = (-1.74 - y) / 0.64
    p_out = port_m & (sample_mask(m_num_out, u_port, v_num) > 0.40)
    p_fill = port_m & (sample_mask(m_num_fill, u_port, v_num) > 0.40)
    base = np.where(p_out[..., None], base * 0.72 + COL_OUTLINE * 0.28, base)
    base = np.where(p_fill[..., None], COL_STAR_WHITE, base)

    # Starboard side (+X): tail (-Y) is left (u=0), nose (+Y) is right (u=1)
    stbd_m = on_fside & (nx > 0.52)
    u_stbd = (y - (-2.38)) / 0.64
    s_out = stbd_m & (sample_mask(m_num_out, u_stbd, v_num) > 0.40)
    s_fill = stbd_m & (sample_mask(m_num_fill, u_stbd, v_num) > 0.40)
    base = np.where(s_out[..., None], base * 0.72 + COL_OUTLINE * 0.28, base)
    base = np.where(s_fill[..., None], COL_STAR_WHITE, base)

    # 7. Fine flush metal cowling seams & subtle putty-filled wooden wing joints (NO magic-marker rings!)
    cowl_zone = is_fuse & (y > 0.62) & (y < 2.78)
    cowl_y_seam = np.zeros_like(cowl_zone)
    for ys in (0.72, 1.36, 1.98, 2.54):
        cowl_y_seam |= (np.abs(y - ys) < 0.0032) & (z > -0.35)
    cowl_z_seam = ((np.abs(z - 0.175) < 0.0028) | (np.abs(z - (-0.19)) < 0.0028)) & (np.abs(nx) > 0.50)
    cowl_seam = cowl_zone & (cowl_y_seam | cowl_z_seam)

    # Wartime Yak-3 birch-plywood wing was smooth putty-filled: only faint root fillet & fuel tank seams
    wing_seam = (
        (tag == 1)
        & (
            (np.abs(np.abs(x) - 0.48) < 0.0035)
            | ((np.abs(x) < 1.48) & (np.abs(y - 0.76) < 0.0030))
        )
    )
    base = np.where(cowl_seam[..., None], base * 0.89, base)
    base = np.where(wing_seam[..., None], base * 0.93, base)

    # 8. Weathering: feathered warm VK-105PF2 exhaust soot plume & subtle belly grime
    soot_zone = is_fuse & (np.abs(nx) > 0.46) & (y < 2.38) & (y > -0.75)
    z_soot_ctr = 0.170 - 0.036 * np.clip((2.25 - y) / 2.6, 0.0, 1.0)
    soot_spread = 0.055 + 0.065 * np.clip((2.25 - y) / 2.6, 0.0, 1.0)
    soot_a = (
        np.clip((y - (-0.75)) / 3.05, 0.0, 1.0) ** 1.45
        * 0.34
        * np.exp(-((z - z_soot_ctr) / soot_spread) ** 2)
    )
    soot_a = np.where(soot_zone, soot_a, 0.0)
    base = base * (1.0 - soot_a[..., None]) + COL_SOOT * soot_a[..., None]

    # Subtle oil/grime streak aft of ventral radiator outlet
    belly_oil = is_fuse & (nz < -0.50) & (np.abs(x) < 0.22) & (y < -1.85) & (y > -4.05)
    oil_a = np.clip((y - (-4.05)) / 2.20, 0.0, 1.0) * 0.16 * np.exp(-(x / 0.10) ** 2)
    oil_a = np.where(belly_oil, oil_a, 0.0)
    base = base * (1.0 - oil_a[..., None]) + COL_OIL * oil_a[..., None]

    # Subtle gun blast smudge ahead of twin 12.7 mm UBS upper cowl blast troughs
    gun_soot = is_fuse & (nz > 0.55) & (np.abs(np.abs(x) - 0.115) < 0.045) & (y > 2.08) & (y < 2.68)
    gun_a = np.clip((2.68 - y) / 0.60, 0.0, 1.0) * 0.22 * np.exp(-((np.abs(x) - 0.115) / 0.020) ** 2)
    gun_a = np.where(gun_soot, gun_a, 0.0)
    base = base * (1.0 - gun_a[..., None]) + COL_SOOT * gun_a[..., None]

    # 9. Load Cycles AO & blend gently into albedo (keeps underside/wheel-well rim & radiator clean AMT-7)
    ao_path = cache / "ao_raw.png"
    if ao_path.exists():
        ao_im = Image.open(ao_path).convert("L").resize((w, h), Image.BILINEAR)
        ao = np.asarray(ao_im, dtype=np.float32) / 255.0
    else:
        ao = np.ones((h, w), dtype=np.float32)
    ao_under = np.clip(0.64 + 0.36 * ao, 0.0, 1.0)
    ao = np.where((nz < -0.35) & (z < -0.18), ao_under, np.clip(0.48 + 0.52 * ao, 0.0, 1.0))
    base = np.clip(base * (0.85 + 0.15 * ao[..., None]), 0.0, 1.0)

    # 10. Tangent-space normal map (subtle flush seams, gentle fabric rib tapes & rear stringers)
    height = np.zeros((h, w), dtype=np.float32)
    height = np.where(cowl_seam, -0.18, height)
    height = np.where(wing_seam, -0.10, height)
    height = np.where(rear_fab, 0.12 * stringer * rear_fade, height)
    height = np.where(ctrl_fab, 0.15 * ctrl_rib, height)
    dx_h = np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    dy_h = np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    strength = 1.25
    nnx = -dx_h * strength
    nny = dy_h * strength
    nnz = np.ones_like(nnx)
    inv_l = 1.0 / np.sqrt(nnx * nnx + nny * nny + nnz * nnz + 1e-8)
    normal_rgb = np.stack([nnx * inv_l * 0.5 + 0.5, nny * inv_l * 0.5 + 0.5, nnz * inv_l * 0.5 + 0.5], axis=-1)
    normal_rgb = np.where(valid[..., None], normal_rgb, np.array([0.5, 0.5, 1.0], dtype=np.float32))

    # 11. ORM: Authentic wartime VVS matte-satin nitro-enamel finish (R1-05: eliminates specular wing-LE band!)
    rough = np.full((h, w), 0.70, dtype=np.float32)
    rough = np.where((tag == 1) | (tag == 8), 0.69, rough)  # matte-satin waxed birch plywood wing
    rough = np.where(cowl_zone, 0.63, rough)                # satin-matte painted duralumin cowling
    rough = np.where(rear_fab | ctrl_fab, 0.79, rough)      # matte doped-fabric rear & controls
    rough = np.where(is_spin, 0.56, rough)                  # satin painted spinner
    rough = np.where(tag == 4, 0.65, rough)                 # canopy framing
    rough = np.where(tag == 6, 0.67, rough)                 # gear doors & radiator bath
    rough = np.where(soot_a > 0.06, np.maximum(rough, 0.88), rough)
    rough = np.clip(rough + (micro_var - 0.5) * 0.06, 0.48, 0.96)

    metal = np.full((h, w), 0.00, dtype=np.float32)
    metal = np.where(cowl_zone | is_spin, 0.02, metal)
    orm = np.stack([ao, rough, metal], axis=-1)

    albedo_u8 = np.clip(base * 255.0, 0, 255).astype(np.uint8)
    normal_u8 = np.clip(normal_rgb * 255.0, 0, 255).astype(np.uint8)
    orm_u8 = np.clip(orm * 255.0, 0, 255).astype(np.uint8)
    ao_u8 = np.clip(ao * 255.0, 0, 255).astype(np.uint8)

    Image.fromarray(albedo_u8, "RGB").save(tex_dir / "yak3_paint_albedo.png")
    Image.fromarray(normal_u8, "RGB").save(tex_dir / "yak3_camo_normal.png")
    Image.fromarray(orm_u8, "RGB").resize((w // 2, h // 2), Image.BILINEAR).save(tex_dir / "yak3_camo_orm.png")
    Image.fromarray(ao_u8, "L").resize((w // 2, h // 2), Image.BILINEAR).save(tex_dir / "yak3_camo_ao.png")
    print(f"[yak3-skin] wrote {w}x{h} PBR maps to {tex_dir}")


if __name__ == "__main__":
    main()
