#!/usr/bin/env python3
"""Procedural PBR surface & paint synthesizer for the Yakovlev Yak-9D (`yak9`).

Consumes UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`) and
ambient occlusion (`ao_raw.png`) baked by `build_yak9.py` and writes:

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
- Surface realism: metal nose cowling panel seams & Klimov M-105PF 6-stack exhaust
  soot, birch-plywood wing panels, fabric-covered rear fuselage stringer subtle
  scalloping & rib-taped fabric control surfaces.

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


def draw_text_mask(text: str, w: int = 320, h: int = 200, stroke: int = 24) -> np.ndarray:
    img = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(img)
    n = len(text)
    pad = 22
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
    ix = np.clip((u * (w - 1)).astype(np.int32), 0, w - 1)
    iy = np.clip((v * (h - 1)).astype(np.int32), 0, h - 1)
    inside = (u >= 0.0) & (u <= 1.0) & (v >= 0.0) & (v <= 1.0)
    return np.where(inside, mask[iy, ix], 0.0)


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
    base = np.where((mask & (s <= 1.055))[..., None], COL_STAR_RED, base)
    base = np.where((mask & (s <= 1.000))[..., None], COL_STAR_WHITE, base)
    base = np.where((mask & (s <= 0.855))[..., None], COL_STAR_RED, base)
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

    # Demarcation between upper greys and AMT-7 Light Blue underside:
    # On Yak-9D, AMT-7 rides up the lower fuselage flanks (softly feathered around z ~ -0.18 m
    # forward and rising gently along the rear fuselage belly) and covers all lower wings/tailplanes!
    demarc_z = np.where(
        (tag == 0) | (tag == 5),
        -0.14 + 0.04 * np.sin(y * 1.6),
        -0.25,
    )
    is_side_fuse = (tag == 0) | (tag == 5)
    upper_w_fuse = np.clip((z - demarc_z) / 0.14 + 0.5, 0.0, 1.0)
    upper_w_wing = np.clip((nz + 0.18) / 0.28, 0.0, 1.0)
    upper_w = np.where(is_side_fuse, upper_w_fuse, upper_w_wing)[..., None]
    base = COL_AMT7 * (1.0 - upper_w) + upper * upper_w

    # Fin (tag == 7) is always upper camouflage (AMT-11/AMT-12)
    base = np.where((tag == 7)[..., None], upper, base)

    # Gear doors & ventral radiator exit flap (tag == 6): AMT-7 Light Blue underside
    base = np.where((tag == 6)[..., None], COL_AMT7, base)

    # Spinner (tag == 3): AMT-12 Dark Grey base with crisp white front tactical nose band (y > 2.94 m)
    is_spin = tag == 3
    spin_col = np.where((y > 2.94)[..., None], COL_STAR_WHITE, COL_AMT12)
    base = np.where(is_spin[..., None], spin_col, base)

    # Canopy frames (tag == 4): AMT-12 Dark Grey matte framing
    base = np.where((tag == 4)[..., None], COL_AMT12 * 0.92, base)

    # 2. Authentic surface micro-variation:
    #    - Rear fuselage (tag == 5) subtle doped-fabric stringer scalloping
    rear_fab = tag == 5
    theta = np.arctan2(z - 0.10, np.abs(x) + 1e-4)
    stringer = 0.5 + 0.5 * np.cos(theta * 20.0)
    rib_fade = np.clip((-1.35 - y) / 0.55, 0.0, 1.0)
    base = np.where(
        (rear_fab & (rib_fade > 0.1))[..., None],
        base * (0.975 + 0.040 * stringer[..., None]),
        base,
    )

    #    - Fabric control surfaces (tag == 2: ailerons, elevators, rudder) stitched rib tapes
    ctrl_fab = tag == 2
    is_rudder_ctrl = ctrl_fab & (np.abs(x) < 0.20) & (y < -4.40)
    ctrl_rib = np.where(
        is_rudder_ctrl,
        0.5 + 0.5 * np.cos(z * math.tau / 0.140),
        0.5 + 0.5 * np.cos(x * math.tau / 0.145),
    )
    base = np.where(ctrl_fab[..., None], base * (0.965 + 0.045 * ctrl_rib[..., None]), base)

    # 3. 1943-pattern VVS Red Stars (6x total: fuselage L/R, underwings L/R, fin L/R)
    #    a) Fuselage rear sides (port & starboard, y = -2.72 m, z = +0.08 m, radius = 0.30 m)
    on_fside = (tag == 5) & (np.abs(nx) > 0.52)
    base = paint_vvs_star(base, on_fside, y - (-2.72), z - 0.08, radius=0.30)

    #    b) Vertical tail fin (tag == 7, port & starboard, y = -4.45 m, z = +0.96 m, radius = 0.23 m)
    on_fin = (tag == 7) & (np.abs(nx) > 0.45) & (z > 0.55)
    base = paint_vvs_star(base, on_fin, y - (-4.45), z - 0.96, radius=0.23)

    #    c) Underwings ONLY (authentic 1944 VVS: omitted on upper wings!)
    #       Outer wings at |x| = 3.30 m, y = +0.05 m, radius = 0.46 m, apex pointing forward (+Y)
    on_wing_bot = ((tag == 1) | ((tag == 2) & (y > -1.2))) & (nz < -0.45) & (np.abs(x) > 1.8)
    base = paint_vvs_star(base, on_wing_bot, np.abs(x) - 3.30, y - 0.05, radius=0.46)

    # 4. Tactical white "24" with crimson outline forward of the fuselage star (y in [-2.12, -1.46], z in [-0.14, +0.34])
    #    Reads left-to-right cleanly on BOTH port (nx < 0) and starboard (nx > 0) sides!
    m_24_out = draw_text_mask("24", 320, 200, stroke=32)
    m_24_in = draw_text_mask("24", 320, 200, stroke=20)
    v_num = (0.34 - z) / 0.48

    # Port side (-X): looking from port (-X toward +X), nose (+Y) is LEFT, tail (-Y) is RIGHT -> u increases with -Y!
    port_m = on_fside & (nx < -0.52)
    u_24_p = (-1.46 - y) / 0.66
    base = np.where((port_m & (sample_mask(m_24_out, u_24_p, v_num) > 0.4))[..., None], COL_STAR_RED, base)
    base = np.where((port_m & (sample_mask(m_24_in, u_24_p, v_num) > 0.4))[..., None], COL_STAR_WHITE, base)

    # Starboard side (+X): looking from starboard (+X toward -X), tail (-Y) is LEFT, nose (+Y) is RIGHT -> u increases with +Y!
    stbd_m = on_fside & (nx > 0.52)
    u_24_s = (y - (-2.12)) / 0.66
    base = np.where((stbd_m & (sample_mask(m_24_out, u_24_s, v_num) > 0.4))[..., None], COL_STAR_RED, base)
    base = np.where((stbd_m & (sample_mask(m_24_in, u_24_s, v_num) > 0.4))[..., None], COL_STAR_WHITE, base)

    # 5. Metal cowling panel lines, plywood wing-panel seams, wing-root walk wear & Klimov M-105PF exhaust soot
    gx_p = np.abs(np.sin(x * math.pi / 0.68))
    gy_p = np.abs(np.sin(y * math.pi / 0.62))
    metal_cowl = tag == 0
    ply_wing = tag == 1
    seam_cowl = metal_cowl & ((gx_p < 0.022) | (gy_p < 0.022))
    seam_wing = ply_wing & ((gx_p < 0.015) | (gy_p < 0.015))
    base = np.where(seam_cowl[..., None], base * 0.78, base)
    base = np.where(seam_wing[..., None], base * 0.88, base)

    # Wing-root walkway wear (port side where pilot climbs aboard)
    walk = (
        ply_wing
        & (nz > 0.55)
        & (x < -0.55)
        & (x > -1.05)
        & (y > -0.95)
        & (y < 0.15)
    )
    base = np.where(walk[..., None], base * 0.86 + COL_WALK_WEAR * 0.14, base)

    # Klimov M-105PF 6-stack exhaust soot streaking aft along both cowling flanks (stubs at z ~ 0.15 m)
    soot = (
        (tag == 0)
        & (np.abs(nx) > 0.52)
        & (y < 2.05)
        & (y > -0.25)
        & (np.abs(z - 0.16) < 0.16)
    )
    soot_a = np.clip((y - (-0.25)) / 2.30, 0.0, 1.0) * 0.44 * np.exp(-((z - 0.16) / 0.090) ** 2)
    base = np.where(soot[..., None], base * (1.0 - soot_a[..., None]) + COL_SOOT * soot_a[..., None], base)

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
    height = np.where(seam_cowl, -0.38, height)
    height = np.where(seam_wing, -0.20, height)
    height = np.where(rear_fab, 0.24 * stringer * rib_fade, height)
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

    # ORM: R=AO, G=Roughness (fabric ~0.76, plywood ~0.58, metal cowl ~0.48, soot ~0.86), B=Metallic
    rough = np.full((h, w), 0.56, dtype=np.float32)
    rough = np.where(metal_cowl | is_spin, 0.48, rough)
    rough = np.where(ply_wing, 0.58, rough)
    rough = np.where(rear_fab | ctrl_fab, 0.76, rough)
    rough = np.where(soot, 0.86, rough)
    rough = np.where(tag == 4, 0.44, rough)
    metal = np.where(metal_cowl | is_spin, 0.10, 0.03).astype(np.float32)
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
