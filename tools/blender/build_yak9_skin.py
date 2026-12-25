#!/usr/bin/env python3
"""Procedural PBR surface & paint synthesizer for the Yakovlev Yak-9D (`yak9`).

Consumes UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`) and
ambient occlusion (`ao_raw.png`) baked by `refine_yak9.py` and writes:

    <texture_dir>/yak9_paint_albedo.png
    <texture_dir>/yak9_camo_normal.png
    <texture_dir>/yak9_camo_orm.png
    <texture_dir>/yak9_camo_ao.png

Identity: 1944 VVS Eastern Front Fighter Regiment (NKAP 1943/1944 two-tone grey
air-superiority scheme):
- Upper surfaces: weathered AMT-11 Blue-Grey & AMT-12 Dark Grey factory pattern
- Undersides & gear doors: weathered AMT-7 Light Blue
- Spinner: AMT-12 base with crisp white tactical front tip band (Guards fighter motif)
- National markings: 6x 1943-pattern VVS Red Stars (crimson star + white inner
  outline + thin red outer border) on fuselage rear sides, underwings, and
  vertical tail fin (historically omitted on upper wings in 1943-44 VVS)
- Tactical fuselage number: crisp white "24" with thin crimson trim outline forward
  of the fuselage star, reading left-to-right cleanly on BOTH port and starboard sides
- Surface realism (spec 0118 Y9-5): the cowling and side panel joints of the drawing, a smooth
  plywood wing with its filler caps, five faint stringers per side under the rear fuselage
  fabric, light rib tapes on the control surfaces, and soot behind the four exhaust outlets.
  Every edge is feathered over about one texel; no mask ends on a straight box side.

100% original Iron Skies artwork (Protected, ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# Authentic weathered NKAP 1943/44 VVS fighter pigments (sRGB 0..1)
COL_AMT11 = np.array([103, 114, 122], dtype=np.float32) / 255.0      # AMT-11 Blue-Grey
COL_AMT12 = np.array([66, 71, 74], dtype=np.float32) / 255.0         # AMT-12 Dark Grey
COL_AMT7 = np.array([124, 166, 186], dtype=np.float32) / 255.0       # AMT-7 Light Blue underside
COL_STAR_RED = np.array([170, 34, 32], dtype=np.float32) / 255.0     # VVS Red Star crimson
COL_STAR_WHITE = np.array([218, 216, 206], dtype=np.float32) / 255.0 # Weathered white outline / numeral
COL_SOOT = np.array([26, 23, 21], dtype=np.float32) / 255.0          # Klimov M-105PF exhaust soot
COL_WALK_WEAR = np.array([84, 88, 86], dtype=np.float32) / 255.0     # Subtle wing-root scuffing

# Clean bold Soviet stencil/block numeral strokes for tactical "24"
GLYPHS: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {
    "2": [
        ((0.12, 0.22), (0.28, 0.04)),
        ((0.28, 0.04), (0.74, 0.04)),
        ((0.74, 0.04), (0.88, 0.20)),
        ((0.88, 0.20), (0.88, 0.36)),
        ((0.88, 0.36), (0.14, 0.96)),
        ((0.14, 0.96), (0.90, 0.96)),
    ],
    "4": [
        ((0.68, 0.04), (0.12, 0.64)),
        ((0.12, 0.64), (0.90, 0.64)),
        ((0.68, 0.04), (0.68, 0.96)),
    ],
}


def draw_text_mask(text: str, w: int, h: int, stroke: int, pad: int) -> np.ndarray:
    img = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(img)
    n = len(text)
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


TEXEL_M = 0.003  # feather of painted edges; about one texel of the 4096 atlas


def ramp(a: float, b: float, v: np.ndarray) -> np.ndarray:
    """Smooth 0..1 between a and b (a > b runs downwards)."""
    t = np.clip((v - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def line(d: np.ndarray, width: float) -> np.ndarray:
    """1 on a line of the given width (metres), feathered; ``d`` is the distance from its middle."""
    return ramp(width * 0.5 + TEXEL_M, width * 0.5 - TEXEL_M * 0.5, np.abs(d))


def over(base: np.ndarray, colour: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    a = np.clip(alpha, 0.0, 1.0)[..., None]
    return base * (1.0 - a) + colour * a


def sample_mask(mask: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Bilinear, so numeral edges stay straight."""
    h, w = mask.shape
    fx, fy = np.clip(u, 0.0, 1.0) * (w - 1.001), np.clip(v, 0.0, 1.0) * (h - 1.001)
    ix, iy = fx.astype(np.int32), fy.astype(np.int32)
    tx, ty = fx - ix, fy - iy
    top = mask[iy, ix] * (1 - tx) + mask[iy, ix + 1] * tx
    low = mask[iy + 1, ix] * (1 - tx) + mask[iy + 1, ix + 1] * tx
    inside = (u >= 0.0) & (u <= 1.0) & (v >= 0.0) & (v <= 1.0)
    return np.where(inside, top * (1 - ty) + low * ty, 0.0).astype(np.float32)


