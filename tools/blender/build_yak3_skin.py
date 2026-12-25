#!/usr/bin/env python3
"""Procedural 4K PBR surface & paint synthesizer for the Yakovlev Yak-3.

Consumes UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`) and
ambient occlusion (`ao_raw.png`) baked by `build_yak3.py` and writes:

    <texture_dir>/yak3_paint_albedo.png
    <texture_dir>/yak3_camo_normal.png
    <texture_dir>/yak3_camo_orm.png
    <texture_dir>/yak3_camo_ao.png

Identity: Late-1944 VVS Air Superiority Fighter Scheme (NKAP 1943-45 order):
AMT-11 Blue-Grey / AMT-12 Dark Grey disruptive upper camouflage over AMT-7 Light
Blue undersides, glossy-satin waxed aerodynamic birch-plywood wing & metal forward
cowling finish, doped-fabric rear fuselage & control surfaces, VVS crimson red
stars with white + outer red borders on underwings, rear fuselage, and fin,
plausible late-1944 VVS white tactical number "27" readable left-to-right on BOTH
sides, crimson/white-banded spinner, and warm VK-105PF2 exhaust soot streaking.
100% original Iron Skies artwork (Protected, ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# Authentic late-1944 VVS NKAP paint tones (slightly sun-weathered, realistic reflectance)
COL_AMT11 = np.array([108, 118, 126], dtype=np.float32) / 255.0       # AMT-11 Blue-Grey
COL_AMT12 = np.array([64, 70, 74], dtype=np.float32) / 255.0          # AMT-12 Dark Grey
COL_AMT7 = np.array([124, 168, 190], dtype=np.float32) / 255.0        # AMT-7 Light Blue underside
COL_STAR_RED = np.array([162, 36, 32], dtype=np.float32) / 255.0      # VVS Red Star crimson
COL_STAR_WHITE = np.array([224, 222, 214], dtype=np.float32) / 255.0  # Warm white trim/numerals
COL_OUTLINE = np.array([34, 38, 40], dtype=np.float32) / 255.0        # Thin numeral drop border
COL_SOOT = np.array([28, 24, 21], dtype=np.float32) / 255.0           # VK-105PF2 exhaust soot
COL_OIL = np.array([38, 34, 26], dtype=np.float32) / 255.0            # Subtle radiator/belly oil grime
COL_WALKWAY = np.array([46, 48, 50], dtype=np.float32) / 255.0        # Wing-root anti-slip step
COL_FRAME = np.array([56, 62, 66], dtype=np.float32) / 255.0          # AMT-12 canopy framing

# Bold angular VVS stencil numerals
GLYPHS: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {
    "2": [
        ((0.12, 0.16), (0.30, 0.04)),
        ((0.30, 0.04), (0.74, 0.04)),
        ((0.74, 0.04), (0.88, 0.18)),
        ((0.88, 0.18), (0.88, 0.36)),
        ((0.88, 0.36), (0.12, 0.94)),
        ((0.12, 0.94), (0.90, 0.94)),
    ],
    "7": [
        ((0.10, 0.04), (0.90, 0.04)),
        ((0.90, 0.04), (0.40, 0.96)),
    ],
}


def draw_text_mask(text: str, w: int = 320, h: int = 220, stroke: int = 24) -> np.ndarray:
    img = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(img)
    n = len(text)
    pad_x = 18
    pad_y = 14
    gw = (w - 2 * pad_x) / max(n, 1)
    for i, ch in enumerate(text):
        segs = GLYPHS.get(ch, [])
        x0 = pad_x + i * gw + gw * 0.08
        cw = gw * 0.84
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
    ang = np.arctan2(du, dv)  # 0 at top (+dv), periodic mod 2*pi/5
    sector = 2.0 * math.pi / 5.0
    a = np.abs(((ang + 0.5 * sector) % sector) - 0.5 * sector)
    # Regular pentagram outer-to-inner radius ratio = sin(18 deg) / sin(54 deg) = 0.381966
    r_in = radius * 0.381966
    # Line joining outer vertex (angle=0, r=radius) to inner valley (angle=pi/5, r=r_in)
    x0, y0 = 0.0, radius
    x1, y1 = r_in * math.sin(math.pi / 5.0), r_in * math.cos(math.pi / 5.0)
    px = r * np.sin(a)
    py = r * np.cos(a)
    # Point is inside when on origin side of segment (x0,y0)->(x1,y1)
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

    # 1. NKAP 1943-45 Yak-3 disruptive AMT-11 Blue-Grey / AMT-12 Dark Grey upper camouflage
    # Asymmetric sweeping VVS pattern across cowl, wings, fuselage, and tailplane
    camo_wave = (
        np.sin(y * 0.92 + x * 0.48 + 0.35)
        + 0.55 * np.cos(x * 0.85 - y * 0.62 + z * 0.45)
        + 0.25 * np.sin((x + y) * 1.40)
    )
    # Soft-edged airbrush blend between AMT-11 and AMT-12
    t_dark = np.clip((camo_wave - 0.05) * 6.5 + 0.5, 0.0, 1.0)
    upper = COL_AMT11 * (1.0 - t_dark[..., None]) + COL_AMT12 * t_dark[..., None]

    # Sprayed demarcation line between upper camo and AMT-7 Light Blue underside
    # Fuselage side demarcation runs cleanly along the lower flank
    fuse_demarc_z = -0.14 + 0.06 * np.clip((-y) / 4.5, 0.0, 1.0) + 0.03 * np.sin(y * 1.8)
    is_fuse = tag == 0
    is_wing_or_tail = (tag == 1) | (tag == 2) | (tag == 5) | (tag == 8)
    t_under_fuse = np.clip((fuse_demarc_z - z) * 14.0 + 0.5, 0.0, 1.0)
    t_under_wing = np.clip((-0.14 - nz) * 8.0 + 0.5, 0.0, 1.0)
    t_under = np.where(is_fuse, np.maximum(t_under_fuse, np.clip((-0.45 - nz) * 6.0, 0.0, 1.0)), t_under_wing)
    # Fin and rudder wear the upper camouflage; below the fuselage line the rudder (which runs down to the
    # keel) takes the underside blue like the skin in front of it. Elevator roots start at |x| = 0.15.
    is_rudder = (tag == 2) & (np.abs(x) < 0.12) & (y < -4.0)
    t_under = np.where((tag == 7) | is_rudder, np.where(z < 0.05, t_under_fuse, 0.0), t_under)
    base = upper * (1.0 - t_under[..., None]) + COL_AMT7 * t_under[..., None]

    # Landing gear doors, ventral radiator bath & exit flap (tag == 6): clean AMT-7 underside blue
    base = np.where((tag == 6)[..., None], COL_AMT7, base)

    # Flush wing-root oil cooler intake lips (y > 1.35, 0.36 < |x| < 0.72): AMT-7 lower / AMT-11-12 top
    oil_lip_bot = (tag == 1) & (np.abs(x) > 0.36) & (np.abs(x) < 0.72) & (y > 1.35) & (nz < -0.05)
    base = np.where(oil_lip_bot[..., None], COL_AMT7, base)

    # 2. Subtle surface-material micro-modulation
    # Fine paint-sheen tonal variation across airframe so panels never look flat plastic
    micro_var = (
        0.5
        + 0.30 * np.sin(x * 7.3 + y * 5.1) * np.cos(y * 3.7 - z * 6.2)
        + 0.20 * np.sin(x * 17.0 - y * 13.0)
    )
    base = base * (0.975 + 0.045 * micro_var[..., None])

    # Doped-fabric rear fuselage stringer modulation (authentic Yak-3 aft of cockpit, y < -1.75)
    rear_fab = is_fuse & (y < -1.70)
    theta_f = np.arctan2(z - 0.10, np.abs(x) + 1e-4)
    stringer = 0.5 + 0.5 * np.cos(theta_f * 16.0)
    rear_fade = np.clip((-1.70 - y) / 0.45, 0.0, 1.0)
    base = np.where(
        (rear_fab & (rear_fade > 0.05))[..., None],
        base * (0.985 + 0.025 * stringer[..., None] * rear_fade[..., None]),
        base,
    )

    # Fabric-covered control surfaces (tag == 2: ailerons, elevators, rudder) subtle rib tapes
    ctrl_fab = tag == 2
    ctrl_rib = np.where(
        is_rudder,
        0.5 + 0.5 * np.cos(z * math.tau / 0.145),
        0.5 + 0.5 * np.cos(x * math.tau / 0.150),
    )
    base = np.where(ctrl_fab[..., None], base * (0.975 + 0.040 * ctrl_rib[..., None]), base)

    # Wing-root port anti-slip walkway strip (near cockpit boarding area)
    walkway = (tag == 1) & (nz > 0.65) & (x < -0.42) & (x > -0.92) & (y > -0.91) & (y < -0.01)
    base = np.where(walkway[..., None], COL_WALKWAY, base)

    # 3. Spinner (tag == 3): classic late-1944 VVS red spinner tip + crisp white band + AMT-12 base
    is_spin = tag == 3
    spin_col = np.where(
        (y > 3.07)[..., None],
        COL_STAR_RED,
        np.where((y > 2.97)[..., None], COL_STAR_WHITE, COL_AMT12),
    )
    base = np.where(is_spin[..., None], spin_col, base)

    # 4. Canopy framing (tag == 4): AMT-12 dark grey matte framing
    base = np.where((tag == 4)[..., None], COL_FRAME, base)

    # 5. VVS Red Stars (1943-45 NKAP standard: red + white border + outer red outline)
    # 5a. Underwing stars (centered at |x| = 2.48 m, y = +0.30 m, apex pointing forward +Y)
    on_wing_bot = ((tag == 1) | (tag == 8)) & (nz < -0.45) & (np.abs(x) > 1.70) & (np.abs(x) < 3.40)
    base = paint_vvs_star(base, on_wing_bot, np.abs(x) - 2.48, y - 0.30, outer_r=0.47)

    # 5b. Rear fuselage side stars (port & starboard, centered at y = -2.92 m, z = +0.15 m, apex +Z)
    on_fside = is_fuse & (np.abs(nx) > 0.52)
    base = paint_vvs_star(base, on_fside, y - (-2.92), z - 0.15, outer_r=0.29)

    # 5c. Vertical tail / rudder stars (centred on the tail silhouette at y=-4.50, z=0.90, r=0.235)
    on_tail_v = ((tag == 7) | is_rudder) & (np.abs(nx) > 0.45) & (z > 0.48) & (z < 1.35)
    base = paint_vvs_star(base, on_tail_v, y - (-4.50), z - 0.90, outer_r=0.235)

    # 6. White Tactical Number "27" with thin dark outline, reading left-to-right on BOTH sides!
    m_num_fill = draw_text_mask("27", 320, 220, stroke=24)
    m_num_out = draw_text_mask("27", 320, 220, stroke=34)

    # Centered on mid-rear fuselage flank (y in [-2.36, -1.78], z in [-0.07, +0.35])
    v_num = (0.35 - z) / 0.42
    # Port side (-X): nose (+Y) is left (u=0), tail (-Y) is right (u=1)
    port_m = on_fside & (nx < -0.52)
    u_port = (-1.78 - y) / 0.58
    p_out = port_m & (sample_mask(m_num_out, u_port, v_num) > 0.35)
    p_fill = port_m & (sample_mask(m_num_fill, u_port, v_num) > 0.40)
    base = np.where(p_out[..., None], COL_OUTLINE, base)
    base = np.where(p_fill[..., None], COL_STAR_WHITE, base)

    # Starboard side (+X): tail (-Y) is left (u=0), nose (+Y) is right (u=1)
    stbd_m = on_fside & (nx > 0.52)
    u_stbd = (y - (-2.36)) / 0.58
    s_out = stbd_m & (sample_mask(m_num_out, u_stbd, v_num) > 0.35)
    s_fill = stbd_m & (sample_mask(m_num_fill, u_stbd, v_num) > 0.40)
    base = np.where(s_out[..., None], COL_OUTLINE, base)
    base = np.where(s_fill[..., None], COL_STAR_WHITE, base)

    # 7. Authentic panel seams: crisp metal cowling panels forward of the windscreen (y > +0.60),
    #    minimal aerodynamic plywood wing-root / inspection seams (Yak-3 wings were smooth waxed plywood!)
    cowl_zone = is_fuse & (y > 0.60) & (y < 2.80)
    cowl_y_seam = np.zeros_like(cowl_zone)
    for ys in (0.72, 1.35, 1.98, 2.52):
        cowl_y_seam |= np.abs(y - ys) < 0.0065
    cowl_z_seam = (np.abs(z - 0.17) < 0.006) | (np.abs(z - (-0.18)) < 0.006)
    cowl_seam = cowl_zone & (cowl_y_seam | cowl_z_seam)

    wing_seam = (
        (tag == 1)
        & (
            (np.abs(np.abs(x) - 0.48) < 0.007)
            | (np.abs(np.abs(x) - 1.48) < 0.006)
            | (np.abs(np.abs(x) - 2.96) < 0.006)
            | ((np.abs(x) < 1.55) & (np.abs(y - 0.76) < 0.006))
        )
    )
    all_seam = cowl_seam | wing_seam
    base = np.where(all_seam[..., None], base * 0.76, base)

    # 8. Weathering: subtle VK-105PF2 exhaust soot & radiator/gun smudges
    # Exhaust stacks sit along y in [1.35, 2.38], z ~ +0.168 on both cowling sides
    soot_zone = is_fuse & (np.abs(nx) > 0.48) & (y < 2.35) & (y > -0.65)
    # Slight downward trail slope from exhaust line toward wing root
    z_soot_ctr = 0.165 - 0.032 * np.clip((2.20 - y) / 2.4, 0.0, 1.0)
    soot_a = (
        np.clip((y - (-0.65)) / 2.85, 0.0, 1.0) ** 1.35
        * 0.36
        * np.exp(-((z - z_soot_ctr) / 0.095) ** 2)
    )
    soot_a = np.where(soot_zone, soot_a, 0.0)
    base = base * (1.0 - soot_a[..., None]) + COL_SOOT * soot_a[..., None]

    # Subtle oil/grime streak aft of ventral radiator exit flap on lower belly
    belly_oil = is_fuse & (nz < -0.50) & (np.abs(x) < 0.24) & (y < -1.90) & (y > -4.10)
    oil_a = (
        np.clip((y - (-4.10)) / 2.20, 0.0, 1.0)
        * 0.18
        * np.exp(-(x / 0.11) ** 2)
    )
    oil_a = np.where(belly_oil, oil_a, 0.0)
    base = base * (1.0 - oil_a[..., None]) + COL_OIL * oil_a[..., None]

    # Subtle gun soot ahead of twin 12.7 mm UBS upper cowl blast troughs (x = +-0.115, y = 1.8..2.6)
    gun_soot = is_fuse & (nz > 0.55) & (np.abs(np.abs(x) - 0.115) < 0.055) & (y > 1.75) & (y < 2.65)
    gun_a = (
        np.clip((2.65 - y) / 0.90, 0.0, 1.0)
        * 0.24
        * np.exp(-((np.abs(x) - 0.115) / 0.025) ** 2)
    )
    gun_a = np.where(gun_soot, gun_a, 0.0)
    base = base * (1.0 - gun_a[..., None]) + COL_SOOT * gun_a[..., None]

    # 9. Load Cycles AO & blend subtle ambient occlusion into albedo
    ao_path = cache / "ao_raw.png"
    if ao_path.exists():
        ao_im = Image.open(ao_path).convert("L").resize((w, h), Image.BILINEAR)
        ao = np.asarray(ao_im, dtype=np.float32) / 255.0
    else:
        ao = np.ones((h, w), dtype=np.float32)
    ao = np.clip(0.38 + 0.62 * ao, 0.0, 1.0)
    base = np.clip(base * (0.80 + 0.20 * ao[..., None]), 0.0, 1.0)

    # 10. Tangent-space normal map (cowl panel grooves, fabric rib tapes, rear stringers)
    height = np.zeros((h, w), dtype=np.float32)
    height = np.where(all_seam, -0.38, height)
    height = np.where(rear_fab, 0.16 * stringer * rear_fade, height)
    height = np.where(ctrl_fab, 0.20 * ctrl_rib, height)
    dx_h = np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    dy_h = np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    strength = 1.45
    nnx = -dx_h * strength
    nny = dy_h * strength
    nnz = np.ones_like(nnx)
    inv_l = 1.0 / np.sqrt(nnx * nnx + nny * nny + nnz * nnz + 1e-8)
    normal_rgb = np.stack([nnx * inv_l * 0.5 + 0.5, nny * inv_l * 0.5 + 0.5, nnz * inv_l * 0.5 + 0.5], axis=-1)
    normal_rgb = np.where(valid[..., None], normal_rgb, np.array([0.5, 0.5, 1.0], dtype=np.float32))

    # 11. ORM: Glossy-satin aerodynamic Yak-3 finish!
    # Waxed plywood wing & forward cowl ~0.38-0.44; doped fabric rear/controls ~0.60; soot ~0.84; walkway ~0.88
    rough = np.full((h, w), 0.42, dtype=np.float32)
    rough = np.where(tag == 1, 0.37, rough)               # polished waxed plywood wing
    rough = np.where(cowl_zone, 0.41, rough)              # satin painted aluminum engine cowl
    rough = np.where(rear_fab | ctrl_fab, 0.60, rough)    # doped fabric rear fuselage & controls
    rough = np.where(is_spin, 0.34, rough)                # glossy painted spinner
    rough = np.where(tag == 4, 0.44, rough)               # canopy frame
    rough = np.where(walkway, 0.88, rough)
    rough = np.where(soot_a > 0.08, np.maximum(rough, 0.80), rough)
    rough = np.clip(rough + (micro_var - 0.5) * 0.05, 0.25, 0.95)

    metal = np.full((h, w), 0.04, dtype=np.float32)
    metal = np.where(cowl_zone | is_spin | (tag == 8), 0.09, metal)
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
