"""Build the Ilyushin Il-2M3 Shturmovik hero 3D cockpit GLB (Spec 0016 / Spec 0115).

Fitted directly to `il2m3_lod0.glb` exterior BVHs (`Canopy`, `CanopyHoodGlass`,
`FuselageFront`, `FuselageCenter`, `FuselageRear`) so the heavy 64 mm flat K-4
armoured windscreen, angular sliding greenhouse canopy, bolted VVS A-14 steel
armoured tub (`bronekorpus`), 12 mm rear pilot-gunner bulkhead, AM-38F VVS
metric instrument panel, PBP-1B reflector sight, Soviet curved attack stick,
hanging rudder pedals, port throttle/prop/mixture/radiator/trim quadrant, and
starboard pneumatic gear/flap & ESBR-3P bomb/rocket salvo box close the cabin
with zero defects on `check_cockpit_geometry.py --aircraft il2m3 --strict-controls`.

100% original procedural geometry, seamless 512x512 VVS A-14 steel / crinkle
enamel / rubber PBR surface maps + vertex ContactAO, and 2048x2048 VVS metric
AM-38F dial & placard atlas calibrated 1:1 to `FighterCockpit.cs` `Fit.VvsFighter`
(Protected, ADR-0015).

Run:
    flock /tmp/iron-skies-blender.lock blender --background --threads 6 \\
        --python-exit-code 1 --python tools/blender/build_il2m3_cockpit.py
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
# 2048x2048 VVS Metric AM-38F Dial & Placard Atlas (Fit.VvsFighter 1:1)
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 292
ATLAS_COLS = 7
CARD_AUDIT_ID = "il2m3"
ART_PX = 512

# Authoritative pilot eye datum (Blender frame: +X stbd, +Y nose, +Z up)
# Mirrors Godot (0.0, 0.900, 0.740) in SpitfireCockpitMotionModel & measure_windscreen_geometry.py.
EYE_BLENDER = (0.000, -0.740, 0.900)

# (title, unit, marks, angles_cw_from_12, minor_divisions)
IL2_DIALS: dict[str, tuple] = {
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
    # FighterCockpit.cs Fit.VvsFighter: Linear(rpm, 0, 3500, -135, 135) (AM-38F max 2350 RPM)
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
    # FighterCockpit.cs Fit.VvsFighter (liquid-cooled CoolantMaxC<=140): Linear(coolantC, 0, 120, -135, 135)
    "Coolant": (
        "TVE-41", "WATER °C",
        (0, 20, 40, 60, 80, 100, 120),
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
    # Static nominal AM-38F oil pressure (kg/cm^2)
    "OilPressure": (
        "EM-10", "KG/CM2",
        (0, 2, 4, 6, 8, 10),
        (-135, -81, -27, 27, 81, 135),
        4,
    ),
    # FighterCockpit.cs Fit.VvsFighter: Linear(fuelFrac, 0, 1, -135, 135) (Il-2M3 535 kg / 720 L)
    "Fuel": (
        "BENZIN", "LITRES",
        (0, 180, 360, 540, 720),
        (-135, -67.5, 0, 67.5, 135),
        4,
    ),
    "Undercarriage": ("SHASSI", "UP · · · · DN", (), (), 1),
    "AirPressure": (
        "AIR SYS", "KG/CM2",
        (0, 15, 30, 45, 60),
        (-135, -67.5, 0, 67.5, 135),
        3,
    ),
    "Clock": ("AChS-1", "VVS", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    "FuelPressure": (
        "FUEL PR", "KG/CM2",
        (0, 0.5, 1.0, 1.5, 2.0),
        (-135, -67.5, 0, 67.5, 135),
        5,
    ),
}

# Authentic AM-38F operating arcs matching Fit.VvsFighter exact sweeps
IL2_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(58, 154, (206, 48, 38))],  # Vne ~570 km/h
    "Rpm": [(4.0, 31.0, (56, 158, 72)), (31.0, 46.3, (216, 170, 44)), (46.3, 135.0, (206, 48, 38))],
    "Boost": [(-31.0, 72.7, (56, 158, 72)), (72.7, 114.2, (216, 170, 44)), (114.2, 135.0, (206, 48, 38))],
    "Coolant": [(0.0, 67.5, (56, 158, 72)), (67.5, 101.0, (216, 170, 44)), (101.0, 135.0, (206, 48, 38))],
    "OilTemp": [(-11.0, 67.5, (56, 158, 72)), (67.5, 95.0, (216, 170, 44)), (95.0, 135.0, (206, 48, 38))],
    "OilPressure": [(0.0, 81.0, (56, 158, 72)), (-135.0, -54.0, (206, 48, 38))],
    "Fuel": [(-135.0, -90.0, (206, 48, 38))],
    "AirPressure": [(0.0, 100.0, (56, 158, 72))],
    "FuelPressure": [(-60.0, 60.0, (56, 158, 72))],
}

STATIC_POINTERS: dict[str, float] = {
    "OilPressure": 42.0,     # ~6.5 kg/cm^2 AM-38F oil pressure
    "AirPressure": 65.0,     # ~45 kg/cm^2 pneumatic air bottle
    "FuelPressure": -12.0,   # ~0.9 kg/cm^2 fuel delivery
}

# Authentic VVS Il-2M3 technical placards: (line1, line2, aspect_w_over_h, style)
IL2_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Limits": ("IL-2M3 SHTURMOVIK · AM-38F", "VNE 570 KM/H · 2350 RPM MAX", 4.2, "dark"),
    "Power": ("THROTTLE · PROP · MIX", "GAZ  ·  SHAG  ·  SMES", 3.4, "dark"),
    "Radiator": ("ARMOUR RADIATOR", "WATER · OIL SHUTTER", 3.4, "dark"),
    "Trim": ("ELEVATOR & RUDDER TRIM", "NOSE DN · NEUTRAL · UP", 3.4, "dark"),
    "FuelCock": ("FUEL SELECTOR", "FWD · MAIN · AFT · OFF", 3.2, "dark"),
    "Radio": ("RSI-4 VVS RADIO", "TX · RX · INTERCOM · OFF", 3.2, "dark"),
    "Hydraulic": ("PNEUMATIC GEAR · FLAPS", "UP · NEUTRAL · DOWN", 3.2, "dark"),
    "Ignition": ("MAGNETO & STARTER", "M1 · M2 · AIR START", 3.4, "dark"),
    "Electrical": ("COCKPIT LAMPS & HEAT", "UV · NAV · PITOT · GEN", 3.4, "dark"),
    "Armament": ("VYa-23 & ShKAS SAFE", "CANNON · MG · CHARGER", 3.2, "dark"),
    "Salvo": ("ESBR-3P SALVO BOX", "FAB BOMBS · RS-82/132", 3.2, "dark"),
    "Oxygen": ("KPA-3 OXYGEN", "SUPPLY · MASK FLOW", 2.8, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(IL2_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(IL2_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_il2_atlas(path: str) -> None:
    """Paint the 2048x2048 7x7 VVS metric AM-38F dial & placard atlas."""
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

    for idx, (name, spec) in enumerate(IL2_DIALS.items()):
        rng = random.Random(idx * 173 + 2404)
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
        # Authentic VVS luminous pale cyan-white phosphor dial paint
        ink = (224, 242, 232)
        muted = (152, 176, 170)
        label, unit, marks, angles, divisions = spec

        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(54, 62, 66), width=2)
        for a0, a1, col in IL2_ARCS.get(name, ()):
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
        elif name == "Undercarriage":
            draw.ellipse((c - 196, c - 196, c + 196, c + 196), outline=muted, width=2)
            draw.text((c - 108, c - 60), "PORT", font=fonts[24], fill=muted, anchor="mm")
            draw.text((c + 108, c - 60), "STBD", font=fonts[24], fill=muted, anchor="mm")
            draw.text((c, c - 124), "UP", font=fonts[24], fill=ink, anchor="mm")
            draw.text((c, c + 132), "DOWN", font=fonts[24], fill=ink, anchor="mm")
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

    for name, (l1, l2, aspect, _style) in IL2_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        bg = (22, 26, 28)
        fg1, fg2, brd = (224, 240, 232), (168, 188, 184), (132, 146, 148)
        strip = Image.new("RGB", (w_px, h_px), bg)
        d = ImageDraw.Draw(strip)
        d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=5)
        for rx, ry in ((24, 24), (w_px - 24, 24), (24, h_px - 24), (w_px - 24, h_px - 24)):
            d.ellipse((rx - 7, ry - 7, rx + 7, ry + 7), fill=brd, outline=(14, 18, 20), width=2)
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
    """Synthesize seamless 512x512 VVS A-14 steel / crinkle enamel / canopy / rubber PBR maps."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(241944)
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
    crinkle_albedo[..., 0] = np.clip(28 + crinkle_h * 18, 14, 52)
    crinkle_albedo[..., 1] = np.clip(31 + crinkle_h * 18, 16, 56)
    crinkle_albedo[..., 2] = np.clip(33 + crinkle_h * 18, 18, 58)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.4)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(174 + crinkle_h * 26, 136, 224)
    crinkle_orm[..., 2] = 22

    # 2. Authentic Soviet VVS A-14 Steel Grey-Blue Interior Armour Tub Paint (#5c6970)
    a14_h = 0.26 * _tile_noise(128) + 0.44 * _tile_noise(36) + 0.30 * _tile_noise(12)
    a14_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    a14_albedo[..., 0] = np.clip(88 + a14_h * 20, 62, 118)
    a14_albedo[..., 1] = np.clip(102 + a14_h * 22, 74, 134)
    a14_albedo[..., 2] = np.clip(108 + a14_h * 22, 80, 140)
    a14_nrm = _height_to_normal(a14_h, 1.55)
    a14_orm = np.zeros((n, n, 3), dtype=np.uint8)
    a14_orm[..., 0] = 255
    a14_orm[..., 1] = np.clip(138 + a14_h * 26, 102, 182)
    a14_orm[..., 2] = 56

    # 3. Heavy Rolled Armoured Steel Sidewall / Bulkhead Plate (darker slate A-14 steel)
    arm_h = 0.30 * _tile_noise(112) + 0.45 * _tile_noise(28) + 0.25 * _tile_noise(10)
    arm_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    arm_albedo[..., 0] = np.clip(72 + arm_h * 18, 50, 100)
    arm_albedo[..., 1] = np.clip(84 + arm_h * 20, 60, 114)
    arm_albedo[..., 2] = np.clip(90 + arm_h * 20, 66, 120)
    arm_nrm = _height_to_normal(arm_h, 1.80)
    arm_orm = np.zeros((n, n, 3), dtype=np.uint8)
    arm_orm[..., 0] = 255
    arm_orm[..., 1] = np.clip(126 + arm_h * 24, 92, 166)
    arm_orm[..., 2] = 88

    # 4. Canopy Frame Steel (dark A-14 / AMT-12 anti-glare steel framing)
    frame_h = 0.24 * _tile_noise(96) + 0.42 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(44 + frame_h * 14, 26, 66)
    frame_albedo[..., 1] = np.clip(50 + frame_h * 14, 30, 72)
    frame_albedo[..., 2] = np.clip(52 + frame_h * 14, 32, 74)
    frame_nrm = _height_to_normal(frame_h, 1.35)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(136 + frame_h * 24, 102, 180)
    frame_orm[..., 2] = 52

    # 5. Ribbed Matte Black Rubber (grips, hoses, brow pad, canopy seals)
    yy = np.linspace(0, math.tau * 32.0, n, endpoint=False, dtype=np.float32)[:, None]
    rubber_h = np.sin(yy) * np.ones((1, n), dtype=np.float32) * 0.40 + 0.30 * _tile_noise(140)
    rubber_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rubber_albedo[..., 0] = np.clip(26 + rubber_h * 12, 14, 44)
    rubber_albedo[..., 1] = np.clip(28 + rubber_h * 12, 15, 46)
    rubber_albedo[..., 2] = np.clip(28 + rubber_h * 12, 15, 46)
    rubber_nrm = _height_to_normal(rubber_h, 2.4)
    rubber_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rubber_orm[..., 0] = 255
    rubber_orm[..., 1] = np.clip(212 + rubber_h * 18, 178, 240)
    rubber_orm[..., 2] = 4

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_albedo, crinkle_nrm, crinkle_orm),
        ("a14", a14_albedo, a14_nrm, a14_orm),
        ("armour", arm_albedo, arm_nrm, arm_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
        ("rubber", rubber_albedo, rubber_nrm, rubber_orm),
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

    for name in ("Canopy", "CanopyHoodGlass", "FuselageFront", "FuselageCenter", "FuselageRear"):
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
        "canopy_bvh": make_bvh(("Canopy", "CanopyHoodGlass", "WindscreenFrame", "CanopyHoodFrame")),
        "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
    }


