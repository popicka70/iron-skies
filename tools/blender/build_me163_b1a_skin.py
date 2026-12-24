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


def smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def dilate_uv(img: np.ndarray, valid: np.ndarray, iters: int = 10) -> np.ndarray:
    """Flood-fill invalid UV gutter pixels from valid neighbours to prevent mipmap/seam bleed."""
    out = img.copy()
    mask = valid.copy()
    is_3d = out.ndim == 3
    for _ in range(iters):
        acc = np.zeros_like(out)
        cnt = np.zeros(mask.shape, dtype=np.float32)
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)):
            m_s = np.roll(np.roll(mask, dy, axis=0), dx, axis=1)
            v_s = np.roll(np.roll(out, dy, axis=0), dx, axis=1)
            if is_3d:
                acc += np.where(m_s[..., None], v_s, 0.0)
            else:
                acc += np.where(m_s, v_s, 0.0)
            cnt += m_s.astype(np.float32)
        fill = (~mask) & (cnt > 0.0)
        if not np.any(fill):
            break
        if is_3d:
            out = np.where(fill[..., None], acc / np.maximum(cnt, 1.0)[..., None], out)
        else:
            out = np.where(fill, acc / np.maximum(cnt, 1.0), out)
        mask = mask | fill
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

    # RLM 81/82 splinter upper + soft feathered leading-edge wrap + airbrushed JG 400 flank mottling
    splinter = ((y + ax * 0.65 > 0.15) ^ (ax > 2.2) ^ (y < -1.1)).astype(np.float32)
    upper = np.where((splinter > 0.5)[..., None], COL_RLM82, COL_RLM81)

    is_rudder = (tag == 2) & (ax < 0.35) & (y < -2.20)
    is_wing_ctrl = (tag == 2) & (ax >= 0.50)

    # Smooth leading-edge demarcation on wings & control surfaces (eliminates jagged underside bleed!):
    # Smooth vertex normals across the swept wing leading edge can interpolate up to nz=+0.30 on
    # lower-wing LE triangles, so start upper-camo wrap strictly above nz=0.30 (smoothstep 0.30..0.62)
    # guaranteeing 100% pure RLM 76 across the entire lower wing right up to the leading edge!
    wing_up = smoothstep(0.30, 0.62, nz)
    # Smooth fuselage upper/lower demarcation along mid-flank (z in [-0.02, 0.16])
    fuse_up = smoothstep(-0.02, 0.16, z)

    upper_w = np.where(
        (tag == 7) | is_rudder,
        1.0,
        np.where(
            (tag == 1) | is_wing_ctrl,
            wing_up,
            np.where(tag == 0, fuse_up, 0.0),
        ),
    ).astype(np.float32)
    base = upper * upper_w[..., None] + COL_RLM76 * (1.0 - upper_w[..., None])

    # Multi-octave soft airbrushed JG 400 flank mottling (no hard binary cow spots!)
    # Blended smoothly on fuselage flanks (|nx| > 0.42, z in [-0.24, +0.20]), fading softly before belly/nose tip
    m1 = np.sin(y * 5.2 + z * 6.8 + 0.4) * np.cos(y * 3.1 - z * 4.7 + 1.1)
    m2 = np.sin(y * 9.7 - z * 11.3 + 2.3) * np.cos(y * 7.4 + z * 8.1 - 0.6)
    m3 = np.sin(y * 16.5 + z * 14.2 - 1.4) * np.cos(y * 13.1 - z * 17.8 + 0.9)
    m_field = 0.52 * m1 + 0.32 * m2 + 0.16 * m3
    m_cloud_81 = smoothstep(0.08, 0.58, m_field) ** 1.35
    m_cloud_82 = smoothstep(0.14, 0.64, -m_field * 0.7 + 0.45 * np.sin(y * 6.8 - z * 8.9)) ** 1.45

    flank_z = smoothstep(-0.26, -0.06, z) * (1.0 - smoothstep(0.06, 0.24, z))
    flank_nx = smoothstep(0.38, 0.72, np.abs(nx))
    flank_y = smoothstep(-2.60, -2.20, y) * (1.0 - smoothstep(2.05, 2.55, y))
    flank_env = np.where(tag == 0, flank_z * flank_nx * flank_y, 0.0).astype(np.float32)

    mottle_col = COL_RLM81 * 0.58 + COL_RLM82 * 0.42
    m_alpha = np.clip(flank_env * (0.42 * m_cloud_81 + 0.28 * m_cloud_82), 0.0, 0.58)
    base = base * (1.0 - m_alpha[..., None]) + mottle_col * m_alpha[..., None]

    # Bare-metal rocket heat-shield collar strictly surrounding the aft HWK 109-509A nozzle (not a full vertical stripe!)
    r_noz = np.sqrt(x * x + (z + 0.055) ** 2)
    nozzle_w = np.where(
        tag == 0,
        smoothstep(-2.58, -2.74, y) * (1.0 - smoothstep(0.18, 0.28, r_noz)),
        0.0,
    ).astype(np.float32)
    base = base * (1.0 - nozzle_w[..., None]) + COL_NOZZLE * nozzle_w[..., None]

    # Small yellow T-Stoff / C-Stoff triangle fuel stencil on forward port/stbd flanks (clear of wing root)
    tri_t = (tag == 0) & (np.abs(nx) > 0.50) & (np.abs(y - 0.62) < 0.08) & (np.abs(z - 0.46) < 0.07)
    base = np.where(tri_t[..., None], COL_YELLOW, base)

    # Wing & fuselage Balkenkreuz (zero swastikas!) — positioned cleanly between swept LE and elevon hinge
    on_wing_top = (tag == 1) & (nz > 0.72) & (ax > 1.9) & (ax < 3.8)
    on_wing_bot = (tag == 1) & (nz < -0.72) & (ax > 1.9) & (ax < 3.8)
    base = np.where(on_wing_top[..., None], draw_balkenkreuz(base, ax - 2.85, y - (-0.14), 0.76), base)
    base = np.where(on_wing_bot[..., None], draw_balkenkreuz(base, ax - 2.85, y - (-0.20), 0.72), base)
    on_fside = (tag == 0) & (np.abs(nx) > 0.42)
    base = np.where(on_fside[..., None], draw_balkenkreuz(base, y - (-1.32), z - 0.26, 0.44), base)

    # "White 14" tactical numeral raised cleanly ABOVE wing root (z in [0.39, 0.63], y in [-0.66, -0.14])
    # Wing root top is z <= 0.34 in this bay, fuselage spine is z >= 0.68 -> 100% clear on both flanks!
    m14 = draw_text_mask("14", 256, 160, 24)
    v_c = (0.635 - z) / 0.245
    base = np.where((on_fside & (nx < -0.42) & (sample_mask(m14, (-0.14 - y) / 0.50, v_c) > 0.4))[..., None], COL_WHITE, base)
    base = np.where((on_fside & (nx > 0.42) & (sample_mask(m14, (y - (-0.64)) / 0.50, v_c) > 0.4))[..., None], COL_WHITE, base)

    # Subtle panel seams on fuselage/wings (avoid placing strong grooves on fuselage slice joints!)
    # + fabric rib tapes on elevons, trim flaps, and rudder
    seam_metal = np.where(
        (tag != 2) & ((np.abs(np.sin(ax * math.pi / 0.95)) < 0.016) | (np.abs(np.sin((y - 0.22) * math.pi / 0.95)) < 0.016)),
        1.0, 0.0,
    ).astype(np.float32)
    fabric_rib = np.where(
        is_wing_ctrl,
        np.clip(np.cos(ax * math.pi / 0.14) ** 8, 0.0, 1.0),
        np.where(is_rudder, np.clip(np.cos(z * math.pi / 0.15) ** 8, 0.0, 1.0), 0.0),
    ).astype(np.float32)
    base = base * (1.0 - 0.065 * seam_metal[..., None] + 0.032 * fabric_rib[..., None])

    ao_path = cache / "ao_raw.png"
    ao = np.asarray(Image.open(ao_path).convert("L").resize((w, h), Image.BILINEAR), dtype=np.float32) / 255.0 if ao_path.exists() else np.ones((h, w), dtype=np.float32)
    ao = np.clip(0.38 + 0.62 * ao, 0.0, 1.0)
    base = np.clip(base * (0.80 + 0.20 * ao[..., None]), 0.0, 1.0)

    # Compute bump-map normal derivatives strictly inside valid UV interiors (zero UV-seam cliff spikes!)
    height = -seam_metal * 0.20 + fabric_rib * 0.18
    height_dil = dilate_uv(height, valid, iters=3)
    dx_h = np.roll(height_dil, -1, axis=1) - np.roll(height_dil, 1, axis=1)
    dy_h = np.roll(height_dil, -1, axis=0) - np.roll(height_dil, 1, axis=0)
    nnx, nny, nnz = -dx_h * 1.1, dy_h * 1.1, np.ones_like(dx_h)
    inv_l = 1.0 / np.sqrt(nnx * nnx + nny * nny + nnz * nnz + 1e-8)
    normal_rgb = np.where(valid[..., None], np.stack([nnx * inv_l * 0.5 + 0.5, nny * inv_l * 0.5 + 0.5, nnz * inv_l * 0.5 + 0.5], -1), np.array([0.5, 0.5, 1.0], np.float32))

    rough = np.where(nozzle_w > 0.3, 0.42, np.where(tag == 2, 0.78, 0.66 + 0.04 * (1.0 - upper_w))).astype(np.float32)
    metal = np.where(nozzle_w > 0.3, 0.80 * nozzle_w, np.where(tag == 2, 0.02, 0.06)).astype(np.float32)

    # Dilate albedo, normal, AO, roughness, metal into UV gutters so mipmaps/seams stay invisible!
    base = dilate_uv(base, valid, iters=10)
    normal_rgb = dilate_uv(normal_rgb, valid, iters=6)
    ao = dilate_uv(ao, valid, iters=10)
    rough = dilate_uv(rough, valid, iters=10)
    metal = dilate_uv(metal, valid, iters=10)
    orm = np.stack([ao, rough, metal], -1)

    Image.fromarray(np.clip(base * 255.0, 0, 255).astype(np.uint8), "RGB").save(tex_dir / "me163_b1a_paint_albedo.png")
    Image.fromarray(np.clip(normal_rgb * 255.0, 0, 255).astype(np.uint8), "RGB").save(tex_dir / "me163_b1a_camo_normal.png")
    Image.fromarray(np.clip(orm * 255.0, 0, 255).astype(np.uint8), "RGB").resize((w // 2, h // 2), Image.BILINEAR).save(tex_dir / "me163_b1a_camo_orm.png")
    Image.fromarray(np.clip(ao * 255.0, 0, 255).astype(np.uint8), "L").resize((w // 2, h // 2), Image.BILINEAR).save(tex_dir / "me163_b1a_camo_ao.png")
    print(f"[me163-b1a-skin] wrote {w}x{h} PBR maps to {tex_dir}")


if __name__ == "__main__":
    main()
