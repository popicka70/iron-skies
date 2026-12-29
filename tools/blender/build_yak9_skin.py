#!/usr/bin/env python3
"""Procedural PBR surface & paint synthesizer for the Yakovlev Yak-9D (`yak9`).

Consumes UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`) and
ambient occlusion (`ao_raw.png`) baked by `refine_yak9.py` and writes:

    <texture_dir>/yak9_paint_albedo.png
    <texture_dir>/yak9_camo_normal.png
    <texture_dir>/yak9_camo_orm.png
    <texture_dir>/yak9_camo_ao.png

Identity: 1944 VVS Eastern Front Fighter Regiment (NKAP 1943/1944 two-tone grey
air-superiority scheme, Spec 0152):
- Upper surfaces: crisp asymmetric NKAP AMT-11 Blue-Grey & AMT-12 Dark Grey
  factory camouflage across wings, fuselage, tailplane, and fin with matte
  wartime enamel variation.
- Undersides, lower aft fuselage flanks to rudder heel, & gear doors: weathered
  AMT-7 Light Sky Blue.
- Spinner: weathered AMT-12 Dark Grey harmonized with NKAP camo, compact
  tactical off-white nose cap, dark recessed spinner-to-cowl collar groove, and
  dark hollow ShVAK funnel.
- National markings: 6x 1943-pattern VVS Red Stars (crimson star + crisp white
  inner outline + thin red outer rim) on fuselage rear sides (R=0.35 m), fin
  (R=0.28 m), and underwings (R=0.48 m; historically omitted on upper wings).
- Tactical fuselage number: bold weathered white "24" (0.54 m tall, authentic
  Soviet block strokes) forward of the fuselage Red Star, reading left-to-right
  cleanly on BOTH port and starboard sides.
- Surface realism: cowling seams & discrete Dzus fasteners, smooth plywood wing
  with 4-tank Yak-9D filler caps, faint aft fuselage fabric stringers, light rib
  tapes on control surfaces, subtle port wing-root scuffing, and feathered
  4-outlet `1-2-2-1` Klimov M-105PF exhaust soot plumes.

100% original Iron Skies artwork (Protected, ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# Authentic weathered NKAP 1943/44 VVS fighter pigments (sRGB 0..1)
COL_AMT11 = np.array([116, 126, 132], dtype=np.float32) / 255.0      # AMT-11 Blue-Grey
COL_AMT12 = np.array([58, 64, 67], dtype=np.float32) / 255.0         # AMT-12 Dark Slate Grey
COL_AMT7 = np.array([118, 174, 202], dtype=np.float32) / 255.0       # AMT-7 Light Sky Blue
COL_STAR_RED = np.array([176, 32, 30], dtype=np.float32) / 255.0     # VVS Red Star crimson
COL_STAR_WHITE = np.array([228, 226, 218], dtype=np.float32) / 255.0 # Weathered VVS white
COL_SOOT = np.array([24, 21, 19], dtype=np.float32) / 255.0          # Klimov M-105PF carbon soot
COL_SOOT_TAN = np.array([54, 46, 38], dtype=np.float32) / 255.0      # Warm lean-burn lead halo
COL_WALK_WEAR = np.array([92, 95, 92], dtype=np.float32) / 255.0     # Subtle boot scuffing
COL_METAL_DARK = np.array([44, 47, 50], dtype=np.float32) / 255.0    # Spinner hollow funnel

# Bold authentic wartime VVS stencil block numeral strokes for tactical "24"
GLYPHS: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {
    "2": [
        ((0.12, 0.22), (0.28, 0.05)),
        ((0.28, 0.05), (0.74, 0.05)),
        ((0.74, 0.05), (0.88, 0.21)),
        ((0.88, 0.21), (0.88, 0.37)),
        ((0.88, 0.37), (0.14, 0.95)),
        ((0.14, 0.95), (0.90, 0.95)),
    ],
    "4": [
        ((0.68, 0.05), (0.12, 0.64)),
        ((0.12, 0.64), (0.90, 0.64)),
        ((0.68, 0.05), (0.68, 0.95)),
    ],
}


def draw_text_mask(text: str, w: int, h: int, stroke: int, pad: int) -> np.ndarray:
    img = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(img)
    n = len(text)
    gw = (w - pad * 2) / max(n, 1)
    for i, ch in enumerate(text):
        segs = GLYPHS.get(ch, [])
        x0 = pad + i * gw + gw * 0.06
        cw = gw * 0.88
        for (ax, ay), (bx, by) in segs:
            p0 = (x0 + ax * cw, pad + ay * (h - 2 * pad))
            p1 = (x0 + bx * cw, pad + by * (h - 2 * pad))
            dr.line([p0, p1], fill=255, width=stroke)
            r = stroke * 0.5
            dr.ellipse((p0[0] - r, p0[1] - r, p0[0] + r, p0[1] + r), fill=255)
            dr.ellipse((p1[0] - r, p1[1] - r, p1[0] + r, p1[1] + r), fill=255)
    return np.asarray(img, dtype=np.float32) / 255.0


TEXEL_M = 0.003  # feather of painted edges (~1 texel of 4096 atlas)


def ramp(a: float, b: float, v: np.ndarray) -> np.ndarray:
    """Smooth 0..1 between a and b (a > b runs downwards)."""
    t = np.clip((v - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def line(d: np.ndarray, width: float) -> np.ndarray:
    """1 on a line of the given width (metres), feathered; ``d`` is distance from midline."""
    return ramp(width * 0.5 + TEXEL_M, width * 0.5 - TEXEL_M * 0.5, np.abs(d))


def over(base: np.ndarray, colour: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    a = np.clip(alpha, 0.0, 1.0)[..., None]
    return base * (1.0 - a) + colour * a


def sample_mask(mask: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Bilinear sample so numeral edges stay crisp without stair-stepping."""
    h, w = mask.shape
    fx, fy = np.clip(u, 0.0, 1.0) * (w - 1.001), np.clip(v, 0.0, 1.0) * (h - 1.001)
    ix, iy = fx.astype(np.int32), fy.astype(np.int32)
    tx, ty = fx - ix, fy - iy
    top = mask[iy, ix] * (1.0 - tx) + mask[iy, ix + 1] * tx
    low = mask[iy + 1, ix] * (1.0 - tx) + mask[iy + 1, ix + 1] * tx
    inside = (u >= 0.0) & (u <= 1.0) & (v >= 0.0) & (v <= 1.0)
    return np.where(inside, top * (1.0 - ty) + low * ty, 0.0).astype(np.float32)


