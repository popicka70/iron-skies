"""Build the Polikarpov Po-2 (U-2VS "Night Witches") open front pilot hero 3D cockpit GLB (Spec 0117).

Fitted directly to `po2_lod0.glb` exterior BVHs (`Canopy`, `FuselageFront`, `FuselageCenter`,
`FuselageRear`) so the authentic open front cockpit — padded brown leather coaming collar,
compact 3-panel triplex wrap windscreen, varnished birch-plywood interior ribs & floorboards,
exposed control cables, simple VVS metric M-11D instrument panel (`Fit.VvsFighter` 1:1 dials),
wooden/steel control column, wooden rudder bar, port throttle/mixture quadrant, stabilizer trim
wheel, and starboard DER bomb-release salvo rack — passes
`check_cockpit_geometry.py --aircraft po2 --strict-controls` with zero defects.

100% original procedural geometry, seamless 512x512 varnished birch-plywood / crinkle enamel /
leather / ribbed-rubber PBR surface maps + vertex ContactAO, and 2048x2048 VVS metric M-11D
dial & placard atlas calibrated 1:1 to `FighterCockpit.cs` `Fit.VvsFighter` (Protected, ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_po2_cockpit.py
"""

from __future__ import annotations

import argparse
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path

_GEN_MAPS_MODE = "--gen-maps-dir" in sys.argv
if not _GEN_MAPS_MODE:
    import bpy
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from aircraft_common import (  # noqa: E402
        box,
        cylinder,
        cylinder_between,
        export_glb,
        image_material,
        join_cockpit_meshes,
        join_meshes,
        material,
        mesh_object,
        new_collection,
        reset_scene,
        tube_from_points,
    )
    from cockpit_card_audit import (  # noqa: E402
        CardRegistry,
        audit_cards,
        create_card,
        pilot_eye_blender,
        placard_uv_corners,
        set_card_uvs,
        unregistered_atlas_objects,
    )
    from build_spitfire_cockpit import bake_contact_ao  # noqa: E402


# ---------------------------------------------------------------------------
# 2048x2048 VVS Metric M-11D Dial & Placard Atlas (Fit.VvsFighter 1:1)
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "po2"
ART_PX = 512

# Authoritative pilot eye datum (Blender frame: +X stbd, +Y nose, +Z up)
# Mirrors Godot (0.0, 0.720, 0.140) in SpitfireCockpitMotionModel & measure_windscreen_geometry.py.
EYE_BLENDER = (0.000, -0.140, 0.720)

# Front 3-panel open-cockpit wrap windscreen (exact match to build_po2.py WS_* constants!)
WS_BOT_Z = 0.562
WS_TOP_Z = 0.816
WS_CTR_HW_BOT = 0.128
WS_CTR_HW_TOP = 0.114
WS_CTR_Y_BOT = 0.432
WS_CTR_Y_TOP = 0.312
WS_SIDE_HW_BOT = 0.232
WS_SIDE_HW_TOP = 0.205
WS_SIDE_Y_BOT = 0.258
WS_SIDE_Y_TOP = 0.185

# (title, unit, marks, angles_cw_from_12, minor_divisions)
PO2_DIALS: dict[str, tuple] = {
    # FighterCockpit.cs Fit.VvsFighter: US-800 50..800 km/h -> [-144, -132, -116, -96, -54, -12, 30, 72, 112, 150]
    "Airspeed": (
        "US-800", "KM/H",
        (50, 100, 150, 200, 300, 400, 500, 600, 700, 800),
        (-144, -132, -116, -96, -54, -12, 30, 72, 112, 150),
        2,
    ),
    "Horizon": ("AGP-2", "", (), (), 1),
    # FighterCockpit.cs Fit.VvsFighter: VAR-30 -30..+30 m/s -> [-139, -107, -71, -43, 0, 43, 71, 107, 139]
    "Climb": (
        "VAR-30", "M/S",
        ("30", "20", "10", "5", "0", "5", "10", "20", "30"),
        (-139, -107, -71, -43, 0, 43, 71, 107, 139),
        2,
    ),
    # Metric VD-12 altimeter: 0..1000 m main needle, 0..10 km thousands sub-needle
    "Altitude": ("VD-12", "100 M", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "KM", tuple(range(10)), tuple(range(0, 360, 36)), 2),
    "Direction": ("GPK-48", "", (), (), 1),
    "Turn": ("UP-2", "L           R", (), (), 1),
    "Compass": (
        "KI-11", "",
        ("N", "3", "6", "E", "12", "15", "S", "21", "24", "W", "30", "33"),
        tuple(range(0, 360, 30)),
        3,
    ),
    # FighterCockpit.cs Fit.VvsFighter: Linear(rpm, 0, 3500, -135, 135) (M-11D max 1760 RPM)
    "Rpm": (
        "TE-22", "RPM x100",
        (0, 5, 10, 15, 20, 25, 30, 35),
        tuple(-135.0 + 270.0 * v / 35.0 for v in range(0, 36, 5)),
        5,
    ),
    # FighterCockpit.cs Fit.VvsFighter: Linear(mapMmHg, 300, 1600, -135, 135)
    "Boost": (
        "MV-16", "MM HG",
        (300, 500, 700, 900, 1100, 1300, 1500),
        tuple(-135.0 + 270.0 * (v - 300.0) / 1300.0 for v in (300, 500, 700, 900, 1100, 1300, 1500)),
        2,
    ),
    # FighterCockpit.cs Fit.VvsFighter (air-cooled CoolantMaxC=235>140): Linear(chtC, 0, 300, -135, 135)
    "Coolant": (
        "TCT-9", "CHT °C",
        (0, 50, 100, 150, 200, 250, 300),
        tuple(range(-135, 136, 45)),
        2,
    ),
    # FighterCockpit.cs Fit.VvsFighter: Linear(oilC, 0, 120, -135, 135)
    "OilTemp": (
        "TM-41", "OIL °C",
        (0, 20, 40, 60, 80, 100, 120),
        tuple(range(-135, 136, 45)),
        2,
    ),
    # Static nominal M-11D oil pressure (kg/cm^2)
    "OilPressure": (
        "EM-10", "KG/CM2",
        (0, 2, 4, 6, 8, 10),
        (-135, -81, -27, 27, 81, 135),
        4,
    ),
    # FighterCockpit.cs Fit.VvsFighter: Linear(fuelFrac, 0, 1, -135, 135) (Po-2 90 kg / 126 L)
    "Fuel": (
        "BENZIN", "LITRES",
        (0, 30, 60, 90, 126),
        (-135, -67.5, 0, 67.5, 135),
        4,
    ),
    "Clock": ("AChS-1", "VVS", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
}

# Authentic M-11D operating arcs matching Fit.VvsFighter exact sweeps
PO2_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(-92, 150, (206, 48, 38))],  # Po-2 Vne 210 km/h
    # M-11D: green 1300..1650 RPM (-34.7..-7.7), amber 1650..1760 (-7.7..+0.8), red >1760
    "Rpm": [(-34.7, -7.7, (56, 158, 72)), (-7.7, 1.0, (216, 170, 44)), (1.0, 135.0, (206, 48, 38))],
    "Boost": [(-72.0, -39.0, (56, 158, 72)), (-39.0, -24.0, (216, 170, 44))],
    # M-11D CHT: green 110..200 C (-36..+45), amber 200..235 (+45..+76.5), red >235
    "Coolant": [(-36.0, 45.0, (56, 158, 72)), (45.0, 76.5, (216, 170, 44)), (76.5, 135.0, (206, 48, 38))],
    "OilTemp": [(-22.5, 67.5, (56, 158, 72)), (67.5, 95.0, (216, 170, 44)), (95.0, 135.0, (206, 48, 38))],
    "OilPressure": [(-27.0, 54.0, (56, 158, 72)), (-135.0, -81.0, (206, 48, 38))],
    "Fuel": [(-135.0, -90.0, (206, 48, 38))],
}

STATIC_POINTERS: dict[str, float] = {
    "OilPressure": 8.0,  # ~5.3 kg/cm^2 M-11D oil pressure
}