def red_star_sdf(du: np.ndarray, dv: np.ndarray, radius: float) -> np.ndarray:
    """Signed radial fraction (<= 1.0 inside 5-point upright Soviet Red Star).

    +dv points UP (top apex of star at angle 0 from +dv).
    """
    r = np.hypot(du, dv)
    # Angle measured from top apex (+dv)
    ang = np.arctan2(du, dv)
    sector = math.tau / 5.0
    # Fold angle into [0, sector/2] with top apex at ang = 0 (+dv)
    a = np.abs(((ang + 0.5 * sector) % sector) - 0.5 * sector)
    # Exact geometric 5-point regular star inner/outer vertex ratio:
    # outer radius = 1.0 at a=0, inner valley radius = sin(18 deg)/sin(54 deg) = 0.381966 at a=36 deg
    r_in = 0.381966
    half_sec = 0.5 * sector  # 36 deg
    # Line from (1, 0) to (r_in * cos(36°), r_in * sin(36°)) in polar coords:
    # r(a) = r_in * sin(36°) / (sin(36° - a) * r_in_ratio ... exact intersection!)
    x0, y0 = 1.0, 0.0
    x1, y1 = r_in * math.cos(half_sec), r_in * math.sin(half_sec)
    # Ray (cos a, sin a) intersects segment (x0,y0)-(x1,y1):
    # r * (cos(a)*(y1-y0) - sin(a)*(x1-x0)) = x0*y1 - y0*x1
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
    """Paint an authentic 1943-pattern VVS Red Star (red inner, white outline, thin red outer rim)."""
    s = red_star_sdf(du, dv, radius)
    # Outer thin red rim (1.00..1.055), white border (0.86..1.00), crimson star body (<= 0.86)
    soft = TEXEL_M / radius
    for limit, colour in ((1.055, COL_STAR_RED), (1.000, COL_STAR_WHITE), (0.855, COL_STAR_RED)):
        base = over(base, colour, np.where(mask, ramp(limit + soft, limit - soft, s), 0.0))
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

    # 1. NKAP 1943/44 Factory No. 153 Yak-9D soft-edged AMT-11 Blue-Grey / AMT-12 Dark Grey camo
    #    Asymmetric sweeping bands across fuselage & wings with subtle spray feathering
    camo_wave = (
        np.sin(y * 0.92 + x * 0.58 + 0.45)
        + 0.48 * np.cos(x * 1.12 - y * 0.68 + z * 0.55)
        + 0.22 * np.sin(y * 1.85 - x * 1.25)
    )
    # Soft spray-gun transition (feathered over ~10 cm)
    blend_dark = np.clip((camo_wave - 0.06) * 4.2 + 0.5, 0.0, 1.0)[..., None]
    upper = COL_AMT11 * (1.0 - blend_dark) + COL_AMT12 * blend_dark

    # The camouflage runs down the fuselage side to the bottom edge (yak9d-4, -6, -8); only the chin shows
    # a little more light blue (yak9d-1). Height of the bottom edge without the radiator, by station:
    bottom_y = [-4.8, -4.0, -3.2, -2.4, -1.6, 0.4, 1.2, 2.0, 2.4, 3.0]
    bottom_z = [-0.233, -0.295, -0.400, -0.486, -0.567, -0.678, -0.666, -0.625, -0.407, -0.200]
    demarc_z = np.interp(y, bottom_y, bottom_z) + 0.09 + 0.07 * ramp(0.0, 1.0, y)
    upper_w_fuse = ramp(-0.04, 0.04, z - demarc_z)
    # Wings and tailplane: the upper colour wraps round the leading edge and the edges of the hinge gaps
    upper_w_wing = ramp(-0.34, -0.06, nz)
    # These follow the fuselage line too: tailplane root fairing and radiator bath (tag 1), rudder (tag 2)
    on_body = np.where((tag == 1) & (y < -3.2), ramp(0.27, 0.20, np.abs(x)), 0.0)
    on_body = np.where((tag == 1) & (y > -2.0) & (y < 0.3), ramp(0.60, 0.52, np.abs(x)), on_body)
    on_body = np.where((tag == 0) | (tag == 5) | ((tag == 2) & (np.abs(x) < 0.065) & (y < -4.40)), 1.0, on_body)
    upper_w = (upper_w_wing * (1.0 - on_body) + upper_w_fuse * on_body)[..., None]
    base = COL_AMT7 * (1.0 - upper_w) + upper * upper_w

    # Fin (tag == 7) is always upper camouflage (AMT-11/AMT-12)
    base = np.where((tag == 7)[..., None], upper, base)

    # Gear doors & ventral radiator exit flap (tag == 6): AMT-7 Light Blue underside
    base = np.where((tag == 6)[..., None], COL_AMT7, base)

    # Spinner (tag == 3): AMT-12 Dark Grey base with crisp white front tactical nose band (y > 2.94 m)
    is_spin = tag == 3
    base = np.where(is_spin[..., None], COL_AMT12, base)
    base = over(base, COL_STAR_WHITE, np.where(is_spin, ramp(2.94 - TEXEL_M, 2.94 + TEXEL_M, y), 0.0))

    # Canopy frames (tag == 4): AMT-12 Dark Grey matte framing; the collar of the rear glazing is camouflaged
    base = np.where((tag == 4)[..., None], np.where((y < -0.71)[..., None], upper, COL_AMT12 * 0.92), base)

    # 2. Authentic surface micro-variation:
    #    - Rear fuselage fabric over five stringers per side (heights measured at y -0.84 and -4.70 m)
    rear_fab = tag == 5
    aft = (-0.84 - y) / 3.86
    stringer = np.zeros((h, w), dtype=np.float32)
    for z_front, z_rear in ((0.32, 0.35), (0.23, 0.28), (0.11, 0.22), (0.01, 0.16), (-0.07, 0.10)):
        stringer += np.exp(-(((z - (z_front + (z_rear - z_front) * aft)) / 0.011) ** 2))
    stringer *= np.where(rear_fab & (np.abs(nx) > 0.5), ramp(-1.36, -1.60, y) * ramp(-4.60, -4.20, y), 0.0)
    base = base * (1.0 + 0.012 * stringer[..., None])

    #    - Fabric control surfaces (tag == 2: ailerons, elevators, rudder) with rib tapes
    ctrl_fab = tag == 2
    is_rudder_ctrl = ctrl_fab & (np.abs(x) < 0.20) & (y < -4.40)
    rib_at = np.where(is_rudder_ctrl, z / 0.170, np.abs(x) / 0.190)
    rib_d = (rib_at - np.rint(rib_at)) * np.where(is_rudder_ctrl, 0.170, 0.190)
    ctrl_rib = np.where(ctrl_fab, np.exp(-((rib_d / 0.010) ** 2)), 0.0).astype(np.float32)
    base = base * (1.0 + 0.012 * ctrl_rib[..., None])

    # 3. 1943-pattern VVS Red Stars (6x total: fuselage L/R, underwings L/R, fin L/R)
    #    a) Fuselage rear sides (port & starboard, y = -2.78 m, z = +0.10 m, radius = 0.28 m)
    on_fside = (tag == 5) & (np.abs(nx) > 0.52)
    base = paint_vvs_star(base, on_fside, y - (-2.78), z - 0.10, radius=0.28)

    #    b) Vertical tail fin (tag == 7, port & starboard, y = -4.45 m, z = +0.96 m, radius = 0.23 m)
    on_fin = (tag == 7) & (np.abs(nx) > 0.45) & (z > 0.55)
    base = paint_vvs_star(base, on_fin, y - (-4.45), z - 0.96, radius=0.23)

    #    c) Underwings ONLY (authentic 1944 VVS: omitted on upper wings!)
    #       Outer wings at |x| = 3.30 m, y = +0.05 m, radius = 0.46 m, apex pointing forward (+Y)
    on_wing_bot = ((tag == 1) | ((tag == 2) & (y > -1.2))) & (nz < -0.45) & (np.abs(x) > 1.8)
    base = paint_vvs_star(base, on_wing_bot, np.abs(x) - 3.30, y - 0.05, radius=0.46)

    # 4. Tactical white "24" with crimson outline forward of the fuselage star (y in [-2.12, -1.46], z in [-0.14, +0.34])
    #    Reads left-to-right cleanly on BOTH port (nx < 0) and starboard (nx > 0) sides!
    m_24_out = draw_text_mask("24", 1280, 800, stroke=128, pad=88)
    m_24_in = draw_text_mask("24", 1280, 800, stroke=80, pad=88)
    v_num = (0.34 - z) / 0.48

    # Port side (-X): looking from port (-X toward +X), nose (+Y) is LEFT, tail (-Y) is RIGHT -> u increases with -Y!
    port_m = on_fside & (nx < -0.52)
    u_24_p = (-1.46 - y) / 0.66
    base = over(base, COL_STAR_RED, np.where(port_m, sample_mask(m_24_out, u_24_p, v_num), 0.0))
    base = over(base, COL_STAR_WHITE, np.where(port_m, sample_mask(m_24_in, u_24_p, v_num), 0.0))

    # Starboard side (+X): looking from starboard (+X toward -X), tail (-Y) is LEFT, nose (+Y) is RIGHT -> u increases with +Y!
    stbd_m = on_fside & (nx > 0.52)
    u_24_s = (y - (-2.12)) / 0.66
    base = over(base, COL_STAR_RED, np.where(stbd_m, sample_mask(m_24_out, u_24_s, v_num), 0.0))
    base = over(base, COL_STAR_WHITE, np.where(stbd_m, sample_mask(m_24_in, u_24_s, v_num), 0.0))

    # 5. Panel joints as drawn (y and z in metres; the wing skin is one smooth plywood surface)
    metal_cowl = tag == 0
    ply_wing = tag == 1
    flank = np.abs(nx) > 0.35
    joints = np.zeros((h, w), dtype=np.float32)
    for y0, z_lo, z_hi in ((2.630, -9.0, 9.0), (1.894, 0.28, 9.0), (1.608, -9.0, 0.150), (0.970, -9.0, 0.28),
                           (0.600, -9.0, 0.28), (0.273, 0.28, 9.0), (-0.734, -9.0, 0.28)):
        joints = np.maximum(joints, line(y - y0, 0.003) * ramp(z_lo - TEXEL_M, z_lo + TEXEL_M, z)
                            * ramp(z_hi + TEXEL_M, z_hi - TEXEL_M, z))
    joints = np.maximum(joints, np.where(flank, line(z - 0.282, 0.003), 0.0) * ramp(-0.740, -0.730, y) * ramp(2.640, 2.630, y))
    joints = np.where(metal_cowl, joints, 0.0)
    caps = np.zeros((h, w), dtype=np.float32)  # two filler caps on each upper wing
    for x0, y0, r0 in ((1.01, 0.03, 0.055), (2.69, 0.10, 0.050)):
        caps = np.maximum(caps, line(np.hypot(np.abs(x) - x0, y - y0) - r0, 0.004))
    caps = np.where(ply_wing & (nz > 0.5), caps, 0.0)
    base = base * (1.0 - 0.24 * joints[..., None] - 0.22 * caps[..., None])

    # Wing-root walkway wear (port side where pilot climbs aboard), worn thin towards its edges
    walk = np.where(ply_wing & (nz > 0.55), 1.0, 0.0) * (
        ramp(-1.15, -0.85, x) * ramp(-0.50, -0.68, x) * ramp(-1.10, -0.70, y) * ramp(0.30, -0.10, y))
    base = over(base, COL_WALK_WEAR, 0.16 * walk)

    # Soot from the four outlets of each bank, carried aft and spreading as it goes (outlets at z 0.2055)
    run = np.clip((2.10 - y) / 2.60, 0.0, 1.0)
    width = 0.034 + 0.060 * run
    soot = np.where((tag == 0) & (np.abs(nx) > 0.30), 1.0, 0.0) * np.exp(-(((z - 0.20 + 0.03 * run) / width) ** 2))
    soot_a = 0.50 * soot * ramp(2.12, 1.70, y) * ramp(-0.75, 0.85, y)
    base = over(base, COL_SOOT, soot_a)

    # 6. Ambient Occlusion & Height-derived Tangent-Space Normal Map + ORM
    ao_path = cache / "ao_raw.png"
    if ao_path.exists():
        ao_im = Image.open(ao_path).convert("L").resize((w, h), Image.BILINEAR)
        ao = np.asarray(ao_im, dtype=np.float32) / 255.0
    else:
        ao = np.ones((h, w), dtype=np.float32)
    ao = np.clip(0.38 + 0.62 * ao, 0.0, 1.0)
    base = np.clip(base * (0.78 + 0.22 * ao[..., None]), 0.0, 1.0)

    height = np.zeros((h, w), dtype=np.float32)
    height -= 0.14 * joints + 0.12 * caps
    height += 0.055 * stringer + 0.050 * ctrl_rib
    dx_h = np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    dy_h = np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    strength = 1.5
    nnx = -dx_h * strength
    nny = dy_h * strength
    nnz = np.ones_like(nnx)
    inv_l = 1.0 / np.sqrt(nnx * nnx + nny * nny + nnz * nnz + 1e-8)
    normal_rgb = np.stack([nnx * inv_l * 0.5 + 0.5, nny * inv_l * 0.5 + 0.5, nnz * inv_l * 0.5 + 0.5], axis=-1)
    normal_rgb = np.where(valid[..., None], normal_rgb, np.array([0.5, 0.5, 1.0], dtype=np.float32))

    # ORM: R=AO, G=Roughness, B=Metallic. One matt distemper-like finish all over: a step in roughness
    # between the metal and the fabric part drew a hard vertical edge at the fuselage joint.
    rough = np.full((h, w), 0.60, dtype=np.float32)
    rough = np.where(is_spin, 0.52, rough)
    rough = np.where(ctrl_fab, 0.66, rough)
    rough = rough + 0.05 * np.where(rear_fab, ramp(-1.35, -2.10, y), 0.0)
    rough = rough + (0.86 - rough) * np.clip(soot_a * 1.8, 0.0, 1.0)
    rough = np.where((tag == 4) & (y >= -0.71), 0.48, rough).astype(np.float32)
    metal = np.full((h, w), 0.03, dtype=np.float32)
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
