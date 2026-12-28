#!/usr/bin/env python3
"""Procedural 4K PBR paint synthesizer for the Petlyakov Pe-2FT (`pe2`).

1944 VVS Guards Bomber Aviation Regiment (125th Guards BAP, 1st Baltic Front)
NKAP three-tone disruptive bomber scheme:
  - Upper surfaces: AMT-4 Camouflage Green, AMT-12 Dark Grey, and AMT-6 Black
    soft-sprayed disruptive pattern over all-metal stressed-skin duralumin.
  - Lower surfaces: AMT-7 Light Blue undersides & lower fuselage flanks.
  - National insignia: crisp 1943–45 NKAP 5-pointed VVS Red Stars with white
    inner border and thin red outer outline on upper/lower wings, rear fuselage
    sides, and outer faces of both twin endplate vertical fins.
  - Tactical markings: bold white Soviet stencil tactical number "24" readable
    left-to-right on BOTH port and starboard fuselage sides, subtle inner-wing
    radiator-outlet louvres & light crew-step wear, recessed panel lines & rivet rows,
    and twin Klimov VK-105PF exhaust soot streaks along both sides of each nacelle.

100% original Iron Skies artwork (Protected — ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# Historical NKAP 1943–44 VVS paint palette (linear-calibrated sRGB values)
COL_AMT4_GREEN = np.array([74, 94, 56], dtype=np.float32) / 255.0
COL_AMT12_DGREY = np.array([74, 80, 84], dtype=np.float32) / 255.0
COL_AMT6_BLACK = np.array([38, 40, 42], dtype=np.float32) / 255.0
COL_AMT7_BLUE = np.array([116, 156, 182], dtype=np.float32) / 255.0
COL_VVS_RED = np.array([176, 36, 32], dtype=np.float32) / 255.0
COL_VVS_WHITE = np.array([224, 222, 214], dtype=np.float32) / 255.0
COL_EXHAUST_SOOT = np.array([24, 22, 20], dtype=np.float32) / 255.0
COL_EXHAUST_CORE = np.array([72, 64, 56], dtype=np.float32) / 255.0
COL_CODE_OUTLINE = np.array([34, 38, 34], dtype=np.float32) / 255.0

# Bold angular Soviet VVS tactical stencil numerals (normalized [0..1] box, y=0 top -> y=1 bottom)
GLYPHS: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {
    "2": [
        ((0.12, 0.22), (0.30, 0.04)),
        ((0.30, 0.04), (0.72, 0.04)),
        ((0.72, 0.04), (0.88, 0.20)),
        ((0.88, 0.20), (0.88, 0.36)),
        ((0.88, 0.36), (0.14, 0.94)),
        ((0.14, 0.94), (0.90, 0.94)),
    ],
    "4": [
        ((0.72, 0.96), (0.72, 0.04)),
        ((0.72, 0.04), (0.12, 0.64)),
        ((0.12, 0.64), (0.90, 0.64)),
    ],
}


def draw_text_mask(text: str, w: int = 384, h: int = 224, stroke: int = 28) -> np.ndarray:
    img = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(img)
    gw = (w - 32) / max(len(text), 1)
    for i, ch in enumerate(text):
        x0 = 16 + i * gw + gw * 0.07
        cw = gw * 0.86
        for (ax, ay), (bx, by) in GLYPHS.get(ch, []):
            dr.line(
                [(x0 + ax * cw, 18 + ay * (h - 36)), (x0 + bx * cw, 18 + by * (h - 36))],
                fill=255,
                width=stroke,
                joint="curve",
            )
            # Round end caps
            r = stroke * 0.45
            for px, py in ((x0 + ax * cw, 18 + ay * (h - 36)), (x0 + bx * cw, 18 + by * (h - 36))):
                dr.ellipse((px - r, py - r, px + r, py + r), fill=255)
    return np.asarray(img, dtype=np.float32) / 255.0


def sample_mask(mask: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    h, w = mask.shape
    ix = np.clip((u * (w - 1)).astype(np.int32), 0, w - 1)
    iy = np.clip((v * (h - 1)).astype(np.int32), 0, h - 1)
    inside = (u >= 0.0) & (u <= 1.0) & (v >= 0.0) & (v <= 1.0)
    return np.where(inside, mask[iy, ix], 0.0)


def star5_radius_ratio(du: np.ndarray, dv: np.ndarray) -> np.ndarray:
    """Normalized radial distance for an upright 5-pointed star (top point along +v).

    Returns values <= 1.0 inside a unit-radius regular 5-pointed star (inner/outer
    radius ratio = sin(18 deg) / sin(54 deg) = 0.381966).
    """
    r = np.hypot(du, dv)
    # Angle measured clockwise from +v axis (0 at top point)
    ang = np.arctan2(du, dv)
    sector = 2.0 * math.pi / 5.0
    a = np.abs(((ang + 0.5 * sector) % sector) - 0.5 * sector)  # [0, pi/5]
    # Edge from outer vertex (1, 0) to inner vertex (r_in * cos(pi/5), r_in * sin(pi/5))
    r_in = 0.38196601125
    x0, y0 = 1.0, 0.0
    x1, y1 = r_in * math.cos(math.pi / 5.0), r_in * math.sin(math.pi / 5.0)
    # Outward edge normal
    ex, ey = x1 - x0, y1 - y0
    nx, ny = ey, -ex
    ln = math.hypot(nx, ny)
    nx, ny = nx / ln, ny / ln
    # Star boundary distance along angle a: r_bound(a) = (x0*nx + y0*ny) / (cos(a)*nx + sin(a)*ny)
    denom = np.maximum(1e-5, np.cos(a) * nx + np.sin(a) * ny)
    r_bound = (x0 * nx + y0 * ny) / denom
    return r / r_bound


def paint_vvs_star(
    base: np.ndarray,
    mask: np.ndarray,
    du: np.ndarray,
    dv: np.ndarray,
    radius: float,
) -> np.ndarray:
    """Apply crisp 1943–45 NKAP red star with white inner ring and thin red outer border."""
    sr = star5_radius_ratio(du / radius, dv / radius)
    # Thin outer red outline (0.94..1.00), crisp white border (0.81..0.94), crimson star (<=0.81)
    in_outer = mask & (sr <= 1.00)
    in_white = mask & (sr <= 0.935)
    in_red = mask & (sr <= 0.805)
    out = np.where(in_outer[..., None], COL_VVS_RED, base)
    out = np.where(in_white[..., None], COL_VVS_WHITE, out)
    out = np.where(in_red[..., None], COL_VVS_RED, out)
    return out


def smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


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

    # 1. Historical 1943–44 VVS 3-tone NKAP disruptive bomber camouflage (AMT-4 / AMT-12 / AMT-6)
    #    over AMT-7 Light Blue undersides with soft feathered spray-gun edges.
    w1 = (
        np.sin(y * 0.62 + x * 0.44 + 0.4)
        + 0.48 * np.cos(x * 0.72 - y * 0.36 + 1.1)
        + 0.22 * np.sin((x + y) * 1.15)
    )
    w2 = (
        np.cos(y * 0.54 - x * 0.58 - 0.6)
        + 0.42 * np.sin(x * 0.48 + y * 0.45 + 0.8)
    )
    # Base green, soft dark-grey bands, soft black disruptive patches
    t_grey = smoothstep(-0.18, 0.14, w1)
    t_blk = smoothstep(0.42, 0.70, w2)
    upper = COL_AMT4_GREEN * (1.0 - t_grey[..., None]) + COL_AMT12_DGREY * t_grey[..., None]
    upper = upper * (1.0 - t_blk[..., None]) + COL_AMT6_BLACK * t_blk[..., None]

    # Soft wavy fuselage flank demarcation between upper camo and AMT-7 Light Blue underside
    demarc_z = -0.14 + 0.08 * np.sin(y * 0.85)
    t_fuse_up = smoothstep(-0.08, 0.12, z - demarc_z)
    t_wing_up = smoothstep(-0.12, 0.15, nz)
    t_nac_up = smoothstep(-0.07, 0.09, z - (-0.50 + 0.05 * np.sin(y * 1.1)))
    t_up = np.where(
        tag == 0,
        t_fuse_up,
        np.where(
            tag == 7,
            1.0,  # Twin endplate fins are full upper camo on both faces
            np.where(tag == 5, np.maximum(t_nac_up, smoothstep(0.15, 0.45, nz)), t_wing_up),
        ),
    ).astype(np.float32)

    base = COL_AMT7_BLUE * (1.0 - t_up[..., None]) + upper * t_up[..., None]

    # 2. All-metal Pe-2 stressed-skin panel lines, flush rivet lines, and subtle duralumin tonal variation
    #    Panel grid spacings tuned to Pe-2 fuselage frames (~0.55 m) and wing ribs (~0.62 m)
    fuse_frame = np.exp(-((np.sin(y * math.pi / 0.56) / 0.022) ** 2))
    fuse_str = np.exp(-((np.sin(np.arctan2(z - 0.05, x) * 6.0) / 0.028) ** 2))
    wing_rib = np.exp(-((np.sin(x * math.pi / 0.64) / 0.020) ** 2))
    wing_spar = np.exp(-((np.sin(y * math.pi / 0.72) / 0.024) ** 2))
    nac_frame = np.exp(-((np.sin(y * math.pi / 0.52) / 0.025) ** 2))
    nac_long = np.exp(-((np.sin(np.arctan2(z + 0.25, np.abs(x) - 2.28) * 4.0) / 0.032) ** 2))

    seam_fuse = np.maximum(fuse_frame, fuse_str * 0.70)
    seam_wing = np.maximum(wing_rib, wing_spar * 0.78)
    seam_nac = np.maximum(nac_frame, nac_long * 0.75)
    # Endplates: metal fin with one spar line and ribs, fabric rudder with close ribs
    fin_metal = np.maximum(np.exp(-(((y + 6.73) / 0.006) ** 2)), np.exp(-((np.sin((z - 0.10) * math.pi / 0.26) / 0.028) ** 2)) * 0.7)
    fin_fabric = np.exp(-((np.sin((z - 0.10) * math.pi / 0.155) / 0.060) ** 2)) * 0.6
    seam_fin = np.where(y > -7.225, fin_metal, fin_fabric)
    seam = np.where(
        tag == 0,
        seam_fuse,
        np.where(tag == 7, seam_fin, np.where(tag == 5, seam_nac, seam_wing)),
    ).astype(np.float32)
    seam = np.where(valid, seam, 0.0).astype(np.float32)

    # Subtle per-panel sheet-metal tonal variation (duralumin oil-canning & repaint differences)
    px_id = np.floor(x / 0.64)
    py_id = np.floor(y / 0.56)
    panel_hash = np.sin(px_id * 12.9898 + py_id * 78.233) * 43758.5453
    panel_var = (panel_hash - np.floor(panel_hash) - 0.5) * 0.055
    # Fine surface weathering / brush-spray grain
    grain = (
        np.sin(x * 19.3 + y * 23.7) * np.cos(y * 31.1 - z * 17.9) * 0.020
        + np.sin(x * 47.0 - z * 41.0) * 0.012
    )
    base = np.clip(base * (1.0 + panel_var[..., None] + grain[..., None] - 0.17 * seam[..., None]), 0.0, 1.0)

    # 3. Inner-wing details (Spec 0138 P2): real Pe-2FT photos (Warsaw museum MWP 01/02)
    #    have continuous upper camouflage across the inner wings with NO painted black walkway
    #    rectangles — only subtle crew-step scuffing near the fuselage root and flush recessed
    #    wing-radiator exhaust louvre slots inboard of each nacelle.
    on_root_step = (
        (tag == 1)
        & (nz > 0.55)
        & (np.abs(x) > 0.72)
        & (np.abs(x) < 1.18)
        & (y > -1.20)
        & (y < -0.35)
    )
    step_scuff = np.where(
        on_root_step,
        0.055 * smoothstep(1.18, 0.85, np.abs(x)) * (0.5 + 0.5 * np.sin(x * 17.0 + y * 13.0)),
        0.0,
    ).astype(np.float32)
    base = np.clip(base * (1.0 - step_scuff[..., None]) + np.array([0.34, 0.35, 0.33], dtype=np.float32) * step_scuff[..., None], 0.0, 1.0)
    # Subtle recessed flush radiator-outlet gill louvres on upper inner wing (|X| in [1.18, 1.56], Y in [-0.18, +0.20])
    on_rad_louver = (
        (tag == 1)
        & (nz > 0.55)
        & (np.abs(x) > 1.18)
        & (np.abs(x) < 1.56)
        & (y > -0.18)
        & (y < 0.20)
    )
    louver_slat = np.where(on_rad_louver, np.exp(-((np.sin((y + 0.18) * math.pi / 0.075) / 0.22) ** 2)), 0.0).astype(np.float32)
    base = np.clip(base * (1.0 - 0.32 * louver_slat[..., None]), 0.0, 1.0)
    seam = np.maximum(seam, 0.65 * louver_slat).astype(np.float32)

    # 4. Twin Klimov VK-105PF exhaust soot streaks on BOTH inboard & outboard nacelle flanks
    #    Exhaust stubs sit at Y in [1.42, 2.37], Z = -0.075 (spec 0119); the streak spreads and fades aft
    soot_y = np.clip((2.35 - y) / 3.00, 0.0, 1.0)
    soot_band_z = np.exp(-(((z - (-0.075 + 0.10 * soot_y)) / (0.075 + 0.17 * soot_y)) ** 2))
    on_nac_flank = (tag == 5) & (y < 2.45) & (y > -1.60) & (np.abs(nx) > 0.35)
    soot_start = smoothstep(2.42, 2.10, y)
    soot_w = np.where(on_nac_flank, 0.70 * soot_band_z * np.exp(-soot_y * 1.15) * soot_start, 0.0)
    # Lighter lead-grey exhaust core right aft of stubs
    core_w = np.where(on_nac_flank, 0.30 * np.exp(-(((z + 0.075) / 0.05) ** 2)) * np.exp(-soot_y * 2.8) * soot_start, 0.0)
    base = base * (1.0 - soot_w[..., None]) + COL_EXHAUST_SOOT * soot_w[..., None]
    base = base * (1.0 - core_w[..., None]) + COL_EXHAUST_CORE * core_w[..., None]

    # Subtle soot wash over upper wing root directly behind nacelle exhausts
    wing_soot_x = np.exp(-(((np.abs(x) - 2.84) / 0.26) ** 2)) + np.exp(-(((np.abs(x) - 1.72) / 0.26) ** 2))
    wing_soot_y = np.clip((1.05 - y) / 2.60, 0.0, 1.0)
    on_wing_soot = (tag == 1) & (nz > 0.40) & (y < 1.05) & (y > -1.80)
    wsoot_w = np.where(on_wing_soot, 0.26 * np.minimum(1.0, wing_soot_x) * (1.0 - wing_soot_y), 0.0)
    base = base * (1.0 - wsoot_w[..., None]) + COL_EXHAUST_SOOT * wsoot_w[..., None]

    # 6. National Insignia — 1943–45 NKAP 5-pointed VVS Red Stars (white + thin red border)
    # 6a. Wings (upper AND lower outer wing panels, forward of aileron hinge, point forward +Y)
    on_wing_top = (tag == 1) & (nz > 0.45) & (np.abs(x) > 4.6) & (np.abs(x) < 7.8)
    on_wing_bot = (tag == 1) & (nz < -0.45) & (np.abs(x) > 4.6) & (np.abs(x) < 7.8)
    base = paint_vvs_star(base, on_wing_top, np.abs(x) - 6.15, y - (-0.08), radius=0.52)
    base = paint_vvs_star(base, on_wing_bot, np.abs(x) - 6.15, y - (-0.08), radius=0.56)

    # 6b. Rear fuselage sides (port & starboard, aft of tactical number, clear of tailplane LE)
    on_fside = (tag == 0) & (np.abs(nx) > 0.50)
    base = paint_vvs_star(base, on_fside, y - (-5.20), z - 0.16, radius=0.33)

    # 6c. Twin endplate vertical fins (BOTH outer faces, across fin and rudder as on the period photographs)
    on_fin_outer = (tag == 7) & (np.abs(nx) > 0.45) & ((x * nx) > 0.0)
    base = paint_vvs_star(base, on_fin_outer, y - (-7.08), z - 0.80, radius=0.42)

    # 7. White Tactical Number "24" on BOTH fuselage sides (readable left-to-right on BOTH sides!)
    #    Placed cleanly between aft oval gunner window (Y=-3.55..-3.01) and fuselage star (Y=-5.53..-4.87):
    #    Y in [-4.68, -3.76], Z in [-0.08, +0.46]
    m_num = draw_text_mask("24", 384, 224, stroke=30)
    m_num_out = draw_text_mask("24", 384, 224, stroke=40)
    y_fwd, y_aft = -3.78, -4.68
    z_top, z_bot = 0.46, -0.06
    v_c = (z_top - z) / (z_top - z_bot)
    # Port side (nx < -0.50): nose (+Y) is left, tail (-Y) is right -> u increases from y_fwd to y_aft
    port_m = on_fside & (nx < -0.50)
    u_port = (y_fwd - y) / (y_fwd - y_aft)
    # Starboard side (nx > +0.50): tail (-Y) is left, nose (+Y) is right -> u increases from y_aft to y_fwd
    stbd_m = on_fside & (nx > 0.50)
    u_stbd = (y - y_aft) / (y_fwd - y_aft)

    out_hit = (port_m & (sample_mask(m_num_out, u_port, v_c) > 0.4)) | (stbd_m & (sample_mask(m_num_out, u_stbd, v_c) > 0.4))
    num_hit = (port_m & (sample_mask(m_num, u_port, v_c) > 0.4)) | (stbd_m & (sample_mask(m_num, u_stbd, v_c) > 0.4))
    base = np.where(out_hit[..., None], COL_CODE_OUTLINE, base)
    base = np.where(num_hit[..., None], COL_VVS_WHITE, base)

    # 8. Ambient occlusion modulation (Cycles AO baked at 1024+)
    ao_path = cache / "ao_raw.png"
    ao = (
        np.asarray(Image.open(ao_path).convert("L").resize((w, h), Image.BILINEAR), dtype=np.float32) / 255.0
        if ao_path.exists()
        else np.ones((h, w), dtype=np.float32)
    )
    ao = np.clip(0.36 + 0.64 * ao, 0.0, 1.0)
    base = np.clip(base * (0.76 + 0.24 * ao[..., None]), 0.0, 1.0)

    # 9. Normal map: recessed stressed-skin aluminum panel seams + faint rivet dimples
    rivet = (
        np.exp(-((np.sin(y * math.pi / 0.08) / 0.14) ** 2))
        * np.exp(-((np.sin(x * math.pi / 0.08) / 0.14) ** 2))
        * np.clip(seam * 3.0, 0.0, 1.0)
    )
    height = -seam * 0.22 - rivet * 0.06 + panel_var * 0.30
    dx_h = np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    dy_h = np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    nnx, nny, nnz = -dx_h * 1.45, dy_h * 1.45, np.ones_like(dx_h)
    inv_l = 1.0 / np.sqrt(nnx * nnx + nny * nny + nnz * nnz + 1e-8)
    normal_rgb = np.where(
        valid[..., None],
        np.stack([nnx * inv_l * 0.5 + 0.5, nny * inv_l * 0.5 + 0.5, nnz * inv_l * 0.5 + 0.5], -1),
        np.array([0.5, 0.5, 1.0], np.float32),
    )

    # 10. Roughness & Metallic (ORM): semi-matte VVS lacquer over duralumin, matte soot & light root wear
    rough = (0.64 * t_up + 0.58 * (1.0 - t_up)).astype(np.float32)
    rough = np.clip(rough + 0.12 * step_scuff + 0.24 * soot_w + 0.10 * seam, 0.22, 0.96)
    metal = np.clip(0.10 - 0.08 * soot_w + 0.12 * step_scuff, 0.02, 0.82).astype(np.float32)
    orm = np.stack([ao, rough, metal], -1)

    Image.fromarray(np.clip(base * 255.0, 0, 255).astype(np.uint8), "RGB").save(tex_dir / "pe2_paint_albedo.png")
    Image.fromarray(np.clip(normal_rgb * 255.0, 0, 255).astype(np.uint8), "RGB").save(tex_dir / "pe2_camo_normal.png")
    Image.fromarray(np.clip(orm * 255.0, 0, 255).astype(np.uint8), "RGB").resize((w // 2, h // 2), Image.BILINEAR).save(
        tex_dir / "pe2_camo_orm.png"
    )
    Image.fromarray(np.clip(ao * 255.0, 0, 255).astype(np.uint8), "L").resize((w // 2, h // 2), Image.BILINEAR).save(
        tex_dir / "pe2_camo_ao.png"
    )
    print(f"[pe2-skin] wrote {w}x{h} PBR maps to {tex_dir} (valid={int(valid.sum())} px)")


if __name__ == "__main__":
    main()