# Authentic VVS Po-2 (U-2VS) technical placards: (line1, line2, aspect_w_over_h, style)
PO2_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Limits": ("PO-2 (U-2VS) · M-11D 115 HP", "VNE 210 KM/H · 1760 RPM MAX", 4.2, "dark"),
    "Power": ("M-11D THROTTLE · MIX", "GAZ  ·  VYSOТN. KORR.", 3.4, "dark"),
    "Trim": ("STABILIZER TRIM", "NOSE DN · NEUTRAL · UP", 3.4, "dark"),
    "FuelCock": ("FUEL COCK", "MAIN 126 L · OFF", 3.2, "dark"),
    "Ignition": ("MAGNETO M-11D", "OFF · M1 · M2 · M1+2", 3.4, "dark"),
    "BombSalvo": ("DER-31 BOMB RACKS", "FAB-50 / FAB-100 RELEASE", 3.4, "dark"),
    "Electrical": ("NIGHT COCKPIT LAMPS", "DASH · NAV · COMPASS", 3.4, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(PO2_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(PO2_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS, f"Atlas overflow: {len(ATLAS_SLOTS)}"


def _load_pil_font(size: int):
    from cockpit_card_audit import load_font
    return load_font(size)


def _draw_radial_bezel_shadow(tile, c: float) -> None:
    px = tile.load()
    inv_c = 1.0 / c
    for y in range(ART_PX):
        dy = (y - c) * inv_c
        dy2 = dy * dy
        for x in range(ART_PX):
            dx = (x - c) * inv_c
            r = math.sqrt(dx * dx + dy2)
            if r > 0.74:
                t = min(1.0, (r - 0.74) / 0.26)
                shade = 1.0 - 0.48 * (t * t)
            else:
                shade = 1.0 + 0.04 * (1.0 - r / 0.74)
            bezel_dir = max(0.0, (-dx * 0.35 - dy * 0.85))
            if r > 0.80:
                t2 = min(1.0, (r - 0.80) / 0.20)
                shade *= 1.0 - 0.22 * t2 * bezel_dir
            r0, g0, b0 = px[x, y]
            px[x, y] = (
                max(0, min(255, int(r0 * shade))),
                max(0, min(255, int(g0 * shade))),
                max(0, min(255, int(b0 * shade))),
            )


def generate_po2_atlas(path: str) -> None:
    """Paint the 2048x2048 7x7 VVS metric M-11D dial & placard atlas."""
    from PIL import Image, ImageDraw
    from cockpit_card_audit import WIDE_STRIP_ASPECT, fit_font, letterbox_square, strip_size, wide_strip

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (18, 22, 24))
    fonts = {s: _load_pil_font(s) for s in (15, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36, 42)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(PO2_DIALS.items()):
        rng = random.Random(idx * 179 + 461943)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(16, 25) for _ in range(48 * 48)])
        fine = Image.new("L", (160, 160))
        fine.putdata([rng.randrange(0, 6) for _ in range(160 * 160)])
        base_l = coarse.resize((ART_PX, ART_PX), Image.Resampling.BICUBIC)
        fine_l = fine.resize((ART_PX, ART_PX), Image.Resampling.BILINEAR)
        tile = Image.new("RGB", (ART_PX, ART_PX))
        bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
        for yy in range(ART_PX):
            for xx in range(ART_PX):
                v = bpx[xx, yy] + fpx[xx, yy] - 2
                tpx[xx, yy] = (max(10, v - 1), max(12, v + 1), max(13, v + 2))

        draw = ImageDraw.Draw(tile)
        ink = (224, 242, 230)
        muted = (154, 178, 170)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(54, 62, 66), width=2)
        for a0, a1, col in PO2_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=10)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 188)), fill=ink, width=8)
            fsize = 34 if len(marks) <= 7 else (28 if len(marks) <= 10 else 24)
            num_r = 148 if len(marks) <= 10 else 156
            draw.text(dial_pt(angle, num_r), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle and divisions > 1:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2)
                        r_in = 198 if is_half else 208
                        draw.line(
                            (dial_pt(sub, 223), dial_pt(sub, r_in)),
                            fill=ink if is_half else muted,
                            width=4 if is_half else 3,
                        )

        if name not in {"Horizon", "Direction", "Compass", "AltitudeThousands"}:
            for sx, sy in ((c - 26, c + 50), (c + 26, c + 50)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(44, 50, 52), outline=(82, 90, 92), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(16, 18, 20), width=2)

        if label:
            f_lbl = fonts[22 if len(label) > 10 else 28]
            draw.text((c, 186), label, font=f_lbl, fill=ink, anchor="mm")
        if unit:
            draw.text((c, 326), unit, font=fonts[20 if len(unit) > 8 else 24], fill=muted, anchor="mm")

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                w = 6 if ang in (-30, 0, 30) else 4
                r_in = 184 if ang == 0 else 194
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=w)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)
        elif name == "Turn":
            draw.arc((88, 174, 424, 376), 38, 142, fill=(54, 62, 64), width=22)
            draw.arc((88, 174, 424, 376), 39, 141, fill=muted, width=7)
            for xx in (216, 296):
                draw.line((xx, 336, xx, 380), fill=ink, width=6)
            for ang in (-45, -22.5, 0, 22.5, 45):
                r_in = 190 if ang in (-45, 0, 45) else 204
                draw.line((dial_pt(ang, 222), dial_pt(ang, r_in)), fill=ink, width=5)
        elif name == "Direction":
            draw.rounded_rectangle((78, 140, 434, 356), radius=18, fill=(24, 28, 30), outline=muted, width=4)
            draw.polygon([(c, 152), (c - 12, 128), (c + 12, 128)], fill=ink)
            draw.text((c, 392), "GYRO COMPASS", font=fonts[20], fill=muted, anchor="mm")
        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(70, 82, 84), width=3)
            for off in (-18, 18):
                draw.line((c + off, c - 122, c + off, c + 122), fill=(158, 184, 174), width=4)
            draw.line((c - 58, c, c + 58, c), fill=(116, 126, 124), width=3)
            draw.polygon([(c, c - 128), (c - 10, c - 108), (c + 10, c - 108)], fill=ink)
        elif name == "Altitude":
            draw.rounded_rectangle((c + 56, c - 24, c + 144, c + 24), radius=7,
                                   fill=(26, 32, 34), outline=muted, width=3)
            draw.text((c + 100, c), "760", font=fonts[20], fill=ink, anchor="mm")

        if name in STATIC_POINTERS:
            pa = STATIC_POINTERS[name]
            px1, py1 = dial_pt(pa, 176)
            px0, py0 = dial_pt(pa + 180, 38)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(32, 38, 40), outline=ink, width=3)
        elif name == "Clock":
            for ang, r_l, w_l in ((306.0, 120, 10), (68.0, 168, 7), (18.0, 192, 3)):
                draw.line((c, c, *dial_pt(ang, r_l)), fill=ink, width=w_l)
            draw.ellipse((c - 13, c - 13, c + 13, c + 13), fill=(32, 38, 40), outline=ink, width=3)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    for name, (l1, l2, aspect, _style) in PO2_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg = (24, 24, 22)
        fg1, fg2, brd = (232, 238, 224), (176, 186, 170), (146, 144, 128)
        strip = Image.new("RGB", (w_px, h_px), bg)
        d = ImageDraw.Draw(strip)
        d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=5)
        for rx, ry in ((24, 24), (w_px - 24, 24), (24, h_px - 24), (w_px - 24, h_px - 24)):
            d.ellipse((rx - 7, ry - 7, rx + 7, ry + 7), fill=brd, outline=(14, 16, 14), width=2)
        f1 = fit_font(_load_pil_font, d, l1, max(22, int(h_px * 0.36)), w_px - 88)
        f2 = fit_font(_load_pil_font, d, l2, max(16, int(h_px * 0.24)), w_px - 88)
        d.text((w_px * 0.5, h_px * 0.32), l1, font=f1, fill=fg1, anchor="mm")
        d.line((34, h_px * 0.55, w_px - 34, h_px * 0.55), fill=brd, width=3)
        d.text((w_px * 0.5, h_px * 0.77), l2, font=f2, fill=fg2, anchor="mm")
        if aspect >= WIDE_STRIP_ASPECT:
            strip = wide_strip(_load_pil_font, (w_px, h_px), l1, l2, strip.getpixel((0, 0)), fg1, brd)
        paste_tile(slot, letterbox_square(strip, strip.getpixel((0, 0))))

    Path(path).parent.mkdir(parents=True, exist_ok=True)
    atlas.save(path)


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize seamless 512x512 birch-plywood / crinkle enamel / leather / frame / rubber PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(181943)
    n = 512

    def _tile_noise(scale: int) -> np.ndarray:
        grid = rng.normal(0.0, 1.0, (scale, scale)).astype(np.float32)
        img = Image.fromarray(((grid - grid.min()) / max(1e-5, grid.max() - grid.min()) * 255).astype(np.uint8))
        up = np.asarray(img.resize((n, n), Image.Resampling.BICUBIC), dtype=np.float32) / 255.0
        return up - up.mean()

    def _height_to_normal(h: np.ndarray, strength: float) -> np.ndarray:
        dx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * 0.5 * strength
        dy = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * 0.5 * strength
        nz = np.ones_like(h)
        nx, ny = -dx, dy  # OpenGL: green points up, array rows run down
        inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
        rgb = np.stack([(nx * inv * 0.5 + 0.5), (ny * inv * 0.5 + 0.5), (nz * inv * 0.5 + 0.5)], axis=-1)
        return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)

    # 1. Matte Charcoal Crinkle Instrument Panel Enamel
    crinkle_h = 0.55 * _tile_noise(164) + 0.34 * _tile_noise(96) + 0.20 * _tile_noise(32)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(28 + crinkle_h * 18, 14, 50)
    crinkle_albedo[..., 1] = np.clip(30 + crinkle_h * 18, 15, 52)
    crinkle_albedo[..., 2] = np.clip(30 + crinkle_h * 18, 15, 52)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.2)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(178 + crinkle_h * 24, 140, 224)
    crinkle_orm[..., 2] = 18

    # 2. Authentic Varnished Soviet Birch Plywood Interior (warm amber-honey grain with subtle A-14 wear)
    u = np.linspace(0.0, math.tau * 18.0, n, endpoint=False, dtype=np.float32)
    v = np.linspace(0.0, math.tau * 3.0, n, endpoint=False, dtype=np.float32)
    grain_wave = np.sin(u[None, :] + 2.4 * _tile_noise(12) + 0.6 * np.sin(v[:, None]))
    ply_h = 0.38 * grain_wave + 0.34 * _tile_noise(48) + 0.28 * _tile_noise(16)
    ply_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    ply_albedo[..., 0] = np.clip(124 + ply_h * 24, 82, 166)
    ply_albedo[..., 1] = np.clip(92 + ply_h * 20, 58, 128)
    ply_albedo[..., 2] = np.clip(56 + ply_h * 14, 34, 84)
    ply_nrm = _height_to_normal(ply_h, 1.45)
    ply_orm = np.zeros((n, n, 3), dtype=np.uint8)
    ply_orm[..., 0] = 255
    ply_orm[..., 1] = np.clip(148 + ply_h * 26, 108, 194)
    ply_orm[..., 2] = 6

    # 3. Darker Varnished Spruce Stringers & Floorboards
    wood_h = 0.44 * grain_wave + 0.32 * _tile_noise(64) + 0.24 * _tile_noise(14)
    wood_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    wood_albedo[..., 0] = np.clip(92 + wood_h * 20, 58, 130)
    wood_albedo[..., 1] = np.clip(64 + wood_h * 16, 38, 96)
    wood_albedo[..., 2] = np.clip(38 + wood_h * 10, 22, 60)
    wood_nrm = _height_to_normal(wood_h, 1.65)
    wood_orm = np.zeros((n, n, 3), dtype=np.uint8)
    wood_orm[..., 0] = 255
    wood_orm[..., 1] = np.clip(160 + wood_h * 24, 120, 206)
    wood_orm[..., 2] = 4

    # 4. Windscreen Frame Dark Steel (matte painted U-channel steel)
    frame_h = 0.24 * _tile_noise(96) + 0.42 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(38 + frame_h * 14, 22, 58)
    frame_albedo[..., 1] = np.clip(42 + frame_h * 14, 24, 62)
    frame_albedo[..., 2] = np.clip(42 + frame_h * 14, 24, 62)
    frame_nrm = _height_to_normal(frame_h, 1.35)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(134 + frame_h * 24, 98, 178)
    frame_orm[..., 2] = 68

    # 5. Padded Brown Cowhide Leather (coaming rim & seat cushion)
    leath_h = 0.48 * _tile_noise(128) + 0.36 * _tile_noise(32) + 0.16 * _tile_noise(10)
    leath_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    leath_albedo[..., 0] = np.clip(68 + leath_h * 18, 42, 98)
    leath_albedo[..., 1] = np.clip(38 + leath_h * 12, 22, 58)
    leath_albedo[..., 2] = np.clip(22 + leath_h * 8, 12, 36)
    leath_nrm = _height_to_normal(leath_h, 2.2)
    leath_orm = np.zeros((n, n, 3), dtype=np.uint8)
    leath_orm[..., 0] = 255
    leath_orm[..., 1] = np.clip(182 + leath_h * 24, 144, 224)
    leath_orm[..., 2] = 4

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_albedo, crinkle_nrm, crinkle_orm),
        ("plywood", ply_albedo, ply_nrm, ply_orm),
        ("spruce", wood_albedo, wood_nrm, wood_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
        ("leather", leath_albedo, leath_nrm, leath_orm),
    ):
        p_a = str(tmp_dir / f"{key}_alb.png")
        p_n = str(tmp_dir / f"{key}_nrm.png")
        p_o = str(tmp_dir / f"{key}_orm.png")
        Image.fromarray(alb, "RGB").save(p_a)
        Image.fromarray(nrm, "RGB").save(p_n)
        Image.fromarray(orm, "RGB").save(p_o)
        out[key] = (p_a, p_n, p_o)
    return out


