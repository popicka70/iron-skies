#!/usr/bin/env python3
"""Procedural PBR paint synthesizer for the Horten Ho 229 V3.

Late-war Luftwaffe scheme: RLM 81 Braunviolett / RLM 82 Hellgrun splinter upper
surfaces, RLM 76 Lichtblau undersides, plywood grain on the center section,
bare-metal heat shields behind twin Jumo 004B exhausts, and Balkenkreuz markings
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
COL_PLYWOOD = np.array([142, 114, 78], dtype=np.float32) / 255.0
COL_HEAT_METAL = np.array([138, 140, 144], dtype=np.float32) / 255.0
COL_WHITE = np.array([218, 218, 212], dtype=np.float32) / 255.0
COL_BLACK = np.array([32, 34, 36], dtype=np.float32) / 255.0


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
    nz = nrm[..., 2]
    ax = np.abs(x)

    # Crisp Luftwaffe angular splinter upper camo (RLM 81 / RLM 82)
    splinter = ((y + ax * 0.65 > 0.5) ^ (ax > 4.2) ^ (y < -1.8)).astype(np.float32)
    upper = np.where((splinter > 0.5)[..., None], COL_RLM82, COL_RLM81)

    # Subtle unpainted plywood sheen band on outer leading edge / center wing panels
    wood_grain = 0.5 + 0.5 * np.sin((x * 16.0 + np.sin(y * 4.5) * 0.6))
    ply_zone = (ax > 1.35) & (ax < 2.25) & (y > -1.2) & (y < 1.2) & (nz > 0.25)
    upper = np.where(ply_zone[..., None], COL_PLYWOOD * (0.90 + 0.14 * wood_grain[..., None]), upper)

    base = np.where((nz > 0.05)[..., None], upper, COL_RLM76)

    # Bare-metal stainless heat shields aft of the twin Jumo 004B nozzles
    heat_shield = (ax > 0.30) & (ax < 1.20) & (y < -0.55) & (y > -3.15) & (nz > 0.02)
    metal_tint = COL_HEAT_METAL * (0.86 + 0.14 * np.clip((y + 3.15) / 2.6, 0.0, 1.0)[..., None])
    base = np.where(heat_shield[..., None], metal_tint, base)

    # Dark intake lips on nose front
    intake_lip = (ax > 0.38) & (ax < 1.10) & (y > 2.45) & (np.abs(z - 0.35) < 0.35)
    base = np.where(intake_lip[..., None], COL_BLACK * 1.15, base)

    # Upper & lower wing Balkenkreuz (zero swastikas!)
    on_wing_top = (tag == 1) & (nz > 0.45) & (ax > 3.2) & (ax < 7.2)
    on_wing_bot = (tag == 1) & (nz < -0.45) & (ax > 3.2) & (ax < 7.2)
    base = np.where(on_wing_top[..., None], draw_balkenkreuz(base, ax - 5.15, y - (-0.85), 1.30), base)
    base = np.where(on_wing_bot[..., None], draw_balkenkreuz(base, ax - 5.15, y - (-0.85), 1.30), base)

    # Subtle panel seams & rivets (wooden panels smooth; steel tube/sheet seams crisp)
    seam_x = np.abs(np.sin(ax * math.pi / 1.40)) < 0.025
    seam_y = np.abs(np.sin(y * math.pi / 1.20)) < 0.025
    seam = np.where(seam_x | seam_y, 1.0, 0.0).astype(np.float32)
    base = base * (1.0 - 0.12 * seam[..., None])

    ao_path = cache / "ao_raw.png"
    ao = np.asarray(Image.open(ao_path).convert("L").resize((w, h), Image.BILINEAR), dtype=np.float32) / 255.0 if ao_path.exists() else np.ones((h, w), dtype=np.float32)
    ao = np.clip(0.35 + 0.65 * ao, 0.0, 1.0)
    base = np.clip(base * (0.78 + 0.22 * ao[..., None]), 0.0, 1.0)

    height = -seam * 0.4 + wood_grain * np.where(ply_zone, 0.18, 0.0)
    dx_h = np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    dy_h = np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    nnx, nny, nnz = -dx_h * 1.4, dy_h * 1.4, np.ones_like(dx_h)
    inv_l = 1.0 / np.sqrt(nnx * nnx + nny * nny + nnz * nnz + 1e-8)
    normal_rgb = np.where(valid[..., None], np.stack([nnx * inv_l * 0.5 + 0.5, nny * inv_l * 0.5 + 0.5, nnz * inv_l * 0.5 + 0.5], -1), np.array([0.5, 0.5, 1.0], np.float32))

    rough = np.where(heat_shield, 0.34, np.where(ply_zone, 0.52, np.where(nz > 0.05, 0.68, 0.72))).astype(np.float32)
    metal = np.where(heat_shield, 0.88, 0.06).astype(np.float32)
    orm = np.stack([ao, rough, metal], -1)

    Image.fromarray(np.clip(base * 255.0, 0, 255).astype(np.uint8), "RGB").save(tex_dir / "ho229_v3_paint_albedo.png")
    Image.fromarray(np.clip(normal_rgb * 255.0, 0, 255).astype(np.uint8), "RGB").save(tex_dir / "ho229_v3_camo_normal.png")
    Image.fromarray(np.clip(orm * 255.0, 0, 255).astype(np.uint8), "RGB").resize((w // 2, h // 2), Image.BILINEAR).save(tex_dir / "ho229_v3_camo_orm.png")
    Image.fromarray(np.clip(ao * 255.0, 0, 255).astype(np.uint8), "L").resize((w // 2, h // 2), Image.BILINEAR).save(tex_dir / "ho229_v3_camo_ao.png")
    print(f"[ho229-v3-skin] wrote {w}x{h} PBR maps to {tex_dir}")


if __name__ == "__main__":
    main()
