#!/usr/bin/env python3
"""Procedural PBR paint synthesizer for the Messerschmitt Me 163 B-1a Komet.

JG 400 late-war scheme: RLM 81 Braunviolett / RLM 82 Hellgrun upper camouflage
with soft flank mottling, RLM 76 Lichtblau undersides, "White 14", Balkenkreuz
markings (zero swastikas), T-Stoff / C-Stoff stencils, subtle fabric rib tapes
on elevons/trim flaps/rudder, and bare-metal rocket exhaust shroud.
100% original Iron Skies artwork (Protected, ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

COL_RLM81 = np.array([78, 66, 54], dtype=np.float32) / 255.0
COL_RLM82 = np.array([82, 98, 64], dtype=np.float32) / 255.0
COL_RLM76 = np.array([154, 168, 174], dtype=np.float32) / 255.0
COL_NOZZLE = np.array([94, 90, 88], dtype=np.float32) / 255.0
COL_WHITE = np.array([224, 224, 216], dtype=np.float32) / 255.0
COL_BLACK = np.array([30, 32, 34], dtype=np.float32) / 255.0
COL_YELLOW = np.array([212, 178, 42], dtype=np.float32) / 255.0

GLYPHS = {
    "1": [((0.35, 0.2), (0.60, 0.0)), ((0.60, 0.0), (0.60, 1.0))],
    "4": [((0.72, 1.0), (0.72, 0.0)), ((0.72, 0.0), (0.18, 0.65)), ((0.18, 0.65), (0.90, 0.65))],
}


def draw_text_mask(text: str, w: int = 256, h: int = 160, stroke: int = 22) -> np.ndarray:
    img = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(img)
    gw = (w - 24) / max(len(text), 1)
    for i, ch in enumerate(text):
        x0 = 12 + i * gw + gw * 0.08
        cw = gw * 0.84
        for (ax, ay), (bx, by) in GLYPHS.get(ch, []):
            dr.line([(x0 + ax * cw, 12 + ay * (h - 24)), (x0 + bx * cw, 12 + by * (h - 24))], fill=255, width=stroke)
    return np.asarray(img, dtype=np.float32) / 255.0


def sample_mask(mask: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    h, w = mask.shape
    ix = np.clip((u * (w - 1)).astype(np.int32), 0, w - 1)
    iy = np.clip((v * (h - 1)).astype(np.int32), 0, h - 1)
    inside = (u >= 0.0) & (u <= 1.0) & (v >= 0.0) & (v <= 1.0)
    return np.where(inside, mask[iy, ix], 0.0)


def draw_balkenkreuz(base: np.ndarray, u: np.ndarray, v: np.ndarray, size: float) -> np.ndarray:
    au, av = np.abs(u) / size, np.abs(v) / size
    outer = ((au < 0.14) & (av < 0.50)) | ((av < 0.14) & (au < 0.50))
    inner = ((au < 0.08) & (av < 0.44)) | ((av < 0.08) & (au < 0.44))
    out = np.where(outer[..., None], COL_WHITE, base)
    return np.where(inner[..., None], COL_BLACK, out)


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

    # RLM 81/82 splinter upper + soft JG 400 mottling along fuselage flanks
    splinter = ((y + ax * 0.65 > 0.15) ^ (ax > 2.2) ^ (y < -1.1)).astype(np.float32)
    upper = np.where((splinter > 0.5)[..., None], COL_RLM82, COL_RLM81)
    mottle = (np.sin(y * 7.5 + z * 9.0) * np.cos(y * 4.3 - z * 6.5)) > 0.28
    is_rudder = (tag == 2) & (ax < 0.35) & (y < -2.20)
    is_wing_ctrl = (tag == 2) & (ax >= 0.50)
    is_upper = ((tag == 1) & (nz > 0.05)) | ((tag == 0) & (z > 0.05)) | (tag == 7) | is_rudder | (is_wing_ctrl & (nz > 0.05))
    base = np.where(is_upper[..., None], upper, COL_RLM76)
    flank = (tag == 0) & (np.abs(nx) > 0.45) & (z > -0.35) & (z <= 0.12)
    base = np.where((flank & mottle)[..., None], COL_RLM81 * 0.72 + COL_RLM76 * 0.28, base)

    # Bare-metal rocket exhaust shroud at aft tailcone
    nozzle_ring = (tag == 0) & (y < -2.62)
    base = np.where(nozzle_ring[..., None], COL_NOZZLE, base)

    # Small yellow T-Stoff / C-Stoff triangle fuel stencil on forward port/stbd flanks
    tri_t = (tag == 0) & (np.abs(nx) > 0.55) & (np.abs(y - 0.55) < 0.09) & (np.abs(z - 0.16) < 0.08)
    base = np.where(tri_t[..., None], COL_YELLOW, base)

    # Wing & fuselage Balkenkreuz (zero swastikas!) — positioned cleanly ahead of elevon hinge line
    on_wing_top = (tag == 1) & (nz > 0.45) & (ax > 1.8) & (ax < 3.9)
    on_wing_bot = (tag == 1) & (nz < -0.45) & (ax > 1.8) & (ax < 3.9)
    base = np.where(on_wing_top[..., None], draw_balkenkreuz(base, ax - 2.85, y - (-0.10), 0.82), base)
    base = np.where(on_wing_bot[..., None], draw_balkenkreuz(base, ax - 2.85, y - (-0.10), 0.82), base)
    on_fside = (tag == 0) & (np.abs(nx) > 0.55)
    base = np.where(on_fside[..., None], draw_balkenkreuz(base, y - (-1.30), z - 0.24, 0.44), base)

    # "White 14" tactical numeral forward of Balkenkreuz
    m14 = draw_text_mask("14", 256, 160, 22)
    v_c = (0.48 - z) / 0.34
    base = np.where((on_fside & (nx < -0.55) & (sample_mask(m14, (0.15 - y) / 0.55, v_c) > 0.4))[..., None], COL_WHITE, base)
    base = np.where((on_fside & (nx > 0.55) & (sample_mask(m14, (y - (-0.40)) / 0.55, v_c) > 0.4))[..., None], COL_WHITE, base)

    # Subtle panel seams on fuselage/wings + fabric rib tapes on elevons, trim flaps, and rudder
    seam_metal = np.where(
        (tag != 2) & ((np.abs(np.sin(ax * math.pi / 0.90)) < 0.025) | (np.abs(np.sin(y * math.pi / 0.85)) < 0.025)),
        1.0, 0.0,
    ).astype(np.float32)
    fabric_rib = np.where(
        is_wing_ctrl,
        np.clip(np.cos(ax * math.pi / 0.14) ** 8, 0.0, 1.0),
        np.where(is_rudder, np.clip(np.cos(z * math.pi / 0.15) ** 8, 0.0, 1.0), 0.0),
    ).astype(np.float32)
    base = base * (1.0 - 0.11 * seam_metal[..., None] + 0.035 * fabric_rib[..., None])

    ao_path = cache / "ao_raw.png"
    ao = np.asarray(Image.open(ao_path).convert("L").resize((w, h), Image.BILINEAR), dtype=np.float32) / 255.0 if ao_path.exists() else np.ones((h, w), dtype=np.float32)
    ao = np.clip(0.35 + 0.65 * ao, 0.0, 1.0)
    base = np.clip(base * (0.78 + 0.22 * ao[..., None]), 0.0, 1.0)

    height = -seam_metal * 0.35 + fabric_rib * 0.22
    dx_h = np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    dy_h = np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    nnx, nny, nnz = -dx_h * 1.4, dy_h * 1.4, np.ones_like(dx_h)
    inv_l = 1.0 / np.sqrt(nnx * nnx + nny * nny + nnz * nnz + 1e-8)
    normal_rgb = np.where(valid[..., None], np.stack([nnx * inv_l * 0.5 + 0.5, nny * inv_l * 0.5 + 0.5, nnz * inv_l * 0.5 + 0.5], -1), np.array([0.5, 0.5, 1.0], np.float32))

    rough = np.where(nozzle_ring, 0.40, np.where(tag == 2, 0.78, np.where(is_upper, 0.66, 0.70))).astype(np.float32)
    metal = np.where(nozzle_ring, 0.85, np.where(tag == 2, 0.02, 0.06)).astype(np.float32)
    orm = np.stack([ao, rough, metal], -1)

    Image.fromarray(np.clip(base * 255.0, 0, 255).astype(np.uint8), "RGB").save(tex_dir / "me163_b1a_paint_albedo.png")
    Image.fromarray(np.clip(normal_rgb * 255.0, 0, 255).astype(np.uint8), "RGB").save(tex_dir / "me163_b1a_camo_normal.png")
    Image.fromarray(np.clip(orm * 255.0, 0, 255).astype(np.uint8), "RGB").resize((w // 2, h // 2), Image.BILINEAR).save(tex_dir / "me163_b1a_camo_orm.png")
    Image.fromarray(np.clip(ao * 255.0, 0, 255).astype(np.uint8), "L").resize((w // 2, h // 2), Image.BILINEAR).save(tex_dir / "me163_b1a_camo_ao.png")
    print(f"[me163-b1a-skin] wrote {w}x{h} PBR maps to {tex_dir}")


if __name__ == "__main__":
    main()
