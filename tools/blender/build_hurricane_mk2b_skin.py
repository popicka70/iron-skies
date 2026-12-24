#!/usr/bin/env python3
"""Procedural PBR surface & paint synthesizer for the Hawker Hurricane Mk IIb.

Consumes UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`) and
ambient occlusion (`ao_raw.png`) baked by `build_hurricane_mk2b.py` and writes:

    <texture_dir>/hurricane_mk2b_paint_albedo.png
    <texture_dir>/hurricane_mk2b_camo_normal.png
    <texture_dir>/hurricane_mk2b_camo_orm.png
    <texture_dir>/hurricane_mk2b_camo_ao.png

Identity: RAF 1941 Day Fighter Scheme (Dark Green / Ocean Grey over Medium Sea
Grey, Sky Type S spinner & tail band, weathered muted yellow wing LE theatre
strips, Type A1 fuselage roundels, Type B upper wing roundels, fin flash, 12
weathered red doped-linen gun-muzzle patches, authentic fabric-stringer rear
fuselage & rib-taped fabric control-surface normal maps, markings `Z3152` / `BE-V`).
100% original Iron Skies artwork (Protected, ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

COL_DARK_GREEN = np.array([58, 70, 46], dtype=np.float32) / 255.0
COL_OCEAN_GREY = np.array([96, 102, 106], dtype=np.float32) / 255.0
COL_MED_SEA_GREY = np.array([138, 146, 150], dtype=np.float32) / 255.0
COL_SKY = np.array([175, 184, 153], dtype=np.float32) / 255.0
# Muted wartime RAF Trainer Yellow & weathered doped-linen gun patches (never cartoonish!)
COL_YELLOW = np.array([172, 138, 56], dtype=np.float32) / 255.0
COL_YELLOW_LE = np.array([154, 124, 54], dtype=np.float32) / 255.0
COL_RAF_RED = np.array([118, 44, 40], dtype=np.float32) / 255.0
COL_GUN_PATCH = np.array([98, 44, 38], dtype=np.float32) / 255.0
COL_RAF_BLUE = np.array([38, 50, 84], dtype=np.float32) / 255.0
COL_RAF_WHITE = np.array([200, 196, 186], dtype=np.float32) / 255.0
COL_SERIAL_BLK = np.array([30, 32, 34], dtype=np.float32) / 255.0
COL_SOOT = np.array([28, 24, 21], dtype=np.float32) / 255.0

GLYPHS: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {
    "B": [((0.1, 0.0), (0.1, 1.0)), ((0.1, 0.0), (0.8, 0.0)), ((0.8, 0.0), (0.9, 0.25)),
          ((0.9, 0.25), (0.78, 0.48)), ((0.1, 0.48), (0.82, 0.48)), ((0.82, 0.48), (0.92, 0.72)),
          ((0.92, 0.72), (0.8, 1.0)), ((0.1, 1.0), (0.8, 1.0))],
    "E": [((0.15, 0.0), (0.15, 1.0)), ((0.15, 0.0), (0.88, 0.0)), ((0.15, 0.48), (0.74, 0.48)),
          ((0.15, 1.0), (0.88, 1.0))],
    "V": [((0.08, 0.0), (0.5, 1.0)), ((0.92, 0.0), (0.5, 1.0))],
    "Z": [((0.1, 0.0), (0.9, 0.0)), ((0.9, 0.0), (0.1, 1.0)), ((0.1, 1.0), (0.9, 1.0))],
    "3": [((0.12, 0.05), (0.85, 0.05)), ((0.85, 0.05), (0.85, 0.46)), ((0.25, 0.46), (0.85, 0.46)),
          ((0.85, 0.46), (0.85, 0.95)), ((0.12, 0.95), (0.85, 0.95))],
    "1": [((0.35, 0.12), (0.55, 0.0)), ((0.55, 0.0), (0.55, 1.0)), ((0.28, 1.0), (0.82, 1.0))],
    "5": [((0.85, 0.0), (0.18, 0.0)), ((0.18, 0.0), (0.15, 0.45)), ((0.15, 0.45), (0.85, 0.48)),
          ((0.85, 0.48), (0.85, 0.95)), ((0.15, 0.95), (0.85, 0.95))],
    "2": [((0.12, 0.15), (0.45, 0.0)), ((0.45, 0.0), (0.85, 0.12)), ((0.85, 0.12), (0.85, 0.35)),
          ((0.85, 0.35), (0.12, 1.0)), ((0.12, 1.0), (0.90, 1.0))],
}


def draw_text_mask(text: str, w: int = 512, h: int = 160, stroke: int = 16) -> np.ndarray:
    img = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(img)
    n = len(text)
    pad = 12
    gw = (w - pad * 2) / max(n, 1)
    for i, ch in enumerate(text):
        segs = GLYPHS.get(ch, [])
        x0 = pad + i * gw + gw * 0.08
        cw = gw * 0.84
        for (ax, ay), (bx, by) in segs:
            dr.line([(x0 + ax * cw, pad + ay * (h - 2 * pad)),
                     (x0 + bx * cw, pad + by * (h - 2 * pad))], fill=255, width=stroke)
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

    # Subtle macro RAF A-scheme camouflage wave (Dark Green / Ocean Grey)
    wave = (
        np.sin(y * 1.15 + np.abs(x) * 0.65)
        + 0.45 * np.cos(x * 1.30 - y * 0.75 + z * 0.8)
    )
    is_green = wave > 0.08
    upper = np.where(is_green[..., None], COL_DARK_GREEN, COL_OCEAN_GREY)
    base = np.where((nz > -0.18)[..., None], upper, COL_MED_SEA_GREY)

    # Rear fuselage fabric stringer modulation (authentic Hawker Hurricane, softly toned)
    rear_fab = tag == 5
    theta = np.arctan2(z - 0.15, np.abs(x) + 1e-4)
    stringer = 0.5 + 0.5 * np.cos(theta * 22.0)
    rib_fade = np.clip((-0.65 - y) / 0.5, 0.0, 1.0)
    base = np.where(
        (rear_fab & (rib_fade > 0.1))[..., None],
        base * (0.97 + 0.045 * stringer[..., None]),
        base,
    )

    # Main landing gear doors (tag == 6): underside Medium Sea Grey camo
    base = np.where((tag == 6)[..., None], COL_MED_SEA_GREY, base)

    # Fabric control-surface rib-tape modulation (tag == 2: Frise ailerons, elevators, rudder)
    ctrl_fab = tag == 2
    is_rudder_ctrl = ctrl_fab & (np.abs(x) < 0.22) & (y < -4.75)
    ctrl_rib = np.where(
        is_rudder_ctrl,
        0.5 + 0.5 * np.cos(z * math.tau / 0.145),
        0.5 + 0.5 * np.cos(x * math.tau / 0.155),
    )
    base = np.where(ctrl_fab[..., None], base * (0.96 + 0.05 * ctrl_rib[..., None]), base)

    # Spinner (tag == 3) & rear fuselage Sky Type S identification band
    is_sky_band = (tag == 5) & (y >= -4.22) & (y <= -3.76)
    base = np.where(((tag == 3) | is_sky_band)[..., None], COL_SKY, base)

    # Weathered RAF yellow wing leading-edge theatre stripes (outer wing, narrow 4-inch strip)
    le_y = 1.797 - 0.112 * np.abs(x)
    yellow_le = (
        (tag == 1)
        & (np.abs(x) > 2.35)
        & (np.abs(x) < 5.60)
        & (y > le_y - 0.105)
        & (ny > 0.18)
        & (nz > -0.35)
    )
    base = np.where(yellow_le[..., None], COL_YELLOW_LE, base)

    # 12 muted red doped-linen gun-muzzle patches (6 per wing, realistic tight square patches on LE face)
    for gx in (1.76, 1.96, 2.16, 2.36, 2.74, 2.98):
        patch = (
            (tag == 1)
            & (np.abs(np.abs(x) - gx) < 0.036)
            & (y > le_y - 0.085)
            & (ny > 0.35)
            & (z > -0.45)
            & (z < -0.10)
        )
        base = np.where(patch[..., None], COL_GUN_PATCH, base)

    # Upper wing Type B roundels (RAF Blue / Red) — seamlessly span across wing (tag 1) & aileron (tag 2)!
    rw = np.hypot(np.abs(x) - 3.95, y - 0.25)
    on_wing_top = ((tag == 1) | ((tag == 2) & (y > -1.0))) & (nz > 0.45) & (np.abs(x) > 2.2)
    base = np.where((on_wing_top & (rw < 0.70))[..., None], COL_RAF_BLUE, base)
    base = np.where((on_wing_top & (rw < 0.28))[..., None], COL_RAF_RED, base)

    # Underwing Type A roundels
    on_wing_bot = ((tag == 1) | ((tag == 2) & (y > -1.0))) & (nz < -0.45) & (np.abs(x) > 2.2)
    base = np.where((on_wing_bot & (rw < 0.60))[..., None], COL_RAF_BLUE, base)
    base = np.where((on_wing_bot & (rw < 0.40))[..., None], COL_RAF_WHITE, base)
    base = np.where((on_wing_bot & (rw < 0.20))[..., None], COL_RAF_RED, base)

    # Fuselage Type A1 roundels (port & starboard)
    rf = np.hypot(y - (-2.30), z - 0.16)
    on_fside = (tag == 5) & (np.abs(nx) > 0.55)
    base = np.where((on_fside & (rf < 0.47))[..., None], COL_YELLOW, base)
    base = np.where((on_fside & (rf < 0.39))[..., None], COL_RAF_BLUE, base)
    base = np.where((on_fside & (rf < 0.25))[..., None], COL_RAF_WHITE, base)
    base = np.where((on_fside & (rf < 0.12))[..., None], COL_RAF_RED, base)

    # Fin flash (tag == 7, vertical red/white/blue)
    on_fin = (tag == 7) & (np.abs(nx) > 0.45) & (z > 0.60) & (z < 1.32)
    base = np.where((on_fin & (y > -5.18) & (y <= -4.96))[..., None], COL_RAF_RED, base)
    base = np.where((on_fin & (y > -5.36) & (y <= -5.18))[..., None], COL_RAF_WHITE, base)
    base = np.where((on_fin & (y > -5.54) & (y <= -5.36))[..., None], COL_RAF_BLUE, base)

    # Squadron codes "BE" / "V" (Sky Type S) & serial "Z3152" (black) on both sides
    m_be = draw_text_mask("BE", 256, 160, 18)
    m_v = draw_text_mask("V", 128, 160, 18)
    m_ser = draw_text_mask("Z3152", 384, 96, 12)
    v_code = (0.48 - z) / 0.62
    v_ser = (0.28 - z) / 0.20

    port_m = on_fside & (nx < -0.55)
    u_be_p = (-0.98 - y) / 0.72
    u_v_p = (-2.88 - y) / 0.38
    u_ser_p = (-3.65 - y) / 0.68
    base = np.where((port_m & (sample_mask(m_be, u_be_p, v_code) > 0.4))[..., None], COL_SKY, base)
    base = np.where((port_m & (sample_mask(m_v, u_v_p, v_code) > 0.4))[..., None], COL_SKY, base)
    base = np.where((port_m & (sample_mask(m_ser, u_ser_p, v_ser) > 0.4))[..., None], COL_SERIAL_BLK, base)

    stbd_m = on_fside & (nx > 0.55)
    u_be_s = (y - (-1.70)) / 0.72
    u_v_s = (y - (-3.26)) / 0.38
    u_ser_s = (y - (-4.33)) / 0.68
    base = np.where((stbd_m & (sample_mask(m_be, u_be_s, v_code) > 0.4))[..., None], COL_SKY, base)
    base = np.where((stbd_m & (sample_mask(m_v, u_v_s, v_code) > 0.4))[..., None], COL_SKY, base)
    base = np.where((stbd_m & (sample_mask(m_ser, u_ser_s, v_ser) > 0.4))[..., None], COL_SERIAL_BLK, base)

    # Subtle panel lines + Merlin exhaust soot streaking
    gx_p = np.abs(np.sin(x * math.pi / 0.75))
    gy_p = np.abs(np.sin(y * math.pi / 0.70))
    metal_mask = (tag == 0) | (tag == 1)
    seam = metal_mask & ((gx_p < 0.020) | (gy_p < 0.020))
    base = np.where(seam[..., None], base * 0.80, base)

    soot = (
        (tag == 0)
        & (np.abs(nx) > 0.55)
        & (y < 2.25)
        & (y > -0.30)
        & (np.abs(z - 0.14) < 0.18)
    )
    soot_a = np.clip((y - (-0.30)) / 2.55, 0.0, 1.0) * 0.42 * np.exp(-((z - 0.14) / 0.10) ** 2)
    base = np.where(soot[..., None], base * (1.0 - soot_a[..., None]) + COL_SOOT * soot_a[..., None], base)

    # Canopy frame dark matte RAF Dark Green / slate framing
    base = np.where((tag == 4)[..., None], COL_DARK_GREEN * 0.82, base)

    # Load AO & enrich ORM
    ao_path = cache / "ao_raw.png"
    if ao_path.exists():
        ao_im = Image.open(ao_path).convert("L").resize((w, h), Image.BILINEAR)
        ao = np.asarray(ao_im, dtype=np.float32) / 255.0
    else:
        ao = np.ones((h, w), dtype=np.float32)
    ao = np.clip(0.35 + 0.65 * ao, 0.0, 1.0)
    base = np.clip(base * (0.78 + 0.22 * ao[..., None]), 0.0, 1.0)

    # Height-derived tangent-space normal map (rear stringer ridges + fabric control-surface rib tapes + metal panel grooves)
    height = np.zeros((h, w), dtype=np.float32)
    height = np.where(seam, -0.35, height)
    height = np.where(rear_fab, 0.28 * stringer * rib_fade, height)
    height = np.where(ctrl_fab, 0.25 * ctrl_rib, height)
    dx_h = np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    dy_h = np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    strength = 1.6
    nnx = -dx_h * strength
    nny = dy_h * strength
    nnz = np.ones_like(nnx)
    inv_l = 1.0 / np.sqrt(nnx * nnx + nny * nny + nnz * nnz + 1e-8)
    normal_rgb = np.stack([nnx * inv_l * 0.5 + 0.5, nny * inv_l * 0.5 + 0.5, nnz * inv_l * 0.5 + 0.5], axis=-1)
    normal_rgb = np.where(valid[..., None], normal_rgb, np.array([0.5, 0.5, 1.0], dtype=np.float32))

    # ORM: R=AO, G=Roughness (fabric ~0.78, painted metal ~0.54, soot ~0.86), B=Metallic (0.04)
    rough = np.full((h, w), 0.54, dtype=np.float32)
    rough = np.where(rear_fab | ctrl_fab, 0.78, rough)
    rough = np.where(soot, 0.86, rough)
    rough = np.where(tag == 4, 0.44, rough)
    metal = np.full((h, w), 0.04, dtype=np.float32)
    orm = np.stack([ao, rough, metal], axis=-1)

    albedo_u8 = np.clip(base * 255.0, 0, 255).astype(np.uint8)
    normal_u8 = np.clip(normal_rgb * 255.0, 0, 255).astype(np.uint8)
    orm_u8 = np.clip(orm * 255.0, 0, 255).astype(np.uint8)
    ao_u8 = np.clip(ao * 255.0, 0, 255).astype(np.uint8)

    Image.fromarray(albedo_u8, "RGB").save(tex_dir / "hurricane_mk2b_paint_albedo.png")
    Image.fromarray(normal_u8, "RGB").save(tex_dir / "hurricane_mk2b_camo_normal.png")
    Image.fromarray(orm_u8, "RGB").resize((w // 2, h // 2), Image.BILINEAR).save(tex_dir / "hurricane_mk2b_camo_orm.png")
    Image.fromarray(ao_u8, "L").resize((w // 2, h // 2), Image.BILINEAR).save(tex_dir / "hurricane_mk2b_camo_ao.png")
    print(f"[hurricane-mk2b-skin] wrote {w}x{h} PBR maps to {tex_dir}")


if __name__ == "__main__":
    main()