# ---------------------------------------------------------------------------
# Exterior LOD0 BVH Extraction
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    reset_scene()
    res = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in res:
        raise RuntimeError(f"Could not import {exterior_path}: {res}")

    for name in ("Canopy", "FuselageFront", "FuselageCenter", "FuselageRear"):
        if bpy.data.objects.get(name) is None:
            raise RuntimeError(f"Exterior {exterior_path} missing {name}")

    def make_bvh(names: tuple[str, ...]) -> BVHTree:
        verts, tris, off = [], [], 0
        for n in names:
            obj = bpy.data.objects.get(n)
            if obj is None or obj.type != "MESH":
                continue
            obj.data.calc_loop_triangles()
            mw = obj.matrix_world
            verts.extend(mw @ v.co for v in obj.data.vertices)
            tris.extend(
                (t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off)
                for t in obj.data.loop_triangles
            )
            off += len(obj.data.vertices)
        return BVHTree.FromPolygons(verts, tris, all_triangles=True)

    return {
        "canopy_bvh": make_bvh(("Canopy",)),
        "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
    }


def fuselage_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.2, y, z)), Vector((-1.0, 0.0, 0.0)), 1.5)
    if hit is not None:
        return abs(hit.x)
    loc, _, _, _ = fuse_bvh.find_nearest(Vector((0.38, y, z)))
    return abs(loc.x) if loc is not None else 0.38


# ---------------------------------------------------------------------------
# Po-2 Open-Cockpit Builder Context
# ---------------------------------------------------------------------------


