"""Build the showcase Messerschmitt Bf 109 K-4 Kurfürst (DB 605D/DC) Erla cockpit; see spec 0016.

Fitted directly to the photoreal exterior geometry (`bf109-k4_lod0.glb`:
`Canopy`, `CanopyHoodGlass`, `FuselageFront`, `FuselageCenter`, `FuselageRear`)
so the Erla-Haube clear-view glazing, steeper armoured windscreen, forward cowl
deck bridge, aft sloping turtledeck, Galland-Panzer head armour, and stiffened
lower tub close cleanly with zero exterior skin penetration while preserving
every live node and material contract expected by `FighterCockpit.cs`
(`Fit.Bf109K4`), `art/aircraft/bf109-k4/cockpit_geometry.toml`, and
`tools/cockpit_smoke_test.sh`.

100% original geometry & procedural textures (Protected ADR-0015, zero swastikas).
"""

from __future__ import annotations

import argparse
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path

# Support --gen-maps-dir under system python3 (which has Pillow/numpy) before importing bpy.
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
    from build_bf109_cockpit import (  # noqa: E402
        LUFTWAFFE_BEZEL_CODE,
        bezel_code_ring,
        cable_loom,
        corrugated_hose,
        hex_bolt,
        knurled_handwheel,
        padded_roll,
        pull_handle,
        smooth_path,
    )


# ---------------------------------------------------------------------------
# 2048x2048 Showcase Luftwaffe DB 605D/DC Dial & Placard Atlas (6x6 @ 340 px)
# Calibrated 1:1 to FighterCockpit.cs Fit.Bf109 sweeps.
# ---------------------------------------------------------------------------

ATLAS_SIZE = 2048
ATLAS_CELL = 340
ATLAS_COLS = 6
CARD_AUDIT_ID = "bf109-k4"
ART_PX = 512

# (title, unit, marks, angles_cw_from_12, minor_divisions)
BF109K4_DIALS: dict[str, tuple] = {
    # K-4 Part 9A §III.1: airspeed indicator range 100-900 km/h (unlike the G-6 100-750 face).
    "Airspeed": (
        "FAHRT", "km/h",
        (100, 150, 200, 300, 400, 500, 600, 700, 800, 900),
        (-144, -132, -114, -76, -36, 4, 44, 82, 118, 150),
        2,
    ),
    "Horizon": ("", "", (), (), 1),
    "Turn": ("WENDEZEIGER", "L             R", (), (), 1),
    "Altitude": ("HÖHE", "100 m", tuple(range(10)), tuple(range(0, 360, 36)), 5),
    "AltitudeThousands": ("", "km", (0, 2, 4, 6, 8), (0, 72, 144, 216, 288), 2),
    "Direction": ("", "", (), (), 1),
    # K-4 Part 9A §III: AFN-2 homing / instrument-flight indicator on the vibration-damped flight panel.
    "Homing": ("AFN-2", "PEILANZEIGER", (), (), 1),
    "Climb": (
        "STEIGT/SINKT", "m/s",
        (30, 20, 10, 5, 0, 5, 10, 20, 30),
        (-139, -107, -71, -43, 0, 43, 71, 107, 139),
        2,
    ),
    # FighterCockpit.cs Fit.Bf109: Linear(rpm, 500, 3500, -135, 135)
    "Rpm": ("DREHZAHL", "U/min ×100", (5, 10, 15, 20, 25, 30, 35), tuple(range(-135, 136, 45)), 5),
    # FighterCockpit.cs Fit.Bf109: Linear(ata, 0.6, 1.8, -135, 135) + K-4 DB 605DC 1.98/2.0 ata MW-50 overboost tick
    "Boost": (
        "LADEDRUCK", "ata",
        ("0.6", "0.8", "1.0", "1.2", "1.4", "1.6", "1.8", "2.0"),
        (-135, -90, -45, 0, 45, 90, 135, 158),
        4,
    ),
    # FighterCockpit.cs Fit.Bf109: Linear(coolantC, 40, 140, -135, 135)
    "Coolant": ("KÜHLSTOFF", "°C", (40, 60, 80, 100, 120, 140), tuple(range(-135, 136, 54)), 4),
    # FighterCockpit.cs Fit.Bf109: Linear(oilC, 0, 120, -135, 135)
    "OilTemp": ("SCHMIERSTOFF", "°C", (0, 20, 40, 60, 80, 100, 120), tuple(range(-135, 136, 45)), 4),
    # FighterCockpit.cs Fit.Bf109: Linear(fuelFrac, 0, 1, -135, 135)
    "Fuel": ("KRAFTSTOFF", "Liter", (0, 100, 200, 300, 400), (-135, -67.5, 0, 67.5, 135), 4),
    # K-4 Part 9A §II.4: one dual pressure gauge for oil and fuel pressure.
    "Pressure": ("ÖL / KRAFTST.", "kg/cm²", (0, 3, 6, 9, 12), (-135, -67.5, 0, 67.5, 135), 3),
    # K-4 DB 605DC MW-50 water-methanol injection feed pressure gauge
    "MW50": ("MW-50 DRUCK", "kg/cm²", ("0", "0.3", "0.6", "0.9", "1.2", "1.5"), (-135, -81, -27, 27, 81, 135), 3),
    "Compass": ("", "", ("N", 3, 6, "O", 12, 15, "S", 21, 24, "W", 30, 33), tuple(range(0, 360, 30)), 3),
    "Oxygen": ("SAUERSTOFF", "kg/cm²", (0, 50, 100, 150), (-135, -45, 45, 135), 5),
    "Clock": ("BORDUHR", "Bo-Uk 1", tuple(range(1, 13)), tuple(range(30, 361, 30)), 5),
}

BF109K4_ARCS: dict[str, list[tuple[float, float, tuple[int, int, int]]]] = {
    # K-4 ASI is 100-900 km/h; no red arc was specified in the extracted Part 9A text.
    "Rpm": [(-25, 45, (64, 156, 74)), (45, 76, (210, 166, 52)), (76, 135, (202, 46, 36))],
    "Boost": [(45, 90, (210, 166, 52)), (90, 158, (202, 46, 36))],
    "Coolant": [(-27, 48, (64, 156, 74)), (48, 81, (210, 166, 52)), (81, 135, (202, 46, 36))],
    "OilTemp": [(68, 95, (210, 166, 52)), (95, 135, (202, 46, 36))],
    "Fuel": [(-135, -88, (202, 46, 36))],
    "MW50": [(-45, 27, (64, 156, 74)), (27, 81, (210, 166, 52)), (81, 135, (202, 46, 36))],
    "Oxygen": [(-135, -80, (202, 46, 36)), (-45, 135, (56, 138, 188))],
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
    "Pressure": "Fl.20512 / 20515",
    "MW50": "Fl.20554",
    "Oxygen": "Fl.30420",
}

# Authentic Messerschmitt Bf 109 K-4 Kurfürst German placards: (line1, line2, aspect_w_over_h, style)
BF109K4_PLACARDS: dict[str, tuple[str, str, float, str]] = {
    "Szkk": ("SZKK 4  —  SCHUSSZÄHLER", "3 cm MK 108   ·   2× MG 131", 6.6, "dark"),
    "Gear": ("FAHRWERK", "EIN   /   AUS", 4.0, "dark"),
    "Sight": ("REVI 16 B", "Fl. 52955", 2.4, "dark"),
    "Trim": ("HÖHENFLOSSE", "KOPF  /  SCHWANZ", 3.8, "dark"),
    "Flap": ("LANDEKLAPPEN", "AUF   /   ZU", 3.8, "dark"),
    "Power": ("GASHEBEL", "LEERLAUF  /  VOLL", 4.08, "dark"),
    "Radiator": ("KÜHLERKLAPPEN", "AUF   /   ZU", 3.82, "dark"),
    "Electrical": ("BORDNETZ", "SELBSTSCHALTER", 8.33, "dark"),
    "Radio": ("FuG 16 ZY", "FERN  /  NAH  /  Y", 6.25, "dark"),
    "FuelLine": ("KRAFTSTOFF-SCHAUGLAS", "400 LITER  C3", 5.08, "yellow"),
    "OxygenValve": ("HÖHENATEMGERÄT", "SAUERSTOFF  AUF/ZU", 4, "blue"),
    "Magneto": ("ZÜNDUNG", "0 · M1 · M2 · M1+2", 3.4, "dark"),
    "Cannon": ("3 cm MK 108", "SCHUSSBEREIT", 3.0, "dark"),
    "Latch": ("HAUBENVERRIEGELUNG", "ZU  /  NOTABWURF", 4.0, "red"),
    "Emergency": ("NOTAUSFAHREN", "FAHRWERK / KLAPPEN", 3.82, "red"),
    "Counter065": ("0 6 5", "MK 108", 1.8, "counter"),
    "Counter300": ("3 0 0", "MG 131", 1.8, "counter"),
    "Mw50Cock": ("MW-50 ANLAGE", "SONDERNOTLEISTUNG", 4.89, "red"),
}

ATLAS_SLOTS: dict[str, int] = {k: i for i, k in enumerate(BF109K4_DIALS)}
ATLAS_SLOTS.update({k: i for i, k in enumerate(BF109K4_PLACARDS, len(ATLAS_SLOTS))})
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