def fuselage_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.2, y, z)), Vector((-1.0, 0.0, 0.0)), 1.5)
    if hit is not None:
        return abs(hit.x)
    loc, _, _, _ = fuse_bvh.find_nearest(Vector((0.40, y, z)))
    return abs(loc.x) if loc is not None else 0.40


# ---------------------------------------------------------------------------
# Il-2M3 Hero Cockpit Builder Context
# ---------------------------------------------------------------------------


class Il2ShowcaseCockpit:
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
        a14_alb, a14_nrm, a14_orm = surface_maps["a14"]
        arm_alb, arm_nrm, arm_orm = surface_maps["armour"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]
        rubber_alb, rubber_nrm, rubber_orm = surface_maps["rubber"]

        panel_face_mat = image_material(
            "Il2CockpitPanelFace", crinkle_alb, crinkle_nrm, uv_scale=4.5, orm_path=crinkle_orm,
        )
        panel_mat = image_material(
            "Il2PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.5, orm_path=crinkle_orm,
        )
        a14_mat = image_material(
            "Il2A14Steel", a14_alb, a14_nrm, uv_scale=2.4, orm_path=a14_orm,
        )
        armour_mat = image_material(
            "Il2ArmourTub", arm_alb, arm_nrm, uv_scale=2.2, orm_path=arm_orm,
        )
        frame_mat = image_material(
            "Il2CanopyFrame", frame_alb, frame_nrm, uv_scale=2.8, orm_path=frame_orm,
        )
        canopy_mat = image_material(
            "Il2CanopyFrameSteel", frame_alb, frame_nrm, uv_scale=2.8, orm_path=frame_orm,
        )
        rubber_mat = image_material(
            "Il2RibbedRubber", rubber_alb, rubber_nrm, uv_scale=5.2, orm_path=rubber_orm,
        )

        self.mat = {
            "panel_face": panel_face_mat,
            "panel": panel_mat,
            "paint": a14_mat,
            "armour": armour_mat,
            "frame": frame_mat,
            "canopy": canopy_mat,
            "black": material("Il2Bakelite", (.022, .022, .024), .36, .04),
            "bakelite_brown": material("Il2BakeliteBrown", (.072, .036, .022), .42, .03),
            "steel": material("Il2Steel", (.28, .31, .33), .34, .82),
            "alloy": material("Il2Alloy", (.48, .50, .52), .30, .86),
            "zinc": material("Il2Fasteners", (.30, .32, .33), .40, .68),
            "brass": material("Il2Brass", (.42, .27, .082), .34, .84),
            "copper": material("Il2Copper", (.46, .20, .095), .38, .80),
            "red": material("Il2Red", (.48, .038, .022), .40, .05),
            "yellow": material("Il2Yellow", (.74, .48, .032), .44, .02),
            "green": material("Il2Green", (.05, .36, .14), .42, .04),
            "armour_edge": material("Il2ArmourEdge", (.08, .30, .22), .12, .0, alpha=.58, double_sided=True),
            "refl_edge": material("Il2ReflectorEdge", (.11, .34, .26), .10, .0, alpha=.52, double_sided=True),
            "leather": material("Il2Leather", (.048, .032, .022), .72, .0),
            "webbing": material("Il2Webbing", (.34, .29, .18), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("Il2Needle", (.82, .92, .86), .50, .04),
            "glass": material("CockpitGlass", (.52, .72, .68), .16, alpha=.10, double_sided=True),
            "dial": image_material("Il2DialAtlas", atlas_path, roughness=.66, metallic=.04),
        }
        for key, mat in self.mat.items():
            if key in {"glass", "armour_edge", "refl_edge", "dial"}:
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
        spec = IL2_PLACARDS.get(slot_key)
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

    def mitred_bar(self, name: str, points, section, inward_fn, mat_key: str,
                   closed: bool = False, outward_from: Vector | None = None):
        pts = [Vector(p) for p in points]
        n_pts, n_sec = len(pts), len(section)
        segs = []
        for i in range(n_pts if closed else n_pts - 1):
            a, b = pts[i], pts[(i + 1) % n_pts]
            d = (b - a).normalized()
            n = Vector(inward_fn(d))
            n = (n - d * n.dot(d)).normalized()
            w = d.cross(n)
            if outward_from is not None and w.dot((a + b) * 0.5 - outward_from) < 0.0:
                w = -w
            segs.append((d, n, w))
        verts = []
        for i, p in enumerate(pts):
            near = (segs[i - 1], segs[i]) if closed else (segs[max(0, i - 1)], segs[min(i, n_pts - 2)])
            mitre = (near[0][0] + near[1][0]).normalized()
            for u, v in section:
                corner = Vector()
                for d, n, w in near:
                    q = w * u + n * v
                    denom = d.dot(mitre)
                    corner += p + q - d * (q.dot(mitre) / (denom if abs(denom) > 1e-4 else 1.0))
                verts.append(tuple(corner * 0.5))
        faces = [
            (i * n_sec + j, i * n_sec + (j + 1) % n_sec,
             ((i + 1) % n_pts) * n_sec + (j + 1) % n_sec, ((i + 1) % n_pts) * n_sec + j)
            for i in range(len(segs)) for j in range(n_sec)
        ]
        if not closed:
            faces.append(tuple(range(n_sec - 1, -1, -1)))
            faces.append(tuple((n_pts - 1) * n_sec + j for j in range(n_sec)))
        return self.mesh(name, verts, faces, mat_key, smooth=True, split_deg=28.0)

    def screw(self, p, r: float = .0030, axis=(0, -1, 0), mat_key: str = "zinc"):
        self.disk("Screw head", p, r, .0022, mat_key, 8, axis)

    def rivet(self, name: str, p, normal, radius: float = .0024, mat_key: str = "zinc"):
        axis = Vector(normal).normalized()
        u = axis.cross(Vector((0, 1, 0)) if abs(axis.y) < .9 else Vector((1, 0, 0))).normalized()
        v = axis.cross(u)
        rings = [(1.0, 0.0), (.78, .35), (.32, .52)]
        n = 8
        verts = [
            Vector(p) + radius * (h * axis + rr * (math.cos(a) * u + math.sin(a) * v))
            for rr, h in rings for a in (math.tau * i / n for i in range(n))
        ]
        faces = [
            (i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
            for i in range(len(rings) - 1) for j in range(n)
        ] + [tuple((len(rings) - 1) * n + i for i in range(n))]
        return self.mesh(name, verts, faces, mat_key, smooth=True)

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
        self.box(f"{key} backing", (x, y + .0024, z), (w + .004, .0034, h + .004), "steel", .0008,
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

    def pane(self, name: str, corners):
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

    def needle(self, name: str, xyz, r: float, width: float = .0015):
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
        profile = [
            (1.12, .004), (1.12, -.005), (1.08, -.0095), (1.04, -.0128),
            (.99, -.0138), (.92, -.0095), (.88, -.003),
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
        self.face(f"{name} dial", (x, y - .004, z), .94 * r, name)
        self.covers.append(self.face(f"{name} glass", (x, y - .0146, z), .89 * r))
        for dx in (-.79, .79):
            for dz in (-.78, .78):
                self.screw((x + dx * r, y - .004, z + dz * r), .0020)
        if action == "horizon":
            self.live.append(self.face("HorizonBall", (x, y - .008, z), .77 * r))
        elif action == "card":
            self.live.append(self.face("DirectionCard", (x, y - .008, z), .78 * r, "Compass"))
            self.box("Lubber index", (x, y - .0115, z + r * .68), (.0020, .003, .009), "ink", .0004)
        elif action:
            self.needle("Needle" + name, (x, y - .010, z), .89 * r)
            self.disk("Pointer boss", (x, y - .012, z), .0034, .0024, "black", 14)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Il2DialAtlas"), -1)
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
        dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == "Il2DialAtlas"), -1)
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
        print(f"[il2m3-cockpit] {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Il-2M3 Armoured Tub, Canopy Envelope, Instrument Panel, PBP-1B Sight & Controls
# ---------------------------------------------------------------------------

# Main instrument panel contour at y = -0.220 (top arch z = 0.742, well below sightline!)
PANEL_XZ = [
    (-.360, .435), (.360, .435), (.365, .525), (.342, .635),
    (.285, .705), (.215, .736), (.125, .746), (-.125, .746),
    (-.215, .736), (-.285, .705), (-.342, .635), (-.365, .525),
]

# Canopy section (x, z, dy_rake) hugging il2m3_lod0.glb exterior canopy cleanly at 5-6 mm inset!
# Exterior measured: z=0.455->x=0.4008, z=0.780->x=0.3855, z=0.960->x=0.338, z=1.020->x=0.294, z=1.075->x=0.225, z=1.091->x=0.0
HOOD_SECTION = (
    (0.3940, 0.4550, 0.000),   # armoured sill rail (6 mm inside exterior 0.4008)
    (0.3800, 0.7800, 0.000),   # mid-side horizontal rail (5.5 mm inside exterior 0.3855)
    (0.2890, 1.0180, 0.000),   # upper roof shoulder (5 mm inside exterior 0.294)
    (0.0000, 1.0850, 0.000),   # roof crown (6 mm inside exterior 1.091)
)
# Fixed windscreen arch, hood front frame, rear edge of the hood window, rear armour (spec 0119 IL4).
# Glass spans the second gap only; the arch and the hood behind the pilot's shoulder are steel plate.
HOOD_BOWS = ((-0.480, 0.0), (-0.580, 0.0), (-0.800, 0.0), (-1.120, 0.0))

# Windscreen side edge matching HOOD_SECTION node-for-node and meeting flat 64 mm ArmourPane on exterior Canopy!
WINDSCREEN_EDGE = (
    (0.2850, -0.0820, 0.6550),
    (0.1430, -0.0820, 0.7680),
    (0.1430, -0.2980, 1.0440),
    (0.0000, -0.2980, 1.0660),
)

# Flat 64 mm K-4 bullet-resistant front windscreen fitted to il2m3_lod0.glb Canopy plane!
# Rake = atan2(0.298 - 0.082, 1.044 - 0.768) = 38.05 deg from vertical!
ARMOUR_EDGE = (
    (0.1400, -0.0820, 0.7680),
    (0.1400, -0.2980, 1.0440),
    (0.0000, -0.2980, 1.0440),
)

PANEL_REBATE = 0.015


def bow_nodes(bow: tuple[float, float]) -> list[Vector]:
    y_sill, rake = bow
    return [Vector((x, y_sill + dy * rake, z)) for x, z, dy in HOOD_SECTION]


def arched_half(nodes, roof_steps: int = 8) -> list[Vector]:
    """Trace straight side wall up to shoulder, then smoothly arch to crown staying strictly inside canopy."""
    side = [Vector(n) for n in nodes[:-1]]
    crown = Vector(nodes[-1])
    sh = side[-1]
    pts = list(side)
    # Quadratic Bezier with control point slightly below corner (never bulges outside exterior flat roof!)
    ctrl = Vector((sh.x * 0.55, 0.5 * (sh.y + crown.y), crown.z - 0.004))
    for k in range(1, roof_steps + 1):
        t = k / roof_steps
        r = 1.0 - t
        pts.append(sh * (r * r) + ctrl * (2.0 * r * t) + crown * (t * t))
    pts[-1].x = 0.0
    return pts


def full_arch(half: list[Vector]) -> list[Vector]:
    return half + [Vector((-p.x, p.y, p.z)) for p in reversed(half[:-1])]


def rear_bulkhead_outline(inset: float = 0.0, z_min: float = 0.12) -> list[Vector]:
    """Port-to-starboard outline of the 12 mm steel pilot-to-gunner rear armoured bulkhead at y = -1.120."""
    y_b = -1.120
    # Follows the steel hood plate closely: a coarser outline let slits of sky in above the shoulders.
    section = ((.392, z_min), (.390, .455), (.387, .700), (.377, .800), (.354, .900), (.314, 1.000),
               (.278, 1.041), (.220, 1.066), (.120, 1.079), (.0, 1.084))
    half_pts = [Vector((max(0.0, x - inset), y_b, z if z < .8 else z - inset * (z - .8) / .284)) for x, z in section]
    port = [Vector((-p.x, p.y, p.z)) for p in half_pts[:-1]]
    return port + list(reversed(half_pts))


def build_armoured_tub_and_seat(c: Il2ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]

    # 1. Heavy rolled steel bronekorpus cockpit tub spanning y in [-1.14, -0.09]
    ys = [-1.14 + i * (-0.09 - (-1.14)) / 28 for i in range(29)]

    def tub_x(y: float, z: float, inset: float = 0.032) -> float:
        ox = fuselage_outer_x(y, max(0.08, min(0.45, z)), fuse_bvh)
        return min(0.382, max(0.18, ox - inset))

    rings = []
    for y in ys:
        z_top = 0.460 if y <= -0.34 else (0.460 + 0.205 * max(0.0, min(1.0, (y - (-0.34)) / 0.235)))
        z_bot = 0.095
        zs = [0.110, 0.200, 0.310, 0.420, z_top]
        sb = [(0.0, y, z_bot)]
        for z in zs:
            x = tub_x(y, z, inset=0.034 if (y < -1.08 or y > -0.14) else 0.028)
            if y > -0.34 and z > 0.44:
                t_f = max(0.0, min(1.0, (y - (-0.34)) / 0.235))
                x = min(x, 0.372 * (1.0 - t_f) + 0.255 * t_f)
            sb.append((x, y, z))
        pt = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(pt + sb)
    c.skin("Armoured bronekorpus tub", rings, "armour", thickness=.008, smooth=True)

    # Forward firewall bulkhead closing nose end cleanly at y = -0.100, overlapping the bronekorpus tub walls
    # down to z = 0.090 so zero beneath-deck rays leak past the lower firewall corners (0.0/0.0 deg2 see-through).
    fw_x_lo = min(0.390, fuselage_outer_x(-0.100, 0.110, fuse_bvh) - 0.024)
    fw_x_mid = min(0.390, fuselage_outer_x(-0.100, 0.440, fuse_bvh) - 0.024)
    fw_xz = [
        (-fw_x_lo, .090), (fw_x_lo, .090), (fw_x_mid, .44), (.26, .67), (.15, .75),
        (-.15, .75), (-.26, .67), (-fw_x_mid, .44),
    ]
    c.plate("Forward armoured firewall", fw_xz, -0.100, .016, "armour", .003)

    # Top coaming glare shield bridging panel top (-0.19) to windscreen foot (-0.082)
    coam_rings = [
        [(-.36, -.210, .52), (-.30, -.200, .70), (-.16, -.190, .745), (.16, -.190, .745), (.30, -.200, .70), (.36, -.210, .52)],
        [(-.28, -.082, .655), (-.143, -.082, .765), (-.08, -.082, .768), (.08, -.082, .768), (.143, -.082, .765), (.28, -.082, .655)],
    ]
    c.skin("Armoured glare shield", coam_rings, "frame", thickness=.006, smooth=True)

    # Ribbed armoured floorboards & longitudinal floor stringers
    c.box("Armoured floor deck", (0.0, -0.60, 0.118), (.68, 1.00, .020), "armour", .004)
    for sx in (-.24, -.11, .11, .24):
        c.box("Floor stiffener rail", (sx, -0.58, 0.132), (.024, .92, .014), "paint", .002)
    for sx in (-.145, .145):
        c.box("Heel trough tray", (sx, -0.34, 0.138), (.115, .44, .010), "steel", .002)

    # Sidewall armoured steel ribs & sill ledges
    for side in (-1, 1):
        c.strip("Armoured sill longeron", (side * .366, -1.11, .454), (side * .366, -0.34, .454), .028, .026, "paint")
        for yf in (-1.00, -0.78, -0.56, -0.36):
            c.strip("Sidewall armour frame", (side * .366, yf, .135), (side * .366, yf, .450), .020, .018, "paint")
            for zrv in (.20, .30, .40):
                c.rivet("Armour wall rivet", (side * .356, yf, zrv), (-side, 0, 0), .0030, "zinc")

    # 2. 12 mm Steel Rear Pilot-Gunner Armoured Bulkhead (sealing rear of cabin at y = -1.120)
    c.slab("Rear armoured bulkhead", rear_bulkhead_outline(.004, .115), Vector((0.0, -.014, 0.0)), "armour")
    # Bolted upper head-armour plate behind pilot's head + leather headrest pad
    c.box("Headrest armour plate", (0.0, -1.075, .860), (.240, .022, .250), "armour", .005)
    c.box("Headrest leather pad", (0.0, -1.056, .875), (.180, .034, .145), "leather", .012, smooth=True)
    for bx in (-.10, .10):
        for bz in (.76, .96):
            c.disk("Head armour bolt", (bx, -1.062, bz), .006, .006, "zinc", 6)

    # 3. Pilot Armoured Bucket Seat & 4-Point VVS Harness
    for side in (-1, 1):
        # Anchored directly into rear armoured bulkhead (y=-1.120) and armoured floor deck (z=0.118)
        c.rod("Seat guide rail", (side * .19, -1.114, .115), (side * .19, -1.114, .720), .012, "steel", 12)
        c.box("Seat rail foot", (side * .19, -1.070, .135), (.038, .110, .038), "paint", .004)
    c.box("Seat pan", (0.0, -0.820, .270), (.410, .360, .054), "paint", .020)
    c.box("Seat cushion", (0.0, -0.815, .312), (.348, .296, .048), "leather", .018, smooth=True)
    c.box("Seat back", (0.0, -0.995, .495), (.370, .048, .410), "paint", .018, (.10, 0, 0))
    # Support stanchions anchoring seat pan firmly down to floor deck (endpoints within 1 mm of deck & pan!)
    for sx in (-.15, .15):
        for sy_s in (-.94, -.72):
            c.rod("Seat floor leg", (sx, sy_s, .127), (sx, sy_s, .244), .012, "steel", 10)
    for side in (-1, 1):
        c.box("Seat side cheek", (side * .188, -0.815, .340), (.032, .310, .105), "paint", .012)
        # Harness webbing anchored inside seat back (y=-0.995, z=0.69) and resting onto seat cushion & buckle
        web = [
            (side * (.075 * (1.0 - t) + .020 * t), -0.995 + .240 * t, .685 - .345 * t - .040 * math.sin(math.pi * t))
            for t in (i / 14 for i in range(15))
        ]
        strap = c.skin("Pilot harness webbing", [[(x - .019, y, z), (x, y + .003, z + .004), (x + .019, y, z)] for x, y, z in web],
                       "webbing", .004)
        anc = c.box("Harness anchor bracket", (side * .075, -0.995, .685), (.044, .036, .022), "steel", .002)
        join_meshes("Pilot harness webbing", [strap, anc], c.group)
    c.disk("Harness buckle", (0.0, -0.755, .338), .026, .020, "steel", 18, (0, 0, 1))

    # 4. Animated Hanging VVS Rudder Pedals (RudderPedalLeft / RudderPedalRight)
    c.rod("Rudder cross torque bar", (-.250, -0.155, .365), (.250, -0.155, .365), .012, "steel", 14)
    for side, pname in ((-1, "RudderPedalLeft"), (1, "RudderPedalRight")):
        px = side * 0.145
        p_parts = [
            c.rod(f"{pname} hanger", (px, -0.155, .365), (px, -0.195, .210), .010, "steel", 12),
            c.box(f"{pname} footplate", (px, -0.205, .205), (.082, .018, .128), "alloy", .004, (.18, 0, 0)),
            c.box(f"{pname} toe strap", (px, -0.214, .258), (.086, .014, .014), "leather", .003),
            c.box(f"{pname} heel cup", (px, -0.214, .148), (.086, .024, .018), "steel", .003),
        ]
        c.animated_specs.append((pname, p_parts, (px, -0.155, .365), None))

    # 5. Animated Soviet Attack Control Column (ControlColumn)
    fork_parts = [
        c.box("Stick floor boot base", (0.0, -0.500, .140), (.145, .145, .030), "paint", .005),
        c.box("Stick gimbal L", (-.034, -0.500, .165), (.020, .052, .052), "steel", .003),
        c.box("Stick gimbal R", (.034, -0.500, .165), (.020, .052, .052), "steel", .003),
        c.rod("Stick pivot bolt", (-.050, -0.500, .168), (.050, -0.500, .168), .010, "steel", 14),
    ]
    join_meshes("Control column gimbal", fork_parts, c.group)

    col_parts = [
        c.tube("Control stick shaft", [
            (0.0, -0.500, .168), (0.0, -0.495, .280), (0.0, -0.480, .395), (0.0, -0.475, .495),
        ], .0165, "paint", 4),
        c.rod("Stick rubber grip", (0.0, -0.475, .480), (0.0, -0.472, .600), .0200, "rubber", 22),
        c.disk("Stick top cap", (0.0, -0.472, .605), .0220, .014, "black", 22, (0, 0, 1)),
        # Red bomb-release thumb button + VYa-23 cannon trigger + ShKAS trigger + pneumatic brake lever
        c.disk("Bomb release button", (0.0, -0.472, .612), .0090, .012, "red", 16, (0, 0, 1)),
        c.box("VYa-23 cannon trigger", (0.0, -0.460, .572), (.012, .026, .026), "steel", .002),
        c.box("ShKAS MG trigger", (0.0, -0.461, .540), (.010, .024, .022), "brass", .002),
        c.tube("Pneumatic brake lever", [
            (0.0, -0.472, .510), (.010, -0.456, .540), (.014, -0.448, .575),
        ], .0045, "alloy", 3),
    ]
    c.animated_specs.append(("ControlColumn", col_parts, (0.0, -0.500, .168), None))


def build_armoured_canopy(c: Il2ShowcaseCockpit, ext: dict) -> None:
    canopy_bvh = ext["canopy_bvh"]

    def glass_inward(d: Vector) -> Vector:
        return Vector((-d.z, 0.0, d.x)).normalized()

    def snap_to_canopy(p: Vector, inset: float = 0.003) -> Vector:
        sx = -1.0 if p.x < 0.0 else 1.0
        q = Vector((abs(p.x), p.y, p.z))
        loc, nrm, _, _ = canopy_bvh.find_nearest(q)
        if loc is None:
            return p.copy()
        inward = Vector((0.0, q.y, 0.62)) - loc
        n = nrm.normalized() if nrm.length > 1e-6 else inward.normalized()
        if n.dot(inward) < 0.0:
            n = -n
        out = loc + n * inset
        out.x = 0.0 if abs(p.x) < 1e-6 else sx * abs(out.x)
        return out

    # 1. Flat 64 mm K-4 bullet-resistant front windscreen (ArmourPane + 64 mm tinted ArmourEdge!)
    armour_pts = [
        Vector((-0.140, -0.082, 0.768)),
        Vector((0.140, -0.082, 0.768)),
        Vector((0.140, -0.298, 1.044)),
        Vector((-0.140, -0.298, 1.044)),
    ]
    c.pane("ArmourPane", [tuple(p) for p in armour_pts])
    pane_n = (armour_pts[1] - armour_pts[0]).cross(armour_pts[2] - armour_pts[0]).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n  # points inward toward pilot!
    # Visible 64 mm laminated bottle-green armoured glass perimeter edge block behind ArmourPane
    armour_in = [p + pane_n * 0.050 for p in armour_pts]
    c.mesh(
        "Armour glass laminate edge",
        [tuple(p) for p in armour_pts] + [tuple(p) for p in armour_in],
        [(0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)],
        "armour_edge",
        smooth=False,
    )

    # 2. Sliding greenhouse hood & fixed windscreen quarter panes conformed directly to exterior Canopy BVH!
    bows_raw = [full_arch(arched_half(bow_nodes(b))) for b in HOOD_BOWS]
    bows = [[snap_to_canopy(p, 0.003) for p in bow] for bow in bows_raw]
    screen_raw = full_arch(arched_half(WINDSCREEN_EDGE))
    screen = [snap_to_canopy(p, 0.003) for p in screen_raw]

    def panel_edge(line: list[Vector], shift_y: float) -> list[tuple[float, float, float]]:
        return [tuple(snap_to_canopy(Vector((p.x, p.y + shift_y, p.z)), 0.003)) for p in line]

    c.live.append(join_meshes("HoodPane", [
        c.skin("Greenhouse hood glazing", [panel_edge(a, -PANEL_REBATE), panel_edge(b, PANEL_REBATE)],
               "glass", smooth=True)
        for a, b in (bows[1:3],)
    ], c.group))
    for name, a, b in (("Hood plate arch", bows[0], bows[1]), ("Hood plate aft", bows[2], bows[3])):
        mid = [snap_to_canopy(p.lerp(q, 0.5), 0.003) for p, q in zip(a, b)]
        c.skin(name, [[tuple(p) for p in a], [tuple(p) for p in mid], [tuple(p) for p in b]],
               "canopy", thickness=.003, smooth=True)
    # Quarter panes bridge windscreen edge to front hood bow with intermediate conformed ring for tight curvature fit
    q_mid = [snap_to_canopy(a.lerp(b, 0.5), 0.003) for a, b in zip(screen, bows[0])]
    c.live.append(join_meshes("QuarterPanes", [
        c.skin("Windscreen quarter glazing", [
            [tuple(p) for p in screen],
            [tuple(p) for p in q_mid],
            panel_edge(bows[0], PANEL_REBATE),
        ], "glass", smooth=True),
    ], c.group))

    # 3. Heavy bolted steel Il-2M3 armoured canopy framing (mitred_bar, zero kinks!)
    def tee(flange: float, web: float, depth: float) -> list[tuple[float, float]]:
        f, w = flange * 0.5, web * 0.5
        return [
            (-f, 0.0005), (f, 0.0005), (f, 0.0035), (w + 0.002, 0.0050),
            (w, depth - 0.0015), (w - 0.0015, depth), (-w + 0.0015, depth), (-w, depth - 0.0015),
            (-w - 0.002, 0.0050), (-f, 0.0035),
        ]

    heavy_sec = tee(0.040, 0.018, 0.020)
    mid_sec = tee(0.034, 0.012, 0.014)
    rail_sec = tee(0.024, 0.010, 0.012)
    sill_sec = tee(0.032, 0.016, 0.016)

    shadows = []

    def shadow(name: str, pts, r: float) -> None:
        shadows.append(c.tube(name, [tuple(p) for p in pts], r, "canopy", 2))

    for i, bow in enumerate(bows):
        sec = heavy_sec if i in (0, len(bows) - 1) else mid_sec
        c.mitred_bar("Hood bow main" if i in (0, len(bows) - 1) else "Hood bow", bow, sec, glass_inward, "canopy")
        shadow("Canopy bow shadow", bow, .006)

    side_n = glass_inward((Vector((HOOD_SECTION[1][0], 0.0, HOOD_SECTION[1][1]))
                           - Vector((HOOD_SECTION[0][0], 0.0, HOOD_SECTION[0][1]))).normalized())
    for s in (1, -1):
        def m(p, s=s) -> Vector:
            return snap_to_canopy(Vector((s * p[0], p[1], p[2])), 0.003)

        n_hood = Vector((s * side_n.x, side_n.y, side_n.z))
        front = [m(p) for p in bow_nodes(HOOD_BOWS[0])]
        rear = [m(p) for p in bow_nodes(HOOD_BOWS[-1])]
        edge = [m(p) for p in WINDSCREEN_EDGE]
        n_quarter = (edge[0] - front[0]).cross(front[1] - front[0]).normalized()
        if n_quarter.x * s > 0:
            n_quarter = -n_quarter

        c.mitred_bar("Hood side rail", [front[1], rear[1]], rail_sec, lambda _d, n=n_hood: n, "canopy")
        shadow("Hood rail shadow", [front[1], rear[1]], .005)
        c.mitred_bar("Quarter panel rail", [front[1], edge[1]], rail_sec, lambda _d, n=n_quarter: n, "canopy")
        c.mitred_bar("Sliding rail web", [front[0], rear[0]], sill_sec, lambda _d, n=n_hood: n, "canopy")
        c.mitred_bar("Windscreen quarter sill", [front[0], edge[0]], sill_sec, lambda _d, n=n_quarter: n, "canopy")

        # Continuous structural tie-ins anchoring K-4 windscreen corners cleanly into front hood bow & sill!
        ws_top = Vector((s * 0.140, -0.298, 1.044))
        ws_bot = Vector((s * 0.140, -0.082, 0.768))
        bow_top = snap_to_canopy(Vector((s * 0.140, HOOD_BOWS[0][0], 1.073)), 0.003)
        n_roof = Vector((-0.20 * s, -0.20, -0.96)).normalized()
        n_upper_q = (front[2] - ws_top).cross(front[1] - ws_top).normalized()
        if n_upper_q.x * s > 0:
            n_upper_q = -n_upper_q
        c.mitred_bar("Windscreen roof rail", [ws_top, bow_top], rail_sec, lambda _d, n=n_roof: n, "canopy")
        c.mitred_bar("Quarter upper rail", [ws_top, front[2]], rail_sec, lambda _d, n=n_upper_q: n, "canopy")
        c.mitred_bar("Windscreen lower rail", [ws_bot, edge[0]], rail_sec, lambda _d, n=n_quarter: n, "canopy")
        shadow("Quarter upper shadow", [ws_top, front[2]], .005)

    # Solid steel armoured windscreen roof header closing the 67 mm crown span between K-4 top rail & front hood bow
    hdr_steps = 8
    hdr_front = [
        snap_to_canopy(Vector((-0.140 + 0.280 * k / hdr_steps, -0.298, 1.044)), 0.008)
        for k in range(hdr_steps + 1)
    ]
    hdr_aft = [
        snap_to_canopy(Vector((-0.140 + 0.280 * k / hdr_steps, HOOD_BOWS[0][0], 1.084)), 0.008)
        for k in range(hdr_steps + 1)
    ]
    hdr_mid = [snap_to_canopy(a.lerp(b, 0.5), 0.008) for a, b in zip(hdr_front, hdr_aft)]
    c.skin(
        "Windscreen roof header",
        [[tuple(p) for p in hdr_front], [tuple(p) for p in hdr_mid], [tuple(p) for p in hdr_aft]],
        "armour",
        thickness=.008,
        smooth=True,
    )

    # Heavy bolted armoured frame around the 64 mm flat windscreen
    centre = sum(armour_pts, Vector()) / len(armour_pts)
    ws_sec = [
        (-0.015, 0.0005), (0.015, 0.0005), (0.015, 0.022), (0.012, 0.025),
        (-0.008, 0.025), (-0.010, 0.022), (-0.010, 0.008), (-0.015, 0.006),
    ]
    c.mitred_bar("Windscreen frame", armour_pts, ws_sec, lambda _d: pane_n, "canopy", closed=True, outward_from=centre)
    shadow("Windscreen shadow", armour_pts, .007)
    for p, q in ((armour_pts[0], armour_pts[3]), (armour_pts[1], armour_pts[2]), (armour_pts[2], armour_pts[3])):
        along = (q - p).normalized()
        out = p.lerp(q, 0.5) - centre
        out = (out - along * out.dot(along)).normalized()
        for k in range(4):
            pos = p.lerp(q, (k + 0.5) / 4) + out * 0.004 + pane_n * 0.025
            c.disk("Windscreen armour bolt", tuple(pos), .0036, .0028, "zinc", 6, tuple(pane_n))

    c.live.append(join_meshes("CabinShadowCanopy", shadows, c.group))


def build_panel_and_pbp1b_sight(c: Il2ShowcaseCockpit) -> None:
    py = -0.220
    panel_cant = 0.220  # +Y lean with +Z -> normal tilts +12.4 deg upward directly toward pilot eye (~14 deg < 25 deg!)

    def y_face(z: float) -> float:
        return py + (z - 0.590) * panel_cant

    # 1. Main Instrument Panel Carrier + Crinkle Panel Face (`Il2CockpitPanelFace`) tilted cleanly toward eye
    face_verts = [(x, y_face(z) - 0.002, z) for x, z in PANEL_XZ]
    c.slab("Instrument panel carrier", [Vector((x, y_face(z), z)) for x, z in PANEL_XZ], Vector((0.0, 0.024, 0.0)), "panel")
    c.mesh("Instrument panel face", face_verts, [tuple(range(len(PANEL_XZ)))], "panel_face")

    # Padded rubber anti-glare rolled brow across panel top
    brow = [(x, y_face(z) - .006, z + .004) for x, z in PANEL_XZ[2:]]
    c.tube("Padded rolled brow", brow, .010, "rubber", 4)

    # Under-panel steel crossbar & saddles welded as one solid unit anchored into both armoured sidewalls & panel
    y_bot = y_face(0.440)
    bar_parts = [c.rod("Under-panel crossbar", (-.375, y_bot - .006, .440), (.375, y_bot - .006, .440), .011, "steel", 14)]
    for sx in (-.32, -.12, .12, .32):
        bar_parts.append(c.box("Crossbar saddle", (sx, y_bot + .006, .442), (.022, .030, .026), "paint", .003))
    join_meshes("Under-panel crossbar", bar_parts, c.group)

    # 2. Full 1944 VVS Metric AM-38F Instrument Suite (zero bezel overlap!)
    gauges = (
        # Primary Center Flight Group (FHC c/n 305401 File:Ile1.jpg & NKO SSSR 1943/44 #23-#27)
        ("Airspeed", -.095, .678, .037, "needle", "black"),
        ("Direction", 0.000, .682, .038, "card", "black"),
        ("Climb", .095, .678, .037, "needle", "black"),
        ("Altitude", -.095, .586, .037, "needle", "black"),
        ("Turn", 0.000, .586, .037, "needle", "black"),
        ("Horizon", .095, .586, .039, "horizon", "black"),
        # Port Wing: Gear Indicator, Clock, Pneumatic Air, Fuel Pressure
        ("Undercarriage", -.198, .668, .027, None, "black"),
        ("Clock", -.272, .610, .026, None, "black"),
        ("AirPressure", -.196, .580, .026, None, "black"),
        ("FuelPressure", -.272, .512, .026, None, "black"),
        # Starboard Engine Group (AM-38F V-12): RPM, Boost, Coolant, Oil Temp, Fuel, Oil Press
        ("Rpm", .198, .668, .032, "needle", "black"),
        ("Boost", .198, .584, .031, "needle", "black"),
        ("Fuel", .282, .584, .029, "needle", "black"),
        ("Coolant", .136, .498, .028, "needle", "black"),
        ("OilTemp", .208, .498, .028, "needle", "black"),
        ("OilPressure", .280, .498, .026, None, "black"),
    )
    for name, x, z, r, action, bmat in gauges:
        c.instrument(name, x, y_face(z) - .002, z, r, action, bezel_mat=bmat)

    # Altimeter 1000-m sub-dial & live thousands needle
    y_alt = y_face(.586)
    c.face("Altimeter km inset", (-.095, y_alt - .013, .572), .012, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-.095, y_alt - .016, .572), .012, .0009)

    # Live SlipBall seated in UP-2 Turn & Bank raceway (bottom-center per FHC Ile1 & NKO #26)
    c.live.append(c.disk("SlipBall", (0.000, y_face(.586) - .015, .570), .0036, .005, "ink", 16))

    # Undercarriage indicator live lamps (GearUp / GearDownLeft / GearDownRight)
    ux, uy, uz = -.198, y_face(.668) - .002, .668
    for lx, lz, lname, mkey in (
        (ux - .011, uz - .008, "GearDownLeft", "green"),
        (ux, uz + .010, "GearUp", "red"),
        (ux + .011, uz - .008, "GearDownRight", "green"),
    ):
        c.live.append(c.disk(lname, (lx, uy - .008, lz), .0042, .004, mkey, 14))
        c.disk("Gear lamp rim", (lx, uy - .006, lz), .0056, .003, "steel", 12)

    # Limits, Ignition, Armament data plates on lower dash
    c.placard_front("Limits", 0.000, y_face(.498) - .008, .498, .126, .030)
    c.placard_front("Ignition", -.156, y_face(.506) - .008, .506, .084, .025)
    c.placard_front("Armament", -.156, y_face(.466) - .008, .466, .084, .025)
    for bx in (-.182, -.156, -.130):
        y_sw = y_face(.486)
        c.disk("Starter switch boss", (bx, y_sw - .005, .486), .0065, .008, "steel", 12)
        c.rod("Starter toggle", (bx, y_sw - .007, .486), (bx, y_sw - .020, .492), .0025, "alloy", 8)

    # 3. KI-11 Magnetic Compass mounted cleanly on centerline pedestal below panel + twin upper struts
    comp_tilt = -math.radians(68.0)
    c_ctr = Vector((0.0, -0.312, .395))
    c_n = Vector((0.0, -math.cos(math.radians(68.0)), math.sin(math.radians(68.0)))).normalized()
    c_up = Vector((0.0, math.sin(math.radians(68.0)), math.cos(math.radians(68.0)))).normalized()
    comp_parts = [
        c.rod("Compass pedestal", (0.0, -0.315, .125), tuple(c_ctr - c_n * .018), .015, "paint", 12),
        c.disk("KI-11 compass bowl", tuple(c_ctr - c_n * .018), .046, .034, "black", 28, tuple(c_n)),
        c.rod("Compass strut L", (-.042, -0.305, .390), (-.044, y_bot - .006, .440), .006, "steel", 10),
        c.rod("Compass strut R", (.042, -0.305, .390), (.044, y_bot - .006, .440), .006, "steel", 10),
    ]
    join_meshes("KI-11 compass assembly", comp_parts, c.group)
    cc_obj = c.face("CompassCard", tuple(c_ctr + c_n * .004), .037, "Compass")
    cc_obj.rotation_euler = (comp_tilt, 0.0, 0.0)
    c.live.append(cc_obj)
    c.covers.append(c.face_oriented("Compass glass", tuple(c_ctr + c_n * .008), .038, c_n, c_up))

    # 4. Soviet PBP-1B Reflector Sight mounted atop armoured coaming directly on hero eye boresight!
    # Eye = (0, -0.740, 0.900); ArmourPane at z=0.900 is y=-0.185; PBP-1B centered at y=-0.375, z=0.900 (>150 mm aft!)
    sy = -0.375
    # Twin cast-steel mounting struts from glare-shield crossbar to sight base
    c.rod("PBP-1B support arch L", (-.145, y_face(.744), .744), (-.030, sy + .018, .815), .010, "frame", 12)
    c.rod("PBP-1B support arch R", (.145, y_face(.744), .744), (.030, sy + .018, .815), .010, "frame", 12)
    c.box("PBP-1B base bracket", (0.0, sy + .012, .815), (.082, .052, .022), "frame", .004)
    # Collimator body & dimmer rheostat knob anchored into barrel
    c.disk("PBP-1B collimator barrel", (0.0, sy, .838), .028, .052, "black", 28, (0, 0, 1))
    c.box("PBP-1B head housing", (0.0, sy, .864), (.088, .058, .016), "black", .004)
    c.disk("PBP-1B lens", (0.0, sy, .873), .020, .004, "refl_edge", 24, (0, 0, 1))
    c.box("PBP-1B crash pad", (0.0, sy - .036, .862), (.086, .020, .022), "leather", .005, smooth=True)
    c.rod("PBP-1B dimmer shaft", (.022, sy, .840), (.042, sy, .840), .005, "steel", 10)
    c.disk("PBP-1B dimmer knob", (.040, sy, .840), .010, .014, "bakelite_brown", 16, (1, 0, 0))

    # Flat 45-deg combiner glass `ReflectorPane` centered right on (0, -0.365, 0.900)!
    rw = 0.044
    refl_pane = [
        (-rw, sy - .028, .872), (+rw, sy - .028, .872),
        (+rw, sy + .028, .928), (-rw, sy + .028, .928),
    ]
    c.pane("ReflectorPane", refl_pane)
    rn = (Vector(refl_pane[1]) - Vector(refl_pane[0])).cross(Vector(refl_pane[3]) - Vector(refl_pane[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.0036) for p in refl_pane]
    c.mesh("Reflector glass edge", [*refl_pane, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
    for side in (-1, 1):
        px = side * (rw + 0.0018)
        c.slab("PBP-1B reflector arm", [Vector((px - .0017, y, z)) for y, z in (
            (sy - .026, .858), (sy + .026, .858), (sy + .022, .912), (sy - .030, .872))],
               Vector((.0034, 0.0, 0.0)), "black")


def build_sidewall_controls(c: Il2ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]

    def wall_x(side: int, y: float, z: float) -> float:
        ox = fuselage_outer_x(y, max(0.15, min(0.45, z)), fuse_bvh)
        return side * min(0.376, ox - 0.032)

    # ==================== PORT ARMOURED SIDEWALL (-X) ====================
    # 1. VVS AM-38F Throttle / Prop Pitch / Mixture Quadrant (animated!)
    qx, qy, qz = -.316, -.490, .445
    quad = [c.box("Port throttle quadrant", (qx, qy, qz), (.088, .210, .084), "paint", .006)]
    for my in (-.570, -.410):
        quad.append(c.rod("Quadrant wall stay", (qx, my, qz), (wall_x(-1, my, qz), my, qz), .008, "steel", 10))
    for lx, ly_t, lz_t, gmat, lname, anim in (
        (-.338, -.445, .585, "black", "Throttle", "ThrottleLever"),
        (-.314, -.482, .565, "alloy", "PropPitch", "PropLever"),
        (-.290, -.515, .545, "red", "Mixture", "MixtureLever"),
    ):
        quad.append(c.box("Quadrant slot", (lx, qy, qz + .042), (.011, .130, .010), "black", .002))
        arm = [c.tube(f"{lname} lever arm", [(lx, qy, qz), (lx, ly_t, lz_t)], .006, "steel", 3)]
        if lname == "Throttle":
            arm.append(c.rod("Throttle cylinder grip", (lx - .024, ly_t, lz_t), (lx + .024, ly_t, lz_t), .0125, "rubber", 18))
            arm.append(c.disk("Throttle grip cap", (lx + .026, ly_t, lz_t), .011, .005, "brass", 14, (1, 0, 0)))
        else:
            arm.append(c.knob_sculpted(f"{lname} knob", lx, ly_t, lz_t, .010, .011, .010, gmat))
        c.animated_specs.append((anim, arm, (lx, qy, qz), None))
    join_meshes("Port throttle quadrant assembly", quad, c.group)
    c.placard_side("Power", qx + .046, qy, qz + .018, .120, .035, normal_x=1.0)

    # 2. Armoured Water & Oil Radiator Shutter Control Lever (port forward lower)
    rx, ry, rz = -.328, -.350, .335
    rad_p = [
        c.box("Radiator shutter box", (rx, ry, rz), (.056, .130, .054), "frame", .005),
        c.rod("Radiator box mount", (rx, ry, rz), (wall_x(-1, ry, rz), ry, rz), .008, "steel", 10),
        c.strip("Radiator lever arm", (rx + .012, ry, rz + .020), (rx + .032, ry + .035, rz + .088), .008, .008, "steel"),
        c.knob_sculpted("Radiator lever knob", rx + .034, ry + .038, rz + .092, .010, .010, .010, "yellow"),
    ]
    join_meshes("Radiator shutter assembly", rad_p, c.group)
    c.placard_side("Radiator", rx + .030, ry, rz, .100, .030, normal_x=1.0)

    # 3. Animated Elevator & Rudder Trim Wheels (port aft)
    tx, ty, tz = -.335, -.755, .385
    c.box("Trim wheel housing", (tx, ty, tz), (.068, .185, .078), "paint", .006)
    c.rod("Trim housing mount", (tx, ty, tz), (wall_x(-1, ty, tz), ty, tz), .010, "steel", 10)
    c.placard_side("Trim", tx + .036, ty + .050, tz + .022, .084, .025, normal_x=1.0)
    for wy, wr, wname in ((-.795, .048, "ElevatorTrimWheel"), (-.705, .032, "RudderTrimWheel")):
        wx = -.296
        r_pts = [(wx, wy + wr * math.cos(math.tau * i / 24), tz + .010 + wr * math.sin(math.tau * i / 24)) for i in range(25)]
        w_p = [
            c.tube("Trim wheel rim", r_pts, .007, "black", 2),
            c.rod("Trim wheel axle", (tx, wy, tz + .010), (wx + .008, wy, tz + .010), .009, "steel", 12),
        ]
        for k in range(4):
            a = math.tau * k / 4.0
            w_p.append(c.rod("Trim wheel spoke", (wx, wy, tz + .010),
                             (wx, wy + wr * math.cos(a), tz + .010 + wr * math.sin(a)), .0036, "steel", 8))
        c.animated_specs.append((wname, w_p, (wx, wy, tz + .010), None))

    # 4. Fuel Selector Valve & RSI-4 Radio Box (port sidewall)
    fcx, fcy, fcz = -.340, -.580, .285
    c.box("Fuel valve body", (fcx, fcy, fcz), (.060, .092, .062), "paint", .005)
    c.rod("Fuel valve mount", (fcx, fcy, fcz), (wall_x(-1, fcy, fcz), fcy, fcz), .008, "steel", 10)
    c.disk("Fuel valve boss", (fcx + .032, fcy, fcz), .015, .012, "brass", 16, (1, 0, 0))
    c.strip("Fuel valve handle", (fcx + .038, fcy - .015, fcz - .010), (fcx + .038, fcy + .022, fcz + .016), .007, .007, "brass")
    c.placard_side("FuelCock", fcx + .032, fcy, fcz + .022, .080, .025, normal_x=1.0)

    rdx, rdy, rdz = -.332, -.885, .385
    c.box("RSI-4 radio case", (rdx, rdy, rdz), (.072, .140, .084), "black", .006)
    c.rod("RSI-4 radio mount", (rdx, rdy, rdz), (wall_x(-1, rdy, rdz), rdy, rdz), .008, "steel", 10)
    c.placard_side("Radio", rdx + .038, rdy, rdz + .018, .090, .028, normal_x=1.0)
    for k in range(3):
        c.disk("Radio tuning dial", (rdx + .040, rdy + .036 - k * .036, rdz - .016), .011, .008, "bakelite_brown", 14, (1, 0, 0))

    # ==================== STARBOARD ARMOURED SIDEWALL (+X) ====================
    # 1. Pneumatic Gear & Flap Selector Gate (animated GearLever & FlapLever!)
    gate = Vector((.270, -.435, .425))
    tilt = math.radians(36.0)
    out_n = Vector((0.0, -math.cos(tilt), math.sin(tilt)))
    up_n = Vector((0.0, math.sin(tilt), math.cos(tilt)))

    def on_gate(x: float, up: float, off: float) -> tuple[float, float, float]:
        return tuple(gate + Vector((x, 0.0, 0.0)) + up_n * up + out_n * off)

    rot = (-tilt, 0, 0)
    hyd_p = [
        c.box("Pneumatic gate plate", tuple(gate), (.094, .006, .132), "black", .0015, rot),
        c.box("Pneumatic valve block", on_gate(.004, .010, -.024), (.068, .042, .086), "paint", .005, rot),
        c.rod("Pneumatic gate mount", on_gate(.010, .010, -.024), (wall_x(1, -.41, .435), -.41, .435), .009, "steel", 10),
    ]
    for x_s in (-.022, .022):
        hyd_p.append(c.box("Gate slot rim", on_gate(x_s, .014, .0026), (.016, .0012, .084), "steel", .0004, rot))
    join_meshes("Pneumatic gear flap selector", hyd_p, c.group)
    cx, cy, cz = on_gate(0.0, -.046, .0065)
    c.placard_front("Hydraulic", cx, cy, cz, .084, .026, tilt_deg=-math.degrees(tilt))
    for x_s, lmat, anim in ((-.022, "red", "GearLever"), (.022, "alloy", "FlapLever")):
        arm = [
            c.strip(f"{anim} arm", on_gate(x_s, .014, -.028), on_gate(x_s, .014, .036), .007, .006, "alloy"),
            c.knob_sculpted(f"{anim} knob", *on_gate(x_s, .014, .042), .0085, .0085, .0085, lmat),
        ]
        c.animated_specs.append((anim, arm, on_gate(x_s, .014, -.028), None))

    # 2. ESBR-3P Electric Bomb & Rocket Salvo Selector Box (signature Il-2M3 ground-attack control!)
    sx, sy_b, sz_b = .326, -.640, .480
    c.box("ESBR-3P salvo box", (sx, sy_b, sz_b), (.076, .165, .088), "black", .006)
    c.rod("ESBR-3P box mount", (sx, sy_b, sz_b), (wall_x(1, sy_b, sz_b), sy_b, sz_b), .009, "steel", 10)
    c.placard_side("Salvo", sx - .040, sy_b, sz_b + .022, .105, .033, normal_x=-1.0)
    c.disk("Salvo selector knob", (sx - .042, sy_b + .035, sz_b - .016), .016, .012, "bakelite_brown", 18, (1, 0, 0))
    c.disk("Rocket salvo switch", (sx - .042, sy_b - .030, sz_b - .016), .013, .012, "red", 16, (1, 0, 0))

    # 3. Electrical Switch Panel & KPA-3 Oxygen Regulator (starboard aft)
    ex, ey, ez = .328, -.845, .495
    c.box("Electrical panel box", (ex, ey, ez), (.068, .155, .074), "black", .006)
    c.rod("Electrical panel mount", (ex, ey, ez), (wall_x(1, ey, ez), ey, ez), .008, "steel", 10)
    c.placard_side("Electrical", ex - .036, ey, ez + .018, .092, .027, normal_x=-1.0)
    for i in range(4):
        sy_s = ey + .045 - i * .030
        c.disk("Electrical switch nut", (ex - .036, sy_s, ez - .014), .006, .005, "steel", 10, (1, 0, 0))
        c.rod("Electrical toggle", (ex - .038, sy_s, ez - .014), (ex - .052, sy_s, ez - .006), .0026, "alloy", 8)

    ox, oy, oz = .336, -.685, .325
    c.box("KPA-3 oxygen regulator", (ox, oy, oz), (.062, .096, .072), "paint", .005)
    c.rod("Oxygen mount", (ox, oy, oz), (wall_x(1, oy, oz), oy, oz), .008, "steel", 10)
    c.placard_side("Oxygen", ox - .033, oy, oz + .018, .076, .027, normal_x=-1.0)

    # 4. Cockpit UL-2 UV Instrument Flood Lamps bolted flush onto forward Armoured sill longeron (z=0.454..0.467)
    for side in (-1, 1):
        uv_parts = [
            c.box("UV flood clamp", (side * .366, -.365, .474), (.024, .034, .022), "frame", .002),
            c.rod("UV flood stalk", (side * .366, -.365, .482), (side * .348, -.355, .496), .005, "steel", 10),
            c.disk("UV flood lamp", (side * .344, -.350, .498), .012, .022, "black", 14, (-side * .65, .65, .38)),
        ]
        join_meshes("UV flood lamp assembly", uv_parts, c.group)


def build_shadow_proxy(c: Il2ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    rings = []
    for y in (-1.12, -0.86, -0.58, -0.34, -0.10):
        ox = min(0.380, fuselage_outer_x(y, 0.35, fuse_bvh) - 0.030)
        z_s = 0.455 if y <= -0.34 else 0.650
        rings.append([
            (ox * 0.65, y, z_s), (ox, y, .35), (.68 * ox, y, .11),
            (-.68 * ox, y, .11), (-ox, y, .35), (-ox * 0.65, y, z_s),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", PANEL_XZ, -.208, .010, "frame", 0))
    c.live.append(c.slab("CabinShadowHeadPlate", rear_bulkhead_outline(.012, .12), Vector((0.0, -.008, 0.0)), "frame"))


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    (_, y0, z0), (_, y1, z1) = ARMOUR_EDGE[0], ARMOUR_EDGE[1]
    print(f"[il2m3-cockpit] ArmourPane rake {math.degrees(math.atan2(y0 - y1, z1 - z0)):.2f} deg from vertical")

    with tempfile.TemporaryDirectory(prefix="il2m3_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "il2m3_cockpit_atlas.png")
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
            for key in ("crinkle", "a14", "armour", "frame", "rubber")
        }

        c = Il2ShowcaseCockpit(atlas_path, surface_maps)
        build_armoured_tub_and_seat(c, ext)
        build_armoured_canopy(c, ext)
        build_panel_and_pbp1b_sight(c)
        build_sidewall_controls(c, ext)
        build_shadow_proxy(c, ext)
        c.export(output)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_il2_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/il2m3/model/il2m3_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/il2m3/model/il2m3_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
