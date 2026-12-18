"""Build the showcase Messerschmitt Bf 109 G-6 Erla cockpit; see spec 0016.

Refitted directly to the Dec 8 CC BY 4.0 GRIP420-derived exterior geometry
(`bf109-g6_lod0.glb`: `Canopy`, `CanopyHoodGlass`, `FuselageFront`,
`FuselageCenter`, `FuselageRear`) so the Erla Haube glazing, angular armoured
windscreen, forward cowl deck, aft turtledeck, and lower tub close cleanly
with zero exterior clipping while preserving every live node and material
contract expected by `FighterCockpit.cs` and `tools/cockpit_smoke_test.sh`.

100% original geometry & procedural textures (Protected ADR-0015).
"""

from __future__ import annotations

import argparse
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path

# Support --gen-maps-dir under system python3 (which has Pillow) before importing bpy.
_GEN_MAPS_MODE = "--gen-maps-dir" in sys.argv
if not _GEN_MAPS_MODE:
    import bmesh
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
# 2048x2048 Showcase Luftwaffe Dial & Placard Atlas (6x6 @ 340 px cells)
# Calibrated 1:1 to FighterCockpit.cs Bf109 instrument angles.
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 340
ATLAS_COLS = 6
CARD_AUDIT_ID = "bf109-g6"
ART_PX = 512

# (title, unit, marks, angles_cw_from_12, minor_divisions)
BF109_DIALS: dict[str, tuple] = {
    "Airspeed": (
        "FAHRT", "km/h",
        (100, 150, 200, 300, 400, 500, 600, 700, 750),
        (-144, -132, -110, -60, -8, 44, 94, 132, 150),
        2,
    ),
    "Horizon": ("", "", (), (), 1),
    "Turn": ("WENDEZEIGER", "L             R", (), (), 1),
    "Altitude": ("HÖHE", "100 m", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "km", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("", "", (), (), 1),
    "Climb": (
        "STEIGT/SINKT", "m/s",
        (30, 20, 10, 5, 0, 5, 10, 20, 30),
        (-139, -107, -71, -43, 0, 43, 71, 107, 139),
        2,
    ),
    "Rpm": ("DREHZAHL", "U/min x100", (5, 10, 15, 20, 25, 30, 35), tuple(range(-135, 136, 45)), 5),
    "Boost": ("LADEDRUCK", "ata", ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6", "1.8"), tuple(range(-135, 136, 45)), 4),
    "Coolant": ("KÜHLSTOFF", "°C", (40, 60, 80, 100, 120, 140), tuple(range(-135, 136, 54)), 4),
    "OilTemp": ("SCHMIERSTOFF", "°C", (0, 20, 40, 60, 80, 100, 120), tuple(range(-135, 136, 45)), 4),
    "Fuel": ("KRAFTSTOFF", "Liter", (0, 100, 200, 300, 400), (-135, -67.5, 0, 67.5, 135), 4),
    "OilPressure": ("ÖLDRUCK", "kg/cm²", (0, 3, 6, 9, 12), (-135, -67.5, 0, 67.5, 135), 3),
    "FuelPressure": ("KRAFTST.DRUCK", "kg/cm²", (0, 1, 2, 3), (-135, -45, 45, 135), 4),
    "Compass": ("", "", ("N", 3, 6, "O", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30)), 3),
    "Oxygen": ("SAUERSTOFF", "kg/cm²", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "Clock": ("BORDUHR", "Bo-Uk 1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
    # Finnish G-6 guide / K-4 instrument-flight panel practice: AFN-2 homing indicator
    "Homing": ("AFN-2", "PEILANZEIGER", (), (), 1),
}

BF109_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    "Airspeed": [(118, 150, (196, 46, 36))],
    "Rpm": [(-25, 45, (64, 154, 72)), (45, 72, (206, 162, 52)), (72, 135, (196, 46, 36))],
    "Boost": [(23, 52, (206, 162, 52)), (52, 135, (196, 46, 36))],
    "Coolant": [(-27, 48, (64, 154, 72)), (48, 81, (206, 162, 52)), (81, 135, (196, 46, 36))],
    "OilTemp": [(68, 95, (206, 162, 52)), (95, 135, (196, 46, 36))],
    "Fuel": [(-135, -88, (196, 46, 36))],
    "Oxygen": [(-135, -80, (196, 46, 36)), (-45, 135, (56, 136, 186))],
}

FL_CODES: dict[str, str] = {
    "Airspeed": "Fl.22234",
    "Altitude": "Fl.22320",
    "Climb": "Fl.22382",
    "Rpm": "Fl.22266",
    "Boost": "Fl.22371",
    "Coolant": "Fl.20342",
    "OilTemp": "Fl.20345",
    "Fuel": "Fl.20723",
    "OilPressure": "Fl.20512",
    "FuelPressure": "Fl.20515",
    "Oxygen": "Fl.30420",
}

# Wide-aspect & rectangular German placards: (line1, line2, aspect_w_over_h, style)
BF109_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Szkk": ("SZKK 3  —  SCHUSSZÄHLER", "MG 151/20   ·   2× MG 131", 6.6, "dark"),
    "Gear": ("FAHRWERK", "EIN   /   AUS", 4.0, "dark"),
    "Sight": ("REVI 16 B", "Fl. 52955", 2.4, "dark"),
    "Trim": ("HÖHENFLOSSE", "KOPF  /  SCHWANZ", 3.8, "dark"),
    "Flap": ("LANDEKLAPPEN", "AUF   /   ZU", 3.8, "dark"),
    "Power": ("GASHEBEL", "LEERLAUF  /  VOLL", 4, "dark"),
    "Radiator": ("KÜHLERKLAPPEN", "AUF   /   ZU", 3.82, "dark"),
    "Electrical": ("BORDNETZ", "SELBSTSCHALTER", 8.46, "dark"),
    "Radio": ("FuG 16 ZY", "FERN  /  NAH  /  Y", 6.25, "dark"),
    "FuelLine": ("KRAFTSTOFF-SCHAUGLAS", "400 LITER  B4", 5.08, "yellow"),
    "OxygenValve": ("HÖHENATEMGERÄT", "SAUERSTOFF  AUF/ZU", 3.84, "blue"),
    "Magneto": ("ZÜNDUNG", "0 · M1 · M2 · M1+2", 3.4, "dark"),
    "Cannon": ("2 cm MG 151/20", "SCHUSSBEREIT", 3.0, "dark"),
    "Latch": ("HAUBENVERRIEGELUNG", "ZU  /  NOTABWURF", 4.0, "red"),
    "Emergency": ("NOTAUSFAHREN", "FAHRWERK / KLAPPEN", 3.82, "red"),
    "Counter200": ("2 0 0", "MG 151", 1.8, "counter"),
    "Counter300": ("3 0 0", "MG 131", 1.8, "counter"),
    "Dimmer": ("INSTR.-BEL.", "DUNKEL / HELL", 3.23, "dark"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(BF109_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(BF109_PLACARDS, len(ATLAS_SLOTS))})
assert len(ATLAS_SLOTS) <= ATLAS_COLS * ATLAS_COLS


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


def generate_bf109_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase Luftwaffe dial & placard atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (22, 24, 26))
    fonts = {s: _load_pil_font(s) for s in (16, 20, 24, 28, 32, 36, 42, 48, 60, 74)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(BF109_DIALS.items()):
        rng = random.Random(idx * 101 + 19)
        coarse = Image.new("L", (48, 48))
        coarse.putdata([rng.randrange(20, 29) for _ in range(48 * 48)])
        fine = Image.new("L", (160, 160))
        fine.putdata([rng.randrange(0, 6) for _ in range(160 * 160)])
        base_l = coarse.resize((ART_PX, ART_PX), Image.Resampling.BICUBIC)
        fine_l = fine.resize((ART_PX, ART_PX), Image.Resampling.BILINEAR)
        tile = Image.new("RGB", (ART_PX, ART_PX))
        bpx, fpx, tpx = base_l.load(), fine_l.load(), tile.load()
        for yy in range(ART_PX):
            for xx in range(ART_PX):
                v = bpx[xx, yy] + fpx[xx, yy] - 2
                # Slight slate-blue RLM 66 dark dial lacquer
                tpx[xx, yy] = (max(12, v - 1), max(14, v), max(16, v + 2))

        draw = ImageDraw.Draw(tile)
        # Authentic Luftwaffe pale radium-cream / pale-yellow instrument luminous paint
        ink = (234, 228, 184)
        muted = (164, 162, 138)
        label, unit, marks, angles, divisions = spec

        # Subtle inner dial ring
        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 56, 60), width=2)

        # Operational colour arcs (red/yellow/green)
        for a0, a1, col in BF109_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=9)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            fsize = 36 if len(marks) <= 9 else 28
            draw.text(dial_pt(angle, 156), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle:
                    for k in range(1, divisions):
                        sub = angle + (end - angle) * k / divisions
                        is_half = (divisions % 2 == 0 and k == divisions // 2)
                        r_in = 198 if is_half else 207
                        draw.line((dial_pt(sub, 223), dial_pt(sub, r_in)),
                                  fill=ink if is_half else muted, width=4 if is_half else 3)

        # Dial face retaining screws
        if name not in {"Horizon", "Direction", "Compass", "AltitudeThousands"}:
            for sx, sy in ((c - 28, c + 48), (c + 28, c + 48)):
                draw.ellipse((sx - 6, sy - 6, sx + 6, sy + 6), fill=(46, 50, 54), outline=(82, 86, 90), width=1)
                draw.line((sx - 4, sy - 2, sx + 4, sy + 2), fill=(16, 18, 20), width=2)

        if label:
            draw.text((c, 188), label, font=fonts[28 if len(label) > 10 else 32], fill=ink, anchor="mm")
        if unit:
            draw.text((c, 326), unit, font=fonts[24], fill=muted, anchor="mm")
        if name in FL_CODES:
            draw.text((c, 392), FL_CODES[name], font=fonts[16], fill=(116, 120, 114), anchor="mm")

        if name == "Horizon":
            draw.arc((44, 44, 468, 468), 200, 340, fill=ink, width=6)
            for ang in (-60, -45, -30, -15, 0, 15, 30, 45, 60):
                w = 6 if ang in (-30, 0, 30) else 4
                r_in = 184 if ang == 0 else 192
                draw.line((dial_pt(ang, 214), dial_pt(ang, r_in)), fill=ink, width=w)
            draw.polygon([(c, 50), (c - 10, 68), (c + 10, 68)], fill=ink)

        elif name == "Turn":
            draw.arc((88, 168, 424, 372), 38, 142, fill=(64, 68, 70), width=20)
            draw.arc((88, 168, 424, 372), 39, 141, fill=muted, width=7)
            for xx in (214, 298):
                draw.line((xx, 332, xx, 376), fill=ink, width=6)
            for ang in (-45, -22.5, 0, 22.5, 45):
                r_in = 190 if ang in (-45, 0, 45) else 204
                draw.line((dial_pt(ang, 222), dial_pt(ang, r_in)), fill=ink, width=5)

        elif name == "Direction":
            draw.rounded_rectangle((96, 150, 416, 336), radius=18, fill=(34, 38, 42), outline=muted, width=5)
            draw.line((c, 160, c, 194), fill=ink, width=6)

        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 72, 74), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(108, 114, 108), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(238, 226, 174), width=6)

        elif name == "Altitude":
            # Kollsman barometric pressure sub-window
            draw.rounded_rectangle((c + 56, c - 26, c + 144, c + 26), radius=8,
                                   fill=(36, 40, 42), outline=muted, width=3)
            draw.text((c + 100, c), "1013", font=fonts[20], fill=ink, anchor="mm")

        elif name in {"OilPressure", "FuelPressure", "Oxygen", "Clock"}:
            # Parked static hands for non-simulated / auxiliary gauges
            ang_park = {"OilPressure": 15.0, "FuelPressure": -12.0, "Oxygen": 38.0, "Clock": 310.0}[name]
            px1, py1 = dial_pt(ang_park, 178)
            px0, py0 = dial_pt(ang_park + 180, 38)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 40), outline=ink, width=3)
            if name == "Clock":
                draw.ellipse((c - 58, c + 36, c + 58, c + 152), outline=muted, width=3)
                draw.line((c, c + 94, c + 24, c + 64), fill=ink, width=4)

        elif name == "Homing":
            # AFN-2 crossed-pointer homing face (parked neutral; static bars, no invented telemetry binding).
            draw.ellipse((c - 154, c - 154, c + 154, c + 154), outline=(66, 72, 74), width=3)
            draw.line((c, c - 142, c, c + 142), fill=muted, width=5)
            draw.line((c - 142, c, c + 142, c), fill=muted, width=5)
            draw.rectangle((c - 122, c - 16, c - 16, c + 16), outline=ink, width=5)
            draw.rectangle((c + 16, c - 16, c + 122, c + 16), outline=ink, width=5)
            draw.polygon([(c, c - 58), (c - 13, c - 34), (c + 13, c - 34)], fill=ink)
            draw.polygon([(c, c + 58), (c - 13, c + 34), (c + 13, c + 34)], fill=ink)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    # Paint each placard at its plate aspect inside a band of the square cell; badge()

    # samples only that band (placard_uv_corners), so lettering keeps 1:1 texels.
    from cockpit_card_audit import WIDE_STRIP_ASPECT, fit_font, letterbox_square, strip_size, wide_strip

    for name, (l1, l2, aspect, style) in BF109_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        if style == "counter":
            strip = Image.new("RGB", (w_px, h_px), (20, 22, 24))
            d = ImageDraw.Draw(strip)
            d.rounded_rectangle((12, 12, w_px - 12, h_px - 12), radius=14,
                                fill=(18, 20, 22), outline=(120, 124, 128), width=5)
            d.text((w_px * 0.5, h_px * 0.40), l1, font=_load_pil_font(int(h_px * 0.42)), fill=(238, 236, 220), anchor="mm")
            d.text((w_px * 0.5, h_px * 0.80), l2, font=_load_pil_font(int(h_px * 0.17)), fill=(166, 168, 162), anchor="mm")
        else:
            bg_map = {
                "dark": (30, 33, 36),
                "red": (118, 26, 22),
                "yellow": (132, 98, 24),
                "blue": (32, 66, 94),
            }
            fg_map = {
                "dark": ((230, 226, 206), (176, 178, 170), (144, 148, 152)),
                "red": ((244, 238, 226), (224, 204, 194), (218, 198, 188)),
                "yellow": ((24, 24, 22), (44, 40, 28), (64, 56, 36)),
                "blue": ((236, 240, 244), (192, 212, 228), (168, 194, 214)),
            }
            bg = bg_map[style]
            fg1, fg2, brd = fg_map[style]
            strip = Image.new("RGB", (w_px, h_px), bg)
            d = ImageDraw.Draw(strip)
            d.rounded_rectangle((8, 8, w_px - 8, h_px - 8), radius=12, outline=brd, width=5)
            for rx, ry in ((24, 24), (w_px - 24, 24), (24, h_px - 24), (w_px - 24, h_px - 24)):
                d.ellipse((rx - 7, ry - 7, rx + 7, ry + 7), fill=brd, outline=(18, 20, 22), width=2)
            f1 = fit_font(_load_pil_font, d, l1, max(18, int(h_px * 0.31)), w_px - 88)
            f2 = fit_font(_load_pil_font, d, l2, max(14, int(h_px * 0.22)), w_px - 88)
            d.text((w_px * 0.5, h_px * 0.34), l1, font=f1, fill=fg1, anchor="mm")
            d.line((44, h_px * 0.56, w_px - 44, h_px * 0.56), fill=brd, width=2)
            d.text((w_px * 0.5, h_px * 0.76), l2, font=f2, fill=fg2, anchor="mm")
        if aspect >= WIDE_STRIP_ASPECT:
            strip = wide_strip(_load_pil_font, (w_px, h_px), l1, l2, strip.getpixel((0, 0)), fg1, brd)
        paste_tile(slot, letterbox_square(strip, strip.getpixel((0, 0))))

    atlas.save(path)