def red_star_sdf(du: np.ndarray, dv: np.ndarray, radius: float) -> np.ndarray:
    """Signed radial fraction (<= 1.0 inside upright 5-point Soviet Red Star; +dv up)."""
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
    """Paint authentic 1943-pattern VVS Red Star (crimson body, crisp white outline, thin red rim)."""
    s = red_star_sdf(du, dv, radius)
    soft = TEXEL_M / radius
    for limit, colour in ((1.055, COL_STAR_RED), (1.000, COL_STAR_WHITE), (0.855, COL_STAR_RED)):
        base = over(base, colour, np.where(mask, ramp(limit + soft, limit - soft, s), 0.0))
    return base


def _nkap_dark_mask(x: np.ndarray, y: np.ndarray, z: np.ndarray) -> np.ndarray:
    """Authentic 1943-44 NKAP Factory No. 153 asymmetric diagonal AMT-12 camo bands over AMT-11.

    Full-chord sweeping bands (NOT isolated round blobs!) matching wartime Yak-9D Poltava 1944,
    Sevastopol inflight, Zadorozhny & Seattle Yak-9 top/side views.
    """
    # Gentle organic airbrush wave so band boundaries curve naturally across fuselage & wings
    w1 = 0.22 * np.sin(y * 1.15 - x * 0.55 + 0.35) + 0.12 * np.cos(x * 1.35 + y * 0.85)
    w2 = 0.18 * np.cos(y * 0.95 + x * 0.70 - 0.50)

    def band(coord: np.ndarray, lo: float, hi: float, feather: float = 0.10) -> np.ndarray:
        return ramp(lo - feather, lo + feather, coord) * ramp(hi + feather, hi - feather, coord)

    dark = np.zeros_like(x, dtype=np.float32)

    # 1. Forward engine cowling upper/side dark nose band (nose tip y=2.70 back to mid-cowl y=1.55)
    nose_coord = y + 0.22 * x + 0.16 * z + 0.18 * w1
    dark = np.maximum(dark, ramp(1.48, 1.66, nose_coord) * ramp(0.80, 0.50, np.abs(x)))

    # 2. Diagonal sweeping central-port band: across port inner/mid wing (-0.3..-2.4) & cockpit deck
    s_center = (y + 0.42 * x) + 0.26 * w1
    center_band = band(s_center, -0.78, 0.52, feather=0.11) * ramp(-2.65, -2.30, x) * ramp(1.25, 0.90, x)
    dark = np.maximum(dark, center_band)

    # 3. Port outer wing sweeping diagonal dark band (full chord LE->TE across x in [-3.1..-4.9])
    s_port_out = (x - 0.58 * y) + 0.24 * w2
    dark = np.maximum(dark, ramp(-3.05, -3.28, s_port_out))

    # 4. Starboard mid-wing sweeping diagonal dark band (full chord LE->TE across x in [+1.55..+3.55])
    s_stbd_mid = (x + 0.55 * y) + 0.25 * w1
    dark = np.maximum(dark, band(s_stbd_mid, 1.55, 3.45, feather=0.12) * ramp(0.55, 0.85, x))

    # 5. Aft fuselage sweeping dark saddle (behind cockpit across tactical "24" and front half of star)
    s_aft = (y - 0.28 * z + 0.25 * x) + 0.20 * w2
    dark = np.maximum(dark, band(s_aft, -2.95, -1.42, feather=0.11) * ramp(0.65, 0.40, np.abs(x)))

    # 6. Tail fin & rudder upper-aft dark sweep + asymmetric full-chord tailplane bands
    fin_coord = y + 0.42 * (z - 0.80) + 0.12 * w1
    dark = np.maximum(dark, ramp(-4.26, -4.48, fin_coord) * ramp(0.45, 0.62, z) * ramp(0.25, 0.12, np.abs(x)))
    # Port tailplane outer band & starboard tailplane inner-mid band
    dark = np.maximum(dark, ramp(-0.72, -0.92, x - 0.35 * (y + 4.4) + 0.12 * w1) * ramp(-3.40, -3.65, y))
    dark = np.maximum(dark, band(x + 0.32 * (y + 4.4) + 0.12 * w2, 0.28, 1.18, feather=0.09) * ramp(-3.40, -3.65, y))

    return np.clip(dark, 0.0, 1.0)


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

    # 1. Authentic NKAP 1943/44 AMT-11 / AMT-12 camouflage with subtle operational paint patina
    blend_dark = _nkap_dark_mask(x, y, z)[..., None]
    upper = COL_AMT11 * (1.0 - blend_dark) + COL_AMT12 * blend_dark

    # Subtle weathered nitro-enamel tonal patina (sun fading on top, slight mottling across airframe)
    patina = (
        0.022 * np.sin(x * 3.7 + y * 2.9) * np.cos(y * 4.3 - z * 3.1)
        + 0.014 * np.sin(x * 9.5 - y * 8.2 + z * 6.4)
    )
    sun_fade = 0.028 * np.clip(nz, 0.0, 1.0)
    upper = np.clip(upper * (1.0 + patina[..., None] + sun_fade[..., None]), 0.0, 1.0)
    amt7 = np.clip(COL_AMT7 * (1.0 + 0.7 * patina[..., None]), 0.0, 1.0)

    # Authentic Yak-9D sweeping AMT-7 sky-blue lower fuselage demarcation:
    # curves smoothly around chin/lower nose and sweeps cleanly up along lower rear flanks to rudder heel!
    demarc_y = [-5.10, -4.60, -4.00, -3.20, -2.40, -1.60, -0.60, 0.40, 1.20, 2.00, 2.50, 3.00]
    demarc_z = [0.06, -0.02, -0.10, -0.18, -0.26, -0.34, -0.44, -0.44, -0.40, -0.32, -0.22, -0.12]
    demarc_wave = 0.022 * np.sin(y * 1.4 + 0.3)
    demarc_h = np.interp(y, demarc_y, demarc_z) + demarc_wave
    upper_w_fuse = ramp(-0.045, 0.045, z - demarc_h)
    # Upward-facing wing-root & tailplane fillets on fuselage meshes (tag 0/5) NEVER get AMT-7 bleed!
    upper_w_fuse = np.maximum(upper_w_fuse, ramp(0.20, 0.38, nz) * ramp(-0.62, -0.57, z))
    # Wings & tailplane: upper camouflage wraps cleanly around leading edges & hinge bevels;
    # NEVER apply fuselage height demarcation to upward-facing wing-root fillets (nz >= 0.30)!
    upper_w_wing = ramp(-0.34, -0.06, nz)
    side_only = ramp(0.38, 0.14, nz)
    on_body = np.where((tag == 1) & (y < -3.2), ramp(0.28, 0.20, np.abs(x)) * side_only, 0.0)
    on_body = np.where((tag == 1) & (y > -2.0) & (y < 0.3), ramp(0.56, 0.48, np.abs(x)) * side_only, on_body)
    on_body = np.where((tag == 0) | (tag == 5) | ((tag == 2) & (np.abs(x) < 0.065) & (y < -4.40)), 1.0, on_body)
    upper_w = (upper_w_wing * (1.0 - on_body) + upper_w_fuse * on_body)[..., None]
    base = amt7 * (1.0 - upper_w) + upper * upper_w

    # Fin (tag == 7): upper camouflage AMT-11/AMT-12
    base = np.where((tag == 7)[..., None], upper, base)

    # Gear doors & ventral radiator exit flap (tag == 6): AMT-7 Light Sky Blue underside
    base = np.where((tag == 6)[..., None], amt7, base)

    # Spinner (tag == 3): weathered AMT-12 Dark Grey harmonized with NKAP camo + compact tactical
    # off-white nose tip (y > 3.00 m) + darkened backplate & recessed hollow ShVAK cannon funnel
    is_spin = tag == 3
    spin_r = np.hypot(x, z - 0.120)
    in_funnel = is_spin & (y > 3.10) & (spin_r < 0.0212)
    spin_back = is_spin & ((y < 2.675) | (ny < -0.35))
    cowl_collar = (tag == 0) & (y > 2.654) & (ny > 0.45)
    base = np.where(is_spin[..., None], COL_AMT12 * 1.04, base)
    base = over(base, COL_STAR_WHITE * 0.94, np.where(is_spin & ~in_funnel & ~spin_back, ramp(3.00 - TEXEL_M, 3.00 + TEXEL_M, y), 0.0))
    base = np.where((in_funnel | spin_back | cowl_collar)[..., None], COL_METAL_DARK * 0.30, base)

    # Canopy frames (tag == 4): weathered AMT-12 framing; rear U-collar blends with aft fuselage camo
    base = np.where((tag == 4)[..., None], np.where((y < -0.71)[..., None], upper, COL_AMT12 * 0.96), base)

    # 2. Authentic airframe construction relief:
    #    - Rear fuselage fabric stretched over 5 horizontal stringers per side
    rear_fab = tag == 5
    aft = (-0.84 - y) / 3.86
    stringer = np.zeros((h, w), dtype=np.float32)
    for z_front, z_rear in ((0.32, 0.35), (0.23, 0.28), (0.11, 0.22), (0.01, 0.16), (-0.07, 0.10)):
        stringer += np.exp(-(((z - (z_front + (z_rear - z_front) * aft)) / 0.011) ** 2))
    stringer *= np.where(rear_fab & (np.abs(nx) > 0.5), ramp(-1.36, -1.60, y) * ramp(-4.60, -4.20, y), 0.0)
    base = base * (1.0 + 0.016 * stringer[..., None])

    #    - Linen-covered control surfaces (tag == 2: ailerons, elevators, rudder) with rib tapes
    ctrl_fab = tag == 2
    is_rudder_ctrl = ctrl_fab & (np.abs(x) < 0.20) & (y < -4.40)
    rib_at = np.where(is_rudder_ctrl, z / 0.170, np.abs(x) / 0.190)
    rib_d = (rib_at - np.rint(rib_at)) * np.where(is_rudder_ctrl, 0.170, 0.190)
    ctrl_rib = np.where(ctrl_fab, np.exp(-((rib_d / 0.010) ** 2)), 0.0).astype(np.float32)
    base = base * (1.0 + 0.016 * ctrl_rib[..., None])

    # 3. 1943-pattern VVS Red Stars (6x total: enlarged authentic wartime proportions!)
    #    a) Fuselage rear sides (port & starboard, y = -2.82 m, z = +0.13 m, radius = 0.35 m)
    on_fside = (tag == 5) & (np.abs(nx) > 0.50)
    base = paint_vvs_star(base, on_fside, y - (-2.82), z - 0.13, radius=0.35)

    #    b) Vertical tail fin (port & starboard, y = -4.45 m, z = +0.98 m, radius = 0.28 m)
    on_fin = (tag == 7) & (np.abs(nx) > 0.45) & (z > 0.55)
    base = paint_vvs_star(base, on_fin, y - (-4.45), z - 0.98, radius=0.28)

    #    c) Underwings ONLY (authentic 1944 VVS: omitted on upper wings!)
    on_wing_bot = ((tag == 1) | ((tag == 2) & (y > -1.2))) & (nz < -0.45) & (np.abs(x) > 1.8)
    base = paint_vvs_star(base, on_wing_bot, np.abs(x) - 3.25, y - 0.02, radius=0.48)

    # 4. Bold weathered white Soviet tactical "24" FORWARD of the fuselage Red Star
    #    (y in [-2.14, -1.42], z in [-0.13, +0.41], height 0.54 m; reads left-to-right on BOTH sides!)
    m_24_in = draw_text_mask("24", 1280, 800, stroke=114, pad=78)
    m_24_edge = draw_text_mask("24", 1280, 800, stroke=128, pad=78)
    v_num = (0.41 - z) / 0.54

    # Port side (-X): nose (+Y) is LEFT, tail (-Y) is RIGHT -> u increases with -Y
    port_m = on_fside & (nx < -0.50)
    u_24_p = (-1.42 - y) / 0.72
    base = over(base, COL_AMT12 * 0.65, np.where(port_m, sample_mask(m_24_edge, u_24_p, v_num) * 0.45, 0.0))
    base = over(base, COL_STAR_WHITE, np.where(port_m, sample_mask(m_24_in, u_24_p, v_num), 0.0))

    # Starboard side (+X): tail (-Y) is LEFT, nose (+Y) is RIGHT -> u increases with +Y
    stbd_m = on_fside & (nx > 0.50)
    u_24_s = (y - (-2.14)) / 0.72
    base = over(base, COL_AMT12 * 0.65, np.where(stbd_m, sample_mask(m_24_edge, u_24_s, v_num) * 0.45, 0.0))
    base = over(base, COL_STAR_WHITE, np.where(stbd_m, sample_mask(m_24_in, u_24_s, v_num), 0.0))

    # 5. Cowling panel seams, discrete Dzus fasteners & 4-tank Yak-9D wing fuel filler caps
    metal_cowl = tag == 0
    ply_wing = tag == 1
    flank = np.abs(nx) > 0.35
    joints = np.zeros((h, w), dtype=np.float32)
    for y0, z_lo, z_hi in (
        (2.630, -9.0, 9.0), (1.894, 0.28, 9.0), (1.608, -9.0, 0.150),
        (0.970, -9.0, 0.28), (0.600, -9.0, 0.28), (0.273, 0.28, 9.0), (-0.734, -9.0, 0.28),
    ):
        joints = np.maximum(
            joints,
            line(y - y0, 0.0032) * ramp(z_lo - TEXEL_M, z_lo + TEXEL_M, z) * ramp(z_hi + TEXEL_M, z_hi - TEXEL_M, z),
        )
    joints = np.maximum(
        joints,
        np.where(flank, line(z - 0.282, 0.0032), 0.0) * ramp(-0.740, -0.730, y) * ramp(2.640, 2.630, y),
    )
    joints = np.where(metal_cowl, joints, 0.0)

    # Discrete cowling Dzus fastener dots strictly along the horizontal latch line (z = 0.282)
    dzus_y = np.abs(((y - 0.35) % 0.145) - 0.0725)
    dzus_d = np.hypot(dzus_y, np.abs(z - 0.282) - 0.015)
    dzus = np.where(metal_cowl & flank & (y > 0.35) & (y < 2.58), ramp(0.0065, 0.0032, dzus_d), 0.0)

    # Subtle flush cowling side-vent hatch outline (EXT-13: flush panel replacing boxy pocket)
    vent_h = (
        line(y - 0.84, 0.0028) * ramp(-0.10, -0.09, z) * ramp(0.045, 0.035, z)
        + line(y - 0.78, 0.0028) * ramp(-0.10, -0.09, z) * ramp(0.045, 0.035, z)
        + line(z - 0.04, 0.0028) * ramp(0.775, 0.785, y) * ramp(0.845, 0.835, y)
        + line(z + 0.095, 0.0028) * ramp(0.775, 0.785, y) * ramp(0.845, 0.835, y)
    )
    joints = np.maximum(joints, np.where(metal_cowl & flank, np.clip(vent_h, 0.0, 1.0) * 0.65, 0.0))

    # Yak-9D 4 wing fuel tank filler caps (2 per upper wing: inner + outer tanks)
    caps = np.zeros((h, w), dtype=np.float32)
    for x0, y0, r0 in ((1.01, 0.03, 0.052), (2.69, 0.10, 0.048)):
        caps = np.maximum(caps, line(np.hypot(np.abs(x) - x0, y - y0) - r0, 0.004))
    caps = np.where(ply_wing & (nz > 0.5), caps, 0.0)

    # Subtle wing-root fillet seam (no heavy checkerboard on smooth birch-plywood Yak-9D wings!)
    fillet_seam = np.where(ply_wing & (nz > 0.3), line(np.abs(x) - 0.62, 0.0035) * ramp(-1.25, -1.10, y) * ramp(1.10, 0.90, y), 0.0)
    base = base * (1.0 - 0.26 * joints[..., None] - 0.22 * caps[..., None] - 0.16 * dzus[..., None] - 0.14 * fillet_seam[..., None])

    # Subtle port wing-root pilot step scuffing (warm weathered plywood/primer wear, NOT chrome!)
    walk = np.where(ply_wing & (nz > 0.55), 1.0, 0.0) * (
        ramp(-1.08, -0.82, x) * ramp(-0.54, -0.68, x) * ramp(-1.05, -0.70, y) * ramp(0.22, -0.10, y)
    )
    base = over(base, COL_WALK_WEAR, 0.14 * walk)

    # Realistic 4-outlet (1-2-2-1) Klimov M-105PF exhaust plume (warm tan lead halo + dark carbon core)
    run = np.clip((2.12 - y) / 2.65, 0.0, 1.0)
    w_core = 0.032 + 0.052 * run
    w_halo = 0.058 + 0.088 * run
    soot_core = np.where((tag == 0) & (np.abs(nx) > 0.30), 1.0, 0.0) * np.exp(-(((z - 0.205 + 0.035 * run) / w_core) ** 2))
    soot_halo = np.where((tag == 0) & (np.abs(nx) > 0.30), 1.0, 0.0) * np.exp(-(((z - 0.200 + 0.040 * run) / w_halo) ** 2))
    soot_env = ramp(2.14, 1.72, y) * ramp(-0.78, 0.85, y)
    base = over(base, COL_SOOT_TAN, 0.22 * soot_halo * soot_env)
    soot_a = 0.54 * soot_core * soot_env
    base = over(base, COL_SOOT, soot_a)

    # 6. Ambient Occlusion & Height-derived Tangent-Space Normal Map + ORM
    ao_path = cache / "ao_raw.png"
    if ao_path.exists():
        ao_im = Image.open(ao_path).convert("L").resize((w, h), Image.BILINEAR)
        ao = np.asarray(ao_im, dtype=np.float32) / 255.0
    else:
        ao = np.ones((h, w), dtype=np.float32)
    ao = np.clip(0.42 + 0.58 * ao, 0.0, 1.0)
    base = np.clip(base * (0.80 + 0.20 * ao[..., None]), 0.0, 1.0)

    height = np.zeros((h, w), dtype=np.float32)
    height -= 0.16 * joints + 0.13 * caps + 0.08 * dzus + 0.09 * fillet_seam
    height += 0.060 * stringer + 0.055 * ctrl_rib
    dx_h = np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    dy_h = np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    strength = 1.6
    nnx = -dx_h * strength
    nny = dy_h * strength
    nnz = np.ones_like(nnx)
    inv_l = 1.0 / np.sqrt(nnx * nnx + nny * nny + nnz * nnz + 1e-8)
    normal_rgb = np.stack([nnx * inv_l * 0.5 + 0.5, nny * inv_l * 0.5 + 0.5, nnz * inv_l * 0.5 + 0.5], axis=-1)
    normal_rgb = np.where(valid[..., None], normal_rgb, np.array([0.5, 0.5, 1.0], dtype=np.float32))

    # ORM: R=AO, G=Roughness, B=Metallic. Realistic wartime matte nitro-enamel (no plastic sheen!)
    rough = np.full((h, w), 0.72, dtype=np.float32)
    rough = np.where(metal_cowl, 0.64, rough)
    rough = np.where(is_spin, 0.58, rough)
    rough = np.where(in_funnel | spin_back | cowl_collar, 0.90, rough)
    rough = np.where(ctrl_fab, 0.78, rough)
    rough = rough + 0.06 * np.where(rear_fab, ramp(-1.35, -2.10, y), 0.0)
    rough = np.clip(rough + 0.04 * patina, 0.48, 0.90)
    rough = rough + (0.90 - rough) * np.clip(soot_a * 1.9, 0.0, 1.0)
    rough = np.where((tag == 4) & (y >= -0.71), 0.56, rough).astype(np.float32)
    metal = np.full((h, w), 0.03, dtype=np.float32)
    metal = np.where(metal_cowl, 0.07, metal).astype(np.float32)
    orm = np.stack([ao, rough, metal], axis=-1)

    albedo_u8 = np.clip(base * 255.0, 0, 255).astype(np.uint8)
    normal_u8 = np.clip(normal_rgb * 255.0, 0, 255).astype(np.uint8)
    orm_u8 = np.clip(orm * 255.0, 0, 255).astype(np.uint8)
    ao_u8 = np.clip(ao * 255.0, 0, 255).astype(np.uint8)

    Image.fromarray(albedo_u8, "RGB").save(tex_dir / "yak9_paint_albedo.png")
    Image.fromarray(normal_u8, "RGB").save(tex_dir / "yak9_camo_normal.png")
    Image.fromarray(orm_u8, "RGB").resize((w // 2, h // 2), Image.BILINEAR).save(tex_dir / "yak9_camo_orm.png")
    Image.fromarray(ao_u8, "L").resize((w // 2, h // 2), Image.BILINEAR).save(tex_dir / "yak9_camo_ao.png")
    print(f"[yak9-skin] wrote {w}x{h} PBR maps to {tex_dir}")


if __name__ == "__main__":
    main()
