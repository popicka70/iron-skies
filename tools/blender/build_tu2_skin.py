#!/usr/bin/env python3
"""Procedural 4K PBR paint synthesizer for the Tupolev Tu-2S (`tu2`).

1944–45 VVS Bomber Aviation Division (6th Bomber Aviation Corps / 334th BAD)
late-war NKAP three-tone disruptive bomber scheme:
  - Upper surfaces: AMT-4 Camouflage Green, AMT-12 Dark Grey, and AMT-1 Light
    Brown soft-sprayed disruptive pattern over all-metal stressed-skin duralumin.
  - Lower surfaces: AMT-7 Light Blue undersides & lower fuselage flanks.
  - National insignia: crisp 1943–45 NKAP 5-pointed VVS Red Stars with white
    inner border and thin red outer outline on upper/lower outer wings, rear
    fuselage flanks, and outer faces of both twin endplate vertical fins
    (strictly forward of the vertical rudder hinge).
  - Tactical markings: bold white Soviet stencil tactical number "08" readable
    left-to-right on BOTH port and starboard fuselage sides, wing-root non-slip
    walkways, recessed panel seams & flush rivets, subtle leading-edge chipping,
    and twin Shvetsov ASh-82FN radial exhaust soot streaks along both sides of
    each engine nacelle.

100% original Iron Skies artwork (Protected — ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# Historical 1943–45 NKAP VVS 3-tone bomber palette (linear-calibrated sRGB)
COL_AMT4_GREEN = np.array([76, 96, 56], dtype=np.float32) / 255.0
COL_AMT12_DGREY = np.array([72, 78, 82], dtype=np.float32) / 255.0
COL_AMT1_LBROWN = np.array([134, 114, 84], dtype=np.float32) / 255.0
COL_AMT7_BLUE = np.array([116, 156, 184], dtype=np.float32) / 255.0
COL_VVS_RED = np.array([178, 36, 32], dtype=np.float32) / 255.0
COL_VVS_WHITE = np.array([226, 224, 216], dtype=np.float32) / 255.0
COL_WALKWAY = np.array([34, 36, 36], dtype=np.float32) / 255.0
COL_EXHAUST_SOOT = np.array([24, 22, 20], dtype=np.float32) / 255.0
COL_EXHAUST_CORE = np.array([76, 66, 56], dtype=np.float32) / 255.0
COL_ALUMINUM_CHIP = np.array([178, 184, 188], dtype=np.float32) / 255.0
COL_CODE_OUTLINE = np.array([32, 36, 32], dtype=np.float32) / 255.0

# Bold angular Soviet VVS tactical stencil numerals (normalized [0..1] box, y=0 top -> y=1 bottom)
GLYPHS: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {
    "0": [
        ((0.26, 0.05), (0.74, 0.05)),
        ((0.74, 0.05), (0.88, 0.20)),
        ((0.88, 0.20), (0.88, 0.80)),
        ((0.88, 0.80), (0.74, 0.95)),
        ((0.74, 0.95), (0.26, 0.95)),
        ((0.26, 0.95), (0.12, 0.80)),
        ((0.12, 0.80), (0.12, 0.20)),
        ((0.12, 0.20), (0.26, 0.05)),
    ],
    "8": [
        ((0.26, 0.05), (0.74, 0.05)),
        ((0.74, 0.05), (0.86, 0.18)),
        ((0.86, 0.18), (0.86, 0.36)),
        ((0.86, 0.36), (0.74, 0.48)),
        ((0.74, 0.48), (0.26, 0.48)),
        ((0.26, 0.48), (0.14, 0.36)),
        ((0.14, 0.36), (0.14, 0.18)),
        ((0.14, 0.18), (0.26, 0.05)),
        ((0.74, 0.48), (0.89, 0.62)),
        ((0.89, 0.62), (0.89, 0.82)),
        ((0.89, 0.82), (0.74, 0.95)),
        ((0.74, 0.95), (0.26, 0.95)),
        ((0.26, 0.95), (0.11, 0.82)),
        ((0.11, 0.82), (0.11, 0.62)),
        ((0.11, 0.62), (0.26, 0.48)),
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
            p0 = (x0 + ax * cw, 18 + ay * (h - 36))
            p1 = (x0 + bx * cw, 18 + by * (h - 36))
            dr.line([p0, p1], fill=255, width=stroke, joint="curve")
            r = stroke * 0.46
            for px, py in (p0, p1):
                dr.ellipse((px - r, py - r, px + r, py + r), fill=255)
    return np.asarray(img, dtype=np.float32) / 255.0


def sample_mask(mask: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    h, w = mask.shape
    ix = np.clip((u * (w - 1)).astype(np.int32), 0, w - 1)
    iy = np.clip((v * (h - 1)).astype(np.int32), 0, h - 1)
    inside = (u >= 0.0) & (u <= 1.0) & (v >= 0.0) & (v <= 1.0)
    return np.where(inside, mask[iy, ix], 0.0)


def star5_radius_ratio(du: np.ndarray, dv: np.ndarray) -> np.ndarray:
    """Normalized radial distance for an upright 5-pointed star (top point along +v)."""
    r = np.hypot(du, dv)
    ang = np.arctan2(du, dv)
    sector = 2.0 * math.pi / 5.0
    a = np.abs(((ang + 0.5 * sector) % sector) - 0.5 * sector)
    r_in = 0.38196601125
    x0, y0 = 1.0, 0.0
    x1, y1 = r_in * math.cos(math.pi / 5.0), r_in * math.sin(math.pi / 5.0)
    ex, ey = x1 - x0, y1 - y0
    nx, ny = ey, -ex
    ln = math.hypot(nx, ny)
    nx, ny = nx / ln, ny / ln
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
    """Apply crisp 1943–45 NKAP red star with white inner border and thin red outer outline."""
    sr = star5_radius_ratio(du / radius, dv / radius)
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

    # 1. Historical 1944–45 VVS 3-tone NKAP bomber disruptive scheme:
    #    AMT-4 Green / AMT-12 Dark Grey / AMT-1 Light Brown upper over AMT-7 Light Blue undersides.
    w1 = (
        np.sin(y * 0.56 + x * 0.38 + 0.7)
        + 0.45 * np.cos(x * 0.64 - y * 0.32 + 1.3)
        + 0.20 * np.sin((x + y) * 1.05)
    )
    w2 = (
        np.cos(y * 0.48 - x * 0.52 - 0.9)
        + 0.44 * np.sin(x * 0.42 + y * 0.46 + 0.5)
    )
    t_grey = smoothstep(-0.16, 0.16, w1)
    t_brown = smoothstep(0.28, 0.58, w2)
    upper = COL_AMT4_GREEN * (1.0 - t_grey[..., None]) + COL_AMT12_DGREY * t_grey[..., None]
    upper = upper * (1.0 - t_brown[..., None]) + COL_AMT1_LBROWN * t_brown[..., None]

    # Soft wavy fuselage & nacelle flank demarcation between upper camo and AMT-7 Light Blue underside
    demarc_z = -0.18 + 0.08 * np.sin(y * 0.78)
    t_fuse_up = smoothstep(-0.08, 0.12, z - demarc_z)
    t_wing_up = smoothstep(-0.12, 0.15, nz)
    t_nac_up = smoothstep(-0.10, 0.14, z - (-0.28 + 0.05 * np.sin(y * 1.0)))
    t_up = np.where(
        tag == 0,
        t_fuse_up,
        np.where(
            tag == 7,
            1.0,  # Twin endplate vertical fins carry full upper camo on both faces
            np.where(tag == 5, np.maximum(t_nac_up, smoothstep(0.15, 0.45, nz)), t_wing_up),
        ),
    ).astype(np.float32)

    base = COL_AMT7_BLUE * (1.0 - t_up[..., None]) + upper * t_up[..., None]

    # 2. All-metal Tupolev Tu-2S stressed-skin panel seams, flush rivet lines & sheet variation
    fuse_frame = np.exp(-((np.sin(y * math.pi / 0.58) / 0.022) ** 2))
    fuse_str = np.exp(-((np.sin(np.arctan2(z - 0.05, x) * 6.0) / 0.028) ** 2))
    wing_rib = np.exp(-((np.sin(x * math.pi / 0.68) / 0.020) ** 2))
    wing_spar = np.exp(-((np.sin(y * math.pi / 0.78) / 0.024) ** 2))
    nac_frame = np.exp(-((np.sin(y * math.pi / 0.54) / 0.025) ** 2))
    nac_long = np.exp(-((np.sin(np.arctan2(z + 0.11, np.abs(x) - 2.615) * 4.0) / 0.032) ** 2))

    seam_fuse = np.maximum(fuse_frame, fuse_str * 0.70)
    seam_wing = np.maximum(wing_rib, wing_spar * 0.78)
    seam_nac = np.maximum(nac_frame, nac_long * 0.75)
    seam = np.where(
        (tag == 0) | (tag == 7),
        seam_fuse,
        np.where(tag == 5, seam_nac, seam_wing),
    ).astype(np.float32)
    seam = np.where(valid, seam, 0.0).astype(np.float32)

    px_id = np.floor(x / 0.68)
    py_id = np.floor(y / 0.58)
    panel_hash = np.sin(px_id * 12.9898 + py_id * 78.233) * 43758.5453
    panel_var = (panel_hash - np.floor(panel_hash) - 0.5) * 0.055
    grain = (
        np.sin(x * 18.7 + y * 22.9) * np.cos(y * 29.3 - z * 17.3) * 0.020
        + np.sin(x * 45.0 - z * 39.0) * 0.012
    )
    base = np.clip(base * (1.0 + panel_var[..., None] + grain[..., None] - 0.17 * seam[..., None]), 0.0, 1.0)

    # 3. Subtle VVS wing-root crew-step boot scuffing (replaces the old oversized black rectangles — Spec 0138 P2):
    #    Keeps authentic AMT-4/AMT-12/AMT-1 upper camouflage continuous across the inner wing panels with only
    #    soft weathered scuffing & thin muted stencil border along the narrow fuselage-side step strip.
    walk_x = smoothstep(0.60, 0.66, np.abs(x)) * smoothstep(1.00, 0.92, np.abs(x))
    walk_y = smoothstep(-1.55, -1.42, y) * smoothstep(0.10, -0.02, y)
    scuff_n = 0.55 + 0.45 * np.sin(x * 19.0 + y * 13.0) * np.cos(y * 23.0 - x * 11.0)
    on_walkway = (tag == 1) & (nz > 0.55) & (walk_x * walk_y > 0.05)
    walk_w = np.where((tag == 1) & (nz > 0.55), walk_x * walk_y * scuff_n * 0.28, 0.0).astype(np.float32)
    base = base * (1.0 - walk_w[..., None]) + COL_WALKWAY * walk_w[..., None]
    # Thin muted dark stencil border along the inner wing-root walkway perimeter
    b_x = ((np.abs(np.abs(x) - 0.96) < 0.012) & (y > -1.48) & (y < 0.04))
    b_y = (((np.abs(y - (-1.48)) < 0.012) | (np.abs(y - 0.04) < 0.012)) & (np.abs(x) > 0.62) & (np.abs(x) < 0.97))
    walk_border = (tag == 1) & (nz > 0.55) & (b_x | b_y)
    base = np.where(walk_border[..., None], base * 0.62 + COL_CODE_OUTLINE * 0.38, base)

    # 4. Twin Shvetsov ASh-82FN 14-cylinder radial exhaust soot streaks along BOTH flanks of each nacelle
    #    Radial exhaust ports exit at Y ~ +1.85..+2.10, Z ~ -0.06, |X| ~ 3.28 (outboard) & 1.95 (inboard)
    soot_y = np.clip((2.05 - y) / 4.20, 0.0, 1.0)
    soot_band_z = np.exp(-(((z - (-0.08 - 0.06 * soot_y)) / (0.18 + 0.16 * soot_y)) ** 2))
    on_nac_flank = (tag == 5) & (y < 2.15) & (y > -2.95) & (np.abs(nx) > 0.30)
    soot_w = np.where(on_nac_flank, 0.76 * soot_band_z * np.exp(-soot_y * 1.10) * smoothstep(2.15, 1.80, y), 0.0)
    core_w = np.where(
        on_nac_flank,
        0.38 * np.exp(-(((z - (-0.08)) / 0.08) ** 2)) * np.exp(-soot_y * 2.5) * smoothstep(2.12, 1.80, y),
        0.0,
    )
    base = base * (1.0 - soot_w[..., None]) + COL_EXHAUST_SOOT * soot_w[..., None]
    base = base * (1.0 - core_w[..., None]) + COL_EXHAUST_CORE * core_w[..., None]

    # Subtle radial exhaust wash across upper wing directly behind both nacelles
    wing_soot_x = np.exp(-(((np.abs(x) - 3.30) / 0.38) ** 2)) + np.exp(-(((np.abs(x) - 1.92) / 0.34) ** 2))
    wing_soot_y = np.clip((0.95 - y) / 3.20, 0.0, 1.0)
    on_wing_soot = (tag == 1) & (nz > 0.38) & (y < 0.95) & (y > -2.55)
    wsoot_w = np.where(on_wing_soot, 0.28 * np.minimum(1.0, wing_soot_x) * (1.0 - wing_soot_y), 0.0)
    base = base * (1.0 - wsoot_w[..., None]) + COL_EXHAUST_SOOT * wsoot_w[..., None]

    # 5. Subtle leading-edge paint chipping (duralumin flecks on wing & fin leading edges)
    le_wing = (tag == 1) & (ny > 0.68) & (np.abs(x) > 0.80)
    le_fin = (tag == 7) & (ny > 0.65)
    chip_noise = np.sin(x * 43.0 + y * 57.0) * np.cos(z * 61.0 - x * 29.0)
    chip_w = np.where((le_wing | le_fin) & (chip_noise > 0.58), 0.45, 0.0).astype(np.float32)
    base = base * (1.0 - chip_w[..., None]) + COL_ALUMINUM_CHIP * chip_w[..., None]

    # 6. National Insignia — 1943–45 NKAP 5-pointed VVS Red Stars (white + thin red border)
    # 6a. Outer wings (upper AND lower panels, forward of aileron hinge, top point forward +Y)
    on_wing_top = (tag == 1) & (nz > 0.45) & (np.abs(x) > 5.2) & (np.abs(x) < 8.6)
    on_wing_bot = (tag == 1) & (nz < -0.45) & (np.abs(x) > 5.2) & (np.abs(x) < 8.6)
    base = paint_vvs_star(base, on_wing_top, np.abs(x) - 6.85, y - (-0.30), radius=0.58)
    base = paint_vvs_star(base, on_wing_bot, np.abs(x) - 6.85, y - (-0.30), radius=0.62)

    # 6b. Rear fuselage flanks (clear of tactical "08" at Y=-4.25..-3.25 AND oval waist window at Y=-6.71..-6.39)
    on_fside = (tag == 0) & (np.abs(nx) > 0.50)
    base = paint_vvs_star(base, on_fside, y - (-5.38), z - 0.06, radius=0.36)

    # 6c. Twin endplate vertical fins (BOTH outer faces, strictly forward of rudder hinge Y=-8.26, synced to lowered Z_top=1.85 m!)
    on_fin_outer = (tag == 7) & (np.abs(nx) > 0.45) & ((x * nx) > 0.0) & (y > -8.24)
    base = paint_vvs_star(base, on_fin_outer, y - (-7.76), z - 0.95, radius=0.24)

    # 7. White Tactical Number "08" on BOTH fuselage flanks (readable left-to-right on BOTH sides!)
    #    Cleanly aft of wing trailing edge (Y=-2.70) and forward of rear fuselage star (Y=-5.74..-5.02):
    #    Y in [-4.30, -3.22], Z in [-0.18, +0.34]
    m_num = draw_text_mask("08", 384, 224, stroke=30)
    m_num_out = draw_text_mask("08", 384, 224, stroke=40)
    y_fwd, y_aft = -3.22, -4.30
    z_top, z_bot = 0.34, -0.18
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

    # 9. Normal map: recessed stressed-skin aluminum panel seams + subtle rivet dimples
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

    # 10. Roughness & Metallic (ORM): semi-matte VVS lacquer over duralumin, matte soot & walkways, shiny chipped edges
    rough = (0.64 * t_up + 0.58 * (1.0 - t_up)).astype(np.float32)
    rough = np.where(on_walkway, 0.90, rough)
    rough = np.clip(rough + 0.24 * soot_w + 0.10 * seam - 0.34 * chip_w, 0.22, 0.96)
    metal = np.clip(0.10 + 0.65 * chip_w - 0.08 * soot_w, 0.02, 0.82).astype(np.float32)
    metal = np.where(on_walkway, 0.02, metal)
    orm = np.stack([ao, rough, metal], -1)

    Image.fromarray(np.clip(base * 255.0, 0, 255).astype(np.uint8), "RGB").save(tex_dir / "tu2_paint_albedo.png")
    Image.fromarray(np.clip(normal_rgb * 255.0, 0, 255).astype(np.uint8), "RGB").save(tex_dir / "tu2_camo_normal.png")
    Image.fromarray(np.clip(orm * 255.0, 0, 255).astype(np.uint8), "RGB").resize((w // 2, h // 2), Image.BILINEAR).save(
        tex_dir / "tu2_camo_orm.png"
    )
    Image.fromarray(np.clip(ao * 255.0, 0, 255).astype(np.uint8), "L").resize((w // 2, h // 2), Image.BILINEAR).save(
        tex_dir / "tu2_camo_ao.png"
    )
    print(f"[tu2-skin] wrote {w}x{h} PBR maps to {tex_dir} (valid={int(valid.sum())} px)")


if __name__ == "__main__":
    main()
