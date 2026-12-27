#!/usr/bin/env python3
"""Procedural PBR paint synthesizer for the Vickers Wellington B Mk X.

RAF Bomber Command Night Scheme: Dark Earth / Dark Green upper camouflage,
matte Night black undersides & fuselage flanks, subtle Barnes Wallis geodetic
fabric diamond-weave normal map strictly restricted to doped-linen fabric
surfaces (wings, fuselage, fin, control surfaces), smooth aluminum sheet-metal
Bristol Hercules XVI engine cowlings & nacelles (tag == 5) with bronze exhaust
collector rings, Type A1/B roundels, fin flash, `HE239` / `NA-Y`.
100% original Iron Skies artwork (Protected, ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

COL_DARK_GREEN = np.array([54, 66, 44], dtype=np.float32) / 255.0
COL_DARK_EARTH = np.array([96, 76, 54], dtype=np.float32) / 255.0
COL_NIGHT = np.array([28, 30, 32], dtype=np.float32) / 255.0
COL_COLLECTOR = np.array([104, 72, 48], dtype=np.float32) / 255.0  # Heat-tinted Bristol bronze collector ring
COL_EXHAUST_SOOT = np.array([22, 21, 20], dtype=np.float32) / 255.0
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


def smoothstep(edge0: float, edge1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return (t * t * (3.0 - 2.0 * t)).astype(np.float32)


def sample_mask(mask: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    """Bilinearly sampled text/stencil mask for crisp, anti-aliased edges."""
    h, w = mask.shape
    fx = u * (w - 1)
    fy = v * (h - 1)
    x0 = np.clip(np.floor(fx).astype(np.int32), 0, w - 1)
    y0 = np.clip(np.floor(fy).astype(np.int32), 0, h - 1)
    x1 = np.clip(x0 + 1, 0, w - 1)
    y1 = np.clip(y0 + 1, 0, h - 1)
    wx = np.clip(fx - x0, 0.0, 1.0)
    wy = np.clip(fy - y0, 0.0, 1.0)
    val = (
        mask[y0, x0] * (1.0 - wx) * (1.0 - wy)
        + mask[y0, x1] * wx * (1.0 - wy)
        + mask[y1, x0] * (1.0 - wx) * wy
        + mask[y1, x1] * wx * wy
    )
    inside = (u >= 0.0) & (u <= 1.0) & (v >= 0.0) & (v <= 1.0)
    return np.where(inside, val, 0.0).astype(np.float32)


def _blend(base: np.ndarray, col: np.ndarray, alpha: np.ndarray) -> np.ndarray:
    a = np.clip(alpha, 0.0, 1.0)[..., None]
    return base * (1.0 - a) + col * a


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

    # Strict material classification:
    # tag == 5 -> Smooth aluminum sheet-metal Bristol Hercules cowlings & nacelles (NO geodetic fabric!)
    # tag in {0, 1, 2, 7} -> Barnes Wallis geodetic duralumin lattice covered with doped linen fabric
    # Smoothstep nose metal-to-fabric blend across y in [6.20, 6.85]
    is_metal_nacelle = (tag == 5)
    nose_metal_w = np.where(tag == 0, smoothstep(6.20, 6.85, y), 0.0).astype(np.float32)
    sheet_metal_w = np.where(is_metal_nacelle, 1.0, nose_metal_w).astype(np.float32)
    fabric_w = np.where(valid, 1.0 - sheet_metal_w, 0.0).astype(np.float32)

    # Subtle doped-linen geodetic diamond-weave relief (smooth raised ridge profile)
    s_f1 = np.sin((y + z) * math.pi / 0.36)
    s_f2 = np.sin((y - z) * math.pi / 0.36)
    s_w1 = np.sin((x + y) * math.pi / 0.40)
    s_w2 = np.sin((x - y) * math.pi / 0.40)
    ridge_fuse = np.maximum(np.exp(-((s_f1 / 0.16) ** 2)), np.exp(-((s_f2 / 0.16) ** 2)))
    ridge_wing = np.maximum(np.exp(-((s_w1 / 0.16) ** 2)), np.exp(-((s_w2 / 0.16) ** 2)))
    side_blend = smoothstep(0.30, 0.60, np.abs(nx))
    geodetic = (ridge_fuse * side_blend + ridge_wing * (1.0 - side_blend)).astype(np.float32)
    geodetic = (geodetic * fabric_w).astype(np.float32)

    # Smooth sheet-metal panel seams on Bristol Hercules engine cowlings & nacelles (tag == 5)
    cowl_seam_y = np.exp(-((np.sin(y * math.pi / 0.65) / 0.035) ** 2))
    cowl_seam_ang = np.exp(-((np.sin(np.arctan2(z + 0.35, np.abs(x) - 2.93) * 3.0) / 0.04) ** 2))
    metal_seam = np.where(is_metal_nacelle, np.maximum(cowl_seam_y, cowl_seam_ang * 0.7), 0.0).astype(np.float32)

    # Bomber Command Night Scheme: soft-sprayed Dark Green / Dark Earth upper camo (zero saw-tooth edges!),
    # matte Night black undersides & smooth geometric wavy fuselage flank demarcation.
    wave = np.sin(y * 0.52 + np.abs(x) * 0.38) + 0.45 * np.cos(x * 0.55 - y * 0.32)
    green_w = smoothstep(-0.04, 0.04, wave - 0.05)
    upper = _blend(COL_DARK_EARTH, COL_DARK_GREEN, green_w)

    # Smooth geometric demarcation height on fuselage flanks (high RAF Bomber Command Night black sides;
    # independent of noisy mesh triangle normals so camo line is completely smooth, never saw-toothed!)
    z_fuse_demarc = (
        0.34 + 0.07 * np.sin(y * 0.52 + 0.4)
        - 0.30 * smoothstep(6.20, 7.60, y)
    )
    upper_fuse_w = smoothstep(z_fuse_demarc - 0.045, z_fuse_demarc + 0.045, z)

    # Smooth geometric/normal wrap around wing & tailplane leading/trailing edges
    upper_wing_w = smoothstep(-0.02, 0.22, nz)
    upper_stab_w = smoothstep(-0.02, 0.24, nz)

    # Smooth geometric demarcation on Hercules nacelles (matte Night lower flanks, camo upper fairing);
    # aft of y = 1.5 the nacelle tail tapers into the wing trailing edge (z ~ -0.38), so keep all
    # upward-facing tailcone/wing-fillet surfaces cleanly painted in upper camo!
    z_nac_demarc = -0.50 + 0.32 * smoothstep(0.0, 4.8, y)
    upper_nac_w = (
        np.maximum(
            smoothstep(z_nac_demarc - 0.045, z_nac_demarc + 0.045, z),
            smoothstep(0.28, 0.55, nz),
        )
        * (1.0 - smoothstep(5.16, 5.28, y))
    )

    upper_w = np.zeros((h, w), dtype=np.float32)
    upper_w = np.where(tag == 0, upper_fuse_w, upper_w)
    upper_w = np.where(tag == 1, upper_wing_w, upper_w)
    upper_w = np.where(tag == 2, upper_stab_w, upper_w)
    upper_w = np.where(tag == 7, 1.0, upper_w)
    upper_w = np.where(is_metal_nacelle, upper_nac_w, upper_w)

    base = _blend(COL_NIGHT, upper, upper_w)

    # Subtle fabric tautness shading on geodetic surfaces only
    base = base * (0.97 + 0.045 * geodetic[..., None])
    # Subtle dark panel seam lines on sheet-metal nacelles
    base = base * (1.0 - 0.14 * metal_seam[..., None])

    # Heat-tinted bronze Bristol Hercules exhaust collector ring at front of cowlings (smooth edges)
    collector_w = np.where(
        is_metal_nacelle,
        smoothstep(5.36, 5.40, y) * (1.0 - smoothstep(5.70, 5.74, y)),
        0.0,
    ).astype(np.float32)
    base = _blend(base, COL_COLLECTOR, collector_w)

    # Subtle exhaust soot streak along flanks behind cowling gills
    soot_d = np.clip((5.20 - y) / 2.20, 0.0, 1.0)
    soot_w = np.where(
        is_metal_nacelle,
        0.32 * (1.0 - soot_d) * smoothstep(2.50, 2.90, y) * (1.0 - smoothstep(5.12, 5.24, y))
        * smoothstep(-0.68, -0.45, nz) * (1.0 - smoothstep(0.15, 0.35, nz)),
        0.0,
    ).astype(np.float32)
    base = _blend(base, COL_EXHAUST_SOOT, soot_w)

    # Anti-aliased upper wing Type B roundels (RAF Blue / Red) forward of aileron hinge
    rw = np.hypot(np.abs(x) - 8.60, y - 2.30)
    on_wing_top = np.where(tag == 1, smoothstep(0.35, 0.55, nz) * smoothstep(4.4, 4.6, np.abs(x)), 0.0)
    base = _blend(base, COL_RAF_BLUE, on_wing_top * (1.0 - smoothstep(0.945, 0.965, rw)))
    base = _blend(base, COL_RAF_RED, on_wing_top * (1.0 - smoothstep(0.370, 0.390, rw)))

    # Anti-aliased fuselage Type A1 roundels (port & starboard)
    rf = np.hypot(y - (-2.3), z - 0.15)
    on_fside = np.where(tag == 0, smoothstep(0.42, 0.62, np.abs(nx)), 0.0)
    base = _blend(base, COL_YELLOW, on_fside * (1.0 - smoothstep(0.710, 0.725, rf)))
    base = _blend(base, COL_RAF_BLUE, on_fside * (1.0 - smoothstep(0.592, 0.608, rf)))
    base = _blend(base, COL_RAF_WHITE, on_fside * (1.0 - smoothstep(0.372, 0.388, rf)))
    base = _blend(base, COL_RAF_RED, on_fside * (1.0 - smoothstep(0.172, 0.188, rf)))

    # Anti-aliased fin flash (strictly on fixed Fin, aft of sloped LE and forward of raked rudder hinge)
    on_fin = np.where(
        tag == 7,
        smoothstep(0.35, 0.55, np.abs(nx)) * smoothstep(1.19, 1.21, z) * (1.0 - smoothstep(2.19, 2.21, z)),
        0.0,
    )
    base = _blend(base, COL_RAF_RED, on_fin * smoothstep(-6.905, -6.895, y) * (1.0 - smoothstep(-6.685, -6.675, y)))
    base = _blend(base, COL_RAF_WHITE, on_fin * smoothstep(-7.125, -7.115, y) * (1.0 - smoothstep(-6.905, -6.895, y)))
    base = _blend(base, COL_RAF_BLUE, on_fin * smoothstep(-7.345, -7.335, y) * (1.0 - smoothstep(-7.125, -7.115, y)))

    # Squadron codes "NA" / "Y" (Bomber Command dull red, smooth bilinear sampling)
    m_na = draw_text_mask("NA", 256, 160, 22)
    m_y = draw_text_mask("Y", 128, 160, 22)
    v_c = (0.72 - z) / 1.02
    port_m = on_fside * smoothstep(-0.42, -0.62, nx)
    base = _blend(base, COL_CODE_RED, port_m * smoothstep(0.35, 0.55, sample_mask(m_na, (-0.1 - y) / 1.25, v_c)))
    base = _blend(base, COL_CODE_RED, port_m * smoothstep(0.35, 0.55, sample_mask(m_y, (-3.3 - y) / 0.65, v_c)))
    stbd_m = on_fside * smoothstep(0.42, 0.62, nx)
    base = _blend(base, COL_CODE_RED, stbd_m * smoothstep(0.35, 0.55, sample_mask(m_na, (y - (-1.35)) / 1.25, v_c)))
    base = _blend(base, COL_CODE_RED, stbd_m * smoothstep(0.35, 0.55, sample_mask(m_y, (y - (-3.95)) / 0.65, v_c)))

    # Ambient occlusion modulation
    ao_path = cache / "ao_raw.png"
    ao = (
        np.asarray(Image.open(ao_path).convert("L").resize((w, h), Image.BILINEAR), dtype=np.float32) / 255.0
        if ao_path.exists()
        else np.ones((h, w), dtype=np.float32)
    )
    ao = np.clip(0.38 + 0.62 * ao, 0.0, 1.0)
    base = np.clip(base * (0.78 + 0.22 * ao[..., None]), 0.0, 1.0)

    # Normal map: subtle doped-linen geodetic relief on fabric + recessed panel lines on sheet-metal cowlings
    height = geodetic * 0.22 - metal_seam * 0.14
    dx_h = np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    dy_h = np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    nnx, nny, nnz = -dx_h * 1.10, dy_h * 1.10, np.ones_like(dx_h)
    inv_l = 1.0 / np.sqrt(nnx * nnx + nny * nny + nnz * nnz + 1e-8)
    normal_rgb = np.where(
        valid[..., None],
        np.stack([nnx * inv_l * 0.5 + 0.5, nny * inv_l * 0.5 + 0.5, nnz * inv_l * 0.5 + 0.5], -1),
        np.array([0.5, 0.5, 1.0], np.float32),
    )

    # Roughness & Metallic: matte doped fabric smoothly blended into satin sheet-metal nose/cowlings
    rough_fabric = (0.88 - 0.10 * upper_w).astype(np.float32)
    rough = rough_fabric * (1.0 - sheet_metal_w) + 0.54 * sheet_metal_w
    rough = rough * (1.0 - collector_w) + 0.40 * collector_w
    metal = (0.03 * (1.0 - sheet_metal_w) + 0.20 * sheet_metal_w).astype(np.float32)
    metal = metal * (1.0 - collector_w) + 0.58 * collector_w
    orm = np.stack([ao, rough, metal], -1)

    Image.fromarray(np.clip(base * 255.0, 0, 255).astype(np.uint8), "RGB").save(tex_dir / "wellington_bx_paint_albedo.png")
    Image.fromarray(np.clip(normal_rgb * 255.0, 0, 255).astype(np.uint8), "RGB").save(tex_dir / "wellington_bx_camo_normal.png")
    Image.fromarray(np.clip(orm * 255.0, 0, 255).astype(np.uint8), "RGB").resize((w // 2, h // 2), Image.BILINEAR).save(
        tex_dir / "wellington_bx_camo_orm.png"
    )
    Image.fromarray(np.clip(ao * 255.0, 0, 255).astype(np.uint8), "L").resize((w // 2, h // 2), Image.BILINEAR).save(
        tex_dir / "wellington_bx_camo_ao.png"
    )
    print(f"[wellington-bx-skin] wrote {w}x{h} PBR maps to {tex_dir} (sheet-metal cowlings={int((sheet_metal_w > 0.5).sum())} px)")


if __name__ == "__main__":
    main()
