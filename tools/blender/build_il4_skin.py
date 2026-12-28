#!/usr/bin/env python3
"""Procedural 4K PBR paint synthesizer for the Ilyushin Il-4 (DB-3F) (`il4`).

1943-44 VVS ADD (Aviatsiya Dal'nego Deystviya — Long-Range Aviation) tactical
night/medium bomber scheme:
  - Upper surfaces: NKAP AMT-4 Camouflage Green and AMT-6 Matte Black broad
    soft-sprayed disruptive camouflage over all-metal stressed-skin duralumin.
  - Lower surfaces: AMT-7 Light Blue undersides & lower fuselage flanks with a
    soft feathered wave demarcation along the fuselage sides.
  - National insignia: crisp 1943-45 NKAP 5-pointed VVS Red Stars with white
    inner border and thin red outer outline on upper & lower outer wings,
    rear fuselage flanks, and both faces of the tall single vertical fin
    (strictly forward of the rudder hinge line at Y = -8.45 m).
  - Tactical markings: bold white Soviet VVS stencil tactical number "15"
    readable LEFT-TO-RIGHT on BOTH port and starboard fuselage flanks.
  - Surface realism: stretched-skin duralumin panel lines, flush rivet rows,
    internal belly bomb-bay door seam outlines, inboard wing-root non-slip
    walkways, warm-charcoal Tumansky M-88B radial exhaust soot streaks on all
    four nacelle flanks and wing roots, subtle leading-edge & cowling aluminum
    chipping, and Cycles ambient occlusion modulation.

100% original Iron Skies artwork (Protected — ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# Historical 1943-44 VVS ADD NKAP paint palette (sRGB linear-calibrated)
COL_AMT4_GREEN = np.array([72, 92, 54], dtype=np.float32) / 255.0
COL_AMT6_BLACK = np.array([36, 38, 40], dtype=np.float32) / 255.0
COL_AMT7_BLUE = np.array([114, 154, 180], dtype=np.float32) / 255.0
COL_VVS_RED = np.array([178, 34, 30], dtype=np.float32) / 255.0
COL_VVS_WHITE = np.array([226, 224, 214], dtype=np.float32) / 255.0
COL_WALKWAY = np.array([34, 36, 36], dtype=np.float32) / 255.0
COL_EXHAUST_SOOT = np.array([22, 20, 18], dtype=np.float32) / 255.0
COL_EXHAUST_CORE = np.array([76, 66, 54], dtype=np.float32) / 255.0
COL_ALUMINUM_CHIP = np.array([178, 184, 188], dtype=np.float32) / 255.0
COL_CODE_OUTLINE = np.array([30, 34, 30], dtype=np.float32) / 255.0

# Bold angular Soviet VVS tactical stencil numerals (normalized [0..1] box, y=0 top -> y=1 bottom)
GLYPHS: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {
    "1": [
        ((0.28, 0.24), (0.56, 0.04)),
        ((0.56, 0.04), (0.56, 0.94)),
        ((0.30, 0.94), (0.80, 0.94)),
    ],
    "5": [
        ((0.86, 0.04), (0.18, 0.04)),
        ((0.18, 0.04), (0.14, 0.44)),
        ((0.14, 0.44), (0.70, 0.44)),
        ((0.70, 0.44), (0.88, 0.58)),
        ((0.88, 0.58), (0.88, 0.80)),
        ((0.88, 0.80), (0.70, 0.94)),
        ((0.70, 0.94), (0.16, 0.94)),
        ((0.16, 0.94), (0.12, 0.82)),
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
            r = stroke * 0.45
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
    """Apply crisp 1943-45 NKAP red star with white inner border and thin red outer outline."""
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

    # Baked with pos_offset = 20.0 m so wingspan X in [-10.72, +10.72] never clips!
    pos = np.load(cache / "pos.npy")[..., :3].astype(np.float32) - 20.0
    nrm = np.load(cache / "nrm.npy")[..., :3].astype(np.float32) * 2.0 - 1.0
    tag_raw = np.load(cache / "tag.npy")
    if tag_raw.ndim == 3:
        tag_raw = tag_raw[..., 0]
    tag = np.rint(tag_raw.astype(np.float32) * 10.0).astype(np.int32)
    h, w = tag.shape
    valid = np.linalg.norm(nrm, axis=-1) > 0.25

    x, y, z = pos[..., 0], pos[..., 1], pos[..., 2]
    nx, ny, nz = nrm[..., 0], nrm[..., 1], nrm[..., 2]

    # 1. Historical 1943-44 VVS ADD two-tone NKAP disruptive bomber camo:
    #    AMT-4 Green base with sweeping AMT-6 Black soft-sprayed night-camo bands
    #    over AMT-7 Light Blue undersides.
    w_blk = (
        np.sin(y * 0.44 + x * 0.36 + 0.55)
        + 0.52 * np.cos(x * 0.50 - y * 0.32 + 1.25)
        + 0.24 * np.sin((x - y) * 0.78 - 0.4)
    )
    t_blk = smoothstep(0.08, 0.36, w_blk)
    upper = COL_AMT4_GREEN * (1.0 - t_blk[..., None]) + COL_AMT6_BLACK * t_blk[..., None]

    # Soft wavy fuselage flank demarcation between upper camo and AMT-7 Light Blue belly
    demarc_z = -0.06 + 0.09 * np.sin(y * 0.72 + 0.3)
    t_fuse_up = smoothstep(-0.08, 0.12, z - demarc_z)
    t_wing_up = smoothstep(-0.12, 0.16, nz)
    t_nac_up = smoothstep(-0.10, 0.14, z - (-0.42 + 0.05 * np.sin(y * 0.95)))
    t_up = np.where(
        tag == 0,
        t_fuse_up,
        np.where(
            tag == 7,
            1.0,  # Tall single vertical fin & rudder are full upper camo
            np.where(tag == 5, np.maximum(t_nac_up, smoothstep(0.15, 0.45, nz)), t_wing_up),
        ),
    ).astype(np.float32)

    base = COL_AMT7_BLUE * (1.0 - t_up[..., None]) + upper * t_up[..., None]

    # 2. All-metal Il-4 stressed-skin panel lines, flush rivets & bomb-bay door seam lines
    fuse_frame = np.exp(-((np.sin(y * math.pi / 0.62) / 0.022) ** 2))
    fuse_str = np.exp(-((np.sin(np.arctan2(z - 0.30, x) * 6.0) / 0.028) ** 2))
    wing_rib = np.exp(-((np.sin(x * math.pi / 0.74) / 0.020) ** 2))
    wing_spar = np.exp(-((np.sin(y * math.pi / 0.82) / 0.024) ** 2))
    nac_frame = np.exp(-((np.sin(y * math.pi / 0.54) / 0.024) ** 2))
    nac_long = np.exp(-((np.sin(np.arctan2(z + 0.30, np.abs(x) - 2.60) * 4.0) / 0.032) ** 2))

    # Crisp belly clamshell bomb-bay door seam lines (Y in [-1.45, +1.35], |X| <= 0.46, nz < -0.55)
    in_bb_y = (y >= -1.48) & (y <= 1.38)
    in_bb_x = np.abs(x) <= 0.48
    on_belly = (tag == 0) & (nz < -0.55)
    bb_center_seam = on_belly & in_bb_y & (np.abs(x) < 0.014)
    bb_side_seam = on_belly & in_bb_y & (np.abs(np.abs(x) - 0.45) < 0.015)
    bb_end_seam = on_belly & in_bb_x & ((np.abs(y - 1.35) < 0.015) | (np.abs(y + 1.45) < 0.015))
    bb_seam = (bb_center_seam | bb_side_seam | bb_end_seam).astype(np.float32)

    seam_fuse = np.maximum(np.maximum(fuse_frame, fuse_str * 0.70), bb_seam)
    seam_wing = np.maximum(wing_rib, wing_spar * 0.78)
    seam_nac = np.maximum(nac_frame, nac_long * 0.75)
    seam = np.where(
        (tag == 0) | (tag == 7),
        seam_fuse,
        np.where(tag == 5, seam_nac, seam_wing),
    ).astype(np.float32)
    seam = np.where(valid, seam, 0.0).astype(np.float32)

    # Subtle per-panel duralumin sheet-metal tonal variation + spray grain
    px_id = np.floor(x / 0.74)
    py_id = np.floor(y / 0.62)
    panel_hash = np.sin(px_id * 12.9898 + py_id * 78.233) * 43758.5453
    panel_var = (panel_hash - np.floor(panel_hash) - 0.5) * 0.055
    grain = (
        np.sin(x * 17.3 + y * 21.7) * np.cos(y * 29.1 - z * 16.9) * 0.020
        + np.sin(x * 43.0 - z * 37.0) * 0.012
    )
    base = np.clip(base * (1.0 + panel_var[..., None] + grain[..., None] - 0.17 * seam[..., None]), 0.0, 1.0)

    # 3. Wing-root non-slip maintenance walkways (inboard of Tumansky M-88B nacelles at |X|=2.60)
    on_walkway = (
        (tag == 1)
        & (nz > 0.55)
        & (np.abs(x) > 0.86)
        & (np.abs(x) < 1.84)
        & (y > -1.75)
        & (y < 0.40)
    )
    base = np.where(on_walkway[..., None], COL_WALKWAY, base)

    # 4. Twin Tumansky M-88B 14-cyl radial exhaust soot streaks on ALL FOUR nacelle flanks
    #    Side collector exhaust pipes sit at |X| ~ 2.24 (inboard) & 3.26 (outboard), Y in [1.08..1.75], Z ~ -0.64
    soot_y = np.clip((1.65 - y) / 3.40, 0.0, 1.0)
    soot_band_z = np.exp(-(((z - (-0.62 + 0.12 * soot_y)) / (0.18 + 0.18 * soot_y)) ** 2))
    on_nac_flank = (tag == 5) & (y < 1.75) & (y > -2.10) & (np.abs(nx) > 0.30)
    soot_w = np.where(on_nac_flank, 0.76 * soot_band_z * np.exp(-soot_y * 1.05) * smoothstep(1.75, 1.40, y), 0.0)
    core_w = np.where(
        on_nac_flank,
        0.34 * np.exp(-(((z - (-0.64)) / 0.09) ** 2)) * np.exp(-soot_y * 2.6) * smoothstep(1.72, 1.42, y),
        0.0,
    )
    base = base * (1.0 - soot_w[..., None]) + COL_EXHAUST_SOOT * soot_w[..., None]
    base = base * (1.0 - core_w[..., None]) + COL_EXHAUST_CORE * core_w[..., None]

    # Soot wash trailing back across lower & upper wing flanks directly behind the 4 radial exhaust stacks
    wing_soot_x = (
        np.exp(-(((np.abs(x) - 3.15) / 0.34) ** 2))
        + np.exp(-(((np.abs(x) - 2.05) / 0.32) ** 2))
    )
    wing_soot_y = np.clip((1.15 - y) / 3.20, 0.0, 1.0)
    on_wing_soot = (tag == 1) & (np.abs(nz) > 0.38) & (y < 1.15) & (y > -2.30)
    wsoot_w = np.where(on_wing_soot, 0.28 * np.minimum(1.0, wing_soot_x) * (1.0 - wing_soot_y), 0.0)
    base = base * (1.0 - wsoot_w[..., None]) + COL_EXHAUST_SOOT * wsoot_w[..., None]

    # 5. Subtle leading-edge & cowl-lip duralumin paint chipping
    le_wing = (tag == 1) & (ny > 0.68) & (np.abs(x) > 0.85)
    le_fin = (tag == 7) & (ny > 0.65)
    le_cowl = (tag == 5) & (ny > 0.65) & (y > 2.35)
    chip_noise = np.sin(x * 41.0 + y * 53.0) * np.cos(z * 59.0 - x * 27.0)
    chip_w = np.where((le_wing | le_fin | le_cowl) & (chip_noise > 0.56), 0.48, 0.0).astype(np.float32)
    base = base * (1.0 - chip_w[..., None]) + COL_ALUMINUM_CHIP * chip_w[..., None]

    # 6. National Insignia — 1943-45 NKAP 5-pointed VVS Red Stars (white + thin red border)
    # 6a. Outer wing panels (upper AND lower surfaces, centered at |X|=7.35 m, Y=-0.05 m, clear of ailerons!)
    on_wing_top = (tag == 1) & (nz > 0.45) & (np.abs(x) > 5.4) & (np.abs(x) < 9.4)
    on_wing_bot = (tag == 1) & (nz < -0.45) & (np.abs(x) > 5.4) & (np.abs(x) < 9.4)
    base = paint_vvs_star(base, on_wing_top, np.abs(x) - 7.35, y - (-0.05), radius=0.68)
    base = paint_vvs_star(base, on_wing_bot, np.abs(x) - 7.35, y - (-0.05), radius=0.72)

    # 6b. Rear fuselage flanks (port & starboard, aft of dorsal turret & tactical "15", clear of tailplane LE)
    on_fside = (tag == 0) & (np.abs(nx) > 0.48)
    base = paint_vvs_star(base, on_fside, y - (-5.45), z - 0.34, radius=0.40)

    # 6c. Tall single vertical fin (BOTH port & starboard flanks, strictly forward of rudder hinge Y = -8.45!)
    on_fin_side = (tag == 7) & (np.abs(nx) > 0.45) & (y > -8.40) & (z > 1.05) & (z < 2.65)
    base = paint_vvs_star(base, on_fin_side, y - (-7.76), z - 1.72, radius=0.38)

    # 7. White Tactical Number "15" on BOTH fuselage flanks (readable LEFT-TO-RIGHT on BOTH sides!)
    #    Placed cleanly aft of wing trailing edge & ahead of fuselage star: Y in [-3.40, -2.20], Z in [+0.05, +0.72]
    m_num = draw_text_mask("15", 384, 224, stroke=30)
    m_num_out = draw_text_mask("15", 384, 224, stroke=40)
    y_fwd, y_aft = -2.20, -3.40
    z_top, z_bot = 0.72, 0.06
    v_c = (z_top - z) / (z_top - z_bot)
    # Port side (nx < -0.48): nose (+Y) is left, tail (-Y) is right -> u increases from y_fwd to y_aft
    port_m = on_fside & (nx < -0.48)
    u_port = (y_fwd - y) / (y_fwd - y_aft)
    # Starboard side (nx > +0.48): tail (-Y) is left, nose (+Y) is right -> u increases from y_aft to y_fwd
    stbd_m = on_fside & (nx > 0.48)
    u_stbd = (y - y_aft) / (y_fwd - y_aft)

    out_hit = (port_m & (sample_mask(m_num_out, u_port, v_c) > 0.4)) | (
        stbd_m & (sample_mask(m_num_out, u_stbd, v_c) > 0.4)
    )
    num_hit = (port_m & (sample_mask(m_num, u_port, v_c) > 0.4)) | (
        stbd_m & (sample_mask(m_num, u_stbd, v_c) > 0.4)
    )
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

    # 9. Normal map: recessed stressed-skin aluminum panel seams + faint flush rivets
    rivet = (
        np.exp(-((np.sin(y * math.pi / 0.085) / 0.14) ** 2))
        * np.exp(-((np.sin(x * math.pi / 0.085) / 0.14) ** 2))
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

    # 10. Roughness & Metallic (ORM)
    rough = (0.68 * t_up + 0.58 * (1.0 - t_up)).astype(np.float32)
    rough = np.where(on_walkway, 0.90, rough)
    rough = np.clip(rough + 0.24 * soot_w + 0.10 * seam - 0.34 * chip_w, 0.22, 0.96)
    metal = np.clip(0.10 + 0.65 * chip_w - 0.08 * soot_w, 0.02, 0.82).astype(np.float32)
    metal = np.where(on_walkway, 0.02, metal)
    orm = np.stack([ao, rough, metal], -1)

    Image.fromarray(np.clip(base * 255.0, 0, 255).astype(np.uint8), "RGB").save(tex_dir / "il4_paint_albedo.png")
    Image.fromarray(np.clip(normal_rgb * 255.0, 0, 255).astype(np.uint8), "RGB").save(tex_dir / "il4_camo_normal.png")
    Image.fromarray(np.clip(orm * 255.0, 0, 255).astype(np.uint8), "RGB").resize(
        (w // 2, h // 2), Image.BILINEAR
    ).save(tex_dir / "il4_camo_orm.png")
    Image.fromarray(np.clip(ao * 255.0, 0, 255).astype(np.uint8), "L").resize(
        (w // 2, h // 2), Image.BILINEAR
    ).save(tex_dir / "il4_camo_ao.png")
    print(f"[il4-skin] wrote {w}x{h} PBR maps to {tex_dir} (valid={int(valid.sum())} px)")


if __name__ == "__main__":
    main()
