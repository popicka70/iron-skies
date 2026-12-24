#!/usr/bin/env python3
"""Procedural PBR paint synthesizer for the Horten Ho 229 V3.

Late-war Luftwaffe scheme: RLM 81 Braunviolett / RLM 82 Hellgrun splinter upper
surfaces, RLM 76 Lichtblau undersides, plywood grain on the center section,
weathered heat-blued & soot-streaked stainless steel exhaust heat shields behind
the twin Jumo 004B nozzles, dark interior wing coves, and Balkenkreuz markings
(strictly zero swastikas). 100% original Iron Skies artwork (Protected, ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

COL_RLM81 = np.array([76, 68, 56], dtype=np.float32) / 255.0
COL_RLM82 = np.array([82, 96, 68], dtype=np.float32) / 255.0
COL_RLM76 = np.array([154, 168, 174], dtype=np.float32) / 255.0
COL_RLM02 = np.array([92, 96, 80], dtype=np.float32) / 255.0
COL_DUCT_DARK = np.array([28, 30, 32], dtype=np.float32) / 255.0
COL_PLYWOOD = np.array([138, 110, 74], dtype=np.float32) / 255.0
COL_HEAT_STEEL = np.array([86, 84, 80], dtype=np.float32) / 255.0
COL_HEAT_BLUE = np.array([68, 72, 78], dtype=np.float32) / 255.0
COL_HEAT_SOOT = np.array([34, 32, 30], dtype=np.float32) / 255.0
COL_COVE_DARK = np.array([46, 50, 44], dtype=np.float32) / 255.0
COL_WHITE = np.array([216, 216, 208], dtype=np.float32) / 255.0
COL_BLACK = np.array([30, 32, 34], dtype=np.float32) / 255.0


def smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def draw_balkenkreuz(base: np.ndarray, u: np.ndarray, v: np.ndarray, size: float) -> np.ndarray:
    au, av = np.abs(u) / size, np.abs(v) / size
    outer = ((au < 0.14) & (av < 0.50)) | ((av < 0.14) & (au < 0.50))
    inner = ((au < 0.08) & (av < 0.44)) | ((av < 0.08) & (au < 0.44))
    out = np.where(outer[..., None], COL_WHITE, base)
    out = np.where(inner[..., None], COL_BLACK, out)
    return out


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
    nx, nz = nrm[..., 0], nrm[..., 2]
    ax = np.abs(x)

    # Crisp Luftwaffe angular splinter upper camo (RLM 81 / RLM 82)
    splinter = ((y + ax * 0.65 > 0.5) ^ (ax > 4.2) ^ (y < -1.8)).astype(np.float32)
    upper = np.where((splinter > 0.5)[..., None], COL_RLM82, COL_RLM81)

    # Subtle unpainted birch plywood sheen band on center-wing transition panels
    # with feathered rib borders and fine panel/scarf grain (never razor-cut rectangles)
    wood_grain = 0.5 + 0.5 * np.sin((x * 16.0 + np.sin(y * 4.5) * 0.6))
    ply_w = (
        smoothstep(1.32, 1.42, ax) * (1.0 - smoothstep(2.18, 2.28, ax))
        * smoothstep(-1.24, -1.14, y) * (1.0 - smoothstep(1.14, 1.24, y))
        * smoothstep(0.18, 0.35, nz)
    )
    ply_zone = ply_w > 0.35
    ply_col = COL_PLYWOOD * (0.90 + 0.14 * wood_grain[..., None])
    upper = upper * (1.0 - ply_w[..., None] * 0.88) + ply_col * (ply_w[..., None] * 0.88)

    # Smooth feathered leading-edge transition (eliminates jagged sawtooth green bleed on underside LE)
    up_w = smoothstep(0.18, 0.45, nz)
    base = COL_RLM76 * (1.0 - up_w[..., None]) + upper * up_w[..., None]

    # Weathered heat-blued stainless exhaust heat shields aft of the twin Jumo 004B nozzles
    # (toned down from bright chrome to satin/matte weathered steel with jet soot streaks)
    heat_shield = (tag == 0) & (ax > 0.30) & (ax < 1.18) & (y < -0.55) & (y > -3.15) & (nz > 0.02)
    aft_t = np.clip((-0.55 - y) / 2.60, 0.0, 1.0)
    # Jet exhaust soot plume directly aft of Jumo 004B centerline (|x| ~ 0.70)
    soot_lat = np.exp(-((ax - 0.70) / 0.24) ** 2)
    soot_mask = soot_lat * np.clip(1.0 - aft_t * 0.55, 0.25, 1.0) * np.where(heat_shield, 1.0, 0.0)
    heat_tint = (
        COL_HEAT_STEEL * (1.0 - 0.35 * aft_t[..., None])
        + COL_HEAT_BLUE * (0.35 * aft_t[..., None])
    )
    heat_tint = heat_tint * (0.92 + 0.08 * np.sin(y * 9.0 + ax * 5.0)[..., None])
    heat_tint = heat_tint * (1.0 - 0.58 * soot_mask[..., None]) + COL_HEAT_SOOT * (0.58 * soot_mask[..., None])
    base = np.where(heat_shield[..., None], heat_tint, base)

    # Dark intake lips on nose front
    intake_lip = (tag == 0) & (ax > 0.34) & (ax < 1.06) & (y > 2.65) & (z > 0.20) & (z < 0.92) & (nrm[..., 1] > 0.35)
    base = np.where(intake_lip[..., None], COL_BLACK * 1.15, base)

    # Upper & lower wing Balkenkreuz placed cleanly ahead of the swept elevon hinge line (zero swastikas!)
    on_wing_top = (tag == 1) & (nz > 0.72) & (ax > 3.2) & (ax < 7.2)
    on_wing_bot = (tag == 1) & (nz < -0.75) & (ax > 3.2) & (ax < 7.2)
    base = np.where(on_wing_top[..., None], draw_balkenkreuz(base, ax - 5.15, y - (-0.56), 1.24), base)
    base = np.where(on_wing_bot[..., None], draw_balkenkreuz(base, ax - 5.15, y - (-0.72), 1.12), base)

    # Subtle panel seams & drag-rudder door outlines
    seam_x = np.abs(np.sin(ax * math.pi / 1.40)) < 0.025
    seam_y = np.abs(np.sin(y * math.pi / 1.20)) < 0.025
    # Drag-rudder spoiler bay outline at |x| = 6.55..7.95, ~48%..62% chord
    dr_span = (ax >= 6.53) & (ax <= 7.97)
    dr_y_fwd = -1.35 - (ax - 6.55) * 0.45
    dr_y_aft = dr_y_fwd - 0.24
    dr_edge = dr_span & (
        (np.abs(y - dr_y_fwd) < 0.018)
        | (np.abs(y - dr_y_aft) < 0.018)
        | ((y <= dr_y_fwd + 0.018) & (y >= dr_y_aft - 0.018) & ((np.abs(ax - 6.55) < 0.018) | (np.abs(ax - 7.40) < 0.018) | (np.abs(ax - 7.95) < 0.018)))
    )
    seam = np.where((tag <= 2) & (seam_x | seam_y | dr_edge), 1.0, 0.0).astype(np.float32)
    base = base * (1.0 - 0.14 * seam[..., None])

    # Special interior/hardware tags:
    # tag == 3: recessed wing coves & spoiler wells (dark RLM 02/66 shadow)
    # tag == 4: wheel well bays (weathered RLM 02 Grau primer)
    # tag == 5: intake & exhaust duct interior walls (dark charcoal gunmetal/soot)
    # tag == 6: gear bay doors (RLM 76 weathered exterior / RLM 02 interior facing centerline)
    is_cove = tag == 3
    is_well = tag == 4
    is_duct = tag == 5
    is_door = tag == 6
    door_inner = is_door & ((x * nx) < -0.15)
    door_outer = is_door & ~door_inner
    well_shade = 0.85 + 0.15 * np.sin(x * 11.0 + y * 9.0)
    base = np.where(is_cove[..., None], COL_COVE_DARK, base)
    base = np.where((is_well | door_inner)[..., None], COL_RLM02 * well_shade[..., None], base)
    base = np.where(door_outer[..., None], COL_RLM76 * (0.90 + 0.06 * np.sin(y * 7.0))[..., None], base)
    base = np.where(is_duct[..., None], COL_DUCT_DARK, base)

    ao_path = cache / "ao_raw.png"
    ao = (
        np.asarray(Image.open(ao_path).convert("L").resize((w, h), Image.BILINEAR), dtype=np.float32) / 255.0
        if ao_path.exists()
        else np.ones((h, w), dtype=np.float32)
    )
    ao = np.clip(0.35 + 0.65 * ao, 0.0, 1.0)
    base = np.clip(base * (0.78 + 0.22 * ao[..., None]), 0.0, 1.0)

    height = -seam * 0.42 + wood_grain * np.where(ply_zone, 0.18, 0.0)
    dx_h = np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    dy_h = np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    nnx, nny, nnz = -dx_h * 1.4, dy_h * 1.4, np.ones_like(dx_h)
    inv_l = 1.0 / np.sqrt(nnx * nnx + nny * nny + nnz * nnz + 1e-8)
    normal_rgb = np.where(
        valid[..., None],
        np.stack([nnx * inv_l * 0.5 + 0.5, nny * inv_l * 0.5 + 0.5, nnz * inv_l * 0.5 + 0.5], -1),
        np.array([0.5, 0.5, 1.0], np.float32),
    )

    # Toned-down weathered satin steel heat shield (roughness 0.56..0.76, metallic 0.58..0.15 in soot)
    heat_rough = 0.56 + 0.20 * soot_mask
    heat_metal = 0.58 * (1.0 - 0.72 * soot_mask)
    rough = np.where(
        is_cove | is_duct,
        0.84,
        np.where(
            is_well | door_inner,
            0.74,
            np.where(heat_shield, heat_rough, np.where(ply_zone, 0.54, np.where(nz > 0.05, 0.68, 0.72))),
        ),
    ).astype(np.float32)
    metal = np.where(
        is_duct,
        0.24,
        np.where(is_cove | is_well | door_inner, 0.12, np.where(heat_shield, heat_metal, 0.06)),
    ).astype(np.float32)
    orm = np.stack([ao, rough, metal], -1)

    Image.fromarray(np.clip(base * 255.0, 0, 255).astype(np.uint8), "RGB").save(tex_dir / "ho229_v3_paint_albedo.png")
    Image.fromarray(np.clip(normal_rgb * 255.0, 0, 255).astype(np.uint8), "RGB").save(tex_dir / "ho229_v3_camo_normal.png")
    Image.fromarray(np.clip(orm * 255.0, 0, 255).astype(np.uint8), "RGB").resize((w // 2, h // 2), Image.BILINEAR).save(
        tex_dir / "ho229_v3_camo_orm.png"
    )
    Image.fromarray(np.clip(ao * 255.0, 0, 255).astype(np.uint8), "L").resize((w // 2, h // 2), Image.BILINEAR).save(
        tex_dir / "ho229_v3_camo_ao.png"
    )
    print(f"[ho229-v3-skin] wrote {w}x{h} PBR maps to {tex_dir}")


if __name__ == "__main__":
    main()