def generate_surface_maps(tmp_dir: Path) -> dict[str, tuple[str, str, str]]:
    """Synthesize seamless 100% original RLM 66 crinkle & painted-metal PBR textures."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(1944)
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
        nx, ny = -dx, -dy
        inv = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
        rgb = np.stack([(nx * inv * 0.5 + 0.5), (ny * inv * 0.5 + 0.5), (nz * inv * 0.5 + 0.5)], axis=-1)
        return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)

    # 1. RLM 66 Matte Crinkle-Enamel Panel (#2f3438 calibrated)
    crinkle_h = 0.55 * _tile_noise(160) + 0.35 * _tile_noise(96) + 0.20 * _tile_noise(32)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(47 + crinkle_h * 22, 24, 72)
    crinkle_albedo[..., 1] = np.clip(52 + crinkle_h * 22, 28, 76)
    crinkle_albedo[..., 2] = np.clip(56 + crinkle_h * 24, 32, 82)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.2)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(174 + crinkle_h * 32, 130, 225)  # roughness ~0.68
    crinkle_orm[..., 2] = 18  # metallic ~0.07

    # 2. RLM 66 Sprayed Lacquer Painted Sheet Metal (tub/sidewalls)
    metal_h = 0.25 * _tile_noise(128) + 0.45 * _tile_noise(32) + 0.30 * _tile_noise(12)
    metal_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    metal_albedo[..., 0] = np.clip(50 + metal_h * 18, 30, 74)
    metal_albedo[..., 1] = np.clip(55 + metal_h * 18, 34, 78)
    metal_albedo[..., 2] = np.clip(60 + metal_h * 20, 38, 84)
    metal_nrm = _height_to_normal(metal_h, 1.35)
    metal_orm = np.zeros((n, n, 3), dtype=np.uint8)
    metal_orm[..., 0] = 255
    metal_orm[..., 1] = np.clip(146 + metal_h * 28, 108, 195)  # roughness ~0.57
    metal_orm[..., 2] = 36  # metallic ~0.14

    # 3. RLM 66 Frame / Hardware Satin Painted Alloy (#373d42)
    frame_h = 0.22 * _tile_noise(96) + 0.40 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(57 + frame_h * 20, 36, 84)
    frame_albedo[..., 1] = np.clip(62 + frame_h * 20, 40, 88)
    frame_albedo[..., 2] = np.clip(68 + frame_h * 22, 44, 94)
    frame_nrm = _height_to_normal(frame_h, 1.15)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(116 + frame_h * 26, 84, 165)  # roughness ~0.45
    frame_orm[..., 2] = 68  # metallic ~0.27

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_albedo, crinkle_nrm, crinkle_orm),
        ("metal", metal_albedo, metal_nrm, metal_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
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
# Exterior LOD0 BVH Extraction (Canopy, CanopyHoodGlass, Fuselage)
# ---------------------------------------------------------------------------


def extract_exterior_geometry(exterior_path: Path) -> dict:
    """Import bf109-g6_lod0.glb once to extract BVHs & exact windscreen anchors."""
    reset_scene()
    result = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in result:
        raise RuntimeError(f"Could not import {exterior_path}: {result}")

    def make_bvh(names: tuple[str, ...]) -> BVHTree:
        verts, tris, off = [], [], 0
        for n in names:
            obj = bpy.data.objects.get(n)
            if obj is None or obj.type != "MESH":
                continue
            obj.data.calc_loop_triangles()
            mw = obj.matrix_world
            verts.extend(mw @ v.co for v in obj.data.vertices)
            tris.extend((t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off)
                        for t in obj.data.loop_triangles)
            off += len(obj.data.vertices)
        return BVHTree.FromPolygons(verts, tris, all_triangles=True)

    canopy_obj = bpy.data.objects.get("Canopy")
    canopy_vs = [canopy_obj.matrix_world @ v.co for v in canopy_obj.data.vertices] if canopy_obj else []
    return {
        "windscreen_bvh": make_bvh(("Canopy",)),
        "hood_bvh": make_bvh(("CanopyHoodGlass",)),
        "canopy_bvh": make_bvh(("Canopy", "CanopyHoodGlass")),
        "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
        "hull_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear", "Canopy", "CanopyHoodGlass")),
        "canopy_verts": canopy_vs,
    }


def snap_to_bvh(pt, bvh: BVHTree) -> Vector:
    loc, _, _, _ = bvh.find_nearest(Vector(pt))
    return Vector(loc) if loc is not None else Vector(pt)


def sample_hood_ring(y: float, hood_bvh: BVHTree, count: int = 65) -> list[tuple[float, float, float]]:
    """Sample symmetric starboard-to-port Erla cross-section on CanopyHoodGlass."""
    origin = Vector((0.0, y, 0.452))
    ring: list[Vector] = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        if i == 0:
            p = snap_to_bvh((0.36, y, 0.440), hood_bvh)
            ring.append(Vector((abs(p.x), y, p.z)))
            continue
        if i == count - 1:
            p = snap_to_bvh((-0.36, y, 0.440), hood_bvh)
            ring.append(Vector((-abs(p.x), y, p.z)))
            continue
        direction = Vector((math.cos(theta), 0.0, math.sin(theta))).normalized()
        hit, _, _, _ = hood_bvh.ray_cast(origin, direction, 1.0)
        if hit is not None:
            ring.append(Vector((hit.x, y, hit.z)))
        else:
            p = snap_to_bvh(origin + direction * 0.35, hood_bvh)
            ring.append(Vector((p.x, y, p.z)))

    half = count // 2
    sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * count
    for i in range(half):
        a, b = ring[i], ring[count - 1 - i]
        x = 0.5 * (abs(a.x) + abs(b.x))
        z = 0.5 * (a.z + b.z)
        p_pos = snap_to_bvh((x, y, z), hood_bvh)
        sym[i] = (abs(p_pos.x), p_pos.y, p_pos.z)
        sym[count - 1 - i] = (-abs(p_pos.x), p_pos.y, p_pos.z)
    mid = snap_to_bvh((0.0, y, ring[half].z), hood_bvh)
    sym[half] = (0.0, mid.y, mid.z)
    return sym


def fuselage_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
    """Measure exact half-width of the exterior fuselage at (y, z)."""
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.0, y, z)), Vector((-1.0, 0.0, 0.0)), 1.5)
    if hit is not None:
        return abs(hit.x)
    loc, _, _, _ = fuse_bvh.find_nearest(Vector((0.36, y, z)))
    return abs(loc.x) if loc is not None else 0.33


# ---------------------------------------------------------------------------
# Showcase Cockpit Builder Context
# ---------------------------------------------------------------------------


class Bf109ShowcaseCockpit:
    def __init__(self, atlas_path: str, surface_maps: dict[str, tuple[str, str, str]]):
        reset_scene()
        self.group = new_collection("HeroCockpit")
        self.live: list[bpy.types.Object] = []
        self.covers: list[bpy.types.Object] = []
        self.atlas_objects: set[bpy.types.Object] = set()
        self.cards = CardRegistry()
        self.slots = ATLAS_SLOTS

        crinkle_alb, crinkle_nrm, crinkle_orm = surface_maps["crinkle"]
        metal_alb, metal_nrm, metal_orm = surface_maps["metal"]
        frame_alb, frame_nrm, frame_orm = surface_maps["frame"]

        # Note: material names deliberately avoid the 9 legacy SetFinishes keys
        # ("CockpitCrackle", "CockpitRlm66", etc.) so Godot preserves our custom
        # procedural RLM 66 textures/normals/alpha while still matching
        # cockpit_geometry.toml globs (*Crackle*, *Blind*, *Frame*).
        panel_mat = image_material("Bf109PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("Bf109BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        tub_mat = image_material("Bf109Rlm66Tub", metal_alb, metal_nrm, uv_scale=2.2, orm_path=metal_orm)
        frame_mat = image_material("Bf109Rlm66Frame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "paint": tub_mat,
            "frame": frame_mat,
            "flange": material("Bf109Rlm66FrameFlange", (.026, .030, .034), .42, .28),
            "black": material("Bf109Bakelite", (.020, .018, .017), .36, .02),
            "steel": material("Bf109Steel", (.24, .25, .24), .34, .82),
            "alloy": material("Bf109Alloy", (.42, .44, .42), .30, .86),
            "zinc": material("Bf109Fasteners", (.26, .27, .24), .42, .68),
            "brass": material("Bf109Brass", (.38, .24, .075), .36, .82),
            "copper": material("Bf109Copper", (.44, .19, .09), .38, .80),
            "oxide": material("Bf109BrownPrimer", (.155, .065, .042), .54, .22),
            "red": material("Bf109Red", (.42, .034, .020), .40, .05),
            "yellow": material("Bf109Yellow", (.72, .42, .028), .44, .02),
            "fuel_fluid": material("Bf109FuelFluid", (.86, .54, .03), .22, .0, alpha=.88, double_sided=True),
            "fuel_glass": material("Bf109FuelGlass", (.36, .42, .38), .08, .05, alpha=.14, double_sided=True),
            "sun_filter": material("Bf109SunFilterGlass", (.04, .07, .045), .08, .05, alpha=.66, double_sided=True),
            "armour_edge": material("Bf109ArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("Bf109ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "blue": material("Bf109SlateBlue", (.045, .085, .115), .48, .18),
            "green": material("Bf109CoolantGreen", (.040, .120, .052), .46, .04),
            "leather": material("Bf109Leather", (.042, .030, .022), .72, .0),
            "webbing": material("Bf109Webbing", (.28, .23, .13), .88, .0, double_sided=True),
            "rubber": material("Bf109Rubber", (.018, .020, .019), .84, .0),
            "ink": material("Bf109Needle", (.82, .78, .58), .52, .04),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("Bf109DialAtlas", atlas_path, roughness=.66, metallic=.04),
        }
        # Wire vertex-color ContactAO multiplication into solid structural materials so glTF exports COLOR_0 cleanly.
        for key, mat in self.mat.items():
            if key in {"glass", "fuel_glass", "fuel_fluid", "sun_filter", "armour_edge", "refl_edge", "dial"}:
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
        """Planar dial/placard/needle card: authored winding kept, registered for the audit.

        `mesh()` runs recalc_face_normals, which flips lone planar faces arbitrarily and
        mirrored dial art; see tools/blender/cockpit_card_audit.py.
        """
        obj = create_card(self.group, name, verts, faces, self.mat[mat_key])
        if kind is None:
            kind = ("needle" if name.startswith("Needle")
                    else "rotor" if name in {"DirectionCard", "CompassCard"} else "card")
        self.cards.add(obj, facing, kind)
        return obj

    def placard_uv_map(self, slot_key: str):
        """Tile UVs for (BL, BR, TR, TL): placards sample only their aspect-true band."""
        spec = BF109_PLACARDS.get(slot_key)
        if spec is None:
            return ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
        return placard_uv_corners(spec[2])

    def audit_cards(self) -> None:
        """Fail the build on any back-facing, mirrored, upside-down or stretched card."""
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

    def strip(self, name: str, a, b, width: float, depth: float, mat_key: str):
        a_v, b_v = Vector(a), Vector(b)
        obj = self.box(name, (a_v + b_v) / 2, (width, (b_v - a_v).length, depth), mat_key, min(width, depth) * .22)
        obj.rotation_mode = "QUATERNION"
        obj.rotation_quaternion = (b_v - a_v).to_track_quat("Y", "Z")
        return obj

    def swept_section(
        self,
        name: str,
        points,
        profile_2d,
        inward_fn,
        mat_key: str,
        split_deg: float = 28.0,
        flange_mat: str | None = None,
        flange_edges=(),
    ):
        pts = [Vector(p) for p in points]
        n_pts = len(pts)
        n_prof = len(profile_2d)
        verts = []
        prev_v = None
        for i, p in enumerate(pts):
            if i == 0:
                t = (pts[1] - pts[0]).normalized()
            elif i == n_pts - 1:
                t = (pts[-1] - pts[-2]).normalized()
            else:
                t = (pts[i + 1] - pts[i - 1]).normalized()
            raw_v = Vector(inward_fn(p)).normalized()
            v = raw_v - t * raw_v.dot(t)
            if v.length_squared < 1e-8:
                v = prev_v if prev_v is not None else Vector((0.0, 0.0, -1.0))
            else:
                v.normalize()
            if prev_v is not None and v.dot(prev_v) < 0.0:
                v = -v
            prev_v = v
            u = t.cross(v).normalized()
            v = u.cross(t).normalized()
            for pu, pv in profile_2d:
                verts.append(tuple(p + u * pu + v * pv))
        faces = [
            (i * n_prof + j, i * n_prof + (j + 1) % n_prof,
             (i + 1) * n_prof + (j + 1) % n_prof, (i + 1) * n_prof + j)
            for i in range(n_pts - 1) for j in range(n_prof)
        ]
        faces.append(tuple(range(n_prof - 1, -1, -1)))
        base_last = (n_pts - 1) * n_prof
        faces.append(tuple(base_last + j for j in range(n_prof)))
        obj = self.mesh(name, verts, faces, mat_key, smooth=True, split_deg=split_deg)
        if flange_mat is not None and flange_edges:
            obj.data.materials.append(self.mat[flange_mat])
            flange_set = set(flange_edges)
            n_strip = (n_pts - 1) * n_prof
            for idx, poly in enumerate(obj.data.polygons):
                if idx < n_strip and (idx % n_prof) in flange_set:
                    poly.material_index = 1
        return obj

    def screw(self, p, r: float = .0034, axis=(0, -1, 0), mat_key: str = "zinc"):
        self.disk("Screw head", p, r, .0024, mat_key, 10, axis)
        n = Vector(axis).normalized()
        along = n.cross(Vector((.825, .38, .32))).normalized()
        center = Vector(p) + n * .0013
        self.rod("Recessed slot", center - along * r * .62, center + along * r * .62, .00042, "black", 4)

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
    def circle(r: float, y: float = 0.0, segments: int = 40):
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
        self.box(f"{key} backing", (x, y + .0025, z), (w + .004, .0035, h + .004), "steel", .0008,
                 rotation=(math.radians(tilt_deg), 0, 0))
        ct, st = math.cos(math.radians(tilt_deg)), math.sin(math.radians(tilt_deg))
        hw, hh = w * 0.5, h * 0.5
        pts = [
            (x - hw, y + hh * st, z - hh * ct),
            (x + hw, y + hh * st, z - hh * ct),
            (x + hw, y - hh * st, z + hh * ct),
            (x - hw, y - hh * st, z + hh * ct),
        ]
        return self.badge(key, pts)

    def placard_side(self, key: str, x: float, y: float, z: float, len_y: float, h_z: float, normal_x: float = 1.0):
        nx = 1.0 if normal_x >= 0 else -1.0
        self.box(f"{key} plate", (x - nx * .0022, y, z), (.0036, len_y + .004, h_z + .004), "steel", .0008)
        hy, hz = len_y * 0.5, h_z * 0.5
        if nx > 0:
            # Port wall (facing +X): looking port (-X), screen right is forward (+Y)
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
        else:
            # Starboard wall (facing -X): looking starboard (+X), screen right is aft (-Y)
            pts = [(x, y + hy, z - hz), (x, y - hy, z - hz), (x, y - hy, z + hz), (x, y + hy, z + hz)]
        return self.badge(f"{key} label", pts, key=key)

    def pane(self, name: str, corners):
        obj = self.card(name, corners, [(0, 1, 2, 3)], "glass", facing="any", kind="pane")
        uv = obj.data.uv_layers.new().data
        for i, point in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            uv[i].uv = point
        self.live.append(obj)
        return obj

    def face(self, name: str, xyz, r: float, tile: str | None = None):
        verts = self.circle(r)
        obj = self.card(name, verts, [tuple(range(len(verts)))], "dial" if tile else "panel")
        obj.location = xyz
        uv = obj.data.uv_layers.new().data
        for i, (x, _, z) in enumerate(verts):
            u, v = .5 + .5 * x / r, .5 + .5 * z / r
            uv[i].uv = self.uv(tile, u, v) if tile else (u, v)
        if tile:
            self.atlas_objects.add(obj)
        return obj

    def needle(self, name: str, xyz, r: float, width: float = .0018):
        outline = [(-width, -.22 * r), (width, -.22 * r), (width, .54 * r),
                   (0, .93 * r), (-width, .54 * r)]
        obj = self.card(name, [(x, 0, z) for x, z in outline], [tuple(range(len(outline)))], "ink")
        obj.location = xyz
        self.live.append(obj)
        return obj

    def knob_sculpted(self, name: str, cx: float, cy: float, cz: float, rx: float, ry: float, rz: float, mat_key: str):
        n_u, n_v = 24, 12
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

    def instrument(self, name: str, x: float, y: float, z: float, r: float, action: str | None = None):
        # Sculpted bezel: back flange, rounded shoulder, flat painted face band, crest and a
        # chamfered inner lip stepping 10.5 mm down to the dial (IL-2 study Pillar 2).
        profile = [
            (1.14, .004), (1.14, -.004), (1.11, -.0095), (1.075, -.0128),
            (1.00, -.0140), (.965, -.0145), (.925, -.0112), (.905, -.0060), (.89, -.002),
        ]
        n = 40
        verts = [(x + vx, yy, z + vz) for rr, off in profile for vx, yy, vz in self.circle(rr * r, y + off, n)]
        obj = self.mesh(
            f"{name} bezel",
            verts,
            [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j)
             for i in range(len(profile) - 1) for j in range(n)],
            "black",
            True,
            split_deg=50.0,
        )
        obj.data.materials.append(self.mat["steel"])
        # Worn bright edge on the crest and the chamfered inner lip only.
        for poly in list(obj.data.polygons)[5 * n:7 * n]:
            poly.material_index = 1
        code = LUFTWAFFE_BEZEL_CODE.get(name)
        if code is not None and code in self.mat:
            bezel_code_ring(self, name, x, y - .0134, z, r, code)
        self.face(f"{name} dial", (x, y - .004, z), .95 * r, name)
        self.covers.append(self.face(f"{name} glass", (x, y - .0155, z), .90 * r))
        # 4 flush slotted mounting screws in the square flange corners (clear of the bezel)
        for dx in (-.87, .87):
            for dz in (-.87, .87):
                self.screw((x + dx * r, y - .0036, z + dz * r), .0023)
        if action == "horizon":
            self.live.append(self.face("HorizonBall", (x, y - .008, z), .79 * r))
        elif action == "card":
            self.live.append(self.face("DirectionCard", (x, y - .008, z), .78 * r, "Compass"))
            self.box("Lubber index", (x, y - .012, z + r * .68), (.0022, .003, .010), "ink", .0004)
        elif action:
            self.needle("Needle" + name, (x, y - .010, z), .90 * r)
            self.disk("Pointer boss", (x, y - .012, z), .0040, .0024, "black", 14)

    def _assign_cubic_uvs(self, obj: bpy.types.Object) -> None:
        """Assign clean world-space cubic UVs to non-atlas faces while preserving atlas UVs."""
        mesh = obj.data
        uv_layer = mesh.uv_layers.active or mesh.uv_layers.new(name="UVMap")
        uv_data = uv_layer.data
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Bf109DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "Bf109DialAtlas") -> None:
        """Write gentle ContactAO into vertex color COLOR_0 on structural surfaces."""
        data = obj.data
        uv2 = data.uv_layers.get("ContactAO")
        if uv2 is None:
            return
        dial_idx = next((i for i, m in enumerate(data.materials) if m and m.name == atlas_mat_name), -1)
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

        structure = join_cockpit_meshes(
            "CockpitStructure",
            [o for o in self.group.objects if o not in self.live],
            self.group,
        )
        bpy.context.view_layer.objects.active = structure
        for mod in list(structure.modifiers):
            bpy.ops.object.modifier_apply(modifier=mod.name)
        bake_contact_ao(structure)
        self._bake_vertex_ao(structure)

        triangles = 0
        surfaces = 0
        for obj in self.group.objects:
            obj.data.calc_loop_triangles()
            triangles += len(obj.data.loop_triangles)
            surfaces += len(obj.data.materials)
        print(f"Cockpit geometry: {triangles:,} triangles, {surfaces} surfaces before export")
        output.parent.mkdir(parents=True, exist_ok=True)
        export_glb(str(output), list(self.group.objects))


# ---------------------------------------------------------------------------
# Phase 3 polish helpers (IL-2 reference study, Axis Tier 1). Shared by the
# Bf 109 K-4 and Fw 190 A-8/D-9 builders, which import them from here. Every
# helper builds a closed manifold so mesh_object()'s normal recalculation is
# unambiguous, and takes the builder context `c` (mesh(), tube(), rod(), mat).
# ---------------------------------------------------------------------------

# Luftwaffe instrument colour code painted on the bezel face: yellow Kraftstoff,
# blue Sauerstoff, red Ladedruck/Drehzahl/Luftschraube, green Kühlstoff, brown
# Schmierstoff. Blind-flying instruments stay matte black.
LUFTWAFFE_BEZEL_CODE: dict[str, str] = {
    "Fuel": "yellow", "FuelPressure": "yellow", "FuelContents": "yellow",
    "Oxygen": "blue", "Homing": "frame",
    "Boost": "red", "Rpm": "red", "PropPitch": "red",
    "Coolant": "green", "CoolantTemp": "green",
    "OilTemp": "oxide", "OilPressure": "oxide", "Pressure": "oxide",
}


def _frame(axis) -> tuple[Vector, Vector, Vector]:
    n = Vector(axis).normalized()
    ref = Vector((0.0, 0.0, 1.0)) if abs(n.z) < .9 else Vector((1.0, 0.0, 0.0))
    u = n.cross(ref).normalized()
    return n, u, n.cross(u).normalized()


def lathe(c, name: str, ctr, axis, profile, mat_key: str, n: int = 48, smooth: bool = True):
    """Revolve a closed (radius, height) polygon about `axis` through `ctr` (closed manifold)."""
    ax, u, v = _frame(axis)
    o = Vector(ctr)
    m = len(profile)
    verts = [tuple(o + ax * h + r * (math.cos(a) * u + math.sin(a) * v))
             for a in (math.tau * i / n for i in range(n)) for r, h in profile]
    faces = [(i * m + j, i * m + (j + 1) % m, ((i + 1) % n) * m + (j + 1) % m, ((i + 1) % n) * m + j)
             for i in range(n) for j in range(m)]
    return c.mesh(name, verts, faces, mat_key, smooth=smooth, split_deg=40.0)


def bezel_code_ring(c, name: str, x: float, y: float, z: float, r: float, mat_key: str):
    """Painted colour-code band standing ~1 mm proud of the bezel face band."""
    prof = [(1.005 * r, 0.0), (1.075 * r, 0.0), (1.075 * r, -.0012), (1.005 * r, -.0012)]
    return lathe(c, f"{name} colour bezel", (x, y, z), (0, 1, 0), prof, mat_key, 40, smooth=False)


def smooth_path(points, per_seg: int = 6) -> list[Vector]:
    """Uniform Catmull-Rom resample through `points` (end tangents extrapolated)."""
    p = [Vector(q) for q in points]
    if len(p) < 3:
        return [p[0].lerp(p[-1], k / (per_seg * 2)) for k in range(per_seg * 2 + 1)]
    ext = [p[0] * 2 - p[1], *p, p[-1] * 2 - p[-2]]
    out = []
    for i in range(1, len(ext) - 2):
        p0, p1, p2, p3 = ext[i - 1], ext[i], ext[i + 1], ext[i + 2]
        for k in range(per_seg):
            t = k / per_seg
            t2, t3 = t * t, t * t * t
            out.append(.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2
                             + (3 * p1 - p0 - 3 * p2 + p3) * t3))
    out.append(p[-1])
    return out


def sweep_closed(c, name: str, path, section_fn, up_fn, mat_key: str, smooth: bool = True):
    """Sweep a per-station closed cross-section along `path`; capped ends (closed manifold).

    section_fn(i, s) -> list of (u, v) offsets, all stations the same length; v follows
    up_fn(point) projected normal to the path tangent, u = tangent x v.
    """
    pts = [Vector(p) for p in path]
    total = sum((pts[i + 1] - pts[i]).length for i in range(len(pts) - 1)) or 1.0
    verts: list[tuple] = []
    prev = None
    arc = 0.0
    m = 0
    for i, p in enumerate(pts):
        if i:
            arc += (pts[i] - pts[i - 1]).length
        t = (pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]).normalized()
        up = Vector(up_fn(p))
        vv = up - t * up.dot(t)
        if vv.length_squared < 1e-10:
            vv = prev if prev is not None else Vector((0, 0, 1))
        vv.normalize()
        if prev is not None and vv.dot(prev) < 0:
            vv = -vv
        prev = vv
        uu = t.cross(vv).normalized()
        sec = section_fn(i, arc / total)
        m = len(sec)
        verts += [tuple(p + uu * su + vv * sv) for su, sv in sec]
    k = len(pts)
    faces = [(i * m + j, i * m + (j + 1) % m, (i + 1) * m + (j + 1) % m, (i + 1) * m + j)
             for i in range(k - 1) for j in range(m)]
    faces += [tuple(range(m - 1, -1, -1)), tuple((k - 1) * m + j for j in range(m))]
    return c.mesh(name, verts, faces, mat_key, smooth=smooth, split_deg=50.0)


def superellipse(w: float, h: float, n: int = 20, e: float = 0.55, base: float = 0.0):
    """Closed rounded-rectangle section, half width w / half height h, centred on v=base+h."""
    out = []
    for i in range(n):
        a = math.tau * i / n
        ca, sa = math.cos(a), math.sin(a)
        out.append((w * math.copysign(abs(ca) ** e, ca), base + h + h * math.copysign(abs(sa) ** e, sa)))
    return out


def padded_roll(c, name: str, points, w: float, h: float, up_fn, mat_key: str = "leather",
                seam_mat: str = "black", stitch_pitch: float = .011, per_seg: int = 6,
                seams: bool = True):
    """Stitched leather crash pad / coaming roll: soft superellipse section, side welts, stitches."""
    path = smooth_path(points, per_seg)

    def taper_at(s):  # sewn, tapered closures at both ends
        return min(1.0, 0.55 + 6.0 * min(s, 1.0 - s))

    obj = sweep_closed(c, name, path, lambda _i, s: superellipse(w * taper_at(s), h * taper_at(s), 22, .48),
                       up_fn, mat_key)
    if not seams:
        return obj
    # Welted side seams (piping) and a double row of saddle stitches along the crown.
    total = sum((path[i + 1] - path[i]).length for i in range(len(path) - 1))
    frames = []
    prev = None
    for i, p in enumerate(path):
        t = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        up = Vector(up_fn(p))
        vv = up - t * up.dot(t)
        vv = vv.normalized() if vv.length_squared > 1e-10 else (prev or Vector((0, 0, 1)))
        if prev is not None and vv.dot(prev) < 0:
            vv = -vv
        prev = vv
        frames.append((p, t, t.cross(vv).normalized(), vv))
    arcs = [0.0]
    for i in range(len(frames) - 1):
        arcs.append(arcs[-1] + (frames[i + 1][0] - frames[i][0]).length)
    for su in (-1, 1):
        welt = []
        for (p, _, uu, vv), a in zip(frames, arcs):
            tp = taper_at(a / total)
            welt.append(tuple(p + uu * su * w * tp * 1.005 + vv * h * tp))
        c.tube(f"{name} welt", welt[1:-1], .0012, seam_mat, 1)
    n_st = max(2, int(total / stitch_pitch))
    seg_len = [(frames[i + 1][0] - frames[i][0]).length for i in range(len(frames) - 1)]
    acc = [0.0]
    for s in seg_len:
        acc.append(acc[-1] + s)
    j = 0
    for k in range(2, n_st - 2):
        d = total * k / n_st
        while j < len(acc) - 2 and acc[j + 1] < d:
            j += 1
        f = (d - acc[j]) / max(seg_len[j], 1e-9)
        p = frames[j][0].lerp(frames[j + 1][0], f)
        _, t, uu, vv = frames[j]
        tp = taper_at(d / total)
        for su in (-.42, .42):
            a = p + uu * su * w * tp + vv * h * tp * 1.985
            c.rod(f"{name} stitch", tuple(a - t * .0028), tuple(a + t * .0028), .00055, seam_mat, 4)
    return obj


def corrugated_hose(c, name: str, points, r: float, mat_key: str = "rubber", pitch: float = .0075,
                    depth: float = .16, per_seg: int = 10):
    """Corrugated rubber hose: circular section whose radius ripples with arc length."""
    path = smooth_path(points, per_seg)
    total = sum((path[i + 1] - path[i]).length for i in range(len(path) - 1))
    # Resample so every corrugation gets 4 stations.
    step = pitch / 4.0
    dense = [path[0]]
    acc, j = 0.0, 0
    seg = [(path[i + 1] - path[i]).length for i in range(len(path) - 1)]
    d = step
    while d < total:
        while j < len(seg) - 1 and acc + seg[j] < d:
            acc += seg[j]
            j += 1
        dense.append(path[j].lerp(path[j + 1], (d - acc) / max(seg[j], 1e-9)))
        d += step
    dense.append(path[-1])
    n = 12
    def section(i, s):
        rr = r * (1.0 - depth * .5 + depth * .5 * math.cos(math.tau * (s * total) / pitch))
        return [(rr * math.cos(math.tau * q / n), rr * math.sin(math.tau * q / n)) for q in range(n)]
    hose = sweep_closed(c, name, dense, section, lambda _p: (0.0, 0.0, 1.0), mat_key)
    for end, nxt in ((dense[0], dense[1]), (dense[-1], dense[-2])):
        ax = (end - nxt).normalized()
        c.rod(f"{name} clamp", tuple(end - ax * .006), tuple(end + ax * .002), r * 1.18, "steel", 16)
    return hose


def knurled_handwheel(c, name: str, ctr, axis, radius: float, rim_r: float, mat_key: str = "black",
                      teeth: int = 56, spokes: int = 5, spoke_mat: str = "steel", hub_r: float = .022,
                      hub_len: float = .014):
    """Handwheel with a knurled grip rim (teeth on the outer half), pressed spokes and hub."""
    ax, u, v = _frame(axis)
    o = Vector(ctr)
    n_major, n_minor = teeth * 2, 10
    verts = []
    for i in range(n_major):
        a = math.tau * i / n_major
        radial = math.cos(a) * u + math.sin(a) * v
        bump = .32 if i % 2 == 0 else 0.0
        for j in range(n_minor):
            b = math.tau * j / n_minor
            outward = max(0.0, math.cos(b))
            rr = rim_r * (1.0 + bump * outward ** 2)
            verts.append(tuple(o + radial * (radius + rr * math.cos(b)) + ax * rr * math.sin(b)))
    faces = [(i * n_minor + j, i * n_minor + (j + 1) % n_minor,
              ((i + 1) % n_major) * n_minor + (j + 1) % n_minor, ((i + 1) % n_major) * n_minor + j)
             for i in range(n_major) for j in range(n_minor)]
    rim = c.mesh(f"{name} knurled rim", verts, faces, mat_key, smooth=True, split_deg=60.0)
    for k in range(spokes):
        a = math.tau * (k + .5) / spokes
        radial = math.cos(a) * u + math.sin(a) * v
        c.rod(f"{name} spoke", tuple(o + radial * hub_r * .8), tuple(o + radial * (radius - rim_r * .6)),
              rim_r * .55, spoke_mat, 8)
    if hub_r > 0:
        hl = hub_len
        lathe(c, f"{name} hub", o, ax, [(hub_r * .35, -hl), (hub_r, -hl * .8), (hub_r, hl * .55),
                                        (hub_r * .7, hl), (hub_r * .35, hl)], spoke_mat, 24)
    return rim


def pull_handle(c, name: str, base, direction, mat_key: str = "red", length: float = .055,
                grip_w: float = .034, shaft_r: float = .0032):
    """T-grip emergency/primer pull handle: escutcheon collar, shaft and a rounded T grip."""
    d = Vector(direction).normalized()
    b = Vector(base)
    _, u, _ = _frame(d)
    lathe(c, f"{name} escutcheon", b, d, [(shaft_r * 1.3, -.002), (shaft_r * 3.2, -.002),
                                         (shaft_r * 2.6, .003), (shaft_r * 1.3, .004)], "steel", 20)
    tip = b + d * length
    c.rod(f"{name} shaft", tuple(b), tuple(tip), shaft_r, "steel", 10)
    grip = [tip - u * grip_w * .5, tip - u * grip_w * .25 + d * .003, tip + u * grip_w * .25 + d * .003,
            tip + u * grip_w * .5]
    return sweep_closed(c, f"{name} grip", smooth_path(grip, 6),
                        lambda _i, _s: [(.0062 * math.cos(math.tau * q / 12), .0062 * math.sin(math.tau * q / 12))
                                        for q in range(12)],
                        lambda _p, dd=d: tuple(dd), mat_key)


def cable_loom(c, name: str, points, strands: int = 4, r: float = .0026, mat_key: str = "rubber",
               clip_every: int = 3, clip_mat: str = "steel", up=(0.0, 0.0, 1.0)):
    """Bundle of parallel wires along a smooth path, held by P-clips at regular stations."""
    path = smooth_path(points, 5)
    frames = []
    prev = None
    for i, p in enumerate(path):
        t = (path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]).normalized()
        vv = Vector(up) - t * Vector(up).dot(t)
        vv = vv.normalized() if vv.length_squared > 1e-10 else (prev or Vector((0, 0, 1)))
        prev = vv
        frames.append((p, t, t.cross(vv).normalized(), vv))
    for s in range(strands):
        a = math.tau * s / strands
        off = (math.cos(a), math.sin(a))
        c.tube(f"{name} strand", [tuple(p + uu * off[0] * r * 1.25 + vv * off[1] * r * 1.25)
                                  for p, _, uu, vv in frames], r, mat_key if s else "black", 2)
    for p, t, _, _ in frames[2:-2:clip_every * 5]:
        lathe(c, f"{name} P-clip", p, t, [(r * 2.6, -.0035), (r * 3.4, -.0035), (r * 3.4, .0035),
                                          (r * 2.6, .0035)], clip_mat, 16, smooth=False)


def rounded_strut(c, name: str, a, b, width: float, depth: float, mat_key: str = "frame", up=(0.0, 0.0, 1.0),
                  rivets: int = 0):
    """Pressed frame member with a soft rounded-rectangle section (replaces bevelled box strips)."""
    av, bv = Vector(a), Vector(b)
    path = [av.lerp(bv, k / 8) for k in range(9)]
    obj = sweep_closed(c, name, path, lambda _i, _s: superellipse(width * .5, depth * .5, 24, .42, -depth * .5),
                       lambda _p: up, mat_key)
    if rivets:
        t = (bv - av).normalized()
        nrm = Vector(up) - t * Vector(up).dot(t)
        nrm.normalize()
        inset = (bv - av).length * .08
        domed_rivet_row(c, f"{name} rivet", av + t * inset + nrm * depth * .5, bv - t * inset + nrm * depth * .5,
                        nrm, rivets, .0019)
    return obj


def domed_rivet_row(c, name: str, a, b, normal, count: int, radius: float = .0021, mat_key: str = "zinc"):
    """Evenly spaced domed rivets from a to b (inclusive) on a surface with the given normal."""
    av, bv = Vector(a), Vector(b)
    for k in range(count):
        c.rivet(name, tuple(av.lerp(bv, k / max(1, count - 1))), normal, radius, mat_key)


def hex_bolt(c, name: str, p, normal, r: float = .0036, mat_key: str = "alloy"):
    """Hex bolt head with washer and a short chamfered crown."""
    n = Vector(normal).normalized()
    base = Vector(p)
    lathe(c, f"{name} washer", base, n, [(r * .4, 0.0), (r * 1.45, 0.0), (r * 1.45, .0009), (r * .4, .0009)],
          "steel", 16, smooth=False)
    lathe(c, name, base + n * .0009, n, [(r * .3, 0.0), (r, 0.0), (r, r * .62), (r * .82, r * .8), (r * .3, r * .8)],
          mat_key, 6, smooth=False)


# ---------------------------------------------------------------------------
# Tub, Floor, Forward Cowl Bridge, Aft Turtledeck (Zero Exterior Clipping)
# ---------------------------------------------------------------------------


def build_tub(c: Bf109ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    # Span y in [-0.658, +0.692] so cockpit overlaps FuselageRear (-0.660) and FuselageFront (+0.690) cleanly
    ys = [-0.658 + i * (0.692 - (-0.658)) / 36 for i in range(37)]
    z_levels = [-0.36, -0.24, -0.12, -0.02, 0.08, 0.18, 0.28, 0.36, 0.422, 0.436]

    def tub_half_ring(y: float) -> list[tuple[float, float, float]]:
        pts = []
        inset = 0.0085 if y < -0.58 else 0.0060
        for z in z_levels:
            ox = fuselage_outer_x(y, max(-0.35, min(0.42, z)), fuse_bvh)
            x = max(0.05, ox - inset)
            pts.append((x, y, z))
        pts.insert(0, (0.0, y, -0.372))
        return pts

    rings = []
    for y in ys:
        sb = tub_half_ring(y)
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        rings.append(port + sb)

    # Outer/inner continuous fuselage tub skin (inset 6-8.5 mm inside exterior skin -> 0 clipping!)
    c.skin("Continuous inner fuselage shell", rings, "paint", thickness=0.004, smooth=True)

    # Forward & aft full structural bulkheads sealing the cockpit bay completely
    fwd_ring = rings[-1]
    c.plate("Forward footwell firewall", [(p[0], p[2]) for p in fwd_ring], 0.674, .016, "frame", .002)
    aft_ring = rings[0]
    c.plate("Tub closure aft", [(p[0] * 0.985, max(-0.365, p[2])) for p in aft_ring], -0.656, .012, "paint", .002)

    # Cockpit floor pan at Z = +0.014 (above wing root, inside tub) + anti-slip tread plates
    floor_rings = []
    for y in ys:
        w = max(0.18, fuselage_outer_x(y, 0.02, fuse_bvh) - 0.015)
        floor_rings.append([(-w, y, 0.010), (0.0, y, 0.008), (w, y, 0.010)])
    c.skin("Cockpit floor pan", floor_rings, "paint", thickness=0.006, smooth=False)
    for side in (-1, 1):
        c.box("Anti-slip footplate", (side * .135, .36, .016), (.115, .44, .006), "frame", .0015)
        for i in range(9):
            c.box("Tread serration", (side * .135, .20 + i * .042, .020), (.102, .008, .003), "rubber", .0008)

    # Central MG 151/20 motor-cannon breech housing between pilot knees + heelboard tunnel
    c.box("Rudder heelboard", (0, .344, .022), (.36, .44, .024), "frame", .008)
    c.box("MG 151 breech tunnel", (0.0, .545, .095), (.125, .240, .145), "frame", .016)
    c.box("MG 151 breech top rib", (0.0, .545, .172), (.072, .220, .016), "steel", .004)
    c.placard_front("Cannon", 0.0, .423, .112, .078, .026)

    # Forward cowl deck bridging y = 0.642 (windscreen foot) to y = 0.692 (FuselageFront cut)
    # Inset cleanly inside FuselageFront & Canopy so zero exterior clipping occurs.
    cowl_x_samples = [-0.336 + i * 0.672 / 24 for i in range(25)]
    cowl_fwd = []
    cowl_rear = []
    for cx in cowl_x_samples:
        hit, _, _, _ = fuse_bvh.ray_cast(Vector((cx, 0.691, 1.2)), Vector((0.0, 0.0, -1.0)), 1.4)
        zf = (hit.z - 0.006) if hit else (0.638 - 0.55 * cx * cx)
        cowl_fwd.append((cx * 0.98, 0.692, zf))
        t_side = min(1.0, max(0.0, (abs(cx) - 0.145) / (0.336 - 0.145)))
        zr = 0.638 * (1.0 - t_side) + 0.434 * t_side
        cowl_rear.append((cx, 0.600, zr))
    c.skin("Forward cowl deck bridge", [cowl_rear, cowl_fwd], "paint", thickness=0.006, smooth=True)

    # Aft turtledeck closure bridging rear Erla bow (y=-0.590) to FuselageRear cut (y=-0.662)
    hood_bvh = ext["hood_bvh"]
    rear_bow_pts = sample_hood_ring(-0.590, hood_bvh, count=33)
    deck_end_pts = []
    for px, _, pz in rear_bow_pts:
        loc = snap_to_bvh((px * 0.98, -0.662, min(pz, 0.850)), fuse_bvh)
        deck_end_pts.append((loc.x * 0.985, -0.662, loc.z - 0.003))
    c.skin("Aft turtledeck bridge", [deck_end_pts, rear_bow_pts], "paint", thickness=0.006, smooth=True)

    # Internal formed transverse wall stiffeners (Spanten) + longitudinal stringers (strictly inside tub!)
    for side in (-1, 1):
        for y in (-.52, -.38, -.23, -.07, .10, .27, .43):
            rib_pts = []
            for z in (0.04, 0.12, 0.21, 0.30, 0.38, 0.432):
                ox = fuselage_outer_x(y, min(0.42, z), fuse_bvh)
                rib_pts.append((side * max(0.08, ox - 0.013), y, z))
            c.tube("Formed wall stiffener", rib_pts, .0075, "frame", 3)
            for px, _, pz in rib_pts[1::2]:
                c.rivet("Wall frame rivet", (px - side * .006, y, pz), (-side, 0, 0), .0024, "zinc")

        for z in (.382, .295, .178):
            edge = []
            for y in ys[2:-2:2]:
                ox = fuselage_outer_x(y, z, fuse_bvh)
                edge.append((side * max(0.08, ox - 0.017), y, z))
            c.tube("Wall longeron edge", edge, .0055, "frame", 3)
            for i, (px, py, pz) in enumerate(edge[::2]):
                c.rivet("Longeron rivet", (px - side * .005, py, pz + .005), (-side, 0, 0), .0022, "zinc")

        # Angled inner cockpit sill coaming capping tub wall up to Erla sill rail
        sill_in = []
        sill_out = []
        for y in ys[2:-2:2]:
            ox_wall = fuselage_outer_x(y, 0.42, fuse_bvh)
            sill_in.append((side * (ox_wall - 0.022), y, 0.428))
            sill_out.append((side * (ox_wall - 0.005), y, 0.438))
        c.skin("Cockpit sill coaming", [sill_in, sill_out] if side > 0 else [sill_out, sill_in],
               "frame", thickness=0.006, smooth=False)

        # Rudder pedals + ribbed footplates + steel stirrups + woven canvas toe straps
        px = side * .139
        c.strip("Pedal pushrod", (px, .243, .087), (px, .504, .258), .024, .019, "steel")
        c.plate("Scalloped pedal", [
            (px - .046, .139), (px + .046, .139), (px + .052, .164),
            (px + .036, .272), (px - .036, .272), (px - .052, .164),
        ], .458, .016, "alloy", .005)
        for i in range(7):
            c.box("Pedal grip ridge", (px, .449, .162 + i * .014), (.068, .011, .005), "frame", .0015)
        c.tube("Pedal stirrup", [
            (px - .042, .465, .235), (px - .035, .418, .223),
            (px + .035, .418, .223), (px + .042, .465, .235),
        ], .0055, "steel", 3)
        # Woven canvas toe strap across upper pedal face
        c.tube("Pedal toe strap", [
            (px - .044, .456, .212), (px - .025, .432, .220),
            (px + .025, .432, .220), (px + .044, .456, .212),
        ], .0065, "webbing", 3)

    # Bucket seat pan, pressed side lips, ribbed backrest, cushion & 4-point Luftwaffe harness
    c.box("Seat bucket", (0, -.242, .134), (.396, .348, .082), "frame", .024)
    c.box("Seat cushion pad", (0, -.235, .182), (.315, .275, .034), "leather", .015)
    c.box("Seat back", (0, -.384, .272), (.370, .044, .316), "paint", .018, (.19, 0, 0))
    for x in (-.168, .168):
        c.box("Pressed seat lip", (x, -.242, .198), (.052, .315, .108), "frame", .018)
    for x_rib in (-.10, 0.0, .10):
        c.box("Seat back pressing", (x_rib, -.360, .275), (.022, .014, .230), "frame", .005, (.19, 0, 0))
    for side in (-1, 1):
        belt = [
            (side * (.107 + .027 * math.sin(math.pi * i / 24)),
             -.346 + .259 * i / 24,
             .458 - .274 * i / 24 - .040 * math.sin(math.pi * i / 24))
            for i in range(25)
        ]
        c.skin("Harness webbing", [[(x - .020, y, z), (x, y + .004, z + .005), (x + .020, y, z)]
                                   for x, y, z in belt], "webbing", .003)
        for x, y, z in belt[::2]:
            for off in (-.015, .015):
                c.rod("Harness stitch", (x + off, y, z + .005), (x + off, y + .008, z - .004),
                      .0007, "leather", 6)
        bx, by, bz = belt[-7]
        c.box("Harness adjuster", (bx, by + .012, bz), (.048, .022, .009), "steel", .002)
    # Central quick-release belt buckle on lap pan
    c.disk("Harness release buckle", (0.0, -.12, .206), .024, .012, "alloy", 20, (0, 0, 1))

    # Articulated KG 13B control column + 17-ring sculpted pleated bellows boot + trigger & cable
    c.box("Column gimbal", (0, .153, .024), (.148, .128, .056), "frame", .010)
    c.disk("Column boot collar", (0, .155, .050), .054, .012, "frame", 24, (0, 0, 1))
    # 17-ring sculpted pleated rubber bellows gaiter (tapered onto control column shaft)
    n_rad, n_rings = 32, 17
    boot_rings = []
    for i in range(n_rings):
        t = i / (n_rings - 1)
        z = 0.048 + 0.078 * t
        cy_ring = 0.155 - 0.006 * t
        base_r = 0.050 * (1.0 - t) ** 0.72 + 0.016 * (1.0 - (1.0 - t) ** 0.72)
        pleat = 0.0068 * math.sin(t * math.pi * 7.0) * math.sin(t * math.pi)
        rr = max(0.0155, base_r + pleat)
        boot_rings.append([(rr * math.cos(math.tau * j / n_rad), cy_ring + rr * math.sin(math.tau * j / n_rad), z)
                           for j in range(n_rad)])
    c.skin("Column pleated boot", [r + [r[0]] for r in boot_rings], "rubber", thickness=0.003, smooth=True)

    c.tube("Control column", [(0, .164, .062), (0, .145, .143), (-.011, .126, .246),
                              (-.014, .120, .304)], .0165, "steel", 4)
    c.box("KG 13 grip casting", (-.014, .112, .352), (.054, .056, .116), "black", .020, (.19, 0, -.12))
    c.box("Grip palm heel", (-.023, .098, .304), (.068, .042, .026), "black", .009)
    c.box("Grip switch housing", (-.011, .115, .405), (.060, .050, .032), "frame", .010)
    c.knob_sculpted("Grip button cap", -.026, .088, .394, .010, .009, .010, "red")
    # Hinged front cannon trigger + safety guard
    c.strip("KG 13 cannon trigger", (-.014, .146, .372), (-.014, .152, .338), .008, .012, "alloy")
    c.rod("Grip guard", (.017, .095, .349), (.017, .094, .395), .005, "steel")
    c.tube("Stick trigger cable", [
        (-.018, .128, .302), (-.024, .142, .220), (-.020, .156, .135), (-.012, .162, .065),
    ], .0038, "rubber", 3)


# ---------------------------------------------------------------------------
# Erla Haube Canopy Framing & Fit (Zero Exterior Clipping, Exact BVH Match)
# ---------------------------------------------------------------------------


def build_canopy(c: Bf109ShowcaseCockpit, ext: dict) -> None:
    hood_bvh = ext["hood_bvh"]
    canopy_bvh = ext["canopy_bvh"]
    fuse_bvh = ext["fuselage_bvh"]

    front_y = 0.330
    rear_y = -0.590
    fore_bow = sample_hood_ring(front_y, hood_bvh, count=65)
    rear_bow = sample_hood_ring(rear_y, hood_bvh, count=65)

    # Exact Erla glazing loft from CanopyHoodGlass
    mid_ys = [rear_y + i * (front_y - rear_y) / 8.0 for i in range(9)]
    hood_rings = [sample_hood_ring(yy, hood_bvh, count=65) for yy in mid_ys]
    glazing = [c.skin("Erla glazing", hood_rings, "glass", smooth=True)]

    # Structural U-channel swept frame profile (Bf109Rlm66Frame + inner Bf109Rlm66FrameFlange)
    bow_prof = [
        (-0.0110, 0.0000), (0.0110, 0.0000),
        (0.0125, 0.0030), (0.0115, 0.0110),
        (0.0080, 0.0135), (0.0070, 0.0195),
        (0.0040, 0.0220), (-0.0040, 0.0220),
        (-0.0070, 0.0195), (-0.0080, 0.0135),
        (-0.0115, 0.0110), (-0.0125, 0.0030),
    ]
    rear_bow_prof = [(u * 0.72, v * 0.76) for u, v in bow_prof]
    seal_prof = [(-0.0022, 0.0000), (0.0022, 0.0000), (0.0022, 0.0032), (-0.0022, 0.0032)]

    shadows = []
    for bow, prof, screw_indices, bow_y in (
        (fore_bow, bow_prof, (5, 13, 21, 32, 43, 51, 59), front_y),
        (rear_bow, rear_bow_prof, (12, 32, 52), rear_y),
    ):
        center = Vector((0.0, bow_y, 0.45))
        c.swept_section(
            "Straight Erla bow", bow, prof,
            lambda p, ctr=center: (ctr - p).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7, 8),
        )
        shadows.append(c.tube("Bow shadow", bow, .005, "frame", 3))
        seal_pts = [Vector(p) + (center - Vector(p)).normalized() * 0.005 + Vector((0, 0.004, 0)) for p in bow]
        c.swept_section("Bow seal", seal_pts, seal_prof,
                        lambda p, ctr=center: (ctr - p).normalized(), "rubber", split_deg=35.0)
        for idx in screw_indices:
            p = Vector(bow[idx])
            in_n = (center - p).normalized()
            c.screw(tuple(p + in_n * .022), .0030, tuple(in_n))

    # Sill rails & inner canopy track channel
    sill_prof = [
        (-0.012, 0.000), (0.012, 0.000),
        (0.013, 0.004), (0.012, 0.016),
        (0.008, 0.019), (-0.008, 0.019),
        (-0.012, 0.016), (-0.013, 0.004),
    ]
    for i in (0, 64):
        side = 1 if i == 0 else -1
        pts = [r[i] for r in hood_rings]
        c.swept_section("Erla sill rail", pts, sill_prof,
                        lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.50)).normalized(),
                        "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6))

    # Exact armoured front windscreen corners from Canopy in bf109-g6_lod0.glb
    # Bottom: (+-0.1480, 0.6460, 0.6440), Top: (+-0.1177, 0.3300, 0.9028)
    c_bl = snap_to_bvh((-0.1480, 0.6460, 0.6440), canopy_bvh)
    c_br = Vector((abs(c_bl.x), c_bl.y, c_bl.z))
    c_bl = Vector((-abs(c_bl.x), c_bl.y, c_bl.z))
    c_tl = snap_to_bvh((-0.1177, 0.3300, 0.9028), canopy_bvh)
    c_tr = Vector((abs(c_tl.x), c_tl.y, c_tl.z))
    c_tl = Vector((-abs(c_tl.x), c_tl.y, c_tl.z))
    corners = [tuple(c_bl), tuple(c_br), tuple(c_tr), tuple(c_tl)]
    c.pane("ArmourPane", corners)

    # Thick 20 mm laminated bulletproof glass bevel inside armoured windscreen (tucked cleanly inside frame)
    pane_n = (c_br - c_bl).cross(c_tl - c_bl).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n
    ws_mid = (c_bl + c_br + c_tr + c_tl) * 0.25
    outer_glass = [Vector(v) + (ws_mid - Vector(v)).normalized() * 0.012 + pane_n * 0.004 for v in corners]
    inner_glass = [p + pane_n * 0.018 + (ws_mid - p).normalized() * 0.004 for p in outer_glass]
    c.mesh("Armour polished edges", [*outer_glass, *inner_glass],
           [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)], "armour_edge", smooth=False)

    # Heavy angular steel/RLM 66 windscreen armour framing with internal hex bolts + defrost tubes
    ws_prof = [
        (-0.0135, 0.0000), (0.0135, 0.0000),
        (0.0155, 0.0040), (0.0145, 0.0150),
        (0.0105, 0.0185), (0.0095, 0.0250),
        (0.0065, 0.0280), (-0.0065, 0.0280),
        (-0.0095, 0.0250), (-0.0105, 0.0185),
        (-0.0145, 0.0150), (-0.0155, 0.0040),
    ]
    ws_center = Vector((0.0, 0.50, 0.76))
    for i in range(4):
        a = Vector(corners[i])
        b = Vector(corners[(i + 1) % 4])
        n_seg = 6
        pts_edge = [a.lerp(b, k / n_seg) for k in range(n_seg + 1)]
        c.swept_section(
            "Windscreen armour channel", pts_edge, ws_prof,
            lambda _p: pane_n, "frame", split_deg=24.0,
            flange_mat="flange", flange_edges=(8, 9, 10),
        )
        for t in (.16, .38, .62, .84):
            bp = a.lerp(b, t) + pane_n * 0.028
            c.disk("Windscreen hex bolt", bp, .0038, .0045, "alloy", 6, tuple(pane_n))

    # Corner splice gussets + twin windscreen defrost hot-air tubes (Entfrosterdüsen)
    for side in (-1, 1):
        ct = c_tr if side > 0 else c_tl
        cb = c_br if side > 0 else c_bl
        # Triangular corner gusset filling the top/side channel corner on the cabin side of the
        # armour frame, wholly ahead of the y=0.330 hood seam (the old square plate overhung it).
        down_pane = (cb - ct).normalized()
        inboard = Vector((-side, 0.0, 0.0))
        g_base = ct + pane_n * 0.017 + down_pane * 0.026 + inboard * 0.016
        g_pts = [g_base, g_base + down_pane * 0.040, g_base + inboard * 0.040]
        g_back = [p - pane_n * 0.005 for p in g_pts]
        tri_faces = [(0, 1, 2), (5, 4, 3), (0, 3, 4, 1), (1, 4, 5, 2), (2, 5, 3, 0)]
        c.mesh("Windscreen corner gusset", [*g_pts, *g_back], tri_faces, "frame", smooth=False)
        for gp in (g_base + down_pane * .011 + inboard * .011, g_base + down_pane * .026 + inboard * .006,
                   g_base + down_pane * .006 + inboard * .026):
            hex_bolt(c, "Gusset hex bolt", tuple(gp), tuple(pane_n), .0026)

        # Windscreen defrost hot-air tubes along lower inner side of armoured glass
        c.tube("Windscreen defrost tube", [
            (side * .128, .615, .646),
            (side * .124, .585, .678),
            (side * .118, .515, .740),
        ], .0055, "copper", 3)
        c.disk("Defrost nozzle collar", (side * .124, .585, .678), .0075, .008, "alloy", 12, (0, 1, 1))

        # Exact quarter glazing matching Canopy in bf109-g6_lod0.glb
        # Vertices: c_b (foot), sill_fwd (+-0.362, 0.646, 0.440), sill (fore_bow end), outer, c_t (shoulder)
        sill_fwd = snap_to_bvh((side * 0.362, 0.646, 0.440), canopy_bvh)
        sill_aft = Vector(fore_bow[0] if side > 0 else fore_bow[-1])
        outer_aft = Vector(fore_bow[2] if side > 0 else fore_bow[-3])
        q_verts = [tuple(cb), tuple(sill_fwd), tuple(sill_aft), tuple(outer_aft), tuple(ct)]
        q_faces = [(0, 1, 2, 3), (0, 3, 4)] if side > 0 else [(0, 3, 2, 1), (0, 4, 3)]
        glazing.append(c.mesh("Flat windscreen quarter", q_verts, q_faces, "glass"))

        # Swept flat-section quarter-light framing along foot, sill, and aft post
        q_prof = [(-0.010, 0.000), (0.010, 0.000), (0.011, 0.012), (0.007, 0.015), (-0.007, 0.015), (-0.011, 0.012)]
        in_dir = Vector((-side * 0.85, -0.15, -0.50)).normalized()
        c.swept_section("Windscreen quarter base", [tuple(cb), tuple(sill_fwd)], q_prof,
                        lambda _p, d=in_dir: d, "frame", split_deg=28.0)
        c.swept_section("Windscreen quarter base", [tuple(sill_fwd), tuple(sill_aft)], q_prof,
                        lambda _p, d=in_dir: d, "frame", split_deg=28.0)
        # Cowl-to-quarter inner sill fairing closing gap onto fuselage tub
        fairing_top = [cb, sill_fwd, sill_aft]
        fairing_in = [
            Vector((cb.x * 0.94, cb.y - 0.012, cb.z - 0.018)),
            Vector((sill_fwd.x * 0.92, sill_fwd.y - 0.005, 0.432)),
            Vector((sill_aft.x * 0.92, sill_aft.y, 0.432)),
        ]
        c.skin("Windscreen sill fairing",
               [[tuple(p) for p in fairing_top], [tuple(p) for p in fairing_in]],
               "frame", thickness=0.005, smooth=False)

    # Overhead tubular grab handle (Haltegriff) at upper starboard/port windscreen arch
    c.tube("Overhead grab handle", [
        (.052, .356, .878), (.082, .354, .856), (.115, .352, .852), (.132, .354, .872),
    ], .0065, "steel", 4)
    for hx, hz in ((.052, .878), (.132, .872)):
        c.disk("Grab handle flange", (hx, .356, hz), .010, .006, "frame", 12, (0, 1, 0))

    c.live.append(join_cockpit_meshes("HoodPane", glazing, c.group))
    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))

    # Galland-Panzer rear armoured glass + heavy bevelled frame + head-plate + leather headrest
    back = [(-.125, -.486, .637), (.125, -.486, .637),
            (.098, -.523, .817), (-.098, -.523, .817)]
    c.pane("RearArmourPane", back)
    rear_n = Vector((0.0, 0.98, 0.20)).normalized()
    rear_prof = [(-0.012, -0.002), (0.012, -0.002), (0.013, 0.012), (0.008, 0.020),
                 (-0.008, 0.020), (-0.013, 0.012)]
    for i in range(4):
        c.swept_section("Rear armour carrier", [back[i], back[(i + 1) % 4]], rear_prof,
                        lambda _p: rear_n, "frame", split_deg=26.0)
    for bx, bz in ((-.108, .654), (.108, .654), (.085, .802), (-.085, .802)):
        c.disk("Galland bolt", (bx, -.482 - (bz - .637) * .20, bz), .004, .005, "alloy", 6, (0, 1, 0))
    c.box("Rear armour centre mount", (0, -.4955, .727), (.222, .018, .018), "frame", .002)
    c.plate("Rear head-plate", [(-.183, .378), (.183, .378), (.163, .645), (-.163, .645)],
            -.52, .028, "frame", .008)
    c.knob_sculpted("Headrest", 0.0, -.484, .614, .074, .0245, .036, "leather")
    c.tube("Headrest welt", [(.073 * math.cos(math.tau * k / 48), -.484, .614 + .035 * math.sin(math.tau * k / 48))
                             for k in range(49)], .0016, "black", 1)
    for xq in (-.030, .030):
        c.tube("Headrest stitch", [(xq, -.4660, .590), (xq, -.4610, .603), (xq, -.4598, .614),
                                   (xq, -.4610, .625), (xq, -.4660, .638)], .0009, "black", 1)

    # Starboard canopy hinge bearings + port hinged side latch & red emergency jettison handle
    for y in (-.43, -.17, .095):
        hx = fuselage_outer_x(y, 0.435, fuse_bvh) - 0.006
        c.rod("Starboard hinge bearing", (hx - .010, y - .026, .445), (hx - .010, y + .026, .445),
              .011, "frame", 24)
        c.rod("Hinge pin", (hx - .010, y - .033, .445), (hx - .010, y + .033, .445), .0045, "steel", 12)

    lx = -(fuselage_outer_x(0.01, 0.435, fuse_bvh) - 0.018)
    c.box("Hood latch bracket", (lx, .01, .442), (.024, .115, .022), "frame", .003)
    c.strip("Hood latch", (lx - .005, -.035, .448), (lx + .018, .058, .476), .016, .018, "red")
    c.knob_sculpted("Hood latch ball", lx + .020, .062, .478, .011, .011, .011, "red")
    c.placard_side("Latch", lx + .014, .010, .412, .086, .022, normal_x=1.0)


# ---------------------------------------------------------------------------
# Instrument Panel, SZKK 3, Switch Breaker Strip & Offset Revi 16B
# ---------------------------------------------------------------------------


def build_panel(c: Bf109ShowcaseCockpit, ext: dict) -> None:
    # Main panel arch fitted cleanly inside forward fuselage & Canopy (zero exterior clipping)
    arch = [
        (-.306, .195), (.306, .195), (.314, .418), (.254, .492), (.182, .564),
        (.100, .610), (.022, .620), (-.092, .610), (-.182, .562), (-.254, .490), (-.314, .418),
    ]
    c.plate("Main instrument panel", arch, .592, .022, "panel", .003)
    # Padded black leather glare coaming + rolled brow (inset inside Canopy envelope)
    c.tube("Rolled panel brow", [(x * .97, .576, z) for x, z in arch[2:] + arch[:1]], .010, "leather", 4)
    glare_rear = [(x * .98, .586, z + .004) for x, z in arch[2:11]]
    glare_front = [(x * .94, .636, min(z + .014, .634)) for x, z in arch[2:11]]
    c.skin("Glare shield hood", [glare_rear, glare_front], "panel", thickness=.005, smooth=True)

    # Shock-mounted blind-flying six-pack sub-panel (Geräteträger)
    ft = [
        (-.185, .300), (.053, .300), (.067, .383), (.068, .548),
        (.032, .564), (-.183, .554), (-.195, .528),
    ]
    c.plate("FT shadow lip", [(x * .98, z) for x, z in ft], .578, .012, "rubber", .002)
    c.plate("FT instruments carrier", ft, .566, .024, "blind", .0025)
    for x, z in ((-.170, .313), (-.177, .539), (.048, .542), (.042, .312)):
        c.disk("Resilient mount", (x, .558, z), .010, .014, "rubber", 16)
        c.screw((x, .548, z), .0042)

    instruments = (
        ("Direction", -.133, .489, .042, "card"), ("Horizon", -.013, .490, .047, "horizon"),
        ("Altitude", -.130, .369, .041, None), ("Airspeed", -.015, .363, .042, "needle"),
        ("Boost", .130, .487, .040, "needle"), ("Turn", .215, .463, .027, "needle"),
        ("Rpm", .114, .367, .041, "needle"), ("Climb", .208, .367, .029, "needle"),
        ("Coolant", .198, .286, .026, "needle"), ("OilTemp", .134, .266, .025, "needle"),
        ("Fuel", .200, .219, .027, "needle"), ("OilPressure", .148, .183, .023, None),
        ("FuelPressure", .094, .213, .022, None), ("Clock", -.228, .406, .027, None),
        ("Oxygen", .156, .122, .024, None),
        ("Homing", .252, .312, .020, None),
    )
    for i, (name, x, z, radius, action) in enumerate(instruments):
        y = .556 if i < 4 else .583
        # Matte black flanges on the blind-flying group; engine dials carry their colour code
        # on the bezel face instead (LUFTWAFFE_BEZEL_CODE).
        mat_key = "black" if i < 4 else "frame"
        c.box("Instrument square flange", (x, y + .003, z), (radius * 2.12, .011, radius * 2.12),
              mat_key, min(.008, radius * .19))
        c.instrument(name, x, y, z, radius, action)

    c.face("Altimeter inner kilometre scale", (-.130, .550, .354), .013, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-.130, .546, .354), .012, .0008)
    c.needle("NeedleAltitude", (-.130, .543, .369), .037)
    c.disk("Altimeter pivot pin", (-.130, .541, .369), .0038, .002, "black", 14)

    c.live.append(c.face("CompassCard", (-.234, .553, .514), .025, "Compass"))
    c.disk("Direct compass shell", (-.234, .572, .514), .031, .028, "frame")
    c.box("Compass witness line", (-.234, .549, .535), (.002, .003, .010), "ink", .0004)
    c.live.append(c.disk("SlipBall", (.215, .568, .448), .0043, .007, "ink", 20))

    # SZKK 3 Weapon Control & Round Counter Box with glazed 200 / 300 / 300 drums
    c.box("SZKK box", (-.095, .571, .578), (.150, .048, .064), "frame", .006)
    c.placard_front("Szkk", -.095, .543, .597, .132, .020)
    for idx, (cx, ckey) in enumerate(((-.144, "Counter200"), (-.095, "Counter300"), (-.046, "Counter300"))):
        c.box("Ammunition counter bezel", (cx, .546, .571), (.038, .009, .022), "black", .0025)
        c.badge(f"Ammunition counter drum {idx}", [
            (cx - .015, .5405, .563), (cx + .015, .5405, .563),
            (cx + .015, .5405, .579), (cx - .015, .5405, .579),
        ], key=ckey)
        c.covers.append(c.mesh("Ammunition counter glass", [
            (cx - .016, .539, .562), (cx + .016, .539, .562),
            (cx + .016, .539, .580), (cx - .016, .539, .580),
        ], [(0, 1, 2, 3)], "glass"))
    for sx in (-.164, -.026):
        c.screw((sx, .545, .580), .0028)

    # Undercarriage indicator housing (GearDownLeft, GearUp, GearDownRight)
    c.box("Undercarriage indicator housing", (-.245, .557, .356), (.092, .030, .048), "frame", .003)
    c.placard_front("Gear", -.245, .538, .369, .080, .019)
    for x, name, mat_key in (
        (-.269, "GearDownLeft", "blue"),
        (-.240, "GearUp", "red"),
        (-.211, "GearDownRight", "blue"),
    ):
        lens = c.disk(name, (x, .534, .344), .0072, .006, mat_key, 20)
        c.live.append(lens)
        c.disk("Gear lamp rim", (x, .537, .344), .0098, .004, "steel", 20)

    # Lower panel Magneto selector (Zündschalter) + Switch/Circuit-Breaker strip (Kippschalter)
    c.box("Panel junction and magneto selector", (-.196, .576, .200), (.100, .062, .070), "black", .007)
    c.placard_front("Magneto", -.196, .543, .222, .068, .020)
    c.disk("Magneto rotary knob", (-.196, .536, .189), .016, .022, "red", 24)
    c.box("Ignition grip", (-.196, .522, .189), (.033, .011, .008), "black", .002)

    # Primer pump T-handle (Einspritzpumpe, port) and red fuel shut-off pull (Brandhahn, starboard)
    pull_handle(c, "Primer pump", (-.262, .5915, .284), (0, -1, 0), "black", length=.026, grip_w=.030)
    pull_handle(c, "Fuel shut-off pull", (.262, .5915, .300), (0, -1, 0), "red", length=.022, grip_w=.028)

    # Lower central switch & circuit-breaker strip + instrument dimmer rheostat
    c.box("Lower switch strip", (.005, .580, .232), (.185, .024, .054), "frame", .004)
    c.box("Lower switch face", (.005, .567, .232), (.172, .006, .042), "black", .002)
    for k in range(5):
        sx = -.058 + k * .028
        c.disk("Toggle switch base", (sx, .562, .232), .0065, .005, "steel", 14)
        c.rod("Toggle switch lever", (sx, .560, .232), (sx, .548, .240 if k % 2 == 0 else .224),
              .0022, "alloy", 10)
        c.tube("Toggle guard", [
            (sx - .007, .563, .220), (sx - .007, .546, .220),
            (sx + .007, .546, .244), (sx + .007, .563, .244),
        ], .0014, "steel", 2)
    c.disk("Panel dimmer knob", (.072, .558, .232), .011, .010, "black", 18)
    c.placard_front("Dimmer", .072, .563, .212, .042, .013)

    # Offset Articulated Revi 16B Reflector Gunsight
    # Anchored to starboard coaming dovetail bracket via articulated offset swing arm;
    # optical housing, ReflectorPane & folded sun filter sit 100% inside ArmourPane envelope.
    c.box("Revi coaming base", (.034, .552, .622), (.115, .092, .020), "frame", .005)
    for bx in (-.014, .082):
        c.disk("Revi base bolt", (bx, .508, .624), .005, .006, "alloy", 6)
    # Articulated offset cast swing arm from starboard bracket to optical body
    c.tube("Revi offset swing arm", smooth_path([
        (.064, .538, .628), (.068, .508, .652), (.042, .480, .664), (.012, .458, .664),
    ], 5), .0072, "frame", 4)
    c.disk("Revi pivot hinge", (.064, .512, .646), .0095, .020, "steel", 24, (1, 0, 0))
    knurled_handwheel(c, "Revi clamp thumbwheel", (.077, .512, .646), (1, 0, 0), .0075, .0022, "black",
                      teeth=18, spokes=0, hub_r=.0065, hub_len=.004)

    # Main Revi 16B optical body casting + cooling ribs + rheostat + crash pad
    revi = c.box("Revi 16 B casting", (0.0, .452, .662), (.074, .094, .070), "black", .016,
                 (math.radians(-18), 0, 0))
    revi.modifiers["Machined edges"].segments = 4
    for rz in (.644, .656, .668):
        c.box("Revi cooling rib", (0.0, .452, rz), (.082, .072, .004), "frame", .001,
              (math.radians(-18), 0, 0))
    c.placard_front("Sight", 0.0, .401, .651, .054, .022, tilt_deg=-18.0)
    # Stitched leather forehead crash pad wrapped over the sight's aft face
    padded_roll(c, "Revi crash pad", [(-.045, .414, .680), (0.0, .411, .684), (.045, .414, .680)],
                .013, .0095, lambda _p: (0.0, -1.0, .25), "leather", stitch_pitch=.0085)
    # Port brightness knob & starboard range selector
    c.disk("Revi brightness knob", (-.043, .448, .660), .010, .010, "brass", 16, (1, 0, 0))
    c.disk("Revi range knob", (.043, .448, .660), .010, .010, "steel", 16, (1, 0, 0))
    # Coiled braided power cable to starboard coaming socket
    coil_pts = [
        (.042 + .018 * math.cos(k * math.tau / 16), .480 + k * .0025, .644 - k * .002 + .010 * math.sin(k * math.tau / 16))
        for k in range(18)
    ]
    c.tube("Revi power coil", coil_pts, .0028, "rubber", 3)

    # Collimator rim + coated optic lens
    c.disk("Collimator rim", (0.0, .452, .696), .031, .012, "steel", 32, (0, 0, 1))
    c.disk("Collimator lens", (0.0, .452, .703), .025, .006, "blue", 32, (0, 0, 1))

    # Combiner glass (ReflectorPane centred at x=0, y=0.461, z=0.733 -> within 15 mm of eye z=0.72!)
    reflector = [(-.064, .437, .702), (.064, .437, .702),
                 (.064, .485, .762), (-.064, .485, .762)]
    c.pane("ReflectorPane", reflector)
    rn = (Vector(reflector[1]) - Vector(reflector[0])).cross(Vector(reflector[3]) - Vector(reflector[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.004) for p in reflector]
    c.mesh("Reflector glass edge", [*reflector, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
    for side in (-1, 1):
        px = side * .066
        c.strip("Revi glass clamp", (px, .435, .698), (px, .487, .764), .008, .011, "frame")
        c.disk("Revi clamp screw", (px + side * .005, .460, .730), .0055, .006, "steel", 12, (1, 0, 0))

    # Fold-down dark tinted sun filter (Sonnenschutzglas) folded aft-up strictly inside windscreen glass
    sf_hinge = Vector((0.0, .485, .762))
    sf_pts = [
        (-.054, .483, .7635), (.054, .483, .7635),
        (.054, .449, .7690), (-.054, .449, .7690),
    ]
    c.mesh("Revi sun filter glass", sf_pts, [(0, 1, 2, 3)], "sun_filter", smooth=False)
    for a, b in ((sf_pts[0], sf_pts[3]), (sf_pts[1], sf_pts[2]), (sf_pts[2], sf_pts[3])):
        c.strip("Revi sun filter frame", a, b, .0024, .0024, "frame")
    c.rod("Revi sun filter hinge", (-.060, sf_hinge.y, sf_hinge.z), (.060, sf_hinge.y, sf_hinge.z),
          .0019, "steel", 12)
    for kx in (-.050, 0.0, .050):
        c.rod("Revi sun filter knuckle", (kx - .006, sf_hinge.y, sf_hinge.z), (kx + .006, sf_hinge.y, sf_hinge.z),
              .0030, "steel", 12)


# ---------------------------------------------------------------------------
# Port & Starboard Consoles, Controls, Fuel Sight Glass & Radio
# ---------------------------------------------------------------------------


def build_sidewalls(c: Bf109ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]

    # Port twin concentric/staggered handwheels (Trimmrad + Landeklappenrad) beside pilot hip
    # Placed right aft of the throttle quadrant (y = +0.03..+0.06, z = 0.25..0.27) for natural reach & clear sightline.
    for idx, (x_off, r, y, z, label, stripe_mat) in enumerate((
        (.098, .086, .028, .268, "Trim", "red"),
        (.074, .104, .062, .250, "Flap", "alloy"),
    )):
        wx = -(fuselage_outer_x(y, z, fuse_bvh) - x_off)
        points = [(wx, y + r * math.cos(math.tau * i / 64), z + r * math.sin(math.tau * i / 64)) for i in range(65)]
        # Knurled grip rim (one tooth every ~5 mm of circumference) on pressed spokes
        knurled_handwheel(c, f"{label} handwheel", (wx, y, z), (1, 0, 0), r, .0088, "black",
                          teeth=int(math.tau * r / .0052), spokes=0, hub_r=0.0)
        c.tube("Handwheel index stripe", [(wx + .0075, a, b) for _, a, b in points[:16]], .0025, stripe_mat, 2)
        c.rod("Handwheel hub", (wx - .030, y, z), (wx + .016, y, z), .024, "frame", 32)
        c.disk("Handwheel hub cap", (wx + .017, y, z), .017, .004, "steel", 32, (1, 0, 0))
        for i in range(5):
            a = math.tau * i / 5
            c.strip("Pressed handwheel spoke", (wx, y, z),
                    (wx, y + r * .94 * math.cos(a), z + r * .94 * math.sin(a)), .016, .011, "steel")
    # Central chain sprocket + dual roller chain runs descending into floor chain guard
    sx_sp = -(fuselage_outer_x(.045, 0.258, fuse_bvh) - 0.064)
    c.disk("Trim chain sprocket", (sx_sp, .045, .258), .028, .012, "steel", 24, (1, 0, 0))
    for k in range(12):
        ang = k * math.tau / 12
        c.box("Sprocket tooth", (sx_sp, .045 + .029 * math.cos(ang), .258 + .029 * math.sin(ang)),
              (.008, .005, .005), "steel", .001)
    for dy_c in (-.024, .024):
        c.tube("Trim chain run", [(sx_sp, .045 + dy_c, .252), (sx_sp - .008, .045 + dy_c, .052)],
               .0042, "steel", 2)
    c.box("Chain guard box", (sx_sp - .006, .045, .036), (.024, .072, .056), "frame", .004)

    # Trim & Flap German stencil plates clearly above handwheels
    # Trim sits aft of the hood-latch bracket (which hid it at y=0.002), between the
    # y=-0.23/-0.07 wall stiffeners and below the z=0.382 longeron.
    px_tr = -(fuselage_outer_x(-.150, .350, fuse_bvh) - .018)
    c.placard_side("Trim", px_tr, -.150, .350, .090, .023, normal_x=1.0)
    px_fl = -(fuselage_outer_x(.045, .372, fuse_bvh) - .018)
    c.placard_side("Flap", px_fl, .100, .372, .090, .023, normal_x=1.0)

    # Port Throttle Quadrant + manual propeller-pitch rocker switch + Radiator lever
    tx_q = -(fuselage_outer_x(.22, .30, fuse_bvh) - .062)
    c.box("Throttle quadrant casing", (tx_q, .221, .305), (.092, .205, .096), "frame", .016)
    c.box("Throttle slotted gate", (tx_q + .018, .221, .354), (.028, .175, .012), "steel", .003)
    c.placard_side("Power", tx_q + .048, .221, .302, .112, .028, normal_x=1.0)
    for y in (.163, .221, .282):
        c.screw((tx_q + .047, y, .326), .0042, (1, 0, 0))
    c.disk("Throttle friction wheel", (tx_q + .052, .221, .275), .016, .010, "black", 18, (1, 0, 0))

    c.tube("Throttle lever", [(tx_q + .010, .221, .340), (tx_q + .016, .201, .402), (tx_q + .022, .174, .456)],
           .010, "steel", 4)
    c.rod("Throttle grip", (tx_q - .012, .174, .460), (tx_q + .054, .174, .460), .018, "black", 32)
    # Manual propeller-pitch thumb rocker switch (Luftschraubenverstellung) on inboard end of grip
    c.disk("Prop pitch switch collar", (tx_q + .056, .174, .460), .013, .008, "yellow", 20, (1, 0, 0))
    c.box("Prop pitch rocker", (tx_q + .064, .174, .460), (.008, .018, .011), "black", .002)

    # Radiator flap lever (Kühlerklappen) + Emergency release lever (Notausfahren)
    c.strip("Radiator lever", (tx_q + .005, .402, .282), (tx_q + .035, .372, .330), .016, .011, "steel")
    c.knob_sculpted("Radiator lever knob", tx_q + .042, .370, .334, .012, .012, .012, "red")
    c.placard_side("Radiator", tx_q + .042, .395, .262, .084, .022, normal_x=1.0)

    ex_w = -(fuselage_outer_x(.14, .16, fuse_bvh) - .042)
    c.box("Emergency release bracket", (ex_w, .140, .152), (.036, .078, .038), "frame", .004)
    c.rod("Emergency release lever", (ex_w + .014, .140, .152), (ex_w + .034, .168, .204), .0055, "steel", 12)
    c.knob_sculpted("Emergency release knob", ex_w + .038, .172, .210, .012, .012, .012, "red")
    c.placard_side("Emergency", ex_w + .020, .140, .118, .084, .022, normal_x=1.0)

    # Port wiring looms (clipped bundles along the lower sill rib) + aft sheet-metal map pocket
    for i in range(2):
        cable_loom(c, "Port wiring loom", [
            (-.282, .491, .250 + i * .026), (-.288, .308, .184 + i * .026),
            (-.295, .030, .146 + i * .026), (-.282, -.43, .160 + i * .026),
        ], strands=4, r=.0026, mat_key="rubber", up=(1.0, 0.0, 0.0))
    mp_x = -(fuselage_outer_x(-.25, .20, fuse_bvh) - .030)
    c.box("Port map case", (mp_x, -.255, .205), (.042, .145, .122), "paint", .006)
    c.box("Port map case rim", (mp_x + .004, -.255, .268), (.046, .148, .010), "frame", .003)

    # Starboard Electrical Breaker Panel (Bordnetz-Selbstschalter) with steel guard rails
    bx_w = fuselage_outer_x(.195, .276, fuse_bvh) - .048
    c.box("Electrical breaker housing", (bx_w, .195, .276), (.056, .286, .184), "frame", .011)
    c.box("Breaker Bakelite face", (bx_w - .030, .195, .276), (.014, .252, .146), "black", .006)
    c.placard_side("Electrical", bx_w - .039, .195, .336, .220, .026, normal_x=-1.0)
    for i in range(12):
        y, z = .112 + .033 * (i % 6), .240 + .051 * (i // 6)
        c.disk("Breaker collar", (bx_w - .040, y, z), .011, .007, "steel", 20, (1, 0, 0))
        c.disk("Breaker cap", (bx_w - .048, y, z), .0075, .013, "black", 18, (1, 0, 0))
        c.disk("Breaker head", (bx_w - .055, y, z), .0050, .003, "red" if i in (2, 7) else "ink", 14, (1, 0, 0))
    # Protective U-shaped steel guard rails between breaker rows
    for gz in (.214, .266, .316):
        c.tube("Breaker guard rail", [
            (bx_w - .036, .085, gz), (bx_w - .060, .092, gz),
            (bx_w - .060, .298, gz), (bx_w - .036, .305, gz),
        ], .0024, "steel", 2)

    # Starboard FuG 16ZY Radio Control Box (y ~ -0.17, z ~ 0.295)
    rx_w = fuselage_outer_x(-.17, .295, fuse_bvh) - .052
    c.box("FuG control box", (rx_w, -.170, .295), (.082, .178, .104), "frame", .012)
    c.box("FuG front bezel", (rx_w - .043, -.170, .295), (.010, .158, .086), "black", .004)
    c.placard_side("Radio", rx_w - .050, -.170, .326, .150, .024, normal_x=-1.0)
    for i, y in enumerate((-.222, -.170, -.118)):
        c.disk("Radio knob", (rx_w - .053, y, .292), .013, .013, "black", 24, (1, 0, 0))
        c.disk("Radio knob collar", (rx_w - .047, y, .292), .016, .004, "alloy", 20, (1, 0, 0))
        c.screw((rx_w - .049, y, .264), .0026, (-1, 0, 0))
    c.tube("FuG braided cable", [
        (rx_w - .030, -.110, .248), (rx_w - .025, -.055, .210), (rx_w - .010, .040, .185),
    ], .0045, "rubber", 3)

    # Starboard Signature Transparent Yellow Fuel Flow Sight Tube (Kraftstoff-Schauglas)
    # Clear glass outer tube enclosing translucent amber-yellow fuel fluid + upper air gap + brass ferrules
    fuel_pts = [
        (.260, .558, .386), (.294, .380, .412), (.296, .250, .418),
        (.298, .080, .402), (.298, -.040, .385), (.268, -.245, .282), (.256, -.382, .200),
    ]
    # Inner amber-yellow fuel column (stops just short of forward elbow to show meniscus air pocket!)
    fuel_path = smooth_path(fuel_pts, 5)
    c.tube("Fuel fluid column", fuel_path[5:], .0056, "fuel_fluid", 4)
    c.tube("Fuel air meniscus", fuel_path[:6], .0054, "glass", 3)
    # Outer transparent glass sight tube
    c.tube("Fuel sight glass", fuel_path, .0078, "fuel_glass", 4)
    # Machined brass ferrules & wall mounting P-clips
    for p in fuel_pts[1:-1]:
        c.rod("Fuel line ferrule", (p[0], p[1] - .010, p[2]), (p[0], p[1] + .010, p[2]), .0096, "brass", 20)
        c.box("Fuel line wall clip", (p[0] + .016, p[1], p[2]), (.030, .012, .012), "frame", .003)
    c.placard_side("FuelLine", bx_w - .036, .265, .362, .122, .024, normal_x=-1.0)

    # Starboard Oxygen Regulator (Höhenatemgerät — Dräger/Auer dark RLM 66/slate, gauge, shutoff wheel & hose)
    ox_w = fuselage_outer_x(-.015, .178, fuse_bvh) - .046
    c.box("Oxygen regulator body", (ox_w, -.015, .178), (.054, .118, .096), "blue", .010)
    c.disk("Oxygen gauge bezel", (ox_w - .030, -.038, .185), .023, .010, "black", 24, (1, 0, 0))
    oxy_face = c.card("Oxygen regulator dial", [  # faces -X (pilot); screen right = aft (-Y)
        (ox_w - .036, -.018, .165), (ox_w - .036, -.058, .165),
        (ox_w - .036, -.058, .205), (ox_w - .036, -.018, .205),
    ], [(0, 1, 2, 3)], "dial")
    set_card_uvs(oxy_face, lambda vi: c.uv("Oxygen", *((0, 0), (1, 0), (1, 1), (0, 1))[vi]))
    c.atlas_objects.add(oxy_face)
    # Oxygen blinker flow indicator window + knurled Bakelite shutoff wheel
    c.disk("Oxygen blinker bezel", (ox_w - .030, .014, .196), .013, .008, "brass", 20, (1, 0, 0))
    c.disk("Oxygen valve handwheel", (ox_w - .035, .018, .155), .017, .010, "blue", 20, (1, 0, 0))
    c.placard_side("OxygenValve", ox_w - .030, -.015, .238, .096, .025, normal_x=-1.0)
    # Corrugated dark rubber oxygen breathing hose
    corrugated_hose(c, "Oxygen breathing hose", [
        (ox_w - .022, .018, .132), (ox_w - .034, -.045, .112),
        (ox_w - .028, -.135, .118), (ox_w - .015, -.240, .158),
    ], .0095, "rubber")
    for i in range(3):
        c.tube("Oxygen plumbing", [
            (ox_w - .014, -.015 + i * .014, .148), (ox_w - .002, .04 + i * .018, .115),
            (.225, .12 + i * .018, .085), (.205, .25 + i * .018, .080),
        ], .0045, "blue")

    for i in range(2):
        cable_loom(c, "Starboard cable loom", [
            (.268, .509, .204 + i * .030), (.276, .350, .166 + i * .022),
            (.282, .159, .129 + i * .024), (.248, -.42, .096 + i * .028),
        ], strands=5 - i, r=.0026, mat_key="rubber", up=(-1.0, 0.0, 0.0))

    # Floor conduits, conduit saddles, seat rail ribs, aft gussets & cable rollers
    for side in (-1, 1):
        cx = side * .196
        c.tube("Heelboard equipment conduit", [
            (cx, -.35, .022), (cx, .215, .022), (cx, .376, .022), (cx, .550, .088),
        ], .0085, "frame", 3)
        for y in (-.299, -.206, -.104, .020, .126, .220, .315, .411):
            c.box("Conduit saddle", (cx, y, .022), (.040, .017, .020), "steel", .004)
            for dx in (-.014, .014):
                c.screw((cx + dx, y, .034), .0036, (0, 0, 1))
            c.box("Floor cover seam", (side * .130, y, .015), (.115, .004, .006), "rubber", .001)
        for i in range(9):
            y = -.371 + i * .061
            c.box("Fluted seat rail reinforcement", (side * .206, y, .106), (.024, .042, .036), "frame", .006)
            c.screw((side * .208, y, .126), .0035, (0, 0, 1))
        plate = [
            (side * .216, -.538, .420), (side * .288, -.303, .432),
            (side * .288, -.298, .400), (side * .212, -.536, .386),
        ]
        for i in range(len(plate)):
            c.strip("Aft shoulder gusset", plate[i], plate[(i + 1) % len(plate)], .011, .011, "frame")
        for i in range(8):
            gx = side * (.220 + i * .009)
            gy = -.53 + i * .030
            c.screw((gx, gy, .420), .0032, (-side, 0, 1))
            c.screw((gx, gy, .390), .0032, (-side, 0, 1))
        for dy in (-.446, -.366):
            c.disk("Rear cable roller", (side * .238, dy, .356), .025, .016, "steel", 24, (1, 0, 0))
            c.disk("Cable roller bearing", (side * .226, dy, .356), .010, .010, "black", 18, (1, 0, 0))
            for dz in (-.021, .020):
                c.screw((side * .228, dy + .023, .356 + dz), .0034, (-side, 0, 0))

    for x in (-.062, .058):
        y = .600
        c.tube("Panel cable run", [
            (x, .602, .183), (x, .606, .120), (x, .586, .071), (x, .488, .058), (x, .348, .048),
        ], .0085, "rubber")
        for z in (.105, .127, .149, .171):
            c.disk("Cable gland", (x, y, z), .012, .012, "frame", 18, (0, 0, 1))


# ---------------------------------------------------------------------------
# Shadow Proxy Meshes (Required by FighterCockpit.cs)
# ---------------------------------------------------------------------------


def build_shadow_proxy(c: Bf109ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    rings = []
    for y in (-.58, -.35, -.10, .15, .41, .615):
        ox = fuselage_outer_x(y, 0.42, fuse_bvh) - 0.014
        rings.append([
            (ox, y, 0.42), (.88 * ox, y, .15), (.48 * ox, y, -.01),
            (-.48 * ox, y, -.01), (-.88 * ox, y, .15), (-ox, y, 0.42),
        ])
    c.live.append(c.skin("CabinShadowTub", rings, "frame", smooth=False))
    c.live.append(c.plate("CabinShadowPanel", [
        (-.27, .19), (.27, .19), (.29, .37), (.22, .51),
        (.10, .60), (-.10, .60), (-.22, .51), (-.29, .37),
    ], .602, .010, "frame", 0))
    c.live.append(c.plate("CabinShadowHeadPlate", [
        (-.175, .39), (.175, .39), (.154, .640), (-.154, .640),
    ], -.51, .012, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="bf109_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "bf109_cockpit_atlas.png")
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
            for key in ("crinkle", "metal", "frame")
        }

        c = Bf109ShowcaseCockpit(atlas_path, surface_maps)
        build_tub(c, ext)
        build_canopy(c, ext)
        build_panel(c, ext)
        build_sidewalls(c, ext)
        build_shadow_proxy(c, ext)
        c.export(output)


if __name__ == "__main__":
    if _GEN_MAPS_MODE:
        p = argparse.ArgumentParser()
        p.add_argument("--gen-maps-dir", type=Path, required=True)
        p.add_argument("--atlas-out", required=True)
        gargs = p.parse_args()
        generate_bf109_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/bf109-g6/model/bf109-g6_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/bf109-g6/model/bf109-g6_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
