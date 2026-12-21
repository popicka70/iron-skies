#!/usr/bin/env python3
"""Procedural PBR paint synthesizer for the Vickers Wellington B Mk X.

RAF Bomber Command Night Scheme: Dark Earth / Dark Green upper camouflage,
matte Night black undersides & fuselage flanks, authentic geodetic fabric
diamond-weave normal map, Type A1/B roundels, fin flash, `HE239` / `NA-Y`.
100% original Iron Skies artwork (Protected, ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

COL_DARK_GREEN = np.array([56, 68, 46], dtype=np.float32) / 255.0
COL_DARK_EARTH = np.array([96, 76, 54], dtype=np.float32) / 255.0
COL_NIGHT = np.array([30, 32, 34], dtype=np.float32) / 255.0
COL_RAF_RED = np.array([124, 42, 38], dtype=np.float32) / 255.0
COL_RAF_BLUE = np.array([36, 48, 82], dtype=np.float32) / 255.0
COL_RAF_WHITE = np.array([196, 192, 182], dtype=np.float32) / 255.0
COL_YELLOW = np.array([192, 146, 44], dtype=np.float32) / 255.0
COL_CODE_RED = np.array([154, 44, 38], dtype=np.float32) / 255.0  # Bomber Command dull red codes

GLYPHS = {
    "N": [((0.15, 1.0), (0.15, 0.0)), ((0.15, 0.0), (0.85, 1.0)), ((0.85, 1.0), (0.85, 0.0))],
    "A": [((0.1, 1.0), (0.5, 0.0)), ((0.5, 0.0), (0.9, 1.0)), ((0.25, 0.65), (0.75, 0.65))],
    "Y": [((0.1, 0.0), (0.5, 0.5)), ((0.9, 0.0), (0.5, 0.5)), ((0.5, 0.5), (0.5, 1.0))],
}


def draw_text_mask(text: str, w: int = 384, h: int = 160, stroke: int = 20) -> np.ndarray:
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

    # Geodetic diamond-weave pattern (Barnes Wallis signature!)
    d1 = np.abs(np.sin((y + z) * math.pi / 0.34))
    d2 = np.abs(np.sin((y - z) * math.pi / 0.34))
    w1 = np.abs(np.sin((x + y) * math.pi / 0.38))
    w2 = np.abs(np.sin((x - y) * math.pi / 0.38))
    geodetic = np.where((np.abs(nx) > 0.45), np.maximum(d1 < 0.14, d2 < 0.14), np.maximum(w1 < 0.14, w2 < 0.14)).astype(np.float32)

    # Bomber Command Night Scheme: high demarcation on fuselage flanks
    wave = np.sin(y * 0.52 + np.abs(x) * 0.38) + 0.45 * np.cos(x * 0.55 - y * 0.32)
    upper = np.where((wave > 0.05)[..., None], COL_DARK_GREEN, COL_DARK_EARTH)
    is_upper = ((tag == 1) & (nz > 0.10)) | ((tag == 0) & (nz > 0.35)) | (tag == 7) | (tag == 2) & (nz > 0.15)
    base = np.where(is_upper[..., None], upper, COL_NIGHT)
    base = base * (0.96 + 0.07 * geodetic[..., None])

    # Upper wing Type B roundels (RAF Blue / Red)
    rw = np.hypot(np.abs(x) - 8.5, y - 0.85)
    on_wing_top = (tag == 1) & (nz > 0.45) & (np.abs(x) > 4.5)
    base = np.where((on_wing_top & (rw < 1.35))[..., None], COL_RAF_BLUE, base)
    base = np.where((on_wing_top & (rw < 0.54))[..., None], COL_RAF_RED, base)

    # Fuselage Type A1 roundels (port & starboard)
    rf = np.hypot(y - (-2.3), z - 0.15)
    on_fside = (tag == 0) & (np.abs(nx) > 0.55)
    base = np.where((on_fside & (rf < 0.72))[..., None], COL_YELLOW, base)
    base = np.where((on_fside & (rf < 0.60))[..., None], COL_RAF_BLUE, base)
    base = np.where((on_fside & (rf < 0.38))[..., None], COL_RAF_WHITE, base)
    base = np.where((on_fside & (rf < 0.18))[..., None], COL_RAF_RED, base)

    # Fin flash
    on_fin = (tag == 7) & (np.abs(nx) > 0.45) & (z > 1.2) & (z < 2.6)
    base = np.where((on_fin & (y > -6.4) & (y <= -6.05))[..., None], COL_RAF_RED, base)
    base = np.where((on_fin & (y > -6.7) & (y <= -6.4))[..., None], COL_RAF_WHITE, base)
    base = np.where((on_fin & (y > -7.05) & (y <= -6.7))[..., None], COL_RAF_BLUE, base)

    # Squadron codes "NA" / "Y" (Bomber Command dull red)
    m_na = draw_text_mask("NA", 256, 160, 22)
    m_y = draw_text_mask("Y", 128, 160, 22)
    v_c = (0.72 - z) / 1.02
    port_m = on_fside & (nx < -0.55)
    base = np.where((port_m & (sample_mask(m_na, (-0.1 - y) / 1.25, v_c) > 0.4))[..., None], COL_CODE_RED, base)
    base = np.where((port_m & (sample_mask(m_y, (-3.3 - y) / 0.65, v_c) > 0.4))[..., None], COL_CODE_RED, base)
    stbd_m = on_fside & (nx > 0.55)
    base = np.where((stbd_m & (sample_mask(m_na, (y - (-1.35)) / 1.25, v_c) > 0.4))[..., None], COL_CODE_RED, base)
    base = np.where((stbd_m & (sample_mask(m_y, (y - (-3.95)) / 0.65, v_c) > 0.4))[..., None], COL_CODE_RED, base)

    ao_path = cache / "ao_raw.png"
    ao = np.asarray(Image.open(ao_path).convert("L").resize((w, h), Image.BILINEAR), dtype=np.float32) / 255.0 if ao_path.exists() else np.ones((h, w), dtype=np.float32)
    ao = np.clip(0.35 + 0.65 * ao, 0.0, 1.0)
    base = np.clip(base * (0.76 + 0.24 * ao[..., None]), 0.0, 1.0)

    # Geodetic diamond-weave normal map
    height = geodetic * 0.45
    dx_h = np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    dy_h = np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    nnx, nny, nnz = -dx_h * 1.8, dy_h * 1.8, np.ones_like(dx_h)
    inv_l = 1.0 / np.sqrt(nnx * nnx + nny * nny + nnz * nnz + 1e-8)
    normal_rgb = np.where(valid[..., None], np.stack([nnx * inv_l * 0.5 + 0.5, nny * inv_l * 0.5 + 0.5, nnz * inv_l * 0.5 + 0.5], -1), np.array([0.5, 0.5, 1.0], np.float32))

    rough = np.where(is_upper, 0.78, 0.88).astype(np.float32)
    metal = np.full((h, w), 0.03, dtype=np.float32)
    orm = np.stack([ao, rough, metal], -1)

    Image.fromarray(np.clip(base * 255.0, 0, 255).astype(np.uint8), "RGB").save(tex_dir / "wellington_bx_paint_albedo.png")
    Image.fromarray(np.clip(normal_rgb * 255.0, 0, 255).astype(np.uint8), "RGB").save(tex_dir / "wellington_bx_camo_normal.png")
    Image.fromarray(np.clip(orm * 255.0, 0, 255).astype(np.uint8), "RGB").resize((w // 2, h // 2), Image.BILINEAR).save(tex_dir / "wellington_bx_camo_orm.png")
    Image.fromarray(np.clip(ao * 255.0, 0, 255).astype(np.uint8), "L").resize((w // 2, h // 2), Image.BILINEAR).save(tex_dir / "wellington_bx_camo_ao.png")
    print(f"[wellington-bx-skin] wrote {w}x{h} PBR maps to {tex_dir}")


if __name__ == "__main__":
    main()