def generate_bf109k4_atlas(path: str) -> None:
    """Paint the 2048x2048 6x6 showcase Luftwaffe DB 605D/DC dial & placard atlas."""
    from PIL import Image, ImageDraw

    atlas = Image.new("RGB", (ATLAS_SIZE, ATLAS_SIZE), (22, 24, 26))
    fonts = {s: _load_pil_font(s) for s in (16, 20, 24, 26, 28, 32, 34, 36, 42, 48, 60, 74)}

    def paste_tile(slot: int, tile) -> None:
        atlas.paste(
            tile.resize((ATLAS_CELL, ATLAS_CELL), Image.Resampling.LANCZOS),
            ((slot % ATLAS_COLS) * ATLAS_CELL, (slot // ATLAS_COLS) * ATLAS_CELL),
        )

    c = ART_PX * 0.5

    def dial_pt(angle_deg: float, radius: float) -> tuple[float, float]:
        a = math.radians(angle_deg)
        return c + radius * math.sin(a), c - radius * math.cos(a)

    for idx, (name, spec) in enumerate(BF109K4_DIALS.items()):
        rng = random.Random(idx * 107 + 44)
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
        ink = (236, 230, 186)
        muted = (166, 164, 140)
        label, unit, marks, angles, divisions = spec

        # Subtle inner dial ring
        draw.ellipse((c - 226, c - 226, c + 226, c + 226), outline=(52, 56, 60), width=2)

        # Operational colour arcs (red/yellow/green)
        for a0, a1, col in BF109K4_ARCS.get(name, ()):
            draw.arc((c - 228, c - 228, c + 228, c + 228), a0 - 90, a1 - 90, fill=col, width=9)

        for j, (mark, angle) in enumerate(zip(marks, angles)):
            draw.line((dial_pt(angle, 224), dial_pt(angle, 190)), fill=ink, width=7)
            fsize = 34 if len(marks) <= 8 else (28 if len(marks) <= 10 else 26)
            draw.text(dial_pt(angle, 155), str(mark), font=fonts[fsize], fill=ink, anchor="mm")
            if j + 1 < len(angles) or name in {"Altitude", "AltitudeThousands", "Compass", "Clock"}:
                end = angles[j + 1] if j + 1 < len(angles) else (angles[0] + 360)
                if end > angle:
                    sub_divs = 2 if (name == "Boost" and j == len(angles) - 2) else divisions
                    for k in range(1, sub_divs):
                        sub = angle + (end - angle) * k / sub_divs
                        is_half = (sub_divs % 2 == 0 and k == sub_divs // 2)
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
            draw.text((c, 392), FL_CODES[name], font=fonts[16], fill=(118, 122, 116), anchor="mm")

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

        elif name == "Homing":
            # AFN-2 crossed-pointer homing face (parked neutral; static bars, no invented telemetry binding).
            draw.ellipse((c - 154, c - 154, c + 154, c + 154), outline=(66, 72, 74), width=3)
            draw.line((c, c - 142, c, c + 142), fill=muted, width=5)
            draw.line((c - 142, c, c + 142, c), fill=muted, width=5)
            draw.rectangle((c - 122, c - 16, c - 16, c + 16), outline=ink, width=5)
            draw.rectangle((c + 16, c - 16, c + 122, c + 16), outline=ink, width=5)
            draw.polygon([(c, c - 58), (c - 13, c - 34), (c + 13, c - 34)], fill=ink)
            draw.polygon([(c, c + 58), (c - 13, c + 34), (c + 13, c + 34)], fill=ink)

        elif name == "Compass":
            draw.ellipse((c - 126, c - 126, c + 126, c + 126), outline=(66, 72, 74), width=2)
            for ang in (0, 90, 180, 270):
                draw.line((dial_pt(ang, 126), dial_pt(ang, 48)), fill=(108, 114, 108), width=3)
            draw.line((dial_pt(0, 134), dial_pt(0, 42)), fill=(238, 226, 174), width=6)

        elif name == "Altitude":
            draw.rounded_rectangle((c + 56, c - 26, c + 144, c + 26), radius=8,
                                   fill=(36, 40, 42), outline=muted, width=3)
            draw.text((c + 100, c), "1013", font=fonts[20], fill=ink, anchor="mm")

        elif name in {"OilPressure", "FuelPressure", "Oxygen", "Clock"}:
            ang_park = {"OilPressure": 15.0, "FuelPressure": -12.0, "Oxygen": 38.0, "Clock": 310.0}[name]
            px1, py1 = dial_pt(ang_park, 178)
            px0, py0 = dial_pt(ang_park + 180, 38)
            draw.line((px0, py0, px1, py1), fill=ink, width=8)
            draw.ellipse((c - 14, c - 14, c + 14, c + 14), fill=(36, 38, 40), outline=ink, width=3)
            if name == "Clock":
                draw.ellipse((c - 58, c + 36, c + 58, c + 152), outline=muted, width=3)
                draw.line((c, c + 94, c + 24, c + 64), fill=ink, width=4)

        _draw_radial_bezel_shadow(tile, c)
        paste_tile(idx, tile)

    # Render placards in true aspect ratio inside a virtual strip, then resample to cell
    # so UV-mapping onto a wide placard quad produces crisp 1:1 un-squashed German lettering.
    from cockpit_card_audit import WIDE_STRIP_ASPECT, fit_font, letterbox_square, strip_size, wide_strip

    for name, (l1, l2, aspect, style) in BF109K4_PLACARDS.items():
        slot = ATLAS_SLOTS[name]
        w_px, h_px = strip_size(aspect)
        if style == "counter":
            strip = Image.new("RGB", (w_px, h_px), (20, 22, 24))
            d = ImageDraw.Draw(strip)
            d.rounded_rectangle((12, 12, w_px - 12, h_px - 12), radius=14,
                                fill=(18, 20, 22), outline=(120, 124, 128), width=5)
            d.text((w_px * 0.5, h_px * 0.40), l1, font=_load_pil_font(int(h_px * 0.42)),
                   fill=(238, 236, 220), anchor="mm")
            d.text((w_px * 0.5, h_px * 0.80), l2, font=_load_pil_font(int(h_px * 0.17)),
                   fill=(166, 168, 162), anchor="mm")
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
    """Synthesize seamless 512x512 100% original RLM 66, RLM 02, brushed metal & ribbed rubber PBR textures."""
    import numpy as np
    from PIL import Image

    rng = np.random.default_rng(1945)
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

    # 1. RLM 66 Schwarzgrau Matte Crinkle-Enamel Panel
    crinkle_h = 0.55 * _tile_noise(160) + 0.35 * _tile_noise(96) + 0.20 * _tile_noise(32)
    crinkle_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_albedo[..., 0] = np.clip(46 + crinkle_h * 22, 24, 72)
    crinkle_albedo[..., 1] = np.clip(51 + crinkle_h * 22, 28, 76)
    crinkle_albedo[..., 2] = np.clip(55 + crinkle_h * 24, 32, 82)
    crinkle_nrm = _height_to_normal(crinkle_h, 3.2)
    crinkle_orm = np.zeros((n, n, 3), dtype=np.uint8)
    crinkle_orm[..., 0] = 255
    crinkle_orm[..., 1] = np.clip(174 + crinkle_h * 32, 130, 225)
    crinkle_orm[..., 2] = 18

    # 2. RLM 66 Schwarzgrau Sprayed Lacquer Sheet Metal (tub/sidewalls)
    metal_h = 0.25 * _tile_noise(128) + 0.45 * _tile_noise(32) + 0.30 * _tile_noise(12)
    metal_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    metal_albedo[..., 0] = np.clip(50 + metal_h * 18, 30, 74)
    metal_albedo[..., 1] = np.clip(55 + metal_h * 18, 34, 78)
    metal_albedo[..., 2] = np.clip(60 + metal_h * 20, 38, 84)
    metal_nrm = _height_to_normal(metal_h, 1.35)
    metal_orm = np.zeros((n, n, 3), dtype=np.uint8)
    metal_orm[..., 0] = 255
    metal_orm[..., 1] = np.clip(146 + metal_h * 28, 108, 195)
    metal_orm[..., 2] = 36

    # 3. RLM 66 Frame / Hardware Satin Painted Alloy
    frame_h = 0.22 * _tile_noise(96) + 0.40 * _tile_noise(24)
    frame_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    frame_albedo[..., 0] = np.clip(57 + frame_h * 20, 36, 84)
    frame_albedo[..., 1] = np.clip(62 + frame_h * 20, 40, 88)
    frame_albedo[..., 2] = np.clip(68 + frame_h * 22, 44, 94)
    frame_nrm = _height_to_normal(frame_h, 1.15)
    frame_orm = np.zeros((n, n, 3), dtype=np.uint8)
    frame_orm[..., 0] = 255
    frame_orm[..., 1] = np.clip(116 + frame_h * 26, 84, 165)
    frame_orm[..., 2] = 68

    # 4. RLM 02 Grau Structural Primer (floor pan, footwell firewall, stiffener pockets)
    rlm02_h = 0.30 * _tile_noise(128) + 0.42 * _tile_noise(32) + 0.28 * _tile_noise(16)
    rlm02_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rlm02_albedo[..., 0] = np.clip(112 + rlm02_h * 22, 82, 142)
    rlm02_albedo[..., 1] = np.clip(116 + rlm02_h * 22, 86, 146)
    rlm02_albedo[..., 2] = np.clip(102 + rlm02_h * 20, 74, 130)
    rlm02_nrm = _height_to_normal(rlm02_h, 1.45)
    rlm02_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rlm02_orm[..., 0] = 255
    rlm02_orm[..., 1] = np.clip(154 + rlm02_h * 28, 118, 202)
    rlm02_orm[..., 2] = 32

    # 5. Ribbed / Moulded Dark Rubber (bellows boot, tread, seals, oxygen hose)
    y_idx = np.linspace(0.0, 24.0 * math.tau, n, endpoint=False, dtype=np.float32)[:, None]
    rib_wave = np.sin(y_idx) * 0.45 + 0.35 * _tile_noise(128) + 0.20 * _tile_noise(48)
    rub_albedo = np.zeros((n, n, 3), dtype=np.uint8)
    rub_albedo[..., 0] = np.clip(32 + rib_wave * 10, 18, 48)
    rub_albedo[..., 1] = np.clip(34 + rib_wave * 10, 20, 50)
    rub_albedo[..., 2] = np.clip(33 + rib_wave * 10, 19, 49)
    rub_nrm = _height_to_normal(rib_wave, 2.4)
    rub_orm = np.zeros((n, n, 3), dtype=np.uint8)
    rub_orm[..., 0] = 255
    rub_orm[..., 1] = np.clip(208 - rib_wave * 20, 170, 240)
    rub_orm[..., 2] = 6

    out = {}
    for key, alb, nrm, orm in (
        ("crinkle", crinkle_albedo, crinkle_nrm, crinkle_orm),
        ("metal", metal_albedo, metal_nrm, metal_orm),
        ("frame", frame_albedo, frame_nrm, frame_orm),
        ("rlm02", rlm02_albedo, rlm02_nrm, rlm02_orm),
        ("rubber", rub_albedo, rub_nrm, rub_orm),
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
    """Import bf109-k4_lod0.glb once to extract BVHs & exact canopy/fuselage anchors."""
    reset_scene()
    result = bpy.ops.import_scene.gltf(filepath=str(exterior_path.resolve()))
    if "FINISHED" not in result:
        raise RuntimeError(f"Could not import {exterior_path}: {result}")

    def make_bvh(names: tuple[str, ...], filter_galland: bool = False) -> BVHTree:
        verts, tris, off = [], [], 0
        for n in names:
            obj = bpy.data.objects.get(n)
            if obj is None or obj.type != "MESH":
                continue
            obj.data.calc_loop_triangles()
            mw = obj.matrix_world
            wverts = [mw @ v.co for v in obj.data.vertices]
            verts.extend(wverts)
            for t in obj.data.loop_triangles:
                v0, v1, v2 = wverts[t.vertices[0]], wverts[t.vertices[1]], wverts[t.vertices[2]]
                if filter_galland:
                    # Exclude internal ArmourHeadGlass quad embedded inside CanopyHoodGlass
                    # (y in [-0.470, -0.434], |x| <= 0.130, z in [0.630, 0.825])
                    if all(
                        -0.470 <= v.y <= -0.434 and abs(v.x) <= 0.130 and 0.630 <= v.z <= 0.825
                        for v in (v0, v1, v2)
                    ):
                        continue
                tris.append((t.vertices[0] + off, t.vertices[1] + off, t.vertices[2] + off))
            off += len(wverts)
        return BVHTree.FromPolygons(verts, tris, all_triangles=True)

    canopy_obj = bpy.data.objects.get("Canopy")
    canopy_vs = [canopy_obj.matrix_world @ v.co for v in canopy_obj.data.vertices] if canopy_obj else []
    return {
        "windscreen_bvh": make_bvh(("Canopy",)),
        "hood_bvh": make_bvh(("CanopyHoodGlass",), filter_galland=True),
        "canopy_bvh": make_bvh(("Canopy", "CanopyHoodGlass"), filter_galland=True),
        "fuselage_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear")),
        "hull_bvh": make_bvh(("FuselageFront", "FuselageCenter", "FuselageRear", "Canopy", "CanopyHoodGlass")),
        "canopy_verts": canopy_vs,
    }


def snap_to_bvh(pt, bvh: BVHTree) -> Vector:
    loc, _, _, _ = bvh.find_nearest(Vector(pt))
    return Vector(loc) if loc is not None else Vector(pt)


def sample_hood_ring(y: float, hood_bvh: BVHTree, count: int = 49) -> list[tuple[float, float, float]]:
    """Sample symmetric starboard-to-port Erla cross-section on K-4 CanopyHoodGlass."""
    origin = Vector((0.0, y, 0.480))
    ring: list[Vector] = []
    for i in range(count):
        theta = math.pi * i / (count - 1)
        if i == 0:
            p = snap_to_bvh((0.365, y, 0.455), hood_bvh)
            ring.append(Vector((abs(p.x), y, p.z)))
            continue
        if i == count - 1:
            p = snap_to_bvh((-0.365, y, 0.455), hood_bvh)
            ring.append(Vector((-abs(p.x), y, p.z)))
            continue
        direction = Vector((math.cos(theta), 0.0, math.sin(theta))).normalized()
        hit, _, _, _ = hood_bvh.ray_cast(origin, direction, 1.0)
        if hit is not None:
            ring.append(Vector((hit.x, y, hit.z)))
        else:
            p = snap_to_bvh(origin + direction * 0.36, hood_bvh)
            ring.append(Vector((p.x, y, p.z)))

    half = count // 2
    sym: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)] * count
    for i in range(half):
        a, b = ring[i], ring[count - 1 - i]
        x = 0.5 * (abs(a.x) + abs(b.x))
        z = 0.5 * (a.z + b.z)
        p_pos = snap_to_bvh((x, y, z), hood_bvh)
        sym[i] = (abs(p_pos.x), y, p_pos.z)
        sym[count - 1 - i] = (-abs(p_pos.x), y, p_pos.z)
    mid = snap_to_bvh((0.0, y, ring[half].z), hood_bvh)
    sym[half] = (0.0, y, mid.z)
    return sym


