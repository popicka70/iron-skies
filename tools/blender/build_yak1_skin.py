#!/usr/bin/env python3
"""Procedural 4K PBR surface & paint synthesizer for the Yakovlev Yak-1 (`yak1`, Spec 0150).

Consumes UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`) and
ambient occlusion (`ao_raw.png`) baked by `refine_yak1.py` and writes:

    <texture_dir>/yak1_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/yak1_camo_normal.png    (4096x4096 tangent-space normal)
    <texture_dir>/yak1_camo_orm.png       (2048x2048 R=AO, G=Roughness, B=Metallic)
    <texture_dir>/yak1_camo_ao.png        (2048x2048 cavity-enriched AO)

Identity: 1941-42 Battle of Moscow / Stalingrad VVS Fighter Aviation Regiment (IAP)
early-war NKAP July 1941 directive scheme:
- Upper surfaces: weathered AMT-4 Camouflage Green & weathered charcoal AMT-6 Matte Black
  diagonal disruptive bands breaking up the nose cowling, wings, razorback spine & tail
- Undersides, gear doors & ventral radiator bath/flap: weathered AMT-7 Light Blue
- Spinner: weathered matte AMT-4 Camouflage Green
- National markings: 6x 1941-42 VVS Red Stars (bold large fin/rudder star R=0.32 m,
  rear fuselage R=0.30 m, underwings R=0.48 m) with crisp thin black/white trim
- Tactical fuselage number: crisp white "12" forward of the fuselage star, readable
  left-to-right cleanly on BOTH port and starboard flanks
- Authentic Yak-1 mixed construction: removable duralumin cowling panel seams & Dzus
  fasteners (no artificial periodic vertical stripes), smooth puttied calico-covered
  birch-plywood wings with only authentic fuel-tank inspection hatches (no metal
  checkerboard grid!), smooth plywood upper turtledeck vs doped AST-100 linen flanks over
  six narrow longitudinal stringers, stitched rib-tape relief on fabric control surfaces,
  and warm-charcoal Klimov M-105PA exhaust streaking from four paired outlets per side.

100% original Iron Skies artwork (Protected, ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# Authentic weathered NKAP 1941-42 VVS pigments (sRGB 0..1)
COL_AMT4 = np.array([82, 104, 62], dtype=np.float32) / 255.0          # AMT-4 Camouflage Green
COL_AMT6 = np.array([48, 51, 50], dtype=np.float32) / 255.0           # Weathered charcoal AMT-6 Matte Black
COL_AMT7 = np.array([124, 174, 198], dtype=np.float32) / 255.0        # AMT-7 Light Blue underside
COL_STAR_RED = np.array([178, 34, 30], dtype=np.float32) / 255.0      # VVS Red Star crimson
COL_STAR_WHITE = np.array([228, 226, 216], dtype=np.float32) / 255.0  # Weathered tactical white / border
COL_STAR_BLACK = np.array([30, 31, 30], dtype=np.float32) / 255.0     # Crisp thin dark star trim
COL_SOOT = np.array([28, 25, 22], dtype=np.float32) / 255.0           # Klimov M-105PA exhaust soot
COL_SOOT_WARM = np.array([58, 49, 40], dtype=np.float32) / 255.0      # Feathered outer exhaust tan-soot
COL_WELL = np.array([105, 113, 118], dtype=np.float32) / 255.0        # A-14 steel grey wheel wells
COL_WALK_WEAR = np.array([102, 98, 84], dtype=np.float32) / 255.0     # Subtle puttied-wood/primer wear

# Exhaust outlets (exit y, width) and stringer heights at y -0.78 and y -4.47
OUTLETS = ((2.052, 0.8), (1.674, 1.0), (1.331, 1.0), (1.114, 0.8))
OUTLET_Z = 0.157
STRINGERS = ((0.14, 0.148), (0.05, 0.075), (-0.04, -0.004), (-0.13, -0.077), (-0.22, -0.167), (-0.30, -0.24))
GUN_X = 0.2475

# Authentic wartime Soviet VVS angular stencil/brush strokes for tactical "12"
GLYPHS: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {
    "1": [
        ((0.28, 0.22), (0.58, 0.04)),
        ((0.58, 0.04), (0.58, 0.96)),
        ((0.30, 0.96), (0.84, 0.96)),
    ],
    "2": [
        ((0.14, 0.22), (0.30, 0.04)),
        ((0.30, 0.04), (0.74, 0.04)),
        ((0.74, 0.04), (0.88, 0.20)),
        ((0.88, 0.20), (0.88, 0.36)),
        ((0.88, 0.36), (0.14, 0.96)),
        ((0.14, 0.96), (0.90, 0.96)),
    ],
}


def draw_text_mask(text: str, w: int = 360, h: int = 240, stroke: int = 28) -> np.ndarray:
    img = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(img)
    n = len(text)
    pad = 24
    gw = (w - pad * 2) / max(n, 1)
    for i, ch in enumerate(text):
        segs = GLYPHS.get(ch, [])
        x0 = pad + i * gw + gw * 0.08
        cw = gw * 0.84
        for (ax, ay), (bx, by) in segs:
            p0 = (x0 + ax * cw, pad + ay * (h - 2 * pad))
            p1 = (x0 + bx * cw, pad + by * (h - 2 * pad))
            dr.line([p0, p1], fill=255, width=stroke)
            r = stroke * 0.5
            dr.ellipse((p0[0] - r, p0[1] - r, p0[0] + r, p0[1] + r), fill=255)
            dr.ellipse((p1[0] - r, p1[1] - r, p1[0] + r, p1[1] + r), fill=255)
    return np.asarray(img, dtype=np.float32) / 255.0


def sample_mask(mask: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    h, w = mask.shape
    fx = u * (w - 1)
    fy = v * (h - 1)
    x0 = np.clip(np.floor(fx).astype(np.int32), 0, w - 1)
    y0 = np.clip(np.floor(fy).astype(np.int32), 0, h - 1)
    x1 = np.clip(x0 + 1, 0, w - 1)
    y1 = np.clip(y0 + 1, 0, h - 1)
    tx = np.clip(fx - x0, 0.0, 1.0)
    ty = np.clip(fy - y0, 0.0, 1.0)
    val = (
        mask[y0, x0] * (1.0 - tx) * (1.0 - ty)
        + mask[y0, x1] * tx * (1.0 - ty)
        + mask[y1, x0] * (1.0 - tx) * ty
        + mask[y1, x1] * tx * ty
    )
    inside = (u >= 0.0) & (u <= 1.0) & (v >= 0.0) & (v <= 1.0)
    return np.where(inside, val, 0.0)


def red_star_sdf(du: np.ndarray, dv: np.ndarray, radius: float) -> np.ndarray:
    """Signed radial fraction (<= 1.0 inside 5-point upright Soviet Red Star; +dv = apex UP)."""
    r = np.hypot(du, dv)
    ang = np.arctan2(du, dv)
    sector = math.tau / 5.0
    a = np.abs(((ang + 0.5 * sector) % sector) - 0.5 * sector)
    r_in = 0.381966
    half_sec = 0.5 * sector
    x0, y0 = 1.0, 0.0
    x1, y1 = r_in * math.cos(half_sec), r_in * math.sin(half_sec)
    num = x0 * y1 - y0 * x1
    den = np.cos(a) * (y1 - y0) - np.sin(a) * (x1 - x0)
    r_edge = num / np.maximum(den, 1e-5)
    return r / np.maximum(radius * r_edge, 1e-5)


def paint_vvs_star(
    base: np.ndarray,
    mask: np.ndarray,
    du: np.ndarray,
    dv: np.ndarray,
    radius: float,
) -> np.ndarray:
    """Paint a crisp anti-aliased outlined VVS Red Star (thin outer dark trim, white border, crimson star)."""
    s = red_star_sdf(du, dv, radius)
    aa = 0.015
    w_blk = np.where(mask, np.clip((1.055 - s) / aa, 0.0, 1.0), 0.0)[..., None]
    w_wht = np.where(mask, np.clip((1.005 - s) / aa, 0.0, 1.0), 0.0)[..., None]
    w_red = np.where(mask, np.clip((0.885 - s) / aa, 0.0, 1.0), 0.0)[..., None]
    base = base * (1.0 - w_blk) + COL_STAR_BLACK * w_blk
    base = base * (1.0 - w_wht) + COL_STAR_WHITE * w_wht
    base = base * (1.0 - w_red) + COL_STAR_RED * w_red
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

    # 1. NKAP July 1941 AMT-4 Green & weathered AMT-6 Matte Black asymmetric disruptive bands
    #    Phase-shifted so sweeping diagonal green & charcoal bands both cross the nose cowling
    #    and wings cleanly (6iap_side_right.jpg & 586iap_front_3q_right.jpg) instead of solid black nose!
    camo_wave = (
        np.sin(y * 1.18 + x * 0.78 - 1.25)
        + 0.46 * np.cos(x * 0.92 - y * 0.84 + z * 0.52 + 0.55)
        + 0.18 * np.sin(y * 1.95 - x * 1.10 + 0.4)
    )
    blend_black = np.clip((camo_wave - 0.22) * 4.8 + 0.5, 0.0, 1.0)[..., None]
    # Subtle sun-fading and wartime paint variation
    mottle = (
        0.95
        + 0.07 * (0.5 + 0.5 * np.sin(x * 6.7 + y * 5.3) * np.cos(y * 7.8 - z * 5.9))
        + 0.04 * np.clip(nz, 0.0, 1.0)
    )
    upper = (COL_AMT4 * (1.0 - blend_black) + COL_AMT6 * blend_black) * mottle[..., None]

    # Soft AMT-7 Light Blue underside demarcation along lower fuselage flanks & full underwings/radiator
    # (R2-04: smoothly feather chin directly below spinner y>2.25 so zero triangulated sawtooth band!)
    nose_t = np.clip((y - 2.22) / 0.42, 0.0, 1.0)
    demarc_z = np.where(
        (tag == 0) | (tag == 5),
        -0.19 + 0.038 * np.sin(y * 1.35 + 0.4) + 0.075 * nose_t,
        -0.25,
    )
    is_side_fuse = (tag == 0) | (tag == 5)
    feather_z = 0.15 + 0.10 * nose_t
    upper_w_fuse = np.clip((z - demarc_z) / feather_z + 0.5, 0.0, 1.0)
    upper_w_wing = np.clip((nz + 0.16) / 0.26, 0.0, 1.0)
    fillet = (tag == 1) & (np.abs(x) < 0.78) & (nz > -0.45) & (z > -0.50)
    upper_w_wing = np.where(fillet, np.maximum(upper_w_wing, np.clip((z + 0.50) / 0.05, 0.0, 1.0)), upper_w_wing)
    is_rudder = (tag == 2) & (np.abs(x) < 0.22) & (y < -4.45) & ((z > 0.45) | (z < 0.25) | (np.abs(x) < 0.07))
    # R2-02: Tuck AMT-7 underside cleanly under horizontal stabilizer & wrap outer 10 cm tip rim in upper camo
    #        so zero underside blue pixels bleed across the stabilizer tip UV seam!
    is_hstab = ((tag == 1) | ((tag == 2) & (~is_rudder))) & (y < -3.5)
    upper_w_hstab = np.where(np.abs(x) > 1.54, 1.0, np.clip((nz + 0.44) / 0.22, 0.0, 1.0))
    upper_w_wing = np.where(is_hstab, upper_w_hstab, upper_w_wing)
    upper_w_wing = np.where(is_rudder, 1.0, upper_w_wing)
    upper_w = np.where(is_side_fuse, upper_w_fuse, upper_w_wing)[..., None]
    base = (COL_AMT7 * (0.97 + 0.05 * (mottle - 0.95)[..., None])) * (1.0 - upper_w) + upper * upper_w

    # Ventral radiator bath (tag == 1, |x| < 0.45, z < -0.55): AMT-7 underside
    is_ventral_bath = (tag == 1) & (np.abs(x) < 0.45) & (z < -0.55)
    base = np.where(is_ventral_bath[..., None], COL_AMT7 * 0.95, base)

    # Dorsal radio mast (tag == 1, |x| < 0.04, z > 0.70): AMT-4 green
    is_mast = (tag == 1) & (np.abs(x) < 0.04) & (z > 0.70)
    base = np.where(is_mast[..., None], COL_AMT4, base)

    # Vertical tail fin (tag == 7): upper AMT-4/AMT-6 camouflage
    base = np.where((tag == 7)[..., None], upper, base)

    # Gear doors & ventral radiator exit flap (tag == 6): clean AMT-7 Light Blue
    base = np.where((tag == 6)[..., None], COL_AMT7, base)

    # Spinner (tag == 3): weathered matte AMT-4 Camouflage Green
    is_spin = tag == 3
    base = np.where(is_spin[..., None], COL_AMT4 * 0.93, base)

    # Wheel-well walls & roof (tag == 8): Soviet A-14 steel grey
    is_well = tag == 8
    base = np.where(is_well[..., None], COL_WELL, base)

    # Canopy frames & solid razorback rear roof (tag == 4): spine camouflage
    base = np.where((tag == 4)[..., None], upper, base)

    # 2. Authentic Yak-1 mixed construction relief:
    #    - Rear fuselage flanks (tag == 5): doped AST-100 linen over 6 longitudinal stringers
    #      (upper turtledeck z > 0.16 is smooth 2 mm bakelite plywood per 1942 manual p.7!)
    rear_fab = (tag == 5) & (z < 0.20)
    run = np.clip((-0.78 - y) / 3.69, 0.0, 1.0)
    stringer = np.zeros((h, w), dtype=np.float32)
    for front, aft in STRINGERS:
        stringer = np.maximum(stringer, np.exp(-(((z - (front + (aft - front) * run)) / 0.011) ** 2)))
    rib_fade = (
        np.clip((-1.32 - y) / 0.22, 0.0, 1.0)
        * np.clip((y + 4.52) / 0.22, 0.0, 1.0)
        * np.clip((np.abs(nx) - 0.30) / 0.22, 0.0, 1.0)
        * np.clip((0.20 - z) / 0.06, 0.0, 1.0)
    )
    stringer = stringer * rib_fade
    base = np.where(rear_fab[..., None], base * (0.992 + 0.030 * stringer[..., None]), base)

    #    - Fabric-covered control surfaces (tag == 2): stitched rib tapes
    ctrl_fab = tag == 2
    ctrl_rib = np.where(
        is_rudder,
        0.5 + 0.5 * np.cos(z * math.tau / 0.135),
        0.5 + 0.5 * np.cos(x * math.tau / 0.145),
    )
    base = np.where(ctrl_fab[..., None], base * (0.968 + 0.044 * ctrl_rib[..., None]), base)

    # 3. 1941-42 VVS Outlined Red Stars (6x)
    #    a) Rear fuselage sides (y = -2.96 m, z = +0.08 m, R = 0.30 m)
    on_fside = (tag == 5) & (np.abs(nx) > 0.52)
    base = paint_vvs_star(base, on_fside, y - (-2.96), z - 0.08, radius=0.30)

    #    b) Bold wartime vertical tail star spanning fin & rudder (R = 0.32 m, 6iap & naydenov!)
    on_fin = ((tag == 7) | is_rudder) & (np.abs(nx) > 0.45) & (z > 0.46)
    base = paint_vvs_star(base, on_fin, y - (-4.64), z - 0.96, radius=0.32)

    #    c) Underwings (|x| = 3.68 m, y = +0.10 m, R = 0.44 m, apex pointing forward +Y;
    #       centered on outer wing chord & 90+ px clear of wheel-well UV seam -> zero red bleed, R2-03!)
    on_wing_bot = ((tag == 1) | ((tag == 2) & (y > -1.3))) & (nz < -0.45) & (np.abs(x) > 2.6)
    base = paint_vvs_star(base, on_wing_bot, np.abs(x) - 3.68, y - 0.10, radius=0.44)

    # 4. Crisp tactical white "12" forward of fuselage star (reads left-to-right on BOTH sides)
    m_12 = draw_text_mask("12", 360, 240, stroke=28)
    v_num = (0.35 - z) / 0.50
    port_m = on_fside & (nx < -0.52)
    u_12_p = (-1.50 - y) / 0.72
    w_p = np.where(port_m, sample_mask(m_12, u_12_p, v_num), 0.0)[..., None]
    base = base * (1.0 - w_p) + COL_STAR_WHITE * w_p

    stbd_m = on_fside & (nx > 0.52)
    u_12_s = (y - (-2.22)) / 0.72
    w_s = np.where(stbd_m, sample_mask(m_12, u_12_s, v_num), 0.0)[..., None]
    base = base * (1.0 - w_s) + COL_STAR_WHITE * w_s

    # 5. Authentic Yak-1 duralumin cowling seams (NO artificial periodic vertical stripes!)
    #    & smooth puttied plywood wings (NO metal checkerboard grid!)
    metal_cowl = tag == 0
    ply_wing = (tag == 1) & (~is_ventral_bath) & (~is_mast)

    # Real Yak-1 cowling breaks: nose ring (2.52), front engine bay (1.96), aft engine bay (0.98),
    # firewall (0.36), plus upper/lower removable side panel longitudinal seams (z=0.30, z=-0.22)
    cowl_y_breaks = (
        (np.abs(y - 2.52) < 0.0055)
        | (np.abs(y - 1.96) < 0.0055)
        | (np.abs(y - 0.98) < 0.0055)
        | (np.abs(y - 0.36) < 0.0060)
    )
    cowl_z_breaks = (
        (y > 0.36) & (y < 2.52) & (np.abs(nx) > 0.35)
        & ((np.abs(z - 0.29) < 0.0050) | (np.abs(z - (-0.21)) < 0.0050))
    )
    seam_cowl = metal_cowl & (cowl_y_breaks | cowl_z_breaks)
    # Subtle Dzus fastener dots strictly along the real cowling panel breaks
    dzus_y = np.abs(np.sin(y * math.pi / 0.105)) < 0.13
    dzus_z = np.abs(np.sin(z * math.pi / 0.095)) < 0.13
    rivets = metal_cowl & (
        ((np.abs(y - 0.36) < 0.022) & (np.abs(y - 0.36) > 0.009) & dzus_z)
        | ((np.abs(y - 1.96) < 0.022) & (np.abs(y - 1.96) > 0.009) & dzus_z)
        | ((np.abs(z - 0.29) < 0.020) & (np.abs(z - 0.29) > 0.008) & (y > 0.38) & (y < 2.50) & dzus_y)
    )

    # Smooth puttied calico-covered plywood wings (1942 manual p.17): ONLY authentic inner fuel-tank
    # bay hatches (|x| in [0.80, 1.95], y in [-0.30, 0.38]) and gun/inspection access lines!
    ax = np.abs(x)
    fuel_hatch_edge = (
        ply_wing & (nz > 0.45)
        & (
            (((np.abs(ax - 0.82) < 0.0045) | (np.abs(ax - 1.88) < 0.0045)) & (y > -0.26) & (y < 0.38))
            | (((np.abs(y - (-0.26)) < 0.0045) | (np.abs(y - 0.38) < 0.0045)) & (ax > 0.82) & (ax < 1.88))
        )
    )
    # Subtle wing-root fillet seam where metal fillet meets wooden wing (|x| ~ 0.62)
    fillet_seam = ply_wing & (nz > 0.30) & (np.abs(ax - 0.64) < 0.0045) & (y > -1.35) & (y < 1.12)
    seam_wing = fuel_hatch_edge | fillet_seam

    base = np.where(seam_cowl[..., None], base * 0.78, base)
    base = np.where(seam_wing[..., None], base * 0.88, base)
    base = np.where(rivets[..., None], base * 0.90 + 0.015, base)

    # Subtle port wing-root boarding scuffing (warm puttied wood/primer, never harsh metallic silver)
    walk = (
        ply_wing & (nz > 0.55)
        & (x < -0.56) & (x > -1.04)
        & (y > -0.98) & (y < -0.05)
    )
    walk_fade = np.where(walk, 0.14 * (0.5 + 0.5 * np.sin(x * 19.0 + y * 13.0)), 0.0)[..., None]
    base = base * (1.0 - walk_fade) + COL_WALK_WEAR * walk_fade

    # Klimov M-105PA exhaust soot: warm feathered outer halo + dark core aft of the 4 paired outlets
    side_f = np.clip((np.abs(nx) - 0.35) / 0.25, 0.0, 1.0) * ((tag == 0) | (tag == 5))
    soot_core = np.zeros((h, w), dtype=np.float32)
    soot_halo = np.zeros((h, w), dtype=np.float32)
    for y_exit, size in OUTLETS:
        run_e = y_exit + 0.03 - y
        w_c = 0.026 * size + 0.024 * np.clip(run_e, 0.0, 3.5)
        w_h = 0.044 * size + 0.042 * np.clip(run_e, 0.0, 3.5)
        pc = np.clip(run_e / 0.05, 0.0, 1.0) * np.exp(-np.clip(run_e, 0.0, 8.0) / 0.82) * np.exp(-(((z - OUTLET_Z + 0.014 * run_e) / w_c) ** 2))
        ph = np.clip(run_e / 0.06, 0.0, 1.0) * np.exp(-np.clip(run_e, 0.0, 8.0) / 1.15) * np.exp(-(((z - OUTLET_Z + 0.016 * run_e) / w_h) ** 2))
        soot_core = 1.0 - (1.0 - soot_core) * (1.0 - 0.40 * size * pc)
        soot_halo = 1.0 - (1.0 - soot_halo) * (1.0 - 0.24 * size * ph)
        # Subtle darkened recess directly around each exhaust port
        port_ring = np.exp(-(((y - (y_exit + 0.055 * size)) / (0.075 * size)) ** 2 + ((z - OUTLET_Z) / 0.042) ** 2))
        soot_core = np.maximum(soot_core, 0.48 * port_ring)
    soot_core *= side_f
    soot_halo *= side_f
    base = base * (1.0 - soot_halo[..., None]) + COL_SOOT_WARM * soot_halo[..., None]
    base = base * (1.0 - soot_core[..., None]) + COL_SOOT * soot_core[..., None]

    # Twin 7.62 mm ShKAS subtle cordite inside the sleek shallow upper nose grooves (EXT-11)
    cord_a = (
        ((tag == 0) & (nz > 0.2)) * 0.16 * np.clip((y - 2.06) / 0.10, 0.0, 1.0) * np.clip((2.46 - y) / 0.16, 0.0, 1.0)
        * np.exp(-(((np.abs(x) - GUN_X) / 0.018) ** 2))
    )
    base = base * (1.0 - cord_a[..., None]) + COL_SOOT * cord_a[..., None]

    # 6. Ambient Occlusion & Height-Derived Tangent-Space Normal Map + ORM
    ao_path = cache / "ao_raw.png"
    if ao_path.exists():
        ao_im = Image.open(ao_path).convert("L").resize((w, h), Image.BILINEAR)
        ao = np.asarray(ao_im, dtype=np.float32) / 255.0
    else:
        ao = np.ones((h, w), dtype=np.float32)
    ao = np.clip(0.42 + 0.58 * ao, 0.0, 1.0)
    # Prevent dark AO trench along upper-wing flap/aileron cove (EXT-12: continuous Schrenk split flap upper skin)
    upper_flap_zone = ((tag == 1) | (tag == 2)) & (nz > 0.35) & (y > -1.35) & (y < -0.50) & (np.abs(x) > 0.50) & (np.abs(x) < 2.75)
    ao = np.where(upper_flap_zone, np.maximum(ao, 0.80), ao)
    base = np.clip(base * (0.78 + 0.22 * ao[..., None]), 0.0, 1.0)

    height = np.zeros((h, w), dtype=np.float32)
    height = np.where(seam_cowl, -0.36, height)
    height = np.where(seam_wing, -0.20, height)
    height = np.where(rivets, -0.12, height)
    height = np.where(rear_fab, 0.28 * stringer, height)
    height = np.where(ctrl_fab, 0.24 * ctrl_rib, height)
    dx_h = np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    dy_h = np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    strength = 1.5
    nnx = -dx_h * strength
    nny = dy_h * strength
    nnz = np.ones_like(nnx)
    inv_l = 1.0 / np.sqrt(nnx * nnx + nny * nny + nnz * nnz + 1e-8)
    normal_rgb = np.stack([nnx * inv_l * 0.5 + 0.5, nny * inv_l * 0.5 + 0.5, nnz * inv_l * 0.5 + 0.5], axis=-1)
    normal_rgb = np.where(valid[..., None], normal_rgb, np.array([0.5, 0.5, 1.0], dtype=np.float32))

    # ORM: R=AO, G=Roughness (matte NKAP wartime finish — zero glossy wing-root fillet glint, R1-05), B=Metallic
    rough = np.full((h, w), 0.66, dtype=np.float32)
    rough = np.where(metal_cowl, 0.64, rough)
    rough = np.where(is_spin, 0.66, rough)
    rough = np.where(ply_wing, 0.68, rough)
    fillet_mask = (ax > 0.30) & (ax < 1.08) & (y > 0.25) & (y < 1.38)
    rough = np.where(fillet_mask, np.maximum(rough, 0.82), rough)
    rough = np.where(rear_fab | ctrl_fab, 0.82, rough)
    rough = np.where(is_well, 0.72, rough)
    rough = rough + (0.90 - rough) * np.clip((soot_core + cord_a) * 1.6, 0.0, 1.0)
    rough = np.where(tag == 4, 0.58, rough)
    metal = np.where(metal_cowl & (~fillet_mask), 0.05, 0.02).astype(np.float32)
    orm = np.stack([ao, rough, metal], axis=-1)

    albedo_u8 = np.clip(base * 255.0, 0, 255).astype(np.uint8)
    normal_u8 = np.clip(normal_rgb * 255.0, 0, 255).astype(np.uint8)
    orm_u8 = np.clip(orm * 255.0, 0, 255).astype(np.uint8)
    ao_u8 = np.clip(ao * 255.0, 0, 255).astype(np.uint8)

    Image.fromarray(albedo_u8, "RGB").save(tex_dir / "yak1_paint_albedo.png")
    Image.fromarray(normal_u8, "RGB").save(tex_dir / "yak1_camo_normal.png")
    Image.fromarray(orm_u8, "RGB").resize((w // 2, h // 2), Image.BILINEAR).save(tex_dir / "yak1_camo_orm.png")
    Image.fromarray(ao_u8, "L").resize((w // 2, h // 2), Image.BILINEAR).save(tex_dir / "yak1_camo_ao.png")
    print(f"[yak1-skin] wrote {w}x{h} PBR maps to {tex_dir}")


if __name__ == "__main__":
    main()