class Po2ShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.animated_specs: list[tuple[str, list[bpy.types.Object], tuple[float, float, float], str | None]] = []
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        crinkle_alb, crinkle_nrm, crinkle_orm = surface_maps["crinkle"]
        ply_alb, ply_nrm, ply_orm = surface_maps["plywood"]
        spruce_alb, spruce_nrm, spruce_orm = surface_maps["spruce"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]
        leath_alb, leath_nrm, leath_orm = surface_maps["leather"]

        panel_face_mat = image_material(
            "Po2CockpitPanelFace", crinkle_alb, crinkle_nrm, uv_scale=4.5, orm_path=crinkle_orm,
        )
        panel_mat = image_material(
            "Po2PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.5, orm_path=crinkle_orm,
        )
        ply_mat = image_material(
            "Po2BirchPlywood", ply_alb, ply_nrm, uv_scale=2.2, orm_path=ply_orm,
        )
        spruce_mat = image_material(
            "Po2VarnishedSpruce", spruce_alb, spruce_nrm, uv_scale=2.6, orm_path=spruce_orm,
        )
        frame_mat = image_material(
            "Po2WindscreenFrame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm,
        )
        leather_mat = image_material(
            "Po2CowhideLeather", leath_alb, leath_nrm, uv_scale=3.5, orm_path=leath_orm,
        )

        self.mat = {
            "panel_face": panel_face_mat,
            "panel": panel_mat,
            "plywood": ply_mat,
            "spruce": spruce_mat,
            "frame": frame_mat,
            "leather": leather_mat,
            "black": material("Po2Bakelite", (.022, .022, .024), .36, .04),
            "bakelite_brown": material("Po2BakeliteBrown", (.072, .036, .022), .42, .03),
            "steel": material("Po2Steel", (.28, .31, .33), .34, .82),
            "alloy": material("Po2Alloy", (.48, .50, .52), .30, .86),
            "zinc": material("Po2Fasteners", (.30, .32, .33), .40, .68),
            "brass": material("Po2Brass", (.44, .29, .088), .34, .84),
            "red": material("Po2Red", (.48, .038, .022), .40, .05),
            "yellow": material("Po2Yellow", (.74, .48, .032), .44, .02),
            "green": material("Po2Green", (.08, .28, .12), .54, .06),
            "webbing": material("Po2Webbing", (.34, .29, .18), .88, .0, double_sided=True),
            "rubber": material("Po2Rubber", (.045, .046, .046), .86, .02),
            "ink": material("Po2Needle", (.82, .92, .84), .50, .04),
            "glass": material("CockpitGlass", (.58, .76, .72), .12, alpha=.12, double_sided=True),
            "dial": image_material("Po2DialAtlas", atlas_path, roughness=.66, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key in {"glass", "dial"}:
                continue
            self._wire_vertex_ao(mat)

    @staticmethod
    def _wire_vertex_ao(mat: bpy.types.Material) -> None:
        if not mat.use_nodes:
            return
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        bsdf = nodes.get("Principled BSDF")
        if bsdf is None:
            return
        vcol = nodes.new("ShaderNodeVertexColor")
        vcol.layer_name = "Color"
        mix = nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.blend_type = "MULTIPLY"
        mix.inputs["Factor"].default_value = 1.0
        base_in = bsdf.inputs["Base Color"]
        if base_in.is_linked:
            src = base_in.links[0].from_socket
            links.remove(base_in.links[0])
            links.new(src, mix.inputs["A"])
        else:
            mix.inputs["A"].default_value = base_in.default_value
        links.new(vcol.outputs["Color"], mix.inputs["B"])
        links.new(mix.outputs["Result"], base_in)

    def mesh(self, name: str, verts, faces, mat_key: str, smooth: bool = False, split_deg: float = 36.0):
        return mesh_object(name, verts, faces, self.group, self.mat[mat_key], smooth=smooth, split_angle_deg=split_deg)

    def card(self, name: str, verts, faces, mat_key: str, facing: str = "eye", kind: str | None = None):
        obj = create_card(self.group, name, verts, faces, self.mat[mat_key])
        if kind is None:
            kind = ("needle" if name.startswith("Needle")
                    else "rotor" if name in {"DirectionCard", "CompassCard"} else "card")
        self.cards.add(obj, facing, kind)
        return obj

    def placard_uv_map(self, slot_key: str):
        spec = PO2_PLACARDS.get(slot_key)
        if spec is None:
            return ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        return placard_uv_corners(spec[2])

    def audit_cards(self) -> None:
        stray = unregistered_atlas_objects(self.group, self.cards, [self.mat["dial"]])
        if stray:
            raise RuntimeError("atlas cards built outside card(): " + ", ".join(o.name for o in stray))
        audit_cards(self.cards, pilot_eye_blender(CARD_AUDIT_ID), CARD_AUDIT_ID)

    @staticmethod
    def bevel(obj, width: float, segments: int = 2):
        if width > 0:
            mod = obj.modifiers.new("Machined edges", "BEVEL")
            mod.width, mod.segments = width, segments
        return obj

    def box(self, name: str, xyz, size, mat_key: str, edge: float = .0025, rotation=(0, 0, 0), smooth: bool = False):
        obj = self.bevel(box(name, xyz, size, self.group, self.mat[mat_key], rotation), edge)
        if smooth:
            for p in obj.data.polygons:
                p.use_smooth = True
        return obj

    def tube(self, name: str, points, radius: float, mat_key: str, resolution: int = 2):
        return tube_from_points(name, points, radius, self.group, self.mat[mat_key], resolution)

    def rod(self, name: str, start, end, r: float, mat_key: str, n: int = 16):
        return cylinder_between(name, start, end, r, self.group, self.mat[mat_key], vertices=n)

    def disk(self, name: str, xyz, r: float, depth: float, mat_key: str, n: int = 24, axis=(0, 1, 0)):
        return cylinder(name, xyz, r, depth, self.group, self.mat[mat_key], axis=axis, vertices=n)

    def plate(self, name: str, xz, y: float, depth: float, mat_key: str, edge: float = .0025):
        n = len(xz)
        faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
        faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
        return self.bevel(
            self.mesh(name, [(x, y + off, z) for off in (0, depth) for x, z in xz], faces, mat_key),
            edge,
        )

    def slab(self, name: str, outline, thickness, mat_key: str):
        n = len(outline)
        faces = [tuple(range(n)), tuple(range(2 * n - 1, n - 1, -1))]
        faces += [(i, n + i, n + (i + 1) % n, (i + 1) % n) for i in range(n)]
        verts = [tuple(p) for p in outline] + [tuple(p + thickness) for p in outline]
        return self.mesh(name, verts, faces, mat_key)

    def strip(self, name: str, a, b, width: float, depth: float, mat_key: str):
        a_v, b_v = Vector(a), Vector(b)
        obj = self.box(name, (a_v + b_v) / 2, (width, (b_v - a_v).length, depth), mat_key, min(width, depth) * .22)
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = (b_v - a_v).to_track_quat("Y", "Z")
        return obj

    def screw(self, p, r: float = .0028, axis=(0, -1, 0), mat_key: str = "zinc"):
        self.disk("Screw head", p, r, .0020, mat_key, 8, axis)

    def skin(self, name: str, rings, mat_key: str, thickness: float = 0.0, smooth: bool = True):
        n = len(rings[0])
        obj = self.mesh(
            name,
            [v for ring in rings for v in ring],
            [(i * n + j, i * n + j + 1, (i + 1) * n + j + 1, (i + 1) * n + j)
             for i in range(len(rings) - 1) for j in range(n - 1)],
            mat_key,
            smooth,
        )
        if thickness:
            mod = obj.modifiers.new("Skin gauge", "SOLIDIFY")
            mod.thickness, mod.offset = thickness, 0
        return obj

    @staticmethod
    def circle(r: float, y: float = 0.0, segments: int = 36):
        return [(r * math.cos(math.tau * i / segments), y, r * math.sin(math.tau * i / segments))
                for i in range(segments)]

    def uv(self, name: str, u: float, v: float):
        i = self.slots[name]
        return (
            ((i % ATLAS_COLS) * ATLAS_CELL + 2 + (ATLAS_CELL - 4) * u) / ATLAS_SIZE,
            1.0 - ((i // ATLAS_COLS) * ATLAS_CELL + 2 + (ATLAS_CELL - 4) * (1.0 - v)) / ATLAS_SIZE,
        )

    def badge(self, name: str, corners, key: str | None = None):
        slot_key = key or name
        obj = self.card(name, corners, [(0, 1, 2, 3)], "dial")
        corner_uvs = self.placard_uv_map(slot_key)
        set_card_uvs(obj, lambda vi: self.uv(slot_key, *corner_uvs[vi]))
        self.atlas_objects.add(obj)
        return obj

    def placard_front(self, key: str, x: float, y: float, z: float, w: float, h: float, tilt_deg: float = 0.0):
        self.box(f"{key} backing", (x, y + .0024, z), (w + .004, .0040, h + .004), "steel", .0008,
                 rotation=(math.radians(tilt_deg), 0, 0))
        ct, st = math.cos(math.radians(tilt_deg)), math.sin(math.radians(tilt_deg))
        hw, hh = w * 0.5, h * 0.5
        pts = [
            (x - hw, y + hh * st, z - hh * ct),
            (x + hw, y + hh * st, z - hh * ct),
            (x + hw, y - hh * st, z + hh * ct),
            (x - hw, y - hh * st, z + hh * ct),
        ]
        return self.badge(f"{key} label", pts, key=key)

    def placard_side(self, key: str, x: float, y: float, z: float, len_y: float, h_z: float, normal_x: float = 1.0):
        nx = 1.0 if normal_x >= 0 else -1.0
        self.box(f"{key} plate", (x - nx * .0022, y, z), (.0036, len_y + .004, h_z + .004), "steel", .0008)
        hy, hz = len_y * 0.5, h_z * 0.5
        if nx > 0:
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
        else:
            pts = [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
        return self.badge(f"{key} label", pts, key=key)

    def pane(self, name: str, corners, add_live: bool = True):
        obj = self.card(name, corners, [tuple(range(len(corners)))], "glass", facing="any", kind="pane")
        uv = obj.data.uv_layers.new(name="UVMap").data
        if len(corners) == 4:
            corner_uvs = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        else:
            xs, zs = [p[0] for p in corners], [p[2] for p in corners]
            corner_uvs = [((x - min(xs)) / max(1e-5, max(xs) - min(xs)),
                           (z - min(zs)) / max(1e-5, max(zs) - min(zs)))
                          for x, z in zip(xs, zs)]
        for loop in obj.data.loops:
            uv[loop.index].uv = corner_uvs[loop.vertex_index]
        if add_live:
            self.live.append(obj)
        return obj

    def face(self, name: str, xyz, r: float, tile: str | None = None):
        verts = self.circle(r)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "panel")
        obj.location = xyz
        uv = obj.data.uv_layers.new(name="UVMap").data
        for loop in obj.data.loops:
            vx, _, vz = verts[loop.vertex_index]
            u, v = .5 + .5 * vx / r, .5 + .5 * vz / r
            uv[loop.index].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def face_oriented(self, name: str, ctr, r: float, normal_vec, up_vec, tile: str | None = None):
        n = Vector(normal_vec).normalized()
        up = Vector(up_vec)
        up = (up - n * up.dot(n)).normalized()
        right = up.cross(n).normalized()
        if right.cross(up).dot(n) < 0:
            right = -right
        c_v = Vector(ctr)
        segs = 32
        verts = [
            tuple(c_v + (right * math.cos(math.tau * i / segs) + up * math.sin(math.tau * i / segs)) * r)
            for i in range(segs)
        ]
        obj = self.card(name, verts, [tuple(range(segs))], "dial" if tile else "glass")
        uv = obj.data.uv_layers.new(name="UVMap").data
        for loop in obj.data.loops:
            a = math.tau * loop.vertex_index / segs
            u, v = .5 + .5 * math.cos(a), .5 + .5 * math.sin(a)
            uv[loop.index].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def needle(self, name: str, xyz, r: float, width: float = .0014):
        outline = [(-width, -.22 * r), (width, -.22 * r), (width, .54 * r),
                   (0, .93 * r), (-width, .54 * r)]
        obj = self.card(name, [(x, 0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
        obj.location = xyz
        self.live.append(obj)
        return obj

    def knob_sculpted(self, name: str, cx: float, cy: float, cz: float, rx: float, ry: float, rz: float, mat_key: str):
        n_u, n_v = 16, 8
        verts = []
        for i in range(n_v):
            phi = -math.pi * 0.5 + math.pi * i / (n_v - 1)
            cp, sp = math.cos(phi), math.sin(phi)
            sy = math.copysign(abs(sp) ** 0.72, sp)
            cr = abs(cp) ** 0.72
            for j in range(n_u):
                th = math.tau * j / n_u
                verts.append((cx + rx * cr * math.cos(th), cy + ry * sy, cz + rz * cr * math.sin(th)))
        faces = [
            (i * n_u + j, i * n_u + (j + 1) % n_u, (i + 1) * n_u + (j + 1) % n_u, (i + 1) * n_u + j)
            for i in range(n_v - 1) for j in range(n_u)
        ]
        return self.mesh(name, verts, faces, mat_key, smooth=True)

    def instrument(self, name: str, x: float, y: float, z: float, r: float, action: str | None = None,
                   bezel_mat: str = "black"):
        # Rear flange (+0.022 m) embeds deeply into the canted panel carrier so zero floating gap occurs
        profile = [
            (1.10, .022), (1.10, -.004), (1.07, -.0085), (1.03, -.0118),
            (.98, -.0128), (.92, -.0085), (.88, -.002),
        ]
        n = 28
        verts = [(x + vx, yy, z + vz) for rr, off in profile for vx, yy, vz in self.circle(rr * r, y + off, n)]
        obj = self.mesh(
            f"{name} bezel",
            verts,
            [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
             for i in range(len(profile) - 1) for j in range(n)],
            bezel_mat,
            True,
        )
        obj.data.materials.append(self.mat["steel"])
        for poly in list(obj.data.polygons)[2 * n:3 * n]:
            poly.material_index = 1
        self.face(f"{name} dial", (x, y - .003, z), .93 * r, name)
        self.covers.append(self.face(f"{name} glass", (x, y - .0136, z), .89 * r))
        for dx in (-.79, .79):
            for dz in (-.78, .78):
                self.screw((x + dx * r, y - .003, z + dz * r), .0018)
        if action == "horizon":
            self.live.append(self.face("HorizonBall", (x, y - .007, z), .77 * r))
        elif action == "card":
            self.live.append(self.face("DirectionCard", (x, y - .007, z), .78 * r, "Compass"))
            self.box("Lubber index", (x, y - .0105, z + r * .68), (.0020, .003, .009), "ink", .0004)
        elif action:
            self.needle("Needle" + name, (x, y - .009, z), .89 * r)
            self.disk("Pointer boss", (x, y - .011, z), .0032, .0022, "black", 14)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Po2DialAtlas"), -1)
        mw = obj.matrix_world
        for poly in mesh.polygons:
            if poly.material_index == dial_idx:
                continue
            n = poly.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for li in poly.loop_indices:
                v = mw @ mesh.vertices[mesh.loops[li].vertex_index].co
                if az >= ax and az >= ay:
                    uv_data[li].uv = (v.x, v.y)
                elif ax >= ay:
                    uv_data[li].uv = (v.y, v.z)
                else:
                    uv_data[li].uv = (v.x, v.z)

    def _bake_vertex_ao(self, obj: bpy.types.Object) -> None:
        data = obj.data
        uv2 = data.uv_layers.get("ContactAO")
        if uv2 is None:
            return
        dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == "Po2DialAtlas"), -1)
        col_attr = data.color_attributes.get("Color")
        if col_attr is None:
            col_attr = data.color_attributes.new(name="Color", type="BYTE_COLOR", domain="CORNER")
        uv2_data = uv2.data
        rgba = [1.0] * (len(data.loops) * 4)
        for poly in data.polygons:
            is_dial = poly.material_index == dial_idx
            for li in poly.loop_indices:
                ao = 1.0 if is_dial else max(0.45, min(1.0, uv2_data[li].uv[0] * 1.06))
                base = li * 4
                rgba[base] = ao
                rgba[base + 1] = ao
                rgba[base + 2] = ao
                rgba[base + 3] = 1.0
        col_attr.data.foreach_set("color", rgba)

    def export(self, output: Path) -> None:
        self.audit_cards()
        for obj in self.covers:
            obj.data.materials[0] = self.mat["glass"]
        self.live.append(join_cockpit_meshes("GaugeGlazing", self.covers, self.group))
        for obj in list(self.group.objects):
            bpy.context.view_layer.objects.active = obj
            for mod in list(obj.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            if obj not in self.live:
                self._assign_cubic_uvs(obj)

        animated_nodes: dict[str, bpy.types.Object] = {}
        animated_pivots: dict[str, Vector] = {}
        for node_name, parts, pivot, parent_name in self.animated_specs:
            pivot_vec = Vector(pivot)
            joined = join_cockpit_meshes(node_name, parts, self.group)
            joined.data.name = node_name
            bpy.context.view_layer.objects.active = joined
            for mod in list(joined.modifiers):
                bpy.ops.object.modifier_apply(modifier=mod.name)
            mw = joined.matrix_world.copy()
            for v in joined.data.vertices:
                v.co = (mw @ v.co) - pivot_vec
            joined.matrix_world.identity()
            if parent_name is not None:
                joined.parent = animated_nodes[parent_name]
                joined.location = pivot_vec - animated_pivots[parent_name]
            else:
                joined.location = pivot_vec
            self._assign_cubic_uvs(joined)
            animated_nodes[node_name] = joined
            animated_pivots[node_name] = pivot_vec
            self.live.append(joined)

        structure = join_cockpit_meshes(
            "CockpitStructure",
            [o for o in self.group.objects if o not in self.live],
            self.group,
        )
        bpy.context.view_layer.objects.active = structure
        for mod in list(structure.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
        bpy.context.view_layer.update()

        ao_targets = [structure, *animated_nodes.values()]
        bvh_verts, bvh_tris = [], []
        vert_offset = 0
        for ao_obj in ao_targets:
            ao_data = ao_obj.data
            ao_data.calc_loop_triangles()
            mw = ao_obj.matrix_world
            bvh_verts.extend(mw @ v.co for v in ao_data.vertices)
            bvh_tris.extend(tuple(idx + vert_offset for idx in t.vertices) for t in ao_data.loop_triangles)
            vert_offset += len(ao_data.vertices)
        from mathutils.bvhtree import BVHTree as _BVH
        combined_bvh = _BVH.FromPolygons(bvh_verts, bvh_tris, all_triangles=True)
        for ao_obj in ao_targets:
            bake_contact_ao(ao_obj, combined_bvh)
            self._bake_vertex_ao(ao_obj)

        triangles = 0
        surfaces = 0
        for obj in self.group.objects:
            obj.data.calc_loop_triangles()
            triangles += len(obj.data.loop_triangles)
            surfaces += len(obj.data.materials)
        print(f"[po2-cockpit] {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Po-2 Birch-Plywood Tub, Leather Coaming, 3-Panel Windscreen, Panel & Controls
# ---------------------------------------------------------------------------

# Main instrument panel contour spanning x in [-0.305, +0.305], z in [0.215, 0.515]
PANEL_XZ = [
    (-.302, .220), (.302, .220), (.312, .350), (.295, .445),
    (.240, .498), (.140, .516), (-.140, .516), (-.240, .498),
    (-.295, .445), (-.312, .350),
]

PANEL_Y_MID = 0.275
PANEL_Z_MID = 0.375
PANEL_CANT = 0.420  # +22.8 deg lean -> panel normal aims cleanly at pilot eye (~16.9 deg < 25 deg!)


def y_panel(z: float) -> float:
    return PANEL_Y_MID + (z - PANEL_Z_MID) * PANEL_CANT


def build_plywood_tub_and_seat(c: Po2ShowcaseCockpit, ext: dict) -> None:
    """Build varnished birch-plywood open front cockpit tub, spruce longerons, floorboards & leather coaming.

    All vertices stay strictly inside `intrusion_box` (|x| <= 0.335, y in [-0.365, +0.435], z in [-0.50, +0.58]).
    """
    fuse_bvh = ext["fuselage_bvh"]

    # 1. Birch-plywood cockpit tub walls (y in [-0.360, +0.430], |x| <= 0.326)
    ys = [-0.360 + i * (0.430 - (-0.360)) / 22 for i in range(23)]

    def tub_x(y: float, z: float) -> float:
        ox = fuselage_outer_x(y, max(-0.45, min(0.45, z)), fuse_bvh)
        return min(0.324, max(0.24, ox - 0.056))

    rings = []
    for y in ys:
        z_bot = -0.455
        z_top = 0.525
        zs = [-0.430, -0.220, 0.040, 0.300, z_top]
        sb = [(0.0, y, z_bot)]
        for z in zs:
            sb.append((tub_x(y, z), y, z))
        pt = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(pt + sb)
    c.skin("Birch plywood cockpit tub", rings, "plywood", thickness=.008, smooth=True)

    # Forward firewall bulkhead (y = +0.428) closing nose bay cleanly
    fw_xz = [
        (-.316, -.450), (.316, -.450), (.322, .300), (.310, .520),
        (.220, .556), (-.220, .556), (-.310, .520), (-.322, .300),
    ]
    c.plate("Forward plywood firewall", fw_xz, 0.422, .012, "plywood", .002)

    # Forward arched birch-plywood top decking bridging panel top (y=+0.334, z=0.516) to windscreen sill (y=+0.430, z=0.562)
    coam_rings = [
        [(-.312, .330, .480), (-.240, .330, .512), (-.128, .330, .524), (.128, .330, .524), (.240, .330, .512), (.312, .330, .480)],
        [(-.242, .430, .530), (-.190, .430, .556), (-.128, .430, .560), (.128, .430, .560), (.190, .430, .556), (.242, .430, .530)],
    ]
    c.skin("Forward plywood coaming deck", coam_rings, "plywood", thickness=.007, smooth=True)

    # Rear inter-cockpit plywood bulkhead (y = -0.358) & curved top turtledeck ledge
    aft_xz = [
        (-.316, -.450), (.316, -.450), (.322, .300), (.310, .520),
        (.210, .545), (-.210, .545), (-.310, .520), (-.322, .300),
    ]
    c.plate("Rear inter-cockpit bulkhead", aft_xz, -0.366, .014, "plywood", .002)

    # Varnished spruce floorboards & heel runner slats
    c.box("Spruce floor deck", (0.0, 0.035, -0.440), (.610, .770, .022), "spruce", .003)
    for sx in (-.21, -.09, .09, .21):
        c.box("Floor heel runner", (sx, 0.06, -0.424), (.038, .68, .012), "spruce", .002)
    # Exposed braided steel control cables running along floorboard sides
    for side in (-1, 1):
        c.rod("Rudder control cable", (side * .18, -.35, -.416), (side * .165, .28, -.355), .0028, "steel", 8)
        c.rod("Elevator control cable", (side * .055, -.35, -.420), (side * .055, .04, -.416), .0028, "steel", 8)

    # Interior varnished spruce fuselage longerons, vertical truss posts & cross-bracing wires
    for side in (-1, 1):
        wx = side * 0.314
        c.box("Upper spruce longeron", (wx, 0.035, .510), (.024, .775, .026), "spruce", .002)
        c.box("Mid spruce stringer", (wx, 0.035, .080), (.018, .775, .020), "spruce", .002)
        c.box("Lower spruce longeron", (wx, 0.035, -.420), (.024, .775, .026), "spruce", .002)
        for yf in (-.32, -.12, .08, .28):
            c.box("Spruce fuselage rib", (wx, yf, .045), (.020, .022, .920), "spruce", .002)
        # Diagonal wire truss bay bracing on port & starboard plywood sidewalls
        c.rod("Truss wire bay A", (wx - side * .010, -.32, -.40), (wx - side * .010, -.12, .49), .0024, "steel", 6)
        c.rod("Truss wire bay B", (wx - side * .010, -.12, -.40), (wx - side * .010, .08, .49), .0024, "steel", 6)

    # Padded brown cowhide leather open-cockpit coaming collar wrapping around opening rim (z ~ 0.542)
    coam_pts = []
    n_c = 32
    for i in range(n_c + 1):
        a = math.tau * i / n_c
        # Oval aperture matching front cockpit rim: |x| <= 0.312, y in [-0.340, +0.340]
        cx = 0.312 * math.sin(a)
        cy = 0.000 + 0.340 * math.cos(a)
        cz = 0.534 + 0.018 * (math.cos(a) ** 2)
        coam_pts.append((cx, cy, cz))
    c.tube("Leather cockpit coaming rim", coam_pts, .020, "leather", resolution=3)

    # Leather pilot headrest cushion bolted to rear inter-cockpit bulkhead top (well aft of eye: y=-0.335!)
    c.box("Headrest mounting pad", (0.0, -0.348, .562), (.195, .024, .095), "spruce", .004)
    c.box("Leather headrest cushion", (0.0, -0.326, .568), (.172, .036, .084), "leather", .014, smooth=True)

    # Classic Po-2 plywood/aluminium bucket seat + padded leather cushion & canvas lap/shoulder harness
    c.box("Seat pan", (0.0, -0.180, -.255), (.390, .310, .042), "plywood", .014)
    c.box("Seat leather cushion", (0.0, -0.175, -.218), (.340, .275, .044), "leather", .016, smooth=True)
    c.box("Seat plywood backrest", (0.0, -0.332, .055), (.360, .038, .580), "plywood", .012, (.06, 0, 0))
    c.box("Seat back pad", (0.0, -0.305, .065), (.305, .032, .440), "leather", .012, (.06, 0, 0), smooth=True)
    for sx in (-.15, .15):
        for sy_s in (-.29, -.08):
            c.rod("Seat leg", (sx, sy_s, -.432), (sx, sy_s, -.272), .012, "steel", 10)
    for side in (-1, 1):
        c.box("Seat side cheek", (side * .184, -0.180, -.185), (.024, .295, .110), "plywood", .008)
        # Shoulder harness straps draped flush along the tilted leather backrest pad (0.0 mm gap)
        web = []
        for i in range(15):
            t = i / 14.0
            wz = 0.285 - 0.455 * t
            wy = -0.288 - 0.06 * (wz - 0.065)
            wx = side * (0.072 * (1.0 - t) + 0.048 * t)
            web.append((wx, wy, wz))
        c.skin(f"Pilot harness strap {'L' if side < 0 else 'R'}",
               [[(x - .018, y, z), (x, y + .004, z), (x + .018, y, z)] for x, y, z in web],
               "webbing", .004)
        c.box(f"Harness anchor bracket {'L' if side < 0 else 'R'}",
              (side * .072, -0.320, .285), (.046, .068, .024), "steel", .002)


def build_open_windscreen_and_controls(c: Po2ShowcaseCockpit) -> None:
    """Build compact 3-panel triplex wrap windscreen (`ArmourPane` + `HoodPane` + steel frames),
    hidden eye-line `ReflectorPane`, animated wooden `ControlColumn`, and wooden rudder bar.
    """
    # 1. 3-panel open-cockpit wrap windscreen hugging exterior `Canopy` at 2 mm inset!
    dy_in = -0.0020
    bl = (-WS_SIDE_HW_BOT, WS_SIDE_Y_BOT + dy_in, WS_BOT_Z)
    fl = (-WS_CTR_HW_BOT, WS_CTR_Y_BOT + dy_in, WS_BOT_Z)
    fr = (WS_CTR_HW_BOT, WS_CTR_Y_BOT + dy_in, WS_BOT_Z)
    br = (WS_SIDE_HW_BOT, WS_SIDE_Y_BOT + dy_in, WS_BOT_Z)

    tl = (-WS_SIDE_HW_TOP, WS_SIDE_Y_TOP + dy_in, WS_TOP_Z)
    ufl = (-WS_CTR_HW_TOP, WS_CTR_Y_TOP + dy_in, WS_TOP_Z)
    ufr = (WS_CTR_HW_TOP, WS_CTR_Y_TOP + dy_in, WS_TOP_Z)
    tr = (WS_SIDE_HW_TOP, WS_SIDE_Y_TOP + dy_in, WS_TOP_Z)

    # Center front pane (`ArmourPane`) — level 0 deg eye ray at z=0.720 hits squarely at y=+0.355!
    c.pane("ArmourPane", [fl, fr, ufr, ufl], add_live=True)

    # Port & starboard wrap side panes (`HoodPane`) sharing exact fl/ufl & fr/ufr vertices (0.0 mm mount gap!)
    hp_l = create_card(c.group, "HoodPane", [bl, fl, ufl, tl], [(0, 1, 2, 3)], c.mat["glass"])
    hp_r = create_card(c.group, "HoodPaneR", [fr, br, tr, ufr], [(0, 1, 2, 3)], c.mat["glass"])
    hood_joined = join_cockpit_meshes("HoodPane", [hp_l, hp_r], c.group)
    hood_joined.data.name = "HoodPane"
    c.cards.add(hood_joined, "any", "pane")
    c.live.append(hood_joined)

    # Thin U-channel steel windscreen frames (section 14 mm < 35 mm, hugging glass < 2 mm, anchored to coaming!)
    r_f = 0.0070
    c.tube("Windscreen top rail", [tl, ufl, ufr, tr], r_f, "frame", resolution=2)
    c.tube("Windscreen sill rail", [bl, fl, fr, br], r_f * 1.15, "frame", resolution=2)
    c.rod("Windscreen post OL", bl, tl, r_f, "frame", 10)
    c.rod("Windscreen post IL", fl, ufl, r_f * 0.90, "frame", 10)
    c.rod("Windscreen post IR", fr, ufr, r_f * 0.90, "frame", 10)
    c.rod("Windscreen post OR", br, tr, r_f, "frame", 10)
    # Small rubber sill gaskets seating bottom rail cleanly onto leather coaming / forward plywood deck
    c.rod("Windscreen sill mount L", (-WS_SIDE_HW_BOT, WS_SIDE_Y_BOT + dy_in, 0.530), bl, 0.009, "frame", 10)
    c.rod("Windscreen sill mount R", (WS_SIDE_HW_BOT, WS_SIDE_Y_BOT + dy_in, 0.530), br, 0.009, "frame", 10)

    # Hidden 12x12 mm unarmed eye-line reference quad (`ReflectorPane`, hidden at runtime in FighterCockpit.cs)
    # Centered at (0, 0.345, 0.720) — 10 mm aft of ArmourPane (y=0.355), span = 17 mm < 25 mm!
    ry = 0.345
    rz = EYE_BLENDER[2]
    rh = 0.006
    c.pane("ReflectorPane", [(-rh, ry, rz - rh), (rh, ry, rz - rh), (rh, ry, rz + rh), (-rh, ry, rz + rh)], add_live=True)

    # 2. Animated Control Column (`ControlColumn`, classic Soviet Po-2 straight ash-and-steel stick)
    piv = (0.0, 0.045, -0.422)
    # Floor torque tube & gimbal yoke anchored to floor deck
    c.box("Stick gimbal floor box", (0.0, 0.045, -0.424), (.085, .105, .042), "steel", .004)
    c.rod("Aileron torque tube", (0.0, -0.34, -0.420), (0.0, 0.24, -0.420), .016, "steel", 14)

    stick_pts = [
        (0.0, 0.045, -0.422),
        (0.0, 0.052, -0.200),
        (0.0, 0.048, 0.020),
        (0.0, 0.028, 0.145),
    ]
    stick_parts = [
        c.tube("Control stick shaft", stick_pts, .0135, "steel", 3),
        c.rod("Control stick rubber grip", (0.0, 0.028, 0.145), (0.0, 0.014, 0.270), .0175, "rubber", 16),
        c.disk("Stick grip pommel", (0.0, 0.013, 0.274), .018, .012, "brass", 16, (0, -0.1, 1)),
        # Brass bomb-release trigger lever hinged flush onto the rubber stick grip wall (0.0 mm gap)
        c.tube("Bomb release trigger",
               [(0.0, 0.022, 0.222), (0.0, 0.0365, 0.214), (0.0, 0.044, 0.185)],
               .0045, "brass", 2),
    ]
    c.animated_specs.append(("ControlColumn", stick_parts, piv, None))

    # 3. Animated Po-2 Wooden & Steel Rudder Bar Pedals (`RudderPedalLeft` / `RudderPedalRight`)
    c.rod("Rudder bar pivot post", (0.0, 0.305, -0.435), (0.0, 0.305, -0.320), .016, "steel", 12)
    c.box("Rudder bar center beam", (0.0, 0.305, -0.340), (.310, .034, .036), "spruce", .004)
    for side, pname in ((-1, "RudderPedalLeft"), (1, "RudderPedalRight")):
        px = side * 0.165
        ppiv = (px, 0.305, -0.340)
        ped_parts = [
            c.box(f"{pname} footplate", (px, 0.292, -0.335), (.082, .016, .115), "spruce", .004, (-0.18, 0, 0)),
            c.box(f"{pname} heel bar", (px, 0.278, -0.388), (.086, .034, .016), "steel", .003),
            c.rod(f"{pname} toe strap", (px - .036, 0.280, -0.310), (px + .036, 0.280, -0.310), .006, "leather", 8),
        ]
        c.animated_specs.append((pname, ped_parts, ppiv, None))


def build_m11d_instrument_panel(c: Po2ShowcaseCockpit) -> None:
    """Build simple, authentic VVS metric Po-2 (U-2VS) M-11D instrument panel (`Fit.VvsFighter` 1:1)."""
    # 1. Birch/crinkle instrument panel carrier & canted panel face (`Po2CockpitPanelFace`)
    face_verts = [(x, y_panel(z) - 0.002, z) for x, z in PANEL_XZ]
    c.slab("Instrument panel carrier", [Vector((x, y_panel(z), z)) for x, z in PANEL_XZ], Vector((0.0, 0.028, 0.0)), "panel")
    c.mesh("Instrument panel face", face_verts, [tuple(range(len(PANEL_XZ)))], "panel_face")

    # Padded brown leather anti-glare rolled brow along top arch of panel
    brow = [(x, y_panel(z) - .005, z + .005) for x, z in PANEL_XZ[3:9]]
    c.tube("Panel leather brow", brow, .010, "leather", 3)

    # Under-panel varnished spruce crossbar anchoring panel cleanly into both plywood sidewalls
    y_bot = y_panel(0.222)
    bar_parts = [c.rod("Under-panel crossbar", (-.322, y_bot + .004, .222), (.322, y_bot + .004, .222), .012, "spruce", 12)]
    for sx in (-.26, -.10, .10, .26):
        bar_parts.append(c.box("Crossbar saddle", (sx, y_bot + .012, .226), (.022, .026, .024), "steel", .003))
    join_meshes("Under-panel crossbar", bar_parts, c.group)

    # 2. Authentic 1946 Po-2 manual Rys. 40a front instrument panel layout (`Fit.VvsFighter` 1:1):
    #    Row 1: #1 OilPressure (far L), #2 Direction/Compass (L-C), #3 UP-2 Turn & SlipBall (dead C),
    #           #4 VD-10 Altimeter (R-C), #5 US-250 Airspeed (far R)
    #    Row 2: #6 OilTemp (far L), #7 Tachometer RPM (L-C), #8 Artificial Horizon (dead C),
    #           #9 VR-10 Variometer/Climb (R-C), #10 Magneto Ignition Switch (far R)
    #    Lower utility sub-row (z = 0.248): Clock, Boost, Limits plate, CHT/Coolant, Fuel
    gauges = (
        ("OilPressure", -.236, .408, .025, None, "black"),
        ("Direction", -.132, .448, .032, "card", "black"),
        ("Turn", 0.000, .448, .033, "needle", "black"),
        ("Altitude", .132, .448, .033, "needle", "black"),
        ("Airspeed", .232, .405, .030, "needle", "black"),
        ("OilTemp", -.242, .322, .025, "needle", "black"),
        ("Rpm", -.128, .326, .033, "needle", "black"),
        ("Horizon", 0.000, .326, .035, "horizon", "black"),
        ("Climb", .128, .326, .033, "needle", "black"),
        ("Clock", -.218, .248, .020, None, "black"),
        ("Boost", -.132, .248, .021, "needle", "black"),
        ("Coolant", .132, .248, .021, "needle", "black"),
        ("Fuel", .218, .248, .021, "needle", "black"),
    )
    for name, x, z, r, action, bmat in gauges:
        c.instrument(name, x, y_panel(z) - .002, z, r, action, bezel_mat=bmat)

    # Altimeter 1000-m sub-dial & live thousands needle (Rys. 40a #4 at +0.132, 0.448)
    y_alt = y_panel(.448)
    c.face("Altimeter km inset", (.132, y_alt - .012, .435), .011, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (.132, y_alt - .015, .435), .011, .0009)

    # Live SlipBall seated in UP-2 Turn & Bank raceway (Rys. 40a #3 at 0.000, 0.448)
    c.live.append(c.disk("SlipBall", (0.000, y_panel(.448) - .014, .434), .0034, .005, "ink", 16))

    # Data & Magneto Placards + M-11D Rotary Magneto Switch (Rys. 40a #10 at far lower-right +0.236, 0.320)
    tilt_p = -math.degrees(math.atan(PANEL_CANT))
    c.placard_front("Limits", 0.000, y_panel(.248) - .009, .248, .118, .028, tilt_deg=tilt_p)
    c.placard_front("Ignition", .236, y_panel(.350) - .009, .350, .068, .020, tilt_deg=tilt_p)
    y_mag = y_panel(.318)
    c.disk("Magneto switch boss", (.236, y_mag - .004, .318), .015, .012, "brass", 16)
    c.strip("Magneto toggle key", (.236, y_mag - .010, .318), (.248, y_mag - .016, .328), .006, .006, "black")

    # 3. KI-11 Magnetic Compass mounted cleanly on spruce center pedestal below panel
    comp_tilt = -math.radians(66.0)
    c_ctr = Vector((0.0, 0.185, .125))
    c_n = Vector((0.0, -math.cos(math.radians(66.0)), math.sin(math.radians(66.0)))).normalized()
    c_up = Vector((0.0, math.sin(math.radians(66.0)), math.cos(math.radians(66.0)))).normalized()
    comp_parts = [
        c.rod("Compass floor post", (0.0, 0.195, -.432), tuple(c_ctr - c_n * .018), .013, "spruce", 12),
        c.disk("KI-11 compass bowl", tuple(c_ctr - c_n * .018), .044, .032, "black", 28, tuple(c_n)),
        c.rod("Compass mount L", (-.040, 0.192, .125), (-.044, y_bot + .004, .222), .006, "steel", 10),
        c.rod("Compass mount R", (.040, 0.192, .125), (.044, y_bot + .004, .222), .006, "steel", 10),
    ]
    join_meshes("KI-11 compass assembly", comp_parts, c.group)
    cc_obj = c.face("CompassCard", tuple(c_ctr + c_n * .004), .035, "Compass")
    cc_obj.rotation_euler = (comp_tilt, 0.0, 0.0)
    c.live.append(cc_obj)
    c.covers.append(c.face_oriented("Compass glass", tuple(c_ctr + c_n * .008), .036, c_n, c_up))


def build_sidewall_controls(c: Po2ShowcaseCockpit, ext: dict) -> None:
    """Build authentic Po-2 port M-11D throttle/mixture/trim controls & starboard DER bomb release rack."""
    # ==================== PORT BIRCH-PLYWOOD SIDEWALL (-X) ====================
    wx_l = -0.314

    # 1. Simple M-11D Brass & Steel Throttle / Mixture Quadrant (animated ThrottleLever & MixtureLever!)
    qx, qy, qz = -.272, .055, .245
    quad = [c.box("Port throttle quadrant", (qx, qy, qz), (.068, .175, .072), "steel", .005)]
    for my in (-.010, .120):
        quad.append(c.rod("Quadrant wall stay", (qx, my, qz), (wx_l, my, qz), .008, "steel", 10))
    for lx, ly_t, lz_t, gmat, lname, anim in (
        (-.286, .095, .370, "black", "Throttle", "ThrottleLever"),
        (-.258, .035, .348, "red", "Mixture", "MixtureLever"),
    ):
        quad.append(c.box("Quadrant slot", (lx, qy, qz + .036), (.010, .115, .009), "black", .002))
        arm = [c.tube(f"{lname} lever arm", [(lx, qy, qz), (lx, ly_t, lz_t)], .0055, "steel", 3)]
        if lname == "Throttle":
            arm.append(c.rod("Throttle cylinder grip", (lx - .022, ly_t, lz_t), (lx + .022, ly_t, lz_t), .012, "rubber", 16))
            arm.append(c.disk("Throttle grip cap", (lx + .024, ly_t, lz_t), .010, .005, "brass", 14, (1, 0, 0)))
        else:
            arm.append(c.knob_sculpted(f"{lname} knob", lx, ly_t, lz_t, .010, .011, .010, gmat))
        c.animated_specs.append((anim, arm, (lx, qy, qz), None))
    join_meshes("Port throttle quadrant assembly", quad, c.group)
    c.placard_side("Power", qx + .036, qy, qz + .016, .105, .031, normal_x=1.0)

    # 2. Animated Stabilizer Incidence / Elevator Trim Wheel (port aft)
    tx, ty, tz = -.280, -.125, .175
    c.box("Trim wheel housing", (tx, ty, tz), (.058, .135, .068), "spruce", .005)
    c.rod("Trim housing mount", (tx, ty, tz), (wx_l, ty, tz), .009, "steel", 10)
    c.placard_side("Trim", tx + .031, ty, tz + .018, .085, .025, normal_x=1.0)
    wx = -.244
    wr = 0.044
    r_pts = [(wx, ty + wr * math.cos(math.tau * i / 24), tz + .008 + wr * math.sin(math.tau * i / 24)) for i in range(25)]
    w_p = [
        c.tube("Trim wheel rim", r_pts, .0065, "black", 2),
        c.rod("Trim wheel axle", (tx, ty, tz + .008), (wx + .008, ty, tz + .008), .008, "steel", 12),
    ]
    for k in range(4):
        a = math.tau * k / 4.0
        w_p.append(c.rod("Trim wheel spoke", (wx, ty, tz + .008),
                         (wx, ty + wr * math.cos(a), tz + .008 + wr * math.sin(a)), .0034, "steel", 8))
    c.animated_specs.append(("ElevatorTrimWheel", w_p, (wx, ty, tz + .008), None))

    # 3. Brass Fuel Selector Cock (port lower forward)
    fcx, fcy, fcz = -.286, .120, .065
    c.box("Fuel valve body", (fcx, fcy, fcz), (.054, .084, .054), "spruce", .004)
    c.rod("Fuel valve mount", (fcx, fcy, fcz), (wx_l, fcy, fcz), .008, "steel", 10)
    c.disk("Fuel valve boss", (fcx + .029, fcy, fcz), .014, .011, "brass", 16, (1, 0, 0))
    c.strip("Fuel valve handle", (fcx + .034, fcy - .014, fcz - .009), (fcx + .034, fcy + .020, fcz + .014), .006, .006, "brass")
    c.placard_side("FuelCock", fcx + .029, fcy, fcz + .019, .076, .024, normal_x=1.0)

    # ==================== STARBOARD BIRCH-PLYWOOD SIDEWALL (+X) ====================
    wx_r = 0.314

    # 1. Iconic U-2VS DER-31 Mechanical Bomb-Release Salvo Rack (4 brass release handles for FAB-50/100!)
    bx, by, bz = .272, .050, .240
    bomb_parts = [
        c.box("DER-31 bomb release box", (bx, by, bz), (.068, .180, .078), "black", .005),
        c.rod("DER-31 box mount F", (bx, by + .060, bz), (wx_r, by + .060, bz), .008, "steel", 10),
        c.rod("DER-31 box mount A", (bx, by - .060, bz), (wx_r, by - .060, bz), .008, "steel", 10),
    ]
    for i in range(4):
        hy = by + .060 - i * .040
        bomb_parts.append(c.rod(f"Bomb lever {i}", (bx - .010, hy, bz + .032), (bx - .022, hy, bz + .095), .0045, "steel", 8))
        bomb_parts.append(c.knob_sculpted(f"Bomb knob {i}", bx - .024, hy, bz + .102, .008, .008, .008, "red" if i == 0 else "brass"))
    join_meshes("DER-31 bomb release rack", bomb_parts, c.group)
    c.placard_side("BombSalvo", bx - .036, by, bz + .018, .105, .031, normal_x=-1.0)

    # 2. Night-Bomber Cockpit Lamp Rheostat & Switch Box (starboard aft)
    ex, ey, ez = .280, -.140, .235
    c.box("Electrical switch box", (ex, ey, ez), (.060, .130, .068), "black", .005)
    c.rod("Electrical box mount", (ex, ey, ez), (wx_r, ey, ez), .008, "steel", 10)
    c.placard_side("Electrical", ex - .032, ey, ez + .016, .092, .027, normal_x=-1.0)
    for i in range(3):
        sy_s = ey + .036 - i * .036
        c.disk("Lamp toggle nut", (ex - .032, sy_s, ez - .014), .006, .005, "steel", 10, (1, 0, 0))
        c.rod("Lamp toggle", (ex - .034, sy_s, ez - .014), (ex - .048, sy_s, ez - .007), .0025, "alloy", 8)

    # 3. Pilot-to-Navigator Flexible Speaking Tube (classic Po-2 voice intercom hose along starboard rail!)
    tube_pts = [(.295, -.350, .440), (.295, -.200, .445), (.290, -.050, .450), (.282, .040, .465)]
    c.tube("Intercom speaking tube", tube_pts, .011, "rubber", 2)
    c.disk("Intercom mouthpiece", (.278, .052, .472), .018, .018, "bakelite_brown", 16, (-.3, .9, .3))


def build_shadow_proxy(c: Po2ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    rings = []
    for y in (-0.36, -0.16, 0.04, 0.24, 0.42):
        ox = min(0.320, fuselage_outer_x(y, 0.10, fuse_bvh) - 0.060)
        rings.append([
            (ox * 0.72, y, .515), (ox, y, .10), (.78 * ox, y, -.44),
            (-.78 * ox, y, -.44), (-ox, y, .10), (-ox * 0.72, y, .515),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", PANEL_XZ, PANEL_Y_MID + .012, .010, "frame", 0))
    aft_xz = [(-.31, -.44), (.31, -.44), (.31, .51), (-.31, .51)]
    c.live.append(c.plate("CabinShadowHeadPlate", aft_xz, -0.355, .008, "frame", 0))


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    rake_deg = math.degrees(math.atan2(WS_CTR_Y_BOT - WS_CTR_Y_TOP, WS_TOP_Z - WS_BOT_Z))
    print(f"[po2-cockpit] Open-cockpit 3-panel windscreen rake {rake_deg:.2f} deg from vertical")

    with tempfile.TemporaryDirectory(prefix="po2_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "po2_cockpit_atlas.png")
        subprocess.run(
            ["python3", __file__, "--gen-maps-dir", str(tmp_dir), "--atlas-out", atlas_path],
            check=True,
        )
        surface_maps = {
            key: (
                str(tmp_dir / f"{key}_alb.png"),
                str(tmp_dir / f"{key}_nrm.png"),
                str(tmp_dir / f"{key}_orm.png"),
            )
            for key in ("crinkle", "plywood", "spruce", "frame", "leather")
        }

        c = Po2ShowcaseCockpit(atlas_path, surface_maps)
        build_plywood_tub_and_seat(c, ext)
        build_open_windscreen_and_controls(c)
        build_m11d_instrument_panel(c)
        build_sidewall_controls(c, ext)
        build_shadow_proxy(c, ext)
        c.export(output)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_po2_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/po2/model/po2_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/po2/model/po2_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
