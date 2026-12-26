#!/usr/bin/env python3
"""Procedural 4K PBR surface & paint synthesizer for the Yakovlev Yak-1 (`yak1`).

Consumes UV-space world geometry buffers (`pos.npy`, `nrm.npy`, `tag.npy`) and
ambient occlusion (`ao_raw.png`) baked by `refine_yak1.py` and writes:

    <texture_dir>/yak1_paint_albedo.png   (4096x4096 sRGB)
    <texture_dir>/yak1_camo_normal.png    (4096x4096 tangent-space normal)
    <texture_dir>/yak1_camo_orm.png       (2048x2048 R=AO, G=Roughness, B=Metallic)
    <texture_dir>/yak1_camo_ao.png        (2048x2048 cavity-enriched AO)

Identity: 1941-42 Battle of Moscow / Stalingrad VVS Fighter Aviation Regiment (IAP)
early-war NKAP July 1941 directive scheme:
- Upper surfaces: weathered AMT-4 Camouflage Green & AMT-6 Matte Black asymmetric
  splinter-wave disruptive camouflage across wings, cowling, razorback spine & fin
- Undersides, gear doors & ventral radiator flap: weathered AMT-7 Light Blue
- Spinner: one coat of AMT-4 green, as most photographs of 1942 aircraft show a painted one
- National markings: 6x 1941-42 VVS outlined Red Stars (crimson star + thin black/white
  outline border) on fuselage rear sides, underwings, and across fin and rudder
- Tactical fuselage number: plain white "12" forward of the fuselage star, reading left-to-right cleanly on BOTH port and starboard flanks
- Surface realism: Duralumin cowling panel seams & Dzus fastener rivets, Klimov M-105PA
  exhaust soot from four outlets per side & twin ShKAS cordite streaking, birch-plywood wing panels, port
  wing-root walkway scuffs, linen over six narrow stringers per side, and stitched
  rib-tape relief on fabric control surfaces.

100% original Iron Skies artwork (Protected, ADR-0015).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

# Authentic weathered NKAP 1941-42 VVS pigments (sRGB 0..1)
COL_AMT4 = np.array([76, 98, 58], dtype=np.float32) / 255.0          # AMT-4 Camouflage Green
COL_AMT6 = np.array([38, 41, 40], dtype=np.float32) / 255.0          # AMT-6 Matte Black
COL_AMT7 = np.array([116, 166, 192], dtype=np.float32) / 255.0       # AMT-7 Light Blue underside
COL_STAR_RED = np.array([174, 34, 30], dtype=np.float32) / 255.0     # VVS Red Star crimson
COL_STAR_WHITE = np.array([224, 222, 212], dtype=np.float32) / 255.0 # Weathered tactical white / outline
COL_STAR_BLACK = np.array([26, 27, 26], dtype=np.float32) / 255.0    # Crisp thin dark star trim
COL_SOOT = np.array([24, 22, 20], dtype=np.float32) / 255.0          # Klimov M-105PA exhaust soot
COL_WELL = np.array([105, 113, 118], dtype=np.float32) / 255.0       # A-14 steel grey wheel wells
COL_WALK_WEAR = np.array([96, 100, 94], dtype=np.float32) / 255.0    # Wing-root scuff / bare primer wear

# Exhaust outlets (exit y, width) and stringer heights at y -0.78 and y -4.47, measured on the drawings
OUTLETS = ((2.052, 0.8), (1.674, 1.0), (1.331, 1.0), (1.114, 0.8))
OUTLET_Z = 0.157
STRINGERS = ((0.14, 0.148), (0.05, 0.075), (-0.04, -0.004), (-0.13, -0.077), (-0.22, -0.167), (-0.30, -0.24))
GUN_X = 0.2475

# Bold Soviet VVS tactical stencil/block numeral strokes for "12"
GLYPHS: dict[str, list[tuple[tuple[float, float], tuple[float, float]]]] = {
    "1": [
        ((0.26, 0.24), (0.56, 0.04)),
        ((0.56, 0.04), (0.56, 0.96)),
        ((0.28, 0.96), (0.82, 0.96)),
    ],
    "2": [
        ((0.14, 0.22), (0.30, 0.04)),
        ((0.30, 0.04), (0.74, 0.04)),
        ((0.74, 0.04), (0.88, 0.20)),
        ((0.88, 0.20), (0.88, 0.36)),
        ((0.88, 0.36), (0.14, 0.96)),
        ((0.14, 0.96), (0.90, 0.96)),
    ],
}


def draw_text_mask(text: str, w: int = 360, h: int = 220, stroke: int = 26) -> np.ndarray:
    img = Image.new("L", (w, h), 0)
    dr = ImageDraw.Draw(img)
    n = len(text)
    pad = 24
    gw = (w - pad * 2) / max(n, 1)
    for i, ch in enumerate(text):
        segs = GLYPHS.get(ch, [])
        x0 = pad + i * gw + gw * 0.08
        cw = gw * 0.84
        for (ax, ay), (bx, by) in segs:
            p0 = (x0 + ax * cw, pad + ay * (h - 2 * pad))
            p1 = (x0 + bx * cw, pad + by * (h - 2 * pad))
            dr.line([p0, p1], fill=255, width=stroke)
            r = stroke * 0.5
            dr.ellipse((p0[0] - r, p0[1] - r, p0[0] + r, p0[1] + r), fill=255)
            dr.ellipse((p1[0] - r, p1[1] - r, p1[0] + r, p1[1] + r), fill=255)
    return np.asarray(img, dtype=np.float32) / 255.0


def sample_mask(mask: np.ndarray, u: np.ndarray, v: np.ndarray) -> np.ndarray:
    h, w = mask.shape
    ix = np.clip((u * (w - 1)).astype(np.int32), 0, w - 1)
    iy = np.clip((v * (h - 1)).astype(np.int32), 0, h - 1)
    inside = (u >= 0.0) & (u <= 1.0) & (v >= 0.0) & (v <= 1.0)
    return np.where(inside, mask[iy, ix], 0.0)


def red_star_sdf(du: np.ndarray, dv: np.ndarray, radius: float) -> np.ndarray:
    """Signed radial fraction (<= 1.0 inside 5-point upright Soviet Red Star; +dv = apex UP)."""
    r = np.hypot(du, dv)
    ang = np.arctan2(du, dv)
    sector = math.tau / 5.0
    a = np.abs(((ang + 0.5 * sector) % sector) - 0.5 * sector)
    r_in = 0.381966
    half_sec = 0.5 * sector
    x0, y0 = 1.0, 0.0
    x1, y1 = r_in * math.cos(half_sec), r_in * math.sin(half_sec)
    num = x0 * y1 - y0 * x1
    den = np.cos(a) * (y1 - y0) - np.sin(a) * (x1 - x0)
    r_edge = num / np.maximum(den, 1e-5)
    return r / np.maximum(radius * r_edge, 1e-5)


def paint_vvs_star(
    base: np.ndarray,
    mask: np.ndarray,
    du: np.ndarray,
    dv: np.ndarray,
    radius: float,
) -> np.ndarray:
    """Paint a crisp outlined VVS Red Star (thin outer dark/red trim, bright white border, crimson star)."""
    s = red_star_sdf(du, dv, radius)
    base = np.where((mask & (s <= 1.060))[..., None], COL_STAR_BLACK, base)
    base = np.where((mask & (s <= 1.005))[..., None], COL_STAR_WHITE, base)
    base = np.where((mask & (s <= 0.875))[..., None], COL_STAR_RED, base)
    return base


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

    # 1. NKAP 1941-42 Battle of Moscow / Stalingrad AMT-4 Green & AMT-6 Black splinter-wave camo
    #    Broad crisp-yet-sprayed diagonal bands across wings, cowling, and high razorback fuselage
    camo_wave = (
        np.sin(y * 0.88 + x * 0.62 + 0.35)
        + 0.52 * np.cos(x * 1.05 - y * 0.72 + z * 0.48)
        + 0.20 * np.sin(y * 1.75 - x * 1.18 + 0.6)
    )
    # Slightly tighter spray-gun edge than 1944 greys (authentic 1941-42 factory splinter-wave)
    blend_black = np.clip((camo_wave - 0.14) * 5.8 + 0.5, 0.0, 1.0)[..., None]
    # Subtle weather mottling/fading on AMT-4 & AMT-6
    mottle = 0.96 + 0.08 * (0.5 + 0.5 * np.sin(x * 7.3 + y * 5.9) * np.cos(y * 8.1 - z * 6.4))
    upper = (COL_AMT4 * (1.0 - blend_black) + COL_AMT6 * blend_black) * mottle[..., None]

    # Demarcation between AMT-4/AMT-6 upper and AMT-7 Light Blue underside:
    # Rides softly along lower fuselage flanks and covers full underwings, tailplanes & ventral radiator bath
    demarc_z = np.where(
        (tag == 0) | (tag == 5),
        -0.18 + 0.045 * np.sin(y * 1.5),
        -0.25,
    )
    is_side_fuse = (tag == 0) | (tag == 5)
    upper_w_fuse = np.clip((z - demarc_z) / 0.12 + 0.5, 0.0, 1.0)
    upper_w_wing = np.clip((nz + 0.18) / 0.26, 0.0, 1.0)
    # The wing-root fillet stands almost upright but belongs to the upper colours.
    fillet = (tag == 1) & (np.abs(x) < 0.75) & (nz > -0.45) & (z > -0.50)
    upper_w_wing = np.where(fillet, np.maximum(upper_w_wing, np.clip((z + 0.50) / 0.05, 0.0, 1.0)), upper_w_wing)
    # Rudder: one scheme with the fin.
    is_rudder = (tag == 2) & (np.abs(x) < 0.22) & (y < -4.45) & ((z > 0.45) | (z < 0.25) | (np.abs(x) < 0.07))
    upper_w_wing = np.where(is_rudder, 1.0, upper_w_wing)
    upper_w = np.where(is_side_fuse, upper_w_fuse, upper_w_wing)[..., None]
    base = (COL_AMT7 * (0.97 + 0.06 * (mottle - 0.96)[..., None])) * (1.0 - upper_w) + upper * upper_w

    # Ventral radiator bath inside ExteriorStatic (tag == 1, |x| < 0.45, z < -0.55): AMT-7 underside
    is_ventral_bath = (tag == 1) & (np.abs(x) < 0.45) & (z < -0.55)
    base = np.where(is_ventral_bath[..., None], COL_AMT7 * 0.94, base)

    # Dorsal radio mast (tag == 1, |x| < 0.04, z > 0.70): AMT-4 green
    is_mast = (tag == 1) & (np.abs(x) < 0.04) & (z > 0.70)
    base = np.where(is_mast[..., None], COL_AMT4, base)

    # Vertical tail fin (tag == 7): upper AMT-4/AMT-6 camouflage
    base = np.where((tag == 7)[..., None], upper, base)

    # Gear doors & ventral radiator exit flap (tag == 6): AMT-7 Light Blue
    base = np.where((tag == 6)[..., None], COL_AMT7, base)

    # Spinner (tag == 3): one painted colour
    is_spin = tag == 3
    base = np.where(is_spin[..., None], COL_AMT4 * 0.94, base)

    # Wheel-well walls and roof (tag == 8): one plain colour, no camouflage boundary
    is_well = tag == 8
    base = np.where(is_well[..., None], COL_WELL, base)

    # Canopy frames and the solid rear roof (tag == 4) carry the camouflage of the spine
    base = np.where((tag == 4)[..., None], upper, base)

    # 2. Authentic Yak-1 mixed-construction micro-detail:
    #    - Rear fuselage flanks (tag == 5): linen over six narrow longitudinal stringers; plywood spine above
    rear_fab = tag == 5
    run = np.clip((-0.78 - y) / 3.69, 0.0, 1.0)
    stringer = np.zeros((h, w), dtype=np.float32)
    for front, aft in STRINGERS:
        stringer = np.maximum(stringer, np.exp(-(((z - (front + (aft - front) * run)) / 0.011) ** 2)))
    rib_fade = np.clip((-1.32 - y) / 0.20, 0.0, 1.0) * np.clip((y + 4.55) / 0.20, 0.0, 1.0) * np.clip((np.abs(nx) - 0.3) / 0.2, 0.0, 1.0)
    stringer = stringer * rib_fade
    base = np.where(rear_fab[..., None], base * (0.990 + 0.035 * stringer[..., None]), base)

    #    - Fabric-covered control surfaces (tag == 2: ailerons, elevators, rudder): stitched rib tapes
    ctrl_fab = tag == 2
    ctrl_rib = np.where(
        is_rudder,
        0.5 + 0.5 * np.cos(z * math.tau / 0.135),
        0.5 + 0.5 * np.cos(x * math.tau / 0.140),
    )
    base = np.where(ctrl_fab[..., None], base * (0.962 + 0.052 * ctrl_rib[..., None]), base)

    # 3. 1941-42 VVS Outlined Red Stars (6x: fuselage rear L/R, vertical fin L/R, underwings L/R)
    #    a) Rear fuselage sides (y = -2.92 m, z = +0.08 m, radius = 0.28 m)
    on_fside = (tag == 5) & (np.abs(nx) > 0.52)
    base = paint_vvs_star(base, on_fside, y - (-2.92), z - 0.08, radius=0.28)

    #    b) Vertical tail, across the rudder hinge (y = -4.62 m, z = +0.94 m, radius = 0.22 m)
    on_fin = ((tag == 7) | is_rudder) & (np.abs(nx) > 0.45) & (z > 0.55)
    base = paint_vvs_star(base, on_fin, y - (-4.62), z - 0.94, radius=0.22)

    #    c) Underwings (|x| = 3.45 m, y = -0.04 m, radius = 0.48 m, apex pointing forward +Y)
    on_wing_bot = ((tag == 1) | ((tag == 2) & (y > -1.3))) & (nz < -0.45) & (np.abs(x) > 1.8)
    base = paint_vvs_star(base, on_wing_bot, np.abs(x) - 3.45, y + 0.04, radius=0.48)

    # 4. Tactical plain white "12" forward of fuselage star (y in [-2.22, -1.52], z in [-0.14, +0.34])
    #    Reads left-to-right cleanly on BOTH port (nx < 0) and starboard (nx > 0) flanks!
    m_12 = draw_text_mask("12", 360, 220, stroke=28)
    v_num = (0.34 - z) / 0.48

    # Port (-X): looking at port flank, nose (+Y) is LEFT, tail (-Y) is RIGHT -> u increases with -Y
    port_m = on_fside & (nx < -0.52)
    u_12_p = (-1.52 - y) / 0.70
    base = np.where((port_m & (sample_mask(m_12, u_12_p, v_num) > 0.4))[..., None], COL_STAR_WHITE, base)

    # Starboard (+X): looking at starboard flank, tail (-Y) is LEFT, nose (+Y) is RIGHT -> u increases with +Y
    stbd_m = on_fside & (nx > 0.52)
    u_12_s = (y - (-2.22)) / 0.70
    base = np.where((stbd_m & (sample_mask(m_12, u_12_s, v_num) > 0.4))[..., None], COL_STAR_WHITE, base)

    # 5. Duralumin cowling panel lines + Dzus rivets, plywood wing seams, walkway scuffs, M-105PA soot & ShKAS cordite
    gx_p = np.abs(np.sin(x * math.pi / 0.64))
    gy_p = np.abs(np.sin(y * math.pi / 0.58))
    metal_cowl = tag == 0
    ply_wing = (tag == 1) & (~is_ventral_bath) & (~is_mast)
    seam_cowl = metal_cowl & ((gx_p < 0.020) | (gy_p < 0.020))
    seam_wing = ply_wing & ((gx_p < 0.014) | (gy_p < 0.014))
    # Subtle Dzus fastener rivets along cowling panel seams
    rivet_y = np.abs(np.sin(y * math.pi / 0.085))
    rivet_x = np.abs(np.sin(x * math.pi / 0.085))
    rivets = metal_cowl & (
        ((gx_p < 0.065) & (gx_p > 0.028) & (rivet_y < 0.14))
        | ((gy_p < 0.065) & (gy_p > 0.028) & (rivet_x < 0.14))
    )
    base = np.where(seam_cowl[..., None], base * 0.76, base)
    base = np.where(seam_wing[..., None], base * 0.87, base)
    base = np.where(rivets[..., None], base * 0.90 + 0.02, base)

    # Port wing-root boarding walkway wear
    walk = (
        ply_wing
        & (nz > 0.55)
        & (x < -0.52)
        & (x > -1.08)
        & (y > -1.05)
        & (y < 0.10)
    )
    base = np.where(walk[..., None], base * 0.84 + COL_WALK_WEAR * 0.16, base)

    # Klimov M-105PA soot: one plume aft of each outlet, wider and thinner with distance, no hard edge anywhere
    side_f = np.clip((np.abs(nx) - 0.35) / 0.25, 0.0, 1.0) * ((tag == 0) | (tag == 5))
    soot_a = np.zeros((h, w), dtype=np.float32)
    for y_exit, size in OUTLETS:
        run = y_exit + 0.03 - y
        width = 0.030 * size + 0.030 * np.clip(run, 0.0, 4.0)
        plume = np.clip(run / 0.06, 0.0, 1.0) * np.exp(-np.clip(run, 0.0, 9.0) / 0.95) * np.exp(-(((z - OUTLET_Z + 0.015 * run) / width) ** 2))
        soot_a = 1.0 - (1.0 - soot_a) * (1.0 - 0.42 * size * plume)
    soot_a *= side_f
    base = base * (1.0 - soot_a[..., None]) + COL_SOOT * soot_a[..., None]

    # Twin 7.62 mm ShKAS cordite in the troughs ahead of the muzzles (y 2.215)
    cord_a = (
        ((tag == 0) & (nz > 0.2)) * 0.30 * np.clip((y - 2.10) / 0.12, 0.0, 1.0) * np.clip((2.62 - y) / 0.25, 0.0, 1.0)
        * np.exp(-(((np.abs(x) - GUN_X) / 0.030) ** 2))
    )
    base = base * (1.0 - cord_a[..., None]) + COL_SOOT * cord_a[..., None]

    # 6. Ambient Occlusion & Height-Derived Tangent-Space Normal Map + ORM
    ao_path = cache / "ao_raw.png"
    if ao_path.exists():
        ao_im = Image.open(ao_path).convert("L").resize((w, h), Image.BILINEAR)
        ao = np.asarray(ao_im, dtype=np.float32) / 255.0
    else:
        ao = np.ones((h, w), dtype=np.float32)
    ao = np.clip(0.36 + 0.64 * ao, 0.0, 1.0)
    base = np.clip(base * (0.76 + 0.24 * ao[..., None]), 0.0, 1.0)

    height = np.zeros((h, w), dtype=np.float32)
    height = np.where(seam_cowl, -0.40, height)
    height = np.where(seam_wing, -0.22, height)
    height = np.where(rivets, -0.14, height)
    height = np.where(rear_fab, 0.30 * stringer, height)
    height = np.where(ctrl_fab, 0.26 * ctrl_rib, height)
    dx_h = np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)
    dy_h = np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)
    strength = 1.6
    nnx = -dx_h * strength
    nny = dy_h * strength
    nnz = np.ones_like(nnx)
    inv_l = 1.0 / np.sqrt(nnx * nnx + nny * nny + nnz * nnz + 1e-8)
    normal_rgb = np.stack([nnx * inv_l * 0.5 + 0.5, nny * inv_l * 0.5 + 0.5, nnz * inv_l * 0.5 + 0.5], axis=-1)
    normal_rgb = np.where(valid[..., None], normal_rgb, np.array([0.5, 0.5, 1.0], dtype=np.float32))

    # ORM: R=AO, G=Roughness (fabric ~0.78, plywood ~0.60, metal cowl ~0.48, soot ~0.88), B=Metallic
    rough = np.full((h, w), 0.58, dtype=np.float32)
    rough = np.where(metal_cowl | is_spin, 0.48, rough)
    rough = np.where(ply_wing, 0.60, rough)
    rough = np.where(rear_fab | ctrl_fab, 0.78, rough)
    rough = np.where(is_well, 0.66, rough)
    rough = rough + (0.88 - rough) * np.clip((soot_a + cord_a) * 1.6, 0.0, 1.0)
    rough = np.where(tag == 4, 0.46, rough)
    metal = np.where(metal_cowl, 0.11, 0.03).astype(np.float32)
    orm = np.stack([ao, rough, metal], axis=-1)

    albedo_u8 = np.clip(base * 255.0, 0, 255).astype(np.uint8)
    normal_u8 = np.clip(normal_rgb * 255.0, 0, 255).astype(np.uint8)
    orm_u8 = np.clip(orm * 255.0, 0, 255).astype(np.uint8)
    ao_u8 = np.clip(ao * 255.0, 0, 255).astype(np.uint8)

    Image.fromarray(albedo_u8, "RGB").save(tex_dir / "yak1_paint_albedo.png")
    Image.fromarray(normal_u8, "RGB").save(tex_dir / "yak1_camo_normal.png")
    Image.fromarray(orm_u8, "RGB").resize((w // 2, h // 2), Image.BILINEAR).save(tex_dir / "yak1_camo_orm.png")
    Image.fromarray(ao_u8, "L").resize((w // 2, h // 2), Image.BILINEAR).save(tex_dir / "yak1_camo_ao.png")
    print(f"[yak1-skin] wrote {w}x{h} PBR maps to {tex_dir}")


if __name__ == "__main__":
    main()