def fuselage_outer_x(y: float, z: float, fuse_bvh: BVHTree) -> float:
    """Measure exact half-width of the exterior K-4 fuselage at (y, z)."""
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((1.0, y, z)), Vector((-1.0, 0.0, 0.0)), 1.5)
    if hit is not None:
        return abs(hit.x)
    loc, _, _, _ = fuse_bvh.find_nearest(Vector((0.36, y, z)))
    return abs(loc.x) if loc is not None else 0.33


def fuselage_top_z(x: float, y: float, fuse_bvh: BVHTree) -> float | None:
    """Measure exact top Z of exterior fuselage skin at (x, y), or None if open cutaway."""
    hit, _, _, _ = fuse_bvh.ray_cast(Vector((x, y, 1.4)), Vector((0.0, 0.0, -1.0)), 1.8)
    if hit is not None and hit.z > 0.35:
        return float(hit.z)
    return None


# ---------------------------------------------------------------------------
# Showcase Cockpit Builder Context
# ---------------------------------------------------------------------------


class Bf109K4ShowcaseCockpit:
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
        rlm02_alb, rlm02_nrm, rlm02_orm = surface_maps["rlm02"]
        rub_alb, rub_nrm, rub_orm = surface_maps["rubber"]

        # Material names deliberately avoid the 9 legacy SetFinishes keys
        # ("CockpitCrackle", "CockpitRlm66", etc.) so Godot preserves our custom
        # procedural RLM 66/02/rubber PBR maps while matching cockpit_geometry.toml
        # globs (*Crackle*, *Blind*, *Frame*).
        panel_mat = image_material("Bf109K4PanelCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.2, orm_path=crinkle_orm)
        blind_mat = image_material("Bf109K4BlindCrackle", crinkle_alb, crinkle_nrm, uv_scale=4.8, orm_path=crinkle_orm)
        tub_mat = image_material("Bf109K4Rlm66Tub", metal_alb, metal_nrm, uv_scale=2.2, orm_path=metal_orm)
        frame_mat = image_material("Bf109K4Rlm66Frame", frame_alb, frame_nrm, uv_scale=3.0, orm_path=frame_orm)
        rlm02_mat = image_material("Bf109K4Rlm02Primer", rlm02_alb, rlm02_nrm, uv_scale=2.6, orm_path=rlm02_orm)
        rubber_mat = image_material("Bf109K4Rubber", rub_alb, rub_nrm, uv_scale=5.0, orm_path=rub_orm)

        self.mat = {
            "panel": panel_mat,
            "blind": blind_mat,
            "paint": tub_mat,
            "frame": frame_mat,
            "rlm02": rlm02_mat,
            "flange": material("Bf109K4Rlm66FrameFlange", (.026, .030, .034), .42, .28),
            "black": material("Bf109K4Bakelite", (.020, .018, .017), .36, .02),
            "steel": material("Bf109K4Steel", (.24, .25, .24), .34, .82),
            "alloy": material("Bf109K4Alloy", (.42, .44, .42), .30, .86),
            "zinc": material("Bf109K4Fasteners", (.26, .27, .24), .42, .68),
            "brass": material("Bf109K4Brass", (.38, .24, .075), .36, .82),
            "copper": material("Bf109K4Copper", (.44, .19, .09), .38, .80),
            "oxide": material("Bf109K4BrownPrimer", (.155, .065, .042), .54, .22),
            "red": material("Bf109K4Red", (.42, .034, .020), .40, .05),
            "yellow": material("Bf109K4Yellow", (.72, .42, .028), .44, .02),
            "fuel_fluid": material("Bf109K4FuelFluid", (.86, .54, .03), .22, .0, alpha=.88, double_sided=True),
            "fuel_glass": material("Bf109K4FuelGlass", (.36, .42, .38), .08, .05, alpha=.14, double_sided=True),
            "sun_filter": material("Bf109K4SunFilterGlass", (.04, .07, .045), .08, .05, alpha=.66, double_sided=True),
            "armour_edge": material("Bf109K4ArmourEdge", (.08, .28, .19), .12, .0, alpha=.56, double_sided=True),
            "refl_edge": material("Bf109K4ReflectorEdge", (.11, .34, .24), .10, .0, alpha=.52, double_sided=True),
            "blue": material("Bf109K4SlateBlue", (.045, .085, .115), .48, .18),
            "green": material("Bf109K4CoolantGreen", (.040, .120, .052), .46, .04),
            "leather": material("Bf109K4Leather", (.042, .030, .022), .72, .0),
            "webbing": material("Bf109K4Webbing", (.28, .23, .13), .88, .0, double_sided=True),
            "rubber": rubber_mat,
            "ink": material("Bf109K4Needle", (.82, .78, .58), .52, .04),
            "glass": material("CockpitGlass", (.55, .72, .67), .17, alpha=.10, double_sided=True),
            "dial": image_material("Bf109K4DialAtlas", atlas_path, roughness=.66, metallic=.04),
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
        spec = BF109K4_PLACARDS.get(slot_key)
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

    def skin(
        self,
        name: str,
        rings,
        mat_key: str,
        thickness: float = 0.0,
        smooth: bool = True,
        offset: float = 0.0,
    ):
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
            mod.thickness, mod.offset = thickness, offset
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
        """Right-way-round un-mirrored sidewall placard facing inward toward the pilot."""
        nx = 1.0 if normal_x >= 0 else -1.0
        self.box(f"{key} plate", (x - nx * .0022, y, z), (.0036, len_y + .004, h_z + .004), "steel", .0008)
        hy, hz = len_y * 0.5, h_z * 0.5
        if nx > 0:
            # Port wall (facing +X): looking port (-X), left on screen is aft (-Y), right is fwd (+Y)
            pts = [(x, y - hy, z - hz), (x, y + hy, z - hz), (x, y + hy, z + hz), (x, y - hy, z + hz)]
        else:
            # Starboard wall (facing -X): looking stbd (+X), left on screen is fwd (+Y), right is aft (-Y)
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
        n_u, n_v = 20, 10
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
        # Sculpted bezel: back flange, rounded shoulder, painted face band, crest and a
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
                self.screw((x + dx * r, y - .0036, z + dz * r), .0022)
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
        dial_idx = next((i for i, m in enumerate(mesh.materials) if m and m.name == "Bf109K4DialAtlas"), -1)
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

    def _bake_vertex_ao(self, obj: bpy.types.Object, atlas_mat_name: str = "Bf109K4DialAtlas") -> None:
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
# Tub, Stiffened Floor, Forward Cowl Bridge, Aft Turtledeck (Zero Clipping)
# ---------------------------------------------------------------------------


def build_tub(c: Bf109K4ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]

    # Span y in [-0.658, +0.688] cleanly inside FuselageCenter [-0.660..+0.690] ->
    # zero gap to FuselageRear (-0.660) & FuselageFront (+0.690), zero exterior penetration!
    ys = [-0.658 + i * (0.688 - (-0.658)) / 38 for i in range(39)]
    z_levels = [-0.36, -0.24, -0.12, -0.02, 0.08, 0.18, 0.28, 0.36, 0.422, 0.436]

    def tub_wall_x(y: float, z: float, inset: float = 0.009) -> float:
        ox = fuselage_outer_x(y, max(-0.35, min(0.425, z)), fuse_bvh)
        return max(0.05, ox - inset)

    def tub_ring(y: float) -> list[tuple[float, float, float]]:
        # Keep top rim slightly inset below sill (z=0.436) & inward of FuselageCenter
        # so zero flange or wall lip ever pokes outside in 04-canopy-sill!
        inset = 0.011 if (y < -0.58 or y > 0.64) else 0.0085
        sb = [(0.0, y, -0.372)]
        for z in z_levels:
            x = tub_wall_x(y, z, inset=inset)
            sb.append((x, y, z))
        port = [(-x, yy, z) for x, yy, z in reversed(sb[1:])]
        return port + sb

    rings = [tub_ring(y) for y in ys]
    # Solidify strictly INWARD (offset=+1.0 along inward ring normal) so outer tub wall stays 100% flush!
    c.skin("Continuous inner fuselage shell", rings, "paint", thickness=0.0045, smooth=True, offset=1.0)

    # Forward & aft full structural bulkheads sealing the cockpit bay completely (inset >= 12 mm!)
    fwd_ring = [(p[0] * 0.96, p[2]) for p in tub_ring(0.672)]
    c.plate("Forward footwell firewall", fwd_ring, 0.672, .014, "rlm02", .002)
    aft_ring = [(p[0] * 0.96, max(-0.360, p[2])) for p in tub_ring(-0.652)]
    c.plate("Tub closure aft", aft_ring, -0.652, .012, "paint", .002)

    # Cockpit floor pan at Z = +0.010 in RLM 02 Grau primer + transverse floor beams + ribbed footplates
    floor_rings = []
    for y in ys[1:-1]:
        w = max(0.18, tub_wall_x(y, 0.02, inset=0.018))
        floor_rings.append([(-w, y, 0.010), (0.0, y, 0.008), (w, y, 0.010)])
    c.skin("Cockpit floor pan", floor_rings, "rlm02", thickness=0.005, smooth=False)
    for y_beam in (-0.50, -0.32, -0.14, 0.04, 0.22, 0.40):
        bw = max(0.18, tub_wall_x(y_beam, 0.02, inset=0.024)) * 1.90
        c.box("Floor stiffening beam", (0.0, y_beam, 0.014), (bw, .016, .009), "rlm02", .002)

    for side in (-1, 1):
        c.box("Anti-slip footplate", (side * .135, .36, .018), (.112, .43, .006), "frame", .0015)
        for i in range(9):
            c.box("Tread serration", (side * .135, .20 + i * .042, .022), (.100, .008, .003), "rubber", .0008)

    # Central 30 mm MK 108 motor-cannon breech housing between pilot knees + heelboard tunnel
    c.box("Rudder heelboard", (0.0, .344, .023), (.355, .435, .024), "frame", .008)
    c.box("MK 108 breech housing", (0.0, .545, .092), (.134, .248, .142), "frame", .016)
    c.box("MK 108 breech top cover", (0.0, .545, .165), (.086, .228, .018), "steel", .005)
    c.box("MK 108 cocking block", (-.055, .510, .142), (.026, .078, .028), "alloy", .004)
    c.disk("MK 108 receiver cap", (0.0, .418, .134), .022, .016, "steel", 20, (0, 1, 0))
    c.placard_front("Cannon", 0.0, .417, .094, .080, .025)

    # Forward cowl deck bridge sealing y = 0.598 (panel brow) to y = 0.688 (FuselageFront cut)
    # Inset strictly inside FuselageFront & Canopy so zero exterior clipping occurs.
    cowl_x_samples = [-0.312 + i * 0.624 / 24 for i in range(25)]
    cowl_fwd, cowl_rear = [], []
    for cx in cowl_x_samples:
        ft = fuselage_top_z(cx, 0.686, fuse_bvh)
        zf = (ft - 0.008) if ft is not None else (0.634 - 0.58 * cx * cx)
        ox_f = tub_wall_x(0.686, zf, inset=0.012)
        cowl_fwd.append((max(-ox_f, min(ox_f, cx * 0.96)), 0.688, zf))
        t_side = min(1.0, max(0.0, (abs(cx) - 0.140) / (0.312 - 0.140)))
        zr = 0.630 * (1.0 - t_side) + 0.432 * t_side
        ox_r = tub_wall_x(0.598, zr, inset=0.012)
        cowl_rear.append((max(-ox_r, min(ox_r, cx)), 0.598, zr))
    c.skin("Forward cowl deck bridge", [cowl_rear, cowl_fwd], "paint", thickness=0.006, smooth=True)

    # Aft sloping turtledeck closure bridging rear bulkhead (y=-0.468) to FuselageRear cut (y=-0.658)
    # Smooth analytic arch tucked strictly inside FuselageCenter (zero sawtooth steps, zero skin penetration!).
    aft_ys = [-0.658 + i * (-0.468 - (-0.658)) / 8.0 for i in range(9)]
    aft_rings = []
    for ay in aft_ys:
        t_aft = (ay - (-0.658)) / (-0.468 - (-0.658))  # 0 at FuselageRear (-0.658), 1 at rear bow (-0.468)
        z_crown = 0.824 * (1.0 - t_aft) + 0.528 * t_aft
        ox = tub_wall_x(ay, 0.432, inset=0.014)
        row = []
        for k in range(21):
            u = -1.0 + 2.0 * k / 20.0
            ax = u * ox
            az = 0.434 + (z_crown - 0.434) * max(0.0, 1.0 - u * u) ** 0.62
            ft = fuselage_top_z(ax, ay, fuse_bvh)
            if ft is not None:
                az = min(az, ft - 0.009)
            row.append((ax, ay, az))
        aft_rings.append(row)
    c.skin("Aft turtledeck bridge", aft_rings, "paint", thickness=0.005, smooth=True, offset=1.0)

    # Internal formed transverse wall stiffeners (Spanten) + RLM 02 primer ribs + stringers
    # All kept >= 16 mm inboard of exterior skin so ZERO ribs ever poke outside in 04-canopy-sill!
    for side in (-1, 1):
        for y in (-.52, -.38, -.23, -.07, .10, .27, .43):
            rib_pts = []
            for z in (0.04, 0.12, 0.21, 0.30, 0.38, 0.422):
                x = tub_wall_x(y, z, inset=0.020)
                rib_pts.append((side * x, y, z))
            c.tube("Formed wall stiffener", rib_pts, .0060, "rlm02", 3)
            for px, _, pz in rib_pts[1::2]:
                c.rivet("Wall frame rivet", (px - side * .005, y, pz), (-side, 0, 0), .0022, "zinc")

        for z in (.380, .292, .178):
            edge = [(side * tub_wall_x(y, z, inset=0.022), y, z) for y in ys[3:-3:2]]
            c.tube("Wall longeron edge", edge, .0048, "rlm02", 3)
            for px, py, pz in edge[::3]:
                c.rivet("Longeron rivet", (px - side * .0045, py, pz + .004), (-side, 0, 0), .0020, "zinc")

        # Inner cockpit sill coaming capping tub wall strictly inside exterior fuselage skin
        sill_in, sill_out = [], []
        for y in ys[2:-2:2]:
            ox_wall = tub_wall_x(y, 0.425, inset=0.011)
            sill_in.append((side * (ox_wall - 0.016), y, 0.426))
            sill_out.append((side * ox_wall, y, 0.436))
        c.skin("Cockpit sill coaming", [sill_in, sill_out] if side > 0 else [sill_out, sill_in],
               "frame", thickness=0.005, smooth=False)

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
        c.tube("Pedal toe strap", [
            (px - .044, .456, .212), (px - .025, .432, .220),
            (px + .025, .432, .220), (px + .044, .456, .212),
        ], .0062, "webbing", 3)

    # Bucket seat pan, pressed side lips, RLM 02 backrest pressings, leather cushion & 4-point harness
    c.box("Seat bucket", (0, -.242, .134), (.392, .346, .082), "frame", .024)
    c.box("Seat cushion pad", (0, -.235, .182), (.312, .272, .034), "leather", .015)
    c.box("Seat back", (0, -.384, .272), (.366, .044, .316), "paint", .018, (.19, 0, 0))
    for x in (-.166, .166):
        c.box("Pressed seat lip", (x, -.242, .198), (.050, .312, .108), "frame", .018)
    for x_rib in (-.10, 0.0, .10):
        c.box("Seat back pressing", (x_rib, -.360, .275), (.022, .014, .230), "rlm02", .005, (.19, 0, 0))
    for side in (-1, 1):
        belt = [
            (side * (.107 + .027 * math.sin(math.pi * i / 24)),
             -.346 + .259 * i / 24,
             .458 - .274 * i / 24 - .040 * math.sin(math.pi * i / 24))
            for i in range(25)
        ]
        c.skin("Harness webbing", [[(x - .020, y, z), (x, y + .004, z + .005), (x + .020, y, z)]
                                   for x, y, z in belt], "webbing", .003)
        for x, y, z in belt[::3]:
            for off in (-.015, .015):
                c.rod("Harness stitch", (x + off, y, z + .005), (x + off, y + .008, z - .004),
                      .0007, "leather", 6)
        bx, by, bz = belt[-7]
        c.box("Harness adjuster", (bx, by + .012, bz), (.048, .022, .009), "steel", .002)
    c.disk("Harness release buckle", (0.0, -.12, .206), .024, .012, "alloy", 20, (0, 0, 1))

    # Articulated KG 13B control stick + 17-ring sculpted pleated bellows boot + trigger & cable
    c.box("Column gimbal", (0, .153, .024), (.148, .128, .056), "rlm02", .010)
    c.disk("Column boot collar", (0, .155, .050), .054, .012, "frame", 24, (0, 0, 1))
    n_rad, n_rings = 28, 17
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
    c.strip("KG 13 cannon trigger", (-.014, .146, .372), (-.014, .152, .338), .008, .012, "alloy")
    c.strip("KG 13 fold-over safety", (-.014, .144, .385), (-.002, .120, .398), .009, .006, "steel")
    c.rod("Grip guard", (.017, .095, .349), (.017, .094, .395), .005, "steel", 12)
    c.tube("Stick trigger cable", [
        (-.018, .128, .302), (-.024, .142, .220), (-.020, .156, .135), (-.012, .162, .065),
    ], .0036, "rubber", 3)


# ---------------------------------------------------------------------------
# Erla-Haube Canopy Framing & Fit (Exact K-4 BVH Match, Zero Clipping)
# ---------------------------------------------------------------------------


def build_canopy(c: Bf109K4ShowcaseCockpit, ext: dict) -> None:
    hood_bvh = ext["hood_bvh"]
    ws_bvh = ext["windscreen_bvh"]
    fuse_bvh = ext["fuselage_bvh"]

    # K-4 Erla-Haube spans Y in [-0.470, +0.430] on CanopyHoodGlass
    front_y = 0.430
    rear_y = -0.470
    fore_bow = sample_hood_ring(front_y, hood_bvh, count=49)
    rear_bow = sample_hood_ring(rear_y, hood_bvh, count=49)

    mid_ys = [rear_y + i * (front_y - rear_y) / 8.0 for i in range(9)]
    hood_rings = [sample_hood_ring(yy, hood_bvh, count=49) for yy in mid_ys]
    glazing = [c.skin("Erla glazing", hood_rings, "glass", smooth=True)]

    # Structural U-channel swept frame profile (Bf109K4Rlm66Frame + inner flange)
    # Width ~25 mm, depth ~22 mm (comfortably under 45 mm / 35 mm limits!)
    bow_prof = [
        (-0.0110, 0.0000), (0.0110, 0.0000),
        (0.0125, 0.0030), (0.0115, 0.0110),
        (0.0080, 0.0135), (0.0070, 0.0195),
        (0.0040, 0.0220), (-0.0040, 0.0220),
        (-0.0070, 0.0195), (-0.0080, 0.0135),
        (-0.0115, 0.0110), (-0.0125, 0.0030),
    ]
    rear_bow_prof = [(u * 0.74, v * 0.78) for u, v in bow_prof]
    seal_prof = [(-0.0022, 0.0000), (0.0022, 0.0000), (0.0022, 0.0032), (-0.0022, 0.0032)]

    shadows = []
    for bow, prof, screw_indices, bow_y in (
        (fore_bow, bow_prof, (4, 10, 16, 24, 32, 38, 44), front_y),
        (rear_bow, rear_bow_prof, (9, 24, 39), rear_y),
    ):
        center = Vector((0.0, bow_y, 0.47))
        c.swept_section(
            "Straight Erla bow", bow, prof,
            lambda p, ctr=center: (ctr - p).normalized(),
            "frame", split_deg=26.0, flange_mat="flange", flange_edges=(4, 5, 6, 7, 8),
        )
        shadows.append(c.tube("Bow shadow", bow, .005, "frame", 3))
        seal_pts = [Vector(p) + (center - Vector(p)).normalized() * 0.004 + Vector((0, 0.003, 0)) for p in bow]
        c.swept_section("Bow seal", seal_pts, seal_prof,
                        lambda p, ctr=center: (ctr - p).normalized(), "rubber", split_deg=35.0)
        for idx in screw_indices:
            p = Vector(bow[idx])
            in_n = (center - p).normalized()
            c.screw(tuple(p + in_n * .022), .0030, tuple(in_n))

    # Sill rails hugging exact Erla hood lower edge
    sill_prof = [
        (-0.011, 0.000), (0.011, 0.000),
        (0.012, 0.004), (0.011, 0.015),
        (0.007, 0.018), (-0.007, 0.018),
        (-0.011, 0.015), (-0.012, 0.004),
    ]
    for i in (0, 48):
        side = 1 if i == 0 else -1
        pts = [r[i] for r in hood_rings]
        c.swept_section("Erla sill rail", pts, sill_prof,
                        lambda _p, s=side: Vector((-s * 0.85, 0.0, -0.50)).normalized(),
                        "frame", split_deg=26.0, flange_mat="flange", flange_edges=(3, 4, 5, 6))

    # Exact K-4 armoured front windscreen corners from Canopy in bf109-k4_lod0.glb
    # Bottom: (+-0.1480, 0.6460, 0.6440), Top: (+-0.1216, 0.4300, 0.9418)
    c_bl = snap_to_bvh((-0.1480, 0.6460, 0.6440), ws_bvh)
    c_br = Vector((abs(c_bl.x), c_bl.y, c_bl.z))
    c_bl = Vector((-abs(c_bl.x), c_bl.y, c_bl.z))
    c_tl = snap_to_bvh((-0.1216, 0.4300, 0.9418), ws_bvh)
    c_tr = Vector((abs(c_tl.x), c_tl.y, c_tl.z))
    c_tl = Vector((-abs(c_tl.x), c_tl.y, c_tl.z))
    corners = [tuple(c_bl), tuple(c_br), tuple(c_tr), tuple(c_tl)]
    c.pane("ArmourPane", corners)

    # Thick 20 mm laminated bulletproof glass bevel inside armoured windscreen
    pane_n = (c_br - c_bl).cross(c_tl - c_bl).normalized()
    if pane_n.y > 0:
        pane_n = -pane_n
    ws_mid = (c_bl + c_br + c_tr + c_tl) * 0.25
    outer_glass = [Vector(v) + (ws_mid - Vector(v)).normalized() * 0.018 + pane_n * 0.002 for v in corners]
    inner_glass = [p + pane_n * 0.010 + (ws_mid - p).normalized() * 0.006 for p in outer_glass]
    c.mesh("Armour polished edges", [*outer_glass, *inner_glass],
           [(i, (i + 1) % 4, (i + 1) % 4 + 4, i + 4) for i in range(4)], "armour_edge", smooth=False)

    # Heavy angular RLM 66 windscreen armour framing with internal hex bolts + defrost tubes
    ws_prof = [
        (-0.0130, 0.0000), (0.0130, 0.0000),
        (0.0150, 0.0040), (0.0140, 0.0145),
        (0.0100, 0.0180), (0.0090, 0.0245),
        (0.0060, 0.0275), (-0.0060, 0.0275),
        (-0.0090, 0.0245), (-0.0100, 0.0180),
        (-0.0140, 0.0145), (-0.0150, 0.0040),
    ]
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
            bp = a.lerp(b, t) + pane_n * 0.0275
            c.disk("Windscreen hex bolt", bp, .0036, .0042, "alloy", 6, tuple(pane_n))

    for side in (-1, 1):
        ct = c_tr if side > 0 else c_tl
        cb = c_br if side > 0 else c_bl
        # Triangular corner gusset filling the top/side channel corner on the cabin side,
        # wholly ahead of the hood seam.
        down_pane = (cb - ct).normalized()
        inboard = Vector((-side, 0.0, 0.0))
        g_base = ct + pane_n * 0.017 + down_pane * 0.026 + inboard * 0.016
        g_pts = [g_base, g_base + down_pane * 0.040, g_base + inboard * 0.040]
        g_back = [p - pane_n * 0.005 for p in g_pts]
        c.mesh("Windscreen corner gusset", [*g_pts, *g_back],
               [(0, 1, 2), (5, 4, 3), (0, 3, 4, 1), (1, 4, 5, 2), (2, 5, 3, 0)], "frame", smooth=False)
        for gp in (g_base + down_pane * .011 + inboard * .011, g_base + down_pane * .026 + inboard * .006,
                   g_base + down_pane * .006 + inboard * .026):
            hex_bolt(c, "Gusset hex bolt", tuple(gp), tuple(pane_n), .0026)

        # Windscreen defrost hot-air tubes (Entfrosterdüsen) tucked cleanly behind K-4 windscreen
        c.tube("Windscreen defrost tube", [
            (side * .128, .616, .646),
            (side * .125, .588, .688),
            (side * .120, .540, .754),
        ], .0052, "copper", 3)
        c.disk("Defrost nozzle collar", (side * .125, .588, .688), .0072, .008, "alloy", 12, (0, 1, 1))

        # Exact quarter-light glazing matching Canopy in bf109-k4_lod0.glb
        sill_fwd = snap_to_bvh((side * 0.362, 0.646, 0.440), ws_bvh)
        sill_aft = Vector(fore_bow[0] if side > 0 else fore_bow[-1])
        outer_aft = Vector(fore_bow[2] if side > 0 else fore_bow[-3])
        q_verts = [tuple(cb), tuple(sill_fwd), tuple(sill_aft), tuple(outer_aft), tuple(ct)]
        q_faces = [(0, 1, 2, 3), (0, 3, 4)] if side > 0 else [(0, 3, 2, 1), (0, 4, 3)]
        glazing.append(c.mesh("Flat windscreen quarter", q_verts, q_faces, "glass"))

        # Swept quarter-light base & sill framing
        q_prof = [(-0.010, 0.000), (0.010, 0.000), (0.011, 0.012), (0.007, 0.015), (-0.007, 0.015), (-0.011, 0.012)]
        in_dir = Vector((-side * 0.85, -0.15, -0.50)).normalized()
        c.swept_section("Windscreen quarter base", [tuple(cb), tuple(sill_fwd)], q_prof,
                        lambda _p, d=in_dir: d, "frame", split_deg=28.0)
        c.swept_section("Windscreen quarter base", [tuple(sill_fwd), tuple(sill_aft)], q_prof,
                        lambda _p, d=in_dir: d, "frame", split_deg=28.0)

        # Cowl-to-quarter inner sill fairing sealing gap onto fuselage tub (strictly inboard of sill_fwd/sill_aft!)
        ox_f = fuselage_outer_x(0.646, 0.432, fuse_bvh) - 0.014
        ox_a = fuselage_outer_x(front_y, 0.432, fuse_bvh) - 0.014
        fairing_top = [
            Vector((cb.x * 0.94, cb.y - 0.006, cb.z - 0.008)),
            Vector((side * min(abs(sill_fwd.x) - 0.014, ox_f), sill_fwd.y - 0.006, 0.438)),
            Vector((side * min(abs(sill_aft.x) - 0.014, ox_a), sill_aft.y, 0.440)),
        ]
        fairing_in = [
            Vector((cb.x * 0.88, cb.y - 0.016, cb.z - 0.020)),
            Vector((side * (ox_f - 0.018), sill_fwd.y - 0.008, 0.426)),
            Vector((side * (ox_a - 0.018), sill_aft.y, 0.426)),
        ]
        c.skin("Windscreen sill fairing",
               [[tuple(p) for p in fairing_top], [tuple(p) for p in fairing_in]],
               "frame", thickness=0.005, smooth=False)

    # Starboard A-pillar tubular grab handle (Haltegriff) mounted on inner windscreen channel (z <= 0.852)
    gh_top = c_tr.lerp(c_br, 0.32) + pane_n * 0.022
    gh_bot = c_tr.lerp(c_br, 0.58) + pane_n * 0.022
    gh_m1 = gh_top.lerp(gh_bot, 0.25) + pane_n * 0.024 + Vector((-0.008, 0.0, 0.0))
    gh_m2 = gh_top.lerp(gh_bot, 0.75) + pane_n * 0.024 + Vector((-0.008, 0.0, 0.0))
    c.tube("Overhead grab handle", [tuple(gh_top), tuple(gh_m1), tuple(gh_m2), tuple(gh_bot)], .0058, "steel", 4)
    for gp in (gh_top, gh_bot):
        c.disk("Grab handle flange", tuple(gp), .0095, .006, "frame", 12, tuple(pane_n))

    c.live.append(join_cockpit_meshes("HoodPane", glazing, c.group))
    c.live.append(join_cockpit_meshes("CabinShadowCanopy", shadows, c.group))

    # Galland-Panzer rear armoured glass aligned to bf109-k4_lod0.glb (y=-0.436..-0.468)
    back = [(-.125, -.436, .637), (.125, -.436, .637),
            (.098, -.468, .817), (-.098, -.468, .817)]
    c.pane("RearArmourPane", back)
    rear_n = Vector((0.0, 0.985, 0.175)).normalized()
    rear_prof = [(-0.012, -0.002), (0.012, -0.002), (0.013, 0.012), (0.008, 0.020),
                 (-0.008, 0.020), (-0.013, 0.012)]
    for i in range(4):
        c.swept_section("Rear armour carrier", [back[i], back[(i + 1) % 4]], rear_prof,
                        lambda _p: rear_n, "frame", split_deg=26.0)
    for bx, bz in ((-.108, .654), (.108, .654), (.085, .802), (-.085, .802)):
        c.disk("Galland bolt", (bx, -.432 - (bz - .637) * .18, bz), .0038, .0048, "alloy", 6, (0, 1, 0))
    c.box("Rear armour centre mount", (0, -.446, .727), (.222, .016, .016), "frame", .002)
    c.plate("Rear head-plate", [(-.180, .378), (.180, .378), (.160, .645), (-.160, .645)],
            -.466, .026, "frame", .007)
    c.knob_sculpted("Headrest", 0.0, -.432, .614, .073, .024, .035, "leather")
    c.tube("Headrest welt", [(.072 * math.cos(math.tau * k / 48), -.432, .614 + .034 * math.sin(math.tau * k / 48))
                             for k in range(49)], .0016, "black", 1)
    for xq in (-.030, .030):
        c.tube("Headrest stitch", [(xq, -.4135, .590), (xq, -.4087, .603), (xq, -.4085, .614),
                                   (xq, -.4087, .625), (xq, -.4135, .638)], .0009, "black", 1)

    # Starboard canopy hinge bearings + port hinged side latch & red emergency jettison handle
    for y in (-.38, -.12, .14):
        hx = fuselage_outer_x(y, 0.435, fuse_bvh) - 0.010
        c.rod("Starboard hinge bearing", (hx - .010, y - .025, .445), (hx - .010, y + .025, .445),
              .010, "frame", 20)
        c.rod("Hinge pin", (hx - .010, y - .032, .445), (hx - .010, y + .032, .445), .0042, "steel", 12)

    lx = -(fuselage_outer_x(0.01, 0.435, fuse_bvh) - 0.020)
    c.box("Hood latch bracket", (lx, .01, .440), (.022, .112, .022), "frame", .003)
    c.strip("Hood latch", (lx - .004, -.034, .446), (lx + .018, .056, .474), .015, .017, "red")
    c.knob_sculpted("Hood latch ball", lx + .020, .060, .476, .0105, .0105, .0105, "red")
    c.placard_side("Latch", lx + .014, .010, .410, .086, .022, normal_x=1.0)


# ---------------------------------------------------------------------------
# Instrument Panel, SZKK 4 (30mm MK 108 + 2x MG 131), MW-50 & Revi 16B
# ---------------------------------------------------------------------------


def build_panel(c: Bf109K4ShowcaseCockpit, ext: dict) -> None:
    # Main panel arch fitted strictly inside K-4 forward fuselage & Canopy (zero exterior clipping)
    arch = [
        (-.304, .195), (.304, .195), (.310, .416), (.252, .490), (.182, .562),
        (.100, .608), (.022, .618), (-.092, .608), (-.182, .560), (-.252, .488), (-.310, .416),
    ]
    c.plate("Main instrument panel", arch, .592, .022, "panel", .003)
    c.tube("Rolled panel brow", [(x * .97, .576, z) for x, z in arch[2:] + arch[:1]], .0095, "leather", 4)
    glare_rear = [(x * .98, .586, z + .004) for x, z in arch[2:11]]
    glare_front = [(x * .94, .636, min(z + .014, .632)) for x, z in arch[2:11]]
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
        c.screw((x, .548, z), .0040)

    instruments = (
        ("Direction", -.133, .489, .042, "card"), ("Horizon", -.013, .490, .047, "horizon"),
        ("Altitude", -.130, .369, .041, None), ("Airspeed", -.015, .363, .042, "needle"),
        ("Boost", .130, .487, .040, "needle"), ("Turn", .215, .463, .027, "needle"),
        ("MW50", -.244, .450, .020, None),
        ("Rpm", .114, .367, .041, "needle"), ("Climb", .208, .367, .029, "needle"),
        ("Coolant", .198, .286, .026, "needle"), ("OilTemp", .134, .266, .025, "needle"),
        ("Fuel", .200, .219, .027, "needle"), ("Pressure", .124, .190, .026, None),
        ("Clock", -.220, .400, .024, None), ("Homing", -.236, .291, .022, None),
        ("Oxygen", .156, .122, .024, None),
    )
    for i, (name, x, z, radius, action) in enumerate(instruments):
        y = .556 if i < 4 else .583
        # Matte black flanges on the blind-flying group; engine dials carry their colour code
        # on the bezel face instead (LUFTWAFFE_BEZEL_CODE).
        mat_key = "black" if i < 4 else "frame"
        c.box("Instrument square flange", (x, y + .003, z), (radius * 2.12, .011, radius * 2.12),
              mat_key, min(.008, radius * .19))
        c.instrument(name, x, y, z, radius, action)

    # K-4 MW-50 pressure gauge parked needle at ~0.7 kg/cm2 normal boost feed reading
    c.needle("NeedleMW50", (-.244, .573, .450), .018, .0013)
    c.live[-1].rotation_euler = (0, math.radians(-18), 0)
    c.disk("MW50 pointer boss", (-.244, .571, .450), .0030, .002, "black", 12)

    # K-4 dual oil/fuel pressure gauge: two parked pointers on the combined face.
    for needle_name, park_deg in (("NeedlePressureOil", 16.0), ("NeedlePressureFuel", -14.0)):
        c.needle(needle_name, (.124, .573, .190), .023, .0011)
        c.live[-1].rotation_euler = (0, math.radians(park_deg), 0)
    c.disk("Pressure pointer boss", (.124, .571, .190), .0032, .0022, "black", 12)

    # K-4 low-fuel warning light (Part 9A §II.9: ~10 minutes remaining; lamp mounted beside fuel contents gauge).
    c.box("LowFuelLamp housing", (.244, .578, .240), (.022, .030, .022), "frame", .003)
    low_fuel = c.disk("LowFuelLamp", (.244, .560, .240), .0063, .0060, "yellow", 20)
    c.live.append(low_fuel)
    c.disk("LowFuelLamp bezel", (.244, .563, .240), .0092, .0050, "steel", 20)

    c.face("Altimeter inner kilometre scale", (-.130, .550, .354), .013, "AltitudeThousands")
    c.needle("NeedleAltitudeThousands", (-.130, .546, .354), .012, .0008)
    c.needle("NeedleAltitude", (-.130, .543, .369), .037)
    c.disk("Altimeter pivot pin", (-.130, .541, .369), .0038, .002, "black", 14)

    c.live.append(c.face("CompassCard", (-.232, .553, .512), .025, "Compass"))
    c.disk("Direct compass shell", (-.232, .572, .512), .031, .028, "frame")
    c.box("Compass witness line", (-.232, .549, .533), (.002, .003, .010), "ink", .0004)
    c.live.append(c.disk("SlipBall", (.215, .568, .448), .0043, .007, "ink", 20))

    # SZKK 4 Weapon Control & Round Counter Box (30 mm MK 108 065 + 2x MG 131 300/300)
    c.box("SZKK box", (-.095, .571, .578), (.150, .048, .064), "frame", .006)
    c.placard_front("Szkk", -.095, .543, .597, .132, .020)
    for idx, (cx, ckey) in enumerate(((-.144, "Counter065"), (-.095, "Counter300"), (-.046, "Counter300"))):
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
    c.box("Undercarriage indicator housing", (-.244, .557, .354), (.092, .030, .048), "frame", .003)
    c.placard_front("Gear", -.244, .538, .367, .080, .019)
    for x, name, mat_key in (
        (-.268, "GearDownLeft", "blue"),
        (-.239, "GearUp", "red"),
        (-.210, "GearDownRight", "blue"),
    ):
        lens = c.disk(name, (x, .534, .342), .0072, .006, mat_key, 20)
        c.live.append(lens)
        c.disk("Gear lamp rim", (x, .537, .342), .0098, .004, "steel", 20)

    # Lower panel Magneto selector (Zündschalter) + central switch strip + MW-50 boost cock
    c.box("Panel junction and magneto selector", (-.196, .576, .200), (.100, .062, .070), "black", .007)
    c.placard_front("Magneto", -.196, .543, .222, .068, .020)
    c.disk("Magneto rotary knob", (-.196, .536, .189), .016, .022, "red", 24)
    c.box("Ignition grip", (-.196, .522, .189), (.033, .011, .008), "black", .002)

    # Primer pump T-handle (Einspritzpumpe, port) and red fuel shut-off pull (Brandhahn, starboard)
    pull_handle(c, "Primer pump", (-.262, .5915, .284), (0, -1, 0), "black", length=.026, grip_w=.030)
    pull_handle(c, "Fuel shut-off pull", (.262, .5915, .300), (0, -1, 0), "red", length=.022, grip_w=.028)

    # Lower central switch & circuit-breaker strip + MW-50 boost cock toggle (unobstructed above MK 108 breech)
    c.box("Lower switch strip", (.002, .580, .244), (.188, .024, .054), "frame", .004)
    c.box("Lower switch face", (.002, .567, .244), (.174, .006, .042), "black", .002)
    for k in range(5):
        sx = -.062 + k * .028
        c.disk("Toggle switch base", (sx, .562, .244), .0065, .005, "steel", 14)
        c.rod("Toggle switch lever", (sx, .560, .244), (sx, .548, .252 if k % 2 == 0 else .236),
              .0022, "alloy", 10)
        c.tube("Toggle guard", [
            (sx - .007, .563, .232), (sx - .007, .546, .232),
            (sx + .007, .546, .256), (sx + .007, .563, .256),
        ], .0014, "steel", 2)
    # Red MW-50 master toggle + protective red cap at right end of lower strip
    c.disk("MW50 switch collar", (.072, .562, .244), .0075, .006, "red", 16)
    c.rod("MW50 switch lever", (.072, .560, .244), (.072, .545, .254), .0028, "red", 10)
    c.placard_front("Mw50Cock", .002, .564, .212, .088, .018)

    # Offset Articulated Revi 16B Reflector Gunsight
    # Anchored to starboard coaming dovetail bracket via articulated offset swing arm;
    # optical housing, ReflectorPane & folded sun filter sit 100% inside K-4 ArmourPane envelope.
    c.box("Revi coaming base", (.034, .552, .620), (.115, .092, .020), "frame", .005)
    for bx in (-.014, .082):
        c.disk("Revi base bolt", (bx, .508, .622), .005, .006, "alloy", 6)
    c.tube("Revi offset swing arm", smooth_path([
        (.064, .538, .626), (.068, .512, .650), (.042, .490, .662), (.012, .474, .662),
    ], 5), .0072, "frame", 4)
    c.disk("Revi pivot hinge", (.064, .514, .646), .0095, .020, "steel", 24, (1, 0, 0))
    knurled_handwheel(c, "Revi clamp thumbwheel", (.077, .514, .646), (1, 0, 0), .0075, .0022, "black",
                      teeth=18, spokes=0, hub_r=.0065, hub_len=.004)

    # Main Revi 16B optical body casting + cooling ribs + rheostat + crash pad
    revi = c.box("Revi 16 B casting", (0.0, .474, .662), (.074, .092, .070), "black", .016,
                 (math.radians(-18), 0, 0))
    revi.modifiers["Machined edges"].segments = 4
    for rz in (.644, .656, .668):
        c.box("Revi cooling rib", (0.0, .474, rz), (.082, .070, .004), "frame", .001,
              (math.radians(-18), 0, 0))
    c.placard_front("Sight", 0.0, .423, .651, .054, .022, tilt_deg=-18.0)
    padded_roll(c, "Revi crash pad", [(-.045, .436, .680), (0.0, .433, .684), (.045, .436, .680)],
                .013, .0095, lambda _p: (0.0, -1.0, .25), "leather", stitch_pitch=.0085)
    c.disk("Revi brightness knob", (-.043, .470, .660), .010, .010, "brass", 16, (1, 0, 0))
    c.disk("Revi range knob", (.043, .470, .660), .010, .010, "steel", 16, (1, 0, 0))
    coil_pts = [
        (.042 + .018 * math.cos(k * math.tau / 16), .496 + k * .0025, .644 - k * .002 + .010 * math.sin(k * math.tau / 16))
        for k in range(18)
    ]
    c.tube("Revi power coil", coil_pts, .0028, "rubber", 3)

    c.disk("Collimator rim", (0.0, .474, .696), .031, .012, "steel", 30, (0, 0, 1))
    c.disk("Collimator lens", (0.0, .474, .703), .025, .006, "blue", 30, (0, 0, 1))

    # Combiner glass (ReflectorPane centred at x=0, y=0.483, z=0.731 -> 0 mm lateral, 11 mm vertical from eye z=0.72!)
    reflector = [(-.064, .459, .701), (.064, .459, .701),
                 (.064, .507, .761), (-.064, .507, .761)]
    c.pane("ReflectorPane", reflector)
    rn = (Vector(reflector[1]) - Vector(reflector[0])).cross(Vector(reflector[3]) - Vector(reflector[0])).normalized()
    if rn.y > 0:
        rn = -rn
    refl_back = [tuple(Vector(p) - rn * 0.004) for p in reflector]
    c.mesh("Reflector glass edge", [*reflector, *refl_back],
           [(1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], "refl_edge", smooth=False)
    for side in (-1, 1):
        px = side * .066
        c.strip("Revi glass clamp", (px, .457, .697), (px, .509, .763), .008, .011, "frame")
        c.disk("Revi clamp screw", (px + side * .005, .482, .729), .0055, .006, "steel", 12, (1, 0, 0))

    # Fold-down dark tinted sun filter (Sonnenschutzglas) folded aft-up strictly inside K-4 windscreen glass
    sf_hinge = Vector((0.0, .507, .761))
    sf_pts = [
        (-.054, .505, .7625), (.054, .505, .7625),
        (.054, .471, .7680), (-.054, .471, .7680),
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
# Port & Starboard Consoles, Controls, Fuel Sight Glass, Oxygen & Radio
# ---------------------------------------------------------------------------


def build_sidewalls(c: Bf109K4ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]

    # Port twin tandem/concentric handwheels (Höhenflosse trim + Landeklappen flaps)
    for idx, (x_off, r, y, z, label, stripe_mat) in enumerate((
        (.098, .086, .038, .268, "Trim", "red"),
        (.074, .104, .072, .250, "Flap", "alloy"),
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

    # Central chain sprocket + endless dual roller chain descending into floor chain guard
    sx_sp = -(fuselage_outer_x(.055, 0.258, fuse_bvh) - 0.064)
    c.disk("Trim chain sprocket", (sx_sp, .055, .258), .028, .012, "steel", 24, (1, 0, 0))
    for k in range(12):
        ang = k * math.tau / 12
        c.box("Sprocket tooth", (sx_sp, .055 + .029 * math.cos(ang), .258 + .029 * math.sin(ang)),
              (.008, .005, .005), "steel", .001)
    for dy_c in (-.024, .024):
        c.tube("Trim chain run", [(sx_sp, .055 + dy_c, .252), (sx_sp - .006, .055 + dy_c, .052)],
               .0042, "steel", 2)
    c.box("Chain guard box", (sx_sp - .004, .055, .036), (.024, .072, .056), "frame", .004)

    # Un-mirrored Trim & Flap German stencil plates clearly above handwheels
    # Trim sits aft of the hood-latch bracket (as on the G-6, where the latch hid it), between
    # the y=-0.23/-0.07 wall stiffeners and clear of the z=0.380/0.292 longerons.
    c.placard_side("Trim", -(fuselage_outer_x(-.150, .345, fuse_bvh) - .024), -.150, .345, .090, .023,
                   normal_x=1.0)
    px_tr = -(fuselage_outer_x(.055, .372, fuse_bvh) - .024)
    c.placard_side("Flap", px_tr, .106, .372, .090, .023, normal_x=1.0)

    # Port K-4 Throttle Quadrant + manual prop-pitch yellow/black thumb rocker + Radiator lever
    tx_q = -(fuselage_outer_x(.22, .30, fuse_bvh) - .066)
    c.box("Throttle quadrant casing", (tx_q, .221, .305), (.088, .202, .096), "frame", .015)
    c.box("Throttle slotted gate", (tx_q + .018, .221, .354), (.028, .175, .012), "steel", .003)
    c.placard_side("Power", tx_q + .046, .200, .304, .106, .026, normal_x=1.0)
    for y in (.163, .221, .282):
        c.screw((tx_q + .045, y, .328), .0042, (1, 0, 0))
    c.disk("Throttle friction wheel", (tx_q + .050, .276, .280), .015, .010, "black", 18, (1, 0, 0))

    c.tube("Throttle lever", [(tx_q + .010, .221, .340), (tx_q + .016, .201, .402), (tx_q + .022, .174, .456)],
           .010, "steel", 4)
    c.rod("Throttle grip", (tx_q - .010, .174, .460), (tx_q + .054, .174, .460), .018, "black", 28)
    c.disk("Prop pitch switch collar", (tx_q + .056, .174, .460), .013, .008, "yellow", 20, (1, 0, 0))
    c.box("Prop pitch rocker", (tx_q + .064, .174, .460), (.008, .018, .011), "black", .002)

    # Manual radiator flap control lever (Kühlerklappen) + red knob
    c.strip("Radiator lever", (tx_q + .005, .402, .282), (tx_q + .035, .372, .330), .016, .011, "steel")
    c.knob_sculpted("Radiator lever knob", tx_q + .042, .370, .334, .012, .012, .012, "red")
    c.placard_side("Radiator", tx_q + .040, .395, .262, .084, .022, normal_x=1.0)

    # Emergency undercarriage/flap release selector (Notausfahren)
    ex_w = -(fuselage_outer_x(.16, .16, fuse_bvh) - .046)
    c.box("Emergency release bracket", (ex_w, .160, .152), (.036, .078, .038), "frame", .004)
    c.rod("Emergency release lever", (ex_w + .014, .160, .152), (ex_w + .034, .188, .204), .0055, "steel", 12)
    c.knob_sculpted("Emergency release knob", ex_w + .038, .192, .210, .012, .012, .012, "red")
    c.placard_side("Emergency", ex_w + .020, .160, .118, .084, .022, normal_x=1.0)

    # Port wiring looms + aft sheet-metal map pocket (strictly inside tub wall)
    for i in range(2):
        cable_loom(c, "Port wiring loom", [
            (-.282, .491, .250 + i * .026), (-.288, .308, .184 + i * .026),
            (-.295, .030, .146 + i * .026), (-.282, -.43, .160 + i * .026),
        ], strands=4, r=.0025, mat_key="rubber", up=(1.0, 0.0, 0.0))
    mp_x = -(fuselage_outer_x(-.25, .20, fuse_bvh) - .036)
    c.box("Port map case", (mp_x, -.255, .205), (.040, .145, .122), "rlm02", .006)
    c.box("Port map case rim", (mp_x + .004, -.255, .268), (.044, .148, .010), "frame", .003)

    # Starboard Electrical Breaker Panel (Bordnetz-Selbstschalter) with steel guard rails
    bx_w = fuselage_outer_x(.220, .276, fuse_bvh) - .052
    c.box("Electrical breaker housing", (bx_w, .220, .276), (.054, .258, .180), "frame", .011)
    c.box("Breaker Bakelite face", (bx_w - .029, .220, .276), (.014, .226, .142), "black", .006)
    c.placard_side("Electrical", bx_w - .038, .220, .334, .200, .024, normal_x=-1.0)
    for i in range(12):
        y, z = .145 + .030 * (i % 6), .240 + .050 * (i // 6)
        c.disk("Breaker collar", (bx_w - .039, y, z), .0105, .007, "steel", 20, (1, 0, 0))
        c.disk("Breaker cap", (bx_w - .047, y, z), .0072, .013, "black", 18, (1, 0, 0))
        c.disk("Breaker head", (bx_w - .054, y, z), .0048, .003, "red" if i in (2, 7) else "ink", 14, (1, 0, 0))
    for gz in (.214, .265, .314):
        c.tube("Breaker guard rail", [
            (bx_w - .035, .120, gz), (bx_w - .059, .127, gz),
            (bx_w - .059, .313, gz), (bx_w - .035, .320, gz),
        ], .0024, "steel", 2)

    # Starboard FuG 16ZY Radio Control Box (y ~ -0.17, z ~ 0.295)
    rx_w = fuselage_outer_x(-.17, .295, fuse_bvh) - .056
    c.box("FuG control box", (rx_w, -.170, .295), (.080, .178, .104), "frame", .012)
    c.box("FuG front bezel", (rx_w - .042, -.170, .295), (.010, .158, .086), "black", .004)
    c.placard_side("Radio", rx_w - .049, -.170, .326, .150, .024, normal_x=-1.0)
    for y in (-.222, -.170, -.118):
        c.disk("Radio knob", (rx_w - .052, y, .292), .013, .013, "black", 24, (1, 0, 0))
        c.disk("Radio knob collar", (rx_w - .046, y, .292), .016, .004, "alloy", 20, (1, 0, 0))
        c.screw((rx_w - .048, y, .264), .0026, (-1, 0, 0))
    c.tube("FuG braided cable", [
        (rx_w - .030, -.110, .248), (rx_w - .025, -.055, .210), (rx_w - .010, .040, .185),
    ], .0045, "rubber", 3)

    # Starboard Signature Translucent Yellow Fuel Feed Line & Sight Glass (Kraftstoff-Schauglas)
    fuel_pts = [
        (.258, .558, .386), (.292, .380, .410), (.294, .250, .416),
        (.296, .080, .400), (.296, -.040, .383), (.268, -.245, .282), (.256, -.382, .200),
    ]
    fuel_path = smooth_path(fuel_pts, 5)
    c.tube("Fuel fluid column", fuel_path[5:], .0056, "fuel_fluid", 4)
    c.tube("Fuel air meniscus", fuel_path[:6], .0054, "glass", 3)
    c.tube("Fuel sight glass", fuel_path, .0078, "fuel_glass", 4)
    for p in fuel_pts[1:-1]:
        c.rod("Fuel line ferrule", (p[0], p[1] - .010, p[2]), (p[0], p[1] + .010, p[2]), .0096, "brass", 20)
        c.box("Fuel line wall clip", (p[0] + .015, p[1], p[2]), (.028, .012, .012), "frame", .003)
    c.placard_side("FuelLine", bx_w - .035, .265, .362, .122, .024, normal_x=-1.0)

    # Starboard Oxygen Regulator (Höhenatemgerät — Dräger/Auer, right-way-round dial, shutoff wheel & corrugated hose)
    ox_w = fuselage_outer_x(.020, .222, fuse_bvh) - .050
    c.box("Oxygen regulator body", (ox_w, .020, .222), (.054, .114, .096), "blue", .010)
    c.disk("Oxygen gauge bezel", (ox_w - .030, -.002, .229), .023, .010, "black", 24, (1, 0, 0))
    # Right-way-round dial facing -X (left on screen = +Y, right on screen = -Y)
    oxy_face = c.card("Oxygen regulator dial", [
        (ox_w - .036, .018, .209), (ox_w - .036, -.022, .209),
        (ox_w - .036, -.022, .249), (ox_w - .036, .018, .249),
    ], [(0, 1, 2, 3)], "dial")
    set_card_uvs(oxy_face, lambda vi: c.uv("Oxygen", *((0, 0), (1, 0), (1, 1), (0, 1))[vi]))
    c.atlas_objects.add(oxy_face)
    c.disk("Oxygen blinker bezel", (ox_w - .030, .048, .240), .013, .008, "brass", 20, (1, 0, 0))
    c.disk("Oxygen valve handwheel", (ox_w - .035, .052, .199), .017, .010, "blue", 20, (1, 0, 0))
    c.placard_side("OxygenValve", ox_w - .030, .020, .282, .096, .024, normal_x=-1.0)

    # Corrugated dark rubber oxygen breathing hose (ribbed rubber PBR + sweeping loop toward pilot shoulder)
    hose_pts = [
        (ox_w - .022, .052, .176), (ox_w - .036, -.010, .148),
        (ox_w - .030, -.100, .146), (ox_w - .015, -.205, .176),
    ]
    corrugated_hose(c, "Oxygen breathing hose", hose_pts, .0095, "rubber")
    for i in range(3):
        c.tube("Oxygen plumbing", [
            (ox_w - .014, .020 + i * .014, .176), (ox_w - .002, .075 + i * .018, .135),
            (.225, .15 + i * .018, .092), (.205, .28 + i * .018, .084),
        ], .0045, "blue")

    for i in range(2):
        cable_loom(c, "Starboard cable loom", [
            (.268, .509, .204 + i * .030), (.276, .350, .166 + i * .022),
            (.282, .159, .129 + i * .024), (.248, -.42, .096 + i * .028),
        ], strands=5 - i, r=.0025, mat_key="rubber", up=(-1.0, 0.0, 0.0))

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
            c.box("Fluted seat rail reinforcement", (side * .206, y, .106), (.024, .042, .036), "rlm02", .006)
            c.screw((side * .208, y, .126), .0035, (0, 0, 1))
        plate = [
            (side * .216, -.460, .416), (side * .284, -.280, .426),
            (side * .284, -.275, .394), (side * .212, -.458, .382),
        ]
        for i in range(len(plate)):
            c.strip("Aft shoulder gusset", plate[i], plate[(i + 1) % len(plate)], .011, .011, "frame")
        for i in range(6):
            gx = side * (.220 + i * .011)
            gy = -.452 + i * .030
            c.screw((gx, gy, .416), .0032, (-side, 0, 1))
            c.screw((gx, gy, .386), .0032, (-side, 0, 1))
        for dy in (-.410, -.335):
            c.disk("Rear cable roller", (side * .238, dy, .354), .024, .016, "steel", 24, (1, 0, 0))
            c.disk("Cable roller bearing", (side * .226, dy, .354), .010, .010, "black", 18, (1, 0, 0))
            for dz in (-.020, .019):
                c.screw((side * .228, dy + .022, .354 + dz), .0034, (-side, 0, 0))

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


def build_shadow_proxy(c: Bf109K4ShowcaseCockpit, ext: dict) -> None:
    fuse_bvh = ext["fuselage_bvh"]
    rings = []
    for y in (-.58, -.35, -.10, .15, .41, .615):
        ox = fuselage_outer_x(y, 0.42, fuse_bvh) - 0.016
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
        (-.172, .39), (.172, .39), (.152, .640), (-.152, .640),
    ], -.462, .012, "frame", 0))


# ---------------------------------------------------------------------------
# Entry Point
# ---------------------------------------------------------------------------


def build_all(output: Path, exterior: Path, atlas_override: str | None = None) -> None:
    ext = extract_exterior_geometry(exterior)
    with tempfile.TemporaryDirectory(prefix="bf109k4_cockpit_") as tmp:
        tmp_dir = Path(tmp)
        atlas_path = atlas_override or str(tmp_dir / "bf109k4_cockpit_atlas.png")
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
            for key in ("crinkle", "metal", "frame", "rlm02", "rubber")
        }

        c = Bf109K4ShowcaseCockpit(atlas_path, surface_maps)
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
        generate_bf109k4_atlas(gargs.atlas_out)
        generate_surface_maps(gargs.gen_maps_dir)
        raise SystemExit(0)

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--atlas", default=None, help="Optional output path for generated 2048x2048 dial atlas")
    parser.add_argument("--exterior", type=Path,
                        default=Path("game/assets/aircraft/bf109-k4/model/bf109-k4_lod0.glb"))
    parser.add_argument("--output", type=Path,
                        default=Path("game/assets/aircraft/bf109-k4/model/bf109-k4_cockpit.glb"))
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parser.parse_args(argv)
    build_all(args.output, args.exterior, args.atlas)
