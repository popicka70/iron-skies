#!/usr/bin/env python3
"""Procedural 4K PBR paint synthesizer for the Ilyushin Il-2M3 Shturmovik.

1944 VVS 3-tone NKAP ground-attack camouflage (AMT-4 Camouflage Green /
AMT-1 Light Brown / AMT-12 Dark Grey upper over AMT-7 Light Blue undersides),
authentic 1943-45 Soviet Red Stars with white and outer red pinstripe borders
on wings (upper & lower), rear fuselage, and vertical fin, plausible 1944
Guards Assault Aviation Regiment white tactical number "24" readable
left-to-right on BOTH fuselage sides, armoured-tub steel bolt/plate seams
forward vs birch-plywood monocoque aft, wing panel/rivet lines, AM-38F
exhaust soot trails, cordite smears, and tangent-space normal + ORM maps.

100% original Iron Skies artwork (Protected, ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# 1944 VVS NKAP 3-tone attack camouflage (calibrated sRGB -> linear float32)
COL_AMT4_GREEN = np.array([66, 84, 52], dtype=np.float32) / 255.0
COL_AMT1_BROWN = np.array([128, 106, 76], dtype=np.float32) / 255.0
COL_AMT12_GREY = np.array([62, 66, 68], dtype=np.float32) / 255.0
COL_AMT7_BLUE = np.array([132, 166, 184], dtype=np.float32) / 255.0

COL_VVS_RED = np.array([178, 36, 34], dtype=np.float32) / 255.0
COL_VVS_WHITE = np.array([224, 222, 214], dtype=np.float32) / 255.0
COL_OUTLINE_DARK = np.array([32, 34, 32], dtype=np.float32) / 255.0
COL_EXHAUST_SOOT = np.array([24, 22, 20], dtype=np.float32) / 255.0
COL_BARE_ALUM = np.array([172, 178, 182], dtype=np.float32) / 255.0
COL_WALKWAY = np.array([44, 46, 44], dtype=np.float32) / 255.0
COL_RAD_CAVITY = np.array([22, 24, 24], dtype=np.float32) / 255.0

# Soviet VVS bold stencil/block numerals for tactical number "24"
DIGIT_STROKES: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {
    "2": [
        ((0.14, 0.20), (0.28, 0.06)),
        ((0.28, 0.06), (0.72, 0.06)),
        ((0.72, 0.06), (0.86, 0.20)),
        ((0.86, 0.20), (0.86, 0.36)),
        ((0.86, 0.36), (0.14, 0.92)),
        ((0.14, 0.92), (0.88, 0.92)),
    ],
    "4": [
        ((0.70, 0.94), (0.70, 0.06)),
        ((0.70, 0.06), (0.12, 0.64)),
        ((0.12, 0.64), (0.90, 0.64)),
    ],
}


def smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / (edge1 - edge0 + 1e-8), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def star_sdf(dx: np.ndarray, dy: np.ndarray, r_outer: float) -> np.ndarray:
    """Signed normalized distance to a 5-point upright Soviet star (+dy points to top tip).

    Returns <= 1.0 inside the star boundary (scaled smoothly by r_outer).
    """
    r = np.hypot(dx, dy)
    # Angle measured clockwise/counterclockwise from +dy tip (theta = 0 at +dy)
    theta = np.arctan2(dx, dy)
    sector = math.tau / 5.0
    # Fold into half-sector [0, pi/5]
    a = np.abs(((theta + 0.5 * sector) % sector) - 0.5 * sector)
    # Regular pentagram outer-to-inner radius ratio: cos(2*pi/5)/cos(pi/5) = 0.381966
    r_inner = 0.381966 * r_outer
    # Line segment from tip (0, r_outer) to inner vertex (r_inner*sin(pi/5), r_inner*cos(pi/5))
    half_sec = math.pi / 5.0
    x1, y1 = 0.0, r_outer
    x2, y2 = r_inner * math.sin(half_sec), r_inner * math.cos(half_sec)
    # Outward unit normal to the star edge
    ex, ey = x2 - x1, y2 - y1
    elen = math.hypot(ex, ey)
    nx_e, ny_e = ey / elen, -ex / elen
    if nx_e * x1 + ny_e * y1 < 0.0:
        nx_e, ny_e = -nx_e, -ny_e
    px = r * np.sin(a)
    py = r * np.cos(a)
    # Distance along normal from origin to edge is d0 = nx_e*x1 + ny_e*y1
    d0 = nx_e * x1 + ny_e * y1
    return (px * nx_e + py * ny_e) / max(d0, 1e-6)


def paint_vvs_star(
    base: np.ndarray,
    surface_mask: np.ndarray,
    dx: np.ndarray,
    dy: np.ndarray,
    r_outer: float,
) -> np.ndarray:
    """Paint an authentic 1943-45 VVS red star with white border and thin red outer trim."""
    sd = star_sdf(dx, dy, r_outer)
    # Outer thin red trim: 1.00 .. 1.055; white border: 0.87 .. 1.00; inner red star: <= 0.87
    m_outer_red = surface_mask & (sd <= 1.055) & (sd > 0.995)
    m_white = surface_mask & (sd <= 0.995) & (sd > 0.855)
    m_inner_red = surface_mask & (sd <= 0.855)
    out = np.where(m_outer_red[..., None], COL_VVS_RED, base)
    out = np.where(m_white[..., None], COL_VVS_WHITE, out)
    out = np.where(m_inner_red[..., None], COL_VVS_RED, out)
    return out


def render_code_masks(text: str, w: int = 512, h: int = 320, stroke: int = 38) -> tuple[np.ndarray, np.ndarray]:
    """Render bold Soviet tactical number fill and slightly thicker dark outline mask."""
    img_out = Image.new("L", (w, h), 0)
    img_fill = Image.new("L", (w, h), 0)
    dr_out = ImageDraw.Draw(img_out)
    dr_fill = ImageDraw.Draw(img_fill)
    pad_x = 24
    pad_y = 26
    gw = (w - 2 * pad_x) / max(len(text), 1)
    gh = h - 2 * pad_y
    for i, ch in enumerate(text):
        x0 = pad_x + i * gw + gw * 0.06
        cw = gw * 0.86
        for (ax, ay), (bx, by) in DIGIT_STROKES.get(ch, []):
            p0 = (x0 + ax * cw, pad_y + ay * gh)
            p1 = (x0 + bx * cw, pad_y + by * gh)
            dr_out.line([p0, p1], fill=255, width=stroke + 14)
            dr_fill.line([p0, p1], fill=255, width=stroke)
            # Round joins cleanly
            r_o = (stroke + 14) * 0.5
            r_f = stroke * 0.5
            for px, py in (p0, p1):
                dr_out.ellipse([px - r_o, py - r_o, px + r_o, py + r_o], fill=255)
                dr_fill.ellipse([px - r_f, py - r_f, px + r_f, py + r_f], fill=255)
    return (
        np.asarray(img_fill, dtype=np.float32) / 255.0,
        np.asarray(img_out, dtype=np.float32) / 255.0,
    )


def sample_mask(mask: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    h, w = mask.shape
    ix = np.clip((u * (w - 1)).astype(np.int32), 0, w - 1)
    iy = np.clip((v * (h - 1)).astype(np.int32), 0, h - 1)
    inside = (u >= 0.0) & (u <= 1.0) & (v >= 0.0) & (v <= 1.0)
    return np.where(inside, mask[iy, ix], 0.0)


def fbm_value(x: np.ndarray, y: np.ndarray, z: np.ndarray) -> np.ndarray:
    """Fast smooth multi-frequency trigonometric noise for organic camo and paint mottling."""
    n1 = np.sin(x * 1.15 + y * 0.85 + 0.4) * np.cos(y * 0.92 - z * 1.35 + 1.1)
    n2 = np.sin(x * 2.40 - y * 1.95 + z * 1.70) * 0.5
    n3 = np.cos(x * 4.70 + y * 3.80 - z * 3.10) * 0.25
    return (n1 + n2 + n3) / 1.75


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
    ax = np.abs(x)

    # Part tags set by build_il2m3.py:
    # 0 = Fuselage (armoured steel forward y > -2.35, birch plywood monocoque aft y <= -2.35)
    # 1 = Main wings + ailerons + flaps (aluminum sheet metal, fabric-covered ailerons)
    # 2 = Horizontal tailplane + elevators
    # 3 = Vertical fin + rudder
    # 4 = Underwing landing gear nacelles + ventral armoured radiator bath + wing-root intake fairings
    is_fuse = (tag == 0)
    is_wing = (tag == 1)
    is_htail = (tag == 2)
    is_vtail = (tag == 3)
    is_nac = (tag == 4)

    # 1. Authentic 1944 VVS 3-tone attack camouflage (AMT-4 Green / AMT-1 Brown / AMT-12 Dark Grey)
    # Asymmetric diagonal sweeping bands across wings and fuselage matching NKAP 1943-44 standard template
    warp = 0.42 * fbm_value(x * 0.55, y * 0.55, z * 0.70)
    # Fin and rudder: the patch border climbs aft, so it does not fall on the hinge line.
    yc = y + np.where(is_vtail, 1.15 * smoothstep(0.30, 1.25, z), 0.0)
    band_a = np.sin(0.46 * x + 0.62 * yc + 0.35 * z + warp * 2.4 + 0.30)
    band_b = np.cos(-0.38 * x + 0.54 * yc - 0.48 * z + warp * 2.1 - 0.75)

    # Soft airbrush spray blends (~4-6 cm feathered edge)
    w_brown = smoothstep(0.22, 0.36, band_a)
    w_grey = smoothstep(0.28, 0.42, band_b) * (1.0 - 0.65 * w_brown)
    w_green = np.clip(1.0 - w_brown - w_grey, 0.0, 1.0)
    w_sum = w_green + w_brown + w_grey + 1e-6
    upper = (
        COL_AMT4_GREEN * (w_green / w_sum)[..., None]
        + COL_AMT1_BROWN * (w_brown / w_sum)[..., None]
        + COL_AMT12_GREY * (w_grey / w_sum)[..., None]
    )

    # Subtle weathered tonal variation across painted panels (sun fading + field wear)
    mottle = fbm_value(x * 1.8, y * 1.8, z * 2.1)
    upper = np.clip(upper * (1.0 + 0.055 * mottle[..., None]), 0.0, 1.0)

    # Underside AMT-7 Light Blue demarcation:
    # - Fuselage: wavy demarcation along lower flank (z ≈ -0.34 at nose, rising gently to -0.18 at tail)
    # - Wings & H-tail: underside nz < 0.04 -> AMT-7, with subtle leading-edge wrap
    # - Underwing gear nacelles & ventral radiator bath: mostly AMT-7 light blue (upper wing-join fairing camo)
    # - Vertical fin & rudder: 100% upper camo
    demarc_z = -0.32 + 0.018 * np.clip(-y, 0.0, 7.5) + 0.035 * np.sin(y * 1.45 + 0.4)
    fuse_upper_w = smoothstep(demarc_z - 0.04, demarc_z + 0.04, z)
    # Nose underside chin below z = -0.38 is AMT-7; fuselage bottom normal nz < -0.55 is AMT-7
    fuse_upper_w = fuse_upper_w * smoothstep(-0.52, -0.30, nz)
    wing_upper_w = smoothstep(-0.06, 0.08, nz)
    htail_upper_w = smoothstep(-0.08, 0.08, nz)
    # Nacelle upper saddle near wing root takes camo; lower streamlined fairing & ventral radiator are AMT-7
    nac_upper_w = smoothstep(-0.18, -0.08, z) * smoothstep(-0.05, 0.25, nz)
    # The pod noses are filleted into the leading edge: the camouflage runs over their top.
    nac_upper_w = np.maximum(nac_upper_w, smoothstep(0.90, 0.98, y) * smoothstep(1.35, 1.45, ax)
                             * smoothstep(-0.34, -0.25, z) * smoothstep(-0.10, 0.25, nz))

    upper_w = np.where(
        is_vtail, 1.0,
        np.where(
            is_fuse, fuse_upper_w,
            np.where(
                is_wing, wing_upper_w,
                np.where(is_htail, htail_upper_w, nac_upper_w),
            ),
        ),
    ).astype(np.float32)

    lower = np.clip(COL_AMT7_BLUE * (1.0 + 0.035 * mottle[..., None]), 0.0, 1.0)
    base = upper * upper_w[..., None] + lower * (1.0 - upper_w[..., None])

    # 2. Structural panel seams, armoured-tub bolt lines, rivets, and fabric control-surface ribs
    # Armoured steel bronekorpus extends from nose (y = +3.0) back to rear gunner bay end (y = -2.35)
    is_armour_tub = is_fuse & (y > -2.35)
    is_wood_tail = is_fuse & (y <= -2.35)

    # Fuselage armoured-tub steel panel lines & bolted access hatches
    armour_y_seams = np.exp(-((np.sin((y + 0.12) * math.pi / 0.58) / 0.018) ** 2))
    armour_z_seams = np.exp(-((np.sin((z - 0.05) * math.pi / 0.42) / 0.020) ** 2))
    # Prominent armoured-tub to wooden-tail bolted ring seam at y = -2.35
    tub_joint = np.exp(-(((y - (-2.35)) / 0.016) ** 2))
    # Engine cowling top/side access latches at y = 0.85, 1.65, 2.45
    cowl_seams = (
        np.exp(-(((y - 0.85) / 0.012) ** 2))
        + np.exp(-(((y - 1.65) / 0.012) ** 2))
        + np.exp(-(((y - 2.45) / 0.012) ** 2))
    )
    fuse_armour_seam = np.where(
        is_armour_tub,
        np.clip(np.maximum.reduce([armour_y_seams * 0.75, armour_z_seams * 0.65, tub_joint * 1.1, cowl_seams * 0.95]), 0.0, 1.0),
        0.0,
    ).astype(np.float32)

    # Birch-plywood aft fuselage: subtle widely-spaced scarf/formers, no heavy steel panel grid
    wood_seam = np.where(
        is_wood_tail,
        np.exp(-((np.sin(y * math.pi / 1.15) / 0.014) ** 2)) * 0.35 + tub_joint * 0.95,
        0.0,
    ).astype(np.float32)

    # Metal wing ribs, spar seams, center-section-to-outer-panel joint at |x| = 3.96, gun-bay hatches
    wing_rib = np.exp(-((np.sin(ax * math.pi / 0.68) / 0.018) ** 2))
    wing_spar = np.exp(-((np.sin((y + 0.30) * math.pi / 0.72) / 0.018) ** 2))
    wing_joint = np.exp(-(((ax - 3.96) / 0.016) ** 2))
    # Gun-bay service hatch rectangles over VYa-23 (|x|=2.69) and ShKAS (|x|=2.38)
    gun_hatch_x = np.exp(-(((ax - 2.15) / 0.012) ** 2)) + np.exp(-(((ax - 2.95) / 0.012) ** 2))
    gun_hatch_y = np.exp(-(((y - 0.65) / 0.012) ** 2)) + np.exp(-(((y - (-0.45)) / 0.012) ** 2))
    gun_hatch = (
        np.where((y > -0.46) & (y < 0.66), gun_hatch_x, 0.0)
        + np.where((ax > 2.14) & (ax < 2.96), gun_hatch_y, 0.0)
    )
    wing_seam = np.where(
        is_wing,
        np.clip(np.maximum.reduce([wing_rib * 0.60, wing_spar * 0.65, wing_joint * 1.0, gun_hatch * 0.85]), 0.0, 1.0),
        0.0,
    ).astype(np.float32)

    # Nacelle & ventral radiator seams
    nac_seam = np.where(
        is_nac,
        np.maximum(
            np.exp(-((np.sin(y * math.pi / 0.55) / 0.020) ** 2)) * 0.70,
            np.exp(-((np.sin(z * math.pi / 0.28) / 0.024) ** 2)) * 0.55,
        ),
        0.0,
    ).astype(np.float32)

    # Tailplane & fin seams + fabric rib scallops on control surfaces
    tail_seam = np.where(
        is_htail | is_vtail,
        np.exp(-((np.sin(y * math.pi / 0.55) / 0.020) ** 2)) * 0.55,
        0.0,
    ).astype(np.float32)

    # Subtle fabric rib tapes on ailerons (|x|>3.96, y < -1.1), elevators (y < -6.85), rudder (y < -6.85)
    is_fabric_ctrl = (
        (is_wing & (ax > 3.96) & (y < -1.10))
        | (is_htail & (y < -6.82))
        | (is_vtail & (y < -6.82))
    )
    rib_wave = np.where(
        is_vtail,
        np.exp(-((np.sin(z * math.pi / 0.16) / 0.18) ** 2)),
        np.exp(-((np.sin(ax * math.pi / 0.22) / 0.18) ** 2)),
    )
    fabric_rib = np.where(is_fabric_ctrl, rib_wave, 0.0).astype(np.float32)

    # Flush rivets flanking metal panel lines (armoured tub & wings)
    rivet_grid_w = (
        np.exp(-((np.sin(ax * math.pi / 0.065) / 0.16) ** 2))
        * np.exp(-((np.sin((y + 0.30) * math.pi / 0.72) / 0.055) ** 2))
    )
    rivet_grid_f = (
        np.exp(-((np.sin(y * math.pi / 0.070) / 0.16) ** 2))
        * np.exp(-((np.sin((z - 0.05) * math.pi / 0.42) / 0.060) ** 2))
    )
    rivets = np.where(is_wing, rivet_grid_w * 0.45, np.where(is_armour_tub, rivet_grid_f * 0.55, 0.0)).astype(np.float32)

    seam_all = np.clip(fuse_armour_seam + wood_seam + wing_seam + nac_seam + tail_seam, 0.0, 1.0)

    # Darken recessed panel lines & rivets subtly in albedo
    base = base * (1.0 - 0.22 * seam_all[..., None] - 0.07 * rivets[..., None])
    base = base * (0.985 + 0.030 * fabric_rib[..., None])

    # Wing-root anti-slip boarding walkway pads (port & starboard inner wing root beside cockpit)
    walkway = is_wing & (nz > 0.55) & (ax > 0.50) & (ax < 1.25) & (y > -2.05) & (y < -0.55)
    base = np.where(walkway[..., None], base * 0.42 + COL_WALKWAY * 0.58, base)

    # Dark recessed openings on ventral radiator mouth & inboard wing-root intake mouths
    rad_mouth = is_nac & (ax < 0.40) & (y > 0.84) & (y < 1.06) & (z < -0.54) & (ny > 0.45)
    intake_mouth = (is_nac | is_wing) & (ax > 0.70) & (ax < 0.90) & (y > 1.54) & (z < -0.24) & (ny > 0.50)
    base = np.where((rad_mouth | intake_mouth)[..., None], COL_RAD_CAVITY, base)

    # 3. Historical 1944 VVS Red Stars (with white border + thin outer red pinstripe)
    # 3a. Upper outer wings (port & starboard, forward of aileron hinge, pointing +Y nose)
    on_wing_top = is_wing & (nz > 0.45) & (ax > 3.80) & (ax < 6.40)
    base = paint_vvs_star(base, on_wing_top, ax - 5.15, y - (-0.52), r_outer=0.58)

    # 3b. Lower outer wings (port & starboard, pointing +Y nose)
    on_wing_bot = is_wing & (nz < -0.45) & (ax > 3.80) & (ax < 6.40)
    base = paint_vvs_star(base, on_wing_bot, ax - 5.15, y - (-0.52), r_outer=0.62)

    # 3c. Rear fuselage flanks (port & starboard, pointing +Z up, clear of tactical number)
    on_fuse_side = is_fuse & (np.abs(nx) > 0.48) & (y > -5.40) & (y < -3.65) & (z > -0.60) & (z < 0.65)
    base = paint_vvs_star(base, on_fuse_side, y - (-4.55), z - 0.02, r_outer=0.44)

    # 3d. Vertical fin / rudder sides (port & starboard, pointing +Z up)
    on_fin_side = is_vtail & (np.abs(nx) > 0.45) & (y > -7.55) & (y < -6.10) & (z > 0.65) & (z < 1.90)
    base = paint_vvs_star(base, on_fin_side, y - (-6.85), z - 1.24, r_outer=0.40)

    # 4. 1944 Guards Assault Aviation Regiment white tactical number "24" (readable L->R on BOTH sides!)
    code_fill, code_out = render_code_masks("24", w=512, h=320, stroke=40)
    # Placement on rear fuselage between rear gunner bay (-2.45) and fuselage star (-4.05)
    y_aft_code, y_fwd_code = -3.80, -2.72
    z_bot_code, z_top_code = -0.32, 0.28
    # Port side (-X, looking from port toward +X): nose (+Y) is on LEFT, tail (-Y) is on RIGHT -> u increases with -y
    # Starboard side (+X, looking from stbd toward -X): tail (-Y) is on LEFT, nose (+Y) is on RIGHT -> u increases with +y
    u_port = (y_fwd_code - y) / (y_fwd_code - y_aft_code)
    u_stbd = (y - y_aft_code) / (y_fwd_code - y_aft_code)
    v_code = (z_top_code - z) / (z_top_code - z_bot_code)

    m_port = is_fuse & (nx < -0.48) & (x < -0.10)
    m_stbd = is_fuse & (nx > 0.48) & (x > 0.10)
    u_code = np.where(m_port, u_port, u_stbd)
    on_code_side = m_port | m_stbd

    c_out_w = np.where(on_code_side, sample_mask(code_out, u_code, v_code), 0.0)
    c_fill_w = np.where(on_code_side, sample_mask(code_fill, u_code, v_code), 0.0)
    base = base * (1.0 - 0.85 * c_out_w[..., None]) + COL_OUTLINE_DARK * (0.85 * c_out_w[..., None])
    base = base * (1.0 - 0.94 * c_fill_w[..., None]) + COL_VVS_WHITE * (0.94 * c_fill_w[..., None])

    # 5. Combat weathering: AM-38F exhaust soot trails, gun cordite streaks, armour-edge wear
    # AM-38F 6-stack exhausts sit at |x| ≈ 0.42..0.55, y ∈ [1.28, 2.40], z ≈ +0.12
    ex_dy = np.clip((2.40 - y) / 3.10, 0.0, 1.0)
    ex_z_center = 0.12 - 0.06 * ex_dy
    ex_z_spread = 0.10 + 0.14 * ex_dy
    ex_z_prof = np.exp(-(((z - ex_z_center) / ex_z_spread) ** 2))
    ex_y_prof = smoothstep(2.48, 2.20, y) * smoothstep(-0.75, 1.35, y)
    ex_soot = np.where(is_fuse & (np.abs(nx) > 0.35), ex_z_prof * ex_y_prof * 0.62, 0.0)
    base = base * (1.0 - ex_soot[..., None]) + COL_EXHAUST_SOOT * ex_soot[..., None]

    # Gun muzzle cordite streaks aft of VYa-23 (|x|=2.69) and ShKAS (|x|=2.38)
    vya_soot = (
        np.exp(-(((ax - 2.69) / 0.14) ** 2))
        * smoothstep(1.25, 0.95, y) * smoothstep(-0.20, 0.95, y)
    )
    shkas_soot = (
        np.exp(-(((ax - 2.38) / 0.10) ** 2))
        * smoothstep(1.20, 0.95, y) * smoothstep(0.05, 0.95, y)
    )
    cordite = np.where(is_wing, np.clip(vya_soot * 0.38 + shkas_soot * 0.24, 0.0, 0.45), 0.0)
    base = base * (1.0 - cordite[..., None]) + COL_EXHAUST_SOOT * cordite[..., None]

    # Subtle belly oil/grime streak behind ventral radiator bath
    belly_grime = np.where(
        (is_fuse | is_nac) & (nz < -0.35) & (ax < 0.42) & (y < -1.10) & (y > -5.50),
        np.exp(-((ax / 0.28) ** 2)) * smoothstep(-5.50, -1.25, y) * 0.24,
        0.0,
    )
    base = base * (1.0 - belly_grime[..., None]) + COL_EXHAUST_SOOT * belly_grime[..., None]

    # Subtle bare-metal paint chipping along wing-root walkways, wing leading edges, and armoured engine panels
    chip_noise = np.clip((fbm_value(x * 7.5, y * 7.5, z * 7.5) - 0.42) / 0.35, 0.0, 1.0)
    walkway_chip = np.where(walkway, chip_noise * 0.32, 0.0)
    panel_chip = np.where(is_armour_tub | is_wing, seam_all * chip_noise * 0.22, 0.0)
    chip_w = np.clip(walkway_chip + panel_chip, 0.0, 0.45)
    base = base * (1.0 - chip_w[..., None]) + COL_BARE_ALUM * chip_w[..., None]

    # Subtle baked AO shading integration (keep AO mainly in ORM R + glTF occlusion, slight albedo lift)
    ao_path = cache / "ao_raw.png"
    if ao_path.exists():
        ao_im = Image.open(ao_path).convert("L").resize((w, h), Image.Resampling.BILINEAR)
        ao = np.asarray(ao_im, dtype=np.float32) / 255.0
    else:
        ao = np.ones((h, w), dtype=np.float32)
    ao_clamped = np.clip(0.35 + 0.65 * ao, 0.35, 1.0)
    base = np.clip(base * (0.86 + 0.14 * ao_clamped[..., None]), 0.0, 1.0)

    # 6. Build tangent-space normal map from structural height field (seams, rivets, fabric ribs)
    height = (
        -0.55 * seam_all
        - 0.22 * rivets
        + 0.28 * fabric_rib
        + 0.04 * mottle
    ).astype(np.float32)
    # Zero out height derivatives outside valid UV islands
    height = np.where(valid, height, 0.0)
    gx = np.zeros_like(height)
    gy = np.zeros_like(height)
    gx[:, 1:-1] = (height[:, 2:] - height[:, :-2]) * 0.5
    gy[1:-1, :] = (height[2:, :] - height[:-2, :]) * 0.5
    # Suppress cross-island seam spikes
    v_nbr = valid & np.roll(valid, 1, axis=1) & np.roll(valid, -1, axis=1) & np.roll(valid, 1, axis=0) & np.roll(valid, -1, axis=0)
    strength = 1.65
    nx_t = np.where(v_nbr, -gx * strength, 0.0)
    ny_t = np.where(v_nbr, gy * strength, 0.0)  # OpenGL: green points up, array rows run down
    nz_t = np.ones_like(height)
    inv_l = 1.0 / np.sqrt(nx_t * nx_t + ny_t * ny_t + nz_t * nz_t + 1e-8)
    nrm_rgb = np.stack([
        (nx_t * inv_l) * 0.5 + 0.5,
        (ny_t * inv_l) * 0.5 + 0.5,
        (nz_t * inv_l) * 0.5 + 0.5,
    ], axis=-1)

    # 7. ORM map (R = AO, G = Roughness, B = Metallic)
    # Authentic wartime VVS matte/semi-matte finish:
    # - Armoured steel nose/wings: ~0.48-0.58 roughness
    # - Birch plywood tail: ~0.62 roughness
    # - Exhaust soot / walkways: matte ~0.82-0.88 roughness
    # - Bare-metal chipped edges: lower roughness ~0.30, metallic ~0.75
    rough = np.where(
        is_wood_tail, 0.62,
        np.where(is_fabric_ctrl, 0.68, 0.52),
    ).astype(np.float32)
    rough = rough + 0.06 * mottle + 0.14 * seam_all + 0.28 * ex_soot + 0.22 * cordite
    rough = np.where(walkway, 0.84, rough)
    rough = rough * (1.0 - chip_w) + 0.30 * chip_w
    rough = np.clip(rough, 0.22, 0.95)

    metal = np.where(is_armour_tub | is_wing | is_nac, 0.06, 0.02).astype(np.float32)
    metal = np.clip(metal * (1.0 - chip_w) + 0.78 * chip_w, 0.0, 0.88)
    # Matte soot kills metallic sheen
    metal = metal * (1.0 - np.clip(ex_soot + cordite, 0.0, 1.0))

    orm = np.stack([ao_clamped, rough, metal], axis=-1)

    # 8. Save 4K PNG textures
    Image.fromarray((np.clip(base, 0.0, 1.0) * 255.0).astype(np.uint8), mode="RGB").save(
        tex_dir / "il2m3_paint_albedo.png", optimize=False, compress_level=6,
    )
    Image.fromarray((np.clip(nrm_rgb, 0.0, 1.0) * 255.0).astype(np.uint8), mode="RGB").save(
        tex_dir / "il2m3_camo_normal.png", optimize=False, compress_level=6,
    )
    Image.fromarray((np.clip(orm, 0.0, 1.0) * 255.0).astype(np.uint8), mode="RGB").save(
        tex_dir / "il2m3_camo_orm.png", optimize=False, compress_level=6,
    )
    print(f"[il2m3-skin] wrote 4K PBR textures ({w}x{h}) -> {tex_dir}")


if __name__ == "__main__":
    main()
